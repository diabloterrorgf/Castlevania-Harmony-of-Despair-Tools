// The game's music manager states, as hod.music / hod.music_now read them (HarmonyRecomp v0.6.0; static reading checked
// 2026-12-04 after the sweep found stage music playing in state 2; docs/research/MUSIC_SWITCH.md "States"). No game
// access here: features.h reads the manager and asks these, and the behaviour tests check them offline.
//
// M = [0x8291D9D0], +4 the state:
//   0  no stage (sub_82592B18 clears the manager)
//   1  the stage's bank loading (sub_82599E00 at the stage start: +76 = -1, no cue)
//   2  the stage's bank loaded. The updater (sub_825994D0) does nothing here. The stage flow (sub_82479998) plays the
//      stage's cue at the intro's end itself (+68 its handle, +76 = +40) and the state STAYS 2: the stage's own music
//      plays in state 2 (+76 >= 0); before that (+76 = -1) it is the intro, no music yet
//   3  a switch (sub_82599F08) fading the old cue; then the updater loads the slot's track (+76 = it) -> 4
//   4  that track's bank loading; then its cue plays -> 5
//   5  a switched track playing (+36 set: faded out -> 6 -> 15)
//   6-15 stop, clear / game-over jingles (7 is written by the stage flow), 15 silent at the end
// The game's switch acts in states 2 and 5 only.
#pragma once
#include <cstdint>

namespace musicstate {

constexpr uint32_t kNone = 0, kStageLoading = 1, kStage = 2, kFading = 3, kLoading = 4, kSwitched = 5;

// A track is playing that a switch may replace: a switched one (5), or the stage's own once the stage flow has
// started it (2 with +76 >= 0; 2 with -1 is the intro, when the stage flow would still start the stage's cue on top)
inline bool can_switch(uint32_t state, int32_t playing) {
  return state == kSwitched || (state == kStage && playing >= 0);
}

// After hod.music borrowed the extra slot (+48) for a switch, what to do with the stage's own value:
enum Settle { kWait, kPutBack, kDrop };
// 3: still fading (the updater reads the slot when it leaves 3); 4 and on: it has taken the track (+76), the slot
// goes back; 0-2: the manager was cleared or a stage (re)started (sub_82599E00 wrote that stage's own slots): keep them
inline Settle settle(uint32_t state) {
  return state == kFading ? kWait : state >= kLoading ? kPutBack : kDrop;
}

// The track hod.music_now names, -1 none: playing = +76; while fading (3), the track of the slot being switched to
// (slot = +52: -1 the stage's +40, 0 the boss's +44, 1 the extra +48)
inline int32_t now_track(uint32_t state, int32_t playing, int32_t slot, int32_t stage, int32_t boss, int32_t extra) {
  if (state == kLoading || state == kSwitched) return playing;
  if (state == kStage) return playing >= 0 ? playing : -1;
  if (state == kFading) return slot == -1 ? stage : slot == 0 ? boss : slot == 1 ? extra : -1;
  return -1;
}

}  // namespace musicstate
