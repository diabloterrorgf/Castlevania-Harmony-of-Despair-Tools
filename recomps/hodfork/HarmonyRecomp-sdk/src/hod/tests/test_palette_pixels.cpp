// openhod: which color each pixel of a body's frame shows (src/hod/chars/palette_pixels.h). With a folder of real bodies as
// the argument (one .opd per line on stdin: path, frame), prints each frame for the comparison with the tools' own reader.
#include <cstdio>
#include <cstring>
#include <fstream>
#include <iostream>
#include <iterator>
#include <random>
#include <sstream>

#include "../chars/palette_pixels.h"

using namespace hod::chars::palette;

static int g_fail = 0;
#define CHECK(c) \
  do { if (!(c)) { std::printf("FAIL line %d: %s\n", __LINE__, #c); ++g_fail; } } while (0)

static void W16(Bytes& b, size_t at, uint32_t v) { b[at] = uint8_t(v >> 8), b[at + 1] = uint8_t(v); }
static void W32(Bytes& b, size_t at, uint32_t v) { W16(b, at, v >> 16), W16(b, at + 2, v & 0xFFFF); }

struct P {
  int x, y, page, u, v, w, h, pal, flip;
};
// Frame 0 has no part, frame 1 one box and `parts`; pivot (10, 20); one page "f_a.csr".
static Bytes Opd(const std::vector<P>& parts) {
  Bytes b(0x50, 0);
  const size_t sizes[5] = {16, 232, 16 + 38, 16 + 45 + 45 + 8 + 22 * parts.size(), 16};
  size_t at = b.size();
  b[8] = 0x0F;
  W16(b, 0x18, 5);
  for (size_t i = 0; i < 5; ++i) W32(b, 0x24 + 8 * i, uint32_t(at)), W32(b, 0x28 + 8 * i, uint32_t(sizes[i])), at += sizes[i];
  b.resize(at, 0);
  const size_t s1 = 0x50 + 16, s2 = s1 + 232, s3 = s2 + 54;
  std::memcpy(&b[s1 + 5], "\x05" "a.col", 6);
  W16(b, s2, 1);
  std::memcpy(&b[s2 + 16], "\x07" "f_a.csr", 8);
  W16(b, s3, 2);
  const size_t f = s3 + 16 + 45;
  W16(b, f + 33, 10), W16(b, f + 35, 20), W16(b, f + 39, 1), W16(b, f + 41, uint32_t(parts.size()));
  for (size_t i = 0; i < parts.size(); ++i) {
    const size_t p = f + 45 + 8 + 22 * i;
    const P& q = parts[i];
    W16(b, p, uint32_t(q.x) & 0xFFFF), W16(b, p + 2, uint32_t(q.y) & 0xFFFF), W16(b, p + 4, uint32_t(q.page));
    W16(b, p + 6, uint32_t(q.u)), W16(b, p + 8, uint32_t(q.v)), W16(b, p + 10, uint32_t(q.w)), W16(b, p + 12, uint32_t(q.h));
    b[p + 14] = uint8_t(q.pal), b[p + 15] = uint8_t(q.flip);
  }
  return b;
}
// 128x128: pixel (x, y) = (x + 2 y) & 15.
static Bytes Csr() {
  Bytes b(0x230 + 128 * 64, 0);
  for (int y = 0; y < 128; ++y)
    for (int x = 0; x < 128; ++x) b[size_t(0x230 + (y * 128 + x) / 2)] |= uint8_t(((x + 2 * y) & 15) << (x & 1 ? 0 : 4));
  return b;
}
static Bytes Page(const std::string& name) { return name == "f_a.csr" ? Csr() : Bytes{}; }

static void Frames() {
  FramePixels f;
  CHECK(!Compose(Opd({}), 0, Page, &f) && !Compose(Opd({}), 1, Page, &f) && !Compose(Opd({}), 2, Page, &f) && f.Empty());
  CHECK(Compose(Opd({{8, 18, 0, 1, 0, 3, 2, 0, 0}}), 1, Page, &f));
  CHECK(f.x == -2 && f.y == -2 && f.w == 3 && f.h == 2);
  CHECK((f.colors == std::vector<uint8_t>{1, 2, 3, 3, 4, 5}));
  CHECK(f.At(-2, -2) == 1 && f.At(0, -1) == 5 && f.At(1, -1) == 0 && f.At(-3, -2) == 0 && f.At(0, 0) == 0);
  int x = 0, y = 0;
  CHECK(f.Nearest(4, &x, &y) && x == -1 && y == -1 && !f.Nearest(9, &x, &y));
  // mirrored, upside down, both
  CHECK(Compose(Opd({{0, 0, 0, 1, 0, 3, 2, 0, 2}}), 1, Page, &f) && (f.colors == std::vector<uint8_t>{3, 2, 1, 5, 4, 3}));
  CHECK(Compose(Opd({{0, 0, 0, 1, 0, 3, 2, 0, 1}}), 1, Page, &f) && (f.colors == std::vector<uint8_t>{3, 4, 5, 1, 2, 3}));
  CHECK(Compose(Opd({{0, 0, 0, 1, 0, 3, 2, 0, 3}}), 1, Page, &f) && (f.colors == std::vector<uint8_t>{5, 4, 3, 3, 2, 1}));
  // a later part covers, its color 0 doesn't; another palette's pixels are no color
  CHECK(Compose(Opd({{0, 0, 0, 1, 0, 2, 1, 0, 0}, {0, 0, 0, 0, 0, 2, 1, 0, 0}}), 1, Page, &f) && (f.colors == std::vector<uint8_t>{1, 1}));
  CHECK(Compose(Opd({{0, 0, 0, 1, 0, 2, 1, 7, 0}}), 1, Page, &f) && f.colors[0] == FramePixels::kOther);
  // a page that isn't there, a part past its page
  CHECK(!Compose(Opd({{0, 0, 3, 1, 0, 2, 1, 0, 0}}), 1, Page, &f));
  CHECK(Compose(Opd({{0, 0, 0, 127, 0, 2, 1, 0, 0}}), 1, Page, &f) && (f.colors == std::vector<uint8_t>{15, 0}));
  CHECK(!Compose(Opd({{0, 0, 0, 1, 0, 60000, 60000, 0, 0}}), 1, Page, &f));  // (far too big)
  CHECK(!Compose(Opd({{0, 0, 0, 1, 0, 2, 1, 0, 0}}), 1, [](const std::string&) { return Bytes(100); }, &f));
}

static void Broken() {
  std::mt19937 rng(7);
  const Bytes good = Opd({{8, 18, 0, 1, 0, 3, 2, 0, 0}, {-5, 3, 0, 1, 0, 9, 9, 1, 2}});
  const Bytes page = Csr();
  for (int i = 0; i < 20000; ++i) {
    Bytes b = good;
    for (int k = 0; k < 3; ++k) b[rng() % b.size()] = uint8_t(rng());
    if (rng() % 4 == 0) b.resize(rng() % b.size());
    FramePixels f;
    if (Compose(b, rng() % 3, [&](const std::string&) {
          Bytes p = page;
          p[0x20 + rng() % 4] = uint8_t(rng());
          return p;
        }, &f))
      CHECK(f.colors.size() == size_t(f.w) * size_t(f.h));
  }
}

static Bytes ReadFile(const std::string& path) {
  std::ifstream i(path, std::ios::binary);
  return Bytes(std::istreambuf_iterator<char>(i), {});
}

int main(int argc, char**) {
  if (argc > 1) {
    std::string line;
    while (std::getline(std::cin, line)) {
      const size_t tab = line.find('\t'), slash = line.find_last_of('/');
      const std::string path = line.substr(0, tab), folder = path.substr(0, slash + 1);
      FramePixels f;
      Compose(ReadFile(path), uint32_t(std::stoul(line.substr(tab + 1))), [&](const std::string& n) { return ReadFile(folder + n); }, &f);
      std::printf("%d %d %d %d ", f.x, f.y, f.w, f.h);
      for (uint8_t c : f.colors) std::printf("%c", c == FramePixels::kOther ? 'x' : "0123456789abcdef"[c]);
      std::printf("\n");
    }
    return 0;
  }
  Frames();
  Broken();
  if (g_fail) {
    std::printf("test_palette_pixels: %d FAILED\n", g_fail);
    return 1;
  }
  std::printf("test_palette_pixels: all passed\n");
  return 0;
}
