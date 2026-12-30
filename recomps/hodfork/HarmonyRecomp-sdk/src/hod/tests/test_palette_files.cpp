// openhod: a custom palette's files (src/hod/chars/palette_files.h). With arguments it writes the files of a real body, for the
// comparison with the tools (HoD Tools work/custom_palette_1221/compare.py):
//   test_palette_files <body.opd> <palette.col> <base> <45 hex digits x 2> <out.opd> <out.col>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iterator>
#include <random>

#include "../chars/palette_files.h"
#include "../chars/palette_rows.h"

using namespace hod::chars::palette;

static int g_fail = 0;
#define CHECK(c) \
  do { if (!(c)) { std::printf("FAIL line %d: %s\n", __LINE__, #c); ++g_fail; } } while (0)

static void W16(Bytes& b, size_t at, uint32_t v) { b[at] = uint8_t(v >> 8), b[at + 1] = uint8_t(v); }
static void W32(Bytes& b, size_t at, uint32_t v) { W16(b, at, v >> 16), W16(b, at + 2, v & 0xFFFF); }
static Uuid U() {
  Uuid u;
  hod::ids::Parse("00000000-0000-4000-8000-000000000009", &u);
  return u;
}

// A small body: one frame with a box and two parts, the second with palette `pal`.
static Bytes Opd(uint8_t pal) {
  Bytes b(0x50, 0);
  const size_t sizes[5] = {16, 232, 16 + 38, 16 + 45 + 8 + 44, 16};
  size_t at = b.size();
  b[8] = 0x0F;
  W16(b, 0x18, 5);
  for (size_t i = 0; i < 5; ++i) W32(b, 0x24 + 8 * i, uint32_t(at)), W32(b, 0x28 + 8 * i, uint32_t(sizes[i])), at += sizes[i];
  b.resize(at, 0x11);
  W32(b, 0x20, uint32_t(at));
  const size_t s1 = 0x50 + 16;
  std::memcpy(&b[s1 + 5], "\x0a" "p_test.col", 11);
  const size_t s3 = s1 + 232 + 54;
  W16(b, s3, 1);
  W16(b, s3 + 16 + 39, 1), W16(b, s3 + 16 + 41, 2);
  b[s3 + 16 + 45 + 8 + 14] = 0, b[s3 + 16 + 45 + 8 + 22 + 14] = pal;
  return b;
}
static Bytes Col(uint8_t depth) {
  Bytes c(kColSize, 0);
  c[0x1F] = depth;
  std::mt19937 rng(5);
  const int top = depth == 0 ? 255 : depth == 1 ? 63 : 31;
  for (size_t i = 0; i < 4096; ++i) {
    for (size_t k = 0; k < 3; ++k) c[kColHead + i * 4 + k] = uint8_t(rng() % uint32_t(top + 1));
    c[kColHead + i * 4 + 3] = uint8_t(i % 16 ? 0 : 15);
  }
  return c;
}

static void Files_() {
  Row mine;
  for (int i = 1; i < kRowColors; ++i) mine[size_t(i)] = {uint8_t(i * 16), uint8_t(255 - i), uint8_t(i)};
  const Colors colors = FromRow(mine);
  for (const uint8_t depth : {uint8_t(0), uint8_t(1), uint8_t(2)}) {
    const Bytes opd = Opd(0), col = Col(depth);
    Files f;
    CHECK(Make(opd, col, U(), 3, colors, &f));
    CHECK(f.opd.size() == opd.size() && f.col.size() == col.size() && f.col_name.size() == 15 && f.opd_name.size() == 15);
    BodyInfo b;
    CHECK(ReadBody(opd, &b) && b.col == "p_test.col" && b.palettes == 1u);
    const size_t at = b.col_at;
    CHECK(ReadBody(f.opd, &b) && b.col == f.col_name);
    for (size_t i = 0; i < opd.size(); ++i)
      if (i < at || i >= at + 16) CHECK(opd[i] == f.opd[i]);  // only the palette's name
    Row r, was;
    for (uint32_t k = 0; k < 8; ++k) {
      CHECK(ReadRow(f.col, k, &r));
      for (size_t c = 1; c < 16; ++c) {
        const int slack = depth == 0 ? 0 : depth == 1 ? 3 : 5;
        CHECK(std::abs(r[c].r - mine[c].r) <= slack && std::abs(r[c].g - mine[c].g) <= slack && std::abs(r[c].b - mine[c].b) <= slack);
      }
    }
    CHECK(std::memcmp(&f.col[kColHead + 8 * 64], &col[kColHead + 8 * 64], 248 * 64) == 0);
    for (size_t i = 0; i < 4096; i += 16) CHECK(f.col[kColHead + i * 4 + 3] == 15);  // color 0 stays transparent
    // the character's own colors, read and written back, are the same bytes
    CHECK(ReadRow(col, 3, &was) && Make(opd, col, U(), 3, FromRow(was), &f));
    CHECK(std::memcmp(&f.col[kColHead + 3 * 64], &col[kColHead + 3 * 64], 64) == 0);
    // a part on palette 2: only the base's row
    Files g;
    CHECK(Make(Opd(2), col, U(), 3, colors, &g));
    for (uint32_t k = 0; k < 256; ++k)
      CHECK((std::memcmp(&g.col[kColHead + k * 64], &col[kColHead + k * 64], 64) == 0) == (k != 3));
    const Bytes t = Texels(g.col);
    CHECK(ReadRow(g.col, 3, &r) && t.size() == kTexelBytes && t[(3 * 16 + 5) * 4] == 255 && t[3 * 64] == 0 &&
          t[(3 * 16 + 5) * 4 + 1] == r[5].r && t[(3 * 16 + 5) * 4 + 3] == r[5].b);
  }
  // names: other colors, another body or base = another name; the preview's stays
  const Bytes opd = Opd(0), col = Col(2);
  Colors other = colors;
  other[{uint8_t(0), uint8_t(4)}].r ^= 0x80;
  Files a, b, c, d, p, q;
  CHECK(Make(opd, col, U(), 3, colors, &a) && Make(opd, col, U(), 3, other, &b) && Make(opd, Col(1), U(), 3, colors, &c) &&
        Make(opd, col, U(), 2, colors, &d));
  CHECK(a.opd_name != b.opd_name && a.opd_name != c.opd_name && a.opd_name != d.opd_name);
  CHECK(MakePreview(opd, col, 3, colors, &p) && MakePreview(opd, col, 3, other, &q) && p.opd_name == q.opd_name && p.col != q.col &&
        p.opd_name != a.opd_name);
  // the page's live texels: what the preview pair's .col would give, with no file made
  BodyInfo info;
  CHECK(ReadBody(opd, &info) && PreviewTexels(info, col, 3, other) == Texels(q.col) &&
        PreviewTexels(info, col, 3, colors) == Texels(p.col) && PreviewTexels(info, col, 8, colors).empty() &&
        PreviewTexels(info, Bytes(10), 3, colors).empty());
}

// A file with two fades from row 0 (8 and 20 rows), the longer one again from row 96, and palette 12 with two linked colors.
static void BodyRows_() {
  const Bytes plain = Col(2);
  std::bitset<256> none, twelve;
  twelve.set(12).set(250);
  BodyRows r = FindBodyRows(plain, twelve);
  CHECK(r.fades.empty() && r.stand_ins.empty() && r.linked.empty());
  Bytes col = plain;
  const auto at = [](uint32_t row, uint32_t c) { return kColHead + (row * 16 + c) * 4; };
  const auto fade = [&](Bytes& b, uint32_t from, uint32_t first, uint32_t n, uint32_t target) {
    for (uint32_t c = 1; c < 16; ++c)
      for (size_t k = 0; k < 3; ++k) {
        const uint32_t x = b[at(from, c) + k], t = plain[at(target, c) + k];
        for (uint32_t i = 1; i <= n; ++i) b[at(first + i - 1, c) + k] = uint8_t((x * (n - i) + t * i) / n);  // (rounded down)
      }
  };
  fade(col, 0, 20, 20, 200), fade(col, 0, 40, 8, 201), fade(col, 96, 116, 20, 200);
  for (uint32_t k = 0; k < 8; ++k)
    for (uint32_t c : {4u, 9u}) std::memcpy(&col[at(12 + k, c)], &col[at(k, c)], 3);
  r = FindBodyRows(col, twelve);
  CHECK((r.fades == std::vector<Fade>{{0, 20, 20}, {0, 40, 8}}));
  CHECK((r.stand_ins == std::vector<Fade>{{96, 116, 20}}));
  CHECK((r.linked == std::vector<std::pair<uint32_t, uint32_t>>{{12, 4}, {12, 9}}));
  CHECK(FindBodyRows(col, none).linked.empty());  // no frame names palette 12

  Row mine{};
  for (int i = 1; i < kRowColors; ++i) mine[size_t(i)] = {uint8_t(i * 16), uint8_t(255 - i), uint8_t(i)};
  Files f;
  CHECK(Make(Opd(12), col, U(), 5, FromRow(mine), &f));
  Bytes want = col;
  for (uint32_t k = 0; k < 8; ++k) std::memcpy(&want[at(k, 0)], &f.col[at(5, 0)], 64);
  std::memcpy(&want[at(96, 0)], &f.col[at(5, 0)], 64);
  for (const Fade& x : {Fade{0, 20, 20}, Fade{0, 40, 8}, Fade{96, 116, 20}})
    for (uint32_t i = 1; i < x.count; ++i)
      for (uint32_t c = 1; c < 16; ++c)
        for (size_t k = 0; k < 3; ++k) {
          const double a = f.col[at(5, c) + k], t = col[at(x.first + x.count - 1, c) + k];
          const uint8_t got = f.col[at(x.first + i - 1, c) + k];
          CHECK(std::abs(got - (a + (t - a) * i / x.count)) <= 0.5);
          want[at(x.first + i - 1, c) + k] = got;
        }
  for (uint32_t c : {4u, 9u}) std::memcpy(&want[at(17, c)], &f.col[at(5, c)], 3);  // (12 + base)
  CHECK(want == f.col);  // nothing else changed
  // the base's own colors: the blended rows come out as they were, but for the rounding
  Row own;
  CHECK(ReadRow(col, 0, &own) && Make(Opd(12), col, U(), 0, FromRow(own), &f));
  for (uint32_t row = 20; row < 48; ++row)
    for (uint32_t i = 0; i < 64; ++i) CHECK(std::abs(int(f.col[at(row, 0) + i]) - int(col[at(row, 0) + i])) <= 1);
  // rows that are all alike are no fade
  Bytes same = plain;
  for (uint32_t row = 100; row < 160; ++row) std::memcpy(&same[at(row, 0)], &same[at(3, 0)], 64);
  CHECK(FindBodyRows(same, none).fades.empty());
  // nor is an unused file, and it doesn't take long (the page makes the preview anew while a slider moves)
  Bytes black(kColSize, 0);
  black[0x1F] = 2;
  const auto start = std::chrono::steady_clock::now();
  for (int i = 0; i < 10; ++i) CHECK(FindBodyRows(black, twelve).fades.empty() && FindBodyRows(col, twelve).fades.size() == 2);
  const double ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - start).count() / 20;
  std::printf("  one file's rows: %.2f ms\n", ms);
  CHECK(ms < 20);
  CHECK(FindBodyRows(Bytes(5), twelve).linked.empty());
}

// Weapons in the costume's color: a costume's rows are copies of the body's
static void Weapons() {
  const Bytes body = Col(2);
  const auto at = [](uint32_t row, uint32_t c) { return kColHead + (row * 16 + c) * 4; };
  const auto info = [](const Bytes& opd) {
    BodyInfo b;
    CHECK(ReadBody(opd, &b));
    return b;
  };
  for (const uint32_t m : {1u, 2u}) {  // (the knuckles: one row a costume; the book: two)
    const Bytes opd = Opd(uint8_t(m - 1));
    Bytes col = Col(2);
    for (uint32_t k = 0; k < 4096; ++k) col[kColHead + k * 4 + 1] ^= 0x1F;
    CHECK(!FollowsCostume(info(opd), col, body));
    for (uint32_t c = 1; c < 8; ++c)
      for (uint32_t p = 0; p < m; ++p) std::memcpy(&col[at(c * m + p, 0)], &body[at(c, 0)], 64);
    CHECK(FollowsCostume(info(opd), col, body));
    Bytes two = col;
    for (uint32_t c : {3u, 9u}) two[at(4 * m, c)] ^= 0x10;
    CHECK(FollowsCostume(info(opd), two, body));
    two[at(4 * m, 12)] ^= 0x10;
    CHECK(!FollowsCostume(info(opd), two, body));

    // costume 0's own row isn't the body's: only what the player changed takes a new color
    for (const uint8_t base : {uint8_t(0), uint8_t(6)}) {
      Row mine;
      CHECK(ReadRow(body, base, &mine));
      mine[4] = {uint8_t(255 - mine[4].r), 0, 255}, mine[15] = {uint8_t(255 - mine[15].r), 9, 80};
      Files f;
      CHECK(MakeWeapon(opd, col, body, U(), base, FromRow(mine), &f));
      Bytes want = col;
      for (uint32_t p = 0; p < m; ++p) {
        Row r, was;
        CHECK(ReadRow(f.col, base * m + p, &r) && ReadRow(col, base * m + p, &was));
        for (size_t c = 1; c < 16; ++c) {
          const Rgb& to = c == 4 || c == 15 ? mine[c] : was[c];
          CHECK(std::abs(r[c].r - to.r) <= 5 && std::abs(r[c].g - to.g) <= 5 && std::abs(r[c].b - to.b) <= 5);
        }
        for (uint32_t c : {4u, 15u}) std::memcpy(&want[at(base * m + p, c)], &f.col[at(base * m + p, c)], 3);
      }
      CHECK(want == f.col);  // nothing else, transparency too
      Files g, h;
      Bytes other = body;
      other[at(200, 3)] ^= 1;
      CHECK(Make(opd, col, U(), base, FromRow(mine), &g) && g.opd_name != f.opd_name);
      CHECK(MakeWeapon(opd, col, other, U(), base, FromRow(mine), &h) && h.opd_name != f.opd_name);
      CHECK(info(f.opd).col == f.col_name);
      CHECK(!MakeWeapon(opd, body, col, U(), 8, FromRow(mine), &h));
    }
  }
  // costumes that are all alike, more rows than the file has, another size
  Bytes same = body;
  for (uint32_t r = 1; r < 8; ++r) std::memcpy(&same[at(r, 0)], &same[at(0, 0)], 64);
  CHECK(!FollowsCostume(info(Opd(0)), same, same) && FollowsCostume(info(Opd(0)), body, body));
  CHECK(!FollowsCostume(info(Opd(32)), body, body) && !FollowsCostume(info(Opd(0)), Bytes(9), body) && !FollowsCostume(info(Opd(0)), body, {}));

  // a player whose colors aren't here yet: a name per slot and base, the character's own colors in it
  Files a, b, c, p;
  CHECK(MakeLate(Opd(0), body, 1, 3, &a) && MakeLate(Opd(0), body, 2, 3, &b) && MakeLate(Opd(0), body, 1, 4, &c) &&
        MakePreview(Opd(0), body, 3, {}, &p));
  CHECK(a.col_name != b.col_name && a.col_name != c.col_name && a.col_name != p.col_name && a.col == p.col);
  CHECK(Texels(a.col) == PreviewTexels(info(Opd(0)), body, 3, {}));
}

static void Bad() {
  const Bytes opd = Opd(2), col = Col(2);
  Files f;
  BodyInfo b;
  const char* why = nullptr;
  for (size_t n = 0; n < opd.size(); ++n) CHECK(!ReadBody(Bytes(opd.begin(), opd.begin() + ptrdiff_t(n)), &b, &why) && why);
  CHECK(!Make(opd, Bytes(100), U(), 3, {{{uint8_t(0), uint8_t(1)}, {}}}, &f) && !Make(opd, col, U(), 8, {}, &f));
  Row r;
  CHECK(!ReadRow(Bytes(3), 0, &r) && !ReadRow(col, 256, &r) && Texels(Bytes(3)).empty());
  std::mt19937 rng(4);
  for (int i = 0; i < 100000; ++i) {
    Bytes x = opd;
    for (int k = 0; k < 3; ++k) x[rng() % x.size()] = uint8_t(rng());
    if (ReadBody(x, &b)) CHECK(b.col_at + b.col_room <= x.size());
  }
}

static Bytes Load(const char* p) {
  std::ifstream f(p, std::ios::binary);
  return Bytes(std::istreambuf_iterator<char>(f), {});
}
static bool Store_(const char* p, const Bytes& b) {
  std::ofstream f(p, std::ios::binary);
  return bool(f.write(reinterpret_cast<const char*>(b.data()), std::streamsize(b.size())));
}

int main(int argc, char** argv) {
  if (argc >= 4 && !std::strcmp(argv[1], "weapon")) {  // <body.col> {<weapon.opd> <its .col>}...: real files that follow the costume
    const Bytes body = Load(argv[2]);
    for (int i = 3; i + 1 < argc; i += 2) {
      BodyInfo b;
      const bool read = ReadBody(Load(argv[i]), &b);
      std::printf("%s %s\n", argv[i], !read ? "not read" : FollowsCostume(b, Load(argv[i + 1]), body) ? "follows" : "own colors");
    }
    return 0;
  }
  if (argc == 7) {
    Row row{};
    for (size_t i = 1; i < 16 && std::strlen(argv[4]) == 90; ++i) {
      const unsigned long v = std::strtoul(std::string(argv[4] + (i - 1) * 6, 6).c_str(), nullptr, 16);
      row[i] = {uint8_t(v >> 16), uint8_t(v >> 8), uint8_t(v)};
    }
    Files f;
    const char* why = "can't write";
    if (Make(Load(argv[1]), Load(argv[2]), U(), uint8_t(std::atoi(argv[3])), FromRow(row), &f, &why) && Store_(argv[5], f.opd) &&
        Store_(argv[6], f.col))
      return std::printf("%s\n", f.col_name.c_str()), 0;
    return std::printf("%s\n", why), 1;
  }
  Files_();
  BodyRows_();
  Weapons();
  Bad();
  std::printf(g_fail ? "test_palette_files: %d FAILED\n" : "test_palette_files: all ok\n", g_fail);
  return g_fail != 0;
}
