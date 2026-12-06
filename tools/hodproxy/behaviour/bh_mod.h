// bh_mod.h: one loaded behaviour mod (spec v0.10: one Lua state per mod; v0.15: 16 MB across its Lua state and WASM
// instances; v0.5/v0.6: one recursive lock). The off flag is read lock-free by every table reader (v0.9/v0.10: a
// reader that sees it answers as withdrawn).
#pragma once
#include <atomic>
#include <cstdarg>
#include <cstdio>
#include <cstring>
#include "bh_memory.h"
#include "bh_modlock.h"
#include "bh_timers.h"
#include "bh_sharedstore.h"
#include "bh_deferred.h"
#include "bh_rules.h"
#include "bh_budget.h"
#include "bh_tiertime.h"
#include "bh_drawlist.h"
#include "bh_game.h"
#include "bh_dbgstats.h"   // (hod.debug.stats, mark / measure, net: follow-up B part 7)
#include "../charhost_tmpl.h"   // (host character templates: the HostChar below, bh_character_api.h)

namespace bh {

struct DataSet;   // bh_data.h
struct ModStore;  // bh_store.h (mod save data, v0.22)
struct BinSet;    // bh_bytes.h

static const int kMaxNetOwners = 16;              // players with their own net rate (bh_net.h)
static const int kFirstHostSeat = 12, kMaxHostChars = 4;   // host characters' seats 12-15 (v0.23 B)
// hod.grant_item's declared items: the Mod Loader's `items` data file (a block's behaviour.items, this start's numbers;
// bh_game_api.h grants_config). The only items a mod may give or take.
static const int kMaxGrants = 256;
struct Grant {
  uint16_t id;      // the item id 1-8330
  uint16_t index;   // its index within its type
  uint8_t type;     // the item type 1-15 (hod.item_kinds)
};
static const size_t kModLogCap = 64u << 10;      // script log bytes per mod per start (spec §5.11)
static const size_t kModDebugLogCap = 1u << 20;   // the same in debug mode (v0.20 A)
static const size_t kModEngineLogCap = 16u << 10; // the engine's own lines about the mod (refusals, stops, off): kept
                                                  // apart, so a mod that filled its log still shows why it went off

// A host character (v0.23 B-G, bh_character.h): its `character` line, its template, the `characters` data entry's
// keys, its script states (hod.state, at load) and its run-time switches. Written at load only, except the atomics.
static const int kMaxScriptStates = 16, kMaxCharCommands = 32, kCharMoveScales = 3, kMaxCharMotions = 128;
static const int kMaxMotionMap = 16;   // hod.motion_map's entries per character (Dana's DSS remaps 187-193: 7)
static const uint32_t kCharFacingAt = 592;   // (ctrl+592: 1 left, 0 right; both templates' ctrl vtable entry 15 writes it)
struct ScriptStateDecl {
  char id[41];
  int8_t slot;                 // its index in the template's slots (base state = slots[slot])
  bool air;                    // the no-floor interrupt is skipped (air moves); TryHurt never is
  int16_t motion;              // `motion`: the motion id its enter requests (-1: none, the previous motion stays)
  int enter, update, exit, display;   // Lua registry references (LUA_NOREF: none)
  int motion_end;              // Lua: motion_end(p), the game's motion-end call in this state (LUA_NOREF: none)
  void* wmod;                  // null: the Lua handlers above; else the WASM module (WasmMod*) that declared it
  bool wenter_args;            // WASM: enter returns i32 (its two record args, a | b << 8)
  void* wfn[4];                // WASM: enter, update, exit, display (IM3Function from the module's table; null none)
};
struct CharCommand {
  int32_t command, art, type;
};
struct CharMotion {            // a named motion (the `motions` data, spec v0.23 D): the id hod.play_motion requests
  char name[41];
  int16_t id;                  // a template free id, or the native motion an `action` entry remaps
  int16_t anim;                // the .opd animation index written to word 0 of each host player's copy of entry `id`
  bool remap;                  // an `action` entry (word 1 kept unless `loop` is given); else a new motion
  int8_t loop;                 // `loop`: 1 true (word 1 = 2), 0 false (word 1 = 0), -1 not given
  float speed;                 // the rate written with it (ctrl+12; 1: the art's own timing)
};
struct CharHeld {              // a `held` rule (characters.json): a native attack kept while its button is held
  int16_t state, release;      // the native state, and the change it would make on its own (setState(release))
  int16_t swing, motion;       // the motion the state plays, and the one that replaces it while held (-1: unresolved)
  uint32_t mask;               // the button's bits (a native_off suppress group's)
  char mname[41];              // `motion` as given (a named motion, resolved after the motions file)
  uint32_t phase_at;           // (audit A5) "phase": a ctrl i32/u32 field of the template written `phase_held` while
  int32_t phase_held, phase_release;   //  the button is held and `phase_release` at the release; 0: no phase named
};
static const int kMaxCharHeld = 4;
// A `hurt` rule (the character entry's "hurt", or hod.hurt_rule; spec v0.44 hurt_react): when TryHurt picks a reaction
// for this machine's player (its setState(26-30), charhost.h), the first matching rule sends the player to `to`
struct CharHurt {
  uint16_t kinds;              // bit k: the exe's hurt kind k (ctrl+692, 1-13); 0 when `native` is given
  int8_t native;               // the reaction TryHurt picked (26-30), 0: `kinds` is given
  int16_t from;                // only while in this state (a base state), 0: any; -1 while `from_name` waits
  int16_t to;                  // the state to go to (a base state, never death); 0 while `to_name` waits
  char from_name[41], to_name[41];   // a script state's or borrowed move's id, resolved after the scripts ("": a number)
};
static const int kMaxCharHurt = 8;
// A borrowed move (spec v0.31, CHARACTER_PARTS_DESIGN.md §9): another player module's native state, run in one of the
// host's script slots (the template's slots from the last one down). The proxy (charhost.h) loads the donor module,
// builds the donor's state object for the host's ctrl and puts it in the slot.
static const int kMaxCharBorrows = 4, kMaxBorrowFields = 8, kMaxBorrowRemaps = 8;
struct CharBorrow {
  char name[41];               // its script-state id (hod.set_state, WASM set_state, remap targets)
  int8_t donor;                // the donor's template (charhost::kTemplates index)
  int8_t slot;                 // its index in the host template's slots (base state = slots[slot])
  int16_t state;               // the donor's native state id
  int8_t attack;               // v0.31 "attack": the game's weapon-attack kind its enter starts (0 / 1), -1 none
  int nfields;
  uint16_t field_at[kMaxBorrowFields];   // ctrl offsets written at each enter (big-endian words), the host's values
  uint32_t field_val[kMaxBorrowFields];  //  put back when the player leaves the state
  int nremap;
  int16_t remap_from[kMaxBorrowRemaps];  // a donor state id the donor's code asks for while in this state...
  int16_t remap_to[kMaxBorrowRemaps];    // ...becomes this host state (resolved after the scripts load)
  char remap_name[kMaxBorrowRemaps][41]; // (a target given by name: "" for a number)
};
struct HostChar {
  char name[41], tmpl[17];
  int seat;
  int tmpl_index;              // charhost::kTemplates (-1: unknown: the load refuses it)
  int norder;                  // the data entry's "states" (0: the declaration order gives the slots)
  char order[kMaxScriptStates][41];
  int nstates;
  ScriptStateDecl states[kMaxScriptStates];
  uint32_t off_start;          // native_off groups off at spawn (the entry's list and the template's required ones)
  std::atomic<uint32_t> off_now;   // the groups off now (hod.native_off changes it; reset to off_start at each spawn)
  float move[kCharMoveScales];     // move.walk_speed, jump_velocity, gravity_scale at spawn (0: none)
  int8_t air_jumps;            // move.air_jumps_max at spawn (-1: native)
  std::atomic<int8_t> air_jumps_now;
  int ncmd;
  CharCommand cmd[kMaxCharCommands];   // the martial query's answers (the `command` kind; immutable after load)
  std::atomic<bool> fallen;    // its mod went off: the CH-2 fallback ran (bh_character.h char_fallen)
  int nmotions;
  CharMotion motions[kMaxCharMotions];   // the named motions (immutable after load; data order)
  int nheld;
  CharHeld held[kMaxCharHeld];   // the `held` rules (immutable after load)
  int nhurt;
  CharHurt hurt[kMaxCharHurt];   // the `hurt` rules (data first, then hod.hurt_rule's, in order; immutable after load)
  std::atomic<uint64_t> hurt_bad_said;   // hurt_react answers refused and logged (bit: a state number 0-62, 63 a name
                                         //  or another shape; reset at load)
  std::atomic<bool> hurt_busy_said;   // hurt_react's busy fallback to the rules logged (once per load)
  int nborrow;
  CharBorrow borrow[kMaxCharBorrows];   // the entry's "borrow" moves (immutable after load)
  std::atomic<bool> mute_voice;   // hod.mute_native_voice: the seat's voice cue answers "silent" (reset at load)
  std::atomic<uint32_t> mmap[kMaxMotionMap];   // hod.motion_map: ((id + 1) << 16) | anim per entry, 0 none (reset at
                                               //  load; a call writes them in order, a reader may see one mixed frame)
  uint16_t layout;             // the state record's 12-bit layout tag (its states and motions; set after the scripts load)
  uint64_t rec_times[8];       // the state record's last sends (ms; at most 8 a second, the channel's pacing)
  char select_voice[2][64];    // the entry's select_voice cue and cue_ja ("": none; bh_character_api.h char_config):
                               //  played when the seat is confirmed on Character Select (features.h behaviour_select_voice)
};

// hod.sound's handles (bh_sound.h, v0.45): the engine handle, the game's cue handle ((gen << 16) | slot) and the stage
// generation it was played in (g_stage_gen; a handle of another stage is stale)
static const int kMaxModSounds = 32;
struct ModSound {
  uint64_t h;
  uint32_t gh, gen;
};
// hod.preload_shot's asks (bh_game_api.h, v0.45): (category << 16) | id, at most 16 per stage generation
static const int kMaxModPreloads = 16;
struct ModPreloads {
  uint32_t gen;
  uint8_t n;
  bool cap_said;
  uint32_t key[kMaxModPreloads];
};

struct Mod {
  char id[48];
  uint16_t index;               // load order (chain ties, handle ownership)
  std::atomic<bool> off;        // failed closed (or never started)
  ModLock lock;
  ModMem mem;
  size_t logged;                // script bytes logged so far this start (hod.log, print)
  bool log_capped;
  size_t engine_logged;         // the engine's lines (mod_log)
  bool engine_capped;
  void (*sink)(const char* line);   // the proxy's log (logf); tests print
  uint64_t rng[2];              // hod.rand's state (xorshift128+; per mod, not synchronised between machines)
  DataSet* data;                // hod.data's files (bh_data.h; null without any), freed by the loader
  BinSet* bins;                 // hod.bytes's files (bh_bytes.h; null without any), freed by the loader
  bool debug;                   // debug mode (the Mod Loader's per-mod switch: a `debug 1` manifest line, v0.20 A)
  bool loading;                 // the loader is loading the mod (its scripts, hod_init): timers made now last the start
  bool rec_args_said;           // (bh_character.h: the bad state-record args line, once per start)
  TimerSet timers;              // hod.after / hod.every (bh_timers.h)
  int nhandlers;                // event registrations, Lua and WASM together (≤64, spec §5.1)
  uint32_t reg_seq;             // the next registration's order number (ties in the event chains)
  SharedStore shared;           // hod.shared (bh_shared.h; its blobs are freed by shared_free)
  DeferSet defer;               // deferred actions and queued notifications per owner (bh_deferred.h)
  ModRules rules;               // claims, damage/attack rules, modifiers, body overrides (bh_rules.h)
  uint16_t char_seats;          // its host characters' seats (bit n = character id n; `character` lines, v0.23 B): with
                                // any, its claims reach only players whose character id is one of them (ev_claims)
  int nchars;
  HostChar chars[kMaxHostChars];   // (bh_character.h fills the template, the data and the script states)
  ModBudget budget;             // this frame's spending per owner (bh_budget.h)
  ModTiming timing;             // handler CPU per runtime tier (bh_tiertime.h; HOD_BH_TIMING only)
  bool undone;                  // the fail-closed undo ran (bh_events.h ev_undo)
  size_t budget_logged;         // bytes of budget lines this start (their own cap: they never use up the engine's)
  DrawList draws[kDrawOwners];  // its draws per player (bh_draw_api.h; buffers allocated at the first draw)
  int draw_owner;               // the running outer entry's player (-1 none) and its list's mark (a stop cuts back)
  DrawMark draw_mark;
  int8_t sprites[16];           // hod.sprite ids (1-based) -> the engine's sprite table
  uint8_t nbanks;               // hod.sound_bank calls (bh_sound.h)
  uint8_t sound_n;              // hod.sound calls in frame sound_frame (16 per frame)
  uint32_t sound_frame;
  uint8_t music_n;              // hod.music calls in frame music_frame (4 per frame; bh_sound.h)
  uint32_t music_frame;
  ModSound sounds[kMaxModSounds];   // hod.sound's live handles (bh_sound.h; v0.45), under the mod's lock
  uint8_t nsounds;
  bool sounds_cap_said;         // (the "32 live sound handles" line, once per start)
  ModPreloads preloads;         // hod.preload_shot's asks this stage (bh_game_api.h; v0.45)
  uint64_t net_times[16][4];    // hod.net.send's last 4 sends per player (bh_net.h, 4 a second)
  int nsprites;
  ModStore* store;              // hod.store (bh_store.h; null: the mod has no uuid line, its status is "off")
  std::atomic<uint32_t> limits_said;   // mod_limit's warnings logged this start (bit per ModLimit; bit 31 memory)
  int8_t dbg_art;               // debug mode: the debug-font art's sprite id (bh_debugdraw.h; 0 none)
  uint32_t dd_frame[kDrawOwners];   // hod.debug draws: the frame counted and its draws so far, per player (each player's
  uint16_t dd_n[kDrawOwners];       //  entries are its own update's: one thread at a time, under the mod's lock)
  int nwatch;                   // hod.debug.watch's names, in the order first watched (their rows)
  char watch[32][24];
  DebugStats dstats;            // hod.debug.stats / mark / measure / net (bh_dbgstats.h; follow-up B part 7)
  int ngrants;                  // hod.grant_item's declared items (the `items` data file; set at each load and reload)
  Grant grants[kMaxGrants];
};

static void mod_init(Mod& m, const char* id, uint16_t index, void (*sink)(const char*)) {
  memset(m.id, 0, sizeof m.id);
  strncpy(m.id, id, sizeof m.id - 1);
  m.index = index;
  m.off.store(false);
  m.lock.owner.store(0);
  m.lock.depth = 0;
  mem_init(m.mem);
  m.logged = 0;
  m.log_capped = false;
  m.engine_logged = 0;
  m.engine_capped = false;
  m.sink = sink;
  m.data = nullptr;
  m.bins = nullptr;
  m.loading = false;
  m.rec_args_said = false;
  m.debug = false;
  timers_init(m.timers);
  m.nhandlers = 0;
  m.reg_seq = 0;
  memset(&m.shared, 0, sizeof m.shared);
  defer_init(m.defer);
  rules_init(m.rules);
  budget_init(m.budget);
  timing_init(m.timing);
  m.undone = false;
  m.budget_logged = 0;
  for (DrawList& d : m.draws) drawlist_init(d);
  m.draw_owner = -1;
  m.draw_mark = {0, 0, -1};
  m.nsprites = 0;
  m.store = nullptr;
  m.limits_said.store(0);
  m.dbg_art = 0;
  memset(m.dd_frame, 0, sizeof m.dd_frame);
  memset(m.dd_n, 0, sizeof m.dd_n);
  m.nwatch = 0;
  memset(m.watch, 0, sizeof m.watch);
  dstats_init(m.dstats);
  m.nbanks = 0;
  m.ngrants = 0;
  m.sound_n = 0;
  m.sound_frame = 0;
  m.music_n = 0;
  m.music_frame = 0;
  memset(m.sounds, 0, sizeof m.sounds);
  m.nsounds = 0;
  m.sounds_cap_said = false;
  memset(&m.preloads, 0, sizeof m.preloads);
  memset(m.net_times, 0, sizeof m.net_times);
  LARGE_INTEGER q;
  QueryPerformanceCounter(&q);
  uint64_t z = (uint64_t)q.QuadPart ^ ((uint64_t)index << 48) ^ (uint64_t)(uintptr_t)&m;
  for (int i = 0; i < 2; i++) {   // (splitmix64: never an all-zero state)
    z += 0x9E3779B97F4A7C15ull;
    uint64_t x = z;
    x = (x ^ (x >> 30)) * 0xBF58476D1CE4E5B9ull;
    x = (x ^ (x >> 27)) * 0x94D049BB133111EBull;
    m.rng[i] = (x ^ (x >> 31)) | (i == 0 ? 1 : 0);
  }
}

// The outermost entry's start and end (bh_lua.h): a stopped entry's draws go (v0.14)
static void draws_entry_begin(Mod& m) {
  int o = ts()->owner_scope;
  m.draw_owner = o >= 0 && o < kDrawOwners && m.draws[o].buf[0] ? o : -1;
  if (m.draw_owner >= 0) m.draw_mark = drawlist_mark(m.draws[o], g_frame_no.load(std::memory_order_relaxed));
}
static void draws_entry_end(Mod& m, bool ok) {
  int o = ts()->owner_scope;
  if (ok || o < 0 || o >= kDrawOwners || !m.draws[o].buf[0]) return;
  DrawMark none = {0, 0, -1};
  drawlist_cut(m.draws[o], m.draw_owner == o ? m.draw_mark : none);
}

// xorshift128+: 53 random bits as a double in [0, 1), or 64 raw bits
static inline uint64_t mod_rand_u64(Mod& m) {
  uint64_t s1 = m.rng[0];
  const uint64_t s0 = m.rng[1];
  m.rng[0] = s0;
  s1 ^= s1 << 23;
  m.rng[1] = s1 ^ s0 ^ (s1 >> 17) ^ (s0 >> 26);
  return m.rng[1] + s0;
}
static inline double mod_rand(Mod& m) { return (double)(mod_rand_u64(m) >> 11) * (1.0 / 9007199254740992.0); }
// uniform in [a, b] (b - a < 2^53, checked by the caller)
static inline int64_t mod_rand_int(Mod& m, int64_t a, int64_t b) {
  uint64_t span = (uint64_t)(b - a) + 1, lim = UINT64_MAX - UINT64_MAX % span, x;
  do x = mod_rand_u64(m);
  while (x >= lim);
  return a + (int64_t)(x % span);
}

// A budget line (bh_budget.h's format), outside the engine log's 16 KB: its own 32 KB per start (the meter's lines
// never hide a later "turned off" line; past the cap they stop, one notice)
static const size_t kModBudgetLogCap = 32u << 10;
static void mod_log_budget(Mod& m, const char* fmt, ...) {
  if (!m.sink || m.budget_logged > kModBudgetLogCap) return;
  char line[256];
  int n = snprintf(line, sizeof line, "%s: budget ", m.id);
  if (n < 0) return;
  va_list ap;
  va_start(ap, fmt);
  vsnprintf(line + n, sizeof line - (size_t)n, fmt, ap);
  va_end(ap);
  m.budget_logged += strlen(line);
  if (m.budget_logged > kModBudgetLogCap) snprintf(line, sizeof line, "%s: budget lines capped (32 KB) this start", m.id);
  m.sink(line);
}

// A budget verdict's log line (bh_budget.h's format) for the owner charged last; true unless the mod went over
static bool mod_budget(Mod& m, BudgetVerdict v) {
  if (v == BV_OK) return true;
  const ModBudget& b = m.budget;
  const FrameUse& u = b.use[b.last_owner];
  char who[16];
  budget_owner_name(b.last_owner, who, sizeof who);
  mod_log_budget(m, "%s: owner=%s pct=%d top=%s", v == BV_OVER ? "over" : "warning", who, budget_pct(u.lua, u.wasm_ops),
          u.top_what[0] ? u.top_what : "-");
  return v != BV_OVER;
}
// stage_end, under the mod's lock: this stage's peaks, one line per owner that spent anything, then a fresh stage
static void mod_budget_report(Mod& m) {
  ModBudget& b = m.budget;
  for (int o = 0; o < kBudgetOwners; o++) {
    const OwnerPeak& p = b.peak[o];
    if (!p.lua && !p.wasm_ops) continue;
    char who[16];
    budget_owner_name(o, who, sizeof who);
    mod_log_budget(m, "peak: owner=%s pct=%d lua=%lld/%lld wasm=%lld/%lld top=%s", who, p.pct, (long long)p.lua,
            (long long)kOwnerFrameLua, (long long)p.wasm_ops, (long long)kOwnerFrameWasmOps, p.what[0] ? p.what : "-");
    b.peak[o] = {};
  }
  b.warned = false;
}

// "<mod>: <text>", capped per start (one notice when a cap is reached). Plain C: no Lua, no engine lock.
// mod_log_script: what the mod logs (hod.log, print; 64 KB); mod_log: the engine's lines about the mod (16 KB apart).
static const size_t kLogLineMax = 4096 + 160;   // a formatted hod.log call (4 KB, v0.21 C) and its prefix

static void mod_log_v(Mod& m, bool script, const char* fmt, va_list ap) {
  bool& capped = script ? m.log_capped : m.engine_capped;
  size_t& used = script ? m.logged : m.engine_logged;
  size_t cap = script ? (m.debug ? kModDebugLogCap : kModLogCap) : kModEngineLogCap;
  if (capped || !m.sink) return;
  char line[kLogLineMax];
  int n = snprintf(line, sizeof line, "%s: ", m.id);
  if (n < 0) return;
  vsnprintf(line + n, sizeof line - (size_t)n, fmt, ap);
  size_t len = strlen(line);
  if (used + len > cap) {
    capped = true;
    snprintf(line, sizeof line, "%s: %s reached: further lines dropped this start", m.id,
             !script ? "engine log cap (16 KB)" : m.debug ? "log cap (1 MB, debug mode)" : "log cap (64 KB)");
    m.sink(line);
    return;
  }
  used += len;
  m.sink(line);
}

// The tick and owner columns of a script line (v0.20 B; v0.21 J follow-up 3): "t=<frame> <owner>", the owner being
// the player whose update runs this entry (p1-p16) or "-" (a global event, a timer, a menu)
static void log_cols(char* out, size_t n) {
  int o = ts()->owner_scope;
  unsigned t = (unsigned)g_frame_no.load(std::memory_order_relaxed);
  if (o >= 0 && o < 16)
    snprintf(out, n, "t=%u p%d", t, o + 1);
  else
    snprintf(out, n, "t=%u -", t);
}

static void mod_log(Mod& m, const char* fmt, ...) {
  va_list ap;
  va_start(ap, fmt);
  mod_log_v(m, false, fmt, ap);
  va_end(ap);
}

// The soft-limit and memory warnings (v0.20 B; v0.21 J follow-up 3): each logged once per start, in the engine's
// lines ("<mod>: limit: ..." / "<mod>: memory warning: ..."), so a mod maker sees a call refused by a cap before
// players hit it. Plain C (any thread; a flag raced by two workers logs at most twice).
enum ModLimit { LIM_DRAWS = 0, LIM_DRAW_FRAME, LIM_STRIKES, LIM_DEBUG_DRAWS, LIM_WATCH, LIM_TRACE, LIM_MEASURE, LIM_COUNT };
static void mod_limit(Mod& m, ModLimit which, const char* what) {
  uint32_t bit = 1u << which;
  if (m.limits_said.fetch_or(bit, std::memory_order_relaxed) & bit) return;
  mod_log(m, "limit: %s (logged once per start)", what);
}
// After an outermost entry: the mod's memory past 75% of its cap (once per start)
static void mod_mem_check(Mod& m) {
  size_t t = m.mem.total.load(std::memory_order_relaxed);
  if ((uint64_t)t * 4 <= (uint64_t)m.mem.cap * 3) return;
  if (m.limits_said.fetch_or(1u << 31, std::memory_order_relaxed) & (1u << 31)) return;
  mod_log(m, "memory warning: %zu KB of %zu KB (over 75%%; at the cap the mod is turned off)", t >> 10, m.mem.cap >> 10);
}

static void mod_log_script(Mod& m, const char* fmt, ...) {
  va_list ap;
  va_start(ap, fmt);
  mod_log_v(m, true, fmt, ap);
  va_end(ap);
}

}  // namespace bh
