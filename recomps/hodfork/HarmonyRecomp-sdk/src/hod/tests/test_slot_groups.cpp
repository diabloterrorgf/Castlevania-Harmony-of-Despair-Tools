// openhod: extra slot groups, offline (src/hod/chars/groups.h; OPENHOD_MOVE_SLOTS.md §4.3b).
//
// Hosts: each accept's stock slot (weapon 0, armor 6, :special 12, :enchant 13; skill items and the rest none). Layouts:
// the items.json parse (groups kept, refusals logged, a second entry for a character, an accept of another host
// logged, the title's en default). Rings: positions per host, the menu row's host. Rotation on a fake slot: the order
// clear -> check -> set, wrap both ways, a refused item dropped, an item of a mod that is off kept dormant and given
// back, a ring of one untouched. Live items and copies (the duplicate groups; a position the layout lost is kept, not
// live). Titles. OHGR: a round trip, a malformed chunk, an idle store writes nothing.
#include "gen_harness.h"

#include <cstring>
#include <string>
#include <vector>

#include "../chars/groups.h"

using namespace hod;
namespace gr = hod::chars::groups;
using ids::Uuid;

namespace {

#define CHECK(c) EXPECT(c, "%s", #c)

Uuid U(uint8_t n) {
  Uuid u;
  u.b[0] = 0xA0;
  u.b[15] = n;
  return u;
}

// Items: id 100+n <-> U(100+n) for n < 50; id 300 has no UUID; U(250) is an item whose mod is off (no id).
bool ItemUuid(uint32_t id, Uuid* out) {
  if (id < 100 || id >= 150) return false;
  *out = U(uint8_t(id));
  return true;
}
bool ItemId(const Uuid& u, uint32_t* id) {
  if (u.b[0] != 0xA0 || u.b[15] < 100 || u.b[15] >= 150) return false;
  *id = u.b[15];
  return true;
}

struct Fake {
  uint32_t w[15] = {};
  std::vector<std::string> log;
  std::vector<uint32_t> refuse;
  gr::Guest G() {
    gr::Guest g;
    g.word = [this](uint32_t s) { return w[s]; };
    g.clear = [this](uint32_t s) {
      log.push_back("clear " + std::to_string(s));
      w[s] = 0;
    };
    g.check = [this](uint32_t id, uint32_t s) {
      log.push_back("check " + std::to_string(id) + " " + std::to_string(s));
      for (uint32_t r : refuse)
        if (r == id) return false;
      return true;
    };
    g.set = [this](uint32_t id, uint32_t s) {
      log.push_back("set " + std::to_string(id) + " " + std::to_string(s));
      w[s] = id;
      return true;
    };
    return g;
  }
};

const std::string kC1 = "a0000000-0000-0000-0000-000000000001", kC2 = "a0000000-0000-0000-0000-000000000002";

std::string LayoutText() {
  return R"({"version": 1, "items": [], "layouts": [
    {"character": ")" + kC1 + R"(", "sets": 1, "groups": [
      {"name": "rings", "slots": 2, "accepts": ["armor", "weapon"], "title": {"en": "Rings", "ja": "R"}},
      {"name": "spare", "slots": 1, "accepts": ["weapon"]},
      {"name": "glyphs", "slots": 2, "accepts": ["glyph"]},
      {"name": "Bad", "slots": 1, "accepts": ["armor"]},
      {"name": "big", "slots": 65536, "accepts": ["armor"]},
      {"name": "rings", "slots": 1, "accepts": ["armor"]},
      {"name": "fam", "slots": 1, "accepts": ["soul:enchant"], "title": {"en": "Familiar"}},
      3]},
    {"character": ")" + kC1 + R"(", "sets": 2, "groups": [{"name": "x", "slots": 1, "accepts": ["armor"]}]},
    {"character": ")" + kC2 + R"(", "sets": 3},
    {"character": "nope", "groups": []}]})";
}

void TestHosts() {
  CHECK(gr::HostOf("weapon") == 0 && gr::HostOf("armor") == 6);
  CHECK(gr::HostOf("soul:enchant") == 13 && gr::HostOf("glyph:special") == 12 && gr::HostOf("beast:special") == 12);
  CHECK(gr::HostOf("glyph") == -1 && gr::HostOf("glyph:skill") == -1 && gr::HostOf("consumable") == -1);
  CHECK(gr::HostOf("special") == -1 && gr::HostOf("martial") == -1 && gr::HostOf("weapon:special") == -1);
  CHECK(gr::HostOf("") == -1 && gr::HostOf("nope:enchant") == -1);
  std::printf("hosts: ok\n");
}

void TestLayouts() {
  std::vector<std::string> log;
  auto m = gr::ParseLayouts(LayoutText(), &log);
  Uuid c1, c2;
  ids::Parse(kC1, &c1);
  ids::Parse(kC2, &c2);
  CHECK(m.size() == 1 && m.count(c1) && !m.count(c2));
  const gr::Layout& l = m[c1];
  CHECK(l.size() == 3 && l[0].name == "rings" && l[0].slots == 2 && l[0].host == 6 && l[1].name == "spare" &&
        l[1].host == 0 && l[2].name == "fam" && l[2].host == 13);
  CHECK(l[0].title.at("en") == "Rings" && l[0].title.at("ja") == "R" && l[1].title.at("en") == "spare");
  // rings' weapon accept, glyphs, Bad, big, rings twice, 3, the second entry
  CHECK(log.size() == 7);
  log.clear();
  CHECK(gr::ParseLayouts("not json", &log).empty() && log.empty());
  CHECK(gr::ParseLayouts(R"({"version": 2, "layouts": []})", &log).empty());
  CHECK(gr::ParseLayouts(R"({"version": 1, "layouts": [{"character": ")" + kC2 + R"(", "groups": 4}]})", &log).empty() &&
        log.size() == 1);
  gr::SetLayouts(m);
  CHECK(gr::AnyGroups() && gr::HasGroups(c1) && !gr::HasGroups(c2));
  const auto ring = gr::Ring(c1, 6);
  CHECK(ring.size() == 3 && ring[0].Stock() && ring[1].name == "rings" && ring[1].index == 0 && ring[2].index == 1);
  CHECK(gr::Ring(c1, 0).size() == 2 && gr::Ring(c1, 13).size() == 2 && gr::Ring(c1, 12).size() == 1);
  CHECK(gr::Ring(c2, 6).size() == 1);
  const auto hosts = gr::Hosts(c1);
  CHECK(hosts.size() == 3 && hosts[0] == 0 && hosts[1] == 6 && hosts[2] == 13);
  // rows: 0 -> slot 0, 3 -> 13, 12 -> 6; 1 (slot 1) and 13 (slot 7) host nothing
  CHECK(gr::HostOfRow(c1, 0) == 0 && gr::HostOfRow(c1, 3) == 13 && gr::HostOfRow(c1, 12) == 6);
  CHECK(gr::HostOfRow(c1, 1) == -1 && gr::HostOfRow(c1, 13) == -1 && gr::HostOfRow(c1, 15) == -1 &&
        gr::HostOfRow(c2, 12) == -1);
  std::printf("layouts: ok\n");
}

void TestRotate() {
  gr::SetResolvers(&ItemUuid, &ItemId);
  gr::Clear();
  Uuid c1;
  ids::Parse(kC1, &c1);
  Fake f;
  f.w[6] = 101;  // the stock accessory slot holds ring A
  gr::RotateResult r = gr::Rotate(c1, 6, 1, f.G());
  CHECK(r.rotated && r.from.Stock() && r.to.name == "rings" && r.to.index == 0 && r.to_place == 1 && r.count == 3);
  CHECK(!r.placed && f.w[6] == 0 && f.log.size() == 1 && f.log[0] == "clear 6");
  CHECK(gr::FrontPlace(c1, 6) == 1 && gr::Stored(c1, 6).size() == 1);
  // the menu equips ring B into the front (rings 0), then on to rings 1 (empty), then wrap to the stock slot
  f.w[6] = 102;
  r = gr::Rotate(c1, 6, 1, f.G());
  CHECK(r.rotated && r.to.index == 1 && f.w[6] == 0);
  f.log.clear();
  r = gr::Rotate(c1, 6, 1, f.G());
  CHECK(r.rotated && r.to.Stock() && r.placed && f.w[6] == 101);
  CHECK(f.log.size() == 3 && f.log[0] == "clear 6" && f.log[1] == "check 101 6" && f.log[2] == "set 101 6");
  // live: ring B at rings 0 (the stock slot's ring A is the front)
  auto live = gr::Live(c1);
  CHECK(live.size() == 1 && live[0].first == 6 && live[0].second == 102);
  CHECK(gr::Copies(c1, 6, 102) == 1 && gr::Copies(c1, 7, 102) == 1 && gr::Copies(c1, 6, 101) == 0);
  CHECK(gr::Copies(c1, 0, 102) == 0 && gr::Copies(c1, 14, 102) == 0 && gr::Copies(c1, 6, 0) == 0);
  // left wraps to the last position, then back
  r = gr::Rotate(c1, 6, -1, f.G());
  CHECK(r.rotated && r.to.name == "rings" && r.to.index == 1 && f.w[6] == 0);
  r = gr::Rotate(c1, 6, -1, f.G());
  CHECK(r.rotated && r.to.index == 0 && r.placed && f.w[6] == 102);
  live = gr::Live(c1);
  CHECK(live.size() == 1 && live[0].second == 101);
  // the check refuses: dropped (the item leaves the ring), logged
  f.refuse = {101};
  r = gr::Rotate(c1, 6, -1, f.G());
  CHECK(r.rotated && r.to.Stock() && r.dropped && !r.placed && f.w[6] == 0);
  f.refuse.clear();
  CHECK(gr::Stored(c1, 6).size() == 1 && gr::Stored(c1, 6).begin()->second == 102);
  // a ring of one: nothing
  f.log.clear();
  r = gr::Rotate(c1, 12, 1, f.G());
  CHECK(!r.rotated && f.log.empty());
  r = gr::Rotate(c1, 6, 0, f.G());
  CHECK(!r.rotated && f.log.empty());
  // an item with no UUID is kept by id this run
  f.w[0] = 300;
  r = gr::Rotate(c1, 0, 1, f.G());
  CHECK(r.rotated && r.to.name == "spare" && f.w[0] == 0);
  r = gr::Rotate(c1, 0, 1, f.G());
  CHECK(r.rotated && r.to.Stock() && r.placed && f.w[0] == 300);
  std::printf("rotate: ok\n");
}

void TestDormant() {
  gr::Clear();
  Uuid c1;
  ids::Parse(kC1, &c1);
  // a saved ring: the familiar slot holds an item whose mod is off
  std::vector<uint8_t> chunk(2, 0);
  chunk[1] = 1;
  chunk.insert(chunk.end(), c1.b, c1.b + 16);
  chunk.insert(chunk.end(), {1, 0, 0, 0});
  chunk.insert(chunk.end(), {13, 1, 0, 0});
  chunk.insert(chunk.end(), {1, 0, 3, 0, 'f', 'a', 'm'});
  const Uuid off = U(250);
  chunk.insert(chunk.end(), off.b, off.b + 16);
  CHECK(gr::Decode(chunk.data(), chunk.size(), 1));
  CHECK(gr::Live(c1).empty());  // (not resolved: not live)
  Fake f;
  f.w[13] = 120;
  gr::RotateResult r = gr::Rotate(c1, 13, 1, f.G());
  CHECK(r.rotated && r.dormant && !r.placed && f.w[13] == 0);
  // rotated out with the slot still empty: the dormant item goes back to its position
  r = gr::Rotate(c1, 13, 1, f.G());
  CHECK(r.rotated && r.to.Stock() && r.placed && f.w[13] == 120);
  auto st = gr::Stored(c1, 13);
  CHECK(st.size() == 1 && st.begin()->first.name == "fam" && st.begin()->second == 0);
  // and it is saved again
  CHECK(gr::NeedsChunk());
  const std::vector<uint8_t> again = gr::Encode();
  CHECK(again == chunk);
  // an item a load kept for the slot (its mod is off) goes with the front that was live
  gr::Clear();
  static bool kept;
  kept = true;
  f.w[13] = 0;
  gr::Guest g = f.G();
  g.pending = [](uint32_t slot) {
    const bool give = kept && slot == 13;
    kept = kept && !give;
    return give ? U(250) : Uuid{};
  };
  CHECK(gr::Rotate(c1, 13, 1, g).rotated && !kept && f.w[13] == 0);
  CHECK(gr::Rotate(c1, 13, -1, f.G()).dormant);  // back at that front: still remembered
  std::printf("dormant: ok\n");
}

void TestSave() {
  gr::Clear();
  CHECK(!gr::NeedsChunk());
  Uuid c1;
  ids::Parse(kC1, &c1);
  Fake f;
  f.w[6] = 101;
  gr::Rotate(c1, 6, 1, f.G());  // front rings 0, stock 101 stored
  f.w[6] = 102;                 // rings 0 holds 102 (the front's: the stock word)
  const std::vector<uint8_t> enc = gr::Encode();
  gr::Clear();
  CHECK(!gr::NeedsChunk() && gr::Characters().empty());
  CHECK(gr::Decode(enc.data(), enc.size(), 1));
  CHECK(gr::Front(c1, 6).name == "rings" && gr::Front(c1, 6).index == 0 && gr::Stored(c1, 6).size() == 1 &&
        gr::Stored(c1, 6).at(gr::Pos{}) == 101);
  CHECK(gr::Encode() == enc);
  // malformed: cut short, a bad host, a bad name; what was read before the fault stays
  CHECK(!gr::Decode(enc.data(), enc.size() - 1, 1));
  std::vector<uint8_t> bad = enc;
  bad[2 + 20] = 15;  // (host 15)
  gr::Clear();
  CHECK(!gr::Decode(bad.data(), bad.size(), 1));
  bad = enc;
  bad[2 + 20 + 4 + 4] = 'R';  // (the front's name "rings" -> "Rings")
  CHECK(!gr::Decode(bad.data(), bad.size(), 1));
  CHECK(!gr::Decode(enc.data(), 1, 1) && !gr::Decode(enc.data(), enc.size(), 0) && !gr::Decode(enc.data(), enc.size(), 3));
  // a layout that lost the group: the items are kept and saved, not live
  gr::Clear();
  CHECK(gr::Decode(enc.data(), enc.size(), 1));
  CHECK(gr::Live(c1).size() == 1);
  const auto keep = gr::Ring(c1, 6);
  gr::SetLayouts({});
  CHECK(gr::Live(c1).empty() && gr::Copies(c1, 6, 101) == 0 && gr::Encode() == enc);
  // a ring with no positions left: no rotation, the front kept (its place is past the ring)
  f.log.clear();
  CHECK(!gr::Rotate(c1, 6, 1, f.G()).rotated && f.log.empty() && gr::FrontPlace(c1, 6) == 1);
  (void)keep;
  std::printf("save: ok\n");
}

// More groups and slots than a layout could have before (8 and 16): the parse, the ring, the live items and the save.
void TestManySlots() {
  Uuid c1;
  ids::Parse(kC1, &c1);
  std::string text = R"({"version": 1, "layouts": [{"character": ")" + kC1 + R"(", "groups": [)";
  for (int k = 0; k < 20; ++k)
    text += std::string(k ? "," : "") + R"({"name": "g)" + std::to_string(k) + R"(", "slots": )" + (k == 19 ? "300" : "20") +
            R"(, "accepts": [")" + (k % 2 ? "armor" : "weapon") + R"("]})";
  text += "]}]}";
  std::vector<std::string> log;
  const auto m = gr::ParseLayouts(text, &log);
  CHECK(log.empty() && m.size() == 1 && m.at(c1).size() == 20 && m.at(c1)[19].slots == 300);
  gr::SetLayouts(m);
  gr::Clear();
  const size_t count = 1 + 9 * 20 + 300;  // (the stock slot, g1 ... g17, g19)
  CHECK(gr::Ring(c1, 6).size() == count && gr::Ring(c1, 0).size() == 1 + 10 * 20);
  // an item in every position of the accessory ring, all the way round
  Fake f;
  auto item = [](size_t place) { return uint32_t(100 + place % 50); };
  f.w[6] = item(0);
  for (size_t k = 1; k < count; ++k) {
    const gr::RotateResult r = gr::Rotate(c1, 6, 1, f.G());
    CHECK(r.rotated && r.to_place == k && r.count == count && f.w[6] == 0);
    f.w[6] = item(k);
    CHECK(gr::ChunkVersion() == (k < 255 ? 1 : 2));  // (front + stored fit a u8: an older build reads the save)
  }
  CHECK(gr::Front(c1, 6).name == "g19" && gr::Front(c1, 6).index == 299);
  CHECK(gr::PosText(c1, gr::Front(c1, 6), "en") == "g19 300" && gr::Title("g19 300", count - 1, count) == "g19 300 < 481/481 >");
  CHECK(gr::Live(c1).size() == count - 1 && gr::Copies(c1, 6, item(1)) == 10);
  const std::vector<uint8_t> enc = gr::Encode();
  gr::Clear();
  CHECK(!gr::Decode(enc.data(), enc.size(), 1));
  gr::Clear();
  CHECK(gr::Decode(enc.data(), enc.size(), 2) && gr::Encode() == enc);
  CHECK(gr::Front(c1, 6).index == 299 && gr::Stored(c1, 6).size() == count - 1 &&
        gr::Stored(c1, 6).at(gr::Pos{"g19", 298}) == item(count - 2));
  CHECK(!gr::Decode(enc.data(), enc.size() - 1, 2));
  const gr::RotateResult r = gr::Rotate(c1, 6, 1, f.G());
  CHECK(r.to.Stock() && r.placed && f.w[6] == item(0));
  // few entries, but a slot past 255: version 2 too
  gr::Clear();
  gr::Rotate(c1, 6, -1, f.G());
  CHECK(gr::Front(c1, 6).index == 299 && gr::ChunkVersion() == 2);
  const std::vector<uint8_t> one = gr::Encode();
  gr::Clear();
  CHECK(gr::Decode(one.data(), one.size(), 2) && gr::Front(c1, 6).index == 299 && gr::Encode() == one);
  gr::Clear();
  std::printf("many slots: ok\n");
}

void TestTitles() {
  std::vector<std::string> log;
  gr::SetLayouts(gr::ParseLayouts(LayoutText(), &log));
  Uuid c1;
  ids::Parse(kC1, &c1);
  CHECK(gr::Title("Accessory", 0, 3) == "Accessory < 1/3 >" && gr::Title("Accessory", 2, 3) == "Accessory < 3/3 >");
  CHECK(gr::Title("Accessory", 3, 3) == "Accessory < ?/3 >" && gr::Title("Accessory", 0, 1) == "Accessory");
  CHECK(gr::PosText(c1, gr::Pos{"rings", 1}, "en") == "Rings 2" && gr::PosText(c1, gr::Pos{"rings", 0}, "ja") == "R 1");
  CHECK(gr::PosText(c1, gr::Pos{"fam", 0}, "de") == "Familiar" && gr::PosText(c1, gr::Pos{}, "en").empty());
  CHECK(gr::PosText(c1, gr::Pos{"gone", 0}, "en") == "gone");
  std::printf("titles: ok\n");
}

}  // namespace

// A replay's group items stand in for the live ones while it plays.
void TestReplayed() {
  std::vector<uint32_t> ids = {9};
  CHECK(!gr::Replayed(&ids) && ids == std::vector<uint32_t>{9});
  gr::SetReplay(std::vector<uint32_t>{});  // the groups were empty: that counts too
  CHECK(gr::Replayed(&ids) && ids.empty());
  gr::SetReplay(std::vector<uint32_t>{5, 5});
  CHECK(gr::Replayed(&ids) && ids == (std::vector<uint32_t>{5, 5}));
  gr::SetReplay(std::nullopt);
  CHECK(!gr::Replayed(&ids));
}

int main() {
  TestReplayed();
  TestHosts();
  TestLayouts();
  TestRotate();
  TestDormant();
  TestSave();
  TestManySlots();
  TestTitles();
  std::printf(g_fail ? "test_slot_groups: %d FAILED\n" : "test_slot_groups: ok\n", g_fail);
  return g_fail ? 1 : 0;
}
