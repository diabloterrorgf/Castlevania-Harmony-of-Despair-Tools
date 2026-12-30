// bh_loader.h: loads the behaviour mods of this start (spec §1, step 2 of "Next").
//
// The Mod Loader's Start sets HOD_BEHAVIOUR to the mods on for this start (comma-separated mod ids, load order, or
// "@mods.txt": a line each in HOD_FEATURE_DATA\behaviour\mods.txt; the word "boot-check" alone runs only the engine's
// self-check) and writes each mod's files into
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
//                     data <name>        one line per data file (the older proxy: 0-32), read with hod.data(name)
//                     bin <name>         one line per binary file (0-8), read with hod.bytes(name) (bh_bytes.h)
//                     debug 1            debug mode on (the Mod Loader's per-mod switch, v0.20 A; `debug 0` or no
//                                        line: off)
//                     uuid <32 hex>      the mod's store key (mod save data, v0.22 A; bh_store.h); without it the
//                                        store is "off"
//                     store_from <32 hex>  0-4 other mods' stores to start from (v0.22 G; never its own, each once)
//                     debug_store 1      the test store (only with debug 1; otherwise ignored)
//                     mod_uuid <32 hex>  (OpenHoD, api 2) the mod's UUID, also when it has no store: hod.text
//                     mod_version <n>    the .hodmod version, 1-1000000, once (v0.24: the store's version guard)
//                     motion <template> <action> <anim>   the older proxy 0-16: word 0 of a base-game character's motion table entry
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
#include <algorithm>
#include <deque>
#include <memory>
#include <string>
#include <vector>
#include "bh_mod.h"
#include "bh_lua.h"
#include "bh_wasm.h"
#include "bh_api.h"
#include "bh_pure.h"
#include "bh_basemotions.h"
#ifdef HOD_FORK_HOST
#include "../../../bh_charuuid.h"   // (OpenHoD only: host characters by UUID, char_uuid_sync below)
#endif

namespace bh {

// A mod's index is 16 bits wide and 0xFFFF means "no mod" (handle owners): that is the only bound on how many mods a
// start has. The tables by mod or seat index have an entry for every index there can be. They start as zeros, so a page
// nobody writes takes no memory, and no table has to move or grow under a reader.
static const int kMaxMods = 0xFFFF;
// the mod index of each host seat (-1: none), by seat index (bh_mod.h seat_ix)
#ifdef HOD_FORK_HOST   // (OpenHoD: seats 12-15, then one per run id a UUID character gets: as many as there are run ids)
static const int kHostSeats = bhfork::kSeatCap;
#else
static const int kHostSeats = kMaxHostChars;
#endif
static int g_seat_mod[kHostSeats] = {-1, -1, -1, -1};   // (the rest: boot)
static const int kFirstBenchId = 17, kLastBenchId = 31;   // (the roster's bench ids: a character line may name one)
// host characters' load steps (bh_character.h)
static bool char_line_init(HostChar& c, char* why, size_t whyn);
static bool char_config(Mod& m, char* why, size_t whyn);
static void menu_palette_drop(const Mod* mod);   // (bh_menupal.h)
static bool char_check_declared(Mod& m, char* why, size_t whyn);
#ifdef HOD_FORK_HOST
static void level_boot(void (*sink)(const char*));   // (OpenHoD level scripts: bh_levelscript.h)
static void stage_objects_publish();                  // (OpenHoD: the level scripts' named objects, bh_stageorder.h)
static void stage_objects_here(int32_t chapter);
static void spawn_lines_publish();                    // (OpenHoD: the mods' spawn lines to the spawn core, bh_spawn.h)
#endif
#ifdef HOD_FORK_HOST   // (OpenHoD: no count of its own)
static const int kMaxScripts = INT32_MAX;
#else
static const int kMaxScripts = 16;                 // per mod (spec §1)
#endif
static const size_t kLuaMaxBytes = 1u << 20;       // a .lua file (spec §1)
// behaviour.txt: as big as the file is (T-recomp-fork-nolimit-script-tables c; 4,096 bytes before, which a mod's
// enemies with their field lines could pass). The bound is the kept copy's length (LoadedMod::manifest_len, 32 bits).
static const size_t kManifestMaxBytes = UINT32_MAX;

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

#ifdef HOD_FORK_HOST
struct SpawnLine {   // (OpenHoD: a `spawn` line's record name or UUID)
  char s[37];
};
struct ObjectLine {   // (OpenHoD: an `object` line: a placement of the level and its name for the level's script)
  uint32_t x, y;      // its record's words
  char gimmick[24];
  char name[161];     // (40 characters of UTF-8)
};
#endif
struct LoadedMod {
  Mod mod;
  LuaMod* lua;                    // null when the mod has no Lua scripts (or failed)
  int nwasm;
  // its WASM modules by number (Stable: a slot never moves, hooks look at wasm[w] below nwasm without the mod's lock)
  Stable<WasmMod*> wasm;
  Stable<uint8_t*> wasm_bytes;    // kept for the module's life (wasm3 reads the parsed bytes later)
  struct ScriptId {
    char s[41];
  };
  Stable<ScriptId> wasm_id;
  Stable<uint32_t> wasm_len;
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
#ifdef HOD_FORK_HOST
  // OpenHoD level scripts (bh_levelscript.h): the chapter its `chapter` line names (-1: an ordinary mod) and whether
  // its runtimes are loaded now (only while a stage of that chapter runs)
  int32_t level_chapter;
  bool level_awake;
  // its `spawn` lines (bh_spawn.h: the kinds hod.spawn_enemy may make in its chapter, or in every mod chapter)
  int nspawn;
  Grow<SpawnLine, INT32_MAX> spawn;
  // a level script's `object` lines (bh_stageorder.h)
  int nobjects;
  Grow<ObjectLine, INT32_MAX> objects;
#endif
};

static LoadedMod* g_mods[kMaxMods];
static int g_nmods;

// --- who hears an event: a bit per mod index for each event, so a hook asks only the mods that have a handler for it ---
// A mod's bits say what its event masks say (heard_publish, under its lock at every change), whether or not it is on:
// the readers test `off` themselves. A walker still takes a mod's lock and reads its handlers, so a bit a moment old only
// means that the event came before the registration.
static_assert(EV_COUNT <= 64, "the event masks have 64 bits");
static const int kHeardWords = (kMaxMods + 63) / 64;
static std::atomic<uint64_t> g_heard[EV_COUNT][kHeardWords];
static uint64_t heard_mask(const LoadedMod* m) {
  uint64_t mask = m->lua ? m->lua->event_mask : 0;
  for (int w = 0; w < m->nwasm; w++) mask |= m->wasm[w] ? m->wasm[w]->event_mask : 0;
  return mask;
}
static void heard_publish(LoadedMod* m) {
  int i = m->mod.index;
  if (i >= g_nmods || g_mods[i] != m) return;   // (still loading: load_mods publishes it once it is in the list)
  uint64_t mask = heard_mask(m), bit = 1ull << (i & 63);
  for (int ev = 0; ev < EV_COUNT; ev++) {   // (64 mods share a word: only atomic bit changes)
    std::atomic<uint64_t>& w = g_heard[ev][i >> 6];
    bool want = mask >> ev & 1, have = (w.load(std::memory_order_relaxed) & bit) != 0;
    if (want && !have) w.fetch_or(bit);
    else if (!want && have) w.fetch_and(~bit);
  }
}
static void heard_changed_mod(Mod* mod) {
  if (mod->index < g_nmods && g_mods[mod->index] && &g_mods[mod->index]->mod == mod) heard_publish(g_mods[mod->index]);
}
// The next mod after index `i` (-1: the first) that has a handler of ev, in load order; -1: none
static int heard_next(uint8_t ev, int i) {
  for (i++; i < g_nmods; i = (i | 63) + 1) {
    uint64_t w = g_heard[ev][i >> 6].load(std::memory_order_acquire) >> (i & 63);
    unsigned long k;
    if (w && _BitScanForward64(&k, w)) {
      i += (int)k;
      return i < g_nmods ? i : -1;
    }
  }
  return -1;
}
static wchar_t g_feature_dir[1100];   // HOD_FEATURE_DATA without a trailing separator ("" none; bh_reload.h)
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
#ifdef HOD_FORK_HOST
// The hooks OpenHoD's own calls need, by name (the WebAssembly imports': bh_api.h api_link_wasm)
static void fork_lua_wants(const uint8_t* s, size_t n) {
  if (lua_names(s, n, "enemy_info")) g_wants_boxes.store(true), g_wants_sizes.store(true);   // (its size: bh_boxes.h)
  if (lua_names(s, n, "grab"))   // (hod.grab's damage is strikes; the size of what flies)
    g_wants_strikes.store(true), g_wants_boxes.store(true), g_wants_sizes.store(true);
}
#endif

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
  Grow<ManifestScript, 16> s;
  int ndata;
  struct Name {
    char s[41];
  };
  Grow<Name, kMaxDataFiles> data;
  int nbin;
  Grow<Name, 8> bin;
  int debug;   // -1 no line, 0, 1
  int nrows;   // added rows (pre-claimed at load: refuse, or native)
  struct Row {
    int32_t kind, index;
    bool native;
  };
  Grow<Row, 64> rows;
  int nitems;   // added item rows of no cast kind (item <type> <index>: consumables; item_use / pickup refuse them
                // unless a registration of the mod answers, ITEM_EVENTS_RE.md §5.4)
  struct Item {
    int32_t type, index;
  };
  Grow<Item, 64> items;
  int nenemies;   // enemy|shot <id> <slot hex> beside|instead (bh_enemies.h), + option <id> <name> [value] and
                  // preload <enemy id> <category> <shot id> lines (below)
  EnemyDecl* enemies;   // (malloc'd, grows: manifest_free; mod: unset until the mod is declared. No count of its own:
                        //  each line names a clone slot of its own, so the 64 slots are the bound, bh_enemies.h)
  int enemies_cap;
  int npreloads;           // the enemy lines' preload lines, in the file's order (malloc'd and grown as the enemies)
  ShotPreload* preloads;
  int preloads_cap;
  char uuid[33];                          // store lines (v0.22 A): "" without a uuid line
  char from[kStoreMaxFrom][33];
  int nfrom;
#ifdef HOD_FORK_HOST
  char mod_uuid[33];                      // mod_uuid <32 hex>: the mod's UUID, also when mod saves are off; "" without one
#endif
  int debug_store;                        // -1 no line, 0, 1
  int32_t mod_version;                    // mod_version <n> (v0.24: the .hodmod version, 1-1,000,000); -1 no line
  int nchars;                             // character <name> <seat 12-15> <template> (v0.23 B): its host characters
  struct Char {
    char name[41], tmpl[17];
    int seat;
#ifdef HOD_FORK_HOST
    char uuid[37];                        // (OpenHoD: `character <name> <uuid> <template>`; seat 0; bh_charuuid.h)
#endif
  };
  Grow<Char, kMaxHostChars> chars;        // (OpenHoD: any number, each by its UUID)
  int npure;                              // pure <id> <script> <kind> <default> <export> (§14)
  Grow<PureDecl, 8> pure;
  int nmotions;                           // motion <template> <action> <anim> (bh_basemotions.h)
  struct Motion {
    char tmpl[17];
    int32_t action;
    uint32_t anim;
  };
  Grow<Motion, INT32_MAX> motions;        // (manifest_free; nmotions of them)
#ifdef HOD_FORK_HOST
  int32_t chapter;                        // chapter <n> (OpenHoD level scripts, bh_levelscript.h): -1 no line
  int nspawn;                             // spawn <record name | UUID> (OpenHoD run-time spawns, bh_spawn.h)
  Grow<SpawnLine, INT32_MAX> spawn;
  int nobjects;                           // object <x> <y> <class> <name> (a level script's, bh_stageorder.h)
  Grow<ObjectLine, INT32_MAX> objects;
#endif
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
// A Manifest's own memory (its enemy and preload lists); the Manifest itself is the caller's. Its deleter for a calloc'd one:
// manifest_delete. (manifest_parse starts it anew without freeing: parse into a fresh or freed Manifest.)
static void manifest_free(Manifest* m) {
  for (int i = 0; i < m->nenemies; i++) free(m->enemies[i].fields);
  free(m->enemies);
  m->enemies = nullptr, m->enemies_cap = m->nenemies = 0;
  free(m->preloads);
  m->preloads = nullptr, m->preloads_cap = m->npreloads = 0;
  m->motions.release();
  m->rows.release();
  m->items.release();
  m->data.release();
  m->chars.release();
  m->s.release();
  m->bin.release();
  m->pure.release();
  m->n = m->nbin = m->npure = 0;
  m->nmotions = m->nrows = m->nitems = m->ndata = m->nchars = 0;
#ifdef HOD_FORK_HOST
  m->spawn.release();
  m->nspawn = 0;
  m->objects.release();
  m->nobjects = 0;
#endif
}
static void manifest_delete(void* p) {
  if (p) manifest_free((Manifest*)p), free(p);
}
static bool manifest_parse(const char* text, size_t len, int engine_api, Manifest* m, char* why, size_t whyn) {
  memset(m, 0, sizeof *m);
  m->debug = -1;
  m->debug_store = -1;
  m->mod_version = -1;
#ifdef HOD_FORK_HOST
  m->chapter = -1;
#endif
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
#ifdef HOD_FORK_HOST
    if (k == 7 && !memcmp(ln, "chapter", 7)) {   // chapter <n> (OpenHoD: a level's own script, bh_levelscript.h)
      int32_t c = 0;
      bool num = vn >= 1 && vn <= 9;
      for (size_t i = 0; num && i < vn; i++) num = val[i] >= '0' && val[i] <= '9', c = c * 10 + (val[i] - '0');
      if (!num) {
        snprintf(why, whyn, "behaviour.txt line %d: chapter is a number of 1 to 9 digits", line_no);
        return false;
      }
      if (m->chapter >= 0) {
        snprintf(why, whyn, "behaviour.txt line %d: chapter given twice", line_no);
        return false;
      }
      m->chapter = c;
      continue;
    }
    if (k == 6 && !memcmp(ln, "object", 6)) {   // object <x> <y> <class> <name> (OpenHoD level scripts: hod.switch, bh_stageorder.h)
      ObjectLine o = {};
      uint32_t* const num[2] = {&o.x, &o.y};
      size_t at = 0;
      bool ok = true;
      for (uint32_t* out : num) {
        const size_t from = at;
        while (at < vn && val[at] >= '0' && val[at] <= '9' && at - from < 6) *out = *out * 10 + (uint32_t)(val[at++] - '0');
        ok = ok && at > from && at < vn && val[at] == ' ' && *out <= 0x1FFFF;
        at++;
      }
      const size_t from = ok ? at : vn;
      while (ok && at < vn && val[at] != ' ') at++;
      ok = ok && at > from && at - from < sizeof o.gimmick && at + 1 < vn && vn - at - 1 < sizeof o.name;
      if (!ok) {
        snprintf(why, whyn, "behaviour.txt line %d: not \"object <x> <y> <class> <name>\" (words 0-131071, a class of at most 23 and a name of at "
                 "most 160 bytes)", line_no);
        return false;
      }
      memcpy(o.gimmick, val + from, at - from);
      memcpy(o.name, val + at + 1, vn - at - 1);
      ObjectLine* one = m->objects.add();
      if (!one) {
        snprintf(why, whyn, "behaviour.txt line %d: no memory for an object line", line_no);
        return false;
      }
      *one = o;
      m->nobjects++;
      continue;
    }
    if (k == 5 && !memcmp(ln, "spawn", 5)) {   // spawn <record name | enemy UUID> (OpenHoD: hod.spawn_enemy, bh_spawn.h)
      bool ok = (vn >= 1 && vn <= 15) || vn == 36;
      for (size_t i = 0; ok && i < vn; i++) ok = (unsigned char)val[i] > 0x20 && (unsigned char)val[i] < 0x7F;
      if (!ok) {
        snprintf(why, whyn, "behaviour.txt line %d: spawn takes one enemy record name (1-15 letters) or UUID",
                 line_no);
        return false;
      }
      bool dup = false;
      for (int i = 0; i < m->nspawn && !dup; i++) dup = strlen(m->spawn[i].s) == vn && !memcmp(m->spawn[i].s, val, vn);
      if (dup) continue;
      SpawnLine* one = m->spawn.add();
      if (!one) {
        snprintf(why, whyn, "behaviour.txt line %d: no memory for a spawn line", line_no);
        return false;
      }
      memcpy(one->s, val, vn);   // (its end is there: a new row is all zero)
      m->nspawn++;
      continue;
    }
#endif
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
#ifdef HOD_FORK_HOST
    if (k == 8 && !memcmp(ln, "mod_uuid", 8)) {
      if (!store_hex32_ok(val, vn) || m->mod_uuid[0]) {
        snprintf(why, whyn, "behaviour.txt line %d: mod_uuid <32 lower-case hex digits>, once", line_no);
        return false;
      }
      memcpy(m->mod_uuid, val, 32);
      m->mod_uuid[32] = 0;
      continue;
    }
#endif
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
      for (int i = 0; i < m->ndata; i++)
        if (strlen(m->data[i].s) == vn && !memcmp(m->data[i].s, val, vn)) {
          snprintf(why, whyn, "behaviour.txt line %d: data name used twice", line_no);
          return false;
        }
      Manifest::Name* one = m->data.add();
      if (!one) {
        snprintf(why, whyn, "behaviour.txt: more than %d data files", m->ndata);
        return false;
      }
      memcpy(one->s, val, vn);   // (its end is there: a new row is all zero)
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
      PureDecl d;
      if (!manifest_pure(val, vn, m, &d, &e)) {
        snprintf(why, whyn, "behaviour.txt line %d: %s", line_no, e);
        return false;
      }
      PureDecl* to = m->pure.add();
      if (!to) {
        snprintf(why, whyn, "behaviour.txt: no memory for the pure lines");
        return false;
      }
      memcpy(to, &d, sizeof d);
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
        if (strlen(m->bin[i].s) == vn && !memcmp(m->bin[i].s, val, vn)) {
          snprintf(why, whyn, "behaviour.txt line %d: bin name used twice", line_no);
          return false;
        }
      Manifest::Name* bn = m->bin.add();
      if (!bn) {
        snprintf(why, whyn, "behaviour.txt: no memory for the bin lines");
        return false;
      }
      memcpy(bn->s, val, vn);   // (all zero behind it: Grow::add)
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
      for (int i = 0; i < m->nrows; i++)
        if (m->rows[i].kind == kd && m->rows[i].index == ix) {
          snprintf(why, whyn, "behaviour.txt line %d: row listed twice", line_no);
          return false;
        }
      Manifest::Row* one = m->rows.add();
      if (!one) {
        snprintf(why, whyn, "behaviour.txt: more than %d rows", m->nrows);
        return false;
      }
      one->kind = (int32_t)kd, one->index = (int32_t)ix, one->native = native;   // (its padding stays zero: manifest_change)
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
      Manifest::Motion* mo = m->motions.add();
      if (!mo) {
        snprintf(why, whyn, "behaviour.txt line %d: no memory for a motion line", line_no);
        return false;
      }
      memcpy(mo->tmpl, tmpl, tn + 1);
      mo->action = (int32_t)act;
      mo->anim = (uint32_t)anim;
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
      for (int i = 0; i < m->nitems; i++)
        if (m->items[i].type == ty && m->items[i].index == ix) {
          snprintf(why, whyn, "behaviour.txt line %d: item row listed twice", line_no);
          return false;
        }
      Manifest::Item* one = m->items.add();
      if (!one) {
        snprintf(why, whyn, "behaviour.txt: more than %d item rows", m->nitems);
        return false;
      }
      *one = {(int32_t)ty, (int32_t)ix};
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
#ifdef HOD_FORK_HOST   // (OpenHoD: the second word may be a character UUID, 36 characters: bh_charuuid.h)
      char uid[40] = {}, ut[37] = {};
      int got = sscanf(tmp, "%47s %39s %23s %c", name, uid, tmpl, &extra);
      bool by_uuid = bhfork::uuid_text(uid, strlen(uid), ut);
      if (by_uuid) seat = 0;
      else if (strlen(uid) < sizeof st) memcpy(st, uid, strlen(uid) + 1);
#else
      int got = sscanf(tmp, "%47s %7s %23s %c", name, st, tmpl, &extra);
#endif
      if (strlen(st) == 2 && st[0] >= '1' && st[0] <= '3' && st[1] >= '0' && st[1] <= '9') seat = (st[0] - '0') * 10 + (st[1] - '0');   // (decimal 10-39 only)
      size_t tn = strlen(tmpl);
      bool tmpl_ok = tn >= 1 && tn <= 16 && tmpl[0] >= 'a' && tmpl[0] <= 'z';
      for (size_t i = 1; i < tn && tmpl_ok; i++) tmpl_ok = (tmpl[i] >= 'a' && tmpl[i] <= 'z') || (tmpl[i] >= '0' && tmpl[i] <= '9');
      bool host_seat = seat >= kFirstHostSeat && seat < kFirstHostSeat + kMaxHostChars;
      bool bench_id = seat >= kFirstBenchId && seat <= kLastBenchId;   // (the roster's bench: roster.h)
#ifdef HOD_FORK_HOST
      host_seat = host_seat || by_uuid;
      if (got != 3 || !id_ok(name, strlen(name)) || !(host_seat || bench_id) || !tmpl_ok) {
        snprintf(why, whyn, "behaviour.txt line %d: character <name> <uuid | seat 12-15 | bench id 17-31> <template>",
                 line_no);
        return false;
      }
#else
      if (got != 3 || !id_ok(name, strlen(name)) || !(host_seat || bench_id) || !tmpl_ok) {
        snprintf(why, whyn, "behaviour.txt line %d: character <name> <seat 12-15 or bench id 17-31> <template>", line_no);
        return false;
      }
#endif
      for (int i = 0; i < m->nchars; i++)
#ifdef HOD_FORK_HOST
        if (!strcmp(m->chars[i].name, name) || (!by_uuid && m->chars[i].seat == seat) ||
            (by_uuid && !strcmp(m->chars[i].uuid, ut))) {
          snprintf(why, whyn, "behaviour.txt line %d: character name, uuid or seat listed twice", line_no);
          return false;
        }
#else
        if (!strcmp(m->chars[i].name, name) || m->chars[i].seat == seat) {
          snprintf(why, whyn, "behaviour.txt line %d: character name or seat listed twice", line_no);
          return false;
        }
#endif
      Manifest::Char* one = m->nchars < 0xFFFF ? m->chars.add() : nullptr;   // (Claim::char1 is 16 bits)
      if (!one) {
        snprintf(why, whyn, "behaviour.txt: more than %d characters", m->nchars);
        return false;
      }
      memcpy(one->name, name, strlen(name) + 1);
      memcpy(one->tmpl, tmpl, tn + 1);
      one->seat = (int)seat;
#ifdef HOD_FORK_HOST
      memcpy(one->uuid, by_uuid ? ut : "", by_uuid ? 37 : 1);
#endif
      m->nchars++;
      continue;
    }
    if ((k == 5 && !memcmp(ln, "enemy", 5)) || (k == 4 && !memcmp(ln, "shot", 4))) {   // enemy|shot <id> <slot hex> beside|instead
      bool shot = k == 4;
      char tmp[192], eid[48] = {}, mode[16] = {}, module[sizeof EnemyDecl::module + 1] = {};
      unsigned long slot = 0;
      if (vn >= sizeof tmp) vn = sizeof tmp - 1;
      memcpy(tmp, val, vn);
      tmp[vn] = 0;
      char extra = 0;
      int got = 0;
#ifdef HOD_FORK_HOST   // (OpenHoD: ... <id> module <guest path> beside|instead, T-recomp-fork-enemy-slots step 6)
      static_assert(sizeof module == 97, "the %96s below");
      got = sscanf(tmp, "%47s module %96s %15s %c", eid, module, mode, &extra);
      if (got < 2) module[0] = 0;
#endif
      if (!module[0]) got = sscanf(tmp, "%47s %lx %15s %c", eid, &slot, mode, &extra);
      bool instead = !strcmp(mode, "instead");
      if (got != 3 || !id_ok(eid, strlen(eid)) || !(module[0] ? enemy_module_ok(module, shot) : enemy_slot_ok((uint32_t)slot)) ||
          (!instead && strcmp(mode, "beside"))) {
        if (module[0])
          snprintf(why, whyn, "behaviour.txt line %d: %s <id> module dll/%s/<lower-case name>.dll beside|instead", line_no,
                   shot ? "shot" : "enemy", shot ? "shot" : "enemy");
        else
          snprintf(why, whyn, "behaviour.txt line %d: %s <id> <clone slot 86000000-87F00000 or 89F00000-8BE00000> beside|instead", line_no,
                   shot ? "shot" : "enemy");
        return false;
      }
      if (m->nenemies >= m->enemies_cap) {   // (the list grows)
        int cap = m->enemies_cap ? 2 * m->enemies_cap : 8;
        EnemyDecl* n = cap > m->enemies_cap ? (EnemyDecl*)realloc(m->enemies, sizeof(EnemyDecl) * (size_t)cap) : nullptr;
        if (!n) {
          snprintf(why, whyn, "behaviour.txt: no memory for its enemy and shot lines");
          return false;
        }
        memset(n + m->enemies_cap, 0, sizeof(EnemyDecl) * (size_t)(cap - m->enemies_cap));
        m->enemies = n, m->enemies_cap = cap;
      }
      for (int i = 0; i < m->nenemies; i++)
        if (!strcmp(m->enemies[i].id, eid) || (slot && m->enemies[i].slot == (uint32_t)slot) ||
            (module[0] && !strcmp(m->enemies[i].module, module))) {
          snprintf(why, whyn, "behaviour.txt line %d: enemy/shot id or %s listed twice", line_no, module[0] ? "module" : "slot");
          return false;
        }
      memcpy(m->enemies[m->nenemies].id, eid, strlen(eid) + 1);
      m->enemies[m->nenemies].slot = (uint32_t)slot;
      memcpy(m->enemies[m->nenemies].module, module, strlen(module));   // (the record is zero filled; a reload compares bytes)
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
      char tmp[128], eid[48] = {}, cat[24] = {}, sid[48] = {};
      if (vn >= sizeof tmp) vn = sizeof tmp - 1;
      memcpy(tmp, val, vn);
      tmp[vn] = 0;
      char extra = 0;
#ifdef HOD_FORK_HOST   // (OpenHoD: or preload <enemy id> shot <shot line's id>, T-recomp-fork-enemy-slots step 6)
      int got = sscanf(tmp, "%47s %23s %47s %c", eid, cat, sid, &extra);
      static const char kOrShot[] = ", or preload <enemy id> shot <the id of one of the mod's shot lines>";
#else
      int got = sscanf(tmp, "%47s %23s %23s %c", eid, cat, sid, &extra);
      static const char kOrShot[] = "";
#endif
      if (got != 3) {
        snprintf(why, whyn, "behaviour.txt line %d: preload <enemy id> <category 0-11> <shot id 0-0xFFFF>%s", line_no, kOrShot);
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
      ShotPreload p;
      if (!enemy_preload_parse(&m->enemies[e], e, m->preloads, m->npreloads, cat, sid, &p, w, sizeof w)) {
        snprintf(why, whyn, "behaviour.txt line %d: %s", line_no, w);
        return false;
      }
      if (m->npreloads >= m->preloads_cap) {   // (the list grows)
        int cap = m->preloads_cap ? 2 * m->preloads_cap : 8;
        ShotPreload* n = cap > m->preloads_cap ? (ShotPreload*)realloc(m->preloads, sizeof(ShotPreload) * (size_t)cap) : nullptr;
        if (!n) {
          snprintf(why, whyn, "behaviour.txt line %d: no memory", line_no);
          return false;
        }
        m->preloads = n, m->preloads_cap = cap;
      }
      m->preloads[m->npreloads++] = p;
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
    ManifestScript* sc = m->s.add();
    if (!sc) {
      snprintf(why, whyn, "behaviour.txt: no memory for the scripts");
      return false;
    }
    sc->kind = kind;
    memcpy(sc->id, val, vn);   // (all zero behind it: Grow::add)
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
        if (!strcmp(m->pure[j].id, o.path) && m->pure[j].kind == kPurePath) o.path_fn = j;
      if (o.path_fn < 0) {
        snprintf(why, whyn, "behaviour.txt: shot %s: option path: no pure line of kind shot_path has id %s",
                 m->enemies[i].id, o.path);
        return false;
      }
    }
  }
  for (int i = 0; i < m->npreloads; i++) {   // (a preload line may name a shot line below it)
    ShotPreload& p = m->preloads[i];
    for (int j = 0; p.name[0] && j < m->nenemies && p.shot < 0; j++)
      if (m->enemies[j].shot && !strcmp(m->enemies[j].id, p.name)) p.shot = j;
    if (p.name[0] && p.shot < 0) {
      snprintf(why, whyn, "behaviour.txt: enemy %s: preload shot %s: the mod has no shot line of that id", m->enemies[p.enemy].id, p.name);
      return false;
    }
  }
  if (!m->n) {
    snprintf(why, whyn, "behaviour.txt: no scripts");
    return false;
  }
#ifdef HOD_FORK_HOST
  // (a level script loads again at every start of its chapter: only what a reload makes again may be in it; rows,
  //  items, enemies, characters, pure functions and motions are made once per start and belong to a mod)
  if (m->nobjects && m->chapter < 0) {
    snprintf(why, whyn, "behaviour.txt: object lines are for a level script (a chapter line)");
    return false;
  }
  if (m->chapter >= 0 && (m->nrows || m->nitems || m->nenemies || m->nchars || m->npure || m->nmotions)) {
    snprintf(why, whyn, "behaviour.txt: a level script (chapter line) has only script, data, bin, debug and store "
                        "lines");
    return false;
  }
#endif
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
  lm->mod.grants.release();
  lm->mod.preloads.key.release();
#ifdef HOD_FORK_HOST
  lm->spawn.release();
  lm->nspawn = 0;
  lm->objects.release();
  lm->nobjects = 0;
#endif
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
  timers_free(lm->mod.timers, lm->mod.mem);
  free(lm->mod.sounds);
  lm->wasm.reset(), lm->wasm_bytes.reset(), lm->wasm_id.reset(), lm->wasm_len.reset();
  free(lm->mod.sprites);   // (bh_draw_api.h sprite_add)
  for (int i = 0; i < lm->mod.nchars; i++) lm->mod.chars[i].motions.release(), lm->mod.chars[i].hurt.release(), lm->mod.chars[i].held.release();
  lm->mod.tex.release();
  free(lm->mod.chars);
  lm->mod.chars = nullptr, lm->mod.nchars = 0;
  store_free(lm->mod.store);
  lm->mod.store = nullptr;
  for (DrawList& d : lm->mod.draws)   // (no reader left: the mods are freed only after the game is done with them)
    for (DrawBuf*& b : d.buf)
      drawbuf_free(b), b = nullptr;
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
#ifdef HOD_FORK_HOST
  lm->level_chapter = -1;
#endif
  wchar_t path[1300];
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
  // (on the heap; its enemy list too: each declaration with its 32 field lines is ~2.8 KB)
  std::unique_ptr<Manifest, void (*)(void*)> man_p((Manifest*)calloc(1, sizeof(Manifest)), &manifest_delete);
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
  lm->mod.api = man.api;
#ifdef HOD_FORK_HOST
  lm->level_chapter = man.chapter;
  lm->spawn.release();
  lm->spawn = man.spawn, lm->nspawn = man.nspawn;   // (the mod's from here: loaded_free)
  man.spawn = {}, man.nspawn = 0;
  lm->objects.release();
  lm->objects = man.objects, lm->nobjects = man.nobjects;
  man.objects = {}, man.nobjects = 0;
#endif
  if (lm->mod.debug) {   // (debug mode: the debug-font art for hod.debug.box/line/point/text/watch, bh_debugdraw.h; the
    // Mod Loader serves it then. One of the mod's sprites; none left: the calls return false, one line)
    int id = sprite_add(lm->mod, kDebugArtPath, sizeof kDebugArtPath - 1, nullptr, 0);
    if (id > 0) lm->mod.dbg_art = (int16_t)id;
    else mod_log(lm->mod, "debug draws off: no sprite left for the debug art");
  }
#ifdef HOD_FORK_HOST
  memcpy(lm->mod.uuid, man.mod_uuid[0] ? man.mod_uuid : man.uuid, sizeof lm->mod.uuid);
  lm->mod.own_uuid = man.mod_uuid[0] != 0;
#endif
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
#ifdef HOD_FORK_HOST   // (OpenHoD: a character UUID is one mod's)
    for (int o = 0; man.chars[i].uuid[0] && o < g_nmods; o++)
      for (int k = 0; g_mods[o] && o != index && k < g_mods[o]->mod.nchars; k++)
        if (!strcmp(g_mods[o]->mod.chars[k].uuid, man.chars[i].uuid)) {
          snprintf(why, sizeof why, "character %s: uuid %s is also another mod's character", man.chars[i].name,
                   man.chars[i].uuid);
          load_refuse(lm, why);
          return lm;
        }
#endif
    int s = man.chars[i].seat - kFirstHostSeat;
#ifdef HOD_FORK_HOST   // (OpenHoD: a UUID character holding the seat now is no conflict: the sync seats both)
    if (s >= 0 && s < kMaxHostChars && g_seat_mod[s] >= 0 && g_seat_mod[s] < g_nmods && g_mods[g_seat_mod[s]])
      for (int k = 0; k < g_mods[g_seat_mod[s]]->mod.nchars; k++)
        if (g_mods[g_seat_mod[s]]->mod.chars[k].seat == man.chars[i].seat && g_mods[g_seat_mod[s]]->mod.chars[k].uuid[0])
          s = -1;
#endif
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
  if (man.nchars && !(lm->mod.chars = static_cast<HostChar*>(calloc((size_t)man.nchars, sizeof(HostChar))))) {
    load_refuse(lm, "no memory for its characters");
    return lm;
  }
  for (int i = 0; i < man.nchars; i++) {
#ifdef HOD_FORK_HOST
    if (man.chars[i].seat >= kFirstHostSeat && man.chars[i].seat < kFirstBenchId) {   // (OpenHoD: a UUID line has none)
#else
    if (man.chars[i].seat < kFirstBenchId) {   // (a benched one takes a seat only through the roster: char_swap)
#endif
      g_seat_mod[man.chars[i].seat - kFirstHostSeat] = index;
      lm->mod.char_seats |= (uint16_t)(1u << man.chars[i].seat);
    }
    memcpy(lm->mod.chars[i].name, man.chars[i].name, sizeof man.chars[i].name);
    memcpy(lm->mod.chars[i].tmpl, man.chars[i].tmpl, sizeof man.chars[i].tmpl);
    lm->mod.chars[i].seat = man.chars[i].seat;
#ifdef HOD_FORK_HOST   // (OpenHoD: seated by char_uuid_sync once its UUID has a run id)
    memcpy(lm->mod.chars[i].uuid, man.chars[i].uuid, sizeof man.chars[i].uuid);
    lm->mod.chars[i].fork_home = man.chars[i].seat;
    if (man.chars[i].uuid[0]) bhfork::g_uuid_chars.fetch_add(1), bhfork::g_dirty.store(true);
    else bhfork::g_seat_lines.fetch_add(1), bhfork::g_dirty.store(true);
#endif
    char_line_init(lm->mod.chars[i], why, sizeof why);   // (its template: checked above)
  }
  lm->mod.nchars = man.nchars;
  if (man.nchars) mod_log(lm->mod, "%d host character(s): its claims reach only their seats' players", man.nchars);
#ifdef HOD_FORK_HOST
  for (int i = 0; i < man.nchars; i++)
    if (man.chars[i].uuid[0])
      mod_log(lm->mod, "character %s: uuid %s (host %s): its seat is the run id the game gives it", man.chars[i].name,
              man.chars[i].uuid, man.chars[i].tmpl);
#endif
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
  // declared enemies: their slots or modules tied to this mod before any script runs (one another mod declared refuses it;
  // they stay declared if the mod fails later: its enemies then run the template's own code)
  for (int i = 0; i < man.nenemies; i++) {
    const EnemyDecl& e = man.enemies[i];
    int other = e.module[0] ? enemy_decl_of_path(e.module) : enemy_decl_of_addr(e.slot);
    if (other >= 0 && e.module[0]) {
      snprintf(why, sizeof why, "%s %s: %s is also another mod's enemy or shot", e.shot ? "shot" : "enemy", e.id, e.module);
      load_refuse(lm, why);
      return lm;
    }
    if (other >= 0) {
      snprintf(why, sizeof why, "%s %s: slot %08X is also another mod's enemy or shot", man.enemies[i].shot ? "shot" : "enemy",
               man.enemies[i].id,
               (unsigned)man.enemies[i].slot);
      load_refuse(lm, why);
      return lm;
    }
  }
  // (no count across the mods: the table grows. Room for all of them first, so a mod is
  //  declared whole or not at all)
  const int first_decl = g_nenemy_decls.load();
  for (int i = 0; i < man.nenemies; i++)
    if (!g_enemy_decls.at((size_t)(first_decl + i))) {
      load_refuse(lm, "no memory for its enemy and shot declarations");
      return lm;
    }
  for (int i = 0; i < man.npreloads; i++)
    if (!g_enemy_preloads.at((size_t)g_nenemy_preloads + (size_t)i)) {
      load_refuse(lm, "no memory for its preload lines");
      return lm;
    }
  int nfield_lines = 0;
  for (int i = 0; i < man.nenemies; i++) {
    EnemyDecl& d = *g_enemy_decls.at((size_t)(first_decl + i));
    free(d.fields);   // (of a table that was started again)
    d = man.enemies[i];
    man.enemies[i].fields = nullptr, man.enemies[i].fields_cap = 0;   // (the declaration's now)
    d.mod = index;
    nfield_lines += d.nfields;
    d.first_preload = g_nenemy_preloads, g_nenemy_preloads += d.npreload;   // (its lines' places, filled next)
    d.npreload = 0;
  }
  for (int i = 0; i < man.npreloads; i++) {
    const ShotPreload& p = man.preloads[i];
    EnemyDecl& d = *g_enemy_decls.at((size_t)(first_decl + p.enemy));
    ShotPreload& to = *g_enemy_preloads.at((size_t)d.first_preload + (size_t)d.npreload++);
    to = p;
    if (p.shot >= 0) to.shot = first_decl + p.shot;
  }
  g_nenemy_decls.store(first_decl + man.nenemies);   // (published after the elements are written)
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
  wchar_t path[1300];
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
    if (_snwprintf_s(path, _countof(path), _TRUNCATE, L"%s\\%S.json", dir, man.data[i].s) < 0) {
      snprintf(why, whyn, "the mod's folder path is too long");
      ok = false;
      break;
    }
    rr = src_read(lm, path, man.data[i].s, "json", kDataMaxBytes - lm->mod.data->src_bytes, &buf, &len);
    if (rr != READ_OK) {
      if (rr == READ_TOO_BIG) snprintf(why, whyn, "%s.json: the data is over 4 MB in all", man.data[i].s);
      else snprintf(why, whyn, "%s.json %s", man.data[i].s, read_text(rr));
      ok = false;
      break;
    }
    ok = data_add(lm->mod.data, man.data[i].s, buf, len, why, whyn);
    free(buf);
  }
  // binary files: read as they are (≤32 MB in all, outside the mod's 16 MB)
  if (ok && man.nbin && !(lm->mod.bins = bins_new())) {
    snprintf(why, whyn, "no memory for the binary data");
    ok = false;
  }
  for (int i = 0; i < man.nbin && ok; i++) {
    if (_snwprintf_s(path, _countof(path), _TRUNCATE, L"%s\\%S.bin", dir, man.bin[i].s) < 0) {
      snprintf(why, whyn, "the mod's folder path is too long");
      ok = false;
      break;
    }
    rr = read_file(path, kBinMaxBytes - lm->mod.bins->total, &buf, &len);
    if (rr != READ_OK) {
      if (rr == READ_TOO_BIG) snprintf(why, whyn, "%s.bin: the binary data is over 32 MB in all", man.bin[i].s);
      else snprintf(why, whyn, "%s.bin %s", man.bin[i].s, read_text(rr));
      ok = false;
      break;
    }
    if (!bins_add(lm->mod.bins, man.bin[i].s, buf, len)) {
      free(buf);
      snprintf(why, whyn, "%s.bin: the binary data is over 32 MB in all", man.bin[i].s);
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
  Grow<ScriptSrc, 16> src = {};
  Grow<uint8_t*, 16> texts = {};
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
    if (!src.reserve(src.n + 1) || !texts.reserve(texts.n + 1)) {
      free(buf);
      snprintf(why, whyn, "no memory for the scripts");
      ok = false;
      break;
    }
    *texts.add() = buf;
    *src.add() = {man.s[i].id, (const char*)buf, len};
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
#ifdef HOD_FORK_HOST
    fork_lua_wants(buf, len);
#endif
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
    } else if (!lm_load(lm->lua, src.p, nlua)) {
      snprintf(why, whyn, "a Lua script failed at load%s%s", lm->lua->last_error[0] ? ": " : "",
               lm->lua->last_error);
      ok = false;
    }
  }
  for (uint8_t* t : texts) free(t);   // (after load: require answers from hod.loaded)
  texts.release();
  src.release();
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
    size_t wn = (size_t)lm->nwasm;
    if (!lm->wasm.at(wn) || !lm->wasm_bytes.at(wn) || !lm->wasm_len.at(wn) || !lm->wasm_id.at(wn)) {
      free(buf);
      snprintf(why, whyn, "no memory for %s.wasm", man.s[i].id);
      ok = false;
      break;
    }
    int w = lm->nwasm++;
    lm->wasm_bytes[w] = buf;
    lm->wasm_len[w] = (uint32_t)len;
    snprintf(lm->wasm_id[w].s, sizeof lm->wasm_id[w].s, "%s", man.s[i].id);
    WasmMod* nw = wm_load(&lm->mod, buf, (uint32_t)len, api_link_wasm, nullptr, !man.s[i].nocompile);
#ifdef HOD_FORK_HOST
    bool no_room = false;   // (before the slot has it: a reload's hooks never see it without its characters)
    if (nw && lm->mod.api >= 2) nw->who = script_owners(lm->mod, man.s[i].id, &no_room);   // (bh_values_events.h)
#endif
    if (nw) lm->wasm[w] = nw;   // (a reload: the slot keeps the old closed module unless a new one loaded, never null)
#ifdef HOD_FORK_HOST
    if (no_room) {
      snprintf(why, whyn, "no memory for %s.wasm's characters", man.s[i].id);
      ok = false;
      break;
    }
#endif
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
    Grow<PureScript, 16> sc = {};
    for (int w = 0; w < lm->nwasm; w++) {
      bool may = true;
      for (int i = 0; i < man.n; i++)
        if (man.s[i].kind == SK_WASM && !strcmp(man.s[i].id, lm->wasm_id[w].s)) may = !man.s[i].nocompile;
      PureScript* s = sc.add();
      if (!s) {
        snprintf(why, whyn, "no memory for its pure functions");
        ok = false;
        break;
      }
      *s = {lm->wasm_id[w].s, lm->wasm_bytes[w], lm->wasm_len[w], may};
    }
    lm->pure = new PureSet();
    if (ok && !pure_load(lm->mod, *lm->pure, man.pure.p, man.npure, sc.p, (int)sc.n, false, why, whyn)) ok = false;
    sc.release();
  }
  if (ok && lm->mod.nchars && !char_check_declared(lm->mod, why, whyn)) ok = false;
  if (ok && lm->mod.off.load()) {
    snprintf(why, whyn, "turned off while loading");
    ok = false;
  }
  return ok;
}

#ifdef HOD_FORK_HOST
// Mod m's number in its messages (bh_net.h net_mod_tag): its id's hash, or the next one no mod of mods[0..n) has
static void net_tag_give(Mod& m, LoadedMod* const* mods, int n) {
  uint32_t t = net_id_tag(m);
  for (int i = 0; i < n; i++)
    if (mods[i] && net_mod_tag(mods[i]->mod) == t) {
      t = 0x8000u | ((t + 1) & 0x7FFF);
      i = -1;   // (all of them again; there are far fewer mods than the 32,768 numbers)
    }
  m.net_tag = (uint16_t)t;
}
#endif

// Reads HOD_BEHAVIOUR and HOD_FEATURE_DATA and loads every listed mod in order. Returns the number loaded (on).
#ifdef HOD_FORK_HOST
// kinds\game_names.txt (the Mod Loader writes it at a start with an api 2 mod): the "game:" names of hod.item and
// hod.character (src/hod/behaviour/bh_values.h). No file: no game: name is found
template <class Say>
static void game_names_load(const wchar_t* data, Say say) {
  bhfork::game_names() = {};
  wchar_t path[1300];
  if (_snwprintf_s(path, _countof(path), _TRUNCATE, L"%s\\kinds\\game_names.txt", data) < 0) return;
  uint8_t* buf = nullptr;
  size_t len = 0;
  ReadResult r = read_file(path, UINT32_MAX, &buf, &len);
  if (r == READ_MISSING) return;
  std::string why;
  if (r != READ_OK) say("behaviour: game_names.txt %s: no game: name is known", read_text(r));
  else if (!bhfork::game_names_parse((const char*)buf, len, &why)) say("behaviour: game_names.txt: %s: no game: name is known", why.c_str());
  free(buf);
}
#endif
// HOD_BEHAVIOUR, whatever its length
static std::string mods_value() {
  std::string v;
  for (DWORD n = GetEnvironmentVariableA("HOD_BEHAVIOUR", nullptr, 0); n;) {   // (n: the size with its 0)
    v.resize(n);
    DWORD got = GetEnvironmentVariableA("HOD_BEHAVIOUR", v.data(), n);
    if (got < n) {
      v.resize(got);
      return v;
    }
    n = got;   // (it grew meanwhile)
  }
  return {};
}
// HOD_BEHAVIOUR=@mods.txt: the ids are in HOD_FEATURE_DATA\behaviour\mods.txt, a line each (for a list longer than an
// environment variable can be). False: no list, said.
template <class Say>
static bool mods_list_file(const wchar_t* data, std::string* list, Say say) {
  size_t end = list->find_last_not_of(" \t");
  if (list->compare(0, end + 1, "@mods.txt")) {
    say("behaviour: HOD_BEHAVIOUR names a list other than @mods.txt: no mods loaded");
    return false;
  }
  if (!data) {
    say("behaviour: HOD_FEATURE_DATA not given: no mods loaded");
    return false;
  }
  wchar_t path[1300];
  uint8_t* buf = nullptr;
  size_t len = 0;
  ReadResult r = _snwprintf_s(path, _countof(path), _TRUNCATE, L"%s\\behaviour\\mods.txt", data) < 0
                     ? READ_MISSING : read_file(path, UINT32_MAX, &buf, &len);
  if (r != READ_OK) {
    say("behaviour: the list behaviour\\mods.txt %s: no mods loaded", read_text(r));
    return false;
  }
  size_t bom = len >= 3 && !memcmp(buf, "\xEF\xBB\xBF", 3) ? 3 : 0;
  list->assign((const char*)buf + bom, len - bom);
  free(buf);
  return true;
}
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
  g_heard_changed = heard_changed_mod;
  g_rows.clear();   // (this start's added rows)
  g_item_rows.clear();   // (and added item rows)
  g_nenemy_decls = 0, g_nenemy_preloads = 0;   // (and declared enemies)
  for (int& m : g_seat_mod) m = -1;   // (and host seats)
#ifdef HOD_FORK_HOST
  bhfork::g_uuid_chars.store(0), bhfork::g_seat_lines.store(0), bhfork::g_dirty.store(true);
#endif
  g_store_nmods = 0;    // (and stores)
  std::string list = mods_value();
  if (list.empty()) return 0;
  wchar_t data[1100];
  DWORD dn = GetEnvironmentVariableW(L"HOD_FEATURE_DATA", data, _countof(data));
  bool have_data = dn && dn < _countof(data);
  while (have_data && dn > 3 && (data[dn - 1] == L'\\' || data[dn - 1] == L'/')) data[--dn] = 0;
  g_load_api = engine_api;
  if (have_data) memcpy(g_feature_dir, data, (dn + 1) * sizeof(wchar_t));
  else g_feature_dir[0] = 0;
  if (list[0] == '@' && !mods_list_file(have_data ? data : nullptr, &list, say)) return 0;
  int loaded = 0, listed = 0;
  bool stores_booted = false;
#ifdef HOD_FORK_HOST
  if (have_data) game_names_load(data, say);
#endif
  for (size_t p = 0, next; p < list.size(); p = next) {   // (ids by commas; the list file has a line each)
    size_t e = list.find_first_of(",\r\n", p);
    size_t len = (e == std::string::npos ? list.size() : e) - p;
    const char* id = list.c_str() + p;
    next = e == std::string::npos ? list.size() : e + 1;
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
    wchar_t dir[1300];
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
#ifdef HOD_FORK_HOST
    net_tag_give(lm->mod, g_mods, g_nmods);
    if (net_mod_tag(lm->mod) != net_id_tag(lm->mod))
      mod_log(lm->mod, "net: another mod's id has the same hash: its messages have the number %u", lm->mod.net_tag & 0x7FFF);
#endif
    g_mods[g_nmods++] = lm;
    heard_publish(lm);
    for (int s = 0; lm->mod.store && s < g_store_nmods; s++)   // (one store per uuid: a second mod with it gets none)
      if (!memcmp(g_store_mods[s]->store->uuid, lm->mod.store->uuid, 33)) {
        mod_log(lm->mod, "store: uuid %s is also %s's: this mod's store is off", lm->mod.store->uuid, g_store_mods[s]->id);
        store_free(lm->mod.store);
        lm->mod.store = nullptr;
      }
    if (lm->mod.store)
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
      if (g_mods[i]->mod.chars[k].seat >= kFirstBenchId && g_mods[i]->mod.chars[k].seat <= kLastBenchId)
        say("behaviour: %s: character %s waits on the bench (id %d)", g_mods[i]->mod.id, g_mods[i]->mod.chars[k].name,
            g_mods[i]->mod.chars[k].seat);
  g_start_nsprites = g_nsprites.load();
#ifdef HOD_FORK_HOST
  level_boot(sink);   // (bh_levelscript.h: level scripts sleep until a stage of their chapter)
  stage_objects_publish();   // (bh_stageorder.h)
  spawn_lines_publish();   // (bh_spawn.h: after level_boot, which marks the level scripts that failed)
#endif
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
#ifdef HOD_FORK_HOST
  bhfork::g_dirty.store(true);   // (OpenHoD: the seat lines' homes follow the swap at the next sync)
#endif
  return true;
}

#ifdef HOD_FORK_HOST
// OpenHoD (src/hod/behaviour/bh_charuuid.h): the UUID characters' seats (their run ids now), the seat lines displaced
// while a UUID character holds their seat; a new run id gets its seat index; g_seat_mod follows.
// Cheap when nothing changed (char_of_seat and features.h's p.character call it every lookup). One sync at a time.
static void char_uuid_sync() {
  if (!bhfork::sync_due()) return;
  static SRWLOCK lk = SRWLOCK_INIT;
  if (!TryAcquireSRWLockExclusive(&lk)) return;   // (another thread syncs: this lookup reads the seats as they are)
  uint32_t gen = bhfork::g_run_generation ? bhfork::g_run_generation() : 0;
  bhfork::g_dirty.store(false);
  static std::vector<bhfork::SyncChar> cs;   // (under lk)
  int n = 0, nm = g_nmods;
  cs.clear();
  for (int i = 0; i < nm; i++) {
    for (int k = 0; g_mods[i] && k < g_mods[i]->mod.nchars; k++) {
      HostChar& c = g_mods[i]->mod.chars[k];
      if (!c.uuid[0] && c.seat >= kFirstHostSeat && c.seat < kFirstHostSeat + kMaxHostChars) c.fork_home = c.seat;
      cs.push_back({i, c.uuid, c.fork_home, c.seat});
    }
  }
  static int seat_mod[kHostSeats];   // (under lk)
  bhfork::sync_seats(cs.data(), (int)cs.size(), seat_mod, kHostSeats);
  for (int i = 0; i < nm; i++) {
    for (int k = 0; g_mods[i] && k < g_mods[i]->mod.nchars; k++, n++) {
      HostChar& c = g_mods[i]->mod.chars[k];
      if (c.seat == cs[n].seat) continue;
      if (c.uuid[0])
        mod_log(g_mods[i]->mod, "character %s (uuid %s) %s seat %d", c.name, c.uuid, cs[n].seat ? "takes" : "leaves",
                cs[n].seat ? cs[n].seat : c.seat);
      else
        mod_log(g_mods[i]->mod, "character %s %s seat %d%s", c.name, cs[n].seat ? "gets back" : "leaves",
                cs[n].seat ? cs[n].seat : c.seat, cs[n].seat ? "" : ": a UUID character's run id is that seat now");
      c.seat = cs[n].seat;
    }
  }
  for (int s = 0; s < seat_count(); s++) g_seat_mod[s] = seat_mod[s];   // (the rest: no seat yet, still -1)
  bhfork::g_synced_gen.store(gen);
  ReleaseSRWLockExclusive(&lk);
}
#endif

}  // namespace bh
