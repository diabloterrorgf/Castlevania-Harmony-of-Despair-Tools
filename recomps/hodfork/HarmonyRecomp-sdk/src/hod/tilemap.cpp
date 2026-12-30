// openhod: the tile map's host part (tilemap.h).
#include "tilemap.h"

#include <algorithm>
#include <cmath>
#include <cstring>

namespace hod::tilemap {

namespace {

uint32_t Le32(const uint8_t* p) {
  return uint32_t(p[0]) | (uint32_t(p[1]) << 8) | (uint32_t(p[2]) << 16) | (uint32_t(p[3]) << 24);
}
void PutLe32(uint8_t* p, uint32_t v) {
  p[0] = uint8_t(v);
  p[1] = uint8_t(v >> 8);
  p[2] = uint8_t(v >> 16);
  p[3] = uint8_t(v >> 24);
}

// The mean of some pixels, the colours weighted by alpha
struct Mean {
  uint32_t rgb[3] = {0, 0, 0}, a = 0, n = 0;  // (a few hundred pixels at most: fits)
  void Add(const uint8_t* p) {
    for (int k = 0; k < 3; ++k) rgb[k] += uint32_t(p[k]) * p[3];
    a += p[3];
    ++n;
  }
  void Out(uint8_t* p) const {
    if (!a) {
      std::memset(p, 0, 4);
      return;
    }
    for (int k = 0; k < 3; ++k) p[k] = uint8_t((rgb[k] + a / 2) / a);
    p[3] = uint8_t((a + n / 2) / n);
  }
};

constexpr uint8_t kClear[4] = {0, 0, 0, 0};

}  // namespace

bool Parse(const uint8_t* data, size_t n, Map& out, std::string* why) {
  out = Map{};
  auto fail = [&](const char* r) {
    if (why) *why = r;
    out = Map{};
    return false;
  };
  if (!data || n < 24 || std::memcmp(data, "OHTM", 4) != 0) return fail("not a tile map (no OHTM)");
  if (Le32(data + 4) != kVersion) return fail("a tile map version this build doesn't read");
  const uint32_t w = Le32(data + 8), h = Le32(data + 12), t = Le32(data + 16);
  if (w == 0 || h == 0 || w > kMaxCells || h > kMaxCells) return fail("a size out of range");
  if (t > kMaxTiles) return fail("too many tiles");
  const uint64_t need = 24 + uint64_t(t) * kTileBytes + uint64_t(w) * h * 4;
  if (n != need) return fail("the file's length doesn't match its size and tile count");
  out.w = w;
  out.h = h;
  out.tiles.assign(data + 24, data + 24 + size_t(t) * kTileBytes);
  out.cells.resize(size_t(w) * h);
  const uint8_t* c = data + 24 + size_t(t) * kTileBytes;
  for (size_t i = 0; i < out.cells.size(); ++i) {
    const uint32_t v = Le32(c + i * 4);
    if (v > t) return fail("a cell names a tile the file doesn't have");
    out.cells[i] = v;
  }
  for (uint32_t k = 1; k <= 4; ++k) {
    const uint32_t side = kCell >> k, step = 1u << k;
    out.small[k - 1].resize(size_t(t) * side * side * 4);
    uint8_t* o = out.small[k - 1].data();
    for (uint32_t i = 0; i < t; ++i) {
      const uint8_t* tile = &out.tiles[size_t(i) * kTileBytes];
      for (uint32_t y = 0; y < side; ++y)
        for (uint32_t x = 0; x < side; ++x, o += 4) {
          Mean mean;
          for (uint32_t j = 0; j < step; ++j)
            for (uint32_t l = 0; l < step; ++l) mean.Add(tile + ((y * step + j) * kCell + x * step + l) * 4);
          mean.Out(o);
        }
    }
  }
  return true;
}

void Map::Show(size_t i, uint32_t from) {
  if (i >= cells.size() || (from != kNoCell && from >= cells.size())) return;
  if (made.empty()) made = cells;
  std::atomic_ref<uint32_t>(cells[i]).store(from == kNoCell ? 0 : made[from], std::memory_order_relaxed);
}

PageSpan PagesOf(const Map& m, uint32_t lod, uint32_t x0, uint32_t x1, uint32_t y) {
  const int64_t side = int64_t(kPagePx) << lod, gutter = int64_t(kGutter) << lod;
  auto first = [&](int64_t px) { return uint32_t(std::max<int64_t>(px - gutter, 0) / side); };
  auto last = [&](int64_t px, uint32_t pages) { return uint32_t(std::min<int64_t>((px + gutter) / side, int64_t(pages) - 1)); };
  return {first(int64_t(x0) * kCell), first(int64_t(y) * kCell), last(int64_t(x1) * kCell - 1, m.PagesX(lod)),
          last(int64_t(y) * kCell + kCell - 1, m.PagesY(lod))};
}

void Pixel(const Map& m, int64_t x, int64_t y, uint8_t px[4]) {
  x = std::clamp<int64_t>(x, 0, int64_t(m.WidthPx()) - 1);
  y = std::clamp<int64_t>(y, 0, int64_t(m.HeightPx()) - 1);
  const uint32_t v = m.Cell(size_t(y / kCell) * m.w + size_t(x / kCell));
  if (!v) {
    std::memset(px, 0, 4);
    return;
  }
  std::memcpy(px, &m.tiles[size_t(v - 1) * kTileBytes + ((y % kCell) * kCell + (x % kCell)) * 4], 4);
}

namespace {

// The level's texel (x, y) at lod 1 and up, inside the level
void Texel(const Map& m, uint32_t lod, uint32_t x, uint32_t y, uint8_t px[4]) {
  if (lod <= 4) {  // (a cell is 16 >> lod texels)
    const uint32_t side = kCell >> lod;
    const uint32_t v = m.Cell(size_t(y / side) * m.w + x / side);
    std::memcpy(px, v ? &m.small[lod - 1][((size_t(v - 1) * side + y % side) * side + x % side) * 4] : kClear, 4);
    return;
  }
  const uint32_t n = 1u << (lod - 4);  // (a texel is n x n cells, each one pixel of small[3])
  Mean mean;
  for (uint32_t cy = y * n; cy < std::min(m.h, (y + 1) * n); ++cy)
    for (uint32_t cx = x * n; cx < std::min(m.w, (x + 1) * n); ++cx) {
      const uint32_t v = m.Cell(size_t(cy) * m.w + cx);
      mean.Add(v ? &m.small[3][size_t(v - 1) * 4] : kClear);
    }
  mean.Out(px);
}

}  // namespace

void ComposePage(const Map& m, const PageKey& page, std::vector<uint8_t>& out) {
  out.assign(size_t(kPageTex) * kPageTex * 4, 0);
  const int64_t x0 = int64_t(page.c) * kPagePx - kGutter, y0 = int64_t(page.r) * kPagePx - kGutter;
  if (page.lod) {
    const int64_t w = (int64_t(m.WidthPx()) + (1 << page.lod) - 1) >> page.lod;
    const int64_t h = (int64_t(m.HeightPx()) + (1 << page.lod) - 1) >> page.lod;
    // (past the level's edges the edge texel is repeated, as in a page of lod 0: copied from the texel or line before)
    for (uint32_t ty = 0; ty < kPageTex; ++ty) {
      uint8_t* line = &out[size_t(ty) * kPageTex * 4];
      if (ty && (y0 + ty <= 0 || y0 + ty >= h)) {
        std::memcpy(line, line - size_t(kPageTex) * 4, size_t(kPageTex) * 4);
        continue;
      }
      const uint32_t y = uint32_t(std::clamp<int64_t>(y0 + ty, 0, h - 1));
      for (uint32_t tx = 0; tx < kPageTex; ++tx) {
        if (tx && (x0 + tx <= 0 || x0 + tx >= w)) std::memcpy(line + tx * 4, line + (tx - 1) * 4, 4);
        else Texel(m, page.lod, uint32_t(std::clamp<int64_t>(x0 + tx, 0, w - 1)), y, line + tx * 4);
      }
    }
    return;
  }
  for (uint32_t ty = 0; ty < kPageTex; ++ty) {
    uint8_t* line = &out[size_t(ty) * kPageTex * 4];
    // (a cell's row of 16 px at a time where the page is inside the level; the edges pixel by pixel)
    const int64_t y = y0 + ty;
    for (uint32_t tx = 0; tx < kPageTex;) {
      const int64_t x = x0 + tx;
      if (y >= 0 && y < int64_t(m.HeightPx()) && x >= 0 && x % kCell == 0 && x + kCell <= int64_t(m.WidthPx()) &&
          tx + kCell <= kPageTex) {
        const uint32_t v = m.Cell(size_t(y / kCell) * m.w + size_t(x / kCell));
        if (v) std::memcpy(line + tx * 4, &m.tiles[size_t(v - 1) * kTileBytes + (y % kCell) * kCell * 4], kCell * 4);
        tx += kCell;
        continue;
      }
      Pixel(m, x, y, line + tx * 4);
      ++tx;
    }
  }
}

std::vector<uint8_t> PageDds(const Map& m, const PageKey& page) {
  std::vector<uint8_t> top;
  ComposePage(m, page, top);
  std::vector<uint8_t> dds(kPageDdsBytes, 0);
  uint8_t* h = dds.data();
  std::memcpy(h, "DDS ", 4);
  // (hodlib/dds.py encode_argb: size 124, flags CAPS|HEIGHT|WIDTH|PIXELFORMAT|MIPMAPCOUNT, height, width, pitch 0,
  // depth 0, mips; pixel format 32 bytes, RGB|ALPHAPIXELS, 32 bits, masks; caps TEXTURE|COMPLEX|MIPMAP)
  const uint32_t words[7] = {124, 0x1 | 0x2 | 0x4 | 0x1000 | 0x20000, kPageTex, kPageTex, 0, 0, kPageMips};
  for (int i = 0; i < 7; ++i) PutLe32(h + 4 + i * 4, words[i]);
  const uint32_t pf[8] = {32, 0x41, 0, 32, 0x00FF0000, 0x0000FF00, 0x000000FF, 0xFF000000};
  for (int i = 0; i < 8; ++i) PutLe32(h + 76 + i * 4, pf[i]);
  PutLe32(h + 108, 0x1000 | 0x400008);
  uint8_t* o = h + kDdsHeader;
  for (size_t i = 0; i < size_t(kPageTex) * kPageTex; ++i, o += 4) {
    const uint8_t* p = &top[i * 4];
    o[0] = p[3], o[1] = p[0], o[2] = p[1], o[3] = p[2];
  }
  const uint32_t half = kPageTex / 2;
  for (uint32_t y = 0; y < half; ++y) {
    for (uint32_t x = 0; x < half; ++x, o += 4) {
      const uint8_t* a = &top[(size_t(2 * y) * kPageTex + 2 * x) * 4];
      const uint8_t* b = a + 4;
      const uint8_t* c = a + size_t(kPageTex) * 4;
      const uint8_t* d = c + 4;
      uint8_t q[4];
      if (page.lod) {
        Mean mean;
        for (const uint8_t* p : {a, b, c, d}) mean.Add(p);
        mean.Out(q);
      } else {
        for (int k = 0; k < 4; ++k) q[k] = uint8_t((uint32_t(a[k]) + b[k] + c[k] + d[k]) / 4);
      }
      o[0] = q[3], o[1] = q[0], o[2] = q[1], o[3] = q[2];
    }
  }
  return dds;
}

Rect PageRect(const Map& m, const PageKey& page) {
  const double side = double(kPagePx << page.lod);
  Rect r;
  r.x = double(page.c) * side;
  r.y = double(page.r) * side;
  r.w = std::min<double>(side, double(m.WidthPx()) - r.x);
  r.h = std::min<double>(side, double(m.HeightPx()) - r.y);
  return r;
}

bool Touch(const Rect& a, const Rect& b) {
  return a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;
}

uint32_t Lod(const Map& m, const Rect& view, size_t cap) {
  const uint32_t most = m.MaxLod();
  for (uint32_t k = 0; k < most; ++k) {
    // (a length of up to n pages touches n + 1 of them where it stands across their edges)
    auto pages = [&](double size, uint32_t all) {
      return size_t(std::min(std::ceil(std::max(size, 0.0) / double(kPagePx << k)) + 1, double(all)));
    };
    if (pages(view.w, m.PagesX(k)) * pages(view.h, m.PagesY(k)) <= cap) return k;
  }
  return most;
}

std::vector<PageKey> Ring(const Map& m, uint32_t lod, const Rect& view, double margin, size_t cap) {
  std::vector<PageKey> out;
  if (!m.w || !m.h || !(view.w >= 0) || !(view.h >= 0) || !std::isfinite(view.x) || !std::isfinite(view.y)) return out;
  const double x0 = view.x - margin, y0 = view.y - margin, x1 = view.x + view.w + margin, y1 = view.y + view.h + margin;
  const double side = double(kPagePx << lod);
  auto first = [side](double a, uint32_t n) { return uint32_t(std::clamp(std::floor(a / side), 0.0, double(n))); };
  auto last = [side](double a, uint32_t n) {  // (exclusive: a page touches [a0, a1) when it starts before a1)
    return uint32_t(std::clamp(std::ceil(a / side), 0.0, double(n)));
  };
  const uint32_t c0 = first(x0, m.PagesX(lod)), c1 = last(x1, m.PagesX(lod));
  const uint32_t r0 = first(y0, m.PagesY(lod)), r1 = last(y1, m.PagesY(lod));
  for (uint32_t r = r0; r < r1; ++r)
    for (uint32_t c = c0; c < c1; ++c) out.push_back({lod, c, r});
  const double cx = view.x + view.w / 2, cy = view.y + view.h / 2;
  auto dist = [&](const PageKey& p) {
    const double px = (p.c + 0.5) * side - cx, py = (p.r + 0.5) * side - cy;
    return px * px + py * py;
  };
  std::stable_sort(out.begin(), out.end(), [&](const auto& a, const auto& b) {
    const bool av = Touch(PageRect(m, a), view), bv = Touch(PageRect(m, b), view);
    return av != bv ? av : dist(a) < dist(b);
  });
  if (out.size() > cap) out.resize(cap);
  return out;
}

Rect View(double zoom, double sx, double sy, double bw, double bh) {
  Rect r;
  if (!(zoom > 1e-4) || !std::isfinite(zoom)) zoom = 1.0;
  r.x = sx / zoom;
  r.y = -sy / zoom;
  r.w = bw / zoom;
  r.h = bh / zoom;
  return r;
}

uint64_t Fnv64(const uint8_t* p, size_t n) {
  uint64_t h = 1469598103934665603ull;
  for (size_t i = 0; i < n; ++i) {
    h ^= p[i];
    h *= 1099511628211ull;
  }
  return h;
}

}  // namespace hod::tilemap
