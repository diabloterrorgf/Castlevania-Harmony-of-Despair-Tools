// OpenHoD: every character a content package holds (charpack.h).
#include "charpack.h"

#include <atomic>
#include <map>
#include <mutex>
#include <set>

#include "../ids/registry.h"

namespace hod::chars::pack {

namespace {

std::atomic<void (*)(const std::string&)> g_log{nullptr};
std::atomic<uint32_t (*)(uint32_t, const std::string&)> g_def_count{nullptr};
std::mutex g_mu;
std::set<std::string> g_logged;
std::map<uint32_t, std::set<std::string>> g_left_out;  // package number -> paths (PathIn)

std::string Lower(std::string s) {
  for (char& c : s) c = c >= 'A' && c <= 'Z' ? static_cast<char>(c + 32) : c;
  return s;
}

// A path as it stands in its package, lower case: "DLC09:data\\player\\A.dll" -> "data/player/a.dll".
std::string PathIn(const std::string& path) {
  std::string p = Lower(path.substr(path.find(':') + 1));  // (no drive: npos + 1 is 0)
  for (char& c : p) c = c == '\\' ? '/' : c;
  p.erase(0, p.find_first_not_of('/'));
  return p;
}

std::string FileOf(const std::string& path) {
  const size_t cut = path.find_last_of("/\\:");
  return cut == std::string::npos ? path : path.substr(cut + 1);
}

bool IsPlayerImage(const std::string& path) {
  static const std::string kDir = "data/player/";
  const std::string p = Lower(path);
  return p.compare(0, kDir.size(), kDir) == 0 && p.find('/', kDir.size()) == std::string::npos;
}

}  // namespace

void SetLog(void (*fn)(const std::string&)) { g_log.store(fn); }

void LogOnce(const std::string& line) {
  {
    std::lock_guard lock(g_mu);
    if (g_logged.size() >= 4096 || !g_logged.insert(line).second) return;
  }
  if (auto* fn = g_log.load()) fn(line);
}

Verdict Judge(uint32_t package, const std::vector<CodeFile>& files) {
  Verdict v;
  bool per_image = package != 0 && !ids::IsOfficial(ids::Kind::Package, package);
  bool image_left = false;
  for (const CodeFile& f : files) {
    const bool image = IsPlayerImage(f.path);
    if (f.covered) {
      image_left = image_left || image;
      continue;
    }
    if (v.missing.empty()) v.missing = f.path;
    if (image)
      v.left_out.push_back(f.path);
    else
      per_image = false;
  }
  if (v.missing.empty()) return v;
  v.enabled = per_image && image_left;
  if (v.enabled)
    v.missing.clear();
  else
    v.left_out.clear();
  return v;
}

void ClearLeftOut() {
  std::lock_guard lock(g_mu);
  g_left_out.clear();
}

void AddLeftOut(uint32_t package, const std::string& path) {
  std::lock_guard lock(g_mu);
  g_left_out[package].insert(PathIn(path));
}

bool LeftOut(uint32_t package, const std::string& path) {
  std::lock_guard lock(g_mu);
  const auto it = g_left_out.find(package);
  return it != g_left_out.end() && it->second.count(PathIn(path)) != 0;
}

void SetDefCount(uint32_t (*fn)(uint32_t, const std::string&)) { g_def_count.store(fn); }
uint32_t DefCount(uint32_t package, const std::string& path) {
  auto* fn = g_def_count.load();
  return fn ? fn(package, path.substr(path.find(':') + 1)) : 0;
}

bool AnyLeftOut(uint32_t package) {
  std::lock_guard lock(g_mu);
  return g_left_out.count(package) != 0;
}

int Pick(const std::vector<std::string>& dlls, const std::string& module, bool* exact) {
  *exact = false;
  if (module.empty()) return -1;  // (the game's search finds an empty name in every path)
  for (size_t i = 0; i < dlls.size(); ++i) {
    const std::string f = FileOf(dlls[i]);
    const size_t dot = f.find_last_of('.');
    if (dot == 3 + module.size() && Lower(f.substr(0, 3)) == "dll" && f.compare(3, module.size(), module) == 0) {
      *exact = true;
      return static_cast<int>(i);
    }
  }
  for (size_t i = 0; i < dlls.size(); ++i)
    if (dlls[i].find(module) != std::string::npos) return static_cast<int>(i);
  return -1;
}

}  // namespace hod::chars::pack
