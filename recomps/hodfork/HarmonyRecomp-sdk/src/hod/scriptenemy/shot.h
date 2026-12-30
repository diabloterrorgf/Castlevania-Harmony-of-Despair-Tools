// OpenHoD: a shot of a script enemy (plan: HoD Tools docs/research/SCRIPT_ENEMIES_PLAN.md step 6).
//
// The game's own object of a DLC shot (its "wrapper": place, speed, pictures, attack boxes, map probes) keeps an object at
// +384 that a compiled module makes (HoD Tools docs/research/SHOT_MODULE_CONTRACT.md). For a script enemy's shot that object
// is OpenHoD's own, made from the enemy's data: no module, no file and no entry in the game's list of shots. It decides one
// thing: when the shot ends (its time is over, a wall, a hit). The game does the rest and frees both in the same frame.
#pragma once

#include <cstddef>
#include <cstdint>
#include <functional>
#include <memory>
#include <string>

#include <rex/ppc/context.h>

#include "brain.h"

namespace hod::scriptenemy {

inline constexpr int kShotSlots = 356;

// One shot to fire: which of the kind's, where from, how fast (pixels a second)
struct ShotOrder {
  size_t shot = 0;
  float x = 0, y = 0, vx = 0, vy = 0;
  bool left = false;                // its enemy looks to the left
  float power = 0, second = 0;      // the enemy's attack values
  uint32_t target = 0;              // the handle of the player its enemy is after
  float wait = 0;                   // seconds it hangs in the air before it flies
};

// The functions of every shot object, once at each launch (body.h Install).
void InstallShots(const std::function<uint32_t(PPCFunc*)>& thunk);
// Makes the shot with the game's own constructor. mount: the game's name for the enemy's package ("DLC20"); owner: the
// enemy's handle, so the shot's attacks count as that enemy's.
void Fire(PPCContext& ctx, uint8_t* base, const std::shared_ptr<const Kind>& kind, const std::string& mount, uint32_t owner,
          const ShotOrder& order);

// From the game's constructors of a shot (items/items_walks.cpp, sub_8248DB90 and sub_8248E1C8): the object for a wrapper that
// Fire makes or that is a mod's (modshots.h), and the list entry it reads its package from. 0: any other shot, all as ever.
uint32_t MakeShot(PPCContext& ctx, uint8_t* base, uint32_t wrapper);
uint32_t ShotEntry(uint8_t* base, uint32_t wrapper);

size_t ShotsAlive();                      // (tests)
PPCFunc* ShotSlotForTest(int slot);

}  // namespace hod::scriptenemy
