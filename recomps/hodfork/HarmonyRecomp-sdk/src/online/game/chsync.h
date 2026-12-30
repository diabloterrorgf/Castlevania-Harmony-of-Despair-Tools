// OpenHoD online: chapters synced by UUID (HoD Tools docs/research/OPENHOD_UUID_CONTENT.md §5; row
// T-recomp-fork-uuid-online). Each PC keeps its own chapter numbers: the host may have a level as chapter 22 and a
// guest the same level as chapter 35. What crosses the wire stays a number in the SENDER's numbering, and every PC
// also tells the others its own {number -> chapter UUID} table; the receiving PC's net layer turns the sender's
// number into its own before the game sees it (the edge translates, as the save load does; the game's code keeps its
// numbers).
//
// The table also says what its sender has open on Normal and Hard (T-recomp-fork-nolimit-chapters step 4: a game message
// holds 1,020 bytes, too few for every chapter of a big list). It has a version, and a member message of the game names the
// version its sender's unlocks are in (hod/net/char_tail.h): the message waits until that table is here.
//
// Where a chapter number crosses the wire (static reading of the TU2 exe, 2026-12-13); the byte has 7 bits for it, and the whole
// number follows the message (hod/net/char_tail.h):
//   - message type 4, stage start (sent by the host's lobby Start sub_824077B8 and stage task sub_82479998; handler
//     sub_8247CA48): u32 seed, u8 chapter | 0x80 hard, 16 bytes. The handler maps the number to its stage list row
//     (sub_825926B0) and keeps the row at gm+4035.
//   - message type 5 sub-op 0, the room's state (the host's sub_8247D6C8 and its replies in the handler
//     sub_8247CB18): u16 op (0), 3 bytes, 8 bytes, u8 chapter | 0x80 hard at offset 13 (14 bytes). The handler keeps
//     the row at lobby+0xC8 and gm+4035.
//   - the session property 0x1000000B (int32 chapter number) in the host's advertisement: the search list
//     (sub_82410388) hides a room whose chapter it has not got (sub_825926B0 < 0) or not unlocked. The host adds
//     kPropChapterUuid next to it; the search results the game reads carry the number in this PC's numbering.
//   - the fork's own desync fingerprint (desync.h): the chapter number (not the row), mapped like the messages.
//   - in Survival the game advertises no chapter: the host adds kPropSurvivalUuid for a level of its choice, and a search leaves out
//     the rooms whose level this PC can't play. The room state and the start carry the level as in co-op.
// Nothing else carries one: types 0-3 and 6-17 hold no chapter; replays (sub_82478148) are local.
//
// A chapter the receiver has not got is never mapped onto another number: the lobby shows the host's level by its number and
// name, with a notice, the stage start is dropped and this PC leaves the session with a notice, and the room is hidden from
// the search list. A sender with no table (an older build, or its table not here yet) is held: see chsync_game.cpp.
//
// Stage versions (T-recomp-fork-stage-version-check, user 2026-12-21): an edited level keeps its UUID, so two PCs can
// have other files under one chapter. Each table entry carries a fingerprint of the stage's files beside the UUID (0:
// unknown, never compared); the receiver compares it with its own before the room state and the stage start. Another
// fingerprint has its own notice, the host is told who, and the stage start is refused; the room state is not. The
// fingerprints come from the Mod Loader's <HOD_FEATURE_DATA>\kinds\stage_fp.txt (ParseFingerprints).
//
// No SDK or game headers: unit-tested natively (src/online/tests/test_chsync.cpp).
#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <functional>
#include <map>
#include <mutex>
#include <optional>
#include <string>
#include <vector>

#include "../../hod/net/char_tail.h"
#include "label.h"
#include "lobby.h"

namespace online::game::chsync {

using Uuid = std::array<uint8_t, 16>;

constexpr uint8_t kKind = 5;                  // the side channel kind of a chapter table (reliable lane)
constexpr const char* kCapability = "chuuid"; // side capability: this build translates chapter numbers by UUID
constexpr uint16_t kVersion = 1;
constexpr uint8_t kTableVersion = 4;   // 2: each entry carries the stage fingerprint; 3: and the name; 4: numbers of any size, unlocks, a version
constexpr size_t kHeadBytes = 13;      // u8 kTableVersion, u64 version, u32 count
constexpr size_t kEntryBytes = 30;     // u32 number, u8 flags, 16 bytes UUID, u64 fingerprint (all big-endian), u8 the name's bytes; the name
constexpr size_t kMaxSaid = 4096;  // notices and lines said once: what others send names them, so there is an end
constexpr uint32_t kLastChapter = 0x7FFFFFFF;  // (the game's numbers are signed words)
constexpr uint32_t kPropChapter = 0x1000000B;     // session property: the room's chapter number (int32, big-endian)
constexpr uint32_t kPropChapterUuid = 0x60004F0B; // ours: binary, the 16 bytes of that chapter's UUID
// ours, in Survival, where the game sends no kPropChapter: the UUID of the room's level when it isn't the game's own stage
constexpr uint32_t kPropSurvivalUuid = 0x60004F0C;
// A chapter number no stage list row has: the search list hides the room (sub_825926B0 gives -1).
constexpr uint32_t kHiddenChapter = 0xFFFFFFFFu;

struct Entry {
  uint32_t number = 0;
  Uuid uuid{};               // all zero: the sender has no UUID for its number (it is here for what is open)
  uint64_t fingerprint = 0;  // the stage's files (0: unknown)
  bool normal = false, hard = false;  // open for the sender
  std::string name;  // what the level is called there, for who hasn't got it (label.h; empty: not known)
  bool operator==(const Entry&) const = default;
};

// A table's version: the upper half names the sender's start of the game, the lower half counts its tables in that start.
// 0: no particular one.
constexpr uint64_t VersionOf(uint32_t start, uint32_t count) { return uint64_t(start) << 32 | count; }
// Whether a table of version `have` is `need` or a later one of the same start.
constexpr bool VersionReached(uint64_t have, uint64_t need) {
  return !need || (have >> 32 == need >> 32 && have >= need);
}

// The entries as a table has them: numbers ascending and unique, 1 to kLastChapter; no UUID twice (the first stays).
std::vector<Entry> InOrder(std::vector<Entry> entries);
// Wire: kHeadBytes, then count x {kEntryBytes, the name in UTF-8}; flags bit 0 Normal, bit 1 Hard. (`entries` as InOrder gives them)
std::vector<uint8_t> EncodeTable(const std::vector<Entry>& entries, uint64_t version);
// False for another table version or a malformed table (a duplicate number or UUID, numbers out of order or range).
bool DecodeTable(const uint8_t* data, size_t size, std::vector<Entry>* out, uint64_t* version);

// The chapter of a received game message (whole). False: it carries none.
bool ReadChapter(uint32_t type, const uint8_t* data, uint32_t len, uint32_t* chapter);
// Puts another number in its place (the byte and the u32; the Hard flag stays).
void PutChapter(uint32_t type, uint8_t* data, uint32_t len, uint32_t chapter);

enum class How : uint8_t {
  kSame,        // the same number here: nothing to change
  kChanged,     // another number here
  kMissing,     // the sender's chapter is not installed here
  kNoTable,     // no table from this sender (yet)
  kNoUuid,      // the sender has no UUID for its number: kept as it is (both sides' tools gave it none)
  kDifferent,   // installed here (local: our number, uuid set) but the stage's files differ from the sender's
};
const char* HowName(How h);

struct Mapped {
  How how = How::kNoTable;
  uint32_t local = 0;  // our number (kSame, kChanged, kNoUuid, kDifferent)
  Uuid uuid{};        // the chapter (kSame, kChanged, kMissing)
};

// UUID -> our chapter number (false: not installed here).
using LocalOf = std::function<bool(const Uuid&, uint32_t*)>;
// Our chapter number -> its UUID (false: none).
using UuidOf = std::function<bool(uint32_t, Uuid*)>;
// Whether this PC's game has a chapter of that number (also one with no UUID). Not given: taken as yes.
using HasNumber = std::function<bool(uint32_t)>;
// A chapter's stage fingerprint on this PC (0: unknown).
using FingerprintOf = std::function<uint64_t(const Uuid&)>;

// The sender's number -> ours, through the sender's table. A number the sender has no UUID for is kNoUuid (kept as
// it came) only when `ours_uuid_of` has no UUID for that number either; when ours has one it is another level:
// kMissing (with a zero uuid), never taken for it. The same when `has_number` says this PC has no such chapter.
// A chapter installed here whose fingerprint is known on both sides and differs is kDifferent.
Mapped MapNumber(const std::vector<Entry>& their_table, uint32_t theirs, const LocalOf& local_of,
                 const UuidOf& ours_uuid_of = nullptr, const HasNumber& has_number = nullptr,
                 const FingerprintOf& ours_fp_of = nullptr);

// The other members' tables, by virtual address. Any thread.
class Tables {
 public:
  // (an older table of the same start than the one here is not taken)
  void Set(uint32_t vaddr, std::vector<Entry> table, uint64_t version = 0);
  void Forget(uint32_t vaddr);
  void Clear();
  // `vaddr`'s table is here, and it is `need` or later.
  bool Has(uint32_t vaddr, uint64_t need = 0) const;
  // A copy of it; nothing: none here.
  std::optional<std::vector<Entry>> Get(uint32_t vaddr) const;
  // `vaddr`'s table has this chapter (under any number of theirs).
  bool Contains(uint32_t vaddr, const Uuid& u) const;
  // kNoTable when `vaddr` sent none.
  Mapped ToLocal(uint32_t vaddr, uint32_t theirs, const LocalOf& local_of, const UuidOf& ours_uuid_of = nullptr,
                 const HasNumber& has_number = nullptr, const FingerprintOf& ours_fp_of = nullptr) const;
  // `vaddr`'s fingerprint of this chapter (0: no table, not in it, or unknown there).
  uint64_t FingerprintFor(uint32_t vaddr, const Uuid& u) const;
  // What `vaddr` calls this chapter (empty: not known).
  std::string NameFor(uint32_t vaddr, const Uuid& u) const;

 private:
  mutable std::mutex mu_;
  struct Table {
    std::vector<Entry> entries;
    uint64_t version = 0;
  };
  std::map<uint32_t, Table> by_vaddr_;
};

// A received game message's chapter in place: the number becomes ours, the hard flag stays. Returns what was done; the
// message is changed only for kChanged. `data` has `len` bytes.
Mapped TranslateMessage(const std::vector<Entry>* their_table, uint32_t type, uint8_t* data, uint32_t len,
                        const LocalOf& local_of, const UuidOf& ours_uuid_of = nullptr,
                        const FingerprintOf& ours_fp_of = nullptr);

// The host's advertisement: kPropChapterUuid (the UUID of kPropChapter's number) put next to kPropChapter, or taken
// out when that number has no UUID. Unchanged without kPropChapter.
void AddChapterUuid(std::vector<lobby::Property>* props, const UuidOf& uuid_of);

// A found advertisement as this PC's game reads it: kPropChapter becomes our number for kPropChapterUuid's chapter
// (kHiddenChapter when it is not installed here) and kPropChapterUuid is taken out. With no kPropChapterUuid (the
// host has no UUID for its number) kPropChapter is kept as it is, unless `ours_uuid_of` has a UUID for that number
// (another level: hidden, kMissing) or `has_number` says this PC has no such chapter (the same).
Mapped LocalizeAd(std::vector<lobby::Property>* props, const LocalOf& local_of, const UuidOf& ours_uuid_of = nullptr,
                  const HasNumber& has_number = nullptr);

// Survival (hod/survivalarena.h). The host's advertisement: kPropSurvivalUuid for the room's level `number` (0: the game's own stage,
// none). With a level that has no UUID an empty value, which no other PC can play.
void AddSurvivalUuid(std::vector<lobby::Property>* props, uint32_t number, const UuidOf& uuid_of);
// A found one: kPropSurvivalUuid is taken out. False: a level this PC can't play (`plays`: its number here is one of Survival's).
// `missing`: whether that is because the level isn't installed here at all; `level`: its UUID, all zero when the host sent none.
bool TakeSurvivalUuid(std::vector<lobby::Property>* props, const LocalOf& local_of, const std::function<bool(uint32_t)>& plays,
                      bool* missing = nullptr, Uuid* level = nullptr);

std::string FormatUuid(const Uuid& u);
// "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx" (either case) -> 16 bytes.
bool ParseUuid(const std::string& text, Uuid* out);

// The Mod Loader's stage_fp.txt, ASCII:
//   stagefp 1
//   <chapter UUID> <16 hex digits>      one line per chapter whose stage files it hashed (blank and # lines skipped)
// False (with `why`, `out` empty) for another version, a bad line, a zero fingerprint or a repeated UUID.
bool ParseFingerprints(const std::string& text, std::map<Uuid, uint64_t>* out, std::string* why);

}  // namespace online::game::chsync
