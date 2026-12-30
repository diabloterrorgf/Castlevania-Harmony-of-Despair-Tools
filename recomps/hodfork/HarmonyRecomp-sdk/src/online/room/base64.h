// OpenHoD online: base64 for the room server's messages (RFC 4648, with padding; anything else is refused).
#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <string>
#include <string_view>
#include <vector>

namespace online::room {

using Bytes = std::vector<uint8_t>;

inline constexpr std::string_view kBase64Signs = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";

inline std::string ToBase64(const Bytes& in) {
  std::string out;
  out.reserve((in.size() + 2) / 3 * 4);
  for (size_t i = 0; i < in.size(); i += 3) {
    const size_t n = in.size() - i < 3 ? in.size() - i : 3;
    const uint32_t v = uint32_t{in[i]} << 16 | (n > 1 ? uint32_t{in[i + 1]} << 8 : 0) | (n > 2 ? in[i + 2] : 0);
    out += kBase64Signs[v >> 18];
    out += kBase64Signs[v >> 12 & 63];
    out += n > 1 ? kBase64Signs[v >> 6 & 63] : '=';
    out += n > 2 ? kBase64Signs[v & 63] : '=';
  }
  return out;
}

inline bool FromBase64(std::string_view in, Bytes* out) {
  out->clear();
  if (in.size() % 4) return false;
  size_t pad = 0;
  while (pad < 2 && pad < in.size() && in[in.size() - 1 - pad] == '=') ++pad;
  uint32_t v = 0;
  for (size_t i = 0; i < in.size(); ++i) {
    const size_t at = i >= in.size() - pad ? 0 : kBase64Signs.find(in[i]);
    if (at == std::string_view::npos) return false;
    v = v << 6 | static_cast<uint32_t>(at);
    if (i % 4 == 3) {
      out->push_back(static_cast<uint8_t>(v >> 16));
      out->push_back(static_cast<uint8_t>(v >> 8));
      out->push_back(static_cast<uint8_t>(v));
      v = 0;
    }
  }
  for (size_t i = 0; i < pad; ++i) {
    if (out->back() != 0) return false;  // (bits nobody would write)
    out->pop_back();
  }
  return true;
}

}  // namespace online::room
