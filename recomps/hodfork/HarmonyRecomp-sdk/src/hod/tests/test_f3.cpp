// OpenHoD F3 offline tests, the parts with no SDK state: per-copy options, hodmods\modules.txt, the redirect table
// and the merged folder tree. Run by run_tests.cmd. Every file is made under %TEMP%.
#include <process.h>

#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <map>
#include <string>
#include <vector>

#include "../files.h"
#include "../modules.h"
#include "../options.h"
#include "../platform/platform.h"

namespace fs = std::filesystem;

static int g_failures = 0;
static int g_checks = 0;

#define CHECK(cond, ...)                             \
  do {                                               \
    ++g_checks;                                      \
    if (!(cond)) {                                   \
      ++g_failures;                                  \
      std::printf("FAIL %s:%d: ", __FILE__, __LINE__); \
      std::printf(__VA_ARGS__);                      \
      std::printf("\n");                             \
    }                                                \
  } while (0)

static fs::path g_tmp;

static void Put(const fs::path& p, const std::string& text) {
  fs::create_directories(p.parent_path());
  std::ofstream(p, std::ios::binary) << text;
}

static bool Logged(const std::vector<std::string>& log, const std::string& part) {
  for (const auto& l : log)
    if (l.find(part) != std::string::npos) return true;
  return false;
}

static std::string U8(const fs::path& p) {
  const auto s = p.u8string();
  return std::string(s.begin(), s.end());
}

// ---- options ----

static void TestOptions() {
  const fs::path exe = g_tmp / "opt";
  std::map<std::string, std::string> env;
  hod::GetEnv get = [&env](const char* n) {
    auto it = env.find(n);
    return it == env.end() ? std::string() : it->second;
  };
  // nothing set: all off, no log
  auto o = hod::ReadCopyOptions(exe, get);
  CHECK(o.game_port == -1 && !o.instance && o.instance_settings.empty() && o.log.empty(), "unset options");

  // copy.txt: BOM, comments, tabs; the variable wins
  Put(exe / "hodmods" / "copy.txt",
      "\xEF\xBB\xBFgame_port 0 # any\n# instance 5\ninstance\t2\r\nsound_heap_mib   48\nobject_heap_mib 64\n"
      "game_portx 9\n");
  o = hod::ReadCopyOptions(exe, get);
  CHECK(o.game_port == 0, "copy.txt game_port 0 -> %d", o.game_port);
  CHECK(o.instance == 2, "copy.txt instance 2 -> %d", o.instance);
  CHECK(Logged(o.log, "sound heap: sound_heap_mib ignored (the heap grows by itself on this build)") &&
            Logged(o.log, "object heap: object_heap_mib ignored (the heap grows by itself on this build)"),
        "old heap lines are ignored with a log line");
  env["HOD_GAME_PORT"] = "51000";
  env["HOD_INSTANCE"] = "7";
  env["HOD_SOUND_HEAP_MIB"] = "16";
  env["HOD_OBJECT_HEAP_MIB"] = "600";
  o = hod::ReadCopyOptions(exe, get);
  CHECK(o.game_port == 51000, "the variable wins: %d", o.game_port);
  CHECK(o.instance == 0 && Logged(o.log, "instance: title off (bad value \"7\": 1-6)"), "instance 7 refused");
  CHECK(Logged(o.log, "object heap: object_heap_mib ignored"), "a heap variable is ignored with a log line");
  for (const char* bad : {"80", "65536", "x", "", "123456"}) {
    env["HOD_GAME_PORT"] = bad;
    o = hod::ReadCopyOptions(exe, get);
    if (*bad) CHECK(o.game_port == -1 && Logged(o.log, "gameport: off (bad value"), "game_port %s refused", bad);
  }

  // the instance folder needs its settings file
  env["HOD_INSTANCE_DIR"] = U8(g_tmp / "inst");
  fs::create_directories(g_tmp / "inst");
  o = hod::ReadCopyOptions(exe, get);
  CHECK(o.instance_settings.empty() && Logged(o.log, "instance: settings file off"), "instance dir without toml");
  Put(g_tmp / "inst" / "harmonyrecomp.toml", "");
  o = hod::ReadCopyOptions(exe, get);
  CHECK(o.instance_settings == g_tmp / "inst" / "harmonyrecomp.toml", "instance dir with an older launcher's toml");
  Put(g_tmp / "inst" / "OpenHoD.toml", "");
  o = hod::ReadCopyOptions(exe, get);
  CHECK(o.instance_settings == g_tmp / "inst" / "OpenHoD.toml", "instance dir with toml");

  CHECK(hod::CopyNumber(" 12 ") == 12 && hod::CopyNumber("12a") == -1 && hod::CopyNumber("") == -1 &&
            hod::CopyNumber("123456") == -1 && hod::CopyNumber("99999") == 99999,
        "CopyNumber");

  // the output device per copy (T-recomp-fork-sdk-copy-options): an endpoint id, "default", or refused
  const std::string id = "{0.0.0.00000000}.{a1b2c3d4-0000-4e5f-8a9b-0123456789AB}";
  CHECK(o.audio_device.empty() && !Logged(o.log, "audio:"), "no audio option: nothing");
  env["HOD_AUDIO_DEVICE"] = id;
  o = hod::ReadCopyOptions(exe, get);
  CHECK(o.audio_device == id && !o.audio_default && Logged(o.log, "audio: on (this copy's sound goes to " + id), "an endpoint id");
  env["HOD_AUDIO_DEVICE"] = "default";
  o = hod::ReadCopyOptions(exe, get);
  CHECK(o.audio_device.empty() && o.audio_default && Logged(o.log, "audio: the system's default output (as asked)"), "default");
  for (const char* bad : {"{0.0.1.00000000}.{a1b2c3d4-0000-4e5f-8a9b-0123456789ab}",   // a capture endpoint
                          "{0.0.0.00000000}.{a1b2c3d4-0000-4e5f-8a9b-0123456789a}",    // short
                          "{0.0.0.00000000}.{a1b2c3d4x0000-4e5f-8a9b-0123456789ab}",   // no dash
                          "{0.0.0.00000000}.{g1b2c3d4-0000-4e5f-8a9b-0123456789ab}",   // not hex
                          "Speakers"}) {
    env["HOD_AUDIO_DEVICE"] = bad;
    o = hod::ReadCopyOptions(exe, get);
    CHECK(o.audio_device.empty() && Logged(o.log, "audio: off (bad device id"), "refused: %s", bad);
  }
  env.erase("HOD_AUDIO_DEVICE");
  Put(exe / "hodmods" / "copy.txt", "audio_device " + id + "  # the second output\n");
  o = hod::ReadCopyOptions(exe, get);
  CHECK(o.audio_device == id, "copy.txt audio_device");
  CHECK(hod::AudioEndpointId(id) && !hod::AudioEndpointId(id + " ") && !hod::AudioEndpointId(""), "AudioEndpointId");
}

// ---- modules ----

static void TestModules() {
  const fs::path exe = g_tmp / "mod";
  auto exists = [](const fs::path& p) { return fs::is_regular_file(p); };
  std::vector<std::string> exe_own = {"dll/shot/dllshotown.dll"};
  auto registers = [&exe_own](const std::string& g) {
    for (auto& o : exe_own)
      if (o == g) return true;
    return false;
  };
  auto list = hod::modules::Read(exe, {"rexkernel.dll", 0x1234, 0x5000}, registers, exists);
  CHECK(!list.present && Logged(list.log, "modules: no hodmods\\modules.txt (nothing to add)"), "no list");

  for (const char* lib : {"harmonyrecomp_dll_ab123.dll", "harmonyrecomp_dll_cd456.dll", "harmonyrecomp_dll_ef789.dll",
                          "harmonyrecomp_dll_gh000.dll", "harmonyrecomp_dlltest12.dll",
                          "harmonyrecomp_dllshotpworm.dll", "harmonyrecomp_dll_ij111.dll"}) {
    Put(exe / "hodmods" / "modules" / lib, "x");
  }
  const std::string body =
      "# made by the Mod Loader\n"
      "runtime rexkernel.dll 00001234 00005000\n"
      "module dll/enemy/dll_ab123.dll|dll_ab123.dll|modules\\harmonyrecomp_dll_ab123.dll\n"
      "module dll/enemy/dll_ab123.dll|dll_ab123.dll|modules\\harmonyrecomp_dll_ab123.dll\n"   // same line twice
      "module dll/enemy/dll_cd456.dll|dll_cd456.dll|modules\\harmonyrecomp_dll_cd456.dll|0x86100000\n"
      "module dll/enemy/dll_ef789.dll|dll_ef789.dll|modules\\harmonyrecomp_dll_ef789.dll|0x86100000\n"  // same slot
      "module dll/enemy/dll_gh000.dll|dll_gh000.dll|modules\\harmonyrecomp_dll_gh000.dll|0x86080000\n"  // not a slot
      "module dll/enemy/dll_fcaxe.dll|dll_fcaxe.dll|modules\\harmonyrecomp_dll_fcaxe.dll\n"   // official
      "module dll/enemy/dll_zz999.dll|dll_zz999.dll|modules\\harmonyrecomp_dll_zz999.dll\n"   // no library
      "module dll/enemy/dll_ij111.dll|dll_xx111.dll|modules\\harmonyrecomp_dll_ij111.dll\n"   // wrong pe
      "module data/player/dlltest12.dll|dlltest12.dll|modules\\harmonyrecomp_dlltest12.dll\n"
      "module dll/shot/dllshotpworm.dll|dllshotpworm.dll|MODULES\\harmonyrecomp_dllshotpworm.dll|0x89F00000\n"
      "module dll/shot/dllshotown.dll|dllshotown.dll|modules\\harmonyrecomp_dllshotown.dll\n"  // the exe's own
      "module a|b\n";
  Put(exe / "hodmods" / "modules.txt", body);
  list = hod::modules::Read(exe, {"rexkernel.dll", 0x1234, 0x5000}, registers, exists);
  CHECK(list.present && list.runtime_ok, "runtime matches");
  std::vector<std::string> got;
  for (auto& m : list.modules) got.push_back(m.guest);
  const std::vector<std::string> want = {"dll/enemy/dll_ab123.dll", "data/player/dlltest12.dll",
                                         "dll/shot/dllshotpworm.dll"};
  CHECK(got == want, "kept modules (%zu)", got.size());
  CHECK(Logged(list.log, "listed more than once (the same line): registered once"), "duplicate line logged");
  CHECK(Logged(list.log, "its clone slot 0x86100000 is another module's too"), "slot clash logged");
  CHECK(Logged(list.log, "modules: refused line (its clone slot): module dll/enemy/dll_gh000.dll"), "bad slot");
  CHECK(Logged(list.log, "modules: refused line: module dll/enemy/dll_fcaxe.dll"), "official refused");
  CHECK(Logged(list.log, "dll/enemy/dll_zz999.dll: host library missing"), "missing library");
  CHECK(Logged(list.log, "modules: refused line: module dll/enemy/dll_ij111.dll"), "wrong pe refused");
  CHECK(Logged(list.log, "the exe registers dll/shot/dllshotown.dll itself: its own is kept"), "exe's own kept");
  CHECK(Logged(list.log, "modules: bad line: module a|b"), "bad line");
  CHECK(Logged(list.log, "hodshotpool 64"), "marks logged");
  if (!list.modules.empty()) {
    const auto& m = list.modules[0];
    const std::string lib = U8(exe / "hodmods" / "modules" / "harmonyrecomp_dll_ab123");
    CHECK(m.lib == lib && m.pe == "dll_ab123.dll", "library path %s", m.lib.c_str());
  }
  if (list.modules.size() == 3) CHECK(list.modules[2].shot && list.modules[2].slot == 0x89F00000, "shot slot");

  list = hod::modules::Read(exe, {"rexkernel.dll", 0x1235, 0x5000}, registers, exists);
  CHECK(!list.runtime_ok && list.modules.empty() && Logged(list.log, "MISMATCH (rebuild the modules)") &&
            Logged(list.log, "none added (the list must name this build of rexkernel.dll)"),
        "runtime mismatch adds nothing");
  // A list made for the v0.8 SDK names rexruntime.dll: never a match on v0.14, even with the same stamp and size.
  Put(exe / "hodmods" / "modules.txt",
      "runtime rexruntime.dll 00001234 00005000\n"
      "module dll/enemy/dll_ab123.dll|dll_ab123.dll|modules\\harmonyrecomp_dll_ab123.dll\n");
  list = hod::modules::Read(exe, {"rexkernel.dll", 0x1234, 0x5000}, registers, exists);
  CHECK(!list.runtime_ok && list.modules.empty() && Logged(list.log, "MISMATCH (rebuild the modules)"),
        "a v0.8 list (rexruntime.dll) adds nothing");
  Put(exe / "hodmods" / "modules.txt", "module dll/enemy/dll_ab123.dll|dll_ab123.dll|modules\\harmonyrecomp_dll_ab123.dll\n");
  list = hod::modules::Read(exe, {"rexkernel.dll", 0x1234, 0x5000}, registers, exists);
  CHECK(list.modules.empty() && Logged(list.log, "none added"), "no runtime line adds nothing");

  // Off Windows: the SDK library's build id instead of the PE stamp, and lib<name>.so files
  {
    const hod::modules::Runtime so{"librexkernel.so", 0, 0, "id:00ff12ab"};
    const std::string lines =
        "module dll/enemy/dll_ab123.dll|dll_ab123.dll|modules/libharmonyrecomp_DLL_ab123.so|any\n"
        "module data/player/dllhsoma.dll|dllhsoma.dll|modules/libharmonyrecomp_dllhsoma.so|any\n"
        "module dll/shot/dllshotpworm.dll|dllshotpworm.dll|modules\\harmonyrecomp_dllshotpworm.dll|any\n";
    const auto there = [](const std::filesystem::path&) { return true; };
    const auto read = [&](const std::string& runtime, const hod::modules::Runtime& rt) {
      Put(exe / "hodmods" / "modules.txt", (runtime + "\n" + lines).c_str());
      return hod::modules::Read(exe, rt, registers, there);
    };
    list = read("runtime librexkernel.so id:00FF12ab", so);
    CHECK(list.runtime_ok && list.modules.size() == 2, "a build id matches (%zu)", list.modules.size());
    if (list.modules.size() == 2) {
      CHECK(list.modules[0].lib == U8(exe / "hodmods" / "modules" / "harmonyrecomp_DLL_ab123") ||
                list.modules[0].lib == U8(exe / "hodmods" / "modules/harmonyrecomp_DLL_ab123"),
            "the name the SDK adds lib and .so to: %s", list.modules[0].lib.c_str());
      CHECK(list.modules[1].player_owner == "tmpl:soma", "a player module's .so");
    }
    CHECK(Logged(list.log, "modules: refused line: module dll/shot/dllshotpworm.dll"), "a Windows library is refused there");
    CHECK(Logged(list.log, "built for librexkernel.so id:00FF12ab; running librexkernel.so id:00ff12ab: match"), "id logged");
    list = read("runtime librexkernel.so id:00ff12ac", so);
    CHECK(!list.runtime_ok && list.modules.empty() && Logged(list.log, "MISMATCH (rebuild the modules)"), "another build id");
    list = read("runtime librexkernel.so 00000000 00000000", so);
    CHECK(!list.runtime_ok && list.modules.empty(), "a PE stamp never matches a build id");
    list = read("runtime librexkernel.so id:", {"librexkernel.so"});
    CHECK(!list.runtime_ok && list.modules.empty(), "a library without a build id takes no modules");
    list = read("runtime librexkernel.dylib 0 0", {"librexkernel.dylib"});
    CHECK(!list.runtime_ok && list.modules.empty(), "nor for a line of zeros");
    list = read("runtime rexkernel.dll id:00ff12ab", {"rexkernel.dll", 0x1234, 0x5000});
    CHECK(!list.runtime_ok && list.modules.empty(), "a build id never matches a Windows library");
    list = read("runtime rexkernel.dll 1234 5000", {"rexkernel.dll", 0x1234, 0x5000});
    CHECK(list.runtime_ok && list.modules.size() == 1 && list.modules[0].shot, "and Windows refuses the .so lines");
  }

  // modules that run at any address ("any"): no slot, any number of them, beside modules at fixed slots
  {
    std::string many = "runtime rexkernel.dll 00001234 00005000\n"
                       "module dll/enemy/dll_cd456.dll|dll_cd456.dll|modules\\harmonyrecomp_dll_cd456.dll|0x86100000\n"
                       "module dll/enemy/dll_ef789.dll|dll_ef789.dll|modules\\harmonyrecomp_dll_ef789.dll|any\n"
                       "module dll/enemy/dll_gh000.dll|dll_gh000.dll|modules\\harmonyrecomp_dll_gh000.dll|any\n"
                       "module dll/enemy/dll_gh000.dll|dll_gh000.dll|modules\\harmonyrecomp_dll_gh000.dll|0x86200000\n"
                       "module dll/enemy/dll_ab123.dll|dll_ab123.dll|modules\\harmonyrecomp_dll_ab123.dll\n"
                       "module data/player/dlltest12.dll|dlltest12.dll|modules\\harmonyrecomp_dlltest12.dll|any\n";
    for (int i = 0; i < 300; ++i) {
      const std::string n = "dllshotmany" + std::to_string(i) + ".dll";
      Put(exe / "hodmods" / "modules" / ("harmonyrecomp_" + n), "x");
      many += "module dll/shot/" + n + "|" + n + "|modules\\harmonyrecomp_" + n + "|any\n";
    }
    Put(exe / "hodmods" / "modules.txt", many);
    list = hod::modules::Read(exe, {"rexkernel.dll", 0x1234, 0x5000}, registers, exists);
    CHECK(list.modules.size() == 303, "300 shots, a fixed enemy, an any enemy, an old line: %zu", list.modules.size());
    if (list.modules.size() == 303) {
      const auto& fixed = list.modules[0];
      const auto& any = list.modules[1];
      const auto& old = list.modules[2];
      const auto& shot = list.modules[302];
      CHECK(fixed.clone && !fixed.any && fixed.slot == 0x86100000, "fixed");
      CHECK(any.clone && any.any && !any.slot && any.guest == "dll/enemy/dll_ef789.dll", "any");
      CHECK(old.clone && !old.any && !old.slot, "a line without a slot");
      CHECK(shot.clone && shot.any && shot.shot && !shot.slot, "the last shot");
    }
    CHECK(Logged(list.log, "dll/enemy/dll_gh000.dll is offered by two different lines"), "any and a slot: two lines");
    CHECK(Logged(list.log, "modules: refused line (its clone slot): module data/player/dlltest12.dll"), "only for clones");
  }

  // player modules that run at any address: no slot; one image at a slot and at any address is two different lines
  {
    const char* const six[] = {"simon", "maria", "yoko", "julius", "soma", "richter"};
    std::string text = "runtime rexkernel.dll 00001234 00005000\n";
    for (const char* t : six) {
      const std::string n = std::string("dllh") + t + ".dll";
      Put(exe / "hodmods" / "modules" / ("harmonyrecomp_" + n), "x");
      text += "module data/player/" + n + "|" + n + "|modules\\harmonyrecomp_" + n + "|any\n";
    }
    for (const char* n : {"dllcABCDEF01.dll", "dllhfuma.dll"}) {
      Put(exe / "hodmods" / "modules" / (std::string("harmonyrecomp_") + n), "x");
    }
    text += "module data/player/dllcABCDEF01.dll|dllcABCDEF01.dll|modules\\harmonyrecomp_dllcABCDEF01.dll|any\n"
            "module data/player/dllhfuma.dll|dllhfuma.dll|modules\\harmonyrecomp_dllhfuma.dll|any\n"
            "module data/player/dllhfuma.dll|dllhfuma.dll|modules\\harmonyrecomp_dllhfuma.dll|0x89380000\n";
    Put(exe / "hodmods" / "modules.txt", text.c_str());
    list = hod::modules::Read(exe, {"rexkernel.dll", 0x1234, 0x5000}, registers, exists);
    CHECK(list.modules.size() == 7, "six template images and an own module at any address (%zu)", list.modules.size());
    for (const auto& m : list.modules) {
      CHECK(m.any && !m.player_slot && !m.slot && !m.clone && !m.player_owner.empty(), "any player module %s", m.guest.c_str());
    }
    CHECK(list.modules.size() == 7 && list.modules[0].player_owner == "tmpl:simon" &&
              list.modules[6].player_owner == "own:ABCDEF01", "owners without a slot");
    CHECK(Logged(list.log, "data/player/dllhfuma.dll is offered at two player slots: none registered"), "slot and any");
    CHECK(Logged(list.log, "hodplayermodule any"), "mark logged");
  }

  // player module images (OPENHOD_CHAR_MODULES.md F2): dllh<template> / dllc<TAG>, the player slot field required
  for (const char* lib : {"harmonyrecomp_dllhsimon.dll", "harmonyrecomp_dllhmaria.dll", "harmonyrecomp_dllc1A2B3C4D.dll",
                          "harmonyrecomp_dllhyoko.dll", "harmonyrecomp_dllhjulius.dll", "harmonyrecomp_dllhbob.dll",
                          "harmonyrecomp_dllhsoma.dll", "harmonyrecomp_dllc12345.dll"}) {
    Put(exe / "hodmods" / "modules" / lib, "x");
  }
  Put(exe / "hodmods" / "modules.txt",
      "runtime rexkernel.dll 00001234 00005000\n"
      "module data/player/dllhsimon.dll|dllhsimon.dll|modules\\harmonyrecomp_dllhsimon.dll|0x89380000\n"
      "module data/player/dllhmaria.dll|dllhmaria.dll|modules\\harmonyrecomp_dllhmaria.dll|0x89380000\n"  // one base
      "module data/player/dllc1A2B3C4D.dll|dllc1A2B3C4D.dll|modules\\harmonyrecomp_dllc1A2B3C4D.dll|0x836c0000\n"
      "module data/player/dllhyoko.dll|dllhyoko.dll|modules\\harmonyrecomp_dllhyoko.dll\n"  // no slot
      "module data/player/dllhjulius.dll|dllhjulius.dll|modules\\harmonyrecomp_dllhjulius.dll|0x86000000\n"  // clone slot
      "module data/player/dllhbob.dll|dllhbob.dll|modules\\harmonyrecomp_dllhbob.dll|0x89580000\n"  // no template
      "module data/player/dllhsoma.dll|dllhsoma.dll|modules\\harmonyrecomp_dllhsoma.dll|0x89580000\n"
      "module data/player/dllhsoma.dll|dllhsoma.dll|modules\\harmonyrecomp_dllhsoma.dll|0x89780000\n"  // two slots
      "module data/player/dllc12345.dll|dllc12345.dll|modules\\harmonyrecomp_dllc12345.dll|0x89780000\n"  // short tag
      "module data/player/dllhsimon.dll|dllhsimon.dll|modules\\harmonyrecomp_dllhsimon.dll|0x89380000\n");  // again
  list = hod::modules::Read(exe, {"rexkernel.dll", 0x1234, 0x5000}, registers, exists);
  got.clear();
  for (auto& m : list.modules) got.push_back(m.guest);
  const std::vector<std::string> want_p = {"data/player/dllhsimon.dll", "data/player/dllhmaria.dll",
                                           "data/player/dllc1A2B3C4D.dll"};
  CHECK(got == want_p, "kept player images (%zu)", got.size());
  if (got == want_p) {
    CHECK(list.modules[0].player_slot == 0x89380000 && list.modules[0].player_owner == "tmpl:simon" &&
              list.modules[0].slot == 0 && !list.modules[0].shot,
          "template image: player slot, owner, no clone slot");
    CHECK(list.modules[1].player_slot == 0x89380000, "two images may name one base");
    CHECK(list.modules[2].player_slot == 0x836C0000 && list.modules[2].player_owner == "own:1A2B3C4D" &&
              list.modules[2].pe == "dllc1A2B3C4D.dll",
          "own module: P0, owner by tag");
  }
  CHECK(Logged(list.log, "refused line (its player slot: \"any\" or one of the 11 player slot bases is required): module "
                         "data/player/dllhyoko.dll"),
        "no player slot refused");
  CHECK(Logged(list.log, "(its player slot: \"any\" or one of the 11 player slot bases is required): module data/player/dllhjulius"),
        "a clone slot is not a player slot");
  CHECK(Logged(list.log, "(not a player module name: dllh<one of the 12 templates> or dllc<8 hex digits>): module data/player/dllhbob.dll"), "unknown template refused");
  CHECK(Logged(list.log, "modules: data/player/dllhsoma.dll is offered at two player slots: none registered"),
        "one image at two slots refused");
  CHECK(Logged(list.log, "or dllc<8 hex digits>): module data/player/dllc12345.dll"), "short tag refused");
  CHECK(Logged(list.log, "data/player/dllhsimon.dll listed more than once (the same line): registered once"),
        "same player line twice");
  CHECK(Logged(list.log, "hodplayermodule dllh-dllc"), "player image mark logged");
}

// ---- files ----

static const hod::files::Node* Find(const hod::files::Node* n, const std::vector<std::string>& parts) {
  for (const auto& p : parts) {
    n = n ? n->Child(p) : nullptr;
  }
  return n;
}

static void TestFiles() {
  using namespace hod::files;
  const fs::path game = g_tmp / "files" / "game", mods = g_tmp / "files" / "mods", other = g_tmp / "files" / "other";
  Put(game / "data" / "Enemy" / "a.bin", "stock a");
  Put(game / "data" / "Enemy" / "b.bin", "stock b");
  Put(game / "data" / "text.bin", "stock text");
  Put(game / "default.xex", "xex");
  Put(mods / "r" / "a.bin", "mod a");
  Put(mods / "r" / "new.bin", "mod new");
  Put(mods / "r" / "deep.bin", "mod deep");
  Put(mods / "r" / "u.bin", "mod u");
  Put(mods / "r" / "c.bin", "mod c");
  Put(other / "evil.bin", "outside");
  const fs::path table = mods / "redirects.txt";

  auto tab = [&](const std::string& body) {
    Put(table, body);
    return ReadTable(table, game);
  };
  CHECK(!tab("hodredirect 1\n").on, "bad header refused");
  CHECK(tab("hodredirect 1\n").off_reason == "the first line is not \"hodredirects 1\"", "header reason");
  CHECK(tab("# nothing\n").off_reason == "the table is empty", "empty table");
  CHECK(tab("hodredirects 1\nroot game " + U8(game) + "\nroot game " + U8(game) + "\n").off_reason ==
            "a root line given twice",
        "root twice");
  CHECK(tab("hodredirects 1\nroot update " + U8(g_tmp / "nope") + "\n").off_reason == "a root folder does not exist",
        "missing root");
  // text that isn't UTF-8 (saved in the ANSI code page by an editor): refused as any wrong path; it ended the game at its start
  CHECK(tab("hodredirects 1\nroot game C:\\Spiele\\H\xF6" "D\n").off_reason ==
            "a root folder is not an absolute path without . or ..",
        "a root that isn't UTF-8");
  {
    const Table t = tab("hodredirects 1\ndata/text.bin\t" + U8(mods / "r") + "\\H\xF6" "D.bin\ndata/\xF6.bin\t" +
                        U8(mods / "r" / "new.bin") + "\ndata/text.bin\t" + U8(mods / "r" / "a.bin") + "\n");
    CHECK(t.on && t.skipped == 1 && t.rows.size() == 2, "a file that isn't UTF-8: only its line is left out");
    CHECK(BuildTree(t, game).replaced == 1, "the good line still counts");
    SetGameFiles(game, nullptr);
    CHECK(GameFile("data/\xF6.bin").empty() && !GameFile("data/text.bin").empty(), "a game path that isn't UTF-8: no file");
    // other letters than the disk's (on a disk that tells them apart: Linux, Android)
    fs::create_directories(game / "data" / "Opd");
    std::ofstream(game / "data" / "Opd" / "P_ARU.OPD") << "aru";
    CHECK(!GameFile("data/opd/p_aru.opd").empty() && !GameFile("DATA\\opd\\P_aru.opd").empty(), "GameFile: other letters, no mods");
    CHECK(GameFile("data/opd/p_ar.opd").empty() && GameFile("data/none/p_aru.opd").empty(), "GameFile: what isn't there, no mods");
  }
  for (const char* good : {"", "a", "H\xC3\xB6" "D", "\xED\x9F\xBF", "\xEE\x80\x80", "\xF0\x90\x80\x80", "\xF4\x8F\xBF\xBF"})
    CHECK(hod::platform::IsUtf8(good) && U8(hod::platform::Utf8Path(good)) == good, "UTF-8: %s", good);
  for (const char* bad : {"\x80", "\xC3", "a\xF6" "b", "\xC0\xAF", "\xC1\xBF", "\xE0\x9F\xBF", "\xED\xA0\x80", "\xF0\x8F\xBF\xBF",
                          "\xF4\x90\x80\x80", "\xF5\x80\x80\x80", "\xE2\x82", "\xFF"})
    CHECK(!hod::platform::IsUtf8(bad), "not UTF-8: %s", bad);
#ifdef _WIN32
  {  // a file name Windows allows and UTF-8 has no form for (half a surrogate pair)
    const fs::path odd = g_tmp / "files" / "odd";
    Put(odd / "a.bin", "a");
    Put(odd / fs::path(std::wstring(L"x\xD800.bin")), "x");
    Put(table, "hodredirects 1\n");
    CHECK(BuildTree(ReadTable(table, odd), odd).root->kids.size() >= 1, "such a file doesn't stop the tree");
  }
#endif
  {
    Put(table, "hodredirects 1\n");
    CHECK(ReadTable(table, fs::path()).off_reason == "no \"root game\" line, and the game data folder was not found",
          "no root game and no guess");
  }

  const std::string r = U8(mods / "r") + "\\";
  const std::string body =
      "\xEF\xBB\xBFhodredirects 1\r\n"
      "root game " + U8(game) + "\n"
      "base x\n"
      "data/enemy/A.BIN\t" + r + "a.bin\n"                 // replace (case-insensitive)
      "data\\enemy\\new.bin\t" + r + "new.bin\n"           // new file in a real folder
      "data/newdir/sub/deep.bin\t" + r + "deep.bin\n"      // two new folders
      "update:data/u.bin\t" + r + "u.bin\n"                // update: falls back to root game
      "content:dlc01/c.bin\t" + r + "c.bin\n"              // no root content line
      "data/enemy/a.bin\t" + r + "new.bin\n"               // listed twice
      "data/../x.bin\t" + r + "a.bin\n"                    // .. part
      "data/x.bin.\t" + r + "a.bin\n"                      // a part ending in '.'
      "/abs.bin\t" + r + "a.bin\n"                         // absolute
      "data/out.bin\t" + U8(other / "evil.bin") + "\n"     // outside the table's folder
      "data/gone.bin\t" + r + "gone.bin\n"                 // missing replacement
      "data/text.bin/inner.bin\t" + r + "a.bin\n"          // a part is a game file
      "data/enemy\t" + r + "a.bin\n"                       // the game has a folder there
      "data/newdir\t" + r + "a.bin\n"                      // the table has a new folder there
      "data/newdir/sub/deep.bin/more.bin\t" + r + "a.bin\n"  // a part is a new file of the table
      "plain line\n";
  Table t = tab(body);
  CHECK(t.on, "table on: %s", t.off_reason.c_str());
  CHECK(Logged(t.log, "base lines are not used"), "base line skipped");
  CHECK(Logged(t.log, "its root has no root line"), "content without root");
  CHECK(Logged(t.log, "the game path has a . or .. part"), "dot parts");
  CHECK(Logged(t.log, "the game path is empty, absolute or has a ':'"), "absolute");
  CHECK(Logged(t.log, "the replacement is not a file in the table's folder"), "outside");
  CHECK(Logged(t.log, "the replacement file is missing: stock kept"), "missing replacement");
  CHECK(Logged(t.log, "not a file line (no tab)"), "plain line");

  Tree tree = BuildTree(t, game);
  CHECK(tree.replaced == 1 && tree.added == 3 && tree.folders == 2, "counts %d replaced %d new %d folders",
        tree.replaced, tree.added, tree.folders);
  CHECK(Logged(tree.log, "a path listed twice: the first line kept"), "twice");
  CHECK(Logged(tree.log, "a part of its folder is a file in the game"), "game file part");
  CHECK(Logged(tree.log, "the game has a folder at that path"), "game folder");
  CHECK(Logged(tree.log, "the table has a new folder at that path"), "table folder");
  CHECK(Logged(tree.log, "a part of its folder is a new file of the table"), "table file part");
  const Node* root = tree.root.get();
  const Node* a = Find(root, {"data", "enemy", "a.bin"});
  CHECK(a && a->from_table && a->host == mods / "r" / "a.bin" && a->name == "a.bin", "a.bin replaced, stock name");
  const Node* b = Find(root, {"DATA", "ENEMY", "b.bin"});
  CHECK(b && !b->from_table && b->host == game / "data" / "Enemy" / "b.bin", "b.bin stock");
  const Node* enemy = Find(root, {"data", "enemy"});
  CHECK(enemy && !enemy->kids.empty() && enemy->kids.back()->name == "new.bin", "a new file lists after the stock ones");
  const Node* sub = Find(root, {"data", "newdir", "sub"});
  CHECK(sub && sub->dir && sub->from_table && sub->host == game / "data", "new folder (times of the nearest real one)");
  const Node* deep = Find(root, {"data", "newdir", "sub", "deep.bin"});
  CHECK(deep && deep->host == mods / "r" / "deep.bin", "deep.bin");
  const Node* u = Find(root, {"data", "u.bin"});
  CHECK(u && u->host == mods / "r" / "u.bin", "update: row lands in the game folder");
  CHECK(Find(root, {"default.xex"}) && Find(root, {"data", "text.bin"}), "stock files stay");

  // a device of another folder takes none of these rows
  fs::create_directories(g_tmp / "files" / "upd");
  Tree other_tree = BuildTree(t, g_tmp / "files" / "upd");
  CHECK(!other_tree.Changed(), "rows of another folder are left out");
  // a separate update root: its rows go to that device only
  Put(g_tmp / "files" / "upd" / "data" / "u.bin", "stock u");
  t = tab("hodredirects 1\nroot game " + U8(game) + "\nroot update " + U8(g_tmp / "files" / "upd") +
          "\nupdate:data/u.bin\t" + r + "u.bin\n");
  CHECK(t.on && !BuildTree(t, game).Changed(), "update row not in the game device");
  Tree ut = BuildTree(t, g_tmp / "files" / "upd");
  CHECK(ut.replaced == 1, "update row replaces in the update device");

  // content: rows (T-recomp-fork-content-files): each DLC package folder inside "root content" is its own device
  {
    const fs::path dlc = g_tmp / "files" / "user" / "58410A7A" / "00000002";
    Put(dlc / "PkgA" / "data" / "x.dat", "stock x");
    Put(dlc / "PkgA" / "data" / "keep.dat", "stock keep");
    Put(dlc / "PkgB" / "y.dat", "stock y");
    t = tab("hodredirects 1\nroot game " + U8(game) + "\nroot content " + U8(dlc) +
            "\ncontent:pkga/DATA/x.dat\t" + r + "a.bin\n"          // replace, any letter case
            "content:PKGA/data/sub/new.dat\t" + r + "new.bin\n"     // a new file in a new folder
            "content:pkgb/y.dat\t" + r + "deep.bin\n"               // another package
            "content:z.dat\t" + r + "u.bin\n"                       // the content root itself: no package
            "data/enemy/a.bin\t" + r + "a.bin\n");                  // a game row
    CHECK(t.on, "content table on: %s", t.off_reason.c_str());
    Tree pa = BuildTree(t, dlc / "PkgA", true);
    CHECK(pa.replaced == 1 && pa.added == 1 && pa.folders == 1, "package A: %d replaced %d new %d folders", pa.replaced,
          pa.added, pa.folders);
    const Node* x = Find(pa.root.get(), {"data", "X.DAT"});
    CHECK(x && x->from_table && x->host == mods / "r" / "a.bin" && x->name == "x.dat", "x.dat replaced, stock name");
    const Node* keep = Find(pa.root.get(), {"data", "keep.dat"});
    CHECK(keep && !keep->from_table, "keep.dat stock");
    const Node* nd = Find(pa.root.get(), {"data", "sub", "new.dat"});
    CHECK(nd && nd->host == mods / "r" / "new.bin", "new.dat in a new folder");
    Tree pb = BuildTree(t, dlc / "PkgB", true);
    CHECK(pb.replaced == 1 && pb.added == 0, "package B gets only its row");
    CHECK(!BuildTree(t, game, true).Changed(), "content mode takes no game row");
    CHECK(!BuildTree(t, dlc / "PkgA").Changed() && BuildTree(t, game).replaced == 1,
          "game mode takes no content row, still the game row");
    fs::create_directories(dlc / "PkgC");
    CHECK(!BuildTree(t, dlc / "PkgC", true).Changed(), "a package with no row");
  }

  CHECK(PathWithin(game / "Data" / "x", g_tmp / "files" / "GAME") && !PathWithin(g_tmp, game) &&
            !PathWithin(g_tmp / "files" / "gamex", game),
        "PathWithin");
  CHECK(SameName("Abc", "aBC") && !SameName("abc", "abd"), "SameName");
}

int main() {
  g_tmp = fs::temp_directory_path() / ("hodfork_f3_test_" + std::to_string(::_getpid()));
  std::error_code ec;
  fs::remove_all(g_tmp, ec);
  fs::create_directories(g_tmp);
  TestOptions();
  TestModules();
  TestFiles();
  fs::remove_all(g_tmp, ec);
  std::printf("%s: %d checks, %d failed\n", g_failures ? "FAIL" : "PASS", g_checks, g_failures);
  return g_failures ? 1 : 0;
}
