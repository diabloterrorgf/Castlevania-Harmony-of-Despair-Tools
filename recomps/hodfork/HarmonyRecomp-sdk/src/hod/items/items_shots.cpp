// OpenHoD: a mod skill item's shot by item UUID (items_shots.h).
#include "items_shots.h"

#include <atomic>
#include <cctype>
#include <deque>
#include <map>
#include <mutex>
#include <set>
#include <shared_mutex>
#include <unordered_map>
#include <utility>

#include "../ports/port_common.h"
#include "items.h"

namespace hod::items::shots {

struct Firing {
  Pair copy;  // whose row its shot has
  Pair shot;  // the pair the shot's own code writes out
  bool award_only = false;  // an item bound to a module: only the mastery is its own (AwardOf)
};

namespace {

std::vector<OwnShot> g_own;                        // set once at launch, as the bindings
std::unordered_map<std::string, uint32_t> g_own_at;  // file (lower case) -> its number
std::vector<Binding> g_bindings;  // set once at launch; read from the game's threads after
std::mutex g_mu;
// the file -> position last found (checked against the entry at each use: the package scan rebuilds the vector)
std::map<std::string, int64_t> g_positions;
std::set<std::string> g_missing_logged;
// the keys of shot files (KeyFor): file -> key, and key - kKeyFirst -> file; they only grow (under g_mu)
std::unordered_map<std::string, uint32_t> g_keys;
std::deque<std::string> g_key_files;
std::unordered_map<uint64_t, Copy> g_copies;  // by Key(type, index); set once at launch, read from the game's threads after
std::mutex g_firings_mu;
std::map<std::pair<uint64_t, uint64_t>, Firing> g_firings;  // by the copy's and the shot's Key; made once each, never moved
thread_local const Firing* t_copy = nullptr;      // the copy whose shot this thread runs now
thread_local std::vector<const Firing*> t_outer;  // what t_copy was before each hit this thread is in
thread_local Pair t_instead;                      // the other shot the cast on this thread makes
thread_local bool t_has_instead = false;
std::shared_mutex g_owned_mu;
std::unordered_map<uint32_t, const Firing*> g_owned;  // an object's handle -> the copy it belongs to
std::atomic<size_t> g_owned_n{0};

uint64_t Key(uint32_t type, uint32_t index) { return uint64_t{type} << 32 | index; }

const Firing* FiringOf(Pair copy, Pair shot, bool award_only) {
  std::lock_guard<std::mutex> lock(g_firings_mu);
  return &g_firings.try_emplace({Key(copy.type, copy.index), Key(shot.type, shot.index)}, Firing{copy, shot, award_only}).first->second;
}

const Firing* OwnerOf(uint32_t handle) {
  if (g_owned_n.load(std::memory_order_acquire) == 0) return nullptr;
  std::shared_lock<std::shared_mutex> lock(g_owned_mu);
  const auto it = g_owned.find(handle);
  return it == g_owned.end() ? nullptr : it->second;
}

std::string Lower(std::string s) {
  for (char& c : s) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
  return s;
}

// The entry's module path ends in `file` (lower case), after a path separator or at its start.
bool PathEndsIn(uint8_t* base, uint32_t entry, const std::string& file) {
  const uint32_t len = port::L8(base, entry + kPathOffset);
  if (len < file.size()) return false;
  const uint32_t at = entry + kPathOffset + 1 + (len - static_cast<uint32_t>(file.size()));
  for (size_t i = 0; i < file.size(); ++i)
    if (std::tolower(port::L8(base, at + static_cast<uint32_t>(i))) != static_cast<unsigned char>(file[i])) return false;
  if (len == file.size()) return true;
  const uint8_t before = port::L8(base, at - 1);
  return before == '\\' || before == '/' || before == ':';
}

// The position of the registry entry whose path ends in `file` (lower case), or -1. g_mu is held. type, id: for the log.
int64_t PositionOf(uint8_t* base, const std::string& file, uint32_t type, uint32_t id) {
  if (const auto own = g_own_at.find(file); own != g_own_at.end()) return kOwnPlace + own->second;
  const uint32_t reg = port::L32(base, kRegistryPtr);
  const uint32_t begin = reg ? port::L32(base, reg + 68) : 0, end = reg ? port::L32(base, reg + 72) : 0;
  const uint32_t count = (reg != 0 && end > begin) ? (end - begin) / kEntryBytes : 0;
  // a position found before is used while its entry still names the file (the package scan may rebuild the vector in
  // the same buffer, with the same size, in another order)
  if (auto it = g_positions.find(file); it != g_positions.end()) {
    const int64_t p = it->second;
    if (p >= 0 && static_cast<uint32_t>(p) < count && PathEndsIn(base, begin + static_cast<uint32_t>(p) * kEntryBytes, file))
      return p;
    g_positions.erase(it);
  }
  int64_t pos = -1;
  for (uint32_t i = 0; i < count && pos < 0; ++i)
    if (PathEndsIn(base, begin + i * kEntryBytes, file)) pos = i;
  if (pos >= 0) g_positions[file] = pos;
  else if (count && g_missing_logged.insert(file).second)
    PORT_LOG("openhod: shots: %s (type %u, index %u) is not in the shot registry: no shot", file.c_str(), type, id);
  return pos;
}

}  // namespace

int32_t ShotTypeOf(uint32_t item_type) {
  switch (item_type) {
    case 6: return 0;   // soul
    case 5: return 1;   // subweapon
    case 7: return 2;   // dark magic
    case 9: return 3;   // glyph
    case 10: return 6;  // spirit
    case 11: return 7;  // beast
    case 8: return 8;   // spell
    default: return -1;
  }
}

void Set(const std::vector<Binding>& bindings) {
  std::vector<Binding> b = bindings;
  for (Binding& x : b) x.file = Lower(x.file);
  std::lock_guard<std::mutex> lock(g_mu);
  g_bindings = std::move(b);
  g_positions.clear();
  g_missing_logged.clear();
}

void SetOwn(const std::vector<OwnShot>& shots) {
  std::lock_guard<std::mutex> lock(g_mu);
  g_own = shots;
  g_own_at.clear();
  for (size_t i = 0; i < g_own.size(); ++i) g_own_at.emplace(Lower(g_own[i].file), static_cast<uint32_t>(i));
}

int64_t StockLookup(uint8_t* base, uint32_t type, uint32_t id) {
  const uint32_t reg = port::L32(base, kRegistryPtr);
  if (reg == 0) return -1;
  const uint32_t begin = port::L32(base, reg + 68), end = port::L32(base, reg + 72);
  // `subf; divw.` (signed), then the count compared unsigned, as the game does
  const int32_t diff = static_cast<int32_t>(end - begin);
  const uint32_t count = static_cast<uint32_t>(diff / static_cast<int32_t>(kEntryBytes));
  if (count == 0) return -1;
  uint32_t e = begin;
  for (uint32_t i = 0; i < count; ++i, e += kEntryBytes)
    if (port::L32(base, e) == type && port::L32(base, e + 4) == id) return i;
  return -1;
}

uint32_t KeyFor(const std::string& file) {
  const std::string want = Lower(file);
  if (want.empty()) return 0;
  std::lock_guard<std::mutex> lock(g_mu);
  if (const auto it = g_keys.find(want); it != g_keys.end()) return it->second;
  if (g_key_files.size() >= kKeyEnd - kKeyFirst) return 0;  // (two thousand million files)
  const uint32_t key = kKeyFirst + static_cast<uint32_t>(g_key_files.size());
  g_key_files.push_back(want);
  g_keys.emplace(want, key);
  return key;
}

namespace {
const Binding* BindingOf(uint32_t type, uint32_t index) {
  for (const Binding& b : g_bindings)
    if (b.type == type && b.index == index) return &b;
  return nullptr;
}
}  // namespace

int64_t Lookup(uint8_t* base, uint32_t type, uint32_t id) {
  if (id == kNoId) return -1;  // (what every library without a number of its own has: it would be any one of them)
  if (id >= kKeyFirst && id < kKeyEnd) {
    std::lock_guard<std::mutex> lock(g_mu);
    if (id - kKeyFirst < g_key_files.size()) {
      const int64_t pos = PositionOf(base, g_key_files[id - kKeyFirst], type, id);
      if (pos < 0) return -1;
      if (IsOwnPlace(static_cast<uint32_t>(pos))) return g_own[static_cast<uint32_t>(pos) - kOwnPlace].type == type ? pos : -1;
      const uint32_t begin = port::L32(base, port::L32(base, kRegistryPtr) + 68);
      return port::L32(base, begin + static_cast<uint32_t>(pos) * kEntryBytes) == type ? pos : -1;
    }
  }
  const Binding* bound = BindingOf(type, id);
  if (!bound) return StockLookup(base, type, ShotOf(type, id));
  std::lock_guard<std::mutex> lock(g_mu);
  return PositionOf(base, bound->file, type, id);
}

bool KeyOfFile(uint8_t* base, const std::string& file, uint32_t* type, uint32_t* id) {
  const std::string want = Lower(file);
  if (const auto own = g_own_at.find(want); own != g_own_at.end()) return *type = g_own[own->second].type, *id = kNoId, true;
  const uint32_t reg = port::L32(base, kRegistryPtr);
  const uint32_t begin = reg ? port::L32(base, reg + 68) : 0, end = reg ? port::L32(base, reg + 72) : 0;
  for (uint32_t e = begin; !want.empty() && begin && e < end && end - e >= kEntryBytes; e += kEntryBytes) {
    if (!PathEndsIn(base, e, want)) continue;
    *type = port::L32(base, e), *id = port::L32(base, e + 4);
    return true;
  }
  return false;
}

uint32_t TaughtSpell(uint8_t* base, uint32_t entry, const uint32_t table[17]) {
  if (port::L8(base, entry + 412) == 0) return 0;
  uint32_t index = port::L32(base, entry + 416);
  if (index == kNoId) {
    const Binding* spell = nullptr;
    for (const Binding& b : g_bindings)
      if (!spell && b.type == kSpellShot && PathEndsIn(base, entry, b.file)) spell = &b;
    if (!spell) return 0;
    index = spell->index;
  }
  return static_cast<uint32_t>(BuildId(table, table[kSpellShot], index));
}

void SetCopies(const std::vector<Copy>& copies) {
  {
    std::unique_lock<std::shared_mutex> lock(g_owned_mu);
    g_owned.clear();
    g_owned_n.store(0, std::memory_order_release);
  }
  g_copies.clear();
  for (const Copy& c : copies)
    if (c.index != c.original) g_copies.emplace(Key(c.type, c.index), c);
}

bool AnyCopies() { return !g_copies.empty(); }
bool AnyBindings() { return !g_bindings.empty(); }

const Copy* CopyOf(uint32_t type, uint32_t index) {
  if (g_copies.empty()) return nullptr;
  const auto it = g_copies.find(Key(type, index));
  return it == g_copies.end() ? nullptr : &it->second;
}

uint32_t ShotOf(uint32_t type, uint32_t index) {
  const Copy* c = CopyOf(type, index);
  return c ? c->original : index;
}

Pair RowOf(uint32_t type, uint32_t index) {
  const Pair asked{type, index};
  return t_copy && !t_copy->award_only && t_copy->shot == asked ? t_copy->copy : asked;
}

Pair AwardOf(uint32_t type, uint32_t index) {
  const Pair asked{type, index};
  return t_copy && t_copy->shot == asked ? t_copy->copy : asked;
}

Instead::Instead(Pair shot) : was_(t_instead), had_(t_has_instead) { t_instead = shot, t_has_instead = true; }
Instead::~Instead() { t_instead = was_, t_has_instead = had_; }

Pair TakeShot(uint32_t type, uint32_t index) {
  if (t_has_instead && CopyOf(type, index)) {
    t_has_instead = false;
    return t_instead;
  }
  return {type, ShotOf(type, index)};
}

Pair ShotOfObject(uint32_t handle, uint32_t type, uint32_t index) {
  if (const Firing* f = OwnerOf(handle); f && !f->award_only && f->copy == Pair{type, index}) return f->shot;
  return {type, ShotOf(type, index)};
}

Build::Build(uint8_t* base, uint32_t type, uint32_t index, Pair shot) : was_(t_copy) {
  if (CopyOf(type, index)) {
    t_copy = FiringOf({type, index}, shot, false);
  } else if (BindingOf(type, index)) {
    const int64_t pos = Lookup(base, type, index);
    if (pos < 0) return;
    if (IsOwnPlace(static_cast<uint32_t>(pos))) {
      t_copy = FiringOf({type, index}, {g_own[static_cast<uint32_t>(pos) - kOwnPlace].type, kNoId}, true);
      return;
    }
    const uint32_t entry = port::L32(base, port::L32(base, kRegistryPtr) + 68) + static_cast<uint32_t>(pos) * kEntryBytes;
    t_copy = FiringOf({type, index}, {port::L32(base, entry), port::L32(base, entry + 4)}, true);
  }
}
Build::~Build() { t_copy = was_; }

InObject::InObject(uint32_t handle) : was_(t_copy) { t_copy = OwnerOf(handle); }
InObject::~InObject() { t_copy = was_; }

void EnterStep(uint32_t handle) { t_copy = OwnerOf(handle); }
void LeaveStep() { t_copy = nullptr; }

void EnterHit(uint32_t handle) {
  t_outer.push_back(t_copy);
  t_copy = OwnerOf(handle);
}
void LeaveHit() {
  if (t_outer.empty()) return;
  t_copy = t_outer.back();
  t_outer.pop_back();
}

void OnAlloc(uint32_t handle) {
  if (!handle || (!t_copy && g_owned_n.load(std::memory_order_acquire) == 0)) return;
  std::unique_lock<std::shared_mutex> lock(g_owned_mu);
  if (t_copy) g_owned[handle] = t_copy;
  else g_owned.erase(handle);
  g_owned_n.store(g_owned.size(), std::memory_order_release);
}

void OnFree(uint32_t handle) {
  if (g_owned_n.load(std::memory_order_acquire) == 0) return;
  std::unique_lock<std::shared_mutex> lock(g_owned_mu);
  g_owned.erase(handle);
  g_owned_n.store(g_owned.size(), std::memory_order_release);
}

size_t OwnedObjects() { return g_owned_n.load(std::memory_order_acquire); }

void ResetForTest() {
  Set({});
  SetOwn({});
  SetCopies({});
  g_keys.clear();
  g_key_files.clear();
  t_copy = nullptr;
  g_firings.clear();
  t_outer.clear();
  t_has_instead = false;
}

}  // namespace hod::items::shots

using namespace hod::items;

// sub_82486AB0(type, id): the DLC shot registry's lookup, with this start's keys and bindings first.
PORT_FUNC(sub_82486AB0) { ctx.r3.s64 = shots::Lookup(base, ctx.r3.u32, ctx.r4.u32); }
