// OpenHoD online: chapters synced by UUID (chsync.h). Run by src/online/tests/run_tests.cmd.
#include <cstdio>
#include <cstring>
#include <map>
#include <string>

#include "../game/chsync.h"

using namespace online::game;
using namespace online::game::chsync;

static int g_failures = 0;
#define CHECK(cond)                                               \
  do {                                                            \
    if (!(cond)) {                                                \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
      ++g_failures;                                               \
    }                                                             \
  } while (0)

static Uuid U(uint8_t tag) {
  Uuid u{};
  for (size_t i = 0; i < 16; ++i) u[i] = static_cast<uint8_t>(tag * 7 + i);
  return u;
}

// A PC's chapters: number -> UUID tag.
struct Pc {
  std::map<uint32_t, uint8_t> chapters;
  std::vector<Entry> Table() const {
    std::vector<Entry> t;
    for (auto [n, tag] : chapters) t.push_back({n, U(tag)});
    return t;
  }
  LocalOf Local() const {
    return [this](const Uuid& u, uint32_t* out) {
      for (auto [n, tag] : chapters)
        if (U(tag) == u) {
          *out = n;
          return true;
        }
      return false;
    };
  }
  UuidOf Of() const {
    return [this](uint32_t n, Uuid* out) {
      auto it = chapters.find(n);
      if (it == chapters.end()) return false;
      *out = U(it->second);
      return true;
    };
  }
};

namespace ct = hod::net::chartail;
constexpr uint8_t kHardFlag = ct::kWireHard;

// A stage start / a room state with this chapter, as the sender's port writes it.
static std::vector<uint8_t> Start(uint32_t chapter, bool hard = false) {
  std::vector<uint8_t> m(ct::kStartBytes, 0x5A);
  m[4] = static_cast<uint8_t>(ct::WireChapter(chapter) | (hard ? kHardFlag : 0));
  ct::Write(&m[ct::kStartStock], chapter);
  return m;
}
static std::vector<uint8_t> Room(uint32_t chapter, uint8_t op = 0) {
  std::vector<uint8_t> m((op ? 13 : 14) + ct::kTailBytes, 0x5A);
  m[0] = 0, m[1] = op;
  if (!op) m[13] = ct::WireChapter(chapter), ct::Write(&m[14], chapter);
  return m;
}
static uint32_t ChapterIn(uint32_t type, const std::vector<uint8_t>& m) {
  uint32_t n = 0xFFFFFFFF;
  ReadChapter(type, m.data(), static_cast<uint32_t>(m.size()), &n);
  return n;
}

static std::vector<uint8_t> Int(uint32_t v) { return {uint8_t(v >> 24), uint8_t(v >> 16), uint8_t(v >> 8), uint8_t(v)}; }

static const lobby::Property* Find(const std::vector<lobby::Property>& props, uint32_t id) {
  for (const auto& p : props)
    if (p.id == id) return &p;
  return nullptr;
}

int main() {
  // The user's case: the host has a level as chapter 22, the guest the same level as chapter 35. Official 1-11 match.
  Pc host, guest;
  for (uint8_t n = 1; n <= 11; ++n) host.chapters[n] = guest.chapters[n] = n;
  host.chapters[22] = 100;    // level A
  guest.chapters[35] = 100;   // level A here
  host.chapters[23] = 101;    // level B: the guest has not got it
  guest.chapters[22] = 102;   // level C: only the guest has it, at the host's A number
  host.chapters[24] = 103;    // level D: the same number on both
  guest.chapters[24] = 103;

  // Table wire.
  {
    std::vector<Entry> t = host.Table();
    t[0].normal = t[1].hard = true;
    t.push_back({300, Uuid{}, 0, true, true});   // (no UUID there: it is here for what is open)
    t.push_back({301, Uuid{}, 0, true, false});  // (and so may another)
    t.push_back({70000, U(200), 0x55, false, true});
    const uint64_t v = VersionOf(0x12345678, 9);
    const auto w = EncodeTable(t, v);
    CHECK(w.size() == kHeadBytes + t.size() * kEntryBytes && w[0] == kTableVersion && w[12] == t.size());
    std::vector<Entry> back;
    uint64_t got = 0;
    CHECK(DecodeTable(w.data(), w.size(), &back, &got) && back == t && got == v);
    // another version, short, long, unordered, duplicate UUID, a number of 2^31 and up: refused
    auto bad = w;
    bad[0] = kTableVersion + 1;
    CHECK(!DecodeTable(bad.data(), bad.size(), &back, &got));
    CHECK(!DecodeTable(w.data(), w.size() - 1, &back, &got));
    bad = w;
    bad.push_back(0);
    CHECK(!DecodeTable(bad.data(), bad.size(), &back, &got));
    const auto two = EncodeTable({{3, U(3)}, {5, U(5)}}, 1);
    bad = two;
    bad[kHeadBytes + 3] = 6;  // (6 then 5)
    CHECK(!DecodeTable(bad.data(), bad.size(), &back, &got));
    bad = two;
    std::memcpy(&bad[kHeadBytes + kEntryBytes + 5], &bad[kHeadBytes + 5], 16);
    CHECK(!DecodeTable(bad.data(), bad.size(), &back, &got));
    bad = two;
    bad[kHeadBytes + kEntryBytes] = 0x80;
    CHECK(!DecodeTable(bad.data(), bad.size(), &back, &got));
    bad = two;
    bad[9] = 0xFF;  // (a count that isn't the size's)
    CHECK(!DecodeTable(bad.data(), bad.size(), &back, &got));
    CHECK(!DecodeTable(nullptr, 0, &back, &got));
    // in order: 0, what is no number and repeats go (the first one stays)
    back = InOrder({{9, U(9)}, {0, U(1)}, {0x80000000u, U(2)}, {200, U(3)}, {4, U(4)}, {9, U(8)}, {7, U(4)}});
    CHECK(back.size() == 3 && back[0].number == 4 && back[1].number == 9 && back[1].uuid == U(9) && back[2].number == 200);
    // empty table; a thousand levels
    const auto none = EncodeTable({}, 0);
    CHECK(DecodeTable(none.data(), none.size(), &back, &got) && back.empty());
    std::vector<Entry> many;
    for (uint32_t n = 1; n <= 1000; ++n) {
      Entry e{n, U(1), n, true, n % 2 == 0};
      e.uuid[0] = static_cast<uint8_t>(n >> 8), e.uuid[1] = static_cast<uint8_t>(n);
      many.push_back(e);
    }
    const auto big = EncodeTable(many, v);
    CHECK(DecodeTable(big.data(), big.size(), &back, &got) && back == many);
  }

  // Which version is enough.
  CHECK(VersionReached(0, 0) && VersionReached(VersionOf(5, 3), 0));
  CHECK(VersionReached(VersionOf(5, 3), VersionOf(5, 3)) && VersionReached(VersionOf(5, 4), VersionOf(5, 3)));
  CHECK(!VersionReached(VersionOf(5, 2), VersionOf(5, 3)));
  CHECK(!VersionReached(VersionOf(6, 9), VersionOf(5, 3)) && !VersionReached(VersionOf(4, 9), VersionOf(5, 3)));  // another start

  // Where the chapter is, for any number.
  for (uint32_t n : {0u, 1u, 99u, 126u, 127u, 128u, 255u, 256u, 300u, 70000u, 0x7FFFFFFFu}) {
    for (bool hard : {false, true}) {
      const auto m = Start(n, hard);
      CHECK(ChapterIn(4, m) == n && (m[4] & kHardFlag) == (hard ? kHardFlag : 0));
    }
    CHECK(ChapterIn(5, Room(n)) == n);
    auto m = Start(5, true);
    PutChapter(4, m.data(), static_cast<uint32_t>(m.size()), n);
    CHECK(m == Start(n, true));
  }
  {
    uint32_t n = 0;
    const auto m4 = Start(5), m5 = Room(5);
    CHECK(!ReadChapter(4, m4.data(), 21, &n) && !ReadChapter(4, m4.data(), 24, &n) && !ReadChapter(4, nullptr, 25, &n));
    CHECK(!ReadChapter(5, m5.data(), 14, &n) && !ReadChapter(5, Room(5, 1).data(), 14 + ct::kTailBytes, &n));
    auto other = m5;
    other[0] = 1;  // (big-endian: 0x0100)
    CHECK(!ReadChapter(5, other.data(), static_cast<uint32_t>(other.size()), &n));
    for (uint32_t t : {0u, 1u, 2u, 3u, 6u, 7u, 8u, 9u, 10u, 15u, 17u}) CHECK(!ReadChapter(t, m4.data(), 25, &n));
    // the table version a member message names
    auto v = Room(5, 4);
    ct::Write64(&v[13 + 4], VersionOf(7, 2));
    CHECK(ct::TableVersion(5, v.data(), static_cast<uint32_t>(v.size())) == VersionOf(7, 2));
    CHECK(ct::TableVersion(5, v.data(), static_cast<uint32_t>(v.size()) - 1) == 0 && ct::TableVersion(4, m4.data(), 25) == 0);
  }

  const auto host_table = host.Table();
  const auto translate = [](const std::vector<Entry>* table, uint32_t type, std::vector<uint8_t>& m, const LocalOf& local,
                            const UuidOf& of = nullptr) {
    return TranslateMessage(table, type, m.data(), static_cast<uint32_t>(m.size()), local, of);
  };
  // Stage start (type 4) from the host, as the guest receives it.
  {
    auto msg = Start(22, true);
    const Mapped m = translate(&host_table, 4, msg, guest.Local());
    CHECK(m.how == How::kChanged && m.local == 35 && m.uuid == U(100) && msg == Start(35, true));
    // normal mode keeps the flag clear
    msg = Start(22);
    CHECK(translate(&host_table, 4, msg, guest.Local()).how == How::kChanged && msg == Start(35));
    // the same number on both: untouched
    msg = Start(24, true);
    CHECK(translate(&host_table, 4, msg, guest.Local()).how == How::kSame && msg == Start(24, true));
    msg = Start(3);
    CHECK(translate(&host_table, 4, msg, guest.Local()).how == How::kSame && msg == Start(3));
    // missing here: untouched, reported
    msg = Start(23);
    const Mapped miss = translate(&host_table, 4, msg, guest.Local());
    CHECK(miss.how == How::kMissing && miss.uuid == U(101) && msg == Start(23));
    // a number the host has no UUID for: kept
    msg = Start(50);
    const Mapped nu = translate(&host_table, 4, msg, guest.Local());
    CHECK(nu.how == How::kNoUuid && nu.local == 50 && msg == Start(50));
    // ... still kept when this PC has no UUID for that number either
    CHECK(translate(&host_table, 4, msg, guest.Local(), guest.Of()).how == How::kNoUuid && msg == Start(50));
    // ... the same with the number in the host's table and no UUID there
    auto with_none = host_table;
    with_none.push_back({50, Uuid{}, 0, true, false});
    CHECK(translate(&with_none, 4, msg, guest.Local(), guest.Of()).how == How::kNoUuid && msg == Start(50));
    // ... but a number the host has no UUID for while this PC's same number has one is another level: missing
    msg = Start(35);
    const Mapped two = translate(&host_table, 4, msg, guest.Local(), guest.Of());
    CHECK(two.how == How::kMissing && two.uuid == Uuid{} && msg == Start(35));
    CHECK(MapNumber(host_table, 35, guest.Local()).how == How::kNoUuid);  // (no ours_uuid_of: as before)
    // ... and one this PC has no chapter of at all is missing, never started (B-fork-dlc-set-counts-mods)
    const HasNumber has = [](uint32_t n) { return n <= 11 || n == 51; };
    const Mapped none = MapNumber(host_table, 50, guest.Local(), guest.Of(), has);
    CHECK(none.how == How::kMissing && none.uuid == Uuid{});
    CHECK(MapNumber(host_table, 51, guest.Local(), guest.Of(), has).how == How::kNoUuid);
    CHECK(MapNumber(host_table, 0, guest.Local(), guest.Of(), has).how == How::kNoUuid);  // (no chapter picked)
    // no table from the sender
    msg = Start(22);
    CHECK(translate(nullptr, 4, msg, guest.Local()).how == How::kNoTable && msg == Start(22));
    // a message with no chapter: kSame, untouched, table or not
    std::vector<uint8_t> m0(8, 22);
    CHECK(translate(nullptr, 0, m0, guest.Local()).how == How::kSame && m0 == std::vector<uint8_t>(8, 22));
    // numbers past a byte, on either side
    Pc far_host, far_guest;
    far_host.chapters = {{300, 100}, {5, 101}};
    far_guest.chapters = {{7, 100}, {70000, 101}};
    const auto far = far_host.Table();
    msg = Start(300, true);
    CHECK(translate(&far, 4, msg, far_guest.Local()).how == How::kChanged && msg == Start(7, true));
    msg = Start(5);
    CHECK(translate(&far, 4, msg, far_guest.Local()).how == How::kChanged && msg == Start(70000));
  }
  // Room state (type 5 sub-op 0).
  {
    auto msg = Room(22);
    CHECK(translate(&host_table, 5, msg, guest.Local()).how == How::kChanged && msg == Room(35));
    auto other = Room(22, 1);  // sub-op 1: no chapter
    CHECK(translate(&host_table, 5, other, guest.Local()).how == How::kSame && other == Room(22, 1));
  }
  // The other way: the guest's numbers to the host (the desync fingerprint).
  {
    const auto guest_table = guest.Table();
    CHECK(MapNumber(guest_table, 35, host.Local()).local == 22);
    CHECK(MapNumber(guest_table, 22, host.Local()).how == How::kMissing);  // level C
    CHECK(MapNumber(guest_table, 6, host.Local()).how == How::kSame);
  }
  // Tables by member.
  {
    Tables t;
    CHECK(!t.Has(7) && t.ToLocal(7, 22, guest.Local()).how == How::kNoTable);
    t.Set(7, host_table);
    CHECK(t.Has(7) && t.ToLocal(7, 22, guest.Local()).local == 35);
    CHECK(t.Contains(7, U(101)) && !t.Contains(7, U(102)) && !t.Contains(9, U(101)));
    t.Set(7, {{22, U(103)}});  // a new table replaces the old one
    CHECK(t.ToLocal(7, 22, guest.Local()).local == 24);
    t.Forget(7);
    CHECK(!t.Has(7) && !t.Get(7));
    // versions: a message waits for the one it names; an older one of the same start comes too late, another start's counts
    t.Set(7, host_table, VersionOf(5, 2));
    CHECK(t.Has(7) && t.Has(7, VersionOf(5, 2)) && !t.Has(7, VersionOf(5, 3)) && !t.Has(7, VersionOf(6, 1)));
    t.Set(7, {{22, U(103)}}, VersionOf(5, 1));
    CHECK(t.Get(7)->size() == host_table.size());
    t.Set(7, {{22, U(103)}}, VersionOf(4, 1));
    CHECK(t.Get(7)->size() == 1 && t.Has(7, VersionOf(4, 1)) && !t.Has(7, VersionOf(5, 2)));
    t.Set(8, host_table);
    t.Clear();
    CHECK(!t.Has(8));
  }
  // The advertisement: the host adds the UUID; the guest's search reads its own number.
  {
    std::vector<lobby::Property> props = {{0x10000005, Int(1)}, {kPropChapter, Int(22)}};
    AddChapterUuid(&props, host.Of());
    const auto* up = Find(props, kPropChapterUuid);
    CHECK(up && up->value.size() == 16 && std::memcmp(up->value.data(), U(100).data(), 16) == 0);
    // added twice (the ad is rebuilt): still one
    AddChapterUuid(&props, host.Of());
    int count = 0;
    for (const auto& p : props) count += p.id == kPropChapterUuid;
    CHECK(count == 1);

    auto found = props;
    const Mapped m = LocalizeAd(&found, guest.Local());
    CHECK(m.how == How::kChanged && m.local == 35);
    CHECK(!Find(found, kPropChapterUuid) && Find(found, kPropChapter)->value == Int(35));
    CHECK(Find(found, 0x10000005)->value == Int(1));

    // a chapter the guest has not got: hidden
    std::vector<lobby::Property> b = {{kPropChapter, Int(23)}};
    AddChapterUuid(&b, host.Of());
    const Mapped mb = LocalizeAd(&b, guest.Local());
    CHECK(mb.how == How::kMissing && Find(b, kPropChapter)->value == Int(kHiddenChapter) && !Find(b, kPropChapterUuid));

    // the same number: untouched
    std::vector<lobby::Property> d = {{kPropChapter, Int(24)}};
    AddChapterUuid(&d, host.Of());
    CHECK(LocalizeAd(&d, guest.Local()).how == How::kSame && Find(d, kPropChapter)->value == Int(24));

    // the host has no UUID for its number: no UUID property, the number kept
    std::vector<lobby::Property> n = {{kPropChapter, Int(60)}};
    AddChapterUuid(&n, host.Of());
    CHECK(!Find(n, kPropChapterUuid));
    const Mapped mn = LocalizeAd(&n, guest.Local());
    CHECK(mn.how == How::kNoUuid && Find(n, kPropChapter)->value == Int(60));
    // the host has no UUID for its 35, the guest's 35 is level A: hidden, never taken for it
    std::vector<lobby::Property> n35 = {{kPropChapter, Int(35)}};
    const Mapped m35 = LocalizeAd(&n35, guest.Local(), guest.Of());
    CHECK(m35.how == How::kMissing && Find(n35, kPropChapter)->value == Int(kHiddenChapter));
    std::vector<lobby::Property> n60 = {{kPropChapter, Int(60)}};
    CHECK(LocalizeAd(&n60, guest.Local(), guest.Of()).how == How::kNoUuid && Find(n60, kPropChapter)->value == Int(60));

    // ... hidden when this PC has no chapter of that number
    CHECK(LocalizeAd(&n60, guest.Local(), guest.Of(), [](uint32_t n) { return n != 60; }).how == How::kMissing &&
          Find(n60, kPropChapter)->value == Int(kHiddenChapter));

    // a stale UUID property with no chapter property: taken out on both sides
    // Survival: the room's level beside no chapter
    std::vector<lobby::Property> v = {{kPropSurvivalUuid, {1}}, {7, {2}}};
    AddSurvivalUuid(&v, 0, host.Of());
    CHECK(v.size() == 1 && v[0].id == 7);
    AddSurvivalUuid(&v, 22, host.Of());
    AddSurvivalUuid(&v, 22, host.Of());
    CHECK(v.size() == 2 && v[1].id == kPropSurvivalUuid && v[1].value.size() == 16);
    const auto only = [](uint32_t n) { return [n](uint32_t x) { return x == n; }; };
    for (const uint32_t plays : {35u, 36u}) {
      auto c = v;
      CHECK(TakeSurvivalUuid(&c, guest.Local(), only(plays)) == (plays == 35) && c.size() == 1 && c[0].id == 7);
      CHECK(TakeSurvivalUuid(&c, guest.Local(), only(0)) && c.size() == 1);  // (the game's own stage)
    }
    AddSurvivalUuid(&v, 9999, host.Of());  // (a level with no UUID: nobody else's)
    CHECK(v.size() == 2 && v[1].value.empty());
    bool missing = false;
    Uuid which{1};
    CHECK(!TakeSurvivalUuid(&v, guest.Local(), only(35), &missing, &which) && v.size() == 1 && missing && which == Uuid{});
    AddSurvivalUuid(&v, 22, host.Of());
    CHECK(!TakeSurvivalUuid(&v, guest.Local(), only(36), &missing, &which) && !missing && which != Uuid{});  // (here, but not for Survival)
    AddSurvivalUuid(&v, 22, host.Of());
    CHECK(!TakeSurvivalUuid(&v, [](const Uuid&, uint32_t*) { return false; }, only(35), &missing, &which) && missing && which != Uuid{} && v.size() == 1);
    std::vector<lobby::Property> s = {{kPropChapterUuid, std::vector<uint8_t>(16, 1)}};
    AddChapterUuid(&s, host.Of());
    CHECK(s.empty());
    s = {{kPropChapterUuid, std::vector<uint8_t>(16, 1)}};
    CHECK(LocalizeAd(&s, guest.Local()).how == How::kSame && s.empty());
    // a malformed UUID property: dropped, the number kept
    std::vector<lobby::Property> mf = {{kPropChapter, Int(22)}, {kPropChapterUuid, std::vector<uint8_t>(5, 1)}};
    CHECK(LocalizeAd(&mf, guest.Local()).how == How::kNoUuid && Find(mf, kPropChapter)->value == Int(22) &&
          !Find(mf, kPropChapterUuid));
    // no chapter property at all
    std::vector<lobby::Property> empty;
    AddChapterUuid(&empty, host.Of());
    CHECK(empty.empty() && LocalizeAd(&empty, guest.Local()).how == How::kSame);
  }
  CHECK(FormatUuid(U(0)) == "00010203-0405-0607-0809-0a0b0c0d0e0f");

  // Stage versions (T-recomp-fork-stage-version-check): the same UUID with other files on each PC.
  {
    // the fingerprint crosses the wire beside the UUID
    const std::vector<Entry> t = {{4, U(4), 0x0102030405060708ull}, {22, U(100), 0}};
    const auto w = EncodeTable(t, 0);
    uint64_t version = 1;
    CHECK(w.size() == kHeadBytes + 2 * kEntryBytes && kEntryBytes == 30 && w[0] == 4);
    std::vector<Entry> back;
    CHECK(DecodeTable(w.data(), w.size(), &back, &version) && version == 0 && back.size() == 2 &&
          back[0].fingerprint == 0x0102030405060708ull && back[1].fingerprint == 0);
    // the name crosses the wire beside it, cleaned on both sides; a length past the end or past the most is refused
    {
      const std::vector<Entry> n = {{12, U(12), 1, true, false, "Castle  of\nIllusion "},
                                    {13, U(13), 2, false, true, std::string(59, 'a') + "\xC3\xA9"}, {14, U(14), 3}};
      auto nw = EncodeTable(n, 7);
      CHECK(DecodeTable(nw.data(), nw.size(), &back, &version) && version == 7 && back.size() == 3 && back[0].normal && back[1].hard && back[0].name == "Castle of Illusion" &&
            back[1].name == std::string(59, 'a') && back[2].name.empty() && back[2].fingerprint == 3);
      Tables names;
      names.Set(5, back);
      CHECK(names.NameFor(5, U(12)) == "Castle of Illusion" && names.NameFor(5, U(1)).empty() && names.NameFor(6, U(12)).empty());
      nw[kHeadBytes + kEntryBytes] = 0x1B;  // (a control character the sender didn't take out)
      CHECK(DecodeTable(nw.data(), nw.size(), &back, &version) && back[0].name == "astle of Illusion");
      for (size_t cut = 0; cut < nw.size(); ++cut) CHECK(!DecodeTable(nw.data(), cut, &back, &version));
      nw[kHeadBytes + 29] = 200;
      CHECK(!DecodeTable(nw.data(), nw.size(), &back, &version));
      CHECK(online::game::CleanLabel("a\xFF" "b\xE2\x80\xAE" "c\xC0\xAF\xED\xA0\x80\xE6\xB4\x9E\xE6") == "abc\xE6\xB4\x9E");
    }
    // a version 1 table (17-byte entries) is refused
    std::vector<uint8_t> v1 = {1, 1, 4};
    const Uuid four = U(4);
    v1.insert(v1.end(), four.begin(), four.end());
    CHECK(!DecodeTable(v1.data(), v1.size(), &back, &version));

    Pc host, guest;
    host.chapters = {{22, 100}};
    guest.chapters = {{35, 100}};
    std::map<Uuid, uint64_t> guest_fp = {{U(100), 0xAAAAull}};
    const FingerprintOf gfp = [&](const Uuid& u) -> uint64_t {
      auto it = guest_fp.find(u);
      return it == guest_fp.end() ? 0 : it->second;
    };
    std::vector<Entry> ht = {{22, U(100), 0xAAAAull}};
    // same files: mapped as before
    Mapped m = MapNumber(ht, 22, guest.Local(), guest.Of(), nullptr, gfp);
    CHECK(m.how == How::kChanged && m.local == 35);
    // other files: kDifferent, with our number and the UUID (for the notice)
    ht[0].fingerprint = 0xBBBBull;
    m = MapNumber(ht, 22, guest.Local(), guest.Of(), nullptr, gfp);
    CHECK(m.how == How::kDifferent && m.local == 35 && m.uuid == U(100));
    CHECK(std::string(HowName(How::kDifferent)) == "different");
    // an unknown fingerprint on either side never refuses
    ht[0].fingerprint = 0;
    CHECK(MapNumber(ht, 22, guest.Local(), guest.Of(), nullptr, gfp).how == How::kChanged);
    ht[0].fingerprint = 0xBBBBull;
    guest_fp.clear();
    CHECK(MapNumber(ht, 22, guest.Local(), guest.Of(), nullptr, gfp).how == How::kChanged);
    CHECK(MapNumber(ht, 22, guest.Local(), guest.Of(), nullptr).how == How::kChanged);
    guest_fp[U(100)] = 0xAAAAull;
    // the receive buffer: room state and stage start are never translated to a different version
    auto start = Start(22, true), room = Room(22);
    m = TranslateMessage(&ht, 4, start.data(), static_cast<uint32_t>(start.size()), guest.Local(), guest.Of(), gfp);
    CHECK(m.how == How::kDifferent && start == Start(22, true));
    m = TranslateMessage(&ht, 5, room.data(), static_cast<uint32_t>(room.size()), guest.Local(), guest.Of(), gfp);
    CHECK(m.how == How::kDifferent && room == Room(22));
    // the tables keep the fingerprints; the host asks a member's fingerprint of a chapter
    Tables tables;
    tables.Set(7, ht);
    CHECK(tables.ToLocal(7, 22, guest.Local(), guest.Of(), nullptr, gfp).how == How::kDifferent);
    CHECK(tables.FingerprintFor(7, U(100)) == 0xBBBBull && tables.FingerprintFor(7, U(5)) == 0 &&
          tables.FingerprintFor(8, U(100)) == 0);
    // the Mod Loader's stage_fp.txt
    std::map<Uuid, uint64_t> fps;
    std::string why;
    const std::string text = "stagefp 1\n" + FormatUuid(U(100)) + " 00000000000000ff\n# a comment\n\n" +
                             FormatUuid(U(4)) + " 0123456789ABCDEF\r\n";
    CHECK(ParseFingerprints(text, &fps, &why) && fps.size() == 2 && fps[U(100)] == 0xffull &&
          fps[U(4)] == 0x0123456789ABCDEFull);
    CHECK(!ParseFingerprints("stagefp 2\n", &fps, &why) && fps.empty() && !why.empty());
    CHECK(!ParseFingerprints("stagefp 1\nnot-a-uuid 00\n", &fps, &why) && fps.empty());
    CHECK(!ParseFingerprints("stagefp 1\n" + FormatUuid(U(4)) + " 0000000000000000\n", &fps, &why));  // (0 = unknown)
    CHECK(!ParseFingerprints("stagefp 1\n" + FormatUuid(U(4)) + " 01\n" + FormatUuid(U(4)) + " 02\n", &fps, &why));
    CHECK(ParseFingerprints("stagefp 1\n", &fps, &why) && fps.empty());
  }

  std::printf(g_failures ? "test_chsync: %d failure(s)\n" : "test_chsync: all passed\n", g_failures);
  return g_failures ? 1 : 0;
}
