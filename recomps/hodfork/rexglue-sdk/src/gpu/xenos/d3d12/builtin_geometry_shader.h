/**
 * @file        gpu/xenos/d3d12/builtin_geometry_shader.h
 * @brief       DXBC of the built-in geometry shaders that expand points, rectangles and quads
 *
 * @license     BSD 3-Clause License
 *              See LICENSE file in the project root for full license text.
 */

#pragma once

#include <vector>

#include <rex/assert.h>
#include <rex/hash.h>
#include <rex/types.h>

namespace rex::gpu::d3d12 {

// Changing PipelineGeometryShader requires bumping PipelineDescription::kVersion.
// NOLINTNEXTLINE(performance-enum-size): packed key bit field, MSVC packs per type
enum class PipelineGeometryShader : u32 {
  kNone,
  kPointList,
  kRectangleList,
  kQuadList,
};

union GeometryShaderKey {
  u32 key;
  struct {
    PipelineGeometryShader type : 2;
    u32 interpolator_count : 5;
    u32 user_clip_plane_count : 3;
    u32 user_clip_plane_cull : 1;
    u32 has_vertex_kill_and : 1;
    u32 has_point_size : 1;
    u32 has_point_coordinates : 1;
    /** PA_CL_CLIP_CNTL::ps_ucp_mode for point primitives. */
    u32 point_ps_ucp_mode : 2;
    /** Vectors of the interpolators that every vertex takes from the first one, for flat shading.
     */
    u32 interpolators_flat : 16;
  };

  GeometryShaderKey() : key(0) { REX_STATIC_ASSERT_SIZE(*this, sizeof(key)); }

  using Hasher = rex::KeyHasher<GeometryShaderKey>;
  bool operator==(const GeometryShaderKey& other_key) const { return key == other_key.key; }
  bool operator!=(const GeometryShaderKey& other_key) const { return !(*this == other_key); }
};

/**
 * Builds a DXBC geometry shader container for the key.
 *
 * @param shader_out Receives the container dwords.
 */
void BuildGeometryShader(GeometryShaderKey key, std::vector<u32>& shader_out);

}  // namespace rex::gpu::d3d12
