#include "gpu/xenos/host/native_overlay.h"

#include <algorithm>
#include <cstddef>
#include <span>

#include "gpu/xenos/host/graphics_upload_buffer_pool.h"

namespace rex::gpu {

namespace {

/** Frames a replaced atlas texture lives on, for paints still in flight. */
constexpr u64 kRetireFrames = 4;

static_assert(sizeof(NativeOverlayVertex) == sizeof(OverlayVertex));
static_assert(offsetof(NativeOverlayVertex, u) == offsetof(OverlayVertex, u));
static_assert(offsetof(NativeOverlayVertex, color) == offsetof(OverlayVertex, color));

}  // namespace

NativeOverlayRenderer::NativeOverlayRenderer(IOverlayDrawer& drawer) : drawer_(drawer) {}

NativeOverlayRenderer::~NativeOverlayRenderer() = default;

bool NativeOverlayRenderer::UploadAtlas(const NativeOverlayAtlas& atlas,
                                        std::unique_ptr<OverlayTexture>& texture, u64& version) {
  if (texture && atlas.version == version) {
    return true;
  }
  if (atlas.width == 0 || atlas.height == 0 ||
      atlas.rgba.size() != static_cast<size_t>(atlas.width) * atlas.height * 4) {
    return false;
  }
  auto created = drawer_.CreateTexture(atlas.width, atlas.height, OverlayTextureFilter::kNearest,
                                       false, std::span<const u8>(atlas.rgba));
  if (!created || !*created) {
    return false;
  }
  if (texture) {
    retired_.push_back({frame_, std::move(texture)});
  }
  texture = std::move(*created);
  version = atlas.version;
  return true;
}

bool NativeOverlayRenderer::Update(const NativeOverlayFrame& frame) {
  ++frame_;
  while (!retired_.empty() && frame_ - retired_.front().frame >= kRetireFrames) {
    retired_.pop_front();
  }
  if (!frame.atlas) {
    return false;
  }
  if (frame.layer_atlas) {
    // A failed layer upload leaves only the layer's commands out (Render skips them).
    if (!UploadAtlas(*frame.layer_atlas, layer_texture_, layer_version_)) {
      if (layer_texture_) {
        retired_.push_back({frame_, std::move(layer_texture_)});
      }
      layer_version_ = 0;
    }
  }
  return UploadAtlas(*frame.atlas, texture_, version_);
}

void NativeOverlayRenderer::Render(OverlayDrawContext& context, const NativeOverlayFrame& frame) {
  if (!texture_ || frame.Empty() || frame.width <= 0.0f || frame.height <= 0.0f ||
      frame.atlas->version != version_) {
    return;
  }
  drawer_.Begin(context, frame.width, frame.height);
  const std::span<const OverlayVertex> vertices(
      reinterpret_cast<const OverlayVertex*>(frame.vertices.data()), frame.vertices.size());
  const std::span<const u16> indices(frame.indices);
  // The drawers upload a batch in one piece, and one past a page of their upload pool is not drawn at
  // all. So a frame that is larger goes command by command: each has at most 65536 vertices.
  const bool whole = vertices.size_bytes() <= GraphicsUploadBufferPool::kDefaultPageSize &&
                     indices.size_bytes() <= GraphicsUploadBufferPool::kDefaultPageSize;
  if (whole) {
    drawer_.BeginBatch(OverlayBatch{vertices, indices});
  }
  for (const NativeOverlayCommand& command : frame.commands) {
    if (command.index_count == 0) {
      continue;
    }
    OverlayDraw draw;
    draw.primitive = OverlayPrimitive::kTriangles;
    draw.count = command.index_count;
    draw.index_offset = command.index_offset;
    draw.base_vertex = command.base_vertex;
    if (command.atlas == 1) {
      if (!layer_texture_ || !frame.layer_atlas || frame.layer_atlas->version != layer_version_) {
        continue;
      }
      draw.texture = layer_texture_.get();
    } else {
      draw.texture = texture_.get();
    }
    if (command.clipped) {
      draw.scissor = OverlayRect{command.clip_left, command.clip_top, command.clip_right,
                                 command.clip_bottom};
    }
    if (whole) {
      drawer_.Draw(draw);
      continue;
    }
    const std::span<const u16> own = indices.subspan(command.index_offset, command.index_count);
    const auto [low, high] = std::ranges::minmax(own);
    drawer_.BeginBatch(
        OverlayBatch{vertices.subspan(size_t(command.base_vertex) + low, size_t{high} - low + 1), own});
    draw.index_offset = 0;
    draw.base_vertex = -i32{low};
    drawer_.Draw(draw);
    drawer_.EndBatch();
  }
  if (whole) {
    drawer_.EndBatch();
  }
  drawer_.End();
}

void NativeOverlayRenderer::ReleaseTextures() {
  texture_.reset();
  layer_texture_.reset();
  retired_.clear();
  version_ = 0;
  layer_version_ = 0;
}

}  // namespace rex::gpu
