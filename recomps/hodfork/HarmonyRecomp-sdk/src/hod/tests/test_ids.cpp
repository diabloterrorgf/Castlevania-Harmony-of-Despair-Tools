// OpenHoD: offline tests of the identity registry (src/hod/ids): SHA-1, v5 and official UUIDs against the shared
// vectors (HoD Map Editor tools/hodlib/data/uuid_vectors.json; the fork keeps a copy beside this file), the JSON
// reader, declarations, identity.txt, the boot check's conflicts and the record-map walk on a fake guest.
//   test_ids.exe [uuid_vectors.json ...]   (every file given is checked; run_tests.cmd passes both copies)
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <functional>
#include <map>
#include <set>
#include <sstream>
#include <string>
#include <vector>

#include "../ids/json_min.h"
#include "../ids/officialdlc.h"
#include "../ids/registry.h"
#include "../ids/uuid.h"

#include <windows.h>

using namespace hod;
using namespace hod::ids;

static int g_failures = 0;
static int g_checks = 0;

#define CHECK(cond, ...)                               \
  do {                                                 \
    ++g_checks;                                        \
    if (!(cond)) {                                     \
      ++g_failures;                                    \
      std::printf("FAIL %s:%d: ", __FILE__, __LINE__); \
      std::printf(__VA_ARGS__);                        \
      std::printf("\n");                               \
    }                                                  \
  } while (0)

static std::string Hex(const uint8_t* p, size_t n) {
  std::string s;
  char b[3];
  for (size_t i = 0; i < n; ++i) {
    std::snprintf(b, sizeof b, "%02x", p[i]);
    s += b;
  }
  return s;
}

static std::string Sha(const std::string& s) {
  uint8_t d[20];
  Sha1(s.data(), s.size(), d);
  return Hex(d, 20);
}

static Uuid U(const char* t) {
  Uuid u;
  if (!Parse(t, &u)) std::printf("bad test uuid %s\n", t);
  return u;
}

static bool HasLog(const Table& t, const std::string& part) {
  for (const auto& l : t.Log())
    if (l.find(part) != std::string::npos) return true;
  return false;
}

static bool HasConflict(const Table& t, const std::string& part) {
  for (const auto& l : t.Conflicts())
    if (l.find(part) != std::string::npos) return true;
  return false;
}

// ---- SHA-1 and UUIDs ----

static void TestSha1() {
  CHECK(Sha("") == "da39a3ee5e6b4b0d3255bfef95601890afd80709", "empty");
  CHECK(Sha("abc") == "a9993e364706816aba3e25717850c26c9cd0d89d", "abc");
  CHECK(Sha("abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq") == "84983e441c3bd26ebaae4aa1f95129e5e54670f1",
        "56 bytes (two blocks of padding)");
  CHECK(Sha(std::string(1000000, 'a')) == "34aa973cd4c4daa4f61eeb2bdbad27316534016f", "a million a");
  CHECK(Sha(std::string(64, 'x')).size() == 40 && Sha(std::string(55, 'x')) != Sha(std::string(56, 'x')),
        "block edges");
}

static void TestUuidText() {
  Uuid u;
  CHECK(Parse("e3aba805-1edb-410a-894d-fca76d81b2ad", &u) && u == kNsHod, "NS_HOD");
  CHECK(Parse("E3ABA805-1EDB-410A-894D-FCA76D81B2AD", &u) && u == kNsHod, "upper case");
  CHECK(Parse("e3aba8051edb410a894dfca76d81b2ad", &u) && u == kNsHod, "compact");
  CHECK(Format(kNsHod) == "e3aba805-1edb-410a-894d-fca76d81b2ad", "format");
  CHECK(!Parse("{e3aba805-1edb-410a-894d-fca76d81b2ad}", &u), "braces");
  CHECK(!Parse("e3aba805-1edb-410a-894d-fca76d81b2a", &u), "short");
  CHECK(!Parse("e3aba805x1edb-410a-894d-fca76d81b2ad", &u), "bad dash");
  CHECK(!Parse("g3aba805-1edb-410a-894d-fca76d81b2ad", &u), "bad digit");
  CHECK(!Parse(" e3aba805-1edb-410a-894d-fca76d81b2a", &u), "space");
  Kind k;
  CHECK(KindFromWord("enemy", &k) && k == Kind::Enemy && KindFromWord("package", &k) && k == Kind::Package, "words");
  CHECK(!KindFromWord("Enemy", &k) && !KindFromWord("", &k), "bad words");
  // known value from identity.py's own test (test_identity.py: official/item/5)
  CHECK(Format(OfficialUuid(Kind::Item, 5)) == "f6bcd570-64e1-5bcc-b760-dc06bb084cc2", "official item 5: %s",
        Format(OfficialUuid(Kind::Item, 5)).c_str());
  const Uuid v = V5(kNsHod, "x");
  CHECK((v.b[6] >> 4) == 5 && (v.b[8] & 0xC0) == 0x80, "version and variant");
}

static void TestVectors(const char* path) {
  std::ifstream f(path, std::ios::binary);
  if (!f) {
    CHECK(false, "vectors %s can't be read", path);
    return;
  }
  std::stringstream ss;
  ss << f.rdbuf();
  json::Value v;
  std::string err;
  CHECK(json::Parse(ss.str(), &v, &err), "vectors %s: %s", path, err.c_str());
  const json::Value* v5 = v.Get("v5");
  const json::Value* off = v.Get("official");
  CHECK(v5 && v5->IsArray() && v5->items.size() >= 10, "v5 list");
  CHECK(off && off->IsArray() && off->items.size() >= 10, "official list");
  int n = 0;
  if (v5)
    for (const auto& e : v5->items) {
      Uuid ns, want;
      CHECK(Parse(e.Str("ns"), &ns) && Parse(e.Str("uuid"), &want), "vector entry");
      const Uuid got = V5(ns, e.Str("name"));
      CHECK(got == want, "v5(%s, \"%s\") = %s, want %s", e.Str("ns").c_str(), e.Str("name").c_str(),
            Format(got).c_str(), e.Str("uuid").c_str());
      ++n;
    }
  if (off)
    for (const auto& e : off->items) {
      Kind k;
      Uuid want;
      const json::Value* num = e.Get("number");
      CHECK(KindFromWord(e.Str("kind"), &k) && num && Parse(e.Str("uuid"), &want), "official entry");
      const Uuid got = OfficialUuid(k, static_cast<uint32_t>(num ? num->number : 0));
      CHECK(got == want, "official %s %g = %s", e.Str("kind").c_str(), num ? num->number : -1.0, Format(got).c_str());
      ++n;
    }
  std::printf("  %s: %d vectors\n", path, n);
}

// ---- JSON ----

static void TestJson() {
  json::Value v;
  std::string err;
  CHECK(json::Parse("\xEF\xBB\xBF {\"a\": [1, -2.5e3, true, false, null, \"x\\u00e9\\ud83d\\ude00\\n\"], \"a\": 3}", &v,
                    &err),
        "valid: %s", err.c_str());
  CHECK(v.Get("a") && v.Get("a")->number == 3, "last repeated key wins");
  CHECK(v.fields[0].second.items[5].text == "x\xC3\xA9\xF0\x9F\x98\x80\n", "escapes to UTF-8");
  CHECK(v.fields[0].second.items[1].number == -2500, "number");
  const char* bad[] = {"",       "{",          "{\"a\":}",      "[1,]",          "{\"a\":1,}",      "\"\\ud800\"",
                       "\"\\udc00\"", "01",     "1.",            "\"a\nb\"",      "{\"a\" 1}",       "[1] 2",
                       "tru",    "\"\xC0\xAF\"", "\"\xED\xA0\x80\"", "\"\xF5\x80\x80\x80\""};
  for (const char* b : bad) CHECK(!json::Parse(b, &v, &err), "refused: %s", b);
  std::string deep(200, '[');
  deep += std::string(200, ']');
  CHECK(!json::Parse(deep, &v, &err), "too deep");
  CHECK(json::Parse("\"\xE6\x97\xA5\"", &v, &err) && v.text == "\xE6\x97\xA5", "UTF-8 kept");
}

// ---- the official table ----

static void TestOfficial() {
  CHECK(IsOfficial(Kind::Enemy, 0) && IsOfficial(Kind::Enemy, 52) && !IsOfficial(Kind::Enemy, 53), "base records");
  CHECK(IsOfficial(Kind::Enemy, 56) && IsOfficial(Kind::Enemy, 57) && !IsOfficial(Kind::Enemy, 58) &&
            !IsOfficial(Kind::Enemy, 65),
        "Pyramid's two records");
  CHECK(IsOfficial(Kind::Enemy, 116) && IsOfficial(Kind::Enemy, 126) && !IsOfficial(Kind::Enemy, 127),
        "Fuma: 11 records, 116-126");
  CHECK(IsOfficial(Kind::Enemy, 86) && IsOfficial(Kind::Enemy, 96) && IsOfficial(Kind::Enemy, 108) &&
            !IsOfficial(Kind::Enemy, 109),
        "Origins: 23 records, 86-108");
  CHECK(IsOfficial(Kind::Enemy, 66) && IsOfficial(Kind::Enemy, 69) && !IsOfficial(Kind::Enemy, 70) &&
            IsOfficial(Kind::Enemy, 79) && !IsOfficial(Kind::Enemy, 80) && !IsOfficial(Kind::Enemy, 300),
        "One Who is Many, Lord of Flies; 300");
  CHECK(EnemyPackage(55) == 0 && EnemyPackage(56) == 1 && EnemyPackage(65) == 1 && EnemyPackage(66) == 2 &&
            EnemyPackage(1045) == 99,
        "enemy package");
  CHECK(IsOfficial(Kind::Item, 0x33) && IsOfficial(Kind::Item, 0x33 + 144) && !IsOfficial(Kind::Item, 0x33 + 145),
        "weapons");
  CHECK(!IsOfficial(Kind::Item, 0) && !IsOfficial(Kind::Item, 0x32), "no item below the first kind");
  CHECK(IsOfficial(Kind::Chapter, 1) && IsOfficial(Kind::Chapter, 11) && !IsOfficial(Kind::Chapter, 12) &&
            !IsOfficial(Kind::Chapter, 0),
        "chapters");
  CHECK(IsOfficial(Kind::Character, 11) && IsOfficial(Kind::Character, 16) && !IsOfficial(Kind::Character, 12) &&
            !IsOfficial(Kind::Character, 0),
        "characters");
  CHECK(IsOfficial(Kind::Package, 7) && !IsOfficial(Kind::Package, 5) && IsOfficial(Kind::Package, 29) &&
            !IsOfficial(Kind::Package, 30),
        "packages");
  auto t = Build(Inputs{});
  Uuid u;
  uint32_t n = 0;
  CHECK(t->UuidOf(Kind::Enemy, 3, &u) && u == OfficialUuid(Kind::Enemy, 3), "official enemy uuid");
  CHECK(t->IndexOf(Kind::Enemy, OfficialUuid(Kind::Enemy, 120), &n) && n == 120, "official reverse");
  CHECK(!t->UuidOf(Kind::Enemy, 200, &u), "no mod record known");
  CHECK(t->NonOfficial().empty() && t->Log().empty(), "nothing else, nothing logged");
  CHECK(Current()->Count(Kind::Enemy) == t->Count(Kind::Enemy), "Current before Publish: the official table");
  const uint64_t h0 = t->Hash();
  CHECK(Build(Inputs{})->Hash() == h0, "hash stable");
}

// ---- declarations and the boot check ----

static const char* kMod = "11111111-1111-4111-8111-111111111111";
static const char* kWorm = "22222222-2222-4222-8222-222222222222";
static const char* kLevel = "33333333-3333-4333-8333-333333333333";

static void TestReadPackage() {
  std::string mod = std::string("{\"uuid\": \"") + kMod + "\", \"title\": \"x\"}";
  std::string ids = std::string("{\"version\": 1, \"package\": {\"uuid\": \"") + kMod +
                    "\"}, \"enemies\": [{\"record\": \"DLL_ab12c\", \"uuid\": \"" + kWorm +
                    "\", \"name\": \"Pale Worm\"}, {\"record\": \"DLL_ab12c\", \"uuid\": \"" + kLevel +
                    "\"}, {\"uuid\": \"" + kLevel + "\"}, {\"record\": \"x\", \"uuid\": \"nope\"}], \"characters\": " +
                    "[{\"def\": \"data/player/player_x.def\", \"uuid\": \"" + kLevel + "\", \"hidden\": true}]}";
  PackageDecl p = ReadPackage(40, "mypkg", &mod, &ids);
  CHECK(p.has_mod_json && p.has_ids && p.has_uuid && p.uuid == U(kMod), "package uuid");
  CHECK(p.enemies.size() == 1 && p.enemies[0].key == "DLL_ab12c" && p.enemies[0].uuid == U(kWorm) &&
            p.enemies[0].name == "Pale Worm",
        "one enemy kept");
  CHECK(p.log.size() == 3, "three entries refused: %zu", p.log.size());
  CHECK(p.characters.size() == 1 && p.characters[0].hidden, "character, hidden");
  // mod.json wins over a different package uuid
  std::string ids2 = std::string("{\"version\": 1, \"package\": {\"uuid\": \"") + kLevel + "\"}}";
  p = ReadPackage(40, "mypkg", &mod, &ids2);
  CHECK(p.uuid == U(kMod) && p.log.size() == 1, "mod.json kept");
  p = ReadPackage(40, "mypkg", nullptr, &ids2);
  CHECK(p.has_uuid && p.uuid == U(kLevel), "openhod_ids.json's package uuid without mod.json");
  std::string v2 = "{\"version\": 2}";
  p = ReadPackage(40, "mypkg", nullptr, &v2);
  CHECK(!p.has_ids && p.log.size() == 1, "version 2 not used");
  std::string broken = "{\"version\": 1,";
  p = ReadPackage(40, "mypkg", &broken, &broken);
  CHECK(!p.has_ids && !p.has_uuid && p.log.size() == 2, "broken files");
}

// mod.json "select_voice": good entries kept, a wrong one left out and logged.
static void TestSelectVoices() {
  const std::string w = kWorm, l = kLevel;
  std::string mod = "{\"select_voice\": {\"" + w +
                    "\": {\"bank\": \"data/sound/VX_K0123ABCD.xsb\", \"cue\": \"VX_C1_SELECT\", \"cue_ja\": \"VXJ_C1_SELECT\"}, \"" + l +
                    "\": {\"bank\": \"data/sound/VX_C2.xsb\", \"cue\": \"VX_C2_SELECT\", \"cue_ja\": null}, \"nope\": {}, \"" + kMod +
                    "\": {\"bank\": \"data/sound/../x.xsb\", \"cue\": \"A\"}}}";
  PackageDecl p = ReadPackage(30, "shared", &mod, nullptr);
  CHECK(p.select_voice.size() == 2 && p.log.size() == 2, "two kept, two refused: %zu", p.log.size());
  CHECK(p.select_voice[U(kWorm)].bank == "VX_K0123ABCD" && p.select_voice[U(kWorm)].cue == "VX_C1_SELECT" &&
            p.select_voice[U(kWorm)].cue_ja == "VXJ_C1_SELECT" && p.select_voice[U(kWorm)].bank_ja == "VXJ_K0123ABCD",
        "bank and cues");
  CHECK(p.select_voice[U(kLevel)].cue_ja.empty() && p.select_voice[U(kLevel)].bank_ja.empty(), "no Japanese cue");
  mod = "{\"select_voice\": {\"" + w + "\": {\"bank\": \"data/sound/A.xsb\", \"cue\": \"a b\"}, \"" + l +
        "\": {\"bank\": \"data/sound/A.xsb\", \"cue\": \"A\", \"cue_ja\": 3}}}";
  p = ReadPackage(30, "shared", &mod, nullptr);
  CHECK(p.select_voice.size() == 1 && p.select_voice.count(U(kLevel)) && p.log.size() == 2, "a bad cue; a bad cue_ja");
  mod = "{\"select_voice\": []}";
  CHECK(ReadPackage(30, "shared", &mod, nullptr).log.size() == 1, "not an object");
}

// "owner" on a character's and an item's entry (one package, many mods): its own, else the package's.
static void TestOwners() {
  const std::string mod = std::string("{\"uuid\": \"") + kMod + "\"}";
  const std::string ids =
      std::string("{\"version\": 1, \"enemies\": [{\"record\": \"DLL_ab12c\", \"uuid\": \"") + kWorm +
      "\"}], \"characters\": [" +
      "{\"def\": \"a.def\", \"uuid\": \"aaaaaaaa-0000-4000-8000-000000000001\", \"owner\": \"" + kLevel + "\"}," +
      "{\"def\": \"b.def\", \"uuid\": \"aaaaaaaa-0000-4000-8000-000000000002\"}," +
      "{\"def\": \"c.def\", \"uuid\": \"aaaaaaaa-0000-4000-8000-000000000003\", \"owner\": 7}], \"items\": [" +
      "{\"id\": 9001, \"uuid\": \"bbbbbbbb-0000-4000-8000-000000000001\", \"owner\": \"" + kLevel + "\"}," +
      "{\"id\": 9002, \"uuid\": \"bbbbbbbb-0000-4000-8000-000000000002\"}," +
      "{\"id\": 9003, \"uuid\": \"bbbbbbbb-0000-4000-8000-000000000003\", \"owner\": \"x\"}]}";
  const PackageDecl p = ReadPackage(30, "shared", &mod, &ids);
  CHECK(p.characters.size() == 3 && p.items.size() == 3, "a bad owner refuses no entry");
  CHECK(p.log.size() == 2, "two bad owners logged: %zu", p.log.size());
  if (p.characters.size() != 3 || p.items.size() != 3) return;
  CHECK(OwnerOf(p, p.characters[0]) == U(kLevel) && OwnerOf(p, p.characters[1]) == U(kMod) &&
            OwnerOf(p, p.characters[2]) == U(kMod),
        "characters: their own owner, else the package's");
  Inputs in;
  in.packages.push_back(p);
  in.identity.push_back({Kind::Item, 9100, U("bbbbbbbb-0000-4000-8000-000000000009"), "x"});
  in.records_known = true;
  in.records = {{346, "DLL_ab12c"}, {347, "DLL_other"}};
  auto t = Build(in);
  Uuid u;
  CHECK(t->OwnerOf(Kind::Item, 9001, &u) && u == U(kLevel), "an item's own owner");
  CHECK(t->OwnerOf(Kind::Item, 9002, &u) && u == U(kMod), "an item without one: the package's");
  CHECK(t->OwnerOf(Kind::Item, 9003, &u) && u == U(kMod), "an item with a bad one: the package's");
  CHECK(t->OwnerOf(Kind::Package, 30, &u) && u == U(kMod), "the package itself");
  CHECK(t->OwnerOf(Kind::Enemy, 346, &u) && u == U(kMod) && t->OwnerOf(Kind::Enemy, 347, &u) && u == U(kMod),
        "its enemies");
  CHECK(!t->OwnerOf(Kind::Item, 9100, &u) && !t->OwnerOf(Kind::Enemy, 3, &u) && !t->OwnerOf(Kind::Item, 5, &u),
        "identity.txt's, official and unknown numbers have none");
  // a file written before "owner": the same table, the package's UUID everywhere
  std::string old = ids;
  for (size_t at; (at = old.find(", \"owner\": ")) != std::string::npos;) old.erase(at, old.find('}', at) - at);
  const PackageDecl po = ReadPackage(30, "shared", &mod, &old);
  CHECK(po.log.empty() && po.characters.size() == 3 && po.characters[0].owner.IsNil(), "the old file");
  in.packages = {po};
  auto to = Build(in);
  CHECK(to->Hash() == t->Hash(), "an owner doesn't change the table's numbering");
  CHECK(to->OwnerOf(Kind::Item, 9001, &u) && u == U(kMod), "old file: the package's");
  const PackageDecl none = ReadPackage(31, "bare", nullptr, &old);
  CHECK(OwnerOf(none, none.characters[0]).IsNil(), "no owner and no package UUID: none");
}

static void TestIdentity() {
  std::vector<std::string> log;
  const std::string text = std::string("# made by the Mod Loader\r\n\r\nitem 600 ") + kWorm +
                            " Pale Sword  \r\nchapter 12 " + kLevel + "\npackage 40 " + kMod + " My mod\n" +
                            "item x " + kWorm + "\nthing 1 " + kWorm + "\nitem 1 nope\nitem 2\n";
  auto lines = ParseIdentity(text, &log);
  CHECK(lines.size() == 3, "three lines: %zu", lines.size());
  CHECK(log.size() == 4, "four refused: %zu", log.size());
  CHECK(lines.size() == 3 && lines[0].kind == Kind::Item && lines[0].number == 600 && lines[0].uuid == U(kWorm) &&
            lines[0].name == "Pale Sword",
        "item line, name trimmed at the end");
  CHECK(lines.size() == 3 && lines[1].name.empty() && lines[2].name == "My mod", "names");
}

static Inputs ModInputs() {
  Inputs in;
  std::string mod = std::string("{\"uuid\": \"") + kMod + "\"}";
  std::string ids = std::string("{\"version\": 1, \"enemies\": [{\"record\": \"DLL_ab12c\", \"uuid\": \"") + kWorm +
                    "\"}, {\"record\": \"DLL_gone\", \"uuid\": \"" + kLevel + "\"}]}";
  in.packages.push_back(ReadPackage(30, "modpkg", &mod, &ids));  // records 346-355
  in.packages.push_back(ReadPackage(31, "handmade", nullptr, nullptr));
  in.packages.back().has_enemy_folder = true;
  in.records_known = true;
  in.records = {{0, "zombi"}, {346, "DLL_ab12c"}, {347, "DLL_other"}, {356, "DLL_hand"}, {66, "DLL_off"}};
  return in;
}

static void TestBuild() {
  Inputs in = ModInputs();
  auto t = Build(in);
  Uuid u;
  uint32_t n = 0;
  CHECK(t->UuidOf(Kind::Enemy, 346, &u) && u == U(kWorm), "declared");
  CHECK(t->UuidOf(Kind::Enemy, 347, &u) && u == V5(U(kMod), "enemy/DLL_other") && !t->IsUnstable(Kind::Enemy, 347),
        "derived from the package uuid");
  CHECK(t->UuidOf(Kind::Enemy, 356, &u) && u == V5(kNsHod, "unowned/31/enemy/DLL_hand") &&
            t->IsUnstable(Kind::Enemy, 356),
        "unowned, unstable");
  CHECK(t->UuidOf(Kind::Enemy, 66, &u) && u == OfficialUuid(Kind::Enemy, 66), "official record stays official");
  CHECK(t->IndexOf(Kind::Enemy, U(kWorm), &n) && n == 346, "reverse");
  CHECK(!t->IndexOf(Kind::Enemy, U(kLevel), &n), "declared but not loaded: dormant");
  CHECK(HasLog(*t, "declares record DLL_gone"), "dormant declaration logged");
  CHECK(HasLog(*t, "unstable"), "unstable logged");
  CHECK(t->UuidOf(Kind::Package, 30, &u) && u == U(kMod) && !t->UuidOf(Kind::Package, 31, &u), "packages");
  const auto non = t->NonOfficial();
  CHECK(non.size() == 4, "non-official: 3 enemies + 1 package (%zu)", non.size());
  // records not known yet: no mod enemy, no complaint about declarations
  Inputs early = ModInputs();
  early.records_known = false;
  auto e = Build(early);
  CHECK(!e->UuidOf(Kind::Enemy, 346, &u) && !HasLog(*e, "DLL_gone"), "before the record map");
  // hash: changes with numbering, same for the same inputs
  CHECK(Build(ModInputs())->Hash() == t->Hash(), "hash stable");
  // a package with more than 10 records: 356 is still package 30's when 31 has no enemies
  Inputs spill = ModInputs();
  spill.packages[1].has_enemy_folder = false;
  auto ts = Build(spill);
  CHECK(ts->UuidOf(Kind::Enemy, 356, &u) && u == V5(U(kMod), "enemy/DLL_hand") && !ts->IsUnstable(Kind::Enemy, 356),
        "a record past the 10th belongs to its own package");
  // the fork's record loader (enemyrec.h) puts package 30's 11th record at 1046 and names its package: it is package
  // 30's even with package 31 installed, and its declaration resolves there
  Inputs over = ModInputs();
  over.records.push_back({1046, "DLL_ab12c", 30});
  over.records[1].name = "DLL_first";
  auto to = Build(over);
  CHECK(to->UuidOf(Kind::Enemy, 1046, &u) && u == U(kWorm) && to->IndexOf(Kind::Enemy, U(kWorm), &n) && n == 1046,
        "a record on an overflow index: its package's declaration");
  CHECK(to->UuidOf(Kind::Enemy, 346, &u) && u == V5(U(kMod), "enemy/DLL_first"), "its neighbour derived as before");
  // a record with a name of its install's own choice (enemyruns.h): its derived UUID is its known name's; a declared one,
  // and an official record, take no notice
  Inputs known = ModInputs();
  known.known_names = {{"DLL_other", "DLL_oTher"}, {"DLL_hand", "e1"}, {"DLL_ab12c", "DLL_x"}, {"DLL_off", "DLL_y"}};
  auto tk = Build(known);
  CHECK(tk->UuidOf(Kind::Enemy, 347, &u) && u == V5(U(kMod), "enemy/DLL_oTher") && !tk->IsUnstable(Kind::Enemy, 347),
        "derived from its known name");
  CHECK(tk->UuidOf(Kind::Enemy, 356, &u) && u == V5(kNsHod, "unowned/31/enemy/e1"), "so without a package uuid");
  CHECK(tk->UuidOf(Kind::Enemy, 346, &u) && u == U(kWorm) && tk->UuidOf(Kind::Enemy, 66, &u) &&
            u == OfficialUuid(Kind::Enemy, 66),
        "declared and official ones as ever");
  Inputs moved = ModInputs();
  moved.records[1].index = 345;
  CHECK(Build(moved)->Hash() != t->Hash(), "hash follows numbering");
}

// T-9: a package's "items" (its host weapon rows' ids) are those items' UUIDs
static void TestItems() {
  const char* kSword = "44444444-4444-4444-8444-444444444444";
  const char* kCard = "55555555-5555-4555-8555-555555555555";
  // 0x33 + 201 = 252 (weapon 201, past the 145 official), "0x" hex too; refused: official 0x34, no id, a repeat, no uuid
  std::string ids = std::string("{\"version\": 1, \"items\": [{\"id\": 252, \"uuid\": \"") + kSword +
                    "\", \"name\": \"host weapon\"}, {\"id\": \"0xFD\", \"uuid\": \"" + kCard + "\"}, {\"id\": 52, " +
                    "\"uuid\": \"" + kLevel + "\"}, {\"uuid\": \"" + kLevel + "\"}, {\"id\": 252, \"uuid\": \"" +
                    kLevel + "\"}, {\"id\": 300}]}";
  PackageDecl p = ReadPackage(40, "charpkg", nullptr, &ids);
  CHECK(p.items.size() == 2 && p.items[0].key == "252" && p.items[0].uuid == U(kSword) &&
            p.items[0].name == "host weapon" && p.items[1].key == "253" && p.items[1].uuid == U(kCard),
        "two items kept (%zu)", p.items.size());
  CHECK(p.log.size() == 4, "four refused: %zu", p.log.size());
  std::string bad = "{\"version\": 1, \"items\": {}}";
  CHECK(ReadPackage(40, "x", nullptr, &bad).log.size() == 1, "items not a list");
  Inputs in;
  in.packages.push_back(p);
  auto t = Build(in);
  Uuid u;
  uint32_t n = 0;
  CHECK(t->UuidOf(Kind::Item, 252, &u) && u == U(kSword) && t->IndexOf(Kind::Item, U(kCard), &n) && n == 253,
        "the registry knows them");
  CHECK(t->UuidOf(Kind::Item, 52, &u) && u == OfficialUuid(Kind::Item, 52), "the official item keeps its own");
  // identity.txt naming 252 with another UUID: the package's kept, a conflict
  std::vector<std::string> log;
  in.identity = ParseIdentity(std::string("item 252 ") + kLevel + " other\n", &log);
  auto c = Build(in);
  CHECK(c->UuidOf(Kind::Item, 252, &u) && u == U(kSword) && !c->Conflicts().empty(), "identity.txt clash: a conflict");
  // an official package number: not used
  Inputs off;
  off.packages.push_back(ReadPackage(11, "julius", nullptr, &ids));
  CHECK(!Build(off)->UuidOf(Kind::Item, 252, &u), "an official package's items not used");
}

static void TestConflicts() {
  // identity.txt: official number with another uuid; enemy and character lines; a number taken twice; one uuid twice
  Inputs in = ModInputs();
  in.identity = {{Kind::Item, 0x33, U(kWorm), "x"},              // official item, other uuid
                 {Kind::Item, 0x33 + 1, OfficialUuid(Kind::Item, 0x34), "ok"},  // official, same: silent
                 {Kind::Enemy, 400, U(kLevel), "e"},             // enemy numbers are the game's
                 {Kind::Character, 12, U(kLevel), "c"},          // run ids are the registry's
                 {Kind::Item, 300, U(kLevel), "sword"},          // fine
                 {Kind::Item, 300, U(kMod), "again"},            // two UUIDs on item 300
                 {Kind::Item, 301, U(kLevel), "dup"},            // one UUID on two items
                 {Kind::Package, 30, U(kLevel), "other"}};       // the package folder said kMod first
  auto t = Build(in);
  Uuid u;
  CHECK(HasLog(*t, "official item 51"), "official item with another uuid");
  CHECK(!HasLog(*t, "item 52 the UUID"), "same official uuid: silent");
  CHECK(HasLog(*t, "names enemy 400") && HasLog(*t, "names character 12"), "enemy and character lines refused");
  CHECK(t->UuidOf(Kind::Item, 300, &u) && u == U(kLevel) && HasLog(*t, "two UUIDs on item 300"), "first kept");
  CHECK(!t->UuidOf(Kind::Item, 301, &u) && HasLog(*t, "on two numbers: 300 kept, 301"), "one uuid on two");
  CHECK(t->UuidOf(Kind::Package, 30, &u) && u == U(kMod) && HasLog(*t, "two UUIDs on package 30"), "package");
  // the player's notices (T-recomp-fork-uuid-conflict-notice): one line per conflict naming both sides, nothing else
  CHECK(HasConflict(*t, "ID conflict: item 300 has two UUIDs: identity.txt sword kept, identity.txt again not used"),
        "notice: two uuids on one number names both");
  CHECK(HasConflict(*t, "one item UUID declared twice: identity.txt sword (300) kept, identity.txt dup (301) not used"),
        "notice: one uuid on two numbers names both");
  CHECK(HasConflict(*t, "package 30 has two UUIDs: package folder ") && HasConflict(*t, "identity.txt other not used"),
        "notice: package");
  CHECK(t->Conflicts().size() == 3, "notice: no line for the refused identity lines (log only)");
  // a package folder at an official number; two folders at one number
  Inputs p;
  std::string mod = std::string("{\"uuid\": \"") + kMod + "\"}";
  p.packages.push_back(ReadPackage(7, "fake fuma", &mod, nullptr));
  p.packages.push_back(ReadPackage(40, "a", &mod, nullptr));
  p.packages.push_back(ReadPackage(40, "b", nullptr, nullptr));
  auto t2 = Build(p);
  CHECK(HasLog(*t2, "official DLC number") && t2->UuidOf(Kind::Package, 7, &u) && u == OfficialUuid(Kind::Package, 7),
        "official package keeps its uuid");
  CHECK(HasLog(*t2, "in two folders (a, b)") && t2->UuidOf(Kind::Package, 40, &u) && u == U(kMod), "two folders");
  CHECK(HasConflict(*t2, "ID conflict: package 40 is in two folders: a kept, b not used") && t2->Conflicts().size() == 1,
        "notice: two folders (the official-number package is log only)");
  // a mod record whose declared uuid is an official one: refused (one uuid on two indexes)
  Inputs q;
  std::string ids = std::string("{\"version\": 1, \"enemies\": [{\"record\": \"DLL_x\", \"uuid\": \"") +
                    Format(OfficialUuid(Kind::Enemy, 3)) + "\"}]}";
  q.packages.push_back(ReadPackage(30, "thief", &mod, &ids));
  q.records_known = true;
  q.records = {{346, "DLL_x"}};
  auto t3 = Build(q);
  CHECK(!t3->UuidOf(Kind::Enemy, 346, &u) && HasLog(*t3, "on two numbers: 3 kept, 346"), "official uuid stolen");
  CHECK(HasConflict(*t3, "one enemy UUID declared twice: official (3) kept, record DLL_x of package 30 (346) not used"),
        "notice: an official uuid declared by a mod");
  // two packages with one UUID and a record of the same name: one notice for the packages; the derived enemy UUIDs
  // that collide as a result are in the log only
  Inputs d;
  d.packages.push_back(ReadPackage(30, "a", &mod, nullptr));
  d.packages.push_back(ReadPackage(31, "b", &mod, nullptr));
  d.records_known = true;
  d.records = {{346, "DLL_same"}, {356, "DLL_same"}};
  auto t4 = Build(d);
  CHECK(HasConflict(*t4, "one package UUID declared twice: package folder a (30) kept, package folder b (31) not used") &&
            t4->Conflicts().size() == 1 && HasLog(*t4, "on two numbers: 346 kept, 356"),
        "notice: one per package pair");
  // a clean build has no notices
  CHECK(Build(ModInputs())->Conflicts().empty(), "notice: none without conflicts");
}

// B-fork-same-enemy-two-packages-notice: one enemy in two chapters (each with a record of its own) is no conflict: both
// records have its UUID. Two different things with one UUID still are.
static void TestSameEnemy() {
  const auto pack = [](uint32_t n, const char* folder, const char* uuid, const std::string& enemies) {
    const std::string mod = std::string("{\"uuid\": \"") + uuid + "\"}";
    const std::string ids = "{\"version\": 1, \"enemies\": [" + enemies + "]}";
    return ReadPackage(n, folder, &mod, &ids);
  };
  const auto enemy = [](const char* record, const char* name) {
    return std::string("{\"record\": \"") + record + "\", \"uuid\": \"" + kWorm + "\", \"name\": \"" + name + "\"}";
  };
  Uuid u;
  uint32_t n = 0;
  Inputs in;
  in.packages = {pack(20, "chapter b", kLevel, enemy("DLL_b", "Pale Worm")), pack(19, "chapter a", kMod, enemy("DLL_a", "Pale Worm")),
                 pack(31, "chapter c", "44444444-4444-4444-8444-444444444444", enemy("DLL_c", ""))};
  in.records_known = true;
  in.records = {{246, "DLL_b", 20}, {236, "DLL_a", 19}, {356, "DLL_c", 31}};
  auto t = Build(in);
  CHECK(t->Conflicts().empty() && t->ConflictPairs().empty(), "one enemy in three packages: no notice");
  for (uint32_t r : {236u, 246u, 356u})
    CHECK(t->UuidOf(Kind::Enemy, r, &u) && u == U(kWorm), "record %u has the enemy's UUID", r);
  CHECK(t->IndexOf(Kind::Enemy, U(kWorm), &n) && n == 236, "the lowest record by UUID");
  CHECK(t->OwnerOf(Kind::Enemy, 246, &u) && u == U(kLevel) && t->OwnerOf(Kind::Enemy, 236, &u) && u == U(kMod), "each its own mod");
  CHECK(HasLog(*t, "is in several packages: 246"), "the log says it");
  size_t with = 0;
  for (const auto& e : t->NonOfficial()) with += e.kind == Kind::Enemy && e.uuid == U(kWorm);
  CHECK(with == 3, "the save's number list names all three");
  // two different enemies (their names say so) with one UUID
  in.packages[0] = pack(20, "chapter b", kLevel, enemy("DLL_b", "Red Bat"));
  t = Build(in);
  CHECK(t->Conflicts().size() == 1 && t->ConflictPairs().size() == 1 &&
            HasConflict(*t, "one enemy UUID with two names: Pale Worm (record DLL_a of package 19), Red Bat (record DLL_b of package 20)"),
        "two enemies with one UUID: the notice stays");
  CHECK(t->BothUsed(0), "and it says that both work");
  CHECK(t->UuidOf(Kind::Enemy, 246, &u) && u == U(kWorm) && t->UuidOf(Kind::Enemy, 356, &u) && u == U(kWorm), "and no record is without one");
  in.packages[0] = pack(20, "chapter b", kLevel, enemy("DLL_b", "pale worm"));
  CHECK(Build(in)->Conflicts().empty(), "capital letters make no other name");
  // twice in one package
  Table one;
  CHECK(one.Insert(Kind::Enemy, 236, U(kWorm), false, false, "x", Uuid{}, 19, "W") &&
            !one.Insert(Kind::Enemy, 237, U(kWorm), false, false, "y", Uuid{}, 19, "W") && one.Conflicts().size() == 1 && !one.BothUsed(0),
        "two records of one package");
  // every other kind: as before, packages or not
  CHECK(one.Insert(Kind::Item, 9000, U(kWorm), false, false, "x", Uuid{}, 19) &&
            !one.Insert(Kind::Item, 9001, U(kWorm), false, false, "y", Uuid{}, 20) && one.Conflicts().size() == 2,
        "one UUID on two items");
}

// ---- the package folders ----

static void Put(const std::filesystem::path& p, const std::string& text) {
  std::filesystem::create_directories(p.parent_path());
  std::ofstream(p, std::ios::binary) << text;
}

static void TestScan() {
  namespace fs = std::filesystem;
  std::error_code ec;
  const fs::path root = fs::temp_directory_path(ec) / ("openhod_test_ids_" + std::to_string(::GetCurrentProcessId()));
  fs::remove_all(root, ec);
  Put(root / "A1B2C3" / "000info" / "package40.dat", "x");  // a mod package with enemies
  Put(root / "A1B2C3" / "mod.json", std::string("{\"uuid\": \"") + kMod + "\"}");
  Put(root / "A1B2C3" / "openhod_ids.json",
      std::string("{\"version\": 1, \"enemies\": [{\"record\": \"DLL_ab12c\", \"uuid\": \"") + kWorm + "\"}]}");
  Put(root / "A1B2C3" / "data" / "enemy" / "EnemyParam40.dat", "x");
  Put(root / "OFFICIAL7" / "000info" / "PACKAGE07.DAT", "x");  // upper case
  Put(root / "nopkg" / "000info" / "readme.txt", "x");          // no package file
  Put(root / "hundred" / "000info" / "package100.dat", "x");
  Put(root / "short" / "000info" / "package7.dat", "x");        // one digit: not a package file
  Put(root / "loose.txt", "x");
  auto pk = ScanPackages(root);
  std::map<uint32_t, PackageDecl> by;
  for (auto& p : pk) by[p.number] = p;
  CHECK(pk.size() == 3 && by.count(100), "three packages, one of them number 100: %zu", pk.size());
  CHECK(by.count(40) && by[40].has_uuid && by[40].uuid == U(kMod) && by[40].has_ids && by[40].enemies.size() == 1 &&
            by[40].has_enemy_folder && by[40].folder == "A1B2C3",
        "the mod package");
  CHECK(by.count(7) && !by[7].has_mod_json && !by[7].has_enemy_folder, "the official one");
  CHECK(ScanPackages(root / "missing").empty(), "no content folder");
  std::string text;
  CHECK(ReadTextFile(root / "loose.txt", &text) && text == "x" && !ReadTextFile(root / "none.txt", &text), "read");
  fs::remove_all(root, ec);
}

// The online join check's DLC set is the official packages only (dlc.cpp EnabledOfficialDlc): mods never refuse a
// joiner (B-fork-dlc-set-counts-mods).
static void TestOfficialPackages() {
  namespace fs = std::filesystem;
  std::error_code ec;
  const fs::path root = fs::temp_directory_path(ec) / ("openhod_test_offpkg_" + std::to_string(::GetCurrentProcessId()));
  fs::remove_all(root, ec);
  auto set = [&](const char* pc) {
    std::set<std::string> out;
    for (const auto& e : fs::directory_iterator(root / pc, ec))
      if (IsOfficialPackage(e.path())) out.insert(e.path().filename().string());
    return out;
  };
  auto put = [&](const char* pc, const char* folder, const char* number) {
    Put(root / pc / folder / "000info" / (std::string("package") + number + ".dat"), "x");
    // (what the DLC of that number has and no other, spelled as in the game's packages)
    if (const OfficialDlc* d = OfficialDlcOfNumber(static_cast<uint32_t>(atoi(number)))) {
      std::string mark = d->mark;
      if (mark == "dll/enemy/dll_region.dll") mark = "dll/enemy/DLL_Region.dll";
      Put(root / pc / folder / mark, "x");
    }
  };
  for (const char* pc : {"host", "guest", "nodlc"}) put(pc, "36DA9EF2", "01");
  for (const char* pc : {"host", "guest"}) put(pc, "EFF0D697", "29");
  put("host", "HoDMod_21", "21");       // a mod level only the host has
  put("host", "HoDGameMod_62", "62");   // mod characters, in another folder number on the guest
  put("guest", "HoDGameMod_63", "63");
  put("guest", "HoDEditor", "50");
  put("guest", "HoDMusic_70", "70");
  put("guest", "HoDTitles_99", "99");
  put("guest", "hodmod_02", "02");      // a tools' folder at an official number
  put("guest", "SomeonesLevel", "40");  // a mod package made without the tools
  Put(root / "guest" / "nopkg" / "000info" / "readme.txt", "x");
  CHECK(set("host") == (std::set<std::string>{"36DA9EF2", "EFF0D697"}), "the official ones: %zu", set("host").size());
  CHECK(set("host") == set("guest"), "mods don't change the set: %zu, %zu", set("host").size(), set("guest").size());
  CHECK(set("host") != set("nodlc"), "a missing official DLC does");

  // Known by content, whatever the folder is called; each DLC once, under its own name if one of its folders has it.
  auto text = [&](const char* pc) {
    std::vector<uint32_t> n;
    for (const auto& f : OfficialFolders(root / pc)) n.push_back(f.number);
    return DlcSetText(n);
  };
  const std::string own2 = OfficialDlcOfNumber(2)->name, own4 = OfficialDlcOfNumber(4)->name;
  put("right", own2.c_str(), "02");
  put("right", own4.c_str(), "04");
  put("renamed", "One_Who_is_Many.pkg", "02");
  put("renamed", "dlc 4 (1)", "04");
  CHECK(text("right") == "2,4" && text("renamed") == "2,4", "renamed folders: %s, %s", text("right").c_str(), text("renamed").c_str());
  put("twice", own2.c_str(), "02");
  put("twice", "0 first by name", "02");
  put("twice", "a.old", "04");
  put("twice", "b", "04");
  put("twice", "c", "04");
  const auto twice = OfficialFolders(root / "twice");
  CHECK(text("twice") == "2,4" && twice[0].folder == own2 && twice[0].spare == std::vector<std::string>{"0 first by name"} &&
            twice[1].folder == "b" && twice[1].spare == std::vector<std::string>{"c"},
        "the same DLC twice counts once");
  put("copy", own2.c_str(), "02");  // (an Explorer copy: the runtime would cut its name to the DLC's own)
  put("copy", (own2 + " - Copy").c_str(), "02");
  put("copy", (own2 + ".old").c_str(), "02");
  const auto copy = OfficialFolders(root / "copy");
  CHECK(copy.size() == 1 && copy[0].folder == own2 && copy[0].spare.empty(), "a copy with a longer name is no spare one");
  put("stopped", (own2 + ".installing").c_str(), "02");
  put("stopped", "x.installing", "04");
  CHECK(OfficialFolders(root / "stopped").empty() &&
            NameToInstall(root / "stopped", {}, OfficialDlcOfNumber(2)->root, "x") == own2, "an install that was stopped is made anew");
  Put(root / "fake" / "x" / "000info" / "package02.dat", "x");  // the number alone
  put("fake", "y", "04");
  Put(root / "fake" / "y" / "mod.json", "{}");
  CHECK(OfficialFolders(root / "fake").empty() && OfficialFolders(root / "missing").empty(), "a number alone, a mod");

  // The name a package file is installed under.
  const OfficialDlc *d2 = OfficialDlcOfNumber(2), *d4 = OfficialDlcOfNumber(4);
  auto as = [&](const char* pc, const std::string& r, const std::string& file) {
    return NameToInstall(root / pc, OfficialFolders(root / pc), r, file);
  };
  CHECK(as("empty", d2->root, "legion.pkg") == own2 && as("empty", d2->root, own2) == own2, "an official one: its own name");
  CHECK(as("empty", "00ff", "fan.pkg") == "fan.pkg", "one nobody knows: its file's");
  CHECK(as("renamed", d2->root, "legion.pkg").empty() && as("right", d2->root, "legion.pkg").empty(), "never a second time");
  const std::string longer(50, 'A');
  put("unknown", longer.substr(0, 42).c_str(), "40");
  CHECK(as("unknown", "00ff", longer).empty(), "a name over 42 letters is there already");
  Put(root / "swapped" / own2 / "000info" / "package04.dat", "x");  // DLC 4 under DLC 2's name
  Put(root / "swapped" / own2 / d4->mark, "x");
  std::string made = std::string(d2->root) + "58";
  for (char& c : made) c = static_cast<char>(toupper(c));
  CHECK(as("swapped", d2->root, "x") == made && as("swapped", d4->root, "x").empty(), "what lies under its name stays: %s",
        as("swapped", d2->root, "x").c_str());
  Put(root / "damaged" / own2 / "000info" / "package02.dat", "x");
  CHECK(as("damaged", d2->root, "x").empty(), "an incomplete one is left as it is");

  CHECK(std::size(kOfficialDlc) == 13, "13 DLC");
  for (const auto& d : kOfficialDlc)
    CHECK(IsOfficial(Kind::Package, d.number) && OfficialDlcOfRoot(d.root) == &d && std::strlen(d.root) == 40 &&
              std::strlen(d.name) == 42, "row %u", d.number);
  CHECK(DlcSetText({29, 2, 11, 2}) == "2,11,29" && DlcSetText({}).empty(), "the set's text");
  const uint8_t bytes[] = {0x00, 0xA5, 0xFF};
  CHECK(HexOf(bytes, 3) == "00a5ff", "hex");
  fs::remove_all(root, ec);
}

// ---- the record map on a fake guest ----

struct Fake {
  std::map<uint32_t, uint8_t> mem;
  void B(uint32_t a, uint8_t v) { mem[a] = v; }
  void W(uint32_t a, uint32_t v) {
    for (int i = 0; i < 4; ++i) mem[a + i] = static_cast<uint8_t>(v >> (24 - 8 * i));
  }
  void S(uint32_t a, const char* s) {
    for (int i = 0; i < 16; ++i) mem[a + i] = 0;
    for (int i = 0; s[i] && i < 16; ++i) mem[a + i] = static_cast<uint8_t>(s[i]);
  }
  bool Read(uint32_t a, void* out, uint32_t n) {
    auto* o = static_cast<uint8_t*>(out);
    for (uint32_t i = 0; i < n; ++i) {
      auto it = mem.find(a + i);
      if (it == mem.end()) return false;
      o[i] = it->second;
    }
    return true;
  }
};

static void TestRecordMap() {
  Fake f;
  const uint32_t mgr = 0x40000000, head = 0x40001000;
  ReadFn rd = [&f](uint32_t a, void* o, uint32_t n) { return f.Read(a, o, n); };
  std::vector<LoadedRecord> recs;
  std::string why;
  CHECK(!ReadRecordMap(rd, &recs, &why) && !why.empty(), "no manager");
  f.W(kEnemyMgrGlobal, mgr);
  f.W(mgr + kRecordMapHead, head);
  f.W(mgr + kRecordMapSize, 3);
  f.B(head + 0x15, 1);
  // three nodes: root 346 with children 0 and 356
  const uint32_t n0 = 0x40002000, n1 = 0x40002100, n2 = 0x40002200;
  auto node = [&](uint32_t n, uint32_t l, uint32_t r, uint32_t idx, uint32_t rec, const char* name) {
    f.W(n, l);
    f.W(n + 4, head);
    f.W(n + 8, r);
    f.W(n + 0xC, idx);
    f.W(n + 0x10, rec);
    f.B(n + 0x15, 0);
    f.S(rec + kRecordName, name);
  };
  f.W(head + 4, n1);
  node(n1, n0, n2, 346, 0x40003100, "DLL_ab12c");
  node(n0, head, head, 0, 0x40003000, "zombi");
  node(n2, head, head, 356, 0x40003200, "sixteen_chars_xx");
  CHECK(ReadRecordMap(rd, &recs, &why), "walk: %s", why.c_str());
  std::map<uint32_t, std::string> got;
  for (const auto& r : recs) got[r.index] = r.name;
  CHECK(got.size() == 3 && got[346] == "DLL_ab12c" && got[0] == "zombi" && got[356] == "sixteen_chars_xx",
        "records");
  f.W(mgr + kRecordMapSize, 4);
  CHECK(!ReadRecordMap(rd, &recs, &why), "size is not the node count");
  f.W(mgr + kRecordMapSize, 3);
  f.W(n0, n1);  // a cycle
  CHECK(!ReadRecordMap(rd, &recs, &why), "cycle refused");
  f.W(n0, head);
  f.mem.erase(0x40003200 + kRecordName + 3);
  CHECK(!ReadRecordMap(rd, &recs, &why), "unreadable name");
  // 10,000 records (many mods' enemies; 4,096 before), a balanced tree by index
  const uint32_t count = 10000;
  auto at = [](uint32_t i) { return 0x41000000 + 0x40 * i; };
  std::function<uint32_t(uint32_t, uint32_t)> make = [&](uint32_t lo, uint32_t hi) {   // [lo, hi) -> its root
    if (lo >= hi) return head;
    const uint32_t mid = (lo + hi) / 2;
    node(at(mid), make(lo, mid), make(mid + 1, hi), mid, 0x42000000 + 0x100 * mid, ("e" + std::to_string(mid)).c_str());
    return at(mid);
  };
  f.W(head + 4, make(0, count));
  f.W(mgr + kRecordMapSize, count);
  CHECK(ReadRecordMap(rd, &recs, &why) && recs.size() == count, "10,000 records: %s", why.c_str());
}

int main(int argc, char** argv) {
  TestSha1();
  TestUuidText();
  for (int i = 1; i < argc; ++i) TestVectors(argv[i]);
  if (argc < 2) std::printf("  (no vector file given)\n");
  TestJson();
  TestOfficial();
  TestReadPackage();
  TestSelectVoices();
  TestOwners();
  TestIdentity();
  TestBuild();
  TestItems();
  TestConflicts();
  TestSameEnemy();
  TestScan();
  TestOfficialPackages();
  TestRecordMap();
  std::printf("test_ids: %d checks, %d failed\n", g_checks, g_failures);
  return g_failures ? 1 : 0;
}
