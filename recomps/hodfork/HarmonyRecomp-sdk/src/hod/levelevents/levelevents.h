// openhod: level events from the game's own code (T-recomp-fork-room-events; HoD Tools
// docs/research/OPENHOD_MODDING_GAPS.md §3a): room_changed, boss_defeated, stage_cleared and gimmick, for the game
// API (its events, API 11) and the behaviour engine (Lua / WASM hod.on, through a sink bh_host.cpp sets).
//
// Sources (reads only; nothing here writes a game value):
//   - the stage update sub_825950B0 (copy-port lr_stage_update.inc): StageTick at its entry (each player's room),
//     Clear at its clear test (the stock result and the level rules' result: boss_defeated, stage_cleared). The
//     stage's boss is the game's own (the boss slot holder's +467: the stock result) or the boss rows' (a level's
//     boss row makes any class the stage boss, and most classes never set +467: levelrules::StageBossDown);
//   - the game's message post sub_825BECC0 (hooks.toml message_post): 521 / 522 to a gimmick (gimmick). The hook is
//     subscribed only while someone wants the gimmick event (an API event subscriber, a behaviour handler).
//     While the API is armed the same hook also notes message 260, an item given to a player (api/api_gives.h).
// Reads go through the API model (model::), the facts' one home. Without the API configured (no model) nothing is
// read and no event is made; the ports then run as the game.
#pragma once

#include <cstdint>

namespace hod::levelevents {

enum class Kind : uint8_t { kRoomChanged, kBossDefeated, kStageCleared, kGimmick, kBossRoom };
enum class How : uint8_t { kBoss, kRules, kScript };   // stage_cleared's how
enum class Msg : uint8_t { kTrigger, kOn, kOff };      // gimmick's message

// One event as the sinks get it (guest objects and game handles; the sinks make their own handles)
struct Event {
  Kind kind;
  // room_changed: the player object, its seat (0-5), local (1 this machine's, 0 a remote copy, -1 unknown)
  uint32_t player = 0;
  int32_t seat = -1, local = -1;
  int32_t room = 0, from = -1;   // (from -1: the first reading this stage run)
  // boss_defeated: the boss's handle and object
  uint32_t handle = 0, object = 0;
  How how = How::kBoss;
  // gimmick: the target's handle and object (handle / object above), the message, the sender's handle (0 none) and
  // object (0: none or gone)
  Msg msg = Msg::kTrigger;
  uint32_t from_handle = 0, from_object = 0;
  uint32_t from_kind = 0;   // (the sender's entity kind word: 0x2 player, 0x4 enemy, else another entity)
  // boss_room: the room (above) and its new state (false 'fight', true 'done')
  bool done = false;
};

// The behaviour engine's side (bh_host.cpp): push takes an event on any game worker (quick, no game lock); wants
// says whether a loaded mod has a handler of that kind now. Null: no behaviour engine.
struct Sink {
  void (*push)(const Event& e) = nullptr;
  bool (*wants)(Kind k) = nullptr;
};
void SetSink(Sink s);

// ---- the stage update's port (sub_825950B0)
// At its entry (r26 = the stage manager): the players' rooms; subscribes / drops the message hook as needed.
void StageTick(uint8_t* base);
// At its clear test: stock = the game's own result (the boss slot holder's +467), rules = after the level rules
// (levelrules::StageClear). Returns the result the game acts on (rules, or 1 while a clear is requested: row 2).
uint32_t Clear(uint8_t* base, uint32_t stock, uint32_t rules);
// stage_cleared's how for the frame the clear came: the game's own boss (the stock result decided), the level rules
// (rules set): 'boss' when the stage's boss rows are all beaten, else 'rules' (need rows only), else a script's request
inline How ClearHow(uint32_t stock, uint32_t rules, bool boss_rows_down) {
  if ((stock & 0xFF) && (rules & 0xFF) == (stock & 0xFF)) return How::kBoss;
  if (rules & 0xFF) return boss_rows_down ? How::kBoss : How::kRules;
  return How::kScript;
}

// ---- the clear request (T-recomp-fork-stage-clear-command: API stage.clear / stage.end('cleared'), Lua
// hod.clear_stage()): from now until the stage task enters or leaves, Clear returns 1, so the game's own clear runs at
// the stage update's next clear test (its chest message, clear time, save bits and result screen) and stage_cleared
// says 'script' unless the game or the rows cleared on that frame. Any thread. False: already asked, this run's clear
// already started, or Survival (its stage update never reaches the clear test: nothing would happen). The latch lives in clear_request.cpp (no game, model or bus: the API's tests
// link it alone).
bool RequestClear();
bool ClearRequested();
// (levelevents.cpp: this run's clear started; a new stage run drops the request and the mark; StageTick says each
//  frame whether the running mode has the clear test, Survival not)
void ClearStarted();
void ResetClearRequest();
void SetClearBlocked(bool blocked);

// ---- boss rooms (src/hod/bossroom: T-recomp-fork-bossroom-core): a boss room's fight started (doors sealed) or ended
// (doors open), for the API's boss_room event and hod.on('boss_room'). The stage update's worker.
void BossRoom(int32_t room, bool done);

// ---- the stage task (enter / leave): a new stage run (rooms, the once-per-run latches, a pending clear request)
// (enter: base the guest memory, null when not up; whether this run's mode has a clear test: SetClearBlocked)
void StageEnter(uint8_t* base);
void StageLeave();

// ---- for tests: the state machine without the game (rooms by seat; Clear's latches)
void ResetForTest();

}  // namespace hod::levelevents
