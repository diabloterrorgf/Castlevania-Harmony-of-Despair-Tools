// OpenHoD online: text another PC sent (a player's name, a refusal), made fit to show: in notices, the log, the Mod Loader's
// pipe and the game. Pure; unit-tested by src/online/tests/test_mesh.cpp.
#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <string_view>

namespace online::mesh {

constexpr size_t kMaxNameChars = 32;    // a player's name (as Steam's own limit)
constexpr size_t kMaxReasonChars = 1000;  // a refusal (it can name both PCs' DLC)

// Whether a character may be shown: no control characters (a line break would make a second log line), none that turn the
// direction of the text around it, none that can't be seen.
constexpr bool Shows(uint32_t c) {
  if (c < 0x20 || (c >= 0x7F && c < 0xA0)) return false;
  if (c == 0xAD || c == 0x61C || c == 0x115F || c == 0x1160 || c == 0x180E || c == 0x3164 || c == 0xFFA0) return false;
  if (c == 0x200B || c == 0x200E || c == 0x200F || c == 0xFEFF || (c >= 0x2028 && c <= 0x202E) || (c >= 0x2060 && c <= 0x206F))
    return false;
  return c < 0xFFFE || c > 0xFFFF;
}

// A joiner or a variation selector: belongs to the characters around it, and shows nothing alone.
constexpr bool Joins(uint32_t c) { return c == 0x200C || c == 0x200D || (c >= 0xFE00 && c <= 0xFE0F); }

// `s` as valid UTF-8 of at most `max_chars` characters: what isn't UTF-8 or doesn't show is left out, and so are spaces at
// both ends. Empty when nothing of it would be seen.
inline std::string CleanText(std::string_view s, size_t max_chars) {
  std::string out;
  size_t chars = 0;
  bool seen = false;
  for (size_t i = 0; i < s.size() && chars < max_chars;) {
    const auto at = [&](size_t k) { return static_cast<uint8_t>(s[k]); };
    const uint8_t b = at(i);
    const size_t n = b < 0x80 ? 1 : b >= 0xC2 && b < 0xE0 ? 2 : b >= 0xE0 && b < 0xF0 ? 3 : b >= 0xF0 && b < 0xF5 ? 4 : 0;
    uint32_t c = n == 1 ? b : n ? b & (0x7Fu >> n) : 0;
    bool good = n != 0 && n <= s.size() - i;
    for (size_t k = 1; good && k < n; ++k) {
      good = (at(i + k) & 0xC0) == 0x80;
      c = c << 6 | (at(i + k) & 0x3Fu);
    }
    if (good && ((n == 3 && c < 0x800) || (n == 4 && (c < 0x10000 || c > 0x10FFFF)) || (c >= 0xD800 && c < 0xE000))) good = false;
    if (!good) {
      ++i;
      continue;
    }
    if (Shows(c) && !(c == ' ' && out.empty())) {
      out.append(s.substr(i, n));
      ++chars;
      seen = seen || !(Joins(c) || c == ' ' || c == 0xA0 || c == 0x3000);
    }
    i += n;
  }
  if (!seen) return {};
  while (!out.empty() && out.back() == ' ') out.pop_back();
  return out;
}

// A player's name; never empty.
inline std::string CleanName(std::string_view s) {
  std::string out = CleanText(s, kMaxNameChars);
  return out.empty() ? std::string("Player") : out;
}

}  // namespace online::mesh
