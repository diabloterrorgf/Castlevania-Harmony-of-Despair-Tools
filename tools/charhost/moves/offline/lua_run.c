/* lua_run.c: a bare Lua host for the move library's offline Lua checks (tools/charhost/test_nativemoves.py). Runs one
** script with the behaviour engine's own Lua (tools/hodproxy/behaviour/lua: base, string, table, math and utf8 only,
** as the engine opens them) and no engine: the script brings its own `hod` mock. Exit 0 when it ran without an error.
**   lua_run.exe <script.lua>
*/
#include <stdio.h>
#include "lua.h"
#include "lauxlib.h"
#include "lualib.h"

int main(int argc, char** argv) {
  if (argc != 2) {
    fprintf(stderr, "usage: lua_run <script.lua>\n");
    return 2;
  }
  lua_State* L = luaL_newstate();
  if (!L) return 3;
  static const luaL_Reg libs[] = {{LUA_GNAME, luaopen_base}, {LUA_STRLIBNAME, luaopen_string},
                                  {LUA_TABLIBNAME, luaopen_table}, {LUA_MATHLIBNAME, luaopen_math},
                                  {LUA_UTF8LIBNAME, luaopen_utf8}, {NULL, NULL}};
  for (const luaL_Reg* l = libs; l->func; l++) {
    luaL_requiref(L, l->name, l->func, 1);
    lua_pop(L, 1);
  }
  int rc = luaL_dofile(L, argv[1]);
  if (rc != LUA_OK) fprintf(stderr, "error: %s\n", lua_tostring(L, -1));
  lua_close(L);
  return rc == LUA_OK ? 0 : 1;
}
