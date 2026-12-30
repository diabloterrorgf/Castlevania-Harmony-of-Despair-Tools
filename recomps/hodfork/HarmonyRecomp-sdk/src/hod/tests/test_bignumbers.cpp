// openhod: numbers over 9999 over a character (src/hod/ports/bignumbers.cpp) against the game's generated originals
// (gen/bignumbers.inc). The sprite's draw 823D2648 is a fake that records what is drawn where.
//
// 1. Up to 9999, with and without a sign: the same frames, memory, registers and draws as the originals.
// 2. Above: every digit once, in order, 7 px apart (times the zoom) from the point where the last digit of any number
//    is, the sign of a heal before them, the same height, size and colour; the number's own memory as before the draw,
//    and the frames the game's 9999.
#include "gen_harness.h"

#include <cmath>
#include <string>

#define CALLEES(X) X(sub_823D2648) X(sub_82472F08) X(__savegprlr_26) X(__restgprlr_26) X(__savegprlr_29) X(__restgprlr_29) X(__savefpr_26) X(__restfpr_26)
#define DECL(a) extern "C" REX_FUNC(a);
CALLEES(DECL)
#include "gen/bignumbers.inc"
extern "C" REX_FUNC(sub_825A78B8);  // the port
extern "C" REX_FUNC(sub_825A76B8);

using gen_harness::GuestMem;

namespace {

constexpr u32 kNumber = 0x40000000, kSprites = 0x40001000, kItems = 0x40002000, kSpriteVt = 0x40003000, kStack = 0x40020000;
constexpr float kPlace = 7;

struct Drawn {
  u32 sprite, frame, colour;
  i32 x, y;
  float sx, sy;
};
GuestMem* g_mem = nullptr;
std::vector<Drawn> g_drawn;
std::vector<PPCContext> g_saved;
bool g_ready = true;

float F(u32 a) { return std::bit_cast<float>(g_mem->R32(a)); }
void W(u32 a, float f) { g_mem->W32(a, std::bit_cast<u32>(f)); }
PPCRegister& GR(PPCContext& c, int n) { return n == 3 ? c.r3 : (n < 3 ? (&c.r0)[n] : (&c.r4)[n - 4]); }
void Ready(PPCContext& c, u8*) { c.r3.u64 = g_ready; }
PPCFunc* Resolve(u32 a) { return a == 0x1000 ? &Ready : nullptr; }

void Number(GuestMem& m, i32 value, bool sign, float zoom) {
  g_mem = &m;
  std::memset(m.At(kNumber), 0, 0x4000), std::memset(m.At(kStack - 0x4000), 0, 0x4000);
  m.W32(kSpriteVt + 12, 0x1000), m.W32(0x40004000, kSpriteVt), m.W32(0x40004008, 0x40004100), m.W32(kNumber + 24, 0x40004000);
  W(kNumber, 640.5f), W(kNumber + 4, 300.25f), W(kNumber + 8, 3), W(kNumber + 12, -20), W(kNumber + 16, 1), W(kNumber + 20, 2);
  W(kNumber + 72, zoom), W(kNumber + 76, zoom), W(kNumber + 80, 1), W(kNumber + 84, 1), W(kNumber + 88, 1), W(kNumber + 92, 0.5f);
  for (u32 i = 0; i < 5; i++) m.W32(kNumber + 28 + 4 * i, kSprites + 0x100 * i);
  m.W32(kNumber + 48, static_cast<u32>(value));
  PPCContext c = gen_harness::NewContext(kStack);
  c.r3.u64 = kNumber + 52, c.r4.s64 = value, c.r5.u64 = sign;
  g_saved.clear();
  sub_825A78B8(c, m.base());
}

std::vector<Drawn> Draw(GuestMem& m, PPCFunc* f, PPCContext* out = nullptr) {
  g_mem = &m, g_drawn.clear(), g_saved.clear();
  PPCContext c = gen_harness::NewContext(kStack);
  c.r3.u64 = kNumber, c.r31.u64 = 0x1234, c.r26.u64 = 0x5678, c.f31.f64 = 2.5;
  f(c, m.base());
  EXPECT(c.r1.u64 == kStack && c.r31.u64 == 0x1234 && c.r26.u64 == 0x5678 && c.f31.f64 == 2.5 && g_saved.empty(), "registers kept");
  if (out) *out = c;
  return g_drawn;
}

}  // namespace

extern "C" REX_FUNC(__savegprlr_26) { g_saved.push_back(ctx); }
extern "C" REX_FUNC(__savegprlr_29) { g_saved.push_back(ctx); }
extern "C" REX_FUNC(__savefpr_26) { g_saved.push_back(ctx); }
#define REST(n)                                               \
  PPCContext s = g_saved.back();                              \
  g_saved.pop_back();                                         \
  for (int i = n; i <= 31; ++i) RESTORE(i)
extern "C" REX_FUNC(__restgprlr_26) {
#define RESTORE(i) GR(ctx, i) = GR(s, i)
  REST(26);
}
extern "C" REX_FUNC(__restgprlr_29) { REST(29); }
#undef RESTORE
extern "C" REX_FUNC(__restfpr_26) {
#define RESTORE(i) (&ctx.f0)[i] = (&s.f0)[i]
  REST(26);
}
// the world point (r4) in HUD px (r3)
extern "C" REX_FUNC(sub_82472F08) {
  W(ctx.r3.u32, F(ctx.r4.u32)), W(ctx.r3.u32 + 4, F(ctx.r4.u32 + 4));
}
// a sprite's draw: r3 the sprite, r4 its frame, r5 / r6 where, r8 the colour, r9 where its draw object goes (a new one)
extern "C" REX_FUNC(sub_823D2648) {
  const u32 item = kItems + 0x80 * static_cast<u32>(g_drawn.size());
  g_drawn.push_back({ctx.r3.u32, ctx.r4.u32, ctx.r8.u32, ctx.r5.s32, ctx.r6.s32, F(ctx.r3.u32 + 40), F(ctx.r3.u32 + 44)});
  g_mem->W32(ctx.r9.u32, item);
  for (int i = 3; i <= 12; i++) GR(ctx, i).u64 = 0xDEAD0000 + i;   // (what a call may change)
}

int main() {
  gen_harness::g_resolve = &Resolve;
  GuestMem a, b;
  for (GuestMem* m : {&a, &b}) {
    m->Map(kNumber, 0x5000), m->Map(kStack - 0x4000, 0x5000), m->Map(0x821B0000, 0x30000);
    g_mem = m;
    W(0x821DDF30, 255), W(0x821D87BC, kPlace), W(0x821D0000 - 17656, 500), W(0x821C070C, 4), W(0x821C070C - 8132, 3);   // (the image's)
  }
  for (float zoom : {1.f, 0.75f, 1.5f})
    for (bool sign : {false, true}) {
      // 1.
      for (i32 v : {0, 1, 9, 10, 99, 100, 305, 999, 1000, 9998, 9999, -5}) {
        Number(a, v, sign, zoom), Number(b, v, sign, zoom);
        PPCContext c = gen_harness::NewContext(kStack), d = c;
        c.r3.u64 = d.r3.u64 = kNumber + 52, c.r4.s64 = d.r4.s64 = v, c.r5.u64 = d.r5.u64 = sign;
        g_mem = &a, gen_sub_825A78B8(c, a.base()), g_mem = &b, sub_825A78B8(d, b.base());
        EXPECT(!std::memcmp(&c, &d, sizeof c) && !GuestMem::FirstDiff(a, b, kNumber, 0x5000), "%d: split as the game", v);
        const auto x = Draw(a, &gen_sub_825A76B8, &c), y = Draw(b, &sub_825A76B8, &d);
        EXPECT(x.size() == y.size() && !std::memcmp(x.data(), y.data(), x.size() * sizeof(Drawn)) && !std::memcmp(&c, &d, sizeof c) &&
                   !GuestMem::FirstDiff(a, b, kNumber, 0x5000), "%d: drawn as the game", v);
      }
      Number(a, 7, false, zoom);
      const Drawn last = Draw(a, &gen_sub_825A76B8).front();
      // 2.
      for (i32 v : {10000, 40000, 99999, 100000, 123456, 987654321, 1000000000, 2147483647}) {
        Number(a, v, sign, zoom), Number(b, v, sign, zoom);
        const auto d = Draw(a, &sub_825A76B8);
        EXPECT(!GuestMem::FirstDiff(a, b, kNumber, 100), "%d: the number's own memory as before", v);
        for (u32 i = 1; i < 5; i++) EXPECT(a.R32(kNumber + 52 + 4 * i) == 265, "%d: the game's 9999", v);
        std::string text(d.size(), '?');
        const std::string want = (sign ? "+" : "") + std::to_string(v);
        std::vector<Drawn> placed(d.size());
        for (const Drawn& e : d) {
          const float at = static_cast<float>(last.x - e.x) / (kPlace * zoom);
          const long k = std::lround(at);
          EXPECT(k >= 0 && k < static_cast<long>(d.size()) && std::fabs(at - k) < 0.2f, "%d: a place at %d", v, e.x);
          if (k >= 0 && k < static_cast<long>(d.size())) text[d.size() - 1 - k] = e.frame == 267 ? '+' : e.frame - 256 < 10 ? static_cast<char>('0' + e.frame - 256) : '?';
          EXPECT(e.y == last.y && e.sx == last.sx && e.sy == last.sy && e.colour == last.colour, "%d: a digit's height, size, colour", v);
        }
        EXPECT(text == want, "%s is drawn %s", want.c_str(), text.c_str());
      }
      g_ready = false;
      Number(a, 40000, sign, zoom);
      EXPECT(Draw(a, &sub_825A76B8).empty(), "a sprite not loaded yet: nothing drawn");
      g_ready = true;
    }
  std::printf(g_fail ? "%d FAILED\n" : "numbers over 9999: all passed\n", g_fail);
  return g_fail != 0;
}
