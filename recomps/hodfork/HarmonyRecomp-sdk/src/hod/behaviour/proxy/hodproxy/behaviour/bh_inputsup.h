// bh_inputsup.h: `hod.input.suppress` (spec §5.2; DSS: Nathan's DSS masks RB / Y / attack before the native update),
// included by bh_api.h inside namespace bh after bh_anchor.h. Lua:
//   hod.input.suppress(p, buttons, reads) -> true / false: for this machine's player p's next `reads` input reads
//     (1-3600; one per owner update, spec "Units"), the game-button bits in `buttons` (the input block's mask, as the
//     `input` event's words; 1-0xFFFFFFFF) are cleared from the held, pressed and released words, after the `input`
//     event's handlers (features.h behaviour_input), so the native update never sees them. A later call replaces it
//     (any mod; the latest call wins); buttons 0 or reads 0: released at once. false: a remote copy (its input comes
//     in packets) or the table is full (16 players). Ends when its reads are used, at stage start / end, when another
//     object takes p's address, or when its mod goes off.
// WASM: input_suppress(p, buttons, reads) -> i32 1 / 0 (buttons 0 or reads 0: release).
// hod.input.history(p [, n]) and hod.input.inject(p, buttons, reads) (follow-up B): below, with input_history and
// input_inject for WASM.
#pragma once
// (included by bh_api.h inside namespace bh, after bh_anchor.h)

static const int kSuppressPlayers = 16, kSuppressMaxReads = 3600;
struct SuppressEntry {
  uint32_t guest;   // (0 free)
  const Mod* mod;
  uint32_t mask;
  int32_t left;     // reads left
};
static SuppressEntry g_isup[kSuppressPlayers];
static SRWLOCK g_isup_lk = SRWLOCK_INIT;
static std::atomic<int> g_isup_n{0};

static bool isup_set(uint32_t guest, const Mod* mod, uint32_t mask, int32_t reads) {
  bool ok = true;
  AcquireSRWLockExclusive(&g_isup_lk);
  SuppressEntry* e = nullptr;
  for (SuppressEntry& s : g_isup)
    if (s.guest == guest) e = &s;
  if (!mask || reads <= 0) {
    if (e) e->guest = 0, g_isup_n.fetch_sub(1);
  } else {
    for (int i = 0; i < kSuppressPlayers && !e; i++)
      if (!g_isup[i].guest) e = &g_isup[i], g_isup_n.fetch_add(1);
    for (int i = 0; i < kSuppressPlayers && !e; i++)   // (full: a mask of a mod that is off never applies again)
      if (g_isup[i].mod->off.load()) e = &g_isup[i];
    if (e) *e = {guest, mod, mask, reads};
    else ok = false;
  }
  ReleaseSRWLockExclusive(&g_isup_lk);
  return ok;
}
// --- hod.input.history and hod.input.inject (Behaviour API follow-up B; spec v0.19, v0.20 I, v0.21 E) --------------
// history: the last 16 reads of this machine's player p, the held and pressed words as the game read them (after the
// input handlers, suppress and inject: what the native update saw), newest first. Kept for every local player: it
// only observes (the game's input and its order are untouched).
// inject: for p's next `reads` reads the bits of `buttons` are added to held, and to pressed where the previous read
// didn't hold them (so an injected press counts as pressed on its first read); the read after the last one adds
// them to released where they're no longer held. Applied after the handlers and suppress. A later call replaces it
// (any mod; the latest wins); buttons 0 or reads 0 ends it at once. Ends like suppress (stage start / end, p's address
// taken, its mod off).
static const int kInputHistReads = 16;
struct InputHist {
  uint32_t guest;   // (0 free)
  uint32_t seq;     // reads recorded (the newest at (seq - 1) % 16)
  uint32_t held[kInputHistReads], pressed[kInputHistReads];
  const Mod* inj_mod;
  uint32_t inj_mask, inj_ending;   // (ending: the bits to release at the next read)
  int32_t inj_left;
};
static InputHist g_ihist[kSuppressPlayers];
static SRWLOCK g_ihist_lk = SRWLOCK_INIT;
static std::atomic<int> g_ihist_n{0};   // (slots in use)

static InputHist* ihist_slot(uint32_t guest, bool make) {   // (g_ihist_lk held exclusive when make)
  for (InputHist& h : g_ihist)
    if (h.guest == guest) return &h;
  if (!make) return nullptr;
  for (InputHist& h : g_ihist)
    if (!h.guest) {
      memset(&h, 0, sizeof h);
      h.guest = guest;
      g_ihist_n.fetch_add(1);
      return &h;
    }
  return nullptr;
}
// --- hod.input.hold_for / hod.input.release (spec v0.20 I, v0.21 E; the dive kick's input order, CHARLOTTE_MODS
// draft §5.4: Down arriving a read after Jump) ------------------------------------------------------------------------
// While `when` holds for this machine's player p (airborne: its module's air_mode isn't a grounded one; or its state
// is one of `states`: the module template's fields, bh_game.h player_tmpl), a press of `first` without `with` held is
// held back (cleared from held and pressed) for up to `window` reads (1-3); when `with` is held on one of them the game
// gets both on that read, else it gets the press on the read after the window: delayed, never lost, never doubled. A
// lone ground Jump is never delayed (`when` is required). A released handle, or its mod off, delivers a held-back press
// at the next read. Applied after the handlers and suppress, before inject. Buttons: "jump" (pressed bit 0x10) and
// "down" (held bit 0x8), the bits CHARLOTTE_DIVE_KICK.md read in the code, or a mask.
static const int kHoldMax = 16, kHoldWindowMax = 3;   // (kHoldMax: the older proxy; OpenHoD: any number)
#ifdef HOD_FORK_HOST
static const int kHoldStates = 54;   // (every state a character has)
#else
static const int kHoldStates = 8;
#endif
struct InputHold {
  uint32_t guest;   // (0 free)
  const Mod* mod;
  uint32_t first, with;
  int8_t window, pending;   // pending: reads held back so far (0 none)
  bool airborne, flush, rel_next;
  uint8_t gen;
  int nstates;
  int32_t states[kHoldStates];
};
static Grow<InputHold, kHoldMax> g_ihold;
static SRWLOCK g_ihold_lk = SRWLOCK_INIT;
static std::atomic<int> g_ihold_n{0};

static bool ihold_when(const InputHold& h) {   // (unreadable: false, never a delay)
  double v = 0;
  int ty = 0;
  if (h.airborne) return game_player_tmpl(h.guest, "grounded", 8, &v, &ty) && v == 0;
  if (!game_player_tmpl(h.guest, "state", 5, &v, &ty)) return false;
  for (int i = 0; i < h.nstates; i++)
    if ((double)h.states[i] == v) return true;
  return false;
}
static bool ihold_apply(uint32_t guest, uint32_t* held, uint32_t* pressed, uint32_t* released) {
  if (!g_ihold_n.load(std::memory_order_relaxed)) return false;
  bool changed = false;
  AcquireSRWLockExclusive(&g_ihold_lk);
  for (InputHold& h : g_ihold) {
    if (h.guest != guest) continue;
    if (h.rel_next) {   // (a press delivered on the last read that isn't held any more: its release)
      if (h.first & ~*held & ~*released) *released |= h.first & ~*held, changed = true;
      h.rel_next = false;
    }
    bool ending = h.flush || !h.mod || h.mod->off.load();
    if (h.pending) {
      if (ending || (*held & h.with) || h.pending >= h.window) {   // (deliver: with `with`, at the window's end, or the end)
        h.rel_next = !(*held & h.first);
        *held |= h.first, *pressed |= h.first;
        h.pending = 0;
        changed = true;
      } else {   // (still held back)
        if ((*held | *pressed | *released) & h.first) changed = true;
        *held &= ~h.first, *pressed &= ~h.first, *released &= ~h.first;
        h.pending++;
      }
    } else if (!ending && (*pressed & h.first) && !(*held & h.with) && ihold_when(h)) {
      *held &= ~h.first, *pressed &= ~h.first;
      h.pending = 1;
      changed = true;
    }
    if (ending && !h.pending && !h.rel_next) h.guest = 0, g_ihold_n.fetch_sub(1);
  }
  ReleaseSRWLockExclusive(&g_ihold_lk);
  return changed;
}
// A hold's handle: its place + 1 and, from bit kHoldGen on, its place's count of uses (1 up; positive as an i32)
#ifdef HOD_FORK_HOST
static const int kHoldGen = 24, kHoldGenMax = 0x7F;
#else
static const int kHoldGen = 8, kHoldGenMax = 0xFF;
#endif
// A new hold: its handle, 0 when there is no room
static int32_t ihold_add(const InputHold& in) {
  int32_t id = 0;
  AcquireSRWLockExclusive(&g_ihold_lk);
#ifdef HOD_FORK_HOST   // (the same hold again, a script that asks at every update: the one it has)
  for (uint32_t k = 0; k < g_ihold.n && !id; k++) {
    const InputHold& h = g_ihold[k];
    if (h.guest == in.guest && h.mod == in.mod && !h.flush && h.first == in.first && h.with == in.with && h.window == in.window &&
        h.airborne == in.airborne && h.nstates == in.nstates && !memcmp(h.states, in.states, sizeof in.states[0] * (size_t)in.nstates))
      id = (int32_t)(k + 1) | (int32_t)h.gen << kHoldGen;
  }
  if (id) return ReleaseSRWLockExclusive(&g_ihold_lk), id;
#endif
  uint32_t i = 0;
  while (i < g_ihold.n && g_ihold[i].guest) i++;
  if (i < g_ihold.n || (i < (1u << kHoldGen) - 2 && g_ihold.add())) {
    InputHold& h = g_ihold[i];
    const uint8_t gen = (uint8_t)(h.gen >= kHoldGenMax ? 1 : h.gen + 1);
    h = in;
    h.gen = gen;
    h.pending = 0, h.flush = h.rel_next = false;
    g_ihold_n.fetch_add(1);
    id = (int32_t)(i + 1) | (int32_t)gen << kHoldGen;
  }
  ReleaseSRWLockExclusive(&g_ihold_lk);
  return id;
}
// Releases a hold of mod: true when it was live (a held-back press goes to the game at the next read)
static bool ihold_release(const Mod* mod, int32_t id) {
  const uint32_t i = ((uint32_t)id & ((1u << kHoldGen) - 1)) - 1;
  bool ok = false;
  AcquireSRWLockExclusive(&g_ihold_lk);
  if (i >= g_ihold.n) {
    ReleaseSRWLockExclusive(&g_ihold_lk);
    return false;
  }
  InputHold& h = g_ihold[i];
  if (h.guest && h.mod == mod && h.gen == (uint8_t)(id >> kHoldGen) && !h.flush) {
    h.flush = true, ok = true;
    if (!h.pending && !h.rel_next) h.guest = 0, g_ihold_n.fetch_sub(1);
  }
  ReleaseSRWLockExclusive(&g_ihold_lk);
  return ok;
}
static void ihold_clear(uint32_t guest, const Mod* mod) {   // (isup_clear's ends; a mod's end flushes its holds)
  if (!g_ihold_n.load(std::memory_order_relaxed)) return;
  AcquireSRWLockExclusive(&g_ihold_lk);
  for (InputHold& h : g_ihold) {
    if (!h.guest) continue;
    if (mod) {
      if (h.mod != mod) continue;
      h.flush = true, h.mod = nullptr;   // (the record may be freed: never read again)
      if (!h.pending && !h.rel_next) h.guest = 0, g_ihold_n.fetch_sub(1);
    } else if (!guest || h.guest == guest) {
      h.guest = 0, g_ihold_n.fetch_sub(1);
    }
  }
  ReleaseSRWLockExclusive(&g_ihold_lk);
}

// The input read's (features.h behaviour_input), after the handlers and suppress: applies p's holds, then its
// injection to the words (true when they changed), then records the read
static bool iinj_apply_record(uint32_t guest, uint32_t* held, uint32_t* pressed, uint32_t* released) {
  if (!guest) return false;
  bool changed = ihold_apply(guest, held, pressed, released);
  AcquireSRWLockExclusive(&g_ihist_lk);
  if (InputHist* h = ihist_slot(guest, true)) {
    uint32_t prev = h->seq ? h->held[(h->seq - 1) % kInputHistReads] : 0;
    if (h->inj_left > 0 && h->inj_mod && h->inj_mod->off.load())   // (its mod off: what it held is released now)
      h->inj_ending |= h->inj_mask, h->inj_left = 0, h->inj_mask = 0;
    if (h->inj_ending) {
      uint32_t r = h->inj_ending & prev & ~*held;   // (only what the game saw held on the last read)
      if (r & ~*released) *released |= r, changed = true;
      h->inj_ending = 0;
    }
    if (h->inj_left > 0) {
      uint32_t m = h->inj_mask;
      uint32_t nh = *held | m, np = *pressed | (m & ~prev);
      changed = changed || nh != *held || np != *pressed;
      *held = nh, *pressed = np;
      if (--h->inj_left == 0) h->inj_ending = m, h->inj_mask = 0;
    }
    uint32_t k = h->seq++ % kInputHistReads;
    h->held[k] = *held, h->pressed[k] = *pressed;
  }
  ReleaseSRWLockExclusive(&g_ihist_lk);
  return changed;
}
static bool iinj_set(uint32_t guest, const Mod* mod, uint32_t mask, int32_t reads) {
  bool ok = true;
  AcquireSRWLockExclusive(&g_ihist_lk);
  InputHist* h = ihist_slot(guest, true);
  if (!h) ok = false;
  else {
    if (h->inj_left > 0)   // (bits the new call drops, or all of them when it ends: released next read)
      h->inj_ending |= (!mask || reads <= 0) ? h->inj_mask : h->inj_mask & ~mask;
    if (!mask || reads <= 0) h->inj_mask = 0, h->inj_left = 0, h->inj_mod = nullptr;
    else   // (bits injected again aren't released between: a call each update holds them)
      h->inj_ending &= ~mask, h->inj_mask = mask, h->inj_left = reads, h->inj_mod = mod;
  }
  ReleaseSRWLockExclusive(&g_ihist_lk);
  return ok;
}
// Up to n (at most 16) recorded reads of guest, newest first, into held / pressed; the count
static int ihist_get(uint32_t guest, int n, uint32_t* held, uint32_t* pressed) {
  if (!guest || !g_ihist_n.load(std::memory_order_relaxed)) return 0;
  int k = 0;
  AcquireSRWLockShared(&g_ihist_lk);
  if (InputHist* h = ihist_slot(guest, false)) {
    uint32_t have = h->seq < (uint32_t)kInputHistReads ? h->seq : (uint32_t)kInputHistReads;
    for (; k < n && (uint32_t)k < have; k++) {
      uint32_t i = (h->seq - 1 - (uint32_t)k) % kInputHistReads;
      held[k] = h->held[i], pressed[k] = h->pressed[i];
    }
  }
  ReleaseSRWLockShared(&g_ihist_lk);
  return k;
}

static void trace_clear(uint32_t guest, const Mod* mod);   // (bh_trace.h: hod.trace ends with the same events)
static void rec_clear(uint32_t guest, const Mod* mod);   // (bh_record.h: hod.debug.record too)
static void isup_clear(uint32_t guest = 0, const Mod* mod = nullptr) {
  trace_clear(guest, mod);
  rec_clear(guest, mod);
  ihold_clear(guest, mod);
  if (g_ihist_n.load(std::memory_order_relaxed)) {   // (history and injections: the same ends as suppress; a mod's
    AcquireSRWLockExclusive(&g_ihist_lk);            //  end takes its injections, the history stays)
    for (InputHist& h : g_ihist) {
      if (!h.guest) continue;
      if (mod) {
        if (h.inj_mod == mod)   // (what it held is released at the next read)
          h.inj_ending |= h.inj_left > 0 ? h.inj_mask : 0, h.inj_mask = 0, h.inj_left = 0, h.inj_mod = nullptr;
      } else if (!guest || h.guest == guest) {
        h.guest = 0, g_ihist_n.fetch_sub(1);
      }
    }
    ReleaseSRWLockExclusive(&g_ihist_lk);
  }
  if (!g_isup_n.load(std::memory_order_relaxed)) return;
  AcquireSRWLockExclusive(&g_isup_lk);
  for (SuppressEntry& s : g_isup)
    if (s.guest && (mod ? s.mod == mod : !guest || s.guest == guest)) s.guest = 0, g_isup_n.fetch_sub(1);
  ReleaseSRWLockExclusive(&g_isup_lk);
}
// The input read's (features.h behaviour_input): the mask to clear this read (0: none), one read used
static uint32_t isup_take(uint32_t guest) {
  if (!guest || !g_isup_n.load(std::memory_order_relaxed)) return 0;
  uint32_t mask = 0;
  AcquireSRWLockExclusive(&g_isup_lk);
  for (SuppressEntry& s : g_isup) {
    if (s.guest != guest) continue;
    if (s.mod->off.load() || s.left <= 0) {
      s.guest = 0, g_isup_n.fetch_sub(1);
      break;
    }
    mask = s.mask;
    if (--s.left <= 0) s.guest = 0, g_isup_n.fetch_sub(1);
    break;
  }
  ReleaseSRWLockExclusive(&g_isup_lk);
  return mask;
}

static bool isup_local(uint32_t g) {
  double local = 0;
  return g && game_field(g, PF_LOCAL, &local) && local != 0;
}
static int api_input_suppress(lua_State* L) {
  LuaMod* lm = lm_of(L);
  uint64_t h = lm_to_handle(L, 1, K_PLAYER);
  if (!h) return luaL_error(L, "hod.input.suppress: the first argument must be a player");
  int i1 = 0, i2 = 0;
  lua_Integer mask = lua_tointegerx(L, 2, &i1), reads = lua_tointegerx(L, 3, &i2);
  if (!i1 || mask < 0 || mask > 0xFFFFFFFFLL) return luaL_error(L, "hod.input.suppress: buttons must be a mask 0-0xFFFFFFFF");
  if (!i2 || reads < 0 || reads > kSuppressMaxReads)
    return luaL_error(L, "hod.input.suppress: reads must be a whole number 0-3600");
  lm_charge(L, kGetCost);
  uint32_t g = player_guest(h);
  bh_engine_enter(L);
  bool ok = isup_local(g) && isup_set(g, lm->mod, (uint32_t)mask, (int32_t)reads);
  bh_engine_leave(L);
  lua_pushboolean(L, ok);
  return 1;
}
m3ApiRawFunction(wapi_input_suppress) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArg(uint32_t, mask);
  m3ApiGetArg(int32_t, reads);
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  if (!wh) m3ApiTrap("hod.input.suppress: the first argument must be a player");
  if (reads < 0 || reads > kSuppressMaxReads) m3ApiTrap("hod.input.suppress: reads must be 0-3600");
  if (!wm_pay(runtime, kGetCost)) m3ApiTrap(wm_pay_trap(runtime));
  uint64_t h = wg_player(wh);
  uint32_t g = h ? player_guest(h) : 0;
  m3ApiReturn(isup_local(g) && isup_set(g, wm->mod, mask, reads) ? 1 : 0);
}

// hod.input.history(p [, n]) -> a list of up to n (1-16, default 16) reads, newest first, each {held = word,
// pressed = word}; an empty list before p's first read; nil when p isn't this machine's player
static int api_input_history(lua_State* L) {
  uint64_t h = lm_to_handle(L, 1, K_PLAYER);
  if (!h) return luaL_error(L, "hod.input.history: the first argument must be a player");
  int isn = 1;
  lua_Integer n = lua_isnoneornil(L, 2) ? kInputHistReads : lua_tointegerx(L, 2, &isn);
  if (!isn || n < 1 || n > kInputHistReads) return luaL_error(L, "hod.input.history: n must be a whole number 1-16");
  lm_charge(L, kGetCost + 2 * (int)n);
  uint32_t g = player_guest(h);
  uint32_t held[kInputHistReads], pressed[kInputHistReads];
  bh_engine_enter(L);
  bool local = isup_local(g);
  int k = local ? ihist_get(g, (int)n, held, pressed) : 0;
  bh_engine_leave(L);
  if (!local) {
    lua_pushnil(L);
    return 1;
  }
  lua_createtable(L, k, 0);
  for (int i = 0; i < k; i++) {
    lua_createtable(L, 0, 2);
    lua_pushinteger(L, held[i]);
    lua_setfield(L, -2, "held");
    lua_pushinteger(L, pressed[i]);
    lua_setfield(L, -2, "pressed");
    lua_rawseti(L, -2, i + 1);
  }
  return 1;
}
// hod.input.inject(p, buttons, reads) -> true / false (false: not this machine's player, or no room)
static int api_input_inject(lua_State* L) {
  LuaMod* lm = lm_of(L);
  uint64_t h = lm_to_handle(L, 1, K_PLAYER);
  if (!h) return luaL_error(L, "hod.input.inject: the first argument must be a player");
  int i1 = 0, i2 = 0;
  lua_Integer mask = lua_tointegerx(L, 2, &i1), reads = lua_tointegerx(L, 3, &i2);
  if (!i1 || mask < 0 || mask > 0xFFFFFFFFLL) return luaL_error(L, "hod.input.inject: buttons must be a mask 0-0xFFFFFFFF");
  if (!i2 || reads < 0 || reads > kSuppressMaxReads)
    return luaL_error(L, "hod.input.inject: reads must be a whole number 0-3600");
  lm_charge(L, kGetCost);
  uint32_t g = player_guest(h);
  bh_engine_enter(L);
  bool ok = isup_local(g) && iinj_set(g, lm->mod, (uint32_t)mask, (int32_t)reads);
  bh_engine_leave(L);
  lua_pushboolean(L, ok);
  return 1;
}
// WASM: input_history(p, out, n) -> the reads written (n at most 16; out: n pairs of u32 held, pressed, newest first),
// -1 when p isn't this machine's player; input_inject(p, buttons, reads) -> 1 / 0
m3ApiRawFunction(wapi_input_history) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArgMem(uint32_t*, out);
  m3ApiGetArg(int32_t, n);
  if (!wh) m3ApiTrap("hod.input_history: the first argument must be a player");
  if (n < 1 || n > kInputHistReads) m3ApiTrap("hod.input_history: n must be 1-16");
  m3ApiCheckMem(out, (size_t)n * 8);
  if (!wm_pay(runtime, kGetCost + 2 * (uint64_t)n)) m3ApiTrap(wm_pay_trap(runtime));
  uint64_t h = wg_player(wh);
  uint32_t g = h ? player_guest(h) : 0;
  if (!isup_local(g)) m3ApiReturn(-1);
  uint32_t held[kInputHistReads], pressed[kInputHistReads];
  int k = ihist_get(g, n, held, pressed);
  for (int i = 0; i < k; i++) {
    uint32_t pair[2] = {held[i], pressed[i]};
    memcpy((uint8_t*)out + 8 * i, pair, 8);
  }
  m3ApiReturn(k);
}
m3ApiRawFunction(wapi_input_inject) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArg(uint32_t, mask);
  m3ApiGetArg(int32_t, reads);
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  if (!wh) m3ApiTrap("hod.input_inject: the first argument must be a player");
  if (reads < 0 || reads > kSuppressMaxReads) m3ApiTrap("hod.input_inject: reads must be 0-3600");
  if (!wm_pay(runtime, kGetCost)) m3ApiTrap(wm_pay_trap(runtime));
  uint64_t h = wg_player(wh);
  uint32_t g = h ? player_guest(h) : 0;
  m3ApiReturn(isup_local(g) && iinj_set(g, wm->mod, mask, reads) ? 1 : 0);
}

// hod.input.hold_for{player = p, first = "jump" | mask, with = "down" | mask, window = n, when = {airborne = true} |
// {states = {...}}} -> a handle (a number), or nil (p isn't this machine's player, or 16 holds already);
// hod.input.release(handle) -> true when it was live
static bool hold_button(lua_State* L, int idx, uint32_t* out) {
  if (lua_type(L, idx) == LUA_TSTRING) {
    const char* s = lua_tostring(L, idx);
    if (!strcmp(s, "jump")) return *out = 0x10, true;
    if (!strcmp(s, "down")) return *out = 0x8, true;
    return false;
  }
  int isn = 0;
  lua_Integer v = lua_tointegerx(L, idx, &isn);
  if (!isn || v <= 0 || v > 0xFFFFFFFFLL) return false;
  *out = (uint32_t)v;
  return true;
}
static int api_input_hold_for(lua_State* L) {
  LuaMod* lm = lm_of(L);
  luaL_checktype(L, 1, LUA_TTABLE);
  lua_pushnil(L);
  while (lua_next(L, 1)) {   // (only known keys: a typo is an error)
    static const char* const kKeys[] = {"player", "first", "with", "window", "when"};
    bool known = false;
    if (lua_type(L, -2) == LUA_TSTRING)
      for (const char* k : kKeys) known = known || !strcmp(k, lua_tostring(L, -2));
    if (!known)
      return luaL_error(L, "hod.input.hold_for: unknown key '%s'", lua_type(L, -2) == LUA_TSTRING ? lua_tostring(L, -2) : "?");
    lua_pop(L, 1);
  }
  InputHold in = {};
  lua_getfield(L, 1, "player");
  uint64_t h = lm_to_handle(L, -1, K_PLAYER);
  lua_pop(L, 1);
  if (!h) return luaL_error(L, "hod.input.hold_for: player must be a player handle");
  lua_getfield(L, 1, "first");
  bool f_ok = hold_button(L, -1, &in.first);
  lua_getfield(L, 1, "with");
  bool w_ok = hold_button(L, -1, &in.with);
  lua_pop(L, 2);
  if (!f_ok || !w_ok || (in.first & in.with))
    return luaL_error(L, "hod.input.hold_for: first and with are \"jump\", \"down\" or masks, with no bit in common");
  lua_getfield(L, 1, "window");
  int isn = 0;
  lua_Integer win = lua_tointegerx(L, -1, &isn);
  lua_pop(L, 1);
  if (!isn || win < 1 || win > kHoldWindowMax) return luaL_error(L, "hod.input.hold_for: window must be 1-3 reads");
  in.window = (int8_t)win;
  lua_getfield(L, 1, "when");
  if (!lua_istable(L, -1)) return luaL_error(L, "hod.input.hold_for: when = {airborne = true} or {states = {...}} is required");
  lua_getfield(L, -1, "airborne");
  in.airborne = lua_toboolean(L, -1);
  lua_pop(L, 1);
  lua_getfield(L, -1, "states");
  if (lua_istable(L, -1)) {
    lua_Integer n = (lua_Integer)lua_rawlen(L, -1);
    if (n < 1 || n > kHoldStates) return luaL_error(L, "hod.input.hold_for: states: 1-%d state numbers", kHoldStates);
    for (lua_Integer i = 1; i <= n; i++) {
      lua_rawgeti(L, -1, i);
      int ok = 0;
      lua_Integer st = lua_tointegerx(L, -1, &ok);
      lua_pop(L, 1);
      if (!ok || st < 0 || st > 0xFFFF) return luaL_error(L, "hod.input.hold_for: states: whole numbers");
      in.states[in.nstates++] = (int32_t)st;
    }
  } else if (!lua_isnil(L, -1)) {
    return luaL_error(L, "hod.input.hold_for: states must be a list");
  }
  lua_pop(L, 2);
  if (in.airborne == (in.nstates > 0))
    return luaL_error(L, "hod.input.hold_for: when needs one of airborne = true or states = {...}");
  lm_charge(L, kGetCost);
  uint32_t g = player_guest(h);
  bh_engine_enter(L);
  int32_t id = 0;
  if (isup_local(g)) {
    in.guest = g, in.mod = lm->mod;
    id = ihold_add(in);
  }
  bh_engine_leave(L);
  if (id) lua_pushinteger(L, id);
  else lua_pushnil(L);
  return 1;
}
static int api_input_release(lua_State* L) {
  LuaMod* lm = lm_of(L);
  int isn = 0;
  lua_Integer id = lua_tointegerx(L, 1, &isn);
  if (!isn) return luaL_error(L, "hod.input.release: the argument must be a hold_for handle");
  lm_charge(L, kGetCost);
  lua_pushboolean(L, id > 0 && id <= INT32_MAX && ihold_release(lm->mod, (int32_t)id));
  return 1;
}
// WASM: input_hold_for(p, first, with, window, airborne, states, nstates) -> the handle, 0 when refused (nstates 0
// with airborne 1, or i32 states (OpenHoD 1-54, else 1-8) with airborne 0); input_release(handle) -> 1 / 0
m3ApiRawFunction(wapi_input_hold_for) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArg(uint32_t, first);
  m3ApiGetArg(uint32_t, with);
  m3ApiGetArg(int32_t, window);
  m3ApiGetArg(int32_t, airborne);
  m3ApiGetArgMem(const int32_t*, states);
  m3ApiGetArg(int32_t, nstates);
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  if (!wh) m3ApiTrap("hod.input_hold_for: the first argument must be a player");
  if (!first || !with || (first & with)) m3ApiTrap("hod.input_hold_for: first and with: masks with no bit in common");
  if (window < 1 || window > kHoldWindowMax) m3ApiTrap("hod.input_hold_for: window must be 1-3");
  if (nstates < 0 || nstates > kHoldStates || (airborne != 0) == (nstates > 0))
    m3ApiTrap("hod.input_hold_for: airborne 1 with no states, or airborne 0 with a list of states");
  m3ApiCheckMem(states, (size_t)nstates * 4);
  if (!wm_pay(runtime, kGetCost)) m3ApiTrap(wm_pay_trap(runtime));
  InputHold in = {};
  in.first = first, in.with = with, in.window = (int8_t)window, in.airborne = airborne != 0;
  for (int i = 0; i < nstates; i++) {
    int32_t st;
    memcpy(&st, (const uint8_t*)states + 4 * i, 4);
    in.states[in.nstates++] = st;
  }
  uint64_t h = wg_player(wh);
  uint32_t g = h ? player_guest(h) : 0;
  if (!isup_local(g)) m3ApiReturn(0);
  in.guest = g, in.mod = wm->mod;
  m3ApiReturn(ihold_add(in));
}
m3ApiRawFunction(wapi_input_release) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, id);
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  if (!wm_pay(runtime, kGetCost)) m3ApiTrap(wm_pay_trap(runtime));
  m3ApiReturn(id > 0 && id <= INT32_MAX && ihold_release(wm->mod, id) ? 1 : 0);
}
