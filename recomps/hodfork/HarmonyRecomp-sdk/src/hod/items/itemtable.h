// OpenHoD: the item table of format 2 mods: a package's openhod_items.json read into an immutable table, looked up by
// run-time item id (HoD Map Editor MODS_100_INSTALL_PLAN.md §4, §4.1; work package F1).
//
// The file holds, by UUID: icon pages (the package's own sheets), per item an icon (page + cell, or "like" a game
// item) and weapon art (1-4 .opd files under data\opd\weapon\, or "like" a game weapon), chest changes and enemy drop
// changes. The writer is tools/hodlib/sharedicons.py (items_json, dumps); tests/itemtable_fixture.json is a file it made.
//
// Rules: an unknown key is logged and ignored; a bad entry is dropped alone; bad JSON or a version other than 1 turns
// the whole file off with one log line. An item whose UUID the ids table does not hold this run (its mod is off) is
// left out and logged. Numbers come from ids::Table::IndexOf, so the table is built again whenever the ids table is
// (ids_game.cpp BuildLocked).
//
// "like" is one step: when the target item has a cell / files of its own in this table, the answer is a copy of them
// (final); when it has none the answer is "use the game's own for item <id>"; a target that is itself a "like" (a chain,
// a loop, an item liking itself) drops the entry. So a caller never follows an answer further.
//
// No SDK headers: ids_game.cpp reads the files and publishes; the core is tested offline.
#pragma once

#include <atomic>
#include <cstdint>
#include <memory>
#include <string>
#include <vector>

#include "../ids/registry.h"

namespace hod::items {

inline constexpr uint32_t kMaxWeaponFiles = 4;
inline constexpr uint32_t kMaxCell = 4095;      // a page holds up to 4,096 cells
inline constexpr uint32_t kMaxChance = 10000;   // 1/10,000

// ---- one file as read (before any number is known) ----

struct AddDecl {
  ids::Uuid uuid;
  uint32_t chance = 0;
};
struct ItemDecl {
  enum class Icon : uint8_t { kNone, kCell, kLike };
  enum class Art : uint8_t { kNone, kFiles, kLike };
  ids::Uuid uuid;
  Icon icon = Icon::kNone;
  uint32_t page = 0, cell = 0;  // kCell: the page's index in the file's own icon_pages
  ids::Uuid icon_like;
  Art art = Art::kNone;
  std::vector<std::string> files;  // kFiles: paths under data/opd/weapon/
  ids::Uuid art_like;
};
struct ChestDecl {
  std::string stage;
  bool hard = false;
  uint32_t style = 0, x = 0, y = 0;
  std::vector<AddDecl> add;
  std::vector<ids::Uuid> remove;
};
struct DropDecl {
  ids::Uuid enemy;
  std::string record;
  std::vector<AddDecl> add;
};

struct PackageItems {
  uint32_t package = 0;  // packageNN.dat's number
  std::string folder;    // the content folder's name
  bool on = false;       // the file was there and is version 1 (false: absent, or turned off)
  std::vector<std::string> icon_pages;  // "" for a page name that was refused
  std::vector<ItemDecl> items;
  std::vector<ChestDecl> chests;
  std::vector<DropDecl> drops;
  std::vector<std::string> log;
};

// Reads one package's openhod_items.json text (nullptr: no file: nothing logged). Never throws.
PackageItems ReadItems(uint32_t package, const std::string& folder, const std::string* text);

// ---- the table ----

// IconOf's answer. kCell: draw page `page` (an index over all packages' pages, in package-number order: Pages()),
// cell `cell`. kLike: draw the game's own icon of item `like_id`. kNone: the item has no icon entry (stock).
struct IconAnswer {
  enum class Kind : uint8_t { kNone, kCell, kLike };
  Kind kind = Kind::kNone;
  uint32_t page = 0, cell = 0, like_id = 0;
};
// WeaponArtOf's answer. kFiles: the item's own .opd files (package number + paths under data/opd/weapon/). kLike: the
// game's own art of item `like_id`.
struct ArtAnswer {
  enum class Kind : uint8_t { kNone, kFiles, kLike };
  Kind kind = Kind::kNone;
  uint32_t package = 0, like_id = 0;
  std::vector<std::string> files;
};
struct PageRef {
  uint32_t package = 0;
  std::string folder;
  std::string path;  // data/menu/ohicon/oh<k>_<sha8>.dds, relative to the package folder
};
struct Pick {  // an item and its chance (1/10,000)
  uint32_t id = 0, chance = 0;
};
struct Chest {
  std::string stage;
  bool hard = false;
  uint32_t style = 0, x = 0, y = 0;
  std::vector<Pick> add;
  std::vector<uint32_t> remove;  // item ids
};
struct Drop {
  std::string record;
  std::vector<Pick> add;
};

class Table {
 public:
  IconAnswer IconOf(uint32_t item_id) const;
  ArtAnswer WeaponArtOf(uint32_t item_id) const;
  // Every icon page, in package-number order (IconAnswer.page indexes it). Empty: none.
  const std::vector<PageRef>& Pages() const { return pages_; }
  // The chest at a place in a stage (merged when two entries name it), or nullptr. `stage` is the stage name
  // ("stage00_03"), hard the difficulty, style the object's style, x / y its raw position.
  const Chest* ChestAt(const std::string& stage, bool hard, uint32_t style, uint32_t x, uint32_t y) const;
  // The drops of an enemy record by name (merged), or nullptr.
  const Drop* DropFor(const std::string& record) const;
  size_t ItemCount() const { return items_.size(); }
  const std::vector<Chest>& Chests() const { return chests_; }
  const std::vector<Drop>& Drops() const { return drops_; }
  // What was refused or left out, one line each ("hoditems: ...").
  const std::vector<std::string>& Log() const { return log_; }

 private:
  friend std::shared_ptr<const Table> Build(const std::vector<PackageItems>& pk, const ids::Table& ids);
  struct Entry {
    IconAnswer icon;
    ArtAnswer art;
  };
  std::vector<std::pair<uint32_t, Entry>> items_;  // sorted by id
  std::vector<PageRef> pages_;
  std::vector<Chest> chests_;
  std::vector<Drop> drops_;
  std::vector<std::string> log_;
};

// Resolves the files' UUIDs through `ids` (Kind::Item) and makes the table. Packages in any order (sorted by number).
std::shared_ptr<const Table> Build(const std::vector<PackageItems>& pk, const ids::Table& ids);

// ---- the running game's table ----
void Publish(std::shared_ptr<const Table> t);
// The current table (never null: before the first Publish, an empty one).
std::shared_ptr<const Table> Current();
// False while the current table lists no item (no format 2 mod): the game-side questions then stop at this one load.
inline std::atomic<bool> g_any_listed{false};
inline bool AnyListed() { return g_any_listed.load(std::memory_order_acquire); }

inline IconAnswer IconOf(uint32_t item_id) { return Current()->IconOf(item_id); }
inline ArtAnswer WeaponArtOf(uint32_t item_id) { return Current()->WeaponArtOf(item_id); }

}  // namespace hod::items
