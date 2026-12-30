// Offline test of behaviour/bh_soundfind.h (hod.sound_bank's package banks, hod.sound's honest answer).
// build_soundfind.cmd [hodproxy folder] builds out\test_bh_soundfind.exe.
#include "behaviour/bh_soundfind.h"
#include <cstdio>
#include <map>

static int g_fail = 0, g_pass = 0;
#define CHECK(c)                                                    \
  do {                                                              \
    if (c) g_pass++;                                                \
    else { g_fail++; printf("FAIL line %d: %s\n", __LINE__, #c); }  \
  } while (0)

static bool played(const char* cue, bool stage, bool jp, int tag, const char* want) {
  char out[64];
  return bhsnd::cue_as_played(cue, stage, jp, tag, out, sizeof out) && !strcmp(out, want);
}

struct FakeGuest {
  std::map<uint32_t, uint32_t> mem;
  std::map<uint32_t, uint16_t> answer;   // handle -> the lookup's answer
  bool calls_ok = true;
  int calls = 0;
  bool rd32(uint32_t a, uint32_t* v) {
    auto i = mem.find(a);
    if (i == mem.end()) return false;
    *v = i->second;
    return true;
  }
  bool call(uint32_t fn, uint32_t a1, uint32_t a2, uint64_t* r3) {
    if (!calls_ok) return false;
    calls++;
    (void)fn, (void)a2;
    *r3 = 0xABCD0000u | answer[a1];
    return true;
  }
};

static void make_banks(FakeGuest& g, uint32_t cap, std::initializer_list<std::pair<uint32_t, uint16_t>> banks) {
  const uint32_t arr = 0x40000000;
  g.mem[bhsnd::kSbCap] = cap;
  g.mem[bhsnd::kSbPtr] = arr;
  for (uint32_t j = 0; j < cap; j++) g.mem[arr + j * bhsnd::kEntry + bhsnd::kEntryHandle] = 0;
  uint32_t j = 0;
  for (auto& b : banks) {
    uint32_t h = b.first;
    g.mem[arr + j * bhsnd::kEntry + bhsnd::kEntryHandle] = h;
    g.mem[h] = h + 0x100;          // vtable
    g.mem[h + 0x100] = 0x82001234; // method 0
    g.answer[h] = b.second;
    j += 2;                        // (a free entry between)
  }
}

static void mkfile(const std::wstring& p) {
  HANDLE h = CreateFileW(p.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, 0, nullptr);
  if (h != INVALID_HANDLE_VALUE) CloseHandle(h);
}

int main() {
  // cue_as_played
  CHECK(played("VX_a", true, false, -1, "VX_a"));
  CHECK(played("VX_a", true, true, -1, "VXJ_a"));
  CHECK(played("VXJ_a", true, false, -1, "VX_a"));
  CHECK(played("VXJ_a", true, true, -1, "VXJ_a"));
  CHECK(played("VX_a", false, true, -1, "VX_a"));     // menu path: no switch swap
  CHECK(played("VXJ_a", false, false, -1, "VXJ_a"));
  CHECK(played("VX_a", true, false, 1, "VXJ_a"));     // the tag's language wins
  CHECK(played("VXJ_a", true, true, 0, "VX_a"));
  CHECK(played("VX_a", false, false, 1, "VXJ_a"));
  CHECK(played("SE_hit", true, true, 1, "SE_hit"));   // not a voice: as is
  CHECK(played("VXa", true, true, -1, "VXa"));
  {
    char tiny[5];
    CHECK(!bhsnd::cue_as_played("VX_abc", true, true, -1, tiny, sizeof tiny));
    CHECK(bhsnd::cue_as_played("VX_a", true, false, -1, tiny, sizeof tiny));
  }

  // voice_twin
  {
    char t[64], tiny[6];
    CHECK(bhsnd::voice_twin("VX_a_b", t, sizeof t) && !strcmp(t, "VXJ_a_b"));
    CHECK(bhsnd::voice_twin("VXJ_a_b", t, sizeof t) && !strcmp(t, "VX_a_b"));
    CHECK(!bhsnd::voice_twin("SE_a", t, sizeof t) && !bhsnd::voice_twin("VXa", t, sizeof t) && !bhsnd::voice_twin("", t, sizeof t));
    CHECK(bhsnd::voice_twin("VX_a", tiny, sizeof tiny) && !bhsnd::voice_twin("VX_ab", tiny, sizeof tiny));
  }
  // bank_use: (name, japanese, has a twin, both) -> the bank named, its twin
  {
    auto use = [](const char* n, bool jp, bool twin, bool both) {
      const bhsnd::BankUse u = bhsnd::bank_use(n, jp, twin, both);
      return (u.named ? 1 : 0) | (u.twin ? 2 : 0);
    };
    CHECK(use("VX_a", false, true, false) == 1 && use("VX_a", true, true, false) == 2 && use("VX_a", true, false, false) == 1);
    CHECK(use("VXJ_a", true, true, false) == 1 && use("VXJ_a", false, true, false) == 2 && use("VXJ_a", false, false, false) == 1);
    CHECK(use("VX_a", true, true, true) == 3 && use("VX_a", false, true, true) == 1 && use("SE_a", true, true, false) == 1);
  }

  // cue_in_banks
  {
    FakeGuest g;
    make_banks(g, 8, {{0x50000000, 0xFFFF}, {0x50001000, 7}});
    CHECK(bhsnd::cue_in_banks(g, 0x7000) == 1);
    CHECK(g.calls == 2);
  }
  {
    FakeGuest g;
    make_banks(g, 8, {{0x50000000, 0xFFFF}, {0x50001000, 0xFFFF}});
    CHECK(bhsnd::cue_in_banks(g, 0x7000) == 0);
  }
  {
    FakeGuest g;
    make_banks(g, 8, {});
    CHECK(bhsnd::cue_in_banks(g, 0x7000) == 0);
    CHECK(g.calls == 0);
  }
  {
    FakeGuest g;
    g.mem[bhsnd::kSbCap] = 4;
    g.mem[bhsnd::kSbPtr] = 0;
    CHECK(bhsnd::cue_in_banks(g, 0x7000) == 0);   // no list yet
  }
  {
    FakeGuest g;
    CHECK(bhsnd::cue_in_banks(g, 0x7000) == -1);  // unreadable globals
  }
  {
    FakeGuest g;
    make_banks(g, 200, {});
    g.mem[bhsnd::kSbCap] = 0xFFFFFFFF;
    CHECK(bhsnd::cue_in_banks(g, 0x7000) == -1);  // capacity past guest memory
  }
  {
    FakeGuest g;   // (OpenHoD's list grows past the game's 64: a cue in the 100th entry)
    make_banks(g, 200, {});
    const uint32_t at = 0x40000000 + 99 * bhsnd::kEntry + bhsnd::kEntryHandle, h = 0x50000000;
    g.mem[at] = h, g.mem[h] = h + 0x100, g.mem[h + 0x100] = 0x82001234, g.answer[h] = 3;
    CHECK(bhsnd::cue_in_banks(g, 0x7000) == 1);
  }
  {
    FakeGuest g;
    make_banks(g, 8, {{0x50000000, 3}});
    g.mem.erase(0x50000000);                       // the handle's vtable unreadable
    CHECK(bhsnd::cue_in_banks(g, 0x7000) == -1);
  }
  {
    FakeGuest g;
    make_banks(g, 8, {{0x50000000, 0xFFFF}});
    g.mem.erase(0x40000000 + 3 * bhsnd::kEntry + bhsnd::kEntryHandle);   // an entry unreadable
    CHECK(bhsnd::cue_in_banks(g, 0x7000) == -1);
  }
  {
    FakeGuest g;
    make_banks(g, 8, {{0x50000000, 3}});
    g.calls_ok = false;
    CHECK(bhsnd::cue_in_banks(g, 0x7000) == -1);
  }
  {
    FakeGuest g;
    make_banks(g, 8, {{0x50000000, 0}});           // cue index 0 is found
    CHECK(bhsnd::cue_in_banks(g, 0x7000) == 1);
  }

  // bank_name
  {
    char n[32];
    CHECK(bhsnd::bank_name("D:\\data\\sound\\cvrom_se.xsb", n, sizeof n) && !strcmp(n, "cvrom_se"));
    CHECK(!bhsnd::bank_name("D:\\data\\sound\\x.xwb", n, sizeof n));
    CHECK(!bhsnd::bank_name("DLC13:\\data\\sound\\x.xsb", n, sizeof n));
    CHECK(!bhsnd::bank_name("D:\\data\\sound\\.xsb", n, sizeof n));
    char t[4];
    CHECK(!bhsnd::bank_name("D:\\data\\sound\\abcd.xsb", t, sizeof t));
    CHECK(bhsnd::bank_name("D:\\data\\sound\\abc.xsb", t, sizeof t) && !strcmp(t, "abc"));
  }

  // package_number
  CHECK(bhsnd::package_number(L"HoDGameMod_13") == 13);
  CHECK(bhsnd::package_number(L"hodmod_07") == 7);
  CHECK(bhsnd::package_number(L"HoDEditor_40") == 40);
  CHECK(bhsnd::package_number(L"HoDMusic_02") == 2);
  CHECK(bhsnd::package_number(L"HoDGameMod_1") == -1);
  CHECK(bhsnd::package_number(L"HoDGameMod_123") == 123);
  CHECK(bhsnd::package_number(L"HoDGameMod_4096") == 4096);
  CHECK(bhsnd::package_number(L"HoDGameMod_012") == -1);
  CHECK(bhsnd::package_number(L"HoDGameMod_1a") == -1);
  CHECK(bhsnd::package_number(L"DLC_13") == -1);

  // user_root
  CHECK(bhsnd::user_root(L"game.exe \"--user_data_root=C:\\A B\\user\" --x", L"C:\\G\\game.exe") == L"C:\\A B\\user");
  CHECK(bhsnd::user_root(L"game.exe --user_data_root=C:\\AB\\user\\ --x", L"C:\\G\\game.exe") == L"C:\\AB\\user");
  CHECK(bhsnd::user_root(L"game.exe --x", L"C:\\G\\game.exe") == L"C:\\G\\user");
  CHECK(bhsnd::user_root(nullptr, L"C:\\G\\game.exe") == L"C:\\G\\user");
  CHECK(bhsnd::user_root(L"game.exe --user_data_root= --x", L"C:\\G\\game.exe") == L"C:\\G\\user");
  CHECK(bhsnd::user_root(L"game.exe", nullptr).empty());

  // content_dirs + bank_packages on a temp folder
  {
    wchar_t tmp[MAX_PATH];
    GetTempPathW(MAX_PATH, tmp);
    std::wstring root = std::wstring(tmp) + L"bhsoundfind_" + std::to_wstring(GetCurrentProcessId());
    std::wstring p1 = root + L"\\prof1\\58410a7a\\00000002", p2 = root + L"\\prof2\\58410A7A\\00000002";
    for (const std::wstring& d : {root, root + L"\\prof1", root + L"\\prof1\\58410a7a", p1, root + L"\\prof2",
                                  root + L"\\prof2\\58410A7A", p2, root + L"\\noprof"})
      CreateDirectoryW(d.c_str(), nullptr);
    auto mkpkg = [&](const std::wstring& dir, const wchar_t* folder, bool xsb, bool xwb) {
      std::wstring s = dir + L"\\" + folder;
      CreateDirectoryW(s.c_str(), nullptr);
      CreateDirectoryW((s + L"\\data").c_str(), nullptr);
      CreateDirectoryW((s + L"\\data\\sound").c_str(), nullptr);
      if (xsb) mkfile(s + L"\\data\\sound\\bk.xsb");
      if (xwb) mkfile(s + L"\\data\\sound\\bk.xwb");
    };
    auto dirs = bhsnd::content_dirs(root);
    CHECK(dirs.size() == 2);
    CHECK(bhsnd::content_dirs(L"").empty());
    CHECK(bhsnd::content_dirs(root + L"\\missing").empty());
    CHECK(bhsnd::bank_packages(dirs, "bk").empty());
    mkpkg(p1, L"HoDGameMod_13", true, true);
    mkpkg(p1, L"HoDGameMod_14", true, false);   // no .xwb: not it
    mkpkg(p1, L"Other_15", true, true);         // not ours
    auto one = bhsnd::bank_packages(dirs, "bk");
    CHECK(one.size() == 1 && one[0] == 13);
    mkpkg(p2, L"HoDGameMod_13", true, true);    // the same package in another profile: once
    auto same = bhsnd::bank_packages(dirs, "bk");
    CHECK(same.size() == 1 && same[0] == 13);
    mkpkg(p2, L"HoDMod_20", true, true);        // a second package: two
    auto two = bhsnd::bank_packages(dirs, "bk");
    CHECK(two.size() == 2);
    CHECK(bhsnd::bank_packages(dirs, "other").empty());
    // clean up
    std::wstring cmd = L"cmd /c rmdir /s /q \"" + root + L"\"";
    _wsystem(cmd.c_str());
  }

  printf("soundfind: %d passed, %d failed\n", g_pass, g_fail);
  return g_fail ? 1 : 0;
}
