// openhod: the game functions that know a held or thrown enemy (grab.h; HoD Tools docs/research/OPENHOD_ENEMY_GRAB.md
// §1.3). With nobody grabbing each is exactly the game's own (src/hod/tests/test_grab_ports.cpp), but for
// some enemies' fall speed off 60 FPS (../ports/fallshare.h). The base update's
// edit is in ports/lr_base_update.inc (levelrules_ports.cpp defines that function).
#include "grab_game.h"
#include "../ports/fallshare.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
// (what the think calls: the test's fakes)
REX_EXTERN(__savegprlr_26);
REX_EXTERN(__restgprlr_26);
REX_EXTERN(sub_82242798);
REX_EXTERN(sub_82243EA8);
REX_EXTERN(sub_8224AE48);
REX_EXTERN(sub_823C5098);
REX_EXTERN(sub_825A8088);
using rex::ppc::simd::kVectorMaskL;
#else
#include "harmonyrecomp_funcs.h"
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

// (the think's body keeps the game's own mid-function hooks: hooks.toml, as the codegen declares them)
extern void HodHook_enemy_think_enter(PPCRegister& r3);
extern void HodHook_enemy_ease(PPCRegister& r31);
extern void HodHook_enemy_think_leave(PPCRegister& r31);

// the base think (sub_822417E0: r3 the enemy, f1 the frame time): a held or thrown enemy takes our step
PORT_FUNC(sub_822417E0) {
#include "../ports/grab_think.inc"
}

// Brauner's waiting state (think state 1, sub_8226B218: r3 he, f1 the frame time). Its step 1 (+0xF3A8) adds gravity to
// his speed in every frame without a floor right under him, and his collision is off since his intro (+293), so he
// falls through every floor; the states behind it leave the speed as it is until his next flight. By himself he waits
// on a floor: his flights end on his arena's (a copy's room may lack it; he sinks there as ever). A grab puts him down
// anywhere, and online step 1 lasts a second and more (the next move is sent ahead), offline mostly no frame. Put down
// by a grab (WasPutDown) he keeps his speed up and down, 0 from step 0; all else in there is the game's.
REX_EXTERN(__imp__sub_8226B218);
PORT_FUNC(sub_8226B218) {
  constexpr uint32_t kHandle = 4, kVy = 132, kStep = 0xF3A8;
  const uint32_t obj = ctx.r3.u32;
  if (!::hod::grab::AnyPutDown() || REX_LOAD_U32(obj + kStep) != 1 ||
      !::hod::grab::WasPutDown(REX_LOAD_U32(obj + kHandle), obj)) {
    __imp__sub_8226B218(ctx, base);
    return;
  }
  const uint32_t vy = REX_LOAD_U32(obj + kVy);
  __imp__sub_8226B218(ctx, base);
  REX_STORE_U32(obj + kVy, vy);
}

// The Puppet Master's chooser (sub_822AF728: r3 he, f1 the frame time; offline and on the host only). Above 3/4 of his
// health he never moves: he only uses the iron maidens his dolls reach from where he is, so carried away from them he
// would never attack again. Below 3/4 (+0xF594) he flies to each maiden he picks. Put down by a grab he does that at any
// health: the maiden he had is forgotten once (its use count goes with the next pick), and while a picked one waits for
// him (not flown to yet, not used) the chooser sees the low-health flag for this one call, in which it only starts that
// flight; his picks and all else are the game's.
REX_EXTERN(__imp__sub_822AF728);
PORT_FUNC(sub_822AF728) {
  constexpr uint32_t kHandle = 4, kState = 0xF3A8, kDone = 0xF3B8, kBeaten = 0xF3C5, kLow = 0xF594, kFlown = 0xF595;
  constexpr uint32_t kMaiden = 0xF6FC, kUses = 0xF710;
  const uint32_t obj = ctx.r3.u32;
  if (!::hod::grab::AnyPutDown() || !::hod::grab::WasPutDown(REX_LOAD_U32(obj + kHandle), obj)) {
    __imp__sub_822AF728(ctx, base);
    return;
  }
  if (::hod::grab::TakePutDown(REX_LOAD_U32(obj + kHandle), obj)) REX_STORE_U32(obj + kMaiden, 0);
  const uint32_t state = REX_LOAD_U32(obj + kState);
  const bool flies = REX_LOAD_U8(obj + kDone) && !REX_LOAD_U8(obj + kBeaten) && state != 4 && state != 6 && state != 7 &&
                     !REX_LOAD_U8(obj + kLow) && !REX_LOAD_U8(obj + kFlown) && REX_LOAD_U32(obj + kMaiden) &&
                     !REX_LOAD_U32(obj + kUses);
  if (flies) REX_STORE_U8(obj + kLow, 1);
  __imp__sub_822AF728(ctx, base);
  if (flies) REX_STORE_U8(obj + kLow, 0);
}

// A candle's think (sub_82381638: r3 it, f1 the frame time), also of the ones that come back (82383788 jumps here; never
// grabbed). While it stands whole (+228 is 1) it asks for the attacks on each of its boxes (+312 to +316, 24 bytes each).
// A held or thrown one can't be hit: it sees no box for this call.
REX_EXTERN(__imp__sub_82381638);
PORT_FUNC(sub_82381638) {
  constexpr uint32_t kBoxes = 312, kBoxesEnd = 316;
  const uint32_t obj = ctx.r3.u32;
  if (!::hod::grab::Any() || !::hod::grab::ThingThinkStep(ctx, base, obj, ctx.f1.f64)) {
    __imp__sub_82381638(ctx, base);
    return;
  }
  const uint32_t end = REX_LOAD_U32(obj + kBoxesEnd);
  REX_STORE_U32(obj + kBoxesEnd, REX_LOAD_U32(obj + kBoxes));
  __imp__sub_82381638(ctx, base);
  REX_STORE_U32(obj + kBoxesEnd, end);
}

// The two below are run by the behaviour engine's source hooks as the game's own functions (gen_bh_hooks.py PORTED).
REX_EXTERN(__imp__sub_823C4C40);
REX_EXTERN(__imp__sub_82246DF0);

// A shape's registration (r3 the shape, r4 its flags, r6 the source, r7 its owner; r3 back: the record, -1 none). Flags
// & 7: it hurts; & 0x18: it can be hit. A held or thrown enemy's own shapes hurt nobody; its shots (source: the shot)
// go on.
extern "C" REX_FUNC(openhod_port_sub_823C4C40) {
  if (::hod::grab::Any() && ::hod::grab::Has(ctx.r6.u32)) {
    ctx.r4.u64 &= ~uint64_t{7};
    if (!(ctx.r4.u32 & 0x18)) {
      ctx.r3.s64 = -1;
      return;
    }
  }
  __imp__sub_823C4C40(ctx, base);
}

// An enemy's hit (r3 the enemy, r4 bit 0: a hit, r5 the pair, its first word the attack's record, +16 there the
// source). A hit a throw must not make is answered as the game answers a repeated one (8224E4E8's false).
// Taken: not repeated (pair +13 stays 0), the enemy not invulnerable (+545), its record (the pair's second word) no
// shield (0x10) and one that can be hurt (8): the only way through 82246DF0 that takes HP.
extern "C" REX_FUNC(openhod_port_sub_82246DF0) {
  if ((ctx.r4.u32 & 1) && ::hod::grab::Strikes()) {
    const uint32_t pair = ctx.r5.u32, record = REX_LOAD_U32(pair);
    if (record) {
      const uint32_t source = REX_LOAD_U32(record + 16), target = REX_LOAD_U32(ctx.r3.u32 + 4);
      if (::hod::grab::RefuseHit(source, target)) {
        REX_STORE_U8(pair + 12, 1);
        REX_STORE_U8(pair + 13, 1);
        return;
      }
      const uint32_t hurt = REX_LOAD_U32(pair + 4);
      const bool open = !REX_LOAD_U8(ctx.r3.u32 + 545) && hurt && (REX_LOAD_U32(hurt + 4) & 0x18) == 8;
      __imp__sub_82246DF0(ctx, base);
      if (open && !REX_LOAD_U8(pair + 13)) ::hod::grab::HitTaken(source, target);
      return;
    }
  }
  __imp__sub_82246DF0(ctx, base);
}
