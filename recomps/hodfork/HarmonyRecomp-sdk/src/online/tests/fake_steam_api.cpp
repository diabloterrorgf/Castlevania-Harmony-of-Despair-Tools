// A stand-in for Valve's libsteam_api.so / steam_api64.dll (test_link_steam.cpp on Linux, linux_tests.txt; test_steam_relay.cpp): the flat functions link_steam.cpp
// calls, with one signed-in player, lobbies in this process and P2P connections to that player himself. It talks to no
// Steam. The callback structs are declared as Valve's headers declare them (pack 8 on Windows, else 4), so a wrong offset in
// link_steam.cpp shows. Everything runs on the test's one thread.
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <map>
#include <set>
#include <string>
#include <vector>

#include <steam/isteamnetworkingsockets.h>
#include <steam/steamnetworkingtypes.h>

#if defined(_WIN32)
#define FAKE extern "C" __declspec(dllexport)
// (link_steam.cpp sets it with SetEnvironmentVariableW, which getenv does not see)
extern "C" __declspec(dllimport) unsigned long __stdcall GetEnvironmentVariableA(const char*, char*, unsigned long);
static bool HasAppId() { return GetEnvironmentVariableA("SteamAppId", nullptr, 0) != 0; }
#else
#define FAKE extern "C" __attribute__((visibility("default")))
static bool HasAppId() { return std::getenv("SteamAppId") != nullptr; }
#endif

namespace {

constexpr uint64_t kMe = 0x0110000100000001ull;  // an individual account in the public universe
constexpr int kPipe = 5;

#if defined(_WIN32)
#pragma pack(push, 8)  // (VALVE_CALLBACK_PACK_LARGE)
#else
#pragma pack(push, 4)  // (VALVE_CALLBACK_PACK_SMALL)
#endif
struct LobbyCreated {
  int result;
  uint64_t lobby;
};
struct LobbyEnter {
  uint64_t lobby;
  uint32_t permissions;
  bool locked;
  uint32_t response;
};
struct CallCompleted {
  uint64_t call;
  int callback;
  uint32_t size;
};
struct Message {
  int32_t user;
  int callback;
  uint8_t* param;
  int size;
};
#pragma pack(pop)
#if defined(_WIN32)
static_assert(sizeof(LobbyCreated) == 16 && sizeof(LobbyEnter) == 24 && sizeof(Message) == 24);
#else
static_assert(sizeof(LobbyCreated) == 12 && sizeof(LobbyEnter) == 20 && sizeof(Message) == 20);
#endif

struct Posted {
  int callback;
  std::vector<uint8_t> bytes;
};
std::deque<Posted> g_posted;
std::map<uint64_t, Posted> g_results;  // a finished call's answer
std::map<uint64_t, std::map<std::string, std::string>> g_lobbies;
std::set<uint64_t> g_mine;
uint64_t g_next_call = 100, g_next_lobby = 0x0186000000000001ull;

struct Connection {
  uint32_t peer = 0;
  uint32_t listen = 0;
  int state = k_ESteamNetworkingConnectionState_Connecting;
  void (*changed)(SteamNetConnectionStatusChangedCallback_t*) = nullptr;
};
std::map<uint32_t, Connection> g_connections;
std::deque<SteamNetConnectionStatusChangedCallback_t> g_changes;
std::deque<SteamNetworkingMessage_t*> g_arrived;
uint32_t g_next_connection = 1000;
void (*g_listen_changed)(SteamNetConnectionStatusChangedCallback_t*) = nullptr;
int g_interface;

// The direct route (P2P_Transport_ICE_Enable), for test_steam_relay.cpp. Steam starts with -1 ("user defaults").
constexpr int kNotSeen = -100;
int g_ice = -1;                     // the process-wide value
bool g_refuse_ice = false;          // Steam says no to it
int g_seen[6] = {kNotSeen, kNotSeen, kNotSeen, kNotSeen, kNotSeen, kNotSeen};  // process-wide and own value at the last listen,
                                                                                // connect, accept
int g_listen_ice = kNotSeen;        // what the listen socket hands to its connections
std::map<uint32_t, int> g_own_ice;  // set on one connection
std::map<uint64_t, std::string> g_member_direct;  // lobby -> what we said about ourselves
bool g_mute_said = false;           // Steam does not send it around
std::string g_other_direct;         // what is read about the member we connect to (ourselves, played as the other one)
int g_shutdowns = 0;
std::set<uint64_t> g_friends = {76561190000000007ull};
std::map<uint64_t, uint64_t> g_owner;  // lobby -> its owner, when it isn't us
bool g_refuse_type = false;            // Steam says no to SetLobbyType
std::string g_connect;                 // rich presence "connect": "Join game" for the friends

template <class T>
Posted Post(int callback, const T& value) {
  const auto* p = reinterpret_cast<const uint8_t*>(&value);
  return {callback, {p, p + sizeof(T)}};
}

uint64_t Finish(Posted answer) {
  const uint64_t call = g_next_call++;
  g_posted.push_back(Post(703, CallCompleted{call, answer.callback, static_cast<uint32_t>(answer.bytes.size())}));
  g_results[call] = std::move(answer);
  return call;
}

void Info(uint32_t conn, SteamNetConnectionInfo_t* out) {
  std::memset(static_cast<void*>(out), 0, sizeof(*out));
  const Connection& c = g_connections[conn];
  out->m_identityRemote.SetSteamID64(kMe);
  out->m_hListenSocket = c.listen;
  out->m_eState = static_cast<ESteamNetworkingConnectionState>(c.state);
  std::strcpy(out->m_szConnectionDescription, "fake");
}

void Change(uint32_t conn, int state) {
  Connection& c = g_connections[conn];
  SteamNetConnectionStatusChangedCallback_t e;
  e.m_hConn = conn;
  e.m_eOldState = c.state == state ? k_ESteamNetworkingConnectionState_None : static_cast<ESteamNetworkingConnectionState>(c.state);
  c.state = state;
  Info(conn, &e.m_info);
  g_changes.push_back(e);
}

void (*Changed(const SteamNetworkingConfigValue_t* options, int n))(SteamNetConnectionStatusChangedCallback_t*) {
  for (int i = 0; i < n; ++i)
    if (options[i].m_eValue == k_ESteamNetworkingConfig_Callback_ConnectionStatusChanged)
      return reinterpret_cast<void (*)(SteamNetConnectionStatusChangedCallback_t*)>(options[i].m_val.m_ptr);
  return nullptr;
}

void SeeIce(int* seen, const SteamNetworkingConfigValue_t* options, int n) {
  seen[0] = g_ice, seen[1] = kNotSeen;
  for (int i = 0; i < n; ++i)
    if (options[i].m_eValue == k_ESteamNetworkingConfig_P2P_Transport_ICE_Enable &&
        options[i].m_eDataType == k_ESteamNetworkingConfig_Int32)
      seen[1] = options[i].m_val.m_int32;
}

}  // namespace

// The test's own way in.
FAKE void FakeSteam_RefuseIce(bool refuse) { g_refuse_ice = refuse; }
FAKE int FakeSteam_Seen(int which) { return g_seen[which]; }
FAKE void FakeSteam_SetOtherDirect(const char* value) { g_other_direct = value; }
// What we said in this lobby: 1, 0 or, not at all, -1.
FAKE int FakeSteam_SaidDirect(uint64_t lobby) {
  const auto it = g_member_direct.find(lobby);
  return it == g_member_direct.end() ? -1 : it->second == "1" ? 1 : it->second == "0" ? 0 : -2;
}
FAKE void FakeSteam_MuteSaid(bool mute) { g_mute_said = mute; }
FAKE int FakeSteam_Shutdowns() { return g_shutdowns; }
FAKE void FakeSteam_SetFriend(uint64_t id, bool is) { is ? void(g_friends.insert(id)) : void(g_friends.erase(id)); }
FAKE void FakeSteam_RefuseType(bool refuse) { g_refuse_type = refuse; }
FAKE bool FakeSteam_ShowsLobby() { return !g_connect.empty(); }
// The number friends would join by, 0: none.
FAKE uint64_t FakeSteam_Shown() {
  constexpr char kBefore[] = "+connect_lobby ";
  return g_connect.rfind(kBefore, 0) == 0 ? std::strtoull(g_connect.c_str() + sizeof(kBefore) - 1, nullptr, 10) : 0;
}
FAKE bool FakeSteam_InLobby(uint64_t lobby) { return g_mine.count(lobby) != 0; }
// Somebody else's lobby.
FAKE uint64_t FakeSteam_MakeLobby(uint64_t owner) {
  const uint64_t lobby = g_next_lobby++;
  g_owner[lobby] = owner, g_lobbies[lobby]["game"] = "hod";
  return lobby;
}

FAKE int SteamAPI_InitFlat(char* error) { return error[0] = 0, HasAppId() ? 0 : 1; }
FAKE void SteamAPI_Shutdown() { g_ice = -1, ++g_shutdowns; }
FAKE int SteamAPI_GetHSteamPipe() { return kPipe; }
FAKE void SteamAPI_ManualDispatch_Init() {}
FAKE void SteamAPI_ManualDispatch_RunFrame(int) {}
FAKE bool SteamAPI_ManualDispatch_GetNextCallback(int pipe, Message* out) {
  if (pipe != kPipe || g_posted.empty()) return false;
  *out = Message{1, g_posted.front().callback, g_posted.front().bytes.data(), static_cast<int>(g_posted.front().bytes.size())};
  return true;
}
FAKE void SteamAPI_ManualDispatch_FreeLastCallback(int) { g_posted.pop_front(); }
FAKE bool SteamAPI_ManualDispatch_GetAPICallResult(int, uint64_t call, void* out, int size, int callback, bool* failed) {
  const auto it = g_results.find(call);
  if (it == g_results.end() || it->second.callback != callback || size < static_cast<int>(it->second.bytes.size())) return false;
  std::memcpy(out, it->second.bytes.data(), it->second.bytes.size());
  *failed = false;
  g_results.erase(it);
  return true;
}

// (an older version of each beside the newest: the newest has to be taken)
#define ACCESSOR(name, old_version, version)                    \
  FAKE void* SteamAPI_##name##_v##old_version() { std::abort(); } \
  FAKE void* SteamAPI_##name##_v##version() { return &g_interface; }
ACCESSOR(SteamNetworkingSockets_SteamAPI, 009, 013)
ACCESSOR(SteamNetworkingUtils_SteamAPI, 003, 004)
ACCESSOR(SteamMatchmaking, 008, 009)
ACCESSOR(SteamUser, 021, 023)
ACCESSOR(SteamFriends, 017, 018)

FAKE uint64_t SteamAPI_ISteamUser_GetSteamID(void*) { return kMe; }
FAKE bool SteamAPI_ISteamUser_BLoggedOn(void*) { return true; }
FAKE const char* SteamAPI_ISteamFriends_GetPersonaName(void*) { return "Tester"; }
FAKE const char* SteamAPI_ISteamFriends_GetFriendPersonaName(void*, uint64_t) { return "Friend"; }
FAKE bool SteamAPI_ISteamFriends_HasFriend(void*, uint64_t id, int flags) { return flags == 0x04 && g_friends.count(id) != 0; }
FAKE bool SteamAPI_ISteamFriends_SetRichPresence(void*, const char* key, const char* value) {
  if (std::strcmp(key, "connect") == 0) g_connect = value ? value : "";
  return true;
}
FAKE void SteamAPI_ISteamFriends_ClearRichPresence(void*) { g_connect.clear(); }

FAKE uint64_t SteamAPI_ISteamMatchmaking_CreateLobby(void*, int, int) {
  const uint64_t lobby = g_next_lobby++;
  g_lobbies[lobby], g_mine.insert(lobby);
  return Finish(Post(513, LobbyCreated{1, lobby}));
}
FAKE uint64_t SteamAPI_ISteamMatchmaking_JoinLobby(void*, uint64_t lobby) {
  const bool there = g_lobbies.count(lobby) != 0;
  if (there) g_mine.insert(lobby);
  return Finish(Post(504, LobbyEnter{lobby, 0, false, there ? 1u : 2u}));
}
FAKE void SteamAPI_ISteamMatchmaking_LeaveLobby(void*, uint64_t lobby) { g_mine.erase(lobby); }
FAKE uint64_t SteamAPI_ISteamMatchmaking_GetLobbyOwner(void*, uint64_t lobby) { return g_owner.count(lobby) ? g_owner[lobby] : g_lobbies.count(lobby) ? kMe : 0; }
FAKE int SteamAPI_ISteamMatchmaking_GetNumLobbyMembers(void*, uint64_t lobby) { return static_cast<int>(g_mine.count(lobby)); }
FAKE uint64_t SteamAPI_ISteamMatchmaking_GetLobbyMemberByIndex(void*, uint64_t, int) { return kMe; }
FAKE bool SteamAPI_ISteamMatchmaking_SetLobbyData(void*, uint64_t lobby, const char* key, const char* value) {
  return g_lobbies[lobby][key] = value, true;
}
FAKE const char* SteamAPI_ISteamMatchmaking_GetLobbyData(void*, uint64_t lobby, const char* key) { return g_lobbies[lobby][key].c_str(); }
FAKE bool SteamAPI_ISteamMatchmaking_SetLobbyType(void*, uint64_t lobby, int type) {
  if (!g_mine.count(lobby) || g_refuse_type) return false;
  return g_lobbies[lobby]["(type)"] = std::to_string(type), true;
}
FAKE bool SteamAPI_ISteamMatchmaking_InviteUserToLobby(void*, uint64_t, uint64_t) { return true; }

FAKE void SteamAPI_ISteamMatchmaking_SetLobbyMemberData(void*, uint64_t lobby, const char* key, const char* value) {
  if (!g_mine.count(lobby) || std::strcmp(key, "direct") != 0) return;
  g_member_direct[lobby] = value;
  struct { uint64_t lobby, member; uint8_t ok; } said{lobby, kMe, 1};
  if (!g_mute_said) g_posted.push_back(Post(505, said));
}
FAKE const char* SteamAPI_ISteamMatchmaking_GetLobbyMemberData(void*, uint64_t lobby, uint64_t who, const char* key) {
  if (!g_mine.count(lobby) || std::strcmp(key, "direct") != 0) return "";  // (only who is in the lobby reads it)
  const auto owner = g_owner.find(lobby);
  return who == kMe || (owner != g_owner.end() && owner->second == who) ? g_other_direct.c_str() : "";
}

FAKE SteamNetworkingMessage_t* SteamAPI_ISteamNetworkingUtils_AllocateMessage(void*, int size) {
  auto* m = static_cast<SteamNetworkingMessage_t*>(std::calloc(1, sizeof(SteamNetworkingMessage_t)));
  m->m_pData = std::calloc(1, size ? static_cast<size_t>(size) : 1);
  m->m_cbSize = size;
  m->m_pfnRelease = [](SteamNetworkingMessage_t* it) { std::free(it->m_pData), std::free(static_cast<void*>(it)); };
  return m;
}
FAKE void SteamAPI_ISteamNetworkingUtils_InitRelayNetworkAccess(void*) {}
FAKE bool SteamAPI_ISteamNetworkingUtils_SetGlobalConfigValueInt32(void*, ESteamNetworkingConfigValue which, int32_t value) {
  if (which != k_ESteamNetworkingConfig_P2P_Transport_ICE_Enable || g_refuse_ice) return false;
  return g_ice = value, true;
}
FAKE bool SteamAPI_ISteamNetworkingUtils_SetConnectionConfigValueInt32(void*, uint32_t conn, ESteamNetworkingConfigValue which,
                                                                       int32_t value) {
  if (which != k_ESteamNetworkingConfig_P2P_Transport_ICE_Enable) return false;
  return g_own_ice[conn] = value, true;
}
FAKE int64_t SteamAPI_ISteamNetworkingUtils_GetLocalTimestamp(void*) { return 1000; }

FAKE uint32_t SteamAPI_ISteamNetworkingSockets_CreateListenSocketP2P(void*, int port, int n, const SteamNetworkingConfigValue_t* o) {
  g_listen_changed = Changed(o, n);
  SeeIce(&g_seen[0], o, n);
  g_listen_ice = g_seen[1];
  return port == 0 ? 77 : 0;
}
FAKE uint32_t SteamAPI_ISteamNetworkingSockets_ConnectP2P(void*, const SteamNetworkingIdentity* to, int, int n,
                                                          const SteamNetworkingConfigValue_t* o) {
  SeeIce(&g_seen[2], o, n);
  if (to->GetSteamID64() != kMe) return 0;
  const uint32_t out = g_next_connection++, in = g_next_connection++;
  g_connections[out] = {in, 0, k_ESteamNetworkingConnectionState_Connecting, Changed(o, n)};
  g_connections[in] = {out, 77, k_ESteamNetworkingConnectionState_Connecting, g_listen_changed};
  Change(in, k_ESteamNetworkingConnectionState_Connecting);
  return out;
}
FAKE int SteamAPI_ISteamNetworkingSockets_AcceptConnection(void*, uint32_t conn) {
  g_seen[4] = g_ice;
  g_seen[5] = g_own_ice.count(conn) ? g_own_ice[conn] : g_listen_ice;
  Change(conn, k_ESteamNetworkingConnectionState_Connected);
  Change(g_connections[conn].peer, k_ESteamNetworkingConnectionState_Connected);
  return 1;
}
FAKE bool SteamAPI_ISteamNetworkingSockets_CloseConnection(void*, uint32_t conn, int, const char*, bool) {
  const auto it = g_connections.find(conn);
  if (it == g_connections.end()) return false;
  const uint32_t peer = it->second.peer;
  g_connections.erase(it);
  if (g_connections.count(peer)) Change(peer, k_ESteamNetworkingConnectionState_ClosedByPeer);
  return true;
}
FAKE bool SteamAPI_ISteamNetworkingSockets_CloseListenSocket(void*, uint32_t) { return true; }
FAKE void SteamAPI_ISteamNetworkingSockets_SendMessages(void*, int n, SteamNetworkingMessage_t** all, int64_t* results, bool) {
  for (int i = 0; i < n; ++i) {
    const auto it = g_connections.find(all[i]->m_conn);
    if (it == g_connections.end()) {
      results[i] = -3, all[i]->Release();
      continue;
    }
    results[i] = 1 + i;
    all[i]->m_conn = it->second.peer;
    g_arrived.push_back(all[i]);
  }
}
FAKE int SteamAPI_ISteamNetworkingSockets_ReceiveMessagesOnPollGroup(void*, uint32_t, SteamNetworkingMessage_t** out, int max) {
  int n = 0;
  for (; n < max && !g_arrived.empty(); ++n) out[n] = g_arrived.front(), g_arrived.pop_front();
  return n;
}
FAKE bool SteamAPI_ISteamNetworkingSockets_GetConnectionInfo(void*, uint32_t conn, SteamNetConnectionInfo_t* out) {
  if (!g_connections.count(conn)) return false;
  Info(conn, out);
  return true;
}
FAKE int SteamAPI_ISteamNetworkingSockets_GetConnectionRealTimeStatus(void*, uint32_t, SteamNetConnectionRealTimeStatus_t* s, int n,
                                                                      SteamNetConnectionRealTimeLaneStatus_t* lanes) {
  std::memset(static_cast<void*>(s), 0, sizeof(*s));
  if (n) std::memset(static_cast<void*>(lanes), 0, sizeof(*lanes) * static_cast<size_t>(n));
  s->m_nPing = 1;
  return 1;
}
FAKE uint32_t SteamAPI_ISteamNetworkingSockets_CreatePollGroup(void*) { return 9; }
FAKE bool SteamAPI_ISteamNetworkingSockets_DestroyPollGroup(void*, uint32_t) { return true; }
FAKE bool SteamAPI_ISteamNetworkingSockets_SetConnectionPollGroup(void*, uint32_t, uint32_t) { return true; }
FAKE int SteamAPI_ISteamNetworkingSockets_ConfigureConnectionLanes(void*, uint32_t, int, const int*, const uint16_t*) { return 1; }
FAKE void SteamAPI_ISteamNetworkingSockets_RunCallbacks(void*) {
  while (!g_changes.empty()) {
    auto e = g_changes.front();
    g_changes.pop_front();
    const auto it = g_connections.find(e.m_hConn);
    if (it != g_connections.end() && it->second.changed) it->second.changed(&e);
  }
}
