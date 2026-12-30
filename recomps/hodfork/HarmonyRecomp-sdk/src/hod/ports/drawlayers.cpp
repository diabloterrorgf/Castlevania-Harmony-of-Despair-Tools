// openhod: the renderer's scene layers hold as many pictures as guest memory allows (drawlayers.h).
#include "drawlayers.h"
#include "../guestaddr.h"

#include <algorithm>
#include <atomic>
#include <cstring>
#include <mutex>
#include <thread>
#include <vector>

#include "leftout.h"
#include "offscreen.h"
#include "port_common.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#else
#include <rex/ppc/hook.h>
#include "harmonyrecomp_funcs.h"
#endif

using hod::port::L32;
using hod::port::L8;
using hod::port::S32;

namespace hod::drawlayers {

namespace {
std::atomic<uint32_t> g_high{0};
std::atomic<bool> g_past_logged{false};

// Puts `value` at the end of the game's vector of 4-byte values at `vec` (+4 begin, +8 end, +12 capacity). A full one
// grows as the game's does (half as much again), but the new block is taken first: without memory the vector stays as
// it was and the answer is false (the game's growth writes through the failed allocation).
template <typename Alloc, typename Free>
bool PushBack(uint8_t* base, uint32_t vec, uint32_t value, Alloc alloc, Free release) {
  const uint32_t begin = L32(base, vec + 4), end = L32(base, vec + 8), cap_end = L32(base, vec + 12);
  const uint32_t size = begin ? (end - begin) / 4 : 0, cap = begin ? (cap_end - begin) / 4 : 0;
  if (size < cap) {
    S32(base, end, value);
    S32(base, vec + 8, end + 4);
    return true;
  }
  if (size >= kMostEntries) return false;
  const uint32_t want = std::min(std::max(cap + cap / 2, size + 1), kMostEntries);
  const uint32_t block = alloc(want * 4);
  if (block == 0) return false;
  if (size != 0) std::memcpy(::hod::GuestAt(base, block), ::hod::GuestAt(base, begin), size_t(size) * 4);
  S32(base, block + size * 4, value);
  if (begin != 0) release(begin);
  S32(base, vec + 4, block);
  S32(base, vec + 8, block + (size + 1) * 4);
  S32(base, vec + 12, block + want * 4);
  return true;
}

// A layer's stand-ins (drawlayers.h): slots of 64 bytes in blocks of the entries' heap, kept from frame to frame. The
// first `used` slots are this frame's, in the order the list has them.
inline constexpr uint32_t kSlot = 64, kSlotEntry = 24, kBlockSlots = 1024;
struct alignas(64) Layer {
  std::atomic<bool> busy{false};
  uint32_t used = 0;
  std::vector<uint32_t> blocks;  // (guest addresses, on 64 bytes)

  uint32_t Entry(uint32_t i) const { return blocks[i / kBlockSlots] + i % kBlockSlots * kSlot + kSlotEntry; }
};
Layer g_layers[kLayers];

// Held for a few stores; for the length of an allocation when a list or the stand-ins' blocks grow.
class Hold {
 public:
  explicit Hold(Layer& l) : l_(l) {
    for (uint32_t spins = 0; l_.busy.exchange(true, std::memory_order_acquire);)
      while (l_.busy.load(std::memory_order_relaxed))
        if (++spins % 256 == 0) std::this_thread::yield();
  }
  ~Hold() { l_.busy.store(false, std::memory_order_release); }
  Hold(const Hold&) = delete;
  Hold& operator=(const Hold&) = delete;

 private:
  Layer& l_;
};
uint32_t StandInPic(uint32_t entry) { return entry + 8 - offscreen::kPicFlags; }
}  // namespace

uint32_t RemoveAll(uint8_t* base, uint32_t begin, uint32_t end, const uint32_t* pics, uint32_t count) {
  // the usual frame: the vector holds what the layer pushed and nothing else
  if ((end - begin) / 4 == count) {
    uint32_t i = 0;
    while (i < count && pics[i] != 0 && L32(base, begin + i * 4) == pics[i]) i++;
    if (i == count) return begin;
  }
  std::vector<uint32_t> set;
  set.reserve(count);
  for (uint32_t i = 0; i < count; i++)
    if (pics[i] != 0) set.push_back(pics[i]);  // (sub_8261BF30 does nothing for a 0 picture)
  std::sort(set.begin(), set.end());
  set.erase(std::unique(set.begin(), set.end()), set.end());
  uint32_t out = begin;
  for (uint32_t at = begin; at < end; at += 4) {
    const uint32_t p = L32(base, at);
    if (std::binary_search(set.begin(), set.end(), p)) continue;
    if (out != at) S32(base, out, p);
    out += 4;
  }
  return out;
}

uint32_t HighWater() { return g_high.load(std::memory_order_relaxed); }

}  // namespace hod::drawlayers

namespace dl = hod::drawlayers;

// The pictures left out of a layer whose flag asks for their release: {layer, picture}. The game releases a flagged one
// at the layer's clear, and its caller may still use it until then; these wait for the same clear.
static std::mutex g_unlisted_mu;
static std::vector<std::pair<uint32_t, uint32_t>> g_unlisted;
static void ReleaseUnlisted(PPCContext& ctx, uint8_t* base, uint32_t layer);

void hod::drawlayers::NewLaunch() {
  std::lock_guard<std::mutex> lock(g_unlisted_mu);
  g_unlisted.clear();
  for (Layer& l : g_layers) l.used = 0, l.blocks.clear();
}

extern "C" REX_FUNC(__imp__sub_82472688);
#if defined(HOD_PORT_TEST)
extern "C" REX_FUNC(sub_825FC4B0);
extern "C" REX_FUNC(sub_8222BCC8);
extern "C" REX_FUNC(sub_825FC588);
extern "C" REX_FUNC(sub_826151C0);
extern "C" REX_FUNC(sub_82615228);
#endif

// sub_8261BE98(draw vector, picture): a picture joins a layer's draw vector. The game's, except that a full vector
// grows (the game drops the picture; its own growth right behind that test is never reached). Threads: drawlayers.h.
PORT_FUNC(sub_8261BE98) {
  const uint32_t vec = ctx.r3.u32, pic = ctx.r4.u32;
  if (pic == 0) return;
  const uint64_t lr = ctx.lr;
  const bool in = dl::PushBack(
      base, vec, pic,
      [&](uint32_t bytes) {
        ctx.r3.u64 = bytes;
        ctx.r4.u64 = 4;
        ctx.lr = 0x8261C0DC;
        sub_826151C0(ctx, base);
        return ctx.r3.u32;
      },
      [&](uint32_t block) {
        ctx.r3.u64 = block;
        ctx.lr = 0x8261C160;
        sub_82615228(ctx, base);
      });
  if (!in) hod::leftout::Add(hod::leftout::kVector, 1);
  ctx.lr = lr;
}

bool hod::drawlayers::AddStandIn(PPCContext& ctx, uint8_t* base, uint32_t layer, uint32_t depth, float x, float y, float z,
                                 float r) {
  const uint32_t list = L32(base, kRendererGlobal) + kLayerFirst + kLayerSize * layer;
  const uint64_t lr = ctx.lr;
  const auto alloc = [&](uint32_t bytes) {
    ctx.r3.u64 = L32(base, kEntryHeapGlobal);
    ctx.r4.u64 = bytes;
    ctx.r5.u64 = 0;
    ctx.lr = 0x824724D0;
    sub_825FC4B0(ctx, base);
    return ctx.r3.u32;
  };
  const auto release = [&](uint32_t block) {
    ctx.r3.u64 = block;
    ctx.lr = 0x82391834;
    sub_825FC588(ctx, base);
  };
  Layer& l = g_layers[layer];
  uint32_t entry = 0;
  {
    const Hold hold(l);
    if (l.used == l.blocks.size() * kBlockSlots) {
      if (const uint32_t block = alloc(kBlockSlots * kSlot + kSlot - 1)) l.blocks.push_back((block + kSlot - 1) & ~(kSlot - 1));
    }
    if (l.used < l.blocks.size() * kBlockSlots) {
      entry = l.Entry(l.used);
      if (PushBack(base, list, entry, alloc, release))
        l.used++;
      else
        entry = 0;
    }
  }
  ctx.lr = lr;
  if (entry == 0) return false;
  // Its place in the list is its own now, and nobody reads the list before the objects have drawn: filled without the
  // lock. The entry, then the "picture" from its +408 on; of what would lie before that only the corner count +392 is
  // ever read (the push sub_82472548 scales a fixed layer's corners).
  const uint32_t pic = StandInPic(entry);
  S32(base, pic + 392, 0);
  S32(base, entry, pic);
  S32(base, entry + 4, 0);  // not to be released
  S32(base, pic + offscreen::kPicFlags, offscreen::kStandIn);
  S32(base, pic + offscreen::kPicDepth, depth);
  S32(base, pic + offscreen::kPicCorners, 1);
  S32(base, pic + offscreen::kPicIndices, 0);
  const float circle[4] = {x, y, z, r};
  for (uint32_t i = 0; i < 4; i++) {
    uint32_t v;
    std::memcpy(&v, &circle[i], 4);
    S32(base, pic + offscreen::kPicCircle + 4 * i, v);
  }
  return true;
}

// sub_82472478(picture, layer, flag): adds a picture to a scene layer: an 8-byte entry {picture, flag} at the end of
// the layer's list. The game's without its 4096 (drawlayers.h). Without memory for the entry or for the list's growth
// the picture is left out and counted; the game adds a 0 entry, which its push and clear read through, and its growth
// writes through the failed block. A flagged picture left out is released at the layer's clear, as a listed one is. The
// caller (sub_82472DC8) holds the layer's lock; AddStandIn does not take that one, so both take the port's own.
PORT_FUNC(sub_82472478) {
  const uint32_t pic = ctx.r3.u32, layer = ctx.r4.u32, flag = ctx.r5.u32;
  const uint32_t list = L32(base, dl::kRendererGlobal) + dl::kLayerFirst + dl::kLayerSize * layer;
  const uint64_t lr = ctx.lr;
  const auto alloc = [&](uint32_t bytes) {
    ctx.r3.u64 = L32(base, dl::kEntryHeapGlobal);
    ctx.r4.u64 = bytes;
    ctx.r5.u64 = 0;
    ctx.lr = 0x824724D0;
    sub_825FC4B0(ctx, base);
    return ctx.r3.u32;
  };
  const auto release = [&](uint32_t block) {
    ctx.r3.u64 = block;
    ctx.lr = 0x82391834;
    sub_825FC588(ctx, base);
  };
  const uint32_t entry = alloc(8);
  if (entry != 0) {
    S32(base, entry, pic);
    hod::port::S8(base, entry + 4, static_cast<uint8_t>(flag));
  }
  const bool in = entry != 0 && [&] {
    const dl::Hold hold(dl::g_layers[layer]);
    return dl::PushBack(base, list, entry, alloc, release);
  }();
  if (!in) {
    if (entry != 0) release(entry);
    hod::leftout::Add(hod::leftout::kLayer, 1);
    if (static_cast<uint8_t>(flag) != 0 && pic != 0) {
      std::lock_guard<std::mutex> lock(g_unlisted_mu);
      g_unlisted.emplace_back(layer, pic);
    }
  }
  ctx.lr = lr;
}

// sub_82472688(renderer, layer list, layer): the frame's clear of a layer. The game's clear up to kStockCap pictures;
// past that, or with stand-ins among them (which the game's would free), the draw vector in one pass, then the entries
// released and freed in order as the game does. The stand-ins' slots are the next frame's again.
PORT_FUNC(sub_82472688) {
  const uint32_t renderer = ctx.r3.u32, list = ctx.r4.u32, layer = ctx.r5.u32;
  const uint32_t begin = L32(base, list + 4), end = L32(base, list + 8);
  const uint32_t n = end > begin ? (end - begin) / 4 : 0;
  const uint32_t vec = L32(base, renderer + (layer + 22) * 4);
  {
    uint32_t hw = dl::g_high.load(std::memory_order_relaxed);
    while (n > hw && !dl::g_high.compare_exchange_weak(hw, n, std::memory_order_relaxed)) {
    }
  }
  if (n > dl::kStockCap && !dl::g_past_logged.exchange(true))
    PORT_LOG("openhod: draw layers: layer %u held %u pictures in a frame (the game's cap is %u)", layer, n,
             dl::kStockCap);
  dl::Layer& own = dl::g_layers[layer];
  if ((n <= dl::kStockCap || vec == 0) && own.used == 0) {
    __imp__sub_82472688(ctx, base);
    ReleaseUnlisted(ctx, base, layer);
    return;
  }
  std::vector<uint32_t> entries(n), pics(n);  // (a stand-in's entry is 0 here: nothing to release or to free)
  for (uint32_t i = 0, next = 0; i < n; i++) {
    const uint32_t e = L32(base, begin + i * 4);
    if (next < own.used && e == own.Entry(next)) {  // (the list has them in the order of their slots)
      pics[i] = dl::StandInPic(e);
      next++;
      continue;
    }
    pics[i] = e ? L32(base, e) : 0;
    if (e != 0 && pics[i] != dl::StandInPic(e)) entries[i] = e;  // (no picture lies around its own entry)
  }
  own.used = 0;
  // the draw vector: every picture of the layer out, the rest in order (the stock removals' result)
  const uint32_t vbegin = vec ? L32(base, vec + 4) : 0, vend = vec ? L32(base, vec + 8) : 0;
  if (vbegin != 0 && vend > vbegin) {
    const uint32_t vnew = dl::RemoveAll(base, vbegin, vend, pics.data(), n);
    if (vnew != vend) S32(base, vec + 8, vnew);
  }
  const uint64_t lr = ctx.lr;
  // each entry: its picture released when flagged, the entry freed, its slot zeroed (the game's order)
  for (uint32_t i = 0; i < n; i++) {
    const uint32_t e = entries[i];
    if (e == 0) {  // a stand-in, or an entry the game could not allocate (the port makes none)
      S32(base, begin + i * 4, 0);
      continue;
    }
    if (L8(base, e + 4) != 0) {
      const uint32_t pic = L32(base, e);
      if (pic != 0) {
        ctx.r3.u64 = pic;
        ctx.lr = 0x824726EC;
        sub_8222BCC8(ctx, base);
      }
    }
    ctx.r3.u64 = e;
    ctx.lr = 0x824726F4;
    sub_825FC588(ctx, base);
    S32(base, begin + i * 4, 0);
  }
  S32(base, list + 8, begin);  // the list emptied (the game's erase of [begin, end))
  ctx.lr = lr;
  ReleaseUnlisted(ctx, base, layer);
}

static void ReleaseUnlisted(PPCContext& ctx, uint8_t* base, uint32_t layer) {
  std::vector<uint32_t> pics;
  {
    std::lock_guard<std::mutex> lock(g_unlisted_mu);
    if (g_unlisted.empty()) return;
    std::erase_if(g_unlisted, [&](const auto& u) { return u.first == layer && (pics.push_back(u.second), true); });
  }
  const uint64_t r3 = ctx.r3.u64, lr = ctx.lr;
  for (const uint32_t pic : pics) {
    ctx.r3.u64 = pic;
    ctx.lr = 0x824726EC;
    sub_8222BCC8(ctx, base);
  }
  ctx.r3.u64 = r3;
  ctx.lr = lr;
}
