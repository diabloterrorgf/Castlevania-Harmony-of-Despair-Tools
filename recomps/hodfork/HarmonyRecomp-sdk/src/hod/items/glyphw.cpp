// OpenHoD: glyph or plain, the rule for mods' weapons on Shanoa (glyphw.h).
#include "glyphw.h"

#include <cmath>

#include "../ids/json_min.h"
#include "items.h"

namespace hod::items::glyphw {
namespace {

constexpr uint32_t kStockTable[17] = {0, 1, 41, 51, 551, 1551, 1651, 1851, 1861, 2061, 2161, 2211, 2221, 2321, 7321,
                                      8321, 8331};
constexpr uint32_t kWeaponType = 3;

Data g_data;  // set once at launch; read from the game's threads after

}  // namespace

bool Parse(std::string_view text, Data* out, std::vector<std::string>* log) {
  *out = Data();
  hod::json::Value root;
  std::string err;
  if (!hod::json::Parse(text, &root, &err) || !root.IsObject()) return false;  // (items_decl logs the file's state)
  const hod::json::Value* ver = root.Get("version");
  if (!ver || ver->type != hod::json::Value::Type::Number || ver->number != 1) return false;
  const hod::json::Value* items = root.Get("items");
  if (!items || !items->IsArray()) return true;
  for (size_t n = 0; n < items->items.size(); ++n) {
    const hod::json::Value& it = items->items[n];
    const hod::json::Value* g = it.IsObject() ? it.Get("glyph") : nullptr;
    if (!g) continue;
    const std::string what = "\"glyph\"";
    const std::string at = "items.json: items[" + std::to_string(n) + "]";
    const hod::json::Value* idv = it.Get("id");
    if (!idv || idv->type != hod::json::Value::Type::Number || idv->number < 1 || idv->number > 4294967295.0 ||
        std::floor(idv->number) != idv->number) {
      log->push_back(at + ": no valid \"id\": its " + what + " is left out");
      continue;
    }
    const uint32_t id = static_cast<uint32_t>(idv->number);
    const Decoded d = Decode(kStockTable, id);
    if (it.Str("kind") != "weapon" || d.type != kWeaponType || (!d.ext && id >= kStockIdEnd)) {
      log->push_back(at + ": " + what + " is for weapons (id " + std::to_string(id) + "): left out");
      continue;
    }
    if (g->type != hod::json::Value::Type::Bool) {
      log->push_back(at + ": \"glyph\" is true or false: left out");
      continue;
    }
    bool dup = false;
    for (const auto& e : out->glyph) dup = dup || e.first == id;
    if (dup) {
      log->push_back(at + ": id " + std::to_string(id) + " has a \"glyph\" twice: the first is kept");
      continue;
    }
    out->glyph.emplace_back(id, g->boolean);
  }
  return true;
}

void Set(Data data) { g_data = std::move(data); }

int Declared(uint32_t id) {
  for (const auto& [i, g] : g_data.glyph)
    if (i == id) return g ? 1 : 0;
  return -1;
}

Class ClassOf(const Facts& f) {
  if (f.official) return Class::kStock;
  if (f.declared >= 0) return f.declared ? Class::kGlyph : Class::kPlain;
  if (!f.has_row) return Class::kStock;
  return f.row_class == kGlyphClass && !f.has_files && f.sprite == kNoSprite ? Class::kGlyph : Class::kPlain;
}

uint32_t AsIndex(Class c, uint32_t index, uint32_t plain) {
  return c == Class::kGlyph ? kAsGlyph : c == Class::kPlain ? plain : index;
}

}  // namespace hod::items::glyphw
