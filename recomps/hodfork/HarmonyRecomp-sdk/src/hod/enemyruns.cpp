// OpenHoD: which module a custom enemy's record runs (enemyruns.h).
#include "enemyruns.h"

#include <atomic>
#include <cstring>
#include <mutex>
#include <shared_mutex>
#include <unordered_map>

namespace hod::enemyruns {
namespace {

std::shared_mutex g_mu;
std::unordered_map<std::string, std::string> g_runs;  // record name -> module name
std::atomic<bool> g_any{false};                       // (no list: one load per module load)

constexpr size_t kPathMax = 260;

// "DLL_" and letters, digits or _; at most 15 (the record's 16-byte name field with its end)
bool Name(const std::string& s) {
  if (s.size() < 5 || s.size() > 15 || s.compare(0, 4, "DLL_")) return false;
  for (char c : s)
    if (!((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_')) return false;
  return true;
}

// A name a UUID is made from: 1 to 15 letters, digits or _
bool Known(const std::string& s) {
  if (s.empty() || s.size() > 15) return false;
  for (char c : s)
    if (!((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_')) return false;
  return true;
}

struct Line {
  std::string module, known;  // (known: empty when the line says none)
};

// The good runs lines, {record name: line}; the others to `log`.
std::unordered_map<std::string, Line> Parse(const std::string& text, std::vector<std::string>& log) {
  std::unordered_map<std::string, Line> got;
  bool engine = false;
  int lineno = 0;
  for (size_t pos = 0; pos < text.size();) {
    size_t e = text.find('\n', pos);
    if (e == std::string::npos) e = text.size();
    std::string line = text.substr(pos, e - pos);
    pos = e + 1;
    lineno++;
    while (!line.empty() && (line.back() == '\r' || line.back() == ' ')) line.pop_back();
    if (line.starts_with("engine ")) engine = line.size() > 7 && line.find(' ', 7) == std::string::npos;
    if (!line.starts_with("runs ")) continue;
    const size_t sp = line.find(' ', 5);
    const std::string name = line.substr(5, sp == std::string::npos ? sp : sp - 5);
    const size_t sp2 = sp == std::string::npos ? sp : line.find(' ', sp + 1);
    const std::string mod = sp == std::string::npos ? std::string() : line.substr(sp + 1, sp2 == std::string::npos ? sp2 : sp2 - sp - 1);
    std::string known = sp2 == std::string::npos ? std::string() : line.substr(sp2 + 1);
    const char* why = !engine ? "no engine line before it"
                      : !Name(name) || !Name(mod) ? "not 'runs <record name> <module name> [<known name>]'"
                      : mod.size() > name.size() ? "the module's name is longer than the record's"
                                                 : nullptr;
    // (a bad known name alone: the enemy must still find its module)
    const bool bad_known = !why && sp2 != std::string::npos && !Known(known);
    if (bad_known) known.clear();
    if (!why && !got.emplace(name, Line{mod, known}).second) why = "a second line of that record";
    if (why) log.push_back("enemy modules: line " + std::to_string(lineno) + " refused: " + why);
    else if (bad_known) log.push_back("enemy modules: line " + std::to_string(lineno) + ": its known name is not used");
  }
  return got;
}

}  // namespace

std::unordered_map<std::string, std::string> KnownNames(const std::string& text) {
  std::vector<std::string> log;
  std::unordered_map<std::string, std::string> out;
  for (auto& [name, line] : Parse(text, log))
    if (!line.known.empty()) out.emplace(name, line.known);
  return out;
}

std::vector<std::string> SetText(const std::string& text) {
  std::vector<std::string> log;
  std::unordered_map<std::string, std::string> got;
  for (auto& [name, line] : Parse(text, log)) got.emplace(name, line.module);
  const size_t n = got.size();
  {
    std::unique_lock lock(g_mu);
    g_runs.swap(got);
    g_any.store(n != 0, std::memory_order_release);
  }
  if (n)
    log.push_back("enemy modules: " + std::to_string(n) + " custom enem" + (n == 1 ? "y runs" : "ies run") +
                  " the module of their line");
  return log;
}

size_t Count() {
  std::shared_lock lock(g_mu);
  return g_runs.size();
}

std::string ModuleOf(const std::string& name) {
  if (!g_any.load(std::memory_order_acquire)) return name;
  std::shared_lock lock(g_mu);
  const auto it = g_runs.find(name);
  return it == g_runs.end() ? name : it->second;
}

std::string PathOf(const std::string& path) {
  if (!g_any.load(std::memory_order_acquire)) return {};
  static constexpr std::string_view kExt = ".dll", kDir = "dll\\enemy\\";
  const size_t cut = path.rfind('\\');
  if (cut == std::string::npos || path.size() < cut + 1 + kExt.size() || !path.ends_with(kExt)) return {};
  if (cut + 1 < kDir.size() || path.compare(cut + 1 - kDir.size(), kDir.size(), kDir)) return {};
  const std::string name = path.substr(cut + 1, path.size() - kExt.size() - cut - 1);
  const std::string mod = ModuleOf(name);
  if (mod == name) return {};
  return path.substr(0, cut + 1) + mod + std::string(kExt);
}

PathSwap::PathSwap(uint8_t* base, uint32_t path) {
  if (!path || !g_any.load(std::memory_order_acquire)) return;
  char* s = reinterpret_cast<char*>(base + path);
  const size_t n = strnlen(s, kPathMax);
  if (n == kPathMax) return;
  std::string old(s, n);
  const std::string now = PathOf(old);
  if (now.empty() || now.size() > n) return;
  std::memcpy(s, now.c_str(), now.size() + 1);
  at_ = s;
  old_ = std::move(old);
}

PathSwap::~PathSwap() {
  if (at_) std::memcpy(at_, old_.c_str(), old_.size() + 1);
}

}  // namespace hod::enemyruns
