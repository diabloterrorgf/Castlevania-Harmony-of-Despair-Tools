// openhod: what a level's script changes in its stage: the table, the wire and an object's next step (stageorder.h)
#include "stageorder.h"

#include <algorithm>
#include <cstring>
#include <utility>

namespace hod::stageorder {

Class ClassOf(std::string_view g) {
  static constexpr std::pair<std::string_view, Class> kOf[] = {
      {"bossDoor", Class::kBossDoor},        {"shutterV", Class::kShutter},      {"shutterH", Class::kShutter},
      {"moveFloor", Class::kLift},           {"moveFloor2", Class::kLift},       {"light", Class::kLight},
      {"firePillar", Class::kPillar},        {"ceilingEgypt", Class::kCeiling},  {"ceilingGuillotine", Class::kCeiling},
      {"ceilingPocky", Class::kCeiling},     {"eraseWall", Class::kEraseWall},   {"switch", Class::kLever},
      {"footSwitch", Class::kPlate},         {"searchSwitch", Class::kSearch},   {"enemySwitch", Class::kEnemySwitch}};
  for (const auto& [name, c] : kOf)
    if (name == g) return c;
  return Class::kNone;
}

// ---- the wire: u8 version, u8 flags (1 whole, 2 more), u32 chapter, u32 run, then the orders to the end, each: u8 kind and
// its fields, big-endian
namespace {

constexpr size_t kHead = 10;
constexpr size_t kNameMax = 23;   // (a placement's name: bossroom.cpp kName)

void P8(std::vector<uint8_t>& o, uint32_t v) { o.push_back(static_cast<uint8_t>(v)); }
void P32(std::vector<uint8_t>& o, uint32_t v) {
  for (int s = 24; s >= 0; s -= 8) o.push_back(static_cast<uint8_t>(v >> s));
}

struct Reader {
  const uint8_t* d;
  size_t n, at = 0;
  bool ok = true;
  uint32_t U8() {
    if (at + 1 > n) return ok = false, 0;
    return d[at++];
  }
  uint32_t U32() {
    if (at + 4 > n) return ok = false, 0;
    const uint32_t v = (uint32_t(d[at]) << 24) | (uint32_t(d[at + 1]) << 16) | (uint32_t(d[at + 2]) << 8) | d[at + 3];
    at += 4;
    return v;
  }
  int32_t I32() { return static_cast<int32_t>(U32()); }
  std::string Name() {
    const size_t len = U8();
    if (!len || len > kNameMax || at + len > n) return ok = false, std::string();
    std::string s(reinterpret_cast<const char*>(d + at), len);
    at += len;
    return s;
  }
};

void PutOrder(std::vector<uint8_t>& o, const Order& r) {
  P8(o, static_cast<uint32_t>(r.kind));
  switch (r.kind) {
    case Kind::kObject:
    case Kind::kSensor:
    case Kind::kReport:
      P8(o, static_cast<uint32_t>(r.key.gimmick.size()));
      o.insert(o.end(), r.key.gimmick.begin(), r.key.gimmick.end());
      P32(o, static_cast<uint32_t>(r.key.x)), P32(o, static_cast<uint32_t>(r.key.y));
      P8(o, r.on ? 1 : 0);
      if (r.kind != Kind::kObject) break;
      P32(o, static_cast<uint32_t>(r.number >> 32)), P32(o, static_cast<uint32_t>(r.number));
      if (ClassOf(r.key.gimmick) != Class::kLift || r.on) break;
      P8(o, (r.stop.stands ? 1 : 0) | (r.stop.back ? 2 : 0));
      P32(o, static_cast<uint32_t>(r.stop.last)), P32(o, static_cast<uint32_t>(r.stop.point));
      P32(o, r.stop.x), P32(o, r.stop.y);
      break;
    case Kind::kCopy:
    case Kind::kClear:
    case Kind::kRestore:
      for (const int32_t v : {r.x0, r.y0, r.x1, r.y1}) P32(o, static_cast<uint32_t>(v));
      if (r.kind == Kind::kCopy) P32(o, static_cast<uint32_t>(r.to_x)), P32(o, static_cast<uint32_t>(r.to_y));
      break;
  }
}

bool GetOrder(Reader& r, Order* out) {
  Order o;
  const uint32_t k = r.U8();
  if (k < static_cast<uint32_t>(Kind::kObject) || k > static_cast<uint32_t>(Kind::kReport)) return false;
  o.kind = static_cast<Kind>(k);
  switch (o.kind) {
    case Kind::kObject:
    case Kind::kSensor:
    case Kind::kReport: {
      o.key.gimmick = r.Name();
      o.key.x = r.I32(), o.key.y = r.I32();
      const uint32_t on = r.U8();
      if (on > 1) return false;
      o.on = on != 0;
      const Class c = ClassOf(o.key.gimmick);
      if (o.kind == Kind::kReport) return *out = std::move(o), r.ok && (c == Class::kPlate || (c == Class::kEraseWall && on));
      if (o.kind == Kind::kSensor) return *out = std::move(o), r.ok && Senses(c);
      o.number = uint64_t(r.U32()) << 32;
      o.number |= r.U32();
      if (!r.ok || !Works(c) || !o.number || (OnlyOn(c) && !o.on)) return false;
      if (c == Class::kLift && !o.on) {
        const uint32_t f = r.U8();
        if (f > 3) return false;
        o.stop.stands = f & 1, o.stop.back = (f & 2) != 0;
        o.stop.last = r.I32(), o.stop.point = r.I32();
        o.stop.x = r.U32(), o.stop.y = r.U32();
      }
      break;
    }
    case Kind::kCopy:
    case Kind::kClear:
    case Kind::kRestore:
      o.x0 = r.I32(), o.y0 = r.I32(), o.x1 = r.I32(), o.y1 = r.I32();
      if (o.kind == Kind::kCopy) o.to_x = r.I32(), o.to_y = r.I32();
      break;
  }
  *out = std::move(o);
  return r.ok;
}

}  // namespace

std::vector<std::vector<uint8_t>> Encode(const Message& m) {
  std::vector<std::vector<uint8_t>> parts;
  auto begin = [&] {
    std::vector<uint8_t> o;
    P8(o, kWireVersion);
    P8(o, m.whole ? 1 : 0);
    P32(o, static_cast<uint32_t>(m.chapter));
    P32(o, m.run);
    parts.push_back(std::move(o));
  };
  begin();
  std::vector<uint8_t> one;
  for (const Order& r : m.orders) {
    one.clear();
    PutOrder(one, r);
    if (parts.back().size() > kHead && parts.back().size() + one.size() > kPartBytes) begin();
    parts.back().insert(parts.back().end(), one.begin(), one.end());
  }
  if (m.whole)
    for (size_t i = 0; i < parts.size(); ++i)
      if (m.more || i + 1 < parts.size()) parts[i][1] |= 2;
  return parts;
}

bool Decode(const uint8_t* data, size_t size, Message* out) {
  if (!data || size < kHead || data[0] != kWireVersion || data[1] > 3 || data[1] == 2) return false;
  Reader r{data, size, 2};
  Message m;
  m.whole = data[1] & 1;
  m.more = (data[1] & 2) != 0;
  m.chapter = r.I32();
  m.run = r.U32();
  while (r.ok && r.at < r.n) {
    Order o;
    if (!GetOrder(r, &o)) return false;
    m.orders.push_back(std::move(o));
  }
  if (!r.ok) return false;
  *out = std::move(m);
  return true;
}

// ---- the table
bool Inside(const Order& o, int32_t w, int32_t h) {
  if (o.x0 < 0 || o.y0 < 0 || o.x1 <= o.x0 || o.y1 <= o.y0 || o.x1 > w || o.y1 > h) return false;
  return o.kind != Kind::kCopy ||
         (o.to_x >= 0 && o.to_y >= 0 && o.to_x <= w - (o.x1 - o.x0) && o.to_y <= h - (o.y1 - o.y0));
}

void Table::Reset(int32_t w, int32_t h) {
  objects_.clear(), sensors_.clear(), shown_.clear();
  shown_.shrink_to_fit();
  w_ = w > 0 && h > 0 ? w : 0;
  h_ = w_ ? h : 0;
}

void Table::Set(uint32_t cell, uint32_t v, Changes* out) {
  if (v == cell + 1) v = kAsMade;   // (a cell that shows itself is as made)
  if (shown_[cell] == v) return;
  shown_[cell] = v;
  if (out) out->cells.push_back(cell);
}

bool Table::Apply(const Order& o, Changes* out) {
  switch (o.kind) {
    case Kind::kObject:
      objects_[o.key] = {.on = o.on, .number = o.number, .stop = o.stop};
      return true;
    case Kind::kSensor: {
      const auto it = sensors_.find(o.key);
      if (it != sensors_.end() && it->second == o.on) return true;
      sensors_[o.key] = o.on;
      if (out) out->sensors.emplace_back(o.key, o.on);
      return true;
    }
    case Kind::kCopy:
    case Kind::kClear:
    case Kind::kRestore: {
      if (!Inside(o, w_, h_)) return false;
      if (shown_.empty()) {
        if (o.kind == Kind::kRestore) return true;
        shown_.assign(static_cast<size_t>(w_) * static_cast<size_t>(h_), kAsMade);
      }
      const int32_t dx = o.kind == Kind::kCopy ? o.to_x - o.x0 : 0, dy = o.kind == Kind::kCopy ? o.to_y - o.y0 : 0;
      for (int32_t y = o.y0; y < o.y1; ++y)
        for (int32_t x = o.x0; x < o.x1; ++x) {
          const uint32_t from = static_cast<uint32_t>(y) * static_cast<uint32_t>(w_) + static_cast<uint32_t>(x);
          const uint32_t at = static_cast<uint32_t>(y + dy) * static_cast<uint32_t>(w_) + static_cast<uint32_t>(x + dx);
          Set(at, o.kind == Kind::kCopy ? from + 1 : o.kind == Kind::kClear ? kAir : kAsMade, out);
        }
      return true;
    }
    case Kind::kReport: break;
  }
  return false;
}

std::vector<Order> Table::Snapshot() const {
  std::vector<Order> out;
  for (const auto& [k, on] : sensors_) {
    Order o;
    o.kind = Kind::kSensor, o.key = k, o.on = on;
    out.push_back(std::move(o));
  }
  // the blocks as runs in a row: air, or cells that follow each other in one row of the level as made
  const uint32_t w = static_cast<uint32_t>(w_);
  for (uint32_t i = 0; i < shown_.size();) {
    const uint32_t v = shown_[i];
    uint32_t n = 1;
    if (v == kAsMade) {
      ++i;
      continue;
    }
    const uint32_t x = i % w, y = i / w, sx = v == kAir ? 0 : (v - 1) % w;
    while (x + n < w && (v == kAir ? shown_[i + n] == kAir : sx + n < w && shown_[i + n] == v + n)) ++n;
    Order o;
    if (v == kAir) {
      o.kind = Kind::kClear;
      o.x0 = static_cast<int32_t>(x), o.y0 = static_cast<int32_t>(y);
    } else {
      o.kind = Kind::kCopy;
      o.x0 = static_cast<int32_t>(sx), o.y0 = static_cast<int32_t>((v - 1) / w);
      o.to_x = static_cast<int32_t>(x), o.to_y = static_cast<int32_t>(y);
    }
    o.x1 = o.x0 + static_cast<int32_t>(n), o.y1 = o.y0 + 1;
    // (the same run in the row above: one area)
    if (!out.empty()) {
      Order& up = out.back();
      if (up.kind == o.kind && up.x0 == o.x0 && up.x1 == o.x1 && up.y1 == o.y0 &&
          (o.kind == Kind::kClear || (up.to_x == o.to_x && up.to_y + (up.y1 - up.y0) == o.to_y))) {
        up.y1 = o.y1;
        i += n;
        continue;
      }
    }
    out.push_back(std::move(o));
    i += n;
  }
  return out;
}

void Table::Replace(const std::vector<Order>& whole, Changes* out) {
  Table next;
  next.Reset(w_, h_);
  for (const Order& o : whole) next.Apply(o, nullptr);
  if (out) {
    if (!shown_.empty() || !next.shown_.empty())
      for (uint32_t i = 0, n = static_cast<uint32_t>(w_) * static_cast<uint32_t>(h_); i < n; ++i)
        if (shown(i) != next.shown(i)) out->cells.push_back(i);
    for (const auto& [k, on] : next.sensors_)
      if (const auto it = sensors_.find(k); it == sensors_.end() || it->second != on) out->sensors.emplace_back(k, on);
  }
  *this = std::move(next);
}

// ---- one object, one frame
Act Step(Class c, const Want& w, const See& s, Progress* p) {
  if (p->done == w.number) return Act::kNone;
  auto done = [&](Act a) {
    p->done = w.number;
    return a;
  };
  auto send = [&](Act a) {   // (again each frame until it shows: a second one before the first is read changes nothing)
    p->sent = w.number;
    return a;
  };
  if (s.dead) return done(Act::kNone);
  const Act say = w.on ? Act::kOn : Act::kOff;
  switch (c) {
    case Class::kBossDoor:   // (they keep what is wanted themselves)
    case Class::kPillar: return done(say);
    case Class::kEraseWall: return s.state ? done(Act::kNone) : send(Act::kTrigger);
    case Class::kCeiling:    // (an order is one fall: it waits for the one before to end, and is done when its own begins)
      if (s.idle) return send(Act::kOn);
      return p->sent == w.number ? done(Act::kNone) : Act::kNone;
    case Class::kShutter:
    case Class::kLight:
    case Class::kLever:
      if (!s.idle) return Act::kNone;
      if (s.state != w.on) return send(say);
      return done(c == Class::kLever && w.skipped && p->sent != w.number ? Act::kAgain : Act::kNone);
    case Class::kLift:
      if (w.on) return s.state ? done(say) : send(say);   // (told again while it runs: a stop on its way is off)
      // to stop: every PC's ends at the same place. One that stands somewhere, or can't come to the point, is put there
      if (w.stop.stands) return done(Act::kPlace);
      if (p->sent != w.number) return s.state && s.point >= 0 ? send(Act::kStopAt) : done(w.stop.point < 0 ? say : Act::kPlace);
      return s.state ? Act::kStopAt : done(Act::kNone);
    default: return done(Act::kNone);
  }
}

bool Flipped(Class c, const Want* w, const See& s, const Progress& p) {
  if (OnlyOn(c)) return true;
  if (c == Class::kPillar) return !(w && w->on);   // (what on means is its own setting: the last order counts, the first is on)
  return !(w && p.done != w->number ? w->on : s.Goes());
}

// ---- the stage's objects together
namespace {

bool Rest(const std::vector<Part>& all, size_t i, std::vector<char>* seen) {   // (levers may work each other in a circle)
  if ((*seen)[i]) return true;
  (*seen)[i] = 1;
  const Part& p = all[i];
  if (p.see.dead) return true;
  if (p.cls == Class::kShutter || p.cls == Class::kLight || p.cls == Class::kLever)
    if (!p.see.idle || p.see.turns) return false;
  for (const size_t w : p.works)
    if (!Rest(all, w, seen)) return false;
  return true;
}

uint64_t Turn(const Part& p) { return p.cls == Class::kLever ? p.want->Turn() : p.want->number; }

bool WorksIt(const Part& lever, size_t i) { return std::find(lever.works.begin(), lever.works.end(), i) != lever.works.end(); }

// Everything object i works, or (up) everything that works it, through other levers too. Not i itself
std::vector<size_t> Linked(const std::vector<Part>& all, size_t i, bool up) {
  std::vector<size_t> out{i};
  std::vector<char> seen(all.size());
  seen[i] = 1;
  for (size_t at = 0; at < out.size(); ++at) {
    const auto add = [&](size_t k) {
      if (!seen[k]) seen[k] = 1, out.push_back(k);
    };
    if (!up)
      for (const size_t k : all[out[at]].works) add(k);
    else
      for (size_t k = 0; k < all.size(); ++k)
        if (WorksIt(all[k], out[at])) add(k);
  }
  out.erase(out.begin());
  return out;
}

// How object i ends, and the last time it tells what it works (0: a pull under way, before every open order)
struct End {
  bool on = false, tells = false;
  bool twice = false;   // it tells one thing, then the other
  uint64_t at = 0;
};
End EndOf(const std::vector<Part>& all, size_t i, std::vector<char>* on_way) {   // (levers may work each other in a circle)
  const Part& p = all[i];
  End e{p.see.state};
  if (p.see.dead) return e;
  struct Event {
    uint64_t at;
    bool on, always;
  };
  std::vector<Event> events{{0, p.see.Goes(), false}};
  if (p.Open()) events.push_back({Turn(p), p.want->on, p.cls == Class::kLever && p.want->skipped && p.progress.sent != p.want->number});
  (*on_way)[i] = 1;
  for (size_t l = 0; l < all.size(); ++l) {
    if ((*on_way)[l] || !WorksIt(all[l], i)) continue;
    if (const End up = EndOf(all, l, on_way); up.tells) events.push_back({up.at, up.on, up.twice});
  }
  (*on_way)[i] = 0;
  std::stable_sort(events.begin(), events.end(), [](const Event& a, const Event& b) { return a.at < b.at; });
  for (const Event& v : events) {
    if (v.on != e.on || v.always) e.twice = e.tells || v.always, e.tells = true, e.at = v.at;
    e.on = v.on;
  }
  return e;
}

}  // namespace

void Follow(const std::vector<Part>& all, size_t i, Want* now) {
  const Part& p = all[i];
  now->turn = now->number;
  now->skipped = false;
  if (p.cls != Class::kLever || !p.Open()) return;
  std::vector<char> none(all.size());
  if (EndOf(all, i, &none).on != now->on) {   // (this one turns it)
    now->skipped = true;
    return;
  }
  if (p.want->on != now->on) return;          // (another lever has turned it to that by then)
  now->skipped = p.want->skipped && p.progress.sent != p.want->number;
  if (p.want->number >> 32 != now->number >> 32) return;   // (a new host's numbers don't compare with the old one's)
  for (size_t k = 0; k < all.size(); ++k) {                // (another lever turns it between the two: it is turned again)
    if (k == i || !WorksIt(all[k], i)) continue;
    std::vector<char> on_way(all.size());
    on_way[i] = 1;
    if (const End up = EndOf(all, k, &on_way); up.tells && up.at > p.want->Turn()) return;
  }
  now->turn = p.want->Turn();
}

bool WorkRests(const std::vector<Part>& all, size_t lever) {
  std::vector<char> seen(all.size());
  seen[lever] = 1;
  for (const size_t w : all[lever].works)
    if (!Rest(all, w, &seen)) return false;
  return true;
}

bool May(const std::vector<Part>& all, size_t i) {
  const Part& p = all[i];
  if (!p.Open() || p.see.dead) return true;   // (a dead one: Step says it is done)
  const auto older = [&](size_t k) { return all[k].Open() && !all[k].see.dead && Turn(all[k]) < Turn(p); };
  const auto blocks = [&](const std::vector<size_t>& levers) {
    for (const size_t k : levers)
      if (k != i && (older(k) || (!all[k].see.dead && (!all[k].see.idle || all[k].see.turns)))) return true;
    return false;
  };
  if (blocks(Linked(all, i, true))) return false;
  for (const size_t k : Linked(all, i, false))   // (and the other levers that work it: the last one told counts)
    if (older(k) || blocks(Linked(all, k, true))) return false;
  return WorkRests(all, i);
}

std::vector<size_t> Again(const std::vector<Part>& all, size_t i) {
  std::vector<size_t> out{i};
  for (size_t at = 0; at < out.size(); ++at)
    for (const size_t k : all[out[at]].works)
      if (all[k].cls == Class::kLever && !all[k].see.dead && all[k].see.state == all[i].see.state && std::find(out.begin(), out.end(), k) == out.end())
        out.push_back(k);
  return out;
}

bool Ends(const std::vector<Part>& all, size_t i) {
  std::vector<char> on_way(all.size());
  return EndOf(all, i, &on_way).on;
}

}  // namespace hod::stageorder
