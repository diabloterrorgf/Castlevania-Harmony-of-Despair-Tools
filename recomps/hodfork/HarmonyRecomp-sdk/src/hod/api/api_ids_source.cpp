// OpenHoD game API 6: the IdsSource over the identity registry (src/hod/ids/registry.h) and the Compendium table
// (src/hod/bestiary.h). Characters come from the roster (src/hod/chars/chars.h): the registry holds only the official
// ones, a mod character's index is its run id. No game calls: the record map walk reads through the API's guest reader.
#include <algorithm>
#include <mutex>

#include "../bestiary.h"
#include "../chars/chars.h"
#include "../chars/notinstalled.h"
#include "../ids/registry.h"
#include "api_ext.h"

namespace hod::api {

namespace {

using ids::Kind;
using ids::Uuid;

bool KindOk(int kind) { return kind >= 0 && kind < kIdKindCount; }

int Lookup(int kind, const std::string& text, uint32_t* index) {
  Uuid u;
  if (!ids::Parse(text, &u)) return -1;
  if (!KindOk(kind)) return 0;
  if (static_cast<Kind>(kind) == Kind::Character) return chars::Global().Lookup(u, index) ? 1 : 0;
  return ids::IndexOf(static_cast<Kind>(kind), u, index) ? 1 : 0;
}

bool UuidOf(int kind, uint32_t index, std::string* out) {
  if (!KindOk(kind)) return false;
  Uuid u;
  if (static_cast<Kind>(kind) == Kind::Character ? !chars::Global().UuidOfRun(index, &u) && !chars::notinstalled::UuidOf(index, &u)
                                                : !ids::UuidOf(static_cast<Kind>(kind), index, &u))
    return false;
  *out = ids::Format(u);
  return true;
}

bool Canon(const std::string& text, std::string* out) {
  Uuid u;
  if (!ids::Parse(text, &u)) return false;
  *out = ids::Format(u);
  return true;
}

std::vector<IdEntry> List() {
  std::vector<IdEntry> out;
  for (const ids::Entry& e : ids::Current()->NonOfficial()) {
    IdEntry i;
    i.kind = static_cast<int>(e.kind);
    i.index = e.number;
    i.uuid = ids::Format(e.uuid);
    i.unstable = e.unstable;
    out.push_back(std::move(i));
  }
  // (the mod characters in the table, at their kind's place in the order)
  std::vector<IdEntry> mods;
  for (const auto& [run, u] : chars::Global().All()) mods.push_back({static_cast<int>(Kind::Character), run, ids::Format(u), false});
  const auto at = std::find_if(out.begin(), out.end(),
                               [](const IdEntry& e) { return e.kind > static_cast<int>(Kind::Character); });
  out.insert(at, mods.begin(), mods.end());
  return out;
}

uint64_t Hash() { return ids::Current()->Hash(); }
bool RecordsKnown() { return ids::Current()->RecordsKnown(); }
std::vector<std::string> Conflicts() { return ids::Current()->Conflicts(); }

std::vector<BestiaryEntry> Bestiary() {
  const auto table = ids::Current();
  std::vector<BestiaryEntry> out;
  for (const bestiary::Entry& e : bestiary::Snapshot()) {
    BestiaryEntry b;
    b.uuid = ids::Format(e.uuid);
    b.kills = e.kills;
    b.flags = e.flags;
    b.first_kill_time = e.first_kill_time;
    b.resolved = table->IndexOf(Kind::Enemy, e.uuid, &b.record);
    out.push_back(std::move(b));
  }
  return out;
}

std::vector<std::pair<uint32_t, std::string>> Records(const GuestRead& read) {
  std::vector<ids::LoadedRecord> recs;
  std::string why;
  std::vector<std::pair<uint32_t, std::string>> out;
  if (!ids::ReadRecordMap(read, &recs, &why)) return out;
  for (auto& r : recs) out.emplace_back(r.index, std::move(r.name));
  return out;
}

IdsSource g_source;
std::once_flag g_once;

}  // namespace

const IdsSource* RegistryIdsSource(size_t (*dormant_items)(), size_t (*dormant_equips)()) {
  std::call_once(g_once, [&] {
    g_source.lookup = &Lookup;
    g_source.uuid_of = &UuidOf;
    g_source.canon = &Canon;
    g_source.list = &List;
    g_source.hash = &Hash;
    g_source.records_known = &RecordsKnown;
    g_source.conflicts = &Conflicts;
    g_source.bestiary = &Bestiary;
    g_source.dormant_items = dormant_items;
    g_source.dormant_equips = dormant_equips;
    g_source.records = &Records;
  });
  return &g_source;
}

}  // namespace hod::api
