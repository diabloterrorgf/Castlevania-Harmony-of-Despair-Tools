// OpenHoD online: a script mod's messages reach the same mod on the other PCs, the game side (modsync.h for the rules).
#pragma once

#include <cstdint>
#include <vector>

#include "modsync.h"

namespace online::game::modsync {

// bh_host.cpp, once the behaviour engine has loaded its mods (before online starts; none after a title restart): this
// PC's script mods. While armed, the other members hear the new table.
void SetOurMods(std::vector<Mod> mods);

// startup.cpp: with idsync. Off without title update 2. A game with an old HoD proxy beside it runs no script mods (this engine
// stays off, and the proxy doesn't attach to OpenHoD): its table is empty, so the others are told which mods it lacks.
void Arm(bool on);
void Disarm();

// chsync.cpp's roster hook, beside idsync's and before its own chapter table on the same reliable lane: chsync holds a
// sender's messages until its chapter table came, so its mod table is here too by then. False: not all of it went out (chsync
// sends again at the next roster change).
bool SendTablesTo(uint32_t vaddr);
// chsync's roster hook: a member gone.
void Forget(uint32_t vaddr);
// Its whole mod table is here (or none is expected: this is off).
bool TablesHere(uint32_t vaddr);

// A tag of member `vaddr`'s (the sender's number of a mod) as ours. False: the mod isn't here, or nothing says which it is.
// message: the players are told once when it is missing, as for the records.
bool FromMember(uint32_t vaddr, uint16_t tag, uint16_t* local, bool message);
// Member `vaddr` has our mod `tag` with a character of this layout. True while this is off.
bool SameLayout(uint32_t vaddr, uint16_t tag, uint64_t layout);

// The engine's hod.net.send (a message of our mod `tag` went out): the players hear which members don't have the mod.
void OnModSend(uint16_t tag);

}  // namespace online::game::modsync
