// openhod: the equipment menu's weapon category pages with the mods' categories (src/hod/items/wcat.h;
// OPENHOD_MOVE_SLOTS.md §4.4a (b)). Stock pages map as sub_823E0A98 does; mod pages come after them with categories no
// stock weapon has; a weapon's menu category is declared or the game's; the row build adds pages only on the hand rows.
#include "gen_harness.h"

#include <string>
#include <vector>

#include "../items/wcat.h"
#include "../items/wcat_page.h"

namespace w = hod::items::wcat;

namespace {

#define CHECK(c) EXPECT(c, "%s", #c)

constexpr const char* kChar = "0f2d6c1e-7a44-4b8e-9b0e-2a51c3d4e5f6";
constexpr uint32_t kExtWeapon = 0x10000 + (3u << 20) + 2;  // a mod weapon past the stock 500

std::string File(const std::string& body) { return "{\"version\": 1, " + body + "}"; }

void TestStock() {
  w::Set(w::Data());
  CHECK(!w::Any());
  const uint32_t want[22] = {0, 0, 0, 4, 5, 2, 6, 1, 7, 9, 18, 8, 10, 11, 12, 14, 17, 19, 15, 16, 20, 0};
  for (uint32_t p = 0; p < 22; ++p) CHECK(w::PageCategory(p) == want[p]);
  CHECK(w::ModCount() == 0);
  CHECK(!w::IsModPage(32));
  CHECK(w::ModPageName(32) == nullptr);
  CHECK(w::PageBound(21) == 21 && w::PageBound(32) == 32 && w::PageBound(5) == 5);
  CHECK(w::MenuCategory(60) == w::kNone);
  CHECK(w::ExtraPages(0, true, false).empty());   // no mod categories: characters 1-2 keep the game's pages
  CHECK(w::ExtraPages(0, false, false).empty());
}

void TestParse() {
  std::vector<std::string> log;
  w::Data d;
  const std::string text = File(
      "\"weapon_categories\": [{\"name\": \"Scythes\"}, {\"name\": \"Fans\"}, {\"name\": \"Scythes\"}, {\"name\": \"\"}],"
      "\"items\": [{\"id\": 60, \"kind\": \"weapon\", \"menu_category\": \"Fans\"},"
      "            {\"id\": " + std::to_string(kExtWeapon) + ", \"kind\": \"weapon\", \"menu_category\": \"Scythes\"},"
      "            {\"id\": 61, \"kind\": \"weapon\", \"menu_category\": 4},"
      "            {\"id\": 62, \"kind\": \"weapon\", \"menu_category\": 3},"         /* 3 has no page */
      "            {\"id\": 63, \"kind\": \"weapon\", \"menu_category\": \"Axes\"},"  /* not declared */
      "            {\"id\": 600, \"kind\": \"armor\", \"menu_category\": 4},"         /* not a weapon */
      "            {\"id\": 60, \"kind\": \"weapon\", \"menu_category\": 5},"         /* twice */
      "            {\"id\": 64, \"kind\": \"weapon\", \"slot\": \"skill\"}],"
      "\"layouts\": [{\"character\": \"" + std::string(kChar) + "\", \"pages\": \"weapon_categories\"},"
      "              {\"character\": \"" + std::string(kChar) + "\", \"pages\": \"souls\"}]");
  CHECK(w::Parse(text, &d, &log));
  CHECK(d.categories.size() == 2 && d.categories[0] == "Scythes" && d.categories[1] == "Fans");
  CHECK(d.items.size() == 3);
  CHECK(d.paged.size() == 1);
  CHECK(log.size() == 7);  // the repeated and empty names, 62, 63, 600, the second 60, "souls"
  w::Data bad;
  CHECK(!w::Parse("not json", &bad, &log) && bad.Empty());
  CHECK(!w::Parse("{\"version\": 2}", &bad, &log));
  w::Set(d);
}

void TestPages() {
  CHECK(w::Any());
  CHECK(w::ModCount() == 2);
  CHECK(w::IsModPage(32) && w::IsModPage(33) && !w::IsModPage(34) && !w::IsModPage(21) && !w::IsModPage(31));
  CHECK(w::PageCategory(32) == 64 && w::PageCategory(33) == 65);
  CHECK(w::PageCategory(5) == 2);  // stock pages unchanged
  CHECK(w::ModPageName(33) && *w::ModPageName(33) == "Fans");
  CHECK(w::ModPageName(21) == nullptr && w::ModPageName(34) == nullptr);
  CHECK(w::PageBound(32) == 20 && w::PageBound(33) == 20 && w::PageBound(34) == 34 && w::PageBound(21) == 21);
  CHECK(w::MenuCategory(60) == 65);
  CHECK(w::MenuCategory(kExtWeapon) == 64);
  CHECK(w::MenuCategory(61) == 4);
  CHECK(w::MenuCategory(62) == w::kNone && w::MenuCategory(63) == w::kNone);
}

void TestExtraPages() {
  const std::vector<uint32_t> mods = {32, 33};
  CHECK(w::ExtraPages(0, true, false) == mods);  // characters 1-2: the game's pages, then the mods'
  CHECK(w::ExtraPages(1, true, true) == mods);
  CHECK(w::ExtraPages(2, true, true).empty());   // not a hand row
  CHECK(w::ExtraPages(0, false, false).empty()); // other characters: no pages
  const std::vector<uint32_t> all = w::ExtraPages(1, false, true);
  CHECK(all.size() == 20 && all.front() == 3 && all[17] == 20 && all[18] == 32 && all[19] == 33);
  hod::ids::Uuid u;
  CHECK(hod::ids::Parse(kChar, &u) && w::Paged(u));
  CHECK(!w::Paged(hod::ids::Uuid()));
}

// 300 categories, each with a weapon: every one is a page of its own, also past the save's byte.
void TestMany() {
  std::string cats, items;
  for (int k = 0; k < 300; ++k) {
    const std::string name = "\"Kind " + std::to_string(k) + "\"", sep = k ? "," : "";
    cats += sep + "{\"name\": " + name + "}";
    items += sep + "{\"id\": " + std::to_string(0x10000 + (3u << 20) + k) + ", \"kind\": \"weapon\", \"menu_category\": " + name + "}";
  }
  std::vector<std::string> log;
  w::Data d;
  CHECK(w::Parse(File("\"weapon_categories\": [" + cats + "], \"items\": [" + items + "]"), &d, &log) && log.empty());
  w::Set(d);
  CHECK(w::ModCount() == 300 && w::ExtraPages(0, true, false).size() == 300);
  std::vector<uint32_t> ids = {60, 600};  // (not declared: no page)
  CHECK(w::ModPagesOf(ids).empty());
  int bad = 0;
  for (uint32_t k = 0; k < 300; ++k) {
    const uint32_t id = 0x10000 + (3u << 20) + k, page = 32 + k;
    ids.push_back(id);
    bad += !w::IsModPage(page) || w::PageBound(page) != 20 || w::PageCategory(page) != uint32_t(w::MenuCategory(id)) ||
           *w::ModPageName(page) != "Kind " + std::to_string(k) || w::ModPagesOf({id}) != std::set<uint32_t>{page};
  }
  CHECK(bad == 0);
  CHECK(w::ModPagesOf(ids).size() == 300);
  CHECK(!w::IsModPage(332));
  // the byte: a page that fits as it is, one that doesn't as the first page, never its low bits
  for (uint32_t page = 0; page < 332; ++page) bad += w::PageByte(0x1000, page) != (page < 256 ? page : 0);
  CHECK(bad == 0);
  CHECK(w::PageOf(0x1000, 0) == 331 && w::PageOf(0x1001, 0) == 0);  // (kept for its own byte)
  CHECK(w::PageOf(0x1000, 5) == 5);                                 // (a byte with a page counts)
  CHECK(w::PageByte(0x1000, 0) == 0 && w::PageOf(0x1000, 0) == 0);  // the first page chosen: the kept one goes
  CHECK(w::PageByte(0x1000, 300) == 0 && w::PageOf(0x1000, 0) == 300);
  w::ForgetOpenPages();
  CHECK(w::PageOf(0x1000, 0) == 0);
}

}  // namespace

int main() {
  TestStock();
  TestParse();
  TestPages();
  TestExtraPages();
  TestMany();
  std::printf(g_fail ? "test_wcat: %d FAILED\n" : "test_wcat: ok\n", g_fail);
  return g_fail ? 1 : 0;
}
