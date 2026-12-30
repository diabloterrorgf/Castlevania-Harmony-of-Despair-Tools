// openhod: what the mechanic-group ports (<module>.cpp here, written by ../gen_mech_ports.py) ask before they write a state
// number to ctrl+572 themselves (HoD Tools row T-charmods-mix-mechanics). The engine lives in the game executable and the
// port in the module's own library, so it finds the export openhod_borrow_state (src/hod/behaviour/bh_host.cpp) once. An
// executable without it (a test host), or a ctrl that borrowed nothing: the module's own number.
//
// HOD_PORT_TEST (src/hod/tests/test_mech.cpp): the answer is the test's fake.
#pragma once
#include <cstdint>

#if defined(HOD_PORT_TEST)
#include "../../tests/gen_harness.h"
namespace openhod_mech {
inline int (*g_test_state)(uint8_t* base, uint32_t ctrl, int st) = nullptr;
inline uint32_t State(uint8_t* base, uint32_t ctrl, uint32_t st) {
  return g_test_state ? static_cast<uint32_t>(g_test_state(base, ctrl, static_cast<int>(st))) : st;
}
}  // namespace openhod_mech
#else
#include "../portexport.h"
namespace openhod_mech {
using StateFn = int (*)(uint8_t* base, uint32_t ctrl, int st);
inline uint32_t State(uint8_t* base, uint32_t ctrl, uint32_t st) {
  static const StateFn fn = openhod::PortExport<StateFn>("borrowed moves", "openhod_borrow_state");
  return fn ? static_cast<uint32_t>(fn(base, ctrl, static_cast<int>(st))) : st;
}
}  // namespace openhod_mech
#endif

#define PORT_FUNC(name) extern "C" REX_FUNC(name)
