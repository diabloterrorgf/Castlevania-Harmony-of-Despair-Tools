// OpenHoD online (F7.4): Steam host and Steam join (docs/research/F7_ONLINE.md §4, §8 in the HoD Tools repo).
//
// steam_api64.dll's calls all run on one thread (link/steam/steam.h), so this module owns a thread that is also the
// online pump: it starts Steam, makes or joins the lobby, starts vnet with a dual link (Steam, plus GNS when the host
// takes IP joiners) in manual-pump mode, then pumps vnet and reads Steam's events until Stop(). Stop() tears the
// mesh, the links and Steam down on that thread.
#pragma once

#include <string>

#include "../mesh/mesh.h"
#include "launch.h"

namespace online::game::steam_session {

// Blocks until online is up (host: lobby made and listening; joiner: lobby entered and the mesh joining) or failed
// (Steam missing, not signed in, the lobby call failed or took over 20 s). On failure Steam is shut down again.
bool Start(const LaunchOptions& launch, const mesh::Admission& admission, std::string* error);
void Stop();
bool Running();
// The Mod Loader's Leave: the pump thread leaves the mesh and the Steam lobby (vnet::LeaveSession, steam calls on
// their own thread).
void RequestLeave();

// Who can join our lobby from now on (a Steam host; done on Steam's thread).
void RequestWho(LobbyKind who);
// Who can join it now: a change Steam refused doesn't count.
LobbyKind Who();

// The room's number (0: in none), for the pipe's state and for showing it. A guest is in Steam's lobby itself only until the host has
// let them in.
uint64_t Lobby();
// Whether this player shows that lobby's number to friends for joining: Discord's Join (src/online/game/discord_game.h) and
// Steam's "Join game". The host does in a friends or public room, a guest only in a public one (the host's word, vnet::RoomOpen): in a
// friends room a guest's friends would be refused, and "Invite only" is told by nobody but the players themselves.
bool Open();

}  // namespace online::game::steam_session
