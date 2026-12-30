// OpenHoD: the module of a guest module handle (moduleof.h).
#include "moduleof.h"

#include "slots.h"

namespace hod::moduleof {

static char Lower(char c) { return c == '\\' ? '/' : c >= 'A' && c <= 'Z' ? char(c + 32) : c; }

bool FixedAt(uint32_t base, const std::string& path) {
  const int i = slots::IndexOf(base);
  if (i < 0 || path.empty()) return false;
  const std::string owner = slots::OwnerOf(i), want = "module " + path;   // (host.cpp RegisterModules)
  if (owner.size() != want.size()) return false;
  for (size_t k = 0; k < want.size(); k++)
    if (Lower(owner[k]) != Lower(want[k])) return false;
  return true;
}

}  // namespace hod::moduleof
