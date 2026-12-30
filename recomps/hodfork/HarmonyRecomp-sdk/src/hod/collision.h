// openhod: extra collision in the game's own collision code (T-recomp-fork-collision; HoD Tools
// docs/research/LEVEL_EDITOR_FORK_SOURCE.md §2a/§2b). The engine kind collision_shapes (half and quarter blocks, free
// bodies, one-way walls and floors, player-only stairs: the Mod Loader's <HOD_FEATURE_DATA>\kinds\collision_shapes.txt)
// is answered by source ports of the game's cell read and its four probes (collision_ports.h), not by stand-ins.
//
// - With no table published (a stage without shapes, a start without the kind file, or the boot check failed), every
//   port is the game's own function: the ports call the generated __imp__sub_* at once.
// - The table of the stage being started is published at the stage task's enter (one pointer, collshapes::g_table);
//   tables are never freed while the game runs, so a probe on another thread that still reads the previous one is safe.
// - Callers that need another answer than the plain one call their own function, chosen at build time:
//   harmonyrecomp_hodcollision.toml ([[call_redirect]], the SDK's codegen key) names, per calling function, the variants
//   below (enemy code: player-only shapes are air; the ground class: a one-way floor's top row is solid ground and
//   one-way stairs have support). Functions that need another answer at only some of their calls are copied from the
//   game with those calls changed (collision_gen.cpp: the ground class, the walk check, the push-out scans), passing
//   what the call needs as arguments. Nothing reads a caller's return address or registers.
#pragma once

#include <cstdint>
#include <vector>

#include <rex/ppc/context.h>
#include <rex/ppc/recompiled_code.h>

namespace rex::kernel {
class TitleRuntime;
}

namespace hod::collision {

// Reads the kind file and runs the boot check (the ports against the game's functions, no table). It runs before
// behaviour::Boot: the game's probes it runs on scratch memory call the cell read's hub hook, which must not be armed
// yet (the hub checks the game's code once, at an armed hook's first call). Without the kind file it does nothing and
// logs nothing. Once per process.
void CheckBoot();

// After behaviour::Boot and a passed CheckBoot: builds the shapes made by cell_height functions (the behaviour engine)
// and subscribes the stage enter. Once per process.
void Boot(rex::kernel::TitleRuntime& title);

// On: the kind file was read and the boot check passed (tables are published at stage enters).
bool On();

// ---- for the copy-ports (collision_gen.cpp, src/hod/gen_collision.py): each passes what its call needs as arguments
// The walk check's cell read (sub_82455AD0's at 82455F74), its samples starting at the body's top row ytop.
void CellReadWalk(PPCContext& ctx, uint8_t* base, int32_t ytop);
// The push-out scans' wall probe (sub_82456280's right probe, sub_82456668's left): rows above body_top don't count.
void WallProbePush(PPCContext& ctx, uint8_t* base, bool left, int32_t body_top);
// The body's top row for WallProbePush: the player object self (its top edge at +0x984) at y, as the proxy's
// scan_body_top; INT32_MIN (every row counts) with no table published or no object.
int32_t PushBodyTop(uint8_t* base, uint32_t self, double y);
// The walk check's body, copied from the game (collision_gen.cpp): *dir gets its controller's answer (vt+648), which
// picks the edge it samples. collision.cpp's sub_82455AD0 runs it, then the one-way wall rule.
void WalkCheckBody(PPCContext& ctx, uint8_t* base, uint32_t* dir);

// A script's changed blocks (stageorder/stageorder_game.cpp, the game's thread): the block `cell` of the running stage (y * w + x) has the code
// of the block `from` of the level as made (kNoCell: none) from now on, and keeps the shape that code has there. as_made: the stage's
// grid before the first change (room << 8 | code). Without a table of shapes nothing is done.
inline constexpr uint32_t kNoCell = 0xFFFFFFFFu;
void ShowCell(uint32_t cell, uint32_t from, uint32_t w, const std::vector<uint16_t>& as_made);

}  // namespace hod::collision

// The cell read's end of the behaviour hub's chain at sub_823C31D8 (gen_bh_hooks.py PORTED: the hook's original) and
// the redirect variants (harmonyrecomp_hodcollision.toml). Each has the generated functions' signature.
extern "C" {
REX_FUNC(HodCellRead_Game);     // every caller without one of its own
REX_FUNC(HodCellRead_Enemy);    // the game's enemy code: player-only shapes read as air
REX_FUNC(HodCellRead_Ground);   // the ground class sub_82454AA8
REX_FUNC(HodCellRead_Hazard);   // the player's hazard check sub_8244BB88: water + hazard bodies hurt
REX_FUNC(HodFloorProbe_Enemy);  // sub_823C2D80 for enemy code
REX_FUNC(HodCeilProbe_Enemy);   // sub_823C29C8 for enemy code
REX_FUNC(HodWallProbeL_Enemy);  // sub_823C2468 for enemy code
REX_FUNC(HodWallProbeR_Enemy);  // sub_823C2720 for enemy code
REX_FUNC(HodWallProbeL_Standin);  // the same two for the DLC enemies' stand-in sub_82252E88 (wallturn.h)
REX_FUNC(HodWallProbeR_Standin);
}
