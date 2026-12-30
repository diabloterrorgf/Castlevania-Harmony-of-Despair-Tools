// openhod: a frame's command lists go on in more lists when one is full (listchain.h).
#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#else
#include "../../../generated/default/harmonyrecomp_pch.h"
#include "harmonyrecomp_funcs.h"
#endif

#include "framestep.h"
#include "listchain.h"

#include <algorithm>
#include <atomic>
#include <bit>
#include <vector>

#include "leftout.h"
#include "mixedtext.h"
#include "offscreen.h"
#include "port_common.h"
#include "renderlists.h"
#include "scratch.h"

using hod::port::L32;
using hod::port::S32;

#if defined(HOD_PORT_TEST)
extern "C" REX_FUNC(__imp__sub_82624AB0);
extern "C" REX_FUNC(__imp__sub_82631A50);
extern "C" REX_FUNC(__imp__sub_8261B070);
extern "C" REX_FUNC(sub_8261A6B0);
extern "C" REX_FUNC(sub_8261A720);
extern "C" REX_FUNC(sub_8261A928);
extern "C" REX_FUNC(sub_8261AC18);
extern "C" REX_FUNC(sub_8261B508);
extern "C" REX_FUNC(sub_8261B770);
extern "C" REX_FUNC(sub_8262AF28);
extern "C" REX_FUNC(sub_8261AF78);
extern "C" REX_FUNC(sub_8262CFA8);
extern "C" REX_FUNC(sub_82618E90);
extern "C" REX_FUNC(sub_82631D40);
extern "C" REX_FUNC(sub_82657AA8);
extern "C" REX_FUNC(sub_82765048);
extern "C" REX_FUNC(sub_827658F0);
extern "C" REX_FUNC(__savegprlr_23);
extern "C" REX_FUNC(__restgprlr_23);
extern "C" REX_FUNC(__savegprlr_26);
extern "C" REX_FUNC(__restgprlr_26);
#else
REX_EXTERN(__imp__sub_82624AB0);
REX_EXTERN(__imp__sub_82631A50);
REX_EXTERN(__imp__sub_8261B070);
#endif

namespace hod::listchain {

namespace {

struct List {
  uint32_t handle, bytes;
};
struct Set {
  std::vector<List> lists;         // changed by the main thread only, the workers asleep
  std::atomic<uint32_t> next{0};   // the first one no worker has taken in this frame
  uint32_t retry = 0;              // frames until the next try after one could not be made
  bool give_back = false;
  std::atomic<uint64_t> ready{7 * kReserve};  // (the game's own list, until a frame of the set was seen)
};
struct Writer {
  uint32_t begin, end, cursor, handle;
};
struct Worker {
  Writer trunk{};
  bool chained = false;  // the job's trunk is kept open in `trunk`; the recorder writes a further list
};

Set g_sets[2];
Set* g_set = nullptr;             // the frame's
std::vector<Worker> g_workers;    // one each; sized by the main thread, the workers asleep
uint32_t g_first_recorder = 0;
std::atomic<bool> g_short{false};  // a worker found no further list in this frame
uint64_t g_more = 0;               // bytes asked for on top, after a frame ran short with memory left
uint32_t g_most_pictures = 0, g_logged_lists = 0;
uint64_t g_most_bytes = 0;
uint32_t g_last_pictures = 0;
uint64_t g_last_bytes = 0;
std::atomic<uint64_t> g_vertex_bytes{0}, g_last_vertex_bytes{0};
std::atomic<uint32_t> g_frames{0};

constexpr uint32_t kRetryFrames = 60;

Writer ReadWriter(uint8_t* b, uint32_t w) { return {L32(b, w), L32(b, w + 4), L32(b, w + 8), L32(b, w + 12)}; }
void StoreWriter(uint8_t* b, uint32_t w, const Writer& v) {
  S32(b, w, v.begin), S32(b, w + 4, v.end), S32(b, w + 8, v.cursor), S32(b, w + 12, v.handle);
}
uint32_t PutCall(uint8_t* b, uint32_t at, uint32_t handle) {  // op 78: play another list from its start
  S32(b, at, 78u << 16 | 12), S32(b, at + 4, handle), S32(b, at + 8, 0);
  return at + 12;
}
uint32_t PutReturn(uint8_t* b, uint32_t at) {  // op 79
  S32(b, at, 79u << 16 | 4);
  return at + 4;
}

Worker* WorkerOf(uint32_t recorder) {
  const uint32_t i = (recorder - g_first_recorder) / kRecorderSize;
  return i < g_workers.size() ? &g_workers[i] : nullptr;
}

// Every handle below is checked against its table entry first (renderlists::Entry), as the game's own calls do
void Open(PPCContext& ctx, uint8_t* base, uint32_t writer, uint32_t handle) {
  ctx.r3.u64 = writer;
  ctx.r4.u64 = handle;
  sub_8261A6B0(ctx, base);  // (closes the writer's list when it has one)
}

// The recorder goes on in the next ready list. In a job the list it leaves stays called from the job's trunk.
bool Next(PPCContext& ctx, uint8_t* base, uint32_t recorder, bool in_job) {
  Worker* w = WorkerOf(recorder);
  if (!g_set || !w) return false;
  const uint32_t at = recorder + kWriter;
  if (w->chained && w->trunk.end - w->trunk.cursor < 64) return false;
  const uint32_t i = g_set->next.fetch_add(1, std::memory_order_relaxed);
  if (i >= g_set->lists.size()) {
    g_short.store(true, std::memory_order_relaxed);
    return false;
  }
  const uint32_t handle = g_set->lists[i].handle;
  if (in_job) {
    Writer cur = ReadWriter(base, at);
    if (!w->chained) {
      cur.cursor = PutCall(base, cur.cursor, handle);
      w->trunk = cur;  // (left open: its used size is stored when the job is over)
      w->chained = true;
      StoreWriter(base, at, {});
    } else {
      cur.cursor = PutReturn(base, cur.cursor);
      StoreWriter(base, at, cur);
      w->trunk.cursor = PutCall(base, w->trunk.cursor, handle);
    }
  }
  Open(ctx, base, at, handle);
  if (L32(base, at + 12) == handle) return true;
  // (the list could not be opened: playback passes over the call of an empty list; back to the trunk)
  if (in_job) StoreWriter(base, at, w->trunk), w->chained = false;
  return false;
}

// What the frame's picture jobs record at most: every pass that will be recorded, every job of it that draws a vector
// (sub_82631570's own tests). The final lists of sub_82624AB0.
struct Need {
  uint64_t bytes = 0;
  uint32_t pictures = 0, biggest = 0;
};
bool VectorOf(uint8_t* b, uint32_t job, uint32_t* begin, uint32_t* end) {
  const uint32_t vtable = job ? L32(b, job) : 0;
  if (!vtable || L32(b, vtable) != kLayerJob) return false;
  const uint32_t vec = L32(b, job + 172);
  if (!vec) return false;
  *begin = L32(b, vec + 4), *end = L32(b, vec + 8);
  return *begin != 0 && *end > *begin;
}
Need Count(uint8_t* b) {
  Need n;
  const uint32_t table = L32(b, kPassesGlobal);
  if (!table) return n;
  for (uint32_t e = L32(b, table + 52), end = L32(b, table + 56); e && e < end; e += 4) {
    const uint32_t entry = L32(b, e), pass = entry ? L32(b, entry) : 0;
    if (!pass) break;
    if ((L32(b, pass + 320) & 1) || L32(b, pass + 316) == 0) continue;
    for (uint32_t j = L32(b, pass + 4), jend = L32(b, pass + 8); j && j < jend; j += 8) {
      const uint32_t job = L32(b, j);
      uint32_t at = 0, stop = 0;
      if (!job || (L32(b, job + 32) & 1) || !VectorOf(b, job, &at, &stop)) continue;
      for (; at < stop; at += 4) {
        // (thousands of pictures lie apart in memory: the two lines PictureBytes reads are asked for ahead; a hint only,
        // any address may be asked for)
        if (constexpr uint32_t kAhead = 8 * 4; stop - at > kAhead) {
          const uint8_t* next = ::hod::GuestAt(b, L32(b, at + kAhead));
          __builtin_prefetch(next + 68), __builtin_prefetch(next + 408);
        }
        const uint32_t bytes = PictureBytes(b, L32(b, at));
        n.bytes += bytes, n.pictures++;
        n.biggest = std::max(n.biggest, bytes);
      }
    }
  }
  return n;
}

uint32_t MakeList(PPCContext& ctx, uint8_t* base, uint32_t bytes) {
  // (with a table empty the game's maker frees graphics resources first: not in the middle of a frame)
  for (const uint32_t head : {kFreeLists, kFreeObjects})
    if (L32(base, head + 4) == head) return 0;
  if (g_free_pages && g_free_pages() < bytes + kLeavePages) return 0;
  ctx.r3.u64 = bytes;
  sub_8261A928(ctx, base);
  const uint32_t handle = ctx.r3.u32;
  return renderlists::Entry(base, handle) ? handle : 0;
}

}  // namespace

uint32_t PictureBytes(uint8_t* b, uint32_t pic) {
  if (pic == 0 || offscreen::IsStandIn(b, pic)) return 0;
  // sub_82618B28: two matrices 144; the vertex format and stream 28; sub_8261B310: blend, sampler mask and state words
  // 48, 12 for each of 4 samplers; sub_82618D68: 36 for each of 8 textures, the shader 8, the constants for both
  // shader stages 8 + 16 n each; the draw 28
  const uint32_t samplers = L32(b, pic + 408) >> 2 & 0xF, textures = L32(b, pic + 68) & 0xFF;
  const uint32_t constants = L32(b, pic + 72) >> 16;
  const uint32_t parts = mixedtext::Second(b, pic) ? 2 : 1;  // (a text with letters of two fonts is recorded twice)
  return parts * (144 + 28 + 48 + 12 * std::popcount(samplers) + 36 * std::popcount(textures) + 8 + 2 * (8 + 16 * constants) + 28);
}

void FrameBegin(PPCContext& ctx, uint8_t* base) {
  const uint32_t workers = L32(base, kWorkersGlobal), lists = L32(base, kFrameListsGlobal);
  g_set = &g_sets[L32(base, kFrameIndexGlobal) & 1];
  g_first_recorder = L32(base, kRecordersGlobal);
  g_workers.assign(workers, Worker{});
  Set& set = *g_set;
  set.next.store(0, std::memory_order_relaxed);
  // (a list the game has freed meanwhile holds nothing: forgotten, and another one is made if the frame needs it)
  std::erase_if(set.lists, [&](const List& l) { return renderlists::Entry(base, l.handle) == 0; });
  // a list is empty until it is recorded, as sub_82624928 does for the game's own
  for (const List& l : set.lists) S32(base, renderlists::Entry(base, l.handle) + renderlists::kEntryUsed, 0);

  const Need need = Count(base);
  g_most_pictures = std::max(g_most_pictures, need.pictures);
  g_most_bytes = std::max(g_most_bytes, need.bytes);
  g_last_pictures = need.pictures, g_last_bytes = need.bytes;
  // the smallest of the workers' own lists
  const uint32_t subs = lists ? L32(base, lists + 4) : 0;
  uint32_t own = subs && workers ? UINT32_MAX : 0;
  for (uint32_t i = 0; subs && i < workers; i++) {
    const uint32_t e = renderlists::Entry(base, L32(base, subs + i * 4));
    own = std::min(own, e ? L32(base, e + renderlists::kEntryCap) : 0);
  }
  const uint32_t lost = kReserve + need.biggest;  // what a list may be left with
  const auto holds = [lost](uint32_t bytes) -> uint64_t { return bytes > lost ? bytes - lost : 0; };
  const uint64_t want = need.bytes + g_more + static_cast<uint64_t>(workers) * kReserve;  // (the other recorders)
  uint64_t have = holds(own);
  if (set.give_back) {
    if (have >= want && !set.lists.empty()) {
      const PPCContext keep = ctx;
      for (const List& l : set.lists) {
        ctx.r3.u64 = l.handle;
        sub_8261AC18(ctx, base);  // (the game frees it in a later frame's start, sub_826239D0)
      }
      ctx = keep;
      set.lists.clear();
      g_logged_lists = 0;
    }
    if (set.lists.empty()) set.give_back = false;  // (a last big frame may still need them: then in the next one)
  }
  for (const List& l : set.lists) have += holds(l.bytes);
  set.ready.store(have, std::memory_order_relaxed);
  if (have >= want) return;
  if (set.retry != 0) {
    set.retry--;
    return;
  }
  const PPCContext keep = ctx;
  uint32_t bytes = std::max(own, kLeastList);
  while (have < want) {
    const uint32_t handle = MakeList(ctx, base, bytes);
    if (handle == 0) {
      // no block of that size: half of it still holds pictures
      if ((bytes /= 2) >= kLeastList && holds(bytes) != 0) continue;
      set.retry = kRetryFrames;
      break;
    }
    set.lists.push_back({handle, bytes});
    have += holds(bytes);
  }
  ctx = keep;
  set.ready.store(have, std::memory_order_relaxed);
  if (set.lists.size() > g_logged_lists) {
    g_logged_lists = static_cast<uint32_t>(set.lists.size());
    uint64_t sum = 0;
    for (const List& l : set.lists) sum += l.bytes;
    PORT_LOG("openhod: drawing: %u pictures in a frame, at most %llu KiB of commands: %u more lists (%llu KiB)%s",
             need.pictures, static_cast<unsigned long long>(need.bytes >> 10), g_logged_lists,
             static_cast<unsigned long long>(sum >> 10), have < want ? ", no memory for all of them" : "");
  }
}

void FrameEnd() {
  // a worker ran short although memory was left: something else recorded more than the game's lists ever held
  if (g_short.exchange(false, std::memory_order_relaxed) && g_set && g_set->retry == 0) g_more += 8 * kReserve;
  leftout::FrameEnd();
  g_last_vertex_bytes.store(g_vertex_bytes.exchange(0, std::memory_order_relaxed), std::memory_order_relaxed);
  g_frames.fetch_add(1, std::memory_order_relaxed);
}

bool JobStart(PPCContext& ctx, uint8_t* base, uint32_t recorder) {
  const Writer w = ReadWriter(base, recorder + kWriter);
  if (w.handle != 0 && w.end - w.cursor >= kReserve) return true;
  return Next(ctx, base, recorder, false) || L32(base, recorder + kWriter + 12) != 0;
}

void JobEnd(PPCContext& ctx, uint8_t* base, uint32_t recorder) {
  Worker* w = WorkerOf(recorder);
  if (!w || !w->chained) return;
  w->chained = false;
  const uint32_t at = recorder + kWriter;
  const Writer link = ReadWriter(base, at);  // (its return is written; the next job goes on behind it)
  w->trunk.cursor = PutReturn(base, w->trunk.cursor);
  StoreWriter(base, at, w->trunk);
  ctx.r3.u64 = at;
  sub_8261A720(ctx, base);
  StoreWriter(base, at, link);
}

bool Room(PPCContext& ctx, uint8_t* base, uint32_t recorder, uint32_t picture) {
  const uint32_t at = recorder + kWriter;
  const uint64_t need = static_cast<uint64_t>(kReserve) + PictureBytes(base, picture);
  if (L32(base, at + 4) - L32(base, at + 8) >= need) return true;
  return Next(ctx, base, recorder, true) && L32(base, at + 4) - L32(base, at + 8) >= need;
}

void StageEnd() {
  leftout::StageEnd();
  g_more = 0;
  for (Set& s : g_sets) s.give_back = true, s.retry = 0;
}

void StageStart() {
  for (Set& s : g_sets) s.give_back = false;
}

uint32_t Lists(uint32_t set) { return static_cast<uint32_t>(g_sets[set & 1].lists.size()); }
void NewLaunch() {
  for (Set& s : g_sets) s.lists.clear(), s.next = 0, s.retry = 0, s.give_back = false, s.ready = 7 * kReserve;
  g_vertex_bytes = 0, g_last_vertex_bytes = 0;
  g_set = nullptr, g_workers.clear(), g_first_recorder = 0, g_short = false, g_more = 0;
}

uint32_t MostPictures() { return g_most_pictures; }
uint64_t MostBytes() { return g_most_bytes; }
uint32_t LastPictures() { return g_last_pictures; }
uint64_t LastBytes() { return g_last_bytes; }
uint64_t ReadyBytes() { return std::min(g_sets[0].ready.load(), g_sets[1].ready.load()); }
uint32_t Frames() { return g_frames.load(std::memory_order_relaxed); }
uint64_t LastVertexBytes() { return g_last_vertex_bytes.load(std::memory_order_relaxed); }
uint64_t ListBytes() {
  uint64_t sum = 0;
  for (const Set& s : g_sets)
    for (const List& l : s.lists) sum += l.bytes;
  return sum;
}

// A job that could not be recorded: its pictures counted (stack +92: the job, sub_82631D40's answer)
static void JobLeftOut(uint8_t* base, uint32_t job) {
  uint32_t at = 0, stop = 0;
  leftout::Add(leftout::kLists, VectorOf(base, job, &at, &stop) ? (stop - at) / 4 : 1);
}

}  // namespace hod::listchain

namespace lc = hod::listchain;

// sub_82624AB0(): records the frame (the main thread; one caller, sub_82222C08).
static bool g_in_frame = false;
PORT_FUNC(sub_82624AB0) {
  g_in_frame = true;
  __imp__sub_82624AB0(ctx, base);
  g_in_frame = false;
  lc::FrameEnd();
  hod::framestep::FrameEnd();
}

// sub_82631A50(main list): opens the workers' lists and wakes the workers. By now sub_826281A0 has brought the passes up
// to date. (Its other caller is the renderer's shutdown, with no frame.)
PORT_FUNC(sub_82631A50) {
  if (g_in_frame) {
    const uint64_t r3 = ctx.r3.u64, lr = ctx.lr;
    hod::scratch::FrameBegin(ctx, base);
    lc::FrameBegin(ctx, base);
    ctx.r3.u64 = r3;
    ctx.lr = lr;
  }
  __imp__sub_82631A50(ctx, base);
}

// sub_82631E58(recorder): a worker's loop; the game's, a job begins in a list with room and its trunk is closed after it
PORT_FUNC(sub_82631E58) {
#include "lc_worker.inc"
}

// sub_8261AE30(layer, recorder, vector): records a vector of pictures; the game's, each picture where there is room
PORT_FUNC(sub_8261AE30) {
#include "lc_pictures.inc"
}

// sub_8261B070(state, out, bytes): a place in the frame's vertex buffers for a picture's vertices or indices. The game
// leaves the picture out without a word when they are all full; counted.
PORT_FUNC(sub_8261B070) {
  lc::g_vertex_bytes.fetch_add((ctx.r5.u32 + 15) & ~15u, std::memory_order_relaxed);
  __imp__sub_8261B070(ctx, base);
  if (ctx.r3.u8 == 0) hod::leftout::Add(hod::leftout::kVertices, 1);
}
