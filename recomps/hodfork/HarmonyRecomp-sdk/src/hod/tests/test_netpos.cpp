// openhod: the position codec (src/hod/net/netpos.h, OPENHOD_LIMITS.md N1) against the game's generated packer
// (gen/netpos_packer.inc: sub_8243F648) and the receivers' inline unpack.
//
// - Pack16 is bit-exact with sub_8243F648 for every coordinate class: in range, negative, fractional steps, past
//   6553.6 px (where stock wraps), huge, and the "no point" (-1, -1).
// - The wide form keeps every value stock can carry: for an in-range value, NetPos decodes to the same float the
//   stock unpack gives; out of range it keeps the value (no wrap) up to the s32 limit.
// - The wire bytes are big-endian s32, x first, and round-trip.
#include "gen_harness.h"

#include <random>

#include <rex/ppc/vmx.h>

#include "../net/netpos.h"

#include "gen/netpos_packer.inc"

using gen_harness::GuestMem;
using gen_harness::NewContext;
namespace net = hod::net;

namespace {

constexpr u32 kConst = 0x821F8000;  // the packer's vector constant 10.0f at 0x821F89D0
constexpr u32 kStack = 0x70000000, kStackSize = 0x10000;
constexpr u32 kIn = 0x40000000;

u32 F2U(float f) {
  u32 u;
  std::memcpy(&u, &f, 4);
  return u;
}

u32 GenPack(GuestMem& m, float x, float y) {
  m.W32(kIn, F2U(x));
  m.W32(kIn + 4, F2U(y));
  m.W32(kIn + 8, 0xDEADBEEF);
  PPCContext c = NewContext(kStack + kStackSize - 0x100);
  c.r3.u64 = kIn + 8;
  c.r4.u64 = kIn;
  gen_sub_8243F648(c, m.base());
  return m.R32(kIn + 8);
}

// The receivers' sequence for one half: clrlwi/rlwinm 16 -> std, lfd, fcfid, frsp, fmuls f, 0.1f.
float StockUnpack(u32 half) {
  const double d = static_cast<double>(static_cast<int64_t>(half));
  const float s = static_cast<float>(d);
  return s * 0.1f;
}

}  // namespace

int main() {
  GuestMem m;
  m.Map(kConst, 0x1000);
  for (int i = 0; i < 4; ++i) m.W32(0x821F89D0 + 4 * i, F2U(10.0f));
  m.Map(kStack, kStackSize);
  m.Map(kIn, 0x1000);
  uint8_t* const base = m.base();
  (void)base;

  // ---- Pack16 == sub_8243F648
  const float fixed[] = {0.0f,     -0.0f,    0.05f,   0.1f,     0.15f,    1.0f,    -1.0f,   15.95f,  100.0f,
                         1234.56f, 6553.5f,  6553.6f, 6553.7f,  6600.0f,  13107.2f, -0.05f,  -0.15f,  -3276.7f,
                         -3276.8f, 32767.0f, 1e6f,    -1e6f,    2.5e8f,   -2.5e8f,  0.3f,    0.7f,    8191.99f, 3e9f,   -3e9f,   1e20f,   -1e20f};
  int n = 0;
  for (float x : fixed)
    for (float y : fixed) {
      const u32 g = GenPack(m, x, y), p = net::Pack16(x, y);
      EXPECT(g == p, "Pack16(%g, %g) = %08X, generated %08X", x, y, p, g);
      ++n;
    }
  std::mt19937 rng(1213);
  std::uniform_real_distribution<float> wide(-20000.0f, 20000.0f), small(0.0f, 7000.0f);
  for (int i = 0; i < 20000; ++i) {
    const float x = (i & 1) ? wide(rng) : small(rng), y = (i & 2) ? wide(rng) : small(rng);
    const u32 g = GenPack(m, x, y), p = net::Pack16(x, y);
    EXPECT(g == p, "Pack16(%.9g, %.9g) = %08X, generated %08X", x, y, p, g);
    ++n;
  }
  std::printf("Pack16 == sub_8243F648 on %d pairs\n", n);

  // ---- the unpack forms equal the receivers' instruction sequence
  for (u32 h = 0; h <= 0xFFFF; ++h) {
    const u32 w = h << 16 | (0xFFFF - h);
    EXPECT(F2U(net::Unpack16X(w)) == F2U(StockUnpack(h)), "Unpack16X %04X", h);
    EXPECT(F2U(net::Unpack16Y(w)) == F2U(StockUnpack(0xFFFF - h)), "Unpack16Y %04X", 0xFFFF - h);
    const double d = static_cast<double>(static_cast<int16_t>(h));
    EXPECT(F2U(net::UnpackS16(uint16_t(h))) == F2U(static_cast<float>(d) * 0.1f), "UnpackS16 %04X", h);
  }

  // ---- wide == stock wherever stock carries the value (0 <= tenths < 65536), and no wrap beyond
  int same = 0;
  for (int i = 0; i < 200000; ++i) {
    const float x = small(rng) * 1.2f, y = small(rng);
    const net::NetPos p = net::NetPos::Encode(x, y);
    const u32 w = net::Pack16(x, y);
    if (p.x10 >= 0 && p.x10 < 65536) {
      EXPECT(F2U(p.X()) == F2U(net::Unpack16X(w)), "X(%.9g) %g vs stock %g", x, p.X(), net::Unpack16X(w));
      ++same;
    } else {
      EXPECT(std::fabs(p.X() - x) <= 0.1f + std::fabs(x) * 1e-6f, "X(%.9g) = %g wrapped", x, p.X());
    }
    if (p.y10 < 65536) EXPECT(F2U(p.Y()) == F2U(net::Unpack16Y(w)), "Y(%.9g)", y);
  }
  std::printf("wide decode == stock decode on %d in-range values\n", same);
  // past the stock line, and negative, the value survives
  {
    const net::NetPos p = net::NetPos::Encode(6553.6f + 160.0f, 9000.25f);
    EXPECT(std::fabs(p.X() - 6713.6f) < 0.11f && std::fabs(p.Y() - 9000.2f) < 0.11f, "wide %g %g", p.X(), p.Y());
    const net::NetPos q = net::NetPos::Encode(-3276.8f, -40000.0f);
    EXPECT(q.x10 == -32768 && q.y10 == -400000, "negative %d %d", q.x10, q.y10);
    EXPECT(net::ToTenths(std::nanf("")) == 0, "nan");
    EXPECT(net::ToTenths64(std::nanf("")) == INT64_MIN && net::ToTenths64(1e20f) == INT64_MAX, "fctidz edges");
    EXPECT(net::ToTenths(3e9f) == INT32_MAX && net::ToTenths(-3e9f) == INT32_MIN, "saturate");
  }

  // ---- the "no point" sentinel: stock (-1, -1) arrives as 6552.6; wide keeps -1 and is testable
  {
    const u32 w = GenPack(m, -1.0f, -1.0f);
    EXPECT(w == 0xFFF6FFF6u, "stock no-point word %08X", w);
    EXPECT(std::fabs(net::Unpack16X(w) - 6552.6f) < 0.01f, "stock no-point arrives as %g", net::Unpack16X(w));
    const net::NetPos p = net::NetPos::Encode(-1.0f, -1.0f);
    EXPECT(net::IsNoPoint(p) && p.X() == -1.0f && p.Y() == -1.0f, "wide no-point");
    EXPECT(!net::IsNoPoint(net::NetPos::Encode(-1.0f, 0.0f)) && !net::IsNoPoint(net::NetPos::Encode(6552.6f, 6552.6f)),
           "no-point is only (-1,-1)");
  }

  // ---- FromStockWord / Matches: the stock word's decode, and which wide values belong to it
  {
    const u32 w = net::Pack16(1234.5f, 6553.5f);
    const net::NetPos s = net::FromStockWord(w);
    EXPECT(F2U(s.X()) == F2U(net::Unpack16X(w)) && F2U(s.Y()) == F2U(net::Unpack16Y(w)), "FromStockWord decode");
    EXPECT(net::Matches(net::NetPos::Encode(1234.5f, 6553.5f), w), "Matches in range");
    EXPECT(net::Matches(net::NetPos{12345 + 65536, 65535}, w) && net::Matches(net::NetPos{12345 - 65536, -1}, w),
           "Matches past the wrap and negative");
    EXPECT(net::Matches(net::NetPos::Encode(-1.0f, -1.0f), 0xFFF6FFF6u), "Matches no-point");
    EXPECT(!net::Matches(net::NetPos::Encode(1234.6f, 6553.5f), w), "Matches other value");
  }

  // ---- wire bytes
  {
    uint8_t b[net::kWireSize];
    net::Store(b, net::NetPos{0x01020304, -2});
    const uint8_t want[8] = {1, 2, 3, 4, 0xFF, 0xFF, 0xFF, 0xFE};
    EXPECT(std::memcmp(b, want, 8) == 0, "wire bytes");
    EXPECT((net::Load(b) == net::NetPos{0x01020304, -2}), "wire round trip");
  }

  if (g_fail) {
    std::printf("test_netpos: %d FAILED\n", g_fail);
    return 1;
  }
  std::printf("test_netpos: ok\n");
  return 0;
}
