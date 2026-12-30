/**
 * @file        ui/overlay_layer.h
 * @brief       A program's own layer in the native overlay (OpenHoD fork, IUISystem v9)
 *
 * A layer provider (IUISystem::SetLayerProvider) adds quads in window pixels once per presented
 * frame. The native overlay draws them over the game and under its own corner line, progress
 * lines, notices and prompts. Untextured quads are solid; textured ones sample the provider's own
 * atlas (LayerFrame::atlas), such as a glyph atlas for its texts.
 */

#pragma once

#include <memory>
#include <vector>

#include <rex/overlay_renderer.h>
#include <rex/types.h>

namespace rex::ui {

/** One quad of the layer: four corners in order around it (two triangles 0-1-2 and 0-2-3). */
struct LayerQuad {
  f32 x[4] = {};  /**< Window pixels. */
  f32 y[4] = {};
  f32 u[4] = {};  /**< Place in LayerFrame::atlas, 0 to 1, when textured. */
  f32 v[4] = {};
  u32 color = 0;  /**< RGBA8, red in the low byte, straight alpha; multiplies a texel. */
  bool textured = false;
};

/** What a layer provider sees and fills, once per presented frame on the UI thread. */
struct LayerFrame {
  /** The window in physical pixels: the space of every quad. */
  u32 window_width = 0;
  u32 window_height = 0;

  /**
   * The game's picture in window pixels, as the presenter put it at its last paint (letterbox,
   * integer scaling, safe area). The whole window while picture_known is false.
   */
  f32 picture_x = 0.0f;
  f32 picture_y = 0.0f;
  f32 picture_width = 0.0f;
  f32 picture_height = 0.0f;
  /** The guest picture's own size in pixels, 0 when unknown. */
  u32 picture_source_width = 0;
  u32 picture_source_height = 0;
  bool picture_known = false;

  /**
   * The provider's atlas for its textured quads (RGBA8, white with coverage in alpha suits a glyph
   * atlas), null for none. Give a new version, never 0, whenever its pixels change: the renderer
   * uploads it only then. Null again each frame until the provider sets it.
   */
  std::shared_ptr<const NativeOverlayAtlas> atlas;

  /** The quads, drawn in this order. Empty again each frame. */
  std::vector<LayerQuad> quads;

  /** A solid quad, corners in order around it. */
  void AddQuad(const f32 (&x)[4], const f32 (&y)[4], u32 color) {
    LayerQuad& q = quads.emplace_back();
    for (int i = 0; i < 4; ++i) {
      q.x[i] = x[i];
      q.y[i] = y[i];
    }
    q.color = color;
  }

  /** A solid axis-aligned rectangle. */
  void AddRect(f32 left, f32 top, f32 right, f32 bottom, u32 color) {
    AddQuad({left, right, right, left}, {top, top, bottom, bottom}, color);
  }

  /** An axis-aligned rectangle sampling the atlas from (u0, v0) to (u1, v1). */
  void AddTexturedRect(f32 left, f32 top, f32 right, f32 bottom, f32 u0, f32 v0, f32 u1, f32 v1,
                       u32 color) {
    LayerQuad& q = quads.emplace_back();
    const f32 x[4] = {left, right, right, left};
    const f32 y[4] = {top, top, bottom, bottom};
    const f32 u[4] = {u0, u1, u1, u0};
    const f32 v[4] = {v0, v0, v1, v1};
    for (int i = 0; i < 4; ++i) {
      q.x[i] = x[i];
      q.y[i] = y[i];
      q.u[i] = u[i];
      q.v[i] = v[i];
    }
    q.color = color;
    q.textured = true;
  }

  /** Empties the frame for a new one of the given window size. */
  void Reset(u32 width, u32 height) {
    window_width = width;
    window_height = height;
    picture_x = 0.0f;
    picture_y = 0.0f;
    picture_width = static_cast<f32>(width);
    picture_height = static_cast<f32>(height);
    picture_source_width = 0;
    picture_source_height = 0;
    picture_known = false;
    atlas.reset();
    quads.clear();
  }

  /** Places the picture from the presenter's fractions of the window. */
  void SetPicture(const NativeOverlayPicture& picture) {
    picture_x = picture.x * static_cast<f32>(window_width);
    picture_y = picture.y * static_cast<f32>(window_height);
    picture_width = picture.width * static_cast<f32>(window_width);
    picture_height = picture.height * static_cast<f32>(window_height);
    picture_source_width = picture.source_width;
    picture_source_height = picture.source_height;
    picture_known = picture_width > 0.0f && picture_height > 0.0f;
    if (!picture_known) {
      picture_x = 0.0f;
      picture_y = 0.0f;
      picture_width = static_cast<f32>(window_width);
      picture_height = static_cast<f32>(window_height);
    }
  }
};

}  // namespace rex::ui
