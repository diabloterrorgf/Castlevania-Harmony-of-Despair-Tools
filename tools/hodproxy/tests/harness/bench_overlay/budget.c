// What a frame of the Hitbox overlay costs of its handler's 200,000 instructions, counted as the script engine does
// (bh_lua.h): each VM instruction of the overlay's own code, one for each 16 bytes an allocation grows (kBytesPerInstr), and
// what the engine's functions charge (budget.lua: charge). The mock's own work and memory are left out (quiet).
//   budget.exe budget.lua      (OVL = the overlay's Lua file, STAGES = a folder of dumps, none: the made-up stages only)
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "lua.h"
#include "lauxlib.h"
#include "lualib.h"
static long long g_used, g_alloc, g_code, g_calls, g_live;
static int g_quiet = 1;
static void* alloc(void* ud, void* p, size_t o, size_t n) {
  (void)ud;
  if (!p) o = 0;
  g_live += (long long)n - (long long)o;
  if (!n) { free(p); return 0; }
  if (n > o && !g_quiet) g_used += (n - o) / 16, g_alloc += (n - o) / 16;
  return realloc(p, n);
}
static void hook(lua_State* L, lua_Debug* ar) { (void)L, (void)ar; if (!g_quiet) g_used += 10, g_code += 10; }
static int l_quiet(lua_State* L) { g_quiet = lua_toboolean(L, 1); return 0; }
static int l_charge(lua_State* L) { long long n = (long long)luaL_checknumber(L, 1); g_used += n, g_calls += n; return 0; }
static int l_measure(lua_State* L) {   // measure(fn, ...) -> used, code, allocations, calls, live bytes
  lua_gc(L, LUA_GCSETPAUSE, g_live >= 4 << 20 ? 125 : 200);   // (as lm_gc_pace)
  g_used = g_alloc = g_code = g_calls = 0, g_quiet = 0;
  lua_sethook(L, hook, LUA_MASKCOUNT, 10);
  lua_call(L, lua_gettop(L) - 1, 0);
  lua_sethook(L, 0, 0, 0);
  g_quiet = 1;
  lua_pushinteger(L, g_used), lua_pushinteger(L, g_code), lua_pushinteger(L, g_alloc), lua_pushinteger(L, g_calls), lua_pushinteger(L, g_live);
  return 5;
}
static int l_env(lua_State* L) { const char* v = getenv(luaL_checkstring(L, 1)); if (v) lua_pushstring(L, v); else lua_pushnil(L); return 1; }
static int l_stage(lua_State* L) {   // stage(file) -> width, height, rows of codes, rows of rooms (0-based: a string is 64 KB at most)
  FILE* f = fopen(luaL_checkstring(L, 1), "rb");
  if (!f) return 0;
  static char b[1 << 21];
  size_t n = fread(b, 1, sizeof b - 1, f);
  fclose(f);
  b[n] = 0;
  int w = 0, h = 0, at = 0;
  if (sscanf(b, "%d %d%n", &w, &h, &at) != 2 || (size_t)at + 1 + 2 * (size_t)w * h != n) return luaL_error(L, "not a stage's dump");
  const char* p = b + at + 1;
  lua_pushinteger(L, w), lua_pushinteger(L, h);
  for (int k = 0; k < 2; k++) {
    lua_newtable(L);
    for (int y = 0; y < h; y++, p += w) lua_pushlstring(L, p, w), lua_rawseti(L, -2, y);
  }
  return 4;
}
int main(int argc, char** argv) {
  lua_State* L = lua_newstate(alloc, 0);
  (void)argc;
  luaL_requiref(L, "_G", luaopen_base, 1); luaL_requiref(L, "math", luaopen_math, 1); luaL_requiref(L, "string", luaopen_string, 1); luaL_requiref(L, "table", luaopen_table, 1); lua_settop(L, 0);
  lua_register(L, "quiet", l_quiet); lua_register(L, "charge", l_charge); lua_register(L, "measure", l_measure); lua_register(L, "getenv", l_env); lua_register(L, "stage", l_stage);
  if (luaL_dofile(L, argv[1])) { printf("error: %s\n", lua_tostring(L, -1)); return 1; }
  return 0;
}
