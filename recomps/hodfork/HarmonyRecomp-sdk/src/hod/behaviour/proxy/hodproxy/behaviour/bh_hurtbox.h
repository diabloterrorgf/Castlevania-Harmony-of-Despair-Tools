// bh_hurtbox.h: `hod.hurtbox` (spec "v0.48: hod.hurtbox"; plan work/api_plans_1206/HURTBOX_PLAN.md), included by
// bh_api.h inside namespace bh after bh_strike.h. Lua:
//   hod.hurtbox{owner = p, box = {l, t, r, b} [, crouch = {l, t, r, b}] [, mode = "replace" | "grow"]} -> handle or nil:
//     p's real hurt box (box 0, the one the game registers at 8244ADF0 -> 823C4C40, flags 0x80000008 | +0xB38) changed
//     where the game registers it (features.h behaviour_hurtbox_shape). "replace" (the default): the box's sides in px
//     from p's feet point (+0x8D4 / +0x8D8), y down, as the default box table of PLAYER_DEFAULT_HURTBOX.md §3.
//     "grow": the sides are added to the game's own box (an art box or the default one). Both are mirrored in x while
//     p faces left; `crouch` is used while p's posture (ctrl+308) is 1, else `box` (crouch defaults to box). Any player,
//     a remote copy too (its machine decides its damage; the box there decides only where shots vanish on this screen).
//     One box per player: the newest live handle of any mod wins; withdrawing it brings back the one before (at most 8
//     a player, nil past that). Lives until hod.withdraw(h), the mod going off or the stage's end; kept across a death.
//     nil off the stage, past the limits, or when the game's call site is not the known code (logged once).
//   hod.withdraw(h): the box goes (the next one of that player, or the game's own, from its next registration).
//   hod.hurtbox{owner = p, box = {l, t, r, b}, mode = "touch" [, team = "enemy" | "player"] [, ["repeat"] = s]}
//     -> handle or nil (phase 2): a box that only reports touches; nothing in the game changes. Placed from p's feet_x /
//     feet_y (hod.get's: PF_FEET_X / PF_FEET_Y), mirrored with its facing. Each owner update (outside the collision lock) scans the last
//     complete frame of the collision capture (bh_colview.h, kept armed while a touch box lives) for records whose
//     bounds meet it: team "enemy" (the default: a prop, a decoy) the players' attacks (side 0x80000000 with a role bit
//     0x1 / 0x2 from a player, its sub-weapon or main weapon, and the mods' strikes); team "player" (a shield that sees
//     shots) enemy bodies, attacks and shots (side 0x40000000 with 0x1 / 0x2) and hazards (no side, 0x2, no handle).
//     A touch queues the owning mod's `hurtbox_touch(h, attacker, kind)` for the owner's drain: attacker the player or
//     enemy behind it (nil: a hazard or unknown), kind "weapon", "subweapon", "strike", "shot", "enemy", "player",
//     "hazard" or "other". `repeat` (0-5 s, default 0.5): one source reports once in that time per box (16 sources a
//     box). 16 touch boxes a mod, 64 in all (nil past them; OpenHoD: any number). Local information: each machine sees its own touches.
// WASM: hurtbox(i32 p, i32 mode (0 replace, 1 grow), f64 l, t, r, b, f64 cl, ct, cr, cb (cl NaN: no crouch box))
//   -> i32 handle (0 none); a bad player, mode or box traps; withdraw(h) as Lua's. hurtbox_touch(i32 p, f64 l, t, r, b,
//   i32 team (0 enemy, 1 player), f64 repeat) -> i32 handle; the event hurtbox_touch(i32 h, i32 attacker, i32 kind 0-7
//   in the order above).
// The table is plain data under a leaf lock (g_hurtbox_lk): the row (any game thread, in 823C4C40) copies its pick out;
// handle_get (the handle table's own lock) is the one lock taken inside it, never the other way round.
#pragma once
// (included by bh_api.h inside namespace bh, after bh_strike.h)

static const int kHurtboxSlots = 64;   // (the older proxy; OpenHoD: any number, of a player and in all)
#ifdef HOD_FORK_HOST
static const int kHurtboxPerPlayer = INT32_MAX;
#else
static const int kHurtboxPerPlayer = 8;
#endif
static const double kHurtboxSide = 512;   // (each side, or delta, within +-512 px)
enum HurtboxMode : uint8_t { HB_REPLACE = 0, HB_GROW = 1 };
struct HurtboxPick {
  uint8_t mode;
  bool has_crouch;
  float box[4], crouch[4];   // l, t, r, b (px from the feet point, or deltas; as facing right)
};
struct HurtboxSlot {
  uint32_t guest;   // the player object (0 free)
  uint64_t h;       // its K_HURTBOX handle
  const Mod* mod;
  uint64_t seq;     // (newest wins)
  HurtboxPick pk;
};
static Grow<HurtboxSlot, kHurtboxSlots> g_hurtbox;
static uint64_t g_hurtbox_seq;
static SRWLOCK g_hurtbox_lk = SRWLOCK_INIT;
static std::atomic<int> g_hurtbox_live{0};   // (slots held: the row's quick test; a dead handle's slot until swept)
static std::atomic<bool> g_wants_hurtbox{false};   // (a loaded mod names hurtbox: the row at boot)
static std::atomic<bool> g_hurtbox_said{false};    // (the call site refusal's log line, once a session)

// (the lock held exclusively) A slot whose handle or mod is gone is free again
static bool hurtbox_dead_locked(const HurtboxSlot& s) {
  return !s.guest || !s.mod || s.mod->off.load(std::memory_order_relaxed) || !handle_get(g_handles, s.h, K_HURTBOX, nullptr);
}
static void hurtbox_count_locked() {
  int n = 0;
  for (const HurtboxSlot& s : g_hurtbox) n += s.guest != 0;
  g_hurtbox_live.store(n, std::memory_order_relaxed);
}
// A new box for the guest player; its handle or 0 (the player's 8, or all 64 slots, held; OpenHoD: no memory)
static uint64_t hurtbox_make(Mod& m, uint32_t guest, int32_t owner, const HurtboxPick& pk) {
  if (!guest) return 0;
  uint64_t now = now_ms(), h = 0;
  AcquireSRWLockExclusive(&g_hurtbox_lk);
  int mine = 0;
  HurtboxSlot* free = nullptr;
  for (HurtboxSlot& s : g_hurtbox) {
    if (s.guest && hurtbox_dead_locked(s)) {
      if (s.h) handle_release(g_handles, s.h, now);
      s = {};
    }
    if (s.guest == guest) mine++;
    if (!s.guest && !free) free = &s;
  }
  if (!free && mine < kHurtboxPerPlayer) free = g_hurtbox.add();
  if (free && mine < kHurtboxPerPlayer && (h = handle_make(g_handles, K_HURTBOX, m.index, owner, guest, now)))
    *free = {guest, h, &m, ++g_hurtbox_seq, pk};
  hurtbox_count_locked();
  ReleaseSRWLockExclusive(&g_hurtbox_lk);
  return h;
}
// --- phase 2: touch boxes (the table under g_touch_lk, a leaf lock but for handle_get / handle_release inside) ---
static const int kTouchSlots = 64, kTouchSources = 64;   // (the older proxy; OpenHoD: any number of both)
#ifdef HOD_FORK_HOST
static const int kTouchPerMod = INT32_MAX;
#else
static const int kTouchPerMod = 16;
#endif
static const double kTouchRepeatMax = 5, kTouchRepeatDefault = 0.5;
enum TouchTeam : uint8_t { TT_ENEMY = 0, TT_PLAYER = 1 };
// The kinds a touch reports, in the WASM numbers' order; their names are kEmitStrings from kTouchKindStr0 on
enum TouchKind : uint8_t { TK_WEAPON = 0, TK_SUBWEAPON, TK_STRIKE, TK_SHOT, TK_ENEMY, TK_PLAYER, TK_HAZARD, TK_OTHER };
static const int kTouchKindStr0 = 3;   // (bh_deferred.h kEmitStrings: "weapon" .. "other" after store's / item_use's)
static_assert(kClearHowStr0 == kTouchKindStr0 + 8 && kBossRoomStr0 == kGimmickMsgStr0 + 3 &&
                  kThrowLandStr0 == kBossRoomStr0 + 2 && kGrabEndStr0 == kThrowLandStr0 + 3 &&
                  sizeof kEmitStrings / sizeof kEmitStrings[0] == kGrabEndStr0 + kGrabEndStrs,
              "the touch kinds' strings, then the level events' (bh_deferred.h)");
struct TouchSeen {
  uint32_t key;     // the source's game handle (a hazard's: its shape | 1)
  uint64_t at;      // GetTickCount64 of its last report
};
struct TouchSlot {
  uint32_t guest;   // the owner player object (0 free)
  uint64_t h;
  const Mod* mod;
  int32_t owner;    // its player index (the drain it is queued for; -1 unknown)
  float box[4];
  uint8_t team;
  float repeat;     // seconds
  TouchSeen* seen;    // [seen_cap] the sources it reported (stays with the place when the box goes: touch_free)
  int seen_n, seen_cap;
};
// (g_touch_lk held) A place in the table free again; it keeps its list's memory for the next box there
static void touch_free(TouchSlot& s) {
  TouchSeen* seen = s.seen;
  const int cap = s.seen_cap;
  s = {};
  s.seen = seen, s.seen_cap = cap;
}
static Grow<TouchSlot, kTouchSlots> g_touch;
static SRWLOCK g_touch_lk = SRWLOCK_INIT;
static std::atomic<int> g_touch_live{0};
static void touch_count_locked() {
  int n = 0;
  for (const TouchSlot& s : g_touch) n += s.guest != 0;
  g_touch_live.store(n, std::memory_order_relaxed);
}
static uint64_t touch_make(Mod& m, uint32_t guest, int32_t owner, const float box[4], uint8_t team, float repeat) {
  if (!guest) return 0;
  uint64_t now = now_ms(), h = 0;
  AcquireSRWLockExclusive(&g_touch_lk);
  int mine = 0;
  TouchSlot* free = nullptr;
  for (TouchSlot& s : g_touch) {
    if (s.guest && (!s.mod || s.mod->off.load(std::memory_order_relaxed) || !handle_get(g_handles, s.h, K_HURTBOX, nullptr))) {
      handle_release(g_handles, s.h, now);
      touch_free(s);
    }
    if (s.guest && s.mod == &m) mine++;
    if (!s.guest && !free) free = &s;
  }
  if (!free && mine < kTouchPerMod) free = g_touch.add();
  if (free && mine < kTouchPerMod && (h = handle_make(g_handles, K_HURTBOX, m.index, owner, guest, now))) {
    touch_free(*free);
    free->guest = guest, free->h = h, free->mod = &m, free->owner = owner, free->team = team, free->repeat = repeat;
    for (int i = 0; i < 4; i++) free->box[i] = box[i];
  }
  touch_count_locked();
  ReleaseSRWLockExclusive(&g_touch_lk);
  return h;
}

// hod.withdraw on one of this mod's boxes, either kind (false: not one)
static bool hurtbox_withdraw(Mod& m, uint64_t h) {
  HandleSlot hs;
  if (!h || handle_kind(h) != K_HURTBOX || !handle_get(g_handles, h, K_HURTBOX, &hs) || hs.mod != m.index) return false;
  bool found = false;
  AcquireSRWLockExclusive(&g_hurtbox_lk);
  for (HurtboxSlot& s : g_hurtbox)
    if (s.guest && s.h == h) s = {}, found = true;
  hurtbox_count_locked();
  ReleaseSRWLockExclusive(&g_hurtbox_lk);
  AcquireSRWLockExclusive(&g_touch_lk);
  for (TouchSlot& s : g_touch)
    if (s.guest && s.h == h) touch_free(s), found = true;
  touch_count_locked();
  ReleaseSRWLockExclusive(&g_touch_lk);
  handle_release(g_handles, h, now_ms());
  return found;
}
// stage_start / stage_end (guest 0, mod null: all), another object at a player's address, a mod record going (its own)
static void hurtbox_clear(uint32_t guest = 0, const Mod* mod = nullptr) {
  uint64_t now = now_ms();
  if (g_hurtbox_live.load(std::memory_order_relaxed)) {
    AcquireSRWLockExclusive(&g_hurtbox_lk);
    for (HurtboxSlot& s : g_hurtbox)
      if (s.guest && (mod ? s.mod == mod : !guest || s.guest == guest)) {
        handle_release(g_handles, s.h, now);
        s = {};
      }
    hurtbox_count_locked();
    ReleaseSRWLockExclusive(&g_hurtbox_lk);
  }
  if (g_touch_live.load(std::memory_order_relaxed)) {
    AcquireSRWLockExclusive(&g_touch_lk);
    for (TouchSlot& s : g_touch)
      if (s.guest && (mod ? s.mod == mod : !guest || s.guest == guest)) {
        handle_release(g_handles, s.h, now);
        touch_free(s);
      }
    touch_count_locked();
    ReleaseSRWLockExclusive(&g_touch_lk);
  }
}

// The row's question (features.h behaviour_hurtbox_shape, any game thread): the box for this player object now
static bool hurtbox_for(uint32_t guest, HurtboxPick* out) {
  if (!guest || !g_hurtbox_live.load(std::memory_order_relaxed)) return false;
  const HurtboxSlot* best = nullptr;
  AcquireSRWLockShared(&g_hurtbox_lk);
  for (uint32_t i = g_hurtbox.n; i-- > 0;) {   // (the newest live one; from the end, where the newest are: few liveness tests)
    const HurtboxSlot& s = g_hurtbox[i];
    if (s.guest == guest && (!best || s.seq > best->seq) && !hurtbox_dead_locked(s)) best = &s;
  }
  if (best) *out = best->pk;
  const bool found = best != nullptr;
  ReleaseSRWLockShared(&g_hurtbox_lk);
  return found;
}

// The checks both runtimes share: finite sides within +-512; replace: l < r and t < b
static bool hurtbox_box_ok(const double v[4], uint8_t mode) {
  for (int i = 0; i < 4; i++)
    if (!std::isfinite(v[i]) || v[i] < -kHurtboxSide || v[i] > kHurtboxSide) return false;
  return mode != HB_REPLACE || (v[0] < v[2] && v[1] < v[3]);
}
static const char kHurtboxBadBox[] = "hurtbox: box must be {l, t, r, b} with l < r, t < b, each within 512";
// The call site check (features.h: the guest words at 8244ADEC / 8244ADF0); false: no boxes this session (said once)
static bool hurtbox_site_ok(Mod& m) {
  uint8_t* base = game_read_base();
  bool ok = base && g_game.hurtbox_site && g_game.hurtbox_site(base);
  if (!ok && base && !g_hurtbox_said.exchange(true))
    mod_log(m, "hod.hurtbox: the game's hurt box registration (8244ADF0) is not the known code: no hurt boxes");
  return ok;
}
static uint64_t hurtbox_now(Mod& m, uint64_t ph, const HurtboxPick& pk) {
  int32_t owner = -1;
  uint32_t g = player_guest(ph, &owner);
  if (!g || !hurtbox_site_ok(m)) return 0;
  return hurtbox_make(m, g, owner, pk);
}

static void hurtbox_lua_box(lua_State* L, uint8_t mode, float out[4]) {
  if (lua_type(L, -1) != LUA_TTABLE || luaL_len(L, -1) != 4) luaL_error(L, "%s", kHurtboxBadBox);
  double v[4];
  for (int i = 0; i < 4; i++) {
    int isnum = 0;
    lua_rawgeti(L, -1, i + 1);
    v[i] = lua_tonumberx(L, -1, &isnum);
    lua_pop(L, 1);
    if (!isnum) luaL_error(L, "%s", kHurtboxBadBox);
  }
  if (!hurtbox_box_ok(v, mode)) luaL_error(L, "%s", kHurtboxBadBox);
  for (int i = 0; i < 4; i++) out[i] = (float)v[i];
}

// Whether a captured record touches a box of this team, and its kind (the census flag values, WASM_LOADTIME_COMPILE.md
// §18: the whip 800200C1, a sub-weapon 80000802, an enemy shot 40020901, an enemy body 40000011, a hazard 00000002;
// cls the source's hit class, bhcv::kClsStrike a mod's strike)
static bool touch_team_meets(uint8_t team, const bhcv::Rec& r) {
  uint32_t side = r.flags & 0xC0000000u, role = r.flags & 0x3;
  if (team == TT_ENEMY)
    return r.cls == bhcv::kClsStrike || (side == 0x80000000u && role && (r.cls == 2 || r.cls == 4 || r.cls == 6));
  return (side == 0x40000000u && role) || (side == 0 && (r.flags & 0x2) && !r.src);
}
static uint8_t touch_kind(const bhcv::Rec& r) {
  switch (r.cls) {
    case bhcv::kClsStrike: return TK_STRIKE;
    case 6: return TK_WEAPON;
    case 4: return TK_SUBWEAPON;
    case 5: return TK_SHOT;
    case 3: return TK_ENEMY;
    case 2: return TK_PLAYER;
    case 0: return (r.flags & 0x2) ? TK_HAZARD : TK_OTHER;
    default: return TK_OTHER;
  }
}
// One touch found by the scan, delivered after the table's lock is released
struct TouchHit {
  const Mod* mod;
  uint64_t h;
  int32_t owner;
  uint32_t who;
  uint8_t who_kind, kind;
};
static Grow<bhcv::Rec, bhcv::kRecs> g_touch_recs;   // (the scan's copy of the capture: under g_touch_scan_lk)
static SRWLOCK g_touch_scan_lk = SRWLOCK_INIT;
static void touch_deliver(const TouchHit& t);   // (bh_events.h's queue: below, after ev_queue)
// The owner player's update (bh_events.h ev_player_update, before its drain; outside the collision lock): its touch
// boxes against the last complete frame of the capture; keeps the capture armed while any touch box lives. index: the
// updating player's number (the drain the touches are queued for)
static void hurtbox_touch_scan(uint32_t guest, int32_t index, uint32_t frame) {
  if (!guest || index < 0 || !g_touch_live.load(std::memory_order_relaxed)) return;
  uint64_t tick = GetTickCount64();
  bhcv::ask(tick);   // (armed for 0.5 s more: the capture rows copy the next frames)
  bool any = false;
  AcquireSRWLockShared(&g_touch_lk);
  for (const TouchSlot& s : g_touch) any = any || s.guest == guest;
  ReleaseSRWLockShared(&g_touch_lk);
  double fx = NAN, fy = NAN, facing = 1;
  if (!any || !game_field(guest, PF_FEET_X, &fx) || !game_field(guest, PF_FEET_Y, &fy) || !std::isfinite(fx) ||
      !std::isfinite(fy))
    return;
  game_field(guest, PF_FACING, &facing);
  bool left = facing < 0;
  Grow<TouchHit, kTouchSlots> hits = {};
  AcquireSRWLockExclusive(&g_touch_scan_lk);
  int nr = bhcv::count(frame);
  nr = g_touch_recs.reserve((uint32_t)nr) ? bhcv::take(frame, g_touch_recs.p, nr) : 0;   // (the capture's lock, then released: never nested)
  AcquireSRWLockExclusive(&g_touch_lk);
  for (TouchSlot& s : g_touch) {
    if (s.guest != guest || !s.mod || s.mod->off.load(std::memory_order_relaxed)) continue;
    float l = (float)fx + (left ? -s.box[2] : s.box[0]), r = (float)fx + (left ? -s.box[0] : s.box[2]);
    float t = (float)fy + s.box[1], b = (float)fy + s.box[3];
    for (int i = 0; i < nr; i++) {
      const bhcv::Rec& c = g_touch_recs[i];
      if (c.bx1 < l || c.bx0 > r || c.by1 < t || c.by0 > b || !touch_team_meets(s.team, c)) continue;
      if (c.who == guest) continue;   // (never the owner's own attacks)
      uint32_t key = c.src ? c.src : (c.shape | 1);
      const uint64_t rest = (uint64_t)(s.repeat * 1000.0f);
      int at = -1, over = -1;
      for (int k = 0; k < s.seen_n && at < 0; k++) {
        if (s.seen[k].key == key) at = k;
        else if (over < 0 && tick - s.seen[k].at >= rest) over = k;
      }
      if (at >= 0 && tick - s.seen[at].at < rest) continue;   // (reported within repeat)
      if (at < 0) {   // (a new source: a place whose repeat time is over, else one more. None: it waits, as forgetting a
                      //  source that still rests in the box would report it again each update, B-bh-touch-repeat-17)
        at = over;
#ifndef HOD_FORK_HOST
        if (at < 0 && s.seen_n >= kTouchSources) continue;
#endif
        if (at < 0) {
          if (!array_room(s.seen, s.seen_cap, s.seen_n + 1)) continue;
          at = s.seen_n;
        }
      }
      TouchHit* hit = hits.add();
      if (!hit) break;   // (no room: this touch is reported at the next scan that meets it)
      s.seen[at].key = key, s.seen[at].at = tick;
      if (at == s.seen_n) s.seen_n++;
      *hit = {s.mod, s.h, index, c.who, c.who_kind, touch_kind(c)};
    }
  }
  ReleaseSRWLockExclusive(&g_touch_lk);
  ReleaseSRWLockExclusive(&g_touch_scan_lk);
  for (const TouchHit& t : hits) touch_deliver(t);
  hits.release();
}

static int api_hurtbox_touch(lua_State* L, uint64_t ph);
static int api_hurtbox(lua_State* L) {
  luaL_checktype(L, 1, LUA_TTABLE);
  lua_pushnil(L);
  while (lua_next(L, 1)) {   // (only known names: a typo is an error)
    static const char* const kKeys[] = {"owner", "box", "crouch", "mode", "team", "repeat"};
    bool known = false;
    if (lua_type(L, -2) == LUA_TSTRING)
      for (const char* k : kKeys) known = known || !strcmp(k, lua_tostring(L, -2));
    if (!known)
      return luaL_error(L, "hurtbox: unknown field '%s'", lua_type(L, -2) == LUA_TSTRING ? lua_tostring(L, -2) : "?");
    lua_pop(L, 1);
  }
  lua_getfield(L, 1, "owner");
  uint64_t ph = lm_to_handle(L, -1, K_PLAYER);
  lua_pop(L, 1);
  if (!ph) return luaL_error(L, "hurtbox: owner must be a player");
  HurtboxPick pk = {};
  if (lua_getfield(L, 1, "mode") != LUA_TNIL) {
    const char* s = lua_type(L, -1) == LUA_TSTRING ? lua_tostring(L, -1) : "";
    if (!strcmp(s, "touch")) return api_hurtbox_touch(L, ph);
    if (!strcmp(s, "grow")) pk.mode = HB_GROW;
    else if (strcmp(s, "replace")) return luaL_error(L, "hurtbox: mode must be \"replace\", \"grow\" or \"touch\"");
  }
  lua_pop(L, 1);
  for (const char* k : {"team", "repeat"})
    if (lua_getfield(L, 1, k) != LUA_TNIL) return luaL_error(L, "hurtbox: %s is for mode = \"touch\" only", k);
    else lua_pop(L, 1);
  lua_getfield(L, 1, "box");
  hurtbox_lua_box(L, pk.mode, pk.box);
  lua_pop(L, 1);
  if (lua_getfield(L, 1, "crouch") != LUA_TNIL) hurtbox_lua_box(L, pk.mode, pk.crouch), pk.has_crouch = true;
  lua_pop(L, 1);
  lm_charge(L, kGetCost * 4);
  lm_push_handle(L, hurtbox_now(*lm_of(L)->mod, ph, pk));
  return 1;
}

// mode = "touch" (the table at 1, its mode string on top)
static int api_hurtbox_touch(lua_State* L, uint64_t ph) {
  lua_pop(L, 1);
  if (lua_getfield(L, 1, "crouch") != LUA_TNIL) return luaL_error(L, "hurtbox: crouch is not for mode = \"touch\"");
  lua_pop(L, 1);
  float box[4];
  lua_getfield(L, 1, "box");
  hurtbox_lua_box(L, HB_REPLACE, box);
  lua_pop(L, 1);
  uint8_t team = TT_ENEMY;
  if (lua_getfield(L, 1, "team") != LUA_TNIL) {
    const char* s = lua_type(L, -1) == LUA_TSTRING ? lua_tostring(L, -1) : "";
    if (!strcmp(s, "player")) team = TT_PLAYER;
    else if (strcmp(s, "enemy")) return luaL_error(L, "hurtbox: team must be \"enemy\" or \"player\"");
  }
  lua_pop(L, 1);
  double rep = kTouchRepeatDefault;
  if (lua_getfield(L, 1, "repeat") != LUA_TNIL) {
    int isnum = 0;
    rep = lua_tonumberx(L, -1, &isnum);
    if (!isnum || !(rep >= 0 && rep <= kTouchRepeatMax)) return luaL_error(L, "hurtbox: repeat must be a number from 0 to 5");
  }
  lua_pop(L, 1);
  lm_charge(L, kGetCost * 4);
  int32_t owner = -1;
  uint32_t g = player_guest(ph, &owner);
  Mod& m = *lm_of(L)->mod;
  lm_push_handle(L, g ? touch_make(m, g, owner, box, team, (float)rep) : 0);
  return 1;
}

m3ApiRawFunction(wapi_hurtbox) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArg(int32_t, mode);
  double v[8];
  for (double& x : v) {
    m3ApiGetArg(double, a);
    x = a;
  }
  if (!wh) m3ApiTrap("hod.hurtbox: owner must be a player");
  if (mode != HB_REPLACE && mode != HB_GROW) m3ApiTrap("hod.hurtbox: mode must be 0 (replace) or 1 (grow)");
  HurtboxPick pk = {};
  pk.mode = (uint8_t)mode;
  pk.has_crouch = !std::isnan(v[4]);
  if (!hurtbox_box_ok(v, pk.mode) || (pk.has_crouch && !hurtbox_box_ok(v + 4, pk.mode))) m3ApiTrap("hod.hurtbox: box must be {l, t, r, b} with l < r, t < b, each within 512");
  for (int i = 0; i < 4; i++) pk.box[i] = (float)v[i], pk.crouch[i] = pk.has_crouch ? (float)v[4 + i] : 0.0f;
  if (!wm_pay(runtime, kGetCost * 4)) m3ApiTrap(wm_pay_trap(runtime));
  uint64_t ph = wg_player(wh);
  if (!ph) {   // (a player who has gone: 0, as Lua's nil; a live handle of another kind traps)
    if (handle_of_wasm(wh)) m3ApiTrap("hod.hurtbox: owner must be a player");
    m3ApiReturn(0);
  }
  uint64_t h = hurtbox_now(*((WasmMod*)m3_GetUserData(runtime))->mod, ph, pk);
  m3ApiReturn(h ? wasm_handle(h) : 0);
}
m3ApiRawFunction(wapi_hurtbox_touch) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  double v[4];
  for (double& x : v) {
    m3ApiGetArg(double, a);
    x = a;
  }
  m3ApiGetArg(int32_t, team);
  m3ApiGetArg(double, rep);
  if (!wh) m3ApiTrap("hod.hurtbox_touch: owner must be a player");
  if (!hurtbox_box_ok(v, HB_REPLACE)) m3ApiTrap("hod.hurtbox_touch: box must be {l, t, r, b} with l < r, t < b, each within 512");
  if (team != TT_ENEMY && team != TT_PLAYER) m3ApiTrap("hod.hurtbox_touch: team must be 0 (enemy) or 1 (player)");
  if (!(rep >= 0 && rep <= kTouchRepeatMax)) m3ApiTrap("hod.hurtbox_touch: repeat must be from 0 to 5");
  if (!wm_pay(runtime, kGetCost * 4)) m3ApiTrap(wm_pay_trap(runtime));
  uint64_t ph = wg_player(wh);
  if (!ph) {   // (a player who has gone: 0, as Lua's nil; a live handle of another kind traps)
    if (handle_of_wasm(wh)) m3ApiTrap("hod.hurtbox_touch: owner must be a player");
    m3ApiReturn(0);
  }
  int32_t owner = -1;
  uint32_t g = player_guest(ph, &owner);
  float box[4] = {(float)v[0], (float)v[1], (float)v[2], (float)v[3]};
  uint64_t h = g ? touch_make(*((WasmMod*)m3_GetUserData(runtime))->mod, g, owner, box, (uint8_t)team, (float)rep) : 0;
  m3ApiReturn(h ? wasm_handle(h) : 0);
}
