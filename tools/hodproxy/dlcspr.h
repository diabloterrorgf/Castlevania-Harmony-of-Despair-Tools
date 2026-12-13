// dlcspr.h: own sprite file names for recoloured DLC variants (B-em-dlc-variant-colours, 2026-12-13).
//
// A DLC variant (a record of a level's package that runs an official enemy module under a case flip of its name, no
// module of its own) draws from its own package: the stand-in's first update (0x822510C8, the vtable 0x821E1960 slot
// +8) builds each sprite path as the stand-in's mount ("DLC15:", kept at stand-in +0xF3B4 by its constructor
// 0x82250B78 from the spawn 0x8224C478's +92 lookup of the placed name) when the part's flag (+42 of its 132-byte
// entry at obj+696) is set, then the module's relative path (its vt+0x170, "data/enemy/DLL_FCskl/p_FCskl.opd"), and
// loads it through the sprite's vt+0x34 (0x8225BF80). The resource manager keys every file by its bare name
// (ENEMY_DLLS.md "Per-copy sprite sets"), so whatever loads "p_FCskl.opd" first in a stage is what every skeleton
// draws: the official soul shots load their enemy's sprites from the official package (dllshotSoulFCbone loads
// data/enemy/DLL_FCskl/p_FCskl.opd from Origins; GTC 7's run log: DLC09: before the variant), and so does a stock
// copy of the enemy placed in the same stage. The level's recolour then never shows.
//
// The tools (hodlib/customenemies._finalize) put a second copy of the recoloured set in the variant's folder under
// names of the same length that nothing else uses (copy_sprite_name: a 2-character code for the package and slot) and
// list it in hodmods\baseclones.txt: "dlcopd <game name> <folder> <stock main .opd> <own main .opd>". While a
// stand-in whose record name is listed runs its first update, its sprite loads whose path ends in
// "data/enemy/<folder>/<stock>" get the file name swapped for <own> in place (the same length: the caller's string is
// rewritten, nothing is allocated). The opd names its own palette and pages, so they follow. Nothing else changes:
// stock enemies, other variants and every other load keep their paths. A proxy without this reads the line as unknown
// and the variant draws from the stock-named recoloured set, as before.
// Test: tests/harness/test_dlcspr.cpp (build_dlcspr.cmd).
#pragma once
#include <cstddef>
#include <cstring>

namespace dlcspr {
constexpr int kMax = 256;   // (lines kept; the rest refused)
struct Entry {
  char name[17];     // the variant's record name (case as installed: the game's name hash is case-sensitive)
  char folder[33];   // its module's sprite folder, "DLL_FCskl"
  char stock[41];    // the main .opd its module names, "p_FCskl.opd"
  char own[41];      // the renamed copy's, the same length, "1afcskl.opd"
};

inline char low(char c) { return c >= 'A' && c <= 'Z' ? (char)(c - 'A' + 'a') : c; }
inline bool word_ch(char c) { return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_'; }

// a file name the tools write: word characters then ".opd", no "_arc" (sub_823D2280 cuts a stem at it)
inline bool opd_name(const char* s, size_t n) {
  if (n < 5 || n > 40 || strncmp(s + n - 4, ".opd", 4) != 0) return false;
  for (size_t i = 0; i + 4 < n; i++)
    if (!word_ch(s[i])) return false;
  for (size_t i = 0; i + 4 <= n; i++)
    if (low(s[i]) == '_' && low(s[i + 1]) == 'a' && low(s[i + 2]) == 'r' && low(s[i + 3]) == 'c') return false;
  return true;
}

// "dlcopd <name> <folder> <stock> <own>" into e; nullptr when kept, else why it is refused
inline const char* parse(const char* line, Entry& e) {
  if (strncmp(line, "dlcopd ", 7) != 0) return "not a dlcopd line";
  const char* f[4];
  size_t n[4];
  const char* p = line + 7;
  for (int i = 0; i < 4; i++) {
    f[i] = p;
    while (*p && *p != ' ') p++;
    n[i] = (size_t)(p - f[i]);
    if (!n[i]) return "not 'dlcopd <name> <folder> <stock .opd> <own .opd>'";
    if (i < 3) {
      if (*p != ' ') return "not 'dlcopd <name> <folder> <stock .opd> <own .opd>'";
      p++;
    }
  }
  if (*p) return "not 'dlcopd <name> <folder> <stock .opd> <own .opd>'";
  if (n[0] < 5 || n[0] > 16 || strncmp(f[0], "DLL_", 4) != 0) return "not a DLC variant's name";
  if (n[1] < 5 || n[1] > 32 || strncmp(f[1], "DLL_", 4) != 0) return "not a DLC sprite folder";
  for (int i = 0; i < 2; i++)
    for (size_t j = 0; j < n[i]; j++)
      if (!word_ch(f[i][j])) return "a name with other characters than letters, digits and _";
  if (!opd_name(f[2], n[2]) || !opd_name(f[3], n[3])) return "not a sprite file name the tools write";
  if (n[2] != n[3]) return "the own file name is not the stock one's length";
  bool same = true;
  for (size_t j = 0; j < n[2]; j++) same = same && low(f[2][j]) == low(f[3][j]);
  if (same) return "the own file name is the stock one";
  for (size_t j = 0; j < n[3]; j++)
    if (f[3][j] >= 'A' && f[3][j] <= 'Z') return "the own file name is not lower-case";
  memset(&e, 0, sizeof e);
  memcpy(e.name, f[0], n[0]);
  memcpy(e.folder, f[1], n[1]);
  memcpy(e.stock, f[2], n[2]);
  memcpy(e.own, f[3], n[3]);
  return nullptr;
}

// Where the file name of `path` (length n) starts when the path is "<drive>:[/ or \]data/enemy/<folder>/<stock>"
// (letters in any case, / or \ between the parts), else -1. The drive is anything before the first ':' with no
// separator in it, and is required: only a flagged part's path carries the package's mount, and the own-named
// files exist only there (an unflagged part's drive-less path stays the stock one).
inline long match(const char* path, size_t n, const Entry& e) {
  size_t at = 0;
  for (size_t i = 0; i < n; i++) {
    if (path[i] == '/' || path[i] == '\\') break;
    if (path[i] == ':') {
      at = i + 1;
      break;
    }
  }
  if (at < 2) return -1;   // (no drive, or an empty one)
  if (at < n && (path[at] == '/' || path[at] == '\\')) at++;
  auto part = [&](const char* s) {   // (one part, case-insensitive, then a separator)
    size_t k = strlen(s);
    if (at + k >= n) return false;
    for (size_t j = 0; j < k; j++)
      if (low(path[at + j]) != low(s[j])) return false;
    if (path[at + k] != '/' && path[at + k] != '\\') return false;
    at += k + 1;
    return true;
  };
  if (!part("data") || !part("enemy") || !part(e.folder)) return -1;
  size_t k = strlen(e.stock);
  if (n - at != k) return -1;
  for (size_t j = 0; j < k; j++)
    if (low(path[at + j]) != low(e.stock[j])) return -1;
  return (long)at;
}

// path (n chars, writable) rewritten in place to name e.own; false (unchanged) when it is not e's stock main file
inline bool rewrite(char* path, size_t n, const Entry& e) {
  long at = match(path, n, e);
  if (at < 0) return false;
  memcpy(path + at, e.own, strlen(e.own));
  return true;
}
}  // namespace dlcspr
