// OpenHoD: items.json's "shot_of" (shotcopies.h).
#include "shotcopies.h"

#include <cmath>
#include <set>
#include <unordered_map>
#include <utility>

#include "../ids/json_min.h"
#include "../ids/registry.h"
#include "../ids/uuid.h"
#include "items.h"

namespace hod::items::shots {
namespace {

constexpr uint32_t kStockTable[17] = {0, 1, 41, 51, 551, 1551, 1651, 1851, 1861, 2061, 2161, 2211, 2221, 2321, 7321,
                                      8321, 8331};
constexpr uint32_t kWeaponType = 3;
constexpr const char* kKinds[17] = {nullptr, nullptr, nullptr, "weapon", nullptr, "subweapon", "soul", "darkmagic",
                                    "spell", "glyph", "spirit", "beast", nullptr, nullptr, nullptr, nullptr, nullptr};

// The official items of one type by UUID, worked out once for each type a copy names.
using Officials = std::unordered_map<std::string, uint32_t>;
const Officials& OfficialsOf(uint32_t type, std::unordered_map<uint32_t, Officials>* all) {
  const auto [it, made] = all->try_emplace(type);
  if (made)
    for (uint32_t id = kStockTable[type]; id < kStockTable[type + 1]; ++id)
      if (ids::IsOfficial(ids::Kind::Item, id))
        it->second.emplace(ids::Format(ids::OfficialUuid(ids::Kind::Item, id)), id - kStockTable[type]);
  return it->second;
}

bool IsGlyphWeapon(uint32_t index) {
  for (uint32_t g : kGlyphWeapons)
    if (g == index) return true;
  return false;
}

}  // namespace

bool ParseCopies(std::string_view text, std::vector<Copy>* out, std::vector<std::string>* log) {
  out->clear();
  hod::json::Value root;
  std::string err;
  if (!hod::json::Parse(text, &root, &err) || !root.IsObject()) return false;  // (items_decl logs the file's state)
  const hod::json::Value* ver = root.Get("version");
  if (!ver || ver->type != hod::json::Value::Type::Number || ver->number != 1) return false;
  const hod::json::Value* items = root.Get("items");
  if (!items || !items->IsArray()) return true;
  std::unordered_map<uint32_t, Officials> officials;
  std::set<std::pair<uint32_t, uint32_t>> seen;
  for (size_t n = 0; n < items->items.size(); ++n) {
    const hod::json::Value& it = items->items[n];
    const hod::json::Value* s = it.IsObject() ? it.Get("shot_of") : nullptr;
    if (!s || it.Get("shot")) continue;
    const std::string at = "items.json: items[" + std::to_string(n) + "]";
    const hod::json::Value* idv = it.Get("id");
    if (!idv || idv->type != hod::json::Value::Type::Number || idv->number < 1 || idv->number > 4294967295.0 ||
        std::floor(idv->number) != idv->number) {
      log->push_back(at + ": no valid \"id\": its \"shot_of\" is left out");
      continue;
    }
    const uint32_t id = static_cast<uint32_t>(idv->number);
    const Decoded d = Decode(kStockTable, id);
    const int32_t shot = d.type == kWeaponType ? static_cast<int32_t>(kWeaponShot) : ShotTypeOf(d.type);
    if (shot < 0 || d.type >= 16 || !kKinds[d.type] || it.Str("kind") != kKinds[d.type] || (!d.ext && id >= kStockIdEnd)) {
      log->push_back(at + ": \"shot_of\" is for skills and glyph weapons (id " + std::to_string(id) + "): left out");
      continue;
    }
    ids::Uuid u;
    const Officials& of = OfficialsOf(d.type, &officials);
    const auto original = s->IsString() && ids::Parse(s->text, &u) ? of.find(ids::Format(u)) : of.end();
    if (original == of.end() || (d.type == kWeaponType && !IsGlyphWeapon(original->second))) {
      log->push_back(at + (d.type == kWeaponType
                               ? ": \"shot_of\" is the UUID of one of Shanoa's four glyph weapons: left out"
                               : std::string(": \"shot_of\" is the UUID of one of the game's items of the kind ") +
                                     kKinds[d.type] + ": left out"));
      continue;
    }
    if (d.index == original->second) continue;  // (the item itself)
    if (!seen.insert({d.type, d.index}).second) {
      log->push_back(at + ": \"shot_of\" twice: the first is kept");
      continue;
    }
    out->push_back({static_cast<uint32_t>(shot), d.index, original->second});
  }
  return true;
}

}  // namespace hod::items::shots
