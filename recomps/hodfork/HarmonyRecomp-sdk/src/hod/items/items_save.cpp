// OpenHoD: OHIT and OHEQ, non-official items in the save by UUID (items_save.h).
#include "items_save.h"

#include <algorithm>
#include <cstring>
#include <map>
#include <mutex>
#include <unordered_map>
#include <unordered_set>

#include "../chars/current.h"
#include "../chars/rows.h"
#include "../ids/registry.h"
#include "../ports/port_common.h"
#include "../ports/save_meta.h"
#include "../ports/savefile.h"
#include "items.h"
#include "items_inv.h"
#include "items_mastery.h"

namespace hod::items::save {
namespace {

using hod::port::Get16;
using hod::port::Get32;
using hod::port::L32;
using hod::port::L8;
using hod::port::Put16;
using hod::port::Put32;
using hod::port::S32;
using hod::port::S8;
using ids::Kind;

std::mutex g_mu;
// OHIT entries kept as read: for items not installed this run (whole entries, mastery included). For an installed item,
// its mastery goes to items::mastery by character; the entries of characters not installed this run are kept here (20
// bytes each: character uuid, points), by item UUID, and written back with the item.
std::vector<std::vector<uint8_t>> g_dormant_items;
std::unordered_map<ids::Uuid, std::vector<uint8_t>, ids::UuidHash> g_kept_mastery;
unsigned g_unsaved_mastery_logged = 0;
// OHEQ entries kept as read (36 bytes each, written back as v2): an item or character not installed, or a slot past
// the stock 15.
std::vector<std::vector<uint8_t>> g_kept_equips;
unsigned g_unsaved_logged = 0;
// OHMT's step 7 (items_save.h): what Loaded held by UUID from the stock block, and the UUIDs (items) and character
// slots (equipment) this load's OHIT and OHEQ had, so Finished applies only the legacy entries no chunk entry stood for.
struct LegacyItem {
  ids::Uuid item;
  uint8_t byte;
};
std::vector<LegacyItem> g_legacy_items;
std::vector<std::vector<uint8_t>> g_legacy_equips;  // as OHEQ v2 entries
std::unordered_set<ids::Uuid, ids::UuidHash> g_ohit_seen;
std::vector<std::pair<ids::Uuid, uint32_t>> g_oheq_seen;

ids::Uuid UuidAt(const uint8_t* p) {
  ids::Uuid u;
  std::memcpy(u.b, p, 16);
  return u;
}

// A non-official item id this build can place: a stock id below 8331 or an extension id.
bool Placeable(uint32_t id) {
  if (items::IsExt(id)) return true;
  return id != 0 && id < kStockIdEnd && !ids::IsOfficial(Kind::Item, id);
}

uint8_t ByteOf(uint8_t* base, uint32_t model, uint32_t id) {
  return items::IsExt(id) ? inv::Get(model, id) : L8(base, model + inv::kInvOffset + id);
}
void SetByte(uint8_t* base, uint32_t model, uint32_t id, uint8_t v) {
  if (items::IsExt(id)) inv::Set(model, id, v);
  else S8(base, model + inv::kInvOffset + id, v);
}

uint32_t EquipWord(uint32_t model, uint32_t ch, uint32_t slot) {
  return model + kEquipOffset + (ch - 1) * kEquipRow + slot * 4;
}

// An equipped word that is a non-official item with a UUID this run (the words the chunk holds by UUID).
bool ByUuid(uint32_t w, ids::Uuid* u) {
  if (w == 0 || !Placeable(w)) return false;
  return ids::UuidOf(Kind::Item, w, u);
}

// An OHEQ v2 entry.
std::vector<uint8_t> EquipEntry(const ids::Uuid& ch, uint32_t slot, const ids::Uuid& item) {
  std::vector<uint8_t> v(kOheqEntry, 0);
  std::memcpy(v.data(), ch.b, 16);
  Put16(&v[16], uint16_t(slot));
  std::memcpy(&v[20], item.b, 16);
  return v;
}

// One OHEQ v2 entry applied (OHEQ's rules), under the lock: resolved, into its slot when the slot is free; not
// resolved (or a slot past 14), kept. 1: placed, 2: the slot holds another item (dropped), 0: kept or already there.
int ApplyEquipLocked(std::vector<uint8_t> v2, uint8_t* base, uint32_t model) {
  const uint8_t* e = v2.data();
  const uint32_t slot = Get16(e + 16);
  uint32_t ch = 0, id = 0;
  const bool resolved = ids::IndexOf(Kind::Character, UuidAt(e), &ch) && ch >= 1 && ch <= kEquipChars &&
                        ids::IndexOf(Kind::Item, UuidAt(e + 20), &id) && Placeable(id);
  if (!resolved || slot >= kEquipSlots) {
    g_kept_equips.push_back(std::move(v2));
    return 0;
  }
  const uint32_t a = EquipWord(model, ch, slot);
  const uint32_t w = L32(base, a);
  ids::Uuid wu;
  // free: empty, or a stale number (a non-official item with no UUID this run, e.g. the item's old number after a
  // run with its mod off); an official item or an item with a UUID stays
  // or the bare hand the game gave the hand while the item's mod was off
  const bool free = w == 0 || (slot < chars::rows::kHands && w == chars::rows::kBareHand && id != w) ||
                    (w != id && !ids::IsOfficial(Kind::Item, w) && !ids::UuidOf(Kind::Item, w, &wu));
  if (free) {
    S32(base, a, id);
    return 1;
  }
  return w != id ? 2 : 0;  // the slot holds another item now: that one stays
}

// Whether the character's own entry (OHCR, chars/rows.h) says what it wears: a mod's character with one. The stock block's
// old copy of its row is out of date then.
bool RowsSay(const ids::Uuid& character) {
  uint32_t ch = 0;
  if (ids::IndexOf(Kind::Character, character, &ch) && ids::IsOfficial(Kind::Character, ch)) return false;
  return chars::rows::Global().Has(character);
}
// The same with something in that slot: an OHEQ entry for it is out of date. (With nothing there the entry may be all that is
// known of the item: a save HoD Tools converted before they wrote OHCR.)
bool RowsFill(const ids::Uuid& character, uint32_t slot) {
  chars::rows::Entry e;
  if (slot >= kEquipSlots || !RowsSay(character) || !chars::rows::Global().Get(character, &e)) return false;
  if (e.raw_version) return true;
  for (const auto& worn : e.equips)
    if (worn.first == slot) return true;
  const uint32_t w = e.rows.size() >= kEquipRow ? Get32(&e.rows[slot * 4]) : 0;
  return w != 0 && !(slot < chars::rows::kHands && w == chars::rows::kBareHand);
}

// OHMT's step 7 of Loaded (items_save.h): hold by UUID, then clear. Returns the bytes and words cleared.
void HoldAndClear(uint8_t* base, uint32_t model, unsigned* bytes, unsigned* words) {
  ids::Uuid u;
  std::vector<LegacyItem> items;
  std::vector<std::vector<uint8_t>> equips;
  for (uint32_t id = 1; id < kStockIdEnd; ++id) {
    if (ids::IsOfficial(Kind::Item, id)) continue;
    const uint8_t b = L8(base, model + inv::kInvOffset + id);
    // only a number OHMT names is held and cleared: one it doesn't name had no UUID when the file was written, so the
    // game read the byte at its number, and it stays there (with or without a UUID this run)
    if (!savemeta::OldUuid(Kind::Item, id, &u)) continue;
    bool dup = false;
    for (const LegacyItem& l : items) dup = dup || l.item == u;
    if (b && !dup) items.push_back(LegacyItem{u, b});  // (two old numbers on one UUID: the first is kept)
    if (b) ++*bytes;
    S8(base, model + inv::kInvOffset + id, 0);
  }
  for (uint32_t ch = 1; ch <= kEquipChars; ++ch) {
    ids::Uuid cu;
    // the character as the writing run numbered it: official numbers never move
    const bool holdable = ids::IsOfficial(Kind::Character, ch) ? ids::UuidOf(Kind::Character, ch, &cu)
                                                               : savemeta::OldUuid(Kind::Character, ch, &cu);
    for (uint32_t s = 0; s < kEquipSlots; ++s) {
      const uint32_t w = L32(base, EquipWord(model, ch, s));
      if (w == 0 || ids::IsOfficial(Kind::Item, w)) continue;
      // an extension id is cleared on every load (as without OHMT); otherwise only a word OHMT names, in a row OHMT
      // can name, is held and cleared: any other number stays where the game read it
      bool clear = items::IsExt(w);
      ids::Uuid iu;
      if (holdable && savemeta::OldUuid(Kind::Item, w, &iu)) {
        equips.push_back(EquipEntry(cu, s, iu));
        clear = true;
      }
      if (clear) {
        S32(base, EquipWord(model, ch, s), 0);
        ++*words;
      }
    }
  }
  std::lock_guard<std::mutex> lock(g_mu);
  g_legacy_items = std::move(items);
  g_legacy_equips = std::move(equips);
}

}  // namespace

void NewLaunch(uint32_t model) {
  {
    std::lock_guard<std::mutex> lock(g_mu);
    g_dormant_items.clear();
    g_kept_mastery.clear();
    g_kept_equips.clear();
    g_legacy_items.clear();
    g_legacy_equips.clear();
    g_ohit_seen.clear();
    g_oheq_seen.clear();
  }
  inv::Clear(model);
  // every load and the game's reset start from no mastery past the stock words: OHIT's reader fills it back
  mastery::Clear(model);
}

void OnLoaded(bool has_ohit, bool has_oheq, uint8_t* base, uint32_t model, bool numbered) {
  NewLaunch(model);  // (nothing of the save before this one)
  ids::Uuid u;
  unsigned bytes = 0, words = 0;
  if (numbered) {
    HoldAndClear(base, model, &bytes, &words);
    std::lock_guard<std::mutex> lock(g_mu);
    if (bytes || words || !g_legacy_items.empty() || !g_legacy_equips.empty())
      PORT_LOG("openhod: items: OHMT: %u inventory byte(s) and %u equipped word(s) of mod items cleared, %zu byte(s) "
               "and %zu word(s) held by UUID", bytes, words, g_legacy_items.size(), g_legacy_equips.size());
    return;
  }
  for (uint32_t id = 1; has_ohit && id < kStockIdEnd; ++id) {
    if (ids::IsOfficial(Kind::Item, id) || !ids::UuidOf(Kind::Item, id, &u)) continue;
    if (L8(base, model + inv::kInvOffset + id)) ++bytes;
    S8(base, model + inv::kInvOffset + id, 0);
  }
  // An extension id in an equipped word is always cleared, chunk or not: its byte lived in the extension store just
  // cleared, and its number means nothing outside the run that wrote it (OHEQ holds it by UUID if it had one). The
  // words OHEQ holds by UUID are cleared only in the rows of characters with a UUID this run: the writer saves only
  // those rows, so a character without one keeps its words at their numbers.
  for (uint32_t ch = 1; ch <= kEquipChars; ++ch) {
    ids::Uuid cu;
    const bool by_uuid = has_oheq && ids::UuidOf(Kind::Character, ch, &cu);
    for (uint32_t s = 0; s < kEquipSlots; ++s) {
      const uint32_t w = L32(base, EquipWord(model, ch, s));
      if (items::IsExt(w) || (by_uuid && ByUuid(w, &u))) {
        S32(base, EquipWord(model, ch, s), 0);
        ++words;
      }
    }
  }
  if (bytes || words)
    PORT_LOG("openhod: items: %u inventory byte(s) and %u equipped word(s) of mod items cleared (OHIT/OHEQ hold them)",
             bytes, words);
}

bool ReadOhit(const std::vector<uint8_t>& d, uint8_t* base, uint32_t model) {
  // check the whole chunk before applying any of it
  for (size_t i = 0; i < d.size();) {
    if (d.size() - i < kOhitHead) return false;
    const size_t n = size_t(d[i + 20]) * kMasteryEntry;
    if (d.size() - i - kOhitHead < n) return false;
    i += kOhitHead + n;
  }
  std::lock_guard<std::mutex> lock(g_mu);
  unsigned placed = 0, masteries = 0;
  for (size_t i = 0; i < d.size();) {
    const size_t len = kOhitHead + size_t(d[i + 20]) * kMasteryEntry;
    const ids::Uuid u = UuidAt(&d[i]);
    g_ohit_seen.insert(u);
    uint32_t id = 0;
    if (!u.IsNil() && ids::IndexOf(Kind::Item, u, &id) && Placeable(id)) {
      SetByte(base, model, id, d[i + 16]);
      ++placed;
      // its mastery, by character: a character installed this run (ids 1-16, the ports' bound) into the store (a mod
      // item with a UUID is always routed there: items_mastery.h), any other kept and written back
      for (size_t k = 0; k < d[i + 20]; ++k) {
        const uint8_t* m = &d[i + kOhitHead + k * kMasteryEntry];
        uint32_t ch = 0;
        if (ids::IndexOf(Kind::Character, UuidAt(m), &ch) && ch >= 1 && ch <= mastery::kStockCharacters) {
          mastery::Set(model, ch, id, Get32(m + 16));
          ++masteries;
        } else {
          auto& kept = g_kept_mastery[u];
          kept.insert(kept.end(), m, m + kMasteryEntry);
        }
      }
    } else {
      g_dormant_items.emplace_back(d.begin() + i, d.begin() + i + len);
    }
    i += len;
  }
  PORT_LOG("openhod: items: OHIT: %u item(s) placed (%u mastery entries), %zu kept for items not installed", placed,
           masteries, g_dormant_items.size());
  return true;
}

bool ReadOheq(const std::vector<uint8_t>& d, uint16_t version, uint8_t* base, uint32_t model) {
  if (d.size() % kOheqEntry != 0 || (version != 1 && version != 2)) return false;
  std::lock_guard<std::mutex> lock(g_mu);
  unsigned placed = 0, taken = 0;
  for (size_t i = 0; i < d.size(); i += kOheqEntry) {
    const uint8_t* e = &d[i];
    const uint32_t slot = version == 1 ? e[16] : Get16(e + 16);
    std::vector<uint8_t> v2(e, e + kOheqEntry);  // kept entries are written back as v2
    Put16(&v2[16], uint16_t(slot));
    v2[18] = v2[19] = 0;
    g_oheq_seen.emplace_back(UuidAt(e), slot);
    const int r = ApplyEquipLocked(std::move(v2), base, model);
    if (r == 1) ++placed;
    if (r == 2) ++taken;
  }
  PORT_LOG("openhod: items: OHEQ v%u: %u item(s) equipped, %u slot(s) already taken, %zu kept", version, placed, taken,
           g_kept_equips.size());
  return true;
}

std::vector<uint8_t> WriteOhit(uint8_t* base, uint32_t model) {
  std::vector<uint32_t> ids_in_use;
  for (uint32_t id = 1; id < kStockIdEnd; ++id)
    if (!ids::IsOfficial(Kind::Item, id) && L8(base, model + inv::kInvOffset + id)) ids_in_use.push_back(id);
  for (const auto& [id, v] : inv::Snapshot(model)) ids_in_use.push_back(id);
  // the mastery store by item: {character, points}, characters in order (Snapshot's); an item's mastery is saved
  // whether or not it is owned now
  std::map<uint32_t, std::vector<std::pair<uint32_t, uint32_t>>> mastered;
  for (const mastery::Entry& e : mastery::Snapshot(model)) mastered[e.id].emplace_back(e.character, e.points);
  for (const auto& m : mastered)
    if (Placeable(m.first)) ids_in_use.push_back(m.first);  // (OHIT holds mod items only)
  std::lock_guard<std::mutex> lock(g_mu);
  std::vector<uint8_t> o;
  std::unordered_map<ids::Uuid, bool, ids::UuidHash> written;
  unsigned unsaved = 0, unsaved_mastery = 0;
  // one entry: the item, its byte, then its mastery list (the store's characters with a UUID, then the kept entries of
  // other characters; at most 255, the count's range)
  auto put = [&](const ids::Uuid& u, uint8_t byte, uint32_t id) {
    o.insert(o.end(), u.b, u.b + 16);
    o.push_back(byte);
    o.insert(o.end(), 3, 0);
    const size_t count_at = o.size();
    o.push_back(0);
    size_t n = 0;
    std::vector<ids::Uuid> chars;
    if (auto m = mastered.find(id); m != mastered.end()) {
      for (const auto& [ch, points] : m->second) {
        ids::Uuid cu;
        if (!ids::UuidOf(Kind::Character, ch, &cu)) {
          // (a mod character's mastery is saved with its rows: chars/rows.h, OHCR)
          if (!chars::IsRosterId(ch)) ++unsaved_mastery;
          continue;
        }
        if (n == 255) break;
        o.insert(o.end(), cu.b, cu.b + 16);
        uint8_t p[4];
        Put32(p, points);
        o.insert(o.end(), p, p + 4);
        chars.push_back(cu);
        ++n;
      }
    }
    if (auto k = g_kept_mastery.find(u); k != g_kept_mastery.end()) {
      for (size_t i = 0; i + kMasteryEntry <= k->second.size() && n < 255; i += kMasteryEntry) {
        const ids::Uuid cu = UuidAt(&k->second[i]);
        if (std::find(chars.begin(), chars.end(), cu) != chars.end()) continue;  // (the store's entry wins)
        o.insert(o.end(), k->second.begin() + i, k->second.begin() + i + kMasteryEntry);
        chars.push_back(cu);
        ++n;
      }
    }
    o[count_at] = uint8_t(n);
    written[u] = true;
  };
  for (uint32_t id : ids_in_use) {
    ids::Uuid u;
    if (!ids::UuidOf(Kind::Item, id, &u)) {
      if (items::IsExt(id)) ++unsaved;  // (a stock id stays in the stock block at its number)
      continue;
    }
    if (!written.count(u)) put(u, ByteOf(base, model, id), id);
  }
  // kept mastery (characters not installed this run) of an item installed but neither owned nor mastered now
  for (const auto& k : g_kept_mastery) {
    uint32_t id = 0;
    if (!written.count(k.first) && ids::IndexOf(Kind::Item, k.first, &id) && Placeable(id))
      put(k.first, ByteOf(base, model, id), id);
  }
  for (const auto& e : g_dormant_items) {
    const ids::Uuid u = UuidAt(e.data());
    if (written.count(u)) continue;  // (one entry per UUID: the first kept)
    o.insert(o.end(), e.begin(), e.end());
    written[u] = true;
  }
  if (unsaved && g_unsaved_logged < 4) {
    ++g_unsaved_logged;
    PORT_LOG("openhod: items: %u mod item(s) past the stock ids have no UUID (no identity.txt line): not saved",
             unsaved);
  }
  if (unsaved_mastery && g_unsaved_mastery_logged < 4) {
    ++g_unsaved_mastery_logged;
    PORT_LOG("openhod: items: %u mastery entry(ies) of characters with no UUID: not saved", unsaved_mastery);
  }
  return o;
}

std::vector<uint8_t> WriteOheq(uint8_t* base, uint32_t model) {
  std::lock_guard<std::mutex> lock(g_mu);
  std::vector<uint8_t> o;
  for (uint32_t ch = 1; ch <= kEquipChars; ++ch) {
    ids::Uuid cu;
    if (!ids::UuidOf(Kind::Character, ch, &cu)) continue;
    for (uint32_t s = 0; s < kEquipSlots; ++s) {
      ids::Uuid iu;
      if (!ByUuid(L32(base, EquipWord(model, ch, s)), &iu)) continue;
      o.insert(o.end(), cu.b, cu.b + 16);
      uint8_t sl[4] = {};
      Put16(sl, uint16_t(s));
      o.insert(o.end(), sl, sl + 4);
      o.insert(o.end(), iu.b, iu.b + 16);
    }
  }
  const size_t fresh = o.size();
  for (const auto& e : g_kept_equips) {
    bool dup = false;
    for (size_t i = 0; i < fresh && !dup; i += kOheqEntry) dup = std::equal(e.begin(), e.end(), o.begin() + i);
    if (!dup) o.insert(o.end(), e.begin(), e.end());
  }
  return o;
}

void OnFinished(uint8_t* base, uint32_t model) {
  std::lock_guard<std::mutex> lock(g_mu);
  // (an earlier build kept such entries for good, some of them another item's: HoD Tools named the seat of a save this game
  // had taken over, and the old copy's numbers were read as this game's)
  if (const size_t gone = std::erase_if(g_kept_equips, [](const std::vector<uint8_t>& e) {
        return RowsFill(UuidAt(e.data()), Get16(e.data() + 16));
      }))
    PORT_LOG("openhod: items: OHEQ: %zu entry(ies) of characters whose own rows say what they wear: dropped", gone);
  if (g_legacy_items.empty() && g_legacy_equips.empty()) return;
  unsigned placed = 0, equipped = 0, taken = 0, skipped = 0;
  const size_t dormant0 = g_dormant_items.size(), kept0 = g_kept_equips.size();
  for (const LegacyItem& l : g_legacy_items) {
    if (g_ohit_seen.count(l.item)) {
      ++skipped;  // OHIT holds the item: its entry is the truth
      continue;
    }
    uint32_t id = 0;
    if (ids::IndexOf(Kind::Item, l.item, &id) && Placeable(id)) {
      SetByte(base, model, id, l.byte);
      ++placed;
    } else {
      std::vector<uint8_t> e(l.item.b, l.item.b + 16);  // kept as an OHIT entry with no mastery
      e.push_back(l.byte);
      e.insert(e.end(), 4, 0);
      g_dormant_items.push_back(std::move(e));
    }
  }
  for (std::vector<uint8_t>& v2 : g_legacy_equips) {
    const ids::Uuid cu = UuidAt(v2.data());
    const uint32_t slot = Get16(&v2[16]);
    if (RowsSay(cu)) {
      ++skipped;  // the block's row is an old copy
      continue;
    }
    if (std::find(g_oheq_seen.begin(), g_oheq_seen.end(), std::make_pair(cu, slot)) != g_oheq_seen.end()) {
      ++skipped;  // OHEQ holds the slot
      continue;
    }
    const std::vector<uint8_t> entry = v2;
    const int r = ApplyEquipLocked(std::move(v2), base, model);
    if (r == 1) ++equipped;
    if (r == 2) {
      ++taken;  // the slot holds another item now: the entry is kept (written back in OHEQ), not dropped
      g_kept_equips.push_back(entry);
    }
  }
  PORT_LOG("openhod: items: OHMT legacy: %u byte(s) placed, %u item(s) equipped, %u slot(s) taken (kept), %zu+%zu "
           "kept in all, %u held by a chunk", placed, equipped, taken,
           g_dormant_items.size() - dormant0, g_kept_equips.size() - kept0, skipped);
  g_legacy_items.clear();
  g_legacy_equips.clear();
}

size_t DormantItems() {
  std::lock_guard<std::mutex> lock(g_mu);
  return g_dormant_items.size();
}
ids::Uuid TakeKeptEquip(const ids::Uuid& character, uint32_t slot) {
  std::lock_guard<std::mutex> lock(g_mu);
  ids::Uuid item;
  std::erase_if(g_kept_equips, [&](const std::vector<uint8_t>& e) {
    if (!(UuidAt(e.data()) == character) || Get16(e.data() + 16) != slot) return false;
    if (item.IsNil()) item = UuidAt(e.data() + 20);
    return true;
  });
  return item;
}

bool KeepEquip(const ids::Uuid& character, uint32_t slot, const ids::Uuid& item) {
  uint32_t ch = 0;
  if (slot >= kEquipSlots || !ids::IndexOf(Kind::Character, character, &ch) || ch < 1 || ch > kEquipChars ||
      !ids::IsOfficial(Kind::Character, ch))
    return false;
  std::lock_guard<std::mutex> lock(g_mu);
  // (one for a slot, the newest: as chars/rows.cpp PutPending)
  std::erase_if(g_kept_equips, [&](const std::vector<uint8_t>& e) { return UuidAt(e.data()) == character && Get16(e.data() + 16) == slot; });
  g_kept_equips.push_back(EquipEntry(character, slot, item));
  return true;
}

size_t DormantEquips() {
  std::lock_guard<std::mutex> lock(g_mu);
  return g_kept_equips.size();
}

namespace {

bool OhitReader(const savefile::Chunk& c, uint8_t* base) { return ReadOhit(c.data, base, savefile::Model()); }
bool OheqReader(const savefile::Chunk& c, uint8_t* base) {
  return ReadOheq(c.data, c.version, base, savefile::Model());
}
bool OhitWriter(savefile::Chunk* out, uint8_t* base) {
  out->data = WriteOhit(base, savefile::Model());
  return !out->data.empty();
}
bool OheqWriter(savefile::Chunk* out, uint8_t* base) {
  out->data = WriteOheq(base, savefile::Model());
  return !out->data.empty();
}
// Only a chunk the file has clears the stock words it stands for: a save written before OHIT/OHEQ existed, or with no
// mod item to hold, keeps its non-official numbers in place (as a stock save does, §4.3 step 7).
// With OHMT (the save's own numbering), Loaded holds and clears by it instead (items_save.h).
void Loaded(bool area, uint8_t* base) {
  OnLoaded(area && savefile::Has(savefile::Tag("OHIT")), area && savefile::Has(savefile::Tag("OHEQ")), base,
           savefile::Model(), area && savemeta::Numbered());
}
void Finished(bool, uint8_t* base) { OnFinished(base, savefile::Model()); }

// Both required: a build that doesn't know them would load the stock block's (cleared) numbers and drop the items.
// Loaded and Finished are on OHIT only (they serve both).
const bool g_registered = [] {
  savefile::Register(savefile::Tag("OHIT"), kOhitVersion, true, OhitReader, OhitWriter, Loaded, Finished);
  savefile::Register(savefile::Tag("OHEQ"), kOheqVersion, true, OheqReader, OheqWriter);
  return true;
}();

}  // namespace

}  // namespace hod::items::save
