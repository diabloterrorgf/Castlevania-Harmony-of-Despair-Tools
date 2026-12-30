// openhod: the host's preparation page (sub_824077B8, a port: chars/wide_sites.py) asks here whether Start was pressed, once it
// is ready: the button, or the chain that leads the room into the next chapter (online/game/chain.h).
#pragma once

#include <utility>

#include <rex/ppc/context.h>

namespace hod::nextchapter {

inline bool g_start = false;   // (the game's thread: set right before the page's update, gone after it)

// `button`: sub_82445228, r3 the button, r4 the port -> r3
inline void StartPressed(PPCContext& ctx, uint8_t* base, PPCFunc* button) {
  button(ctx, base);
  if (std::exchange(g_start, false)) ctx.r3.u64 = 1;
}

}  // namespace hod::nextchapter
