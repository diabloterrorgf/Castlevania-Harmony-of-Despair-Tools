// OpenHoD: the touch controls of a phone (HoD Map Editor docs/research/ANDROID_TOUCH_CONTROLS.md,
// T-recomp-fork-android-touch-controls). The app draws them and follows the fingers (HoD Tools TouchPad.java, TouchArea.java); what
// they come to is an ordinary pad here: the SDK input driver "touchpad", beside SDL's. hid.shared_pads puts both on player 1.
#pragma once

#include <cstdint>
#include <string>
#include <vector>

#include "../softpad/feed.h"

namespace rex {
class IModule;
class SettingsRegistry;
}  // namespace rex

namespace hod::touchpad {

inline constexpr const char* kDrivers = "sdl3,touchpad";
// The pad's id, unlike any SDL gives (they count up from 1): OwnButtons knows it by that.
inline constexpr uint32_t kPadId = 0x746F7563;
inline constexpr unsigned kItemTestKey = 0x86;   // F23 on a PC with HOD_TEST_KEYS=1: the ITEM button

// OnRegisterModules: adds the driver's module.
void Register(std::vector<rex::IModule*>& modules);
// OnConfigure: the driver is read beside SDL's, unless the player's settings name others.
void Configure(rex::SettingsRegistry& settings, std::vector<std::string>& notes);
// What the fingers hold now. there: the controls are on the screen; else there is no such pad, and nothing is held. Any thread.
void Set(bool there, const softpad::State& state);
// A notice shows at the bottom of the picture for so long: the app makes the buttons that stand there faint. Any thread.
void Notice(double seconds);
bool NoticeShows();
// The pad itself (the driver; tests).
softpad::Feed& ThePad();

// Which call of a pad read a filter sees (the SDK's PadFilterPass).
enum class Pass : uint8_t { kState, kPresses, kExtremes };
// The player's changed controller buttons (remap.*) are the controller's: A on the screen is always the game's A. The SDK's pad filter
// that changes them isn't told whose state it has, so its pass filter, which is, puts back what this pad gave in the same read.
// Exact for every table, also one with two game buttons on one, or with none on some. False: another pad, nothing done. Under
// the SDK's input lock, as the driver's reads are.
bool OwnButtons(uint64_t device, Pass pass, uint16_t* buttons, uint8_t* lt, uint8_t* rt);

// The ITEM button (item.h; item_game.cpp). Item: it was pressed, any thread. Arm: once, with title update 2 (the addresses are its).
// Filter: the presses it makes, on the SDK's pad filter after the player's mapping; state: this call sees the pad's state.
void Item();
void Arm();
// LT and RT turn pages on the menu page that is open (turns.h), as of the last frame. Any thread.
bool MenuTurns();
void Filter(uint32_t user, bool state, uint16_t* buttons, uint8_t* lt, uint8_t* rt);

}  // namespace hod::touchpad
