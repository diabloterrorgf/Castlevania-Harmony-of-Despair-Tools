// OpenHoD online: a stand-in for room/seal.h in the tests of what stands on it. The rules hold (both sides reach the same key, a
// changed byte is noticed, another key opens nothing), but it is NOT SECURE and never goes into the game.
// In one file of a test only (the functions are not inline: door.cpp is linked against them).
#pragma once

#include "../../hod/ports/sha256.h"
#include "../room/seal.h"

namespace online::room::seal {
namespace fake {
constexpr uint64_t kPrime = (1ull << 61) - 1;
inline uint64_t Times(uint64_t a, uint64_t b) {
  uint64_t out = 0;
  for (; b; b >>= 1, a = (a << 1) % kPrime)
    if (b & 1) out = (out + a) % kPrime;
  return out;
}
inline uint64_t Read(const Key& k) {
  uint64_t v = 0;
  for (int i = 0; i < 8; ++i) v |= static_cast<uint64_t>(k[i]) << 8 * i;
  return v;
}
inline Key Write(uint64_t v) {
  Key k{};
  for (int i = 0; i < 8; ++i) k[i] = static_cast<uint8_t>(v >> 8 * i);
  return k;
}
inline Key Sha(const Bytes& b) {
  const std::string hex = hod::saverecord::Sha256Hex(b.data(), b.size());
  Key k{};
  const auto digit = [](char c) { return static_cast<uint8_t>(c <= '9' ? c - '0' : c - 'a' + 10); };
  for (size_t i = 0; i < k.size(); ++i) k[i] = static_cast<uint8_t>(digit(hex[2 * i]) << 4 | digit(hex[2 * i + 1]));
  return k;
}
inline void Mask(const Key& key, const Bytes& nonce, Bytes* text) {
  Key k{};
  for (size_t i = 0; i < text->size(); ++i) {
    if (i % 32 == 0) {
      Bytes b = nonce;
      Add(&b, key);
      AddU64(&b, i);
      k = Sha(b);
    }
    (*text)[i] ^= k[i % 32];
  }
}
inline Key Tag(const Key& key, const Bytes& beside, const Bytes& rest) {
  Bytes b{'T'};
  Add(&b, key);
  AddU64(&b, beside.size());
  b.insert(b.end(), beside.begin(), beside.end());
  b.insert(b.end(), rest.begin(), rest.end());
  return Sha(b);
}
}  // namespace fake

Key Hash(const Bytes& text) { return fake::Sha(text); }
Key KeyedHash(const Key& key, const Bytes& text) {
  Bytes b{'K'};
  Add(&b, key);
  b.insert(b.end(), text.begin(), text.end());
  return fake::Sha(b);
}
Key PointOf(const Key& hash) { return fake::Write(fake::Read(hash) % (fake::kPrime - 2) + 2); }
bool Exchange(const Key& scalar, const Key& point, Key* out) {
  uint64_t base = fake::Read(point) % fake::kPrime, e = fake::Read(scalar) | 1, r = 1;
  for (; e; e >>= 1, base = fake::Times(base, base))
    if (e & 1) r = fake::Times(r, base);
  *out = fake::Write(r);
  return r != 0;
}
Bytes Seal(const Key& key, const Bytes& beside, const Bytes& plain) {
  Bytes out(24);
  Random(out.data(), out.size());
  Bytes text = plain;
  fake::Mask(key, out, &text);
  out.insert(out.end(), text.begin(), text.end());
  const Key tag = fake::Tag(key, beside, out);
  out.insert(out.end(), tag.begin(), tag.begin() + 16);
  return out;
}
bool Unseal(const Key& key, const Bytes& beside, const uint8_t* sealed, size_t size, Bytes* plain) {
  if (size < kSealExtra) return false;
  const Bytes rest(sealed, sealed + size - 16);
  const Key tag = fake::Tag(key, beside, rest);
  if (!Same(tag.data(), sealed + size - 16, 16)) return false;
  plain->assign(rest.begin() + 24, rest.end());
  fake::Mask(key, Bytes(rest.begin(), rest.begin() + 24), plain);
  return true;
}

}  // namespace online::room::seal
