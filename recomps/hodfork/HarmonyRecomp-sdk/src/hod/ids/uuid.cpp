// OpenHoD: UUIDs (uuid.h). A small SHA-1 of our own: v5 is the only user, so no new dependency.
#include "uuid.h"

namespace hod::ids {

namespace {

int Hex(char c) {
  if (c >= '0' && c <= '9') return c - '0';
  if (c >= 'a' && c <= 'f') return c - 'a' + 10;
  if (c >= 'A' && c <= 'F') return c - 'A' + 10;
  return -1;
}

inline uint32_t Rol(uint32_t x, int n) { return (x << n) | (x >> (32 - n)); }

void Sha1Block(uint32_t h[5], const uint8_t* p) {
  uint32_t w[80];
  for (int i = 0; i < 16; ++i)
    w[i] = uint32_t(p[4 * i]) << 24 | uint32_t(p[4 * i + 1]) << 16 | uint32_t(p[4 * i + 2]) << 8 | p[4 * i + 3];
  for (int i = 16; i < 80; ++i) w[i] = Rol(w[i - 3] ^ w[i - 8] ^ w[i - 14] ^ w[i - 16], 1);
  uint32_t a = h[0], b = h[1], c = h[2], d = h[3], e = h[4];
  for (int i = 0; i < 80; ++i) {
    uint32_t f, k;
    if (i < 20) {
      f = (b & c) | (~b & d);
      k = 0x5A827999;
    } else if (i < 40) {
      f = b ^ c ^ d;
      k = 0x6ED9EBA1;
    } else if (i < 60) {
      f = (b & c) | (b & d) | (c & d);
      k = 0x8F1BBCDC;
    } else {
      f = b ^ c ^ d;
      k = 0xCA62C1D6;
    }
    const uint32_t t = Rol(a, 5) + f + e + k + w[i];
    e = d;
    d = c;
    c = Rol(b, 30);
    b = a;
    a = t;
  }
  h[0] += a;
  h[1] += b;
  h[2] += c;
  h[3] += d;
  h[4] += e;
}

constexpr const char* kWords[kKindCount] = {"enemy", "item", "chapter", "character", "package", "cloneclass"};

}  // namespace

bool Parse(std::string_view s, Uuid* out) {
  Uuid u;
  int n = 0;
  if (s.size() == 36) {
    for (size_t i = 0; i < 36; ++i) {
      if (i == 8 || i == 13 || i == 18 || i == 23) {
        if (s[i] != '-') return false;
        continue;
      }
      const int v = Hex(s[i]);
      if (v < 0) return false;
      u.b[n / 2] = static_cast<uint8_t>(u.b[n / 2] << 4 | v);
      ++n;
    }
  } else if (s.size() == 32) {
    for (char c : s) {
      const int v = Hex(c);
      if (v < 0) return false;
      u.b[n / 2] = static_cast<uint8_t>(u.b[n / 2] << 4 | v);
      ++n;
    }
  } else {
    return false;
  }
  if (out) *out = u;
  return true;
}

std::string Format(const Uuid& u) {
  static const char* d = "0123456789abcdef";
  std::string s;
  s.reserve(36);
  for (int i = 0; i < 16; ++i) {
    if (i == 4 || i == 6 || i == 8 || i == 10) s += '-';
    s += d[u.b[i] >> 4];
    s += d[u.b[i] & 15];
  }
  return s;
}

void Sha1(const void* data, size_t n, uint8_t out[20]) {
  uint32_t h[5] = {0x67452301, 0xEFCDAB89, 0x98BADCFE, 0x10325476, 0xC3D2E1F0};
  const auto* p = static_cast<const uint8_t*>(data);
  size_t left = n;
  while (left >= 64) {
    Sha1Block(h, p);
    p += 64;
    left -= 64;
  }
  uint8_t tail[128] = {};
  std::memcpy(tail, p, left);
  tail[left] = 0x80;
  const size_t len = left + 1 + 8 <= 64 ? 64 : 128;
  const uint64_t bits = uint64_t(n) * 8;
  for (int i = 0; i < 8; ++i) tail[len - 1 - i] = static_cast<uint8_t>(bits >> (8 * i));
  Sha1Block(h, tail);
  if (len == 128) Sha1Block(h, tail + 64);
  for (int i = 0; i < 5; ++i) {
    out[4 * i] = static_cast<uint8_t>(h[i] >> 24);
    out[4 * i + 1] = static_cast<uint8_t>(h[i] >> 16);
    out[4 * i + 2] = static_cast<uint8_t>(h[i] >> 8);
    out[4 * i + 3] = static_cast<uint8_t>(h[i]);
  }
}

Uuid V5(const Uuid& ns, std::string_view name) {
  std::string buf(reinterpret_cast<const char*>(ns.b), 16);
  buf.append(name.data(), name.size());
  uint8_t d[20];
  Sha1(buf.data(), buf.size(), d);
  Uuid u;
  std::memcpy(u.b, d, 16);
  u.b[6] = static_cast<uint8_t>((u.b[6] & 0x0F) | 0x50);  // version 5
  u.b[8] = static_cast<uint8_t>((u.b[8] & 0x3F) | 0x80);  // RFC 4122 variant
  return u;
}

const char* KindWord(Kind k) {
  const int i = static_cast<int>(k);
  return i >= 0 && i < kKindCount ? kWords[i] : "?";
}

bool KindFromWord(std::string_view w, Kind* out) {
  for (int i = 0; i < kKindCount; ++i) {
    if (w == kWords[i]) {
      if (out) *out = static_cast<Kind>(i);
      return true;
    }
  }
  return false;
}

Uuid OfficialUuid(Kind k, uint32_t number) {
  return V5(kNsHod, std::string("official/") + KindWord(k) + "/" + std::to_string(number));
}

}  // namespace hod::ids
