// openhod: a non-official character's "equips" declaration (src/hod/chars/equip.h; OPENHOD_UUID_CONTENT.md §4a.3,
// T-recomp-fork-uuid-char-equip), offline: openhod_ids.json's "equips" read into the declaration (bad parts logged and
// left out), the rule made from it (a "like" must be an official character), the decisions for each item type, and
// the running game's questions (no rule, an official id, a rule). The port itself: test_items.cpp (TestEquip).
#include "gen_harness.h"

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

std::string S(const Uuid& u) { return ids::Format(u); }

Uuid U(uint8_t n) {
  Uuid u{};
  u.b[0] = 0xD1;
  u.b[15] = n;
  return u;
}

bool HasLog(const std::vector<std::string>& log, const std::string& part) {
  for (const auto& l : log)
    if (l.find(part) != std::string::npos) return true;
  return false;
}

void TestRead() {
  const std::string like8 = S(ids::OfficialUuid(ids::Kind::Character, 8));
  const std::string json = std::string("{\"version\": 1, \"characters\": [") +
                           "{\"def\": \"a.def\", \"uuid\": \"" + S(U(1)) + "\", \"equips\": {\"like\": \"" + like8 +
                           "\", \"items\": [\"" + S(U(50)) + "\", 7], \"kinds\": [\"weapon\", \"glyph\", \"sword\"], "
                           "\"colour\": 1}}," +
                           "{\"def\": \"b.def\", \"uuid\": \"" + S(U(2)) + "\"}," +
                           "{\"def\": \"c.def\", \"uuid\": \"" + S(U(3)) + "\", \"equips\": []}," +
                           "{\"def\": \"d.def\", \"uuid\": \"" + S(U(4)) + "\", \"equips\": {\"like\": \"x\"}}," +
                           "{\"def\": \"e.def\", \"uuid\": \"" + S(U(5)) + "\", \"equips\": {}}" +
                           "], \"enemies\": [{\"record\": \"R\", \"uuid\": \"" + S(U(9)) +
                           "\", \"equips\": {\"like\": \"" + like8 + "\"}}]}";
  const ids::PackageDecl p = ids::ReadPackage(30, "pkg", nullptr, &json);
  if (p.characters.size() != 5)
    for (const auto& l : p.log) std::printf("log: %s\n", l.c_str());
  CHECK(p.characters.size() == 5);
  if (p.characters.size() != 5) return;
  const ids::Declared& a = p.characters[0];
  CHECK(a.has_equips && a.equips.has_like && a.equips.like == ids::OfficialUuid(ids::Kind::Character, 8));
  CHECK(a.equips.items.size() == 1 && a.equips.items[0] == U(50));
  CHECK(a.equips.kinds == ((1u << 3) | (1u << 9)));
  CHECK(HasLog(p.log, "items entry 2 is not a UUID"));
  CHECK(HasLog(p.log, "kinds entry 3 is not a kind word"));
  CHECK(HasLog(p.log, "unknown field \"colour\""));
  CHECK(!p.characters[1].has_equips);
  CHECK(!p.characters[2].has_equips && HasLog(p.log, "\"c.def\" equips is not an object"));
  CHECK(p.characters[3].has_equips && !p.characters[3].equips.has_like && HasLog(p.log, "\"like\" is not a UUID"));
  CHECK(p.characters[4].has_equips && !p.characters[4].equips.has_like && p.characters[4].equips.kinds == 0);
  CHECK(p.enemies.size() == 1 && !p.enemies[0].has_equips);  // ("equips" is a characters field only)

  uint32_t t = 0;
  CHECK(ids::EquipKindType("consumable", &t) && t == 13);
  CHECK(ids::EquipKindType("weapon", &t) && t == 3);
  CHECK(ids::EquipKindType("special", &t) && t == 14);
  CHECK(!ids::EquipKindType("", &t) && !ids::EquipKindType("Weapon", &t));

  std::string why;
  eq::Rule r = eq::RuleFrom(a.equips, &why);
  CHECK(r.like_id == 8 && why.empty() && r.items.count(U(50)) && r.kinds == a.equips.kinds);
  ids::EquipsDecl d;
  d.has_like = true;
  d.like = U(77);  // (not an official character)
  r = eq::RuleFrom(d, &why);
  CHECK(r.like_id == 0 && why.find("not an official character") != std::string::npos);
  d.like = ids::OfficialUuid(ids::Kind::Character, 16);  // Axe Armor is official
  why.clear();
  r = eq::RuleFrom(d, &why);
  CHECK(r.like_id == 16 && why.empty());
  std::printf("equips read: ok\n");
}

void TestDecide() {
  eq::Rule like8;
  like8.like_id = 8;
  eq::Rule kinds;
  kinds.kinds = (1u << 4) | (1u << 13);  // armor, consumable
  eq::Rule none;
  const uint32_t m8 = 1u << 7, m1 = 1u;
  CHECK(eq::AllowedByMask(like8, 3, m8, false) && !eq::AllowedByMask(like8, 3, m1, false));
  CHECK(eq::AllowedByMask(like8, 3, m1, true));  // (listed)
  CHECK(eq::AllowedByMask(kinds, 4, 0, false) && !eq::AllowedByMask(kinds, 3, ~0u, false));
  CHECK(!eq::AllowedByMask(none, 3, ~0u, false));
  // consumable 62: like 8 / 9, a listed item or the consumable kind; any other index: everyone
  CHECK(eq::AllowedRestricted(like8, 13, 62, false) && eq::AllowedRestricted(none, 13, 61, false));
  CHECK(!eq::AllowedRestricted(none, 13, 62, false) && eq::AllowedRestricted(none, 13, 62, true));
  CHECK(eq::AllowedRestricted(kinds, 13, 62, false));
  eq::Rule like9;
  like9.like_id = 9;
  eq::Rule like7;
  like7.like_id = 7;
  CHECK(eq::AllowedRestricted(like9, 13, 62, false) && !eq::AllowedRestricted(like7, 13, 62, false));

  // the running game's questions: ids 1-16 are the game's; a run id is always decided here
  static std::vector<std::string> log;
  log.clear();
  eq::SetLogSink([](const char* l) { log.push_back(l); });
  const uint32_t kR = hod::chars::kRunFirst;  // kR: "equips" like 8; + 1: seat 13; + 2: neither; + 3: no character
  bool allow = true;
  for (uint32_t id = 0; id <= 17; ++id) {
    CHECK(!eq::DecideMask(id, 3, 100, m8, &allow) && !eq::DecideRestricted(id, 13, 2383, 62, &allow));
  }
  allow = true;
  CHECK(eq::DecideMask(kR, 3, 100, ~0u, &allow) && !allow);  // (nothing set: no)
  std::map<Uuid, eq::Rule> rules;
  rules[U(0)] = like8;
  eq::SetRules(rules);
  eq::SetResolvers(
      [](uint32_t run, Uuid* out) {
        if (run < hod::chars::kRunFirst || run > hod::chars::kRunFirst + 2) return false;
        *out = U(uint8_t(run - hod::chars::kRunFirst));
        return true;
      },
      [](uint32_t, Uuid*) { return false; },
      [](uint32_t run) { return run == hod::chars::kRunFirst + 1 ? 13u : 0u; });
  CHECK(eq::DecideMask(kR, 3, 100, m8, &allow) && allow);
  CHECK(eq::DecideMask(kR, 3, 100, m1, &allow) && !allow);
  CHECK(eq::DecideRestricted(kR, 13, 2383, 62, &allow) && allow);
  CHECK(log.empty());
  // no "equips", a Mod Loader seat: that seat's bit for every mask type, never consumable 62
  for (uint32_t type = 3; type <= 12; ++type) {
    allow = false;
    CHECK(eq::DecideMask(kR + 1, type, 100, 1u << 12, &allow) && allow);
    CHECK(eq::DecideMask(kR + 1, type, 100, ~(1u << 12), &allow) && !allow);
  }
  CHECK(eq::DecideRestricted(kR + 1, 13, 2383, 62, &allow) && !allow);
  CHECK(eq::DecideRestricted(kR + 1, 13, 2382, 61, &allow) && allow);
  CHECK(log.empty());
  // neither: nothing of the mask types, consumables but 62; one log line for the character
  for (uint32_t type = 3; type <= 12; ++type) {
    allow = true;
    CHECK(eq::DecideMask(kR + 2, type, 100, ~0u, &allow) && !allow);
  }
  CHECK(eq::DecideRestricted(kR + 2, 13, 2383, 62, &allow) && !allow);
  CHECK(eq::DecideRestricted(kR + 2, 13, 2382, 61, &allow) && allow);
  CHECK(log.size() == 1 && log[0].find(S(U(2))) != std::string::npos && log[0].find("\"equips\"") != std::string::npos);
  // a run id of no character (never expected): no
  allow = true;
  CHECK(eq::DecideMask(kR + 3, 3, 100, ~0u, &allow) && !allow);
  CHECK(log.size() == 1);
  CHECK(eq::LikeIdOf(U(0)) == 8 && eq::LikeIdOf(U(1)) == 0 && eq::RuleCount() == 1);
  // far past the first page of run ids
  CHECK(!eq::DecideMask(hod::chars::kRunFirst + 0xE5, 3, 100, ~0u, &allow));  // (0x205: no run id)
  CHECK(eq::DecideMask(hod::chars::RunIdAt(1000), 3, 100, ~0u, &allow) && !allow);
  eq::SetRules({});
  CHECK(eq::RuleCount() == 0 && eq::LikeIdOf(U(0)) == 0);
  eq::SetResolvers(nullptr, nullptr);
  eq::SetLogSink(nullptr);
  std::printf("equips decide: ok\n");
}

}  // namespace

// OPENHOD_CHAR_MODULES.md F3: a character's "module" and "host_values".
void TestModule() {
  const std::string json = std::string("{\"version\": 1, \"characters\": [") +
                           "{\"def\": \"a.def\", \"uuid\": \"" + S(U(1)) + "\", \"module\": {\"template\": \"shanoa\"}, "
                           "\"host_values\": {\"weapon_index\": 37, \"whip_sprite\": \"0x1C\", \"bad\": -1}}," +
                           "{\"def\": \"b.def\", \"uuid\": \"" + S(U(2)) + "\", \"module\": {\"own\": "
                           "\"data/player/dllc1A2B3C4D.dll\", \"base\": \"0x89380000\", \"id_rva\": 70176}}," +
                           "{\"def\": \"c.def\", \"uuid\": \"" + S(U(3)) + "\", \"module\": {\"template\": \"bob\"}}," +
                           "{\"def\": \"d.def\", \"uuid\": \"" + S(U(4)) + "\", \"module\": {\"own\": \"x.dll\"}}," +
                           "{\"def\": \"e.def\", \"uuid\": \"" + S(U(5)) + "\", \"module\": {\"template\": \"simon\", "
                           "\"own\": \"x.dll\"}, \"host_values\": []}," +
                           "{\"def\": \"f.def\", \"uuid\": \"" + S(U(6)) + "\"}]}";
  const ids::PackageDecl p = ids::ReadPackage(30, "pkg", nullptr, &json);
  CHECK(p.characters.size() == 6);
  if (p.characters.size() != 6) return;
  const auto& a = p.characters[0];
  CHECK(a.module.kind == ids::ModuleDecl::Kind::kTemplate && a.module.tmpl == "shanoa");
  CHECK(a.host_values.size() == 2 && a.host_values.at("weapon_index") == 37 && a.host_values.at("whip_sprite") == 0x1C);
  CHECK(HasLog(p.log, "host_values \"bad\" is not a number"));
  const auto& b = p.characters[1];
  CHECK(b.module.kind == ids::ModuleDecl::Kind::kOwn && b.module.guest == "data/player/dllc1A2B3C4D.dll" &&
        b.module.base == 0x89380000 && b.module.id_rva == 0x11220);
  CHECK(p.characters[2].module.kind == ids::ModuleDecl::Kind::kNone);
  CHECK(HasLog(p.log, "\"template\" is not one of the 12 template names"));
  CHECK(p.characters[3].module.kind == ids::ModuleDecl::Kind::kNone);
  CHECK(HasLog(p.log, "\"own\" needs a guest path and \"id_rva\""));
  CHECK(p.characters[4].module.kind == ids::ModuleDecl::Kind::kNone && p.characters[4].host_values.empty());
  CHECK(HasLog(p.log, "one of \"template\" or \"own\" is needed"));
  CHECK(HasLog(p.log, "host_values is not an object"));
  CHECK(p.characters[5].module.kind == ids::ModuleDecl::Kind::kNone && p.characters[5].host_values.empty());
}

int main() {
  TestRead();
  TestModule();
  TestDecide();
  std::printf(g_fail ? "test_char_equip: %d FAILED\n" : "test_char_equip: ok\n", g_fail);
  return g_fail ? 1 : 0;
}
