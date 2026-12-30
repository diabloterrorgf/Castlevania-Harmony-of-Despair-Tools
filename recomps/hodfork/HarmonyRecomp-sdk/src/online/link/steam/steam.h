// OpenHoD online (F7.3): the Steam backend (docs/research/F7_ONLINE.md §4, §5, §8 in the HoD Tools repo).
//
// steam_api64.dll (Valve's Steamworks redistributable, shipped beside the exe) is loaded only when a Steam online
// mode starts; offline never needs it. Every call goes through the DLL's flat C exports, found by name with
// GetProcAddress. On Linux the library is libsteam_api.so. The types come from GameNetworkingSockets' public headers (same ISteamNetworkingSockets API,
// BSD-3), so no Steamworks SDK header is needed.
//
//   * App id 480, as the user decided (RECOMP_FORK_PLAN.md §6). steam_appid.txt beside the exe says so; Start()
//     also sets SteamAppId=480 in its own environment when nothing set it.
//   * Steam callbacks use manual dispatch (SteamAPI_ManualDispatch_*). Nothing calls SteamAPI_RunCallbacks.
//   * Connections: CreateListenSocketP2P / ConnectP2P on virtual port 0, through Valve's SDR relays. Every packet
//     is encrypted and the peer is authenticated by Steam's certificates. Nothing here ever sets
//     k_ESteamNetworkingConfig_Unencrypted or IP_AllowWithoutAuth.
//   * Relay only: Start() turns Steam's direct route (ICE) off before any listen or connect, so no player's IP address
//     reaches another player. If Steam refuses, Start() fails. The exception is the player's own choice (SetAllowDirect): then
//     the connections to players of our room who made it too may take the direct route, and only those see the address.
//     Between guest and host each one's choice is lobby member data ("direct" = "1" or "0"), between guests the host's word (mesh.h). GetInfo().relayed says which way a link goes.
//   * No IP address or join key ever goes into lobby data: SetLobbyData() accepts only the keys in §8.
//
// Threads: Start, Pump, the lobby calls, CreateSteamLink, Link::Poll/Listen/Connect/Close/Shutdown and Shutdown run
// on one thread (the online pump thread). Link::Send and Link::GetInfo may be called from any thread.

#pragma once

#include <cstdint>
#include <functional>
#include <memory>
#include <string>
#include <vector>

#include "../link.h"

namespace online::link::steam {

constexpr uint32_t kAppId = 480;

enum class LobbyType : int { kPrivate = 0, kFriendsOnly = 1, kPublic = 2, kInvisible = 3 };

struct SteamEvent {
  enum class Type : uint8_t {
    kLobbyCreated,        // our CreateLobby() worked: lobby = the new lobby (we are in it, as owner)
    kLobbyCreateFailed,   // result = EResult
    kLobbyEntered,        // our JoinLobby() worked: lobby, user = its owner
    kLobbyEnterFailed,    // result = EChatRoomEnterResponse (or 0 when the call itself failed)
    kLobbyMemberChanged,  // someone entered or left our lobby: user, flags = EChatMemberStateChange bits
    kInviteAccepted,      // the player accepted a lobby invite in Steam's UI: lobby, user = the friend
    kJoinRequested,       // the player chose "Join game" on a friend: user = the friend, text = connect string
  };
  Type type = Type::kLobbyCreateFailed;
  uint64_t lobby = 0;
  uint64_t user = 0;
  int result = 0;
  uint32_t flags = 0;
  std::string text;
};

// The flags of kLobbyMemberChanged (EChatMemberStateChange).
constexpr uint32_t kMemberEntered = 0x0001;
constexpr uint32_t kMemberLeft = 0x0002;
constexpr uint32_t kMemberDisconnected = 0x0004;
constexpr uint32_t kMemberKicked = 0x0008;
constexpr uint32_t kMemberBanned = 0x0010;

// Loads steam_api64.dll / libsteam_api.so (from `dll_path`, or beside the exe when empty), initialises Steam (SteamAPI_InitFlat),
// turns on manual dispatch, turns direct connections off and starts relay network access. Fails with a readable error when
// the DLL is missing, Steam is not running or not signed in, or direct connections can't be turned off. Once per
// process; true at once when already started.
bool Start(const std::wstring& dll_path, std::string* error);
bool Started();
// The player allows the direct route (above). false until called, and again after Shutdown(). Before the lobby is made or
// joined, since that is when the choice is told to the others. With true, kLobbyEntered comes up to 2 s later: once Steam has
// sent the choice around.
void SetAllowDirect(bool allow);
// Who may have the direct route when they call us, that is who is in our room AND allows it too: asked for each incoming connection
// (only when we allow it), before it is accepted, on the thread that polls the link. None set (as after each Start): nobody.
// A connection we make asks for it by its address (CreateSteamLink).
void SetRouteCheck(std::function<bool(uint64_t steam_id)> check);

// Whether this member of the lobby we are in says there that they allow the direct route.
bool SaysDirect(uint64_t steam_id);

uint64_t MySteamId();
std::string PersonaName();
std::string FriendName(uint64_t steam_id);
bool IsFriend(uint64_t steam_id);  // on this account's friends list (not an open request, not blocked)

// Runs one manual-dispatch frame and drains Steam's callbacks into the event queue. SteamLink::Poll calls it, so a
// pump thread that polls the link does not need to call it as well.
void Pump();
// Moves the queued events out (appends).
void TakeEvents(std::vector<SteamEvent>* events);

// Lobby calls. CreateLobby / JoinLobby answer later with kLobbyCreated(-Failed) / kLobbyEntered(-Failed); a failed
// event's result is -1 when the call itself failed. One call at a time (refused while one is on its way). We are in
// one lobby at most: a create or join that succeeds leaves the lobby we were in. LeaveLobby also drops a call on
// its way (its lobby is left when it arrives, with no event).
bool CreateLobby(LobbyType type, int max_members, std::string* error);
bool JoinLobby(uint64_t lobby, std::string* error);
bool LobbyCallPending();
void LeaveLobby();
uint64_t CurrentLobby();
uint64_t LobbyOwner(uint64_t lobby);
void LobbyMembers(uint64_t lobby, std::vector<uint64_t>* members);
// Only the keys of F7_ONLINE.md §8: game, hodfork, build, modset. Any other key is refused (false), so an IP
// address or join key can never reach lobby data. Owner only (Steam refuses it for others).
bool SetLobbyData(const std::string& key, const std::string& value);
// That rule.
inline bool LobbyDataAllowed(const std::string& key) {
  return key == "game" || key == "hodfork" || key == "build" || key == "modset";
}
std::string GetLobbyData(uint64_t lobby, const std::string& key);
// Who can join the lobby we own from now on. False when Steam refuses it, or its library is too old to have the call.
bool SetLobbyType(LobbyType type);
bool InviteToLobby(uint64_t friend_id);
// Rich presence "connect" = "+connect_lobby <lobby>", so friends see "Join game"; 0 (as after each Start) clears it. It holds the
// lobby's number, for everybody on the friends list to read. We needn't be in that lobby (a guest has left it).
void SetShowLobby(uint64_t lobby);

// The Steam link (one per process). Needs Start(). Connect() takes "steam:<SteamID64>" or the decimal SteamID64; with
// "+direct" behind it the other player allows the direct route, which the connection then gets if we allow it too.
std::unique_ptr<Link> CreateSteamLink(std::string* error);

// Leaves the lobby, clears rich presence and shuts Steam down. Destroy the link first: while a Steam link exists
// this does nothing and returns false.
bool Shutdown();

}  // namespace online::link::steam
