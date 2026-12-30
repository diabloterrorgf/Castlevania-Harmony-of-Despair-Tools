// OpenHoD: an enlarged copy of a DLC enemy turns at a wall (wallturn.h).
#include "wallturn.h"

#include <atomic>
#include <bit>
#include <cmath>
#include <cstring>
#include <mutex>
#include <set>
#include <shared_mutex>
#include <string_view>

namespace hod::wallturn {
namespace {

std::shared_mutex g_mu;
std::set<std::string, std::less<>> g_names;
std::atomic<bool> g_any{false};  // (no list: one load per probe)

bool Word(const std::string& s) {
  if (s.empty() || s.size() > 16) return false;  // (16: the game's record field)
  for (char c : s)
    if (!((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_')) return false;
  return true;
}

uint32_t Ld32(const uint8_t* p) {
  return uint32_t(p[0]) << 24 | uint32_t(p[1]) << 16 | uint32_t(p[2]) << 8 | uint32_t(p[3]);
}

}  // namespace

std::vector<std::string> SetText(const std::string& text) {
  std::vector<std::string> log;
  std::set<std::string, std::less<>> got;
  {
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
      if (!line.starts_with("wallturn ")) continue;
      std::string name = line.substr(9);
      const char* why = !engine ? "no engine line before it" : !Word(name) ? "not 'wallturn <game name>'" : nullptr;
      if (why)
        log.push_back("wall turns: line " + std::to_string(lineno) + " refused: " + why);
      else
        got.insert(std::move(name));
    }
  }
  const size_t n = got.size();
  {
    std::unique_lock lock(g_mu);
    g_names.swap(got);
    g_any.store(n != 0, std::memory_order_release);
  }
  if (n)
    log.push_back("wall turns: " + std::to_string(n) + " enlarged cop" + (n == 1 ? "y turns" : "ies turn") +
                  " where a wall stops the body");
  return log;
}

size_t Count() {
  std::shared_lock lock(g_mu);
  return g_names.size();
}

int32_t Answer(uint8_t* base, uint32_t standin, bool left, int32_t answer) {
  if (answer != 0 || !g_any.load(std::memory_order_acquire) || !standin) return answer;
  const uint8_t* o = base + standin;
  if (!o[kPushed] || !o[kCollide]) return answer;
  const float vx = std::bit_cast<float>(Ld32(o + kVelX));
  if (!std::isfinite(vx) || !(left ? vx < 0 : vx > 0)) return answer;
  const uint32_t rec = Ld32(o + kRecordAt);
  if (!rec) return answer;
  const char* name = reinterpret_cast<const char*>(base + rec + kRecordNameAt);
  const std::string_view key(name, strnlen(name, 16));
  std::shared_lock lock(g_mu);
  if (!g_names.contains(key)) return answer;
  return left ? 1 : -1;
}

}  // namespace hod::wallturn
