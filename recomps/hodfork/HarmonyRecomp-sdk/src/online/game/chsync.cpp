// OpenHoD online: chapters synced by UUID (chsync.h). Pure: no SDK or game calls.

#include "chsync.h"

#include <algorithm>
#include <cstring>
#include <format>
#include <set>
#include <sstream>

namespace online::game::chsync {

namespace {

namespace ct = hod::net::chartail;

bool HasUuid(const Entry& e) { return e.uuid != Uuid{}; }

}  // namespace

std::vector<Entry> InOrder(std::vector<Entry> entries) {
  std::vector<Entry> out;
  std::set<uint32_t> numbers;
  std::set<Uuid> uuids;
  for (const Entry& e : entries) {
    // (a repeat would make the table ambiguous: the first one stays)
    if (e.number == 0 || e.number > kLastChapter || numbers.count(e.number) || (HasUuid(e) && !uuids.insert(e.uuid).second))
      continue;
    numbers.insert(e.number);
    out.push_back(e);
  }
  std::sort(out.begin(), out.end(), [](const Entry& a, const Entry& b) { return a.number < b.number; });
  return out;
}

std::vector<uint8_t> EncodeTable(const std::vector<Entry>& entries, uint64_t version) {
  std::vector<uint8_t> out(kHeadBytes);
  out[0] = kTableVersion;
  ct::Write64(&out[1], version);
  ct::Write(&out[9], static_cast<uint32_t>(entries.size()));
  for (const Entry& e : entries) {
    const std::string name = CleanLabel(e.name);
    const size_t at = out.size();
    out.resize(at + kEntryBytes);
    uint8_t* p = &out[at];
    ct::Write(p, e.number);
    p[4] = static_cast<uint8_t>((e.normal ? 1 : 0) | (e.hard ? 2 : 0));
    std::copy(e.uuid.begin(), e.uuid.end(), p + 5);
    ct::Write64(p + 21, e.fingerprint);
    p[29] = static_cast<uint8_t>(name.size());
    out.insert(out.end(), name.begin(), name.end());
  }
  return out;
}

bool DecodeTable(const uint8_t* data, size_t size, std::vector<Entry>* out, uint64_t* version) {
  if (!data || size < kHeadBytes || data[0] != kTableVersion) return false;
  const size_t n = ct::Read(data + 9);
  if ((size - kHeadBytes) / kEntryBytes < n) return false;
  std::vector<Entry> table;
  table.reserve(n);
  std::set<Uuid> uuids;
  uint32_t last = 0;
  size_t at = kHeadBytes;
  for (size_t i = 0; i < n; ++i) {
    if (size - at < kEntryBytes) return false;
    const uint8_t* p = data + at;
    Entry e;
    e.number = ct::Read(p);
    e.normal = p[4] & 1;
    e.hard = p[4] & 2;
    std::copy(p + 5, p + 21, e.uuid.begin());
    e.fingerprint = ct::Read64(p + 21);
    if (e.number <= last || e.number > kLastChapter || (HasUuid(e) && !uuids.insert(e.uuid).second)) return false;
    last = e.number;
    at += kEntryBytes;
    const size_t bytes = p[29];
    if (bytes > kMaxLabel || size - at < bytes) return false;
    e.name = CleanLabel({reinterpret_cast<const char*>(data + at), bytes});
    at += bytes;
    table.push_back(std::move(e));
  }
  if (at != size) return false;
  *out = std::move(table);
  *version = ct::Read64(data + 1);
  return true;
}

bool ReadChapter(uint32_t type, const uint8_t* data, uint32_t len, uint32_t* chapter) {
  ct::ChapterAt at;
  if (!ct::FindChapter(type, data, len, &at)) return false;
  *chapter = ct::WholeOf(data[at.byte], data + at.whole);
  return true;
}

void PutChapter(uint32_t type, uint8_t* data, uint32_t len, uint32_t chapter) {
  ct::ChapterAt at;
  if (!ct::FindChapter(type, data, len, &at)) return;
  data[at.byte] = static_cast<uint8_t>((data[at.byte] & ct::kWireHard) | ct::WireChapter(chapter));
  ct::Write(data + at.whole, chapter);
}

const char* HowName(How h) {
  switch (h) {
    case How::kSame: return "same";
    case How::kChanged: return "changed";
    case How::kMissing: return "missing";
    case How::kNoTable: return "no table";
    case How::kNoUuid: return "no uuid";
    case How::kDifferent: return "different";
  }
  return "?";
}

Mapped MapNumber(const std::vector<Entry>& their_table, uint32_t theirs, const LocalOf& local_of,
                 const UuidOf& ours_uuid_of, const HasNumber& has_number, const FingerprintOf& ours_fp_of) {
  Mapped m;
  auto it = std::find_if(their_table.begin(), their_table.end(), [&](const Entry& e) { return e.number == theirs; });
  if (it == their_table.end() || !HasUuid(*it)) {
    Uuid here{};
    // (the sender has no UUID for its number, but ours has one: another level, never taken for it)
    // (nor is a chapter this PC hasn't got; 0 is no chapter)
    if ((ours_uuid_of && ours_uuid_of(theirs, &here)) || (theirs && has_number && !has_number(theirs))) {
      m.how = How::kMissing;
      return m;
    }
    m.how = How::kNoUuid;
    m.local = theirs;
    return m;
  }
  m.uuid = it->uuid;
  uint32_t ours = 0;
  if (!local_of || !local_of(it->uuid, &ours) || ours == 0 || ours > kLastChapter) {
    m.how = How::kMissing;
    return m;
  }
  m.local = ours;
  m.how = ours == theirs ? How::kSame : How::kChanged;
  // (an unknown fingerprint on either side is never compared: nothing is refused for want of one)
  const uint64_t mine = it->fingerprint && ours_fp_of ? ours_fp_of(it->uuid) : 0;
  if (mine && mine != it->fingerprint) m.how = How::kDifferent;
  return m;
}

void Tables::Set(uint32_t vaddr, std::vector<Entry> table, uint64_t version) {
  std::lock_guard lock(mu_);
  Table& t = by_vaddr_[vaddr];
  if (version && t.version >> 32 == version >> 32 && t.version > version) return;
  t = {std::move(table), version};
}

std::optional<std::vector<Entry>> Tables::Get(uint32_t vaddr) const {
  std::lock_guard lock(mu_);
  const auto it = by_vaddr_.find(vaddr);
  if (it == by_vaddr_.end()) return std::nullopt;
  return it->second.entries;
}

void Tables::Forget(uint32_t vaddr) {
  std::lock_guard lock(mu_);
  by_vaddr_.erase(vaddr);
}

void Tables::Clear() {
  std::lock_guard lock(mu_);
  by_vaddr_.clear();
}

bool Tables::Has(uint32_t vaddr, uint64_t need) const {
  std::lock_guard lock(mu_);
  const auto it = by_vaddr_.find(vaddr);
  return it != by_vaddr_.end() && VersionReached(it->second.version, need);
}

bool Tables::Contains(uint32_t vaddr, const Uuid& u) const {
  std::lock_guard lock(mu_);
  auto it = by_vaddr_.find(vaddr);
  if (it == by_vaddr_.end()) return false;
  return std::any_of(it->second.entries.begin(), it->second.entries.end(), [&](const Entry& e) { return e.uuid == u; });
}

uint64_t Tables::FingerprintFor(uint32_t vaddr, const Uuid& u) const {
  std::lock_guard lock(mu_);
  auto it = by_vaddr_.find(vaddr);
  if (it == by_vaddr_.end()) return 0;
  for (const Entry& e : it->second.entries)
    if (e.uuid == u) return e.fingerprint;
  return 0;
}

std::string Tables::NameFor(uint32_t vaddr, const Uuid& u) const {
  const auto table = Get(vaddr);
  if (!table) return {};
  for (const Entry& e : *table)
    if (e.uuid == u) return e.name;
  return {};
}

Mapped Tables::ToLocal(uint32_t vaddr, uint32_t theirs, const LocalOf& local_of, const UuidOf& ours_uuid_of,
                       const HasNumber& has_number, const FingerprintOf& ours_fp_of) const {
  const auto table = Get(vaddr);
  if (!table) return Mapped{};
  return MapNumber(*table, theirs, local_of, ours_uuid_of, has_number, ours_fp_of);
}

Mapped TranslateMessage(const std::vector<Entry>* their_table, uint32_t type, uint8_t* data, uint32_t len,
                        const LocalOf& local_of, const UuidOf& ours_uuid_of, const FingerprintOf& ours_fp_of) {
  uint32_t theirs = 0;
  if (!ReadChapter(type, data, len, &theirs)) {
    Mapped m;
    m.how = How::kSame;  // (nothing to translate)
    return m;
  }
  if (!their_table) return Mapped{};
  Mapped m = MapNumber(*their_table, theirs, local_of, ours_uuid_of, nullptr, ours_fp_of);
  if (m.how == How::kChanged) PutChapter(type, data, len, m.local);
  return m;
}

namespace {

std::optional<uint32_t> ReadInt(const lobby::Property& p) {
  if (p.value.size() != 4) return std::nullopt;
  return (uint32_t(p.value[0]) << 24) | (uint32_t(p.value[1]) << 16) | (uint32_t(p.value[2]) << 8) | p.value[3];
}

std::vector<uint8_t> IntBytes(uint32_t v) {
  return {uint8_t(v >> 24), uint8_t(v >> 16), uint8_t(v >> 8), uint8_t(v)};
}

}  // namespace

void AddChapterUuid(std::vector<lobby::Property>* props, const UuidOf& uuid_of) {
  if (!props) return;
  props->erase(std::remove_if(props->begin(), props->end(),
                              [](const lobby::Property& p) { return p.id == kPropChapterUuid; }),
               props->end());
  auto it = std::find_if(props->begin(), props->end(), [](const lobby::Property& p) { return p.id == kPropChapter; });
  if (it == props->end()) return;
  const auto n = ReadInt(*it);
  Uuid u{};
  if (!n || *n == 0 || *n > kLastChapter || !uuid_of || !uuid_of(*n, &u)) return;
  lobby::Property up;
  up.id = kPropChapterUuid;
  up.value.assign(u.begin(), u.end());
  props->push_back(std::move(up));
}

Mapped LocalizeAd(std::vector<lobby::Property>* props, const LocalOf& local_of, const UuidOf& ours_uuid_of,
                  const HasNumber& has_number) {
  Mapped m;
  m.how = How::kSame;
  if (!props) return m;
  auto uit = std::find_if(props->begin(), props->end(),
                          [](const lobby::Property& p) { return p.id == kPropChapterUuid; });
  std::optional<Uuid> uuid;
  if (uit != props->end()) {
    if (uit->value.size() == 16) {
      Uuid u;
      std::memcpy(u.data(), uit->value.data(), 16);
      uuid = u;
    }
    props->erase(uit);  // (never handed to the game: it is ours)
  }
  auto it = std::find_if(props->begin(), props->end(), [](const lobby::Property& p) { return p.id == kPropChapter; });
  if (it == props->end()) return m;
  const auto n = ReadInt(*it);
  if (!uuid) {
    Uuid here{};
    const uint32_t num = n && *n <= kLastChapter ? *n : 0;
    if (num && ((ours_uuid_of && ours_uuid_of(num, &here)) || (has_number && !has_number(num)))) {
      m.how = How::kMissing;  // (the host's number has no UUID there, ours does: another level; or we have no such one)
      it->value = IntBytes(kHiddenChapter);
      return m;
    }
    m.how = How::kNoUuid;
    m.local = num;
    return m;
  }
  m.uuid = *uuid;
  uint32_t ours = 0;
  if (!local_of || !local_of(*uuid, &ours) || ours == 0 || ours > kLastChapter) {
    m.how = How::kMissing;
    it->value = IntBytes(kHiddenChapter);
    return m;
  }
  m.local = ours;
  m.how = n && *n == ours ? How::kSame : How::kChanged;
  if (m.how == How::kChanged) it->value = IntBytes(ours);
  return m;
}

void AddSurvivalUuid(std::vector<lobby::Property>* props, uint32_t number, const UuidOf& uuid_of) {
  if (!props) return;
  std::erase_if(*props, [](const lobby::Property& p) { return p.id == kPropSurvivalUuid; });
  if (!number) return;
  lobby::Property up;
  up.id = kPropSurvivalUuid;
  if (Uuid u{}; uuid_of && uuid_of(number, &u)) up.value.assign(u.begin(), u.end());
  props->push_back(std::move(up));
}

bool TakeSurvivalUuid(std::vector<lobby::Property>* props, const LocalOf& local_of, const std::function<bool(uint32_t)>& plays,
                      bool* missing, Uuid* level) {
  if (missing) *missing = false;
  if (level) *level = Uuid{};
  if (!props) return true;
  const auto it = std::find_if(props->begin(), props->end(), [](const lobby::Property& p) { return p.id == kPropSurvivalUuid; });
  if (it == props->end()) return true;
  const std::vector<uint8_t> value = std::move(it->value);
  std::erase_if(*props, [](const lobby::Property& p) { return p.id == kPropSurvivalUuid; });
  Uuid u;
  uint32_t ours = 0;
  if (value.size() != u.size()) {
    if (missing) *missing = true;
    return false;
  }
  std::memcpy(u.data(), value.data(), u.size());
  if (level) *level = u;
  const bool here = local_of && local_of(u, &ours) && ours;
  if (missing) *missing = !here;
  return here && plays && plays(ours);
}

std::string FormatUuid(const Uuid& u) {
  static const char* hex = "0123456789abcdef";
  std::string s;
  for (size_t i = 0; i < 16; ++i) {
    if (i == 4 || i == 6 || i == 8 || i == 10) s.push_back('-');
    s.push_back(hex[u[i] >> 4]);
    s.push_back(hex[u[i] & 15]);
  }
  return s;
}

namespace {

int Hex(char c) {
  if (c >= '0' && c <= '9') return c - '0';
  if (c >= 'a' && c <= 'f') return c - 'a' + 10;
  if (c >= 'A' && c <= 'F') return c - 'A' + 10;
  return -1;
}

}  // namespace

bool ParseUuid(const std::string& text, Uuid* out) {
  if (text.size() != 36) return false;
  Uuid u{};
  size_t k = 0;
  for (size_t i = 0; i < 36;) {
    if (i == 8 || i == 13 || i == 18 || i == 23) {
      if (text[i++] != '-') return false;
      continue;
    }
    const int hi = Hex(text[i]), lo = Hex(text[i + 1]);
    if (hi < 0 || lo < 0) return false;
    u[k++] = static_cast<uint8_t>(hi << 4 | lo);
    i += 2;
  }
  *out = u;
  return true;
}

bool ParseFingerprints(const std::string& text, std::map<Uuid, uint64_t>* out, std::string* why) {
  out->clear();
  std::map<Uuid, uint64_t> fps;
  std::istringstream in(text);
  std::string line;
  bool header = false;
  int at = 0;
  auto fail = [&](const std::string& w) {
    if (why) *why = std::format("line {}: {}", at, w);
    return false;
  };
  while (std::getline(in, line)) {
    ++at;
    if (!line.empty() && line.back() == '\r') line.pop_back();
    if (line.empty() || line[0] == '#') continue;
    if (!header) {
      if (line != "stagefp 1") return fail("not \"stagefp 1\"");
      header = true;
      continue;
    }
    const size_t sp = line.find(' ');
    Uuid u{};
    if (sp == std::string::npos || !ParseUuid(line.substr(0, sp), &u)) return fail("not a chapter UUID");
    const std::string hex = line.substr(sp + 1);
    if (hex.size() != 16) return fail("the fingerprint is not 16 hex digits");
    uint64_t v = 0;
    for (char c : hex) {
      const int d = Hex(c);
      if (d < 0) return fail("the fingerprint is not 16 hex digits");
      v = v << 4 | static_cast<uint64_t>(d);
    }
    if (v == 0) return fail("a zero fingerprint");
    if (!fps.emplace(u, v).second) return fail("the chapter is listed twice");
  }
  if (!header) return fail("empty");
  *out = std::move(fps);
  return true;
}

}  // namespace online::game::chsync
