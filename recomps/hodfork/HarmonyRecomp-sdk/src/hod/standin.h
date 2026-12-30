// OpenHoD: an enemy whose module can't load is left out of the stage (T-recomp-fork-enemy-slots).
//
// An enemy of a DLC or custom module is a stand-in object in the game (vtable 0x821E1960) that loads the module and
// keeps the module's own object at +62424. When the load fails (no free guest memory, a missing or broken file) the game
// still returns the stand-in with 0 there, and its update reads through it. Here such a stand-in is destroyed right after
// it is made, and the caller gets 0: the answer it already handles for a name it doesn't know or a full enemy list.
//
// Online, a placed enemy left out here still uses up its net id, so the enemies after it keep the ids they have on the
// other PCs. A spawner's enemies take their ids in the spawner: there a module that loads on one PC only moves them.
#pragma once

#include <cstdint>

namespace hod::standin {

inline constexpr uint32_t kModuleObject = 62424;   // the module's own object (0: the module didn't load)
inline constexpr uint32_t kNextNetId = 648;        // the enemy manager's next net id
inline constexpr uint32_t kDestroy = 0x82251008;   // the stand-in's destructor (r3 the stand-in, r4 1: free it too)

// Whether the stand-in has no module object. load(address, &word) is false for memory that can't be read.
template <class Load>
bool IsEmpty(uint32_t standin, Load load) {
  uint32_t object = 0;
  return standin && load(standin + kModuleObject, &object) && !object;
}

// A spawner's pool. The game keeps the count of members it was asked for, and its spawners index the member list with it
// unchecked; a member left out makes the list shorter.
inline constexpr uint32_t kPoolSpawned = 212;                   // members spawned so far, starts as the asked count
inline constexpr uint32_t kPoolMembers = 220;                   // the count the list is walked with
inline constexpr uint32_t kPoolList = 240, kPoolListEnd = 244;  // the member list (one word each)

// Right after a pool is filled: both counts become the members really made. True when there were fewer than asked.
// load(address) and store(address, word) reach the spawner.
template <class Load, class Store>
bool TrimPool(uint32_t spawner, Load load, Store store) {
  const uint32_t begin = load(spawner + kPoolList);
  const uint32_t made = begin ? (load(spawner + kPoolListEnd) - begin) / 4 : 0;
  if (load(spawner + kPoolMembers) <= made) return false;
  store(spawner + kPoolMembers, made);
  store(spawner + kPoolSpawned, made);
  return true;
}

// Subscribes the two places that make a stand-in (hooks.toml standin_spawned, standin_created). Title update 2 only.
void Arm();

}  // namespace hod::standin
