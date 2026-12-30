// openhod: the collision world's inner tests (src/hod/ports/solids.cpp) against the game's originals (gen/solids.inc):
// points against solids of every kind, lines against rectangles, and the touch query with its order of boxes, the
// objects it tells and a refused hit, over random worlds; and that the query no longer touches the game's heap.
#include "gen_harness.h"

#include <chrono>
#include <cstring>
#include <random>
#include <vector>

#include "../behaviour/proxy/hodproxy/behaviour/bh_repeat.h"
#include "../ports/solids.h"

#define SAVE(n) extern "C" REX_FUNC(__savegprlr_##n) { Save(ctx, base, n); }
#define REST(n) extern "C" REX_FUNC(__restgprlr_##n) { Rest(ctx, base, n); }
namespace {
void Save(PPCContext& c, u8* base, int n) {
  const u64 r[] = {c.r14.u64, c.r15.u64, c.r16.u64, c.r17.u64, c.r18.u64, c.r19.u64, c.r20.u64, c.r21.u64, c.r22.u64,
                   c.r23.u64, c.r24.u64, c.r25.u64, c.r26.u64, c.r27.u64, c.r28.u64, c.r29.u64, c.r30.u64, c.r31.u64};
  for (int i = n; i < 32; ++i) REX_STORE_U64(c.r1.u32 - 8 * (33 - i), r[i - 14]);
  REX_STORE_U32(c.r1.u32 - 8, c.r12.u32);
}
void Rest(PPCContext& c, u8* base, int n) {
  u64* r[] = {&c.r14.u64, &c.r15.u64, &c.r16.u64, &c.r17.u64, &c.r18.u64, &c.r19.u64, &c.r20.u64, &c.r21.u64, &c.r22.u64,
              &c.r23.u64, &c.r24.u64, &c.r25.u64, &c.r26.u64, &c.r27.u64, &c.r28.u64, &c.r29.u64, &c.r30.u64, &c.r31.u64};
  for (int i = n; i < 32; ++i) *r[i - 14] = REX_LOAD_U64(c.r1.u32 - 8 * (33 - i));
  c.r12.u64 = REX_LOAD_U32(c.r1.u32 - 8);
  c.lr = c.r12.u64;
}

constexpr u32 kHeap = 0x50000000, kWorld = 0x41000000, kRooms = 0x41000100, kMap = 0x41001000, kCells = 0x41002000;
constexpr u32 kLists = 0x41010000, kObjects = 0x42000000, kShapes = 0x43000000, kArgs = 0x44000000;
constexpr u32 kManager = 0x45000000, kRows = 0x45001000, kActors = 0x45010000, kStack = 0x46010000;
constexpr int kRoomCount = 6, kSide = 32;  // a map of 32 x 32 cells of 16 px
u32 g_next = 0, g_allocs = 0;
u32 g_refuse = 0;                           // the actor that refuses the first hit it is told of
u32 g_unhurt = 0, g_silent = 0;             // the actor whose hits do nothing (+12); how often the port said so
std::vector<std::pair<u32, u32>> g_told;    // (object, which)
std::vector<u32> g_asked;                   // the boxes asked for, in order
bool g_nj = true, g_flush = false;          // the vector unit's mode bit, and whether the caller comes with flushing on
struct Left {                               // what a function leaves its caller: r3, lr, the flush mode
  u64 r3 = 0, lr = 0;
  u32 csr = 0;
  bool operator==(const Left&) const = default;
} g_left;
}  // namespace
SAVE(19) REST(19) SAVE(24) REST(24) SAVE(26) REST(26) SAVE(27) REST(27) SAVE(28) REST(28) SAVE(29) REST(29)

extern "C" REX_FUNC(sub_823C5528);
#define X(n) extern "C" REX_FUNC(n);
X(sub_822269F0) X(sub_82226B70) X(sub_82227048) X(sub_82227110) X(sub_82371AF8) X(sub_824F19D0) X(sub_825C11E0)
X(sub_825FC4B0) X(sub_825FC588) X(sub_82600008) X(sub_82755080) X(sub_823C3150) X(sub_823C4EC8)
X(sub_823C4410) X(sub_823C3FB8) X(sub_823C4300) X(sub_823C58C0) X(sub_823C5E20) X(openhod_port_sub_823C5098)
#undef X
#include "gen/solids.inc"
#include "gen/solids_ask.inc"
extern "C" REX_FUNC(sub_82566C10);
extern "C" REX_FUNC(sub_8243F6D0);
#include "gen/solids_repeat.inc"

#define NEVER(n) extern "C" REX_FUNC(n) { EXPECT(false, #n); }
NEVER(sub_822269F0) NEVER(sub_82226B70) NEVER(sub_82227048) NEVER(sub_82227110) NEVER(sub_82371AF8) NEVER(sub_824F19D0)
NEVER(sub_825C11E0) NEVER(sub_82566C10)
extern "C" REX_FUNC(sub_825FC4B0) {
  ctx.r3.u64 = kHeap + 64 * g_next;
  g_next += (ctx.r4.u32 + 63) / 64;
  ++g_allocs;
}
extern "C" REX_FUNC(sub_825FC588) {}
static bool g_online = false;
extern "C" REX_FUNC(sub_8243F6D0) { ctx.r3.u64 = g_online; }
extern "C" REX_FUNC(sub_82600008) { ctx.r3.u64 = 0; }
extern "C" REX_FUNC(sub_82755080) { std::memmove(base + ctx.r3.u32, base + ctx.r5.u32, ctx.r6.u32); }  // memmove_s
extern "C" REX_FUNC(sub_823C3150) { gen_sub_823C3150(ctx, base); }
extern "C" REX_FUNC(sub_823C4EC8) {
  g_asked.push_back(ctx.r4.u32);
  gen_sub_823C4EC8(ctx, base);
}
extern "C" REX_FUNC(sub_823C5528) {  // (rectangles only here)
  ctx.r3.u64 = REX_LOAD_U32(ctx.r3.u32 + 12);
  ctx.r4.u64 = REX_LOAD_U32(ctx.r4.u32 + 12);
  gen_sub_823C58C0(ctx, base);
}
extern "C" REX_FUNC(__imp__sub_823C4410) { gen_sub_823C4410(ctx, base); }
extern "C" REX_FUNC(__imp__sub_823C5E20) { gen_sub_823C5E20(ctx, base); }
extern "C" REX_FUNC(CentreOf) {  // a shape's vt+12: its centre into r3
  const u32 s = ctx.r4.u32, out = ctx.r3.u32;
  const auto f = [&](u32 a) { return std::bit_cast<float>(REX_LOAD_U32(a)); };
  REX_STORE_U32(out, std::bit_cast<u32>((f(s + 8) + f(s + 16)) / 2));
  REX_STORE_U32(out + 4, std::bit_cast<u32>((f(s + 12) + f(s + 20)) / 2));
}
extern "C" REX_FUNC(Told) {  // an object's vt+40(which, result)
  g_told.push_back({ctx.r3.u32, ctx.r4.u32});
  if (ctx.r3.u32 == g_refuse && ctx.r4.u32 == 1 && g_told.size() == 1) REX_STORE_U8(ctx.r5.u32 + 13, 1);
  if (ctx.r3.u32 == g_unhurt && ctx.r4.u32 == 1) REX_STORE_U8(ctx.r5.u32 + 12, 1);
  if ((ctx.r3.u32 >> 4) % 5 == 0) REX_STORE_U8(ctx.r5.u32 + 12, 1);
}

// What one query costs in a crowded room (`test_solids bench`): N enemy boxes that all pass the mask and are tested by
// shape, none touched, and the last one touched. The behaviour engine makes a touching query twice while a mod hears hits
static void Bench(gen_harness::GuestMem& m) {
  const auto wf = [&](u32 a, float v) { m.W32(a, std::bit_cast<u32>(v)); };
  const u32 room = m.R32(kRooms + 4), req = kArgs + 0x100, res = kArgs + 0x200, s = kArgs + 0x140;
  const auto rect = [&](u32 a, float x) { m.W32(a, 0x44000800), m.W32(a + 4, 1), wf(a + 8, x), wf(a + 12, 0.f), wf(a + 16, x + 16.f), wf(a + 20, 16.f); };
  rect(s, 0.f);
  m.W32(room + 4, 0), m.W32(room + 8, 0);  // (no rooms beside it)
  m.W32(req + 4, 1), m.W32(req + 8, 1u << 24), m.W32(req + 12, s), m.W32(req + 16, 0), m.W32(req + 20, 0);
  for (const u32 n : {10u, 100u, 1000u})
    for (const bool touch : {false, true}) {
      for (u32 i = 0; i < n; ++i) {
        const u32 box = kObjects + 64 * i, sh = kShapes + 64 * i;
        rect(sh, touch && i == n - 1 ? 4.f : 5000.f + 40.f * float(i));
        m.W32(box + 4, 0x40000008), m.W32(box + 12, sh), m.W32(box + 16, 0), m.W32(box + 20, 0);
        m.W32(kLists + 0x2000 + 4 * i, box);
      }
      m.W32(room + 48 + 4, kLists + 0x2000), m.W32(room + 48 + 8, kLists + 0x2000 + 4 * n);
      const u32 rounds = 2000000 / n / 10;
      u32 found = 0;
      const auto t0 = std::chrono::steady_clock::now();
      for (u32 k = 0; k < rounds; ++k) {
        PPCContext c = gen_harness::NewContext(kStack - 0x400);
        c.fpscr.InitHost();
        c.r3.u64 = kWorld, c.r4.u64 = res, c.r5.u64 = req, c.r6.u64 = 0x4000000C, c.r7.u64 = 0;
        openhod_port_sub_823C5098(c, m.base());
        found += c.r3.u32;
      }
      const double us = std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now() - t0).count() / rounds;
      EXPECT(found == (touch ? rounds : 0), "bench: %u of %u queries found a box", found, rounds);
      std::printf("bench: %4u boxes, %s: %.2f us a query\n", n, found ? "the last touched" : "none touched", us);
    }
}
// The hit look's own reading of the repeat table (behaviour/bh_repeat.h) against the game's test 8224E4E8: random attackers,
// tables and places, online and off
struct RepeatMem {
  gen_harness::GuestMem& m;
  uint32_t u32(uint32_t a) const { return m.R32(a); }
  uint8_t u8(uint32_t a) const { return m.R8(a); }
  bool ok(uint32_t a, uint32_t) const { return a >= 0x10000; }
  uint32_t entity(uint32_t h) const {
    const uint32_t row = kRows + 16 * (h & 0xFFFF);
    return m.R32(row) == h ? m.R32(row + 4) : 0;
  }
  int online() const { return g_online; }
};
static void Repeat(gen_harness::GuestMem& m) {
  std::mt19937 rnd(20261225);
  const auto pick = [&](int lo, int hi) { return int(lo + rnd() % ::u32(hi - lo + 1)); };
  constexpr ::u32 kPair = kArgs, kRec = kArgs + 0x40, kTab = kArgs + 0x80, kPlaces = kArgs + 0xC0, kVec = kArgs + 0x100;
  int refused = 0, places = 0, nobody = 0;
  for (int round = 0; round < 20000; ++round) {
    g_online = pick(0, 1);
    for (::u32 h = 0; h < 12; ++h) {  // 1-5 and 11 players, 6-10 what they or nobody made
      const ::u32 a = kActors + 0x1000 * h;
      const bool player = h < 6 || h == 11;
      m.W32(kRows + 16 * h, pick(0, 19) ? h : 0x10000 + h), m.W32(kRows + 16 * h + 4, h && pick(0, 19) ? a : 0);
      m.W32(a + 8, player ? 2 : (const ::u32[]){0, 4, 8, 0x20, 0x28}[pick(0, 4)]);
      m.W32(a + 164, player ? 0 : ::u32(pick(0, 11))), m.W32(a + 2352, pick(0, 2));
    }
    m.W32(kPair, kRec), m.W32(kPair + 4, kRec);
    m.W32(kRec + 4, ::u32(pick(0, 15))), m.W32(kRec + 16, ::u32(pick(0, 11))), m.W32(kRec + 28, std::bit_cast<::u32>(float(pick(0, 3)))), m.W32(kRec + 40, (::u32(rnd()) & 0xFFFF0000) | ::u32(pick(0, 2)));
    const int used = pick(0, 5);
    for (int i = 0; i < 5; ++i) m.W32(kPlaces + 4 * i, i < used ? ::u32(pick(1, 11)) : 0);
    for (::u32 i = 0; i < 7; ++i) {
      const ::u32 v = kVec + 0x10 * i, e = kArgs + 0x200 + 0x100 * i;
      const int n = pick(0, 8);
      m.W32(kTab + 4 * i, pick(0, 15) ? v : 0), m.W32(v + 4, e), m.W32(v + 8, e + 12 * n), m.W32(v + 12, e + 0xF0);
      for (int k = 0; k < n; ++k) {
        m.W32(e + 12 * k, (const ::u32[]){0, 0x80000000, 0x40000000, 0x20000000}[pick(0, 3)] | ::u32(pick(0, 2)));
        m.W32(e + 12 * k + 4, pick(0, 1) ? 0x01000000 : 0);
      }
    }
    const bool mine = bh::repeat_refuses(RepeatMem{m}, kRec, kTab, kPlaces);
    PPCContext c = gen_harness::NewContext(kStack - 0x400);
    c.fpscr.InitHost();
    c.r3.u64 = kPair, c.r4.u64 = kTab, c.r5.u64 = kPlaces;
    gen_sub_8224E4E8(c, m.base());
    const bool game = c.r3.u8 == 0;
    EXPECT(mine == game, "repeat table, round %d: refused %d, the game %d (online %d)", round, mine, game, g_online);
    refused += game, places += game && g_online, nobody += m.R32(kRec + 16) == 0 && game;
    if (g_fail > 20) return;
  }
  EXPECT(refused > 1000 && refused < 15000 && places > 300 && nobody > 50, "repeat table: too little covered: %d, %d, %d", refused, places, nobody);
}
int main(int argc, char** argv) {
  gen_harness::g_resolve = [](u32 a) -> PPCFunc* { return a == 0x1000 ? CentreOf : a == 0x2000 ? Told : nullptr; };
  gen_harness::GuestMem m;
  m.Map(0x820E7000, 0x1000), m.Map(0x82103000, 0x1000), m.Map(0x821D8000, 0x1000), m.Map(0x821E0000, 0x2000), m.Map(0x821F8000, 0x1000);
  m.Map(0x828F5000, 0x4000), m.Map(0x8291D000, 0x1000), m.Map(kHeap, 0x400000), m.Map(kWorld, 0x20000);
  m.Map(kObjects, 0x100000), m.Map(kShapes, 0x100000), m.Map(kArgs, 0x1000), m.Map(kManager, 0x20000);
  m.Map(kStack - 0x10000, 0x11000);
  const auto wf = [&](u32 a, float v) { m.W32(a, std::bit_cast<u32>(v)); };
  for (u32 i = 0; i < 4; ++i) {  // the game's constants these functions read
    wf(0x821F88C0 + 4 * i, 0.5f);
    const u32 xyz[] = {0x3F800000, 0x3F800000, 0x3F800000, 0x3F800000};
    m.W32(0x821F8AB0 + 4 * i, xyz[i]);
    for (u32 b = 0; b < 16; ++b) m.W8(0x820E7B80 + b, 0);
  }
  // (the two shuffles of the quad's side test, as 8260F1D8 reads them at 820E7B80 +160 and +176)
  const u8 sh[2][16] = {{4, 5, 6, 7, 8, 9, 10, 11, 0, 1, 2, 3, 12, 13, 14, 15}, {8, 9, 10, 11, 0, 1, 2, 3, 4, 5, 6, 7, 12, 13, 14, 15}};
  for (u32 k = 0; k < 2; ++k)
    for (u32 b = 0; b < 16; ++b) m.W8(0x820E7B80 + 160 + 16 * k + b, sh[k][b]);
  m.W32(0x828F5778 + 44, 0x1234), m.W32(0x8291D918, kWorld), m.W32(0x8291D9F0, kManager), m.W32(kManager + 172, kRows);
  m.W32(kWorld + 4, kRooms), m.W32(kWorld + 8, kRooms + 4 * kRoomCount), m.W32(kWorld + 16, kMap), m.W32(kWorld + 20, kCells);
  m.W32(kMap + 4, (kSide << 16) | kSide);
  m.W32(0x44000800 + 12, 0x1000), m.W32(0x44000900 + 40, 0x2000);

  std::mt19937 rnd(20261216);
  const auto pick = [&](int lo, int hi) { return int(lo + rnd() % u32(hi - lo + 1)); };
  const auto value = [&]() -> float {  // mostly pixels and halves; some values that are no ordinary number
    const int k = pick(0, 99);
    if (k == 0) return NAN;
    if (k == 1) return 1e-40f;
    if (k == 2) return -0.0f;
    if (k < 40) return float(pick(-400, 65536)) * (k < 20 ? 0.1f : 0.0078125f);  // (sums of these are rounded)
    if (k == 41) return std::bit_cast<float>(u32(rnd()) & 0x80FFFFFF);  // (the smallest there are: half of it is flushed)
    return float(pick(-40, 1100)) * 0.5f;
  };
  const auto call = [&](PPCFunc* f, std::initializer_list<u32> args) {
    PPCContext c = gen_harness::NewContext(kStack - 0x400);
    c.fpscr.InitHost();
    c.vscr.nj = g_nj;
    if (g_flush) c.fpscr.EnableFlushMode();
    u64* r[] = {&c.r3.u64, &c.r4.u64, &c.r5.u64, &c.r6.u64, &c.r7.u64, &c.r8.u64, &c.r9.u64};
    size_t i = 0;
    for (u32 a : args) *r[i++] = a;
    u64* kept[] = {&c.r14.u64, &c.r15.u64, &c.r16.u64, &c.r17.u64, &c.r18.u64, &c.r19.u64, &c.r20.u64, &c.r21.u64, &c.r22.u64,
                   &c.r23.u64, &c.r24.u64, &c.r25.u64, &c.r26.u64, &c.r27.u64, &c.r28.u64, &c.r29.u64, &c.r30.u64, &c.r31.u64};
    for (u64 k = 0; k < 18; ++k) *kept[k] = 0x1400 + k;
    c.lr = 0x82000000;
    f(c, m.base());
    bool same = c.r1.u32 == kStack - 0x400;
    for (u64 k = 0; k < 18; ++k) same = same && *kept[k] == 0x1400 + k;
    EXPECT(same, "a register was not kept");
    g_left = {c.r3.u64, c.lr, c.fpscr.csr & ~0x3Fu};  // (without the sticky exception bits)
    c.fpscr.DisableFlushModeUnconditional();
    return c.r3.u32;
  };
  const auto shape = [&](u32 at, int kind, float w) {
    m.W32(at, 0x44000800), m.W32(at + 4, kind);
    const float x = value(), y = value(), h = float(pick(0, 200)) * 0.5f;
    const float p[4][2] = {{x, y}, {x + w, y}, {x + w, y + h}, {x, y + h}};
    if (kind == 1) {  // (either corner first)
      const int c = pick(0, 3);
      wf(at + 8, p[c][0]), wf(at + 12, p[c][1]), wf(at + 16, p[(c + 2) % 4][0]), wf(at + 20, p[(c + 2) % 4][1]);
    } else if (kind == 2) {
      wf(at + 8, x), wf(at + 12, y);
      for (u32 i = 0; i < 4; ++i) wf(at + 16 + 4 * i, h);
    } else {
      const int at_of[4] = {8, 16, 24, 32};
      for (int i = 0; i < 4; ++i) wf(at + at_of[i], p[i][0] + float(pick(-4, 4))), wf(at + at_of[i] + 4, p[i][1]);
    }
  };

  static u32 g_past = 0, g_gone = 0;
  int past = 0;
  int hits = 0, misses = 0, touched = 0, looks = 0, refused = 0, lines = 0, points = 0, in_kind[4] = {};
  for (int world = 0; world < 400; ++world) {
    for (u32 i = 0; i < kSide * kSide; i += 2) m.W32(kCells + 2 * i, (u32(pick(0, kRoomCount - 1)) << 24) | (u32(pick(0, kRoomCount - 1)) << 8));
    u32 object = 0, list_at = kLists + 0x400;
    for (u32 r = 0; r < kRoomCount; ++r) {
      const u32 l = kLists + 0x80 * r;
      m.W32(kRooms + 4 * r, l);
      const int beside = world % 50 == 49 && r == 1 ? 60 : pick(0, 4);  // (60: more lists than the port's own array holds)
      m.W32(l + 4, list_at), m.W32(l + 8, list_at + beside);
      for (int i = 0; i < beside; ++i) m.W8(list_at + i, u8(pick(0, kRoomCount - 1)));
      list_at += 64;
      for (u32 v : {16u, 32u, 48u, 64u}) {
        const int n = pick(0, 6);
        m.W32(l + v + 4, list_at), m.W32(l + v + 8, list_at + 4 * n);
        for (int i = 0; i < n; ++i, ++object) {
          const u32 o = kObjects + 64 * object, s = kShapes + 64 * object;
          m.W32(list_at + 4 * i, o);
          const int kind = v == 16 ? (pick(0, 5) ? 1 : pick(2, 3)) : 1;
          shape(s, kind, float(pick(0, 400)) * 0.5f);
          if (v == 16) {  // a solid: its handle, flags, shape
            m.W32(o, 100 + object), m.W32(o + 4, u32(pick(0, 7)) | (pick(0, 9) ? 0 : 0x80000000) | (pick(0, 9) ? 0 : 0x40000000));
            m.W32(o + 8, s);
          } else {  // a box record: flags with its side, shape, source, owner
            m.W32(o + 4, u32(pick(0, 31)) | (u32(pick(0, 15)) << 20) | (v == 32 ? 0x80000000 : v == 48 ? 0x40000000 : 0));
            m.W32(o + 12, s), m.W32(o + 16, pick(0, 12)), m.W32(o + 20, pick(0, 12));
          }
        }
        list_at += 64;
      }
    }
    for (u32 h = 0; h < 16; ++h) {
      const u32 a = kActors + 0x100 * h;
      m.W32(kRows + 16 * h, pick(0, 9) ? h : 0x10000 + h), m.W32(kRows + 16 * h + 4, pick(0, 9) ? a : 0);
      m.W32(a, 0x44000900), m.W32(a + 8, u32(rnd()));
    }
    for (int q = 0; q < 60; ++q) {
      g_nj = pick(0, 4) != 0, g_flush = pick(0, 1);
      const int x = pick(-20, 560), y = pick(-20, 560);
      const u32 room = pick(0, kRoomCount), mask = pick(0, 7), not_this = pick(0, 2) ? 0 : kArgs, through = pick(0, 1);
      m.W32(kArgs, 100 + pick(0, 60));
      const auto scan = [&](PPCFunc* f) { return call(f, {kWorld, room, u32(x), u32(y), mask, not_this, through}); };
      const u32 a = scan(sub_823C3FB8);
      const Left la = g_left;
      const u32 b = scan(gen_sub_823C3FB8);
      EXPECT(a == b && la == g_left, "scan of room %u at %d,%d mask %u: %X, the game %X", room, x, y, mask, a, b);
      if (b)
        ++hits, ++in_kind[m.R32(m.R32(b + 8) + 4)];
      else
        ++misses;
      const u32 c = call(sub_823C4300, {u32(x), u32(y), mask});
      const Left lc = g_left;
      const u32 d = call(gen_sub_823C4300, {u32(x), u32(y), mask});
      EXPECT(c == d && lc == g_left, "the room's solid at %d,%d mask %u: %X, the game %X", x, y, mask, c, d);

      wf(kArgs + 0x10, value()), wf(kArgs + 0x14, value()), wf(kArgs + 0x18, value()), wf(kArgs + 0x1C, value());
      const u32 s1 = kShapes + 64 * u32(pick(0, int(object) - 1)), s2 = kShapes + 64 * u32(pick(0, int(object) - 1));
      {  // one point, with parts of a pixel, against one object of any kind; now and then right on its edge
        const u32 o1 = kArgs + 0x300;
        m.W32(o1 + 8, s1);
        if (pick(0, 2) == 0) m.W32(kArgs + 0x10, m.R32(s1 + 8)), m.W32(kArgs + 0x14, m.R32(s1 + 12));
        const u32 i = call(sub_823C4410, {kArgs + 0x10, o1});
        const Left li = g_left;
        const u32 j = call(gen_sub_823C4410, {kArgs + 0x10, o1});
        EXPECT(i == j && li == g_left, "a point in an object of kind %u: %u, the game %u", m.R32(s1 + 4), i, j);
        points += j != 0;
      }
      if (m.R32(s1 + 4) == 1 && m.R32(s2 + 4) == 1) {
        const u32 e = call(sub_823C58C0, {s1, s2});
        const Left le = g_left;
        const u32 f = call(gen_sub_823C58C0, {s1, s2});
        EXPECT(e == f && le == g_left, "two rectangles: %u, the game %u", e, f);
        const auto line = [&](PPCFunc* fn) {
          std::memset(m.base() + kArgs + 0x40, 0, 64);
          return call(fn, {kArgs + 0x40, kArgs + 0x10, kArgs + 0x18, s1});
        };
        const u32 g = line(sub_823C5E20);
        const Left lg = g_left;
        const std::vector<u8> out(m.base() + kArgs + 0x40, m.base() + kArgs + 0x80);
        const u32 h = line(gen_sub_823C5E20);
        EXPECT(g == h && lg == g_left && std::memcmp(out.data(), m.base() + kArgs + 0x40, 64) == 0, "a line: %u, the game %u", g, h);
        lines += h != 0;
      }
    }
    for (int q = 0; q < 40; ++q) {  // touch queries
      const u32 req = kArgs + 0x100, res = kArgs + 0x200, s = kArgs + 0x140;
      shape(s, 1, float(pick(0, 300)) * 0.5f);
      if (q % 3 == 0) wf(s + 8, float(pick(0, 500))), wf(s + 12, float(pick(0, 500))), wf(s + 16, 300.f), wf(s + 20, 200.f);
      m.W32(req + 4, u32(pick(0, 31)) | (u32(pick(0, 15)) << 20) | (u32(pick(0, 3)) << 30));
      m.W32(req + 8, u32(pick(0, 2) ? pick(1, kRoomCount - 1) : 0) << 24);
      m.W32(req + 12, s), m.W32(req + 16, pick(0, 12)), m.W32(req + 20, pick(0, 12));
      u32 mask = u32(rnd()) & 0xFF;
      if (pick(0, 4) == 0) mask |= 0x40000000;
      const u32 only = pick(0, 3) ? 0 : pick(1, 12);
      g_refuse = pick(0, 1) ? kActors + 0x100 * m.R32(req + 16) : 0;
      g_unhurt = pick(0, 2) ? 0 : kActors + 0x100 * m.R32(req + 16);
      const auto query = [&](PPCFunc* f) {
        std::memset(m.base() + res, 0, 32);
        g_told.clear(), g_asked.clear();
        g_next = g_allocs = 0;
        return call(f, {kWorld, res, pick(0, 0) ? 0 : req, mask, only});
      };
      g_nj = pick(0, 4) != 0, g_flush = pick(0, 1);
      hod::solids::g_refused_hit = [](u8* base, u32 request, u32 box) {   // (told only where the game is silent; the query stays the game's)
        g_silent += REX_LOAD_U8(kArgs + 0x200 + 12) != 0 && REX_LOAD_U32(kArgs + 0x200) == box && REX_LOAD_U32(kArgs + 0x204) == request ? 1 : 1000000;
      };
      const u32 a = query(openhod_port_sub_823C5098);
      hod::solids::g_refused_hit = nullptr;
      const Left la = g_left;
      const auto told = g_told;
      const auto asked = g_asked;
      const std::vector<u8> out(m.base() + res, m.base() + res + 32);
      EXPECT(g_allocs == 0, "the query took memory from the game's heap");
      const u32 b = query(gen_sub_823C5098);
      EXPECT(a == b && la == g_left && told == g_told && asked == g_asked && std::memcmp(out.data(), m.base() + res, 32) == 0,
             "a touch query (mask %X): %u, the game %u; told %zu / %zu, asked %zu / %zu", mask, a, b, told.size(),
             g_told.size(), asked.size(), g_asked.size());
      const u32 game_box = m.R32(res);
      if (!(mask & 0x40000000)) {  // the behaviour engine's look before it (features.h behaviour_query): the same, told nobody
        const bool full = !told.empty() || a != 0;
        mask |= 0x40000000;
        const u32 look = query(openhod_port_sub_823C5098);
        EXPECT(g_told.empty(), "a look told somebody (mask %X)", mask);
        EXPECT(look || !full, "a look (mask %X) missed what the query found", mask);
        looks += look != 0 && full;
        // (the engine's look goes past a box: the same box as the query's own once its owner has refused that one)
        if (!told.empty() && told[0].first == g_refuse && told[0].second == 1) {
          g_past = m.R32(res), g_gone = 0;
          hod::solids::g_look_pass = [](void*, u8*, u32, u32 box) { return box == g_past && !g_gone++; };
          const u32 next = query(openhod_port_sub_823C5098);
          EXPECT(next == b && (!b || m.R32(res) == game_box) && g_told.empty(), "a look past %X (mask %X): %u, the query %u", g_past, mask, next, b);
          hod::solids::g_look_pass = nullptr;
          ++past;
        }
        g_told = told;
      }
      touched += b != 0, refused += g_told.size() > 1 && g_told[1].second == 1;
      if (g_fail > 20) return 1;
    }
  }
  EXPECT(call(openhod_port_sub_823C5098, {kWorld, kArgs, 0, 1, 0}) == 0, "a query without a request");
  EXPECT(past > 20, "too few looks went past a box: %d", past);
  EXPECT(g_silent > 50 && g_silent < 1000000, "the hits that do nothing: %u", g_silent);
  g_unhurt = 0;
  Repeat(m);
  EXPECT(looks > 300, "too few looks found something: %d", looks);
  if (argc > 1 && !std::strcmp(argv[1], "bench")) Bench(m);
  EXPECT(hits > 300 && misses > 500 && in_kind[1] && in_kind[2] && in_kind[3] && touched > 500 && refused > 20 && lines > 100 && points > 300,
         "too little was covered: %d hits (kinds %d %d %d), %d misses, %d touched, %d refused, %d lines", hits, in_kind[1],
         in_kind[2], in_kind[3], misses, touched, refused, lines);
  std::printf("test_solids: %s (%d points in solids, kinds %d / %d / %d, %d touches, %d refused, %d lines)\n",
              g_fail ? "FAILED" : "OK", hits, in_kind[1], in_kind[2], in_kind[3], touched, refused, lines);
  return g_fail != 0;
}
