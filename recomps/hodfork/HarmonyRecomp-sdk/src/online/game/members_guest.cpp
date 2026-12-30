// OpenHoD online: R1 H3 member map, Refresh: the guest calls that read the game's member list (members.h).

#include <cstring>

#include <rex/kernel/guest_memory.h>
#include <rex/kernel/memory_view.h>
#include <rex/kernel/title_runtime.h>
#include <rex/ppc/call.h>
#include <rex/ppc/context.h>

#include "identity.h"
#include "members.h"
#include "vnet.h"

namespace online::game::members {
namespace {

constexpr uint32_t kSession = 0x829034E0;     // the session object (82614870's `this`)
constexpr uint32_t kContainerAt = 32;         // its member container (0: no session)
constexpr uint32_t kOwnXuidAt = 88;           // this PC's XUID (u64)
constexpr uint32_t kCount = 52, kAtIndex = 56;  // container vtable offsets
constexpr uint32_t kXuid = 0, kId = 120, kIsHost = 40;                          // member vtable offsets
constexpr uint32_t kCharManager = 0x8291D968;  // [it]: the character manager; [+20]: its player slot handles
constexpr uint32_t kHandleTable = 0x8291D9F0;  // [it]+172: the handle table (16-byte entries: handle, object)
constexpr uint32_t kSlots = 6, kPlayerMemberAt = 2360;
constexpr uint32_t kMaxMembers = 16;          // HoD has at most 6 players; more is a misread

const uint8_t* Bytes(uint32_t address, uint32_t size) {
  if (address == 0) return nullptr;
  auto* memory = REX_GUEST_MEMORY();
  if (!memory) return nullptr;
  // (a guest object is never at the end of the 4 GB space; the view checks nothing, so keep reads in range)
  if (address > 0xFFFFFFFFu - size) return nullptr;
  return memory->GetView().TranslateVirtual<const uint8_t*>(address);
}

bool Be32(uint32_t address, uint32_t* out) {
  const uint8_t* b = Bytes(address, 4);
  if (!b) return false;
  *out = (uint32_t(b[0]) << 24) | (uint32_t(b[1]) << 16) | (uint32_t(b[2]) << 8) | b[3];
  return true;
}

bool Be64(uint32_t address, uint64_t* out) {
  uint32_t hi = 0, lo = 0;
  if (!Be32(address, &hi) || !Be32(address + 4, &lo)) return false;
  *out = (uint64_t(hi) << 32) | lo;
  return true;
}

PPCFunc* Function(uint32_t address) {
  auto* runtime = REX_RUNTIME();
  if (!runtime || address == 0) return nullptr;
  auto found = runtime->FindFunction(address);
  return found ? *found : nullptr;
}

// obj's virtual function at vtable offset `slot`, or nullptr.
PPCFunc* Virtual(uint32_t obj, uint32_t slot) {
  uint32_t vt = 0, fn = 0;
  if (!Be32(obj, &vt) || vt == 0 || !Be32(vt + slot, &fn)) return nullptr;
  return Function(fn);
}

// The player slot of each member id that has a player now (see members.h): id -> slot.
std::vector<std::pair<uint8_t, int>> PlayerSlots() {
  std::vector<std::pair<uint8_t, int>> out;
  uint32_t manager = 0, handles = 0, table_owner = 0, table = 0;
  if (!Be32(kCharManager, &manager) || manager == 0 || !Be32(manager + 20, &handles) || handles == 0) return out;
  if (!Be32(kHandleTable, &table_owner) || table_owner == 0 || !Be32(table_owner + 172, &table) || table == 0)
    return out;
  for (uint32_t s = 0; s < kSlots; ++s) {
    uint32_t handle = 0, check = 0, player = 0, id = 0;
    if (!Be32(handles + 4 * s, &handle) || handle == 0) continue;
    const uint32_t entry = table + ((handle << 4) & 0xFFFF0u);
    if (!Be32(entry, &check) || check != handle || !Be32(entry + 4, &player) || player == 0) continue;
    if (!Be32(player + kPlayerMemberAt, &id)) continue;
    out.emplace_back(static_cast<uint8_t>(id), static_cast<int>(s));
  }
  return out;
}

}  // namespace

bool Refresh() {
  if (!rex::ppc::GetBoundThread().ctx) return false;  // not a guest thread
  uint32_t container = 0;
  if (!Be32(kSession + kContainerAt, &container)) return false;
  if (container == 0) {
    Clear();
    return false;
  }
  PPCFunc* count_fn = Virtual(container, kCount);
  PPCFunc* at_fn = Virtual(container, kAtIndex);
  if (!count_fn || !at_fn) return false;
  uint32_t count = rex::ppc::HostToGuestCall<uint32_t>(count_fn, container);
  if (count > kMaxMembers) count = kMaxMembers;
  std::vector<GameEntry> game;
  int host_id = -1;
  for (uint32_t i = 0; i < count; ++i) {
    const uint32_t member = rex::ppc::HostToGuestCall<uint32_t>(at_fn, container, i);
    if (member == 0) continue;
    PPCFunc* xuid_fn = Virtual(member, kXuid);
    PPCFunc* id_fn = Virtual(member, kId);
    if (!xuid_fn || !id_fn) continue;
    GameEntry e;
    e.xuid = rex::ppc::HostToGuestCall<uint64_t>(xuid_fn, member);
    e.id = static_cast<uint8_t>(rex::ppc::HostToGuestCall<uint32_t>(id_fn, member));
    // The host: member vt+40() != 0, as sub_82441F48 tests it (the game's "this PC is the host" passes its own member
    // id, sub_82441B00 = the member of the active user [gm+4], i.e. this PC's member, NOT the host's).
    if (host_id < 0)
      if (PPCFunc* host_fn = Virtual(member, kIsHost))
        if (rex::ppc::HostToGuestCall<uint32_t>(host_fn, member) != 0) host_id = e.id;
    game.push_back(e);
  }
  for (const auto& [id, slot] : PlayerSlots())
    for (auto& e : game)
      if (e.id == id && e.slot < 0) e.slot = slot;
  uint64_t own = 0;
  Be64(kSession + kOwnXuidAt, &own);
  Set(Build(game, vnet::Members(), own, host_id));
  return true;
}

}  // namespace online::game::members
