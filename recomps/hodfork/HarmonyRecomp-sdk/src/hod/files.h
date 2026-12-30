// OpenHoD: the mod file layer (RECOMP_FORK_PLAN.md §3 A; phase F3).
//
// The Mod Loader's redirect table (HOD_REDIRECTS: the absolute path of a "hodredirects 1" file, the same table the HoD
// proxy reads, tools/hodproxy/redirects.h) is served by a read-only file-system device in front of the game's own:
//   - a replaced file reads as the mod's file (its size and times in listings);
//   - a new file, and the new folders it needs, appear in their folder's listing after the game's own entries;
//   - nothing can be written, created, deleted or renamed through the overlay (the device is read-only, so the
//     runtime refuses it as for the stock game folder, which is read-only too unless allow_game_relative_writes);
//   - the install is never written to.
// The device is mounted only when the table has at least one row this build can serve; with no table the game's own
// devices are untouched (§5.1).
//
// This header is the part with no SDK state (the unit test runs it): reading the table, and the merged folder tree
// of one device root. files_vfs.cpp turns that tree into the runtime's entries and mounts it.
#pragma once

#include <cstdint>
#include <filesystem>
#include <memory>
#include <string>
#include <vector>

namespace hod::files {

inline constexpr size_t kMaxTableBytes = 64u << 20;  // as the proxy
inline constexpr size_t kMaxRows = 200000;           // as the proxy
inline constexpr int kMaxSkipLog = 20;               // skipped lines logged (the rest are counted)

enum class Root { kGame, kUpdate, kContent };

struct Row {
  int line = 0;
  Root root = Root::kGame;
  std::vector<std::string> parts;      // the game path's parts as written (UTF-8), the last is the file's name
  std::filesystem::path replacement;   // the mod's file (absolute, inside the table's folder)
  std::string text;                    // the line, for the log
};

struct Table {
  bool on = false;
  std::string off_reason;              // when !on: why (the proxy's wording)
  std::filesystem::path root_game, root_update, root_content;
  std::vector<Row> rows;               // rows that passed the line checks (the tree checks come later)
  int skipped = 0;
  std::vector<std::string> log;        // "line N skipped (why): text", the first kMaxSkipLog only
};

// Reads a table. guessed_game_root is used when the table has no "root game" line (the runtime's game data folder).
Table ReadTable(const std::filesystem::path& table_path, const std::filesystem::path& guessed_game_root);

// The table root a row is relative to ("update:" falls back to "root game", as in HarmonyRecomp v0.6.0, whose update: is the game folder).
const std::filesystem::path& RootOf(const Table& t, Root r);

// One folder or file of the merged tree.
struct Node {
  std::string name;                    // UTF-8, as listed (the game's spelling; a new entry's as the table writes it)
  bool dir = false;
  bool from_table = false;             // a replaced or new file, or a new folder
  std::filesystem::path host;          // a file: the file read; a folder: its real folder, or for a new folder the
                                       // nearest real one (its times)
  std::vector<std::unique_ptr<Node>> kids;  // a folder's entries: the game's first, in disk order, then the new ones

  Node* Child(const std::string& n) const;  // by name, case-insensitive
};

struct Tree {
  std::unique_ptr<Node> root;
  int replaced = 0, added = 0, folders = 0, skipped = 0;
  std::vector<std::string> log;        // rows refused by the tree checks ("line N skipped (why): text")
  bool Changed() const { return replaced + added > 0; }
};

// The merged tree of the device whose host folder is device_root: the game's files on disk, with every row of the
// table whose file lies under device_root applied (a row of another root, or outside this device, is left out).
// Rows are applied in table order; a path listed twice keeps the first line.
// content: the device is one DLC content package (its folder lies inside the table's "root content"), and only the
// table's content: rows are applied, those whose file (root content + the row's path) lies below device_root; else
// content: rows are left out.
Tree BuildTree(const Table& t, const std::filesystem::path& device_root, bool content = false);

// The game data folder's files as the game opens them, for OpenHoD's own code that reads one on the host (a script mod's
// art check). SetGameFiles: the title's game folder, and the merged tree served in front of it (null: no mod file is
// served). Called at each title launch, before anything asks; any thread may ask.
void SetGameFiles(const std::filesystem::path& game_root, std::unique_ptr<Node> tree);
// The host file of a game data path ("data/opd/x.opd", / or \, any case): the mod's file where the table replaces or
// adds one, else the game's own. Empty: no such file, or not a plain path inside the game folder.
std::filesystem::path GameFile(const std::string& rel);

// Whether a lies in (or is) folder b: both made absolute and lexically normal, compared case-insensitively.
bool PathWithin(const std::filesystem::path& a, const std::filesystem::path& b);

// Case-insensitive name compare (Windows' ordinal rule, as the runtime's own lookups).
bool SameName(const std::string& a, const std::string& b);

}  // namespace hod::files
