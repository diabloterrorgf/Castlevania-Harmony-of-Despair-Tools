// openhod: what the ports of dllshanoa's weapon functions (dllshanoa.cpp here, written by ../gen_shanoa_ports.py) ask:
// the index her module compares for a weapon, so a mod's weapon is a glyph or a plain weapon (items/glyphw.h).
//
// The rule lives in the game executable and the ports in her module's own library, so a port finds the executable's
// export openhod_shanoa_weapon_as (items/glyphw_game.cpp) once. No export (a test host): the weapon's own index, stock.
//
// HOD_PORT_TEST (src/hod/tests/test_charmod_ports.cpp): the answer is the test's, the originals are gen_sub_X.
#pragma once
#include <cstdint>

#if defined(HOD_PORT_TEST)
#include "../../tests/gen_harness.h"
namespace openhod_shanoa {
inline uint32_t (*g_test_as)(uint32_t index) = nullptr;
inline uint32_t As(const PPCContext&, uint8_t*, uint32_t index) { return g_test_as ? g_test_as(index) : index; }
}  // namespace openhod_shanoa
#define SHANOA_ORIGINAL(name) gen_##name
#else
#include "../portexport.h"
namespace openhod_shanoa {
using AsFn = uint32_t (*)(const PPCContext* ctx, uint8_t* base, uint32_t index);
inline uint32_t As(const PPCContext& ctx, uint8_t* base, uint32_t index) {
  static const AsFn fn = openhod::PortExport<AsFn>("Shanoa's weapons", "openhod_shanoa_weapon_as");
  return fn ? fn(&ctx, base, index) : index;
}
}  // namespace openhod_shanoa
#define SHANOA_ORIGINAL(name) __imp__##name
#endif

#define PORT_FUNC(name) extern "C" REX_FUNC(name)
#define SHANOA_WEAPON(index) ::openhod_shanoa::As(ctx, base, (index))
