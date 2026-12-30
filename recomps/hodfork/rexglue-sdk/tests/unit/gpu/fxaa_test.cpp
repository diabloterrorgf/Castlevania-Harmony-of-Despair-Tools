/**
 * @file        tests/unit/gpu/fxaa_test.cpp
 * @brief       The FXAA of the Vulkan driver against the one of Direct3D 12.
 *
 * @copyright   Copyright (c) 2026 Tom Clay <tomc@tctechstuff.com>
 *              All rights reserved.
 *
 * @license     BSD 3-Clause License
 *              See LICENSE file in the project root for full license text.
 */

#include "rex_test.h"

#include <algorithm>
#include <array>
#include <bit>
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <span>
#include <string>
#include <vector>

#include <glslang/Public/ShaderLang.h>
#include <glslang/SPIRV/GlslangToSpv.h>

#include <rex/types.h>

#include "gpu/xenos/vulkan/fxaa_glsl.h"

#include "d3d12_warp_draw.h"

namespace {

using rex::f32;
using rex::i32;
using rex::u16;
using rex::u32;
using rex::u8;
using rex::test::WARPDevice;
using rex::test::WARPDispatch;

namespace shaders {
#include "gpu/xenos/shaders/bytecode/d3d12_5_1/fxaa_cs.h"
#include "gpu/xenos/shaders/bytecode/d3d12_5_1/fxaa_extreme_cs.h"
}  // namespace shaders

constexpr u32 kWidth = 256;
constexpr u32 kHeight = 128;

/** The filter's GLSL as an HLSL compute shader with the bindings of the Direct3D 12 driver's. */
std::string AsHLSL(bool extreme_quality) {
  return R"(
#define vec2 float2
#define vec3 float3
#define vec4 float4
#define textureLod(source, uv, lod) source.SampleLevel(xe_sampler, uv, lod)
cbuffer XeFXAAConstants : register(b0) {
  uint2 xe_fxaa_size;
  float2 xe_fxaa_size_inv;
};
Texture2D<float4> xe_fxaa_source : register(t0);
RWTexture2D<unorm float4> xe_fxaa_dest : register(u0);
SamplerState xe_sampler : register(s0);
)" + rex::gpu::vulkan::GetFXAAFunctionGLSL(extreme_quality) +
         R"(
[numthreads(16, 8, 1)]
void main(uint3 pixel : SV_DispatchThreadID) {
  if (any(pixel.xy >= xe_fxaa_size)) {
    return;
  }
  float2 center = (float2(pixel.xy) + 0.5) * xe_fxaa_size_inv;
  xe_fxaa_dest[pixel.xy] = float4(XeFXAA(center, xe_fxaa_size_inv), 1.0);
}
)";
}

/** Slopes of many angles, circles, thin lines, single pixels, a soft ramp and noise. */
std::vector<u8> MakeTexels() {
  std::vector<u16> texels;
  texels.reserve(size_t{kWidth} * kHeight * 4);
  u32 random = 1;
  for (u32 y = 0; y < kHeight; ++y) {
    for (u32 x = 0; x < kWidth; ++x) {
      random = random * 1664525u + 1013904223u;
      const u32 cell = x / 32 + (y / 32) * 8;
      const f32 u = static_cast<f32>(x % 32) - 15.5f;
      const f32 v = static_cast<f32>(y % 32) - 15.5f;
      std::array<f32, 3> color = {0.1f, 0.15f, 0.3f};
      if (cell < 16) {
        const f32 angle = static_cast<f32>(cell) * 0.19635f + 0.03f;
        if (u * std::sin(angle) > v * std::cos(angle)) {
          color = {0.9f, 0.7f, 0.2f};
        }
      } else if (cell < 20) {
        if (std::hypot(u, v) < 4.0f + 3.0f * static_cast<f32>(cell - 16)) {
          color = {0.3f, 0.9f, 0.4f};
        }
      } else if (cell < 24) {
        if ((x + y * (cell - 19)) % 11 == 0) {
          color = {0.8f, 0.8f, 0.9f};
        }
      } else if (cell < 26) {
        if (random >> 28 == 0) {
          color = {1.0f, 1.0f, 1.0f};
        }
      } else if (cell < 28) {
        color = {static_cast<f32>(x % 32) / 31.0f, static_cast<f32>(y % 32) / 31.0f, 0.5f};
      } else {
        for (u32 i = 0; i < 3; ++i) {
          color[i] = static_cast<f32>((random >> (8 + 8 * i)) & 0xFF) / 255.0f;
        }
      }
      const f32 luma = color[0] * 0.299f + color[1] * 0.587f + color[2] * 0.114f;
      for (f32 value : {color[0], color[1], color[2], luma}) {
        texels.push_back(static_cast<u16>(value * 65535.0f + 0.5f));
      }
    }
  }
  std::vector<u8> bytes(texels.size() * sizeof(u16));
  std::memcpy(bytes.data(), texels.data(), bytes.size());
  return bytes;
}

std::vector<u32> Filter(WARPDevice& device, std::span<const u8> code,
                        const std::vector<u8>& texels) {
  WARPDispatch dispatch;
  dispatch.groups = {kWidth / 16, kHeight / 8, 1};
  dispatch.b0_constants = {kWidth, kHeight, std::bit_cast<u32>(1.0f / kWidth),
                           std::bit_cast<u32>(1.0f / kHeight)};
  dispatch.texture_format = DXGI_FORMAT_R16G16B16A16_UNORM;
  dispatch.texture_width = kWidth;
  dispatch.texture_height = kHeight;
  dispatch.texels = texels;
  dispatch.dest_texture_format = DXGI_FORMAT_R10G10B10A2_UNORM;
  dispatch.buffer.resize(size_t{kWidth} * kHeight);
  dispatch.linear_sampler = true;
  device.Dispatch(code, dispatch);
  return dispatch.buffer;
}

/** The SPIR-V of a compute shader as the driver compiles it, empty with the reason in log. */
std::vector<u32> CompileGLSL(const std::string& source, std::string& log) {
  static const bool initialized = glslang::InitializeProcess();
  REQUIRE(initialized);
  TBuiltInResource limits = {};
  limits.maxTextureImageUnits = limits.maxCombinedTextureImageUnits = 16;
  limits.maxComputeTextureImageUnits = limits.maxComputeImageUniforms = limits.maxImageUnits = 8;
  limits.maxComputeWorkGroupCountX = limits.maxComputeWorkGroupCountY = 65535;
  limits.maxComputeWorkGroupCountZ = 65535;
  limits.maxComputeWorkGroupSizeX = limits.maxComputeWorkGroupSizeY = 1024;
  limits.maxComputeWorkGroupSizeZ = 64;
  limits.maxDrawBuffers = 8;
  limits.limits.nonInductiveForLoops = limits.limits.whileLoops = limits.limits.doWhileLoops = true;
  limits.limits.generalUniformIndexing = limits.limits.generalVariableIndexing = true;
  limits.limits.generalConstantMatrixVectorIndexing = true;
  glslang::TShader shader(EShLangCompute);
  const char* text = source.c_str();
  shader.setStrings(&text, 1);
  shader.setEnvInput(glslang::EShSourceGlsl, EShLangCompute, glslang::EShClientVulkan, 450);
  shader.setEnvClient(glslang::EShClientVulkan, glslang::EShTargetVulkan_1_0);
  shader.setEnvTarget(glslang::EShTargetSpv, glslang::EShTargetSpv_1_0);
  const auto messages = static_cast<EShMessages>(EShMsgSpvRules | EShMsgVulkanRules);
  std::vector<u32> spirv;
  if (!shader.parse(&limits, 450, false, messages)) {
    log = shader.getInfoLog();
    return spirv;
  }
  glslang::TProgram program;
  program.addShader(&shader);
  if (!program.link(messages)) {
    log = program.getInfoLog();
    return spirv;
  }
  glslang::GlslangToSpv(*program.getIntermediate(EShLangCompute), spirv);
  return spirv;
}

/** The pixels with a channel more than a step of 1023 apart. */
u32 CountDifferent(const std::vector<u32>& a, const std::vector<u32>& b) {
  u32 count = 0;
  for (size_t i = 0; i < a.size(); ++i) {
    bool different = false;
    for (u32 shift : {0u, 10u, 20u}) {
      different |= std::abs(static_cast<i32>((a[i] >> shift) & 0x3FF) -
                            static_cast<i32>((b[i] >> shift) & 0x3FF)) > 1;
    }
    count += different;
  }
  return count;
}

}  // namespace

REX_TEST_CASE("the FXAA shaders of the Vulkan driver compile", "[gpu][fxaa]") {
  for (bool extreme : {false, true}) {
    std::string log;
    const auto spirv = CompileGLSL(rex::gpu::vulkan::GetFXAAComputeShaderGLSL(extreme), log);
    INFO(log);
    CHECK(!spirv.empty());
  }
}

REX_TEST_CASE("the FXAA of the Vulkan driver gives the picture of Direct3D 12's", "[gpu][fxaa]") {
  WARPDevice device;
  if (!device.IsAvailable()) {
    SKIP("no software Direct3D 12 device");
  }
  const std::vector<u8> texels = MakeTexels();
  std::vector<u32> plain;
  for (size_t i = 0; i < texels.size(); i += 8) {
    u16 texel[3];
    std::memcpy(texel, texels.data() + i, sizeof(texel));
    u32 packed = 0;
    for (u32 c = 0; c < 3; ++c) {
      packed |= static_cast<u32>(texel[c] / 65535.0f * 1023.0f + 0.5f) << (10 * c);
    }
    plain.push_back(packed);
  }
  for (bool extreme : {false, true}) {
    const auto reference_code =
        extreme ? std::span(reinterpret_cast<const u8*>(shaders::kFXAAExtremeCS),
                            sizeof(shaders::kFXAAExtremeCS))
                : std::span(reinterpret_cast<const u8*>(shaders::kFXAACS), sizeof(shaders::kFXAACS));
    const std::vector<u8> code = WARPDevice::CompileShader(AsHLSL(extreme), "cs_5_1");
    if (code.empty()) {
      SKIP("no shader compiler");
    }
    const std::vector<u32> reference = Filter(device, reference_code, texels);
    const std::vector<u32> filtered = Filter(device, code, texels);
    CAPTURE(extreme);
    // The picture has work for the filter.
    CHECK(CountDifferent(reference, plain) > kWidth * kHeight / 20);
    // (rounding may tip a pixel with two equally good edges the other way)
    CHECK(CountDifferent(reference, filtered) <= 4);
  }
}
