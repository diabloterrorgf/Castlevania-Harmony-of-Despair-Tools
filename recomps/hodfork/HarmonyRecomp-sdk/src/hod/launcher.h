// OpenHoD started without HoD Tools (HoD Map Editor docs/research/OPENHOD_LAUNCHER_SPEC.md §4).
//
// The Mod Loader marks its starts with HOD_LAUNCHER=1 (§3.1). Without it the exe was double-clicked or started by
// Steam: the game then says once, when the player opens something online, that online play is started from HoD
// Tools, and the F6 window offers "Open HoD Tools" when the copy's openhod.json names the HoD Tools folder
// ("tools_dir", written by the Mod Loader's install, update and every start: tools/modloader/forkinstall.py).
//
// The parts without the SDK (ToolsDirFromStamp, PickLauncher) are unit-tested natively (src/hod/tests/test_launcher.cpp).
#pragma once

#include <filesystem>
#include <functional>
#include <string>
#include <string_view>

namespace hod::launcher {

// The files that open the Mod Loader, in the order they are tried (as forkinstall.TOOLS_LAUNCHERS): the package's
// window, the package's .cmd launcher, a checkout's start script. Off Windows: the start script.
#if defined(_WIN32)
inline constexpr const char* kLaunchers[] = {"HoD Tools.exe", "HoD Mod Loader.cmd", "start-modloader.cmd"};
#else
inline constexpr const char* kLaunchers[] = {"start-modloader.sh"};
#endif

// "tools_dir" of an openhod.json text: an absolute folder, else "" (missing, not a string, relative, bad JSON).
std::filesystem::path ToolsDirFromStamp(std::string_view stamp_text);

// The first of kLaunchers in `dir` for which `exists` is true, else "".
std::filesystem::path PickLauncher(const std::filesystem::path& dir,
                                   const std::function<bool(const std::filesystem::path&)>& exists);

// --- game side (launcher.cpp) ---

// HOD_LAUNCHER=1 in the environment (read once).
bool FromLauncher();

// The launcher to open from F6: only without HOD_LAUNCHER, from openhod.json (else the old hodfork.json) beside the
// exe. Read once per start; "" = no button.
const std::filesystem::path& ToolsLauncher();

// Opens ToolsLauncher() (normal priority, its folder as the working folder). False with `why` when it can't.
bool OpenTools(std::string* why);

// The player opened something online in the game's own menus. Without HOD_LAUNCHER and with online off, the first
// call of a start posts the notice "Online play is started from HoD Tools"; later calls do nothing.
void OnlineOpened();

}  // namespace hod::launcher
