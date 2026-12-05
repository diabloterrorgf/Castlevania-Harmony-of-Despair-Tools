// Offline checks for bh_soundfind.h's file_packages: which HoD package holds a behaviour mod's sprite that is not a
// game file (features.h behaviour_art_package, bh_art.h; the Order of Shadows game check GT-1b, 2026-12-05: Desmond's
// art in the mod's package HoDGameMod_63 was "not there"). Runs on a temp folder laid out as the game's user data root.
// Build and run (from the checkout root):
//   toolchain\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin\clang++.exe -std=c++20 -O1 -fuse-ld=lld -DUNICODE
//     -D_UNICODE -Itools/hodproxy tools/hodproxy/test_artfind.cpp -o work/behaviour_dev/out/test_artfind.exe
//   work\behaviour_dev\out\test_artfind.exe
#include "behaviour/bh_soundfind.h"
#include <cstdio>
#include <string>

static int g_fail = 0, g_n = 0;
#define CHECK(c)                                                                \
  do {                                                                          \
    g_n++;                                                                      \
    if (!(c)) g_fail++, std::printf("FAIL %s:%d %s\n", __FILE__, __LINE__, #c); \
  } while (0)

static std::wstring g_root;
static void mkdirs(const std::wstring& rel) {   // (each part of rel under g_root)
  std::wstring p = g_root;
  size_t i = 0;
  while (i <= rel.size()) {
    size_t j = rel.find(L'\\', i);
    if (j == std::wstring::npos) j = rel.size();
    p += L"\\" + rel.substr(i, j - i);
    CreateDirectoryW(p.c_str(), nullptr);
    i = j + 1;
  }
}
static void put(const std::wstring& rel) {   // an empty file at rel (its folders made)
  size_t k = rel.rfind(L'\\');
  if (k != std::wstring::npos) mkdirs(rel.substr(0, k));
  HANDLE h = CreateFileW((g_root + L"\\" + rel).c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, 0, nullptr);
  if (h != INVALID_HANDLE_VALUE) CloseHandle(h);
}
static void wipe(const std::wstring& p) {
  WIN32_FIND_DATAW f;
  HANDLE h = FindFirstFileW((p + L"\\*").c_str(), &f);
  if (h != INVALID_HANDLE_VALUE) {
    do {
      if (!wcscmp(f.cFileName, L".") || !wcscmp(f.cFileName, L"..")) continue;
      std::wstring q = p + L"\\" + f.cFileName;
      if (f.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) wipe(q);
      else DeleteFileW(q.c_str());
    } while (FindNextFileW(h, &f));
    FindClose(h);
  }
  RemoveDirectoryW(p.c_str());
}

int main() {
  wchar_t tmp[MAX_PATH];
  GetTempPathW(MAX_PATH, tmp);
  g_root = std::wstring(tmp) + L"test_artfind_" + std::to_wstring(GetCurrentProcessId());
  CreateDirectoryW(g_root.c_str(), nullptr);
  const std::wstring c1 = L"0000000000000000\\58410a7a\\00000002", c2 = L"B13EBABEBABEBABE\\58410a7a\\00000002";
  put(c1 + L"\\HoDGameMod_63\\data\\oos\\p_desmd.opd");    // the GT-1b case: the mod's package
  put(c1 + L"\\HoDGameMod_63\\data\\oos\\c_desm.col");
  put(c1 + L"\\HoDMod_12\\data\\twice\\p_two.opd");        // the same file in two packages
  put(c2 + L"\\HoDEditor_20\\data\\twice\\p_two.opd");
  put(c1 + L"\\HoDMusic_40\\data\\again\\p_again.opd");     // one package, seen from both profiles
  put(c2 + L"\\HoDMusic_40\\data\\again\\p_again.opd");
  put(c1 + L"\\B7ED140B0000000000000000\\data\\dlc\\p_off.opd");   // an official package's folder: not ours
  put(c1 + L"\\HoDGameMod_7\\data\\bad\\p_bad.opd");       // not two digits
  mkdirs(c1 + L"\\HoDGameMod_05\\data\\oos\\p_desmd.opd");  // a folder of that name, no file
  mkdirs(L"empty_profile");                                 // a profile without content

  std::vector<std::wstring> dirs = bhsnd::content_dirs(g_root);
  CHECK(dirs.size() == 2);

  std::wstring host;
  std::vector<int> pk = bhsnd::file_packages(dirs, "data/oos/p_desmd.opd", &host);
  CHECK(pk.size() == 1 && pk[0] == 63);
  CHECK(host == g_root + L"\\" + c1 + L"\\HoDGameMod_63\\data\\oos\\p_desmd.opd");
  CHECK(bhsnd::is_file(host));

  host.clear();
  pk = bhsnd::file_packages(dirs, "data/twice/p_two.opd", &host);
  CHECK(pk.size() == 2 && ((pk[0] == 12 && pk[1] == 20) || (pk[0] == 20 && pk[1] == 12)));
  CHECK(!host.empty());

  pk = bhsnd::file_packages(dirs, "data/again/p_again.opd", nullptr);
  CHECK(pk.size() == 1 && pk[0] == 40);

  host = L"kept";
  CHECK(bhsnd::file_packages(dirs, "data/dlc/p_off.opd", &host).empty());
  CHECK(host == L"kept");   // (untouched when none holds it)
  CHECK(bhsnd::file_packages(dirs, "data/bad/p_bad.opd", nullptr).empty());
  CHECK(bhsnd::file_packages(dirs, "data/missing/p_none.opd", nullptr).empty());
  CHECK(bhsnd::file_packages(dirs, "", nullptr).empty());
  CHECK(bhsnd::file_packages({}, "data/oos/p_desmd.opd", nullptr).empty());

  // user_root: --user_data_root= on the command line, else <exe folder>\user
  CHECK(bhsnd::user_root(L"game.exe \"--user_data_root=C:\\a b\\user\" x", nullptr) == L"C:\\a b\\user");
  CHECK(bhsnd::user_root(L"game.exe --user_data_root=C:\\u\\ x", nullptr) == L"C:\\u");
  CHECK(bhsnd::user_root(L"game.exe", L"C:\\g\\harmonyrecomp.exe") == L"C:\\g\\user");

  wipe(g_root);
  std::printf("%d of %d passed\n", g_n - g_fail, g_n);
  return g_fail ? 1 : 0;
}
