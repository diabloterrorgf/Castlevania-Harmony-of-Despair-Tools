// openhod: enemies spawned at run time, the game side (spawn_game.cpp; spawn.h has the rules).
#pragma once

#include <cstdint>

namespace hod::spawn {

// At boot (harmonyrecomp_app.h, title update 2 builds): the stage hooks (the drain) and the SPN receiver
void Arm(bool title_update);
// The stage's chapter is known now (levelrules/stagekind.h Chosen; at the enter it is none or the stage before's): the
// facts again, so that a spawn asked for in stage_start is judged by this stage's chapter
void StageChosen();

// For the stage orders (stageorder/stageorder_game.cpp), at the same point:
// the stage task (stage_update's r3) plays: state 11, after the stage-start pass
bool StagePlays(uint32_t task);
// the stage run's seed, the same on every PC (0: not readable)
uint32_t StageRun();

}  // namespace hod::spawn
