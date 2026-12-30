// OpenHoD online: characters and items synced by UUID, the game side (idsync.h for the rules; idsync_game.cpp).
#pragma once

#include <cstdint>
#include <functional>
#include <set>

#include "idsync.h"

namespace online::game::idsync {

// startup.cpp: with chsync (title update 2 builds only).
void Arm(bool title_update);
void Disarm();

// chsync.cpp's roster hook, right before it sends its chapter table to `vaddr`: our id tables go first on the same
// reliable lane, so a member whose chapter table is here has our id tables too (chsync holds a sender's messages
// until its chapter table came).
void SendTablesTo(uint32_t vaddr);
// chsync's roster hook: a member gone.
void Forget(uint32_t vaddr);
// Both its id tables are here (or none is expected: this is off).
bool TablesHere(uint32_t vaddr);
// chsync's leave hook: the member left the room (it may still be online): what its character was means nothing now.
void LeftRoom(uint32_t vaddr);
// Member `vaddr` plays a character that isn't installed here and is shown as one of the game's (hod/chars/notinstalled.h);
// ... and hasn't got the one this PC's player plays. One notice said so (modsync says nothing of its scripts then).
bool ShowsStandIn(uint32_t vaddr);
bool LacksOurCharacter(uint32_t vaddr);
// chsync's dispatch tap, on a stage start from `host`: an online member whose character nobody can name here (no UUID; its
// last character message was dropped, so this PC has no lobby entry with it) while the host has it (so the host seated
// them) -> true, *vaddr = that member. The start is refused.
bool UnplayableIn(const std::set<uint32_t>& online, uint32_t host, uint32_t* vaddr);

// chsync's dispatch tap: the message has a character or item number (so a sender with no tables yet is held).
bool Carries(uint32_t type, const uint8_t* data, uint32_t len);
// chsync's dispatch tap, once the sender's tables are here: its numbers become ours in place. True = the game must
// not get the message (a character with no UUID that isn't here; a chest item not installed here). A character with a UUID
// that isn't installed here gets its stand-in number. `guest` = the message's
// guest address: a type 5 sub-op 0/1/4 with the character tail (hod/net/char_tail.h) gets its +2 byte from the mapped
// tail, the wide run id kept for it (hod/chars/current.h PutWideByte) for the ported receivers.
// `sender` = the game's member id: a guest's pick or join with a character not installed here is answered when this PC is
// the host (hod/net/pick_answer.h: the guest's page waits for the answer); a guest only drops it.
bool OnDispatch(uint8_t sender, uint32_t vaddr, uint32_t type, uint8_t* data, uint32_t len, uint32_t guest);
// nettap's dispatch tap, before chsync and whether or not idsync is armed: what was kept for an earlier message in the
// same buffer is forgotten. True = the game must not get the message (not armed, and its character's number means
// nothing here).
bool OnArrive(uint8_t sender, uint32_t type, const uint8_t* data, uint32_t len, uint32_t guest);
// nettap's send tap: the members that haven't got a character or item we send are named in a notice (once each).
void OnSend(uint32_t type, const uint8_t* data, uint32_t len);

// The seams for later rows:
//   - characters (T-recomp-fork-chars-unlimited-table, built): hod::chars::Roster (idsync_chars.h): every installed
//     character is in the table with a run id of this PC's own; our table lists them all and is sent again to every
//     member when a rebuild changes it. SetResolver(Content::kCharacter, ...) overrides UUID -> number only.
//   - ItemToLocal: for a later port that must map an item number outside a game message (the loadout message,
//     T-recomp-fork-moveslots-net, carries u32 ids that OnDispatch rewrites in place, as the other fields).
using Resolver = std::function<bool(const Uuid&, uint32_t*)>;
void SetResolver(Content c, Resolver fn);  // nullptr: back to the default (items: the registry; characters: hod::chars)
// A sender's item number as ours (vaddr = the sender). False: not installed here (the slot gets the game's empty
// value, EmptyLoadoutValue); *ours = theirs when neither side has a UUID for it.
bool ItemToLocal(uint32_t vaddr, uint32_t theirs, uint32_t* ours);

}  // namespace online::game::idsync
