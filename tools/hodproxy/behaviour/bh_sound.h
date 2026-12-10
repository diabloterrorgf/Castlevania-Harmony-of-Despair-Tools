// bh_sound.h: sound cues and sound banks (SHIELD_ROD_BEHAVIOUR_PLAN.md part C), included by bh_api.h inside namespace
// bh after bh_bytes.h. Lua:
//   hod.sound_bank(xsb, xwb) -> true: a sound bank the proxy queues with every stage (the game's bank queue, as
//     shieldrod.h's ensure_sounds: once per audio queue, from the players' updates). Game paths
//     "data/sound/<name>.xsb" and "data/sound/<name>.xwb" (<name> [A-Za-z0-9_], 1-40 characters; e.g. files the Mod
//     Loader serves). Only while the mod loads; at most 4 per mod, 16 in all (two mods naming one bank share it).
//     Where: a game file (the game's or one the Mod Loader serves) from D:, else from the one HoD package that holds
//     both files (a mod's own package, "package:data/sound/"), from its mount "DLCnn:" (2026-12-05; features.h
//     behaviour_bank_where / behaviour_banks_keep, bh_soundfind.h); a bank that doesn't load is logged once.
//   hod.sound(cue, x, y) -> bool: the game plays cue (a loaded bank's cue name, [A-Za-z0-9_], 1-63 characters) at
//     world (x, y) now (82239218); true only when a loaded bank has the cue (the game's own lookup, after its language
//     swaps: features.h behaviour_cue_known). false: no loaded bank has it (then it isn't played at all), the check
//     couldn't be made (the game's loader busy: played, answered false), outside a hook that runs game code on this
//     worker, or past 16 cues this frame for the mod.
//     Its second result (v0.45): a sound handle (kind K_SOUND) whenever the game played the cue (also when the first
//     result is false because the bank check couldn't be made), else nil; at most 32 live per mod (past them the cue
//     still plays, with no handle; ended cues are reclaimed first). A handle belongs to the mod that played it and to
//     this stage (a new stage, or the end of one, makes it stale); nothing is sent online (each machine plays its own).
//   hod.stop_sound(h) -> bool: the game's stop by handle (82591AB8(h, 0): at once, no fade) on this machine. true: the
//     stop was sent (h is spent); false: h is stale, already stopped or ended, another mod's, or no game call is
//     possible now (as hod.sound). A non-sound argument raises.
//   hod.sound_playing(h) -> bool or nil: the game still plays the cue (82591BF0, generation-checked); false also for a
//     stale or another mod's handle (an ended cue's handle is spent); nil: no game call now.
//   A mod that fails closed (or is reloaded) has its live cues stopped at the next player update (sound_stops_drain).
// WASM: sound_bank(xsb ptr, n, xwb ptr, n) -> i32 1 / 0 (only in hod_init; a bad path traps), sound(cue ptr, n, f64 x,
//   f64 y) -> i32 1 played, 0 not (a bad cue name traps); sound_play(cue ptr, n, f64 x, f64 y) -> i32 a sound handle,
//   0 none (as hod.sound's second result); stop_sound(h) -> i32 1 sent / 0 not; sound_playing(h) -> i32 1 / 0, -1 no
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
//     game's switch, as without the call). Only while the mod loads; 64 tags in all (a later call for a tag replaces
//     an earlier one, also another mod's). The proxy's hooks (features.h, "voice language"): the bank queue by path
//     825912B8 and by id 825910F0 run with the game's voice word set to the tag's language for that call only, and the
//     play by name 82591818 swaps "VX_" / "VXJ_" in the cue's name (as the game's own 825919B0 does by its switch);
//     a language whose twin isn't there is silent, as with the game's own setting.
// WASM: voice_language(tag ptr, n, i32 lang: 0 English, 1 Japanese, -1 the game's) -> i32 1 set, 0 not (not while
//   the mod loads, or 64 tags already); a bad tag or lang traps.
#pragma once
// (included by bh_api.h inside namespace bh)

static const int kMaxBanks = 16, kMaxModBanks = 4, kSoundsPerFrame = 16, kCueMax = 63;
struct SoundBank {
  char xsb[64], xwb[64];   // the game's paths: "D:\data\sound\<name>.xsb" (the bank queue adds no drive; a bank in a
                           // package is queued from its mount instead: features.h behaviour_banks_keep)
};
static SoundBank g_banks[kMaxBanks];
static std::atomic<int> g_nbanks{0};   // (filled while the mods load, before any hook runs; read by features.h)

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
// Registers a bank for mod m (load only). why: the refusal. count false (a host character's select_voice, one of the
// mod's own asset banks): not one of the mod's 4 hod.sound_bank calls
static bool sound_bank_add(Mod& m, const char* xsb, size_t xn, const char* xwb, size_t wn, const char** why,
                           bool count = true) {
  SoundBank nb;
  if (!bank_path(xsb, xn, "xsb", nb.xsb) || !bank_path(xwb, wn, "xwb", nb.xwb))
    return *why = "the paths must be data/sound/<name>.xsb and data/sound/<name>.xwb ([A-Za-z0-9_], 1-40)", false;
  if (!m.loading) return *why = "only while the mod loads", false;
  if (count && m.nbanks >= kMaxModBanks) return *why = "at most 4 banks per mod", false;
  int n = g_nbanks.load();
  for (int i = 0; i < n; i++)
    if (!strcmp(g_banks[i].xsb, nb.xsb) && !strcmp(g_banks[i].xwb, nb.xwb)) return m.nbanks += count, true;
  if (n >= kMaxBanks) return *why = "16 banks in all are already asked for", false;
  g_banks[n] = nb;
  g_nbanks.store(n + 1);
  m.nbanks += count;
  return true;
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
// A handle for the cue gh m just played, or 0 (the 32 taken even after reclaiming ended cues: logged once a start)
static uint64_t sound_handle_new(Mod& m, uint32_t gh) {
  if (gh == 0xFFFFFFFFu) return 0;
  sound_find(m, 0);   // (stale and other stages' entries out)
  if (m.nsounds >= kMaxModSounds)   // (at the cap: every ended cue reclaimed at once, so the next plays ask nothing)
    for (int i = m.nsounds - 1; i >= 0; i--)
      if (game_sound_alive(m.sounds[i].gh) == 0) sound_drop(m, i);
  if (m.nsounds >= kMaxModSounds) {
    if (!m.sounds_cap_said) m.sounds_cap_said = true, mod_log(m, "hod.sound: 32 live sound handles: the cue plays without one");
    return 0;
  }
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
// the mod's lock) and stopped at the next player update, which may call the game (sound_stops_drain)
static const int kSoundStopQueue = 128;
static SRWLOCK g_snd_stop_lk = SRWLOCK_INIT;
static uint32_t g_snd_stop[kSoundStopQueue], g_snd_stop_gen[kSoundStopQueue];
static int g_snd_stop_n;
static std::atomic<bool> g_snd_stop_any{false};
static int sound_stops_queue(Mod& m) {
  uint32_t gen = g_stage_gen.load(std::memory_order_relaxed);
  int n = 0;
  AcquireSRWLockExclusive(&g_snd_stop_lk);
  for (int i = 0; i < m.nsounds; i++) {
    HandleSlot hs;
    if (m.sounds[i].gen != gen || !handle_get(g_handles, m.sounds[i].h, K_SOUND, &hs) || g_snd_stop_n >= kSoundStopQueue)
      continue;
    g_snd_stop[g_snd_stop_n] = m.sounds[i].gh, g_snd_stop_gen[g_snd_stop_n++] = gen, n++;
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
  uint32_t gh[kSoundStopQueue], gen[kSoundStopQueue];
  AcquireSRWLockExclusive(&g_snd_stop_lk);
  int n = g_snd_stop_n;
  memcpy(gh, g_snd_stop, sizeof(uint32_t) * n);
  memcpy(gen, g_snd_stop_gen, sizeof(uint32_t) * n);
  g_snd_stop_n = 0;
  g_snd_stop_any.store(false);
  ReleaseSRWLockExclusive(&g_snd_stop_lk);
  uint32_t now = g_stage_gen.load(std::memory_order_relaxed);
  for (int i = 0; i < n; i++)
    if (gen[i] == now) game_stop_sound(gh[i]);
}

// hod.sound's phase 2: the per-frame count, then the game's call (*h: the new sound handle, 0 none)
static bool sound_now(Mod& m, const char* cue, size_t n, double x, double y, uint64_t* h = nullptr) {
  if (h) *h = 0;
  if (!std::isfinite(x) || !std::isfinite(y) || std::fabs(x) > 2e9 || std::fabs(y) > 2e9) return false;
  uint32_t f = g_frame_no.load(std::memory_order_relaxed);
  if (m.sound_frame != f) m.sound_frame = f, m.sound_n = 0;
  if (m.sound_n >= kSoundsPerFrame) return false;
  char c[kCueMax + 1];
  memcpy(c, cue, n);
  c[n] = 0;
  uint32_t gh = 0xFFFFFFFFu;
  int r = game_sound(c, x, y, &gh);
  if (r >= 0) m.sound_n++;   // (a call made, played or not)
  if (h && r >= 0) *h = sound_handle_new(m, gh);
  return r == 1;
}

// The game's sound calls from a script (hod.sound, hod.stop_sound, hod.sound_playing, hod.music): their time is the
// game's (the cue lookup in every loaded bank under the sound loader's mutex, then the game's play), not the script's,
// so it is excluded from the CPU time guard as lock waits are (bh_timeguard.h: CPU and wall time). Gunner feedback
// 2026-12-06: a cue start from a mod's own bank cost about 10 ms of the 20 ms, and two in one after_update stopped the
// handler every time. The per-frame caps (16 cues, 4 music calls a mod) still bound them; the instruction cost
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
static const int kMaxVoiceTags = 64, kVoiceTagMax = 15;
struct VoiceTag {
  char tag[kVoiceTagMax + 1];
  int lang;   // 0 English, 1 Japanese, -1 the game's switch
};
static VoiceTag g_vtags[kMaxVoiceTags];
static std::atomic<int> g_nvtags{0};
static std::atomic<int> g_vlang_others{-1};   // ("*")
static std::atomic<bool> g_vlang_on{false};   // (any call made: the hooks look at names only then)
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
    return true;
  }
  int k = g_nvtags.load();
  for (int i = 0; i < k; i++)
    if (strlen(g_vtags[i].tag) == n && !memcmp(g_vtags[i].tag, tag, n)) {
      g_vtags[i].lang = lang;
      g_vlang_on.store(true);
      return true;
    }
  if (k >= kMaxVoiceTags) return *why = "64 tags in all are already set", false;
  memcpy(g_vtags[k].tag, tag, n);
  g_vtags[k].tag[n] = 0;
  g_vtags[k].lang = lang;
  g_nvtags.store(k + 1);
  g_vlang_on.store(true);
  return true;
}
// The language for a tag (n characters, not NUL-terminated): the tag's, else the tag without its trailing digits',
// else "*"'s; -1 the game's switch
static int voice_lang_of(const char* tag, size_t n) {
  int k = g_nvtags.load();
  for (int pass = 0; pass < 2 && n; pass++) {
    for (int i = 0; i < k; i++)
      if (strlen(g_vtags[i].tag) == n && !memcmp(g_vtags[i].tag, tag, n)) return g_vtags[i].lang;
    size_t d = n;
    while (d && tag[d - 1] >= '0' && tag[d - 1] <= '9') d--;
    if (d == n || !d) break;
    n = d;
  }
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
