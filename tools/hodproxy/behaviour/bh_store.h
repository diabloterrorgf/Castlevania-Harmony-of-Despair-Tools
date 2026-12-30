// bh_store.h: mod save data (spec v0.22, docs/research/behaviour_api/MOD_SAVE_DATA_DESIGN.md; the Mod Loader side is
// tools/hodlib/modstores.py). One key-value store per behaviour mod per game profile, next to the game save:
//   <root>\hodmods\<uuid32>-SAVES\<XUID>\store.json (debug: ...-SAVES\debug\<XUID>\), keyed by the mod's UUID.
// Inputs (the start, v0.22 A): <HOD_FEATURE_DATA>\behaviour\stores.txt ("format 1", "root <path>", "tools <version>",
// UTF-8) and each mod's behaviour.txt lines uuid / store_from / debug_store / mod_version (bh_loader.h). The
// NUL-terminated marks kStoreMark ("hodstores 1"), kStoreMark2 ("hodstores 2": the version guard below) and kStoreMark3
// ("hodstores 3": the 1 MB / 16,384-key caps, CHARACTER_ROSTER_DESIGN §4) tell the Mod Loader that this build reads them
// (it writes them only then).
//
// The version guard (spec v0.24, MOD_SAVE_DATA_DESIGN §3.4): every write stamps the header's mod_version with the
// mod's own (R, the mod_version line; 0 without one). At load, a store whose stamp S (store.json's or the .bak's,
// whichever was used; missing = 0) is above R is read-only for the start: status "newer_mod", writes refused with
// "newer mod version", flush() false; reads stay. A store_from source's stamp is never compared.
//
// Paths: built here only from checked parts (the root from stores.txt, a 32-hex uuid, the 16-hex XUID, fixed names);
// nothing from a script or a data file reaches the file system. The proxy writes nowhere else.
//
// The lock (v0.22 B): <root>\hodmods\store.lock opened with no sharing by a boot worker (5 s of retries), held to the
// end of the process; store.lock.info notes the game. Not got: every store read-only and never ready ("in_use").
//
// Timing (v0.22 D; hooks in features.h, all fail-closed):
//   - the game's save request (8259E7B8, op 2, game thread): store_on_request serializes every changed store's
//     committed state into a pending snapshot;
//   - the game's write (8259CC08, the job-pool worker): store_on_written writes the snapshots after the game's file
//     when the game's result is 0; a write that made a new save (+0xE8 was 0) first sets every mod's live folder
//     aside (<XUID>.old-<date>) and starts those stores empty ("new");
//   - the game's load (8259CF98 return, result 0, the worker): store_on_loaded reads every store and marks the
//     event `store("loaded")` pending; bh_events.h delivers it at the next game-thread point (a menu frame or
//     stage_start), and the store is ready from then on;
//   - the title's constructor (8247FE00): store_on_title drops unwritten changes; not ready until the next load.
//   - hod.store.flush() (bh_store_api.h): a synchronous write in stage_end / menu handlers, ≤1 per 10 s per mod.
//
// Root and XUID (decided 2026-11-30, recorded in the spec's STATUS): the save's root is the game's own
// --user_data_root (its command line; without one Documents\harmonyrecomp, as the runtime), compared with stores.txt's
// root after GetFullPathNameW, case-insensitively; the XUID is the profile folder under it that holds
// 58410A7A\00000001\dchd_savedata\savedata.dat (the SDK's fixed profile B13EBABEBABEBABE first, else the only one).
// the older PC build has one profile per run (design §8b.2), so this is the save the game opened; it never asks XamUserGetXUID.
//
// Transactions (v0.22 D): a mod's entries (bh_lua.h lm_call, bh_wasm.h wm_call_fn) open one; nested same-mod entries
// join it; the outermost end commits, or rolls back when any of them failed. The committed state is what a snapshot
// takes (a snapshot during an open transaction takes the state before it). flush() commits the transaction so far.
//
// A replay (OpenHoD: store_hold at its start, store_release after its stage_end's handlers): the scripts run and may
// write, but a recording is no progress. The state at the start is put aside and comes back at the end; nothing of the
// replay reaches the disk. The game does the same with its own save model.
//
// Locks: each store's SRW lock guards its maps and flags (taken by the mod's own entries under the mod lock, and by
// the hooks without it); g_store.io serializes the file writes; nothing here runs a script or raises.
#pragma once
#include <windows.h>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include "bh_mod.h"
#include "bh_data.h"

namespace bh {

static const char kStoreMark[] = "hodstores 1";   // (the Mod Loader looks for these bytes: modstores.PROXY_MARK)
static const char kStoreMark2[] = "hodstores 2";  // (... and these: modstores.PROXY_MARK2, the mod_version lines)
static const char kStoreMark3[] = "hodstores 3";  // (... and these: modstores.PROXY_MARK3, the 1 MB / 16,384-key caps)
static const int32_t kStoreModVersionMax = 1000000;

enum StoreStatus : uint8_t { SS_OK = 0, SS_NEW, SS_BACKUP, SS_LOST, SS_NEWER, SS_DEBUG, SS_OFF, SS_IN_USE, SS_NEWER_MOD };
static const char* const kStoreStatusNames[] = {"ok",    "new", "backup", "lost",     "newer",
                                                "debug", "off", "in_use", "newer_mod"};

static const uint32_t kStoreMaxBytes = 1048576;   // serialized data (v0.22 C: 64 KB; 1 MB from hodstores 3)
static const int kStoreMaxKeys = 16384;            // (v0.22 C: 1,024; 16,384 from hodstores 3)
static const size_t kStoreKeyMax = 64;
static const size_t kStoreStrMax = 4096;
#ifdef HOD_FORK_HOST   // (OpenHoD: any number in one table: the 1 MB of the whole store is the bound)
static const int kStoreTableMax = INT32_MAX;
#else
static const int kStoreTableMax = 256;
#endif
static const size_t kStoreFileMax = 1048576 + 4096;   // a whole store.json (modstores.FILE_MAX)
static const int kStoreMaxFrom = 4;
static const uint64_t kStoreFlushMs = 10000;
static const size_t kStoresTxtLineMax = 1024;
static const int kStoreNodeCost = 8;   // instructions per key or table entry, and per 64 bytes (v0.21 C)
static const uint32_t kStoreSaveSize = 15104;
static const char kStoreSdkXuid[] = "B13EBABEBABEBABE";   // (the SDK's fixed offline profile, design §8b.2)

// A value's canonical JSON text, shared between the live map and a transaction's saved copy (counted references,
// changed only under the store's exclusive lock)
struct StoreText {
  int ref;
  uint32_t len;
  char b[1];
};
struct StoreEntry {
  StoreText* v;
  uint8_t klen;
  char key[kStoreKeyMax];
};
struct StoreMap {   // entries sorted by key (bytewise)
  StoreEntry* e;
  int n, cap;
  uint32_t bytes;     // the serialized data line's length
  int32_t version;    // data_version
};

struct ModStore {
  SRWLOCK lk;
  char uuid[33];
  char from[kStoreMaxFrom][33];
  int nfrom;
  bool debug_store;
  // under lk
  uint8_t status;     // the last load's (SS_OK / NEW / BACKUP / LOST / NEWER; SS_OFF for a refused folder; SS_IN_USE:
                      // a file of it can't be read now)
  bool loaded;        // files read (or a new save started it empty)
  bool deliver;       // store("loaded") pending
  bool ready;         // the event was delivered
  StoreMap live, saved;
  bool has_saved;     // the open transaction changed something (saved = its start)
  int tx_depth;
  bool tx_bad;
  uint32_t epoch, tx_epoch;   // (a reset between a transaction's start and end: no rollback into old data)
  uint64_t gen, disk_gen;     // committed changes, and the generation on disk
  uint8_t* snap;              // the pending snapshot's data line (malloc'd), its version and generation
  uint32_t snap_len;
  int32_t snap_ver;
  uint64_t snap_gen;
  bool held;                  // a replay plays: `kept` (generation kept_gen) is the player's own state
  StoreMap kept;
  uint64_t kept_gen;
  uint8_t* copy_src;          // store_from: the source's file, placed as store.json at the first write
  uint32_t copy_len;
  uint64_t last_flush;        // GetTickCount64 of the last flush() write
  int32_t mod_r;              // R: the mod's own version (behaviour.txt mod_version; 0 none), stamped on every write
  int32_t stamp;              // S: the stamp of the file the last load used (0: none, or a new store)
  bool newer_mod;             // S > R at the last load: read-only for the start (v0.24)
  bool said_newer, said_refused, said_replay;   // (the log lines, once per start)
};

struct StoreGlobal {
  bool on;                    // stores.txt valid and the root checked at boot
  bool late_off;              // the save's root differs, or no profile: every store off
  bool resolved;              // the save's root and XUID were checked
  wchar_t root[1100];         // full path, no trailing separator
  char root8[1100];           // (UTF-8, for the log)
  char tools[kStoresTxtLineMax + 1];
  wchar_t xuid[17];
  char xuid8[17];
  HANDLE lock;                // store.lock (kept to the end of the process)
  bool write_failed;          // the last write failed (store_on_written; the save's worker; a load and the title forget it)
  bool failed_fresh;          // ...and whether the first of those in a row was to make a new save
  volatile LONG lock_state;   // 0 pending, 1 held, 2 not got
  HANDLE lock_done;           // (set when the boot worker ends)
  SRWLOCK io;                 // one file write at a time
  volatile LONG pending;      // some store's event waits for delivery
  void (*sink)(const char*);
  const wchar_t* test_save_root;   // (tests: the root the game runs with, instead of the command line)
  // A host that knows more than the command line (set before the first load; null / nullptr: the proxy's own way).
  // OpenHoD (src/hod/behaviour/bh_host.cpp): its save folder is the runtime's user root, which its settings file
  // chooses (harmony.save_location, [app] user_root) and --user_data_root only overrides: the Mod Loader starts it
  // without that argument. Its writes: a refused save (src/hod/ports/savefile.h Refused) has every game write
  // skipped while the game is told it was done, so the stores must not commit past a save that was not written.
  const wchar_t* host_save_root;   // the root the game runs with (full path)
  bool (*host_save_skipped)();     // true: this run's game save writes are skipped (the stores' commit is not made)
};
static StoreGlobal g_store = {};

static void store_log(const char* fmt, ...) {
  if (!g_store.sink) return;
  char line[1600];
  va_list ap;
  va_start(ap, fmt);
  vsnprintf(line, sizeof line, fmt, ap);
  va_end(ap);
  g_store.sink(line);
}

// --- small helpers ------------------------------------------------------------------------------------------------------

static uint32_t store_crc32(const uint8_t* p, size_t n, uint32_t c = 0) {
  static uint32_t t[256];
  static volatile LONG made = 0;
  if (!made) {
    for (uint32_t i = 0; i < 256; i++) {
      uint32_t x = i;
      for (int k = 0; k < 8; k++) x = x & 1 ? 0xEDB88320u ^ (x >> 1) : x >> 1;
      t[i] = x;
    }
    InterlockedExchange(&made, 1);
  }
  c = ~c;
  for (size_t i = 0; i < n; i++) c = t[(c ^ p[i]) & 0xFF] ^ (c >> 8);
  return ~c;
}
// crc32 of "<format>:<data_version>:" + data (v0.22 C)
static uint32_t store_file_crc(int format, int32_t dv, const uint8_t* data, size_t n) {
  char pre[40];
  int k = snprintf(pre, sizeof pre, "%d:%d:", format, (int)dv);
  return store_crc32(data, n, store_crc32((const uint8_t*)pre, (size_t)k));
}

static bool store_utf8_ok(const char* s, size_t n) {
  const uint8_t* p = (const uint8_t*)s;
  for (size_t i = 0; i < n;) {
    uint8_t c = p[i];
    if (c < 0x80) {
      i++;
      continue;
    }
    int k = c >= 0xC2 && c <= 0xDF ? 1 : c >= 0xE0 && c <= 0xEF ? 2 : c >= 0xF0 && c <= 0xF4 ? 3 : -1;
    if (k < 0 || n - i <= (size_t)k) return false;
    uint32_t cp = c & (0x3F >> k);
    for (int j = 1; j <= k; j++) {
      if ((p[i + j] & 0xC0) != 0x80) return false;
      cp = cp << 6 | (p[i + j] & 0x3F);
    }
    if ((k == 2 && cp < 0x800) || (k == 3 && (cp < 0x10000 || cp > 0x10FFFF)) || (cp >= 0xD800 && cp <= 0xDFFF))
      return false;
    i += (size_t)k + 1;
  }
  return true;
}

static bool store_key_ok(const char* k, size_t n) {
  if (n < 1 || n > kStoreKeyMax) return false;
  for (size_t i = 0; i < n; i++) {
    char c = k[i];
    if (!((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_' || c == '.' || c == '-')) return false;
  }
  return true;
}

static bool store_hex32_ok(const char* s, size_t n) {
  if (n != 32) return false;
  for (size_t i = 0; i < n; i++)
    if (!((s[i] >= '0' && s[i] <= '9') || (s[i] >= 'a' && s[i] <= 'f'))) return false;
  return true;
}

static void store_utc(char* out, size_t n) {   // yyyy-mm-ddThh:mm:ssZ
  SYSTEMTIME t;
  GetSystemTime(&t);
  snprintf(out, n, "%04u-%02u-%02uT%02u:%02u:%02uZ", t.wYear, t.wMonth, t.wDay, t.wHour, t.wMinute, t.wSecond);
}
static void store_local_stamp(wchar_t* out, size_t n) {   // yyyymmdd-hhmmss (local time)
  SYSTEMTIME t;
  GetLocalTime(&t);
  _snwprintf_s(out, n, _TRUNCATE, L"%04u%02u%02u-%02u%02u%02u", t.wYear, t.wMonth, t.wDay, t.wHour, t.wMinute,
               t.wSecond);
}

static void store_w2u(const wchar_t* w, char* out, size_t n) {
  int k = WideCharToMultiByte(CP_UTF8, 0, w, -1, out, (int)n, nullptr, nullptr);
  if (k <= 0) snprintf(out, n, "?");
}

static bool store_is_reparse(const wchar_t* p) {
  DWORD a = GetFileAttributesW(p);
  return a != INVALID_FILE_ATTRIBUTES && (a & FILE_ATTRIBUTE_REPARSE_POINT);
}
static bool store_is_dir(const wchar_t* p) {
  DWORD a = GetFileAttributesW(p);
  return a != INVALID_FILE_ATTRIBUTES && (a & FILE_ATTRIBUTE_DIRECTORY);
}
static bool store_exists(const wchar_t* p) { return GetFileAttributesW(p) != INVALID_FILE_ATTRIBUTES; }

// A full path without a trailing separator (except a drive's "X:\"), or false
static bool store_full(const wchar_t* in, wchar_t* out, size_t n) {
  DWORD k = GetFullPathNameW(in, (DWORD)n, out, nullptr);
  if (!k || k >= n) return false;
  while (k > 3 && (out[k - 1] == L'\\' || out[k - 1] == L'/')) out[--k] = 0;
  for (DWORD i = 0; i < k; i++)
    if (out[i] == L'/') out[i] = L'\\';
  return true;
}
static bool store_same_path(const wchar_t* a, const wchar_t* b) {
  return CompareStringOrdinal(a, -1, b, -1, TRUE) == CSTR_EQUAL;
}

// --- the maps -----------------------------------------------------------------------------------------------------------

static StoreText* stext_new(const char* b, size_t n) {
  StoreText* t = (StoreText*)malloc(sizeof(StoreText) + n);
  if (!t) return nullptr;
  t->ref = 1;
  t->len = (uint32_t)n;
  memcpy(t->b, b, n);
  t->b[n] = 0;
  return t;
}
static void stext_drop(StoreText* t) {
  if (t && --t->ref == 0) free(t);
}

static void smap_free(StoreMap& m) {
  for (int i = 0; i < m.n; i++) stext_drop(m.e[i].v);
  free(m.e);
  m = {};
}
static void smap_clear(StoreMap& m) {   // (keeps the version)
  int32_t v = m.version;
  smap_free(m);
  m.bytes = 2;
  m.version = v;
}
static bool smap_copy(const StoreMap& from, StoreMap& to) {   // (to: empty)
  to = {};
  to.bytes = from.bytes;
  to.version = from.version;
  if (!from.n) return true;
  to.e = (StoreEntry*)malloc(sizeof(StoreEntry) * (size_t)from.n);
  if (!to.e) return false;
  to.cap = to.n = from.n;
  memcpy(to.e, from.e, sizeof(StoreEntry) * (size_t)from.n);
  for (int i = 0; i < to.n; i++) to.e[i].v->ref++;
  return true;
}
// The position of key, or -(insertion point) - 1
static int smap_find(const StoreMap& m, const char* k, size_t kn) {
  int lo = 0, hi = m.n - 1;
  while (lo <= hi) {
    int mid = (lo + hi) / 2;
    const StoreEntry& e = m.e[mid];
    size_t c = e.klen < kn ? e.klen : kn;
    int r = memcmp(e.key, k, c);
    if (!r) r = e.klen < kn ? -1 : e.klen > kn ? 1 : 0;
    if (!r) return mid;
    if (r < 0) lo = mid + 1;
    else hi = mid - 1;
  }
  return -lo - 1;
}
static uint32_t sentry_bytes(size_t klen, uint32_t vlen) { return (uint32_t)klen + 3 + vlen; }   // "k":v
// The data line's length with key k set to a value of vlen bytes (vlen 0: deleted)
static uint64_t smap_size_with(const StoreMap& m, const char* k, size_t kn, uint32_t vlen) {
  int i = smap_find(m, k, kn);
  uint64_t b = m.bytes;
  int n = m.n;
  if (i >= 0) {
    b -= sentry_bytes(kn, m.e[i].v->len) + (n > 1 ? 1 : 0);
    n--;
  }
  if (vlen) b += sentry_bytes(kn, vlen) + (n > 0 ? 1 : 0);
  return b;
}
// Puts k = t (taken over), or deletes k when t is null. The caller checked the caps.
static bool smap_put(StoreMap& m, const char* k, size_t kn, StoreText* t) {
  uint64_t nb = smap_size_with(m, k, kn, t ? t->len : 0);
  int i = smap_find(m, k, kn);
  if (i >= 0) {
    stext_drop(m.e[i].v);
    if (t) {
      m.e[i].v = t;
    } else {
      memmove(&m.e[i], &m.e[i + 1], sizeof(StoreEntry) * (size_t)(m.n - i - 1));
      m.n--;
    }
    m.bytes = (uint32_t)nb;
    return true;
  }
  if (!t) return true;
  if (m.n == m.cap) {
    int nc = m.cap ? m.cap * 2 : 16;
    StoreEntry* ne = (StoreEntry*)realloc(m.e, sizeof(StoreEntry) * (size_t)nc);
    if (!ne) return false;
    m.e = ne;
    m.cap = nc;
  }
  i = -i - 1;
  memmove(&m.e[i + 1], &m.e[i], sizeof(StoreEntry) * (size_t)(m.n - i));
  m.e[i].v = t;
  m.e[i].klen = (uint8_t)kn;
  memset(m.e[i].key, 0, sizeof m.e[i].key);
  memcpy(m.e[i].key, k, kn);
  m.n++;
  m.bytes = (uint32_t)nb;
  return true;
}
// The data line ({"k":v,...}, keys sorted) into out (room: m.bytes)
static void smap_serialize(const StoreMap& m, char* out) {
  size_t o = 0;
  out[o++] = '{';
  for (int i = 0; i < m.n; i++) {
    if (i) out[o++] = ',';
    out[o++] = '"';
    memcpy(out + o, m.e[i].key, m.e[i].klen);
    o += m.e[i].klen;
    out[o++] = '"';
    out[o++] = ':';
    memcpy(out + o, m.e[i].v->b, m.e[i].v->len);
    o += m.e[i].v->len;
  }
  out[o++] = '}';
}

// --- values: JSON nodes -> canonical text (v0.22 C's value rules) ---------------------------------------------------------

struct SBuild {   // a growing buffer (malloc)
  char* p;
  size_t n, cap;
  bool ok;
  bool reserve(size_t k) {   // (room for k more bytes)
    if (!ok) return false;
    if (n + k > cap) {
      size_t nc = cap ? cap * 2 : 256;
      while (nc < n + k) nc *= 2;
      char* q = (char*)realloc(p, nc);
      if (!q) {
        ok = false;
        return false;
      }
      p = q;
      cap = nc;
    }
    return true;
  }
  void put(const char* s, size_t k) {
    if (!k || !reserve(k)) return;
    memcpy(p + n, s, k);
    n += k;
  }
};
static void sb_jstr(SBuild& b, const char* s, size_t n) {
  JOut w = {nullptr, 0};
  put_jstring(w, s, (uint32_t)n);
  if (!b.reserve(w.o)) return;
  JOut w2 = {b.p + b.n, 0};
  put_jstring(w2, s, (uint32_t)n);
  b.n += w2.o;
}
static const double kStoreIntMax = 9007199254740992.0;   // 2^53
static void sb_scalar_num(SBuild& b, const DNode& nd) {
  char t[48];
  if (dn_type(nd) == DT_INT) b.put(t, (size_t)snprintf(t, sizeof t, "%lld", (long long)nd.i));
  else b.put(t, fmt_double(nd.num, t, sizeof t));
}
// A scalar node's check (why: the refusal)
static bool store_scalar_ok(const DataSet* ds, const DNode& nd, const char** why) {
  switch (dn_type(nd)) {
    case DT_FALSE: case DT_TRUE: return true;
    case DT_INT:
      if (nd.i > (int64_t)kStoreIntMax || nd.i < -(int64_t)kStoreIntMax) {
        *why = "an integer past 2^53";
        return false;
      }
      return true;
    case DT_NUM: return true;   // (the parser refuses NaN, infinities and numbers past the double range)
    case DT_STR: {
      uint32_t n;
      ds_str(ds, nd.u.a, &n);
      if (n > kStoreStrMax) {
        *why = "a string over 4 KB";
        return false;
      }
      return true;
    }
    case DT_NULL: *why = "null is not a value (nil deletes)"; return false;
    default: *why = "a table inside a table (tables are flat)"; return false;
  }
}
static void sb_scalar(SBuild& b, const DataSet* ds, const DNode& nd) {
  switch (dn_type(nd)) {
    case DT_FALSE: b.put("false", 5); break;
    case DT_TRUE: b.put("true", 4); break;
    case DT_STR: {
      uint32_t n;
      const char* s = ds_str(ds, nd.u.a, &n);
      sb_jstr(b, s, n);
      break;
    }
    default: sb_scalar_num(b, nd);
  }
}
// Node x as one store value's canonical text into b (objects with sorted keys: the parser's kids order). nodes: the
// entries walked (metering). false + why: not a store value.
static bool store_value_from(const DataSet* ds, uint32_t x, SBuild& b, uint32_t* nodes, const char** why) {
  const DNode& nd = ds->nodes[x];
  DType t = dn_type(nd);
  *nodes += 1;
  if (t != DT_ARR && t != DT_OBJ) {
    if (!store_scalar_ok(ds, nd, why)) return false;
    sb_scalar(b, ds, nd);
    return b.ok || ((*why = "no memory"), false);
  }
  if (nd.u.b > (uint32_t)kStoreTableMax) {
    *why = "a table of more than 256 entries";
    return false;
  }
  bool obj = t == DT_OBJ;
  b.put(obj ? "{" : "[", 1);
  for (uint32_t k = 0; k < nd.u.b; k++) {
    const DNode& c = ds->nodes[ds->kids[nd.u.a + k]];
    *nodes += 1;
    if (!store_scalar_ok(ds, c, why)) return false;
    if (k) b.put(",", 1);
    if (obj) {
      uint32_t kn;
      const char* ks = ds_str(ds, c.key, &kn);
      if (!kn || kn > kStoreKeyMax) {
        *why = "table keys are 1-64 bytes";
        return false;
      }
      sb_jstr(b, ks, kn);
      b.put(":", 1);
    }
    sb_scalar(b, ds, c);
  }
  b.put(obj ? "}" : "]", 1);
  if (!b.ok) *why = "no memory";
  return b.ok;
}

// The parser's own Mod (its memory count): files are parsed apart from any mod's 16 MB, so a full mod never makes a
// good file look bad
static Mod* store_pmod() {
  static Mod* m = nullptr;
  static INIT_ONCE once = INIT_ONCE_STATIC_INIT;
  InitOnceExecuteOnce(
      &once,
      [](PINIT_ONCE, PVOID, PVOID*) -> BOOL {
        Mod* p = (Mod*)calloc(1, sizeof(Mod));
        if (p) mod_init(*p, "store", 0, nullptr);
        m = p;
        return TRUE;
      },
      nullptr, nullptr);
  return m;
}

// One JSON text (a value) parsed: the set and its root, or null + why
static DataSet* store_parse(const uint8_t* s, size_t n, uint32_t* root, char* why, size_t whyn) {
  Mod* pm = store_pmod();
  if (!pm) {
    snprintf(why, whyn, "no memory");
    return nullptr;
  }
  DataSet* ds = data_new(pm);
  if (!ds) {
    snprintf(why, whyn, "no memory");
    return nullptr;
  }
  if (!data_add(ds, "s", s, n, why, whyn)) {
    data_free(ds);
    return nullptr;
  }
  *root = ds->files[0].root;
  return ds;
}

// A data line (an object) into a map (empty on entry). false + why: not a store's data.
static bool store_map_from(const DataSet* ds, uint32_t root, StoreMap& m, const char** why) {
  const DNode& r = ds->nodes[root];
  if (dn_type(r) != DT_OBJ) {
    *why = "the data is not an object";
    return false;
  }
  if (r.u.b > (uint32_t)kStoreMaxKeys) {
    *why = "more than 16,384 keys";
    return false;
  }
  m.bytes = 2;
  for (uint32_t k = 0; k < r.u.b; k++) {
    uint32_t x = ds->kids[r.u.a + k];
    uint32_t kn;
    const char* ks = ds_str(ds, ds->nodes[x].key, &kn);
    if (!store_key_ok(ks, kn)) {
      *why = "a key outside [a-z0-9_.-]{1,64}";
      return false;
    }
    SBuild b = {nullptr, 0, 0, true};
    uint32_t nodes = 0;
    if (!store_value_from(ds, x, b, &nodes, why)) {
      free(b.p);
      return false;
    }
    StoreText* t = stext_new(b.p, b.n);
    free(b.p);
    if (!t || !smap_put(m, ks, kn, t)) {
      if (t) stext_drop(t);
      *why = "no memory";
      return false;
    }
  }
  if (m.bytes > kStoreMaxBytes) {
    *why = "over 1 MB";
    return false;
  }
  return true;
}

// --- the file (v0.22 C) ---------------------------------------------------------------------------------------------------

enum StoreDecode { SD_OK, SD_NEWER, SD_BAD };
// raw: a whole store.json. SD_OK: m (empty on entry) holds its data, its version the data_version; *stamp (when
// given) the header's mod_version (missing: 0; not an integer 0-1,000,000: a bad header, v0.24)
static StoreDecode store_decode_1(const uint8_t* raw, size_t n, StoreMap& m, char* why, size_t whyn, int32_t* stamp,
                                  bool* newer);
static StoreDecode store_decode(const uint8_t* raw, size_t n, StoreMap& m, char* why, size_t whyn,
                                int32_t* stamp = nullptr) {
  bool newer = false;
  const StoreDecode got = store_decode_1(raw, n, m, why, whyn, stamp, &newer);
  return newer && got != SD_OK ? SD_NEWER : got;
}
// As format 1, whatever number it has; *newer: that is a higher one.
static StoreDecode store_decode_1(const uint8_t* raw, size_t n, StoreMap& m, char* why, size_t whyn, int32_t* stamp,
                                  bool* newer) {
  const char* w = nullptr;
  if (n > kStoreFileMax) {
    snprintf(why, whyn, "too big for a store (%zu bytes)", n);
    return SD_BAD;
  }
  size_t nl = 0;
  while (nl < n && raw[nl] != '\n') nl++;
  if (nl >= n) {
    snprintf(why, whyn, "no header line");
    return SD_BAD;
  }
  uint32_t hr;
  char pw[160];
  DataSet* hs = store_parse(raw, nl, &hr, pw, sizeof pw);
  if (!hs) {
    snprintf(why, whyn, "the header is not JSON (%s)", pw);
    return SD_BAD;
  }
  auto field = [&](const char* k) -> const DNode* {
    if (dn_type(hs->nodes[hr]) != DT_OBJ) return nullptr;
    uint32_t x = ds_obj_get(hs, hr, k, strlen(k));
    return x == kNoNode ? nullptr : &hs->nodes[x];
  };
  const DNode* f = field("format");
  if (!f || dn_type(*f) != DT_INT || f->i < 1) {
    data_free(hs);
    snprintf(why, whyn, "the header has no format");
    return SD_BAD;
  }
  // (a newer one's check covers its own number: one that is good as format 1 is a format 1 file with a damaged number)
  *newer = f->i > 1;
  const DNode *db = field("data_bytes"), *dv = field("data_version"), *cr = field("crc32"), *mv = field("mod_version");
  bool ok = db && dn_type(*db) == DT_INT && db->i >= 0 && db->i <= (int64_t)kStoreMaxBytes && dv &&
            dn_type(*dv) == DT_INT && dv->i >= 0 && dv->i <= INT32_MAX && cr && dn_type(*cr) == DT_STR;
  if (ok && mv && (dn_type(*mv) != DT_INT || mv->i < 0 || mv->i > kStoreModVersionMax)) {
    data_free(hs);
    snprintf(why, whyn, "the header's mod_version is not an integer 0-1,000,000");
    return SD_BAD;
  }
  int32_t mod_stamp = ok && mv && dn_type(*mv) == DT_INT ? (int32_t)mv->i : 0;
  char crc_text[16] = {0};
  if (ok) {
    uint32_t cn;
    const char* cs = ds_str(hs, cr->u.a, &cn);
    ok = cn == 8;
    for (uint32_t i = 0; ok && i < 8; i++) {
      char c = cs[i];
      crc_text[i] = c >= 'A' && c <= 'F' ? (char)(c - 'A' + 'a') : c;
    }
  }
  int64_t nbytes = ok ? db->i : 0;
  int32_t version = ok ? (int32_t)dv->i : 0;
  data_free(hs);
  if (!ok) {
    snprintf(why, whyn, "the header is incomplete");
    return SD_BAD;
  }
  const uint8_t* rest = raw + nl + 1;
  size_t rn = n - nl - 1;
  if (rn < (size_t)nbytes || !(rn == (size_t)nbytes || (rn == (size_t)nbytes + 1 && rest[nbytes] == '\n'))) {
    snprintf(why, whyn, "the data is not %lld bytes", (long long)nbytes);
    return SD_BAD;
  }
  char want[16];
  snprintf(want, sizeof want, "%08x", store_file_crc(1, version, rest, (size_t)nbytes));
  if (strcmp(want, crc_text)) {
    snprintf(why, whyn, "the check (CRC) does not match: the file is damaged");
    return SD_BAD;
  }
  uint32_t dr;
  DataSet* ds = store_parse(rest, (size_t)nbytes, &dr, pw, sizeof pw);
  if (!ds) {
    snprintf(why, whyn, "the data is not JSON (%s)", pw);
    return SD_BAD;
  }
  bool good = store_map_from(ds, dr, m, &w);
  data_free(ds);
  if (!good) {
    smap_free(m);
    snprintf(why, whyn, "%s", w);
    return SD_BAD;
  }
  m.version = version;
  if (stamp) *stamp = mod_stamp;
  return SD_OK;
}

// A whole store.json's bytes (malloc'd) for a data line: the header (modstores.encode's keys and order) + data
static uint8_t* store_encode(const char* mod_id, int32_t mod_version, int32_t version, const char* data, uint32_t dn,
                             uint32_t* out_n) {
  char when[32];
  store_utc(when, sizeof when);
  SBuild b = {nullptr, 0, 0, true};
  char t[160];
  b.put("{\"format\":1,\"mod\":", 18);
  sb_jstr(b, mod_id, strlen(mod_id));
  b.put(t, (size_t)snprintf(t, sizeof t, ",\"mod_version\":%d,\"data_version\":%d,\"written\":\"%s\",\"tools\":",
                            (int)mod_version, (int)version, when));
  sb_jstr(b, g_store.tools, strlen(g_store.tools));
  b.put(t, (size_t)snprintf(t, sizeof t, ",\"data_bytes\":%u,\"crc32\":\"%08x\"}\n", dn,
                            store_file_crc(1, version, (const uint8_t*)data, dn)));
  b.put(data, dn);
  b.put("\n", 1);
  if (!b.ok) {
    free(b.p);
    return nullptr;
  }
  *out_n = (uint32_t)b.n;
  return (uint8_t*)b.p;
}

// --- file system ----------------------------------------------------------------------------------------------------------

// A whole file. False and not *missing: it is there but can't be read now (another program holds it): that says nothing
// about its data, so it is never taken for a damaged one. A few retries first.
static bool store_read_file(const wchar_t* p, uint8_t** out, size_t* n, bool* missing) {
  *out = nullptr;
  *n = 0;
  *missing = false;
  HANDLE h = INVALID_HANDLE_VALUE;
  for (int attempt = 0; attempt < 5; attempt++) {
    if (attempt) Sleep(50);
    h = CreateFileW(p, GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h != INVALID_HANDLE_VALUE) break;
    DWORD e = GetLastError();
    if (e != ERROR_SHARING_VIOLATION && e != ERROR_ACCESS_DENIED && e != ERROR_LOCK_VIOLATION) break;
  }
  if (h == INVALID_HANDLE_VALUE) {
    DWORD e = GetLastError();
    *missing = e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND;
    return false;
  }
  LARGE_INTEGER sz;
  bool ok = GetFileSizeEx(h, &sz) && sz.QuadPart >= 0;
  size_t want = ok ? (size_t)(sz.QuadPart > (LONGLONG)kStoreFileMax ? kStoreFileMax + 1 : sz.QuadPart) : 0;
  uint8_t* b = ok ? (uint8_t*)malloc(want + 1) : nullptr;
  DWORD got = 0;
  ok = b && (want == 0 || (ReadFile(h, b, (DWORD)want, &got, nullptr) && got == want));
  CloseHandle(h);
  if (!ok) {
    free(b);
    return false;
  }
  *out = b;
  *n = want;
  return true;
}

// Writes bytes to p's tmp, flushed, then moves it in place (replacing p; backup: the old p becomes it, as
// ReplaceFileW; null: no backup). A few retries on sharing errors (a sync client may hold a file). why: the refusal.
static bool store_write_atomic(const wchar_t* p, const wchar_t* backup, const uint8_t* b, size_t n, char* why,
                               size_t whyn) {
  wchar_t tmp[1300];
  if (_snwprintf_s(tmp, _countof(tmp), _TRUNCATE, L"%s.tmp", p) < 0) {
    snprintf(why, whyn, "the path is too long");
    return false;
  }
  HANDLE h = CreateFileW(tmp, GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
  if (h == INVALID_HANDLE_VALUE) {
    snprintf(why, whyn, "can't create the temp file (error %lu)", (unsigned long)GetLastError());
    return false;
  }
  DWORD put = 0;
  bool ok = WriteFile(h, b, (DWORD)n, &put, nullptr) && put == n && FlushFileBuffers(h);
  DWORD e = ok ? 0 : GetLastError();
  CloseHandle(h);
  if (!ok) {
    DeleteFileW(tmp);
    snprintf(why, whyn, "can't write the temp file (error %lu)", (unsigned long)e);
    return false;
  }
  for (int attempt = 0; attempt < 4; attempt++) {
    if (attempt) Sleep(40);
    bool exists = store_exists(p);
    if (exists && backup)
      ok = ReplaceFileW(p, tmp, backup, REPLACEFILE_IGNORE_MERGE_ERRORS, nullptr, nullptr) != 0;
    else
      ok = MoveFileExW(tmp, p, MOVEFILE_WRITE_THROUGH | (exists ? MOVEFILE_REPLACE_EXISTING : 0)) != 0;
    if (ok) return true;
    e = GetLastError();
    if (e != ERROR_SHARING_VIOLATION && e != ERROR_ACCESS_DENIED && e != ERROR_LOCK_VIOLATION &&
        e != ERROR_UNABLE_TO_REMOVE_REPLACED && e != ERROR_UNABLE_TO_MOVE_REPLACEMENT_2)
      break;
  }
  DeleteFileW(tmp);
  snprintf(why, whyn, "can't replace the file (error %lu)", (unsigned long)e);
  return false;
}

// <root>\hodmods (tail: "" ) or <root>\hodmods\<uuid>-SAVES[\debug][\<XUID>[\name]]
static bool store_path(wchar_t* out, size_t n, const char* uuid, int depth, bool debug, const wchar_t* name) {
  int k;
  if (!uuid) k = _snwprintf_s(out, n, _TRUNCATE, L"%s\\hodmods%s%s", g_store.root, name ? L"\\" : L"", name ? name : L"");
  else if (depth == 1) k = _snwprintf_s(out, n, _TRUNCATE, L"%s\\hodmods\\%S-SAVES", g_store.root, uuid);
  else if (depth == 2 && debug) k = _snwprintf_s(out, n, _TRUNCATE, L"%s\\hodmods\\%S-SAVES\\debug", g_store.root, uuid);
  else
    k = _snwprintf_s(out, n, _TRUNCATE, L"%s\\hodmods\\%S-SAVES%s\\%s%s%s", g_store.root, uuid, debug ? L"\\debug" : L"",
                     g_store.xuid, name ? L"\\" : L"", name ? name : L"");
  return k > 0;
}
static bool store_dir(wchar_t* out, size_t n, const ModStore& st, const wchar_t* name = nullptr) {
  return store_path(out, n, st.uuid, 3, st.debug_store, name);
}
// A mod's -SAVES folder (or hodmods) that is a junction or link: refused (v0.22 A)
static bool store_links_ok(const char* uuid) {
  wchar_t p[1300];
  if (!store_path(p, _countof(p), nullptr, 0, false, nullptr) || store_is_reparse(p)) return false;
  if (!store_path(p, _countof(p), uuid, 1, false, nullptr) || store_is_reparse(p)) return false;
  return true;
}
static bool store_make_dirs(const ModStore& st) {
  wchar_t p[1300];
  for (int d = 1; d <= 3; d++) {
    if (d == 2 && !st.debug_store) continue;
    if (!store_path(p, _countof(p), st.uuid, d, st.debug_store, nullptr)) return false;
    if (!CreateDirectoryW(p, nullptr) && GetLastError() != ERROR_ALREADY_EXISTS) return false;
    if (store_is_reparse(p)) return false;
  }
  return true;
}

// --- boot: stores.txt, the root, the lock ------------------------------------------------------------------------------

static bool store_root_checks(const wchar_t* root, char* why, size_t whyn) {
  size_t n = wcslen(root);
  bool drive = n >= 3 && ((root[0] | 0x20) >= L'a' && (root[0] | 0x20) <= L'z') && root[1] == L':' &&
               (root[2] == L'\\' || root[2] == L'/');
  bool unc = n >= 3 && (root[0] == L'\\' || root[0] == L'/') && (root[1] == L'\\' || root[1] == L'/');
#if defined(_WIN32)
  const bool full_path = drive || unc;
#else   // (OpenHoD: a path from the system's one root; a mod store's root may be written with either separator)
  const bool full_path = drive || unc || (n >= 2 && (root[0] == L'\\' || root[0] == L'/'));
#endif
  if (!full_path) {
    snprintf(why, whyn, "not a full path");
    return false;
  }
  for (size_t i = 0, s = 0; i <= n; i++)
    if (i == n || root[i] == L'\\' || root[i] == L'/') {
      if (i - s == 2 && root[s] == L'.' && root[s + 1] == L'.') {
        snprintf(why, whyn, "it has .. in it");
        return false;
      }
      s = i + 1;
    }
  wchar_t full[1100], exe[1100];
  if (!store_full(root, full, _countof(full))) {
    snprintf(why, whyn, "the path is too long");
    return false;
  }
  DWORD en = GetModuleFileNameW(nullptr, exe, _countof(exe));
  if (en && en < _countof(exe)) {
    wchar_t* sl = wcsrchr(exe, L'\\');
    if (sl) *sl = 0;
    wchar_t ef[1100];
    if (store_full(exe, ef, _countof(ef)) && store_same_path(ef, full)) {
      snprintf(why, whyn, "it is the game's own folder");
      return false;
    }
  }
  if (!store_is_dir(full)) {
    snprintf(why, whyn, "it does not exist");
    return false;
  }
  wcscpy_s(g_store.root, full);
  return true;
}

// Parses stores.txt (UTF-8, LF): format 1, root <path>, tools <version>. true: g_store.root / tools set.
static bool store_parse_txt(const uint8_t* s, size_t n, char* why, size_t whyn) {
  if (n >= 3 && s[0] == 0xEF && s[1] == 0xBB && s[2] == 0xBF) {
    snprintf(why, whyn, "stores.txt has a byte order mark");
    return false;
  }
  const char* names[3] = {"format", "root", "tools"};
  char vals[3][kStoresTxtLineMax + 1];
  int line = 0;
  for (size_t p = 0; p < n;) {
    size_t e = p;
    while (e < n && s[e] != '\n') e++;
    size_t q = e;
    if (q > p && s[q - 1] == '\r') q--;
    if (q - p > kStoresTxtLineMax) {
      snprintf(why, whyn, "stores.txt line %d is over 1,024 bytes", line + 1);
      return false;
    }
    if (q > p || e < n) {
      if (line >= 3) {
        if (q > p) {
          snprintf(why, whyn, "stores.txt has more than three lines");
          return false;
        }
      } else {
        size_t k = strlen(names[line]);
        if (q - p < k + 2 || memcmp(s + p, names[line], k) || s[p + k] != ' ') {
          snprintf(why, whyn, "stores.txt line %d is not \"%s <value>\"", line + 1, names[line]);
          return false;
        }
        memcpy(vals[line], s + p + k + 1, q - p - k - 1);
        vals[line][q - p - k - 1] = 0;
        for (size_t i = p; i < q; i++)
          if (s[i] < 0x20) {
            snprintf(why, whyn, "stores.txt line %d has a control character", line + 1);
            return false;
          }
        line++;
      }
    }
    p = e < n ? e + 1 : e;
  }
  if (line < 3) {
    snprintf(why, whyn, "stores.txt has fewer than three lines");
    return false;
  }
  if (strcmp(vals[0], "1")) {
    snprintf(why, whyn, "stores.txt format %s (this proxy reads format 1)", vals[0]);
    return false;
  }
  if (!store_utf8_ok(vals[2], strlen(vals[2]))) {
    snprintf(why, whyn, "stores.txt: tools is not UTF-8");
    return false;
  }
  wchar_t root[1100];
  int k = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, vals[1], -1, root, _countof(root));
  if (k <= 0) {
    snprintf(why, whyn, "stores.txt: root is not UTF-8");
    return false;
  }
  char rw[160];
  if (!store_root_checks(root, rw, sizeof rw)) {
    snprintf(why, whyn, "the content root %s: %s", vals[1], rw);
    return false;
  }
  snprintf(g_store.tools, sizeof g_store.tools, "%s", vals[2]);
  store_w2u(g_store.root, g_store.root8, sizeof g_store.root8);
  return true;
}

static void store_write_lock_info() {
  wchar_t exe[1100], p[1300];
  char exe8[1100], line[1600], when[32];
  DWORD en = GetModuleFileNameW(nullptr, exe, _countof(exe));
  if (!en || en >= _countof(exe)) exe[0] = 0;
  store_w2u(exe, exe8, sizeof exe8);
  store_utc(when, sizeof when);
  int n = snprintf(line, sizeof line, "exe %s\npid %lu\ntime %s\ntools %s\n", exe8, (unsigned long)GetCurrentProcessId(), when,
                   g_store.tools);
  char why[160];
  if (n > 0 && (size_t)n < sizeof line && store_path(p, _countof(p), nullptr, 0, false, L"store.lock.info") &&
      !store_write_atomic(p, nullptr, (const uint8_t*)line, (size_t)n, why, sizeof why))
    store_log("store: store.lock.info not written (%s)", why);
}

// The exe named in store.lock.info (another game's), or ""
static void store_lock_holder(char* out, size_t n) {
  out[0] = 0;
  wchar_t p[1300];
  uint8_t* b;
  size_t len;
  bool missing;
  if (!store_path(p, _countof(p), nullptr, 0, false, L"store.lock.info") || !store_read_file(p, &b, &len, &missing))
    return;
  for (size_t i = 0; i + 4 <= len; i++)
    if ((i == 0 || b[i - 1] == '\n') && !memcmp(b + i, "exe ", 4)) {
      size_t e = i + 4;
      while (e < len && b[e] != '\n' && b[e] != '\r') e++;
      size_t k = e - i - 4 < n - 1 ? e - i - 4 : n - 1;
      memcpy(out, b + i + 4, k);
      out[k] = 0;
      break;
    }
  free(b);
}

static DWORD WINAPI store_lock_worker(void*) {
  wchar_t dir[1300], p[1300];
  bool ok = store_path(dir, _countof(dir), nullptr, 0, false, nullptr) &&
            store_path(p, _countof(p), nullptr, 0, false, L"store.lock");
  if (ok && store_is_reparse(dir)) {
    store_log("store: %s\\hodmods is a junction or link: stores off", g_store.root8);
    ok = false;
  }
  if (ok && !CreateDirectoryW(dir, nullptr) && GetLastError() != ERROR_ALREADY_EXISTS) {
    store_log("store: %s\\hodmods can't be made (error %lu): stores read-only", g_store.root8, (unsigned long)GetLastError());
    ok = false;
  }
  HANDLE h = INVALID_HANDLE_VALUE;
  ULONGLONG end = GetTickCount64() + 5000;
  while (ok) {
    h = CreateFileW(p, GENERIC_READ | GENERIC_WRITE, 0, nullptr, OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h != INVALID_HANDLE_VALUE || GetTickCount64() >= end) break;
    Sleep(150);
  }
  if (h != INVALID_HANDLE_VALUE) {
    g_store.lock = h;
    store_write_lock_info();
    InterlockedExchange(&g_store.lock_state, 1);
  } else {
    if (ok) {
      char who[600];
      store_lock_holder(who, sizeof who);
      store_log("store: %s\\hodmods\\store.lock is held (%s): stores read-only", g_store.root8,
                who[0] ? who : "another game");
    }
    InterlockedExchange(&g_store.lock_state, 2);
  }
  SetEvent(g_store.lock_done);
  return 0;
}

// At the loader's start (bh_loader.h load_mods, before any mod loads): stores.txt; then the lock worker
static void store_boot(const wchar_t* feature_data, void (*sink)(const char*)) {
  g_store.sink = sink;
  InitializeSRWLock(&g_store.io);
  wchar_t p[1300];
  uint8_t* b = nullptr;
  size_t n = 0;
  bool missing = false;
  if (!feature_data || _snwprintf_s(p, _countof(p), _TRUNCATE, L"%s\\behaviour\\stores.txt", feature_data) < 0 ||
      !store_read_file(p, &b, &n, &missing)) {
    store_log("store: %s: mod save data off", missing || !feature_data ? "no stores.txt" : "stores.txt unreadable");
    return;
  }
  char why[1400];
  bool ok = n <= 3 * (kStoresTxtLineMax + 2) && store_parse_txt(b, n, why, sizeof why);
  if (n > 3 * (kStoresTxtLineMax + 2)) snprintf(why, sizeof why, "stores.txt is too long");
  free(b);
  if (!ok) {
    store_log("store: %s: mod save data off", why);
    return;
  }
  g_store.lock_done = CreateEventW(nullptr, TRUE, FALSE, nullptr);
  HANDLE t = g_store.lock_done ? CreateThread(nullptr, 64 << 10, store_lock_worker, nullptr, 0, nullptr) : nullptr;
  if (!t) {
    store_log("store: the lock worker can't start: mod save data off");
    return;
  }
  CloseHandle(t);
  g_store.on = true;
  store_log("store: on (%s, %s, %s; root %s, tools %s)", kStoreMark, kStoreMark2, kStoreMark3, g_store.root8, g_store.tools);
}

// Whether the store hooks are wanted (features.h's Spec::when): stores.txt was good
static bool store_wanted() { return g_store.on; }

// The lock's outcome (waits for the boot worker, ≤6 s): true when held
static bool store_lock_held() {
  if (!g_store.on) return false;
  if (g_store.lock_state == 0 && g_store.lock_done) WaitForSingleObject(g_store.lock_done, 6000);
  return g_store.lock_state == 1;
}

// --- the save's root and the profile ----------------------------------------------------------------------------------------

// The root the game runs with: the host's (OpenHoD's runtime user root), else its --user_data_root (=value or a separate
// argument), else Documents\harmonyrecomp
static bool store_game_root(wchar_t* out, size_t n) {
  if (g_store.test_save_root) return store_full(g_store.test_save_root, out, n);
  if (g_store.host_save_root) return g_store.host_save_root[0] && store_full(g_store.host_save_root, out, n);
  HMODULE sh = LoadLibraryW(L"shell32.dll");
  if (!sh) return false;
  auto argv_of = (LPWSTR*(WINAPI*)(LPCWSTR, int*))GetProcAddress(sh, "CommandLineToArgvW");
  bool got = false;
  wchar_t val[1100] = {0};
  int argc = 0;
  LPWSTR* av = argv_of ? argv_of(GetCommandLineW(), &argc) : nullptr;
  for (int i = 1; av && i < argc && !got; i++) {
    const wchar_t* a = av[i];
    static const wchar_t kArg[] = L"--user_data_root";
    size_t k = wcslen(kArg);
    if (wcsncmp(a, kArg, k)) continue;
    if (a[k] == L'=') wcsncpy_s(val, a + k + 1, _TRUNCATE), got = true;
    else if (!a[k] && i + 1 < argc) wcsncpy_s(val, av[i + 1], _TRUNCATE), got = true;
  }
  if (av) LocalFree(av);
  if (!got) {   // (the runtime's default)
    auto known = (HRESULT(WINAPI*)(const GUID&, DWORD, HANDLE, PWSTR*))GetProcAddress(sh, "SHGetKnownFolderPath");
    HMODULE ole = LoadLibraryW(L"ole32.dll");
    auto task_free = ole ? (void(WINAPI*)(void*))GetProcAddress(ole, "CoTaskMemFree") : nullptr;
    PWSTR docs = nullptr;
    static const GUID kDocs = {0xFDD39AD0, 0x238F, 0x46AF, {0xAD, 0xB4, 0x6C, 0x85, 0x48, 0x03, 0x69, 0xC7}};
    if (known && task_free && SUCCEEDED(known(kDocs, 0, nullptr, &docs)) && docs) {
      got = _snwprintf_s(val, _countof(val), _TRUNCATE, L"%s\\harmonyrecomp", docs) > 0;
      task_free(docs);
    }
  }
  return got && val[0] && store_full(val, out, n);
}

static bool store_xuid_name(const wchar_t* s) {
  if (wcslen(s) != 16) return false;
  bool nonzero = false;
  for (int i = 0; i < 16; i++) {
    wchar_t c = s[i];
    if (!((c >= L'0' && c <= L'9') || (c >= L'a' && c <= L'f') || (c >= L'A' && c <= L'F'))) return false;
    nonzero |= c != L'0';
  }
  return nonzero;
}
static bool store_profile_has_save(const wchar_t* xuid) {
  wchar_t p[1300];
  return _snwprintf_s(p, _countof(p), _TRUNCATE, L"%s\\%s\\58410A7A\\00000001\\dchd_savedata\\savedata.dat",
                      g_store.root, xuid) > 0 &&
         store_exists(p);
}

// Once per start (the first load, or a new save's write): the save's root and its profile. false: stores off.
static bool store_resolve() {
  if (g_store.resolved) return !g_store.late_off;
  g_store.resolved = true;
  g_store.late_off = true;
  wchar_t game[1100];
  if (!store_game_root(game, _countof(game))) {
    store_log("store: the game's save folder is unknown: stores off");
    return false;
  }
  if (!store_same_path(game, g_store.root)) {
    char g8[1100];
    store_w2u(game, g8, sizeof g8);
    store_log("store: root %s is not the save's root %s: stores off", g_store.root8, g8);
    return false;
  }
  wchar_t pat[1300];
  _snwprintf_s(pat, _countof(pat), _TRUNCATE, L"%s\\*", g_store.root);
  WIN32_FIND_DATAW fd;
  HANDLE f = FindFirstFileW(pat, &fd);
  int found = 0;
  wchar_t one[17] = {0};
  bool sdk = false;
  if (f != INVALID_HANDLE_VALUE) {
    do {
      if (!(fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) || !store_xuid_name(fd.cFileName) ||
          !store_profile_has_save(fd.cFileName))
        continue;
      wchar_t up[17];
      for (int i = 0; i < 17; i++) up[i] = fd.cFileName[i] >= L'a' && fd.cFileName[i] <= L'f' ? fd.cFileName[i] - 32 : fd.cFileName[i];
      if (!wcscmp(up, L"B13EBABEBABEBABE")) sdk = true;
      else if (!found || wcscmp(up, one) < 0) wcscpy_s(one, up);
      found++;
    } while (FindNextFileW(f, &fd));
    FindClose(f);
  }
  if (sdk) {
    for (int i = 0; i < 17; i++) g_store.xuid[i] = (wchar_t)kStoreSdkXuid[i];
  } else if (found == 1) {
    wcscpy_s(g_store.xuid, one);
  } else {
    if (found) store_log("store: %d profiles have a save in %s, none the SDK's: stores off", found, g_store.root8);
    else store_log("store: no profile has a save in %s: stores off", g_store.root8);
    return false;
  }
  store_w2u(g_store.xuid, g_store.xuid8, sizeof g_store.xuid8);
  g_store.late_off = false;
  store_log("store: profile %s", g_store.xuid8);
  return true;
}

// --- per mod -----------------------------------------------------------------------------------------------------------------

static ModStore* store_new(const char* uuid, const char (*from)[33], int nfrom, bool debug_store, int32_t mod_r = 0) {
  ModStore* st = (ModStore*)calloc(1, sizeof(ModStore));
  if (!st) return nullptr;
  InitializeSRWLock(&st->lk);
  memcpy(st->uuid, uuid, 33);
  for (int i = 0; i < nfrom && i < kStoreMaxFrom; i++) memcpy(st->from[i], from[i], 33);
  st->nfrom = nfrom;
  st->debug_store = debug_store;
  st->mod_r = mod_r > 0 && mod_r <= kStoreModVersionMax ? mod_r : 0;
  st->status = SS_NEW;
  st->live.bytes = st->saved.bytes = 2;
  return st;
}
static void store_free(ModStore* st) {
  if (!st) return;
  smap_free(st->kept);
  smap_free(st->live);
  smap_free(st->saved);
  free(st->snap);
  free(st->copy_src);
  free(st);
}

// The status hod.store.status() gives (v0.22 E)
static uint8_t store_status_of(const Mod& m) {
  const ModStore* st = m.store;
  if (!st || !g_store.on || g_store.late_off) return SS_OFF;
  if (g_store.lock_state == 2) return SS_IN_USE;
  if (st->status == SS_OFF || st->status == SS_NEWER || st->status == SS_IN_USE) return st->status;
  if (st->debug_store) return SS_DEBUG;
  if (st->newer_mod && (st->status == SS_OK || st->status == SS_BACKUP)) return SS_NEWER_MOD;
  return st->status;
}
// Read-only (set / clear / set_version refused): not ready, newer, written by a newer version of the mod (v0.24), or
// the mod went off (v0.22 E)
static bool store_writable(const Mod& m) {
  const ModStore* st = m.store;
  return st && st->ready && st->status != SS_NEWER && st->status != SS_OFF && st->status != SS_IN_USE && !st->newer_mod && !m.off.load() &&
         g_store.on && !g_store.late_off && g_store.lock_state == 1;
}
// A write refused because a newer version of the mod wrote the store (under st->lk): true, and the start's one line
static bool store_refused_newer(Mod& m) {
  ModStore* st = m.store;
  if (!st || !st->ready || !st->newer_mod) return false;
  if (!st->said_refused) {
    st->said_refused = true;
    mod_log(m, "store: write refused (newer mod version)");
  }
  return true;
}

// A write refused because the caller is a display handler (hod.is_replay(): a remote copy's replay never writes this
// machine's save; spec v0.22 E): true, and the start's one line
static bool store_refused_replay(Mod& m, bool replay) {
  ModStore* st = m.store;
  if (!replay || !st) return false;
  if (!st->said_replay) {
    st->said_replay = true;
    mod_log(m, "store: write refused (is_replay)");
  }
  return true;
}

// Forgets what a replay's start put aside (under st->lk: another save, or none, is the store's now)
static void store_drop_kept(ModStore* st) {
  smap_free(st->kept);
  st->held = false;
}

// --- transactions (bh_lua.h / bh_wasm.h entries) ----------------------------------------------------------------------------

static void store_tx_begin(Mod& m) {
  ModStore* st = m.store;
  if (!st) return;
  AcquireSRWLockExclusive(&st->lk);
  if (st->tx_depth++ == 0) {
    st->tx_bad = false;
    st->tx_epoch = st->epoch;
  }
  ReleaseSRWLockExclusive(&st->lk);
}
static void store_tx_end(Mod& m, bool ok) {
  ModStore* st = m.store;
  if (!st) return;
  AcquireSRWLockExclusive(&st->lk);
  if (!ok) st->tx_bad = true;
  if (st->tx_depth > 0 && --st->tx_depth == 0 && st->has_saved) {
    if (st->tx_bad && st->tx_epoch == st->epoch) {   // (rolled back: the state at the transaction's start)
      smap_free(st->live);
      st->live = st->saved;
    } else {
      smap_free(st->saved);
      if (st->tx_epoch == st->epoch) st->gen++;
    }
    st->saved = {};
    st->saved.bytes = 2;
    st->has_saved = false;
  }
  ReleaseSRWLockExclusive(&st->lk);
}
// Before a change (under lk): the transaction's start is kept once; outside any entry a change commits at once
static bool store_before_change(ModStore* st) {
  if (st->tx_depth == 0) {
    st->gen++;
    return true;
  }
  if (st->has_saved) return true;
  if (!smap_copy(st->live, st->saved)) return false;
  st->has_saved = true;
  return true;
}

// The committed state's data line (under lk; malloc'd)
static char* store_committed(ModStore* st, uint32_t* n, int32_t* ver) {
  const StoreMap& m = st->has_saved ? st->saved : st->live;
  char* b = (char*)malloc(m.bytes);
  if (!b) return nullptr;
  smap_serialize(m, b);
  *n = m.bytes;
  *ver = m.version;
  return b;
}

// Last write time of the profile's savedata.dat as Unix seconds (0: unknown)
static double store_save_mtime() {
  wchar_t p[1300];
  WIN32_FILE_ATTRIBUTE_DATA a;
  if (_snwprintf_s(p, _countof(p), _TRUNCATE, L"%s\\%s\\58410A7A\\00000001\\dchd_savedata\\savedata.dat",
                   g_store.root, g_store.xuid) < 0 ||
      !GetFileAttributesExW(p, GetFileExInfoStandard, &a))
    return 0;
  uint64_t t = (uint64_t)a.ftLastWriteTime.dwHighDateTime << 32 | a.ftLastWriteTime.dwLowDateTime;
  return (double)(t - 116444736000000000ull) / 1e7;
}

// save_id.json (information, v0.22 A): written with a profile's first store write; save_mtime renewed after a game
// commit's store write (first_seen kept)
static void store_save_id(const ModStore& st, bool after_commit) {
  wchar_t p[1300];
  if (!store_dir(p, _countof(p), st, L"save_id.json")) return;
  uint8_t* b = nullptr;
  size_t n = 0;
  bool missing = false;
  bool have = store_read_file(p, &b, &n, &missing);
  if (have && !after_commit) {
    free(b);
    return;
  }
  char first[64] = {0};
  if (have) {   // (keep first_seen)
    uint32_t r;
    char why[120];
    DataSet* ds = store_parse(b, n, &r, why, sizeof why);
    if (ds && dn_type(ds->nodes[r]) == DT_OBJ) {
      uint32_t x = ds_obj_get(ds, r, "first_seen", 10);
      if (x != kNoNode && dn_type(ds->nodes[x]) == DT_STR) {
        uint32_t fl;
        const char* fs = ds_str(ds, ds->nodes[x].u.a, &fl);
        bool clean = fl < sizeof first;
        for (uint32_t i = 0; clean && i < fl; i++) clean = fs[i] >= '0' && fs[i] <= 'Z';
        if (clean) memcpy(first, fs, fl);
      }
    }
    data_free(ds);
  }
  free(b);
  if (!first[0]) store_utc(first, sizeof first);
  char line[256], why[160];
  int k = snprintf(line, sizeof line,
                   "{\"format\":1,\"xuid\":\"%s\",\"first_seen\":\"%s\",\"save_size\":%u,\"save_mtime\":%.3f}\n",
                   g_store.xuid8, first, kStoreSaveSize, store_save_mtime());
  if (k > 0 && !store_write_atomic(p, nullptr, (const uint8_t*)line, (size_t)k, why, sizeof why))
    store_log("store: save_id.json not written (%s)", why);
}

// Writes one store's data line (under g_store.io; not under st->lk). true: on disk.
static bool store_write(Mod& m, ModStore* st, const char* data, uint32_t dn, int32_t ver, bool after_commit) {
  char why[200];
  if (!store_links_ok(st->uuid)) {
    mod_log(m, "store: write failed (hodmods or its -SAVES folder is a junction or link)");
    return false;
  }
  if (!store_make_dirs(*st)) {
    mod_log(m, "store: write failed (its folder can't be made, error %lu)", (unsigned long)GetLastError());
    return false;
  }
  wchar_t sp[1300], bp[1300];
  if (!store_dir(sp, _countof(sp), *st, L"store.json") || !store_dir(bp, _countof(bp), *st, L"store.json.bak")) {
    mod_log(m, "store: write failed (the path is too long)");
    return false;
  }
  AcquireSRWLockExclusive(&st->lk);   // (store_from: the source's bytes first, so they become the .bak)
  uint8_t* copy = st->copy_src;
  uint32_t cn = st->copy_len;
  st->copy_src = nullptr;
  ReleaseSRWLockExclusive(&st->lk);
  if (copy) {
    if (!store_exists(sp) && !store_write_atomic(sp, nullptr, copy, cn, why, sizeof why))
      mod_log(m, "store: the store_from copy was not placed (%s)", why);
    free(copy);
  }
  uint32_t fn = 0;
  uint8_t* file = store_encode(m.id, st->mod_r, ver, data, dn, &fn);
  if (!file) {
    mod_log(m, "store: write failed (no memory)");
    return false;
  }
  bool ok = store_write_atomic(sp, bp, file, fn, why, sizeof why);
  free(file);
  if (!ok) {
    mod_log(m, "store: write failed (%s)", why);
    return false;
  }
  store_save_id(*st, after_commit);
  return true;
}

// Reads one mod's store (the worker of the game's load; under nothing but st->lk for the swap)
static void store_load_one(Mod& m) {
  ModStore* st = m.store;
  StoreMap fresh = {};
  fresh.bytes = 2;
  uint8_t status = SS_NEW;
  uint8_t* copy = nullptr;
  uint32_t copy_n = 0;
  int32_t stamp = 0;   // (the used file's mod_version; a store_from source's is never compared)
  char why[300], why2[300];
  wchar_t sp[1300], bp[1300];
  if (!store_links_ok(st->uuid)) {
    mod_log(m, "store: hodmods or its -SAVES folder is a junction or link: off");
    status = SS_OFF;
  } else if (!store_dir(sp, _countof(sp), *st, L"store.json") || !store_dir(bp, _countof(bp), *st, L"store.json.bak")) {
    mod_log(m, "store: the path is too long: off");
    status = SS_OFF;
  } else {
    uint8_t* b = nullptr;
    size_t n = 0;
    bool miss_s = false, miss_b = false;
    bool rs = store_read_file(sp, &b, &n, &miss_s);
    StoreDecode ds = rs ? store_decode(b, n, fresh, why, sizeof why, &stamp) : SD_BAD;
    if (!rs) snprintf(why, sizeof why, miss_s ? "missing" : "unreadable");
    free(b);
    if (ds == SD_OK) status = SS_OK;
    else if (ds == SD_NEWER) status = SS_NEWER;
    else if (!rs && !miss_s) status = SS_IN_USE;
    else {
      smap_free(fresh);
      fresh.bytes = 2;
      bool rb = store_read_file(bp, &b, &n, &miss_b);
      StoreDecode db = rb ? store_decode(b, n, fresh, why2, sizeof why2, &stamp) : SD_BAD;
      if (!rb) snprintf(why2, sizeof why2, miss_b ? "missing" : "unreadable");
      free(b);
      if (db == SD_OK || db == SD_NEWER) {
        status = db == SD_OK ? SS_BACKUP : SS_NEWER;
        if (db == SD_OK) mod_log(m, "store: store.json %s: loaded store.json.bak", why);
      } else if (!rb && !miss_b) {   // (store.json is no good and the .bak can't be read now)
        status = SS_IN_USE;
      } else if (miss_s && miss_b) {
        smap_free(fresh);
        fresh.bytes = 2;
        status = SS_NEW;
        for (int i = 0; i < st->nfrom && !copy; i++) {   // (store_from: the first listed mod's that exists)
          ModStore src = {};
          memcpy(src.uuid, st->from[i], 33);
          for (int k = 0; k < 2 && !copy; k++) {
            wchar_t fp[1300];
            if (!store_links_ok(src.uuid) || !store_dir(fp, _countof(fp), src, k ? L"store.json.bak" : L"store.json"))
              break;
            bool fm;
            if (!store_read_file(fp, &b, &n, &fm)) {
              if (fm) continue;
              status = SS_IN_USE;   // (an import now would go without its data for good: the next load tries again)
              i = st->nfrom;
              break;
            }
            StoreMap got = {};
            got.bytes = 2;
            if (store_decode(b, n, got, why, sizeof why) == SD_OK) {
              smap_free(fresh);
              fresh = got;
              copy = b;
              copy_n = (uint32_t)n;
              status = SS_OK;
              mod_log(m, "store: started from %s's store (copied at its first write)", st->from[i]);
            } else {
              smap_free(got);
              free(b);
            }
          }
        }
      } else {   // (both unreadable, or one missing and one bad: the bad files set aside, an empty store)
        smap_free(fresh);
        fresh.bytes = 2;
        wchar_t stamp[32], to[1340];
        store_local_stamp(stamp, _countof(stamp));
        const wchar_t* bad[2] = {miss_s ? nullptr : sp, miss_b ? nullptr : bp};
        for (const wchar_t* f : bad)
          if (f && _snwprintf_s(to, _countof(to), _TRUNCATE, L"%s.bad-%s", f, stamp) > 0 && !MoveFileExW(f, to, 0))
            mod_log(m, "store: a bad file could not be set aside (error %lu)", (unsigned long)GetLastError());
        mod_log(m, "store: lost (store.json: %s; store.json.bak: %s): started empty", why, why2);
        status = SS_LOST;
      }
    }
  }
  if (status == SS_NEWER) {
    smap_free(fresh);
    fresh.bytes = 2;
    mod_log(m, "store: written by a newer HoD Tools (format > 1): read-only, left alone");
  }
  if (status == SS_IN_USE) {
    smap_free(fresh);
    fresh.bytes = 2;
    mod_log(m, "store: a store file is held by another program (or can't be read): read-only, left alone until the next load");
  }
  if (status != SS_OK && status != SS_BACKUP) stamp = 0;
  if (copy) stamp = 0;
  bool newer_mod = stamp > st->mod_r;
  AcquireSRWLockExclusive(&st->lk);
  smap_free(st->live);
  smap_free(st->saved);
  store_drop_kept(st);
  st->live = fresh;
  st->saved = {};
  st->saved.bytes = 2;
  st->has_saved = false;
  st->epoch++;
  st->status = status;
  st->stamp = stamp;
  st->newer_mod = newer_mod;
  bool say = newer_mod && !st->said_newer;
  if (say) st->said_newer = true;
  st->gen = st->disk_gen = 0;
  free(st->snap);
  st->snap = nullptr;
  free(st->copy_src);
  st->copy_src = copy;
  st->copy_len = copy_n;
  st->loaded = status != SS_OFF && status != SS_IN_USE;
  st->deliver = st->loaded && !st->ready;
  if (st->deliver) InterlockedExchange(&g_store.pending, 1);
  ReleaseSRWLockExclusive(&st->lk);
  if (say)
    mod_log(m, "store: written by version %d of this mod, this is version %d: store read-only", (int)stamp, (int)st->mod_r);
}

// The mods whose stores the hooks walk (bh_loader.h fills it)
static Mod* g_store_mods[0x10000];   // (one a mod at most: every mod index)
static int g_store_nmods;

// --- the hooks' entry points (features.h) ---------------------------------------------------------------------------------

// Off for good: its store is left alone. (A level script that sleeps is off too, but the save is loaded in the menu, where
// every one of them sleeps: its store is read then, or it would never be ready.)
static bool store_mod_gone(const Mod& m) {   // (asleep twice: it may fall asleep or wake between the reads)
  return !m.asleep.load() && m.off.load() && !m.asleep.load();
}

// 8259CF98's return with result 0 (the game loaded its save; a pool worker)
static void store_on_loaded() {
  if (!g_store.on) return;
  DWORD e = GetLastError();
  g_store.write_failed = false;
  if (store_lock_held() && store_resolve())
    for (int i = 0; i < g_store_nmods; i++)
      if (g_store_mods[i]->store && !store_mod_gone(*g_store_mods[i])) store_load_one(*g_store_mods[i]);
  SetLastError(e);
}

// 8247FE00 (the title's constructor): unwritten changes dropped, not ready until the next load
static void store_on_title() {
  if (!g_store.on) return;
  g_store.write_failed = false;
  for (int i = 0; i < g_store_nmods; i++) {
    ModStore* st = g_store_mods[i]->store;
    if (!st) continue;
    AcquireSRWLockExclusive(&st->lk);
    store_drop_kept(st);
    smap_free(st->live);
    smap_free(st->saved);
    st->live.bytes = st->saved.bytes = 2;
    st->has_saved = false;
    st->epoch++;
    st->ready = st->loaded = st->deliver = false;
    st->gen = st->disk_gen = 0;
    free(st->snap);
    st->snap = nullptr;
    free(st->copy_src);
    st->copy_src = nullptr;
    ReleaseSRWLockExclusive(&st->lk);
  }
}

// 8259E7B8 with op 2 (the game thread asks for a save write): every changed store's committed state, pending
static void store_on_request() {
  if (!g_store.on || g_store.lock_state != 1 || g_store.late_off) return;
  for (int i = 0; i < g_store_nmods; i++) {
    ModStore* st = g_store_mods[i]->store;
    if (!st) continue;
    AcquireSRWLockExclusive(&st->lk);
    if (!st->held && st->ready && st->status != SS_NEWER && st->status != SS_OFF && st->status != SS_IN_USE && st->gen != st->disk_gen) {
      uint32_t n = 0;
      int32_t ver = 0;
      char* b = store_committed(st, &n, &ver);
      if (b) {
        free(st->snap);
        st->snap = (uint8_t*)b;
        st->snap_len = n;
        st->snap_ver = ver;
        st->snap_gen = st->gen;   // (the committed generation: a transaction still open is not in it)
      }
    }
    ReleaseSRWLockExclusive(&st->lk);
  }
}

// Sets every mod's live folder aside (a new game save) and starts the stores empty ("new")
static void store_new_save() {
  wchar_t stamp[32];
  store_local_stamp(stamp, _countof(stamp));
  for (int i = 0; i < g_store_nmods; i++) {
    Mod& m = *g_store_mods[i];
    ModStore* st = m.store;
    if (!st) continue;
    char stamp8[32];
    store_w2u(stamp, stamp8, sizeof stamp8);
    for (int d = 0; d < (st->debug_store ? 2 : 1); d++) {   // (the live folder; a debug store's own one too)
      wchar_t live[1300], aside[1340];
      if (store_path(live, _countof(live), st->uuid, 3, d == 1, nullptr) && store_is_dir(live) &&
          store_links_ok(st->uuid) && _snwprintf_s(aside, _countof(aside), _TRUNCATE, L"%s.old-%s", live, stamp) > 0) {
        if (MoveFileExW(live, aside, 0))
          mod_log(m, "store: a new game save: the old %sstore set aside (%s.old-%s)", d ? "test " : "", g_store.xuid8, stamp8);
        else
          mod_log(m, "store: a new game save: the old %sstore could not be set aside (error %lu)", d ? "test " : "",
                  (unsigned long)GetLastError());
      }
    }
    if (store_mod_gone(m)) continue;
    AcquireSRWLockExclusive(&st->lk);
    store_drop_kept(st);
    smap_free(st->live);
    smap_free(st->saved);
    st->live.bytes = st->saved.bytes = 2;
    st->has_saved = false;
    st->epoch++;
    st->status = SS_NEW;
    st->stamp = 0, st->newer_mod = false;   // (a new store: this version's from now on)
    st->gen = st->disk_gen = 0;
    free(st->snap);
    st->snap = nullptr;
    free(st->copy_src);
    st->copy_src = nullptr;
    st->loaded = true;
    st->deliver = !st->ready;
    if (st->deliver) InterlockedExchange(&g_store.pending, 1);
    ReleaseSRWLockExclusive(&st->lk);
  }
}

// 8259CC08's return (the game's write ended on its worker): ok = result 0; fresh: it started with no save (+0xE8 0)
static void store_on_written(bool ok, bool fresh) {
  if (!g_store.on || g_store.lock_state != 1) return;
  DWORD e = GetLastError();
  if (ok && g_store.host_save_skipped && g_store.host_save_skipped()) {   // (the host skipped the game's write)
    ok = false;
    store_log("store: the game's save write was skipped (a refused save): the stores' commit is not made");
  }
  // after a failed write the game's own answer (+0xE8) says nothing about the next one: a write that failed late leaves a
  // new save known, one that failed while its file or folder was made forgets a loaded one. The first failed one decides.
  if (g_store.write_failed) fresh = g_store.failed_fresh;
  g_store.write_failed = !ok;
  g_store.failed_fresh = fresh;
  if (ok && fresh && store_resolve()) {
    AcquireSRWLockExclusive(&g_store.io);
    store_new_save();
    ReleaseSRWLockExclusive(&g_store.io);
  } else if (ok && !g_store.late_off) {
    AcquireSRWLockExclusive(&g_store.io);
    for (int i = 0; i < g_store_nmods; i++) {
      Mod& m = *g_store_mods[i];
      ModStore* st = m.store;
      if (!st) continue;
      AcquireSRWLockExclusive(&st->lk);
      uint8_t* snap = st->snap;
      uint32_t n = st->snap_len;
      int32_t ver = st->snap_ver;
      uint64_t g = st->snap_gen;
      st->snap = nullptr;
      bool stale = !snap || g <= st->disk_gen;   // (a flush wrote newer data meanwhile)
      ReleaseSRWLockExclusive(&st->lk);
      if (!stale && store_write(m, st, (const char*)snap, n, ver, true)) {
        AcquireSRWLockExclusive(&st->lk);
        if (g > st->disk_gen) st->disk_gen = g;
        ReleaseSRWLockExclusive(&st->lk);
      }
      free(snap);
    }
    ReleaseSRWLockExclusive(&g_store.io);
  } else {   // (the game's write failed: the snapshots go, the changes stay pending)
    for (int i = 0; i < g_store_nmods; i++) {
      ModStore* st = g_store_mods[i]->store;
      if (!st) continue;
      AcquireSRWLockExclusive(&st->lk);
      free(st->snap);
      st->snap = nullptr;
      ReleaseSRWLockExclusive(&st->lk);
    }
  }
  SetLastError(e);
}

// hod.store.flush() (bh_store_api.h): commits the open transaction so far and writes the store now. Under the mod's
// lock, on the game thread. false: nothing changed, too soon, or the write failed.
static bool store_flush(Mod& m) {
  ModStore* st = m.store;
  if (!st) return false;
  AcquireSRWLockExclusive(&st->lk);   // (the newer-version line, once, v0.24)
  store_refused_newer(m);
  ReleaseSRWLockExclusive(&st->lk);
  if (!store_writable(m)) return false;
  uint64_t now = GetTickCount64();
  AcquireSRWLockExclusive(&st->lk);
  if (st->held) {   // (a replay plays: nothing of it is written)
    ReleaseSRWLockExclusive(&st->lk);
    return false;
  }
  bool changed = st->has_saved || st->gen != st->disk_gen;
  bool soon = st->last_flush && now - st->last_flush < kStoreFlushMs;
  char* b = nullptr;
  uint32_t n = 0;
  int32_t ver = 0;
  uint64_t g = 0;
  if (changed && !soon) {
    if (st->has_saved) {   // (the transaction so far is committed: a later failure rolls back only what follows)
      smap_free(st->saved);
      st->saved = {};
      st->saved.bytes = 2;
      st->has_saved = false;
      st->gen++;
    }
    b = store_committed(st, &n, &ver);
    g = st->gen;
    st->last_flush = now;
  }
  ReleaseSRWLockExclusive(&st->lk);
  if (!b) return false;
  AcquireSRWLockExclusive(&g_store.io);
  bool ok = store_write(m, st, b, n, ver, false);
  if (ok) {   // (still under io: a save worker's older snapshot then sees this generation and is skipped)
    AcquireSRWLockExclusive(&st->lk);
    if (g > st->disk_gen) st->disk_gen = g;
    ReleaseSRWLockExclusive(&st->lk);
  }
  ReleaseSRWLockExclusive(&g_store.io);
  free(b);
  return ok;
}

// A replay starts (the game thread): every store's committed state is put aside. Held already: the first one stays.
static void store_hold() {
  for (int i = 0; i < g_store_nmods; i++) {
    Mod& m = *g_store_mods[i];
    ModStore* st = m.store;
    if (!st) continue;
    AcquireSRWLockExclusive(&st->lk);
    const bool failed = !st->held && !smap_copy(st->has_saved ? st->saved : st->live, st->kept);
    if (failed) store_drop_kept(st);
    else if (!st->held) st->held = true, st->kept_gen = st->gen;
    ReleaseSRWLockExclusive(&st->lk);
    if (failed) mod_log(m, "store: no memory to put it aside for a replay");
  }
}
// The replay's stage is over, its handlers too: the state put aside is the store's again, with what of it still waits for
// a write. Every mod gets store("loaded") again, also one that stored nothing meanwhile: what its scripts counted in
// memory is the replay's, and they would write that later. Nothing held: nothing done.
static void store_release() {
  for (int i = 0; i < g_store_nmods; i++) {
    ModStore* st = g_store_mods[i]->store;
    if (!st) continue;
    AcquireSRWLockExclusive(&st->lk);
    if (st->held) {
      smap_free(st->live);
      smap_free(st->saved);
      st->live = st->kept;
      st->kept = {};
      st->saved.bytes = 2;
      st->has_saved = false;
      st->epoch++;   // (a transaction still open must not roll back into the replay's data)
      if (st->loaded) {
        // (nothing was read: "new", "lost" and "backup" were the last load's news. A handler that sets a new player's
        //  values must not do that over what was stored since; gen starts at 0 with each load)
        if (st->kept_gen && (st->status == SS_NEW || st->status == SS_LOST || st->status == SS_BACKUP)) st->status = SS_OK;
        st->deliver = true;
        InterlockedExchange(&g_store.pending, 1);
      }
      st->gen = st->kept_gen;
      st->held = false;
    }
    ReleaseSRWLockExclusive(&st->lk);
  }
}

// The pending store events (bh_events.h delivers them): the mods whose store just loaded become ready. out: their
// indexes in g_store_mods order; returns how many.
static int store_take_pending(bool* which, int n) {
  if (!InterlockedExchange(&g_store.pending, 0)) return 0;
  int k = 0;
  for (int i = 0; i < g_store_nmods && i < n; i++) {
    which[i] = false;
    ModStore* st = g_store_mods[i]->store;
    if (!st) continue;
    AcquireSRWLockExclusive(&st->lk);
    if (st->deliver) {
      st->deliver = false;
      st->ready = true;
      which[i] = true;
      k++;
    }
    ReleaseSRWLockExclusive(&st->lk);
  }
  return k;
}

}  // namespace bh
