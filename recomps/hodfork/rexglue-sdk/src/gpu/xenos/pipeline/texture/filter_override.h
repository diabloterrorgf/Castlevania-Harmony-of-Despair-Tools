/**
 * @file        gpu/xenos/pipeline/texture/filter_override.h
 * @brief       gpu.texture_filter: which samplers the player's sprite filter choice replaces (no GPU)
 *
 * @copyright   Copyright (c) 2026 Tom Clay <tomc@tctechstuff.com>
 *              All rights reserved.
 *
 * @license     BSD 3-Clause License
 *              See LICENSE file in the project root for full license text.
 */

#pragma once

#include <string_view>

#include <rex/types.h>
#include <rex/xenos/fetch.h>
#include <rex/xenos/format.h>

namespace rex::gpu {

/** gpu.texture_filter: game keeps the title's filters, nearest and bilinear replace them. */
enum class TextureFilterOverride : u8 { kGame, kNearest, kBilinear };

/** @return The override named by text; anything else is kGame. */
constexpr TextureFilterOverride ParseTextureFilterOverride(std::string_view text) {
  if (text == "nearest") {
    return TextureFilterOverride::kNearest;
  }
  if (text == "bilinear") {
    return TextureFilterOverride::kBilinear;
  }
  return TextureFilterOverride::kGame;
}

/**
 * Whether the override reaches a fetch: only loaded art, which is plain 2D (not stacked, 3D or
 * cube), has one mip level, a colour format (no depth, no EDRAM resolve format) and is not in
 * memory a resolve wrote (a copy of rendered pixels the title reads back for post effects).
 *
 * @param has_mips True when the fetch uses more than one mip level.
 * @param resolved True when the base page was written by a resolve.
 */
constexpr bool TextureFilterOverrideApplies(xenos::DataDimension dimension, bool stacked,
                                            xenos::TextureFormat format, bool has_mips,
                                            bool resolved) {
  if (dimension != xenos::DataDimension::k2DOrStacked || stacked || has_mips || resolved) {
    return false;
  }
  switch (format) {
    case xenos::TextureFormat::k_24_8:
    case xenos::TextureFormat::k_24_8_FLOAT:
    case xenos::TextureFormat::k_16_16_EDRAM:
    case xenos::TextureFormat::k_16_16_16_16_EDRAM:
    case xenos::TextureFormat::k_8_8_8_8_GAMMA_EDRAM:
    case xenos::TextureFormat::k_2_10_10_10_FLOAT_EDRAM:
      return false;
    default:
      return true;
  }
}

/** The min and mag filters a sampler gets after the override. */
struct TextureFilterChoice {
  bool mag_linear;
  bool min_linear;
  bool overridden; /**< True when the override replaced the title's filters (anisotropy off). */
};

/**
 * @return The title's mag/min filters, or both nearest or both linear when the override applies.
 */
constexpr TextureFilterChoice ChooseTextureFilter(TextureFilterOverride override_mode,
                                                  bool applies, bool mag_linear,
                                                  bool min_linear) {
  if (override_mode == TextureFilterOverride::kGame || !applies) {
    return {mag_linear, min_linear, false};
  }
  const bool linear = override_mode == TextureFilterOverride::kBilinear;
  return {linear, linear, true};
}

}  // namespace rex::gpu
