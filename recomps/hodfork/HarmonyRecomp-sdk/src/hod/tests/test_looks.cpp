// openhod: looks (src/hod/chars/looks.h): the file, the list, the saved choice, the override, members and players.
#include <cstdio>
#include <set>
#include <string>

#include "../chars/looks.h"

using namespace hod::chars::looks;

static int g_fail = 0;
#define CHECK(c) \
  do { if (!(c)) { std::printf("FAIL line %d: %s\n", __LINE__, #c); ++g_fail; } } while (0)

static Uuid U(int n) {
  char t[40];
  std::snprintf(t, sizeof t, "00000000-0000-4000-8000-%012d", n);
  Uuid u;
  hod::ids::Parse(t, &u);
  return u;
}
static std::string Entry(int uuid, int character, const std::string& more) {
  return "{\"uuid\":\"" + hod::ids::Format(U(uuid)) + "\",\"character\":\"" + hod::ids::Format(U(character)) +
         "\",\"name\":\"L" + std::to_string(uuid) + "\"," + more + "}";
}

static const std::set<std::string> kThere = {"data/opd/player/l/a.opd", "data/opd/player/l/a.col", "data/opd/player/l/b.opd"};
static bool There(const std::string& p) { return kThere.count(p) != 0; }
static std::vector<Look> R(const std::string& looks, std::vector<std::string>* log) {
  return Read("{\"version\":1,\"looks\":[" + looks + "]}", 7, "pack", There, log);
}

static void File() {
  const std::string a = "\"body\":\"data/opd/player/l/a.opd\"", b = "\"body\":\"data/opd/player/l/b.opd\"";
  std::vector<std::string> log;
  auto l = R(Entry(1, 100, a + ",\"base\":3,\"kind\":\"color\",\"files\":[\"data/opd/player/l/a.col\"],\"new_key\":1") + "," +
                 Entry(2, 100, b + ",\"kind\":\"sprite\""), &log);
  CHECK(l.size() == 2 && log.empty());
  CHECK(l[0].base == 3 && !l[0].sprite && l[0].package == 7 && l[0].name == "L1" && l[0].character == U(100));
  CHECK(l[1].base == 0 && l[1].sprite);
  l = Read("{\"version\":1,\"looks\":[{\"uuid\":\"" + hod::ids::Format(U(1)) + "\",\"character\":\"" + hod::ids::Format(U(2)) +
           "\",\"name\":{\"en\":\"Red\",\"ja\":\"Aka\"},\"body\":\"data/opd/player/l/L0.opd\"}]}", 7, "p",
           [](const std::string&) { return true; }, &log);
  CHECK(l.size() == 1 && l[0].name == "Red" && NameIn(l[0], "ja") == "Aka" && NameIn(l[0], "fr") == "Red");
  // each wrong entry is left out alone, with a line
  const std::string bad[] = {
      Entry(3, 100, a + ",\"base\":8"), Entry(3, 100, a + ",\"base\":1.5"), Entry(3, 100, "\"body\":\"data/x.opd\""),
      Entry(3, 100, "\"body\":\"../a.opd\""), Entry(3, 100, "\"body\":\"c:/a.opd\""), Entry(3, 100, "\"kind\":\"color\""),
      Entry(3, 100, a + ",\"files\":[\"data/opd/player/l/none.col\"]"), Entry(0, 100, a).replace(9, 1, "x"), "5"};
  for (const auto& e : bad) {
    log.clear();
    l = R(e + "," + Entry(2, 100, b), &log);
    CHECK(l.size() == 1 && l[0].uuid == U(2) && log.size() == 1);
  }
  log.clear();
  CHECK(Read("{\"version\":2,\"looks\":[]}", 7, "pack", There, &log).empty() && log.size() == 1);
  CHECK(Read("nonsense", 7, "pack", There, &log).empty() && log.size() == 2);
  // a sprite's name of 31 characters is the longest the game's 32 bytes hold
  for (const size_t n : {size_t(31), size_t(32)}) {
    log.clear();
    l = Read("{\"version\":1,\"looks\":[" + Entry(1, 100, "\"body\":\"data/opd/player/l/" + std::string(n, 'a') + ".opd\"") + "]}", 7,
             "p", [](const std::string&) { return true; }, &log);
    CHECK(l.size() == (n == 31) && log.size() == (n == 32));
  }
  // a path without a folder: the game reads the name after the last '/' whether there is one or not
  const auto all = [](const std::string&) { return true; };
  log.clear();
  l = Read("{\"version\":1,\"looks\":[" + Entry(1, 100, "\"body\":\"a.opd\"") + "," + Entry(2, 100, "\"body\":\"l/a.opd\"") + "]}", 7,
           "p", all, &log);
  CHECK(l.size() == 1 && l[0].uuid == U(2) && log.size() == 1 && log[0].find("has no folder") != std::string::npos);
  log.clear();
  l = Read("{\"version\":1,\"looks\":[" + Entry(1, 100, a + ",\"effects\":[{\"art\":\"d/x.opd\",\"body\":\"b.opd\"},"
           "{\"art\":\"x.opd\",\"body\":\"d/b.opd\"},{\"art\":\"d/x.opd\",\"body\":\"d/b.opd\"}]") + "]}", 7, "p", all, &log);
  CHECK(l.size() == 1 && l[0].effects.size() == 1 && l[0].effects[0].body == "d/b.opd" && log.size() == 2);
  // an effect that can't be used leaves the look
  log.clear();
  l = R(Entry(1, 100, a + ",\"effects\":[{\"art\":\"data/opd/X/S.opd\",\"body\":\"data/opd/player/l/b.opd\"},"
                          "{\"art\":\"data/opd/x/t.opd\",\"body\":\"data/opd/player/l/c.opd\"}]"), &log);
  CHECK(l.size() == 1 && l[0].effects.size() == 1 && l[0].effects[0].art == "data/opd/x/s.opd" && log.size() == 1);
}

static std::shared_ptr<const List> Make(int n) {
  std::vector<Look> v;
  for (int i = 0; i < n; ++i) {
    Look l;
    l.uuid = U(1 + i);
    l.character = U(100 + i % 2);
    l.base = uint8_t(i % 8);
    v.push_back(l);
  }
  v.push_back(v[0]);  // (twice)
  v.back().name = "second";
  std::vector<std::string> log;
  auto list = std::make_shared<const List>(v, &log);
  CHECK(log.size() == 1);
  return list;
}

static void Lists() {
  auto list = Make(1000);  // (no cap)
  CHECK(list->All().size() == 1000 && list->Of(U(100)).size() == 500 && list->Of(U(102)).empty());
  CHECK(list->Of(U(101))[0]->uuid == U(2) && list->Of(U(101))[499]->uuid == U(1000));
  CHECK(list->Find(U(1)) && list->Find(U(1))->name.empty());
  CHECK(list->Find(U(100), U(1)) && !list->Find(U(101), U(1)) && !list->Find(U(100), U(5000)));
}

static void Choices() {
  Publish(Make(20));
  ClearChoices();
  CHECK(!HasChoices() && !Local(U(100), 2));
  Choose(U(100), U(3), 2);
  Choose(U(101), U(7777), 4);  // (not installed)
  CHECK(Local(U(100), 2) && Local(U(100), 2)->uuid == U(3));
  CHECK(!Local(U(100), 5) && Chosen(U(100), 5).IsNil());  // (another color picked by an older build: it wins)
  CHECK(Chosen(U(101), 4) == U(7777) && !Local(U(101), 4));
  const auto bytes = Encode();
  CHECK(bytes.size() == 4 + 2 * kEntryBytes);
  ClearChoices();
  CHECK(Decode(bytes.data(), bytes.size()) && Encode() == bytes);  // (the missing look kept)
  Choose(U(100), Uuid{}, 0);
  CHECK(Chosen(U(100), 2).IsNil() && HasChoices());
  for (size_t n = 0; n < bytes.size(); ++n) {
    CHECK(!Decode(bytes.data(), n));
    CHECK(!HasChoices());
  }
  auto more = bytes;
  more.push_back(0);
  CHECK(!Decode(more.data(), more.size()));
  auto base = bytes;
  base.back() = 8;
  CHECK(!Decode(base.data(), base.size()) && !HasChoices());
  // a color confirmed: an installed look goes; a missing one only with another color than its base
  Choose(U(100), U(3), 2);
  ChooseColor(U(100), 2);
  CHECK(Chosen(U(100), 2).IsNil());
  Choose(U(100), U(7777), 2);
  ChooseColor(U(100), 2);
  CHECK(Chosen(U(100), 2) == U(7777));
  ChooseColor(U(100), 3);
  CHECK(Chosen(U(100), 2).IsNil());
  // the replay's override, also "none"
  Choose(U(100), U(3), 2);
  SetOverride(U(5));
  CHECK(Local(U(100), 2)->uuid == U(5) && !Local(U(101), 2));
  SetOverride(Uuid{});
  CHECK(HasOverride() && !Local(U(100), 2));
  ClearOverride();
  CHECK(Local(U(100), 2)->uuid == U(3));
}

static void Others() {
  Publish(Make(20));
  SetMember(200, U(4));
  SetMember(3, U(7777));
  CHECK(OfMember(200, U(101)) && !OfMember(200, U(100)) && !OfMember(3, U(100)) && MemberLook(3) == U(7777));
  SetMember(200, Uuid{});
  CHECK(MemberLook(200).IsNil());
  ForgetMember(3);
  CHECK(MemberLook(3).IsNil());
  SetPlayer(1, OfMember(200, U(101)));
  CHECK(!PlayerLook(1));
  SetMember(200, U(4));
  SetPlayer(1, OfMember(200, U(101)));
  Publish(nullptr);  // (a list replaced: what a player wears stays valid)
  CHECK(PlayerLook(1) && PlayerLook(1)->uuid == U(4) && !PlayerLook(0));
  ClearPlayers();
  ClearMembers();
  CHECK(!PlayerLook(1) && MemberLook(200).IsNil());
}

int main() {
  File();
  Lists();
  Choices();
  Others();
  std::printf(g_fail ? "test_looks: %d FAILED\n" : "test_looks: ok\n", g_fail);
  return g_fail != 0;
}
