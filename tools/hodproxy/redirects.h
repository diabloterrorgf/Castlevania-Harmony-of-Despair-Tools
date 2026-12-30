// redirects.h: the CVHDmods plan's M1 (docs/research/CVHDMODS_PLAN.md section 3): game files served from the Mod
// Loader's files at run time, nothing written into the game. Compiled only with -DHOD_FEATURE_REDIRECTS=1
// (tools/hodproxy/build.cmd has it from 0.5.0-SUPERALPHA; it runs only when the Mod Loader's Start sets HOD_REDIRECTS).
//
// Asked for per start: HOD_REDIRECTS=<absolute path of a table file> in the game's environment (the Mod Loader sets it).
// The table (UTF-8; "# comment" lines and empty lines skipped; agreed with the Mod Loader 2026-11-23):
//   hodredirects 1                               (the first other line; these bytes also mark a build that has this)
//   root game <absolute game data root>          (the Mod Loader writes it; without it: --game_data_root= on the
//                                                 game's command line, else <exe folder>\assets with default.xex)
//   root update <absolute update root>           (optional: only when it differs from game)
//   root content <absolute user content root>    (optional)
//   <path>\t<absolute replacement>               (path relative to root game; "update:" / "content:" for the others;
//                                                 lower case, / or \, no . or .. part, no drive, no part ending in
//                                                 '.' or ' ')
// Every replacement must lie in the table's own folder, also after links and junctions are followed
// (GetFinalPathNameByHandle), and must not name a stream. A path the game has is replaced; a path it has not is a new
// file, shown in its folder's listings. A new file's folders the game does not have (a package with no data/item
// folder) are new folders: shown in their parent's listings, listed with ".", ".." and their own new entries, answering
// attribute calls as folders (their times the nearest real folder's); this build marks itself with the bytes
// "hodredirects new-folders" for the Mod Loader. A part of the path that is a file in the game, a missing replacement or a
// refused line is logged and that path stays stock. Other lines ("base ...", unknown roots) are skipped and logged.
//
// How: rexruntime.dll's import slots of the file functions it calls (rexruntime does every game file access through them:
// CVHDmods Phase 0a, 2026-11-22) point at the hooks below, patched in DllMain (patch_exe), because the runtime mounts the
// game folder and lists its whole tree (sizes included) in Runtime::Setup, before the proxy's first-registration hook.
// The table is read on the first hooked call (InitOnce), not in DllMain. Only calls made by rexruntime are touched (only
// its slots are patched). For a listed path:
//   - an open is the replacement's, read-only: a CreateFile asking write access gets the replacement without the write
//     bits; a CreateFile that creates, truncates or deletes (any disposition but OPEN_EXISTING, DELETE access, delete
//     on close), a CRT or fstream open in a writing mode (w, a, +, D; out, app, trunc), a delete, a rename or a copy
//     over it is refused (ERROR_ACCESS_DENIED / EACCES);
//   - attributes and listings give the replacement's size and times; new files and folders are added at the end of
//     their folder's listings (patterns with * and ? matched);
//   - a new folder: attributes say folder, a folder open (OPEN_EXISTING, read) opens its nearest real folder, and it
//     can't be created, deleted or written into (only the table's files are in it).
// One log line in hodproxy.log: "redirects: on (N files: R replaced, A new, F new folders; S skipped; hodredirects
// new-folders)" or "redirects: off (why)",
// plus a line per skipped table line (the first 20).
#pragma once

#include <sys/stat.h>
#include <unordered_map>

namespace redirects {

struct Entry {
  std::wstring real;          // the replacement (absolute, as written in the table; longp's \\?\ form past 240 chars)
  WIN32_FILE_ATTRIBUTE_DATA info;   // its attributes, times and size, read when the table is read
  const Entry* volatile over = nullptr;   // an alias in force (set_alias, the roster): what this path serves instead
};
struct VDir {
  WIN32_FILE_ATTRIBUTE_DATA info;   // what it answers: its nearest real folder's, as a folder
  std::wstring real;                // that real folder (normalised): a find handle of it carries the new folder's listing
};
struct Added {
  std::wstring name;          // the new file's or folder's name as written in the table (its case kept for listings)
  const Entry* e;             // a file: its replacement
  const VDir* d;              // a folder: the new folder (one of e and d is set)
};
struct Table {
  std::unordered_map<std::wstring, Entry> files;                  // normalised game path -> replacement
  std::unordered_map<std::wstring, std::vector<Added>> added;     // normalised folder -> its new files and folders
  std::unordered_map<std::wstring, int> dirs;                     // normalised folders with a listed entry (1)
  std::unordered_map<std::wstring, VDir> vdirs;                   // normalised new folders
  std::wstring root_game;                                         // the game data root (normalised)
  std::wstring root_update, root_content;                         // (normalised; empty when not given)
};
static const char kNewFolders[] = "hodredirects new-folders";   // (the Mod Loader looks for these bytes)

static std::wstring* g_table_path;   // HOD_REDIRECTS (heap; set in DllMain)
static bool g_installed;             // install() hooked every slot (the game sees the table's files)
static Table* g_t;                   // read once (InitOnce); null when off
static INIT_ONCE g_once = INIT_ONCE_STATIC_INIT;
static int* (*g_errno)();            // ucrtbase's errno (the caller's CRT), for refused CRT calls

// ---- originals (rexruntime's slots as found)
static decltype(&CreateFileW) o_CreateFileW;
static decltype(&CreateFileA) o_CreateFileA;
static decltype(&GetFileAttributesExW) o_GetFileAttributesExW;
static decltype(&GetFileAttributesW) o_GetFileAttributesW;
static decltype(&FindFirstFileW) o_FindFirstFileW;
static decltype(&FindFirstFileExW) o_FindFirstFileExW;
static decltype(&FindNextFileW) o_FindNextFileW;
static decltype(&FindClose) o_FindClose;
static decltype(&DeleteFileW) o_DeleteFileW;
static decltype(&MoveFileExW) o_MoveFileExW;
static decltype(&CopyFileExW) o_CopyFileExW;
static FILE* (*o__wfopen)(const wchar_t*, const wchar_t*);
static FILE* (*o_fopen)(const char*, const char*);
static FILE* (*o__fsopen)(const char*, const char*, int);
static int (*o__stat64i32)(const char*, void*);
static int (*o_remove)(const char*);
static int (*o_rename)(const char*, const char*);
static FILE* (*o_FiopenW)(const wchar_t*, int, int);
static FILE* (*o_FiopenA)(const char*, int, int);
static FILE* (*g_wfopen)(const wchar_t*, const wchar_t*);         // ucrtbase's, for redirected narrow opens
static FILE* (*g_wfsopen)(const wchar_t*, const wchar_t*, int);
static int (*g_wstat64i32)(const wchar_t*, void*);

// ---- paths
// Normalise for lookup: drop \\?\ , '/' -> '\', no repeated '\', no trailing '\', lower case (invariant). False for a
// relative path or one with a "." or ".." part (never redirected).
static bool norm(const wchar_t* in, size_t n, std::wstring& out) {
  out.clear();
  if (!in) return false;
  const wchar_t* p = in;
  const wchar_t* end = in + n;
  if (n >= 4 && (p[0] == L'\\' || p[0] == L'/') && (p[1] == L'\\' || p[1] == L'/') && p[2] == L'?' &&
      (p[3] == L'\\' || p[3] == L'/'))
    p += 4;
  for (; p < end && *p; p++) {
    wchar_t c = *p == L'/' ? L'\\' : *p;
    if (c == L'\\' && !out.empty() && out.back() == L'\\') continue;
    out.push_back(c);
  }
  while (out.size() > 3 && out.back() == L'\\') out.pop_back();
  if (out.size() < 3 || out[1] != L':' || out[2] != L'\\') return false;
  if (!out.empty()) {
    int len = LCMapStringEx(LOCALE_NAME_INVARIANT, LCMAP_LOWERCASE, out.data(), (int)out.size(), out.data(),
                            (int)out.size(), nullptr, nullptr, 0);
    if (len != (int)out.size()) return false;
  }
  for (size_t s = 3; s <= out.size();) {
    size_t e = out.find(L'\\', s);
    if (e == std::wstring::npos) e = out.size();
    std::wstring_view c(out.data() + s, e - s);
    if (c == L"." || c == L"..") return false;
    s = e + 1;
  }
  return true;
}
static bool norm(const wchar_t* in, std::wstring& out) { return in && norm(in, wcslen(in), out); }

// The form the proxy opens an absolute drive path of its own in (the table, its replacements, the roots, their
// folders): past 240 characters "\\?\" + the path with '/' made '\' and repeated '\' dropped, so a path over MAX_PATH
// opens (the tools folder, with loader_data in it, can be deep; 2026-12-01). Shorter paths, paths already in that form
// and anything else are returned as they are. The case is kept (a case-sensitive folder still matches).
static std::wstring longp(const std::wstring& p) {
  if (p.size() < 240 || p.size() < 3 || p[1] != L':' || (p[2] != L'\\' && p[2] != L'/')) return p;
  std::wstring out = L"\\\\?\\";
  out.reserve(p.size() + 4);
  for (wchar_t c : p) {
    if (c == L'/') c = L'\\';
    if (c == L'\\' && out.size() > 4 && out.back() == L'\\') continue;
    out.push_back(c);
  }
  while (out.size() > 7 && out.back() == L'\\') out.pop_back();
  return out;
}

static std::wstring widen(const char* s) {
  std::wstring w;
  if (!s) return w;
  UINT cp = AreFileApisANSI() ? CP_ACP : CP_OEMCP;
  int n = MultiByteToWideChar(cp, 0, s, -1, nullptr, 0);
  if (n > 0) {
    w.resize(n);
    MultiByteToWideChar(cp, 0, s, -1, &w[0], n);
    w.resize(n - 1);
  }
  return w;
}

static std::string u8(const std::wstring& w) {
  int n = WideCharToMultiByte(CP_UTF8, 0, w.c_str(), (int)w.size(), nullptr, 0, nullptr, nullptr);
  std::string s(n > 0 ? n : 0, '\0');
  if (n > 0) WideCharToMultiByte(CP_UTF8, 0, w.c_str(), (int)w.size(), &s[0], n, nullptr, nullptr);
  return s;
}

// '*' and '?' (FindFirstFile's patterns, case already folded); "*.*" matches every name
static bool wild(const wchar_t* p, const wchar_t* s) {
  if (!wcscmp(p, L"*.*")) return true;
  const wchar_t *star = nullptr, *back = nullptr;
  while (*s) {
    if (*p == L'*') {
      star = p++;
      back = s;
    } else if (*p == L'?' || *p == *s) {
      p++;
      s++;
    } else if (star) {
      p = star + 1;
      s = ++back;
    } else {
      return false;
    }
  }
  while (*p == L'*') p++;
  return !*p;
}

// ---- the table
// attributes through rexruntime's own GetFileAttributesExW original (it does not import GetFileAttributesW)
static DWORD attrs(const std::wstring& p) {
  WIN32_FILE_ATTRIBUTE_DATA d;
  return o_GetFileAttributesExW(longp(p).c_str(), GetFileExInfoStandard, &d) ? d.dwFileAttributes : INVALID_FILE_ATTRIBUTES;
}
// the path Windows really opens for p (links and junctions followed), normalised; false if it can't be opened
static bool final_of(const std::wstring& p, std::wstring& out) {
  HANDLE h = o_CreateFileW(longp(p).c_str(), FILE_READ_ATTRIBUTES, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                           nullptr, OPEN_EXISTING, FILE_FLAG_BACKUP_SEMANTICS, nullptr);
  if (h == INVALID_HANDLE_VALUE) return false;
  std::vector<wchar_t> buf(32768);
  DWORD n = GetFinalPathNameByHandleW(h, buf.data(), (DWORD)buf.size(), FILE_NAME_NORMALIZED | VOLUME_NAME_DOS);
  CloseHandle(h);
  if (!n || n >= buf.size()) return false;
  return norm(buf.data(), n, out);
}
// no "root game" line: the game data folder as the runtime finds it (--game_data_root= on the game's command line,
// else <exe folder>\assets when it holds default.xex; harmonyrecomp.toml's own setting is not read)
static bool guess_game_root(std::wstring& out) {
  const wchar_t* cl = GetCommandLineW();
  const wchar_t* k = cl ? wcsstr(cl, L"--game_data_root=") : nullptr;
  if (k) {
    bool whole_quoted = k > cl && k[-1] == L'"';   // ("--game_data_root=C:\a b": the whole argument quoted)
    k += 17;
    std::wstring v;
    if (whole_quoted) {
      for (; *k && *k != L'"'; k++) v.push_back(*k);
    } else if (*k == L'"') {
      for (k++; *k && *k != L'"'; k++) v.push_back(*k);
    } else {
      for (; *k && *k != L' ' && *k != L'\t'; k++) v.push_back(*k);
    }
    DWORD a;
    if (norm(v.c_str(), out) && (a = attrs(out)) != INVALID_FILE_ATTRIBUTES && (a & FILE_ATTRIBUTE_DIRECTORY)) return true;
    return false;
  }
  std::vector<wchar_t> exe(32768);
  DWORD n = GetModuleFileNameW(nullptr, exe.data(), (DWORD)exe.size());
  if (!n || n >= exe.size()) return false;
  std::wstring dir(exe.data(), n);
  dir = dir.substr(0, dir.find_last_of(L"\\/"));
  std::wstring cand;
  if (!norm((dir + L"\\assets").c_str(), cand) || attrs(cand + L"\\default.xex") == INVALID_FILE_ATTRIBUTES) return false;
  out = cand;
  return true;
}
static void load_table() {
  auto off = [](const char* why) { logf("redirects: off (%s)", why); };
  // (through the original CreateFileW: a hooked route here would ask for the table again, inside its own InitOnce)
  HANDLE f = o_CreateFileW(longp(*g_table_path).c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, 0, nullptr);
  if (f == INVALID_HANDLE_VALUE) return off("the table file can't be opened");
  std::string data;
  std::vector<char> buf(1 << 16);
  DWORD got = 0;
  while (ReadFile(f, buf.data(), (DWORD)buf.size(), &got, nullptr) && got && data.size() < (64u << 20))
    data.append(buf.data(), got);
  CloseHandle(f);
  if (data.size() >= (64u << 20)) return off("the table is over 64 MB");
  if (data.size() >= 3 && !memcmp(data.data(), "\xEF\xBB\xBF", 3)) data.erase(0, 3);
  auto wide = [](const std::string& s) {
    std::wstring w;
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(), (int)s.size(), nullptr, 0);
    if (n > 0) {
      w.resize(n);
      MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(), (int)s.size(), &w[0], n);
    }
    return w;
  };
  auto t = std::make_unique<Table>();
  std::wstring root_game, root_update, root_content, base, base_final;
  bool header = false;
  int lineno = 0, skipped = 0, replaced = 0, added = 0, folders = 0;
  auto skip = [&](const char* why, const std::string& line) {
    if (++skipped <= 20) logf("redirects: line %d skipped (%s): %.200s", lineno, why, line.c_str());
  };
  // the base: the table's own folder (every replacement must lie in it, also after links are followed)
  {
    std::wstring tn;
    if (!norm(g_table_path->c_str(), tn) || tn.rfind(L'\\') == std::wstring::npos) return off("HOD_REDIRECTS is not an absolute path without . or ..");
    base = tn.substr(0, tn.rfind(L'\\'));
    if (base.size() == 2) base += L'\\';   // ("d:" -> "d:\": a table in a drive root)
    if (!final_of(base, base_final)) return off("the table's folder can't be resolved");
  }
  struct Row {
    int lineno;
    std::string text;
    std::wstring key, real;
  };
  std::vector<Row> rows;
  size_t pos = 0;
  while (pos < data.size()) {
    size_t e = data.find('\n', pos);
    if (e == std::string::npos) e = data.size();
    std::string line = data.substr(pos, e - pos);
    pos = e + 1;
    lineno++;
    while (!line.empty() && line.back() == '\r') line.pop_back();
    if (line.empty() || line[0] == '#') continue;
    if (!header) {
      if (line != "hodredirects 1") return off("the first line is not \"hodredirects 1\"");
      header = true;
      continue;
    }
    size_t tab = line.find('\t');
    if (tab != std::string::npos) {   // (a file line: checked first, so a game path may start with any word)
      rows.push_back({lineno, line, wide(line.substr(0, tab)), wide(line.substr(tab + 1))});
      continue;
    }
    if (!line.compare(0, 5, "root ")) {
      std::string rest = line.substr(5), which;
      size_t sp = rest.find(' ');
      if (sp == std::string::npos) return off("a root line without a folder");
      which = rest.substr(0, sp);
      rest = rest.substr(sp + 1);
      std::wstring n;
      if (!norm(wide(rest).c_str(), n)) return off("a root folder is not an absolute path without . or ..");
      DWORD a = attrs(n);
      if (a == INVALID_FILE_ATTRIBUTES || !(a & FILE_ATTRIBUTE_DIRECTORY)) return off("a root folder does not exist");
      std::wstring* slot = which == "game" ? &root_game : which == "update" ? &root_update : which == "content" ? &root_content : nullptr;
      if (!slot) {
        skip("a root other than game, update or content", line);
        continue;
      }
      if (!slot->empty()) return off("a root line given twice");
      *slot = n;
      continue;
    }
    skip(line.compare(0, 5, "base ") ? "not a file line (no tab)" : "base lines are not used: the table's folder is the base", line);
  }
  if (!header) return off("the table is empty");
  if (root_game.empty() && !guess_game_root(root_game)) return off("no \"root game\" line, and the game data folder was not found");
  t->root_game = root_game;
  t->root_update = root_update, t->root_content = root_content;
  if (rows.size() > 200000) return off("more than 200000 files");
  const std::wstring base_pre = base.back() == L'\\' ? base : base + L"\\";
  const std::wstring final_pre = base_final.back() == L'\\' ? base_final : base_final + L"\\";
  for (Row& r : rows) {
    lineno = r.lineno;
    std::wstring rel = r.key;
    const std::wstring* root = &root_game;
    if (!rel.compare(0, 7, L"update:")) {
      root = root_update.empty() ? &root_game : &root_update;   // (the older PC build: update: is the game data folder)
      rel.erase(0, 7);
    } else if (!rel.compare(0, 8, L"content:")) {
      root = &root_content;
      rel.erase(0, 8);
    }
    if (root->empty()) {
      skip("its root has no root line", r.text);
      continue;
    }
    if (rel.empty() || rel[0] == L'/' || rel[0] == L'\\' || rel.find(L':') != std::wstring::npos) {
      skip("the game path is empty, absolute or has a ':'", r.text);
      continue;
    }
    bool bad_end = false;   // (a part ending in '.' or ' ': Windows drops them, so the game never asks for it so)
    for (size_t i = 0; i <= rel.size(); i++)
      if ((i == rel.size() || rel[i] == L'/' || rel[i] == L'\\') && i && (rel[i - 1] == L'.' || rel[i - 1] == L' ')) bad_end = true;
    std::wstring key, real_n, real_final;
    if (bad_end || !norm((*root + L"\\" + rel).c_str(), key)) {
      skip("the game path has a . or .. part, or a part ending in '.' or ' '", r.text);
      continue;
    }
    if (!norm(r.real.c_str(), real_n) || real_n.find(L':', 2) != std::wstring::npos ||
        real_n.compare(0, base_pre.size(), base_pre)) {
      skip("the replacement is not a file in the table's folder", r.text);
      continue;
    }
    Entry e{longp(r.real), {}};   // (opened as longp gives it: a replacement may be past MAX_PATH)
    if (!o_GetFileAttributesExW(e.real.c_str(), GetFileExInfoStandard, &e.info) ||
        (e.info.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY)) {
      skip("the replacement file is missing: stock kept", r.text);
      continue;
    }
    if (!final_of(r.real, real_final) || real_final.compare(0, final_pre.size(), final_pre)) {   // (as the hooks open it)
      skip("the replacement leads out of the table's folder (a link)", r.text);
      continue;
    }
    size_t cut = key.rfind(L'\\');
    std::wstring dir = key.substr(0, cut);
    WIN32_FILE_ATTRIBUTE_DATA stock;
    bool exists = o_GetFileAttributesExW(longp(key).c_str(), GetFileExInfoStandard, &stock);
    if (exists && (stock.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY)) {
      skip("the game has a folder at that path", r.text);
      continue;
    }
    // the folders of a new file the game does not have: up to the nearest real one (the root is real: checked above)
    std::vector<std::wstring> missing;   // (deepest first)
    std::wstring real_dir = dir;
    const char* refuse = nullptr;
    if (!exists && t->vdirs.count(key)) refuse = "the table has a new folder at that path";
    while (!exists && !refuse) {
      if (t->vdirs.count(real_dir)) {   // (made by an earlier line: walk on to its real folder)
        missing.push_back(real_dir);
        real_dir = real_dir.substr(0, real_dir.rfind(L'\\'));
        continue;
      }
      WIN32_FILE_ATTRIBUTE_DATA da;
      if (o_GetFileAttributesExW(longp(real_dir).c_str(), GetFileExInfoStandard, &da)) {
        if (!(da.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY)) refuse = "a part of its folder is a file in the game";
        break;
      }
      DWORD err = GetLastError();
      if (err != ERROR_FILE_NOT_FOUND && err != ERROR_PATH_NOT_FOUND) {
        refuse = "a folder of its path can't be read";
        break;
      }
      if (t->files.count(real_dir)) {   // (not on disk, but a new file of an earlier line)
        refuse = "a part of its folder is a new file of the table";
        break;
      }
      size_t up = real_dir.rfind(L'\\');
      if (up == std::wstring::npos || up + 1 <= root->size()) {   // (the root is real: only a drive root gets here)
        refuse = "a new folder right in a drive root";
        break;
      }
      missing.push_back(real_dir);
      real_dir = real_dir.substr(0, up);
    }
    if (refuse) {
      skip(refuse, r.text);
      continue;
    }
    auto ins = t->files.emplace(key, std::move(e));
    if (!ins.second) {
      skip("a path listed twice: the first line kept", r.text);
      continue;
    }
    if (!missing.empty()) {
      // the folder names as written (the path's parts before the file's name), shallowest new folder first
      std::vector<std::wstring> parts;
      for (size_t a = 0, z; a <= rel.size(); a = z + 1) {
        z = rel.find_first_of(L"/\\", a);
        if (z == std::wstring::npos) z = rel.size();
        if (z > a) parts.push_back(rel.substr(a, z - a));   // (an empty part, as in "a//b": norm drops it too)
      }
      if (parts.size() < missing.size() + 1) {   // (can't be: norm's parts; kept so the index below is never wrong)
        skip("its folder names could not be read", r.text);
        t->files.erase(key);
        continue;
      }
      WIN32_FILE_ATTRIBUTE_DATA ri{};
      o_GetFileAttributesExW(longp(real_dir).c_str(), GetFileExInfoStandard, &ri);
      ri.dwFileAttributes = FILE_ATTRIBUTE_DIRECTORY;
      for (size_t i = missing.size(); i-- > 0;) {
        const std::wstring& v = missing[i];
        if (t->vdirs.count(v)) continue;
        const VDir* vd = &t->vdirs.emplace(v, VDir{ri, real_dir}).first->second;
        std::wstring parent = v.substr(0, v.rfind(L'\\'));
        // (missing[i] is the folder part number parts.size() - 2 - i: the file is the last part)
        t->added[parent].push_back({parts[parts.size() - 2 - i], nullptr, vd});
        t->dirs[parent] = 1;
        folders++;
      }
    }
    t->dirs[dir] = 1;
    if (exists) {
      replaced++;
    } else {
      // (the name as written, for listings; its folder part normalised)
      std::wstring name = rel.substr(rel.find_last_of(L"/\\") == std::wstring::npos ? 0 : rel.find_last_of(L"/\\") + 1);
      t->added[dir].push_back({name, &ins.first->second, nullptr});
      added++;
    }
  }
  logf("redirects: on (%d files: %d replaced, %d new, %d new folders; %d skipped; %s)", replaced + added, replaced, added,
       folders, skipped, kNewFolders);
  g_t = t.release();
}
static BOOL CALLBACK load_once(PINIT_ONCE, PVOID, PVOID*) {
  DWORD keep = GetLastError();
  load_table();
  SetLastError(keep);
  return TRUE;
}
static volatile LONG g_alias_disk_n;   // (aliased paths not in the table: set_alias)
static const Entry* find_disk_alias(const std::wstring& k);
// what an entry serves now: its alias when one is in force (set_alias), else itself
static const Entry* cur(const Entry* e) {
  const Entry* o = e ? e->over : nullptr;
  return o ? o : e;
}
// the entry for a path the runtime names (its alias when one is in force), or null (not listed, or the table is off)
static const Entry* find(const wchar_t* p, std::wstring* key_out = nullptr) {
  InitOnceExecuteOnce(&g_once, load_once, nullptr, nullptr);
  if (!p || (!g_t && !g_alias_disk_n)) return nullptr;
  std::wstring k;
  if (!norm(p, k)) return nullptr;
  auto it = g_t ? g_t->files.find(k) : decltype(g_t->files.end()){};
  if (!g_t || it == g_t->files.end()) {
    const Entry* d = find_disk_alias(k);   // (a file on disk with an alias in force: the roster)
    if (d && key_out) *key_out = std::move(k);
    return d;
  }
  if (key_out) *key_out = std::move(k);
  return cur(&it->second);
}

// a game data file as the game would open it (rel: "data/...", relative to the game data root, no . or ..): true with
// its file on disk (the table's replacement, else the game's own file); the game data root as the runtime finds it
// when the table is off. For the proxy's own features (glyphs.h's art), never for the runtime's calls.
static bool game_file(const char* rel, std::wstring& host) {
  // (only once install() hooked everything: without HOD_REDIRECTS the table path and the originals are unset, and
  // reading the table would call through them; after a failed install the game doesn't see the table's files)
  if (g_installed) InitOnceExecuteOnce(&g_once, load_once, nullptr, nullptr);
  std::wstring root, k;
  if (g_t) {
    root = g_t->root_game;
  } else {   // (table off, maybe not installed at all: the originals unset, so no guess_game_root; <exe folder>\assets)
    std::vector<wchar_t> exe(32768);
    DWORD n = GetModuleFileNameW(nullptr, exe.data(), (DWORD)exe.size());
    if (!n || n >= exe.size()) return false;
    root.assign(exe.data(), n);
    root = root.substr(0, root.find_last_of(L"\\/")) + L"\\assets";
  }
  if (!rel || !*rel || !norm((root + L"\\" + widen(rel)).c_str(), k)) return false;
  if (const Entry* e = g_t ? find(k.c_str()) : nullptr) {   // (find reads the table too: only when it was read)
    host = e->real;
    return true;
  }
  WIN32_FILE_ATTRIBUTE_DATA d;   // (the proxy's own import: never redirected)
  if (!GetFileAttributesExW(k.c_str(), GetFileExInfoStandard, &d) || (d.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY)) return false;
  host = k;
  return true;
}

// the new folder a path names, or null
static const VDir* find_vdir(const wchar_t* p);
// true when a path's folder is a new folder (a name in it the table does not have: "file not found")
static bool in_vdir(const wchar_t* p) {
  if (!g_t || g_t->vdirs.empty() || !p) return false;
  std::wstring k;
  if (!norm(p, k) || k.rfind(L'\\') == std::wstring::npos) return false;
  return g_t->vdirs.count(k.substr(0, k.rfind(L'\\'))) != 0;
}
static const VDir* find_vdir(const wchar_t* p) {
  InitOnceExecuteOnce(&g_once, load_once, nullptr, nullptr);
  if (!g_t || !p || g_t->vdirs.empty()) return nullptr;
  std::wstring k;
  if (!norm(p, k)) return nullptr;
  while (k.size() > 3 && k.back() == L'\\') k.pop_back();
  auto it = g_t->vdirs.find(k);
  return it == g_t->vdirs.end() ? nullptr : &it->second;
}

static void set_errno(int e) {
  if (g_errno) *g_errno() = e;
}
// ---- aliases (the roster, CHARACTER_ROSTER_DESIGN.md §2 R-b, §7): a game path re-pointed at run time
// game: the absolute path the runtime names (normalised here); real: the absolute file it is to serve from now on; real
// null or empty: back to what it served at boot. The path must be one the runtime listed at boot: a line of the table,
// or a file on disk (a stock game file, or a package's file): a new path can't appear later. The replacement must be
// exactly the size the runtime listed (it keeps each file's boot size, rexglue HostPathEntry::size_, and reads that
// many bytes). The caller checks that real lies in its own data folder. Entries made here are never freed (pointers
// stay valid for calls that found the old one). Meant for the select screen: a file already open keeps its handle.
static SRWLOCK g_alias_lock = SRWLOCK_INIT;
static std::unordered_map<std::wstring, const Entry*>* g_alias_made;   // (heap; real path -> its entry, reused)
static std::unordered_map<std::wstring, Entry*>* g_alias_disk;         // (heap; aliased paths not in the table)
// a path not in the table with an alias in force (find's second look), or null
static const Entry* find_disk_alias(const std::wstring& k) {
  if (!g_alias_disk_n) return nullptr;
  AcquireSRWLockShared(&g_alias_lock);
  const Entry* r = nullptr;
  if (g_alias_disk) {
    auto it = g_alias_disk->find(k);
    if (it != g_alias_disk->end() && it->second->over) r = it->second->over;
  }
  ReleaseSRWLockShared(&g_alias_lock);
  return r;
}
static bool set_alias(const wchar_t* game, const wchar_t* real, const char** why, bool dry = false) {   // (dry: checks only)
  if (g_installed) InitOnceExecuteOnce(&g_once, load_once, nullptr, nullptr);
  if (!g_installed) return *why = "redirects are not installed", false;
  std::wstring key;
  if (!game || !norm(game, key)) return *why = "the game path is not an absolute path without . or ..", false;
  bool clear = !real || !*real;
  std::wstring rn, lp;
  if (!clear) {
    if (!norm(real, rn)) return *why = "the replacement is not an absolute path without . or ..", false;
    lp = longp(real);
  }
  AcquireSRWLockExclusive(&g_alias_lock);
  const char* err = nullptr;
  Entry* base = nullptr;
  if (g_t) {
    auto it = g_t->files.find(key);
    if (it != g_t->files.end()) base = &it->second;
  }
  if (!base) {
    if (!g_alias_disk) g_alias_disk = new std::unordered_map<std::wstring, Entry*>();
    auto it = g_alias_disk->find(key);
    if (it != g_alias_disk->end()) {
      base = it->second;
    } else if (!clear) {
      Entry* n = new Entry{longp(key), {}};
      if (!o_GetFileAttributesExW(n->real.c_str(), GetFileExInfoStandard, &n->info) ||
          (n->info.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY)) {
        delete n;
        err = "the game path is neither a line of the redirect table nor a file on disk";
      } else {
        g_alias_disk->emplace(key, n);
        InterlockedIncrement(&g_alias_disk_n);
        base = n;
      }
    }
  }
  const Entry* e = nullptr;
  if (!err && base && !clear && _wcsicmp(lp.c_str(), base->real.c_str())) {   // (its own file: no alias)
    if (!g_alias_made) g_alias_made = new std::unordered_map<std::wstring, const Entry*>();
    auto m = g_alias_made->find(rn);
    if (m != g_alias_made->end()) {
      e = m->second;
    } else {
      Entry* n = new Entry{lp, {}};
      if (!o_GetFileAttributesExW(n->real.c_str(), GetFileExInfoStandard, &n->info) ||
          (n->info.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY)) {
        delete n;
        err = "the replacement file is missing";
      } else {
        g_alias_made->emplace(rn, n);
        e = n;
      }
    }
    if (e && (e->info.nFileSizeHigh != base->info.nFileSizeHigh || e->info.nFileSizeLow != base->info.nFileSizeLow))
      e = nullptr, err = "the replacement's size differs from the file the runtime listed at boot";
  }
  if (!err && base && !dry) base->over = e;   // (null: what it served at boot)
  ReleaseSRWLockExclusive(&g_alias_lock);
  if (err) *why = err;
  return !err;
}

static volatile LONG g_events;   // (the first 50 redirect events are logged)
static void event(const char* what, const wchar_t* p) {
  LONG n = InterlockedIncrement(&g_events);
  if (n <= 50) logf("redirects: %s %s%s", what, u8(p ? std::wstring(p) : std::wstring()).c_str(), n == 50 ? " (no more of these lines)" : "");
}

// ---- hooks
static HANDLE WINAPI h_CreateFileW(LPCWSTR p, DWORD acc, DWORD share, LPSECURITY_ATTRIBUTES sa, DWORD disp, DWORD fl,
                                   HANDLE t) {
  const Entry* e = find(p);
  if (!e) {
    if (const VDir* v = find_vdir(p)) {   // (a new folder: a read open of it opens its real folder; nothing else)
      if (disp != OPEN_EXISTING || (acc & (DELETE | WRITE_DAC | WRITE_OWNER | GENERIC_WRITE | GENERIC_ALL | MAXIMUM_ALLOWED |
                                           FILE_WRITE_DATA | FILE_APPEND_DATA | FILE_WRITE_EA | FILE_WRITE_ATTRIBUTES |
                                           FILE_DELETE_CHILD)) ||
          (fl & FILE_FLAG_DELETE_ON_CLOSE)) {
        event("refused a create / write / delete open of the new folder", p);
        SetLastError(ERROR_ACCESS_DENIED);
        return INVALID_HANDLE_VALUE;
      }
      return o_CreateFileW(longp(v->real).c_str(), acc, share, sa, OPEN_EXISTING, fl, t);
    }
    HANDLE h = o_CreateFileW(p, acc, share, sa, disp, fl, t);
    if (h == INVALID_HANDLE_VALUE && GetLastError() == ERROR_PATH_NOT_FOUND && in_vdir(p)) SetLastError(ERROR_FILE_NOT_FOUND);
    return h;
  }
  if (disp != OPEN_EXISTING || (acc & (DELETE | WRITE_DAC | WRITE_OWNER)) || (fl & FILE_FLAG_DELETE_ON_CLOSE)) {
    event("refused a create / truncate / delete open of", p);
    SetLastError(ERROR_ACCESS_DENIED);
    return INVALID_HANDLE_VALUE;
  }
  const DWORD w = GENERIC_WRITE | GENERIC_ALL | MAXIMUM_ALLOWED | FILE_WRITE_DATA | FILE_APPEND_DATA | FILE_WRITE_EA |
                  FILE_WRITE_ATTRIBUTES;
  DWORD racc = acc & ~w;
  if (acc & (GENERIC_ALL | MAXIMUM_ALLOWED)) racc |= GENERIC_READ;
  if ((acc & w) && !racc) racc = GENERIC_READ;
  if (acc & w) event("opened read-only (write access dropped):", p);
  HANDLE h = o_CreateFileW(e->real.c_str(), racc, share | FILE_SHARE_READ, sa, OPEN_EXISTING, fl, t);
#if HOD_ROSTER_PROBE
  {   // (the roster probe, R3: every open of a listed player file, and what it served)
    static volatile LONG n_watch;
    if (p && wcsstr(p, L"player") && InterlockedIncrement(&n_watch) <= 400)
      logf("roster-probe: open %s -> %s", u8(p).c_str(), u8(e->real).c_str());
  }
#endif
  if (h == INVALID_HANDLE_VALUE) {
    DWORD err = GetLastError();
    if (err == ERROR_FILE_NOT_FOUND || err == ERROR_PATH_NOT_FOUND) {   // (removed meanwhile: stock, read-only)
      event("replacement gone, stock used for", p);
      return o_CreateFileW(p, racc, share, sa, OPEN_EXISTING, fl, t);
    }
    SetLastError(err);
  }
  return h;
}
static HANDLE WINAPI h_CreateFileA(LPCSTR p, DWORD acc, DWORD share, LPSECURITY_ATTRIBUTES sa, DWORD disp, DWORD fl,
                                   HANDLE t) {
  std::wstring w = widen(p);
  if (!find(w.c_str()) && !find_vdir(w.c_str())) return o_CreateFileA(p, acc, share, sa, disp, fl, t);
  return h_CreateFileW(w.c_str(), acc, share, sa, disp, fl, t);
}
static BOOL WINAPI h_GetFileAttributesExW(LPCWSTR p, GET_FILEEX_INFO_LEVELS lv, LPVOID out) {
  const Entry* e = find(p);
  if (!e) {
    const VDir* v = find_vdir(p);
    if (v && lv == GetFileExInfoStandard && out) {
      *(WIN32_FILE_ATTRIBUTE_DATA*)out = v->info;
      return TRUE;
    }
    BOOL r = o_GetFileAttributesExW(p, lv, out);
    if (!r && GetLastError() == ERROR_PATH_NOT_FOUND && in_vdir(p)) SetLastError(ERROR_FILE_NOT_FOUND);
    return r;
  }
  BOOL r = o_GetFileAttributesExW(e->real.c_str(), lv, out);
  if (!r && lv == GetFileExInfoStandard && out) {   // (removed meanwhile: what was read with the table)
    *(WIN32_FILE_ATTRIBUTE_DATA*)out = e->info;
    return TRUE;
  }
  return r;
}
static DWORD WINAPI h_GetFileAttributesW(LPCWSTR p) {   // (patched only where rexruntime imports it)
  const Entry* e = find(p);
  if (!e)
    if (const VDir* v = find_vdir(p)) return v->info.dwFileAttributes;
  DWORD a = o_GetFileAttributesW(e ? e->real.c_str() : p);
  return (a == INVALID_FILE_ATTRIBUTES && e) ? e->info.dwFileAttributes : a;
}

// listings of folders with listed files: sizes and times of replaced files, new files at the end. A pattern that only
// new files match (the game's own listing finds nothing) gets a handle of the folder's real listing that gives only the
// new files ("only_added": the real entries of that handle are never passed on).
struct FindState {
  HANDLE h;
  std::wstring dir, pattern;   // normalised
  size_t next_added;           // new files of this folder given so far (in table order)
  bool only_added;
  int dots;                    // a new folder's listing: "." and ".." still to give (2, 1, then 0)
};
static std::vector<FindState>* g_finds;   // (heap; under g_finds_lock)
static SRWLOCK g_finds_lock = SRWLOCK_INIT;

static void fix_entry(const std::wstring& dir, WIN32_FIND_DATAW* fd) {
  std::wstring name(fd->cFileName), k;
  if (!norm((dir + L"\\" + name).c_str(), k)) return;
  auto it = g_t->files.find(k);
  if (it == g_t->files.end()) return;
  const WIN32_FILE_ATTRIBUTE_DATA& i = cur(&it->second)->info;
  fd->nFileSizeHigh = i.nFileSizeHigh;
  fd->nFileSizeLow = i.nFileSizeLow;
  fd->ftCreationTime = i.ftCreationTime;
  fd->ftLastAccessTime = i.ftLastAccessTime;
  fd->ftLastWriteTime = i.ftLastWriteTime;
}
static void fill_info(const WIN32_FILE_ATTRIBUTE_DATA& i, const wchar_t* name, bool dir, WIN32_FIND_DATAW* fd) {
  memset(fd, 0, sizeof *fd);
  fd->dwFileAttributes = dir ? FILE_ATTRIBUTE_DIRECTORY : (i.dwFileAttributes & ~FILE_ATTRIBUTE_DIRECTORY);
  fd->ftCreationTime = i.ftCreationTime;
  fd->ftLastAccessTime = i.ftLastAccessTime;
  fd->ftLastWriteTime = i.ftLastWriteTime;
  if (!dir) {
    fd->nFileSizeHigh = i.nFileSizeHigh;
    fd->nFileSizeLow = i.nFileSizeLow;
  }
  wcsncpy_s(fd->cFileName, name, _TRUNCATE);
}
static void fill_added(const Added& a, WIN32_FIND_DATAW* fd) {
  if (a.d) return fill_info(a.d->info, a.name.c_str(), true, fd);
  memset(fd, 0, sizeof *fd);
  const WIN32_FILE_ATTRIBUTE_DATA& i = cur(a.e)->info;
  fd->dwFileAttributes = i.dwFileAttributes & ~FILE_ATTRIBUTE_DIRECTORY;
  fd->ftCreationTime = i.ftCreationTime;
  fd->ftLastAccessTime = i.ftLastAccessTime;
  fd->ftLastWriteTime = i.ftLastWriteTime;
  fd->nFileSizeHigh = i.nFileSizeHigh;
  fd->nFileSizeLow = i.nFileSizeLow;
  wcsncpy_s(fd->cFileName, a.name.c_str(), _TRUNCATE);
}
static bool added_matches(const Added& a, const std::wstring& pattern) {
  std::wstring n;
  n.resize(a.name.size());
  if (a.name.empty() || LCMapStringEx(LOCALE_NAME_INVARIANT, LCMAP_LOWERCASE, a.name.data(), (int)a.name.size(), n.data(),
                                      (int)n.size(), nullptr, nullptr, 0) != (int)n.size())
    return false;
  return wild(pattern.c_str(), n.c_str());
}
// the next new file of s that its pattern matches (caller holds the lock); a new folder's listing starts with . and ..
static bool next_added(FindState& s, WIN32_FIND_DATAW* fd) {
  while (s.dots > 0) {
    const wchar_t* dot = s.dots-- == 2 ? L"." : L"..";
    auto v = g_t->vdirs.find(s.dir);
    if (v != g_t->vdirs.end() && wild(s.pattern.c_str(), dot)) {
      fill_info(v->second.info, dot, true, fd);
      return true;
    }
  }
  auto it = g_t->added.find(s.dir);
  while (it != g_t->added.end() && s.next_added < it->second.size()) {
    const Added& a = it->second[s.next_added++];
    if (!added_matches(a, s.pattern)) continue;
    fill_added(a, fd);
    return true;
  }
  return false;
}

// after the game's own FindFirstFile(Ex)W: h is its result, err its LastError
static HANDLE find_first(LPCWSTR p, LPWIN32_FIND_DATAW fd, HANDLE h, DWORD* err) {
  if (!g_t) return h;
  std::wstring n;
  if (!norm(p, n)) return h;
  size_t cut = n.rfind(L'\\');
  if (cut == std::wstring::npos || cut < 2) return h;
  std::wstring dir = n.substr(0, cut), pattern = n.substr(cut + 1);   // (keyed as the table's folders: no trailing '\')
  if (!g_t->dirs.count(dir) && !g_t->vdirs.count(dir)) return h;
  auto vd = g_t->vdirs.find(dir);
  bool vdir = vd != g_t->vdirs.end();
  if (h != INVALID_HANDLE_VALUE && !vdir) {
    fix_entry(dir, fd);
    AcquireSRWLockExclusive(&g_finds_lock);
    if (!g_finds) g_finds = new std::vector<FindState>;
    g_finds->push_back({h, dir, pattern, 0, false, 0});
    ReleaseSRWLockExclusive(&g_finds_lock);
    return h;
  }
  if (h != INVALID_HANDLE_VALUE) o_FindClose(h);   // (a new folder the disk has meanwhile: the table's listing counts)
  if (!vdir && *err != ERROR_FILE_NOT_FOUND) return h;
  // nothing of the game's matched (or a new folder): a new entry may (a real folder's handle carries the listing)
  FindState s{INVALID_HANDLE_VALUE, dir, pattern, 0, true, vdir ? 2 : 0};
  WIN32_FIND_DATAW first;
  if (!next_added(s, &first)) {
    if (vdir) *err = ERROR_FILE_NOT_FOUND;
    return vdir ? INVALID_HANDLE_VALUE : h;
  }
  WIN32_FIND_DATAW scratch;
  HANDLE carrier = o_FindFirstFileW(longp((vdir ? vd->second.real : n.substr(0, cut)) + L"\\*").c_str(), &scratch);
  if (carrier == INVALID_HANDLE_VALUE) {
    if (vdir) *err = GetLastError();
    return vdir ? INVALID_HANDLE_VALUE : h;
  }
  s.h = carrier;
  *fd = first;
  AcquireSRWLockExclusive(&g_finds_lock);
  if (!g_finds) g_finds = new std::vector<FindState>;
  g_finds->push_back(s);
  ReleaseSRWLockExclusive(&g_finds_lock);
  *err = ERROR_SUCCESS;
  return carrier;
}
static HANDLE WINAPI h_FindFirstFileW(LPCWSTR p, LPWIN32_FIND_DATAW fd) {
  InitOnceExecuteOnce(&g_once, load_once, nullptr, nullptr);
  HANDLE h = o_FindFirstFileW(p, fd);
  DWORD e = GetLastError();
  h = find_first(p, fd, h, &e);
  SetLastError(e);
  return h;
}
static HANDLE WINAPI h_FindFirstFileExW(LPCWSTR p, FINDEX_INFO_LEVELS lv, LPVOID fd, FINDEX_SEARCH_OPS op, LPVOID filt,
                                        DWORD fl) {
  InitOnceExecuteOnce(&g_once, load_once, nullptr, nullptr);
  HANDLE h = o_FindFirstFileExW(p, lv, fd, op, filt, fl);
  DWORD e = GetLastError();
  if (op == FindExSearchNameMatch) h = find_first(p, (LPWIN32_FIND_DATAW)fd, h, &e);   // (both levels share the layout)
  SetLastError(e);
  return h;
}
static BOOL WINAPI h_FindNextFileW(HANDLE h, LPWIN32_FIND_DATAW fd) {
  bool tracked = false, only_added = false;
  if (g_finds) {
    AcquireSRWLockShared(&g_finds_lock);
    for (auto& f : *g_finds)
      if (f.h == h) {
        tracked = true;
        only_added = f.only_added;
      }
    ReleaseSRWLockShared(&g_finds_lock);
  }
  if (!tracked) return o_FindNextFileW(h, fd);
  BOOL r = only_added ? FALSE : o_FindNextFileW(h, fd);
  DWORD e = only_added ? ERROR_NO_MORE_FILES : GetLastError();
  AcquireSRWLockExclusive(&g_finds_lock);
  FindState* s = nullptr;
  for (auto& f : *g_finds)
    if (f.h == h) s = &f;
  if (s) {
    if (r) {
      fix_entry(s->dir, fd);
    } else if (e == ERROR_NO_MORE_FILES && next_added(*s, fd)) {
      ReleaseSRWLockExclusive(&g_finds_lock);
      return TRUE;
    }
  }
  ReleaseSRWLockExclusive(&g_finds_lock);
  SetLastError(e);
  return r;
}
static BOOL WINAPI h_FindClose(HANDLE h) {
  if (g_finds) {
    AcquireSRWLockExclusive(&g_finds_lock);
    for (size_t i = 0; i < g_finds->size(); i++)
      if ((*g_finds)[i].h == h) {
        (*g_finds)[i] = g_finds->back();
        g_finds->pop_back();
        break;
      }
    ReleaseSRWLockExclusive(&g_finds_lock);
  }
  return o_FindClose(h);
}

static BOOL WINAPI h_DeleteFileW(LPCWSTR p) {
  if (find(p) || find_vdir(p)) {
    event("refused deleting", p);
    SetLastError(ERROR_ACCESS_DENIED);
    return FALSE;
  }
  return o_DeleteFileW(p);
}
static BOOL WINAPI h_MoveFileExW(LPCWSTR a, LPCWSTR b, DWORD fl) {
  if (find(a) || find(b) || find_vdir(a) || find_vdir(b)) {
    event("refused a move of or onto", (find(a) || find_vdir(a)) ? a : b);
    SetLastError(ERROR_ACCESS_DENIED);
    return FALSE;
  }
  return o_MoveFileExW(a, b, fl);
}
static BOOL WINAPI h_CopyFileExW(LPCWSTR a, LPCWSTR b, LPPROGRESS_ROUTINE pr, LPVOID d, LPBOOL c, DWORD fl) {
  if (find(b) || find_vdir(b)) {
    event("refused a copy onto", b);
    SetLastError(ERROR_ACCESS_DENIED);
    return FALSE;
  }
  const Entry* e = find(a);   // (copying a listed file copies the replacement)
  return o_CopyFileExW(e ? e->real.c_str() : a, b, pr, d, c, fl);
}

// (w, a, + write; D is delete on close; only the part before ",ccs=" counts)
template <class C>
static bool mode_writes(const C* m) {
  if (!m) return false;
  for (; *m && *m != C(','); m++)
    if (*m == C('w') || *m == C('a') || *m == C('+') || *m == C('D')) return true;
  return false;
}
static FILE* h__wfopen(const wchar_t* p, const wchar_t* m) {
  const Entry* e = find(p);
  if (!e && find_vdir(p)) {   // (a new folder: no file opens there)
    set_errno(mode_writes(m) ? EACCES : ENOENT);
    return nullptr;
  }
  if (!e) return o__wfopen(p, m);
  if (mode_writes(m)) {
    event("refused a write open of", p);
    set_errno(EACCES);
    return nullptr;
  }
  return o__wfopen(e->real.c_str(), m);
}
static FILE* h_fopen(const char* p, const char* m) {
  std::wstring w = widen(p);
  const Entry* e = find(w.c_str());
  if (!e && find_vdir(w.c_str())) {
    set_errno(mode_writes(m) ? EACCES : ENOENT);
    return nullptr;
  }
  if (!e) return o_fopen(p, m);
  if (mode_writes(m) || !g_wfopen) {
    event("refused a write open of", w.c_str());
    set_errno(EACCES);
    return nullptr;
  }
  return g_wfopen(e->real.c_str(), widen(m).c_str());
}
static FILE* h__fsopen(const char* p, const char* m, int sh) {
  std::wstring w = widen(p);
  const Entry* e = find(w.c_str());
  if (!e && find_vdir(w.c_str())) {
    set_errno(mode_writes(m) ? EACCES : ENOENT);
    return nullptr;
  }
  if (!e) return o__fsopen(p, m, sh);
  if (mode_writes(m) || !g_wfsopen) {
    event("refused a write open of", w.c_str());
    set_errno(EACCES);
    return nullptr;
  }
  return g_wfsopen(e->real.c_str(), widen(m).c_str(), sh);
}
static int h__stat64i32(const char* p, void* st) {
  std::wstring w = widen(p);
  const Entry* e = find(w.c_str());
  const VDir* v = e ? nullptr : find_vdir(w.c_str());
  if ((!e && !v) || !g_wstat64i32) return o__stat64i32(p, st);
  std::wstring real = e ? e->real : longp(v->real);   // (a new folder: its real folder's, a folder)
  if (real.compare(0, 4, L"\\\\?\\")) return g_wstat64i32(real.c_str(), st);
  // a path past MAX_PATH: ucrtbase's _wstat refuses the \\?\ form (ENOENT), so the result is made here, as _wstat64i32
  // makes it for a local drive file: mode from the attributes, the drive as device, size (32-bit) and times
  WIN32_FILE_ATTRIBUTE_DATA d;
  if (!o_GetFileAttributesExW(real.c_str(), GetFileExInfoStandard, &d)) {
    set_errno(ENOENT);
    return -1;
  }
  if (!(d.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) && (d.nFileSizeHigh || d.nFileSizeLow > 0x7FFFFFFFu)) {
    set_errno(EOVERFLOW);
    return -1;
  }
  struct _stat64i32 s{};
  bool dir = (d.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) != 0;
  s.st_mode = (unsigned short)((dir ? _S_IFDIR | _S_IEXEC : _S_IFREG) | _S_IREAD |
                               ((d.dwFileAttributes & FILE_ATTRIBUTE_READONLY) ? 0 : _S_IWRITE));
  s.st_mode |= (unsigned short)(((s.st_mode & 0700) >> 3) | ((s.st_mode & 0700) >> 6));
  s.st_nlink = 1;
  wchar_t drive = real[4] | 0x20;   // ("\\?\c:\...")
  s.st_dev = s.st_rdev = (drive >= L'a' && drive <= L'z') ? drive - L'a' : 0;
  s.st_size = dir ? 0 : (long)d.nFileSizeLow;
  auto t64 = [](const FILETIME& f) {
    int64_t v = ((int64_t)f.dwHighDateTime << 32 | f.dwLowDateTime) - 116444736000000000ll;
    return (__time64_t)(v / 10000000);
  };
  s.st_atime = t64(d.ftLastAccessTime);
  s.st_mtime = t64(d.ftLastWriteTime);
  s.st_ctime = t64(d.ftCreationTime);
  memcpy(st, &s, sizeof s);
  return 0;
}
static int h_remove(const char* p) {
  std::wstring w = widen(p);
  if (find(w.c_str()) || find_vdir(w.c_str())) {
    event("refused deleting", w.c_str());
    set_errno(EACCES);
    return -1;
  }
  return o_remove(p);
}
static int h_rename(const char* a, const char* b) {
  std::wstring wa = widen(a), wb = widen(b);
  if (find(wa.c_str()) || find(wb.c_str()) || find_vdir(wa.c_str()) || find_vdir(wb.c_str())) {
    event("refused a rename of or onto", (find(wa.c_str()) || find_vdir(wa.c_str())) ? wa.c_str() : wb.c_str());
    set_errno(EACCES);
    return -1;
  }
  return o_rename(a, b);
}
// std::fstream's open (msvcp140 std::_Fiopen): mode = ios_base::openmode (out 2, app 8, trunc 0x10 write)
static FILE* h_FiopenW(const wchar_t* p, int mode, int prot) {
  const Entry* e = find(p);
  if (!e && find_vdir(p)) return nullptr;   // (a new folder: no file opens there)
  if (!e) return o_FiopenW(p, mode, prot);
  if (mode & 0x1A) {
    event("refused a write open of", p);
    return nullptr;
  }
  return o_FiopenW(e->real.c_str(), mode, prot);
}
static FILE* h_FiopenA(const char* p, int mode, int prot) {
  std::wstring w = widen(p);
  const Entry* e = find(w.c_str());
  if (!e && find_vdir(w.c_str())) return nullptr;
  if (!e) return o_FiopenA(p, mode, prot);
  if (mode & 0x1A) {
    event("refused a write open of", w.c_str());
    return nullptr;
  }
  if (!o_FiopenW) {   // (rexruntime imports only the narrow one: the stock file, as without the table)
    event("narrow fstream open, stock used for", w.c_str());
    return o_FiopenA(p, mode, prot);
  }
  return o_FiopenW(e->real.c_str(), mode, prot);
}

// ---- install (DllMain, from patch_exe: rexruntime's import slots only)
struct Hook {
  const char* name;
  void* hook;
  void** orig;
};
#define RD_HOOK(n) {#n, (void*)&h_##n, (void**)&o_##n}
static const Hook kHooks[] = {
    RD_HOOK(CreateFileW),   RD_HOOK(CreateFileA),      RD_HOOK(GetFileAttributesExW), RD_HOOK(GetFileAttributesW),
    RD_HOOK(FindFirstFileW), RD_HOOK(FindFirstFileExW), RD_HOOK(FindNextFileW),       RD_HOOK(FindClose),
    RD_HOOK(DeleteFileW),   RD_HOOK(MoveFileExW),      RD_HOOK(CopyFileExW),          RD_HOOK(_wfopen),
    RD_HOOK(fopen),         RD_HOOK(_fsopen),          RD_HOOK(_stat64i32),           RD_HOOK(remove),
    RD_HOOK(rename),
    {"?_Fiopen@std@@YAPEAU_iobuf@@PEB_WHH@Z", (void*)&h_FiopenW, (void**)&o_FiopenW},
    {"?_Fiopen@std@@YAPEAU_iobuf@@PEBDHH@Z", (void*)&h_FiopenA, (void**)&o_FiopenA},
};
#undef RD_HOOK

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

// HOD_REDIRECTS set but install never ran (the proxy's hook point failed): one line, as the hub's off_if_asked
static void off_if_asked(const char* why) {
  wchar_t v[2];
  if (GetEnvironmentVariableW(L"HOD_REDIRECTS", v, 2)) logf("redirects: off (%s)", why);
}

// HOD_REDIRECTS set: rexruntime's slots of the file functions point at the hooks (all of the ones it imports, or none:
// a slot that can't be written puts back the ones written before). The table is read later, on the first call.
static void install(HMODULE runtime) {
  std::vector<wchar_t> env(32768);   // (heap: DllMain)
  DWORD n = GetEnvironmentVariableW(L"HOD_REDIRECTS", env.data(), 32768);
  if (!n) return;   // (not asked for: nothing hooked, nothing logged)
  if (n >= 32768) return logf("redirects: off (HOD_REDIRECTS is too long)");
  g_table_path = new std::wstring(env.data(), n);
  g_finds = new std::vector<FindState>;   // (made here, before any hooked call: never null while the hooks are in)
  if (HMODULE u = GetModuleHandleW(L"ucrtbase.dll")) {
    g_wfopen = (decltype(g_wfopen))GetProcAddress(u, "_wfopen");
    g_wfsopen = (decltype(g_wfsopen))GetProcAddress(u, "_wfsopen");
    g_wstat64i32 = (decltype(g_wstat64i32))GetProcAddress(u, "_wstat64i32");
    g_errno = (decltype(g_errno))GetProcAddress(u, "_errno");
  }
  auto* b = (BYTE*)runtime;
  auto* nt = (IMAGE_NT_HEADERS*)(b + ((IMAGE_DOS_HEADER*)b)->e_lfanew);
  auto& dir = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT];
  struct Done {
    void** slot;
    void* old;
  };
  std::vector<Done> done;
  bool failed = false;
  for (auto* d = (IMAGE_IMPORT_DESCRIPTOR*)(b + dir.VirtualAddress); dir.VirtualAddress && d->Name && !failed; d++) {
    const char* dll = (const char*)b + d->Name;
    if (_strnicmp(dll, "kernel32", 8) && _strnicmp(dll, "api-ms-win-core-file", 20) && _strnicmp(dll, "kernelbase", 10) &&
        _strnicmp(dll, "api-ms-win-crt-stdio", 20) && _strnicmp(dll, "api-ms-win-crt-filesystem", 25) &&
        _strnicmp(dll, "ucrtbase", 8) && _strnicmp(dll, "msvcp140", 8))
      continue;
    if (!d->OriginalFirstThunk) continue;
    auto* names = (IMAGE_THUNK_DATA*)(b + d->OriginalFirstThunk);
    auto* slots = (IMAGE_THUNK_DATA*)(b + d->FirstThunk);
    for (; names->u1.AddressOfData && !failed; names++, slots++) {
      if (IMAGE_SNAP_BY_ORDINAL(names->u1.Ordinal)) continue;
      const char* fn = (const char*)((IMAGE_IMPORT_BY_NAME*)(b + names->u1.AddressOfData))->Name;
      for (const Hook& h : kHooks) {
        if (strcmp(fn, h.name)) continue;
        void* cur = (void*)slots->u1.Function;
        if (*h.orig && *h.orig != cur) {   // (imported twice, bound differently: both can't be the original)
          failed = true;
          break;
        }
        *h.orig = cur;
        if (!set_slot((void**)&slots->u1.Function, h.hook)) {
          failed = true;
          break;
        }
        done.push_back({(void**)&slots->u1.Function, cur});
        break;
      }
    }
  }
  if (failed || done.empty() || !o_CreateFileW || !o_GetFileAttributesExW || !o_FindFirstFileW || !o_FindNextFileW ||
      !o_FindClose) {
    for (const Done& x : done) set_slot(x.slot, x.old);
    // (the table code calls o_GetFileAttributes*: with the hooks off it is never reached)
    return logf("redirects: off (rexruntime's file imports could not all be hooked: %zu written, then put back)", done.size());
  }
  g_installed = true;
}

}  // namespace redirects
