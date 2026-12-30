// OpenHoD: the character table as a roster (chars.h).
#include "chars.h"
#include "../guestaddr.h"

#include <algorithm>
#include <array>
#include <cstdio>
#include <cstring>
#include <string>

#include "../ids/registry.h"

namespace hod::chars {

namespace {

inline uint32_t L32(uint8_t* b, uint32_t a) {
  uint32_t v;
  std::memcpy(&v, ::hod::GuestAt(b, a), 4);
  return __builtin_bswap32(v);
}
inline void S32(uint8_t* b, uint32_t a, uint32_t v) {
  v = __builtin_bswap32(v);
  std::memcpy(::hod::GuestAt(b, a), &v, 4);
}

void (*g_log)(const char*) = nullptr;

template <typename... A>
void Log(const char* f, A... a) {
  if (!g_log) return;
  char buf[384];
  std::snprintf(buf, sizeof buf, f, a...);
  g_log(buf);
}

std::string Short(const Uuid& u) { return ids::Format(u).substr(0, 8); }

bool OfficialIdOf(const Uuid& u, uint32_t* id) {
  static const auto kOfficial = [] {  // (each is a hash to work out, and a message of a mod may name thousands of characters)
    std::array<Uuid, 17> all{};
    for (uint32_t n = 1; n <= 16; ++n)
      if (IsOfficialId(n)) all[n] = ids::OfficialUuid(ids::Kind::Character, n);
    return all;
  }();
  for (uint32_t n = 1; n <= 16; ++n)
    if (IsOfficialId(n) && kOfficial[n] == u) {
      *id = n;
      return true;
    }
  return false;
}

}  // namespace

void SetLogSink(void (*fn)(const char*)) { g_log = fn; }

uint32_t TableObject(uint8_t* base) { return L32(base, kTableGlobal); }

uint32_t RecordCount(uint8_t* base) {
  const uint32_t t = TableObject(base);
  if (!t) return 0;
  const uint32_t b = L32(base, t + kBegin), e = L32(base, t + kEnd);
  return e > b ? (e - b) / kRecBytes : 0;
}

uint32_t RecordId(uint8_t* base, uint32_t position) {
  const uint32_t t = TableObject(base);
  return L32(base, L32(base, t + kBegin) + position * kRecBytes);
}

int PositionOf(uint8_t* base, uint32_t id) {
  id = LookupId(base, id);
  const uint32_t n = RecordCount(base);
  for (uint32_t i = 0; i < n; ++i)
    if (RecordId(base, i) == id) return int(i);
  return -1;
}

void FollowTable(uint8_t* base) {
  if (!TableObject(base)) return;
  const uint32_t n = RecordCount(base);
  S32(base, kGameData + kListedCount, n - 1);  // (as the build's tail: count - 1, the last record hidden)
  FollowCurrent(base);  // (the wide position follows the current id: current.h)
}

// ---- the roster ----

void Roster::BeforeBuild(uint8_t* base) {
  std::lock_guard lock(mu_);
  const uint32_t t = TableObject(base);
  uint32_t lost = 0;
  for (const auto& rec : aside_) {
    const uint32_t e = t ? L32(base, t + kEnd) : 0, cap = t ? L32(base, t + kCapEnd) : 0;
    if (!t || !e || e + kRecBytes > cap) {
      ++lost;  // (its heap parts leak: never expected, the vector held these records)
      continue;
    }
    std::memcpy(base + e, rec.data(), kRecBytes);
    S32(base, t + kEnd, e + kRecBytes);
  }
  if (lost) Log("chars: %u record(s) set aside have no room in the table for its rebuild", lost);
  aside_.clear();
  // (the run id map stays through the rebuild: a UUID keeps its run id, and any thread may ask)
}

uint32_t Roster::AfterBuild(uint8_t* base, const UuidOfBuildId& uuid_of, const DefIdOfRecord& def_of,
                            const OnRunId& on_run) {
  uint32_t count = 0;
  bool changed = false;
  {
    std::lock_guard lock(mu_);
    const uint32_t t = TableObject(base);
    if (!t) return 0;
    built_ = true;
    const uint32_t first = L32(base, t + kBegin), n = RecordCount(base);
    struct Rec {
      uint32_t id;
      std::vector<uint8_t> bytes;
    };
    std::vector<Rec> keep;
    std::map<Uuid, Character> here;
    bool touched = false;  // (a declared record: without one the table stays byte for byte as the build left it)
    for (uint32_t p = 0; p < n; ++p) {
      const uint32_t at = first + p * kRecBytes, id = L32(base, at);
      Rec r{id, {base + at, base + at + kRecBytes}};
      if (id < kBuildIdFirst && !IsOfficialId(id) && (id < kSeatFirst || id > kSeatLast)) {
        // (no rows and no block: its row accesses would land in other save fields. table_build.h GetsBuildId keeps such a
        // record from coming here at all)
        Log("chars: the record with id %u is no character this game knows: not in the table", id);
        touched = true;
        aside_.push_back(std::move(r.bytes));
        continue;
      }
      if (id < kBuildIdFirst) {
        if (!IsOfficialId(id)) Log("chars: the record with id %u is in no package's declarations: as stock", id);
        keep.push_back(std::move(r));
        continue;
      }
      touched = true;
      Uuid u;
      if (!uuid_of || !uuid_of(id, &u) || u.IsNil() || here.count(u)) {
        Log("chars: a second record for a character, or a refused one (%s): not in the table", Short(u).c_str());
        aside_.push_back(std::move(r.bytes));
        continue;
      }
      const auto [it, fresh] = run_of_.emplace(u, RunIdAt(uint32_t(run_of_.size())));
      (void)fresh;
      r.id = it->second;
      if (on_run) on_run(r.id, u);
      here[u] = {r.id, def_of ? def_of(id) : id};
      keep.push_back(std::move(r));
    }
    if (touched) {
      std::stable_sort(keep.begin(), keep.end(), [](const Rec& a, const Rec& b) { return a.id < b.id; });
      uint32_t at = first, mask = 0;
      for (const Rec& r : keep) {
        std::memcpy(base + at, r.bytes.data(), kRecBytes);
        S32(base, at, r.id);
        if (r.id < 32) mask |= 1u << r.id;  // (the stock OR of a build id wraps: set again from the ids here)
        at += kRecBytes;
      }
      std::memset(base + at, 0, first + n * kRecBytes - at);
      S32(base, t + kEnd, at);
      S32(base, t + kIdMask, mask);
      FollowTable(base);
    }
    uint32_t official = 0;  // (a DLC character comes or goes with its DLC)
    for (uint32_t id = 1; id <= 16; ++id)
      if (IsOfficialId(id) && current_detail::RecordOf(base, id) >= 0) official |= 1u << id;
    changed = official != official_here_ || here.size() != here_.size() ||
              !std::equal(here.begin(), here.end(), here_.begin(),
                          [](const auto& a, const auto& b) { return a.first == b.first; });
    official_here_ = official;
    here_ = std::move(here);
    uuid_at_.clear();
    for (const auto& [u, c] : here_) uuid_at_[c.run] = u;
    count = uint32_t(here_.size());
    if (touched)
      Log("chars: table built: %u record(s), %u non-official installed, %zu set aside", RecordCount(base), count,
          aside_.size());
  }
  if (changed) {
    gen_.fetch_add(1, std::memory_order_acq_rel);
    std::function<void()> fn;
    {
      std::lock_guard lock(mu_);
      fn = on_change_;
    }
    if (fn) fn();
  }
  return count;
}

bool Roster::Lookup(const Uuid& u, uint32_t* run) const {
  if (OfficialIdOf(u, run)) return true;
  std::lock_guard lock(mu_);
  const auto it = here_.find(u);
  if (it == here_.end()) return false;
  *run = it->second.run;
  return true;
}

bool Roster::UuidOfRun(uint32_t run, Uuid* out) const {
  if (IsOfficialId(run)) {
    *out = ids::OfficialUuid(ids::Kind::Character, run);
    return true;
  }
  std::lock_guard lock(mu_);
  const auto it = uuid_at_.find(run);
  if (it == uuid_at_.end()) return false;
  *out = it->second;
  return true;
}

std::vector<std::pair<uint32_t, Uuid>> Roster::All() const {
  std::lock_guard lock(mu_);
  return {uuid_at_.begin(), uuid_at_.end()};
}

size_t Roster::AsideCount() const {
  std::lock_guard lock(mu_);
  return aside_.size();
}

bool Roster::DefIdOf(const Uuid& u, uint32_t* def_id) const {
  std::lock_guard lock(mu_);
  const auto it = here_.find(u);
  if (it == here_.end()) return false;
  *def_id = it->second.def_id;
  return true;
}

uint32_t Roster::SeatOfRun(uint32_t run) const {
  std::lock_guard lock(mu_);
  const auto it = uuid_at_.find(run);
  if (it == uuid_at_.end()) return 0;
  const uint32_t def = here_.at(it->second).def_id;
  return def >= kSeatFirst && def <= kSeatLast ? def : 0;
}

bool Roster::Built() const {
  std::lock_guard lock(mu_);
  return built_;
}

void Roster::NewLaunch() {
  {
    std::lock_guard lock(mu_);
    here_.clear();
    uuid_at_.clear();
    aside_.clear();
    official_here_ = 0;
    built_ = false;
  }
  gen_.fetch_add(1, std::memory_order_acq_rel);
}

void Roster::SetHidden(std::set<Uuid> hidden) {
  std::lock_guard lock(mu_);
  hidden_ = std::move(hidden);
}

bool Roster::Hidden(const Uuid& u) const {
  if (u == ids::OfficialUuid(ids::Kind::Character, 16)) return true;  // (Axe Armor)
  std::lock_guard lock(mu_);
  return hidden_.count(u) > 0;
}

void Roster::SetOnChange(std::function<void()> fn) {
  std::lock_guard lock(mu_);
  on_change_ = std::move(fn);
}

Roster& Global() {
  static Roster* s = new Roster();  // never destroyed: game and net threads may call in at exit
  return *s;
}

}  // namespace hod::chars
