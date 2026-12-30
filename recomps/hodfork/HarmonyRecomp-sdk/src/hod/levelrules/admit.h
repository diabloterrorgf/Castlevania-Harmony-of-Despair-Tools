// openhod: whether a mod chapter's stage can take one more enemy (T-recomp-fork-enemy-list-past-500).
//
// The game's spawn refuses an enemy past 201 of them. A mod chapter has no such number: an enemy is made while there is
// room for it, and refused before anything of it exists when there is not. Room is:
//   - guest memory: one free piece for the object, and kKeep bytes in all on top of what is admitted but not yet paid
//     for (an enemy takes its sprites at its first update, after the spawn returned: kOwed each; a bone pillar makes
//     its 1 to 15 segments there too, each a whole object of its own that no spawn asks for: kLater each);
//   - rows of the entity table (entitytable.h), leaving some for shots and effects: kRowsKept, or one for each living
//     object when that is more. The table ends at the 16-bit index of the game's handles;
//   - net ids: 16 bits, 0xFFFF is "none". They count the enemies ever made in a stage, not the living.
// Room is kept back for the enemies the stage needs to end (needed.h), as many as it has: an ordinary enemy is refused
// while what is left is theirs, so a boss that stands last in a full level is made. A needed enemy asks only for its own
// share, without kKeep, and takes it off what is kept back.
// A spawner pool is made whole or not at all: the game keeps the asked count and walks past a short one's end. The first
// refusal, and the counts at the load's end and the stage's end, are logged.
//
// Official chapters (0-11) never come here. Online the enemies have to be the same on every PC (a refused enemy takes no
// net id, so the ids after it would differ), and a PC's own memory is not. So before the first enemy is made each PC says
// what it can hold (Offer), and they settle the lowest (src/online/game/countsync.h: SetListMax). From then on Listed
// decides by that number alone: the entries the stage has ever asked for, the first-update objects with their enemy, never
// what lives or what the game's own list holds (Dracula's sweep empties that at a different moment on each PC). The needed
// enemies' entries are kept back in the same way, and a needed one is never refused: the settled number is never below what
// they take. The stage file and the rules are the same on every PC. Should a PC have no memory for an enemy the number
// allows, it cannot go on with the others: it is told once (SetShort), and leaves.
#pragma once

#include <cstdint>

#include "needed.h"

struct PPCContext;

namespace hod::admit {

inline constexpr uint32_t kPiece = 128u << 10;    // one free piece: the largest enemy object is 78,936 bytes
inline constexpr uint32_t kOwed = 8u << 10;       // what an enemy takes at its first update
inline constexpr uint32_t kLater = 72u << 10;     // an object made at an enemy's first update (62,496 bytes), with its kOwed
inline constexpr uint64_t kKeep = 32ull << 20;    // kept for shots, effects and the lists' growth
inline constexpr uint32_t kRowsKept = 4096;       // the game's whole table, for everything that is not an enemy
inline constexpr uint64_t kEntry = 96u << 10;     // online: what one entry takes at most (the largest, its kOwed, the blocks' rest)
inline constexpr uint32_t kListUnagreed = 501;    // online in a build whose PCs can't talk to each other: the number until 2026-12
inline constexpr uint32_t kIdsEnd = 0xFFFF - 64;  // (a boss of several forms takes a few ids at once)

enum class Why : uint8_t { kOk = 0, kMemory, kRows, kIds, kList };
const char* WhyText(Why w);

struct Counts {
  uint32_t admitted = 0, refused = 0;  // enemies (a pool counts its members)
  Why why = Why::kOk;                  // the first refusal's reason
  uint32_t needed = 0, needed_made = 0, needed_refused = 0;  // the stage's needed enemies, and what became of them
};

// The stage task's enter and leave. mod: not an official chapter; online: in an online group.
void StageStart(bool mod, bool online);
void StageEnd();
// The object manager's first-update pass ran: nothing is owed any more. Logs the load's count once.
void Updated();

// Around the stage file's enemies: the needed ones' room is kept back until each is made, or the file is done.
void LoadBegin(const needed::Need& need);
void LoadEnd();

// `count` more enemies with `next_id` the manager's next net id; `needed_objects`: the objects they take when the stage
// needs them, 0 for ordinary ones; `later`: the objects they make at their first update (needed.h). Every register is put back. Outside a mod chapter's offline stage: true (the caller's
// own compare decides).
bool Enemies(PPCContext& ctx, uint8_t* base, uint32_t count, uint32_t next_id, uint32_t needed_objects = 0,
             uint32_t later = 0);
// The online rule, the same arguments; `copy`: the host has made this one already (a run-time spawn), so only memory counts.
// *no_room: refused although the number allows it.
bool Listed(PPCContext& ctx, uint8_t* base, uint32_t count, uint32_t needed_objects, uint32_t later, bool copy,
            bool* no_room);
// True while Listed decides (a mod chapter's stage, online)
bool Online();
// The entries this PC can hold, at the stage's start before any enemy is made (`next_id`: the manager's next net id)
uint32_t Offer(PPCContext& ctx, uint8_t* base, uint32_t next_id);
// The number the PCs settled, for this stage
void SetListMax(uint32_t entries);
uint32_t ListMax();
// The entries asked for and made so far in an online stage
uint32_t Entries();
// Called at the first enemy of a stage the number allows and this PC has no memory for (the game's thread)
void SetShort(void (*on_short)());
// True while Enemies decides alone (a mod chapter's stage, offline)
bool Decides();
Counts StageCounts();

// Where a filling stage stands, for the log: called with a mod chapter's stage start (its textures not loaded yet), before
// the stage file's first enemy, and each time kLogEvery more enemies were made. `made`: so far. Set at boot by the game
// build (capacity_game.cpp); none in a test that does not set one.
inline constexpr uint32_t kLogEvery = 500;
void SetRoomLog(void (*log)(const char* when, uint32_t made));

}  // namespace hod::admit
