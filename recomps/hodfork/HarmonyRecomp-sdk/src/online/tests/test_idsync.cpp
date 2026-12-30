// OpenHoD online: characters and items synced by UUID, the pure core (src/online/game/idsync.h).
#include <cstdio>
#include <cstring>
#include <map>
#include <vector>

#include "../game/idsync.h"
#include "../../hod/net/char_tail.h"
#include "../../hod/items/items.h"
#include "../../hod/net/loadout_wire.h"

using namespace online::game::idsync;

static int g_fail = 0;
#define CHECK(x)                                                    \
  do {                                                              \
    if (!(x)) {                                                     \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #x);      \
      ++g_fail;                                                     \
    }                                                               \
  } while (0)

static Uuid U(uint32_t tag) {
  Uuid u{};
  for (size_t i = 0; i < 16; ++i) u[i] = static_cast<uint8_t>(tag * 13 + i * 3 + (tag >> 8));
  for (size_t i = 0; i < 4; ++i) u[12 + i] = static_cast<uint8_t>(tag >> (24 - 8 * i));  // (one tag, one UUID)
  return u;
}
static Uuid Official(uint32_t n) { return U(0x10000 + n); }

// A PC: its official numbers (1..official_max, the same UUID everywhere) and its mod numbers.
struct Pc {
  uint32_t official_max = 11;
  std::map<uint32_t, uint32_t> mods;  // number -> UUID tag
  std::vector<Entry> Table() const {
    std::vector<Entry> t;
    for (auto [n, tag] : mods) t.push_back({n, U(tag)});
    return t;
  }
  Local L() const {
    Local l;
    l.number_of = [this](const Uuid& u, uint32_t* out) {
      for (auto [n, tag] : mods)
        if (U(tag) == u) return *out = n, true;
      for (uint32_t n = 1; n <= official_max; ++n)
        if (Official(n) == u) return *out = n, true;
      return false;
    };
    l.uuid_of = [this](uint32_t n, Uuid* out) {
      if (auto it = mods.find(n); it != mods.end()) return *out = U(it->second), true;
      if (n >= 1 && n <= official_max) return *out = Official(n), true;
      return false;
    };
    l.official_uuid_of = [this](uint32_t n, Uuid* out) {
      if (n >= 1 && n <= official_max) return *out = Official(n), true;
      return false;
    };
    return l;
  }
};

int main() {
  // ---- the wire
  {
    std::vector<Entry> t = {{40, U(7)}, {17, U(5)}, {17, U(6)}};  // (unsorted, a duplicate number: the first kept)
    const auto parts = EncodeTable(Content::kCharacter, t);
    CHECK(parts.size() == 1);
    Part p;
    CHECK(DecodePart(parts[0].data(), parts[0].size(), &p));
    CHECK(p.content == Content::kCharacter && p.first && p.entries.size() == 2);
    CHECK(p.entries[0].number == 17 && p.entries[1].number == 40 && p.entries[1].uuid == U(7));
    // an empty table is one empty first part
    const auto e = EncodeTable(Content::kItem, {});
    CHECK(e.size() == 1 && DecodePart(e[0].data(), e[0].size(), &p) && p.first && p.entries.empty() &&
          p.content == Content::kItem);
    CHECK(p.last);  // (one part: first and last)
    CHECK(DecodePart(parts[0].data(), parts[0].size(), &p) && p.first && p.last);
    // malformed
    auto bad = parts[0];
    bad[0] = 9;
    CHECK(!DecodePart(bad.data(), bad.size(), &p));
    bad = parts[0];
    bad[1] = 2;  // chapters: not this module's
    CHECK(!DecodePart(bad.data(), bad.size(), &p));
    bad = parts[0];
    bad.pop_back();
    CHECK(!DecodePart(bad.data(), bad.size(), &p));
    bad = parts[0];
    std::swap(bad[6 + 3], bad[33 + 3]);  // numbers out of order
    CHECK(!DecodePart(bad.data(), bad.size(), &p));
    CHECK(!DecodePart(nullptr, 6, &p));
    // a long table goes in parts; Apply puts them back together
    std::vector<Entry> big;
    for (uint32_t i = 0; i < 2500; ++i) big.push_back({10000 + i, U(i)});
    const auto bp = EncodeTable(Content::kItem, big);
    CHECK(bp.size() == 3);
    // with names: they come through, and no part is larger than the most
    {
      auto named = big;
      for (Entry& x : named) x.name = "The item number " + std::to_string(x.number) + " of a large mod";
      const auto np = EncodeTable(Content::kItem, named);
      Tables nt;
      size_t entries = 0;
      for (const auto& w : np) {
        Part q;
        CHECK(w.size() <= kMaxPartBytes && DecodePart(w.data(), w.size(), &q));
        entries += q.entries.size(), nt.Apply(7, q);
      }
      CHECK(np.size() > 3 && entries == 2500 && nt.Complete(7, Content::kItem));
      CHECK(nt.NameFor(7, Content::kItem, U(2499)) == named[2499].name && nt.NameFor(7, Content::kCharacter, U(1)).empty());
      auto cut = np[0];
      Part q;
      for (size_t n = 0; n < cut.size(); n += 7) CHECK(!DecodePart(cut.data(), n, &q));
      cut[6 + 20] = 61;
      CHECK(!DecodePart(cut.data(), cut.size(), &q));
    }
    // a character's entry also has its stand-in and its mod's title; no byte short, none over
    {
      std::vector<Entry> chars = {{0x120, U(1), "Hero", 1, "Hero Mod"}, {0x121, U(2), "", 0, ""}, {0x122, U(3), "X", 16, std::string(200, 'm')}};
      const auto cp = EncodeTable(Content::kCharacter, chars);
      Part q;
      CHECK(cp.size() == 1 && DecodePart(cp[0].data(), cp[0].size(), &q) && q.entries.size() == 3);
      CHECK(q.entries[0].name == "Hero" && q.entries[0].template_id == 1 && q.entries[0].mod == "Hero Mod");
      CHECK(q.entries[1].template_id == 0 && q.entries[1].mod.empty() && q.entries[2].template_id == 16 && q.entries[2].mod.size() == 60);
      for (size_t n = 0; n < cp[0].size(); ++n) CHECK(!DecodePart(cp[0].data(), n, &q));
      auto over = cp[0];
      over.push_back(0);
      CHECK(!DecodePart(over.data(), over.size(), &q));
      Tables ct;
      CHECK(DecodePart(cp[0].data(), cp[0].size(), &q));
      ct.Apply(7, q);
      CHECK(ct.Find(7, Content::kCharacter, U(1)).mod == "Hero Mod" && ct.Find(7, Content::kCharacter, U(9)).mod.empty() &&
            ct.Find(8, Content::kCharacter, U(1)).template_id == 0);
      // (the longest names: no part over the most)
      chars.clear();
      for (uint32_t i = 0; i < 1500; ++i) chars.push_back({0x1000 + i, U(i), std::string(60, 'n'), 3, std::string(60, 'm')});
      size_t n = 0;
      for (const auto& w : EncodeTable(Content::kCharacter, chars)) {
        CHECK(w.size() <= kMaxPartBytes && DecodePart(w.data(), w.size(), &q));
        n += q.entries.size();
      }
      CHECK(n == 1500);
    }
    Tables tables;
    for (size_t i = 0; i < bp.size(); ++i) {
      Part q;
      CHECK(DecodePart(bp[i].data(), bp[i].size(), &q));
      CHECK(q.first == (i == 0) && q.last == (i + 1 == bp.size()));
      tables.Apply(7, q);
      // (whole only once its last part came: a member is never judged on part of its table)
      CHECK(tables.Complete(7, Content::kItem) == (i + 1 == bp.size()));
    }
    // an exact multiple of a part's size: the last full part says so (no trailing empty part)
    std::vector<Entry> two;
    for (uint32_t i = 0; i < 2 * kMaxPerPart; ++i) two.push_back({20000 + i, U(i)});
    const auto tp = EncodeTable(Content::kItem, two);
    CHECK(tp.size() == 2);
    {
      Part q;
      CHECK(DecodePart(tp[0].data(), tp[0].size(), &q) && q.first && !q.last);
      CHECK(DecodePart(tp[1].data(), tp[1].size(), &q) && !q.first && q.last);
    }
    Pc empty;
    CHECK(tables.Has(7, Content::kItem) && !tables.Has(7, Content::kCharacter));
    CHECK(!tables.Complete(7, Content::kCharacter) && !tables.Complete(8, Content::kItem));
    CHECK(tables.Contains(7, Content::kItem, U(2499), empty.L()));
    // a new first part replaces
    Part again;
    CHECK(DecodePart(e[0].data(), e[0].size(), &again));
    tables.Apply(7, again);
    CHECK(!tables.Contains(7, Content::kItem, U(2499), empty.L()));
    // (an official one: every PC has it; another that is not in their table: they don't)
    CHECK(tables.Contains(7, Content::kItem, Official(3), empty.L()));
    CHECK(!tables.Contains(7, Content::kItem, U(4242), empty.L()));
    CHECK(tables.Complete(7, Content::kItem));
    // a part after the table's last one, and one past the most a table may hold, are not taken
    Part extra;
    CHECK(DecodePart(bp[1].data(), bp[1].size(), &extra) && !extra.first);
    tables.Apply(7, extra);
    CHECK(!tables.Contains(7, Content::kItem, U(1000), empty.L()));
    {
      Part some;
      some.first = true;
      some.entries = {{5, U(50000)}};
      tables.Apply(9, some);
      Part flood;
      flood.last = true;
      flood.entries.assign(kMaxEntries, Entry{7, U(60000)});
      tables.Apply(9, flood);
      CHECK(!tables.Complete(9, Content::kItem) && !tables.Contains(9, Content::kItem, U(60000), empty.L()));
      CHECK(tables.Contains(9, Content::kItem, U(50000), empty.L()));
    }
    tables.Forget(7);
    CHECK(!tables.Complete(7, Content::kItem) && !tables.Has(7, Content::kItem));
    // forgotten between two parts (the host's word that it was offline came late): never the second half as its table
    for (size_t i = 0; i < bp.size(); ++i) {
      Part q;
      CHECK(DecodePart(bp[i].data(), bp[i].size(), &q));
      if (i == 1) tables.Forget(7);
      tables.Apply(7, q);
    }
    CHECK(!tables.Complete(7, Content::kItem) && !tables.Has(7, Content::kItem));
  }

  // ---- characters: the host has mod character "Maria" as 17, the guest as 20; "Julius" only on the host (18);
  // the guest has "Richter" at 18, which the host hasn't got.
  Pc host, guest;
  host.mods = {{17, 500}, {18, 501}};
  guest.mods = {{20, 500}, {18, 502}};
  const auto ht = host.Table();
  {
    CHECK(MapNumber(&ht, 17, guest.L()).how == How::kChanged && MapNumber(&ht, 17, guest.L()).local == 20);
    const Mapped j = MapNumber(&ht, 18, guest.L());
    CHECK(j.how == How::kMissing && j.uuid == U(501));  // never the guest's own 18
    CHECK(MapNumber(&ht, 3, guest.L()).how == How::kSame && MapNumber(&ht, 3, guest.L()).local == 3);  // official
    CHECK(MapNumber(nullptr, 17, guest.L()).how == How::kNoTable);
    // a number the host has no UUID for: kept when the guest has none either, missing when the guest's is something
    const Mapped n = MapNumber(&ht, 30, guest.L());
    CHECK(n.how == How::kNoUuid && n.local == 30);
    const auto gt = guest.Table();
    const Mapped other = MapNumber(&ht, 20, guest.L());  // (the guest's 20 is Maria; the host's 20 is unknown there)
    CHECK(other.how == How::kMissing && other.uuid == Uuid{});
    // the reverse direction
    CHECK(MapNumber(&gt, 20, host.L()).local == 17);
    CHECK(MapNumber(&gt, 18, host.L()).how == How::kMissing && MapNumber(&gt, 18, host.L()).uuid == U(502));
  }

  // ---- characters by run id: any count, each PC its own order; a number from the network that names nothing here
  {
    Pc a, b;
    for (uint32_t i = 0; i < 1500; ++i) {
      a.mods[0x120 + (i / 0xE0) * 0x100 + i % 0xE0] = 1000 + i;
      const uint32_t j = 1499 - i;  // (installed the other way round, and every 7th not here)
      if (i % 7) b.mods[0x120 + (j / 0xE0) * 0x100 + j % 0xE0] = 1000 + i;
    }
    Tables t;
    const auto parts = EncodeTable(Content::kCharacter, a.Table());
    CHECK(parts.size() == 2);  // (the number goes as a u32)
    for (const auto& w : parts) {
      Part p;
      CHECK(DecodePart(w.data(), w.size(), &p));
      t.Apply(3, p);
    }
    Local l = b.L();
    l.holds = [](uint32_t n) { return n == 14; };
    bool right = true;
    for (const auto& [n, tag] : a.mods) {
      const Mapped r = t.ToLocal(3, Content::kCharacter, n, l);
      if ((tag - 1000) % 7) right = right && (r.how == How::kChanged || r.how == How::kSame) && b.mods.at(r.local) == tag;
      else right = right && r.how == How::kMissing && r.uuid == U(tag) && r.local == 0;
    }
    CHECK(right);
    // no UUID on either side: kept only when our game holds something with that number
    CHECK(t.ToLocal(3, Content::kCharacter, 14, l).how == How::kNoUuid);
    for (uint32_t n : {12u, 17u, 0x20u, 0xFFu, 0x103u, 0xFFFFFFFFu})
      CHECK(t.ToLocal(3, Content::kCharacter, n, l).how == How::kMissing);
  }

  // ---- message fields
  {
    // type 5 sub-op 0 (14 bytes): id at 2
    uint8_t m0[14] = {0, 0, 17, 3, 1, 0, 0, 0, 0, 0, 0, 0, 1, 22};
    auto f = Fields(5, m0, 14);
    CHECK(f.size() == 1 && f[0].content == Content::kCharacter && f[0].offset == 2 && f[0].width == 1);
    CHECK(ReadField(m0, f[0]) == 17);
    Tables t;
    Part hp;
    const auto w = EncodeTable(Content::kCharacter, ht);
    CHECK(DecodePart(w[0].data(), w[0].size(), &hp));
    t.Apply(1, hp);
    const Mapped r = t.ToLocal(1, Content::kCharacter, ReadField(m0, f[0]), guest.L());
    CHECK(r.how == How::kChanged);
    WriteField(m0, f[0], r.local);
    CHECK(m0[2] == 20 && m0[3] == 3 && m0[13] == 22);  // (only the id byte)
    // sub-ops 1 and 4: the same place; 3 and 5: none
    for (uint8_t op : {1, 4}) {
      uint8_t m[13] = {0, op, 9};
      CHECK(Fields(5, m, 13).size() == 1 && ReadField(m, Fields(5, m, 13)[0]) == 9);
    }
    for (uint8_t op : {3, 5, 6}) {
      uint8_t m[13] = {0, op, 9};
      CHECK(Fields(5, m, 13).empty());
    }
    uint8_t big_op[13] = {1, 0, 9};  // (0x0100)
    CHECK(Fields(5, big_op, 13).empty());
    CHECK(Fields(5, m0, 2).empty());
    // sub-op 2 (pick): a u32 at 2
    uint8_t m2[10] = {0, 2, 0, 0, 0, 17, 0, 0, 0, 1};
    f = Fields(5, m2, 10);
    CHECK(f.size() == 1 && f[0].width == 4 && ReadField(m2, f[0]) == 17);
    WriteField(m2, f[0], 20);
    CHECK(m2[2] == 0 && m2[5] == 20 && m2[9] == 1);
    CHECK(Fields(5, m2, 5).empty());
    // sub-ops 0/1/4 with the fork's character tail (hod/net/char_tail.h, after the chapter and the table version; the look's
    // 16 bytes follow it): the tail's
    // u32 is the field (a run id past a byte), not the byte at 2
    for (uint8_t op : {0, 1, 4}) {
      const uint32_t stock = op == 0 ? 14 : 13, head = hod::net::chartail::kHeadBytes;
      std::vector<uint8_t> mt(stock + head + 4 + 16, 0);
      mt[1] = op;
      mt[2] = 0x20;
      mt[stock + head + 2] = 0x01;
      mt[stock + head + 3] = 0x20;  // (run id 0x120)
      f = Fields(5, mt.data(), uint32_t(mt.size()));
      CHECK(f.size() == 1 && f[0].offset == int(stock + head) && f[0].width == 4 && ReadField(mt.data(), f[0]) == 0x120);
      CHECK(Fits(f[0], 0x120));
      WriteField(mt.data(), f[0], 0x345);
      CHECK(mt[stock + head + 2] == 3 && mt[stock + head + 3] == 0x45 && mt[2] == 0x20);
      // (one byte off the fork's length: the stock byte again)
      f = Fields(5, mt.data(), uint32_t(mt.size() - 1));
      CHECK(f.size() == 1 && f[0].offset == 2 && f[0].width == 1);
      f = Fields(5, mt.data(), stock + head + 4);  // (no look)
      CHECK(f.size() == 1 && f[0].offset == 2 && f[0].width == 1);
    }
    // a pick with the look after its 10 bytes: the same field
    std::vector<uint8_t> mp(26, 0xFF);
    mp[0] = 0, mp[1] = 2, mp[2] = mp[3] = 0, mp[4] = 1, mp[5] = 0x20;
    f = Fields(5, mp.data(), 26);
    CHECK(f.size() == 1 && f[0].offset == 2 && f[0].width == 4 && ReadField(mp.data(), f[0]) == 0x120);
    // type 2: the fork's loadout form (hod/net/loadout_wire.h): count x {u32 slot, u32 id} from EntriesAt(0)
    namespace lo = hod::net::loadout;
    std::vector<uint8_t> mv(lo::SizeFor(17), 0);
    uint8_t* m = mv.data();
    m[0] = lo::kFormat;
    m[7] = 1;
    m[3] = 17;
    for (uint32_t i = 0; i < 17; ++i) {
      uint8_t* e = m + lo::EntriesAt(0) + 8 * i + 2;
      e[1] = static_cast<uint8_t>(i < 15 ? i : 20 + i);   // (two extra slots: 35, 36)
      e[2] = 0x00;
      e[3] = static_cast<uint8_t>(i == 3 ? 0x71 : 0);     // (slot 3: an extension id 0x00710000 + 3)
      e[4] = 0x12;
      e[5] = static_cast<uint8_t>(i);
    }
    const uint32_t mlen = static_cast<uint32_t>(mv.size());
    f = Fields(2, m, mlen);
    CHECK(f.size() == 17 && f[3].slot == 3 && f[3].width == 4 && ReadField(m, f[3]) == 0x00711203);
    CHECK(f[15].slot == 35 && f[16].slot == 36 && ReadField(m, f[16]) == 0x1210);
    WriteField(m, f[3], 0x00720005);
    const uint8_t* e3 = m + lo::EntriesAt(0) + 24;
    CHECK(e3[2] == 0 && e3[3] == 3 && e3[4] == 0 && e3[5] == 0x72 && e3[7] == 5 && e3[8] == 0);
    CHECK(Fits(f[3], 0xFFFFFFFFu));  // (every item id fits now)
    CHECK(Fields(2, m, mlen - 1).empty() && Fields(2, m, mlen + 8).empty() && Fields(2, m, 59).empty());
    m[0] = lo::kFormat + 1;
    CHECK(Fields(2, m, mlen).empty());
    m[0] = lo::kFormat;
    // (a later part: its entries start after the head, a slot past 16 bits)
    uint8_t part[24] = {lo::kFormat, 7, 0, 2, 0, 3, 0, 1, 0, 1, 0x11, 0x70, 0, 0, 0x12, 0x34, 0, 1, 0x11, 0x71, 0, 0, 0, 9};
    f = Fields(2, part, 24);
    CHECK(f.size() == 2 && f[0].offset == 12 && f[0].slot == 70000 && ReadField(part, f[0]) == 0x1234 &&
          f[1].slot == 70001 && ReadField(part, f[1]) == 9);
    uint8_t stock[110] = {0x12, 3, 0, 3};  // (the stock form: no fields, never rewritten as ours)
    CHECK(Fields(2, stock, 110).empty());
    CHECK(EmptyLoadoutValue(0) == kBareKnuckles && EmptyLoadoutValue(1) == kBareKnuckles && EmptyLoadoutValue(2) == 0 &&
          EmptyLoadoutValue(35) == 0);
    CHECK(Fits({Content::kCharacter, 2, 1}, 0xFF) && !Fits({Content::kCharacter, 2, 1}, 0x100));
    // type 14: only event code 10
    uint8_t g[28] = {0, 0, 0, 5, 0, 0, 0, 10, 0, 0, 0, 0, 0, 0, 0, 12, 0, 0, 0x09, 0x10};
    f = Fields(14, g, 28);
    CHECK(f.size() == 1 && f[0].offset == 16 && ReadField(g, f[0]) == 0x0910);
    g[7] = 11;
    CHECK(Fields(14, g, 28).empty());
    for (uint32_t ty : {0u, 1u, 3u, 4u, 6u, 9u, 10u, 15u, 17u}) CHECK(Fields(ty, m, mlen).empty());
    CHECK(Fields(2, nullptr, mlen).empty());
  }

  // ---- items inside player records (MapRecordItem: PASH cast entries, the PAMA guardian soul)
  {
    namespace hi = hod::items;
    const uint32_t T[17] = {0, 1, 41, 51, 551, 1551, 1651, 1851, 1861, 2061, 2161, 2211, 2221, 2321, 7321, 8321, 8331};
    auto ext = [](uint32_t type, uint32_t off) { return hi::kExtBase + (type << hi::kExtShift) + off; };
    // the sender: mod glyph A (ext 9/0), mod soul B (ext 6/0), mod glyph C (ext 9/1), mod soul D (ext 6/1);
    // this PC: A at ext 9/4 (glyph index 104), no B, C as a spell (ext 8/0), D at ext 6/100 (soul index 300)
    Pc sender, here;
    sender.mods = {{ext(9, 0), 700}, {ext(6, 0), 701}, {ext(9, 1), 702}, {ext(6, 1), 703}};
    here.mods = {{ext(9, 4), 700}, {ext(8, 0), 702}, {ext(6, 100), 703}};
    const auto st = sender.Table();
    const Local hl = here.L();
    int calls = 0;
    auto to_local = [&](uint32_t theirs) {
      ++calls;
      return MapNumber(&st, theirs, hl);
    };
    // A: glyph index 100 (its range is 100) -> 104 here
    RecordItem r = MapRecordItem(T, 9, 100, 0xFFFF, to_local);
    CHECK(r.how == RecordHow::kMapped && r.index == 104 && r.their_id == ext(9, 0));
    // B: not installed here
    r = MapRecordItem(T, 6, 200, 254, to_local);
    CHECK(r.how == RecordHow::kMissing && !r.too_wide && r.mapped.uuid == U(701));
    // C: another kind here: never cast as the spell
    r = MapRecordItem(T, 9, 101, 0xFFFF, to_local);
    CHECK(r.how == RecordHow::kMissing && r.too_wide);
    // D: a soul past the u8 field here (index 300 > 254): as missing; in a u16 field it maps
    r = MapRecordItem(T, 6, 201, 254, to_local);
    CHECK(r.how == RecordHow::kMissing && r.too_wide);
    r = MapRecordItem(T, 6, 201, 0xFFFF, to_local);
    CHECK(r.how == RecordHow::kMapped && r.index == 300);
    // a stock glyph (no UUID on either side in this model): kept
    r = MapRecordItem(T, 9, 5, 0xFFFF, to_local);
    CHECK(r.how == RecordHow::kKeep && r.index == 5 && r.their_id == 2066);
    // the same number on both PCs: kept
    Pc same_here;
    same_here.mods = {{ext(9, 0), 700}};
    const Local sl = same_here.L();
    r = MapRecordItem(T, 9, 100, 0xFFFF, [&](uint32_t theirs) { return MapNumber(&st, theirs, sl); });
    CHECK(r.how == RecordHow::kKeep && r.index == 100);
    // no table from the sender: as OnDispatch, the caller decides (kNoTable -> missing here)
    r = MapRecordItem(T, 9, 100, 0xFFFF, [&](uint32_t theirs) { return MapNumber(nullptr, theirs, hl); });
    CHECK(r.how == RecordHow::kMissing);
    // not item kinds / no id: never asked
    calls = 0;
    CHECK(MapRecordItem(T, 0, 3, 0xFFFF, to_local).how == RecordHow::kKeep);
    CHECK(MapRecordItem(T, 2, 3, 0xFFFF, to_local).how == RecordHow::kKeep);
    CHECK(MapRecordItem(T, 16, 3, 0xFFFF, to_local).how == RecordHow::kKeep);
    CHECK(MapRecordItem(T, 9, hi::kExtMask + 200, 0xFFFF, to_local).how == RecordHow::kKeep);  // (no id holds it)
    CHECK(calls == 0);
  }

  if (g_fail) {
    std::printf("test_idsync: %d failed\n", g_fail);
    return 1;
  }
  std::printf("test_idsync: all passed\n");
  return 0;
}
