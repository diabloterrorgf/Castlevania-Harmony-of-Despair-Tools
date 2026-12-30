// OpenHoD: the copies of the game's skills in the running game (items_shots.h): the shot factory and the preloads run as
// the original, the row lookups get the copy's row, and the bus tells whose functions run and which objects are made.
// HOD_PORT_TEST builds the hooks (not SubscribeCopies) for src/hod/tests/test_shotcopies.cpp.
#include <bit>

#include "../ports/port_common.h"
#include "../scriptenemy/modshots.h"
#include "items_shots.h"
#include "shotcopies.h"

#if !defined(HOD_PORT_TEST)
#include "../bus.h"
#include "../hooks_gen.h"
#include <rex/kernel/guest_memory.h>
#include <rex/kernel/memory_view.h>
#include <rex/kernel/title_runtime.h>
#endif

REX_EXTERN(__imp__sub_82487EF8);
REX_EXTERN(__imp__sub_8248A690);
REX_EXTERN(__imp__sub_8248B3F0);
REX_EXTERN(__imp__sub_8248D998);
REX_EXTERN(__imp__sub_82533088);
REX_EXTERN(__imp__sub_82533878);
REX_EXTERN(__imp__sub_82533C60);
REX_EXTERN(__imp__sub_824D8640);
REX_EXTERN(__imp__sub_8249A050);
REX_EXTERN(__imp__sub_82490CF0);
REX_EXTERN(__imp__sub_824D5D30);
REX_EXTERN(__imp__sub_824DE2B8);
REX_EXTERN(__imp__sub_82500640);
REX_EXTERN(__imp__sub_8250DE78);
REX_EXTERN(sub_82535150);
REX_EXTERN(sub_82535200);
REX_EXTERN(sub_82535308);

namespace shots = hod::items::shots;

// The shot factory (r3 type, r4 index): a copy's shot is the original's, made as the copy's. The behaviour engine's hook
// of the same function runs this as the game's own (behaviour/gen_bh_hooks.py PORTED), after it has skipped the cast a
// script claimed, so such a cast fires nothing of the game's.
extern "C" REX_FUNC(openhod_port_sub_82487EF8) {
  const shots::Pair shot = shots::TakeShot(ctx.r3.u32, ctx.r4.u32);
  const shots::Build build(base, ctx.r3.u32, ctx.r4.u32, shot);
  if (shot != shots::Pair{ctx.r3.u32, ctx.r4.u32}) ctx.r3.u64 = shot.type, ctx.r4.u64 = shot.index;
  __imp__sub_82487EF8(ctx, base);
}

// The resources of the shot (r3 type, r4 index), loaded when the skill is equipped.
PORT_FUNC(sub_8248A690) {
  if (const uint32_t as = shots::ShotOf(ctx.r3.u32, ctx.r4.u32); as != ctx.r4.u32) ctx.r4.u64 = as;
  __imp__sub_8248A690(ctx, base);
}
// ... of a shot library (r3 type, r4 index): a mod's shot has none, only its pictures. The behaviour engine's hook of the same
// function runs this as the game's own (behaviour/gen_bh_hooks.py PORTED).
extern "C" REX_FUNC(openhod_port_sub_8248D998) {
  const int64_t place = shots::Lookup(base, ctx.r3.u32, ctx.r4.u32);
  if (shots::IsOwnPlace(static_cast<uint32_t>(place))) return hod::scriptenemy::modshots::Preload(ctx, base, static_cast<uint32_t>(place));
  __imp__sub_8248D998(ctx, base);
}
// The sprites of the exe's weapon shot r3, loaded when the weapon is made: 0 for an index it doesn't know.
PORT_FUNC(sub_8248B3F0) {
  if (const uint32_t as = shots::ShotOf(shots::kWeaponShot, ctx.r3.u32); as != ctx.r3.u32) ctx.r3.u64 = as;
  __imp__sub_8248B3F0(ctx, base);
}

// A shot's row by (r3 type, r4 index): its flags and cost, its power, and the third factor kept beside it.
#define SHOT_ROW(name)                                                                                      \
  PORT_FUNC(name) {                                                                                         \
    const shots::Pair asked{ctx.r3.u32, ctx.r4.u32}, row = shots::RowOf(asked.type, asked.index);           \
    if (row != asked) ctx.r3.u64 = row.type, ctx.r4.u64 = row.index;                                        \
    __imp__##name(ctx, base);                                                                               \
  }
SHOT_ROW(sub_82533088)
SHOT_ROW(sub_82533878)
SHOT_ROW(sub_82533C60)

// The set-up of dark magic 2's shot (r3) asks for its row's cost and power as above, then reads the third factor (+276) from
// the row of index 2 itself: a copy's from the copy's row.
PORT_FUNC(sub_824D8640) {
  const uint32_t shot = ctx.r3.u32;
  __imp__sub_824D8640(ctx, base);
  const shots::Pair row = shots::RowOf(2, 2);
  if (row == shots::Pair{2, 2}) return;
  ctx.r3.u64 = row.type;
  ctx.r4.u64 = row.index;
  __imp__sub_82533C60(ctx, base);
  hod::port::S32(base, shot + 276, std::bit_cast<uint32_t>(static_cast<float>(ctx.f1.f64)));
}

// What a shot (r3) does when it hits (vtable +0x2C, and +0x30 of the registry's shots), for the classes that name the
// skill whose mastery it earns themselves. The victim's collision calls it, so no step of the shot's own runs.
#define SHOT_HITS(name)                                                   \
  PORT_FUNC(name) {                                                       \
    const shots::InObject in(hod::port::L32(base, ctx.r3.u32 + 4));       \
    __imp__##name(ctx, base);                                             \
  }
SHOT_HITS(sub_8249A050)
SHOT_HITS(sub_82490CF0)
SHOT_HITS(sub_824D5D30)
SHOT_HITS(sub_824DE2B8)
SHOT_HITS(sub_82500640)
SHOT_HITS(sub_8250DE78)

// Vtable +0xF0 of the base shot class: four skills have something of their own, by the pair the shot keeps (+360 type,
// +356 index): (8, 18) and (2, 2), (3, 0), (0, 32). The game's function with a copy read as its original.
PORT_FUNC(sub_82534F40) {
  const auto [type, index] = shots::ShotOfObject(hod::port::L32(base, ctx.r3.u32 + 4), hod::port::L32(base, ctx.r3.u32 + 360),
                                                 hod::port::L32(base, ctx.r3.u32 + 356));
  if ((type == 8 && index == 18) || (type == 2 && index == 2)) return sub_82535150(ctx, base);
  if (type == 3 && index == 0) return sub_82535308(ctx, base);
  if (type == 0 && index == 32) return sub_82535200(ctx, base);
}

#if !defined(HOD_PORT_TEST)
namespace hod::items::shots {
namespace {

// Everything happens in the gates: they take no owner's lock, so the game's worker threads don't wait for each other.
// r3 = the object; its handle is its second word.
uint8_t* GuestBase() {
  const rex::ppc::BoundThread bound = rex::ppc::GetBoundThread();
  if (bound.base) return bound.base;
  auto* memory = REX_GUEST_MEMORY();
  return memory ? memory->GetView().GetVirtualMembase() : nullptr;
}
uint32_t HandleOf(const bus::HookCall& call) {
  uint8_t* base = GuestBase();
  const uint32_t object = call.reg(0).u32;
  return base && object ? port::L32(base, object + 4) : 0;
}
bool GateEnter(const bus::HookCall& call, void*) { return EnterStep(HandleOf(call)), false; }
bool GateLeave(const bus::HookCall&, void*) { return LeaveStep(), false; }
bool GateEnterHit(const bus::HookCall& call, void*) { return EnterHit(HandleOf(call)), false; }
bool GateLeaveHit(const bus::HookCall&, void*) { return LeaveHit(), false; }
bool GateAlloc(const bus::HookCall& call, void*) { return OnAlloc(call.reg(0).u32), false; }
bool GateFree(const bus::HookCall& call, void*) { return OnFree(call.reg(1).u32), false; }
bus::Result Nothing(bus::HookCall&, void*) { return bus::Result::kContinue; }

}  // namespace

void SubscribeCopies() {
  if (!AnyCopies() && !AnyBindings()) return;
  bus::Owner* owner = bus::RegisterOwner("shot-copies");
  // before every other subscriber of a step, and after them when it ends
  for (HookId id : {HookId::ObjectFirstUpdatePre, HookId::EnemyCtxPre10Pre, HookId::EnemyCtxUpdatePre, HookId::EnemyCtxThinkPre})
    bus::Subscribe(id, owner, -2000, &Nothing, nullptr, &GateEnter);
  for (HookId id : {HookId::ObjectFirstUpdatePost, HookId::EnemyCtxPre10Post, HookId::EnemyCtxUpdatePost, HookId::EnemyCtxThinkPost})
    bus::Subscribe(id, owner, 2000, &Nothing, nullptr, &GateLeave);
  bus::Subscribe(HookId::EnemyCtxHitPre, owner, -2000, &Nothing, nullptr, &GateEnterHit);
  bus::Subscribe(HookId::EnemyCtxHitPost, owner, 2000, &Nothing, nullptr, &GateLeaveHit);
  bus::Subscribe(HookId::EntityAlloc, owner, -2000, &Nothing, nullptr, &GateAlloc);
  bus::Subscribe(HookId::EntityFree, owner, 2000, &Nothing, nullptr, &GateFree);
}

}  // namespace hod::items::shots
#endif
