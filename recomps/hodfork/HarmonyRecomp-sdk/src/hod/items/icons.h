// OpenHoD: item icons of format 2 mods: which sheet and which cell an item's icon is (HoD Map Editor
// MODS_100_INSTALL_PLAN.md §4.2, work package F2; the game side is icons_game.cpp).
//
// The game asks two questions about an icon, by item id: the cell (sub_823C9448) and the sheet (sub_82595A68 and three
// inlined copies). The sheet is an index into a vector of textures: the game's four, then the packages' own pages
// (itemtable.h Pages()), pushed at the title. Both questions are answered by Ask(), from the same table and the same
// page set, so an own cell is never drawn from a stock sheet or the reverse. An item with an own cell gets the stock
// answers when:
//   - its page could not be loaded (a missing file, a bad header, a bad name, the name of another page with other
//     content, a package not mounted); the other pages don't care;
//   - its cell lies outside its page;
//   - the table now in use lists other pages than the ones that were loaded.
// An item that only says "like" another needs no page.
//
// A page that only fails inside the game's own loader is seen at the first question about one of its items after the
// load; that question decides for the page for good (until the next load). Some callers keep the cell and ask for the
// sheet again every frame (a stage pickup), so the answer must not change later. A page that fails after that draws no
// icon.
//
// No SDK headers.
#pragma once

#include <atomic>
#include <cstdint>
#include <memory>
#include <string>
#include <vector>

#include "itemtable.h"

namespace hod::items::icons {

inline constexpr uint32_t kPageWidth = 256, kCellSize = 16, kDdsHeader = 128;
inline constexpr uint32_t kMaxPageHeight = 8192;

// One entry of Pages(), as loaded. sheet 0: not loaded.
struct LoadedPage {
  uint32_t sheet = 0;  // its index in the game's vector (two pages with the same content share one)
  uint32_t cells = 0;  // how many cells its height holds
  enum : uint8_t { kUndecided, kOn, kOff };
  std::atomic<uint8_t> state{kUndecided};
};

struct PageSet {
  std::shared_ptr<const Table> table;  // the table the pages were loaded for
  std::vector<LoadedPage> pages;       // index as table->Pages()
};

// The set the game's vector holds now; nullptr: none (before the first load, or during one).
void Publish(std::shared_ptr<PageSet> set);

// kStock: the game's own answer for this id. kOwn: sheet and cell. kLike: the game's own answer for item `id`.
struct Answer {
  enum class Kind : uint8_t { kStock, kOwn, kLike };
  Kind kind = Kind::kStock;
  uint32_t sheet = 0, cell = 0, id = 0;
};

// True when the game has finished loading this sheet (of `page`) and has no texture for it.
using FailedFn = bool (*)(uint32_t sheet, const PageRef& page, void* arg);

Answer Ask(uint32_t item_id, FailedFn failed, void* arg);

// ---- for the loader ----

// The game finds a texture by its file's bare name (no folder, no extension, lower case, no '_'), so two pages with one
// name, or a page with a game texture's name, would draw the wrong picture. Page names are oh<number>_<8 hex>.dds (no game
// file is called that; the 8 hex digits come from the content). True with the bare name, lower case, in *name.
bool NameOk(const PageRef& page, std::string* name, std::string* why);

// The first 128 bytes of a page and its file size -> its cell count. Only what the draws can use: 256 wide, 16 bits a
// pixel, no shorter than its header says.
bool ReadHeader(const uint8_t* head, uint64_t file_size, uint32_t* cells, std::string* why);

// The game's own sheet for an id (its walk of the type table and its four cases).
uint32_t StockSheet(const uint32_t type_table[17], uint32_t item_id);

}  // namespace hod::items::icons
