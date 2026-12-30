// OpenHoD: the level an online room is on when this PC hasn't got it (T-recomp-fork-missing-content-notice). A guest's lobby
// (sub_82406C80, the panel of the room's chapter) then shows the host's number and the level's name in place of a chapter of
// this PC. The game itself keeps a chapter it has (online/game/chsync_game.cpp): it is never started.
#pragma once

#include <cstdint>
#include <mutex>
#include <string>

namespace hod::roomlevel {

struct Level {
  uint32_t number = 0;  // the host's; 0: the room is on a level this PC has
  std::string name;     // UTF-8, may be empty
  uint32_t room = 0;    // which room it is (RoomNow when it was set): in another one it says nothing
};

// Any thread.
inline std::mutex g_mu;
inline Level g_level;
inline uint32_t (*g_room_now)() = nullptr;  // (online/game/members.h Rooms; none: always the same room)
inline uint32_t RoomNow() { return g_room_now ? g_room_now() : 0; }
inline void Set(Level l) {
  l.room = RoomNow();
  std::lock_guard lock(g_mu);
  g_level = std::move(l);
}
inline void Clear() { Set({}); }
inline Level Get() {
  const uint32_t room = RoomNow();
  std::lock_guard lock(g_mu);
  return g_level.number && g_level.room == room ? g_level : Level{};
}

}  // namespace hod::roomlevel
