// openhod: boss rooms (bossroom.h) on a fake guest memory: the kind file's parser, the doors recorded at the gimmick
// make, the bound enemies at the spawn (boss_rules rows in the room, bind rows), the state machine idle -> fight ->
// done (doors off / on through the game's 522, the boss_room event, the end: clear request or boss chest), a door two
// rooms share, a send that fails, a boss gone without dying, Survival and the stage enter. The game's calls and the
// level events are fakes here (bossroom_game.cpp and levelevents.cpp are not in this build).
#include "gen_harness.h"

#include <cmath>
#include <string>
#include <vector>

#include "../bossroom/bossroom.h"
#include "../levelevents/levelevents.h"
#include "../levelrules/levelrules.h"
#include "../levelrules/lr_mem.h"

namespace hod::spawn {
bool RunTime() { return false; }  // (no run-time spawn: spawn.cpp is not in this build)
}

// levelrules.cpp's game call and the patrol paths (not in this build)
extern "C" REX_FUNC(sub_82599F08) {}
namespace hod::levelrules {
bool PathsBoot() { return false; }
void PathsStageEnter(uint8_t*) {}
}  // namespace hod::levelrules

// ---- fakes: the game's calls and the level events
struct SendRec {
  u32 handle;
  bool on;
};
static std::vector<SendRec> g_sends;
static bool g_send_ok = true;
static int g_chests = 0, g_clears = 0;
struct RoomEv {
  int room;
  bool done;
};
static std::vector<RoomEv> g_events;
namespace hod::bossroom::game {
bool SendOnOff(PPCContext&, uint8_t*, uint32_t handle, bool on) {
  if (!g_send_ok) return false;
  g_sends.push_back({handle, on});
  return true;
}
void BossChest(PPCContext&, uint8_t*) { ++g_chests; }
void StageSize(PPCContext&, uint8_t*, uint32_t& w, uint32_t& h) { w = 960, h = 160; }   // (the 60 x 10 cell map)
}  // namespace hod::bossroom::game
namespace hod::levelevents {
void BossRoom(int32_t room, bool done) { g_events.push_back({room, done}); }
bool RequestClear() {
  ++g_clears;
  return true;
}
}  // namespace hod::levelevents

namespace br = hod::bossroom;
using gen_harness::GuestMem;

namespace {

constexpr u32 kBossDoorVt = 0x821E5AB8, kShutterVVt = 0x821E74D0, kSwitchVt = 0x821E6118, kEnemyVt = 0x821E3000;
constexpr u32 kPlayerVt = 0x821E3100;

struct World {
  GuestMem m;
  u8* b() { return m.base(); }
  u32 next_obj = 0x40001000, next_handle = 0x00010001;
  u32 table = 0x40018000;
  u32 seats = 0x40014100;
  World() {
    m.Map(0x40000000, 0x20000);
    m.Map(0x70000000, 0x1000);
    m.Map(0x821E0000, 0x8000);
    m.Map(0x8291D000, 0x1000);
    m.Map(0x82933000, 0x2000);
    m.W32(0x8291D9F0, 0x40017000);   // the entity manager's handle table
    m.W32(0x40017000 + 0xAC, table);
    m.W32(0x40017000 + 0xB0, table + 64 * 16);
    m.W32(0x8291D9C8, 0x40016000);   // the stage list: "stage99_00"
    m.W32(0x40016000 + 12, 0);
    m.W32(0x40016000 + 0xCC, 0x40016100);
    m.W32(0x40016000 + 0xD0, 0x40016104);
    m.W32(0x40016100, 0x40016200);
    m.W32(0x40016200 + 0x10, 0x40016300);
    Name(0x40016300, "stage99_00");
    // the map: 60 x 10 cells; room 1 at cells 0-19, room 2 at 20-39, room 3 at 40-59 (the cell word's high byte)
    m.W32(0x8291D918, 0x40015000);
    m.W32(0x40015000 + 0x10, 0x40015100);
    m.W32(0x40015000 + 0x14, 0x40015200);
    m.W32(0x40015100 + 4, (60u << 16) | 10u);   // (+4 width, +6 height: big-endian u16 pair)
    for (u32 cy = 0; cy < 10; cy++)
      for (u32 cx = 0; cx < 60; cx++) m.W8(0x40015200 + 2 * (cy * 60 + cx), static_cast<u8>(1 + cx / 20));
    // the players' seats
    m.W32(0x8291D968, 0x40014000);
    m.W32(0x40014000 + 0x14, seats);
  }
  void Name(u32 a, const char* s) {
    for (u32 i = 0; s[i] || (m.W8(a + i, 0), false); i++) m.W8(a + i, static_cast<u8>(s[i]));
  }
  u32 Obj(u32 vt, u32* handle) {
    const u32 o = next_obj;
    next_obj += 0x1000;
    const u32 h = next_handle++;
    m.W32(o, vt);
    m.W32(o + 4, h);
    m.W32(table + ((h & 0xFFFF) << 4), h);
    m.W32(table + ((h & 0xFFFF) << 4) + 4, o);
    *handle = h;
    return o;
  }
  void Kill(u32 h) { m.W32(table + ((h & 0xFFFF) << 4), 0); }
  u32 NameAt(const char* s) {
    static u32 at = 0x40019000;
    const u32 a = at;
    at += 32;
    Name(a, s);
    return a;
  }
  void F(u32 a, float v) {
    u32 u;
    std::memcpy(&u, &v, 4);
    m.W32(a, u);
  }
  // a player in a seat at a point (px)
  u32 Player(int seat, float x, float y) {
    u32 h;
    const u32 p = Obj(kPlayerVt, &h);
    m.W32(p + 8, 2);
    F(p + 0x8D4, x);
    F(p + 0x8D8, y);
    m.W32(seats + 4 * seat, h);
    return p;
  }
  void Move(u32 p, float x) { F(p + 0x8D4, x); }
  // an enemy spawned for the placement (name, spawn x, spawn y), then at a point: as the game, the spawn ends with the
  // position floats +88/+92 still 0 (its spawn point is at +80/+84) and the first update sets them
  u32 Enemy(const char* name, i32 x, i32 y, float px, float py, u32* h) {
    const u32 o = Obj(kEnemyVt, h);
    F(o + 80, static_cast<float>(x));
    F(o + 84, static_cast<float>(y));
    br::EnemySpawned(b(), NameAt(name), x, y, *h);
    F(o + 88, px);
    F(o + 92, py);
    return o;
  }
  u32 Door(u32 vt, const char* name, i32 x, i32 y, u32* h) {
    const u32 o = Obj(vt, h);
    br::GimmickMade(b(), o, NameAt(name), x, y);
    return o;
  }
};

void Tick(World& w) {
  PPCContext c = gen_harness::NewContext(0x70000800);
  br::StageTick(c, w.b());
}
void Clear() {
  g_sends.clear();
  g_events.clear();
  g_chests = g_clears = 0;
  g_send_ok = true;
}

// ---- every bound enemy beaten with no player in the room (B-fork-bossroom-idle-death)
void IdleDeath() {
  World w;
  char why[200];
  EXPECT(br::ParseForTest("kinds 1\nroom stage99_00 2 clear -\nroom stage99_00 3 chest -\n"
                          "bind stage99_00 3 1000 80 bat\nbind stage99_00 3 1100 80 bat\n", why, sizeof why), "the table: %s", why);
  br::StageEnter();
  Clear();
  w.Player(0, 100.0f, 64.0f);   // (in room 1 all along)
  u32 hboss, hb1, hb2;
  const u32 boss = w.Enemy("skel", 320, 80, 450.0f, 80.0f, &hboss);
  w.Enemy("bat", 500, 80, 900.0f, 80.0f, &hb1);
  const u32 bat2 = w.Enemy("bat", 550, 80, 900.0f, 80.0f, &hb2);
  w.m.W32(0x40016000 + 8, 0x40);   // (the stage runs)
  Tick(w);
  EXPECT(br::RoomStateForTest(0) == 0 && br::RoomStateForTest(1) == 0 && g_events.empty(), "all alive: idle");
  w.Kill(hb1);
  Tick(w);
  EXPECT(br::RoomStateForTest(1) == 0 && g_chests == 0, "one of two beaten: idle");
  w.m.W8(boss + 466, 1);
  Tick(w);
  EXPECT(br::RoomStateForTest(0) == 2 && g_events.size() == 1 && g_events[0].room == 2 && g_events[0].done && g_clears == 1,
         "the boss beaten from outside: done, the clear asked");
  // the stage ends: its enemies are freed, not beaten
  w.m.W32(0x40016000 + 8, 0x40 | 0x400);
  w.Kill(hb2);
  Tick(w);
  EXPECT(br::RoomStateForTest(1) == 0 && g_chests == 0, "the stage ending: no chest");
  w.m.W32(0x40016000 + 8, 0x40);
  Tick(w);
  EXPECT(br::RoomStateForTest(1) == 2 && g_chests == 1, "running: the chest");
  (void)bat2;
  Tick(w);
  EXPECT(g_chests == 1 && g_clears == 1, "each end once");
}

// ---- no fixed counts (T-recomp-fork-nolimit-level-tables): 100 chapters' rows, a bad one among them; a stage whose
// three rooms have 300 doors and 600 bound enemies
void Many() {
  std::string text = "kinds 1\nroom stage99_00 1 win -\n";   // (a bad row: left out alone)
  for (int ch = 100; ch < 200; ch++)
    for (int r = 0; r < 256; r++) {
      const std::string at = " stage" + std::to_string(ch) + "_00 " + std::to_string(r) + " ";
      text += "room" + at + "clear cam,bar\ndoor" + at + "16 16 bossDoor\nbind" + at + "32 16 skel\nlabel" + at + "\"B" +
              std::to_string(r) + "\"\n";
    }
  constexpr int kN = 300;
  text += "room stage99_00 2 none bar\nroom stage99_00 3 chest -\nlabel stage99_00 2 \"The last\"\n";
  for (int i = 0; i < kN; i++) {
    text += "door stage99_00 2 " + std::to_string(i) + " 16 bossDoor\n";
    text += "bind stage99_00 " + std::to_string(2 + i % 2) + " " + std::to_string(2 * i) + " 32 bat\n";
    text += "bind stage99_00 " + std::to_string(2 + i % 2) + " " + std::to_string(2 * i) + " 48 bat\n";
  }
  char why[200] = "";
  EXPECT(br::ParseForTest(text, why, sizeof why), "the tables of 100 chapters: %s", why);
  EXPECT(br::RoomStateForTest(25600 + 1) == 0 && br::RoomStateForTest(25600 + 2) == -1, "25602 room rows");
  World w;
  w.m.Map(0x41000000, 0x200000);
  w.next_obj = 0x41000000;
  w.table = 0x41180000;
  w.m.W32(0x40017000 + 0xAC, w.table);
  w.m.W32(0x40017000 + 0xB0, w.table + 0x1000 * 16);
  w.m.W32(0x40016000 + 8, 0x40);   // (the stage runs)
  br::StageEnter();
  Clear();
  auto small = [&](u32 vt, u32* h) {
    const u32 o = w.Obj(vt, h);
    w.next_obj = o + 0x400;
    return o;
  };
  const u32 bat = w.NameAt("bat"), door = w.NameAt("bossDoor");
  std::vector<u32> hs, doors;
  for (int i = 0; i < kN; i++) {
    u32 h;
    br::GimmickMade(w.b(), small(kBossDoorVt, &h), door, i, 16);
    doors.push_back(h);
    for (int y : {32, 48}) {
      const u32 o = small(kEnemyVt, &h);
      w.F(o + 0x98, 10), w.F(o + 0x9C, 10);
      br::EnemySpawned(w.b(), bat, i, y, h);
      hs.push_back(h);
    }
  }
  Tick(w);
  EXPECT(g_sends.size() == kN, "every door is opened once: %zu", g_sends.size());
  w.next_obj = 0x40001000;
  const u32 p = w.Player(0, 400.0f, 64.0f);   // (room 2)
  w.m.W32(p + 0x930, 1);
  Clear();
  Tick(w);
  bool shut = g_sends.size() == kN;
  for (const SendRec& s : g_sends) shut = shut && !s.on;
  br::Bar bar{};
  EXPECT(shut && br::RoomStateForTest(25600) == 1, "the fight shuts every door");
  EXPECT(br::BarNow(&bar) && bar.frac == 1.0f && !std::strcmp(bar.label, "The last"), "its bar, past the 256th row: %s",
         bar.label ? bar.label : "none");
  for (size_t i = 0; i < hs.size(); i++)
    if ((i / 2) % 2 == 0 && i + 4 < hs.size()) w.Kill(hs[i]);
  Tick(w);
  EXPECT(br::RoomStateForTest(25600) == 1 && br::BarNow(&bar) && bar.frac < 0.01f, "2 of 300 left: the fight goes on");
  for (size_t i = 0; i < hs.size(); i++)
    if ((i / 2) % 2 == 0) w.Kill(hs[i]);
  Clear();
  Tick(w);
  EXPECT(br::RoomStateForTest(25600) == 2 && br::RoomStateForTest(25601) == 0 && g_sends.size() == kN && g_sends[0].on,
         "every one beaten: that room's doors open, the other room untouched");
  br::ResetForTest();
}

// ---- the parser
void Parser() {
  char why[200];
  auto ok = [&](const char* t) { return br::ParseForTest(t, why, sizeof why); };
  EXPECT(!ok("kinds 2\nroom s 1 clear -\n"), "header kinds 1 only");
  EXPECT(!ok("kinds 1\n"), "no room rows: refused");
  EXPECT(ok("kinds 1\nroom s 1 clear -\n"), "a room row alone (no doors): %s", why);
  EXPECT(ok("kinds 1\r\nroom:n s 1 none cam\r\nroom:h s 1 chest cam,bar\r\n"), "CRLF, :n and :h of one room: %s", why);
  EXPECT(ok("kinds 1\nroom s 1 clear -\nroom:h s 1 none -\n") && br::RoomStateForTest(0) == 0 && br::RoomStateForTest(1) == -1, "two rows of one room for one difficulty");
  EXPECT(!ok("kinds 1\nroom s 1 win -\n"), "end clear|none|chest");
  EXPECT(!ok("kinds 1\nroom s 1 clear cam,zoom\n"), "flags cam,bar or -");
  EXPECT(!ok("kinds 1\nroom s 256 clear -\n"), "room 0-255");
  EXPECT(!ok("kinds 1\nroom s 1 clear - extra\n"), "a room row with more fields");
  EXPECT(ok("kinds 1\ndoor:n s 1 1 2 bossDoor\nroom s 1 clear -\n") && br::RoomStateForTest(0) == 0 && br::RoomStateForTest(1) == -1, "only room rows take a difficulty");
  EXPECT(ok("kinds 1\nroom s 1 clear -\ndoor s 1 131072 2 bossDoor\n") && br::RoomStateForTest(0) == 0 && br::RoomStateForTest(1) == -1, "x 0-131071");
  EXPECT(ok("kinds 1\nroom s 1 clear -\ndoor s 2 1 2 bossDoor\nbind s 3 1 2 skel\nlabel s 4 key\n"),
         "rows of a room with no room row are left out, the file stays on: %s", why);
  EXPECT(ok("kinds 1\nroom s 1 clear bar\nlabel s 1 \"Skeleton King\"\n"), "a quoted label: %s", why);
  EXPECT(ok("kinds 1\nroom s 1 clear bar\nlabel s 1 two words\n") && br::RoomStateForTest(0) == 0, "left out alone: an unquoted label is one text key");
  EXPECT(ok("kinds 1\nroom s 1 clear -\nwall s 1 1 2 eraseWall\n") && br::RoomStateForTest(0) == 0, "left out alone: an unknown row");
  EXPECT(ok("kinds 1\nroom s 1 clear -\nbind s 1 1 2 a_name_of_17_chars\n") && br::RoomStateForTest(0) == 0, "left out alone: an enemy name is at most 16");
}

// ---- a fight: doors, bound enemies, the end
void Fight() {
  World w;
  char why[200];
  // stage99_00: room 2 a boss room (clear); room 3 (chest) shares the door at (600, 40) with room 2
  EXPECT(br::ParseForTest("kinds 1\n"
                          "room stage99_00 2 clear cam,bar\n"
                          "door stage99_00 2 300 40 bossDoor\n"
                          "door stage99_00 2 600 40 shutterV\n"
                          "room stage99_00 3 chest -\n"
                          "door stage99_00 3 600 40 shutterV\n"
                          "bind stage99_00 3 1000 80 bat\n"
                          "door stage99_00 1 10 10 enemySwitch\n",
                          why, sizeof why),
         "the table: %s", why);
  br::StageEnter();
  Clear();
  u32 hd1, hd2, hsw;
  w.Door(kBossDoorVt, "bossDoor", 300, 40, &hd1);
  w.Door(kShutterVVt, "+shutterV", 600, 40, &hd2);   // (a linked gimmick's '+')
  w.Door(kSwitchVt, "enemySwitch", 10, 10, &hsw);    // (no door row of room 1 matches a room row: left out at parse)
  u32 hx;
  w.Door(kBossDoorVt, "bossDoor", 301, 40, &hx);     // (no row at this spot)
  // the stage's start: every recorded door gets "on" once (open before the fight)
  Tick(w);
  EXPECT(g_sends.size() == 2 && g_sends[0].handle == hd1 && g_sends[0].on && g_sends[1].handle == hd2 && g_sends[1].on,
         "the start opens the two doors once (%zu sends)", g_sends.size());
  Clear();
  Tick(w);
  EXPECT(g_sends.empty(), "no message again while nothing changes");
  // a player in room 2 with no bound enemy: nothing to fight
  const u32 p = w.Player(0, 400.0f, 64.0f);
  Tick(w);
  EXPECT(br::RoomStateForTest(0) == 0 && g_events.empty() && g_sends.empty(), "no bound enemy: the room stays idle");
  // the boss row's enemy spawns in room 2 (the boss rules' row: boss stage99_00 640 80 skel -> spawn 320, 80)
  w.Move(p, 100.0f);   // (the player back in room 1)
  u32 hboss;
  const u32 boss = w.Enemy("skel", 320, 80, 450.0f, 80.0f, &hboss);
  u32 hbat;
  EXPECT(br::BindsEnemy(w.b(), w.NameAt("bat"), 500, 80) && !br::BindsEnemy(w.b(), w.NameAt("bat"), 501, 80) &&
             !br::BindsEnemy(w.b(), w.NameAt("rat"), 500, 80) && !br::BindsEnemy(w.b(), 0, 500, 80),
         "the bind row's placement is known before it spawns");
  w.Enemy("bat", 500, 80, 900.0f, 80.0f, &hbat);   // (bind row: 1000 >> 1 = 500; bound to room 3 by its row)
  u32 hother;
  w.Enemy("zombie", 77, 80, 450.0f, 80.0f, &hother);   // (no row: not bound)
  Tick(w);
  EXPECT(br::RoomStateForTest(0) == 0 && g_sends.empty(), "the player in room 1: idle");
  // the player walks into room 2: the fight
  w.Move(p, 420.0f);
  Tick(w);
  EXPECT(br::RoomStateForTest(0) == 1, "room 2 fights (state %d)", br::RoomStateForTest(0));
  EXPECT(g_events.size() == 1 && g_events[0].room == 2 && !g_events[0].done, "boss_room(2, fight)");
  EXPECT(g_sends.size() == 2 && !g_sends[0].on && !g_sends[1].on, "both doors of room 2 shut (%zu)", g_sends.size());
  Clear();
  Tick(w);
  EXPECT(g_sends.empty() && g_events.empty(), "the fight goes on: nothing again");
  // the other enemy and a not-yet-dying boss: the fight goes on
  w.Kill(hother);
  Tick(w);
  EXPECT(br::RoomStateForTest(0) == 1, "an unbound enemy's death changes nothing");
  // the boss dies (+466): done, doors open, the clear asked once
  w.m.W8(boss + 466, 1);
  Tick(w);
  EXPECT(br::RoomStateForTest(0) == 2, "room 2 done");
  EXPECT(g_events.size() == 1 && g_events[0].done, "boss_room(2, done)");
  EXPECT(g_sends.size() == 2 && g_sends[0].on && g_sends[1].on, "the doors open");
  EXPECT(g_clears == 1 && g_chests == 0, "end clear: the clear request, no chest");
  Clear();
  w.Kill(hboss);
  Tick(w);
  EXPECT(g_sends.empty() && g_events.empty() && g_clears == 0, "done stays done");
  // room 3 (chest): its shared shutter shuts again for room 3's fight; the bind row's enemy gone without dying ends it
  w.Move(p, 800.0f);
  Tick(w);
  EXPECT(br::RoomStateForTest(1) == 1 && g_sends.size() == 1 && g_sends[0].handle == hd2 && !g_sends[0].on,
         "room 3 fights: its shutter shuts (%zu sends)", g_sends.size());
  Clear();
  w.Kill(hbat);   // (a bind row: gone counts as beaten)
  Tick(w);
  EXPECT(br::RoomStateForTest(1) == 2 && g_chests == 1 && g_clears == 0, "room 3 done: the boss chest");
  EXPECT(g_sends.size() == 1 && g_sends[0].on, "its shutter opens");
  Clear();
  // a new stage run: rooms idle, the doors sent "on" again, the bound enemies dropped
  br::StageEnter();
  Tick(w);
  EXPECT(br::RoomStateForTest(0) == 0 && br::RoomStateForTest(1) == 0, "the stage enter: every room idle");
  EXPECT(g_sends.size() == 2, "the doors opened again (%zu)", g_sends.size());
  Clear();
  Tick(w);
  EXPECT(br::RoomStateForTest(1) == 0 && g_events.empty(), "no bound enemy recorded this run: no fight");
}

// a boss gone without dying keeps the fight; a send that fails is retried; Survival does nothing; difficulty rows
void Edges() {
  World w;
  char why[200];
  EXPECT(br::ParseForTest("kinds 1\nroom:h stage99_00 2 none -\ndoor stage99_00 2 300 40 bossDoor\n", why, sizeof why),
         "the table: %s", why);
  br::StageEnter();
  Clear();
  u32 hd;
  w.Door(kBossDoorVt, "bossDoor", 300, 40, &hd);
  w.Player(0, 420.0f, 64.0f);
  u32 hboss;
  w.Enemy("skel", 320, 80, 450.0f, 80.0f, &hboss);
  // Normal: the :h row is not this difficulty: nothing at all (its door gets nothing either)
  Tick(w);
  EXPECT(br::RoomStateForTest(0) == 0, "a :h room on Normal stays idle");
  EXPECT(g_sends.size() == 1 && g_sends[0].on, "its door still opens at the start (%zu)", g_sends.size());
  Clear();
  w.m.W8(0x82933588 + 4036, 1);   // Hard
  g_send_ok = false;
  Tick(w);
  EXPECT(br::RoomStateForTest(0) == 1 && g_sends.empty(), "Hard: the fight; the shut message fails");
  g_send_ok = true;
  Tick(w);
  EXPECT(g_sends.size() == 1 && !g_sends[0].on, "the shut message retried the next frame");
  Clear();
  w.Kill(hboss);   // (a boss row gone without dying: not beaten)
  Tick(w);
  EXPECT(br::RoomStateForTest(0) == 1 && g_sends.empty() && g_events.empty(), "a boss gone without dying: still fighting");
  // nothing of the fight is left: the room opens again after a while, with no end and no done event
  for (int i = 0; i < 400 && br::RoomStateForTest(0) == 1; i++) Tick(w);
  EXPECT(br::RoomStateForTest(0) == 0 && g_events.empty() && g_clears == 0 && g_chests == 0, "the fight breaks off");
  EXPECT(g_sends.size() == 1 && g_sends[0].on, "the door opens again (%zu)", g_sends.size());
  Clear();
  w.Enemy("skel", 320, 80, 450.0f, 80.0f, &hboss);   // (a respawn at its placement: the fight starts again)
  Tick(w);
  EXPECT(br::RoomStateForTest(0) == 1 && g_sends.size() == 1 && !g_sends[0].on, "a respawned boss: the fight again");
  // Survival: nothing ticks, nothing is recorded
  w.m.W32(0x82933588 + 0xFB8, 2);
  br::StageEnter();
  Clear();
  Tick(w);
  EXPECT(g_sends.empty() && g_events.empty(), "Survival: nothing");
  w.m.W32(0x82933588 + 0xFB8, 0);
  w.m.W8(0x82933588 + 4036, 0);
}

// the camera lock: the rect of the local player's fighting cam room, the clamp of the scroll setter's port
void Camera() {
  World w;
  char why[200];
  EXPECT(std::abs(br::ClampAxis(100, 320, 640, 0, 960, 160, 1) - 320) < 1e-9, "left of the room: its left edge");
  EXPECT(std::abs(br::ClampAxis(600, 320, 640, 0, 960, 160, 1) - 480) < 1e-9, "right: the room's right edge - view");
  EXPECT(std::abs(br::ClampAxis(400, 320, 640, 0, 960, 160, 1) - 400) < 1e-9, "inside: unchanged");
  EXPECT(std::abs(br::ClampAxis(100, 320, 640, 0, 960, 160, 2) - 640) < 1e-9, "zoom 2: the edges x zoom");
  EXPECT(std::abs(br::ClampAxis(500, 320, 640, 0, 960, 400, 1) - 280) < 1e-9, "a room narrower than the view centres");
  EXPECT(std::abs(br::ClampAxis(500, 0, 160, 0, 960, 400, 1) - 0) < 1e-9, "a centred room at the stage's edge: the min");
  EXPECT(std::abs(br::ClampAxis(900, 800, 960, 0, 960, 400, 1) - 560) < 1e-9, "... and the stage's max");
  EXPECT(br::ClampAxis(0, 0, 160, 0, 960, 1440, 1) == -240 && br::ClampAxis(-240, 0, 960, 0, 960, 1440, 1) == -240,
         "a stage smaller than the view: centred, whatever the scroll was");
  EXPECT(br::ParseForTest("kinds 1\nroom stage99_00 2 none cam\nroom stage99_00 3 none -\n", why, sizeof why),
         "the table: %s", why);
  w.m.Map(0x50000000, 0x1000);
  w.m.Map(0x8291C000, 0x1000);
  w.m.Map(0x82931000, 0x1000);
  w.m.W32(0x8291D9B8, 0x50000000);   // the renderer: zoom 1
  w.F(0x50000000 + 664, 1.0f);
  w.m.W32(0x8291CFB8, 160);   // the back buffer 160 x 90
  w.m.W32(0x8291CFAC, 90);
  w.F(0x82931AC0, 0.0f);
  br::StageEnter();
  Clear();
  const u32 p = w.Player(0, 420.0f, 64.0f);
  w.m.W32(p + 0x930, 1);   // (this machine's player)
  u32 hboss;
  const u32 boss = w.Enemy("skel", 320, 80, 450.0f, 80.0f, &hboss);   // (the boss rules' row: bound to room 2)
  int r[4];
  double x = 100, y = 100;
  br::ClampScroll(w.b(), x, y);
  EXPECT(!br::CamRectForTest(r) && x == 100 && y == 100, "before the fight: the scroll as the game made it");
  Tick(w);
  EXPECT(br::RoomStateForTest(0) == 1, "room 2 fights");
  EXPECT(br::CamRectForTest(r) && r[0] == 20 && r[1] == 0 && r[2] == 40 && r[3] == 10, "the rect: cells 20-39 x 0-9");
  br::ClampScroll(w.b(), x, y);
  EXPECT(std::abs(x - 320) < 1e-6 && std::abs(y - 70) < 1e-6, "the scroll held in room 2 (%f, %f)", x, y);
  x = 400, y = 30;
  br::ClampScroll(w.b(), x, y);
  EXPECT(std::abs(x - 400) < 1e-6 && std::abs(y - 30) < 1e-6, "inside the room: unchanged");
  w.F(0x50000000 + 664, 2.0f);
  x = 100;
  br::ClampScroll(w.b(), x, y);
  EXPECT(std::abs(x - 640) < 1e-6, "zoom 2: the room's edge x 2 (%f)", x);
  w.F(0x50000000 + 664, 1.0f);
  // a remote player in the room only: the camera is this machine's
  w.m.W32(p + 0x930, 0);
  Tick(w);
  EXPECT(!br::CamRectForTest(r), "no local player in the room: not held");
  w.m.W32(p + 0x930, 1);
  Tick(w);
  EXPECT(br::CamRectForTest(r), "held again");
  // another map (a new stage) before the stage enter: the scroll as the game made it
  w.m.W32(0x40015000 + 0x10, 0x40015180);
  x = 100;
  br::ClampScroll(w.b(), x, y);
  EXPECT(x == 100, "another map: not held");
  w.m.W32(0x40015000 + 0x10, 0x40015100);
  // the boss dies: done, released
  w.m.W8(boss + 466, 1);
  Tick(w);
  EXPECT(br::RoomStateForTest(0) == 2 && !br::CamRectForTest(r), "done: released");
  x = 100;
  br::ClampScroll(w.b(), x, y);
  EXPECT(x == 100, "after the fight: the scroll as the game made it");
  br::StageEnter();
  EXPECT(!br::CamRectForTest(r), "the stage enter: none");
}

// Survival: a hold row holds the view on its room, with no enemy and no fight; without one the camera is the game's
void SurvivalHold() {
  World w;
  char why[200];
  w.m.Map(0x50000000, 0x1000);
  w.m.Map(0x8291C000, 0x1000);
  w.m.Map(0x82931000, 0x1000);
  w.m.W32(0x8291D9B8, 0x50000000);   // the renderer: zoom 1
  w.F(0x50000000 + 664, 1.0f);
  w.m.W32(0x8291CFB8, 160);   // the back buffer 160 x 90
  w.m.W32(0x8291CFAC, 90);
  w.F(0x82931AC0, 0.0f);
  const u32 kMode = 0x82933588 + 0xFB8;
  int r[4];
  double x = 100, y = 100;
  // the same table without and with the row (and one with only a bad one), a cam room with a live enemy in it
  const char* room = "kinds 1\nroom stage99_00 2 clear cam,bar\nbind stage99_00 2 700 80 bone\n";
  u32 h;
  for (int with = 0; with < 3; with++) {
    const std::string text = std::string(room) + (with == 1 ? "hold stage99_00 2\n" : with == 2 ? "hold stage99_00 3\n" : "");
    EXPECT(br::ParseForTest(text, why, sizeof why), "the table: %s", why);
    br::StageEnter();
    Clear();
    for (int k = 0; k < 6; k++) w.m.W32(w.seats + 4 * k, 0);
    const u32 p = w.Player(0, 420.0f, 64.0f);
    w.m.W32(p + 0x930, 1);
    w.m.W32(kMode, 2);
    w.Enemy("bone", 350, 80, 500.0f, 80.0f, &h);
    Tick(w);
    EXPECT(br::CamRectForTest(r) == (with == 1), "Survival, table %d: held or not", with);
    x = 100, y = 100;
    br::ClampScroll(w.b(), x, y);
    if (with != 1) {
      EXPECT(x == 100 && y == 100, "table %d: the scroll as the game made it", with);
    } else {
      EXPECT(r[0] == 20 && r[1] == 0 && r[2] == 40 && r[3] == 10, "the rect: cells 20-39 x 0-9");
      EXPECT(std::abs(x - 320) < 1e-6 && std::abs(y - 70) < 1e-6, "held in room 2 (%f, %f)", x, y);
      // six players spread over the hall: this machine's own decides, wherever the others are; the view is the same
      u32 other[5];
      for (int k = 1; k < 6; k++) other[k - 1] = w.Player(k, k % 2 ? 60.0f * k : 330.0f + 40 * k, 20.0f + 20 * k);
      for (float at : {321.0f, 400.0f, 500.0f, 639.0f}) {
        w.Move(p, at);
        Tick(w);
        x = at - 80, y = 0;
        br::ClampScroll(w.b(), x, y);
        EXPECT(br::CamRectForTest(r) && r[0] == 20 && x >= 320 && x <= 480, "own player at %f: held (%f)", at, x);
      }
      // the other screen shapes and zooms: a view wider or taller than the room is centred on it, and never jumps
      for (int shape = 0; shape < 4; shape++) {
        const int vw[] = {420, 640, 160, 960}, vh[] = {90, 90, 200, 160};
        w.m.W32(0x8291CFB8, vw[shape]), w.m.W32(0x8291CFAC, vh[shape]);
        double first = 0;
        for (float at : {321.0f, 639.0f}) {
          x = at - vw[shape] / 2, y = 0;
          br::ClampScroll(w.b(), x, y);
          if (vw[shape] >= 320) EXPECT(at == 321.0f || std::abs(x - first) < 1e-6, "shape %d: one view (%f)", shape, x);
          first = x;
        }
      }
      w.m.W32(0x8291CFB8, 160), w.m.W32(0x8291CFAC, 90);
      // he leaves the room: the game's camera; back: held
      w.Move(p, 100.0f);
      Tick(w);
      EXPECT(!br::CamRectForTest(r), "outside the room: not held");
      w.Move(p, 420.0f);
      Tick(w);
      EXPECT(br::CamRectForTest(r), "back in it: held");
      // another machine's player alone in the room holds nothing here
      w.m.W32(p + 0x930, 0);
      Tick(w);
      EXPECT(!br::CamRectForTest(r), "no player of this machine: not held");
      w.m.W32(p + 0x930, 1);
      Tick(w);
      br::StageLeave();
      EXPECT(!br::CamRectForTest(r), "the stage leave: released");
    }
    EXPECT(g_sends.empty() && g_events.empty() && !g_clears && br::RoomStateForTest(0) == 0 && br::BarForTest() < 0,
           "table %d: no door, no fight, no end, no bar in Survival", with);
    // co-op with the same table: the fight holds the view as ever, hold row or not
    w.m.W32(kMode, 0);
    br::StageEnter();
    Clear();
    Tick(w);
    EXPECT(!br::CamRectForTest(r) && br::RoomStateForTest(0) == 0, "co-op, table %d: no enemy bound yet: not held", with);
    w.Enemy("bone", 350, 80, 500.0f, 80.0f, &h);
    Tick(w);
    EXPECT(br::CamRectForTest(r) && br::RoomStateForTest(0) == 1, "co-op, table %d: the fight holds it", with);
  }
  EXPECT(br::ParseForTest("kinds 1\nroom:n stage99_00 2 none -\nhold stage99_00 2\n", why, sizeof why), "a room of Normal only: %s", why);
  EXPECT(br::ParseForTest("kinds 1\nhold stage99_00 2 x\nroom stage99_00 2 none -\n", why, sizeof why), "a bad hold row alone is left out");
  w.m.W32(kMode, 2);
  br::StageEnter();
  Tick(w);
  EXPECT(!br::CamRectForTest(r), "... and holds nothing");
  // one room, a row a difficulty: the hold is the row's it names, both without a word
  const u32 seat = w.m.R32(w.seats), own = w.m.R32(w.table + ((seat & 0xFFFF) << 4) + 4);
  w.m.W32(own + 0x930, 1), w.Move(own, 420.0f);
  for (int which = 0; which < 3; which++) {
    const char* hold[] = {"hold:n", "hold:h", "hold"};
    EXPECT(br::ParseForTest(std::string("kinds 1\nroom:n stage99_00 2 none -\nroom:h stage99_00 2 none -\n") + hold[which] + " stage99_00 2\n", why, sizeof why), "%s", why);
    for (int hard = 0; hard < 2; hard++) {
      w.m.W8(0x82933588 + 4036, static_cast<u8>(hard));
      br::StageEnter();
      Tick(w);
      EXPECT(br::CamRectForTest(r) == (which == 2 || which == hard), "%s, %s: held or not", hold[which], hard ? "Hard" : "Normal");
    }
  }
  w.m.W8(0x82933588 + 4036, 0);
  w.m.W32(kMode, 0);
}

// a boss room of a Bone Pillar and of Dracula: the pillar's controller says "gone" at +62504 only; Dracula's HP is his forms'
void Controllers() {
  World w;
  char why[200];
  w.m.Map(0x52000000, 0x20000), w.m.Map(0x52100000, 0x20000);
  EXPECT(br::ParseForTest("kinds 1\nroom stage99_00 2 none bar\nbind stage99_00 2 700 80 bone\n", why, sizeof why), "%s", why);
  br::StageEnter();
  Clear();
  const u32 p = w.Player(0, 420.0f, 64.0f);
  w.m.W32(p + 0x930, 1);
  u32 hs, hf[3], h;
  const u32 small = w.Enemy("bone", 350, 80, 500.0f, 80.0f, &hs);
  // (the class is a big object: the bound handle's table entry points at a roomier one)
  auto big = [&](u32 at, u32 vt) {
    w.m.W32(at, vt), w.m.W32(at + 4, hs);
    w.F(at + 0x98, 500.0f), w.F(at + 0x9C, 500.0f);
    const u32 table = w.m.R32(w.m.R32(0x8291D9F0) + 0xAC);
    w.m.W32(table + ((hs & 0xFFFF) << 4) + 4, at);
  };
  (void)small;
  big(0x52000000, 0x821E1AE8);
  for (int i = 0; i < 3; i++) {
    const u32 f = w.Enemy("form", 10, 10, 500.0f, 80.0f, &hf[i]);
    w.F(f + 0x98, 100.0f), w.F(f + 0x9C, 100.0f);
    w.m.W32(0x52000000 + 0xF3B8 + 4 * i, hf[i]);
    if (!i) h = f;
  }
  Tick(w);
  EXPECT(br::BarForTest() == 1.0f, "Dracula: full (%f)", br::BarForTest());
  w.F(h + 0x98, 40.0f);
  Tick(w);
  EXPECT(std::abs(br::BarForTest() - 0.8f) < 1e-6, "his first form at 40 of 100 (%f)", br::BarForTest());
  br::StageEnter();
  Clear();
  w.Enemy("bone", 350, 80, 500.0f, 80.0f, &hs);
  big(0x52100000, 0x821E4450);
  Tick(w);
  EXPECT(br::RoomStateForTest(0) == 1, "the pillar: the fight");
  w.m.W8(0x52100000 + 62504, 1);
  Tick(w);
  EXPECT(br::RoomStateForTest(0) == 2, "its last skull gone: the fight ends");
  br::StageLeave();
}

// the HP bar (T-recomp-fork-bossroom-bar): the live bound enemies' HP over their max at the fight start
void HpBar() {
  World w;
  char why[200];
  EXPECT(br::BarFrac(50, 100) == 0.5f && br::BarFrac(0, 100) == 0 && br::BarFrac(150, 100) == 1.0f &&
             br::BarFrac(10, 0) == 0 && br::BarFrac(-5, 100) == 0,
         "BarFrac");
  EXPECT(br::ParseForTest("kinds 1\nroom stage99_00 2 none bar\nlabel stage99_00 2 \"Big Skel\"\n"
                          "bind stage99_00 2 700 80 bone\n",
                          why, sizeof why),
         "the table: %s", why);
  EXPECT(br::AnyBar(), "a bar row: the layer boots for it");
  br::StageEnter();
  Clear();
  const u32 p = w.Player(0, 100.0f, 64.0f);   // (room 1)
  w.m.W32(p + 0x930, 1);
  u32 hboss, hbone;
  const u32 boss = w.Enemy("skel", 320, 80, 450.0f, 80.0f, &hboss);   // (the boss row, room 2)
  const u32 bone = w.Enemy("bone", 350, 80, 500.0f, 80.0f, &hbone);   // (the bind row: 700 >> 1)
  w.F(boss + 0x98, 300.0f), w.F(boss + 0x9C, 300.0f);
  w.F(bone + 0x98, 100.0f), w.F(bone + 0x9C, 100.0f);
  Tick(w);
  EXPECT(br::BarForTest() < 0, "before the fight: no bar");
  w.Move(p, 420.0f);
  Tick(w);
  EXPECT(br::RoomStateForTest(0) == 1 && br::BarForTest() == 1.0f, "the fight: full (%f)", br::BarForTest());
  br::Bar b{};
  EXPECT(br::BarNow(&b) && !std::strcmp(b.label, "Big Skel") && b.literal, "the label: quoted text");
  w.F(boss + 0x98, 100.0f);
  Tick(w);
  EXPECT(std::abs(br::BarForTest() - 0.5f) < 1e-6, "200 of 400 (%f)", br::BarForTest());
  w.m.W8(bone + 466, 1);   // (the bound bone dies: its HP no longer counts, the full stays)
  Tick(w);
  EXPECT(std::abs(br::BarForTest() - 0.25f) < 1e-6, "100 of 400 (%f)", br::BarForTest());
  w.m.W32(p + 0x930, 0);
  Tick(w);
  EXPECT(br::BarForTest() < 0, "no local player in the room: hidden");
  w.m.W32(p + 0x930, 1);
  Tick(w);
  EXPECT(br::BarForTest() > 0, "shown again");
  br::StageLeave();   // (a quit mid-fight: StageTick stops; the bar must not stay over the menus)
  int r[4];
  EXPECT(br::BarForTest() < 0 && !br::CamRectForTest(r), "the stage leave: no bar, no camera rect");
  Tick(w);
  EXPECT(br::BarForTest() > 0, "the fight's stage again (no enter): shown");
  w.m.W32(0x82933588 + 0xFB8, 2);   // (Survival: no boss rooms)
  Tick(w);
  EXPECT(br::BarForTest() < 0, "Survival: none");
  w.m.W32(0x82933588 + 0xFB8, 0);
  w.F(boss + 0x98, -20.0f);   // (HP below 0 counts as 0)
  Tick(w);
  EXPECT(br::BarForTest() == 0.0f, "empty");
  w.m.W8(boss + 466, 1);
  Tick(w);
  EXPECT(br::RoomStateForTest(0) == 2 && br::BarForTest() < 0, "done: hidden");
  br::StageEnter();
  EXPECT(br::BarForTest() < 0, "the stage enter: none");
  EXPECT(br::ParseForTest("kinds 1\nroom stage99_00 2 none bar\nlabel stage99_00 2 boss_name\n", why, sizeof why) &&
             br::AnyBar(),
         "a text key label");
  EXPECT(br::ParseForTest("kinds 1\nroom stage99_00 2 none cam\n", why, sizeof why) && !br::AnyBar(), "no bar row");
}

void PutKind(const std::wstring& dir, const wchar_t* f, const char* text) {
  HANDLE h = CreateFileW((dir + L"\\kinds\\" + f).c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, 0, nullptr);
  DWORD n = 0;
  WriteFile(h, text, static_cast<DWORD>(std::strlen(text)), &n, nullptr);
  CloseHandle(h);
}

}  // namespace

int main() {
  // the boss rules (a boss row in room 2) and the boss rooms' kind files under %TEMP%, then the modules' boot
  wchar_t tmp[MAX_PATH];
  GetTempPathW(MAX_PATH, tmp);
  const std::wstring dir = std::wstring(tmp) + L"hod_test_bossroom_" + std::to_wstring(GetCurrentProcessId());
  CreateDirectoryW(dir.c_str(), nullptr);
  CreateDirectoryW((dir + L"\\kinds").c_str(), nullptr);
  PutKind(dir, L"boss_rules.txt", "kinds 1\nboss stage99_00 640 80 skel\n");
  PutKind(dir, L"boss_rooms.txt", "kinds 1\nroom stage99_00 2 clear -\n");
  SetEnvironmentVariableW(L"HOD_FEATURE_DATA", dir.c_str());
  SetEnvironmentVariableA("HOD_FEATURES", "boss-rules, boss-rooms");
  hod::levelrules::Boot();
  EXPECT(hod::levelrules::BossRulesOn(), "the boss rules on");
  br::Boot();
  EXPECT(br::On(), "the boss rooms on from boss_rooms.txt");
  Parser();
  Fight();
  Edges();
  IdleDeath();
  Camera();
  SurvivalHold();
  HpBar();
  Controllers();
  br::ResetForTest();
  EXPECT(!br::On(), "reset: off");
  DeleteFileW((dir + L"\\kinds\\boss_rules.txt").c_str());
  DeleteFileW((dir + L"\\kinds\\boss_rooms.txt").c_str());
  RemoveDirectoryW((dir + L"\\kinds").c_str());
  RemoveDirectoryW(dir.c_str());
  Many();
  if (g_fail) {
    std::printf("test_bossroom: %d FAILED\n", g_fail);
    return 1;
  }
  std::printf("test_bossroom: all passed\n");
  return 0;
}
