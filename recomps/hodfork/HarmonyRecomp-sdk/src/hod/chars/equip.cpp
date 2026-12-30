// OpenHoD: which items a non-official character may use, by its declaration (equip.h).
#include "equip.h"

#include <atomic>
#include <memory>
#include <mutex>
#include <utility>

#include "chars.h"

namespace hod::chars::equip {

Rule RuleFrom(const ids::EquipsDecl& d, std::string* why) {
  Rule r;
  r.items.insert(d.items.begin(), d.items.end());
  r.kinds = d.kinds;
  if (d.has_like) {
    for (uint32_t n = 1; n <= 16; ++n)
      if (IsOfficialId(n) && ids::OfficialUuid(ids::Kind::Character, n) == d.like) r.like_id = n;
    if (!r.like_id && why) *why = "\"like\" " + ids::Format(d.like) + " is not an official character: ignored";
  }
  return r;
}

bool AllowedByMask(const Rule& r, uint32_t type, uint32_t mask, bool item_listed) {
  if (item_listed) return true;
  if (type < 32 && (r.kinds >> type) & 1u) return true;
  return r.like_id != 0 && ((mask >> (r.like_id - 1)) & 1u) != 0;
}

bool AllowedRestricted(const Rule& r, uint32_t type, uint32_t index, bool item_listed) {
  if (index != kRestrictedIndex) return true;  // (as the game: every other consumable is for everyone)
  if (item_listed) return true;
  if (type < 32 && (r.kinds >> type) & 1u) return true;
  return r.like_id == kRestrictedIdA || r.like_id == kRestrictedIdB;
}

namespace {

std::atomic<RunUuidFn> g_run_uuid{nullptr};
std::atomic<ItemUuidFn> g_item_uuid{nullptr};
std::atomic<SeatFn> g_seat{nullptr};
std::atomic<void (*)(const char*)> g_log{nullptr};
std::mutex g_mu;
std::shared_ptr<const std::map<Uuid, Rule>> g_rules;
std::set<Uuid> g_told;  // the characters the "no equips" line was written for

std::shared_ptr<const std::map<Uuid, Rule>> Rules() {
  std::lock_guard<std::mutex> lk(g_mu);
  return g_rules;
}

// The rule of the character with run id `id` (null: it declares no "equips").
std::shared_ptr<const std::map<Uuid, Rule>> RulesFor(uint32_t id, const Rule** rule) {
  *rule = nullptr;
  const RunUuidFn run_uuid = g_run_uuid.load(std::memory_order_acquire);
  Uuid u;
  if (!run_uuid || !run_uuid(id, &u)) return nullptr;
  std::shared_ptr<const std::map<Uuid, Rule>> rules = Rules();
  if (!rules) return nullptr;
  const auto it = rules->find(u);
  if (it == rules->end()) return nullptr;
  *rule = &it->second;
  return rules;  // (keeps the rule alive while the caller reads it)
}

uint32_t SeatOf(uint32_t id) {
  const SeatFn seat = g_seat.load(std::memory_order_acquire);
  const uint32_t s = seat ? seat(id) : 0;
  return s >= kSeatFirst && s <= kSeatLast ? s : 0;
}

// A character with neither "equips" nor a seat: one line for each.
void TellNoEquips(uint32_t id) {
  const RunUuidFn run_uuid = g_run_uuid.load(std::memory_order_acquire);
  const auto log = g_log.load(std::memory_order_acquire);
  Uuid u;
  if (!log || !run_uuid || !run_uuid(id, &u)) return;
  {
    std::lock_guard<std::mutex> lk(g_mu);
    if (!g_told.insert(u).second) return;
  }
  log(("chars: " + ids::Format(u) + " declares no \"equips\" in its package's openhod_ids.json and has no Mod Loader "
       "seat: it can use only the items every character can").c_str());
}

bool Listed(const Rule& r, uint32_t item) {
  if (r.items.empty()) return false;
  const ItemUuidFn item_uuid = g_item_uuid.load(std::memory_order_acquire);
  Uuid u;
  return item_uuid && item_uuid(item, &u) && r.items.count(u) != 0;
}

}  // namespace

void SetResolvers(RunUuidFn run_uuid, ItemUuidFn item_uuid, SeatFn seat_of_run) {
  g_run_uuid.store(run_uuid, std::memory_order_release);
  g_item_uuid.store(item_uuid, std::memory_order_release);
  g_seat.store(seat_of_run, std::memory_order_release);
}

void SetLogSink(void (*fn)(const char*)) { g_log.store(fn, std::memory_order_release); }

void SetRules(std::map<Uuid, Rule> rules) {
  auto p = std::make_shared<const std::map<Uuid, Rule>>(std::move(rules));
  std::lock_guard<std::mutex> lk(g_mu);
  g_rules = std::move(p);
  g_told.clear();
}

size_t RuleCount() {
  std::lock_guard<std::mutex> lk(g_mu);
  return g_rules ? g_rules->size() : 0;
}

uint32_t LikeIdOf(const Uuid& character) {
  const auto rules = Rules();
  if (!rules) return 0;
  const auto it = rules->find(character);
  return it == rules->end() ? 0 : it->second.like_id;
}

bool DecideMask(uint32_t id, uint32_t type, uint32_t item, uint32_t mask, bool* allow) {
  if (!IsRosterId(id)) return false;
  const Rule* r;
  const auto keep = RulesFor(id, &r);
  if (r) {
    *allow = AllowedByMask(*r, type, mask, Listed(*r, item));
  } else if (const uint32_t seat = SeatOf(id)) {
    *allow = ((mask >> (seat - 1)) & 1u) != 0;
  } else {
    *allow = false;
    TellNoEquips(id);
  }
  return true;
}

bool DecideRestricted(uint32_t id, uint32_t type, uint32_t item, uint32_t index, bool* allow) {
  if (!IsRosterId(id)) return false;
  const Rule* r;
  const auto keep = RulesFor(id, &r);
  *allow = AllowedRestricted(r ? *r : Rule{}, type, index, r && Listed(*r, item));  // (no rule: as no "like", a seat too)
  return true;
}

// ---- the game's own characters ----

namespace {

std::atomic<uint32_t> g_added_ids{0};  // bit id: the character has an entry (none: the questions cost this one load)
std::shared_ptr<const std::map<uint32_t, Added>> g_added;  // (g_mu)

std::shared_ptr<const std::map<uint32_t, Added>> AddedFor(uint32_t id) {
  if (id >= 32 || !((g_added_ids.load(std::memory_order_acquire) >> id) & 1u)) return nullptr;
  std::lock_guard<std::mutex> lk(g_mu);
  return g_added && g_added->count(id) ? g_added : nullptr;
}

}  // namespace

std::map<uint32_t, Added> GameAddedFrom(const std::vector<ids::GameCharacterDecl>& decls,
                                        std::vector<std::string>* log) {
  std::map<uint32_t, Added> out;
  std::set<std::string> unknown;
  for (const auto& d : decls) {
    uint32_t id = 0;
    for (uint32_t n = 1; n <= 16 && !id; ++n)
      if (IsOfficialId(n) && ids::OfficialUuid(ids::Kind::Character, n) == d.uuid) id = n;
    if (!id) {
      if (log) log->push_back("game_characters: " + ids::Format(d.uuid) + " is not an official character: ignored");
      continue;
    }
    Added& a = out[id];
    a.items.insert(d.equips.items.begin(), d.equips.items.end());
    a.kinds |= d.equips.kinds;
    for (const std::string& name : d.rows) {
      uint32_t n = 0;
      while (n < kRowCount && name != kRowNames[n]) ++n;
      if (n < kRowCount)
        a.rows |= 1u << n;
      else if (unknown.insert(name).second && log)
        log->push_back("game_characters: there is no equipment row \"" + name + "\": ignored");
    }
  }
  return out;
}

void SetGameAdded(std::map<uint32_t, Added> added) {
  uint32_t mask = 0;
  for (const auto& [id, a] : added)
    if (IsOfficialId(id)) mask |= 1u << id;
  auto p = std::make_shared<const std::map<uint32_t, Added>>(std::move(added));
  {
    std::lock_guard<std::mutex> lk(g_mu);
    g_added = std::move(p);
  }
  g_added_ids.store(mask, std::memory_order_release);
}

bool GameAdds(uint32_t id, uint32_t type, uint32_t item) {
  const auto added = AddedFor(id);
  if (!added) return false;
  const Added& a = added->find(id)->second;
  if (type < 32 && (a.kinds >> type) & 1u) return true;
  if (a.items.empty()) return false;
  const ItemUuidFn item_uuid = g_item_uuid.load(std::memory_order_acquire);
  Uuid u;
  return item_uuid && item_uuid(item, &u) && a.items.count(u) != 0;
}

uint32_t GameRows(uint32_t id) {
  const auto added = AddedFor(id);
  return added ? added->find(id)->second.rows : 0;
}

uint32_t SwitchRowsOn(uint32_t id, uint8_t* record) {
  const uint32_t rows = GameRows(id);
  for (uint32_t n = 0; n < kRowCount; ++n)
    if ((rows >> n) & 1u) record[kRecordRowsAt + n] = 1;
  return rows;
}

}  // namespace hod::chars::equip
