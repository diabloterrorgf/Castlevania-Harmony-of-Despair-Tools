// openhod: the mechanic-group port of Charlotte's state 39 update (sub_831C2350, src/hod/chars/mech/dllcharlotte.cpp,
// gen_mech_ports.py; HoD Tools row T-charmods-mix-mechanics) against the generated original (mech_originals.inc).
//
// Fake memory: a state object S (+4 the ctrl C, +8 the motion object P, +12 a pointer to the input word, +20 its "started"
// byte), C's vtable V (entry 344/4 a fake), the module's float constants. The module functions the update calls are fakes
// that record their call in guest memory, so the memory compare sees which ran, in what order and with what arguments.
// For every combination of the gates:
//   - with the engine's answer 37 (Charlotte herself, or nothing borrowed) port and original leave the same memory;
//   - with another slot as the answer, only the state word C+572 differs, and it holds that slot;
//   - the engine is asked exactly when she lands, once, with C and 37.
#include "gen_harness.h"

#include <iterator>

namespace {

constexpr u32 kS = 0x40001000, kC = 0x40002000, kV = 0x40003000, kIn = 0x40004000, kRec = 0x40005000, kP = 0x40006000;
constexpr u32 kSetState = 0x50000000, kStack = 0x4FFF0000;
constexpr u32 kConst = 0x831B2000, kZero = 0x831B22CC, kTwelve = 0x831B2384, kThirteen = 0x831B2E74;

int g_hurt = 0, g_landed = 0, g_next = 0;

// {which, r3..r7} appended to the record page
void Record(PPCContext& ctx, u8* base, u32 which) {
  const u32 n = REX_LOAD_U32(kRec);
  REX_STORE_U32(kRec, n + 1);
  const u32 at = kRec + 16 + n * 32;
  REX_STORE_U32(at, which);
  REX_STORE_U32(at + 4, ctx.r3.u32);
  REX_STORE_U32(at + 8, ctx.r4.u32);
  REX_STORE_U32(at + 12, ctx.r5.u32);
  REX_STORE_U32(at + 16, ctx.r6.u32);
  REX_STORE_U32(at + 20, ctx.r7.u32);
}

}  // namespace

// (an answer has rubbish above its low byte: the caller may look at that byte only)
extern "C" REX_FUNC(sub_831CAA40) { Record(ctx, base, 0x831CAA40), ctx.r3.u64 = 0xAB00u | static_cast<u32>(g_hurt); }
extern "C" REX_FUNC(sub_831CBBE0) { Record(ctx, base, 0x831CBBE0), ctx.r3.u64 = 0xAB00u | static_cast<u32>(g_landed); }
extern "C" REX_FUNC(sub_831C1FE8) { Record(ctx, base, 0x831C1FE8), ctx.r3.u64 = 0xAB00u | static_cast<u32>(g_next); }
extern "C" REX_FUNC(sub_831CAEE0) { Record(ctx, base, 0x831CAEE0); }
extern "C" REX_FUNC(sub_831CBE40) { Record(ctx, base, 0x831CBE40); }
extern "C" REX_FUNC(sub_831CAC80) { Record(ctx, base, 0x831CAC80); }
extern "C" REX_FUNC(fake_setstate) { Record(ctx, base, kSetState); }

#include "../chars/mech/mech_originals.inc"
#include "../chars/mech/dllcharlotte.cpp"  // (the port: it calls the fakes above)

using gen_harness::GuestMem;
using gen_harness::NewContext;

#define MECH_CAT_(a, b) a##b
#define MECH_CAT(a, b) MECH_CAT_(a, b)

namespace {

PPCFunc* ResolveFake(u32 g) { return g == kSetState ? &fake_setstate : nullptr; }

int g_answer = 37, g_asks = 0, g_asked_state = 0;
u32 g_asked_ctrl = 0;
int Answer(u8*, u32 ctrl, int st) {
  ++g_asks, g_asked_ctrl = ctrl, g_asked_state = st;
  return g_answer;
}

u32 Bits(float f) {
  u32 u;
  std::memcpy(&u, &f, 4);
  return u;
}

struct Case {
  int ctrl, hurt, landed, started, b56, vel, sub, held, next;
};

void Setup(GuestMem& m, const Case& c) {
  for (u32 r : {kS, kC, kV, kIn, kRec, kP, kConst}) m.Map(r, 0x1000);
  m.Map(kStack - 0x1000, 0x2000);
  // (every byte the update may write starts as a pattern, so a store of 0 shows)
  for (u32 i = 0; i < 0x1000; ++i) m.W8(kC + i, 0x5A), m.W8(kP + i, 0x5A);
  m.W32(kS + 4, c.ctrl ? kC : 0), m.W32(kS + 8, kP), m.W32(kS + 12, kIn), m.W8(kS + 20, static_cast<u8>(c.started));
  m.W32(kIn, c.held ? 0x100u : 0xFFFFFEFFu);
  m.W32(kC, kV), m.W8(kC + 56, static_cast<u8>(c.b56)), m.W32(kC + 556, static_cast<u32>(c.sub));
  m.W32(kV + 344, kSetState);
  m.W32(kZero, Bits(0.25f)), m.W32(kTwelve, Bits(12.5f)), m.W32(kThirteen, Bits(-13.5f));
  m.W32(kP + 340, Bits(c.vel < 0 ? -1.0f : c.vel ? 1.0f : 0.25f));
}

void Call(PPCFunc* f, GuestMem& m) {
  PPCContext ctx = NewContext(kStack);
  ctx.r3.u64 = kS;
  ctx.r31.u64 = 0x1122334455667788ull;
  ctx.lr = 0x12345678;
  g_asks = 0, g_asked_ctrl = 0, g_asked_state = 0;
  f(ctx, m.base());
  EXPECT(ctx.r31.u64 == 0x1122334455667788ull && ctx.lr == 0x12345678 && ctx.r1.u32 == kStack,
         "r31, lr or r1 not restored");
}

constexpr u32 kRanges[] = {kS, kC, kV, kIn, kRec, kP, kConst, kStack - 0x1000u, kStack};

}  // namespace

int main() {
  gen_harness::g_resolve = &ResolveFake;
  openhod_mech::g_test_state = &Answer;
  PPCFunc* const gen = &MECH_CAT(gen_, MECH_39_UPDATE);
  PPCFunc* const port = &MECH_39_UPDATE;
  int cases = 0, landings = 0;
  // every gate, one bit each; the speed below, at and above its floor
  for (int bits = 0; bits < 256; ++bits)
    for (int vel = -1; vel < 2; ++vel) {
      const Case c{!(bits & 1),        (bits >> 1) & 1, (bits >> 2) & 1, (bits >> 3) & 1, (bits >> 4) & 1, vel,
                   (bits >> 5) & 1, (bits >> 6) & 1, (bits >> 7) & 1};
      g_hurt = c.hurt, g_landed = c.landed, g_next = c.next;
      const bool lands = c.ctrl && !c.hurt && c.landed;
      GuestMem o;
      Setup(o, c);
      Call(gen, o);
      EXPECT(g_asks == 0, "the original asked the engine");
      for (int answer : {37, 61}) {
        GuestMem p;
        Setup(p, c);
        g_answer = answer;
        Call(port, p);
        ++cases;
        EXPECT(g_asks == (lands ? 1 : 0) && (!lands || (g_asked_ctrl == kC && g_asked_state == 37)),
               "case %02X v%d: the engine asked %d times, for %08X state %d", bits, vel, g_asks, g_asked_ctrl,
               g_asked_state);
        if (lands) {
          ++landings;
          EXPECT(o.R32(kC + 572) == 37 && p.R32(kC + 572) == static_cast<u32>(answer),
                 "case %02X v%d: state word %u, original %u, answer %d", bits, vel, p.R32(kC + 572), o.R32(kC + 572),
                 answer);
          p.W32(kC + 572, 37);  // (the one word that may differ)
        }
        for (u32 r : kRanges)
          EXPECT(!GuestMem::FirstDiff(o, p, r, 0x1000), "case %02X v%d answer %d: memory differs at %08X", bits, vel,
                 answer, GuestMem::FirstDiff(o, p, r, 0x1000));
      }
    }
  EXPECT(cases == 256 * 3 * 2 && landings == 32 * 3 * 2, "%d cases, %d landings", cases, landings);
  std::printf("test_mech: %d cases, %d landings: %s\n", cases, landings, g_fail ? "FAILED" : "ok");
  return g_fail ? 1 : 0;
}
