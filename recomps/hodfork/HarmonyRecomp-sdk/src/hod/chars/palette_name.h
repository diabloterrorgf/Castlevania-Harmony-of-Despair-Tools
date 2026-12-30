// OpenHoD: a palette's name, typed with a letter grid on the pad (OPENHOD_CUSTOM_PALETTES.md section 3; row
// T-recomp-fork-palette-more). The logic only: palette_page.h places it, ports/palette_page_game.cpp gives the letters the
// game's font has. No SDK headers: unit-tested natively (src/hod/tests/test_palette_name.cpp).
#pragma once

#include <cstddef>
#include <cstdint>
#include <functional>
#include <string>
#include <vector>

#include "palette_edit.h"

namespace hod::chars::palette {

// The letters by page: capitals, small letters, letters with accents and signs, and in Japanese the kana. Only what `drawable`
// says yes to; a page with nothing on it is left out. At most NameGrid::kCells to a page.
std::vector<std::vector<uint32_t>> NameLetters(bool japanese, const std::function<bool(uint32_t)>& drawable);
std::string Utf8(uint32_t code);

class NameGrid {
 public:
  static constexpr int kInRow = 10, kRows = 5, kCells = kInRow * kRows;
  static constexpr size_t kMaxLetters = 24, kMaxBytes = 255;  // (the save keeps 255 bytes)
  enum class Key { Space, Delete, Done };                     // the row under the letters
  static constexpr int kKeys = 3;
  enum class Said { None, Moved, Changed, Refused, Cancel, Done };

  NameGrid(std::string name, std::vector<std::vector<uint32_t>> letters);

  // A: the letter or key under the cursor. X deletes the last letter, Y puts a space, Start is Done, B Cancel.
  Said Press(Button b);
  Said Turn(int by);  // to another page of letters (LB, RB)

  const std::string& Name() const { return name_; }  // as typed
  std::string Result() const;                        // without spaces at its ends; never empty after Said::Done
  const std::vector<uint32_t>& Letters() const;
  size_t Page() const { return page_; }
  size_t Pages() const { return letters_.size(); }
  bool OnKeys() const { return row_ == Rows(); }
  int Row() const { return row_; }
  int Column() const { return column_; }  // on the keys: 0-2

 private:
  int Rows() const;            // of letters on this page
  int InRow(int row) const;    // cells in that row (the keys' too)
  void Clamp();
  Said Put(uint32_t code);
  Said Delete();
  Said Finish() const;

  std::string name_;
  std::vector<std::vector<uint32_t>> letters_;
  size_t page_ = 0;
  int row_ = 0, column_ = 0;
};

}  // namespace hod::chars::palette
