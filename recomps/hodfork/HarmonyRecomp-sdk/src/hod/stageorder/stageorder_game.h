// openhod: what a level's script changes in its stage, the game side (stageorder_game.cpp; stageorder.h has the rules).
#pragma once

#include <cstdint>
#include <optional>
#include <vector>

#include "stageorder.h"

namespace hod::stageorder {

// At boot (harmonyrecomp_app.h, title update 2 builds): the stage hooks and the members' messages
void Arm(bool title_update);

// The gimmick make (sub_82377770: bossroom_game.cpp): the new gimmick obj, its name's address, the placement's x / y words
void GimmickMade(uint8_t* base, uint32_t obj, uint32_t name, int32_t x, int32_t y);

// ---- the level's script (behaviour/bh_stageorder.h). Any thread
// The objects the running level's script names (its `object` lines): what a new host tells of, and whose changes are told
void SetNamed(std::vector<Key> named);
// A named lever, plate, search zone or enemy switch changed (the game's thread, in the host's order)
void SetSink(void (*switched)(const Key& key, bool on));

enum class Why : uint8_t {
  kOk = 0,
  kNoStage,        // not in a stage
  kNotHost,        // online, and this PC is not the host
  kNoPeerSupport,  // online, and a member's OpenHoD has no stage orders
  kNotHere,        // the running stage has no such object (Normal or Hard only, or gone)
  kNotWorked,      // an object a script can't work
  kOnlyOn,         // it can't be taken back
  kOutside,        // not inside the level
  kOnePicture,     // the level's picture is one piece: its blocks can't change
};
const char* WhyText(Why w);

enum class Ask : uint8_t { kOff, kOn, kFlip };
// Asks for the objects (all of one name) to be on, off, or the other way round. kOk: asked, done in the next frames
Why Switch(const std::vector<Key>& keys, Ask ask);
// The first of them that says it: a sensor's state as the host sees it, else what was last asked for. nullopt: nothing says it
std::optional<bool> Switched(const std::vector<Key>& keys);
// Blocks: x0 .. y1 and to in stage pixels; every cell the area touches (kCopy, kClear, kRestore)
Why Blocks(Kind kind, double x0, double y0, double x1, double y1, double to_x, double to_y);

}  // namespace hod::stageorder
