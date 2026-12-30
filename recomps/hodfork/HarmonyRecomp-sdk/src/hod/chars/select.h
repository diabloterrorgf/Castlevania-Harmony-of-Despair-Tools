// OpenHoD: Character Select by UUID (HoD Tools docs/research/OPENHOD_UUID_CONTENT.md §4a.2-§4a.3, §4a.5, §4a.9, §4c.2;
// rows T-recomp-fork-uuid-char-select, T-recomp-fork-chars-unlimited-table). The user (2026-12-13): "unlimited" characters, "not have to worry about which order
// or slot they are in. All done via UUID."
//
// The game's select object (360 bytes, made by the page factory's case for sub_824115A8; init sub_82411668, update
// sub_82411980, tick sub_82412420, draws sub_824125F0 / sub_82412880, dtor sub_82411840) lists the character table's
// positions 0 .. GameData+60 - 1: a list row IS a table position, the per-row art sits in three 16-entry arrays in the
// object (+0x54 portrait texture handles, +0x94 the portrait's draw object, +0xE0 the character's model object) and
// every row's art is loaded at init. The table holds every installed character (chars.h), in run id order and with the
// hidden ones among them, any count. So the select's functions are copy-ports (src/hod/ports/char_select.cpp) that ask
// this module instead:
//   - the rows: the list built here (BuildList: official select characters in table order, then mod characters by
//     display name, the Mod Loader's characters.json order first), any count;
//   - a row's record: RowTable(obj) is the table object the ports index by row. With the list equal to the table's
//     positions (the stock case: no mod character) it is the game's table itself, so the ports do exactly what stock
//     does. Otherwise it is a "view" the port owns: a guest block (the system heap) laid out as the table (+4 begin, +8
//     end) with a copy of each row's 808-byte record, in the list's order (its +0 the character's run id);
//   - the per-row art: host vectors sized to the count (Tex / Face / Model); rows below 16 are mirrored into the
//     object's stock arrays, so the stock case leaves the same bytes;
//   - art for resident rows only: all rows when there are at most 16 (stock), else the visible window and a margin
//     (Resident), loaded and freed as the window moves (the port's Window, from sub_824132B0's port);
//   - the pick: every row's character is in the table already, so Pick (from the update's A and status-button
//     branches) only checks that; the commit writes the table position of the row's id (PositionOfRow).
//
// No SDK headers: unit-tested natively (src/hod/tests/test_char_select.cpp).
#pragma once

#include <cstdint>
#include <functional>
#include <mutex>
#include <set>
#include <string>
#include <string_view>
#include <utility>
#include <vector>

#include "../ids/uuid.h"
#include "chars.h"

namespace hod::chars::select {

using ids::Uuid;

// ---- the list ----

struct Candidate {
  Uuid uuid;              // nil: a table record with no UUID (a Mod Loader seat no declaration matched)
  uint32_t table_id = 0;  // its id in the table (an official id, a run id, a seat's 12-15)
  bool official = false;  // official, or a no-UUID record: the first group, in table order
  bool hidden = false;    // never listed (Axe Armor; a "hidden" declaration)
  std::string name;       // mod characters: the display name the list sorts by
};

// The list (indexes into `c`): characters named in `saved` first (in that order; unknown, hidden and repeated ones
// skipped), then the rest: the official group in its given (table) order, then mod characters by display name
// (case-insensitive; ties by UUID). Hidden ones never.
std::vector<size_t> Order(const std::vector<Candidate>& c, const std::vector<Uuid>& saved);

// <exe folder>\hodmods\characters.json: {"version": 1, "order": [uuid, ...]}. Absent or empty: no order. A bad file
// is refused whole (false, *why); a bad or repeated entry is skipped (noted in *why, still true).
bool ParseOrder(std::string_view text, std::vector<Uuid>* out, std::string* why);

// ---- menu art by UUID (§4a.3 "Menu art") ----

// 32 lower-case hex digits.
std::string Uuid32(const Uuid& u);
// Whether the character's package has data/menu/chara/<file>.
using ArtExists = std::function<bool(const Uuid& u, const std::string& file)>;
// A stock art path's tail "data/menu/<name><NN>.dds" (after any package prefix) -> the character's own picture, the
// first its package has of "data/menu/chara/c<TAG>_<name>.dds" (modules.h Tag: always fits a record's slot) and
// "data/menu/chara/<uuid32>/<name>.dds" (older packages). The whole path, prefix kept; empty when `path` has no such
// tail or the package has neither.
std::string OwnArtPath(std::string_view path, const Uuid& u, const ArtExists& exists);
// A record's path slot holds a length byte and 63 characters (CHARACTER_ROSTER_DESIGN.md §2a).
inline constexpr size_t kSlotChars = 63;

// ---- which rows have their art loaded ----

inline constexpr uint32_t kStockRows = 16;  // the object's arrays (and stock's art budget): all rows up to this count
inline constexpr uint32_t kVisible = 3;     // rows on screen (sub_824132B0)
inline constexpr uint32_t kMargin = 3;      // rows kept loaded on each side of the visible ones
struct Span {
  uint32_t lo = 0, hi = 0;  // [lo, hi)
  bool Has(uint32_t r) const { return r >= lo && r < hi; }
};
Span Resident(uint32_t count, uint32_t top);

// ---- the select object's offsets (TU2) ----
inline constexpr uint32_t kObjTex = 84, kObjFace = 148, kObjModel = 224;  // 16 u32 each
inline constexpr uint32_t kObjCursor = 312, kObjCount = 316, kObjTop = 320;
inline constexpr uint32_t kRecSlotOffset[6] = {5, 261, 325, 389, 453, 517};  // sub_8245CDD8's kinds 0-5
inline constexpr uint32_t kViewHeader = 32;  // +4 begin, +8 end, +0xC capacity end, +0x10 id mask (0)
inline constexpr uint32_t kPathBytes = 128;  // a row's own portrait path (a UUID path that a slot can't hold)

// ---- what the list is built from (the game side sets these; tests give fakes) ----
struct Sources {
  std::function<bool(uint32_t run, Uuid* out)> uuid_of_run;  // chars::Global().UuidOfRun
  std::function<bool(const Uuid& u)> hidden;                 // chars::Global().Hidden
  std::function<std::string(const Uuid& u)> name;  // the declaration's display name ("" : none)
  std::vector<Uuid> saved_order;                   // characters.json
  ArtExists art_exists;
  std::function<bool(const Uuid& u, uint32_t* run)> lookup;  // chars::Global().Lookup
  std::function<void(const std::string& text)> notice;  // a player notice (overlay)
  // The view's and paths' guest memory: the runtime's system heap, outside the title's own budget. The game's select heap
  // is sized for its own few objects, and the block grows with the characters (about 374 KB for 400).
  std::function<uint32_t(uint32_t bytes)> guest_alloc;  // 0: no memory
  std::function<void(uint32_t address)> guest_free;
};
void SetSources(Sources s);
const Sources& Src();
void SetLogSink(void (*fn)(const char*));
void Log(const char* text);

// ---- one select object's state ----
struct Row {
  Uuid uuid;              // nil: a no-UUID table record
  uint32_t table_id = 0;  // its id in the table (the table is built at the title only: the same while a select lives)
  bool official = false;
};
struct Session {
  uint32_t obj = 0;
  std::vector<Row> rows;
  bool identity = true;  // rows are the table's positions: RowTable is the game's table
  uint32_t block = 0;    // the guest block (view and paths), 0: none
  uint32_t view = 0;     // the view's table header (0: identity)
  uint32_t paths = 0;    // rows * kPathBytes of own portrait paths (0: none)
  std::vector<uint8_t> own_path;  // per row: paths has its portrait path
  std::vector<uint32_t> tex, face, model;
};

// The select's player notices (a refused pick): shown through Src().notice and kept as the last one, numbered, for the
// game API's menu.char_select (API 9; Game-sense checks a refusal by read, not by a screenshot).
struct LastNotice {
  uint32_t seq = 0;  // notices so far this run (0: none)
  std::string text;
};
void Notify(const std::string& text);
LastNotice Notice();
// The session of a select object (nullptr: none).
Session* Find(uint32_t obj);
// Whether a Character Select is open; *u: the character under its cursor (nil: a record with no UUID). Game thread.
bool Cursor(uint8_t* base, Uuid* u);
Session& Make(uint32_t obj);
void Drop(uint32_t obj);
void DropAll();  // a new launch (table_build.h), and tests: no guest memory is freed

// The list for the table as it is now (base: guest memory). `stock_count`: GameData+60. Fills s.rows and s.identity
// (no guest writes).
void BuildList(uint8_t* base, uint32_t stock_count, Session* s);
// No game heap for the view: the list is the table's own positions, up to its first hidden one (the official
// characters: run ids sort after Axe Armor). Returns the count.
uint32_t BuildTableList(uint8_t* base, uint32_t stock_count, Session* s);

// ---- what the copy-ports call (guest reads and writes only; no guest calls) ----
uint32_t RowTable(uint8_t* base, uint32_t obj);
// sub_8245CDD8 on RowTable (kind 4: the row's own UUID portrait path when it has one).
uint32_t ArtPath(uint8_t* base, uint32_t obj, uint32_t row, uint32_t kind);
// sub_8245C6E8 on the rows: the row whose character has this id (-1: none).
int32_t RowOfId(uint8_t* base, uint32_t obj, uint32_t id);
bool IsResident(uint8_t* base, uint32_t obj, uint32_t row);
uint32_t Tex(uint8_t* base, uint32_t obj, uint32_t row);
uint32_t Face(uint8_t* base, uint32_t obj, uint32_t row);
uint32_t Model(uint8_t* base, uint32_t obj, uint32_t row);
void SetTex(uint8_t* base, uint32_t obj, uint32_t row, uint32_t v);
void SetFace(uint8_t* base, uint32_t obj, uint32_t row, uint32_t v);
void SetModel(uint8_t* base, uint32_t obj, uint32_t row, uint32_t v);
// The row text's save words (sub_824132B0: `field` 0x2478 play time, 0x24B8 the counter): `stock_addr` is the stock
// read's address for the row's id; a run id's word is in its own row block (rowblocks.h RowEA).
uint32_t RowWord(uint8_t* base, uint32_t stock_addr, uint32_t field);
// The commit's table position (GameData+0xFC0) for the cursor's row.
uint32_t PositionOfRow(uint8_t* base, uint32_t obj, uint32_t row);
// The pick: the cursor row's character has its record in the table (false: refused, with a notice; never expected, the
// commit would write a wrong position otherwise).
bool Pick(uint8_t* base, uint32_t obj);
// The host's answer to the cursor row's pick (lobby +234, net/pick_answer.h): true when the host hasn't got the
// character (the page goes back to its list), with a notice each time.
bool Refused(uint8_t* base, uint32_t obj, uint32_t answer);

}  // namespace hod::chars::select
