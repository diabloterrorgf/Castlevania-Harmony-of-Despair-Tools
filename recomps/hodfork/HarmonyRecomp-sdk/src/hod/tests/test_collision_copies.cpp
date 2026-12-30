// openhod: the collision copy-ports (src/hod/collision_gen.cpp, written by src/hod/gen_collision.py) against the game's
// generated originals (gen/groundclass.inc). A copy is the generated body with a few calls changed: on the same
// inputs it must do exactly what the original does, except that the changed calls go to their source function.
//
// The ground class sub_82454AA8 (self r3, x f1, y f2, Obj** r6 -> r3 class) calls the cell read twice: at lr
// 0x82454B24 (the point the player stands on: the copy calls HodCellRead_Ground there) and at 0x82454BB0 (the slope
// test one push lower: still the plain cell read). The functions it calls are fakes here that answer from a seeded
// hash and record every call; HodCellRead_Ground answers as the plain cell read does, so the copy's registers, memory
// and calls must equal the original's, with the first cell read of each run made through HodCellRead_Ground.
#define HOD_PORT_TEST 1
#include "gen_harness.h"

#include <cmath>
#include <string>

// (the functions the copied code calls: defined below)
extern "C" REX_FUNC(sub_823C31D8);
extern "C" REX_FUNC(sub_823C2D80);
extern "C" REX_FUNC(sub_82454C78);
extern "C" REX_FUNC(sub_82454D68);
extern "C" REX_FUNC(sub_82755180);

#include "gen/groundclass.inc"
#include "../collision_gen.cpp"

using gen_harness::GuestMem;

namespace {

constexpr u32 kStagePtr = 0x8291D918;  // (the global the ground class reads the stage map from: 0x82920000 - 9960)
constexpr u32 kSelf = 0x10000000, kOut = 0x10000100, kStackTop = 0x20000000;

struct Call {
  char who;  // G plain cell read, R the ground answer, F floor probe, C class table, D sub_82454D68
  u32 a, b, c;
  bool operator==(const Call& o) const { return who == o.who && a == o.a && b == o.b && c == o.c; }
};
std::vector<Call> g_trace;
u32 g_seed = 0;

u32 Hash(u32 a, u32 b, u32 c) {
  u32 h = g_seed * 0x9E3779B1u ^ a * 0x85EBCA77u ^ b * 0xC2B2AE3Du ^ c * 0x27D4EB2Fu;
  h ^= h >> 15;
  h *= 0x2C1B3C6Du;
  h ^= h >> 12;
  return h;
}
// a cell code: air, a solid block, slopes, the codes the class table tells apart (bit 0 is what the ground class tests)
u32 Code(u32 h) {
  static const u32 kCodes[] = {0x00, 0x01, 0x03, 0x05, 0x07, 0x09, 0x11, 0x13, 0x21, 0x41, 0x02, 0x04};
  return kCodes[h % (sizeof kCodes / sizeof kCodes[0])];
}
void CellRead(PPCContext& ctx, char who) {
  g_trace.push_back({who, ctx.r3.u32, ctx.r4.u32, ctx.r5.u32});
  ctx.r3.u64 = Code(Hash(ctx.r3.u32, ctx.r4.u32, ctx.r5.u32));
}

}  // namespace

// ---- the functions the original and the copy call
extern "C" REX_FUNC(sub_823C31D8) { (void)base, CellRead(ctx, 'G'); }
extern "C" REX_FUNC(HodCellRead_Ground) { (void)base, CellRead(ctx, 'R'); }
extern "C" REX_FUNC(sub_823C2D80) {  // floor probe (x r3, y r4, Obj** r5, r6 -> r3 push <= 0)
  g_trace.push_back({'F', ctx.r3.u32, ctx.r4.u32, ctx.r6.u32});
  const u32 h = Hash(ctx.r3.u32, ctx.r4.u32, 0xF);
  ctx.r3.s64 = -static_cast<i64>(h % 4);  // (0 .. -3: the |push| < 2 test both ways)
  if (ctx.r5.u32) REX_STORE_U32(ctx.r5.u32, 0);  // (no collision object: the indirect call stays out)
}
extern "C" REX_FUNC(sub_82454C78) {  // class table (code r3, push r4 -> r3 class)
  (void)base;
  g_trace.push_back({'C', ctx.r3.u32, ctx.r4.u32, 0});
  static const i64 kClass[] = {0, 1, 1, 4, 4, 2, 3};
  ctx.r3.s64 = kClass[Hash(ctx.r3.u32, ctx.r4.u32, 0xC) % 7];
}
extern "C" REX_FUNC(sub_82454D68) {
  (void)base;
  g_trace.push_back({'D', ctx.r3.u32, ctx.r4.u32, 0});
  ctx.r3.s64 = Hash(ctx.r3.u32, ctx.r4.u32, 0xD) % 5;
}
extern "C" REX_FUNC(sub_82755180) { (void)base, ctx.f1.f64 = std::floor(ctx.f1.f64); }  // (the game's floor)
extern "C" REX_FUNC(__savegprlr_24) { gen___savegprlr_24(ctx, base); }
extern "C" REX_FUNC(__restgprlr_24) { gen___restgprlr_24(ctx, base); }

// What the other copies (the push-out scans, the walk check's body) call: not run here, so any call stops the test.
// (their changed calls are checked against the proxy in test_collision: kPush, kWalk)
#define NOT_RUN(name)                                                         \
  extern "C" REX_FUNC(name) {                                                 \
    (void)ctx, (void)base;                                                    \
    std::printf("FAIL: %s called (the ground class doesn't call it)\n", #name); \
    std::abort();                                                             \
  }
NOT_RUN(__savegprlr_18)
NOT_RUN(__restgprlr_18)
NOT_RUN(__savegprlr_19)
NOT_RUN(__restgprlr_19)
NOT_RUN(__savegprlr_23)
NOT_RUN(__restgprlr_23)
NOT_RUN(sub_823C29C8)
NOT_RUN(sub_823C2468)
NOT_RUN(sub_823C2720)
NOT_RUN(sub_823C3300)
NOT_RUN(sub_823C37D0)
NOT_RUN(sub_82377470)
NOT_RUN(sub_82456150)
void hod::collision::CellReadWalk(PPCContext&, uint8_t*, int32_t) { std::abort(); }
void hod::collision::WallProbePush(PPCContext&, uint8_t*, bool, int32_t) { std::abort(); }
int32_t hod::collision::PushBodyTop(uint8_t*, uint32_t, double) { std::abort(); }

namespace {

struct Run {
  PPCContext ctx;
  std::vector<Call> trace;
};

Run Go(GuestMem& m, void (*f)(PPCContext&, u8*), double x, double y, bool out) {
  PPCContext c = gen_harness::NewContext(kStackTop - 0x100);
  c.r3.u64 = kSelf;
  c.f1.f64 = x;
  c.f2.f64 = y;
  c.r6.u64 = out ? kOut : 0;
  c.r24.u64 = 0x1111111100000024ull;  // (callee-saved registers: restored on return)
  c.r28.u64 = 0x1111111100000028ull;
  c.r31.u64 = 0x1111111100000031ull;
  g_trace.clear();
  f(c, m.base());
  return {c, g_trace};
}

void GroundClass() {
  int runs = 0, both = 0, ground_first = 0;
  for (u32 seed = 1; seed <= 4000; seed++) {
    g_seed = seed;
    GuestMem a;
    a.Map(kStagePtr & ~0xFFFu, 0x1000);
    a.Map(kSelf, 0x1000);
    a.Map(kStackTop - 0x10000, 0x10000);
    a.W32(kStagePtr, (seed % 5) ? 0x30000000 : 0);  // (no stage map: neither cell read runs)
    a.W32(kOut, 0xDEADBEEF);
    GuestMem b;
    b.CopyFrom(a);
    const double x = (Hash(seed, 1, 2) % 4096) + 0.25 * (seed % 4), y = (Hash(seed, 3, 4) % 4096) + 0.5;
    const bool out = seed % 3 != 0;
    const Run o = Go(a, &gen_sub_82454AA8, x, y, out);
    const Run p = Go(b, &sub_82454AA8, x, y, out);
    runs++;
    {
      size_t at = 0;
      const u8* oc = reinterpret_cast<const u8*>(&o.ctx);
      const u8* pc = reinterpret_cast<const u8*>(&p.ctx);
      // (every member: up to the stop flag, the last one; the struct's tail padding is whatever the copy left there)
      const size_t end = offsetof(PPCContext, stop_requested) + sizeof o.ctx.stop_requested;
      while (at < end && oc[at] == pc[at]) at++;
      EXPECT(at == end, "seed %u: the copy's registers differ from the original's (context byte 0x%zX)", seed,
             at);
    }
    EXPECT(GuestMem::FirstDiff(a, b, kStackTop - 0x10000, 0x10000) == 0, "seed %u: the stack differs", seed);
    EXPECT(GuestMem::FirstDiff(a, b, kSelf, 0x1000) == 0, "seed %u: the object page differs", seed);
    EXPECT(o.trace.size() == p.trace.size(), "seed %u: %zu calls, the copy %zu", seed, o.trace.size(), p.trace.size());
    if (o.trace.size() != p.trace.size()) continue;
    int cells = 0;
    for (size_t i = 0; i < o.trace.size(); i++) {
      Call q = p.trace[i];
      if (o.trace[i].who == 'G') {
        // the first cell read of a run is the ground answer's (lr 0x82454B24), every later one the plain read's
        // (with no stage map neither runs, so a run's first cell read is always the one at lr 0x82454B24)
        const char want = cells++ == 0 ? 'R' : 'G';
        EXPECT(q.who == want, "seed %u: cell read %d went to %c, not %c", seed, cells, q.who, want);
        if (q.who == 'R') ground_first++;
        q.who = 'G';
      }
      EXPECT(o.trace[i] == q, "seed %u: call %zu differs (%c %08X %08X %08X)", seed, i, q.who, q.a, q.b, q.c);
    }
    if (cells >= 2) both++;
  }
  std::printf("ground class: copy == original in %d runs (%d through both cell reads; %d first reads through the "
              "ground answer)\n", runs, both, ground_first);
  EXPECT(both > 100 && ground_first > 1000, "too little coverage (both %d, ground %d)", both, ground_first);
}

}  // namespace

int main() {
  GroundClass();
  if (g_fail) {
    std::printf("test_collision_copies: %d failed\n", g_fail);
    return 1;
  }
  std::printf("test_collision_copies: all passed\n");
  return 0;
}
