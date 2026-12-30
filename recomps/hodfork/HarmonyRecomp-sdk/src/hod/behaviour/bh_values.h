// OpenHoD only: script values, the item and character values of an `api 2` behaviour mod (row
// T-recomp-fork-mod-script-values; HoD Tools docs/research/OPENHOD_SCRIPT_VALUES_PLAN.md section 2). Not part of the
// vendored proxy copy (sync_behaviour.py never writes it).
//
// An OpenHoD mod names everything by UUID or name, never by a number of this start. What its scripts hold is a value: a
// handle (bh_handles.h) whose kind is K_ITEM or K_CHARACTER and which has no slot in the handle table:
//
//   value       index   generation                      WebAssembly i32
//   item        1       its item id this start          0x40000000 | id
//   character   1       its place in the list below     0x60000000 | place
//
// An item id is stock (1-8330) or an extension id (items.h: below 0x1100000), so it fits in the 25 bits WebAssembly has.
// A character is not its run id, which it can lack now and get later: it is its place in a list that only grows. Places
// 1-16 are the numbers the game itself has (12-15: the old index's seat lines); 17 up are UUIDs, added when first named
// and only when an installed package or a loaded mod declares them, so the list is as long as the install needs.
//
// Here: the list, kinds\game_names.txt ("game:<kind>/<name>" -> UUID) and the one table of an item type's other numbers.
// The calls themselves are the engine's (bh_values_api.h). Plain C++ on the engine's numbers: src/hod/tests/
// test_values.cpp runs it natively. bh_host.cpp sets the resolvers at boot.
#pragma once
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>

#include <cstddef>
#include <cstdint>
#include <cstring>
#include <string>
#include <string_view>
#include <unordered_map>
#include <utility>
#include <vector>

#include "../items/items.h"
#include "bh_charuuid.h"
#include "bh_itemext.h"

namespace bhfork {

// ---- the resolvers (bh_host.cpp: the identity registry, the roster, the game's text; a test: its fakes) ----
// A UUID is its text: 36 characters, lower case.
inline bool (*g_item_of_uuid)(const char* uuid, uint32_t* id) = nullptr;      // false: not installed this start
inline bool (*g_uuid_of_item)(uint32_t id, char out[37]) = nullptr;           // false: it has none
inline bool (*g_item_official)(uint32_t id) = nullptr;
// A character's UUID: an official number 1-16, or a run id. false: it has none.
inline bool (*g_uuid_of_char)(int id, char out[37]) = nullptr;
// The official number (1-16) a UUID is, 0: not an official character's.
inline int (*g_char_official)(const char* uuid) = nullptr;
// Whether an installed package declares this character (with or without a run id now).
inline bool (*g_char_installed)(const char* uuid) = nullptr;
// The running stage's UUID (its chapter's). false: no stage runs, or its chapter has none. base: the game's memory.
inline bool (*g_stage_uuid)(uint8_t* base, char out[37]) = nullptr;
// The category and id to ask the game for a shot module by: the module of guest path `module` (its id is a key of this
// start, above 0xFFFF: items/items_shots.h KeyFor), or ("") the one built for clone slot `slot` (the module's own id).
// false: no such module in its list now.
inline bool (*g_shot_of)(uint8_t* base, uint32_t slot, const char* module, uint32_t* category, uint32_t* id) = nullptr;
// The thing's name in the game's language, UTF-8. false: none can be read now (no game call is possible, or no text).
inline bool (*g_item_name)(uint32_t id, char* out, size_t cap) = nullptr;
inline bool (*g_char_name)(int id, char* out, size_t cap) = nullptr;

// ---- WebAssembly tags ----
static const uint32_t kWasmItemTag = 0x40000000u, kWasmCharTag = 0x60000000u, kWasmTagMask = 0xFF000000u,
                      kWasmValueMask = 0x00FFFFFFu;
// A mod's own shot (the import `shot`). A slot line's: its category (0-11) and id (16 bits), what the game's shot list names
// it by. A module line's: its declaration's place among all enemy and shot lines (24 bits), as its id takes 32; the places
// stay as they are while the game runs, also through a reload.
static const uint32_t kWasmShotTag = 0x50000000u, kWasmOwnShotTag = 0x51000000u;
inline int32_t wasm_of_shot(uint32_t category, uint32_t id) { return (int32_t)(kWasmShotTag | category << 16 | id); }
inline int32_t wasm_of_own_shot(uint32_t decl) { return decl <= kWasmValueMask ? (int32_t)(kWasmOwnShotTag | decl) : 0; }   // (0: no value)
inline bool wasm_is_own_shot(int32_t v) { return ((uint32_t)v & kWasmTagMask) == kWasmOwnShotTag; }
inline uint32_t wasm_own_shot_decl(int32_t v) { return (uint32_t)v & kWasmValueMask; }
inline bool wasm_is_shot(int32_t v) {
  return wasm_is_own_shot(v) || (((uint32_t)v & 0xFFF00000u) == kWasmShotTag && ((uint32_t)v >> 16 & 0xF) <= 11);
}
inline bool wasm_is_item(int32_t v) {   // (an id takes 25 bits: 0x1100000 is the end of the extension ids)
  const uint32_t u = (uint32_t)v;
  return (u & 0xFE000000u) == kWasmItemTag && (u & 0x01FFFFFFu) != 0;
}
inline uint32_t wasm_item_id(int32_t v) { return (uint32_t)v & 0x01FFFFFFu; }
inline int32_t wasm_of_item(uint32_t id) { return (int32_t)(kWasmItemTag | id); }
inline bool wasm_is_char(int32_t v) {
  const uint32_t u = (uint32_t)v;
  return (u & kWasmTagMask) == kWasmCharTag && (u & kWasmValueMask) != 0;
}
inline int wasm_char_place(int32_t v) { return (int)((uint32_t)v & kWasmValueMask); }
inline int32_t wasm_of_char(int place) { return (int32_t)(kWasmCharTag | (uint32_t)place); }
static_assert(::hod::items::kExtBase + ((::hod::items::kExtLastType + 1) << ::hod::items::kExtShift) <= 0x01FFFFFFu,
              "an item id fits wasm_is_item's 25 bits");

// ---- items ----
// An item the calls can use: its id this start, its type (1-15) and its index within the type.
struct ItemArg {
  uint32_t id = 0;
  int type = 0;
  int64_t index = 0;
};
// false: the id is no item's, or the game's type table can't be read now.
inline bool item_arg_of(uint32_t id, ItemArg* out) {
  uint32_t t[17];
  if (!id || !g_item_table || !g_item_table(t)) return false;
  ItemArg a;
  a.id = id;
  if (::hod::items::IsExt(id)) {
    a.type = (int)::hod::items::ExtType(id);
    a.index = (int64_t)(t[a.type + 1] - t[a.type]) + ::hod::items::ExtOffset(id);   // (IdOf's inverse)
  } else {
    for (a.type = 1; a.type < 15 && id >= t[a.type + 1]; a.type++) {}
    if (id < t[a.type] || id >= t[a.type + 1]) return false;
    a.index = id - t[a.type];
  }
  uint32_t back = 0;   // (the game's own rule has the last word)
  if (!::hod::items::IdOf(t, (uint32_t)a.type, (uint32_t)a.index, &back) || back != id) return false;
  *out = a;
  return true;
}
// The item of a type and index. false: no such id, or the type table can't be read now.
inline bool item_of_index(int type, int64_t index, uint32_t* id) {
  uint32_t t[17];
  return type >= 1 && type <= 15 && index >= 0 && index <= 0xFFFFFFFFll && g_item_table && g_item_table(t) &&
         ::hod::items::IdOf(t, (uint32_t)type, (uint32_t)index, id) && *id;
}

// One thing, three lists of kinds: an item type (1-15: item_use, pickup), the cast kind (1-11: cast, claim_skill,
// mastery) and the game's own category (0-11: the shots, the launcher, the mastery call). 0 / -1: it has none.
struct KindRow {
  int8_t type, cast, game;
};
inline constexpr KindRow kKindRows[] = {{3, 1, 10}, {5, 2, 1}, {6, 3, 0}, {7, 4, 2},  {8, 5, 8},
                                        {9, 6, 3},  {10, 7, 6}, {11, 8, 7}, {12, 10, 5}};
inline int cast_kind_of_type(int type) {
  for (const KindRow& r : kKindRows)
    if (r.type == type) return r.cast;
  return 0;
}
inline int game_kind_of_type(int type) {
  for (const KindRow& r : kKindRows)
    if (r.type == type) return r.game;
  return -1;
}
inline int type_of_cast_kind(int cast) {   // (0: cast kinds 9, weapon skill, and 11, union, are no items)
  for (const KindRow& r : kKindRows)
    if (r.cast == cast) return r.type;
  return 0;
}

// ---- the character list ----
static const int kOfficialChars = 16;
struct CharList {
  SRWLOCK lk = SRWLOCK_INIT;
  std::vector<std::string> uuids;                  // place kOfficialChars + 1 + i
  std::unordered_map<std::string, int> place_of;   // UUID -> place
};
inline CharList& char_list() {
  static CharList* l = new CharList;   // (never freed: a late thread may still ask)
  return *l;
}
// The place of a UUID (lower case), added when it is new. 0: the list is full (24 bits), or no memory.
inline int char_place_of_uuid(const char* uuid) {
  if (const int n = g_char_official ? g_char_official(uuid) : 0) return n;
  CharList& l = char_list();
  int place = 0;
  AcquireSRWLockExclusive(&l.lk);
  try {
    if (auto it = l.place_of.find(uuid); it != l.place_of.end()) {
      place = it->second;
    } else if (l.uuids.size() < kWasmValueMask - kOfficialChars) {
      l.uuids.emplace_back(uuid);
      try {
        place = kOfficialChars + (int)l.uuids.size();
        l.place_of.emplace(l.uuids.back(), place);
      } catch (...) {
        l.uuids.pop_back();
        place = 0;
      }
    }
  } catch (...) {
  }
  ReleaseSRWLockExclusive(&l.lk);
  return place;
}
// The place of a number the game gives a character: 1-16, or a run id. 0: no character's number.
inline int char_place_of_id(int64_t id) {
  if (id >= 1 && id <= kOfficialChars) return (int)id;
  char u[37];
  return id > kOfficialChars && id < kRunEnd && g_uuid_of_char && g_uuid_of_char((int)id, u) ? char_place_of_uuid(u) : 0;
}
// A place's UUID. false: no such place, or a seat line's number, which has none.
inline bool char_uuid_of_place(int place, char out[37]) {
  if (place >= 1 && place <= kOfficialChars) return g_uuid_of_char && g_uuid_of_char(place, out);
  CharList& l = char_list();
  bool ok = false;
  AcquireSRWLockShared(&l.lk);
  if (place > kOfficialChars && (size_t)(place - kOfficialChars) <= l.uuids.size())
    memcpy(out, l.uuids[place - kOfficialChars - 1].c_str(), 37), ok = true;
  ReleaseSRWLockShared(&l.lk);
  return ok;
}
inline bool char_place_ok(int place) {
  if (place >= 1 && place <= kOfficialChars) return true;
  char u[37];
  return char_uuid_of_place(place, u);
}
// The number the game knows it by now: 1-16 or its run id. 0: it isn't there now.
inline int char_id_of_place(int place) {
  if (place >= 1 && place <= kOfficialChars) return place;
  char u[37];
  if (!char_uuid_of_place(place, u) || !g_run_of_uuid) return 0;
  const int run = g_run_of_uuid(u);
  return run > 0 ? run : 0;
}

// ---- whose an event handler is (bh_values_events.h) ----
// The characters a handler hears, as places in the list. One copy of each set for the whole run, never freed: a hook reads
// a busy mod's handler without its lock, also while the mod reloads.
struct Owners {
  bool written = false;      // the script's own {character = ...}: never an event without that character's player
  std::vector<int> places;   // ascending
};
inline bool owners_have(const Owners& o, int place) {
  for (const int p : o.places)
    if (p == place) return true;
  return false;
}
// o (null: nobody's) and one character more. null: no memory.
inline const Owners* owners_with(const Owners* o, int place, bool written) {
  static SRWLOCK lk = SRWLOCK_INIT;
  static std::vector<const Owners*>* all = new std::vector<const Owners*>;
  const Owners* out = nullptr;
  AcquireSRWLockExclusive(&lk);
  try {
    Owners w;
    if (o) w.places = o->places;
    w.written = written;
    size_t at = 0;
    while (at < w.places.size() && w.places[at] < place) at++;
    if (at == w.places.size() || w.places[at] != place) w.places.insert(w.places.begin() + (std::ptrdiff_t)at, place);
    for (const Owners* x : *all)
      if (x->written == w.written && x->places == w.places) out = x;
    if (!out) {
      all->reserve(all->size() + 1);
      out = new Owners(std::move(w));
      all->push_back(out);
    }
  } catch (...) {
    out = nullptr;
  }
  ReleaseSRWLockExclusive(&lk);
  return out;
}

// ---- kinds\game_names.txt (tools/hodlib/gamenames.py fork_text) ----
// "gamenames 1", then one line per thing of the game, "<kind>/<name> <uuid>", sorted by name as bytes. The text is kept
// as it is; a line's start is its entry. Written at each load of the mods, before any script runs; then only read.
struct GameNames {
  std::string text;
  std::vector<uint32_t> at;   // each line's start
};
inline GameNames& game_names() {
  static GameNames* n = new GameNames;
  return *n;
}
inline std::string_view game_name_at(const GameNames& n, size_t i) {
  const char* p = n.text.data() + n.at[i];
  return {p, (size_t)(strchr(p, ' ') - p)};
}
// false: not this file's form (why says the line); the list is then empty.
inline bool game_names_parse(const char* text, size_t len, std::string* why) {
  GameNames& n = game_names();
  n.text.assign(text, len);
  n.at.clear();
  size_t line = 0;
  bool ok = true;
  for (size_t p = 0; ok && p < n.text.size(); line++) {
    size_t e = n.text.find('\n', p), end = e == std::string::npos ? n.text.size() : e;
    const size_t next = e == std::string::npos ? end : e + 1;
    if (end > p && n.text[end - 1] == '\r') end--;
    const std::string_view v(n.text.data() + p, end - p);
    if (!line) {
      ok = v == "gamenames 1";
    } else if (!v.empty()) {
      const size_t sp = v.find(' ');
      char u[37];
      ok = sp != std::string_view::npos && sp > 0 && v.size() == sp + 37 && v.find('/') < sp &&
           uuid_text(v.data() + sp + 1, 36, u) && !memcmp(u, v.data() + sp + 1, 36);
      if (ok) {
        n.at.push_back((uint32_t)p);
        ok = n.at.size() < 2 || game_name_at(n, n.at.size() - 2) < v.substr(0, sp);
      }
    }
    if (!ok) *why = "line " + std::to_string(line + 1);
    p = next;
  }
  if (ok && !line) ok = false, *why = "it is empty";
  if (!ok) n.text.clear(), n.at.clear();
  return ok;
}
// "<kind>/<name>" (no "game:") -> its UUID. false: no such name.
inline bool game_name_uuid(std::string_view name, char out[37]) {
  const GameNames& n = game_names();
  size_t lo = 0, hi = n.at.size();
  while (lo < hi) {
    const size_t mid = (lo + hi) / 2;
    const std::string_view m = game_name_at(n, mid);
    if (m == name) return uuid_text(m.data() + m.size() + 1, 36, out);
    if (m < name) lo = mid + 1;
    else hi = mid;
  }
  return false;
}

}  // namespace bhfork
