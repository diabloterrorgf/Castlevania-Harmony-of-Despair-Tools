// OpenHoD: the local player's character and table position, wide (HoD Tools docs/research/OPENHOD_UUID_CONTENT.md
// §4c.2 "Current id and position", row T-recomp-fork-chars-unlimited-wide-id).
//
// The game keeps the local player's character id at GameData+0xFC1 and its table position at +0xFC0, one byte each,
// between other GameData fields: a run id (from 0x120 up, §4c.1) and a position past 255 do not fit. The bytes are not
// moved or widened in place. The fork keeps the wide values here, in source, and every game function that reads or
// writes the bytes is copy-ported (src/hod/chars/wide_sites.py) to go through these functions:
//   - a read of +0xFC1 / +0xFC0 -> CurrentId / CurrentPosition;
//   - a store -> SetCurrentId / SetCurrentPosition: the wide value kept, and the byte still written (the id when it fits
//     a byte, else 0x20, a value no stock code acts on; the position when it fits, else 0xFF), so stock code left
//     reading the byte sees "none";
//   - an id bound (`cmplwi id,16`) -> Bound: a non-official run id of the table passes as 0;
//   - a truncation of the id to a byte before a store (`clrlwi 24`) -> KeepId;
//   - a byte copy of the two kept elsewhere (the replay start's task +21/+22, a replay profile's character, a lobby
//     member's) -> PutWideByte / GetWideByte, and CopyWideBytes where the game block-copies such a structure.
//
// Stock code that is not ported can still write the bytes (a file or a packet read into memory). So the wide value is
// used only while the byte still holds what was written with it; once the byte changed under it, the byte is the
// answer. Nothing set yet (boot, legacy): the byte is the answer. Every mod character's byte is the same 0x20, so code
// that brings in raw bytes itself calls ForgetWideByte (a received packet: idsync; a loaded replay: replay_ids).
//
// A store of a value that does not fit a byte and is no known run id is truncated as the stb would, so with official
// characters only every port behaves as the original (the equivalence tests check it).
//
// The game's other one-byte numbers are kept the same way (T-recomp-fork-nolimit-chapters, OPENHOD_NOLIMIT_CHAPTERS.md §4):
// the chapter number (save +0x36FC, lobby +2356, a replay's profile), the stage list position (GameData +4035 and its
// copies) and the count of stages two pickers keep. A value past 255 is kept whole only when the stage list has it.
//
// Header only, no SDK headers (unit-tested natively: src/hod/tests/test_chars.cpp).
#pragma once

#include "../guestaddr.h"

#include <atomic>
#include <cstdint>
#include <cstring>
#include <map>
#include <mutex>

namespace hod::chars {

// ---- the game's table and GameData (TU2 addresses) ----
inline constexpr uint32_t kTableGlobal = 0x8291D968;  // -> the table object
inline constexpr uint32_t kBegin = 4, kEnd = 8, kCapEnd = 12, kIdMask = 16;
inline constexpr uint32_t kRecBytes = 808;
inline constexpr uint32_t kGameData = 0x82933588;  // sub_82223348's answer (the save model is +4120)
inline constexpr uint32_t kListedCount = 60;        // GameData+60: entries - 1 (sub_8245BFA8's tail)
inline constexpr uint32_t kCurPosition = 0xFC0;     // u8: the local player's table position
inline constexpr uint32_t kCurId = 0xFC1;           // u8: the local player's character id

// The ids a record no package declares may have (a Mod Loader seat's def, its stock rows and mask bit).
inline constexpr uint32_t kSeatFirst = 12, kSeatLast = 15;

// Run ids (§4c.1): the n-th mod character this session -> 0x120 + n, skipping every value whose low byte is below 0x20.
// So a run id never fits a byte, and one truncated by a missed site is 0x20-0xFF: no character, no stock row.
inline constexpr uint32_t kRunFirst = 0x120, kRunPerPage = 0xE0;
inline constexpr uint32_t RunIdAt(uint32_t n) { return kRunFirst + (n / kRunPerPage) * 0x100 + n % kRunPerPage; }
inline constexpr bool IsRosterId(uint32_t id) { return id >= kRunFirst && (id & 0xFF) >= 0x20; }
// RunIdAt's inverse (IsRosterId(id) only).
inline constexpr uint32_t RunOrdinal(uint32_t id) {
  return ((id - kRunFirst) >> 8) * kRunPerPage + ((id & 0xFF) - 0x20);
}

// Stand-in numbers (notinstalled.h): the n-th character of another player that isn't installed here. They look like run ids
// (never a byte, a low byte from 0x20 up), far above them.
inline constexpr uint32_t kStandInFirst = 0x01000000, kStandInEnd = 0x10000000;
inline constexpr bool IsStandInId(uint32_t id) {
  return id >= kStandInFirst && id < kStandInEnd && IsRosterId(id - kStandInFirst);
}
inline constexpr uint32_t StandInIdAt(uint32_t n) { return kStandInFirst + RunIdAt(n); }
inline constexpr uint32_t StandInOrdinal(uint32_t id) { return RunOrdinal(id - kStandInFirst); }

// What the bytes get for a value that does not fit (§4c.2).
inline constexpr uint8_t kNarrowId = 0x20;
inline constexpr uint8_t kNarrowPosition = 0xFF;

inline bool IsOfficialId(uint32_t id) { return (id >= 1 && id <= 11) || id == 16; }

namespace current_detail {

inline uint32_t L32(const uint8_t* b, uint32_t a) {
  uint32_t v;
  std::memcpy(&v, ::hod::GuestAt(b, a), 4);
  return __builtin_bswap32(v);
}

// The run-id rule: a roster id, or a seat's (Known also asks the table for a record with it).
inline bool DefaultIsRun(uint32_t id) { return IsRosterId(id) || (id >= kSeatFirst && id <= kSeatLast); }
inline std::atomic<bool (*)(uint32_t)> g_is_run{&DefaultIsRun};

// A kept wide value: valid, the byte written with it, the GameData it was written to.
struct Kept {
  bool valid = false;
  uint32_t gd = 0;
  uint32_t wide = 0;
  uint8_t byte = 0;
};
inline std::mutex g_mu;
inline Kept g_id, g_pos;
inline std::map<uint32_t, Kept> g_bytes;  // PutWideByte's copies, by guest address

// for tests: how many reads and writes went through (the equivalence tests check their sites are reached)
struct Counters {
  std::atomic<uint32_t> id_reads{0}, pos_reads{0}, id_writes{0}, pos_writes{0}, bounds{0}, keeps{0}, byte_puts{0},
      byte_gets{0}, byte_copies{0};
};
inline Counters g_count;

inline uint32_t Read(uint8_t* base, uint32_t gd, uint32_t off, const Kept& k) {
  const uint8_t b = base[gd + off];
  return (k.valid && k.gd == gd && k.byte == b) ? k.wide : b;
}

}  // namespace current_detail

// The run-id rule (tests set their own; nullptr: the default).
inline void SetRunIdRule(bool (*is_run)(uint32_t)) {
  current_detail::g_is_run.store(is_run ? is_run : &current_detail::DefaultIsRun);
}
inline bool IsRunId(uint32_t id) { return current_detail::g_is_run.load()(id); }

// The table's record count and the position of the record with id `id` (-1: none). No table: 0 / -1.
inline uint32_t TableCount(uint8_t* base) {
  const uint32_t t = current_detail::L32(base, kTableGlobal);
  if (!t) return 0;
  const uint32_t b = current_detail::L32(base, t + kBegin), e = current_detail::L32(base, t + kEnd);
  return e > b ? (e - b) / kRecBytes : 0;
}
namespace current_detail {
// Which character of the game a stand-in number is shown as (0: no such number). Set with the first one (notinstalled.cpp).
inline std::atomic<uint32_t (*)(uint8_t* base, uint32_t id)> g_shown_as{nullptr};
// The position of the record with exactly this id (-1: none).
inline int64_t RecordOf(uint8_t* base, uint32_t id) {
  const uint32_t n = TableCount(base);
  if (!n) return -1;
  const uint32_t first = current_detail::L32(base, current_detail::L32(base, kTableGlobal) + kBegin);
  for (uint32_t i = 0; i < n; ++i)
    if (current_detail::L32(base, first + i * kRecBytes) == id) return i;
  return -1;
}
}  // namespace current_detail
inline void SetShownAsRule(uint32_t (*fn)(uint8_t* base, uint32_t id)) { current_detail::g_shown_as.store(fn); }
// The id whose record a lookup of `id` gives: a stand-in number's is its stand-in's (8245C6E8 too: chars_game.cpp).
inline uint32_t LookupId(uint8_t* base, uint32_t id) {
  if (!IsStandInId(id)) return id;
  const auto fn = current_detail::g_shown_as.load();
  const uint32_t shown = fn ? fn(base, id) : 0;
  return shown ? shown : id;
}
inline int64_t TablePositionOf(uint8_t* base, uint32_t id) { return current_detail::RecordOf(base, LookupId(base, id)); }

// An id the game knows: an official one (1-11, 16), or a run id with a record in the table.
inline bool Known(uint8_t* base, uint32_t id) {
  if (IsOfficialId(id)) return true;
  return IsRunId(id) && TablePositionOf(base, id) >= 0;
}

inline uint8_t NarrowId(uint32_t id) { return id < 0x100 ? uint8_t(id) : kNarrowId; }
inline uint8_t NarrowPosition(uint32_t p) { return p < 0x100 ? uint8_t(p) : kNarrowPosition; }

// ---- the current character (gd: the GameData the code has in its register; kGameData in the game) ----
inline uint32_t CurrentId(uint8_t* base, uint32_t gd = kGameData) {
  using namespace current_detail;
  g_count.id_reads.fetch_add(1, std::memory_order_relaxed);
  std::lock_guard lock(g_mu);
  return Read(base, gd, kCurId, g_id);
}
inline uint32_t CurrentPosition(uint8_t* base, uint32_t gd = kGameData) {
  using namespace current_detail;
  g_count.pos_reads.fetch_add(1, std::memory_order_relaxed);
  std::lock_guard lock(g_mu);
  return Read(base, gd, kCurPosition, g_pos);
}
struct CurrentValues {
  uint32_t id = 0, position = 0;
};
inline CurrentValues Current(uint8_t* base) { return {CurrentId(base), CurrentPosition(base)}; }
// The current id for a reader that read the byte itself (the game API's model: no base pointer).
inline uint32_t CurrentIdOfByte(uint32_t gd, uint8_t byte) {
  using namespace current_detail;
  std::lock_guard lock(g_mu);
  return (g_id.valid && g_id.gd == gd && g_id.byte == byte) ? g_id.wide : byte;
}

// A store of the id: a value past a byte that is no known run id is what the stb would leave (its low byte).
inline void SetCurrentId(uint8_t* base, uint32_t gd, uint32_t id) {
  using namespace current_detail;
  g_count.id_writes.fetch_add(1, std::memory_order_relaxed);
  if (id >= 0x100 && !Known(base, id)) id &= 0xFF;
  std::lock_guard lock(g_mu);
  g_id = {true, gd, id, NarrowId(id)};
  base[gd + kCurId] = g_id.byte;
}
// A store of the position: a value past a byte that is no table position (e.g. the lookup's -1) is its low byte.
inline void SetCurrentPosition(uint8_t* base, uint32_t gd, uint32_t pos) {
  using namespace current_detail;
  g_count.pos_writes.fetch_add(1, std::memory_order_relaxed);
  if (pos >= 0x100 && pos >= TableCount(base)) pos &= 0xFF;
  std::lock_guard lock(g_mu);
  g_pos = {true, gd, pos, NarrowPosition(pos)};
  base[gd + kCurPosition] = g_pos.byte;
}
inline void SetCurrent(uint8_t* base, uint32_t id, uint32_t pos) {
  SetCurrentId(base, kGameData, id);
  SetCurrentPosition(base, kGameData, pos);
}

// After a table change: the position follows the current id (no record with it: unchanged).
inline void FollowCurrent(uint8_t* base) {
  const uint32_t id = CurrentId(base);
  if (!id) return;
  const int64_t p = TablePositionOf(base, id);
  if (p >= 0) SetCurrentPosition(base, kGameData, uint32_t(p));
}

// An id bound (`cmplwi v,16` where v = id - bias): the value the compare sees. A non-official run id of the table
// (above 16) has rows of its own (the -rows row), so it passes as 0; every other value is itself (stock).
inline uint32_t Bound(uint8_t* base, uint32_t v, uint32_t bias) {
  current_detail::g_count.bounds.fetch_add(1, std::memory_order_relaxed);
  const uint32_t id = v + bias;
  return (id > 16 && Known(base, id)) ? 0 : v;
}

// `clrlwi 24` of an id before its store: a known run id stays whole (SetCurrentId narrows the byte), else the byte.
inline uint32_t KeepId(uint8_t* base, uint32_t v) {
  current_detail::g_count.keeps.fetch_add(1, std::memory_order_relaxed);
  return (v >= 0x100 && Known(base, v)) ? v : (v & 0xFF);
}

// A byte copy of the id or the position kept in another structure (the replay start's task +21 / +22): the byte as
// stb leaves it (narrowed as the GameData bytes), the wide value kept by address until the byte changes.
// kChapter: a chapter's number (the byte: 1 for one past 255, a chapter every build has: an older build may read it in a
// save). kStage: a stage list position, a position + 1 or the list's length (the byte: 0xFF). A lookup that found nothing
// gives -1, whose byte is 0xFF: with more than 255 stages that is a position, so it is kept as kNoStage.
enum class Narrow : uint8_t { kId, kPosition, kChapter, kStage };
inline constexpr uint32_t kStageManager = 0x8291D9C8, kStagesBegin = 204, kStagesEnd = 208;  // u32 record pointers (+0 number)
inline constexpr uint32_t kNoStage = 0x00FFFFFF;
inline uint32_t StageListCount(uint8_t* base) {
  const uint32_t m = current_detail::L32(base, kStageManager);
  if (!m) return 0;
  const uint32_t b = current_detail::L32(base, m + kStagesBegin), e = current_detail::L32(base, m + kStagesEnd);
  return b && e > b ? (e - b) / 4 : 0;
}
inline bool StageListHas(uint8_t* base, uint32_t chapter) {
  const uint32_t n = StageListCount(base);
  if (!n) return false;
  const uint32_t first = current_detail::L32(base, current_detail::L32(base, kStageManager) + kStagesBegin);
  for (uint32_t i = 0; i < n; ++i) {
    const uint32_t rec = current_detail::L32(base, first + 4 * i);
    if (rec && current_detail::L32(base, rec) == chapter) return true;
  }
  return false;
}
namespace current_detail {
inline uint32_t Whole(uint8_t* base, uint32_t v, Narrow kind) {  // (the value a byte's port keeps)
  if (v < 0x100) return v;
  switch (kind) {
    case Narrow::kId: return Known(base, v) ? v : v & 0xFF;
    case Narrow::kPosition: return v < TableCount(base) ? v : v & 0xFF;
    case Narrow::kChapter: return StageListHas(base, v) ? v : v & 0xFF;
    case Narrow::kStage: break;
  }
  const uint32_t n = StageListCount(base);
  if (v == 0xFFFFFFFFu && n > 0xFF) return kNoStage;
  return v <= n ? v : v & 0xFF;
}
inline uint8_t NarrowOf(uint32_t v, Narrow kind) {
  if (v < 0x100) return uint8_t(v);
  return kind == Narrow::kId ? kNarrowId : kind == Narrow::kChapter ? uint8_t(1) : kNarrowPosition;
}
}  // namespace current_detail
inline void PutWideByte(uint8_t* base, uint32_t addr, uint32_t v, Narrow kind) {
  using namespace current_detail;
  g_count.byte_puts.fetch_add(1, std::memory_order_relaxed);
  v = Whole(base, v, kind);
  const uint8_t b = NarrowOf(v, kind);
  std::lock_guard lock(g_mu);
  if (v < 0x100)
    g_bytes.erase(addr);
  else
    g_bytes[addr] = {true, 0, v, b};
  base[addr] = b;
}
// A kept position used as an index into the stage list's array with no check of its own (824166E8, 82421E78): "none" is the
// first stage there. (Up to 255 stages it is the byte 255, as in the game.)
inline uint32_t StageIndex(uint32_t position) { return position == kNoStage ? 0 : position; }
// The same for a value the caller knows to be right (a save's or a replay's chapter found by its UUID, maybe before the stage
// list is built).
inline void KeepWideByte(uint8_t* base, uint32_t addr, uint32_t v, Narrow kind) {
  using namespace current_detail;
  const uint8_t b = NarrowOf(v, kind);
  std::lock_guard lock(g_mu);
  if (v < 0x100)
    g_bytes.erase(addr);
  else
    g_bytes[addr] = {true, 0, v, b};
  base[addr] = b;
}
inline uint32_t GetWideByte(uint8_t* base, uint32_t addr) {
  using namespace current_detail;
  g_count.byte_gets.fetch_add(1, std::memory_order_relaxed);
  std::lock_guard lock(g_mu);
  const uint8_t b = base[addr];
  const auto it = g_bytes.find(addr);
  if (it == g_bytes.end()) return b;
  if (it->second.byte != b) {
    g_bytes.erase(it);
    return b;
  }
  return it->second.wide;
}

// GetWideByte for a reader that read the byte itself (as CurrentIdOfByte; changes nothing).
inline uint32_t WideOfByte(uint32_t addr, uint8_t byte) {
  using namespace current_detail;
  std::lock_guard lock(g_mu);
  const auto it = g_bytes.find(addr);
  return it != g_bytes.end() && it->second.byte == byte ? it->second.wide : byte;
}

// A byte the game's code did not write through PutWideByte (a received packet, a loaded file's buffer): whatever was
// kept for the address belongs to what was there before.
inline void ForgetWideByte(uint32_t addr) {
  using namespace current_detail;
  std::lock_guard lock(g_mu);
  g_bytes.erase(addr);
}

// After a block copy [src, src + n) -> [dst, dst + n) (no overlap; the lobby's member entries: wide_sites.py wb_copy):
// the wide values kept for bytes of the source are kept for the copy too, and what was kept at the destination goes.
inline void CopyWideBytes(uint8_t* base, uint32_t src, uint32_t dst, uint32_t n) {
  using namespace current_detail;
  g_count.byte_copies.fetch_add(1, std::memory_order_relaxed);
  if (src == dst) return;
  std::lock_guard lock(g_mu);
  if (g_bytes.empty()) return;
  const auto in = [](uint32_t a, uint32_t from, uint32_t len) { return a - from < len; };
  for (auto it = g_bytes.lower_bound(dst); it != g_bytes.end() && in(it->first, dst, n);) it = g_bytes.erase(it);
  for (auto it = g_bytes.lower_bound(src); it != g_bytes.end() && in(it->first, src, n); ++it) {
    const uint32_t to = dst + (it->first - src);
    if (it->second.byte == base[to]) g_bytes[to] = it->second;
  }
}

// Forget every kept value: the bytes are the answer again (a new launch's guest memory: table_build.h).
inline void ForgetCurrent() {
  using namespace current_detail;
  std::lock_guard lock(g_mu);
  g_id = {};
  g_pos = {};
  g_bytes.clear();
}
// Tests: the same, and the counters reset.
inline void ResetCurrent() {
  using namespace current_detail;
  ForgetCurrent();
  g_count.id_reads = 0;
  g_count.pos_reads = 0;
  g_count.id_writes = 0;
  g_count.pos_writes = 0;
  g_count.bounds = 0;
  g_count.keeps = 0;
  g_count.byte_puts = 0;
  g_count.byte_gets = 0;
  g_count.byte_copies = 0;
}
inline const current_detail::Counters& CurrentCounters() { return current_detail::g_count; }

}  // namespace hod::chars
