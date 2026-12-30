/**
 * @file        tests/unit/gpu/texture_filter_override_test.cpp
 *
 * @copyright   Copyright (c) 2026 Tom Clay <tomc@tctechstuff.com>
 *              All rights reserved.
 *
 * @license     BSD 3-Clause License
 *              See LICENSE file in the project root for full license text.
 */

#include "rex_test.h"

#include "gpu/xenos/pipeline/texture/filter_override.h"

using namespace rex::gpu;
using rex::xenos::DataDimension;
using rex::xenos::TextureFormat;

REX_TEST_CASE("gpu.texture_filter names parse, anything else keeps the game's filter",
              "[gpu][texture_filter]") {
  CHECK(ParseTextureFilterOverride("game") == TextureFilterOverride::kGame);
  CHECK(ParseTextureFilterOverride("nearest") == TextureFilterOverride::kNearest);
  CHECK(ParseTextureFilterOverride("bilinear") == TextureFilterOverride::kBilinear);
  CHECK(ParseTextureFilterOverride("") == TextureFilterOverride::kGame);
  CHECK(ParseTextureFilterOverride("Nearest") == TextureFilterOverride::kGame);
}

REX_TEST_CASE("The sprite filter reaches only plain 2D single-mip colour art",
              "[gpu][texture_filter]") {
  constexpr auto k2D = DataDimension::k2DOrStacked;
  // Sprite sheets, tiles and UI atlases.
  CHECK(TextureFilterOverrideApplies(k2D, false, TextureFormat::k_8_8_8_8, false, false));
  CHECK(TextureFilterOverrideApplies(k2D, false, TextureFormat::k_DXT4_5, false, false));
  CHECK(TextureFilterOverrideApplies(k2D, false, TextureFormat::k_4_4_4_4, false, false));
  // Lookup, volume and cube textures, stacks and mipped textures keep the title's filter.
  CHECK_FALSE(TextureFilterOverrideApplies(DataDimension::k1D, false, TextureFormat::k_8_8_8_8,
                                           false, false));
  CHECK_FALSE(TextureFilterOverrideApplies(DataDimension::k3D, false, TextureFormat::k_8_8_8_8,
                                           false, false));
  CHECK_FALSE(TextureFilterOverrideApplies(DataDimension::kCube, false, TextureFormat::k_8_8_8_8,
                                           false, false));
  CHECK_FALSE(TextureFilterOverrideApplies(k2D, true, TextureFormat::k_8_8_8_8, false, false));
  CHECK_FALSE(TextureFilterOverrideApplies(k2D, false, TextureFormat::k_8_8_8_8, true, false));
  // Depth and EDRAM resolve formats, and memory a resolve wrote.
  CHECK_FALSE(TextureFilterOverrideApplies(k2D, false, TextureFormat::k_24_8, false, false));
  CHECK_FALSE(TextureFilterOverrideApplies(k2D, false, TextureFormat::k_24_8_FLOAT, false, false));
  CHECK_FALSE(TextureFilterOverrideApplies(k2D, false, TextureFormat::k_16_16_EDRAM, false, false));
  CHECK_FALSE(
      TextureFilterOverrideApplies(k2D, false, TextureFormat::k_16_16_16_16_EDRAM, false, false));
  CHECK_FALSE(
      TextureFilterOverrideApplies(k2D, false, TextureFormat::k_8_8_8_8_GAMMA_EDRAM, false, false));
  CHECK_FALSE(TextureFilterOverrideApplies(k2D, false, TextureFormat::k_2_10_10_10_FLOAT_EDRAM, false,
                                           false));
  CHECK_FALSE(TextureFilterOverrideApplies(k2D, false, TextureFormat::k_8_8_8_8, false, true));
}

REX_TEST_CASE("The sprite filter replaces min and mag only where it applies",
              "[gpu][texture_filter]") {
  // game: the title's filters, whatever they are.
  auto c = ChooseTextureFilter(TextureFilterOverride::kGame, true, true, false);
  CHECK(c.mag_linear);
  CHECK_FALSE(c.min_linear);
  CHECK_FALSE(c.overridden);
  // nearest / bilinear set both.
  c = ChooseTextureFilter(TextureFilterOverride::kNearest, true, true, true);
  CHECK_FALSE(c.mag_linear);
  CHECK_FALSE(c.min_linear);
  CHECK(c.overridden);
  c = ChooseTextureFilter(TextureFilterOverride::kBilinear, true, false, false);
  CHECK(c.mag_linear);
  CHECK(c.min_linear);
  CHECK(c.overridden);
  // Out of scope: untouched.
  c = ChooseTextureFilter(TextureFilterOverride::kNearest, false, true, true);
  CHECK(c.mag_linear);
  CHECK(c.min_linear);
  CHECK_FALSE(c.overridden);
}
