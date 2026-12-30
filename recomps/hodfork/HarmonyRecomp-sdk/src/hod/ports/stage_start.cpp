// openhod: the stage manager's state machine (sub_82592B18) as a copy-port (gen_copyport.py "stage_start": its
// generated body with its edits): when a stage starts outside Survival, its limit is the one its chapter asks for
// (hod::stagetime::Limit, from the Mod Loader's kinds\stage_time.txt), else the game's own 1800.0. Every other line is
// the game's generated code (T-recomp-fork-f5-stage-time; TIME_LIMIT.md §2.1), but for state 3's call of the tile map's
// page pump (tilemap_game.h; T-recomp-fork-layer-tilemap) and the note of the START window for the game API (uiwin.h).
#include <rex/ppc/context.h>
#include <rex/ppc/hook.h>
#include <rex/ppc/recompiled_code.h>

#include "../stagetime.h"
#include "../tilemap_game.h"
#include "../uiwin.h"
#include "harmonyrecomp_funcs.h"
#include "sysmenu.h"

REX_HOOK_RAW(sub_82592B18) {
#include "stage_start.inc"
}
