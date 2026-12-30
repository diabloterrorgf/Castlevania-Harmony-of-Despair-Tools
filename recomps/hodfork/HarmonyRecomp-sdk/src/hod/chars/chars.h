// OpenHoD: the character table as a roster (HoD Tools docs/research/OPENHOD_UUID_CONTENT.md §4c.1-§4c.2; row
// T-recomp-fork-chars-unlimited-table). The user (2026-12-14): "No, no character limit, fix this. Not benching, no
// limit. We are not assigning characters to slots anymore".
//
// The game's character table ([0x8291D968]: +4 begin, +8 end, +0xC capacity end of a vector of 808-byte records,
// +0x10 a mask of present ids) is built by sub_8245BFA8 at every title visit: its clear (sub_8245D8D0) destroys each
// record's +0x318 container and +0x2A8 model object, then every installed def gets a record (copy-constructed in by
// sub_8245F988), the records are sorted by id (sub_824602B0) and GameData+60 = count - 1. A record owns only heap
// pointers (no pointer into itself), so its 808 bytes can be moved as a whole.
//
// What this module does with it (game side: chars_game.cpp wraps sub_8245BFA8):
//   - every record of a declared (non-official) character stays in the table for the whole session. After the build it
//     gets its run id at +0: a u32 handle (current.h RunIdAt), given the first time its UUID is seen, the same at every
//     rebuild, never given to another character. The UUID is the character (save, online, replays, tools);
//   - official records (ids 1-11, 16) and records no package declares (a Mod Loader seat's 12-15) keep their ids;
//   - the table is sorted by id again, the id mask set from the ids below 32, GameData+60 = count - 1 and the local
//     player's position (current.h) follow;
//   - a declared record that can't be a character (its UUID is in the table already, or its name tag is taken) is set
//     aside, and put back at the vector's end before the next build so the stock clear destroys its heap parts.
// Nothing moves between two builds: table positions hold for a whole title-to-title session.
//
// Lookup / UuidOfRun and the other reads may be called from any thread; BeforeBuild / AfterBuild on the game thread.
//
// No SDK headers: unit-tested natively (src/hod/tests/test_chars.cpp).
#pragma once

#include <atomic>
#include <cstdint>
#include <functional>
#include <map>
#include <mutex>
#include <set>
#include <utility>
#include <vector>

#include "../ids/uuid.h"
#include "current.h"
#include "rowblocks.h"

namespace hod::chars {

using ids::Uuid;

// The table's and GameData's addresses, the run ids and IsOfficialId: current.h.
// Where the module's log lines go ("chars: ..."; nullptr: nowhere).
void SetLogSink(void (*fn)(const char*));

// Guest table helpers (base: guest memory; false / 0 when there is no table).
uint32_t TableObject(uint8_t* base);
uint32_t RecordCount(uint8_t* base);
uint32_t RecordId(uint8_t* base, uint32_t position);
int PositionOf(uint8_t* base, uint32_t id);  // -1: no record with this id
// GameData+60 and the current position (current.h: wide, and its byte +0xFC0) set from the table as it is now.
void FollowTable(uint8_t* base);

// A record's id after the build -> its character's UUID (the builder's wrapper: the record's def file matched to a
// package's declaration). False for a
// build id: the record is set aside. (An id below kBuildIdFirst is not asked: an official character or a Mod Loader seat
// 12-15 stays as stock, any other is set aside.)
using UuidOfBuildId = std::function<bool(uint32_t build_id, Uuid* out)>;
// A build id -> the id its def file gives (a Mod Loader seat's own id, or the tools' placeholder 32).
using DefIdOfRecord = std::function<uint32_t(uint32_t build_id)>;
// A character's run id, before any lookup or the table shows it (under the roster's lock: no call back into it).
using OnRunId = std::function<void(uint32_t run, const Uuid& u)>;
// The builder's wrapper gives each declared non-official record a unique build id from here up (they share def ids);
// AfterBuild replaces it with the run id.
inline constexpr uint32_t kBuildIdFirst = 0x10000000;

class Roster {
 public:
  // ---- game thread ----
  // Before the stock build: the records set aside back to the vector's end (the build's clear destroys them).
  void BeforeBuild(uint8_t* base);
  // After the stock build: run ids given, the table sorted. Returns the declared characters in the table.
  uint32_t AfterBuild(uint8_t* base, const UuidOfBuildId& uuid_of, const DefIdOfRecord& def_of = nullptr,
                      const OnRunId& on_run = nullptr);

  // ---- any thread ----
  // An official UUID -> its id; an installed character's -> its run id. No side effects.
  bool Lookup(const Uuid& u, uint32_t* run) const;
  // A run id -> its character's UUID (official ids: their official UUID).
  bool UuidOfRun(uint32_t run, Uuid* out) const;
  // Every installed non-official character, by run id.
  std::vector<std::pair<uint32_t, Uuid>> All() const;
  size_t AsideCount() const;
  bool Installed(const Uuid& u) const { uint32_t run; return Lookup(u, &run); }
  // A non-official installed character's def id (the id its def file gives).
  bool DefIdOf(const Uuid& u, uint32_t* def_id) const;
  // The same by run id: a Mod Loader seat's 12-15, else 0 (the items and weapon sprites made for that seat name it).
  uint32_t SeatOfRun(uint32_t run) const;
  // The table has been built at least once this run (so a character Lookup doesn't know is not installed).
  bool Built() const;
  // Characters a list never shows (Axe Armor; a package's "hidden" declaration).
  void SetHidden(std::set<Uuid> hidden);
  bool Hidden(const Uuid& u) const;
  // Called (outside the lock) after a change to the run id -> UUID map or to which of the game's own characters are in the
  // table (a DLC's), e.g. for online's id tables.
  void SetOnChange(std::function<void()> fn);
  // The title starts again in this process (table_build.h): the table is not built, no character is in it, the records
  // set aside are gone with the old guest memory. A UUID keeps its run id. SetOnChange's function is not called: the
  // first build does, when it finds characters.
  void NewLaunch();
  // Changes with every change to the run id -> UUID map (the behaviour engine's seat sync checks it each lookup).
  uint32_t Generation() const { return gen_.load(std::memory_order_acquire); }

 private:
  struct Character {
    uint32_t run = 0;
    uint32_t def_id = 0;
  };
  mutable std::mutex mu_;
  std::map<Uuid, uint32_t> run_of_;           // every UUID ever given a run id this session (never erased)
  std::map<Uuid, Character> here_;            // in the table since the last build
  std::map<uint32_t, Uuid> uuid_at_;          // here_, by run id
  std::vector<std::vector<uint8_t>> aside_;   // records set aside (808 bytes each)
  std::set<Uuid> hidden_;
  uint32_t official_here_ = 0;                // bit id: the game's own characters in the table since the last build
  bool built_ = false;
  std::function<void()> on_change_;
  std::atomic<uint32_t> gen_{1};
};

Roster& Global();

}  // namespace hod::chars
