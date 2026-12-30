// bossrules.h: the engine kind boss_rules (docs/research/MULTI_BOSS.md §5): a level's Target tags at the stage start
// and the enemies that must all be beaten before the stage clears. The Mod Loader writes the rows from the installed
// chapters into HOD_FEATURE_DATA\kinds\boss_rules.txt; hub feature "boss-rules" (named by the loader when the file has
// rows). Hub builds (-DHOD_FEATURE_HUB=1) only. Nothing here knows an enemy, class or mod: rows name placements.
//
// The game's rules (static reading of v0.6.0, MULTI_BOSS.md §3-4): the spawn 0x8224C478 (r3 the placement's 16-byte
// name, r4 x px, r5 y px, r6 facing, r7 flags; returns the handle) makes the first enemy whose boss byte +236 is set
// the stage's boss: enemy manager [0x8291D8F4] +652. The HUD flow object (0x82479998, state +0x20) binds its one
// Target tag to +652 in state 8 and makes the camera pan (which reads +652 in its state 0); state 9 runs the pan and
// goes to 10 when it is done. The stage update 0x825950B0 clears the stage (flags |= 0x80, message 533 to the boss
// chest) when +652 is a live handle whose object's +467 is set.
//
// File ("kinds 1", then rows; x and y as the stage file's enemy record holds them, which the editor's placements
// keep: x = record x, the spawn gets x >> 1; y's low 14 bits, 0x2000 the sign):
//   tag <stage> <x> <y> <name>    the placement gets a Target tag in the intro (row order)
//   need <stage> <x> <y> <name>   the placement must be beaten (stale handle, +466 dying or +467 defeated)
//   tag:n / need:n, tag:h / need:h   the same, only on Normal / only on Hard (each difficulty has its own placements:
//                                 the game's difficulty byte GameData 0x82933588 +4036, 0 Normal, 1 Hard)
//   name "*": any name at that position (an enemy made from scratch, named at install)
//   gate <stage> <x> <y> <name> <id>   (gate:n / gate:h too; a file with gate rows starts "kinds 2") the placement is
//                                 one of the enemies enemy-switch group <id> (1-255) waits for (ENEMY_GATES.md)
//   boss <stage> <x> <y> <name>   (boss:n / boss:h too; a file with boss rows starts "kinds 3", which a proxy with
//                                 kBossMark reads) the placement is the stage's boss (ANY_ENEMY_BOSS.md §5): a tag
//                                 row and a need row at once, plus the boss music and the boss byte below
// Stage boss rows (ANY_ENEMY_BOSS.md §5 P1-P3; static reading of v0.6.0, not yet game-checked: AB-2..AB-6):
//   boss byte   (P2) the spawn's factory has made the object and the spawn calls the HP setter sub_82240538(obj,
//               record) (return 0x8224C74C): for a boss row's placement whose object has no boss byte yet, +236 = 1
//               first, so the setter gives it the boss HP and attack scaling and the spawn (0x8224C870) makes it the
//               boss slot if it is the first. Not for the stand-in (its module decides) or Bone Pillar (honeb: as a
//               boss its update helper 82241300 would stop applying its pending damage +576). Its art stays enemy/:
//               the class's first update (vt+8, e.g. dula00 823014C0 -> 82240B88) loads it through the art loader
//               82242170, which builds data/opd/boss/<name>/ while +236 is set; art_folder below clears the byte for
//               that one call on the objects given it here (stock dula00 and brau have art only in enemy/:
//               B-proxy-stock-dula-boss-art; the exe bosses whose own code sets the byte keep boss/). R1: the other readers of +236 are boss achievements
//               (82247990, 82248CA0, 8224DBE0), Dracula's minion sweep 8224C2B0 (bosses are kept) and the stand-in's
//               damage path 82253B50. Only for a class on the allow-list bossbyte.h (Dullahan, game-tested, and the
//               exe bosses, whose own code applies their pending damage) or a copy of one: the base update 82241300
//               (vt+20 of nearly every exe class) skips the pending damage while +236 is set, so such an object never
//               loses HP [game 2026-12-06 AB-1/AB-2: a Zombie copy and a Skeleton kept full HP through ~180 hits].
//               Every other class keeps its own byte: normal HP scaling and no boss slot; the boss row's tag, need and
//               music still apply.
//   music       (P1) once per stage run, when a player stands in the map area (the stage cell's high byte, as the
//               exe bosses' sub_823C3150 reads it) of a live boss row's object whose class has no boss music of its
//               own (not the stand-in, not one of the 9 exe boss classes or a copy of one: matched by the vtable's
//               first slot +0): the game's switch sub_82599F08(0), the boss slot (an empty bgm_boss is the stage's own
//               track: nothing changes). An object in map area 0 (no areas): a player within 400 x 240 px [guess].
//               When every boss row is beaten after that: music manager +36 = 1, the fade the bosses write.
//   left        (P3) a need or boss row stays beaten for the run once seen dying (+466) or defeated (+467), also if
//               it respawns. A handle that goes stale without that ("left without dying": out of the map, a
//               despawn, Dracula's sweep) is logged; a need row counts it as beaten (as before), a boss row does not.
//   Survival    (game state 0x82933588 +0xFB8 == 2): boss_rules does nothing (the rows are keyed by the stage name,
//               and Survival runs the list's index-0 stage).
// Enemy-switch groups (hooks on the game's own enemySwitch, vtable 821E6118; GIMMICK_PARAMS.md "enemySwitch"): the
// switch's parameter reader (8238F070, r6 the words) reads word 0 only; word 1 = 0x4547xxxx ("EG", id) marks the switch
// as group id's. Its update (8238F0A8) normally finds the nearest live enemy in its room (8224D840) and, once that
// handle is stale, +23 or +466, sets +260; its step (8238F288) then sends its linked gimmicks the trigger or on/off and
// tells the other players. For a group switch with rows in the running stage (this difficulty): the game's update is
// not run while any row's placement is unrecorded or not yet beaten (a row stays beaten once seen beaten this run); once
// all are, the update runs with +244 = 1 (searched) and +256 = 0 (its enemy gone), so the game's own code fires it. No
// rows in this stage: the game's own switch (the nearest enemy).
// What it does:
//   spawn       a placement matching a row of the running stage: the row keeps the handle (the latest spawn)
//   stage clear with need rows: until every one is beaten, the +652 holder's +467 reads 0 to the game's call; once
//               all are, the call sees a live +652 whose +467 is 1 (the holder, else for that call another live
//               object: a recorded one, an enemy of this run, a player); everything written is put back after
//   intro       a stage with rows and no tag recorded: +652 is 0 for the intro (the game's no-boss intro: no Target,
//               the pan goes to the player), so an untagged required boss stays secret;
//               with tag rows recorded: +652 is the first tag's handle when state 8 runs; when state 9 ends, the next
//               tag's handle goes in +652 and the state goes back to 8 (a new pan, the tag bound again); after the
//               last one +652 gets its own value back
//   secret      a need row without a tag whose object has the boss byte +236 (an exe boss or a copy; not the
//               stand-in) keeps the shared base "frozen" byte +544 set (written at its spawn and every stage update)
//               until a player first stands in its map area (as P1), then +544 = 0 once (B-proxy-puppet-master-not-
//               secret, static reading 2026-12-08, RE_185_PUPPET_INTRO): while +544 is set the base think 822417E0
//               skips vt+112 and the base update 82241300 skips its whole step, so a boss that wakes itself at the
//               stage start (the Puppet Master's vt+28: +279 = 1 once the camera zoom is 1.0, then state 4, his
//               entrance close-up wherever he stands) stays asleep and plays it when a player reaches him. Bosses woken
//               by their room (vt+84) are asleep there anyway. Again for a respawn or a new run.
#pragma once
#include "hubcore.h"
#include "gamecore.h"
#include "musicstate.h"
#include "bossbyte.h"   // (the one list of classes that get the boss byte: P2 here, the tools' copy path and notes)
namespace bossrules {
constexpr uint32_t kEnemyMgr = 0x8291D8F4;   // (the stage manager, the music manager, the stage world and the player list: gcfacts.h)
constexpr uint32_t kSlot = 652, kDying = 466, kBeaten = 467;
constexpr uint32_t kDifficulty = 0x82933588 + 4036;   // (GameData: 0 Normal, 1 Hard)
constexpr int kMaxRows = 256;
struct Row {
  bool need;              // (a need or boss row)
  bool tag;               // (a tag or boss row)
  bool boss;              // (a boss row: tag + need + music + boss byte)
  bool died;              // (a need / boss row: seen dying or defeated in this run; under g_lock)
  bool gone_said;         // (its "left without dying" is logged for this handle; under g_lock)
  int8_t diff;            // (-1 both difficulties, 0 Normal only, 1 Hard only)
  char stage[32];
  int32_t px, py;         // (what the spawn gets: x >> 1, y's low 14 bits sign-extended)
  char name[17];
  uint32_t handle;        // (the latest spawn's, 0 none; under g_lock)
  uint32_t gen;           // (the stage run it was recorded in)
  uint16_t gate;          // (a gate row's enemy-switch group 1-255; 0 tag and need rows)
  bool down;              // (a gate row: seen beaten in this run; under g_lock)
  bool woke;              // (a secret row's held boss: a player reached it, +544 given back; under g_lock)
  bool held;              // (a secret row's boss: +544 held for this handle; under g_lock)
};
constexpr uint32_t kSwitchVtable = 0x821E6118;   // (enemySwitch's)
constexpr uint32_t kGateMagic = 0x4547;          // ("EG": word 1's high half)
// The Mod Loader looks for this text in the DLL before it writes gate rows or "switched" mirror tags (kinds.GATES_MARK)
static const char kGatesMark[] = "hodgates 1";
// ... and this one before it writes boss rows ("kinds 3"; bossrules.BOSS_MARK); an older proxy gets tag + need rows
static const char kBossMark[] = "hodboss 1";
constexpr uint32_t kGameState = 0x82933588, kModeOff = 0xFB8;   // (+0xFB8: 1 co-op, 2 Survival)
constexpr uint32_t kFnMusicSwitchBoss = 0x82599F08;
constexpr uint32_t kFnHpSetter = 0x82240538, kHpSetterRet = 0x8224C74C;   // (the spawn's HP setter call returns there)
constexpr uint32_t kFnArtLoader = 0x82242170;   // (r3 the enemy, r4 its name: "data/opd/" + boss/ or enemy/ by +236)
constexpr uint32_t kStandinVt = 0x821E1960, kHonebVt = 0x821E4450;
// the base update sub_82241300 (vt+20 of 54 of the 56 exe classes, Dullahan and 8 of the 9 boss classes too): with +236
// set it jumps past the pending damage +576 -> HP +152 and the status effects (0x82241340 lbz +0xEC; bne 0x82241744).
// P2 gives the byte only to the classes of bossbyte::kAllow (the exe bosses apply their damage in their own code)
constexpr uint32_t kBaseUpdate = 0x82241300;
// the 9 exe boss classes (type-10 senders; each starts its own boss music): fafni, last, death, brau, puppet, x1dr00,
// x1dr01, DRA3, asyu (work/re notes_enemy_flags/classes.txt)
static const uint32_t kBossClassVt[] = {0x821E2658, 0x821E2748, 0x821E2C68, 0x821E1F38, 0x821E29E0,
                                        0x821E1AE8, 0x821E22E0, 0x821E2478, 0x821E1CD8};
static Row g_rows[kMaxRows];
static int g_nrows;
static bool g_loaded, g_ok;
static SRWLOCK g_boot_lock = SRWLOCK_INIT, g_lock = SRWLOCK_INIT;
static volatile LONG g_logged_rec, g_logged_hold, g_logged_clear, g_logged_tag, g_logged_carry, g_logged_hud;

static int32_t spawn_x(uint32_t x) { return (int32_t)(int16_t)(uint16_t)x >> 1; }   // (lha, srawi 1)
static int32_t spawn_y(uint32_t y) {   // (the placer: low 14 bits; bit 0x2000 set: | 0xC000, then extsh)
  uint32_t v = y & 0x3FFF;
  if (y & 0x2000) v |= 0xC000;
  return (int32_t)(int16_t)(uint16_t)v;
}
static bool parse(const std::string& text, char* why, size_t whyn) {
  g_nrows = 0;
  size_t pos = 0;
  int line_no = 0;
  while (pos < text.size()) {
    size_t e = text.find('\n', pos);
    std::string ln = text.substr(pos, (e == std::string::npos ? text.size() : e) - pos);
    pos = e == std::string::npos ? text.size() : e + 1;
    line_no++;
    if (!ln.empty() && ln.back() == '\r') ln.pop_back();
    auto fail = [&](const char* w) { return snprintf(why, whyn, "line %d: %s", line_no, w), g_nrows = 0, false; };
    if (line_no == 1) {
      if (ln != "kinds 1" && ln != "kinds 2" && ln != "kinds 3")
        return fail("the file does not start with \"kinds 1\", \"kinds 2\" or \"kinds 3\"");
      continue;
    }
    if (ln.find_first_not_of(' ') == std::string::npos) continue;
    char k[8], st[40], nm[24];
    unsigned x = 0, y = 0, gid = 0;
    int n = 0;
    bool gate = !strncmp(ln.c_str(), "gate", 4);
    if (gate ? sscanf(ln.c_str(), "%7s %39s %u %u %23s %u %n", k, st, &x, &y, nm, &gid, &n) != 6
             : sscanf(ln.c_str(), "%7s %39s %u %u %23s %n", k, st, &x, &y, nm, &n) != 5)
      return fail("not \"tag|need|boss[:n|:h] <stage> <x> <y> <name>\" or \"gate[:n|:h] <stage> <x> <y> <name> <id>\"");
    if ((size_t)n != ln.size()) return fail("a row has more fields");
    if (gate && (gid < 1 || gid > 255)) return fail("a gate row's id is 1-255");
    int8_t diff = -1;
    if (char* c = strchr(k, ':')) {
      if (!strcmp(c, ":n")) diff = 0;
      else if (!strcmp(c, ":h")) diff = 1;
      else return fail("a row's difficulty is :n or :h");
      *c = 0;
    }
    bool boss = !strcmp(k, "boss"), need = boss || !strcmp(k, "need"), tag = boss || !strcmp(k, "tag");
    if (!need && !tag && strcmp(k, "gate")) return fail("a row is tag, need, boss or gate");
    if (strlen(st) > 31 || strlen(nm) > 16) return fail("a stage name is at most 31 characters, an enemy name 16");
    if (x > 0xFFFF || y > 0xFFFF) return fail("x and y are 0-65535 (the stage file's record)");
    if (g_nrows >= kMaxRows) return fail("more than 256 rows");
    Row& r = g_rows[g_nrows++];
    r = Row{};
    r.need = need;
    r.tag = tag;
    r.boss = boss;
    r.gate = (uint16_t)(gate ? gid : 0);
    r.diff = diff;
    snprintf(r.stage, sizeof r.stage, "%s", st);
    snprintf(r.name, sizeof r.name, "%s", nm);
    r.px = spawn_x(x);
    r.py = spawn_y(y);
  }
  if (!g_nrows) return snprintf(why, whyn, "the file has no rows"), false;
  return true;
}
static bool ready() {
  AcquireSRWLockExclusive(&g_boot_lock);
  if (!g_loaded) {
    g_loaded = true;
    std::string text;
    char why[200];
    int r = hub::kind_text("boss_rules.txt", text);
    if (r == 0) logf("kinds: boss_rules off (no boss_rules.txt)");
    else if (r < 0) logf("kinds: boss_rules off (boss_rules.txt can't be read or is over 1 MB)");
    else if (!parse(text, why, sizeof why)) logf("kinds: boss_rules off (boss_rules.txt %s)", why);
    else {
      int needs = 0, gates = 0, bosses = 0;
      for (int i = 0; i < g_nrows; i++)
        bosses += g_rows[i].boss, needs += g_rows[i].need && !g_rows[i].boss, gates += g_rows[i].gate != 0;
      logf("kinds: boss_rules on (%d tag rows, %d need rows, %d boss rows, %d gate rows; %s, %s)",
           g_nrows - needs - gates - bosses, needs, bosses, gates, kGatesMark, kBossMark);
      g_ok = true;
    }
  }
  bool ok = g_ok;
  ReleaseSRWLockExclusive(&g_boot_lock);
  return ok;
}
static bool boot() { return ready(); }   // (hub Spec::when of every row)
static bool boot_boss() {   // (the HP setter's row: only with boss rows)
  if (!ready()) return false;
  for (int i = 0; i < g_nrows; i++)
    if (g_rows[i].boss) return true;
  return false;
}
static bool survival(uint8_t* b) { return gc::rd(b, kGameState + kModeOff) == 2; }

// the running stage's name (the stage list manager +12 into its list +0xCC/+0xD0, entry +0x10), "" between stages
static void stage_name(uint8_t* b, char* out, size_t n) {
  out[0] = 0;
  uint32_t mgr = gc::global(b, gc::G::stage_manager);
  if (mgr < 0x10000 || !hubcore::block_ok(b, mgr, 0xD4)) return;
  uint32_t idx = gc::get(b, gc::F::stage_manager_stage_index, mgr), lo = gc::rd(b, mgr + 0xCC), hi = gc::rd(b, mgr + 0xD0);
  if (lo < 0x10000 || hi < lo || (hi - lo) / 4 > 256 || idx >= (hi - lo) / 4) return;
  uint32_t e = gc::rd(b, lo + 4 * idx), s = e >= 0x10000 && hubcore::block_ok(b, e, 0x14) ? gc::rd(b, e + 0x10) : 0;
  size_t i = 0;
  for (; s >= 0x10000 && i + 1 < n && hubcore::rd8(b, s + (uint32_t)i); i++) out[i] = (char)hubcore::rd8(b, s + (uint32_t)i);
  out[i] = 0;
}
// the stage run: bumped when the stage name changes. A replay or retry of the same stage keeps it: while the HUD is
// before its intro (state < 8, hud()) the rows' freed handles of the run before are forgotten, and each spawn
// overwrites its row's handle
static uint32_t g_gen = 1;
static uint32_t g_run = 1;   // (bumped with g_gen and at hud()'s new-run reset: the boss music's run)
static char g_stage[32];
// the latest enemies spawned in the stage run (any placement): carriers for the clear when every recorded one is gone
constexpr int kRing = 64;
static uint32_t g_ring[kRing], g_ring_gen;
static int g_ring_n;

// the same class as the vtable ref: ref itself, or a copy of it (the base clones copy a vtable and change only its +8
// and +112 slots: the first slot +0 stays the class's. Checked on v0.6.0's image: +0 is the only slot whose value
// is unique to each of the 9 boss classes, honeb and the stand-in; +20 is the shared 82241300 in 54 classes)
static bool same_class(uint8_t* b, uint32_t vt, uint32_t ref) {
  if (vt == ref) return true;
  uint32_t u = vt >= 0x10000 && hubcore::block_ok(b, vt, 4) ? gc::rd(b, vt) : 0;
  return u && u == gc::rd(b, ref);
}
// the class starts its own boss music: the stand-in (its module's +62) or one of the 9 exe boss classes
static bool own_music(uint8_t* b, uint32_t o) {
  uint32_t vt = gc::rd(b, o);
  if (same_class(b, vt, kStandinVt)) return true;
  for (uint32_t v : kBossClassVt)
    if (same_class(b, vt, v)) return true;
  return false;
}

// P2: the class (or a copy of it) is on the allow-list bossbyte.h
static bool boss_byte_class(uint8_t* b, uint32_t vt) {
  for (const bossbyte::Entry& e : bossbyte::kAllow)
    if (same_class(b, vt, e.vt)) return true;
  return false;
}
// P2: the thread whose spawn is placing a boss row's placement now (0 none); the HP setter's hook gives that object the
// boss byte. (A spawn inside a spawn sets its own value and puts the outer one back.)
static volatile DWORD g_p2_thread;
static volatile LONG g_logged_p2, g_logged_p2_skip, g_logged_p2_base, g_logged_gone, g_logged_music, g_logged_fade,
    g_logged_survival, g_logged_music_wait, g_logged_music_fail;

static void hold_secret(uint8_t* b);   // (below: the secret rows' boss stays asleep until found)
// 0x8224C478, the spawn: record a row's placement
static void spawn(const hub::Next& next, void* ctx, uint8_t* b) {
  uint32_t np = (uint32_t)reg(ctx, 3);
  int32_t x = (int32_t)(uint32_t)reg(ctx, 4), y = (int32_t)(uint32_t)reg(ctx, 5);
  if (!g_ok) return next(ctx, b);
  if (survival(b)) {   // (Survival: the rows' stage name is the index-0 stage's; boss_rules stays out)
    if (!InterlockedExchange(&g_logged_survival, 1)) logf("boss-rules: Survival: the rows do nothing");
    return next(ctx, b);
  }
  char nm[17] = {};
  for (int i = 0; i < 16 && np >= 0x10000; i++) {
    nm[i] = (char)hubcore::rd8(b, np + (uint32_t)i);
    if (!nm[i]) break;
  }
  char st[32];
  stage_name(b, st, sizeof st);
  auto match = [&](const Row& r) {
    return r.px == x && r.py == y && (!strcmp(r.name, "*") || !strncmp(r.name, nm, 16)) && !strcmp(r.stage, st);
  };
  bool p2 = false;
  if (st[0]) {
    int diff = hubcore::rd8(b, kDifficulty);
    AcquireSRWLockShared(&g_lock);
    for (int i = 0; i < g_nrows && !p2; i++)
      p2 = g_rows[i].boss && (g_rows[i].diff < 0 || g_rows[i].diff == diff) && match(g_rows[i]);
    ReleaseSRWLockShared(&g_lock);
  }
  DWORD outer = g_p2_thread;
  g_p2_thread = p2 ? GetCurrentThreadId() : 0;
  next(ctx, b);
  g_p2_thread = outer;
  uint32_t h = (uint32_t)reg(ctx, 3);
  if (!h || !st[0]) return;
  AcquireSRWLockExclusive(&g_lock);
  if (strcmp(st, g_stage)) snprintf(g_stage, sizeof g_stage, "%s", st), g_gen++, g_run++;
  if (g_ring_gen != g_gen) g_ring_gen = g_gen, g_ring_n = 0;
  g_ring[g_ring_n++ % kRing] = h;
  int hits = 0;
  for (int i = 0; i < g_nrows; i++) {
    Row& r = g_rows[i];
    if (match(r)) {
      // (beaten in another stage run: not this one's; a retry: hud()'s reset. A respawn in this run stays beaten)
      if (r.gen != g_gen) r.down = false, r.died = false, r.woke = false, r.held = false;
      if (r.handle != h) r.gone_said = false, r.woke = false, r.held = false;
      r.handle = h, r.gen = g_gen, hits++;
    }
  }
  ReleaseSRWLockExclusive(&g_lock);
  if (hits && !InterlockedExchange(&g_logged_rec, 1))
    logf("boss-rules: %s: placement %s (%d, %d) recorded (handle %08X)", st, nm, (int)x, (int)y, (unsigned)h);
  if (hits) hold_secret(b);   // (before its first think: a self-waking boss waits from its first frame)
}

// the rows of the running stage run: needs (recorded or not) and the recorded tags in row order
struct View {
  int rows, needs, needs_rec;   // (rows: this stage's rows on this difficulty)
  bool all_beaten;
  int bosses;                   // (boss rows; bosses_beaten: every one recorded and beaten)
  bool bosses_beaten;
  uint32_t live[kMaxRows];   // (recorded handles still live: carriers for the clear)
  int nlive;
  uint32_t tags[kMaxRows];
  int ntags;
  uint32_t music[kMaxRows];  // (boss rows' live objects, not beaten, whose class has no boss music of its own)
  int nmusic;
};
// a need / boss row (recorded in this run): beaten once seen dying or defeated (kept for the run); a stale handle
// never seen so is "left without dying": beaten for a need row, not for a boss row (P3). Under g_lock (exclusive).
static bool row_beaten(uint8_t* b, Row& r, const char* st) {
  uint32_t o = gc::entity_of(b, r.handle);
  if (o && (hubcore::rd8(b, o + kDying) || hubcore::rd8(b, o + kBeaten))) r.died = true;
  if (r.died) return true;
  if (o) return false;
  if (!r.gone_said) {
    r.gone_said = true;
    if (InterlockedIncrement(&g_logged_gone) <= 8)
      logf("boss-rules: %s: placement %s (%d, %d) left without dying (its handle %08X is gone)%s", st, r.name, (int)r.px,
           (int)r.py, (unsigned)r.handle, r.boss ? ": a stage boss, not counted as beaten" : ": counted as beaten");
  }
  return !r.boss;
}
static void view(uint8_t* b, View& v) {
  v = View{};
  char st[32];
  stage_name(b, st, sizeof st);
  v.all_beaten = true;
  v.bosses_beaten = true;
  if (!st[0]) return void(v.all_beaten = false);
  int diff = hubcore::rd8(b, kDifficulty);
  AcquireSRWLockExclusive(&g_lock);   // (row_beaten writes the rows' died)
  bool same = !strcmp(st, g_stage);
  for (int i = 0; i < g_nrows; i++) {
    Row& r = g_rows[i];
    if (r.gate || strcmp(r.stage, st) || (r.diff >= 0 && r.diff != diff)) continue;   // (gate rows: switch groups only)
    v.rows++;
    bool rec = same && r.handle && r.gen == g_gen;
    uint32_t o = rec ? gc::entity_of(b, r.handle) : 0;
    if (r.need) {
      v.needs++;
      v.bosses += r.boss;
      bool down = rec && row_beaten(b, r, st);
      v.needs_rec += rec;
      if (!down) v.all_beaten = false;
      if (!down && r.boss) v.bosses_beaten = false;
      if (r.boss && o && !down && !own_music(b, o)) v.music[v.nmusic++] = o;
    }
    if (r.tag && o) v.tags[v.ntags++] = r.handle;
    if (o) v.live[v.nlive++] = r.handle;
  }
  ReleaseSRWLockExclusive(&g_lock);
}

// P1: the map area at a point (the stage cell's high byte, as sub_823C3150 reads it: [0x8291D918] +0x10 the header
// (u16 width / height at +4 / +6), +0x14 the u16 layer, 16 px cells); -1 out of the map or no stage
static int area_at(uint8_t* b, float x, float y) {
  uint32_t s = gc::global(b, gc::G::stage_world);
  if (s < 0x10000 || !hubcore::block_ok(b, s, 0x18) || !(x >= 0) || !(y >= 0) || x > 1e6f || y > 1e6f) return -1;
  uint32_t hdr = gc::get(b, gc::F::stage_world_map, s), l1 = gc::get(b, gc::F::stage_world_cells, s);
  if (hdr < 0x10000 || l1 < 0x10000 || !hubcore::block_ok(b, hdr, 8)) return -1;
  uint32_t w = gc::get(b, gc::F::map_header_width, hdr), h = gc::get(b, gc::F::map_header_height, hdr), cx = (uint32_t)(x / 16), cy = (uint32_t)(y / 16);
  if (cx >= w || cy >= h) return -1;
  return hubcore::rd8(b, l1 + 2 * (cy * w + cx));   // (big-endian u16: its high byte first; a fault reads 0)
}
// a player stands where the boss object o is: in its map area, or (area 0, a stage without areas) within 400 x 240 px
static bool player_near(uint8_t* b, uint32_t o) {
  float ox = gc::getf(b, gc::F::enemy_x, o), oy = gc::getf(b, gc::F::enemy_y, o);
  int area = area_at(b, ox, oy);
  if (area < 0) return false;
  uint32_t list = gc::global(b, gc::G::char_table), handles = list >= 0x10000 ? gc::get(b, gc::F::player_list_handles, list) : 0;
  for (uint32_t i = 0; handles >= 0x10000 && i < 6; i++) {
    uint32_t p = gc::entity_of(b, gc::rd(b, handles + 4 * i));
    if (!p || !gc::is_player(b, p)) continue;
    float px = gc::getf(b, gc::F::player_x, p), py = gc::getf(b, gc::F::player_y, p);   // (a player's position; +88/+92 is an enemy's: AB-2 live 2026-12-07)
    if (area ? area_at(b, px, py) == area : std::fabs(px - ox) <= 400 && std::fabs(py - oy) <= 240) return true;
  }
  return false;
}
// secret: a need row without a tag whose recorded object has the boss byte (not the stand-in) keeps +544 (the base
// "frozen" byte: no think, no update step) until a player first stands in its map area; then +544 = 0 once
constexpr uint32_t kFrozen = 544;
static volatile LONG g_logged_held, g_logged_woke;
static void hold_secret(uint8_t* b) {
  char st[32];
  stage_name(b, st, sizeof st);
  if (!st[0]) return;
  int diff = hubcore::rd8(b, kDifficulty);
  AcquireSRWLockExclusive(&g_lock);
  if (!strcmp(st, g_stage))
    for (int i = 0; i < g_nrows; i++) {
      Row& r = g_rows[i];
      if (r.gate || !r.need || r.tag || r.woke || !r.handle || r.gen != g_gen || strcmp(r.stage, st) ||
          (r.diff >= 0 && r.diff != diff))
        continue;
      uint32_t o = gc::entity_of(b, r.handle);
      if (!o || !hubcore::rd8(b, o + 236) || same_class(b, gc::rd(b, o), kStandinVt) || hubcore::rd8(b, o + kDying) ||
          hubcore::rd8(b, o + kBeaten))
        continue;
      if (player_near(b, o)) {
        r.woke = true;
        if (r.held) {
          hubcore::wr8(b, o + kFrozen, 0);
          if (InterlockedIncrement(&g_logged_woke) <= 8)
            logf("boss-rules: %s: a player reached the secret boss %s (%d, %d): it wakes", st, r.name, (int)r.px, (int)r.py);
        }
        continue;
      }
      if (!r.held && InterlockedIncrement(&g_logged_held) <= 8)
        logf("boss-rules: %s: the secret boss %s (%d, %d) sleeps until a player reaches its area", st, r.name, (int)r.px,
             (int)r.py);
      r.held = true;
      hubcore::wr8(b, o + kFrozen, 1);   // (every update: the status code may clear it)
    }
  ReleaseSRWLockExclusive(&g_lock);
}

// P1: the boss music of the run (0 not started, 1 switched by us, 2 faded or nothing to do), and its run
static uint32_t g_music_run;
static int g_music;
static void boss_music(void* ctx, uint8_t* b, const View& v) {
  if (!v.bosses) return;
  uint32_t run;
  AcquireSRWLockShared(&g_lock);
  run = g_run;
  ReleaseSRWLockShared(&g_lock);
  if (g_music_run != run) g_music_run = run, g_music = 0;
  uint32_t m = gc::global(b, gc::G::music_manager);
  if (m < 0x10000 || !hubcore::block_ok(b, m, 80)) return;
  if (g_music == 0 && v.nmusic && !v.bosses_beaten) {
    uint32_t o = 0;
    for (int i = 0; i < v.nmusic && !o; i++)
      if (player_near(b, v.music[i])) o = v.music[i];
    // (the game's switch acts in states 2 and 5 only; before the stage's own cue has begun, wait: musicstate.h)
    if (!o) return;
    if (!musicstate::can_switch(gc::rd(b, m + 4), (int32_t)gc::rd(b, m + 76))) {
      if (!InterlockedExchange(&g_logged_music_wait, 1))
        logf("boss-rules: a player reached the stage boss (object %08X); the switch waits (music state %u, playing %d)",
             (unsigned)o, (unsigned)gc::rd(b, m + 4), (int)gc::rd(b, m + 76));
      return;
    }
    uint64_t a[1] = {0};
    if (!hub::call(ctx, b, kFnMusicSwitchBoss, a, 1)) {
      if (!InterlockedExchange(&g_logged_music_fail, 1)) logf("boss-rules: the boss music switch call failed");
      return;
    }
    g_music = 1;
    if (InterlockedIncrement(&g_logged_music) <= 4)
      logf("boss-rules: a player reached the stage boss (object %08X): the boss music starts (track %d)", (unsigned)o,
           (int)gc::rd(b, m + 44));
    return;
  }
  if (g_music == 1 && v.bosses_beaten) {   // (every boss row beaten: the fade the bosses write, once)
    hubcore::wr8(b, m + 36, 1);
    g_music = 2;
    if (InterlockedIncrement(&g_logged_fade) <= 4) logf("boss-rules: every stage boss is beaten: the boss music fades");
  }
}

// a live object to carry the clear for one call (its +467 set, then put back): a recorded one, else an enemy spawned
// in this stage run, else a player owner (gc::player_of: +8 bit 2 and a player at +0x924; a large object)
static uint32_t carrier(uint8_t* b, const View& v) {
  if (v.nlive) return v.live[0];
  AcquireSRWLockShared(&g_lock);
  uint32_t found = 0;
  if (g_ring_gen == g_gen)
    for (int i = 0; i < kRing && i < g_ring_n && !found; i++)
      if (gc::entity_of(b, g_ring[i])) found = g_ring[i];
  ReleaseSRWLockShared(&g_lock);
  if (found) return found;
  uint32_t m = gc::global(b, gc::G::entity_manager), t = m ? gc::get(b, gc::F::entity_manager_table_begin, m) : 0, e = m ? gc::get(b, gc::F::entity_manager_table_end, m) : 0;
  if (!t || e < t || e - t > 65536 * 16) return 0;
  for (uint32_t a = t; a + 16 <= e; a += 16) {
    uint32_t h = gc::rd(b, a), o = gc::rd(b, a + 4);
    if (h && o >= 0x10000 && gc::entity_of(b, h) == o && gc::player_of(b, o) >= 0x10000) return h;
  }
  return 0;
}

// 0x825950B0, the stage update (r3 the stage object): the clear waits for every need row
static void stage_update(const hub::Next& next, void* ctx, uint8_t* b) {
  if (!g_ok || survival(b)) return next(ctx, b);
  hold_secret(b);
  View v;
  view(b, v);
  boss_music(ctx, b, v);
  uint32_t mgr = gc::rd(b, kEnemyMgr);
  if (!v.needs || mgr < 0x10000) return next(ctx, b);
  uint32_t slot = gc::rd(b, mgr + kSlot), obj = gc::entity_of(b, slot);
  if (!v.all_beaten) {
    if (obj && hubcore::rd8(b, obj + kBeaten)) {
      hubcore::wr8(b, obj + kBeaten, 0);
      next(ctx, b);
      hubcore::wr8(b, obj + kBeaten, 1);
      if (!InterlockedExchange(&g_logged_hold, 1))
        logf("boss-rules: the boss slot's holder is beaten; the clear waits (%d of %d required recorded)", v.needs_rec, v.needs);
      return;
    }
    return next(ctx, b);
  }
  if (!InterlockedExchange(&g_logged_clear, 1)) logf("boss-rules: every required enemy is beaten (%d): the stage clears", v.needs);
  if (obj) {
    uint8_t was = hubcore::rd8(b, obj + kBeaten);
    if (!was) hubcore::wr8(b, obj + kBeaten, 1);
    next(ctx, b);
    if (!was) hubcore::wr8(b, obj + kBeaten, 0);
    return;
  }
  uint32_t carry = carrier(b, v), co = gc::entity_of(b, carry);
  if (!co) {
    if (!InterlockedExchange(&g_logged_carry, 1))
      logf("boss-rules: every required enemy is gone and no live object can carry the clear");
    return next(ctx, b);
  }
  uint8_t was = hubcore::rd8(b, co + kBeaten);
  gc::wr(b, mgr + kSlot, carry);
  hubcore::wr8(b, co + kBeaten, 1);
  next(ctx, b);
  if (gc::entity_of(b, carry) == co) hubcore::wr8(b, co + kBeaten, was);   // (unless the call freed it)
  if (gc::rd(b, mgr + kSlot) == carry) gc::wr(b, mgr + kSlot, slot);
}

// 0x82479998, the HUD flow (r3 the HUD object; state +0x20): one pan and Target tag per tag row
static uint32_t g_hud, g_orig, g_seq_gen, g_wrote, g_intro_hud;
static bool g_ended;   // (g_intro_hud passed the stage's end)   // (g_wrote: what the slot was given)
static int g_idx = -1;   // (the tag shown now; -1 not in the sequence)
static bool g_seq_done;
// the slot for the intro: given a value, and its own value back only if nothing else (the game) changed it since
static void give(uint8_t* b, uint32_t mgr, uint32_t v) { gc::wr(b, mgr + kSlot, v), g_wrote = v; }
static void restore(uint8_t* b, uint32_t mgr) {
  if (gc::rd(b, mgr + kSlot) == g_wrote) gc::wr(b, mgr + kSlot, g_orig);
}
static void hud(const hub::Next& next, void* ctx, uint8_t* b) {
  uint32_t h = (uint32_t)reg(ctx, 3);
  if (!g_ok || survival(b)) return next(ctx, b);
  uint32_t st = h >= 0x10000 ? gc::rd(b, h + 0x20) : 0xFFFFFFFF;
  uint32_t mgr = gc::rd(b, kEnemyMgr);
  if (st > 22 || mgr < 0x10000) return next(ctx, b);
  // A run before its intro: the run before's freed handles are not "beaten" now. Once this HUD reached its intro, only
  // again after it passed the stage's end (state >= 13: clear, results; a retry reusing the object), not on a drop
  // below 8 during play. (Static reading only; owed check MB-7.)
  if (h != g_intro_hud) g_ended = false;
  if (st >= 13 && h == g_intro_hud) g_ended = true;
  if (st >= 8 && st < 13) g_intro_hud = h, g_ended = false;
  if (st < 8 && (h != g_intro_hud || g_ended)) {
    AcquireSRWLockExclusive(&g_lock);
    for (int i = 0; i < g_nrows; i++) {
      if (g_rows[i].handle && !gc::entity_of(b, g_rows[i].handle)) g_rows[i].handle = 0;
      g_rows[i].down = false;   // (a new run: its gate enemies are not beaten yet)
      g_rows[i].died = false, g_rows[i].gone_said = false;
    }
    g_run++;   // (the boss music starts again in the new run)
    ReleaseSRWLockExclusive(&g_lock);
  }
  if (st < 8 || h != g_hud) {   // (before the intro, or another HUD: a new run)
    if (g_idx >= 0) restore(b, mgr);   // (the HUD before left mid-intro too: restore() keeps a value the game wrote)
    g_hud = h, g_idx = -1, g_seq_done = false;
  }
  if (st == 8 && g_idx < 0 && !g_seq_done) {
    View v;
    view(b, v);
    if (v.ntags || v.rows) {   // (a level with rows: only its tagged placements get the Target; none: no tag)
      g_orig = gc::rd(b, mgr + kSlot);
      g_idx = 0;
      g_seq_gen = g_gen;
      give(b, mgr, v.ntags ? v.tags[0] : 0);   // (0: the game's own no-boss intro, a pan to the player)
      if (!InterlockedExchange(&g_logged_tag, 1)) logf("boss-rules: intro with %d Target tags", v.ntags);
    }
  }
  next(ctx, b);
  if (g_idx < 0) return;
  uint32_t st2 = gc::rd(b, h + 0x20);
  if (st == 9 && st2 == 10) {   // (a pan ended: the next tag, or the slot's own value back)
    View v;
    view(b, v);
    int k = g_idx + 1;
    if (k < v.ntags && g_seq_gen == g_gen) {
      g_idx = k;
      give(b, mgr, v.tags[k]);
      gc::wr(b, h + 0x20, 8);
      return;
    }
    restore(b, mgr);
    g_idx = -1, g_seq_done = true;
    return;
  }
  if (st2 != 8 && st2 != 9) {   // (left the intro another way: the slot's own value back)
    restore(b, mgr);
    g_idx = -1, g_seq_done = true;
    if (!InterlockedExchange(&g_logged_hud, 1)) logf("boss-rules: the intro left state 8/9 for %u: tags stopped", (unsigned)st2);
  }
}

// P2's objects: the ones the HP setter's hook gave the boss byte (their class's own art is under enemy/), with the stage
// generation and vtable they had then, so an object freed and its address reused (another stage, another class) is not
// taken for one. Full: the oldest gives way.
constexpr int kMaxGiven = 64;
struct Given {
  uint32_t obj, vt, gen;
};
static Given g_given[kMaxGiven];
static int g_ngiven, g_given_next;
static SRWLOCK g_given_lock = SRWLOCK_INIT;
static volatile LONG g_logged_art;
static void given_add(uint8_t* b, uint32_t o, uint32_t vt) {
  // (the generation of the stage this spawn is in: spawn() bumps g_gen for a new stage only after the game's spawn,
  // inside which this runs, returns; the art loads later, with the bumped one)
  char st[32];
  stage_name(b, st, sizeof st);
  AcquireSRWLockShared(&g_lock);
  uint32_t gen = g_gen + (st[0] && strcmp(st, g_stage) ? 1u : 0u);
  ReleaseSRWLockShared(&g_lock);
  AcquireSRWLockExclusive(&g_given_lock);
  int k = -1;
  for (int i = 0; i < g_ngiven && k < 0; i++)
    if (g_given[i].obj == o) k = i;
  if (k < 0) k = g_ngiven < kMaxGiven ? g_ngiven++ : (g_given_next++ % kMaxGiven);
  g_given[k] = {o, vt, gen};
  ReleaseSRWLockExclusive(&g_given_lock);
}
static bool given_is(uint32_t o, uint32_t vt) {
  AcquireSRWLockShared(&g_lock);
  uint32_t gen = g_gen;
  ReleaseSRWLockShared(&g_lock);
  bool hit = false;
  AcquireSRWLockShared(&g_given_lock);
  for (int i = 0; i < g_ngiven && !hit; i++)
    hit = g_given[i].obj == o && g_given[i].vt == vt && g_given[i].gen == gen;
  ReleaseSRWLockShared(&g_given_lock);
  return hit;
}

// 0x82240538, the HP setter (r3 the object, r4 its record): P2, the boss byte for a boss row's placement (see the top)
static void hp_setter(const hub::Next& next, void* ctx, uint8_t* b) {
  uint32_t o = (uint32_t)reg(ctx, 3);
  DWORD t = g_p2_thread;
  if (t && t == GetCurrentThreadId() && (uint32_t)gc::lr(ctx) == kHpSetterRet && o >= 0x10000 &&
      hubcore::block_ok(b, o, 240)) {
    uint32_t vt = gc::rd(b, o);
    if (same_class(b, vt, kStandinVt) || same_class(b, vt, kHonebVt)) {
      if (!InterlockedExchange(&g_logged_p2_skip, 1))
        logf("boss-rules: stage boss object %08X (vtable %08X) keeps its own boss byte %u (a stand-in or Bone Pillar)",
             (unsigned)o, (unsigned)vt, (unsigned)hubcore::rd8(b, o + 236));
    } else if (!boss_byte_class(b, vt)) {   // (live AB-1/AB-2: HP never moved with the byte set on a base-update class)
      if (!InterlockedExchange(&g_logged_p2_base, 1))
        logf("boss-rules: stage boss object %08X (vtable %08X) keeps its own boss byte %u (its class is not on the "
             "boss-byte list: normal HP; tag, clear and music still apply)", (unsigned)o, (unsigned)vt,
             (unsigned)hubcore::rd8(b, o + 236));
    } else if (!hubcore::rd8(b, o + 236)) {
      hubcore::wr8(b, o + 236, 1);
      given_add(b, o, vt);
      if (InterlockedIncrement(&g_logged_p2) <= 4)
        logf("boss-rules: stage boss object %08X (vtable %08X): boss byte set before its HP", (unsigned)o, (unsigned)vt);
    }
  }
  next(ctx, b);
}

// 0x82242170, the art loader (r3 the enemy, r4 its name; from 82240B88, the class's first update): a P2 object loads its
// class's own art, enemy/, not boss/ (see the top). The byte is cleared for this call only and set again after it.
static void art_folder(const hub::Next& next, void* ctx, uint8_t* b) {
  uint32_t o = (uint32_t)reg(ctx, 3);
  if (o < 0x10000 || !(uint32_t)reg(ctx, 4) || !hubcore::block_ok(b, o, 240) || !hubcore::rd8(b, o + 236) ||
      !given_is(o, gc::rd(b, o)))
    return next(ctx, b);
  hubcore::wr8(b, o + 236, 0);
  next(ctx, b);
  if (hubcore::block_ok(b, o, 240)) hubcore::wr8(b, o + 236, 1);
  if (InterlockedIncrement(&g_logged_art) <= 4)
    logf("boss-rules: stage boss object %08X: its art loads from enemy/ (its class's folder)", (unsigned)o);
}

// ---- enemy-switch groups (gate rows)
constexpr int kMaxSwitches = 128;   // (group switches recorded at once; full: the oldest record gives way)
static uint32_t g_sw[kMaxSwitches];
static uint8_t g_sw_gate[kMaxSwitches];
static int g_nsw, g_sw_next;
static SRWLOCK g_sw_lock = SRWLOCK_INIT;
static volatile LONG g_logged_sw, g_logged_open, g_logged_nogate, g_logged_swfull;

static int gate_of(uint32_t o) {   // (the recorded switch's group, 0 none)
  AcquireSRWLockShared(&g_sw_lock);
  int g = 0;
  for (int i = 0; i < g_nsw && !g; i++)
    if (g_sw[i] == o) g = g_sw_gate[i];
  ReleaseSRWLockShared(&g_sw_lock);
  return g;
}
static void record_switch(uint32_t o, int g) {
  AcquireSRWLockExclusive(&g_sw_lock);
  int i = 0;
  while (i < g_nsw && g_sw[i] != o) i++;
  bool full = false;
  if (i < g_nsw) {
    if (g) g_sw_gate[i] = (uint8_t)g;
    else --g_nsw, g_sw[i] = g_sw[g_nsw], g_sw_gate[i] = g_sw_gate[g_nsw];   // (a stock switch now: off the list)
  } else if (g) {
    if (g_nsw < kMaxSwitches) g_sw[g_nsw] = o, g_sw_gate[g_nsw] = (uint8_t)g, g_nsw++;
    else g_sw[g_sw_next] = o, g_sw_gate[g_sw_next] = (uint8_t)g, g_sw_next = (g_sw_next + 1) % kMaxSwitches, full = true;
  }
  ReleaseSRWLockExclusive(&g_sw_lock);
  if (full && !InterlockedExchange(&g_logged_swfull, 1))
    logf("boss-rules: %d enemy-switch groups recorded: older records give way to new ones", kMaxSwitches);
}

// 0x8238F070, enemySwitch's parameter reader (r3 the object, r6 its words): the game's reader, then the switch recorded
// as a group's (word 1 = "EG" + id) or cleared. Every enemySwitch runs it when it is set up, so a reused address is
// recorded again then. (A stock switch has one word: word 1 is the next bytes of the stage's gimmick data; it counts
// only with "EG" in its high half and an id that has rows in the running stage.)
static void switch_params(const hub::Next& next, void* ctx, uint8_t* b) {
  uint32_t o = (uint32_t)reg(ctx, 3), w = (uint32_t)reg(ctx, 6);
  next(ctx, b);
  if (!o || !g_ok) return;
  uint32_t w1 = w >= 0x10000 ? gc::rd(b, w + 4) : 0;
  int g = (w1 >> 16) == kGateMagic && (w1 & 0xFFFF) >= 1 && (w1 & 0xFFFF) <= 255 ? (int)(w1 & 0xFFFF) : 0;
  record_switch(o, g);
  if (g && !InterlockedExchange(&g_logged_sw, 1)) logf("boss-rules: an enemy switch of group %d was set up", g);
}

// a gate enemy is beaten: its handle stale, or the object +23 (the switch's own test), +466 dying or +467 defeated
static bool gate_beaten(uint8_t* b, uint32_t h) {
  uint32_t o = gc::entity_of(b, h);
  return !o || hubcore::rd8(b, o + 23) || hubcore::rd8(b, o + kDying) || hubcore::rd8(b, o + kBeaten);
}

// 0x8238F0A8, enemySwitch's update (r3 the object): a group switch waits for its rows (see the top)
static void switch_update(const hub::Next& next, void* ctx, uint8_t* b) {
  uint32_t o = (uint32_t)reg(ctx, 3);
  if (survival(b)) return next(ctx, b);   // (the game's own switch: the nearest enemy)
  int g = o >= 0x10000 && gc::rd(b, o) == kSwitchVtable ? gate_of(o) : 0;
  if (!g || hubcore::rd8(b, o + 260)) return next(ctx, b);   // (a stock switch, or fired already: the game's)
  char st[32];
  stage_name(b, st, sizeof st);
  if (!st[0]) return next(ctx, b);
  int diff = hubcore::rd8(b, kDifficulty), rows = 0, down = 0;
  AcquireSRWLockExclusive(&g_lock);
  bool same = !strcmp(st, g_stage);
  for (int i = 0; i < g_nrows; i++) {
    Row& r = g_rows[i];
    if (r.gate != g || strcmp(r.stage, st) || (r.diff >= 0 && r.diff != diff)) continue;
    rows++;
    bool rec = same && r.handle && r.gen == g_gen;
    if (rec && !r.down && gate_beaten(b, r.handle)) r.down = true;
    down += rec && r.down;
  }
  ReleaseSRWLockExclusive(&g_lock);
  if (!rows) {   // (no enemies listed for this group here: the game's own switch, the nearest enemy)
    if (!InterlockedExchange(&g_logged_nogate, 1))
      logf("boss-rules: %s: enemy switch group %d has no enemies in this stage: it watches the nearest enemy", st, g);
    return next(ctx, b);
  }
  if (down < rows) return;   // (waiting: the game's search and its 10 s give-up never run)
  hubcore::wr8(b, o + 244, 1);   // (searched)
  gc::wr(b, o + 256, 0);         // (its enemy gone: the game's own code sets +260 and its step fires it)
  next(ctx, b);
  if (hubcore::rd8(b, o + 260) && !InterlockedExchange(&g_logged_open, 1))
    logf("boss-rules: %s: enemy switch group %d fires: its %d enemies are beaten", st, g, rows);
}
}  // namespace bossrules
