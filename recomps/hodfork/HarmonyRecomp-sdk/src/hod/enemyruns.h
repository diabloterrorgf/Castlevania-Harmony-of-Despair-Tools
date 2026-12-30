// OpenHoD: which module a custom enemy's record runs, whatever the record is called (HoD Map Editor
// T-tools-nolimit-enemy-names).
//
// The game loads a DLC-style enemy's module by its EnemyParam record's name: <drive>:\dll\enemy\<record name>.dll. Two
// records can't share a name, so every copy of one module had to spell the module's name in other upper and lower case
// letters (the module is found ignoring case): a name with n letters gave 2^n - 1 copies over all packages.
//
// Now the record's name can be anything: hodmods\baseclones.txt says what it runs, "runs <record name> <module name>",
// and the package holds dll\enemy\<module name>.dll once. While the game loads a module whose path names a listed record,
// the path holds the module's name in its place (modules_game.cpp's hooks on the two load functions); the old text is back
// after the call. A module's name is never longer than the record's, so it always fits. Names without a line run the
// module of their own name, as ever.
//
// An enemy no openhod_ids.json gives a UUID has one made from its record's name (ids/registry.h). Saves and other PCs know
// it by that, so a line can end with the name to make it from: "runs <record name> <module name> <known name>".
#pragma once

#include <cstdint>
#include <string>
#include <unordered_map>
#include <vector>

namespace hod::enemyruns {

// The runs lines of baseclones.txt's text (read at each stage enter with the clone settings, clones_game.cpp): an
// "engine <n>" line must come before them, as for every other line; a bad line is refused and logged, never used.
// Returns the lines for the log.
std::vector<std::string> SetText(const std::string& text);
size_t Count();

// {record name: known name} of the runs lines of baseclones.txt's text that say one. Pure (ids_game.cpp reads the file
// before the first stage).
std::unordered_map<std::string, std::string> KnownNames(const std::string& text);

// The module (its file name without .dll) the record `name` runs; `name` itself without a line. Any thread.
std::string ModuleOf(const std::string& name);

// The path to load in place of `path` ("DLC20:\dll\enemy\DLL_ABCDEFGHJKM.dll"): the same with the module's name; empty
// when nothing changes.
std::string PathOf(const std::string& path);

// A module load (the game's sub_826565F0 / sub_826565A8, r3 the path in the guest's memory) of a listed record: the
// module's path is there until this goes away. Nothing when the path names no listed record.
class PathSwap {
 public:
  PathSwap(uint8_t* base, uint32_t path);
  ~PathSwap();
  PathSwap(const PathSwap&) = delete;
  PathSwap& operator=(const PathSwap&) = delete;

 private:
  char* at_ = nullptr;
  std::string old_;
};

}  // namespace hod::enemyruns
