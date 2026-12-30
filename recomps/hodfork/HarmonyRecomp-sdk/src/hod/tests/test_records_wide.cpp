// openhod: the guardian soul and the damage record's points past the game's fields (src/hod/net/records_wide.h,
// ports_records.cpp), from the player to the replay: the hook of the records' writer around a copy of the generated
// original (gen/records_writer.inc), and the lines of the replay's port that read them (items_walks.cpp, cut_block.py).
#include "gen_harness.h"

#include <climits>
#include <cstring>
#include <vector>

#include "../net/records_wide.h"

using gen_harness::GuestMem;
using gen_harness::NewContext;
namespace wide = hod::net::wide;

extern "C" REX_FUNC(sub_82461F50);  // the port

namespace {
constexpr u32 kPlayer = 0x60000000, kCtrl = 0x60002000, kVt = 0x60003000, kRec = 0x60004000, kPoint = 0x60005000;
constexpr u32 kStack = 0x70000000, kFn = 0x82FF0000;
std::vector<PPCContext> g_saved;
}  // namespace

extern "C" REX_FUNC(__savegprlr_28) { g_saved.push_back(ctx); }
extern "C" REX_FUNC(__restgprlr_28) {
  const PPCContext& s = g_saved.back();
  ctx.r28 = s.r28, ctx.r29 = s.r29, ctx.r30 = s.r30, ctx.r31 = s.r31;
  g_saved.pop_back();
}
extern "C" REX_FUNC(sub_82655B00) { std::memset(base + ctx.r3.u32, ctx.r4.u32 & 0xFF, ctx.r5.u32); }
extern "C" REX_FUNC(sub_82656938) { std::memcpy(base + ctx.r3.u32, base + ctx.r4.u32, ctx.r5.u32); }
extern "C" REX_FUNC(sub_82452658) { ctx.f1.f64 = 1.5; }
extern "C" REX_FUNC(sub_824526D0) { ctx.f1.f64 = 2.5; }
extern "C" REX_FUNC(sub_82463E50) { ctx.r3.u64 = 9; }
extern "C" REX_FUNC(sub_82451908) { ctx.f1.f64 = 3.0; }
extern "C" REX_FUNC(sub_82451BA8) { ctx.f1.f64 = 4.0; }
extern "C" REX_FUNC(sub_82463DB0) {}
extern "C" REX_FUNC(sub_82452748) { ctx.r3.u64 = kPoint; }
extern "C" REX_FUNC(sub_8244D4E8) { ctx.r3.u64 = 2; }
static u32 g_ctrl_answer = 0;
static REX_FUNC(Ctrl) { ctx.r3.u64 = g_ctrl_answer, ctx.f1.f64 = 5.0; }  // any question to the ctrl

#include "gen/records_writer.inc"
extern "C" REX_FUNC(sub_82461ED8) { gen_sub_82461ED8(ctx, base); }
extern "C" REX_FUNC(__imp__sub_82461F50) { gen_sub_82461F50(ctx, base); }

namespace spots {
#include "records_spots.inc"
}
namespace soul {
#include "records_soul.inc"
}
namespace flag {
#include "records_flag.inc"
}

extern "C" REX_FUNC(sub_824490C8) {}

namespace damage {
#include "records_damage.inc"
}
namespace heal {
#include "records_heal.inc"
}
namespace most {
#include "records_most.inc"
}
extern "C" REX_FUNC(HodNetQueue_CopyRecord);
extern "C" REX_FUNC(HodNetReplay_OwnHit);
static int32_t g_replayed[2] = {};
extern "C" REX_FUNC(sub_824626F0) {
  for (int i = 0; i < 2; ++i) g_replayed[i] = wide::Amount(base, ctx.r4.u32, wide::kPadmAmounts, i);
}

namespace {
struct World {
  GuestMem m;
  World() {
    m.Map(0x60000000, 0x10000);
    m.Map(kStack, 0x20000);
    m.Map(0x821E0000, 0x10000);  // the records' tags
    m.W32(kPlayer + 2340, kCtrl);
    m.W32(kCtrl, kVt);
    for (u32 i = 0; i < 0x500; i += 4) m.W32(kVt + i, kFn);
    for (u32 i = 0; i < 0x80; i += 4) m.W32(0x821E9370 + i, 0x41424344 + i);
    Spot({10.5f, -20.5f, 30.0f, 40.0f});
    SetSoul(7);
    m.W32(kPlayer + 2876, 0x123);  // who hit (PADM +32)
    m.W32(kPlayer + 2908, 3);      // the number's kind (PADM +24 bits 23-24)
    for (u32 i = 2880; i <= 2886; ++i) m.W8(kPlayer + i, 1);
    g_ctrl_answer = 1;
  }
  void Spot(std::vector<float> v) {
    const u32 at[4] = {2892, 2896, 2912, 2916};
    for (int i = 0; i < 4; ++i) {
      u32 u;
      std::memcpy(&u, &v[i], 4);
      m.W32(kPlayer + at[i], u);
    }
  }
  void SetSoul(u32 v) { m.W32(kPlayer + 2696, v); }
  std::vector<u8> Write(bool port, u32 type, u32 send) {
    std::memset(m.base() + kRec, 0xA5, 0x100);
    PPCContext c = NewContext(kStack + 0x10000);
    c.r3.u64 = kPlayer, c.r4.u64 = type, c.r5.u64 = kRec, c.r6.u64 = send;
    (port ? sub_82461F50 : gen_sub_82461F50)(c, m.base());
    EXPECT(g_saved.empty(), "registers not restored");
    return {m.base() + kRec, m.base() + kRec + 0x100};
  }
  // the replay's reads of the record at kRec
  std::vector<float> ReplaySpots() {
    PPCContext c = NewContext(kStack + 0x10000);
    c.r30.u64 = kRec, c.r31.u64 = kPlayer;
    spots::cut_sub_824626F0(c, m.base());
    std::vector<float> out;
    for (u32 off : {144u, 148u, 128u, 132u}) {  // (the two points sub_82228D38 gets)
      const u32 u = m.R32(c.r1.u32 + off);
      float f;
      std::memcpy(&f, &u, 4);
      out.push_back(f);
    }
    return out;
  }
  u32 ReplaySoul() {
    PPCContext c = NewContext(kStack + 0x10000);
    c.r30.u64 = kRec, c.r31.u64 = kPlayer, c.r11.u64 = 0xDEAD;  // (what the u8 alone would give)
    soul::cut_sub_824626F0(c, m.base());
    return c.r4.u32;
  }
  bool ReplayFlag() {
    PPCContext c = NewContext(kStack + 0x10000);
    c.r30.u64 = kRec, c.r31.u64 = kPlayer;
    flag::cut_sub_824626F0(c, m.base());
    return flag::g_cut_exit == 0;  // (it goes on to the ctrl's call)
  }
};

// Values the game's fields hold: every byte of every record is the game's.
void TestStock() {
  World w;
  for (u32 send : {0u, 1u})
    for (u32 type : {0u, 1u, 2u, 4u, 5u})
      for (u32 s : {0u, 7u, 254u, 0xFFFFFFFFu})
        for (float x : {0.0f, -1.9f, 32767.9f, -32768.0f}) {
          w.SetSoul(s);
          w.Spot({x, -x / 2, 100.25f, x});
          w.m.W32(kPlayer + 2740, 5), w.m.W32(kPlayer + 2804, 6);  // (types 4 and 5 clear them)
          const auto a = w.Write(false, type, send);
          w.m.W32(kPlayer + 2740, 5), w.m.W32(kPlayer + 2804, 6);
          EXPECT(a == w.Write(true, type, send), "type %u send %u soul %d x %g: not the game's bytes", type, send, int(s), x);
        }
}

void TestSpots() {
  World w;
  const std::vector<std::vector<float>> cases = {
      {32768.0f, 40000.9f, 65520.0f, -32769.0f}, {-40000.5f, 65535.0f, 65536.0f, 98304.0f},
      {214748368.0f, -214748368.0f, 268402656.0f, -268435456.0f}, {1.0f, 2.0f, 70000.0f, 3.0f}};
  for (const auto& v : cases) {
    w.Spot(v);
    const auto stock = w.Write(false, 2, 1), rec = w.Write(true, 2, 1);
    const u32 game = 0xFF800000u;  // the flag word's bits the game has
    for (u32 k = 0; k < 36; ++k)
      if (k < 12 || (k >= 20 && k < 24) || k >= 32) EXPECT(stock[k] == rec[k], "PADM byte %u changed", k);
    EXPECT(stock[24] == rec[24] && ((stock[25] ^ rec[25]) & 0x80) == 0 && (w.m.R32(kRec + 24) & game) != 0,
           "the flag bits changed");
    EXPECT(rec[36] == stock[36] && rec[37] == 0xA5, "past the record");
    const auto got = w.ReplaySpots();
    for (int i = 0; i < 4; ++i)
      EXPECT(got[i] == static_cast<float>(static_cast<int32_t>(v[i])), "replay %d of %g: %g", i, v[i], got[i]);
  }
  // out of even that range: the nearest end
  w.Spot({1e12f, -1e12f, 0.0f, 0.0f});
  w.Write(true, 2, 1);
  EXPECT(wide::Spot(w.m.base(), kRec, 0) == wide::kSpotMax && wide::Spot(w.m.base(), kRec, 1) == wide::kSpotMin, "the ends");
  // each slot alone, every bit
  for (int i = 0; i < 4; ++i)
    for (int64_t v = wide::kSpotMin; v <= wide::kSpotMax; v += 7919 * 13) {
      wide::SetSpot(w.m.base(), kRec, i, static_cast<int32_t>(v));
      if (wide::Spot(w.m.base(), kRec, i) != v) { EXPECT(false, "slot %d: %lld", i, v); break; }
    }
}

void TestSoul() {
  World w;
  for (u32 answer : {0u, 1u})  // (the flag that shares the word: the ctrl's answer at 82462674)
    for (u32 s : {0u, 254u, 255u, 256u, 511u, 65536u, wide::kSoulMax, 0xFFFFFFFFu}) {
      g_ctrl_answer = answer;
      w.SetSoul(s);
      const auto stock = w.Write(false, 0, 1), rec = w.Write(true, 0, 1);
      EXPECT(w.ReplaySoul() == s, "soul %d: replayed as %d", int(s), int(w.ReplaySoul()));
      EXPECT(w.ReplayFlag() == (answer != 0), "soul %d: flag %u", int(s), answer);
      for (u32 k = 0; k < 0x100; ++k)
        if ((k < 32 || k >= 36) && k != 72) EXPECT(stock[k] == rec[k], "PAMA byte %u changed", k);
      EXPECT(rec[72] == (s < 255 ? s : 255), "the game's own field: %u", rec[72]);
    }
}

// The spawn events: up to 31 as the game writes them; of more, 31 a record, in order, until none is left.
void TestEvents() {
  World w;
  constexpr u32 kList = 0x60008000, kRoom = 400;
  const auto fill = [&](u32 n) {
    w.m.W32(kPlayer + 2552, kList), w.m.W32(kPlayer + 2556, kList + n * 20), w.m.W32(kPlayer + 2560, kList + kRoom * 20);
    for (u32 i = 0; i < kRoom * 5; ++i) w.m.W32(kList + i * 4, i < n * 5 ? 0x1000 + i : 0xEEEEEEEE);
    w.m.W32(kPlayer + 2732, 6);
  };
  const auto write = [&](bool port) {  // (the whole record: 20 bytes and 20 an event)
    std::memset(w.m.base() + kRec, 0xA5, 0x1000);
    PPCContext c = NewContext(kStack + 0x10000);
    c.r3.u64 = kPlayer, c.r4.u64 = 3, c.r5.u64 = kRec, c.r6.u64 = 1;
    (port ? sub_82461F50 : gen_sub_82461F50)(c, w.m.base());
    EXPECT(g_saved.empty(), "registers not restored");
    return std::vector<u8>(w.m.base() + kRec, w.m.base() + kRec + 0x1000);
  };
  for (u32 n : {0u, 1u, 30u, 31u}) {
    fill(n);
    const auto a = write(false);
    fill(n);
    EXPECT(a == write(true), "%u events: not the game's bytes", n);
    EXPECT(w.m.R32(kPlayer + 2556) == kList && w.m.R32(kPlayer + 2732) == 6, "%u events: the list or the slot", n);
  }
  fill(32);  // what the game does: none of the 32 arrives
  write(false);
  EXPECT(((w.m.R32(kRec + 4) >> 24) & 31) == 0 && w.m.R32(kPlayer + 2556) == kList, "the original's loss");
  for (u32 n : {32u, 33u, 62u, 63u, 64u, 300u}) {
    fill(n);
    u32 got = 0, records = 0;
    do {
      w.m.W32(kPlayer + 2732, 6);  // (the send loop takes the slot before it writes)
      write(true);
      const u32 count = (w.m.R32(kRec + 4) >> 24) & 31;
      for (u32 i = 0; i < count * 5; ++i)
        EXPECT(w.m.R32(kRec + 20 + i * 4) == 0x1000 + got * 5 + i, "%u events: event %u word %u", n, got + i / 5, i % 5);
      got += count, ++records;
      const u32 left = (w.m.R32(kPlayer + 2556) - w.m.R32(kPlayer + 2552)) / 20;
      EXPECT(left == n - got && w.m.R32(kPlayer + 2560) == kList + kRoom * 20, "%u events: %u left after %u", n, left, got);
    } while (w.m.R32(kPlayer + 2732) == 3 && records < 20);
    EXPECT(got == n && records == (n + 30) / 31, "%u events: %u arrived in %u records", n, got, records);
  }
}
// The damage and healing amounts, and the most HP and MP: from the player, through the queue's copy, to the replay.
void TestWhole() {
  World w;
  u8* b = w.m.base();
  constexpr u32 kQueued = 0x60004800, kStats = 0x60006000, kCopyStats = 0x60006100, kCopyCtrl = 0x60002800, kCopy = 0x60007000;
  const auto f = [&](u32 a) { const u32 u = w.m.R32(a); float v; std::memcpy(&v, &u, 4); return v; };
  const auto put = [&](u32 a, float v) { u32 u; std::memcpy(&u, &v, 4); w.m.W32(a, u); };
  const auto queue = [&](u32 bytes) {
    PPCContext c = NewContext(kStack + 0x10000);
    c.r3.u64 = kQueued, c.r4.u64 = kRec, c.r5.u64 = bytes;
    HodNetQueue_CopyRecord(c, b);
    wide::DropSide(kRec);  // (as the parser does)
  };
  for (i32 v : {0, 5, 656, 10000, 32767, 32768, 65536, 100000, 2000000000}) {
    w.m.W32(kPlayer + 2736, u32(v)), put(kPlayer + 2888, float(v / 2));
    w.Write(true, 2, 1), queue(36);
    PPCContext c = NewContext(kStack + 0x10000);
    c.r30.u64 = kQueued, c.r31.u64 = kPlayer;
    damage::cut_sub_824626F0(c, b);
    EXPECT(c.r5.s32 == v, "damage %d: the replay shows %d", v, c.r5.s32);
    EXPECT(wide::Amount(b, kQueued, wide::kPadmAmounts, 1) == i32(float(v / 2)), "given back %d", v);
    for (u32 type : {4u, 5u}) {
      w.m.W32(kPlayer + 2804, u32(v)), w.m.W32(kPlayer + 2808, u32(v / 3));
      w.Write(true, type, 1), queue(type == 4 ? 16 : 8);
      EXPECT(wide::Amount(b, kQueued, wide::AmountsAt(type), 0) == v && wide::Amount(b, kQueued, wide::AmountsAt(type), 1) == v / 3,
             "type %u: healing %d", type, v);
      if (type != 4) continue;
      c = NewContext(kStack + 0x10000);
      c.r30.u64 = kQueued, c.r31.u64 = kPlayer;
      heal::cut_sub_824626F0(c, b);
      EXPECT(c.r30.s32 == v && c.r29.s32 == v / 3, "healing %d: the replay has %d, %d", v, c.r30.s32, c.r29.s32);
    }
  }
  // a hit this PC's player takes with no enemy behind it (r29 the damage; Ancient Armor's share of the most HP)
  for (i32 v : {20, 32767, 32768, 100000}) {
    w.Write(true, 2, 0);
    w.m.W32(kRec + 8, u32(v) << 16);
    PPCContext c = NewContext(kStack + 0x10000);
    c.r3.u64 = kPlayer, c.r4.u64 = kRec, c.r29.s64 = v;
    HodNetReplay_OwnHit(c, b);
    EXPECT(g_replayed[0] == v && g_replayed[1] == 0, "own hit %d: replayed as %d", v, g_replayed[0]);
    wide::Side s;
    EXPECT(!wide::GetSide(kRec, &s), "own hit: its side stays");
  }
  // the address used again for a record without: the record's own
  w.m.W32(kPlayer + 2736, 7), w.Write(true, 2, 1), queue(36);
  EXPECT(wide::Amount(b, kQueued, wide::kPadmAmounts, 0) == 7, "a small amount after a big one");

  w.m.W32(kCtrl + 88, kStats), w.m.W32(kCopy + 2340, kCopyCtrl), w.m.W32(kCopyCtrl + 88, kCopyStats);
  const auto replay = [&] {
    PPCContext c = NewContext(kStack + 0x10000);
    c.r30.u64 = kQueued, c.r31.u64 = kCopy;
    most::cut_sub_824626F0(c, b);
  };
  for (float v : {656.0f, 10000.0f, 100000.0f}) {
    put(kStats + 16, v), put(kStats + 20, v / 2), put(kStats + 28, 50), put(kStats + 32, -10);
    for (u32 at : {16u, 20u, 28u, 32u}) put(kCopyStats + at, 1);
    w.Write(true, 0, 1), queue(97), replay();
    EXPECT(f(kCopyStats + 16) == v && f(kCopyStats + 20) == v / 2 && f(kCopyStats + 28) == 50 && f(kCopyStats + 32) == -10, "most of %g", v);
  }
  // a record this PC makes for itself, and stats that say nothing: the copy keeps its own
  put(kCopyStats + 16, 1);
  w.Write(true, 0, 0), queue(97), replay();
  EXPECT(f(kCopyStats + 16) == 1, "a record of this PC's own");
  put(kStats + 16, 0), put(kStats + 28, 0);
  w.Write(true, 0, 1), queue(97), replay();
  EXPECT(f(kCopyStats + 16) == 1, "no most HP");
  w.m.W32(kCopy + 2340, 0), put(kStats + 16, 5);
  w.Write(true, 0, 1), queue(97), replay();  // (no ctrl: nothing to write)
  wide::ClearSides();
}
}  // namespace

int main() {
  std::setvbuf(stdout, nullptr, _IONBF, 0);
  gen_harness::g_resolve = [](u32) -> PPCFunc* { return Ctrl; };
  TestStock();
  TestSpots();
  TestSoul();
  TestEvents();
  TestWhole();
  std::printf(g_fail ? "test_records_wide: FAILED\n" : "test_records_wide: ok\n");
  return g_fail ? 1 : 0;
}
