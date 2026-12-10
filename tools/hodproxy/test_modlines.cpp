// Offline test of modlines.h (the modules.txt rules across lines: shot-module pool, names, slots).
// Build and run (from the repo root, after tools\vsenv.cmd):
//   toolchain\clang+llvm-20.1.8-x86_64-pc-windows-msvc\bin\clang++.exe -std=c++20 -O1 -Wall tools\hodproxy\test_modlines.cpp -o work\behaviour_dev\out\test_modlines.exe
#include "modlines.h"

#include <cstdio>
#include <string>
#include <vector>

static int g_fail, g_pass;
static void check(bool ok, const char* what) {
  if (ok) g_pass++;
  else g_fail++, printf("FAIL %s\n", what);
}

using modlines::Entry;
static Entry shot(const char* name, uint32_t slot = 0) {
  std::string n = name;
  return Entry{"dll/shot/" + n + ".dll", n + ".dll", "modules\\harmonyrecomp_" + n, slot, true};
}
static Entry enemy(const char* name, uint32_t slot = 0) {
  std::string n = name;
  return Entry{"dll/enemy/" + n + ".dll", n + ".dll", "modules\\harmonyrecomp_" + n, slot, false};
}

int main() {
  // names
  check(modlines::shot_path_ok("dll/shot/dllshota.dll"), "1 char name");
  check(modlines::shot_path_ok("dll/shot/dllshotabcdefghijklmnopqrstuvwx.dll"), "24 char name");
  check(!modlines::shot_path_ok("dll/shot/dllshotabcdefghijklmnopqrstuvwxy.dll"), "25 chars refused");
  check(!modlines::shot_path_ok("dll/shot/dllshot.dll"), "empty name refused");
  check(!modlines::shot_path_ok("dll/shot/dllshotfcaxe.dll"), "official dllshotfcaxe refused");
  check(!modlines::shot_path_ok("dll/shot/dllshotPWorm.dll"), "upper case refused (the runtime key is lower case)");
  check(!modlines::shot_path_ok("dll/shot/dllshot_x.dll"), "underscore refused");
  check(!modlines::shot_path_ok("dll/enemy/dllshotabc.dll"), "other folder refused");
  check(!modlines::shot_path_ok("dll/shot/dllshotabc.dl"), "other extension refused");
  const char* cotm[] = {"dllshotpworm", "dllshotsoulpworm", "dllshotcerbs", "dllshotsoulcerbs", "dllshotlearncerbs",
                        "dllshotsbomb", "dllshotsoulsbomb"};
  bool all = true;
  for (const char* c : cotm) all = all && modlines::shot_path_ok(std::string("dll/shot/") + c + ".dll");
  check(all, "the seven Catacombs names pass");

  // slots
  uint32_t v = 0;
  check(modlines::parse_slot("0x86000000", &v) && v == 0x86000000, "first slot");
  check(modlines::parse_slot("0x87F00000", &v) && v == 0x87F00000, "last slot");
  check(modlines::parse_slot("0x87a00000", &v) && v == 0x87A00000, "lower-case hex");
  check(!modlines::parse_slot("0x85F00000", &v), "below the range");
  check(!modlines::parse_slot("0x88000000", &v), "above the range");
  check(!modlines::parse_slot("0x86080000", &v), "not on a slot boundary");
  check(modlines::parse_slot("0x89F00000", &v) && v == 0x89F00000, "slot 32 (the second run's first)");
  check(modlines::parse_slot("0x8BE00000", &v) && v == 0x8BE00000, "slot 63 (the last)");
  check(!modlines::parse_slot("0x89E00000", &v) && !modlines::parse_slot("0x8BF00000", &v) &&
        !modlines::parse_slot("0x89F80000", &v) && !modlines::parse_slot("0x89380000", &v), "around the second run");
  check(!modlines::parse_slot("86000000", &v) && !modlines::parse_slot("0x8600000", &v) && !modlines::parse_slot("0x8600000g", &v),
        "malformed");

  // fields
  std::string g, pe, lib, slot;
  check(modlines::split_fields("a|b|c", &g, &pe, &lib, &slot) && g == "a" && pe == "b" && lib == "c" && slot.empty(), "three fields");
  check(modlines::split_fields("a|b|c|0x86000000", &g, &pe, &lib, &slot) && lib == "c" && slot == "0x86000000", "four fields");
  check(!modlines::split_fields("a|b", &g, &pe, &lib, &slot), "two fields refused");
  check(!modlines::split_fields("a|b|c|d|e", &g, &pe, &lib, &slot), "five fields refused");
  check(!modlines::split_fields("a|b|c|", &g, &pe, &lib, &slot), "a trailing | refused");

  // across lines
  std::vector<std::string> logs;
  auto lg = [&](const char* s) { logs.push_back(s); };
  auto names = [](const std::vector<Entry>& v) {
    std::string s;
    for (auto& e : v) s += (s.empty() ? "" : ",") + e.guest.substr(e.guest.rfind('/') + 1);
    return s;
  };
  {
    auto out = modlines::resolve({shot("dllshota", 0x87700000), enemy("dll_abcde", 0x86000000), shot("dllshotb")}, lg);
    check(out.size() == 3 && logs.empty(), "distinct lines all kept");
  }
  logs.clear();
  {
    auto out = modlines::resolve({shot("dllshota", 0x87700000), shot("dllshotb"), shot("dllshota", 0x87700000)}, lg);
    check(names(out) == "dllshota.dll,dllshotb.dll" && logs.size() == 1, "the same line twice: kept once, in list order");
  }
  logs.clear();
  {
    auto out = modlines::resolve({shot("dllshota", 0x87700000), shot("dllshotb"), shot("dllshota", 0x87800000)}, lg);
    check(names(out) == "dllshotb.dll" && logs.size() == 1, "one name, two slots: both refused");
  }
  logs.clear();
  {
    auto out = modlines::resolve({shot("dllshota", 0x87700000), shot("dllshota", 0x87700000), shot("dllshota", 0x87800000)}, lg);
    check(out.empty() && logs.size() == 1, "one name: identical pair plus a different one: all refused");
  }
  logs.clear();
  {
    auto out = modlines::resolve({shot("dllshota", 0x87700000), enemy("dll_abcde", 0x87700000), shot("dllshotc", 0x87900000)}, lg);
    check(names(out) == "dllshotc.dll" && logs.size() == 2, "one slot, two modules (shot and enemy): both refused");
  }
  logs.clear();
  {
    auto out = modlines::resolve({shot("dllshota"), shot("dllshotb")}, lg);
    check(out.size() == 2, "lines without slots never clash on slot 0");
  }
  logs.clear();
  {
    std::vector<Entry> in;
    for (int i = 0; i < modlines::kShotPool + 2; i++) in.push_back(shot(("dllshot" + std::to_string(i)).c_str()));
    in.push_back(enemy("dll_abcde"));
    auto out = modlines::resolve(in, lg);
    int shots = 0;
    for (auto& e : out) shots += e.shot;
    check(shots == modlines::kShotPool && out.size() == (size_t)modlines::kShotPool + 1 && logs.size() == 2 &&
              out.back().guest == "dll/enemy/dll_abcde.dll",
          "pool: 64 shot modules, later ones refused, enemies not counted");
    check(modlines::kShotPool == 64, "the pool is the 64 clone slots");
  }
  printf("%d passed, %d failed\n", g_pass, g_fail);
  return g_fail ? 1 : 0;
}
