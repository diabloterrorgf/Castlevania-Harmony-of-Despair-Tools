// openhod: patrol paths (engine kind enemy_paths), the pure part: the kind file's parser, the class table and the step
// / advance / hop rules. No guest calls and no rex headers, so src/hod/tests/test_paths.cpp drives them directly.
// The rules and the file format are the HoD proxy's (tools/hodproxy/enemypaths.h; its synced copy in
// src/hod/behaviour/proxy/hodproxy/enemypaths.h), carried over unchanged: one level plays the same on both. paths.cpp
// holds the game side (the spawn's binding, the integrate's velocity, the class's own calls).
//
// File ("kinds 1"):
//   path <stage> <x> <y> <name> <id>            the placement (x, y as the stage file's enemy record holds them, as
//   path:n / path:h ...                         boss_rules.txt) walks path <id>; :n / :h one difficulty only
//   pts <stage> <id> <mode> <speed> <pause> <resume> x y x y ...
//                                               path <id> of that stage: mode 0 loop, 1 there and back, 2 once (then
//                                               it stands); speed px/s (1-480); pause at each point in 60ths of a
//                                               second (0-600; timed by the game's dt); resume 1: back on the path
//                                               when the class is idle again; 2 points or more, pixel coordinates
//   drop <stage> <paths> <placements>           the Mod Loader left that stage out: logged
// No count is fixed. A bad row is left out alone (a bad pts row: that path and the placements on it), named in the log.
#pragma once

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <unordered_map>
#include <vector>

#include "kindrows.h"
#include "lr_mem.h"

namespace hod::levelrules::paths {

constexpr uint32_t kStageList = 0x8291D9C8;
constexpr uint32_t kDifficulty = 0x82933588 + 4036;  // (GameData: 0 Normal, 1 Hard)
constexpr uint32_t kEntityManager = 0x8291D9F0;      // (gamecore.h kEntityManager)
constexpr uint32_t kFnFaceTo = 0x82242A88;           // (obj, &point): the face helper (turns +260's first sprite)
constexpr uint32_t kFnSetAnim = 0x8225CEC0;          // (sprite, anim, loop, force, r7, f1 start time)
constexpr uint32_t kFnSpriteFlipLeaf = 0x8225C258;   // (a sprite vtable's vt+0x70 the face helper calls)
// (the timers count seconds of the game's own frame time, the dt (f1) the integrate 0x82241F10 moves the enemy by:
// two machines at different frame rates keep the same pauses. The pause file field stays in 60ths of a second)
constexpr float kStuckSecs = 2.f;        // (2 s without 1 px of progress: on to the next point)
constexpr float kFrameDt = 1.f / 60.f;   // (a record's dt before its first integrate)
constexpr float kLoseSecs = 3.f;         // (3 s without its sight test seeing the player: lost)
constexpr float kHopRest = 0.1f;         // (s: the DLC hoppers' own rest between two hops)
constexpr int kHopTries = 3;             // (hops in a row with no progress, or refused for lack of room)
constexpr uint32_t kStandIn = 0x821E1960;  // (every DLC enemy's exe object: vt+116 is the integrate 0x82241F10 too)
constexpr uint32_t kDllObj = 62424;        // (the stand-in's module object)
constexpr uint32_t kDllState = 17600;      // (every decoded module's state field)

// The classes a path may move (the proxy's kClasses, field for field: see enemypaths.h for each field's reading)
struct Class {
  const char* name;
  uint32_t vtable, state_off, idle;
  bool flyer;
  int16_t walk_anim, stand_anim;
  bool face;
  bool dll = false, part_turn = false;
  uint8_t flip_l = 0, flip_r = 2;
  uint16_t side_off = 0, gate_off = 0;
  bool rest_vy = false;
  uint16_t flag_off = 0;
  uint32_t fn_idle = 0;
  bool no_resume = false;
  uint8_t flips_a = 0;
  uint16_t xs_off = 0;
  uint32_t hop_state = 0;
  uint16_t step_off = 0;
  uint32_t fn_room = 0, fn_sight = 0;
  // (DLC enemies; HoD Tools docs/research/ENEMY_PATROL_PATHS.md §10)
  uint16_t aware_off = 0;    // its module's "has seen someone" byte: not idle while it is set, whatever its state says
  int8_t probe_x = 0, probe_y = 0;  // the floor probe its own turn sets: x beside it on the side it faces, y below (0, 0: none)
  bool own_walk = false;     // it walks and turns by itself while idle: what its think does to that is put right after it
  bool keep_pic = false;     // its think plays pictures of its own while idle: the path's again after each
  bool home = false;         // its home room (+543) is the one it is in, while a path leads it
  uint16_t start_off = 0;    // ... and the x of its own starting point (f32) where it is
  uint16_t heights_off = 0;  // ... and its two flying heights (f32 each)
  bool ground = false;       // its module leaves the game's gravity (+553) off: on while a path leads it (steps down)
  uint16_t alt_off = 0;      // while this byte of its module is 0: other pictures
  int16_t alt_walk = -1, alt_stand = -1;
  uint16_t start_y_off = 0;  // and the y of its starting point (f32), as start_off
  // A DLC enemy that only hops (hop_state, step_off in its module): the state its hop lands in, the byte of a hit it took, a byte
  // that says "no turn of your own at the next hop" and one that asks for another move after the landing (0: none)
  uint8_t land_state = 0;
  uint8_t hop_px = 0;              // (how far its own hop goes, the frames in which it begins and its landing is noticed included)
  uint16_t hit_off = 0, keep_off = 0, after_off = 0;
  int16_t hop_vx = 0, hop_vy = 0;  // its hop begun by us, as its own code does but without its turn to the player: its speed,
  int8_t hop_anim = -1;            // and picture; its own pull instead of the game's gravity (0, 0, -1: its own code begins it)
  // (base-game walkers)
  uint8_t fall_state = 0;    // a fall is a state of its own that ends in its idle one: no wake (0: none)
  uint16_t walk_side = 0;    // which way its own walk goes (f32, 1 right, -1 left): the path's, after each think (0: none)
  bool part_s178 = false;    // its turn also sets part 0's +104 (u16, the cell its boxes were made for) to -1: made anew
};
constexpr Class DllWalker(const char* name, uint32_t idle, int16_t walk, int16_t stand, uint16_t side, int8_t probe_x,
                          int8_t probe_y, bool own_walk = false) {
  Class c{name, kStandIn, kDllState, idle, false, walk, stand, false, true, true, 0, 2, side};
  c.probe_x = probe_x, c.probe_y = probe_y, c.own_walk = own_walk;
  return c;
}
constexpr Class DllFlyer(const char* name, uint32_t idle, int16_t walk, int16_t stand, uint16_t side, bool own_walk = false) {
  Class c = DllWalker(name, idle, walk, stand, side, 0, 0, own_walk);
  c.flyer = true;
  return c;
}
constexpr Class Aware(Class c, uint16_t at) { return c.aware_off = at, c; }
constexpr Class Home(Class c, uint16_t start = 0) { return c.home = true, c.start_off = start, c; }
constexpr Class Ground(Class c) { return c.ground = true, c; }
constexpr Class KeepPic(Class c) { return c.keep_pic = true, c; }
constexpr Class Gate(Class c, uint16_t at) { return c.gate_off = at, c; }
constexpr Class Alt(Class c, uint16_t at, int16_t walk, int16_t stand) { return c.alt_off = at, c.alt_walk = walk, c.alt_stand = stand, c; }
constexpr Class Heights(Class c, uint16_t at) { return c.heights_off = at, c; }
constexpr Class StartY(Class c, uint16_t at) { return c.start_y_off = at, c; }
constexpr Class DllHopper(const char* name, uint16_t side, uint8_t px, uint16_t keep = 0, uint16_t after = 0) {  // (sits in state 0, hops in 2, lands in 1)
  Class c{name, kStandIn, kDllState, 1u << 0, false, -1, -1, false, true, true, 2, 0, side};
  c.hop_px = px, c.hop_state = 2, c.step_off = 17616, c.land_state = 1, c.hit_off = 17619, c.keep_off = keep, c.after_off = after;
  return c;
}
constexpr Class OwnHop(Class c, int16_t vx, int16_t vy, int8_t anim) { return c.hop_vx = vx, c.hop_vy = vy, c.hop_anim = anim, c; }
constexpr Class Falls(Class c, uint8_t state) { return c.fall_state = state, c; }
constexpr Class WalkSide(Class c, uint16_t at) { return c.walk_side = at, c; }
constexpr Class S178(Class c) { return c.part_s178 = true, c; }
inline const Class kClasses[] = {
    // Skeleton: state 0 stands (animation 2), its wake is state 1, which plays animation 0 (its walk) itself; 4 its fall
    Falls({"ya_skl", 0x821E54F8, 0xF3A4, 1u << 0, false, 0, 2, true}, 4),
    // Axe Knight: state 1 is its own walk with a turn timer (it faces the way that goes: +0xF3C0); state 2 its attack
    WalkSide({"axe_am", 0x821E3B00, 0xF3A4, 1u << 1, false, -1, -1, true}, 0xF3C0),
    // Yorick: state 1 walks (35 px/s) and looks ahead; 3, 4 its kick and attack
    {"succ", 0x821E5090, 0xF3A4, 1u << 1, false, -1, -1, true},
    // Ghost (sf_bor): state 1 drifts; 2 chases
    {"sf_bor", 0x821E4F28, 0xF3A4, 1u << 1, true, -1, -1, true},
    // Peeping Eye: 1 rests, 2 wanders; 3 flies at the player (rest_vy)
    {"eye", 0x821E2F20, 0xF3A4, (1u << 1) | (1u << 2), true, -1, -1, true, false, false, 0, 2, 0, 0, true},
    // Harpy: state 1 its flight about its spawn point; 2 hovers by the player
    {"harpy", 0x821E30E0, 0xF3A4, 1u << 1, true, -1, -1, true},
    // Ectoplasm (fu_he): state 1 drifts; 2 swirls at the player (not turned)
    {"fu_he", 0x821E2FF8, 0xF3A4, 1u << 1, true, -1, -1, false},
    // Minotaur (minoHD): state 1 stands guard (0 lasts one frame); animation 0 its walk, 1 its stand
    {"minoHD", 0x821E4800, 0xF3A4, 1u << 1, false, 0, 1, true},
    // Imp (a flyer): its state at +0xF3B0, 1 and 2 hover about
    {"imp", 0x821E4500, 0xF3B0, (1u << 1) | (1u << 2), true, -1, -1, true},
    // Witch (majo, a flyer): state 0 waits
    {"majo", 0x821E38A0, 0xF3A4, 1u << 0, true, -1, -1, true},
    // Glasya Labolas (grasha): idle in state 1 while its alert flag +0xF3F4 reads 0; hops by its own lunge (state 4
    // from step +0xF3D0 = 0) after its room test 0x82322E38(obj, 1); sight test 0x82322610
    {"grasha", 0x821E4238, 0xF3A4, 1u << 1, false, -1, -1, true, false, false, 0, 2, 0, 0, false, 0xF3F4, 0, false, 0, 0,
     4, 0xF3D0, 0x82322E38, 0x82322610},
    // Succubus (sakyu) with "No disguise": state +0xF3A8 a handler, idle while 0x823489B0; turned by sprite 0's flip
    // and +0xF3CC
    {"sakyu", 0x821E4CF0, 0xF3A8, 0, false, -1, -1, false, false, false, 0, 2, 0, 0, false, 0, 0x823489B0, false, 1,
     0xF3CC},
    // DLC flyers (their velocity goes through the stand-in's +128/+132 as the exe's)
    // (the Vampire Bat vanishes after its dive when that isn't in its home room)
    Home({"DLL_FCbat", kStandIn, kDllState, 1u << 0, true, 1, 0, false, true, true, 0, 2, 17612, 0}),
    {"DLL_FCbigbat", kStandIn, kDllState, 1u << 0, true, -1, -1, false, true, false, 0, 2, 0, 17660},
    {"DLL_FCcrow", kStandIn, kDllState, 1u << 0, true, 1, 0, false, true, true, 0, 2, 17612, 0},
    // (R. Medusa Head refused: ENEMY_PATROL_PATHS.md §8)
    // (Gaibon: state 1 is also his rest between two attacks; +17659 is set once he has seen someone and stays)
    Aware({"DLL_PSgaibon", kStandIn, kDllState, (1u << 0) | (1u << 1), true, -1, -1, false, true, true, 0, 2, 17616, 0}, 17659),
    {"DLL_FuKetsugan", kStandIn, kDllState, 1u << 1, true, -1, -1, false, true, false, 0, 2, 0, 0},
    // DLC walkers: state 0 until they notice a player. The Skeleton and the Axe-Man set their probe in every think; the
    // Black Leopard (Panther) crouches (0) and runs (2); the Black Knight, Kung Fugu and Hellmont walk while idle
    DllWalker("DLL_FCskl", 1u << 0, -1, -1, 17612, 0, 0),
    DllWalker("DLL_FCaxe", 1u << 0, -1, -1, 17612, 0, 0),
    Home(DllWalker("DLL_FCpanther", 1u << 0, 2, 0, 17612, 18, 6)),
    DllWalker("DLL_FClance", 1u << 0, -1, -1, 17608, 4, 12, true),
    DllWalker("DLL_FuFugubara", 1u << 0, -1, -1, 17608, 4, 6, true),
    DllWalker("DLL_FuSimon", 1u << 0, -1, -1, 17608, 10, 4, true),
    // Those that never notice anyone: a path keeps them for life. The Eagle; the Zombie once it has risen (2; 3 a fall); the
    // Gyropyre (2 its own jump at a wall or ledge); the Killer Fish (1 rests, 2 swims); Ukoback, who throws fire as he goes
    Home(DllFlyer("DLL_FCaltair", 1u << 1, -1, -1, 17616, true)),
    Home(DllWalker("DLL_FCzombi", (1u << 2) | (1u << 3), -1, -1, 17608, 4, 6, true)),
    DllWalker("DLL_FuHiguruma", (1u << 1) | (1u << 2), -1, -1, 17612, 18, 6, true),
    KeepPic(DllFlyer("DLL_PSkillerf", (1u << 1) | (1u << 2), 1, 0, 17608, true)),
    DllFlyer("DLL_PSukobach", 1u << 1, -1, -1, 17608, true),
    // Pejora's Mask: cruises (1) until a player is over or under it. (+17632, "Travel", a u32: its own changes of height)
    Heights(Gate(DllFlyer("DLL_FuHannya", 1u << 1, -1, -1, 17612, true), 17635), 17624),
    // The Warg and Slogra stand (1) and look about every 2-3 s; the state is also their rest in a fight (aware). Slogra has
    // other pictures once his spear is gone
    S178(Ground(Home(Aware(KeepPic(DllWalker("DLL_PSanfauglir", 1u << 1, 0, 1, 17608, 0, 0)), 17642), 17632))),
    S178(Alt(Ground(Home(Aware(KeepPic(DllWalker("DLL_PSberrigan", 1u << 1, 0, 1, 17608, 0, 0)), 17625), 17628)), 17624, 9, 10)),
    // The Mummy and The Creature stand (1) while no player is in their room; the host decides their fight
    Ground(DllWalker("DLL_FCmummy", 1u << 1, 1, 0, 17612, 4, 15)),
    Ground(DllWalker("DLL_FCfranc", 1u << 1, 1, 0, 17616, 4, 15)),
    // (these two have no walk: they hop, by their own hop)
    DllHopper("DLL_FCnomi", 17612, 47, 17660, 17662),
    OwnHop(DllHopper("DLL_FuHisyouka", 17612, 58), 80, -110, 0),
    // (Queen Medusa: hangs still until a player is close, then flies from her starting point)
    StartY(Home({"DLL_FCmedusa", kStandIn, kDllState, 1u << 0, true, -1, -1, false, true, false, 0, 2, 0, 0}, 17628), 17632),
};
constexpr int kNumClasses = sizeof kClasses / sizeof kClasses[0];

struct Path {
  char stage[32];
  int id, mode, pause, n;  // (n: x and y's size)
  float speed;
  bool resume;
  std::vector<float> x, y;
};
struct Row {
  int8_t diff;  // (-1 both, 0 Normal, 1 Hard)
  char stage[32];
  int32_t px, py;
  char name[24];  // (a record name has 16 characters; a "<class>.*" row one more for the longest class)
  int path;  // (index into the paths)
};
// a recorded object (enemypaths.h Rec, field for field)
struct Rec {
  uint32_t handle, obj;
  uint32_t dll;    // (a DLC enemy's: its module's object; 0 none)
  int cls, path;
  int wp, dir;
  float wait, stuck;
  float dt;
  int tries;
  float best;
  bool done, woke;
  bool walking;
  bool ai_moved;
  bool seen_idle;
  bool ai;
  bool hopping;
  float hop_x0, hop_len;
  float hop_secs, rest;  // (a DLC hopper: since its hop began, and since it landed)
  int8_t hop_way;        // (... its next hop begins after this frame's think: 1 right, -1 left; 0 none)
  float hop_part;        // (... and how much of its own hop it takes; 0 once its speed is set)
  bool hop_hit;          // (... hit in the air: awake when it lands. Its own code forgets that hit)
  float lost;
  // (online, PathMotion: whether the last integrate moved it by its path or let it wait at a point, and the path's own
  // velocity then; catch_up: px along the path still to make up, and all made up so far)
  bool on_path;
  float mvx, mvy;
  float owed, made_up;
  int8_t side;     // (which way the path has it face, 1 right, -1 left; 0 not said yet)
  bool stepped;    // (the last integrate moved it by the path or held it: step_vx is the velocity it used, for the collision)
  float step_vx;
  bool grounded;   // (Class::ground: the game's gravity is on for the path)
  int16_t pic;     // (Class::keep_pic: the picture the path gave it last, + 1; 0 none)
  bool scripted;   // (a DLC enemy's copy with a script beside its base's AI: it takes the enemy over when it first moves it)
};
struct Tables {  // (every installed chapter's; fixed after the parse)
  std::vector<Path> paths;
  std::vector<Row> rows;
  kindrows::StageRows paths_of, rows_of;  // (a stage's)
};

inline int32_t spawn_x(uint32_t x) { return mem::RowX(x); }
inline int32_t spawn_y(uint32_t y) { return mem::RowY(y); }
inline int find_path(const Tables& t, const char* st, int id) {
  for (uint32_t i : t.paths_of.Of(st))
    if (t.paths[i].id == id) return static_cast<int>(i);
  return -1;
}

// One row of the file: pass 0 takes the pts rows, pass 1 the path rows that name them. The reason to leave the row out
// (null: taken, blank, or the other pass's). (sscanf as the proxy's: every %s has its width)
#if defined(__clang__)
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wdeprecated-declarations"
#endif
inline const char* parse_row(const std::string& ln, int pass, Tables& t, void (*log)(const char*)) {
  if (ln.find_first_not_of(' ') == std::string::npos) return nullptr;
  const bool pts = !strncmp(ln.c_str(), "pts ", 4);
  if (!strncmp(ln.c_str(), "drop ", 5)) {  // (a stage the Mod Loader left out: said once, in the log)
    if (pass == 0) return nullptr;
    char st[40];
    int np = 0, nr = 0;
    if (sscanf(ln.c_str(), "drop %39s %d %d", st, &np, &nr) != 3) return "not \"drop <stage> <paths> <placements>\"";
    if (log) {
      char m[400];
      snprintf(m, sizeof m,
               "kinds: enemy_paths: the Mod Loader left out stage %s (%d paths, %d placements); its enemies stand as the "
               "game places them",
               st, np, nr);
      log(m);
    }
    return nullptr;
  }
  if (pts != (pass == 0)) return nullptr;
  if (pts) {
    char st[40];
    int id = 0, mode = 0, speed = 0, pause = 0, resume = 0, n = 0;
    if (sscanf(ln.c_str(), "pts %39s %d %d %d %d %d %n", st, &id, &mode, &speed, &pause, &resume, &n) != 6)
      return "not \"pts <stage> <id> <mode> <speed> <pause> <resume> x y ...\"";
    if (strlen(st) > 31) return "a stage name is at most 31 characters";
    if (id < 1 || mode < 0 || mode > 2 || speed < 1 || speed > 480 || pause < 0 || pause > 600 || resume < 0 ||
        resume > 1)
      return "id 1 or more, mode 0-2, speed 1-480, pause 0-600, resume 0-1";
    if (find_path(t, st, id) >= 0) return "a path id twice in one stage: the first one counts";
    Path p{};
    snprintf(p.stage, sizeof p.stage, "%s", st);
    p.id = id, p.mode = mode, p.speed = (float)speed, p.pause = pause, p.resume = resume != 0;
    const char* c = ln.c_str() + n;
    while (*c) {  // (strtol, not sscanf: sscanf reads the whole rest of a long line for every point)
      int v[2] = {};
      for (int& q : v) {
        char* e = nullptr;
        const long long k = strtoll(c, &e, 10);
        if (e == c || (*e && *e != ' ')) return "a point is two whole numbers";
        if (k < -4096 || k > 65535) return "a point is outside -4096..65535";
        q = (int)k;
        for (c = e; *c == ' '; c++) {
        }
      }
      p.x.push_back((float)v[0]), p.y.push_back((float)v[1]);
    }
    p.n = (int)p.x.size();
    if (p.n < 2) return "a path has at least 2 points";
    t.paths_of.Add(p.stage, t.paths.size());
    t.paths.push_back(std::move(p));
    return nullptr;
  }
  char k[8], st[40], nm[24];
  unsigned x = 0, y = 0;
  int id = 0, n = 0;
  if (sscanf(ln.c_str(), "%7s %39s %u %u %23s %d %n", k, st, &x, &y, nm, &id, &n) != 6 || (size_t)n != ln.size())
    return "not \"path[:n|:h] <stage> <x> <y> <name> <id>\"";
  int8_t diff = -1;
  if (char* c = strchr(k, ':')) {
    if (!strcmp(c, ":n")) diff = 0;
    else if (!strcmp(c, ":h")) diff = 1;
    else return "a row's difficulty is :n or :h";
    *c = 0;
  }
  if (strcmp(k, "path")) return "a row is path or pts";
  if (strlen(st) > 31 || strlen(nm) > 18) return "a stage name is at most 31 characters, an enemy name 16 (\"<class>.*\": 18)";
  if (x > mem::kRowXMax || y > mem::kRowYMax) return "x is 0-262143 and y 0-524287 (a placement's words)";
  const int pi = find_path(t, st, id);
  if (pi < 0) return "a path row names a path its stage has no (good) pts row for";
  Row r{};
  r.diff = diff;
  snprintf(r.stage, sizeof r.stage, "%s", st);
  snprintf(r.name, sizeof r.name, "%s", nm);
  r.px = spawn_x(x), r.py = spawn_y(y), r.path = pi;
  t.rows_of.Add(r.stage, t.rows.size());
  t.rows.push_back(r);
  return nullptr;
}
#if defined(__clang__)
#pragma clang diagnostic pop
#endif
// The table. False with why when the first line is another file's, or no path row is left. log: the rows left out and
// the "drop" lines' message (may be null)
inline bool parse(const std::string& text, Tables& t, char* why, size_t whyn, void (*log)(const char*) = nullptr) {
  t = Tables{};
  bool head = true;
  kindrows::BadRows bad("enemy_paths", log);
  for (int pass = 0; pass < 2 && head; pass++)
    kindrows::EachLine(text, [&](int line_no, const std::string& ln) {
      if (line_no == 1) return void(head = ln == "kinds 1");
      if (const char* w = head ? parse_row(ln, pass, t, log) : nullptr) bad.Add(line_no, w);
    });
  bad.Done();
  if (!head) return snprintf(why, whyn, "line 1: the file does not start with \"kinds 1\""), false;
  if (t.rows.empty()) return snprintf(why, whyn, "the file has no path rows"), false;
  return true;
}

// a row's name against the spawned record name: the same, or "<class>.*" for the Enemy Maker copies of a class
inline bool name_match(const char* row, const char* nm) {
  if (!strcmp(row, "*")) return true;  // (a scripted enemy's row: any name at that spot; its record is AI-only)
  size_t n = strlen(row);
  if (n >= 2 && row[n - 2] == '.' && row[n - 1] == '*') return !strncmp(row, nm, n - 1) && nm[n - 1];
  return !strncmp(row, nm, 16);
}
// the same name, whatever the case of its letters
inline bool same_letters(const char* a, const char* b) {
  const auto low = [](char c) { return c >= 'A' && c <= 'Z' ? static_cast<char>(c + 32) : c; };
  while (*a && low(*a) == low(*b)) a++, b++;
  return !*a && !*b;
}
// "<base>.*", the row of the copies of a DLC enemy
inline bool copy_row_of(const char* row, const char* base) {
  const size_t n = strlen(base);
  return !strncmp(row, base, n) && !strcmp(row + n, ".*");
}
inline bool row_class_is(const char* row, int cls) {
  size_t n = strlen(kClasses[cls].name);
  return !strncmp(row, kClasses[cls].name, n) && (!row[n] || (row[n] == '.' && row[n + 1] == '*' && !row[n + 2]));
}

// the next point after wp along the path (dir changes on a there-and-back path); false: a "once" path ended
inline bool advance(const Path& p, Rec& r) {
  int k = r.wp + r.dir;
  if (k >= 0 && k < p.n) return r.wp = k, true;
  if (p.mode == 0) return r.wp = r.dir > 0 ? 0 : p.n - 1, true;
  if (p.mode == 1) return r.dir = -r.dir, r.wp += r.dir, true;
  return false;
}

// One frame along path p for record r standing at (x, y), at sp px/s (enemypaths.h step): 1 moving, 0 waiting (its
// pause), 2 a "once" path ended. arrive: how near counts as there; frames: false for a hop class
inline int step(Rec& r, const Path& p, float x, float y, bool flyer, float sp, float* vx, float* vy, float* tx,
                float* ty, float arrive = 4.f, bool frames = true) {
  *vx = *vy = 0.f, *tx = x, *ty = y;
  if (r.done) return 2;
  if (r.wait > 1e-4f) return r.wait -= r.dt, 0;  // (a pause of n 60ths: n calls at 60 fps)
  *tx = p.x[r.wp], *ty = p.y[r.wp];
  float dx = *tx - x, dy = flyer ? *ty - y : 0.f, d = sqrtf(dx * dx + dy * dy);
  if (d < arrive) {  // (there: pause, then the next point)
    r.wait = p.pause / 60.f, r.best = 1e30f, r.stuck = 0;
    if (!advance(p, r)) r.done = true;
    return r.done ? 2 : 0;
  }
  if (!frames) {
    *vx = dx / d * sp, *vy = dy / d * sp;
    return 1;
  }
  if (d < r.best - 1.f) r.best = d, r.stuck = 0;
  else if ((r.stuck += r.dt) > kStuckSecs + 1e-4f) {  // (no progress: a wall or a ledge the path didn't foresee)
    r.best = 1e30f, r.stuck = 0;
    if (!advance(p, r)) r.done = true;
  }
  // (the last frame's step ends on the point: a fast one would jump over it and back, never within `arrive`)
  if (r.dt > 0.f && sp * r.dt > d) sp = d / r.dt;
  *vx = dx / d * sp, *vy = dy / d * sp;
  return 1;
}
constexpr float kCatchUp = 0.25f;    // (a copy behind or ahead of its owner's walks at most this much faster or slower)
constexpr float kCatchUpSecs = 4.f;  // (more than that makes up in this time: also steps along the path, or half speed)
constexpr float kPullClear = 16.f;   // (no such step this near the next point: its arrival test is not jumped over)
constexpr float kStepMax = 8.f;      // (the most a walk may be in one frame: twice the arrival distance)
constexpr float kTurnNear = 24.f;    // (the owner's enemy is on a stretch of the path at most this far from it)
constexpr float kTopSpeed = 480.f;   // (a path's highest speed: the position step's own cap, 8 px a frame)
// How much faster (px/s) a copy on a path of speed sp may walk
inline float faster(float sp, float dt) {
  return fmaxf(0.f, fminf(kCatchUp * sp, fminf(kTopSpeed, kStepMax / dt) - sp));
}
// The px along the path to step now (0: none), for a copy too far behind to make it up walking: at a fast path's speed
// there is no faster walk. d: how far its next point is; cap: the longest step
inline float pull(Rec& r, float sp, float d, float cap) {
  if (!r.on_path || !(r.owed > 0.f) || !(r.dt > 0.f) || r.owed <= faster(sp, r.dt) * kCatchUpSecs) return 0.f;
  const float part = fminf(fminf(fmaxf(0.1f * r.owed, 0.5f), r.owed), fminf(cap, d - kPullClear));
  if (!(part > 0.f)) return 0.f;
  r.owed -= part, r.made_up += part;
  return part;
}
// How near counts as at a point (step's arrive). A copy that made something up stands off its old steps: one of 8 px could
// then stop exactly 4 px before the point and 4 px past it, back and forth
inline float arrive_at(const Rec& r, float sp) { return r.made_up != 0.f ? fmaxf(4.f, 0.5f * sp * r.dt + 0.05f) : 4.f; }
// The factor for this frame's path velocity (sp px/s) that makes up a part of r.owed (px along the path, + behind)
inline float catch_up(Rec& r, float sp) {
  if (r.owed == 0.f || !(sp > 0.f) || !(r.dt > 0.f)) return 1.f;
  const float way = sp * r.dt, more = faster(sp, r.dt) * r.dt;
  const float less = way * (r.owed < -kCatchUp * sp * kCatchUpSecs ? 0.5f : kCatchUp);
  const float part = fmaxf(-less, fminf(r.owed, more));
  r.owed -= part, r.made_up += part;
  return 1.f + part / way;
}
// Online: the owner's enemy walks this path at (x, y) by (vx, vy), another way than this copy: the copy's record takes the
// owner's stretch of the path (the one nearest x, y that runs that way; of several, the one nearest its own point), and
// what it had to make up is void. 2: turned, 1: it is on that stretch already, 0: no such stretch
inline int turn_to(Rec& r, const Path& p, bool flyer, float x, float y, float vx, float vy) {
  const float v = flyer ? hypotf(vx, vy) : fabsf(vx);
  if (r.done || !(v > 0.f)) return 0;
  int wp = -1, dir = 1, away = 0;
  float best = 1e30f;
  const int dirs = p.mode == 1 ? 2 : 1, legs = p.mode == 0 ? p.n : p.n - 1;
  for (int i = 0; i < legs; i++)
    for (int k = 0; k < dirs; k++) {
      const int a = k ? i + 1 : i, b = k ? i : (i + 1) % p.n;
      const float lx = p.x[b] - p.x[a], ly = flyer ? p.y[b] - p.y[a] : 0.f, len = hypotf(lx, ly);
      if (!(len > 0.f) || lx * vx + (flyer ? ly * vy : 0.f) < 0.95f * len * v) continue;
      const float px = x - p.x[a], py = flyer ? y - p.y[a] : 0.f;
      const float t = fmaxf(0.f, fminf(1.f, (px * lx + py * ly) / (len * len)));
      const float d = hypotf(px - t * lx, py - t * ly);
      if (d > kTurnNear) continue;
      const int w = abs(b - r.wp);
      if (d < best - 1.f || (d < best + 1.f && w < away)) best = fminf(best, d), wp = b, dir = k ? -1 : 1, away = w;
    }
  if (wp < 0) return 0;
  if (wp == r.wp && dir == r.dir) return 1;
  r.wp = wp, r.dir = dir, r.best = 1e30f, r.stuck = 0.f, r.owed = 0.f;
  return 2;
}
// A hop class about to hop toward its point, d away (room: its own room-ahead test passed): true to start the hop
inline bool hop_tried(Rec& r, const Path& p, float d, bool room) {
  if (room && d < r.best - 4.f) return r.best = d, r.tries = 0, true;
  if (++r.tries < kHopTries) return room;
  r.best = 1e30f, r.tries = 0;
  if (!advance(p, r)) r.done = true;
  return false;
}
// A DLC hopper d px before its point: how much of its own hop (px) the next one is, so that the last one lands on the point: at
// most a quarter further. By its place alone, so every PC online makes the same hops and turns at the same spots
inline float hop_part(float d, float px) { return d / fmaxf(1.f, ceilf(d / px - 0.25f)) / px; }
constexpr float kHopNear = 6.f;  // (px: such a one is at its point)
// A DLC hopper on the ground: whether it may hop again. The path's speed says how often; never sooner than in its own fight
inline bool hop_rested(const Rec& r, const Path& p) {
  return r.rest >= kHopRest - 1e-4f && (!(p.speed > 0.f) || r.hop_secs * p.speed >= r.hop_len);
}
// how near a hop class counts as at its point: about half a hop (as measured; 24 px before the first)
inline float hop_arrive(const Rec& r) { return r.hop_len > 8.f ? fmaxf(12.f, 0.6f * r.hop_len) : 24.f; }
// the integrate's dt (f1); one that can't be a frame's: kFrameDt
inline float frame_dt(double d) { return std::isfinite(d) && d > 0.0 && d <= 0.25 ? (float)d : kFrameDt; }

}  // namespace hod::levelrules::paths
