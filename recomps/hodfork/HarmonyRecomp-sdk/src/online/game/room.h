// OpenHoD online: who plays in this PC's room. The group (the mesh, vnet::Members) can hold more PCs than the room (the
// game's session, members.h): one that has just joined and has not told us its capabilities yet, or two that play a
// stage of their own. What R1 does in a stage goes by the room, never by the group (B-fork-online-own-lost-on-join,
// B-fork-online-other-room-stage).
//
// Room is pure (src/online/tests/test_owners.cpp); RoomHas (room.cpp) by test_side.cpp.
#pragma once

#include <cstdint>
#include <map>
#include <string>
#include <vector>

#include "owners.h"

namespace online::vnet {
uint32_t SelfAddress();   // (vnet.h)
}
namespace online::game {
bool ApiInGroup();   // (game.h)

// side::AllHave, asked of the room's members only. A member map that is not whole yet (no session, nobody known as this
// PC or as the host, a member the mesh has no address for): of the whole group.
bool RoomHas(const std::string& name, uint16_t version);

// The address of the PC that decides for the room's stage: the room's host; the group's while the member map names none
// (no room, or it isn't read yet). 0: not known. The group's host may play in another room, or have left this one.
uint32_t RoomHost();
// This PC's part in the game's room, as the game itself tells it: 0 in none (alone, also while the group is connected), 1 its host,
// 2 a guest, or a member while nobody is known as the host. Any thread; read a few times a second (seedwait_game.cpp OnRole).
int RoomRole();
// Is this PC's stage played with others: what asks other PCs, waits for them or tells them something goes by this, not by ApiInGroup().
// That one stays true after a refused join, after Leave, and for a guest of a group who plays alone (B-fork-grab-alone-in-group).
// In a room's stage it is true from the first frame on (the member list holds at least this PC); it turns false when this PC leaves the
// room or loses its session in the middle of a stage, and from then on it plays alone. Any thread
inline bool InRoom() { return ApiInGroup() && RoomRole() && vnet::SelfAddress(); }
// Each stage frame (a guest thread; milliseconds): the game's member list is read again while the map names no host, at most
// every 250 ms. The one who was it left, and only the game knows who is it now; with nobody else left in the room no message
// comes any more that would have the list read (nettap.cpp LearnMember).
void KeepHost(uint64_t now_ms);

// The members this PC's stage is played with, noted each stage frame.
class Room {
 public:
  // How long the last OWNs of a member that left the room still count, in net frames: it may have handed an enemy on just
  // before (every PC must end on the same owner, owners.h), and no PC reaches another stage's play this fast.
  static constexpr uint32_t kLeftFrames = 300;

  void Reset() { seen_.clear(), now_ = 0, whole_ = true; }  // a new stage
  void See(uint32_t now, const std::vector<uint32_t>& members) {
    now_ = now;
    for (uint32_t m : members) {
      if (m) seen_[m] = now;
      else whole_ = false;
    }
  }
  bool Here(uint32_t member) const {
    const auto it = seen_.find(member);
    return it != seen_.end() && it->second == now_;
  }
  bool Lately(uint32_t member) const {
    const auto it = seen_.find(member);
    return it != seen_.end() && now_ - it->second <= kLeftFrames;
  }
  // Can `member` own an enemy of this stage: it was in the room while the stage ran. Not judged when somebody in the room
  // had no address yet: it may be that one.
  bool Knows(uint32_t member) const { return !whole_ || seen_.count(member) != 0; }
  // Is a stage message (its R1 payload kind) of `from` for the stage played here? Ownership changes are sent once, so
  // they count whenever this stage runs; all else comes again and waits until every member has R1.
  bool Takes(uint8_t kind, uint32_t from, bool started, bool r1) const {
    if (!started) return false;
    return kind == owners::kKindOwn ? Lately(from) : r1 && Here(from);
  }

 private:
  std::map<uint32_t, uint32_t> seen_;  // member -> the net frame it was last in the room
  uint32_t now_ = 0;
  bool whole_ = true;  // everybody seen so far had an address
};

}  // namespace online::game
