// hodfork: the clone-class registry in the game (clones.h, clones_game.cpp).
#pragma once

#include <cstdint>
#include <filesystem>
#include <set>
#include <string>

namespace hod::clones {

// Subscribes the registry to the stage hooks and the spawn's factory hook (host.cpp, with the Mod Loader's inputs).
void Arm(const std::filesystem::path& exe_dir, bool title_update);

// The title is launched, the SDK's "Restart" in this process too: the class map is a new one (B-fork-clones-gone-restart).
void NewLaunch();

// The files of enemy modules in the installed packages that nothing runs any more: their copies of DLC enemies run on the official
// modules (baseclones.txt's dlccopy lines, scriptenemy/dlccopy.h). For the DLC check at the launch (src/dlc.h); after Arm.
std::set<std::string> OfficialCopyFiles();

// The base class index (clones.h kBaseClasses) of a live copy object, else -1 (bosscopy.h).
int ClassOfCopy(uint32_t obj);

}  // namespace hod::clones
