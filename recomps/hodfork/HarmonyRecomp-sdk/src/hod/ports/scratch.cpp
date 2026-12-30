// openhod: the end of the frame's scratch memory is checked (scratch.h).
#include "scratch.h"
#include "../guestaddr.h"

#include <atomic>
#include <cstring>
#include <mutex>
#include <vector>

#include "guestroom.h"
#include "leftout.h"
#include "port_common.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#else
#include <rex/ppc/hook.h>
#include "harmonyrecomp_funcs.h"
#endif

using hod::port::L32;
using hod::port::S32;

#if defined(HOD_PORT_TEST)
extern "C" REX_FUNC(__imp__sub_826152A0);
extern "C" REX_FUNC(__imp__sub_8262AF28);
extern "C" REX_FUNC(__imp__sub_8261AF78);
extern "C" REX_FUNC(__imp__sub_82628DD8);
extern "C" REX_FUNC(sub_826151C0);
extern "C" REX_FUNC(sub_82615228);
#else
REX_EXTERN(__imp__sub_826152A0);
REX_EXTERN(__imp__sub_8262AF28);
REX_EXTERN(__imp__sub_8261AF78);
REX_EXTERN(__imp__sub_82628DD8);
#endif

namespace hod::scratch {

namespace {
struct Block {
  uint32_t address;
  bool room;  // from guestroom, else the renderer's allocator
};
std::mutex g_mu;
std::vector<Block> g_blocks;
std::atomic<bool> g_logged{false};
}  // namespace

void NewLaunch() {
  std::lock_guard<std::mutex> lock(g_mu);
  g_blocks.clear();
}

void FrameBegin(PPCContext& ctx, uint8_t* base) {
  std::vector<Block> gone;
  {
    std::lock_guard<std::mutex> lock(g_mu);
    gone.swap(g_blocks);
  }
  for (const Block& b : gone) {
    if (b.room) {
      guestroom::Give(b.address);
      continue;
    }
    ctx.r3.u64 = b.address;
    sub_82615228(ctx, base);
  }
}

uint32_t Blocks() {
  std::lock_guard<std::mutex> lock(g_mu);
  return static_cast<uint32_t>(g_blocks.size());
}

// A block for `bytes` the scratch block has no place for, or 0
static uint32_t Take(PPCContext& ctx, uint8_t* base, uint32_t bytes) {
  if (!g_logged.exchange(true))
    PORT_LOG("openhod: drawing: the frame's scratch memory is full (%u bytes): %u more bytes get a block of their own",
             L32(base, kEndGlobal) - L32(base, kStartGlobal), bytes);
  ctx.r3.u64 = bytes;
  ctx.r4.u64 = 4;
  sub_826151C0(ctx, base);
  Block b{ctx.r3.u32, false};
  if (b.address == 0) b = {guestroom::Take(bytes), true};
  if (b.address != 0) {
    std::lock_guard<std::mutex> lock(g_mu);
    g_blocks.push_back(b);
  }
  return b.address;
}

}  // namespace hod::scratch

namespace sc = hod::scratch;

// sub_826152A0(bytes): a piece of the frame's scratch memory; 0 when there is no memory at all
PORT_FUNC(sub_826152A0) {
  const uint32_t bytes = ctx.r3.u32;
  const uint64_t lr = ctx.lr;
  __imp__sub_826152A0(ctx, base);
  const uint32_t at = ctx.r3.u32, start = L32(base, sc::kStartGlobal), end = L32(base, sc::kEndGlobal);
  if (start != 0 && at >= start && uint64_t(at) + bytes <= end) return;
  ctx.r3.u64 = sc::Take(ctx, base, bytes);
  ctx.lr = lr;
}

// sub_8262AF28(vector, n): makes a vector of n zeros in the scratch memory. The game's; without memory the vector is
// empty (the game writes through it)
PORT_FUNC(sub_8262AF28) {
  const uint32_t vec = ctx.r3.u32, n = ctx.r4.u32;
  if (n > 0x3FFFFFFF) {
    __imp__sub_8262AF28(ctx, base);  // (the game's length error)
    return;
  }
  const uint64_t lr = ctx.lr;
  uint32_t at = 0;
  if (n != 0) {
    ctx.r3.u64 = n * 4;
    sub_826152A0(ctx, base);
    at = ctx.r3.u32;
    if (at != 0) std::memset(::hod::GuestAt(base, at), 0, size_t(n) * 4);
  }
  S32(base, vec + 4, at);
  S32(base, vec + 8, at ? at + n * 4 : 0);
  S32(base, vec + 12, at ? at + n * 4 : 0);
  ctx.r3.u64 = vec;
  ctx.lr = lr;
}

// The two that fill such a vector from a layer's: sub_8261AF78 (pictures) and sub_82628DD8 (the other layer kind).
static bool NoCopy(PPCContext& ctx, uint8_t* base) {
  const uint32_t from = L32(base, ctx.r4.u32 + 4), to = L32(base, ctx.r4.u32 + 8);
  if (L32(base, ctx.r3.u32 + 4) != 0 || to <= from) return false;
  hod::leftout::Add(hod::leftout::kScratch, (to - from) / 4);
  return true;
}
PORT_FUNC(sub_8261AF78) {
  if (!NoCopy(ctx, base)) __imp__sub_8261AF78(ctx, base);
}
PORT_FUNC(sub_82628DD8) {
  if (!NoCopy(ctx, base)) __imp__sub_82628DD8(ctx, base);
}
