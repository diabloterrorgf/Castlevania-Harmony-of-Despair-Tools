// roster_probe.h: the character roster's RE probe (docs/research/CHARACTER_ROSTER_DESIGN.md §2 R1-R3), dev builds
// with -DHOD_ROSTER_PROBE=1 only (work/roster_dev/build_snap.cmd probe); the roster itself is roster.h.
//
// The probe, asked for by HOD_ROSTER_PROBE="<seat a> <seat b>" in the game's environment (two seats 12-15 that hold
// characters this start):
//   - after the character table's build (8245BFA8): logs every record (position, id, module path +0x05, model path
//     +0x205, menu art +0x1C5) and the id mask [table]+0x10;
//   - on Character Select (82411980, r3 the screen): logs the logical -> pad binding words of buttons 0-31 once; when
//     logical button 8 (RB on the 360 layout? the log says) is pressed: exchanges the two seats' records from +0x104 to
//     the end (the menu art, model path, stats, text ids, start items: never copied, so the model object and the
//     start-items container stay owned once), keeps each one's +0x00 id and +0x04 module path, exchanges the two
//     seats' 290 save bytes in the live save model, and reloads both rows' select art (825B5568 on the record's
//     +0x1C5, as the fill 82411668 does). The old art handles are left as they are (a leak per press: a probe).
// Nothing is written to disk. Everything is logged with the prefix "roster-probe:".
#pragma once

#include "hubcore.h"

namespace roster_probe {

constexpr uint32_t kTablePtr = 0x8291D968;   // (the character table object; +4 begin, +8 end, +0x10 the id mask)
constexpr uint32_t kRec = 0x328;             // (808 bytes a record)
constexpr uint32_t kSwapFrom = 0x104;        // (from the menu art paths to the end)
constexpr uint32_t kModel = 0x829345A0;      // (the save model, GameData + 4120: SAVE_NUMBER_KEYED_FIELDS §1)
constexpr uint32_t kFnLoadArt = 0x825B5568;  // (the fill's row art load: r3 a path, returns a handle)
constexpr uint32_t kFnGameData = 0x82223348; // (returns GameData; +4 the active user)
constexpr uint32_t kFnPressed = 0x82445228;  // (button, user): pressed this frame
constexpr uint32_t kInputBindings = 0x8291D964;   // ([this] + 4·(22 + b): the binding of logical button b, FAST_PLAY §3)
constexpr uint32_t kSwapButton = 8;
// the 290 save bytes per character: (offset of id 1's field, bytes per id), charsave.FIELDS
constexpr uint32_t kRows[9][2] = {{0x0028, 60}, {0x2478, 4}, {0x24B8, 4}, {0x24F8, 4}, {0x2538, 15},
                                  {0x2628, 1},  {0x2638, 200}, {0x32B8, 1}, {0x32C9, 1}};

static int g_a, g_b;   // the probe's seats (0: off)
static wchar_t g_alias_game[1024];  // HOD_ROSTER_PROBE_ALIAS="<absolute game path>|<absolute file>" (R3): toggled on each swap
static wchar_t g_alias_real[1024];
static bool g_alias_on, g_alias_only;
static bool g_loaded;
static SRWLOCK g_boot_lock = SRWLOCK_INIT;
static volatile LONG g_bind_logged, g_busy;

static bool probe_ready() {
  AcquireSRWLockExclusive(&g_boot_lock);
  if (!g_loaded) {
    g_loaded = true;
    char v[32] = {0};
    DWORD n = GetEnvironmentVariableA("HOD_ROSTER_PROBE", v, sizeof v);
    int a = 0, b = 0;
    if (n > 0 && n < sizeof v && sscanf(v, "%d %d", &a, &b) == 2 && a >= 12 && a <= 15 && b >= 12 && b <= 15 && a != b) {
      g_a = a, g_b = b;
      logf("roster-probe: on (seats %d and %d; swap on logical button %u)", a, b, (unsigned)kSwapButton);
      wchar_t al[1300] = {0};
      DWORD m = GetEnvironmentVariableW(L"HOD_ROSTER_PROBE_ALIAS", al, 1300);
      wchar_t* bar = m > 0 && m < 1300 ? wcschr(al, L'|') : nullptr;
      if (bar) {
        *bar = 0;
        wcsncpy_s(g_alias_game, al, _TRUNCATE);
        wcsncpy_s(g_alias_real, bar + 1, _TRUNCATE);
        char mode[16] = {0};
        g_alias_only = GetEnvironmentVariableA("HOD_ROSTER_PROBE_MODE", mode, sizeof mode) && !strcmp(mode, "alias");
        logf("roster-probe: alias test on '%ls' (toggled with each %s)", g_alias_game, g_alias_only ? "press: no swap" : "swap");
      }
    } else {
      logf("roster-probe: off (HOD_ROSTER_PROBE is not \"<seat> <seat>\" with two seats 12-15)");
    }
  }
  bool ok = g_a != 0;
  ReleaseSRWLockExclusive(&g_boot_lock);
  return ok;
}

static void pstr(uint8_t* b, uint32_t a, char* out, size_t n) {   // a length-byte string at a (its text from a + 1)
  uint32_t len = hubcore::rd8(b, a);
  if (len >= n) len = (uint32_t)n - 1;
  for (uint32_t i = 0; i < len; i++) {
    char ch = (char)hubcore::rd8(b, a + 1 + i);
    out[i] = ch >= 32 && ch < 127 ? ch : '?';
  }
  out[len] = 0;
}

// 8245BFA8: the table's build (after it)
static void table_built(const hub::Next& next, void* c, uint8_t* b) {
  next(c, b);
  uint32_t t = hubcore::rd(b, kTablePtr);
  if (!t) return logf("roster-probe: table built, but the table pointer is 0");
  uint32_t begin = hubcore::rd(b, t + 4), end = hubcore::rd(b, t + 8);
  uint32_t n = end > begin ? (end - begin) / kRec : 0;
  uint64_t gd = 0;
  hub::call(c, b, kFnGameData, nullptr, 0, &gd);
  logf("roster-probe: table built: %u records at %08X, id mask %08X, GameData %08X +0x3C %u", n, begin,
       hubcore::rd(b, t + 0x10), (uint32_t)gd, gd ? hubcore::rd(b, (uint32_t)gd + 0x3C) : 0);
  for (uint32_t i = 0; i < n && i < 40; i++) {
    uint32_t r = begin + i * kRec;
    char mod[80], model[80], art[80];
    pstr(b, r + 4, mod, sizeof mod);
    pstr(b, r + 0x204, model, sizeof model);
    pstr(b, r + 0x1C4, art, sizeof art);
    logf("roster-probe:   %2u id %2u module '%s' model '%s' art '%s' items %u", i, hubcore::rd(b, r), mod, model, art,
         (unsigned)hubcore::rd16(b, r + 0x316));
  }
}

static uint32_t record_of(uint8_t* b, uint32_t id, uint32_t* pos) {
  uint32_t t = hubcore::rd(b, kTablePtr);
  if (!t) return 0;
  uint32_t begin = hubcore::rd(b, t + 4), end = hubcore::rd(b, t + 8);
  for (uint32_t i = 0, r = begin; r + kRec <= end && i < 64; i++, r += kRec)
    if (hubcore::rd(b, r) == id) return *pos = i, r;
  return 0;
}

static bool exchange(uint8_t* b, uint32_t x, uint32_t y, uint32_t n) {   // n bytes, word by word (n % 4 == 0) or bytes
  for (uint32_t i = 0; i + 4 <= n; i += 4) {
    uint32_t u = hubcore::rd(b, x + i), v = hubcore::rd(b, y + i);
    hubcore::wr(b, x + i, v), hubcore::wr(b, y + i, u);
  }
  for (uint32_t i = n & ~3u; i < n; i++) {
    uint8_t u = hubcore::rd8(b, x + i), v = hubcore::rd8(b, y + i);
    hubcore::wr8(b, x + i, v), hubcore::wr8(b, y + i, u);
  }
  return true;
}

static void swap_seats(void* c, uint8_t* b, uint32_t screen) {
  uint32_t pa = 0, pb = 0, ra = record_of(b, (uint32_t)g_a, &pa), rb = record_of(b, (uint32_t)g_b, &pb);
  if (!ra || !rb) return logf("roster-probe: swap: seat %d or %d has no record", g_a, g_b);
  if (!g_alias_only) {   // (HOD_ROSTER_PROBE_MODE=alias: the button only toggles the alias, R3)
    exchange(b, ra + kSwapFrom, rb + kSwapFrom, kRec - kSwapFrom);
    for (const auto& f : kRows)
      exchange(b, kModel + f[0] + f[1] * (uint32_t)(g_a - 1), kModel + f[0] + f[1] * (uint32_t)(g_b - 1), f[1]);
    uint32_t list = hubcore::rd(b, screen + 0x13C);
    for (uint32_t pos : {pa, pb}) {
      if (pos >= list || pos >= 16) continue;
      uint32_t r = hubcore::rd(b, kTablePtr) ? hubcore::rd(b, hubcore::rd(b, kTablePtr) + 4) + pos * kRec : 0;
      uint64_t args[1] = {r + 0x1C5}, h = 0;
      if (r && hub::call(c, b, kFnLoadArt, args, 1, &h)) hubcore::wr(b, screen + 0x54 + 4 * pos, (uint32_t)h);
    }
    char na[80], nb[80];
    pstr(b, ra + 0x204, na, sizeof na);
    pstr(b, rb + 0x204, nb, sizeof nb);
    logf("roster-probe: swapped seats %d (now model '%s') and %d (now '%s'), save rows too; rows at %u / %u reloaded",
         g_a, na, g_b, nb, pa, pb);
  }
#ifdef HOD_FEATURE_REDIRECTS
  if (g_alias_game[0]) {
    const char* why = "";
    bool ok = redirects::set_alias(g_alias_game, g_alias_on ? nullptr : g_alias_real, &why);
    if (ok) g_alias_on = !g_alias_on;
    logf("roster-probe: alias '%ls' %s%s%s", g_alias_game, ok ? (g_alias_on ? "on" : "off") : "not switched (",
         ok ? "" : why, ok ? "" : ")");
  }
#endif
}

// R2: the screen object's words that change (the cursor), each word's first 12 changes, 600 lines at most
static constexpr uint32_t kWatchBytes = 0x400;
static uint32_t* g_watch_old;   // (heap: kWatchBytes / 4 words)
static uint8_t* g_watch_n;
static uint32_t g_watch_screen;
static volatile LONG g_watch_lines;
static void watch_screen(uint8_t* b, uint32_t screen) {
  if (!g_watch_old) {
    g_watch_old = (uint32_t*)calloc(kWatchBytes / 4, 4);
    g_watch_n = (uint8_t*)calloc(kWatchBytes / 4, 1);
    if (!g_watch_old || !g_watch_n) return;
  }
  bool fresh = screen != g_watch_screen;
  g_watch_screen = screen;
  for (uint32_t i = 0; i < kWatchBytes / 4; i++) {
    uint32_t v = hubcore::rd(b, screen + 4 * i);
    if (!fresh && v != g_watch_old[i] && g_watch_n[i] < 12 && g_watch_lines < 600) {
      g_watch_n[i]++;
      InterlockedIncrement(&g_watch_lines);
      logf("roster-probe: screen +0x%03X %08X -> %08X", 4 * i, g_watch_old[i], v);
    }
    g_watch_old[i] = v;
  }
}

// 82411980: Character Select's run (r3 the screen), before it
static void select_run(const hub::Next& next, void* c, uint8_t* b) {
  uint32_t screen = (uint32_t)reg(c, 3);
  watch_screen(b, screen);
  uint64_t gd = 0;
  if (!InterlockedExchange(&g_bind_logged, 1)) {
    uint32_t m = hubcore::rd(b, kInputBindings);
    char line[400];
    int k = 0;
    for (uint32_t i = 0; i < 32 && m && k < (int)sizeof line - 16; i++)
      k += snprintf(line + k, sizeof line - k, " %u:%X", i, hubcore::rd(b, m + 4 * (22 + i)));
    logf("roster-probe: select bindings (logical:pad mask)%s", m ? line : " (no input object)");
  }
  if (hub::call(c, b, kFnGameData, nullptr, 0, &gd) && gd) {
    uint64_t args[2] = {kSwapButton, hubcore::rd(b, (uint32_t)gd + 4)}, pressed = 0;
    if (hub::call(c, b, kFnPressed, args, 2, &pressed) && (uint32_t)pressed && !InterlockedExchange(&g_busy, 1)) {
      swap_seats(c, b, screen);
      InterlockedExchange(&g_busy, 0);
    }
  }
  next(c, b);
}

}  // namespace roster_probe
