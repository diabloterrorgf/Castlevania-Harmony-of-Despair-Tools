// openhod: no "Gamer Card" in an online room (ports/no_live_card.cpp): the panel is asked with START's list never allowed, the
// kick list as the page set it, and its answer comes back. The panel's own function is a fake that opens as the game's does.
#include "gen_harness.h"

#include <cstdio>

namespace {
constexpr u32 kPanel = 0x40010000, kStack = 0x40100000, kStackSize = 0x10000;
int g_failures = 0;
#define CHECK(x) ((x) ? void() : (++g_failures, void(std::printf("FAIL line %d: %s\n", __LINE__, #x))))
gen_harness::GuestMem* g_m = nullptr;
u32 g_button = 0;
}  // namespace

// (82400CF0 at loc_824010C0: START 5 with +52 opens list 1, else Y 16 with +53 list 2; 1: the panel is busy)
extern "C" REX_FUNC(__imp__sub_82400CF0) {
  CHECK(ctx.r3.u32 == kPanel);
  if (g_button == 5 && g_m->R8(kPanel + 52)) g_m->W32(kPanel + 36, 1);
  if (g_button == 16 && g_m->R8(kPanel + 53)) g_m->W32(kPanel + 36, 2);
  ctx.r3.u64 = g_m->R32(kPanel + 36) != 0;
}
extern "C" REX_FUNC(sub_82400CF0);

namespace {
// The list that is open after `button` on a page that allows both, or START's alone (a guest's).
u32 Press(u32 button, bool host) {
  g_m->W32(kPanel + 36, 0), g_m->W8(kPanel + 52, 1), g_m->W8(kPanel + 53, host);
  g_button = button;
  PPCContext c = gen_harness::NewContext(kStack + kStackSize - 0x100);
  c.r3.u64 = kPanel;
  sub_82400CF0(c, g_m->base());
  CHECK(g_m->R8(kPanel + 52) == 0 && g_m->R8(kPanel + 53) == host);
  CHECK(c.r3.u32 == (g_m->R32(kPanel + 36) != 0));
  return g_m->R32(kPanel + 36);
}
}  // namespace

int main() {
  gen_harness::GuestMem mem;
  g_m = &mem;
  mem.Map(kPanel, 0x1000);
  mem.Map(kStack, kStackSize);
  for (const bool host : {true, false}) {
    CHECK(Press(5, host) == 0);
    CHECK(Press(16, host) == (host ? 2u : 0u));
    CHECK(Press(0, host) == 0);
  }
  std::printf(g_failures ? "test_no_live_card: %d FAILED\n" : "test_no_live_card: ok\n", g_failures);
  return g_failures ? 1 : 0;
}
