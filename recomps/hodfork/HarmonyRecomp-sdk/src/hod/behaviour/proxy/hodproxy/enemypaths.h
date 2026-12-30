// enemypaths.h: the engine kind enemy_paths (docs/research/ENEMY_PATROL_PATHS.md): a level's patrol paths for placed
// stock enemies. While the enemy's own class is in one of its idle states, it walks (or flies) along its path; as soon
// as the class leaves idle (its own wake test fired, or it was hit), the engine writes nothing and the fight is the
// class's own. The Mod Loader writes the rows from the installed custom chapters into
// HOD_FEATURE_DATA\kinds\enemy_paths.txt; hub feature "enemy-paths" (named by the loader when the file has rows), which
// Enhanced Level Editor Features turns on. Hub builds (-DHOD_FEATURE_HUB=1) only. Rows name placements and points;
// the only per-class facts are kClasses (read-only: state field, idle states, animations), base-game facts.
//
// File ("kinds 1"):
//   path <stage> <x> <y> <name> <id>            the placement (x, y as the stage file's enemy record holds them, as
//   path:n / path:h ...                         boss_rules.txt) walks path <id>; :n / :h one difficulty only
//   pts <stage> <id> <mode> <speed> <pause> <resume> x y x y ...
//                                               path <id> of that stage: mode 0 loop, 1 there and back, 2 once (then
//                                               it stands); speed px/s (1-480); pause at each point in 60ths of a
//                                               second (0-600: "frames" at 60 fps; timed by the game's dt);
//                                               resume 1: back on the path when the class is idle again; 2-32 points,
//                                               pixel coordinates of the stage
//   drop <stage> <paths> <placements>           the Mod Loader left that stage out (the tables were full): logged
//
// Default chapters stay vanilla (ENEMY_PATROL_PATHS.md 4.1): (1) no rows -> boot() says no and no hook is installed;
// (2) the loader writes rows only for custom chapters' stages; (3) only objects recorded at the spawn from a matching
// row of the running stage are touched (an empty record set: one compare, then the game's call untouched); (4) the
// writes are this frame's velocity (put back right after the game's integrate), the facing through the class's own
// face helper and an animation through the game's call; nothing is patched, the records are dropped at a stage change.
//
// The game's rules (static reading of v0.6.0): sub_82241F10 is every exe enemy's integrate (vt+116: pos += vel * dt,
// the step capped, no collision; only frank, puppet and asyu have their own), run each frame by the base update sub_82241300, gated by
// +279. It is hooked: for a recorded object whose class is idle the velocity +128 (and +132 for a flyer) holds the
// path's for the call only, then the class's own value is put back, so the class's code never sees it. Collision and
// gravity (sub_82243EA8, while +293) stay the game's.
#pragma once
#include "hubcore.h"
#include "gamecore.h"
namespace enemypaths {
constexpr uint32_t kStageList = 0x8291D9C8;
constexpr uint32_t kDifficulty = 0x82933588 + 4036;   // (GameData: 0 Normal, 1 Hard)
constexpr uint32_t kFnFaceTo = 0x82242A88;           // (obj, &point): the face helper (turns +260's first sprite)
constexpr uint32_t kFnSetAnim = 0x8225CEC0;          // (sprite, anim, loop, force, r7, f1 start time)
constexpr uint32_t kFnSpriteFlipLeaf = 0x8225C258;   // (a sprite vtable's vt+0x70 the face helper calls)
constexpr int kMaxPaths = 1024, kMaxPts = 32, kMaxRows = 4096, kMaxRec = 128;   // (every custom chapter of a Start
// together, hodlib/enemypaths.py MAX_PATHS / MAX_ROWS: about 320 KB + 270 KB of tables, read once at boot)
// (the timers below count seconds of the game's own frame time, the dt (f1) its integrate 0x82241F10 moves the
// enemy by (pos += vel * f1): two machines at different frame rates keep the same pauses (ONLINE_SYNC_AND_DESYNC.md
// §1.6: every machine runs the paths itself). The pause file field stays in 60ths of a second)
constexpr float kStuckSecs = 2.f;   // (2 s without 1 px of progress: on to the next point)
constexpr float kFrameDt = 1.f / 60.f;   // (a record's dt before its first integrate)
constexpr uint32_t kCtxF1 = HOD_CTX_F1;   // (f1 in the guest context, as hodproxy.cpp bcx_call passes it: ctxlayout.h)

// The classes a path may move (read in each class's code, docs/research/ai_copies/*.md; ENEMY_PATROL_PATHS.md §4):
// its vtable, the state field (u32), the idle states (bit n), a flyer (its vy follows the path too), its own walk
// and stand animations to play while on the path (-1: its idle already animates, nothing played), and whether it
// turns through the face helper sub_82242A88 (the proxy's kTurn TURN_FACE classes; else it is not turned).
struct Class {
  const char* name;
  uint32_t vtable, state_off, idle;
  bool flyer;
  int16_t walk_anim, stand_anim;
  bool face;
  // DLC enemies (the exe stand-in kStandIn, its module object at +62424; ENEMY_DLLS.md): matched by the placed name,
  // the state a u32 at the module object's state_off, walk/stand animations on part 0 of its parts (+696, 132-byte
  // parts: +0 animation, +43 mode, +84 speed, +40 / +28 restart, +48 flip), turned by the parts' flip (flip_l / flip_r
  // the flip its own code stores facing left / right, enemyclone.FLIP) and its side float (side_off, 0: none); a
  // placement whose module byte gate_off is set is left alone (the Phantom Bat's Giant form)
  bool dll = false, part_turn = false;
  uint8_t flip_l = 0, flip_r = 2;
  uint16_t side_off = 0, gate_off = 0;
  bool rest_vy = false;   // (a flyer whose idle rests on the floor by its own gravity: its vy, which grows while the
                          // path holds it up, is put back as 0, as landing would)
  // The bigger classes (ENEMY_PATROL_PATHS.md §8): flag_off a byte of the object that must read 0 for it to count as
  // idle (Glasya Labolas's alert flag); fn_idle: its state field holds a handler's address, idle while it is this one
  // (the Succubus); no_resume: its idle state is also its between-moves state, so after its wake it is never steered
  // again, whatever the path says; flips_a: turned by its own inline flips (bit i: sprite i of +260 gets flip_r facing
  // right, flip_l left; only a sprite whose vt+0x70 is the flip leaf) and xs_off a u32 its turn sets to the flip drawn
  uint16_t flag_off = 0;
  uint32_t fn_idle = 0;
  bool no_resume = false;
  uint8_t flips_a = 0;
  uint16_t xs_off = 0;
  // A class with no walk, which moves by its own hops (Glasya Labolas): the hook writes no velocity; at its idle
  // animation's loop end (+260's first sprite +74 reads 0, as its own idle checks) it turns it toward the point, asks its
  // own room-ahead test fn_room(obj, 1) and starts its own hop as its idle does (state = hop_state, step_off = 0); the
  // game's code then plays and moves the hop and comes back to idle. fn_sight(obj): its own sight test; while it is awake
  // (flag_off set) and that test is false for kLoseSecs in a row with the path's Resume on, flag_off is cleared between
  // its moves (in an idle state), so it is idle again and goes back to its path (its idle sets the flag again on sight)
  uint32_t hop_state = 0;
  uint16_t step_off = 0;
  uint32_t fn_room = 0, fn_sight = 0;
};
constexpr float kLoseSecs = 3.f;   // (3 s without its sight test seeing the player: lost)
constexpr int kHopTries = 3;       // (hops in a row with no progress, or refused for lack of room: on to the next point)
constexpr uint32_t kStandIn = 0x821E1960;   // (every DLC enemy's exe object: vt+116 is the integrate 0x82241F10 too)
constexpr uint32_t kDllObj = 62424;         // (the stand-in's module object)
constexpr uint32_t kDllState = 17600;       // (every decoded module's state field)
static const Class kClasses[] = {
    // Skeleton: state 0 stands (animation 2, set on entering), its wake (distance < 160, or a hit) is state 1, which
    // plays animation 0 (its walk) itself
    {"ya_skl", 0x821E54F8, 0xF3A4, 1u << 0, false, 0, 2, true},
    // Axe Knight: state 1 is its own walk with a turn timer (animation already its walk); state 2 its attack
    {"axe_am", 0x821E3B00, 0xF3A4, 1u << 1, false, -1, -1, true},
    // Yorick: state 1 walks (35 px/s) and looks ahead; 3, 4 its kick and attack
    {"succ", 0x821E5090, 0xF3A4, 1u << 1, false, -1, -1, true},
    // Buer: states 0 (delay) and 1 (rolls); turns by its own flips (not turned here)
    // Ghost (sf_bor): state 1 drifts; 2 chases
    {"sf_bor", 0x821E4F28, 0xF3A4, 1u << 1, true, -1, -1, true},
    // Peeping Eye: 1 rests, 2 wanders; 3 flies at the player
    {"eye", 0x821E2F20, 0xF3A4, (1u << 1) | (1u << 2), true, -1, -1, true, false, false, 0, 2, 0, 0, true},
    // Harpy: state 1 its flight about its spawn point; 2 hovers by the player
    {"harpy", 0x821E30E0, 0xF3A4, 1u << 1, true, -1, -1, true},
    // Ectoplasm (fu_he): state 1 drifts; 2 swirls at the player (no face-helper turn: not turned)
    {"fu_he", 0x821E2FF8, 0xF3A4, 1u << 1, true, -1, -1, false},
    // Minotaur (minoHD, a miniboss): state 1 stands guard (0 lasts one frame); its wake (a 200 px box, or a hit) is
    // state 2; animation 0 its walk, 1 its stand
    {"minoHD", 0x821E4800, 0xF3A4, 1u << 1, false, 0, 1, true},
    // Imp (a flyer): its state at +0xF3B0, 1 and 2 hover about (its bob is the picture only); its wake a 256 px sight
    // box in its start room. Placed with Idle 0 (1 and 2 start it faded out)
    {"imp", 0x821E4500, 0xF3B0, (1u << 1) | (1u << 2), true, -1, -1, true},
    // Witch (majo, a flyer): state 0 waits (animation 0 set on entering it); a living player within 320 px wakes her
    {"majo", 0x821E38A0, 0xF3A4, 1u << 0, true, -1, -1, true},
    // Glasya Labolas (grasha): state 1 is its idle and also its fight hub, so it is idle only while its alert flag
    // +0xF3F4 reads 0 (the idle's first test sets it when its sight test 0x82322610 sees a player: box and rays). It
    // has no walk animation: it moves by its own lunge, state 4 from step +0xF3D0 = 0 (animation 13 x 6 loops, then
    // the hop 14 at 90 px/s), which its idle starts after the room test 0x82322E38(obj, 1); the hook starts the same
    // hop toward the path's point. Its side +0xF3E0 is read from its sprite's flip at each think's start, so the face
    // helper turns it (its own turn 0x823213F8 calls it). Lost for kLoseSecs: the flag cleared, back to its path
    {"grasha", 0x821E4238, 0xF3A4, 1u << 1, false, -1, -1, true, false, false, 0, 2, 0, 0, false, 0xF3F4, 0, false, 0, 0,
     4, 0xF3D0, 0x82322E38, 0x82322610},
    // Succubus (sakyu) placed with "No disguise": her state +0xF3A8 is a handler's address, idle while it is
    // 0x823489B0 (she stays put; a disguised one waits as the woman in another handler and is never steered); her
    // walk and stand are one animation (nothing played). Turned as her turns 0x82348158 / 0x823478E4 do: sprite 0's
    // flip (2 right, 0 left) and +0xF3CC = that flip (her handler 0x82348600 compares the two to notice a turn)
    {"sakyu", 0x821E4CF0, 0xF3A8, 0, false, -1, -1, false, false, false, 0, 2, 0, 0, false, 0, 0x823489B0, false, 1,
     0xF3CC},
    // DLC flyers (docs/research/ai_copies/DLL_*.md; their velocity goes through the stand-in's +128/+132 as the exe's):
    // R. Vampire Bat: state 0 hangs (animation 0), its wake (same room, close below it) flies (animation 1)
    {"DLL_FCbat", kStandIn, kDllState, 1u << 0, true, 1, 0, false, true, true, 0, 2, 17612, 0},
    // R. Phantom Bat: state 0 hovers; never turns its body; its Giant form (+17660) is left alone
    {"DLL_FCbigbat", kStandIn, kDllState, 1u << 0, true, -1, -1, false, true, false, 0, 2, 0, 17660},
    // R. Raven: state 0 perches (animation 0), its wake flies (animation 1)
    {"DLL_FCcrow", kStandIn, kDllState, 1u << 0, true, 1, 0, false, true, true, 0, 2, 17612, 0},
    // (R. Medusa Head refused, game check 2026-12-04: each crossing's "appear" puts it back at its patrol box's edge,
    //  so a path can't hold it: ENEMY_PATROL_PATHS.md §8)
    // Gaibon: states 0 and 1 idle; its wake (each second: same room, |dx| <= 100, |dy| <= 200; or a hit)
    {"DLL_PSgaibon", kStandIn, kDllState, (1u << 0) | (1u << 1), true, -1, -1, false, true, true, 0, 2, 17616, 0},
    // Peepilliary: state 1 idle; its wake (a player in its home room within 128 px); never turns its body
    {"DLL_FuKetsugan", kStandIn, kDllState, 1u << 1, true, -1, -1, false, true, false, 0, 2, 0, 0},
};
constexpr int kNumClasses = sizeof kClasses / sizeof kClasses[0];

struct Path {
  char stage[32];
  int id, mode, pause, n;
  float speed;
  bool resume;
  float x[kMaxPts], y[kMaxPts];
};
struct Row {
  int8_t diff;   // (-1 both, 0 Normal, 1 Hard)
  char stage[32];
  int32_t px, py;
  char name[17];
  int path;      // (index into g_paths)
};
// a recorded object (under g_lock)
struct Rec {
  uint32_t handle, obj;
  int cls, path;
  int wp, dir;           // (the point it walks to; +1 / -1 along the path)
  float wait, stuck;     // (seconds left of its pause; seconds without progress)
  float dt;              // (the game's frame time its last integrate moved it by: the timers' and path_step's)
  int tries;             // (a hop class: hops in a row with no progress, hop_tried)
  float best;            // (the nearest it got to wp since it set out for it)
  bool done, woke;       // (a "once" path ended; the class left idle: with resume 0 it is never steered again)
  bool walking;          // (its walk animation was played: the stand one goes back when it stops)
  bool ai_moved;         // (an Enemy Maker copy's "extend" AI moved it: that AI has it for good)
  bool seen_idle;        // (it was idle once: a state before that is its start-up frame, not a wake)
  bool ai;               // (AI-only: an Enemy Maker copy's "replace" AI or "extend" AI on a class the hook can't move,
                         // or a scripted enemy (a "*" row): the hook never steers it; its AI's `move path` or its
                         // script's hod.enemy_path ask path_step; cls is -1 when the hook has no class row for it)
  bool hopping;          // (a hop class: the hook started its own hop, which runs until it is idle again)
  float hop_x0, hop_len; // (where that hop set out; how far its hops go, measured: 0 before the first)
  float lost;            // (seconds in a row awake without its sight test seeing a player)
};
static Path g_paths[kMaxPaths];
static Row g_rows[kMaxRows];
static int g_npaths, g_nrows;
static Rec g_rec[kMaxRec];
static volatile LONG g_nrec;   // (read without the lock first: 0 -> the game's call untouched)
static char g_stage[32];
static bool g_loaded, g_ok;
static SRWLOCK g_boot_lock = SRWLOCK_INIT, g_lock = SRWLOCK_INIT;
static volatile LONG g_logged_rec, g_logged_full, g_logged_class, g_logged_move, g_logged_wake, g_logged_face,
    g_logged_ai, g_logged_boss, g_logged_step, g_logged_hop, g_logged_lost;

static int32_t spawn_x(uint32_t x) { return (int32_t)(int16_t)(uint16_t)x >> 1; }   // (as bossrules.h)
static int32_t spawn_y(uint32_t y) {
  uint32_t v = y & 0x3FFF;
  if (y & 0x2000) v |= 0xC000;
  return (int32_t)(int16_t)(uint16_t)v;
}
static int find_path(const char* st, int id) {
  for (int i = 0; i < g_npaths; i++)
    if (g_paths[i].id == id && !strcmp(g_paths[i].stage, st)) return i;
  return -1;
}
// The table, two passes (pts rows first, then path rows that name them). false with why on any bad line: the whole
// file is refused (nothing runs) rather than a part of it
static bool parse(const std::string& text, char* why, size_t whyn) {
  g_npaths = g_nrows = 0;
  for (int pass = 0; pass < 2; pass++) {
    size_t pos = 0;
    int line_no = 0;
    while (pos < text.size()) {
      size_t e = text.find('\n', pos);
      std::string ln = text.substr(pos, (e == std::string::npos ? text.size() : e) - pos);
      pos = e == std::string::npos ? text.size() : e + 1;
      line_no++;
      if (!ln.empty() && ln.back() == '\r') ln.pop_back();
      auto fail = [&](const char* w) { return snprintf(why, whyn, "line %d: %s", line_no, w), g_npaths = g_nrows = 0, false; };
      if (line_no == 1) {
        if (ln != "kinds 1") return fail("the file does not start with \"kinds 1\"");
        continue;
      }
      if (ln.find_first_not_of(' ') == std::string::npos) continue;
      bool pts = !strncmp(ln.c_str(), "pts ", 4);
      if (!strncmp(ln.c_str(), "drop ", 5)) {   // (a stage the Mod Loader left out: said once, in the log)
        char st[40];
        int np = 0, nr = 0;
        if (sscanf(ln.c_str(), "drop %39s %d %d", st, &np, &nr) != 3) return fail("not \"drop <stage> <paths> <placements>\"");
        if (pass == 1)
          logf("kinds: enemy_paths: the Mod Loader left out stage %s (%d paths, %d placements): the tables of one start "
               "hold %d paths and %d placements; its enemies stand as the game places them", st, np, nr, kMaxPaths, kMaxRows);
        continue;
      }
      if (pass == 0 && pts) {
        char st[40];
        int id = 0, mode = 0, speed = 0, pause = 0, resume = 0, n = 0;
        if (sscanf(ln.c_str(), "pts %39s %d %d %d %d %d %n", st, &id, &mode, &speed, &pause, &resume, &n) != 6)
          return fail("not \"pts <stage> <id> <mode> <speed> <pause> <resume> x y ...\"");
        if (strlen(st) > 31) return fail("a stage name is at most 31 characters");
        if (id < 1 || id > 9999 || mode < 0 || mode > 2 || speed < 1 || speed > 480 || pause < 0 || pause > 600 ||
            resume < 0 || resume > 1)
          return fail("id 1-9999, mode 0-2, speed 1-480, pause 0-600, resume 0-1");
        if (find_path(st, id) >= 0) return fail("a path id twice in one stage");
        if (g_npaths >= kMaxPaths) return fail("more than 1024 paths");
        Path& p = g_paths[g_npaths];
        p = Path{};
        snprintf(p.stage, sizeof p.stage, "%s", st);
        p.id = id, p.mode = mode, p.speed = (float)speed, p.pause = pause, p.resume = resume != 0;
        const char* c = ln.c_str() + n;
        while (*c) {
          int x = 0, y = 0, k = 0;
          if (sscanf(c, "%d %d %n", &x, &y, &k) != 2 || k <= 0) return fail("a point is two whole numbers");
          if (x < -4096 || x > 65535 || y < -4096 || y > 65535) return fail("a point is outside -4096..65535");
          if (p.n >= kMaxPts) return fail("more than 32 points");
          p.x[p.n] = (float)x, p.y[p.n] = (float)y, p.n++;
          c += k;
        }
        if (p.n < 2) return fail("a path has at least 2 points");
        g_npaths++;
      } else if (pass == 1 && !pts) {
        char k[8], st[40], nm[24];
        unsigned x = 0, y = 0;
        int id = 0, n = 0;
        if (sscanf(ln.c_str(), "%7s %39s %u %u %23s %d %n", k, st, &x, &y, nm, &id, &n) != 6 || (size_t)n != ln.size())
          return fail("not \"path[:n|:h] <stage> <x> <y> <name> <id>\"");
        int8_t diff = -1;
        if (char* c = strchr(k, ':')) {
          if (!strcmp(c, ":n")) diff = 0;
          else if (!strcmp(c, ":h")) diff = 1;
          else return fail("a row's difficulty is :n or :h");
          *c = 0;
        }
        if (strcmp(k, "path")) return fail("a row is path or pts");
        if (strlen(st) > 31 || strlen(nm) > 16) return fail("a stage name is at most 31 characters, an enemy name 16");
        if (x > 0xFFFF || y > 0xFFFF) return fail("x and y are 0-65535 (the stage file's record)");
        int pi = find_path(st, id);
        if (pi < 0) return fail("a path row names a path its stage has no pts row for");
        if (g_nrows >= kMaxRows) return fail("more than 4096 rows");
        Row& r = g_rows[g_nrows++];
        r = Row{};
        r.diff = diff;
        snprintf(r.stage, sizeof r.stage, "%s", st);
        snprintf(r.name, sizeof r.name, "%s", nm);
        r.px = spawn_x(x), r.py = spawn_y(y), r.path = pi;
      }
    }
  }
  if (!g_nrows) return snprintf(why, whyn, "the file has no path rows"), false;
  return true;
}
static void note_ai_moved(uint32_t obj);
static int path_step(uint8_t* b, uint32_t obj, double speed, bool fly, double* vx, double* vy);
static int path_has(uint8_t* b, uint32_t obj);
static int path_anim(uint8_t* b, uint32_t obj, int k);
static bool ready() {
  AcquireSRWLockExclusive(&g_boot_lock);
  if (!g_loaded) {
    g_loaded = true;
    std::string text;
    char why[200];
    int r = hub::kind_text("enemy_paths.txt", text);
    if (r == 0) logf("kinds: enemy_paths off (no enemy_paths.txt)");
    else if (r < 0) logf("kinds: enemy_paths off (enemy_paths.txt can't be read or is over 1 MB)");
    else if (!parse(text, why, sizeof why)) logf("kinds: enemy_paths off (enemy_paths.txt %s)", why);
    else logf("kinds: enemy_paths on (%d placements on %d paths)", g_nrows, g_npaths), g_ok = true;
#ifdef ENEMYPATHS_HOST
    if (g_ok) g_ep_ai_moved = &note_ai_moved, g_ep_path_step = &path_step, g_ep_path_has = &path_has,
               g_ep_path_anim = &path_anim;
#endif
  }
  bool ok = g_ok;
  ReleaseSRWLockExclusive(&g_boot_lock);
  return ok;
}
static bool boot() { return ready(); }   // (hub Spec::when: false -> the hooks are not installed at all)

static void stage_name(uint8_t* b, char* out, size_t n) {   // (as bossrules.h: the stage list's running entry)
  out[0] = 0;
  uint32_t mgr = gc::rd(b, kStageList);
  if (mgr < 0x10000 || !hubcore::block_ok(b, mgr, 0xD4)) return;
  uint32_t idx = gc::rd(b, mgr + 12), lo = gc::rd(b, mgr + 0xCC), hi = gc::rd(b, mgr + 0xD0);
  if (lo < 0x10000 || hi < lo || (hi - lo) / 4 > 256 || idx >= (hi - lo) / 4) return;
  uint32_t e = gc::rd(b, lo + 4 * idx), s = e >= 0x10000 && hubcore::block_ok(b, e, 0x14) ? gc::rd(b, e + 0x10) : 0;
  size_t i = 0;
  for (; s >= 0x10000 && i + 1 < n && hubcore::rd8(b, s + (uint32_t)i); i++) out[i] = (char)hubcore::rd8(b, s + (uint32_t)i);
  out[i] = 0;
}
// a DLC enemy's module object (0 when it isn't readable)
static uint32_t dll_of(uint8_t* b, uint32_t obj) {
  uint32_t d = gc::rd(b, obj + kDllObj);
  return d >= 0x10000 && hubcore::block_ok(b, d, 0x400) && hubcore::block_ok(b, d + kDllState, 0x80) ? d : 0;
}
// the class of an object: its vtable the class's own, or (proxy builds) the class's copy the Enemy Maker copies with
// settings get (hodproxy.cpp g_bcx.copy: the class's vtable but its think and first update)
static int class_of(uint8_t* b, uint32_t obj, const char* nm = "") {
  uint32_t vt = gc::rd(b, obj);
  if (vt == kStandIn) {   // (a DLC enemy: by its placed name, its module object there)
    uint32_t d = gc::rd(b, obj + kDllObj);
    if (!dll_of(b, obj)) return -1;
    for (int i = 0; i < kNumClasses; i++)
      if (kClasses[i].dll && !strcmp(kClasses[i].name, nm)) return i;
    return -1;
  }
  for (int i = 0; i < kNumClasses; i++) {
    if (kClasses[i].dll) continue;
    if (kClasses[i].vtable == vt) return i;
#ifdef ENEMYPATHS_HOST
    if (uint32_t cp = ep_copy_vtable(kClasses[i].name); cp && cp == vt) return i;
#endif
  }
  return -1;
}
// a row's name against the spawned record name: the same, or "<class>.*" for the Enemy Maker copies of a class (their
// installed names "<class>.<pp><k>"); cls: the class the object is, which a ".*" row must name
static bool name_match(const char* row, const char* nm) {
  if (!strcmp(row, "*")) return true;   // (a scripted enemy's row: any name at that spot; its record is AI-only)
  size_t n = strlen(row);
  if (n >= 2 && row[n - 2] == '.' && row[n - 1] == '*') return !strncmp(row, nm, n - 1) && nm[n - 1];
  return !strncmp(row, nm, 16);
}
static bool row_class_is(const char* row, int cls) {
  size_t n = strlen(kClasses[cls].name);
  return !strncmp(row, kClasses[cls].name, n) && (!row[n] || (row[n] == '.' && row[n + 1] == '*' && !row[n + 2]));
}
// (hodproxy.cpp bcx_think, through g_ep_ai_moved: an Enemy Maker copy's "extend" AI moved its enemy; from then on the
// path never steers it, as the AI writes its velocity itself)
static void note_ai_moved(uint32_t obj) {
  if (!InterlockedCompareExchange(&g_nrec, 0, 0)) return;
  bool first = false;
  AcquireSRWLockExclusive(&g_lock);
  for (int i = 0, n = (int)g_nrec; i < n; i++)
    if (g_rec[i].obj == obj && !g_rec[i].ai_moved) g_rec[i].ai_moved = true, first = true;
  ReleaseSRWLockExclusive(&g_lock);
  if (first && !InterlockedExchange(&g_logged_ai, 1))
    logf("enemy-paths: an Enemy Maker copy's AI moved it: its AI has it now, the path lets go");
}

// 0x8224C478, the spawn (r3 name, r4 x px, r5 y px; returns the handle): a placement matching a row of the running
// stage (this difficulty) is recorded, when its class is one a path may move
static void spawn(const hub::Next& next, void* ctx, uint8_t* b) {
  uint32_t np = (uint32_t)reg(ctx, 3);
  int32_t x = (int32_t)(uint32_t)reg(ctx, 4), y = (int32_t)(uint32_t)reg(ctx, 5);
  char nm[17] = {};
  for (int i = 0; i < 16 && np >= 0x10000; i++) {
    nm[i] = (char)hubcore::rd8(b, np + (uint32_t)i);
    if (!nm[i]) break;
  }
  next(ctx, b);
  uint32_t h = (uint32_t)reg(ctx, 3);
  if (!h || !g_ok) return;
  char st[32];
  stage_name(b, st, sizeof st);
  if (!st[0]) return;
  int diff = hubcore::rd8(b, kDifficulty);
  AcquireSRWLockExclusive(&g_lock);
  if (strcmp(st, g_stage)) {   // (another stage: the records of the one before go)
    snprintf(g_stage, sizeof g_stage, "%s", st);
    InterlockedExchange(&g_nrec, 0);
  }
  int hit = -1;
  for (int i = 0; i < g_nrows && hit < 0; i++) {
    const Row& r = g_rows[i];
    if (r.px == x && r.py == y && name_match(r.name, nm) && !strcmp(r.stage, st) && (r.diff < 0 || r.diff == diff))
      hit = i;
  }
  uint32_t obj = hit >= 0 ? gc::entity_of(b, h) : 0;
  int cls = obj ? class_of(b, obj, nm) : -1;
  if (cls >= 0 && !row_class_is(g_rows[hit].name, cls)) cls = -1;   // (a ".*" row: only its own class's copies)
  bool boss = obj && hubcore::rd8(b, obj + 0xEC);   // (made a boss, the boss byte: its room, intro and music)
  if (boss) cls = -1;
  if (cls >= 0 && kClasses[cls].dll && kClasses[cls].gate_off &&
      hubcore::rd8(b, gc::rd(b, obj + kDllObj) + kClasses[cls].gate_off))
    cls = -1;   // (a form a path doesn't take: the Phantom Bat's Giant)
  // AI-only (path_step): a copy whose AI replaces its class's, a copy with an AI on a class the hook has no row for,
  // or a scripted enemy's "*" row; never a boss
  int mode = -1;
#ifdef ENEMYPATHS_HOST
  if (obj) mode = ep_copy_mode(nm);
#endif
  bool ai = obj && !boss &&
            ((cls >= 0 && mode == 2) || (cls < 0 && (mode >= 1 || (hit >= 0 && !strcmp(g_rows[hit].name, "*")))));
  bool full = false;
  if (hit >= 0 && (cls >= 0 || ai)) {
    // (a slot whose handle is stale, or this object's again, is reused)
    int n = (int)g_nrec, s = -1;
    for (int i = 0; i < n && s < 0; i++)
      if (g_rec[i].obj == obj || gc::entity_of(b, g_rec[i].handle) != g_rec[i].obj) s = i;
    if (s < 0 && n < kMaxRec) s = n, InterlockedExchange(&g_nrec, n + 1);
    if (s >= 0) {
      const Path& p = g_paths[g_rows[hit].path];
      Rec& rc = g_rec[s];
      rc = Rec{};
      rc.handle = h, rc.obj = obj, rc.cls = cls, rc.path = g_rows[hit].path, rc.dir = 1, rc.best = 1e30f, rc.ai = ai;
      rc.dt = kFrameDt;
      // (it sets out for the point nearest its spawn; an AI-only one by x and y, its kind not known here)
      float bx = gc::rdf(b, obj + 88), by = gc::rdf(b, obj + 92), bd = 1e30f;
      for (int i = 0; i < p.n; i++) {
        bool fy = ai || kClasses[cls].flyer;
        float d = (p.x[i] - bx) * (p.x[i] - bx) + (fy ? (p.y[i] - by) * (p.y[i] - by) : 0.f);
        if (d < bd) bd = d, rc.wp = i;
      }
    } else {
      full = true;
    }
  }
  ReleaseSRWLockExclusive(&g_lock);
  if (boss && !InterlockedExchange(&g_logged_boss, 1))
    logf("enemy-paths: %s: placement %s (%d, %d) is a boss (its boss byte): left alone", st, nm, (int)x, (int)y);
  else if (hit >= 0 && cls < 0 && !ai && !InterlockedExchange(&g_logged_class, 1))
    logf("enemy-paths: %s: placement %s (%d, %d) has a path, but its class can't be moved along one: left alone", st, nm,
         (int)x, (int)y);
  if (full && !InterlockedExchange(&g_logged_full, 1))
    logf("enemy-paths: %d enemies on paths at once: the rest stand as the game places them", kMaxRec);
  if (hit >= 0 && (cls >= 0 || ai) && !full && !InterlockedExchange(&g_logged_rec, 1))
    logf("enemy-paths: %s: placement %s (%d, %d) recorded on path %d (%s)", st, nm, (int)x, (int)y,
         g_paths[g_rows[hit].path].id, ai ? "its own AI or script moves it" : kClasses[cls].name);
}

// the next point after wp along the path (dir changes on a there-and-back path); false: a "once" path ended
static bool advance(const Path& p, Rec& r) {
  int k = r.wp + r.dir;
  if (k >= 0 && k < p.n) return r.wp = k, true;
  if (p.mode == 0) return r.wp = r.dir > 0 ? 0 : p.n - 1, true;
  if (p.mode == 1) return r.dir = -r.dir, r.wp += r.dir, true;
  return false;
}

// One frame along path p for record r standing at (x, y), at sp px/s: the velocity toward its point in vx / vy (a
// flyer x and y, else x only) and that point in tx / ty; it pauses p.pause / 60 s at each point and goes on to the
// next when there, or when it made no progress for kStuckSecs (both timed by r.dt, the game's frame time). 1 moving, 0 waiting (its pause), 2 a "once" path ended.
// arrive: how near counts as there (a hop class's is about half its hop); frames: false for a hop class, whose
// progress is judged per hop (hop_tried), not per frame
static int step(Rec& r, const Path& p, float x, float y, bool flyer, float sp, float* vx, float* vy, float* tx,
                float* ty, float arrive = 4.f, bool frames = true) {
  *vx = *vy = 0.f, *tx = x, *ty = y;
  if (r.done) return 2;
  if (r.wait > 1e-4f) return r.wait -= r.dt, 0;   // (a pause of n 60ths: n calls at 60 fps)
  *tx = p.x[r.wp], *ty = p.y[r.wp];
  float dx = *tx - x, dy = flyer ? *ty - y : 0.f, d = sqrtf(dx * dx + dy * dy);
  if (d < arrive) {   // (there: pause, then the next point)
    r.wait = p.pause / 60.f, r.best = 1e30f, r.stuck = 0;
    if (!advance(p, r)) r.done = true;
    return r.done ? 2 : 0;
  }
  if (!frames) {
    *vx = dx / d * sp, *vy = dy / d * sp;
    return 1;
  }
  if (d < r.best - 1.f) r.best = d, r.stuck = 0;
  else if ((r.stuck += r.dt) > kStuckSecs + 1e-4f) {   // (no progress: a wall or a ledge the path didn't foresee)
    r.best = 1e30f, r.stuck = 0;
    if (!advance(p, r)) r.done = true;
  }
  *vx = dx / d * sp, *vy = dy / d * sp;
  return 1;
}
// A hop class about to hop toward its point, d away (room: its own room-ahead test passed): true to start the hop.
// kHopTries hops in a row that got no nearer, or refused for lack of room: on to the next point instead (as step's
// stuck rule; a "once" path then ends)
static bool hop_tried(Rec& r, const Path& p, float d, bool room) {
  if (room && d < r.best - 4.f) return r.best = d, r.tries = 0, true;
  if (++r.tries < kHopTries) return room;
  r.best = 1e30f, r.tries = 0;
  if (!advance(p, r)) r.done = true;
  return false;
}
// how near a hop class counts as at its point: about half a hop (as measured; 24 px before the first)
static float hop_arrive(const Rec& r) { return r.hop_len > 8.f ? fmaxf(12.f, 0.6f * r.hop_len) : 24.f; }
// the live record of obj (-1: none; a freed one's slot is cleared), under g_lock
static int find_rec(uint8_t* b, uint32_t obj) {
  for (int i = 0, n = (int)g_nrec; i < n; i++)
    if (g_rec[i].obj == obj) {
      if (gc::entity_of(b, g_rec[i].handle) == obj) return i;
      g_rec[i].obj = 0;   // (freed and the address reused)
      return -1;
    }
  return -1;
}
// The AI's `move path` (hodai_exe.h move 9) and hod.enemy_path, through g_ep_path_step: one frame along the path of a
// recorded object at its own position (speed 0: the path's own). Any record answers, whatever moves it: an AI-only one
// or an "extend" copy whose AI took it over (its first move hands it over: note_ai_moved)
static int path_step(uint8_t* b, uint32_t obj, double speed, bool fly, double* vx, double* vy) {
  *vx = *vy = 0;
  if (!InterlockedCompareExchange(&g_nrec, 0, 0)) return -1;
  AcquireSRWLockExclusive(&g_lock);
  int s = find_rec(b, obj);
  if (s < 0) {
    ReleaseSRWLockExclusive(&g_lock);
    return -1;
  }
  Rec& r = g_rec[s];
  const Path& p = g_paths[r.path];
  float x = gc::rdf(b, obj + 88), y = gc::rdf(b, obj + 92), fvx = 0.f, fvy = 0.f, tx, ty;
  float sp = speed > 0 && speed <= 4800 ? (float)speed : p.speed;
  int k = std::isfinite(x) && std::isfinite(y) ? step(r, p, x, y, fly, sp, &fvx, &fvy, &tx, &ty) : 0;
  const int wp = r.wp, npts = p.n;
  ReleaseSRWLockExclusive(&g_lock);
  if (k == 1) *vx = fvx, *vy = fvy;
  if (k == 1 && !InterlockedExchange(&g_logged_step, 1))
    logf("enemy-paths: an enemy's own AI or script walks its path (to point %d of %d)", wp + 1, npts);
  return k;
}
static int path_has(uint8_t* b, uint32_t obj) {
  if (!InterlockedCompareExchange(&g_nrec, 0, 0)) return 0;
  AcquireSRWLockExclusive(&g_lock);
  int s = find_rec(b, obj);
  ReleaseSRWLockExclusive(&g_lock);
  return s >= 0 ? 1 : 0;
}
// The picture for path_step's answer k (`move path`, hodai_exe.h move 9; -1: none to play). An AI that walks its path
// moved it with its class's own idle picture (the stand), so it slid (owed game test 303, 2026-12-05): its class's walk
// when it moves and its first sprite shows the stand, the stand when it waits there and the sprite shows the walk, as
// integrate plays them for a path it walks itself. A class the hook has no row for, a DLC or hop class, a copy whose own
// think is not in its idle state (extend: its own code draws that) and any other animation: nothing
static int path_anim(uint8_t* b, uint32_t obj, int k) {
  if (k < 0 || !InterlockedCompareExchange(&g_nrec, 0, 0)) return -1;
  AcquireSRWLockExclusive(&g_lock);
  int s = find_rec(b, obj), cls = s >= 0 ? g_rec[s].cls : -1;
  bool ai = s >= 0 && g_rec[s].ai;
  ReleaseSRWLockExclusive(&g_lock);
  if (cls < 0) return -1;
  const Class& c = kClasses[cls];
  if (c.dll || c.hop_state || c.walk_anim < 0 || c.stand_anim < 0 || c.walk_anim == c.stand_anim) return -1;
  if (!ai) {   // (an "extend" copy: its own think runs; only in its idle state)
    uint32_t st = gc::rd(b, obj + c.state_off);
    if (!(c.fn_idle ? st == c.fn_idle : st < 32 && (c.idle >> st & 1))) return -1;
  }
  uint32_t lo = gc::rd(b, obj + 264), hi = gc::rd(b, obj + 268);
  if (lo < 0x10000 || hi <= lo || hi - lo > 64 * 4) return -1;
  uint32_t spr = gc::rd(b, lo);
  if (spr < 0x10000 || !hubcore::block_ok(b, spr, 0x50)) return -1;
  int cur = hubcore::rd16(b, spr + 8);
  if (k == 1) return cur == c.stand_anim ? c.walk_anim : -1;
  return cur == c.walk_anim ? c.stand_anim : -1;
}

// the guest point the face helper reads (8 bytes of the feature's own block)
static uint32_t point_block(void* ctx, uint8_t* b) { return hub::block("enemy-paths", 16, ctx, b); }

static void play(void* ctx, uint8_t* b, uint32_t obj, int anim) {   // (the first sprite of +260, the class's own call)
  if (anim < 0) return;
  uint32_t lo = gc::rd(b, obj + 264), hi = gc::rd(b, obj + 268);
  if (lo < 0x10000 || hi <= lo || hi - lo > 64 * 4) return;
  uint32_t spr = gc::rd(b, lo);
  if (spr < 0x10000 || !hubcore::block_ok(b, spr, 0x50) || hubcore::rd16(b, spr + 8) == (uint16_t)anim) return;
  uint64_t a[5] = {spr, (uint64_t)anim, 1, 0, 1};
  double t = 0.0;
  hub::call(ctx, b, kFnSetAnim, a, 5, nullptr, &t);
}
static void face(void* ctx, uint8_t* b, uint32_t obj, float tx, float ty) {
  uint32_t pt = point_block(ctx, b);
  if (!pt) return;
  // (the helper turns +260's first sprite through its vt+0x70: only a sprite whose vt+0x70 is the leaf the tools know)
  uint32_t lo = gc::rd(b, obj + 264), hi = gc::rd(b, obj + 268), spr = lo >= 0x10000 && hi > lo ? gc::rd(b, lo) : 0;
  uint32_t vt = spr >= 0x10000 ? gc::rd(b, spr) : 0;
  if (!vt || gc::rd(b, vt + 0x70) != kFnSpriteFlipLeaf) {
    if (!InterlockedExchange(&g_logged_face, 1)) logf("enemy-paths: a sprite is not as read: that enemy is not turned");
    return;
  }
  gc::wrf(b, pt, tx), gc::wrf(b, pt + 4, ty);
  uint64_t a[2] = {obj, pt};
  hub::call(ctx, b, kFnFaceTo, a, 2);
}

// sprite i of +260 when its flip may be set (its vt+0x70 the flip leaf, a plain store: stw r4,0x30(r3)); 0: not
static uint32_t flip_sprite(uint8_t* b, uint32_t obj, uint32_t i) {
  uint32_t lo = gc::rd(b, obj + 264), hi = gc::rd(b, obj + 268);
  if (lo < 0x10000 || hi <= lo || (hi - lo) % 4 || (hi - lo) / 4 > 64 || hi - lo < 4 * (i + 1)) return 0;
  uint32_t p = gc::rd(b, lo + 4 * i);
  if (p < 0x10000 || !hubcore::block_ok(b, p, 0x34)) return 0;
  uint32_t vt = gc::rd(b, p);
  return vt >= 0x10000 && hubcore::block_ok(b, vt + 0x70, 4) && gc::rd(b, vt + 0x70) == kFnSpriteFlipLeaf ? p : 0;
}
// a flips class: facing right as drawn (sprite 0's flip), and turned as its own inline turn does
static bool flips_right(uint8_t* b, uint32_t obj, const Class& c) {
  uint32_t p = flip_sprite(b, obj, 0);
  return p ? gc::rd(b, p + 0x30) == c.flip_r : true;
}
static void flips_face(uint8_t* b, uint32_t obj, const Class& c, bool right) {
  uint32_t f = right ? c.flip_r : c.flip_l;
  bool any = false;
  for (uint32_t i = 0; i < 8; i++)
    if (c.flips_a >> i & 1)
      if (uint32_t p = flip_sprite(b, obj, i)) gc::wr(b, p + 0x30, f), any = true;
  if (any && c.xs_off && hubcore::block_ok(b, obj + c.xs_off, 4)) gc::wr(b, obj + c.xs_off, f);
  if (!any && !InterlockedExchange(&g_logged_face, 1)) logf("enemy-paths: a sprite is not as read: that enemy is not turned");
}

// a DLC enemy's parts (begin, count; at most 16)
static int dll_parts(uint8_t* b, uint32_t d, uint32_t* first) {
  uint32_t lo = gc::rd(b, d + 696), hi = gc::rd(b, d + 700);
  if (lo < 0x10000 || hi <= lo || (hi - lo) % 132 || (hi - lo) / 132 > 16 || !hubcore::block_ok(b, lo, hi - lo)) return 0;
  return *first = lo, (int)((hi - lo) / 132);
}
// facing right (true) as its own code would read it: its side float, else part 0's flip
static bool dll_right(uint8_t* b, uint32_t d, const Class& c) {
  if (c.side_off) return gc::rdf(b, d + c.side_off) > 0.f;
  uint32_t p;
  return dll_parts(b, d, &p) ? gc::rd(b, p + 48) == c.flip_r : true;
}
// turned as its own turn does: every part's flip, and its side float
static void dll_face(uint8_t* b, uint32_t d, const Class& c, bool right) {
  uint32_t p;
  int n = dll_parts(b, d, &p);
  for (int i = 0; i < n; i++) gc::wr(b, p + 132 * i + 48, right ? c.flip_r : c.flip_l);
  if (c.side_off) gc::wrf(b, d + c.side_off, right ? 1.f : -1.f);
}
// part 0's animation, as the library's SetAnim stores it (looped, speed 1)
static void dll_play(uint8_t* b, uint32_t d, int anim) {
  uint32_t p;
  if (anim < 0 || !dll_parts(b, d, &p) || gc::rd(b, p) == (uint32_t)anim) return;
  gc::wrf(b, p + 84, 1.f);
  gc::wr(b, p, (uint32_t)anim);
  hubcore::wr8(b, p + 43, 1);
  hubcore::wr8(b, p + 40, 0);
  hubcore::wr8(b, p + 28, 1);
}

// the integrate's dt (f1: it moves the enemy by velocity * f1); one that can't be a frame's: kFrameDt
static float frame_dt(void* ctx) {
  double d;
  memcpy(&d, (uint8_t*)ctx + kCtxF1, 8);
  return std::isfinite(d) && d > 0.0 && d <= 0.25 ? (float)d : kFrameDt;
}
// 0x82241F10, the integrate (r3 the object): a recorded object whose class is idle moves by the path's velocity for
// this call; the class's own velocity is put back after it
static void integrate(const hub::Next& next, void* ctx, uint8_t* b) {
  if (!InterlockedCompareExchange(&g_nrec, 0, 0)) return next(ctx, b);   // (gate 3: nothing recorded)
  uint32_t obj = (uint32_t)reg(ctx, 3);
  AcquireSRWLockExclusive(&g_lock);
  int s = find_rec(b, obj);
  if (s < 0) {   // (not ours, or freed and the address reused)
    ReleaseSRWLockExclusive(&g_lock);
    return next(ctx, b);
  }
  Rec& r = g_rec[s];
  r.dt = frame_dt(ctx);   // (every frame, AI-only ones too: path_step's timers run on it)
  if (r.ai) {   // (AI-only: its AI or script moves it, through path_step)
    ReleaseSRWLockExclusive(&g_lock);
    return next(ctx, b);
  }
  const Class& c = kClasses[r.cls];
  const Path& p = g_paths[r.path];
  uint32_t dm = c.dll ? dll_of(b, obj) : 0;
  if (c.dll && (!dm || (c.gate_off && hubcore::rd8(b, dm + c.gate_off)))) {   // (its module object gone, or a form
    // a path doesn't take set after its spawn: not steered)
    ReleaseSRWLockExclusive(&g_lock);
    return next(ctx, b);
  }
  uint32_t state = gc::rd(b, (c.dll ? dm : obj) + c.state_off);
  bool alive = !hubcore::rd8(b, obj + 466);
  bool idle_state = c.fn_idle ? state == c.fn_idle : state < 32 && (c.idle >> state & 1);
  bool idle = alive && !(c.flag_off && hubcore::rd8(b, obj + c.flag_off)) && idle_state;
  if (c.hop_state && r.hopping) {
    if (alive && state == c.hop_state) {   // (its own hop, started for the path: the game's code runs it)
      ReleaseSRWLockExclusive(&g_lock);
      return next(ctx, b);
    }
    r.hopping = false;   // (the hop is over: how far it went, for the next arrival)
    float len = fabsf(gc::rdf(b, obj + 88) - r.hop_x0);
    if (idle && std::isfinite(len) && len > 4.f && len < 400.f) r.hop_len = r.hop_len > 0.f ? (r.hop_len + len) / 2 : len;
  }
  if (!idle && !r.seen_idle) {   // (a class's one-frame start state, e.g. the Minotaur's 0: not a wake)
    ReleaseSRWLockExclusive(&g_lock);
    return next(ctx, b);
  }
  if (!idle) {
    bool first = !r.woke;
    r.woke = true;
    r.walking = false;   // (its own wake plays its own animation: nothing is put back)
    // (a class with its own sight test, awake for good by its flag: lost for kLoseSecs with Resume on -> the flag
    // cleared between its moves, so it is idle again and back on its path; its idle sets the flag again on sight)
    bool watch = alive && c.fn_sight && c.flag_off && p.resume && !r.done && !r.ai_moved;
    const uint32_t handle = r.handle;
    ReleaseSRWLockExclusive(&g_lock);
    if (first && !InterlockedExchange(&g_logged_wake, 1))
      logf("enemy-paths: a %s left its idle state (%u): the game's own AI has it now", c.name, (unsigned)state);
    if (watch) {
      uint64_t a[1] = {obj}, seen = 1;
      bool ok = hub::call(ctx, b, c.fn_sight, a, 1, &seen);
      bool cleared = false;
      AcquireSRWLockExclusive(&g_lock);
      int s2 = gc::entity_of(b, handle) == obj ? find_rec(b, obj) : -1;
      if (s2 >= 0 && ok) {
        Rec& q = g_rec[s2];
        q.lost = (seen & 0xFF) ? 0.f : q.lost + q.dt;
        if (q.lost >= kLoseSecs - 1e-4f && idle_state && hubcore::rd8(b, obj + c.flag_off)) {
          hubcore::wr8(b, obj + c.flag_off, 0);
          q.lost = 0, cleared = true;
        }
      }
      ReleaseSRWLockExclusive(&g_lock);
      if (cleared && !InterlockedExchange(&g_logged_lost, 1))
        logf("enemy-paths: a %s lost the player for %d s: back to its path", c.name, (int)kLoseSecs);
    }
    return next(ctx, b);
  }
  r.seen_idle = true;
  if (r.done || r.ai_moved || (r.woke && (!p.resume || c.no_resume))) {
    ReleaseSRWLockExclusive(&g_lock);
    return next(ctx, b);
  }
  if (r.woke) r.woke = false, r.best = 1e30f, r.stuck = 0, r.tries = 0, r.lost = 0;   // (idle again: back on the path)
  if (c.hop_state) {   // (no velocity: its own hop, started at its idle loop's end as its own idle starts one)
    float hx = gc::rdf(b, obj + 88), hy = gc::rdf(b, obj + 92), hvx, hvy, htx, hty;
    if (!std::isfinite(hx) || !std::isfinite(hy)) {
      ReleaseSRWLockExclusive(&g_lock);
      return next(ctx, b);
    }
    int k = step(r, p, hx, hy, false, p.speed, &hvx, &hvy, &htx, &hty, hop_arrive(r), false);
    uint32_t lo = gc::rd(b, obj + 264), spr = lo >= 0x10000 ? gc::rd(b, lo) : 0;
    bool loop_end = spr >= 0x10000 && hubcore::block_ok(b, spr, 0x50) && !hubcore::rd8(b, spr + 74);
    const uint32_t handle = r.handle;
    ReleaseSRWLockExclusive(&g_lock);
    if (k == 1 && loop_end) {
      // (facing away: turned now and the hop waits for the next loop's end, since its side and its room test read
      // the sprite's flip as its next think finds it)
      if (fabsf(htx - hx) > 1.f && (htx > hx) != (gc::rdf(b, obj + 120) > 0.f)) {
        face(ctx, b, obj, htx, hy);
      } else {
        uint64_t a[2] = {obj, 1}, room = 0;
        bool ok = hub::call(ctx, b, c.fn_room, a, 2, &room);
        bool go = false;
        AcquireSRWLockExclusive(&g_lock);
        int s2 = gc::entity_of(b, handle) == obj ? find_rec(b, obj) : -1;
        if (s2 >= 0 && ok && hop_tried(g_rec[s2], p, fabsf(htx - hx), (room & 0xFF) != 0)) {
          Rec& q = g_rec[s2];
          gc::wr(b, obj + c.state_off, c.hop_state);
          gc::wr(b, obj + c.step_off, 0);
          q.hopping = true, q.hop_x0 = hx, go = true;
        }
        ReleaseSRWLockExclusive(&g_lock);
        if (go && !InterlockedExchange(&g_logged_hop, 1))
          logf("enemy-paths: a %s hops along its path (its own hop)", c.name);
      }
    }
    return next(ctx, b);
  }
  float x = gc::rdf(b, obj + 88), y = gc::rdf(b, obj + 92), vx, vy, tx, ty;
  int k = step(r, p, x, y, c.flyer, p.speed, &vx, &vy, &tx, &ty);
  bool moving = k == 1, turn = false;
  int anim = -1;
  if (moving) {
    // (turned only when it faces away: +120 > 0 is facing right, as the face helper writes it; a DLC enemy by its own,
    // a flips class by its first sprite's flip)
    bool right = c.dll ? dll_right(b, dm, c) : c.flips_a ? flips_right(b, obj, c) : gc::rdf(b, obj + 120) > 0.f;
    bool can = c.dll ? c.part_turn : c.flips_a ? true : c.face;
    turn = can && fabsf(tx - x) > 1.f && (tx > x) != right;
    if (!r.walking) anim = c.walk_anim, r.walking = true;
  } else {
    anim = r.walking ? c.stand_anim : -1, r.walking = false;
  }
  const uint32_t handle = r.handle;
  const int wp = r.wp, npts = p.n;
  ReleaseSRWLockExclusive(&g_lock);
  if (c.dll) {
    if (turn) dll_face(b, dm, c, tx > x);
    dll_play(b, dm, anim);
  } else {
    if (turn) {
      if (c.flips_a) flips_face(b, obj, c, tx > x);
      else face(ctx, b, obj, tx, c.flyer ? ty : y);
    }
    play(ctx, b, obj, anim);
  }
  float ovx = gc::rdf(b, obj + 128), ovy = gc::rdf(b, obj + 132);
  gc::wrf(b, obj + 128, vx);
  if (c.flyer) gc::wrf(b, obj + 132, vy);
  next(ctx, b);
  if (gc::entity_of(b, handle) == obj) {   // (the class's own velocity back: its code never sees the path's)
    gc::wrf(b, obj + 128, ovx);
    if (c.flyer) gc::wrf(b, obj + 132, c.rest_vy ? 0.f : ovy);
  }
  if (moving && !InterlockedExchange(&g_logged_move, 1))
    logf("enemy-paths: a %s walks its path (to point %d of %d)", c.name, wp + 1, npts);
}
}  // namespace enemypaths
