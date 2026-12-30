// openhod: placements anywhere in a level (src/hod/wideplace): the eight ports against the game's own bodies
// (gen/wideplace.inc). The same memory and registers go through both; every call they make (its registers, the floats it
// passes) and the memory they leave must be equal. With a wide table, or in a wide stage, the positions passed on are the
// whole ones and nothing else changes. Every game function they call is a fake that logs.
#include "gen_harness.h"

#include <cmath>
#include <functional>
#include <random>
#include <string>
#include <vector>

#include "../scriptenemy/standins.h"
#include "../wideplace/wideplace.h"
#include "gen/wideplace_callees.h"

namespace wp = hod::wideplace;
namespace mem = hod::levelrules::mem;

namespace {
constexpr u32 kSet = 0x40000000, kObj = 0x40100000, kHeapAt = 0x40200000, kVt = 0x40300000, kList = 0x40310000, kOut = 0x40320000,
              kStack = 0x70008000;
struct Call {
  u32 fn = 0, r3 = 0, r4 = 0, r5 = 0, r6 = 0, r7 = 0, r8 = 0;
  float f[4] = {};  // (a pool's two corners; a vector call's point)
  bool operator==(const Call&) const = default;
};
std::vector<Call> g_calls;
std::vector<u64> g_saved;
u32 g_heap = 0, g_coop = 0, g_width = 0, g_floor = 0, g_player = 0;

float LF(u8* b, u32 a) { return mem::LF(b, a); }
void WF(gen_harness::GuestMem& m, u32 a, float f) {
  u32 u;
  std::memcpy(&u, &f, 4);
  m.W32(a, u);
}
void W16(gen_harness::GuestMem& m, u32 a, u32 v) { m.W8(a, static_cast<u8>(v >> 8)), m.W8(a + 1, static_cast<u8>(v)); }
void Name(gen_harness::GuestMem& m, u32 at, const std::string& s) {
  for (u32 i = 0; i < s.size(); i++) m.W8(at + i, static_cast<u8>(s[i]));
}
void Log(PPCContext& ctx, u8* base, u32 fn) {
  Call c{fn, ctx.r3.u32, ctx.r4.u32, ctx.r5.u32, ctx.r6.u32, ctx.r7.u32, ctx.r8.u32};
  if (fn == 0x8224C8B8) c.f[0] = LF(base, c.r4), c.f[1] = LF(base, c.r4 + 4), c.f[2] = LF(base, c.r5), c.f[3] = LF(base, c.r5 + 4);
  if (fn == 0x82372CF8) c.f[0] = LF(base, c.r4 + 8), c.f[1] = LF(base, c.r4 + 12);  // (a grab message: its point)
  if (fn == 0x8239C9A0) c.f[0] = LF(base, c.r4), c.f[1] = LF(base, c.r4 + 4);
  g_calls.push_back(c);
}
void Vcall(PPCContext& ctx, u8* base) { Log(ctx, base, 0xF0000000 | ctx.r11.u32), ctx.r3.u64 = 1; }
PPCFunc* Resolve(u32) { return &Vcall; }
}  // namespace

#define FAKE(name, ...) \
  extern "C" REX_FUNC(sub_##name) { Log(ctx, base, 0x##name); __VA_ARGS__; }
FAKE(82240348, ctx.r3.u64 = 0)
FAKE(82242798, ctx.r3.u64 = 0)
FAKE(8224C478, ctx.r3.u64 = 1)
FAKE(8224C8B8, ctx.r3.u64 = 1)
FAKE(8224ECC8, )
FAKE(82372CF8, ctx.r3.u64 = 0)
FAKE(82377770, ctx.r3.u64 = 1)
FAKE(8239C9A0, )
FAKE(8239CA60, )
FAKE(8239CB00, )
FAKE(823C2D80, ctx.r3.u64 = g_floor)
extern "C" REX_FUNC(HodFloorProbe_Enemy) { sub_823C2D80(ctx, base); }  // (the mod host's redirect of that call: collision.cpp)
FAKE(823C3150, ctx.r3.u64 = 7)
FAKE(823D31C8, )
FAKE(8243F6D0, ctx.r3.u64 = g_coop)
FAKE(824457B8, ctx.r3.u64 = kObj)
FAKE(8245CD58, ctx.r3.u64 = g_player)
FAKE(82592800, ctx.r3.u64 = g_width)
FAKE(82592868, ctx.r3.u64 = 65520)
FAKE(82594CA8, ctx.r3.u64 = kSet)
FAKE(82656530, )
extern "C" REX_FUNC(__imp__RtlEnterCriticalSection) {}
extern "C" REX_FUNC(__imp__RtlLeaveCriticalSection) {}
extern "C" REX_FUNC(sub_825FC4B0) { Log(ctx, base, 0x825FC4B0), ctx.r3.u64 = g_heap, g_heap += 16; }
extern "C" REX_FUNC(sub_82454930) {  // (the direction from r4's pair: its unit vector into r3)
  const float x = LF(base, ctx.r4.u32), y = LF(base, ctx.r4.u32 + 4), n = std::sqrt(x * x + y * y);
  const float v[2] = {n > 0 ? x / n : 0, n > 0 ? y / n : 0};
  for (u32 i = 0; i < 2; i++) {
    u32 u;
    std::memcpy(&u, &v[i], 4);
    mem::S32(base, ctx.r3.u32 + 4 * i, u);
  }
}
extern "C" REX_FUNC(sub_823916C0) {  // (a full list gets another item: r3 the list, r5 its address)
  Log(ctx, base, 0x823916C0);
  const u32 list = ctx.r3.u32, item = mem::L32(base, ctx.r5.u32);
  if (!mem::L32(base, list + 4)) mem::S32(base, list + 4, kList), mem::S32(base, list + 8, kList), mem::S32(base, list + 12, kList + 400);
  const u32 end = mem::L32(base, list + 8);
  mem::S32(base, end, item), mem::S32(base, list + 8, end + 4);
}
#define REGS(n)                                                                                                   \
  extern "C" REX_FUNC(__savegprlr_##n) {                                                                          \
    for (PPCRegister* r : {&ctx.r12, &ctx.r25, &ctx.r26, &ctx.r27, &ctx.r28, &ctx.r29, &ctx.r30, &ctx.r31})       \
      g_saved.push_back(r->u64);                                                                                  \
  }                                                                                                               \
  extern "C" REX_FUNC(__restgprlr_##n) {                                                                          \
    for (PPCRegister* r : {&ctx.r31, &ctx.r30, &ctx.r29, &ctx.r28, &ctx.r27, &ctx.r26, &ctx.r25, &ctx.r12})       \
      r->u64 = g_saved.back(), g_saved.pop_back();                                                                \
  }
REGS(25) REGS(26) REGS(27) REGS(28)

#include "gen/wideplace.inc"
extern "C" REX_FUNC(sub_8245C990);
extern "C" REX_FUNC(sub_82378650);
extern "C" REX_FUNC(sub_82398E00);
extern "C" REX_FUNC(sub_82398EE8);
extern "C" REX_FUNC(sub_8239BEB8);
extern "C" REX_FUNC(sub_8239C2D0);
extern "C" REX_FUNC(sub_82240970);
// (the loader's body, as levelrules_ports.cpp includes it)
static void port_stage_load(PPCContext& __restrict ctx, u8* base) {
  ::hod::wideplace::Load wide;
#include "../ports/wp_stage_load.inc"
}

namespace {
gen_harness::GuestMem g_a, g_b;  // (the input and the original's result; the port's)

struct Run {
  std::vector<Call> calls;
  u32 r3 = 0;
};
template <class F>
Run One(gen_harness::GuestMem& m, F* fn, const std::function<void(PPCContext&)>& regs) {
  PPCContext c = gen_harness::NewContext(kStack);
  regs(c);
  g_calls.clear(), g_saved.clear(), g_heap = kHeapAt;
  fn(c, m.base());
  return {g_calls, c.r3.u32};
}
// Both on the same input (g_a): equal calls, result and memory (the stack left out)
template <class F, class G>
bool Same(F* gen, G* port, const std::function<void(PPCContext&)>& regs, const char* what) {
  g_b.CopyFrom(g_a);
  const Run p = One(g_b, port, regs), o = One(g_a, gen, regs);
  bool ok = o.calls == p.calls && o.r3 == p.r3;
  for (u32 at : {kSet, kObj, kHeapAt, kVt, kList, kOut}) ok &= gen_harness::GuestMem::FirstDiff(g_a, g_b, at, 0x8000) == 0;
  EXPECT(ok, "%s: the port is not the game's own (%zu / %zu calls)", what, o.calls.size(), p.calls.size());
  return ok;
}

struct P {
  int x, y, x2 = 0, y2 = 0;
  u32 gate = 0;
  u32 bytes = 0;  // (a gimmick's parameters)
};
struct File {
  std::vector<P> players, pools, enemies, gimmicks;
};
int Clamp(int v, int hi) { return v > hi ? hi : v; }
// The old list as the tools write it (the nearest place it can say), the wide table behind it when `wide`
void Write(gen_harness::GuestMem& m, const File& f, bool wide) {
  for (u32 i = 0; i < 0x8000; i += 4) m.W32(kSet + i, 0);
  u32 at = 0x40;
  const auto begin = [&](u32 field) { m.W32(kSet + field, at); };
  begin(4);
  for (const P& p : f.players) W16(m, kSet + at, static_cast<u32>(Clamp(p.x, 16383) * 2 + 1)), W16(m, kSet + at + 2, static_cast<u32>(Clamp(p.y, 8191))), at += 4;
  at += 24, begin(8);
  for (const P& p : f.pools) {
    const u32 r = kSet + at;
    W16(m, r, static_cast<u32>(Clamp(p.x, 32767))), W16(m, r + 2, p.gate | (static_cast<u32>(Clamp(p.y, 8191)) & 0x3FFF));
    W16(m, r + 4, static_cast<u32>(Clamp(p.x2, 32767))), W16(m, r + 6, static_cast<u32>(Clamp(p.y2, 8191)));
    m.W8(r + 8, 3), m.W8(r + 9, 4), m.W8(r + 10, 1), m.W32(r + 12, 99), Name(m, r + 16, "bat"), at += 40;
  }
  begin(12);
  for (const P& p : f.enemies) {
    m.W32(kSet + at, 5), W16(m, kSet + at + 4, static_cast<u32>(Clamp(p.x, 16383) * 2 + 1));
    W16(m, kSet + at + 6, p.gate | (static_cast<u32>(Clamp(p.y, 8191)) & 0x3FFF)), Name(m, kSet + at + 8, "zombi"), at += 32;
  }
  begin(16);
  const u32 g0 = at;
  for (const P& p : f.gimmicks) {
    W16(m, kSet + at, p.gate | p.bytes), W16(m, kSet + at + 2, static_cast<u32>(Clamp(p.x, 32767)));
    W16(m, kSet + at + 4, static_cast<u32>(Clamp(p.y, 32767))), Name(m, kSet + at + 6, "candle"), at += 32 + p.bytes;
  }
  m.W32(kSet + 20, at - g0);
  W16(m, kSet + 24, static_cast<u32>(f.players.size())), W16(m, kSet + 26, static_cast<u32>(f.pools.size()));
  W16(m, kSet + 28, static_cast<u32>(f.enemies.size()));
  if (!wide) return;
  m.W32(kSet + wp::kHeadMagic, wp::kMagic), m.W32(kSet + wp::kHeadOffset, at);
  const u32 t = kSet + at;
  u32 o = t + wp::kTableHead;
  const auto put = [&](int v) { m.W32(o, static_cast<u32>(v)), o += 4; };
  for (const P& p : f.players) put(p.x), put(p.y);
  for (const P& p : f.pools) put(p.x), put(p.y), put(p.x2), put(p.y2);
  for (const P& p : f.enemies) put(p.x), put(p.y);
  for (const P& p : f.gimmicks) put(p.x), put(p.y);
  m.W32(t, wp::kMagic), m.W32(t + 4, o - t), m.W32(t + 8, static_cast<u32>(f.players.size()));
  m.W32(t + 12, static_cast<u32>(f.pools.size())), m.W32(t + 16, static_cast<u32>(f.enemies.size()));
  m.W32(t + 20, static_cast<u32>(f.gimmicks.size()));
}
bool Here(u32 gate) { return gate == 0x4000 ? g_coop != 0 : gate == 0x8000 ? g_coop == 0 : true; }

// What the loader must pass on, in its order
void ExpectLoad(const File& f, const std::vector<Call>& calls, const char* what) {
  size_t k = 0;
  const auto next = [&](u32 fn) -> const Call* {
    while (k < calls.size() && calls[k].fn != fn) ++k;
    return k < calls.size() ? &calls[k++] : nullptr;
  };
  for (const P& p : f.gimmicks)
    if (Here(p.gate)) {
      const Call* c = next(0x82377770);
      EXPECT(c && static_cast<int>(c->r4) == p.x && static_cast<int>(c->r5) == p.y && c->r7 == p.bytes, "%s: a gimmick at %d, %d", what, p.x, p.y);
    }
  for (const P& p : f.pools)
    if (Here(p.gate)) {
      const Call* c = next(0x8224C8B8);
      EXPECT(c && c->f[0] == p.x && c->f[1] == p.y && c->f[2] == p.x2 && c->f[3] == p.y2, "%s: a pool at %d, %d", what, p.x, p.y);
    }
  for (const P& p : f.enemies)
    if (Here(p.gate)) {
      const Call* c = next(0x8224C478);
      EXPECT(c && static_cast<int>(c->r4) == p.x && static_cast<int>(c->r5) == p.y && c->r6 == 1 && c->r7 == 5, "%s: an enemy at %d, %d", what, p.x, p.y);
    }
}
}  // namespace

int main() {
  gen_harness::g_resolve = &Resolve;
  for (auto [at, size] : {std::pair<u32, u32>{kSet, 0x8000}, {kObj, 0x8000}, {kHeapAt, 0x8000}, {kVt, 0x8000}, {kList, 0x8000}, {kOut, 0x8000},
                          {kStack - 0x8000, 0x10000}, {0x8291D000, 0x2000}, {0x82100000, 0x100000}, {0x828F5000, 0x1000}})
    g_a.Map(at, size);
  g_a.W32(0x8291D8F4, kObj + 0x4000), g_a.W32(0x8291D8FC, kObj + 0x5000);  // (the enemy and gimmick managers)
  g_a.W32(0x8291D9C8, kObj + 0x6000), g_a.W32(kObj + 0x6000 + 72, 2);      // (the stage list: a stage file is there)
  std::mt19937 rng(1220);
  const auto pick = [&](int lo, int hi) { return lo + static_cast<int>(rng() % static_cast<unsigned>(hi - lo + 1)); };
  const auto file = [&](int x, int y, int gx) {
    const u32 gates[] = {0, 0x4000, 0x8000, 0xC000};
    File f;
    for (int i = pick(1, 6); i > 0; i--) f.players.push_back({pick(0, x), pick(0, y)});
    for (int i = pick(0, 5); i > 0; i--) f.pools.push_back({pick(0, x), pick(0, y), pick(0, x), pick(0, y), gates[pick(0, 3)]});
    for (int i = pick(0, 9); i > 0; i--) f.enemies.push_back({pick(0, x), pick(0, y), 0, 0, gates[pick(0, 3)]});
    for (int i = pick(0, 9); i > 0; i--) f.gimmicks.push_back({pick(-500, gx), pick(-500, gx), 0, 0, gates[pick(0, 3)], static_cast<u32>(pick(0, 5) * 4)});
    return f;
  };
  const auto stage = [](PPCContext& c) { c.r3.u64 = kObj; };

  // ---- the loader
  for (int i = 0; i < 400; i++) {
    g_coop = rng() & 1;
    const File f = file(16383, 8191, 32767);
    Write(g_a, f, false);
    if (i == 0) EXPECT(!wp::TableOf(g_a.base(), kSet).on && wp::TableOf(g_a.base(), kSet).why == wp::Why::kNone, "no table");
    Same(&gen_sub_82594D80, &port_stage_load, stage, "the loader without a table");
    ExpectLoad(f, One(g_a, &port_stage_load, stage).calls, "no table");
    const File w = file(65535, 65535, 65535);
    Write(g_a, w, true);
    EXPECT(wp::TableOf(g_a.base(), kSet).on, "a table");
    ExpectLoad(w, One(g_a, &port_stage_load, stage).calls, "a table");
  }
  // a table that does not fit: the old list, as the game reads it
  {
    g_coop = 0;
    File w;
    w.players = {{50000, 60000}}, w.pools = {{40000, 30000, 41000, 31000}}, w.enemies = {{33000, 9000}}, w.gimmicks = {{40000, 2}};
    Write(g_a, w, true);
    const u32 off = g_a.R32(kSet + wp::kHeadOffset);
    const struct {
      u32 at, value;
      wp::Why why;
    } bad[] = {{kSet + wp::kHeadOffset, off + 2, wp::Why::kOffset},  {kSet + wp::kHeadOffset, 0, wp::Why::kOffset},
               {kSet + wp::kHeadOffset, off - 4, wp::Why::kOffset},  {kSet + wp::kHeadOffset, 0x7FFFFFFC, wp::Why::kOffset},
               {kSet + off, 0x57504C32, wp::Why::kMagic},            {kSet + off + 4, 12, wp::Why::kSize},
               {kSet + off + 8, 2, wp::Why::kCounts},                {kSet + off + 12, 0, wp::Why::kCounts},
               {kSet + off + 16, 0xFFFFFFFF, wp::Why::kCounts},      {kSet + off + 20, 0x20000001, wp::Why::kSize}};
    for (const auto& b : bad) {
      const u32 was = g_a.R32(b.at);
      g_a.W32(b.at, b.value);
      const wp::Table t = wp::TableOf(g_a.base(), kSet);
      EXPECT(!t.on && t.why == b.why && wp::Text(t.why)[0], "a bad table at +%X", b.at - kSet);
      Same(&gen_sub_82594D80, &port_stage_load, stage, "a bad table");
      g_a.W32(b.at, was);
    }
    EXPECT(wp::TableOf(g_a.base(), kSet).on, "the good one again");
  }

  // ---- the player's start and way back
  g_a.W32(0x8291D968, kObj + 0x1000);                                           // (the player list)
  g_a.W32(kObj + 0x1004, kObj + 0x2000), g_a.W32(kObj + 0x1008, kObj + 0x2000 + 808 * 3);
  g_a.W32(kObj + 0x1014, kObj + 0x3800);                                        // (+20 its seats)
  g_player = kObj + 0x3000;
  for (int i = 0; i < 300; i++) {
    const bool wide = i & 1;
    const File f = wide ? file(65535, 65535, 1000) : file(16383, 8191, 1000);
    Write(g_a, f, wide);
    const u32 seat = static_cast<u32>(pick(0, 5));
    const P& p = f.players[seat % f.players.size()];
    const auto make = [&](PPCContext& c) { c.r3.u64 = 1, c.r4.u64 = seat; };
    const auto back = [&](PPCContext& c) { c.r3.u64 = kOut, c.r4.u64 = 0x10001; };
    g_a.W32(g_player + 2324, seat);
    if (!wide) {
      Same(&gen_sub_8245C990, &sub_8245C990, make, "a player's start without a table");
      Same(&gen_sub_82378650, &sub_82378650, back, "a player's way back without a table");
    }
    One(g_a, &sub_8245C990, make);
    EXPECT(LF(g_a.base(), kObj + 2276) == p.x && LF(g_a.base(), kObj + 2280) == p.y, "seat %u starts at %d, %d (%f, %f)", seat, p.x, p.y,
           LF(g_a.base(), kObj + 2276), LF(g_a.base(), kObj + 2280));
    One(g_a, &sub_82378650, back);
    EXPECT(LF(g_a.base(), kOut) == p.x && LF(g_a.base(), kOut + 4) == p.y, "seat %u comes back at %d, %d", seat, p.x, p.y);
  }

  // ---- the magnet hook's and the moving floor's points
  g_a.W32(0x8291D918, kObj + 0x7000);  // (the stage: the room lookup runs)
  for (int i = 0; i < 400; i++) {
    const bool wide = i & 1;
    wp::g_wide = wide;
    const int n = pick(1, 5), lo = wide ? 0 : -32768, hi = wide ? 65535 : 32767;
    std::vector<P> pts;
    for (int k = 0; k < n; k++) pts.push_back({pick(lo, hi), pick(lo, hi)});
    for (u32 a = kObj; a < kObj + 0x400; a += 4) g_a.W32(a, 0);
    g_a.W32(kObj, kVt), g_a.W32(kObj + 228, 1);
    g_a.W32(kObj + 84, kList + 0x200), g_a.W32(kObj + 88, kList + 0x200 + 4 * static_cast<u32>(n));  // (the sprites)
    g_a.W32(kObj + 240, kList), g_a.W32(kObj + 244, kList + 4 * static_cast<u32>(n));
    W16(g_a, kObj + 232, static_cast<u32>(pts[0].x)), W16(g_a, kObj + 234, static_cast<u32>(pts[0].y));
    for (int k = 0; k < n; k++) {
      const u32 item = kHeapAt + 0x1000 + 4 * static_cast<u32>(k);
      g_a.W32(kList + 4 * static_cast<u32>(k), item), W16(g_a, item, static_cast<u32>(pts[k].x)), W16(g_a, item + 2, static_cast<u32>(pts[k].y));
    }
    if (!wide) {
      Same(&gen_sub_82398E00, &sub_82398E00, stage, "the hook's draw");
      Same(&gen_sub_82398EE8, &sub_82398EE8, stage, "the hook's update");
    }
    int k = 0;
    for (const Call& c : One(g_a, &sub_82398E00, stage).calls)
      if (c.fn == 0x823D31C8) {
        EXPECT(static_cast<int>(c.r5) == pts[k].x && static_cast<int>(c.r6) == pts[k].y, "hook point %d drawn", k);
        ++k;
      }
    EXPECT(k == n, "%d of %d hook points drawn", k, n);
    k = 0;
    for (const Call& c : One(g_a, &sub_82398EE8, stage).calls) {
      if (c.fn == 0x823C3150) EXPECT(static_cast<int>(c.r4) == pts[0].x && static_cast<int>(c.r5) == pts[0].y, "the hook's room");
      if (c.fn == 0x82372CF8) {
        EXPECT(c.f[0] == pts[k].x && c.f[1] == pts[k].y, "hook grab point %d: %f, %f, not %d, %d", k, c.f[0], c.f[1], pts[k].x, pts[k].y);
        ++k;
      }
    }
    EXPECT(k == n, "%d of %d grab points", k, n);

    // the floor: its set-up from parameter words, then a step towards a point
    for (u32 a = kObj; a < kObj + 0x400; a += 4) g_a.W32(a, 0);
    g_a.W32(kObj, kVt);
    const u32 words = kObj + 0x700;
    g_a.W32(words, 1), g_a.W32(words + 4, rng() & 1), g_a.W32(words + 8, 1), g_a.W32(words + 12, static_cast<u32>(pick(-9, 9) | 1)), g_a.W32(words + 16, 0);
    for (int j = 0; j < n; j++) g_a.W32(words + 20 + 8 * static_cast<u32>(j), static_cast<u32>(pts[j].x)), g_a.W32(words + 24 + 8 * static_cast<u32>(j), static_cast<u32>(pts[j].y));
    const auto setup = [&](PPCContext& c) { c.r3.u64 = kObj, c.r4.u64 = 111, c.r5.u64 = 222, c.r6.u64 = words, c.r7.u64 = 20 + 8 * static_cast<u64>(n); };
    g_b.CopyFrom(g_a);
    const bool back = static_cast<i32>(g_a.R32(words + 12)) < 0 && g_a.R32(words + 4) == 0;  // (it starts at its last point)
    One(g_b, &sub_8239BEB8, setup);
    const P& first = pts[back ? n - 1 : 0];
    EXPECT(LF(g_b.base(), kObj + 244) == first.x && LF(g_b.base(), kObj + 248) == first.y, "a floor starts at %d, %d (%f, %f)", first.x, first.y,
           LF(g_b.base(), kObj + 244), LF(g_b.base(), kObj + 248));
    if (!wide) Same(&gen_sub_8239BEB8, &sub_8239BEB8, setup, "the floor's set-up");
    else g_a.CopyFrom(g_b);
    const u32 to = static_cast<u32>(pick(0, n - 1));
    g_a.W32(kObj + 308, to), g_a.W32(kObj + 304, 0), g_a.W8(kObj + 264, 1), g_a.W32(kObj + 260, 200);
    WF(g_a, kObj + 244, static_cast<float>(pts[to].x - 500)), WF(g_a, kObj + 248, static_cast<float>(pts[to].y + 300));  // (it never arrives: the next point is a fake's)
    const auto step = [&](PPCContext& c) { c.r3.u64 = kObj, c.f1.f64 = 1.0 / 60; };
    if (!wide) Same(&gen_sub_8239C2D0, &sub_8239C2D0, step, "the floor's step");
  }
  // a floor's step in a wide stage: it goes to its point, 1 px of the 2 left
  wp::g_wide = true;
  for (const P& p : {P{40000, 50000}, P{65520, 65520}, P{32768, 8}}) {
    for (u32 a = kObj; a < kObj + 0x400; a += 4) g_a.W32(a, 0);
    const u32 item = kHeapAt + 0x1000;
    g_a.W32(kObj, kVt), g_a.W32(kObj + 316, kList), g_a.W32(kObj + 320, kList + 4), g_a.W32(kList, item);
    W16(g_a, item, static_cast<u32>(p.x)), W16(g_a, item + 2, static_cast<u32>(p.y));
    g_a.W32(kObj + 264, 0x01000000), g_a.W32(kObj + 260, 60);  // (60 px a second)
    WF(g_a, kObj + 244, static_cast<float>(p.x - 2)), WF(g_a, kObj + 248, static_cast<float>(p.y));
    PPCContext c = gen_harness::NewContext(kStack);
    c.r3.u64 = kObj, c.f1.f64 = 1.0 / 60;
    g_calls.clear(), g_saved.clear();
    sub_8239C2D0(c, g_a.base());
    const float x = LF(g_a.base(), kObj + 244), y = LF(g_a.base(), kObj + 248);
    EXPECT(std::fabs(x - (p.x - 1)) < 0.1f && std::fabs(y - p.y) < 0.1f, "a floor near %d, %d went to %f, %f", p.x, p.y, x, y);
  }
  wp::g_wide = false;

  // ---- the drop to the floor
  for (int i = 0; i < 300; i++) {
    const bool past = i & 1;
    const int x = past ? pick(32768, 65500) : pick(-200, 32767), y = past ? pick(32768, 65000) : pick(-200, 32700);
    for (u32 a = kObj; a < kObj + 0x400; a += 4) g_a.W32(a, 0);
    g_a.W8(kObj + 278, 1), g_a.W8(kObj + 293, 1), g_a.W32(kObj, kVt);
    WF(g_a, kObj + 88, static_cast<float>(x)), WF(g_a, kObj + 92, static_cast<float>(y)), WF(g_a, kObj + 404, 32.f);
    g_width = 65520, g_floor = 8;
    if (!past) Same(&gen_sub_82240970, &sub_82240970, stage, "the drop");
    g_a.W8(kObj + 280, 0), WF(g_a, kObj + 92, static_cast<float>(y));
    bool asked = false;
    for (const Call& c : One(g_a, &sub_82240970, stage).calls)
      if (c.fn == 0x823C2D80) {
        asked = true;
        EXPECT(static_cast<int>(c.r3) == x && static_cast<int>(c.r4) == y + 32, "the floor below %d, %d was asked at %d, %d", x, y, static_cast<int>(c.r3), static_cast<int>(c.r4));
      }
    EXPECT(asked, "the floor was asked (%d)", i);
    // a script enemy that hangs in the air (scriptenemy/standins.h Hangs): asked once like all, never moved, and walls hold it as before
    static uint32_t hanging = 0;
    ::hod::scriptenemy::g_hangs.store([](uint32_t e) { return e == hanging; });
    for (const bool hangs : {true, false}) {
      hanging = hangs ? kObj : kObj + 0x1000;   // (another one hangs: this one drops)
      g_a.W8(kObj + 280, 0), WF(g_a, kObj + 92, static_cast<float>(y));
      const auto r = One(g_a, &sub_82240970, stage);
      bool floor = false;
      for (const Call& c : r.calls) floor = floor || c.fn == 0x823C2D80 || c.fn == 0x8224ECC8;
      EXPECT(floor == !hangs, "hangs %d: the floor was asked: %d", hangs, floor);
      EXPECT(g_a.R8(kObj + 293) == 1 && g_a.R8(kObj + 280) == 1, "hangs %d: walls hold it %d, asked once %d", hangs, g_a.R8(kObj + 293), g_a.R8(kObj + 280));
      if (hangs) EXPECT(LF(g_a.base(), kObj + 92) == static_cast<float>(y), "it moved from %d to %f", y, LF(g_a.base(), kObj + 92));
    }
    ::hod::scriptenemy::g_hangs.store(nullptr);
  }

  // ---- a row's words (lr_mem.h)
  for (int px = 0; px <= 65535; px++) {
    const u32 x = px > 16383 ? 0x20000u | (static_cast<u32>(px) << 1 | 1) : static_cast<u32>(px) << 1 | 1;
    const u32 y = px > 8191 ? (static_cast<u32>(px) & 0x1FFF) | 0x4000 | (static_cast<u32>(px) >> 13) << 16 : static_cast<u32>(px) | 0x4000;
    const u32 g = px > 32767 ? static_cast<u32>(px) + 0x10000 : static_cast<u32>(px);
    if (mem::RowX(x) != px || mem::RowY(y) != px || mem::RowGimmick(g) != px || x > mem::kRowXMax || y > mem::kRowYMax || g > mem::kRowGimmickMax) {
      EXPECT(false, "the words of %d", px);
      break;
    }
  }
  for (u32 v = 0; v < 0x10000; v++)
    if (mem::RowX(v) != mem::PlacementX(v) || mem::RowY(v) != mem::PlacementY(v) || mem::RowGimmick(v) != static_cast<int16_t>(v)) {
      EXPECT(false, "the 16-bit word %X reads as ever", v);
      break;
    }
  std::printf("test_wideplace: %s\n", g_fail ? "FAIL" : "PASS");
  return g_fail ? 1 : 0;
}
