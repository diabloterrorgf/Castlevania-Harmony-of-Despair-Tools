// openhod: positions on the wire (OPENHOD_LIMITS.md N1-N3).
//
// The stock game packs an online position as two u16 tenths of a pixel in one 32-bit word (sub_8243F648: x in the
// high half, y in the low half) and every receiver unpacks it inline (u16, times 0.1f). A coordinate of 6553.6 px
// (409.6 cells of 16 px) or more arrives as `v mod 6553.6`. The fork's senders and receivers instead carry each axis
// as an s32 count of tenths: the same 0.1 px steps and the same rounding as stock, so every value stock can send
// decodes to the same float, and the range is +-214,748,364 px, which no level reaches.
//
// This header is the one place the width lives. Every ported sender writes a position with Store() and every ported
// receiver reads it with Load(); Pack16() and the Unpack16*() functions are the stock forms (bit-exact with the
// generated sub_8243F648 and the receivers' inline unpack), kept for tests and for module code that still speaks
// 16 bits. A wire position takes kWireSize bytes, big-endian, in guest memory.
//
// Changing the wire format bumps online::mesh::kProtocolVersion: fork peers of another version, and stock peers,
// are refused at admission (F7_ONLINE.md §5).
#pragma once

#include <cmath>
#include <cstdint>
#include <cstring>

namespace hod::net {

// The scale both ends use: stock multiplies by the vector constant 10.0f (0x821F89D0, vmulfp) and decodes with
// times 0.1f (0x821037D8, fmuls).
inline constexpr float kToTenths = 10.0f;
inline constexpr float kFromTenths = 0.1f;

// Bytes of one position on the wire (two s32 tenths, x first).
inline constexpr uint32_t kWireSize = 8;

// One coordinate in tenths, as stock computes it before masking: the f32 product v * 10.0f truncated toward zero
// (fctidz). Out of the s32 range (and NaN) it saturates (NaN gives 0), where fctidz would give
// 0x8000000000000000 / 0x7FFFFFFFFFFFFFFF and stock keeps only the low 16 bits: no level gets near it.
inline int32_t ToTenths(float v) {
  const float t = v * kToTenths;
  if (std::isnan(t)) return 0;
  if (t >= 2147483647.0f) return INT32_MAX;
  if (t <= -2147483648.0f) return INT32_MIN;
  return static_cast<int32_t>(t);  // (truncates toward zero, as fctidz)
}

// One coordinate back to pixels, as every stock receiver does it: fcfid (exact for 32-bit values), frsp, fmuls 0.1f.
inline float FromTenths(int32_t t) { return static_cast<float>(t) * kFromTenths; }

struct NetPos {
  int32_t x10 = 0;
  int32_t y10 = 0;

  static NetPos Encode(float x, float y) { return NetPos{ToTenths(x), ToTenths(y)}; }
  float X() const { return FromTenths(x10); }
  float Y() const { return FromTenths(y10); }
  bool operator==(const NetPos&) const = default;
};

// ---- wire form: two big-endian s32, x first, at p (guest memory: the payload bytes as the game sends them)
inline void StoreS32(uint8_t* p, int32_t v) {
  const uint32_t u = static_cast<uint32_t>(v);
  p[0] = uint8_t(u >> 24);
  p[1] = uint8_t(u >> 16);
  p[2] = uint8_t(u >> 8);
  p[3] = uint8_t(u);
}
inline int32_t LoadS32(const uint8_t* p) {
  return static_cast<int32_t>(uint32_t(p[0]) << 24 | uint32_t(p[1]) << 16 | uint32_t(p[2]) << 8 | uint32_t(p[3]));
}
inline void Store(uint8_t* p, NetPos v) {
  StoreS32(p, v.x10);
  StoreS32(p + 4, v.y10);
}
inline NetPos Load(const uint8_t* p) { return NetPos{LoadS32(p), LoadS32(p + 4)}; }

// ---- the stock 16-bit forms
// fctidz as stock uses it: the f32 product truncated to a 64-bit integer (saturating; NaN gives INT64_MIN).
inline int64_t ToTenths64(float v) {
  const float t = v * kToTenths;
  if (std::isnan(t) || t <= -9223372036854775808.0f) return INT64_MIN;
  if (t >= 9223372036854775808.0f) return INT64_MAX;
  return static_cast<int64_t>(t);
}
// sub_8243F648: (x tenths & 0xFFFF) << 16 | (y tenths & 0xFFFF); it wraps, it does not clamp.
inline uint32_t Pack16(float x, float y) {
  return (static_cast<uint32_t>(ToTenths64(x)) & 0xFFFFu) << 16 | (static_cast<uint32_t>(ToTenths64(y)) & 0xFFFFu);
}
// The receivers' unpack of a packed word (clrlwi 16 / rlwinm 16,16,31, fcfid, frsp, fmuls 0.1f).
inline float Unpack16X(uint32_t w) { return FromTenths(static_cast<int32_t>(w >> 16)); }
inline float Unpack16Y(uint32_t w) { return FromTenths(static_cast<int32_t>(w & 0xFFFFu)); }
// The signed s16 pairs (extsh, fcfid, frsp, fmuls 0.1f).
inline float UnpackS16(uint16_t h) { return FromTenths(static_cast<int16_t>(h)); }

// Stock "no point" sentinel: the sender's (-1.0f, -1.0f) packs to 0xFFF6FFF6 and arrives as 6552.6 px. The wide form
// keeps it exactly: Encode(-1, -1) is {-10, -10}, which decodes to -1.0f and which a receiver tests with IsNoPoint().
inline constexpr NetPos kNoPoint{-10, -10};
inline bool IsNoPoint(NetPos v) { return v == kNoPoint; }

// A stock packed word as tenths (each half a u16, as the stock receivers read it): decodes to the stock floats.
inline NetPos FromStockWord(uint32_t w) {
  return NetPos{static_cast<int32_t>(w >> 16), static_cast<int32_t>(w & 0xFFFFu)};
}
// A wide position belongs to a stock word when the word holds its low 16 bits per axis (what sub_8243F648 keeps):
// receivers that also have the stock word use the wide value only then.
inline bool Matches(NetPos p, uint32_t w) {
  return ((static_cast<uint32_t>(p.x10) & 0xFFFFu) << 16 | (static_cast<uint32_t>(p.y10) & 0xFFFFu)) == w;
}

}  // namespace hod::net
