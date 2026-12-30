// openhod: the enemies a stage needs to end, counted before any is made (T-recomp-fork-enemy-list-past-500).
//
// Enemies are made in the order of the stage file until the room runs out (admit.h). A boss, or an enemy a level rule
// waits for, may stand last in that file: refused, the stage could not be finished. So the stage loader (sub_82594D80) is
// preceded by one walk over the same file: its needed enemies are counted, and the room they take is kept back from all
// others. Needed is:
//   - a boss class by its name, with the copies of one;
//   - a placement of a boss, need or gate row of the running stage (boss_rules.txt: the clear and the enemy switches);
//   - a placement bound to a boss room (boss_rooms.txt);
//   - the first placement of every kind. Without rows a stage ends with the first enemy made that has the boss byte, and a
//     DLC enemy's is known only once its module made it: so one of each kind is made, whatever its name.
// The same question is asked again at each spawn, in the same order, so what was counted is what is let in.
#pragma once

#include <cstdint>
#include <string>

struct PPCContext;

namespace hod::needed {

// What needed enemies take: the enemies themselves, their objects (a boss of several forms makes more than one), and what
// those make at their first update (LaterObjects). digest: the file's pools and enemies for this player count, in order
// (place, flags, members, what each is counted with; not the names: a copy's number may differ between PCs). Two PCs with
// the same digest make the same enemies.
struct Need {
  uint32_t enemies = 0, objects = 0, later = 0;
  uint32_t digest = 0;
};

// Whether a record name is a boss class or a copy of one ("<class>.NNN").
bool IsBoss(const std::string& name);

// The objects one enemy of a boss class makes: itself, and Dracula's controller its three forms. 1 for any other name.
uint32_t ObjectsOf(const std::string& name);

// The spawn's arguments (r3 name, r4 x, r5 y): the objects this placement takes when the stage needs it, else 0.
// Asked once for each enemy the loader makes: it also takes the first of a kind off those still awaited.
uint32_t Objects(uint8_t* base, uint32_t name, int32_t x, int32_t y);
// The same for a spawner pool's name: needed when its members are of a boss class (no row ever names a pool's member).
uint32_t PoolObjects(uint8_t* base, uint32_t name, uint32_t members);

// The objects an enemy makes after the spawn returned, at its first update, past every gate. A bone pillar (honeb, and a
// copy of it; sub_823287F0): its segments, the low 4 bits of the placement's `flags`, 1 at least (sub_82329A28). Dracula's
// controller (x1dr00; sub_8225D300): its three forms, and for each at most one effect object of its own. Else 0.
uint32_t LaterObjects(uint8_t* base, uint32_t name, uint32_t flags);

// The stage file `set` as the loader reads it (coop: more than one player), over Objects / PoolObjects.
Need Count(uint8_t* base, uint32_t set, bool coop);
// The file is done: no kind is awaited any more.
void Done();

}  // namespace hod::needed
