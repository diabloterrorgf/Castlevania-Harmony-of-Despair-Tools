// OpenHoD online: which boss an order is for, the game's functions (bossorders.h). Each runs the game's own code; only
// boss orders (types 10-13) are touched, and only while online.
#include <atomic>
#include <cstring>
#include <format>

#include <rex/logging/log_category.h>

#include "bossorders.h"
#include "game.h"
#include "harmonyrecomp_funcs.h"
#include "hostctx.h"
#include "nettap.h"

namespace bo = online::game::bossorders;
namespace {

constexpr uint32_t kMostBytes = 1020;  // (82441518 sends nothing longer: len + 2 > 1022)

enum Odd { kNoSender, kNoName, kNotHere, kOdds };
void LogSome(Odd odd, const char* what, uint32_t type, uint32_t id) {
  static std::atomic<int> n[kOdds]{};  // (each has its own 20 lines)
  if (n[odd].fetch_add(1, std::memory_order_relaxed) < 20) ONLINE_LOG("boss orders: a type-{} order {} ({})", type, what, id);
}

}  // namespace

// The functions a boss's order can be sent from without an enemy context: each has the boss in r3 and runs as the game's own.
#define SENDS_AS(addr)                    \
  REX_EXTERN(__imp__sub_##addr);          \
  REX_HOOK_RAW(sub_##addr) {              \
    uint32_t& now = bo::Sending();        \
    const uint32_t before = now;          \
    now = ctx.r3.u32;                     \
    __imp__sub_##addr(ctx, base);         \
    now = before;                         \
  }
SENDS_AS(82254750)  // a stand-in sends what its module has queued
SENDS_AS(822404D8)  // an enemy dies because another PC says so (type 9; vt+0x5C of every boss class)
SENDS_AS(82262DC0)  // asyu's catch, from her shot
SENDS_AS(82281E80)  // DRA3's grab, from the hand it throws
#undef SENDS_AS

// 82441518(type, payload, len, member): a boss order goes out with its sender's tail, on a copy below the stack: the
// object's own buffer stays as the game wrote it.
REX_EXTERN(__imp__sub_82441518);
REX_HOOK_RAW(sub_82441518) {
  const uint32_t type = ctx.r3.u32 & 0xFFFF, src = ctx.r4.u32, len = ctx.r5.u32;
  if (!bo::On() || !online::game::hostctx::IsBossType(type) || !src || len > kMostBytes - bo::kTailBytes) return __imp__sub_82441518(ctx, base);
  const auto* bytes = reinterpret_cast<const uint8_t*>(REX_RAW_ADDR(src));
  bo::Tag tag;
  if (bo::ReadTail(bytes, len, &tag)) return __imp__sub_82441518(ctx, base);  // (it has one: sent again by our own code)
  const auto bosses = bo::Live(type);
  const bo::Boss* from = bo::Sender(bo::Sending() ? bo::Sending() : bo::Acting(), bosses, bytes, len);
  if (!from) {
    LogSome(kNoSender, "goes out without its sender", type, static_cast<uint32_t>(bosses.size()));
    return __imp__sub_82441518(ctx, base);
  }
  constexpr uint32_t kLocals = 80;  // (above what a callee may use, as the game's own frames)
  const uint32_t sp = ctx.r1.u32, frame = (kLocals + len + bo::kTailBytes + 15) & ~15u, low = sp - frame;
  const uint32_t chain = __builtin_bswap32(sp);
  std::memcpy(REX_RAW_ADDR(low), &chain, 4);
  auto* copy = reinterpret_cast<uint8_t*>(REX_RAW_ADDR(low + kLocals));
  std::memmove(copy, bytes, len);
  bo::WriteTail({from->vtable, from->net_id}, copy + len);
  ctx.r1.u64 = low, ctx.r4.u64 = low + kLocals, ctx.r5.u64 = len + bo::kTailBytes;
  __imp__sub_82441518(ctx, base);
  ctx.r1.u64 = sp;
}

// 82613B68(sender, type, payload, len): every received message. A boss order that names its boss goes to that boss, not to
// whoever the game has registered; it passes the dispatch tap first, as every message does.
REX_EXTERN(__imp__sub_82613B68);
REX_HOOK_RAW(sub_82613B68) {
  const uint32_t sender = ctx.r3.u32, type = ctx.r4.u32 & 0xFFFF, payload = ctx.r5.u32, len = ctx.r6.u32;
  if (!bo::On() || !online::game::hostctx::IsBossType(type) || !payload) return __imp__sub_82613B68(ctx, base);
  const auto bosses = bo::Live(type);
  bo::Tag tag;
  if (!bo::ReadTail(reinterpret_cast<const uint8_t*>(REX_RAW_ADDR(payload)), len, &tag)) {
    if (bosses.size() <= 1) return __imp__sub_82613B68(ctx, base);
    return LogSome(kNoName, "that names no boss is dropped: there are several", type, static_cast<uint32_t>(bosses.size()));
  }
  const bo::Boss* to = bo::Receiver(tag, bosses);
  if (!to) return LogSome(kNotHere, "for an enemy that is not here is dropped", type, tag.net_id);
  const uint32_t obj = to->obj, handler = bo::HandlerOf(to->vtable);
  bo::Route& route = bo::Incoming();
  const bo::Route before = route;
  route = {true, obj, handler};
  const bool pass = online::game::nettap::OfferOrder(sender, type, payload, len);
  route = before;
  if (!pass) return;
  struct Call {
    PPCContext* ctx;
    uint8_t* base;
    uint32_t sender, payload, len, obj, handler;
  } call{&ctx, base, sender, payload, len - bo::kTailBytes, obj, handler};
  bo::HandOver(sender, payload, obj, handler, [](void* arg) {
    const auto& c = *static_cast<Call*>(arg);
    PPCContext& ctx = *c.ctx;
    uint8_t* base = c.base;
    ctx.r3.u64 = c.sender, ctx.r4.u64 = c.payload, ctx.r5.u64 = c.len, ctx.r6.u64 = c.obj;
    ctx.ctr.u64 = c.handler;
    REX_CALL_INDIRECT_FUNC(c.handler);
  }, &call);
}
