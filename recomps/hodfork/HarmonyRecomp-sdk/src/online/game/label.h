// OpenHoD online: the name of a level, a character or an item as another PC tells it (chsync.h, idsync.h). It comes from the
// network and is only shown: in a notice, and the level's in the lobby.
//
// Header only, no SDK or game headers.
#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <string_view>

namespace online::game {

constexpr size_t kMaxLabel = 60;  // bytes; a longer name is cut before a letter

// The letters of `s` that may be shown, kMaxLabel bytes at most: broken UTF-8, control characters and those that turn the
// writing direction are left out, line breaks are spaces, and none are at its ends.
inline std::string CleanLabel(std::string_view s) {
  std::string out;
  for (size_t i = 0; i < s.size();) {
    const uint8_t c = static_cast<uint8_t>(s[i]);
    const size_t n = c < 0x80 ? 1 : c >= 0xC2 && c < 0xE0 ? 2 : c >= 0xE0 && c < 0xF0 ? 3 : c >= 0xF0 && c < 0xF5 ? 4 : 0;
    if (!n || i + n > s.size()) {
      ++i;
      continue;
    }
    uint32_t code = n == 1 ? c : c & (0x7Fu >> n);
    bool good = true;
    for (size_t k = 1; k < n; ++k) {
      const uint8_t d = static_cast<uint8_t>(s[i + k]);
      good = good && (d & 0xC0) == 0x80;
      code = code << 6 | (d & 0x3F);
    }
    good = good && !(n == 3 && code < 0x800) && !(n == 4 && (code < 0x10000 || code > 0x10FFFF)) && !(code >= 0xD800 && code < 0xE000);
    if (!good) {
      ++i;
      continue;
    }
    const bool blank = code == ' ' || code == '\t' || code == '\n' || code == '\r';
    const bool hidden = code < 0x20 || (code >= 0x7F && code < 0xA0) || (code >= 0x200B && code <= 0x200F) ||
                        (code >= 0x2028 && code <= 0x202E) || (code >= 0x2060 && code <= 0x206F) || code == 0xFEFF;
    if (blank ? !out.empty() && out.back() != ' ' : !hidden) {
      if (out.size() + (blank ? 1 : n) > kMaxLabel) break;
      out += blank ? std::string_view(" ") : s.substr(i, n);
    }
    i += n;
  }
  while (!out.empty() && out.back() == ' ') out.pop_back();
  return out;
}

}  // namespace online::game
