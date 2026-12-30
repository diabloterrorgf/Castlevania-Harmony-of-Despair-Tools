// openhod: a level's music zones, in source (T-recomp-fork-music-zones-source; HoD Tools
// LEVEL_EDITOR_FORK_SOURCE.md §2e, MUSIC_SWITCH.md). Before, the zones were the Lua script music_zones.lua (Enhanced
// Level Editor Features) over hod.music, which borrows the music manager's extra slot (+48) and writes it back.
//
// The Mod Loader writes <HOD_FEATURE_DATA>\kinds\music_zones.txt (hodlib/musiczones.py fork_text) for a build whose
// stamp lists "music-zones":
//   musiczones 1
//   <stage> <x> <y> <w> <h> <cue>      one line per zone, in the level's order (the last listed wins on overlap)
// Stage pixels, y down (the Level Editor's frame); a zone covers [x, x + w) x [y, y + h). No count is fixed. A line that
// can't be read is left out alone, named in the log; a file that can't be read or starts with another line is ignored.
//
// Each frame the stage update (its copy-port lr_stage_update.inc) calls StageTick: for each of this machine's players
// (the player list's 6 handles, +0x930 == 1), its body box (the position +0x8D4 / +0x8D8 plus the box +0x980 left,
// +0x984 top, +0x988 right, +0x98C bottom: the proxy's box_* fields) against the running stage's zones. Walking into
// a zone (from outside or from another) asks for its cue; standing in or leaving does nothing (the Lua script's rules,
// MUSIC_SWITCH.md "How the zones use it"). The ask is answered as hod.music did: no such track (dropped, logged), not
// now (asked again next frame: the intro, a jingle, a switch under way), already playing (nothing), or switched.
//
// The switch is the game's own, with a fourth slot. ZoneSwitchBody (ports/musiczones_ports.cpp, gen_copyport.py
// "mz_switch") is sub_82599F08 copied with its slot's track load replaced by the zone's track, called with r3 = 2:
// so +52 (the slot being switched to) becomes 2. The updater sub_825994D0 is a copy-port ("mz_music_update") whose
// two loads of +52's slot track (state 3: the bank to load and +76) ask SlotTrack, which answers the zone's track for
// slot 2 and the stock value for -1 / 0 / 1. No slot of the stage (+40 / +44 / +48) is ever written. Only the updater
// reads +52 (generated-code survey, LEVEL_EDITOR_FORK_SOURCE.md §2e).
#pragma once

#include <atomic>
#include <cstddef>
#include <cstdint>
#include <string>
#include <unordered_map>
#include <vector>

#include <rex/ppc/context.h>

namespace hod::musiczones {

inline constexpr uint32_t kMusicManager = 0x8291D9D0;  // -> this machine's music manager M
inline constexpr uint32_t kPlayerList = 0x8291D968;    // -> the player list (+0x14: 6 handles)
inline constexpr int kSeats = 6;
inline constexpr int32_t kZoneSlot = 2;  // the switch's slot for a zone (M + (2 + 11) * 4 is +52 itself: never read
                                         // as a track, SlotTrack answers it)
inline constexpr int32_t kMaxPx = 0x10000;            // (the game's u16 stage size; hodlib/musiczones.py MAX_PX_WIDE)
inline constexpr size_t kMaxName = 31;                // stage and cue names: at most 31 characters

struct Zone {
  int32_t x0, y0, x1, y1;  // [x0, x1) x [y0, y1)
  std::string cue;
};

struct Table {
  std::unordered_map<std::string, std::vector<Zone>> stages;      // (stage name -> its zones in the file's order)
  const std::vector<Zone>* find(const char* stage) const;         // nullptr: no zone there
  size_t zones() const;
};

// Parses the file's text into out (cleared first). False with the reason in why (out empty) when it is another file. A
// bad line is left out, named by log (may be null).
bool Parse(const std::string& text, Table& out, char* why, size_t why_n, void (*log)(const char*) = nullptr);

// The zone a body box touches (inclusive l..r / t..b, as music_zones.lua zone_at: r >= x0 and l < x1, b >= y0 and
// t < y1): the last listed of those, -1 none
int ZoneAt(const std::vector<Zone>& zs, double l, double t, double r, double b);

// Ports of the game's own lookups (pure reads; no guest string is made):
// a cue name's key, sub_825992C0 + sub_825BFF28 (FNV-1 32; "" is 0)
uint32_t CueKey(const char* cue);
// the key's track index in the manager at m, sub_82599228 (its std::map at +24); -1 none
int32_t TrackOf(uint8_t* base, uint32_t m, uint32_t key);
// a switch may replace the music now: a switched track (5), or the stage's own once it has begun (2, +76 >= 0)
inline bool CanSwitch(uint32_t state, int32_t playing) { return state == 5 || (state == 2 && playing >= 0); }

// Reads kinds\music_zones.txt (host boot; logged). On(): it had zones.
void Boot();
bool On();
// The stage task's enter / leave (host.cpp, bus StageEnter / StageLeave): a new run (no zone entered, nothing asked)
void StageEnter();
void StageLeave();
// The stage update's tick (lr_stage_update.inc, at its entry). ctx is the caller's: kept as it was
void StageTick(PPCContext& ctx, uint8_t* base);

// The updater's state-3 slot track (mz_music_update.inc): the zone's track for slot 2, else stock (the game's load)
uint32_t SlotTrack(uint32_t slot, uint32_t stock);
// The switch's track (mz_switch.inc): the zone's, set by StageTick before it calls ZoneSwitchBody
uint32_t SwitchTrack();
// The copy-port of sub_82599F08 with SwitchTrack in place of the slot's track (ports/musiczones_ports.cpp)
void ZoneSwitchBody(PPCContext& ctx, uint8_t* base);

// Tests: use this table (nullptr: none, off); and forget the run
void SetTableForTest(const Table* t);
// Tests: the zone's track as StageTick sets it before its switch
void SetSwitchTrackForTest(uint32_t track);

}  // namespace hod::musiczones
