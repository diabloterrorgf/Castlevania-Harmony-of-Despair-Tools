// OpenHoD: enemy record indexes past a package's 10 places (enemyrec.h).
#include "enemyrec.h"

#include <atomic>
#include <cstdio>
#include <map>
#include <mutex>
#include <set>
#include <string>
#include <tuple>

namespace hod::ids {
#include "ids/official.inc"
}

namespace hod::enemyrec {

namespace {

std::mutex g_mu;
uint32_t g_base = 0;
std::map<uint32_t, Owner> g_owner;  // index -> package record (this pass)
uint32_t g_next = kOverflowFirst;   // the next overflow index to try
size_t g_overflow = 0;
std::set<std::tuple<uint32_t, uint32_t, uint32_t>> g_logged;  // (package, pos, index) already logged
void (*g_log)(const std::string&) = nullptr;
std::atomic<void (*)()> g_loaded{nullptr};
std::atomic<bool (*)(const std::string&)> g_has_file{nullptr};

template <typename... A>
void Log(const char* f, A... a) {
  if (!g_log) return;
  char buf[256];
  std::snprintf(buf, sizeof buf, f, a...);
  g_log(buf);
}

bool OfficialPackage(uint32_t n) {
  for (uint8_t o : ids::kOfficialPackages)
    if (o == n) return true;
  return false;
}

// (g_mu held)
bool Taken(uint32_t index) { return index < g_base || g_owner.count(index) != 0; }

}  // namespace

void SetLog(void (*sink)(const std::string& line)) { g_log = sink; }

void SetLoadedSink(void (*sink)()) { g_loaded.store(sink, std::memory_order_release); }

void Loaded() {
  if (auto* sink = g_loaded.load(std::memory_order_acquire)) sink();
}

void Begin(uint32_t base_count) {
  std::lock_guard<std::mutex> lock(g_mu);
  g_base = base_count;
  g_owner.clear();
  g_next = kOverflowFirst;
  g_overflow = 0;
}

uint32_t Assign(uint32_t package, uint32_t pos) {
  std::lock_guard<std::mutex> lock(g_mu);
  const uint32_t stock = StockIndex(package, pos);
  const bool fits = package >= 1 && package <= kPackages && (pos < kPerPackage || OfficialPackage(package));
  uint32_t index = stock;
  bool overflow = false;
  if (!fits || stock >= kOverflowFirst || Taken(stock)) {
    while (Taken(g_next)) ++g_next;
    index = g_next++;
    overflow = true;
    ++g_overflow;
  }
  g_owner[index] = Owner{package, pos, overflow};
  if (overflow && g_logged.size() < 4096 && g_logged.emplace(package, pos, index).second) {
    if (fits && stock < kOverflowFirst)
      Log("openhod: enemy records: package %u record %u: its place %u is taken, index %u", package, pos, stock,
          index);
    else
      Log("openhod: enemy records: package %u record %u (past its package's %u places): index %u", package, pos,
          kPerPackage, index);
  }
  return index;
}

void SetHasFile(bool (*has_file)(const std::string& path)) { g_has_file.store(has_file, std::memory_order_release); }

uint32_t PortraitNumber(uint32_t index, const char* drive) {
  Owner o;
  if (!OwnerOf(index, &o) || !o.overflow) return index;
  // (a record that lost its own place to another package keeps the name its package gave it, by its stock place)
  if (o.package >= 1 && o.package <= kPackages && (o.pos < kPerPackage || OfficialPackage(o.package)) &&
      StockIndex(o.package, o.pos) < kOverflowFirst)
    return StockIndex(o.package, o.pos);
  auto* has_file = g_has_file.load(std::memory_order_acquire);
  if (has_file && o.pos < kPortraitOwnPackage) {
    const uint32_t own = kPortraitOwn + o.package * kPortraitOwnPackage + o.pos;
    // (the runtime finds a drive only before a backslash; the name given to the game stays as it is)
    if (has_file(std::string(drive) + ":\\data\\enemy\\dictionary\\enemy_" + std::to_string(own) + ".dds")) return own;
  }
  return kPortraitOverflow + o.pos;
}

bool OwnerOf(uint32_t index, Owner* out) {
  std::lock_guard<std::mutex> lock(g_mu);
  auto it = g_owner.find(index);
  if (it == g_owner.end()) return false;
  if (out) *out = it->second;
  return true;
}

size_t OverflowCount() {
  std::lock_guard<std::mutex> lock(g_mu);
  return g_overflow;
}

}  // namespace hod::enemyrec
