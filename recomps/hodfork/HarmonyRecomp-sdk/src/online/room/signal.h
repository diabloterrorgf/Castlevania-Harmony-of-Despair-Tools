// OpenHoD online: who a connection message of the network library says it is from and for (CMsgSteamNetworkingP2PRendezvous,
// steamnetworkingsockets_messages.proto). The library believes any name, so the door compares them with who really sent it.
#pragma once

#include <cstddef>
#include <cstdint>
#include <string>

#include "base64.h"

namespace online::room {

inline std::string IdentityOf(uint16_t member) { return "m" + std::to_string(member); }  // (SteamNetworkingIdentity::SetGenericString)

// False: not such a message, or a name stands in it twice (readers differ in which one counts).
inline bool SignalNames(const Bytes& m, std::string* from, std::string* to) {
  from->clear();
  to->clear();
  size_t at = 0;
  const auto varint = [&](uint64_t* v) {
    *v = 0;
    for (int shift = 0; shift < 64; shift += 7) {
      if (at >= m.size()) return false;
      const uint8_t b = m[at++];
      *v |= static_cast<uint64_t>(b & 0x7F) << shift;
      if (!(b & 0x80)) return true;
    }
    return false;
  };
  while (at < m.size()) {
    uint64_t tag = 0, n = 0;
    // (the library reads a tag as 32 bits and cuts off the rest: a longer one is another field to it than to us)
    if (!varint(&tag) || tag > 0xFFFFFFFFu) return false;
    const uint64_t field = tag >> 3;
    if ((field == 8 || field == 10) && (tag & 7) != 2) return false;
    switch (tag & 7) {
      case 0:
        if (!varint(&n)) return false;
        break;
      case 1: n = 8; if (m.size() - at < n) return false; at += n; break;
      case 5: n = 4; if (m.size() - at < n) return false; at += n; break;
      case 2: {
        if (!varint(&n) || n > m.size() - at) return false;
        if (field == 8 || field == 10) {
          std::string* name = field == 8 ? from : to;
          if (!name->empty() || n == 0) return false;
          name->assign(m.begin() + static_cast<std::ptrdiff_t>(at), m.begin() + static_cast<std::ptrdiff_t>(at + n));
        }
        at += static_cast<size_t>(n);
        break;
      }
      default:
        return false;  // (groups: the library's messages have none)
    }
  }
  return true;
}

// Whether the library may get it: from exactly the member who sent it, for exactly us.
inline bool SignalIsHonest(const Bytes& m, uint16_t from, uint16_t self) {
  std::string f, t;
  return SignalNames(m, &f, &t) && f == "str:" + IdentityOf(from) && t == "str:" + IdentityOf(self);
}

}  // namespace online::room
