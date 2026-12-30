/**
 * @file        tests/unit/gpu/dxbc_geometry_shader_test.cpp
 * @brief       The Direct3D 12 driver's built-in quad list geometry shader (OpenHoD fork).
 *
 * @license     BSD 3-Clause License
 *              See LICENSE file in the project root for full license text.
 */

#include "rex_test.h"

#include <algorithm>
#include <array>
#include <vector>

#include <rex/types.h>

#include "d3d12_warp_draw.h"
#include "gpu/xenos/d3d12/builtin_geometry_shader.h"
#include "gpu/xenos/draw_state.h"

namespace {

using rex::u32;
using rex::u8;
using rex::test::WARPDevice;

using Triangle = std::array<u32, 3>;

/** The triangle from its lowest vertex on, in the same winding. */
Triangle FromLowest(Triangle triangle) {
  std::ranges::rotate(triangle, std::ranges::min_element(triangle));
  return triangle;
}

}  // namespace

REX_TEST_CASE("Direct3D 12 splits a quad list's quads like the console and like Vulkan", "[gpu]") {
  REQUIRE_WARP(device);
  // The vertex's number is its X.
  const std::vector<u8> vertex_shader = WARPDevice::CompileVertexShader(
      "float4 main(uint i : SV_VertexID) : SV_Position { return float4(i, 0, 0.25, 1); }");
  if (vertex_shader.empty()) {
    SKIP("no system shader compiler");
  }
  rex::gpu::d3d12::GeometryShaderKey key;
  key.type = rex::gpu::d3d12::PipelineGeometryShader::kQuadList;
  std::vector<u32> geometry_shader;
  rex::gpu::d3d12::BuildGeometryShader(key, geometry_shader);

  rex::test::WARPPatchDraw draw;
  draw.geometry_shader = {geometry_shader.data(), geometry_shader.size() * sizeof(u32)};
  draw.topology = D3D_PRIMITIVE_TOPOLOGY_LINELIST_ADJ;
  draw.indices = {0, 1, 2, 3, 4, 5, 6, 7};
  draw.set = [](rex::gpu::DXBCShaderTranslator::SystemConstants&) {};
  const auto vertices = device.RunPatches(vertex_shader, 0, draw);
  REQUIRE(vertices.size() == 12);
  std::vector<Triangle> triangles;
  for (size_t i = 0; i < vertices.size(); i += 3) {
    triangles.push_back(FromLowest({static_cast<u32>(vertices[i][0][0]),
                                    static_cast<u32>(vertices[i + 1][0][0]),
                                    static_cast<u32>(vertices[i + 2][0][0])}));
  }
  // Both triangles of a quad wind like the quad, and share its edge from the first to the third vertex.
  CHECK(triangles == std::vector<Triangle>{{0, 1, 2}, {0, 2, 3}, {4, 5, 6}, {4, 6, 7}});

  // Vulkan's geometry shader takes its order from here (the title never sets provoking_vtx_last).
  const std::array<u32, 4> vulkan = rex::gpu::draw_state::GetQuadStripOrder(false);
  CHECK(triangles[0] == FromLowest({vulkan[0], vulkan[1], vulkan[2]}));
  CHECK(triangles[1] == FromLowest({vulkan[1], vulkan[3], vulkan[2]}));
}
