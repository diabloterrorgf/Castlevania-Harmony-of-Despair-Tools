// OpenHoD online: a cleared chapter leads the whole room into another, on the game's preparation pages (chain.h).
#pragma once

#include <string>

namespace online::game::chain {

// startup.cpp, title update 2 builds only (the pages' hooks are compiled in only there)
void Arm(bool title_update);
void Disarm();

// Where a player sees why the room doesn't go on: a notice over the game's picture, on any thread (the online notices go to the log and the
// Mod Loader only). Null, the default: only there.
void SetScreen(void (*fn)(const std::string& text));

// Whether somebody is being let into the room now (T-recomp-fork-join-next-preparation; asked every frame on the game's thread): the start
// waits then. Null, the default: nobody.
void SetAdmitting(bool (*fn)());

}  // namespace online::game::chain
