// One engine suite in its OpenHoD form (build_fork.cmd): the suite's own file, unchanged, then stand-ins for the
// functions OpenHoD defines outside the engine (src/hod/behaviour/bh_levelevents.h, bh_spawn.h, bh_enemyinfo.h, bh_grab.h).
#include <cstdint>
#include "bh_itemext.h"
#if __has_include("bh_viewscroll.h")   // (a fork tree from 2026-12-22 on)
#include "bh_viewscroll.h"
#endif
#include HOD_SUITE
#include "fork_stubs.inc"
