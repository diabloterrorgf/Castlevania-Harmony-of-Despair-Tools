// OpenHoD online (F7.2): guest memory access and the XNet identities of the members, for the XAM/XNet hooks and
// sessions.
//
// FillXnAddr and IpFromXnAddr are HarmonyRecomp's (src/netplay/netplay.cpp, Wrexxial and contributors,
// BSD-3-Clause; notice in OPENHOD.md); the address is the member's virtual address.

#pragma once

#include <cstdint>
#include <cstring>
#include <format>
#include <string>

#include <rex/kernel/guest_memory.h>
#include <rex/kernel/heap.h>
#include <rex/kernel/memory_view.h>
#include <rex/kernel/title_runtime.h>
#include <rex/kernel/types/status.h>

#include "guest.h"
#include "identity.h"
#include "vnet.h"

namespace online::game {

using rex::kernel::X_ERROR_FUNCTION_FAILED;
using rex::kernel::X_ERROR_INSUFFICIENT_BUFFER;
using rex::kernel::X_ERROR_IO_PENDING;
using rex::kernel::X_ERROR_SUCCESS;
using rex::kernel::X_E_INVALIDARG;
using rex::kernel::X_E_NO_SUCH_USER;
using rex::kernel::X_E_SUCCESS;

// Guest address -> host pointer (nullptr for 0 or without a runtime).
template <typename T>
T* G(uint32_t guest_address) {
  if (!guest_address) return nullptr;
  auto* memory = REX_GUEST_MEMORY();
  return memory ? memory->GetView().TranslateVirtual<T*>(guest_address) : nullptr;
}

inline uint32_t SystemAlloc(uint32_t size) {
  auto* runtime = REX_RUNTIME();
  return runtime ? runtime->GetGuestHeap().SystemHeapAlloc(size) : 0;
}

inline void SystemFree(uint32_t address) {
  if (auto* runtime = REX_RUNTIME(); runtime && address) runtime->GetGuestHeap().SystemHeapFree(address);
}

inline std::string IpText(uint32_t ip) {
  return std::format("{}.{}.{}.{}", ip >> 24, (ip >> 16) & 0xFF, (ip >> 8) & 0xFF, ip & 0xFF);
}

// Our address as the game sees it: the virtual address once in session, else loopback.
inline uint32_t LocalIp() {
  const uint32_t v = vnet::SelfAddress();
  return v ? v : 0x7F000001u;
}

inline uint64_t OnlineXuid() { return identity::XuidForPeer(vnet::SelfId()); }
inline std::string Gamertag() { return identity::Gamertag(vnet::SelfName()); }

// The member whose peer id gives this XUID (0 when none).
inline uint32_t VaddrForXuid(uint64_t xuid) {
  for (const auto& m : vnet::Members())
    if (identity::XuidForPeer(m.peer_id) == xuid) return m.vaddr;
  return 0;
}

inline void FillXnAddr(uint32_t ip, guest::XNADDR* out) {
  std::memset(out, 0, sizeof(*out));
  out->ina = ip;
  out->ina_online = ip;
  out->port_online = static_cast<uint16_t>(3074);
  uint32_t h = identity::Mix32(ip ^ 0x48524E50);
  // Locally administered unicast MAC, never zero (RakNet-style code relies on it).
  out->ab_enet[0] = 0x02;
  out->ab_enet[1] = static_cast<uint8_t>(h >> 24);
  out->ab_enet[2] = static_cast<uint8_t>(h >> 16);
  out->ab_enet[3] = static_cast<uint8_t>(ip >> 16);
  out->ab_enet[4] = static_cast<uint8_t>(ip >> 8);
  out->ab_enet[5] = static_cast<uint8_t>(ip);
  out->ab_online.ina = ip;
  out->ab_online.security_parameter_index = h | 1;
  out->ab_online.xbox_id = identity::MachineId(ip);
  out->ab_online.platform_type = 0;
}

inline uint32_t IpFromXnAddr(const guest::XNADDR& addr) {
  uint32_t ip = addr.ina;
  return ip ? ip : static_cast<uint32_t>(addr.ina_online);
}

inline uint64_t ReadXnkid(const guest::XNKID& id) { return identity::ReadXnkid(id.ab); }
inline void WriteXnkid(uint64_t value, guest::XNKID* id) { identity::WriteXnkid(value, id->ab); }

}  // namespace online::game
