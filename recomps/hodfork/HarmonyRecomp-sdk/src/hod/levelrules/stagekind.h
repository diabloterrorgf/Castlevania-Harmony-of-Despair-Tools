// openhod: when a stage's rules for a mod chapter start (T-recomp-fork-enemy-list-past-500).
//
// Whether the stage is a mod chapter's decides where its object blocks come from (ports/objheap.h) and how its enemies
// are admitted (admit.h). The chapter is not known at the stage task's enter (sub_82479490): the stage manager's +12 is
// still -1 there, or the last stage's. The task's update writes it, in sub_82593438(index): in co-op the menus' list
// position, on a guest the host's, in a replay the recorded one, in Survival the arena's. Nothing of the stage is loaded
// before that and no enemy is made. So the decision is made at the end of sub_82593438 (its port in chapters_gen.cpp),
// from the index the game itself just took. Every start comes through there: the menus, a restart, direct play, a guest.
#pragma once

#include <cstdint>

struct PPCContext;

namespace hod::stagekind {

// The stage task's enter: no rules until the chapter is known. A stage whose leave was missed is ended first.
void Enter(PPCContext* ctx, uint8_t* base);
// sub_82593438 ran: the stage manager's +12 is this stage's. Its one caller is the stage task's state 2 (0x8247A17C), once a
// stage, before anything of it loads; a restart ends the task and makes a new one. So each call starts a stage: one still
// open is ended first, and every count starts again.
void Chosen(PPCContext& ctx, uint8_t* base);
// The stage task's leave
void Leave(PPCContext* ctx, uint8_t* base);
// A new launch of the title in this process: the last one's stage is gone with its guest memory, left or not.
void NewLaunch();

// Whether the game is played online: not a single-player game on an online start (set once at boot; false without it)
void SetOnline(bool (*in_group)());
// Called at the end of each Chosen: what else needs the stage's chapter before its scripts start (set once at boot)
void SetAfterChosen(void (*fn)());

}  // namespace hod::stagekind
