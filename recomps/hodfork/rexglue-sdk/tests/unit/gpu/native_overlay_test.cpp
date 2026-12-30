/**
 * @file        tests/unit/gpu/native_overlay_test.cpp
 * @brief       The presenter side of the native overlay (OpenHoD fork, F8a)
 */

#include "rex_test.h"

#include <algorithm>
#include <memory>
#include <span>
#include <vector>

#include <rex/overlay_renderer.h>

#include "gpu/xenos/host/native_overlay.h"

namespace {

using rex::gpu::OverlayTexture;

class FakeTexture final : public OverlayTexture {
 public:
  FakeTexture(rex::u32 width, rex::u32 height) : OverlayTexture(width, height) {}
};

class FakeContext final : public rex::gpu::OverlayDrawContext {
 public:
  FakeContext() : OverlayDrawContext(nullptr, 640, 480) {}
};

class FakeDrawer final : public rex::gpu::IOverlayDrawer {
 public:
  rex::Result<std::unique_ptr<OverlayTexture>> CreateTexture(
      rex::u32 width, rex::u32 height, rex::gpu::OverlayTextureFilter, bool,
      std::span<const rex::u8> rgba8) override {
    ++create_attempts;
    if (fail_creates > 0) {
      --fail_creates;
      return rex::Err<std::unique_ptr<OverlayTexture>>(rex::ErrorCategory::kRuntime, "not ready");
    }
    last_size = rgba8.size();
    return std::unique_ptr<OverlayTexture>(std::make_unique<FakeTexture>(width, height));
  }
  void Begin(rex::gpu::OverlayDrawContext&, rex::f32 width, rex::f32 height) override {
    ++begins;
    coordinate_width = width;
    coordinate_height = height;
  }
  void BeginBatch(const rex::gpu::OverlayBatch& batch) override {
    vertex_count += batch.vertices.size();
    ++batches;
    largest_batch = std::max({largest_batch, batch.vertices.size_bytes(), batch.indices.size_bytes()});
    open = batch;
  }
  void Draw(const rex::gpu::OverlayDraw& draw) override {
    draws.push_back(draw);
    for (rex::u32 i = 0; keep_drawn && i < draw.count; ++i) {
      const rex::i64 vertex = rex::i64{open.indices[draw.index_offset + i]} + draw.base_vertex;
      REQUIRE(vertex >= 0);
      REQUIRE(vertex < static_cast<rex::i64>(open.vertices.size()));
      drawn.push_back(open.vertices[static_cast<size_t>(vertex)].x);
    }
  }
  void EndBatch() override { ++batches_ended; }
  void End() override { ++ends; }

  int fail_creates = 0;
  int create_attempts = 0;
  size_t last_size = 0;
  int begins = 0;
  int ends = 0;
  rex::f32 coordinate_width = 0.0f;
  rex::f32 coordinate_height = 0.0f;
  size_t vertex_count = 0;
  int batches = 0;
  int batches_ended = 0;
  size_t largest_batch = 0;
  bool keep_drawn = false;
  std::vector<rex::f32> drawn; /**< The x of every vertex drawn, in order (keep_drawn). */
  rex::gpu::OverlayBatch open;
  std::vector<rex::gpu::OverlayDraw> draws;
};

rex::NativeOverlayFrame MakeFrame(rex::u64 version) {
  rex::NativeOverlayFrame frame;
  frame.width = 1280.0f;
  frame.height = 720.0f;
  auto atlas = std::make_shared<rex::NativeOverlayAtlas>();
  atlas->version = version;
  atlas->width = 8;
  atlas->height = 4;
  atlas->rgba.assign(8 * 4 * 4, 0xFF);
  frame.atlas = atlas;
  for (int i = 0; i < 8; ++i) {
    frame.vertices.push_back({static_cast<rex::f32>(i), 0.0f, 0.0f, 0.0f, 0xFFFFFFFFu});
  }
  frame.indices = {0, 1, 2, 0, 2, 3, 4, 5, 6, 4, 6, 7};
  frame.commands.push_back({.index_count = 6, .index_offset = 0, .base_vertex = 0});
  frame.commands.push_back({.index_count = 6,
                            .index_offset = 6,
                            .base_vertex = 0,
                            .clipped = true,
                            .clip_left = 1.0f,
                            .clip_top = 2.0f,
                            .clip_right = 3.0f,
                            .clip_bottom = 4.0f});
  return frame;
}

}  // namespace

REX_TEST_CASE("the native overlay uploads its atlas once per version and draws every command",
              "[gpu][native]") {
  FakeDrawer drawer;
  FakeContext context;
  rex::gpu::NativeOverlayRenderer renderer(drawer);
  const rex::NativeOverlayFrame frame = MakeFrame(1);
  REQUIRE(renderer.Update(frame));
  CHECK(drawer.create_attempts == 1);
  CHECK(drawer.last_size == 8 * 4 * 4);
  renderer.Render(context, frame);
  CHECK(drawer.begins == 1);
  CHECK(drawer.ends == 1);
  CHECK(drawer.coordinate_width == 1280.0f);
  CHECK(drawer.coordinate_height == 720.0f);
  CHECK(drawer.vertex_count == 8);
  REQUIRE(drawer.draws.size() == 2);
  CHECK(drawer.draws[0].texture != nullptr);
  CHECK(drawer.draws[0].count == 6);
  CHECK_FALSE(drawer.draws[0].scissor.has_value());
  REQUIRE(drawer.draws[1].scissor.has_value());
  CHECK(drawer.draws[1].index_offset == 6);
  CHECK(drawer.draws[1].scissor->right == 3.0f);
  // The same version uploads nothing; a new one replaces the texture.
  REQUIRE(renderer.Update(frame));
  CHECK(drawer.create_attempts == 1);
  REQUIRE(renderer.Update(MakeFrame(2)));
  CHECK(drawer.create_attempts == 2);
  CHECK(renderer.GetAtlasVersion() == 2);
}

REX_TEST_CASE("a native overlay frame larger than an upload page is drawn whole, in several batches",
              "[gpu][native]") {
  // 30000 quads: 2.4 MB of vertices, where the drawers take 2 MiB in one piece.
  rex::NativeOverlayFrame frame = MakeFrame(1);
  frame.vertices.clear();
  frame.indices.clear();
  frame.commands.clear();
  constexpr rex::u32 kQuads = 30000, kPerCommand = 16383;
  std::vector<rex::f32> expected;
  for (rex::u32 q = 0; q < kQuads; ++q) {
    const rex::u32 in_command = q % kPerCommand;
    if (in_command == 0) {
      frame.commands.push_back({.index_count = 0,
                                .index_offset = static_cast<rex::u32>(frame.indices.size()),
                                .base_vertex = static_cast<rex::i32>(frame.vertices.size())});
    }
    for (rex::u32 i = 0; i < 4; ++i) {
      frame.vertices.push_back({static_cast<rex::f32>(q * 4 + i), 0.0f, 0.0f, 0.0f, 0xFFFFFFFFu});
    }
    for (const rex::u32 i : {0u, 1u, 2u, 0u, 2u, 3u}) {
      frame.indices.push_back(static_cast<rex::u16>(in_command * 4 + i));
      expected.push_back(static_cast<rex::f32>(q * 4 + i));
    }
    frame.commands.back().index_count += 6;
  }
  // The last command again, clipped, for its last quad alone: it takes only that quad's vertices.
  rex::NativeOverlayCommand last = frame.commands.back();
  last.index_offset += last.index_count - 6;
  last.index_count = 6;
  last.clipped = true;
  frame.commands.push_back(last);
  const std::vector<rex::f32> last_quad(expected.end() - 6, expected.end());
  expected.insert(expected.end(), last_quad.begin(), last_quad.end());

  FakeDrawer drawer;
  drawer.keep_drawn = true;
  FakeContext context;
  rex::gpu::NativeOverlayRenderer renderer(drawer);
  REQUIRE(renderer.Update(frame));
  renderer.Render(context, frame);
  CHECK(drawer.batches == 3);
  CHECK(drawer.batches_ended == 3);
  CHECK(drawer.largest_batch <= 2u * 1024 * 1024);
  CHECK(drawer.vertex_count == size_t{kQuads} * 4 + 4);
  CHECK(drawer.drawn == expected);
}

REX_TEST_CASE("a failed atlas upload skips the frame and is tried again", "[gpu][native]") {
  FakeDrawer drawer;
  FakeContext context;
  drawer.fail_creates = 1;
  rex::gpu::NativeOverlayRenderer renderer(drawer);
  const rex::NativeOverlayFrame frame = MakeFrame(5);
  CHECK_FALSE(renderer.Update(frame));
  renderer.Render(context, frame);
  CHECK(drawer.begins == 0);
  CHECK(renderer.Update(frame));
  CHECK(drawer.create_attempts == 2);
  renderer.Render(context, frame);
  CHECK(drawer.begins == 1);
}

REX_TEST_CASE("layer commands sample the layer atlas, uploaded once per version",
              "[gpu][native][layer]") {
  FakeDrawer drawer;
  FakeContext context;
  rex::gpu::NativeOverlayRenderer renderer(drawer);
  rex::NativeOverlayFrame frame = MakeFrame(1);
  auto layer = std::make_shared<rex::NativeOverlayAtlas>();
  layer->version = 9;
  layer->width = 2;
  layer->height = 2;
  layer->rgba.assign(2 * 2 * 4, 0xFF);
  frame.layer_atlas = layer;
  frame.commands[0].atlas = 1;
  REQUIRE(renderer.Update(frame));
  CHECK(drawer.create_attempts == 2);
  CHECK(renderer.GetLayerAtlasVersion() == 9);
  renderer.Render(context, frame);
  REQUIRE(drawer.draws.size() == 2);
  CHECK(drawer.draws[0].texture != nullptr);
  CHECK(drawer.draws[1].texture != nullptr);
  CHECK(drawer.draws[0].texture != drawer.draws[1].texture);
  REQUIRE(renderer.Update(frame));
  CHECK(drawer.create_attempts == 2);
}

REX_TEST_CASE("a failed layer atlas upload leaves out only the layer's commands",
              "[gpu][native][layer]") {
  FakeDrawer drawer;
  FakeContext context;
  rex::gpu::NativeOverlayRenderer renderer(drawer);
  rex::NativeOverlayFrame frame = MakeFrame(1);
  auto layer = std::make_shared<rex::NativeOverlayAtlas>();
  layer->version = 3;
  layer->width = 2;
  layer->height = 2;
  layer->rgba.assign(2 * 2 * 4 - 1, 0xFF);  // the wrong size: not uploadable
  frame.layer_atlas = layer;
  frame.commands[0].atlas = 1;
  REQUIRE(renderer.Update(frame));
  CHECK(renderer.GetLayerAtlasVersion() == 0);
  renderer.Render(context, frame);
  REQUIRE(drawer.draws.size() == 1);
  CHECK(drawer.draws[0].index_offset == 6);
  // A layer command with no layer atlas in the frame is left out too.
  frame.layer_atlas.reset();
  drawer.draws.clear();
  renderer.Render(context, frame);
  CHECK(drawer.draws.size() == 1);
}
