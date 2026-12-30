// OpenHoD: what the objects of a script enemy's shot (shot.cpp) and of a mod's (modshots.cpp) have in common. Offsets are the
// DLC shot object's (HoD Tools docs/research/shot_contract.json).
#pragma once

#include <string>

#include "guestobj.h"

namespace hod::scriptenemy::shotobj {

constexpr uint32_t kBytes = 0x340;
constexpr uint32_t kPosition = 0x5C, kVelocity = 0x64, kProbeAt = 0x84, kKilled = 0x1F0, kAttack = 0x208, kLeft = 0x21C, kProbeOn = 0x230, kProbeHit = 0x234;
constexpr uint32_t kList1 = 0x254, kList2 = 0x264;
// the game's list of shots: one entry's layout. Texts: their length, then the letters and a 0
constexpr uint32_t kEntryBytes = 424, kEntryTitle = 20, kTitleRoom = 63, kEntryPath = 84, kPathRoom = 255, kEntryDrive = 340, kDriveRoom = 71,
                   kEntrySpell = 412;

// A library's base object: what every shot starts with
void ConstructBase(uint8_t* b, uint32_t obj, uint32_t table);
// Its lists, and the object itself when release is set
void Destroy(PPCContext& ctx, uint8_t* b, uint32_t obj, bool release);
void Text(uint8_t* b, uint32_t at, const std::string& s, uint32_t room);

}  // namespace hod::scriptenemy::shotobj
