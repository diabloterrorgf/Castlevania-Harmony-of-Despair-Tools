// openhod: the pure math of other picture shapes (widescreen.h): the back buffer size a Picture shape gives, and the
// HUD frame of a picture that is not 16:9. No settings, no game: the unit tests (src/tests/test_widescreen.cpp) run it.
#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <initializer_list>
#include <numeric>
#include <string>

namespace harmony::widescreen::math {

struct Size {
  uint32_t width = 0;
  uint32_t height = 0;
};

// "21:9" -> 21, 9 (also "2400x1080"); false for anything else.
inline bool ParseRatio(const std::string& text, int* num, int* den) {
  const size_t sep = text.find_first_of(":x");
  if (sep == std::string::npos || sep == 0 || sep + 1 >= text.size()) return false;
  auto number = [&](size_t from, size_t to, int* out) {
    long v = 0;
    for (size_t i = from; i < to; ++i) {
      if (text[i] < '0' || text[i] > '9' || v > 100000) return false;
      v = v * 10 + (text[i] - '0');
    }
    *out = static_cast<int>(v);
    return v > 0;
  };
  int a = 0, b = 0;
  if (!number(0, sep, &a) || !number(sep + 1, text.size(), &b)) return false;
  *num = a;
  *den = b;
  return true;
}

inline bool Is16x9(uint64_t width, uint64_t height) { return width * 9 == height * 16; }

inline uint32_t RoundTo(double value, uint32_t step) {
  return static_cast<uint32_t>((value + step / 2.0) / step) * step;
}

// The Xbox 360 renders into 10 MB of EDRAM. The game always splits the screen into two horizontal strips (predicated
// tiling), each of which must fit with 8 bytes per pixel (colour + depth): at 2560 wide only 512 of 540 rows fit, and
// the missing bottom rows showed a copy of the top. 2400x1080 fits. A row takes whole 80-pixel tiles (82627938); a
// strip is counted in 32 rows, the step Direct3D puts such strips at.
inline constexpr uint64_t kEdramBytes = 10ull * 1024 * 1024;
inline bool FitsEdram(uint32_t width, uint32_t height) {
  const uint64_t rows = (height / 2 + 31) / 32 * 32, pitch = (uint64_t(width) + 79) / 80 * 80;
  return pitch * rows * 8 <= kEdramBytes;
}

// The black pixels the presenter (Scaling: Fit) leaves beside a picture in this window: it keeps the picture's shape,
// rounded to the nearest pixel (the SDK's present_policy.h ComputePresentRect; none when the picture at the window's
// full width comes out at the window's height).
inline uint32_t BarPixels(Size picture, Size window) {
  const uint64_t w = picture.width, h = picture.height;
  const uint32_t rows = uint32_t((window.width * h + w / 2) / w), columns = uint32_t((window.height * w + h / 2) / h);
  if (window.width * h > window.height * w) return rows <= window.height ? 0 : window.width - columns;
  return columns <= window.width ? 0 : window.height - rows;
}

// The biggest picture of the window's shape that fits, starting at the game's own size: width and height in steps of 8
// (the smallest the Xbox copies out of its EDRAM; the game's own 1080 rows are such a height too). Of the heights that
// fit (up to 64 rows below the first), the ones that leave the fewest black pixels in the window win, of those the
// biggest. (Until 2026-12-25 steps of 160 and 16: a few black pixels stayed at two edges.)
inline Size FitRatio(Size window, uint32_t width, uint32_t height) {
  constexpr uint32_t kStep = 8;
  const double num = window.width, den = window.height;
  const uint32_t start = num * 9 > den * 16 ? height : RoundTo(double(width) * den / num, 16);
  Size out{width, height};
  uint32_t first = 0, best = UINT32_MAX;
  for (uint32_t h = start; h >= height / 2 && h >= kStep; h -= kStep) {
    const uint32_t below = uint32_t(h * num / den) / kStep * kStep;
    for (const uint32_t w : {below + kStep, below}) {  // (the bigger first)
      if (!w || !FitsEdram(w, h)) continue;
      if (!first) first = h;
      const uint32_t bars = BarPixels({w, h}, window);
      if (h + 64 >= first && bars < best) {
        best = bars;
        out = {w, h};
      }
    }
    if (first && h + 64 < first) break;
  }
  return out;
}

// A window shape this close to 16:9 (1366x768, 1600x900 with a rounding) counts as 16:9.
inline constexpr double kSameShape = 0.01;

// What the Picture shape setting asks for.
struct Choice {
  Size size;            // the back buffer the game renders (the game's own when !changed)
  bool changed = false;
  bool exact = false;   // an exact WxH from the settings file (used as it is, even past the EDRAM)
};

// The back buffer for `setting` (auto, 16:9, 16:10, 4:3, 21:9, 32:9 or an exact WxH), from the game's own size
// (width x height: 1280x720 or 1920x1080). `steam_deck`: auto renders the Deck's native 1280x800. `window`: the
// window's (or the display's) size at start for auto; {0, 0} when not known (auto is 16:9 then).
inline Choice Choose(const std::string& setting, bool steam_deck, Size window, uint32_t width, uint32_t height) {
  Choice c{{width, height}, false, false};
  if (setting == "auto") {
    if (steam_deck) return Choose("1280x800", false, {}, width, height);
    if (!window.width || !window.height) return c;
    const double shape = double(window.width) / window.height;
    if (std::abs(shape / (16.0 / 9.0) - 1.0) <= kSameShape) return c;
    c.size = FitRatio(window, width, height);
    c.changed = c.size.width != width || c.size.height != height;
    return c;
  }
  int num = 16, den = 9;
  if (!ParseRatio(setting, &num, &den) || Is16x9(num, den)) return c;
  if (num >= 320 && den >= 180) {
    c.size = {uint32_t(num), uint32_t(den)};
    c.exact = true;
  } else {
    // (a big window of exactly this shape: only an exact picture leaves nothing black in it)
    c.size = FitRatio({uint32_t(num) * 1200, uint32_t(den) * 1200}, width, height);
  }
  c.changed = c.size.width != width || c.size.height != height;
  return c;
}

// The HUD's visible area on the picture, in the game's 1920x1080 UI units. With the UI layers given the picture's
// shape (widescreen.h UiOrtho*), the UI keeps its 1080 rows on a wider picture (the span is 1080 x the picture's
// shape, centred on the 1920 columns) and its 1920 columns on a taller one. Not active (16:9, or no UI fix): the stock
// 0..1920 x 0..1080. One HUD unit is the same number of pixels on both axes (w / frame.w == h / frame.h).
struct Frame {
  bool active = false;
  double x0 = 0, y0 = 0;          // the top-left corner of the picture in UI units (negative off 16:9)
  double width = 1920, height = 1080;
};

inline Frame HudFrame(uint32_t width, uint32_t height, bool ui_fix) {
  Frame f;
  if (!ui_fix || !width || !height || Is16x9(width, height)) return f;
  const double aspect = double(width) / height;
  f.active = true;
  if (aspect * 9.0 > 16.0) {
    f.width = 1080.0 * aspect;
    f.x0 = 960.0 - f.width / 2;
  } else {
    f.height = 1920.0 / aspect;
    f.y0 = 540.0 - f.height / 2;
  }
  return f;
}

// The game's world-to-HUD converters compute stock = pixel * 1920 / w (x) and pixel * 1080 / h (y). On an active
// frame the same pixel is at frame.x0 + pixel * frame.width / w, which is x0 + stock * frame.width / 1920.
inline float HudFromStockX(const Frame& f, float stock) {
  return f.active ? float(f.x0 + double(stock) * f.width / 1920.0) : stock;
}
inline float HudFromStockY(const Frame& f, float stock) {
  return f.active ? float(f.y0 + double(stock) * f.height / 1080.0) : stock;
}
// The inverse (HUD to pixels): the HUD value the stock pixel = hud * w / 1920 needs to give the right pixel.
inline float StockFromHudX(const Frame& f, float hud) {
  return f.active ? float((double(hud) - f.x0) * 1920.0 / f.width) : hud;
}
inline float StockFromHudY(const Frame& f, float hud) {
  return f.active ? float((double(hud) - f.y0) * 1080.0 / f.height) : hud;
}
// A scale (zoom * 1920 / w, zoom * 1080 / h): HUD units per world pixel.
inline float HudScaleX(const Frame& f, float stock) {
  return f.active ? float(double(stock) * f.width / 1920.0) : stock;
}
inline float HudScaleY(const Frame& f, float stock) {
  return f.active ? float(double(stock) * f.height / 1080.0) : stock;
}

// The stage HUD's fixed positions (whole UI units, set by the HUD panel's and the member gauges' constructors) on the
// HUD position setting: with `edges` on an active frame, a piece placed from the 16:9 area's left edge keeps its
// distance from the picture's left edge (v + x0; x0 is negative on a wider picture), one from the right edge from the
// picture's right edge (v - x0), and likewise top (v + y0) and bottom (v - y0) on a taller picture. Middle, an
// inactive frame or a 16:9 picture: the stock value (the middle 16:9 area).
inline int32_t HudShift(double offset) { return static_cast<int32_t>(std::lround(offset)); }

// A phone's screen: the window the picture is fitted into, and how far in from its left and right (x) and its top and
// bottom (y) sides something may be covered, by the camera or the round corners. All in the window's pixels; 0x0: not
// told (every other system).
struct Screen {
  uint32_t width = 0, height = 0;
  uint32_t margin_x = 0, margin_y = 0;
};

// How much of the picture itself is covered from each side, in UI units: what the black bars around it don't take up.
struct Covered {
  double x = 0, y = 0;
};
inline Covered HudCovered(const Frame& f, const Screen& s, bool stretched) {
  if (!s.width || !s.height || (!s.margin_x && !s.margin_y)) return {};
  const double fit = std::fmin(s.width / f.width, s.height / f.height);  // pixels for one UI unit
  const double unit_x = stretched ? s.width / f.width : fit, unit_y = stretched ? s.height / f.height : fit;
  const double bar_x = (s.width - f.width * unit_x) / 2, bar_y = (s.height - f.height * unit_y) / 2;
  return {std::fmax(0.0, s.margin_x - bar_x) / unit_x, std::fmax(0.0, s.margin_y - bar_y) / unit_y};
}

// (a piece whose place would be covered keeps its distance from the covered part instead of from the picture's edge)
inline int32_t HudInset(double edge, bool moved, double covered) {
  const int32_t place = moved ? HudShift(edge) : 0;
  return covered > 0 ? std::max(place, static_cast<int32_t>(std::ceil(edge + covered))) : place;
}
inline int32_t HudLeftX(const Frame& f, bool edges, int32_t v, Covered c = {}) {
  return v + HudInset(f.x0, edges && f.active, c.x);
}
inline int32_t HudRightX(const Frame& f, bool edges, int32_t v, Covered c = {}) {
  return v - HudInset(f.x0, edges && f.active, c.x);
}
inline int32_t HudTopY(const Frame& f, bool edges, int32_t v, Covered c = {}) {
  return v + HudInset(f.y0, edges && f.active, c.y);
}
inline int32_t HudBottomY(const Frame& f, bool edges, int32_t v, Covered c = {}) {
  return v - HudInset(f.y0, edges && f.active, c.y);
}

// The UI layers' orthographic scale (1/960, 1/540) and the UI perspective layer's 16:9 factor (0.5625), which is x by y.
// A taller picture keeps the layer's x and shrinks its y (UiPerspectiveY), as UiOrthoY does for the flat layers: the
// menu book's open pages are drawn there, on a desk of the flat layers.
inline float UiOrthoX(const Frame& f, float stock) {
  return f.active && f.width > 1920.0 ? 1.0f / float(f.width / 2) : stock;
}
inline float UiOrthoY(const Frame& f, float stock) {
  return f.active && f.height > 1080.0 ? 1.0f / float(f.height / 2) : stock;
}
inline double UiPerspectiveAspect(const Frame& f, double stock) {
  return f.active && f.width > 1920.0 ? f.height / f.width : stock;
}
inline float UiPerspectiveY(const Frame& f, float stock) {
  return f.active && f.height > 1080.0 ? float(double(stock) * 1080.0 / f.height) : stock;
}

// The game's text widgets (sub_825C8DF8 draws them all in one step): places in 1280x720 units, 2/3 of a UI unit. The
// step names a view (1280x720) that is spread over the whole picture, and an offset in the picture's pixels: a point p
// lands at p / view + offset / picture, 0 to 1 across. The UI layers keep the 16:9 shape, so on an active frame the
// view is the frame's size in text units, and the offset the frame's corner.
inline constexpr double kTextUnit = 1280.0 / 1920.0;
inline float TextViewX(const Frame& f, float stock) {
  return f.active ? float(double(stock) * f.width / 1920.0) : stock;
}
inline float TextViewY(const Frame& f, float stock) {
  return f.active ? float(double(stock) * f.height / 1080.0) : stock;
}
inline float TextOffsetX(const Frame& f, uint32_t picture_width, float stock) {
  return f.active ? float((double(stock) * 1920.0 - f.x0 * picture_width) / f.width) : stock;
}
inline float TextOffsetY(const Frame& f, uint32_t picture_height, float stock) {
  return f.active ? float((double(stock) * 1080.0 - f.y0 * picture_height) / f.height) : stock;
}
// A card of the same step that covers the whole picture (0..1280 x 0..720: the game's fades): its corner in that view.
inline float TextCardX(const Frame& f, float stock) {
  return f.active ? float(double(stock) * f.width / 1920.0 + f.x0 * kTextUnit) : stock;
}
inline float TextCardY(const Frame& f, float stock) {
  return f.active ? float(double(stock) * f.height / 1080.0 + f.y0 * kTextUnit) : stock;
}

// The book's help line (sub_823DA700): a strip as wide as its text, cut out of the page's texture at the same place (u
// and v are 0 to 1 over 1920x1080). A text longer than the page ran past 0..1, which repeats the texture's edge: lines
// beside the 16:9 area. `place` is a corner's x (y), `uv` its u (v), `span` 1920 (1080): both cut to the texture.
inline void CutToPage(const Frame& f, double span, float* place, float* uv) {
  if (!f.active) return;
  const float cut = *uv < 0.0f ? 0.0f : (*uv > 1.0f ? 1.0f : *uv);
  if (cut == *uv) return;
  *place = float(double(*place) + (double(cut) - *uv) * span);
  *uv = cut;
}

// The effect camera's view width in effect units (stock 1280 for a 720-unit-high view): 720 x the picture's shape.
inline float EffectViewWidth(uint32_t width, uint32_t height, float stock) {
  if (!width || !height || Is16x9(width, height)) return stock;
  return float(720.0 * width / height);
}

// The far background (sub_82593788, slot 4): one picture drawn as a quad of the view's size, its texture always whole,
// so a view off 16:9 stretched it. sub_824739E8 reads x0, y0 as the top-left corner (+y up) and x1, y1 only for the
// size (dx = x1 - x0, dy = y1 - y0): it draws x0..x0+dx, y0-dy..y0. The picture is made for a 16:9 view: the quad keeps
// that shape and covers the view (a wider view crops the picture's top and bottom equally, a taller one its sides),
// centred on the drawn quad's centre. A 16:9 quad (or an empty one) is left as it is.
struct Quad {
  float x0, y0, x1, y1;
};
inline Quad FarCover(const Frame& f, Quad q) {
  const double w = double(q.x1) - q.x0, h = double(q.y1) - q.y0;
  if (!f.active || !(w > 0) || !(h > 0) || w * 9.0 == h * 16.0) return q;
  const double cx = double(q.x0) + w / 2, cy = double(q.y0) - h / 2;  // the drawn quad's centre
  if (w * 9.0 > h * 16.0) {
    const double tall = w * 9.0 / 16.0;
    q.y0 = float(cy + tall / 2);
    q.y1 = float(double(q.y0) + tall);
  } else {
    const double wide = h * 16.0 / 9.0;
    q.x0 = float(cx - wide / 2);
    q.x1 = float(double(q.x0) + wide);
  }
  return q;
}

// The gpu.xenos.present_aspect text for a picture of this size ("" for none: the presenter then uses the video mode's).
// In lowest terms: the SDK refuses a term past 4095 (5120x1440 is 32:9).
inline std::string PresentAspect(Size s) {
  if (!s.width || !s.height) return {};
  const uint32_t gcd = std::gcd(s.width, s.height);
  return std::to_string(s.width / gcd) + ":" + std::to_string(s.height / gcd);
}

// The scroll on an axis on which the stage is smaller than the view (its max scroll, stage x zoom - view, is under the
// min): the stage in the middle of the picture, as the game's own fit-whole-stage view does.
inline double SmallStageScroll(double min, double max) { return (min + max) * 0.5; }

// The book's six player cards (sub_824008A8 draws them at x = slide + bump + base, slide 0 open, -512 shut): shut, the
// stock parks them just left of the 16:9 picture (x -412 to -82), which a wider HUD frame shows. The card moves left by
// the frame's left margin in step with its slide: open at its stock place, shut past the frame's left edge.
inline constexpr float kCardShut = -512.0f;
inline float BookCardX(const Frame& f, float x, float slide) {
  if (!f.active || !(f.x0 < 0)) return x;
  double t = double(slide) / kCardShut;
  t = t < 0 ? 0 : (t > 1 ? 1 : t);
  return float(double(x) + t * f.x0);
}

}  // namespace harmony::widescreen::math
