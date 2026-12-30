// OpenHoD online: R1 step 6, remote-player prediction (HoD Tools docs/research/R1_NETSYNC_DESIGN.md §10; RE in the
// coordinator-39 notes R1_PREDICT_RE.md; row T-recomp-r1-prediction).
//
// What the stock game does (R1_PREDICT_RE.md Q1, Q2): each PC sends its player's PAMA record about every 100 ms (at
// once on a state change). A remote copy moves on its own between records: its module update integrates the body with
// the last received velocity (vt+56 is applied from every PAMA), adds gravity and sweeps it against the map. When a
// PAMA arrives, the replay sets the position outright to the sender's position at send time (+2260/+2264, prev too:
// no sweep). So every correction is a jump: where the copy's own motion and the record disagree (a changed velocity,
// a delay that varies), it jumps by the difference. The stock run (R1_NETSYNC_DESIGN.md §10.5a, walking, delay 80 ms
// jitter 40 ms) measured a median jump of 1.65 px per record.
//
// What prediction changes (only on a copy, only while every member has "r1p"; HOD_R1_PREDICT=0 turns it off):
//   1. The record's stamp (records_pred.h: the sender's net time) gives its age when the drain replays it; the
//      target T = the record's position + its velocity x age (age at most kMaxAgeUs, the lead at most kMaxLead px):
//      where the sender's player is now, by the record.
//   2. The error e = T - (where the copy was before the drain, by its own motion). |e| <= kEaseMax: the copy is put
//      back at its own position plus e / kEaseFrames, and the rest of e is added over the next kEaseFrames - 1
//      frames: no jump. Over kEaseMax (a warp, a revive, a respawn, a long freeze): the copy goes to T (the record,
//      as stock, plus the lead).
//   3. An error within Settled's tolerance (kSettlePx, or kSettleRel of the position: a few float ulps) puts the
//      copy at T outright, and a drain that moved the copy by no more than that is not counted as applied. Without
//      it a stopped copy that sits a few ulps off its record loops: e / kEaseFrames, under half an ulp, puts it back
//      where it was, and each identical record counts as applied and eased (R1_NETSYNC_DESIGN.md §10.5a).
//   4. Each nudge goes in at 0x82447354, before the entity update: the copy's own collision sweep runs from where the
//      drain left it to the nudged point, so walls clamp it (as enemy easing, est.h).
// Records whose position the replay does not apply (a carrier-relative copy, R1_PREDICT_RE.md Q1 r25 path) leave the
// copy where it was: no record is seen and nothing is eased toward.
//
// Pure (unit-tested by src/online/tests/test_pred.cpp); pred_game.cpp runs it on the game.
#pragma once

#include <cstddef>
#include <cstdint>
#include <deque>

namespace online::game::pred {

inline constexpr const char* kCapability = "r1p";
inline constexpr uint16_t kVersion = 1;
inline constexpr int64_t kTickUs = 100;       // the stamp's unit (records_pred.h)
inline constexpr float kEaseMax = 48.f;       // an error up to this eases (R1_NETSYNC_DESIGN.md §4 "Remote players")
inline constexpr int kEaseFrames = 6;         // over this many frames
inline constexpr int64_t kMaxAgeUs = 200000;  // a record older than this is extrapolated by this much only
inline constexpr float kMaxLead = 64.f;       // the lead (velocity x age) at most this long
inline constexpr float kMaxSpeed = 2400.f;    // px/s: a stamp's velocity past this is not trusted (no lead)
inline constexpr size_t kStampKeep = 8;       // stamped PAMA records kept per copy until the drain applies one
inline constexpr float kMatchX = 0.05f;       // the applied x is the record's x (the replay copies it)
inline constexpr float kMatchY = 64.f;        // y may differ by Axe Armor's body offset (+2848 - +2800)
inline constexpr float kSettlePx = 0.001f;    // a move this small (px) is no move (point 3)
inline constexpr float kSettleRel = 1.f / (1 << 20);  // or this much of the position: 8-16 float ulps (wide maps)

// True when (ax, ay) and (bx, by) are the same place within kSettlePx (or kSettleRel of the larger coordinate):
// a few float ulps apart.
bool Settled(float ax, float ay, float bx, float by);

struct Stamp {
  float x = 0.f, y = 0.f;    // the record's position, as parsed
  float vx = 0.f, vy = 0.f;  // the sender's velocity, px/s
  int64_t sent_us = 0;       // the sender's stamp on our net clock
  bool stamped = false;      // false: no block, or no clock offset for the sender yet
};

// The stamp of the record the drain applied at (x, y): the newest of the first `known` kept stamps (those parsed
// before the drain started) with that x and a y within kMatchY. It and every older one are removed (they were replayed
// before it, in arrival order); later ones stay. False: none matches.
bool Match(std::deque<Stamp>* stamps, size_t known, float x, float y, Stamp* out);
// Keeps at most kStampKeep (the oldest go).
void Push(std::deque<Stamp>* stamps, const Stamp& s);

// The target for a record applied at (x, y) at our net time now_us: (x, y) + velocity x age, the lead capped.
void Target(const Stamp& s, float x, float y, int64_t now_us, float* tx, float* ty);

struct Copy {
  float rx = 0.f, ry = 0.f;  // the error still to add
  int left = 0;              // over this many frames
};
struct Step {
  float dx = 0.f, dy = 0.f;  // move the copy by this now
  float err = 0.f;           // |e| (OnApplied)
  bool eased = false;        // OnApplied: the error is eased (else snapped to T)
};
// A record was applied: the copy was at (bx, by) before the drain, the drain put it at (nx, ny), the target is
// (tx, ty). An error that is Settled puts the copy at T outright (nothing to ease, no sub-ulp remainder).
Step OnApplied(Copy* c, float bx, float by, float nx, float ny, float tx, float ty);
// A frame with no record applied: the next share of the error (nothing when none is left).
Step OnFrame(Copy* c);
// Drops what is left (the copy left the stage, rode, warped).
inline void Clear(Copy* c) { *c = Copy{}; }

}  // namespace online::game::pred
