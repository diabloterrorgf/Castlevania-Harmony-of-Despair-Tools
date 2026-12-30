// OpenHoD: is a mod's weapon a glyph or a plain weapon in Shanoa's hands (HoD Map Editor
// docs/research/OPENHOD_SCRIPT_VALUES_PLAN.md §5; row T-recomp-fork-mod-script-values).
//
// [code] Her module decides by weapon index, in five functions: has the weapon a melee swing (ctrl entry 263), the
// voice of its use (entry 279), and the attack states 23 (standing), 24 (crouching) and 25 (in the air). It knows her
// six weapons: 15 Confodere (the rapier thrust), 121 Bare Knuckles, 133 Lapiste, 134 Pneuma, 137 and 138 the Custos
// glyphs. Every other index got the cast pose with no cast. The rule here gives a mod's weapon the index the five
// functions compare in place of its own:
//   official                      its own index: the module's answer, unchanged
//   "glyph": true, or no key and  kAsGlyph (133): no swing, the cast of the weapon's own index goes out, voice 30.
//   its row says glyph            (133, not 138, which the title update added: the plain module of a template copy
//                                 hasn't 137-138. All five functions treat 133, 137 and 138 alike)
//   any other mod weapon          `plain`, the module's rapier index: the thrust, a melee hit box, the swing sound
// The weapon a character hosted on her declares as its own ("weapon_index") takes the rapier's place, unless it is a
// glyph by the same rule (glyphw_game.h PlainOf).
// A row says glyph: class 19 (+0x04) and no art for Shanoa (no art files of its own, and her sprite word at +0x64 of
// the row it is drawn by is FFFFFFFF). Over the 145 official weapons that is Lapiste, Pneuma and the two Custos.
//
// hodmods\items.json (the Mod Loader's): "items": [{"id": <weapon id>, "kind": "weapon", "glyph": true | false}]
// The shot such a cast fires: "shot_of" (shotcopies.h).
//
// No SDK headers: unit-tested natively (src/hod/tests/test_glyphw.cpp).
#pragma once

#include <cstdint>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

namespace hod::items::glyphw {

inline constexpr uint32_t kAsGlyph = 133;    // Lapiste
inline constexpr uint32_t kPlain = 15;       // Confodere: the module's own rapier index
inline constexpr uint32_t kGlyphClass = 19;  // a weapon row's +0x04
inline constexpr uint32_t kNoSprite = 0xFFFFFFFF;

struct Data {
  std::vector<std::pair<uint32_t, bool>> glyph;  // weapon id -> the declared "glyph"
  bool Empty() const { return glyph.empty(); }
};

// Parses items.json's text. Bad entries are left out with a line in *log; a file that isn't valid JSON or version 1
// gives false (nothing declared).
bool Parse(std::string_view text, Data* out, std::vector<std::string>* log);
// Sets this start's declarations. Called once at launch, before the game runs.
void Set(Data data);
// The declared "glyph" of weapon `id`: 1, 0, or -1 (none).
int Declared(uint32_t id);

enum class Class : uint8_t { kStock, kGlyph, kPlain };
// What the rule reads of a weapon.
struct Facts {
  bool official = true;
  int declared = -1;        // Declared(id)
  bool has_row = false;     // the game has a row for it (else the module's own answer stands)
  uint32_t row_class = 0;   // +0x04
  bool has_files = false;   // art files of its own (weapon_files.h HasFiles)
  uint32_t sprite = 0;      // Shanoa's sprite word of the row it is drawn by (weapon_files.h ArtIndex)
};
Class ClassOf(const Facts& f);
// The index her module compares for weapon `index` (`plain`: the module's rapier index).
uint32_t AsIndex(Class c, uint32_t index, uint32_t plain);

}  // namespace hod::items::glyphw
