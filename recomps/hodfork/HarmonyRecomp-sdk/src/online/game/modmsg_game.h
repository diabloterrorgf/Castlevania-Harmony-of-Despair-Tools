// OpenHoD online: what a script mod sends to the other PCs, the game side (modmsg.h for the rules).
#pragma once

#include <cstddef>
#include <cstdint>
#include <functional>
#include <memory>
#include <string>
#include <vector>

#include "modmsg.h"

namespace online::game::modmsg {

// startup.cpp, beside modsync.
void Arm(bool on);
void Disarm();
// chsync's roster hook: a member gone, or its game started again: nothing is on the way to it or from it any more.
void Forget(uint32_t vaddr);

// The stage of this PC (bh_host.cpp, the game's thread). Began: once its seed is here, while it still loads; what came for another one is
// dropped. Left: what came for it is dropped, and what still comes.
void StageBegan(uint32_t seed);
void StageLeft();

// To every other member of the game's session (not to those of the group who are elsewhere). The answer: how many of them miss it
// (0 also when there is none; a message sent in no stage: all of them), or kNotSent: this mod's last message still waits for the link to one of them, and nobody gets
// it. A member who has no room when another one has, and gets less than
// kSlowRate, is passed over once that adds up to kSlowMs: it misses what the mod sends until it has room. (Any thread.)
constexpr int kNotSent = -1;
int SendText(uint16_t tag, const char* name, size_t name_size, const uint8_t* value, size_t size);
int SendValue(uint16_t tag, uint32_t number, const uint8_t* value, size_t size);
uint32_t Back(uint16_t tag);  // how often one who was passed over has had room again
constexpr uint64_t kStuckMs = 1000;  // (what is on the way to one who is silent so long doesn't count against the others' window)
constexpr uint64_t kSlowRate = 8, kSlowMs = 6000;  // bytes in a ms; and how long a member may get nothing before the others go on

// The values that records name. Each is read once, when it comes: `read` (the engine's; any thread) makes what is kept of it, and
// Value gives the same one for every record. kKeptValues of each member are kept; past that the oldest of the mod that has most go.
using Kept = std::shared_ptr<const void>;
void SetValueReader(Kept (*read)(const std::vector<uint8_t>& value));
Kept Value(uint32_t vaddr, uint32_t number);  // null: not here
constexpr size_t kKeptValues = 2048, kKeptBytes = 16 * 1024 * 1024;

// The game's thread in a stage: Tick once a frame (playing: the stage doesn't load any more), then Next for as long as it has time. Next gives fn one message, the oldest of
// one mod of a member for this stage (its tag is this PC's number of the mod), the members in turn and each one's mods in turn. fn's answer: kLater, the sender's player isn't in the
// stage yet: it comes again at the next Tick, and what the same member sent after it waits with it. While this PC loads the stage that has no end;
// in one that plays, a member who has had no player for kWaitMs has left it. False:
// there is none.
enum class Taken : uint8_t { kDone, kLater };
void Tick(bool playing);
bool Next(const std::function<Taken(uint32_t vaddr, const Message&)>& fn);
constexpr uint64_t kWaitMs = 3000;                 // of play
constexpr uint64_t kLongFrame = 100;               // what one frame adds to that at most: a PC that stands still doesn't play
// What the messages of one mod of a member may take here, and those of all its mods (a mod with less than kFewBytes goes on all the
// same). The member's mod then waits (kHold), in a stage and before one: its script hears that it is behind, or how many miss it (SendAll).
constexpr size_t kWaitingBytes = 4 * 1024 * 1024, kAllWaitingBytes = 16 * 1024 * 1024, kFewBytes = 64 * 1024;

}  // namespace online::game::modmsg
