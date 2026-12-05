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
// WASM: sound_bank(xsb ptr, n, xwb ptr, n) -> i32 1 / 0 (only in hod_init; a bad path traps), sound(cue ptr, n, f64 x,
//   f64 y) -> i32 1 played, 0 not (a bad cue name traps).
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
// hod.sound's phase 2: the per-frame count, then the game's call
static bool sound_now(Mod& m, const char* cue, size_t n, double x, double y) {
  if (!std::isfinite(x) || !std::isfinite(y) || std::fabs(x) > 2e9 || std::fabs(y) > 2e9) return false;
  uint32_t f = g_frame_no.load(std::memory_order_relaxed);
  if (m.sound_frame != f) m.sound_frame = f, m.sound_n = 0;
  if (m.sound_n >= kSoundsPerFrame) return false;
  char c[kCueMax + 1];
  memcpy(c, cue, n);
  c[n] = 0;
  int r = game_sound(c, x, y);
  if (r >= 0) m.sound_n++;   // (a call made, played or not)
  return r == 1;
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
  lua_pushboolean(L, sound_now(*lm_of(L)->mod, cue, n, x, y));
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
  m3ApiReturn(sound_now(*((WasmMod*)m3_GetUserData(runtime))->mod, cue, (size_t)n, x, y) ? 1 : 0);
}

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
  int r = music_now_call(*lm_of(L)->mod, cue, n);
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
  m3ApiReturn(music_now_call(*((WasmMod*)m3_GetUserData(runtime))->mod, cue, (size_t)n));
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
