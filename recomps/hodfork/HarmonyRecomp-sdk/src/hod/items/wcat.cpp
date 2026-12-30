// OpenHoD: weapon category pages with the mods' categories (wcat.h).
#include "wcat.h"

#include <algorithm>
#include <cmath>
#include <mutex>

#include "../ids/json_min.h"
#include "items.h"
#include "wcat_page.h"

namespace hod::items::wcat {
namespace {

// [code] sub_823E0A98's stack table: page -> category (22 words; pages 0-2 and 21 give 0)
constexpr uint32_t kPageCategory[22] = {0, 0, 0, 4, 5, 2, 6, 1, 7, 9, 18, 8, 10, 11, 12, 14, 17, 19, 15, 16, 20, 0};
constexpr uint32_t kStockTable[17] = {0, 1, 41, 51, 551, 1551, 1651, 1851, 1861, 2061, 2161, 2211, 2221, 2321, 7321,
                                      8321, 8331};
constexpr uint32_t kWeaponType = 3;
constexpr size_t kMaxName = 60;

std::mutex g_mu;
Data g_data;  // set once at launch; read from the game thread after

bool StockPaged(double c) {
  for (uint32_t p = kFirstCategoryPage; p <= kLastStockPage; ++p)
    if (kPageCategory[p] == c) return true;
  return false;
}

bool NameOk(const std::string& s) {
  if (s.empty() || s.size() > kMaxName) return false;
  for (unsigned char c : s)
    if (c < 0x20 || c == 0x7F) return false;
  return true;
}

}  // namespace

bool Parse(std::string_view text, Data* out, std::vector<std::string>* log) {
  *out = Data();
  hod::json::Value root;
  std::string err;
  if (!hod::json::Parse(text, &root, &err) || !root.IsObject()) return false;  // (items_decl logs the file's state)
  const hod::json::Value* ver = root.Get("version");
  if (!ver || ver->type != hod::json::Value::Type::Number || ver->number != 1) return false;
  if (const hod::json::Value* cats = root.Get("weapon_categories")) {
    if (!cats->IsArray()) {
      log->push_back("items.json: \"weapon_categories\" is not a list: no mod weapon categories");
    } else {
      for (size_t n = 0; n < cats->items.size(); ++n) {
        const hod::json::Value& c = cats->items[n];
        const std::string at = "items.json: weapon_categories[" + std::to_string(n) + "]";
        const std::string name = c.IsObject() ? c.Str("name") : "";
        if (!NameOk(name)) {
          log->push_back(at + ": needs \"name\": 1-60 bytes, no control characters: left out");
          continue;
        }
        if (std::find(out->categories.begin(), out->categories.end(), name) != out->categories.end()) {
          log->push_back(at + ": \"" + name + "\" declared twice: the first is kept");
          continue;
        }
        out->categories.push_back(name);
      }
    }
  }
  if (const hod::json::Value* items = root.Get("items"); items && items->IsArray()) {
    for (size_t n = 0; n < items->items.size(); ++n) {
      const hod::json::Value& it = items->items[n];
      const hod::json::Value* mc = it.IsObject() ? it.Get("menu_category") : nullptr;
      if (!mc) continue;
      const std::string at = "items.json: items[" + std::to_string(n) + "]";
      const hod::json::Value* idv = it.Get("id");
      if (!idv || idv->type != hod::json::Value::Type::Number || idv->number < 1 || idv->number > 4294967295.0 ||
          std::floor(idv->number) != idv->number) {
        log->push_back(at + ": no valid \"id\": its \"menu_category\" is left out");
        continue;
      }
      const uint32_t id = static_cast<uint32_t>(idv->number);
      const Decoded d = Decode(kStockTable, id);
      if (it.Str("kind") != "weapon" || d.type != kWeaponType || (!d.ext && id >= kStockIdEnd)) {
        log->push_back(at + ": \"menu_category\" is for weapons (id " + std::to_string(id) + "): left out");
        continue;
      }
      int32_t cat = kNone;
      if (mc->type == hod::json::Value::Type::Number && std::floor(mc->number) == mc->number && StockPaged(mc->number)) {
        cat = static_cast<int32_t>(mc->number);
      } else if (mc->IsString()) {
        auto f = std::find(out->categories.begin(), out->categories.end(), mc->text);
        if (f != out->categories.end()) cat = static_cast<int32_t>(kModCategoryBase + (f - out->categories.begin()));
      }
      if (cat == kNone) {
        log->push_back(at + ": \"menu_category\" is a stock category with a page (1, 2, 4-12, 14-20) or the name of "
                            "one of \"weapon_categories\": left out");
        continue;
      }
      bool dup = false;
      for (const auto& e : out->items) dup = dup || e.first == id;
      if (dup) {
        log->push_back(at + ": id " + std::to_string(id) + " has a \"menu_category\" twice: the first is kept");
        continue;
      }
      out->items.emplace_back(id, cat);
    }
  }
  if (const hod::json::Value* lay = root.Get("layouts"); lay && lay->IsArray()) {
    for (size_t n = 0; n < lay->items.size(); ++n) {
      const hod::json::Value& e = lay->items[n];
      const hod::json::Value* p = e.IsObject() ? e.Get("pages") : nullptr;
      if (!p) continue;
      const std::string at = "items.json: layouts[" + std::to_string(n) + "]";
      ids::Uuid ch;
      if (!ids::Parse(e.Str("character"), &ch) || ch.IsNil()) continue;  // (sets.cpp logs the entry)
      if (!p->IsString() || p->text != "weapon_categories") {
        log->push_back(at + ": \"pages\" is \"weapon_categories\": ignored");
        continue;
      }
      out->paged.insert(ch);
    }
  }
  return true;
}

void Set(Data data) {
  std::sort(data.items.begin(), data.items.end());
  std::lock_guard lock(g_mu);
  g_data = std::move(data);
  const uint32_t n = static_cast<uint32_t>(g_data.categories.size());
  page_detail::g_mod_end = n ? kModPageBase + n : 0;
}

bool Any() {
  std::lock_guard lock(g_mu);
  return !g_data.Empty();
}

uint32_t ModCount() {
  std::lock_guard lock(g_mu);
  return static_cast<uint32_t>(g_data.categories.size());
}

bool IsModPage(uint32_t page) { return page >= kModPageBase && page - kModPageBase < ModCount(); }

uint32_t PageCategory(uint32_t page) {
  if (IsModPage(page)) return kModCategoryBase + (page - kModPageBase);
  return page < 22 ? kPageCategory[page] : 0;
}

const std::string* ModPageName(uint32_t page) {
  if (!IsModPage(page)) return nullptr;
  std::lock_guard lock(g_mu);
  return &g_data.categories[page - kModPageBase];  // (set once at launch: the string stays)
}

uint32_t PageBound(uint32_t page) { return IsModPage(page) ? kLastStockPage : page; }

int32_t MenuCategory(uint32_t id) {
  std::lock_guard lock(g_mu);
  if (g_data.items.empty()) return kNone;
  auto it = std::lower_bound(g_data.items.begin(), g_data.items.end(), std::make_pair(id, INT32_MIN));
  return (it != g_data.items.end() && it->first == id) ? it->second : kNone;
}

std::vector<uint32_t> ExtraPages(uint32_t row, bool stock_gate, bool paged) {
  std::vector<uint32_t> out;
  if (row >= 2 || !(stock_gate || paged)) return out;
  if (!stock_gate)
    for (uint32_t p = kFirstCategoryPage; p <= kLastStockPage; ++p) out.push_back(p);
  for (uint32_t k = 0, n = ModCount(); k < n; ++k) out.push_back(kModPageBase + k);
  return out;
}

std::set<uint32_t> ModPagesOf(const std::vector<uint32_t>& ids) {
  std::set<uint32_t> out;
  for (uint32_t id : ids)
    if (const int32_t c = MenuCategory(id); c >= static_cast<int32_t>(kModCategoryBase))
      out.insert(kModPageBase + (static_cast<uint32_t>(c) - kModCategoryBase));
  return out;
}

bool Paged(const ids::Uuid& character) {
  std::lock_guard lock(g_mu);
  return g_data.paged.count(character) != 0;
}

}  // namespace hod::items::wcat
