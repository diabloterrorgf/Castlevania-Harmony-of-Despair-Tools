// openhod: the rows of the Mod Loader's kind files (gimmick_tags, boss_rules, enemy_paths, boss_rooms, music_zones):
// one file holds the rows of every installed chapter. No file has a row count, and a row that can't be read is left
// out alone, named in the log with its line number; only a wrong first line refuses a file. Header-only, no rex.
#pragma once

#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <string>
#include <unordered_map>
#include <vector>

namespace hod::levelrules::kindrows {

// A kind file longer than this is not one (a broken or wrong file is not read into memory). No row count follows from
// it: a full chapter's rows take some hundred KB.
constexpr uint64_t kMaxFileBytes = 1ull << 30;

// f(line number from 1, the line without its CR / LF) for each line of text
template <class F>
void EachLine(const std::string& text, F f) {
  size_t pos = 0;
  int line_no = 0;
  while (pos < text.size()) {
    const size_t e = text.find('\n', pos);
    std::string ln = text.substr(pos, (e == std::string::npos ? text.size() : e) - pos);
    pos = e == std::string::npos ? text.size() : e + 1;
    if (!ln.empty() && ln.back() == '\r') ln.pop_back();
    f(++line_no, ln);
  }
}

// The rows left out of one file: each named in the log (the first kNamed; then how many more there are, by Done)
class BadRows {
 public:
  static constexpr int kNamed = 100;   // (lines in the log only: every bad row is left out, named or not)
  BadRows(const char* kind, void (*log)(const char*)) : kind_(kind), log_(log) {}
  void Add(int line, const char* why) { Say(line, "left out", why); }
  // a row that replaces nothing and does nothing, e.g. one a table already has
  void Say(int line, const char* what, const char* why) {
    if (++n_ > kNamed || !log_) return;
    char m[400];
    std::snprintf(m, sizeof m, "kinds: %s: line %d %s: %s", kind_, line, what, why);
    log_(m);
  }
  void Done() {
    if (n_ <= kNamed || !log_) return;
    char m[200];
    std::snprintf(m, sizeof m, "kinds: %s: %d more rows left out", kind_, n_ - kNamed);
    log_(m);
  }
  int count() const { return n_; }

 private:
  const char* kind_;
  void (*log_)(const char*);
  int n_ = 0;
};

// Which rows of a table are a stage's, in the file's order: built while the file is read, fixed after it. The spawn and
// the frame walk the running stage's rows only, however many chapters are installed.
class StageRows {
 public:
  void clear() { of_.clear(); }
  void Add(const char* stage, size_t row) { of_[stage].push_back(static_cast<uint32_t>(row)); }
  const std::vector<uint32_t>& Of(const char* stage) const {
    static const std::vector<uint32_t> none;
    const auto i = of_.find(stage);
    return i == of_.end() ? none : i->second;
  }

 private:
  std::unordered_map<std::string, std::vector<uint32_t>> of_;
};

}  // namespace hod::levelrules::kindrows
