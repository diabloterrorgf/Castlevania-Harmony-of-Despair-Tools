// stagelist.h: "stage-list-99", room for 99 entries in Single Player -> Select a Chapter (docs/research/DLC_99_AND_HODPATCH.md
// §7.2 and §11.3 step 5; T-proxy-chapters-over-32). Named in HOD_FEATURES by the Mod Loader's Start only when the
// game's chapter list holds more than 32 stages, and only with a placed proxy that carries the mark "hodstagelist99 1".
// Generic: no mod's ids, numbers or files.
//
// The chapter-select screen (allocated by sub_82417E48, vtable 0x821E8798) keeps 32 slots of 24 bytes at +120..+887,
// then the two difficulty lists (+884..+919) and its parent pointer (+920). Here the object grows from 924 to 2,532
// bytes: the 99 slots sit at +120..+2495 and the fields after them move by 1,608 bytes (67 x 24) to +2492..+2531. Every
// change is one immediate (imm32 or disp32) of the recompiled host code, so no instruction changes length and nothing
// else moves:
//   - the allocation size 924 -> 2532 (sub_82417E48);
//   - the slot constructor's count 32 -> 99 and its two unrolled "remaining" counts 31 -> 98 (sub_824142B0);
//   - the slot release loop 31 -> 98 (sub_82414780);
//   - every +884..+924 field reference in the nine chapter-select functions (28 sites).
// The slots keep their base +120, so their own accesses (disp8, or (position+5)*24) stay as they are.
//
// How: at the proxy's boot, before any guest thread runs (so before the screen can be built), each function's host
// code is found through the runtime's dispatcher and its extent through the exe's unwind table (.pdata); in it every
// site's instruction bytes (with the old immediate) are counted, and each count must be exactly the one Wrexxial
// v0.6.0 has (gen'd from its exe: tools/hodlib/test_stagelist.py checks the table against it). A count that differs
// (another game version, or a Setup build that compiled the function another way) writes nothing (a part written
// alone would crash Select a Chapter) and stops the game at boot with a message: it was named because more than 32
// stages are installed, which the unpatched screen can't hold. Then all 33 immediates are written at once, each page given back its
// own protection. Nothing is written into the install or the exe file.
// Log lines start "stage-list-99:".
#pragma once

#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include <algorithm>
#include <vector>

#include "selectgrow.h"   // (the grown layout's offset for the object's other readers: chapters.h's panel hook)

namespace stagelist {

static const char kMark[] = "hodstagelist99 1";   // (the Mod Loader looks for these bytes: hodmods.STAGELIST_MARK)
static const char kId[] = "stage-list-99";
constexpr int kSlots = 99, kOldSize = 924, kNewSize = 2532;

// One instruction form in one function: its bytes (with the old immediate at `at`, 4 bytes little-endian), how many
// times those bytes are in the function, and the new immediate for all of them.
struct Site {
  uint32_t guest;
  uint8_t bytes[11];
  uint8_t n, at;
  uint32_t from, to;
  uint8_t count;
  const char* what;
};
// Wrexxial v0.6.0 (harmonyrecomp.exe of the tools' reference build; DLC_99 §7.2 lists the v0.3.1 sites, which have the
// same forms in the same functions)
static const Site kSites[] = {
    {0x82414180, {0xB8, 0x98, 0x03, 0x00, 0x00}, 5, 1, 0x398, 0x9E0, 1, "parent +920"},
    {0x824142B0, {0x48, 0xC7, 0x87, 0x08, 0x01, 0x00, 0x00, 0x20, 0x00, 0x00, 0x00}, 11, 7, 0x20, 0x63, 1, "slot count 32"},
    {0x824142B0, {0x41, 0xB9, 0x1F, 0x00, 0x00, 0x00}, 6, 2, 0x1F, 0x62, 1, "slots remaining 31"},
    {0x824142B0, {0x41, 0xBA, 0x1F, 0x00, 0x00, 0x00}, 6, 2, 0x1F, 0x62, 1, "slots remaining 31"},
    {0x824142B0, {0x4C, 0x8D, 0x80, 0x74, 0x03, 0x00, 0x00}, 7, 3, 0x374, 0x9BC, 1, "+884"},
    {0x824142B0, {0x44, 0x8D, 0x80, 0x98, 0x03, 0x00, 0x00}, 7, 3, 0x398, 0x9E0, 1, "parent +920"},
    {0x82414380, {0x48, 0x05, 0x78, 0x03, 0x00, 0x00}, 6, 2, 0x378, 0x9C0, 1, "lists +888"},
    {0x82414380, {0x81, 0xC2, 0x80, 0x03, 0x00, 0x00}, 6, 2, 0x380, 0x9C8, 1, "lists +896"},
    {0x82414380, {0xB8, 0x7C, 0x03, 0x00, 0x00}, 5, 1, 0x37C, 0x9C4, 1, "lists +892"},
    {0x82414380, {0x81, 0xC1, 0x7C, 0x03, 0x00, 0x00}, 6, 2, 0x37C, 0x9C4, 1, "lists +892"},
    {0x82414380, {0x05, 0x7C, 0x03, 0x00, 0x00}, 5, 1, 0x37C, 0x9C4, 1, "lists +892"},
    {0x82414780, {0xB9, 0x80, 0x03, 0x00, 0x00}, 5, 1, 0x380, 0x9C8, 1, "lists +896"},
    {0x82414780, {0x48, 0x8D, 0x88, 0x98, 0x03, 0x00, 0x00}, 7, 3, 0x398, 0x9E0, 1, "parent +920"},
    {0x82414780, {0x48, 0x05, 0x9C, 0x03, 0x00, 0x00}, 6, 2, 0x39C, 0x9E4, 1, "end +924"},
    {0x82414780, {0xB8, 0x78, 0x03, 0x00, 0x00}, 5, 1, 0x378, 0x9C0, 1, "lists +888"},
    {0x82414780, {0x48, 0xC7, 0x87, 0xF0, 0x00, 0x00, 0x00, 0x1F, 0x00, 0x00, 0x00}, 11, 7, 0x1F, 0x62, 1, "release 31"},
    {0x82414908, {0x05, 0x98, 0x03, 0x00, 0x00}, 5, 1, 0x398, 0x9E0, 1, "parent +920"},
    {0x82414908, {0xB8, 0x98, 0x03, 0x00, 0x00}, 5, 1, 0x398, 0x9E0, 5, "parent +920"},
    {0x82414908, {0x81, 0xC1, 0x7C, 0x03, 0x00, 0x00}, 6, 2, 0x37C, 0x9C4, 1, "lists +892"},
    {0x82414908, {0xBB, 0x98, 0x03, 0x00, 0x00}, 5, 1, 0x398, 0x9E0, 1, "parent +920"},
    {0x82415010, {0x81, 0xC1, 0x7C, 0x03, 0x00, 0x00}, 6, 2, 0x37C, 0x9C4, 1, "lists +892"},
    {0x82415780, {0x48, 0x05, 0x78, 0x03, 0x00, 0x00}, 6, 2, 0x378, 0x9C0, 1, "lists +888"},
    {0x82415780, {0x81, 0xC2, 0x80, 0x03, 0x00, 0x00}, 6, 2, 0x380, 0x9C8, 1, "lists +896"},
    {0x82415780, {0xB8, 0x7C, 0x03, 0x00, 0x00}, 5, 1, 0x37C, 0x9C4, 1, "lists +892"},
    {0x82415780, {0x81, 0xC1, 0x7C, 0x03, 0x00, 0x00}, 6, 2, 0x37C, 0x9C4, 1, "lists +892"},
    {0x824159E0, {0xB8, 0x7C, 0x03, 0x00, 0x00}, 5, 1, 0x37C, 0x9C4, 1, "lists +892"},
    {0x82415AF8, {0x48, 0x8D, 0x88, 0x7C, 0x03, 0x00, 0x00}, 7, 3, 0x37C, 0x9C4, 1, "lists +892"},
    {0x82415AF8, {0xB9, 0x80, 0x03, 0x00, 0x00}, 5, 1, 0x380, 0x9C8, 1, "lists +896"},
    {0x82417E48, {0x48, 0xC7, 0x47, 0x20, 0x9C, 0x03, 0x00, 0x00}, 8, 4, 0x39C, 0x9E4, 1, "object size 924"},
};
constexpr int kSiteRows = (int)(sizeof kSites / sizeof kSites[0]);
constexpr int kPrologue = 16;   // (no site in a function's first bytes: the hub's entry jump and trampoline live there)

// A function's host code: [lo, hi), or lo null when it isn't found
struct Range {
  const uint8_t* lo;
  const uint8_t* hi;
};
// One immediate to write
struct Write {
  uint8_t* at;
  uint32_t value;
};

// The writes for every row, or false with why (nothing to write). range_of: a function's host code by guest address.
template <class RangeOf>
static bool plan(RangeOf range_of, std::vector<Write>& out, char* why, size_t wn) {
  out.clear();
  for (int r = 0; r < kSiteRows; r++) {
    const Site& s = kSites[r];
    uint32_t old;
    memcpy(&old, s.bytes + s.at, 4);
    if (s.n > sizeof s.bytes || s.at + 4 > s.n || old != s.from) {   // (a table slip)
      snprintf(why, wn, "the site table's row %d is not consistent", r);
      return false;
    }
    Range f = range_of(s.guest);
    if (!f.lo || f.hi <= f.lo + kPrologue) {
      snprintf(why, wn, "sub_%08X's host code was not found", (unsigned)s.guest);
      return false;
    }
    int found = 0;
    for (const uint8_t* p = f.lo; p + s.n <= f.hi; p++) {
      if (memcmp(p, s.bytes, s.n)) continue;
      if (++found > s.count) break;
      if (p < f.lo + kPrologue) {
        snprintf(why, wn, "sub_%08X: a %s site in its first %d bytes", (unsigned)s.guest, s.what, kPrologue);
        return false;
      }
      out.push_back({const_cast<uint8_t*>(p) + s.at, s.to});
    }
    if (found != s.count) {
      snprintf(why, wn, "sub_%08X: its %s form is there %s%d time%s, not %d: compiled differently or another game version",
               (unsigned)s.guest, s.what, found > s.count ? "over " : "", found > s.count ? s.count : found,
               found == 1 ? "" : "s", (int)s.count);
      out.clear();
      return false;
    }
  }
  for (size_t i = 0; i < out.size(); i++)   // (two rows on the same bytes: a table slip)
    for (size_t j = 0; j < i; j++)
      if (out[i].at < out[j].at + 4 && out[j].at < out[i].at + 4) {
        snprintf(why, wn, "two sites overlap");
        out.clear();
        return false;
      }
  return true;
}

#ifndef STAGELIST_NO_HOST
// The host code of a guest function: from the dispatcher's answer to the end of its unwind entry in the exe
template <class GetFn>
static Range host_range(GetFn get, void* disp, uint32_t guest) {
  HMODULE exe = GetModuleHandleW(nullptr);
  auto* nt = (IMAGE_NT_HEADERS*)((BYTE*)exe + ((IMAGE_DOS_HEADER*)exe)->e_lfanew);
  const uint8_t *lo = (const uint8_t*)exe, *hi = lo + nt->OptionalHeader.SizeOfImage;
  const uint8_t* host = (const uint8_t*)get(disp, guest);
  if (!host || host < lo || host >= hi) return {nullptr, nullptr};
  DWORD64 base = 0;
  PRUNTIME_FUNCTION rf = RtlLookupFunctionEntry((DWORD64)host, &base, nullptr);
  if (!rf || base != (DWORD64)lo || lo + rf->BeginAddress != host || rf->EndAddress <= rf->BeginAddress) return {nullptr, nullptr};
  const uint8_t* end = lo + rf->EndAddress;
  if (end > hi || !readable(host, (size_t)(end - host))) return {nullptr, nullptr};
  return {host, end};
}

// all the writes, or none: every page they touch made writable first (each given back its own protection after)
static bool apply(const std::vector<Write>& w) {
  std::vector<uintptr_t> pages;
  for (const Write& x : w)
    for (uintptr_t pg = (uintptr_t)x.at & ~uintptr_t(0xFFF); pg <= (((uintptr_t)x.at + 3) & ~uintptr_t(0xFFF)); pg += 0x1000)
      if (std::find(pages.begin(), pages.end(), pg) == pages.end()) pages.push_back(pg);
  std::vector<DWORD> old(pages.size());
  size_t k = 0;
  for (; k < pages.size(); k++)
    if (!VirtualProtect((void*)pages[k], 0x1000, PAGE_EXECUTE_READWRITE, &old[k])) break;
  DWORD t;
  if (k < pages.size()) {
    while (k-- > 0) VirtualProtect((void*)pages[k], 0x1000, old[k], &t);
    return false;
  }
  for (const Write& x : w) memcpy(x.at, &x.value, 4);
  for (k = 0; k < pages.size(); k++) VirtualProtect((void*)pages[k], 0x1000, old[k], &t);
  for (const Write& x : w) FlushInstructionCache(GetCurrentProcess(), x.at, 4);
  return true;
}

// Named but not applied: the Mod Loader only names it when the list holds more than 32 stages, and the game's own
// 32-slot screen would then write past its object at Select a Chapter (memory corruption, a crash). So the game is
// stopped here, at boot, with a message, instead of running on. (STAGELIST_NO_STOP: the offline harness)
static void stop(const char* why) {
  logf("stage-list-99: off (%s): the game is stopped (more than 32 stages are installed, and Select a Chapter holds 32 "
       "without it)", why);
#ifndef STAGELIST_NO_STOP
  using BoxFn = int(WINAPI*)(HWND, LPCSTR, LPCSTR, UINT);   // (user32 by name: the proxy links kernel32 only; only
  HMODULE u = GetModuleHandleW(L"user32.dll");              // when already loaded: some callers hold the loader lock)
  auto box = u ? (BoxFn)GetProcAddress(u, "MessageBoxA") : nullptr;
  if (box) box(nullptr,
              "More than 32 chapters are installed, but the HoD proxy could not make room for them in Select a Chapter on "
              "this game build (see hodmods\\hodproxy.log, \"stage-list-99\").\n\nThe game is closed so it can't crash or "
              "damage memory there. Remove chapters in the Mod Loader until 32 or fewer are installed.",
              "HoD proxy: Select a Chapter", MB_OK | MB_ICONERROR | MB_SETFOREGROUND);
  TerminateProcess(GetCurrentProcess(), 1);
#endif
}

// At the proxy's boot, before the hub's jumps and before any guest thread runs; only when HOD_FEATURES names it
template <class GetFn>
static void boot(GetFn get, void* disp) {
  std::vector<Write> w;
  char why[200] = "";
  if (!plan([&](uint32_t g) { return host_range(get, disp, g); }, w, why, sizeof why)) return stop(why);
  if (!apply(w)) return stop("the game's code could not be made writable");
  selectgrow::g_grow = kNewSize - kOldSize;   // (only now: the screen's fields really moved)
  logf("stage-list-99: on (%s: %d immediates in %d rows; Select a Chapter holds %d entries, its object %d bytes, not %d)",
       kMark, (int)w.size(), kSiteRows, kSlots, kNewSize, kOldSize);
}
#endif

}  // namespace stagelist
