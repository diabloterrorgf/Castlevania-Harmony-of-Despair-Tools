// OpenHoD online (F7.2): the identities the game sees, derived from the mesh (docs/research/F7_ONLINE.md §3 in the
// HoD Tools repo).
//
// Ported from HarmonyRecomp's src/netplay/netplay.cpp (Wrexxial and contributors, BSD-3-Clause; notice in OPENHOD.md).
// The player's IPv4 there is the member's virtual address here, so the XNADDR, machine id and alias rules are the
// same on every PC without a server. The online XUID comes from the peer id (unique per player, fixed per install),
// so every member can work out every other member's XUID.
//
// No SDK headers: unit-tested natively (src/online/tests/test_lobby.cpp).

#pragma once

#include <cstdint>
#include <string>
#include <string_view>
#include <vector>

#include "../../hod/drawnname.h"  // (CutAt)
#include "../mesh/clean.h"
#include "../mesh/mesh.h"

namespace online::game::identity {

inline uint32_t Mix32(uint32_t x) {
  x ^= x >> 16;
  x *= 0x7feb352d;
  x ^= x >> 15;
  x *= 0x846ca68b;
  x ^= x >> 16;
  return x;
}

inline uint64_t Mix64(uint64_t x) {
  x ^= x >> 30;
  x *= 0xbf58476d1ce4e5b9ull;
  x ^= x >> 27;
  x *= 0x94d049bb133111ebull;
  x ^= x >> 31;
  return x;
}

// Online XUIDs have 0x0009 in the top 16 bits (as Live's); the rest from the peer id, never zero.
inline uint64_t XuidForPeer(mesh::PeerId peer) {
  uint64_t low = Mix64(peer) & 0x0000FFFFFFFFFFFFull;
  return 0x0009000000000000ull | (low ? low : 1);
}

// Machine id from an address (the same on every PC).
inline uint64_t MachineId(uint32_t ip) { return 0xFA00000000000000ull | (uint64_t(Mix32(ip)) << 16) | (ip & 0xFFFF); }

// XNKID bytes <-> u64 (big-endian, as v0.8).
inline uint64_t ReadXnkid(const uint8_t ab[8]) {
  uint64_t v = 0;
  for (int i = 0; i < 8; ++i) v = (v << 8) | ab[i];
  return v;
}
inline void WriteXnkid(uint64_t value, uint8_t ab[8]) {
  for (int i = 7; i >= 0; --i) {
    ab[i] = static_cast<uint8_t>(value);
    value >>= 8;
  }
}

// Gamertag: at most 15 bytes, never empty, never cut inside a character.
inline std::string Gamertag(std::string name) {
  if (name.empty()) name = "Player";
  return mesh::CleanName(hod::drawnname::CutAt(name, 15));
}

// Valid UTF-8 as the game's own strings are, UTF-16BE with an end; and back, without the halves of pairs.
inline std::vector<uint8_t> Utf16Be(std::string_view s) {
  std::vector<uint8_t> out;
  const auto put = [&](uint32_t c) { out.push_back(uint8_t(c >> 8)), out.push_back(uint8_t(c)); };
  for (size_t i = 0; i < s.size();) {
    const uint8_t b = static_cast<uint8_t>(s[i]);
    const size_t n = b < 0x80 ? 1 : b < 0xE0 ? 2 : b < 0xF0 ? 3 : 4;
    if (n > s.size() - i) break;
    uint32_t c = n == 1 ? b : b & (0x7Fu >> n);
    for (size_t k = 1; k < n; ++k) c = c << 6 | (static_cast<uint8_t>(s[i + k]) & 0x3Fu);
    if (c >= 0x10000) put(0xD7C0 + (c >> 10)), put(0xDC00 | (c & 0x3FF));
    else put(c);
    i += n;
  }
  put(0);
  return out;
}
// A name as the game's own calls carry it: each UTF-8 byte in a 16-bit unit of its own, with an end. The game turns names
// from 16-bit text to its 8-bit text and back with code page 0 (sub_82656C30, sub_826563F8), which keeps units below 256 as
// bytes and makes "?" of every other one; the bytes that come out are the UTF-8 its fonts read.
inline std::vector<uint8_t> GameWide(std::string_view s) {
  std::vector<uint8_t> out;
  for (const char c : s) out.push_back(0), out.push_back(static_cast<uint8_t>(c));
  out.insert(out.end(), 2, uint8_t{0});
  return out;
}
inline std::string FromUtf16Be(const std::vector<uint8_t>& w) {
  std::string s;
  for (size_t i = 0; i + 1 < w.size(); i += 2) {
    const uint32_t c = uint32_t(w[i]) << 8 | w[i + 1];
    if (c == 0) break;
    if (c >= 0xD800 && c < 0xE000) continue;
    if (c < 0x80) s += char(c);
    else if (c < 0x800) s += {char(0xC0 | c >> 6), char(0x80 | (c & 63))};
    else s += {char(0xE0 | c >> 12), char(0x80 | (c >> 6 & 63)), char(0x80 | (c & 63))};
  }
  return s;
}

}  // namespace online::game::identity
