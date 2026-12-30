// OpenHoD online: R1 step 4c part 1, host checks per enemy (game/hostctx.h, owners NotHost). Run by
// src/online/tests/run_tests.cmd.
#include <cstdio>
#include <map>
#include <vector>

#include "../game/hostctx.h"
#include "../game/owners.h"

using namespace online::game;

static int g_failures = 0;
#define CHECK(cond)                                               \
  do {                                                            \
    if (!(cond)) {                                                \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
      ++g_failures;                                               \
    }                                                             \
  } while (0)

constexpr uint32_t A = 0x0A000001, B = 0x0A000002;  // A is the host

static void TestClasses() {
  CHECK(hostctx::IsC1(0x821E3998u));   // YA_SK7
  CHECK(hostctx::IsC1(0x821E40A8u));   // frank
  CHECK(hostctx::IsC1(0x821E4188u));   // frdm (part 2a)
  CHECK(hostctx::IsC1(0x821E4E30u));   // sedm
  CHECK(!hostctx::IsC1(0x821E2C68u));  // death: part 2b
  CHECK(!hostctx::IsC1(0x821E4500u));  // imp: no host checks
  CHECK(!hostctx::IsC1(0));
  CHECK(hostctx::NetIdOf(0x00000123u) == 0x123);
}

static void TestCounts() {
  hostctx::Commands c;
  c.Sent(5);
  c.Sent(5);
  c.Sent(6);
  CHECK(c.SentCount(5) == 2 && c.SentCount(6) == 1 && c.SentCount(7) == 0);
  c.Received(A, 5);
  c.Received(B, 5);
  c.Received(A, 5);
  CHECK(c.ReceivedCount(A, 5) == 2 && c.ReceivedCount(B, 5) == 1 && c.ReceivedCount(A, 6) == 0);
  c.Reset();
  CHECK(c.SentCount(5) == 0 && c.ReceivedCount(A, 5) == 0);
}

static void TestHoldCatchUp() {
  hostctx::Commands c;
  c.Received(A, 9);  // one command of A's already here
  c.Hold(9, A, 3, 100);
  bool ended = false, timed_out = false;
  CHECK(c.Holding(9, 101, &ended, &timed_out) && !ended);
  c.Received(A, 9);
  c.Received(B, 9);  // (another sender's command does not count)
  CHECK(c.Holding(9, 102));
  c.Received(A, 9);  // the third
  CHECK(!c.Holding(9, 103, &ended, &timed_out));
  CHECK(ended && !timed_out);
  CHECK(c.Holds() == 0);
  CHECK(!c.Holding(9, 104, &ended) && !ended);  // (gone: no second "ended")
}

static void TestHoldNothingInFlight() {
  hostctx::Commands c;
  c.Hold(4, A, 0, 50);  // the old owner sent nothing: no wait
  CHECK(!c.Holding(4, 50));
}

static void TestHoldTimeout() {
  hostctx::Commands c;
  c.Hold(9, A, 2, 100);
  CHECK(c.Holding(9, 100 + hostctx::kHoldFrames - 1));
  bool ended = false, timed_out = false;
  CHECK(!c.Holding(9, 100 + hostctx::kHoldFrames, &ended, &timed_out));
  CHECK(ended && timed_out);
  // A clock that went back (a new stage's frames) ends the hold too.
  c.Hold(9, A, 2, 500);
  CHECK(!c.Holding(9, 10));
}

static void TestHoldWrap() {
  hostctx::Commands c;
  for (int i = 0; i < 65535; ++i) c.Received(A, 1);  // count 65535
  c.Hold(1, A, 1, 0);                                // the old owner's count wrapped to 1
  CHECK(c.Holding(1, 1));
  c.Received(A, 1);  // 0
  CHECK(c.Holding(1, 2));
  c.Received(A, 1);  // 1
  CHECK(!c.Holding(1, 3));
}

static void TestDrop() {
  hostctx::Commands c;
  c.Hold(2, A, 5, 0);
  c.Drop(2);
  CHECK(!c.Holding(2, 1) && c.Holds() == 0);
}

static void TestAnswers() {
  owners::Owners o;
  o.Reset(A);
  CHECK(o.NotHost().empty());  // fresh stage: every enemy is the host's
  owners::Own own;
  own.net_id = 7;
  own.gen = 0;
  own.epoch = 1;
  own.owner = B;
  own.reason = owners::kHandoff;
  CHECK(o.Apply(own));
  own.net_id = 8;
  CHECK(o.Apply(own));
  const auto rows = o.NotHost();
  CHECK(rows.size() == 2 && rows[0].owner == B);
  std::vector<hostctx::Row> in;
  for (const auto& r : rows) in.push_back({r.net_id, r.owner});
  // On B: owns both, 8 still holding.
  auto onB = hostctx::Answers(in, B, [](uint16_t id) { return id == 8; });
  CHECK(onB.size() == 2 && onB[7] && !onB[8]);
  // On A (the host): owns neither.
  auto onA = hostctx::Answers(in, A, [](uint16_t) { return false; });
  CHECK(!onA[7] && !onA[8]);
  CHECK(onA.find(9) == onA.end());  // not listed: stock answer
  // Back to the host: no longer listed.
  own.net_id = 7;
  own.epoch = 2;
  own.owner = A;
  CHECK(o.Apply(own));
  CHECK(o.NotHost().size() == 1);
}

struct MapReader : hostctx::Reader {
  std::map<uint32_t, uint32_t> u32;
  std::map<uint32_t, uint8_t> u8;
  bool U8(uint32_t off, uint8_t* out) const override {
    const auto it = u8.find(off);
    if (it == u8.end()) return false;
    *out = it->second;
    return true;
  }
  bool U32(uint32_t off, uint32_t* out) const override {
    const auto it = u32.find(off);
    if (it == u32.end()) return false;
    *out = it->second;
    return true;
  }
};

static void TestBosses() {
  CHECK(hostctx::IsBoss(0x821E2C68u) && hostctx::IsAnswered(0x821E2C68u));  // death
  CHECK(hostctx::IsBoss(0x821E21A0u) && hostctx::IsAnswered(0x821E21A0u));  // Dracula's fighter (part 2c)
  CHECK(!hostctx::IsBoss(hostctx::kDraculaController));                       // the controller: no net id
  CHECK(hostctx::IsBossHandler(0x8228CAC0u) && hostctx::IsBossHandler(0x82279878u));  // DRA3's, fighter's
  CHECK(hostctx::DraculaForm(0x821E2478u) == 0 && hostctx::DraculaForm(0x821E22E0u) == 1 &&
        hostctx::DraculaForm(0x821E21A0u) == 2 && hostctx::DraculaForm(0x821E2C68u) == -1);
  CHECK(hostctx::IsAnswered(0x821E40A8u));  // frank (c1)
  CHECK(hostctx::IsBossHandler(0x822C5AC8u) && !hostctx::IsBossHandler(0x8224B838u));  // death's; the type-15 one
  CHECK(hostctx::IsBossType(10) && hostctx::IsBossType(13) && !hostctx::IsBossType(15));
  MapReader none;
  CHECK(hostctx::Movable(0x821E40A8u, none));   // not a boss: always
  CHECK(!hostctx::Movable(0x821E2C68u, none));  // a boss with unreadable fields: not now
  CHECK(!hostctx::Movable(0x821E22E0u, none));  // a Dracula form with unreadable fields: not now
  // T-api-owner-not-host: the module stand-in answers per enemy; a module boss (type 10) stays with the host
  CHECK(hostctx::IsAnswered(hostctx::kStandin) && !hostctx::IsBoss(hostctx::kStandin) && !hostctx::IsC1(hostctx::kStandin));
  CHECK(!hostctx::Movable(hostctx::kStandin, none));
  MapReader standin;
  standin.u32[hostctx::kStandinTypeAt] = 15;
  CHECK(hostctx::Movable(hostctx::kStandin, standin));
  standin.u32[hostctx::kStandinTypeAt] = 0;  // (offline / before 822510C8: not a boss)
  CHECK(hostctx::Movable(hostctx::kStandin, standin));
  standin.u32[hostctx::kStandinTypeAt] = 10;
  CHECK(!hostctx::Movable(hostctx::kStandin, standin));
  MapReader death;
  death.u8[0xF3A8] = 0;
  death.u32[0xF3A4] = 2;
  CHECK(hostctx::Movable(0x821E2C68u, death));
  death.u32[0xF3A4] = 3;
  CHECK(!hostctx::Movable(0x821E2C68u, death));
  death.u32[0xF3A4] = 1;
  death.u8[0xF3A8] = 1;  // mid-transition
  CHECK(!hostctx::Movable(0x821E2C68u, death));
  MapReader brau;
  brau.u8[0xF3E4] = 0;
  brau.u8[0xF3B0] = 0;
  brau.u32[0xF3A4] = 2;
  CHECK(hostctx::Movable(0x821E1F38u, brau));  // (state != 1: the pending field is not read)
  brau.u32[0xF3A4] = 1;
  brau.u32[0xF3AC] = 0xFFFFFFFFu;
  CHECK(!hostctx::Movable(0x821E1F38u, brau));
  brau.u32[0xF3AC] = 4;
  CHECK(hostctx::Movable(0x821E1F38u, brau));
  brau.u8[0xF3E4] = 1;  // a kind-1 command buffered
  CHECK(!hostctx::Movable(0x821E1F38u, brau));
  MapReader asyu;
  asyu.u32[0xF420] = 0x822624B8u;  // idle
  asyu.u8[0xF3A4] = 0;
  CHECK(!hostctx::Movable(0x821E1CD8u, asyu));
  asyu.u32[0xF420] = 0x82262000u;
  CHECK(hostctx::Movable(0x821E1CD8u, asyu));
  // fafni (part 2c): the sticky +0x10144 blocks only while the kind word says a kind 1 is buffered.
  MapReader fafni;
  fafni.u8[0x10144] = 1;
  fafni.u32[0x10140] = 4;
  fafni.u32[0xF3A4] = 14;
  fafni.u32[0xF3A8] = 2;
  CHECK(hostctx::Movable(0x821E2658u, fafni));
  fafni.u32[0x10140] = 1;
  CHECK(!hostctx::Movable(0x821E2658u, fafni));
  fafni.u8[0x10144] = 0;
  CHECK(hostctx::Movable(0x821E2658u, fafni));
  fafni.u32[0xF3A8] = 0xFFFFFFFFu;
  CHECK(!hostctx::Movable(0x821E2658u, fafni));
  // Dracula's forms: only the active one, between actions.
  MapReader dra3;
  dra3.u8[0x117] = 1;
  dra3.u8[0x1D2] = 0;
  dra3.u8[0xF771] = 0;
  dra3.u32[0xF3A4] = 1;
  dra3.u32[0xF3AC] = 5;
  CHECK(hostctx::Movable(0x821E2478u, dra3));
  dra3.u8[0x117] = 0;  // not active yet
  CHECK(!hostctx::Movable(0x821E2478u, dra3));
  dra3.u8[0x117] = 1;
  dra3.u8[0xF771] = 1;  // a kind 1 buffered
  CHECK(!hostctx::Movable(0x821E2478u, dra3));
  MapReader fighter;
  fighter.u8[0x117] = 1;
  fighter.u8[0x1D2] = 0;
  fighter.u8[0xF694] = 0;
  fighter.u32[0xF3A4] = 1;
  fighter.u32[0xF3A8] = 1;
  CHECK(hostctx::Movable(0x821E21A0u, fighter));
  fighter.u8[0x1D2] = 1;  // dying
  CHECK(!hostctx::Movable(0x821E21A0u, fighter));
  MapReader x1;
  x1.u8[0x117] = 1;
  x1.u8[0x1D2] = 0;
  x1.u8[0xF44D] = 0;
  x1.u8[0xF469] = 0;
  x1.u32[0xF3A4] = 0;
  x1.u32[0xF3AC] = 0xFFFFFFFFu;  // the initial state
  CHECK(!hostctx::Movable(0x821E22E0u, x1));
  x1.u32[0xF3AC] = 2;
  CHECK(hostctx::Movable(0x821E22E0u, x1));
  // Commands from shots: not counted.
  auto payload = [](std::map<uint32_t, uint8_t> m) {
    return [m](uint32_t off, uint8_t* out) {
      const auto it = m.find(off);
      if (it == m.end()) return false;
      *out = it->second;
      return true;
    };
  };
  CHECK(hostctx::UncountedCommand(0x821E1CD8u, payload({{0, 1}})));      // asyu catch
  CHECK(!hostctx::UncountedCommand(0x821E1CD8u, payload({{0, 0}})));
  CHECK(hostctx::UncountedCommand(0x821E2478u, payload({{0x10, 2}})));   // DRA3 grab
  CHECK(!hostctx::UncountedCommand(0x821E2478u, payload({{0x10, 1}})));
  CHECK(!hostctx::UncountedCommand(0x821E2478u, payload({})));           // unreadable: counted
  CHECK(!hostctx::UncountedCommand(0x821E2C68u, payload({{0, 1}})));
  // The receive filter's owner-only kinds (part 2c-2).
  CHECK(hostctx::OwnerOnlyCommand(0x821E1CD8u, payload({{0, 0}, {0xD, 0x23}})));    // asyu action 3
  CHECK(!hostctx::OwnerOnlyCommand(0x821E1CD8u, payload({{0, 0}, {0xD, 0x2A}})));   // asyu action 10: death
  CHECK(!hostctx::OwnerOnlyCommand(0x821E1CD8u, payload({{0, 1}, {0xD, 0x23}})));   // the catch
  CHECK(hostctx::OwnerOnlyCommand(0x821E1F38u, payload({{0, 0}, {1, 1}})));         // brau u16 1
  CHECK(!hostctx::OwnerOnlyCommand(0x821E1F38u, payload({{0, 1}, {1, 1}})));        // brau u16 0x101
  CHECK(!hostctx::OwnerOnlyCommand(0x821E1F38u, payload({{0, 0}, {1, 2}})));        // brau died
  CHECK(hostctx::OwnerOnlyCommand(0x821E2748u, payload({{0, 0}, {1, 9}})));         // last 9
  CHECK(!hostctx::OwnerOnlyCommand(0x821E2748u, payload({{0, 0}, {1, 3}})));        // last part damage
  CHECK(hostctx::OwnerOnlyCommand(0x821E2658u, payload({{0x10, 1}})));              // fafni 1
  CHECK(!hostctx::OwnerOnlyCommand(0x821E2658u, payload({{0x10, 4}})));             // fafni fight start
  CHECK(hostctx::OwnerOnlyCommand(0x821E29E0u, payload({{0, 8}})) && !hostctx::OwnerOnlyCommand(0x821E29E0u, payload({{0, 7}})));
  CHECK(hostctx::OwnerOnlyCommand(0x821E2C68u, payload({{0, 2}})) && !hostctx::OwnerOnlyCommand(0x821E2C68u, payload({{0, 4}})));
  CHECK(hostctx::OwnerOnlyCommand(0x821E21A0u, payload({{0x20, 3}})) && !hostctx::OwnerOnlyCommand(0x821E21A0u, payload({{0x20, 5}})));
  CHECK(hostctx::OwnerOnlyCommand(0x821E22E0u, payload({{0xC, 2}})) && !hostctx::OwnerOnlyCommand(0x821E22E0u, payload({{0xC, 3}})));
  CHECK(hostctx::OwnerOnlyCommand(0x821E2478u, payload({{0x10, 3}})) && !hostctx::OwnerOnlyCommand(0x821E2478u, payload({{0x10, 2}})));
  CHECK(!hostctx::OwnerOnlyCommand(0x821E2478u, payload({})));                      // unreadable: kept
  CHECK(!hostctx::OwnerOnlyCommand(hostctx::kDraculaController, payload({{4, 1}})));  // the controller's start
}

// An enemy that waits for an order when this PC comes to own it (TakeOver).
struct Mem : hostctx::Reader {
  std::map<uint32_t, uint8_t> at;
  bool U8(uint32_t o, uint8_t* out) const override {
    const auto it = at.find(o);
    return it != at.end() ? (*out = it->second, true) : false;
  }
  bool U32(uint32_t o, uint32_t* out) const override {
    uint8_t b[4];
    for (uint32_t i = 0; i < 4; ++i)
      if (!U8(o + i, &b[i])) return false;
    *out = (uint32_t(b[0]) << 24) | (b[1] << 16) | (b[2] << 8) | b[3];
    return true;
  }
  void W32(uint32_t o, uint32_t v) {
    for (uint32_t i = 0; i < 4; ++i) at[o + i] = static_cast<uint8_t>(v >> (24 - 8 * i));
  }
  // (as OnTakeOver writes; how many writes)
  size_t Take(uint32_t vtable, bool alone = false) {
    const auto writes = hostctx::TakeOver(vtable, *this, alone);
    for (const auto& w : writes) w.byte ? void(at[w.offset] = static_cast<uint8_t>(w.value)) : W32(w.offset, w.value);
    return writes.size();
  }
  uint32_t R32(uint32_t o) const {
    uint32_t v = 0xDEAD;
    U32(o, &v);
    return v;
  }
};

static Mem Dullahan(uint32_t command, bool entered, bool awake) {
  Mem m;
  m.W32(0xF3AC, command), m.W32(0xF3B4, 1), m.W32(0xF3B8, 0);
  m.at[0xF4E4] = 0, m.at[0xF4F8] = 0, m.at[0xF4BE] = entered, m.at[0xF3A8] = awake;
  return m;
}

static void TestTakeOver() {
  constexpr uint32_t kD = hostctx::kDullahan, kF = hostctx::kFinalGuard;
  CHECK(hostctx::Parks(kD) && hostctx::Parks(kF) && !hostctx::Parks(0x821E40A8u));
  Mem m = Dullahan(13, true, false);  // he fought on the old owner's PC: his rest, awake; then nothing more
  CHECK(m.Take(kD) == 3 && m.R32(0xF3AC) == 12 && m.R32(0xF3B4) == 0 && m.at[0xF3A8] == 1);
  CHECK(m.Take(kD) == 0);
  m = Dullahan(13, false, false);  // nobody woke him yet: he looks for a player, still asleep
  CHECK(m.Take(kD) == 2 && m.R32(0xF3AC) == 1 && m.R32(0xF3B4) == 0 && m.at[0xF3A8] == 0);
  m = Dullahan(13, false, true);  // hit in his sleep: command 1 begins his entrance
  CHECK(m.Take(kD) == 2 && m.R32(0xF3AC) == 1 && m.at[0xF3A8] == 1);
  m = Dullahan(7, true, false);  // in an attack: that goes on, but he is awake
  CHECK(m.Take(kD) == 1 && m.R32(0xF3AC) == 7 && m.R32(0xF3B4) == 1 && m.at[0xF3A8] == 1);
  m = Dullahan(2, false, false);  // in his entrance
  CHECK(m.Take(kD) == 0);
  m = Dullahan(13, true, true), m.at[0xF4E4] = 1;  // his next order is here
  CHECK(m.Take(kD) == 0);
  m = Dullahan(13, true, true), m.at[0xF4F8] = 1;  // or about to be read
  CHECK(m.Take(kD) == 0);
  m = Dullahan(13, true, true), m.W32(0xF3B8, 17);  // he dies
  CHECK(m.Take(kD) == 0);
  m = Dullahan(13, true, true), m.at.erase(0xF4E4);  // unreadable
  CHECK(m.Take(kD) == 0);

  const auto guard = [](uint32_t state, uint32_t room) {
    Mem g;
    g.W32(0xF448, state), g.W32(0xF3F8, room << 16);
    g.at[0xF430] = 0, g.at[0xF3B4] = 0, g.at[0xF44C] = 0;
    return g;
  };
  m = guard(0x82310E58u, 7);
  CHECK(m.Take(kF) == 1 && m.at[0xF44C] == 1 && m.Take(kF) == 0);
  m = guard(0x82310E58u, 7), m.at[0xF430] = 1;
  CHECK(m.Take(kF) == 0);
  m = guard(0x82310E58u, 7), m.at[0xF3B4] = 1;
  CHECK(m.Take(kF) == 0);
  m = guard(0x82310E58u, 0);  // his fight has not begun
  CHECK(m.Take(kF) == 0);
  m = guard(0x823113E8u, 7);  // in an attack
  CHECK(m.Take(kF) == 0);
  // Before his first order his next state is none of his: the wait, which he begins again when he is alone.
  const auto next = [](Mem& g, uint32_t vtable = hostctx::kFinalGuard) {
    const auto writes = hostctx::NoOrderYet(vtable, g);
    for (const auto& w : writes) g.W32(w.offset, w.byte ? 0xBADu : w.value);
    return writes.size();
  };
  for (const uint32_t junk : {0u, 0xCDCDCDCDu, 0x82310E5Cu, 0x82305700u}) {
    m = guard(0x82310E58u, 7), m.W32(0xF450, junk);
    CHECK(next(m) == 1 && m.R32(0xF450) == 0x82310E58u && next(m) == 0 && m.at[0xF44C] == 0);
    m = guard(0x82310E58u, 0), m.W32(0xF450, junk);  // his room not known yet
    CHECK(next(m) == 1);
  }
  for (const uint32_t state : {0x82310E58u, 0x823110F0u, 0x823113E8u, 0x82311708u, 0x82311BC8u, 0x82311E40u, 0x82312348u, 0x82312740u,
                               0x82312BC8u}) {  // ordered, or chosen by himself
    m = guard(0x82310E58u, 7), m.W32(0xF450, state);
    CHECK(next(m) == 0);
  }
  m = guard(0x823113E8u, 7), m.W32(0xF450, 0);  // not in his wait
  CHECK(next(m) == 0);
  m = guard(0x82310E58u, 7);  // unreadable
  CHECK(next(m) == 0);
  m.W32(0xF450, 0);  // another class
  CHECK(next(m, kD) == 0 && next(m, 0x821E40A8u) == 0);
  const auto death = [](uint32_t state, bool moving, uint32_t mode) {
    Mem d;
    d.W32(0xF3A4, state), d.W32(0xFAB8, mode), d.W32(0xFAB4, 0x3F800000u);
    d.at[0xF3A8] = moving;
    return d;
  };
  for (const uint32_t mode : {2u, 4u}) {
    m = death(1, false, mode);
    CHECK(m.Take(hostctx::kDeath) == 2 && m.R32(0xFAB8) == 0 && m.R32(0xFAB4) == 0 && m.Take(hostctx::kDeath) == 0);
    m = death(1, true, mode);  // on his way to another state
    CHECK(m.Take(hostctx::kDeath) == 0);
    for (const uint32_t state : {0u, 5u, 10u, 11u, 14u}) {  // not begun, an attack, dead, before the fight
      m = death(state, false, mode);
      CHECK(m.Take(hostctx::kDeath) == 0);
    }
  }
  for (const bool alone : {false, true}) {
    m = death(0, false, 3);  // the fight goes on after a command 0, but the order for it never came
    CHECK(m.Take(hostctx::kDeath, alone) == 2 && m.R32(0xFAB8) == 0 && m.R32(0xFAB4) == 0 && m.Take(hostctx::kDeath, alone) == 0);
    m = death(0, true, 3);  // it came: he is on his way
    CHECK(m.Take(hostctx::kDeath, alone) == 0);
    for (const uint32_t state : {1u, 2u, 5u, 10u, 14u}) {  // fighting, an attack, dead, before the fight
      m = death(state, false, 3);
      CHECK(m.Take(hostctx::kDeath, alone) == 0);
    }
    m = death(0, false, 1);  // about to choose
    CHECK(m.Take(hostctx::kDeath, alone) == 0);
  }
  // Alone in the room the game ends Dullahan's and the Final Guard's wait itself; an awake Dullahan still stays awake, and Death
  // still needs it.
  m = Dullahan(13, true, true);
  CHECK(m.Take(kD, true) == 0);
  m = Dullahan(13, false, false);
  CHECK(m.Take(kD, true) == 0);
  m = Dullahan(13, true, false);
  CHECK(m.Take(kD, true) == 1 && m.at[0xF3A8] == 1 && m.R32(0xF3AC) == 13 && m.Take(kD, true) == 0);
  m = guard(0x82310E58u, 7);
  CHECK(m.Take(kF, true) == 0);
  m = death(1, false, 2);
  CHECK(m.Take(hostctx::kDeath, true) == 2 && m.Take(hostctx::kDeath, true) == 0);
  m = death(1, false, 3);  // fighting
  CHECK(m.Take(hostctx::kDeath) == 0);
  m = Dullahan(13, true, false);  // another class
  CHECK(m.Take(0x821E40A8u) == 0);
}

int main() {
  TestTakeOver();
  TestBosses();
  TestClasses();
  TestCounts();
  TestHoldCatchUp();
  TestHoldNothingInFlight();
  TestHoldTimeout();
  TestHoldWrap();
  TestDrop();
  TestAnswers();
  if (g_failures) {
    std::printf("test_hostctx: %d failure(s)\n", g_failures);
    return 1;
  }
  std::printf("test_hostctx: all passed\n");
  return 0;
}
