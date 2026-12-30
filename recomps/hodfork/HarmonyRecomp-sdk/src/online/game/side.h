// OpenHoD online: the fork-to-fork side channel R1 netsync uses (R1_NETSYNC_DESIGN.md §8 H1, H4, H5 in the HoD Tools
// repo; F7_ONLINE.md §10). R1 only calls this; it writes no socket code.
//
//   H1  Send(lane, dest, bytes): reliable-ordered (vnet app channel kChannelNetsync, the mesh control lane) or
//       unreliable (vnet game datagrams on the reserved port kUnreliablePort, the mesh game lane, so test faults
//       apply), to one member or to all. Received messages queue up on the pump thread and are handed over only by
//       Drain(), which R1 calls on the game's own thread at one fixed point per frame (before the stage task).
//       Separate from the game's own datagrams: the game's message types are untouched.
//   H4  Stats(member): RTT, jitter and loss of our route to that member.
//   H5  capabilities: on every roster change each member sends the others its capability list (reliable). R1 turns
//       itself on only when AllHave("r1", version) is true for every member in the session. The mod set is already
//       equal for every member (mesh admission).
//
// Wire (both lanes): 1 byte kind (0 = R1 payload, 1 = capabilities, 2+ = internal kinds), then the payload. Capabilities payload:
// u8 ask (0 = an answer, 1 = send me yours, 2 = send me everything you tell a member once), u16 count, then per entry u8 name
// length, name bytes, u16 version (little-endian).
//
// No SDK or game headers: unit-tested natively (src/online/tests/test_side.cpp).

#pragma once

#include <cstddef>
#include <cstdint>
#include <functional>
#include <map>
#include <string>
#include <vector>

namespace online::side {

enum class Lane : uint8_t { kReliable = 0, kUnreliable = 1 };

constexpr uint32_t kAll = 0xFFFFFFFFu;        // Send(): every other member
constexpr uint16_t kUnreliablePort = 0xBFF0;  // vnet port of the unreliable lane: below gamesock's ephemeral range
                                              // (49152+) and far above the game's own ports
constexpr size_t kSenderBytes = 8 * 1024 * 1024;  // bytes of one member's messages kept until Drain() (a guard: a game that never takes them)
constexpr size_t kLeastBytes = 64;            // what a message counts at least; past kSenderBytes new ones are dropped

struct Message {
  uint32_t from = 0;  // the sender's virtual address
  Lane lane = Lane::kReliable;
  std::vector<uint8_t> data;
};

struct LinkStats {
  int rtt_ms = -1;
  float jitter_ms = -1.f;
  float loss = -1.f;  // 0-1
  bool relayed = false;  // through the host (no direct link of our own)
};

// Our own capabilities, sent to every member (R1 adds {"r1", version}; set after Enable() too: sent at once).
void SetCapabilities(const std::map<std::string, uint16_t>& caps);

// After vnet::Start(): installs the handlers and sends our capabilities whenever the members change. Disable()
// before vnet::Stop() (or at any time): drops what is queued and what we know of the others' capabilities.
void Enable();
void Disable();
bool Enabled();

// From any thread. False when not in a session, the destination is not another member, or (kAll) no member got it.
bool Send(Lane lane, uint32_t dst, const void* data, size_t size);
// Internal kinds (kFirstInternalKind and up; 2 = the net frame clock, netframe.h, unreliable; 3 = R1 H6 reliable game
// types, reltypes.h, reliable; 4 = the same with R1 step 2's trailer, reliable): the handler runs on the pump thread
// as each message arrives, on either lane (not queued for Drain); nullptr removes it. SendKind: to one other member.
constexpr uint8_t kFirstInternalKind = 2;
using KindHandler = std::function<void(uint32_t from, const uint8_t* data, size_t size)>;
void SetKindHandler(uint8_t kind, KindHandler fn);
bool SendKind(uint8_t kind, uint32_t dst, const void* data, size_t size, Lane lane = Lane::kUnreliable);

// The game thread, once per frame: every message received since the last call, oldest first.
void Drain(const std::function<void(const Message&)>& fn);
uint64_t DroppedFull();  // messages dropped because the queue was full (kSenderBytes)

bool Stats(uint32_t member, LinkStats* out);

// A member's capability version (false when it has not told us, or lacks it).
bool CapabilityOf(uint32_t member, const std::string& name, uint16_t* version);
// Ask a member for everything it tells each member once (its capabilities and, by its SetAskedAllHandler, its tables): for a PC
// that sees the member but never got them (lost with a link, or forgotten when the host's roster came late). The answer never
// asks back. The handler runs on the pump thread, after our capabilities went out again.
bool AskAll(uint32_t member);
void SetAskedAllHandler(std::function<void(uint32_t from)> fn);
// True when we have `name` at exactly `version` and every other online member reported it at that version too.
// Alone in the session: true when we have it.
bool AllHave(const std::string& name, uint16_t version);
// The same, asked only of the members in `members` (virtual addresses; one that is not online is not asked).
bool TheyHave(const std::vector<uint32_t>& members, const std::string& name, uint16_t version);

// Called by vnet's roster hook chain (startup.cpp) and by tests: sends our capabilities to members we have not
// sent them to since they (re)appeared (a game started again counts as new: Member::joins), and forgets the capabilities of
// members that went offline.
void OnRoster();

// Test helpers: the wire form of a capability list, and its parse.
std::vector<uint8_t> EncodeCaps(const std::map<std::string, uint16_t>& caps);
bool DecodeCaps(const uint8_t* data, size_t size, std::map<std::string, uint16_t>* out);

}  // namespace online::side
