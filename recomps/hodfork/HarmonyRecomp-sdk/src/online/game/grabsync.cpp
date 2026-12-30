// OpenHoD online: grabbed and thrown enemies, the rules and the wire (grabsync.h).
#include "grabsync.h"

#include <algorithm>
#include <bit>
#include <cmath>
#include <utility>

#include "side.h"

namespace online::game::grabsync {

namespace gr = ::hod::grab;

namespace {

constexpr uint8_t kLastEnd = static_cast<uint8_t>(gr::End::kLeft);

struct Out {
  std::vector<uint8_t> b;
  void U8(uint8_t v) { b.push_back(v); }
  void U16(uint16_t v) { U8(static_cast<uint8_t>(v)), U8(static_cast<uint8_t>(v >> 8)); }
  void U32(uint32_t v) { U16(static_cast<uint16_t>(v)), U16(static_cast<uint16_t>(v >> 16)); }
  void F(float v) { U32(std::bit_cast<uint32_t>(v)); }
};
struct In {
  const uint8_t* p;
  size_t left;
  bool ok = true;
  uint8_t U8() {
    if (!left) return ok = false, uint8_t{0};
    return --left, *p++;
  }
  uint16_t U16() {
    const uint16_t lo = U8();
    return static_cast<uint16_t>(lo | U8() << 8);
  }
  uint32_t U32() {
    const uint32_t lo = U16();
    return lo | static_cast<uint32_t>(U16()) << 16;
  }
  float F() { return std::bit_cast<float>(U32()); }
};

bool Place(float x, float y) {
  return std::isfinite(x) && std::isfinite(y) && std::fabs(x) <= kMaxPlace && std::fabs(y) <= kMaxPlace;
}
bool Newer(uint16_t a, uint16_t b) { return static_cast<int16_t>(a - b) > 0; }
bool NewerLife(uint8_t a, uint8_t b) { return static_cast<int8_t>(a - b) > 0; }
bool SameHold(const gr::HoldArgs& a, const gr::HoldArgs& b) { return a.mode == b.mode && a.x == b.x && a.y == b.y; }

}  // namespace

void ThingOwners::Info(uint16_t id, uint32_t host, bool (*here)(uint32_t), uint32_t* owner, uint16_t* epoch) const {
  const auto it = given_.find(id);
  *epoch = it == given_.end() ? 0 : it->second.epoch;
  *owner = it == given_.end() || !here(it->second.owner) ? host : it->second.owner;
}
uint16_t ThingOwners::Give(uint16_t id, uint32_t member) {
  Row& r = given_[id];
  r.owner = member;
  return ++r.epoch;
}
void ThingOwners::Apply(uint16_t id, uint32_t member, uint16_t epoch) {
  const auto it = given_.find(id);
  if (it == given_.end() || !Newer(it->second.epoch, epoch)) given_[id] = {member, epoch};
}

std::vector<uint8_t> Encode(const Msg& m, uint8_t kind) {
  Out o;
  o.U8(kVersion), o.U8(kind), o.U32(m.seed), o.U8(static_cast<uint8_t>(m.what));
  o.U16(m.net_id), o.U8(m.gen), o.U32(m.grab), o.U16(m.epoch);
  switch (m.what) {
    case What::kReq:
    case What::kDeny:
    case What::kGive: break;
    case What::kHold:
      o.U8((m.hold.mode == gr::Mode::kRide ? 1 : 0) | (m.hold.freeze ? 2 : 0) | (m.hold.keep_on_hurt ? 4 : 0));
      o.F(m.hold.x), o.F(m.hold.y), o.F(m.hold.time);
      break;
    case What::kThrow:
      o.U8((m.through ? 1 : 0) | (m.flight.bounced ? 2 : 0));
      o.F(m.flight.x), o.F(m.flight.y), o.F(m.flight.vx), o.F(m.flight.vy);
      o.F(m.flight.gravity), o.F(m.flight.time_left), o.F(m.flight.bounce);
      break;
    case What::kEnd:
      o.U8(static_cast<uint8_t>(m.why)), o.U8(m.surface), o.F(m.x), o.F(m.y);
      break;
  }
  return std::move(o.b);
}

bool Decode(const uint8_t* data, size_t size, Msg* out, uint8_t kind) {
  if (!data) return false;
  In i{data, size};
  Msg m;
  if (i.U8() != kVersion || i.U8() != kind) return false;
  m.seed = i.U32(), m.what = static_cast<What>(i.U8());
  m.net_id = i.U16(), m.gen = i.U8(), m.grab = i.U32(), m.epoch = i.U16();
  bool good = true;
  switch (m.what) {
    case What::kReq:
    case What::kDeny:
    case What::kGive: break;
    case What::kHold: {
      const uint8_t f = i.U8();
      m.hold.mode = f & 1 ? gr::Mode::kRide : gr::Mode::kCarry, m.hold.freeze = f & 2, m.hold.keep_on_hurt = f & 4;
      m.hold.x = i.F(), m.hold.y = i.F(), m.hold.time = i.F();
      good = gr::Valid(m.hold);
      break;
    }
    case What::kThrow: {
      const uint8_t f = i.U8();
      m.through = f & 1, m.flight.bounced = f & 2;
      m.flight.x = i.F(), m.flight.y = i.F(), m.flight.vx = i.F(), m.flight.vy = i.F();
      m.flight.gravity = i.F(), m.flight.time_left = i.F(), m.flight.bounce = i.F();
      gr::ThrowArgs a;
      a.vx = m.flight.vx, a.vy = m.flight.vy, a.gravity = m.flight.gravity, a.time = m.flight.time_left;
      a.bounce = m.flight.bounce;
      good = gr::Valid(a) && Place(m.flight.x, m.flight.y);
      break;
    }
    case What::kEnd: {
      const uint8_t why = i.U8();
      m.why = static_cast<gr::End>(why), m.surface = i.U8(), m.x = i.F(), m.y = i.F();
      good = why <= kLastEnd && (m.surface <= 2 || m.surface == kNoSurface) && Place(m.x, m.y);
      break;
    }
    default: return false;
  }
  if (!i.ok || i.left || !good || !m.grab) return false;
  *out = m;
  return true;
}

void Sync::Reset(uint32_t seed) {
  // (next_ goes on: a number is never used twice in one run)
  mine_.clear(), copies_.clear();
  seed_ = seed;
  n_ = Counts{};
}

bool Sync::Known(uint16_t net_id) const {
  if (copies_.count(net_id)) return true;
  for (const auto& [serial, m] : mine_)
    if (m.net_id == net_id) return true;
  return false;
}
bool Sync::MayGrab(uint16_t net_id) const { return seed_ && !Known(net_id); }

Msg Sync::Of(What what, const Mine& m) const {
  Msg o;
  o.what = what, o.seed = seed_, o.net_id = m.net_id, o.gen = m.gen, o.grab = m.grab, o.epoch = m.epoch;
  return o;
}

void Sync::Grabbed(uint32_t serial, uint16_t net_id, uint8_t gen, uint32_t now) {
  Mine m;
  m.net_id = net_id, m.gen = gen, m.grab = next_++, m.since = now;
  if (!next_) next_ = 1;
  const auto it = mine_.insert_or_assign(serial, m).first;
  Try(serial, it->second, now);
}

// A waiting grab: counts once the owner table names this PC; else asks the owner
bool Sync::Try(uint32_t serial, Mine& m, uint32_t now) {
  uint32_t owner = 0;
  uint16_t epoch = 0;
  if (!g_->Owner(m.net_id, m.gen, &owner, &epoch)) return false;   // (an older life)
  if (owner && owner == g_->Self()) {   // (0: no member is known yet)
    float left = 0;
    gr::HoldArgs a;
    if (!g_->Holding(serial, &a, &left)) return true;   // (it ended this moment: Ended comes)
    m.counts = true, m.epoch = epoch, m.sent = a, m.sent_at = now;
    n_.holds++;
    Msg o = Of(What::kHold, m);
    o.hold = a, o.hold.time = std::clamp(left, 0.01f, gr::kMaxHoldTime);
    g_->Send(side::kAll, Encode(o));
    g_->Confirm(serial);   // (a throw that waited starts here: Thrown comes after the HOLD)
    return true;
  }
  if (now - m.since >= kAskFor) return false;
  if (owner && (owner != m.asked || now - m.last >= kAskEvery)) {
    if (!m.asked) n_.asked++;
    m.asked = owner, m.last = now;
    g_->Send(owner, Encode(Of(What::kReq, m)));
  }
  return true;
}

void Sync::Thrown(uint32_t serial, const gr::Flight& f, bool through) {
  const auto it = mine_.find(serial);
  if (it == mine_.end() || !it->second.counts) return;
  it->second.thrown = true;
  Msg o = Of(What::kThrow, it->second);
  o.flight = f, o.flight.time_left = std::clamp(f.time_left, 0.01f, gr::kMaxThrowTime), o.through = through;
  g_->Send(side::kAll, Encode(o));
}

void Sync::Landed(uint32_t serial, gr::Surface s) {
  if (const auto it = mine_.find(serial); it != mine_.end()) it->second.surface = static_cast<uint8_t>(s);
}

void Sync::Ended(uint32_t serial, gr::End why, float x, float y) {
  const auto it = mine_.find(serial);
  if (it == mine_.end()) return;
  if (it->second.counts) {   // (a waiting grab: nobody else knows of it)
    Msg o = Of(What::kEnd, it->second);
    o.why = why, o.surface = it->second.surface, o.x = x, o.y = y;
    g_->Send(side::kAll, Encode(o));
  }
  mine_.erase(it);
}

void Sync::Cancel(uint32_t serial, gr::End why) {
  const auto it = mine_.find(serial);
  if (it == mine_.end()) return;
  if (why == gr::End::kTaken) n_.denied++;
  if (it->second.counts) {   // (its HOLD may still be on its way to somebody who has the newer holder's END already)
    Msg o = Of(What::kEnd, it->second);
    o.why = why;
    g_->Send(side::kAll, Encode(o));
  }
  mine_.erase(it);   // (before the call: its end is told here, not by Ended)
  g_->Cancel(serial, why);
}

// ---- the others' grabs
void Sync::Make(uint16_t net_id, Copy& c) {
  if (c.serial || c.lost || c.thrown) return;   // (a flight already under way: END puts it down)
  uint8_t gen = 0;
  bool alive = false;
  if (!g_->Life(net_id, &gen, &alive) || gen != c.gen || !alive) return;
  c.serial = g_->HoldCopy(net_id, c.holder, c.hold);
}

void Sync::Drop(std::map<uint16_t, Copy>::iterator it, gr::End why) {
  const Copy c = it->second;
  const uint16_t net_id = it->first;
  copies_.erase(it);
  if (!c.serial && why != gr::End::kTaken) g_->NeverMade(net_id);
  if (c.serial && g_->CopyThere(c.serial)) g_->EndCopy(c.serial, why, kNoSurface, false, 0, 0);
}

void Sync::OnReq(uint32_t from, const Msg& m) {
  uint32_t owner = 0;
  uint16_t epoch = 0;
  if (!g_->Owner(m.net_id, m.gen, &owner, &epoch)) owner = g_->Self();   // (a life that is over here: refused below)
  if (owner == from) g_->GiveAgain(m.net_id, from);
  if (owner != g_->Self()) return;   // (given away meanwhile: the OWN on its way to the asker names the new owner)
  uint8_t gen = 0;
  bool alive = false;
  const bool ok = g_->Life(m.net_id, &gen, &alive) && gen == m.gen && alive && !Known(m.net_id) && g_->CanGive(m.net_id);
  if (ok && g_->Give(m.net_id, m.gen, from)) {
    n_.given++;
    return;
  }
  Msg o = m;
  o.what = What::kDeny;
  g_->Send(from, Encode(o));
}

void Sync::OnHold(uint32_t from, const Msg& m) {
  uint8_t gen = 0;
  bool alive = false;
  if (g_->Life(m.net_id, &gen, &alive) && NewerLife(gen, m.gen)) return void(n_.dropped++);
  for (auto it = mine_.begin(); it != mine_.end(); ++it) {
    if (it->second.net_id != m.net_id) continue;
    if (NewerLife(m.gen, it->second.gen)) continue;   // (its death is on its way here and ends ours; the copy waits)
    if (it->second.counts && !Newer(m.epoch, it->second.epoch)) return void(n_.dropped++);
    Cancel(it->first, gr::End::kTaken);
    break;
  }
  auto it = copies_.find(m.net_id);
  if (it != copies_.end()) {
    Copy& c = it->second;
    if (c.holder == from && c.grab == m.grab) {
      c.hold = m.hold;
      if (!c.thrown && c.serial && g_->CopyThere(c.serial)) g_->MoveCopy(c.serial, m.hold);
      return;
    }
    if (NewerLife(c.gen, m.gen) || (c.gen == m.gen && Newer(c.epoch, m.epoch))) return void(n_.dropped++);
    Drop(it, gr::End::kTaken);
  }
  Copy c;
  c.holder = from, c.grab = m.grab, c.epoch = m.epoch, c.gen = m.gen, c.hold = m.hold;
  n_.copies++;
  Make(m.net_id, copies_[m.net_id] = c);
}

void Sync::Take(uint32_t from, const Msg& m) {
  if (!seed_ || m.seed != seed_ || from == g_->Self() || !g_->Present(from)) return void(n_.dropped++);
  if (m.what == What::kGive) return void(n_.dropped++);   // (ThingOwners')
  if (m.what == What::kReq) return OnReq(from, m);
  if (m.what == What::kDeny) {
    for (auto& [serial, o] : mine_)
      if (o.net_id == m.net_id && o.grab == m.grab && !o.counts) return Cancel(serial, gr::End::kTaken);
    return void(n_.dropped++);
  }
  if (m.what == What::kHold) return OnHold(from, m);
  const auto it = copies_.find(m.net_id);
  if (it == copies_.end() || it->second.holder != from || it->second.grab != m.grab) {
    if (m.what == What::kEnd && m.why != gr::End::kTaken) g_->EndMissed(m.net_id, m.x, m.y);
    return void(n_.dropped++);
  }
  Copy& c = it->second;
  const bool there = c.serial && g_->CopyThere(c.serial);
  if (m.what == What::kThrow) {
    c.thrown = true;
    if (there) g_->ThrowCopy(c.serial, m.flight, m.through);
    return;
  }
  const uint32_t serial = c.serial;
  const uint8_t gen = c.gen;
  copies_.erase(it);
  const bool place = m.why != gr::End::kTaken;   // (taken: the newer holder has its place)
  if (there) return g_->EndCopy(serial, m.why, m.surface, place, m.x, m.y);
  if (!place) return;
  g_->EndMissed(m.net_id, m.x, m.y);
  uint8_t now_gen = 0;
  bool alive = false;
  if (m.why != gr::End::kEnemyDied && g_->Life(m.net_id, &now_gen, &alive) && now_gen == gen && alive)
    g_->PlaceFree(m.net_id, m.x, m.y);
}

void Sync::Tick(uint32_t now) {
  if (!seed_) return;
  std::vector<uint32_t> over;
  for (auto& [serial, m] : mine_) {
    if (!m.counts) {
      if (!Try(serial, m, now)) over.push_back(serial);
      continue;
    }
    if (m.thrown || now - m.sent_at < kOffsetEvery) continue;
    gr::HoldArgs a;
    float left = 0;
    if (!g_->Holding(serial, &a, &left) || SameHold(a, m.sent)) continue;
    m.sent = a, m.sent_at = now;
    Msg o = Of(What::kHold, m);
    o.hold = a, o.hold.time = std::clamp(left, 0.01f, gr::kMaxHoldTime);
    g_->Send(side::kAll, Encode(o));
  }
  for (const uint32_t s : over) Cancel(s, gr::End::kTaken);

  for (auto it = copies_.begin(); it != copies_.end();) {
    const auto at = it++;
    Copy& c = at->second;
    if (!g_->Present(c.holder)) {
      Drop(at, gr::End::kLeft);
      continue;
    }
    uint8_t gen = 0;
    bool alive = false;
    if (g_->Life(at->first, &gen, &alive) && NewerLife(gen, c.gen)) {
      Drop(at, gr::End::kEnemyDied);
      continue;
    }
    if (c.serial && !c.lost && !g_->CopyThere(c.serial)) c.lost = true;
    Make(at->first, c);
  }
}

void Sync::StopAll(gr::End why) {
  std::vector<uint32_t> waiting, held;
  for (const auto& [serial, m] : mine_) (m.counts ? held : waiting).push_back(serial);
  for (const uint32_t s : waiting) Cancel(s, why);
  for (const uint32_t s : held) g_->Cancel(s, why);   // (Ended tells the others)
  while (!copies_.empty()) Drop(copies_.begin(), why);
}

}  // namespace online::game::grabsync
