// OpenHoD: replays by UUID, the core (replay_ids.h).
#include "replay_ids.h"

#include <algorithm>
#include <cstring>
#include <set>

#include "../chars/current.h"
#include "../ports/port_common.h"

namespace hod::replayids {
namespace {

using port::Get16;
using port::Get32;
using port::Put16;
using port::Put32;

uint32_t Fnv32(const uint8_t* p, size_t n) {
  uint32_t h = 2166136261u;
  for (size_t i = 0; i < n; ++i) h = (h ^ p[i]) * 16777619u;
  return h;
}

void PutUuid(std::vector<uint8_t>* o, const Uuid& u) { o->insert(o->end(), u.b, u.b + 16); }
void Put32v(std::vector<uint8_t>* o, uint32_t v) {
  uint8_t b[4];
  Put32(b, v);
  o->insert(o->end(), b, b + 4);
}

// (of any version: a newer build's trailer is kept as it is)
bool IsLookTrailer(const uint8_t* t) { return std::memcmp(t, "OHRL", 4) == 0 && Fnv32(t, 24) == Get32(t + 24); }

bool Official(const Resolver& r, Kind k, uint32_t n) { return r.official && r.official(k, n); }

}  // namespace

// ---- the codec

std::vector<uint8_t> Encode(const Chunk& c, size_t room) {
  // the fixed part: head, table hash, three counts
  const size_t fixed = kHeadBytes + 8 + 12;
  size_t left = room > fixed ? room - fixed : 0;
  uint16_t flags = c.flags;
  auto take = [&](size_t n, size_t each) {
    const size_t fit = std::min(n, left / each);
    if (fit < n) flags |= kPartial;
    left -= fit * each;
    return fit;
  };
  // required numbers first (Collect lists them first), then optional ones, the extension inventory, the mastery
  const size_t n_numbers = take(c.numbers.size(), kEntryBytes);
  const size_t n_inv = take(c.inv.size(), kInvBytes);
  const size_t n_mastery = take(c.mastery.size(), kMasteryBytes);

  std::vector<uint8_t> pay;
  pay.reserve(8 + 12 + n_numbers * kEntryBytes + n_inv * kInvBytes + n_mastery * kMasteryBytes);
  Put32v(&pay, uint32_t(c.table_hash >> 32));
  Put32v(&pay, uint32_t(c.table_hash));
  Put32v(&pay, uint32_t(n_numbers));
  for (size_t i = 0; i < n_numbers; ++i) {
    const Entry& e = c.numbers[i];
    pay.push_back(uint8_t(e.kind));
    pay.push_back(e.flags);
    Put32v(&pay, e.number);
    PutUuid(&pay, e.uuid);
  }
  Put32v(&pay, uint32_t(n_inv));
  for (size_t i = 0; i < n_inv; ++i) {
    PutUuid(&pay, c.inv[i].item);
    pay.push_back(c.inv[i].byte);
  }
  Put32v(&pay, uint32_t(n_mastery));
  for (size_t i = 0; i < n_mastery; ++i) {
    PutUuid(&pay, c.mastery[i].item);
    Put32v(&pay, c.mastery[i].points);
  }

  std::vector<uint8_t> out(kHeadBytes);
  std::memcpy(out.data(), "OHRP", 4);
  Put16(out.data() + 4, kVersion);
  Put16(out.data() + 6, flags);
  Put32(out.data() + 8, uint32_t(pay.size()));
  Put32(out.data() + 12, Fnv32(pay.data(), pay.size()));
  out.insert(out.end(), pay.begin(), pay.end());
  return out;
}

Read Decode(const uint8_t* p, size_t n, Chunk* out, std::string* why) {
  auto bad = [&](const char* w) {
    if (why) *why = w;
    return Read::kBad;
  };
  if (n < 4 || std::memcmp(p, "OHRP", 4) != 0) return Read::kNone;
  if (n < kHeadBytes) return bad("short head");
  if (Get16(p + 4) != kVersion) return bad("unknown version");
  const uint16_t flags = Get16(p + 6);
  const uint32_t len = Get32(p + 8);
  if (len > n - kHeadBytes) return bad("length past the room");
  const uint8_t* q = p + kHeadBytes;
  if (Fnv32(q, len) != Get32(p + 12)) return bad("sum mismatch");
  const uint8_t* end = q + len;
  Chunk c;
  c.flags = flags;
  auto need = [&](size_t k) { return size_t(end - q) >= k; };
  if (!need(12)) return bad("short payload");
  c.table_hash = (uint64_t(Get32(q)) << 32) | Get32(q + 4);
  q += 8;
  uint32_t count = Get32(q);
  q += 4;
  if (uint64_t(count) * kEntryBytes > uint64_t(end - q)) return bad("numbers count");
  for (uint32_t i = 0; i < count; ++i) {
    Entry e;
    if (q[0] >= ids::kKindCount) return bad("unknown kind");
    e.kind = Kind(q[0]);
    e.flags = q[1];
    e.number = Get32(q + 2);
    std::memcpy(e.uuid.b, q + 6, 16);
    q += kEntryBytes;
    c.numbers.push_back(e);
  }
  if (!need(4)) return bad("short payload");
  count = Get32(q);
  q += 4;
  if (uint64_t(count) * kInvBytes > uint64_t(end - q)) return bad("inventory count");
  for (uint32_t i = 0; i < count; ++i) {
    InvEntry e;
    std::memcpy(e.item.b, q, 16);
    e.byte = q[16];
    q += kInvBytes;
    c.inv.push_back(e);
  }
  if (!need(4)) return bad("short payload");
  count = Get32(q);
  q += 4;
  if (uint64_t(count) * kMasteryBytes > uint64_t(end - q)) return bad("mastery count");
  for (uint32_t i = 0; i < count; ++i) {
    MasteryEntry e;
    std::memcpy(e.item.b, q, 16);
    e.points = Get32(q + 16);
    q += kMasteryBytes;
    c.mastery.push_back(e);
  }
  if (q != end) return bad("trailing bytes");
  if (out) *out = std::move(c);
  return Read::kOk;
}

Read ReadAt(uint8_t* base, uint32_t header, Chunk* out, std::string* why) {
  return Decode(base + header + kChunkAt, kChunkReadRoom, out, why);
}

std::vector<uint8_t> ReadRoom(const std::function<bool(uint32_t, void*, uint32_t)>& read, uint32_t header) {
  std::vector<uint8_t> room(kChunkReadRoom);
  for (uint32_t at = 0; at < kChunkReadRoom; at += kReadMax)
    if (!read(header + kChunkAt + at, room.data() + at, std::min(kReadMax, kChunkReadRoom - at))) return {};
  return room;
}

void WriteAt(uint8_t* base, uint32_t header, const std::vector<uint8_t>& bytes) {
  uint8_t* p = base + header + kChunkAt;
  const uint32_t room = ChunkRoom(base, header);
  const size_t n = std::min<size_t>(bytes.size(), room);
  if (n) std::memcpy(p, bytes.data(), n);
  std::memset(p + n, 0, room - n);
  uint8_t* t = base + header + kLookTrailerAt;
  if (!IsLookTrailer(t)) std::memset(t, 0, kLookTrailerBytes);
}

// ---- the custom palette's colors

namespace {
// The block's size (payload and tail) when a valid one ends at the trailer; 0: none.
uint32_t ColorsBlock(const uint8_t* base, uint32_t header, const uint8_t** payload) {
  const uint8_t* end = base + header + kLookTrailerAt;
  if (std::memcmp(end - 4, "OHRC", 4) != 0) return 0;
  const uint32_t len = Get32(end - 8);
  if (len == 0 || len > kChunkRoom - kColorsTail) return 0;
  const uint8_t* p = end - kColorsTail - len;
  if (Fnv32(p, len) != Get32(end - 12)) return 0;
  const uint32_t block = len + kColorsTail;
  // (an OHRP chunk that reaches into it: the bytes are the chunk's, not a block)
  const uint8_t* chunk = base + header + kChunkAt;
  if (std::memcmp(chunk, "OHRP", 4) == 0 && uint64_t(kHeadBytes) + Get32(chunk + 8) > kChunkRoom - block) return 0;
  if (payload) *payload = p;
  return block;
}
}  // namespace

uint32_t ChunkRoom(const uint8_t* base, uint32_t header) { return kChunkRoom - ColorsBlock(base, header, nullptr); }

bool ReadColors(const uint8_t* base, uint32_t header, std::vector<uint8_t>* payload) {
  const uint8_t* p = nullptr;
  const uint32_t block = ColorsBlock(base, header, &p);
  if (!block) return false;
  payload->assign(p, p + (block - kColorsTail));
  return true;
}

bool WriteColors(uint8_t* base, uint32_t header, const std::vector<uint8_t>& payload) {
  if (payload.size() > kChunkRoom - kColorsTail) return false;
  uint8_t* end = base + header + kLookTrailerAt;
  if (const uint32_t old = ColorsBlock(base, header, nullptr)) std::memset(end - old, 0, old);
  if (payload.empty()) return true;
  const uint32_t len = uint32_t(payload.size());
  uint8_t* p = end - kColorsTail - len;
  // (a chunk that would reach into the block goes: the caller writes it again, into the smaller room)
  uint8_t* chunk = base + header + kChunkAt;
  if (std::memcmp(chunk, "OHRP", 4) == 0 && uint64_t(kHeadBytes) + Get32(chunk + 8) > kChunkRoom - (len + kColorsTail))
    std::memset(chunk, 0, kChunkRoom - (len + kColorsTail));
  std::memcpy(p, payload.data(), len);
  Put32(end - 12, Fnv32(p, len));
  Put32(end - 8, len);
  std::memcpy(end - 4, "OHRC", 4);
  return true;
}

// ---- the look's trailer

bool ReadLook(uint8_t* base, uint32_t header, Uuid* look) {
  const uint8_t* t = base + header + kLookTrailerAt;
  if (!IsLookTrailer(t) || Get16(t + 4) != kLookVersion) return false;
  Uuid u;
  std::memcpy(u.b, t + 8, sizeof u.b);
  if (u.IsNil()) return false;
  *look = u;
  return true;
}

void WriteLook(uint8_t* base, uint32_t header, const Uuid& look) {
  uint8_t* t = base + header + kLookTrailerAt;
  std::memset(t, 0, kLookTrailerBytes);
  if (look.IsNil()) return;
  std::memcpy(t, "OHRL", 4);
  Put16(t + 4, kLookVersion);
  std::memcpy(t + 8, look.b, sizeof look.b);
  Put32(t + 24, Fnv32(t, 24));
}

// ---- the stream

static uint32_t Walk(uint8_t* base, uint32_t stream, uint32_t len, const std::function<void(uint32_t)>& on_equip,
                     const std::function<void(uint32_t)>& on_frame) {
  if (len > kStreamMax) len = kStreamMax;
  const uint64_t end = uint64_t(stream) + len;
  uint64_t pos = stream;
  uint32_t frames = 0;
  auto words = [&](uint32_t n) {  // n more words fit (the stock reader stops at the first word past the end)
    return pos + 4ull * n <= end;
  };
  while (words(2)) {
    const uint32_t frame = uint32_t(pos), flags = port::L32(base, frame);
    pos += 8;  // the flags and dt
    for (uint32_t k = 0; k < kInputWords; ++k)
      if (!(flags & (0x100u << k))) pos += 4;
    if (flags & kFState) pos += 4;
    if (flags & kFOptions) pos += 4;
    if (flags & kFButtons) pos += 12;
    if (pos > end) break;
    if (flags & kFEquip) {
      if (!words(kEquipBlockWords)) break;
      if (on_equip) on_equip(uint32_t(pos));
      pos += 4 * kEquipBlockWords;
    }
    if (on_frame) on_frame(frame);
    ++frames;
  }
  return frames;
}

uint32_t WalkEquipBlocks(uint8_t* base, uint32_t stream, uint32_t len, const std::function<void(uint32_t)>& fn) {
  return Walk(base, stream, len, fn, nullptr);
}

uint32_t WalkFrames(uint8_t* base, uint32_t stream, uint32_t len, const std::function<void(uint32_t)>& fn) {
  return Walk(base, stream, len, nullptr, fn);
}

// ---- collect

Chunk Collect(uint8_t* base, uint32_t header, uint32_t stream, uint32_t stream_len, const Resolver& r,
              const std::vector<std::pair<uint32_t, uint8_t>>& ext_inv,
              const std::vector<std::pair<uint32_t, uint32_t>>& ext_mastery, std::vector<std::string>* unnamed) {
  Chunk c;
  c.table_hash = r.table_hash;
  const uint32_t p = header + kProfile;
  std::map<std::pair<Kind, uint32_t>, uint8_t> seen;  // (kind, number) -> flags
  auto note = [&](Kind k, uint32_t n, uint8_t flags) {
    if (n == 0 || Official(r, k, n)) return;
    auto it = seen.find({k, n});
    if (it != seen.end()) {
      it->second |= flags;
      return;
    }
    seen[{k, n}] = flags;
  };
  note(Kind::Character, chars::GetWideByte(base, p + kPCharacter), kRequired);
  note(Kind::Chapter, RecordedChapter(base, p - kProfile), kRequired);
  for (uint32_t s = 0; s < kEquipSlots; ++s) note(Kind::Item, port::L32(base, p + kPEquip + 4 * s), kRequired);
  if (stream_len)
    WalkEquipBlocks(base, stream, stream_len, [&](uint32_t block) {
      for (uint32_t s = 0; s < kEquipSlots; ++s) note(Kind::Item, port::L32(base, block + 4 * s), kRequired);
    });
  for (uint32_t id = 1; id < kInventory; ++id)
    if (port::L8(base, p + kPInventory + id)) note(Kind::Item, id, 0);
  for (uint32_t rec = 0; rec < kKills; ++rec)
    if (port::L32(base, p + kPKills + 4 * rec)) note(Kind::Enemy, rec, 0);

  std::vector<Entry> required, optional;
  for (const auto& [key, flags] : seen) {
    Entry e;
    e.kind = key.first;
    e.number = key.second;
    e.flags = flags;
    if (!r.uuid_of || !r.uuid_of(e.kind, e.number, &e.uuid)) {
      if (unnamed) unnamed->push_back(std::string(ids::KindWord(e.kind)) + " " + std::to_string(e.number));
      continue;
    }
    (flags & kRequired ? required : optional).push_back(e);
  }
  c.numbers = std::move(required);
  c.numbers.insert(c.numbers.end(), optional.begin(), optional.end());
  for (const auto& [id, byte] : ext_inv) {
    InvEntry e;
    e.byte = byte;
    if (!byte) continue;
    if (!r.uuid_of || !r.uuid_of(Kind::Item, id, &e.item)) {
      if (unnamed) unnamed->push_back("item " + std::to_string(id));
      continue;
    }
    c.inv.push_back(e);
  }
  for (const auto& [id, points] : ext_mastery) {
    MasteryEntry e;
    e.points = points;
    if (!points) continue;
    if (!r.uuid_of || !r.uuid_of(Kind::Item, id, &e.item)) {
      if (unnamed) unnamed->push_back("item " + std::to_string(id));
      continue;
    }
    c.mastery.push_back(e);
  }
  return c;
}

// ---- resolve and apply

Map Resolve(const Chunk& c, const Resolver& r) {
  Map m;
  const auto lacking = [&](const Entry& e, uint32_t n) {
    if (!(e.flags & kRequired) || !r.loaded || r.loaded(e.kind, n)) return false;
    m.missing_required.push_back(e);
    m.identity = false;
    return true;
  };
  for (const Entry& e : c.numbers) {
    uint32_t n = 0;
    // (the number still names it in this run: it stays. An enemy in several packages has several numbers, and index_of
    // answers one of them)
    Uuid here;
    if (r.uuid_of && r.uuid_of(e.kind, e.number, &here) && here == e.uuid) {
      if (lacking(e, e.number)) continue;
      m.to[{e.kind, e.number}] = e.number;
      continue;
    }
    if (r.index_of && r.index_of(e.kind, e.uuid, &n)) {
      if (lacking(e, n)) continue;
      m.to[{e.kind, e.number}] = n;
      if (n != e.number) m.identity = false;
    } else {
      (e.flags & kRequired ? m.missing_required : m.missing_optional).push_back(e);
      m.identity = false;
    }
  }
  return m;
}

namespace {
bool Lookup(const Map& m, Kind k, uint32_t n, uint32_t* out) {
  auto it = m.to.find({k, n});
  if (it == m.to.end()) return false;
  *out = it->second;
  return true;
}
}  // namespace

void ForgetProfile(uint32_t header) {
  chars::ForgetWideByte(header + kProfile + kPCharacter);
  chars::ForgetWideByte(header + kProfile + kPChapter);
}

// The recorded chapter's number: the header's word has it whole, the profile's byte (1 for one past 255) alone does not.
uint32_t RecordedChapter(uint8_t* base, uint32_t header) {
  const uint32_t whole = port::L32(base, header + kHChapter), byte = port::L8(base, header + kProfile + kPChapter);
  return whole >= 0x100 && byte == chars::current_detail::NarrowOf(whole, chars::Narrow::kChapter)
             ? whole : chars::GetWideByte(base, header + kProfile + kPChapter);
}

bool GroupItems(const Chunk& c, const Resolver& r, std::vector<uint32_t>* ids) {
  ids->clear();
  if (!(c.flags & kGroupsKnown)) return false;
  for (const Entry& e : c.numbers) {
    uint32_t n = 0;
    if (e.kind != Kind::Item || !(e.flags & kGroupItem) || !r.index_of || !r.index_of(e.kind, e.uuid, &n)) continue;
    if (!r.loaded || r.loaded(e.kind, n)) ids->push_back(n);
  }
  return true;
}

void SetGroupItems(Chunk* c, const std::vector<uint32_t>& ids, const Resolver& r) {
  c->flags |= kGroupsKnown;
  auto at = std::find_if(c->numbers.begin(), c->numbers.end(), [](const Entry& e) { return !(e.flags & kRequired); });
  for (const uint32_t id : ids) {
    Entry e;
    e.kind = Kind::Item;
    e.flags = kRequired | kGroupItem;
    e.number = id;
    // (an official item has a UUID too: here every one is named)
    if (r.uuid_of && r.uuid_of(Kind::Item, id, &e.uuid)) at = c->numbers.insert(at, e) + 1;
  }
}

bool ChapterPlayable(uint8_t* base, uint32_t header, const Chunk& c, const Resolver& r) {
  const uint32_t n = RecordedChapter(base, header);
  if (n == 0 || Official(r, Kind::Chapter, n)) return true;
  for (const Entry& e : c.numbers)
    if (e.kind == Kind::Chapter && e.number == n) return true;
  return !r.loaded || r.loaded(Kind::Chapter, n);
}

std::vector<Entry> EquipGone(uint8_t* base, uint32_t header, const Chunk& c, const Resolver& r) {
  std::vector<Entry> gone;
  if (!r.loaded) return gone;
  for (uint32_t s = 0; s < kEquipSlots; ++s) {
    const uint32_t n = port::L32(base, header + kProfile + kPEquip + 4 * s);
    if (n == 0 || Official(r, Kind::Item, n) || r.loaded(Kind::Item, n)) continue;
    const auto same = [n](const Entry& e) { return e.kind == Kind::Item && e.number == n; };
    if (std::any_of(c.numbers.begin(), c.numbers.end(), same) || std::any_of(gone.begin(), gone.end(), same)) continue;
    gone.push_back(Entry{Kind::Item, kRequired, n, Uuid{}});
  }
  return gone;
}

uint32_t ListStatus(uint32_t status, uint32_t recorded, uint32_t here, const std::function<bool(uint32_t)>& official) {
  if (status != kListNoPackage) return status;
  const uint32_t gone = recorded & ~here;
  for (uint32_t bit = 0; bit < 32; ++bit)
    if ((gone >> bit & 1) && official(bit + 1)) return status;
  return kListPlayable;
}

uint32_t RecordedCharacter(uint8_t* base, uint32_t header, const Chunk& c) {
  const uint32_t at = header + kProfile + kPCharacter;
  const uint8_t byte = port::L8(base, at);
  for (const Entry& e : c.numbers)
    if (e.kind == Kind::Character && chars::NarrowId(e.number) == byte) return e.number;
  return chars::GetWideByte(base, at);
}

bool CharacterPlayable(uint8_t* base, uint32_t header, const Chunk& c, const Resolver& r, Map* m) {
  const uint8_t byte = port::L8(base, header + kProfile + kPCharacter);  // (a file's bytes: nothing is kept wide for them)
  if (Official(r, Kind::Character, byte)) return true;
  for (const Entry& e : c.numbers)
    if (e.kind == Kind::Character && chars::NarrowId(e.number) == byte) return true;
  if (byte < chars::kSeatFirst || byte > chars::kSeatLast) return false;
  if (chars::Known(base, byte)) return true;
  uint32_t run = 0;
  if (!r.of_seat || !r.of_seat(byte, &run)) return false;
  m->to[{Kind::Character, byte}] = run;
  m->identity = false;
  return true;
}

void ApplyProfile(uint8_t* base, uint32_t header, const Chunk& c, const Map& m, const Resolver& r,
                  std::vector<std::pair<uint32_t, uint8_t>>* to_ext,
                  std::vector<std::pair<uint32_t, uint32_t>>* mastery) {
  const uint32_t p = header + kProfile;
  uint32_t n = 0;
  if (Lookup(m, Kind::Character, RecordedCharacter(base, header, c), &n)) {
    chars::PutWideByte(base, p + kPCharacter, n, chars::Narrow::kId);
    port::S32(base, header + kHCharacter, n);
  }
  if (Lookup(m, Kind::Chapter, RecordedChapter(base, header), &n)) {
    chars::KeepWideByte(base, p + kPChapter, n, chars::Narrow::kChapter);
    port::S32(base, header + kHChapter, n);
  }
  for (uint32_t s = 0; s < kEquipSlots; ++s) {
    const uint32_t a = p + kPEquip + 4 * s;
    if (Lookup(m, Kind::Item, port::L32(base, a), &n)) port::S32(base, a, n);
  }

  // the inventory: every listed stock-range item's byte moves from its recorded id to this run's
  std::vector<uint8_t> inv(kInventory);
  std::memcpy(inv.data(), base + p + kPInventory, kInventory);
  std::vector<std::pair<uint32_t, uint8_t>> put;
  for (const Entry& e : c.numbers) {
    if (e.kind != Kind::Item || (e.flags & kGroupItem) || e.number == 0 || e.number >= kInventory) continue;
    port::S8(base, p + kPInventory + e.number, 0);
    if (inv[e.number] && Lookup(m, Kind::Item, e.number, &n)) put.push_back({n, inv[e.number]});
  }
  for (const InvEntry& e : c.inv) {
    if (r.index_of && r.index_of(Kind::Item, e.item, &n)) put.push_back({n, e.byte});
  }
  for (const auto& [id, byte] : put) {
    if (id > 0 && id < kInventory)
      port::S8(base, p + kPInventory + id, byte);
    else if (to_ext && id >= kInventory)
      to_ext->push_back({id, byte});
  }

  // the kill counts by enemy record (below 256: the stock array)
  std::vector<uint32_t> kills(kKills);
  for (uint32_t i = 0; i < kKills; ++i) kills[i] = port::L32(base, p + kPKills + 4 * i);
  std::vector<std::pair<uint32_t, uint32_t>> moved;
  for (const Entry& e : c.numbers) {
    if (e.kind != Kind::Enemy || e.number >= kKills) continue;
    port::S32(base, p + kPKills + 4 * e.number, 0);
    if (kills[e.number] && Lookup(m, Kind::Enemy, e.number, &n) && n < kKills) moved.push_back({n, kills[e.number]});
  }
  // (two recorded records of one enemy may be one here: the larger count)
  for (const auto& [rec, count] : moved)
    if (count > port::L32(base, p + kPKills + 4 * rec)) port::S32(base, p + kPKills + 4 * rec, count);

  if (mastery)
    for (const MasteryEntry& e : c.mastery)
      if (r.index_of && r.index_of(Kind::Item, e.item, &n)) mastery->push_back({n, e.points});
}

uint32_t ApplyStream(uint8_t* base, uint32_t stream, uint32_t len, const Map& m) {
  uint32_t changed = 0;
  WalkEquipBlocks(base, stream, len, [&](uint32_t block) {
    for (uint32_t s = 0; s < kEquipSlots; ++s) {
      const uint32_t a = block + 4 * s;
      uint32_t n = 0;
      const uint32_t v = port::L32(base, a);
      if (v && Lookup(m, Kind::Item, v, &n)) {
        if (n != v) ++changed;
        port::S32(base, a, n);
      }
    }
  });
  return changed;
}

std::string DescribeMissing(const std::vector<Entry>& missing) {
  uint32_t chars = 0, chapters = 0, items = 0, enemies = 0;
  for (const Entry& e : missing) {
    if (e.kind == Kind::Character) ++chars;
    else if (e.kind == Kind::Chapter) ++chapters;
    else if (e.kind == Kind::Item) ++items;
    else if (e.kind == Kind::Enemy) ++enemies;
  }
  std::string s;
  auto add = [&](uint32_t n, const char* one, const char* many) {
    if (!n) return;
    if (!s.empty()) s += ", ";
    s += n == 1 ? std::string(one) : std::to_string(n) + " " + many;
  };
  add(chars, "its character", "characters");
  add(chapters, "its chapter", "chapters");
  add(items, "an item", "items");
  add(enemies, "an enemy", "enemies");
  return s;
}

}  // namespace hod::replayids
