// Per-copy options for running several copies of the game on one PC (2026-12-05; design: docs/research/LOCAL_COOP.md
// section 5). Each option is an environment variable (a launcher's per-copy start), else a line of the copy's own
// <exe>\hodmods\copy.txt:
//   game_port 0     (HOD_GAME_PORT: gameport.h)
//   pad 1           (HOD_PAD: padmap.h)
//   pad_owner name  (HOD_PAD_OWNER: padmap.h; test harnesses)
// One "key value" per line; '#' starts a comment. The variable wins over the file.
#pragma once
#include <windows.h>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>

namespace copyopts {

// -> true and the value's text in out when the option is set; false when neither the variable nor the line is there.
static bool read(const wchar_t* dir, const wchar_t* env, const char* key, char* out, size_t out_n) {
  out[0] = 0;
  wchar_t w[64];
  DWORD n = GetEnvironmentVariableW(env, w, 64);
  if (n) {
    if (n >= 64) {
      memcpy(out, "(too long)", out_n < 11 ? out_n : 11);
      out[out_n - 1] = 0;
    } else {
      WideCharToMultiByte(CP_UTF8, 0, w, -1, out, (int)out_n - 1, nullptr, nullptr);
      out[out_n - 1] = 0;
    }
    return true;
  }
  std::wstring path = std::wstring(dir) + L"hodmods\\copy.txt";
  FILE* f = _wfopen(path.c_str(), L"rb");
  if (!f) return false;
  char line[256];
  bool found = false;
  size_t kl = strlen(key);
  bool first = true;
  while (!found && fgets(line, sizeof line, f)) {
    char* p = line;
    if (first && (uint8_t)p[0] == 0xEF && (uint8_t)p[1] == 0xBB && (uint8_t)p[2] == 0xBF) p += 3;
    first = false;
    if (char* c = strchr(p, '#')) *c = 0;
    while (*p == ' ' || *p == '\t') p++;
    if (strncmp(p, key, kl) || (p[kl] != ' ' && p[kl] != '\t')) continue;
    p += kl;
    while (*p == ' ' || *p == '\t') p++;
    size_t e = strlen(p);
    while (e && (p[e - 1] == '\r' || p[e - 1] == '\n' || p[e - 1] == ' ' || p[e - 1] == '\t')) e--;
    if (e >= out_n) e = out_n - 1;
    memcpy(out, p, e);
    out[e] = 0;
    found = true;
  }
  fclose(f);
  return found;
}

// A plain decimal number of at most 5 digits (spaces around it allowed) -> its value, or -1.
static long number(const char* s) {
  while (*s == ' ' || *s == '\t') s++;
  long v = 0;
  int digits = 0;
  for (; *s >= '0' && *s <= '9'; s++) {
    v = v * 10 + (*s - '0');
    if (++digits > 5) return -1;
  }
  while (*s == ' ' || *s == '\t' || *s == '\r' || *s == '\n') s++;
  return (*s || !digits) ? -1 : v;
}

// An import slot -> v (made writable for the write, then put back as it was). -> 0 when it could not be written.
static int set_slot(void** slot, void* v) {
  MEMORY_BASIC_INFORMATION mi;
  if (!VirtualQuery(slot, &mi, sizeof mi)) return 0;
  const DWORD exec = PAGE_EXECUTE | PAGE_EXECUTE_READ | PAGE_EXECUTE_READWRITE | PAGE_EXECUTE_WRITECOPY;
  DWORD old;
  if (!VirtualProtect(slot, sizeof(void*), (mi.Protect & exec) ? PAGE_EXECUTE_READWRITE : PAGE_READWRITE, &old)) return 0;
  *slot = v;
  VirtualProtect(slot, sizeof(void*), old, &old);
  return 1;
}

// A module's import slot of <name> (imported by name) from a dll whose name starts with dll_prefix, or null. The slot
// may already hold another hook (the redirects' _Fiopen): a wrapper written over it calls what it held, a chain.
static void** import_slot(HMODULE m, const char* dll_prefix, const char* name) {
  if (!m) return nullptr;
  auto* b = (BYTE*)m;
  auto* nt = (IMAGE_NT_HEADERS*)(b + ((IMAGE_DOS_HEADER*)b)->e_lfanew);
  auto& dir = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT];
  size_t pl = strlen(dll_prefix);
  for (auto* d = (IMAGE_IMPORT_DESCRIPTOR*)(b + dir.VirtualAddress); dir.VirtualAddress && d->Name; d++) {
    if (_strnicmp((const char*)b + d->Name, dll_prefix, pl) || !d->OriginalFirstThunk) continue;
    auto* names = (IMAGE_THUNK_DATA*)(b + d->OriginalFirstThunk);
    auto* slots = (IMAGE_THUNK_DATA*)(b + d->FirstThunk);
    for (; names->u1.AddressOfData; names++, slots++) {
      if (IMAGE_SNAP_BY_ORDINAL(names->u1.Ordinal)) continue;
      if (!strcmp((const char*)((IMAGE_IMPORT_BY_NAME*)(b + names->u1.AddressOfData))->Name, name))
        return slots->u1.Function ? (void**)&slots->u1.Function : nullptr;
    }
  }
  return nullptr;
}

}  // namespace copyopts
