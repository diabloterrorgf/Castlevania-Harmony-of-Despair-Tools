// openhod: the game's per-frame render command lists, made big enough for the grown entity table (renderlists.h).
#include "renderlists.h"

#include <atomic>
#include <cstdlib>

#include "port_common.h"
#include "texpool.h"

using hod::port::L32;
using hod::port::S32;

namespace hod::renderlists {

namespace {
std::atomic<uint32_t> g_high_main{0}, g_high_sub{0};
std::atomic<bool> g_over_main{false}, g_over_sub{false}, g_near{false}, g_other{false};

void DefaultOverflow(uint32_t handle, uint32_t used, uint32_t cap) {
#if defined(HOD_PORT_TEST)
  PORT_LOG("openhod: render list overflow: list %08X recorded %u bytes, it holds %u", handle, used, cap);
  std::abort();
#else
  REX_CAT_FATAL(::rex::log::core,
                "openhod: render list overflow: list {:08X} recorded {} bytes, it holds {} (more drawing in one frame "
                "than the game's command lists hold)",
                handle, used, cap);
#endif
}
std::atomic<OverflowHandler> g_overflow{&DefaultOverflow};

void Raise(std::atomic<uint32_t>& high, uint32_t used) {
  uint32_t hw = high.load(std::memory_order_relaxed);
  while (used > hw && !high.compare_exchange_weak(hw, used, std::memory_order_relaxed)) {
  }
}
}  // namespace

uint32_t Scaled(uint32_t bytes) { return (bytes == 0 || bytes > kMaxBytes / kScale) ? bytes : bytes * kScale; }
uint32_t ScaledSub(uint32_t bytes) {
  return (bytes == 0 || bytes > kMaxBytes / kSubScale) ? bytes : bytes * kSubScale;
}
uint32_t ScaledArena(uint32_t bytes) {
  return (bytes == 0 || bytes > kMaxBytes / kArenaScale) ? bytes : bytes * kArenaScale;
}

uint32_t Entry(uint8_t* base, uint32_t handle) {
  if (handle == 0) return 0;
  const uint32_t e = L32(base, kTableGlobal) + ((handle & 0x7FFF) << 5);
  return L32(base, e) == handle ? e : 0;
}

void SetOverflowHandler(OverflowHandler h) { g_overflow.store(h ? h : &DefaultOverflow); }
uint32_t HighWaterMain() { return g_high_main.load(std::memory_order_relaxed); }
uint32_t HighWaterSub() { return g_high_sub.load(std::memory_order_relaxed); }

bool CheckClose(uint8_t* base, uint32_t handle, uint32_t used) {
  const uint32_t e = Entry(base, handle);
  if (e == 0) return true;
  const uint32_t cap = L32(base, e + kEntryCap);
  // a frame list: its capacity is one of the scaled sizes
  const bool main = cap == Scaled(kStockMain), sub = cap == ScaledSub(kStockSub);
  if (used > cap) {
    if (main || sub)
      g_overflow.load()(handle, used, cap);
    else if (!g_other.exchange(true))  // (another list of the game's: not seen to overflow; logged, as the stock game)
      PORT_LOG("openhod: render lists: list %08X recorded %u bytes, it holds %u", handle, used, cap);
    return false;
  }
  if (main || sub) {
    Raise(main ? g_high_main : g_high_sub, used);
    const uint32_t stock = main ? kStockMain : kStockSub;
    if (cap > stock && used > stock && !(main ? g_over_main : g_over_sub).exchange(true))
      PORT_LOG("openhod: render lists: a frame's %s list recorded %u bytes, more than the game's %u (it holds %u)",
               main ? "main" : "sub", used, stock, cap);
    // (a sub-list goes on in another one when it is full: listchain.h)
    if (main && used > cap / 4 * 3 && !g_near.exchange(true))
      PORT_LOG("openhod: render lists: a frame's main list is three quarters full (%u of %u bytes)", used, cap);
  }
  return true;
}

}  // namespace hod::renderlists

namespace rl = hod::renderlists;
namespace tp = hod::texpool;

extern "C" REX_FUNC(__imp__sub_82623F78);
extern "C" REX_FUNC(__imp__sub_8261ADC8);

// sub_82623F78(cfg): the renderer's setup (once, at boot, from sub_825C6378). The game's setup with the frame lists'
// sizes and the frame scratch arena (renderlists.h kCfgArena) scaled, and the textures' count (texpool.h); the
// caller's config is put back after.
PORT_FUNC(sub_82623F78) {
  const uint32_t cfg = ctx.r3.u32;
  const uint32_t main = L32(base, cfg + rl::kCfgMain), sub = L32(base, cfg + rl::kCfgSub);
  S32(base, cfg + rl::kCfgMain, rl::Scaled(main));
  const uint32_t arena = L32(base, cfg + rl::kCfgArena);
  S32(base, cfg + rl::kCfgSub, rl::ScaledSub(sub));
  S32(base, cfg + rl::kCfgArena, rl::ScaledArena(arena));
  const uint32_t places = L32(base, cfg + rl::kCfgLists);
  S32(base, cfg + rl::kCfgLists, places + rl::kMoreLists);
  PORT_LOG("openhod: render lists: main %u bytes, sub-lists %u bytes each, frame scratch %u bytes (the game's %u, %u "
           "and %u)", rl::Scaled(main), rl::ScaledSub(sub), rl::ScaledArena(arena), main, sub, arena);
  // the textures: all the memory objects' 15-bit indexes that the others leave (texpool.h)
  const uint32_t textures = L32(base, cfg + tp::kCfgTextures);
  const uint32_t others = places + rl::kMoreLists + L32(base, cfg + 8) + L32(base, cfg + 12) + 4 * L32(base, cfg + 20);
  S32(base, cfg + tp::kCfgTextures, tp::Textures(textures, others));
  tp::g_game_count.store(textures, std::memory_order_relaxed);
  PORT_LOG("openhod: textures: room for %u (the game's %u)", tp::Textures(textures, others), textures);
  __imp__sub_82623F78(ctx, base);
  S32(base, cfg + tp::kCfgTextures, textures);
  S32(base, cfg + rl::kCfgMain, main);
  S32(base, cfg + rl::kCfgSub, sub);
  S32(base, cfg + rl::kCfgArena, arena);
  S32(base, cfg + rl::kCfgLists, places);
  // the game stores the made lists unchecked: a failed allocation leaves a 0 handle (logged, for the next hang hunt)
  const uint32_t frames = L32(base, rl::kFramesGlobal), count = L32(base, rl::kSubCountGlobal);
  uint32_t missing = 0;
  for (uint32_t f = 0; frames && f < 2; f++) {
    missing += L32(base, frames + f * 8) == 0;
    const uint32_t subs = L32(base, frames + f * 8 + 4);
    for (uint32_t i = 0; subs && i < count && i < 64; i++) missing += L32(base, subs + i * 4) == 0;
  }
  if (frames == 0 || missing != 0)
    PORT_LOG("openhod: render lists: %u frame lists could not be made (out of memory?)",
             frames ? missing : 2 * (count + 1));
}

// sub_8261ADC8(handle, used): a list's recording closes (used stored when nonzero, then its memory unlocked). The
// capacity check first, then the game's unlock.
PORT_FUNC(sub_8261ADC8) {
  if (ctx.r4.u32 != 0) rl::CheckClose(base, ctx.r3.u32, ctx.r4.u32);
  __imp__sub_8261ADC8(ctx, base);
}
