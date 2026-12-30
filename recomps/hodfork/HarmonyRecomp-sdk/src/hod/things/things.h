// openhod: a level's own things to pick up, throw and break (HoD Tools docs/research/OPENHOD_GRAB_OBJECTS.md), the game's side
// of what HoD Tools' script for them asks: the hint "Pick up" on the screen. What a thing is: scriptenemy/brain.h Kind::object;
// holding and throwing it: grab/grab.h; its script: hodlib/things.py.
#pragma once

#include <cstdint>

#include <rex/ppc/context.h>

namespace hod::things {

enum class Prompt : uint8_t { kNo = 0, kShown, kBusy };   // kBusy: one of the game's own stands there

// Shows the game's own button prompt with "Pick up" at a player of this PC, or keeps it: ask every frame, it goes by itself
// otherwise. It takes the place of none of the game's own, and each of them takes its: a chest's, a mirror's and the others' as
// they do with the game's two least important ones, and those two (a potion for a player who is down, reply 273, and reply 272)
// after MakeRoom.
// Where the game's code may be called (a script's handler), on that thread.
Prompt ShowPickUp(PPCContext& ctx, uint8_t* base, uint32_t player);
// In front of the two functions that make those two (sub_82454750, sub_82454840; r3 where the player keeps its prompt): they make
// theirs only where none stands. Ours is let go: it fades, as one that a mirror's has replaced
void MakeRoom(PPCContext& ctx, uint8_t* base);

}  // namespace hod::things
