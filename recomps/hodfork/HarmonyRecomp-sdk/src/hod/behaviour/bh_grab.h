// bh_grab.h: enemies grabbed, held, ridden and thrown by a script, for Lua and WebAssembly (OpenHoD only;
// T-recomp-fork-enemy-grab step 3, HoD Tools docs/research/OPENHOD_ENEMY_GRAB.md §2.2, §2.4; feature "enemy-grab").
// Included by bh_host.cpp after bh_enemyinfo.h; bh_api.h declares and registers the functions under HOD_FORK_HOST.
//
//   Lua:  hod.grab(p, e [, {mode = "carry"|"ride", x, y, time, freeze, keep_on_hurt, grab_damage}]) -> true | false, why
//         hod.grab_offset(p, x, y) -> boolean
//         hod.throw(p [, {vx, vy, gravity, time, bounce, through, elements, throw_damage, land_damage, hit_damage,
//                   target_damage}]) -> boolean        land_damage: a number, or {floor =, wall =, ceiling =}
//         hod.release(p) -> boolean                    hod.held(p) -> enemy, "held" | "thrown" | nil
//   WASM: grab(p, e, mode 0 carry 1 ride, f64 x, y, time, grab_damage, i32 flags 1 freeze 2 keep_on_hurt) -> i32: 1, or
//         -Why (grab.h; -100: too many calls wait); grab_offset(p, f64 x, y); throw_held(p, GrabThrowBlock*, len);
//         release_held(p) -> i32 1 / 0; held(p, i32* state 0 / 1 held / 2 thrown) -> i32 the enemy or 0
//   The game's own breakable things (candles, lamps, urns, clocks ...: grab_game.h Thing; feature "grab-things") are taken the
//   same way, by an actor handle that only hod.things gives:
//         hod.things{x =, y =, hw =, hh =} -> array, nearest first, of {thing, kind = "candle", x, y (the middle of its
//                   bottom edge), w, h, grabbable, why}
//   WASM: things(f64 x, y, hw, hh, GrabThingBlock* dst, i32 max) -> i32 how many there are (at most max are written)
//   They can only be carried, break at the grab's end whatever ended it, and none of the damages to the grabbed one counts.
//   Events (hod.on / on): grabbed(p, e), thrown(p, e), throw_land(p, e, surface), throw_hit(p, e, target),
//         grab_end(p, e, reason)
//
// - A call checks (reads only, the handler's thread) and queues; the drain (grab_game.cpp, the stage task's update) runs
//   it. A grab the drain refuses after all (another took the enemy first) ends as "taken", without "grabbed".
// - Damage (§2.4): a moment with an amount is one strike of the holder on that enemy alone, made anew each frame until
//   the game took it. A flight is one strike a frame, as big as the enemy, from its last place to this one. All are
//   hod.strike's way (strike_now), in the name of the mod that grabbed. The game's repeat window goes by the strike's
//   key, not its source, so the keys rotate and repeat is 0.
// - A ride holds the player by the engine's anchor, set anew on each drain for a moment: it can't outlive the grab.
// - The rows below are the stage task's only (no lock); the queue of calls has one.
#pragma once

#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <vector>

#include "../api/model/model.h"
#include "../api/model/model_game.h"   // (Live: the entity table)
#include "../grab/grab_game.h"

namespace bh {

namespace gr = ::hod::grab;
static_assert(kGrabEndStrs == (int)gr::End::kLeft + 1, "grab_end's words are grab::End's");

static constexpr int kGrabCalls = 64;        // waiting calls
static constexpr int kGrabQueueFull = 100;   // (WASM: -100)
static constexpr int kGrabTries = 60;        // frames a moment's damage is tried (an enemy that ignores hits for a while)
static constexpr float kRideHold = 0.1f;     // s of one anchor

// ---- the calls
struct GrabCall {
  enum Kind : uint8_t { GRAB, OFFSET, THROW, RELEASE } kind = GRAB;
  Mod* mod = nullptr;
  uint64_t ph = 0;                  // the engine's handle of the player
  uint32_t player = 0, enemy = 0;   // entity handles
  bool thing = false;               // (GRAB) enemy is one of the game's things
  gr::HoldArgs hold;                // (OFFSET: x, y)
  gr::ThrowArgs thrown;
};
static GrabCall g_grab_calls[kGrabCalls];
static int g_grab_ncalls;
static std::atomic<bool> g_grab_waits{false};
static SRWLOCK g_grab_lk = SRWLOCK_INIT;

static uint32_t grab_word(uint32_t at) {
  const uint8_t* base = game_read_base();
  uint32_t v = 0;
  if (base) memcpy(&v, base + at, 4);
  return _byteswap_ulong(v);
}
static float grab_f32(uint32_t at) {
  const uint32_t v = grab_word(at);
  float f;
  memcpy(&f, &v, 4);
  return f;
}
// The entity handle of p when it is a living player of this PC, else 0
static uint32_t grab_player(uint64_t ph) {
  const uint32_t g = player_guest(ph);
  double local = 0, alive = 0;
  if (!g || !game_field(g, PF_LOCAL, &local) || local != 1 || !game_field(g, PF_ALIVE, &alive) || alive != 1) return 0;
  return grab_word(g + 4);
}
// (under g_grab_lk) What the player will hold once the waiting calls ran
static bool grab_will_hold(uint32_t player) {
  gr::Entry e;
  bool holds = gr::OfPlayer(player, &e) && e.state == gr::State::kHeld;
  for (int i = 0; i < g_grab_ncalls; i++) {
    const GrabCall& c = g_grab_calls[i];
    if (c.player == player && c.kind != GrabCall::OFFSET) holds = c.kind == GrabCall::GRAB;
  }
  return holds;
}
// The object of an actor's handle, 0: gone
static uint32_t grab_actor(uint64_t h) {
  HandleSlot hs;
  return h && handle_get(g_handles, h, K_ACTOR, &hs) ? (uint32_t)hs.ref : 0;
}
// Phase 2 of every call (no raise): 0 queued, else a gr::Why or kGrabQueueFull
static int grab_push(GrabCall c, uint64_t eh = 0) {
  if (!(c.player = grab_player(c.ph))) return (int)gr::Why::kNoPlayer;
  if (c.kind == GrabCall::GRAB && c.thing) {
    if (c.hold.mode != gr::Mode::kCarry) return (int)gr::Why::kBadArgs;
    const uint32_t obj = grab_actor(eh);
    gr::Thing t;
    c.enemy = obj ? grab_word(obj + 4) : 0;
    if (const gr::Why w = gr::ThingOf(c.enemy, &t); w != gr::Why::kOk) return (int)w;
    if (t.obj != obj) return (int)gr::Why::kDying;   // (another object has its place)
  } else if (c.kind == GrabCall::GRAB) {
    gr::Info info;
    const uint32_t obj = enemy_guest(eh);
    try {
      if (!obj || !gr::InfoOf(obj, &info)) return (int)gr::Why::kNotEnemy;
    } catch (...) {   // (no memory for a name)
      return (int)gr::Why::kNotEnemy;
    }
    if (info.why != gr::Why::kOk) return (int)info.why;
    c.enemy = info.handle;
  }
  AcquireSRWLockExclusive(&g_grab_lk);
  int why = 0;
  if (grab_will_hold(c.player) != (c.kind != GrabCall::GRAB))
    why = (int)(c.kind == GrabCall::GRAB ? gr::Why::kHandsFull : gr::Why::kNotHeld);
  else if (g_grab_ncalls >= kGrabCalls) why = kGrabQueueFull;
  else g_grab_calls[g_grab_ncalls++] = c, g_grab_waits.store(true, std::memory_order_release);
  ReleaseSRWLockExclusive(&g_grab_lk);
  return why;
}
static const char* grab_why_text(int why) { return why == kGrabQueueFull ? "too many calls" : gr::WhyText((gr::Why)why); }

// ---- the drain's own state
struct GrabRow {   // one grab a script made
  uint32_t serial = 0;
  Mod* mod = nullptr;
  uint64_t ph = 0;
  uint32_t player = 0, enemy = 0;
  bool ride = false, flies = false, over = false, thing = false;
  float top = 0;            // (ride) the enemy's top from its position, at the grab
  float x = 0, y = 0;       // (flight) where it was at the last drain
};
struct GrabOwn {   // a moment's damage on its way
  gr::Event moment;
  Mod* mod = nullptr;
  uint64_t ph = 0;
  uint32_t source = 0;   // its strike of this frame
  int tries = 0;
};
struct GrabTold {   // an event for the scripts
  uint8_t ev = EV_NONE;
  uint64_t p = 0, e = 0, target = 0;
  int str = 0;
};
static std::vector<GrabRow> g_grab_rows;
static std::vector<GrabOwn> g_grab_own;
static std::vector<uint32_t> g_grab_flights;   // the last drain's flight strikes
static std::vector<GrabTold> g_grab_told;
static std::vector<gr::Event> g_grab_refused;  // grabs the drain refused
static int32_t g_grab_key;
static bool g_grab_over;                       // this stage's end was told: nothing more is

static uint32_t grab_object(uint32_t entity) { return entity ? ::hod::api::model::Live().EntityOf(entity) : 0; }

static void grab_tell(const gr::Event& e) {
  GrabTold t;
  switch (e.kind) {
    case gr::Event::Kind::kGrabbed: t.ev = EV_GRABBED; break;
    case gr::Event::Kind::kThrown: t.ev = EV_THROWN; break;
    case gr::Event::Kind::kLand: t.ev = EV_THROW_LAND, t.str = kThrowLandStr0 + (int)e.surface; break;
    case gr::Event::Kind::kThrowHit: t.ev = EV_THROW_HIT; break;
    case gr::Event::Kind::kEnd: t.ev = EV_GRAB_END, t.str = kGrabEndStr0 + (int)e.why; break;
  }
  if (!ev_ready() || !ev_has(t.ev)) return;
  const uint32_t p = grab_object(e.player), o = grab_object(e.enemy), target = grab_object(e.target);
  t.p = p ? obj_get(p, K_PLAYER) : 0;
  t.e = o ? obj_get(o, e.thing ? K_ACTOR : K_ENEMY) : 0;
  t.target = target ? obj_get(target, K_ENEMY) : 0;
  if (t.p) g_grab_told.push_back(t);
}

// Asked on each stage update, so the drain also goes on for a moment's damage that has no strike yet when nobody is held
static bool grab_waiting() { return g_grab_waits.load(std::memory_order_acquire) || !g_grab_own.empty(); }

static void grab_run(uint8_t*) {
  GrabCall calls[kGrabCalls];
  AcquireSRWLockExclusive(&g_grab_lk);
  const int n = g_grab_ncalls;
  std::copy(g_grab_calls, g_grab_calls + n, calls);
  g_grab_ncalls = 0;
  g_grab_waits.store(false, std::memory_order_release);
  ReleaseSRWLockExclusive(&g_grab_lk);
  for (int i = 0; i < n; i++) {
    const GrabCall& c = calls[i];
    if (c.mod->off.load()) continue;
    switch (c.kind) {
      case GrabCall::GRAB: {
        if ((c.thing ? gr::GrabThing(c.player, c.enemy, c.hold) : gr::GrabEnemy(c.player, c.enemy, c.hold)) != gr::Why::kOk) {
          gr::Event e;
          e.thing = c.thing;
          e.kind = gr::Event::Kind::kEnd, e.player = c.player, e.enemy = c.enemy, e.why = gr::End::kTaken;
          g_grab_refused.push_back(e);
          break;
        }
        gr::Entry e;
        // (online the grab may be over again already, with its event: then this is nobody, or the player's last throw)
        if (!gr::OfPlayer(c.player, &e) || e.state != gr::State::kHeld || e.enemy != c.enemy) break;
        GrabRow r;
        r.serial = e.serial, r.mod = c.mod, r.ph = c.ph, r.player = c.player, r.enemy = c.enemy, r.thing = c.thing;
        if (c.thing) {   // (its size stands in its entry)
          g_grab_rows.push_back(r);
          break;
        }
        const bhbox::Size s = bhbox::size_of(c.enemy);
        r.top = s.has_box ? s.box.t : s.has_size ? -s.h : 0;
        g_grab_rows.push_back(r);
        break;
      }
      case GrabCall::OFFSET: gr::Offset(c.player, c.hold.x, c.hold.y); break;
      case GrabCall::THROW: gr::Throw(c.player, c.thrown); break;
      case GrabCall::RELEASE: gr::ReleaseHeld(c.player); break;
    }
  }
}

// One strike of this frame over the rectangle (world pixels); its collider's entity handle, 0: none made
static uint32_t grab_strike(Mod& m, uint64_t ph, float l, float t, float r, float b, float power, uint32_t elements) {
  uint32_t source = 0;
  StrikeReq q = {};
  q.x = (l + r) * .5f, q.y = (t + b) * .5f;
  q.hw = (int32_t)std::ceil((std::max)((r - l) * .5f, 1.0f)), q.hh = (int32_t)std::ceil((std::max)((b - t) * .5f, 1.0f));
  q.power = (std::max)(1.0f, std::round(power));   // (the game takes a whole number)
  q.elements = elements;
  q.repeat = 0, q.key = 120 + (g_grab_key = (g_grab_key + 1) % 8);
  q.life = .05f, q.step = true, q.source = &source;
  return strike_now(m, ph, q) ? source : 0;
}
// Where the enemy can be hit, from its position
static bhbox::Rect grab_box(uint32_t enemy) {
  const bhbox::Size s = bhbox::size_of(enemy);
  if (s.has_box) return s.box;
  if (s.has_size) return {-s.w * .5f, -s.h, s.w * .5f, 0};
  return {-12, -12, 12, 12};
}
constexpr uint32_t kGrabEnemyX = 88, kGrabEnemyY = 92, kGrabEnemyDying = 464;   // (+466 is that word's third byte)
constexpr uint32_t kGrabFeet = 0x98C;   // a player's feet from its y

static void grab_own_step() {
  std::vector<uint32_t> hit;   // (an enemy takes one hit a frame)
  std::erase_if(g_grab_own, [&](GrabOwn& o) {
    if (o.source) {
      const bool done = gr::OwnDone(o.source);
      gr::ForgetStrike(o.source);
      o.source = 0;
      if (done) return true;
    }
    const uint32_t obj = grab_object(o.moment.enemy);
    if (!obj || (grab_word(obj + kGrabEnemyDying) >> 8 & 0xFF) || o.mod->off.load()) return true;
    if (std::find(hit.begin(), hit.end(), o.moment.enemy) != hit.end()) return false;
    if (o.tries++ >= kGrabTries) {
      mod_log(*o.mod, "hod.grab: the enemy ignored a grab's or throw's damage for %d frames: dropped", kGrabTries);
      return true;
    }
    hit.push_back(o.moment.enemy);
    const float x = grab_f32(obj + kGrabEnemyX), y = grab_f32(obj + kGrabEnemyY);
    const bhbox::Rect r = grab_box(o.moment.enemy);
    o.source = grab_strike(*o.mod, o.ph, x + r.l, y + r.t, x + r.r, y + r.b, o.moment.damage, 0);
    if (o.source) gr::NoteOwn(o.source, o.moment);
    return false;
  });
}

static void grab_rows_step() {
  for (const uint32_t s : g_grab_flights) gr::ForgetStrike(s);   // (its one frame of contact is over)
  g_grab_flights.clear();
  const std::vector<gr::Entry> all = gr::All();
  for (GrabRow& r : g_grab_rows) {
    const auto at = std::find_if(all.begin(), all.end(), [&](const gr::Entry& e) { return e.serial == r.serial; });
    const gr::Entry* e = at == all.end() ? nullptr : &*at;
    const uint32_t p = grab_object(r.player);
    if (e && e->state == gr::State::kHeld && r.mod->off.load()) {
      gr::ReleaseHeld(r.player, gr::End::kModOff);
      e = nullptr;
    }
    const bool ride = e && p && e->state == gr::State::kHeld && e->hold.mode == gr::Mode::kRide;
    if (ride) anchor_set(p, r.mod, e->flight.x + e->hold.x, e->flight.y + r.top + e->hold.y - grab_f32(p + kGrabFeet), kRideHold, true);
    else if (r.ride && p) anchor_still_end(p);
    r.ride = ride;
    const uint32_t obj = e && e->state == gr::State::kThrown && !r.mod->off.load() ? grab_object(r.enemy) : 0;
    if (!obj) continue;
    const float x = r.thing ? e->flight.x : grab_f32(obj + kGrabEnemyX), y = r.thing ? e->flight.y : grab_f32(obj + kGrabEnemyY);
    if (!r.flies) r.flies = true, r.x = x, r.y = y;
    const bhbox::Rect b = r.thing ? bhbox::Rect{-e->w * .5f, -e->h, e->w * .5f, 0} : grab_box(r.enemy);
    const uint32_t s = grab_strike(*r.mod, r.ph, (std::min)(x, r.x) + b.l, (std::min)(y, r.y) + b.t, (std::max)(x, r.x) + b.r,
                                   (std::max)(y, r.y) + b.b, e->thrown.target_damage, e->thrown.elements);
    if (s) gr::NoteFlight(s, *e), g_grab_flights.push_back(s);
    r.x = x, r.y = y;
  }
}

static void grab_told(const std::vector<gr::Event>& events) {
  std::vector<gr::Event> told = events;
  // (a hit of the flight's last frame may be told behind the flight's end: the end comes last)
  for (size_t i = 0; i < told.size(); i++) {
    if (told[i].kind != gr::Event::Kind::kThrowHit) continue;
    for (size_t j = 0; j < i; j++)
      if (told[j].kind == gr::Event::Kind::kEnd && told[j].serial == told[i].serial) {
        std::rotate(told.begin() + j, told.begin() + i, told.begin() + i + 1);
        break;
      }
  }
  told.insert(told.end(), g_grab_refused.begin(), g_grab_refused.end());
  g_grab_refused.clear();
  std::erase_if(g_grab_rows, [](const GrabRow& r) { return r.over; });   // (kept one drain past the end)
  for (const gr::Event& e : told) {
    grab_tell(e);
    const auto r = std::find_if(g_grab_rows.begin(), g_grab_rows.end(), [&](const GrabRow& o) { return e.serial && o.serial == e.serial; });
    if (r == g_grab_rows.end()) continue;
    if (e.damage > 0) g_grab_own.push_back({e, r->mod, r->ph});
    if (e.kind == gr::Event::Kind::kEnd) r->over = true;
  }
}

// Every drain: the events since the last one, then this frame's strikes and anchors
static void grab_events(uint8_t* base, const std::vector<gr::Event>& told) {
  const rex::ppc::BoundThread t = rex::ppc::GetBoundThread();
  GameScope scope(t.ctx, base);   // (the strikes are game calls)
  grab_told(told);
  grab_own_step();
  grab_rows_step();
}

// After the stage task's update (as lev_drain): the queued events' handlers
static void grab_deliver() {
  if (g_grab_told.empty() || !ev_ready()) return;
  if (!TryAcquireSRWLockExclusive(&g_global_lk)) return;   // (another worker runs the global work: next frame)
  const DWORD err = GetLastError();
  std::vector<GrabTold> q;
  q.swap(g_grab_told);
  for (const GrabTold& t : q) {
    EmitArg a[3] = {};
    const auto handle = [](uint64_t h) {
      EmitArg v = {};
      v.t = h ? EmitArg::HANDLE : EmitArg::NIL;
      if (h) v.h = h;
      return v;
    };
    a[0] = handle(t.p), a[1] = handle(t.e);
    if (t.ev == EV_THROW_HIT) a[2] = handle(t.target);
    else a[2].t = EmitArg::STR, a[2].i = t.str;
    ev_run(t.ev, a, t.ev == EV_GRABBED || t.ev == EV_THROWN ? 2 : 3, 0);
  }
  SetLastError(err);
  ReleaseSRWLockExclusive(&g_global_lk);
}

static void grab_clear() {
  AcquireSRWLockExclusive(&g_grab_lk);
  g_grab_ncalls = 0, g_grab_waits.store(false);
  ReleaseSRWLockExclusive(&g_grab_lk);
  g_grab_rows.clear(), g_grab_own.clear(), g_grab_flights.clear(), g_grab_told.clear(), g_grab_refused.clear();
  g_grab_over = false;
}
// Every grab that still runs ends for the scripts, once a stage (grab_game.cpp clears the table at the leave)
static void grab_tell_stage_end() {
  if (g_grab_over) return;
  g_grab_over = true;
  std::vector<gr::Event> last = gr::TakeEvents();
  for (const gr::Entry& e : gr::All()) {
    gr::Event g;
    g.kind = gr::Event::Kind::kEnd, g.player = e.player, g.enemy = e.enemy, g.serial = e.serial, g.why = gr::End::kStageEnd, g.thing = e.thing;
    last.push_back(g);
  }
  grab_told(last);
}
// Before the stage task's update. The game destroys the stage's objects at the end of the task's state 20 (a second
// long; sub_82479998), long before the task's leave: the players and enemies the event names are only there until then.
// What a busy g_global_lk leaves in the queue goes out with the next update's grab_deliver.
static void grab_stage_closing(uint8_t* b, uint32_t task) {
  if (gr::TaskState(b, task) != gr::kStateClosing) return;
  grab_tell_stage_end();
  grab_deliver();
}
// Before stage_end's handlers, for a stage that ends without state 20
static void grab_stage_end() {
  grab_tell_stage_end();
  grab_deliver();
  grab_clear();
}
static void grab_boot() { gr::SetScripts({&grab_waiting, &grab_run, &grab_events}); }

// ---- Lua
static uint64_t grab_arg_player(lua_State* L, const char* fn) {
  const uint64_t h = lm_to_handle(L, 1, K_PLAYER);
  if (!h) luaL_error(L, "hod.%s: the first argument must be a player", fn);
  return h;
}
static bool grab_known(lua_State* L, int t, const char* fn, const char* const* keys) {   // (a typo is an error)
  lua_pushnil(L);
  while (lua_next(L, t)) {
    bool known = false;
    if (lua_type(L, -2) == LUA_TSTRING)
      for (const char* const* k = keys; *k; k++) known = known || !strcmp(*k, lua_tostring(L, -2));
    if (!known) return luaL_error(L, "hod.%s: unknown field '%s'", fn, lua_type(L, -2) == LUA_TSTRING ? lua_tostring(L, -2) : "?");
    lua_pop(L, 1);
  }
  return true;
}
static float grab_num(lua_State* L, int t, const char* fn, const char* k, float def, double lo, double hi) {
  double v = def;
  if (lua_getfield(L, t, k) != LUA_TNIL) {
    int isnum = 0;
    v = lua_tonumberx(L, -1, &isnum);
    if (!isnum || !(v >= lo && v <= hi)) {
      char msg[128];   // (lua_pushfstring has no %g)
      snprintf(msg, sizeof msg, "hod.%s: %s must be a number from %g to %g", fn, k, lo, hi);
      luaL_error(L, "%s", msg);
    }
  }
  lua_pop(L, 1);
  return (float)v;
}
static bool grab_bool(lua_State* L, int t, const char* k, bool def) {
  const bool v = lua_getfield(L, t, k) == LUA_TNIL ? def : lua_toboolean(L, -1) != 0;
  lua_pop(L, 1);
  return v;
}
static constexpr double kGrabDamageMax = 1e6, kGrabPlaceMax = 512;

static bool grab_in(double v, double lo, double hi) { return v >= lo && v <= hi; }

static int grab_answer(lua_State* L, const GrabCall& c, uint64_t eh, bool words) {
  lm_charge(L, kGetCost * 8);
  bh_engine_enter(L);
  const int why = grab_push(c, eh);
  bh_engine_leave(L);
  lua_pushboolean(L, why == 0);
  if (!why || !words) return 1;
  lua_pushstring(L, grab_why_text(why));
  return 2;
}
static int api_grab(lua_State* L) {
  static const char* const kKeys[] = {"mode", "x", "y", "time", "freeze", "keep_on_hurt", "grab_damage", nullptr};
  GrabCall c;
  c.mod = lm_of(L)->mod, c.ph = grab_arg_player(L, "grab");
  uint64_t eh = lm_to_handle(L, 2, K_ENEMY);
  if (!eh && (eh = lm_to_handle(L, 2, K_ACTOR)) != 0) c.thing = true;
  if (!eh) return luaL_error(L, "hod.grab: the second argument must be an enemy or a thing of hod.things");
  if (!lua_isnoneornil(L, 3)) {
    luaL_checktype(L, 3, LUA_TTABLE);
    grab_known(L, 3, "grab", kKeys);
    if (lua_getfield(L, 3, "mode") != LUA_TNIL) {
      const char* m = lua_type(L, -1) == LUA_TSTRING ? lua_tostring(L, -1) : "";
      if (!strcmp(m, "ride")) c.hold.mode = gr::Mode::kRide;
      else if (strcmp(m, "carry")) return luaL_error(L, "hod.grab: mode must be \"carry\" or \"ride\"");
    }
    lua_pop(L, 1);
    c.hold.x = grab_num(L, 3, "grab", "x", 0, -kGrabPlaceMax, kGrabPlaceMax);
    c.hold.y = grab_num(L, 3, "grab", "y", 0, -kGrabPlaceMax, kGrabPlaceMax);
    c.hold.time = grab_num(L, 3, "grab", "time", gr::kHoldTime, 0.02, gr::kMaxHoldTime);
    c.hold.freeze = grab_bool(L, 3, "freeze", true);
    c.hold.keep_on_hurt = grab_bool(L, 3, "keep_on_hurt", false);
    c.hold.grab_damage = grab_num(L, 3, "grab", "grab_damage", 0, 0, kGrabDamageMax);
  }
  return grab_answer(L, c, eh, true);
}
static int api_grab_offset(lua_State* L) {
  GrabCall c;
  c.kind = GrabCall::OFFSET, c.mod = lm_of(L)->mod, c.ph = grab_arg_player(L, "grab_offset");
  const double x = luaL_checknumber(L, 2), y = luaL_checknumber(L, 3);
  if (!(std::fabs(x) <= kGrabPlaceMax && std::fabs(y) <= kGrabPlaceMax))
    return luaL_error(L, "hod.grab_offset: x and y must be from -512 to 512");
  c.hold.x = (float)x, c.hold.y = (float)y;
  return grab_answer(L, c, 0, false);
}
static int api_throw(lua_State* L) {
  static const char* const kKeys[] = {"vx", "vy", "gravity", "time", "bounce", "through", "elements", "throw_damage",
                                      "land_damage", "hit_damage", "target_damage", nullptr};
  static const char* const kSurfaces[] = {"floor", "wall", "ceiling", nullptr};   // (gr::Surface's order)
  GrabCall c;
  c.kind = GrabCall::THROW, c.mod = lm_of(L)->mod, c.ph = grab_arg_player(L, "throw");
  gr::ThrowArgs& t = c.thrown;
  if (!lua_isnoneornil(L, 2)) {
    luaL_checktype(L, 2, LUA_TTABLE);
    grab_known(L, 2, "throw", kKeys);
    t.vx = grab_num(L, 2, "throw", "vx", 0, -gr::kMaxSpeed, gr::kMaxSpeed);
    t.vy = grab_num(L, 2, "throw", "vy", 0, -gr::kMaxSpeed, gr::kMaxSpeed);
    t.gravity = grab_num(L, 2, "throw", "gravity", 1, 0, 4);
    t.time = grab_num(L, 2, "throw", "time", gr::kMaxThrowTime, 0.02, gr::kMaxThrowTime);
    t.bounce = grab_num(L, 2, "throw", "bounce", 0, 0, 1);
    t.through = grab_bool(L, 2, "through", true);
    lua_getfield(L, 2, "elements");
    t.elements = bits_arg(L, -1, kElementMask | kStatusMask, "hod.throw: elements");
    lua_pop(L, 1);
    t.throw_damage = grab_num(L, 2, "throw", "throw_damage", 0, 0, kGrabDamageMax);
    t.hit_damage = grab_num(L, 2, "throw", "hit_damage", 0, 0, kGrabDamageMax);
    t.target_damage = grab_num(L, 2, "throw", "target_damage", 0, 0, kGrabDamageMax);
    if (lua_getfield(L, 2, "land_damage") == LUA_TTABLE) {
      const int at = lua_gettop(L);
      grab_known(L, at, "throw: land_damage", kSurfaces);
      for (int i = 0; i < 3; i++) t.land_damage[i] = grab_num(L, at, "throw: land_damage", kSurfaces[i], 0, 0, kGrabDamageMax);
      lua_pop(L, 1);
    } else {
      lua_pop(L, 1);
      t.land_damage.fill(grab_num(L, 2, "throw", "land_damage", 0, 0, kGrabDamageMax));
    }
  }
  return grab_answer(L, c, 0, false);
}
static int api_release(lua_State* L) {
  GrabCall c;
  c.kind = GrabCall::RELEASE, c.mod = lm_of(L)->mod, c.ph = grab_arg_player(L, "release");
  return grab_answer(L, c, 0, false);
}
// Phase 2 of held: any player's (a remote one's too)
static uint64_t grab_held_now(uint64_t ph, bool* thrown) {
  const uint32_t g = player_guest(ph);
  gr::Entry e;
  if (!g || !gr::OfPlayer(grab_word(g + 4), &e) || grab_object(e.enemy) != e.obj) return 0;
  *thrown = e.state == gr::State::kThrown;
  return obj_get(e.obj, e.thing ? K_ACTOR : K_ENEMY);
}
static int api_held(lua_State* L) {
  const uint64_t ph = grab_arg_player(L, "held");
  lm_charge(L, kGetCost * 2);
  bool thrown = false;
  bh_engine_enter(L);
  const uint64_t h = grab_held_now(ph, &thrown);
  bh_engine_leave(L);
  if (!h) {
    lua_pushnil(L);
    return 1;
  }
  lm_push_handle(L, h);
  lua_pushstring(L, thrown ? "thrown" : "held");
  return 2;
}

// Phase 2 of things (no raise): how many there are; at most room are written
struct GrabThing {
  uint64_t h;
  gr::Thing t;
};
static int grab_things_now(double x, double y, double hw, double hh, GrabThing* out, int room) {
  int n = 0;
  try {
    for (const gr::Thing& t : gr::ThingsNear((float)x, (float)y, (float)hw, (float)hh)) {
      if (n < room) out[n] = {obj_get(t.obj, K_ACTOR), t};
      n++;
    }
  } catch (...) {   // (no memory for the list)
  }
  return n;
}
static constexpr double kGrabFar = 1e7, kGrabWide = 4096;   // (hod.enemy_boxes' ranges)
static int api_things(lua_State* L) {
  static const char* const kKeys[] = {"x", "y", "hw", "hh", nullptr};
  luaL_checktype(L, 1, LUA_TTABLE);
  grab_known(L, 1, "things", kKeys);
  double at[4];
  for (int i = 0; i < 4; i++) {
    int isnum = 0;
    lua_getfield(L, 1, kKeys[i]);
    at[i] = lua_tonumberx(L, -1, &isnum);
    lua_pop(L, 1);
    if (!isnum || !grab_in(at[i], i < 2 ? -kGrabFar : 0, i < 2 ? kGrabFar : kGrabWide))
      return luaL_error(L, "hod.things: %s must be a number%s", kKeys[i], i < 2 ? "" : " from 0 to 4096");
  }
  lm_charge(L, kGetCost * 4);
  bh_engine_enter(L);
  int n = grab_things_now(at[0], at[1], at[2], at[3], nullptr, 0);
  bh_engine_leave(L);
  lm_charge(L, kGetCost * 2 * n);
  GrabThing* const got = (GrabThing*)lua_newuserdatauv(L, sizeof(GrabThing) * (size_t)(n ? n : 1), 0);
  bh_engine_enter(L);
  n = (std::min)(n, grab_things_now(at[0], at[1], at[2], at[3], got, n));
  bh_engine_leave(L);
  lua_createtable(L, n, 0);
  int k = 0;
  for (int i = 0; i < n; i++) {
    if (!got[i].h) continue;   // (no handle left)
    const gr::Thing& t = got[i].t;
    lua_createtable(L, 0, 8);
    lm_push_handle(L, got[i].h), lua_setfield(L, -2, "thing");
    lua_pushstring(L, t.kind), lua_setfield(L, -2, "kind");
    lua_pushnumber(L, t.x), lua_setfield(L, -2, "x");
    lua_pushnumber(L, t.y), lua_setfield(L, -2, "y");
    lua_pushnumber(L, t.w), lua_setfield(L, -2, "w");
    lua_pushnumber(L, t.h), lua_setfield(L, -2, "h");
    lua_pushboolean(L, t.why == gr::Why::kOk), lua_setfield(L, -2, "grabbable");
    if (t.why != gr::Why::kOk) lua_pushstring(L, gr::WhyText(t.why)), lua_setfield(L, -2, "why");
    lua_rawseti(L, -2, ++k);
  }
  return 1;
}

// ---- WebAssembly
struct GrabThingBlock {   // little-endian
  int32_t thing, kind;   // kind 1: a candle
  int32_t why, pad;      // 0 grabbable, else hod::grab::Why
  double x, y, w, h;
};
static_assert(sizeof(GrabThingBlock) == 48);
struct GrabThrowBlock {   // little-endian
  double vx, vy, gravity, time, bounce;
  double throw_damage, land_floor, land_wall, land_ceiling, hit_damage, target_damage;
  uint32_t flags;      // 1 through
  uint32_t elements;
};
static_assert(sizeof(GrabThrowBlock) == 96);

m3ApiRawFunction(wapi_things) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(double, x);
  m3ApiGetArg(double, y);
  m3ApiGetArg(double, hw);
  m3ApiGetArg(double, hh);
  m3ApiGetArgMem(uint8_t*, dst);
  m3ApiGetArg(int32_t, max);
  if (!grab_in(x, -kGrabFar, kGrabFar) || !grab_in(y, -kGrabFar, kGrabFar) || !grab_in(hw, 0, kGrabWide) || !grab_in(hh, 0, kGrabWide) ||
      max < 0 || max > 0x100000)
    m3ApiTrap("hod.things: an argument out of range");
  m3ApiCheckMem(dst, (size_t)max * sizeof(GrabThingBlock));
  if (!wm_pay(runtime, kGetCost * (4 + 2 * (int64_t)max))) m3ApiTrap(wm_pay_trap(runtime));
  int n = 0;
  try {
    std::vector<GrabThing> got((size_t)max);
    n = grab_things_now(x, y, hw, hh, got.data(), max);
    for (int i = 0; i < n && i < max; i++) {
      const gr::Thing& t = got[(size_t)i].t;
      const GrabThingBlock o = {got[(size_t)i].h ? wasm_handle(got[(size_t)i].h) : 0, 1, (int32_t)t.why, 0, t.x, t.y, t.w, t.h};
      memcpy(dst + (size_t)i * sizeof o, &o, sizeof o);
    }
  } catch (...) {
    n = 0;
  }
  m3ApiReturn(n);
}
m3ApiRawFunction(wapi_grab) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArg(int32_t, we);
  m3ApiGetArg(int32_t, mode);
  m3ApiGetArg(double, x);
  m3ApiGetArg(double, y);
  m3ApiGetArg(double, time);
  m3ApiGetArg(double, damage);
  m3ApiGetArg(int32_t, flags);
  if ((mode != 0 && mode != 1) || !grab_in(x, -kGrabPlaceMax, kGrabPlaceMax) || !grab_in(y, -kGrabPlaceMax, kGrabPlaceMax) ||
      !grab_in(time, 0.02, gr::kMaxHoldTime) || !grab_in(damage, 0, kGrabDamageMax) || (flags & ~3))
    m3ApiTrap("hod.grab: an argument out of range");
  const uint64_t eh = we ? handle_of_wasm(we) : 0;
  const bool thing = eh && handle_kind(eh) == K_ACTOR;
  if (eh && !thing && handle_kind(eh) != K_ENEMY) m3ApiTrap("hod.grab: the second argument must be an enemy or a thing");
  if (!wm_pay(runtime, kGetCost * 8)) m3ApiTrap(wm_pay_trap(runtime));
  GrabCall c;
  c.thing = thing;
  c.mod = ((WasmMod*)m3_GetUserData(runtime))->mod, c.ph = wh ? wg_player(wh) : 0;
  c.hold.mode = mode ? gr::Mode::kRide : gr::Mode::kCarry;
  c.hold.x = (float)x, c.hold.y = (float)y, c.hold.time = (float)time, c.hold.grab_damage = (float)damage;
  c.hold.freeze = flags & 1, c.hold.keep_on_hurt = flags & 2;
  const int why = grab_push(c, eh);
  m3ApiReturn(why ? -why : 1);
}
m3ApiRawFunction(wapi_grab_offset) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArg(double, x);
  m3ApiGetArg(double, y);
  if (!grab_in(x, -kGrabPlaceMax, kGrabPlaceMax) || !grab_in(y, -kGrabPlaceMax, kGrabPlaceMax))
    m3ApiTrap("hod.grab_offset: x and y must be from -512 to 512");
  if (!wm_pay(runtime, kGetCost * 8)) m3ApiTrap(wm_pay_trap(runtime));
  GrabCall c;
  c.kind = GrabCall::OFFSET, c.mod = ((WasmMod*)m3_GetUserData(runtime))->mod, c.ph = wh ? wg_player(wh) : 0;
  c.hold.x = (float)x, c.hold.y = (float)y;
  m3ApiReturn(grab_push(c) ? 0 : 1);
}
m3ApiRawFunction(wapi_throw_held) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArgMem(const uint8_t*, src);
  m3ApiGetArg(int32_t, len);
  GrabThrowBlock b;
  if (len != (int32_t)sizeof b) m3ApiTrap("hod.throw_held: the block is 96 bytes");
  m3ApiCheckMem(src, sizeof b);
  memcpy(&b, src, sizeof b);
  bool ok = grab_in(b.vx, -gr::kMaxSpeed, gr::kMaxSpeed) && grab_in(b.vy, -gr::kMaxSpeed, gr::kMaxSpeed) &&
            grab_in(b.gravity, 0, 4) && grab_in(b.time, 0.02, gr::kMaxThrowTime) && grab_in(b.bounce, 0, 1) &&
            !(b.flags & ~1u) && b.elements <= 0xFFE0 && !(b.elements & 0x1F);
  for (const double v : {b.throw_damage, b.land_floor, b.land_wall, b.land_ceiling, b.hit_damage, b.target_damage})
    ok = ok && grab_in(v, 0, kGrabDamageMax);
  if (!ok) m3ApiTrap("hod.throw_held: a value out of range");
  if (!wm_pay(runtime, kGetCost * 8)) m3ApiTrap(wm_pay_trap(runtime));
  GrabCall c;
  c.kind = GrabCall::THROW, c.mod = ((WasmMod*)m3_GetUserData(runtime))->mod, c.ph = wh ? wg_player(wh) : 0;
  gr::ThrowArgs& t = c.thrown;
  t.vx = (float)b.vx, t.vy = (float)b.vy, t.gravity = (float)b.gravity, t.time = (float)b.time, t.bounce = (float)b.bounce;
  t.through = b.flags & 1, t.elements = b.elements;
  t.throw_damage = (float)b.throw_damage, t.hit_damage = (float)b.hit_damage, t.target_damage = (float)b.target_damage;
  t.land_damage = {(float)b.land_floor, (float)b.land_wall, (float)b.land_ceiling};
  m3ApiReturn(grab_push(c) ? 0 : 1);
}
m3ApiRawFunction(wapi_release_held) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  if (!wm_pay(runtime, kGetCost * 8)) m3ApiTrap(wm_pay_trap(runtime));
  GrabCall c;
  c.kind = GrabCall::RELEASE, c.mod = ((WasmMod*)m3_GetUserData(runtime))->mod, c.ph = wh ? wg_player(wh) : 0;
  m3ApiReturn(grab_push(c) ? 0 : 1);
}
m3ApiRawFunction(wapi_held) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArgMem(uint8_t*, dst);
  m3ApiCheckMem(dst, 4);
  if (!wm_pay(runtime, kGetCost * 2)) m3ApiTrap(wm_pay_trap(runtime));
  bool thrown = false;
  const uint64_t h = wh ? grab_held_now(wg_player(wh), &thrown) : 0;
  const int32_t state = !h ? 0 : thrown ? 2 : 1;
  memcpy(dst, &state, 4);
  m3ApiReturn(h ? wasm_handle(h) : 0);
}

}  // namespace bh
