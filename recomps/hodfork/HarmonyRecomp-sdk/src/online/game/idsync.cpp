// OpenHoD online: characters and items synced by UUID, the pure core (idsync.h).

#include "idsync.h"

#include <algorithm>

#include "../../hod/items/items.h"
#include "../../hod/net/char_tail.h"
#include "../../hod/net/loadout_wire.h"

namespace online::game::idsync {
namespace {

constexpr size_t kHeader = 6, kEntry = 21;  // (an entry without its name)
constexpr size_t kForOthers = 2;              // (what a character's has after its name, without the mod's title)

uint32_t Be32(const uint8_t* p) {
  return (uint32_t(p[0]) << 24) | (uint32_t(p[1]) << 16) | (uint32_t(p[2]) << 8) | p[3];
}
void PutBe32(uint8_t* p, uint32_t v) {
  p[0] = uint8_t(v >> 24);
  p[1] = uint8_t(v >> 16);
  p[2] = uint8_t(v >> 8);
  p[3] = uint8_t(v);
}

bool KnownContent(uint8_t c) { return c == uint8_t(Content::kItem) || c == uint8_t(Content::kCharacter); }

}  // namespace

std::vector<std::vector<uint8_t>> EncodeTable(Content c, const std::vector<Entry>& entries) {
  std::vector<Entry> sorted = entries;
  std::sort(sorted.begin(), sorted.end(), [](const Entry& a, const Entry& b) { return a.number < b.number; });
  sorted.erase(std::unique(sorted.begin(), sorted.end(), [](const Entry& a, const Entry& b) { return a.number == b.number; }),
               sorted.end());
  std::vector<std::vector<uint8_t>> parts;
  size_t at = 0;
  do {  // (an empty table is one empty first part: "nothing non-official here")
    std::vector<uint8_t> w(kHeader);
    size_t n = 0;
    for (; at + n < sorted.size() && n < kMaxPerPart && w.size() + kEntry + 2 * kMaxLabel + kForOthers <= kMaxPartBytes; ++n) {
      const Entry& e = sorted[at + n];
      const std::string name = CleanLabel(e.name);
      uint8_t number[4];
      PutBe32(number, e.number);
      w.insert(w.end(), number, number + 4);
      w.insert(w.end(), e.uuid.begin(), e.uuid.end());
      w.push_back(uint8_t(name.size()));
      w.insert(w.end(), name.begin(), name.end());
      if (c != Content::kCharacter) continue;
      const std::string mod = CleanLabel(e.mod);
      w.push_back(e.template_id);
      w.push_back(uint8_t(mod.size()));
      w.insert(w.end(), mod.begin(), mod.end());
    }
    w[0] = kTableVersion;
    w[1] = uint8_t(c);
    w[2] = uint8_t((at == 0 ? 1 : 0) | (at + n >= sorted.size() ? 2 : 0));
    w[4] = uint8_t(n >> 8);
    w[5] = uint8_t(n);
    parts.push_back(std::move(w));
    at += n;
  } while (at < sorted.size());
  return parts;
}

bool DecodePart(const uint8_t* data, size_t size, Part* out) {
  if (!data || !out || size < kHeader || data[0] != kTableVersion || !KnownContent(data[1])) return false;
  const size_t n = (size_t(data[4]) << 8) | data[5];
  if ((size - kHeader) / kEntry < n) return false;
  Part p;
  p.content = Content(data[1]);
  p.first = (data[2] & 1) != 0;
  p.last = (data[2] & 2) != 0;
  p.entries.resize(n);
  size_t at = kHeader;
  for (size_t i = 0; i < n; ++i) {
    if (size - at < kEntry) return false;
    const uint8_t* e = data + at;
    p.entries[i].number = Be32(e);
    std::copy(e + 4, e + 20, p.entries[i].uuid.begin());
    if (i && p.entries[i].number <= p.entries[i - 1].number) return false;
    at += kEntry;
    if (e[20] > kMaxLabel || size - at < e[20]) return false;
    p.entries[i].name = CleanLabel({reinterpret_cast<const char*>(data + at), e[20]});
    at += e[20];
    if (p.content != Content::kCharacter) continue;
    if (size - at < kForOthers) return false;
    const uint8_t* o = data + at;
    const size_t title = o[1];
    if (title > kMaxLabel || size - at - kForOthers < title) return false;
    p.entries[i].template_id = o[0];
    p.entries[i].mod = CleanLabel({reinterpret_cast<const char*>(o + kForOthers), title});
    at += kForOthers + title;
  }
  if (at != size) return false;
  *out = std::move(p);
  return true;
}

const char* HowName(How h) {
  switch (h) {
    case How::kSame: return "same";
    case How::kChanged: return "changed";
    case How::kMissing: return "missing";
    case How::kNoTable: return "no table";
    case How::kNoUuid: return "no uuid";
  }
  return "?";
}

Mapped MapNumber(const std::vector<Entry>* their_table, uint32_t theirs, const Local& local) {
  Mapped m;
  if (!their_table) return m;  // kNoTable
  Uuid u{};
  bool have = false;
  auto it = std::lower_bound(their_table->begin(), their_table->end(), theirs,
                             [](const Entry& e, uint32_t n) { return e.number < n; });
  if (it != their_table->end() && it->number == theirs) {
    u = it->uuid;
    have = true;
  } else if (local.official_uuid_of && local.official_uuid_of(theirs, &u)) {
    have = true;  // (official: the same UUID on every PC)
  }
  if (!have) {
    Uuid here{};
    if (local.uuid_of && local.uuid_of(theirs, &here)) {
      m.how = How::kMissing;  // (the sender has no UUID for it, ours has one: another thing, never taken for it)
      return m;
    }
    if (local.holds && !local.holds(theirs)) {
      m.how = How::kMissing;  // (nothing here has that number: it never reaches the game)
      return m;
    }
    m.how = How::kNoUuid;
    m.local = theirs;
    return m;
  }
  m.uuid = u;
  uint32_t ours = 0;
  if (!local.number_of || !local.number_of(u, &ours)) {
    m.how = How::kMissing;
    return m;
  }
  m.local = ours;
  m.how = ours == theirs ? How::kSame : How::kChanged;
  return m;
}

void Tables::Apply(uint32_t vaddr, const Part& part) {
  std::lock_guard lock(mu_);
  const std::pair<uint32_t, uint8_t> key{vaddr, uint8_t(part.content)};
  if (!part.first) {
    // (only after a first part: one forgotten in between leaves no table, so it is asked for again, never half of one)
    const auto c = complete_.find(key);
    if (c == complete_.end() || c->second || by_[key].size() + part.entries.size() > kMaxEntries) return;
  }
  auto& t = by_[key];
  if (part.first) t.clear();
  t.insert(t.end(), part.entries.begin(), part.entries.end());
  std::sort(t.begin(), t.end(), [](const Entry& a, const Entry& b) { return a.number < b.number; });
  if (part.first) complete_[key] = false;
  if (part.last) complete_[key] = true;
}

void Tables::Forget(uint32_t vaddr) {
  std::lock_guard lock(mu_);
  for (auto it = by_.begin(); it != by_.end();) it = it->first.first == vaddr ? by_.erase(it) : std::next(it);
  for (auto it = complete_.begin(); it != complete_.end();)
    it = it->first.first == vaddr ? complete_.erase(it) : std::next(it);
}

void Tables::Clear() {
  std::lock_guard lock(mu_);
  by_.clear();
  complete_.clear();
}

bool Tables::Has(uint32_t vaddr, Content c) const {
  std::lock_guard lock(mu_);
  return by_.count({vaddr, uint8_t(c)}) != 0;
}

bool Tables::Complete(uint32_t vaddr, Content c) const {
  std::lock_guard lock(mu_);
  auto it = complete_.find({vaddr, uint8_t(c)});
  return it != complete_.end() && it->second;
}

bool Tables::Contains(uint32_t vaddr, Content c, const Uuid& u, const Local& local) const {
  {
    std::lock_guard lock(mu_);
    auto it = by_.find({vaddr, uint8_t(c)});
    if (it == by_.end()) return false;
    if (std::any_of(it->second.begin(), it->second.end(), [&](const Entry& e) { return e.uuid == u; })) return true;
  }
  // (an official UUID: every PC has it, but for a DLC character. Our number for it, then whether that number's official UUID is u.)
  uint32_t n = 0;
  Uuid o{};
  return local.number_of && local.number_of(u, &n) && local.official_uuid_of && local.official_uuid_of(n, &o) && o == u &&
         !(local.not_everywhere && local.not_everywhere(n));
}

Entry Tables::Find(uint32_t vaddr, Content c, const Uuid& u) const {
  std::lock_guard lock(mu_);
  Entry none;
  none.uuid = u;
  const auto it = by_.find({vaddr, uint8_t(c)});
  if (it == by_.end()) return none;
  for (const Entry& e : it->second)
    if (e.uuid == u) return e;
  return none;
}

Mapped Tables::ToLocal(uint32_t vaddr, Content c, uint32_t theirs, const Local& local) const {
  std::vector<Entry> table;
  {
    std::lock_guard lock(mu_);
    auto it = by_.find({vaddr, uint8_t(c)});
    if (it == by_.end()) return Mapped{};
    table = it->second;
  }
  return MapNumber(&table, theirs, local);
}

Mapped Tables::MapField(uint32_t vaddr, const Field& f, uint8_t* data, const Local& local, bool* too_wide) const {
  static const std::vector<Entry> kNone;
  const uint32_t theirs = ReadField(data, f);
  Mapped r = ToLocal(vaddr, f.content, theirs, local);
  if (r.how == How::kNoTable) r = MapNumber(&kNone, theirs, local);
  if (r.how != How::kChanged) return r;
  if (Fits(f, r.local)) {
    WriteField(data, f, r.local);
    return r;
  }
  if (too_wide) *too_wide = true;
  r.how = How::kMissing;
  return r;
}

std::vector<Field> Fields(uint32_t type, const uint8_t* data, uint32_t len) {
  std::vector<Field> f;
  if (!data) return f;
  if (type == 5 && len >= 3) {
    const uint32_t op = (uint32_t(data[0]) << 8) | data[1];
    // (sub-ops 0/1/4: the fork's u32 character tail when the message has it, hod/net/char_tail.h; else the u8 at +2)
    const int tail = hod::net::chartail::Offset(type, data, len);
    if (tail >= 0) f.push_back({Content::kCharacter, tail, 4});
    else if (op == 0 || op == 1 || op == 4) f.push_back({Content::kCharacter, 2, 1});
    else if (op == 2 && len >= 6) f.push_back({Content::kCharacter, 2, 4});
  } else if (type == 2) {  // (the fork's loadout form, hod/net/loadout_wire.h: u32 ids; nothing for a malformed one)
    namespace lo = hod::net::loadout;
    const uint32_t n = lo::Count(data, len);
    for (uint32_t i = 0; i < n; ++i)
      f.push_back({Content::kItem, static_cast<int>(lo::IdOffset(data, i)), 4, static_cast<int>(lo::SlotAt(data, i))});
  } else if (type == 14 && len >= 20 && Be32(data + 4) == 10) {
    f.push_back({Content::kItem, 16, 4});
  }
  return f;
}

uint32_t ReadField(const uint8_t* data, const Field& f) {
  const uint8_t* p = data + f.offset;
  switch (f.width) {
    case 1: return p[0];
    case 2: return (uint32_t(p[0]) << 8) | p[1];
    default: return Be32(p);
  }
}

void WriteField(uint8_t* data, const Field& f, uint32_t value) {
  uint8_t* p = data + f.offset;
  switch (f.width) {
    case 1: p[0] = uint8_t(value); break;
    case 2:
      p[0] = uint8_t(value >> 8);
      p[1] = uint8_t(value);
      break;
    default: PutBe32(p, value); break;
  }
}

uint32_t EmptyLoadoutValue(int slot) { return slot == 0 || slot == 1 ? kBareKnuckles : 0; }

bool Fits(const Field& f, uint32_t value) {
  switch (f.width) {
    case 1: return value <= 0xFF;
    case 2: return value <= 0xFFFF;
    default: return true;
  }
}

RecordItem MapRecordItem(const uint32_t type_table[17], uint32_t type, uint32_t index, uint32_t limit,
                         const std::function<Mapped(uint32_t their_id)>& to_local) {
  RecordItem r;
  r.index = index;
  uint32_t id = 0;
  // (an index no item id names, or id 0: nothing to map, the record is the game's)
  if (type < hod::items::kExtFirstType || type > hod::items::kExtLastType ||
      !hod::items::IdOf(type_table, type, index, &id) || id == 0)
    return r;
  r.their_id = id;
  r.mapped = to_local(id);
  switch (r.mapped.how) {
    case How::kSame:
    case How::kNoUuid: return r;
    case How::kChanged: {
      const hod::items::Decoded d = hod::items::Decode(type_table, r.mapped.local);
      if (d.type == type && d.index <= limit && r.mapped.local != 0) {
        r.how = RecordHow::kMapped;
        r.index = d.index;
        return r;
      }
      r.too_wide = true;
      r.how = RecordHow::kMissing;
      return r;
    }
    case How::kMissing:
    case How::kNoTable: r.how = RecordHow::kMissing; return r;
  }
  return r;
}

}  // namespace online::game::idsync
