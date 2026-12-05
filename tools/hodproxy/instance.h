// Instance option (2026-12-05; design: docs/research/LOCAL_COOP.md section 5.6): several copies of the game started
// from ONE game folder (the Mod Loader's Play and "Start Instance 2-6"). Two variables, set by the launcher per start:
//   HOD_INSTANCE=<1-6>        the window title gets " - Instance <n>" (also "instance <n>" in hodmods\copy.txt, for
//                             game copies started by hand);
//   HOD_INSTANCE_DIR=<folder> this instance's own folder: the game's settings file <exe folder>\harmonyrecomp.toml is
//                             read and written as <folder>\harmonyrecomp.toml instead, and the proxy's log goes to
//                             <folder>\hodproxy.log.
// Why the settings file: the runtime reads harmonyrecomp.toml from the exe's folder AFTER the command line (rexglue-sdk
// src/ui/rex_app.cpp: LoadConfig after cvar::Init), so a value in it beats a per-instance command-line option, and the
// game's settings menu writes every changed value back into it. Each instance needs its own netplay_name (its online
// XUID), netplay_port, input_backend and log_file there. The launcher writes <folder>\harmonyrecomp.toml (the player's
// file with the instance's values) before the start.
// How: the C++ library's file open (msvcp140 std::_Fiopen, wide and narrow; std::ifstream/ofstream use it) in
// harmonyrecomp.exe's and rexruntime.dll's import slots -> wrappers that swap that one path. The title: rexruntime's
// CreateWindowExW / SetWindowTextW slots (SDL makes the game window there) -> wrappers that add the suffix to top-level
// windows. A slot already hooked by the redirects (rexruntime's _Fiopen) is chained: the wrapper calls what it held.
// Fail-closed: unset changes nothing; a bad value or a missing slot logs "instance: ... off (why)". No new imports.
#pragma once
#include <windows.h>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>
#include "copyopts.h"

namespace instance {

static int g_n = 0;                 // (1-6; 0: no title change)
static wchar_t g_suffix[32];        // (" - Instance <n>")
static wchar_t g_toml[MAX_PATH];    // (<exe folder>\harmonyrecomp.toml, full path)
static wchar_t g_to[MAX_PATH];      // (<instance folder>\harmonyrecomp.toml; empty: no redirect)
static char g_toml_a[MAX_PATH * 2]; // (the same two in the ANSI code page, for the narrow _Fiopen)
static char g_to_a[MAX_PATH * 2];
static void (*g_log)(const char*, ...) = nullptr;
static volatile LONG g_logged = 0;

// ---- the pure part (offline-tested: test_gameport.cpp)
// Paths equal for the file system: '/' as '\', case ignored (ASCII and the rest by CompareStringOrdinal's rules are
// not needed here: the exe folder's own spelling comes back from the runtime, only its slashes may differ).
static bool same_path_w(const wchar_t* a, const wchar_t* b) {
  for (;; a++, b++) {
    wchar_t x = *a == L'/' ? L'\\' : *a, y = *b == L'/' ? L'\\' : *b;
    if (x >= L'A' && x <= L'Z') x += 32;
    if (y >= L'A' && y <= L'Z') y += 32;
    if (x != y) return false;
    if (!x) return true;
  }
}
static bool same_path_a(const char* a, const char* b) {
  for (;; a++, b++) {
    char x = *a == '/' ? '\\' : *a, y = *b == '/' ? '\\' : *b;
    if (x >= 'A' && x <= 'Z') x += 32;
    if (y >= 'A' && y <= 'Z') y += 32;
    if (x != y) return false;
    if (!x) return true;
  }
}
// A window title with the suffix (unchanged when it already ends with it). out: at least n wide chars.
static void titled(const wchar_t* t, const wchar_t* suffix, wchar_t* out, size_t n) {
  size_t tl = wcslen(t), sl = wcslen(suffix);
  bool has = tl >= sl && !wcscmp(t + tl - sl, suffix);
  size_t keep = tl < n - 1 ? tl : n - 1;
  wmemcpy(out, t, keep);
  out[keep] = 0;
  if (!has && keep + sl < n) wmemcpy(out + keep, suffix, sl + 1);
}

// ---- the settings file
using FiopenW = FILE* (*)(const wchar_t*, int, int);
using FiopenA = FILE* (*)(const char*, int, int);
static FiopenW o_fw_exe = nullptr, o_fw_rt = nullptr;
static FiopenA o_fa_exe = nullptr;
static const wchar_t* swap_w(const wchar_t* name) {
  if (!g_to[0] || !name || !same_path_w(name, g_toml)) return name;
  if (g_log && InterlockedIncrement(&g_logged) <= 6) g_log("instance: settings file -> %ls", g_to);
  return g_to;
}
static FILE* h_fw_exe(const wchar_t* name, int mode, int prot) { return o_fw_exe(swap_w(name), mode, prot); }
static FILE* h_fw_rt(const wchar_t* name, int mode, int prot) { return o_fw_rt(swap_w(name), mode, prot); }
static FILE* h_fa_exe(const char* name, int mode, int prot) {
  if (g_to[0] && name && g_to_a[0] && same_path_a(name, g_toml_a)) {
    if (g_log && InterlockedIncrement(&g_logged) <= 6) g_log("instance: settings file -> %ls", g_to);
    return o_fa_exe(g_to_a, mode, prot);
  }
  return o_fa_exe(name, mode, prot);
}

// ---- the window title
using CreateWFn = HWND(WINAPI*)(DWORD, LPCWSTR, LPCWSTR, DWORD, int, int, int, int, HWND, HMENU, HINSTANCE, LPVOID);
using SetTextFn = BOOL(WINAPI*)(HWND, LPCWSTR);
static CreateWFn o_create = nullptr;
static SetTextFn o_settext = nullptr;
constexpr int kWins = 8;
static HWND g_wins[kWins];
static SRWLOCK g_wlock = SRWLOCK_INIT;
static bool is_ours(HWND h) {
  bool r = false;
  AcquireSRWLockShared(&g_wlock);
  for (HWND w : g_wins) r |= w && w == h;
  ReleaseSRWLockShared(&g_wlock);
  return r;
}
static HWND WINAPI h_create(DWORD ex, LPCWSTR cls, LPCWSTR title, DWORD style, int x, int y, int w, int h, HWND parent,
                            HMENU menu, HINSTANCE inst, LPVOID param) {
  if ((style & WS_CHILD) || parent || !title || IS_INTRESOURCE(title))
    return o_create(ex, cls, title, style, x, y, w, h, parent, menu, inst, param);
  wchar_t t[512];
  titled(title, g_suffix, t, 512);
  HWND r = o_create(ex, cls, t, style, x, y, w, h, parent, menu, inst, param);
  if (r) {
    AcquireSRWLockExclusive(&g_wlock);
    int at = -1;
    for (int i = 0; i < kWins && at < 0; i++)
      if (!g_wins[i]) at = i;
    if (at < 0) at = kWins - 1;   // (full: the newest replaces the last)
    g_wins[at] = r;
    ReleaseSRWLockExclusive(&g_wlock);
  }
  return r;
}
static BOOL WINAPI h_settext(HWND hwnd, LPCWSTR text) {
  if (!text || !is_ours(hwnd)) return o_settext(hwnd, text);
  wchar_t t[512];
  titled(text, g_suffix, t, 512);
  return o_settext(hwnd, t);
}

// The log folder for proxy_attach (before anything is logged): HOD_INSTANCE_DIR when it names a folder, else mods.
static std::wstring log_folder(const std::wstring& mods) {
  std::vector<wchar_t> v(MAX_PATH + 1);   // (heap: DllMain)
  DWORD n = GetEnvironmentVariableW(L"HOD_INSTANCE_DIR", v.data(), MAX_PATH + 1);
  if (!n || n > MAX_PATH - 24) return mods;
  DWORD a = GetFileAttributesW(v.data());
  if (a == INVALID_FILE_ATTRIBUTES || !(a & FILE_ATTRIBUTE_DIRECTORY)) return mods;
  std::wstring d(v.data(), n);
  while (!d.empty() && (d.back() == L'\\' || d.back() == L'/')) d.pop_back();
  return d;
}

// exe: harmonyrecomp.exe; runtime: rexruntime.dll; dir: the exe's folder with a trailing backslash.
static void install(HMODULE exe, HMODULE runtime, const wchar_t* dir, void (*log)(const char*, ...)) {
  g_log = log;
  // the title
  char shown[64];
  if (copyopts::read(dir, L"HOD_INSTANCE", "instance", shown, sizeof shown)) {
    long n = copyopts::number(shown);
    if (n < 1 || n > 6) {
      log("instance: title off (bad value \"%s\": 1-6)", shown);
    } else {
      wmemcpy(g_suffix, L" - Instance ", 12);
      g_suffix[12] = (wchar_t)(L'0' + n);
      g_suffix[13] = 0;
      void** c = copyopts::import_slot(runtime, "user32", "CreateWindowExW");
      void** s = copyopts::import_slot(runtime, "user32", "SetWindowTextW");
      if (!c || !s) {
        log("instance: title off (rexruntime.dll's CreateWindowExW / SetWindowTextW import slots not found)");
      } else {
        o_create = (CreateWFn)*c;
        o_settext = (SetTextFn)*s;
        if (!copyopts::set_slot(s, (void*)&h_settext)) {
          log("instance: title off (an import slot could not be written)");
        } else if (!copyopts::set_slot(c, (void*)&h_create)) {
          copyopts::set_slot(s, (void*)o_settext);
          log("instance: title off (an import slot could not be written; put back)");
        } else {
          g_n = (int)n;
          log("instance: %ld (the window title ends with \" - Instance %ld\")", n, n);
        }
      }
    }
  }
  // the settings file
  std::vector<wchar_t> v(MAX_PATH + 1);   // (heap: DllMain)
  DWORD n = GetEnvironmentVariableW(L"HOD_INSTANCE_DIR", v.data(), MAX_PATH + 1);
  if (!n) return;
  if (n > MAX_PATH - 24) return log("instance: settings file off (HOD_INSTANCE_DIR is too long)");
  std::wstring d(v.data(), n);
  while (!d.empty() && (d.back() == L'\\' || d.back() == L'/')) d.pop_back();
  std::wstring to = d + L"\\harmonyrecomp.toml";
  if (GetFileAttributesW(to.c_str()) == INVALID_FILE_ATTRIBUTES)
    return log("instance: settings file off (%ls is not there: the launcher writes it)", to.c_str());
  std::wstring from = std::wstring(dir) + L"harmonyrecomp.toml";
  if (from.size() >= MAX_PATH) return log("instance: settings file off (the game folder's path is too long)");
  wmemcpy(g_toml, from.c_str(), from.size() + 1);
  wmemcpy(g_to, to.c_str(), to.size() + 1);
  BOOL lossy1 = FALSE, lossy2 = FALSE;
  WideCharToMultiByte(CP_ACP, 0, g_toml, -1, g_toml_a, sizeof g_toml_a, nullptr, &lossy1);
  WideCharToMultiByte(CP_ACP, 0, g_to, -1, g_to_a, sizeof g_to_a, nullptr, &lossy2);
  if (lossy1 || lossy2) g_toml_a[0] = g_to_a[0] = 0;   // (a path the ANSI code page can't spell: no narrow swap)
  void** fw_exe = copyopts::import_slot(exe, "msvcp140", "?_Fiopen@std@@YAPEAU_iobuf@@PEB_WHH@Z");
  void** fa_exe = copyopts::import_slot(exe, "msvcp140", "?_Fiopen@std@@YAPEAU_iobuf@@PEBDHH@Z");
  void** fw_rt = copyopts::import_slot(runtime, "msvcp140", "?_Fiopen@std@@YAPEAU_iobuf@@PEB_WHH@Z");
  if (!fw_exe && !fa_exe && !fw_rt) {
    g_to[0] = 0;
    return log("instance: settings file off (no _Fiopen import slot found)");
  }
  int done = 0;
  if (fw_exe) o_fw_exe = (FiopenW)*fw_exe, done += copyopts::set_slot(fw_exe, (void*)&h_fw_exe);
  if (fa_exe) o_fa_exe = (FiopenA)*fa_exe, done += copyopts::set_slot(fa_exe, (void*)&h_fa_exe);
  if (fw_rt) o_fw_rt = (FiopenW)*fw_rt, done += copyopts::set_slot(fw_rt, (void*)&h_fw_rt);
  log("instance: settings file %ls -> %ls (%d of %d slots)", g_toml, g_to, done, !!fw_exe + !!fa_exe + !!fw_rt);
}

}  // namespace instance
