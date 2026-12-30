// OpenHoD: what the packages' "game_characters" add for the game's own characters (src/hod/chars/equip.h), offline: two
// packages' openhod_ids.json read and added together, unknown characters and row names, the questions per character,
// and the record's row bytes. The port of sub_823C98B0 against the original: test_items.cpp (TestGameAdded).
#include "gen_harness.h"

#include <cstring>
#include <string>
#include <vector>

#include "../chars/current.h"
#include "../chars/equip.h"
#include "../ids/registry.h"

using namespace hod;
namespace eq = hod::chars::equip;
using ids::Uuid;

namespace {

#define CHECK(c) EXPECT(c, "%s", #c)

Uuid U(uint8_t n) {
  Uuid u{};
  u.b[0] = 0xF4;
  u.b[15] = n;
  return u;
}
std::string S(const Uuid& u) { return "\"" + ids::Format(u) + "\""; }
std::string Official(uint32_t id) { return S(ids::OfficialUuid(ids::Kind::Character, id)); }

// Item id n (below 100) has the UUID U(n); the others have none.
bool ItemUuid(uint32_t item, Uuid* out) {
  if (item >= 100) return false;
  *out = U(uint8_t(item));
  return true;
}

constexpr uint32_t kOfficial[] = {1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 16};
constexpr uint32_t kWeapon = 3, kSoul = 6, kGlyph = 9, kConsumable = 13;
constexpr uint32_t kRecordBytes = 808;

int Count(const std::vector<std::string>& log, const std::string& part) {
  int n = 0;
  for (const auto& l : log) n += l.find(part) != std::string::npos;
  return n;
}

void TestNothing() {
  for (uint32_t id = 0; id < 400; ++id) {
    CHECK(!eq::GameAdds(id, kWeapon, 7) && !eq::GameAdds(id, kConsumable, 7) && eq::GameRows(id) == 0);
    std::vector<uint8_t> rec(kRecordBytes, 0);
    CHECK(eq::SwitchRowsOn(id, rec.data()) == 0 && rec == std::vector<uint8_t>(kRecordBytes, 0));
  }
}

void TestTwoPackages() {
  // ("like" is read and ignored: character 2 gets nothing of character 8's)
  const std::string one = "{\"version\":1,\"game_characters\":["
      "{\"uuid\":" + Official(2) + ",\"equips\":{\"like\":" + Official(8) + ",\"items\":[" + S(U(7)) +
      "],\"rows\":[\"enchanted\",\"hat\"]}},"
      "{\"uuid\":" + S(U(200)) + ",\"equips\":{\"items\":[" + S(U(7)) + "]}},"
      "{\"uuid\":" + Official(16) + ",\"equips\":{\"kinds\":[\"consumable\"],\"rows\":[\"hat\",\"main_hand\",\"item\"]}}]}";
  const std::string two = "{\"version\":1,\"game_characters\":["
      "{\"uuid\":" + Official(2) + ",\"equips\":{\"items\":[" + S(U(8)) + "],\"kinds\":[\"soul\"],\"rows\":[\"special\"]}}]}";
  std::vector<ids::GameCharacterDecl> decls;
  for (const std::string* text : {&one, &two}) {
    const ids::PackageDecl p = ids::ReadPackage(30, "pkg", nullptr, text);
    decls.insert(decls.end(), p.game_characters.begin(), p.game_characters.end());
  }
  CHECK(decls.size() == 4);
  std::vector<std::string> log;
  auto added = eq::GameAddedFrom(decls, &log);
  CHECK(added.size() == 2 && added.count(2) && added.count(16));
  CHECK(log.size() == 2);
  CHECK(Count(log, "no equipment row \"hat\"") == 1);  // (named twice, told once)
  CHECK(Count(log, "is not an official character") == 1);
  CHECK(added[2].items.size() == 2 && added[2].kinds == (1u << kSoul) && added[2].rows == ((1u << 13) | (1u << 12)));
  CHECK(added[16].items.empty() && added[16].rows == ((1u << 0) | (1u << 14)));

  eq::SetGameAdded(added);
  CHECK(!eq::GameAdds(2, kWeapon, 7));  // (no item UUIDs known yet)
  eq::SetResolvers(nullptr, &ItemUuid);
  for (uint32_t id : kOfficial) {
    const bool c2 = id == 2, c16 = id == 16;
    CHECK(eq::GameAdds(id, kWeapon, 7) == c2);   // the first package's item
    CHECK(eq::GameAdds(id, kGlyph, 8) == c2);    // the second's
    CHECK(eq::GameAdds(id, kSoul, 50) == c2);    // its kind
    CHECK(!eq::GameAdds(id, kWeapon, 9));        // not listed
    CHECK(!eq::GameAdds(id, kWeapon, 500));      // an item with no UUID
    CHECK(eq::GameAdds(id, kConsumable, 50) == c16);
    bool allow = false;
    CHECK(!eq::DecideMask(id, kWeapon, 7, 0, &allow));  // (the declared characters' rules stay out of it)
  }
  for (uint32_t id : {0u, 12u, 13u, 15u, 17u, 32u + 2u, 0x122u, 0xFFFFFFFFu}) {
    CHECK(!eq::GameAdds(id, kWeapon, 7) && !eq::GameAdds(id, kSoul, 50) && eq::GameRows(id) == 0);
  }
  std::printf("two packages: ok\n");

  // the record's bytes: only the added rows change, whatever the def had, at every build
  for (int build = 0; build < 2; ++build) {
    for (uint32_t id : kOfficial) {
      std::vector<uint8_t> rec(kRecordBytes, 0x5A);
      for (uint32_t n = 0; n < 15; ++n) rec[712 + n] = n % 2;
      std::vector<uint8_t> want = rec;
      if (id == 2) want[712 + 12] = want[712 + 13] = 1;
      if (id == 16) want[712 + 0] = want[712 + 14] = 1;
      eq::SwitchRowsOn(id, rec.data());
      CHECK(rec == want);
    }
  }
  CHECK(std::string(eq::kRowNames[13]) == "enchanted" && std::string(eq::kRowNames[14]) == "item");
  eq::SetGameAdded({});
  CHECK(!eq::GameAdds(2, kWeapon, 7) && eq::GameRows(2) == 0);
  eq::SetResolvers(nullptr, nullptr);
  std::printf("rows: ok\n");
}

}  // namespace

int main() {
  TestNothing();
  TestTwoPackages();
  std::printf(g_fail ? "test_game_chars: %d FAILED\n" : "test_game_chars: ok\n", g_fail);
  return g_fail ? 1 : 0;
}
