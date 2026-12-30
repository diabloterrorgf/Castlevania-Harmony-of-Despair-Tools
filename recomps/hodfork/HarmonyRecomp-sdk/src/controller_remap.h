// harmonyrecomp - controller button remapping on the SDK's pad filter (FORK_SDK_NEWEST.md section 7, P5).
//
// Each game button has a setting naming the physical button that presses it: remap.a = "B" makes the B button act
// as A in the game. HoD Tools writes these settings before the start (pad_remap.h); a change while the game runs
// (the console, later the Mod Loader's pipe) applies at once. The SDK applies the filter to pads only, before every
// reader: the title's reads, the presses latched between two reads (FORK_SDK_NEWEST.md section 5) and the pad
// navigation of dialogs. Keyboard and mouse emulation has its own hid.keybind_* settings.
#pragma once

#include <string>
#include <string_view>
#include <vector>

namespace rex {
class SettingsRegistry;
}
namespace rex::hid {
class IInputSystem;
}

namespace harmony {

class RemapSettings;

// The game's input defaults, set in OnConfigure (the title layer: the settings file HoD Tools writes and the
// command line still win):
//   hid.drivers = "xinput,sdl3" on Windows: Xbox and ViGEm pads take the XInput driver's 1 ms poll, which latches
//     taps shorter than a frame (FORK_SDK_NEWEST.md section 5); other pads come through SDL3;
//   hid.shared_pads = true: every pad controls player 1, as v0.8's merge_controllers did (HoD reads one pad).
// Then the per-copy pad option (pad_remap.h ParsePadOption) from HOD_PAD, at the environment layer, so it beats
// a value in the settings file as the proxy's HOD_PAD did: hid.only_pad = n; "<n>f" also sets
// hid.background_input = false. Lines for the log go to notes.
void ApplyInputDefaults(rex::SettingsRegistry& settings, std::vector<std::string>& notes);
// The per-copy pad option from another source (the mod host's copy.txt "pad" line). Empty text does nothing.
// source names it in the notes. Call in OnConfigure (hid.only_pad is init-only).
void ApplyPadOption(rex::SettingsRegistry& settings, std::string_view text, std::string_view source,
                    std::vector<std::string>& notes);

// Puts the filter on the input system and follows the remap.* settings. Call once the systems run (OnInit).
void InstallControllerRemap(rex::hid::IInputSystem& input, RemapSettings& settings);
// Takes the filter off and stops following the settings. Call before the input system goes (OnShutdown).
void RemoveControllerRemap();

}  // namespace harmony
