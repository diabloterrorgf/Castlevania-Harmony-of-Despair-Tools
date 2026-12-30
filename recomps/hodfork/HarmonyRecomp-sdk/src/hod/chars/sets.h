// OpenHoD: skill sets, pages of the four skill slots a character switches with the "Next skill set" chord (HoD Map
// Editor docs/research/OPENHOD_MOVE_SLOTS.md §4.3a; row T-recomp-fork-moveslots-layout).
//
// Swap on switch: the stock skill slots 8-11 (the save words and the Loadout object) always hold the ACTIVE set, so
// the game's skill input sub_82450C88, its menus, the loadout message and the stats read them unchanged. The other sets
// live here, keyed by character UUID (they follow a custom character across working ids), and a switch moves items
// through the game's own equip functions (sets_game.cpp: clear sub_8245A7D0, check sub_8245A000, set sub_8245A400).
//
//   - Set counts come from hodmods\items.json "layouts" ({"character": uuid, "sets": 1 and up}, the Mod Loader's merge of
//     the mods' "character_layout"); every character without an entry, the official ones included, has 1. With 1 set
//     the switch is ignored and nothing is saved: play is stock.
//   - The copy rule: inactive sets don't count toward sub_82224F48's copies. One owned glyph may sit in several sets;
//     only the active set is live (coordinator 39, 2026-12-14; the user may revisit).
//   - An item is kept by id (this run) and by UUID (the save). An item whose UUID does not resolve this run (its mod is
//     off) is never lost: switched in, its slot stays empty and the item is remembered as the active set's dormant
//     item of that slot; switched out with the slot still empty, it goes back to the stored set.
//   - Fewer sets later (a mod off): nothing moves; the stored sets stay and are saved; a switch from a set at or past
//     the count goes to set 0.
//
// The save: chunk OHSK of the OHSV area (sets_save.cpp), required (without it the stock words could not be told
// apart from set 0, and the stored sets would be lost):
//   u16 count, then per character: uuid[16], u8 active, u8 stored, u8 dormant mask (bit j), u8 0,
//     stored x {u8 set, pad[3], item uuid[16] x 4 (nil: empty)}, popcount(mask) x item uuid[16] (slot order).
// That is version 1, still written while every set's number is below 16. Version 2 has the numbers as u16 (big-endian):
//   u16 count, then per character: uuid[16], u16 active, u16 stored, u8 dormant mask, u8 0 x3,
//     stored x {u16 set, pad[2], item uuid[16] x 4}, popcount(mask) x item uuid[16].
// Written only when some character has active != 0, a stored set or a dormant item.
//
// The chord (FilterPad, called from src/controller_remap.cpp's pass filter, the SDK's SetPadPassFilter, after the remap
// and the API's input layer): while the local player's character has 2+ sets and holds the skill button (published
// each frame end by sets_game.cpp), a NEW press of the button bound to controls::Action::kNextSkillSet counts one
// switch and is masked from the game; the mask is latched until that button is physically released, so letting go of
// the skill button first never shows the game a late press (a jump on A). A button held before the skill button was
// pressed is not a chord (a held jump is not cut). The SDK calls the filter up to three times per read (the state, the
// presses since the last read, the analog extremes with buttons 0): only the state call moves the held/released
// state; a presses call counts a tap made between two reads (or a press the state sample missed: latched, so the next
// state call does not count it again); the extremes call masks while latched and on the read whose state call ended
// the latch (its extremes still hold the pull), and counts a bound trigger pulled and let go between two reads (up at
// both state calls; presses never carry triggers). Each device the SDK reads
// keeps its own state: the pads, the idle pad and the keyboard pad (its key binds already applied: a key bound to A
// reads as A).
//
// No SDK headers: unit-tested natively (src/hod/tests/test_skill_sets.cpp).
#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <functional>
#include <map>
#include <string>
#include <vector>

#include "../ids/uuid.h"

namespace hod::chars::sets {

using ids::Uuid;

// A set's number is a u16 in the save and in the loadout message: no other bound on a layout's sets.
inline constexpr uint32_t kMaxSets = 0xFFFF;
inline constexpr uint32_t kSlots = 4;       // skill slots 8-11
inline constexpr uint32_t kFirstSlot = 8;
inline constexpr uint16_t kChunkVersion = 2;  // (the newest layout of the chunk: ChunkVersion)
inline constexpr uint32_t kV1Sets = 16;        // what a build before version 2 reads

struct Item {
  uint32_t id = 0;  // this run's item id (0: not resolved this run, or empty)
  Uuid uuid;        // nil: empty, or an item with no UUID (kept this run only)
  bool Empty() const { return id == 0 && uuid.IsNil(); }
};
using Set4 = std::array<Item, kSlots>;

// ---- set counts (items.json "layouts") ----

// Parses items.json's text for "layouts": {"character": uuid, "sets": 1-65535} entries (another key is left to its own
// reader: "groups" to groups.h, "pages" to items/wcat.h). A bad entry (no valid UUID, sets not an
// integer in that range) is left out with a line in *log; a character named twice keeps the highest. A file that is not valid
// JSON, or not version 1, gives no entries (the item declarations' own parse logs that).
std::map<Uuid, uint16_t> ParseLayouts(std::string_view text, std::vector<std::string>* log);
// The counts this start uses (once at launch). Count: 1 for a character with no entry.
void SetCounts(std::map<Uuid, uint16_t> counts);
uint16_t Count(const Uuid& ch);
bool AnyLayouts();

// What a launch of the title has to do (the SDK's Restart launches again in this process, with the packages read anew):
// the stage's hooks once a process, the frame end's at the first launch where a character has 2+ sets.
struct LaunchArm {
  struct Step {
    bool stage, frame;
  };
  bool stage_on = false, frame_on = false;
  Step Launch(bool any) {
    const Step s{!stage_on, any && !frame_on};
    stage_on = true;
    frame_on = frame_on || any;
    return s;
  }
};

// ---- the store (game thread; a mutex for the API's and the save's readers) ----

// item id <-> UUID (ids::UuidOf / IndexOf for items, official ones included). Unset: ids only, nothing resolves.
using ItemUuidFn = bool (*)(uint32_t id, Uuid* out);
using ItemIdFn = bool (*)(const Uuid& u, uint32_t* id);
void SetResolvers(ItemUuidFn item_uuid, ItemIdFn item_id);

// The game's calls a switch makes, on one Loadout object (sets_game.cpp binds them; the test fakes them).
struct Guest {
  std::function<uint32_t(uint32_t slot)> word;               // the Loadout's item word of a slot
  std::function<void(uint32_t slot)> clear;                  // sub_8245A7D0(loadout, slot)
  std::function<bool(uint32_t id, uint32_t slot)> check;     // sub_8245A000(character, id, slot)
  std::function<bool(uint32_t id, uint32_t slot)> set;       // sub_8245A400(loadout, id, slot)
  // The item the save's rows keep for the slot because its mod is off (rows.h TakePending; nil: none). May be null.
  std::function<Uuid(uint32_t slot)> pending;
  // The other way (offitems.h): the item, whose mod is off, is kept for the emptied slot, so a load with its mod on equips
  // it. False (or null): not possible, it becomes the dormant item here.
  std::function<bool(uint32_t slot, const Uuid& item)> keep;
  // Whether a table in the game has the item's row (offitems.h HasRow). An item without one can't be equipped however its
  // number resolves (a start without the Mod Loader): kept as one whose mod is off. May be null: every item has.
  std::function<bool(uint32_t id)> row;
};

struct SwitchResult {
  bool switched = false;
  uint16_t from = 0, to = 0;
  unsigned placed = 0;    // items equipped from the new set
  unsigned dropped = 0;   // items the check refused (logged)
  unsigned dormant = 0;   // items whose UUID does not resolve this run (kept)
};
// The target of `steps` presses from set `active` with `count` sets: (active + steps) mod count; from a set at or past
// the count the first step goes to set 0.
uint16_t Target(uint16_t active, uint32_t steps, uint16_t count);

// The equipment menu (OPENHOD_MOVE_SLOTS.md §4.4a (a); sets_game.cpp): on the skill rows (4-7: slots 8-11), left / right
// switch the active set. MenuRow: a row the selector works on. MenuStep: the set `dir` (-1 left, +1 right) leads to,
// wrapping (from a set at or past the count: the last set or set 0). MenuTitle: the skill rows' title with the active
// set, "<base> < k/n >" ("?" for a set past the count); the base alone for 1 set.
bool MenuRow(uint32_t row);
uint16_t MenuStep(uint16_t active, uint16_t count, int dir);
std::string MenuTitle(const std::string& base, uint16_t active, uint16_t count);
// Switches character `ch` (whose Loadout the guest calls act on) to set `to`: the current skill words become the
// stored set `active`, the four slots are cleared (all first: no state holds one item twice), then the stored set `to`
// is equipped slot by slot through the check and the set. Nothing happens for to == active or to >= kMaxSets.
SwitchResult Switch(const Uuid& ch, uint16_t to, const Guest& g);

uint16_t Active(const Uuid& ch);
// Set k's items as ids (k == active: `live`, the stock words the caller read; another: the stored set, or empty).
struct View {
  uint16_t sets = 1, active = 0;
  std::vector<std::array<uint32_t, kSlots>> items;  // per set 0..max(sets, stored+1)-1
};
View ViewOf(const Uuid& ch, const std::array<uint32_t, kSlots>& live);
// What the loadout message (net/ports_loadout.h; sets_game.cpp ReadExtra) carries for a character: its active set's
// number, only when it has 2+ sets or stored sets (send false: nothing, the message says set 0). Its skills 8-11 go as
// the stock slots. The stored sets do not go: nothing on another PC reads them, and at 126 items a message part a
// loadout of about 940 filled sets was 31 parts, about 0.5 s in which that player's other messages waited behind them
// (T-recomp-fork-loadout-parts-pace). A reader added on the other PC sends them paced, one part a frame.
struct Wire {
  bool send = false;
  uint16_t active = 0;
};
Wire ForWire(const View& v);
// Every character with sets state (the API's save read, tests).
std::vector<Uuid> Characters();

// ---- the save (OHSK) ----
// Every load and the game's reset: the store empties (the counts stay).
void Clear();
bool NeedsChunk();
// The version the store needs: 1 while every set's number is below kV1Sets (an older build reads that save), else 2.
// Encode writes that one.
uint16_t ChunkVersion();
std::vector<uint8_t> Encode(uint16_t* version = nullptr);  // (version: the layout written)
// False for a malformed chunk (nothing read past the fault; what was read stays). Items resolve through the resolvers.
bool Decode(const uint8_t* p, size_t n, uint16_t version);

// ---- the chord ----
// Published each frame end: whether the local player's character has 2+ sets and holds the skill button.
void SetSkillHeld(bool held);
bool SkillHeld();
// The pad filter's core on one user's pad (game buttons after the remap, XINPUT bits; triggers 0-255): `bind` is the
// bound physical button 0-8 (controls.h) or 0xFF. Returns true when a press was counted (a switch is pending).
// `device`: the SDK's key of the device read (PadFilterCall::device). `pass`: which call of the SDK's read this is.
enum class Pass : uint8_t { kState = 0, kPresses = 1, kExtremes = 2 };
bool FilterPad(uint32_t user, uint64_t device, Pass pass, uint16_t* buttons, uint8_t* lt, uint8_t* rt, uint8_t bind);
// (the state call of user `user`'s device `user`: tests)
inline bool FilterPad(uint32_t user, uint16_t* buttons, uint8_t* lt, uint8_t* rt, uint8_t bind) {
  return FilterPad(user, user, Pass::kState, buttons, lt, rt, bind);
}
// The presses counted since the last take (TakePending zeroes them). ClearChord: the stage's start and end, a
// character change: pending presses go, and the latches of buttons read up (a latch stays until its button is read up).
uint32_t TakePending();
uint32_t Pending();
void ClearChord();

}  // namespace hod::chars::sets
