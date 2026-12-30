// harmonyrecomp - DLC packages the player provides (see README, "DLC").
#pragma once

#include <cstdint>
#include <filesystem>
#include <set>
#include <string>
#include <vector>

namespace rex::kernel {
class TitleRuntime;
}

namespace harmony {

// Installs every Harmony of Despair DLC package found in the dlc/ folders into
// the runtime's content folder, where the game's content enumeration finds
// them, and deletes nothing. Each installed package is enabled only when all
// its code modules were recompiled into this build (dlc.cpp). Call once the
// game executable is loaded (its title ID decides the content folder), before
// the game's main thread runs. host_modules: the lower-case file names of the
// modules the mod host registered with their own libraries (hodmods/modules.txt,
// libraries outside the exe folder), and those that nothing runs any more
// (hod::clones::OfficialCopyFiles); a package dll of that name counts as
// recompiled too.
void InstallDlcPackages(rex::kernel::TitleRuntime& title,
                        const std::set<std::string>& host_modules = {});

// The official DLC InstallDlcPackages enabled (the game's package numbers), for the online admission: known by their
// content, so a renamed file or folder counts like any other. Mod packages are not in it: they never refuse a joiner.
std::vector<uint32_t> EnabledOfficialDlc();

// The runtime's content folder, where the packages are installed (<user data>/0000000000000000/58410A7A/00000002/;
// the OpenHoD identity registry reads each package's declarations there, src/hod/ids/ids_game.h).
std::filesystem::path DlcContentFolder();

// Readable name of a DLC id, the game's package number ("package15" ->
// "Simon (8-bit)").
std::string DlcName(const std::string& id);

}  // namespace harmony
