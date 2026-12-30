// bh_soundfind.h: where a behaviour mod's sound bank is, and whether a cue is in a loaded bank (hod.sound_bank /
// hod.sound, bh_sound.h; used by features.h's behaviour_banks_keep and behaviour_game_sound), and which package holds
// a mod's sprite (file_packages: features.h's behaviour art, bh_art.h). Plain helpers with no
// game state of their own, so work\behaviour_dev\test_bh_soundfind.cpp runs them on a fake guest and a temp folder.
//
// Banks (2026-12-05, the Castlevania rom-sound game check: a bank in a mod's package was queued as
// "D:\data\sound\<name>.xsb", the open failed, and hod.sound still answered true): a game file (the game's data or a
// file the Mod Loader serves, redirects.h) is queued on D: as before; else the one HoD package that holds both files
// (<content>\HoDGameMod_NN, HoDMod_NN, HoDEditor_NN or HoDMusic_NN, NN its package number) is queued on that package's
// mount ("DLCnn:\data\sound\<name>.xsb", the game's 8259B9C0(*0x8291D9D4, NN), as a DLC boss's voices are:
// ENEMY_SOUNDS_RUNTIME.md section 3). The content folders: every <user data root>\<profile>\58410a7a\00000002 (the
// game's --user_data_root, which the Mod Loader's and the editor's starts pass, else <exe folder>\user).
//
// Cues: the game plays a cue by name without looking it up (82591818 only claims a cue slot; the audio thread looks
// the name up later, 825CDB84..825CDBB0: every in-use entry of the sound-bank list, its XACT sound bank's method 0
// (bank, name) -> the cue's index, 0xFFFF none), so a cue no loaded bank has plays nothing. cue_in_banks makes that
// same lookup for the name the game will look up (cue_as_played: the language swaps on the way).
#pragma once
#include <windows.h>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

namespace bhsnd {

constexpr uint32_t kSbCap = 0x8291CCF4, kSbPtr = 0x8291CCF8, kEntry = 0x10C, kEntryHandle = 0x100, kNotFound = 0xFFFF;

// The cue name the game looks up when a script plays `cue`. stage: the stage path (82239218 -> 825993B0, which sends
// a name beginning 'V' to 825919B0: with the switch English "VXJ_x" plays as "VX_x", Japanese "VX_x" as "VXJ_x"),
// else the menu path (82591818 directly: no switch swap). tag_lang: hod.voice_language's language for the name's tag
// (-1 none, 0 English, 1 Japanese): the proxy's hook on 82591818 then swaps the prefix to it (features.h
// behaviour_vl_play). False when it doesn't fit n.
inline bool cue_as_played(const char* cue, bool stage, bool jp, int tag_lang, char* out, size_t n) {
  const char* rest = nullptr;   // (from the '_' after "VX" / "VXJ")
  bool is_j = false;
  if (!strncmp(cue, "VXJ_", 4))
    rest = cue + 3, is_j = true;
  else if (!strncmp(cue, "VX_", 3))
    rest = cue + 2;
  int lang = -1;
  if (rest) {
    if (stage) lang = jp ? 1 : 0;
    if (tag_lang == 0 || tag_lang == 1) lang = tag_lang;
  }
  int k = lang < 0 || (lang == 1) == is_j ? snprintf(out, n, "%s", cue)
                                          : snprintf(out, n, "%s%s", lang == 1 ? "VXJ" : "VX", rest);
  return k > 0 && (size_t)k < n;
}

// A voice name's twin in the other language, as the game names them: "VX_x" <-> "VXJ_x". False: no voice name (neither
// prefix), or it doesn't fit n.
inline bool voice_twin(const char* name, char* out, size_t n) {
  const bool j = !strncmp(name, "VXJ_", 4);
  if (!j && strncmp(name, "VX_", 3)) return false;
  const int k = snprintf(out, n, "%s%s", j ? "VX" : "VXJ", name + (j ? 3 : 2));   // (from its '_')
  return k > 0 && (size_t)k < n;
}

// Which of a mod's bank's two files a stage needs: the bank as the mod names it, and its twin. name: the bank's ("VX_x",
// "VXJ_x" or any other); jp: the language its voices are in now; twin: there is a twin to load; both: a cue of the bank
// is played by its own name whatever the language, so it stays loaded beside the twin. (The game does the same for its
// own banks, 825912B8: the cue names carry the language, so a bank in the other one is silent.)
struct BankUse {
  bool named, twin;
};
inline BankUse bank_use(const char* name, bool jp, bool twin, bool both) {
  const bool j = !strncmp(name, "VXJ_", 4), voice = j || !strncmp(name, "VX_", 3);
  const bool other = voice && twin && j != jp;
  return {!other || both, other};
}

// Is the cue whose name sits at guest address name_at in a loaded bank? G: bool rd32(uint32_t a, uint32_t* v) (false:
// unreadable), bool call(uint32_t fn, uint32_t a1, uint32_t a2, uint64_t* r3) (false: no call made). 1 yes, 0 in no
// loaded bank, -1 not known (unreadable memory, a call not made). The caller keeps the banks from being freed meanwhile
// (the loader's mutex: banks are added and freed only under it, 8258FED8). why (optional): on -1, the step that failed,
// the address it read or the function it called (a) and the value before it (v), for a log line.
struct CueFail {
  const char* step = nullptr;
  uint32_t a = 0, v = 0;
};
template <typename G>
int cue_in_banks(G& g, uint32_t name_at, CueFail* why = nullptr) {
  auto fail = [why](const char* step, uint32_t a, uint32_t v) {
    if (why) why->step = step, why->a = a, why->v = v;
    return -1;
  };
  uint32_t cap = 0, arr = 0;
  if (!g.rd32(kSbCap, &cap)) return fail("read the bank list's capacity", kSbCap, 0);
  if (!g.rd32(kSbPtr, &arr)) return fail("read the bank list's array", kSbPtr, cap);
  if (!arr) return 0;
  if (cap > (0xFFFFFFFFu - arr) / kEntry) return fail("the bank list ends past guest memory", kSbCap, cap);
  for (uint32_t j = 0; j < cap; j++) {   // (64 in the game; OpenHoD's list grows)
    uint32_t h = 0, vt = 0, fn = 0;
    const uint32_t ea = arr + j * kEntry + kEntryHandle;
    if (!g.rd32(ea, &h)) return fail("read an entry's handle", ea, j);
    if (!h) continue;
    if (!g.rd32(h, &vt)) return fail("read the bank's vtable", h, j);
    if (!g.rd32(vt, &fn)) return fail("read the bank's method 0", vt, h);
    if (!fn) return fail("the bank's method 0 is null", vt, h);
    uint64_t r3 = 0;
    if (!g.call(fn, h, name_at, &r3)) return fail("call the bank's method 0", fn, h);
    if ((r3 & 0xFFFF) != kNotFound) return 1;
  }
  return 0;
}

// The bank's name from its D: path ("D:\data\sound\<name>.xsb"); false when it isn't that form
inline bool bank_name(const char* xsb_path, char* out, size_t n) {
  static const char kPre[] = "D:\\data\\sound\\";
  size_t pn = sizeof kPre - 1, len = strlen(xsb_path);
  if (len <= pn + 4 || strncmp(xsb_path, kPre, pn) || strcmp(xsb_path + len - 4, ".xsb") || len - pn - 4 >= n)
    return false;
  memcpy(out, xsb_path + pn, len - pn - 4);
  out[len - pn - 4] = 0;
  return true;
}

// a package folder's number when its name is one of ours (HoDGameMod_NN, HoDMod_NN, HoDEditor_NN, HoDMusic_NN; two
// digits, from 100 on as many as it has), else -1
inline int package_number(const wchar_t* folder) {
  static const wchar_t* const kPre[] = {L"HoDGameMod_", L"HoDMod_", L"HoDEditor_", L"HoDMusic_"};
  for (const wchar_t* p : kPre) {
    size_t pn = wcslen(p);
    size_t digits = wcslen(folder);
    if (_wcsnicmp(folder, p, pn) || digits < pn + 2 || digits > pn + 9) continue;
    digits -= pn;
    if (digits > 2 && folder[pn] == L'0') continue;   // (one spelling for a number: "%02d")
    int n = 0;
    size_t i = 0;
    for (; i < digits && folder[pn + i] >= L'0' && folder[pn + i] <= L'9'; i++) n = n * 10 + (folder[pn + i] - L'0');
    if (i == digits) return n;
  }
  return -1;
}
inline bool is_file(const std::wstring& p) {
  DWORD a = GetFileAttributesW(p.c_str());
  return a != INVALID_FILE_ATTRIBUTES && !(a & FILE_ATTRIBUTE_DIRECTORY);
}
// The content folders to look in: every <user_root>\<profile>\58410a7a\00000002 that exists
inline std::vector<std::wstring> content_dirs(const std::wstring& user_root) {
  std::vector<std::wstring> out;
  if (user_root.empty()) return out;
  WIN32_FIND_DATAW f;
  HANDLE h = FindFirstFileW((user_root + L"\\*").c_str(), &f);
  if (h == INVALID_HANDLE_VALUE) return out;
  do {
    if (!(f.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) || !wcscmp(f.cFileName, L".") || !wcscmp(f.cFileName, L".."))
      continue;
    std::wstring d = user_root + L"\\" + f.cFileName + L"\\58410a7a\\00000002";
    DWORD a = GetFileAttributesW(d.c_str());
    if (a != INVALID_FILE_ATTRIBUTES && (a & FILE_ATTRIBUTE_DIRECTORY)) out.push_back(d);
  } while (FindNextFileW(h, &f));
  FindClose(h);
  return out;
}
// The package numbers whose folder (one of ours, in one of dirs) holds data\sound\<name>.xsb and .xwb, each once
inline std::vector<int> bank_packages(const std::vector<std::wstring>& dirs, const char* name) {
  std::vector<int> out;
  std::wstring wn;
  for (const char* p = name; *p; p++) wn.push_back((wchar_t)(unsigned char)*p);   // ([A-Za-z0-9_] only)
  for (const std::wstring& dir : dirs) {
    WIN32_FIND_DATAW f;
    HANDLE h = FindFirstFileW((dir + L"\\*").c_str(), &f);
    if (h == INVALID_HANDLE_VALUE) continue;
    do {
      if (!(f.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY)) continue;
      int nn = package_number(f.cFileName);
      if (nn < 0) continue;
      std::wstring s = dir + L"\\" + f.cFileName + L"\\data\\sound\\" + wn;
      if (!is_file(s + L".xsb") || !is_file(s + L".xwb")) continue;
      bool seen = false;
      for (int x : out) seen = seen || x == nn;
      if (!seen) out.push_back(nn);
    } while (FindNextFileW(h, &f));
    FindClose(h);
  }
  return out;
}

// The package numbers whose folder (one of ours, in one of dirs) holds the file rel (a game path "data/...", '/'
// between parts, as the behaviour engine's sprite paths are: bh_draw_api.h sprite_path_ok), each once; host: the
// file of the first one found. For a mod's sprite (bh_art.h) that is not a game file.
inline std::vector<int> file_packages(const std::vector<std::wstring>& dirs, const char* rel, std::wstring* host) {
  std::vector<int> out;
  std::wstring wr;
  for (const char* p = rel; *p; p++) wr.push_back(*p == '/' ? L'\\' : (wchar_t)(unsigned char)*p);
  if (wr.empty()) return out;
  for (const std::wstring& dir : dirs) {
    WIN32_FIND_DATAW f;
    HANDLE h = FindFirstFileW((dir + L"\\*").c_str(), &f);
    if (h == INVALID_HANDLE_VALUE) continue;
    do {
      if (!(f.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY)) continue;
      int nn = package_number(f.cFileName);
      if (nn < 0) continue;
      std::wstring s = dir + L"\\" + f.cFileName + L"\\" + wr;
      if (!is_file(s)) continue;
      bool seen = false;
      for (int x : out) seen = seen || x == nn;
      if (seen) continue;
      if (out.empty() && host) *host = s;
      out.push_back(nn);
    } while (FindNextFileW(h, &f));
    FindClose(h);
  }
  return out;
}

// The game's user data root: --user_data_root=<path> on its command line (the whole argument quoted or the path
// without spaces), else <exe folder>\user
inline std::wstring user_root(const wchar_t* cmdline, const wchar_t* exe_path) {
  static const wchar_t kArg[] = L"--user_data_root=";
  const wchar_t* a = cmdline ? wcsstr(cmdline, kArg) : nullptr;
  if (a) {
    bool quoted = a > cmdline && a[-1] == L'"';
    const wchar_t* s = a + (sizeof kArg / sizeof kArg[0] - 1);
    const wchar_t* e = s;
    while (*e && (quoted ? *e != L'"' : *e != L' ')) e++;
    std::wstring r(s, e);
    while (r.size() > 3 && (r.back() == L'\\' || r.back() == L'/')) r.pop_back();
    if (!r.empty()) return r;
  }
  if (!exe_path) return std::wstring();
  std::wstring r(exe_path);
  size_t k = r.find_last_of(L"\\/");
  return k == std::wstring::npos ? std::wstring() : r.substr(0, k) + L"\\user";
}

}  // namespace bhsnd
