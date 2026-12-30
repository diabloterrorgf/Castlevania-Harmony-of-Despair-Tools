// openhod: other picture shapes (16:10, 4:3, 21:9, 32:9) without stretching (HoD Map Editor
// docs/research/OPENHOD_ASPECT_RATIOS.md; row T-recomp-fork-aspect-ratios).
//
// A wider or taller back buffer shows more or less of the world at the same pixel scale (the world layers use the real
// size). The game's code that assumes 16:9 is ported (src/hod/ports/widescreen_ports.cpp, copy-ports written by
// gen_copyport.py) and asks the functions below at the instruction that needs the picture's shape:
// - the back buffer size choice at start (sub_825C7210): BackBufferSize (widescreen.cpp, from the settings);
// - the UI layers' 1920x1080 projection (sub_82471B10): UiOrthoX / UiOrthoY / UiPerspectiveAspect / UiPerspectiveY;
// - the text widgets' view (sub_825C8DF8) and the full-screen cards of the same step (sub_825CA470): Text*;
// - the book's help line, cut to the page (sub_823DA700): CutToPage;
// - the world-to-HUD converters (sub_82472F08, sub_82473068, sub_825A71B8, sub_825A7560, sub_825AE580, sub_825ADA70)
//   and the off-screen player arrow (sub_825ADEF8): Hud* / Arrow*;
// - the full-screen fade quad (sub_825A2740): HudFromStockX / Y, so it covers the whole picture;
// - the stage HUD's fixed positions (sub_825A45A8, sub_825A9C00): HudLeftX / HudRightX / HudTopY / HudBottomY, by the
//   HUD position setting (harmony.hud_placement: edges or middle);
// - the effect camera's centring (sub_82475180): EffectViewWidth;
// - the far background's quad (sub_82593788 slot 4; an edit of the tile map's layer_draw port): FarLayerCover;
// - the book's player cards, parked left of the 16:9 picture while the book is shut (sub_824008A8): BookCardX.
// Every function returns the stock value it is given on a 16:9 picture, so the ports run as the game's code there. The
// UI layers always get the picture's shape (ui_fix true; false only in the tests: the stock HUD mapping).
#pragma once

#include <atomic>
#include <cstdint>

#include "widescreen_math.h"

namespace harmony::widescreen {

namespace detail {
inline std::atomic<uint32_t> g_width{0};   // the back buffer BackBufferSize chose; 0: the game's own (16:9)
inline std::atomic<uint32_t> g_height{0};
inline std::atomic<bool> g_ui_fix{false};  // the UI layers got the picture's shape (always, once a shape is set)
inline std::atomic<bool> g_hud_edges{true};  // HUD position: the screen edges (true) or the middle 16:9 area
}  // namespace detail

// HUD position (harmony.hud_placement): read once at start by BackBufferSize (the tests set it themselves).
inline void SetHudEdges(bool edges) { detail::g_hud_edges.store(edges, std::memory_order_relaxed); }
inline bool HudEdges() { return detail::g_hud_edges.load(std::memory_order_relaxed); }

// Set once at start by BackBufferSize (the tests set it themselves).
inline void SetPicture(uint32_t width, uint32_t height, bool ui_fix) {
  detail::g_width.store(width, std::memory_order_relaxed);
  detail::g_height.store(height, std::memory_order_relaxed);
  detail::g_ui_fix.store(ui_fix, std::memory_order_relaxed);
}

// A phone's screen as its app tells it (widescreen.cpp nativeScreen): at the start, when the phone is turned or folded.
// The stage HUD takes the margins when a stage makes it; they are the same on both sides, so turning the phone the other
// way round needs no new places. One lock-free number each: a mix of two reports lasts one frame at most.
struct ScreenState {
  std::atomic<uint32_t> width{0}, height{0}, margin_x{0}, margin_y{0};
  std::atomic<bool> camera{false};     // the screen has a camera hole, notch or island
  std::atomic<bool> stretched{false};  // the picture fills the window (gpu.xenos.present_scaling), read at start
};
inline ScreenState g_screen;
inline void SetScreen(const math::Screen& s, bool camera) {
  g_screen.width.store(s.width, std::memory_order_relaxed);
  g_screen.height.store(s.height, std::memory_order_relaxed);
  g_screen.margin_x.store(s.margin_x, std::memory_order_relaxed);
  g_screen.margin_y.store(s.margin_y, std::memory_order_relaxed);
  g_screen.camera.store(camera, std::memory_order_relaxed);
}
inline math::Screen GetScreen() {
  return {g_screen.width.load(std::memory_order_relaxed), g_screen.height.load(std::memory_order_relaxed),
          g_screen.margin_x.load(std::memory_order_relaxed), g_screen.margin_y.load(std::memory_order_relaxed)};
}
inline bool HasCamera() { return g_screen.camera.load(std::memory_order_relaxed); }

inline math::Frame Frame() {
  return math::HudFrame(detail::g_width.load(std::memory_order_relaxed),
                        detail::g_height.load(std::memory_order_relaxed),
                        detail::g_ui_fix.load(std::memory_order_relaxed));
}

// sub_825C7210: the back buffer the game creates its device with, from its own choice (1280x720 or 1920x1080) and
// the Picture shape setting. Also sets the presenter's picture shape and SetPicture. widescreen.cpp.
math::Size BackBufferSize(uint32_t width, uint32_t height);

// sub_82471B10's UI layers.
inline float UiOrthoX(float stock) { return math::UiOrthoX(Frame(), stock); }
inline float UiOrthoY(float stock) { return math::UiOrthoY(Frame(), stock); }
inline double UiPerspectiveAspect(double stock) { return math::UiPerspectiveAspect(Frame(), stock); }
inline float UiPerspectiveY(float stock) { return math::UiPerspectiveY(Frame(), stock); }

// sub_825C8DF8's view and offset, sub_825CA470's corners. `page`: the menu book is open and the text goes onto its
// page's texture, which the book shows in the 16:9 area: everything as the game's.
inline float TextViewX(bool page, float stock) { return page ? stock : math::TextViewX(Frame(), stock); }
inline float TextViewY(bool page, float stock) { return page ? stock : math::TextViewY(Frame(), stock); }
inline float TextOffsetX(bool page, float stock) {
  return page ? stock : math::TextOffsetX(Frame(), detail::g_width.load(std::memory_order_relaxed), stock);
}
inline float TextOffsetY(bool page, float stock) {
  return page ? stock : math::TextOffsetY(Frame(), detail::g_height.load(std::memory_order_relaxed), stock);
}
inline float TextCardX(bool page, float stock) { return page ? stock : math::TextCardX(Frame(), stock); }
inline float TextCardY(bool page, float stock) { return page ? stock : math::TextCardY(Frame(), stock); }

// sub_823DA700: one corner of the book's help line.
inline void CutToPage(float* x, float* y, float* u, float* v) {
  const auto f = Frame();
  math::CutToPage(f, 1920.0, x, u);
  math::CutToPage(f, 1080.0, y, v);
}

// The world-to-HUD converters' results (positions and scales) and the HUD-to-world converter's input.
inline float HudFromStockX(float stock) { return math::HudFromStockX(Frame(), stock); }
inline float HudFromStockY(float stock) { return math::HudFromStockY(Frame(), stock); }
inline float StockFromHudX(float hud) { return math::StockFromHudX(Frame(), hud); }
inline float StockFromHudY(float hud) { return math::StockFromHudY(Frame(), hud); }
inline float HudScaleX(float stock) { return math::HudScaleX(Frame(), stock); }
inline float HudScaleY(float stock) { return math::HudScaleY(Frame(), stock); }

// The stage HUD's fixed positions (sub_825A45A8, the own player's panel; sub_825A9C00, the member gauges): with HUD
// position = edges on a picture wider (taller) than 16:9, moved by the HUD frame's offset to the picture's edges;
// the stock value with middle, at 16:9 or without a frame. On a phone they also keep clear of the camera and the round
// corners (HudCovered), in every one of these cases.
inline math::Covered Covered() {
  return math::HudCovered(Frame(), GetScreen(), g_screen.stretched.load(std::memory_order_relaxed));
}
inline int32_t HudLeftX(int32_t v) { return math::HudLeftX(Frame(), HudEdges(), v, Covered()); }
inline int32_t HudRightX(int32_t v) { return math::HudRightX(Frame(), HudEdges(), v, Covered()); }
inline int32_t HudTopY(int32_t v) { return math::HudTopY(Frame(), HudEdges(), v, Covered()); }
inline int32_t HudBottomY(int32_t v) { return math::HudBottomY(Frame(), HudEdges(), v, Covered()); }

// The off-screen player arrow (sub_825ADEF8) works in a box of 1920x1080 HUD units with 16:9 diagonals. On an active
// frame it runs in the visible frame instead: its points are moved so the frame's corner is 0,0 (ArrowIn*), its box
// constants are the frame's (width, height, centre, the two diagonal factors), and its result is moved back (ArrowOut*).
inline float ArrowInX(float v) { const auto f = Frame(); return f.active ? float(v - f.x0) : v; }
inline float ArrowInY(float v) { const auto f = Frame(); return f.active ? float(v - f.y0) : v; }
inline float ArrowOutX(float v) { const auto f = Frame(); return f.active ? float(v + f.x0) : v; }
inline float ArrowOutY(float v) { const auto f = Frame(); return f.active ? float(v + f.y0) : v; }
inline float ArrowWidth(float stock) { const auto f = Frame(); return f.active ? float(f.width) : stock; }
inline float ArrowHeight(float stock) { const auto f = Frame(); return f.active ? float(f.height) : stock; }
inline float ArrowCentreX(float stock) { const auto f = Frame(); return f.active ? float(f.width / 2) : stock; }
inline float ArrowCentreY(float stock) { const auto f = Frame(); return f.active ? float(f.height / 2) : stock; }
inline float ArrowWOverH(float stock) { const auto f = Frame(); return f.active ? float(f.width / f.height) : stock; }
inline float ArrowHOverW(float stock) { const auto f = Frame(); return f.active ? float(f.height / f.width) : stock; }

// sub_82593788 (slot 4, the far background): the view-sized quad keeps the picture's 16:9 shape and covers the view.
inline void FarLayerCover(float* x0, float* y0, float* x1, float* y1) {
  const auto q = math::FarCover(Frame(), {*x0, *y0, *x1, *y1});
  *x0 = q.x0;
  *y0 = q.y0;
  *x1 = q.x1;
  *y1 = q.y1;
}

// sub_824008A8: the book's player card x for its slide (shut cards stay past the visible frame's left edge).
inline float BookCardX(float x, float slide) { return math::BookCardX(Frame(), x, slide); }

// sub_82475180: the effect camera's view width (stock 1280 effect units, a 16:9 view 720 high).
inline float EffectViewWidth(float stock) {
  return math::EffectViewWidth(detail::g_width.load(std::memory_order_relaxed),
                               detail::g_height.load(std::memory_order_relaxed), stock);
}

}  // namespace harmony::widescreen
