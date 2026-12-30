// OpenHoD: a frame's pixels by color (palette_pixels.h).
#include "palette_pixels.h"

#include <algorithm>
#include <cstdlib>

namespace hod::chars::palette {
namespace {

constexpr int kMaxSide = 2048;                    // a bigger frame is no body
constexpr size_t kPixels = 0x230;                 // a page's pixels: after its head and an unused block
constexpr uint8_t kUpsideDown = 1, kMirrored = 2;  // a part's flip

uint32_t U16(const Bytes& d, size_t at) { return uint32_t(d[at]) << 8 | d[at + 1]; }
uint32_t U32(const Bytes& d, size_t at) { return U16(d, at) << 16 | U16(d, at + 2); }
int S16(const Bytes& d, size_t at) { return int16_t(U16(d, at)); }

struct Page {
  Bytes d;
  uint32_t w = 0, h = 0;
  uint8_t At(uint32_t x, uint32_t y) const {  // 0 outside
    if (x >= w || y >= h) return 0;
    const uint8_t b = d[kPixels + (size_t(y) * w + x) / 2];
    return x & 1 ? b & 15 : b >> 4;
  }
};

Page Load(Bytes d) {
  Page p;
  if (d.size() < kPixels) return p;
  uint32_t w = U16(d, 0x20), h = U16(d, 0x22);
  if (!w || !h) w = h = 128;
  if ((w & 1) || (d.size() - kPixels) * 2 < size_t(w) * h) return p;
  p.w = w, p.h = h, p.d = std::move(d);
  return p;
}

}  // namespace

uint8_t FramePixels::At(int px, int py) const {
  if (px < x || py < y || px >= x + w || py >= y + h) return 0;
  return colors[size_t(py - y) * size_t(w) + size_t(px - x)];
}

bool FramePixels::Nearest(uint8_t color, int* px, int* py) const {
  long best = -1;
  for (int j = 0; j < h; ++j)
    for (int i = 0; i < w; ++i) {
      if (colors[size_t(j) * size_t(w) + size_t(i)] != color) continue;
      const long dx = i - w / 2, dy = j - h / 2, d = dx * dx + dy * dy;
      if (best >= 0 && d >= best) continue;
      best = d, *px = x + i, *py = y + j;
    }
  return best >= 0;
}

bool Compose(const Bytes& opd, uint32_t frame, const std::function<Bytes(const std::string&)>& page, FramePixels* out) {
  BodyInfo info;
  if (!ReadBody(opd, &info)) return false;  // (every section, frame and part lies inside the file from here on)
  const size_t pages_at = U32(opd, 0x24 + 8 * 2), pages_size = U32(opd, 0x28 + 8 * 2);
  const size_t frames_at = U32(opd, 0x24 + 8 * 3);
  if (frame >= U16(opd, frames_at)) return false;
  size_t f = frames_at + 16;
  for (uint32_t i = 0; i < frame; ++i) f += 45 + U16(opd, f + 39) * size_t(8) + U16(opd, f + 41) * size_t(22);
  const uint32_t count = U16(opd, f + 41);
  const size_t parts = f + 45 + U16(opd, f + 39) * size_t(8);
  const int ox = S16(opd, f + 33), oy = S16(opd, f + 35);

  int x0 = INT32_MAX, y0 = INT32_MAX, x1 = INT32_MIN, y1 = INT32_MIN;
  for (uint32_t i = 0; i < count; ++i) {
    const size_t p = parts + 22 * size_t(i);
    const int x = S16(opd, p), y = S16(opd, p + 2), w = int(U16(opd, p + 10)), h = int(U16(opd, p + 12));
    if (!w || !h) continue;
    x0 = std::min(x0, x), y0 = std::min(y0, y), x1 = std::max(x1, x + w), y1 = std::max(y1, y + h);
  }
  if (x0 >= x1 || y0 >= y1 || x1 - x0 > kMaxSide || y1 - y0 > kMaxSide) return false;
  FramePixels o;
  o.x = x0 - ox, o.y = y0 - oy, o.w = x1 - x0, o.h = y1 - y0;
  o.colors.assign(size_t(o.w) * size_t(o.h), 0);

  std::vector<std::pair<uint32_t, Page>> loaded;
  const auto get = [&](uint32_t n) -> const Page& {
    for (const auto& l : loaded)
      if (l.first == n) return l.second;
    Page got;
    const size_t at = pages_at + 16 + 38 * size_t(n);
    if (pages_size >= 16 && n < U16(opd, pages_at) && 38 * (size_t(n) + 1) <= pages_size - 16) {
      const size_t len = opd[at];
      if (len && len < 38) got = Load(page(std::string(reinterpret_cast<const char*>(&opd[at + 1]), len)));
    }
    return loaded.emplace_back(n, std::move(got)).second;
  };
  for (uint32_t i = 0; i < count; ++i) {
    const size_t p = parts + 22 * size_t(i);
    const int x = S16(opd, p) - x0, y = S16(opd, p + 2) - y0;
    const uint32_t u = U16(opd, p + 6), v = U16(opd, p + 8), w = U16(opd, p + 10), h = U16(opd, p + 12);
    if (!w || !h) continue;
    const uint8_t pal = opd[p + 14], flip = opd[p + 15];
    const Page& from = get(U16(opd, p + 4));
    for (uint32_t j = 0; j < h; ++j)
      for (uint32_t k = 0; k < w; ++k) {
        const uint8_t c = from.At(u + (flip & kMirrored ? w - 1 - k : k), v + (flip & kUpsideDown ? h - 1 - j : j));
        if (c) o.colors[size_t(y + int(j)) * size_t(o.w) + size_t(x + int(k))] = pal ? FramePixels::kOther : c;
      }
  }
  if (std::all_of(o.colors.begin(), o.colors.end(), [](uint8_t c) { return c == 0; })) return false;
  *out = std::move(o);
  return true;
}

}  // namespace hod::chars::palette
