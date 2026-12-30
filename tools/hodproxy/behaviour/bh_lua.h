// bh_lua.h: the Lua front end's VM layer (spec §7, v0.10-v0.17): one Lua state per mod with
//   - a capped allocator (bh_memory.h decisions; 16 MB per mod; refusals are uncatchable stops; the per-mod reserve
//     inside engine API functions; bytes grown are charged to the budget);
//   - a count hook every 1,000 instructions charging the instruction budget, checking the time guard and re-raising a
//     stop at every hook until the handler unwinds (hook count 1 after a stop, so a script pcall can't keep running);
//   - the charge hook the patched VM and libraries call for work that runs no instructions (lbh.h);
//   - protected entries that save and restore the stop state for nested same-mod entries (v0.16/v0.17);
//   - curated libraries: base without load/loadfile/dofile/collectgarbage (but "count")/print (to the mod's log),
//     table, string (no dump; patched limits), math (no random/randomseed), utf8; require only at load.
// Engine API functions (later) follow the three phases of v0.15: phase 1 reads arguments raw and raises only there;
// then bh_engine_enter (in_engine++), take/copy/release; phase 3 builds Lua values in steps that check
// bh_engine_dropped; bh_engine_leave. No C++ object with a destructor may be live across a Lua call that can raise
// (Lua errors are longjmps); in_engine is reset at every protected-call boundary, so a raise in phase 3 is safe.
#pragma once
#include <windows.h>
#include <cstdint>
#include <cstdlib>
#include <cstring>
extern "C" {
#include "lua/lua.h"
#include "lua/lauxlib.h"
#include "lua/lualib.h"
#include "lua/lbh.h"
}
#include "bh_handles.h"
#include "bh_mod.h"
#include "bh_stable.h"
#include "bh_store.h"
#include "bh_timeguard.h"

namespace bh {

static const int kHookStep = 1000;                                  // instructions per count hook (v0.13)
static const int64_t kHandlerBudget = 200000, kLoadBudget = 2000000;  // instructions (§2, ×10 at load v0.15)
static const double kHandlerCpuMs = 20.0, kLoadCpuMs = 200.0;       // CPU guard (v0.13/v0.15)
static const size_t kStackHeadroom = 256u << 10;                    // native stack needed to enter (v0.13)
static const int kTimeOverrunsFatal = 3;                            // Lua: 3 time stops within 10 s (v0.13)
static const uint64_t kTimeOverrunWindowMs = 10000;

struct LuaEntryState {   // saved and restored around nested same-mod entries (v0.16); the budget is shared (v0.17)
  bool pending_stop;
  StopWhy why;
  int in_engine;
  bool dropped;
  TimeGuard guard;
  bool active;
  lua_State* run;
};

struct ScriptSrc {
  const char* id;
  const char* text;
  size_t len;
};
struct LuaLoadCtx {   // kept in LuaMod (C memory): reaching it allocates nothing in the Lua state
  const ScriptSrc* scripts;
  int n;
  bool loading;
};

#ifdef HOD_FORK_HOST   // (OpenHoD: no count of its own)
static const int kMaxHandlers = INT32_MAX;   // hod.on registrations per mod (spec §5.1)
#else
static const int kMaxHandlers = 64;
#endif

struct LuaHandler {   // one hod.on registration (bh_api.h); kept sorted by (order, seq)
  uint8_t event;
  bool stage;               // registered in stage_start: dropped after stage_end (load registrations stay)
  int32_t order;
  uint32_t seq;
  int fn_ref, filter_ref;   // registry references (filter: LUA_NOREF without one)
  uint8_t miss;             // a blocking event's declared answer when the handler can't run (cast: CastAnswer)
  int32_t fkind, findex;    // cast / cast_preload: the filter's kind and index (-1: not in the filter), for the miss
                            // (item_use / pickup: the filter's item type and index)
  uint8_t result;           // item_use / pickup: the declared answer of a run that returns no answer (result=)
#ifdef HOD_FORK_HOST
  const bhfork::Owners* who;   // (api 2: whose players it hears, null everyone's; bh_values_events.h)
#endif
};

// A cast handler's declared miss (hod.on's miss=, load only): kept append-only so a hook can read it without the mod's
// lock (a mod whose lock is busy still gives its declared answer, v0.7 A)
struct CastMissDecl {
  int32_t order;
  uint32_t seq;
  int32_t fkind, findex;
  uint8_t miss;
  uint8_t event;   // cast, item_use or pickup
#ifdef HOD_FORK_HOST
  const bhfork::Owners* who;   // (the handler's)
#endif
};

struct LuaMod {
  Mod* mod;
  lua_State* L;
  lua_State* run;        // the thread that runs now when it isn't L (lm_resume: an enemy's state, bh_enemyscript.h), else null
  void (*open_more)(lua_State* L);   // run right after the hod table is made (an enemy's script: its own calls), or null
  void* enemy;           // the EnemyScript this state belongs to (bh_enemyscript.h), or null
  bool soft;             // the running entry is an enemy's think: a spent budget or time ends that think only, and the
                         //  caller counts it (never a fatal stop, no line in the log here)
  StopWhy soft_why;      // what ended the last soft entry (STOP_NONE: nothing)
  Stable<CastMissDecl> cast_misses;   // (entries never move: hooks read them with no lock; written before ncast_misses publishes them; never changed after)
  volatile LONG ncast_misses;
  int64_t budget_left;   // instructions left in the outermost active entry
  bool pending_stop;     // a stop waits to be raised (deferred stops, v0.15/v0.16)
  StopWhy why;
  bool fatal;            // a fatal stop happened: the mod fails closed after the outermost entry unwinds (v0.17)
  int in_engine;         // engine API depth (v0.16)
  bool dropped;          // the reserve ran out inside an engine function: its result is dropped (v0.15)
  bool active;           // an entry is running
  int depth;             // active entries (nested same-mod entries)
  TimeGuard guard;
  uint64_t overrun_ms[kTimeOverrunsFatal];   // times of the last time stops (ring)
  int overrun_n;
  // hod.last_stop / hod.clear_stop (spec v0.49): the latest survivable time stop, kept until clear_stop
  // (calloc'd zero: none). Written and read only inside the mod's own entries (the mod lock).
  struct {
    bool set;
    char handler[32];   // the outermost entry's label: its event, "timer", or the engine-called global's name
    int nth;            // 1-based number among the mod's handlers of that event, 0 when not a hod.on handler
    uint64_t at_ms;     // now_ms() at the stop
    double cpu_ms;      // the stopped entry's own CPU
    int count;          // survivable stops since the last clear
    int recent;         // stops within the last 10 s at that stop (the 3rd fails the mod closed)
  } last_stop;
  int64_t charged_total; // instructions charged in this start (stats)
  LuaLoadCtx load;       // the scripts while the mod loads (require)
  const char* call_name; // the global lm_call_global's trampoline looks up (read once, at the trampoline's start)
  char last_error[256];
  // hod.on (bh_api.h)
  LuaHandler* handlers;   // [handlers_cap]: grows (and moves) at a registration, read under the mod's lock only
  int handlers_cap, nhandlers;
  uint32_t handler_seq;
  uint64_t event_mask;   // bit per event with a handler (read before dispatching)
  int gc_pause;                 // the collector's pause as set (lm_gc_pace; 0: not yet)
  std::atomic<bool> has_vars;   // its scripts kept something in hod.vars (else a removed object has nothing to drop)
  bool reg_open;         // hod.on allowed outside the load (during stage_start)
  bool net_reg;          // hod.net.on is registering (api_on reads and clears it first)
  uint8_t cur_event;     // the event whose handler runs (log lines), 0 none
  bool replay;           // (v0.68) a remote copy's `input` replay runs (bh_character.h char_input_replay): is_replay
  int call_handler;      // the handler lm_emit's trampoline calls (an index into handlers)
  bool emit_failed;      // the last lm_emit_run had an entry that didn't end cleanly (a blocking event's miss)
  void* emit_ctx;        // lm_emit's EmitCtx for its trampoline (C memory: pushing it allocates nothing)
  int call_ref;          // the timer function timers_run's trampoline calls (a registry reference)
  // tracebacks (v0.20 B, v0.21 C): built by the entry's message handler where the error is raised, in this fixed
  // buffer (never the Lua heap, so one is made after a memory or budget stop too); the first error of an outermost
  // entry wins; logged when the entry fails the mod closed
  char tb[4096];
  size_t tb_len;
  const void* val_args;   // a state handler's arguments (EmitArg), when one is a text or table (bh_character.h), or null
  int val_nargs;
  void* rec_out;          // where a state's enter puts its two results (bh_character.h CharRecArgs), or null
  const void* emit_args;  // the running event's arguments (bh_api.h's EmitArg array) for the traceback, or null
  int emit_nargs;
  // host characters (bh_character.h): each script state's id string, interned at hod.state (LUA_NOREF: none)
  int (*char_id_refs)[kMaxScriptStates];   // (a row for each of the mod's nchars: lm_new, lm_close)
};

static const int kTraceFrames = 16;
// The running event's arguments, formatted for a traceback (installed by bh_api.h; plain C)
static size_t (*g_lm_format_args)(LuaMod* lm, char* out, size_t room) = nullptr;

static inline LuaMod* lm_of(lua_State* L) { return *(LuaMod**)lua_getextraspace(L); }

// --- stops ----------------------------------------------------------------------------------------------------------

static const char* stop_text(StopWhy w) {
  switch (w) {
    case STOP_BUDGET: return "instruction budget spent";
    case STOP_MEMORY: return "memory cap (16 MB) reached";
    case STOP_TIME: return "CPU time guard (20 ms)";
    case STOP_OFF: return "the mod was turned off";
    case STOP_ERROR: return "error";
    default: return "stopped";
  }
}

// Marks a stop: the hook raises it at the next instruction and at every one after until the entry unwinds
// The Lua thread that runs now
static inline lua_State* lm_run(LuaMod* lm) { return lm->run ? lm->run : lm->L; }
// A stop that ends its entry only: a time stop, and in a soft entry a spent budget
static inline bool lm_survivable(const LuaMod* lm, StopWhy w) { return w == STOP_TIME || (lm->soft && w == STOP_BUDGET); }
static void lm_set_stop(LuaMod* lm, StopWhy w) {
  if (!lm->pending_stop || lm_survivable(lm, lm->why)) lm->why = w;   // (a fatal reason replaces a time stop)
  lm->pending_stop = true;
  if (!lm_survivable(lm, w)) lm->fatal = true;
  // (lm->L is null while lua_newstate runs: a refusal there only marks the stop, and lua_newstate returns null)
  if (lua_State* L = lm_run(lm)) lua_sethook(L, lua_gethook(L), LUA_MASKCOUNT, 1);
}

static void lm_record_tb(lua_State* L, LuaMod* lm, int level, bool names);

static int lm_raise_stop(lua_State* L, LuaMod* lm) {
  // (the traceback here, while the stack is intact: a spent budget refuses the message string below, and Lua raises
  //  a refused allocation as a memory error, for which it never calls the entry's message handler)
  if (!lm->tb_len) lm_record_tb(L, lm, 0, true);
  lua_sethook(L, lua_gethook(L), LUA_MASKCOUNT, 1);   // (keep re-raising until the entry unwinds)
  lua_pushfstring(L, "hod: stopped: %s", stop_text(lm->why));
  return lua_error(L);
}

// --- the count hook and the charge hook -----------------------------------------------------------------------------

static void lm_hook(lua_State* L, lua_Debug* ar) {
  (void)ar;
  LuaMod* lm = lm_of(L);
  if (!lm->active) return;
  if (lm->pending_stop || lm->mod->off.load(std::memory_order_relaxed)) {
    if (!lm->pending_stop) lm_set_stop(lm, STOP_OFF);
    lm_raise_stop(L, lm);
    return;
  }
  lm->budget_left -= kHookStep;
  lm->charged_total += kHookStep;
  if (lm->budget_left <= 0) {
    lm_set_stop(lm, STOP_BUDGET);
    lm_raise_stop(L, lm);
    return;
  }
  if (guard_check(lm->guard)) {
    lm_set_stop(lm, STOP_TIME);
    lm_raise_stop(L, lm);
  }
}

static void lm_charge(lua_State* L, size_t units) {
  LuaMod* lm = lm_of(L);
  if (!lm || !lm->active || !units) return;
  int64_t u = units > (size_t)INT32_MAX ? INT32_MAX : (int64_t)units;
  lm->budget_left -= u;
  lm->charged_total += u;
  if (lm->budget_left > 0 && !lm->pending_stop) return;
  if (!lm->pending_stop) lm_set_stop(lm, STOP_BUDGET);
  if (lm->in_engine == 0) lm_raise_stop(L, lm);   // (library code: raise now, a long C loop runs no hook)
}

// --- the allocator --------------------------------------------------------------------------------------------------

static void* lm_alloc(void* ud, void* ptr, size_t osize, size_t nsize) {
  LuaMod* lm = (LuaMod*)ud;
  if (!ptr) osize = 0;   // (osize is a type tag for new blocks)
  if (nsize == 0) {
    free(ptr);
    mem_book(lm->mod->mem, osize, 0, true);
    return nullptr;
  }
  AllocCtx c;
  c.in_engine = lm->in_engine;
  c.active = lm->active;
  c.budget_spent = lm->active && (lm->budget_left <= 0 || (lm->pending_stop && lm->why != STOP_TIME));
  c.time_up = false;
  // (while an excluded call runs its time isn't taken off yet: exclusion_end)
  if (lm->active && nsize > osize && lm->guard.deadline_qpc && !lm->guard.open && guard_check(lm->guard)) c.time_up = true;
  StopWhy why;
  AllocVerdict v = mem_decide(lm->mod->mem, c, osize, nsize, &why);
  if (v == ALLOC_REFUSE_STOP) {
    lm_set_stop(lm, why);
    // (a memory error never reaches the message handler: the traceback is taken here; "Sl" only, no name lookup,
    //  while the VM is inside an allocation)
    if (lm->L && lm->active && !lm->tb_len) lm_record_tb(lm_run(lm), lm, 0, false);
    return nullptr;
  }
  if (v == ALLOC_REFUSE_DROP) {
    lm->dropped = true;
    return nullptr;
  }
  void* p = realloc(ptr, nsize);
  if (!p) {   // (the process heap itself is out: a memory stop)
    lm_set_stop(lm, STOP_MEMORY);
    return nullptr;
  }
  mem_book(lm->mod->mem, osize, nsize, true);
  if (v == ALLOC_OK_STOP || v == ALLOC_OK_TIME) lm_set_stop(lm, why);
  if (nsize > osize && lm->active) {   // bytes grown are charged (v0.10)
    int64_t u = (int64_t)((nsize - osize) / kBytesPerInstr);
    lm->budget_left -= u;
    lm->charged_total += u;
    if (lm->budget_left <= 0 && !lm->pending_stop) lm_set_stop(lm, STOP_BUDGET);
  }
  return p;
}

static int lm_panic(lua_State* L) {
  // Unreachable by design: every call that can raise runs inside lm_call (the unprotected-raise rule there). If it is
  // reached anyway, Lua calls abort() after this returns: there is no safe recovery, so the rule must hold.
  LuaMod* lm = lm_of(L);
  if (lm) mod_log_must(*lm->mod, "Lua panic (unprotected error): the mod is turned off");
  if (lm) lm->mod->off.store(true);
  return 0;   // (Lua aborts after this)
}

// --- engine API functions: phase markers ------------------------------------------------------------------------------

static inline void bh_engine_enter(lua_State* L) { lm_of(L)->in_engine++; }
static inline void bh_engine_leave(lua_State* L) {
  LuaMod* lm = lm_of(L);
  if (lm->in_engine > 0) lm->in_engine--;
}
// Phase 3: true when the engine function must stop building and return nil (the reserve ran out, v0.15)
static inline bool bh_engine_dropped(lua_State* L) { return lm_of(L)->dropped; }

// --- curated libraries ------------------------------------------------------------------------------------------------

// The events of spec §5.1, by number (0: none); hod.on (bh_api.h) takes these names
enum EventId : uint8_t {
  EV_NONE = 0, EV_FRAME, EV_TICK, EV_BEFORE_UPDATE, EV_AFTER_UPDATE, EV_STAGE_START, EV_STAGE_END, EV_SPAWN,
  EV_REMOVE, EV_DEATH, EV_REVIVE, EV_INPUT, EV_CAST, EV_CAST_PRELOAD, EV_EQUIP, EV_HURT, EV_HIT, EV_ATTACK, EV_MP_GAIN,
  EV_MASTERY, EV_SUBWEAPON_COST, EV_ANIM, EV_DRAW_BODY, EV_MENU, EV_NET, EV_THINK, EV_DYING, EV_SHOT_THINK, EV_STORE,
  EV_CHARACTER_SPAWN, EV_CHARACTER_OFF, EV_STATE_ENTER, EV_STATE_EXIT, EV_LAND, EV_DISPLAY, EV_ITEM_USE, EV_PICKUP,
  EV_CAST_FIRE, EV_HURT_REACT, EV_HURTBOX_TOUCH, EV_ROOM_CHANGED, EV_BOSS_DEFEATED, EV_STAGE_CLEARED, EV_GIMMICK,
  EV_BOSS_ROOM, EV_GRABBED, EV_THROWN, EV_THROW_LAND, EV_THROW_HIT, EV_GRAB_END, EV_SWITCHED, EV_COUNT
};
static const char* const kEventNames[EV_COUNT] = {
    "-",      "frame", "tick",  "before_update", "after_update", "stage_start", "stage_end",      "spawn",
    "remove", "death", "revive", "input",        "cast",         "cast_preload", "equip",         "hurt",
    "hit",    "attack", "mp_gain", "mastery",    "subweapon_cost", "anim",       "draw_body",      "menu",
    "net:",   "think", "dying", "shot_think", "store",
    "character_spawn", "character_off", "state_enter", "state_exit", "land", "display", "item_use", "pickup",
    "cast_fire", "hurt_react", "hurtbox_touch",
    "room_changed", "boss_defeated", "stage_cleared", "gimmick",   // (level events)
    "boss_room", "grabbed", "thrown", "throw_land", "throw_hit", "grab_end",
    "switched"};   // (OpenHoD only too, refused the same:
                                             //  src/hod/levelevents, src/hod/bossroom, src/hod/grab, src/hod/stageorder)
                                             // (net: hod.net.on only, bh_net.h; think, dying, shot_think: a
                                             //  mod's own enemies and shots, bh_enemies.h; character_spawn ..
                                             //  display and hurt_react (Lua only): a mod's host characters,
                                             //  bh_character.h, v0.23 E; hurtbox_touch: the mod's own touch boxes,
                                             //  bh_hurtbox.h)

static const int kLogNodes = 256;        // values formatted per call (v0.21 C)
static const size_t kLogBytes = 4096;    // output per call (v0.21 C)
static const int kLogNodeCost = 8;       // instructions per value; output bytes cost 1/16 each (v0.21 C)
static int64_t g_log_t0;                 // log times count from the first Lua state (made at boot, one thread)

// Logs the values from index first on as one line: "[level] <seconds> <event> <script>:<line>: v1<TAB>v2...".
// Values print, others by type only (never __tostring or any metamethod, v0.17/v0.21); control characters other
// than tab become spaces; at most 256 values and 4 KB (then "..."). Metered (v0.21 C): charged before the line is
// kept; a spent budget leaves the stop pending (raised after this function, v0.15). Phase 1 reads the caller's
// line (lua_getstack/lua_getinfo raise nothing); phases 2-3 are plain C (nothing can raise).
static int lm_log_values(lua_State* L, int first, const char* level) {
  LuaMod* lm = lm_of(L);
  char where[80] = "?";
  lua_Debug ar;
  if (lua_getstack(L, 1, &ar) && lua_getinfo(L, "Sl", &ar) && ar.currentline > 0)
    snprintf(where, sizeof where, "%s:%d", ar.short_src, ar.currentline);
  bh_engine_enter(L);
  char buf[kLogBytes + 4];
  size_t n = 0;
  bool cut = false;
  int top = lua_gettop(L), nodes = 0;
  for (int i = first; i <= top && !cut; i++) {
    if (++nodes > kLogNodes) {
      cut = true;
      break;
    }
    char part[64];
    const char* s = part;
    size_t len = 0;
    switch (lua_type(L, i)) {
      case LUA_TSTRING: s = lua_tolstring(L, i, &len); break;   // (a string: no conversion, no allocation)
      case LUA_TNUMBER:
        if (lua_isinteger(L, i))
          len = (size_t)snprintf(part, sizeof part, "%lld", (long long)lua_tointeger(L, i));
        else
          len = (size_t)snprintf(part, sizeof part, "%.14g", lua_tonumber(L, i));
        break;
      case LUA_TBOOLEAN: s = lua_toboolean(L, i) ? "true" : "false"; len = strlen(s); break;
      case LUA_TNIL: s = "nil"; len = 3; break;
      case LUA_TLIGHTUSERDATA: len = (size_t)snprintf(part, sizeof part, "<handle>"); break;
      default: len = (size_t)snprintf(part, sizeof part, "<%s>", lua_typename(L, lua_type(L, i))); break;
    }
    if (i > first) {
      if (n >= kLogBytes) {
        cut = true;
        break;
      }
      buf[n++] = '\t';
    }
    size_t room = kLogBytes - n;
    if (len > room) {
      len = room;
      cut = true;
    }
    for (size_t k = 0; k < len; k++) {
      unsigned char c = (unsigned char)s[k];
      buf[n++] = (c < 0x20 && c != '\t') || c == 0x7f ? ' ' : (char)c;
    }
  }
  if (cut) {
    memcpy(buf + n, "...", 3);
    n += 3;
  }
  buf[n] = 0;
  lm_charge(L, (size_t)nodes * kLogNodeCost + n / 16);   // (in_engine > 0: a spent budget only marks the stop)
  double secs = qpc_to_ms(qpc_now() - g_log_t0) / 1000.0;
  char cols[32];
  log_cols(cols, sizeof cols);
  mod_log_script(*lm->mod, "[%s] %.3f %s %s %s: %s", level, secs, cols,
          kEventNames[lm->cur_event < EV_COUNT ? lm->cur_event : 0], where, buf);
  bh_engine_leave(L);
  return 0;
}

static int lm_print(lua_State* L) { return lm_log_values(L, 1, "info"); }   // (v0.20 B: print = hod.log("info", ...))

static int lm_collectgarbage(lua_State* L) {
  const char* opt = luaL_optstring(L, 1, "collect");
  if (strcmp(opt, "count") != 0) return luaL_error(L, "collectgarbage: only \"count\" is available");
  int k = lua_gc(L, LUA_GCCOUNT, 0), b = lua_gc(L, LUA_GCCOUNTB, 0);
  lua_pushnumber(L, (lua_Number)k + ((lua_Number)b / 1024));
  return 1;
}

static int lm_require(lua_State* L);

// Appends a traceback of L's stack from `level` up (≤16 frames, "  at <script>:<line> in <function>") to out (room
// bytes, NUL kept); returns the bytes added. lua_getstack and lua_getinfo raise nothing and allocate nothing here
// ("Sln"). Charged by the caller (8 per frame, 1/16 per byte).
static size_t lm_trace_frames(lua_State* L, int level, char* out, size_t room, int* frames, bool names) {
  size_t n = 0;
  *frames = 0;
  lua_Debug ar;
  for (int lv = level; lv < level + kTraceFrames && lua_getstack(L, lv, &ar); lv++) {
    if (!lua_getinfo(L, names ? "Sln" : "Sl", &ar)) break;
    if (!names) ar.name = nullptr;
    if (ar.what && !strcmp(ar.what, "C") && !ar.name) continue;   // (the engine's own trampolines)
    char fn[96];
    if (ar.name) snprintf(fn, sizeof fn, "%s", ar.name);
    else if (ar.what && !strcmp(ar.what, "main")) snprintf(fn, sizeof fn, "the script's body");
    else snprintf(fn, sizeof fn, "function <%s:%d>", ar.short_src, ar.linedefined);
    int w = ar.currentline > 0 ? snprintf(out + n, room - n, "  at %s:%d in %s\n", ar.short_src, ar.currentline, fn)
                               : snprintf(out + n, room - n, "  at %s in %s\n", ar.short_src, fn);
    if (w < 0) break;
    if ((size_t)w >= room - n) {
      n = room - 1;
      break;
    }
    n += (size_t)w;
    (*frames)++;
  }
  return n;
}

// Records the traceback of L's stack from `level` (the event's arguments first) into lm->tb, once per outermost
// entry; charged without raising (v0.21 C: the entry is stopping or unwinding anyway)
static void lm_record_tb(lua_State* L, LuaMod* lm, int level, bool names) {
  if (lm->tb_len) return;
  size_t n = 0;
  if (lm->cur_event && g_lm_format_args) n = g_lm_format_args(lm, lm->tb, sizeof lm->tb);
  int frames = 0;
  n += lm_trace_frames(L, level, lm->tb + n, sizeof lm->tb - n, &frames, names);
  lm->tb_len = n ? n : 1;
  lm->tb[n] = 0;
  int64_t cost = (int64_t)frames * 8 + (int64_t)(n / 16);
  lm->budget_left -= cost;
  lm->charged_total += cost;
}

// The protected call's message handler: records the traceback where a script error happened (the stack is still
// there), then returns the error object unchanged
static int lm_msgh(lua_State* L) {
  LuaMod* lm = lm_of(L);
  if (lm && !lm->tb_len) lm_record_tb(L, lm, 1, true);
  return 1;
}

// --- handles (v0.16/v0.17) ------------------------------------------------------------------------------------------
// A handle is a light userdata whose value is the handle's bits (kind | index | generation, bh_handles.h). Lua 5.4
// has one metatable for all light userdata, so every handle shares it; it is locked (__metatable) and the engine
// pushes no other light userdata. Fields (h.velocity.x) go through the resolver the engine installs; the resolver
// reads the handle's slot in phase 2 (the handle table's leaf lock, nothing Lua under it) and pushes in phase 3.
typedef int (*HandleFieldFn)(lua_State* L, uint64_t h, const char* key, size_t keylen, int value_idx);
static HandleFieldFn g_handle_get = nullptr;   // pushes 1 value (nil if unknown or stale)
static HandleFieldFn g_handle_set = nullptr;   // value at value_idx; raises in phase 1 when refused

static inline void lm_push_handle(lua_State* L, uint64_t h) {
  if (h)
    lua_pushlightuserdata(L, (void*)(uintptr_t)h);
  else
    lua_pushnil(L);
}
// Phase 1: the handle at idx, of kind want (K_NONE: any), or 0 (not a handle / wrong kind). Generation and liveness
// are the handle table's business (handle_get) in phase 2.
static inline uint64_t lm_to_handle(lua_State* L, int idx, Kind want) {
  if (lua_type(L, idx) != LUA_TLIGHTUSERDATA) return 0;
  uint64_t h = (uint64_t)(uintptr_t)lua_touserdata(L, idx);
  Kind k = handle_kind(h);
  if (k == K_NONE || k >= K_MAX || !handle_index(h) || !handle_gen(h)) return 0;
  return want == K_NONE || k == want ? h : 0;
}

static int lm_h_index(lua_State* L) {
  uint64_t h = lm_to_handle(L, 1, K_NONE);
  size_t n = 0;
  const char* key = lua_type(L, 2) == LUA_TSTRING ? lua_tolstring(L, 2, &n) : nullptr;
  if (!h || !key || !g_handle_get) {
    lua_pushnil(L);
    return 1;
  }
  return g_handle_get(L, h, key, n, 0);
}
static int lm_h_newindex(lua_State* L) {
  uint64_t h = lm_to_handle(L, 1, K_NONE);
  size_t n = 0;
  const char* key = lua_type(L, 2) == LUA_TSTRING ? lua_tolstring(L, 2, &n) : nullptr;
  if (!h || !key || !g_handle_set) return luaL_error(L, "this field can't be written");
  return g_handle_set(L, h, key, n, 3);
}

static void lm_install_handle_mt(lua_State* L) {
  lua_pushlightuserdata(L, nullptr);   // (any light userdata: they share one metatable)
  lua_createtable(L, 0, 3);
  lua_pushliteral(L, "locked");
  lua_setfield(L, -2, "__metatable");
  lua_pushcfunction(L, lm_h_index);
  lua_setfield(L, -2, "__index");
  lua_pushcfunction(L, lm_h_newindex);
  lua_setfield(L, -2, "__newindex");
  lua_setmetatable(L, -2);
  lua_pop(L, 1);
}

static void lm_open_libs(lua_State* L) {
  luaL_requiref(L, LUA_GNAME, luaopen_base, 1);
  luaL_requiref(L, LUA_TABLIBNAME, luaopen_table, 1);
  luaL_requiref(L, LUA_STRLIBNAME, luaopen_string, 1);
  luaL_requiref(L, LUA_MATHLIBNAME, luaopen_math, 1);
  luaL_requiref(L, LUA_UTF8LIBNAME, luaopen_utf8, 1);
  lua_pop(L, 5);
  static const char* const gone[] = {"load", "loadfile", "dofile", "loadstring", nullptr};
  for (int i = 0; gone[i]; i++) {
    lua_pushnil(L);
    lua_setglobal(L, gone[i]);
  }
  lua_pushcfunction(L, lm_print);
  lua_setglobal(L, "print");
  lua_pushcfunction(L, lm_collectgarbage);
  lua_setglobal(L, "collectgarbage");
  lua_pushcfunction(L, lm_require);
  lua_setglobal(L, "require");
  lua_getglobal(L, LUA_MATHLIBNAME);
  lua_pushnil(L);
  lua_setfield(L, -2, "random");
  lua_pushnil(L);
  lua_setfield(L, -2, "randomseed");
  lua_pop(L, 1);
  // the string metatable gets __metatable (v0.10: no script reaches or edits metatables the runtime made)
  lua_pushliteral(L, "");
  if (lua_getmetatable(L, -1)) {
    lua_pushliteral(L, "locked");
    lua_setfield(L, -2, "__metatable");
    lua_pop(L, 1);
  }
  lua_pop(L, 1);
  // the registry table of the mod's loaded scripts (require)
  lua_newtable(L);
  lua_setfield(L, LUA_REGISTRYINDEX, "hod.loaded");
  lm_install_handle_mt(L);
}

// --- protected entries ------------------------------------------------------------------------------------------------

enum EntryResult { ENTRY_OK = 0, ENTRY_DECLARED, ENTRY_STOP_TIME, ENTRY_FATAL };

static bool stack_headroom_ok() {
  ULONG_PTR lo = 0, hi = 0;
  GetCurrentThreadStackLimits(&lo, &hi);
  volatile char here = 0;
  ULONG_PTR sp = (ULONG_PTR)&here;
  return lo && sp > lo && sp - lo >= kStackHeadroom;
}

static void lm_fail_closed(LuaMod* lm, const char* why) {
  if (lm->mod->off.exchange(true)) return;
  if (lm->mod->reloading)   // (bh_reload.h: the failed version goes; the last good one loads again, spec v0.70)
    mod_log_must(*lm->mod, "stopped during a reload: %s", why);
  else
    mod_log_must(*lm->mod, "turned off for the rest of this start: %s", why);
}

// The instructions run since the count hook last fired (or was armed): the hook charges whole steps when it fires,
// so a step cut short by an entry's start or end is charged here (v0.15). The count runs from the armed base down to
// 1, and the hook resets it to the base as it fires.
static int lm_partial_step(lua_State* L) {
  int base = lua_gethookcount(L), left = bh_hookcount(L);
  return base > 0 && left > 0 && left <= base ? base - left : 0;
}

static void lm_charge_partial(LuaMod* lm) {
  int ran = lm_partial_step(lm_run(lm));
  lm->budget_left -= ran;
  lm->charged_total += ran;
}

// Starts or goes on with the Lua thread T (made with lua_newthread from L; on T: the function and its nargs arguments, or
// after a yield the yield's results) inside the entry that runs now on L. The thread's instructions, its count hook, its
// share of the budget and the time guard are the entry's: the hook of the thread that runs is the one that counts, and a
// step cut short by the change is charged at the change. Returns lua_resume's status (LUA_YIELD: it waits; an error: the
// message is on T, T is dead and its stack still stands for a traceback). The caller raises a pending stop (lm_raise_stop).
static int lm_resume(lua_State* L, LuaMod* lm, lua_State* T, int nargs, int* nres) {
  *nres = 0;
  lm_charge_partial(lm);
  if (lm->budget_left <= 0 && !lm->pending_stop) lm_set_stop(lm, STOP_BUDGET);
  lua_State* prev = lm->run;
  lm->run = T;
  lua_sethook(T, lm_hook, LUA_MASKCOUNT, lm->pending_stop ? 1 : kHookStep);
  int rc = lua_resume(T, L, nargs, nres);
  lm_charge_partial(lm);
  lua_sethook(T, nullptr, 0, 0);
  lm->run = prev;
  lm->in_engine = 0;   // (a raise inside an engine function of T: the caller runs outside every one of them)
  if (lm->budget_left <= 0 && !lm->pending_stop) lm_set_stop(lm, STOP_BUDGET);
  lua_sethook(L, lm_hook, LUA_MASKCOUNT, lm->pending_stop ? 1 : kHookStep);
  return rc;
}

// How far the Lua heap may grow over what lived at the last collection before the next one: Lua's own 200 % (double)
// while the mod's memory is small, 125 % from a quarter of its cap on and through a load entry (the pace counts when a
// collection ends, and one that ends in the load with 8 MB would set the next one past the cap). With 200 % a mod with 8 MB of live data reached
// the 16 MB cap on garbage alone and was turned off (B-bh-memory-cap-half)
static void lm_gc_pace(LuaMod* lm, bool load) {
  const ModMem& mem = lm->mod->mem;
  int want = load || mem.total.load(std::memory_order_relaxed) * 4 >= mem.cap ? 125 : 200;
  if (lm->gc_pause == want) return;
  lm->gc_pause = want;
  lua_gc(lm->L, LUA_GCSETPAUSE, want);   // (a number of the state only: no allocation, nothing raised)
}

// Runs the function at the top of the stack (below its nargs arguments) under a protected call. Outermost entries
// reset the budget, the stop state and the time guard. Nested same-mod entries spend the outer entry's budget (the
// nested call's instructions are part of it, v0.17): the outer entry's cut step is charged at the nested entry, the
// nested entry's cut step at its exit, and the hook is re-armed for a fresh step; the rest of the outer state is saved
// and restored (v0.16). Results stay on the stack on ENTRY_OK.
// Unprotected-raise rule (every engine path): outside lm_call nothing may run that can raise or allocate in the Lua
// state, since an error there has no handler and Lua then calls abort() (the game process dies). Before an entry the
// engine pushes only C functions (lua_pushcfunction: a light C function, no allocation), integers, numbers,
// booleans, nil and light userdata (handles), and moves values with lua_insert/lua_pushvalue; every lookup (globals,
// the registry), string push or table access happens inside the protected call (lm_call_global, lm_load).
static EntryResult lm_call(LuaMod* lm, int nargs, int nresults, int64_t budget, double cpu_ms) {
  if (!lm->depth) lm_gc_pace(lm, budget >= kLoadBudget);   // (a nested entry keeps the outer one's pace)
  lua_State* L = lm->L;
  if (lm->mod->off.load()) {
    lua_pop(L, nargs + 1);
    return ENTRY_DECLARED;
  }
  if (!stack_headroom_ok() || lm->depth >= kMaxModDepth) {
    lua_pop(L, nargs + 1);
    return ENTRY_DECLARED;
  }
  // (a handler or timer entry past this frame's engine-wide cost answers as declared, bh_budget.h; the engine's own
  // entries (stage clear, sweeps) and the load budgets are exempt)
  bool counted = lm->depth == 0 && budget == kHandlerBudget && (lm->cur_event != 0 || lm->call_ref != LUA_NOREF);
  if (counted && !budget_engine_ok()) {
    lua_pop(L, nargs + 1);
    return ENTRY_DECLARED;
  }
  bool outer = lm->depth == 0;
  LuaEntryState saved = {lm->pending_stop, lm->why, lm->in_engine, lm->dropped, lm->guard, lm->active, lm->run};
  uint64_t c0 = cycles_now();
  int64_t q0 = qpc_now();
  uint64_t stat_key = kStatNoKey;   // (hod.debug.stats: this outermost entry's row, taken now: a nested emit resets
  const char* stat_label = "engine";   //  call_handler before the entry ends)
  if (outer) {
    int hi = lm->call_handler;
    if (hi >= 0 && hi < lm->nhandlers) {
      uint8_t hev = lm->handlers[hi].event;
      uint32_t rank = 0;   // (its rank among the mod's handlers of that event: stable across stage_start registrations)
      for (int j = 0; j < hi; j++) rank += lm->handlers[j].event == hev;
      stat_key = stat_key_of(0, hev, rank);
      stat_label = hev < EV_COUNT ? kEventNames[hev] : "event";
    } else if (lm->call_ref != LUA_NOREF) {
      stat_label = "timer";
    } else if (lm->cur_event && lm->cur_event < EV_COUNT) {
      stat_label = kEventNames[lm->cur_event];
    } else if (lm->call_name) {
      stat_label = lm->call_name;
    } else if (lm->mod->loading) {
      stat_label = "load";   // (the scripts' top level)
    }
    lm->mod->dstats.entry_no++;
  }
  if (outer) {
    lm->tb_len = 0;
    lm->tb[0] = 0;
    lm->budget_left = budget;
    lm->pending_stop = false;
    lm->why = STOP_NONE;
    lm->fatal = false;
    lm->dropped = false;
    lm->soft_why = STOP_NONE;
    guard_start(lm->guard, cpu_ms);
    lm->mod->entry_snd_n = 0, lm->mod->entry_snd_qpc = 0;   // (the game's sound calls: excluded, bh_sound.h SoundExcl)
    draws_entry_begin(*lm->mod);
    store_tx_begin(*lm->mod);   // (the entry's store changes: one transaction, v0.22 D)
  } else if (lm->pending_stop) {   // (an inherited stop: answer as declared, not counted, v0.17)
    lua_pop(L, nargs + 1);
    return ENTRY_DECLARED;
  } else {
    lm_charge_partial(lm);   // (the outer entry's cut step)
    if (lm->budget_left <= 0) {   // (the outer budget is spent: the stop raises in the outer entry)
      lm_set_stop(lm, STOP_BUDGET);
      lua_pop(L, nargs + 1);
      return ENTRY_DECLARED;
    }
    lm->dropped = false;   // (a fresh entry: the outer entry's drop is restored at the exit)
    guard_start(lm->guard, cpu_ms);
  }
  lm->in_engine = 0;
  lm->active = true;
  lm->run = nullptr;   // (a nested entry runs on L also when a thread of L called into the engine)
  lm->depth++;
  lua_sethook(L, lm_hook, LUA_MASKCOUNT, kHookStep);
  int base = lua_gettop(L) - nargs - 1;   // (the stack below the entry: what is left after a stop)
  lua_pushcfunction(L, lm_msgh);           // (a light C function: no allocation) under the function
  lua_insert(L, base + 1);
  uint32_t note = outer ? entry_note_begin('L', lm->mod->id, stat_label) : 0;   // (the host's crash log, bh_dbgstats.h)
  int rc = lua_pcall(L, nargs, nresults, base + 1);
  entry_note_end(note);
  double stat_cpu = outer ? dstats_cpu_ms(lm->guard.entry_cycles, lm->guard.excluded_cycles) : 0;
  if (g_timing_every && counted)   // (B5 in game: the handler's own CPU, bh_tiertime.h; counted = an outer entry)
    timing_add(lm->mod->timing, TT_LUA, lm->guard.entry_cycles, lm->guard.entry_qpc, lm->guard.excluded_cycles);
  lua_remove(L, base + 1);
  lm->depth--;
  int ran_last = lm_partial_step(L);
  bool stopped = lm->pending_stop;
  StopWhy why = lm->why;
  if (rc != LUA_OK) {
    if (!stopped) {
      const char* msg = lua_type(L, -1) == LUA_TSTRING ? lua_tostring(L, -1) : nullptr;
      if (msg)
        snprintf(lm->last_error, sizeof lm->last_error, "%s", msg);
      else
        snprintf(lm->last_error, sizeof lm->last_error, "error object of type %s", luaL_typename(L, -1));
      lm->fatal = true;
      why = STOP_ERROR;
    }
    lua_pop(L, 1);
  }
  lm->budget_left -= ran_last;   // (the part of the last hook step that ran, v0.15)
  lm->charged_total += ran_last;
  if (outer) {
    lua_sethook(L, nullptr, 0, 0);
    lm->active = false;
    lm->in_engine = 0;
    timers_settle(lm->mod->timers, rc == LUA_OK && !stopped);   // (a stopped entry's timers are discarded, v0.15/v0.17)
    defer_settle(*lm->mod, lm->mod->defer, rc == LUA_OK && !stopped);   // (and its deferred actions, v0.14)
    draws_entry_end(*lm->mod, rc == LUA_OK && !stopped);                // (and its draws)
    store_tx_end(*lm->mod, rc == LUA_OK && !stopped);                   // (and its store changes)
    mod_mem_check(*lm->mod);                                            // (the 75% memory warning, once a start)
    dstats_entry(lm->mod->dstats, stat_key, 0, stat_label, budget - lm->budget_left, stat_cpu);   // (hod.debug.stats)
    if (counted && !mod_budget(*lm->mod, budget_charge(lm->mod->budget, false, budget - lm->budget_left,
                                                         lm->cur_event ? kEventNames[lm->cur_event] : "timer")) &&
        !lm->soft)   // (an enemy's think: its caller keeps every frame under the budget, bh_enemyscript.h)
      lm_fail_closed(lm, "the per-frame budget (1,000,000 instructions for one owner)");
  } else {   // nested: restore the outer entry's state; a fatal stop carries out (OR), a time stop carries up once
    // (the shared budget ran out in the nested call's last step: fatal, replacing a pending time stop)
    if (lm->budget_left <= 0 && !lm->fatal && (!lm->pending_stop || lm->why == STOP_TIME)) {
      lm_set_stop(lm, STOP_BUDGET);
      stopped = true;
      why = STOP_BUDGET;
    }
    bool fatal_now = lm->fatal;
    lm->dropped = saved.dropped;
    lm->in_engine = saved.in_engine;
    lm->guard = saved.guard;
    lm->active = saved.active;
    lm->run = saved.run;
    lua_State* back = lm_run(lm);   // (the thread that called in: its hook counts again)
    if (back != L) lua_sethook(L, nullptr, 0, 0);
    guard_nested_ran(lm->guard, cycles_now() - c0, qpc_now() - q0);
    if (fatal_now || (stopped && lm_survivable(lm, why))) {
      lm->pending_stop = true;
      lm->why = fatal_now ? (why == STOP_NONE ? STOP_ERROR : why) : why;
      lua_sethook(back, lm_hook, LUA_MASKCOUNT, 1);
    } else {
      lm->pending_stop = saved.pending_stop;
      lm->why = saved.why;
      lua_sethook(back, lm_hook, LUA_MASKCOUNT, kHookStep);
    }
  }
  if (rc == LUA_OK && !stopped) return ENTRY_OK;
  if (rc == LUA_OK) lua_settop(L, base);   // (a pending stop at return drops the results, MULTRET too, v0.16)
  if (!outer) return lm->fatal ? ENTRY_FATAL : ENTRY_STOP_TIME;
  if (lm->fatal) {
    if (why == STOP_ERROR)
      mod_log_must(*lm->mod, "%s", lm->last_error);
    else
      mod_log_must(*lm->mod, "stopped: %s", stop_text(why));
    if (lm->tb_len > 1) mod_log(*lm->mod, "traceback:\n%s", lm->tb);
    lm_fail_closed(lm, why == STOP_ERROR ? "script error" : stop_text(why));
    return ENTRY_FATAL;
  }
  if (lm->soft) {   // (an enemy's think: the caller counts and logs it, bh_enemyscript.h)
    lm->soft_why = why;
    return ENTRY_STOP_TIME;
  }
  // a survivable time stop (Lua only): fatal at the 3rd within 10 s
  uint64_t now = now_ms();
  lm->overrun_ms[lm->overrun_n++ % kTimeOverrunsFatal] = now;
  lm->mod->dstats.overruns++;   // (hod.debug.stats)
  int recent = 0;
  for (int i = 0; i < kTimeOverrunsFatal && i < lm->overrun_n; i++) recent += now - lm->overrun_ms[i] <= kTimeOverrunWindowMs;
  // (Gunner feedback 2026-12-06: the line names the entry and where its time went; the game's sound calls are
  //  excluded from the guard, so they are listed for information only)
  mod_log_must(*lm->mod,
               "handler stopped by the CPU time guard (%d of %d within 10 s): %s%s%.0d, script CPU %.1f ms, "
               "game sound calls %u (%.1f ms, not counted)",
               recent, kTimeOverrunsFatal, stat_label ? stat_label : "engine", stat_key == kStatNoKey ? "" : " #",
               stat_key == kStatNoKey ? 0 : (int)stat_rank(stat_key) + 1, stat_cpu, (unsigned)lm->mod->entry_snd_n,
               qpc_to_ms(lm->mod->entry_snd_qpc));
  {   // (hod.last_stop: the record the script's next entries read; a nested stop is the outer entry's, counted once)
    auto& s = lm->last_stop;
    s.set = true;
    snprintf(s.handler, sizeof s.handler, "%s", stat_label ? stat_label : "engine");
    s.nth = stat_key == kStatNoKey ? 0 : (int)stat_rank(stat_key) + 1;
    s.at_ms = now;
    s.cpu_ms = stat_cpu;
    s.count++;
    s.recent = recent;
  }
  if (recent < kTimeOverrunsFatal) {   // (stops 1 and 2 on screen in debug mode: bh_debugdraw.h dd_stop_note, 5 s)
    Mod& m = *lm->mod;
    snprintf(m.stop_note, sizeof m.stop_note, "%s: stopped by the CPU time guard (%d of %d): %s%s%.0d, %.1f ms", m.id,
             recent, kTimeOverrunsFatal, stat_label ? stat_label : "engine", stat_key == kStatNoKey ? "" : " #",
             stat_key == kStatNoKey ? 0 : (int)stat_rank(stat_key) + 1, stat_cpu);
    m.stop_note_until = now + 5000;
    m.stop_note_frame = 0xFFFFFFFFu;
  }
  if (recent >= kTimeOverrunsFatal) {
    lm_fail_closed(lm, "CPU time guard, 3 times within 10 s");
    return ENTRY_FATAL;
  }
  return ENTRY_STOP_TIME;
}

// hod.last_stop() -> nil, or {why = "time", handler, nth, ago, cpu_ms, count, recent}: the latest survivable time stop,
// kept until hod.clear_stop() (spec v0.49). Lua only: a WASM time stop fails the mod closed. Local to this
// machine (the guard measures this machine's CPU).
static int lm_api_last_stop(lua_State* L) {
  LuaMod* lm = lm_of(L);
  const auto& s = lm->last_stop;
  lm_charge(L, 10 * kLogNodeCost);
  if (!s.set) {
    lua_pushnil(L);
    return 1;
  }
  lua_createtable(L, 0, 7);
  lua_pushliteral(L, "time");
  lua_setfield(L, -2, "why");
  lua_pushstring(L, s.handler);
  lua_setfield(L, -2, "handler");
  if (s.nth > 0) {
    lua_pushinteger(L, s.nth);
    lua_setfield(L, -2, "nth");
  }
  lua_pushnumber(L, (double)(now_ms() - s.at_ms) / 1000.0);
  lua_setfield(L, -2, "ago");
  lua_pushnumber(L, s.cpu_ms);
  lua_setfield(L, -2, "cpu_ms");
  lua_pushinteger(L, s.count);
  lua_setfield(L, -2, "count");
  lua_pushinteger(L, s.recent);
  lua_setfield(L, -2, "recent");
  return 1;
}

// hod.clear_stop() -> bool: forgets the record (true when there was one); the 3-within-10-s count is unchanged
static int lm_api_clear_stop(lua_State* L) {
  LuaMod* lm = lm_of(L);
  bool had = lm->last_stop.set;
  memset(&lm->last_stop, 0, sizeof lm->last_stop);
  lua_pushboolean(L, had);
  return 1;
}

// --- scripts: load and require ----------------------------------------------------------------------------------------

static LuaLoadCtx* lm_loadctx(lua_State* L) { return &lm_of(L)->load; }

// lm_call_global's trampoline: inside the protected call, looks up the global (a script's __index on _G, or a
// memory refusal, raises here, where it is caught) and calls it with the arguments below, returning all its results
static int lm_tramp_global(lua_State* L) {
  LuaMod* lm = lm_of(L);
  const char* name = lm->call_name;
  lm->call_name = nullptr;
  if (!name) return luaL_error(L, "hod: no handler name");
  lua_getglobal(L, name);
  lua_insert(L, 1);
  lua_call(L, lua_gettop(L) - 1, LUA_MULTRET);
  return lua_gettop(L);
}

// Calls the global function `name` with the nargs arguments on the stack (pushed by the caller under the
// unprotected-raise rule, see lm_call); the lookup happens inside the protected call
static EntryResult lm_call_global(LuaMod* lm, const char* name, int nargs, int nresults, int64_t budget, double cpu_ms) {
  lua_pushcfunction(lm->L, lm_tramp_global);
  lua_insert(lm->L, -(nargs + 1));
  lm->call_name = name;
  EntryResult r = lm_call(lm, nargs, nresults, budget, cpu_ms);
  lm->call_name = nullptr;   // (an entry that never ran leaves no stale name)
  return r;
}

// require(id): another of the mod's scripts, loaded once; at load only (inside a handler: the loaded module or an
// error, v0.13)
static int lm_require(lua_State* L) {
  const char* id = luaL_checkstring(L, 1);
  lua_getfield(L, LUA_REGISTRYINDEX, "hod.loaded");
  if (lua_getfield(L, -1, id) != LUA_TNIL) return 1;
  lua_pop(L, 1);
  LuaLoadCtx* c = lm_loadctx(L);
  if (!c->loading) return luaL_error(L, "require('%s'): scripts load only at the mod's start", id);
  const ScriptSrc* s = nullptr;
  for (int i = 0; i < c->n; i++)
    if (!strcmp(c->scripts[i].id, id)) s = &c->scripts[i];
  if (!s) return luaL_error(L, "require('%s'): no such script in this mod", id);
  lua_pushboolean(L, 1);   // (a cycle sees true while the script runs)
  lua_setfield(L, -2, id);
  char name[64];
  snprintf(name, sizeof name, "=%s", s->id);
  if (luaL_loadbufferx(L, s->text, s->len, name, "t") != LUA_OK) return lua_error(L);
  lua_call(L, 0, 1);
  if (lua_isnil(L, -1)) {
    lua_pop(L, 1);
    lua_pushboolean(L, 1);
  }
  lua_pushvalue(L, -1);
  lua_setfield(L, -3, id);
  return 1;
}

static LuaMod* lm_new(Mod* mod) {
  if (!g_log_t0) g_log_t0 = qpc_now();
  LuaMod* lm = (LuaMod*)calloc(1, sizeof(LuaMod));
  if (!lm) return nullptr;
  lm->mod = mod;
  lm->call_ref = LUA_NOREF;
  if (mod->nchars) {
    lm->char_id_refs = static_cast<int(*)[kMaxScriptStates]>(malloc(sizeof(int[kMaxScriptStates]) * (size_t)mod->nchars));
    if (!lm->char_id_refs) return free(lm), nullptr;
    for (int i = 0; i < mod->nchars; i++)
      for (int& r : lm->char_id_refs[i]) r = LUA_NOREF;
  }
  lua_State* L = lua_newstate(lm_alloc, lm);   // (protected inside: a refused allocation returns nullptr; the
                                               //  stop it marks is cleared by the first entry)
  if (!L) {
    free(lm->char_id_refs);
    free(lm);
    return nullptr;
  }
  lm->L = L;
  *(LuaMod**)lua_getextraspace(L) = lm;
  lua_atpanic(L, lm_panic);
  return lm;
}

static void (*g_lm_open_api)(lua_State* L) = nullptr;   // the hod table (bh_api.h), when the engine has it

static int lm_open_protected(lua_State* L) {
  lm_open_libs(L);
  if (g_lm_open_api) g_lm_open_api(L);
  if (lm_of(L)->open_more) lm_of(L)->open_more(L);
  return 0;
}

// Loads script number arg 1 (an integer: pushing it allocates nothing) inside the protected call: the id string is
// made and require runs here
static int lm_load_protected(lua_State* L) {
  LuaMod* lm = lm_of(L);
  lua_Integer i = lua_tointeger(L, 1);
  if (!lm->load.loading || i < 0 || i >= lm->load.n) return luaL_error(L, "hod: no script %d to load", (int)i);
  lua_settop(L, 0);
  lua_pushcfunction(L, lm_require);
  lua_pushstring(L, lm->load.scripts[i].id);
  lua_call(L, 1, 0);
  return 0;
}

// Loads a mod's scripts: the first is the entry script (it may require the others). Load budgets: ×10 instructions,
// 200 ms CPU (v0.15). Returns false (the mod off) on any failure. Nothing here raises outside lm_call.
static bool lm_load(LuaMod* lm, const ScriptSrc* scripts, int n) {
  lua_State* L = lm->L;
  bh_charge_hook = lm_charge;
  lua_pushcfunction(L, lm_open_protected);
  if (lm_call(lm, 0, 0, kLoadBudget, kLoadCpuMs) != ENTRY_OK) return false;
  lm->load.scripts = scripts;
  lm->load.n = n;
  lm->load.loading = true;
  bool ok = true;
  for (int i = 0; i < n && ok; i++) {
    lua_pushcfunction(L, lm_load_protected);
    lua_pushinteger(L, i);
    ok = lm_call(lm, 1, 0, kLoadBudget, kLoadCpuMs) == ENTRY_OK;
  }
  lm->load.loading = false;   // (the sources may go away after this: require answers from hod.loaded only)
  lm->load.scripts = nullptr;
  lm->load.n = 0;
  return ok;
}

static void lm_close(LuaMod* lm) {
  if (!lm) return;
  if (lm->L) lua_close(lm->L);
  free(lm->char_id_refs);
  free(lm->handlers);
  lm->cast_misses.reset();
  free(lm);
}

}  // namespace bh
