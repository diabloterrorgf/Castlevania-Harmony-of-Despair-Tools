// OpenHoD: controller actions the fork adds to the game's nine (HoD Map Editor docs/research/OPENHOD_MOVE_SLOTS.md
// §4.1; row T-recomp-fork-ingame-controls-page).
//
// The game's own nine actions are a 9-byte map at save +0 (a permutation of the physical buttons 0-8), remapped on the
// Controller Settings page (book page 23). A fork action is bound here, to the same physical-button numbering, so the
// page's glyph and pad pictures draw it unchanged:
//   0 A, 1 B, 2 X, 3 Y, 4 LB, 5 RB, 6 LT, 7 RT, 8 BACK  (kUnbound = none).
// A fork action does not take its button away from a stock action: "Next skill set" is a chord, read only while the
// skill button is held, so it is meant to share a button (A, which also jumps, by default).
//
// Owner: this module. The skill-set switch (moveslots) only reads Binding(). The page (ports/controls_page.cpp) sets
// it; the save keeps it in the OHCB chunk of the OHSV area (ports/controls_save.cpp), version 1, not required.
//
// The state is atomic: the game thread reads it every frame; the page and the save load set it on the same thread.
// This file and controls.cpp do not depend on the save layer, so the codec's unit test links them alone.
#pragma once

#include <cstddef>
#include <cstdint>
#include <vector>

namespace hod::controls {

enum class Action : uint8_t {
  // 0 is reserved (never an action)
  kNextSkillSet = 1,
};
inline constexpr uint8_t kActionCount = 1;  // actions 1..kActionCount

inline constexpr uint8_t kButtons = 9;       // physical buttons 0-8, as the stock map
inline constexpr uint8_t kUnbound = 0xFF;
inline constexpr uint8_t kButtonA = 0;

// The game's logical button code of a physical button (the codes sub_82445228 tests, in the order the stock remap
// sub_823E7C60 reads them): A 13, B 14, X 15, Y 16, LB 7, RB 8, LT 9, RT 10, BACK 6. 0 for kUnbound or out of range.
uint8_t ButtonCode(uint8_t button);

uint8_t Default(Action a);
// The physical button bound to the action (0-8), or kUnbound.
uint8_t Binding(Action a);
// Binds the action to `button` (0-8 or kUnbound). False (nothing changes) for an unknown action, a button above 8, or
// `button == refuse` (the page passes the skill action's current button: a chord of the skill button with itself
// cannot work). True also when the binding already was `button`.
bool SetBinding(Action a, uint8_t button, uint8_t refuse = kUnbound);
// Every action back to its default (the page's "Reset to default"; a new save; a save without OHCB).
void ResetDefaults();
// A load without the chunk (a stock save, a new save; the start of every load): the defaults, and the kept entries of
// unknown actions forgotten.
void Clear();

// Bumped on every change of a binding (SetBinding that changed it, ResetDefaults, Decode): the page compares it with
// the value it took when it opened to know whether its Done must save.
uint32_t Generation();

// The OHCB chunk, version 1: u8 count, then count entries of {u8 action, u8 button}. Encode writes every known
// action, then the entries of unknown actions the last Decode kept (a newer build's actions survive an older build's
// write). Decode starts from the defaults; a malformed chunk (short, a button above 8 that is not kUnbound) keeps the
// defaults for what it could not read and returns false (the save is not refused: the chunk is not required).
inline constexpr uint16_t kChunkVersion = 1;
std::vector<uint8_t> Encode();
// Whether the save needs the chunk: a binding not at its default, or a kept entry of an unknown action.
bool NeedsChunk();
bool Decode(const uint8_t* p, size_t n);

}  // namespace hod::controls
