// openhod: the authors' switch "Can be grabbed" (grab_switch.h has the file and the rules).
#include "grab_switch.h"

#include <atomic>
#include <cstdio>
#include <cstring>
#include <map>
#include <mutex>
#include <unordered_map>
#include <vector>

#include "../ids/uuid.h"
#include "../levelrules/kindrows.h"
#include "../levelrules/lr_mem.h"

namespace hod::grab::sw {
namespace {

namespace kr = ::hod::levelrules::kindrows;
namespace lm = ::hod::levelrules::mem;

struct Place {
  int8_t diff;      // -1 both, 0 Normal, 1 Hard
  int32_t px, py;   // what the spawn gets
  char name[17];    // "*": any
  Allow allow;
};
// (fixed after Parse)
std::map<ids::Uuid, Allow> g_types;
std::vector<Place> g_places;
kr::StageRows g_of;
std::atomic<bool> g_on{false};

std::mutex g_lock;   // the running stage's placements
std::unordered_map<uint32_t, Allow> g_placed;
std::atomic<uint32_t> g_nplaced{0};

bool AllowWord(const char* w, Allow* out) {
  if (!std::strcmp(w, "yes")) return *out = Allow::kYes, true;
  if (!std::strcmp(w, "no")) return *out = Allow::kNo, true;
  return false;
}

// one row's reason to be left out (null: taken, or a blank line); said: a row that repeats one before it
const char* ParseRow(const std::string& ln, const char** said) {
  *said = nullptr;
  if (ln.find_first_not_of(' ') == std::string::npos) return nullptr;
  char k[16], a[48], st[40], nm[24], v[8];
  int n = 0;
  if (std::sscanf(ln.c_str(), "%15s", k) != 1) return "an empty row";
  if (!std::strcmp(k, "type")) {
    if (std::sscanf(ln.c_str(), "%15s %47s %7s %n", k, a, v, &n) != 3 || static_cast<size_t>(n) != ln.size())
      return "not \"type <uuid> yes|no\"";
    ids::Uuid u;
    if (!ids::Parse(a, &u) || u.IsNil()) return "not a UUID (36 characters, or 32 hex digits)";
    Allow al;
    if (!AllowWord(v, &al)) return "the switch is yes or no (default: no row)";
    if (!g_types.emplace(u, al).second) *said = "a row before it names the same type";
    return nullptr;
  }
  unsigned x = 0, y = 0;
  if (std::sscanf(ln.c_str(), "%15s %39s %u %u %23s %7s %n", k, st, &x, &y, nm, v, &n) != 6 ||
      static_cast<size_t>(n) != ln.size())
    return "not \"type <uuid> yes|no\" or \"place[:n|:h] <stage> <x> <y> <name> yes|no\"";
  int8_t diff = -1;
  if (char* c = std::strchr(k, ':')) {
    if (!std::strcmp(c, ":n")) diff = 0;
    else if (!std::strcmp(c, ":h")) diff = 1;
    else return "a row's difficulty is :n or :h";
    *c = 0;
  }
  if (std::strcmp(k, "place")) return "a row is type or place";
  if (std::strlen(st) > 31 || std::strlen(nm) > 16) return "a stage name is at most 31 characters, an enemy name 16";
  if (x > lm::kRowXMax || y > lm::kRowYMax) return "x is 0-262143 and y 0-524287 (a placement's words)";
  Place p{};
  if (!AllowWord(v, &p.allow)) return "the switch is yes or no (default: no row)";
  p.diff = diff, p.px = lm::RowX(x), p.py = lm::RowY(y);
  std::snprintf(p.name, sizeof p.name, "%s", nm);
  for (uint32_t i : g_of.Of(st)) {
    const Place& q = g_places[i];
    if (q.px == p.px && q.py == p.py && !std::strcmp(q.name, p.name) && q.diff == p.diff) {
      *said = "a row before it names the same placement";
      return nullptr;
    }
  }
  g_of.Add(st, g_places.size());
  g_places.push_back(p);
  return nullptr;
}

}  // namespace

void Clear() {
  g_on = false;
  g_types.clear(), g_places.clear(), g_of.clear();
  NewStage();
}

bool Parse(const std::string& text, std::string* why, void (*log)(const char*)) {
  Clear();
  bool head = true;
  kr::BadRows bad("enemy_grab", log);
  kr::EachLine(text, [&](int line_no, const std::string& ln) {
    if (line_no == 1) return void(head = ln == "kinds 1");
    if (!head) return;
    const char* said = nullptr;
    if (const char* w = ParseRow(ln, &said)) bad.Add(line_no, w);
    else if (said) bad.Say(line_no, "left out (the first counts)", said);
  });
  bad.Done();
  if (!head) {
    Clear();
    if (why) *why = "line 1: the file does not start with \"kinds 1\"";
    return false;
  }
  if (g_types.empty() && g_places.empty()) {
    if (why) *why = "the file has no rows";
    return false;
  }
  g_on = true;
  return true;
}

bool On() { return g_on.load(std::memory_order_acquire); }
int TypeRows() { return static_cast<int>(g_types.size()); }
int PlaceRows() { return static_cast<int>(g_places.size()); }

Allow TypeOf(const uint8_t uuid[16]) {
  if (!On() || !uuid) return Allow::kDefault;
  ids::Uuid u;
  std::memcpy(u.b, uuid, 16);
  const auto it = g_types.find(u);
  return it == g_types.end() ? Allow::kDefault : it->second;
}

Allow PlaceOf(const char* stage, int diff, const char* name, int32_t x, int32_t y) {
  if (!On() || !stage || !name) return Allow::kDefault;
  for (uint32_t i : g_of.Of(stage)) {
    const Place& p = g_places[i];
    if (p.px == x && p.py == y && (p.diff < 0 || p.diff == diff) &&
        (!std::strcmp(p.name, "*") || !std::strncmp(p.name, name, 16)))
      return p.allow;
  }
  return Allow::kDefault;
}

void Placed(uint32_t handle, Allow a) {
  if (!handle) return;
  std::lock_guard<std::mutex> g(g_lock);
  if (a == Allow::kDefault) g_placed.erase(handle);
  else g_placed[handle] = a;
  g_nplaced.store(static_cast<uint32_t>(g_placed.size()), std::memory_order_release);
}

Allow PlacedOf(uint32_t handle) {
  if (!g_nplaced.load(std::memory_order_acquire)) return Allow::kDefault;
  std::lock_guard<std::mutex> g(g_lock);
  const auto it = g_placed.find(handle);
  return it == g_placed.end() ? Allow::kDefault : it->second;
}

void NewStage() {
  std::lock_guard<std::mutex> g(g_lock);
  g_placed.clear();
  g_nplaced.store(0, std::memory_order_release);
}

}  // namespace hod::grab::sw
