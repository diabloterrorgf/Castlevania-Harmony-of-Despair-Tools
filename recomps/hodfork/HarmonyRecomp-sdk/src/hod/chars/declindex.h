// OpenHoD: a character record's def file -> the declaration it belongs to. An index by the def's file name, so that a
// build of the character table (every title visit) looks at one or a few declarations a record, not at all of them.
// No SDK headers (tests/test_char_table.cpp).
#pragma once

#include <cctype>
#include <cstddef>
#include <cstdint>
#include <string>
#include <unordered_map>
#include <utility>
#include <vector>

#include "../ids/uuid.h"

namespace hod::chars {

class DeclIndex {
 public:
  enum class Found { kNone, kOne, kSeveral };

  void Clear() { by_file_.clear(); }

  // key: the def path as declared; folder: the declaring package's content folder; package: its number (0: not known).
  void Add(const std::string& key, const std::string& folder, const ids::Uuid& uuid, uint32_t package = 0) {
    std::string tail = Norm(key);
    tail.erase(0, tail.find_first_not_of('/'));
    if (tail.empty()) return;
    std::string file = FileOf(tail);
    by_file_[std::move(file)].push_back({std::move(tail), Norm(folder), uuid, package});
  }

  // package: the number of the package the def file was read from (0: not known). Only that package's own declarations
  // count then: a def path several packages declare is two mods, or one mod twice, and each record is its own package's.
  // Without a number the package's folder name in the path decides. Still more than one, for different characters:
  // kSeveral, *out unset.
  Found Match(const std::string& def_path, ids::Uuid* out, uint32_t package = 0) const {
    const std::string p = Norm(def_path);
    const auto it = by_file_.find(FileOf(p));
    if (it == by_file_.end()) return Found::kNone;
    std::vector<const Entry*> hits;
    for (const Entry& e : it->second)
      if (EndsWithPath(p, e.tail) && (!package || !e.package || e.package == package)) hits.push_back(&e);
    if (hits.size() > 1) {
      std::vector<const Entry*> in_folder;
      for (const Entry* h : hits)
        if (!h->folder.empty() && p.find("/" + h->folder + "/") != std::string::npos) in_folder.push_back(h);
      if (!in_folder.empty()) hits = std::move(in_folder);
      for (const Entry* h : hits)
        if (!(h->uuid == hits[0]->uuid)) return Found::kSeveral;
    }
    if (hits.empty()) return Found::kNone;
    *out = hits[0]->uuid;
    return Found::kOne;
  }

 private:
  struct Entry {
    std::string tail, folder;
    ids::Uuid uuid;
    uint32_t package;
  };
  static std::string Norm(std::string s) {
    for (char& c : s) c = c == '\\' ? '/' : static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    return s;
  }
  static std::string FileOf(const std::string& p) { return p.substr(p.find_last_of('/') + 1); }  // (npos + 1 is 0)
  static bool EndsWithPath(const std::string& path, const std::string& tail) {
    if (path.size() < tail.size() || path.compare(path.size() - tail.size(), tail.size(), tail) != 0) return false;
    const char before = path.size() == tail.size() ? '/' : path[path.size() - tail.size() - 1];
    return before == '/' || before == ':';  // ("DLC09:data/...": the drive ends there)
  }

  std::unordered_map<std::string, std::vector<Entry>> by_file_;
};

}  // namespace hod::chars
