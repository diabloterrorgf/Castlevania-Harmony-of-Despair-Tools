/**
 * @file        gpu/xenos/vulkan/fxaa_glsl.h
 * @brief       The presentation FXAA of the Vulkan driver, the same filter as Direct3D 12's.
 *
 * @copyright   Copyright (c) 2026 Tom Clay <tomc@tctechstuff.com>
 *              All rights reserved.
 *
 * @license     BSD 3-Clause License
 *              See LICENSE file in the project root for full license text.
 */

#pragma once

#include <string>

namespace rex::gpu::vulkan {

/**
 * vec3 XeFXAA(vec2 center, vec2 texel): the filtered color of the pixel around the texture
 * coordinates, from xe_fxaa_source, which has the luma in alpha.
 *
 * FXAA 3.11 with the settings of shaders/bytecode/d3d12_5_1/fxaa_cs.h (quality preset 12) and
 * fxaa_extreme_cs.h (39): finds the edge through the pixel, walks along it to both of its ends and
 * moves the pixel's one sample across it. Only what GLSL and HLSL have in common beyond the names
 * of the types and textureLod: a test runs this text on Direct3D 12 against those shaders.
 */
inline std::string GetFXAAFunctionGLSL(bool extreme_quality) {
  std::string source = extreme_quality ? R"(
#define XE_FXAA_EDGE_THRESHOLD 0.063
#define XE_FXAA_EDGE_THRESHOLD_MIN 0.0312
#define XE_FXAA_SUBPIX 1.0
#define XE_FXAA_STEPS 12
float XeFXAAStep(int i) {
  return i < 5 ? 1.0 : (i < 6 ? 1.5 : (i < 10 ? 2.0 : (i < 11 ? 4.0 : 8.0)));
}
)"
                                       : R"(
#define XE_FXAA_EDGE_THRESHOLD 0.166
#define XE_FXAA_EDGE_THRESHOLD_MIN 0.0833
#define XE_FXAA_SUBPIX 0.75
#define XE_FXAA_STEPS 5
float XeFXAAStep(int i) {
  return i < 1 ? 1.0 : (i < 2 ? 1.5 : (i < 3 ? 2.0 : (i < 4 ? 4.0 : 12.0)));
}
)";
  source += R"(
float XeFXAALuma(vec2 uv) {
  return textureLod(xe_fxaa_source, uv, 0.0).a;
}

vec3 XeFXAA(vec2 center, vec2 texel) {
  vec4 source_m = textureLod(xe_fxaa_source, center, 0.0);
  float m = source_m.a;
  float n = XeFXAALuma(center + vec2(0.0, -texel.y));
  float s = XeFXAALuma(center + vec2(0.0, texel.y));
  float w = XeFXAALuma(center + vec2(-texel.x, 0.0));
  float e = XeFXAALuma(center + vec2(texel.x, 0.0));
  float range_max = max(m, max(max(n, s), max(w, e)));
  float range = range_max - min(m, min(min(n, s), min(w, e)));
  if (range < max(XE_FXAA_EDGE_THRESHOLD_MIN, range_max * XE_FXAA_EDGE_THRESHOLD)) {
    return source_m.rgb;
  }
  float nw = XeFXAALuma(center + vec2(-texel.x, -texel.y));
  float ne = XeFXAALuma(center + vec2(texel.x, -texel.y));
  float sw = XeFXAALuma(center + vec2(-texel.x, texel.y));
  float se = XeFXAALuma(center + vec2(texel.x, texel.y));

  // For a pixel brighter or darker than those around it both sums are often the same number, and
  // the rounding decides: the order of the terms is the one of the Direct3D 12 shaders.
  float edge_horizontal =
      2.0 * abs(n + s - 2.0 * m) + abs(ne + se - 2.0 * e) + abs(nw + sw - 2.0 * w);
  float edge_vertical =
      2.0 * abs(w + e - 2.0 * m) + abs(nw + ne - 2.0 * n) + abs(sw + se - 2.0 * s);
  bool horizontal = edge_horizontal >= edge_vertical;

  // How far the pixel is from the average around it: a thin feature gets a blur of its own.
  float average = (2.0 * (n + s + w + e) + nw + ne + sw + se) * (1.0 / 12.0);
  float subpixel = clamp(abs(average - m) / range, 0.0, 1.0);
  subpixel = subpixel * subpixel * (3.0 - 2.0 * subpixel);
  subpixel = subpixel * subpixel * XE_FXAA_SUBPIX;

  // The side of the pixel the edge is on (first: up or left).
  float side_first = horizontal ? n : w;
  float side_second = horizontal ? s : e;
  float gradient_first = abs(side_first - m);
  float gradient_second = abs(side_second - m);
  bool first = gradient_first >= gradient_second;
  float threshold = max(gradient_first, gradient_second) * 0.25;
  float edge_luma = 0.5 * (m + (first ? side_first : side_second));
  bool below = m < edge_luma;
  float across_length = horizontal ? texel.y : texel.x;
  if (first) {
    across_length = -across_length;
  }

  // Both ways along the edge, between its two rows of pixels, until the luma is another one.
  vec2 along = horizontal ? vec2(texel.x, 0.0) : vec2(0.0, texel.y);
  vec2 start = center;
  if (horizontal) {
    start.y += across_length * 0.5;
  } else {
    start.x += across_length * 0.5;
  }
  float distance_n = XeFXAAStep(0);
  float distance_p = XeFXAAStep(0);
  float end_n = XeFXAALuma(start - along * distance_n) - edge_luma;
  float end_p = XeFXAALuma(start + along * distance_p) - edge_luma;
  bool going_n = abs(end_n) < threshold;
  bool going_p = abs(end_p) < threshold;
  for (int i = 1; i < XE_FXAA_STEPS && (going_n || going_p); ++i) {
    if (going_n) {
      distance_n += XeFXAAStep(i);
    }
    if (going_p) {
      distance_p += XeFXAAStep(i);
    }
    // The last step is a guess: nothing is read there.
    if (i + 1 < XE_FXAA_STEPS) {
      if (going_n) {
        end_n = XeFXAALuma(start - along * distance_n) - edge_luma;
        going_n = abs(end_n) < threshold;
      }
      if (going_p) {
        end_p = XeFXAALuma(start + along * distance_p) - edge_luma;
        going_p = abs(end_p) < threshold;
      }
    }
  }

  // Nearer to the nearer end the pixel moves more, up to half a pixel, if the edge bends its way.
  bool bends = (distance_n < distance_p ? end_n < 0.0 : end_p < 0.0) != below;
  float offset =
      bends ? 0.5 - min(distance_n, distance_p) / (distance_n + distance_p) : 0.0;
  offset = max(offset, subpixel) * across_length;
  vec2 moved = center;
  if (horizontal) {
    moved.y += offset;
  } else {
    moved.x += offset;
  }
  return textureLod(xe_fxaa_source, moved, 0.0).rgb;
}
)";
  return source;
}

/** The whole compute shader. */
inline std::string GetFXAAComputeShaderGLSL(bool extreme_quality) {
  return R"(#version 450
layout(local_size_x = 16, local_size_y = 8, local_size_z = 1) in;

layout(push_constant) uniform XeFXAAConstants {
  uvec2 xe_fxaa_size;
  vec2 xe_fxaa_size_inv;
};

layout(set = 0, binding = 0) uniform sampler2D xe_fxaa_source;
layout(set = 1, binding = 0, rgb10_a2) writeonly uniform image2D xe_fxaa_dest;
)" + GetFXAAFunctionGLSL(extreme_quality) +
         R"(
void main() {
  uvec2 pixel = gl_GlobalInvocationID.xy;
  if (any(greaterThanEqual(pixel, xe_fxaa_size))) {
    return;
  }
  vec2 center = (vec2(pixel) + vec2(0.5)) * xe_fxaa_size_inv;
  imageStore(xe_fxaa_dest, ivec2(pixel), vec4(XeFXAA(center, xe_fxaa_size_inv), 1.0));
}
)";
}

}  // namespace rex::gpu::vulkan
