// OpenHoD: replays by UUID (HoD Map Editor docs/research/OPENHOD_UUID_CONTENT.md §4b; row T-recomp-fork-uuid-replays).
// User 2026-12-14: "Change replays to use UUIDs as well".
//
// A replay (the object [0x8291D9C0]; the file save:eplay%03d.dat) keeps the recording run's numbers: in its profile
// (header H + 136, built by sub_82477D00) the character id, the chapter number, the 15 equipped item ids, the
// inventory bytes by item id and the kill counts by enemy record; in its stream the equipment blocks (flag 0x80: 15
// item ids + the slot-14 quantity, applied with sub_8245A400). After a mod-order change those numbers name other
// content. This module keeps an OHRP chunk in the header area's free part (H + 0x2800; zeroed at the record start,
// copied into the file, read and written by nothing else, covered by none of the stock sums) that names every
// non-official number the replay holds by UUID, and rewrites the numbers to this run's before the replay plays.
//
// OHRP v1, big-endian, at H + kChunkAt:
//   magic "OHRP", version u16, flags u16 (bit 0: partial, optional entries were dropped to fit), payload length u32,
//   payload FNV-1a 32 u32; then the payload:
//   table hash u64 (ids::TableHash of the writing run, for the log);
//   numbers count u32, count x {kind u8 (ids::Kind), flags u8 (bit 0: required), number u32, uuid[16]} (22 bytes):
//     required = the character, the chapter, every equipped id (profile and stream); optional = inventory items,
//     enemy records with kills. A mod character's number is the recording run's run id (0x120 and up); the profile's
//     byte holds only 0x20 for it (chars/current.h), so the entry is what says which character it is;
//   extension inventory count u32, count x {item uuid[16], byte u8} (items::inv, ids >= 8331);
//   mastery count u32, count x {item uuid[16], points u32} (items::mastery, the recorded character's).
// A replay with nothing non-official gets no chunk (its header area stays byte-stock); a replay with no chunk plays as
// before (its numbers are taken as this run's).
//
// The look (chars/looks.h; OPENHOD_LOOKS.md section 7): a replay recorded with one has an OHRL trailer, the header area's
// last 28 bytes, big-endian: magic "OHRL", version u16, pad u16, the look's uuid[16], FNV-1a 32 u32 of the 24 bytes before
// it. Builds without looks don't read it. A replay without one (an older one too) plays in its color. Never a refusal.
//
// A custom palette (chars/palette.h; OPENHOD_CUSTOM_PALETTES.md section 7): the OHRL look is then its content UUID (version
// 8), and the colors are in an OHRC block that ends where the trailer starts, read from its end, big-endian:
//   payload (palette.h's wire form, as online), FNV-1a 32 u32 of the payload, payload length u32, magic "OHRC".
// The colors are copied at the record start, so a later edit or deletion doesn't change the replay. The OHRP chunk is
// written into the room before the block. A build without palettes zeroes the block when it saves (its WriteAt zeroes the
// whole room): that replay then plays in the base color, as one without the block does.
//
// No SDK headers: unit-tested natively (src/hod/tests/test_replay_ids.cpp). The game side is replay_ids_game.cpp.
#pragma once

#include <cstddef>
#include <cstdint>
#include <functional>
#include <map>
#include <string>
#include <utility>
#include <vector>

#include "../ids/uuid.h"

namespace hod::replayids {

using ids::Kind;
using ids::Uuid;

// ---- the replay object and its header (TU2; OPENHOD_UUID_CONTENT.md §4b.1) ----
inline constexpr uint32_t kReplayPtr = 0x8291D9C0;
inline constexpr uint32_t kObjError = 4;       // error flags (2: the stream ended, the stock reader's stop)
inline constexpr uint32_t kObjMode = 16;       // 1 record, 2 play
inline constexpr uint32_t kObjRecord = 28;     // the record (and playback) buffer: the header area, then the stream
inline constexpr uint32_t kObjFile = 32;       // the file buffer
inline constexpr uint32_t kObjLoadState = 10092;  // the decompress state: 0 busy, 1 done, -1 failed (menu error)
inline constexpr uint32_t kHeaderArea = 0x6000;   // the header area; the stream follows it
inline constexpr uint32_t kStreamMax = 0x2FA000;  // sub_824787D0's bound
inline constexpr uint32_t kMagic = 0x821C9EF0;    // the image's 4 bytes a replay's header starts with (sub_824788A8)
inline constexpr uint32_t kHStreamLen = 12, kHChapter = 88, kHCharacter = 96;  // u32 words in H
inline constexpr uint32_t kProfile = 136;      // P = H + 136
inline constexpr uint32_t kPKills = 380;       // 256 x u32 by enemy record
inline constexpr uint32_t kPEquip = 1424;      // 15 x u32 item ids
inline constexpr uint32_t kPChapter = 1484;    // u8 chapter number
inline constexpr uint32_t kPCharacter = 1488;  // u8 character id, kept wide (chars/current.h GetWideByte)
inline constexpr uint32_t kPInventory = 1506;  // 8,331 bytes by item id
inline constexpr uint32_t kKills = 256, kEquipSlots = 15, kInventory = 8331;
inline constexpr uint32_t kProfileEnd = kProfile + 9852;  // 9988
inline constexpr uint32_t kChunkAt = 0x2800;               // the chunk, past the profile
inline constexpr uint32_t kLookTrailerBytes = 28;
inline constexpr uint32_t kLookTrailerAt = kHeaderArea - kLookTrailerBytes;
inline constexpr uint32_t kChunkRoom = kLookTrailerAt - kChunkAt;  // what a chunk is written into
// What one is read from: builds before the trailer filled the header area to its end.
inline constexpr uint32_t kChunkReadRoom = kHeaderArea - kChunkAt;
inline constexpr uint16_t kVersion = 1;
inline constexpr uint32_t kHeadBytes = 16, kEntryBytes = 22, kInvBytes = 17, kMasteryBytes = 20;
// stream frame flags (sub_824775A0 / sub_82476DE0)
inline constexpr uint32_t kFState = 0x10, kFOptions = 0x20, kFButtons = 0x40, kFEquip = 0x80;
// (0x20000000 and 0x40000000: OpenHoD's marks of the frame's enemy step, replay_step.h)
inline constexpr uint32_t kInputWords = 10;  // flag 0x100 << k: input word k left out (unchanged)
inline constexpr uint32_t kEquipBlockWords = 16;  // 15 ids + the slot-14 quantity

inline constexpr uint8_t kRequired = 1;
// An item in one of the character's extra slot groups (chars/groups.h) when the recording started: its stats count, and no
// stock slot shows it. An entry of its own per copy, required, and never one of the numbers the profile holds.
inline constexpr uint8_t kGroupItem = 2;
inline constexpr uint16_t kPartial = 1;
// The group items are listed (none listed: the groups were empty). A replay without it is from a build before they were.
inline constexpr uint16_t kGroupsKnown = 2;

struct Entry {
  Kind kind;
  uint8_t flags = 0;
  uint32_t number = 0;
  Uuid uuid;
};
struct InvEntry {
  Uuid item;
  uint8_t byte = 0;
};
struct MasteryEntry {
  Uuid item;
  uint32_t points = 0;
};
struct Chunk {
  uint16_t flags = 0;
  uint64_t table_hash = 0;
  std::vector<Entry> numbers;
  std::vector<InvEntry> inv;
  std::vector<MasteryEntry> mastery;
  bool Empty() const { return numbers.empty() && inv.empty() && mastery.empty(); }
};

// ---- the codec ----
// The whole chunk (head + payload), at most `room` bytes: the numbers (Collect lists the required ones first), then the
// extension inventory, then the mastery are kept in that order while they fit; the rest are dropped and kPartial set.
std::vector<uint8_t> Encode(const Chunk& c, size_t room = kChunkRoom);
enum class Read : uint8_t { kNone, kOk, kBad };
// kNone: no magic; kBad: a wrong version, length, sum, kind or count, or trailing bytes.
Read Decode(const uint8_t* p, size_t n, Chunk* out, std::string* why);
Read ReadAt(uint8_t* base, uint32_t header, Chunk* out, std::string* why);
// The chunk's room at header + kChunkAt through `read` (the game API's guest read: at most kReadMax bytes a call, so the
// room is read in pieces), kChunkReadRoom bytes; empty when a piece can't be read.
inline constexpr uint32_t kReadMax = 0x1000;
std::vector<uint8_t> ReadRoom(const std::function<bool(uint32_t, void*, uint32_t)>& read, uint32_t header);
// Writes the chunk at header + kChunkAt and zeroes the rest of the room (an empty vector zeroes the room). A look trailer
// stays, and so does a colors block (the room is then ChunkRoom's); what an older build's longer chunk left in its place
// is zeroed.
void WriteAt(uint8_t* base, uint32_t header, const std::vector<uint8_t>& bytes);
// The room a chunk has in this header: kChunkRoom, less the colors block when there is one.
uint32_t ChunkRoom(const uint8_t* base, uint32_t header);

// ---- the look's trailer ----
inline constexpr uint16_t kLookVersion = 1;
// The look the replay whose header is at `header` was recorded with. False: none (no trailer, or one that can't be read).
bool ReadLook(uint8_t* base, uint32_t header, Uuid* look);
void WriteLook(uint8_t* base, uint32_t header, const Uuid& look);  // nil: zeroed, no trailer

// ---- the custom palette's colors (OHRC) ----
inline constexpr uint32_t kColorsTail = 12;  // sum, length, magic
// The block's payload; false: none (no magic, a wrong length or sum, or it overlaps the OHRP chunk).
bool ReadColors(const uint8_t* base, uint32_t header, std::vector<uint8_t>* payload);
// Puts the block in place of the one before (empty: none). Write the chunk again afterwards: its room changed. False: the
// payload is longer than the room (nothing changed).
bool WriteColors(uint8_t* base, uint32_t header, const std::vector<uint8_t>& payload);

// ---- the stream ----
// Calls fn(address of its flags word; its frame time follows) for each whole frame of the stream, as below.
uint32_t WalkFrames(uint8_t* base, uint32_t stream, uint32_t len, const std::function<void(uint32_t)>& fn);
// Calls fn(address of a 0x80 block's first word) for each equipment block of the stream at `stream`, `len` bytes, as
// sub_82476DE0 reads it. Stops at the end (a frame cut short is left). Returns the frames walked.
uint32_t WalkEquipBlocks(uint8_t* base, uint32_t stream, uint32_t len, const std::function<void(uint32_t)>& fn);

// ---- this run's numbering ----
struct Resolver {
  std::function<bool(Kind, uint32_t)> official;                      // an official number (never renumbered)
  std::function<bool(Kind, uint32_t, Uuid*)> uuid_of;                // this run: number -> UUID
  std::function<bool(Kind, const Uuid&, uint32_t*)> index_of;        // this run: UUID -> number
  // The one installed character made for Mod Loader seat 12-15 (false: none, or more than one). Null: none.
  std::function<bool(uint32_t seat, uint32_t*)> of_seat;
  // This run has loaded what the number names. (A mod that is off keeps its numbers in hodmods/identity.txt for the save, so
  // index_of finds them too.) Asked for the numbers a replay needs; null: every number is.
  std::function<bool(Kind, uint32_t)> loaded;
  uint64_t table_hash = 0;
};

// What the replay holds, by UUID: the profile at header + kProfile and the stream's equipment blocks; the extension
// inventory and mastery as (id, byte) / (id, points) of the recorded character. Numbers with no UUID are left out
// (logged in *unnamed when given).
Chunk Collect(uint8_t* base, uint32_t header, uint32_t stream, uint32_t stream_len, const Resolver& r,
              const std::vector<std::pair<uint32_t, uint8_t>>& ext_inv,
              const std::vector<std::pair<uint32_t, uint32_t>>& ext_mastery, std::vector<std::string>* unnamed);

// The chunk's numbers against this run.
struct Map {
  std::map<std::pair<Kind, uint32_t>, uint32_t> to;  // (kind, recorded number) -> this run's number
  std::vector<Entry> missing_required, missing_optional;
  bool identity = true;  // every resolved number is unchanged and nothing is missing
};
Map Resolve(const Chunk& c, const Resolver& r);

// A file's bytes came into the record buffer: what was kept whole for the replay before it (its character, its chapter) is not
// this one's.
void ForgetProfile(uint32_t header);
// The chapter a replay was recorded in, whole (the header's word; the profile keeps a byte of it).
uint32_t RecordedChapter(uint8_t* base, uint32_t header);

// The chunk's group items as this run numbers them (one that isn't loaded is left out). False: the replay doesn't say.
bool GroupItems(const Chunk& c, const Resolver& r, std::vector<uint32_t>* ids);
// Puts them in a chunk (Collect's, before Encode): after the other required numbers.
void SetGroupItems(Chunk* c, const std::vector<uint32_t>& ids, const Resolver& r);

// A replay file's chapter, before the load: is it there? An official one, one the chunk names (Resolve decided it) and one
// this run has loaded is. Anything else is a mod chapter that is gone (an old replay, without a chunk): false.
bool ChapterPlayable(uint8_t* base, uint32_t header, const Chunk& c, const Resolver& r);
// The items worn at its start that the chunk doesn't name (an old replay, without a chunk): the mod items no loaded table has.
std::vector<Entry> EquipGone(uint8_t* base, uint32_t header, const Chunk& c, const Resolver& r);
// The replay list's verdict on a replay (sub_824766A0): kListNoPackage when a package that was installed at its recording
// (H+44: bit n - 1 for package n, 1 to 32) isn't now. The game counts a mod's level or character there too, whether the
// replay uses it or not. Only a missing official DLC counts here: what the replay needs of a mod is looked at when it is
// loaded, by name. here: the same mask of today.
constexpr uint32_t kListPlayable = 0, kListNoPackage = 2, kHPackages = 44;
uint32_t ListStatus(uint32_t status, uint32_t recorded, uint32_t here, const std::function<bool(uint32_t)>& official);
// The character a replay was recorded with, as its recording run numbered it: the chunk's character entry when the
// profile's byte is that entry's (0x20 for every mod character), else the byte (wide when one is kept for it).
uint32_t RecordedCharacter(uint8_t* base, uint32_t header, const Chunk& c);
// A replay file's header, before the load: can its character be played here? An official one, one the chunk names
// (Resolve decided it) and a Mod Loader seat with a record in the table can. A seat with no record (a replay from before
// characters had UUIDs) goes to the one installed character made for that seat, added to *m. Anything else is no
// character here: false (the stage start would look up a record that isn't there).
bool CharacterPlayable(uint8_t* base, uint32_t header, const Chunk& c, const Resolver& r, Map* m);

// Rewrites header + profile with the map: the character (H+96, P+1488 with its run id kept wide), the chapter (H+88, P+1484), the equipped ids,
// the inventory bytes (moved; a missing optional item's byte dropped) and the kill counts (moved; missing or past
// record 255 dropped). An inventory item that is an extension id this run comes back in *to_ext (id, byte); the
// chunk's extension entries that are stock ids this run are written into the inventory, and the rest come back in
// *to_ext as well. *mastery gets the chunk's mastery as (this run's item id, points). Unmapped numbers stay.
void ApplyProfile(uint8_t* base, uint32_t header, const Chunk& c, const Map& m, const Resolver& r,
                  std::vector<std::pair<uint32_t, uint8_t>>* to_ext,
                  std::vector<std::pair<uint32_t, uint32_t>>* mastery);
// Rewrites the stream's equipment blocks with the map's item entries. Returns the ids rewritten.
uint32_t ApplyStream(uint8_t* base, uint32_t stream, uint32_t len, const Map& m);

// A short list for a notice ("a character, 2 items"), from missing entries.
std::string DescribeMissing(const std::vector<Entry>& missing);

}  // namespace hod::replayids
