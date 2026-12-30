// openhod: the stage goes on when every player is a skeleton (src/hod/skeletons, T-recomp-fork-skeletons-go-on).
//   - the file, the starting stage, a script's word;
//   - with the rule off the four ports do what the game's originals (gen/skeletons.inc) do: the same calls with the same
//     arguments, the same bytes, over every state a player can be in;
//   - with it on: nobody left ends no stage (Quit Stage still does), a beaten skeleton costs no time and shows none, a lone
//     player comes back as a skeleton at the grave, and at the clear a skeleton becomes itself again, on its own PC only.
#include "gen_harness.h"

#include <bit>
#include <cmath>
#include <string>
#include <vector>

#include "../levelrules/lr_mem.h"
#include "../quitstage/quitstage.h"
#include "../skeletons/skeletons.h"

namespace sk = hod::skeletons;
using gen_harness::GuestMem;

namespace {
constexpr u32 kStack = 0x7F000000, kMgr = 0x40000000, kList = 0x40001000, kEntry = 0x40001100, kName = 0x40001200;
constexpr u32 kPlayers = 0x40010000, kPlayerSize = 0x2000, kSeats = 0x40020000, kSeatList = 0x40020100, kVtable = 0x40021000;
constexpr u32 kSeatGlobal = 0x8291D968, kGraves = 0x8291D8FC, kGameData = hod::levelrules::mem::kGameData;
u32 Player(int i) { return kPlayers + i * kPlayerSize; }
u32 Body(int i) { return Player(i) + 0x1800; }  // (+4 beaten, +5 a skeleton, +6 in its beaten state)
u32 F(float v) { return std::bit_cast<u32>(v); }

bool g_online = false;
std::vector<std::string> g_calls;
void Note(const char* what, PPCContext& c, bool f = false) {
  char s[120];
  std::snprintf(s, sizeof s, "%s %08X %08X %g", what, c.r3.u32, c.r4.u32, f ? c.f1.f64 : 0.0);
  g_calls.push_back(s);
}
int Calls(const char* what) {
  int n = 0;
  for (const auto& s : g_calls) n += s.rfind(what, 0) == 0;
  return n;
}
// the body's methods, by their place in the vtable
template <int kOff>
REX_FUNC(Method) {
  const u32 body = ctx.r3.u32;
  if (kOff == 156) ctx.r3.u64 = REX_LOAD_U8(body + 4);
  else if (kOff == 168) ctx.r3.u64 = REX_LOAD_U8(body + 5);
  else if (kOff == 160) ctx.r3.u64 = REX_LOAD_U8(body + 6);
  else if (kOff == 652) ctx.r3.u64 = 1;
  else Note(kOff == 52 ? "place" : "stand", ctx);
}
PPCFunc* Resolve(u32 a) {
  switch (a) {
    case 156: return Method<156>;
    case 160: return Method<160>;
    case 168: return Method<168>;
    case 652: return Method<652>;
    case 52: return Method<52>;
    case 152: return Method<152>;
    default: return nullptr;
  }
}
}  // namespace

// the game's functions around the ports
extern "C" REX_FUNC(sub_82223348) { ctx.r3.u64 = kGameData; }
extern "C" REX_FUNC(sub_8243F6D0) { ctx.r3.u64 = g_online; }
extern "C" REX_FUNC(sub_8245CD58) {
  const u32 h = ctx.r3.u32;
  ctx.r3.u64 = h && h <= 6 ? Player(h - 1) : 0;
}
extern "C" REX_FUNC(sub_82448998) { Note("where", ctx); REX_STORE_U32(ctx.r4.u32, F(3)); REX_STORE_U32(ctx.r4.u32 + 4, F(4)); }
extern "C" REX_FUNC(sub_823784C8) { Note("grave", ctx); }
extern "C" REX_FUNC(sub_82378650) { Note("at grave", ctx); REX_STORE_U32(ctx.r3.u32, F(70)); REX_STORE_U32(ctx.r3.u32 + 4, F(80)); }
extern "C" REX_FUNC(sub_8224AFA8) { Note("status", ctx, true); }
extern "C" REX_FUNC(sub_8244E488) { Note("reset", ctx); REX_STORE_U8(REX_LOAD_U32(ctx.r3.u32 + 2340) + 4, 0); }
extern "C" REX_FUNC(sub_8244ECE0) { Note("turn", ctx); REX_STORE_U8(REX_LOAD_U32(ctx.r3.u32 + 2340) + 5, ctx.r4.u8 ? 1 : 0); }
extern "C" REX_FUNC(__imp__sub_82454070) { Note("text", ctx); }
#define NOTHING(n) \
  extern "C" REX_FUNC(n) {}
NOTHING(__savegprlr_29)
NOTHING(__restgprlr_29)

#include "gen/skeletons.inc"
extern "C" REX_FUNC(sub_8244E608);
extern "C" REX_FUNC(sub_8244EAB0);
extern "C" REX_FUNC(sub_8245CF08);
extern "C" REX_FUNC(sub_82454070);
extern "C" REX_FUNC(__imp__sub_8245CF08) { gen_sub_8245CF08(ctx, base); }

namespace {
struct State {
  bool beaten, skeleton, beaten_state, mine, had_grave;
  float waited;
  u32 mode, flags;
};
void Setup(GuestMem& m, const State& s) {
  for (const auto& [a, n] : {std::pair<u32, u32>{kMgr, 0x30000}, {0x8291D000, 0x1000}, {0x82933000, 0x2000}, {kStack, 0x10000}})
    std::memset(m.At(a), 0, n);
  m.W32(hod::levelrules::mem::kStageList, kMgr);
  m.W32(kMgr + 0xCC, kList), m.W32(kMgr + 0xD0, kList + 4), m.W32(kList, kEntry), m.W32(kEntry, 40), m.W32(kEntry + 0x10, kName);
  std::memcpy(m.At(kName), "stage40_00", 11);
  m.W32(kMgr + 8, s.flags);
  m.W32(kGameData + 0xFB8, s.mode);
  m.W32(kSeatGlobal, kSeats), m.W32(kSeats + 20, kSeatList), m.W32(kSeatList, 1);
  m.W32(kGraves, kSeats);
  for (u32 off : {52, 152, 156, 160, 168, 652}) m.W32(kVtable + off, off);
  for (int i = 0; i < 6; ++i) {
    const u32 p = Player(i);
    m.W32(p + 4, i + 1), m.W32(p + 2340, Body(i)), m.W32(Body(i), kVtable);
    m.W8(Body(i) + 4, s.beaten), m.W8(Body(i) + 5, s.skeleton), m.W8(Body(i) + 6, s.beaten_state);
    m.W32(p + 2352, s.mine ? 1 : 2), m.W8(p + 2676, s.had_grave), m.W32(p + 2680, F(s.waited));
    m.W32(p + 2300, F(11)), m.W32(p + 2304, F(22)), m.W32(p + 2444, F(5));
  }
}
u32 Run(GuestMem& m, PPCFunc* fn, u32 r3, u32 r4 = 0, double f1 = 0) {
  PPCContext c = gen_harness::NewContext(kStack + 0x8000);
  c.r3.u64 = r3, c.r4.u64 = r4, c.f1.f64 = f1;
  g_calls.clear();
  fn(c, m.base());
  return c.r3.u32;
}
}  // namespace

int main() {
  gen_harness::g_resolve = Resolve;
  GuestMem a, b;
  for (auto* m : {&a, &b}) {
    m->Map(kMgr, 0x30000), m->Map(0x8291D000, 0x1000), m->Map(0x82933000, 0x2000), m->Map(kStack, 0x10000);
    m->Map(0x821C0000, 0x40000);          // (the game's constants: 0, but for the wait)
    m->W32(0x821D8700 + 2104, F(3.0f));   // (82448xxx: r30 = 0x821D8700, the seconds a beaten player lies)
    m->Map(0x82913000, 0x1000);
  }

  // ---- the file
  std::unordered_set<std::string> t;
  char why[160];
  const auto parse = [&](const std::string& s) { return sk::Parse(s.data(), s.size(), t, why, sizeof why); };
  EXPECT(parse("skeletons 1\r\nstage40_00\r\n\nstage41_00") && t.size() == 2 && t.count("stage41_00"), "two stages");
  EXPECT(parse("skeletons 1\n") && t.empty(), "none");
  EXPECT(!parse("") && !parse("skeletons 2\nstage40_00\n") && !parse("stage40_00\n") && t.empty(), "another file");
  EXPECT(!parse("skeletons 1\nstage 40\n") && !parse("skeletons 1\n" + std::string(32, 'a') + "\n") && t.empty(), "a wrong name");

  // ---- which stage; a script
  const State alive{false, false, false, true, false, 0, 0, 0x40};
  Setup(a, alive);
  sk::SetTextForTest("skeletons 1\nstage41_00\n");
  EXPECT(!sk::On() && !sk::Ask(true) && !sk::On(), "no stage: nothing to ask for");
  sk::StageStart(a.base());
  EXPECT(!sk::On(), "another stage's choice");
  EXPECT(sk::Ask(true) && sk::On() && sk::Ask(false) && !sk::On(), "a script's word, on and off");
  sk::Ask(true);
  sk::StageStart(a.base());
  EXPECT(!sk::On(), "it lasts one stage");
  sk::SetTextForTest("skeletons 1\nstage40_00\n");
  sk::StageStart(a.base());
  EXPECT(sk::On() && sk::Ask(false) && !sk::On(), "the level's choice, and a script over it");
  sk::StageEnd();
  EXPECT(!sk::On() && !sk::Ask(true), "after the stage");
  a.W32(kGameData + 0xFB8, 2);
  sk::StageStart(a.base());
  EXPECT(!sk::On() && !sk::Ask(true), "Survival: as the game's own");
  sk::StageStart(nullptr);
  EXPECT(!sk::On(), "no memory");

  // ---- off: the originals
  int runs = 0, came_back = 0;
  for (int bits = 0; bits < 64; ++bits)
    for (float waited : {0.0f, 2.95f, 5.0f})
      for (u32 mode : {0u, 2u})
        for (u32 flags : {0x40u, 0xC0u}) {
          const State s{!!(bits & 1), !!(bits & 2), !!(bits & 4), !!(bits & 8), !!(bits & 16), waited, mode, flags};
          g_online = bits & 32;
          struct {
            PPCFunc *port, *own;
          } const fns[] = {{sub_8244EAB0, gen_sub_8244EAB0}, {sub_8244E608, gen_sub_8244E608}, {sub_8245CF08, gen_sub_8245CF08}};
          for (const auto& f : fns) {
            Setup(a, s), Setup(b, s);
            const bool answers = f.port == sub_8245CF08;
            const u32 ra = Run(a, f.port, Player(0), 0, 0.1);
            const auto calls = g_calls;
            const u32 rb = Run(b, f.own, Player(0), 0, 0.1);
            const u32 d = GuestMem::FirstDiff(a, b, kMgr, 0x30000);
            EXPECT(!d && calls == g_calls && (!answers || (ra & 0xFF) == (rb & 0xFF)), "off, state %d %g %u: differs at %08X", bits, waited, mode, d);
            came_back += f.port == sub_8244EAB0 && Calls("turn");
            ++runs;
          }
        }
  EXPECT(came_back > 0, "the originals' return was in it");
  Run(a, sub_82454070, Player(0), 5);
  EXPECT(Calls("text") == 1, "off: the lost time is shown");
  a.W32(kMgr + 84, 2);
  EXPECT(sk::NewSkeletonDeaths(a.base(), kMgr) == 2 && a.R32(kMgr + 84) == 2, "off: and counted");

  // ---- on
  const auto on = [&](const State& s, bool online) {
    Setup(a, s);
    g_online = online;
    sk::StageStart(a.base());
    EXPECT(sk::On(), "on");
  };
  on({false, true, false, true, false, 0, 0, 0x40}, true);
  EXPECT(!(Run(a, sub_8245CF08, 0) & 0xFF), "everyone a skeleton: the stage goes on");
  EXPECT(hod::quitstage::AllDead(Run(a, sub_8245CF08, 0)) == 0, "... for the stage update too");
  hod::quitstage::Request(false);
  EXPECT(hod::quitstage::AllDead(Run(a, sub_8245CF08, 0)) == 1, "Quit Stage still ends it");
  sk::Ask(false);
  EXPECT(Run(a, sub_8245CF08, 0) & 0xFF, "a script ends the rule: the stage ends");
  sk::Ask(true);
  a.W32(kMgr + 84, 2);
  EXPECT(sk::NewSkeletonDeaths(a.base(), kMgr) == 0 && a.R32(kMgr + 84) == 0, "no time lost, now or later");
  for (u32 kind = 0; kind < 6; ++kind) {
    Run(a, sub_82454070, Player(0), kind);
    EXPECT(Calls("text") == (kind != 5), "text %u", kind);
  }

  // alone: beaten, a grave, the wait, a skeleton at the grave
  on({true, false, true, true, false, 0, 0, 0x40}, false);
  Run(a, sub_8244EAB0, Player(0), 0, 1.0);
  EXPECT(Calls("grave") == 1 && !Calls("turn"), "alone: a grave, then the wait");
  Run(a, sub_8244EAB0, Player(0), 0, 1.0);
  EXPECT(!Calls("grave") && !Calls("turn"), "one grave");
  Run(a, sub_8244EAB0, Player(0), 0, 1.5);
  EXPECT(Calls("turn 40010000 00000001") == 1 && Calls("at grave") == 1 && Calls("reset") == 1 && Calls("turn") == 1, "a skeleton at the grave");
  EXPECT(a.R32(Player(0) + 2260) == F(70) && !a.R8(Body(0) + 4) && a.R8(Body(0) + 5), "standing there");
  // Survival alone stays the game's own
  Setup(a, {true, false, true, true, false, 9, 2, 0x40});
  sk::StageStart(a.base());
  Run(a, sub_8244EAB0, Player(0), 0, 1.0);
  EXPECT(!Calls("turn") && !Calls("grave"), "Survival: nothing");

  // the clear: itself again, once, on its own PC, not while beaten, not once the chest is open or the stage over
  for (const bool online : {false, true}) {
    on({false, true, false, true, false, 0, 0, 0xC0}, online);
    Run(a, sub_8244EAB0, Player(0), 0, 0.1);
    EXPECT(Calls("turn 40010000 00000000") == 1 && Calls("reset") == 1 && !a.R8(Body(0) + 5), "the clear: itself again");
    Run(a, sub_8244EAB0, Player(0), 0, 0.1);
    EXPECT(g_calls.empty(), "once");
    on({false, true, false, false, false, 0, 0, 0xC0}, online);
    Run(a, sub_8244EAB0, Player(0), 0, 0.1);
    EXPECT(g_calls.empty(), "another PC's player: left to it");
    on({true, true, true, true, true, 0, 0, 0xC0}, online);
    Run(a, sub_8244EAB0, Player(0), 0, 0.1);
    EXPECT(!Calls("turn"), "a beaten one lies first");
    for (u32 flags : {0x40u, 0x1C0u, 0x2C0u, 0x480u, 0x880u}) {
      on({false, true, false, true, false, 0, 0, flags}, online);
      Run(a, sub_8244EAB0, Player(0), 0, 0.1);
      EXPECT(g_calls.empty(), "flags %X: stays a skeleton", flags);
    }
  }
  // beaten as a skeleton after the clear: gets up, then itself again
  on({true, true, true, true, true, 2.95f, 0, 0xC0}, false);
  Run(a, sub_8244EAB0, Player(0), 0, 0.1);
  EXPECT(!a.R8(Body(0) + 4) && !a.R8(Body(0) + 5), "beaten after the clear: up and itself again");

  std::printf("test_skeletons: %d runs beside the originals, %d failed\n", runs, g_fail);
  std::printf(g_fail ? "FAILED\n" : "test_skeletons ok\n");
  return g_fail != 0;
}
