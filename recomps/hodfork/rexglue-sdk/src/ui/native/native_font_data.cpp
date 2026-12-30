#include "ui/native/native_font_data.h"

namespace rex::ui::native {

namespace {

#if defined(__clang__)
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wc23-extensions"
#endif
// Relative to this file: thirdparty/fonts/Roboto-Medium.ttf.
constexpr unsigned char kRobotoMedium[] = {
#embed "../../../thirdparty/fonts/Roboto-Medium.ttf"
};
#if defined(__clang__)
#pragma clang diagnostic pop
#endif

}  // namespace

std::span<const u8> EmbeddedFontData() {
  return {reinterpret_cast<const u8*>(kRobotoMedium), sizeof(kRobotoMedium)};
}

}  // namespace rex::ui::native
