// bh_move.h: the speed and jump modifiers' arithmetic (hod.modifier stat "speed" / "jump"; spec "v0.25: speed and
// jump"). Pure functions on the values features.h reads around each module update (hub row 0x82447D40), so the offline
// tests reach them. Research: speed_jump_re_2026-11-30.md (coordinator notes) and the recomp scan of the 12 modules.
//   speed: every module walks (and drifts in the air) with vx = ((body+392 + body+388) * 0.01 + 1) * body+316. The base
//     game never writes +388/+392 (only the body constructor zeroes them), so the engine writes +388 before each
//     player update and puts it back after. The chain's value is the walk in percent of stock: 100 + b388 + b392 in;
//     scale=2 doubles the walk, add=20 adds 20 percent points. Dashes, slides, bat/mist and soul moves keep their own
//     constants (not scaled).
//   jump: no shared field. Every module's ground jump enter copies its state object's +28 into body+340 (vy) and its
//     air jump enter the state object's +36 (one site each in all 12 modules, scanned 2026-11-30). After the update,
//     a vy that equals the current state object's +28 or +36 (exactly, or plus one gravity step when the integrator
//     ran after the enter) and differs from the vy before, in an update that entered a state (features.h checks: the
//     state number changed or its time went back), is a take-off: vy becomes k times it. The chain's value is
//     the take-off velocity in percent (100 in; scale=1.25 -> k 1.25, about 1.56x the height), the same quantity as a
//     host character's move.jump_velocity (which scales the state object's +28 at spawn: the two multiply). Knockback,
//     soul impulses and jump kicks load other constants and are not scaled. A field a take-off came from holds k x
//     its value during each later update in that state (put back after), since the state's update may load it into vy
//     again: Simon's air jump does while jump is held (exe 835B970C), which left the double jump unscaled (runner 5).
//   attack_speed (v0.26, ATTACK_SPEED_RE.md): k (percent / 100, clamped 0.5-2) while the player attacks (ctrl+608, the
//     attack kind, 0-5, or the busy byte ctrl+597): the body sprite's rate (+32, written each draw by the exe's
//     82449C30) times k, the weapon swing's rate (ctrl+496) and start delay times k during its update (8246FEB0), and
//     time in state (ctrl+568) gets (k - 1) x dt more before each update. Hit boxes and motion ends follow the sprites.
#pragma once
#include <cmath>
#include <cstdint>
#include <cstring>

namespace bh {

static const double kSpeedMaxPct = 1000, kJumpMaxK = 4;   // (the chain's results are clamped to 0-1000 % / k 0-4)
static const double kAttackMinK = 0.5, kAttackMaxK = 2;   // (attack_speed, spec v0.26: a faster k skips 1-tick hit frames)

// The value +388 must hold for the chain's result v (percent of the stock walk), given the native +392; v clamped
static inline float move_speed_field(float b392, double v) {
  if (!(v >= 0)) v = 0;   // (NaN too)
  if (v > kSpeedMaxPct) v = kSpeedMaxPct;
  return (float)(v - 100.0 - b392);
}
// k from the jump chain's result (percent)
static inline double move_jump_k(double v) {
  double k = v / 100.0;
  if (!(k >= 0)) k = 0;
  if (k > kJumpMaxK) k = kJumpMaxK;
  return k;
}
// gravity (v0.34): the chain runs on percent of stock; k = result / 100 clamped 0.25-3 (NaN -> 1); the value held in the
// player's ctrl+708 is base x k clamped 145-1740 (the host templates' jump_g range around the stock 580)
static const double kGravMinK = 0.25, kGravMaxK = 3, kGravMinV = 145, kGravMaxV = 1740;
static inline double move_gravity_k(double v) {
  double k = v / 100.0;
  if (!std::isfinite(k)) return 1;
  if (k < kGravMinK) k = kGravMinK;
  if (k > kGravMaxK) k = kGravMaxK;
  return k;
}
static inline float grav_clamp(double v) {
  if (!(v >= kGravMinV)) return (float)(std::isnan(v) ? 580.0 : kGravMinV);
  return (float)(v < kGravMaxV ? v : kGravMaxV);
}
static inline float grav_value(float base, double k) { return grav_clamp((double)base * k); }
// attack_speed's k from its chain's result (percent; v0.26), clamped 0.5-2
static inline double move_attack_k(double v) {
  double k = v / 100.0;
  if (!(k >= kAttackMinK)) k = kAttackMinK;   // (NaN too)
  if (k > kAttackMaxK) k = kAttackMaxK;
  return k;
}
static inline uint32_t move_bits(float f) {
  uint32_t u;
  memcpy(&u, &f, 4);
  return u;
}
// A take-off this update from the state object's vy field `field` (its +28 or +36): vy before and after the update,
// g = body+348, dt the frame's seconds. On a take-off: *vy_new the vy to write and *dy what to add to y (+332: the
// integrator already moved y by field * dt when it ran after the enter)
static inline bool move_jump_takeoff(float vy_before, float vy_after, float field, float g, double dt, double k,
                                     float* vy_new, float* dy) {
  if (!(field < -1.0f) || !(k >= 0) || k == 1 || !std::isfinite(vy_after) || move_bits(vy_before) == move_bits(vy_after))
    return false;
  if (move_bits(vy_after) == move_bits(field)) {   // (the enter ran after the integrator: vy is the field itself)
    *vy_new = (float)(k * field);
    *dy = 0;
    return true;
  }
  // (the integrator ran after the enter: one gravity step on it; its own dt may differ a little from the frame's, so
  //  the step is measured, within 10 % of g * dt)
  double step = (double)vy_after - (double)field, want = (double)g * dt;
  if (!(dt > 0 && dt < 0.25 && g > 0 && std::isfinite(want)) || std::fabs(step - want) > 0.1 * want + 1e-3) return false;
  *vy_new = (float)(k * field + step);
  *dy = (float)((k - 1) * field * (step / g));
  return true;
}

// air_jumps (spec "Equipment moves: air_jumps", 2026-12-03, for Dana's equipment scripts): the air jumps an ordinary player gets before landing.
// The chain starts from the module's native count (the charhost template's aj_native, 1 in all 12) and the result is
// rounded and held at 0..aj_max (3). The engine counts the enters of the air-jump state (aj_state, 12) since the last
// reset state (aj_reset, the landings 17/18), as a host character's move.air_jumps_max does (charhost.h
// charhost_after): after an enter while the count is still below n it writes the air-jump byte ctrl+598 = 0 (one
// more allowed); for n = 0 it writes 1 on the enter of a take-off state (aj_takeoff, 11/15: the ground jump and
// walking off a ledge). The game's own rules stay: the byte is 0 again on landing, and in water TryDoubleJump allows
// a jump whatever the byte holds. What to write (-1 nothing) for the state `cur` this player just entered.
static inline int move_air_jumps_n(double v, int aj_max) {
  if (!(v > 0)) return 0;   // (NaN too)
  double r = std::floor(v + 0.5);
  return r < aj_max ? (int)r : aj_max;
}
// The game clears the air-jump byte on EVERY landing (Soma 830ABB10, Alucard 8301D020, FAIL air_jumps 2026-12-04), but a
// landing does not always enter state 17/18: holding forward it enters 21, an air attack lands without a new state, a
// hurt landing goes through 19/20, and leaving water ends no state. A count left at n then gives no more writes and the
// player has the native single air jump only. So the count also goes back to 0 on every update that ends on the
// ground (air mode ctrl+308 0 or 1; 2 rising, 3 falling) or in water (ctrl+724: the game ignores the byte there).
static inline void move_air_jumps_ground(uint32_t mode, bool in_water, int* count) {
  if (mode <= 1 || in_water) *count = 0;
}
static inline int move_air_jumps_step(int cur, int n, int aj_state, const int takeoff[2], const int reset[2],
                                      int* count) {
  if (cur == reset[0] || cur == reset[1]) *count = 0;
  if (cur == aj_state && ++*count < n) return 0;
  if (n == 0 && (cur == takeoff[0] || cur == takeoff[1])) return 1;
  return -1;
}

// backdash (the same spec section): every module's ground backdash (state 6) computes its speed and its slow-down
// from ((body+400 * 0.01 + 1) * body+316) times its own constants, in its enter and again in its update (Simon
// 835B8710 / 835B8848; the one +400 reader pair in each of the 12 modules, scan 2026-12-03). The body constructor
// zeroes +400 and nothing else writes it, so it is a free percent field like the walk's +388: the engine writes it
// around each player update so the percent is the chain's result (input 100 + +400), as speed does. Clamped 0-1000 %.
static inline float move_backdash_field(double v) { return move_speed_field(0, v); }
// kick: the dive kick (state 22, air mode ctrl+308 = 3) sets vx (+-260, or the stick's share) and vy (+450) once in its
// enter, with gravity and acceleration 0, and keeps them until a hit (the bounce, -300) or the landing (Simon 835B98A8
// / 835B9AC0; Soma, Jonathan, Charlotte: CHARLOTTE_DIVE_KICK.md). On the update that entered it, both become k times
// themselves (the angle stays). k = percent / 100, held at 0.1-4 (a kick never stops in the air)
static const double kKickMinK = 0.1, kKickMaxK = 4;
static inline double move_kick_k(double v) {
  double k = v / 100.0;
  if (!(k >= kKickMinK)) k = kKickMinK;   // (NaN too)
  if (k > kKickMaxK) k = kKickMaxK;
  return k;
}
// The fall cap (FAIL EM7, 2026-12-03): the shared body step (Simon 835B5B20) moves by the old vy (+332 += vy * dt),
// then stores vy + ay * dt and, when that is above the module's cap (Simon 835A1D98, 480.0), stores 480 and ay 0. So
// a kick faster than 480 keeps its speed for one frame only. After each later update of the same kick, the engine
// writes the kick's speed w = k x the entered vy back when the game left 0 < vy < w (the cap pulled it down; the
// kick's own vy never changes, so nothing else does that); vy <= 0 is the bounce and ends it, as leaving state 22 or
// air mode 3 does. The shared cap itself is never changed
static inline bool move_kick_follow(float w, float vy, float* out) {
  if (!(vy > 0) || !(vy < w) || !std::isfinite(w)) return false;
  *out = w;
  return true;
}
// can_kick: every module's TryJumpKick (Simon 835BCF00, one in each of the 12, scan 2026-12-03) asks ctrl vtable entry
// 150 (vt+0x258) whether the character may kick, after the double jump with Down held and Jump pressed; the stock
// answer is a `li r3,N; blr`: 1 in ten modules, 0 in Charlotte's and Yoko's. The chain starts from that N; a result
// of 0.5 or more lets the player kick
static inline bool move_can_kick(double v) { return v >= 0.5; }   // (NaN: no)
// air_backdash: the ground backdash's enter writes, on its state object, vx = -3 x base and the slow-down ax = 9 x base
// with base = (body+400 * 0.01 + 1) * body+316, and its first update stores both on the body (+336, +344), negated
// when the facing (ctrl vtable entry 162, ctrl+592 in all 12) is 1 and not stored when it is above 1 (Simon 835B8710 /
// 835B8848; -3 and 9 in all 12 modules, scan 2026-12-03). In the air, the air states' drift (Simon 835BC9A0) leaves
// the stick alone while ax is not 0 and runs the backdash's own slow-down (835BC928: vx += ax dt, both 0 once vx
// crosses 0), so the same two writes in an air state give the ground backdash's push, ended by the game.
static const float kBackdashVx = -3.0f, kBackdashAx = 9.0f;
static inline bool move_air_backdash_v(float b316, float b400, uint32_t facing, float* vx, float* ax) {
  if (facing > 1) return false;
  float base = (b400 * 0.01f + 1.0f) * b316;
  if (!std::isfinite(base) || base <= 0) return false;
  float s = facing == 1 ? -1.0f : 1.0f;
  *vx = s * kBackdashVx * base, *ax = s * kBackdashAx * base;
  return true;
}
// Where a press may fire: air mode ctrl+308 2 (rising) or 3 (falling; FAIL EM13: Simon's jump is 2 in states 11/14 and
// 3 in 16), never the dive kick (state 22, mode 3 too: its vx is the kick's). 0/1 are the ground (the count's reset)
static inline bool move_air_backdash_air(uint32_t mode, int state) { return (mode == 2 || mode == 3) && state != 22; }
// The count since the last time on the ground (air mode 0 or 1): a press in the air fires while used < n
static inline bool move_air_backdash_step(bool grounded, bool press, int n, int* used) {
  if (grounded) *used = 0;
  if (grounded || !press || *used >= n) return false;
  ++*used;
  return true;
}

// mp_regen (K7 C4 prep, DSS_PLAN G1): stats +0x2C is the natural MP regeneration per second, written by each
// character module's level/life init from its own constant (Simon's 1.0 at 836C1DCC; Dana's Nathan raised it there by
// +1.0). No exe code reads it (scan 2026-12-01: no lfs 44(rX) of a player's stats; the readers are in the modules), so
// the engine holds the field itself, once per player update (features.h behaviour_mp_regen): while a modifier
// applies, base x scale + add (0-10000) is written; a field that no longer holds what was written (a new init, an
// equipment change) gives the new base; once none applies the base goes back (only over the engine's own value). One
// record per stats block; a full table takes the record of a player that is gone (live() false), else that player
// is left alone (never a record lost while its value is still in the field, which would compound).
static const int kRegenHolds = 16;
static const double kRegenMax = 10000;
struct RegenHold {
  uint32_t stats, owner;   // (stats 0: a free record)
  float base, written;
};
struct RegenTable {
  RegenHold e[kRegenHolds];
  int n;
  uint32_t stage;   // (the stage the records are from: regen_stage)
};
// Before the table is used: the records of another stage are dropped. Every player is built anew in each stage, at addresses
// that come again, with the field written by its own init; nothing goes back, the old field is gone.
static inline void regen_stage(RegenTable& t, uint32_t stage) {
  if (t.stage == stage) return;
  t = {};
  t.stage = stage;
}
static inline RegenHold* regen_find(RegenTable& t, uint32_t stats) {
  for (auto& e : t.e)
    if (stats && e.stats == stats) return &e;
  return nullptr;
}
// the base the modifiers start from: the record's while the field still holds the engine's value, else the field
static inline float regen_base(const RegenHold* e, float cur) {
  return e && move_bits(cur) == move_bits(e->written) ? e->base : cur;
}
static inline float regen_value(double v) {
  if (!(v > 0)) return 0;   // (NaN too)
  return (float)(v < kRegenMax ? v : kRegenMax);
}
// After the chain: applies (a modifier matched; v its result from `base`). true with *out: write *out to the field.
// (conv: the held value from v; regen_value's 0-10000 for mp_regen, grav_clamp for gravity's table keyed by the ctrl)
template <class Live>
static bool regen_commit(RegenTable& t, uint32_t stats, uint32_t owner, float cur, float base, bool applies, double v,
                         Live live, float* out, float (*conv)(double) = regen_value) {
  if (!stats || !std::isfinite(cur) || !std::isfinite(base)) return false;
  RegenHold* e = regen_find(t, stats);
  if (applies) {
    float f = conv(v);
    if (!e) {
      for (auto& r : t.e)
        if (!r.stats) {
          e = &r;
          break;
        }
      for (int i = 0; !e && i < kRegenHolds; i++)
        if (!live(t.e[i].owner, t.e[i].stats)) e = &t.e[i], t.n--;   // (a player that is gone: its record reused)
      if (!e) return false;   // (every record a live player's: this one isn't held)
      t.n++;
    }
    *e = {stats, owner, base, f};
    if (move_bits(f) == move_bits(cur)) return false;
    *out = f;
    return true;
  }
  if (!e) return false;
  bool ours = move_bits(cur) == move_bits(e->written);
  float b = e->base;
  *e = {};
  t.n--;
  if (!ours || move_bits(b) == move_bits(cur)) return false;
  *out = b;
  return true;
}

}  // namespace bh
