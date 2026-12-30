// openhod: the authors' switch "Can be grabbed" (HoD Tools docs/research/OPENHOD_ENEMY_GRAB.md §3, step 5): default / yes
// / no per enemy type (the Enemy Maker, kept by the type's UUID) and per placement (the Level Editor, matched by stage,
// name and spot as the boss rules' rows are). The nearer one wins: a placement's over its type's over the rule table's
// default (grab.h Check: a "not yet" row, boss or parts, stays refused; no refuses any kind; yes opens "fixed").
//
// The file: <HOD_FEATURE_DATA>\kinds\enemy_grab.txt, written by the Mod Loader, read once at boot when HOD_FEATURES
// names "enemy-grab" (grab_game.cpp BootSwitches; one "kinds: enemy_grab ..." line). "kinds 1", then one row a line:
//   type <uuid> yes|no                           an enemy type: the record whose UUID this is (36-character form, or the
//                                                32 hex digits); every placement and run-time spawn of it
//   place <stage> <x> <y> <name> yes|no          a placement of the stage (the stage file's name, as boss_rules'):
//   place:n ... / place:h ...                    x and y as the stage file's enemy record holds them (boss_rules' rows,
//                                                wide placements too); name the placement's enemy name, "*" any name at
//                                                that spot. :n / :h: only on Normal / only on Hard
// "default" is no row. Of two rows for one type or one placement the first counts (a later one is logged, left out;
// for a placement, the first row in the file that matches the spawn: put a :n / :h row before a both-difficulties one);
// a row that can't be read is left out alone (kindrows.h); only a wrong first line refuses the file.
//
// No game: unit-tested natively (src/hod/tests/test_grab_switch.cpp). Threads: the tables are fixed after the boot's
// parse; the placements of the running stage (Placed) are kept under a lock (the spawn runs on the game's threads, Of
// on any).
#pragma once

#include <cstdint>
#include <string>

#include "grab.h"

namespace hod::grab::sw {

// The file's text: false (*why says) when the file is refused; bad rows are logged through log (may be null).
bool Parse(const std::string& text, std::string* why, void (*log)(const char*) = nullptr);
void Clear();   // no rows (the tests)
bool On();      // a file with rows was read
int TypeRows();
int PlaceRows();

// A type's switch, by the record's UUID (kDefault: no row)
Allow TypeOf(const uint8_t uuid[16]);
// A placement's switch: the spawn's own x / y (the record's words as the spawn gets them), diff 0 Normal, 1 Hard
Allow PlaceOf(const char* stage, int diff, const char* name, int32_t x, int32_t y);

// The running stage's spawned placements with a row: handle -> its switch (the spawn's end; kDefault forgets it)
void Placed(uint32_t handle, Allow a);
Allow PlacedOf(uint32_t handle);
void NewStage();   // the stage enter: the placements of the stage before go

// The nearer one wins
inline Allow Nearer(Allow placement, Allow type) { return placement != Allow::kDefault ? placement : type; }

}  // namespace hod::grab::sw
