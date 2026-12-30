/**
 * @file        ui/native/native_text.h
 * @brief       UTF-8 helpers of the native overlay (OpenHoD fork, F8a)
 */

#pragma once

#include <string>
#include <string_view>

namespace rex::ui::native {

/** Decodes UTF-8. A malformed sequence becomes U+FFFD and decoding goes on after its first byte. */
std::u32string DecodeUtf8(std::string_view text);

/** Encodes code points as UTF-8. Surrogates and values past U+10FFFF become U+FFFD. */
std::string EncodeUtf8(std::u32string_view text);

}  // namespace rex::ui::native
