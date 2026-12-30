// OpenHoD online: HOD_TEST_GATEWAY=127.x.x.x:port, a stand-in router on this PC for tests and kits. The port is then asked for there, by
// PCP and NAT-PMP only, and the real router hears nothing. With anything else in the variable nobody is asked at all.
#pragma once

#include <cstdint>
#include <string>

namespace online::game {

inline bool ParseTestGateway(const std::string& text, uint32_t* ip = nullptr, uint16_t* port = nullptr) {
  uint32_t part[5] = {};
  size_t at = 0;
  for (int i = 0; i < 5; ++i) {
    const size_t from = at;
    while (at < text.size() && text[at] >= '0' && text[at] <= '9' && at - from < 5) part[i] = part[i] * 10 + static_cast<uint32_t>(text[at++] - '0');
    if (at == from || part[i] > (i < 4 ? 255u : 65535u)) return false;
    if (i < 4 && (at >= text.size() || text[at++] != (i < 3 ? '.' : ':'))) return false;
  }
  if (at != text.size() || part[0] != 127 || part[4] == 0) return false;
  if (ip) *ip = part[0] << 24 | part[1] << 16 | part[2] << 8 | part[3];
  if (port) *port = static_cast<uint16_t>(part[4]);
  return true;
}

// Who is asked with this in the variable. A mistyped one never leads to the real router.
enum class Asked : uint8_t { kRouter, kStandIn, kNobody };
inline Asked WhoIsAsked(const std::string& text) {
  return text.empty() ? Asked::kRouter : ParseTestGateway(text) ? Asked::kStandIn : Asked::kNobody;
}

}  // namespace online::game
