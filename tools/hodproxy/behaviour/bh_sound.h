// bh_sound.h: sound cues and sound banks (SHIELD_ROD_BEHAVIOUR_PLAN.md part C), included by bh_api.h inside namespace
// bh after bh_bytes.h. Lua:
//   hod.sound_bank(xsb, xwb) -> true: a sound bank the proxy queues with every stage (the game's bank queue, as
//     shieldrod.h's ensure_sounds: once per audio queue, from the players' updates). Game paths
//     "data/sound/<name>.xsb" and "data/sound/<name>.xwb" (<name> [A-Za-z0-9_], 1-40 characters; e.g. files the Mod
//     Loader serves). Only while the mod loads; no count per mod or in all (two mods naming one bank share it); each
//     call costs kSoundBankCost of the entry's budget (a bank costs the game work every stage).
//     Where: a game file (the game's or one the Mod Loader serves) from D:, else from the one HoD package that holds
//     both files (a mod's own package, "package:data/sound/"), from its mount "DLCnn:" (2026-12-05; features.h
//     behaviour_bank_where / behaviour_banks_keep, bh_soundfind.h); a bank that doesn't load is logged once.
//     A voice bank "VX_<name>" whose twin "VXJ_<name>" is in the same place: the one of the language its voices are in
//     (hod.voice_language's for the bank's tag, else the game's switch) is loaded, as the game does with its own
//     banks; without a twin the bank named is loaded in every language.
//   hod.sound(cue, x, y) -> bool: the game plays cue (a loaded bank's cue name, [A-Za-z0-9_], 1-63 characters) at
//     world (x, y) now (82239218); true only when a loaded bank has the cue (the game's own lookup, after its language
//     swaps: features.h behaviour_cue_known; a voice cue that no loaded bank has in that language plays in the other one
//     when a bank has it). false: no loaded bank has it (then it isn't played at all), the check
//     couldn't be made (the game's loader busy: played, answered false), outside a hook that runs game code on this
//     worker, or past 16 cues this frame for the mod. The hurt and attack events count as such a hook for the cue calls
//     (hod.sound, hod.stop_sound, hod.sound_playing: bh_game.h SoundScope), not for the other game calls.
//     Its second result (v0.45): a sound handle (kind K_SOUND) whenever the game played the cue (also when the first
//     result is false because the bank check couldn't be made), else nil; at most 32 live per mod (past them the cue
//     still plays, with no handle; ended cues are reclaimed first). A handle belongs to the mod that played it and to
//     this stage (a new stage, or the end of one, makes it stale); nothing is sent online (each machine plays its own).
//     A sound at a place gets quieter with the distance when its entry in the bank has the game's distance block: the
//     tools put it in every bank they make or take in (docs/research/SOUND_DISTANCE_DESIGN.md).
//   hod.sound_everywhere(cue) -> bool, handle: as hod.sound, with no place (82591818, as the menus play): as loud all
//     over the map and in the middle, whatever the bank says. On this machine only, as hod.sound. OpenHoD's feature
//     sound-everywhere.
//   hod.stop_sound(h) -> bool: the game's stop by handle (82591AB8(h, 0): at once, no fade) on this machine. true: the
//     stop was sent (h is spent); false: h is stale, already stopped or ended, another mod's, or no game call is
//     possible now (as hod.sound). A non-sound argument raises.
//   hod.sound_playing(h) -> bool or nil: the game still plays the cue (82591BF0, generation-checked); false also for a
//     stale or another mod's handle (an ended cue's handle is spent); nil: no game call now.
//   A mod that fails closed (or is reloaded) has its live cues stopped at the next player update (sound_stops_drain).
// WASM: sound_bank(xsb ptr, n, xwb ptr, n) -> i32 1 / 0 (only in hod_init; a bad path traps), sound(cue ptr, n, f64 x,
//   f64 y) -> i32 1 played, 0 not (a bad cue name traps); sound_play(cue ptr, n, f64 x, f64 y) -> i32 a sound handle,
//   0 none (as hod.sound's second result); sound_everywhere(cue ptr, n) -> i32 the same without a place; stop_sound(h) -> i32 1 sent / 0 not; sound_playing(h) -> i32 1 / 0, -1 no
//   call now (a handle of another kind traps; a stale one answers 0).
//   hod.music(cue) -> true / false / nil (music zones, 2026-12-02; docs/research/MUSIC_SWITCH.md): this machine's music
//     switches to the track whose cue is `cue` (any track the game has: a stage's, a boss's, a music pack's), with the
//     game's own switch 82599F08 (the old cue fades out, the new track's bank loads, its cue plays). true: switching,
//     or that track is already playing (then nothing happens: no restart); false: the game has no track of that name;
//     nil: not now (the stage's music hasn't begun, a jingle plays, a switch is still under way, outside a hook that
//     runs game code on this worker, or past 4 calls this frame for the mod): ask again later. Each machine plays its
//     own music: a call changes only this machine's.
//   hod.music_now() -> cue or nil: the track playing (or being switched to) on this machine.
//   hod.stage() -> name or nil: the stage running (e.g. "stage31_99"), nil between stages.
// WASM: music(cue ptr, n) -> i32 1 / 0 / -1 (as true / false / nil; a bad cue name traps); music_now(dst, cap) and
//   stage(dst, cap) -> i32 the name's length (0 none; written only when it fits cap).
//   hod.voice_language(tag, lang) -> true (2026-12-05, the voice-language mod): voices whose name has this tag play in
//     that language instead of the game's one switch. A voice name is "VX_<tag>..." (English) or "VXJ_<tag>..."
//     (Japanese): a bank "VX_SOMA", its cues "VX_SOM_ATK1" / "VX_SOM4_ATK1", the select voice "VX_SOM_SELECT"; the tag
//     runs to the next '_' or '.', and a tag not set is tried again without its trailing digits ("SOM4" -> "SOM").
//     A tag matches whole: the bank's tag ("SOMA") and the cues' ("SOM") are different tags, so set both for a
//     character ("SOMA" alone leaves the cues, "SOM" alone leaves the bank, and the Japanese cues then play nothing).
//     tag: [A-Za-z0-9], 1-15 characters, or "*" for every voice whose tag isn't set; lang "en", "ja" or "game" (the
//     game's switch, as without the call). Only while the mod loads; any number of tags (a later call for a tag replaces
//     an earlier one, also another mod's). The proxy's hooks (features.h, "voice language"): the bank queue by path
//     825912B8 and by id 825910F0 run with the game's voice word set to the tag's language for that call only, and the
//     play by name 82591818 swaps "VX_" / "VXJ_" in the cue's name (as the game's own 825919B0 does by its switch);
//     a language whose twin isn't there is silent, as with the game's own setting (but not a mod's own bank and
//     hod.sound: see there).
// WASM: voice_language(tag ptr, n, i32 lang: 0 English, 1 Japanese, -1 the game's) -> i32 1 set, 0 not (not while
//   the mod loads: called after its load); a bad tag or lang traps.
#pragma once
// (included by bh_api.h inside namespace bh; bh_stable.h comes before, outside it)

static const int kSoundsPerFrame = 16, kCueMax = 63;
struct SoundBank {
  char xsb[64], xwb[64];   // the game's paths: "D:\data\sound\<name>.xsb" (the bank queue adds no drive; a bank in a
                           // package is queued from its mount instead: features.h behaviour_banks_keep)
  bool both;               // (a select voice with no "VXJ_" cue of its own: this bank stays loaded beside its twin)
  bool select;             // (a select voice's: bh_character.h bank_select_langs says in which languages)
};
// Every bank the mods ask for, in a table that grows (bh_stable.h: an element never moves, so a hook reads it without a
// lock below the published count). It held 16 in all and 4 a mod before (T-recomp-fork-nolimit-script-tables d); the
// game's own bank lists behind it grow too (OpenHoD src/hod/ports/soundlists.h), so the bound is sound memory.
static Stable<SoundBank> g_banks;
static std::atomic<int> g_nbanks{0};   // (filled while the mods load, before any hook runs; read by features.h)
// Bumped when a bank is added or made a select voice's (features.h behaviour_banks_keep looks at every bank again then)
static std::atomic<int> g_banks_gen{0};
// The banks by their paths (sound_bank_add's duplicate check, one look instead of a walk of every bank) and its lock
// (which also makes the adds one at a time)
static SRWLOCK g_banks_lk = SRWLOCK_INIT;
static NameIndex g_bank_ix;
// What one hod.sound_bank costs the entry's budget (instructions): the bank is looked for in the content folders once
// and queued (two game calls) with every stage, so a mod that names thousands spends its load budget, as other work does
static const int kSoundBankCost = 1024;

static bool sound_name_ok(const char* s, size_t n, size_t max) {
  if (n < 1 || n > max) return false;
  for (size_t i = 0; i < n; i++) {
    char c = s[i];
    if (!((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_')) return false;
  }
  return true;
}
// "data/sound/<name>.<ext>" -> "D:\data\sound\<name>.<ext>" (false: not that form)
static bool bank_path(const char* s, size_t n, const char* ext, char* out) {
  static const char kDir[] = "data/sound/";
  const size_t dn = sizeof kDir - 1;
  if (n < dn + 5 || memcmp(s, kDir, dn) || s[n - 4] != '.' || memcmp(s + n - 3, ext, 3)) return false;
  if (!sound_name_ok(s + dn, n - dn - 4, 40)) return false;
  snprintf(out, 64, "D:\\data\\sound\\%.*s", (int)(n - dn), s + dn);
  return true;
}
// The bank with these paths below n, else -1 (under g_banks_lk)
static int sound_bank_find(const char* xsb, const char* xwb, int n) {
  return g_bank_ix.find(
      xsb, [](int32_t k) { return (const char*)g_banks[k].xsb; },
      [n, xwb](int32_t k) { return k < n && !strcmp(g_banks[k].xwb, xwb); });
}
// Registers a bank for mod m (load only). why: the refusal. count false (a host character's select_voice, one of the
// mod's own asset banks): not counted in m.nbanks (the mod's hod.sound_bank calls)
static bool sound_bank_add(Mod& m, const char* xsb, size_t xn, const char* xwb, size_t wn, const char** why,
                           bool count = true) {
  SoundBank nb = {};
  if (!bank_path(xsb, xn, "xsb", nb.xsb) || !bank_path(xwb, wn, "xwb", nb.xwb))
    return *why = "the paths must be data/sound/<name>.xsb and data/sound/<name>.xwb ([A-Za-z0-9_], 1-40)", false;
  if (!m.loading) return *why = "only while the mod loads", false;
  AcquireSRWLockExclusive(&g_banks_lk);
  int n = g_nbanks.load();
  if (sound_bank_find(nb.xsb, nb.xwb, n) >= 0) {
    ReleaseSRWLockExclusive(&g_banks_lk);
    return m.nbanks += count, true;
  }
  SoundBank* to = n < 0x7FFFFFFF ? g_banks.at((size_t)n) : nullptr;
  if (!to) {
    ReleaseSRWLockExclusive(&g_banks_lk);
    return *why = "no memory left for another sound bank", false;
  }
  *to = nb;
  g_bank_ix.add(n, [](int32_t k) { return (const char*)g_banks[k].xsb; });   // (out of memory: a duplicate later is a
                                                                             // second entry, as two names would be)
  g_nbanks.store(n + 1, std::memory_order_release);
  g_banks_gen.fetch_add(1);
  ReleaseSRWLockExclusive(&g_banks_lk);
  m.nbanks += count;
  return true;
}
// The bank these paths were just added as is a select voice's (both: SoundBank::both); its index (load only)
static int sound_bank_select(const char* xsb, size_t xn, const char* xwb, size_t wn, bool both) {
  SoundBank p = {};
  if (!bank_path(xsb, xn, "xsb", p.xsb) || !bank_path(xwb, wn, "xwb", p.xwb)) return -1;
  AcquireSRWLockExclusive(&g_banks_lk);
  const int i = sound_bank_find(p.xsb, p.xwb, g_nbanks.load());
  if (i >= 0) {
    g_banks[i].select = true;
    g_banks[i].both |= both;
    g_banks_gen.fetch_add(1);
  }
  ReleaseSRWLockExclusive(&g_banks_lk);
  return i;
}
// ---- sound handles (v0.45): the mod's live ones in m.sounds (under the mod's lock: every caller is its handler)
// Drops entry i (its engine handle released when still live)
static void sound_drop(Mod& m, int i) {
  handle_release(g_handles, m.sounds[i].h, now_ms());
  m.sounds[i] = m.sounds[--m.nsounds];
}
// The entry of h among m's live sounds (a stale or another stage's entry is dropped on the way), or -1
static int sound_find(Mod& m, uint64_t h) {
  uint32_t gen = g_stage_gen.load(std::memory_order_relaxed);
  int found = -1;
  for (int i = m.nsounds - 1; i >= 0; i--) {
    HandleSlot hs;
    if (m.sounds[i].gen != gen || !handle_get(g_handles, m.sounds[i].h, K_SOUND, &hs)) {
      sound_drop(m, i);
      if (found == m.nsounds) found = i;   // (the last entry moved into i)
      continue;
    }
    if (m.sounds[i].h == h) found = i;
  }
  return found;
}
// A handle for the cue gh m just played, or 0 (the older proxy: the 32 taken even after reclaiming ended cues, logged once
// a start)
static uint64_t sound_handle_new(Mod& m, uint32_t gh) {
  if (gh == 0xFFFFFFFFu) return 0;
  sound_find(m, 0);   // (stale and other stages' entries out)
  if (m.nsounds >= m.sounds_look) {   // (every ended cue reclaimed at once, so the next plays ask nothing)
    for (int i = m.nsounds - 1; i >= 0; i--)
      if (game_sound_alive(m.sounds[i].gh) == 0) sound_drop(m, i);
#ifdef HOD_FORK_HOST   // (again when twice as many are there as play on now)
    m.sounds_look = m.nsounds * 2 > kSoundsLookAt ? m.nsounds * 2 : kSoundsLookAt;
#endif
  }
  if (m.nsounds >= kMaxModSounds) {
    if (!m.sounds_cap_said) m.sounds_cap_said = true, mod_log(m, "hod.sound: 32 live sound handles: the cue plays without one");
    return 0;
  }
  if (!array_room(m.sounds, m.sounds_cap, m.nsounds + 1)) return 0;
  uint64_t h = handle_make(g_handles, K_SOUND, m.index, -1, gh, now_ms());
  if (h) m.sounds[m.nsounds++] = {h, gh, g_stage_gen.load(std::memory_order_relaxed)};
  return h;
}
// hod.stop_sound's phase 2: true when the stop was sent (the handle is spent)
static bool sound_stop_now(Mod& m, uint64_t h) {
  int i = sound_find(m, h);
  if (i < 0 || game_stop_sound(m.sounds[i].gh) != 1) return false;
  sound_drop(m, i);
  return true;
}
// hod.sound_playing's phase 2: 1 playing, 0 not (stale, another mod's, ended: the handle is spent), -1 no call now
static int sound_playing_now(Mod& m, uint64_t h) {
  int i = sound_find(m, h);
  if (i < 0) return 0;
  int r = game_sound_alive(m.sounds[i].gh);
  if (r == 0) sound_drop(m, i);
  return r < 0 ? -1 : r;
}

// A mod's live cues stopped after it went off (ev_undo) or before a reload: their game handles are queued here (under
// the mod's lock) and stopped at the next player update, which may call the game (sound_stops_drain). The queue grows
// (T-recomp-fork-nolimit-script-tables; before: 128, the rest kept playing): real bound memory
struct SoundStop {
  uint32_t gh, gen;
};
static SRWLOCK g_snd_stop_lk = SRWLOCK_INIT;
static SoundStop* g_snd_stop;   // (under g_snd_stop_lk; the drain takes the whole array)
static int g_snd_stop_n, g_snd_stop_cap;
static std::atomic<bool> g_snd_stop_any{false};
static int sound_stops_queue(Mod& m) {
  uint32_t gen = g_stage_gen.load(std::memory_order_relaxed);
  int n = 0;
  AcquireSRWLockExclusive(&g_snd_stop_lk);
  for (int i = 0; i < m.nsounds; i++) {
    HandleSlot hs;
    if (m.sounds[i].gen != gen || !handle_get(g_handles, m.sounds[i].h, K_SOUND, &hs)) continue;
    if (g_snd_stop_n >= g_snd_stop_cap) {
      int want = g_snd_stop_cap ? g_snd_stop_cap * 2 : 64;
      SoundStop* b = want > 0 ? static_cast<SoundStop*>(realloc(g_snd_stop, (size_t)want * sizeof(SoundStop))) : nullptr;
      if (!b) continue;   // (no memory: that cue plays on)
      g_snd_stop = b, g_snd_stop_cap = want;
    }
    g_snd_stop[g_snd_stop_n++] = {m.sounds[i].gh, gen}, n++;
  }
  if (g_snd_stop_n) g_snd_stop_any.store(true);
  ReleaseSRWLockExclusive(&g_snd_stop_lk);
  for (int i = 0; i < m.nsounds; i++) handle_release(g_handles, m.sounds[i].h, now_ms());
  m.nsounds = 0;
  return n;
}
// From a player update's game scope: the queued stops of this stage, once (another stage's: dropped)
static void sound_stops_drain() {
  if (!g_snd_stop_any.load(std::memory_order_relaxed)) return;
  AcquireSRWLockExclusive(&g_snd_stop_lk);
  SoundStop* q = g_snd_stop;
  int n = g_snd_stop_n;
  g_snd_stop = nullptr, g_snd_stop_n = g_snd_stop_cap = 0;
  g_snd_stop_any.store(false);
  ReleaseSRWLockExclusive(&g_snd_stop_lk);
  uint32_t now = g_stage_gen.load(std::memory_order_relaxed);
  for (int i = 0; i < n; i++)
    if (q[i].gen == now) game_stop_sound(q[i].gh);
  free(q);
}

// hod.sound's phase 2: the per-frame count, then the game's call (*h: the new sound handle, 0 none)
static bool sound_now(Mod& m, const char* cue, size_t n, double x, double y, uint64_t* h = nullptr, bool everywhere = false) {
  if (h) *h = 0;
  if (!std::isfinite(x) || !std::isfinite(y) || std::fabs(x) > 2e9 || std::fabs(y) > 2e9) return false;
  uint32_t f = g_frame_no.load(std::memory_order_relaxed);
  if (m.sound_frame != f) m.sound_frame = f, m.sound_n = 0;
#ifndef HOD_FORK_HOST   // (OpenHoD: as many as there is time for, kSoundFrameMs below)
  if (m.sound_n >= kSoundsPerFrame) return false;
#endif
  char c[kCueMax + 1];
  memcpy(c, cue, n);
  c[n] = 0;
  uint32_t gh = 0xFFFFFFFFu;
  int r = everywhere ? game_sound_all(c, &gh) : game_sound(c, x, y, &gh);
  if (r >= 0) m.sound_n++;   // (a call made, played or not)
  if (h && r >= 0) *h = sound_handle_new(m, gh);
  return r == 1;
}

// The game's sound calls from a script (hod.sound, hod.stop_sound, hod.sound_playing, hod.music): their time is the
// game's (the cue lookup in every loaded bank under the sound loader's mutex, then the game's play), not the script's,
// so it is excluded from the CPU time guard as lock waits are (bh_timeguard.h: CPU and wall time). Gunner feedback
// 2026-12-06: a cue start from a mod's own bank cost about 10 ms of the 20 ms, and two in one after_update stopped the
// handler every time. The per-frame caps (16 cues in the older proxy, 4 music calls a mod) still bound them; the instruction cost
// (kGameCallCost) is unchanged. Each call is counted for the time stop's log line (Mod::entry_snd_n) and timed for the
// stage_end line (mod_sound_report). So that the exclusion can't hide a long frame, a mod's starts (hod.sound,
// hod.music) get kSoundFrameMs of wall time a frame (all its sound calls count toward it): past it a start answers
// false with no call (sound_time_ok; one "limit" line a start). g: the running entry's guard, or null (no entry).
static const double kSoundFrameMs = 4.0;
static void sound_time_frame(Mod& m) {
  uint32_t f = g_budget_frame.load(std::memory_order_relaxed);
  if (m.snd_frame != f) m.snd_frame = f, m.snd_frame_qpc = 0;
}
// Before a start: true while this frame's sound time is under kSoundFrameMs (false: counted and logged once a start)
static bool sound_time_ok(Mod& m) {
  sound_time_frame(m);
  if (qpc_to_ms(m.snd_frame_qpc) < kSoundFrameMs) return true;
  m.snd_stage_refused++;
  mod_limit(m, LIM_SOUND_TIME, "hod.sound / hod.music: past 4 ms of the game's sound work this frame: starts answer "
                               "false until the next frame");
  return false;
}
struct SoundExcl {
  Mod& m;
  Exclusion e;
  bool on;
  int64_t q0;
  SoundExcl(Mod& mod, TimeGuard* g) : m(mod), on(g != nullptr), q0(qpc_now()) {
    if (on) exclusion_begin(e, *g, true);
  }
  ~SoundExcl() {
    if (on) exclusion_end(e);
    int64_t d = qpc_now() - q0;
    m.entry_snd_n++;
    m.entry_snd_qpc += d;
    sound_time_frame(m);
    m.snd_frame_qpc += d;
    m.snd_stage_n++;
    m.snd_stage_qpc += d;
    if (d > m.snd_stage_max) m.snd_stage_max = d;
  }
  SoundExcl(const SoundExcl&) = delete;
  SoundExcl& operator=(const SoundExcl&) = delete;
};
static TimeGuard* snd_guard(lua_State* L) {
  LuaMod* lm = lm_of(L);
  return lm->active ? &lm->guard : nullptr;
}
static TimeGuard* snd_guard(IM3Runtime rt) {
  WasmMod* wm = (WasmMod*)m3_GetUserData(rt);
  return wm && wm->active ? &wm->guard : nullptr;
}

static int api_sound_bank(lua_State* L) {
  size_t xn = 0, wn = 0;
  const char* xsb = luaL_checklstring(L, 1, &xn);
  const char* xwb = luaL_checklstring(L, 2, &wn);
  const char* why = nullptr;
  lm_charge(L, kSoundBankCost);
  if (!sound_bank_add(*lm_of(L)->mod, xsb, xn, xwb, wn, &why)) return luaL_error(L, "hod.sound_bank: %s", why);
  lua_pushboolean(L, 1);
  return 1;
}
static int api_sound(lua_State* L) {
  size_t n = 0;
  const char* cue = luaL_checklstring(L, 1, &n);
  int nx = 0, ny = 0;
  double x = lua_tonumberx(L, 2, &nx), y = lua_tonumberx(L, 3, &ny);
  if (!sound_name_ok(cue, n, kCueMax)) return luaL_error(L, "hod.sound: the cue must be [A-Za-z0-9_], 1-63 characters");
  if (!nx || !ny) return luaL_error(L, "hod.sound: x and y must be numbers");
  lm_charge(L, kGameCallCost);
  uint64_t h = 0;
  bool played;
  {
    Mod& sm = *lm_of(L)->mod;
    if (sound_time_ok(sm)) {
      SoundExcl ex(sm, snd_guard(L));
      played = sound_now(sm, cue, n, x, y, &h);
    } else {
      played = false;
    }
  }
  lua_pushboolean(L, played);
  lm_push_handle(L, h);   // (nil: not played, or no handle left)
  return 2;
}
static int api_sound_everywhere(lua_State* L) {
  size_t n = 0;
  const char* cue = luaL_checklstring(L, 1, &n);
  if (!sound_name_ok(cue, n, kCueMax))
    return luaL_error(L, "hod.sound_everywhere: the cue must be [A-Za-z0-9_], 1-63 characters");
  lm_charge(L, kGameCallCost);
  uint64_t h = 0;
  bool played = false;
  {
    Mod& sm = *lm_of(L)->mod;
    if (sound_time_ok(sm)) {
      SoundExcl ex(sm, snd_guard(L));
      played = sound_now(sm, cue, n, 0, 0, &h, true);
    }
  }
  lua_pushboolean(L, played);
  lm_push_handle(L, h);
  return 2;
}
static uint64_t sound_arg(lua_State* L, const char* fn) {
  uint64_t h = lm_to_handle(L, 1, K_SOUND);
  if (!h) luaL_error(L, "%s: h must be a sound handle", fn);
  return h;
}
static int api_stop_sound(lua_State* L) {
  uint64_t h = sound_arg(L, "hod.stop_sound");
  lm_charge(L, kGameCallCost);
  bool sent;
  {
    SoundExcl ex(*lm_of(L)->mod, snd_guard(L));
    sent = sound_stop_now(*lm_of(L)->mod, h);
  }
  lua_pushboolean(L, sent);
  return 1;
}
static int api_sound_playing(lua_State* L) {
  uint64_t h = sound_arg(L, "hod.sound_playing");
  lm_charge(L, kGameCallCost);
  int r;
  {
    SoundExcl ex(*lm_of(L)->mod, snd_guard(L));
    r = sound_playing_now(*lm_of(L)->mod, h);
  }
  if (r < 0) lua_pushnil(L);
  else lua_pushboolean(L, r);
  return 1;
}

m3ApiRawFunction(wapi_sound_bank) {
  m3ApiReturnType(int32_t);
  m3ApiGetArgMem(const char*, xsb);
  m3ApiGetArg(int32_t, xn);
  m3ApiGetArgMem(const char*, xwb);
  m3ApiGetArg(int32_t, wn);
  if (xn < 0 || xn > 64 || wn < 0 || wn > 64) m3ApiTrap("hod.sound_bank: a path over 64 bytes");
  m3ApiCheckMem(xsb, (size_t)xn);
  m3ApiCheckMem(xwb, (size_t)wn);
  const char* why = nullptr;
  Mod& m = *((WasmMod*)m3_GetUserData(runtime))->mod;
  char tmp[64];
  if (!bank_path(xsb, (size_t)xn, "xsb", tmp) || !bank_path(xwb, (size_t)wn, "xwb", tmp))
    m3ApiTrap("hod.sound_bank: the paths must be data/sound/<name>.xsb and .xwb");
  if (!wm_pay(runtime, kSoundBankCost)) m3ApiTrap(wm_pay_trap(runtime));
  m3ApiReturn(sound_bank_add(m, xsb, (size_t)xn, xwb, (size_t)wn, &why) ? 1 : 0);
}
m3ApiRawFunction(wapi_sound) {
  m3ApiReturnType(int32_t);
  m3ApiGetArgMem(const char*, cue);
  m3ApiGetArg(int32_t, n);
  m3ApiGetArg(double, x);
  m3ApiGetArg(double, y);
  if (n < 0 || n > kCueMax) m3ApiTrap("hod.sound: the cue must be [A-Za-z0-9_], 1-63 characters");
  m3ApiCheckMem(cue, (size_t)n);
  if (!sound_name_ok(cue, (size_t)n, kCueMax)) m3ApiTrap("hod.sound: the cue must be [A-Za-z0-9_], 1-63 characters");
  if (!wm_pay(runtime, kGameCallCost)) m3ApiTrap(wm_pay_trap(runtime));
  Mod& sm = *((WasmMod*)m3_GetUserData(runtime))->mod;
  bool played = false;
  if (sound_time_ok(sm)) {
    SoundExcl ex(sm, snd_guard(runtime));
    played = sound_now(sm, cue, (size_t)n, x, y);
  }
  m3ApiReturn(played ? 1 : 0);
}
m3ApiRawFunction(wapi_sound_play) {
  m3ApiReturnType(int32_t);
  m3ApiGetArgMem(const char*, cue);
  m3ApiGetArg(int32_t, n);
  m3ApiGetArg(double, x);
  m3ApiGetArg(double, y);
  if (n < 0 || n > kCueMax) m3ApiTrap("hod.sound_play: the cue must be [A-Za-z0-9_], 1-63 characters");
  m3ApiCheckMem(cue, (size_t)n);
  if (!sound_name_ok(cue, (size_t)n, kCueMax)) m3ApiTrap("hod.sound_play: the cue must be [A-Za-z0-9_], 1-63 characters");
  if (!wm_pay(runtime, kGameCallCost)) m3ApiTrap(wm_pay_trap(runtime));
  uint64_t h = 0;
  {
    Mod& sm = *((WasmMod*)m3_GetUserData(runtime))->mod;
    if (sound_time_ok(sm)) {
      SoundExcl ex(sm, snd_guard(runtime));
      sound_now(sm, cue, (size_t)n, x, y, &h);
    }
  }
  m3ApiReturn(h ? wasm_handle(h) : 0);
}
m3ApiRawFunction(wapi_sound_everywhere) {
  m3ApiReturnType(int32_t);
  m3ApiGetArgMem(const char*, cue);
  m3ApiGetArg(int32_t, n);
  if (n < 0 || n > kCueMax) m3ApiTrap("hod.sound_everywhere: the cue must be [A-Za-z0-9_], 1-63 characters");
  m3ApiCheckMem(cue, (size_t)n);
  if (!sound_name_ok(cue, (size_t)n, kCueMax))
    m3ApiTrap("hod.sound_everywhere: the cue must be [A-Za-z0-9_], 1-63 characters");
  if (!wm_pay(runtime, kGameCallCost)) m3ApiTrap(wm_pay_trap(runtime));
  uint64_t h = 0;
  {
    Mod& sm = *((WasmMod*)m3_GetUserData(runtime))->mod;
    if (sound_time_ok(sm)) {
      SoundExcl ex(sm, snd_guard(runtime));
      sound_now(sm, cue, (size_t)n, 0, 0, &h, true);
    }
  }
  m3ApiReturn(h ? wasm_handle(h) : 0);
}
// A WASM sound handle: the live engine handle (0: stale or 0), or traps for a live handle of another kind
#define BH_WASM_SOUND(fn)                                                                    \
  m3ApiGetArg(int32_t, wh);                                                                  \
  uint64_t h = wh ? handle_of_wasm(wh) : 0;                                                  \
  if (h && handle_kind(h) != K_SOUND) m3ApiTrap(fn ": h must be a sound handle");            \
  if (!wm_pay(runtime, kGameCallCost)) m3ApiTrap(wm_pay_trap(runtime));                      \
  Mod& m = *((WasmMod*)m3_GetUserData(runtime))->mod
m3ApiRawFunction(wapi_stop_sound) {
  m3ApiReturnType(int32_t);
  BH_WASM_SOUND("hod.stop_sound");
  bool sent = false;
  if (h) {
    SoundExcl ex(m, snd_guard(runtime));
    sent = sound_stop_now(m, h);
  }
  m3ApiReturn(sent ? 1 : 0);
}
m3ApiRawFunction(wapi_sound_playing) {
  m3ApiReturnType(int32_t);
  BH_WASM_SOUND("hod.sound_playing");
  int r = 0;
  if (h) {
    SoundExcl ex(m, snd_guard(runtime));
    r = sound_playing_now(m, h);
  }
  m3ApiReturn(r);
}
#undef BH_WASM_SOUND

// ---- hod.music, hod.music_now, hod.stage (music zones)
static const int kMusicPerFrame = 4;
static int music_now_call(Mod& m, const char* cue, size_t n) {   // 1 / 0 / -1 as GameBridge::music
  uint32_t f = g_frame_no.load(std::memory_order_relaxed);
  if (m.music_frame != f) m.music_frame = f, m.music_n = 0;
  if (m.music_n >= kMusicPerFrame) return -1;
  char c[kCueMax + 1];
  memcpy(c, cue, n);
  c[n] = 0;
  int r = game_music(c);
  if (r > -2) m.music_n++;   // (a call made, whatever it answered)
  return r < 0 ? -1 : r;
}
static int api_music(lua_State* L) {
  size_t n = 0;
  const char* cue = luaL_checklstring(L, 1, &n);
  if (!sound_name_ok(cue, n, kCueMax)) return luaL_error(L, "hod.music: the cue must be [A-Za-z0-9_], 1-63 characters");
  lm_charge(L, kGameCallCost);
  int r = -1;   // (past this frame's sound time: nil, ask again later)
  if (sound_time_ok(*lm_of(L)->mod)) {
    SoundExcl ex(*lm_of(L)->mod, snd_guard(L));
    r = music_now_call(*lm_of(L)->mod, cue, n);
  }
  if (r < 0) lua_pushnil(L);
  else lua_pushboolean(L, r == 1);
  return 1;
}
static int api_music_now(lua_State* L) {
  lm_charge(L, kGetCost);
  char c[kCueMax + 1];
  if (game_music_now(c, sizeof c)) lua_pushstring(L, c);
  else lua_pushnil(L);
  return 1;
}
static int api_stage(lua_State* L) {
  lm_charge(L, kGetCost);
  char c[64];
  if (game_stage_name(c, sizeof c)) lua_pushstring(L, c);
  else lua_pushnil(L);
  return 1;
}
m3ApiRawFunction(wapi_music) {
  m3ApiReturnType(int32_t);
  m3ApiGetArgMem(const char*, cue);
  m3ApiGetArg(int32_t, n);
  if (n < 0 || n > kCueMax) m3ApiTrap("hod.music: the cue must be [A-Za-z0-9_], 1-63 characters");
  m3ApiCheckMem(cue, (size_t)n);
  if (!sound_name_ok(cue, (size_t)n, kCueMax)) m3ApiTrap("hod.music: the cue must be [A-Za-z0-9_], 1-63 characters");
  if (!wm_pay(runtime, kGameCallCost)) m3ApiTrap(wm_pay_trap(runtime));
  Mod& sm = *((WasmMod*)m3_GetUserData(runtime))->mod;
  int r = -1;   // (past this frame's sound time: -1, ask again later)
  if (sound_time_ok(sm)) {
    SoundExcl ex(sm, snd_guard(runtime));
    r = music_now_call(sm, cue, (size_t)n);
  }
  m3ApiReturn(r);
}
// (music_now / stage: the name's length; written into dst only when it fits cap)
#define BH_NAME_OUT(what, fn)                                         m3ApiReturnType(int32_t);                                           m3ApiGetArgMem(char*, dst);                                         m3ApiGetArg(int32_t, cap);                                          if (cap < 0) m3ApiTrap(what ": negative buffer length");            m3ApiCheckMem(dst, (size_t)cap);                                    if (!wm_pay(runtime, kGetCost)) m3ApiTrap(wm_pay_trap(runtime));    char c[64];                                                         if (!fn(c, sizeof c)) m3ApiReturn(0);                               size_t len = strlen(c);                                             if (len <= (size_t)cap) memcpy(dst, c, len);                        m3ApiReturn((int32_t)len)
m3ApiRawFunction(wapi_music_now) { BH_NAME_OUT("hod.music_now", game_music_now); }
m3ApiRawFunction(wapi_stage) { BH_NAME_OUT("hod.stage", game_stage_name); }
#undef BH_NAME_OUT

// ---- hod.voice_language (the voice-language mod, 2026-12-05): the language of voices by their name's tag
static const int kVoiceTagMax = 15;   // (a tag's characters; any number of tags)
struct VoiceTag {
  char tag[kVoiceTagMax + 1];
  int lang;   // 0 English, 1 Japanese, -1 the game's switch
  VoiceTag* next;
};
// The tags set, newest first. A row is never moved or freed once it is in the list (the hooks walk it with no lock).
static std::atomic<VoiceTag*> g_vtags{nullptr};
static std::atomic<int> g_nvtags{0};
static VoiceTag* voice_tag_row(const char* tag, size_t n) {
  for (VoiceTag* t = g_vtags.load(std::memory_order_acquire); t; t = t->next)
    if (!memcmp(t->tag, tag, n) && !t->tag[n]) return t;
  return nullptr;
}
static std::atomic<int> g_vlang_others{-1};   // ("*")
static std::atomic<bool> g_vlang_on{false};   // (any call made: the hooks look at names only then)
static std::atomic<int> g_vlang_gen{0};       // (bumped by every call: features.h behaviour_banks_keep re-picks the banks)
static bool voice_tag_ok(const char* s, size_t n) {
  if (n == 1 && s[0] == '*') return true;
  if (n < 1 || n > (size_t)kVoiceTagMax) return false;
  for (size_t i = 0; i < n; i++) {
    char c = s[i];
    if (!((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9'))) return false;
  }
  return true;
}
// (filled while the mods load, before any hook runs, as g_banks)
static bool voice_language_set(Mod& m, const char* tag, size_t n, int lang, const char** why) {
  if (!m.loading) return *why = "only while the mod loads", false;
  if (n == 1 && tag[0] == '*') {
    g_vlang_others.store(lang);
    g_vlang_on.store(true);
    g_vlang_gen.fetch_add(1);
    return true;
  }
  if (VoiceTag* t = voice_tag_row(tag, n)) {
    t->lang = lang;
    g_vlang_on.store(true);
    g_vlang_gen.fetch_add(1);
    return true;
  }
  VoiceTag* t = new VoiceTag{};
  memcpy(t->tag, tag, n);
  t->lang = lang;
  t->next = g_vtags.load();
  g_vtags.store(t, std::memory_order_release);
  g_nvtags.fetch_add(1);
  g_vlang_on.store(true);
  g_vlang_gen.fetch_add(1);
  return true;
}
// The language for a tag (n characters, not NUL-terminated): the tag's, else the tag without its last digit's (the
// player's number the game's voice play 82453960 puts there: "C131" is seat 13's "C13", "C1A2B3C471" the tag
// "C1A2B3C47"), else the tag without its trailing digits', else "*"'s; -1 the game's switch. player_digit false: the
// tag has no player's number after it (a bank's name, Character Select's seat): seat 131's "C131" is not seat 13's
static int voice_lang_of(const char* tag, size_t n, bool player_digit = true) {
  if (n > (size_t)kVoiceTagMax) return g_vlang_others.load();   // (no tag is that long)
  size_t d = n;
  while (d && tag[d - 1] >= '0' && tag[d - 1] <= '9') d--;
  const size_t tries[3] = {n, player_digit && d < n ? n - 1 : 0, d < n ? d : 0};
  for (size_t t : tries)
    if (const VoiceTag* row = t ? voice_tag_row(tag, t) : nullptr) return row->lang;
  return g_vlang_others.load();
}
// A voice name's tag: after "VX_" or "VXJ_" (pre 3 / 4) to the next '_', '.' or the end (n characters, at most 15);
// false when s isn't a voice name
static bool voice_name_tag(const char* s, int* pre, size_t* n) {
  if (s[0] != 'V' || s[1] != 'X') return false;
  int p = s[2] == '_' ? 3 : (s[2] == 'J' && s[3] == '_') ? 4 : 0;
  if (!p) return false;
  size_t i = 0;
  while (s[p + i] && s[p + i] != '_' && s[p + i] != '.' && i <= (size_t)kVoiceTagMax) i++;
  if (!i || i > (size_t)kVoiceTagMax) return false;
  *pre = p, *n = i;
  return true;
}
static const char* const kVoiceLangs[] = {"en", "ja", "game", nullptr};
static int api_voice_language(lua_State* L) {
  size_t n = 0;
  const char* tag = luaL_checklstring(L, 1, &n);
  if (!voice_tag_ok(tag, n))
    return luaL_error(L, "hod.voice_language: the tag must be [A-Za-z0-9], 1-15 characters, or \"*\"");
  int o = luaL_checkoption(L, 2, nullptr, kVoiceLangs);
  const char* why = nullptr;
  if (!voice_language_set(*lm_of(L)->mod, tag, n, o == 2 ? -1 : o, &why))
    return luaL_error(L, "hod.voice_language: %s", why);
  lua_pushboolean(L, 1);
  return 1;
}
#ifdef HOD_FORK_HOST
// hod.mod_characters() -> {{uuid = "...", voice = "C1A2B3C4D"}, ...} (OpenHoD only, T-recomp-fork-uuid-char-seatless
// T-10): the installed mod characters on a template image and the voice tag hod.voice_language takes for each
// (bh_charuuid.h g_mod_characters). An empty table when there are none. Lua only (the voice-language mod asks it).
static int api_mod_characters(lua_State* L) {
  // (however many there are; the list is Lua memory, so an error in a push leaks nothing)
  size_t n = bhfork::g_mod_characters ? bhfork::g_mod_characters(nullptr, 0) : 0;
  if (!n) return lua_newtable(L), 1;
  auto* list = (bhfork::ModCharacter*)lua_newuserdatauv(L, n * sizeof(bhfork::ModCharacter), 0);
  size_t have = bhfork::g_mod_characters(list, n);
  if (have < n) n = have;
  lua_createtable(L, (int)n, 0);
  for (size_t i = 0; i < n; i++) {
    lua_createtable(L, 0, 2);
    lua_pushstring(L, list[i].uuid);
    lua_setfield(L, -2, "uuid");
    lua_pushstring(L, list[i].voice);
    lua_setfield(L, -2, "voice");
    lua_rawseti(L, -2, (lua_Integer)(i + 1));
  }
  return 1;
}
#endif
m3ApiRawFunction(wapi_voice_language) {
  m3ApiReturnType(int32_t);
  m3ApiGetArgMem(const char*, tag);
  m3ApiGetArg(int32_t, n);
  m3ApiGetArg(int32_t, lang);
  if (n < 0 || n > kVoiceTagMax)
    m3ApiTrap("hod.voice_language: the tag must be [A-Za-z0-9], 1-15 characters, or \"*\"");
  m3ApiCheckMem(tag, (size_t)n);
  if (!voice_tag_ok(tag, (size_t)n))
    m3ApiTrap("hod.voice_language: the tag must be [A-Za-z0-9], 1-15 characters, or \"*\"");
  if (lang < -1 || lang > 1) m3ApiTrap("hod.voice_language: lang must be 0 (English), 1 (Japanese) or -1 (the game's)");
  const char* why = nullptr;
  m3ApiReturn(voice_language_set(*((WasmMod*)m3_GetUserData(runtime))->mod, tag, (size_t)n, lang, &why) ? 1 : 0);
}
