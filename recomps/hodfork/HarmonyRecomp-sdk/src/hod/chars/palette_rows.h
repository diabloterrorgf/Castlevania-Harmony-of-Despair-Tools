// OpenHoD: which rows of a character's palette file belong to its body, besides the costume's own row. The same rules as the
// tools' hodlib/bodyrows.py (HoD Tools), with the same bytes as result (work/custom_palette_1221/compare.py):
//
// - a fade: at least 8 rows in equal steps from a costume row to a last row. The body is drawn with them while it glows
//   (Nathan's gold pulse and white flash). With other costume colors they are blended anew, to the same last row. A row of 8
//   or more with the same fade at the same distance is a costume row too (Nathan's 96 stands in for his 7).
// - linked colors: a palette p of 8 or more that the frames name shows row p + costume. A color that is the costume's own in
//   all 8 costumes, and not the same in all of them, belongs to the body (Charlotte's 12); the palette's other equal ones too.
//
// Everything else is an effect, stone or ice and stays. Found in the file itself: no character is named here.
// No SDK headers: unit-tested natively (src/hod/tests/test_palette_files.cpp). Any thread.
#pragma once

#include <bitset>
#include <cstdint>
#include <utility>
#include <vector>

namespace hod::chars::palette {

struct Fade {
  uint32_t from, first, count;  // the row it starts from (not part of it), its first row, how many
  friend bool operator==(const Fade&, const Fade&) = default;
};
struct BodyRows {
  std::vector<Fade> fades;                                // from the costume rows 0-7, the longest first
  std::vector<Fade> stand_ins;                            // from costume rows at 8 and up
  std::vector<std::pair<uint32_t, uint32_t>> linked;      // (palette, color number), ascending
};
// `col`: a whole palette file (kColSize bytes). `palettes`: the palettes the body's frames name.
BodyRows FindBodyRows(const std::vector<uint8_t>& col, const std::bitset<256>& palettes);

// Gives those rows the costume colors that row `base` of *col has now. `stock`: the file they were found in.
void CoverBodyRows(const BodyRows& rows, const std::vector<uint8_t>& stock, uint32_t base, std::vector<uint8_t>* col);

}  // namespace hod::chars::palette
