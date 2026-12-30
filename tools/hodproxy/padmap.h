// Pad option (2026-12-05; design: docs/research/LOCAL_COOP.md section 5). With several copies of the game on one PC,
// each copy plays with its own pad: HOD_PAD=<1-4> (or "pad <1-4>" in the copy's hodmods\copy.txt: copyopts.h) makes
// XInput pad <n> (the pad's player light) this copy's only pad.
//
// Why a proxy option: every copy signs in only user 0, and the runtime's input layer merges all pads into user 0
// (merge_controllers) or gives pad k to user k; either way two copies would both follow pad 1. With
// input_backend = "xinput" the runtime's XInput driver (rexglue-sdk src/input/xinput/xinput_input_driver.cpp) loads
// xinput1_4.dll and takes XInputGetCapabilities, XInputGetState, XInputGetStateEx (ordinal 100), XInputGetKeystroke
// and XInputSetState with GetProcAddress. The proxy points rexruntime.dll's GetProcAddress import slot at a wrapper
// that hands out its own versions of those five: user 0 is pad <n>, users 1-3 are "not connected". The SDL backend
// (the default) reads pads through SDL's own drivers, which this can't steer: the option needs input_backend =
// "xinput" in the copy's harmonyrecomp.toml (XInput also reads the pad while the window is in the background).
// The built-in "Gamepad on message boxes" (padbox.h) reads only pad <n> too.
//
// HOD_PAD=<n>f (focus mode): pad <n> only while this copy's window is in front. XInput has 4 users, so a 5th and 6th
// copy share a pad with others: each copy on that pad uses "<n>f" (the Mod Loader gives instances 4-6 "4f").
//
// HOD_PAD_OWNER=<name> (or "pad_owner <name>" in copy.txt; only with "<n>f"; for test harnesses, 2026-12-05): the
// launcher, not the foreground window, picks which copy reads the shared pad, so the windows can stay in the
// background while the player uses the PC. <name> (letters, digits, '_', '-', '.'; at most 48) names a shared memory
// block "Local\<name>" of at least 4 bytes that the launcher makes (work/multi_instance/padd.py): byte k (0-3) is the
// instance number (HOD_INSTANCE, 1-6; no HOD_INSTANCE = 1) that reads XInput pad k+1 now, 0 = nobody. Until the block
// exists the pad reads as untouched (logged once; looked for again at most once a second). Unset: focus mode as above.
//
// Fail-closed: an unset or bad value changes nothing; a slot that can't be found or written logs "pad: off (why)".
// No new imports (GetProcAddress is called through the slot's own value).
#pragma once
#include <windows.h>
#if !defined(_WIN32)
namespace padmap {
static bool reads(DWORD) { return true; }   // (OpenHoD: the SDK reads the pads, and the pad per copy is its own option)
}  // namespace padmap
#else
#include <cstdint>
#include <cstring>
#include "copyopts.h"

namespace padmap {

constexpr DWORD kNotConnected = 1167;   // (ERROR_DEVICE_NOT_CONNECTED)
static int g_pad = -1;                  // (XInput user index 0-3 of this copy's pad; -1: option off)
static bool g_focus = false;            // ("<n>f": the pad only while this copy's window is in front)

// ---- the pure part (offline-tested: test_gameport.cpp)
// The option's text -> XInput user index 0-3, or -1 when it is not 1-4. "<n>f" (focus): *focus = true, the pad is
// read only while one of this process's windows is the foreground window. XInput has 4 users, so with more than 4
// copies some share a pad: each of those reads it only while its own window is in front.
static int parse(const char* s, bool* focus = nullptr) {
  char t[16];
  size_t n = 0;
  while (s[n] && n < sizeof t - 1) t[n] = s[n], n++;
  t[n] = 0;
  while (n && (t[n - 1] == ' ' || t[n - 1] == '\t' || t[n - 1] == '\r' || t[n - 1] == '\n')) t[--n] = 0;
  bool f = n && (t[n - 1] == 'f' || t[n - 1] == 'F');
  if (f) t[--n] = 0;
  if (focus) *focus = f;
  long v = copyopts::number(t);
  return (v >= 1 && v <= 4) ? (int)(v - 1) : -1;
}
// The game's user index -> the pad to read, or -1 for "not connected". 0xFF (any user, XInputGetKeystroke) is user 0.
static int map_user(DWORD user, int pad) {
  if (pad < 0) return (int)user;
  return (user == 0 || user == 0xFF) ? pad : -1;
}
// Focus mode: whether the foreground window belongs to this process (user32 entry points looked up at install).
using FgFn = HWND(WINAPI*)();
using WinPidFn = DWORD(WINAPI*)(HWND, DWORD*);
static FgFn p_fg = nullptr;
static WinPidFn p_winpid = nullptr;
static DWORD g_pid = 0;
static void (*g_log)(const char*, ...) = nullptr;

// Owner mode (HOD_PAD_OWNER): the launcher's block names the copy that reads each pad.
static wchar_t g_owner[64];                       // ("Local\<name>"; empty: owner mode off)
static int g_inst = 1;                            // (this copy's instance number, 1-6)
static const volatile uint8_t* volatile g_owner_view = nullptr;
static volatile LONG64 g_owner_next = 0;          // (GetTickCount64 of the next look for the block)
static volatile LONG g_owner_logged = 0;
// The option's text -> true and "Local\<name>" in out (n wide chars) when it is a usable name.
static bool owner_name(const char* s, wchar_t* out, size_t n) {
  while (*s == ' ' || *s == '\t') s++;
  size_t len = 0;
  while (s[len] && s[len] != ' ' && s[len] != '\t' && s[len] != '\r' && s[len] != '\n') len++;
  for (size_t i = len; s[i]; i++)
    if (s[i] != ' ' && s[i] != '\t' && s[i] != '\r' && s[i] != '\n') return false;   // (one word)
  if (!len || len > 48 || n < len + 7) return false;
  for (size_t i = 0; i < len; i++) {
    char c = s[i];
    if (!((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_' || c == '-' || c == '.'))
      return false;
  }
  memcpy(out, L"Local\\", 6 * sizeof(wchar_t));
  for (size_t i = 0; i < len; i++) out[6 + i] = (wchar_t)s[i];
  out[6 + len] = 0;
  return true;
}
// The block's byte for pad index `pad` -> whether it names instance `inst` (pure: offline-tested).
static bool owner_says(const volatile uint8_t* view, int pad, int inst) {
  return view && pad >= 0 && pad < 4 && view[pad] == (uint8_t)inst;
}
// The block, mapped once it exists (looked for at most once a second; any thread may call this).
static const volatile uint8_t* owner_view() {
  const volatile uint8_t* v = g_owner_view;
  if (v) return v;
  LONG64 now = (LONG64)GetTickCount64();
  LONG64 next = g_owner_next;
  if (now < next || InterlockedCompareExchange64(&g_owner_next, now + 1000, next) != next) return nullptr;
  HANDLE h = OpenFileMappingW(FILE_MAP_READ, FALSE, g_owner);
  void* p = h ? MapViewOfFile(h, FILE_MAP_READ, 0, 0, 4) : nullptr;
  if (h) CloseHandle(h);   // (the view keeps the block)
  if (!p) {
    if (g_log && !InterlockedExchange(&g_owner_logged, 1))
      g_log("pad: owner block %ls not there yet: pad %d reads as untouched until the launcher makes it", g_owner, g_pad + 1);
    return nullptr;
  }
  if (InterlockedCompareExchangePointer((void* volatile*)&g_owner_view, p, nullptr) != nullptr) {
    UnmapViewOfFile(p);   // (another thread mapped it first)
    return g_owner_view;
  }
  if (g_log) g_log("pad: owner block %ls found: pad %d is read while it names instance %d", g_owner, g_pad + 1, g_inst);
  return (const volatile uint8_t*)p;
}

static bool in_front() {
  if (!g_focus) return true;
  if (g_owner[0]) return owner_says(owner_view(), g_pad, g_inst);
  HWND h = p_fg ? p_fg() : nullptr;
  DWORD pid = 0;
  if (h && p_winpid) p_winpid(h, &pid);
  return pid && pid == g_pid;
}
// padbox.h: whether XInput pad u is one this copy reads (in focus mode: only while in front).
static bool reads(DWORD u) { return g_pad < 0 || ((int)u == g_pad && in_front()); }

// ---- the wrappers
// Focus mode, window not in front: the pad stays connected but reads as untouched (no buttons, triggers or sticks:
// the game sees no unplug), keystrokes are empty and rumble is dropped.
constexpr DWORD kEmpty = 4306;   // (ERROR_EMPTY: no keystroke waiting)
using GetStateFn = DWORD(WINAPI*)(DWORD, void*);
using GetCapsFn = DWORD(WINAPI*)(DWORD, DWORD, void*);
using SetStateFn = DWORD(WINAPI*)(DWORD, void*);
using GetKeyFn = DWORD(WINAPI*)(DWORD, DWORD, void*);
using GpaFn = FARPROC(WINAPI*)(HMODULE, LPCSTR);
static GetStateFn o_state = nullptr, o_state_ex = nullptr;
static GetCapsFn o_caps = nullptr;
static SetStateFn o_set = nullptr;
static GetKeyFn o_key = nullptr;
static GpaFn o_gpa = nullptr;
static volatile LONG g_logged = 0;

static DWORD neutral(DWORD r, void* st) {   // (XINPUT_STATE: dwPacketNumber, then the 12-byte XINPUT_GAMEPAD)
  if (r == 0 && st && !in_front()) memset((uint8_t*)st + 4, 0, 12);
  return r;
}
static DWORD WINAPI h_state(DWORD u, void* st) {
  int p = map_user(u, g_pad);
  return p < 0 ? kNotConnected : neutral(o_state((DWORD)p, st), st);
}
static DWORD WINAPI h_state_ex(DWORD u, void* st) {
  int p = map_user(u, g_pad);
  return p < 0 ? kNotConnected : neutral(o_state_ex((DWORD)p, st), st);
}
static DWORD WINAPI h_caps(DWORD u, DWORD flags, void* caps) {
  int p = map_user(u, g_pad);
  return p < 0 ? kNotConnected : o_caps((DWORD)p, flags, caps);
}
static DWORD WINAPI h_set(DWORD u, void* vib) {
  int p = map_user(u, g_pad);
  if (p < 0) return kNotConnected;
  return in_front() ? o_set((DWORD)p, vib) : 0;
}
static DWORD WINAPI h_key(DWORD u, DWORD reserved, void* ks) {
  int p = map_user(u, g_pad);
  if (p < 0) return kNotConnected;
  DWORD r = o_key((DWORD)p, reserved, ks);
  if (r == 0 && !in_front()) return kEmpty;   // (read and dropped: it doesn't wait until the window comes back)
  if (r == 0 && ks) ((uint8_t*)ks)[6] = 0;   // (XINPUT_KEYSTROKE.UserIndex: the copy's own user 0)
  return r;
}

// The five XInput functions by name, and XInputGetStateEx by ordinal 100.
static FARPROC WINAPI h_gpa(HMODULE m, LPCSTR name) {
  FARPROC f = o_gpa(m, name);
  if (!f || g_pad < 0) return f;
  static const char* const kNames[] = {"XInputGetStateEx", "XInputGetState", "XInputGetCapabilities", "XInputSetState",
                                       "XInputGetKeystroke"};   // (constant data: no dynamic init, no TLS)
  int k = -1;
  if ((uintptr_t)name == 100) k = 0;
  else if ((uintptr_t)name > 0xFFFF)
    for (int i = 1; i < 5 && k < 0; i++)
      if (!strcmp(name, kNames[i])) k = i;
  if (k < 0) return f;
  // (only from an XInput dll: another module's export of the same name, or ordinal 100 of anything else, is left alone)
  wchar_t path[MAX_PATH];
  DWORD n = GetModuleFileNameW(m, path, MAX_PATH);
  const wchar_t* base = path;
  for (DWORD i = 0; i < n && i < MAX_PATH; i++)
    if (path[i] == L'\\' || path[i] == L'/') base = path + i + 1;
  if (!n || n >= MAX_PATH || _wcsnicmp(base, L"xinput", 6)) return f;
  void* w = nullptr;
  switch (k) {   // (the original is stored before its wrapper is handed out)
    case 0: o_state_ex = (GetStateFn)f, w = (void*)&h_state_ex; break;
    case 1: o_state = (GetStateFn)f, w = (void*)&h_state; break;
    case 2: o_caps = (GetCapsFn)f, w = (void*)&h_caps; break;
    case 3: o_set = (SetStateFn)f, w = (void*)&h_set; break;
    default: o_key = (GetKeyFn)f, w = (void*)&h_key; break;
  }
  if (g_log && InterlockedIncrement(&g_logged) <= 10) g_log("pad: %s wrapped (%ls): pad %d is this copy's pad", kNames[k], base, g_pad + 1);
  return (FARPROC)w;
}

// rexruntime.dll's import slot of GetProcAddress -> h_gpa. dir: the exe's folder with a trailing backslash.
static void install(HMODULE runtime, const wchar_t* dir, void (*log)(const char*, ...)) {
  g_log = log;
  char shown[64];
  if (!copyopts::read(dir, L"HOD_PAD", "pad", shown, sizeof shown)) return;   // (not asked for: nothing logged)
  bool focus = false;
  int pad = parse(shown, &focus);
  if (pad < 0) return log("pad: off (bad value \"%s\": 1-4, the pad's player light; \"4f\": only while in front)", shown);
  if (!runtime) return log("pad: off (rexruntime.dll is not loaded)");
  g_owner[0] = 0;
  g_inst = 1;
  g_owner_view = nullptr;   // (install runs once in the game; the offline tests call it again)
  g_owner_next = 0;
  g_owner_logged = 0;
  char own[64];
  if (copyopts::read(dir, L"HOD_PAD_OWNER", "pad_owner", own, sizeof own)) {
    if (!focus) {
      log("pad: owner \"%s\" left out (it only goes with a shared pad, \"<n>f\")", own);
    } else if (!owner_name(own, g_owner, sizeof g_owner / sizeof g_owner[0])) {
      g_owner[0] = 0;
      return log("pad: off (bad owner name \"%s\": letters, digits, '_', '-', '.'; at most 48)", own);
    } else {
      char in[16];
      long v = copyopts::read(dir, L"HOD_INSTANCE", "instance", in, sizeof in) ? copyopts::number(in) : 1;
      if (v < 1 || v > 6) {
        g_owner[0] = 0;
        return log("pad: off (owner mode needs an instance number 1-6, HOD_INSTANCE is \"%s\")", in);
      }
      g_inst = (int)v;
    }
  }
  if (focus && g_owner[0]) {
    g_focus = true;   // (no foreground test: the block decides)
  } else if (focus) {   // (user32 is loaded by now: rexruntime.dll imports it; looked up, not imported)
    HMODULE u32 = GetModuleHandleW(L"user32.dll");
    p_fg = u32 ? (FgFn)(void*)GetProcAddress(u32, "GetForegroundWindow") : nullptr;
    p_winpid = u32 ? (WinPidFn)(void*)GetProcAddress(u32, "GetWindowThreadProcessId") : nullptr;
    if (!p_fg || !p_winpid) return log("pad: off (focus mode: user32's GetForegroundWindow not found)");
    g_pid = GetCurrentProcessId();
    g_focus = true;
  }
  HMODULE k32 = GetModuleHandleW(L"kernel32.dll");
  void* want = k32 ? (void*)GetProcAddress(k32, "GetProcAddress") : nullptr;
  auto* b = (BYTE*)runtime;
  auto* nt = (IMAGE_NT_HEADERS*)(b + ((IMAGE_DOS_HEADER*)b)->e_lfanew);
  auto& dirent = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT];
  void** slot = nullptr;
  for (auto* d = (IMAGE_IMPORT_DESCRIPTOR*)(b + dirent.VirtualAddress); want && dirent.VirtualAddress && d->Name && !slot; d++) {
    const char* dll = (const char*)b + d->Name;
    if (_strnicmp(dll, "kernel32", 8) && _strnicmp(dll, "api-ms-win-core-libraryloader", 29) && _strnicmp(dll, "kernelbase", 10))
      continue;
    for (auto* t = (IMAGE_THUNK_DATA*)(b + d->FirstThunk); t->u1.Function && !slot; t++)
      if ((void*)t->u1.Function == want) slot = (void**)&t->u1.Function;
  }
  if (!slot) {
    g_focus = false;
    g_owner[0] = 0;
    return log("pad: off (rexruntime.dll's GetProcAddress import slot not found or not bound yet)");
  }
  o_gpa = (GpaFn)want;
  g_pad = pad;
  if (!copyopts::set_slot(slot, (void*)&h_gpa)) {
    g_pad = -1;
    g_focus = false;
    g_owner[0] = 0;
    return log("pad: off (rexruntime.dll's GetProcAddress import slot could not be written)");
  }
  if (g_owner[0])
    return log("pad: on (XInput pad %d is this copy's only pad, read while the owner block %ls names instance %d, also "
               "in the background; needs input_backend = \"xinput\" in this copy's toml)", pad + 1, g_owner, g_inst);
  log("pad: on (XInput pad %d is this copy's only pad%s; needs input_backend = \"xinput\" in this copy's toml)", pad + 1,
      focus ? ", read only while this window is in front" : "");
}

}  // namespace padmap
#endif
