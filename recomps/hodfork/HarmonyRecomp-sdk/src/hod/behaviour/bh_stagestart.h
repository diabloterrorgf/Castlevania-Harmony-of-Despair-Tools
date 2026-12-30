// openhod: when a stage's scripts start (B-fork-level-script-stage-read-early).
//
// The stage task's enter (sub_82479490) does not know the chapter: the stage manager's +12 is still -1 there (direct
// play, a first start) or the stage before's. sub_82593438, called once a stage from the task's state 2 (0x8247A17C),
// writes it, before anything of the stage loads: in co-op the menus' list position, on a guest the host's, in Survival
// the arena's, in a replay the recorded one (levelrules/stagekind.h). So the enter only begins a new stage, and
// stage_start, the level scripts' loads with it, comes when sub_82593438 is done. A stage left before that has neither
// stage_start nor stage_end.
//
// The handlers of stage_start run with no game scope (nothing of the stage is loaded: no game calls), so their reads of
// the game (hod.stage_uuid, hod.saved_equip, hod.mastery ...) go through the last guest base the engine saw
// (bh_game.h game_read_base). In the first stage of a launch by direct play no scope has been opened before: the enter
// gives the engine the base, or those reads are nil there and right in every later stage.
//
// Included by bh_host.cpp and tests/test_stagestart.cpp, after the engine.
#pragma once

namespace bh {

static void stage_enter(uint8_t* base) {
  if (base) g_game_base.store(base);
  ev_stage_enter();
}

// chapter: the stage's, as the stage list has it now (-1: the list's entry is not readable: no level script runs)
static void stage_chosen(int32_t chapter) {
  g_level_enter.store(chapter);
  ev_stage_start();
}

}  // namespace bh
