// openhod: the player modules' TryJumpKick ports (src/hod/chars/cankick/<module>.cpp, gen_cankick_ports.py; HoD Tools
// row T-recomp-fork-cankick-port) against the generated originals (chars/cankick/cankick_originals.inc), all twelve modules.
//
// Fake memory: a state object S (+4 the ctrl C, +12 a pointer to the input word whose bit 0x8 the kick needs), C's
// vtable V (entry 150 a stub answering N, entry 168 a fake answering `blocked`, entry 344 a fake that records its
// call: r4 22, r5 0, in guest memory so the memory compare sees it), C+598 (the air-jump byte) and C+724 (the block
// byte). For every combination of N, the engine's answer (-1 none, 0, 1), the three gates and `blocked`:
//   - the port with answer -1 behaves as the original with the stub answering N (same r3, same memory);
//   - the port with answer A (0 or 1) behaves as the original with the stub answering A;
//   - the port still makes the stock call of entry 150 once, and asks the engine with C.
#include "gen_harness.h"

#include "../chars/cankick/cankick_port.h"
#include "../chars/cankick/cankick_originals.inc"

#define CANKICK_DECL(m, fn) extern "C" REX_FUNC(fn);
CANKICK_PORTS(CANKICK_DECL)
#undef CANKICK_DECL

using gen_harness::GuestMem;
using gen_harness::NewContext;

namespace {

constexpr u32 kS = 0x40001000, kC = 0x40002000, kV = 0x40003000, kIn = 0x40004000, kRec = 0x40005000;
constexpr u32 kStub = 0x50000000, kBlocked = 0x50000010, kSetState = 0x50000020, kStack = 0x4FFF0000;

int g_native = 0, g_blocked = 0, g_answer = -1, g_stub_calls = 0, g_asks = 0;
u32 g_asked_ctrl = 0;

extern "C" REX_FUNC(fake_stub) {
  (void)base;
  ++g_stub_calls;
  ctx.r3.u64 = static_cast<u64>(g_native);
}
extern "C" REX_FUNC(fake_blocked) {
  (void)base;
  ctx.r3.u64 = static_cast<u64>(g_blocked);
}
extern "C" REX_FUNC(fake_setstate) {
  REX_STORE_U32(kRec, REX_LOAD_U32(kRec) + 1);
  REX_STORE_U32(kRec + 4, ctx.r3.u32);
  REX_STORE_U32(kRec + 8, ctx.r4.u32);
  REX_STORE_U32(kRec + 12, ctx.r5.u32);
  ctx.r3.u64 = 0xDEAD;
}
PPCFunc* ResolveFake(u32 g) {
  return g == kStub ? &fake_stub : g == kBlocked ? &fake_blocked : g == kSetState ? &fake_setstate : nullptr;
}
int Answer(u32 ctrl) {
  ++g_asks;
  g_asked_ctrl = ctrl;
  return g_answer;
}

void Setup(GuestMem& m, int jumped, int bit, int block) {
  m.Map(kS, 0x1000), m.Map(kC, 0x1000), m.Map(kV, 0x1000), m.Map(kIn, 0x1000), m.Map(kRec, 0x1000);
  m.Map(kStack - 0x1000, 0x2000);
  m.W32(kS + 4, kC), m.W32(kS + 12, kIn), m.W32(kIn, bit ? 0x8u : 0x7u);
  m.W32(kC, kV), m.W8(kC + 598, static_cast<u8>(jumped)), m.W8(kC + 724, static_cast<u8>(block));
  m.W32(kV + 600, kStub), m.W32(kV + 168, kBlocked), m.W32(kV + 344, kSetState);
}

struct Run {
  u64 r3;
  int stub_calls, asks;
};
Run Call(PPCFunc* f, GuestMem& m) {
  PPCContext ctx = NewContext(kStack);
  ctx.r3.u64 = kS;
  ctx.lr = 0x12345678;
  g_stub_calls = 0, g_asks = 0, g_asked_ctrl = 0;
  f(ctx, m.base());
  return {ctx.r3.u64, g_stub_calls, g_asks};
}

}  // namespace

int main() {
  gen_harness::g_resolve = &ResolveFake;
  openhod_cankick::g_test_answer = &Answer;
  struct Mod {
    const char* name;
    PPCFunc* gen;
    PPCFunc* port;
  };
#define CANKICK_MOD(m, fn) {#m, &gen_##fn, &fn},
  const Mod mods[] = {CANKICK_PORTS(CANKICK_MOD)};
#undef CANKICK_MOD
  int cases = 0;
  for (const Mod& md : mods)
    for (int native = 0; native < 2; ++native)
      for (int ans = -1; ans < 2; ++ans)
        for (int jumped = 0; jumped < 2; ++jumped)
          for (int bit = 0; bit < 2; ++bit)
            for (int block = 0; block < 2; ++block)
              for (int blocked = 0; blocked < 2; ++blocked) {
                GuestMem a, b;
                Setup(a, jumped, bit, block);
                Setup(b, jumped, bit, block);
                g_blocked = blocked;
                g_native = ans < 0 ? native : ans;   // (the original with the stub answering what the port should)
                g_answer = -1;
                const Run ro = Call(md.gen, a);
                g_native = native;
                g_answer = ans;
                const Run rp = Call(md.port, b);
                ++cases;
                EXPECT(ro.r3 == rp.r3, "%s N%d A%d j%d b%d k%d x%d: r3 %llu, original %llu", md.name, native, ans, jumped,
                       bit, block, blocked, static_cast<unsigned long long>(rp.r3),
                       static_cast<unsigned long long>(ro.r3));
                for (u32 r : {kS, kC, kV, kIn, kRec, kStack - 0x1000u, kStack})
                  EXPECT(!GuestMem::FirstDiff(a, b, r, 0x1000), "%s N%d A%d j%d b%d k%d x%d: memory differs at %08X",
                         md.name, native, ans, jumped, bit, block, blocked, GuestMem::FirstDiff(a, b, r, 0x1000));
                EXPECT(rp.stub_calls == 1, "%s: the stock call of entry 150 made %d times", md.name, rp.stub_calls);
                EXPECT(rp.asks == 1 && g_asked_ctrl == kC, "%s: the engine asked %d times, for %08X", md.name, rp.asks,
                       g_asked_ctrl);
              }
  // the kick starts exactly when every gate passes (a sanity check of the fake layout through one module)
  {
    GuestMem m;
    Setup(m, 1, 1, 0);
    g_blocked = 0, g_native = 0, g_answer = 1;
    const Run r = Call(mods[0].port, m);
    EXPECT(r.r3 == 1 && m.R32(kRec) == 1 && m.R32(kRec + 4) == kC && m.R32(kRec + 8) == 22 && m.R32(kRec + 12) == 0,
           "the answer 1 over a stub 0 does not start state 22 (r3 %llu, calls %u)",
           static_cast<unsigned long long>(r.r3), m.R32(kRec));
  }
  std::printf("test_cankick: %d modules, %d cases: %s\n", static_cast<int>(std::size(mods)), cases,
              g_fail ? "FAILED" : "ok");
  return g_fail ? 1 : 0;
}
