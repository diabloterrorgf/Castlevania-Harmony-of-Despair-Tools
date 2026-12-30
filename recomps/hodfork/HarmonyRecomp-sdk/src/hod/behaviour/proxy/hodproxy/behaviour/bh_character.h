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
//   - hod.mute_native_voice(p, on): player p's switch (each player object its own, B-proxy-mute-voice-per-seat): while
//     any player of the seat is muted, the seat clone's voice cue word (the template's voice_cue slot) points at the
//     engine's thunk (charhost.h charhost_thunk_voice), which answers "no cue" for a muted player's ctrl and calls the
//     stock function for any other; back to stock once none is muted or the mod falls.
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
#ifdef HOD_FORK_HOST
  char_uuid_sync();   // (OpenHoD: UUID characters sit on their run ids; bh_loader.h)
#endif
  if (!seat_ok(seat)) return nullptr;
  int mi = g_seat_mod[seat_ix(seat)];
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

// The language of a host character's voices: hod.voice_language's for its cue tag (the host template's cues are
// VX_C<seat>_..., a UUID character's VX_C<TAG>_..., the tag hod.mod_characters gives), else game (the game's switch)
static int char_voice_lang(const HostChar& c, int game) {
  char tag[16];
  snprintf(tag, sizeof tag, "C%d", c.seat);
#ifdef HOD_FORK_HOST
  if (c.uuid[0]) bhfork::voice_tag(c.uuid, tag);
#endif
  int lang = voice_lang_of(tag, strlen(tag), false);
  return lang < 0 ? game : lang;
}
// The languages bank k's select voices are asked in (bit 0 English, bit 1 Japanese; 0: no select voice's). They go by
// the character's tag, the bank's other cues by the bank's own, so the two can differ
static unsigned bank_select_langs(int k, int game) {
  unsigned langs = 0;
  if (!g_banks[k].select) return 0;
#ifdef HOD_FORK_HOST
  char_uuid_sync();   // (OpenHoD: a UUID character has no seat before the first sync: bh_loader.h)
#endif
  for (int i = 0; i < g_nmods; i++)
    for (int j = 0; g_mods[i] && j < g_mods[i]->mod.nchars; j++) {
      const HostChar& c = g_mods[i]->mod.chars[j];
      if (c.select_bank == k && seat_ok(c.seat)) langs |= char_voice_lang(c, game) == 1 ? 2u : 1u;
    }
  return langs;
}

// The seat's menu_column.as_character (features.h behaviour_menu_column): the base character's number, 0: no host
// character's, none named, or its mod is off
static int char_menu_as(int seat) {
  HostChar* c = char_of_seat(seat);
  return c && c->menu_as && !char_seat_off(seat) ? c->menu_as : 0;
}

// The native_off groups off now (bit per template group; 0 once fallen), the command answer (false: the native one).
// hod.native_off is this machine's player's switch (HoD makes one local player per machine): a remote copy of the
// seat gets the load's groups (off_start), never the local player's (two players on one host character)
static uint32_t char_off_groups(int seat, bool local = true) {
  HostChar* c = char_of_seat(seat);
  if (!c || char_seat_off(seat)) return 0;
  return local ? c->off_now.load(std::memory_order_relaxed) : c->off_start;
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
// (hod.set's move.air_jumps_max is this machine's player's: a remote copy gets the load's value, as native_off)
static int char_air_jumps(int seat, bool local = true) {
  HostChar* c = char_of_seat(seat);
  if (!c || char_seat_off(seat)) return -1;
  return local ? c->air_jumps_now.load() : c->air_jumps;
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
static bool char_state_mirror(int seat, int base) {   // (v0.59: a `mirror` script state, its mod on)
  HostChar* c = char_of_seat(seat);
  const ScriptStateDecl* d = c && !char_seat_off(seat) ? char_state_of_base(*c, base) : nullptr;
  return d && d->mirror;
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
// The seat's `held` rules (0: none, or the mod off), *out the first one: made at load, kept as long as the mod's record is
static int char_held(int seat, const CharHeld** out = nullptr) {
  LoadedMod* m = nullptr;
  HostChar* c = char_of_seat(seat, &m);
  if (!c || m->mod.off.load() || char_seat_off(seat)) return 0;
  if (out) *out = c->held.begin();
  return c->nheld;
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
// The seat's mechanic groups (charhost_groups.h kGroups indexes; data, kept after a fall as the borrowed moves are)
static int char_mechanics(int seat, uint8_t* out, int max) {
  HostChar* c = char_of_seat(seat);
  int n = 0;
  for (int i = 0; c && i < c->nmech && n < max; i++) out[n++] = c->mech[i];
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
// hod.motion_map's entries for player object guest of the seat: n (id, anim) pairs (0: none, or the mod off / the
// character fallen). Each player object has its own map (B-proxy-motion-map-per-seat)
static int char_motion_map(int seat, uint32_t guest, int32_t* id, int32_t* anim, int max) {
  HostChar* c = char_of_seat(seat);
  if (!c || !guest || char_seat_off(seat)) return 0;
  return char_mmap_get(*c, guest, id, anim, max);
}
// hod.mute_native_voice's switch for player object guest of the seat (false once the mod falls); guest 0: whether any
// player of the seat is muted (the voice cue word points at the thunk only then)
static bool char_voice_muted(int seat, uint32_t guest = 0) {
  HostChar* c = char_of_seat(seat);
  if (!c || char_seat_off(seat)) return false;
  return guest ? char_mute_has(*c, guest) : char_mute_any(*c);
}

// One Lua call of a registry reference with args, under the owner's scope and the mod's lock (busy: not run). With
// rec (an enter): its two results are the state record's args (rec[0], rec[1]: 0-255, -1 none given)
enum CharRun : int { CRUN_NONE = 0, CRUN_RAN, CRUN_BUSY };
struct CharRecArgs {
  NetVal v[2];
  bool bad;
};
static NetVal char_rec_arg(lua_State* L, int idx, bool* bad);
static int char_tramp_enter(lua_State* L) {   // (the timer trampoline's shape; its two results into lm->emit_ctx's place)
  LuaMod* lm = lm_of(L);
  int ref = lm->call_ref;
  lm->call_ref = LUA_NOREF;
  if (ref == LUA_NOREF) return luaL_error(L, "hod: no state handler");
  lua_rawgeti(L, LUA_REGISTRYINDEX, ref);
  lua_insert(L, 1);
  CharRecArgs* out = (CharRecArgs*)lm->rec_out;
  lm->rec_out = nullptr;
  lua_call(L, lua_gettop(L) - 1, 2);
  if (out) {   // (both read before either is written: an error in the second keeps none)
    bool bad = false;
    const NetVal a = char_rec_arg(L, 1, &bad), b = char_rec_arg(L, 2, &bad);
    out->v[0] = a, out->v[1] = b, out->bad = bad;
  }
  return 0;
}
// (runs in the enter's protected call: a value that can't be sent is that handler's error on OpenHoD)
static NetVal char_rec_arg(lua_State* L, int idx, bool* bad) {
#ifdef HOD_FORK_HOST
  const int t = lua_type(L, idx);   // (a function, a player ...: said once, and sent as 0, as ever)
  if (t == LUA_TFUNCTION || t == LUA_TUSERDATA || t == LUA_TTHREAD || (t == LUA_TLIGHTUSERDATA && !nv_thing(L, idx)))
    return *bad = true, nv_int(0);
  return nv_from_lua(L, idx, "a state's enter");
#else
  if (lua_isnil(L, idx)) return NetVal{};
  int isint = 0;
  const NetVal v = nv_int(lua_tointegerx(L, idx, &isint));
  if (isint && nv_byte(v)) return v;
  *bad = true;
  return nv_int(0);
#endif
}
static CharRun char_call(LoadedMod* m, uint8_t ev, int ref, const EmitArg* a, int n, int32_t index, NetVal* rec = nullptr) {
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
  CharRecArgs got = {};
  const void *prev_args = lm->val_args, *prev_out = lm->rec_out;
  const int prev_n = lm->val_nargs;
  lm->rec_out = rec ? &got : nullptr;
  lm->val_args = rec ? nullptr : a, lm->val_nargs = n;   // (a display's texts and tables)
  EntryResult r = lm_call(lm, n, 0, kHandlerBudget, kHandlerCpuMs);
  lm->val_args = prev_args, lm->val_nargs = prev_n, lm->rec_out = (void*)prev_out;
  if (rec && r == ENTRY_OK) {
    rec[0] = got.v[0], rec[1] = got.v[1];
    if (got.bad && !m->mod.rec_args_said) {   // (once per start)
      m->mod.rec_args_said = true;
      mod_log(m->mod, 
#ifdef HOD_FORK_HOST
              "a script state's enter returned values that can't be sent, as a function or a player (sent as 0)"
#else
              "a script state's enter returned record args other than integers 0-255 (sent as 0)"
#endif
              );
    }
  }
  lm->call_ref = LUA_NOREF;
  lm->cur_event = prev;
  modlock_release(m->mod.lock);
  return CRUN_RAN;
}
// The same for a WASM callback (f: IM3Function of module wm); ret: its i32 result, when it has one
static CharRun char_call_wasm(LoadedMod* m, uint8_t ev, void* wmod, void* fn, const void** av, int n, int32_t index,
                              int32_t* ret = nullptr, const EmitArg* vals = nullptr, int first = 0, int nvals = 0) {
  WasmMod* wm = (WasmMod*)wmod;
  IM3Function f = (IM3Function)fn;
  if (!wm || !f || m->mod.off.load()) return CRUN_NONE;
  OwnerScope scope(index, 1, true);
  if (!ev_lock(m, ev, WAIT_OWNER_UPDATE)) return CRUN_BUSY;
  ev_note(ev);
  uint8_t prev = wm->cur_event;
  wm->cur_event = ev;
  const void* prev_vals = wm->val_args;
  const int prev_first = wm->val_first, prev_n = wm->val_nargs;
  wm->val_args = vals, wm->val_first = first, wm->val_nargs = nvals;   // (arg_type, arg_num, arg_str)
  WasmCallResult r = wm_call_fn(wm, f, kEventNames[ev], (uint32_t)n, av, kWasmHandlerUnits, kHandlerCpuMs);
  wm->val_args = prev_vals, wm->val_first = prev_first, wm->val_nargs = prev_n;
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
  ChainScope chain(wasm && !m->mod.off.load());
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
  if (char_owner(guest)) {   // (this machine's player's switches: a remote copy's spawn never resets them)
    c->off_now.store(c->off_start);
    c->air_jumps_now.store(c->air_jumps);
  }
  char_mmap_put(*c, guest, nullptr, 0);   // (a new player object starts with no motion map; its words are new too)
  char_mute_put(*c, guest, false);        // (and with its native voice: an older object's mute at its address is not its)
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
// OpenHoD (online protocol 21): any values. Two whole numbers 0-255 go as above; anything else goes ahead on the side channel
// under a number (bh_net.h nv_send, both packed one after the other) and the record names it: f1 + kRecByNumber, r7 and r8
// the number's low and high byte. No fixed count a second: a record goes while the game's packet has room for it (kNetRoom).
static const int kRecPerSecond = 8;
static const uint32_t kRecByNumber = 0x10000;
static bool char_record_send(LoadedMod* m, HostChar& c, uint32_t guest, int slot, const NetVal& a, const NetVal& b) {
  uint32_t r7 = (uint32_t)nv_whole(a), r8 = (uint32_t)nv_whole(b), by_number = 0;
#ifdef HOD_FORK_HOST
  if (g_net_waiting && g_net_waiting(guest) >= kNetRoom) return false;
  if (!nv_byte(a) || !nv_byte(b)) {
    NvBytes data;
    uint32_t number = 0;
    AcquireSRWLockExclusive(&g_mirror_lk);   // (the same two within a second: under the number they
    //  went by. Not later: who came since, or dropped them for newer ones, doesn't have them)
    CharMirror& e = char_mirror_at_locked(guest);
    if (e.sent_no && now_ms() - e.sent_no_ms < 1000 && nv_same(e.sent_a, a) && nv_same(e.sent_b, b)) number = e.sent_no;
    ReleaseSRWLockExclusive(&g_mirror_lk);
    if (!number) {
      nv_pack(data, a), nv_pack(data, b);
      uint32_t again = 0;
      if (!nv_send(net_mod_tag(m->mod), data, &number, &again)) return false;
      AcquireSRWLockExclusive(&g_mirror_lk);
      CharMirror& s = char_mirror_at_locked(guest);
      nv_hold(s.sent_a, a), nv_hold(s.sent_b, b), s.sent_no = number, s.sent_no_ms = now_ms(), s.sent_again = again;
      ReleaseSRWLockExclusive(&g_mirror_lk);
    }
    r7 = number & 0xFF, r8 = number >> 8, by_number = kRecByNumber;
  } else {   // (what went by a number is over)
    AcquireSRWLockExclusive(&g_mirror_lk);
    char_mirror_at_locked(guest).sent_again = 0;
    ReleaseSRWLockExclusive(&g_mirror_lk);
  }
#endif
  uint64_t now = now_ms();
  int k = 0;
  for (int i = 1; i < kRecPerSecond; i++)
    if (c.rec_times[i] < c.rec_times[k]) k = i;
#ifndef HOD_FORK_HOST
  if (c.rec_times[k] && now - c.rec_times[k] < 1000) return false;
#endif
  double mo = -1;
  if (!game_host_rd(guest, charhost::FO_CTRL, charhost::kMotionAt, charhost::FT_U32, &mo)) mo = -1;
  uint64_t args[8] = {guest, (uint64_t)(slot & 15) | (uint64_t)c.layout << 4, 11, 1, r7, r8, net_mod_tag(m->mod), 0};
  double f1 = (mo >= 0 && mo < 65535 ? mo + 1 : 0) + by_number;
  if (!game_call(GF_SPAWN_EVENT, args, 8, &f1)) return false;
  c.rec_times[k] = now ? now : 1;
  return true;
}

struct CharRecord {
  int base;         // the script state's base id
  int motion;       // the motion to request (-1: keep the slot's default)
  NetVal a, b;      // the args (0-255 on the older proxy)
  bool late;        // OpenHoD: the args it names by number are not here yet (nothing else of it is good)
};
// Whether remote copy guest's player has the same version of the character (OpenHoD: by its whole hash; the records' own
// few bits of it stay a second check)
static bool char_same_layout(const LoadedMod* m, const HostChar& c, uint32_t guest) {
#ifdef HOD_FORK_HOST
  return !guest || !g_net_same_layout || g_net_same_layout(guest, net_mod_tag(m->mod), c.layout_full);
#else
  (void)m, (void)c, (void)guest;
  return true;
#endif
}
// A record the spawn-event hook saw on a remote copy of seat's character (r4, r7-r9, f1 as sent). False: not this
// seat's mod's, another layout (logged once), or a slot or motion this character doesn't have (payloads are untrusted)
static bool char_record_check(int seat, uint32_t r4, uint32_t r7, uint32_t r8, uint32_t r9, double f1, CharRecord* out,
                              uint32_t guest = 0) {
  LoadedMod* m = nullptr;
  HostChar* c = char_of_seat(seat, &m);
  if (!c || char_seat_off(seat) || (r9 & 0xFFFF) != net_mod_tag(m->mod)) return false;
  if (((r4 >> 4) & 0xFFF) != c->layout || !char_same_layout(m, *c, guest)) {
    static std::atomic<bool> s_said[kHostSeats];
    if (!s_said[seat_ix(seat)].exchange(true))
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
  out->a = nv_int(r7 & 0xFF), out->b = nv_int(r8 & 0xFF);
  out->late = false;
  out->motion = -1;
#ifdef HOD_FORK_HOST
  if (f1 >= kRecByNumber) {
    f1 -= kRecByNumber;
    const std::shared_ptr<const NvGot> got = g_net_value_get ? g_net_value_get(guest, (r7 & 0xFF) | (r8 & 0xFF) << 8) : nullptr;
    if (!got) return out->late = true;
    if (got->n != 2) return false;   // (damaged, or not a state's two)
    out->a = got->v[0], out->b = got->v[1];
  }
#endif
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
// RESEARCH_BEHAVIOUR_FACTS.md Q3), told apart by r9: r8 = a sequence number (u8), r9 = 0 (a mod message's and a state
// record's r9 is the mod tag, bit 15 set; the compiled ports' are ASCII pairs), r10 = the mod's tag. The rest:
//   OpenHoD (online protocol 20): r4 = the rule's bits 0-15, f1 = the layout tag | its bits 16-27 << 12 (an integer below
//   2^24: it survives the float), r7 = held (0/1) | its bits 28-30 << 1: every rule an int counts
//   the older proxy: r4 = rule | layout tag << 4, r7 = held (0/1), f1 = 0 (its 4 rules)
struct HeldWire {
  uint32_t r4, r7;
  double f1;
};
static HeldWire held_pack(int rule, bool held, uint16_t layout) {
  const uint32_t k = (uint32_t)rule;
#ifdef HOD_FORK_HOST
  return {k & 0xFFFF, (held ? 1u : 0u) | (k >> 28 & 7) << 1, (double)((layout & 0xFFFu) | (k >> 16 & 0xFFF) << 12)};
#else
  return {(k & 15) | (uint32_t)layout << 4, held ? 1u : 0u, 0};
#endif
}
// False: no record held_pack makes (another shape: damaged, or another version's)
static bool held_unpack(uint32_t r4, uint32_t r7, double f1, int* rule, uint16_t* layout) {
#ifdef HOD_FORK_HOST
  if (r4 > 0xFFFF || r7 > 15 || !(f1 >= 0 && f1 < 16777216.0) || f1 != std::floor(f1)) return false;
  const uint32_t w = (uint32_t)f1;
  *layout = (uint16_t)(w & 0xFFF);
  *rule = (int)(r4 | (w >> 12) << 16 | (r7 >> 1) << 28);
#else
  (void)r7, (void)f1;
  *layout = (uint16_t)(r4 >> 4 & 0xFFF);
  *rule = (int)(r4 & 15);
#endif
  return true;
}
// The game call needs a GameScope. False: not sent (no such rule, the mod off).
static bool char_held_send(int seat, uint32_t guest, int rule, bool held, uint8_t seq) {
  LoadedMod* m = nullptr;
  HostChar* c = char_of_seat(seat, &m);
  if (!c || m->mod.off.load() || char_seat_off(seat) || rule < 0 || rule >= c->nheld) return false;
  const HeldWire w = held_pack(rule, held, c->layout);
  uint64_t args[8] = {guest, w.r4, 11, 1, w.r7, seq, 0, net_mod_tag(m->mod)};
  double f1 = w.f1;
  return game_call(GF_SPAWN_EVENT, args, 8, &f1);
}
// A held record the spawn-event hook saw on a remote copy of seat's character (r4, r7, r10, f1 as sent): its rule index.
// False: not this seat's mod's, another layout (another version of the mod: its copies keep today's behaviour), or a
// rule this character doesn't have (payloads are untrusted)
static bool char_held_check(int seat, uint32_t r4, uint32_t r7, uint32_t r10, double f1, int* rule, uint32_t guest = 0) {
  LoadedMod* m = nullptr;
  HostChar* c = char_of_seat(seat, &m);
  if (!c || m->mod.off.load() || char_seat_off(seat) || (r10 & 0xFFFF) != net_mod_tag(m->mod)) return false;
  int k = -1;
  uint16_t layout = 0;
  if (!held_unpack(r4, r7, f1, &k, &layout) || layout != c->layout || k < 0 || k >= c->nheld ||
      !char_same_layout(m, *c, guest))
    return false;
  *rule = k;
  return true;
}

// --- the mirror stream (v0.68, M3) -------------------------------------------------------------------------------------
// One record a frame while this machine's host player is in a mirror = "stream" / "buttons" state, sent after the
// state's update, on the same channel as the state record (kind 11 / sub 1), told apart by r9 = 0, r10 = kStreamTag
// (not a mod message's or a state record's: their r9 is a mod tag, bit 15 set; not a held record's: its r10 has bit 15;
// not the enemy record's 0x0E01; not an ASCII pair of the compiled ports): r4 = the word (u16), r7 = a sequence number
// (u8), r8 = slot | mode << 4 (mode 1 stream, 2 buttons), f1 = the mod tag's low 15 bits | the layout tag's low 9 bits
// << 15 (an integer below 2^24: it survives the float). Not counted against the mod's `net` rate or the 8 a second
// record pacing: C-online-remote-mirror-rate measured one record a frame each way on two instances (loss <= 1 %, no
// reordering, no queue drops). "stream" sends nothing until the state's first hod.stream; then every frame.
// OpenHoD: r8 bit 6 set: r4 is the number of a value of any kind (bh_net.h nv_send).
static const uint32_t kStreamTag = 0x0E02;
#ifdef HOD_FORK_HOST
// The number under which v is on its way to the other PCs, sent now unless it is the last one's. False: the link is behind
static bool char_stream_number(uint32_t mod_tag, uint32_t guest, const NetVal& v, uint32_t* number) {
  NvBytes data, last;
  nv_pack(data, v);
  AcquireSRWLockExclusive(&g_stream_lk);
  CharStream& e = char_stream_at_locked(guest);
  if (e.sent_no) nv_pack(last, e.sent);
  const uint32_t no = e.sent_no, uses = e.sent_uses++;
  const uint32_t before = e.sent_again;
  ReleaseSRWLockExclusive(&g_stream_lk);
  if (no && uses < 120 && last == data && !nv_again(mod_tag, before)) return *number = no, true;   // (again now and then: for who came since)
  uint32_t again = 0;
  if (!nv_send(mod_tag, data, number, &again)) return false;
  AcquireSRWLockExclusive(&g_stream_lk);
  CharStream& s = char_stream_at_locked(guest);
  nv_hold(s.sent, v), s.sent_no = *number, s.sent_uses = 0, s.sent_again = again;
  ReleaseSRWLockExclusive(&g_stream_lk);
  return true;
}
#endif
static bool char_stream_send(LoadedMod* m, HostChar& c, uint32_t guest, int slot, uint8_t mode) {
  NetVal v = {};
  if (!char_stream_word(guest, mode, &v)) return false;
  uint32_t w = (uint32_t)v.i & 0xFFFF, by_number = 0;
#ifdef HOD_FORK_HOST
  if (v.t != NV_INT || v.i < 0 || v.i > 0xFFFF) {   // (any other value: ahead on the side channel, once while it stays the same)
    if (!char_stream_number(net_mod_tag(m->mod), guest, v, &w)) return false;
    by_number = 1;
  }
#endif
  uint32_t frame = g_frame_no.load(std::memory_order_relaxed);
  uint8_t seq = 0;
  if (!char_stream_turn(guest, frame, &seq)) return false;   // (one a frame)
  uint64_t args[8] = {guest, w, 11, 1, seq, (uint64_t)(slot & 15) | (uint64_t)(mode & 3) << 4 | by_number << 6, 0, kStreamTag};
  double f1 = (double)((net_mod_tag(m->mod) & 0x7FFF) | ((uint32_t)c.layout & 0x1FF) << 15);
  if (!game_call(GF_SPAWN_EVENT, args, 8, &f1)) return false;
  char_stream_sent(guest, seq, frame);
  return true;
}
// A stream record the spawn-event hook saw on a remote copy of seat's character (r4, r7, r8, f1 as sent): queued for
// the copy's updates. False: not this seat's mod's (or another layout), or a slot that is not one of its stream states
// in that mode (payloads are untrusted)
static bool char_stream_check(int seat, uint32_t guest, uint32_t r4, uint32_t r7, uint32_t r8, double f1) {
  LoadedMod* m = nullptr;
  HostChar* c = char_of_seat(seat, &m);
  if (!c || m->mod.off.load() || char_seat_off(seat) || !(f1 >= 0 && f1 < 16777216.0) || f1 != std::floor(f1))
    return false;
  uint32_t tag = (uint32_t)f1;
  if ((tag & 0x7FFF) != (net_mod_tag(m->mod) & 0x7FFF) || ((tag >> 15) & 0x1FF) != ((uint32_t)c->layout & 0x1FF))
    return false;
  int slot = (int)(r8 & 15);
  uint8_t mode = (uint8_t)((r8 >> 4) & 3);
  const ScriptStateDecl* d = nullptr;
  for (int i = 0; i < c->nstates; i++)
    if (c->states[i].slot == slot) d = &c->states[i];
  if (!d || !mode || d->stream != mode || !char_same_layout(m, *c, guest)) return false;
  NetVal v = nv_int(r4 & 0xFFFF);
#ifdef HOD_FORK_HOST
  if (r8 & 0x40) v.t = NV_LATE;   // (its value is looked up when its turn comes)
#endif
  char_stream_push(guest, slot, mode, (uint8_t)r7, v, now_ms());
  return true;
}
// A remote copy's `input` replay (a "buttons" state, before its update replay): the character's own mod's input
// handlers (Lua, by their filter; WASM, all of its modules') get (p, held, pressed, released) with hod.is_replay() true
// and the replay's refusals; their answers are dropped (a copy has no buttons to change). A busy mod lock skips the frame
static void char_input_replay(LoadedMod* m, uint32_t guest, int32_t index, uint32_t held, uint32_t pressed,
                              uint32_t released) {
  bool any = m->lua && (m->lua->event_mask & (1ull << EV_INPUT));
  for (int w = 0; w < m->nwasm && !any; w++) any = m->wasm[w] && (m->wasm[w]->event_mask & (1ull << EV_INPUT));
  PlayerSlot* ps = any ? ev_player(guest, index) : nullptr;
  if (!ps || m->mod.off.load()) return;
  OwnerScope scope(index, 1, true);
  if (!ev_lock(m, EV_INPUT, WAIT_OWNER_UPDATE)) return;
  EmitArg a[4] = {{EmitArg::HANDLE, {}}, {EmitArg::INT, {}}, {EmitArg::INT, {}}, {EmitArg::INT, {}}};
  a[0].h = ps->h;
  a[1].i = held, a[2].i = pressed, a[3].i = released;
  ev_note(EV_INPUT);
  if (LuaMod* lm = m->lua) {
    InputState st = {held, pressed, released, held, false, false, ps->h};   // (the filter's player; no answer read)
    bool prev = lm->replay;
    lm->replay = true;
    lm_emit_run(lm, EV_INPUT, a, 4, input_match, nullptr, &st);
    lm->replay = prev;
  }
  for (int w = 0; w < m->nwasm && !m->mod.off.load(); w++) {
    WasmMod* wm = m->wasm[w];
    for (int h = 0; wm && h < wm->nhandlers && !m->mod.off.load(); h++) {
      if (wm->handlers[h].event != EV_INPUT) continue;
      InputAnswer ans = {};   // (hod.answer calls land here and are dropped)
      auto prev_fn = wm->ans_fn;
      void* prev_st = wm->ans_st;
      bool prev = wm->replay;
      wm->ans_fn = input_answer, wm->ans_st = &ans, wm->replay = true;
      ev_wasm_run(m, wm, h, wm->handlers[h].seq, EV_INPUT, a, 4);
      wm->ans_fn = prev_fn, wm->ans_st = prev_st, wm->replay = prev;
    }
  }
  modlock_release(m->mod.lock);
}
// A remote copy's update in a script state (charhost.h, before the update replay): a stream state takes its frame's
// record; a "buttons" state then runs the input replay with it (no record yet: none)
static void char_stream_frame(uint32_t guest, int32_t index, int seat, int base) {
  LoadedMod* m = nullptr;
  HostChar* c = char_of_seat(seat, &m);
  if (!c || !ev_ready() || m->mod.off.load() || char_seat_off(seat)) return;
  const ScriptStateDecl* d = char_state_of_base(*c, base);
  if (!d || !d->stream) return;
  uint16_t w = 0, prev = 0;
  if (!char_stream_pop(guest, d->slot, d->stream, now_ms(), &w, &prev) || d->stream != 2) return;
  char_input_replay(m, guest, index, w, (uint32_t)(w & ~prev) & 0xFFFF, (uint32_t)(prev & ~w) & 0xFFFF);
}

// WASM's state numbers: a native number, a script state -(its declaration index + 1), 0 none
static int32_t char_wasm_state(const HostChar& c, int base) {
  const ScriptStateDecl* d = base > 0 ? char_state_of_base(c, base) : nullptr;
  return d ? -(int32_t)(d - c.states) - 1 : (int32_t)base;
}

// A script state's handler (phase: 0 enter (other = the previous state), 1 update (dt), 2 exit (other = the next
// state, 0 unknown), 3 display (a remote copy's enter: other = the record's a | b << 8, -1 none), 4 motion_end (the
// game's motion-end call on this machine's player; Lua only: a WASM state has no such handler), 5 a remote copy's
// update and 6 its exit (other = the next state) in a `mirror` state (v0.59): the state's own update / exit run as
// replays (display's event: hod.is_replay() true, the same refusals)). CRUN_NONE: no script
// state there, or the mod off (the proxy sends the player to the template's idle state); CRUN_BUSY: the mod's lock was
// busy (enter: the proxy retries it). An enter on this machine's player sends the state record.
// in: a display's record with values of any kind (then other is not used)
static CharRun char_state(uint32_t guest, int32_t index, int seat, int phase, int base, int other, double dt,
                          const CharRecord* in = nullptr) {
  LoadedMod* m = nullptr;
  HostChar* c = char_of_seat(seat, &m);
  if (!c || !ev_ready() || char_seat_off(seat)) return CRUN_NONE;
  const ScriptStateDecl* d = char_state_of_base(*c, base);
  if (!d) return CRUN_NONE;
  PlayerSlot* ps = ev_player(guest, index);
  if (!ps) return CRUN_NONE;
  NetVal rec[2] = {};   // (nil: none given)
  if (phase == 3 && in) rec[0] = in->a, rec[1] = in->b;
  else if (phase == 3 && other >= 0) rec[0] = nv_int(other & 0xFF), rec[1] = nv_int((other >> 8) & 0xFF);
  if ((phase == 5 || phase == 6) && !d->mirror) return CRUN_RAN;   // (not a mirror state: nothing runs on the copy)
  if (phase == 3) char_mirror_put(guest, in || other >= 0, rec[0], rec[1], false);   // (the copy: the record's values)
  bool owner_enter = phase == 0 && char_owner(guest);
  if (owner_enter) char_mirror_put(guest, false, {}, {}, false);   // (a new state: hod.mirror starts empty)
  if (owner_enter && d->stream) char_stream_reset(guest);   // (v0.68: and hod.stream)
  bool replay = phase >= 5;   // (5 / 6: the copy's update / exit)
  int core = phase == 5 ? 1 : phase == 6 ? 2 : phase;   // (the handler they run)
  CharRun r = CRUN_NONE;
  bool has = false;
  if (d->wmod && phase == 4) {
    r = CRUN_NONE;   // (no WASM motion_end: handled)
  } else if (d->wmod) {   // (WebAssembly: hod_state's callbacks)
    int k = core < 0 || core > 3 ? 3 : core;
    static const uint8_t kEv[4] = {EV_STATE_ENTER, EV_AFTER_UPDATE, EV_STATE_EXIT, EV_DISPLAY};
    int32_t iv[3] = {wasm_handle(ps->h), 0, 0}, ret = INT32_MIN;   // (INT32_MIN: no result read)
    double dv = dt;
    const void* av[3] = {&iv[0], &iv[1], &iv[2]};
    int n = 2;
    if (k == 0 || k == 2) iv[1] = other > 0 ? char_wasm_state(*c, other) : 0;
    else if (k == 1) av[1] = &dv;
    else {   // (display: -1 for a nil arg; the whole values: arg_type and the rest)
      for (int i = 0; i < 2; i++) iv[1 + i] = rec[i].t ? (int32_t)nv_whole(rec[i]) : -1;
      n = 3;
    }
    const EmitArg vals[2] = {nv_arg(rec[0]), nv_arg(rec[1])};
    has = d->wfn[k] != nullptr;
    r = char_call_wasm(m, replay ? (uint8_t)EV_DISPLAY : kEv[k], d->wmod, d->wfn[k], av, n, index,
                       k == 0 && d->wenter_args ? &ret : nullptr, k == 3 ? vals : nullptr, 1, k == 3 ? 2 : 0);
    if (k == 0 && d->wenter_args && r == CRUN_RAN && ret != INT32_MIN) {
      int a = ret & 0xFFFF;   // (a | b << 8: bits 16 and up ignored)
      rec[0] = nv_int(a & 0xFF), rec[1] = nv_int(a >> 8);
    }
  } else {
    int* refs = m->lua ? m->lua->char_id_refs[c - m->mod.chars] : nullptr;
    EmitArg a[3];
    a[0].t = EmitArg::HANDLE, a[0].h = ps->h;
    int n = 2, ref = LUA_NOREF;
    uint8_t ev = EV_STATE_ENTER;
    switch (core) {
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
        for (int i = 0; i < 2; i++) a[1 + i] = nv_arg(rec[i]);
        break;
    }
    has = ref != LUA_NOREF;
    if (replay) ev = EV_DISPLAY;
    r = char_call(m, ev, ref, a, n, index, phase == 0 ? rec : nullptr);
  }
  if (r == CRUN_NONE && !has) r = CRUN_RAN;   // (a state without that handler is still handled)
  if (owner_enter && r == CRUN_RAN && !m->mod.off.load()) {
    NetVal ma = {}, mb = {};
    bool dirty = false;
    if (char_mirror_get(guest, &ma, &mb, &dirty) && dirty) rec[0] = ma, rec[1] = mb;   // (hod.mirror in enter wins)
    bool sent = char_record_send(m, *c, guest, d->slot, rec[0], rec[1]);
    if (rec[0].t || rec[1].t)   // (paced out in a mirror state: its update sends it when it may)
      char_mirror_put(guest, true, rec[0].t ? rec[0] : nv_int(0), rec[1].t ? rec[1] : nv_int(0), !sent && d->mirror);
  }
  if (phase == 1 && r == CRUN_RAN && d->mirror && !m->mod.off.load() && char_owner(guest)) {
    NetVal ma = {}, mb = {};
#ifdef HOD_FORK_HOST
    char_mirror_again(guest, net_mod_tag(m->mod));
#endif
    bool dirty = false;   // (a hod.mirror since the last record: sent when the pacing lets it)
    if (char_mirror_get(guest, &ma, &mb, &dirty) && dirty && char_record_send(m, *c, guest, d->slot, ma, mb))
      char_mirror_sent(guest, ma, mb);
    if (d->stream) char_stream_send(m, *c, guest, d->slot, d->stream);   // (v0.68: the frame's record)
  }
  if (phase == 3) {   // (the display event (p, state, a, b); WASM: (p, state i32, a, b), -1 for a nil arg)
    EmitArg e[4], we[4];
    e[0].t = EmitArg::HANDLE, e[0].h = ps->h;
    if (m->lua) char_state_arg(m->lua, *c, base, &e[1], m->lua->char_id_refs[c - m->mod.chars]);
    else e[1].t = EmitArg::NIL;
    for (int i = 0; i < 2; i++) {
      e[2 + i] = nv_arg(rec[i]);
      we[2 + i] = e[2 + i];
      if (!rec[i].t) we[2 + i].t = EmitArg::INT, we[2 + i].i = -1;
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
