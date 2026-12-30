// openhod: textures without the game's cap of 2048, and a texture that can't be had is left out (texpool.h).
#include "texpool.h"

#include <atomic>

#include "port_common.h"

using hod::port::L32;
using hod::port::S32;

extern "C" REX_FUNC(sub_82615138);  // (lock): takes a spin lock
extern "C" REX_FUNC(sub_826151C0);  // (bytes, align): the renderer's allocator, 0 when there is no memory
extern "C" REX_FUNC(sub_82615228);  // (block): gives it back
extern "C" REX_FUNC(sub_82615810);  // (width, height, levels, format, flags) -> a new texture's handle, or 0
extern "C" REX_FUNC(sub_82616260);  // (handle, &{pitch, bits}, mode): locks its picture; {0, 0} for no texture
extern "C" REX_FUNC(sub_82616390);  // (handle): unlocks it
extern "C" REX_FUNC(__imp__sub_82619718);
extern "C" REX_FUNC(__imp__sub_82619A18);
extern "C" REX_FUNC(__imp__sub_825B7DE8);

namespace hod::texpool {

namespace {

std::atomic<uint32_t> g_stand_in{0}, g_left_out{0}, g_most{0};
std::atomic<bool> g_said{false};
constexpr uint32_t kNamed = 32;  // log lines with a name per stage; the rest are counted

// Calls a guest function from a port: the caller's registers but r3 stay as they are.
uint32_t Guest(PPCContext& ctx, uint8_t* base, void (*f)(PPCContext&, uint8_t*), uint32_t r3, uint32_t r4 = 0,
               uint32_t r5 = 0, uint32_t r6 = 0, uint32_t r7 = 0) {
  PPCContext c = ctx;
  S32(base, ctx.r1.u32 - 160, ctx.r1.u32);
  c.r1.u64 = ctx.r1.u32 - 160;
  c.r3.u64 = r3;
  c.r4.u64 = r4;
  c.r5.u64 = r5;
  c.r6.u64 = r6;
  c.r7.u64 = r7;
  f(c, base);
  return c.r3.u32;
}

void MakeStandIn(PPCContext& ctx, uint8_t* base) {
  const uint32_t out = ctx.r1.u32 - 32;  // (below the caller's frame, above the one Guest makes: 160)
  const uint32_t handle = Guest(ctx, base, sub_82615810, 1, 1, 1, kFormat);
  if (handle != 0) {
    Guest(ctx, base, sub_82616260, handle, out, 4096);
    if (const uint32_t bits = L32(base, out + 4)) S32(base, bits, 0);
    Guest(ctx, base, sub_82616390, handle);
  } else {
    PORT_LOG("openhod: textures: the clear stand-in could not be made, a missing texture shows the game's own");
  }
  g_stand_in.store(handle, std::memory_order_release);
}

// The texture for a material whose own isn't there: the clear one, else the game's
uint32_t Instead(uint8_t* base) {
  const uint32_t handle = StandIn();
  if (Live(base, handle)) return handle;
  const uint32_t material = L32(base, kGameStandIn);
  return material ? L32(base, material + 4) : 0;
}

void Missing(uint8_t* base, const char* name, uint32_t hash) {
  const uint32_t n = g_left_out.fetch_add(1, std::memory_order_relaxed);
  if (n >= kNamed) return;
  const std::string what = name ? std::string(name) : port::Fmt("%08X", hash);
  PORT_LOG("openhod: textures: %.200s left out: no texture could be made (%u of %u in use)", what.c_str(),
           L32(base, kUsed), L32(base, kCount));
}

// How many textures are in use, looked at for each new material
void Count(uint8_t* base) {
  const uint32_t used = L32(base, kUsed), game = g_game_count.load(std::memory_order_relaxed);
  uint32_t most = g_most.load(std::memory_order_relaxed);
  while (used > most && !g_most.compare_exchange_weak(most, used, std::memory_order_relaxed)) {}
  if (game != 0 && used > game && !g_said.exchange(true, std::memory_order_relaxed))
    PORT_LOG("openhod: textures: %u in use, more than the game's %u", used, game);
}

// Under the materials' lock: kMore new ones on the list of free ones. False when there is no memory: the list is as it was.
bool Grow(PPCContext& ctx, uint8_t* base, uint32_t list) {
  const uint32_t first = L32(base, list + 4), count = (L32(base, list + 8) - first) / 4;
  const uint32_t room = (L32(base, list + 12) - first) / 4;
  const uint32_t made = Guest(ctx, base, sub_826151C0, kMore * kMaterial, 4);
  if (made == 0) return false;
  uint32_t to = first;
  if (room < count + kMore) {
    const uint32_t places = room * 2 > count + kMore ? room * 2 : count + kMore;
    to = Guest(ctx, base, sub_826151C0, places * 4, 4);
    if (to == 0) {
      Guest(ctx, base, sub_82615228, made);
      return false;
    }
    for (uint32_t i = 0; i < count; i++) S32(base, to + i * 4, L32(base, first + i * 4));
    S32(base, list + 4, to);
    S32(base, list + 12, to + places * 4);
    if (first) Guest(ctx, base, sub_82615228, first);
  }
  for (uint32_t i = 0; i < kMore; i++) {
    const uint32_t m = made + i * kMaterial;
    S32(base, m, 0);
    S32(base, m + 4, 0);
    S32(base, m + 8, 0);
    S32(base, to + (count + i) * 4, m);
  }
  S32(base, list + 8, to + (count + kMore) * 4);
  return true;
}

void KeepFree(PPCContext& ctx, uint8_t* base) {
  Guest(ctx, base, sub_82615138, kMaterialLock);
  const uint32_t materials = L32(base, kMaterials);
  if (materials) {
    const uint32_t list = materials + kFree, left = (L32(base, list + 8) - L32(base, list + 4)) / 4;
    if (left < kLow) Grow(ctx, base, list);
  }
  std::atomic_thread_fence(std::memory_order_release);
  S32(base, kMaterialLock, 0);
}

}  // namespace

bool Live(uint8_t* base, uint32_t handle) {
  const uint32_t pool = L32(base, kPool), index = handle & (kHandles - 1);
  return handle != 0 && pool != 0 && index < L32(base, kCount) && L32(base, pool + index * kRecord) == handle;
}

uint32_t LeftOut() { return g_left_out.load(std::memory_order_relaxed); }
uint32_t Most() { return g_most.load(std::memory_order_relaxed); }
uint32_t StandIn() { return g_stand_in.load(std::memory_order_acquire); }

void StageEnd() {
  const uint32_t most = g_most.exchange(0, std::memory_order_relaxed), game = g_game_count.load(std::memory_order_relaxed);
  if (game != 0 && most > game) PORT_LOG("openhod: textures: up to %u in the stage, more than the game's %u", most, game);
  if (const uint32_t n = g_left_out.exchange(0, std::memory_order_relaxed))
    PORT_LOG("openhod: textures: %u were left out since the last stage", n);
}

}  // namespace hod::texpool

namespace tp = hod::texpool;

// sub_82619718(count): the materials' setup (once, in the renderer's setup, the textures' pool is there), then the
// clear texture.
PORT_FUNC(sub_82619718) {
  tp::g_stand_in.store(0, std::memory_order_relaxed);  // (a new launch: the old one's handle is gone)
  __imp__sub_82619718(ctx, base);
  tp::MakeStandIn(ctx, base);
}

// sub_825B7DE8(texture, name, how): a loaded texture becomes the material of its name. Here the name is still known.
PORT_FUNC(sub_825B7DE8) {
  if (!tp::Live(base, ctx.r3.u32)) {
    tp::Missing(base, reinterpret_cast<const char*>(base + ctx.r4.u32), 0);
    ctx.r3.u64 = tp::Instead(base);
  }
  __imp__sub_825B7DE8(ctx, base);
}

// sub_82619A18(texture, name's hash) -> a new material, or 0. The caller keeps its own reference to the texture.
PORT_FUNC(sub_82619A18) {
  if (!tp::Live(base, ctx.r3.u32)) {
    const uint32_t instead = tp::Instead(base);
    tp::Missing(base, nullptr, ctx.r4.u32);
    if (instead == 0) {  // (not even the game's own: there is nothing to make a material of)
      ctx.r3.u64 = 0;
      return;
    }
    ctx.r3.u64 = instead;
  }
  tp::Count(base);
  tp::KeepFree(ctx, base);
  __imp__sub_82619A18(ctx, base);
}
