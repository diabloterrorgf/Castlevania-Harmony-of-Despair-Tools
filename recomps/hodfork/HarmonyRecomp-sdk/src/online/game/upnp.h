// OpenHoD online (F7.4): opens our UDP port on the router (docs/research/F7_ONLINE.md §8 in the HoD Tools repo). Two roads are asked
// side by side: PCP and NAT-PMP (portmap.h, every system) and UPnP (Windows only, through its own IUPnPNAT COM object). Whichever
// has the port first keeps it; the other one then asks for nothing. Only for a start that listens on IP and asked for it
// (launch.h: hosts by default, joiners with --hod.upnp=true). The setting's name is older than the first road.
#pragma once

#include <cstdint>
#include <functional>
#include <string>

#include "portmap.h"

namespace online::game::upnp {

struct Result {
  bool mapped = false;       // the router took the mapping
  std::string external_ip;   // the router's public address (empty when not mapped or unknown)
  uint16_t external_port = 0;  // the port outside: not always ours (0 when not mapped)
  std::string lan_ip;        // this PC's address on the default route (empty when unknown)
  std::string by;            // "PCP", "NAT-PMP" or "UPnP"
  bool behind = false;       // the router's own outside address is not a public one: no port of it can be reached from outside
  std::string note;          // why it did not map, for the log
  uint16_t stale_left = 0;   // one of those that stays for now: the other road's mapping may be this very one
  int stale_removed = 0;     // mappings a crashed OpenHoD on this PC had left, removed first (upnp.cpp, lease)
};

// Opens UDP `port` to this PC. Blocks until a road has it or both have given up: 1.3 s without an answer to PCP and NAT-PMP (2.5 s
// from a slow router), and on Windows as long as it looks for a UPnP router (a few seconds). `changed` is told from
// another thread what becomes of the port while it is held (PCP and NAT-PMP: portmap.h, Event).
Result Map(uint16_t port, std::function<void(const portmap::Event&)> changed = {});
// Closes the port Map() opened (nothing when it opened none).
void Unmap();

// This PC's address on the default route ("" when unknown). Sends nothing (a UDP connect only picks the route).
std::string LanAddress();

// Kits and tests: a stand-in router is asked in place of the real one (test_gateway.h).
bool TestGateway(uint32_t* ip = nullptr, uint16_t* port = nullptr);

// The UPnP road, as Map() runs it on a thread of its own: look for the router, then ask take() whether the port is still wanted.
// keep() is the outside port of the other road's mapping, which must not be taken for a stale one of ours.
struct Gate {
  std::function<bool()> take;
  std::function<uint16_t()> keep;
};
// For the tests: other roads than the real ones (upnp empty: none).
struct Parts {
  portmap::Options router;
  std::function<Result(uint16_t port, const std::string& lan, const Gate& gate)> upnp;
  std::function<void(uint16_t port)> upnp_remove;
};
void SetPartsForTest(const Parts* parts);

}  // namespace online::game::upnp
