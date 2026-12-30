// openhod: stage layers drawn from their tiles (tilemap.h): the .tmap reader, the page composer against HoD Tools'
// compose_layer (tilemap_vectors.inc, hodlib/tilemap.py make_vectors), the page DDS and the ring maths. The copy-ports
// (stage_width, stage_height, layer_draw, stage_free and stage_start's pump call) are the generated bodies with one
// call added each, held to the codegen by gen_copyport.py check; with no .tmap each call returns at once.
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <set>
#include <string>
#include <vector>

#include "../tilemap.h"
#include "tilemap_vectors.inc"

namespace tmap = hod::tilemap;

static int g_fail = 0;
#define CHECK(c, what)                                   \
  do {                                                   \
    if (!(c)) {                                          \
      std::printf("FAIL %s (line %d)\n", what, __LINE__); \
      ++g_fail;                                          \
    }                                                    \
  } while (0)

static void Put32(std::vector<uint8_t>& v, uint32_t x) {
  for (int i = 0; i < 4; ++i) v.push_back(uint8_t(x >> (8 * i)));
}

// A w x h map whose tile k is filled with colour (k, 2k, 3k, 255); cells[i] = tile index + 1 or 0
static std::vector<uint8_t> MakeMap(uint32_t w, uint32_t h, uint32_t tiles, const std::vector<uint32_t>& cells) {
  std::vector<uint8_t> d = {'O', 'H', 'T', 'M'};
  Put32(d, 1), Put32(d, w), Put32(d, h), Put32(d, tiles), Put32(d, 0);
  for (uint32_t k = 0; k < tiles; ++k)
    for (uint32_t p = 0; p < 256; ++p) {
      d.push_back(uint8_t(k + 1)), d.push_back(uint8_t(2 * (k + 1))), d.push_back(uint8_t(p)), d.push_back(255);
    }
  for (uint32_t c : cells) Put32(d, c);
  return d;
}

int main() {
  // ---- the reader
  {
    tmap::Map m;
    std::string why;
    std::vector<uint32_t> cells(4 * 3, 1);
    cells[5] = 0;
    auto d = MakeMap(4, 3, 1, cells);
    CHECK(tmap::Parse(d.data(), d.size(), m, &why), "a good map reads");
    CHECK(m.w == 4 && m.h == 3 && m.WidthPx() == 64 && m.HeightPx() == 48 && m.PagesX() == 1, "its size");
    auto bad = d;
    bad[0] = 'X';
    CHECK(!tmap::Parse(bad.data(), bad.size(), m, &why) && m.w == 0, "no magic: refused, map empty");
    bad = d;
    bad[4] = 2;
    CHECK(!tmap::Parse(bad.data(), bad.size(), m, &why), "another version: refused");
    bad = d;
    bad.pop_back();
    CHECK(!tmap::Parse(bad.data(), bad.size(), m, &why), "short: refused");
    bad = d;
    bad[bad.size() - 4] = 2;  // (the last cell names tile 2 of 1)
    CHECK(!tmap::Parse(bad.data(), bad.size(), m, &why), "a cell past the tiles: refused");
    auto zero = MakeMap(0, 3, 0, {});
    CHECK(!tmap::Parse(zero.data(), zero.size(), m, &why), "a zero size: refused");
    auto big = MakeMap(tmap::kMaxCells + 1, 1, 0, std::vector<uint32_t>(tmap::kMaxCells + 1, 0));
    CHECK(!tmap::Parse(big.data(), big.size(), m, &why), "a side past the limit: refused");
  }
  // ---- pixels and pages: clamped at the edges, the gutter from the neighbours
  {
    tmap::Map m;
    std::string why;
    // 70 x 2 cells: cell x is tile (x % 2), row 1 empty
    std::vector<uint32_t> cells(70 * 2, 0);
    for (uint32_t x = 0; x < 70; ++x) cells[x] = 1 + (x % 2);
    auto d = MakeMap(70, 2, 2, cells);
    CHECK(tmap::Parse(d.data(), d.size(), m, &why), "a 70 x 2 map");
    CHECK(m.PagesX() == 2 && m.PagesY() == 1, "two pages wide");
    std::vector<uint8_t> page;
    tmap::ComposePage(m, {0, 1, 0}, page);
    CHECK(page.size() == size_t(tmap::kPageTex) * tmap::kPageTex * 4, "a page's size");
    // page 1's texel (8, 8) is level (1008, 0): cell 63 (tile 2), texel (0, 8) level (1000, 0): cell 62 (tile 1)
    uint8_t px[4];
    tmap::Pixel(m, 1008, 0, px);
    CHECK(std::memcmp(&page[(8 * tmap::kPageTex + 8) * 4], px, 4) == 0 && px[0] == 2, "own pixel");
    tmap::Pixel(m, 1000, 0, px);
    CHECK(std::memcmp(&page[(8 * tmap::kPageTex + 0) * 4], px, 4) == 0 && px[0] == 1, "gutter from the neighbour");
    // above the level (texel row 0 = level y -8) repeats row 0; past the right edge (level x 1120+) repeats x 1119
    CHECK(std::memcmp(&page[(0 * tmap::kPageTex + 8) * 4], &page[(8 * tmap::kPageTex + 8) * 4], 4) == 0, "top clamp");
    tmap::Pixel(m, 1119, 0, px);
    CHECK(std::memcmp(&page[(8 * tmap::kPageTex + 1000) * 4], px, 4) == 0, "right clamp");
    // row 1 is empty: transparent
    CHECK(page[(30 * tmap::kPageTex + 20) * 4 + 3] == 0, "an empty cell is see-through");
    const auto r = tmap::PageRect(m, {0, 1, 0});
    CHECK(r.x == 1008 && r.y == 0 && r.w == 112 && r.h == 32, "the last page is cut at the level's edge");
  }
  // ---- the vectors: byte for byte as compose_layer + dds.encode_argb (HoD Tools)
  {
    tmap::Map m;
    std::string why;
    CHECK(tmap::Parse(kVecTmap, sizeof kVecTmap, m, &why), "the vectors' map reads");
    CHECK(m.PagesX() == 2 && m.PagesY() == 2, "2 x 2 pages");
    for (uint32_t row = 0; row < 2; ++row)
      for (uint32_t col = 0; col < 2; ++col) {
        const auto dds = tmap::PageDds(m, {0, col, row});
        CHECK(dds.size() == tmap::kPageDdsBytes, "the page DDS's size");
        if (tmap::Fnv64(dds.data(), dds.size()) != kVecPages[row][col]) {
          std::printf("page %u,%u: %016llx, want %016llx\n", col, row,
                      (unsigned long long)tmap::Fnv64(dds.data(), dds.size()), kVecPages[row][col]);
          CHECK(false, "a page as HoD Tools composes it");
        }
      }
  }
  // ---- the coarser pages: each texel the mean of its level pixels, the colours weighted by alpha
  {
    tmap::Map m;
    std::string why;
    // 300 x 90 cells, some empty; a tile's halves differ in colour and alpha
    std::vector<uint32_t> cells(300 * 90);
    for (uint32_t i = 0; i < cells.size(); ++i) cells[i] = (i * 7 + i / 300) % 4;
    auto d = MakeMap(300, 90, 3, cells);
    for (size_t i = 24; i < 24 + 3 * size_t(tmap::kTileBytes); i += 4)
      if (((i - 24) / 4) % 16 >= 9) d[i] = uint8_t(255 - d[i]), d[i + 3] = uint8_t(i / 4 % 3 * 100);
    CHECK(tmap::Parse(d.data(), d.size(), m, &why), "a 300 x 90 map");
    CHECK(m.MaxLod() == 3 && m.PagesX(1) == 3 && m.PagesY(1) == 1 && m.PagesX(3) == 1, "its lods");
    std::vector<uint8_t> page;
    for (const tmap::PageKey k : {tmap::PageKey{1, 2, 0}, {2, 1, 0}, {3, 0, 0}, {4, 0, 0}, {6, 0, 0}}) {
      tmap::ComposePage(m, k, page);
      const int64_t n = int64_t(1) << k.lod, w = (m.WidthPx() + n - 1) / n, h = (m.HeightPx() + n - 1) / n;
      int bad = 0;
      for (int64_t ty = 0; ty < 1024; ty += 5)
        for (int64_t tx = 0; tx < 1024; tx += 3) {
          const int64_t x = std::clamp<int64_t>(int64_t(k.c) * 1008 - 8 + tx, 0, w - 1);
          const int64_t y = std::clamp<int64_t>(int64_t(k.r) * 1008 - 8 + ty, 0, h - 1);
          double sum[3] = {0, 0, 0}, a = 0, count = 0;
          for (int64_t j = y * n; j < std::min<int64_t>((y + 1) * n, m.HeightPx()); ++j)
            for (int64_t i = x * n; i < std::min<int64_t>((x + 1) * n, m.WidthPx()); ++i) {
              uint8_t px[4];
              tmap::Pixel(m, i, j, px);
              for (int c = 0; c < 3; ++c) sum[c] += double(px[c]) * px[3];
              a += px[3], ++count;
            }
          const uint8_t* got = &page[size_t(ty * 1024 + tx) * 4];
          // (past lod 4 the cells' means are averaged: a rounding each time)
          const double off = k.lod > 4 ? 1.6 : 0.51;
          bool ok = std::abs(got[3] - a / count) <= off;
          if (a / count >= 2)
            for (int c = 0; c < 3; ++c) ok = ok && std::abs(got[c] - sum[c] / a) <= off;
          bad += !ok;
        }
      if (bad) std::printf("lod %u: %d texels\n", k.lod, bad);
      CHECK(!bad, "a coarser page is the level scaled down");
    }
    const auto r = tmap::PageRect(m, {1, 2, 0});
    CHECK(r.x == 4032 && r.w == 768 && r.h == 1440, "a coarser page's area, cut at the level's edge");
  }
  // ---- the ring and the lod
  {
    tmap::Map m;
    m.w = 512, m.h = 256;  // 8192 x 4096 px: 9 x 5 pages
    m.cells.assign(size_t(512) * 256, 0);
    CHECK(m.PagesX() == 9 && m.PagesY() == 5, "9 x 5 pages");
    // the top-left corner, a 1280 x 720 view: x -252..1532 -> pages 0-1, y -252..972 -> page 0
    auto ring = tmap::Ring(m, 0, tmap::Rect{0, 0, 1280, 720}, 252, 16);
    CHECK(ring.size() == 2 && ring[0] == tmap::PageKey{}, "the corner's ring");
    // in the middle, at a page corner: x 3140..4924 -> pages 3-4, y 1404..2628 -> pages 1-2
    ring = tmap::Ring(m, 0, tmap::Rect{4032 - 640, 2016 - 360, 1280, 720}, 252, 16);
    std::set<tmap::PageKey> got(ring.begin(), ring.end());
    CHECK(ring.size() == 4 && got.count({0, 3, 1}) && got.count({0, 4, 2}) && !got.count({0, 2, 1}), "a page corner's ring");
    // the bottom-right edge: nothing past the last page
    ring = tmap::Ring(m, 0, tmap::Rect{8192 - 1280, 4096 - 720, 1280, 720}, 252, 16);
    bool inside = !ring.empty();
    for (auto& p : ring) inside = inside && p.c < 9 && p.r < 5;
    CHECK(inside && ring.size() == 6, "the far corner's ring");  // (x pages 6-8, y pages 3-4)
    // far outside: none
    CHECK(tmap::Ring(m, 0, tmap::Rect{20000, 20000, 1280, 720}, 252, 16).empty(), "outside the level: no pages");
    // the view's own pages come before the margin's, the centre first: a wide view loses none to the cap
    const tmap::Rect wide{900, 1100, 3840, 800};
    ring = tmap::Ring(m, 0, wide, 252, 10);
    CHECK((ring.size() == 10 && ring[0] == tmap::PageKey{0, 2, 1}), "capped, the centre first");
    for (size_t i = 0; i < ring.size(); ++i)
      CHECK(tmap::Touch(tmap::PageRect(m, ring[i]), wide) == (i < 5), "the view's pages, then the margin's");
    // the lod: the level's own pixels at a player's zoom (also 32:9), coarser as the view grows, wherever it stands
    CHECK(tmap::Lod(m, {0, 0, 1280, 720}, 16) == 0 && tmap::Lod(m, {0, 0, 3840, 1080}, 16) == 0, "a player's view: lod 0");
    CHECK(tmap::Lod(m, {0, 0, 8192, 4608}, 16) == 1 && tmap::Lod(m, {0, 0, 8192, 4608}, 14) == 2, "the whole level");
    CHECK(tmap::Lod(m, {0, 0, 8192, 4608}, 0) == m.MaxLod() && m.MaxLod() == 4, "the last lod: one page");
    for (double zoom = 1; zoom > 0.1; zoom *= 0.93)
      for (double x = 0; x < 8192; x += 331) {
        const tmap::Rect at{x, x / 2, 1920 / zoom, 1080 / zoom};
        const auto pages = tmap::Ring(m, tmap::Lod(m, at, 16), at, 0, SIZE_MAX);
        CHECK(pages.size() <= 16, "a view's pages fit the budget");
      }
    // the camera: screen x = x * zoom - sx, screen y = y * zoom + sy (hodsense.py's selftest camera)
    const auto v = tmap::View(1.0, 0.0, -416.0, 1280, 720);
    CHECK(v.x == 0 && v.y == 416 && v.w == 1280 && v.h == 720, "the view from the camera");
    const auto z = tmap::View(0.5, 100, -200, 1280, 720);
    CHECK(z.x == 200 && z.y == 400 && z.w == 2560 && z.h == 1440, "zoomed out");
    CHECK(tmap::View(0.0, 0, 0, 1280, 720).w == 1280, "a zoom of 0 reads as 1");
  }
  if (g_fail) {
    std::printf("tilemap: %d failed\n", g_fail);
    return 1;
  }
  // ---- a script's changed blocks: each page is the page of a map made that way, and PagesOf names every page that differs
  {
    const uint32_t w = 140, h = 80, tiles = 9;
    std::vector<uint32_t> cells(w * h);
    for (uint32_t i = 0; i < w * h; ++i) cells[i] = (i * 7 + i / w) % (tiles + 1);
    tmap::Map m, want;
    const auto d = MakeMap(w, h, tiles, cells);
    CHECK(tmap::Parse(d.data(), d.size(), m, nullptr), "the map reads");
    const tmap::Map before = m;
    auto after = cells;
    struct {
      uint32_t x0, x1, y;
    } const runs[] = {{0, 1, 0}, {62, 64, 62}, {60, 61, 63}, {125, 127, 10}, {139, 140, 79}, {63, 126, 40}};
    for (const auto& r : runs)
      for (uint32_t x = r.x0; x < r.x1; ++x) {
        const uint32_t from = (r.y * w + x) * 5 % (w * h);
        const bool air = x % 3 == 0;
        m.Show(r.y * w + x, air ? tmap::kNoCell : from);
        after[r.y * w + x] = air ? 0 : cells[from];   // (from the level as made, also where that cell has changed)
      }
    const auto d2 = MakeMap(w, h, tiles, after);
    CHECK(tmap::Parse(d2.data(), d2.size(), want, nullptr) && m.cells == want.cells && m.made == cells, "the cells, and the level as made kept");
    std::vector<uint8_t> a, b, c;
    for (tmap::PageKey k; k.lod <= m.MaxLod(); ++k.lod)
      for (k.r = 0; k.r < m.PagesY(k.lod); ++k.r)
        for (k.c = 0; k.c < m.PagesX(k.lod); ++k.c) {
          tmap::ComposePage(m, k, a), tmap::ComposePage(want, k, b), tmap::ComposePage(before, k, c);
          CHECK(a == b, "a changed page is the page of a map made so");
          bool named = false;
          for (const auto& r : runs) {
            const auto p = tmap::PagesOf(m, k.lod, r.x0, r.x1, r.y);
            CHECK(p.c0 <= p.c1 && p.r0 <= p.r1 && p.c1 < m.PagesX(k.lod) && p.r1 < m.PagesY(k.lod), "pages of the level");
            named |= k.c >= p.c0 && k.c <= p.c1 && k.r >= p.r0 && k.r <= p.r1;
          }
          CHECK(a == c || named, "every page that looks different is named");
        }
    const auto p = tmap::PagesOf(m, 0, 10, 20, 10);
    CHECK(p.c0 == 0 && p.c1 == 0 && p.r0 == 0 && p.r1 == 0, "and none that can't");
  }
  std::printf("tilemap: all passed\n");
  return 0;
}
