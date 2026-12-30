// OpenHoD online: chapters synced by UUID, the game side (chsync.h for the rules; chsync_game.cpp).
#pragma once

#include <cstdint>
#include <optional>
#include <string>
#include <vector>

#include "../../hod/ids/uuid.h"
#include "../../hod/ports/chapter_unlocks.h"
#include "lobby.h"

namespace online::game::chsync {

// startup.cpp: after side::Enable() (title update 2 builds only: the net hooks are compiled in only there), and at
// shutdown before side::Disable().
void Arm(bool title_update);
void Disarm();

// nettap.cpp, the dispatch tap (before R1's): `data` is the received message's guest address. Translates its chapter
// in place; true = the game must not get it now (held until the sender's table comes, or refused).
bool OnDispatch(uint32_t sender_member_id, uint32_t type, uint32_t data, uint32_t len);
// nettap.cpp, the leave hook: messages held for that member id are dropped (ids are reused).
void OnMemberLeft(uint8_t member_id);
// nettap.cpp, the send tap: the host is told which members have not got the chapter it sends (a notice once each).
void OnSend(uint32_t type, uint32_t data, uint32_t len);

// sessions.cpp: our advertisement gets the UUID of its chapter; found advertisements get our chapter numbers.
// A room whose level isn't installed here is told to the player, on the game's picture too (SetScreen).
void AddToAd(std::vector<lobby::Property>* props);
void Localize(std::vector<lobby::Found>* found);
// A notice over the game's picture, on any thread (the online notices go to the log and HoD Tools only; these are for the player who lacks the level or has another version). Null, the default: only there.
void SetScreen(void (*fn)(const std::string& text));

// desync: a peer's chapter number as ours. kNoTable: no table from that peer yet (it may still come: judge later);
// kMissing: the peer's chapter is not installed here; kDifferent: it is (*ours: our number), but its stage files are another
// version. The lobby keeps such a chapter (unlocks.cpp), so the room stays on the host's level and both are told; it is never
// the same stage (desync_game.cpp), and a member with another version leaves at the start.
enum class PeerChapter : uint8_t { kMapped, kNoTable, kMissing, kDifferent };
PeerChapter PeerToLocal(uint32_t vaddr, uint32_t theirs, uint32_t* ours);
// Whether that member has this chapter of ours in the same version (kMapped); kNoTable, kMissing, kDifferent as above.
PeerChapter PeerHas(uint32_t vaddr, const hod::ids::Uuid& chapter);
// What that member has open, in this PC's chapter numbers; `missing` counts its chapters that aren't installed here. One of
// ours that it hasn't got at all counts as open: the lobby keeps such a chapter too, so the room stays on the host's level,
// both are told, and the member leaves at the start. Nothing: no table from it (or no translation this start).
std::optional<hod::chapters::online::Unlock> PeerOpen(uint32_t vaddr, uint32_t* missing);
// The stage list row the game keeps (gm+4035) as its chapter number (sub_82592710 without the call).
bool RowToNumber(uint32_t row, uint32_t* number);

}  // namespace online::game::chsync

namespace online::game {
// startup.cpp: leave the online game as the Mod Loader's Leave does, with `why` for the Mod Loader's notice.
// (why: for the log; notice: what the player is told, empty: why)
void LeaveOnlineGame(const std::string& why, const std::string& notice = {});
bool LeftOnlineGame();   // it was left (by this, the Mod Loader or its Leave); for the rest of this start
}  // namespace online::game
