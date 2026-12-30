// openhod: stage layers drawn from their tiles (T-recomp-fork-layer-tilemap; HoD Tools LEVEL_EDITOR_FORK_SOURCE.md §2c).
//
// Stock, a stage's fg and bg are each one A8R8G8B8 texture the size of the whole level (<stage>_fg.arc / _bg.arc),
// and a big level runs the console's 512 MiB physical memory out while it loads. For a level over that budget the
// Level Editor (OpenHoD target only) writes each layer as a tile map instead, <stage>_bg.tmap / _fg.tmap beside tiny
// placeholder arcs, and OpenHoD draws the layer from 1024 x 1024 pages composed from the tiles on the host. Only the
// pages around the view are loaded (the ring), through the game's own loader (tilemap_game.cpp).
//
// This header is the host part, with no guest code: the .tmap reader, the page composer and the ring maths.
//
// .tmap (little-endian; HoD Tools hodlib/tilemap.py writes it):
//   +0  "OHTM"
//   +4  u32 version (1)
//   +8  u32 width in cells, +12 u32 height in cells
//   +16 u32 tile count T, +20 u32 0
//   +24 T tiles, each 16 x 16 RGBA (1024 bytes, rows top to bottom), the layer's own tiles (each one once)
//   then width * height u32 cells, rows top to bottom: 0 = empty, else 1 + the tile's index
// A page (col, row) holds the level's pixels [col * 1008 - 8, col * 1008 + 1016) x [row * 1008 - 8, ...): 1008 px of
// its own (63 cells) and an 8 px gutter of the neighbouring pixels on each side, so a filtered draw shows no seam.
// Outside the level the gutter repeats the level's edge pixel (as the stock texture's clamp would).
//
// Level of detail: page (col, row) of lod k is the same 1024 x 1024 picture of an area 2^k times as wide and high (k 0:
// the level's own pixels), up to MaxLod, where one page holds the whole level. A view is drawn at the finest lod whose
// pages for it fit the budget (Lod), so any zoom of any level size takes about the same memory.
#pragma once

#include <atomic>
#include <compare>
#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace hod::tilemap {

inline constexpr uint32_t kCell = 16;                 // px a cell
inline constexpr uint32_t kTileBytes = kCell * kCell * 4;
inline constexpr uint32_t kPageCells = 63;            // cells a page holds, each way
inline constexpr uint32_t kPagePx = kPageCells * kCell;  // 1008
inline constexpr uint32_t kGutter = 8;
inline constexpr uint32_t kPageTex = kPagePx + 2 * kGutter;  // 1024: the page texture's side
inline constexpr uint32_t kPageMips = 2;
inline constexpr uint32_t kVersion = 1;
inline constexpr uint32_t kMaxCells = 4095;           // a side in cells (65520 px: the size getters return a u16)
inline constexpr uint32_t kMaxTiles = 1u << 18;       // 256 MiB of tiles
inline constexpr size_t kDdsHeader = 128;
// The DDS a page is served as: header, 1024 x 1024 and 512 x 512 levels, A8R8G8B8 (bytes A, R, G, B).
inline constexpr size_t kPageDdsBytes = kDdsHeader + size_t(kPageTex) * kPageTex * 4 + size_t(kPageTex / 2) * (kPageTex / 2) * 4;

inline constexpr uint32_t kNoCell = 0xFFFFFFFFu;

struct Map {
  uint32_t w = 0, h = 0;          // cells
  std::vector<uint8_t> tiles;     // T * kTileBytes, RGBA
  std::vector<uint32_t> cells;    // w * h (a script may change them while pages are composed on another thread: Cell, Show)
  std::vector<uint32_t> made;     // ... as the level was made, from the first change on
  // The tiles scaled down for the pages of lod 1 to 4: small[k - 1] holds T tiles of (16 >> k) x (16 >> k) RGBA
  std::vector<uint8_t> small[4];
  uint32_t Cell(size_t i) const { return std::atomic_ref<uint32_t>(const_cast<uint32_t&>(cells[i])).load(std::memory_order_relaxed); }
  // The cell i shows the cell `from` of the level as made (kNoCell: nothing)
  void Show(size_t i, uint32_t from);
  uint32_t WidthPx() const { return w * kCell; }
  uint32_t HeightPx() const { return h * kCell; }
  uint32_t PagesX(uint32_t lod = 0) const { return (WidthPx() + (kPagePx << lod) - 1) / (kPagePx << lod); }
  uint32_t PagesY(uint32_t lod = 0) const { return (HeightPx() + (kPagePx << lod) - 1) / (kPagePx << lod); }
  // The first lod with one page for the whole level
  uint32_t MaxLod() const {
    uint32_t k = 0;
    while (PagesX(k) > 1 || PagesY(k) > 1) ++k;
    return k;
  }
};

// A page: its lod, column and row. Page (c, r) of lod k covers the pages (2c, 2r) to (2c + 1, 2r + 1) of lod k - 1.
struct PageKey {
  uint32_t lod = 0, c = 0, r = 0;
  auto operator<=>(const PageKey&) const = default;
};

// Reads a .tmap. False with the reason in why on anything malformed (out left empty).
bool Parse(const uint8_t* data, size_t n, Map& out, std::string* why);

// The level's pixel at (x, y) clamped into the level, RGBA (transparent for an empty cell).
void Pixel(const Map& m, int64_t x, int64_t y, uint8_t out[4]);

// A page's top level, 1024 x 1024 RGBA, into out (resized). From lod 1 a texel is the mean of its level pixels, the
// colours weighted by their alpha (an empty cell darkens no edge).
void ComposePage(const Map& m, const PageKey& page, std::vector<uint8_t>& out);

// The page as the game loads it: a DDS with 2 levels (the second a 2 x 2 box filter), A8R8G8B8 as the stage arcs'
// layers (HoD Tools hodlib/dds.py encode_argb).
std::vector<uint8_t> PageDds(const Map& m, const PageKey& page);

// The pages of a lod that show a cell of the row y from x0 to x1 (exclusive), their gutters too: columns c0 .. c1, rows r0 .. r1 (both
// inclusive)
struct PageSpan {
  uint32_t c0, r0, c1, r1;
};
PageSpan PagesOf(const Map& m, uint32_t lod, uint32_t x0, uint32_t x1, uint32_t y);

// The part of the level a page draws, in level px: x, y, width, height (the last column and row are cut at
// the level's edge).
struct Rect {
  double x = 0, y = 0, w = 0, h = 0;
};
Rect PageRect(const Map& m, const PageKey& page);

// Whether two areas share more than an edge
bool Touch(const Rect& a, const Rect& b);

// The finest lod at which a view of this size touches at most cap pages wherever it stands in the level (so the lod
// changes with the zoom, never with a step of the camera). MaxLod always does.
uint32_t Lod(const Map& m, const Rect& view, size_t cap);

// The ring: the pages of a lod that touch view (level px) widened by margin on each side. Those in the view itself come
// first, then the margin's, each nearest the view's centre first; at most cap of them (at Lod's lod and cap: never one
// of the view's own left out).
std::vector<PageKey> Ring(const Map& m, uint32_t lod, const Rect& view, double margin, size_t cap);

// The view in level px from the camera (HoD Tools hodsense.py Camera: screen x = x * zoom - sx, screen y = y * zoom +
// sy, on a back buffer bw x bh).
Rect View(double zoom, double sx, double sy, double bw, double bh);

// FNV-1a 64 of bytes (the tests' page vectors).
uint64_t Fnv64(const uint8_t* p, size_t n);

}  // namespace hod::tilemap
