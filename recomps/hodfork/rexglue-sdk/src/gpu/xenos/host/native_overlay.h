/**
 * @file        gpu/xenos/host/native_overlay.h
 * @brief       Draws the UI system's native overlay frames through an overlay drawer
 *              (OpenHoD fork, F8a: the prompts, notices and corner line without ImGui)
 */

#pragma once

#include <deque>
#include <memory>

#include <rex/overlay_renderer.h>
#include <rex/types.h>
#include "gpu/xenos/host/overlay.h"
#include "gpu/xenos/xenos_export.h"

namespace rex::gpu {

/** Keeps the atlas texture of the native overlay and draws its frames. Present thread only. */
class REX_GPU_XENOS_API NativeOverlayRenderer {
 public:
  /** @param drawer Creates the texture and draws; it must outlive the renderer. */
  explicit NativeOverlayRenderer(IOverlayDrawer& drawer);
  ~NativeOverlayRenderer();
  NativeOverlayRenderer(const NativeOverlayRenderer&) = delete;
  NativeOverlayRenderer& operator=(const NativeOverlayRenderer&) = delete;

  /**
   * Uploads the frame's atlas when its version is new. A failed upload is tried again with the
   * next frame; until then the frame is not drawn.
   *
   * @return True when the frame can be drawn.
   */
  bool Update(const NativeOverlayFrame& frame);

  void Render(OverlayDrawContext& context, const NativeOverlayFrame& frame);

  void ReleaseTextures();

  u64 GetAtlasVersion() const { return version_; }
  /** The layer atlas's uploaded version, 0 when none is. */
  u64 GetLayerAtlasVersion() const { return layer_version_; }

 private:
  struct Retired {
    u64 frame;
    std::unique_ptr<OverlayTexture> texture;
  };

  IOverlayDrawer& drawer_;
  std::unique_ptr<OverlayTexture> texture_;
  u64 version_ = 0;
  std::deque<Retired> retired_;
  u64 frame_ = 0;
  /** The layer provider's atlas (NativeOverlayFrame::layer_atlas). */
  std::unique_ptr<OverlayTexture> layer_texture_;
  u64 layer_version_ = 0;

  /** Uploads atlas into texture when its version is new. False when it is not drawable. */
  bool UploadAtlas(const NativeOverlayAtlas& atlas, std::unique_ptr<OverlayTexture>& texture,
                   u64& version);
};

}  // namespace rex::gpu
