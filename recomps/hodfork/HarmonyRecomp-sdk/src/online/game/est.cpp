// OpenHoD online: R1 step 4b part 2, enemy state (EST) and easing (est.h).
#include "est.h"

#include <algorithm>
#include <cmath>
#include <cstring>

namespace online::game::est {
namespace {

void Put16(std::vector<uint8_t>* b, uint16_t v) {
  b->push_back(static_cast<uint8_t>(v));
  b->push_back(static_cast<uint8_t>(v >> 8));
}
void Put32(std::vector<uint8_t>* b, uint32_t v) {
  for (int i = 0; i < 4; ++i) b->push_back(static_cast<uint8_t>(v >> (8 * i)));
}
void PutF(std::vector<uint8_t>* b, float f) {
  uint32_t v = 0;
  std::memcpy(&v, &f, 4);
  Put32(b, v);
}
uint16_t Get16(const uint8_t* p) { return static_cast<uint16_t>(p[0] | (p[1] << 8)); }
uint32_t Get32(const uint8_t* p) {
  return uint32_t(p[0]) | (uint32_t(p[1]) << 8) | (uint32_t(p[2]) << 16) | (uint32_t(p[3]) << 24);
}
float GetF(const uint8_t* p) {
  const uint32_t v = Get32(p);
  float f = 0.f;
  std::memcpy(&f, &v, 4);
  return f;
}
bool Sane(float f) { return std::isfinite(f) && std::fabs(f) < 1e7f; }

constexpr size_t kHeader = 8 + 2;
constexpr size_t kRecord = 2 + 1 + 2 + 4 * 4 + 1 + 4;

}  // namespace

std::vector<std::vector<uint8_t>> Encode(const std::vector<Est>& records, uint16_t* seq, uint32_t frame) {
  std::vector<std::vector<uint8_t>> out;
  for (size_t at = 0; at < records.size(); at += kPerMessage) {
    const size_t n = std::min(kPerMessage, records.size() - at);
    std::vector<uint8_t> b;
    b.reserve(kHeader + n * kRecord);
    b.push_back(kVersion);
    b.push_back(kKindEst);
    Put16(&b, (*seq)++);
    Put32(&b, frame);
    Put16(&b, static_cast<uint16_t>(n));
    for (size_t i = at; i < at + n; ++i) {
      const Est& e = records[i];
      Put16(&b, e.net_id);
      b.push_back(e.gen);
      Put16(&b, e.epoch);
      PutF(&b, e.x);
      PutF(&b, e.y);
      PutF(&b, e.vx);
      PutF(&b, e.vy);
      b.push_back(e.facing ? 1 : 0);
      PutF(&b, e.hp);
    }
    out.push_back(std::move(b));
  }
  return out;
}

bool Decode(const uint8_t* data, size_t size, std::vector<Est>* out, uint32_t* frame) {
  if (!data || size < kHeader || data[0] != kVersion || data[1] != kKindEst) return false;
  const size_t n = Get16(data + 8);
  if (n == 0 || n > kPerMessage || size != kHeader + n * kRecord) return false;
  if (frame) *frame = Get32(data + 4);
  std::vector<Est> v;
  v.reserve(n);
  const uint8_t* p = data + kHeader;
  for (size_t i = 0; i < n; ++i, p += kRecord) {
    Est e;
    e.net_id = Get16(p);
    e.gen = p[2];
    e.epoch = Get16(p + 3);
    e.x = GetF(p + 5);
    e.y = GetF(p + 9);
    e.vx = GetF(p + 13);
    e.vy = GetF(p + 17);
    e.facing = p[21];
    e.hp = GetF(p + 22);
    if (!Sendable(e)) continue;  // (one bad record costs only itself)
    v.push_back(e);
  }
  *out = std::move(v);
  return true;
}

bool Sendable(const Est& e) {
  return Sane(e.x) && Sane(e.y) && Sane(e.vx) && Sane(e.vy) && std::isfinite(e.hp) && e.facing <= 1;
}

std::vector<size_t> Schedule::Due(uint32_t now, const std::vector<Candidate>& c) {
  // The nearest kNearMax "near" enemies get the near rate; every other one the far rate.
  std::vector<size_t> near;
  for (size_t i = 0; i < c.size(); ++i)
    if (c[i].near) near.push_back(i);
  std::sort(near.begin(), near.end(), [&](size_t a, size_t b) {
    return c[a].near_dist < c[b].near_dist || (c[a].near_dist == c[b].near_dist && c[a].net_id < c[b].net_id);
  });
  std::vector<bool> fast(c.size(), false);
  for (size_t k = 0; k < near.size() && k < kNearMax; ++k) fast[near[k]] = true;
  // The far ones' credit grows with the clock (one that went back, a new stage's, starts it full)
  if (now < credit_at_) credit_ = kCreditMax;
  else credit_ = std::min(kCreditMax, credit_ + static_cast<uint64_t>(now - credit_at_) * kFarPerSecond);
  credit_at_ = now;
  struct Far {
    size_t i;
    uint32_t age;  // net frames since its last EST
  };
  std::vector<size_t> out;
  std::vector<Far> far;
  for (size_t i = 0; i < c.size(); ++i) {
    auto it = last_.find(c[i].net_id);
    // (never sent; or the clock went back: a new stage's clock)
    const uint32_t age = it == last_.end() || now < it->second ? UINT32_MAX : now - it->second;
    if (age < (fast[i] ? kNearEvery : kFarEvery)) continue;
    if (fast[i]) out.push_back(i);
    else far.push_back({i, age});
  }
  const size_t allowed = static_cast<size_t>(credit_ / 60);
  if (far.size() > allowed) {  // (near a player first, then the longest unsent)
    std::sort(far.begin(), far.end(), [&](const Far& a, const Far& b) {
      if (c[a.i].near != c[b.i].near) return c[a.i].near;
      return a.age != b.age ? a.age > b.age : c[a.i].net_id < c[b.i].net_id;
    });
    far.resize(allowed);
  }
  credit_ -= far.size() * 60;
  for (const Far& f : far) out.push_back(f.i);
  for (size_t i : out) last_[c[i].net_id] = now;
  std::sort(out.begin(), out.end());
  return out;
}

bool Target(const EaseIn& in, float* px, float* py) {
  const int32_t age = static_cast<int32_t>(in.now - in.est_frame);
  if (age > static_cast<int32_t>(kStaleFrames)) return false;
  const float dt = static_cast<float>(std::clamp<int32_t>(age, 0, static_cast<int32_t>(kExtrapCap))) / 60.f;
  *px = in.est.x + std::clamp(in.est.vx, -kMaxSpeed, kMaxSpeed) * dt;
  *py = in.est.y + std::clamp(in.est.vy, -kMaxSpeed, kMaxSpeed) * dt;
  return Sane(*px) && Sane(*py);
}

EaseOut Ease(const EaseIn& in) {
  EaseOut out;
  float px = 0.f, py = 0.f;
  if (!Sane(in.x) || !Sane(in.y) || !Target(in, &px, &py)) return out;
  const float ex = px - in.x, ey = py - in.y;
  out.err = std::hypot(ex, ey);
  // (p stopped kExtrapCap frames after the EST; a moving enemy may be that much further on by now)
  const float past = static_cast<float>(std::max<int32_t>(
                         static_cast<int32_t>(in.now - in.est_frame) - static_cast<int32_t>(kExtrapCap), 0)) / 60.f;
  out.dead = kDeadZone + past * std::min(std::hypot(in.est.vx, in.est.vy), kMaxSpeed);
  // (on a path: either copy may have turned or set out again right after the EST)
  if (in.path_speed > 0.f)
    out.dead += std::min(in.path_speed, kMaxSpeed) *
                static_cast<float>(std::max<int32_t>(static_cast<int32_t>(in.now - in.est_frame), 0)) / 60.f;
  if (!(out.err >= out.dead)) return out;
  if (in.one_way && !(in.vx_local * in.est.vx > 0.f)) return out;  // (another crossing, or one of them waits)
  float cap = (out.err <= kNearErr && in.same_area) ? kStepNear : kStepFar;
  cap = std::min(cap, in.flier ? kStepNear : kStepWalker);
  const float step = std::min(kGain * out.err, cap);
  float dx = ex / out.err * step, dy = ey / out.err * step;
  if (in.one_way && (dx > 0.f) != (in.vx_local > 0.f)) dx = 0.f;
  if (!in.flier) {
    if (in.vx_local != 0.f && (dx > 0.f) != (in.vx_local > 0.f)) dx = 0.f;  // (no wall test on that side)
    // (in front already; or they walk toward each other, near: one of them turned first)
    if (in.vx_local != 0.f && (in.ahead > kHoldTo || (in.vx_local * in.est.vx < 0.f && out.err <= kNearErr))) dx = 0.f;
    if (in.on_ground && (dx > 0.f ? in.pit_right : in.pit_left)) dx = 0.f;   // (nobody else tests the floor)
    if (in.on_ground && dy < 0.f) dy = 0.f;                                // (a lift would leave the ground)
  }
  if (dx == 0.f && dy == 0.f) return out;
  out.move = true;
  out.dx = dx;
  out.dy = dy;
  return out;
}

namespace {
int Way(float vx) { return vx > kStill ? 1 : vx < -kStill ? -1 : 0; }
}  // namespace

bool SameRound(const EaseIn& in) {
  float px = 0.f, py = 0.f;
  return Way(in.vx_local) != 0 && Way(in.vx_local) == Way(in.est.vx) && Target(in, &px, &py) &&
         std::fabs(px - in.x) < kRoundHalf * std::fabs(in.vx_local);
}

float RoundClock(float clock, float dx, float vx) {
  const float t = clock + dx / vx;
  return Way(vx) != 0 && std::isfinite(t) ? std::max(t, 0.f) : clock;
}

void Walk::Add(uint32_t frame, float x, float vx) {
  if (!places_.empty() && static_cast<int32_t>(frame - places_.back().frame) <= 0) {
    if (frame == places_.back().frame) return;  // (the same net frame again)
    *this = Walk{};                             // (the clock went back)
  }
  places_.push_back({frame, x, vx, made_up_});
  if (places_.size() > kTrackMax) places_.pop_front();
}

void Walk::Compare(const Est& e, uint32_t est_frame) {
  if (any_ && looked_ == est_frame) return;
  const Place* at = nullptr;
  int32_t off = 3;  // (the place nearest that frame, at most 2 frames off, moved on by the difference)
  for (const Place& p : places_)
    if (const int32_t d = static_cast<int32_t>(est_frame - p.frame); std::abs(d) < std::abs(off)) at = &p, off = d;
  if (!at) return;
  any_ = true, looked_ = est_frame;
  const int mine = Way(at->vx), its = Way(e.vx);
  const float t = static_cast<float>(off) / 60.f;
  const float front = (at->x + std::clamp(at->vx, -kMaxSpeed, kMaxSpeed) * t - e.x) * static_cast<float>(mine);
  if (mine == 0) {
    ahead_ = 0.f;  // (it stands: brought nearer by its place, either way)
  } else if (its == mine) {
    ahead_ = front + (made_up_ - at->made_up);
  } else if (its == 0) {
    ahead_ = std::max(front + (made_up_ - at->made_up), 0.f);  // (the owner's stands: ahead by the way it has gone off)
  }
  // (The owner's walks the other way: one of them turned first, and which can't be told from this EST, however long it lasts:
  // a copy far behind has yet to reach the wall. What was known counts on.)
  if (!Sane(ahead_)) ahead_ = 0.f;
}

float Walk::Hold(float step, float vx) {
  if (ahead_ <= kHoldTo) holding_ = false;
  else if (ahead_ > kHoldFrom) holding_ = true;
  // (its step went another way than it walks now: it turned, or something else moved it)
  if (!holding_ || !std::isfinite(step) || Way(vx) == 0 || !(step * vx > 0.f)) return 0.f;
  const float part = std::clamp(ahead_ / kHoldAll, kHoldLeast, kHoldMost);
  const float back = std::min(part * std::min(std::fabs(step), kStepFar), ahead_);
  made_up_ -= back, ahead_ -= back;
  return step > 0.f ? -back : back;
}

float Walk::Hurry(float vx) {
  if (ahead_ >= -kHoldTo) hurrying_ = false;
  else if (ahead_ < -kHoldFrom) hurrying_ = true;
  if (!hurrying_ || Way(vx) == 0) return 0.f;
  const float on = std::min(kGain * -ahead_, kStepWalker);
  made_up_ += on, ahead_ += on;
  return vx > 0.f ? on : -on;
}

void Walk::Pushed(float dx, float vx) {
  if (Way(vx) == 0) {  // (moved where it stands: its places before that say nothing about its way)
    places_.clear();
    return;
  }
  const float on = dx * static_cast<float>(Way(vx));
  made_up_ += on, ahead_ += on;
}

void Trail::Add(uint32_t frame, float x, float y, float vx, float vy) {
  if (!places_.empty() && static_cast<int32_t>(frame - places_.back().frame) <= 0) {
    if (frame == places_.back().frame) return;  // (the same net frame again)
    *this = Trail{};                            // (the clock went back)
  }
  places_.push_back({frame, x, y, std::clamp(vx, -kMaxSpeed, kMaxSpeed), std::clamp(vy, -kMaxSpeed, kMaxSpeed), given_x_, given_y_});
  if (places_.size() > kTrackMax) places_.pop_front();
}

void Trail::Compare(const Est& e, uint32_t est_frame) {
  if (known_ && looked_ == est_frame) return;
  const Place* at = nullptr;
  int32_t off = 3;  // (as Walk::Compare)
  for (const Place& p : places_)
    if (const int32_t d = static_cast<int32_t>(est_frame - p.frame); std::abs(d) < std::abs(off)) at = &p, off = d;
  if (!at) return;
  const float t = static_cast<float>(off) / 60.f;
  ex_ = e.x - (at->x + at->vx * t) - (given_x_ - at->given_x);
  ey_ = e.y - (at->y + at->vy * t) - (given_y_ - at->given_y);
  known_ = Sane(ex_) && Sane(ey_), looked_ = est_frame;
  if (!known_) ex_ = ey_ = 0.f;
}

void Trail::Moved(float dx, float dy) { given_x_ += dx, given_y_ += dy, ex_ -= dx, ey_ -= dy; }

bool Trail::Pulling() {
  const float err = std::hypot(ex_, ey_);
  if (err < kHoldTo) pulling_ = false;
  else if (err >= kDeadZone) pulling_ = true;
  return pulling_;
}

SettleOut Settle(const SettleIn& in, Walk* walk, Trail* trail) {
  SettleOut out;
  if (!trail->known()) return out;
  const float ex = trail->ex(), ey = trail->ey();
  out.err = std::hypot(ex, ey);
  const bool pull = trail->Pulling();
  const float step = pull ? std::min(kGain * out.err, in.flier ? kStepNear : kStepWalker) / out.err : 0.f;
  if (in.flier) {
    if (in.one_way && (!(in.vx * in.est_vx > 0.f) || !(std::fabs(ex) < in.half_way))) return out;
    if (in.one_way && ex * in.vx < 0.f) {  // (ahead: slower, never backwards)
      if (pull && in.step * in.vx > 0.f) out.dx = -kHoldLeast * std::clamp(in.step, -kStepFar, kStepFar);
    } else if (!(in.turns && in.vx * in.est_vx < 0.f && ex * in.vx < 0.f)) {  // (one of them has yet to turn: est.h)
      out.dx = ex * step;
    }
    out.dy = ey * step;
  } else if (!in.on_ground && in.falls) {
    return out;
  } else {
    const bool pit = ex > 0.f ? in.pit_right : in.pit_left, pit_on = in.vx > 0.f ? in.pit_right : in.pit_left;
    if (Way(in.vx) == 0) {
      out.dx = pit ? 0.f : ex * step;
    } else if (const float back = walk->Hold(in.step, in.vx); back != 0.f) {
      out.dx = back;
    } else if (in.vx * in.est_vx < 0.f && ex * in.vx < 0.f && std::fabs(ex) > kOtherWay && in.step * in.vx > 0.f) {
      out.dx = -kHoldMost * std::clamp(in.step, -kStepFar, kStepFar);  // (they do different things: it goes off slower)
      walk->Pushed(out.dx, in.vx);
    } else if (!pit_on) {
      out.dx = walk->Hurry(in.vx);
    }
    // (up and down only what flies inside walls: the floor holds the others)
    if (!in.on_ground) out.dy = ey * step;
    if (Way(in.vx) == 0 && out.dx != 0.f) walk->Pushed(out.dx, in.vx);
  }
  if (!(out.move = out.dx != 0.f || out.dy != 0.f)) return out;
  trail->Moved(out.dx, out.dy);
  return out;
}

void Track::Add(const PathPlace& p) {
  if (!places_.empty() && static_cast<int32_t>(p.frame - places_.back().frame) <= 0) {
    if (p.frame == places_.back().frame) return;  // (the same net frame again)
    places_.clear();                              // (the clock went back)
  }
  places_.push_back(p);
  if (places_.size() > kTrackMax) places_.pop_front();
}

bool Track::Behind(const Est& e, uint32_t est_frame, float path_speed, float* behind, bool* apart) const {
  if (apart) *apart = false;
  if (!(path_speed > 0.f)) return false;
  // The place nearest that frame, at most 2 frames off (a frame dropped here), moved on by the difference.
  const PathPlace* at = nullptr;
  size_t at_i = 0;
  int32_t off = 3;
  for (size_t i = 0; i < places_.size(); ++i)
    if (const int32_t d = static_cast<int32_t>(est_frame - places_[i].frame); std::abs(d) < std::abs(off))
      at = &places_[i], at_i = i, off = d;
  if (!at) return false;
  const float mine = std::hypot(at->vx, at->vy), its = std::hypot(e.vx, e.vy);
  // (the owner's walks this path: at its speed, the same way. A walker's own vy may be in the EST: a fall is not compared)
  if (mine < 0.5f * path_speed || std::fabs(its - path_speed) > 0.02f * path_speed + 0.5f) return false;
  const float ux = at->vx / mine, uy = at->vy / mine;
  const float dead = std::max(kPathDead, kPathDeadFrames * path_speed / 60.f);
  if ((e.vx * ux + e.vy * uy) < 0.95f * its) {
    // Where it last walked the owner's way, and its way since then: that far ahead, unless the owner's went on beyond it.
    float way = 0.f;
    for (size_t i = at_i; i-- > 0;) {
      const PathPlace &q = places_[i], &next = places_[i + 1];
      if (static_cast<int32_t>(at->frame - q.frame) > static_cast<int32_t>(kPathTurn)) break;
      way += std::hypot(next.vx, next.vy) * static_cast<float>(next.frame - q.frame) / 60.f;
      const float v = std::hypot(q.vx, q.vy);
      if (v < 0.5f * path_speed || e.vx * q.vx + e.vy * q.vy < 0.95f * its * v) continue;
      const float dx = e.x - q.x, dy = e.y - q.y;
      const float b = (dx * q.vx + dy * q.vy) / v - way - (places_.back().made_up - q.made_up);
      if (std::fabs(dy * q.vx - dx * q.vy) / v > kDeadZone || b > dead) break;
      *behind = b > -dead ? 0.f : b;
      return true;
    }
    if (apart) *apart = true;
    return false;
  }
  const float t = static_cast<float>(off) / 60.f;
  const float ex = e.x - (at->x + at->vx * t), ey = e.y - (at->y + at->vy * t);
  if (std::fabs(ey * ux - ex * uy) > kDeadZone) return false;  // (beside it: another stretch of the path)
  // What was made up since then no longer counts.
  const float b = ex * ux + ey * uy - (places_.back().made_up - at->made_up);
  *behind = std::fabs(b) < dead ? 0.f : b;
  return true;
}

}  // namespace online::game::est
