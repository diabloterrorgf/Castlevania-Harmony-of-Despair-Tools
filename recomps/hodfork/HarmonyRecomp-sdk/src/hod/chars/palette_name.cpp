// OpenHoD: a palette's name, typed on the pad (palette_name.h).
#include "palette_name.h"

#include <algorithm>
#include <utility>

namespace hod::chars::palette {
namespace {

size_t LettersIn(const std::string& s) {
  return size_t(std::count_if(s.begin(), s.end(), [](char c) { return (uint8_t(c) & 0xC0) != 0x80; }));
}

}  // namespace

std::string Utf8(uint32_t c) {
  std::string s;
  if (c < 0x80) {
    s += char(c);
  } else if (c < 0x800) {
    s += char(0xC0 | c >> 6), s += char(0x80 | (c & 63));
  } else if (c < 0x10000) {
    s += char(0xE0 | c >> 12), s += char(0x80 | (c >> 6 & 63)), s += char(0x80 | (c & 63));
  } else {
    s += char(0xF0 | c >> 18), s += char(0x80 | (c >> 12 & 63)), s += char(0x80 | (c >> 6 & 63)), s += char(0x80 | (c & 63));
  }
  return s;
}

std::vector<std::vector<uint32_t>> NameLetters(bool japanese, const std::function<bool(uint32_t)>& drawable) {
  const std::u32string more = U"-.'&0123456789!?#+()/:,";
  std::vector<std::u32string> sets = {
      U"ABCDEFGHIJKLMNOPQRSTUVWXYZ" + more,
      U"abcdefghijklmnopqrstuvwxyz" + more,
      U"ÀÁÂÄÇÈÉÊËÌÍÎÏÑÒÓÔÖÙÚÛÜßàáâäçèéêëìíîïñòóôöùúûü",
  };
  if (japanese)
    for (const auto& [first, last] : {std::pair<char32_t, char32_t>{0x3041, 0x3093}, {0x30A1, 0x30F4}}) {
      std::u32string kana;
      for (char32_t c = first; c <= last; ++c) kana += c;
      sets.push_back(kana + char32_t(0x30FC));  // (the long mark)
    }
  std::vector<std::vector<uint32_t>> pages;
  for (const std::u32string& set : sets) {
    std::vector<uint32_t> page;
    for (const char32_t c : set) {
      if (!drawable(uint32_t(c))) continue;
      if (page.size() == size_t(NameGrid::kCells)) pages.push_back(std::exchange(page, {}));
      page.push_back(uint32_t(c));
    }
    if (!page.empty()) pages.push_back(std::move(page));
  }
  return pages;
}

NameGrid::NameGrid(std::string name, std::vector<std::vector<uint32_t>> letters)
    : name_(std::move(name)), letters_(std::move(letters)) {}

const std::vector<uint32_t>& NameGrid::Letters() const {
  static const std::vector<uint32_t> none;
  return page_ < letters_.size() ? letters_[page_] : none;
}

int NameGrid::Rows() const { return (int(Letters().size()) + kInRow - 1) / kInRow; }
int NameGrid::InRow(int row) const { return row >= Rows() ? kKeys : std::min(kInRow, int(Letters().size()) - row * kInRow); }

void NameGrid::Clamp() {
  row_ = std::clamp(row_, 0, Rows());
  column_ = std::clamp(column_, 0, InRow(row_) - 1);
}

NameGrid::Said NameGrid::Turn(int by) {
  const int n = int(letters_.size());
  if (n < 2) return Said::Refused;
  const bool keys = OnKeys();
  page_ = size_t(((int(page_) + by) % n + n) % n);
  if (keys) row_ = Rows();
  Clamp();
  return Said::Moved;
}

NameGrid::Said NameGrid::Put(uint32_t code) {
  const std::string s = Utf8(code);
  if (LettersIn(name_) >= kMaxLetters || name_.size() + s.size() > kMaxBytes) return Said::Refused;
  name_ += s;
  return Said::Changed;
}

NameGrid::Said NameGrid::Delete() {
  if (name_.empty()) return Said::Refused;
  while (name_.size() > 1 && (uint8_t(name_.back()) & 0xC0) == 0x80) name_.pop_back();
  name_.pop_back();
  return Said::Changed;
}

std::string NameGrid::Result() const {
  const size_t a = name_.find_first_not_of(' '), b = name_.find_last_not_of(' ');
  return a == std::string::npos ? std::string() : name_.substr(a, b - a + 1);
}

NameGrid::Said NameGrid::Finish() const { return Result().empty() ? Said::Refused : Said::Done; }

NameGrid::Said NameGrid::Press(Button b) {
  switch (b) {
    case Button::B: return Said::Cancel;
    case Button::X: return Delete();
    case Button::Y: return Put(' ');
    case Button::YHeld: return Said::None;
    case Button::Start: return Finish();
    case Button::A:
      if (!OnKeys()) return Put(Letters()[size_t(row_ * kInRow + column_)]);
      return Key(column_) == Key::Space ? Put(' ') : Key(column_) == Key::Delete ? Delete() : Finish();
    case Button::Left:
    case Button::Right: {
      const int n = InRow(row_);
      column_ = (column_ + (b == Button::Right ? 1 : n - 1)) % n;
      return Said::Moved;
    }
    case Button::Up:
    case Button::Down: {
      const int rows = Rows() + 1;
      const bool was = OnKeys();
      row_ = (row_ + (b == Button::Down ? 1 : rows - 1)) % rows;
      // (the three keys lie under the ten columns: the nearest one, and back to the middle of what it covers)
      if (OnKeys() && !was) column_ = column_ * kKeys / kInRow;
      else if (was && !OnKeys()) column_ = (2 * column_ + 1) * kInRow / (2 * kKeys);
      Clamp();
      return Said::Moved;
    }
  }
  return Said::None;
}

}  // namespace hod::chars::palette
