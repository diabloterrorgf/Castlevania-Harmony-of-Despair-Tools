// OpenHoD: a custom palette's files (palette_files.h).
#include "palette_files.h"

#include <algorithm>
#include <cstdlib>
#include <cstring>
#include <initializer_list>
#include <utility>

#include "palette_rows.h"

namespace hod::chars::palette {
namespace {

constexpr uint32_t kCostumes = 8;

struct Reader {
  const Bytes& d;
  bool Has(size_t at, size_t n) const { return at <= d.size() && n <= d.size() - at; }
  uint32_t U16(size_t at) const { return uint32_t(d[at]) << 8 | d[at + 1]; }
  uint32_t U32(size_t at) const { return U16(at) << 16 | U16(at + 2); }
};

// The largest stored channel value: by the depth byte of the file's head.
int Top(const Bytes& col) { return col[0x1F] == 0 ? 255 : col[0x1F] == 1 ? 63 : 31; }
uint8_t Up(int v, int top) {
  if (top == 255) return uint8_t(v);
  return uint8_t(std::min(255, top == 63 ? v << 2 | v >> 4 : v << 3 | v >> 2));
}
uint8_t Down(int v, int top) { return uint8_t((v * top + 127) / 255); }

bool No(const char** why, const char* what) {
  if (why) *why = what;
  return false;
}

// The body's palette file with `colors` in it (the rows that follow the costume too).
bool Colored(const BodyInfo& body, const Bytes& col, uint8_t base, const Colors& colors, Bytes* out, const char** why) {
  if (col.size() != kColSize) return No(why, "its palette is not a palette file");
  if (base >= kCostumes) return No(why, "base color");
  Bytes& to_col = *out;
  to_col = col;
  const int top = Top(col);
  // A part with palette p shows row p + color: with a part on 1 to 7 the other costume rows aren't ours to change.
  bool one = false;
  for (uint32_t p = 1; p < kCostumes; ++p) one = one || body.palettes[p];
  for (uint32_t r = one ? base : 0; r < (one ? base + 1u : kCostumes); ++r)
    for (int c = 0; c < kRowColors; ++c) {
      uint8_t* to = &to_col[kColHead + (size_t(r) * kRowColors + size_t(c)) * 4];
      // (every row starts as the base's, its transparency too: the costume's rows are then all alike)
      std::memcpy(to, &col[kColHead + (size_t(base) * kRowColors + size_t(c)) * 4], 4);
      const auto it = colors.find({uint8_t(0), uint8_t(c)});
      if (it == colors.end()) continue;
      to[0] = Down(it->second.b, top), to[1] = Down(it->second.g, top), to[2] = Down(it->second.r, top);
    }
  CoverBodyRows(FindBodyRows(col, body.palettes), col, base, &to_col);
  return true;
}

// The pair of `opd` and the palette file `made`, under a name of `what` and of the files it was made from.
bool Named(const Bytes& opd, const BodyInfo& body, Bytes made, const std::string& what, std::initializer_list<const Bytes*> from,
           Files* out, const char** why) {
  Files f;
  f.col = std::move(made);
  Bytes h(what.begin(), what.end());
  uint8_t one_hash[20];
  for (const Bytes* b : from) {
    ids::Sha1(b->data(), b->size(), one_hash);
    h.insert(h.end(), one_hash, one_hash + 20);
  }
  ids::Sha1(h.data(), h.size(), one_hash);
  std::string tag;
  for (int i = 0; i < 5; ++i) tag += "0123456789abcdef"[one_hash[i] >> 4], tag += "0123456789abcdef"[one_hash[i] & 15];
  f.opd_name = "u" + tag + ".opd", f.col_name = "v" + tag + ".col";
  if (body.col_room < 1 + f.col_name.size()) return No(why, "no room for a palette name");
  f.opd = opd;
  std::memset(&f.opd[body.col_at], 0, body.col_room);
  f.opd[body.col_at] = uint8_t(f.col_name.size());
  std::memcpy(&f.opd[body.col_at + 1], f.col_name.data(), f.col_name.size());
  *out = std::move(f);
  return true;
}

bool Build(const Bytes& opd, const Bytes& col, uint8_t base, const Colors& colors, const std::string& what, Files* out,
           const char** why) {
  BodyInfo body;
  Bytes made;
  return ReadBody(opd, &body, why) && Colored(body, col, base, colors, &made, why) &&
         Named(opd, body, std::move(made), what, {&opd, &col}, out, why);
}

// How many rows a costume has in a weapon's palette file; 0: more than the file has room for, or no parts.
uint32_t RowsPerCostume(const BodyInfo& weapon) {
  uint32_t m = 0;
  for (uint32_t p = 0; p < 256; ++p)
    if (weapon.palettes[p]) m = p + 1;
  return m * kCostumes <= 256 ? m : 0;
}

bool Near(const Rgb& a, const Rgb& b) {
  constexpr int kNear = 8;  // one step of the 5-bit files
  return std::abs(a.r - b.r) <= kNear && std::abs(a.g - b.g) <= kNear && std::abs(a.b - b.b) <= kNear;
}

}  // namespace

bool ReadBody(const Bytes& opd, BodyInfo* out, const char** why) {
  const Reader r{opd};
  if (!r.Has(0, 0x4C) || opd[8] != 0x0F || r.U16(0x18) != 5) return No(why, "not a sprite file the game loads");
  size_t at[5], size[5];
  for (size_t i = 0; i < 5; ++i) {
    at[i] = r.U32(0x24 + 8 * i), size[i] = r.U32(0x28 + 8 * i);
    if (!r.Has(at[i], size[i])) return No(why, "a section outside the file");
  }
  BodyInfo b;
  if (size[1] < 5 + 16) return No(why, "no palette name");
  b.col_at = at[1] + 5;
  const size_t len = opd[b.col_at];
  b.col_room = std::max<size_t>(16, 1 + len);
  if (!len || size[1] < 5 + b.col_room) return No(why, "no palette name");
  b.col.assign(reinterpret_cast<const char*>(&opd[b.col_at + 1]), len);
  if (size[3] < 16) return No(why, "no frames");
  const size_t end = at[3] + size[3];
  size_t p = at[3] + 16;
  for (uint32_t n = r.U16(at[3]); n; --n) {
    if (end - p < 45) return No(why, "a frame outside its section");
    const size_t boxes = r.U16(p + 39) * size_t(8), parts = r.U16(p + 41);
    if (end - p - 45 < boxes + parts * 22) return No(why, "a frame outside its section");
    p += 45 + boxes;
    for (size_t i = 0; i < parts; ++i, p += 22)
      b.palettes.set(opd[p + 14]);
  }
  *out = std::move(b);
  return true;
}

bool ReadRow(const Bytes& col, uint32_t row, Row* out) {
  if (col.size() != kColSize || row > 255) return false;
  const int top = Top(col);
  for (int c = 0; c < kRowColors; ++c) {
    const uint8_t* e = &col[kColHead + (size_t(row) * kRowColors + size_t(c)) * 4];
    (*out)[size_t(c)] = {Up(e[2], top), Up(e[1], top), Up(e[0], top)};
  }
  (*out)[0] = {};
  return true;
}

bool Make(const Bytes& opd, const Bytes& col, const Uuid& character, uint8_t base, const Colors& colors, Files* out,
          const char** why) {
  const std::string what = ids::Format(ContentUuid(character, base, colors));
  return Build(opd, col, base, colors, what, out, why);
}

bool MakePreview(const Bytes& opd, const Bytes& col, uint8_t base, const Colors& colors, Files* out, const char** why) {
  const std::string what = "preview " + std::to_string(base);  // (which rows change goes by the base)
  return Build(opd, col, base, colors, what, out, why);
}

bool MakeLate(const Bytes& opd, const Bytes& col, uint32_t slot, uint8_t base, Files* out, const char** why) {
  return Build(opd, col, base, {}, "late " + std::to_string(slot) + " " + std::to_string(base), out, why);
}

bool FollowsCostume(const BodyInfo& weapon, const Bytes& col, const Bytes& body_col) {
  constexpr int kOff = 2;  // colors a row may have of its own (the knuckles' costume 7 has one)
  const uint32_t m = RowsPerCostume(weapon);
  if (!m || col.size() != kColSize || body_col.size() != kColSize) return false;
  bool differ = false;  // (costumes that are all alike show nothing)
  Row first{};
  for (uint32_t c = 1; c < kCostumes; ++c) {
    Row body, own;
    ReadRow(body_col, c, &body);
    if (c == 1) first = body;
    differ = differ || body != first;
    for (uint32_t p = 0; p < m; ++p) {
      if (!weapon.palettes[p]) continue;
      ReadRow(col, c * m + p, &own);
      int off = 0;
      for (size_t i = 1; i < size_t(kRowColors); ++i) off += !Near(body[i], own[i]);
      if (off > kOff) return false;
    }
  }
  return differ;
}

bool MakeWeapon(const Bytes& opd, const Bytes& col, const Bytes& body_col, const Uuid& character, uint8_t base, const Colors& colors,
                Files* out, const char** why) {
  BodyInfo weapon;
  if (!ReadBody(opd, &weapon, why)) return false;
  if (base >= kCostumes) return No(why, "base color");
  if (!FollowsCostume(weapon, col, body_col)) return No(why, "it doesn't follow the costume");
  const uint32_t m = RowsPerCostume(weapon);
  const int top = Top(col);
  Row body;
  ReadRow(body_col, base, &body);
  Bytes made = col;
  for (uint32_t p = 0; p < m; ++p)
    for (const auto& [at, rgb] : colors) {
      if (at.first != 0 || !at.second || at.second >= kRowColors || rgb == body[at.second]) continue;
      uint8_t* to = &made[kColHead + ((size_t(base) * m + p) * kRowColors + at.second) * 4];
      to[0] = Down(rgb.b, top), to[1] = Down(rgb.g, top), to[2] = Down(rgb.r, top);
    }
  return Named(opd, weapon, std::move(made), "weapon " + ids::Format(ContentUuid(character, base, colors)), {&opd, &col, &body_col},
               out, why);
}

Bytes PreviewTexels(const BodyInfo& body, const Bytes& col, uint8_t base, const Colors& colors) {
  Bytes c;
  return Colored(body, col, base, colors, &c, nullptr) ? Texels(c) : Bytes{};
}

Bytes Texels(const Bytes& col) {
  if (col.size() != kColSize) return {};
  const int top = Top(col);
  Bytes t(kTexelBytes);
  for (size_t i = 0; i < 4096; ++i) {
    const uint8_t* e = &col[kColHead + i * 4];
    t[i * 4] = uint8_t(255 - std::min<int>(e[3], 15) * 255 / 15);
    t[i * 4 + 1] = Up(e[2], top), t[i * 4 + 2] = Up(e[1], top), t[i * 4 + 3] = Up(e[0], top);
  }
  return t;
}

}  // namespace hod::chars::palette
