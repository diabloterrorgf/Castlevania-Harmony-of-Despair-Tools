// openhod: boss rooms (T-recomp-fork-bossroom-core; HoD Tools docs/research/OPENHOD_MODDING_GAPS.md §4a, RE facts
// §4b). A level's boss room is one room (the map cell's room byte) of one stage: its doors are open before the fight,
// shut while a player is in the room and a bound enemy lives, and open again when every bound enemy is beaten; then
// the room's end runs (the game's own clear, the boss chest, or nothing).
//
// - The table: <HOD_FEATURE_DATA>\kinds\boss_rooms.txt (written by the Mod Loader for OpenHoD installs), read once at
//   boot when HOD_FEATURES names "boss-rooms". Without it nothing here acts and the ports run as the game.
// - Doors: placements of bossDoor / shutterV / shutterH, recorded where the game makes every gimmick (sub_82377770,
//   after its params call: bossroom_game.cpp). For each class "on" (522, +20 = 1) opens and "off" shuts again (a
//   placed door is shut: §4b), so a door is sent "on" at the stage's start, "off" when the fight starts and "on" when
//   it ends, through the game's own message (levelevents/gimmick_msg.h).
// - Bound enemies: every need / boss row (boss_rules) whose enemy spawns in the room, and the room's bind rows,
//   recorded at the spawn's end (levelrules_ports.cpp). Beaten as the boss rules count it: seen dying (+466) or defeated
//   (+467); a placement gone without dying counts for a need or bind row, not for a boss row.
//   Every bound enemy beaten before anyone came in: idle -> done at once, with the room's end. A boss row's enemy gone
//   without dying and no other left: after about 5 s the room is idle again (doors open, no end), not shut for good.
// - The state machine (idle -> fight -> done, per room per stage run) runs at the stage update's entry, every stage
//   frame, from every player's room (remote copies too), so online every machine seals, opens and clears itself (no
//   net message: §4a "Online").
// Nothing here writes a game value; it reads and calls the game's own functions.
#pragma once

#include <cstddef>
#include <cstdint>
#include <string>

#include <rex/ppc/context.h>

namespace hod::bossroom {

// Reads kinds\boss_rooms.txt when HOD_FEATURES names "boss-rooms" (once per process; one "kinds: boss_rooms ..." line)
void Boot();
bool On();

// The gimmick make (sub_82377770) after the new gimmick's params call: obj the gimmick, name its name (the
// placement's text; leading '+' link marks skipped here), x / y the gimmick record's words as the game passes them
void GimmickMade(uint8_t* base, uint32_t obj, uint32_t name, int32_t x, int32_t y);
// The enemy spawn's end (sub_8224C478; r3 name, r4 x, r5 y as the spawn got them; handle the new enemy, 0 none)
void EnemySpawned(uint8_t* base, uint32_t name, int32_t x, int32_t y, uint32_t handle);
// Whether a bind row of the running stage names this placement (the spawn's r3 name, r4 x, r5 y). False with the rows
// off and in Survival
bool BindsEnemy(uint8_t* base, uint32_t name, int32_t x, int32_t y);
// The stage update's entry (sub_825950B0): rooms, doors, ends. ctx: the game's calls (saved and put back)
void StageTick(PPCContext& ctx, uint8_t* base);
// The stage task's enter: a new stage run (every room idle, the bound enemies of the run before dropped)
void StageEnter();
// The stage task's leave (a quit, a game over, the clear's exit): the camera lock and the HP bar released (StageTick
// no longer runs, and the overlay layer would keep drawing the last bar over the menus)
void StageLeave();

// ---- camera lock (T-recomp-fork-bossroom-camera; §4b "Camera")
// The scroll setter sub_82598150 is the one writer of the view's scroll (+736 / +740 of [0x8291D9B8]): the clamp
// sub_82598780, the follow, the timed-move and intro-pan lerps and the fit-whole-stage view all end in it. Its port
// (bossroom_game.cpp, ports/br_scroll_set.inc) calls ClampScroll with the scroll it is about to store (x, y: world px x
// zoom, y down, before the setter's negation). While this machine's local player stands in a room that fights with
// the `cam` flag, the scroll is kept inside the room's cell rect x zoom (a room narrower or lower than the view centres
// on that axis), then inside the stage as the stock clamp keeps it. Otherwise it is left as the game made it.
void ClampScroll(uint8_t* base, double& x, double& y);
// In Survival no room fights: there a room with a `hold` row holds the view while the local player stands in it (feature
// survival-camera; HoD Tools T-recomp-fork-survival-camera). Without such a row Survival's camera is the game's.
// pure: one axis. v the scroll, lo / hi the room's px edges (hi exclusive), smin the stock clamp's min (scroll units),
// stage the stage's px size, view the back buffer's size, zoom the view's zoom
double ClampAxis(double v, double lo, double hi, double smin, double stage, double view, double zoom);

// ---- HP bar (T-recomp-fork-bossroom-bar; §4a "HP bar")
// While this machine's first local player stands in a fighting room with the `bar` flag, StageTick publishes the bar:
// the live bound enemies' HP (enemy +0x98, at least 0) over their HP at the fight start (the sum of their max HP,
// enemy +0x9C, or more when the HP read higher: the bar never runs over full). Hidden outside the fight. The overlay
// layer (bh_host.cpp) draws it on the UI thread from BarNow.
struct Bar {
  float frac = 0;       // 0..1
  const char* label;    // the row's label as written ("" none): text-key lookup is the drawer's
  bool literal;         // the label was quoted text (no lookup)
};
// a room row has the bar flag (set by the parse; read-only after it): the overlay layer boots for it
bool AnyBar();
// the bar to draw now (any thread); false: none
bool BarNow(Bar* out);
// pure: the bar's fraction from the live HP sum and the fight's full HP
float BarFrac(double hp, double full);

// ---- the game's calls (bossroom_game.cpp; the tests link fakes)
namespace game {
// The game's own 522 to a gimmick (gimmick_msg.h): true when posted
bool SendOnOff(PPCContext& ctx, uint8_t* base, uint32_t handle, bool on);
// The boss chest's call sub_823773D0 (message 533 to the stage's boss chest; no clear flag: §4b)
void BossChest(PPCContext& ctx, uint8_t* base);
// The stage's px size as the stock scroll clamp reads it (sub_82592800 / sub_82592868, tile map stages included)
void StageSize(PPCContext& ctx, uint8_t* base, uint32_t& w, uint32_t& h);
}  // namespace game

// ---- for tests (test_bossroom.cpp)
bool ParseForTest(const std::string& text, char* why, size_t whyn);
void ResetForTest();
// the state of the n-th room row: 0 idle, 1 fight, 2 done (-1 no such row)
int RoomStateForTest(int n);
// the camera rect StageTick published, in cells (x0, y0, x1, y1 exclusive); false when none
bool CamRectForTest(int out[4]);
// the bar StageTick published: its fraction, or -1 when none
float BarForTest();

}  // namespace hod::bossroom
