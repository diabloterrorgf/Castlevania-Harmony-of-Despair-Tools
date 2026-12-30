// OpenHoD F5 offline test (T-recomp-fork-lua-item-ext): the behaviour engine's item calls on a mod's extension item
// ids (behaviour/bh_itemext.h, used by the vendored engine's HOD_FORK_HOST blocks in bh_game_api.h, bh_strike.h and
// features.h). No game needed: fake resolvers stand in for the live model and the items stores.
//   - item_ext: the shape only (stock 1-8330 and anything at or below it is not one; 8331 and the ids up to 0x10000
//     are not; types 0-2 above 0x10000 are not; types 3-15 are);
//   - owned_ext: a stock id or a (kind, index) inside the kind's stock range gives -2 (the engine's own read); an
//     extension id, or a (kind, index) past the range, reads the store's byte >> 4; no save model or an unreadable
//     type table gives -1 (nil);
//   - mastery_ext: a kind the mastery doesn't count, or a stock word (index < 50, not routed) gives -2; a routed skill
//     reads the store; index 50+ unrouted, no save model or no table gives -1.
#include <cstdint>
#include <cstdio>
#include <map>

#include "../behaviour/bh_itemext.h"

static int g_fail, g_pass;
#define CHECK(c, what)                               \
  do {                                               \
    if (c) {                                         \
      g_pass++;                                      \
    } else {                                         \
      g_fail++;                                      \
      std::printf("FAIL %s:%d %s\n", __FILE__, __LINE__, what); \
    }                                                \
  } while (0)

namespace hi = hod::items;

static const uint32_t kStock[17] = {0, 1, 41, 51, 551, 1551, 1651, 1851, 1861, 2061, 2161, 2211, 2221, 2321, 7321,
                                    8321, 8331};
static bool g_table_ok = true, g_save = true;
static std::map<uint32_t, int> g_bytes;                 // ext id -> inventory byte
static std::map<uint32_t, int64_t> g_points;            // id -> points (character 3 only)
static std::map<uint32_t, bool> g_routed;               // id -> routed

static bool FakeTable(uint32_t t[17]) {
  if (!g_table_ok) return false;
  for (int i = 0; i < 17; i++) t[i] = kStock[i];
  return true;
}
static int FakeByte(uint32_t id) {
  if (!g_save) return -1;
  auto it = g_bytes.find(id);
  return it == g_bytes.end() ? 0 : it->second;
}
static int64_t FakeMastery(int character, uint32_t id) {
  if (!g_save) return -1;
  auto it = g_points.find(id);
  return character == 3 && it != g_points.end() ? it->second : 0;
}
static bool FakeRouted(uint32_t id, uint32_t index) {
  if (index >= 50 || hi::IsExt(id)) return true;
  auto it = g_routed.find(id);
  return it != g_routed.end() && it->second;
}

static uint32_t Ext(uint32_t type, uint32_t off) { return hi::kExtBase + (type << hi::kExtShift) + off; }

static void TestShape() {
  CHECK(!bhfork::item_ext(0) && !bhfork::item_ext(1) && !bhfork::item_ext(8330), "item_ext: stock ids are not");
  CHECK(!bhfork::item_ext(8331) && !bhfork::item_ext(0xFFFF), "item_ext: past stock, below 0x10000: not");
  CHECK(!bhfork::item_ext(Ext(0, 0)) && !bhfork::item_ext(Ext(1, 5)) && !bhfork::item_ext(Ext(2, 0)),
        "item_ext: types 0-2 above 0x10000 are not");
  CHECK(bhfork::item_ext(Ext(3, 0)) && bhfork::item_ext(Ext(9, 7)) && bhfork::item_ext(Ext(15, hi::kExtMask)),
        "item_ext: types 3-15 are");
  CHECK(!bhfork::item_ext(-1) && !bhfork::item_ext(0x100000000ll), "item_ext: negative or past u32: not");
  std::printf("item_ext: ok\n");
}

static void TestOwned() {
  g_bytes = {{Ext(9, 0), 0x30}, {Ext(5, 2), 0x15}};
  CHECK(bhfork::owned_ext(-1, 100) == -2 && bhfork::owned_ext(-1, 8330) == -2, "owned: stock ids: the engine's read");
  CHECK(bhfork::owned_ext(-1, 8331) == -2, "owned: 8331 is no extension id: the engine's read refuses it");
  CHECK(bhfork::owned_ext(-1, Ext(9, 0)) == 3, "owned: extension id: the store's byte >> 4");
  CHECK(bhfork::owned_ext(-1, Ext(9, 1)) == 0, "owned: an extension id no mod has: 0");
  CHECK(bhfork::owned_ext(9, 0) == -2 && bhfork::owned_ext(9, 99) == -2, "owned: (kind, index) in range: stock");
  CHECK(bhfork::owned_ext(9, 100) == 3, "owned: (type 9, 100) is the first extension id");
  CHECK(bhfork::owned_ext(5, 102) == 1, "owned: (kind 5, range + 2) reads its extension id");
  CHECK(bhfork::owned_ext(1, 999) == -2 && bhfork::owned_ext(2, 0) == -2 && bhfork::owned_ext(16, 0) == -2,
        "owned: kinds outside 3-15: the engine's read");
  g_save = false;
  CHECK(bhfork::owned_ext(-1, Ext(9, 0)) == -1 && bhfork::owned_ext(9, 100) == -1, "owned: no save model: nil");
  CHECK(bhfork::owned_ext(-1, 5) == -2, "owned: no save model, stock id: still the engine's read");
  g_save = true;
  g_table_ok = false;
  CHECK(bhfork::owned_ext(9, 100) == -1 && bhfork::owned_ext(-1, Ext(9, 0)) == 3,
        "owned: no type table: a (kind, index) is nil, an extension id still reads");
  g_table_ok = true;
  std::printf("owned_ext: ok\n");
}

static void TestMastery() {
  g_points = {{2061 + 4, 120}, {Ext(9, 1), 77}};
  g_routed = {{2061 + 4, false}};
  CHECK(bhfork::mastery_ext(3, 2, 4) == -2 && bhfork::mastery_ext(3, 0, 4) == -2,
        "mastery: a kind the mastery doesn't count: the engine's read");
  CHECK(bhfork::mastery_ext(3, 3, 4) == -2, "mastery: glyph (type 9) index 4, an official item: the stock word");
  g_routed[2061 + 4] = true;
  CHECK(bhfork::mastery_ext(3, 3, 4) == 120, "mastery: a mod glyph with a UUID at a stock index: the store");
  CHECK(bhfork::mastery_ext(3, 3, 101) == 77, "mastery: glyph index 101 = extension id offset 1: the store");
  CHECK(bhfork::mastery_ext(4, 3, 101) == 0, "mastery: another character: its own points");
  CHECK(bhfork::mastery_ext(3, 1, 60) == 0, "mastery: subweapon index 60 (in range, routed by index): the store");
  bhfork::g_char_known = [](int id) { return id == 0x120; };
  CHECK(bhfork::mastery_ext(0x120, 3, 101) == 0 && bhfork::mastery_ext(0x121, 3, 101) == -2,
        "mastery: a mod character's run id: its own points; a number no character has: refused");
  CHECK(bhfork::mastery_ext(0, 3, 51) == -2 && bhfork::mastery_ext(17, 3, 51) == -2,
        "mastery: character outside 1-16: the engine's read refuses it");
  g_save = false;
  CHECK(bhfork::mastery_ext(3, 3, 101) == -1, "mastery: no save model: nil");
  g_save = true;
  g_table_ok = false;
  CHECK(bhfork::mastery_ext(3, 3, 4) == -2 && bhfork::mastery_ext(3, 3, 51) == -1,
        "mastery: no type table: a stock index keeps the stock word, 50+ is nil");
  g_table_ok = true;
  CHECK(bhfork::mastery_item_type(1) == 5 && bhfork::mastery_item_type(3) == 9 && bhfork::mastery_item_type(6) == 10 &&
            bhfork::mastery_item_type(7) == 11 && bhfork::mastery_item_type(2) == 0,
        "mastery: game kinds 1/3/6/7 -> item types 5/9/10/11");
  std::printf("mastery_ext: ok\n");
}

int main() {
  bhfork::g_item_table = &FakeTable, bhfork::g_item_ext_byte = &FakeByte;
  bhfork::g_item_ext_mastery = &FakeMastery, bhfork::g_item_routed = &FakeRouted;
  TestShape();
  TestOwned();
  TestMastery();
  std::printf("test_itemext: %d passed, %d failed\n", g_pass, g_fail);
  return g_fail ? 1 : 0;
}
