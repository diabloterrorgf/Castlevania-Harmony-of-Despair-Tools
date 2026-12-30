// bh_enemyscript.h: an enemy's script (OpenHoD only; T-em-script-enemies step 2, docs/research/SCRIPT_ENEMIES_PLAN.md
// section 4): states in Lua, and the calls on the enemy itself for Lua and WebAssembly. One EnemyScript is one kind of
// enemy: its own small Lua state (or WebAssembly module) with its own lock, memory and budget, outside g_mods.
//
//   local boar = hod.enemy("snort")            the enemy this script belongs to: .states and .first (the first state)
//   boar.states.notice = function(me) ... end  a state: run from its top each frame, unless a me:wait holds it
//   boar.states.chase = {on_enter = function(me) end, each_frame = function(me) end}   on_enter has the first frame
//   return "chase"                             goes to that state; it starts on the next frame
//   me:wait(0.5), me:every(3), me:walk_toward("player", 96), ...: kMeCalls below, one table for both languages
//   me.angry = true                            the enemy's own values; boar.values = {angry = false}: what they start as
//
// A number written in an enemy's script is read as a 32-bit float, as the old AI language kept it (es_numeral): so a
// converted script compares, waits and repeats on the very same frames. What it computes is 64-bit, as there.
//
// A state runs on a Lua thread the engine owns; only me:wait (and me:own_state, which waits for its end) pauses it.
// Scripts get no coroutine library. The instruction count, the 20 ms guard and the memory rules follow the thread
// (bh_lua.h lm_resume).
//
// WebAssembly: the exports think(me i32, dt f64), and if there start(me i32) and gone(me i32); me is a small number, from
// 0, that a gone enemy's successor gets again. The imports are "hod" me_<call>: numbers f64, yes / no i32, words and names
// (pointer i32, length i32); a number left out is NaN, a name left out has length 0. There is no wait: such an author keeps
// a state number (me_set_state(n), me_state()); me_every(timer i32, seconds f64) takes a timer number instead of its line.
//
// What a call does to the enemy is the Host's (tools/enemyai/hodai_vm.h: today's AI engines have the same one), so every
// action stays the game's own function. The Host's units are the old language's: a frame is 1/60 s whatever the game's
// frame rate, speeds are px a frame; the scripts' are pixels a second.
//
// Limits: a think past its instructions or its time ends for this frame, and its state starts over; only a script that
// does so in kOverFrames frames of 10 s is turned off. Thinks past the script's share of a frame wait for the next one, in
// turn. (A WebAssembly module that is stopped is off at once: its own memory may be half written.) The guards on shots, sounds and effects are the enemy's data (EnemyGuards): defaults an author can raise.
#pragma once
#ifdef HOD_FORK_HOST
#include <cmath>
#include <cstdarg>
#include <memory>
#include <mutex>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>

#include "../../enemyai/hodai_vm.h"

namespace bh {

// ---- what one kind of enemy brings ----------------------------------------------------------------------------------

struct EnemyGuards {   // (how many one enemy may make; a call over one does nothing, and the log says so once)
  int shots_a_frame = hodai::kShotsPerFrame, shots_a_second = hodai::kShotsPerSecond;
  int sounds_a_frame = hodai::Rate::kPerFrame, sounds_a_second = hodai::Rate::kPerSecond;
  int effects_a_frame = hodai::Rate::kPerFrame, effects_a_second = hodai::Rate::kPerSecond;
  int attack_boxes_a_frame = 8, attack_boxes_a_second = 480;   // (8: as an enemy's own engine takes; every frame long)
};
static const struct {
  const char* key;
  int EnemyGuards::*at;
} kEnemyGuardKeys[] = {{"shots_a_frame", &EnemyGuards::shots_a_frame},     {"shots_a_second", &EnemyGuards::shots_a_second},
                       {"sounds_a_frame", &EnemyGuards::sounds_a_frame},   {"sounds_a_second", &EnemyGuards::sounds_a_second},
                       {"effects_a_frame", &EnemyGuards::effects_a_frame}, {"effects_a_second", &EnemyGuards::effects_a_second},
                       {"attack_boxes_a_frame", &EnemyGuards::attack_boxes_a_frame},
                       {"attack_boxes_a_second", &EnemyGuards::attack_boxes_a_second}};

struct EnemyScriptDef {
  std::string id;                                // hod.enemy("<id>"), and the script's name in messages
  bool wasm = false;
  std::string code;                              // the Lua text, or the module's bytes
  std::vector<std::string> anims, sounds, shots; // the author's names; a name's place is its number (Host: anim, own_sound)
  std::vector<std::string> lets_go;              // (the enemies it may let go)
  struct Part {
    std::string name;
    int count = 1;
  };
  std::vector<Part> parts;                       // (bodies of its own beside its first one: "parts")
  // Copies of the game's enemies: the level editor's settings of the base (me:setting), each with where the base's own
  // code keeps it: an expression over field(OFFSET, u8 | u16 | u32 | f32) (hodlib/ai_placement/*.json)
  std::vector<std::pair<std::string, std::string>> settings;
  EnemyGuards guards;
  bool debug = false;
  // The number of a sound in the game's table by its name ("SE_EN_ZOMBI_COME", "VX_PROS_ATK"), -1: none. Null: unknown
  int (*sound_id)(const char* name) = nullptr;
};

// The game's shots by the names scripts give them (enemyai.SHOTS: the same names, class types and ids; test_luaenemy.py
// compares the two. Not in hodai_vm.h: that file is part of the built enemy modules' version)
struct NamedShot {
  const char* name;
  uint8_t type;
  uint16_t id;
};
static const NamedShot kNamedShots[] = {
    {"axe", 0, 61}, {"fireball", 8, 23}, {"bone", 8, 24}, {"dracula fire", 11, 6}, {"dracula wave", 11, 7},
    {"legion fire", 11, 100}, {"legion body", 11, 101}, {"legion laser", 0, 6}, {"fly swarm", 11, 5},
    {"medusa snake", 0, 75}, {"mummy bandage", 0, 76}, {"sickle", 0, 78}, {"fish head spit", 11, 1},
    {"ukoback fire", 0, 55}, {"slogra spear", 11, 2}, {"gaibon fire", 11, 3}, {"fugu shot", 0, 80},
    {"dokugan eye", 0, 86}, {"oxocutioner soul", 0, 88}, {"oxocutioner pillar", 0, 88}, {"chimyriad shot", 0, 89},
    {"ryukotsuki fire", 11, 4}, {"ryukotsuki rock", 0, 88}, {"dokugan bomb", 0, 86}, {"ryukotsuki fan", 11, 4},
    {"ryukotsuki fan lead", 11, 4}};
static const int kNumNamedShots = (int)(sizeof kNamedShots / sizeof kNamedShots[0]);

static const int kOverFrames = 10;                       // frames with a stopped think within 10 s: the script is turned off
static const uint64_t kOverWindowMs = 10000;
static const int64_t kThinkRoomLua = kOwnerFrameLua - kHandlerBudget - kHandlerBudget / 4;   // thinks start below this use
static const int64_t kThinkRoomWasm = kOwnerFrameWasmOps / 2 - kOwnerFrameWasmOps / 40;      // (a think's own most comes on top)
static const size_t kWasmTimers = 1024;                  // me_every: different timer numbers in one state
static const uint64_t kMeCost = 16;                      // instructions a call
static const double kHoldSeconds = 0.75;                 // online: how long a next state waits for the word of the PC that decides
static const double kMostLag = 1.0;                      // seconds a taken state may be behind and still catch up in its waits
static const size_t kWordValues = 1024, kWordBytes = 32 * 1024;   // of an enemy's values in its word
static const double kUnitsPerSecond = hodai::kFps;       // the Host's frames in a second

enum class EnemyThink {
  RAN,      // its state ran
  WAITED,   // a me:wait holds it
  SKIPPED,  // no room in this frame (or its script was busy too long): the next frame goes on
  DEAD      // the script is off: the body lets the enemy die its normal death
};

// ---- online ------------------------------------------------------------------------------------------------------------
// Every PC runs every enemy's script; one of them, the enemy's owner, decides its states (bh_enemybrain.h). A state that
// begins there is its word to the others.

struct EnemyWord {
  int32_t state = 0;             // its place in EnemyScript::states; WebAssembly: its number
  double age = 0;                // seconds since it began
  bool has_values = false;       // false: as they are (a first state has the start values)
  std::vector<uint8_t> values;   // me.<name>: es_pack_values
};
// What a think is told, and what it says
struct EnemyTurn {
  bool follow = false;           // another PC decides: a next state waits for its word (kHoldSeconds at most: the owner is
                                 // still in this one then, and so it goes on)
  bool began = false;            // out: a state began in this think, chosen here
  bool holding = false;          // in and out: its state is over here and the next one waits for the other PC's word
  // (may be null) its clock and when its state began, in its seconds: written before the script acts and after it
  double* time = nullptr;
  double* entered = nullptr;
};

// ---- one enemy ---------------------------------------------------------------------------------------------------------

struct RateLog {   // the times of what one enemy made in the last second
  uint64_t think = 0;
  int in_think = 0;
  std::vector<double> at;
  bool allowed(double now, uint64_t think_no, int a_frame, int a_second) {
    if (think != think_no) think = think_no, in_think = 0;
    size_t old = 0;
    while (old < at.size() && now - at[old] > 1.0 - 1e-6) old++;   // (a full second ago: it counts no more)
    if (old) at.erase(at.begin(), at.begin() + (ptrdiff_t)old);
    if (in_think >= a_frame || at.size() >= (size_t)(a_second > 0 ? a_second : 0)) return false;
    in_think++;
    at.push_back(now);
    return true;
  }
};

struct EnemyRec {
  uint64_t instance = 0;
  int slot = 0;                                  // WebAssembly's `me`
  double time = 0, entered = 0, wait_until = 0;  // seconds of its own clock
  uint64_t thinks = 0;
  uint64_t frames = 0;                           // the game's frames it was there for, its waits too
  int state = 0;                                 // Lua: its place in EnemyScript::states
  int32_t wasm_state = 0;
  bool started = false;                          // WebAssembly: its export start was called
  bool entering = true;                          // on_enter comes next
  bool own_running = false;                      // me:own_state holds it until its base's own state has ended
  bool hurt_next = false, hurt = false;          // it lost HP since its last think (me:was_hit)
  int me_ref = LUA_NOREF;
  const void* me = nullptr;                      // the `me` table (identity only)
  int thread_ref = LUA_NOREF;                    // the thread a me:wait holds
  uint32_t round = 0;                            // the last round it thought in (EnemyScript::round)
  uint32_t seen_in = 0;                          // the frame in which the game last asked it to think
  struct Every {
    const void* src;
    int line;
    double last;
  };
  std::vector<Every> everys;                     // the due times of this state, by where me:every stands
  RateLog shots, sounds, effects, boxes;
  bool holding = false;                          // its script chose the state `held` and waits for the owner's word
  int32_t held = 0;
  double held_at = 0;
  double lag = 0;                                // how long the state had run on the owner's PC when it was taken here

  void enter() {   // (a new state, or its on_enter is done: each_frame's time and timers start)
    entered = time - lag;
    wait_until = 0;
    everys.clear();
  }
};

struct EnemyState {
  std::string name;
  int enter_ref, frame_ref;   // (registry; LUA_NOREF: it has none)
};

struct EnemyScript {
  EnemyScriptDef def;
  Mod* mod = nullptr;   // (calloc'd: Mod has no constructor of its own)
  LuaMod* lua = nullptr;
  WasmMod* wasm = nullptr;
  IM3Function w_think = nullptr, w_start = nullptr, w_gone = nullptr;
  std::string error;    // why it didn't load, "" when it did
  // Lua side (registry references)
  int def_ref = LUA_NOREF, me_mt_ref = LUA_NOREF, calls_ref = LUA_NOREF, spare_ref = LUA_NOREF, values_ref = LUA_NOREF;
  int run_ref = LUA_NOREF;        // the thread that runs now
  std::vector<EnemyState> states; // sorted by name: the same number on every PC
  int first = -1;
  // the enemies (under the mod's lock)
  std::unordered_map<uint64_t, std::unique_ptr<EnemyRec>> recs;
  std::vector<int> free_slots;
  int slots = 0;
  EnemyRec* cur = nullptr;        // the one that thinks now, and what answers for it
  hodai::Host* host = nullptr;
  EnemyTurn* turn = nullptr;
  const EnemyWord* taking = nullptr;              // (es_tramp_take)
  EnemyWord* giving = nullptr;                    // (es_tramp_give)
  uint32_t version = 0;                           // of its code: two PCs with the same have the same script
  uint32_t round = 1;             // grows each frame, but not while enemies wait for room: es_room
  uint32_t round_frame = 0;       // the last frame that asked for room
  bool round_waits = false;       // an enemy that has not thought in this round found no room in round_frame
  uint32_t over_frame = 0;        // the last frame with a stopped think
  std::vector<uint64_t> over_at;  // when, within kOverWindowMs
  uint32_t said = 0;              // lines logged once (SaidBit)
  char trap[320] = {};            // a WebAssembly trap's text (wasm3 keeps the pointer)
  // from any thread, any lock: what happened to an enemy, taken at the script's next think
  struct Mail {
    uint64_t instance;
    bool gone;                    // else: hurt
  };
  std::mutex mail_mu;
  std::vector<Mail> mail;

  EnemyScript() = default;
  EnemyScript(const EnemyScript&) = delete;
  EnemyScript& operator=(const EnemyScript&) = delete;
  ~EnemyScript() {
    if (lua) lm_close(lua);
    if (wasm) wm_close(wasm);
    if (!mod) return;
    timers_free(mod->timers, mod->mem);
    rules_free(mod->rules);
    shared_free(mod->shared, *mod);
    defer_free(*mod, mod->defer);
    free(mod);
  }
};
enum SaidBit { SAID_SHOT = 1, SAID_SOUND = 2, SAID_EFFECT = 4, SAID_SKIP = 8, SAID_OVER = 16, SAID_BUSY = 32, SAID_BOXES = 64, SAID_VALUES = 128, SAID_FAR = 256 };

// ---- "did you mean" ------------------------------------------------------------------------------------------------------

// How many letters a and b differ by (put in, left out, changed or two swapped); past most: most + 1. No allocation
static int name_distance(const char* a, size_t an, const char* b, size_t bn, int most) {
  static const size_t kMax = 40;
  if (an > kMax || bn > kMax || (an > bn ? an - bn : bn - an) > (size_t)most) return most + 1;
  int row[3][kMax + 1];
  for (size_t j = 0; j <= bn; j++) row[0][j] = (int)j;
  for (size_t i = 1; i <= an; i++) {
    int *r = row[i % 3], *p = row[(i + 2) % 3], *pp = row[(i + 1) % 3];
    r[0] = (int)i;
    for (size_t j = 1; j <= bn; j++) {
      int d = p[j - 1] + (a[i - 1] != b[j - 1]);
      if (p[j] + 1 < d) d = p[j] + 1;
      if (r[j - 1] + 1 < d) d = r[j - 1] + 1;
      if (i > 1 && j > 1 && a[i - 1] == b[j - 2] && a[i - 2] == b[j - 1] && pp[j - 2] + 1 < d) d = pp[j - 2] + 1;
      r[j] = d;
    }
  }
  int d = row[an % 3][bn];
  return d > most ? most + 1 : d;
}
struct NearestName {   // the known name most like a wrong one
  const char* bad;
  size_t n;
  const char* best = nullptr;
  int d;
  NearestName(const char* b, size_t len) : bad(b), n(len), d(len < 3 ? 2 : len < 6 ? 3 : 4) {}   // (at most 1, 2 or 3 off)
  void offer(const char* s) {
    const int k = name_distance(bad, n, s, strlen(s), d - 1);
    if (k < d) best = s, d = k;
  }
  // "; did you mean "x"?" or "" into out. how: around the name ('"' for a word, 0: as it stands)
  const char* say(char* out, size_t room, const char* before = "\"", const char* after = "\"") const {
    if (best) snprintf(out, room, "; did you mean %s%s%s?", before, best, after);
    else if (room) out[0] = 0;
    return out;
  }
};

// ---- the calls on the enemy: one table, both languages -------------------------------------------------------------------

struct MeArg {
  double n = NAN;       // a number (NaN: left out), a yes / no (0, 1)
  const char* s = nullptr;
  size_t len = 0;
  int w = -1;           // a word's or name's number (-1: left out)
  bool own = false;     // a sound or shot of the enemy's own
};
struct MeCtx {
  EnemyScript* es;
  EnemyRec* r;
  hodai::Host* h;
};
enum MeRet : uint8_t { ME_NONE, ME_YESNO, ME_NUM };
struct MeCall {
  const char* name;
  // Its arguments, "<what>:<type>" with commas between; a "?" behind the type: may be left out; from a "{" on they are
  // the fields of a table in Lua (WebAssembly: in this order). Types: n a number, b yes / no, t "player" or "home",
  // p "player", f a side ("player", "away", "left", "right"), A an animation, H a shot, S a sound, V a voice, s a text,
  // X a setting of the base, L an enemy it may let go, P one of its parts
  const char* args;
  MeRet ret;
  double (*fn)(MeCtx& c, const MeArg* a);
};
static const char* const kMeTargets[] = {"player", "home", nullptr};
static const char* const kMeSides[] = {"player", "left", "right", "away", nullptr};   // (hodlib/enemyai.FACES' order)

static double me_ext(MeCtx& c, int id, double a = 0, double b = 0, double d = 0, double e = 0, int n = 0) {
  const double v[hodai::kMaxExtArgs] = {a, b, d, e};
  return c.h->ext(id, v, n);
}
// One more shot, sound or effect of this enemy: false (it does nothing) past its guards
static bool me_guard(MeCtx& c, RateLog& log, int EnemyGuards::*frame, int EnemyGuards::*second, const char* what, SaidBit bit, double now) {
  const EnemyGuards& g = c.es->def.guards;
  if (log.allowed(now, c.r->thinks, g.*frame, g.*second)) return true;
  if (!(c.es->said & bit)) {
    c.es->said |= bit;
    mod_log(*c.es->mod, "%s left out: one enemy makes at most %d a frame and %d a second (its data's limits: %s_a_frame, %s_a_second)",
            what, g.*frame, g.*second, what, what);
  }
  return false;
}
// The place of part `number` (from 1) of a group among all its parts, in the data's order; -1: there is none
static int me_part(MeCtx& c, const MeArg* a) {
  const auto& parts = c.es->def.parts;
  const double n = a[1].n;
  if (!(n >= 1 && n <= parts[(size_t)a[0].w].count) || n != std::floor(n)) return -1;
  int first = 0;
  for (int i = 0; i < a[0].w; i++) first += parts[(size_t)i].count;
  return first + (int)n - 1;
}
static double me_part_ext(MeCtx& c, int id, const MeArg* a, double b = 0, double d = 0, double e = 0, int n = 1) {
  const int at = me_part(c, a);
  return at < 0 ? 0 : me_ext(c, id, at, b, d, e, n);
}
static bool me_shot_ok(MeCtx& c) {
  return me_guard(c, c.r->shots, &EnemyGuards::shots_a_frame, &EnemyGuards::shots_a_second, "shots", SAID_SHOT, c.r->time);
}
// o: its speed, angle, x and y. wait: seconds it hangs in the air before it flies (own shots only: me_whole)
static double me_shoot(MeCtx& c, const MeArg& shot, const MeArg* o, double wait);
static bool me_sound_ok(MeCtx& c) {
  return me_guard(c, c.r->sounds, &EnemyGuards::sounds_a_frame, &EnemyGuards::sounds_a_second, "sounds", SAID_SOUND, c.r->time);
}
static bool me_box_ok(MeCtx& c) {
  // (a box is there for one frame, so its limit is for 60 frames, not for a second: at 120 FPS that has twice as many)
  return me_guard(c, c.r->boxes, &EnemyGuards::attack_boxes_a_frame, &EnemyGuards::attack_boxes_a_second, "attack_boxes", SAID_BOXES,
                  (double)c.r->frames / hodai::kFps);
}
// (a float, as the old language kept a written speed: 96 px a second is its 1.6 px a frame to the last bit)
static double me_speed(const MeArg& a) { return (float)(a.n / kUnitsPerSecond); }
static double me_or(const MeArg& a, double other) { return std::isnan(a.n) ? other : a.n; }
static void me_clean(const char* s, size_t n, char* out, size_t room) {   // a text without line breaks, cut to fit
  size_t k = 0;
  for (size_t i = 0; i < n && k + 1 < room; i++) out[k++] = (unsigned char)s[i] < 0x20 ? ' ' : s[i];
  out[k] = 0;
}

// A setting's expression (EnemyScriptDef::settings), read and worked out in one go: numbers (32-bit, 0x too), field(o, k),
// round(x), + - * /, comparisons (1 or 0), parentheses. null Host: only read. false: it is not one
struct SettingExpr {
  const char* p;
  hodai::Host* h;
  int depth = 0;
  bool sym(const char* s) {
    while (*p == ' ') p++;
    const size_t n = strlen(s);
    return strncmp(p, s, n) ? false : (p += n, true);
  }
  bool atom(double* v) {
    if (++depth > 32) return false;
    bool ok = false;
    if (sym("-")) {
      ok = atom(v), *v = -*v;
    } else if (sym("(")) {
      ok = compare(v) && sym(")");
    } else if (sym("round")) {
      ok = sym("(") && compare(v) && sym(")");
      *v = std::floor(*v + 0.5);
    } else if (sym("field")) {
      static const char* const kKinds[] = {"u8", "u16", "u32", "f32"};
      double at = 0;
      if (sym("(") && number(&at) && sym(","))
        for (int k = 0; k < 4 && !ok; k++)
          if (sym(kKinds[k])) {
            const double a[hodai::kMaxExtArgs] = {at, (double)k};
            *v = h ? h->ext(7, a, 2) : 0;
            if (!std::isfinite(*v)) *v = 0;
            ok = sym(")");
          }
    } else {
      ok = number(v);
    }
    depth--;
    return ok;
  }
  bool number(double* v) {
    while (*p == ' ') p++;
    if (*p < '0' || *p > '9') return false;
    char* e = nullptr;
    *v = p[1] == 'x' ? (double)strtoul(p, &e, 16) : (double)(float)strtod(p, &e);
    return p = e, true;
  }
  bool product(double* v) {
    if (!atom(v)) return false;
    for (double b; *p;) {
      if (sym("*")) { if (!atom(&b)) return false; *v *= b; }
      else if (sym("/")) { if (!atom(&b)) return false; *v = b != 0 ? *v / b : 0; }
      else break;
    }
    return true;
  }
  bool sum(double* v) {
    if (!product(v)) return false;
    for (double b; *p;) {
      if (sym("+")) { if (!product(&b)) return false; *v += b; }
      else if (sym("-")) { if (!product(&b)) return false; *v -= b; }
      else break;
    }
    return true;
  }
  bool compare(double* v) {
    if (!sum(v)) return false;
    static const char* const kOps[] = {"<=", ">=", "==", "!=", "<", ">"};
    for (int k = 0; k < 6; k++)
      if (sym(kOps[k])) {
        double b;
        if (!sum(&b)) return false;
        const double a = *v;
        *v = k == 0 ? a <= b : k == 1 ? a >= b : k == 2 ? a == b : k == 3 ? a != b : k == 4 ? a < b : a > b;
        return true;
      }
    return true;
  }
};
static bool setting_value(const char* expr, hodai::Host* h, double* v) {
  SettingExpr e = {expr, h};
  return *v = 0, e.compare(v) && e.sym("") && !*e.p;
}

// (the Host's numbers: moves hodlib/enemyai.MOVES, senses SENSOR_IDS, ext EXT)
static const MeCall kMeCalls[] = {
    // moving: kept until the next one
    {"stop", "", ME_NONE, [](MeCtx& c, const MeArg*) { c.h->move(0, 0); return 0.0; }},
    {"walk_toward", "to:t,speed:n", ME_NONE, [](MeCtx& c, const MeArg* a) { c.h->move(a[0].w ? 4 : 1, me_speed(a[1])); return 0.0; }},
    {"walk_away", "from:p,speed:n", ME_NONE, [](MeCtx& c, const MeArg* a) { c.h->move(2, me_speed(a[1])); return 0.0; }},
    {"walk_forward", "speed:n", ME_NONE, [](MeCtx& c, const MeArg* a) { c.h->move(3, me_speed(a[0])); return 0.0; }},
    {"go_home", "speed:n", ME_NONE, [](MeCtx& c, const MeArg* a) { c.h->move(4, me_speed(a[0])); return 0.0; }},
    {"patrol", "speed:n", ME_NONE, [](MeCtx& c, const MeArg* a) { c.h->move(5, me_speed(a[0])); return 0.0; }},
    {"fly_toward", "to:p,speed:n", ME_NONE, [](MeCtx& c, const MeArg* a) { c.h->move(6, me_speed(a[1])); return 0.0; }},
    {"hover", "", ME_NONE, [](MeCtx& c, const MeArg*) { c.h->move(7, 0); return 0.0; }},
    {"follow_path", "speed:n?", ME_NONE, [](MeCtx& c, const MeArg* a) { me_ext(c, 44, std::isnan(a[0].n) ? 0 : me_speed(a[0]), 0, 0, 0, 1); return 0.0; }},
    {"velocity", "x:n,y:n", ME_NONE, [](MeCtx& c, const MeArg* a) { me_ext(c, 32, me_speed(a[0]), me_speed(a[1]), 0, 0, 2); return 0.0; }},
    {"leash", "pixels:n", ME_NONE, [](MeCtx& c, const MeArg* a) { c.h->leash(a[0].n); return 0.0; }},
    {"face", "side:f", ME_NONE, [](MeCtx& c, const MeArg* a) { c.h->face(a[0].w); return 0.0; }},
    {"turn", "", ME_NONE, [](MeCtx& c, const MeArg*) { c.h->turn(); return 0.0; }},
    {"jump", "height:n", ME_NONE, [](MeCtx& c, const MeArg* a) { c.h->jump(a[0].n); return 0.0; }},
    {"gravity", "on:b", ME_NONE, [](MeCtx& c, const MeArg* a) { c.h->gravity(a[0].n != 0); return 0.0; }},
    {"walls", "on:b", ME_NONE, [](MeCtx& c, const MeArg* a) { c.h->walls(a[0].n != 0); return 0.0; }},
    {"teleport", "x:n,y:n", ME_NONE, [](MeCtx& c, const MeArg* a) { me_ext(c, 40, a[0].n, a[1].n, 0, 0, 2); return 0.0; }},
    {"teleport_home", "", ME_NONE, [](MeCtx& c, const MeArg*) {
       const double x = c.h->sensor(3), y = c.h->sensor(5);
       me_ext(c, 40, x, y, 0, 0, 2);
       return 0.0;
     }},
    // looks
    {"play", "animation:A", ME_NONE, [](MeCtx& c, const MeArg* a) { c.h->anim(a[0].w); return 0.0; }},
    {"show", "", ME_NONE, [](MeCtx& c, const MeArg*) { me_ext(c, 37, 1, 0, 0, 0, 1); return 0.0; }},
    {"hide", "", ME_NONE, [](MeCtx& c, const MeArg*) { me_ext(c, 37, 0, 0, 0, 0, 1); return 0.0; }},
    {"opacity", "percent:n", ME_NONE, [](MeCtx& c, const MeArg* a) { me_ext(c, 34, a[0].n, 0, 0, 0, 1); return 0.0; }},
    {"rotate", "degrees:n", ME_NONE, [](MeCtx& c, const MeArg* a) { me_ext(c, 35, a[0].n, 0, 0, 0, 1); return 0.0; }},
    {"scale", "size:n", ME_NONE, [](MeCtx& c, const MeArg* a) { me_ext(c, 36, a[0].n, 0, 0, 0, 1); return 0.0; }},
    {"offset", "x:n,y:n", ME_NONE, [](MeCtx& c, const MeArg* a) { me_ext(c, 33, a[0].n, a[1].n, 0, 0, 2); return 0.0; }},
    {"say", "text:s", ME_NONE, [](MeCtx& c, const MeArg* a) {
       char t[256];
       me_clean(a[0].s, a[0].len, t, sizeof t);
       c.h->say(t);
       return 0.0;
     }},
    // fighting. shoot, sound, voice, effect and own_attack answer no when a guard left them out
    {"attack", "animation:A", ME_NONE, [](MeCtx& c, const MeArg* a) { c.h->attack(a[0].w); return 0.0; }},
    {"attack_box", "left:n,top:n,right:n,bottom:n", ME_NONE, [](MeCtx& c, const MeArg* a) { if (me_box_ok(c)) me_ext(c, 46, a[0].n, a[1].n, a[2].n, a[3].n, 4); return 0.0; }},
    {"attack_box_of_frame", "box:n", ME_NONE, [](MeCtx& c, const MeArg* a) { if (me_box_ok(c)) me_ext(c, 47, a[0].n, 0, 0, 0, 1); return 0.0; }},
    {"shoot", "shot:H,{speed:n?,angle:n?,x:n?,y:n?", ME_YESNO, [](MeCtx& c, const MeArg* a) { return me_shoot(c, a[0], a + 1, 0); }},
    {"shoot_later", "shot:H,seconds:n,{speed:n?,angle:n?,x:n?,y:n?", ME_YESNO, [](MeCtx& c, const MeArg* a) { return me_shoot(c, a[0], a + 2, a[1].n); }},
    {"sound", "sound:S", ME_YESNO, [](MeCtx& c, const MeArg* a) {
       if (!me_sound_ok(c)) return 0.0;
       me_ext(c, a[0].own ? 43 : 38, a[0].w, 0, 0, 0, 1);
       return 1.0;
     }},
    {"voice", "voice:V", ME_YESNO, [](MeCtx& c, const MeArg* a) {
       if (!me_sound_ok(c)) return 0.0;
       me_ext(c, 49, a[0].w, 0, 0, 0, 1);
       return 1.0;
     }},
    {"effect", "effect:n,{x:n?,y:n?", ME_YESNO, [](MeCtx& c, const MeArg* a) {
       if (!me_guard(c, c.r->effects, &EnemyGuards::effects_a_frame, &EnemyGuards::effects_a_second, "effects", SAID_EFFECT, c.r->time)) return 0.0;
       me_ext(c, 39, a[0].n, me_or(a[1], 0), me_or(a[2], 0), 0, 3);
       return 1.0;
     }},
    {"harmless", "on:b", ME_NONE, [](MeCtx& c, const MeArg* a) { me_ext(c, 41, a[0].n, 0, 0, 0, 1); return 0.0; }},
    {"heal", "", ME_NONE, [](MeCtx& c, const MeArg*) { me_ext(c, 42); return 0.0; }},
    // another enemy, with a life of its own (its data's "lets_go"). let_go answers no when at_once of them live
    {"let_go", "enemy:L,{x:n?,y:n?", ME_YESNO, [](MeCtx& c, const MeArg* a) {
       return me_ext(c, 50, a[0].w, a[1].n, a[2].n, 0, 3);
     }},
    {"let_go_alive", "enemy:L", ME_NUM, [](MeCtx& c, const MeArg* a) { return me_ext(c, 51, a[0].w, 0, 0, 0, 1); }},
    // its parts: more bodies of its own, each with a place, a turn, a box and HP (its data's "parts"). number: from 1. x, y: right and
    // down of the enemy. A broken one (no HP) is not there until part_mend. Online the places are each PC's own sums, blows are told
    {"part_move", "part:P,number:n,x:n,y:n,degrees:n?", ME_NONE, [](MeCtx& c, const MeArg* a) { return me_part_ext(c, 52, a, a[2].n, a[3].n, a[4].n, 4), 0.0; }},
    {"part_show", "part:P,number:n,on:b", ME_NONE, [](MeCtx& c, const MeArg* a) { return me_part_ext(c, 53, a, a[2].n, 0, 0, 2), 0.0; }},
    {"part_opacity", "part:P,number:n,percent:n", ME_NONE, [](MeCtx& c, const MeArg* a) { return me_part_ext(c, 54, a, a[2].n, 0, 0, 2), 0.0; }},
    {"part_harmless", "part:P,number:n,on:b", ME_NONE, [](MeCtx& c, const MeArg* a) { return me_part_ext(c, 55, a, a[2].n, 0, 0, 2), 0.0; }},
    {"part_mend", "part:P,number:n", ME_NONE, [](MeCtx& c, const MeArg* a) { return me_part_ext(c, 56, a), 0.0; }},
    {"part_play", "part:P,number:n,animation:A", ME_NONE, [](MeCtx& c, const MeArg* a) { return me_part_ext(c, 57, a, a[2].w, 0, 0, 2), 0.0; }},
    {"part_hp", "part:P,number:n", ME_NUM, [](MeCtx& c, const MeArg* a) { return me_part_ext(c, 58, a); }},
    {"part_x", "part:P,number:n", ME_NUM, [](MeCtx& c, const MeArg* a) { return me_part_ext(c, 59, a); }},
    {"part_y", "part:P,number:n", ME_NUM, [](MeCtx& c, const MeArg* a) { return me_part_ext(c, 60, a); }},
    {"part_turn", "part:P,number:n", ME_NUM, [](MeCtx& c, const MeArg* a) { return me_part_ext(c, 61, a); }},
    {"part_was_hit", "part:P,number:n", ME_YESNO, [](MeCtx& c, const MeArg* a) { return me_part_ext(c, 62, a); }},
    {"part_was_broken", "part:P,number:n", ME_YESNO, [](MeCtx& c, const MeArg* a) { return me_part_ext(c, 63, a); }},
    {"parts_left", "part:P", ME_NUM, [](MeCtx& c, const MeArg* a) {
       const MeArg first[2] = {a[0], {1.0}};
       return me_part_ext(c, 64, first, c.es->def.parts[(size_t)a[0].w].count, 0, 0, 2);
     }},
    // copies of the game's enemies: what their own code can do
    {"own_attack", "number:n", ME_YESNO, [](MeCtx& c, const MeArg* a) {
       if (!me_shot_ok(c)) return 0.0;   // (it makes the class's own projectile)
       c.h->attack_own(hodai::to_index(a[0].n));
       return 1.0;
     }},
    {"own_state", "number:n,choice:n?", ME_NONE, [](MeCtx& c, const MeArg* a) {   // (Lua then waits for its end: me_lua)
       me_ext(c, 48, a[0].n, me_or(a[1], -1), 0, 0, 2);
       return 0.0;
     }},
    {"form", "number:n", ME_NONE, [](MeCtx& c, const MeArg* a) { me_ext(c, 45, a[0].n, 0, 0, 0, 1); return 0.0; }},
    // chance: the enemy's own numbers, the same on every PC of an online game
    {"chance", "percent:n", ME_YESNO, [](MeCtx& c, const MeArg* a) { return c.h->random01() * 100.0 < a[0].n ? 1.0 : 0.0; }},
    {"random", "from:n,to:n", ME_NUM, [](MeCtx& c, const MeArg* a) { return a[0].n + (a[1].n - a[0].n) * c.h->random01(); }},
    {"random_int", "from:n,to:n", ME_NUM, [](MeCtx& c, const MeArg* a) {   // (a whole number, both ends included; from = to draws too)
       const double lo = std::ceil(a[0].n), hi = std::floor(a[1].n);
       return hi >= lo ? std::fmin(std::floor(lo + (hi - lo + 1) * c.h->random01()), hi) : lo;
     }},
    // senses
    {"distance", "to:t", ME_NUM, [](MeCtx& c, const MeArg* a) { return c.h->sensor(0 + a[0].w); }},
    {"dx", "to:t", ME_NUM, [](MeCtx& c, const MeArg* a) { return c.h->sensor(2 + a[0].w); }},
    {"dy", "to:t", ME_NUM, [](MeCtx& c, const MeArg* a) { return c.h->sensor(4 + a[0].w); }},
    {"facing_player", "", ME_YESNO, [](MeCtx& c, const MeArg*) { return c.h->sensor(6); }},
    {"on_ground", "", ME_YESNO, [](MeCtx& c, const MeArg*) { return c.h->sensor(7); }},
    {"wall_ahead", "", ME_YESNO, [](MeCtx& c, const MeArg*) { return c.h->sensor(8); }},
    {"ledge_ahead", "", ME_YESNO, [](MeCtx& c, const MeArg*) { return c.h->sensor(9); }},
    {"hp", "", ME_NUM, [](MeCtx& c, const MeArg*) { return c.h->sensor(10); }},
    {"hp_percent", "", ME_NUM, [](MeCtx& c, const MeArg*) { return c.h->sensor(11); }},
    {"time_in_state", "", ME_NUM, [](MeCtx& c, const MeArg*) { return c.r->time - c.r->entered; }},
    {"animation_done", "", ME_YESNO, [](MeCtx& c, const MeArg*) { return c.h->sensor(13); }},
    {"animation_frame", "", ME_NUM, [](MeCtx& c, const MeArg*) { return me_ext(c, 10); }},
    {"has_player", "", ME_YESNO, [](MeCtx& c, const MeArg*) { return c.h->sensor(14); }},
    {"players", "", ME_NUM, [](MeCtx& c, const MeArg*) { return c.h->sensor(14); }},
    {"sees_player", "", ME_YESNO, [](MeCtx& c, const MeArg*) { return me_ext(c, 8); }},
    {"was_hit", "", ME_YESNO, [](MeCtx& c, const MeArg*) { return c.r->hurt || me_ext(c, 4) != 0 ? 1.0 : 0.0; }},
    {"vx", "", ME_NUM, [](MeCtx& c, const MeArg*) { return me_ext(c, 0) * kUnitsPerSecond; }},
    {"vy", "", ME_NUM, [](MeCtx& c, const MeArg*) { return me_ext(c, 1) * kUnitsPerSecond; }},
    {"frame_time", "", ME_NUM, [](MeCtx& c, const MeArg*) { return me_ext(c, 2); }},
    {"hard_mode", "", ME_YESNO, [](MeCtx& c, const MeArg*) { return me_ext(c, 3); }},
    {"in_water", "", ME_YESNO, [](MeCtx& c, const MeArg*) { return me_ext(c, 5); }},
    {"has_path", "", ME_YESNO, [](MeCtx& c, const MeArg*) { return me_ext(c, 9); }},
    {"room", "of:t?", ME_NUM, [](MeCtx& c, const MeArg* a) { return me_ext(c, 6, a[0].w + 1, 0, 0, 0, 1); }},
    {"room_left", "", ME_NUM, [](MeCtx& c, const MeArg*) { return me_ext(c, 11); }},
    {"room_right", "", ME_NUM, [](MeCtx& c, const MeArg*) { return me_ext(c, 12); }},
    // a copy of one of the game's enemies: what the level editor set for it where it was placed
    {"setting", "name:X", ME_NUM, [](MeCtx& c, const MeArg* a) {
       double v = 0;
       return setting_value(c.es->def.settings[(size_t)a[0].w].second.c_str(), c.h, &v) ? v : 0.0;
     }},
    {"own_state_running", "", ME_YESNO, [](MeCtx& c, const MeArg*) { return me_ext(c, 13); }},
};
static const int kNumMeCalls = (int)(sizeof kMeCalls / sizeof kMeCalls[0]);
// The calls that are not in the table, as each language has them in its own way
static const char* const kMeLuaOnly[] = {"wait", "every", "state"};

struct MeParam {
  char name[16];
  char type;
  bool optional;
};
static const int kMeParams = 6;
struct MeSig {
  MeParam p[kMeParams];
  int n, table_from;   // (the first one that is a field of Lua's table; n: none is)
  char wasm[32];       // wasm3's signature
};
static const MeSig* me_sigs() {
  static const std::vector<MeSig> s_all = [] {
    std::vector<MeSig> all((size_t)kNumMeCalls);
    for (int i = 0; i < kNumMeCalls; i++) {
      MeSig& s = all[(size_t)i];
      memset(&s, 0, sizeof s);
      s.table_from = -1;
      std::string w = kMeCalls[i].ret == ME_NUM ? "F(" : kMeCalls[i].ret == ME_YESNO ? "i(" : "v(";
      for (const char* a = kMeCalls[i].args; *a && s.n < kMeParams;) {
        if (*a == '{') s.table_from = s.n, a++;
        MeParam& p = s.p[s.n++];
        size_t k = 0;
        while (*a && *a != ':' && k + 1 < sizeof p.name) p.name[k++] = *a++;
        p.type = a[0] ? a[1] : 'n';
        a += a[0] ? 2 : 0;
        if (*a == '?') p.optional = true, a++;
        if (*a == ',') a++;
        w += p.type == 'n' ? "F" : p.type == 'b' ? "i" : "*i";
      }
      if (s.table_from < 0) s.table_from = s.n;
      snprintf(s.wasm, sizeof s.wasm, "%s)", w.c_str());
    }
    return all;
  }();
  return s_all.data();
}

// One word, name or text into *out. false: why has the reason, after "me:<call>: " (both languages)
static bool me_name(EnemyScript* es, const MeParam& p, const char* s, size_t n, MeArg* out, char* why, size_t room) {
  char bad[48], hint[96];
  me_clean(s, n, bad, sizeof bad);
  out->s = s, out->len = n;
  const auto is = [&](const char* k) { return strlen(k) == n && !memcmp(k, s, n); };
  NearestName nearest(s, n);
  const auto one_of = [&](const std::vector<std::string>& names) {
    for (size_t i = 0; i < names.size(); i++) {
      if (is(names[i].c_str())) return out->w = (int)i, true;
      nearest.offer(names[i].c_str());
    }
    return false;
  };
  switch (p.type) {
    case 's': return true;
    case 't':
    case 'p':
    case 'f': {
      const char* const* words = p.type == 'f' ? kMeSides : kMeTargets;
      const int count = p.type == 'p' ? 1 : p.type == 't' ? 2 : 4;
      for (int i = 0; i < count; i++) {
        if (is(words[i])) return out->w = i, true;
        nearest.offer(words[i]);
      }
      snprintf(why, room, "%s must be %s, not \"%s\"%s", p.name,
               p.type == 'p' ? "\"player\"" : p.type == 't' ? "\"player\" or \"home\"" : "\"player\", \"away\", \"left\" or \"right\"", bad,
               nearest.say(hint, sizeof hint));
      return false;
    }
    case 'A': {
      if (one_of(es->def.anims)) return true;
      int k = -1, used = 0;   // (sprites without names: animation_<number>)
      if (es->def.anims.empty() && n < sizeof bad && sscanf(bad, "animation_%d%n", &k, &used) == 1 && used == (int)n && k >= 0)
        return out->w = k, true;
      snprintf(why, room, "this enemy has no animation \"%s\"%s", bad, nearest.say(hint, sizeof hint));
      return false;
    }
    case 'X':
      for (size_t i = 0; i < es->def.settings.size(); i++) {
        if (is(es->def.settings[i].first.c_str())) return out->w = (int)i, true;
        nearest.offer(es->def.settings[i].first.c_str());
      }
      snprintf(why, room, "this enemy has no setting \"%s\"%s", bad, nearest.say(hint, sizeof hint));
      return false;
    case 'L':
      if (one_of(es->def.lets_go)) return true;
      snprintf(why, room, "this enemy lets no \"%s\" go%s", bad, nearest.say(hint, sizeof hint));
      return false;
    case 'P':
      for (size_t i = 0; i < es->def.parts.size(); i++) {
        if (is(es->def.parts[i].name.c_str())) return out->w = (int)i, true;
        nearest.offer(es->def.parts[i].name.c_str());
      }
      snprintf(why, room, "this enemy has no part \"%s\"%s", bad, nearest.say(hint, sizeof hint));
      return false;
    case 'H':
      if (one_of(es->def.shots)) return out->own = true;
      for (int i = 0; i < kNumNamedShots; i++) {
        if (is(kNamedShots[i].name)) return out->w = i, true;
        nearest.offer(kNamedShots[i].name);
      }
      snprintf(why, room, "there is no shot \"%s\"%s", bad, nearest.say(hint, sizeof hint));
      return false;
    default: {   // S, V
      if (p.type == 'S' && one_of(es->def.sounds)) return out->own = true;
      if (p.type == 'V' && (n < 4 || memcmp(s, "VX_", 3))) {
        snprintf(why, room, "a voice's name begins with VX_, not \"%s\" (for other sounds: me:sound)", bad);
        return false;
      }
      const int id = es->def.sound_id && n < sizeof bad ? es->def.sound_id(bad) : -1;
      if (id >= 0) return out->w = id, true;
      snprintf(why, room, "there is no %s \"%s\"%s", p.type == 'V' ? "voice" : "sound", bad, nearest.say(hint, sizeof hint));
      return false;
    }
  }
}
static const char* me_wants(char type) {
  switch (type) {
    case 'n': return "a number";
    case 'b': return "true or false";
    case 't': return "\"player\" or \"home\"";
    case 'p': return "\"player\"";
    case 'f': return "\"player\", \"away\", \"left\" or \"right\"";
    case 'A': return "an animation's name";
    case 'H': return "a shot's name";
    case 'L': return "a name of its lets_go";
    case 'P': return "a part's name";
    case 'S': return "a sound's name";
    case 'V': return "a voice's name";
    case 'X': return "a setting's name";
    default: return "a text";
  }
}
static const double kShotFrom = 512;   // px from the enemy, each way
static double me_shoot(MeCtx& c, const MeArg& shot, const MeArg* o, double wait) {
  // (where it starts is often worked out, and somebody may have thrown the enemy meanwhile: no mistake that ends the script)
  if (std::fabs(o[2].n) > kShotFrom || std::fabs(o[3].n) > kShotFrom) {
    if (!(c.es->said & SAID_FAR)) {
      c.es->said |= SAID_FAR;
      mod_log(*c.es->mod, "shots left out: a shot starts at most %d pixels from its enemy (x and y of me:shoot)", (int)kShotFrom);
    }
    return 0.0;
  }
  if (!me_shot_ok(c)) return 0.0;
  // (the Host's key: "<type>:<id>:<name>" for a shot of the game, "own:<name>" for the enemy's own; "~SECONDS" behind it when it
  //  waits, then "@X,Y" when the script says where it starts, as hodai_vm.h shot_from reads it)
  char key[160];
  const auto& own = c.es->def.shots;
  if (shot.own) snprintf(key, sizeof key, "own:%s", own[(size_t)shot.w].c_str());
  else snprintf(key, sizeof key, "%d:%d:%s", kNamedShots[shot.w].type, kNamedShots[shot.w].id, kNamedShots[shot.w].name);
  const auto more = [&key](const char* f, auto... v) {
    const size_t n = strlen(key);
    snprintf(key + n, sizeof key - n, f, v...);
  };
  if (wait > 0) more("~%.4f", wait);
  if (!std::isnan(o[2].n) || !std::isnan(o[3].n)) more("@%.3f,%.3f", me_or(o[2], 0), me_or(o[3], 0));
  c.h->shoot(key, std::isnan(o[0].n) ? 0 : me_speed(o[0]), me_or(o[1], 0));
  return 1.0;
}

// What is wrong with values that are each fine alone
static const char* me_whole(const MeCall& c, const MeSig& s, const MeArg* a) {
  const bool later = !strcmp(c.name, "shoot_later"), shot = later || !strcmp(c.name, "shoot");
  if (later && !a[0].own) return "only one of its own shots can wait, not a shot of the game";
  for (int i = 0; i < s.n; i++) {
    if (s.p[i].type != 'n' || std::isnan(a[i].n)) continue;
    if (!strcmp(s.p[i].name, "speed") && a[i].n < 0 && !shot) return "speed can't be below 0";   // (a shot: backwards)
    if (later && i == 1 && !(a[i].n >= 0 && a[i].n <= 60)) return "it waits 0 to 60 seconds";
  }
  return nullptr;
}

// ---- Lua ----------------------------------------------------------------------------------------------------------------

static EnemyScript* es_of(lua_State* L) { return (EnemyScript*)lm_of(L)->enemy; }

// The enemy a me: call is for (argument 1): the one whose state runs. Raises with the reason
static EnemyRec* me_self(lua_State* L, const char* call) {
  EnemyScript* es = es_of(L);
  EnemyRec* r = es->cur;
  if (r && lua_type(L, 1) == LUA_TTABLE && lua_topointer(L, 1) == r->me) return r;
  if (lua_type(L, 1) != LUA_TTABLE || !lua_getmetatable(L, 1))
    luaL_error(L, "write me:%s(...) with a colon, on the enemy your state gets", call);
  luaL_error(L, "me:%s: this enemy does not think now (a state can only use the enemy it gets)", call);
  return nullptr;
}
static int me_bad(lua_State* L, const char* call, const MeParam& p, int idx) {
  const int t = lua_type(L, idx);
  if (t == LUA_TNIL || t == LUA_TNONE)
    return luaL_error(L, "me:%s: %s is missing: %s", call, p.name, me_wants(p.type));
  if (t == LUA_TNUMBER) return luaL_error(L, "me:%s: %s must be %s, not %f", call, p.name, me_wants(p.type), lua_tonumber(L, idx));
  return luaL_error(L, "me:%s: %s must be %s, not a %s", call, p.name, me_wants(p.type), lua_typename(L, t));
}
static void me_read(lua_State* L, EnemyScript* es, const MeCall& c, const MeParam& p, int idx, MeArg* out) {
  const int t = lua_type(L, idx);
  if ((p.type == 'A' || p.type == 'S') && t == LUA_TNUMBER && lua_tonumber(L, idx) >= 0 && lua_tonumber(L, idx) < 1e6)   // (its number, where one is worked out)
    return void(out->w = (int)lua_tonumber(L, idx));
  if ((t == LUA_TNIL || t == LUA_TNONE) && p.optional) return;
  if (p.type == 'n') {
    if (t != LUA_TNUMBER || !std::isfinite(lua_tonumber(L, idx))) me_bad(L, c.name, p, idx);
    out->n = lua_tonumber(L, idx);
    return;
  }
  if (p.type == 'b') {
    if (t != LUA_TBOOLEAN) me_bad(L, c.name, p, idx);
    out->n = lua_toboolean(L, idx);
    return;
  }
  if (t != LUA_TSTRING) me_bad(L, c.name, p, idx);
  size_t n = 0;
  const char* s = lua_tolstring(L, idx, &n);
  char why[256];
  if (!me_name(es, p, s, n, out, why, sizeof why)) luaL_error(L, "me:%s: %s", c.name, why);
}
static int me_own_state_wait(lua_State* L, EnemyRec* r) {
  r->own_running = true;
  return lua_yield(L, 0);
}
static int me_lua(lua_State* L) {
  const int k = (int)lua_tointeger(L, lua_upvalueindex(1));
  const MeCall& c = kMeCalls[k];
  const MeSig& s = me_sigs()[k];
  EnemyScript* es = es_of(L);
  EnemyRec* r = me_self(L, c.name);
  lm_charge(L, kMeCost);
  MeArg a[kMeParams];
  const int top = lua_gettop(L), most = 1 + s.table_from + (s.table_from < s.n ? 1 : 0);
  if (top > most) return luaL_error(L, "me:%s takes %d value%s, not %d", c.name, most - 1, most == 2 ? "" : "s", top - 1);
  for (int i = 0; i < s.table_from; i++) me_read(L, es, c, s.p[i], 2 + i, &a[i]);
  if (s.table_from < s.n && lua_type(L, most) > LUA_TNIL) {
    if (lua_type(L, most) != LUA_TTABLE) return luaL_error(L, "me:%s: its options are a table: {%s = ...}", c.name, s.p[s.table_from].name);
    lua_pushnil(L);
    while (lua_next(L, most)) {
      size_t n = 0;
      const char* key = lua_type(L, -2) == LUA_TSTRING ? lua_tolstring(L, -2, &n) : "?";
      int i = s.table_from;
      while (i < s.n && strcmp(s.p[i].name, key)) i++;
      if (i == s.n) {
        NearestName nearest(key, n);
        for (int j = s.table_from; j < s.n; j++) nearest.offer(s.p[j].name);
        char hint[96];
        return luaL_error(L, "me:%s has no option \"%s\"%s", c.name, key, nearest.say(hint, sizeof hint));
      }
      me_read(L, es, c, s.p[i], lua_gettop(L), &a[i]);
      lua_pop(L, 1);
    }
  }
  if (const char* why = me_whole(c, s, a)) return luaL_error(L, "me:%s: %s", c.name, why);
  const bool own_state = !strcmp(c.name, "own_state");
  if (own_state && !lua_isyieldable(L)) return luaL_error(L, "me:own_state waits, so it can't be used here (in a table.sort or string.gsub function)");
  MeCtx x = {es, r, es->host};
  double v = c.fn(x, a);   // (nothing in it raises)
  if (own_state && me_ext(x, 13) != 0) return me_own_state_wait(L, r);
  if (c.ret == ME_NONE) return 0;
  if (c.ret == ME_YESNO) lua_pushboolean(L, v != 0);
  else if (!std::isfinite(v)) lua_pushnumber(L, 0);
  else lua_pushnumber(L, v);
  return 1;
}
static double me_seconds(lua_State* L, const char* call) {
  if (lua_type(L, 2) != LUA_TNUMBER || !(lua_tonumber(L, 2) >= 0) || !std::isfinite(lua_tonumber(L, 2)))
    luaL_error(L, "me:%s: it takes a number of seconds, 0 or more", call);
  return lua_tonumber(L, 2);
}
// me:wait(seconds): the state goes on behind it that much later (0: next frame)
static int me_wait(lua_State* L) {
  EnemyRec* r = me_self(L, "wait");
  const double s = me_seconds(L, "wait");
  if (!lua_isyieldable(L)) return luaL_error(L, "me:wait can't be used here (in a table.sort or string.gsub function)");
  const double late = r->lag <= kMostLag ? std::fmin(r->lag, s) : 0;   // (a taken state makes up what it is behind)
  r->lag -= late;
  r->wait_until = r->time + s - late;
  return lua_yield(L, 0);
}
// me:every(seconds) -> true when it is due: at once in a new state, then each time that long has passed. Its timer is
// the line it stands on
static bool me_every_due(EnemyRec* r, const void* src, int line, double s) {
  for (EnemyRec::Every& e : r->everys)
    if (e.src == src && e.line == line) {
      if (r->time - e.last < s) return false;
      e.last = r->time;
      return true;
    }
  r->everys.push_back({src, line, r->time});
  return true;
}
static int me_every(lua_State* L) {
  EnemyRec* r = me_self(L, "every");
  const double s = me_seconds(L, "every");
  lm_charge(L, kMeCost);
  lua_Debug ar;
  if (!lua_getstack(L, 1, &ar) || !lua_getinfo(L, "Sl", &ar)) return luaL_error(L, "me:every: call it from the script");
  lua_pushboolean(L, me_every_due(r, ar.source, ar.currentline, s));
  return 1;
}
static int me_state(lua_State* L) {
  EnemyRec* r = me_self(L, "state");
  lua_pushstring(L, es_of(L)->states[(size_t)r->state].name.c_str());
  return 1;
}
// me.name = value the first time: any name that is no call
static int me_newindex(lua_State* L) {
  if (lua_type(L, 2) == LUA_TSTRING) {
    lua_rawgeti(L, LUA_REGISTRYINDEX, es_of(L)->calls_ref);
    lua_pushvalue(L, 2);
    if (lua_rawget(L, -2) != LUA_TNIL)
      return luaL_error(L, "me.%s is one of the enemy's calls (me:%s): give your value another name", lua_tostring(L, 2), lua_tostring(L, 2));
    lua_settop(L, 3);
  }
  lua_rawset(L, 1);
  return 0;
}

static int es_def_index(lua_State* L) {   // boar.<not there>
  const char* k = lua_type(L, 2) == LUA_TSTRING ? lua_tostring(L, 2) : "?";
  if (!strcmp(k, "first")) return lua_pushnil(L), 1;
  return luaL_error(L, "an enemy has .states, .first and .values, no .%s", k);
}
static int es_def_newindex(lua_State* L) {
  const char* k = lua_type(L, 2) == LUA_TSTRING ? lua_tostring(L, 2) : "?";
  if (strcmp(k, "first")) return luaL_error(L, "an enemy has .states, .first and .values, no .%s", k);
  lua_rawset(L, 1);
  return 0;
}
// hod.enemy("snort"): the enemy this script belongs to
static int es_api_enemy(lua_State* L) {
  EnemyScript* es = es_of(L);
  size_t n = 0;
  const char* id = luaL_checklstring(L, 1, &n);
  if (es->def.id.size() != n || memcmp(es->def.id.data(), id, n))
    return luaL_error(L, "hod.enemy(\"%s\"): this script belongs to the enemy \"%s\"", id, es->def.id.c_str());
  lua_rawgeti(L, LUA_REGISTRYINDEX, es->def_ref);
  return 1;
}
static int es_hod_index(lua_State* L) {   // hod.<not there>
  const char* k = lua_type(L, 2) == LUA_TSTRING ? lua_tostring(L, 2) : "?";
  static const char* const kMine[][2] = {{"rand", "me:random"}, {"rand_int", "me:random_int"}, {"every", "me:every"}, {"after", "me:wait"},
                                         {"sound", "me:sound"}, {"enemy_move", "me:velocity"}, {"enemy_shot", "me:shoot"},
                                         {"enemy_path", "me:follow_path"}, {"enemy_sprite", "me:play"}};
  for (const auto& m : kMine)
    if (!strcmp(k, m[0])) return luaL_error(L, "hod.%s is for mods; in an enemy's script use %s", k, m[1]);
  return luaL_error(L, "an enemy's script has no hod.%s", k);
}

// The script's own `hod` in place of a mod's, and `me`'s calls (inside the load's protected open)
static void es_open_lua(lua_State* L) {
  EnemyScript* es = es_of(L);
  lua_createtable(L, 0, kNumMeCalls + 3);   // the calls
  for (int i = 0; i < kNumMeCalls; i++) {
    lua_pushinteger(L, i);
    lua_pushcclosure(L, me_lua, 1);
    lua_setfield(L, -2, kMeCalls[i].name);
  }
  static const luaL_Reg kOwn[] = {{"wait", me_wait}, {"every", me_every}, {"state", me_state}, {nullptr, nullptr}};
  luaL_setfuncs(L, kOwn, 0);
  lua_pushvalue(L, -1);
  es->calls_ref = luaL_ref(L, LUA_REGISTRYINDEX);
  lua_createtable(L, 0, 3);                 // me's metatable
  lua_insert(L, -2);
  lua_setfield(L, -2, "__index");
  lua_pushcfunction(L, me_newindex);
  lua_setfield(L, -2, "__newindex");
  lua_pushliteral(L, "locked");
  lua_setfield(L, -2, "__metatable");
  es->me_mt_ref = luaL_ref(L, LUA_REGISTRYINDEX);

  lua_createtable(L, 0, 3);                 // what hod.enemy gives
  lua_newtable(L);
  lua_setfield(L, -2, "states");
  lua_newtable(L);
  lua_setfield(L, -2, "values");
  static const luaL_Reg kDefMeta[] = {{"__index", es_def_index}, {"__newindex", es_def_newindex}, {nullptr, nullptr}};
  luaL_newlib(L, kDefMeta);
  lua_pushliteral(L, "locked");
  lua_setfield(L, -2, "__metatable");
  lua_setmetatable(L, -2);
  es->def_ref = luaL_ref(L, LUA_REGISTRYINDEX);

  // hod: only what reads the level or the machine and is the same for every enemy
  static const char* const kKeep[] = {"log", "lerp", "clamp", "dist", "wall", "cell", "ray_cell", "stage_size", "is_host", "api"};
  lua_createtable(L, 0, (int)(sizeof kKeep / sizeof kKeep[0]) + 1);
  lua_getglobal(L, "hod");
  for (const char* k : kKeep) {
    lua_getfield(L, -1, k);
    lua_setfield(L, -3, k);
  }
  lua_pop(L, 1);
  lua_pushcfunction(L, es_api_enemy);
  lua_setfield(L, -2, "enemy");
  lua_createtable(L, 0, 2);
  lua_pushcfunction(L, es_hod_index);
  lua_setfield(L, -2, "__index");
  lua_pushliteral(L, "locked");
  lua_setfield(L, -2, "__metatable");
  lua_setmetatable(L, -2);
  lua_setglobal(L, "hod");
}

// After the script ran: its states and first state taken over, each mistake with its reason (inside a protected call)
static int es_tramp_take_states(lua_State* L) {
  EnemyScript* es = es_of(L);
  const char* id = es->def.id.c_str();
  lua_settop(L, 0);
  lua_rawgeti(L, LUA_REGISTRYINDEX, es->def_ref);   // 1
  if (lua_getfield(L, 1, "states") != LUA_TTABLE) return luaL_error(L, "%s: .states must stay a table", id);   // 2
  for (lua_pushnil(L); lua_next(L, 2); lua_pop(L, 1)) {   // 3 name, 4 state
    if (lua_type(L, 3) != LUA_TSTRING) return luaL_error(L, "%s: a state's name is a text (states.chase = ...)", id);
    const char* name = lua_tostring(L, 3);
    int enter = LUA_NOREF, frame = LUA_NOREF;
    if (lua_type(L, 4) == LUA_TFUNCTION) {
      lua_pushvalue(L, 4);
      frame = luaL_ref(L, LUA_REGISTRYINDEX);
    } else if (lua_type(L, 4) == LUA_TTABLE) {
      for (lua_pushnil(L); lua_next(L, 4);) {   // 5 field, 6 function
        const char* f = lua_type(L, 5) == LUA_TSTRING ? lua_tostring(L, 5) : "?";
        const bool e = !strcmp(f, "on_enter");
        if (!e && strcmp(f, "each_frame")) {
          NearestName nearest(f, strlen(f));
          nearest.offer("on_enter"), nearest.offer("each_frame");
          char hint[64];
          return luaL_error(L, "%s: state \"%s\" has a \"%s\"; a state has on_enter and each_frame%s", id, name, f, nearest.say(hint, sizeof hint));
        }
        if (lua_type(L, 6) != LUA_TFUNCTION) return luaL_error(L, "%s: state \"%s\": %s must be a function, not a %s", id, name, f, luaL_typename(L, 6));
        (e ? enter : frame) = luaL_ref(L, LUA_REGISTRYINDEX);
      }
      if (enter == LUA_NOREF && frame == LUA_NOREF) return luaL_error(L, "%s: state \"%s\" is empty: it needs on_enter or each_frame", id, name);
    } else {
      return luaL_error(L, "%s: state \"%s\" must be a function, or a table with on_enter and each_frame, not a %s", id, name, luaL_typename(L, 4));
    }
    size_t at = 0;
    while (at < es->states.size() && strcmp(es->states[at].name.c_str(), name) < 0) at++;
    es->states.insert(es->states.begin() + (ptrdiff_t)at, EnemyState{name, enter, frame});
  }
  lua_settop(L, 1);
  if (lua_getfield(L, 1, "values") != LUA_TTABLE) return luaL_error(L, "%s: .values is a table: {angry = false, shots_left = 3}", id);   // 2
  lua_newtable(L);   // 3 (the engine's own copy)
  lua_rawgeti(L, LUA_REGISTRYINDEX, es->calls_ref);   // 4
  for (lua_pushnil(L); lua_next(L, 2); lua_pop(L, 1)) {   // 5 name, 6 value
    if (lua_type(L, 5) != LUA_TSTRING) return luaL_error(L, "%s: .values: each value has a name ({angry = false})", id);
    lua_pushvalue(L, 5);
    if (lua_rawget(L, 4) != LUA_TNIL)
      return luaL_error(L, "%s: .values: %s is one of the enemy's calls (me:%s): give your value another name", id, lua_tostring(L, 5), lua_tostring(L, 5));
    lua_pop(L, 1);
    const int t = lua_type(L, 6);
    if (t != LUA_TNUMBER && t != LUA_TBOOLEAN && t != LUA_TSTRING)
      return luaL_error(L, "%s: .values: %s must be a number, true, false or a text, not a %s", id, lua_tostring(L, 5), lua_typename(L, t));
    lua_pushvalue(L, 5);
    lua_pushvalue(L, 6);
    lua_rawset(L, 3);
  }
  lua_pop(L, 1);
  es->values_ref = luaL_ref(L, LUA_REGISTRYINDEX);
  if (es->states.empty()) return luaL_error(L, "%s: it has no states (states.stand = function(me) ... end)", id);
  lua_settop(L, 1);
  if (lua_getfield(L, 1, "first") == LUA_TNIL) {   // 2
    if (es->states.size() > 1) return luaL_error(L, "%s: its first state is not set (.first = \"%s\")", id, es->states[0].name.c_str());
    es->first = 0;
    return 0;
  }
  const char* f = lua_type(L, 2) == LUA_TSTRING ? lua_tostring(L, 2) : nullptr;
  if (!f) return luaL_error(L, "%s: .first is a state's name, not a %s", id, luaL_typename(L, 2));
  NearestName nearest(f, strlen(f));
  for (size_t i = 0; i < es->states.size(); i++) {
    if (es->states[i].name == f) return es->first = (int)i, 0;
    nearest.offer(es->states[i].name.c_str());
  }
  char hint[96];
  return luaL_error(L, "%s: .first: there is no state \"%s\"%s", id, f, nearest.say(hint, sizeof hint));
}

// The message of an error in a state, with the state's name and, for a call that isn't there, the one that was meant
static void es_error_text(EnemyScript* es, const char* msg, char* out, size_t room) {
  char hint[96] = "";
  const char* m = msg ? strstr(msg, "a nil value (method '") : nullptr;
  if (m) {
    m += strlen("a nil value (method '");
    if (const char* e = strchr(m, '\'')) {
      NearestName nearest(m, (size_t)(e - m));
      for (const MeCall& c : kMeCalls) nearest.offer(c.name);
      for (const char* c : kMeLuaOnly) nearest.offer(c);
      nearest.say(hint, sizeof hint, "me:", "");
    }
  }
  snprintf(out, room, "state \"%s\": %s%s", es->states[(size_t)es->cur->state].name.c_str(), msg ? msg : "an error without a text", hint);
}

// A state begins: here, or `lag` seconds ago on the PC that decides
static void es_begin(EnemyScript* es, EnemyRec& r, int32_t state, double lag = 0) {
  r.holding = false;
  r.lag = lag;
  if (es->wasm) {
    r.wasm_state = state;
  } else {
    r.state = state;
    r.entering = es->states[(size_t)state].enter_ref != LUA_NOREF;
  }
  r.enter();
}
// The state r's script chose: it begins, or waits for the owner's word
static void es_choose(EnemyScript* es, EnemyRec& r, int32_t state) {
  if (!es->turn || !es->turn->follow) {
    es_begin(es, r, state);
    if (es->turn) es->turn->began = true;
    return;
  }
  r.holding = true, r.held = state, r.held_at = r.time;
}

// r's `me`, made at its first need (on the stack's top)
static void es_push_me(lua_State* L, EnemyScript* es, EnemyRec* r) {
  if (r->me_ref != LUA_NOREF) {
    lua_rawgeti(L, LUA_REGISTRYINDEX, r->me_ref);
    return;
  }
  lua_createtable(L, 0, 4);
  const int me = lua_gettop(L);
  lua_rawgeti(L, LUA_REGISTRYINDEX, es->me_mt_ref);
  lua_setmetatable(L, me);
  r->me = lua_topointer(L, me);
  lua_rawgeti(L, LUA_REGISTRYINDEX, es->values_ref);
  for (lua_pushnil(L); lua_next(L, me + 1); lua_pop(L, 1)) {   // me, the start values, name, value
    lua_pushvalue(L, -2);
    lua_pushvalue(L, -2);
    lua_rawset(L, me);
  }
  lua_settop(L, me);
  lua_pushvalue(L, me);
  r->me_ref = luaL_ref(L, LUA_REGISTRYINDEX);
}

// An enemy's values as a word has them: per value u16 the name's length, the name, u8 its type (0 false, 1 true, 2 f64, 3 i64,
// 4 a text: u32 its length), the value. Little-endian. Tables and functions stay on their PC
enum WordType : uint8_t { WV_FALSE, WV_TRUE, WV_NUM, WV_INT, WV_TEXT };
struct WordValue {
  const char* name;
  size_t name_n;
  WordType type;
  double num;
  int64_t whole;
  const char* text;
  size_t text_n;
};
static bool es_read_values(const std::vector<uint8_t>& b, std::vector<WordValue>* out) {
  size_t at = 0;
  const auto take = [&](void* to, size_t n) {
    if (b.size() - at < n) return false;
    memcpy(to, b.data() + at, n);
    at += n;
    return true;
  };
  if (b.size() > kWordBytes) return false;
  while (at < b.size()) {
    WordValue v = {};
    uint16_t n = 0;
    uint8_t type = 0;
    if (out->size() == kWordValues || !take(&n, 2) || !n || b.size() - at < n) return false;
    v.name = (const char*)b.data() + at, v.name_n = n, at += n;
    if (!take(&type, 1) || type > WV_TEXT) return false;
    v.type = (WordType)type;
    if (type == WV_NUM && !take(&v.num, 8)) return false;
    if (type == WV_INT && !take(&v.whole, 8)) return false;
    if (type == WV_TEXT) {
      uint32_t m = 0;
      if (!take(&m, 4) || b.size() - at < m) return false;
      v.text = (const char*)b.data() + at, v.text_n = m, at += m;
    }
    out->push_back(v);
  }
  return true;
}
static int es_tramp_give(lua_State* L) {
  EnemyScript* es = es_of(L);
  std::vector<uint8_t>& out = es->giving->values;
  lua_settop(L, 0);
  es_push_me(L, es, es->cur);
  const auto put = [&](const void* p, size_t n) { out.insert(out.end(), (const uint8_t*)p, (const uint8_t*)p + n); };
  size_t count = 0;
  for (lua_pushnil(L); lua_next(L, 1); lua_pop(L, 1)) {   // 1 me, 2 name, 3 value
    const int t = lua_type(L, 3);
    if (lua_type(L, 2) != LUA_TSTRING || (t != LUA_TBOOLEAN && t != LUA_TNUMBER && t != LUA_TSTRING)) continue;
    size_t n = 0, m = 0;
    const char* name = lua_tolstring(L, 2, &n);
    const char* text = t == LUA_TSTRING ? lua_tolstring(L, 3, &m) : nullptr;
    if (!n) continue;
    if (n > 0xFFFF || ++count > kWordValues || out.size() + n + m + 16 > kWordBytes) {
      es->giving->has_values = false;   // (too much: the others keep their own)
      return 0;
    }
    const uint16_t len = (uint16_t)n;
    put(&len, 2), put(name, n);
    const uint8_t type = t == LUA_TBOOLEAN ? (lua_toboolean(L, 3) ? WV_TRUE : WV_FALSE) : t == LUA_TSTRING ? WV_TEXT : lua_isinteger(L, 3) ? WV_INT : WV_NUM;
    put(&type, 1);
    if (type == WV_NUM) {
      const double v = lua_tonumber(L, 3);
      put(&v, 8);
    } else if (type == WV_INT) {
      const int64_t v = lua_tointeger(L, 3);
      put(&v, 8);
    } else if (type == WV_TEXT) {
      const uint32_t v = (uint32_t)m;
      put(&v, 4), put(text, m);
    }
  }
  return 0;
}
static int es_tramp_take(lua_State* L) {
  EnemyScript* es = es_of(L);
  lua_settop(L, 0);
  es_push_me(L, es, es->cur);                                   // 1
  lua_rawgeti(L, LUA_REGISTRYINDEX, es->calls_ref);             // 2
  for (lua_pushnil(L); lua_next(L, 1); lua_pop(L, 1)) {         // 3 name, 4 value: one the owner's enemy has not goes
    const int t = lua_type(L, 4);
    if (t != LUA_TBOOLEAN && t != LUA_TNUMBER && t != LUA_TSTRING) continue;
    lua_pushvalue(L, 3);
    lua_pushnil(L);
    lua_rawset(L, 1);
  }
  std::vector<WordValue> all;
  es_read_values(es->taking->values, &all);                     // (read before: it fits)
  for (const WordValue& v : all) {
    lua_settop(L, 2);
    lua_pushlstring(L, v.name, v.name_n);                       // 3
    lua_pushvalue(L, 3);
    if (lua_rawget(L, 2) != LUA_TNIL) continue;                 // (no value has the name of a call)
    lua_pop(L, 1);
    switch (v.type) {
      case WV_NUM: lua_pushnumber(L, v.num); break;
      case WV_INT: lua_pushinteger(L, v.whole); break;
      case WV_TEXT: lua_pushlstring(L, v.text, v.text_n); break;
      default: lua_pushboolean(L, v.type == WV_TRUE);
    }
    lua_rawset(L, 1);
  }
  return 0;
}

// One frame of the enemy that thinks now: its state from the top, or on from its me:wait
static int es_tramp_step(lua_State* L) {
  LuaMod* lm = lm_of(L);
  EnemyScript* es = (EnemyScript*)lm->enemy;
  EnemyRec* r = es->cur;
  lua_settop(L, 0);
  if (es->run_ref != LUA_NOREF) {   // (a think that was stopped before it could let its thread go)
    const int old = es->run_ref;
    es->run_ref = LUA_NOREF;
    luaL_unref(L, LUA_REGISTRYINDEX, old);
  }
  if (r->me_ref == LUA_NOREF) es_push_me(L, es, r), lua_settop(L, 0);
  const EnemyState& st = es->states[(size_t)r->state];
  lua_State* T;
  int nargs = 0;
  if (r->thread_ref != LUA_NOREF) {   // (behind its me:wait)
    lua_rawgeti(L, LUA_REGISTRYINDEX, r->thread_ref);
    T = lua_tothread(L, -1);
    es->run_ref = r->thread_ref, r->thread_ref = LUA_NOREF;
  } else {
    const int fn = r->entering ? st.enter_ref : st.frame_ref;
    if (fn == LUA_NOREF) return r->entering = false, 0;   // (only an on_enter: nothing to do each frame)
    if (es->spare_ref == LUA_NOREF) {
      lua_newthread(L);
      es->spare_ref = luaL_ref(L, LUA_REGISTRYINDEX);
    }
    lua_rawgeti(L, LUA_REGISTRYINDEX, es->spare_ref);
    T = lua_tothread(L, -1);
    es->run_ref = es->spare_ref, es->spare_ref = LUA_NOREF;
    lua_rawgeti(L, LUA_REGISTRYINDEX, fn);
    lua_rawgeti(L, LUA_REGISTRYINDEX, r->me_ref);
    lua_xmove(L, T, 2);
    nargs = 1;
  }
  int nres = 0;
  const int rc = lm_resume(L, lm, T, nargs, &nres);   // (T stays on L's stack: nothing collects it)
  const int ref = es->run_ref;
  es->run_ref = LUA_NOREF;
  if (rc == LUA_YIELD) {
    lua_pop(T, nres);
    r->thread_ref = ref;
    if (lm->pending_stop) return lm_raise_stop(L, lm);   // (its last instructions spent the budget: es_think drops the wait)
    return 0;
  }
  if (rc != LUA_OK) {   // (the thread is dead; its stack still stands)
    if (!lm->tb_len) lm_record_tb(T, lm, 0, true);
    char text[400];
    es_error_text(es, lua_type(T, -1) == LUA_TSTRING ? lua_tostring(T, -1) : nullptr, text, sizeof text);
    luaL_unref(L, LUA_REGISTRYINDEX, ref);
    if (lm->pending_stop) return lm_raise_stop(L, lm);
    lua_pushstring(L, text);
    return lua_error(L);
  }
  // done: where it goes next
  int next = -1;
  char bad[48];
  int type = LUA_TNIL;
  if (nres > 0) {
    type = lua_type(T, -nres);
    if (type == LUA_TSTRING) {
      size_t n = 0;
      const char* s = lua_tolstring(T, -nres, &n);
      for (size_t i = 0; i < es->states.size() && next < 0; i++)
        if (es->states[i].name.size() == n && !memcmp(es->states[i].name.data(), s, n)) next = (int)i;
      if (next < 0) me_clean(s, n, bad, sizeof bad);
    }
  }
  lua_settop(T, 0);
  if (es->spare_ref == LUA_NOREF) es->spare_ref = ref;
  else luaL_unref(L, LUA_REGISTRYINDEX, ref);
  if (lm->pending_stop) return lm_raise_stop(L, lm);
  if (next >= 0) {
    if (r->entering && es->turn && es->turn->follow) r->entering = false, r->enter();   // (should it go on in this state)
    es_choose(es, *r, next);
    return 0;
  }
  if (r->entering) r->enter();   // (on_enter is a small state of its own)
  r->entering = false;
  if (type == LUA_TNIL) return 0;
  if (type != LUA_TSTRING)
    return luaL_error(L, "state \"%s\" returned a %s: a state returns the next state's name, or nothing", st.name.c_str(), lua_typename(L, type));
  NearestName nearest(bad, strlen(bad));
  for (const EnemyState& s : es->states) nearest.offer(s.name.c_str());
  char hint[96];
  return luaL_error(L, "state \"%s\" returned \"%s\": there is no such state%s", st.name.c_str(), bad, nearest.say(hint, sizeof hint));
}

// Lets go of a gone or restarted enemy's Lua values (arguments: registry references)
static int es_tramp_unref(lua_State* L) {
  for (int i = lua_gettop(L); i > 0; i--)
    if (lua_tointeger(L, i) != LUA_NOREF) luaL_unref(L, LUA_REGISTRYINDEX, (int)lua_tointeger(L, i));
  return 0;
}
static void es_unref(EnemyScript* es, int a, int b) {
  if (!es->lua || (a == LUA_NOREF && b == LUA_NOREF) || es->mod->off.load()) return;
  lua_pushcfunction(es->lua->L, es_tramp_unref);
  lua_pushinteger(es->lua->L, a);
  lua_pushinteger(es->lua->L, b);
  lm_call(es->lua, 2, 0, kHandlerBudget, kHandlerCpuMs);
}

// ---- WebAssembly --------------------------------------------------------------------------------------------------------

static const void* me_trap(EnemyScript* es, const char* fmt, ...) {
  va_list ap;
  va_start(ap, fmt);
  vsnprintf(es->trap, sizeof es->trap, fmt, ap);
  va_end(ap);
  return es->trap;
}
static EnemyScript* es_of_wasm(IM3Runtime rt) { return (EnemyScript*)((WasmMod*)m3_GetUserData(rt))->enemy; }
m3ApiRawFunction(me_wasm) {   // (every call of kMeCalls; the import's userdata is its place)
  const int k = (int)(intptr_t)_ctx->userdata;
  const MeCall& c = kMeCalls[k];
  const MeSig& s = me_sigs()[k];
  EnemyScript* es = es_of_wasm(runtime);
  if (!wm_pay(runtime, kMeCost)) return wm_pay_trap(runtime);
  if (!es->cur || !es->host) return me_trap(es, "me_%s: no enemy thinks now (only in think)", c.name);
  uint64_t* out = _sp;
  if (c.ret != ME_NONE) _sp++;
  MeArg a[kMeParams];
  for (int i = 0; i < s.n; i++) {
    const MeParam& p = s.p[i];
    if (p.type == 'n') {
      m3ApiGetArg(double, v);
      if (!std::isfinite(v) && !(std::isnan(v) && p.optional)) return me_trap(es, "me_%s: %s must be a number", c.name, p.name);
      a[i].n = v;
    } else if (p.type == 'b') {
      m3ApiGetArg(int32_t, v);
      a[i].n = v != 0;
    } else {
      m3ApiGetArgMem(const char*, v);
      m3ApiGetArg(int32_t, n);
      if (n < 0 || n > 65536) return me_trap(es, "me_%s: the length of %s is from 0 to 65536", c.name, p.name);
      if (n == 0 && p.optional) continue;
      m3ApiCheckMem(v, (size_t)n);
      char why[256];
      if (!me_name(es, p, v, (size_t)n, &a[i], why, sizeof why)) return me_trap(es, "me_%s: %s", c.name, why);
    }
  }
  if (const char* why = me_whole(c, s, a)) return me_trap(es, "me_%s: %s", c.name, why);
  MeCtx x = {es, es->cur, es->host};
  double v = c.fn(x, a);
  if (!std::isfinite(v)) v = 0;
  if (c.ret == ME_NUM) *(double*)out = v;
  else if (c.ret == ME_YESNO) *(int32_t*)out = v != 0;
  return m3Err_none;
}
m3ApiRawFunction(me_wasm_every) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, timer);
  m3ApiGetArg(double, s);
  EnemyScript* es = es_of_wasm(runtime);
  if (!wm_pay(runtime, kMeCost)) return wm_pay_trap(runtime);
  if (!es->cur || !(s >= 0) || !std::isfinite(s)) return me_trap(es, "me_every: in think only, with a number of seconds, 0 or more");
  const std::vector<EnemyRec::Every>& all = es->cur->everys;
  if (all.size() >= kWasmTimers && timer != all.back().line) {   // (numbers without end would fill the memory)
    bool known = false;
    for (const EnemyRec::Every& e : all) known = known || e.line == timer;
    if (!known) return me_trap(es, "me_every: more than %d timers in one state: use the same number again for the same timer", (int)kWasmTimers);
  }
  m3ApiReturn(me_every_due(es->cur, nullptr, timer, s));
}
m3ApiRawFunction(me_wasm_state) {
  m3ApiReturnType(int32_t);
  EnemyScript* es = es_of_wasm(runtime);
  if (!wm_pay(runtime, kMeCost)) return wm_pay_trap(runtime);
  if (!es->cur) return me_trap(es, "me_state: no enemy thinks now (only in think)");
  m3ApiReturn(es->cur->wasm_state);
}
m3ApiRawFunction(me_wasm_set_state) {   // (as a returned state in Lua: its time and its timers start over)
  m3ApiGetArg(int32_t, n);
  EnemyScript* es = es_of_wasm(runtime);
  if (!wm_pay(runtime, kMeCost)) return wm_pay_trap(runtime);
  if (!es->cur) return me_trap(es, "me_set_state: no enemy thinks now (only in think)");
  es_choose(es, *es->cur, n);
  m3ApiSuccess();
}
// The imports an enemy's module may have; anything else is refused when the module compiles
static bool es_link_wasm(WasmMod* wm, void*) {
  for (int i = 0; i < kNumMeCalls; i++) {
    char name[48];
    snprintf(name, sizeof name, "me_%s", kMeCalls[i].name);
    M3Result r = m3_LinkRawFunctionEx(wm->module, "hod", name, me_sigs()[i].wasm, me_wasm, (const void*)(intptr_t)i);
    if (r && r != m3Err_functionLookupFailed) return snprintf(wm->last_error, sizeof wm->last_error, "hod.%s: %s", name, r), false;
  }
  static const WasmImport kOthers[] = {{"me_every", "i(iF)", me_wasm_every}, {"me_state", "i()", me_wasm_state},
                                       {"me_set_state", "v(i)", me_wasm_set_state}, {"log", "v(i*i)", wapi_log},
                                       {"wall", "i(FF)", wapi_wall}, {"cell", "i(FF)", wapi_cell},
                                       {"ray_cell", "i(FFFF*i*)", wapi_ray_cell}, {"stage_size", "i(*)", wapi_stage_size},
                                       {"is_host", "i()", wapi_is_host}};
  for (const WasmImport& i : kOthers) {
    M3Result r = m3_LinkRawFunction(wm->module, "hod", i.name, i.sig, i.fn);
    if (r && r != m3Err_functionLookupFailed) return snprintf(wm->last_error, sizeof wm->last_error, "hod.%s: %s", i.name, r), false;
  }
  return true;
}
// The export `name`, when it is there: its form must be v(<args>). false: another form (why)
static bool es_export(EnemyScript* es, const char* name, const char* args, IM3Function* out) {
  IM3Function f = nullptr;
  if (m3_FindFunction(&f, es->wasm->rt, name) || !f) return true;
  bool ok = m3_GetRetCount(f) == 0 && m3_GetArgCount(f) == strlen(args);
  for (uint32_t i = 0; ok && args[i]; i++) ok = m3_GetArgType(f, i) == (args[i] == 'F' ? c_m3Type_f64 : c_m3Type_i32);
  if (!ok) return es->error = std::string("its export ") + name + (strcmp(args, "iF") ? " must take (me i32) and return nothing" : " must take (me i32, dt f64) and return nothing"), false;
  *out = f;
  return true;
}

// ---- loading, thinking, leaving -------------------------------------------------------------------------------------------

// A number as an enemy's script writes it (lua/lbh.h; mods' scripts keep theirs)
static double es_numeral(lua_State* L, double v) {
  LuaMod* lm = lm_of(L);
  const float f = (float)v;
  return lm && lm->enemy && std::isfinite(f) ? (double)f : v;
}
// The engine's parts an enemy's script needs, also in a start without mods. Any thread, any number of times
static bool enemy_engine_ready() {
  static std::once_flag s_once;
  static bool s_ok = false;
  std::call_once(s_once, [] {
    s_ok = thread_init() && clock_calibrate();
    bh_numeral_hook = es_numeral;
    if (s_ok && !g_lm_open_api) g_lm_open_api = api_open_lua;
  });
  return s_ok;
}

// Makes a kind's script. Never null; .error says why it can't run (its enemies then die at their first think)
static std::unique_ptr<EnemyScript> enemy_script_load(EnemyScriptDef def, void (*sink)(const char*)) {
  auto es = std::make_unique<EnemyScript>();
  es->def = std::move(def);
  if (!enemy_engine_ready() || !(es->mod = (Mod*)calloc(1, sizeof(Mod)))) return es->error = "no memory for its script", std::move(es);
  char id[sizeof Mod::id];
  snprintf(id, sizeof id, "enemy %s", es->def.id.c_str());
  mod_init(*es->mod, id, 0, sink);
  es->mod->api = 1;
  es->mod->debug = es->def.debug;
  es->mod->loading = true;
  const auto failed = [&](const char* why) {
    if (es->error.empty()) es->error = why;
    es->mod->off.store(true);
    es->mod->loading = false;
  };
  for (const auto& s : es->def.settings)
    if (double v; !setting_value(s.second.c_str(), nullptr, &v))
      return failed(("its setting \"" + s.first + "\" can't be read: " + s.second).c_str()), std::move(es);
  if (modlock_acquire(es->mod->lock, es->mod, WAIT_THINK) != LOCK_OK) return failed("its script could not be loaded now"), std::move(es);
  if (es->def.wasm) {
    if (es->def.code.size() > kWasmMaxBytes) failed("its module is over 4 MB");
    else es->wasm = wm_load(es->mod, (const uint8_t*)es->def.code.data(), (uint32_t)es->def.code.size(), es_link_wasm, nullptr, false);
    if (!es->wasm || es->mod->off.load()) failed(es->wasm && es->wasm->last_error[0] ? es->wasm->last_error : "no memory for its module");
    else if (es->wasm->enemy = es.get();
             !es_export(es.get(), "think", "iF", &es->w_think) || !es_export(es.get(), "start", "i", &es->w_start) ||
             !es_export(es.get(), "gone", "i", &es->w_gone))
      failed("");
    else if (!es->w_think) failed("its module has no export think(me i32, dt f64)");
  } else {
    es->lua = lm_new(es->mod);
    if (!es->lua) {
      failed("no memory for its script");
    } else {
      LuaMod* lm = es->lua;
      lm->enemy = es.get();
      lm->open_more = es_open_lua;
      const ScriptSrc src = {es->def.id.c_str(), es->def.code.data(), es->def.code.size()};
      bool ok = lm_load(lm, &src, 1);
      if (ok) {
        lua_pushcfunction(lm->L, es_tramp_take_states);
        ok = lm_call(lm, 0, 0, kLoadBudget, kLoadCpuMs) == ENTRY_OK;
      }
      if (!ok) failed(lm->last_error[0] ? lm->last_error : "its script was stopped while it loaded (too much work or memory)");
    }
  }
  es->mod->loading = false;
  modlock_release(es->mod->lock);
  es->version = 2166136261u;
  for (const char c : es->def.code) es->version = (es->version ^ (uint8_t)c) * 16777619u;
  if (!es->error.empty()) mod_log_must(*es->mod, "its script does not run: %s", es->error.c_str());
  return es;
}

// An enemy lost HP and lives, or its object is gone. Any thread, any lock: taken at the kind's next think
static void enemy_script_hurt(EnemyScript* es, uint64_t instance) {
  std::lock_guard<std::mutex> g(es->mail_mu);
  es->mail.push_back({instance, false});
}
static void es_take_mail(EnemyScript* es);
static void enemy_script_gone(EnemyScript* es, uint64_t instance) {
  {
    std::lock_guard<std::mutex> g(es->mail_mu);
    es->mail.push_back({instance, true});
  }
  if (!es->mod || modlock_acquire(es->mod->lock, es->mod, WAIT_TRY) != LOCK_OK) return;
  if (!es->cur) es_take_mail(es);
  modlock_release(es->mod->lock);
}
static bool es_wasm_call(EnemyScript* es, IM3Function f, const char* name, EnemyRec* r, const double* dt) {
  const int32_t me = r->slot;
  const void* av[2] = {&me, dt};
  return wm_call_fn(es->wasm, f, name, dt ? 2 : 1, av, kWasmHandlerUnits, kHandlerCpuMs) == WCALL_OK;
}
static void es_take_mail(EnemyScript* es) {   // (under the mod's lock, no enemy thinks)
  std::vector<EnemyScript::Mail> mail;
  {
    std::lock_guard<std::mutex> g(es->mail_mu);
    mail.swap(es->mail);
  }
  for (const EnemyScript::Mail& m : mail) {
    const auto it = es->recs.find(m.instance);
    if (it == es->recs.end()) continue;
    EnemyRec* r = it->second.get();
    if (!m.gone) {
      r->hurt_next = true;
      continue;
    }
    if (es->wasm) {
      if (es->w_gone && r->started) {   // (me_state answers in it; what needs the enemy itself does not)
        es->cur = r;
        es_wasm_call(es, es->w_gone, "gone", r, nullptr);
        es->cur = nullptr;
      }
      es->free_slots.push_back(r->slot);
    }
    es_unref(es, r->me_ref, r->thread_ref);
    es->recs.erase(it);
  }
}

// Whether this frame has room for one more think of the script. While some found none, the round stays: those that had
// their think in it leave the second half of each frame to the ones that still wait, so all of them get on
static bool es_room(EnemyScript* es, const EnemyRec& r) {
  const uint32_t f = g_budget_frame.load(std::memory_order_relaxed);
  const FrameUse& u = es->mod->budget.use[budget_owner()];
  const int64_t used = u.frame != f ? 0 : es->wasm ? u.wasm_ops : u.lua, room = es->wasm ? kThinkRoomWasm : kThinkRoomLua;
  if (es->round_frame != f) {
    if (!es->round_waits) es->round++;
    es->round_frame = f, es->round_waits = false;
  }
  const bool had = r.round == es->round;
  if (used < (had ? room / 2 : room)) return true;
  if (!had) es->round_waits = true;
  if (!(es->said & SAID_SKIP)) {
    es->said |= SAID_SKIP;
    mod_log(*es->mod, "its enemies need more than a frame's share of script work: some of them think a frame later");
  }
  return false;
}
// A think was stopped by its instructions or its time: counted once a frame. false: too often, the script is off now
static void es_over(EnemyScript* es, const EnemyRec& r, StopWhy why) {
  const uint32_t f = g_budget_frame.load(std::memory_order_relaxed);
  if (!(es->said & SAID_OVER)) {
    es->said |= SAID_OVER;
    mod_log_must(*es->mod, "state \"%s\" was stopped for this frame and starts over: %s (a loop needs a me:wait)",
                 es->states[(size_t)r.state].name.c_str(), stop_text(why));
    if (es->lua->tb_len > 1) mod_log(*es->mod, "traceback:\n%s", es->lua->tb);
  }
  if (es->over_frame == f && !es->over_at.empty()) return;
  es->over_frame = f;
  const uint64_t now = now_ms();
  es->over_at.push_back(now);
  while (now - es->over_at.front() > kOverWindowMs) es->over_at.erase(es->over_at.begin());
  if ((int)es->over_at.size() >= kOverFrames) {
    char text[160];
    snprintf(text, sizeof text, "state \"%s\" was stopped in %d frames within 10 s", es->states[(size_t)r.state].name.c_str(), kOverFrames);
    lm_fail_closed(es->lua, text);
  }
}

static EnemyThink es_step(EnemyScript* es, EnemyRec& r, double dt) {
  if (r.holding) {
    if (!es->turn || !es->turn->follow) {   // (this PC decides now)
      es_begin(es, r, r.held);
      if (es->turn) es->turn->began = true;
    } else if (r.time - r.held_at < kHoldSeconds || (es->lua && es->states[(size_t)r.state].frame_ref == LUA_NOREF)) {
      // (a state that is only an on_enter has nothing to go on with: what it chose stays, until a word comes or this PC decides)
      return r.hurt_next = false, EnemyThink::WAITED;
    }
    r.holding = false;
  }
  if (es->wasm) {
    if (!es_room(es, r)) return EnemyThink::SKIPPED;
    if (!r.started && es->w_start && !es_wasm_call(es, es->w_start, "start", &r, nullptr))
      return es->mod->off.load() ? EnemyThink::DEAD : EnemyThink::SKIPPED;   // (refused: asked again before its first think)
    const bool first = !r.started && es->w_start;
    r.started = true;
    if (first && !es_room(es, r)) return EnemyThink::SKIPPED;   // (a big start: its first think has the next frame)
    r.hurt = r.hurt_next, r.hurt_next = false;
    r.thinks++;
    const bool ok = es_wasm_call(es, es->w_think, "think", &r, &dt);
    if (es->mod->off.load()) return EnemyThink::DEAD;
    if (!ok) return r.hurt_next = r.hurt_next || r.hurt, EnemyThink::SKIPPED;
    r.round = es->round;
    return EnemyThink::RAN;
  }
  if (r.time < r.wait_until) return r.hurt_next = false, EnemyThink::WAITED;
  if (r.own_running) {
    MeCtx x = {es, &r, es->host};
    if (me_ext(x, 13) != 0) return r.hurt_next = false, EnemyThink::WAITED;
    r.own_running = false;
  }
  LuaMod* lm = es->lua;
  if (lm->depth || !es_room(es, r)) return EnemyThink::SKIPPED;
  r.hurt = r.hurt_next, r.hurt_next = false;
  r.thinks++;
  lm->soft = true;
  lm->cur_event = EV_THINK;
  lm->call_handler = -1;
  lua_pushcfunction(lm->L, es_tramp_step);
  const EntryResult e = lm_call(lm, 0, 0, kHandlerBudget, kHandlerCpuMs);
  lm->soft = false;
  lm->cur_event = EV_NONE;
  if (e == ENTRY_STOP_TIME) {   // (its state starts over next frame)
    const int waiting = r.thread_ref;
    r.thread_ref = LUA_NOREF;
    r.wait_until = 0, r.own_running = false;
    es_over(es, r, lm->soft_why);
    es_unref(es, waiting, LUA_NOREF);
  }
  if (es->mod->off.load()) return EnemyThink::DEAD;
  if (e == ENTRY_DECLARED) return r.hurt_next = r.hurt_next || r.hurt, EnemyThink::SKIPPED;   // (the frame's share of all scripts is spent)
  r.round = es->round;
  return EnemyThink::RAN;
}

// One frame of enemy `instance` (a number never used twice in a run); host answers for it during the call. dt in seconds.
// Enemies of one kind may think on several threads: a think waits for its turn
static EnemyRec& es_rec(EnemyScript* es, uint64_t instance) {
  std::unique_ptr<EnemyRec>& p = es->recs[instance];
  if (!p) {
    p = std::make_unique<EnemyRec>();
    p->instance = instance;
    if (es->free_slots.empty()) p->slot = es->slots++;
    else p->slot = es->free_slots.back(), es->free_slots.pop_back();
    if (es->lua) p->state = es->first, p->entering = es->states[(size_t)es->first].enter_ref != LUA_NOREF;
  }
  return *p;
}
// The game's step is about 1/60 s, not to the last bit: a frame counts as exactly that, as the old AI's did, and a half,
// quarter or whole number of them too, so waits and times fall on the same frame in every game
static double es_seconds(double dt) {
  double steps = dt > 0 ? (dt < 0.25 ? dt : 0.25) * hodai::kFps : 0;
  const double even = std::round(steps * 4) / 4;
  if (even > 0 && std::fabs(steps - even) < 0.02) steps = even;
  return steps / hodai::kFps;
}
// A frame in which the enemy does something else (a copy: its base's own attack): its script waits, its clock goes on
static void enemy_script_pass(EnemyScript* es, uint64_t instance, double dt) {
  if (!es->mod || modlock_acquire(es->mod->lock, es->mod, WAIT_THINK) != LOCK_OK) return;
  if (!es->cur) {
    EnemyRec& r = es_rec(es, instance);
    r.time += es_seconds(dt), r.frames++;
  }
  modlock_release(es->mod->lock);
}
static EnemyThink enemy_script_think(EnemyScript* es, uint64_t instance, hodai::Host& host, double dt, EnemyTurn* turn = nullptr) {
  if (!es->mod || es->mod->off.load()) return EnemyThink::DEAD;
  if (modlock_acquire(es->mod->lock, es->mod, WAIT_THINK) != LOCK_OK) {
    g_lock_skips.fetch_add(1, std::memory_order_relaxed);
    return EnemyThink::SKIPPED;
  }
  EnemyThink out = EnemyThink::DEAD;
  if (es->cur) {   // (this very script thinks on this thread: a game call in it ran another enemy)
    out = EnemyThink::SKIPPED;
  } else if (!es->mod->off.load()) {
    es_take_mail(es);
    EnemyRec& r = es_rec(es, instance);
    // (without a mod in the game nothing marks the frames for the budgets, bh_events.h ev_frame_mark: an enemy that is
    //  asked a second time in one is the first of the next)
    uint32_t f = g_budget_frame.load(std::memory_order_relaxed);
    if (r.seen_in == f && !ev_ready() && g_budget_frame.compare_exchange_strong(f, f + 1)) f++;
    r.seen_in = f;
    r.time += es_seconds(dt), r.frames++;
    es->cur = &r, es->host = &host, es->turn = turn;
    const auto clock = [&] {
      if (turn && turn->time) *turn->time = r.time;
      if (turn && turn->entered) *turn->entered = r.entered;
    };
    clock();
    host.time_in_state(r.time - r.entered);
    out = es_step(es, r, dt);
    if (turn) turn->holding = r.holding;
    clock();
    es->cur = nullptr, es->host = nullptr, es->turn = nullptr;
  }
  modlock_release(es->mod->lock);
  return out;
}

// Online, between two thinks of the enemy: what it is in now, for the others. false: not now (its script is busy or off)
static bool enemy_script_give(EnemyScript* es, uint64_t instance, EnemyWord* word) {
  *word = EnemyWord{};
  if (!es->mod || modlock_acquire(es->mod->lock, es->mod, WAIT_THINK) != LOCK_OK) return false;
  bool ok = !es->cur && !es->mod->off.load();
  if (ok) {
    EnemyRec& r = es_rec(es, instance);
    word->state = es->wasm ? r.wasm_state : r.state;
    word->age = r.time - r.entered;
    if (es->lua && r.me_ref != LUA_NOREF) {   // (before its first think it has the start values, as everywhere)
      word->has_values = true;
      es->cur = &r, es->giving = word;
      lua_pushcfunction(es->lua->L, es_tramp_give);
      const bool given = lm_call(es->lua, 0, 0, kHandlerBudget, kHandlerCpuMs) == ENTRY_OK;
      es->cur = nullptr, es->giving = nullptr;
      if (!given || !word->has_values) {
        word->has_values = false, word->values.clear();
        if (!(es->said & SAID_VALUES)) {
          es->said |= SAID_VALUES;
          mod_log(*es->mod, "its values are not sent to the other players: at most %d of them, %d KB together", (int)kWordValues, (int)(kWordBytes / 1024));
        }
      }
    }
  }
  modlock_release(es->mod->lock);
  return ok;
}
// The owner's word: the enemy is in that state from now on. false: not now (nothing changed), or not a word of this script
static bool enemy_script_take(EnemyScript* es, uint64_t instance, const EnemyWord& word) {
  std::vector<WordValue> all;
  if (!es->mod || !(word.age >= 0) || (word.has_values && !es_read_values(word.values, &all))) return false;
  if (!es->wasm && (word.state < 0 || (size_t)word.state >= es->states.size())) return false;
  if (modlock_acquire(es->mod->lock, es->mod, WAIT_THINK) != LOCK_OK) return false;
  bool ok = !es->cur && !es->mod->off.load();
  if (ok) {
    es_take_mail(es);
    EnemyRec& r = es_rec(es, instance);
    if (es->lua && word.has_values) {
      es->cur = &r, es->taking = &word;
      lua_pushcfunction(es->lua->L, es_tramp_take);
      ok = lm_call(es->lua, 0, 0, kHandlerBudget, kHandlerCpuMs) == ENTRY_OK;
      es->cur = nullptr, es->taking = nullptr;
    }
    if (ok) {
      const int waiting = r.thread_ref;   // (what the old state still had to do is over)
      r.thread_ref = LUA_NOREF, r.own_running = false;
      es_unref(es, waiting, LUA_NOREF);
      es_begin(es, r, word.state, std::fmin(word.age, 3600.0));
    }
  }
  modlock_release(es->mod->lock);
  return ok;
}

// The name of an enemy's state now ("" for none; WebAssembly: its number): debug views, tests. Not while it thinks
static std::string enemy_script_state(EnemyScript* es, uint64_t instance) {
  std::string out;
  if (!es->mod || modlock_acquire(es->mod->lock, es->mod, WAIT_OTHER) != LOCK_OK) return out;
  if (const auto it = es->recs.find(instance); it != es->recs.end())
    out = es->wasm ? std::to_string(it->second->wasm_state) : es->states[(size_t)it->second->state].name;
  modlock_release(es->mod->lock);
  return out;
}

}  // namespace bh
#endif
