// OpenHoD online (F7): one transport API over two backends (docs/research/F7_ONLINE.md in the HoD Tools repo).
//
//   * GNS: Valve's open-source GameNetworkingSockets over UDP (direct IP), identity = our own peer id.
//   * Steam: steam_api64.dll's ISteamNetworkingSockets over Valve's SDR relays (F7.3), identity = SteamID.
//
// Both are ISteamNetworkingSockets underneath, so both encrypt every packet (AES-GCM-256, Curve25519 per
// connection). Nothing here ever sets k_ESteamNetworkingConfig_Unencrypted.
//
// Every connection has two lanes: kGame (unreliable, no Nagle, priority 0) and kControl (reliable, priority 1).
// A Link is driven from one thread at a time for Poll(); Send() may be called from any thread.

#pragma once

#include <cstddef>
#include <cstdint>
#include <memory>
#include <string>
#include <vector>

namespace online::link {

using ConnId = uint32_t;  // HSteamNetConnection; 0 = none
constexpr ConnId kNoConn = 0;

enum class Lane : uint8_t { kGame = 0, kControl = 1 };

enum class Kind : uint8_t { kIp = 0, kSteam = 1, kCode = 2 };  // kCode: a room by code, over Cloudflare's relay

struct Message {
  ConnId conn = kNoConn;
  Lane lane = Lane::kGame;
  std::vector<uint8_t> data;
};

struct Event {
  enum class Type : uint8_t {
    kIncoming,   // a peer connected to our listener (already accepted)
    kConnected,  // a connection is up (incoming or outgoing)
    kClosed,     // closed by the peer, timed out, or failed to connect
  };
  Type type = Type::kClosed;
  ConnId conn = kNoConn;
  int reason = 0;           // ESteamNetConnectionEnd when closed
  std::string description;  // the library's text for the connection
};

// How long received game-lane messages waited in the library until Poll() took them. Only ever counts up.
struct RecvWait {
  uint64_t count = 0;
  uint64_t sum_us = 0;
  uint64_t over_1ms = 0;  // messages that waited longer than 1 ms (the design's limit, F7_ONLINE.md §6)
  void Add(int64_t us) {
    if (us < 0) us = 0;
    ++count;
    sum_us += static_cast<uint64_t>(us);
    if (us > 1000) ++over_1ms;
  }
};

struct Info {
  bool connected = false;
  bool encrypted = false;      // false only if the library reports k_nSteamNetworkConnectionInfoFlags_Unencrypted
  bool authenticated = false;  // Steam links: true. IP links: false (no certificate authority; F7_ONLINE.md §5)
  bool relayed = false;        // SDR relay in use (Steam), or Cloudflare's (code rooms)
  bool no_way = false;         // code rooms: up, but no way to the peer just now (he is silent and it is built anew): `relayed` says nothing
  int ping_ms = -1;
  // Fraction of our packets the peer got, in order (0-1; the library's local connection quality); -1 unknown.
  // 1 - quality is the loss R1 logs (R1_NETSYNC_DESIGN.md §8 H4).
  float quality = -1.f;
  int64_t queue_us = -1;       // how long a game packet sent now would wait to go out (the library's estimate); -1 unknown
  RecvWait recv;               // this connection's received game packets
  // What goes over the line, both lanes with the library's own wrapping (not the 28 bytes of IP and UDP), per second:
  // the library's figures for its last full interval of 5 s; 0 before the first one ended, -1 unknown.
  struct Rate {
    float out_packets = -1.f, out_bytes = -1.f, in_packets = -1.f, in_bytes = -1.f;
  } rate;
  std::string remote;          // "ip:port", "steam:<id>" or "code:<member number>"
};

class Link {
 public:
  virtual ~Link() = default;
  virtual Kind kind() const = 0;

  // Starts accepting connections. IP: on `port` (0 = any free port, see ListenPort()). Steam: virtual port 0.
  virtual bool Listen(uint16_t port, std::string* error) = 0;
  virtual uint16_t ListenPort() const = 0;

  // IP: "a.b.c.d:port" or "[v6]:port". Steam: the SteamID64 in decimal. Returns kNoConn on a bad address.
  virtual ConnId Connect(const std::string& address, std::string* error) = 0;

  // Never blocks. Game lane: unreliable, no Nagle. Control lane: reliable. False if the connection is gone.
  virtual bool Send(ConnId conn, Lane lane, const void* data, size_t size) = 0;

  virtual void Close(ConnId conn, int reason, const char* why) = 0;

  // Runs the library's callbacks and collects what arrived since the last call. Appends to both vectors.
  virtual void Poll(std::vector<Event>* events, std::vector<Message>* messages) = 0;

  virtual bool GetInfo(ConnId conn, Info* info) const = 0;

  // Closes every connection and the listener.
  virtual void Shutdown() = 0;
};

// The GNS (direct IP) backend. The library is initialised once per process on first use and stays up until
// ShutdownGnsLibrary(). Several links may live in one process (the loopback tests run three).
std::unique_ptr<Link> CreateGnsLink(std::string* error);
void ShutdownGnsLibrary();

// Where GNS links listen, from their next Listen() on: an IPv4 address of this PC in host byte order (--hod.listen,
// launch.h), or 0 (the default): every interface, IPv4 and IPv6, so LAN and internet joiners reach the host.
void SetGnsListenAddress(uint32_t ip4);
uint32_t GnsListenAddress();

// 127.0.0.1 only (on) or every interface (off). The offline tests turn it on before their first Listen: Windows asks the user
// to allow a program that listens on a non-loopback address, and every worktree's test exe is a new program path
// (T-recomp-fork-tests-loopback-bind). Their outgoing sockets already bind 127.0.0.1, since they only connect to
// 127.0.0.1 (the GNS patch tools\recompfork\patches\gns-loopback-client-bind.patch in HoD Tools).
void SetGnsListenLoopbackOnly(bool on);
bool GnsListenLoopbackOnly();

// One link over a Steam link and, optionally, a GNS link (a Steam host that also takes IP joiners; F7.4). kind() is
// kSteam; a connection's own kind shows in GetInfo().remote ("steam:<id>" or "ip:port"). Listen(port): Steam's
// virtual port 0, and `port` on IP when there is an IP link. Connect: "steam:<id>" / decimal -> Steam, else IP.
std::unique_ptr<Link> CreateDualLink(std::unique_ptr<Link> steam, std::unique_ptr<Link> ip);

// The kind of one connection from its GetInfo().remote.
inline Kind KindOfRemote(const std::string& remote) {
  return remote.rfind("steam:", 0) == 0 ? Kind::kSteam : remote.rfind("code:", 0) == 0 ? Kind::kCode : Kind::kIp;
}

}  // namespace online::link
