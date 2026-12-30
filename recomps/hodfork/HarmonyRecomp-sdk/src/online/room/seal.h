// OpenHoD online: the cryptography of a code room (docs/research/OPENHOD_ROOM_CODE_INTERFACE.md §5 in the HoD Tools repo), as
// door.h needs it. seal_monocypher.cpp has it, over Monocypher; nothing else in the game touches that library.
// H is BLAKE2b with 32 bytes of output.
#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <random>
#include <string_view>

#include "base64.h"

namespace online::room::seal {

using Key = std::array<uint8_t, 32>;  // a key, a hash, a scalar or a point

Key Hash(const Bytes& text);
Key KeyedHash(const Key& key, const Bytes& text);
Key PointOf(const Key& hash);  // Elligator 2: a point of Curve25519
bool Exchange(const Key& scalar, const Key& point, Key* out);  // X25519; false: the result is all zero
// XChaCha20-Poly1305: nonce (24 random bytes) | what was sealed | tag (16). `beside` is authenticated with it, not in it.
Bytes Seal(const Key& key, const Bytes& beside, const Bytes& plain);
bool Unseal(const Key& key, const Bytes& beside, const uint8_t* sealed, size_t size, Bytes* plain);

constexpr size_t kSealExtra = 24 + 16;

// From the system's random numbers (std::random_device: RtlGenRandom, getrandom or /dev/urandom).
inline void Random(uint8_t* out, size_t size) {
  std::random_device rd;
  for (size_t i = 0; i < size; ++i) out[i] = static_cast<uint8_t>(rd());
}
inline Key RandomKey() {
  Key k;
  Random(k.data(), k.size());
  return k;
}

// Without a hint in its time where they differ.
inline bool Same(const uint8_t* a, const uint8_t* b, size_t size) {
  volatile uint8_t d = 0;
  for (size_t i = 0; i < size; ++i) d = d | (a[i] ^ b[i]);
  return d == 0;
}

inline void Add(Bytes* to, std::string_view s) { to->insert(to->end(), s.begin(), s.end()); }
inline void Add(Bytes* to, const Key& k) { to->insert(to->end(), k.begin(), k.end()); }
inline void AddU16(Bytes* to, uint16_t v) { to->push_back(static_cast<uint8_t>(v)), to->push_back(static_cast<uint8_t>(v >> 8)); }
inline void AddU64(Bytes* to, uint64_t v) { for (int i = 0; i < 8; ++i) to->push_back(static_cast<uint8_t>(v >> 8 * i)); }

}  // namespace online::room::seal
