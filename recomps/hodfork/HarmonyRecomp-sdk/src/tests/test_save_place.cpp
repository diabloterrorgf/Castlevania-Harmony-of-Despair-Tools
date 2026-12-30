// harmonyrecomp: offline test of where the saves go (save_place.h).
// Build and run: src\tests\run_tests.cmd (no game files, no SDK needed). Arguments: the cases, a work folder.
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <sstream>
#include <string>

#include "../names.h"
#include "../save_place.h"

using namespace harmony::saveplace;
namespace fs = std::filesystem;

static int g_failures = 0;

#define CHECK(cond, what)                                                                  \
  do {                                                                                     \
    if (!(cond)) {                                                                         \
      std::printf("FAIL %s:%d: %s (%s)\n", __FILE__, __LINE__, #cond, std::string(what).c_str()); \
      ++g_failures;                                                                        \
    }                                                                                      \
  } while (0)

static void WriteAll(const fs::path& p, const std::string& text) {
  fs::create_directories(p.parent_path());
  std::ofstream(p, std::ios::binary | std::ios::trunc) << text;
}

static size_t Count(const fs::path& root) {
  size_t n = 0;
  if (fs::is_directory(root)) {
    for ([[maybe_unused]] const auto& e : fs::recursive_directory_iterator(root)) ++n;
  }
  return n;
}

static void Put(const fs::path& root, const std::string& what) {
  const auto save = root / "B13EBABEBABEBABE" / "58410A7A" / "00000001" / "dchd_savedata" / "savedata.dat";
  if (what == "own") WriteAll(save, std::string(15104, 'x') + "OHSV" + std::string(8, '\0'));
  else if (what == "old") WriteAll(save, std::string(15104, 'x'));
  else if (what == "dlc") WriteAll(root / "0000000000000000" / "58410A7A" / "00000002" / "pack" / "a.bin", "a");
  else if (what == "junk") WriteAll(root / "a.txt", "a");
  else if (what == "note") PutNote(root, root.parent_path().parent_path() / "gone" / "user");
  else if (what == "othernote") {
    const auto other = root.parent_path().parent_path() / "other";
    fs::create_directories(other);
    PutNote(root, other / "user");
  }
  else if (what == "lockednote") {
    const auto locked = root.parent_path().parent_path() / "locked";
    WriteAll(locked / "user", "a file: nothing can be written there");
    PutNote(root, locked / "user");
  }
  else if (what == "empty") fs::create_directories(root);
  else if (what == "file") WriteAll(root, "a");
  else CHECK(false, "unknown thing " + what);
}

static std::string Trim(const std::string& s) {
  const auto a = s.find_first_not_of(" \t\r"), b = s.find_last_not_of(" \t\r");
  return a == std::string::npos ? "" : s.substr(a, b - a + 1);
}

static const char* Name(Why why) {
  switch (why) {
    case Why::kNamed: return "named";
    case Why::kBeside: return "beside";
    case Why::kKept: return "kept";
    case Why::kNotWritable: return "notwritable";
  }
  return "?";
}

static void TestCases(const fs::path& file, const fs::path& work) {
  std::ifstream in(file);
  std::string line;
  int n = 0;
  while (std::getline(in, line)) {
    if (Trim(line).empty() || line[0] == '#') continue;
    std::string part[4];
    std::istringstream cut(line);
    for (auto& p : part) {
      std::getline(cut, p, '|');
      p = Trim(p);
    }
    const fs::path top = work / ("case" + std::to_string(++n)), exe = top / "game", docs = top / "docs" / harmony::names::kSaves,
                   olddocs = top / "docs" / harmony::names::kOldApp, middocs = top / "docs" / harmony::names::kApp;
    fs::create_directories(exe);
    Ask ask{.named = part[0] == "-" ? "" : part[0], .fallback = "install", .exe_dir = exe, .documents = docs};
    std::istringstream things(part[1]);
    bool has_docs = true;
    for (std::string t; things >> t;) {
      if (t == "ran") ask.ran_before = true;
      else if (t == "nodocs") has_docs = false;
      else if (t.starts_with("user:")) Put(exe / "user", t.substr(5));
      else if (t.starts_with("docs:")) Put(docs, t.substr(5));
      else if (t.starts_with("olddocs:")) Put(olddocs, t.substr(8));
      else if (t.starts_with("middocs:")) Put(middocs, t.substr(8));
      else CHECK(false, "unknown thing " + t);
    }
    ask.documents = has_docs ? harmony::names::SaveFolderIn(top / "docs") : fs::path();
    const size_t before = Count(top);
    const Place got = Choose(ask);
    CHECK(got.root == (part[2] == "docs" ? docs : part[2] == "olddocs" ? olddocs : part[2] == "middocs" ? middocs : exe / part[2]), line + " -> " + got.root.string());
    CHECK(part[3] == Name(got.why), line + " -> " + Name(got.why));
    CHECK(got.why != Why::kNotWritable || got.wanted == exe / "user", line);
    CHECK(Count(top) == before, "something was left behind: " + line);
  }
  CHECK(n >= 20, "cases read");
  std::printf("%d cases\n", n);
}

static void TestPaths(const fs::path& work) {
  const fs::path exe = work / "p" / "game", docs = work / "p" / "docs";
  fs::create_directories(exe);
  const fs::path other = work / "p" / "other";
  CHECK(Resolve(other.string(), exe, docs, exe / "user") == other, "a full path");
#ifdef _WIN32
  for (const char* half : {"\\saves", "/saves", "D:saves", "D:"}) {
    CHECK(Resolve(half, exe, docs, exe / "user").empty(), half);
    const Place p = Choose({.named = half, .fallback = "install", .exe_dir = exe, .documents = docs});
    CHECK(p.refused && p.root == exe / "user", half);
  }
  CHECK(!Writable("Q:\\no\\such\\drive") || fs::exists("Q:\\"), "a drive that is not there");
#endif
  // The phone's default asks for nothing beside the game.
  const Place phone = Choose({.fallback = "documents", .exe_dir = exe, .documents = docs});
  CHECK(phone.root == docs && phone.why == Why::kBeside, "the default documents");
  CHECK(Writable(exe / "not" / "there" / "yet") && !fs::exists(exe / "not"), "makes no folder");
  // A folder name outside the ANSI code page.
  const fs::path wide = work / fs::path(u8"\u30BB\u30FC\u30D6 \u00FC\u0436");
  fs::create_directories(wide);
  CHECK(Choose({.fallback = "install", .exe_dir = wide, .documents = docs}).root == wide / "user", "other letters");
  CHECK(!HasNote(docs), "no note yet");
  PutNote(docs, wide);
  CHECK(HasNote(docs), "the note");
  CHECK(NoteIsOver(docs, wide) && !NoteIsOver(docs, exe / "user"), "its own note, not another copy's");
  DropNote(docs);
  CHECK(!HasNote(docs), "the note is gone");
}

int main(int argc, char** argv) {
  if (argc < 3) return std::printf("usage: test_save_place CASES WORK\n"), 2;
  const fs::path work = fs::absolute(argv[2]);
  std::error_code ec;
  fs::remove_all(work, ec);
  TestCases(argv[1], work);
  TestPaths(work);
  fs::remove_all(work, ec);
  if (g_failures) return std::printf("%d check(s) failed\n", g_failures), 1;
  std::printf("where the saves go: all checks passed\n");
  return 0;
}
