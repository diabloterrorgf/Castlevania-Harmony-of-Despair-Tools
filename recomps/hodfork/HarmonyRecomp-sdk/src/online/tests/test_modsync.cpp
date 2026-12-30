// OpenHoD online: a script mod's messages reach the same mod on the other PCs, the pure core (src/online/game/modsync.h).
#include <chrono>
#include <cstdio>
#include <cstring>
#include <map>
#include <string>
#include <vector>

#include "../game/modsync.h"

using namespace online::game::modsync;

static int g_fail = 0;
#define CHECK(x)                                               \
  do {                                                         \
    if (!(x)) {                                                \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #x); \
      ++g_fail;                                                \
    }                                                          \
  } while (0)

using Entry = std::array<uint8_t, 20>;

static Uuid U(uint8_t n) {
  Uuid u{};
  for (size_t i = 0; i < 16; ++i) u[i] = static_cast<uint8_t>(n * 7 + i + 1);
  return u;
}

// The engine's numbers (bh_net.h net_id_tag, net_tag_give): the id's hash, or the next free one.
static uint16_t HashTag(const std::string& id) {
  uint32_t h = 2166136261u;
  for (char c : id) h = (h ^ static_cast<uint8_t>(c)) * 16777619u;
  return static_cast<uint16_t>(0x8000u | ((h ^ (h >> 16)) & 0x7FFF));
}
struct Named {
  std::string id;
  uint8_t uuid;  // 0: none
};
static std::vector<Mod> Pc(const std::vector<Named>& order) {
  std::vector<Mod> mods;
  for (const Named& n : order) {
    Mod m;
    m.id = n.id;
    if (n.uuid) m.uuid = U(n.uuid);
    m.tag = HashTag(n.id);
    for (size_t i = 0; i < mods.size(); ++i)
      if (mods[i].tag == m.tag) m.tag = static_cast<uint16_t>(0x8000u | ((m.tag + 1) & 0x7FFF)), i = static_cast<size_t>(-1);
    mods.push_back(m);
  }
  return mods;
}
static uint16_t TagIn(const std::vector<Mod>& pc, const std::string& id) {
  for (const Mod& m : pc)
    if (m.id == id) return m.tag;
  return 0;
}

static void Put16(uint8_t* p, uint32_t v) { p[0] = uint8_t(v >> 8), p[1] = uint8_t(v); }
static Entry Make(uint32_t r4, uint32_t r9, uint32_t r10, float f1) {
  Entry e{};
  Put16(&e[0], r4), Put16(&e[2], r9), Put16(&e[4], r10);
  e[6] = 11, e[7] = 1, e[8] = 0x21, e[9] = 0x43, e[10] = 0xAA, e[16] = 1, e[17] = 2, e[18] = 3, e[19] = 0xBB;
  uint32_t w;
  std::memcpy(&w, &f1, 4);
  Put16(&e[12], w >> 16), Put16(&e[14], w & 0xFFFF);
  return e;
}
static Entry Of(Carrier c, uint16_t tag, uint32_t layout = 0x155) {
  switch (c) {
    case Carrier::kMessage: return Make(1234, tag, 0x4321, 0.f);
    case Carrier::kState: return Make(0x1553, tag, 0, 78.f);
    case Carrier::kHeld: return Make(0x1552, 0, tag, 16777215.f);  // (a high rule number: f1 full)
    default: return Make(0x0F0F, 0, 0x0E02, static_cast<float>((tag & 0x7FFF) | (layout << 15)));
  }
}
static constexpr Carrier kAll[] = {Carrier::kMessage, Carrier::kState, Carrier::kHeld, Carrier::kStream};

// `from`'s table as it goes over the wire
static void Hear(Tables& t, uint32_t vaddr, const std::vector<Mod>& from) {
  for (const auto& w : EncodeTable(from)) {
    Part p;
    CHECK(DecodePart(w.data(), w.size(), &p));
    t.Apply(vaddr, p);
  }
}

static void TestWire() {
  std::vector<Mod> many;
  for (int i = 0; i < 3000; ++i) {
    Mod m;
    m.tag = static_cast<uint16_t>(0x8000 + i);
    m.id = "mod-" + std::to_string(i) + std::string(static_cast<size_t>(i % 30), 'x');
    if (i % 3) m.uuid = U(static_cast<uint8_t>(i));
    for (int k = 0; k < i % 5; ++k) m.layouts.push_back(0xFEDCBA9876543210ull * static_cast<uint64_t>(i * 7 + k));
    many.push_back(m);
  }
  const auto parts = EncodeTable(many);
  CHECK(parts.size() > 3);
  std::vector<Mod> got;
  for (size_t i = 0; i < parts.size(); ++i) {
    Part p;
    CHECK(parts[i].size() <= kMaxPartBytes);
    CHECK(DecodePart(parts[i].data(), parts[i].size(), &p));
    CHECK(p.first == (i == 0) && p.last == (i + 1 == parts.size()));
    got.insert(got.end(), p.mods.begin(), p.mods.end());
    for (size_t cut : {size_t{0}, size_t{3}, size_t{10}, parts[i].size() - 1}) CHECK(!DecodePart(parts[i].data(), cut, &p));
  }
  CHECK(got.size() == many.size());
  for (size_t i = 0; i < got.size() && i < many.size(); ++i)
    CHECK(got[i].tag == many[i].tag && got[i].id == many[i].id && got[i].uuid == many[i].uuid && got[i].layouts == many[i].layouts);
  // no mods: one empty whole table
  const auto none = EncodeTable({});
  Part p;
  CHECK(none.size() == 1 && DecodePart(none[0].data(), none[0].size(), &p) && p.first && p.last && p.mods.empty());
  // what can't be listed is left out; what comes malformed is refused
  Mod bad{0x1234, {}, "a"}, odd{0x8001, {}, "a b"}, longid{0x8002, {}, std::string(48, 'a')}, ok{0x8003, {}, std::string(47, 'a')};
  const auto w = EncodeTable({bad, odd, longid, ok, ok});
  CHECK(w.size() == 1 && DecodePart(w[0].data(), w[0].size(), &p) && p.mods.size() == 1);
  auto x = w[0];
  x[0] = 1;
  CHECK(!DecodePart(x.data(), x.size(), &p));  // another version
  x = w[0], x[4] &= 0x7F;
  CHECK(!DecodePart(x.data(), x.size(), &p));  // no tag bit
  x = w[0], x[4 + 19] = '\n';
  CHECK(!DecodePart(x.data(), x.size(), &p));  // not an id
  x = w[0], x[4 + 18] = 0;
  CHECK(!DecodePart(x.data(), x.size(), &p));  // an empty id, bytes left over
  x = w[0], x.push_back(0);
  CHECK(!DecodePart(x.data(), x.size(), &p));
  x = w[0], x.back() = 1;
  CHECK(!DecodePart(x.data(), x.size(), &p));  // a layout that isn't there
}

// A table that would fill the memory: dropped, and the next good one is taken.
static void TestLargeLayouts() {
  Tables t;
  Mod m;
  m.id = "m", m.layouts.assign(60000, 5);
  Part p;
  size_t parts = 0;
  for (int i = 0; i < 200; ++i, ++parts) {
    m.tag = static_cast<uint16_t>(0x8000 + i);
    p.first = i == 0, p.last = i == 199, p.mods = {m};
    t.Apply(1, p);
  }
  CHECK(!t.Complete(1));
  Hear(t, 1, Pc({{"a", 1}}));
  CHECK(t.Complete(1));
}

// A character's record is used only when the sender has the same version of it: the whole hash, of that mod.
static void TestLayouts() {
  auto pc = [](uint16_t tag, std::vector<uint64_t> layouts) {
    Mod m;
    m.tag = tag, m.id = "chars", m.uuid = U(4), m.layouts = std::move(layouts);
    Mod o;
    o.tag = static_cast<uint16_t>(tag + 1), o.id = "other", o.uuid = U(5), o.layouts = {77};
    return std::vector<Mod>{m, o};
  };
  const uint64_t a = 0x1234567800000155ull, b = 0x8765432100000155ull;  // (the same low bits)
  Tables t;
  t.SetOurs(pc(0x8100, {a, 5}));
  CHECK(!t.HasLayout(1, 0x8100, a));  // (no table yet)
  Hear(t, 1, pc(0x9200, {5, a})), Hear(t, 2, pc(0x8100, {b, 5})), Hear(t, 3, {});
  CHECK(t.HasLayout(1, 0x8100, a) && t.HasLayout(1, 0x8100, 5) && !t.HasLayout(1, 0x8100, b) && !t.HasLayout(1, 0x8100, 77));
  CHECK(!t.HasLayout(2, 0x8100, a) && t.HasLayout(2, 0x8100, 5) && t.HasLayout(2, 0x8101, 77));
  CHECK(!t.HasLayout(3, 0x8100, a) && !t.HasLayout(4, 0x8100, a));
}

static void TestCarriers() {
  for (Carrier c : kAll) {
    const Entry was = Of(c, 0xBEEF);
    uint16_t tag = 0;
    CHECK(TagOf(was.data(), &tag) == c && tag == 0xBEEF);
    Entry e = was;
    SetTag(e.data(), c, 0x8001);
    CHECK(e == Of(c, 0x8001));  // (only the tag changed, a stream's layout bits kept)
    SetTag(e.data(), c, 0xBEEF);
    CHECK(e == was);
  }
  // entries that name no mod
  uint16_t tag = 7;
  const Entry others[] = {Make(1, 0, 0x0E01, 5.f),  Make(1, 0, 0x0E03, 5.f),       Make(1, 0, 0x0E04, 5.f),
                          Make(1, 0, 0x0E10, 5.f),  Make(1, 0, 0x0E1F, 5.f),       Make(1, 1, 0x7FFF, 5.f),
                          Make(1, 0x5352, 0x4F44, 0.f), Make(1, 0, 0x0E02, 1.5f), Make(1, 0, 0x0E02, -1.f),
                          Make(1, 0, 0x0E02, 16777216.f)};
  for (const Entry& e : others) CHECK(TagOf(e.data(), &tag) == Carrier::kNone && tag == 7);
  Entry sword = Of(Carrier::kMessage, 0xBEEF);
  sword[6] = 1;
  CHECK(TagOf(sword.data(), &tag) == Carrier::kNone);
  sword[6] = 11, sword[7] = 0;
  CHECK(TagOf(sword.data(), &tag) == Carrier::kNone);
}

static void TestMatch() {
  auto to = [](const std::vector<Mod>& ours, const std::vector<Mod>& theirs, const std::string& id) -> std::string {
    const auto m = Match(ours, theirs);
    auto it = m.find(TagIn(theirs, id));
    if (it == m.end()) return "";
    for (const Mod& o : ours)
      if (o.tag == it->second) return o.id;
    return "?";
  };
  // by UUID, also with another id; by id when one side has no UUID; two UUIDs with one id are two mods
  CHECK(to(Pc({{"new-name", 1}}), Pc({{"old-name", 1}}), "old-name") == "new-name");
  CHECK(to(Pc({{"a", 1}}), Pc({{"a", 0}}), "a") == "a");
  CHECK(to(Pc({{"a", 0}}), Pc({{"a", 1}}), "a") == "a");
  CHECK(to(Pc({{"a", 0}}), Pc({{"a", 0}}), "a") == "a");
  CHECK(to(Pc({{"a", 2}}), Pc({{"a", 1}}), "a").empty());
  CHECK(to(Pc({{"b", 0}}), Pc({{"a", 0}}), "a").empty());
  // a copied mod: two with one UUID on both PCs keep their own
  const auto two = Pc({{"a", 1}, {"b", 1}}), two2 = Pc({{"b", 1}, {"a", 1}});
  CHECK(to(two, two2, "a") == "a" && to(two, two2, "b") == "b");
  // never two of theirs to one of ours
  const auto theirs = Pc({{"a", 1}, {"b", 0}});
  CHECK(Match(Pc({{"b", 1}}), theirs).size() == 1);
  // the same UUID twice there and another id here: nothing says which
  CHECK(Match(Pc({{"c", 1}}), Pc({{"a", 1}, {"b", 1}})).empty());
}

// Two ids with one hash
static std::pair<std::string, std::string> Clash() {
  std::map<uint16_t, std::string> seen;
  for (int i = 0;; ++i) {
    const std::string id = "mod-" + std::to_string(i);
    auto [it, fresh] = seen.emplace(HashTag(id), id);
    if (!fresh) return {it->second, id};
  }
}

// The largest table there can be, every mod with one UUID: nothing is paired, and it doesn't take the game seconds (steps that
// grow with the square of the count would).
static void TestHugeTable() {
  std::vector<Mod> theirs(0x8000);
  for (uint32_t i = 0; i < theirs.size(); ++i)
    theirs[i].tag = static_cast<uint16_t>(0x8000 | i), theirs[i].id = "x" + std::to_string(i), theirs[i].uuid = U(1);
  std::vector<Mod> ours(1);
  ours[0].tag = 0x8001, ours[0].id = "mine", ours[0].uuid = U(1);
  const auto t0 = std::chrono::steady_clock::now();
  CHECK(Match(ours, theirs).empty());
  CHECK(std::chrono::steady_clock::now() - t0 < std::chrono::seconds(2));
}

static void TestTwoPcs() {
  const auto [c1, c2] = Clash();
  // PC A: c1, c2, nathan, extra, old. PC B: the same mods but `extra`, in another order.
  const auto a = Pc({{c1, 1}, {c2, 2}, {"nathan", 3}, {"extra", 4}, {"old", 0}});
  const auto b = Pc({{"old", 0}, {"nathan", 3}, {c2, 2}, {c1, 1}});
  CHECK(TagIn(a, c1) != TagIn(a, c2) && TagIn(b, c1) != TagIn(b, c2));
  CHECK(TagIn(a, c1) == TagIn(b, c2));  // (one number, two mods: what went wrong by number alone)
  constexpr uint32_t kA = 0x0A000001, kB = 0x0A000002;
  Tables at_a, at_b;
  at_a.SetOurs(a), at_b.SetOurs(b);
  uint16_t local = 0;
  // before the tables: a number of ours is never taken for our mod; another one is left as it is
  CHECK(at_b.ToLocal(kA, TagIn(a, c1), &local) == How::kUnknown);
  CHECK(at_b.ToLocal(0, TagIn(a, c1), &local) == How::kUnknown);
  CHECK(at_b.ToLocal(kA, TagIn(a, "extra"), &local) == How::kNobody && local == TagIn(a, "extra"));
  CHECK(!at_b.Complete(kA) && at_b.Lacking(TagIn(b, "old")).empty());
  Hear(at_a, kB, b), Hear(at_b, kA, a);
  CHECK(at_a.Complete(kB) && at_b.Complete(kA));
  auto both = [&](const std::vector<Mod>& from, const std::vector<Mod>& to, const Tables& at, uint32_t vaddr) {
    for (const Mod& m : from) {
      const uint16_t want = TagIn(to, m.id);
      for (Carrier c : kAll) {
        Entry e = Of(c, m.tag);
        uint16_t tag = 0;
        CHECK(TagOf(e.data(), &tag) == c);
        Mod theirs;
        const How how = at.ToLocal(vaddr, tag, &local, &theirs);
        CHECK(theirs.id == m.id);
        if (!want) {
          CHECK(how == How::kMissing);
          continue;
        }
        CHECK(how == (want == m.tag ? How::kKeep : How::kChanged) && local == want);
        SetTag(e.data(), c, local);
        CHECK(e == Of(c, want));
      }
    }
  };
  both(a, b, at_b, kA);
  both(b, a, at_a, kB);
  // who lacks what
  Mod ours;
  CHECK(at_a.Lacking(TagIn(a, "extra"), &ours) == std::vector<uint32_t>{kB} && ours.id == "extra");
  CHECK(at_a.Lacks(kB, TagIn(a, "extra")) && !at_a.Lacks(kB, TagIn(a, "old")) && !at_a.Lacks(kB, TagIn(a, c2)));
  CHECK(at_b.Lacking(TagIn(b, c1)).empty() && at_b.Lacking(0x8000).empty());
  // a number that isn't in their whole table but is ours
  const auto lone = Pc({{"lone", 9}});
  at_b.SetOurs(Pc({{"old", 0}, {"nathan", 3}, {c2, 2}, {c1, 1}, {"lone", 9}}));
  CHECK(at_b.ToLocal(kA, TagIn(lone, "lone"), &local) == How::kUnknown);
  // a mod of ours more: matched again, without a new table
  at_b.SetOurs(a);
  CHECK(at_b.ToLocal(kA, TagIn(a, "extra"), &local) == How::kKeep);
  at_b.SetOurs({});
  CHECK(at_b.ToLocal(kA, TagIn(a, c1), &local) == How::kMissing);
  at_b.Forget(kA);
  CHECK(!at_b.Complete(kA));
}

static void TestParts() {
  Tables t;
  t.SetOurs(Pc({{"a", 1}, {"b", 2}}));
  const uint16_t ta = TagIn(t.Ours(), "a"), tb = TagIn(t.Ours(), "b");
  uint16_t local = 0;
  const std::vector<Mod> old{{0x9001, U(1), "a"}}, p1{{0x9002, U(1), "a"}}, p2{{0x9003, U(2), "b"}};
  t.Apply(1, {true, true, old});
  CHECK(t.ToLocal(1, 0x9001, &local) == How::kChanged && local == ta);
  // a new table: the old one stands until the last part is here
  t.Apply(1, {true, false, p1});
  CHECK(t.Complete(1) && t.ToLocal(1, 0x9001, &local) == How::kChanged && local == ta);
  t.Apply(1, {false, true, p2});
  CHECK(t.ToLocal(1, 0x9002, &local) == How::kChanged && local == ta);
  CHECK(t.ToLocal(1, 0x9003, &local) == How::kChanged && local == tb);
  CHECK(t.ToLocal(1, 0x9001, &local) == How::kNobody);  // (no mod here has that number)
  t.Apply(1, {false, true, old});  // (a part of no table)
  CHECK(t.ToLocal(1, 0x9003, &local) == How::kChanged);
  t.Apply(2, {false, true, old});
  CHECK(!t.Complete(2));
  t.Apply(2, {true, false, old});
  CHECK(!t.Complete(2));
  t.Clear();
  CHECK(!t.Complete(1) && t.Ours().size() == 2);
}

int main() {
  TestWire();
  TestLayouts();
  TestLargeLayouts();
  TestCarriers();
  TestMatch();
  TestHugeTable();
  TestTwoPcs();
  TestParts();
  std::printf(g_fail ? "test_modsync: %d failed\n" : "test_modsync: ok\n", g_fail);
  return g_fail ? 1 : 0;
}
