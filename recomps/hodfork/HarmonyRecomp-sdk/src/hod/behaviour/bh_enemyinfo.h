// bh_enemyinfo.h: what an enemy is and how big, for Lua and WebAssembly (OpenHoD only; T-recomp-fork-enemy-grab step 2,
// HoD Tools docs/research/OPENHOD_ENEMY_GRAB.md §2.1; feature "enemy-info"). Included by bh_host.cpp after features.h;
// bh_api.h declares and registers the functions under HOD_FORK_HOST.
//
//   Lua:  hod.enemy_info(e) -> table | nil (no such enemy now)
//         record, base, uuid (nil: none known), boss, object (a level's own thing, no enemy), number (in the stage, the same on every PC), flying (nil: not started yet), w, h (nil: no hurt shape seen yet),
//         box {l, t, r, b} (nil: nothing of it can be hit now), grabbable, why (nil when grabbable)
//   WASM: enemy_info(e i32, dst ptr, len i32) -> i32: 0 no such enemy, else 136, the size of the block; the first
//         min(len, 136) bytes are written (EnemyInfoBlock, little-endian)
//
// Reads only, on the handler's own thread: what it is from the object (grab_game.h InfoOf), its size from the hurt
// shapes the game registers (bh_boxes.h size_of; recorded only when a loaded mod names the call). Any enemy handle: the
// base game's, an official DLC's, a mod's.
#pragma once

#include <cstddef>
#include <cstdint>
#include <cstring>

#include "../grab/grab_game.h"

namespace bh {

enum EnemyInfoFlag : uint32_t {
  EI_BOSS = 1, EI_FLYING = 2, EI_GRABBABLE = 4, EI_UUID = 8, EI_BOX = 16, EI_SIZE = 32,
  EI_STARTED = 64,   // (flying is known)
  EI_OBJECT = 128,
};
struct EnemyInfoBlock {
  uint32_t flags;
  int32_t why;         // hod::grab::Why: 0 grabbable
  double w, h;         // EI_SIZE
  double l, t, r, b;   // EI_BOX
  uint8_t uuid[16];    // EI_UUID: big-endian, as it is written
  char record[32], base[32];   // NUL-padded (a 32-letter name has no NUL)
};
static_assert(sizeof(EnemyInfoBlock) == 136 && offsetof(EnemyInfoBlock, uuid) == 56 && offsetof(EnemyInfoBlock, base) == 104);

struct EnemyInfoNow {
  ::hod::grab::Info i;
  bhbox::Size size;
};
// Phase 2 (no raise): false when the handle names no live enemy
static bool enemy_info_now(uint64_t h, EnemyInfoNow* out) {
  const uint32_t obj = enemy_guest(h);
  try {
    if (!obj || !::hod::grab::InfoOf(obj, &out->i)) return false;
  } catch (...) {   // (no memory for a name)
    return false;
  }
  out->size = bhbox::size_of(out->i.handle);
  return true;
}
static void enemy_info_uuid(const uint8_t u[16], char out[37]) {
  static const char kHex[] = "0123456789abcdef";
  int n = 0;
  for (int i = 0; i < 16; i++) {
    if (i == 4 || i == 6 || i == 8 || i == 10) out[n++] = '-';
    out[n++] = kHex[u[i] >> 4], out[n++] = kHex[u[i] & 15];
  }
  out[n] = 0;
}

static int api_enemy_info(lua_State* L) {
  const uint64_t h = lm_to_handle(L, 1, K_ENEMY);
  if (!h && lm_to_handle(L, 1, K_ACTOR)) {   // (what a grab's event or hod.held names can be one of the game's things)
    lua_pushnil(L);
    return 1;
  }
  if (!h) return luaL_error(L, "hod.enemy_info: the argument must be an enemy");
  lm_charge(L, kGetCost * 8);
  EnemyInfoNow n;
  bh_engine_enter(L);
  const bool ok = enemy_info_now(h, &n);
  bh_engine_leave(L);
  if (!ok) {
    lua_pushnil(L);
    return 1;
  }
  lua_createtable(L, 0, 12);
  if (n.i.record[0]) {
    lua_pushstring(L, n.i.record), lua_setfield(L, -2, "record");
    lua_pushstring(L, n.i.base), lua_setfield(L, -2, "base");
  }
  if (n.i.has_uuid) {
    char text[37];
    enemy_info_uuid(n.i.uuid, text);
    lua_pushstring(L, text), lua_setfield(L, -2, "uuid");
  }
  lua_pushboolean(L, n.i.boss), lua_setfield(L, -2, "boss");
  lua_pushboolean(L, n.i.object), lua_setfield(L, -2, "object");
  if (n.i.number >= 0) lua_pushinteger(L, n.i.number), lua_setfield(L, -2, "number");
  if (n.i.flying >= 0) lua_pushboolean(L, n.i.flying), lua_setfield(L, -2, "flying");
  if (n.size.has_size) {
    lua_pushnumber(L, n.size.w), lua_setfield(L, -2, "w");
    lua_pushnumber(L, n.size.h), lua_setfield(L, -2, "h");
  }
  if (n.size.has_box) {
    const float side[4] = {n.size.box.l, n.size.box.t, n.size.box.r, n.size.box.b};
    lua_createtable(L, 4, 0);
    for (int k = 0; k < 4; k++) lua_pushnumber(L, side[k]), lua_rawseti(L, -2, k + 1);
    lua_setfield(L, -2, "box");
  }
  const bool grabbable = n.i.why == ::hod::grab::Why::kOk;
  lua_pushboolean(L, grabbable), lua_setfield(L, -2, "grabbable");
  if (!grabbable) lua_pushstring(L, ::hod::grab::WhyText(n.i.why)), lua_setfield(L, -2, "why");
  return 1;
}

m3ApiRawFunction(wapi_enemy_info) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, we);
  m3ApiGetArgMem(uint8_t*, dst);
  m3ApiGetArg(int32_t, len);
  if (len < 0) m3ApiTrap("hod.enemy_info: negative buffer length");
  m3ApiCheckMem(dst, (size_t)len);
  uint64_t h = we ? handle_of_wasm(we) : 0;
  if (h && handle_kind(h) == K_ACTOR) h = 0;   // (as Lua's nil)
  if (h && handle_kind(h) != K_ENEMY) m3ApiTrap("hod.enemy_info: the argument must be an enemy");
  if (!wm_pay(runtime, kGetCost * 8)) m3ApiTrap(wm_pay_trap(runtime));
  EnemyInfoNow n;
  if (!h || !enemy_info_now(h, &n)) m3ApiReturn(0);
  EnemyInfoBlock o{};
  o.why = (int32_t)n.i.why;
  o.flags = (n.i.boss ? EI_BOSS : 0) | (n.i.flying > 0 ? EI_FLYING : 0) | (o.why == 0 ? EI_GRABBABLE : 0) |
            (n.i.has_uuid ? EI_UUID : 0) | (n.size.has_box ? EI_BOX : 0) | (n.size.has_size ? EI_SIZE : 0) |
            (n.i.flying >= 0 ? EI_STARTED : 0) | (n.i.object ? EI_OBJECT : 0);
  o.w = n.size.w, o.h = n.size.h;
  o.l = n.size.box.l, o.t = n.size.box.t, o.r = n.size.box.r, o.b = n.size.box.b;
  memcpy(o.uuid, n.i.uuid, 16);
  memcpy(o.record, n.i.record, 32), memcpy(o.base, n.i.base, 32);
  memcpy(dst, &o, (size_t)len < sizeof o ? (size_t)len : sizeof o);
  m3ApiReturn((int32_t)sizeof o);
}

}  // namespace bh
