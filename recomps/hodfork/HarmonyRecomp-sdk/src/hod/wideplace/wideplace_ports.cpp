// openhod: placements anywhere in a level (wideplace.h): the game's readers of a placed position past the stage loader
// (that one: levelrules/levelrules_ports.cpp). Each is the game's own body with the reading instructions changed
// (src/hod/ports/gen_copyport.py wp_*); without a wide table each reads exactly what the game reads.
#include "wideplace.h"

#include "../scriptenemy/standins.h"
#include "../stageorder/lift.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define PORT_FUNC(name) extern "C" REX_FUNC(name)
#include "../tests/gen/wideplace_callees.h"
#else
#include "harmonyrecomp_funcs.h"
#define PORT_FUNC(name) REX_HOOK_RAW(name)
extern "C" REX_FUNC(HodFloorProbe_Enemy);  // (the collision host's redirect of an enemy's floor probe: collision.cpp)
#endif

// a player is made at the start of its seat (r4)
PORT_FUNC(sub_8245C990) {
  ::hod::wideplace::Start start;
#include "../ports/wp_player_make.inc"
}
// a player's way back in multiplayer: where its last gimmick record stood, else its seat's start
PORT_FUNC(sub_82378650) {
  ::hod::wideplace::Start start;
#include "../ports/wp_player_return.inc"
}
// magnetHook: the draw, and the room and grab points of its update
PORT_FUNC(sub_82398E00) {
#include "../ports/wp_hook_draw.inc"
}
PORT_FUNC(sub_82398EE8) {
#include "../ports/wp_hook_update.inc"
}
// moveFloor, moveFloor2: the set-up (the first point) and the way to the next point
PORT_FUNC(sub_8239BEB8) {
#include "../ports/wp_floor_setup.inc"
}
PORT_FUNC(sub_8239C2D0) {
  bool stops = false;   // (a script's lift: stageorder/lift.h)
#include "../ports/wp_floor_move.inc"
}
// an enemy's drop to the floor below it at its start (dula00, ent): its whole position, not the low 16 bits of it
// OpenHoD: a script enemy that hangs in the air stays there (scriptenemy/brain.h Kind::hangs): for this one question the game sees one
// that walls don't hold (+293), as it leaves its own fliers alone; all else goes as ever
namespace {
struct NotHeld {
  uint8_t* base;
  uint32_t at = 0;
  uint8_t was = 0;
  NotHeld(uint8_t* b, uint32_t enemy) : base(b) {
    if (!::hod::scriptenemy::Hangs(enemy)) return;
    at = enemy + 293, was = REX_LOAD_U8(at);
    REX_STORE_U8(at, 0);
  }
  ~NotHeld() {
    if (at) REX_STORE_U8(at, was);
  }
  NotHeld(const NotHeld&) = delete;
};
}  // namespace
PORT_FUNC(sub_82240970) {
  const NotHeld hangs(base, ctx.r3.u32);
#include "../ports/wp_floor_snap.inc"
}
