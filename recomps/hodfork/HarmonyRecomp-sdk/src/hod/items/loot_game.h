// OpenHoD: the chests and drops of format 2 mods in the running game (loot.h). Called from ports: the gimmick maker
// (bossroom_game.cpp) and three functions of items_walks.cpp (gen_items_walks.py LOOT_CALL, LOOT_GATE). The two
// On... calls leave the registers as they were, but for the answer. With no list each is one read of the item table.
//
// Read in the code (title update 2):
// - A chest (vtable 0x821E7700): +4 handle, +228 state, +240 style, +264 its list ({item, weight} pointers; +260 the
//   count of its own items, the pools' items after them), +300 / +304 / +308 the opener's Thief Rings, Soul Eater Rings
//   and Luck, +349 "holds only Water of Life", +404 / +408 its record's parameter length and words.
// - The list is made once, in state 1, and the pick once, in state 6, which goes on to 7 and never back. Online every
//   PC does both on its own copy of the chest, whoever touched it, for its first local player (sub_8245CCE8): that
//   player's character, Luck and rings, and he gets the item by message 260. So PCs need not agree on the pick. (The
//   others only get its number, for the name they show: chest message 10.)
// - A kill runs sub_82242F18 on every PC, also for the first local player; the item (enemy +62360) becomes a field item
//   in the next enemy update, on that PC only.
// - The soul roll (sub_82243248) follows at once, also on every PC. It is for Soma only (character 1), in his own form: it
//   makes an object at the enemy that flies to that player, and stores its id (enemy +62364). One kill can give an item and
//   a soul. OpenHoD: also for a mod character with Soma's `souls` group (soul_drops.h). The soul object gives the soul
//   by message 260 to that player (sub_822398D0), which applies it on his own PC only; another PC's roll is for its own
//   player, so a remote copy of a character neither earns nor doubles a soul.
#pragma once

#include <cstdint>
#include <string>

#include <rex/ppc/context.h>

#include "../levelrules/lr_mem.h"

namespace hod::items::loot {

// The name in an enemy's record (guest address), the key of the mods' drop lists (itemtable.h DropFor).
inline std::string RecordName(uint8_t* base, uint32_t record) {
  constexpr uint32_t kName = 0x50, kSize = 16;
  std::string name;
  for (uint32_t i = 0; i < kSize; ++i) {
    const char ch = static_cast<char>(levelrules::mem::L8(base, record + kName + i));
    if (!ch) break;
    name += ch;
  }
  return name;
}

// The drop and soul rolls raise the chance (per mille, in 16 bits) once for each Thief or Soul Eater Ring: (c + 5) x 1.5. Past 16
// bits it would wrap and could be low again. There it is long certain (1000 and more), so it stays, and the rings left (`ctr`) end.
inline void HoldChance(PPCRegister& chance, PPCRegister& ctr) {
  if (chance.u32 > 0xFFFF) chance.u64 = 0xFFFF, ctr.u64 = 1;
}

// The gimmick maker made `object` from a stage record (x, y: its raw words; words: its parameters).
void GimmickMade(uint8_t* base, uint32_t object, int32_t x, int32_t y, uint32_t words);

// In place of `bl sub_823AA600` in sub_823A8CD0 (r3 the chest, r5 one of its own items; r3 out: 1 when it joined the
// list): an item a mod removes answers 0, as one the player can't use. The pools are not touched.
void ChestEntryCall(PPCContext& ctx, uint8_t* base);

// At the end of sub_823AA6D8 (r30 the chest, r3 the item it picked): r3 becomes a mod's item when the mods' roll wins.
void OnChestPicked(PPCContext& ctx, uint8_t* base);

// At the end of sub_82242F18 (r26 the enemy): when its roll stored no item, the mods' list is rolled. Souls are left to the
// soul roll for the characters it is for (Soma, and one with his `souls` group: soul_drops.h Earns); any other character
// who can use a soul still gets it as an item.
void OnEnemyRolled(PPCContext& ctx, uint8_t* base);

// At the end of sub_82243248 (r30 the enemy, r27 the player's handle, r28 "souls can drop"): when its roll made no soul, the
// souls of the mods' list are rolled. True: r3 is the index of the soul that won, for the game's code that makes it, which
// ends here again (r28 is 0 then, so it is asked once).
bool OnSoulRolled(PPCContext& ctx, uint8_t* base);

}  // namespace hod::items::loot
