// OpenHoD: a character's save rows by UUID (rows.h).
#include "rows.h"

#include <algorithm>
#include <cstdio>
#include <cstring>
#include <set>

#include "chars.h"
#include "rowblocks.h"

namespace hod::chars::rows {

namespace {

uint16_t Get16(const uint8_t* p) { return uint16_t((p[0] << 8) | p[1]); }
uint32_t Get32(const uint8_t* p) { return (uint32_t(p[0]) << 24) | (uint32_t(p[1]) << 16) | (uint32_t(p[2]) << 8) | p[3]; }
void Put16(std::vector<uint8_t>* o, uint16_t v) {
  o->push_back(uint8_t(v >> 8));
  o->push_back(uint8_t(v));
}
void Put32(std::vector<uint8_t>* o, uint32_t v) {
  for (int s = 24; s >= 0; s -= 8) o->push_back(uint8_t(v >> s));
}
void PutUuid(std::vector<uint8_t>* o, const Uuid& u) { o->insert(o->end(), u.b, u.b + 16); }
Uuid UuidAt(const uint8_t* p) {
  Uuid u;
  std::memcpy(u.b, p, 16);
  return u;
}

// A run id whose rows this store moves: one with a block of its own (rowblocks.h).
bool Working(uint32_t run) { return RowBlock(run) != 0; }

// An entry with nothing in it: the rows as the game's reset leaves them (all zero) and no item or mastery by UUID.
bool Idle(const Entry& e) {
  return !e.raw_version && e.equips.empty() && e.mastery.empty() &&
         std::all_of(e.rows.begin(), e.rows.end(), [](uint8_t b) { return b == 0; });
}

// The equipped word `slot` inside 290 row bytes (big-endian, as guest memory).
uint32_t WordAt(const std::vector<uint8_t>& rows, uint32_t slot) { return Get32(&rows[slot * 4]); }
void SetWord(std::vector<uint8_t>* rows, uint32_t slot, uint32_t v) {
  for (int k = 0; k < 4; ++k) (*rows)[slot * 4 + k] = uint8_t(v >> (24 - 8 * k));
}

}  // namespace

Uuid SeatUuid(uint32_t seat) {
  // (made up once for this file: 5ea70012-0f0c-4c12-9e1d-00000000000C for seat 12)
  return Uuid{{0x5E, 0xA7, 0x00, 0x12, 0x0F, 0x0C, 0x4C, 0x12, 0x9E, 0x1D, 0, 0, 0, 0, 0, uint8_t(seat)}};
}

bool Rows(uint32_t id, uint32_t out[9]) {
  if (id < 1 || id > kStockIds) return false;
  for (int i = 0; i < 9; ++i) out[i] = kFields[i].offset + (id - 1) * kFields[i].bytes;
  return true;
}

bool Read(uint8_t* base, uint32_t model, uint32_t id, uint8_t out[kRowBytes]) {
  if (const uint32_t blk = RowBlock(id)) {  // (a block is the 290 bytes in this order)
    std::memcpy(out, base + blk, kRowBytes);
    return true;
  }
  uint32_t a[9];
  if (!Rows(id, a)) return false;
  uint32_t at = 0;
  for (int i = 0; i < 9; ++i) {
    std::memcpy(out + at, base + model + a[i], kFields[i].bytes);
    at += kFields[i].bytes;
  }
  return true;
}

bool Write(uint8_t* base, uint32_t model, uint32_t id, const uint8_t in[kRowBytes]) {
  if (const uint32_t blk = RowBlock(id)) {
    std::memcpy(base + blk, in, kRowBytes);
    return true;
  }
  uint32_t a[9];
  if (!Rows(id, a)) return false;
  uint32_t at = 0;
  for (int i = 0; i < 9; ++i) {
    std::memcpy(base + model + a[i], in + at, kFields[i].bytes);
    at += kFields[i].bytes;
  }
  return true;
}

// ---- the codec ----

std::vector<uint8_t> Encode(const std::map<Uuid, Entry>& entries) {
  std::vector<uint8_t> o;
  for (const auto& [u, e] : entries) {
    PutUuid(&o, u);
    if (e.raw_version) {
      Put16(&o, e.raw_version);
      Put32(&o, uint32_t(e.raw.size()));
      o.insert(o.end(), e.raw.begin(), e.raw.end());
      continue;
    }
    std::vector<uint8_t> p(e.rows);
    p.resize(kRowBytes, 0);
    const size_t ne = std::min<size_t>(e.equips.size(), 255);
    p.push_back(uint8_t(ne));
    for (size_t i = 0; i < ne; ++i) {
      p.push_back(e.equips[i].first);
      PutUuid(&p, e.equips[i].second);
    }
    const size_t nm = std::min<size_t>(e.mastery.size(), 0xFFFF);
    Put16(&p, uint16_t(nm));
    for (size_t i = 0; i < nm; ++i) {
      PutUuid(&p, e.mastery[i].first);
      Put32(&p, e.mastery[i].second);
    }
    Put16(&o, kEntryVersion);
    Put32(&o, uint32_t(p.size()));
    o.insert(o.end(), p.begin(), p.end());
  }
  return o;
}

bool Decode(const uint8_t* p, size_t n, std::map<Uuid, Entry>* out, std::string* why) {
  std::map<Uuid, Entry> got;
  auto fail = [&](const char* w) {
    if (why) *why = w;
    return false;
  };
  size_t at = 0;
  while (at < n) {
    if (n - at < 22) return fail("an entry's header runs past the chunk");
    const Uuid u = UuidAt(p + at);
    const uint16_t ver = Get16(p + at + 16);
    const uint32_t len = Get32(p + at + 18);
    at += 22;
    if (n - at < len) return fail("an entry runs past the chunk");
    const uint8_t* q = p + at;
    at += len;
    Entry e;
    if (ver != kEntryVersion) {
      if (ver == 0) return fail("an entry of version 0");
      e.raw_version = ver;
      e.raw.assign(q, q + len);
    } else {
      size_t k = 0;
      if (len < kRowBytes + 1) return fail("a version-1 entry shorter than its rows");
      e.rows.assign(q, q + kRowBytes);
      k = kRowBytes;
      const size_t ne = q[k++];
      if (len - k < ne * 17 + 2) return fail("a version-1 entry's equipped items run past it");
      for (size_t i = 0; i < ne; ++i, k += 17) e.equips.push_back({q[k], UuidAt(q + k + 1)});
      const size_t nm = Get16(q + k);
      k += 2;
      if (len - k != nm * 20) return fail("a version-1 entry's mastery doesn't match its length");
      for (size_t i = 0; i < nm; ++i, k += 20) e.mastery.push_back({UuidAt(q + k), Get32(q + k + 16)});
    }
    got.emplace(u, std::move(e));  // (the same character twice: the first kept)
  }
  *out = std::move(got);
  return true;
}

// ---- the store ----

void Store::SetHooks(Hooks h) {
  std::lock_guard lock(mu_);
  hooks_ = std::move(h);
}

void Store::Reset(bool legacy) {
  std::lock_guard lock(mu_);
  entries_.clear();
  at_.clear();
  legacy_ = legacy;
}

void Store::Put(std::map<Uuid, Entry> entries) {
  std::lock_guard lock(mu_);
  for (auto& [u, e] : entries) entries_.emplace(u, std::move(e));
}

Entry Store::KeepLocked(uint8_t* base, uint32_t model, uint32_t run, const Entry* before, bool clear,
                        bool file_items) {
  const auto& item_uuid = file_items && hooks_.file_item_uuid ? hooks_.file_item_uuid : hooks_.item_uuid;
  if (before && before->raw_version) {  // (a newer layout's entry: kept as the file had it; this run's rows dropped)
    if (clear) {
      uint8_t zero[kRowBytes] = {};
      Write(base, model, run, zero);
    }
    return *before;
  }
  Entry e;
  e.rows.assign(kRowBytes, 0);
  Read(base, model, run, e.rows.data());
  bool slot_taken[kEquipWords] = {};
  for (uint32_t s = 0; s < kEquipWords; ++s) {
    const uint32_t w = WordAt(e.rows, s);
    if (w == 0) continue;
    if (s < kHands && w == kBareHand && before &&
        std::any_of(before->equips.begin(), before->equips.end(), [&](const auto& p) { return p.first == s; })) {
      SetWord(&e.rows, s, 0);  // (the game's default for the hand the fill left empty: the kept item stays)
      continue;
    }
    Uuid iu;
    if (item_uuid && item_uuid(w, &iu)) {
      e.equips.push_back({uint8_t(s), iu});
      SetWord(&e.rows, s, 0);
      slot_taken[s] = true;
    } else if (hooks_.drop_number && hooks_.drop_number(w)) {
      SetWord(&e.rows, s, 0);
    } else {
      slot_taken[s] = true;  // (an official item, or a stock-range number with no UUID: stays at its number)
    }
  }
  if (hooks_.mastery_of) {
    for (const auto& [id, points] : hooks_.mastery_of(model, run)) {
      Uuid iu;
      if (points && hooks_.item_uuid && hooks_.item_uuid(id, &iu)) e.mastery.push_back({iu, points});
      if (clear && hooks_.mastery_set) hooks_.mastery_set(model, run, id, 0);
    }
  }
  // what the fill could not place (an item not installed this run) stays with the character
  if (before) {
    for (const auto& [s, iu] : before->equips)
      if (s < kEquipWords && !slot_taken[s]) {
        e.equips.push_back({s, iu});
        slot_taken[s] = true;
      }
    std::set<Uuid> have;
    for (const auto& n : e.mastery) have.insert(n.first);
    for (const auto& m : before->mastery)
      if (have.insert(m.first).second) e.mastery.push_back(m);
  }
  if (clear) {
    uint8_t zero[kRowBytes] = {};
    Write(base, model, run, zero);
  }
  return e;
}

void Store::FillLocked(uint8_t* base, uint32_t model, uint32_t run, const Uuid& u) {
  at_[run] = u;
  auto it = entries_.find(u);
  if (it == entries_.end() || it->second.raw_version) {
    // nothing stored: zeros (default equipment); a newer layout's entry: zeros this run, the entry kept (KeepLocked)
    uint8_t zero[kRowBytes] = {};
    Write(base, model, run, zero);
    return;
  }
  Entry& e = it->second;
  std::vector<uint8_t> rows = e.rows;
  rows.resize(kRowBytes, 0);
  std::vector<std::pair<uint8_t, Uuid>> pending_equips;
  for (const auto& [s, iu] : e.equips) {
    uint32_t id = 0;
    if (s < kEquipWords && WordAt(rows, s) == 0 && hooks_.item_id && hooks_.item_id(iu, &id) && id)
      SetWord(&rows, s, id);
    else
      pending_equips.push_back({s, iu});
  }
  Write(base, model, run, rows.data());
  std::vector<std::pair<Uuid, uint32_t>> pending_mastery;
  for (const auto& [iu, points] : e.mastery) {
    uint32_t id = 0;
    if (hooks_.item_id && hooks_.mastery_set && hooks_.item_id(iu, &id) && id)
      hooks_.mastery_set(model, run, id, points);
    else
      pending_mastery.push_back({iu, points});
  }
  // while its block holds the rows, the entry holds only what could not be placed (KeepLocked merges it back)
  e.equips = std::move(pending_equips);
  e.mastery = std::move(pending_mastery);
}

// The loaded file's stock rows 12-15 that are in use, into the store under their seats' UUIDs (a file without OHCR).
void Store::TakeSeatRowsLocked(uint8_t* base, uint32_t model) {
  if (!legacy_) return;
  legacy_ = false;
  for (uint32_t seat = kSeatFirst; seat <= kSeatLast; ++seat) {
    Entry e = KeepLocked(base, model, seat, nullptr, false, true);
    if (!Idle(e)) entries_.emplace(SeatUuid(seat), std::move(e));
  }
}

void Store::Sync(uint8_t* base, uint32_t model, const std::vector<std::pair<uint32_t, Uuid>>& loaded,
                 const DefIdOf& def_id_of) {
  std::lock_guard lock(mu_);
  TakeSeatRowsLocked(base, model);
  std::map<uint32_t, Uuid> want;
  for (const auto& [run, u] : loaded)
    if (Working(run)) want[run] = u;
  // first every run id whose character changed keeps its rows, then the new ones fill
  for (auto it = at_.begin(); it != at_.end();) {
    auto w = want.find(it->first);
    if (w != want.end() && w->second == it->second) {
      ++it;
      continue;
    }
    auto before = entries_.find(it->second);
    Entry kept = KeepLocked(base, model, it->first, before == entries_.end() ? nullptr : &before->second, true);
    entries_[it->second] = std::move(kept);
    it = at_.erase(it);
  }
  for (const auto& [run, u] : want) {
    if (at_.count(run)) continue;
    // a seat's rows go to the character whose def id is that seat, when it has none of its own (and no other record
    // plays on the stock row)
    uint32_t def = 0;
    if (!entries_.count(u) && def_id_of && def_id_of(u, &def) && def >= kSeatFirst && def <= kSeatLast &&
        !(hooks_.seat_in_use && hooks_.seat_in_use(base, def))) {
      if (auto seat = entries_.find(SeatUuid(def)); seat != entries_.end()) {
        Entry e = std::move(seat->second);
        entries_.erase(seat);
        entries_.emplace(u, std::move(e));
      }
    }
    FillLocked(base, model, run, u);
  }
}

Uuid Store::TakePending(const Uuid& u, uint32_t slot) {
  std::lock_guard lock(mu_);
  bool filled = false;  // (before that, the entry's items are the whole equipment)
  for (const auto& [run, at] : at_) filled = filled || at == u;
  const auto it = entries_.find(u);
  if (!filled || it == entries_.end() || it->second.raw_version) return Uuid{};
  auto& equips = it->second.equips;
  for (auto e = equips.begin(); e != equips.end(); ++e) {
    if (e->first != slot) continue;
    const Uuid item = e->second;
    equips.erase(e);
    return item;
  }
  return Uuid{};
}

bool Store::PutPending(const Uuid& u, uint32_t slot, const Uuid& item) {
  std::lock_guard lock(mu_);
  bool filled = false;
  for (const auto& [run, at] : at_) filled = filled || at == u;
  if (!filled || slot >= kEquipWords) return false;
  Entry& entry = entries_[u];  // (none yet for a character saved with nothing in its rows: made)
  if (entry.raw_version) return false;
  if (entry.rows.empty()) entry.rows.assign(kRowBytes, 0);
  std::erase_if(entry.equips, [&](const auto& e) { return e.first == slot; });
  entry.equips.push_back({uint8_t(slot), item});
  return true;
}

std::vector<uint8_t> Store::WriteChunk(uint8_t* base, uint32_t model) {
  std::lock_guard lock(mu_);
  TakeSeatRowsLocked(base, model);
  std::map<Uuid, Entry> out = entries_;
  for (const auto& [run, u] : at_) {
    auto before = entries_.find(u);
    out[u] = KeepLocked(base, model, run, before == entries_.end() ? nullptr : &before->second, false);
  }
  // a record no package declares plays on its stock row: its seat's entry follows
  for (uint32_t seat = kSeatFirst; seat <= kSeatLast; ++seat)
    if (hooks_.seat_in_use && hooks_.seat_in_use(base, seat))
      out[SeatUuid(seat)] = KeepLocked(base, model, seat, nullptr, false);
  // never played: nothing to save (a character with no entry starts from zeros)
  std::erase_if(out, [](const auto& e) { return Idle(e.second); });
  // only seats, each as the stock row in this same file: no chunk, the next load takes them from there again
  const bool stock_holds_all = std::all_of(out.begin(), out.end(), [&](const auto& e) {
    for (uint32_t seat = kSeatFirst; seat <= kSeatLast; ++seat) {
      if (!(e.first == SeatUuid(seat))) continue;
      uint8_t row[kRowBytes];
      return !e.second.raw_version && e.second.equips.empty() && e.second.mastery.empty() &&
             Read(base, model, seat, row) && e.second.rows.size() == kRowBytes &&
             std::memcmp(row, e.second.rows.data(), kRowBytes) == 0;
    }
    return false;
  });
  if (stock_holds_all) return {};
  return Encode(out);
}

bool Store::Has(const Uuid& u) const {
  std::lock_guard lock(mu_);
  return entries_.count(u) > 0;
}

bool Store::Get(const Uuid& u, Entry* out) const {
  std::lock_guard lock(mu_);
  auto it = entries_.find(u);
  if (it == entries_.end()) return false;
  *out = it->second;
  return true;
}

size_t Store::Size() const {
  std::lock_guard lock(mu_);
  return entries_.size();
}

bool Store::At(uint32_t run, Uuid* out) const {
  std::lock_guard lock(mu_);
  auto it = at_.find(run);
  if (it == at_.end()) return false;
  *out = it->second;
  return true;
}

Store& Global() {
  static Store s;
  return s;
}

}  // namespace hod::chars::rows
