// OpenHoD online: R1 step 6, remote-player prediction (pred.h).
#include "pred.h"

#include <cmath>

namespace online::game::pred {

bool Match(std::deque<Stamp>* stamps, size_t known, float x, float y, Stamp* out) {
  for (size_t i = known < stamps->size() ? known : stamps->size(); i-- > 0;) {
    const Stamp& s = (*stamps)[i];
    if (std::fabs(s.x - x) <= kMatchX && std::fabs(s.y - y) <= kMatchY) {
      *out = s;
      stamps->erase(stamps->begin(), stamps->begin() + static_cast<std::ptrdiff_t>(i) + 1);
      return true;
    }
  }
  return false;
}

void Push(std::deque<Stamp>* stamps, const Stamp& s) {
  stamps->push_back(s);
  while (stamps->size() > kStampKeep) stamps->pop_front();
}

void Target(const Stamp& s, float x, float y, int64_t now_us, float* tx, float* ty) {
  *tx = x;
  *ty = y;
  if (!s.stamped || !std::isfinite(s.vx) || !std::isfinite(s.vy)) return;
  if (std::hypot(s.vx, s.vy) > kMaxSpeed) return;
  int64_t age = now_us - s.sent_us;
  if (age <= 0) return;
  if (age > kMaxAgeUs) age = kMaxAgeUs;
  const float t = static_cast<float>(age) / 1e6f;
  float lx = s.vx * t, ly = s.vy * t;
  const float len = std::hypot(lx, ly);
  if (len > kMaxLead) {
    lx *= kMaxLead / len;
    ly *= kMaxLead / len;
  }
  *tx = x + lx;
  *ty = y + ly;
}

namespace {
bool Same(float a, float b) {
  const float tol = std::fmax(kSettlePx, std::fmax(std::fabs(a), std::fabs(b)) * kSettleRel);
  return std::fabs(a - b) <= tol;
}
}  // namespace

bool Settled(float ax, float ay, float bx, float by) { return Same(ax, bx) && Same(ay, by); }

Step OnApplied(Copy* c, float bx, float by, float nx, float ny, float tx, float ty) {
  Step st;
  const float ex = tx - bx, ey = ty - by;
  st.err = std::hypot(ex, ey);
  if (Settled(bx, by, tx, ty)) {
    // already there (a few ulps off): put it at T exactly, so no sub-ulp share is left to loop on
    st.dx = tx - nx;
    st.dy = ty - ny;
    Clear(c);
    st.eased = true;
  } else if (st.err <= kEaseMax) {
    // the copy stays on its own path plus a first share of the error; the rest follows over the next frames
    const float fx = ex / kEaseFrames, fy = ey / kEaseFrames;
    st.dx = (bx + fx) - nx;
    st.dy = (by + fy) - ny;
    c->rx = ex - fx;
    c->ry = ey - fy;
    c->left = kEaseFrames - 1;
    st.eased = true;
  } else {
    // too far to ease (a warp, a revive, a long freeze): the record wins, plus its lead
    st.dx = tx - nx;
    st.dy = ty - ny;
    Clear(c);
  }
  return st;
}

Step OnFrame(Copy* c) {
  Step st;
  if (c->left <= 0) return st;
  st.dx = c->rx / static_cast<float>(c->left);
  st.dy = c->ry / static_cast<float>(c->left);
  c->rx -= st.dx;
  c->ry -= st.dy;
  if (--c->left == 0) c->rx = c->ry = 0.f;
  return st;
}

}  // namespace online::game::pred
