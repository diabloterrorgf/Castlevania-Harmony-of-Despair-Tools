// openhod: an old save read by its own numbers (save_record.h).
#include "save_record.h"

#include <algorithm>
#include <array>
#include <bit>
#include <cmath>
#include <cstring>
#include <set>
#include <vector>

#include "../chars/current.h"
#include "../chars/rows.h"
#include "../ids/json_min.h"
#include "../ids/registry.h"
#include "../items/items.h"
#include "../items/items_save.h"
#include "port_common.h"
#include "save_meta.h"
#include "sha256.h"

namespace hod::saverecord {

using ids::Kind;
using ids::Uuid;
using port::Get16;
using port::Get32;
using port::Put32;

namespace {

namespace rows = chars::rows;

// The game's save model (docs: SAVE_NUMBER_KEYED_FIELDS.md §2)
constexpr uint32_t kEquip = 0x0028, kInventory = 0x03E8, kMastery = 0x2638, kKills = 0x3700;
constexpr uint32_t kEquipWords = 15, kMasterySlots = 50, kKillSlots = 256, kCharacters = 16;
constexpr uint32_t kFirstModChapter = 12, kStockChapters = 32;
constexpr uint32_t kSeatFirst = 12, kSeatLast = 15;
constexpr uint32_t kItemFirst = 51, kItemEnd = 8321;  // (the item kinds' ids, types 3-14)

// The game's type table (items.h kTypeTable: a static table in its image).
constexpr uint32_t kTypes[17] = {0, 1, 41, 51, 551, 1551, 1651, 1851, 1861, 2061, 2161, 2211, 2221, 2321, 7321, 8321, 8331};
constexpr uint32_t kGlyph = 9;

// The kinds the game keeps mastery for: subweapon, glyph, spirit, beast (saveremap.MASTERY_KINDS).
bool Mastered(uint32_t type) { return type == 5 || type == kGlyph || type == 10 || type == 11; }

struct Item {
  uint32_t type, index;
};
Item ItemOf(uint32_t id) {
  const items::Decoded d = items::Decode(kTypes, id);
  return {d.type, d.index};
}

// The names older tools wrote in a record for five items that had fixed numbers, and the items' own (tools/hodlib/itemslots.py
// PIN_ITEMS; a closed list: no tool writes such a name any more).
struct OldName {
  uint32_t type, index;
  const char *was, *is;
};
constexpr OldName kOldNames[] = {
    {6, 116, "063c84f7-30b9-59ea-8ec5-61593856b17f", "56e4d462-09ea-464a-9569-eab72e96087d"},
    {6, 117, "4bbc1ad3-e87e-53fe-8825-da127eb7f534", "571608db-43c0-4d94-b799-21541ca4db15"},
    {6, 118, "26b1cd00-8a5a-5791-858b-fb7513765816", "f0c03f20-7a3c-4b2c-bc9c-7dedd4c5df1c"},
    {8, 26, "ee4dcd79-0a20-56d9-8a76-4c78773f0a5c", "c96cf5e0-125a-448b-8a27-727098bb2a60"},
    {3, 160, "4b6120db-1d93-5c1e-84a0-19c325bbeaef", "c9b59d9e-014e-4a08-8c44-7b0fa7f3a3ab"}};

bool IsHash(const std::string& s) {
  return s.size() == 64 && s.find_first_not_of("0123456789abcdef") == std::string::npos;
}

// {kind: {uuid: number}} checked as the tools check it (saveremap.clean_numbers), in the block's terms.
bool ReadNumbers(const json::Value& v, Numbers* out, std::string* why) {
  auto fail = [&](const std::string& w) {
    *why = w;
    return false;
  };
  out->clear();
  if (!v.IsObject()) return fail("its numbers are not an object");
  std::set<std::string> kinds;
  for (const auto& [kind, by] : v.fields) {
    if (!by.IsObject() || !kinds.insert(kind).second) return fail("\"" + kind + "\" is not a kind of numbers");
    uint32_t type = 0;
    const bool item = ids::EquipKindType(kind, &type);
    std::set<uint32_t> numbers;
    std::set<Uuid> uuids;
    for (const auto& [text, n] : by.fields) {
      Uuid u;
      if (!ids::Parse(text, &u) || u.IsNil() || n.type != json::Value::Type::Number || n.number < 0 ||
          n.number > double(UINT32_MAX) || n.number != std::floor(n.number))
        return fail(kind + " " + text + " is not a uuid and a number");
      const uint32_t number = uint32_t(n.number);
      if (!numbers.insert(number).second || !uuids.insert(u).second)
        return fail(kind + " " + std::to_string(number) + " is given twice");
      if (item) {
        // (past the kind's own range: an extension id, which an old save can't hold)
        if (number < kTypes[type + 1] - kTypes[type] && !ids::IsOfficial(Kind::Item, kTypes[type] + number))
          out->emplace(std::pair(Kind::Item, kTypes[type] + number), u);
      } else if (kind == "chapter") {
        if (number >= kFirstModChapter && number <= kStockChapters) out->emplace(std::pair(Kind::Chapter, number), u);
      } else if (kind == "enemy_record") {
        if (!ids::IsOfficial(Kind::Enemy, number)) out->emplace(std::pair(Kind::Enemy, number), u);
      } else if (kind == "package") {
        if (number) out->emplace(std::pair(Kind::Package, number), u);
      } else if (kind == "character") {
        if (number >= kSeatFirst && number <= kSeatLast) out->emplace(std::pair(Kind::Character, number), u);
      }
    }
  }
  for (const OldName& o : kOldNames) {  // (as saveremap.known_rows: not when the record has the item's own name, too)
    Uuid was, is;
    const auto at = out->find({Kind::Item, kTypes[o.type] + o.index});
    if (at == out->end() || !ids::Parse(o.was, &was) || !ids::Parse(o.is, &is) || !(at->second == was)) continue;
    if (std::none_of(out->begin(), out->end(), [&](const auto& e) { return e.first.first == Kind::Item && e.second == is; }))
      at->second = is;
  }
  return true;
}

// A level's record as the game leaves an unplayed one (scores -1, times 600000, the rest zero).
bool PlayedLevel(const uint8_t* s, uint32_t n) {
  const uint32_t i = n - 1;
  for (uint32_t d = 0; d < 2; ++d) {
    const uint32_t score = Get32(s + 0x32DC + 8 * i + 4 * d), time = Get32(s + 0x33DC + 8 * i + 4 * d);
    if ((score != 0xFFFFFFFFu && score != 0) || (time != 600000 && time != 0) || s[0x36BC + 2 * i + d]) return true;
  }
  for (uint32_t k = 0; k < 3; ++k)
    if (Get32(s + 0x34DC + 12 * i + 4 * k) || s[0x365C + 3 * i + k]) return true;
  return false;
}

// The 290 bytes of a character's rows in the block (rows.h kFields).
std::vector<uint8_t> RowsOf(const uint8_t* s, uint32_t id) {
  std::vector<uint8_t> out;
  for (const rows::Field& f : rows::kFields) {
    const uint8_t* p = s + f.offset + (id - 1) * f.bytes;
    out.insert(out.end(), p, p + f.bytes);
  }
  return out;
}
bool Any(const std::vector<uint8_t>& v) {
  return std::any_of(v.begin(), v.end(), [](uint8_t b) { return b != 0; });
}

uint32_t EquipWord(const uint8_t* s, uint32_t ch, uint32_t slot) { return Get32(s + kEquip + (ch - 1) * 60 + slot * 4); }

const Uuid* Find(const Numbers& n, Kind k, uint32_t number) {
  const auto it = n.find({k, number});
  return it == n.end() ? nullptr : &it->second;
}

}  // namespace

bool ReadRecord(const std::string& text, const std::string& save_sha, Numbers* out, std::string* why) {
  auto fail = [&](const std::string& w) {
    *why = w;
    return false;
  };
  out->clear();
  json::Value d;
  std::string error;
  if (!json::Parse(text, &d, &error)) return fail("the record is damaged: " + error);
  const json::Value* version = d.Get("version");
  if (!d.IsObject() || !version || version->type != json::Value::Type::Number || version->number != 1)
    return fail("the record is not of a version this build knows");
  const json::Value *numbers = d.Get("numbers"), *pending = d.Get("pending");
  if (pending && pending->type == json::Value::Type::Null) pending = nullptr;
  if (!pending) return numbers ? ReadNumbers(*numbers, out, why) : fail("the record has no numbers");
  // a change that was cut off (saveremap.resolve_pending): the save as it was before it has the old numbers
  const std::string before = pending->Str("save_sha256_before");
  if (!pending->IsObject() || !IsHash(before)) return fail("the record's pending change is damaged");
  const bool changed = save_sha != before;
  if (pending->Bool("converted", false) && changed) return fail("the record was used up by a conversion");
  const json::Value* use = changed || pending->Bool("alone", false) ? pending->Get("to") : numbers;
  if (!use || use->type == json::Value::Type::Null) return fail("the save had no record");
  return ReadNumbers(*use, out, why);
}

bool ReadSeats(const std::string& text, std::map<uint32_t, Uuid>* seats, std::string* of) {
  seats->clear();
  of->clear();
  json::Value d;
  std::string error;
  if (!json::Parse(text, &d, &error) || !d.IsObject()) return false;
  const json::Value *format = d.Get("format"), *by = d.Get("seats");
  if (!format || format->type != json::Value::Type::Number || format->number != 1 || !by || !by->IsObject()) return false;
  std::set<Uuid> once;
  for (const auto& [word, c] : by->fields) {
    uint32_t seat = 0;
    for (uint32_t n = kSeatFirst; n <= kSeatLast; ++n)
      if (word == std::to_string(n)) seat = n;
    Uuid u;
    if (!seat || !c.IsObject() || !ids::Parse(c.Str("character"), &u) || u.IsNil() || !once.insert(u).second ||
        !seats->emplace(seat, u).second)
      return false;
  }
  *of = d.Str("save_sha256");
  return true;
}

savefile::OldSave Convert(const uint8_t* s, const savefile::Beside& beside, savefile::Area* out, std::string* why) {
  using savefile::OldSave;
  out->chunks.clear();
  // ---- what the block holds of mods
  std::set<uint32_t> items, levels, kills;
  std::map<uint32_t, std::vector<uint8_t>> seats;
  for (uint32_t id = kItemFirst; id < kItemEnd; ++id)
    if (s[kInventory + id] && !ids::IsOfficial(Kind::Item, id)) items.insert(id);
  for (uint32_t c = 1; c <= kCharacters; ++c)
    for (uint32_t slot = 0; slot < kEquipWords; ++slot)
      if (const uint32_t w = EquipWord(s, c, slot); w >= kItemFirst && w < kItemEnd && !ids::IsOfficial(Kind::Item, w)) items.insert(w);
  for (uint32_t n = kFirstModChapter; n <= kStockChapters; ++n)
    if (PlayedLevel(s, n)) levels.insert(n);
  for (uint32_t n = 0; n < kKillSlots; ++n)
    if (Get32(s + kKills + 4 * n) && !ids::IsOfficial(Kind::Enemy, n)) kills.insert(n);
  for (uint32_t seat = kSeatFirst; seat <= kSeatLast; ++seat)
    if (std::vector<uint8_t> r = RowsOf(s, seat); Any(r)) seats.emplace(seat, std::move(r));
  if (items.empty() && levels.empty() && kills.empty() && seats.empty()) return OldSave::kPlain;

  // ---- the record
  if (beside.numbers_held) {
    *why = "the record of its numbers can't be read (another program holds it?)";
    return OldSave::kUnsure;
  }
  Numbers record;
  std::string no_record = "no record of its numbers";
  const std::string hash = Sha256Hex(s, savefile::kStockSize);
  const bool have = !beside.numbers.empty() && ReadRecord(beside.numbers, hash, &record, &no_record);
  std::map<uint32_t, Uuid> seated;
  std::string of;
  if (have && beside.characters_held && !seats.empty()) {
    *why = "the old game's list of characters can't be read (another program holds it?)";
    return OldSave::kUnsure;
  }
  if (have && !beside.characters.empty() && ReadSeats(beside.characters, &seated, &of) && !seated.empty()) {
    if (of == hash) {
      std::erase_if(record, [&](const auto& e) {
        return e.first.first == Kind::Character && std::any_of(seated.begin(), seated.end(), [&](const auto& x) { return x.second == e.second; });
      });
      for (const auto& [seat, u] : seated) record[{Kind::Character, seat}] = u;
    } else if (beside.characters_newer) {
      for (const auto& [seat, u] : seated) {
        const Uuid* was = Find(record, Kind::Character, seat);
        if (!seats.count(seat) || (was && *was == u)) continue;
        *why = port::Fmt("seat %u: its character changed in the old game, and not for this save", seat);
        return OldSave::kUnsure;
      }
    }
  }
  auto unsure = [&](Kind k, const char* what, uint32_t n) {
    Uuid now;
    if (!ids::UuidOf(k, n, &now)) {
      // (the enemy records may not be loaded yet: whether a package has the number's place is known)
      if (k != Kind::Enemy || ids::Current()->RecordsKnown() || Find(record, k, n) || !ids::UuidOf(Kind::Package, ids::EnemyPackage(n), &now))
        return false;  // (nothing has it in this start: it stays there)
    }
    const Uuid* was = Find(record, k, n);
    uint32_t at = 0;
    if (was && (k != Kind::Item || *was == now || ids::IndexOf(k, *was, &at))) return false;
    *why = port::Fmt("%s %u: ", what, n) + (was ? "the record names a thing that isn't here, and another has the number" :
                                            have ? "the record doesn't name it" : no_record);
    return true;
  };
  for (uint32_t n : items)
    if (unsure(Kind::Item, "item", n)) return OldSave::kUnsure;
  for (uint32_t n : levels)
    if (unsure(Kind::Chapter, "level", n)) return OldSave::kUnsure;
  for (uint32_t n : kills)
    if (unsure(Kind::Enemy, "enemy", n)) return OldSave::kUnsure;
  if (!have) return OldSave::kPlain;

  // ---- the chunks
  savemeta::Meta m;
  m.stamp = "numbers.json";
  const uint32_t last = s[savemeta::kLastChapter], selected = s[savemeta::kSelectedCharacter];
  if (last >= 1 && last < kFirstModChapter) m.last_chapter = ids::OfficialUuid(Kind::Chapter, last);
  else if (const Uuid* u = Find(record, Kind::Chapter, last)) m.last_chapter = *u;
  if (chars::IsOfficialId(selected)) m.selected_character = ids::OfficialUuid(Kind::Character, selected);
  else if (const Uuid* u = Find(record, Kind::Character, selected)) m.selected_character = *u;
  auto add = [&](const char (&tag)[5], uint16_t version, bool required, std::vector<uint8_t> data) {
    out->chunks.push_back({savefile::Tag(tag), version, uint16_t(required ? savefile::kFlagRequired : 0), std::move(data)});
  };
  std::erase_if(record, [](const auto& e) {
    Uuid now;
    uint32_t at = 0;
    const auto [k, n] = e.first;
    return k == Kind::Chapter && !ids::IndexOf(k, e.second, &at) && !ids::UuidOf(k, n, &now);
  });
  for (const auto& [key, u] : record)
    if (key.first != Kind::Character) m.numbers.push_back({key.first, key.second, u});  // (OHCR has the seats' characters)
  add("OHMT", savemeta::kVersion, true, savemeta::Encode(m));

  // a mastery word is shared by the kinds: it counts for the kinds a character wears (saveremap.mastery_users), glyphs for
  // Shanoa always
  const auto worn_kinds = [&](uint32_t c) {
    std::set<uint32_t> kinds;
    if (c == 6) kinds.insert(kGlyph);
    for (uint32_t slot = 0; slot < kEquipWords; ++slot)
      if (const uint32_t w = EquipWord(s, c, slot); w && w < items::kStockIdEnd) kinds.insert(ItemOf(w).type);
    return kinds;
  };
  std::vector<uint8_t> ohit;
  std::map<uint32_t, std::set<uint32_t>> kinds;
  for (uint32_t c = 1; c <= kCharacters; ++c) kinds[c] = worn_kinds(c);
  const auto points = [&](uint32_t c, uint32_t id) -> uint32_t {
    const Item it = ItemOf(id);
    if (!Mastered(it.type) || it.index >= kMasterySlots || !kinds[c].count(it.type)) return 0;
    return Get32(s + kMastery + (c - 1) * 200 + it.index * 4);
  };
  for (const auto& [key, u] : record) {
    if (key.first != Kind::Item) continue;
    std::vector<std::pair<Uuid, uint32_t>> mastery;
    for (uint32_t c = 1; c <= kCharacters; ++c)
      if (chars::IsOfficialId(c))
        if (const uint32_t p = points(c, key.second)) mastery.push_back({ids::OfficialUuid(Kind::Character, c), p});
    const uint8_t byte = s[kInventory + key.second];
    if (!byte && mastery.empty()) continue;
    ohit.insert(ohit.end(), u.b, u.b + 16);
    ohit.push_back(byte);
    ohit.insert(ohit.end(), 3, 0);
    ohit.push_back(uint8_t(mastery.size()));
    for (const auto& [cu, p] : mastery) {
      uint8_t w[4];
      Put32(w, p);
      ohit.insert(ohit.end(), cu.b, cu.b + 16);
      ohit.insert(ohit.end(), w, w + 4);
    }
  }
  if (!ohit.empty()) add("OHIT", items::save::kOhitVersion, true, std::move(ohit));

  std::map<Uuid, rows::Entry> characters;
  for (auto& [seat, r] : seats) {
    rows::Entry e;
    for (uint32_t slot = 0; slot < kEquipWords; ++slot)
      if (const Uuid* u = Find(record, Kind::Item, Get32(&r[4 * slot]))) {
        e.equips.push_back({uint8_t(slot), *u});
        Put32(&r[4 * slot], 0);
      } else if (items::IsExt(Get32(&r[4 * slot]))) {
        Put32(&r[4 * slot], 0);  // (an extension id: its number meant something to one start only)
      }
    for (const auto& [key, u] : record)
      if (key.first == Kind::Item)
        if (const uint32_t p = points(seat, key.second)) e.mastery.push_back({u, p});
    e.rows = std::move(r);
    const Uuid* who = Find(record, Kind::Character, seat);
    characters.emplace(who ? *who : rows::SeatUuid(seat), std::move(e));
  }
  if (!characters.empty()) add("OHCR", rows::kChunkVersion, false, rows::Encode(characters));
  add("OHRN", 1, false, {});
  return OldSave::kNumbered;
}

bool HoldsMods(const uint8_t* stock) {
  savefile::Beside beside;
  beside.numbers_held = true;  // (with a record that can't be read only a save with nothing of mods is a plain one)
  savefile::Area area;
  std::string why;
  return Convert(stock, beside, &area, &why) != savefile::OldSave::kPlain;
}

namespace {
const bool g_registered = [] {
  savefile::SetOldSaveReader(&Convert);
  return true;
}();
}  // namespace

}  // namespace hod::saverecord
