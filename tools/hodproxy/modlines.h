// hodmods\modules.txt line rules that need no game or runtime (hodproxy.cpp read_modules; test: test_modlines.cpp).
//
// Shot-module pool (mark "hodshotmodules 3", pool size mark "hodshotpool 32"; 2026-12-01, the Mod Loader's A1/A2
// design "proxy follow-up"):
// - a mod's own shot module: dll/shot/dllshot<1-24 of a-z 0-9>.dll (the runtime's lower-case key), never the official
//   dllshotfcaxe nor a path the exe registers itself (hodproxy.cpp checks that), for any mod: no mod's names are listed;
// - a clone line (dll/enemy or dll/shot) may carry a fourth field, its clone slot: "|0x8XX00000", one of the 64 slots
//   (hodlib/enemyclone SLOTS): 0-31 at 0x86000000-0x87F00000, 32-63 at 0x89F00000-0x8BE00000 (2026-12-08; before, the
//   32 slots of the first run only). Older proxies refuse a line with it, so the tools write it only when the proxy
//   holds the "hodshotmodules 3" mark, and for slots 32-63 only when the pool mark says 64;
// - two lines with one guest path are kept once when they are the same line, and both refused otherwise (two packages
//   offering one name: neither wins by list order); two clone lines naming one slot are both refused;
// - at most kShotPool shot modules (the slot count: every clone needs its own slot); later ones are refused.
// The seven Catacombs names (dllshotpworm ... dllshotsoulsbomb) are plain cases of the rule.
#pragma once
#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <string>
#include <vector>

namespace modlines {

// The clone slots: two runs of 32, 1 MB each (docs/research/ENEMY_DLLS.md §6.4)
constexpr uint32_t kSlotSize = 0x100000;
constexpr uint32_t kSlotRun0 = 0x86000000, kSlotRun1 = 0x89F00000, kSlotsPerRun = 32;
constexpr int kShotPool = 64;   // (== the clone slot count; the mark says it: keep "hodshotpool 64" in step)

inline bool clone_slot_ok(uint32_t v) {
  if (v % kSlotSize) return false;
  return (v >= kSlotRun0 && (v - kSlotRun0) / kSlotSize < kSlotsPerRun) ||
         (v >= kSlotRun1 && (v - kSlotRun1) / kSlotSize < kSlotsPerRun);
}
constexpr size_t kShotNameMin = 1, kShotNameMax = 24;

inline bool lower_alnum(char c) { return (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9'); }

// dll/shot/dllshot<1-24 of a-z 0-9>.dll, not the official dllshotfcaxe (the exe check is the caller's)
inline bool shot_path_ok(const std::string& g) {
  static const char pre[] = "dll/shot/dllshot";
  const size_t np = sizeof pre - 1;
  if (g.size() < np + kShotNameMin + 4 || g.size() > np + kShotNameMax + 4) return false;
  if (g.compare(0, np, pre) || g.compare(g.size() - 4, 4, ".dll") || g == "dll/shot/dllshotfcaxe.dll") return false;
  for (size_t i = np; i < g.size() - 4; i++)
    if (!lower_alnum(g[i])) return false;
  return true;
}

// "0x" + 8 hex digits (either case), one of the clone slots
inline bool parse_slot(const std::string& s, uint32_t* out) {
  if (s.size() != 10 || s[0] != '0' || (s[1] != 'x' && s[1] != 'X')) return false;
  uint32_t v = 0;
  for (size_t i = 2; i < 10; i++) {
    char c = s[i];
    int d = c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : c >= 'A' && c <= 'F' ? c - 'A' + 10 : -1;
    if (d < 0) return false;
    v = v << 4 | (uint32_t)d;
  }
  if (!clone_slot_ok(v)) return false;
  *out = v;
  return true;
}

// A module line's fields after "module ": guest|pe|lib or guest|pe|lib|slot (slot text, empty when absent).
// False when there are fewer than three fields or more than four.
inline bool split_fields(const std::string& rest, std::string* guest, std::string* pe, std::string* lib, std::string* slot) {
  std::vector<std::string> f;
  size_t s = 0;
  for (;;) {
    size_t p = rest.find('|', s);
    f.push_back(rest.substr(s, p == std::string::npos ? std::string::npos : p - s));
    if (p == std::string::npos) break;
    s = p + 1;
  }
  if (f.size() < 3 || f.size() > 4 || (f.size() == 4 && f[3].empty())) return false;   // (a trailing "|": malformed)
  *guest = f[0], *pe = f[1], *lib = f[2], *slot = f.size() == 4 ? f[3] : std::string();
  return true;
}

struct Entry {
  std::string guest, pe, lib;
  uint32_t slot = 0;   // (0: the line names none)
  bool shot = false;
};

inline bool operator==(const Entry& a, const Entry& b) {
  return a.guest == b.guest && a.pe == b.pe && a.lib == b.lib && a.slot == b.slot && a.shot == b.shot;
}

// The rules across lines: duplicate names and slots, the shot pool. Returns the kept entries in list order; `log`
// gets one line per refusal (printf-style, a single %s argument).
template <class Log>
std::vector<Entry> resolve(const std::vector<Entry>& in, Log log) {
  std::vector<char> drop(in.size(), 0);
  char msg[400];
  for (size_t i = 0; i < in.size(); i++) {
    if (drop[i] == 2) continue;   // (already dealt with as part of an earlier name's group)
    bool clash = false;
    for (size_t j = i + 1; j < in.size(); j++)
      if (in[j].guest == in[i].guest && (in[j].pe != in[i].pe || in[j].lib != in[i].lib || in[j].slot != in[i].slot)) clash = true;
    for (size_t j = i + 1; j < in.size(); j++)
      if (in[j].guest == in[i].guest) drop[j] = 2;
    if (clash) {
      drop[i] = 2;
      snprintf(msg, sizeof msg, "modules: %s is offered by two different lines (two packages with one module name?): none registered", in[i].guest.c_str());
      log(msg);
    } else if (std::count(in.begin() + i + 1, in.end(), in[i]) > 0) {
      snprintf(msg, sizeof msg, "modules: %s listed more than once (the same line): registered once", in[i].guest.c_str());
      log(msg);
    }
  }
  // (a name's later lines were dropped above; its first line stands for it, or none on a clash)
  std::vector<size_t> keep;
  for (size_t i = 0; i < in.size(); i++)
    if (!drop[i]) keep.push_back(i);
  // two clone lines naming one slot: both refused
  std::vector<char> slot_bad(in.size(), 0);
  for (size_t a = 0; a < keep.size(); a++)
    for (size_t b = a + 1; b < keep.size(); b++)
      if (in[keep[a]].slot && in[keep[a]].slot == in[keep[b]].slot) slot_bad[keep[a]] = slot_bad[keep[b]] = 1;
  std::vector<Entry> out;
  int shots = 0;
  for (size_t i : keep) {
    if (slot_bad[i]) {
      snprintf(msg, sizeof msg, "modules: %s: its clone slot 0x%08X is another module's too: none of them registered", in[i].guest.c_str(), in[i].slot);
      log(msg);
      continue;
    }
    if (in[i].shot && ++shots > kShotPool) {
      snprintf(msg, sizeof msg, "modules: %s: the shot module pool is full (%d): not registered", in[i].guest.c_str(), kShotPool);
      log(msg);
      continue;
    }
    out.push_back(in[i]);
  }
  return out;
}

}  // namespace modlines
