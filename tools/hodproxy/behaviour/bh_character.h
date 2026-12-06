// bh_character.h: host characters, the engine half (spec v0.23 B-G; CHARACTER_HOST_DESIGN.md §4, H5). The guest half
// (the state_replace and command thunks, the slot objects, the interrupts, input suppression) is the proxy's
// charhost.h; it calls the entry points at the bottom of this file. Template data: ../charhost_tmpl.h.
//   - Load: each `character <name> <seat> <template>` line names a template this proxy has (else the load is refused);
//     the `characters` data file's entry for it (written by the Mod Loader per start) gives "states" (the slot order),
//     "native_off", "move" and "commands" (a data file name: the `command` kind's answers, spec question Q2).
//   - hod.state{id, enter, update, exit, display, motion, cancel, air, character} at load: a script state takes the
//     next slot (or, with a "states" list, its place in the list; a different declaration order is refused); more
//     than the template's K is refused (the mod off). Handlers: enter(p, from) (it may return the state record's two
//     args, integers 0-255), update(p, dt), exit(p, to), display(p, a, b) (Q8; a, b nil without the record); from/to
//     are a script state's id or a native state number. WASM: hod_state (bh_character_api.h, the same rules).
//   - hod.set_state(p, id | n) (owner only, the mod's own character): writes the game's next state (ctrl+580/+588, what
//     setState, ctrl entry 86, does), so the game's own change, its hurt priority and PAMA apply (v0.23 C, Q6).
//   - hod.character(p), hod.grounded(p), hod.native_off(p, group, off); hod.get / hod.set of the template's fields,
//     velocity.x/y (body+336/+340, each write zeroes the matching acceleration +344/+348: Q5) and move.*.
//   - Events (Lua): character_spawn (p), state_enter / state_exit (p, state), land (p), display (p, state, a, b); the
//     player events take filter = {character = name}.
//   - The state record (C): each enter on this machine's player sends (slot, motion, a, b) on the spawn-event channel
//     (char_record_send); a remote copy's display runs when it comes (at most ~0.1 s after the enter, else without
//     args; charhost.h), with its motion when the character names it.
//   - Fallback (CH-2): a host mod that goes off logs "<mod>: scripts stopped; playing on the host's own moves" once
//     (the Mod Loader's log view matches it, c26a196); its claims and rules are withdrawn by the undo, native_off and
//     the command answers read as off, and the proxy sends its players in a script state to the template's idle state.
//   - Named motions (D, Q7): the entry's "motions" (a data file name; a one-character mod's data file "motions" until
//     the Mod Loader writes the key): {"<name>": {"anim": n, "speed", "loop"}} takes the template's free motion ids in
//     the file's order, {"<name>": {"action": id, "anim": n}} remaps native motion id; the proxy writes word 0 of each
//     host player's own table copy (entity+0x74, 8 bytes per motion: the .opd animation index) at its set-up, remote
//     copies too. hod.play_motion(p, name) and a state's `motion` (at its enter) request the id at ctrl+584, as the
//     module's own code does. speed goes to ctrl+12 with the request (v0.26); loop sets word 1 (true 2: the motion
//     loops, false 0: it plays once and the game's motion end follows; a remap without it keeps its word 1).
//   - hod.mute_native_voice(p, on): the seat clone's voice cue word (the template's voice_cue slot) points at the
//     template's "silent" answer while on (every copy of the character; back to stock once the mod falls).
//   - select_voice (the entry's {"bank", "cue", "cue_ja"}, char_select_voice): the cue plays when the seat is confirmed
//     on Character Select, as the game's own voice for characters 1-9 (features.h behaviour_select_voice, 823DC320).
//   - hod.facing(p, dir) (owner): ctrl+592 (both templates' ctrl entry 15 writes it); hod.is_replay(): true inside a
//     display handler; p.atk (bh_game_api.h): the game's attack value of the weapon in equipment slot 0.
//   - hurt_react (spec v0.44): TryHurt's own setState(26-30) on this machine's player (charhost.h's setState thunk, by
//     the call's return address) asks the mod's hurt_react handlers (Lua: (p, kind, native, from) -> {state = ...} or
//     nil), then its `hurt` rules (the entry's "hurt" list and hod.hurt_rule; the first match wins); an answer replaces
//     the reaction before the game stores it. Death (31) is never asked about. char_hurt_react.
// Not in this build (spec v0.23, owed): Soma's free motion ids (its module sets ids all through 133-239); WASM state
// events (state_enter etc.).
#pragma once
#include <atomic>
#include <cmath>
#include <cstring>

namespace bh {

// --- the entry points for the proxy (charhost.h) -----------------------------------------------------------------------

// The seat's host character (nullptr: no mod's) and its mod
static HostChar* char_of_seat(int seat, LoadedMod** out = nullptr) {
  if (seat < kFirstHostSeat || seat >= kFirstHostSeat + kMaxHostChars) return nullptr;
  int mi = g_seat_mod[seat - kFirstHostSeat];
  if (mi < 0 || mi >= g_nmods || !g_mods[mi]) return nullptr;
  LoadedMod* m = g_mods[mi];
  for (int i = 0; i < m->mod.nchars; i++)
    if (m->mod.chars[i].seat == seat) {
      if (out) *out = m;
      return &m->mod.chars[i];
    }
  return nullptr;
}
static const charhost::Template* char_seat_template(int seat) {
  HostChar* c = char_of_seat(seat);
  return c ? char_template(*c) : nullptr;
}

static bool char_seat_off(int seat) {
  LoadedMod* m = nullptr;
  HostChar* c = char_of_seat(seat, &m);
  if (!c) return true;
  if (m->mod.off.load()) char_fallen_note(m->mod);
  return c->fallen.load();
}

// The seat's select voice (features.h behaviour_select_voice): its cue for the game's language (1 Japanese: cue_ja when
// the entry has one) into out (64 bytes); false: no host character's, none named, or its mod is off
static bool char_select_voice_cue(int seat, int lang, char* out) {
  HostChar* c = char_of_seat(seat);
  if (!c || char_seat_off(seat) || !c->select_voice[0][0]) return false;
  const char* cue = lang == 1 && c->select_voice[1][0] ? c->select_voice[1] : c->select_voice[0];
  memcpy(out, cue, strlen(cue) + 1);
  return true;
}

// The native_off groups off now (bit per template group; 0 once fallen), the command answer (false: the native one)
static uint32_t char_off_groups(int seat) {
  HostChar* c = char_of_seat(seat);
  return c && !char_seat_off(seat) ? c->off_now.load(std::memory_order_relaxed) : 0;
}
static bool char_command(int seat, int command, int32_t* type, int32_t* art) {
  HostChar* c = char_of_seat(seat);
  if (!c || char_seat_off(seat)) return false;
  for (int i = 0; i < c->ncmd; i++)
    if (c->cmd[i].command == command) {
      *type = c->cmd[i].type;
      *art = c->cmd[i].art;
      return true;
    }
  return false;
}
// move.* at spawn: the three scales (0: none) and the air jumps (-1: native)
static bool char_spawn_move(int seat, float scale[kCharMoveScales]) {
  HostChar* c = char_of_seat(seat);
  if (!c || char_seat_off(seat)) return false;
  for (int i = 0; i < kCharMoveScales; i++) scale[i] = c->move[i];
  return true;
}
static int char_air_jumps(int seat) {
  HostChar* c = char_of_seat(seat);
  return c && !char_seat_off(seat) ? c->air_jumps_now.load() : -1;
}
static bool char_has_state(int seat, int base) {
  HostChar* c = char_of_seat(seat);
  return c && !char_seat_off(seat) && char_state_of_base(*c, base);
}
static bool char_state_air(int seat, int base) {
  HostChar* c = char_of_seat(seat);
  const ScriptStateDecl* d = c ? char_state_of_base(*c, base) : nullptr;
  return d && d->air;
}
// The named motions' table writes for a host player's own copy (at its set-up; kept after a fall, CH-2: the motions
// are data, not script): n entries of (id, anim, remap) into out (at most max)
struct CharMotionWrite {
  int id, anim;
  bool remap;
  int loop;   // (-1: not given)
};
static int char_motion_writes(int seat, CharMotionWrite* out, int max) {
  HostChar* c = char_of_seat(seat);
  int n = 0;
  for (int i = 0; c && i < c->nmotions && n < max; i++) out[n++] = {c->motions[i].id, c->motions[i].anim, c->motions[i].remap, c->motions[i].loop};
  return n;
}
// The seat's `held` rules (0: none, or the mod off)
static int char_held(int seat, CharHeld* out, int max) {
  LoadedMod* m = nullptr;
  HostChar* c = char_of_seat(seat, &m);
  if (!c || m->mod.off.load() || char_seat_off(seat)) return 0;
  int n = 0;
  for (int i = 0; i < c->nheld && n < max; i++) out[n++] = c->held[i];
  return n;
}
// The rules the seat's character declares, whether or not they apply now (for the set-up's log line)
static int char_held_declared(int seat) {
  HostChar* c = char_of_seat(seat);
  return c ? c->nheld : 0;
}
// The seat's borrowed moves (spec v0.31; data, kept after a fall as the named motions are: the fallback sends a player
// in a slot to idle anyway), n into out (at most max)
static int char_borrows(int seat, CharBorrow* out, int max) {
  HostChar* c = char_of_seat(seat);
  int n = 0;
  for (int i = 0; c && i < c->nborrow && n < max; i++) out[n++] = c->borrow[i];
  return n;
}
// A setState(st) asked for while the player is in state cur: the borrowed move's remap of st when cur is one (st when
// none applies, or the mod off)
static int char_borrow_remap(int seat, int cur, int st) {
  LoadedMod* m = nullptr;
  HostChar* c = char_of_seat(seat, &m);
  const charhost::Template* t = c ? char_template(*c) : nullptr;
  if (!t || !c->nborrow || m->mod.off.load() || char_seat_off(seat)) return st;
  for (int i = 0; i < c->nborrow; i++) {
    const CharBorrow& bo = c->borrow[i];
    if (t->slots[bo.slot] != cur) continue;
    for (int k = 0; k < bo.nremap; k++)
      if (bo.remap_from[k] == st && bo.remap_to[k] > 0) return bo.remap_to[k];
    return st;
  }
  return st;
}
// How many borrowed moves the seat's character declares (they hold the template's last slots)
static int char_borrow_count(int seat) {
  HostChar* c = char_of_seat(seat);
  return c ? c->nborrow : 0;
}
// The remap entries the seat's borrowed moves declare (the set-up installs the setState thunk for them)
static int char_borrow_remaps(int seat) {
  HostChar* c = char_of_seat(seat);
  int n = 0;
  for (int i = 0; c && i < c->nborrow; i++) n += c->borrow[i].nremap;
  return n;
}
// The motion a script state's enter requests (-1: none, or the mod off)
static int char_state_motion(int seat, int base) {
  HostChar* c = char_of_seat(seat);
  const ScriptStateDecl* d = c && !char_seat_off(seat) ? char_state_of_base(*c, base) : nullptr;
  return d ? d->motion : -1;
}
// The rate a host motion id plays at (ctrl+12, v0.26): a named motion's `speed`, else 1 (as every native enter writes)
static float char_motion_speed(int seat, int id) {
  HostChar* c = char_of_seat(seat);
  for (int i = 0; c && i < c->nmotions; i++)
    if (c->motions[i].id == id) return c->motions[i].speed;
  return 1.0f;
}
// hod.motion_map's entries for the seat: n (id, anim) pairs (0: none, or the mod off / the character fallen)
static int char_motion_map(int seat, int32_t* id, int32_t* anim, int max) {
  HostChar* c = char_of_seat(seat);
  if (!c || char_seat_off(seat)) return 0;
  int n = 0;
  for (int i = 0; i < kMaxMotionMap && n < max; i++) {
    uint32_t e = c->mmap[i].load(std::memory_order_relaxed);
    if (e) id[n] = (int32_t)(e >> 16) - 1, anim[n] = (int32_t)(e & 0xFFFF), n++;
  }
  return n;
}
// hod.mute_native_voice's switch for the seat (false once the mod falls)
static bool char_voice_muted(int seat) {
  HostChar* c = char_of_seat(seat);
  return c && !char_seat_off(seat) && c->mute_voice.load(std::memory_order_relaxed);
}

// One Lua call of a registry reference with args, under the owner's scope and the mod's lock (busy: not run). With
// rec (an enter): its two results are the state record's args (rec[0], rec[1]: 0-255, -1 none given)
enum CharRun : int { CRUN_NONE = 0, CRUN_RAN, CRUN_BUSY };
static int char_tramp_enter(lua_State* L) {   // (the timer trampoline's shape, with two results)
  LuaMod* lm = lm_of(L);
  int ref = lm->call_ref;
  lm->call_ref = LUA_NOREF;
  if (ref == LUA_NOREF) return luaL_error(L, "hod: no state handler");
  lua_rawgeti(L, LUA_REGISTRYINDEX, ref);
  lua_insert(L, 1);
  lua_call(L, lua_gettop(L) - 1, 2);
  return 2;
}
static int char_rec_arg(lua_State* L, int idx, bool* bad) {
  if (lua_isnil(L, idx)) return -1;
  int isint = 0;
  lua_Integer v = lua_tointegerx(L, idx, &isint);
  if (isint && v >= 0 && v <= 255) return (int)v;
  *bad = true;
  return 0;
}
static CharRun char_call(LoadedMod* m, uint8_t ev, int ref, const EmitArg* a, int n, int32_t index, int* rec = nullptr) {
  if (ref == LUA_NOREF || !m->lua || m->mod.off.load()) return CRUN_NONE;
  OwnerScope scope(index, 1, true);
  if (!ev_lock(m, ev, WAIT_OWNER_UPDATE)) return CRUN_BUSY;
  LuaMod* lm = m->lua;
  ev_note(ev);
  lua_pushcfunction(lm->L, rec ? char_tramp_enter : lm_tramp_timer);   // (the unprotected-raise rule: a light C
  for (int i = 0; i < n; i++) emit_push(lm->L, a[i]);                   //  function, then the args)
  uint8_t prev = lm->cur_event;
  lm->cur_event = ev;
  lm->call_ref = ref;
  EntryResult r = lm_call(lm, n, rec ? 2 : 0, kHandlerBudget, kHandlerCpuMs);
  if (rec && r == ENTRY_OK) {
    bool bad = false;
    rec[0] = char_rec_arg(lm->L, -2, &bad), rec[1] = char_rec_arg(lm->L, -1, &bad);
    lua_pop(lm->L, 2);
    if (bad && !m->mod.rec_args_said) {   // (once per start)
      m->mod.rec_args_said = true;
      mod_log(m->mod, "a script state's enter returned record args other than integers 0-255 (sent as 0)");
    }
  }
  lm->call_ref = LUA_NOREF;
  lm->cur_event = prev;
  modlock_release(m->mod.lock);
  return CRUN_RAN;
}
// The same for a WASM callback (f: IM3Function of module wm); ret: its i32 result, when it has one
static CharRun char_call_wasm(LoadedMod* m, uint8_t ev, void* wmod, void* fn, const void** av, int n, int32_t index,
                              int32_t* ret = nullptr) {
  WasmMod* wm = (WasmMod*)wmod;
  IM3Function f = (IM3Function)fn;
  if (!wm || !f || m->mod.off.load()) return CRUN_NONE;
  OwnerScope scope(index, 1, true);
  if (!ev_lock(m, ev, WAIT_OWNER_UPDATE)) return CRUN_BUSY;
  ev_note(ev);
  uint8_t prev = wm->cur_event;
  wm->cur_event = ev;
  WasmCallResult r = wm_call_fn(wm, f, kEventNames[ev], (uint32_t)n, av, kWasmHandlerUnits, kHandlerCpuMs);
  wm->cur_event = prev;
  if (r == WCALL_OK && ret && m3_GetRetCount(f) == 1) {
    int32_t v = 0;
    const void* rv[1] = {&v};
    if (!wm_get_results(wm, f, 1, rv)) *ret = v;
  }
  modlock_release(m->mod.lock);
  return CRUN_RAN;
}
// One event to the seat's mod only (its Lua handlers; filters: player, character)
// wa / wn: the WASM handlers' arguments (Lua/WASM parity, 2026-12-03: a state is an i32 there, char_wasm_state);
// null: the same as Lua's. WASM handlers have no filter: they get each of the mod's character's players.
static void char_emit(LoadedMod* m, uint8_t ev, uint64_t h, int32_t index, const EmitArg* a, int n,
                      const EmitArg* wa = nullptr, int wn = -1) {
  bool lua = m->lua && (m->lua->event_mask & (1ull << ev));
  bool wasm = false;
  for (int w = 0; w < m->nwasm; w++) wasm |= m->wasm[w] && (m->wasm[w]->event_mask & (1ull << ev));
  if ((!lua && !wasm) || m->mod.off.load()) return;
  OwnerScope scope(index, 1, true);
  if (!ev_lock(m, ev, WAIT_OWNER_UPDATE)) return;   // (busy: this notification is lost, as a lossy one)
  ev_note(ev);
  if (lua) lm_emit(m->lua, ev, a, n, player_match, nullptr, &h);
  ChainEntry* chain = wasm && !m->mod.off.load() ? ev_chain_buf() : nullptr;
  int k = chain ? ev_decl_chain(m, m->mod.index, ev, -1, chain) : 0;
  for (int i = 0; i < k && !m->mod.off.load(); i++)
    if (chain[i].wasm >= 0 && chain[i].wasm < m->nwasm)
      ev_wasm_run(m, m->wasm[chain[i].wasm], chain[i].slot, chain[i].seq, ev, wa ? wa : a, wa ? wn : n);
  modlock_release(m->mod.lock);
}

// A host player's first update (the proxy made its slot objects): its switches back to the load's, the owner class
// (local only), then character_spawn (p)
static void char_spawn(uint32_t guest, int32_t index, int seat) {
  LoadedMod* m = nullptr;
  HostChar* c = char_of_seat(seat, &m);
  if (!c || !ev_ready() || char_seat_off(seat)) return;
  c->off_now.store(c->off_start);
  c->air_jumps_now.store(c->air_jumps);
  PlayerSlot* ps = ev_player(guest, index);
  if (!ps) return;
  if (char_owner(guest) && index >= 0 && index < 32) m->mod.budget.char_owners.fetch_or(1u << index);
  EmitArg a[1];
  a[0].t = EmitArg::HANDLE, a[0].h = ps->h;
  char_emit(m, EV_CHARACTER_SPAWN, ps->h, index, a, 1);
}

// --- the state record (v0.23 C; H5 part 4) -----------------------------------------------------------------------------
// When this machine's host player enters a script state, the engine sends (slot, motion, a, b) on the game's spawn
// event channel (kind 11 / sub 1, bh_net.h's carrier): r4 = slot | layout tag << 4, r7 = a, r8 = b (u8 each), r9 = the
// mod's tag, r10 = 0 (never a mod message's: their name tags are 1-65535), f1 = motion + 1 (0 none; an integer below
// 2^24 survives the float). Not counted against the mod's `net` rate; at most 8 a second per character (the channel
// loses whole packets past 31 records). A remote copy takes it only from the same mod with the same layout tag.
static const int kRecPerSecond = 8;
static void char_record_send(LoadedMod* m, HostChar& c, uint32_t guest, int slot, int a, int b) {
  uint64_t now = now_ms();
  int k = 0;
  for (int i = 1; i < kRecPerSecond; i++)
    if (c.rec_times[i] < c.rec_times[k]) k = i;
  if (c.rec_times[k] && now - c.rec_times[k] < 1000) return;
  double mo = -1;
  if (!game_host_rd(guest, charhost::FO_CTRL, charhost::kMotionAt, charhost::FT_U32, &mo)) mo = -1;
  uint64_t args[8] = {guest, (uint64_t)(slot & 15) | (uint64_t)c.layout << 4, 11, 1, (uint64_t)(a < 0 ? 0 : a),
                      (uint64_t)(b < 0 ? 0 : b), net_mod_tag(m->mod), 0};
  double f1 = mo >= 0 && mo < 65535 ? mo + 1 : 0;
  if (game_call(GF_SPAWN_EVENT, args, 8, &f1)) c.rec_times[k] = now ? now : 1;
}
struct CharRecord {
  int base;         // the script state's base id
  int motion;       // the motion to request (-1: keep the slot's default)
  int a, b;         // the args (0-255)
};
// A record the spawn-event hook saw on a remote copy of seat's character (r4, r7-r9, f1 as sent). False: not this
// seat's mod's, another layout (logged once), or a slot or motion this character doesn't have (payloads are untrusted)
static bool char_record_check(int seat, uint32_t r4, uint32_t r7, uint32_t r8, uint32_t r9, double f1, CharRecord* out) {
  LoadedMod* m = nullptr;
  HostChar* c = char_of_seat(seat, &m);
  if (!c || char_seat_off(seat) || (r9 & 0xFFFF) != net_mod_tag(m->mod)) return false;
  if (((r4 >> 4) & 0xFFF) != c->layout) {
    static std::atomic<uint32_t> s_said{0};
    if (!(s_said.fetch_or(1u << (seat & 31)) & (1u << (seat & 31))))
      mod_log(m->mod, "a state record from another version of this mod (character %s): its remote copies show the slots' "
                      "default motions", c->name);
    return false;
  }
  int slot = (int)(r4 & 15);
  const charhost::Template* t = char_template(*c);
  const ScriptStateDecl* d = nullptr;
  for (int i = 0; t && i < c->nstates; i++)
    if (c->states[i].slot == slot) d = &c->states[i];
  if (!d) return false;
  out->base = t->slots[slot];
  out->a = (int)(r7 & 0xFF), out->b = (int)(r8 & 0xFF);
  out->motion = -1;
  if (f1 >= 1 && f1 < 65536 && f1 == std::floor(f1)) {   // (only the state's own motion or a named one)
    int mo = (int)f1 - 1;
    bool known = mo == d->motion;
    for (int i = 0; !known && i < c->nmotions; i++) known = c->motions[i].id == mo;
    if (known) out->motion = mo;
  }
  return true;
}

// --- hurt_react (spec v0.44) -------------------------------------------------------------------------------------------
// Whether the seat's character wants TryHurt's reactions (its `hurt` rules, or a Lua hurt_react handler of its mod):
// the set-up installs the setState thunk for it (charhost.h held_install)
static bool char_hurt_wanted(int seat) {
  LoadedMod* m = nullptr;
  HostChar* c = char_of_seat(seat, &m);
  if (!c || m->mod.off.load() || char_seat_off(seat)) return false;
  return c->nhurt > 0 || (m->lua && (m->lua->event_mask & (1ull << EV_HURT_REACT)));
}
// The rules' answer for a reaction (kind 1-13, native 26-30, from: the state being left): a base state, 0 none
static int char_hurt_rules(const HostChar& c, int kind, int native, int from) {
  for (int k = 0; k < c.nhurt; k++) {
    const CharHurt& h = c.hurt[k];
    bool hit = h.native ? h.native == native : kind >= 1 && kind <= 13 && (h.kinds & (1u << kind));
    if (hit && (!h.from || h.from == from) && h.to > 0) return h.to;
  }
  return 0;
}
struct HurtReactAsk {        // (hurt_react's run: the filter's player and the handlers' first answer)
  uint64_t h;
  const HostChar* c;
  int answer;           // (a base state, 0 none yet)
  int bad;              // (a refused answer: its state number 0-62, 63 a name or another shape; -1 none)
};
static bool hurt_react_match(lua_State* L, void* ud) { return player_filter(L, ((const HurtReactAsk*)ud)->h); }
// A handler's result (inside its protected call): nil keeps asking; {state = id | n} names a state of the character
static void hurt_react_read(lua_State* L, void* ud) {
  HurtReactAsk* q = (HurtReactAsk*)ud;
  if (q->answer || lua_isnil(L, -1)) return;   // (the first handler's answer wins; the rest still run)
  int st = 0;
  if (lua_istable(L, -1)) {
    lua_getfield(L, -1, "state");
    bool num = lua_isinteger(L, -1);
    lua_Integer v = num ? lua_tointeger(L, -1) : 0;
    st = lua_type(L, -1) == LUA_TSTRING || num ? char_state_target(L, *q->c, lua_gettop(L)) : 0;
    const charhost::Template* t = char_template(*q->c);
    if (st && t && st == t->death) st = 0;
    if (!st) q->bad = num && v >= 0 && v < 63 ? (int)v : 63;
    lua_pop(L, 1);
  } else {
    q->bad = 63;
  }
  q->answer = st;
}
// TryHurt picked reaction `native` (26-30) for hurt kind `kind` (ctrl+692) while this machine's host player guest was
// in state `from` (charhost.h's setState thunk, under a GameScope): the state to go to instead, or 0 (the native one).
// The mod's Lua hurt_react handlers answer first (synchronously, under its lock; busy or stopped: the rules answer that
// hit, one log line per mod); then the `hurt` rules. A refused answer (not one of the character's states, or death)
// keeps the native reaction, logged once per (character, state)
static int char_hurt_react(uint32_t guest, int32_t index, int seat, int kind, int native, int from) {
  LoadedMod* m = nullptr;
  HostChar* c = char_of_seat(seat, &m);
  if (!c || !ev_ready() || m->mod.off.load() || char_seat_off(seat)) return 0;
  HurtReactAsk q{0, c, 0, -1};
  if (m->lua && (m->lua->event_mask & (1ull << EV_HURT_REACT))) {
    PlayerSlot* ps = ev_player(guest, index);
    bool ran = false;
    if (ps) {
      q.h = ps->h;
      OwnerScope scope(index, 1, true);
      if (ev_lock(m, EV_HURT_REACT, WAIT_OWNER_UPDATE)) {
        ev_note(EV_HURT_REACT);
        EmitArg a[4];
        a[0].t = EmitArg::HANDLE, a[0].h = ps->h;
        a[1].t = EmitArg::INT, a[1].i = kind;
        a[2].t = EmitArg::INT, a[2].i = native;
        char_state_arg(m->lua, *c, from, &a[3], m->lua->char_id_refs[c - m->mod.chars]);
        lm_emit_run(m->lua, EV_HURT_REACT, a, 4, hurt_react_match, nullptr, &q, -1, hurt_react_read);
        modlock_release(m->mod.lock);
        ran = true;
      }
    }
    if (!ran && !c->hurt_busy_said.exchange(true))
      mod_log(m->mod, "hurt_react: the mod was busy at a hit on character %s: its hurt rules answered (logged once)", c->name);
    if (q.bad >= 0) {
      uint64_t bit = 1ull << q.bad;
      if (!(c->hurt_bad_said.fetch_or(bit) & bit)) {
        if (q.bad < 63) mod_log(m->mod, "hurt_react: state %d is death or not one of character %s's states: the native "
                                        "reaction is kept (logged once per state)", q.bad, c->name);
        else mod_log(m->mod, "hurt_react: an answer that names none of character %s's states (or is not nil or {state = "
                             "id | n}): the native reaction is kept (logged once)", c->name);
      }
      return 0;
    }
    if (q.answer) return q.answer;
    if (m->mod.off.load()) return 0;   // (a handler stopped the mod: no rules either)
  }
  return char_hurt_rules(*c, kind, native, from);
}

// --- the held record (Dana's request 7c; spec "Dana's requests 2 and 7" D) -------------------------------------------
// A remote copy has no buttons, so a `held` rule (its release refused while the button is down) worked only on the
// owner's machine. charhost.h sends (rule, held) for this machine's host player: held 1 while it is in a rule's state
// with the button down and the swing or the rule's motion playing (again every 0.5 s while that lasts), held 0 when it
// ends. On the same channel as the state record, kind 11 / sub 1 (any other sub runs the game's spawn block:
// RESEARCH_BEHAVIOUR_FACTS.md Q3), told apart by r9: r4 = rule | layout tag << 4, r7 = held (0/1), r8 = a sequence
// number (u8), r9 = 0 (a mod message's and a state record's r9 is the mod tag, bit 15 set; the compiled ports' are
// ASCII pairs), r10 = the mod's tag, f1 = 0. The game call needs a GameScope. False: not sent (no rule k, the mod off).
static bool char_held_send(int seat, uint32_t guest, int rule, bool held, uint8_t seq) {
  LoadedMod* m = nullptr;
  HostChar* c = char_of_seat(seat, &m);
  if (!c || m->mod.off.load() || char_seat_off(seat) || rule < 0 || rule >= c->nheld) return false;
  uint64_t args[8] = {guest, (uint64_t)(rule & 15) | (uint64_t)c->layout << 4, 11, 1, held ? 1u : 0u, seq, 0,
                      net_mod_tag(m->mod)};
  double f1 = 0;
  return game_call(GF_SPAWN_EVENT, args, 8, &f1);
}
// A held record the spawn-event hook saw on a remote copy of seat's character (r4, r10 as sent): its rule index.
// False: not this seat's mod's, another layout (another version of the mod: its copies keep today's behaviour), or a
// rule this character doesn't have (payloads are untrusted)
static bool char_held_check(int seat, uint32_t r4, uint32_t r10, int* rule) {
  LoadedMod* m = nullptr;
  HostChar* c = char_of_seat(seat, &m);
  if (!c || m->mod.off.load() || char_seat_off(seat) || (r10 & 0xFFFF) != net_mod_tag(m->mod)) return false;
  if (((r4 >> 4) & 0xFFF) != c->layout) return false;
  int k = (int)(r4 & 15);
  if (k >= c->nheld) return false;
  *rule = k;
  return true;
}

// WASM's state numbers: a native number, a script state -(its declaration index + 1), 0 none
static int32_t char_wasm_state(const HostChar& c, int base) {
  const ScriptStateDecl* d = base > 0 ? char_state_of_base(c, base) : nullptr;
  return d ? -(int32_t)(d - c.states) - 1 : (int32_t)base;
}

// A script state's handler (phase: 0 enter (other = the previous state), 1 update (dt), 2 exit (other = the next
// state, 0 unknown), 3 display (a remote copy's enter: other = the record's a | b << 8, -1 none), 4 motion_end (the
// game's motion-end call on this machine's player; Lua only: a WASM state has no such handler)). CRUN_NONE: no script
// state there, or the mod off (the proxy sends the player to the template's idle state); CRUN_BUSY: the mod's lock was
// busy (enter: the proxy retries it). An enter on this machine's player sends the state record.
static CharRun char_state(uint32_t guest, int32_t index, int seat, int phase, int base, int other, double dt) {
  LoadedMod* m = nullptr;
  HostChar* c = char_of_seat(seat, &m);
  if (!c || !ev_ready() || char_seat_off(seat)) return CRUN_NONE;
  const ScriptStateDecl* d = char_state_of_base(*c, base);
  if (!d) return CRUN_NONE;
  PlayerSlot* ps = ev_player(guest, index);
  if (!ps) return CRUN_NONE;
  int rec[2] = {-1, -1};
  if (phase == 3 && other >= 0) rec[0] = other & 0xFF, rec[1] = (other >> 8) & 0xFF;
  CharRun r = CRUN_NONE;
  bool has = false;
  if (d->wmod && phase == 4) {
    r = CRUN_NONE;   // (no WASM motion_end: handled)
  } else if (d->wmod) {   // (WebAssembly: hod_state's callbacks)
    int k = phase < 0 || phase > 3 ? 3 : phase;
    static const uint8_t kEv[4] = {EV_STATE_ENTER, EV_AFTER_UPDATE, EV_STATE_EXIT, EV_DISPLAY};
    int32_t iv[3] = {wasm_handle(ps->h), 0, 0}, ret = INT32_MIN;   // (INT32_MIN: no result read)
    double dv = dt;
    const void* av[3] = {&iv[0], &iv[1], &iv[2]};
    int n = 2;
    if (k == 0 || k == 2) iv[1] = other > 0 ? char_wasm_state(*c, other) : 0;
    else if (k == 1) av[1] = &dv;
    else iv[1] = rec[0], iv[2] = rec[1], n = 3;
    has = d->wfn[k] != nullptr;
    r = char_call_wasm(m, kEv[k], d->wmod, d->wfn[k], av, n, index, k == 0 && d->wenter_args ? &ret : nullptr);
    if (k == 0 && d->wenter_args && r == CRUN_RAN && ret != INT32_MIN) {
      int a = ret & 0xFFFF;   // (a | b << 8: bits 16 and up ignored)
      rec[0] = a & 0xFF, rec[1] = a >> 8;
    }
  } else {
    int* refs = m->lua ? m->lua->char_id_refs[c - m->mod.chars] : nullptr;
    EmitArg a[3];
    a[0].t = EmitArg::HANDLE, a[0].h = ps->h;
    int n = 2, ref = LUA_NOREF;
    uint8_t ev = EV_STATE_ENTER;
    switch (phase) {
      case 0: ref = d->enter, char_state_arg(m->lua, *c, other, &a[1], refs); break;
      case 1: ref = d->update, ev = EV_AFTER_UPDATE, a[1].t = EmitArg::NUM, a[1].d = dt; break;
      case 2:
        ref = d->exit, ev = EV_STATE_EXIT;
        if (other > 0) char_state_arg(m->lua, *c, other, &a[1], refs);
        else a[1].t = EmitArg::NIL;
        break;
      case 4: ref = d->motion_end, ev = EV_AFTER_UPDATE, n = 1; break;   // (motion_end(p): set_state/play_motion allowed)
      default:   // (display(p, a, b): the record's args, nil without one)
        ref = d->display, ev = EV_DISPLAY, n = 3;
        for (int i = 0; i < 2; i++) {
          if (rec[i] >= 0) a[1 + i].t = EmitArg::INT, a[1 + i].i = rec[i];
          else a[1 + i].t = EmitArg::NIL;
        }
        break;
    }
    has = ref != LUA_NOREF;
    r = char_call(m, ev, ref, a, n, index, phase == 0 ? rec : nullptr);
  }
  if (r == CRUN_NONE && !has) r = CRUN_RAN;   // (a state without that handler is still handled)
  if (phase == 0 && r == CRUN_RAN && !m->mod.off.load() && char_owner(guest))
    char_record_send(m, *c, guest, d->slot, rec[0], rec[1]);
  if (phase == 3) {   // (the display event (p, state, a, b); WASM: (p, state i32, a, b), -1 for a nil arg)
    EmitArg e[4], we[4];
    e[0].t = EmitArg::HANDLE, e[0].h = ps->h;
    if (m->lua) char_state_arg(m->lua, *c, base, &e[1], m->lua->char_id_refs[c - m->mod.chars]);
    else e[1].t = EmitArg::NIL;
    for (int i = 0; i < 2; i++) {
      if (rec[i] >= 0) e[2 + i].t = EmitArg::INT, e[2 + i].i = rec[i];
      else e[2 + i].t = EmitArg::NIL;
      we[2 + i].t = EmitArg::INT, we[2 + i].i = rec[i];
    }
    we[0] = e[0];
    we[1].t = EmitArg::INT, we[1].i = char_wasm_state(*c, base);
    char_emit(m, EV_DISPLAY, ps->h, index, e, 4, we, 4);
  }
  return r;
}

// A host player's state changed (the proxy's after-update): state_exit (p, old), state_enter (p, new), land (p) on a
// landing state (the display event comes with a remote copy's display run: char_state phase 3)
static void char_state_change(uint32_t guest, int32_t index, int seat, int old_state, int new_state, bool remote) {
  LoadedMod* m = nullptr;
  HostChar* c = char_of_seat(seat, &m);
  if (!c || !ev_ready() || char_seat_off(seat)) return;
  uint64_t mask = m->lua ? m->lua->event_mask : 0;
  for (int w = 0; w < m->nwasm; w++) mask |= m->wasm[w] ? m->wasm[w]->event_mask : 0;   // (WASM handlers too)
  uint64_t want = (1ull << EV_STATE_EXIT) | (1ull << EV_STATE_ENTER) | (1ull << EV_LAND);
  if (!(mask & want)) return;
  PlayerSlot* ps = ev_player(guest, index);
  if (!ps) return;
  const charhost::Template& t = *char_template(*c);
  int* refs = m->lua ? m->lua->char_id_refs[c - m->mod.chars] : nullptr;
  EmitArg a[3], wa[2];   // (wa: WASM's (p, state i32))
  a[0].t = EmitArg::HANDLE, a[0].h = ps->h;
  wa[0] = a[0], wa[1].t = EmitArg::INT;
  if (old_state > 0) {
    if (m->lua) char_state_arg(m->lua, *c, old_state, &a[1], refs);
    else a[1].t = EmitArg::NIL;
    wa[1].i = char_wasm_state(*c, old_state);
    char_emit(m, EV_STATE_EXIT, ps->h, index, a, 2, wa, 2);
  }
  if (m->lua) char_state_arg(m->lua, *c, new_state, &a[1], refs);
  else a[1].t = EmitArg::NIL;
  wa[1].i = char_wasm_state(*c, new_state);
  char_emit(m, EV_STATE_ENTER, ps->h, index, a, 2, wa, 2);
  if (new_state == t.landing[0] || new_state == t.landing[1]) char_emit(m, EV_LAND, ps->h, index, a, 1);
  (void)remote;
}

}  // namespace bh
