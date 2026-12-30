// OpenHoD: the mods' item declarations (items_decl.h).
#include "items_decl.h"

#include <algorithm>
#include <cctype>
#include <cmath>

#include "../ids/json_min.h"
#include "items.h"
#include "items_shots.h"

namespace hod::items::decl {
namespace {

// The game's type table (0x821D4878 in the image, items.h): a static table, so its copy here gives a stock id's type.
constexpr uint32_t kStockTable[17] = {0, 1, 41, 51, 551, 1551, 1651, 1851, 1861, 2061, 2161, 2211, 2221, 2321, 7321,
                                      8321, 8331};

struct KindName {
  const char* name;
  uint32_t type;
  bool slot;  // "slot" is accepted (the skill kinds, types 5-12)
};
// (tools/hodlib/itemslots.py KINDS and SLOT_KINDS)
constexpr KindName kKinds[] = {
    {"weapon", 3, false},    {"armor", 4, false},    {"subweapon", 5, true}, {"soul", 6, true},
    {"darkmagic", 7, true},  {"spell", 8, true},     {"glyph", 9, true},     {"spirit", 10, true},
    {"beast", 11, true},     {"martial", 12, true},  {"consumable", 13, false}, {"special", 14, false},
};

std::vector<Decl> g_decls;  // sorted by id; set once at launch, read from the game thread after

}  // namespace

bool Parse(std::string_view text, std::vector<Decl>* out, std::vector<std::string>* log) {
  out->clear();
  hod::json::Value root;
  std::string err;
  if (!hod::json::Parse(text, &root, &err)) {
    log->push_back("items.json: not valid JSON (" + err + "): no item declarations");
    return false;
  }
  const hod::json::Value* ver = root.IsObject() ? root.Get("version") : nullptr;
  if (!ver || ver->type != hod::json::Value::Type::Number || ver->number != 1) {
    log->push_back("items.json: not version 1: no item declarations");
    return false;
  }
  const hod::json::Value* items = root.Get("items");
  if (!items) return true;
  if (!items->IsArray()) {
    log->push_back("items.json: \"items\" is not a list: no item declarations");
    return false;
  }
  for (size_t n = 0; n < items->items.size(); ++n) {
    const hod::json::Value& it = items->items[n];
    const std::string at = "items.json: items[" + std::to_string(n) + "]";
    if (!it.IsObject()) {
      log->push_back(at + ": not an object: left out");
      continue;
    }
    const hod::json::Value* slot = it.Get("slot");
    const hod::json::Value* shot = it.Get("shot");
    if (!slot && !shot) continue;  // (no declaration this row reads)
    const hod::json::Value* idv = it.Get("id");
    if (!idv || idv->type != hod::json::Value::Type::Number || idv->number < 1 || idv->number > 4294967295.0 ||
        std::floor(idv->number) != idv->number) {
      log->push_back(at + ": no valid \"id\": left out");
      continue;
    }
    const uint32_t id = static_cast<uint32_t>(idv->number);
    const std::string kind = it.Str("kind");
    const KindName* k = nullptr;
    for (const auto& c : kKinds)
      if (kind == c.name) k = &c;
    if (!k) {
      log->push_back(at + ": unknown kind \"" + kind + "\": left out");
      continue;
    }
    const Decoded d = Decode(kStockTable, id);
    if ((!d.ext && id >= kStockIdEnd) || d.type != k->type) {
      log->push_back(at + ": id " + std::to_string(id) + " is not a " + kind + ": left out");
      continue;
    }
    if (slot && !k->slot) {
      log->push_back(at + ": \"slot\" is for the skill kinds, not " + kind + ": left out");
      continue;
    }
    int32_t cat = kNone;
    if (slot && slot->IsString()) {
      if (slot->text == "skill") cat = kSkill;
      else if (slot->text == "special") cat = kSpecial;
      else if (slot->text == "enchant") cat = kEnchant;
    }
    if (slot && cat == kNone) {
      log->push_back(at + ": \"slot\" is \"skill\", \"special\" or \"enchant\": left out");
      continue;
    }
    int32_t shot_type = -1;
    std::string shot_file;
    if (shot) {
      shot_type = hod::items::shots::ShotTypeOf(k->type);
      const hod::json::Value* f = shot->IsObject() ? shot->Get("file") : nullptr;
      const hod::json::Value* t = shot->IsObject() ? shot->Get("type") : nullptr;
      shot_file = f && f->IsString() ? f->text : "";
      bool name_ok = shot_file.size() > 4 && shot_file.size() <= 200;
      for (char c : shot_file) name_ok = name_ok && (std::isalnum(static_cast<unsigned char>(c)) || c == '_' || c == '-' || c == '.');
      std::string low = shot_file;
      for (char& c : low) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
      name_ok = name_ok && low.rfind("dllshot", 0) == 0 && low.compare(low.size() - 4, 4, ".dll") == 0;
      if (shot_type < 0) {
        log->push_back(at + ": \"shot\" is for kinds with a shot launcher, not " + kind + ": left out");
        continue;
      }
      if (!name_ok) {
        log->push_back(at + ": \"shot\" needs \"file\": a dllshot*.dll name with no folder: left out");
        continue;
      }
      if (t && !(t->type == hod::json::Value::Type::Number && t->number == shot_type)) {
        log->push_back(at + ": \"shot\" type is not " + kind + "'s shot type " + std::to_string(shot_type) +
                       " (the game would never ask that key): left out");
        continue;
      }
    }
    bool dup = false;
    for (const auto& e : *out) dup = dup || e.id == id;
    if (dup) {
      log->push_back(at + ": id " + std::to_string(id) + " declared twice: the first is kept");
      continue;
    }
    out->push_back({id, cat, shot_type, shot_file});
  }
  return true;
}

void Set(const std::vector<Decl>& decls) {
  g_decls = decls;
  std::sort(g_decls.begin(), g_decls.end(), [](const Decl& a, const Decl& b) { return a.id < b.id; });
}

std::vector<hod::items::shots::Binding> ShotBindings(const std::vector<Decl>& decls) {
  std::vector<hod::items::shots::Binding> out;
  for (const Decl& d : decls)
    if (d.shot_type >= 0 && !d.shot_file.empty())
      out.push_back({static_cast<uint32_t>(d.shot_type), Decode(kStockTable, d.id).index, d.shot_file});
  return out;
}

int32_t SlotCategory(uint32_t id) {
  if (g_decls.empty()) return kNone;
  auto it = std::lower_bound(g_decls.begin(), g_decls.end(), id, [](const Decl& a, uint32_t v) { return a.id < v; });
  return (it != g_decls.end() && it->id == id) ? it->category : kNone;
}

}  // namespace hod::items::decl
