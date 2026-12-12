// The game's own movement rules that both AI engines follow: the HoD proxy's engine on base-game (exe) objects
// (hodai_exe.h) and the engine compiled into cloned DLC modules (hodai_engine.cpp). Pure arithmetic and the probe
// logic over a query interface each engine implements with the exe's read-only collision queries; nothing here touches
// guest memory. Facts: docs/research/ENEMY_AI.md section 4, docs/research/ENEMY_DLLS.md section 7.5 (review round 38,
// the parity review of 2026-11-14).
//
// The game's step (sub_82241F10): position += velocity * dt, the step at most 8 * dt * 59.94 px (constants 0x8291CC3C /
// 0x8291CC40, 0x821F4974, 0x821C0328): about 8 px a frame, kStepCap px/s. The cap is on the whole step: a longer
// (vx, vy) * dt is normalised to that length (sub_82454930), so a jump made while moving fast rises slower. Its gravity
// (sub_82243EA8 0x82244BBC, airborne frames only): vy += k * 600 * dt + k * 0.5 * 0.8 * t^2 (0.8 the float at
// 0x821C497C), t the air time (+288, dt added first), k = +232 the gravity scale: 1.0 from the base constructor
// 0x8223FCE8, 0.5 for pros (its first update, vt+8, multiplies it by 0.5 at 0x82342F7C), 0.7 for cyupa (0x822FE254); a custom
// enemy's own Gravity multiplies it (the HoD proxy and hodai_engine.cpp write the product there: ENEMY_AI.md 4.9); landing
// zeroes vy and t. A jump is made on the ground: that frame's collision still finds the floor (no gravity), the next
// ones are airborne.
// frank is the one class whose step is its own (vt+0x74 = sub_82316CC8; every other class's is sub_82241F10: a scan of
// the 43 classes' vtables): it has no cap, so the engines neither cap its speed nor solve its jump with the cap
// (hodexe::ClassInfo::step_cap; the `cap` arguments below, kNoCap).
#pragma once
#include <cmath>
#include <cstdint>
#include <cstring>

namespace hodgame {

constexpr double kDt = 1.0 / 60;                               // (the design frame: the engines' jump is worked out on it)
constexpr double kStepCap = 8 * 59.94;                         // px/s: the most the game moves an enemy (7.99 px a frame)
constexpr double kGravity = 600.0;                             // px/s^2 (k = 1)
constexpr double kGravityT2 = 0.5 * 0.8;                       // px/s added per airborne frame per s^2 of air time (k = 1;
                                                               // 0.8 = *(float *)0x821C497C)
constexpr double kGravityKMax = 16;                            // (a gravity scale +232 believed: 0 < k <= this, else 1)
constexpr double kJumpSpeedMax = 3000;                         // px/s: the most the engines write (their kMaxSpeed)
// px: the highest jump asked for, the most kJumpSpeedMax reaches at k <= 1 at any horizontal speed (1844 px standing,
// 1725 px moving at the step cap: 1700 is reachable either way). A higher `jump` is cut here; the AI check says so,
// and also when a stronger gravity (k > 1: an enemy's own Gravity) keeps kJumpSpeedMax below the height asked
constexpr double kJumpMax = 1700;
constexpr double kNoCap = 1e300;                               // px/s: a step without the cap (frank's own step)

// a gravity scale as the engines take it: +232 when believable (finite, 0 < k <= kGravityKMax), else 1 (the base's)
inline double gravity_k(double k) { return std::isfinite(k) && k > 0 && k <= kGravityKMax ? k : 1.0; }

// The peak (px above the start) of a jump with upward speed v (px/s) under the game's gravity (scale k) and step cap,
// moving sideways at vx px/s all the while: the jump frame moves without gravity, then each airborne frame adds gravity
// first and moves after, the (vx, vy) step capped at kStepCap * dt as a whole; the peak is where vy turns downward.
// (step_cap: the cap in px/s; kNoCap for frank's own step. extra: px/s^2 the class's own think adds to vy while it is
// airborne, beside its own AI (the axe knight's preamble, 500 at 0x821E0180: hodexe::Services::air_g; 1000 in its
// state 2, whose airborne branch adds it again, 0x822F3B60..0x822F3CCC), unscaled by k; extra_f: px/s the class's own
// think adds to vy on every airborne frame whatever the frame time (halfh's and matan0's think ends: the vector of 5.0
// at 0x821F8A10, hodexe::Services::air_f), unscaled; their thinks run before the collision, so they add from the
// second airborne frame on, when the collision before them has set +294: f >= 2 here)
inline double jump_peak(double v, double k = 1, double vx = 0, double step_cap = kStepCap, double extra = 0,
                        double extra_f = 0) {
  double vy = -v, y = 0, t = 0, peak = 0;
  const double cap = step_cap * kDt, sx = std::fabs(vx) * kDt;
  for (int f = 0; f < 4000; f++) {
    if (f) {
      t += kDt;
      vy += k * kGravity * kDt + k * kGravityT2 * t * t;
      if (f >= 2) vy += extra * kDt + extra_f;
    }
    if (vy >= 0) break;
    double s = vy * kDt, n = std::hypot(sx, s);
    y += n > cap ? s * cap / n : s;
    peak = y < peak ? y : peak;
  }
  return -peak;
}
// The upward speed (px/s, positive) for which jump_peak(., k, vx) is h (h clamped to 0..kJumpMax; at most
// kJumpSpeedMax): bisection over the game's own rule, so `jump H` rises H px in the game (within a px). NaN or h <= 0: 0
// (extra / extra_f: as jump_peak's; believed when finite and 0 <= extra <= kAirGMax, 0 <= extra_f <= kAirFMax, else 0)
constexpr double kAirGMax = 4 * kGravity;
constexpr double kAirFMax = 4 * kGravity * kDt;   // (px/s a frame: 40, eight times halfh's 5.0)
inline double jump_speed(double h, double k = 1, double vx = 0, double cap = kStepCap, double extra = 0,
                         double extra_f = 0) {
  if (!(h > 0)) return 0;
  if (h > kJumpMax) h = kJumpMax;
  k = gravity_k(k);
  vx = std::isfinite(vx) ? std::fabs(vx) : 0;
  extra = std::isfinite(extra) && extra > 0 && extra <= kAirGMax ? extra : 0;
  extra_f = std::isfinite(extra_f) && extra_f > 0 && extra_f <= kAirFMax ? extra_f : 0;
  if (jump_peak(kJumpSpeedMax, k, vx, cap, extra, extra_f) <= h) return kJumpSpeedMax;   // (as high as the engines go)
  double lo = 0, hi = 512;
  while (jump_peak(hi, k, vx, cap, extra, extra_f) < h && hi < kJumpSpeedMax) hi *= 2;
  hi = hi < kJumpSpeedMax ? hi : kJumpSpeedMax;
  for (int i = 0; i < 48; i++) {
    double mid = (lo + hi) / 2;
    (jump_peak(mid, k, vx, cap, extra, extra_f) < h ? lo : hi) = mid;
  }
  return hi;
}
// jump_speed with the last answer kept (an AI loop such as `while 1: jump H` asks it every pass, up to hodai's
// kOpsPerFrame a frame): solved again only when the height, the scale, the horizontal speed, the cap or the extras
// changed
struct JumpCache {
  double h = -1, k = 0, vx = 0, cap = 0, extra = 0, extra_f = 0, v = 0;
  double speed(double nh, double nk, double nvx, double ncap = kStepCap, double nextra = 0, double nextra_f = 0) {
    if (!(nh == h && nk == k && nvx == vx && ncap == cap && nextra == extra && nextra_f == extra_f)) {
      h = nh; k = nk; vx = nvx; cap = ncap; extra = nextra; extra_f = nextra_f;
      v = jump_speed(nh, nk, nvx, ncap, nextra, nextra_f);
    }
    return v;
  }
};
// The engines' own gravity while the AI has walls off (the game's collision, and its gravity with it, is off then):
// one airborne frame of the game's rule: t += dt, then vy += k * 600 * dt + k * 0.4 * t^2 (k the gravity scale). The
// callers skip it on the frame of a jump and zero t then (the game's jump frame has no gravity either), so `jump H`
// with walls off rises H px as with them on. t: the air time the caller keeps (zeroed whenever it does not fall)
inline double fall(double vy, double k, double dt, double* t) {
  *t += dt;
  return vy + k * kGravity * dt + k * kGravityT2 * *t * *t;
}

// ---- probes: wall_ahead / ledge_ahead from the enemy's own collision points (as sub_82243B90 makes them from a box,
// or as the exe object holds them), through the exe's read-only queries
constexpr uint32_t kWallMax = 11, kFeetMax = 3;   // (sub_82243B90: n + 1 wall points with n at most 10; 3 feet points)
// a wall is asked kWallBeyond px past each wall point on the facing side, at that point's height; the floor ahead
// kFloorX px ahead, kFloorY px below the floor line (the lowest feet point + 1, where the game stands it)
constexpr double kFloorX = 12, kFloorY = 6, kWallBeyond = 2, kPtMax = 256;
// ledge_ahead under a free probe: nothing in the game is steeper than 45 degrees, so a down-slope's floor kFloorX px ahead
// lies at most kFloorX (+ how far its feet reach behind the position, at most kBackMax) under the floor line: the deep
// probe asks kFloorY + kLedgeMargin px deeper than that. A floor found there is a ledge only when it is kDrop px or
// more down and, where a 45 degree slope could reach, neither a slope nor the foot of one
constexpr double kBackMax = 10, kLedgeMargin = 2, kDrop = 16;
// (walking down a slope the object is in the air for a frame or a few, its feet points a few px over the floor until
// the game's gravity brings it down: within kNearGround px of a floor under its position it counts as standing there)
constexpr double kNearGround = 8;

struct Points {   // px from the position, y down; wall x as magnitudes (the collision multiplies them by the side)
  uint32_t nw = 0, nf = 0;
  double wx[kWallMax] = {}, wy[kWallMax] = {}, fx[kFeetMax] = {}, fy[kFeetMax] = {};
};
// The exe's queries, as each engine can ask them (false / -1: not asked: no function, no room, out of range)
struct Query {
  virtual bool wall(int side, int32_t x, int32_t y, int32_t* push) = 0;   // sub_823C2720 (side > 0) / sub_823C2468
  virtual bool floor(int32_t x, int32_t y, int32_t* push) = 0;            // sub_823C2D80: negative inside a floor
  virtual int cell(int32_t x, int32_t y) = 0;                             // sub_823C31D8: the collision byte, -1
};

inline int floor_div2(int v) { return v >= 0 ? v / 2 : -((1 - v) / 2); }
// sub_82243B90's points from a box {l, t, r, b} (ints, px from the position, y down): feet (floor((l + r) / 2), b - 1),
// (max(floor((l - r) / 2), -25), b - 1) and (min(floor((r - l) / 2), 25), b - 1); the wall points' x is hw = |that
// left foot's x| = min(ceil((r - l) / 2), 25) (one px more than floor((r - l) / 2) for an odd width); wall points
// n = trunc((|b - t| - 4) / 16) at most 10: n = 0 one at (hw, floor((t + b) / 2)), else (hw, b - 4) and
// (hw, b - 4 - 16 i) for i = 1..n [ENEMY_AI.md 1, seen]
inline Points box_points(int l, int t, int r, int b) {
  Points p;
  int f1 = floor_div2(l - r), f2 = floor_div2(r - l);
  f1 = f1 < -25 ? -25 : f1;
  f2 = f2 > 25 ? 25 : f2;
  p.nf = 3;
  p.fx[0] = floor_div2(l + r); p.fx[1] = f1; p.fx[2] = f2;
  p.fy[0] = p.fy[1] = p.fy[2] = b - 1;
  int tall = b > t ? b - t : t - b, n = (tall - 4) / 16;
  n = n > 10 ? 10 : n < 0 ? 0 : n;
  double hw = f1 < 0 ? -f1 : f1;
  if (n == 0) {
    p.nw = 1; p.wx[0] = hw; p.wy[0] = floor_div2(t + b);
  } else {
    p.nw = n + 1;
    for (int i = 0; i <= n; i++) { p.wx[i] = hw; p.wy[i] = b - 4 - 16 * i; }
  }
  return p;
}
// a box the engines may take as the enemy's (ints of a believable size: l < r, t < b, all within kPtMax)
inline bool box_ok(int l, int t, int r, int b) {
  return l < r && t < b && l > -kPtMax && r < kPtMax && t > -kPtMax && b < kPtMax;
}

// The floor line (px below the position): the lowest feet point + 1. False without feet points
inline bool feet_line(const Points& p, double* line) {
  if (!p.nf) return false;
  double low = p.fy[0];
  for (uint32_t i = 1; i < p.nf; i++) low = p.fy[i] > low ? p.fy[i] : low;
  *line = low + 1;
  return true;
}
// a position as the exe's fctiwz makes it (toward 0): false when not a number or out of range
inline bool to_int(double v, int32_t* out) {
  if (!std::isfinite(v) || std::fabs(v) > 1e6) return false;
  *out = int32_t(v);
  return true;
}
// a slope cell, as the wall loop counts one: 0x45, 0x47 and the sets of sub_82245998 / sub_82245A80 [seen]
inline bool slope(int a) {
  static const uint8_t kSlopes[] = {0x45, 0x47, 65,  133, 165, 129, 161, 245, 229, 213, 197, 241, 225, 209, 193, 73,
                                    77,   137,  169, 173, 141, 201, 217, 233, 249, 205, 221, 237, 253, 67,  135, 167,
                                    131,  163,  247, 231, 215, 199, 243, 227, 211, 195};
  if (a < 0) return false;
  for (uint8_t s : kSlopes)
    if (a == s) return true;
  return false;
}
// sub_82243EA8's wall loop skips a point at (qx, qy) going to side d (0x82244350..0x82244540): its cell a slope; the
// cell 16 px back a slope; or the cell 16 px back a full block (3) with a slope above it or 16 px further back.
// -1 when a cell could not be asked (the caller then uses the fallback rule)
inline int skip(Query& q, int32_t qx, int32_t qy, int d) {
  int a = q.cell(qx, qy);
  if (a < 0) return -1;
  if (slope(a)) return 1;
  int b = q.cell(qx - 16 * d, qy);
  if (b < 0) return -1;
  if (slope(b)) return 1;
  if (b != 3) return 0;
  int up = q.cell(qx - 16 * d, qy - 16), back = q.cell(qx - 32 * d, qy);
  if (up < 0 || back < 0) return -1;
  return slope(up) || slope(back) ? 1 : 0;
}
// r25 of the wall loop: the first feet point's floor push at (x + fx, int(y + fy) + 1) when it is -16..-1, else 0 (-1
// while it stands: the wall points are asked a px higher)
inline int push_up(Query& q, double x, double y, const Points& p) {
  int32_t ix, iy, r;
  if (p.nf && to_int(x + p.fx[0], &ix) && to_int(y + p.fy[0], &iy) && q.floor(ix, iy + 1, &r) && r >= -16 && r < 0) return r;
  return 0;
}
// A wall on side d past the wall points: each asked kWallBeyond px past it, at its own height plus r25 (`up`; the
// collision leaves the enemy where one point's x + 1 is on a wall), skipping the points the game's wall loop skips on
// slopes (skip(), its cells looked up where the game's loop looks them up: 1 px past the point, at that height; without
// the cell query a point less than its |x| + kWallBeyond above the floor line is skipped instead, the slope a 45 degree
// floor could put there, except the highest wall point, which is always asked: a box with one wall point (the
// Panther's walk box, the Nomi's) would never see a wall otherwise; the cost, without the cell query only, is that such
// a box takes a 45 degree slope up ahead for a wall). A wall when any asked point is solid. (A known limit: rising into
// a ceiling, the game asks the wall points at the head's ceiling push instead of the feet's, 0x82244194..0x82244234;
// `up` here is the feet's push only). `beyond`: how far past each point it asks (kWallBeyond; both engines pass that)
inline bool wall_ahead(Query& q, double x, double y, int d, const Points& p, int up, double beyond = kWallBeyond) {
  double line = 0;
  bool feet = feet_line(p, &line);
  uint32_t top = 0;   // (the highest wall point: never skipped by the fallback rule)
  for (uint32_t k = 1; k < p.nw && k < kWallMax; k++) top = p.wy[k] < p.wy[top] ? k : top;
  for (uint32_t k = 0; k < p.nw && k < kWallMax; k++) {
    int32_t qx, sx, qy, r;
    if (!to_int(x + d * (p.wx[k] + beyond), &qx) || !to_int(x + d * (p.wx[k] + 1), &sx) || !to_int(y + p.wy[k], &qy))
      continue;
    qy += up;
    int s = skip(q, sx, qy, d);
    if (s < 0) s = k != top && feet && line - p.wy[k] < p.wx[k] + beyond ? 1 : 0;
    if (!s && q.wall(d, qx, qy, &r) && r != 0) return true;
  }
  return false;
}
// Standing on something with no floor ahead (in the air: no ledge). From the floor line (has_line: the lowest feet
// point + 1; else the position), or, when in the air within kNearGround px over a floor under its position (walking
// down a slope the game leaves it in the air for a frame or a few), from that floor. kFloorX ahead: kFloorY under that
// line and the line itself (a ramp up whose underside is open below it: the floor ahead is higher, not lower) free;
// then any floor less than kDrop px down (an 8 px step down onto a bottom-half platform or half block with open space
// under it: the game walks down it) is no ledge; then deeper (kFloorX + how far its feet reach behind the position
// when it stands + kFloorY + kLedgeMargin: a 45 degree down-slope's floor is above that); a ledge when that is free
// too, or when the floor found there is kDrop px or more down and either deeper than a 45 degree slope from under its
// rear feet point could put it (kFloorX + that reach + 1) or, within that, neither its cell nor the cell 16 px back just
// above it is a slope (the foot of a slope); without the cell query only the deeper floor is a ledge. `standing`: the
// game's on-ground answer; `rising`: in the air going up (vy < 0, a jump or a hop): never a ledge then, so a patrol
// does not turn at the top of a short hop over a floor it is leaving. `ahead`: how far ahead (kFloorX; both engines pass
// that)
inline bool ledge_ahead(Query& q, double x, double y, int d, const Points& p, bool has_line, double line, bool standing,
                        bool rising = false, double ahead = kFloorX) {
  int32_t qx, nx, ref, r;
  if (!to_int(x + d * ahead, &qx) || !to_int(x, &nx) || !to_int(y + (has_line ? line : 0), &ref) ||
      std::fabs(double(ref)) >= 1e6 - 64)
    return false;
  double back = 0;
  bool stand = standing;
  if (stand) {
    for (uint32_t k = 0; k < p.nf && k < kFeetMax; k++) back = -d * p.fx[k] > back ? -d * p.fx[k] : back;
    back = back < kBackMax ? back : kBackMax;
  } else if (!rising && q.floor(nx, ref + int32_t(kNearGround), &r) && r < 0 && r >= -16) {
    stand = true;
    ref += int32_t(kNearGround) + r + 1;   // (that floor's top row)
  }
  int32_t r6 = 0, r0 = 0, rs = 0;
  if (!(stand && q.floor(qx, ref + int32_t(kFloorY), &r6) && r6 >= 0 && q.floor(qx, ref, &r0) && r0 >= 0)) return false;
  if (q.floor(qx, ref + int32_t(kDrop) - 1, &rs) && rs < 0) return false;   // (a floor less than kDrop px down)
  int32_t qy = ref + int32_t(ahead + back + kFloorY + kLedgeMargin);
  bool ledge = true;   // (the deeper probe not asked: as the first answers)
  if (q.floor(qx, qy, &r) && r < 0) {
    // the floor's top row there (r < -16: more than 16 px above the probe, so less than kDrop down)
    int32_t s = qy + r + 1, drop = s - ref;
    // (deeper than slope_max: no 45 degree slope from under its feet reaches there, whatever the cell is)
    int32_t slope_max = int32_t(ahead + back) + 1;
    ledge = r >= -16 && drop >= kDrop;
    if (ledge && drop <= slope_max) {
      int a = q.cell(qx, s), b = a < 0 ? -1 : q.cell(qx - 16 * d, s - 1);
      if (a < 0 || b < 0 || slope(a) || slope(b)) ledge = false;   // (no cell query: as a slope)
    }
  }
  return ledge;
}

// A fixed stage x word of a boss's stock room [sl, sr) mapped to a clone's room [l, r) (hodai_engine.cpp RoomXScope,
// docs/research/BOSS_STAGE_DEPENDENCIES.md section 6.3). Shift (a spot): the stock value moved by the rooms' centres' difference.
// Scale (a band edge or threshold): the same share of the room as in stock, i.e. the centre's offset scaled by the
// rooms' widths. For a room of the stock width the scale term is exactly 0, so both give the shift (2026-12-09,
// B-em-ryukotsu-room-x-rain-no-rocks: a shifted-only rain band covered the middle quarter of a 1856 px room).
inline float room_x_word(float stock, float sl, float sr, float l, float r, bool scale) {
  const float cs = (sl + sr) * 0.5f, shift = (l + r) * 0.5f - cs;
  if (!scale) return stock + shift;
  return stock + shift + (stock - cs) * ((r - l) - (sr - sl)) / (sr - sl);
}
// The bosses whose own code reads fixed stage x (HODAI_ROOM_X = the kind): the stock room's x extent at the boss's row,
// the words (RVA in the clone's image), their stock values and which ones scale (bit i: word i; the rest shift).
// Kind 0, Ryukotsuki (DLL_Ryukotsu, stage00_11 room 11 x 3664-4288): 0x1CE0 4055 form 3's move pick (x < it: steps),
// 0x1CE4 / 0x1CE8 3880 / 4170 the steps' band (8BF14800 turns the step back when the next x leaves it), 0x1D0C / 0x1D10
// 3710 / 4180 the sword rain's band (8BF15210: a sword at the player's x + k x 60, k = -4..4, only inside it): scaled.
// 0x1CEC 3724 / 0x1CF0 4160 the vanish spots (3724 + n x 62.29, the step 0x1DA8 kept; 4160 unread): shifted (the
// engine's own_spots works them out the same way).
struct RoomXKind {
  float room_l, room_r;
  uint8_t n;
  uint16_t rva[8];
  float stock[8];
  uint8_t scale;
};
constexpr RoomXKind kRoomX[1] = {
    {3664.0f, 4288.0f, 7, {0x1CE0, 0x1CE4, 0x1CE8, 0x1CEC, 0x1CF0, 0x1D0C, 0x1D10},
     {4055.0f, 3880.0f, 4170.0f, 3724.0f, 4160.0f, 3710.0f, 4180.0f}, 0x67},
};
inline float room_x_kind_word(const RoomXKind& k, int i, float l, float r) {
  return room_x_word(k.stock[i], k.room_l, k.room_r, l, r, (k.scale >> i) & 1);
}

// Wide stages (B-online-wide-map-host-points, ONLINE_SYNC_AND_DESYNC.md §1.7.1): a DLC boss's own code unpacks the
// points its host packed with 8243F648 (u16 tenths of a pixel each, x in the high half), so past 6553.6 px (409.6 tiles)
// a point arrives as point mod 6553.6. A clone's module (hodai_engine.cpp HODAI_WIDE_SPOT / HODAI_WIDE_MOVE,
// enemyclone.WIDE_POINTS) unwraps each to the period nearest the boss's own position. The same rule as the HoD proxy's
// tools/hodproxy/widemap.h (max_k, unwrap) for the exe's receivers; widepoint_test.cpp checks that they agree.
constexpr double kWidePeriod = 6553.6;   // 65536 tenths of a pixel
// The period count an axis of `extent` px can hold: 0 = one period (nothing to unwrap)
inline int wide_max_k(double extent) {
  if (!(extent > kWidePeriod) || !std::isfinite(extent)) return 0;
  return (int)std::floor((extent - 1e-3) / kWidePeriod);
}
// The true value nearest `ref` among wire + k * kWidePeriod, k in [-1, kmax]; kmax 0 or a value that isn't a wrapped one:
// wire unchanged
inline double wide_unwrap(double wire, double ref, int kmax) {
  if (kmax <= 0 || !std::isfinite(wire) || !std::isfinite(ref) || wire < -0.05 || wire >= kWidePeriod) return wire;
  double k = std::floor((ref - wire) / kWidePeriod + 0.5);
  if (k < 0) k = wire >= kWidePeriod - 256.0 ? -1 : 0;   // (-1 only for a value just under the top: -1 px is 6552.6)
  if (k > kmax) k = kmax;
  return wire + k * kWidePeriod;
}
inline uint32_t wide_bits(float f) {
  uint32_t u;
  std::memcpy(&u, &f, 4);
  return u;
}
inline float wide_float(uint32_t u) {
  float f;
  std::memcpy(&f, &u, 4);
  return f;
}
// A point as two float words in one register (x the high word, y the low one: as the Grim Reaper's sickle fire passes
// its unpacked spot to its shot request), each axis unwrapped against (rx, ry)
inline uint64_t wide_pair(uint64_t xy, double rx, double ry, int kx, int ky) {
  const float x = wide_float(uint32_t(xy >> 32)), y = wide_float(uint32_t(xy));
  const double nx = wide_unwrap(x, rx, kx), ny = wide_unwrap(y, ry, ky);
  const uint32_t bx = nx != x ? wide_bits(float(nx)) : uint32_t(xy >> 32), by = ny != y ? wide_bits(float(ny)) : uint32_t(xy);
  return uint64_t(bx) << 32 | by;
}
// A float field a call may have written: its bits before and after. Unchanged: false (left as it is, so a value
// unwrapped earlier is never shifted again); changed: true, *out the new value unwrapped against ref
inline bool wide_written(uint32_t before, uint32_t after, double ref, int kmax, float* out) {
  if (before == after) return false;
  const float v = wide_float(after);
  const double n = wide_unwrap(v, ref, kmax);
  if (n == v) return false;
  *out = float(n);
  return true;
}

}  // namespace hodgame
