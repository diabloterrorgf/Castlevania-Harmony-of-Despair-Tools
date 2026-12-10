// An enemy's own sounds (hodlib/enemysounds.py): its voice bank VX_ENEMY_<tag> (and the VXJ_ twin) in its package's
// data\sound, loaded once a stage with the game's own bank load and played by cue name with the game's own positional
// play. Shared by the DLC module engine (hodai_engine.cpp: a clone's HAIS record) and the HoD proxy (hodproxy.cpp: a
// base-game copy's "sound" line); each passes its own readability test and does the two calls itself.
//
// The game's side (static reads of TU2's image, 2026-11-29; side-session-notes sound-runtime.md; not game-tested yet):
// - sub_825912B8(path): the bank load the stand-in's Init makes for a DLC boss's voices (822510C8, 82252200..82252294:
//   its +0xF3B4 "<mount>:" + "\data\sound\" + the DLL's slot-103 name, no extension). It needs a '\' (strrchr; none:
//   strlen(NULL)), takes the file name's prefix up to its first '_' (VX: group 2; with the voice-language flag
//   0x8291CB84 set VX_ becomes VXJ_, except a name ending in "SEL", which goes to group 4, never unloaded: tags never
//   end so), queues the .xsb and the .xwb in the loader's request ring (0x8291A2A0, 32 x 0x10C: +0 type 1 load / 2
//   unload, +0xC the path with its extension) and kicks the loader thread. len(path) <= 122 (two 0x80 buffers with
//   the swap and ".xsb"). Nothing returned; the path is copied.
// - At load completion the sound-bank list (array at *0x8291CCF8, capacity *0x8291CCF4, 0x10C an entry: +0 the path
//   as queued, after the swap, with ".xsb"; +0x100 its handle, non-zero in use) and the wave-bank list (*0x8291CCF0,
//   *0x8291CCEC, the same layout, ".xwb") hold it. At stage end the game unloads every group-2 bank itself (82479998,
//   825AEEE0), ours too: nothing to unload, and the lists say "not loaded" again in the next stage.
// - Each bank holds 2 of the ring's 32 requests while queued (*0x82902840 the live count; 825908D0 refuses past 32:
//   a refused .xwb leaves the .xsb queued and not kicked) and 2 of the 64 jobs (0x8291C420, 0x1C each, +0 -1 free)
//   until stage end, loaded or not: so one try a stage, and only with room.
// - sub_82239218(name, int x, int y, force 0): plays the cue of that name from any loaded bank (the first match), the
//   name copied (a VX_ name swapped to VXJ_ as the bank's); with force 0 only while the stage manager *0x8291D9C8's
//   flags +8 have 0x1000 (set at the stage's start, cleared at its teardown). An unknown cue plays nothing.
// - The stage: the stage manager's elapsed seconds (+0x50, float) start at 0 each stage and only grow: a new stage is
//   another manager or a smaller elapsed time (its address may repeat; *0x8291D918 is no identity).
#pragma once
#include <cstdint>
#include <cstdio>
#include <cstring>

namespace hodsnd {

constexpr uint32_t kLoad = 0x825912B8, kPlay = 0x82239218;
constexpr uint32_t kVoiceJp = 0x8291CB84, kRing = 0x8291A2A0, kRingN = 32, kRec = 0x10C, kRecPath = 0xC,
                   kLive = 0x82902840, kJobs = 0x8291C420, kJobsN = 64, kJob = 0x1C, kSbCap = 0x8291CCF4,
                   kSbPtr = 0x8291CCF8, kWbCap = 0x8291CCEC, kWbPtr = 0x8291CCF0, kEntry = 0x10C, kEntryHandle = 0x100,
                   kStageMgr = 0x8291D9C8, kMgrFlags = 8, kMgrElapsed = 0x50, kStageRunning = 0x1000;
constexpr int kMaxSounds = 16;
constexpr size_t kPathMax = 122, kTagMax = 24;

// guest address -> its offset from base: the SDK maps 0xE0000000 and up 0x1000 further on (REX_PHYS_HOST_OFFSET, as
// collshapes.h GA): the sound lists' arrays and the stage manager live up there (0 for the last page: never readable)
inline uint32_t host(uint32_t a) { return a < 0xE0000000u ? a : a < 0xFFFFF000u ? a + 0x1000u : 0u; }
inline uint32_t be32(const uint8_t* base, uint32_t a) {
  const uint8_t* p = base + host(a);
  return uint32_t(p[0]) << 24 | uint32_t(p[1]) << 16 | uint32_t(p[2]) << 8 | p[3];
}

// the two calls' code as read (fail closed: a word off, no sounds of its own): 825912B8's prologue and buffers,
// 82239218's prologue and its gate's read of the stage manager's flags (825993B0: +0x18, +0x24, +0x28)
template <typename CodeIs>
bool code_ok(CodeIs code_is) {
  static const uint32_t kLoadW[] = {0x7D8802A6u, 0x481C53F9u, 0x9421FE80u, 0x7C7D1B78u, 0x38A00080u, 0x38800000u};
  static const uint32_t kPlayW[] = {0x7D8802A6u, 0x9181FFF8u, 0x9421FF80u, 0x7C8B07B4u, 0x7CAA07B4u, 0xF9610050u};
  static const uint32_t kGateW[] = {0x817FD9C8u, 0x816B0008u, 0x556BA7FEu};
  for (uint32_t k = 0; k < 6; k++)
    if (!code_is(kLoad + 4 * k, kLoadW[k]) || !code_is(kPlay + 4 * k, kPlayW[k])) return false;
  static const uint32_t kGateAt[] = {0x825993C8u, 0x825993D4u, 0x825993D8u};   // (a null test between the first two)
  for (uint32_t k = 0; k < 3; k++)
    if (!code_is(kGateAt[k], kGateW[k])) return false;
  return true;
}

// `voice "VX_NAME"` (EXT 49, AI_ENGINE_SHARED_RULES.md §9): the game's sound table, 0x1683 names of 0x80 bytes
// (sub_82591790 builds its address at 0x825917AC / 0x825917B4: lis r11,0x8211; addi r11,r11,-0x6E40). The engines
// pass an entry's address to kPlay (82239218 -> 825993B0: a 'V' name goes through 825919B0, which copies it with
// VX_ / VXJ_ swapped to the voice language into its own buffer): the entry is only read.
constexpr uint32_t kSoundTable = 0x821091C0, kSoundTableN = 0x1683, kSoundTableRec = 0x80;
template <typename CodeIs>
bool table_ok(CodeIs code_is) {
  return code_is(0x825917ACu, 0x3D608211u) && code_is(0x825917B4u, 0x396B91C0u);
}
// the entry at a starts "VX_" and ends within its 0x80 bytes (Ok: bool(uint32_t guest address, uint32_t n), readable;
// the table is below 0xE0000000: no host offset)
template <typename Ok>
bool voice_entry_ok(const uint8_t* base, uint32_t a, Ok ok) {
  if (!ok(a, kSoundTableRec)) return false;
  const uint8_t* p = base + a;
  if (p[0] != 'V' || p[1] != 'X' || p[2] != '_') return false;
  for (uint32_t i = 3; i < kSoundTableRec; i++)
    if (!p[i]) return i > 3;
  return false;
}

inline bool tag_ok(const char* tag) {
  size_t n = strnlen(tag, kTagMax + 1);
  if (n == 0 || n > kTagMax) return false;
  for (size_t i = 0; i < n; i++) {
    char c = tag[i];
    if (!((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_')) return false;
  }
  return !(n >= 3 && !strcmp(tag + n - 3, "SEL"));   // (the game would put it in group 4: never unloaded)
}
// "<mount>:\data\sound\VX_ENEMY_<tag>" (mount without its colon); false when it would not fit the game's buffers
inline bool bank_path(char* out, size_t n, const char* mount, const char* tag) {
  if (!mount[0] || !tag_ok(tag)) return false;
  int k = snprintf(out, n, "%s:\\data\\sound\\VX_ENEMY_%s", mount, tag);
  return k > 0 && size_t(k) < n && size_t(k) <= kPathMax;
}
inline bool cue_name(char* out, size_t n, const char* tag, int i) {
  if (!tag_ok(tag) || i < 0 || i >= kMaxSounds) return false;
  int k = snprintf(out, n, "VX_%s_S%02d", tag, i);
  return k > 0 && size_t(k) < n;
}

// The per-stage state of one bank (one per clone module, one per base-game copy's settings)
struct Bank {
  uint32_t mgr = 0;      // (the stage manager and its elapsed time when last seen: a new stage resets the rest)
  float elapsed = -1;
  bool tried = false;    // (its load was asked this stage: never again this stage, each try holds 2 jobs)
  bool ready = false;    // (both its banks are in the game's lists this stage)
  float asked = 0;       // (the stage's elapsed seconds when it was asked: kGiveUp later, no more looking this stage)
};
constexpr float kGiveUp = 10.0f;   // (s: a small bank is ready in a few frames; one that never is costs no more)

// Mem: bool ok(uint32_t a, uint32_t n) (readable guest memory), base (guest memory as stored)
template <typename Ok>
struct Game {
  const uint8_t* base;
  Ok ok_raw;
  bool ok(uint32_t a, uint32_t n) { uint32_t h = host(a); return h && ok_raw(h, n); }
  bool str_is(uint32_t a, const char* s, size_t n) {   // the guest text at a is exactly s (n = strlen(s) < 0x100)
    return ok(a, uint32_t(n + 1)) && !memcmp(base + host(a), s, n) && base[host(a) + n] == 0;
  }
  bool in_list(uint32_t cap_at, uint32_t ptr_at, const char* name) {
    if (!ok(cap_at, 4) || !ok(ptr_at, 4)) return false;
    uint32_t cap = be32(base, cap_at), arr = be32(base, ptr_at), n = uint32_t(strlen(name));
    if (!arr || cap > 64 || !ok(arr, cap * kEntry)) return false;
    for (uint32_t j = 0; j < cap; j++) {
      uint32_t e = arr + j * kEntry;
      if (be32(base, e + kEntryHandle) && str_is(e, name, n)) return true;
    }
    return false;
  }
  // ring: any request of `type` (0: any live one) naming `name` (null: any name)
  bool in_ring(uint32_t type, const char* name) {
    if (!ok(kRing, kRingN * kRec)) return true;   // (unreadable: as if busy, nothing asked)
    size_t n = name ? strlen(name) : 0;
    for (uint32_t i = 0; i < kRingN; i++) {
      uint32_t r = kRing + i * kRec, t = be32(base, r);
      if (!t || (type && t != type)) continue;
      if (!name || str_is(r + kRecPath, name, n)) return true;
    }
    return false;
  }
  bool room_to_queue() {   // (4 requests and 4 jobs to spare: one bank takes 2 of each)
    if (!ok(kLive, 4) || be32(base, kLive) > kRingN - 4 || !ok(kJobs, kJobsN * kJob)) return false;
    int free = 0;
    for (uint32_t j = 0; j < kJobsN && free < 4; j++)
      if (be32(base, kJobs + j * kJob) == 0xFFFFFFFFu) free++;
    return free >= 4;
  }
  bool stage_running(uint32_t* mgr, float* elapsed) {
    if (!ok(kStageMgr, 4)) return false;
    uint32_t m = be32(base, kStageMgr);
    if (!m || !ok(m + kMgrElapsed, 4) || !ok(m + kMgrFlags, 4)) return false;
    uint32_t u = be32(base, m + kMgrElapsed);
    float f;
    memcpy(&f, &u, 4);
    *mgr = m;
    *elapsed = f;
    return (be32(base, m + kMgrFlags) & kStageRunning) != 0 && f == f;
  }
  // the names the lists will hold for path P (after the language swap): X ".xsb", W ".xwb"
  bool list_names(const char* path, char* x, char* w, size_t n) {
    const char* slash = strrchr(path, '\\');
    if (!slash || !ok(kVoiceJp, 4)) return false;
    char e[0x90];
    if (be32(base, kVoiceJp)) {   // (VX_ENEMY_.. -> VXJ_ENEMY_..: the file name from its first '_')
      const char* us = strchr(slash + 1, '_');
      if (!us) return false;
      int k = snprintf(e, sizeof e, "%.*s\\VXJ%s", int(slash - path), path, us);
      if (k <= 0 || size_t(k) >= sizeof e) return false;
    } else if (snprintf(e, sizeof e, "%s", path) >= int(sizeof e)) {
      return false;
    }
    return snprintf(x, n, "%s.xsb", e) < int(n) && snprintf(w, n, "%s.xwb", e) < int(n);
  }
};

// Each think of an enemy with own sounds: true when its bank should be asked for now (the caller then calls kLoad
// with the path in guest memory; b.tried is set here). Also keeps b.ready.
template <typename Ok>
bool want_load(Bank& b, Game<Ok>& g, const char* path) {
  uint32_t m = 0;
  float el = 0;
  bool running = g.stage_running(&m, &el);
  if (m && (m != b.mgr || el < b.elapsed)) b = Bank();   // (a new stage: the game unloaded last stage's banks)
  if (m) {
    b.mgr = m;
    b.elapsed = el;
  }
  if (b.ready || !running || (b.tried && el - b.asked > kGiveUp)) return false;
  char x[0xA0], w[0xA0];
  if (!g.list_names(path, x, w, sizeof x)) return false;
  bool sb = g.in_list(kSbCap, kSbPtr, x), wb = g.in_list(kWbCap, kWbPtr, w);
  if (sb && wb && !g.in_ring(1, w) && !g.in_ring(2, nullptr)) {
    b.ready = true;
    return false;
  }
  if (b.tried || sb || g.in_ring(0, x) || g.in_ring(0, w) || g.in_ring(2, nullptr) || !g.room_to_queue()) return false;
  b.tried = true;
  b.asked = el;
  return true;
}

}  // namespace hodsnd
