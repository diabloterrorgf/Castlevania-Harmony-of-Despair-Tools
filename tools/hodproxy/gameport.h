// Game port option (2026-12-05; design: docs/research/LOCAL_COOP.md section 5). Lets two copies of the game run on
// one PC and join each other's online room.
//
// the older PC build socket (HarmonyRecomp src/netplay/gamesock.cpp, v0.6.0) binds the game's VDP port 1000 as host port
// 1000 + kHostPortOffset (48000) = 49000, a constant. A second copy on the same PC can't bind it, and a failed bind
// fails session creation, so it can't host or join. In online mode (netplay_server set) the game's packets don't use
// that socket's real port: they travel inside the online client's own packets (online.cpp, its own socket on an
// ephemeral port), tagged with the game's port numbers, and the bind only has to succeed. Bind() then reads the port
// back with getsockname and turns it into the game port it listens on in the virtual network (GamePort(): 49000 ->
// 1000); peers send to that game port.
//
// With the option on (HOD_GAME_PORT=<n>, or "game_port <n>" in the copy's hodmods\copy.txt: copyopts.h), the
// proxy points three of harmonyrecomp.exe's WS2_32 import slots (bind, getsockname, closesocket) at small wrappers:
//   - bind of an IPv4 address on a game socket port (48001-49023, game ports 1-1023) binds port n + (game port - 1000)
//     instead (n = 0: any free port); every other bind (the lobby's netplay_port, the online client's port 0, the
//     runtime's own sockets in rexruntime.dll, which keeps its own import slots) is passed on unchanged;
//   - getsockname on such a socket reports the port the game asked for, so the older PC build still listens on game port 1000;
//   - closesocket forgets the socket (Windows reuses socket numbers).
// Nothing else changes. LAN play without a server can't reach a copy with the option on (LAN peers send to port 49000
// itself); online rooms through a server (also a local hrnp_server.py) work. The second copy also needs its own
// netplay_port, netplay_name and user_data_root in its own harmonyrecomp.toml (the copy's file, not the install).
//
// Fail-closed: an unset or bad value leaves the slots alone; a slot that isn't bound to WS2_32's own function yet, or
// can't be written, leaves all three alone ("gameport: off (why)"). No new imports: the originals are called through
// the values the slots held, and no winsock header is used.
#pragma once
#include <windows.h>
#include <cstdint>
#include <cstring>
#include "copyopts.h"

namespace gameport {

constexpr uint16_t kOffset = 48000;   // (gamesock.cpp kHostPortOffset)
constexpr uint16_t kGameBase = 1000;  // (the game's own port)

// ---- the pure part (offline-tested: test_gameport.cpp)
// The option's text -> base port (0 = any free port), or -1 when it is not a valid value.
static int parse(const char* s) {
  long v = copyopts::number(s);
  if (v < 0 || (v != 0 && (v < 1024 || v > 65535))) return -1;
  return (int)v;
}
// A bind's host port -> the port to bind instead, or -1 to leave it alone. base: parse()'s value.
static int remap(uint16_t host_port, int base) {
  if (host_port <= kOffset || host_port >= kOffset + 1024) return -1;   // (not a game socket port: lobby, online, ...)
  if (base == 0) return 0;
  int p = base + (int)(host_port - kOffset) - (int)kGameBase;
  return (p >= 1024 && p <= 65535) ? p : 0;   // (off the end: any free port)
}

// ---- the sockets it remapped (socket number -> the host port the game asked for)
constexpr int kSlots = 16;
struct Entry {
  uintptr_t sock;
  uint16_t asked;
};
static Entry g_tab[kSlots];
static SRWLOCK g_lock = SRWLOCK_INIT;
static int g_base = -1;
static void (*g_log)(const char*, ...) = nullptr;
static volatile LONG g_logged = 0;

static void remember(uintptr_t s, uint16_t asked) {
  AcquireSRWLockExclusive(&g_lock);
  int free_at = -1;
  for (int i = 0; i < kSlots; i++) {
    if (g_tab[i].sock == s && g_tab[i].asked) {
      free_at = i;
      break;
    }
    if (free_at < 0 && !g_tab[i].asked) free_at = i;
  }
  if (free_at >= 0) g_tab[free_at] = {s, asked};
  ReleaseSRWLockExclusive(&g_lock);
  if (free_at < 0 && g_log) g_log("gameport: table full: the game sees socket port %u's real port", asked);
}
static void forget(uintptr_t s) {
  AcquireSRWLockExclusive(&g_lock);
  for (auto& e : g_tab)
    if (e.asked && e.sock == s) e = {0, 0};
  ReleaseSRWLockExclusive(&g_lock);
}
static uint16_t asked_for(uintptr_t s) {
  uint16_t r = 0;
  AcquireSRWLockShared(&g_lock);
  for (auto& e : g_tab)
    if (e.asked && e.sock == s) r = e.asked;
  ReleaseSRWLockShared(&g_lock);
  return r;
}

// ---- the wrappers (x64: one calling convention; sockaddr read as bytes: family u16, then the port in network order)
using BindFn = int (*)(uintptr_t, const void*, int);
using NameFn = int (*)(uintptr_t, void*, int*);
using CloseFn = int (*)(uintptr_t);
static BindFn o_bind = nullptr;
static NameFn o_getsockname = nullptr;
static CloseFn o_closesocket = nullptr;

static uint16_t port_of(const uint8_t* a) { return (uint16_t)(a[2] << 8 | a[3]); }
static void set_port(uint8_t* a, uint16_t p) { a[2] = (uint8_t)(p >> 8), a[3] = (uint8_t)p; }

static int h_bind(uintptr_t s, const void* name, int len) {
  const uint8_t* a = (const uint8_t*)name;
  if (g_base < 0 || !a || len < 16 || (a[0] | a[1] << 8) != 2 /* AF_INET */) return o_bind(s, name, len);
  uint16_t asked = port_of(a);
  int to = remap(asked, g_base);
  if (to < 0) {
    forget(s);   // (a rebind of a reused number: its old entry no longer applies)
    return o_bind(s, name, len);
  }
  uint8_t copy[16];
  memcpy(copy, a, 16);
  set_port(copy, (uint16_t)to);
  int r = o_bind(s, copy, 16);
  if (r == 0) {
    remember(s, asked);
    uint8_t got[16] = {};
    int gl = 16;
    uint16_t real = o_getsockname(s, got, &gl) == 0 ? port_of(got) : (uint16_t)to;
    if (g_log && InterlockedIncrement(&g_logged) <= 8) g_log("gameport: game socket port %u bound as %u", asked, real);
  } else if (g_log && InterlockedIncrement(&g_logged) <= 8) {
    g_log("gameport: game socket port %u -> %d: bind failed", asked, to);
  }
  return r;
}
static int h_getsockname(uintptr_t s, void* name, int* len) {
  int r = o_getsockname(s, name, len);
  if (r == 0 && name && len && *len >= 16) {
    uint8_t* a = (uint8_t*)name;
    if ((a[0] | a[1] << 8) == 2)
      if (uint16_t asked = asked_for(s)) set_port(a, asked);
  }
  return r;
}
static int h_closesocket(uintptr_t s) {
  forget(s);   // (before the close: once closed, the number can come back for a new socket at once)
  return o_closesocket(s);
}

// ---- install (DllMain, from patch_exe: harmonyrecomp.exe's own import slots)
// exe: harmonyrecomp.exe; dir: its folder with a trailing backslash.
static void install(HMODULE exe, const wchar_t* dir, void (*log)(const char*, ...)) {
  g_log = log;
  char shown[64];
  if (!copyopts::read(dir, L"HOD_GAME_PORT", "game_port", shown, sizeof shown)) return;   // (not asked for: nothing logged)
  int base = parse(shown);
  if (base < 0) return log("gameport: off (bad value \"%s\": a port 1024-65535, or 0 for any free port)", shown);
  HMODULE ws = GetModuleHandleW(L"ws2_32.dll");
  void* want[3] = {ws ? (void*)GetProcAddress(ws, "bind") : nullptr, ws ? (void*)GetProcAddress(ws, "getsockname") : nullptr,
                   ws ? (void*)GetProcAddress(ws, "closesocket") : nullptr};
  if (!want[0] || !want[1] || !want[2]) return log("gameport: off (WS2_32 is not loaded)");
  void** slot[3] = {};
  auto* b = (BYTE*)exe;
  auto* nt = (IMAGE_NT_HEADERS*)(b + ((IMAGE_DOS_HEADER*)b)->e_lfanew);
  auto& dirent = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT];
  for (auto* d = (IMAGE_IMPORT_DESCRIPTOR*)(b + dirent.VirtualAddress); dirent.VirtualAddress && d->Name; d++) {
    if (_stricmp((const char*)b + d->Name, "ws2_32.dll")) continue;
    // (by value: the exe imports these by ordinal; a slot that already holds WS2_32's function is that import)
    for (auto* t = (IMAGE_THUNK_DATA*)(b + d->FirstThunk); t->u1.Function; t++)
      for (int k = 0; k < 3; k++)
        if ((void*)t->u1.Function == want[k] && !slot[k]) slot[k] = (void**)&t->u1.Function;
  }
  if (!slot[0] || !slot[1] || !slot[2])
    return log("gameport: off (harmonyrecomp.exe's bind/getsockname/closesocket import slots not found or not bound yet)");
  o_bind = (BindFn)want[0];
  o_getsockname = (NameFn)want[1];
  o_closesocket = (CloseFn)want[2];
  g_base = base;
  void* hook[3] = {(void*)&h_bind, (void*)&h_getsockname, (void*)&h_closesocket};
  int done = 0;
  // (closesocket and getsockname first, bind last: bind is the one that adds sockets to the table)
  for (int k : {2, 1, 0}) {
    if (!copyopts::set_slot(slot[k], hook[k])) break;
    done++;
  }
  if (done < 3) {
    for (int k : {2, 1, 0})
      if (done-- > 0) copyopts::set_slot(slot[k], want[k]);
    g_base = -1;
    return log("gameport: off (an import slot could not be written; put back)");
  }
  if (base == 0)
    log("gameport: on (the game socket's port 49000 binds any free port; online rooms only, LAN play can't reach this copy)");
  else
    log("gameport: on (the game socket's port 49000 binds %d; online rooms only, LAN play can't reach this copy)", base);
}

}  // namespace gameport
