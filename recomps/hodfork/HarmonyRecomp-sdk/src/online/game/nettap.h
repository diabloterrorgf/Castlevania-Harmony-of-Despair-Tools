// OpenHoD online: the game-side hooks R1 netsync uses (HoD Tools docs/research/R1_NETSYNC_DESIGN.md §8 H3 leave, H7,
// H8, H9 type drop; F7_ONLINE.md §10). The hooks are declared in src/hod/hooks.toml (net_send, net_dispatch,
// net_queue_depth, net_leave) and subscribed only while online is on: offline they cost one load and a branch and
// change nothing.
//
//   H7  send tap: before the game's message send sub_82441518(type, data, len, dest). dispatch tap: before the one
//       handler of a received message's type is called (the session's receive callback sub_82613B68(sender, type,
//       data, len)). A tap returns true to drop the message. Both run on the game thread that sends / receives,
//       under this module's bus owner lock (one tap at a time).
//   H8  the remote player record queue's depth (sub_824638F8 drops a record when 10 already wait): SetQueueDepth.
//   H9  HOD_FAULTS "type=T": the next sent message of type T is dropped once (vnet::Faults().TakeDropType).
//   H3  leave hook: before the game's player-left callback sub_8247D450(member id).
//
// Member ids here are the game's small member ids (the byte the game's member table is keyed by). members.h maps
// them to mesh members (R1 H3's other half): the dispatch and leave hooks refresh it when they meet an id it does
// not know, and a member leaves it after the leave hook ran.
#pragma once

#include <cstdint>
#include <functional>

namespace online::game::nettap {

// "Every remote player" as the session itself tests it (82614870: clrlwi r11,dest,16 / cmplwi r11,65535): any dest whose
// low 16 bits are 0xFFFF. The game sends both -1 (li r6,-1) and 0xFFFF (types 0/1 at 82479998, 3/9 at 8224DCE8, 10 at
// 822AD018, 15 at 82355E58); else dest & 0xFF is a member id (only the type-5 reply, 8247CB18).
constexpr bool IsEveryone(uint32_t dest) { return (dest & 0xFFFFu) == 0xFFFFu; }
constexpr int kStockQueueDepth = 10;
constexpr int kMaxQueueDepth = 240;
// R1 step 3's depth (desync_game.cpp SetGuard): about 3 s of records at the ~42 packets/s per peer of real play
// (ROLLBACK_FEASIBILITY §3).
constexpr int kR1QueueDepth = 120;

using SendTap = std::function<bool(uint32_t type, uint32_t data, uint32_t len, uint32_t dest)>;
using DispatchTap = std::function<bool(uint32_t sender, uint32_t type, uint32_t data, uint32_t len)>;
using LeaveHook = std::function<void(uint32_t member)>;

// nullptr removes. `data` is a guest address: GuestBytes() gives the bytes.
void SetSendTap(SendTap tap);
void SetDispatchTap(DispatchTap tap);
void SetLeaveHook(LeaveHook hook);
// A received boss order that names its boss (bossorders.h) passes the same tap, without the hook. True: hand it over.
bool OfferOrder(uint32_t sender, uint32_t type, uint32_t data, uint32_t len);

// H8: kStockQueueDepth (10) = the game's own limit; up to kMaxQueueDepth. Fork-to-fork only (R1 sets it once every
// member has R1): it changes only what this PC keeps, never what it sends.
void SetQueueDepth(int depth);
int QueueDepth();

// A guest address as host bytes (nullptr for 0 or no guest memory).
const uint8_t* GuestBytes(uint32_t guest_address);

// startup.cpp: subscribes the hooks once online is up (title update 2 builds only: the hooks are compiled in only
// there), and takes them out at shutdown.
void Arm(bool title_update);
void Disarm();

struct Counts {
  uint64_t sends = 0, dispatches = 0, send_drops = 0, dispatch_drops = 0, fault_drops = 0, leaves = 0,
           kept_past_stock = 0;  // records the stock 10-deep queue would have dropped
};
Counts GetCounts();

}  // namespace online::game::nettap
