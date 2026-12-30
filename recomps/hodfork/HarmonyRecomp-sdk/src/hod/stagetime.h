// openhod: a chapter's own stage time limit, in source (T-recomp-fork-f5-stage-time; HoD Tools TIME_LIMIT.md,
// LEVEL_EDITOR_FORK_SOURCE.md row 7).
//
// Stock, every stage starts with the same 30:00: the stage manager's state 0 (sub_82592B18) loads 1800.0 (0x821DC920;
// Survival: 180.0) into the manager's limit (+0x64). On OpenHoD that function is a copy-port (ports/stage_start.inc,
// gen_copyport.py) whose non-Survival load asks Limit() instead: the limit the starting stage's chapter asks for, from
// the table the Mod Loader writes before the start, else the stock value. Nothing is written into the game's memory
// from outside its own code, and no watcher runs.
//
// The table: <HOD_FEATURE_DATA>\kinds\stage_time.txt (HoD Tools hodlib/stagetime.py fork_text), ASCII:
//   stagetime 1
//   <stage name> <seconds>          one line per stage whose chapter asks for its own limit
// The stage name is the stage definition's (stageNN_def.dat, e.g. stage31_99); seconds are whole minutes from 3 to
// 99 (180-5940). A file that can't be read or parsed is logged and ignored: every stage keeps the stock limit.
#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <utility>
#include <vector>

namespace hod::stagetime {

inline constexpr uint32_t kStageManager = 0x8291D9C8;  // -> the stage manager (heap object)
inline constexpr uint32_t kOffIndex = 0x0C;            // the starting stage's index into the list
inline constexpr uint32_t kOffList = 0xCC;             // stage list begin / end (pointers to entries)
inline constexpr uint32_t kOffListEnd = 0xD0;
inline constexpr uint32_t kEntryName = 0x10;  // an entry: +0x10 -> the stage's name (NUL-terminated)
inline constexpr uint32_t kMaxList = 1u << 20;  // (more records than the game's memory holds: a damaged list)
inline constexpr size_t kMaxName = 31;        // (stage names are short: stage00_00, stage31_99)
inline constexpr int kMinSeconds = 180, kMaxSeconds = 5940;  // 3 to 99 whole minutes (the HUD shows at most 99:59)
inline constexpr size_t kMaxFileBytes = 64u << 20;   // (a guard: the Mod Loader writes a line a stage)

struct Table {
  std::vector<std::pair<std::string, int>> rows;  // (stage name, seconds)
  int find(const char* name) const;               // seconds, 0 when the stage has no row
};

// Parses the file's text into out (cleared first). False with the reason in why (out empty) on any bad line.
bool Parse(const char* text, size_t n, Table& out, char* why, size_t why_n);

// The starting stage's name from the stage manager at guest address mgr ("" when the list can't be read).
std::string StageName(uint8_t* base, uint32_t mgr);

// The limit (seconds) for the stage the manager at mgr is starting: its row in the table, else stock. Reads the table
// file once per process (the first stage start; logged). For the copy-port of sub_82592B18 state 0 only.
float Limit(uint8_t* base, uint32_t mgr, float stock);

// Tests: use this table instead of the file (nullptr: the file again, read anew).
void SetTableForTest(const Table* t);

}  // namespace hod::stagetime
