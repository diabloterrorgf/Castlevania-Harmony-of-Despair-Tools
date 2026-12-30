// openhod: "Quit Stage", the game side (quitstage_game.cpp; quitstage.h has the rules).
#pragma once

#include <cstdint>

#include "quitstage.h"

struct PPCContext;

namespace hod::quitstage {

// At boot (harmonyrecomp_app.h, title update 2 builds): the stage hooks and the END receiver.
void Arm(bool title_update);

// This PC decides the stage's result (offline, or the session's host). Calls game functions on ctx: r3-r12, f0-f13, ctr
// and the condition registers are lost, as after any game call.
bool MayQuit(PPCContext& ctx, uint8_t* base);

// The menu's press: asks for the stage's end. False when this PC may not, or the stage is over already.
bool Quit(PPCContext& ctx, uint8_t* base);

// A level's script ends the Survival round (Lua hod.end_survival): by the game's own scores, or by `points` when has_points (none
// for a player left out). Any thread: what can be said at once is the answer, the stage's next update does it. One that is asked while the
// stage still begins waits until it plays.
enum class Why : uint8_t { kOk, kNoStage, kNotSurvival, kNotHost, kOver, kNoPlayer };
const char* WhyText(Why w);
Why EndSurvival(bool has_points, PointList points);

}  // namespace hod::quitstage
