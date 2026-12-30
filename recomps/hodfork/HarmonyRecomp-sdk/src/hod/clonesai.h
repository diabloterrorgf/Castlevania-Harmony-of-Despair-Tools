// openhod: base clones' own AI, sprites, gravity and sounds in source (RECOMP_FORK_PLAN.md §9g; the engine and its
// source hooks are in behaviour/bh_host.cpp, bh_clonesai.h). F4's clone registry (clones_game.cpp) calls these on the
// game thread at its stage events and the spawn's factory hook.
#pragma once

#include <cstdint>

namespace hod::clonesai {

// At each stage enter (before the stage loads its enemies): once the exe functions and code checks, then
// hodmods\baseclones.txt (read again only when it changed). Before F4 reads the same file.
void StageEnter();
// At each stage leave: the routed copies are forgotten (objects belong to one stage, as F4's registry).
void StageLeave();
// The spawn's factory made obj from a clone name (its hash) of base class cls (clones.h kBaseClasses index; F4 saw
// the class's vtable): routes it when bcx kept a clone line for it (an AI, own sprites, gravity, sounds or a boss
// poke) and its class is hooked. True when routed.
bool OnFactory(uint32_t obj, uint32_t hash, int cls);
// Whether bcx read the settings (then it decides which clone lines are taken: F4 keeps only those).
bool Reading();
// Whether bcx kept the clone line of this record name.
bool Accepts(const char* name);
// An Enemy Maker copy's AI mode by its installed record name (the proxy's ep_copy_mode): 0 none, 1 beside its class's
// own AI, 2 instead of it; -1 not a copy with settings, or the settings are not read (the patrol paths in source).
int CopyMode(const char* name);
// Whether obj is a live routed copy (OnFactory took it; its own settings run in source). Any thread: the hooks' base
// when called on a guest thread, else the memory view's. False when nothing is routed (one atomic load).
bool IsRouted(uint32_t obj);
// Such a copy's AI mode, as CopyMode's; -1: not routed.
int RoutedMode(uint32_t obj);
// The think and first-update source hooks compiled in (clonesai_gen.inc).
int HookCount();

}  // namespace hod::clonesai
