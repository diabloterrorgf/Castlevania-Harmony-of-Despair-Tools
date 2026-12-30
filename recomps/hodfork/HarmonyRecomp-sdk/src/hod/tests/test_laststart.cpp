// OpenHoD started without HoD Tools: the record of the last start (src/hod/laststart.h), on made-up folders under TEMP.
// "test_laststart RECORD SAVE_ROOT GAME_ROOT" looks at a record HoD Tools wrote (tools/modloader/test_laststart.py).
#define _CRT_SECURE_NO_WARNINGS  // (getenv: what the C library's readers see)
#include <chrono>
#include <cstdio>
#include <fstream>
#include <string>

#include "../api/json.h"
#include "../laststart.h"
#include "../platform/platform.h"
#include "../ports/sha256.h"

namespace fs = std::filesystem;
namespace ls = hod::laststart;
using hod::api::json::Value;

static int g_failures = 0, g_checks = 0;
#define CHECK(cond, what)                                                                  \
  do {                                                                                     \
    ++g_checks;                                                                            \
    if (!(cond)) {                                                                         \
      ++g_failures;                                                                        \
      std::printf("FAIL %s (line %d) %s\n", std::string(what).c_str(), __LINE__, g_why.c_str()); \
    }                                                                                      \
  } while (0)
static std::string g_why;

static void Write(const fs::path& p, const std::string& text) {
  fs::create_directories(p.parent_path());
  std::ofstream(p, std::ios::binary) << text;
}
static std::string U8(const fs::path& p) { return hod::platform::PathUtf8(p); }
static std::string Sha(const std::string& s) {
  return hod::saverecord::Sha256Hex(reinterpret_cast<const uint8_t*>(s.data()), s.size());
}

struct World {
  fs::path root, save, game, features, content;
  Value doc;

  Value Mark(const fs::path& p) {
    Value v = Value::Object();
    v.Set("path", U8(p)).Set("size", static_cast<int64_t>(fs::file_size(p)));
#if defined(_WIN32)
    v.Set("time", std::to_string(fs::last_write_time(p).time_since_epoch().count()));
#else
    struct stat st {};
    stat(p.c_str(), &st);
    v.Set("time", std::to_string(static_cast<int64_t>(st.st_mtim.tv_sec) * 1000000000ll + st.st_mtim.tv_nsec));
#endif
    return v;
  }

  World() {
    root = hod::platform::Utf8Path(fs::temp_directory_path().string() + "/hod last start \xC3\xB6 " + std::to_string(hod::platform::ProcessId()));
    root.make_preferred();
    fs::remove_all(root);
    save = root / "saves", game = root / "assets", features = root / "features", content = root / "packages";
    fs::create_directories(save);
    fs::create_directories(game);
    Write(root / "game.exe", "exe");
    Write(root / "hodmods" / "identity.txt", "one");
    Write(features / "a.txt", "a");
    Write(features / "b" / "c.txt", "cc");
    Write(features / "last_start.id", "abc\n");
    Write(content / "HoDMod_12" / "x.dat", "xx");
    // (the same three lines as in tools/modloader/test_laststart.py: both sides hash a tree alike)
    const std::string by_content = "a.txt|1|" + Sha("a") + "\n" + "b/c.txt|2|" + Sha("cc") + "\n";
    Value env = Value::Object();
    env.Set("HOD_FEATURES", "x,y").Set("HOD_FEATURE_DATA", U8(features));
    Value texts = Value::Array(), files = Value::Array(), trees = Value::Array(), absent = Value::Array(), skip = Value::Array();
    texts.Push(Value::Object().Set("path", U8(root / "hodmods" / "identity.txt")).Set("sha256", Sha("one")));
    texts.Push(Value::Object().Set("path", U8(root / "hodmods" / "items.json")).Set("sha256", ""));
    files.Push(Mark(root / "game.exe"));
    files.Push(Value::Object().Set("path", U8(root / "none.dll")).Set("size", -1).Set("time", "0"));
    skip.Push("last_start.id");
    trees.Push(Value::Object().Set("path", U8(features)).Set("content", true).Set("skip", skip).Set("count", 2).Set("sha256", Sha(by_content)));
    const Value pack = Mark(content / "HoDMod_12" / "x.dat");
    trees.Push(Value::Object().Set("path", U8(content)).Set("content", false).Set("skip", Value::Array()).Set("count", 1)
                   .Set("sha256", Sha("HoDMod_12/x.dat|2|" + pack.Find("time")->as_string() + "\n")));
    trees.Push(Value::Object().Set("path", U8(root / "hodmods" / "modules")).Set("content", false).Set("skip", Value::Array())
                   .Set("count", 0).Set("sha256", Sha("")));
    absent.Push(U8(root / "play_pending.json"));
    doc = Value::Object();
    doc.Set("format", 1).Set("id", "abc").Set("mods", 1).Set("env", env).Set("save_root", U8(save)).Set("game_root", U8(game))
        .Set("id_file", U8(features / "last_start.id")).Set("absent", absent).Set("texts", texts).Set("files", files)
        .Set("trees", trees);
  }
  ~World() { fs::remove_all(root); }

  fs::path File() const { return root / "hodmods" / ls::kFile; }
  ls::Found Read(const Value& v, ls::Record* r) {
    Write(File(), hod::api::json::Dump(v));
    return ls::Read(File(), root, r, &g_why);
  }
  bool Fits() {
    ls::Record r;
    return Read(doc, &r) == ls::Found::kRecord && ls::Check(r, root, save, game, &g_why);
  }
};

static void TestRecord() {
  World w;
  ls::Record r;
  CHECK(ls::Read(w.root / "none.json", w.root, &r, &g_why) == ls::Found::kNone, "no file: no record");
  CHECK(w.Fits(), "nothing changed: taken");
  CHECK(ls::Read(w.File(), w.save, &r, &g_why) == ls::Found::kForeign, "a copied game folder: not its own");
  fs::rename(w.root / "game.exe", w.root / "game2.exe");
  CHECK(ls::Read(w.File(), w.save, &r, &g_why) == ls::Found::kRecord && !ls::Check(r, w.save, w.save, w.game, &g_why),
        "a moved game folder: changed");
  fs::rename(w.root / "game2.exe", w.root / "game.exe");
  CHECK(w.Read(w.doc, &r) == ls::Found::kRecord && r.env.size() == 2 && r.env[0].second == "x,y", "its variables");
  Value changed = Value::Object();
  changed.Set("format", 1).Set("changed", true);
  CHECK(w.Read(changed, &r) == ls::Found::kChanged && r.mods == 1, "a start began since");
  CHECK(w.Read(changed.Set("mods", 0), &r) == ls::Found::kChanged && r.mods == 0, "after one with no mods");
  CHECK(w.Read(Value(w.doc).Set("format", 2), &r) == ls::Found::kChanged, "another format");
  Write(w.File(), "{\"format\": 1, ");
  CHECK(ls::Read(w.File(), w.root, &r, &g_why) == ls::Found::kChanged, "cut off");
  Write(w.File(), "");
  CHECK(ls::Read(w.File(), w.root, &r, &g_why) == ls::Found::kChanged, "empty");
  for (const std::string& key : w.doc.keys()) {
    if (key == "game_root") continue;  // (may be missing)
    CHECK(w.Read(Value(w.doc).Set(key, Value()), &r) == ls::Found::kChanged, "without " + key);
  }
  const auto env = [&](const char* name, const Value& value) {
    Value e = *w.doc.Find("env");
    return w.Read(Value(w.doc).Set("env", e.Set(name, value)), &r);
  };
  CHECK(env("PATH", "C:\\x") == ls::Found::kChanged, "a variable that is none of the mods'");
  CHECK(env("HOD_LAUNCHER", "1") == ls::Found::kChanged, "nor the launcher's");
  CHECK(env("HOD_REDIRECTS", "built/redirects.txt") == ls::Found::kChanged, "a path that is not whole");
  CHECK(env("HOD_FEATURES", 5) == ls::Found::kChanged, "a value that is no text");
#if defined(_WIN32)
  CHECK(env("HOD_WASM_AOT_DIR", "\\\\server\\share") == ls::Found::kChanged, "a folder on another PC");
  CHECK(env("HOD_WASM_AOT_DIR", "\\\\?\\UNC\\server\\share") == ls::Found::kChanged, "however it is written");
#endif
}

static void TestChanges() {
  const auto differs = [](const char* what, void (*change)(World&)) {
    World w;
    CHECK(w.Fits(), std::string(what) + ": taken before");
    change(w);
    CHECK(!w.Fits() && !g_why.empty(), what);
  };
  differs("another start's id", [](World& w) { Write(w.features / "last_start.id", "abd\n"); });
  differs("no id", [](World& w) { fs::remove(w.features / "last_start.id"); });
  differs("saves elsewhere", [](World& w) { w.save = w.root / "other"; fs::create_directories(w.save); });
  differs("game data elsewhere", [](World& w) { w.game = w.root / "other"; fs::create_directories(w.game); });
  differs("the editor's Play has not ended", [](World& w) { Write(w.root / "play_pending.json", "{}"); });
  differs("a new exe of the same size", [](World& w) {
    const auto at = fs::last_write_time(w.root / "game.exe");
    Write(w.root / "game.exe", "exf");
    fs::last_write_time(w.root / "game.exe", at + std::chrono::seconds(3));
  });
  differs("no exe", [](World& w) { fs::remove(w.root / "game.exe"); });
  differs("a library that was not there", [](World& w) { Write(w.root / "none.dll", ""); });
  differs("identity.txt, same size and time", [](World& w) {
    const fs::path p = w.root / "hodmods" / "identity.txt";
    const auto at = fs::last_write_time(p);
    Write(p, "two");
    fs::last_write_time(p, at);
  });
  differs("no identity.txt", [](World& w) { fs::remove(w.root / "hodmods" / "identity.txt"); });
  differs("an items.json", [](World& w) { Write(w.root / "hodmods" / "items.json", ""); });
  differs("a script of zeros", [](World& w) {
    const auto at = fs::last_write_time(w.features / "b" / "c.txt");
    Write(w.features / "b" / "c.txt", std::string(2, '\0'));
    fs::last_write_time(w.features / "b" / "c.txt", at);
  });
  differs("a new package", [](World& w) { Write(w.content / "HoDMod_13" / "x.dat", "xx"); });
  differs("a package gone", [](World& w) { fs::remove_all(w.content / "HoDMod_12"); });
  differs("a package renamed", [](World& w) { fs::rename(w.content / "HoDMod_12", w.content / "HoDMod_13"); });
  differs("a module", [](World& w) { Write(w.root / "hodmods" / "modules" / "m.dll", "m"); });
  World w;
  Write(w.features / "last_start.id", "abc\r\n");
  Write(w.root / "hodmods" / "active_mods.txt", "x");
  fs::last_write_time(w.features / "a.txt", fs::last_write_time(w.features / "a.txt") + std::chrono::hours(1));
  CHECK(w.Fits(), "what doesn't count");
  w.save /= ".";
  CHECK(w.Fits(), "the same folder written otherwise");
}

static void TestOldSave() {
  World w;
  const auto file = [&](const char* profile) { return w.save / profile / "58410A7A" / "00000001" / "dchd_savedata" / "savedata.dat"; };
  const auto mods = [](const uint8_t* p) { return p[100] != 0; };
  std::string plain(15104, '\0'), held = plain;
  held[100] = 1;
  CHECK(ls::OldSave(w.save, mods).empty(), "no saves");
  Write(file("B13E000000000001"), plain);
  Write(file("backup"), held);
  Write(file("B13E000000000002"), held + "OHSV");
  Write(file("B13E000000000003"), held.substr(1));
  CHECK(ls::OldSave(w.save, mods).empty(), "a plain one, no profile, OpenHoD's own, a damaged one");
  Write(file("b13e00000000000a"), held);
  CHECK(ls::OldSave(w.save, mods) == file("b13e00000000000a"), "one with something of mods");
  CHECK(ls::OldSave(w.root / "none", mods).empty(), "no folder");
}

static void TestVars() {
  const std::string text = "C:\\Spiele\\\xC3\xB6\xE3\x81\x82";
  ls::SetVar("HOD_FEATURE_DATA", text);
  ls::SetVar(ls::kOptOut, "1");
  CHECK(hod::platform::Env("HOD_FEATURE_DATA") == text, "a variable the system's readers see");
  CHECK(std::getenv("HOD_FEATURE_DATA") != nullptr, "and the C library's");
  bool clean = false;
  ls::WithoutVars([&] { clean = hod::platform::Env("HOD_FEATURE_DATA").empty() && hod::platform::Env(ls::kOptOut).empty(); });
  CHECK(clean, "HoD Tools gets none of them");
  CHECK(hod::platform::Env("HOD_FEATURE_DATA") == text && hod::platform::Env(ls::kOptOut) == "1", "the game keeps them");
  ls::SetVar("HOD_FEATURE_DATA", "");
  CHECK(hod::platform::Env("HOD_FEATURE_DATA").empty() && std::getenv("HOD_FEATURE_DATA") == nullptr, "taken away");
}

#if defined(_WIN32)
int wmain(int argc, wchar_t** argv) {  // (main's arguments are in the ANSI code page)
#else
int main(int argc, char** argv) {
#endif
  if (argc == 4) {
    const fs::path file = argv[1], save = argv[2], game = argv[3];
    ls::Record r;
    const bool ok = ls::Read(file, file.parent_path().parent_path(), &r, &g_why) == ls::Found::kRecord &&
                    ls::Check(r, file.parent_path().parent_path(), save, game, &g_why);
    std::printf("%s\n", ok ? "fits" : ("no: " + g_why).c_str());
    return ok ? 0 : 1;
  }
  TestRecord();
  TestChanges();
  TestOldSave();
  TestVars();
  std::printf("%d checks, %d failed\n", g_checks, g_failures);
  return g_failures ? 1 : 0;
}
