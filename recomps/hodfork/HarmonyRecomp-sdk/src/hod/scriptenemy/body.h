// OpenHoD: the body of a script enemy (brain.h), the game's side.
//
// The game's stand-in of a DLC enemy (sub_82250B78) loads the enemy's module and lets it make an object, which it keeps at
// +62424 and asks through a table of 309 functions: what it looks like, where its boxes are, where it wants to go. For a
// record that is a script enemy (kinds.h) the constructor's copy-port (ports/standin_make.cpp) calls Make in place of the
// module load. The object is one block of the game's heap with the layout every DLC enemy's has; its table is one for all
// kinds, filled with this file's functions (thunks of the runtime). There is no module: the handle at +62416 stays 0, and
// the stand-in's destructor then unloads nothing.
#pragma once

#include <cstdint>
#include <functional>
#include <string>

#include <rex/ppc/recompiled_code.h>

struct PPCContext;

namespace hod::scriptenemy {

inline constexpr int kSlots = 309;  // the table every DLC enemy module has

// Before a title starts: gives each function of the table a guest address (0: none could be had, script enemies are then
// left out of stages). Forgets the last launch's enemies.
void Install(const std::function<uint32_t(PPCFunc*)>& thunk);
void SetLog(void (*sink)(const std::string& line));

// The stand-in constructor, before it loads a module: `path` names it ("DLC20:\dll\enemy\DLL_Snort.dll"). The object of a
// script enemy; 0 for every other enemy, and when no object could be made. Changes only registers a call may change.
uint32_t Make(PPCContext& ctx, uint8_t* base, uint32_t standin, uint32_t path);

size_t Alive();                      // objects made and not destroyed
PPCFunc* SlotForTest(int slot);

}  // namespace hod::scriptenemy
