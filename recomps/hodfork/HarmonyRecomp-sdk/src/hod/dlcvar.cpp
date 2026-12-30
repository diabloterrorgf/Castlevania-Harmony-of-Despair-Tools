// OpenHoD: recoloured DLC variants' own sprite names (dlcvar.h).
#include "dlcvar.h"

#include <atomic>
#include <cstring>
#include <mutex>
#include <shared_mutex>
#include <unordered_map>

namespace hod::dlcvar {
namespace {

std::shared_mutex g_mu;
std::unordered_map<std::string, dlcspr::Entry> g_entries;  // by record name
std::atomic<int> g_logged{0};
void (*g_log)(const std::string&) = nullptr;

// The guest's memory as the generated code reads it (base + address; the port runs on the game's own pointers).
class BaseMem final : public clones::Mem {
 public:
  explicit BaseMem(uint8_t* base) : base_(base) {}
  bool Read(uint32_t addr, void* out, uint32_t n) override {
    if (!ok(addr, n)) return false;
    std::memcpy(out, base_ + addr, n);
    return true;
  }
  bool Write(uint32_t addr, const void* in, uint32_t n) override {
    if (!ok(addr, n)) return false;
    std::memcpy(base_ + addr, in, n);
    return true;
  }

 private:
  bool ok(uint32_t addr, uint32_t n) const { return base_ && addr && n && uint64_t(addr) + n <= 0x100000000ull; }
  uint8_t* base_;
};

}  // namespace

std::vector<std::string> SetText(const std::string& text) {
  std::vector<std::string> log;
  std::unordered_map<std::string, dlcspr::Entry> got;
  bool engine = false;
  int lineno = 0;
  size_t pos = 0;
  {
    while (pos < text.size()) {
      size_t e = text.find('\n', pos);
      if (e == std::string::npos) e = text.size();
      std::string line = text.substr(pos, e - pos);
      pos = e + 1;
      lineno++;
      while (!line.empty() && (line.back() == '\r' || line.back() == ' ')) line.pop_back();
      // (the engine line's number is the AI engine's, which these lines don't use: any well-formed one, as F4's reader)
      if (!line.compare(0, 7, "engine ")) engine = line.size() > 7 && line.find(' ', 7) == std::string::npos;
      if (line.compare(0, 7, "dlcopd ")) continue;
      dlcspr::Entry en;
      const char* why = !engine ? "no engine line before it" : dlcspr::parse(line.c_str(), en);
      if (why) {
        log.push_back("dlc sprites: line " + std::to_string(lineno) + " refused: " + why);
        continue;
      }
      got.emplace(en.name, en);  // (a second line of one name: the first stands)
    }
  }
  const size_t n = got.size();
  {
    std::unique_lock lock(g_mu);
    g_entries.swap(got);
  }
  if (n || !log.empty())
    log.push_back("dlc sprites: " + std::to_string(n) + " recoloured DLC variant" + (n == 1 ? "" : "s") +
                  " with sprite names of their own");
  return log;
}

size_t Count() {
  std::shared_lock lock(g_mu);
  return g_entries.size();
}

bool OwnSpriteName(clones::Mem& m, uint32_t standin, uint32_t path, std::string* variant) {
  {
    std::shared_lock lock(g_mu);
    if (g_entries.empty()) return false;
  }
  uint32_t vt = 0, rec = 0;
  if (!standin || !m.Ld32(standin, &vt) || vt != kStandinVt || !m.Ld32(standin + kRecordAt, &rec) || !rec) return false;
  char name[17] = {};
  if (!m.Read(rec + kRecordNameAt, name, 16)) return false;
  dlcspr::Entry hit;
  bool found = false;
  {
    std::shared_lock lock(g_mu);
    if (const auto it = g_entries.find(name); it != g_entries.end()) {
      hit = it->second;
      found = true;
    }
  }
  if (!found || !path) return false;
  char s[kPathMax] = {};
  size_t n = 0;
  bool ended = false;  // (the terminator read: a string stopped at an unreadable byte is left alone)
  while (n < sizeof s) {
    uint8_t c = 0;
    if (!m.Ld8(path + static_cast<uint32_t>(n), &c)) break;
    if ((s[n] = static_cast<char>(c)) == 0) {
      ended = true;
      break;
    }
    n++;
  }
  if (!ended || !n || !dlcspr::rewrite(s, n, hit)) return false;
  if (!m.Write(path, s, static_cast<uint32_t>(n))) return false;
  if (variant) *variant = std::string(hit.name) + " draws from " + s;
  return true;
}

void PortOwnSpriteName(uint8_t* base, uint32_t standin, uint32_t path) {
  BaseMem m(base);
  std::string what;
  if (OwnSpriteName(m, standin, path, &what) && g_log && g_logged.fetch_add(1) < 16) g_log("dlc sprites: " + what);
}

void SetLog(void (*log)(const std::string& line)) { g_log = log; }

void ResetForTest() {
  SetText(std::string());
  g_logged = 0;
}

}  // namespace hod::dlcvar
