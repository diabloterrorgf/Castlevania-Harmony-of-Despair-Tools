// bh_texture.h: a mod's own textures (spec v0.52, "assets.textures"), included by bh_api.h inside namespace bh
// after bh_character_api.h. The Mod Loader makes the mod's PNG pictures into one sprite (tools/hodlib/texture_art.py:
// texture k = frame k, one part, the whole picture) served as new game files, and writes the `assets` data file's
// "textures": {id: {"path": "data/....opd", "frame": k, "w", "h"}}. At load (texture_config, after the data files)
// each entry's path joins the mod's sprites (sprite_add: hod.sprite's rules and default names), so from there a
// texture is an ordinary mod sprite: loaded with the stage by the game's own preload, kept by the proxy's keep, freed
// with the stage's resource manager, drawn by the game's sprite draw on the list the draw names. Lua:
//   hod.texture(id) -> sprite, frame: any time; raises for an id that is not one of the mod's textures.
//   hod.draw_quads{source = {texture = id}, ...}: the same as source = {hod.texture(id)} (bh_draw_api.h).
// WASM: texture(id ptr, len, frame ptr) -> i32 sprite (the i32 frame written at frame ptr); an unknown id traps.
#pragma once
// (included by bh_api.h inside namespace bh)

// The mod's texture of that id: its sprite id (1-based, the mod's own) and *frame; 0 when there is none
static int texture_find(const Mod& m, const char* s, size_t n, uint32_t* frame) {
  for (int i = 0; i < m.ntex; i++)
    if (strlen(m.tex[i].id) == n && !memcmp(m.tex[i].id, s, n)) {
      *frame = m.tex[i].frame;
      return m.tex[i].sprite;
    }
  return 0;
}

static bool texture_id_ok(const char* s, size_t n) {   // (the .hodmod id rule: ^[a-z0-9][a-z0-9-]{0,39}$)
  if (n < 1 || n > 40 || s[0] == '-') return false;
  for (size_t i = 0; i < n; i++)
    if (!((s[i] >= 'a' && s[i] <= 'z') || (s[i] >= '0' && s[i] <= '9') || s[i] == '-')) return false;
  return true;
}

// At load (and a reload), after the data files: the `assets` data file's textures as the mod's sprites. false and
// *why on a shape the Mod Loader never writes, or no sprite left (the load is refused)
static bool texture_config(Mod& m, char* why, size_t whyn) {
  m.ntex = 0;
  m.tex.n = 0;   // (its room stays: a reload)
  const DataSet* ds = m.data;
  uint32_t assets = ds_root_of(ds, "assets");
  uint32_t tx = assets != kNoNode && dn_type(ds->nodes[assets]) == DT_OBJ ? ds_obj_get(ds, assets, "textures", 8) : kNoNode;
  if (tx == kNoNode) return true;
  const DNode& t = ds->nodes[tx];
  if (dn_type(t) != DT_OBJ || t.u.b > (uint32_t)kMaxModTextures) {
    snprintf(why, whyn, "assets.textures must be an object of up to %d textures", kMaxModTextures);
    return false;
  }
  for (uint32_t i = 0; i < t.u.b; i++) {
    uint32_t e = ds->kids[t.u.a + i], kn = 0, pn = 0;
    const char* k = ds_str(ds, ds->nodes[e].key, &kn);
    const char* path = nullptr;
    double f = -1;
    if (!texture_id_ok(k, kn) || dn_type(ds->nodes[e]) != DT_OBJ ||
        !ds_string_of(ds, ds_obj_get(ds, e, "path", 4), &path, &pn) || !sprite_path_ok(path, pn) ||
        !ds_number_of(ds, ds_obj_get(ds, e, "frame", 5), &f) || !(f >= 0 && f < kMaxSpriteFrames) || f != std::floor(f)) {
      snprintf(why, whyn, "assets.textures: an entry the Mod Loader never writes ({id: {path, frame}})");
      return false;
    }
    int id = sprite_add(m, path, pn, nullptr, 0);
    if (id <= 0) {
      snprintf(why, whyn, "assets.textures: %s", id < 0 ? "the sprite file's name must be 1-27 bytes before .opd"
                                                          : "no sprite left for the textures");
      return false;
    }
    ModTex* to = m.tex.add();
    if (!to) {
      snprintf(why, whyn, "assets.textures: no memory for them");
      return false;
    }
    ModTex& x = *to;
    m.ntex++;
    memcpy(x.id, k, kn);
    x.id[kn] = 0;
    x.sprite = (int16_t)id;
    x.frame = (uint16_t)f;
  }
  return true;
}

static int api_texture(lua_State* L) {
  const char* fn = "hod.texture";
  size_t n = 0;
  const char* s = lua_type(L, 1) == LUA_TSTRING ? lua_tolstring(L, 1, &n) : nullptr;
  uint32_t frame = 0;
  int id = s ? texture_find(*lm_of(L)->mod, s, n, &frame) : 0;
  if (!id) return luaL_error(L, "%s: not one of this mod's textures (its assets.textures ids)", fn);
  lm_charge(L, kGetCost);
  lua_pushinteger(L, id);
  lua_pushinteger(L, frame);
  return 2;
}

m3ApiRawFunction(wapi_texture) {
  m3ApiReturnType(int32_t);
  m3ApiGetArgMem(const char*, p);
  m3ApiGetArg(int32_t, len);
  m3ApiGetArgMem(int32_t*, out);
  if (len < 1 || len > 40) m3ApiTrap("hod.texture: not one of this mod's textures");
  m3ApiCheckMem(p, (size_t)len);
  m3ApiCheckMem(out, sizeof(int32_t));
  if (!wm_pay(runtime, kGetCost)) m3ApiTrap(wm_pay_trap(runtime));
  uint32_t frame = 0;
  int id = texture_find(*((WasmMod*)m3_GetUserData(runtime))->mod, p, (size_t)len, &frame);
  if (!id) m3ApiTrap("hod.texture: not one of this mod's textures");
  int32_t f = (int32_t)frame;
  memcpy(out, &f, sizeof f);   // (the module's memory: unaligned stores are fine on x86)
  m3ApiReturn(id);
}
