// Offline test: which loaded module a clone slot's line means (moduleof.h FixedAt). Run by run_tests.cmd.
// OfHandle itself needs the runtime's object table: the game shows it (kit of C-fork-enemy-by-module).
#include <cstdio>

#include "../moduleof.h"
#include "../slots.h"

using namespace hod;

static int g_bad = 0, g_checks = 0;
static void Check(bool ok, const char* what) {
  g_checks++;
  if (!ok) g_bad++, std::printf("FAIL %s\n", what);
}

int main() {
  const uint32_t kSlot = slots::BaseOf(5), kOther = slots::BaseOf(6);
  slots::Reset();
  Check(!moduleof::FixedAt(kSlot, "dll/enemy/dll_abcde.dll"), "no claim: a module put in a free slot is not fixed there");
  slots::ClaimAt(kSlot, "module dll/enemy/DLL_AbcDe.dll");
  Check(moduleof::FixedAt(kSlot, "dll/enemy/dll_abcde.dll"), "the module that claimed the slot, in either case of letters");
  Check(moduleof::FixedAt(kSlot, "DLL\\enemy\\dll_abcde.dll"), "either slash");
  Check(!moduleof::FixedAt(kSlot, "dll/enemy/dll_abcdf.dll"), "another module at its slot");
  Check(!moduleof::FixedAt(kSlot, "dll/enemy/dll_abcde.dl"), "a part of its path");
  Check(!moduleof::FixedAt(kSlot, ""), "no path");
  Check(!moduleof::FixedAt(kOther, "dll/enemy/dll_abcde.dll"), "its module at another slot");
  Check(!moduleof::FixedAt(kSlot + 0x10000, "dll/enemy/dll_abcde.dll"), "inside the slot, not at its base");
  Check(!moduleof::FixedAt(0x80110000u, "dll/enemy/dll_abcde.dll"), "no slot at all");
  slots::Release("module dll/enemy/DLL_AbcDe.dll");
  Check(!moduleof::FixedAt(kSlot, "dll/enemy/dll_abcde.dll"), "let go");
  std::printf("moduleof: %d checks, %d failed\n", g_checks, g_bad);
  return g_bad ? 1 : 0;
}
