// OpenHoD: an enlarged copy of a DLC enemy turns at a wall (HoD Map Editor B-fork-size-wall-probe).
//
// A DLC enemy's AI asks for a wall at a fixed distance from its middle (the zombie: 8 px), and the body is stopped one
// pixel outside its own half width. A copy with a size of its own has a wider body (200 %: 14 px) and the same probe:
// the wall stops the body before the probe reaches it, and the copy walks on the spot for ever.
//
// The game already knows: the stand-in's collision step (sub_82243EA8) sets the byte +0x115 when a wall pushed the body
// sideways in that step. For a listed copy that answers the probe too: the probe itself found nothing, the last step
// pushed it off a wall, and it moves toward the side asked. The stand-in's think (sub_82252E88) asks its wall probes
// through HodWallProbeL_Standin / HodWallProbeR_Standin (collision.cpp; gen_collision.py), which end in Answer here.
//
// Listed: the record names of hodmods\baseclones.txt's lines "wallturn <game name>", which the tools write for installed
// copies above 100 % whose AI takes a wall only as "turn" (tools/hodlib/enemyproxy.py). Every other enemy, and every
// probe that found a wall by itself, keeps its answer.
#pragma once

#include <cstdint>
#include <string>
#include <vector>

namespace hod::wallturn {

inline constexpr uint32_t kRecordAt = 0xC0;      // the stand-in's EnemyParam record
inline constexpr uint32_t kRecordNameAt = 0x50;  // the record's name, 16 bytes
inline constexpr uint32_t kVelX = 0x80;          // f32, px/s, to the right
inline constexpr uint32_t kPushed = 0x115;       // u8: the last collision step pushed it off a wall
inline constexpr uint32_t kCollide = 0x125;      // u8: its collision step runs (else kPushed is an old answer)

// The wallturn lines of baseclones.txt's text (read at each stage enter with the clone settings, clones_game.cpp): an
// "engine <n>" line must come before them, as for every other line; a bad line is refused and logged, never used.
// Returns the lines for the log.
std::vector<std::string> SetText(const std::string& text);
size_t Count();

// The wall probe's answer for `standin`: `answer` (left: 0 or more, right: 0 or less) unless it is 0 and the rule above
// holds, then the smallest push off that wall (left 1, right -1). base: the guest's memory. Any thread.
int32_t Answer(uint8_t* base, uint32_t standin, bool left, int32_t answer);

}  // namespace hod::wallturn
