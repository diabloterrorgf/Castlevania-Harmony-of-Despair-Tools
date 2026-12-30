// OpenHoD: every character a content package holds (HoD Map Editor docs/research/OPENHOD_100_CHAR_MODS.md §5, row
// T-recomp-fork-mod-packages-unlimited).
//
// The character table's builder (sub_8245BFA8) makes at most ONE record per content package: it reads the package's
// first data/player/*.def and stops at the first data/player/*.dll whose path contains a def entry's module name
// (+0x68, 16 bytes; a case-sensitive search). A shared mod package holds 100 and more characters, so the builder's
// copy-port (src/hod/ports/char_table.cpp) asks BuildPackage at each package:
//   - an official package, or one with a single .def file: the game's own code, unchanged (one record);
//   - any other with .def files: every .def in listing order, every entry in it, one record for each entry that has an
//     image. Several entries may share one image (a template image);
//   - an entry's image (Pick): the file whose stem is exactly "dll" + the module name; with none, the game's own rule
//     (the first .dll whose path contains the name);
//   - a single .def file with several entries still gives one record (a mod character's identity is its def file), and a
//     log line says so;
//   - an entry with no image, or whose image this build can't run (LeftOut), is skipped alone, with a log line.
//
// The DLC check (src/dlc.cpp) turned a whole package off for one .dll with no host library. Judge keeps that rule
// except where leaving one image out is safe: a non-official package whose uncovered .dll files are all player module
// images (data/player/<name>.dll), with at least one covered one. Those are only ever loaded through a character's
// record, which the builder then doesn't make. Any other module (an enemy's, a shot's) is loaded by the game's own
// package scan, so it still turns the package off; an official package always keeps the old rule.
//
// No SDK headers: unit-tested natively (src/hod/tests/test_char_table.cpp).
#pragma once

#include <cstdint>
#include <string>
#include <vector>

namespace hod::chars::pack {

// Where the log lines go (nullptr: nowhere). A line is written once per run (the table is built at every title visit).
void SetLog(void (*fn)(const std::string&));
void LogOnce(const std::string& line);

// ---- the DLC check ----
struct CodeFile {
  std::string path;  // in the package, with '/'
  bool covered;      // this build has its host library
};
struct Verdict {
  bool enabled = true;
  std::string missing;                // not enabled: the first uncovered module
  std::vector<std::string> left_out;  // enabled: the uncovered player images (paths in the package)
};
// package: its number (000info\packageNN.dat), 0 when it has none.
Verdict Judge(uint32_t package, const std::vector<CodeFile>& files);

// The images Judge left out, by package number and path in the package (any case, any drive before it). Set before the game
// starts, cleared at each title launch.
void ClearLeftOut();
void AddLeftOut(uint32_t package, const std::string& path);
bool LeftOut(uint32_t package, const std::string& path);
bool AnyLeftOut(uint32_t package);

// How many entries a package's def file holds (its path in the package; 0: can't be read), for the log line about a
// single .def with several. nullptr: not asked.
void SetDefCount(uint32_t (*fn)(uint32_t package, const std::string& path));
uint32_t DefCount(uint32_t package, const std::string& path);

// ---- the table ----
// The image of a module name among a package's player .dll paths (listing order): its position, or -1. *exact: its
// stem is "dll" + the name.
int Pick(const std::vector<std::string>& dlls, const std::string& module, bool* exact);

}  // namespace hod::chars::pack
