// openhod: the effects' list (src/hod/ports/effects.cpp) against the game's originals (gen/effects.inc): the look-up in
// both maps with gone handles, the update and the draw of an effect, what they call with which values and what they leave
// the caller; and that the port takes the list's lock once where the game takes it three times.
#include "gen_harness.h"

#include <algorithm>
#include <bit>
#include <map>
#include <random>
#include <vector>

#include "../ports/port_common.h"

#define SAVE(n) extern "C" REX_FUNC(__savegprlr_##n) { Save(ctx, base, n); }
#define REST(n) extern "C" REX_FUNC(__restgprlr_##n) { Rest(ctx, base, n); }
namespace {
void Save(PPCContext& c, u8* base, int n) {
  const u64 r[] = {c.r29.u64, c.r30.u64, c.r31.u64};
  for (int i = n; i < 32; ++i) REX_STORE_U64(c.r1.u32 - 8 * (33 - i), r[i - 29]);
  REX_STORE_U32(c.r1.u32 - 8, c.r12.u32);
}
void Rest(PPCContext& c, u8* base, int n) {
  u64* r[] = {&c.r29.u64, &c.r30.u64, &c.r31.u64};
  for (int i = n; i < 32; ++i) *r[i - 29] = REX_LOAD_U64(c.r1.u32 - 8 * (33 - i));
  c.r12.u64 = REX_LOAD_U32(c.r1.u32 - 8);
  c.lr = c.r12.u64;
}

constexpr u32 kHolder = 0x41000000, kList = 0x41000100, kNodes = 0x41010000, kGone = 0x41080000, kObjects = 0x42000000;
constexpr u32 kTable = 0x43000000, kArgs = 0x43001000, kStack = 0x46010000;
struct Call {
  u32 what, r3, lr;
  u64 f1;
  bool flush;
  bool operator==(const Call&) const = default;
};
std::vector<Call> g_calls;
int g_held = 0, g_locks = 0;
bool g_keep = true, g_flush_left = false;  // what vt+12 answers; the mode the fakes leave
void Note(PPCContext& ctx, u32 what, u32 r3) {
  g_calls.push_back({what, r3, u32(ctx.lr), std::bit_cast<u64>(ctx.f1.f64), (ctx.fpscr.csr & 0x8040) != 0});
  EXPECT(g_held == 0, "%u was called with the list's lock held", what);
}
}  // namespace
SAVE(29) REST(29)

#define X(n) extern "C" REX_FUNC(n);
X(sub_825C01B8) X(sub_822329C8) X(sub_82232BA0) X(sub_82232DD0) X(sub_82232E90)
X(__imp__RtlEnterCriticalSection) X(__imp__RtlLeaveCriticalSection)
#undef X
#include "gen/effects.inc"

extern "C" REX_FUNC(__imp__RtlEnterCriticalSection) {
  EXPECT(ctx.r3.u32 == kList + 76, "another lock");
  ++g_held, ++g_locks;
}
extern "C" REX_FUNC(__imp__RtlLeaveCriticalSection) {
  EXPECT(ctx.r3.u32 == kList + 76 && g_held > 0, "a lock left that was not taken");
  --g_held;
}
extern "C" REX_FUNC(sub_825C01B8) {  // the time of a frame
  Note(ctx, 1, ctx.r3.u32);
  ctx.f1.f64 = 1.0 / 3;
}
extern "C" REX_FUNC(sub_822329C8) { Note(ctx, 2, REX_LOAD_U32(ctx.r3.u32)); }
#define FAKE(name, what) extern "C" REX_FUNC(name) { Note(ctx, what, ctx.r3.u32); ctx.f1.f64 = 7; ctx.fpscr.SetFlushMode(g_flush_left); }
FAKE(Update, 3) FAKE(Draw, 5)
extern "C" REX_FUNC(Stays) {
  Note(ctx, 4, ctx.r3.u32);
  ctx.r3.u64 = 0x12300 + g_keep;  // (the answer is a byte)
  ctx.fpscr.SetFlushMode(g_flush_left);
}

int main() {
  gen_harness::g_resolve = [](u32 a) -> PPCFunc* { return a == 0x1000 ? Update : a == 0x2000 ? Stays : a == 0x3000 ? Draw : nullptr; };
  gen_harness::GuestMem m;
  m.Map(0x8291D000, 0x1000), m.Map(kHolder, 0x100000), m.Map(kObjects, 0x10000), m.Map(kTable, 0x2000), m.Map(kStack - 0x10000, 0x11000);
  m.W32(kTable + 8, 0x1000), m.W32(kTable + 12, 0x2000), m.W32(kTable + 16, 0x3000);
  std::mt19937 rnd(1216);
  const auto pick = [&](int lo, int hi) { return int(lo + rnd() % u32(hi - lo + 1)); };
  u32 next = 0;
  const auto node = [&] { return kNodes + 32 * next++; };
  const auto tree = [&](u32 map, const std::map<u32, u32>& in) {  // a balanced tree with its head, as the game's std::map
    const u32 head = node();
    m.W8(head + 21, 1);
    const std::vector<std::pair<u32, u32>> v(in.begin(), in.end());
    const auto build = [&](auto& self, int lo, int hi) -> u32 {
      if (lo >= hi) return head;
      const int mid = (lo + hi) / 2;
      const u32 n = node();
      m.W8(n + 21, 0), m.W32(n + 12, v[mid].first), m.W32(n + 16, v[mid].second);
      m.W32(n, self(self, lo, mid)), m.W32(n + 8, self(self, mid + 1, hi));
      return n;
    };
    m.W32(head + 4, build(build, 0, int(v.size())));
    m.W32(map + 4, head);
  };
  struct Left {
    u64 r3, lr, f31;
    u32 csr;
    bool operator==(const Left&) const = default;
  };
  const auto run = [&](PPCFunc* f, u32 r3, u32 r4, bool flush, int& locks) {
    PPCContext c = gen_harness::NewContext(kStack - 0x400);
    c.fpscr.InitHost();
    c.vscr.nj = 1;
    if (flush) c.fpscr.EnableFlushMode();
    c.r3.u64 = r3, c.r4.u64 = r4, c.lr = 0x82000000, c.f31.f64 = 31;
    c.r29.u64 = 29, c.r30.u64 = 30, c.r31.u64 = 31;
    g_calls.clear(), g_locks = 0;
    f(c, m.base());
    EXPECT(c.r1.u32 == kStack - 0x400 && c.r29.u64 == 29 && c.r30.u64 == 30 && c.r31.u64 == 31, "a register was not kept");
    EXPECT(g_held == 0, "the lock is still held");
    locks = g_locks;
    const Left l{c.r3.u64, c.lr, c.f31.u64, c.fpscr.csr & ~0x3Fu};
    c.fpscr.DisableFlushModeUnconditional();
    return l;
  };

  int found = 0, gone_n = 0, missing = 0, removed = 0, nulls = 0;
  for (int world = 0; world < 600; ++world) {
    next = 0;
    m.W32(0x8291D8F0, world % 40 == 7 ? 0 : kHolder), m.W32(kHolder, world % 40 == 8 ? 0 : kList);
    const bool locked = pick(0, 4) != 0;
    m.W8(kList + 104, locked);
    std::map<u32, u32> in[2];
    std::vector<u32> handles;
    for (auto& map : in)
      for (int i = pick(0, 40); i > 0; --i) {
        const u32 h = pick(0, 3) ? u32(pick(1, 200)) : u32(rnd());
        const u32 o = kObjects + 32 * u32(pick(0, 200));
        map[h] = pick(0, 30) ? o : 0;  // (a handle without an object)
        handles.push_back(h);
      }
    tree(kList + 32, in[0]), tree(kList + 44, in[1]);
    const int gone = pick(0, 2) ? pick(0, 6) : 0;
    m.W32(kList + 60, gone ? kGone : 0), m.W32(kList + 64, gone ? kGone + 4 * gone : 0);
    for (int i = 0; i < gone; ++i) m.W32(kGone + 4 * i, handles.empty() || pick(0, 2) == 0 ? u32(pick(1, 200)) : handles[rnd() % handles.size()]);
    for (int q = 0; q < 60; ++q) {
      const u32 h = handles.empty() || pick(0, 4) == 0 ? u32(pick(0, 210)) : handles[rnd() % handles.size()];
      const bool flush = pick(0, 1);
      g_keep = pick(0, 2) != 0, g_flush_left = pick(0, 1);
      m.W32(kArgs, h);
      int la = 0, lb = 0;
      const Left a = run(sub_82232BA0, kArgs, 0, flush, la), b = run(gen_sub_82232BA0, kArgs, 0, flush, lb);
      EXPECT(a == b, "the object of %X: %llX, the game %llX", h, a.r3, b.r3);
      const bool there = m.R32(0x8291D8F0) && m.R32(kHolder);
      EXPECT(la == (there && locked ? 1 : 0), "%d locks for a look-up, the game %d", la, lb);
      if (there) {
        bool is_gone = false;
        for (int i = 0; i < gone; ++i) is_gone = is_gone || m.R32(kGone + 4 * i) == h;
        const bool in_map = in[0].count(h) || in[1].count(h);
        found += b.r3 != 0, gone_n += is_gone && in_map, missing += !is_gone && !in_map, nulls += !is_gone && in_map && b.r3 == 0;
      }
      for (const bool draw : {false, true}) {
        for (u32 o = 0; o < 201; ++o) {
          const u32 at = kObjects + 32 * o;
          m.W32(at, kTable);
          m.W32(at + 8, std::bit_cast<u32>(pick(0, 9) ? float(pick(0, 100)) * 0.1f : 1e-40f));
          m.W32(at + 12, std::bit_cast<u32>(pick(0, 9) ? float(pick(0, 9999)) * 0.01f : 2e-40f));
        }
        const std::vector<u8> was(m.base() + kObjects, m.base() + kObjects + 32 * 201);
        const Left c = run(draw ? sub_82232E90 : sub_82232DD0, 0x99, h, flush, la);
        const std::vector<u8> port(m.base() + kObjects, m.base() + kObjects + 32 * 201);
        const auto calls = g_calls;
        std::copy(was.begin(), was.end(), m.base() + kObjects);
        const Left d = run(draw ? gen_sub_82232E90 : gen_sub_82232DD0, 0x99, h, flush, lb);
        EXPECT(c == d && calls == g_calls && std::equal(port.begin(), port.end(), m.base() + kObjects),
               "%s of %X: left %llX mode %X, the game %llX mode %X; %zu calls, the game %zu", draw ? "the draw" : "the update", h,
               c.r3, c.csr, d.r3, d.csr, calls.size(), g_calls.size());
        EXPECT(la == (there && locked ? 1 : 0) && lb >= la, "%d locks, the game %d", la, lb);
        for (const Call& x : calls) removed += x.what == 2;
      }
      if (g_fail > 20) return 1;
    }
  }
  EXPECT(found > 5000 && gone_n > 500 && missing > 500 && removed > 1000 && nulls > 50, "too little was covered");
  std::printf("test_effects: %s (%d found, %d gone, %d unknown, %d without an object, %d taken off)\n", g_fail ? "FAILED" : "OK",
              found, gone_n, missing, nulls, removed);
  return g_fail != 0;
}
