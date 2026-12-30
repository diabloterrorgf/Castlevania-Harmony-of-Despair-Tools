// OpenHoD online (F7.3): the Steam backend. See steam.h and F7_ONLINE.md §4, §5, §8 (HoD Tools repo).
// Calls steam_api64.dll's flat C exports by name (as the Mod Loader's steamapi.py does), on Linux libsteam_api.so's. The
// struct layouts come from GameNetworkingSockets' public headers, which match Steam's (same API; pack 8 on Windows, 4 on
// Linux).

#include "steam.h"

#if defined(_WIN32) || (defined(__linux__) && !defined(__ANDROID__))

#if defined(_WIN32)
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#else
#include <dlfcn.h>

#include <cstdio>
#include <filesystem>
#include <system_error>
#endif

#include <steam/isteamnetworkingsockets.h>  // types only (SteamNetConnectionStatusChangedCallback_t); no calls
#include <steam/steamnetworkingtypes.h>

#include "../recv_waits.h"

#include <algorithm>
#include <atomic>
#include <charconv>
#include <chrono>
#include <cstdlib>
#include <cstring>
#include <iterator>
#include <mutex>
#include <string_view>
#include <utility>

namespace online::link::steam {
namespace {

// ---- the DLL's flat API -------------------------------------------------------------------------------------

using HSteamPipe = int32_t;
using HSteamUser = int32_t;
using SteamAPICall_t = uint64_t;

// steam_api_common.h: CallbackMsg_t. (Pack 4 ends it 4 bytes earlier: the fields lie the same.)
struct CallbackMsg {
  HSteamUser user;
  int callback;
  uint8_t* param;
  int param_size;
};

// Callback ids and the fields we read (steam_api headers). Only LobbyCreated_t's lobby lies elsewhere with pack 4.
#if defined(VALVE_CALLBACK_PACK_SMALL)
constexpr int kCreatedLobbyAt = 4;
#else
constexpr int kCreatedLobbyAt = 8;
#endif
constexpr int kCbLobbyEnter = 504;             // u64 lobby @0, u32 perms @8, bool locked @12, u32 response @16
constexpr int kCbLobbyDataUpdate = 505;        // u64 lobby @0, u64 member (or the lobby) @8, u8 success @16
constexpr int kCbLobbyChatUpdate = 506;        // u64 lobby @0, u64 changed @8, u64 making @16, u32 flags @24
constexpr int kCbLobbyCreated = 513;           // EResult @0, u64 lobby @kCreatedLobbyAt
constexpr int kCbGameLobbyJoinRequested = 333; // u64 lobby @0, u64 friend @8
constexpr int kCbRichPresenceJoinRequested = 337;  // u64 friend @0, char connect[256] @8
constexpr int kCbApiCallCompleted = 703;       // u64 call @0, int callback @8, u32 size @12
constexpr int kEnterSuccess = 1;               // k_EChatRoomEnterResponseSuccess
constexpr int kResultOk = 1;                   // k_EResultOK

template <typename T>
T Field(const uint8_t* p, int size, int offset) {
  T v{};
  if (p && offset + static_cast<int>(sizeof(T)) <= size) std::memcpy(&v, p + offset, sizeof(T));
  return v;
}

// ---- the library itself, per system -------------------------------------------------------------------------

#if defined(_WIN32)
constexpr char kLibraryName[] = "steam_api64.dll";
using Library = HMODULE;

void* Symbol(Library dll, const char* name) { return reinterpret_cast<void*>(GetProcAddress(dll, name)); }
#else
constexpr char kLibraryName[] = "libsteam_api.so";
using Library = void*;

void* Symbol(Library dll, const char* name) { return dlsym(dll, name); }
#endif

struct Api {
  Library dll = nullptr;
  // core
  int (*InitFlat)(char* err1024) = nullptr;
  void (*ShutdownFn)() = nullptr;
  HSteamPipe (*GetPipe)() = nullptr;
  void (*MdInit)() = nullptr;
  void (*MdRunFrame)(HSteamPipe) = nullptr;
  bool (*MdNext)(HSteamPipe, CallbackMsg*) = nullptr;
  void (*MdFree)(HSteamPipe) = nullptr;
  bool (*MdCallResult)(HSteamPipe, SteamAPICall_t, void*, int, int, bool*) = nullptr;
  // interfaces
  void* sockets = nullptr;
  void* utils = nullptr;
  void* mm = nullptr;
  void* user = nullptr;
  void* friends = nullptr;
  // ISteamUser / ISteamFriends
  uint64_t (*GetSteamID)(void*) = nullptr;
  bool (*LoggedOn)(void*) = nullptr;
  const char* (*GetPersonaName)(void*) = nullptr;
  const char* (*GetFriendPersonaName)(void*, uint64_t) = nullptr;
  bool (*HasFriend)(void*, uint64_t, int) = nullptr;
  bool (*SetRichPresence)(void*, const char*, const char*) = nullptr;
  void (*ClearRichPresence)(void*) = nullptr;
  // ISteamMatchmaking
  SteamAPICall_t (*CreateLobby)(void*, int, int) = nullptr;
  SteamAPICall_t (*JoinLobby)(void*, uint64_t) = nullptr;
  void (*LeaveLobby)(void*, uint64_t) = nullptr;
  uint64_t (*GetLobbyOwner)(void*, uint64_t) = nullptr;
  int (*GetNumLobbyMembers)(void*, uint64_t) = nullptr;
  uint64_t (*GetLobbyMemberByIndex)(void*, uint64_t, int) = nullptr;
  bool (*SetLobbyData)(void*, uint64_t, const char*, const char*) = nullptr;
  const char* (*GetLobbyData)(void*, uint64_t, const char*) = nullptr;
  bool (*InviteUserToLobby)(void*, uint64_t, uint64_t) = nullptr;
  void (*SetLobbyMemberData)(void*, uint64_t, const char*, const char*) = nullptr;
  const char* (*GetLobbyMemberData)(void*, uint64_t, uint64_t, const char*) = nullptr;
  bool (*SetLobbyType)(void*, uint64_t, int) = nullptr;  // (optional)
  // ISteamNetworkingUtils
  SteamNetworkingMessage_t* (*AllocateMessage)(void*, int) = nullptr;
  void (*InitRelayNetworkAccess)(void*) = nullptr;
  bool (*SetGlobalConfigValueInt32)(void*, ESteamNetworkingConfigValue, int32_t) = nullptr;
  bool (*SetConnectionConfigValueInt32)(void*, HSteamNetConnection, ESteamNetworkingConfigValue, int32_t) = nullptr;
  int64_t (*GetLocalTimestamp)(void*) = nullptr;  // may be missing: then no waits are counted
  // ISteamNetworkingSockets
  HSteamListenSocket (*CreateListenSocketP2P)(void*, int, int, const SteamNetworkingConfigValue_t*) = nullptr;
  HSteamNetConnection (*ConnectP2P)(void*, const SteamNetworkingIdentity*, int, int,
                                    const SteamNetworkingConfigValue_t*) = nullptr;
  int (*AcceptConnection)(void*, HSteamNetConnection) = nullptr;
  bool (*CloseConnection)(void*, HSteamNetConnection, int, const char*, bool) = nullptr;
  bool (*CloseListenSocket)(void*, HSteamListenSocket) = nullptr;
  // The 5th argument (bDeleteFailedMessages) is in the DLL's thunk too; without it the library may keep a message
  // whose send failed, and it leaks.
  void (*SendMessages)(void*, int, SteamNetworkingMessage_t**, int64_t*, bool) = nullptr;
  int (*ReceiveMessagesOnPollGroup)(void*, HSteamNetPollGroup, SteamNetworkingMessage_t**, int) = nullptr;
  bool (*GetConnectionInfo)(void*, HSteamNetConnection, SteamNetConnectionInfo_t*) = nullptr;
  int (*GetConnectionRealTimeStatus)(void*, HSteamNetConnection, SteamNetConnectionRealTimeStatus_t*, int,
                                     SteamNetConnectionRealTimeLaneStatus_t*) = nullptr;
  HSteamNetPollGroup (*CreatePollGroup)(void*) = nullptr;
  bool (*DestroyPollGroup)(void*, HSteamNetPollGroup) = nullptr;
  bool (*SetConnectionPollGroup)(void*, HSteamNetConnection, HSteamNetPollGroup) = nullptr;
  int (*ConfigureConnectionLanes)(void*, HSteamNetConnection, int, const int*, const uint16*) = nullptr;
  void (*RunCallbacks)(void*) = nullptr;
};

Api g_api;
std::mutex g_state_mutex;  // the event queue and lobby state below
bool g_started = false;
bool g_direct = false;  // this player allows the direct route (SetAllowDirect)
uint64_t g_show_lobby = 0;  // "Join game" for our friends (SetShowLobby)
std::function<bool(uint64_t)> g_route_check;  // SetRouteCheck
// The lobby we entered, told only once Steam has sent our "direct" choice around: the host reads it when our connection comes.
constexpr auto kDirectSaidTime = std::chrono::seconds(2);  // not in time: the event goes out, that link is relayed
bool g_entered_held = false;
SteamEvent g_entered;
std::chrono::steady_clock::time_point g_entered_until;
HSteamPipe g_pipe = 0;
std::vector<SteamEvent> g_events;
uint64_t g_lobby = 0;
SteamAPICall_t g_pending_call = 0;                // our one CreateLobby / JoinLobby on its way
std::vector<SteamAPICall_t> g_abandoned_calls;    // calls LeaveLobby() dropped: their lobby is left on arrival

// The newest export whose name starts with `prefix` (e.g. "SteamAPI_SteamMatchmaking_v" -> "..._v009"), read from
// the loaded DLL's export table, as steamapi.py's _accessor does. The interface versions differ between SDKs.
#if defined(_WIN32)
void* NewestExport(Library dll, const char* prefix) {
  auto* base = reinterpret_cast<const uint8_t*>(dll);
  auto* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(base);
  auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS*>(base + dos->e_lfanew);
  const auto& dir = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT];
  if (!dir.VirtualAddress) return nullptr;
  auto* exp = reinterpret_cast<const IMAGE_EXPORT_DIRECTORY*>(base + dir.VirtualAddress);
  auto* names = reinterpret_cast<const DWORD*>(base + exp->AddressOfNames);
  const size_t plen = std::strlen(prefix);
  std::string best;
  for (DWORD i = 0; i < exp->NumberOfNames; ++i) {
    const char* name = reinterpret_cast<const char*>(base + names[i]);
    if (std::strncmp(name, prefix, plen) != 0) continue;
    // The versions are zero-padded to three digits, so a string compare finds the newest.
    if (best.empty() || std::strcmp(name, best.c_str()) > 0) best = name;
  }
  return best.empty() ? nullptr : Symbol(dll, best.c_str());
}
#else
// (three digits, as above: asked for from the newest down)
void* NewestExport(Library dll, const char* prefix) {
  for (int version = 999; version > 0; --version) {
    char digits[8];
    std::snprintf(digits, sizeof digits, "%03d", version);
    if (void* fn = Symbol(dll, (std::string(prefix) + digits).c_str())) return fn;
  }
  return nullptr;
}
#endif

template <typename F>
bool Bind(F*& fn, const char* name, std::string* missing) {
  fn = reinterpret_cast<F*>(Symbol(g_api.dll, name));
  if (!fn && missing->empty()) *missing = name;
  return fn != nullptr;
}

bool BindAll(std::string* missing) {
  Api& a = g_api;
  Bind(a.InitFlat, "SteamAPI_InitFlat", missing);
  Bind(a.ShutdownFn, "SteamAPI_Shutdown", missing);
  Bind(a.GetPipe, "SteamAPI_GetHSteamPipe", missing);
  Bind(a.MdInit, "SteamAPI_ManualDispatch_Init", missing);
  Bind(a.MdRunFrame, "SteamAPI_ManualDispatch_RunFrame", missing);
  Bind(a.MdNext, "SteamAPI_ManualDispatch_GetNextCallback", missing);
  Bind(a.MdFree, "SteamAPI_ManualDispatch_FreeLastCallback", missing);
  Bind(a.MdCallResult, "SteamAPI_ManualDispatch_GetAPICallResult", missing);
  Bind(a.GetSteamID, "SteamAPI_ISteamUser_GetSteamID", missing);
  Bind(a.LoggedOn, "SteamAPI_ISteamUser_BLoggedOn", missing);
  Bind(a.GetPersonaName, "SteamAPI_ISteamFriends_GetPersonaName", missing);
  Bind(a.GetFriendPersonaName, "SteamAPI_ISteamFriends_GetFriendPersonaName", missing);
  Bind(a.HasFriend, "SteamAPI_ISteamFriends_HasFriend", missing);
  Bind(a.SetRichPresence, "SteamAPI_ISteamFriends_SetRichPresence", missing);
  Bind(a.ClearRichPresence, "SteamAPI_ISteamFriends_ClearRichPresence", missing);
  Bind(a.CreateLobby, "SteamAPI_ISteamMatchmaking_CreateLobby", missing);
  Bind(a.JoinLobby, "SteamAPI_ISteamMatchmaking_JoinLobby", missing);
  Bind(a.LeaveLobby, "SteamAPI_ISteamMatchmaking_LeaveLobby", missing);
  Bind(a.GetLobbyOwner, "SteamAPI_ISteamMatchmaking_GetLobbyOwner", missing);
  Bind(a.GetNumLobbyMembers, "SteamAPI_ISteamMatchmaking_GetNumLobbyMembers", missing);
  Bind(a.GetLobbyMemberByIndex, "SteamAPI_ISteamMatchmaking_GetLobbyMemberByIndex", missing);
  Bind(a.SetLobbyData, "SteamAPI_ISteamMatchmaking_SetLobbyData", missing);
  Bind(a.GetLobbyData, "SteamAPI_ISteamMatchmaking_GetLobbyData", missing);
  Bind(a.InviteUserToLobby, "SteamAPI_ISteamMatchmaking_InviteUserToLobby", missing);
  Bind(a.SetLobbyMemberData, "SteamAPI_ISteamMatchmaking_SetLobbyMemberData", missing);
  Bind(a.GetLobbyMemberData, "SteamAPI_ISteamMatchmaking_GetLobbyMemberData", missing);
  Bind(a.AllocateMessage, "SteamAPI_ISteamNetworkingUtils_AllocateMessage", missing);
  Bind(a.InitRelayNetworkAccess, "SteamAPI_ISteamNetworkingUtils_InitRelayNetworkAccess", missing);
  Bind(a.SetGlobalConfigValueInt32, "SteamAPI_ISteamNetworkingUtils_SetGlobalConfigValueInt32", missing);
  Bind(a.SetConnectionConfigValueInt32, "SteamAPI_ISteamNetworkingUtils_SetConnectionConfigValueInt32", missing);
  std::string optional;
  Bind(a.GetLocalTimestamp, "SteamAPI_ISteamNetworkingUtils_GetLocalTimestamp", &optional);
  Bind(a.SetLobbyType, "SteamAPI_ISteamMatchmaking_SetLobbyType", &optional);
  Bind(a.CreateListenSocketP2P, "SteamAPI_ISteamNetworkingSockets_CreateListenSocketP2P", missing);
  Bind(a.ConnectP2P, "SteamAPI_ISteamNetworkingSockets_ConnectP2P", missing);
  Bind(a.AcceptConnection, "SteamAPI_ISteamNetworkingSockets_AcceptConnection", missing);
  Bind(a.CloseConnection, "SteamAPI_ISteamNetworkingSockets_CloseConnection", missing);
  Bind(a.CloseListenSocket, "SteamAPI_ISteamNetworkingSockets_CloseListenSocket", missing);
  Bind(a.SendMessages, "SteamAPI_ISteamNetworkingSockets_SendMessages", missing);
  Bind(a.ReceiveMessagesOnPollGroup, "SteamAPI_ISteamNetworkingSockets_ReceiveMessagesOnPollGroup", missing);
  Bind(a.GetConnectionInfo, "SteamAPI_ISteamNetworkingSockets_GetConnectionInfo", missing);
  Bind(a.GetConnectionRealTimeStatus, "SteamAPI_ISteamNetworkingSockets_GetConnectionRealTimeStatus", missing);
  Bind(a.CreatePollGroup, "SteamAPI_ISteamNetworkingSockets_CreatePollGroup", missing);
  Bind(a.DestroyPollGroup, "SteamAPI_ISteamNetworkingSockets_DestroyPollGroup", missing);
  Bind(a.SetConnectionPollGroup, "SteamAPI_ISteamNetworkingSockets_SetConnectionPollGroup", missing);
  Bind(a.ConfigureConnectionLanes, "SteamAPI_ISteamNetworkingSockets_ConfigureConnectionLanes", missing);
  Bind(a.RunCallbacks, "SteamAPI_ISteamNetworkingSockets_RunCallbacks", missing);
  return missing->empty();
}

void* Interface(const char* prefix, std::string* missing) {
  using Accessor = void* (*)();
  auto fn = reinterpret_cast<Accessor>(NewestExport(g_api.dll, prefix));
  void* p = fn ? fn() : nullptr;
  if (!p && missing->empty()) *missing = std::string(prefix) + "*";
  return p;
}

void Queue(SteamEvent e) {
  std::lock_guard lock(g_state_mutex);
  g_events.push_back(std::move(e));
}

// ---- the direct route ---------------------------------------------------------------------------------------
//
// Steam's direct route (ICE) shows each end the other's internet address. It is off for the process and on the listen
// socket, always. A single connection gets it only when this player allows it AND the other one says that they do, too (in our
// lobby, or by the host's word: whoever connects or answers SetRouteCheck knows it): Steam's own rule (a route only when both ends ask for it) would still hand our address to a player who has it off.

constexpr char kMemberDirectKey[] = "direct";

constexpr std::string_view kDirectMark = "+direct";  // behind the address of a player who allows it

int32_t IceFor(bool they_allow) {
  return g_direct && they_allow ? k_nSteamNetworkingConfig_P2P_Transport_ICE_Enable_All
                                : k_nSteamNetworkingConfig_P2P_Transport_ICE_Enable_Disable;
}

// ---- the link -----------------------------------------------------------------------------------------------

constexpr int kNumLanes = 2;
constexpr int kLanePriorities[kNumLanes] = {0, 1};  // lower number = served first: game before control
constexpr uint16 kLaneWeights[kNumLanes] = {1, 1};

class SteamLink;
std::mutex g_link_mutex;
SteamLink* g_link = nullptr;

void OnStatusChanged(SteamNetConnectionStatusChangedCallback_t* info);

class SteamLink final : public Link {
 public:
  SteamLink() {
    poll_group_ = g_api.CreatePollGroup(g_api.sockets);
    std::lock_guard lock(g_link_mutex);
    g_link = this;
  }
  ~SteamLink() override {
    Shutdown();
    std::lock_guard lock(g_link_mutex);
    if (g_link == this) g_link = nullptr;
  }

  Kind kind() const override { return Kind::kSteam; }
  bool has_poll_group() const { return poll_group_ != k_HSteamNetPollGroup_Invalid; }

  // Steam: virtual port 0 always; `port` is not used (there is no UDP port).
  bool Listen(uint16_t /*port*/, std::string* error) override {
    if (listen_socket_ != k_HSteamListenSocket_Invalid) return true;
    const SteamNetworkingConfigValue_t opts[] = {StatusOption(), RouteOption(k_nSteamNetworkingConfig_P2P_Transport_ICE_Enable_Disable)};
    listen_socket_ = g_api.CreateListenSocketP2P(g_api.sockets, 0, static_cast<int>(std::size(opts)), opts);
    if (listen_socket_ == k_HSteamListenSocket_Invalid) {
      if (error) *error = "cannot listen for Steam P2P connections";
      return false;
    }
    return true;
  }

  uint16_t ListenPort() const override { return 0; }

  ConnId Connect(const std::string& address, std::string* error) override {
    const bool they_allow = address.ends_with(kDirectMark);
    const uint64_t id = ParseSteamId(they_allow ? address.substr(0, address.size() - kDirectMark.size()) : address);
    if (id == 0) {
      if (error) *error = "not a SteamID64: " + address;
      return kNoConn;
    }
    SteamNetworkingIdentity remote;
    remote.Clear();
    remote.SetSteamID64(id);
    const SteamNetworkingConfigValue_t opts[] = {StatusOption(), RouteOption(IceFor(they_allow))};
    HSteamNetConnection conn = g_api.ConnectP2P(g_api.sockets, &remote, 0, static_cast<int>(std::size(opts)), opts);
    if (conn == k_HSteamNetConnection_Invalid) {
      if (error) *error = "cannot connect to steam:" + std::to_string(id);
      return kNoConn;
    }
    if (!Prepare(conn)) {
      if (error) *error = "cannot set up lanes for steam:" + std::to_string(id);
      return kNoConn;
    }
    return conn;
  }

  bool Send(ConnId conn, Lane lane, const void* data, size_t size) override {
    SteamNetworkingMessage_t* msg = g_api.AllocateMessage(g_api.utils, static_cast<int>(size));
    if (!msg) return false;
    if (size) std::memcpy(msg->m_pData, data, size);
    msg->m_conn = conn;
    msg->m_idxLane = static_cast<uint16>(lane);
    msg->m_nFlags = lane == Lane::kGame ? k_nSteamNetworkingSend_UnreliableNoNagle : k_nSteamNetworkingSend_Reliable;
    int64_t result = 0;
    g_api.SendMessages(g_api.sockets, 1, &msg, &result, true);  // takes ownership of msg, also when the send fails
    return result > 0;
  }

  void Close(ConnId conn, int reason, const char* why) override {
    // Linger: a reliable message sent just before (a refusal) still reaches the peer.
    g_api.CloseConnection(g_api.sockets, conn, reason, why, true);
    std::lock_guard lock(mutex_);
    conns_.erase(std::remove(conns_.begin(), conns_.end(), conn), conns_.end());
    waits_.Close(conn);
    events_.push_back(Event{Event::Type::kClosed, conn, reason, why ? why : ""});
  }

  void Poll(std::vector<Event>* events, std::vector<Message>* messages) override {
    Pump();                               // lobby and friends callbacks (manual dispatch)
    g_api.RunCallbacks(g_api.sockets);    // connection-status callbacks (OnStatusChanged)
    // Read what arrived before freeing connections the peer closed (CloseConnection purges unread messages).
    if (messages) Receive(messages);
    std::vector<HSteamNetConnection> to_free;
    {
      std::lock_guard lock(mutex_);
      to_free.swap(closed_by_peer_);
      if (events) events->insert(events->end(), events_.begin(), events_.end());
      events_.clear();
    }
    for (auto c : to_free) g_api.CloseConnection(g_api.sockets, c, 0, nullptr, false);
  }

  bool GetInfo(ConnId conn, Info* out) const override {
    SteamNetConnectionInfo_t info;
    if (!g_api.GetConnectionInfo(g_api.sockets, conn, &info)) return false;
    out->connected = info.m_eState == k_ESteamNetworkingConnectionState_Connected;
    out->encrypted = (info.m_nFlags & k_nSteamNetworkConnectionInfoFlags_Unencrypted) == 0;
    out->authenticated = (info.m_nFlags & k_nSteamNetworkConnectionInfoFlags_Unauthenticated) == 0;
    out->recv = waits_.Get(conn);
    out->relayed = (info.m_nFlags & k_nSteamNetworkConnectionInfoFlags_Relayed) != 0;
    out->remote = "steam:" + std::to_string(info.m_identityRemote.GetSteamID64());
    SteamNetConnectionRealTimeStatus_t status;
    SteamNetConnectionRealTimeLaneStatus_t game_lane;  // (with two lanes only the lanes get a queue time)
    if (g_api.GetConnectionRealTimeStatus(g_api.sockets, conn, &status, 1, &game_lane) == kResultOk) {
      out->ping_ms = status.m_nPing;
      out->quality = status.m_flConnectionQualityLocal;
      out->rate = {status.m_flOutPacketsPerSec, status.m_flOutBytesPerSec, status.m_flInPacketsPerSec, status.m_flInBytesPerSec};
      if (game_lane.m_usecQueueTime != INT64_MAX) out->queue_us = game_lane.m_usecQueueTime;
    } else {
      out->ping_ms = -1;
    }
    return true;
  }

  void Shutdown() override {
    std::vector<HSteamNetConnection> conns;
    {
      std::lock_guard lock(mutex_);
      conns.assign(conns_.begin(), conns_.end());
      conns.insert(conns.end(), closed_by_peer_.begin(), closed_by_peer_.end());
      conns_.clear();
      waits_.Clear();
      closed_by_peer_.clear();
    }
    for (auto c : conns) g_api.CloseConnection(g_api.sockets, c, 0, "shutdown", false);
    if (listen_socket_ != k_HSteamListenSocket_Invalid) {
      g_api.CloseListenSocket(g_api.sockets, listen_socket_);
      listen_socket_ = k_HSteamListenSocket_Invalid;
    }
    if (poll_group_ != k_HSteamNetPollGroup_Invalid) {
      g_api.DestroyPollGroup(g_api.sockets, poll_group_);
      poll_group_ = k_HSteamNetPollGroup_Invalid;
    }
  }

  // Called from OnStatusChanged (inside RunCallbacks, on the Poll thread).
  void HandleStatus(SteamNetConnectionStatusChangedCallback_t* info) {
    const HSteamNetConnection conn = info->m_hConn;
    const std::string desc = info->m_info.m_szConnectionDescription;
    switch (info->m_info.m_eState) {
      case k_ESteamNetworkingConnectionState_Connecting:
        if (info->m_info.m_hListenSocket != k_HSteamListenSocket_Invalid &&
            info->m_eOldState == k_ESteamNetworkingConnectionState_None) {
          // (the connection has the listen socket's "off" until here; its route is chosen when it is accepted. If Steam refuses,
          // it stays relay only)
          const uint64_t caller = info->m_info.m_identityRemote.GetSteamID64();
          if (g_direct && g_route_check && g_route_check(caller))
            g_api.SetConnectionConfigValueInt32(g_api.utils, conn, k_ESteamNetworkingConfig_P2P_Transport_ICE_Enable,
                                                k_nSteamNetworkingConfig_P2P_Transport_ICE_Enable_All);
          if (g_api.AcceptConnection(g_api.sockets, conn) != kResultOk) {
            g_api.CloseConnection(g_api.sockets, conn, 0, "accept failed", false);
            return;
          }
          if (!Prepare(conn)) return;
          Push(Event{Event::Type::kIncoming, conn, 0, desc});
        }
        break;
      case k_ESteamNetworkingConnectionState_Connected:
        Push(Event{Event::Type::kConnected, conn, 0, desc});
        break;
      case k_ESteamNetworkingConnectionState_ClosedByPeer:
      case k_ESteamNetworkingConnectionState_ProblemDetectedLocally: {
        {
          std::lock_guard lock(mutex_);
          conns_.erase(std::remove(conns_.begin(), conns_.end(), conn), conns_.end());
          waits_.Close(conn);
          closed_by_peer_.push_back(conn);  // freed in Poll() after its messages are read
        }
        Push(Event{Event::Type::kClosed, conn, info->m_info.m_eEndReason, info->m_info.m_szEndDebug});
        break;
      }
      default:
        break;
    }
  }

  static uint64_t ParseSteamId(const std::string& address) {
    std::string_view s = address;
    if (s.rfind("steam:", 0) == 0) s.remove_prefix(6);
    uint64_t id = 0;
    auto [end, ec] = std::from_chars(s.data(), s.data() + s.size(), id);
    if (ec != std::errc() || end != s.data() + s.size()) return 0;
    // An individual account in the public universe: universe 1 (top byte), account type 1 (next nibble).
    if ((id >> 56) != 1 || ((id >> 52) & 0xF) != 1) return 0;
    return id;
  }

 private:
  // What every listen socket and connection is made with. Encryption is Steam's default and is never turned off here.
  static SteamNetworkingConfigValue_t StatusOption() {
    SteamNetworkingConfigValue_t o;
    o.SetPtr(k_ESteamNetworkingConfig_Callback_ConnectionStatusChanged, reinterpret_cast<void*>(&OnStatusChanged));
    return o;
  }
  // 0 (Disable): relay only, as Start() set it for the whole process.
  static SteamNetworkingConfigValue_t RouteOption(int32_t ice) {
    SteamNetworkingConfigValue_t o;
    o.SetInt32(k_ESteamNetworkingConfig_P2P_Transport_ICE_Enable, ice);
    return o;
  }

  // False (and the connection closed) when Steam refuses the poll group or the two lanes: such a connection would
  // receive nothing, or fail every control send, without a word.
  bool Prepare(HSteamNetConnection conn) {
    if (!g_api.SetConnectionPollGroup(g_api.sockets, conn, poll_group_) ||
        g_api.ConfigureConnectionLanes(g_api.sockets, conn, kNumLanes, kLanePriorities, kLaneWeights) != kResultOk) {
      g_api.CloseConnection(g_api.sockets, conn, 0, "lane setup failed", false);
      return false;
    }
    std::lock_guard lock(mutex_);
    conns_.push_back(conn);
    waits_.Open(conn);
    return true;
  }

  void Receive(std::vector<Message>* messages) {
    SteamNetworkingMessage_t* batch[64];
    for (;;) {
      int n = g_api.ReceiveMessagesOnPollGroup(g_api.sockets, poll_group_, batch, 64);
      if (n <= 0) break;
      if (g_api.GetLocalTimestamp) waits_.Add(batch, n, g_api.GetLocalTimestamp(g_api.utils));
      for (int i = 0; i < n; ++i) {
        Message m;
        m.conn = batch[i]->m_conn;
        m.lane = batch[i]->m_idxLane == 0 ? Lane::kGame : Lane::kControl;
        const auto* p = static_cast<const uint8_t*>(batch[i]->m_pData);
        m.data.assign(p, p + batch[i]->m_cbSize);
        messages->push_back(std::move(m));
        batch[i]->Release();  // Steam's own release function (m_pfnRelease)
      }
      if (n < 64) break;
    }
  }

  void Push(Event e) {
    std::lock_guard lock(mutex_);
    events_.push_back(std::move(e));
  }

  HSteamListenSocket listen_socket_ = k_HSteamListenSocket_Invalid;
  HSteamNetPollGroup poll_group_ = k_HSteamNetPollGroup_Invalid;
  mutable std::mutex mutex_;
  std::vector<Event> events_;
  std::vector<HSteamNetConnection> conns_;
  RecvWaits waits_;
  std::vector<HSteamNetConnection> closed_by_peer_;
};

void OnStatusChanged(SteamNetConnectionStatusChangedCallback_t* info) {
  SteamLink* link = nullptr;
  {
    std::lock_guard lock(g_link_mutex);
    link = g_link;
  }
  if (link) {
    link->HandleStatus(info);
  } else {
    // The link is gone: never leave a connection half-open.
    g_api.CloseConnection(g_api.sockets, info->m_hConn, 0, "no link", false);
  }
}

// ---- callbacks ----------------------------------------------------------------------------------------------

void HandleCallResult(const uint8_t* p, int size) {
  const SteamAPICall_t call = Field<uint64_t>(p, size, 0);
  const int expected = Field<int>(p, size, 8);
  const int result_size = static_cast<int>(Field<uint32_t>(p, size, 12));
  if (call == 0 || (expected != kCbLobbyCreated && expected != kCbLobbyEnter)) return;
  bool pending = false, abandoned = false;
  {
    std::lock_guard lock(g_state_mutex);
    pending = call == g_pending_call;
    abandoned = std::find(g_abandoned_calls.begin(), g_abandoned_calls.end(), call) != g_abandoned_calls.end();
    if (pending) g_pending_call = 0;
    if (abandoned) g_abandoned_calls.erase(std::find(g_abandoned_calls.begin(), g_abandoned_calls.end(), call));
  }
  if (!pending && !abandoned) return;
  std::vector<uint8_t> buf(static_cast<size_t>(std::max(result_size, 32)));
  bool failed = true;
  const bool got = g_api.MdCallResult(g_pipe, call, buf.data(), static_cast<int>(buf.size()), expected, &failed) &&
                   !failed;
  const int n = static_cast<int>(buf.size());
  const bool create = expected == kCbLobbyCreated;
  SteamEvent e;
  // LobbyCreated_t: EResult @0, lobby @kCreatedLobbyAt. LobbyEnter_t: lobby @0, response @16.
  const uint64_t lobby = got ? Field<uint64_t>(buf.data(), n, create ? kCreatedLobbyAt : 0) : 0;
  e.result = got ? (create ? Field<int>(buf.data(), n, 0) : static_cast<int>(Field<uint32_t>(buf.data(), n, 16)))
                 : -1;  // -1: the call itself failed (no EResult / response)
  const bool ok = got && lobby != 0 && e.result == (create ? kResultOk : kEnterSuccess);
  if (abandoned) {
    // LeaveLobby() ran while this call was on its way: never stay in a lobby nobody asked for.
    if (ok) g_api.LeaveLobby(g_api.mm, lobby);
    return;
  }
  uint64_t old = 0;
  if (ok) {
    std::lock_guard lock(g_state_mutex);
    old = g_lobby;
    g_lobby = lobby;
  }
  if (old && old != lobby) g_api.LeaveLobby(g_api.mm, old);  // one lobby at a time: the old one is left
  // (a yes or no, never an address; both are said, so what we said in an earlier start doesn't stand)
  if (ok) g_api.SetLobbyMemberData(g_api.mm, lobby, kMemberDirectKey, g_direct ? "1" : "0");
  e.lobby = lobby;
  if (create) {
    e.type = ok ? SteamEvent::Type::kLobbyCreated : SteamEvent::Type::kLobbyCreateFailed;
  } else {
    e.type = ok ? SteamEvent::Type::kLobbyEntered : SteamEvent::Type::kLobbyEnterFailed;
    if (ok) e.user = g_api.GetLobbyOwner(g_api.mm, lobby);
    if (ok && g_direct) {
      g_entered_held = true;
      g_entered = std::move(e);
      g_entered_until = std::chrono::steady_clock::now() + kDirectSaidTime;
      return;
    }
  }
  Queue(std::move(e));
}

void TellEntered() {
  if (!g_entered_held) return;
  g_entered_held = false;
  Queue(std::move(g_entered));
}

void HandleCallback(const CallbackMsg& msg) {
  const uint8_t* p = msg.param;
  const int size = msg.param_size;
  switch (msg.callback) {
    case kCbApiCallCompleted:
      HandleCallResult(p, size);
      break;
    case kCbLobbyDataUpdate: {
      const uint64_t lobby = Field<uint64_t>(p, size, 0), who = Field<uint64_t>(p, size, 8);
      if (g_entered_held && lobby == g_entered.lobby && who == MySteamId()) TellEntered();
      break;
    }
    case kCbLobbyChatUpdate: {
      SteamEvent e;
      e.type = SteamEvent::Type::kLobbyMemberChanged;
      e.lobby = Field<uint64_t>(p, size, 0);
      e.user = Field<uint64_t>(p, size, 8);
      e.flags = Field<uint32_t>(p, size, 24);
      if (e.lobby == CurrentLobby()) Queue(std::move(e));
      break;
    }
    case kCbGameLobbyJoinRequested: {
      SteamEvent e;
      e.type = SteamEvent::Type::kInviteAccepted;
      e.lobby = Field<uint64_t>(p, size, 0);
      e.user = Field<uint64_t>(p, size, 8);
      Queue(std::move(e));
      break;
    }
    case kCbRichPresenceJoinRequested: {
      SteamEvent e;
      e.type = SteamEvent::Type::kJoinRequested;
      e.user = Field<uint64_t>(p, size, 0);
      if (p && size > 8) {
        const char* s = reinterpret_cast<const char*>(p + 8);
        e.text.assign(s, strnlen(s, static_cast<size_t>(std::min(size - 8, 256))));
      }
      Queue(std::move(e));
      break;
    }
    default:
      // LobbyEnter_t / LobbyCreated_t also come as broadcasts; we read them as call results above. Connection
      // status changes go to OnStatusChanged (ISteamNetworkingSockets::RunCallbacks), never through here.
      break;
  }
}

#if defined(_WIN32)
// Loads the library (path empty: the one beside the program).
Library OpenLibrary(std::wstring path) {
  if (path.empty()) {
    wchar_t exe[MAX_PATH * 2];
    DWORD n = GetModuleFileNameW(nullptr, exe, static_cast<DWORD>(std::size(exe)));
    std::wstring dir(exe, n);
    dir.resize(dir.find_last_of(L"\\/") + 1);
    path = dir + L"steam_api64.dll";
  }
  return LoadLibraryExW(path.c_str(), nullptr, LOAD_WITH_ALTERED_SEARCH_PATH);
}

// The app id for a start from another folder than steam_appid.txt's (as steamapi.py).
void SetAppId() {
  if (GetEnvironmentVariableW(L"SteamAppId", nullptr, 0)) return;
  SetEnvironmentVariableW(L"SteamAppId", L"480");
  SetEnvironmentVariableW(L"SteamGameId", L"480");
}
#else
Library OpenLibrary(const std::wstring& given) {
  std::filesystem::path path(given);
  if (path.empty()) {
    std::error_code ec;
    path = std::filesystem::read_symlink("/proc/self/exe", ec).parent_path() / kLibraryName;
  }
  void* library = dlopen(path.c_str(), RTLD_NOW | RTLD_LOCAL);
  if (!library) {  // (why, for the console: a file that is there can lack a library of its own)
    const char* why = dlerror();
    std::fprintf(stderr, "[steam] %s\n", why ? why : "dlopen failed");
  }
  return library;
}

void SetAppId() {
  if (std::getenv("SteamAppId")) return;
  setenv("SteamAppId", "480", 1);
  setenv("SteamGameId", "480", 1);
}
#endif

}  // namespace

bool Start(const std::wstring& dll_path, std::string* error) {
  if (g_started) return true;
  if (!g_api.dll) {
    g_api.dll = OpenLibrary(dll_path);
    if (!g_api.dll) {
      if (error) *error = std::string(kLibraryName) + " is missing or cannot be loaded (it ships beside the game)";
      return false;
    }
  }
  std::string missing;
  if (!BindAll(&missing)) {
    if (error) *error = std::string("this ") + kLibraryName + " has no " + missing + " (too old)";
    return false;
  }
  SetAppId();  // steam_appid.txt beside the exe says 480 too
  char err[1024] = {};
  const int init = g_api.InitFlat(err);
  if (init != 0) {
    if (error) *error = std::string("Steam did not start (is Steam running and signed in?): ") + err;
    return false;
  }
  g_api.MdInit();
  g_pipe = g_api.GetPipe();
  g_api.sockets = Interface("SteamAPI_SteamNetworkingSockets_SteamAPI_v", &missing);
  g_api.utils = Interface("SteamAPI_SteamNetworkingUtils_SteamAPI_v", &missing);
  g_api.mm = Interface("SteamAPI_SteamMatchmaking_v", &missing);
  g_api.user = Interface("SteamAPI_SteamUser_v", &missing);
  g_api.friends = Interface("SteamAPI_SteamFriends_v", &missing);
  if (!missing.empty()) {
    if (error) *error = std::string("this ") + kLibraryName + " has no " + missing;
    g_api.ShutdownFn();
    return false;
  }
  if (!g_api.LoggedOn(g_api.user)) {
    if (error) *error = "Steam is not signed in";
    g_api.ShutdownFn();
    return false;
  }
  // Relay only, before the first listen or connect: no player's address reaches another player (F7_ONLINE.md §4). Also when the
  // player allows the direct route: single connections ask for it (DirectWith). Left alone,
  // the value is -1, "user defaults": each player's own Steam settings then decide whether the peer gets the address.
  if (!g_api.SetGlobalConfigValueInt32(g_api.utils, k_ESteamNetworkingConfig_P2P_Transport_ICE_Enable,
                                       k_nSteamNetworkingConfig_P2P_Transport_ICE_Enable_Disable)) {
    if (error)
      *error = "Steam would not turn direct connections off, so Steam play does not start (it never shows your internet "
               "address to other players)";
    g_api.ShutdownFn();
    return false;
  }
  g_api.InitRelayNetworkAccess(g_api.utils);  // fetch the SDR relay list now, so the first connect is quick
  g_started = true;
  return true;
}

bool Started() { return g_started; }

void SetAllowDirect(bool allow) { g_direct = allow; }
void SetRouteCheck(std::function<bool(uint64_t)> check) { g_route_check = std::move(check); }

bool SaysDirect(uint64_t steam_id) {
  const uint64_t lobby = g_started ? CurrentLobby() : 0;
  if (!lobby || !steam_id) return false;
  const char* s = g_api.GetLobbyMemberData(g_api.mm, lobby, steam_id, kMemberDirectKey);
  return s && std::strcmp(s, "1") == 0;
}

uint64_t MySteamId() { return g_started ? g_api.GetSteamID(g_api.user) : 0; }

std::string PersonaName() {
  const char* s = g_started ? g_api.GetPersonaName(g_api.friends) : nullptr;
  return s ? s : "";
}

std::string FriendName(uint64_t steam_id) {
  const char* s = g_started ? g_api.GetFriendPersonaName(g_api.friends, steam_id) : nullptr;
  return s ? s : "";
}

bool IsFriend(uint64_t steam_id) {
  constexpr int kImmediate = 0x04;  // k_EFriendFlagImmediate: a regular friend
  return g_started && g_api.HasFriend(g_api.friends, steam_id, kImmediate);
}

void Pump() {
  if (!g_started) return;
  g_api.MdRunFrame(g_pipe);
  CallbackMsg msg{};
  while (g_api.MdNext(g_pipe, &msg)) {
    HandleCallback(msg);
    g_api.MdFree(g_pipe);
  }
  if (g_entered_held && std::chrono::steady_clock::now() >= g_entered_until) TellEntered();
}

void TakeEvents(std::vector<SteamEvent>* events) {
  std::lock_guard lock(g_state_mutex);
  events->insert(events->end(), g_events.begin(), g_events.end());
  g_events.clear();
}

bool CreateLobby(LobbyType type, int max_members, std::string* error) {
  if (!g_started) {
    if (error) *error = "Steam is not started";
    return false;
  }
  if (LobbyCallPending()) {
    if (error) *error = "a lobby create or join is already on its way";
    return false;
  }
  const SteamAPICall_t call = g_api.CreateLobby(g_api.mm, static_cast<int>(type), max_members);
  if (call == 0) {
    if (error) *error = "Steam refused to create a lobby";
    return false;
  }
  std::lock_guard lock(g_state_mutex);
  g_pending_call = call;
  return true;
}

bool JoinLobby(uint64_t lobby, std::string* error) {
  if (!g_started) {
    if (error) *error = "Steam is not started";
    return false;
  }
  if (LobbyCallPending()) {
    if (error) *error = "a lobby create or join is already on its way";
    return false;
  }
  const SteamAPICall_t call = lobby ? g_api.JoinLobby(g_api.mm, lobby) : 0;
  if (call == 0) {
    if (error) *error = "Steam refused to join lobby " + std::to_string(lobby);
    return false;
  }
  std::lock_guard lock(g_state_mutex);
  g_pending_call = call;
  return true;
}

bool LobbyCallPending() {
  std::lock_guard lock(g_state_mutex);
  return g_pending_call != 0;
}

void LeaveLobby() {
  g_entered_held = false;
  uint64_t lobby = 0;
  {
    std::lock_guard lock(g_state_mutex);
    lobby = g_lobby;
    g_lobby = 0;
    if (g_pending_call) g_abandoned_calls.push_back(g_pending_call);
    g_pending_call = 0;
  }
  if (g_started && lobby) g_api.LeaveLobby(g_api.mm, lobby);
}

uint64_t CurrentLobby() {
  std::lock_guard lock(g_state_mutex);
  return g_lobby;
}

uint64_t LobbyOwner(uint64_t lobby) { return g_started && lobby ? g_api.GetLobbyOwner(g_api.mm, lobby) : 0; }

void LobbyMembers(uint64_t lobby, std::vector<uint64_t>* members) {
  if (!g_started || !lobby) return;
  const int n = g_api.GetNumLobbyMembers(g_api.mm, lobby);
  for (int i = 0; i < n; ++i) members->push_back(g_api.GetLobbyMemberByIndex(g_api.mm, lobby, i));
}

bool SetLobbyData(const std::string& key, const std::string& value) {
  const uint64_t lobby = CurrentLobby();
  if (!LobbyDataAllowed(key) || !g_started || !lobby) return false;
  return g_api.SetLobbyData(g_api.mm, lobby, key.c_str(), value.c_str());
}

std::string GetLobbyData(uint64_t lobby, const std::string& key) {
  const char* s = g_started && lobby ? g_api.GetLobbyData(g_api.mm, lobby, key.c_str()) : nullptr;
  return s ? s : "";
}

bool SetLobbyType(LobbyType type) {
  const uint64_t lobby = CurrentLobby();
  return g_started && lobby && g_api.SetLobbyType && g_api.SetLobbyType(g_api.mm, lobby, static_cast<int>(type));
}

bool InviteToLobby(uint64_t friend_id) {
  const uint64_t lobby = CurrentLobby();
  return g_started && lobby && g_api.InviteUserToLobby(g_api.mm, lobby, friend_id);
}

void SetShowLobby(uint64_t lobby) {
  if (!g_started || std::exchange(g_show_lobby, lobby) == lobby) return;
  if (lobby) {
    g_api.SetRichPresence(g_api.friends, "connect", ("+connect_lobby " + std::to_string(lobby)).c_str());
  } else {
    g_api.SetRichPresence(g_api.friends, "connect", nullptr);  // nullptr / "" deletes the key
  }
}

std::unique_ptr<Link> CreateSteamLink(std::string* error) {
  if (!g_started) {
    if (error) *error = "Steam is not started";
    return nullptr;
  }
  {
    std::lock_guard lock(g_link_mutex);
    if (g_link) {
      if (error) *error = "a Steam link already exists";
      return nullptr;
    }
  }
  auto link = std::make_unique<SteamLink>();
  if (!link->has_poll_group()) {
    if (error) *error = "Steam refused a poll group";
    return nullptr;
  }
  return link;
}

bool Shutdown() {
  if (!g_started) return true;
  {
    std::lock_guard lock(g_link_mutex);
    if (g_link) return false;  // a live link would call into a shut-down Steam: destroy it first
  }
  LeaveLobby();
  g_api.ClearRichPresence(g_api.friends);
  g_api.ShutdownFn();
  g_started = false;
  g_direct = false;
  g_show_lobby = 0;
  g_route_check = nullptr;
  std::lock_guard lock(g_state_mutex);
  g_events.clear();
  g_pending_call = 0;
  g_abandoned_calls.clear();
  return true;
  // The library stays loaded: Steam does not support unloading it in a running process.
}

}  // namespace online::link::steam

#else  // no Steam

// Android and Apple's systems (PLATFORMS_PLAN.md §2.1). Start() says so, and nothing after it is ever reached with Steam
// running.
namespace online::link::steam {
namespace {
bool NotHere(std::string* error) {
  if (error) *error = "Steam online is not available on this system";
  return false;
}
}  // namespace

bool Start(const std::wstring&, std::string* error) { return NotHere(error); }
bool Started() { return false; }
void SetAllowDirect(bool) {}
void SetRouteCheck(std::function<bool(uint64_t)>) {}
bool SaysDirect(uint64_t) { return false; }
uint64_t MySteamId() { return 0; }
std::string PersonaName() { return {}; }
std::string FriendName(uint64_t) { return {}; }
bool IsFriend(uint64_t) { return false; }
void Pump() {}
void TakeEvents(std::vector<SteamEvent>*) {}
bool CreateLobby(LobbyType, int, std::string* error) { return NotHere(error); }
bool JoinLobby(uint64_t, std::string* error) { return NotHere(error); }
bool LobbyCallPending() { return false; }
void LeaveLobby() {}
uint64_t CurrentLobby() { return 0; }
uint64_t LobbyOwner(uint64_t) { return 0; }
void LobbyMembers(uint64_t, std::vector<uint64_t>*) {}
bool SetLobbyData(const std::string&, const std::string&) { return false; }
std::string GetLobbyData(uint64_t, const std::string&) { return {}; }
bool SetLobbyType(LobbyType) { return false; }
bool InviteToLobby(uint64_t) { return false; }
void SetShowLobby(uint64_t) {}
std::unique_ptr<Link> CreateSteamLink(std::string* error) {
  NotHere(error);
  return nullptr;
}
bool Shutdown() { return true; }

}  // namespace online::link::steam

#endif
