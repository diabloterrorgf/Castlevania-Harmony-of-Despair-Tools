/**
 * @file        overlay_renderer.h
 *
 * @copyright   Copyright (c) 2026 Tom Clay <tomc@tctechstuff.com>
 *              All rights reserved.
 *
 * @license     BSD 3-Clause License
 *              See LICENSE file in the project root for full license text.
 */

#pragma once

#include <memory>
#include <vector>

#include <rex/types.h>

namespace rex {

/** A vertex of the native overlay, laid out as gpu::OverlayVertex. */
struct NativeOverlayVertex {
  f32 x = 0.0f; /**< Position x in window pixels. */
  f32 y = 0.0f; /**< Position y in window pixels. */
  f32 u = 0.0f;
  f32 v = 0.0f;
  u32 color = 0; /**< RGBA8 color, red in the low byte. */
};

/** One draw of a native overlay frame: indexed triangles that sample the atlas. */
struct NativeOverlayCommand {
  u32 index_count = 0;
  u32 index_offset = 0;
  i32 base_vertex = 0; /**< Added to each index (u16 indices address 65536 vertices from here). */
  /** The texture it samples: 0 the glyph atlas, 1 the layer atlas (NativeOverlayFrame::layer_atlas). */
  u8 atlas = 0;
  bool clipped = false;
  f32 clip_left = 0.0f; /**< Scissor in window pixels when clipped. */
  f32 clip_top = 0.0f;
  f32 clip_right = 0.0f;
  f32 clip_bottom = 0.0f;
};

/** The native overlay's glyph atlas: an immutable snapshot, replaced when a glyph is added. */
struct NativeOverlayAtlas {
  u64 version = 0;
  u32 width = 0;
  u32 height = 0;
  std::vector<u8> rgba; /**< width times height RGBA8 pixels, white with the coverage in alpha. */
};

/**
 * One frame of the SDK's native overlay (OpenHoD fork, F8a): the prompts, the notices and the
 * corner text (the SDK has no ImGui). Every command samples the atlas; solid areas sample its
 * white block.
 */
struct NativeOverlayFrame {
  f32 width = 0.0f; /**< Coordinate space: the window in physical pixels. */
  f32 height = 0.0f;
  std::vector<NativeOverlayVertex> vertices;
  std::vector<u16> indices;
  std::vector<NativeOverlayCommand> commands;
  std::shared_ptr<const NativeOverlayAtlas> atlas;
  /** The layer provider's own atlas (IUISystem::SetLayerProvider), null when it has none. Commands
   *  with atlas 1 sample it; they are skipped while it is missing or not uploaded. */
  std::shared_ptr<const NativeOverlayAtlas> layer_atlas;

  bool Empty() const { return commands.empty() || !atlas; }
};

/**
 * Where the presenter last put the game's picture in the window (OpenHoD fork, overlay layer), as
 * fractions of the window: letterbox bars, integer scaling and the safe area are left out of it.
 */
struct NativeOverlayPicture {
  f32 x = 0.0f; /**< Left edge, 0 to 1 of the window's width. */
  f32 y = 0.0f; /**< Top edge, 0 to 1 of the window's height. */
  f32 width = 1.0f;
  f32 height = 1.0f;
  u32 source_width = 0; /**< The guest picture's size in its own pixels, 0 when unknown. */
  u32 source_height = 0;
};

/** Draws the native overlay into a frame. */
class IOverlayRenderer {
 public:
  virtual ~IOverlayRenderer() = default;

  /**
   * Draws one native overlay frame and uploads its atlas when it changed. Called once per
   * presented frame that has overlay content.
   *
   * @param frame Valid until the next DrawOverlays call.
   */
  virtual void RenderNativeOverlays(const NativeOverlayFrame& frame) = 0;

  /**
   * Reports where the last paint put the game's picture in the window.
   *
   * @param out Filled when known.
   * @return False when no picture was painted yet (the caller then takes the whole window).
   */
  virtual bool GetNativeOverlayPicture(NativeOverlayPicture& out) const {
    (void)out;
    return false;
  }
};

}  // namespace rex
