// OpenHoD online (F7): the direct-IP backend on Valve's GameNetworkingSockets (BSD-3, v1.6.1).
// Encryption is the library's default and is never turned off. IP_AllowWithoutAuth is left at the open-source
// library's default (2: no certificate authority exists for IP play; F7_ONLINE.md §5).

#include "link.h"
#include "link_code.h"
#include "recv_waits.h"
#include "../room/signal.h"

#include <steam/isteamnetworkingutils.h>
#include <steam/steamnetworkingcustomsignaling.h>
#include <steam/steamnetworkingsockets.h>

// Without HoD Tools' patches of the library (tools/recompfork/patches/gns-relay-*.patch) a code room would show the players'
// internet addresses to each other. 2: with the way through the relay that is built anew, and signed messages only.
#if !defined(HOD_GNS_RELAY) || HOD_GNS_RELAY < 2
#error "This GameNetworkingSockets lacks the relay patches: build it with HoD Tools' tools/recompfork/build_gns.py"
#endif

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdlib>
#include <cstring>
#include <map>
#include <mutex>
#include <string_view>
#include <thread>
#include <utility>

namespace online::link {
namespace {

constexpr int kNumLanes = 2;
constexpr int kLanePriorities[kNumLanes] = {0, 1};  // lower number = served first: game before control
constexpr uint16 kLaneWeights[kNumLanes] = {1, 1};

// Whoever gets the library's word about its connections.
struct StatusHandler {
  virtual void HandleStatus(SteamNetConnectionStatusChangedCallback_t* info) = 0;

 protected:
  ~StatusHandler() = default;
};

// The library calls one status callback for every connection in the process. Each link tags its sockets with
// its own id (ConnectionUserData), and the callback hands the event to that link.
std::mutex g_registry_mutex;
std::map<int64, StatusHandler*> g_links;
std::atomic<int64> g_next_link_id{1};
std::mutex g_library_mutex;
bool g_library_up = false;
constexpr uint32_t kLoopback = 0x7F000001;  // 127.0.0.1
std::atomic<uint32_t> g_listen_ip4{0};  // 0: every interface

bool EnsureLibrary(std::string* error) {
  std::lock_guard lock(g_library_mutex);
  if (g_library_up) return true;
  SteamNetworkingErrMsg msg{};
  if (!GameNetworkingSockets_Init(nullptr, msg)) {
    if (error) *error = std::string("GameNetworkingSockets_Init failed: ") + msg;
    return false;
  }
  g_library_up = true;
  return true;
}

void OnStatusChanged(SteamNetConnectionStatusChangedCallback_t* info);

// (Base: Link, or CodeLink for CodeRoomLink below)
template <class Base>
class GnsLinkOf : public Base, public StatusHandler {
 public:
  GnsLinkOf() : id_(g_next_link_id++) {
    api_ = SteamNetworkingSockets();
    poll_group_ = api_->CreatePollGroup();
    std::lock_guard lock(g_registry_mutex);
    g_links[id_] = this;
  }
  ~GnsLinkOf() override {
    GnsLinkOf::Shutdown();
    std::lock_guard lock(g_registry_mutex);
    g_links.erase(id_);
  }

  Kind kind() const override { return Kind::kIp; }

  bool Listen(uint16_t port, std::string* error) override {
    if (listen_socket_ != k_HSteamListenSocket_Invalid) return true;
    SteamNetworkingIPAddr addr;
    addr.Clear();  // every interface (dual-stack)
    const uint32_t ip4 = g_listen_ip4;
    if (ip4) addr.SetIPv4(ip4, 0);  // this address only
    addr.m_port = port;
    SteamNetworkingConfigValue_t opts[2];
    SetCommonOptions(opts);
    listen_socket_ = api_->CreateListenSocketIP(addr, 2, opts);
    if (listen_socket_ == k_HSteamListenSocket_Invalid) {
      if (error) {
        *error = "cannot listen on UDP port " + std::to_string(port);
        if (ip4) {
          char buf[SteamNetworkingIPAddr::k_cchMaxString];
          addr.ToString(buf, sizeof(buf), false);
          *error += std::string(" of ") + buf;
        }
      }
      return false;
    }
    SteamNetworkingIPAddr bound;
    if (api_->GetListenSocketAddress(listen_socket_, &bound)) listen_port_ = bound.m_port;
    return true;
  }

  uint16_t ListenPort() const override { return listen_port_; }

  ConnId Connect(const std::string& address, std::string* error) override {
    SteamNetworkingIPAddr addr;
    addr.Clear();
    if (!addr.ParseString(address.c_str()) || addr.m_port == 0) {
      if (error) *error = "not an ip:port address: " + address;
      return kNoConn;
    }
    SteamNetworkingConfigValue_t opts[2];
    SetCommonOptions(opts);
    HSteamNetConnection conn = api_->ConnectByIPAddress(addr, 2, opts);
    if (conn == k_HSteamNetConnection_Invalid) {
      if (error) *error = "cannot connect to " + address;
      return kNoConn;
    }
    Prepare(conn);
    return conn;
  }

  bool Send(ConnId conn, Lane lane, const void* data, size_t size) override {
    SteamNetworkingMessage_t* msg = SteamNetworkingUtils()->AllocateMessage(static_cast<int>(size));
    if (!msg) return false;
    std::memcpy(msg->m_pData, data, size);
    msg->m_conn = conn;
    msg->m_idxLane = static_cast<uint16>(lane);
    msg->m_nFlags = lane == Lane::kGame ? k_nSteamNetworkingSend_UnreliableNoNagle : k_nSteamNetworkingSend_Reliable;
    int64 result = 0;
    api_->SendMessages(1, &msg, &result, true);  // takes ownership of msg, also when the send fails
    return result > 0;
  }

  void Close(ConnId conn, int reason, const char* why) override {
    // Linger: a reliable message sent just before (a refusal) still reaches the peer.
    api_->CloseConnection(conn, reason, why, true);
    {
      std::lock_guard lock(mutex_);
      conns_.erase(std::remove(conns_.begin(), conns_.end(), conn), conns_.end());
      waits_.Close(conn);
    }
    std::lock_guard lock(mutex_);
    events_.push_back(Event{Event::Type::kClosed, conn, reason, why ? why : ""});
  }

  void Poll(std::vector<Event>* events, std::vector<Message>* messages) override {
    api_->RunCallbacks();
    // Read what arrived before freeing connections the peer closed: CloseConnection purges unread messages
    // (a refusal sent just before the close would be lost).
    if (messages) Receive(messages);
    std::vector<HSteamNetConnection> to_free;
    {
      std::lock_guard lock(mutex_);
      to_free.swap(closed_by_peer_);
      if (events) events->insert(events->end(), events_.begin(), events_.end());
      events_.clear();
    }
    for (auto c : to_free) api_->CloseConnection(c, 0, nullptr, false);
  }

  void Receive(std::vector<Message>* messages) {
    SteamNetworkingMessage_t* batch[64];
    for (;;) {
      int n = api_->ReceiveMessagesOnPollGroup(poll_group_, batch, 64);
      if (n <= 0) break;
      waits_.Add(batch, n, SteamNetworkingUtils()->GetLocalTimestamp());
      for (int i = 0; i < n; ++i) {
        Message m;
        m.conn = batch[i]->m_conn;
        m.lane = batch[i]->m_idxLane == 0 ? Lane::kGame : Lane::kControl;
        const auto* p = static_cast<const uint8_t*>(batch[i]->m_pData);
        m.data.assign(p, p + batch[i]->m_cbSize);
        messages->push_back(std::move(m));
        batch[i]->Release();
      }
      if (n < 64) break;
    }
  }

  bool GetInfo(ConnId conn, Info* out) const override {
    SteamNetConnectionInfo_t info;
    if (!api_->GetConnectionInfo(conn, &info)) return false;
    out->connected = info.m_eState == k_ESteamNetworkingConnectionState_Connected;
    out->encrypted = (info.m_nFlags & k_nSteamNetworkConnectionInfoFlags_Unencrypted) == 0;
    out->authenticated = (info.m_nFlags & k_nSteamNetworkConnectionInfoFlags_Unauthenticated) == 0;
    out->recv = waits_.Get(conn);
    out->relayed = (info.m_nFlags & k_nSteamNetworkConnectionInfoFlags_Relayed) != 0;
    char buf[SteamNetworkingIPAddr::k_cchMaxString];
    info.m_addrRemote.ToString(buf, sizeof(buf), true);
    out->remote = buf;
    SteamNetConnectionRealTimeStatus_t status;
    SteamNetConnectionRealTimeLaneStatus_t game_lane;  // (with two lanes only the lanes get a queue time)
    if (api_->GetConnectionRealTimeStatus(conn, &status, 1, &game_lane) == k_EResultOK) {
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
      events_.clear();  // nothing from this session carries into the next one
    }
    for (auto c : conns) api_->CloseConnection(c, 0, "shutdown", false);
    if (listen_socket_ != k_HSteamListenSocket_Invalid) {
      api_->CloseListenSocket(listen_socket_);
      listen_socket_ = k_HSteamListenSocket_Invalid;
    }
    listen_port_ = 0;
    if (poll_group_ != k_HSteamNetPollGroup_Invalid) {
      api_->DestroyPollGroup(poll_group_);
      poll_group_ = k_HSteamNetPollGroup_Invalid;
    }
  }

  // Called from OnStatusChanged (inside RunCallbacks).
  void HandleStatus(SteamNetConnectionStatusChangedCallback_t* info) override {
    const HSteamNetConnection conn = info->m_hConn;
    const std::string desc = info->m_info.m_szConnectionDescription;
    switch (info->m_info.m_eState) {
      case k_ESteamNetworkingConnectionState_Connecting:
        if (info->m_info.m_hListenSocket != k_HSteamListenSocket_Invalid &&
            info->m_eOldState == k_ESteamNetworkingConnectionState_None) {
          if (api_->AcceptConnection(conn) != k_EResultOK) {
            api_->CloseConnection(conn, 0, "accept failed", false);
            return;
          }
          Prepare(conn);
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

 protected:
  void SetCommonOptions(SteamNetworkingConfigValue_t* opts) {
    opts[0].SetPtr(k_ESteamNetworkingConfig_Callback_ConnectionStatusChanged,
                   reinterpret_cast<void*>(&OnStatusChanged));
    opts[1].SetInt64(k_ESteamNetworkingConfig_ConnectionUserData, id_);
  }

  void Prepare(HSteamNetConnection conn) {
    // After Shutdown() the link may serve a new session (Mesh::Leave, then Host/Join): a fresh poll group.
    if (poll_group_ == k_HSteamNetPollGroup_Invalid) poll_group_ = api_->CreatePollGroup();
    api_->SetConnectionPollGroup(conn, poll_group_);
    api_->ConfigureConnectionLanes(conn, kNumLanes, kLanePriorities, kLaneWeights);
    std::lock_guard lock(mutex_);
    conns_.push_back(conn);
    waits_.Open(conn);
  }

  void Push(Event e) {
    std::lock_guard lock(mutex_);
    events_.push_back(std::move(e));
  }

  const int64 id_;
  ISteamNetworkingSockets* api_ = nullptr;
  HSteamListenSocket listen_socket_ = k_HSteamListenSocket_Invalid;
  HSteamNetPollGroup poll_group_ = k_HSteamNetPollGroup_Invalid;
  uint16_t listen_port_ = 0;
  mutable std::mutex mutex_;
  std::vector<Event> events_;
  std::vector<HSteamNetConnection> conns_;
  RecvWaits waits_;
  std::vector<HSteamNetConnection> closed_by_peer_;
};

void OnStatusChanged(SteamNetConnectionStatusChangedCallback_t* info) {
  StatusHandler* link = nullptr;
  {
    std::lock_guard lock(g_registry_mutex);
    auto it = g_links.find(info->m_info.m_nUserData);
    if (it != g_links.end()) link = it->second;
  }
  if (link) {
    link->HandleStatus(info);
  } else {
    // Not ours (or the link is gone): never leave a connection half-open.
    SteamNetworkingSockets()->CloseConnection(info->m_hConn, 0, "no link", false);
  }
}

using GnsLink = GnsLinkOf<Link>;

uint64_t SteadyMs() {
  return static_cast<uint64_t>(
      std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now().time_since_epoch()).count());
}

// "code:<n>" -> n; 0: not such an address.
uint16_t MemberOf(const std::string& address) {
  constexpr char kHead[] = "code:";
  if (address.rfind(kHead, 0) != 0 || address.size() == 5 || address.size() > 10 || address.find_first_not_of("0123456789", 5) != std::string::npos) return 0;
  const long v = std::strtol(address.c_str() + 5, nullptr, 10);
  return v > 0 && v <= 0xFFFF ? static_cast<uint16_t>(v) : 0;
}

uint16_t MemberOf(const SteamNetworkingIdentity& who) {
  const char* s = who.GetGenericString();
  return s && s[0] == 'm' ? MemberOf(std::string("code:") + (s + 1)) : 0;
}

SteamNetworkingIdentity IdentityOf(uint16_t member) {
  SteamNetworkingIdentity id;
  id.SetGenericString(room::IdentityOf(member).c_str());
  return id;
}

// The library has one place for its words in a process, and calls it with its locks held: this keeps the few that are wanted.
struct LibraryLines {
  std::mutex mu;
  std::vector<std::string> lines;
  static LibraryLines& Get() {
    static LibraryLines* l = new LibraryLines();  // (never destroyed: the library's threads may still talk)
    return *l;
  }
  static void Hear(ESteamNetworkingSocketsDebugOutputType, const char* text) {
    if (!std::strstr(text, "building the way through the relay anew")) return;  // (others name addresses)
    auto& l = Get();
    std::lock_guard lock(l.mu);
    if (l.lines.size() < 64) l.lines.emplace_back(std::string(text).substr(0, 300));
  }
};

class CodeRoomLink final : public GnsLinkOf<CodeLink> {
  static constexpr uint64_t kPlaceWithinMs = 10000;
  static constexpr uint64_t kGoodbyeMs = 200;  // a player sends about every 16 ms: some of it arrives in this time, and is answered

  // What the library calls, from any of its threads and with its locks held: this only puts things into a box. Shared with the
  // library's own objects, which outlive a closed connection for a while.
  struct Box {
    std::mutex mu;
    std::vector<Signal> out;
    struct Place {
      uint64_t since = 0;
      bool found = false;
    };
    std::map<HSteamNetConnection, Place> places;  // each connection's own at the relay
  };
  struct Signaling final : ISteamNetworkingConnectionSignaling {
    Signaling(std::shared_ptr<Box> b, uint16_t m) : box(std::move(b)), member(m) {}
    bool SendSignal(HSteamNetConnection conn, const SteamNetConnectionInfo_t&, const void* data, int size) override {
      const auto* p = static_cast<const uint8_t*>(data);
      static constexpr std::string_view kRelayed = " typ relay";
      const bool place = std::search(p, p + size, kRelayed.begin(), kRelayed.end()) != p + size;
      std::lock_guard lock(box->mu);
      if (auto it = box->places.find(conn); place && it != box->places.end()) it->second.found = true;
      if (box->out.size() < 1024) box->out.push_back({member, {p, p + size}});  // (more: lost, the library says it again)
      return true;
    }
    void Release() override { delete this; }
    std::shared_ptr<Box> box;
    uint16_t member;
  };
  struct Incoming final : ISteamNetworkingSignalingRecvContext {
    Incoming(std::shared_ptr<Box> b, uint16_t f) : box(std::move(b)), from(f) {}
    ISteamNetworkingConnectionSignaling* OnConnectRequest(HSteamNetConnection, const SteamNetworkingIdentity& who, int) override {
      const uint16_t member = MemberOf(who);
      return member && member == from ? new Signaling(box, member) : nullptr;  // (nobody calls in another's name)
    }
    void SendRejectionSignal(const SteamNetworkingIdentity& who, const void* data, int size) override {
      const auto* p = static_cast<const uint8_t*>(data);
      std::lock_guard lock(box->mu);
      if (const uint16_t member = MemberOf(who); member && member == from) box->out.push_back({member, {p, p + size}});
    }
    std::shared_ptr<Box> box;
    uint16_t from;
  };

 public:
  explicit CodeRoomLink(uint16_t self) {
    const SteamNetworkingIdentity me = IdentityOf(self);
    api_->ResetIdentity(&me);
    SteamNetworkingUtils()->SetDebugOutputFunction(k_ESteamNetworkingSocketsDebugOutputType_Msg, &LibraryLines::Hear);
    poll_group_ = api_->CreatePollGroup();  // (a new name ends everything the library had, the group made a moment ago, too)
  }
  ~CodeRoomLink() override {
    Shutdown();
    if (const uint64_t now = SteadyMs(); leaving_ != k_HSteamListenSocket_Invalid && now < leave_at_)
      std::this_thread::sleep_for(std::chrono::milliseconds(leave_at_ - now));
    EndGoodbye();
    SetRelay("", "", "");
    SteamNetworkingUtils()->SetDebugOutputFunction(k_ESteamNetworkingSocketsDebugOutputType_None, nullptr);
    SteamNetworkingIdentity none;
    none.SetLocalHost();  // (as the library starts: direct play names nobody)
    api_->ResetIdentity(&none);
  }

  Kind kind() const override { return Kind::kCode; }

  bool Listen(uint16_t, std::string* error) override {
    if (listen_socket_ != k_HSteamListenSocket_Invalid) return true;
    EndGoodbye();  // (both would be the same port)
    SteamNetworkingConfigValue_t opts[kOptions];
    SetCodeOptions(opts);
    listen_socket_ = api_->CreateListenSocketP2P(0, kOptions, opts);
    if (listen_socket_ != k_HSteamListenSocket_Invalid) return true;
    if (error) *error = "the network library can't use a relay";
    return false;
  }

  // The library says no goodbye of its own through a relay: a closed connection only answers what still arrives with "closed". One
  // that somebody opened to us ends at once with the listen socket, and that player would notice after 12 s: so the socket stays a little.
  void Shutdown() override {
    bool had = false;
    {
      std::lock_guard lock(mutex_);
      had = !conns_.empty();
    }
    if (had && listen_socket_ != k_HSteamListenSocket_Invalid) {
      EndGoodbye();
      leaving_ = std::exchange(listen_socket_, k_HSteamListenSocket_Invalid);
      leave_at_ = SteadyMs() + kGoodbyeMs;
    }
    GnsLinkOf::Shutdown();
  }

  ConnId Connect(const std::string& address, std::string* error) override {
    const uint16_t member = MemberOf(address);
    if (!member) {
      if (error) *error = "not a member of this room";
      return kNoConn;
    }
    SteamNetworkingConfigValue_t opts[kOptions];
    SetCodeOptions(opts);
    const SteamNetworkingIdentity who = IdentityOf(member);
    const HSteamNetConnection conn = api_->ConnectP2PCustomSignaling(new Signaling(box_, member), &who, 0, kOptions, opts);
    if (conn == k_HSteamNetConnection_Invalid) {
      if (error) *error = "the network library can't use a relay";
      return kNoConn;
    }
    Prepare(conn);
    Looks(conn);
    return conn;
  }

  void SetRelay(const std::string& address, const std::string& user, const std::string& password) override {
    auto* u = SteamNetworkingUtils();
    // (open connections read these too: gns-relay-renewpass.patch. It takes a pass once both values are new)
    u->SetGlobalConfigValueString(k_ESteamNetworkingConfig_P2P_TURN_ServerList, address.c_str());
    u->SetGlobalConfigValueString(k_ESteamNetworkingConfig_P2P_TURN_UserList, user.c_str());
    u->SetGlobalConfigValueString(k_ESteamNetworkingConfig_P2P_TURN_PassList, password.c_str());
  }

  void TakeSignals(std::vector<Signal>* out) override {
    std::lock_guard lock(box_->mu);
    out->swap(box_->out);
    box_->out.clear();
  }

  void TakeLines(std::vector<std::string>* out) override {
    auto& l = LibraryLines::Get();
    std::lock_guard lock(l.mu);
    out->clear();
    out->swap(l.lines);
  }

  void OnSignal(uint16_t from, const std::vector<uint8_t>& data) override {
    if (!room::SignalIsHonest(data, from, MemberOfSelf())) return;  // (the door looked already; the library itself believes any name)
    Incoming context(box_, from);
    api_->ReceivedP2PCustomSignal(data.data(), static_cast<int>(data.size()), &context);
  }

  void Poll(std::vector<Event>* events, std::vector<Message>* messages) override {
    GnsLinkOf::Poll(events, messages);
    if (SteadyMs() >= leave_at_) EndGoodbye();
    // A connection that never got a place at the relay (a network that blocks UDP): said as what it is, not as "timed out".
    std::vector<ConnId> without;
    const uint64_t now = SteadyMs();
    {
      std::lock_guard lock(box_->mu);
      for (const auto& [conn, place] : box_->places)
        if (!place.found && now - place.since > kPlaceWithinMs) without.push_back(conn);
    }
    for (ConnId c : without) Close(c, 0, kNoRelayPlace);
  }

  void Close(ConnId conn, int reason, const char* why) override {
    Forget(conn);
    GnsLinkOf::Close(conn, reason, why);
  }

  bool GetInfo(ConnId conn, Info* out) const override {
    if (!GnsLinkOf::GetInfo(conn, out)) return false;
    SteamNetConnectionInfo_t info;
    if (!api_->GetConnectionInfo(conn, &info)) return false;
    // Without a way the library sets no flag at all, not even "relayed". A direct way (can't be) would name its address.
    out->relayed = (info.m_nFlags & k_nSteamNetworkConnectionInfoFlags_Relayed) != 0;
    out->no_way = !out->relayed && info.m_addrRemote.IsIPv6AllZeros();
    out->remote = "code:" + std::to_string(MemberOf(info.m_identityRemote));
    return true;
  }

  void HandleStatus(SteamNetConnectionStatusChangedCallback_t* info) override {
    const HSteamNetConnection conn = info->m_hConn;
    if (info->m_info.m_eState == k_ESteamNetworkingConnectionState_Connecting && info->m_info.m_hListenSocket != k_HSteamListenSocket_Invalid &&
        info->m_info.m_hListenSocket != listen_socket_) {
      api_->CloseConnection(conn, 0, "left the game", false);  // (it came to the session we left)
      return;
    }
    if (info->m_info.m_eState == k_ESteamNetworkingConnectionState_Connected && !(info->m_info.m_nFlags & k_nSteamNetworkConnectionInfoFlags_Relayed)) {
      Close(conn, 0, "not through the relay");  // (can't be: then our patch is missing or broken)
      return;
    }
    if (info->m_info.m_eState == k_ESteamNetworkingConnectionState_Connecting && info->m_info.m_hListenSocket != k_HSteamListenSocket_Invalid &&
        info->m_eOldState == k_ESteamNetworkingConnectionState_None)
      Looks(conn);
    if (info->m_info.m_eState == k_ESteamNetworkingConnectionState_ClosedByPeer || info->m_info.m_eState == k_ESteamNetworkingConnectionState_ProblemDetectedLocally)
      Forget(conn);
    GnsLinkOf::HandleStatus(info);
  }

 private:
  static constexpr int kOptions = 6;
  void SetCodeOptions(SteamNetworkingConfigValue_t* opts) {
    SetCommonOptions(opts);  // (2)
    opts[2].SetInt32(k_ESteamNetworkingConfig_P2P_Transport_ICE_Enable, k_nSteamNetworkingConfig_P2P_Transport_ICE_Enable_Relay);
    opts[3].SetInt32(k_ESteamNetworkingConfig_P2P_Transport_ICE_Implementation, 1);  // (the library's own)
    opts[4].SetString(k_ESteamNetworkingConfig_P2P_STUN_ServerList, "");
    opts[5].SetInt32(k_ESteamNetworkingConfig_TimeoutInitial, 15000);  // (mesh.cpp, kJoinAnswerMs)
  }

  uint16_t MemberOfSelf() const {
    SteamNetworkingIdentity me;
    return api_->GetIdentity(&me) ? MemberOf(me) : 0;
  }

  void EndGoodbye() {
    if (leaving_ != k_HSteamListenSocket_Invalid) api_->CloseListenSocket(std::exchange(leaving_, k_HSteamListenSocket_Invalid));
  }

  void Looks(HSteamNetConnection conn) {
    std::lock_guard lock(box_->mu);
    box_->places[conn] = {SteadyMs(), false};
  }
  void Forget(HSteamNetConnection conn) {
    std::lock_guard lock(box_->mu);
    box_->places.erase(conn);
  }

  std::shared_ptr<Box> box_ = std::make_shared<Box>();
  HSteamListenSocket leaving_ = k_HSteamListenSocket_Invalid;  // of the session we left
  uint64_t leave_at_ = 0;                                      // when it closes
};

}  // namespace

std::unique_ptr<CodeLink> CreateCodeLink(uint16_t self, std::string* error) {
  if (!EnsureLibrary(error)) return nullptr;
  return std::make_unique<CodeRoomLink>(self);
}

std::unique_ptr<Link> CreateGnsLink(std::string* error) {
  if (!EnsureLibrary(error)) return nullptr;
  return std::make_unique<GnsLink>();
}

void SetGnsListenAddress(uint32_t ip4) { g_listen_ip4 = ip4; }
uint32_t GnsListenAddress() { return g_listen_ip4; }
void SetGnsListenLoopbackOnly(bool on) { g_listen_ip4 = on ? kLoopback : 0; }
bool GnsListenLoopbackOnly() { return g_listen_ip4 == kLoopback; }

void ShutdownGnsLibrary() {
  std::lock_guard lock(g_library_mutex);
  if (!g_library_up) return;
  GameNetworkingSockets_Kill();
  g_library_up = false;
}

}  // namespace online::link
