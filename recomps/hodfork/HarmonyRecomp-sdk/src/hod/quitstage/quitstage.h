// openhod: "Quit Stage" in a stage's START menu (T-recomp-fork-quit-stage): the stage ends as failed at once, by the
// game's own failure path; a Survival round ends as its time running out.
//
// - The failure: the stage manager's update sub_825950B0 (copy-port lr_stage_update) asks 8245CF08 "are all players
//   dead" and, on yes, ends the stage itself (result +76 = -2, flag 0x200, the clock stops). AllDead() answers yes once
//   after a request, so everything after it is the game's: result screen, records, save.
// - Survival has no failed result (825950B0 asks nobody there). TimeUp() puts the clock at its end instead, and the same
//   update finds the time up: each PC works out its own win, loss or draw from the scores, as at the round's real end.
// - Who may: the PC that decides the stage's result, by the test the stage task's state 11 makes (82479998): GameData
//   +4038 set (no session), or this PC's member (82441B00) is the session's host (82441F48). Asked live, so after a host
//   change it is the new host. A guest never asks the host; there is no such message.
// - Online the host's task sends its result to every guest (the game's message 7: 8247D3A0 writes the guest task's
//   +148 = result, +140 = 1). END (side channel kind 8, reliable) goes along: the guest's own manager then ends as -2 too
//   (its players and clock stop), and the guest's task gets the same two words should message 7 be lost. A guest without
//   this build's END still ends by message 7. In Survival the guest's task (state 12) takes its own manager's result
//   over the host's and waits for it, so there END is what ends the guest's clock.
//
// - A level's script ends a Survival round the same way (Lua hod.end_survival, ../behaviour/bh_survivalend.h; HoD Tools
//   T-recomp-fork-survival-end), by the scores or with points of its own. The points take the scores' place on every PC
//   (WritePoints) right before the game compares them, and END carries them, so the results, their page and all that follows
//   are the game's: the most points win (all who have them), nobody has any: a draw. No player has to be alive for it.
//   Every player record carries its sender's score, and those under way still have the old one: from WritePoints until the
//   next stage begins, whatever score a record brings, the member's points are written (StoreScore).
//
// This file: the request, the clock and the wire, no game functions (tests/test_quitstage.cpp). quitstage_game.cpp: the
// rest.
#pragma once

#include <cstddef>
#include <cstdint>
#include <mutex>
#include <vector>

namespace hod::quitstage {

// ---- the request (game thread)

// The stage fails (Survival: its time is up) at the manager's next update. `decided_here`: this PC decides for the group (the host, or offline).
void Request(bool decided_here);
bool Requested();
// A stage starts or ends: nothing is asked any more.
void Reset();
// lr_stage_update: 8245CF08's answer, or 1 when a request is open (which this ends; then the hook runs when the request
// was decided here).
uint32_t AllDead(uint32_t all_dead);
// lr_stage_update, Survival: an open request (which this ends, as AllDead) puts the stage manager's clock at its limit.
void TimeUp(uint8_t* base, uint32_t manager);
void SetFailHook(void (*fn)());

// ---- a Survival round's points
struct Points {
  uint8_t member = 0;    // the game's member id (a script's p.index); never 0
  uint32_t points = 0;
  bool operator==(const Points&) const = default;
};
using PointList = std::vector<Points>;
inline constexpr uint32_t kMostPoints = 99999;   // (the results page draws no more)
// What an open request's end goes by; empty: the game's own scores. Game thread, before Request; gone with the request. `self`: this
// PC's member id. An END that has points always holds the sender's list whole, so a player it doesn't name has none.
void SetPoints(PointList points, uint8_t self);
const PointList& PointsAsked();
// The points as the scores: the member table the game compares (GameData +19408, six of {u8 member, u32 score}) and this PC's
// own score, whose parts (+19288, +19324, +19360, +19396, +19400) the results page shows and sends to the others: all in the
// one for things picked up (+19360).
// Whether the points name at least one player of the round (yes while the table is still empty).
bool AnyMember(uint8_t* base, const PointList& points);
// Everybody in the round with no points: what an empty table from the script means, a draw.
PointList Nobody(uint8_t* base);
void WritePoints(uint8_t* base, const PointList& points, uint8_t self);
// A member's score is about to go into the table (net/ports_player.cpp, the game's 82224158; any thread): write(score), or with
// the points while they stand. Never between WritePoints' own writes, nor with an old score after them.
std::mutex& ScoreLock();
uint32_t StandingScore(uint8_t member, uint32_t score);   // (under ScoreLock)
template <typename Write>
void StoreScore(uint8_t member, uint32_t score, Write&& write) {
  std::lock_guard lock(ScoreLock());
  write(StandingScore(member, score));
}
// A stage begins: the points stand no more. (Not when one ends: records still come in while the results are shown.)
void NewRound();

// ---- END, the host's word to the guests

inline constexpr uint8_t kSideKind = 8;
inline constexpr uint8_t kEndVersion = 2;   // (2: with points; online protocol 32)
inline constexpr size_t kEndBytes = 6;      // version, u32 the stage run's seed (big-endian), u8 how many points follow
inline constexpr size_t kPointBytes = 5;    // u8 member, u32 points

std::vector<uint8_t> EncodeEnd(uint32_t run, const PointList& points = {});
bool DecodeEnd(const uint8_t* data, size_t size, uint32_t* run, PointList* points);

// What a guest does with an END that has reached its playing stage.
enum class Take : uint8_t { kApply, kOtherRun, kNotFromHost, kWeDecide };
Take Judge(uint32_t run, uint32_t run_here, bool from_host, bool we_decide);

// After an applied END the guest's task gets its result once its own manager has ended, at the latest after this many
// updates (a manager that is not running, e.g. in the stage's intro, never ends by itself).
inline constexpr uint32_t kTaskWait = 10;
// That result: failed (-2) whatever its manager says (`own`, 0: none yet). In Survival the manager's own, or time up (-1)
// while it has none (the task's state 12 then waits for it).
int32_t TaskResult(bool survival, int32_t own);

}  // namespace hod::quitstage
