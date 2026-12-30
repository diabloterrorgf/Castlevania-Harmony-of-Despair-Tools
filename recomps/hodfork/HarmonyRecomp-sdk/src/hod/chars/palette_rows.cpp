// OpenHoD: the rows of a palette file that belong to the body (palette_rows.h).
#include "palette_rows.h"

#include <algorithm>
#include <cstdlib>
#include <cstring>

#include "palette_files.h"

namespace hod::chars::palette {
namespace {

constexpr uint32_t kCostumes = 8, kRows = 256, kMinFade = 8;
constexpr size_t kRowBytes = 64, kColors = 4;  // (the colors of a row start behind color 0)

const uint8_t* At(const Bytes& col, uint32_t row) { return &col[kColHead + row * kRowBytes]; }
bool Alpha(size_t i) { return i % 4 == 3; }  // (transparency isn't compared)

// How far two rows' colors are from each other. Less than 1 a value (45): rows that are alike, no fade.
bool Far(const Bytes& col, uint32_t a, uint32_t b) {
  const uint8_t *x = At(col, a), *t = At(col, b);
  int far = 0;
  for (size_t c = kColors; c < kRowBytes; ++c) far += Alpha(c) ? 0 : std::abs(t[c] - x[c]);
  return far >= 45;
}

// The last row is Far from `from`, and rows first .. first + n - 1 are steps 1 to n from row `from` to the last of them, each value at most 1 off.
bool IsFade(const Bytes& col, uint32_t from, uint32_t first, uint32_t n) {
  const uint8_t *x = At(col, from), *t = At(col, first + n - 1);
  const auto step = [&](uint32_t i) {
    const uint8_t* v = At(col, first + i - 1);
    for (size_t c = kColors; c < kRowBytes; ++c)
      if (!Alpha(c) && std::abs(int(v[c] * n) - int(x[c] * (n - i) + t[c] * i)) > int(n)) return false;
    return true;
  };
  for (uint32_t i = 1; i < n; ++i)  // (the first step rules out nearly every place)
    if (!step(i)) return false;
  return true;
}

// Whether `first` can be the first step of any fade from `from`: at most 1/8 of the way, and 1 off.
bool CanStart(const Bytes& col, uint32_t from, uint32_t first) {
  const uint8_t *x = At(col, from), *v = At(col, first);
  for (size_t c = kColors; c < kRowBytes; ++c)
    if (!Alpha(c) && std::abs(v[c] - x[c]) > 1 + 255 / int(kMinFade) + 1) return false;
  return true;
}

void Blend(const Bytes& stock, const Fade& f, const uint8_t* row, Bytes* col) {
  const uint32_t n = f.count;
  const uint8_t* t = At(stock, f.first + n - 1);
  for (uint32_t i = 1; i < n; ++i) {  // (the last row is the fade's target and stays)
    uint8_t* to = &(*col)[kColHead + (f.first + i - 1) * kRowBytes];
    for (size_t c = kColors; c < kRowBytes; ++c)
      if (!Alpha(c)) to[c] = uint8_t((2 * (row[c] * (n - i) + t[c] * i) + n) / (2 * n));
  }
}

}  // namespace

BodyRows FindBodyRows(const Bytes& col, const std::bitset<256>& palettes) {
  BodyRows out;
  if (col.size() != kColSize) return out;
  std::vector<Fade> all;
  for (uint32_t b = 0; b < kCostumes; ++b) {
    std::bitset<kRows> far;  // (found once: blocks of unused, equal rows would take long otherwise)
    for (uint32_t r = kCostumes; r < kRows; ++r) far[r] = Far(col, b, r);
    for (uint32_t first = kCostumes; first + kMinFade <= kRows; ++first) {
      if (!CanStart(col, b, first)) continue;
      for (uint32_t n = kMinFade; first + n <= kRows; ++n)
        if (far[first + n - 1] && IsFade(col, b, first, n)) all.push_back({b, first, n});
    }
  }
  std::stable_sort(all.begin(), all.end(), [](const Fade& a, const Fade& b) { return a.count > b.count; });
  for (const Fade& f : all)
    if (std::all_of(out.fades.begin(), out.fades.end(),
                    [&](const Fade& g) { return f.first + f.count <= g.first || g.first + g.count <= f.first; }))
      out.fades.push_back(f);
  for (const Fade& f : out.fades)
    for (uint32_t r = kCostumes; r + (f.first - f.from) + f.count <= kRows; ++r) {
      const Fade g{r, r + f.first - f.from, f.count};
      if (!std::memcmp(At(col, g.first + g.count - 1) + kColors, At(col, f.first + f.count - 1) + kColors, kRowBytes - kColors) &&
          Far(col, g.from, g.first + g.count - 1) && IsFade(col, g.from, g.first, g.count))
        out.stand_ins.push_back(g);
    }
  for (uint32_t p = kCostumes; p + kCostumes <= kRows; ++p) {
    if (!palettes[p]) continue;
    std::vector<std::pair<uint32_t, uint32_t>> same;
    bool differ = false;
    for (uint32_t c = 1; c < 16; ++c) {
      bool equal = true, varies = false;
      for (uint32_t k = 0; k < kCostumes; ++k) {
        equal = equal && !std::memcmp(At(col, p + k) + c * 4, At(col, k) + c * 4, 3);
        varies = varies || std::memcmp(At(col, 0) + c * 4, At(col, k) + c * 4, 3);
      }
      if (equal) same.push_back({p, c}), differ = differ || varies;
    }
    if (differ) out.linked.insert(out.linked.end(), same.begin(), same.end());
  }
  return out;
}

void CoverBodyRows(const BodyRows& rows, const Bytes& stock, uint32_t base, Bytes* col) {
  if (stock.size() != kColSize || col->size() != kColSize || base >= kCostumes) return;
  uint8_t row[kRowBytes];
  std::memcpy(row, At(*col, base), kRowBytes);
  for (const Fade& f : rows.stand_ins) std::memcpy(&(*col)[kColHead + f.from * kRowBytes], row, kRowBytes);
  for (const auto* list : {&rows.fades, &rows.stand_ins})
    for (const Fade& f : *list) Blend(stock, f, row, col);
  for (const auto& [p, c] : rows.linked) std::memcpy(&(*col)[kColHead + (p + base) * kRowBytes + c * 4], row + c * 4, 3);
}

}  // namespace hod::chars::palette
