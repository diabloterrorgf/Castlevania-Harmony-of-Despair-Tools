// OpenHoD online: what every member of this PC's room can do (room.h).
#include "room.h"

#include "members.h"
#include "side.h"
#include "vnet.h"

namespace online::game {

bool RoomHas(const std::string& name, uint16_t version) {
  std::vector<uint32_t> room;
  bool local = false, host = false, whole = true;
  for (const auto& m : members::All()) {
    local = local || m.local, host = host || m.host, whole = whole && m.vaddr != 0;
    room.push_back(m.vaddr);
  }
  return local && host && whole ? side::TheyHave(room, name, version) : side::AllHave(name, version);
}

void KeepHost(uint64_t now_ms) {
  static uint64_t next = 0;  // (the game's thread)
  if (members::Host(nullptr) || (now_ms < next && next - now_ms <= 250)) return;
  next = now_ms + 250;
  members::Refresh();
}

uint32_t RoomHost() {
  members::Member host;
  if (members::Host(&host) && host.vaddr) return host.vaddr;
  for (const auto& m : vnet::Members())
    if (m.index == mesh::kHostIndex) return m.vaddr;
  return 0;
}

int RoomRole() {
  members::Member host;
  if (members::Host(&host)) return host.local ? 1 : 2;
  return members::All().empty() ? 0 : 2;
}

}  // namespace online::game
