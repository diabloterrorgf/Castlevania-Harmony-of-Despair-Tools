// openhod: stage layers drawn from their tiles (tilemap_game.h; T-recomp-fork-layer-tilemap): copy-ports of the stage
// size getters (sub_82592800 width, sub_82592868 height), the layer draw (sub_82593788) and the stage end
// (sub_82594AA8), each its generated body with one edit (gen_copyport.py "stage_width", "stage_height", "layer_draw",
// "stage_free"). On a stage without .tmap files each edit does nothing and the body runs as the game's.
// The layer draw has a second edit: the far background keeps its 16:9 shape on other picture shapes (widescreen.h
// FarLayerCover; nothing at 16:9).
#include <rex/ppc/context.h>
#include <rex/ppc/hook.h>
#include <rex/ppc/recompiled_code.h>

#include "../../widescreen.h"
#include "../tilemap_game.h"
#include "harmonyrecomp_funcs.h"

REX_HOOK_RAW(sub_82592800) {
#include "stage_width.inc"
}

REX_HOOK_RAW(sub_82592868) {
#include "stage_height.inc"
}

REX_HOOK_RAW(sub_82593788) {
#include "layer_draw.inc"
}

REX_HOOK_RAW(sub_82594AA8) {
#include "stage_free.inc"
}
