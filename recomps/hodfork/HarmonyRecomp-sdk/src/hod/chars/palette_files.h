// OpenHoD: the two small files of a custom palette, made in memory from the character's installed body
// (OPENHOD_CUSTOM_PALETTES.md section 4): the body's .opd with another palette name, and its .col with the player's colors.
// The same rules as the tools' looks (HoD Tools tools/hodlib/looks.py, make and _named_palette): frames, boxes, pivots, timing
// and pages stay the character's, byte for byte, so nothing but the colors can differ between two players' PCs.
//
// No SDK headers: unit-tested natively (src/hod/tests/test_palette_files.cpp). Any thread.
#pragma once

#include <bitset>
#include <cstdint>
#include <string>
#include <vector>

#include "palette.h"

namespace hod::chars::palette {

using Bytes = std::vector<uint8_t>;
inline constexpr size_t kColHead = 0x20, kColSize = kColHead + 4096 * 4;
inline constexpr size_t kTexelBytes = 4096 * 4;

// What the editor and Make need to know of an .opd. Every offset in the file is checked: it can come from a mod.
struct BodyInfo {
  std::string col;         // its palette's file name
  size_t col_at = 0;       // where the name's length byte is
  size_t col_room = 0;     // bytes from there that belong to the name
  std::bitset<256> palettes;  // [p]: a part of a frame names palette p
};
bool ReadBody(const Bytes& opd, BodyInfo* out, const char** why = nullptr);

// One of the 256 rows of a .col as 0-255 colors. False: not a palette file the game reads.
bool ReadRow(const Bytes& col, uint32_t row, Row* out);

struct Files {
  std::string opd_name, col_name;  // u<tag>.opd, v<tag>.col
  Bytes opd, col;
};
// The files of `colors` (their row 0: the costume) for this body; the body's other rows follow them (palette_rows.h). The tag comes from the content UUID and both files, so one
// name never has two contents. False: the body can't carry a palette (*why); the base color is then shown.
bool Make(const Bytes& opd, const Bytes& col, const Uuid& character, uint8_t base, const Colors& colors, Files* out,
          const char** why = nullptr);
// The editor's one preview pair per body: its name doesn't follow the colors, its texture is rewritten (Texels).
bool MakePreview(const Bytes& opd, const Bytes& col, uint8_t base, const Colors& colors, Files* out,
                 const char** why = nullptr);

// The pair of a player whose colors aren't here yet: the character's own colors under a name of the player's slot (palette_game.h LatePath).
bool MakeLate(const Bytes& opd, const Bytes& col, uint32_t slot, uint8_t base, Files* out, const char** why = nullptr);

// ---- a weapon drawn in the costume's color (Soma's knuckles, Charlotte's book) ----
// Its frames' part palettes are 0 to m - 1, and costume c shows rows c*m + part. Whether its rows of costumes 1 to 7 are copies of the
// body's (`body_col`), in the same color order: it's found in the files, no weapon and no character is named. A weapon with colors of
// its own (the Cestus) doesn't follow.
bool FollowsCostume(const BodyInfo& weapon, const Bytes& col, const Bytes& body_col);
// Its files for a palette: in the base's rows, each color the player gave another value than the body's own takes it, and the rest stays
// the weapon's. False: it doesn't follow, or can't carry a palette (*why).
bool MakeWeapon(const Bytes& opd, const Bytes& col, const Bytes& body_col, const Uuid& character, uint8_t base, const Colors& colors,
                Files* out, const char** why = nullptr);

// The 4096 texels the game makes of a .col: A, R, G, B in guest order. Empty: not a palette file.
Bytes Texels(const Bytes& col);
// The texels of the preview pair's palette with `colors` (the .col MakePreview would make for them): what the page writes
// into the loaded preview's texture at each change. Empty: not a palette file, or base above 7.
Bytes PreviewTexels(const BodyInfo& body, const Bytes& col, uint8_t base, const Colors& colors);

}  // namespace hod::chars::palette
