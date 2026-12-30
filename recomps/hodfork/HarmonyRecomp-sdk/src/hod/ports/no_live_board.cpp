// openhod: no message box about Xbox LIVE's leaderboards after a stage (HoD Tools B-fork-live-box-after-stage). There are no
// such leaderboards: online play answers their requests itself and sends nothing (online/game/sessions.cpp).
//
// The page behind the stage's end (book page 38, sub_8241F778) would post the score. Its job (page +160; made by sub_8241FCF8,
// stepped by sub_8241FFC0) shows its boxes with sub_82420B88(job, text id, kind), which nothing else calls:
//   0x100272 "You must sign in to Xbox LIVE to count towards your leaderboards.": each cleared stage with online play off
//            (GameData +4028 = 2, no replay). It stood there for a second and went by itself.
//   0x100276 "Failed to overwrite ranking.", 0x100277 "Upload failed.": the post went wrong.
// These three are not made. The job goes on as it was: it waits its second and ends (its box, +0, may be null everywhere).
// The best time, the high score and the save are the stage task's (sub_82479998), before this page. Game thread only.
#include <cstdint>

#include "../guestaddr.h"
#include "port_common.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#else
#include <rex/ppc/recompiled_code.h>
#endif

extern "C" REX_FUNC(__imp__sub_82420B88);
extern "C" REX_FUNC(sub_823DBB88);  // a box goes

namespace {
constexpr bool AboutTheBoards(uint32_t text) { return text == 0x100272 || text == 0x100276 || text == 0x100277; }
}  // namespace

PORT_FUNC(sub_82420B88) {
  if (!AboutTheBoards(ctx.r4.u32)) return __imp__sub_82420B88(ctx, base);
  // the box before it (the upload's progress) goes, as in the game's function
  auto* box = reinterpret_cast<volatile uint32_t*>(hod::GuestAt(base, ctx.r3.u32));
  const uint32_t old = __builtin_bswap32(*box);
  if (!old) return;
  *box = 0;
  ctx.r3.u64 = old;
  sub_823DBB88(ctx, base);
}
