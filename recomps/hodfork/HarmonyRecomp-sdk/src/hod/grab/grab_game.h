// openhod: enemies held and thrown by a player, the game side (grab_game.cpp; grab.h has the rules and the table).
#pragma once

#include <cstdint>

#include <rex/ppc/context.h>

#include "grab.h"

namespace hod::grab {

// At boot (harmonyrecomp_app.h, title update 2 builds): the stage hooks (the drain)
void Arm(bool title_update);

// ---- the actions, only on the drain (the stage task's update, the game's own thread, in a playing stage)
// player, enemy: entity handles. allow_fixed: the author's yes for an enemy that belongs to its spot
Why GrabEnemy(uint32_t player, uint32_t enemy, const HoldArgs& a, bool allow_fixed = false);
Why ReleaseHeld(uint32_t player, End why = End::kReleased);
// (Offset and Throw need nothing of the game: grab.h)

// ---- the scripts' side (behaviour/bh_grab.h), all on the drain, in a playing stage
struct Scripts {
  bool (*waiting)() = nullptr;                 // calls are queued (any drain, also with nobody held)
  void (*drain)(uint8_t* base) = nullptr;      // runs them: GrabEnemy, Offset, Throw, ReleaseHeld
  // after those, on every drain with a held or thrown enemy, a call or an event: what was told since the last one
  void (*events)(uint8_t* base, const std::vector<Event>& told) = nullptr;
};
void SetScripts(const Scripts& s);   // once, at boot

// The stage task's state (0: not readable); task: the argument of its enter, update and leave
constexpr uint32_t kStatePlaying = 11, kStateClosing = 20;
uint32_t TaskState(const uint8_t* b, uint32_t task);

// ---- what an enemy is (hod.enemy_info: behaviour/bh_enemyinfo.h; §2.1). Reads only, any thread. Plain data: a script
// call still has it when the script's own error leaves the call.
struct Info {
  uint32_t handle = 0;         // its entity handle
  char record[33] = {};        // its record name ("" none)
  char base[33] = {};          // a copy: the record name it was made from; else as record
  bool has_uuid = false;
  uint8_t uuid[16] = {};
  bool boss = false;
  bool object = false;         // a level's own thing, no enemy (scriptenemy/standins.h IsObject)
  int number = -1;             // its number in the stage, the same on every PC (+552); -1: none
  Allow allow = Allow::kDefault;   // the authors' switch as it applies to this enemy (grab_switch.h)
  int8_t flying = -1;          // 1: it does not fall by itself now, 0: it does; -1: not started yet, not known
  Why why = Why::kNotEnemy;    // kOk: GrabEnemy would take it now (the player's own state is not asked)
};
// obj: the enemy's object. False: no live enemy there
bool InfoOf(uint32_t obj, Info* out);

// ---- the game's own breakable things: what a stage places as a candle (lamps, torches, urns, clocks, statues with a
// light ...: gimmicks candle and candleDlc, one code; T-recomp-fork-grab-objects). Entry::thing says how a grab of one goes
struct Thing {
  uint32_t handle = 0, obj = 0;   // its entity handle and object
  uint32_t index = 0;             // its place in the stage's list of gimmicks: the same on every PC
  const char* kind = "";          // "candle"
  float x = 0, y = 0;             // the middle of its bottom edge, stage pixels
  float w = 0, h = 0;
  Why why = Why::kOk;             // kOk: GrabThing would take it now
};
// The whole ones whose box meets (x, y) grown by hw, hh; the nearest first. Reads only, any thread
std::vector<Thing> ThingsNear(float x, float y, float hw, float hh);
// What GrabThing would answer for this entity (the player's own state is not asked), and the thing when it is one
Why ThingOf(uint32_t handle, Thing* out);
bool ThingOfIndex(uint32_t index, Thing* out);
// On the drain, as GrabEnemy. kFixed: something of the stage no grab can take; kDying: it is broken
Why GrabThing(uint32_t player, uint32_t handle, const HoldArgs& a);

// ---- the authors' switch "Can be grabbed" (grab_switch.h)
// At boot (host.cpp, after levelrules::Boot): kinds\enemy_grab.txt when HOD_FEATURES names "enemy-grab"
void BootSwitches();
// The spawn's end (sub_8224C478 port, levelrules_ports.cpp; not for run-time spawns): name / x / y as the spawn got
// them (r3 / r4 / r5), handle the new enemy (0 none). A placement with a row of the running stage keeps its switch.
void Spawned(uint8_t* base, uint32_t name, int32_t x, int32_t y, uint32_t handle);

// ---- online (src/online/game/grabsync_game.cpp). The game thread, in a stage, between two object updates
struct Net {
  Why (*may)(uint32_t enemy);                     // kOk: GrabEnemy may hold it; it then waits (Entry::pending). Any thread
  void (*held)(uint32_t serial, uint32_t enemy);  // it does: Confirm now or later, or EndGrab
  Why (*thing_may)(uint32_t index);               // the same for a thing, by its index
  void (*thing_held)(uint32_t serial, uint32_t index);
};
void SetNet(const Net* net);   // nullptr: no grab online (kOnline)
Why CheckEnemy(uint32_t enemy, bool allow_fixed = false);   // the enemy alone: could it be grabbed now
Why CheckForOther(uint32_t enemy);   // another PC, where its own rules allow it, asks for this one of ours: may it have it
// A copy of another PC's grab; its serial (0: not possible now)
uint32_t HoldCopy(uint32_t player, uint32_t enemy, const HoldArgs& a);
uint32_t HoldThingCopy(uint32_t player, uint32_t index, const HoldArgs& a);
// One without a copy's entry whose grab ended there (no numbers: where it stands). Also one whose picture still loads
void BreakThing(uint32_t index, float x, float y);
// Any grab, held or thrown, over now: put down, its own AI goes on
void EndGrab(uint32_t serial, End why);
void PlaceEnemy(uint32_t enemy, float x, float y);

// ---- the game's own functions ask these (ports/gen_copyport.py lr_base_update, grab_think; grab_ports.cpp).
// One atomic load when nobody grabs.
bool HeldUpdateStep(PPCContext& ctx, uint8_t* base, uint32_t obj, double dt);
bool HeldThinkStep(PPCContext& ctx, uint8_t* base, uint32_t obj, double dt);
// The think of a candle (82381638: r3 it, f1 the frame time): true = it is held or flies, and has its place of this frame:
// nothing may hit it, so the think must not ask
bool ThingThinkStep(PPCContext& ctx, uint8_t* base, uint32_t obj, double dt);
// Before the think of an enemy a grab put down (ClassRule::after)
void PutDownStep(PPCContext& ctx, uint8_t* base, uint32_t obj);

// The base update (82241300, f1 the frame time) after the pending damage: true = no status, target, move or extras this
// frame (a class with ClassRule::extras_held: its extras ran)
inline bool HeldUpdate(PPCContext& ctx, uint8_t* base, uint32_t obj, double dt) {
  return Any() && HeldUpdateStep(ctx, base, obj, dt);
}
// The base think (822417E0) after poison and curse: true = our step ran instead of the class's think and its collision
inline bool HeldThink(PPCContext& ctx, uint8_t* base, uint32_t obj, double dt) {
  if (Any() && HeldThinkStep(ctx, base, obj, dt)) return true;
  if (AnyPutDown()) PutDownStep(ctx, base, obj);
  return false;
}

}  // namespace hod::grab
