// openhod: the further command lists (src/hod/ports/listchain.cpp) on four real threads, as the game's render workers
// run: the worker's loop and the pictures' recorder are the ports (or the game's generated originals), one picture is
// recorded by the game's own code, and a small player follows the calls as sub_82624F00 / sub_82624FA8 do: every
// picture of every job is played once, in order, with the playback's depth measured.
#include "gen_harness.h"

#include <array>
#include <atomic>
#include <condition_variable>
#include <map>
#include <mutex>
#include <thread>

#include "../ports/leftout.h"
#include "../ports/listchain.h"
#include "../ports/offscreen.h"
#include "../ports/renderlists.h"
#include "../ports/scratch.h"

#define X(n) extern "C" REX_FUNC(n);
X(sub_82618B28) X(sub_82618E90) X(sub_8261A928) X(sub_8261AB80) X(sub_8261AC18) X(sub_8261ACF0) X(sub_8261ADC8)
X(sub_8261AF78) X(sub_8261B070) X(sub_8261B130) X(sub_8261B770) X(sub_8262AF28) X(sub_8262CFA8) X(sub_82631D40)
X(sub_82657AA8) X(sub_82765048) X(sub_827658F0) X(sub_82631E58) X(sub_8261AE30) X(sub_82624AB0) X(sub_82631A50)
X(rexshim_memcpy) X(__savegprlr_23) X(__restgprlr_23) X(__savegprlr_26) X(__restgprlr_26)
#undef X
#include "gen/listchain.inc"

namespace hod::scratch {
void FrameBegin(PPCContext&, uint8_t*) {}  // (test_scratch.cpp)
}  // namespace hod::scratch
namespace lc = hod::listchain;
namespace rl = hod::renderlists;
using gen_harness::GuestMem;
using gen_harness::NewContext;

namespace {

constexpr u32 kTable = 0x40000000, kRecorders = 0x40100000, kMisc = 0x40200000, kPics = 0x41000000, kPicSize = 448;
constexpr u32 kVectors = 0x50000000, kScratch = 0x54000000, kMainList = 0x5F000000, kMem = 0x60000000;
constexpr u32 kMemSize = 0x18000000, kStacks = 0x5E000000, kWorkers = 4, kPicBase = 0x1000000;
constexpr u32 kFlag = 0x8291DF00, kQueued = 0x8291DF04, kDone = 0x8291DEFC, kQuit = 0x8291DF10;
constexpr u32 kJobVtable = kMisc + 0x100, kFrameSets = kMisc + 0x200, kPassTable = kMisc + 0x400, kPass = kMisc + 0x600;
constexpr u32 kJobs = kMisc + 0x1000, kJobRows = kMisc + 0x800, kMaterial = 64;

std::mutex g_mu;  // the fakes' shared state
std::condition_variable g_cv;
int g_start = 0;  // the start semaphore's count

struct World {
  GuestMem m;
  struct L {
    int refs = 0, locks = 0;
  };
  std::map<u32, L> lists;
  std::vector<u32> made;
  u32 next_index = 1, next_mem = kMem, budget = kMemSize, biggest = 0xFFFFFFFF, scratch = kScratch;
  u32 freed = 0, jobs = 0, bad_locks = 0, vertices = 0xFFFFFFFF;
  std::vector<std::array<u32, 3>> queue;
  bool ports = true;
  u8* b() { return m.base(); }
  u32 R(u32 a) { return m.R32(a); }
  u32 Entry(u32 h) { return kTable + (h & 0x7FFF) * 32; }
  u32 Make(u32 bytes) {
    if (bytes > budget || bytes > biggest) return 0;
    budget -= bytes;
    const u32 h = 0x10000000 | next_index++, e = Entry(h);
    m.W32(e, h), m.W32(e + 4, bytes), m.W32(e + 8, 0), m.W32(e + 24, next_mem);
    next_mem += bytes;
    lists[h].refs = 1;
    made.push_back(h);
    return h;
  }
};
World* g = nullptr;

void Drop(u32 h) {  // one reference less
  if (--g->lists[h].refs == 0) g->freed++;
}
void Op(u8* base, u32 rec, u32 op, u32 size, u32 a) {
  const u32 at = g->m.R32(rec + 444);
  g->m.W32(at, op << 16 | size);
  g->m.W32(at + 4, a);
  g->m.W32(rec + 444, at + size);
}

}  // namespace

// ---- the game's functions around the ports
extern "C" REX_FUNC(rexshim_memcpy) { std::memmove(base + ctx.r3.u32, base + ctx.r4.u32, ctx.r5.u32); }
extern "C" REX_FUNC(__savegprlr_23) { gen___savegprlr_23(ctx, base); }
extern "C" REX_FUNC(__restgprlr_23) { gen___restgprlr_23(ctx, base); }
extern "C" REX_FUNC(__savegprlr_26) { gen___savegprlr_26(ctx, base); }
extern "C" REX_FUNC(__restgprlr_26) { gen___restgprlr_26(ctx, base); }
extern "C" REX_FUNC(sub_8261A928) {
  std::lock_guard<std::mutex> l(g_mu);
  ctx.r3.u64 = g->Make(ctx.r3.u32);
}
extern "C" REX_FUNC(sub_8261AB80) {
  std::lock_guard<std::mutex> l(g_mu);
  g->lists[ctx.r3.u32].refs++;
}
extern "C" REX_FUNC(sub_8261AC18) {
  std::lock_guard<std::mutex> l(g_mu);
  Drop(ctx.r3.u32);
}
extern "C" REX_FUNC(sub_8261ACF0) {  // lock: out {memory, capacity, used}; the game spins on a locked one for good
  std::lock_guard<std::mutex> l(g_mu);
  auto& li = g->lists[ctx.r3.u32];
  li.refs++;
  if (li.locks++ != 0) g->bad_locks++;
  const u32 e = g->Entry(ctx.r3.u32), out = ctx.r4.u32;
  g->m.W32(out, g->R(e + 24)), g->m.W32(out + 4, g->R(e + 4)), g->m.W32(out + 8, g->R(e + 8));
}
extern "C" REX_FUNC(__imp__sub_82623F78) {}
extern "C" REX_FUNC(__imp__sub_8261ADC8) {  // unlock (the port in renderlists.cpp checks the size first)
  std::lock_guard<std::mutex> l(g_mu);
  const u32 e = g->Entry(ctx.r3.u32);
  if (ctx.r4.u32) g->m.W32(e + 8, ctx.r4.u32);
  EXPECT(ctx.r4.u32 <= g->R(e + 4), "list %08X: %u of %u bytes", ctx.r3.u32, ctx.r4.u32, g->R(e + 4));
  g->lists[ctx.r3.u32].locks--;
  Drop(ctx.r3.u32);
}
extern "C" REX_FUNC(sub_82618E90) { Op(base, ctx.r3.u32, 67, 520, 0); }  // a job's start state
extern "C" REX_FUNC(sub_82618B28) { Op(base, ctx.r3.u32, 67, 72, 0), Op(base, ctx.r3.u32, 67, 72, 0); }  // two matrices
extern "C" REX_FUNC(sub_8262AF28) {  // the sorted copy's block
  std::lock_guard<std::mutex> l(g_mu);
  const u32 v = ctx.r3.u32, n = ctx.r4.u32;
  g->m.W32(v + 4, g->scratch), g->m.W32(v + 8, g->scratch + 4 * n), g->m.W32(v + 12, g->scratch + 4 * n);
  g->scratch += 4 * n;
}
extern "C" REX_FUNC(sub_8261AF78) {
  const u32 from = g->R(ctx.r4.u32 + 4), n = g->R(ctx.r4.u32 + 8) - from;
  std::memcpy(base + g->R(ctx.r3.u32 + 4), base + from, n);
}
extern "C" REX_FUNC(sub_8261B770) {}  // the sort
extern "C" REX_FUNC(__imp__sub_8261B070) {
  std::lock_guard<std::mutex> l(g_mu);
  const bool ok = g->vertices != 0;
  if (ok && g->vertices != 0xFFFFFFFF) g->vertices--;
  if (ok) g->m.W32(g->R(ctx.r3.u32), kMisc + 0x9000);  // (the buffer the recorder holds)
  g->m.W32(ctx.r4.u32, 0x777), g->m.W32(ctx.r4.u32 + 4, kMisc + 0x8000);
  ctx.r3.u64 = ok;
}
extern "C" REX_FUNC(sub_8261B130) {  // the picture's vertices
  const u32 state = ctx.r3.u32, out = ctx.r5.u32;
  ctx.r3.u64 = state, ctx.r4.u64 = ctx.r1.u32 - 64, ctx.r5.u64 = 80;
  sub_8261B070(ctx, base);
  g->m.W32(out, 0x777);
}
extern "C" REX_FUNC(sub_8262CFA8) {}
extern "C" REX_FUNC(sub_82765048) {  // the done event
  std::lock_guard<std::mutex> l(g_mu);
  g_cv.notify_all();
}
extern "C" REX_FUNC(sub_827658F0) { std::this_thread::yield(); }
extern "C" REX_FUNC(sub_82657AA8) {  // the start semaphore
  std::unique_lock<std::mutex> l(g_mu);
  g_cv.wait(l, [] { return g_start > 0; });
  --g_start;
  ctx.r3.u64 = 0;
}
extern "C" REX_FUNC(sub_82631D40) {  // a job from the queue
  std::lock_guard<std::mutex> l(g_mu);
  ctx.r3.u64 = !g->queue.empty();
  if (g->queue.empty()) return;
  for (u32 i = 0; i < 3; i++) g->m.W32(ctx.r1.u32 + 88 + 4 * i, g->queue.front()[i]);
  g->queue.erase(g->queue.begin());
  g->m.W32(kQueued, g->R(kQueued) - 1);
}
namespace {
REX_FUNC(LayerJob) {  // sub_82471A18
  const u32 job = ctx.r3.u32;
  ctx.r5.u64 = g->R(job + 172), ctx.r3.u64 = g->R(job + 168);
  (g->ports ? sub_8261AE30 : gen_sub_8261AE30)(ctx, base);
}
REX_FUNC(OtherJob) { Op(base, ctx.r4.u32, 67, 4000, 0); }  // a recorder of the game's that looks at no end
}  // namespace

// The frame's start: the workers' lists opened, the workers woken
extern "C" REX_FUNC(__imp__sub_82631A50) {
  EXPECT(ctx.r3.u32 == 0x4D4D, "82631A50 gets its own argument (%08X)", ctx.r3.u32);
  const u32 subs = g->R(g->R(lc::kFrameListsGlobal) + 4);
  for (u32 i = 0; i < g->R(lc::kWorkersGlobal); i++) {
    ctx.r3.u64 = kRecorders + 480 * i + 436, ctx.r4.u64 = g->R(subs + 4 * i);
    if (ctx.r4.u32) gen_sub_8261A6B0(ctx, base);
  }
  g->m.W32(kDone, 0), g->m.W32(kFlag, 0);
  std::lock_guard<std::mutex> l(g_mu);
  g_start += (int)g->R(lc::kWorkersGlobal);
  g_cv.notify_all();
}
extern "C" REX_FUNC(__imp__sub_82624AB0) {
  ctx.r3.u64 = 0x4D4D;
  sub_82631A50(ctx, base);
  for (u32 i = 0; i < g->jobs; i++) {  // (sub_82631570: the call with handle 0, then the job)
    std::lock_guard<std::mutex> l(g_mu);
    g->m.W32(kMainList + 12 * i, 78 << 16 | 12), g->m.W32(kMainList + 12 * i + 4, 0), g->m.W32(kMainList + 12 * i + 8, 0);
    g->queue.push_back({kMainList + 12 * i, g->R(kJobRows + 8 * i), kPass});
    g->m.W32(kQueued, g->R(kQueued) + 1);
  }
  g->m.W32(kFlag, 1);
  {
    std::unique_lock<std::mutex> l(g_mu);
    g_cv.wait(l, [] { return g->R(kDone) == g->R(lc::kWorkersGlobal); });
  }
  for (u32 i = 0; i < g->R(lc::kWorkersGlobal); i++) {
    ctx.r3.u64 = kRecorders + 480 * i + 436;
    gen_sub_8261A720(ctx, base);
  }
}
extern "C" REX_FUNC(sub_8261A6B0) { gen_sub_8261A6B0(ctx, base); }
extern "C" REX_FUNC(sub_8261A720) { gen_sub_8261A720(ctx, base); }
extern "C" REX_FUNC(sub_8261B508) { gen_sub_8261B508(ctx, base); }
// (linked with offscreen.cpp and drawlayers.cpp, whose game calls no frame here makes)
#define X(n) extern "C" REX_FUNC(n) { EXPECT(false, #n " called"); }
X(sub_825FC4B0) X(sub_825FC588) X(sub_8222BCC8) X(sub_826151C0) X(sub_82615228) X(sub_823D2648) X(__imp__sub_82472688)
X(__imp__RtlEnterCriticalSection) X(__imp__RtlLeaveCriticalSection)
#undef X
namespace hod::behaviour {
bool SpriteDrawHooked() { return false; }
}

namespace {

struct Game {
  World w;
  std::vector<std::thread> threads;
  std::vector<std::vector<u32>> want;  // each job's pictures
  u32 pics = 0, workers;
  explicit Game(bool ports, u32 n_workers = kWorkers) : workers(n_workers) {
    g = &w;
    w.ports = ports;
    g_start = 0;
    GuestMem& m = w.m;
    m.Map(0x8291C000, 0x2000), m.Map(kTable, 0x100000), m.Map(kRecorders, 0x10000), m.Map(kMisc, 0x100000);
    m.Map(kPics, 0xE000000), m.Map(kVectors, 0x2000000), m.Map(kScratch, 0x4000000), m.Map(kStacks, 0x100000);
    m.Map(kMainList, 0x10000), m.Map(kMem, kMemSize);
    m.W32(rl::kTableGlobal, kTable), m.W32(lc::kRecordersGlobal, kRecorders), m.W32(lc::kWorkersGlobal, workers);
    m.W32(lc::kPassesGlobal, kPassTable), m.W32(kJobVtable, lc::kLayerJob), m.W32(kJobVtable + 4, 0x11112222);
    for (const u32 head : {lc::kFreeLists, lc::kFreeObjects}) m.W32(head, head + 64), m.W32(head + 4, head + 64);
    // the two sets of frame lists
    for (u32 s = 0; s < 2; s++) {
      m.W32(kFrameSets + 8 * s + 4, kFrameSets + 0x40 + 0x20 * s);
      for (u32 i = 0; i < workers; i++) m.W32(kFrameSets + 0x40 + 0x20 * s + 4 * i, w.Make(8 << 20));
    }
    // one pass: {entry -> pass}, its jobs
    m.W32(kPassTable + 52, kPassTable + 0x80), m.W32(kPassTable + 56, kPassTable + 0x84);
    m.W32(kPassTable + 0x80, kPassTable + 0x90), m.W32(kPassTable + 0x90, kPass);
    m.W32(kPass + 316, 1), m.W32(kPass + 4, kJobRows), m.W32(kPass + 8, kJobRows);
    gen_harness::g_resolve = [](u32 a) -> PPCFunc* {
      return a == lc::kLayerJob ? &LayerJob : a == 0x11112222 ? &OtherJob : nullptr;
    };
    m.W32(kFlag, 1);
    for (u32 i = 0; i < workers; i++)
      threads.emplace_back([this, i] {
        PPCContext c = NewContext(kStacks + 0x10000 * (i + 1) - 0x100);
        c.r3.u64 = kRecorders + 480 * i;
        (w.ports ? sub_82631E58 : gen_sub_82631E58)(c, w.b());
      });
    Wait();  // (as sub_826317C8: each worker has started)
  }
  ~Game() {
    {
      std::lock_guard<std::mutex> l(g_mu);
      w.m.W32(kQuit, 1);
      g_start = (int)workers;
      g_cv.notify_all();
    }
    for (auto& t : threads) t.join();
  }
  void Wait() {
    while (__atomic_load_n(reinterpret_cast<u32*>(w.b() + kDone), __ATOMIC_ACQUIRE) != __builtin_bswap32(workers))
      std::this_thread::yield();
  }
  void Clear() { w.jobs = 0, want.clear(), pics = 0, w.m.W32(kPass + 8, kJobRows), w.scratch = kScratch; }
  u32 Job(u32 vtable) {
    const u32 i = w.jobs++, job = kJobs + 0x100 * i;
    w.m.W32(kJobRows + 8 * i, job), w.m.W32(job, vtable), w.m.W32(job + 32, 0);
    w.m.W32(kPass + 8, kJobRows + 8 * w.jobs);
    want.emplace_back();
    return job;
  }
  // a job with n pictures of `textures` textures, `samplers`, `constants`
  void Layer(u32 n, u32 textures, u32 samplers, u32 constants, bool indexed = false) {
    const u32 job = Job(kJobVtable), layer = job + 0x40, vec = job + 0x60, data = kVectors + pics * 4;
    w.m.W32(layer + 4, 7), w.m.W32(layer + 8, 3), w.m.W32(layer + 12, 9);
    w.m.W32(job + 168, layer), w.m.W32(job + 172, vec);
    for (u32 i = 0; i < n; i++) {
      const u32 p = kPics + pics * kPicSize;
      w.m.W32(data + 4 * i, p);
      w.m.W32(p + kMaterial + 4, (1u << textures) - 1);
      w.m.W32(p + kMaterial + 8, constants << 16);
      w.m.W32(p + kMaterial + 12, 0);
      for (u32 t = 0; t < 8; t++) w.m.W32(p + kMaterial + 144 + 20 * t, 0);
      w.m.W32(p + 388, 0), w.m.W32(p + 400, 20), w.m.W32(p + 404, kPicBase + pics);  // (op 14 names the picture)
      w.m.W32(p + 408, ((1u << samplers) - 1) << 2 | (indexed ? 0x200 : 0)), w.m.W32(p + 416, 4), w.m.W32(p + 420, 6);
      w.m.W32(p + 428, kMisc + 0xA000);
      want.back().push_back(kPicBase + pics++);
    }
    w.m.W32(vec + 4, data), w.m.W32(vec + 8, data + 4 * n), w.m.W32(vec + 12, data + 4 * n);
  }
  void Frame(u32 set) {
    w.m.W32(lc::kFrameIndexGlobal, set), w.m.W32(lc::kFrameListsGlobal, kFrameSets + 8 * set);
    for (u32 i = 0; i < workers; i++)  // (sub_82624928: the set's lists empty)
      if (const u32 h = w.R(kFrameSets + 0x40 + 0x20 * set + 4 * i)) w.m.W32(w.Entry(h) + 8, 0);
    w.scratch = kScratch;
    w.bad_locks = 0;
    PPCContext c = NewContext(kStacks + 0xF0000);
    sub_82624AB0(c, w.b());
    EXPECT(w.bad_locks == 0, "no list opened twice (%u)", w.bad_locks);
    for (auto& [h, l] : w.lists) EXPECT(l.locks == 0 && l.refs <= 1, "list %08X closed (%d, %d)", h, l.locks, l.refs);
  }
  u32 depth = 0;
  // the pictures of each job as playback meets them
  std::vector<std::vector<u32>> Play() {
    std::vector<std::vector<u32>> out;
    depth = 0;
    for (u32 j = 0; j < w.jobs; j++) {
      std::vector<u32> got;
      std::vector<std::pair<u32, u32>> calls;  // {place, list}
      const auto call = [&](u32 h, u32 offset) {  // (sub_82624F00: handle 0 and an empty list are passed over)
        if (h == 0 || w.R(w.Entry(h)) != h || w.R(w.Entry(h) + 8) == 0) return;
        for (auto& c : calls) EXPECT(c.second != h, "list %08X plays inside itself (the game would hang)", h);
        calls.push_back({w.R(w.Entry(h) + 24) + offset, h});
        depth = std::max(depth, (u32)calls.size() + 1);
      };
      call(w.R(kMainList + 12 * j + 4), w.R(kMainList + 12 * j + 8));
      u64 steps = 0;
      while (!calls.empty() && ++steps < 50000000) {
        auto& [at, h] = calls.back();
        const u32 head = w.R(at), op = head >> 16, a = w.R(at + 4), b = w.R(at + 8);
        if (at >= w.R(w.Entry(h) + 24) + w.R(w.Entry(h) + 8) || (head & 0xFFFF) == 0) {
          EXPECT(false, "playback ran out of list %08X", h);
          return out;
        }
        at += head & 0xFFFF;
        if (op == 78) call(a, b);
        else if (op == 79) calls.pop_back();
        else if (op == 14 && a >= kPicBase) got.push_back(a);
      }
      out.push_back(got);
    }
    return out;
  }
  u32 Used(u32 h) { return w.R(w.Entry(h) + 8); }
};

}  // namespace

int main() {
  std::setvbuf(stdout, nullptr, _IONBF, 0);
  {  // ---- an ordinary frame: the same bytes as the game's own worker and recorder (one worker: one order)
    Game* games[2];
    std::vector<u8> bytes[2];
    for (u32 k = 0; k < 2; k++) {
      games[k] = new Game(k == 0, 1);
      Game& x = *games[k];
      x.Layer(300, 1, 2, 2), x.Job(kJobVtable + 4), x.Layer(0, 1, 0, 1), x.Layer(700, 3, 0, 4, true), x.Layer(5, 8, 4, 0);
      x.Frame(0);
      const u32 h = x.w.R(kFrameSets + 0x40), at = x.w.R(x.w.Entry(h) + 24);
      bytes[k].assign(x.w.b() + at, x.w.b() + at + x.Used(h));
      bytes[k].insert(bytes[k].end(), x.w.b() + kMainList, x.w.b() + kMainList + 12 * x.w.jobs);
      EXPECT(x.Play() == x.want && x.w.made.size() == 2, "an ordinary frame plays (%u lists)", (u32)x.w.made.size());
      EXPECT(x.depth == 2, "  main list, sub-list");
      delete games[k];
    }
    EXPECT(bytes[0].size() > 400000 && bytes[0] == bytes[1], "the same bytes as the game's (%zu, %zu)", bytes[0].size(),
           bytes[1].size());
  }
  {  // ---- a picture never records more than PictureBytes says
    Game x(true, 1);
    for (const bool indexed : {false, true})
      for (u32 t = 0; t <= 8; t++)
        for (u32 s = 0; s <= 4; s++)
          for (u32 c : {0u, 1u, 2u, 30u, 224u}) {
            x.Clear();
            x.Layer(2, t, s, c, indexed);
            x.Frame(0);
            const u32 both = x.Used(x.w.R(kFrameSets + 0x40)) - 520 - 8 - 8 - 8 - 4;  // (the job's, the layer's, its return)
            const u32 most = lc::PictureBytes(x.w.b(), kPics);
            EXPECT(both <= 2 * most && both + 2 * 300 > 2 * most, "%u textures, %u samplers, %u constants: %u of %u", t, s,
                   c, both / 2, most);
          }
  }
  {  // ---- 40,000 pictures in one layer, with others, on four workers, both sets again and again
    Game x(true);
    const u32 boot = (u32)x.w.made.size();
    for (u32 f = 0; f < 12; f++) {
      x.Clear();
      x.Layer(900, 1, 1, 2), x.Layer(40000, 1, 1, 2), x.Job(kJobVtable + 4), x.Layer(2000, 2, 1, 2), x.Layer(3, 1, 0, 2);
      x.Frame(f & 1);
      const auto got = x.Play();
      EXPECT(got == x.want, "frame %u: every picture of every job, in order", f);
      EXPECT(x.depth == 3, "  playback's depth (%u: main list, trunk, further list)", x.depth);
    }
    EXPECT(hod::leftout::g_frames == 0, "  none left out");
    EXPECT(lc::Lists(0) == lc::Lists(1) && x.w.made.size() == boot + 2 * lc::Lists(0),
           "  %u further lists a set, made once (%zu made)", lc::Lists(0), x.w.made.size() - boot);
    EXPECT(lc::MostPictures() == 42903, "  %u pictures seen", lc::MostPictures());
    // what a mod's draws are asked by (bh_drawroom.h)
    const u32 frames = lc::Frames();
    x.Frame(0), x.Frame(1);
    EXPECT(lc::Frames() == frames + 2 && lc::LastVertexBytes() == 42903 * 80, "  its vertex bytes (%llu)",
           (unsigned long long)lc::LastVertexBytes());
    EXPECT(lc::ReadyBytes() >= lc::LastBytes() && lc::ReadyBytes() < lc::ListBytes() / 2 + (8 << 20),
           "  the lists hold it (%llu of %llu)", (unsigned long long)lc::LastBytes(), (unsigned long long)lc::ReadyBytes());
    // a further list the game freed on its own: another one takes its place, nothing is called that is not there
    {
      const u32 lists = lc::Lists(0), gone = x.w.made[boot], made = (u32)x.w.made.size();
      x.w.m.W32(x.w.Entry(gone), 0);
      x.Frame(0), x.Frame(1);
      EXPECT(x.Play() == x.want && lc::Lists(0) == lists && x.w.made.size() == made + 1, "a freed list is replaced (%u, %zu)",
             lc::Lists(0), x.w.made.size() - made);
      x.Frame(0);
      EXPECT(x.Play() == x.want && hod::leftout::g_frames == 0, "  and its set draws every picture");
    }
    // the stage ends: they go back once a frame does not need them
    const u32 extra = 2 * lc::Lists(0);
    lc::StageEnd();
    x.Frame(0);  // (a last big frame)
    EXPECT(x.w.freed == 0 && x.Play() == x.want, "  kept while a frame needs them");
    x.Clear();
    x.Layer(500, 1, 1, 2);
    lc::StageStart();  // (the next stage, its first frames small: it keeps what is there)
    x.Frame(0), x.Frame(1);
    EXPECT(x.w.freed == 0 && 2 * lc::Lists(0) == extra && x.Play() == x.want, "  kept by the next stage (%u freed)", x.w.freed);
    lc::StageEnd();
    for (u32 f = 0; f < 4; f++) {
      x.Frame(f & 1);
      EXPECT(x.Play() == x.want, "  a small frame");
    }
    EXPECT(x.w.freed == extra && lc::Lists(0) + lc::Lists(1) == 0, "  given back (%u of %u)", x.w.freed, extra);
    x.Frame(0), x.Frame(1);
    EXPECT(lc::ReadyBytes() > (6u << 20) && lc::ReadyBytes() < (7u << 20), "  a worker's own list is left (%llu)",
           (unsigned long long)lc::ReadyBytes());
  }
  {  // stand-ins of sprites outside the screen (offscreen.h): passed over, every other picture in its place
    Game x(true);
    x.Layer(5000, 1, 1, 4);
    std::vector<u32> kept;
    const u32 vec = kVectors;
    for (u32 i = 0; i < 5000; i++) {
      const u32 p = x.w.R(vec + 4 * i);
      if (i == 0 || i == 4999 || i % 3 == 0) x.w.m.W32(p + 408, hod::offscreen::kStandIn);
      else kept.push_back(x.want[0][i]);
    }
    x.want[0] = kept;
    x.Frame(0);
    EXPECT(x.Play() == x.want, "a layer with stand-ins: the others in order, none of them recorded");
  }
  {  // ---- far more lists than playback has places: 200,000 pictures of 8 textures on one worker
    Game x(true, 1);
    x.Layer(200000, 8, 4, 4), x.Layer(10, 1, 0, 1);
    x.Frame(0);
    EXPECT(x.Play() == x.want, "200000 pictures");
    EXPECT(x.depth == 3 && lc::Lists(0) > 8, "  over %u further lists, depth %u", lc::Lists(0), x.depth);
    EXPECT(hod::leftout::g_frames == 0, "  none left out");
    lc::StageEnd();
    x.Clear();
    x.Frame(0), x.Frame(1);
  }
  {  // ---- no memory at all for further lists: what fits is drawn, the rest counted, the other jobs whole
    Game x(true, 1);
    x.w.biggest = 0;
    x.Layer(40000, 1, 1, 2), x.Job(kJobVtable + 4), x.Layer(50, 1, 1, 2);
    x.Frame(0);
    const auto got = x.Play();
    const u32 total = (u32)(got[0].size() + got[2].size());
    EXPECT(got[0].size() > 18000 && got[0].size() < 40000, "no memory: %zu of 40000 drawn", got[0].size());
    EXPECT(std::equal(got[0].begin(), got[0].end(), x.want[0].begin()), "  the first ones, in order");
    EXPECT(hod::leftout::g_worst == 40050 - total, "  the rest counted (%u)", hod::leftout::g_worst.load());
    EXPECT(x.Used(x.w.R(kFrameSets + 0x40)) > (7u << 20) && x.depth == 2, "  the reserve left for the other recorders");
    // memory comes back: whole again after the next try
    x.w.biggest = 0xFFFFFFFF;
    for (u32 f = 0; f < 124; f++) x.Frame(f & 1);
    EXPECT(x.Play() == x.want, "  with memory again everything is drawn");
    lc::StageEnd();
    x.Clear();
    x.Frame(0), x.Frame(1);
  }
  {  // ---- the lists leave the game some free pages: as without memory, until there is more
    static uint64_t pages;
    Game x(true, 1);
    pages = lc::kLeavePages + lc::kLeastList - 1;
    lc::g_free_pages = [] { return pages; };
    x.Layer(40000, 1, 1, 2), x.Job(kJobVtable + 4), x.Layer(50, 1, 1, 2);
    x.Frame(0);
    EXPECT(lc::Lists(0) == 0 && x.Play()[0].size() < 40000, "too few pages: no further list");
    pages = 1ull << 30;
    for (u32 f = 0; f < 124; f++) x.Frame(f & 1);
    EXPECT(x.Play() == x.want, "  with enough everything is drawn");
    lc::g_free_pages = nullptr;
    lc::StageEnd();
    x.Clear();
    x.Frame(0), x.Frame(1);
  }
  {  // ---- only smaller blocks left: smaller lists
    Game x(true);
    x.w.biggest = 3 << 20;
    x.Layer(40000, 1, 1, 2), x.Layer(20000, 1, 1, 2);
    x.Frame(1);
    EXPECT(x.Play() == x.want && hod::leftout::g_frames == 0, "lists of 2 MiB: every picture (%u lists)", lc::Lists(1));
    lc::StageEnd();
    x.Clear();
    x.Frame(0), x.Frame(1);
  }
  {  // ---- some memory: partly; a worker without any list of its own leaves its job out
    Game x(true, 1);
    x.w.budget = 17 << 20;
    x.Layer(90000, 1, 1, 2);
    x.Frame(0);
    const auto got = x.Play();
    EXPECT(got[0].size() > 40000 && got[0].size() + hod::leftout::g_worst == 90000, "memory for two more: %zu drawn",
           got[0].size());
    EXPECT(std::equal(got[0].begin(), got[0].end(), x.want[0].begin()), "  in order");
    lc::StageEnd();
    x.Clear();
    x.Frame(0), x.Frame(1);
  }
  {
    Game x(true, 1);
    EXPECT(lc::Lists(0) + lc::Lists(1) == 0, "nothing kept from the stage before");
    x.w.m.W32(kFrameSets + 0x40, 0), x.w.m.W32(kFrameSets + 0x60, 0);  // (the setup could not make the worker's list)
    x.w.biggest = 0;
    x.Layer(20, 1, 1, 2);
    x.Frame(0);
    EXPECT(x.Play()[0].empty() && hod::leftout::g_worst == 20, "no list at all: its pictures counted, no crash");
    x.w.biggest = 0xFFFFFFFF;
    x.Frame(1);
    EXPECT(x.Play() == x.want, "  with memory the job begins in a further list");
    x.w.m.W32(kFrameSets + 0x40, x.w.made[0]), x.w.m.W32(kFrameSets + 0x60, x.w.made[1]);
    lc::StageEnd();
    x.Clear();
    x.Frame(0), x.Frame(1);
  }
  {  // ---- the vertex buffers full: counted
    Game x(true, 1);
    x.w.vertices = 30;
    x.Layer(50, 1, 1, 2);
    x.Frame(0);
    EXPECT(x.Play()[0].size() == 30 && hod::leftout::g_worst == 20, "vertex buffers full: 20 counted (%u)",
           hod::leftout::g_worst.load());
    lc::StageEnd();
  }
  std::printf("%s: command list chains (%d failures)\n", g_fail ? "FAIL" : "PASS", g_fail);
  return g_fail ? 1 : 0;
}
