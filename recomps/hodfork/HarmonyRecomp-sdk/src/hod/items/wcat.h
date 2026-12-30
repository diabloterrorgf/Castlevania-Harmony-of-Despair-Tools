// OpenHoD: weapon category pages in the equipment menu, with categories mods declare (HoD Map Editor
// docs/research/OPENHOD_MOVE_SLOTS.md §4.4a (b); row T-recomp-fork-moveslots-menus).
//
// [code] The hand rows (0-1) of the equipment menu have pages 3-20, one per weapon category (sub_823E0A98: page ->
// category, sub_823E0B50: the page's name, sub_8246C700: a weapon's category from its param-table-150 row), stock only
// for characters 1-2. sub_8246C700 stays as it is: player code reads it too, so a category number the game doesn't
// know never comes out of it. The menu gets its own lookup instead (MenuCategory), used by the menu's walks
// (gen_items_walks.py CALL: the page test sub_823E0D30, the sort key sub_823E0638, the page apply sub_823EB2E0 and its
// copies sub_823FCF38 / sub_8243C050).
//
// hodmods\items.json (the Mod Loader's, OPENHOD_MOVE_SLOTS.md §4.2):
//   "weapon_categories": [{"name": "Scythes"}, ...]       new categories, in this order (any number)
//   "items": [{"id": <weapon id>, "kind": "weapon", "menu_category": 4 | "Scythes"}]
//            the page a weapon is listed under: a stock category that has a page, or a declared category's name;
//            the weapon's own row (its moves) is unchanged
//   "layouts": [{"character": uuid, "pages": "weapon_categories"}]
//            a character other than 1-2 gets the category pages on its hand rows too
// Mod category k is page kModPageBase + k and category kModCategoryBase + k: past every stock page (0-22, the names
// sub_823E0B50 knows) and every stock category (0-20). The save keeps the chosen page in one byte (model +9528): a page
// past 255 opens like any other, and is remembered as the first page (wcat_page.h).
//
// No SDK headers: unit-tested natively (src/hod/tests/test_wcat.cpp).
#pragma once

#include <cstdint>
#include <set>
#include <string>
#include <string_view>
#include <vector>

#include "../ids/uuid.h"

namespace hod::items::wcat {

inline constexpr int32_t kNone = -1;
inline constexpr uint32_t kFirstCategoryPage = 3, kLastStockPage = 20;  // the stock category pages
inline constexpr uint32_t kStockPageBound = 21;  // sub_823EB2E0's `cmplwi 21`: a page at or past it resets to 0
inline constexpr uint32_t kModPageBase = 32;
inline constexpr uint32_t kModCategoryBase = 64;

struct Data {
  std::vector<std::string> categories;           // the mods' categories, k = index
  std::vector<std::pair<uint32_t, int32_t>> items;  // weapon id -> menu category (sorted by id after Set)
  std::set<ids::Uuid> paged;                     // characters with "pages": "weapon_categories"
  bool Empty() const { return categories.empty() && items.empty() && paged.empty(); }
};

// Parses items.json's text. Bad entries are left out with a line in *log; a file that isn't valid JSON or version 1
// gives false (nothing declared).
bool Parse(std::string_view text, Data* out, std::vector<std::string>* log);

// Sets the declarations this start uses. Called once at launch, before the game runs.
void Set(Data data);
bool Any();

// Stock page -> category, as sub_823E0A98 (pages 0-2 and 21 give 0); a mod page gives its category.
uint32_t PageCategory(uint32_t page);
// The number of mod pages (= mod categories).
uint32_t ModCount();
bool IsModPage(uint32_t page);
// A mod page's name (nullptr for any other page).
const std::string* ModPageName(uint32_t page);
// The page value sub_823EB2E0 compares with 21: a mod page as the last stock page (so it takes the category branch),
// every other page as it is.
uint32_t PageBound(uint32_t page);
// The menu category of weapon id, or kNone (the game's own: sub_8246C700).
int32_t MenuCategory(uint32_t id);
// The pages the row build adds after the game's: on a hand row (row < 2) of a character the game gives pages
// (stock_gate: characters 1-2), the mod pages; of a character with "pages": "weapon_categories", the stock pages 3-20
// and then the mod pages. Each is shown only when the list holds a weapon of its category (the caller asks
// sub_823E0D30).
std::vector<uint32_t> ExtraPages(uint32_t row, bool stock_gate, bool paged);
// The mod pages that have a weapon among `ids` (one walk over the list, however many pages there are).
std::set<uint32_t> ModPagesOf(const std::vector<uint32_t>& ids);
bool Paged(const ids::Uuid& character);

}  // namespace hod::items::wcat
