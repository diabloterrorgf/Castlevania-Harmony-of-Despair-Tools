// openhod: the stage goes on when every player is a skeleton (skeletons.h): the game's functions. With the rule off each is
// exactly the game's own.
#include "skeletons.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
REX_EXTERN(sub_82223348);  // (what the two copies call: the test's fakes)
REX_EXTERN(sub_8224AFA8);
REX_EXTERN(sub_82378650);
REX_EXTERN(sub_823784C8);
REX_EXTERN(sub_8243F6D0);
REX_EXTERN(sub_8244E488);
REX_EXTERN(sub_82448998);
#else
#include "../ports/port_common.h"
#include "harmonyrecomp_funcs.h"
#endif

REX_EXTERN(__imp__sub_8245CF08);
REX_EXTERN(__imp__sub_82454070);
REX_EXTERN(sub_8244ECE0);  // (r3 the player, r4 1: into a skeleton, 0: back into itself)
REX_EXTERN(sub_8244E608);  // (r3 the player: gets up with its body's full HP)

// "every player is dead or a skeleton" (the stage update, and the Puppet Master, who then stops fighting)
PORT_FUNC(sub_8245CF08) {
  __imp__sub_8245CF08(ctx, base);
  ctx.r3.u64 = ::hod::skeletons::AllDown(ctx.r3.u32);
}

// a text over a player (r3 the player, r4 which: 5 the time a beaten skeleton costs)
PORT_FUNC(sub_82454070) {
  if (::hod::skeletons::Popup(ctx.r4.u32)) __imp__sub_82454070(ctx, base);
}

static void sk_wait_body(PPCContext& __restrict ctx, u8* base) {
#include "../ports/sk_wait.inc"
}

// A player's tick while beaten (r3 the player, f1 dt): the wait, then the return as a skeleton. The player's own update
// runs it every frame. At the clear a skeleton of this PC (+2352 = 1) becomes itself again, by the two calls the game makes
// for the Water of Life (824627F0) and after the chest (824470B8); the others see it in its next state record. One that
// lies beaten gets up as a skeleton first.
PORT_FUNC(sub_8244EAB0) {
  const u32 player = ctx.r3.u32;
  sk_wait_body(ctx, base);
  if (!::hod::skeletons::ChestWaits(base) || REX_LOAD_U32(player + 2352) != 1) return;
  const auto is = [&](u32 method) {  // (the player's body, +2340: +156 beaten, +168 a skeleton)
    ctx.r3.u64 = REX_LOAD_U32(player + 2340);
    ctx.ctr.u64 = REX_LOAD_U32(REX_LOAD_U32(ctx.r3.u32) + method);
    REX_CALL_INDIRECT_FUNC(ctx.ctr.u32);
    return (ctx.r3.u32 & 0xFF) != 0;
  };
  if (!is(168) || is(156)) return;
  ctx.r3.u64 = player;
  ctx.r4.u64 = 0;
  sub_8244ECE0(ctx, base);
  ctx.r3.u64 = player;
  sub_8244E608(ctx, base);
}

// A beaten player gets up (r3 the player): at its grave, or where the stage starts
PORT_FUNC(sub_8244E608) {
#include "../ports/sk_get_up.inc"
}
