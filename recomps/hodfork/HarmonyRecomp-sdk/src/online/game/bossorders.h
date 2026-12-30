// OpenHoD online: which boss an order is for (HoD Tools B-fork-boss-orders-mixed-up, protocol 29).
//
// The game's boss orders (message types 10-13) don't say whose they are. The game keeps ONE handler with ONE object per
// message type (82441618 inserts only when the type is free, 82613B68 calls it), so with two bosses in a stage (two DLC
// bosses, two of the same one, a copy beside the official one, a DLC boss beside one of the game's own) the one made
// first gets the orders of all, and when it goes nobody gets any. The game's other enemies' orders (type 15) carry their
// enemy's net id; ours give the boss orders the same: a tail behind the payload with the sender's net id and class. The
// receiver hands the order to that enemy, by its class's handler, whatever the game has registered. An order for an
// enemy that isn't there is dropped, as the game drops a type-15 one.
//
// The handlers get the length without the tail: some read it (822B8958 compares it with 9; the DLC receivers find the
// position behind their own orders by it, hop_common.h).
//
// Pure but for the last part (tested by src/online/tests/test_bossorders.cpp).
#pragma once

#include <cstdint>
#include <vector>

namespace online::game::bossorders {

// One boss in the stage, as this PC sees it.
struct Boss {
  uint32_t obj = 0;        // the enemy object (a module enemy's: its stand-in)
  uint32_t vtable = 0;     // its class
  uint16_t net_id = kNone;
  static constexpr uint16_t kNone = 0xFFFF;
};

// What the tail says: the sender's class and net id (Dracula's controller has none of its own: his forms' first one).
struct Tag {
  uint32_t vtable = 0;
  uint16_t net_id = Boss::kNone;
};
constexpr uint32_t kTailBytes = 12;  // u32 mark, u32 class, u16 net id, u16 its complement (big-endian)
void WriteTail(const Tag& tag, uint8_t* out);
// The tail at the end of a payload of `len` bytes; false: none there.
bool ReadTail(const uint8_t* payload, uint32_t len, Tag* out);

// The message type a boss of this class listens to (`standin_type`: hostctx::kStandinTypeAt's word, for a module enemy),
// 0: no boss. And the handler its class registers for it.
uint32_t ListensTo(uint32_t vtable, uint32_t standin_type);
uint32_t HandlerOf(uint32_t vtable);

// Whose order is it? `bosses`: those that listen to its type. The one acting on this thread; else the only one there is;
// else the only one of the class that sends such an order from its shots' code (hostctx::UncountedCommand). nullptr:
// can't be told.
const Boss* Sender(uint32_t acting, const std::vector<Boss>& bosses, const uint8_t* payload, uint32_t len);
// The boss a tail names among those that listen to the message's type; nullptr: not here.
const Boss* Receiver(const Tag& tag, const std::vector<Boss>& bosses);

// ---- on this thread
// The boss whose code is sending, where hostctx.h has no context: a module enemy's stand-in (82254750, also when it is hurt or
// dies), a boss whose death another PC told (822404D8), a boss caught or grabbing through its shot (82262DC0, 82281E80).
uint32_t& Sending();
// The boss an order on its way in names, while the dispatch tap looks at it (desync_game.cpp FilterBossCmd).
struct Route {
  bool tagged = false;
  uint32_t obj = 0, handler = 0;
};
Route& Incoming();

// ---- the game's side (desync_game.cpp)
// While online with the dispatch tap set. Off: nothing is written or read, the game's own way.
bool On();
void SetOn(bool on);
// The live bosses that listen to message type `type`.
std::vector<Boss> Live(uint32_t type);
// The enemy whose code runs on this thread (hostctx.h's context), 0: none.
uint32_t Acting();
// Calls `handler` for `obj` under its context, and counts the order (hostctx::Commands).
void HandOver(uint32_t sender, uint32_t payload, uint32_t obj, uint32_t handler, void (*call)(void*), void* arg);

}  // namespace online::game::bossorders
