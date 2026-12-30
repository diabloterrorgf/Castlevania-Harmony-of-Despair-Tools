// OpenHoD: the program's half of a Windows build whose translated code is a DLL of its own (cmake/game_dll.cmake). A player's PC makes that
// DLL from its own copy of the game (HoD Tools' docs/research/WINDOWS_BUILD_ON_PC_PLAN.md), so this program holds none of it.
#ifdef _WIN32
#include <rex/kernel/recompiled_module.h>

// openhod_game.dll's (generated/default/harmonyrecomp_init.cpp)
extern __declspec(dllimport) const rex::ppc::PPCImage kPPCImageConfig;

rex::kernel::RecompiledModule& GetRecompiledModule() {
  static rex::kernel::RecompiledModule module("harmonyrecomp", kPPCImageConfig);
  return module;
}
#endif  // _WIN32
