// OpenHoD online: the address a host's join string has when no router forwards the port (upnp.h LanAddress), on every system.
#include <cstdint>
#include <cstdio>
#include <string>

#include "../game/upnp.h"

int main() {
  const std::string at = online::game::upnp::LanAddress();
  std::printf("  this device: %s\n", at.empty() ? "no network" : "an address");
  unsigned a = 0, b = 0, c = 0, d = 0;
  char more = 0;
  const bool ok = at.empty() || (std::sscanf(at.c_str(), "%u.%u.%u.%u%c", &a, &b, &c, &d, &more) == 4 && a != 0 && a != 127 && a < 224 &&
                                 b < 256 && c < 256 && d < 256);
  if (!ok) std::printf("FAIL: '%s'\n", at.c_str());
#if defined(HOD_NEEDS_NETWORK)
  if (at.empty()) return std::printf("FAIL: no address\n"), 1;
#endif
  std::printf("lan address: %d failed\n", ok ? 0 : 1);
  return ok ? 0 : 1;
}
