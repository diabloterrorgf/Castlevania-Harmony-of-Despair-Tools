// openhod: no "Gamer Card" in an online room (HoD Tools T-recomp-fork-gamer-card). START opened a list of the members there, and A
// on one asked the console for that player's Xbox LIVE card (XamShowGamerCardUIForXUID), which nothing here can show.
//
// The panel with the members' cards (*0x8291D950 -> it) has a byte for each of its two lists that may open: +52 START, the
// Gamer Cards, +53 Y, the host's kick list. The room's pages set both when they open. The panel is asked in every frame by the
// page on top (sub_82400CF0) and drawn with its hints (sub_82400988, char_select.cpp): each clears +52 first, so
// START does nothing there and its hint is never shown. Y and the kick list are as they were. Game thread only.
#include <cstdint>

#include "../guestaddr.h"
#include "port_common.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#else
#include <rex/ppc/recompiled_code.h>
#endif

extern "C" REX_FUNC(__imp__sub_82400CF0);

PORT_FUNC(sub_82400CF0) {
  *hod::GuestAt(base, ctx.r3.u32 + 52) = 0;
  __imp__sub_82400CF0(ctx, base);
}
