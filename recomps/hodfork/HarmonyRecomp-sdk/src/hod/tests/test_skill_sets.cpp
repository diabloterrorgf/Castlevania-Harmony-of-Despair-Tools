// openhod: skill sets, offline (src/hod/chars/sets.h; OPENHOD_MOVE_SLOTS.md §4.3a).
//
// Layouts: the items.json parse (refusals, the highest of two, groups left to groups.h, no entry -> 1). The switch on a fake
// Loadout: the order clear (all four) -> check -> set, the target rule (a >= N -> 0), a refused item dropped, an item
// of a mod that is off kept dormant and given back, the store keyed by UUID across a run-id swap, sets = 1 untouched.
// OHSK: a round trip, a malformed chunk, an idle store writes nothing. The chord: a new press while skill is held
// counts and is masked, latched until the button is released (skill let go first: no late press), a button held
// before skill is not a chord, unbound, triggers, the binding equal to the skill button never chords.
#include <chrono>
#include <thread>
#include "gen_harness.h"

#include <cstring>
#include <string>
#include <vector>

#include "../chars/sets.h"

using namespace hod;
namespace cs = hod::chars::sets;
using ids::Uuid;

namespace {

#define CHECK(c) EXPECT(c, "%s", #c)

Uuid U(uint8_t n) {
  Uuid u;
  u.b[0] = 0xA0;
  u.b[15] = n;
  return u;
}

// Items: id 100+n <-> U(100+n) for n < 50; id 300 has no UUID; U(250) is an item whose mod is off (no id).
bool ItemUuid(uint32_t id, Uuid* out) {
  if (id < 100 || id >= 150) return false;
  *out = U(uint8_t(id));
  return true;
}
bool ItemId(const Uuid& u, uint32_t* id) {
  if (u.b[0] != 0xA0 || u.b[15] < 100 || u.b[15] >= 150) return false;
  *id = u.b[15];
  return true;
}

// A fake Loadout: words 0-14, a call log, a check that refuses some ids.
struct Fake {
  uint32_t w[15] = {};
  std::vector<std::string> log;
  std::vector<uint32_t> refuse;
  cs::Guest G() {
    cs::Guest g;
    g.word = [this](uint32_t s) { return w[s]; };
    g.clear = [this](uint32_t s) {
      log.push_back("clear " + std::to_string(s));
      w[s] = 0;
    };
    g.check = [this](uint32_t id, uint32_t s) {
      log.push_back("check " + std::to_string(id) + " " + std::to_string(s));
      for (uint32_t r : refuse)
        if (r == id) return false;
      return true;
    };
    g.set = [this](uint32_t id, uint32_t s) {
      log.push_back("set " + std::to_string(id) + " " + std::to_string(s));
      w[s] = id;
      return true;
    };
    return g;
  }
};

void TestLayouts() {
  std::vector<std::string> log;
  const std::string c1 = "a0000000-0000-0000-0000-000000000001", c2 = "a0000000-0000-0000-0000-000000000002";
  const std::string text = R"({"version": 1, "items": [], "layouts": [
    {"character": ")" + c1 + R"(", "sets": 3},
    {"character": ")" + c1 + R"(", "sets": 2},
    {"character": ")" + c2 + R"(", "sets": 30, "groups": [{"name": "x", "slots": 1}]},
    {"character": "nope", "sets": 2},
    {"character": ")" + c2 + R"(", "sets": 65536},
    {"character": ")" + c2 + R"(", "sets": 1.5},
    {"character": ")" + c2 + R"(", "sets": 0},
    {"sets": 2},
    7]})";
  auto m = cs::ParseLayouts(text, &log);
  Uuid u1, u2;
  ids::Parse(c1, &u1);
  ids::Parse(c2, &u2);
  CHECK(m.size() == 2 && m[u1] == 3 && m[u2] == 30);
  CHECK(log.size() == 6);  // nope, 65536, 1.5, 0, no character, not an object (groups: chars/groups.h's own parse)
  log.clear();
  CHECK(cs::ParseLayouts(R"({"version": 2, "layouts": [{"character": ")" + c1 + R"(", "sets": 3}]})", &log).empty());
  CHECK(cs::ParseLayouts("not json", &log).empty());
  CHECK(cs::ParseLayouts(R"({"version": 1, "layouts": 3})", &log).empty() && log.size() == 1);
  cs::SetCounts(m);
  CHECK(cs::Count(u1) == 3 && cs::Count(u2) == 30 && cs::Count(U(9)) == 1 && cs::AnyLayouts());
  cs::SetCounts({});
  CHECK(cs::Count(u1) == 1 && !cs::AnyLayouts());
  // the launches of one process (B-fork-restart-minors): a character with sets installed before a Restart is seen then
  cs::LaunchArm arm;
  auto s = arm.Launch(false);
  CHECK(s.stage && !s.frame);
  s = arm.Launch(true);
  CHECK(!s.stage && s.frame);
  s = arm.Launch(false);
  CHECK(!s.stage && !s.frame);
  s = arm.Launch(true);
  CHECK(!s.stage && !s.frame);  // (each hook once)
  std::printf("layouts: ok\n");
}

void TestTarget() {
  CHECK(cs::Target(0, 1, 3) == 1 && cs::Target(2, 1, 3) == 0 && cs::Target(1, 4, 3) == 2);
  CHECK(cs::Target(5, 1, 3) == 0 && cs::Target(5, 2, 3) == 1);  // (a >= N: the first step goes to 0)
  CHECK(cs::Target(0, 3, 3) == 0 && cs::Target(1, 1, 1) == 1 && cs::Target(1, 0, 3) == 1);
  std::printf("target: ok\n");
}

void TestSwitch() {
  cs::SetResolvers(&ItemUuid, &ItemId);
  cs::Clear();
  const Uuid ch = U(1);
  Fake f;
  f.w[8] = 101;  // set 0: G0 in slot 8, an item with no UUID in slot 10
  f.w[10] = 300;
  cs::SwitchResult r = cs::Switch(ch, 1, f.G());
  CHECK(r.switched && r.from == 0 && r.to == 1 && r.placed == 0);
  CHECK(f.log.size() == 4 && f.log[0] == "clear 8" && f.log[3] == "clear 11");
  CHECK(f.w[8] == 0 && f.w[10] == 0 && cs::Active(ch) == 1);
  // set 1: G1 in slot 9, then to set 2 (empty), then back to 0
  f.w[9] = 102;
  f.log.clear();
  r = cs::Switch(ch, 2, f.G());
  CHECK(r.switched && f.w[9] == 0 && cs::Active(ch) == 2);
  f.log.clear();
  r = cs::Switch(ch, 0, f.G());
  CHECK(r.switched && r.placed == 2 && f.w[8] == 101 && f.w[10] == 300 && f.w[9] == 0);
  // the order: all four cleared before the first check
  CHECK(f.log.size() == 8 && f.log[3] == "clear 11" && f.log[4] == "check 101 8" && f.log[5] == "set 101 8" &&
        f.log[6] == "check 300 10");
  // a view: set 0 live, set 1 stored, set 2 (empty) not
  cs::SetCounts({{ch, 3}});
  cs::View v = cs::ViewOf(ch, {101, 0, 300, 0});
  CHECK(v.sets == 3 && v.active == 0 && v.items.size() == 3 && v.items[1][1] == 102 && v.items[2][0] == 0 &&
        v.items[0][2] == 300);
  // the check refuses: dropped, logged, the rest placed
  f.log.clear();
  cs::Switch(ch, 1, f.G());
  CHECK(f.w[9] == 102);
  f.refuse = {101};
  cs::Switch(ch, 0, f.G());
  CHECK(f.w[8] == 0 && f.w[10] == 300);
  f.refuse.clear();
  // the same item in two sets (inactive sets don't count copies)
  f.w[8] = 102;
  cs::Switch(ch, 1, f.G());
  CHECK(f.w[9] == 102 && f.w[8] == 0);
  cs::Switch(ch, 0, f.G());
  CHECK(f.w[8] == 102 && f.w[10] == 300);
  // no-op switches
  f.log.clear();
  r = cs::Switch(ch, 0, f.G());
  CHECK(!r.switched && f.log.empty());
  r = cs::Switch(ch, 0xFFFF, f.G());  // (no set has this number)
  CHECK(!r.switched && f.log.empty());
  // another character's store is its own; keyed by UUID (a run-id swap changes nothing here: the caller resolves)
  Fake g;
  g.w[11] = 140;
  cs::Switch(U(2), 1, g.G());
  CHECK(cs::Active(U(2)) == 1 && cs::Active(ch) == 0 && g.w[11] == 0);
  cs::Switch(U(2), 0, g.G());
  CHECK(g.w[11] == 140 && cs::Active(U(2)) == 0);
  cs::SetCounts({});
  std::printf("switch: ok\n");
}

void TestDormant() {
  cs::SetResolvers(&ItemUuid, &ItemId);
  cs::Clear();
  const Uuid ch = U(3);
  // a saved store whose set 1 holds U(250) (its mod is off) in slot 8 and G 105 in slot 9
  std::vector<uint8_t> chunk = {0, 1};
  chunk.insert(chunk.end(), ch.b, ch.b + 16);
  chunk.insert(chunk.end(), {0, 1, 0, 0});
  chunk.insert(chunk.end(), {1, 0, 0, 0});
  const Uuid off = U(250), g105 = U(105);
  const Uuid nil;
  for (const Uuid* u : {&off, &g105, &nil, &nil}) chunk.insert(chunk.end(), u->b, u->b + 16);
  CHECK(cs::Decode(chunk.data(), chunk.size(), 1));
  Fake f;
  f.w[8] = 101;
  cs::SwitchResult r = cs::Switch(ch, 1, f.G());
  CHECK(r.dormant == 1 && r.placed == 1 && f.w[8] == 0 && f.w[9] == 105);
  // saved while dormant: the mask names slot 8
  std::vector<uint8_t> e = cs::Encode();
  CHECK(e.size() == 2 + 20 + (4 + 64) + 16 && e[2 + 16] == 1 && e[2 + 18] == 1);
  // switched out with slot 8 still empty: the dormant item goes back to set 1
  cs::Switch(ch, 0, f.G());
  CHECK(f.w[8] == 101 && f.w[9] == 0);
  cs::View v = cs::ViewOf(ch, {101, 0, 0, 0});
  CHECK(v.items.size() == 2 && v.items[1][0] == 0 && v.items[1][1] == 105);
  e = cs::Encode();
  CHECK(e.size() == 2 + 20 + 68 && std::memcmp(&e[2 + 20 + 4], off.b, 16) == 0);
  // the player fills that slot while the dormant item is out: the new item replaces it
  cs::Switch(ch, 1, f.G());
  f.w[8] = 110;
  cs::Switch(ch, 0, f.G());
  v = cs::ViewOf(ch, {101, 0, 0, 0});
  CHECK(v.items[1][0] == 110);
  std::printf("dormant: ok\n");
}

// An item a load kept because its mod is off belongs to the set that was live in the file.
std::vector<std::pair<uint32_t, Uuid>> g_kept;
void TestKeptByALoad() {
  cs::SetResolvers(&ItemUuid, &ItemId);
  cs::Clear();
  const Uuid ch = U(4);
  Fake f;
  f.w[9] = 107;                      // slot 8's item and an old one of slot 9 were kept; slot 9 has another by now
  g_kept = {{8, U(250)}, {9, U(251)}};
  cs::Guest g = f.G();
  g.pending = [](uint32_t slot) {
    Uuid item;
    for (auto it = g_kept.begin(); it != g_kept.end(); ++it)
      if (it->first == slot) {
        item = it->second;
        g_kept.erase(it);
        break;
      }
    return item;
  };
  CHECK(cs::Switch(ch, 1, g).switched && g_kept.empty() && f.w[8] == 0 && f.w[9] == 0);
  std::vector<uint8_t> e = cs::Encode();  // set 0 is stored with it
  const Uuid off = U(250), g107 = U(107);
  CHECK(e.size() == 2 + 20 + 68 && std::memcmp(&e[2 + 20 + 4], off.b, 16) == 0 &&
        std::memcmp(&e[2 + 20 + 4 + 16], g107.b, 16) == 0);
  CHECK(cs::Switch(ch, 0, f.G()).dormant == 1 && f.w[9] == 107);  // back in set 0: still remembered
  cs::Clear();
  std::printf("kept by a load: ok\n");
}

void TestSave() {
  cs::SetResolvers(&ItemUuid, &ItemId);
  cs::Clear();
  CHECK(!cs::NeedsChunk());
  Fake f;
  f.w[8] = 101;
  f.w[11] = 300;  // (no UUID: kept this run, not saved)
  cs::Switch(U(1), 2, f.G());
  f.w[10] = 120;
  CHECK(cs::NeedsChunk());
  const std::vector<uint8_t> e = cs::Encode();
  cs::Clear();
  CHECK(!cs::NeedsChunk() && cs::Active(U(1)) == 0);
  CHECK(cs::Decode(e.data(), e.size(), 1));
  CHECK(cs::Active(U(1)) == 2 && cs::Encode() == e);
  cs::View v = cs::ViewOf(U(1), {0, 0, 120, 0});
  CHECK(v.items.size() == 3 && v.items[0][0] == 101 && v.items[0][3] == 0 && v.items[2][2] == 120);
  // malformed: short, a stored set equal to the active one, a bad mask, trailing bytes, an unknown version
  std::vector<uint8_t> bad = e;
  bad.pop_back();
  CHECK(!cs::Decode(bad.data(), bad.size(), 1));
  bad = e;
  bad[2 + 20] = 2;  // (the stored set's number = active)
  CHECK(!cs::Decode(bad.data(), bad.size(), 1));
  CHECK(cs::ChunkVersion() == 1 && !cs::Decode(e.data(), e.size(), 0) && !cs::Decode(e.data(), e.size(), 3));
  bad = e;
  bad[2 + 18] = 0x10;
  CHECK(!cs::Decode(bad.data(), bad.size(), 1));
  bad = e;
  bad.push_back(0);
  CHECK(!cs::Decode(bad.data(), bad.size(), 1));
  CHECK(!cs::Decode(bad.data(), 1, 1));
  // back to set 0 with nothing stored: idle, no chunk
  cs::Clear();
  Fake g;
  cs::Switch(U(4), 1, g.G());
  cs::Switch(U(4), 0, g.G());
  CHECK(!cs::NeedsChunk() && cs::Characters().empty());
  const std::vector<uint8_t> empty = cs::Encode();
  CHECK(empty.size() == 2 && empty[0] == 0 && empty[1] == 0);
  std::printf("save: ok\n");
}

// More sets than the 16 a layout could have before: the switch, the menu, the view and the save.
void TestManySets() {
  cs::SetResolvers(&ItemUuid, &ItemId);
  cs::Clear();
  const Uuid ch = U(5);
  cs::SetCounts({{ch, 30}});
  CHECK(cs::Count(ch) == 30 && cs::MenuStep(0, 30, -1) == 29 && cs::MenuStep(29, 30, 1) == 0 && cs::Target(29, 1, 30) == 0);
  CHECK(cs::MenuTitle("Skill", 29, 30) == "Skill < 30/30 >");
  CHECK(cs::Target(65533, 1, 65535) == 65534 && cs::Target(65534, 1, 65535) == 0 && cs::Target(65534, 65534, 65535) == 65533);
  CHECK(cs::MenuStep(65534, 65535, 1) == 0 && cs::MenuStep(0, 65535, -1) == 65534);
  // every set holds an item of its own in slot 8
  Fake f;
  f.w[8] = 100;
  for (uint16_t k = 1; k < 30; ++k) {
    CHECK(cs::Switch(ch, k, f.G()).switched);
    CHECK(f.w[8] == 0);
    f.w[8] = 100 + k;
    CHECK(cs::ChunkVersion() == (k < 16 ? 1 : 2));  // (a save an older build reads, while it can)
  }
  cs::View v = cs::ViewOf(ch, {129, 0, 0, 0});
  CHECK(v.sets == 30 && v.active == 29 && v.items.size() == 30);
  for (uint32_t k = 0; k < v.items.size(); ++k) CHECK(v.items[k][0] == 100 + k);
  const std::vector<uint8_t> e = cs::Encode();
  CHECK(e.size() == 2 + 24 + 29 * 68);
  cs::Clear();
  CHECK(!cs::Decode(e.data(), e.size(), 1));
  cs::Clear();
  CHECK(cs::Decode(e.data(), e.size(), 2) && cs::Active(ch) == 29 && cs::Encode() == e);
  CHECK(!cs::Decode(e.data(), e.size() - 1, 2));
  // back to a set from the save, past the old limit
  CHECK(cs::Switch(ch, 20, f.G()).switched && f.w[8] == 120);
  // a version 2 chunk keeps a dormant item too
  cs::Clear();
  std::vector<uint8_t> chunk = {0, 1};
  chunk.insert(chunk.end(), ch.b, ch.b + 16);
  chunk.insert(chunk.end(), {0x01, 0x2C, 0, 0, 1, 0, 0, 0});  // (active 300, nothing stored, slot 8 dormant)
  const Uuid off = U(250);
  chunk.insert(chunk.end(), off.b, off.b + 16);
  CHECK(cs::Decode(chunk.data(), chunk.size(), 2) && cs::Active(ch) == 300 && cs::Encode() == chunk);
  cs::SetCounts({});
  cs::Clear();
  std::printf("many sets: ok\n");
}

// The loadout message carries the active set's number only (T-recomp-fork-loadout-parts-pace): about 940 filled sets
// were 31 message parts. 1 set and nothing stored: nothing goes.
void TestWire() {
  cs::SetResolvers(&ItemUuid, &ItemId);
  cs::Clear();
  const Uuid ch = U(6);
  cs::SetCounts({{ch, 940}});
  Fake f;
  for (uint32_t j = 8; j < 12; ++j) f.w[j] = 100 + j;
  for (uint16_t k = 1; k < 940; ++k) {
    CHECK(cs::Switch(ch, k, f.G()).switched);
    for (uint32_t j = 8; j < 12; ++j) f.w[j] = 100 + (k + j) % 50;
  }
  const cs::View v = cs::ViewOf(ch, {f.w[8], f.w[9], f.w[10], f.w[11]});
  size_t filled = 0;
  for (size_t k = 0; k < v.items.size(); ++k)
    if (k != v.active)
      for (uint32_t id : v.items[k]) filled += id != 0;
  CHECK(v.sets == 940 && v.active == 939 && filled == 939u * 4);
  const cs::Wire w = cs::ForWire(v);
  CHECK(w.send && w.active == 939);
  const Uuid one = U(7);
  CHECK(!cs::ForWire(cs::ViewOf(one, {101, 0, 0, 0})).send);
  cs::SetCounts({});
  cs::Clear();
  std::printf("wire: ok\n");
}

void TestChord() {
  constexpr uint16_t A = 0x1000, B = 0x2000, X = 0x4000;
  uint8_t lt = 0, rt = 0;
  auto pad = [&](uint16_t b, uint8_t bind) {
    uint16_t x = b;
    cs::FilterPad(0, &x, &lt, &rt, bind);
    return x;
  };
  cs::ClearChord();
  cs::TakePending();
  // skill not held: A passes, nothing counted
  cs::SetSkillHeld(false);
  CHECK(pad(A, 0) == A && pad(0, 0) == 0 && cs::Pending() == 0);
  // skill held: a new A press counts once and is masked while held
  cs::SetSkillHeld(true);
  CHECK(pad(A | X, 0) == X && cs::Pending() == 1);
  CHECK(pad(A, 0) == 0 && cs::Pending() == 1);
  // skill let go first: A still masked until released (no late jump)
  cs::SetSkillHeld(false);
  CHECK(pad(A, 0) == 0);
  CHECK(pad(0, 0) == 0 && pad(A, 0) == A && cs::Pending() == 1);
  pad(0, 0);
  // a button held before skill was held is not a chord (a held jump is not cut)
  CHECK(pad(A, 0) == A);
  cs::SetSkillHeld(true);
  CHECK(pad(A, 0) == A && cs::Pending() == 1);
  pad(0, 0);
  CHECK(pad(A, 0) == 0 && cs::TakePending() == 2 && cs::Pending() == 0);
  pad(0, 0);
  // unbound: nothing
  CHECK(pad(A, 0xFF) == A && cs::Pending() == 0);
  pad(0, 0xFF);
  // another button: B
  pad(0, 1);
  CHECK(pad(A | B, 1) == A && cs::Pending() == 1);
  pad(0, 1);
  // a trigger: RT (7) masked to 0 while latched
  pad(0, 7);
  rt = 200;
  pad(0, 7);
  CHECK(rt == 0 && cs::Pending() == 2);
  rt = 10;  // (below the threshold: released)
  pad(0, 7);
  CHECK(rt == 10);
  rt = 0;
  // the binding equal to the skill button: the skill press itself is down before "held" is published, so it never
  // makes a new press while held (the frame end publishes after the game read it)
  cs::SetSkillHeld(false);
  cs::ClearChord();
  CHECK(pad(X, 2) == X);  // skill (X) pressed: not held yet
  cs::SetSkillHeld(true);
  CHECK(pad(X, 2) == X && cs::Pending() == 0);  // held now, X still down: no new press
  // a new binding starts over (a button already down when bound is not a press)
  CHECK(pad(X | A, 0) == (X | A) && cs::Pending() == 0);
  pad(X, 0);
  // ClearChord: pending goes; a latch of a button still down stays until it is released
  CHECK(pad(X | A, 0) == X && cs::Pending() == 1);
  cs::ClearChord();
  CHECK(cs::Pending() == 0 && pad(A, 0) == 0);
  CHECK(pad(0, 0) == 0 && pad(A, 0) == 0 && cs::TakePending() == 1);  // (skill still held: a new press counts)
  cs::SetSkillHeld(false);
  pad(0, 0);
  cs::ClearChord();
  // users: 0-3 have their own latch; a user past 3 is ignored
  uint16_t x = A;
  CHECK(!cs::FilterPad(4, &x, &lt, &rt, 0) && x == A);
  std::printf("chord: ok\n");
}

// The SDK calls the filter up to three times per read: the state, the presses since the last read (buttons only),
// the analog extremes (buttons 0). Only the state call may read a release.
void TestChordPasses() {
  using cs::Pass;
  constexpr uint16_t A = 0x1000, B = 0x2000, X = 0x4000;
  uint8_t lt = 0, rt = 0;
  constexpr uint64_t kPad = 0, kKeyboard = 0x0200000000000001ull;
  auto call = [&](uint64_t src, Pass pass, uint16_t b, uint8_t bind) {
    uint16_t x = b;
    cs::FilterPad(0, src, pass, &x, &lt, &rt, bind);
    return x;
  };
  // one read: state, then presses (when any), then extremes; returns what the game sees of the state
  auto read = [&](uint16_t held, uint16_t pressed, uint8_t bind, uint64_t src = kPad) {
    const uint16_t out = call(src, Pass::kState, held, bind);
    if (pressed) call(src, Pass::kPresses, pressed, bind);
    call(src, Pass::kExtremes, 0, bind);
    return out;
  };
  cs::SetSkillHeld(false);
  cs::ClearChord();
  cs::TakePending();
  read(0, 0, 0);
  // skill + A held over many reads: one switch, A masked every read
  cs::SetSkillHeld(true);
  CHECK(read(X | A, A, 0) == X);
  for (int i = 0; i < 5; ++i) CHECK(read(X | A, 0, 0) == X);
  CHECK(cs::TakePending() == 1);
  // released: A passes again
  CHECK(read(X, 0, 0) == X);
  // a jump held before skill: no chord on any later read
  cs::SetSkillHeld(false);
  CHECK(read(A, A, 0) == A);
  cs::SetSkillHeld(true);
  for (int i = 0; i < 4; ++i) CHECK(read(X | A, 0, 0) == (X | A));
  CHECK(cs::Pending() == 0);
  read(X, 0, 0);
  // another button pressed while A is latched: still one switch
  CHECK(read(X | A, A, 0) == X);
  CHECK(read(X | A | B, B, 0) == (X | B));
  CHECK(cs::TakePending() == 1);
  read(X, 0, 0);
  // a tap between two reads (the state reads A up, the presses hold A): one switch, the tap masked
  CHECK(call(kPad, Pass::kState, X, 0) == X);
  CHECK(call(kPad, Pass::kPresses, A, 0) == 0);
  call(kPad, Pass::kExtremes, 0, 0);
  CHECK(read(X, 0, 0) == X && cs::TakePending() == 1);
  // RT bound: the extremes call masks the trigger while latched and doesn't release it
  read(X, 0, 7);
  rt = 200;
  call(kPad, Pass::kState, X, 7);
  CHECK(rt == 0 && cs::Pending() == 1);
  rt = 255;
  call(kPad, Pass::kExtremes, 0, 7);
  CHECK(rt == 0);
  rt = 200;
  call(kPad, Pass::kState, X, 7);
  CHECK(rt == 0 && cs::TakePending() == 1);
  // the release read: the state reads RT up, the same read's extremes still hold the pull: masked, no switch
  rt = 0;
  call(kPad, Pass::kState, X, 7);
  rt = 255;
  call(kPad, Pass::kExtremes, 0, 7);
  CHECK(rt == 0 && cs::Pending() == 0);
  // the next read's extremes are the game's again (skill not held: a flick passes)
  cs::SetSkillHeld(false);
  rt = 0;
  call(kPad, Pass::kState, X, 7);
  rt = 255;
  call(kPad, Pass::kExtremes, 0, 7);
  CHECK(rt == 255 && cs::Pending() == 0);
  cs::SetSkillHeld(true);
  // an RT pull between two reads (up at both state calls, only the extremes hold it): one switch, the flick masked
  rt = 0;
  call(kPad, Pass::kState, X, 7);
  rt = 255;
  call(kPad, Pass::kExtremes, 0, 7);
  CHECK(rt == 0 && cs::TakePending() == 1);
  rt = 0;
  read(X, 0, 7);  // (a quiet read: the read ending a latch arms no new extremes tap)
  // RT pulled after the state sample and still held at the next reads: one switch, masked until let go
  rt = 0;
  call(kPad, Pass::kState, X, 7);
  rt = 255;
  call(kPad, Pass::kExtremes, 0, 7);
  CHECK(rt == 0 && cs::Pending() == 1);
  for (int i = 0; i < 2; ++i) {
    rt = 200;
    call(kPad, Pass::kState, X, 7);
    CHECK(rt == 0);
    rt = 200;
    call(kPad, Pass::kExtremes, 0, 7);
    CHECK(rt == 0);
  }
  rt = 0;
  call(kPad, Pass::kState, X, 7);
  rt = 200;
  call(kPad, Pass::kExtremes, 0, 7);
  CHECK(rt == 0 && cs::TakePending() == 1);
  rt = 0;
  read(X, 0, 7);  // (a quiet read: the read ending a latch arms no new extremes tap)
  // a short RT tap after the state sample: the extremes count it; the next read reads it up but its extremes still
  // hold the pull: masked, not counted again
  rt = 0;
  call(kPad, Pass::kState, X, 7);
  rt = 255;
  call(kPad, Pass::kExtremes, 0, 7);
  CHECK(rt == 0 && cs::Pending() == 1);
  rt = 0;
  call(kPad, Pass::kState, X, 7);
  rt = 255;
  call(kPad, Pass::kExtremes, 0, 7);
  CHECK(rt == 0 && cs::TakePending() == 1);
  // RT held before skill, let go: its release read's extremes are no switch (and pass)
  cs::SetSkillHeld(false);
  rt = 200;
  call(kPad, Pass::kState, X, 7);
  CHECK(rt == 200);
  cs::SetSkillHeld(true);
  rt = 0;
  call(kPad, Pass::kState, X, 7);
  rt = 255;
  call(kPad, Pass::kExtremes, 0, 7);
  CHECK(rt == 255 && cs::Pending() == 0);
  rt = 0;
  read(X, 0, 7);
  // a press the state sample missed (sampled before the presses were taken): counted by the presses call, then the
  // next read's state sees A held: no second switch, masked until released
  read(X, 0, 0);
  CHECK(call(kPad, Pass::kState, X, 0) == X);
  CHECK(call(kPad, Pass::kPresses, A, 0) == 0);
  call(kPad, Pass::kExtremes, 0, 0);
  CHECK(cs::Pending() == 1);
  for (int i = 0; i < 3; ++i) CHECK(read(X | A, 0, 0) == X);
  CHECK(read(X, 0, 0) == X && cs::TakePending() == 1);
  CHECK(read(X | A, A, 0) == X && cs::TakePending() == 1);
  read(X, 0, 0);
  // each device (here the keyboard pad) keeps its own state: a key bound to A chords too, and the pad's state is untouched
  read(X, 0, 0);
  // (a device first seen with the button held: not a press)
  CHECK(read(X | A, A, 0, kKeyboard) == (X | A) && cs::Pending() == 0);
  read(X, 0, 0, kKeyboard);
  CHECK(read(X | A, A, 0, kKeyboard) == X && cs::Pending() == 1);
  CHECK(read(X, 0, 0) == X);
  CHECK(read(X | A, 0, 0, kKeyboard) == X && cs::TakePending() == 1);
  read(X, 0, 0, kKeyboard);
  // a rebinding seen first on a presses call is not a press
  CHECK(call(kPad, Pass::kPresses, B, 1) == B && cs::Pending() == 0);
  read(X, 0, 1);
  // a second device of the same user reading nothing (the idle pad, read after the pad each read): one switch
  constexpr uint64_t kIdle = 0x0300000000000000ull;
  read(X, 0, 0);
  for (int i = 0; i < 4; ++i) {
    CHECK(read(X | A, i == 0 ? A : 0, 0) == X);
    read(0, 0, 0, kIdle);
  }
  CHECK(cs::TakePending() == 1);
  read(X, 0, 0);
  // one press on two devices of a seat in one read (input.inject adds it to the pad and the idle pad): one switch,
  // both masked; released on both: the next press counts once again
  read(X, 0, 0);
  read(X, 0, 0, kIdle);
  for (int i = 0; i < 3; ++i) {
    CHECK(read(X | A, i == 0 ? A : 0, 0) == X);
    CHECK(read(X | A, i == 0 ? A : 0, 0, kIdle) == X);
  }
  CHECK(cs::TakePending() == 1);
  read(X, 0, 0);
  read(X, 0, 0, kIdle);
  CHECK(read(X | A, A, 0) == X);
  CHECK(read(X | A, A, 0, kIdle) == X);
  CHECK(cs::TakePending() == 1);
  read(X, 0, 0);
  read(X, 0, 0, kIdle);
  // a device holding a latch that stops being read (unplugged while held): after 250 ms it no longer blocks the seat
  constexpr uint64_t kGone = 0x0100000000000007ull;
  read(X, 0, 0, kGone);
  CHECK(read(X | A, A, 0, kGone) == X && cs::TakePending() == 1);
  CHECK(read(X | A, A, 0) == X && cs::Pending() == 0);  // (within the window: one press)
  read(X, 0, 0);
  std::this_thread::sleep_for(std::chrono::milliseconds(300));
  read(X, 0, 0);
  CHECK(read(X | A, A, 0) == X && cs::TakePending() == 1);
  read(X, 0, 0);
  // a pad plugged in again and again (a wireless one that sleeps; the SDK's SDL3 driver gives it a new id each time):
  // the chord works on it every time (B-fork-chord-after-many-pads)
  for (uint64_t id = 100; id < 140; ++id) {
    const uint64_t again = 0x0100000000000000ull + id;
    read(X, 0, 0, again);
    CHECK(read(X | A, A, 0, again) == X && cs::TakePending() == 1);
    read(X, 0, 0, again);
  }
  read(X, 0, 0);
  CHECK(read(X | A, A, 0) == X && cs::TakePending() == 1);  // (the pad that stayed)
  read(X, 0, 0);
  // a user past 3: ignored
  uint16_t x = A;
  CHECK(!cs::FilterPad(4, kPad, Pass::kState, &x, &lt, &rt, 0) && x == A);
  cs::SetSkillHeld(false);
  cs::ClearChord();
  std::printf("chord passes: ok\n");
}

void TestMenu() {
  // rows 4-7 (slots 8-11) only
  CHECK(!cs::MenuRow(3) && cs::MenuRow(4) && cs::MenuRow(7) && !cs::MenuRow(8) && !cs::MenuRow(0));
  // wrap both ways
  CHECK(cs::MenuStep(0, 3, 1) == 1 && cs::MenuStep(2, 3, 1) == 0);
  CHECK(cs::MenuStep(0, 3, -1) == 2 && cs::MenuStep(1, 3, -1) == 0);
  // 1 set: nothing; no direction: nothing
  CHECK(cs::MenuStep(0, 1, 1) == 0 && cs::MenuStep(1, 3, 0) == 1);
  // a set past the count (a mod off): right to set 0, left to the last
  CHECK(cs::MenuStep(5, 3, 1) == 0 && cs::MenuStep(5, 3, -1) == 2);
  CHECK(cs::MenuTitle("Skill", 0, 1) == "Skill");
  CHECK(cs::MenuTitle("Skill", 1, 3) == "Skill < 2/3 >");
  CHECK(cs::MenuTitle("Skill", 4, 3) == "Skill < ?/3 >");
  std::printf("menu: ok\n");
}

}  // namespace

int main() {
  TestLayouts();
  TestTarget();
  TestSwitch();
  TestDormant();
  TestKeptByALoad();
  TestSave();
  TestManySets();
  TestWire();
  TestChord();
  TestChordPasses();
  TestMenu();
  std::printf(g_fail ? "test_skill_sets: %d FAILED\n" : "test_skill_sets: ok\n", g_fail);
  return g_fail ? 1 : 0;
}
