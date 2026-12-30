// OpenHoD: Character Select by UUID, the game side (select.h): the list's sources from the roster (chars.h),
// the packages' declarations (names, art) and hodmods\characters.json (the Mod Loader's order).
#pragma once

#include <filesystem>
#include <string>

namespace hod::chars::select {

// Once, after hod::chars::Arm. `notice`: player notices (a refused pick); nullptr: the log only.
void Arm(const std::filesystem::path& exe_dir, const std::filesystem::path& content,
         void (*notice)(const std::string& text));

}  // namespace hod::chars::select
