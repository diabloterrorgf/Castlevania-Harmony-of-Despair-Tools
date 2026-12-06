#include <stdio.h>
#include <windows.h>
#include "lua.h"
#include "lauxlib.h"
#include "lualib.h"
static int genv(lua_State* L) { const char* v = getenv(luaL_checkstring(L, 1)); if (v) lua_pushstring(L, v); else lua_pushnil(L); return 1; }
#include <stdlib.h>
static int now_us(lua_State* L) {
  static LARGE_INTEGER f; LARGE_INTEGER c;
  if (!f.QuadPart) QueryPerformanceFrequency(&f);
  QueryPerformanceCounter(&c);
  lua_pushnumber(L, (double)c.QuadPart * 1e6 / (double)f.QuadPart);
  return 1;
}
int main(int argc, char** argv) {
  lua_State* L = luaL_newstate();
  luaL_requiref(L, "_G", luaopen_base, 1); luaL_requiref(L, "math", luaopen_math, 1); luaL_requiref(L, "string", luaopen_string, 1); luaL_requiref(L, "table", luaopen_table, 1); lua_settop(L, 0);
  lua_register(L, "now_us", now_us); lua_register(L, "getenv", genv);
  if (luaL_dofile(L, argv[1])) { printf("error: %s\n", lua_tostring(L, -1)); return 1; }
  return 0;
}
