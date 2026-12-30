// harmonyrecomp - controller button remapping and the per-copy pad option: the logic, with no SDK types, so
// src/tests/test_pad_remap.cpp can test it offline. controller_remap.cpp puts it on the SDK's pad filter.
//
// HoD Tools (the Mod Loader) decides the input setup (user, 2026-12-12: "Input will be decided by HoD Tools input
// configuration"): it writes remap.* and the hid.* settings into OpenHoD.toml before the start, and the
// game has no remap screen of its own (docs/research/OPENHOD_LAUNCHER_SPEC.md section 2.1).
#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <string>
#include <string_view>

namespace harmony::remap {

constexpr size_t kCount = 16;
// Source of a game button that nothing presses ("None", or an empty value).
constexpr uint8_t kNone = 0xFF;
// A value that names no button: the game button keeps its own physical button (and the app logs it).
constexpr uint8_t kUnknown = 0xFE;

// The game buttons, in the order of the remap.* settings.
struct ButtonInfo {
  const char* name;   // value in the settings: "A", "LT", "Up", ...
  const char* key;    // remap.<key>
  const char* label;  // for logs and a launcher page
};
const std::array<ButtonInfo, kCount>& Buttons();

// Index of a physical button named by a setting value. Case is ignored; surrounding spaces too. "None" and ""
// give kNone; anything else unknown gives kUnknown.
uint8_t IndexOf(std::string_view name);

// For each game button, the index of the physical button that presses it, or kNone.
using Table = std::array<uint8_t, kCount>;
Table IdentityTable();
bool IsIdentity(const Table& table);

// The pad fields the mapping touches (the SDK's PadState: buttons and the two triggers; sticks pass through).
struct PadButtons {
  uint16_t buttons = 0;
  uint8_t left_trigger = 0;
  uint8_t right_trigger = 0;
};

// A trigger pulled further than this counts as pressed when it stands in for a button (XInput's threshold).
constexpr uint8_t kTriggerThreshold = 30;

// Rewrites a pad: each game button reads what its physical button reads. A trigger mapped to a trigger keeps its
// analog value; a button mapped to a trigger reads fully pulled or released; a trigger mapped to a button counts
// past kTriggerThreshold. Guide and the unused bit 0x0800 pass through.
void Apply(const Table& table, PadButtons& pad);

// The per-copy pad option, HOD_PAD (and copy.txt "pad"): "1" to "4" = only that pad (its player light) plays this
// copy, as player 1; "<n>f" = the same, and pads read neutral while this copy's window is not in front (XInput has
// 4 users, so copies 4-6 share pad 4 that way). Maps onto the SDK settings hid.only_pad and hid.background_input.
struct PadOption {
  bool valid = false;
  uint32_t pad = 0;    // 1-4
  bool focus = false;  // "<n>f"
};
PadOption ParsePadOption(std::string_view text);

}  // namespace harmony::remap
