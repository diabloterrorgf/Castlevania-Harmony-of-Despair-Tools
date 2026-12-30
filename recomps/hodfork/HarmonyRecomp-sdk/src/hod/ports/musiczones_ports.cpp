// openhod: the music manager's switch and updater as copy-ports, for music zones (musiczones.h; gen_copyport.py
// "mz_switch" / "mz_music_update"; HoD Tools LEVEL_EDITOR_FORK_SOURCE.md §2e).
// - ZoneSwitchBody: sub_82599F08 (the switch, r3 the slot) with the slot's track load replaced by the zone's track.
//   Not a hook: the game's own callers (the bosses, boss rules) keep the original; musiczones::StageTick calls this
//   one with slot 2.
// - sub_825994D0 (the per-frame updater) replaced: its two state-3 loads of +52's slot track ask
//   musiczones::SlotTrack, which is the game's load for slots -1 / 0 / 1 (so without a zone switch the updater is the
//   game's own, test_musiczones.cpp) and the zone's track for slot 2.
#include "../musiczones.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
// (the functions the two copies call: the test's fakes)
extern "C" REX_FUNC(sub_825CCDE0);
extern "C" REX_FUNC(sub_825910F0);
extern "C" REX_FUNC(sub_825912B8);
extern "C" REX_FUNC(sub_82591728);
extern "C" REX_FUNC(sub_82591790);
extern "C" REX_FUNC(sub_82591818);
extern "C" REX_FUNC(sub_82591BF0);
extern "C" REX_FUNC(sub_82596E30);
#else
#include "harmonyrecomp_funcs.h"
#define PORT_FUNC(name) REX_HOOK_RAW(name)
#endif

namespace hod::musiczones {

void ZoneSwitchBody(PPCContext& ctx, uint8_t* base) {
#include "mz_switch.inc"
}

}  // namespace hod::musiczones

PORT_FUNC(sub_825994D0) {
#include "mz_music_update.inc"
}
