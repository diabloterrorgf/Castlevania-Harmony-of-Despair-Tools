// openhod: what a level's script changes in its stage, the game side (stageorder.h; HoD Tools
// docs/research/OPENHOD_SCRIPT_STAGE_CHANGES.md).
//
// Everything happens at one point: the stage task's update entry (hook stage_update, order 21: after the run-time spawns'
// drain), while the stage plays. There
//   - the host takes what its scripts asked for, makes orders of it (a flip becomes on or off, a lift's stop gets its point),
//     applies them to its table and sends them; a guest applies the host's in their order;
//   - every PC works towards its table: one message or call of the game for each object that can take it now (Step);
//   - the host looks at the levers, plates, zones and enemy switches and tells of a change; a guest tells the host of its plates.
// The objects are recorded where the game makes every gimmick.
#include "stageorder_game.h"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstring>
#include <deque>
#include <format>
#include <mutex>
#include <optional>
#include <set>
#include <utility>

#include <rex/logging/log_category.h>
#include <rex/ppc/call.h>
#include <rex/ppc/context.h>
#include <rex/ppc/recompiled_code.h>

#include "harmonyrecomp_funcs.h"

#include "../../online/game/chsync_game.h"
#include "../../online/game/game.h"
#include "../../online/game/room.h"
#include "../../online/game/side.h"
#include "../../online/game/vnet.h"
#include "../bus.h"
#include "../collision.h"
#include "../levelevents/gimmick_msg.h"
#include "../levelrules/lr_mem.h"
#include "../spawn/spawn.h"
#include "../spawn/spawn_game.h"
#include "../tilemap_game.h"
#include "../wideplace/wideplace.h"
#include "lift.h"
#include "look.h"

namespace hod::stageorder {

using namespace ::hod::levelrules::mem;

namespace {

void Log(const std::string& line) { REXLOG_INFO("openhod: stage orders: {}", line); }

constexpr size_t kName = 24;                       // (a placement's name: bossroom.cpp)
constexpr uint64_t kNewHostMs = 30000;             // a message of a PC that isn't the host here (yet) waits so long (spawn.h)
constexpr size_t kHeldBytes = size_t{64} << 20;    // what a guest keeps while its stage loads
constexpr int kPlateFrames = 120;                  // a new host waits so long for the others' plates before it says one is up
constexpr int kLeverFrames = 120;                  // a lever that rests so long the other way than the host's follows it

struct Object {
  Key key;
  Class cls = Class::kNone;
  uint32_t obj = 0, handle = 0;
  Progress progress;
  int apart = 0;          // a lever: frames it has rested otherwise than the host's
  int told = 0;           // a lever: frames until what it works has heard it again (kAgain)
};
struct Held {
  uint32_t from = 0;
  Message m;
  size_t bytes = 0;
  uint64_t since = 0;
};

struct Game {
  bus::Owner* owner = nullptr;
  void (*sink)(const Key&, bool) = nullptr;
  std::mutex mu;                       // everything below but `held`
  std::vector<Object> objects;         // this stage run's, as made
  std::set<Key> named;
  std::deque<std::pair<Key, Ask>> asks;       // (in the order they were asked, with the blocks' below)
  std::deque<Order> blocks;
  std::deque<bool> which;                     // true: the next is from `blocks`
  Table table;
  bool playing = false;                // the first playing frame has come
  bool was_host = false;
  int new_host = 0;                    // frames left of kPlateFrames
  uint32_t host = 0;                   // the room's host as last seen
  uint32_t count = 0;                  // the orders this PC gave a number
  std::map<Key, bool> plates;          // a guest: what it told the host
  std::map<Key, std::set<uint32_t>> down;     // the host: who sees a plate down
  std::vector<Order> parts;            // a new host's table, its parts so far
  std::vector<uint16_t> as_made;       // the block grid before the first change
  std::mutex held_mu;
  std::deque<Held> held;
  size_t held_bytes = 0;
  bool held_lost = false;
  std::atomic<uint32_t> logged{0};
};
Game& G() {
  static Game* g = new Game();   // never destroyed: a game worker or the pump may still call in at exit
  return *g;
}

uint64_t NowMs() {
  return static_cast<uint64_t>(std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now().time_since_epoch()).count());
}

// ---- the objects (OPENHOD_SCRIPT_STAGE_CHANGES.md section 1: where each class keeps its state)
Object* Find(const Key& k) {   // (several at one place: one message goes to each, Each)
  for (Object& o : G().objects)
    if (o.key == k) return &o;
  return nullptr;
}

See Look(uint8_t* b, const Object& o) {
  See s;
  if (EntityOf(b, o.handle) != o.obj) {   // (gone: an erase wall has done its work, anything else can't change any more)
    s.dead = true;
    s.state = o.cls == Class::kEraseWall;
    return s;
  }
  return LookAt(b, o.cls, o.key.gimmick, o.obj);
}

// All of the stage's objects with what the levers work, in the order of G().objects
std::vector<Part> Parts(uint8_t* b) {
  Game& g = G();
  std::map<uint32_t, size_t> at;
  std::vector<Part> all(g.objects.size());
  for (size_t i = 0; i < all.size(); ++i) {
    const Object& o = g.objects[i];
    all[i].cls = o.cls, all[i].see = Look(b, o), all[i].want = g.table.object(o.key), all[i].progress = o.progress;
    if (o.told) all[i].see.idle = false;
    if (EntityOf(b, o.handle) == o.obj) at[o.handle] = i;
  }
  for (size_t i = 0; i < all.size(); ++i)
    if (all[i].cls == Class::kLever && EntityOf(b, g.objects[i].handle) == g.objects[i].obj)
      EachWorked(b, g.objects[i].obj, [&](uint32_t handle) {
        if (const auto it = at.find(handle); it != at.end()) all[i].works.push_back(it->second);
      });
  return all;
}

// ---- the game's calls (each puts every register back)
struct Frame {
  PPCContext& ctx;
  const PPCContext saved;
  explicit Frame(PPCContext& c) : ctx(c), saved(c) {}
  ~Frame() { ctx = saved; }
};

// the game's own 521 / 522 to a gimmick (levelevents/gimmick_msg.h), from nobody
void Post(PPCContext& ctx, uint8_t* b, uint32_t handle, bool onoff, bool on) {
  namespace gm = ::hod::gimmickmsg;
  const uint32_t heap = L32(b, gm::kHeapHolder + gm::kHeapAt);
  if (!Ptr(heap)) return;
  Frame f(ctx);
  ctx.r3.u64 = heap;
  ctx.r4.u64 = onoff ? gm::kSizeOnOff : gm::kSizeTrigger;
  ctx.r5.u64 = 0;
  sub_825FC4B0(ctx, b);
  const uint32_t msg = ctx.r3.u32;
  if (!Ptr(msg)) return;
  gm::Fill([&](uint32_t off, uint32_t v) { return S32(b, msg + off, v), true; },
           [&](uint32_t off, uint8_t v) { return S8(b, msg + off, v), true; }, handle, onoff, on);
  ctx.r3.u64 = msg;
  sub_825BECC0(ctx, b);
}

// a lever's target, as another PC's pull sets it (sub_823A8250: the event's +4 2 on / 3 off, +16 who): nothing is relayed
void SetLever(PPCContext& ctx, uint8_t* b, const Object& o, bool on) {
  Frame f(ctx);
  const uint32_t sp = (ctx.r1.u32 - 0x200) & ~15u, ev = sp + 0x80;
  S32(b, sp, ctx.r1.u32);
  for (uint32_t i = 0; i < 0x40; i += 4) S32(b, ev + i, 0);
  S32(b, ev + 4, on ? 2 : 3);
  S32(b, ev + 16, o.handle);
  ctx.r1.u64 = sp;
  ctx.lr = rex::ppc::kHostReturnAddress;
  ctx.r3.u64 = o.obj;
  ctx.r4.u64 = ev;
  sub_823A8250(ctx, b);
}

// what a lever works hears its state once more, as at the end of a pull (sub_823A82D0)
void TellWorked(PPCContext& ctx, uint8_t* b, const Object& o) {
  Frame f(ctx);
  ctx.r1.u64 = (ctx.r1.u32 - 0x200) & ~15u;
  S32(b, ctx.r1.u32, f.saved.r1.u32);
  ctx.lr = rex::ppc::kHostReturnAddress;
  ctx.r3.u64 = o.obj;
  sub_823A82D0(ctx, b);
}

// the points of a lift's path: how many, and where one is (moveFloor: +316 .. +320, two halfwords each)
int32_t Points(uint8_t* b, uint32_t obj) {
  const uint32_t lo = L32(b, obj + 316), hi = L32(b, obj + 320);
  return Ptr(lo) && hi > lo ? static_cast<int32_t>((hi - lo) / 4) : 0;
}

// a lift stands where the order says, and its collision with it (sub_8239CB00)
void Place(PPCContext& ctx, uint8_t* b, const Object& o, const Stop& s) {
  const uint32_t a = o.obj;
  const int32_t n = Points(b, a);
  Lifts().Take(a, -1, nullptr);
  S8(b, a + 264, 0);
  if (!n || (s.stands ? s.last < 0 || s.last >= n || s.point >= n : s.point < 0 || s.point >= n)) return;
  S8(b, a + 265, s.back ? 1 : 0);
  Frame f(ctx);
  ctx.r1.u64 = (ctx.r1.u32 - 0x200) & ~15u;
  S32(b, ctx.r1.u32, f.saved.r1.u32);
  ctx.lr = rex::ppc::kHostReturnAddress;
  if (s.stands) {
    S32(b, a + 244, s.x), S32(b, a + 248, s.y);
    S32(b, a + 304, static_cast<uint32_t>(s.last)), S32(b, a + 308, static_cast<uint32_t>(s.point));
  } else {
    const uint32_t at = L32(b, a + 316) + static_cast<uint32_t>(s.point) * 4;
    const float xy[2] = {static_cast<float>(::hod::wideplace::Point(L16(b, at))), static_cast<float>(::hod::wideplace::Point(L16(b, at + 2)))};
    for (uint32_t i = 0; i < 2; ++i) {
      uint32_t v;
      std::memcpy(&v, &xy[i], 4);
      S32(b, a + 244 + 4 * i, v);
    }
    S32(b, a + 304, static_cast<uint32_t>(s.point));
    ctx.r3.u64 = a;
    sub_8239CA60(ctx, b);   // (the next point, for later)
  }
  ctx.r3.u64 = a;
  sub_8239CB00(ctx, b);
}

// ---- the blocks: the stage's cell grid ([kStageMgr]: +0x10 the header, +0x14 the cells: room << 8 | code). The game reads its byte layer
// first (+0x18: boss doors and breakable walls write there); this never touches that one
void WriteBlocks(uint8_t* b, const std::vector<uint32_t>& cells) {
  Game& g = G();
  if (cells.empty()) return;
  const uint32_t s = L32(b, kStageMgr), h = Ptr(s) ? L32(b, s + 16) : 0, grid = Ptr(s) ? L32(b, s + 20) : 0;
  const uint32_t w = static_cast<uint32_t>(g.table.width()), n = w * static_cast<uint32_t>(g.table.height());
  if (!Ptr(h) || !Ptr(grid) || L16(b, h + 4) != w || L16(b, h + 6) != static_cast<uint32_t>(g.table.height())) return;
  if (g.as_made.empty()) {
    g.as_made.resize(n);
    for (uint32_t i = 0; i < n; ++i) g.as_made[i] = L16(b, grid + 2 * i);
  }
  std::vector<std::pair<uint32_t, uint32_t>> show;
  show.reserve(cells.size());
  for (const uint32_t c : cells) {
    const uint32_t v = g.table.shown(c), from = v == kAsMade ? c : v == kAir ? kAir : v - 1;
    const uint16_t code = from == kAir ? 0 : g.as_made[from] & 0xFF;
    ::hod::collision::ShowCell(c, from == kAir ? ::hod::collision::kNoCell : from, w, g.as_made);   // (the shape first: the code says there is one)
    *reinterpret_cast<volatile uint16_t*>(::hod::GuestAt(b, grid + 2 * c)) =
        __builtin_bswap16(static_cast<uint16_t>((g.as_made[c] & 0xFF00) | code));
    show.emplace_back(c, from);
  }
  ::hod::tilemap::ShowCells(show);
}

// ---- orders
void SendTo(uint32_t to, const Message& m) {   // (to 0: every member)
  const auto parts = Encode(m);
  const uint32_t self = ::online::vnet::SelfAddress();
  for (const auto& mem : ::online::vnet::Members()) {
    if (!mem.online || !mem.vaddr || mem.vaddr == self || (to && mem.vaddr != to)) continue;
    for (const auto& p : parts)
      if (!::online::side::SendKind(kSideKind, mem.vaddr, p.data(), p.size(), ::online::side::Lane::kReliable) && G().logged++ < 32)
        Log(std::format("an order did not reach {:08X}", mem.vaddr));
  }
}

Stop StopOf(uint8_t* b, const Object& o, const Want* open) {
  Stop s;
  const uint32_t a = o.obj;
  s.stands = !L8(b, a + 264);
  if (open && !open->on && o.progress.done != open->number && !s.stands) return open->stop;   // (it is on its way to one already)
  s.back = L8(b, a + 265) != 0;
  s.last = static_cast<int32_t>(L32(b, a + 304));
  s.point = static_cast<int32_t>(L32(b, a + 308));
  if (s.stands) s.x = L32(b, a + 244), s.y = L32(b, a + 248);
  return s;
}

const Want* WantOf(const Key& k) {
  const auto it = G().table.objects().find(k);
  return it == G().table.objects().end() ? nullptr : &it->second;
}

Order ObjectOrder(uint8_t* b, const Object& o, bool on) {
  Order r;
  r.kind = Kind::kObject, r.key = o.key, r.on = on;
  r.number = Number(::online::game::ApiInGroup() ? ::online::vnet::SelfAddress() : 0, ++G().count);
  if (o.cls == Class::kLift && !on) r.stop = StopOf(b, o, WantOf(o.key));
  return r;
}

// An order into this PC's table
bool Apply(uint8_t* b, const Order& o, Changes* c) {
  Table& t = G().table;
  if (o.kind != Kind::kObject) return t.Apply(o, c);
  const Object* at = Find(o.key);
  const Want* w = t.object(o.key);
  Want now{.on = o.on, .number = o.number, .stop = o.stop};
  if (at && w && at->cls == Class::kLever && at->progress.done != w->number)
    Follow(Parts(b), static_cast<size_t>(at - G().objects.data()), &now);
  if (!t.Apply(o, c)) return false;
  *t.object(o.key) = now;
  return true;
}
// A new host's table for this PC's
void Replace(uint8_t* b, const std::vector<Order>& whole, Changes* c) {
  Game& g = G();
  const std::map<Key, Want> before = g.table.objects();   // (the parts point into it)
  std::vector<Part> all = Parts(b);
  g.table.Replace(whole, c);
  for (size_t i = 0; i < all.size(); ++i) {
    const auto it = before.find(g.objects[i].key);
    all[i].want = it == before.end() ? nullptr : &it->second;
  }
  for (size_t i = 0; i < all.size(); ++i)
    if (Want* now = g.table.object(g.objects[i].key); now && all[i].want && Find(g.objects[i].key) == &g.objects[i]) Follow(all, i, now);
}

// This PC is the room's host from now on: its whole table for the others. Every named object, and each door and light that a named lever
// works, with what it is here or ends as. The levers first: what they work is done after them
std::vector<Order> Whole(uint8_t* b) {
  Game& g = G();
  std::vector<Order> out = g.table.Snapshot();
  std::set<Key> once;
  const std::vector<Part> all = Parts(b);
  std::vector<size_t> tell;
  std::vector<char> worked(all.size());
  for (size_t i = 0; i < all.size(); ++i)
    if (all[i].cls == Class::kLever && g.named.count(g.objects[i].key)) {
      tell.push_back(i);
      for (const size_t k : all[i].works) worked[k] = all[k].cls == Class::kShutter || all[k].cls == Class::kLight;
    }
  for (size_t i = 0; i < all.size(); ++i)
    if (all[i].cls != Class::kLever && (worked[i] || g.named.count(g.objects[i].key))) tell.push_back(i);
  for (const size_t i : tell) {
    const Object& o = g.objects[i];
    if (!Works(o.cls) || !once.insert(o.key).second) continue;
    const Want* w = all[i].want;
    const See& s = all[i].see;
    if (o.cls == Class::kCeiling || o.cls == Class::kPillar) {   // (they don't tell what they are: the order itself, if there was one)
      if (!w) continue;
      Order r;
      r.kind = Kind::kObject, r.key = o.key, r.on = w->on, r.number = w->number;
      out.push_back(r);
      continue;
    }
    const bool on = Ends(all, i);
    if (o.cls == Class::kEraseWall && !on) continue;
    if (s.dead && o.cls != Class::kEraseWall && o.cls != Class::kLever) continue;
    out.push_back(ObjectOrder(b, o, on));
  }
  return out;
}

struct Now {
  bool online = false, host = false;
  uint32_t host_addr = 0, run = 0;
  int32_t chapter = -1;
};

void ApplyOrders(uint8_t* b, const std::vector<Order>& orders, Changes* c) {
  for (const Order& o : orders)
    if (!Apply(b, o, c) && G().logged++ < 32) Log("an order outside this level: left out");
}

// The host: what its scripts asked for since the last frame
void TakeAsks(uint8_t* b, std::vector<Order>* out, Changes* c) {
  Game& g = G();
  for (; !g.which.empty(); g.which.pop_front()) {
    if (g.which.front()) {
      Order o = std::move(g.blocks.front());
      g.blocks.pop_front();
      const Why w = !::hod::tilemap::Changeable() ? Why::kOnePicture : g.table.Apply(o, c) ? Why::kOk : Why::kOutside;
      if (w == Why::kOk) out->push_back(std::move(o));
      else if (g.logged++ < 32) Log(std::format("blocks left out: {}", WhyText(w)));   // (asked before the stage was there)
      continue;
    }
    const auto [key, ask] = g.asks.front();
    g.asks.pop_front();
    Object* o = Find(key);
    if (!o) continue;
    const bool on = ask == Ask::kFlip ? Flipped(o->cls, WantOf(key), Look(b, *o), o->progress) : ask == Ask::kOn;
    out->push_back(ObjectOrder(b, *o, on));
    Apply(b, out->back(), c);
  }
}

// The host: the levers, plates, zones and enemy switches against the table. first: nobody hears of how the level begins
void LookAtSensors(uint8_t* b, bool first, std::vector<Order>* out, Changes* c) {
  Game& g = G();
  for (const Object& o : g.objects) {
    if (!Senses(o.cls) || !g.named.count(o.key) || Find(o.key) != &o) continue;   // (two at one place: the first says it)
    See s = Look(b, o);
    const auto it = g.table.sensors().find(o.key);
    if (s.dead && o.cls != Class::kLever) continue;
    if (const auto d = g.down.find(o.key); d != g.down.end() && !d->second.empty()) s.state = true;
    if (o.cls == Class::kPlate && !s.state && g.new_host) continue;
    if (it != g.table.sensors().end() ? it->second == s.state : !s.state) continue;   // (none in the table: off)
    Order r;
    r.kind = Kind::kSensor, r.key = o.key, r.on = s.state;
    g.table.Apply(r, first ? nullptr : c);
    out->push_back(r);
  }
}

// A guest: its plates and gone walls for the host. all: a new host, everything again
void Report(uint8_t* b, const Now& now, bool all) {
  Game& g = G();
  if (all) g.plates.clear();
  Message m;
  for (const Object& o : g.objects) {
    if ((o.cls != Class::kPlate && o.cls != Class::kEraseWall) || !g.named.count(o.key)) continue;
    const See s = Look(b, o);
    bool& told = g.plates[o.key];
    if (told == s.state || (o.cls == Class::kEraseWall && !all)) continue;   // (a wall: only a new host may not know)
    told = s.state;
    Order r;
    r.kind = Kind::kReport, r.key = o.key, r.on = s.state;
    m.orders.push_back(r);
  }
  if (m.orders.empty()) return;
  m.chapter = now.chapter, m.run = now.run;
  SendTo(now.host_addr, m);
}

// Everything that has come, in order. as_host: this PC is the host (it takes reports; `old`: the host before it, whose last orders count)
void TakeHeld(uint8_t* b, const Now& now, uint32_t old, std::vector<Order>* out, Changes* c) {
  Game& g = G();
  std::deque<Held> held;
  bool lost = false;
  {
    std::lock_guard<std::mutex> lock(g.held_mu);
    held.swap(g.held);
    g.held_bytes = 0;
    std::swap(lost, g.held_lost);
  }
  if (lost) Log("orders lost, no room to hold more: this PC's stage may differ from the host's");
  std::deque<Held> waiting;
  const uint64_t ms = NowMs();
  for (Held& h : held) {
    uint32_t ours = 0;
    const bool mapped = h.m.chapter >= 0 && ::online::game::chsync::PeerToLocal(h.from, static_cast<uint32_t>(h.m.chapter), &ours) ==
                                                ::online::game::chsync::PeerChapter::kMapped;
    if ((mapped ? static_cast<int32_t>(ours) : h.m.chapter) != now.chapter || (h.m.run && now.run && h.m.run != now.run)) continue;   // (another stage run's)
    const bool reports = !h.m.orders.empty() && h.m.orders.front().kind == Kind::kReport;
    if (reports) {
      if (!now.host) {   // (sent to who becomes the host here: it may not know it yet)
        if (!h.since) h.since = ms ? ms : 1;
        if (ms - h.since < kNewHostMs) waiting.push_back(std::move(h));
        continue;
      }
      for (const Order& r : h.m.orders) {
        if (r.kind != Kind::kReport) continue;
        if (ClassOf(r.key.gimmick) == Class::kPlate) {
          if (r.on) g.down[r.key].insert(h.from);
          else g.down[r.key].erase(h.from);
        } else if (const Object* o = Find(r.key); o && !Look(b, *o).state) {
          out->push_back(ObjectOrder(b, *o, true));
          Apply(b, out->back(), c);
        }
      }
      continue;
    }
    if (h.from != now.host_addr && !(now.host && h.from == old)) {
      if (now.host) continue;
      if (!h.since) h.since = ms ? ms : 1;
      if (ms - h.since < kNewHostMs) waiting.push_back(std::move(h));
      continue;
    }
    if (h.m.whole) {
      g.parts.insert(g.parts.end(), std::make_move_iterator(h.m.orders.begin()), std::make_move_iterator(h.m.orders.end()));
      if (!h.m.more) {
        Replace(b, g.parts, c);
        g.parts.clear();
      }
      continue;
    }
    ApplyOrders(b, h.m.orders, c);
  }
  if (waiting.empty()) return;
  std::lock_guard<std::mutex> lock(g.held_mu);
  for (const Held& h : waiting) g.held_bytes += h.bytes;
  g.held.insert(g.held.begin(), std::make_move_iterator(waiting.begin()), std::make_move_iterator(waiting.end()));
}

// Every object towards what is wanted of it
void Work(PPCContext& ctx, uint8_t* b, const Now& now) {
  Game& g = G();
  bool open = false;
  for (const Object& o : g.objects) {
    const Want* w = WantOf(o.key);
    open = open || (w && o.progress.done != w->number) || (o.cls == Class::kLever && now.online && !now.host && g.named.count(o.key));
  }
  if (!open) return;
  std::vector<Part> all = Parts(b);
  for (size_t i = 0; i < all.size(); ++i) {
    Object& o = g.objects[i];
    if (o.told) --o.told;
    const Want* w = all[i].want;
    See& s = all[i].see;
    if (w && o.progress.done != w->number) {
      o.apart = 0;
      if (!May(all, i)) continue;
      const Act a = Step(o.cls, *w, s, &o.progress);
      all[i].progress = o.progress;
      if (a == Act::kNone) {
        if (o.cls == Class::kLift && o.progress.done == w->number) Lifts().Take(o.obj, -1, nullptr);   // (something else stopped it)
        continue;
      }
      if (EntityOf(b, o.handle) != o.obj) continue;
      if (o.cls == Class::kLift && a != Act::kStopAt) Lifts().Take(o.obj, -1, nullptr);
      if (a == Act::kStopAt) Lifts().Set(o.obj, {w->stop.point, w->stop.back});
      else if (a == Act::kPlace) Place(ctx, b, o, w->stop);
      else if (a == Act::kAgain) {
        for (const size_t k : Again(all, i)) TellWorked(ctx, b, g.objects[k]), g.objects[k].told = 2, all[k].see.idle = false;
      }
      else if (o.cls == Class::kLever) SetLever(ctx, b, o, a == Act::kOn);
      else Post(ctx, b, o.handle, a != Act::kTrigger, a == Act::kOn);
      if (o.cls == Class::kLever) s.idle = false;   // (what it works waits for it from now on)
      continue;
    }
    if (o.cls != Class::kLever || !now.online || now.host) continue;
    if (!g.named.count(o.key)) continue;
    const auto it = g.table.sensors().find(o.key);
    const bool hosts = it != g.table.sensors().end() && it->second;   // (none: off, as the level began)
    if (s.dead || !s.idle || s.state == hosts || !WorkRests(all, i)) o.apart = 0;
    else if (++o.apart >= kLeverFrames) o.apart = 0, SetLever(ctx, b, o, hosts);
  }
}

bus::Result OnStageEnter(bus::HookCall&, void*) {
  Game& g = G();
  std::lock_guard<std::mutex> lock(g.mu);
  g.objects.clear(), g.named.clear(), g.asks.clear(), g.blocks.clear(), g.which.clear();
  g.plates.clear(), g.down.clear(), g.parts.clear();
  g.as_made.clear(), g.as_made.shrink_to_fit();
  g.table.Reset(0, 0);
  g.playing = g.was_host = false;
  g.new_host = 0;
  g.host = 0;
  g.logged = 0;
  Lifts().Clear();
  return bus::Result::kContinue;   // (what is held stays: the host's first orders of the next stage may be here already; TakeHeld drops others)
}

bus::Result OnStageUpdate(bus::HookCall& call, void*) {
  Game& g = G();
  const rex::ppc::BoundThread bound = rex::ppc::GetBoundThread();
  if (!bound.ctx || !bound.base || !::hod::spawn::StagePlays(call.reg(0).u32)) return bus::Result::kContinue;
  uint8_t* b = bound.base;
  Changes c;
  std::unique_lock<std::mutex> lock(g.mu);
  const ::hod::spawn::Facts f = ::hod::spawn::GetFacts();   // (this frame's: the spawns' drain read them just now)
  Now now;
  now.online = f.online;
  now.host = !f.online || f.host;
  now.host_addr = f.online ? ::online::game::RoomHost() : 0;
  now.chapter = f.chapter;
  now.run = ::hod::spawn::StageRun();
  const bool first = !g.playing;
  if (first) {
    g.playing = true;
    g.was_host = now.host;
    g.host = now.host_addr;
    if (now.online && now.host) {   // (the host left while this PC loaded: what it said still counts, and the others need this PC's table)
      std::lock_guard<std::mutex> held(g.held_mu);
      for (const Held& h : g.held)
        if (!h.m.orders.empty() && h.m.orders.front().kind != Kind::kReport && (!h.m.run || h.m.run == now.run)) g.was_host = false, g.host = h.from;
    }
    g.table.Reset(f.w_px / 16, f.h_px / 16);
  }
  std::vector<Order> orders;
  if (first && !now.host) {   // (how the level begins, as every PC sees it: nothing is told of it)
    LookAtSensors(b, true, &orders, &c);
    orders.clear();
  }
  const bool becomes = now.host && !g.was_host, other = !now.host && now.host_addr && now.host_addr != g.host;
  if (becomes || other) g.parts.clear();   // (of a host that left in the middle of its table)
  if (now.online) TakeHeld(b, now, g.host, &orders, &c);
  if (g.new_host) --g.new_host;
  if (becomes) {
    g.new_host = kPlateFrames;
    Message m;
    m.chapter = now.chapter, m.run = now.run, m.whole = true;
    LookAtSensors(b, false, &orders, &c);   // (it is the one to say it now)
    m.orders = Whole(b);
    SendTo(0, m);
    for (const Order& o : m.orders)         // (its own table names the same orders: they are what its objects are)
      if (o.kind == Kind::kObject) Apply(b, o, nullptr);
    orders.clear();
    Log(std::format("this PC is the host now: its table ({} orders) for the others", m.orders.size()));
  }
  if (now.host) {
    if (!g.down.empty())   // (a member that has left holds no plate down)
      for (auto& [k, who] : g.down)
        std::erase_if(who, [](uint32_t a) { return !::online::vnet::IsMember(a); });
    TakeAsks(b, &orders, &c);
    LookAtSensors(b, first, &orders, &c);
    if (now.online && !orders.empty()) {
      Message m;
      m.chapter = now.chapter, m.run = now.run;
      m.orders = std::move(orders);
      SendTo(0, m);
    }
  } else {
    g.asks.clear(), g.blocks.clear(), g.which.clear();   // (asked while this PC was the host)
    if (now.host_addr) Report(b, now, other);
  }
  g.was_host = now.host;
  if (now.host_addr || !now.online) g.host = now.host_addr;
  std::sort(c.cells.begin(), c.cells.end());
  c.cells.erase(std::unique(c.cells.begin(), c.cells.end()), c.cells.end());
  WriteBlocks(b, c.cells);
  Work(*bound.ctx, b, now);
  const std::set<Key> named = g.named;
  lock.unlock();
  if (g.sink)
    for (const auto& [k, on] : c.sensors)
      if (named.count(k)) g.sink(k, on);
  return bus::Result::kContinue;
}

// The pump thread: a member's message, kept in order for the drain
void OnMessage(uint32_t from, const uint8_t* data, size_t size) {
  Held h;
  h.from = from;
  if (!Decode(data, size, &h.m)) {
    if (G().logged++ < 32) Log(std::format("a bad message from {:08X} ({} bytes): dropped", from, size));
    return;
  }
  h.bytes = sizeof(Held) + h.m.orders.size() * sizeof(Order);
  std::lock_guard<std::mutex> lock(G().held_mu);
  if (G().held_bytes + h.bytes > kHeldBytes) {
    G().held_lost = true;
    return;
  }
  G().held_bytes += h.bytes;
  G().held.push_back(std::move(h));
}

Why MayAsk() {   // (what can be said at once; the drain looks again)
  const ::hod::spawn::Facts f = ::hod::spawn::GetFacts();
  if (!f.in_stage) return Why::kNoStage;
  if (!f.online) return Why::kOk;
  if (!f.host) return Why::kNotHost;
  return ::online::game::RoomHas(kCapability, kVersion) ? Why::kOk : Why::kNoPeerSupport;
}

}  // namespace

const char* WhyText(Why w) {
  switch (w) {
    case Why::kOk: return "ok";
    case Why::kNoStage: return "not in a stage";
    case Why::kNotHost: return "online: only the host does this";
    case Why::kNoPeerSupport: return "online: a member's OpenHoD can't do this";
    case Why::kNotHere: return "not in this stage";
    case Why::kNotWorked: return "a script can only read this one";
    case Why::kOnlyOn: return "this can't be taken back";
    case Why::kOutside: return "outside the level";
    case Why::kOnePicture: return "this level's picture is one piece (the Level Editor builds it in blocks for a level script that changes them)";
  }
  return "?";
}

void SetNamed(std::vector<Key> named) {
  std::lock_guard<std::mutex> lock(G().mu);
  G().named = std::set<Key>(std::make_move_iterator(named.begin()), std::make_move_iterator(named.end()));
}
void SetSink(void (*switched)(const Key&, bool)) { G().sink = switched; }

void GimmickMade(uint8_t* b, uint32_t obj, uint32_t name, int32_t x, int32_t y) {
  char nm[kName] = {};
  while (Ptr(name) && L8(b, name) == '+') ++name;   // (a linked gimmick's marks)
  for (size_t i = 0; Ptr(name) && i + 1 < kName; ++i)
    if (!(nm[i] = static_cast<char>(L8(b, name + static_cast<uint32_t>(i))))) break;
  const Class c = ClassOf(nm);
  if (c == Class::kNone) return;
  Object o;
  o.key = {nm, x, y};
  o.cls = c;
  o.obj = obj;
  o.handle = L32(b, obj + 4);
  std::lock_guard<std::mutex> lock(G().mu);
  G().objects.push_back(std::move(o));
}

Why Switch(const std::vector<Key>& keys, Ask ask) {
  if (const Why w = MayAsk(); w != Why::kOk) return w;
  Game& g = G();
  std::lock_guard<std::mutex> lock(g.mu);
  Why why = Why::kNotHere;
  size_t n = 0;
  // (in stage_start the stage's objects may not be made yet: asked all the same, the drain knows)
  for (const Key& k : keys) {
    const Class c = ClassOf(k.gimmick);
    if (!Works(c)) why = Why::kNotWorked;
    else if (OnlyOn(c) && ask == Ask::kOff) why = Why::kOnlyOn;
    else if (g.playing && !Find(k)) continue;
    else g.asks.emplace_back(k, ask), g.which.push_back(false), ++n;
  }
  return n ? Why::kOk : why;
}

std::optional<bool> Switched(const std::vector<Key>& keys) {
  const rex::ppc::BoundThread bound = rex::ppc::GetBoundThread();
  Game& g = G();
  std::lock_guard<std::mutex> lock(g.mu);
  for (const Key& k : keys) {
    const Class c = ClassOf(k.gimmick);
    if (Senses(c)) {
      if (const auto it = g.table.sensors().find(k); it != g.table.sensors().end()) return it->second;
      if (const Object* o = Find(k); o && bound.base) return Look(bound.base, *o).state;
    } else if (const Want* w = WantOf(k)) {
      return w->on;
    }
  }
  return std::nullopt;
}

Why Blocks(Kind kind, double x0, double y0, double x1, double y1, double to_x, double to_y) {
  if (const Why w = MayAsk(); w != Why::kOk) return w;
  for (const double v : {x0, y0, x1, y1, to_x, to_y})
    if (!std::isfinite(v) || std::fabs(v) > 1e6) return Why::kOutside;
  const ::hod::spawn::Facts f = ::hod::spawn::GetFacts();
  Order o;
  o.kind = kind;
  auto down = [](double v) { return static_cast<int32_t>(std::floor(v / 16.0)); };
  auto up = [](double v) { return static_cast<int32_t>(std::ceil(v / 16.0)); };
  o.x0 = down(std::min(x0, x1)), o.y0 = down(std::min(y0, y1));
  o.x1 = std::max(up(std::max(x0, x1)), o.x0 + 1), o.y1 = std::max(up(std::max(y0, y1)), o.y0 + 1);
  if (kind == Kind::kCopy) o.to_x = down(to_x), o.to_y = down(to_y);
  Game& g = G();
  std::lock_guard<std::mutex> lock(g.mu);
  if (g.playing) {   // (in stage_start the stage may not be loaded: the drain says it then)
    if (!::hod::tilemap::Changeable()) return Why::kOnePicture;
    if (!Inside(o, f.w_px / 16, f.h_px / 16)) return Why::kOutside;
  }
  g.blocks.push_back(o);
  g.which.push_back(true);
  return Why::kOk;
}

void Arm(bool title_update) {
  static std::once_flag once;
  if (!title_update) return;   // (the hooks and the addresses are title update 2's)
  std::call_once(once, [] {
    Game& g = G();
    g.owner = bus::RegisterOwner("stage orders");
    bus::Subscribe(HookId::StageEnter, g.owner, 21, &OnStageEnter);
    bus::Subscribe(HookId::StageLeave, g.owner, 21, &OnStageEnter);
    bus::Subscribe(HookId::StageUpdate, g.owner, 21, &OnStageUpdate);   // (after the run-time spawns' drain, 20)
    ::online::side::SetKindHandler(kSideKind, &OnMessage);
  });
}

}  // namespace hod::stageorder
