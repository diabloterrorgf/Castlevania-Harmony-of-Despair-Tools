// OpenHoD online: characters and items synced by UUID (HoD Tools docs/research/OPENHOD_UUID_CONTENT.md §5.2-§5.3;
// rows T-recomp-fork-uuid-char-online, T-recomp-fork-uuid-item-online). The user (2026-12-13): "Same for passing
// playable character data across online, make sure it does it by UUID instead of character slot." and "And any
// subweapons, spells, glyphs, etc."
//
// The rule is chsync's (chapters): each PC keeps its own numbers; what crosses the wire stays a number in the
// SENDER's numbering; each PC tells the others which UUID each of its non-official numbers is; the receiving PC's net
// layer turns the sender's number into its own before the game reads it. A number this PC has no content for is never
// taken for another one: the message is dropped with a notice, or the slot gets the game's own empty value.
//
// Official content (the base game's characters 1-11 and 16, its items) has one number on every PC
// (hod::ids::OfficialUuid), so a table carries only the non-official numbers: a number missing from the sender's
// table is official when it is an official number, else the sender has no UUID for it.
//
// Where a character or an item number crosses the wire (static reading of the TU2 exe, 2026-12-13; the full tables
// are in OPENHOD_UUID_CONTENT.md §5.2/§5.3):
//   characters (the id byte, never a table position):
//     - type 5 sub-op 0 (member record), sub-op 1 (seated guest's record), sub-op 4 (join request): u8 at offset 2, and
//       the whole number as a u32 in the fork's tail (hod/net/char_tail.h: a mod character's is 0x120 or more);
//     - type 5 sub-op 2 (character pick): u32 big-endian at offset 2.
//   items:
//     - type 2 (loadout, the fork's form since T-recomp-fork-moveslots-net, hod/net/loadout_wire.h): count x {u32 slot,
//       u32 item id} after each part's head, the 15 stock slots and the layout's extra slots;
//     - type 14 gimmick event code 10 (a chest's item, for the name popup on the other PCs): u32 at offset 16.
//     - inside the type 0/1 player records (PASH cast kind + index, PAMA guardian soul): not in the message (type 1
//       is compressed); the record parser's port (hod/net/ports_player.cpp) asks MapRecordItem through
//       hod/net/records_ids.h's mapper, which idsync_game.cpp sets while armed (T-recomp-fork-uuid-item-online-records).
//
// No SDK or game headers: unit-tested natively (src/online/tests/test_idsync.cpp).
#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <functional>
#include <map>
#include <mutex>
#include <string>
#include <utility>
#include <vector>

#include "label.h"

namespace online::game::idsync {

using Uuid = std::array<uint8_t, 16>;

constexpr uint8_t kKind = 6;           // the side channel kind of an id table (reliable lane: ordered per member)
constexpr uint8_t kTableVersion = 3;   // 2: each entry has a name (online protocol 24); 3: a character's stand-in and mod (26)
constexpr size_t kMaxPerPart = 1000;   // entries per side message; a longer table goes as several parts
constexpr size_t kMaxPartBytes = 32 * 1024;  // the same in bytes
constexpr size_t kMaxEntries = 200000;  // entries of one sender's table kept here (far past what can be installed)

// The content kinds this module maps (hod::ids::Kind's numbers: Item 1, Character 3).
enum class Content : uint8_t { kItem = 1, kCharacter = 3 };

struct Entry {
  uint32_t number = 0;
  Uuid uuid{};
  std::string name;  // what it is called there, for who hasn't got it (label.h; empty: not known)
  // characters only, for who hasn't got it (hod/chars/notinstalled.h):
  uint8_t template_id = 0;  // the game's character its mod's template is made from (0: none); told, and not asked since
                            // every one is shown as Axe Armor
  std::string mod;          // its mod's title (label.h; empty: not known)
};

// Wire: u8 kTableVersion, u8 content, u8 flags (bit 0: the first part: replaces what came before; bit 1: the last
// part: the table is whole), u8 0, u16 count (big-endian), then count x {u32 number (big-endian), 16 bytes UUID, u8
// length, the name in UTF-8, characters also: u8 template_id, u8 length, the mod's title}, numbers ascending.
std::vector<std::vector<uint8_t>> EncodeTable(Content c, const std::vector<Entry>& entries);
struct Part {
  Content content = Content::kItem;
  bool first = false;
  bool last = false;
  std::vector<Entry> entries;
};
// False for another version, an unknown content, or a malformed part (wrong size, numbers not ascending).
bool DecodePart(const uint8_t* data, size_t size, Part* out);

enum class How : uint8_t {
  kSame,      // the same number here: nothing to change
  kChanged,   // another number here
  kMissing,   // the sender's content is not installed here (or: the sender has no UUID for it and ours has one, another
              // thing, or our game has nothing with that number)
  kNoTable,   // no table from this sender (yet)
  kNoUuid,    // neither side has a UUID for the number: kept as it is
};
const char* HowName(How h);

struct Mapped {
  How how = How::kNoTable;
  uint32_t local = 0;  // our number (kSame, kChanged, kNoUuid)
  Uuid uuid{};         // the content (kSame, kChanged, kMissing; zero when the sender has no UUID for it)
};

// This PC's side, per content kind:
struct Local {
  // UUID -> our number, with no side effects (false: not here). For characters: hod::chars::Roster::Lookup, the run id
  // of an installed one (idsync_chars.h).
  std::function<bool(const Uuid&, uint32_t*)> number_of;
  // Our number -> its UUID (false: none).
  std::function<bool(uint32_t, Uuid*)> uuid_of;
  // The official UUID of a number (false: not an official number of this kind).
  std::function<bool(uint32_t, Uuid*)> official_uuid_of;
  // An official number that not every PC has the content of (a DLC character): whether another PC has it only its table says.
  // Empty: every PC has them all.
  std::function<bool(uint32_t)> not_everywhere;
  // A number neither side has a UUID for: our game holds something with it, so it may be kept as it is (kNoUuid); false:
  // it is missing here. The number came from the network: without this any value would reach the game. Empty: always
  // (items: kept as they came).
  std::function<bool(uint32_t)> holds;
};

// The sender's number -> ours. `their_table` holds the sender's non-official numbers (nullptr: no table yet).
Mapped MapNumber(const std::vector<Entry>* their_table, uint32_t theirs, const Local& local);

struct Field;

// The other members' tables, by (virtual address, content). Any thread.
class Tables {
 public:
  // A first part replaces, a later part appends (one after the table's last part, or past kMaxEntries: ignored).
  void Apply(uint32_t vaddr, const Part& part);
  void Forget(uint32_t vaddr);
  void Clear();
  bool Has(uint32_t vaddr, Content c) const;
  // Its last part came: the table is whole (a member is judged on its whole table only, never on a first part).
  bool Complete(uint32_t vaddr, Content c) const;
  // `vaddr` has this content (it is in its table, or official and on every PC).
  bool Contains(uint32_t vaddr, Content c, const Uuid& u, const Local& local) const;
  Mapped ToLocal(uint32_t vaddr, Content c, uint32_t theirs, const Local& local) const;
  // What `vaddr` says of it (its table's entry; one with nothing but the UUID: not known).
  Entry Find(uint32_t vaddr, Content c, const Uuid& u) const;
  // What `vaddr` calls it (empty: not known).
  std::string NameFor(uint32_t vaddr, Content c, const Uuid& u) const { return Find(vaddr, c, u).name; }
  // A number field of a message from `vaddr`, rewritten to ours in place (kChanged). A sender with no table of the kind
  // has only its official numbers; a number of ours the field can't hold is kMissing too (*too_wide), the field as it
  // was. Never kNoTable.
  Mapped MapField(uint32_t vaddr, const Field& f, uint8_t* data, const Local& local, bool* too_wide = nullptr) const;

 private:
  mutable std::mutex mu_;
  std::map<std::pair<uint32_t, uint8_t>, std::vector<Entry>> by_;
  std::map<std::pair<uint32_t, uint8_t>, bool> complete_;
};

// The number fields of a received game message.
struct Field {
  Content content;
  int offset;      // bytes into the payload
  uint8_t width;   // 1: u8, 2: big-endian u16, 4: big-endian u32
  int slot = -1;   // type 2: the loadout slot (0-14 stock, 15+ the layout's extra slots), else -1
};
// Type 5 sub-ops 0/1/4 with the fork's character tail (hod/net/char_tail.h): the tail's u32, not the u8 at +2 (the
// receiver writes the byte from the mapped tail: idsync_game.cpp).
std::vector<Field> Fields(uint32_t type, const uint8_t* data, uint32_t len);
uint32_t ReadField(const uint8_t* data, const Field& f);
void WriteField(uint8_t* data, const Field& f, uint32_t value);
// The value a missing item gets in a loadout slot: the game's own fallback, Bare Knuckles (item 172) in the hands
// (slots 0-1), 0 (empty) elsewhere. Never another item.
constexpr uint32_t kBareKnuckles = 172;
uint32_t EmptyLoadoutValue(int slot);
// A field's value this PC can't hold in the field's width (a character number past 255 in a u8 field).
bool Fits(const Field& f, uint32_t value);

// An item inside a player record (PASH cast entry, PAMA guardian soul; row T-recomp-fork-uuid-item-online-records,
// hod/net/records_ids.h), named by its kind (hod::items type 3-15) and its index within the kind in the SENDER's
// numbering. `type_table` is the game's 17 type bases (hod::items::kTypeTable; the same image on every PC, so the
// sender's (type, index) and its item id are one thing), `to_local` maps the sender's item id to ours (MapNumber /
// Tables::ToLocal), `limit` is the highest index the record's field holds.
enum class RecordHow : uint8_t {
  kKeep,     // the same item here, no UUID on either side, or not an item id at all: the index stays
  kMapped,   // `index` is ours
  kMissing,  // not installed here (or ours is of another kind, or past `limit`): never another item
};
struct RecordItem {
  RecordHow how = RecordHow::kKeep;
  uint32_t index = 0;  // our index (kMapped), else the sender's
  Mapped mapped;       // the id mapping it came from (kMissing: its UUID for the notice)
  uint32_t their_id = 0;
  bool too_wide = false;  // kMissing because ours didn't fit (another kind or past `limit`)
};
RecordItem MapRecordItem(const uint32_t type_table[17], uint32_t type, uint32_t index, uint32_t limit,
                         const std::function<Mapped(uint32_t their_id)>& to_local);

}  // namespace online::game::idsync
