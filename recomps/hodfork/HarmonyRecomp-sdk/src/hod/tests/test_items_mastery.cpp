// openhod: mastery past the stock words (items_mastery.h), offline: which (id, index) the ports send to the store, the
// award's add and cap as the game does them (sub_8245D008: `add`, then `cmplw` against 99,999), and the store per save
// model (Snapshot / Restore / Clear, for OHIT).
#include <cstdio>
#include <cstdlib>
#include <vector>

#include "../items/items.h"
#include "../items/items_mastery.h"

using namespace hod::items;

namespace {

int g_fail = 0;
#define EXPECT(c, ...)                   \
  do {                                   \
    if (!(c)) {                          \
      std::printf("FAIL: " __VA_ARGS__); \
      std::printf("\n");                 \
      ++g_fail;                          \
    }                                    \
  } while (0)

constexpr uint32_t kT[17] = {0, 1, 41, 51, 551, 1551, 1651, 1851, 1861, 2061, 2161, 2211, 2221, 2321, 7321, 8321, 8331};
constexpr uint32_t kModel = 0x829345A0, kOther = 0x82940000;

// The game's award on one word (sub_8245D008 from `lwzx r11,r9,r6` to `stwx r11,r9,r6`).
uint32_t GameAward(uint32_t word, uint32_t points) {
  uint32_t v = word + points;
  if (v > 99999u) v = 99999u;
  return v;
}

void TestRouted() {
  // glyphs: type 9, base 2061, 100 stock indexes
  EXPECT(!mastery::Routed(2061 + 0, 0), "glyph index 0: stock word");
  EXPECT(!mastery::Routed(2061 + 49, 49), "glyph index 49: stock word");
  EXPECT(mastery::Routed(2061 + 50, 50), "glyph index 50: store");
  EXPECT(mastery::Routed(2061 + 60, 60), "glyph index 60: store");
  uint32_t ext = 0;
  EXPECT(IdOf(kT, 9, 100 + 3, &ext) && IsExt(ext), "glyph index 103 is an extension id");
  EXPECT(mastery::Routed(ext, 103), "extension id: store");
  // an extension id whose index the caller saw below 50 (a 16-bit index, say) still goes to the store: its stock word
  // would be another item's
  EXPECT(mastery::Routed(ext, 3), "extension id with a small index: store");
  // id 0: sub_823C8BE8 gives index 0xFFFFFFFF, which stock skips; never routed
  EXPECT(!mastery::Routed(0, 0xFFFFFFFFu), "id 0: not routed");
}

void TestAward() {
  mastery::Clear(kModel);
  const uint32_t id = 2061 + 60;
  for (uint32_t p : {1u, 250u, 0u, 99000u, 5000u}) {
    const uint32_t want = GameAward(mastery::Get(kModel, 3, id), p);
    mastery::Add(kModel, 3, id, p);
    EXPECT(mastery::Get(kModel, 3, id) == want, "award %u: %u, want %u", p, mastery::Get(kModel, 3, id), want);
  }
  EXPECT(mastery::Get(kModel, 3, id) == 99999u, "capped at 99,999 (%u)", mastery::Get(kModel, 3, id));
  // the u32 add wraps before the compare, as the game's does
  mastery::Set(kModel, 4, id, 5);
  mastery::Add(kModel, 4, id, 0xFFFFFFFFu);
  EXPECT(mastery::Get(kModel, 4, id) == GameAward(5, 0xFFFFFFFFu), "wrapping add: %u", mastery::Get(kModel, 4, id));
  // per character and per model
  EXPECT(mastery::Get(kModel, 2, id) == 0, "another character: 0");
  EXPECT(mastery::Get(kOther, 3, id) == 0, "another model: 0");
}

void TestStore() {
  mastery::Clear(kModel);
  mastery::Clear(kOther);
  mastery::Set(kModel, 2, 0x10000 + (9u << 20) + 1, 40);
  mastery::Set(kModel, 1, 2061 + 70, 7);
  mastery::Set(kModel, 1, 2061 + 55, 0);  // zero is not kept
  mastery::Set(kOther, 1, 2061 + 70, 9);
  auto s = mastery::Snapshot(kModel);
  EXPECT(s.size() == 2, "snapshot: %zu entries", s.size());
  EXPECT(s.size() == 2 && s[0].character == 1 && s[0].id == 2061 + 70 && s[0].points == 7, "snapshot sorted (1)");
  EXPECT(s.size() == 2 && s[1].character == 2 && s[1].points == 40, "snapshot sorted (2)");
  mastery::Set(kModel, 2, 2061 + 60, 8);
  mastery::Set(kModel, 3, 2061 + 60, 1);
  s = mastery::Of(kModel, 2);
  EXPECT(s.size() == 2 && s[0].character == 2 && s[0].id == 2061 + 60 && s[0].points == 8 && s[1].points == 40,
         "one character's, by id (%zu)", s.size());
  EXPECT(mastery::Of(kModel, 4).empty() && mastery::Of(kOther, 2).empty(), "one character's: none");
  mastery::Restore(kModel, {{5, 2061 + 80, 12}, {0, 2061 + 81, 3}, {5, 0, 3}, {5, 2061 + 82, 0}});
  s = mastery::Snapshot(kModel);
  EXPECT(s.size() == 1 && s[0].character == 5 && s[0].id == 2061 + 80 && s[0].points == 12,
         "restore replaces this model's entries and drops empty ones (%zu)", s.size());
  EXPECT(mastery::Get(kOther, 1, 2061 + 70) == 9, "restore leaves other models");
  mastery::Clear(kModel);
  EXPECT(mastery::Snapshot(kModel).empty(), "clear");
  EXPECT(mastery::Get(kOther, 1, 2061 + 70) == 9, "clear leaves other models");
  mastery::Clear(kOther);
}

}  // namespace

int main() {
  TestRouted();
  TestAward();
  TestStore();
  if (g_fail) {
    std::printf("test_items_mastery: %d failed\n", g_fail);
    return 1;
  }
  std::printf("test_items_mastery: all passed\n");
  return 0;
}
