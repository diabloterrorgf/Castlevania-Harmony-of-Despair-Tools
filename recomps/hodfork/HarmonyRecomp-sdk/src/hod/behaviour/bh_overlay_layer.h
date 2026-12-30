// openhod: the behaviour overlay layer through the SDK's native overlay (T-recomp-fork-f5-overlay; HoD Tools
// docs/research/OPENHOD_OVERLAY_LAYER.md).
//
// The proxy draws the scripts' layer (ovl_list.h: hod.overlay's quads and texts) and the script debug panel
// (bh_panel.h's snapshot) from its DXGI present hook (ovl_d3d12.h). OpenHoD has no present hook: the SDK's native
// overlay takes a layer provider (IUISystem v9 SetLayerProvider) and draws its quads over the game, under its own
// prompts and notices. This builder turns one frame's list, camera and panel text into that layer, as the proxy draws
// them: world points through the camera onto the game's picture where the presenter put it, screen points as a
// 1280x720 view of that picture, texts in the style's font (ovl_font.h glyph sets, packed into the layer's own
// atlas), the panel top right, left of or below the layer's screen boxes and clear of the HUD.
//
// Plain functions over plain data: bh_host.cpp takes the snapshots (the engine's statics live in its unit) and calls
// Build on the UI thread; the tests (src/hod/tests/test_overlay_layer.cpp) call it with made-up frames.
#pragma once

#include <cstdint>

#include <rex/ui/overlay_layer.h>

#include "proxy/hodproxy/ovl_list.h"
#include "proxy/hodproxy/ovl_raster.h"

namespace hod::behaviour::overlay {

// A boss room's HP bar (bossroom.h, T-recomp-fork-bossroom-bar): drawn top centre in screen space, the label above
struct Bar {
  float frac = 0;             // 0..1 (the filled part)
  const char* label = "";     // the text above it (printable ASCII drawn; "" none)
};
// the bar's box in the picture's 1280x720 view (its label's line sits above it)
inline constexpr double kBarX0 = 440, kBarX1 = 840, kBarY0 = 40, kBarY1 = 52, kBarLabelSize = 2;   // (size: screen px a 5x7 font pixel, as ovl_font.h)

struct Input {
  const ovl::List* list = nullptr;    // the published list (null: none)
  const ovl::Cam* cam = nullptr;      // the camera the world points are drawn with (null: none; world draws left out)
  const ovl::Text* panel = nullptr;   // the script debug panel's text (null: closed)
  const ovl::Style* styles = nullptr; // ovl::styles() of the engine's unit (ST_COUNT; null: the defaults)
  const Bar* bar = nullptr;           // a boss room's HP bar (null: none)
};

struct Output {
  int picture_w = 0, picture_h = 0;   // the game picture's size in window pixels (hod.overlay.text_width's g_bb_w/h)
  int quads = 0, texts = 0;           // the list's quads and texts drawn (some may fall outside the window)
  bool panel = false;                 // the panel was drawn
  bool bar = false;                   // the boss room's HP bar was drawn
  bool atlas_full = false;            // this frame's texts needed more glyphs than the atlas holds: not drawn
};

// The game's picture in window pixels: the SDK's (frame.picture_*) when it knows it, else the camera's picture fitted
// in the window as the proxy does (ovl_list.h picture), else the whole window
void Picture(const rex::ui::LayerFrame& frame, const ovl::Cam* cam, double* px, double* py, double* pw, double* ph);

// A point into window pixels: world through the camera (none: false), screen as a 1280x720 view of the picture
bool ToWindow(bool screen, double x, double y, const ovl::Cam* cam, double px, double py, double pw, double ph,
              double* ox, double* oy);

// The frame's quads (and its atlas) from in. frame comes from the SDK with its window and picture filled in.
Output Build(const Input& in, rex::ui::LayerFrame& frame);

// The atlas's glyph sets dropped (tests; a title restart)
void ResetCache();

}  // namespace hod::behaviour::overlay
