// bh_loader.h: loads the behaviour mods of this start (spec §1, step 2 of "Next").
//
// The Mod Loader's Start sets HOD_BEHAVIOUR to the mods on for this start (comma-separated mod ids, load order; the
// word "boot-check" alone runs only the engine's self-check) and writes each mod's files into
// HOD_FEATURE_DATA\behaviour\<mod id>\:
//   behaviour.txt   the manifest, ASCII lines ("#" comments, blank lines ignored, CRLF or LF):
//                     api <n>            first line: the API version the mod was made for (newer than the engine's:
//                                        refused, "update the tools")
//                     lua <script id>    one line per script, in the block's order (1-16 scripts)
//                     wasm <script id>
//                     nocompile <id>     the wasm script above stays on wasm3 (the manifest's "compile": "never";
//                                        WASM_LOADTIME_COMPILE.md §13): never the compiled tier, whatever the cache holds
//                     pure <id> <script> <kind> <default> <export>   a pure function (0-8; bh_pure.h,
//                                        WASM_LOADTIME_COMPILE.md §14): export <export> of the wasm script above, of
//                                        engine kind <kind>; <default> "native" or a number: the answer on a failure
//                     data <name>        one line per data file (0-32), read with hod.data(name)
//                     bin <name>         one line per binary file (0-8), read with hod.bytes(name) (bh_bytes.h)
//                     debug 1            debug mode on (the Mod Loader's per-mod switch, v0.20 A; `debug 0` or no
//                                        line: off)
//                     uuid <32 hex>      the mod's store key (mod save data, v0.22 A; bh_store.h); without it the
//                                        store is "off"
//                     store_from <32 hex>  0-4 other mods' stores to start from (v0.22 G; never its own, each once)
//                     debug_store 1      the test store (only with debug 1; otherwise ignored)
//                     mod_version <n>    the .hodmod version, 1-1000000, once (v0.24: the store's version guard)
//                     motion <template> <action> <anim>   0-16: word 0 of a base-game character's motion table entry
//                                        <action> (0-1023) becomes .opd animation <anim> (0-65535) in every player's
//                                        own copy (bh_basemotions.h; spec "Base-module motions"); <template> a
//                                        character host template's name; each (template, action) once across mods
//   <script id>.lua  UTF-8 text, at most 1 MB (loaded as text only)
//   <script id>.wasm at most 4 MB, through the pre-validator (bh_wasmcheck.h) and wasm3
//   <name>.json      JSON (bh_data.h: strict, depth ≤32), at most 4 MB for all of the mod's data files
//   <name>.bin       bytes, at most 32 MB for all of the mod's binary files (outside the 16 MB: read-only)
// Mod and script ids and data names follow the .hodmod rule ^[a-z0-9][a-z0-9-]{0,39}$, so file names need no other checks (no
// separators, dots or device names can appear).
// The data files are parsed first (before any script runs, so scripts may read them at load). A mod's Lua scripts
// share one Lua state (spec v0.10) and load next, in order (the first is the entry script; the
// others load there or at its require); then each WASM module loads in order and its exported hod_init runs metered
// at the load budget (§8.3). Any failure turns that mod off for the start (logged); the other mods still load.
#pragma once
#include <windows.h>
#include "../charhost_tmpl.h"
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <memory>
#include "bh_mod.h"
#include "bh_lua.h"
#include "bh_wasm.h"
#include "bh_api.h"
#include "bh_pure.h"
#include "bh_basemotions.h"

namespace bh {

static const int kMaxMods = 64;
static int g_seat_mod[kMaxHostChars] = {-1, -1, -1, -1};
static const int kFirstBenchId = 17, kLastBenchId = 31;   // (the roster's bench ids: a character line may name one)
// host characters' load steps (bh_character.h)
static bool char_line_init(HostChar& c, char* why, size_t whyn);
static bool char_config(Mod& m, char* why, size_t whyn);
static void menu_palette_drop(const Mod* mod);   // (bh_menupal.h)
static bool char_check_declared(Mod& m, char* why, size_t whyn);   // the mod index of each host seat 12-15 (-1: none)
static const int kMaxScripts = 16;                 // per mod (spec §1)
static const size_t kLuaMaxBytes = 1u << 20;       // a .lua file (spec §1)
static const size_t kManifestMaxBytes = 4096;

// The scripts and JSON data of a Debug mod's last version that loaded (spec v0.70: a reload that fails while the new
// version starts loads this one again; bh_reload.h). Binary files and .wasm.map files are not kept.
struct SrcFile {
  char name[48];
  char ext[8];
  uint8_t* bytes;
  uint32_t len;
};
struct SrcSnap {
  int n, cap;
  bool broken;   // (a copy could not be made: never committed)
  SrcFile* f;
};
static void src_free(SrcSnap* s) {
  if (!s) return;
  for (int i = 0; i < s->n; i++) free(s->f[i].bytes);
  free(s->f);
  free(s);
}
static void src_add(SrcSnap* s, const char* name, const char* ext, const uint8_t* b, size_t len) {
  if (!s || s->broken) return;
  if (s->n == s->cap) {
    int cap = s->cap ? s->cap * 2 : 8;
    SrcFile* f = (SrcFile*)realloc(s->f, sizeof(SrcFile) * (size_t)cap);
    if (!f) return void(s->broken = true);
    s->f = f, s->cap = cap;
  }
  uint8_t* c = (uint8_t*)malloc(len ? len : 1);
  if (!c) return void(s->broken = true);
  memcpy(c, b, len);
  SrcFile& e = s->f[s->n++];
  snprintf(e.name, sizeof e.name, "%s", name);
  snprintf(e.ext, sizeof e.ext, "%s", ext);
  e.bytes = c;
  e.len = (uint32_t)len;
}
static const SrcFile* src_find(const SrcSnap* s, const char* name, const char* ext) {
  for (int i = 0; s && i < s->n; i++)
    if (!strcmp(s->f[i].name, name) && !strcmp(s->f[i].ext, ext)) return &s->f[i];
  return nullptr;
}

struct LoadedMod {
  Mod mod;
  LuaMod* lua;                    // null when the mod has no Lua scripts (or failed)
  int nwasm;
  WasmMod* wasm[kMaxScripts];
  uint8_t* wasm_bytes[kMaxScripts];   // kept for the module's life (wasm3 reads the parsed bytes later)
  char wasm_id[kMaxScripts][41];
  uint32_t wasm_len[kMaxScripts];
  PureSet* pure;                  // its pure functions (bh_pure.h; null: none)
  // reload without restarting the game (bh_reload.h, spec v0.20 F / v0.21 F)
  char* manifest;                 // the start's behaviour.txt bytes (malloc'd; a reload needs them unchanged)
  uint32_t manifest_len;
  bool declared;                  // its manifest's declarations were all made (rows, seats, enemies, motions)
  bool motions_dropped;           // it failed at the start after its motion lines: load_refuse dropped them
  uint32_t reload_seq;            // the last request number read for it in reload.txt (0: none yet)
  uint8_t reload_want;            // 0 none, 1 at the next stage start, 2 now (bh_reload.h RW_*)
  uint32_t reloads;               // reloads done this start
  // the last good version (spec v0.70; Debug mods only): kept at the start and after each reload that worked
  SrcSnap* src_good;              // its scripts and JSON data (null: none yet)
  SrcSnap* src_next;              // the copy the load in progress makes (src_commit keeps or drops it)
  const SrcSnap* src_from;        // set by a rollback: load_runtimes reads these instead of the folder
};

static LoadedMod* g_mods[kMaxMods];
static int g_nmods;
static wchar_t g_feature_dir[MAX_PATH];   // HOD_FEATURE_DATA without a trailing separator ("" none; bh_reload.h)
static int g_load_api = 1;                // the engine API the mods loaded under (bh_reload.h)
static int g_start_nsprites;              // the sprite table's size after the start's loads (bh_reload.h: the proxy
                                          //  sizes its art once, at boot)

// .hodmod id rule: ^[a-z0-9][a-z0-9-]{0,39}$
static bool id_ok(const char* s, size_t n) {
  if (n < 1 || n > 40) return false;
  for (size_t i = 0; i < n; i++) {
    char c = s[i];
    bool alnum = (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9');
    if (!alnum && !(i > 0 && c == '-')) return false;
  }
  return true;
}

enum ReadResult { READ_OK = 0, READ_MISSING, READ_TOO_BIG, READ_FAILED };

// Reads a whole file of at most cap bytes into a malloc'd buffer (one spare byte, 0)
static ReadResult read_file(const wchar_t* path, size_t cap, uint8_t** out, size_t* out_len) {
  *out = nullptr;
  *out_len = 0;
  HANDLE h = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
  if (h == INVALID_HANDLE_VALUE) {
    DWORD e = GetLastError();
    return e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND ? READ_MISSING : READ_FAILED;
  }
  LARGE_INTEGER sz;
  ReadResult r = READ_OK;
  uint8_t* buf = nullptr;
  if (!GetFileSizeEx(h, &sz) || sz.QuadPart < 0) r = READ_FAILED;
  else if ((uint64_t)sz.QuadPart > cap) r = READ_TOO_BIG;
  else if (!(buf = (uint8_t*)malloc((size_t)sz.QuadPart + 1))) r = READ_FAILED;
  size_t got = 0;
  while (r == READ_OK && got < (size_t)sz.QuadPart) {
    DWORD want = (DWORD)((size_t)sz.QuadPart - got), n = 0;
    if (!ReadFile(h, buf + got, want, &n, nullptr) || n == 0) r = READ_FAILED;
    got += n;
  }
  CloseHandle(h);
  if (r != READ_OK) {
    free(buf);
    return r;
  }
  buf[got] = 0;
  *out = buf;
  *out_len = got;
  return READ_OK;
}

// A load's read of one of the mod's scripts or data files (spec v0.70): from the last good copy during a rollback,
// else from the folder; a Debug mod's load keeps a copy of what it read (lm->src_next)
static ReadResult src_read(LoadedMod* lm, const wchar_t* path, const char* name, const char* ext, size_t cap,
                           uint8_t** out, size_t* out_len) {
  if (lm->src_from) {
    *out = nullptr;
    *out_len = 0;
    const SrcFile* f = src_find(lm->src_from, name, ext);
    if (!f) return READ_MISSING;
    if (f->len > cap) return READ_TOO_BIG;
    uint8_t* b = (uint8_t*)malloc((size_t)f->len + 1);
    if (!b) return READ_FAILED;
    memcpy(b, f->bytes, f->len);
    b[f->len] = 0;
    *out = b;
    *out_len = f->len;
    return READ_OK;
  }
  ReadResult r = read_file(path, cap, out, out_len);
  if (r == READ_OK && lm->src_next) src_add(lm->src_next, name, ext, *out, *out_len);
  return r;
}
// The load is over (ok: the mod's version runs): a Debug mod's new copy becomes the last good one, or goes
static void src_commit(LoadedMod* lm, bool ok) {
  SrcSnap* s = lm->src_next;
  lm->src_next = nullptr;
  if (!s) return;
  if (ok && !s->broken) {
    src_free(lm->src_good);
    lm->src_good = s;
  } else {
    src_free(s);
  }
}

// The Lua source names word w (a plain search: a mention in a comment counts too, which only installs a hook)
static bool lua_names(const uint8_t* s, size_t n, const char* w) {
  size_t k = strlen(w);
  for (size_t j = 0; j + k <= n; j++)
    if (!memcmp(s + j, w, k)) return true;
  return false;
}

static const char* read_text(ReadResult r) {
  return r == READ_MISSING ? "missing" : r == READ_TOO_BIG ? "too big" : "could not be read";
}

enum ScriptKind { SK_LUA, SK_WASM };
struct ManifestScript {
  ScriptKind kind;
  bool nocompile;   // (wasm: a nocompile line names it, so it never runs on the compiled tier)
  char id[41];
};
struct Manifest {
  int api;
  int n;
  ManifestScript s[kMaxScripts];
  int ndata;
  char data[kMaxDataFiles][41];
  int nbin;
  char bin[kMaxBinFiles][41];
  int debug;   // -1 no line, 0, 1
  int nrows;   // added rows (pre-claimed at load: refuse, or native)
  struct {
    int32_t kind, index;
    bool native;
  } rows[kMaxRows];
  int nitems;   // added item rows of no cast kind (item <type> <index>: consumables; item_use / pickup refuse them
                // unless a registration of the mod answers, ITEM_EVENTS_RE.md §5.4)
  struct {
    int32_t type, index;
  } items[kMaxRows];
  int nenemies;   // enemy|shot <id> <slot hex> beside|instead (bh_enemies.h), + option <id> <name> [value] and
                  // preload <enemy id> <category> <shot id> lines
  EnemyDecl enemies[kMaxEnemiesPerMod];   // (mod: unset until the mod is declared)
  char uuid[33];                          // store lines (v0.22 A): "" without a uuid line
  char from[kStoreMaxFrom][33];
  int nfrom;
  int debug_store;                        // -1 no line, 0, 1
  int32_t mod_version;                    // mod_version <n> (v0.24: the .hodmod version, 1-1,000,000); -1 no line
  int nchars;                             // character <name> <seat 12-15> <template> (v0.23 B): its host characters
  struct {
    char name[41], tmpl[17];
    int seat;
  } chars[kMaxHostChars];
  int npure;                              // pure <id> <script> <kind> <default> <export> (§14)
  PureDecl pure[kMaxPure];
  int nmotions;                           // motion <template> <action> <anim> (bh_basemotions.h)
  struct {
    char tmpl[17];
    int32_t action;
    uint32_t anim;
  } motions[kMaxMotionLines];
};

// A pure line's value: <id> <script> <kind> <default> <export>, single spaces or tabs between
static bool manifest_pure(const char* val, size_t vn, const Manifest* m, PureDecl* d, const char** why) {
  const char* tok[5];
  size_t tn[5];
  size_t p = 0;
  for (int t = 0; t < 5; t++) {
    while (p < vn && (val[p] == ' ' || val[p] == '\t')) p++;
    tok[t] = val + p;
    while (p < vn && val[p] != ' ' && val[p] != '\t') p++;
    tn[t] = (size_t)(val + p - tok[t]);
    if (!tn[t]) return *why = "pure: five words: <id> <script> <kind> <default> <export>", false;
  }
  while (p < vn && (val[p] == ' ' || val[p] == '\t')) p++;
  if (p != vn) return *why = "pure: five words: <id> <script> <kind> <default> <export>", false;
  memset(d, 0, sizeof *d);
  if (!id_ok(tok[0], tn[0])) return *why = "pure: a bad id", false;
  for (int i = 0; i < m->npure; i++)
    if (strlen(m->pure[i].id) == tn[0] && !memcmp(m->pure[i].id, tok[0], tn[0])) return *why = "pure: id used twice", false;
  memcpy(d->id, tok[0], tn[0]);
  int s = 0;
  while (s < m->n && !(strlen(m->s[s].id) == tn[1] && !memcmp(m->s[s].id, tok[1], tn[1]))) s++;
  if (!id_ok(tok[1], tn[1]) || s == m->n || m->s[s].kind != SK_WASM) return *why = "pure: no wasm line above names its script", false;
  memcpy(d->script, tok[1], tn[1]);
  char kn[24];
  if (tn[2] >= sizeof kn) return *why = "pure: an unknown kind", false;
  memcpy(kn, tok[2], tn[2]), kn[tn[2]] = 0;
  if (!(d->kind = pure_kind(kn))) return *why = "pure: an unknown kind", false;
  if (tn[3] == 6 && !memcmp(tok[3], "native", 6)) {
    d->native = true;
  } else {
    char num[32], *e = nullptr;
    if (tn[3] >= sizeof num) return *why = "pure: the default is \"native\" or a number", false;
    memcpy(num, tok[3], tn[3]), num[tn[3]] = 0;
    d->def = strtod(num, &e);
    if (e != num + tn[3] || !(d->def == d->def) || d->def < d->kind->lo || d->def > d->kind->hi)
      return *why = "pure: the default is \"native\" or a number in its kind's range", false;
  }
  bool ok = tn[4] <= 64 && (isalpha((unsigned char)tok[4][0]) || tok[4][0] == '_');
  for (size_t i = 1; ok && i < tn[4]; i++) ok = isalnum((unsigned char)tok[4][i]) || tok[4][i] == '_';
  if (!ok) return *why = "pure: a bad export name", false;
  memcpy(d->exp, tok[4], tn[4]);
  return true;
}

// Parses behaviour.txt (text: NUL-terminated, len bytes). why: the refusal, for the log.
static bool manifest_parse(const char* text, size_t len, int engine_api, Manifest* m, char* why, size_t whyn) {
  memset(m, 0, sizeof *m);
  m->debug = -1;
  m->debug_store = -1;
  m->mod_version = -1;
  bool have_api = false;
  int line_no = 0;
  for (size_t p = 0; p < len;) {
    size_t e = p;
    while (e < len && text[e] != '\n') e++;
    size_t q = e;
    if (q > p && text[q - 1] == '\r') q--;
    line_no++;
    const char* ln = text + p;
    size_t n = q - p;
    p = e < len ? e + 1 : e;
    while (n && (*ln == ' ' || *ln == '\t')) ln++, n--;
    while (n && (ln[n - 1] == ' ' || ln[n - 1] == '\t')) n--;
    if (!n || *ln == '#') continue;
    for (size_t i = 0; i < n; i++)
      if ((unsigned char)ln[i] < 0x20 && ln[i] != '\t') {
        snprintf(why, whyn, "behaviour.txt line %d: a control character", line_no);
        return false;
      }
    size_t k = 0;
    while (k < n && ln[k] != ' ' && ln[k] != '\t') k++;
    size_t v = k;
    while (v < n && (ln[v] == ' ' || ln[v] == '\t')) v++;
    const char* val = ln + v;
    size_t vn = n - v;
    if (!have_api) {
      if (k != 3 || memcmp(ln, "api", 3)) {
        snprintf(why, whyn, "behaviour.txt: the first line must be \"api <n>\"");
        return false;
      }
      int api = 0;
      size_t i = 0;
      for (; i < vn && val[i] >= '0' && val[i] <= '9' && api < 100000; i++) api = api * 10 + (val[i] - '0');
      if (!vn || i != vn || api < 1) {
        snprintf(why, whyn, "behaviour.txt: bad API version");
        return false;
      }
      if (api > engine_api) {
        snprintf(why, whyn, "made for behaviour API %d, this proxy has %d: update the tools", api, engine_api);
        return false;
      }
      m->api = api;
      have_api = true;
      continue;
    }
    if (k == 5 && !memcmp(ln, "debug", 5)) {
      if (vn != 1 || (val[0] != '0' && val[0] != '1')) {
        snprintf(why, whyn, "behaviour.txt line %d: debug is 0 or 1", line_no);
        return false;
      }
      if (m->debug >= 0) {
        snprintf(why, whyn, "behaviour.txt line %d: debug given twice", line_no);
        return false;
      }
      m->debug = val[0] - '0';
      continue;
    }
    if ((k == 4 && !memcmp(ln, "uuid", 4)) || (k == 10 && !memcmp(ln, "store_from", 10))) {   // (v0.22 A, G)
      bool own = k == 4;
      if (!store_hex32_ok(val, vn)) {
        snprintf(why, whyn, "behaviour.txt line %d: %s <32 lower-case hex digits>", line_no, own ? "uuid" : "store_from");
        return false;
      }
      if (own && m->uuid[0]) {
        snprintf(why, whyn, "behaviour.txt line %d: uuid given twice", line_no);
        return false;
      }
      if (!own) {
        if (m->nfrom >= kStoreMaxFrom) {
          snprintf(why, whyn, "behaviour.txt: more than %d store_from lines", kStoreMaxFrom);
          return false;
        }
        for (int i = 0; i < m->nfrom; i++)
          if (!memcmp(m->from[i], val, 32)) {
            snprintf(why, whyn, "behaviour.txt line %d: store_from listed twice", line_no);
            return false;
          }
      }
      char* to = own ? m->uuid : m->from[m->nfrom++];
      memcpy(to, val, 32);
      to[32] = 0;
      continue;
    }
    if (k == 11 && !memcmp(ln, "mod_version", 11)) {   // (v0.24: the store version guard's R)
      int32_t mv = 0;
      size_t i = 0;
      for (; i < vn && val[i] >= '0' && val[i] <= '9' && mv <= kStoreModVersionMax; i++) mv = mv * 10 + (val[i] - '0');
      if (!vn || i != vn || val[0] == '0' || mv < 1 || mv > kStoreModVersionMax) {
        snprintf(why, whyn, "behaviour.txt line %d: mod_version is 1-1000000", line_no);
        return false;
      }
      if (m->mod_version >= 0) {
        snprintf(why, whyn, "behaviour.txt line %d: mod_version given twice", line_no);
        return false;
      }
      m->mod_version = mv;
      continue;
    }
    if (k == 11 && !memcmp(ln, "debug_store", 11)) {
      if (vn != 1 || (val[0] != '0' && val[0] != '1')) {
        snprintf(why, whyn, "behaviour.txt line %d: debug_store is 0 or 1", line_no);
        return false;
      }
      if (m->debug_store >= 0) {
        snprintf(why, whyn, "behaviour.txt line %d: debug_store given twice", line_no);
        return false;
      }
      m->debug_store = val[0] - '0';
      continue;
    }
    if (k == 4 && !memcmp(ln, "data", 4)) {
      if (!id_ok(val, vn)) {
        snprintf(why, whyn, "behaviour.txt line %d: bad data name", line_no);
        return false;
      }
      if (m->ndata >= kMaxDataFiles) {
        snprintf(why, whyn, "behaviour.txt: more than %d data files", kMaxDataFiles);
        return false;
      }
      for (int i = 0; i < m->ndata; i++)
        if (strlen(m->data[i]) == vn && !memcmp(m->data[i], val, vn)) {
          snprintf(why, whyn, "behaviour.txt line %d: data name used twice", line_no);
          return false;
        }
      memcpy(m->data[m->ndata], val, vn);
      m->data[m->ndata][vn] = 0;
      m->ndata++;
      continue;
    }
    if (k == 9 && !memcmp(ln, "nocompile", 9)) {   // nocompile <wasm script id above>
      int i = 0;
      while (i < m->n && !(strlen(m->s[i].id) == vn && !memcmp(m->s[i].id, val, vn))) i++;
      if (!id_ok(val, vn) || i == m->n || m->s[i].kind != SK_WASM) {
        snprintf(why, whyn, "behaviour.txt line %d: nocompile: no wasm line above names it", line_no);
        return false;
      }
      m->s[i].nocompile = true;
      continue;
    }
    if (k == 4 && !memcmp(ln, "pure", 4)) {   // pure <id> <script> <kind> <default> <export> (§14)
      const char* e = nullptr;
      if (m->npure >= kMaxPure) {
        snprintf(why, whyn, "behaviour.txt: more than %d pure lines", kMaxPure);
        return false;
      }
      if (!manifest_pure(val, vn, m, &m->pure[m->npure], &e)) {
        snprintf(why, whyn, "behaviour.txt line %d: %s", line_no, e);
        return false;
      }
      m->npure++;
      continue;
    }
    if (k == 3 && !memcmp(ln, "bin", 3)) {
      if (!id_ok(val, vn)) {
        snprintf(why, whyn, "behaviour.txt line %d: bad bin name", line_no);
        return false;
      }
      if (m->nbin >= kMaxBinFiles) {
        snprintf(why, whyn, "behaviour.txt: more than %d bin files", kMaxBinFiles);
        return false;
      }
      for (int i = 0; i < m->nbin; i++)
        if (strlen(m->bin[i]) == vn && !memcmp(m->bin[i], val, vn)) {
          snprintf(why, whyn, "behaviour.txt line %d: bin name used twice", line_no);
          return false;
        }
      memcpy(m->bin[m->nbin], val, vn);
      m->bin[m->nbin][vn] = 0;
      m->nbin++;
      continue;
    }
    if (k == 3 && !memcmp(ln, "row", 3)) {   // row <kind 1-11> <index 0-65535> [native]
      long kd = -1, ix = -1;
      char tail[16] = {};
      char tmp[64];
      if (vn >= sizeof tmp) vn = sizeof tmp - 1;
      memcpy(tmp, val, vn);
      tmp[vn] = 0;
      int got = sscanf(tmp, "%ld %ld %15s", &kd, &ix, tail);
      bool native = got == 3 && !strcmp(tail, "native");
      if (got < 2 || (got == 3 && !native) || kd < 1 || kd > 11 || ix < 0 || ix > 65535) {
        snprintf(why, whyn, "behaviour.txt line %d: row <kind 1-11> <index 0-65535> [native]", line_no);
        return false;
      }
      if (m->nrows >= kMaxRows) {
        snprintf(why, whyn, "behaviour.txt: more than %d rows", kMaxRows);
        return false;
      }
      for (int i = 0; i < m->nrows; i++)
        if (m->rows[i].kind == kd && m->rows[i].index == ix) {
          snprintf(why, whyn, "behaviour.txt line %d: row listed twice", line_no);
          return false;
        }
      m->rows[m->nrows].kind = (int32_t)kd;
      m->rows[m->nrows].index = (int32_t)ix;
      m->rows[m->nrows].native = native;
      m->nrows++;
      continue;
    }
    if (k == 6 && !memcmp(ln, "motion", 6)) {   // motion <template> <action 0-1023> <anim 0-65535> (bh_basemotions.h)
      char tmp[96], tmpl[24] = {}, extra = 0;
      long act = -1, anim = -1;
      if (vn >= sizeof tmp) vn = sizeof tmp - 1;
      memcpy(tmp, val, vn);
      tmp[vn] = 0;
      int got = sscanf(tmp, "%23s %ld %ld %c", tmpl, &act, &anim, &extra);
      size_t tn = strlen(tmpl);
      bool tmpl_ok = tn >= 1 && tn <= 16 && tmpl[0] >= 'a' && tmpl[0] <= 'z';
      for (size_t i = 1; i < tn && tmpl_ok; i++) tmpl_ok = (tmpl[i] >= 'a' && tmpl[i] <= 'z') || (tmpl[i] >= '0' && tmpl[i] <= '9');
      bool digits = true;   // (after the name: decimal digits and blanks only, no sign or hex)
      for (size_t i = tn; i < vn && digits; i++) digits = tmp[i] == ' ' || tmp[i] == '\t' || (tmp[i] >= '0' && tmp[i] <= '9');
      if (got != 3 || !tmpl_ok || !digits || act < 0 || act > kMotionMaxAction || anim < 0 || anim > kMotionMaxAnim) {
        snprintf(why, whyn, "behaviour.txt line %d: motion <template> <action 0-%d> <anim 0-%d>", line_no,
                 kMotionMaxAction, kMotionMaxAnim);
        return false;
      }
      if (m->nmotions >= kMaxMotionLines) {
        snprintf(why, whyn, "behaviour.txt: more than %d motion lines", kMaxMotionLines);
        return false;
      }
      for (int i = 0; i < m->nmotions; i++)
        if (m->motions[i].action == act && !strcmp(m->motions[i].tmpl, tmpl)) {
          snprintf(why, whyn, "behaviour.txt line %d: motion %s %ld listed twice", line_no, tmpl, act);
          return false;
        }
      memcpy(m->motions[m->nmotions].tmpl, tmpl, tn + 1);
      m->motions[m->nmotions].action = (int32_t)act;
      m->motions[m->nmotions].anim = (uint32_t)anim;
      m->nmotions++;
      continue;
    }
    if (k == 4 && !memcmp(ln, "item", 4)) {   // item <type 1-15> <index 0-65535> (an added item row; ITEM_EVENTS_RE §5.4)
      long ty = -1, ix = -1;
      char tail[8] = {};
      char tmp[64];
      if (vn >= sizeof tmp) vn = sizeof tmp - 1;
      memcpy(tmp, val, vn);
      tmp[vn] = 0;
      int got = sscanf(tmp, "%ld %ld %7s", &ty, &ix, tail);
      if (got != 2 || ty < 1 || ty > 15 || ix < 0 || ix > 65535) {
        snprintf(why, whyn, "behaviour.txt line %d: item <type 1-15> <index 0-65535>", line_no);
        return false;
      }
      if (m->nitems >= kMaxRows) {
        snprintf(why, whyn, "behaviour.txt: more than %d item rows", kMaxRows);
        return false;
      }
      for (int i = 0; i < m->nitems; i++)
        if (m->items[i].type == ty && m->items[i].index == ix) {
          snprintf(why, whyn, "behaviour.txt line %d: item row listed twice", line_no);
          return false;
        }
      m->items[m->nitems].type = (int32_t)ty;
      m->items[m->nitems].index = (int32_t)ix;
      m->nitems++;
      continue;
    }
    if (k == 9 && !memcmp(ln, "character", 9)) {   // character <name> <seat 12-15> <template> (v0.23 B; LOADER_CONTRACT §3)
      char tmp[96], name[48] = {}, tmpl[24] = {}, st[8] = {};
      long seat = -1;
      if (vn >= sizeof tmp) vn = sizeof tmp - 1;
      memcpy(tmp, val, vn);
      tmp[vn] = 0;
      char extra = 0;
      int got = sscanf(tmp, "%47s %7s %23s %c", name, st, tmpl, &extra);
      if (strlen(st) == 2 && st[0] >= '1' && st[0] <= '3' && st[1] >= '0' && st[1] <= '9') seat = (st[0] - '0') * 10 + (st[1] - '0');   // (decimal 10-39 only)
      size_t tn = strlen(tmpl);
      bool tmpl_ok = tn >= 1 && tn <= 16 && tmpl[0] >= 'a' && tmpl[0] <= 'z';
      for (size_t i = 1; i < tn && tmpl_ok; i++) tmpl_ok = (tmpl[i] >= 'a' && tmpl[i] <= 'z') || (tmpl[i] >= '0' && tmpl[i] <= '9');
      bool host_seat = seat >= kFirstHostSeat && seat < kFirstHostSeat + kMaxHostChars;
      bool bench_id = seat >= kFirstBenchId && seat <= kLastBenchId;   // (the roster's bench: roster.h)
      if (got != 3 || !id_ok(name, strlen(name)) || !(host_seat || bench_id) || !tmpl_ok) {
        snprintf(why, whyn, "behaviour.txt line %d: character <name> <seat 12-15 or bench id 17-31> <template>", line_no);
        return false;
      }
      if (m->nchars >= kMaxHostChars) {
        snprintf(why, whyn, "behaviour.txt: more than %d characters", kMaxHostChars);
        return false;
      }
      for (int i = 0; i < m->nchars; i++)
        if (!strcmp(m->chars[i].name, name) || m->chars[i].seat == seat) {
          snprintf(why, whyn, "behaviour.txt line %d: character name or seat listed twice", line_no);
          return false;
        }
      memcpy(m->chars[m->nchars].name, name, strlen(name) + 1);
      memcpy(m->chars[m->nchars].tmpl, tmpl, tn + 1);
      m->chars[m->nchars].seat = (int)seat;
      m->nchars++;
      continue;
    }
    if ((k == 5 && !memcmp(ln, "enemy", 5)) || (k == 4 && !memcmp(ln, "shot", 4))) {   // enemy|shot <id> <slot hex> beside|instead
      bool shot = k == 4;
      char tmp[96], eid[48] = {}, mode[16] = {};
      unsigned long slot = 0;
      if (vn >= sizeof tmp) vn = sizeof tmp - 1;
      memcpy(tmp, val, vn);
      tmp[vn] = 0;
      char extra = 0;
      int got = sscanf(tmp, "%47s %lx %15s %c", eid, &slot, mode, &extra);
      bool instead = !strcmp(mode, "instead");
      if (got != 3 || !id_ok(eid, strlen(eid)) || !enemy_slot_ok((uint32_t)slot) || (!instead && strcmp(mode, "beside"))) {
        snprintf(why, whyn, "behaviour.txt line %d: %s <id> <clone slot 86000000-87F00000 or 89F00000-8BE00000> beside|instead", line_no,
                 shot ? "shot" : "enemy");
        return false;
      }
      if (m->nenemies >= kMaxEnemiesPerMod) {
        snprintf(why, whyn, "behaviour.txt: more than %d enemies and shots", kMaxEnemiesPerMod);
        return false;
      }
      for (int i = 0; i < m->nenemies; i++)
        if (!strcmp(m->enemies[i].id, eid) || m->enemies[i].slot == (uint32_t)slot) {
          snprintf(why, whyn, "behaviour.txt line %d: enemy/shot id or slot listed twice", line_no);
          return false;
        }
      memcpy(m->enemies[m->nenemies].id, eid, strlen(eid) + 1);
      m->enemies[m->nenemies].slot = (uint32_t)slot;
      m->enemies[m->nenemies].instead = instead;
      m->enemies[m->nenemies].shot = shot;
      m->nenemies++;
      continue;
    }
    if (k == 6 && !memcmp(ln, "option", 6)) {   // option <enemy id> <name> [value] (an enemy line above names the id)
      char tmp[128], eid[48] = {}, name[32] = {}, value[48] = {};
      if (vn >= sizeof tmp) vn = sizeof tmp - 1;
      memcpy(tmp, val, vn);
      tmp[vn] = 0;
      char extra = 0;
      int got = sscanf(tmp, "%47s %31s %47s %c", eid, name, value, &extra);
      int e = -1;
      for (int i = 0; i < m->nenemies && got >= 2; i++)
        if (!strcmp(m->enemies[i].id, eid)) e = i;
      if (got < 2 || got > 3) {
        snprintf(why, whyn, "behaviour.txt line %d: option <enemy id> <name> [value]", line_no);
        return false;
      }
      if (e < 0) {
        snprintf(why, whyn, "behaviour.txt line %d: option for %s: no enemy or shot line above names it", line_no, eid);
        return false;
      }
      char w[96];
      if (!enemy_option_parse(&m->enemies[e].o, name, value, w, sizeof w, m->enemies[e].shot)) {
        snprintf(why, whyn, "behaviour.txt line %d: %s", line_no, w);
        return false;
      }
      continue;
    }
    if (k == 5 && !memcmp(ln, "field", 5)) {   // field <enemy id> <moment>[:side] <name> <op> [value] (spec v0.30 B)
      char tmp[224], eid[48] = {};
      if (vn >= sizeof tmp) {
        snprintf(why, whyn, "behaviour.txt line %d: field line too long", line_no);
        return false;
      }
      memcpy(tmp, val, vn);
      tmp[vn] = 0;
      int used = 0;
      if (sscanf(tmp, "%47s %n", eid, &used) < 1 || !used) {
        snprintf(why, whyn, "behaviour.txt line %d: field <enemy id> <moment> <name> <op> [value]", line_no);
        return false;
      }
      int e = -1;
      for (int i = 0; i < m->nenemies; i++)
        if (!strcmp(m->enemies[i].id, eid)) e = i;
      if (e < 0) {
        snprintf(why, whyn, "behaviour.txt line %d: field for %s: no enemy line above names it", line_no, eid);
        return false;
      }
      char w[128];
      if (!enemy_field_add(&m->enemies[e], tmp + used, w, sizeof w)) {
        snprintf(why, whyn, "behaviour.txt line %d: %s", line_no, w);
        return false;
      }
      continue;
    }
    if (k == 7 && !memcmp(ln, "preload", 7)) {   // preload <enemy id> <category> <shot id> (an enemy line above names it)
      char tmp[128], eid[48] = {}, cat[24] = {}, sid[24] = {};
      if (vn >= sizeof tmp) vn = sizeof tmp - 1;
      memcpy(tmp, val, vn);
      tmp[vn] = 0;
      char extra = 0;
      int got = sscanf(tmp, "%47s %23s %23s %c", eid, cat, sid, &extra);
      if (got != 3) {
        snprintf(why, whyn, "behaviour.txt line %d: preload <enemy id> <category 0-11> <shot id 0-0xFFFF>", line_no);
        return false;
      }
      int e = -1;
      for (int i = 0; i < m->nenemies; i++)
        if (!strcmp(m->enemies[i].id, eid)) e = i;
      if (e < 0) {
        snprintf(why, whyn, "behaviour.txt line %d: preload for %s: no enemy line above names it", line_no, eid);
        return false;
      }
      char w[96];
      if (!enemy_preload_parse(&m->enemies[e], cat, sid, w, sizeof w)) {
        snprintf(why, whyn, "behaviour.txt line %d: %s", line_no, w);
        return false;
      }
      continue;
    }
    ScriptKind kind;
    if (k == 3 && !memcmp(ln, "lua", 3)) kind = SK_LUA;
    else if (k == 4 && !memcmp(ln, "wasm", 4)) kind = SK_WASM;
    else {
      snprintf(why, whyn, "behaviour.txt line %d: unknown line", line_no);
      return false;
    }
    if (!id_ok(val, vn)) {
      snprintf(why, whyn, "behaviour.txt line %d: bad script id", line_no);
      return false;
    }
    if (m->n >= kMaxScripts) {
      snprintf(why, whyn, "behaviour.txt: more than %d scripts", kMaxScripts);
      return false;
    }
    for (int i = 0; i < m->n; i++)
      if (strlen(m->s[i].id) == vn && !memcmp(m->s[i].id, val, vn)) {
        snprintf(why, whyn, "behaviour.txt line %d: script id used twice", line_no);
        return false;
      }
    m->s[m->n].kind = kind;
    memcpy(m->s[m->n].id, val, vn);
    m->s[m->n].id[vn] = 0;
    m->n++;
  }
  if (!have_api) {
    snprintf(why, whyn, "behaviour.txt: empty");
    return false;
  }
  for (int i = 0; i < m->nenemies; i++) {
    char w[96];
    if (!enemy_options_check(m->enemies[i].o, w, sizeof w)) {
      snprintf(why, whyn, "behaviour.txt: enemy %s: %s", m->enemies[i].id, w);
      return false;
    }
    EnemyOptions& o = m->enemies[i].o;   // (option path: one of this mod's pure lines, of kind shot_path; 15.4)
    if (o.path[0]) {
      o.path_fn = -1;
      for (int j = 0; j < m->npure; j++)
        if (!strcmp(m->pure[j].id, o.path) && m->pure[j].kind == kPurePath) o.path_fn = (int8_t)j;
      if (o.path_fn < 0) {
        snprintf(why, whyn, "behaviour.txt: shot %s: option path: no pure line of kind shot_path has id %s",
                 m->enemies[i].id, o.path);
        return false;
      }
    }
  }
  if (!m->n) {
    snprintf(why, whyn, "behaviour.txt: no scripts");
    return false;
  }
  for (int i = 0; i < m->nfrom; i++)
    if (m->uuid[0] && !memcmp(m->from[i], m->uuid, 32)) {
      snprintf(why, whyn, "behaviour.txt: store_from names the mod's own uuid");
      return false;
    }
  return true;
}

static void loaded_close(LoadedMod* lm) {
  if (!lm) return;
  lm_close(lm->lua);
  lm->lua = nullptr;
  pure_close(lm->pure);   // (its pools hold copies: before the scripts' bytes go)
  lm->pure = nullptr;
  for (int i = 0; i < lm->nwasm; i++) {
    wm_close(lm->wasm[i]);
    free(lm->wasm_bytes[i]);
    lm->wasm[i] = nullptr;
    lm->wasm_bytes[i] = nullptr;
  }
  lm->nwasm = 0;
  data_free(lm->mod.data);   // (after the runtimes: Lua views point into it)
  lm->mod.data = nullptr;
  bins_free(lm->mod.bins);   // (the same)
  lm->mod.bins = nullptr;
  shared_free(lm->mod.shared, lm->mod);
  defer_free(lm->mod, lm->mod.defer);
}
// The record goes for good (the tests' reset; the game keeps its mods for the start): its tables too
static void loaded_free(LoadedMod* lm) {
  if (!lm) return;
  loaded_close(lm);
  menu_text_drop(&lm->mod);   // (bh_menutext.h: its retained rows)
  menu_items_drop(&lm->mod);   // (bh_menuitems.h: the same)
  menu_draws_drop(&lm->mod);   // (bh_menudraw.h: the same)
  menu_palette_drop(&lm->mod);   // (bh_menupal.h: its seats' rows)
  wclip_clear(0, &lm->mod);   // (bh_weaponclip.h: its players' clips)
  anchor_clear(0, &lm->mod);   // (bh_anchor.h: its anchors)
  fill_clear(&lm->mod);   // (bh_fill.h: its enemy fills)
  hurtbox_clear(0, &lm->mod);   // (bh_hurtbox.h: its hurt boxes)
  isup_clear(0, &lm->mod);   // (bh_inputsup.h: its masks)
  solid_clear(&lm->mod);   // (bh_solid.h: its solid cells)
  base_motion_drop(&lm->mod);   // (bh_basemotions.h: its motion lines)
  rules_free(lm->mod.rules);
  free(lm->mod.sprites);   // (bh_draw_api.h sprite_add)
  store_free(lm->mod.store);
  lm->mod.store = nullptr;
  for (DrawList& d : lm->mod.draws)   // (no reader left: the mods are freed only after the game is done with them)
    for (DrawBuf*& b : d.buf)
      if (b) HeapFree(GetProcessHeap(), 0, b), b = nullptr;
  free(lm->manifest);
  src_free(lm->src_good);
  src_free(lm->src_next);
  free(lm);
}

// Turns a loading mod off: logs why and frees its runtimes (its memory goes back; the record stays for the log)
static void load_refuse(LoadedMod* lm, const char* why) {
  mod_log(lm->mod, "not loaded: %s", why);
  base_motion_drop(&lm->mod);   // (bh_basemotions.h: a refused mod claims no motion)
  lm->mod.off.store(true);
  loaded_close(lm);
}

// Loads one mod from dir (<data>\behaviour\<id>, no trailing separator). Returns the record (off on failure), or
// null when out of memory.
static LoadedMod* load_one_in(const wchar_t* dir, const char* id, uint16_t index, int engine_api,
                              void (*sink)(const char*));
static bool load_runtimes(LoadedMod* lm, const wchar_t* dir, const Manifest& man, char* why, size_t whyn);
static LoadedMod* load_one(const wchar_t* dir, const char* id, uint16_t index, int engine_api,
                           void (*sink)(const char*)) {
  LoadedMod* lm = load_one_in(dir, id, index, engine_api, sink);
  if (lm) lm->mod.loading = false;
  return lm;
}
static LoadedMod* load_one_in(const wchar_t* dir, const char* id, uint16_t index, int engine_api,
                           void (*sink)(const char*)) {
  LoadedMod* lm = (LoadedMod*)calloc(1, sizeof(LoadedMod));
  if (!lm) return nullptr;
  mod_init(lm->mod, id, index, sink);
  lm->mod.loading = true;   // (cleared by load_one on every path)
  wchar_t path[MAX_PATH + 64];
  char why[160];
  uint8_t* buf = nullptr;
  size_t len = 0;
  if (_snwprintf_s(path, _countof(path), _TRUNCATE, L"%s\\behaviour.txt", dir) < 0) {
    load_refuse(lm, "the mod's folder path is too long");
    return lm;
  }
  ReadResult rr = read_file(path, kManifestMaxBytes, &buf, &len);
  if (rr != READ_OK) {
    snprintf(why, sizeof why, "behaviour.txt %s", read_text(rr));
    load_refuse(lm, why);
    return lm;
  }
  // (on the heap: 16 declarations of 32 field lines each make it ~45 KB)
  std::unique_ptr<Manifest, void (*)(void*)> man_p((Manifest*)calloc(1, sizeof(Manifest)), &free);
  if (!man_p) {
    free(buf);
    load_refuse(lm, "no memory for the manifest");
    return lm;
  }
  Manifest& man = *man_p;
  bool ok = manifest_parse((const char*)buf, len, engine_api, &man, why, sizeof why);
  if (ok) {   // (kept for a reload: bh_reload.h takes only an unchanged manifest)
    lm->manifest = (char*)malloc(len ? len : 1);
    if (lm->manifest) memcpy(lm->manifest, buf, len), lm->manifest_len = (uint32_t)len;
  }
  free(buf);
  if (!ok) {
    load_refuse(lm, why);
    return lm;
  }
  lm->mod.debug = man.debug == 1;
  if (lm->mod.debug) {   // (debug mode: the debug-font art for hod.debug.box/line/point/text/watch, bh_debugdraw.h; the
    // Mod Loader serves it then. One of the mod's sprites; none left: the calls return false, one line)
    int id = sprite_add(lm->mod, kDebugArtPath, sizeof kDebugArtPath - 1, nullptr, 0);
    if (id > 0) lm->mod.dbg_art = (int16_t)id;
    else mod_log(lm->mod, "debug draws off: no sprite left for the debug art");
  }
  if (man.uuid[0]) {   // (mod save data: the store's key and settings, v0.22 A)
    bool dbg = man.debug_store == 1 && lm->mod.debug;
    if (man.debug_store == 1 && !lm->mod.debug) mod_log(lm->mod, "store: debug_store without debug mode: the real store");
    lm->mod.store = store_new(man.uuid, man.from, man.nfrom, dbg, man.mod_version > 0 ? man.mod_version : 0);
    if (!lm->mod.store) {
      load_refuse(lm, "no memory for its store");
      return lm;
    }
  }
  // host characters (v0.23 B): a seat is one mod's; the mod's claims then reach only players whose character id is
  // one of its seats (ev_claims; the line is v0.10's claim scoping by the character's row)
  for (int i = 0; i < man.nchars; i++) {
    int s = man.chars[i].seat - kFirstHostSeat;
    if (s >= 0 && s < kMaxHostChars && g_seat_mod[s] >= 0 && g_seat_mod[s] != index) {
      snprintf(why, sizeof why, "character %s: seat %d is also another mod's character", man.chars[i].name, man.chars[i].seat);
      load_refuse(lm, why);
      return lm;
    }
    if (!charhost::template_named(man.chars[i].tmpl)) {   // (v0.23 A: a template this proxy has)
      snprintf(why, sizeof why, "character %s: this proxy has no character host template '%s'", man.chars[i].name,
               man.chars[i].tmpl);
      load_refuse(lm, why);
      return lm;
    }
  }
  for (int i = 0; i < man.nchars; i++) {
    if (man.chars[i].seat < kFirstBenchId) {   // (a benched one takes a seat only through the roster: char_swap)
      g_seat_mod[man.chars[i].seat - kFirstHostSeat] = index;
      lm->mod.char_seats |= (uint16_t)(1u << man.chars[i].seat);
    }
    memcpy(lm->mod.chars[i].name, man.chars[i].name, sizeof man.chars[i].name);
    memcpy(lm->mod.chars[i].tmpl, man.chars[i].tmpl, sizeof man.chars[i].tmpl);
    lm->mod.chars[i].seat = man.chars[i].seat;
    char_line_init(lm->mod.chars[i], why, sizeof why);   // (its template: checked above)
  }
  lm->mod.nchars = man.nchars;
  if (man.nchars) mod_log(lm->mod, "%d host character(s): its claims reach only their seats' players", man.nchars);
  // added rows: pre-claimed before any script runs (they stay claimed even if the mod fails to load, v0.9)
  for (int i = 0; i < man.nrows; i++) {
    int other = rules_row_owner(man.rows[i].kind, man.rows[i].index);
    if (other >= 0) {
      snprintf(why, sizeof why, "row %d/%d is also another mod's added row", man.rows[i].kind, man.rows[i].index);
      load_refuse(lm, why);
      return lm;
    }
    if (!rules_add_row(lm->mod.rules, index, man.rows[i].kind, man.rows[i].index, man.rows[i].native)) {
      load_refuse(lm, "too many added rows");
      return lm;
    }
  }
  // added item rows (no cast kind): registered before any script runs, kept if the mod fails (they then refuse)
  if (man.nitems) g_wants_items.store(true);
  for (int i = 0; i < man.nitems; i++) {
    int other = item_row_owner(man.items[i].type, man.items[i].index);
    if (other >= 0) {
      snprintf(why, sizeof why, "item row %d/%d is also another mod's", man.items[i].type, man.items[i].index);
      load_refuse(lm, why);
      return lm;
    }
    if (!item_row_add(index, man.items[i].type, man.items[i].index)) {
      load_refuse(lm, "too many added item rows");
      return lm;
    }
  }
  // declared enemies: their slots tied to this mod before any script runs (a slot another mod declared refuses it;
  // they stay declared if the mod fails later: its enemies then run the template's own code)
  for (int i = 0; i < man.nenemies; i++) {
    int other = enemy_decl_of_addr(man.enemies[i].slot);
    if (other >= 0) {
      snprintf(why, sizeof why, "%s %s: slot %08X is also another mod's enemy or shot", man.enemies[i].shot ? "shot" : "enemy",
               man.enemies[i].id,
               (unsigned)man.enemies[i].slot);
      load_refuse(lm, why);
      return lm;
    }
  }
  if (g_nenemy_decls + man.nenemies > kMaxEnemyDecls) {
    load_refuse(lm, "more than 48 enemies and shots across the behaviour mods");
    return lm;
  }
  int nfield_lines = 0;
  for (int i = 0; i < man.nenemies; i++) {
    EnemyDecl& d = g_enemy_decls[g_nenemy_decls++];
    d = man.enemies[i];
    d.mod = index;
    nfield_lines += d.nfields;
  }
  // base-module motions (bh_basemotions.h): each line's template known to this proxy, its action inside the motion
  // table, each (template, action) one mod's. Registered before any script runs; a later failure leaves them (an off
  // mod's entries are not written: base_motions_for)
  for (int i = 0; i < man.nmotions; i++) {
    const charhost::Template* t = charhost::template_named(man.motions[i].tmpl);
    if (!t || man.motions[i].action >= t->motion_count) {
      snprintf(why, sizeof why, t ? "motion %s %d: past its motion table (%d entries)" :
               "motion %s %d: this proxy has no character host template of that name%.0d", man.motions[i].tmpl,
               (int)man.motions[i].action, t ? t->motion_count : 0);
      load_refuse(lm, why);
      return lm;
    }
    if (base_motion_owner(t, man.motions[i].action)) {
      snprintf(why, sizeof why, "motion %s %d is also another mod's", man.motions[i].tmpl, (int)man.motions[i].action);
      load_refuse(lm, why);
      return lm;
    }
  }
  for (int i = 0; i < man.nmotions; i++)
    if (!base_motion_add(&lm->mod, charhost::template_named(man.motions[i].tmpl), man.motions[i].action,
                         man.motions[i].anim)) {
      base_motion_drop(&lm->mod);
      load_refuse(lm, "too many motion lines across the behaviour mods");
      return lm;
    }
  if (man.nmotions)   // (the line carries the mark the Mod Loader looks for in this DLL: motion lines are read)
    mod_log(lm->mod, "%d base-module motion(s) (%s)", man.nmotions, kMotionsMark);
  // (the mark the Mod Loader looks for in this DLL: field lines are read, spec v0.30 B)
  static const char kFieldsMark[] = "hodfields 1";
  if (man.nenemies)
    mod_log(lm->mod, "%d enemies and shots declared, %d field lines (%s)", man.nenemies, nfield_lines, kFieldsMark);
  if (lm->mod.debug) mod_log(lm->mod, "debug mode on (log cap 1 MB, hod.debug calls on)");
  lm->declared = true;   // (from here on only its runtimes and data load: what a reload makes again)
  if (!load_runtimes(lm, dir, man, why, sizeof why)) {
    src_commit(lm, false);
    lm->motions_dropped = man.nmotions > 0;
    load_refuse(lm, why);
  } else {
    src_commit(lm, true);   // (a Debug mod's last good version: what a failed reload goes back to)
  }
  return lm;
}

// The part of a load a reload runs again (bh_reload.h): the data and binary files, the host characters' data, the Lua
// scripts, the WASM modules and their hod_init, the pure functions. Returns false with why on a failure (the caller
// turns the mod off).
static bool load_runtimes(LoadedMod* lm, const wchar_t* dir, const Manifest& man, char* why, size_t whyn) {
  wchar_t path[MAX_PATH + 64];
  uint8_t* buf = nullptr;
  size_t len = 0;
  ReadResult rr;
  bool ok = true;
  src_free(lm->src_next);   // (a Debug mod's copy of what this load reads; never while a rollback reads the old one)
  lm->src_next = lm->mod.debug && !lm->src_from ? (SrcSnap*)calloc(1, sizeof(SrcSnap)) : nullptr;
  // data: every file parsed before any script runs (≤4 MB in all, counted in the mod's 16 MB)
  if (man.ndata && !(lm->mod.data = data_new(&lm->mod))) {
    snprintf(why, whyn, "no memory for the data");
    return false;
  }
  for (int i = 0; i < man.ndata && ok; i++) {
    if (_snwprintf_s(path, _countof(path), _TRUNCATE, L"%s\\%S.json", dir, man.data[i]) < 0) {
      snprintf(why, whyn, "the mod's folder path is too long");
      ok = false;
      break;
    }
    rr = src_read(lm, path, man.data[i], "json", kDataMaxBytes - lm->mod.data->src_bytes, &buf, &len);
    if (rr != READ_OK) {
      if (rr == READ_TOO_BIG) snprintf(why, whyn, "%s.json: the data is over 4 MB in all", man.data[i]);
      else snprintf(why, whyn, "%s.json %s", man.data[i], read_text(rr));
      ok = false;
      break;
    }
    ok = data_add(lm->mod.data, man.data[i], buf, len, why, whyn);
    free(buf);
  }
  // binary files: read as they are (≤32 MB in all, outside the mod's 16 MB)
  if (ok && man.nbin && !(lm->mod.bins = bins_new())) {
    snprintf(why, whyn, "no memory for the binary data");
    ok = false;
  }
  for (int i = 0; i < man.nbin && ok; i++) {
    if (_snwprintf_s(path, _countof(path), _TRUNCATE, L"%s\\%S.bin", dir, man.bin[i]) < 0) {
      snprintf(why, whyn, "the mod's folder path is too long");
      ok = false;
      break;
    }
    rr = read_file(path, kBinMaxBytes - lm->mod.bins->total, &buf, &len);
    if (rr != READ_OK) {
      if (rr == READ_TOO_BIG) snprintf(why, whyn, "%s.bin: the binary data is over 32 MB in all", man.bin[i]);
      else snprintf(why, whyn, "%s.bin %s", man.bin[i], read_text(rr));
      ok = false;
      break;
    }
    if (!bins_add(lm->mod.bins, man.bin[i], buf, len)) {
      free(buf);
      snprintf(why, whyn, "%s.bin: the binary data is over 32 MB in all", man.bin[i]);
      ok = false;
    }
  }
  // hod.modify_item's declared items: the Mod Loader's `items` data file (bh_game_api.h grants_config)
  if (ok && !grants_config(lm->mod, why, whyn)) ok = false;
  // assets.textures: the Mod Loader's texture sprite joins the mod's sprites (bh_texture.h; v0.52)
  if (ok && !texture_config(lm->mod, why, whyn)) ok = false;
  // host characters: the `characters` data entry of each (slot order, native_off, move, commands), before any script
  if (ok && lm->mod.nchars && !char_config(lm->mod, why, whyn)) ok = false;
  // Lua: every script's text, then one load (the first script is the entry)
  ScriptSrc src[kMaxScripts];
  uint8_t* texts[kMaxScripts] = {};
  int nlua = 0;
  for (int i = 0; i < man.n && ok; i++) {
    if (man.s[i].kind != SK_LUA) continue;
    if (_snwprintf_s(path, _countof(path), _TRUNCATE, L"%s\\%S.lua", dir, man.s[i].id) < 0) {
      snprintf(why, whyn, "the mod's folder path is too long");
      ok = false;
      break;
    }
    rr = src_read(lm, path, man.s[i].id, "lua", kLuaMaxBytes, &buf, &len);
    if (rr != READ_OK) {
      snprintf(why, whyn, "%s.lua %s", man.s[i].id, read_text(rr));
      ok = false;
      break;
    }
    texts[nlua] = buf;
    src[nlua] = {man.s[i].id, (const char*)buf, len};
    for (size_t j = 0; j + 13 <= len && !lm->mod.rules.wants_body; j++)   // (the draw hooks: only for mods that use it)
      if (!memcmp(buf + j, "body_override", 13)) lm->mod.rules.wants_body = true;
    if (lua_names(buf, len, "strike")) g_wants_strikes.store(true);   // (bh_strike.h: their hooks at boot)
    if (lua_names(buf, len, "guard_box")) g_wants_guard.store(true);
    if (lua_names(buf, len, "enemy_fill")) g_wants_fill.store(true);   // (bh_fill.h: the sprite draw hook at boot)
    if (lua_names(buf, len, "hurtbox")) g_wants_hurtbox.store(true);   // (bh_hurtbox.h: the box 0 row)
    if (lua_names(buf, len, "hurtbox") && lua_names(buf, len, "touch"))
      g_wants_colview.store(true);   // (hod.hurtbox's touch boxes read the collision capture: colview.h's rows)
    if (lua_names(buf, len, "nearest_enemy")) g_wants_targets.store(true);
    if (lua_names(buf, len, "collision_boxes")) g_wants_colview.store(true);   // (bh_debugview.h: colview.h's rows)
    if (lua_names(buf, len, "enemy_boxes") || (lua_names(buf, len, "strike") && lua_names(buf, len, "target")))
      g_wants_boxes.store(true);   // (G3, and G11's strike target: the box table at 823C4C40)
    if (lua_names(buf, len, "body_sprite")) g_wants_body_art.store(true);   // (bh_draw_api.h: the owner-draw hook)
    if (lua_names(buf, len, "body_history")) g_wants_history.store(true);   // (bh_history.h: the updates record)
    if (lua_names(buf, len, "weapon_clip")) g_wants_wclip.store(true);   // (bh_weaponclip.h: the clip hooks)
    if (lua_names(buf, len, "menu_palette")) g_wants_menupal.store(true);   // (bh_menupal.h: the palette lookup hook)
    if (lua_names(buf, len, "item_use") || lua_names(buf, len, "pickup")) g_wants_items.store(true);   // (features.h)
    if (lua_names(buf, len, "hurt_self")) g_wants_self_hurt.store(true);   // (features.h: the HP clamp hook)
    nlua++;
  }
  if (ok && nlua) {
    LuaMod* nl = lm_new(&lm->mod);   // (a reload: the slot keeps the old closed state until a new one is made)
    if (nl) lm->lua = nl;
    if (!nl) {
      snprintf(why, whyn, "no memory for the Lua state");
      ok = false;
    } else if (!lm_load(lm->lua, src, nlua)) {
      snprintf(why, whyn, "a Lua script failed at load%s%s", lm->lua->last_error[0] ? ": " : "",
               lm->lua->last_error);
      ok = false;
    }
  }
  for (int i = 0; i < nlua; i++) free(texts[i]);   // (after load: require answers from hod.loaded)
  // WASM: each module in order, then its hod_init (if exported) at the load budget
  for (int i = 0; i < man.n && ok; i++) {
    if (man.s[i].kind != SK_WASM) continue;
    if (_snwprintf_s(path, _countof(path), _TRUNCATE, L"%s\\%S.wasm", dir, man.s[i].id) < 0) {
      snprintf(why, whyn, "the mod's folder path is too long");
      ok = false;
      break;
    }
    rr = src_read(lm, path, man.s[i].id, "wasm", kWasmMaxBytes, &buf, &len);
    if (rr != READ_OK) {
      snprintf(why, whyn, "%s.wasm %s", man.s[i].id, read_text(rr));
      ok = false;
      break;
    }
    if (lua_names(buf, len, "item_use") || lua_names(buf, len, "pickup")) g_wants_items.store(true);   // (its hod.on
                                                                       //  names the event in its data: the item hooks)
    int w = lm->nwasm++;
    lm->wasm_bytes[w] = buf;
    lm->wasm_len[w] = (uint32_t)len;
    snprintf(lm->wasm_id[w], sizeof lm->wasm_id[w], "%s", man.s[i].id);
    WasmMod* nw = wm_load(&lm->mod, buf, (uint32_t)len, api_link_wasm, nullptr, !man.s[i].nocompile);
    if (nw) lm->wasm[w] = nw;   // (a reload: the slot keeps the old closed module unless a new one loaded, never null)
    if (!nw || lm->mod.off.load()) {
      snprintf(why, whyn, "%s.wasm refused%s%s", man.s[i].id, nw && nw->last_error[0] ? ": " : "",
               nw ? nw->last_error : "");
      ok = false;
      break;
    }
    // its source map when the mod ships one (<id>.wasm.map, at most 1 MB: tracebacks' file:line, bh_wasmtrace.h);
    // never a reason to refuse the mod; a rollback (spec v0.70) has none: the folder's map is the failed version's
    if (!lm->src_from && _snwprintf_s(path, _countof(path), _TRUNCATE, L"%s\\%S.wasm.map", dir, man.s[i].id) >= 0) {
      uint8_t* mb = nullptr;
      size_t ml = 0;
      ReadResult mr = read_file(path, kSrcMapMaxBytes, &mb, &ml);
      if (mr == READ_OK) {
        char mwhy[64];
        lm->wasm[w]->srcmap = wm_srcmap_parse((const char*)mb, ml, mwhy, sizeof mwhy);
        if (lm->wasm[w]->srcmap)
          mod_log(lm->mod, "%s.wasm.map: %u rows, %d files", man.s[i].id, lm->wasm[w]->srcmap->n,
                  lm->wasm[w]->srcmap->nsrc);
        else
          mod_log(lm->mod, "%s.wasm.map ignored: %s", man.s[i].id, mwhy);
        free(mb);
      } else if (mr != READ_MISSING) {
        mod_log(lm->mod, "%s.wasm.map ignored: %s", man.s[i].id, mr == READ_TOO_BIG ? "over 1 MB" : read_text(mr));
      }
    }
    IM3Function f = nullptr;
    if (!m3_FindFunction(&f, lm->wasm[w]->rt, "hod_init")) {
      if (m3_GetArgCount(f) != 0 || m3_GetRetCount(f) != 0) {
        snprintf(why, whyn, "%s.wasm: hod_init must take and return nothing", man.s[i].id);
        ok = false;
      } else if (wm_call(lm->wasm[w], "hod_init", 0, nullptr, kWasmLoadUnits, kLoadCpuMs, nullptr) != WCALL_OK) {
        snprintf(why, whyn, "%s.wasm: hod_init failed: %s", man.s[i].id, lm->wasm[w]->last_error);
        ok = false;
      }
    }
  }
  if (ok && man.npure) {   // pure functions (§14): after the scripts, their pools and bakes
    PureScript sc[kMaxScripts];
    int nsc = 0;
    for (int w = 0; w < lm->nwasm; w++) {
      bool may = true;
      for (int i = 0; i < man.n; i++)
        if (man.s[i].kind == SK_WASM && !strcmp(man.s[i].id, lm->wasm_id[w])) may = !man.s[i].nocompile;
      sc[nsc++] = {lm->wasm_id[w], lm->wasm_bytes[w], lm->wasm_len[w], may};
    }
    lm->pure = new PureSet();
    if (!pure_load(lm->mod, *lm->pure, man.pure, man.npure, sc, nsc, false, why, whyn)) ok = false;
  }
  if (ok && lm->mod.nchars && !char_check_declared(lm->mod, why, whyn)) ok = false;
  if (ok && lm->mod.off.load()) {
    snprintf(why, whyn, "turned off while loading");
    ok = false;
  }
  return ok;
}

// Reads HOD_BEHAVIOUR and HOD_FEATURE_DATA and loads every listed mod in order. Returns the number loaded (on).
static int load_mods(int engine_api, void (*sink)(const char*)) {
  auto say = [&](const char* fmt, ...) {
    if (!sink) return;
    char line[512];
    va_list ap;
    va_start(ap, fmt);
    vsnprintf(line, sizeof line, fmt, ap);
    va_end(ap);
    sink(line);
  };
  g_lm_open_api = api_open_lua;   // (every mod's Lua state gets the hod table)
  g_nrows = 0;   // (this start's added rows)
  g_nitem_rows = 0;   // (and added item rows)
  g_nenemy_decls = 0;   // (and declared enemies)
  for (int& m : g_seat_mod) m = -1;   // (and host seats)
  g_store_nmods = 0;    // (and stores)
  char list[2048];
  DWORD n = GetEnvironmentVariableA("HOD_BEHAVIOUR", list, sizeof list);
  if (n >= sizeof list) say("behaviour: HOD_BEHAVIOUR is over 2047 characters: no mods loaded");
  if (!n || n >= sizeof list) return 0;
  wchar_t data[MAX_PATH];
  DWORD dn = GetEnvironmentVariableW(L"HOD_FEATURE_DATA", data, MAX_PATH);
  bool have_data = dn && dn < MAX_PATH;
  while (have_data && dn > 3 && (data[dn - 1] == L'\\' || data[dn - 1] == L'/')) data[--dn] = 0;
  g_load_api = engine_api;
  if (have_data) memcpy(g_feature_dir, data, (dn + 1) * sizeof(wchar_t));
  else g_feature_dir[0] = 0;
  int loaded = 0, listed = 0;
  bool stores_booted = false;
  for (const char* p = list; *p;) {
    const char* e = strchr(p, ',');
    size_t len = e ? (size_t)(e - p) : strlen(p);
    const char* id = p;
    p = e ? e + 1 : p + len;
    while (len && (*id == ' ' || *id == '\t')) id++, len--;
    while (len && (id[len - 1] == ' ' || id[len - 1] == '\t')) len--;
    if (!len || (len == 10 && !memcmp(id, "boot-check", 10))) continue;
    if (!id_ok(id, len)) {
      say("behaviour: \"%.*s\" is not a mod id: skipped", (int)(len > 60 ? 60 : len), id);
      continue;
    }
    char cid[41];
    memcpy(cid, id, len);
    cid[len] = 0;
    bool dup = false;
    for (int i = 0; i < g_nmods; i++) dup = dup || !strcmp(g_mods[i]->mod.id, cid);
    if (dup) {
      say("behaviour: %s listed twice: loaded once", cid);
      continue;
    }
    listed++;
    if (!have_data) {
      say("behaviour: %s not loaded (HOD_FEATURE_DATA not given)", cid);
      continue;
    }
    if (g_nmods >= kMaxMods) {
      say("behaviour: %s not loaded (more than %d behaviour mods)", cid, kMaxMods);
      continue;
    }
    wchar_t dir[MAX_PATH + 64];
    if (_snwprintf_s(dir, _countof(dir), _TRUNCATE, L"%s\\behaviour\\%S", data, cid) < 0) {
      say("behaviour: %s not loaded (the data folder path is too long)", cid);
      continue;
    }
    if (!stores_booted) {   // (stores.txt and the lock, before the first mod loads: v0.22 A, B)
      store_boot(data, sink);
      stores_booted = true;
    }
    LoadedMod* lm = load_one(dir, cid, (uint16_t)g_nmods, engine_api, sink);
    if (!lm) {
      say("behaviour: %s not loaded (out of memory)", cid);
      continue;
    }
    g_mods[g_nmods++] = lm;
    for (int s = 0; lm->mod.store && s < g_store_nmods; s++)   // (one store per uuid: a second mod with it gets none)
      if (!memcmp(g_store_mods[s]->store->uuid, lm->mod.store->uuid, 33)) {
        mod_log(lm->mod, "store: uuid %s is also %s's: this mod's store is off", lm->mod.store->uuid, g_store_mods[s]->id);
        store_free(lm->mod.store);
        lm->mod.store = nullptr;
      }
    if (lm->mod.store && g_store_nmods < (int)(sizeof g_store_mods / sizeof g_store_mods[0]))
      g_store_mods[g_store_nmods++] = &lm->mod;
    if (!lm->mod.off.load()) {
      loaded++;
      int nd = lm->mod.data ? lm->mod.data->nfiles : 0;
      int nb = lm->mod.bins ? lm->mod.bins->nfiles : 0;
      if (nb)
        say("behaviour: %s loaded (Lua %s, %d WebAssembly, %d data, %d binary: %u KB)", cid, lm->lua ? "yes" : "no",
            lm->nwasm, nd, nb, (unsigned)(lm->mod.bins->total >> 10));
      else if (nd)
        say("behaviour: %s loaded (Lua %s, %d WebAssembly, %d data)", cid, lm->lua ? "yes" : "no", lm->nwasm, nd);
      else
        say("behaviour: %s loaded (Lua %s, %d WebAssembly)", cid, lm->lua ? "yes" : "no", lm->nwasm);
    }
  }
  if (listed) say("behaviour: %d of %d mods loaded", loaded, listed);
  for (int i = 0; i < g_nmods; i++)   // (characters on the bench: no player until the roster swaps them onto a seat)
    for (int k = 0; g_mods[i] && k < g_mods[i]->mod.nchars; k++)
      if (g_mods[i]->mod.chars[k].seat >= kFirstBenchId)
        say("behaviour: %s: character %s waits on the bench (id %d)", g_mods[i]->mod.id, g_mods[i]->mod.chars[k].name,
            g_mods[i]->mod.chars[k].seat);
  g_start_nsprites = g_nsprites.load();
  if (uint32_t every = timing_read_env(g_frame_no.load(std::memory_order_relaxed)))
    say("behaviour: handler timing on (HOD_BH_TIMING=%u): a \"timing:\" line per mod and tier every %u stage frames",
        every, every);
  return loaded;
}

// The roster (roster.h; CHARACTER_ROSTER_DESIGN.md §2 R-b): the host character on bench id `bench` (17-31) takes seat
// `seat` (12-15): its mod's claims, events and character data now reach that seat's player; the seat's character, if
// a mod has one, takes the bench id (no player). The game thread, on the select screen (no stage running). false with
// why, nothing changed: no loaded mod has a character on that bench id, or its mod is off.
static bool char_swap(int seat, int bench, char* why, size_t whyn) {
  if (seat < kFirstHostSeat || seat >= kFirstHostSeat + kMaxHostChars || bench < kFirstBenchId || bench > kLastBenchId) {
    snprintf(why, whyn, "seat %d / bench id %d out of range", seat, bench);
    return false;
  }
  int bmi = -1;
  HostChar* bc = nullptr;
  for (int i = 0; i < g_nmods && !bc; i++)
    for (int k = 0; g_mods[i] && k < g_mods[i]->mod.nchars && !bc; k++)
      if (g_mods[i]->mod.chars[k].seat == bench) bmi = i, bc = &g_mods[i]->mod.chars[k];
  if (!bc) {
    snprintf(why, whyn, "no loaded behaviour mod has a character on bench id %d", bench);
    return false;
  }
  if (g_mods[bmi]->mod.off.load()) {
    snprintf(why, whyn, "%s is off (it failed): its character can't take a seat", g_mods[bmi]->mod.id);
    return false;
  }
  int smi = g_seat_mod[seat - kFirstHostSeat];
  LoadedMod* sm = smi >= 0 && smi < g_nmods ? g_mods[smi] : nullptr;
  for (int k = 0; sm && k < sm->mod.nchars; k++)
    if (sm->mod.chars[k].seat == seat) {
      sm->mod.chars[k].seat = bench;
      sm->mod.char_seats &= (uint16_t)~(1u << seat);
    }
  bc->seat = seat;
  g_mods[bmi]->mod.char_seats |= (uint16_t)(1u << seat);
  g_seat_mod[seat - kFirstHostSeat] = bmi;
  return true;
}

}  // namespace bh
