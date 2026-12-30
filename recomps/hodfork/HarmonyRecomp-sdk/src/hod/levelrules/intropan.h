// openhod: the stage-start camera pan run to its end in one frame, for a stage whose bosses have their camera intro off
// (levelrules.h IntroNone; HoD Tools docs/research/MULTI_BOSS.md §3 and §5). Header-only; tests/test_intropan.cpp runs
// it on the game's own pan code.
//
// The stage task (sub_82479998) always makes a pan in its state 8 and calls it (sub_82478CD8) each frame of state 9
// until it returns 1; state 10 then lets the players move and state 11 plays. With no Target the pan is the game's no-boss
// one: states 0 (wait 0.5 s), 4 (0.5 s from where the camera is, the whole-map view of state 3, to the player, with the zoom
// picked), 5 (hold 0.5 s), 6 (done). It also puts the camera on this PC's player, so it can't be left out: its
// states run here one after another, each with its time already up, so the camera ends where the game puts it.
#pragma once

#include <cstdint>
#include <cstring>

#include <rex/ppc/context.h>

namespace hod::levelrules {

constexpr uint32_t kPanTimer = 8;          // (the pan's seconds in its state, a float; its state is +4)
constexpr float kPanTimeUp = 1000.0f;      // (over every state's time: the pan clamps its way at 1)
constexpr int kPanStates = 7;              // (the pan's own: 0-6; each call goes on to a later one)

// step(ctx, base): the pan's update, r3 the pan. Leaves its last r3: 1 done; 0 only for a pan that did not go on (no
// camera), which the stage task then calls again next frame as ever.
template <class Step>
void PanAtOnce(PPCContext& ctx, uint8_t* base, Step step) {
  const uint64_t pan = ctx.r3.u64;
  uint32_t up;
  std::memcpy(&up, &kPanTimeUp, 4);
  up = __builtin_bswap32(up);
  for (int i = 0; i < kPanStates; i++) {
    std::memcpy(base + static_cast<uint32_t>(pan) + kPanTimer, &up, 4);
    ctx.r3.u64 = pan;
    step(ctx, base);
    if (ctx.r3.u32 & 0xFF) return;
  }
}

}  // namespace hod::levelrules
