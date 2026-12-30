// openhod: the answer of ctrl vtable entry 266 for a character's mechanic groups (HoD Tools row T-charmods-mix-mechanics,
// docs/research/charhost/CHARACTER_MIX_MECHANICS_DESIGN.md 4.2 item 2).
//
// Entry 265 says whether a player has a mechanic (the bits of ctrl+528). Entry 266 takes the same bits and says whether it
// is at work right now, by the player's state. Only the module that owns a mechanic answers yes; the others' entry 266
// says no. The exe asks it before it shows Charlotte's charge (0x10), draws the mist (0x20), lets a held shield guard
// (0x100) and shows Magnes (0x4 the pull, 0x8 its end), so without an answer those groups would do little or nothing on
// another template's character. The rules below are the modules' own (plain rvas: Alucard 0x11570, Charlotte 0x11650,
// Shanoa 0x11410). Guardians and the second whip button are never asked about; nothing in Maria's or Jonathan's does.
//
// Plain C++: unit-tested in src/hod/tests/test_char_modules.cpp.
#pragma once
#include <cstdint>
#include <iterator>
#include <string_view>

namespace hod::chars::mech {

// The return addresses of the exe's 12 calls of entry 266 (title update 2). Some modules have one shared "return 0"
// function on entry 266 and on others, so the caller tells which entry was asked.
inline constexpr uint32_t kActiveSites[] = {0x82467AD4, 0x8244D144, 0x824680A0, 0x8251D818, 0x8246524C, 0x82453470,
                                            0x82448D88, 0x8245078C, 0x8244A384, 0x82466BC0, 0x8246B738, 0x82467DF8};
inline bool IsActiveSite(uint32_t lr) {
  for (uint32_t s : kActiveSites)
    if (s == lr) return true;
  return false;
}

// Whether group `group` of template `donor` is at work in the donor's state `state` (1-36 are every module's; a borrowed
// state by its donor number; 0 when the player is in a state that is none of the donor's), for the bits asked.
inline bool GroupActive(std::string_view donor, std::string_view group, uint32_t bits, int state) {
  struct Rule {
    const char *donor, *group;
    uint32_t bit;
    int lo, hi;
  };
  static constexpr Rule kRules[] = {
      {"alucard", "mist", 0x20, 37, 38},     {"alucard", "shield", 0x100, 1, 9}, {"alucard", "shield", 0x100, 11, 22},
      {"alucard", "shield", 0x100, 33, 33},  {"charlotte", "charge", 0x10, 37, 39},
      {"shanoa", "magnes", 0x4, 37, 37},     {"shanoa", "magnes", 0x8, 38, 38},
  };
  for (const Rule& r : kRules)
    if ((bits & r.bit) && state >= r.lo && state <= r.hi && donor == r.donor && group == r.group) return true;
  return false;
}

}  // namespace hod::chars::mech
