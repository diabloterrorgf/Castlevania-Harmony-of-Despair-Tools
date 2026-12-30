// OpenHoD: offline tests of the format 2 item table (src/hod/items/itemtable.*) and the registry's "game_characters":
// the Python writer's file (itemtable_fixture.json, made by tools/hodlib/sharedicons.py items_json + dumps in the HoD
// Map Editor checkout) read and looked up, unknown keys, bad entries, bad JSON and version 2, an item whose UUID isn't
// loaded, "like" chains, a rebuilt ids table changing numbers, page numbers over two packages, game_characters.
//   test_itemtable.exe itemtable_fixture.json
#include <cstdio>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>

#include "../ids/registry.h"
#include "../ids/uuid.h"
#include "../items/itemtable.h"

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

// the fixture's UUIDs (the writer's script: items A-D, game items G1 G2, the enemy E)
static const char* kA = "11111111-1111-4111-8111-111111111111";
static const char* kB = "22222222-2222-4222-8222-222222222222";
static const char* kC = "33333333-3333-4333-8333-333333333333";
static const char* kD = "44444444-4444-4444-8444-444444444444";
static const char* kG1 = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa";
static const char* kG2 = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb";

struct Num {
  const char* uuid;
  uint32_t id;
};

// An ids table with the given non-official items declared by one package (number 77).
static std::shared_ptr<const ids::Table> MakeIds(const std::vector<Num>& items) {
  std::string j = "{\"version\":1,\"items\":[";
  for (size_t i = 0; i < items.size(); ++i)
    j += std::string(i ? "," : "") + "{\"id\":" + std::to_string(items[i].id) + ",\"uuid\":\"" + items[i].uuid + "\"}";
  j += "]}";
  Inputs in;
  in.packages.push_back(ReadPackage(77, "HoDGameMod_77", nullptr, &j));
  return Build(in);
}

static const std::vector<Num> kStd = {{kA, 20000}, {kB, 20001}, {kC, 20002}, {kD, 20003}, {kG1, 20100}, {kG2, 20101}};

static std::string Slurp(const char* path) {
  std::ifstream f(path, std::ios::binary);
  std::stringstream ss;
  ss << f.rdbuf();
  return ss.str();
}

static bool HasLog(const std::vector<std::string>& log, const std::string& part) {
  for (const auto& l : log)
    if (l.find(part) != std::string::npos) return true;
  return false;
}

static items::PackageItems Read(const std::string& text, uint32_t n = 77) {
  return items::ReadItems(n, "HoDGameMod_" + std::to_string(n), &text);
}

static std::shared_ptr<const items::Table> Make(const std::string& text, const std::vector<Num>& nums = kStd) {
  return items::Build({Read(text)}, *MakeIds(nums));
}

static const char* kHead = "{\"version\":1,\"icon_pages\":[\"data/menu/ohicon/oh0_3f2a91c0.dds\"],\"items\":[";
static std::string Doc(const std::string& items, const std::string& tail = "") {
  return std::string(kHead) + items + "]" + tail + "}";
}
static std::string Cell(const char* u, int cell) {
  return std::string("{\"uuid\":\"") + u + "\",\"icon\":{\"page\":0,\"cell\":" + std::to_string(cell) + "}}";
}
static std::string IconLike(const char* u, const char* like) {
  return std::string("{\"uuid\":\"") + u + "\",\"icon\":{\"like\":\"" + like + "\"}}";
}

static void TestFixture(const std::string& text) {
  items::PackageItems p = Read(text);
  CHECK(p.on && p.log.empty(), "fixture reads clean (%zu log lines)", p.log.size());
  CHECK(p.icon_pages.size() == 2 && p.items.size() == 4 && p.chests.size() == 1 && p.drops.size() == 1,
        "fixture counts: %zu pages %zu items %zu chests %zu drops", p.icon_pages.size(), p.items.size(), p.chests.size(),
        p.drops.size());
  auto t = items::Build({p}, *MakeIds(kStd));
  CHECK(t->Log().empty(), "no log lines on the fixture (%zu)", t->Log().size());
  CHECK(t->ItemCount() == 4, "four item entries");
  CHECK(t->Pages().size() == 2 && t->Pages()[0].path == "data/menu/ohicon/oh0_3f2a91c0.dds" &&
            t->Pages()[1].path == "data/menu/ohicon/oh1_0a0b0c0d.dds" && t->Pages()[1].package == 77,
        "pages in order");
  auto a = t->IconOf(20000);
  CHECK(a.kind == items::IconAnswer::Kind::kCell && a.page == 0 && a.cell == 37, "A icon page 0 cell 37");
  auto aa = t->WeaponArtOf(20000);
  CHECK(aa.kind == items::ArtAnswer::Kind::kFiles && aa.package == 77 && aa.files.size() == 1 &&
            aa.files[0] == "wp/p_1a2b3c4d.opd",
        "A art files");
  auto b = t->IconOf(20001);
  CHECK(b.kind == items::IconAnswer::Kind::kLike && b.like_id == 20100, "B icon like item 20100");
  auto ba = t->WeaponArtOf(20001);
  CHECK(ba.kind == items::ArtAnswer::Kind::kLike && ba.like_id == 20101, "B art like item 20101");
  auto c = t->IconOf(20002);
  CHECK(c.kind == items::IconAnswer::Kind::kCell && c.page == 1 && c.cell == 4095, "C icon page 1 cell 4095");
  CHECK(t->WeaponArtOf(20002).kind == items::ArtAnswer::Kind::kNone, "C has no art");
  auto d = t->WeaponArtOf(20003);
  CHECK(d.kind == items::ArtAnswer::Kind::kFiles && d.files.size() == 2 && d.files[1] == "wp/p_d2.opd", "D two files");
  CHECK(t->IconOf(20003).kind == items::IconAnswer::Kind::kNone, "D has no icon");
  CHECK(t->IconOf(5).kind == items::IconAnswer::Kind::kNone && t->WeaponArtOf(5).kind == items::ArtAnswer::Kind::kNone,
        "an unlisted id answers none");
  const items::Chest* ch = t->ChestAt("stage00_03", true, 4, 1234, 560);
  CHECK(ch && ch->add.size() == 2 && ch->add[0].id == 20000 && ch->add[0].chance == 300 && ch->add[1].id == 20001 &&
            ch->add[1].chance == 10000 && ch->remove.size() == 1 && ch->remove[0] == 20100,
        "chest add and remove");
  CHECK(!t->ChestAt("stage00_03", false, 4, 1234, 560) && !t->ChestAt("stage00_03", true, 4, 1234, 561), "chest key exact");
  const items::Drop* dr = t->DropFor("Zombie");
  CHECK(dr && dr->add.size() == 1 && dr->add[0].id == 20001 && dr->add[0].chance == 250, "drop of Zombie");
  CHECK(!t->DropFor("Skeleton"), "no drop for another record");
}

static void TestUnknownKeys(const std::string& fixture) {
  // an unknown key at the top and in an item, an icon, a chest: logged, the rest still read
  std::string j = fixture;
  j.insert(j.rfind('}'), ",\"extra\":1");  // before the closing "}" (the file may be checked out with CRLF)
  items::PackageItems p = Read(j);
  CHECK(p.on && HasLog(p.log, "unknown key \"extra\""), "top-level unknown key logged");
  CHECK(p.items.size() == 4, "items still read");
  std::string k = Doc("{\"uuid\":\"" + std::string(kA) + "\",\"colour\":3,\"icon\":{\"page\":0,\"cell\":5,\"zz\":1}}");
  p = Read(k);
  CHECK(p.items.size() == 1 && HasLog(p.log, "\"colour\"") && HasLog(p.log, "\"zz\""), "item and icon unknown keys ignored");
  auto t = items::Build({p}, *MakeIds(kStd));
  CHECK(t->IconOf(20000).cell == 5, "the item with unknown keys still answers");
}

static void TestBadEntries() {
  std::string items =
      Cell(kA, 1) + ",{\"uuid\":\"nope\",\"icon\":{\"page\":0,\"cell\":1}}" +  // bad uuid
      "," + Cell(kB, 4096) +                                                      // cell past a page
      ",{\"uuid\":\"" + kC + "\",\"icon\":{\"page\":3,\"cell\":1}}" +             // page past the list
      ",{\"uuid\":\"" + kD + "\",\"weapon_art\":{\"files\":[\"a.opd\",\"b.opd\",\"c.opd\",\"d.opd\",\"e.opd\"]}}" +  // 5 files
      ",{\"uuid\":\"" + kG1 + "\",\"weapon_art\":{\"files\":[\"../x.opd\"]}}" +   // path out of the folder
      ",{\"uuid\":\"" + kG2 + "\"}" +                                             // neither icon nor art
      "," + Cell(kA, 2);                                                          // repeated uuid
  std::string tail =
      ",\"chests\":[{\"stage\":\"s\",\"hard\":true,\"style\":4,\"x\":1,\"y\":2,\"add\":[{\"uuid\":\"" + std::string(kA) +
      "\",\"chance\":0},{\"uuid\":\"" + kB + "\",\"chance\":500}]},"
      "{\"stage\":\"s\",\"hard\":1,\"style\":4,\"x\":3,\"y\":4,\"remove\":[\"" + kA + "\"]},"
      "{\"stage\":\"s\",\"hard\":false,\"style\":4,\"x\":5,\"y\":6}]"
      ",\"drops\":[{\"enemy\":\"zz\",\"record\":\"R\",\"add\":[{\"uuid\":\"" + std::string(kA) + "\",\"chance\":1}]},"
      "{\"enemy\":\"" + kD + "\",\"record\":\"Ok\",\"add\":[{\"uuid\":\"" + kA + "\",\"chance\":9}]}]";
  items::PackageItems p = Read(Doc(items, tail));
  CHECK(p.on, "bad entries do not turn the file off");
  CHECK(p.items.size() == 1 && p.items[0].cell == 1, "only the one good item is kept (%zu)", p.items.size());
  CHECK(p.chests.size() == 1 && p.chests[0].add.size() == 1 && p.chests[0].add[0].chance == 500,
        "one chest kept, its chance-0 add dropped alone (%zu chests)", p.chests.size());
  CHECK(p.drops.size() == 1 && p.drops[0].record == "Ok", "one drop kept");
  CHECK(p.log.size() >= 10, "each bad entry logged (%zu lines)", p.log.size());
}

static void TestOff() {
  items::PackageItems p = Read("{ not json");
  CHECK(!p.on && p.log.size() == 1 && HasLog(p.log, "can't be read"), "bad JSON: off, one line (%zu)", p.log.size());
  CHECK(p.items.empty() && p.chests.empty() && p.drops.empty() && p.icon_pages.empty(), "bad JSON: nothing kept");
  p = Read("{\"version\":2,\"items\":[" + Cell(kA, 1) + "]}");
  CHECK(!p.on && p.log.size() == 1 && HasLog(p.log, "not version 1") && p.items.empty(), "version 2: off, one line");
  p = Read("[1,2]");
  CHECK(!p.on && p.log.size() == 1, "not an object: off, one line");
  p = Read("{\"items\":[]}");
  CHECK(!p.on && p.log.size() == 1, "no version: off, one line");
  auto t = items::Build({p, Read("{\"version\":2}")}, *MakeIds(kStd));
  CHECK(t->ItemCount() == 0 && t->Pages().empty() && t->Log().size() == 2, "an off file adds nothing, its line is in the table's log");
  p = items::ReadItems(77, "x", nullptr);
  CHECK(!p.on && p.log.empty(), "no file: off, nothing logged");
}

static void TestNotLoaded(const std::string& fixture) {
  // C's mod is off: its UUID is not in the ids table
  std::vector<Num> nums = {{kA, 20000}, {kB, 20001}, {kD, 20003}, {kG1, 20100}, {kG2, 20101}};
  auto t = Make(fixture, nums);
  CHECK(t->ItemCount() == 3, "the item whose UUID is not loaded is left out (%zu)", t->ItemCount());
  CHECK(t->IconOf(20002).kind == items::IconAnswer::Kind::kNone, "its id answers none");
  CHECK(HasLog(t->Log(), kC) && HasLog(t->Log(), "not loaded"), "and it is logged");
  // B's like target (G1) and a chest add (A) not loaded
  nums = {{kB, 20001}, {kD, 20003}, {kG2, 20101}};
  t = Make(fixture, nums);
  CHECK(t->IconOf(20001).kind == items::IconAnswer::Kind::kNone && t->WeaponArtOf(20001).kind == items::ArtAnswer::Kind::kLike,
        "an icon like of an unloaded item gives no icon; the art like still holds");
  const items::Chest* ch = t->ChestAt("stage00_03", true, 4, 1234, 560);
  CHECK(ch && ch->add.size() == 1 && ch->add[0].id == 20001 && ch->remove.empty(), "chest: unloaded items left out of its lists");
  // every item of a chest unloaded: no chest at all
  t = Make(fixture, {{kD, 20003}});
  CHECK(!t->ChestAt("stage00_03", true, 4, 1234, 560) && !t->DropFor("Zombie"), "an emptied chest and drop are dropped");
}

static void TestLike() {
  // X likes Y which has a cell: X gets the cell (final); X likes a game item: kLike with its id
  auto t = Make(Doc(Cell(kA, 9) + "," + IconLike(kB, kA) + "," + IconLike(kC, kG1)));
  auto b = t->IconOf(20001);
  CHECK(b.kind == items::IconAnswer::Kind::kCell && b.cell == 9 && b.page == 0, "like of an item with a cell: its cell");
  auto c = t->IconOf(20002);
  CHECK(c.kind == items::IconAnswer::Kind::kLike && c.like_id == 20100, "like of a game item: its id");
  // a chain (B likes A, A likes G1): one step only, B is dropped; A answers its own like
  t = Make(Doc(IconLike(kA, kG1) + "," + IconLike(kB, kA)));
  CHECK(t->IconOf(20000).kind == items::IconAnswer::Kind::kLike && t->IconOf(20000).like_id == 20100, "chain: the first link stands");
  CHECK(t->IconOf(20001).kind == items::IconAnswer::Kind::kNone && HasLog(t->Log(), "one step only"), "chain: the second is dropped and logged");
  // a loop and a self like
  t = Make(Doc(IconLike(kA, kB) + "," + IconLike(kB, kA) + "," + IconLike(kC, kC)));
  CHECK(t->ItemCount() == 0, "loop and self like: nothing answers (%zu)", t->ItemCount());
  CHECK(HasLog(t->Log(), "the item itself"), "self like logged");
  // weapon art: files copied, chain dropped, game like kept
  std::string art = "{\"uuid\":\"" + std::string(kA) + "\",\"weapon_art\":{\"files\":[\"wp/a.opd\"]}},"
                    "{\"uuid\":\"" + kB + "\",\"weapon_art\":{\"like\":\"" + kA + "\"}},"
                    "{\"uuid\":\"" + kC + "\",\"weapon_art\":{\"like\":\"" + kB + "\"}},"
                    "{\"uuid\":\"" + kD + "\",\"weapon_art\":{\"like\":\"" + kG2 + "\"}}";
  t = Make(Doc(art));
  auto ab = t->WeaponArtOf(20001);
  CHECK(ab.kind == items::ArtAnswer::Kind::kFiles && ab.files.size() == 1 && ab.files[0] == "wp/a.opd" && ab.package == 77,
        "art like of an item with files: its files");
  CHECK(t->WeaponArtOf(20002).kind == items::ArtAnswer::Kind::kNone, "art chain dropped");
  CHECK(t->WeaponArtOf(20003).kind == items::ArtAnswer::Kind::kLike && t->WeaponArtOf(20003).like_id == 20101, "art like of a game item");
  // an item with an icon cell and an art like keeps the icon when only the art is refused
  t = Make(Doc("{\"uuid\":\"" + std::string(kA) + "\",\"icon\":{\"page\":0,\"cell\":3},\"weapon_art\":{\"like\":\"" + kA + "\"}}"));
  CHECK(t->IconOf(20000).kind == items::IconAnswer::Kind::kCell && t->WeaponArtOf(20000).kind == items::ArtAnswer::Kind::kNone,
        "art self-like refused alone, icon kept");
}

static void TestRebuild(const std::string& fixture) {
  items::PackageItems p = Read(fixture);
  auto t1 = items::Build({p}, *MakeIds(kStd));
  // the ids table is rebuilt with other numbers (another set of mods on): the same file answers on the new ids
  std::vector<Num> moved = {{kA, 20050}, {kB, 20051}, {kC, 20052}, {kD, 20053}, {kG1, 20110}, {kG2, 20111}};
  auto t2 = items::Build({p}, *MakeIds(moved));
  CHECK(t2->IconOf(20050).cell == 37 && t2->IconOf(20052).page == 1, "new numbers answer");
  CHECK(t2->IconOf(20000).kind == items::IconAnswer::Kind::kNone && t2->WeaponArtOf(20003).kind == items::ArtAnswer::Kind::kNone,
        "the old numbers answer none");
  CHECK(t2->IconOf(20051).like_id == 20110 && t2->WeaponArtOf(20051).like_id == 20111, "like targets follow the new numbers");
  const items::Chest* ch = t2->ChestAt("stage00_03", true, 4, 1234, 560);
  CHECK(ch && ch->add[0].id == 20050 && ch->remove[0] == 20110 && t2->DropFor("Zombie")->add[0].id == 20051, "chests and drops follow");
  CHECK(t1->IconOf(20000).cell == 37 && t1->IconOf(20050).kind == items::IconAnswer::Kind::kNone, "the earlier table is unchanged");
  // published as a whole
  CHECK(items::Current()->ItemCount() == 0, "before the first publish: empty table");
  items::Publish(t1);
  CHECK(items::IconOf(20000).cell == 37, "published table answers");
  items::Publish(t2);
  CHECK(items::IconOf(20000).kind == items::IconAnswer::Kind::kNone && items::IconOf(20050).cell == 37, "republished table replaces it");
  CHECK(items::WeaponArtOf(20053).files.size() == 2, "free WeaponArtOf");
}

static void TestTwoPackages() {
  const std::string ta = Doc(Cell(kA, 1)), tb = Doc(Cell(kB, 2)), td = Doc(Cell(kB, 7));
  items::PackageItems a = items::ReadItems(20, "p20", &ta);
  items::PackageItems b = items::ReadItems(10, "p10", &tb);
  std::string off = "{\"version\":2}";
  items::PackageItems c = items::ReadItems(5, "p5", &off);
  auto t = items::Build({a, b, c}, *MakeIds(kStd));  // given out of order: sorted by package number
  CHECK(t->Pages().size() == 2 && t->Pages()[0].package == 10 && t->Pages()[1].package == 20, "pages in package-number order");
  CHECK(t->IconOf(20001).page == 0 && t->IconOf(20000).page == 1, "page numbers run over packages");
  // the same item listed by two packages: the first (lower number) kept
  items::PackageItems d = items::ReadItems(30, "p30", &td);
  t = items::Build({b, d}, *MakeIds(kStd));
  CHECK(t->IconOf(20001).cell == 2 && HasLog(t->Log(), "already in an earlier package"), "an item in two files: the first kept");
}

// Thousands of chests and drops, each named by two packages: merged in the order of the first one's (one look each).
static void TestManyPlaces() {
  const int n = 20000;
  items::PackageItems p[2];
  for (int k = 0; k < 2; ++k) {
    p[k].package = 40 + k;
    p[k].on = true;
    for (int i = 0; i < n; ++i) {
      const int at = k ? n - 1 - i : i;
      items::ChestDecl c;
      c.stage = "stage" + std::to_string(at % 7);
      c.hard = at % 2 != 0;
      c.style = at % 3;
      c.x = at;
      c.y = 5;
      Uuid u;
      Parse(k ? kB : kA, &u);
      c.add.push_back({u, 10});
      p[k].chests.push_back(c);
      items::DropDecl d;
      d.record = "r" + std::to_string(at);
      d.add.push_back({u, 10});
      p[k].drops.push_back(d);
    }
  }
  auto t = items::Build({p[0], p[1]}, *MakeIds(kStd));
  CHECK(t->Chests().size() == size_t(n) && t->Drops().size() == size_t(n), "many places: %zu chests, %zu drops",
        t->Chests().size(), t->Drops().size());
  bool good = t->Chests().size() == size_t(n) && t->Drops().size() == size_t(n);
  for (int i = 0; good && i < n; ++i) {
    const auto& c = t->Chests()[i];
    const auto& d = t->Drops()[i];
    good = c.x == uint32_t(i) && c.add.size() == 2 && c.add[0].id == 20000 && c.add[1].id == 20001 &&
           d.record == "r" + std::to_string(i) && d.add.size() == 2 && d.add[1].id == 20001;
  }
  CHECK(good, "many places: both packages' items, in order");
}

static Uuid G1U() {
  Uuid u;
  Parse(kG1, &u);
  return u;
}

static void TestGameCharacters() {
  const std::string ids =
      "{\"version\":1,\"game_characters\":["
      "{\"uuid\":\"aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa\",\"equips\":{\"items\":[\"11111111-1111-4111-8111-111111111111\","
      "\"bad\"],\"kinds\":[\"weapon\",\"soul\",\"nope\"],\"rows\":[\"enchanted\",5],\"extra\":1}},"
      "{\"uuid\":\"bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb\"},"
      "{\"uuid\":\"aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa\",\"equips\":{\"rows\":[\"x\"]}},"
      "{\"uuid\":\"nope\"},"
      "{\"uuid\":\"cccccccc-cccc-4ccc-8ccc-cccccccccccc\",\"equips\":3}]}";
  PackageDecl p = ReadPackage(77, "f", nullptr, &ids);
  CHECK(p.has_ids && p.game_characters.size() == 3, "three game characters kept (%zu)", p.game_characters.size());
  const GameCharacterDecl& g = p.game_characters[0];
  CHECK(g.uuid == G1U() && g.equips.items.size() == 1 &&
            g.equips.kinds == ((1u << 3) | (1u << 6)) && g.rows.size() == 1 && g.rows[0] == "enchanted",
        "first entry: items, kinds, rows");
  CHECK(p.game_characters[1].equips.items.empty() && p.game_characters[1].rows.empty(), "an entry with no equips");
  bool dup = false, bad = false, extra = false, five = false;
  for (const auto& l : p.log) {
    dup = dup || l.find("declared twice") != std::string::npos;
    bad = bad || l.find("no valid \"uuid\"") != std::string::npos;
    extra = extra || l.find("unknown field \"extra\"") != std::string::npos;
    five = five || l.find("rows entry 2") != std::string::npos;
  }
  CHECK(dup && bad && extra && five, "duplicate, bad uuid, unknown field and bad row logged");
  CHECK(!p.has_uuid && p.characters.empty() && p.items.empty(), "other lists untouched");
  const std::string ids2 = "{\"version\":1,\"game_characters\":7}";
  p = ReadPackage(77, "f", nullptr, &ids2);
  CHECK(p.game_characters.empty() && p.log.size() == 1, "game_characters not a list: none used, one line");
  const std::string ids3 = "{\"version\":1,\"characters\":[{\"def\":\"d\",\"uuid\":\"aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa\",\"equips\":{\"like\":\"bad\"}}]}";
  p = ReadPackage(77, "f", nullptr, &ids3);
  CHECK(p.characters.size() == 1 && p.characters[0].has_equips && !p.characters[0].equips.has_like, "characters' equips still read as before");
}

int main(int argc, char** argv) {
  if (argc < 2) {
    std::printf("usage: test_itemtable itemtable_fixture.json\n");
    return 2;
  }
  const std::string fixture = Slurp(argv[1]);
  CHECK(!fixture.empty(), "fixture file %s not read", argv[1]);
  TestFixture(fixture);
  TestUnknownKeys(fixture);
  TestBadEntries();
  TestOff();
  TestNotLoaded(fixture);
  TestLike();
  TestRebuild(fixture);
  TestTwoPackages();
  TestManyPlaces();
  TestGameCharacters();
  std::printf("test_itemtable: %d checks, %d failures\n", g_checks, g_failures);
  return g_failures ? 1 : 0;
}
