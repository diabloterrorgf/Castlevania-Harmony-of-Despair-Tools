// openhod: the level events for the behaviour engine (hod.on room_changed, boss_defeated, stage_cleared, gimmick;
// src/hod/levelevents, HoD Tools OPENHOD_MODDING_GAPS.md §3a). Fork-only, included by bh_host.cpp after the engine.
//
// levelevents' sink pushes an event here on the worker that saw it (the stage update's port, the message post hook):
// a copy into a queue that grows (proxy/hodproxy/behaviour/bh_evqueue.h; 256 before, the newest dropped), under its own
// lock, nothing else. The queue drains in parts, as the object events do: while the frame's script budget lasts, the
// rest at the next frame (whatever its budget then), so none is lost. The queue drains after the stage task's update
// (bh_host.cpp bh_stage_update), under the engine's global lock as the object events do (ev_obj_drain): handles are
// made there (obj_get), then each event runs its chain (ev_run: every mod's handlers, Lua and WASM, by order; a busy
// mod's run is queued for it). A frame whose global lock is busy leaves the queue for the next one. Arguments:
//   room_changed(player, room, from)    from -1: the first reading this stage run
//   boss_defeated(enemy)
//   stage_cleared(how)                  "boss" | "rules" | "script" (WASM: 0, 1, 2)
//   gimmick(gimmick, message, sender)   "trigger" | "on" | "off" (WASM: 0, 1, 2); sender nil (WASM 0) when none
//   boss_room(room, state)              "fight" | "done" (WASM: 0, 1): a level's boss room (src/hod/bossroom)
#pragma once

#include "../levelevents/levelevents.h"
#include "../nextchapter/nextchapter.h"
#include "../skeletons/skeletons.h"

namespace bh {

static EvQueue<hod::levelevents::Event> g_lev_q;   // (drained by lev_drain under g_global_lk)

static uint8_t lev_ev(hod::levelevents::Kind k) {
  switch (k) {
    case hod::levelevents::Kind::kRoomChanged: return EV_ROOM_CHANGED;
    case hod::levelevents::Kind::kBossDefeated: return EV_BOSS_DEFEATED;
    case hod::levelevents::Kind::kStageCleared: return EV_STAGE_CLEARED;
    case hod::levelevents::Kind::kGimmick: return EV_GIMMICK;
    case hod::levelevents::Kind::kBossRoom: return EV_BOSS_ROOM;
  }
  return EV_NONE;
}

// levelevents' sink (any game worker)
static bool lev_wants(hod::levelevents::Kind k) { return ev_ready() && ev_has(lev_ev(k)); }
static void lev_push(const hod::levelevents::Event& e) {
  if (!lev_wants(e.kind)) return;
  g_lev_q.push(e);   // (dropped, and counted, only when no memory is left)
}

static Kind lev_kind_of(uint32_t kind_word) {
  return (kind_word & 0x2u) ? K_PLAYER : (kind_word & 0x4u) ? K_ENEMY : K_ACTOR;
}

// After the stage task's update (its worker): runs the queued events' chains
static void lev_drain() {
  static uint32_t s_off_frame;   // (under g_global_lk) the budget frame in which the last drain stopped for the budget
  if (!ev_ready() || !g_lev_q.any()) return;
  if (!TryAcquireSRWLockExclusive(&g_global_lk)) return;   // (another worker runs the global work: next frame)
  DWORD err = GetLastError();
  const uint32_t f = g_budget_frame.load(std::memory_order_relaxed);
  uint32_t carried = g_lev_q.take();   // (the ones put off come first)
  if (s_off_frame == f) carried = 0;   // (put off in this very frame: they wait for the next one)
  for (uint32_t ran = 0;; ran++) {
    if (ran >= carried && budget_drain_stop()) {
      if (g_lev_q.left()) s_off_frame = f;
      break;
    }
    const hod::levelevents::Event* q = g_lev_q.next();
    if (!q) break;
    const hod::levelevents::Event e = *q;
    EmitArg a[3] = {};
    int na = 0;
    switch (e.kind) {
      case hod::levelevents::Kind::kRoomChanged: {
        const uint64_t h = e.player ? obj_get(e.player, K_PLAYER) : 0;
        if (!h) continue;
        a[0] = {EmitArg::HANDLE, {}}, a[0].h = h;
        a[1] = {EmitArg::INT, {}}, a[1].i = e.room;
        a[2] = {EmitArg::INT, {}}, a[2].i = e.from;
        na = 3;
        break;
      }
      case hod::levelevents::Kind::kBossDefeated: {
        const uint64_t h = e.object ? obj_get(e.object, K_ENEMY) : 0;
        if (!h) continue;
        a[0] = {EmitArg::HANDLE, {}}, a[0].h = h;
        na = 1;
        break;
      }
      case hod::levelevents::Kind::kStageCleared:
        a[0] = {EmitArg::STR, {}};
        a[0].i = kClearHowStr0 + (int)e.how;
        na = 1;
        break;
      case hod::levelevents::Kind::kGimmick: {
        const uint64_t h = e.object ? obj_get(e.object, K_ACTOR) : 0;
        if (!h) continue;
        a[0] = {EmitArg::HANDLE, {}}, a[0].h = h;
        a[1] = {EmitArg::STR, {}}, a[1].i = kGimmickMsgStr0 + (int)e.msg;
        const uint64_t from = e.from_object ? obj_get(e.from_object, lev_kind_of(e.from_kind)) : 0;
        if (from) a[2] = {EmitArg::HANDLE, {}}, a[2].h = from;
        else a[2] = {EmitArg::NIL, {}};
        na = 3;
        break;
      }
      case hod::levelevents::Kind::kBossRoom:
        a[0] = {EmitArg::INT, {}}, a[0].i = e.room;
        a[1] = {EmitArg::STR, {}}, a[1].i = kBossRoomStr0 + (e.done ? 1 : 0);
        na = 2;
        break;
    }
    ev_run(lev_ev(e.kind), a, na, 0);
  }
  g_lev_q.settle();
  LONG dropped = InterlockedExchange(&g_lev_q.dropped, 0);
  if (dropped && g_nmods && g_mods[0]->mod.sink) {
    char line[160];
    snprintf(line, sizeof line, "behaviour: %ld level events dropped (no memory left for the queue)", (long)dropped);
    g_mods[0]->mod.sink(line);
  }
  SetLastError(err);
  ReleaseSRWLockExclusive(&g_global_lk);
}

// hod.clear_stage() -> bool (OpenHoD only, Lua; T-recomp-fork-stage-clear-command): asks the game's own clear of the
// running stage (levelevents::RequestClear: the stage update's next clear test reads cleared; stage_cleared 'script').
// false: already asked, or this run's clear already started. Online each machine clears its own stage: call it from
// logic every machine runs (a boss_defeated or death handler) to clear every machine.
static int api_clear_stage(lua_State* L) {
  lua_pushboolean(L, hod::levelevents::RequestClear());
  return 1;
}

// hod.skeletons_go_on(on = true) -> bool (OpenHoD only, Lua; T-recomp-fork-skeletons-go-on): whether the running stage goes
// on when every player is a skeleton (skeletons.h), over the level's own setting, until the stage ends. false: Survival,
// or no stage. Online each machine asks for itself: call it from logic every machine runs.
static int api_skeletons_go_on(lua_State* L) {
  lua_pushboolean(L, hod::skeletons::Ask(lua_isnoneornil(L, 1) || lua_toboolean(L, 1)));
  return 1;
}

// hod.next_chapter(uuid) -> bool (OpenHoD only, Lua; T-recomp-fork-next-chapter): the chapter this stage leads into once it is
// cleared, over the level's own setting; nil: none, back to the menus. The last call counts. false: Survival, or no stage. A
// text that is no UUID is an error; a chapter that isn't installed is told to the player after the results.
static int api_next_chapter(lua_State* L) {
  if (lua_isnoneornil(L, 1)) {
    lua_pushboolean(L, hod::nextchapter::Ask(nullptr));
    return 1;
  }
  size_t n = 0;
  const char* s = luaL_checklstring(L, 1, &n);
  hod::ids::Uuid u;
  if (!hod::ids::Parse(std::string_view(s, n), &u) || u.IsNil()) return luaL_argerror(L, 1, "a chapter's UUID, or nil");
  lua_pushboolean(L, hod::nextchapter::Ask(&u));
  return 1;
}

// A stage that ends drops what its frames did not run (the handles are the stage's)
static void lev_clear() { g_lev_q.clear(); }

}  // namespace bh
