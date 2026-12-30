// OpenHoD: the Monster Compendium table (bestiary.h).
#include "bestiary.h"
#include "guestaddr.h"

#include <atomic>
#include <bitset>
#include <cstring>
#include <ctime>
#include <memory>
#include <mutex>
#include <unordered_map>
#include <unordered_set>

#if !defined(HOD_BESTIARY_NO_REGISTRY)
#include "ids/registry.h"
#endif

namespace hod::bestiary {

namespace {

inline uint32_t L(const uint8_t* b, uint32_t a) {
  return __builtin_bswap32(*reinterpret_cast<const volatile uint32_t*>(::hod::GuestAt(b, a)));
}
inline void S(uint8_t* b, uint32_t a, uint32_t v) {
  *reinterpret_cast<volatile uint32_t*>(::hod::GuestAt(b, a)) = __builtin_bswap32(v);
}
inline uint32_t BE(const uint8_t* p) {
  return (uint32_t(p[0]) << 24) | (uint32_t(p[1]) << 16) | (uint32_t(p[2]) << 8) | p[3];
}
inline void PutBE(std::vector<uint8_t>* o, uint32_t v) {
  o->push_back(uint8_t(v >> 24));
  o->push_back(uint8_t(v >> 16));
  o->push_back(uint8_t(v >> 8));
  o->push_back(uint8_t(v));
}

#if !defined(HOD_BESTIARY_NO_REGISTRY)
bool RegUuidOf(uint32_t r, ids::Uuid* out) { return ids::UuidOf(ids::Kind::Enemy, r, out); }
bool RegIndexOf(const ids::Uuid& u, uint32_t* r) { return ids::IndexOf(ids::Kind::Enemy, u, r); }
bool RegOfficial(uint32_t r) { return ids::IsOfficial(ids::Kind::Enemy, r); }
const Resolver kRegistry{RegUuidOf, RegIndexOf, RegOfficial};
const Resolver* g_res = &kRegistry;
#else
const Resolver* g_res = nullptr;  // tests set one
#endif

uint32_t SystemNow() { return static_cast<uint32_t>(std::time(nullptr)); }
uint32_t (*g_now)() = SystemNow;

std::mutex g_mu;
std::vector<Entry> g_entries;  // table order: first seen first
std::unordered_map<ids::Uuid, size_t, ids::UuidHash> g_by_uuid;
std::bitset<kStockSlots> g_legacy;  // non-official stock slots still in the old run's numbering
// Legacy slots a load left (LoadEnd): each is a count of its own, never a copy of an entry's. An enemy in two packages had
// one in an older build's save: its second record had no UUID, so its kills stayed at the record's own number. Claimed,
// they are added to the entry. (Any other legacy slot may be a copy of the entry: the larger one counts.)
std::bitset<kStockSlots> g_own;
std::bitset<kStockSlots> g_moved;  // slots whose package is not the one the save was written with (LoadMoved)
std::vector<std::pair<uint32_t, ids::Uuid>> g_named;  // this load's OHMT numbers below 256
std::vector<std::pair<uint32_t, ids::Uuid>> g_pending;  // LoadLegacy's claims, counted at LoadEnd
std::unordered_set<ids::Uuid, ids::UuidHash> g_from_chunk;  // the last load's OHEN UUIDs (their legacy claims drop)
// The table holds the save's counts: set by LoadBegin, or by the first game-side use (Seed), so a load that never
// called LoadBegin (no save port yet, or a save the port did not read) never overwrites the array's counts.
bool g_seeded = false;
// What the array held when the table last read or wrote it. Until the save port tells the table about loads, an array
// that differs (the game loaded another save, or a new game zeroed it) means the table is another save's: re-seed.
uint32_t g_arr = 0;
uint32_t g_shadow[kStockSlots] = {};

// Everything the table knows, put aside while a replay plays.
struct Held {
  std::vector<Entry> entries;
  std::unordered_map<ids::Uuid, size_t, ids::UuidHash> by_uuid;
  std::bitset<kStockSlots> legacy, own;
  std::vector<std::pair<uint32_t, ids::Uuid>> named, pending;
  std::unordered_set<ids::Uuid, ids::UuidHash> from_chunk;
  bool seeded = false;
  uint32_t arr = 0;
  uint32_t shadow[kStockSlots] = {};
};
std::unique_ptr<Held> g_held;  // (under g_mu)
std::unique_ptr<Held> g_released;  // the last Release's (under g_mu)

void Shadow(const uint8_t* base, uint32_t arr) {
  g_arr = arr;
  for (uint32_t r = 0; r < kStockSlots; ++r) g_shadow[r] = L(base, arr + r * 4);
}
bool Stale(const uint8_t* base, uint32_t arr) {
  if (!g_seeded || arr != g_arr) return true;
  for (uint32_t r = 0; r < kStockSlots; ++r)
    if (g_shadow[r] != L(base, arr + r * 4)) return true;
  return false;
}

Entry& Get(const ids::Uuid& u) {
  auto it = g_by_uuid.find(u);
  if (it != g_by_uuid.end()) return g_entries[it->second];
  g_by_uuid.emplace(u, g_entries.size());
  g_entries.push_back(Entry{u});
  return g_entries.back();
}
const Entry* Find(const ids::Uuid& u) {
  auto it = g_by_uuid.find(u);
  return it == g_by_uuid.end() ? nullptr : &g_entries[it->second];
}

// The last load left slot `r`'s count apart from the entry of `u`: it did not come with the save's chunk, or the save's
// number list names `u` at another number. (Never for a slot whose package is another one now: LoadMoved.)
bool OwnCount(uint32_t r, const ids::Uuid& u) {
  if (!g_own[r]) return false;
  if (!g_from_chunk.count(u)) return true;
  for (const auto& [slot, was] : g_named)
    if (was == u) return true;
  return false;
}

// The one slot an entry's total stands at: its enemy's first record. Its other records' slots are 0, so the slots of one
// enemy always add up to its kills, whoever reads or rewrites the array (a stock game, the save converter).
uint32_t Place(uint32_t r, const ids::Uuid& u) {
  uint32_t first = r;
  return g_res->index_of(u, &first) ? first : r;
}

// A legacy slot whose record now resolves is taken into the table (the proxy route's reading: the number is the
// record). Called under the lock, for a record below 256 with a UUID.
void Claim(const uint8_t* base, uint32_t arr, uint32_t r, const ids::Uuid& u) {
  if (r >= kStockSlots || !g_legacy[r]) return;
  g_legacy[r] = false;
  Entry& e = Get(u);
  const uint32_t k = L(base, arr + r * 4);
  const uint32_t total = OwnCount(r, u) ? (k > kKillCap ? kKillCap : k) + e.kills : k > e.kills ? k : e.kills;
  g_own[r] = false;
  e.kills = total > kKillCap ? kKillCap : total;
}

void ResetLocked() {
  g_entries.clear();
  g_by_uuid.clear();
  g_legacy.reset();
  g_own.reset();
  g_named.clear();
  g_moved.reset();
  g_pending.clear();
  g_from_chunk.clear();
  g_seeded = false;
}

// The table from the stock array: official records as entries, other non-zero slots kept as legacy.
void SeedLocked(const uint8_t* base, uint32_t arr) {
  ResetLocked();
  g_seeded = true;
  for (uint32_t r = 0; r < kStockSlots; ++r) {
    const uint32_t k = L(base, arr + r * 4);
    if (k == 0) continue;
    ids::Uuid u;
    if (g_res->official(r) && g_res->uuid_of(r, &u))
      Get(u).kills = k > kKillCap ? kKillCap : k;
    else
      g_legacy[r] = true;
  }
  Shadow(base, arr);
}

void RebuildLocked(uint8_t* base, uint32_t arr) {
  for (uint32_t r = 0; r < kStockSlots; ++r) {
    ids::Uuid u;
    const bool known = g_res->uuid_of(r, &u);
    // (a legacy slot whose record is known by now is counted first: a save written from here names its number, and a named
    // number's count is not read again beside an entry of its UUID)
    if (known) Claim(base, arr, r, u);
  }
  for (uint32_t r = 0; r < kStockSlots; ++r) {
    if (g_legacy[r]) continue;
    ids::Uuid u;
    if (!g_res->uuid_of(r, &u)) {
      // no record with a UUID at this index: zero, unless the count is the stock path's own (official, no registry)
      if (!g_res->official(r)) S(base, arr + r * 4, 0);
      continue;
    }
    const Entry* e = Find(u);
    S(base, arr + r * 4, e && Place(r, u) == r ? e->kills : 0);
  }
  Shadow(base, arr);
}

}  // namespace

void SetResolver(const Resolver* r) {
  std::lock_guard<std::mutex> lock(g_mu);
#if !defined(HOD_BESTIARY_NO_REGISTRY)
  g_res = r ? r : &kRegistry;
#else
  g_res = r;
#endif
}

void SetClock(uint32_t (*now)()) {
  std::lock_guard<std::mutex> lock(g_mu);
  g_now = now ? now : SystemNow;
}

uint32_t CountKill(uint8_t* base, uint32_t arr, uint32_t r, bool hard) {
  std::lock_guard<std::mutex> lock(g_mu);
  if (Stale(base, arr)) SeedLocked(base, arr);
  ids::Uuid u;
  if (r == 0xFFFFFFFFu || !g_res->uuid_of(r, &u)) {
    // no UUID: the stock count (below 256 only)
    if (r >= kStockSlots) return 0;
    uint32_t k = L(base, arr + r * 4) + 1;
    if (k > kKillCap) k = kKillCap;
    S(base, arr + r * 4, k);
    g_shadow[r] = k;
    if (!g_res->official(r)) g_legacy[r] = true;  // claimed by its UUID once the registry knows the record
    return k;
  }
  Claim(base, arr, r, u);
  const uint32_t at = Place(r, u);
  Claim(base, arr, at, u);  // (before its slot is written)
  Entry& e = Get(u);
  if (e.kills < kKillCap) ++e.kills;
  if (e.first_kill_time == 0) e.first_kill_time = g_now();
  e.flags |= kFlagSeen | (hard ? kFlagHard : 0);
  for (const uint32_t slot : {r, at}) {
    if (slot >= kStockSlots) continue;
    const uint32_t v = slot == at ? e.kills : 0;
    S(base, arr + slot * 4, v);
    g_shadow[slot] = v;
  }
  return e.kills;
}

uint32_t KillsOf(uint8_t* base, uint32_t arr, uint32_t r) {
  std::lock_guard<std::mutex> lock(g_mu);
  if (Stale(base, arr)) SeedLocked(base, arr);
  ids::Uuid u;
  if (r == 0xFFFFFFFFu || !g_res->uuid_of(r, &u)) return r < kStockSlots ? L(base, arr + r * 4) : 0;
  Claim(base, arr, r, u);
  const Entry* e = Find(u);
  return e ? e->kills : 0;
}

void MarkSeen(uint8_t* base, uint32_t arr, uint32_t r) {
  std::lock_guard<std::mutex> lock(g_mu);
  if (Stale(base, arr)) SeedLocked(base, arr);
  ids::Uuid u;
  if (r == 0xFFFFFFFFu || !g_res->uuid_of(r, &u)) return;
  Claim(base, arr, r, u);
  Get(u).flags |= kFlagSeen;
}

uint32_t FlagsOf(uint8_t* base, uint32_t arr, uint32_t r) {
  std::lock_guard<std::mutex> lock(g_mu);
  if (Stale(base, arr)) SeedLocked(base, arr);
  ids::Uuid u;
  if (r == 0xFFFFFFFFu || !g_res->uuid_of(r, &u)) return 0;
  Claim(base, arr, r, u);
  const Entry* e = Find(u);
  return e ? e->flags : 0;
}

namespace {
std::atomic<bool (*)()> g_show_seen{nullptr};
}
void SetShowSeenSource(bool (*source)()) { g_show_seen.store(source, std::memory_order_release); }
bool ShowSeen() {
  bool (*source)() = g_show_seen.load(std::memory_order_acquire);
  return source && source();
}

void LoadBegin(const uint8_t* base, uint32_t arr) {
  std::lock_guard<std::mutex> lock(g_mu);
  g_released.reset();
  g_held.reset();  // (another save: nothing of the last one comes back)
  SeedLocked(base, arr);
}

bool LoadChunk(const uint8_t* d, size_t n) {
  if (n % kOhenEntryBytes != 0) return false;
  std::lock_guard<std::mutex> lock(g_mu);
  for (size_t i = 0; i < n; i += kOhenEntryBytes) {
    ids::Uuid u;
    std::memcpy(u.b, d + i, 16);
    const uint32_t kills = BE(d + i + 16), flags = BE(d + i + 20), time = BE(d + i + 24);
    if (u.IsNil()) return false;
    g_from_chunk.insert(u);
    Entry& e = Get(u);
    uint32_t r = 0;
    const bool official = g_res->index_of(u, &r) && g_res->official(r);
    // official: the stock array may be newer (a run on stock since); a kill count only grows
    e.kills = official ? (kills > e.kills ? kills : e.kills) : kills;
    if (e.kills > kKillCap) e.kills = kKillCap;
    e.flags = flags;
    e.first_kill_time = time;
  }
  return true;
}

void LoadLegacy(uint32_t slot, const ids::Uuid& u) {
  std::lock_guard<std::mutex> lock(g_mu);
  if (slot >= kStockSlots || u.IsNil()) return;
  g_named.emplace_back(slot, u);
  if (!g_legacy[slot]) return;
  // the count is in the model's array, which LoadEnd reads
  g_legacy[slot] = false;
  g_pending.emplace_back(slot, u);
}

void LoadMoved(uint32_t slot) {
  std::lock_guard<std::mutex> lock(g_mu);
  if (slot < kStockSlots) g_moved[slot] = true;
}

void LoadEnd(uint8_t* base, uint32_t arr, bool numbered) {
  std::lock_guard<std::mutex> lock(g_mu);
  for (const auto& [slot, u] : g_pending) {
    // an OHEN entry of the UUID wins: the chunk and the stock block were written together, and the slot is only the
    // legacy reading of the same count (step 7: a byte with no matching chunk entry)
    if (g_from_chunk.count(u)) continue;
    Entry& e = Get(u);
    uint32_t k = L(base, arr + slot * 4);
    if (k > kKillCap) k = kKillCap;
    if (k > e.kills) e.kills = k;
  }
  g_pending.clear();
  g_own = g_legacy & ~g_moved;
  (void)numbered;  // unclaimed slots stay at their numbers either way (bestiary.h)
  RebuildLocked(base, arr);
}

void RebuildStock(uint8_t* base, uint32_t arr) {
  std::lock_guard<std::mutex> lock(g_mu);
  // a write before the table knows this array (no load port ran, or the game changed the array since): take the
  // array's counts first, so the rebuild cannot zero them
  if (Stale(base, arr)) SeedLocked(base, arr);
  RebuildLocked(base, arr);
}

std::vector<uint8_t> EncodeChunk() {
  std::lock_guard<std::mutex> lock(g_mu);
  std::vector<uint8_t> o;
  o.reserve(g_entries.size() * kOhenEntryBytes);
  for (const Entry& e : g_entries) {
    if (e.kills == 0 && e.flags == 0 && e.first_kill_time == 0) continue;
    o.insert(o.end(), e.uuid.b, e.uuid.b + 16);
    PutBE(&o, e.kills);
    PutBE(&o, e.flags);
    PutBE(&o, e.first_kill_time);
  }
  return o;
}

std::vector<Entry> Snapshot() {
  std::lock_guard<std::mutex> lock(g_mu);
  return g_entries;
}

size_t DormantCount() {
  std::lock_guard<std::mutex> lock(g_mu);
  size_t n = 0;
  for (const Entry& e : g_entries) {
    uint32_t r;
    if (!g_res->index_of(e.uuid, &r)) ++n;
  }
  return n;
}

void Hold() {
  std::lock_guard<std::mutex> lock(g_mu);
  g_released.reset();
  if (g_held) return;
  g_held = std::make_unique<Held>(
      Held{g_entries, g_by_uuid, g_legacy, g_own, g_named, g_pending, g_from_chunk, g_seeded, g_arr});
  std::memcpy(g_held->shadow, g_shadow, sizeof g_shadow);
}

namespace {
void Take(const Held& h) {  // (under g_mu)
  g_entries = h.entries;
  g_by_uuid = h.by_uuid;
  g_legacy = h.legacy;
  g_own = h.own;
  g_named = h.named;
  g_pending = h.pending;
  g_from_chunk = h.from_chunk;
  g_seeded = h.seeded;
  g_arr = h.arr;
  std::memcpy(g_shadow, h.shadow, sizeof g_shadow);
}
}  // namespace

void Release() {
  std::lock_guard<std::mutex> lock(g_mu);
  if (!g_held) return;
  Take(*g_held);
  g_released = std::move(g_held);
}

void ReleaseAgain() {
  std::lock_guard<std::mutex> lock(g_mu);
  if (g_released) Take(*g_released);
}

void ForgetReleased() {
  std::lock_guard<std::mutex> lock(g_mu);
  g_released.reset();
}

void Reset() {
  std::lock_guard<std::mutex> lock(g_mu);
  g_held.reset();
  g_released.reset();
  ResetLocked();
}

}  // namespace hod::bestiary
