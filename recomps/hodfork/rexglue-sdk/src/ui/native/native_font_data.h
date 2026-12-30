/**
 * @file        ui/native/native_font_data.h
 * @brief       The native overlay's embedded face: Roboto Medium (Apache License 2.0,
 *              thirdparty/fonts/README.md)
 */

#pragma once

#include <span>

#include <rex/types.h>

namespace rex::ui::native {

std::span<const u8> EmbeddedFontData();

}  // namespace rex::ui::native
