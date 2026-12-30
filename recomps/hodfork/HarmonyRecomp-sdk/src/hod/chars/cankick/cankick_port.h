// openhod: what the player modules' TryJumpKick ports (<module>.cpp here, written by ../gen_cankick_ports.py) ask
// after their stock call of ctrl vtable entry 150 (HoD Tools row T-recomp-fork-cankick-port).
//
// The behaviour engine's can_kick modifier works out, before each player update, whether that player may dive kick
// (vendored features.h behaviour_kick_live). The engine lives in the game executable and each port in its module's
// own library, so the port finds the executable's export openhod_can_kick_answer (src/hod/behaviour/bh_host.cpp) once
// and asks it with the player's ctrl: -1 (no answer this update) keeps the stub's r3, else r3 is the answer, 0 or 1.
// No guest memory is written: a host whose executable has no such export (a test host) runs every module as stock.
//
// HOD_PORT_TEST (src/hod/tests/test_cankick.cpp): the answer is the test's fake; the generated macros come from
// gen_harness.h, which the test includes first.
#pragma once
#include <cstdint>

#if defined(HOD_PORT_TEST)
#include "../../tests/gen_harness.h"
namespace openhod_cankick {
inline int (*g_test_answer)(uint32_t ctrl) = nullptr;
inline int Ask(uint32_t ctrl) { return g_test_answer ? g_test_answer(ctrl) : -1; }
}  // namespace openhod_cankick
#else
#include "../portexport.h"
namespace openhod_cankick {
using AnswerFn = int (*)(uint32_t ctrl);
inline int Ask(uint32_t ctrl) {
  static const AnswerFn fn = openhod::PortExport<AnswerFn>("can kick", "openhod_can_kick_answer");
  return fn ? fn(ctrl) : -1;
}
}  // namespace openhod_cankick
#endif

namespace openhod_cankick {
// r3 after the stock call: the engine's answer for ctrl when it has one, else as the stub left it
inline uint64_t Answer(uint32_t ctrl, uint64_t r3) {
  const int a = Ask(ctrl);
  return a < 0 ? r3 : (a ? 1u : 0u);
}
}  // namespace openhod_cankick

#define PORT_FUNC(name) extern "C" REX_FUNC(name)
