// dlcreuse.h: one official DLC enemy module, many drives (B-em-dlc-stock-beside-variant, 2026-12-13; design
// docs/research/proxy_notes/DLC_MODULE_REUSE_DESIGN.md).
//
// A stage with a stock official DLC enemy (DLC11:\dll\enemy\DLL_FCskl.dll) and a plain variant of it (a byte copy
// of the module under a case flip of its name, in the level's package: DLC17:\dll\enemy\DLL_fCskl.dll) loads the
// same fixed-base image twice from two drives. The runtime does not reuse the loaded module across drives, and its
// LoadUserModule writes the image over the live one before it refuses the duplicate: the game crashes.
//
// The proxy feature `dlc-module-reuse` (features.h, on without HOD_FEATURES) hooks the two load wrappers 826565F0 /
// 826565A8 (r3 the guest path -> r3 the handle) and the unload wrapper 82656530 (r3 the handle). While an official
// enemy module of a name is loaded through a slot here, a load of the same name from another drive is pointed at the
// slot's path (same length: DLCnn on both drives, a case flip keeps the name's length) for the call only, so the
// runtime's own same-path reuse runs. A slot lives exactly while its module is loaded through it (refs + inflight).
//
// This file is the pure logic (no guest memory, no runtime): the path filter, the slot table under one SRWLOCK (no
// thread_local, no dynamic init: DllMain stays tiny). features.h's handlers read and write the guest path around
// next(). Test: tests/harness/test_dlcreuse.cpp (build_dlcreuse.cmd).
#pragma once

#include <windows.h>

#include <cctype>
#include <cstdint>
#include <cstdio>
#include <cstring>

namespace dlcreuse {

constexpr int kMaxSlots = 64, kMaxPath = 64, kMaxName = 24;

// The file name (lower case, without ".dll") of an official enemy module path `DLCnn:\dll\enemy\<name>.dll`, name
// 1..24 of [A-Za-z0-9_]; false for anything else (player, shot and skill modules, game:, DLC5:, DLC100:).
// path: len bytes (no terminator needed). out: kMaxName + 1 bytes.
inline bool match(const char* path, int len, char* out) {
  static const char kHead[] = ":\\dll\\enemy\\";   // (after DLCnn)
  const int head = 5 + (int)sizeof kHead - 1;       // "DLCnn:\dll\enemy\"
  if (len < head + 1 + 4 || len >= kMaxPath) return false;
  if (memcmp(path, "DLC", 3) || !isdigit((unsigned char)path[3]) || !isdigit((unsigned char)path[4])) return false;
  if (memcmp(path + 5, kHead, sizeof kHead - 1)) return false;
  if (memcmp(path + len - 4, ".dll", 4)) return false;
  const int n = len - 4 - head;
  if (n < 1 || n > kMaxName) return false;
  for (int i = 0; i < n; i++) {
    const char ch = path[head + i];
    if (!(isalnum((unsigned char)ch) || ch == '_')) return false;
    out[i] = (char)tolower((unsigned char)ch);
  }
  out[n] = 0;
  return true;
}

struct Slot {
  bool used;
  char name[kMaxName + 1];   // lower case
  char path[kMaxPath];       // the first load's path (the drive whose image is live)
  int len;
  uint32_t handle;           // 0 until a load through it returned one
  int refs;                  // loads that returned the handle, minus unloads of it
  int inflight;              // loads between begin_load and end_load
  bool reused;               // a load from another drive was pointed here (its freeing is logged)
};

// What one load does (kept on the caller's stack between begin_load and end_load)
struct Plan {
  int slot = -1;           // -1: pass through, nothing counted
  bool rewrite = false;    // write `path` (len bytes) over the guest path for the call, then put the original back
  char path[kMaxPath];
};

using LogFn = void (*)(const char* fmt, ...);
using HasHostLibFn = bool (*)(const char* name_lc);   // harmonyrecomp_<name>.dll next to the exe

struct Table {
  SRWLOCK lock;   // (zero = SRWLOCK_INIT)
  Slot slots[kMaxSlots];
  // host library answers, cached per name (a name tested once per run)
  struct Known {
    char name[kMaxName + 1];
    bool has;
  } known[kMaxSlots];
  int nknown;
  LogFn log;
  HasHostLibFn has_host_lib;
  volatile LONG said;   // bits: once-only log lines (1 length, 2 handle, 4 full, 8 cache)
};

inline void say_once(Table& t, LONG bit, const char* fmt, const char* a, const char* b) {
  if (!t.log || (InterlockedOr(&t.said, bit) & bit)) return;
  t.log(fmt, a, b);
}

// Whether `name` has a host library (cached; the file test runs outside the lock)
inline bool host_lib(Table& t, const char* name) {
  AcquireSRWLockShared(&t.lock);
  for (int i = 0; i < t.nknown; i++)
    if (!strcmp(t.known[i].name, name)) {
      const bool has = t.known[i].has;
      ReleaseSRWLockShared(&t.lock);
      return has;
    }
  ReleaseSRWLockShared(&t.lock);
  const bool has = t.has_host_lib && t.has_host_lib(name);
  AcquireSRWLockExclusive(&t.lock);
  bool seen = false;
  for (int i = 0; i < t.nknown && !seen; i++) seen = !strcmp(t.known[i].name, name);
  if (!seen && t.nknown < kMaxSlots) {
    strcpy_s(t.known[t.nknown].name, sizeof t.known[0].name, name);
    t.known[t.nknown++].has = has;
  }
  ReleaseSRWLockExclusive(&t.lock);
  return has;
}

// Before the load: path is the caller's copy of the guest path (NUL-terminated).
inline Plan begin_load(Table& t, const char* path) {
  Plan p;
  const int len = (int)strnlen(path, kMaxPath);
  char name[kMaxName + 1];
  if (!match(path, len, name) || !host_lib(t, name)) return p;
  AcquireSRWLockExclusive(&t.lock);
  int free_at = -1;
  for (int i = 0; i < kMaxSlots; i++) {
    Slot& s = t.slots[i];
    if (!s.used) {
      if (free_at < 0) free_at = i;
      continue;
    }
    if (strcmp(s.name, name)) continue;
    if (s.len != len) {   // (another drive format: no rewrite, nothing counted; the tools' guard has to stay)
      ReleaseSRWLockExclusive(&t.lock);
      say_once(t, 1, "dlc modules: %s: the loaded path %s has another length: not reused", path, s.path);
      return p;
    }
    p.slot = i;
    if (memcmp(s.path, path, len)) {
      p.rewrite = true;
      memcpy(p.path, s.path, len);
      s.reused = true;
    }
    s.inflight++;
    ReleaseSRWLockExclusive(&t.lock);
    return p;
  }
  if (free_at < 0) {
    ReleaseSRWLockExclusive(&t.lock);
    say_once(t, 4, "dlc modules: the table is full (%s%s): passed through", path, "");
    return p;
  }
  Slot& s = t.slots[free_at];   // (claimed before the load: a second drive's load meanwhile waits on this path)
  s.used = true;
  strcpy_s(s.name, sizeof s.name, name);
  memcpy(s.path, path, len);
  s.path[len] = 0;
  s.len = len;
  s.handle = 0;
  s.refs = 0;
  s.inflight = 1;
  p.slot = free_at;
  ReleaseSRWLockExclusive(&t.lock);
  return p;
}

// Frees the slot when nothing holds it; true when a reused slot was freed (`name` gets its name, for the log)
inline bool free_if_idle(Slot& s, char* name) {
  if (s.refs > 0 || s.inflight > 0) return false;
  const bool said = s.reused;
  if (said) strcpy_s(name, kMaxName + 1, s.name);
  memset(&s, 0, sizeof s);
  return said;
}
inline void say_freed(Table& t, bool freed, const char* name) {
  if (freed && t.log) t.log("dlc modules: %s: the last reference is gone, its slot freed%s", name, "");
}

// After the load: handle is what it returned (0 failed)
inline void end_load(Table& t, const Plan& p, uint32_t handle) {
  if (p.slot < 0) return;
  AcquireSRWLockExclusive(&t.lock);
  Slot& s = t.slots[p.slot];
  s.inflight--;
  char other[kMaxPath + 24] = "";
  if (handle) {
    if (!s.handle) s.handle = handle;
    if (s.handle == handle)
      s.refs++;
    else
      snprintf(other, sizeof other, "%s (%08X, the slot's %08X)", s.path, (unsigned)handle, (unsigned)s.handle);
  }
  char name[kMaxName + 1];
  const bool freed = free_if_idle(s, name);
  ReleaseSRWLockExclusive(&t.lock);
  say_freed(t, freed, name);
  if (other[0]) say_once(t, 2, "dlc modules: %s: a reused load returned another handle%s: not counted", other, "");
}

// After an unload of `handle` (whatever it returned: one reference per stand-in, released by its destructor)
inline void unloaded(Table& t, uint32_t handle) {
  if (!handle) return;
  char name[kMaxName + 1];
  bool freed = false;
  AcquireSRWLockExclusive(&t.lock);
  for (Slot& s : t.slots)
    if (s.used && s.handle == handle && s.refs > 0) {
      if (--s.refs == 0) s.handle = 0;   // (a load still in flight sets the handle its own load returns)
      freed = free_if_idle(s, name);
      break;
    }
  ReleaseSRWLockExclusive(&t.lock);
  say_freed(t, freed, name);
}

// One load: guest is the guest path's bytes (host pointer, path's length + 1 readable and writable), path the
// caller's NUL-terminated copy of them. call() runs the rest of the chain and returns the handle it got. The slot's path
// is written over the guest bytes for the call only. said(name, len, slot path) is told about each rewrite.
template <class Call, class Said>
inline uint32_t around_load(Table& t, uint8_t* guest, const char* path, Call&& call, Said&& said) {
  const Plan pl = begin_load(t, path);
  const int len = (int)strnlen(path, kMaxPath);
  if (pl.rewrite) {
    memcpy(guest, pl.path, len);
    said(path, len, pl.path);
  }
  const uint32_t h = call();
  if (pl.rewrite) memcpy(guest, path, len);   // (nothing after the call sees the rewrite)
  end_load(t, pl, h);
  return h;
}

// Slots in use (tests and the log)
inline int used(Table& t) {
  int n = 0;
  AcquireSRWLockShared(&t.lock);
  for (const Slot& s : t.slots) n += s.used;
  ReleaseSRWLockShared(&t.lock);
  return n;
}

}  // namespace dlcreuse
