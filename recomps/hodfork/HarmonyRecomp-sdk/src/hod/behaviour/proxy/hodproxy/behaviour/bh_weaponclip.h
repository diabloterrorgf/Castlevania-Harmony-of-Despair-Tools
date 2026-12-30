// bh_weaponclip.h: `hod.weapon_clip` (spec §5.3 "chooses the weapon hitbox clip"; DSS `weapon_clip`, Nathan's whip
// clip per DSS pair), included by bh_api.h inside namespace bh after bh_character_api.h. Lua:
//   hod.weapon_clip(p, clip [, weapon]) -> true / false: from now on, while p swings a hand weapon, in any
//     pose (a mod that wants a clip per pose sets it by p's motion), it plays animation `clip` (0-65535) of its own
//     sprite instead: its picture and its hit boxes (features.h behaviour_swing_clip, on the swing object). Alucard's
//     held shield is a weapon too (behaviour_weapon_scope). weapon: only that WEPN row (nil: any). clip nil: native again.
//     Held until changed, the stage ends, or another object takes p's address. p: a player of this mod's host
//     character (any copy: every machine sets its own copies); false for another player or once the character fell
//     (the mod off). A clip past the sprite's animations plays nothing (the game's own check, 823D4098: count u16 at
//     resource +0x3C). Compiled Nathan: clip 2 + attribute x 3 + pose (motions 188/192: 1, 189: 2), 32 for Mars and
//     Pluto + Black Dog, on the Hunter Whip (row 0x91).
// WASM: weapon_clip(p, clip, weapon) -> i32 1 / 0 (clip -1: native; weapon -1: any row).
#pragma once
// (included by bh_api.h inside namespace bh, after bh_character_api.h)

static const int kWeaponClipPlayers = 16;
struct WeaponClipEntry {
  uint32_t guest;   // the player object (0 free)
  const Mod* mod;
  const std::atomic<bool>* fallen;   // (its HostChar's: the mod went off)
  int32_t clip, row;                 // row -1: any
};
static WeaponClipEntry g_wclip[kWeaponClipPlayers];
static SRWLOCK g_wclip_lk = SRWLOCK_INIT;
static std::atomic<int> g_wclip_n{0};   // (entries in use: the hooks' quick out)
static std::atomic<bool> g_wants_wclip{false};   // (set at load: a mod names or imports weapon_clip; the clip hooks)

// Sets (clip >= 0) or clears (clip < 0) the guest player's clip; false when the table is full
static bool wclip_set(uint32_t guest, const Mod* mod, const std::atomic<bool>* fallen, int32_t clip, int32_t row) {
  bool ok = true;
  AcquireSRWLockExclusive(&g_wclip_lk);
  WeaponClipEntry* e = nullptr;
  for (WeaponClipEntry& w : g_wclip)
    if (w.guest == guest) e = &w;
  if (clip < 0) {
    if (e) e->guest = 0, g_wclip_n.fetch_sub(1);
  } else {
    for (int i = 0; i < kWeaponClipPlayers && !e; i++)
      if (!g_wclip[i].guest) e = &g_wclip[i], g_wclip_n.fetch_add(1);
    for (int i = 0; i < kWeaponClipPlayers && !e; i++)   // (full: an entry of a mod that is off never applies again)
      if (g_wclip[i].mod->off.load() || g_wclip[i].fallen->load()) e = &g_wclip[i];
    if (e) *e = {guest, mod, fallen, clip, row};
    else ok = false;
  }
  ReleaseSRWLockExclusive(&g_wclip_lk);
  return ok;
}
// stage_start / stage_end (guest 0: all), another object at a player's address, a mod record going for good
static void wclip_clear(uint32_t guest = 0, const Mod* mod = nullptr) {
  if (!g_wclip_n.load(std::memory_order_relaxed)) return;
  AcquireSRWLockExclusive(&g_wclip_lk);
  for (WeaponClipEntry& w : g_wclip)
    if (w.guest && (mod ? w.mod == mod : !guest || w.guest == guest)) w.guest = 0, g_wclip_n.fetch_sub(1);
  ReleaseSRWLockExclusive(&g_wclip_lk);
}
// The clip the player's weapon of WEPN row `row` plays for its native animation 0/1, or -1 (native)
static int32_t wclip_for(uint32_t guest, uint32_t row) {
  if (!guest || !g_wclip_n.load(std::memory_order_relaxed)) return -1;
  int32_t clip = -1;
  AcquireSRWLockShared(&g_wclip_lk);
  for (const WeaponClipEntry& w : g_wclip)
    if (w.guest == guest && !w.mod->off.load() && !w.fallen->load() && (w.row < 0 || (uint32_t)w.row == row))
      clip = w.clip;
  ReleaseSRWLockShared(&g_wclip_lk);
  return clip;
}

static int api_weapon_clip(lua_State* L) {
#ifdef HOD_FORK_HOST
  if (lua_api2(L) && !lua_isnoneornil(L, 3)) {   // (api 2: the third argument is a weapon: its row)
    const bhfork::ItemArg item = lua_item(L, 3, "hod.weapon_clip");
    if (item.type != 3) return luaL_error(L, "hod.weapon_clip: the item must be a weapon");
    lua_pushinteger(L, (lua_Integer)item.index);
    lua_replace(L, 3);
  }
#endif
  LuaMod* lm = lm_of(L);
  uint64_t h = lm_to_handle(L, 1, K_PLAYER);
  if (!h) return luaL_error(L, "hod.weapon_clip: the first argument must be a player");
  int isint = 0;
  lua_Integer clip = -1, row = -1;
  if (!lua_isnoneornil(L, 2)) {
    clip = lua_tointegerx(L, 2, &isint);
    if (!isint || clip < 0 || clip > 65535) return luaL_error(L, "hod.weapon_clip: clip must be a whole number 0-65535 or nil");
  }
  if (!lua_isnoneornil(L, 3)) {
    row = lua_tointegerx(L, 3, &isint);
    if (!isint || row < 0 || row > 65535) return luaL_error(L, "hod.weapon_clip: weapon must be a WEPN row 0-65535 or nil");
  }
  if (!lm->mod->nchars) return luaL_error(L, "hod.weapon_clip: this mod has no host character");
  lm_charge(L, kGetCost);
  uint32_t g = 0;
  HostChar* c = char_of_player(*lm->mod, h, &g);
  bool ok = c && g && !c->fallen.load() && wclip_set(g, lm->mod, &c->fallen, (int32_t)clip, (int32_t)row);
  lua_pushboolean(L, ok);
  return 1;
}
m3ApiRawFunction(wapi_weapon_clip) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArg(int32_t, clip);
  m3ApiGetArg(int32_t, row);
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime);
  if (!wh) m3ApiTrap("hod.weapon_clip: the first argument must be a player");
#ifdef HOD_FORK_HOST
  if (wasm_api2(runtime)) {   // (api 2: row is an item value, a weapon; 0 none)
    bhfork::ItemArg item;
    if (row) BH_WITEM("hod.weapon_clip", row, item);
    if (row && item.type != 3) m3ApiTrap("hod.weapon_clip: the item must be a weapon");
    row = row ? (int32_t)item.index : -1;
  }
#endif
  if (clip < -1 || clip > 65535 || row < -1 || row > 65535) m3ApiTrap("hod.weapon_clip: clip / weapon out of range");
  if (!wm->mod->nchars) m3ApiTrap("hod.weapon_clip: this mod has no host character");
  if (!wm_pay(runtime, kGetCost)) m3ApiTrap(wm_pay_trap(runtime));
  uint64_t h = wg_player(wh);
  uint32_t g = 0;
  HostChar* c = h ? char_of_player(*wm->mod, h, &g) : nullptr;
  m3ApiReturn(c && g && !c->fallen.load() && wclip_set(g, wm->mod, &c->fallen, clip, row) ? 1 : 0);
}
