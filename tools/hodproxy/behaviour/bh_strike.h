// bh_strike.h: attack areas, the guard box and the nearest enemy (SHIELD_ROD_BEHAVIOUR_PLAN.md parts G and H),
// included by bh_api.h inside namespace bh after bh_net.h. Lua:
//   hod.strike{owner = p, x, y, hw, hh, power [, elements = bits, repeat = s, key = 0-127, life = s, regions = bool]}
//     -> strike or nil: an attack area the game resolves as its own (shieldrod.h's hit/area_hit: the game's collider
//     alloc/init/submit, its methods the proxy's thunks): centre (x, y), half sizes hw, hh (1-4096 px), power (the
//     damage the game takes: > 0, ≤ 1e6; the mod applies its own formula), elements (hod.elements bits), repeat (the
//     game's repeat-hit window, 0-2 s, default 1; written ["repeat"] = s: a Lua keyword), key (0-127: strikes with one key share the target's repeat immunity;
//     default none), life (0.01-0.5 s, default 0.12), regions (clip to the stage and make one per collision region,
//     as area_hit). p this machine's live player (strikes hit only on the caster's machine); a game call (nil outside
//     a hook that runs game code here, or off the stage); at most 768 live per mod in the older proxy (nil past it).
//     DSS G5 (spec v0.3 A, §D): `team = "ally"` with power -1e6 to < 0 (team "player", the default, takes power > 0):
//     the game's negative-damage player attack (Uranus+Unicorn's, Charlotte's Heal): enemies' damage (82227B70)
//     rejects it; another player's hurt query (8244B018 -> 8244BF10) turns it into the game's recovery (8244E268) on
//     the machine that owns that player; the owner's own query skips it (heal the caster with hod.heal). An ally strike
//     may be made for a remote owner too (the replay: the ally's machine holds the collider that heals it); no
//     elements, no target; strike_touched stays false.
//   hod.strike_touched(s) -> bool: one of its hits took HP from an enemy (features.h behaviour_enemy_hp marks it;
//     true from the script's next update while the strike's slot lives; a hit that takes no HP doesn't count).
//   The hit event's 5th argument is the strike, and its attacker the strike's owner, when the hit was a strike's.
//   A strike is live while its slot's generation matches, its mod is on and its owner alive (the thunks check).
//   hod.guard_box(p) -> l, t, r, b (world) or nil: the guard rectangle the game registered for p's held shield (823C4C40
//     from its guard helper, as shieldrod.h's observe_guard; mirrored after a turn), while p's guard hand is set.
//   hod.nearest_enemy(x, y, r) -> enemy, ex, ey or nil: the enemy shape centre nearest (x, y) within r (≤ 2000 px)
//     among those the game registered in the last 250 ms (shieldrod.h's closest_enemy).
//   hod.strike's `target = enemy` and `min_y = n` (Familiars G11; not with regions): the strike is not submitted when
//     made; at each prepare (the game's collision step) it looks for the target's nearest box (G3's table) that meets
//     the point (x, y) grown by hw, hh, the box's top clipped at min_y (a guarding box only when the enemy has no other),
//     re-centres on the box's aim point (a rect: the point clamped 8 px inside; a circle or quad: its centre) and
//     submits; none found: it waits, up to its life. A stale target makes no strike (nil).
//   hod.strike's `status_seconds = s` (spec v0.73; 0.1-3600, only with elements carrying stone, else an error): an
//     enemy this strike turns to stone (the game's own take in 82246DF0, its immunity rules kept) is turned back after
//     s seconds by the proxy (features.h behaviour_stone_*, the stone part of the game's cure-all 82257160), on every
//     machine: the attacker's proxy sends {net id, s} on the spawn-event channel (enemystone.h) and each receiver ends
//     its own copy. A timed strike that hits an enemy its timer already holds extends it (the later end); an enemy
//     stoned some other way is left alone. Without the field: the game's stone, which lasts until death.
//   hod.enemy_boxes{x, y, hw, hh [, enemy = e]} -> array (<= 64, nearest first) of {enemy, x0, y0, x1, y1, kind, guard,
//     part} (Familiars G3): the enemy hurt shapes registered in the last 100 ms whose bounds meet the box (with enemy:
//     that enemy's, wherever they are); kind "rect" | "circle" | "quad"; guard the record's guard bit; part a small
//     integer (from 1) stable from frame to frame for one body part. Dead enemies (+0x17) left out. hw, hh 0-4096.
//   hod.owned(p, item) / hod.owned(p, kind, index) -> count or nil (Familiars G5): the copies in this machine's save
//     inventory (the byte >> 4); p must be this machine's player; nil for a remote player or an item that doesn't exist.
//     OpenHoD: a mod's extension item id, or a (kind, index) past the kind's stock range, reads the fork's inventory
//     store (0 for an id no loaded mod has; src/hod/behaviour/bh_itemext.h); hod.mastery likewise reads a mod skill's
//     points (or an index of 50 or more) from the fork's mastery store.
//   These hooks are installed only for mods whose Lua source names them (or WASM imports them), at boot (the box
//   table: a source naming enemy_boxes, or naming both strike and target).
// WASM: strike(p, f64 x, y, hw, hh, power, i32 elements, f64 repeat, i32 key (-1 none, else 0-127), f64 life, i32 regions) -> i32
//   handle (0 none; power < 0: an ally strike (G5), elements 0); strike_touched(h) -> i32; guard_box(p, f64* dst4) -> i32 1 / 0; nearest_enemy(f64 x, y, r,
//   f64* dst2) -> i32 handle (0 none); strike_target(p, f64 x, y, hw, hh, power, i32 elements, f64 repeat, i32 key,
//   f64 life, i32 enemy, f64 min_y (-inf none)) -> i32 handle (0 none); enemy_boxes(f64 x, y, hw, hh, i32 enemy (0 any),
//   f64* dst, i32 max <= 64) -> i32 count (8 f64 a box: enemy, x0, y0, x1, y1, kind 1-3, guard 1/0, part);
//   owned(p, kind (-1: index is the item id), index) -> i32 count (-1 nil); strike_ex(p, f64 x, y, hw, hh, power,
//   i32 elements, f64 repeat, i32 key, f64 life, i32 regions, f64 status_seconds (0 none)) -> i32 handle (v0.73: strike
//   with status_seconds; strike's own signature is kept for the mods built against it).
#pragma once
// (included by bh_api.h inside namespace bh)

// A strike's tag in its collider: its slot above its generation's low bits (a slot comes back only after its strike's life,
// so a few bits are enough to tell the uses apart while a collider lives)
#ifdef HOD_FORK_HOST   // (OpenHoD: any number live: 2^20 slots, more colliders than the game's own memory holds)
static const int kStrikeGenBits = 12, kStrikesPerMod = INT32_MAX;
#else
static const int kStrikeGenBits = 20, kStrikesPerMod = 768;   // (Fire: ~228 areas a 6-frame pulse, 3 pulses live)
#endif
static const uint32_t kStrikeGenMask = (1u << kStrikeGenBits) - 1;
#ifdef HOD_FORK_HOST
static const int kMaxStrikeSlots = 1 << 20;
#else
static const int kMaxStrikeSlots = 2048;
#endif

// Repeat keys (hod.strike `key` 0-127): the collider's +0x9F byte, which 82484180 hands to the shape registration
// 823C4C40 (request +40). A target's repeat history (8224E4E8 / 8224AEA0) matches (key & 0xFFFF) | the team bit of
// the attack flags (1 -> 0x80000000, 2 -> 0x40000000, 4 -> 0x20000000), in one table per attacking owner online with
// two or more players and in one shared table otherwise; 0 is an ordinary key (no key: the init's 0). The exe's own
// constant keys are 0, 1, 16 and 32 (the rest copy another collider's byte or come from weapon data), so the strikes
// keep to 0x80-0xFF: keys 0-3 stay 0xFC-0xFF (as before), 4-127 run down from 0xFB to 0x80.
static const int kStrikeKeyMax = 127;
static inline uint8_t strike_key_byte(int32_t key) { return (uint8_t)(key <= 3 ? 0xFC + key : 0xFF - key); }
struct StrikeSlot {
  uint32_t gen;        // (kStrikeGenBits bits; bumped at each use)
  uint16_t mod;
  const Mod* modp;   // (its off flag: the thunks' liveness)
  bool used;
  bool touched;
  uint32_t owner;      // the owner's guest object
  uint64_t h;          // its K_STRIKE handle
  uint64_t until_ms;   // live until, on the strike clock (its life, then the slot may be reused)
  float life;
  float status_s;      // v0.73: status_seconds (0 none)
};
static Grow<StrikeSlot, 2048> g_strikes;   // (g_strike_lk: every use of a slot)
static uint32_t g_strike_free;      // no free slot below this one
static uint64_t g_strike_swept;     // the strike clock when the slots whose time is over were last freed
static const int kMaxEnemyBoxes = 64;   // (hod.enemy_boxes: the older proxy's most in a call; OpenHoD: the first try's room, boxes_now)
static SRWLOCK g_strike_lk = SRWLOCK_INIT;
static std::atomic<bool> g_wants_strikes{false}, g_wants_guard{false}, g_wants_targets{false};   // (set at load)
static std::atomic<bool> g_wants_boxes{false};   // (G3/G11: the box table at 823C4C40; set at load)
#ifdef HOD_FORK_HOST
static std::atomic<bool> g_wants_sizes{false};   // (OpenHoD hod.enemy_info: the sizes beside that table; set at load)
#endif

static inline uint32_t strike_packed(uint32_t slot, uint32_t gen) { return slot << kStrikeGenBits | (gen & kStrikeGenMask); }
static inline uint32_t strike_slot_of(uint32_t packed) { return packed >> kStrikeGenBits; }

// The request the bridge makes colliders from (features.h behaviour_game_strike)
struct StrikeReq {
  uint32_t owner;
  float x, y;
  int32_t hw, hh;
  float power;
  uint32_t elements;
  float repeat;
  int32_t key;   // -1 none
  float life;
  bool regions;
  uint32_t packed;   // the collider's tag: strike_packed
  uint32_t target = 0;       // G11: the target enemy's guest object (0 none); never with regions
  float min_y = -INFINITY;   // G11: the target box's top is clipped here
  bool ally = false;         // G5: team "ally" (power < 0: heals other players); the owner may be remote
  float status_s = 0;        // v0.73: status_seconds (0 none; else 0.1-3600, elements carry stone)
  // Made at the stage update (OpenHoD hod.grab), before the frame's record lists are emptied: it submits in its own
  // +0x10 step of that frame, as a target strike does, at x, y; not with target or regions
  bool step = false;
  uint32_t* source = nullptr;   // out: the collider's entity handle (what a hit's record names as its source)
};
static const double kStatusSecondsMin = 0.1, kStatusSecondsMaxStrike = 3600;

// The strike clock, ms: the frames' own time (ev_global_frame), as the colliders age. Not the PC's clock: a pause ran on
// there, and the next strike took the slot of one still waiting for its target (B-bh-strike-lost-in-pause)
static std::atomic<uint64_t> g_strike_us{0};
static void strike_clock_add(double dt) {
  if (dt > 0 && dt <= 1) g_strike_us.fetch_add((uint64_t)(dt * 1e6), std::memory_order_relaxed);
}
static uint64_t strike_clock_ms() { return g_strike_us.load(std::memory_order_relaxed) / 1000; }

// The slot of a tag (the lock held); an unused one when no strike ever had it
static StrikeSlot& strike_at(uint32_t slot) {
  static StrikeSlot none;
  return slot < g_strikes.n ? g_strikes[slot] : none;
}
static void strike_slot_free(uint32_t i) {   // (the lock held)
  g_strikes[i].used = false;
  if (i < g_strike_free) g_strike_free = i;
}

// A slot for mod m (the lock held): a free one, or one whose time is over (its handle released). -1: the mod's 768 are
// live, or none is free
static int strike_slot_take(uint16_t mod, uint64_t now) {   // (now: now_ms, for the handle's release)
  const uint64_t clock = strike_clock_ms();
  if (clock != g_strike_swept) {   // (once a frame: the clock moves with the frames)
    g_strike_swept = clock;
    for (uint32_t i = 0; i < g_strikes.n; i++) {
      StrikeSlot& s = g_strikes[i];
      if (!s.used || clock <= s.until_ms) continue;
      handle_release(g_handles, s.h, now);
      strike_slot_free(i);
    }
  }
#ifndef HOD_FORK_HOST
  int live = 0;
  for (const StrikeSlot& s : g_strikes) live += s.used && s.mod == mod;
  if (live >= kStrikesPerMod) return -1;
#else
  (void)mod;
#endif
  while (g_strike_free < g_strikes.n && g_strikes[g_strike_free].used) g_strike_free++;
  if (g_strike_free < g_strikes.n) return (int)g_strike_free;
  if (g_strikes.n >= (uint32_t)kMaxStrikeSlots || !g_strikes.add()) return -1;
  return (int)g_strikes.n - 1;
}

// The thunks' check (any game thread): the strike behind a collider's tag is live for owner; its life in *life
static bool strike_live(uint32_t packed, uint32_t owner, float* life) {
  uint32_t slot = strike_slot_of(packed);
  AcquireSRWLockShared(&g_strike_lk);
  const StrikeSlot& s = strike_at(slot);
  bool ok = s.used && s.gen == (packed & kStrikeGenMask) && s.owner == owner && s.modp &&
            !s.modp->off.load(std::memory_order_relaxed);
  if (ok && life) *life = s.life;
  ReleaseSRWLockShared(&g_strike_lk);
  return ok;
}
static void strike_touch(uint32_t packed) {
  uint32_t slot = strike_slot_of(packed);
  AcquireSRWLockExclusive(&g_strike_lk);
  StrikeSlot& s = strike_at(slot);
  if (s.used && s.gen == (packed & kStrikeGenMask)) s.touched = true;
  ReleaseSRWLockExclusive(&g_strike_lk);
}
// v0.73: the status_seconds of the live strike behind a tag (its mod on), and that mod; false: none
static bool strike_status_of(uint32_t packed, float* seconds, const Mod** mod) {
  uint32_t slot = strike_slot_of(packed);
  AcquireSRWLockShared(&g_strike_lk);
  const StrikeSlot& s = strike_at(slot);
  bool ok = s.used && s.gen == (packed & kStrikeGenMask) && s.status_s > 0 && s.modp &&
            !s.modp->off.load(std::memory_order_relaxed);
  if (ok) *seconds = s.status_s, *mod = s.modp;
  ReleaseSRWLockShared(&g_strike_lk);
  return ok;
}
// The handle of the strike behind a tag, or 0 (the hit event's 5th argument)
static uint64_t strike_handle_of(uint32_t packed) {
  uint32_t slot = strike_slot_of(packed);
  AcquireSRWLockShared(&g_strike_lk);
  const StrikeSlot& s = strike_at(slot);
  uint64_t h = s.used && s.gen == (packed & kStrikeGenMask) ? s.h : 0;
  ReleaseSRWLockShared(&g_strike_lk);
  return h;
}
// stage_start / stage_end: every strike goes (their colliders die at their next prepare)
static void strikes_clear() {
  uint64_t now = now_ms();
  AcquireSRWLockExclusive(&g_strike_lk);
  for (StrikeSlot& s : g_strikes)
    if (s.used) handle_release(g_handles, s.h, now), s.used = false;
  g_strike_free = 0;
  ReleaseSRWLockExclusive(&g_strike_lk);
}

// The whole strike after phase 1: owner check, a slot and its handle, the game's colliders. Returns the handle or 0
static uint64_t strike_now(Mod& m, uint64_t ph, StrikeReq r, uint64_t target_h = 0) {
  if (target_h && !(r.target = enemy_guest(target_h))) return 0;   // (G11: a stale target makes no strike)
  int32_t owner = -1;
  uint32_t g = player_guest(ph, &owner);
  double local = 0, alive = 0;
  if (!g || !game_field(g, PF_LOCAL, &local) || (local != 1 && !r.ally) || !game_field(g, PF_ALIVE, &alive) ||
      alive != 1)   // (G5: an ally strike for a remote owner too, the replay that heals this machine's player)
    return 0;
  ThreadState* t = ts();
  if (!g_game.strike || !t->game_ctx || !t->game_base || t->broken) return 0;
  uint64_t now = now_ms();
  AcquireSRWLockExclusive(&g_strike_lk);
  int slot = strike_slot_take(m.index, now);
  uint64_t h = 0;
  if (slot >= 0) {
    StrikeSlot& s = g_strikes[slot];
    s.gen = (s.gen + 1) & kStrikeGenMask;
    if (!s.gen) s.gen = 1;
    r.packed = strike_packed((uint32_t)slot, s.gen);
    h = handle_make(g_handles, K_STRIKE, m.index, owner, r.packed, now);
    if (h) {
      s.used = true, s.touched = false, s.mod = m.index, s.modp = &m, s.owner = g, s.h = h, s.life = r.life;
      s.status_s = r.status_s;
      s.until_ms = strike_clock_ms() + (uint64_t)(r.life * 1000) + 100;   // (a margin: the thunks age it by the game's dt)
    }
  }
  ReleaseSRWLockExclusive(&g_strike_lk);
  if (slot < 0) mod_limit(m, LIM_STRIKES, kStrikesPerMod == INT32_MAX ? "strikes: no memory for more: later strikes refused"
                                                       : "strikes: 768 live per mod (2048 for all mods): later strikes refused");
  if (!h) return 0;
  r.owner = g;
  void* ctx = t->game_ctx;
  t->game_ctx = nullptr;   // (as game_call: no hook in the call reuses this context)
  int n = g_game.strike(ctx, t->game_base, r);
  t->game_ctx = ctx;
  if (n > 0) return h;
  AcquireSRWLockExclusive(&g_strike_lk);
  StrikeSlot& s = g_strikes[slot];
  if (s.used && s.h == h) strike_slot_free((uint32_t)slot);
  ReleaseSRWLockExclusive(&g_strike_lk);
  handle_release(g_handles, h, now);
  return 0;
}
static bool strike_touched_now(uint64_t h) {
  HandleSlot hs;
  if (!handle_get(g_handles, h, K_STRIKE, &hs)) return false;
  uint32_t slot = strike_slot_of((uint32_t)hs.ref);
  AcquireSRWLockShared(&g_strike_lk);
  const StrikeSlot& s = strike_at(slot);
  bool v = s.used && s.h == h && s.touched;
  ReleaseSRWLockShared(&g_strike_lk);
  return v;
}

// Phase 1 of hod.strike: the table's fields
static double strike_num(lua_State* L, const char* k, double def, double lo, double hi, bool required) {
  int t = lua_getfield(L, 1, k);
  double v = def;
  if (t == LUA_TNIL) {
    if (required) luaL_error(L, "hod.strike: %s is required", k);
  } else {
    int isnum = 0;
    v = lua_tonumberx(L, -1, &isnum);
    if (!isnum || !(v >= lo && v <= hi)) {
      char msg[128];   // (lua_pushfstring has no %g)
      snprintf(msg, sizeof msg, "hod.strike: %s must be a number from %g to %g", k, lo, hi);
      luaL_error(L, "%s", msg);
    }
  }
  lua_pop(L, 1);
  return v;
}
static int api_strike(lua_State* L) {
  luaL_checktype(L, 1, LUA_TTABLE);
  lua_pushnil(L);
  while (lua_next(L, 1)) {   // (only known names: a typo is an error)
    static const char* const kKeys[] = {"owner", "x", "y", "hw", "hh", "power", "elements", "repeat", "key", "life",
                                        "regions", "target", "min_y", "team", "status_seconds"};
    bool known = false;
    if (lua_type(L, -2) == LUA_TSTRING)
      for (const char* k : kKeys) known = known || !strcmp(k, lua_tostring(L, -2));
    if (!known) return luaL_error(L, "hod.strike: unknown field '%s'", lua_type(L, -2) == LUA_TSTRING ? lua_tostring(L, -2) : "?");
    lua_pop(L, 1);
  }
  lua_getfield(L, 1, "owner");
  uint64_t ph = lm_to_handle(L, -1, K_PLAYER);
  lua_pop(L, 1);
  if (!ph) return luaL_error(L, "hod.strike: owner must be a player");
  StrikeReq r = {};
  if (lua_getfield(L, 1, "team") != LUA_TNIL) {   // (G5)
    const char* t = lua_type(L, -1) == LUA_TSTRING ? lua_tostring(L, -1) : "";
    if (!strcmp(t, "ally")) r.ally = true;
    else if (strcmp(t, "player")) return luaL_error(L, "hod.strike: team must be \"player\" or \"ally\"");
  }
  lua_pop(L, 1);
  r.x = (float)strike_num(L, "x", 0, -1e7, 1e7, true);
  r.y = (float)strike_num(L, "y", 0, -1e7, 1e7, true);
  r.hw = (int32_t)std::ceil(strike_num(L, "hw", 0, 1, 4096, true));
  r.hh = (int32_t)std::ceil(strike_num(L, "hh", 0, 1, 4096, true));
  r.power = r.ally ? (float)strike_num(L, "power", 0, -1e6, -1e-6, true) : (float)strike_num(L, "power", 0, 1e-6, 1e6, true);
  r.repeat = (float)strike_num(L, "repeat", 1, 0, 2, false);
  r.life = (float)strike_num(L, "life", 0.12, 0.01, 0.5, false);
  double key = strike_num(L, "key", -1, 0, kStrikeKeyMax, false);
  if (key != -1 && key != std::floor(key)) return luaL_error(L, "hod.strike: key must be a whole number from 0 to 127");
  r.key = (int32_t)key;
  lua_getfield(L, 1, "elements");
  r.elements = bits_arg(L, -1, kElementMask | kStatusMask, "hod.strike: elements");
  lua_pop(L, 1);
  lua_getfield(L, 1, "regions");
  r.regions = lua_toboolean(L, -1);
  lua_pop(L, 1);
  uint64_t th = 0;   // (G11)
  if (lua_getfield(L, 1, "target") != LUA_TNIL && r.ally) return luaL_error(L, "hod.strike: an ally strike can't have a target");
  if (lua_type(L, -1) != LUA_TNIL && !(th = lm_to_handle(L, -1, K_ENEMY)))
    return luaL_error(L, "hod.strike: target must be an enemy");
  lua_pop(L, 1);
  if (lua_getfield(L, 1, "min_y") != LUA_TNIL && !th) return luaL_error(L, "hod.strike: min_y needs a target");
  lua_pop(L, 1);
  if (th) r.min_y = (float)strike_num(L, "min_y", -INFINITY, -1e7, 1e7, false);
  if (th && r.regions) return luaL_error(L, "hod.strike: target and regions can't be used together");
  if (r.ally && r.elements) return luaL_error(L, "hod.strike: an ally strike has no elements");
  r.status_s = (float)strike_num(L, "status_seconds", 0, kStatusSecondsMin, kStatusSecondsMaxStrike, false);   // (v0.73)
  if (r.status_s > 0 && !(r.elements & 0x8000))
    return luaL_error(L, "hod.strike: status_seconds needs the stone element in elements (hod.elements.stone)");
  lm_charge(L, kGameCallCost * 4);
  uint64_t h = strike_now(*lm_of(L)->mod, ph, r, th);   // (phase 2: game calls, no engine section across them)
  if (h) lm_push_handle(L, h);
  else lua_pushnil(L);
  return 1;
}
static int api_strike_touched(lua_State* L) {
  uint64_t h = lm_to_handle(L, 1, K_STRIKE);   // (anything else, a stale strike too: false)
  lm_charge(L, kGetCost);
  lua_pushboolean(L, h && strike_touched_now(h));
  return 1;
}

static int api_guard_box(lua_State* L) {
  uint64_t h = lm_to_handle(L, 1, K_PLAYER);
  if (!h) return luaL_error(L, "hod.guard_box: the argument must be a player");
  lm_charge(L, kGetCost * 2);
  uint32_t g = player_guest(h);
  double bd[4];
  uint8_t* base = game_read_base();
  if (!g || !base || !g_game.guard_box || !g_game.guard_box(base, g, bd)) {
    lua_pushnil(L);
    return 1;
  }
  for (double v : bd) lua_pushnumber(L, v);
  return 4;
}
// Phase 2 of nearest_enemy: the bridge's answer as an enemy handle (made if the engine hasn't one yet)
static uint64_t nearest_now(double x, double y, double r, double* ex, double* ey) {
  uint32_t g = 0;
  uint8_t* base = game_read_base();
  if (!base || !g_game.nearest_enemy || !g_game.nearest_enemy(base, x, y, r, &g, ex, ey) || !g) return 0;
  return obj_get(g, K_ENEMY);
}
static int api_nearest_enemy(lua_State* L) {
  double x, y;
  xy_args(L, "hod.nearest_enemy", &x, &y);
  int isnum = 0;
  double r = lua_tonumberx(L, 3, &isnum);
  if (!isnum || !(r > 0 && r <= 2000)) return luaL_error(L, "hod.nearest_enemy: r must be above 0, at most 2000");
  lm_charge(L, kGetCost * 8);
  double ex = 0, ey = 0;
  bh_engine_enter(L);
  uint64_t h = nearest_now(x, y, r, &ex, &ey);
  bh_engine_leave(L);
  if (!h) {
    lua_pushnil(L);
    return 1;
  }
  lm_push_handle(L, h);
  lua_pushnumber(L, ex);
  lua_pushnumber(L, ey);
  return 3;
}

// --- Familiars G3 (hod.enemy_boxes) and G5 (hod.owned) ---------------------------------------------------------------
static double box_num(lua_State* L, const char* k, double lo, double hi) {
  int isnum = 0;
  lua_getfield(L, 1, k);
  double v = lua_tonumberx(L, -1, &isnum);
  lua_pop(L, 1);
  if (!isnum || !(v >= lo && v <= hi)) {
    char msg[128];
    snprintf(msg, sizeof msg, "hod.enemy_boxes: %s must be a number from %g to %g", k, lo, hi);
    luaL_error(L, "%s", msg);
  }
  return v;
}
// Phase 2 of enemy_boxes: the bridge's boxes. Their enemies' handles are made if the engine hasn't one yet; 0: it could not
// be made
static int boxes_now(double x, double y, double hw, double hh, uint64_t eh, EnemyBox* got, int max) {
  uint32_t only = eh ? enemy_guest(eh) : 0;
  uint8_t* base = game_read_base();
  if ((eh && !only) || !base || !g_game.enemy_boxes) return 0;
  int n = g_game.enemy_boxes(base, x, y, hw, hh, only, got, max);
  return n < 0 ? 0 : n > max ? max : n;
}
// Whether the room for n boxes was too small for all there are, and the next room to try (at most `most`)
static bool boxes_more(int n, int most, int* room) {
#ifdef HOD_FORK_HOST
  if (n < *room || *room >= most) return false;
  *room = *room > most / 4 ? most : *room * 4;
  return true;
#else
  (void)n, (void)most, (void)room;
  return false;
#endif
}
static const char* box_kind_name(uint8_t k) { return k == 1 ? "rect" : k == 2 ? "circle" : "quad"; }
static int api_enemy_boxes(lua_State* L) {
  luaL_checktype(L, 1, LUA_TTABLE);
  lua_pushnil(L);
  while (lua_next(L, 1)) {   // (only known names: a typo is an error)
    static const char* const kKeys[] = {"x", "y", "hw", "hh", "enemy"};
    bool known = false;
    if (lua_type(L, -2) == LUA_TSTRING)
      for (const char* k : kKeys) known = known || !strcmp(k, lua_tostring(L, -2));
    if (!known)
      return luaL_error(L, "hod.enemy_boxes: unknown field '%s'", lua_type(L, -2) == LUA_TSTRING ? lua_tostring(L, -2) : "?");
    lua_pop(L, 1);
  }
  double x = box_num(L, "x", -1e7, 1e7), y = box_num(L, "y", -1e7, 1e7);
  double hw = box_num(L, "hw", 0, 4096), hh = box_num(L, "hh", 0, 4096);
  uint64_t eh = 0;
  if (lua_getfield(L, 1, "enemy") != LUA_TNIL && !(eh = lm_to_handle(L, -1, K_ENEMY)))
    return luaL_error(L, "hod.enemy_boxes: enemy must be an enemy");
  lua_pop(L, 1);
  lm_charge(L, kGetCost * 4);
  int n = 0, room = kMaxEnemyBoxes;
  EnemyBox few[kMaxEnemyBoxes], *got = few;
  uint64_t few_h[kMaxEnemyBoxes], *hs = few_h;
  for (bool more = true; more;) {   // (more than the stack has room for: userdata, so a raise loses nothing)
    if (room > kMaxEnemyBoxes) lua_settop(L, 1), got = (EnemyBox*)lua_newuserdatauv(L, sizeof(EnemyBox) * (size_t)room, 0);
    bh_engine_enter(L);
    n = boxes_now(x, y, hw, hh, eh, got, room);
    bh_engine_leave(L);
    more = boxes_more(n, INT32_MAX / 2, &room);
  }
  lm_charge(L, kGetCost * 2 * n);
  if (n > kMaxEnemyBoxes) hs = (uint64_t*)lua_newuserdatauv(L, sizeof(uint64_t) * (size_t)n, 0);
  bh_engine_enter(L);
  for (int i = 0; i < n; i++) hs[i] = got[i].enemy ? obj_get(got[i].enemy, K_ENEMY) : 0;
  bh_engine_leave(L);
  lua_createtable(L, n, 0);
  int k = 0;
  for (int i = 0; i < n; i++) {
    if (!hs[i]) continue;
    const EnemyBox& e = got[i];
    lua_createtable(L, 0, 8);
    lm_push_handle(L, hs[i]);
    lua_setfield(L, -2, "enemy");
    lua_pushnumber(L, e.x0), lua_setfield(L, -2, "x0");
    lua_pushnumber(L, e.y0), lua_setfield(L, -2, "y0");
    lua_pushnumber(L, e.x1), lua_setfield(L, -2, "x1");
    lua_pushnumber(L, e.y1), lua_setfield(L, -2, "y1");
    lua_pushstring(L, box_kind_name(e.kind)), lua_setfield(L, -2, "kind");
    lua_pushboolean(L, e.guard), lua_setfield(L, -2, "guard");
    lua_pushinteger(L, e.part), lua_setfield(L, -2, "part");
    lua_rawseti(L, -2, ++k);
  }
  return 1;
}
// hod.owned: p this machine's player (nil otherwise: a remote player's save isn't here); the count, or nil when the
// item does not exist or no save model is there yet. p nil (Dana's request, 2026-12-04): this machine's save itself,
// with no player (the inventory is one for every character; the menus before a stage have no player to name)
static int owned_now(uint64_t ph, int type, int index) {
  uint8_t* base = game_read_base();
  if (!base || !g_game.owned) return -1;
  if (ph) {
    uint32_t g = player_guest(ph);
    double local = 0;
    if (!g || !game_field(g, PF_LOCAL, &local) || local != 1) return -1;
  }
#ifdef HOD_FORK_HOST   // (OpenHoD: a mod's extension item, or a (kind, index) past the stock range: the fork's store)
  int ext = ::bhfork::owned_ext(type, index);
  if (ext != -2) return ext;
#endif
  return g_game.owned(base, type, index);
}
#ifdef HOD_FORK_HOST
// api 2: hod.owned(p | nil, item) -> copies or nil
static int api2_owned(lua_State* L) {
  const char* fn = "hod.owned";
  uint64_t ph = 0;
  if (!lua_isnil(L, 1) && !(ph = lm_to_handle(L, 1, K_PLAYER)))
    return luaL_error(L, "%s: the first argument must be a player or nil (this machine's save)", fn);
  const uint32_t id = lua_item_id(L, 2, fn);
  lm_charge(L, kGetCost * 2 + kValueCost);
  const int n = owned_now(ph, -1, (int)id);
  if (n < 0) lua_pushnil(L);
  else lua_pushinteger(L, n);
  return 1;
}
#endif
static int api_owned(lua_State* L) {
#ifdef HOD_FORK_HOST
  if (lua_api2(L)) return api2_owned(L);
#endif
  uint64_t ph = 0;
  if (!lua_isnil(L, 1) && !(ph = lm_to_handle(L, 1, K_PLAYER)))
    return luaL_error(L, "hod.owned: the first argument must be a player or nil (this machine's save)");
  int type = -1, isint = 0;
  lua_Integer index = 0;
  if (lua_gettop(L) >= 3) {   // (p, kind, index)
    if (!(type = item_kind_of(L, 2))) return luaL_error(L, "hod.owned: kind must be 1..15 or a name in hod.item_kinds");
    index = lua_tointegerx(L, 3, &isint);
    if (!isint || index < 0 || index > 0xFFFF) return luaL_error(L, "hod.owned: index must be an integer from 0 to 65535");
  } else {   // (p, item id)
    index = lua_tointegerx(L, 2, &isint);
    if (!isint || !item_id_ok(index, 1))
      return luaL_error(L, "hod.owned: item must be an item id from 1 to 8330%s", kItemIdMore);
  }
  lm_charge(L, kGetCost * 2);
  int n = owned_now(ph, type, (int)index);
  if (n < 0) lua_pushnil(L);
  else lua_pushinteger(L, n);
  return 1;
}
// hod.saved_equip(character, slot) -> item or nil (Dana's request, 2026-12-04): character 1..16's equipment slot 0..14 as
// this machine's save holds it (0 an empty slot), any time, no player needed (the menus before a stage, where the
// `menu` event names none; a host character's number is its `characters` data file's `id`); nil before the game
// object is made. The live player's own slots stay `hod.get(p, "equip.N")`.
#ifdef HOD_FORK_HOST
// api 2: hod.saved_equip(who, slot) -> item or nil. who: a player, a character value or a name; slot: a name or 0..14. nil:
// an empty slot, a character that isn't there now, or no game object yet
static int64_t saved_item_now(int character, int slot) {
  uint8_t* base = game_read_base();
  return character && base && g_game.saved_equip ? g_game.saved_equip(base, character, slot) : -1;
}
static int api2_saved_equip(lua_State* L) {
  const char* fn = "hod.saved_equip";
  const int character = lua_who(L, 1, fn), slot = lua_slot(L, 2, fn);
  lm_charge(L, kGetCost + kValueCost);
  lm_push_handle(L, item_value_of_id(saved_item_now(character, slot)));
  return 1;
}
#endif
static int api_saved_equip(lua_State* L) {
#ifdef HOD_FORK_HOST
  if (lua_api2(L)) return api2_saved_equip(L);
#endif
  int isint = 0, isint2 = 0;
  lua_Integer character = lua_tointegerx(L, 1, &isint), slot = lua_tointegerx(L, 2, &isint2);
  if (!isint || !char_num_ok(character, 16))
    return luaL_error(L, "hod.saved_equip: character must be 1..16" BH_OR_MOD_CHAR);
  if (!isint2 || slot < 0 || slot > 14) return luaL_error(L, "hod.saved_equip: slot must be 0..14");
  lm_charge(L, kGetCost);
  uint8_t* base = game_read_base();
  int64_t item = base && g_game.saved_equip ? g_game.saved_equip(base, (int)character, (int)slot) : -1;
  if (item < 0) lua_pushnil(L);
  else lua_pushinteger(L, (lua_Integer)item);
  return 1;
}
// hod.mastery(who, kind, index) -> points or nil (v0.69): the mastery points this machine's save holds for skill
// (kind, index). who: this machine's player (its character id, p.character) or a character number 1..16 (no player
// needed, as hod.saved_equip). kind: a kind the game's mastery counts (subweapon, glyph, spirit, beast; they share the
// character's 50 words, by the skill's index within its item kind). nil: a remote player (its save isn't here), an
// unreadable character id, index 50 or more (no save word; OpenHoD: the fork's store answers those and a mod skill's
// points, bh_itemext.h), or no game object yet. Plain reads, any time.
static int64_t mastery_now(uint64_t ph, int character, int gk, int index) {
  uint8_t* base = game_read_base();
  if (!base || !g_game.saved_mastery) return -1;
  if (ph) {
    uint32_t g = player_guest(ph);
    double local = 0, ch = 0;
    if (!g || !game_field(g, PF_LOCAL, &local) || local != 1 || !game_field(g, PF_CHARACTER, &ch)) return -1;
    if (!char_num_ok((int64_t)ch, 16)) return -1;
    character = (int)ch;
  }
#ifdef HOD_FORK_HOST   // (OpenHoD: a mod skill's points, or an index of 50 or more, in the fork's store: bh_itemext.h)
  int64_t ext = ::bhfork::mastery_ext(character, gk, index);
  if (ext != -2) return ext;
#else
  (void)gk;
#endif
  return g_game.saved_mastery(base, character, index);
}
#ifdef HOD_FORK_HOST
// api 2: hod.mastery(who, item) -> points or nil. who: this machine's player, a character value or a name
static int api2_mastery(lua_State* L) {
  const char* fn = "hod.mastery";
  const uint64_t ph = lm_to_handle(L, 1, K_PLAYER);
  const int character = ph ? 0 : lua_who(L, 1, fn);
  const bhfork::ItemArg item = lua_item(L, 2, fn);
  const int gk = bhfork::game_kind_of_type(item.type);
  if (!game_mastery_kind(gk)) return luaL_error(L, "%s: that kind earns no mastery (subweapon, glyph, spirit, beast)", fn);
  lm_charge(L, kGetCost * 2 + kValueCost);
  const int64_t v = ph || character ? mastery_now(ph, character, gk, (int)item.index) : -1;
  if (v < 0) lua_pushnil(L);
  else lua_pushinteger(L, (lua_Integer)v);
  return 1;
}
#endif
static int api_mastery(lua_State* L) {
#ifdef HOD_FORK_HOST
  if (lua_api2(L)) return api2_mastery(L);
#endif
  const char* fn = "hod.mastery";
  uint64_t ph = 0;
  int character = 0;
  if (lua_type(L, 1) == LUA_TNUMBER) {
    int isint = 0;
    lua_Integer c = lua_tointegerx(L, 1, &isint);
    if (!isint || !char_num_ok(c, 16)) return luaL_error(L, "%s: character must be 1..16" BH_OR_MOD_CHAR, fn);
    character = (int)c;
  } else if (!(ph = lm_to_handle(L, 1, K_PLAYER))) {
    return luaL_error(L, "%s: the first argument must be a player or a character number 1..16", fn);
  }
  int gk = skill_kind_arg(L, 2, fn);
  if (!game_mastery_kind(gk)) return luaL_error(L, "%s: that kind earns no mastery (subweapon, glyph, spirit, beast)", fn);
  int32_t index = int_arg(L, 3, 0, 65535, fn, "index");
  lm_charge(L, kGetCost * 2);
  int64_t v = mastery_now(ph, character, gk, index);
  if (v < 0) lua_pushnil(L);
  else lua_pushinteger(L, (lua_Integer)v);
  return 1;
}

// --- WebAssembly ----------------------------------------------------------------------------------------------------------
// strike and strike_ex (v0.73: status_seconds, 0 none) share this; nullptr: made, else the trap's text
static const char* wstrike_common(IM3Runtime runtime, int32_t wh, double x, double y, double hw, double hh, double power,
                                  int32_t elements, double rep, int32_t key, double life, int32_t regions, double status,
                                  bool ex, int32_t* out) {
  *out = 0;
  bool ally = power < 0;   // (G5: a negative power is an ally strike, no elements)
  if (!(x >= -1e7 && x <= 1e7 && y >= -1e7 && y <= 1e7 && hw >= 1 && hw <= 4096 && hh >= 1 && hh <= 4096 &&
        (ally ? power >= -1e6 && power <= -1e-6 && elements == 0 : power > 0 && power <= 1e6) && rep >= 0 &&
        rep <= 2 && key >= -1 && key <= kStrikeKeyMax && life >= 0.01 && life <= 0.5 && elements >= 0 && elements <= 0xFFE0 &&
        !(elements & 0x1F)))
    return ex ? "hod.strike_ex: an argument out of range" : "hod.strike: an argument out of range";
  if (!(status == 0 || (status >= kStatusSecondsMin && status <= kStatusSecondsMaxStrike && (elements & 0x8000))))
    return "hod.strike_ex: status_seconds is 0 or 0.1-3600 with the stone element";
  if (!wh) return ex ? "hod.strike_ex: the first argument must be a player" : "hod.strike: the first argument must be a player";
  uint64_t ph = wg_player(wh);
  if (!ph) return nullptr;
  if (!wm_pay(runtime, kGameCallCost * 4)) return wm_pay_trap(runtime);
  StrikeReq r = {};
  r.x = (float)x, r.y = (float)y, r.hw = (int32_t)std::ceil(hw), r.hh = (int32_t)std::ceil(hh), r.power = (float)power;
  r.elements = (uint32_t)elements, r.repeat = (float)rep, r.key = key, r.life = (float)life, r.regions = regions != 0;
  r.ally = ally, r.status_s = (float)status;
  uint64_t h = strike_now(*((WasmMod*)m3_GetUserData(runtime))->mod, ph, r);
  *out = h ? wasm_handle(h) : 0;
  return nullptr;
}
m3ApiRawFunction(wapi_strike) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArg(double, x);
  m3ApiGetArg(double, y);
  m3ApiGetArg(double, hw);
  m3ApiGetArg(double, hh);
  m3ApiGetArg(double, power);
  m3ApiGetArg(int32_t, elements);
  m3ApiGetArg(double, rep);
  m3ApiGetArg(int32_t, key);
  m3ApiGetArg(double, life);
  m3ApiGetArg(int32_t, regions);
  int32_t out = 0;
  if (const char* t = wstrike_common(runtime, wh, x, y, hw, hh, power, elements, rep, key, life, regions, 0, false, &out))
    m3ApiTrap(t);
  m3ApiReturn(out);
}
m3ApiRawFunction(wapi_strike_ex) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArg(double, x);
  m3ApiGetArg(double, y);
  m3ApiGetArg(double, hw);
  m3ApiGetArg(double, hh);
  m3ApiGetArg(double, power);
  m3ApiGetArg(int32_t, elements);
  m3ApiGetArg(double, rep);
  m3ApiGetArg(int32_t, key);
  m3ApiGetArg(double, life);
  m3ApiGetArg(int32_t, regions);
  m3ApiGetArg(double, status);
  int32_t out = 0;
  if (const char* t = wstrike_common(runtime, wh, x, y, hw, hh, power, elements, rep, key, life, regions, status,
                                     true, &out))
    m3ApiTrap(t);
  m3ApiReturn(out);
}
m3ApiRawFunction(wapi_strike_touched) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  if (!wm_pay(runtime, kGetCost)) m3ApiTrap(wm_pay_trap(runtime));
  uint64_t h = wh ? handle_of_wasm(wh) : 0;
  if (h && handle_kind(h) != K_STRIKE) h = 0;
  m3ApiReturn(h && strike_touched_now(h) ? 1 : 0);
}
m3ApiRawFunction(wapi_guard_box) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArgMem(double*, dst);
  m3ApiCheckMem(dst, 32);
  if (!wh) m3ApiTrap("hod.guard_box: the first argument must be a player");
  if (!wm_pay(runtime, kGetCost * 2)) m3ApiTrap(wm_pay_trap(runtime));
  uint64_t h = wg_player(wh);
  uint32_t g = h ? player_guest(h) : 0;
  double bd[4];
  uint8_t* base = game_read_base();
  if (!g || !base || !g_game.guard_box || !g_game.guard_box(base, g, bd)) m3ApiReturn(0);
  memcpy(dst, bd, 32);
  m3ApiReturn(1);
}
m3ApiRawFunction(wapi_nearest_enemy) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(double, x);
  m3ApiGetArg(double, y);
  m3ApiGetArg(double, r);
  m3ApiGetArgMem(double*, dst);
  m3ApiCheckMem(dst, 16);
  if (!(r > 0 && r <= 2000) || !std::isfinite(x) || !std::isfinite(y)) m3ApiTrap("hod.nearest_enemy: bad arguments");
  if (!wm_pay(runtime, kGetCost * 8)) m3ApiTrap(wm_pay_trap(runtime));
  double e[2] = {0, 0};
  uint64_t h = nearest_now(x, y, r, &e[0], &e[1]);
  if (!h) m3ApiReturn(0);
  memcpy(dst, e, 16);
  m3ApiReturn(wasm_handle(h));
}
// G11: strike with a target (enemy != 0; min_y -inf for none)
m3ApiRawFunction(wapi_strike_target) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArg(double, x);
  m3ApiGetArg(double, y);
  m3ApiGetArg(double, hw);
  m3ApiGetArg(double, hh);
  m3ApiGetArg(double, power);
  m3ApiGetArg(int32_t, elements);
  m3ApiGetArg(double, rep);
  m3ApiGetArg(int32_t, key);
  m3ApiGetArg(double, life);
  m3ApiGetArg(int32_t, we);
  m3ApiGetArg(double, min_y);
  if (!(x >= -1e7 && x <= 1e7 && y >= -1e7 && y <= 1e7 && hw >= 1 && hw <= 4096 && hh >= 1 && hh <= 4096 &&
        power > 0 && power <= 1e6 && rep >= 0 && rep <= 2 && key >= -1 && key <= kStrikeKeyMax && life >= 0.01 && life <= 0.5 &&
        elements >= 0 && elements <= 0xFFE0 && !(elements & 0x1F) && min_y <= 1e7 &&
        (min_y >= -1e7 || min_y == -INFINITY)))
    m3ApiTrap("hod.strike_target: an argument out of range");
  if (!wh) m3ApiTrap("hod.strike_target: the first argument must be a player");
  uint64_t eh = we ? handle_of_wasm(we) : 0;
  if (!we || (eh && handle_kind(eh) != K_ENEMY)) m3ApiTrap("hod.strike_target: the target must be an enemy");
  uint64_t ph = wg_player(wh);
  if (!ph || !eh) m3ApiReturn(0);
  if (!wm_pay(runtime, kGameCallCost * 4)) m3ApiTrap(wm_pay_trap(runtime));
  StrikeReq r = {};
  r.x = (float)x, r.y = (float)y, r.hw = (int32_t)std::ceil(hw), r.hh = (int32_t)std::ceil(hh), r.power = (float)power;
  r.elements = (uint32_t)elements, r.repeat = (float)rep, r.key = key, r.life = (float)life, r.min_y = (float)min_y;
  uint64_t h = strike_now(*((WasmMod*)m3_GetUserData(runtime))->mod, ph, r, eh);
  m3ApiReturn(h ? wasm_handle(h) : 0);
}
// G3: enemy_boxes(f64 x, y, hw, hh, i32 enemy (0 any), f64* dst, i32 max) -> i32 count; 8 values a box: enemy handle,
// x0, y0, x1, y1, kind (1 rect, 2 circle, 3 quad), guard (1/0), part
m3ApiRawFunction(wapi_enemy_boxes) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(double, x);
  m3ApiGetArg(double, y);
  m3ApiGetArg(double, hw);
  m3ApiGetArg(double, hh);
  m3ApiGetArg(int32_t, we);
  m3ApiGetArgMem(double*, dst);
  m3ApiGetArg(int32_t, max);
  if (!(x >= -1e7 && x <= 1e7 && y >= -1e7 && y <= 1e7 && hw >= 0 && hw <= 4096 && hh >= 0 && hh <= 4096 && max >= 0))
    m3ApiTrap("hod.enemy_boxes: bad arguments");
#ifndef HOD_FORK_HOST
  if (max > kMaxEnemyBoxes) m3ApiTrap("hod.enemy_boxes: bad arguments");
#endif
  if (max) m3ApiCheckMem(dst, (size_t)max * 64);
  uint64_t eh = we ? handle_of_wasm(we) : 0;
  if (eh && handle_kind(eh) != K_ENEMY) m3ApiTrap("hod.enemy_boxes: enemy must be an enemy");
  if (!wm_pay(runtime, kGetCost * 4)) m3ApiTrap(wm_pay_trap(runtime));
  if ((we && !eh) || !max) m3ApiReturn(0);
  // (all there are, not `max`: a box whose enemy has no handle doesn't count toward it)
  struct Room {
    EnemyBox few[kMaxEnemyBoxes];
    EnemyBox* more = nullptr;
    ~Room() { free(more); }
  } r;
  EnemyBox* got = r.few;
  int n = 0, room = kMaxEnemyBoxes, k = 0;
  for (bool again = true; again;) {
    n = boxes_now(x, y, hw, hh, eh, got, room);
    if (n >= max && room >= max) break;
    const int had = room;
    again = boxes_more(n, INT32_MAX / 2, &room);
    if (!again) break;
    EnemyBox* p = (EnemyBox*)malloc(sizeof(EnemyBox) * (size_t)room);
    if (!p) {   // (no memory: those nearest the point)
      n = had;
      break;
    }
    free(r.more);
    got = r.more = p;
  }
  if (!wm_pay(runtime, kGetCost * 2 * (std::min)(n, max))) m3ApiTrap(wm_pay_trap(runtime));
  for (int i = 0; i < n && k < max; i++) {
    const uint64_t h = got[i].enemy ? obj_get(got[i].enemy, K_ENEMY) : 0;
    if (!h) continue;
    double v[8] = {(double)wasm_handle(h), got[i].x0, got[i].y0, got[i].x1, got[i].y1, (double)got[i].kind,
                   (double)got[i].guard, (double)got[i].part};
    memcpy(dst + 8 * k++, v, sizeof v);
  }
  m3ApiReturn(k);
}
// G5: owned(p, kind, index) -> i32: kind 1..15 and its index, or kind -1 and the item id; -1 nil
m3ApiRawFunction(wapi_owned) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArg(int32_t, kind);
  m3ApiGetArg(int32_t, index);
#ifdef HOD_FORK_HOST
  if (wasm_api2(runtime)) {   // (api 2: owned(p or 0, item value, 0))
    bhfork::ItemArg item;
    BH_WITEM("hod.owned", kind, item);
    if (!wm_pay(runtime, kGetCost * 2 + kValueCost)) m3ApiTrap(wm_pay_trap(runtime));
    const uint64_t p2 = wh ? wg_player(wh) : 0;
    m3ApiReturn(wh && !p2 ? -1 : owned_now(p2, -1, (int)item.id));
  }
#endif
  if (kind == -1 ? !item_id_ok(index, 1) : !(kind >= 1 && kind <= 15 && index >= 0 && index <= 0xFFFF))
    m3ApiTrap("hod.owned: bad kind or index");
  if (!wm_pay(runtime, kGetCost * 2)) m3ApiTrap(wm_pay_trap(runtime));
  if (!wh) m3ApiReturn(owned_now(0, kind, index));   // (p 0: this machine's save, no player; Dana's request 2026-12-04)
  uint64_t ph = wg_player(wh);
  m3ApiReturn(ph ? owned_now(ph, kind, index) : -1);
}
// saved_equip(character, slot) -> i32: the item in character 1..16's slot 0..14 in this machine's save; -1 nil
m3ApiRawFunction(wapi_saved_equip) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, character);
  m3ApiGetArg(int32_t, slot);
#ifdef HOD_FORK_HOST   // (api 2: a character value -> an item value, 0 for Lua's nil)
  if (wasm_api2(runtime)) {
    int place = 0;
    BH_WCHAR("hod.saved_equip", character, place);
    if (slot < 0 || slot >= kSlots) m3ApiTrap("hod.saved_equip: slot 0..14");
    if (!wm_pay(runtime, kGetCost + kValueCost)) m3ApiTrap(wm_pay_trap(runtime));
    m3ApiReturn(value_to_wasm(item_value_of_id(saved_item_now(bhfork::char_id_of_place(place), slot))));
  }
#endif
  if (!char_num_ok(character, 16) || slot < 0 || slot > 14)
    m3ApiTrap("hod.saved_equip: character 1..16" BH_OR_MOD_CHAR ", slot 0..14");
  if (!wm_pay(runtime, kGetCost)) m3ApiTrap(wm_pay_trap(runtime));
  uint8_t* base = game_read_base();
  int64_t item = base && g_game.saved_equip ? g_game.saved_equip(base, character, slot) : -1;
  m3ApiReturn(item < 0 || item > 0x7FFFFFFF ? -1 : (int32_t)item);
}
// mastery(p, character, kind, index) -> i32 (v0.69): p a player (this machine's; character ignored), or p 0 and
// character 1..16; kind a cast kind that earns mastery (2, 6, 7, 8), index 0..65535; -1 nil (as Lua's)
m3ApiRawFunction(wapi_mastery) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArg(int32_t, character);
  m3ApiGetArg(int32_t, kind);
  m3ApiGetArg(int32_t, index);
#ifdef HOD_FORK_HOST   // (api 2: mastery(p, 0, item, 0) or mastery(0, character value, item, 0))
  if (wasm_api2(runtime)) {
    bhfork::ItemArg item;
    BH_WITEM("hod.mastery", kind, item);
    const int k2 = bhfork::game_kind_of_type(item.type);
    if (!game_mastery_kind(k2)) m3ApiTrap("hod.mastery: that kind earns no mastery (subweapon, glyph, spirit, beast)");
    int place = 0;
    if (!wh) BH_WCHAR("hod.mastery", character, place);
    if (!wm_pay(runtime, kGetCost * 2 + kValueCost)) m3ApiTrap(wm_pay_trap(runtime));
    const uint64_t player = wh ? wg_player(wh) : 0;
    const int id = wh ? 0 : bhfork::char_id_of_place(place);
    const int64_t points = player || id ? mastery_now(player, id, k2, (int)item.index) : -1;
    m3ApiReturn(points < 0 || points > 0x7FFFFFFF ? -1 : (int32_t)points);
  }
#endif
  int gk = wg_kind(kind);
  if (gk < 0 || !game_mastery_kind(gk)) m3ApiTrap("hod.mastery: kind must earn mastery (cast kind 2, 6, 7, 8)");
  if (index < 0 || index > 65535) m3ApiTrap("hod.mastery: index 0-65535");
  if (!wh && !char_num_ok(character, 16)) m3ApiTrap("hod.mastery: p 0 needs a character 1..16" BH_OR_MOD_CHAR);
  if (!wm_pay(runtime, kGetCost * 2)) m3ApiTrap(wm_pay_trap(runtime));
  uint64_t ph = wh ? wg_player(wh) : 0;
  if (wh && !ph) m3ApiReturn(-1);   // (stale)
  int64_t v = mastery_now(ph, character, gk, index);
  m3ApiReturn(v < 0 || v > 0x7FFFFFFF ? -1 : (int32_t)v);
}
