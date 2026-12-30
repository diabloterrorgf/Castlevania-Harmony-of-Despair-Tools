// openhod: how many pieces a picture part's frame has (ports/partframe.cpp) beside the game's original (gen/partframe.inc), and
// without a frame, where the original reads address 0x29 and the game stops. And the Gurkha Master's change of state, with his model
// loaded (as the original), and while it loads (the original reads address 0x60).
#include "gen_harness.h"

#include <cstdio>

extern "C" REX_FUNC(sub_8225C5C0);
extern "C" REX_FUNC(sub_823D1660);
extern "C" REX_FUNC(sub_823CF638);
#include "gen/partframe.inc"
extern "C" REX_FUNC(sub_823D1660) { gen_sub_823D1660(ctx, base); }
extern "C" REX_FUNC(sub_82364788);
static u32 g_model = 0;   // what the next one was given, 0: not called
extern "C" REX_FUNC(sub_823CF638) { g_model = ctx.r3.u32; }

using gen_harness::GuestMem;
using gen_harness::NewContext;


constexpr u32 kPart = 0x43000000, kSprite = 0x43000100, kRes = 0x43000200, kFrames = 0x43000300, kTable = 0x43000400, kRecord = 0x43000500, kStack = 0x70000000;

int main() {
  GuestMem m;   // (the pages at 0 stay out: a read there ends the test, as it ends the game)
  m.Map(kPart, 0x1000), m.Map(kStack, 0x10000);
  const auto w16 = [&](u32 at, u32 v) { m.W8(at, u8(v >> 8)), m.W8(at + 1, u8(v)); };
  const auto ask = [&](PPCFunc* f, u64* r1) {
    PPCContext c = NewContext(kStack + 0x8000);
    c.r3.u64 = kPart;
    const u64 before = c.r1.u64;
    f(c, m.base());
    *r1 = c.r1.u64 - before;
    return c.r3.u64;
  };
  m.W32(kPart + 4, kSprite), m.W32(kSprite + 12, kRes), m.W32(kRes + 56, kFrames), m.W32(kRes + 68, kTable);
  w16(kFrames, 3);
  for (u32 i = 0; i < 3; ++i) m.W32(kTable + 4 * i, kRecord + 0x80 * i);
  const u32 pieces[] = {1, 14, 0xFFFF};
  for (u32 i = 0; i < 3; ++i) {
    m.W8(kRecord + 0x80 * i + 41, u8(pieces[i] >> 8)), m.W8(kRecord + 0x80 * i + 42, u8(pieces[i]));
    w16(kPart + 8, i);
    u64 a = 1, b = 1;
    const u64 stock = ask(&gen_sub_8225C5C0, &a), port = ask(&sub_8225C5C0, &b);
    EXPECT(stock == pieces[i] && port == stock && !a && !b, "frame %u: %llu, the original %llu", i, port, stock);
  }
  u64 r1 = 1;
  const auto none = [&](const char* what) {
    const u64 n = ask(&sub_8225C5C0, &r1);
    EXPECT(n == 0 && r1 == 0, "%s: %llu", what, n);
  };
  w16(kPart + 8, 3), none("a frame past the last");
  w16(kPart + 8, 1);
  m.W32(kTable + 4, 0), none("a frame without a record");
  m.W32(kTable + 4, kRecord), m.W8(kRecord + 41, 0), m.W8(kRecord + 42, 0), none("an empty frame");
  m.W32(kRes + 56, 0), none("pictures without frames yet");
  m.W32(kSprite + 12, 0), none("no pictures yet");
  {
    constexpr u32 kEnemy = 0x44000000, kModel = 0x43000600, kList = 0x43000700, kPicture = 0x43000800, kOld = 0x82364CF0, kNew = 0x82366698;
    m.Map(kEnemy, 0x10000), m.Map(0x82103000, 0x1000), m.W32(0x821030C4, 0x12345678);   // (0 in the game: this way a wrong address shows)
    struct Got {
      u32 state, timer, model;
      u8 entered;
      bool operator==(const Got&) const = default;
    };
    const auto change = [&](PPCFunc* f, u32 to) {
      m.W32(kEnemy + 62408, kOld), m.W32(kEnemy + 62388, 0x3F800000), m.W8(kEnemy + 62412, 0);
      g_model = 0;
      PPCContext c = NewContext(kStack + 0x8000);
      c.r3.u64 = kEnemy, c.r4.u64 = to;
      const u64 before = c.r1.u64;
      f(c, m.base());
      EXPECT(c.r1.u64 == before, "the stack");
      return Got{m.R32(kEnemy + 62408), m.R32(kEnemy + 62388), g_model, m.R8(kEnemy + 62412)};
    };
    m.W32(kModel + 8, 3), m.W32(kModel + 204, kList);
    int called = 0;
    for (const u32 model : {0u, kModel})
      for (const u32 picture : {0u, kPicture})
        for (const u32 flags : {0u, 8u, 0xFFFFFFF7u, 0xFFFFFFFFu})
          for (const u8 dying : {0, 1})
            for (const u32 to : {kOld, kNew}) {
              m.W32(kEnemy + 62372, model), m.W32(kList + 96, picture), m.W32(kPicture, flags), m.W8(kEnemy + 466, dying);
              const Got stock = change(&gen_sub_82364788, to), port = change(&sub_82364788, to);
              EXPECT(stock == port, "model %X picture %X flags %X dying %d to %X", model, picture, flags, dying, to);
              called += port.model == kModel;
            }
    EXPECT(called == 2, "the model is told %d times", called);
    // the model still loads: no list yet, then one that is too short (its 25th is what lies behind it)
    m.W8(kEnemy + 466, 0), m.W32(kEnemy + 62372, kModel);
    for (const u32 loaded : {0u, 1u, 2u})
      for (const u32 list : {0u, kList}) {
        m.W32(kModel + 8, loaded), m.W32(kModel + 204, list), m.W32(kList + 96, 0x10);
        EXPECT((change(&sub_82364788, kNew) == Got{kNew, 0x12345678, 0, 1}), "a model that loads (%u, list %X)", loaded, list);
      }
  }
  std::printf("test_partframe: %d failed\n", g_fail);
  return g_fail != 0;
}
