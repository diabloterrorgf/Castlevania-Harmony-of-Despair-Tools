// OpenHoD online (F7.2): the game's virtual network over the mesh (docs/research/F7_ONLINE.md §6, §10a in the HoD
// Tools repo).
//
// Every member's virtual address (10.x.y.z, fixed for the session) is what the game sees as that player's IPv4, so
// the code from HarmonyRecomp that keys XNADDR, XUID and QoS by IP works on it unchanged. This is the API v0.8 had for
// its HRNP server (netplay/online.h), now over the mesh:
//   * game datagrams: a 4-byte prefix (source port, destination port; u16 little-endian) inside the mesh game lane;
//   * app messages: a 1-byte channel (kChannelLobby, ...) inside the mesh app (reliable control) lane.
// A send to our own address is delivered locally.
//
// No SDK headers: unit-tested natively (src/online/tests/test_vnet.cpp).
//
// Threads: one pump thread runs Mesh::Pump about every 0.5 ms (high-resolution waitable timer). Handlers and the
// tick hook run on it with no vnet lock held.

#pragma once

#include <cstddef>
#include <cstdint>
#include <filesystem>
#include <functional>
#include <string>
#include <vector>

#include "../link/link.h"
#include "../mesh/mesh.h"
#include "faults.h"

namespace online::vnet {

constexpr uint8_t kChannelLobby = 1;    // lobby search, QoS and session ads (HarmonyRecomp's lobby messages)
constexpr uint8_t kChannelNetsync = 2;  // R1 side channel (H1), later
constexpr uint8_t kChannelControl = 3;  // F7.5 control features, later

// Steam modes are started by steam_session.cpp (lobby first, then Start() with a dual link, pumped manually).
// Code modes by code_session.cpp, in the same way.
enum class Mode : uint8_t { kOff, kIpHost, kIpJoin, kSteamHost, kSteamJoin, kCodeHost, kCodeJoin };
constexpr bool IsCode(Mode m) { return m == Mode::kCodeHost || m == Mode::kCodeJoin; }

struct Options {
  Mode mode = Mode::kOff;
  std::string join;        // joiner: "ip:port#KEY"; code-join: the room code, 12 signs (room/code.h)
  uint16_t port = 47661;   // IP listen port (host: the join port; joiner: its own listener for direct links)
  std::string name;        // shown to other players
  std::string advertise;   // joiner: the IP other joiners dial (empty: not reachable, relayed through the host)
  uint16_t advertise_port = 0;  // the port to dial there (0: our own; a router may have opened another one outside)
  std::filesystem::path id_file;  // where the peer id is kept between starts (empty: a new id each start)
  std::filesystem::path id_file_second;  // where it is kept when id_file can't be written (a read-only game folder)
  std::string modset;      // the Mod Loader's mod-set hash, shown only (HOD_MODSET)
  // Steam modes (set by steam_session.cpp): our SteamID is the peer id; a joiner's `join` is "steam:<host id>"
  // and it has no join key; `steam_admit` is the host's lobby check, `steam_welcome` its
  // "friends only" (mesh.h).
  mesh::PeerId steam_id = 0;
  std::function<bool(mesh::PeerId)> steam_admit, steam_welcome;
  int steam_seats = 0;        // the host's (mesh.h)
  bool steam_direct = false;  // our word that we allow Steam's direct route (mesh.h, allows_direct)
  // Code modes (set by code_session.cpp): the room's secret, which is the mesh's join key, and who the host's mesh wants out of
  // the room (mesh.h, on_put_out).
  std::string room_key;
  std::function<void(const std::string&, const char*)> put_out;
};

// HOD_ONLINE=off|ip-host|ip-join, HOD_JOIN, HOD_PORT, HOD_NAME, HOD_ADVERTISE, HOD_MODSET. Temporary until F7.4's command line.
Options OptionsFromEnvironment();

// Starts online with a link the caller made (tests: a fake link) or, with link == nullptr, the GNS link.
// Returns false with `error` when online cannot start; offline play is unaffected either way.
bool Start(const Options& options, const mesh::Admission& admission, link::Link* link, std::string* error);
void Stop();
// Leaves the online game (the Mod Loader's Leave) but stays "started": the hooks keep the game's sockets, which
// now reach nobody, so the game sees its partners go as on a lost connection. Not from inside a vnet callback.
void LeaveSession();

// Online at all (host listening, or joiner started), and in a session (the host's welcome arrived).
bool Started();
bool InSession();
// Why we are out of the game (refused, host unreachable, link to the host lost); "" while joining or in it.
std::string Failure();
bool JoinFailed();  // ... and that before we were ever in it
bool IsHost();
// Whether a room's guests may show it to their friends: the host says it, every member reads it (Mesh::SetOpen).
void SetRoomOpen(bool open);
bool RoomOpen();
// The titles of the game mods everybody in the room has on and a joiner needs (Mesh::ModTitles); none when not started.
std::vector<std::string> ModTitles();
// Host: the join string to share ("ip:port#KEY"; the ip is the advertised one, else 127.0.0.1).
std::string JoinString();
// A host whose router moved its port: the address and port of the join string from now on.
void SetAdvertise(const std::string& ip, uint16_t port);
uint32_t SelfAddress();  // 0 until in session
mesh::PeerId SelfId();
std::string SelfName();
// Waits up to `timeout_ms` for the welcome (the game may ask for its own address before it arrives).
bool WaitForSession(int timeout_ms);

bool IsMember(uint32_t vaddr);  // a member's address, ours included
std::vector<mesh::Member> Members();
// Which link our packets to a member take: members reached over the host share the host's (0: none). Any thread.
uint32_t RouteOf(uint32_t vaddr);
int PingMs(uint32_t vaddr);     // -1 when unknown
// The link our packets to a member take now (the host's for a member reached through it) and its state. False when
// there is none. Only on the pump thread (the tick hook): the link lives as long as the pump runs.
bool LinkInfo(uint32_t vaddr, link::ConnId* conn, link::Info* info);

using Handler = std::function<void(uint32_t src, uint16_t src_port, const uint8_t* data, size_t size)>;
void Listen(uint16_t port, Handler handler);
void Unlisten(uint16_t port);
// False when the destination is not a member or has no route now (the datagram is dropped, as UDP would).
bool Send(uint32_t dst, uint16_t src_port, uint16_t dst_port, const void* data, size_t size);

using AppHandler = std::function<void(uint32_t src, const uint8_t* data, size_t size)>;
void SetAppHandler(uint8_t channel, AppHandler handler);
bool SendApp(uint8_t channel, uint32_t dst, const void* data, size_t size);

// Called on the pump thread after every Pump(). One slot: the log lines about the links (startup.cpp, linklog.h).
void SetTickHook(std::function<void()> hook);
// For tests without a pump thread: one Pump() and the tick hook. Start() with `manual_pump` = true.
void SetManualPump(bool manual);
void PumpOnce(uint64_t now_ms = 0);

// Called on the pump thread when the members change (joined, left, came back); the lobby pushes its state then.
void SetRosterHook(std::function<void()> hook);
// The same for other users, one slot each (0 = SetRosterHook's; 1 = the R1 side channel); nullptr removes it.
void SetRosterHookSlot(int slot, std::function<void()> hook);

// Player notices (refusals, lost host) for the log and later the Mod Loader.
void SetNoticeSink(std::function<void(const std::string&)> sink);
// Sends a notice through the sink (steam_session's Steam events).
void PostNotice(const std::string& text);
// Host: a joiner this host refused ("<name>: <reason>"), on the pump thread; the pipe's {"refused"}.
void SetRefusedSink(std::function<void(const std::string&)> sink);
// The refusal for other game mods in the player's language, and a refused joiner's copy of the host's list
// (mesh::Callbacks::mods_text, on_host_mods). Set before Start.
void SetModsSinks(std::function<std::string(const mesh::modmatch::Diff&, bool for_host)> text,
                  std::function<void(const std::string&)> host_list);

// R1 H9 test faults (faults.h; kits only, from HOD_FAULTS at the start): applied to every outgoing game datagram
// in Send(), and (rdelay) to every reliable side-channel message in SendApp(). Held ones are sent by the pump. Faults() also holds the "drop type T once" switch for the
// game layer's send tap.
void SetFaults(const faults::Config& config, uint64_t seed);
faults::Engine& Faults();
// The debug fault cutlink=NAME: closes the direct link to a member (Mesh::DropDirect). False: there is none.
bool DropDirect(uint32_t vaddr);

// A peer id for IP mode: top byte 0xFE (SteamID64s have universe 1 there), the rest random, kept in `id_file`, or in
// `second` when that can't be written.
mesh::PeerId LoadOrMakeIpPeerId(const std::filesystem::path& id_file, const std::filesystem::path& second = {});

}  // namespace online::vnet
