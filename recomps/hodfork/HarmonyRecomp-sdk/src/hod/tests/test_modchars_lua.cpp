// hod.mod_characters() (the vendored bh_sound.h) with more characters than any fixed list held: the function's own text
// (extract_fn.py writes it to test_modchars_lua.inc) in a real Lua state, 0, 1, 256, 257 and 1000 characters.
// T-recomp-fork-chars-unlimited-table. No game needed.
#include <cstdio>
#include <cstring>
#include <initializer_list>

#include "../behaviour/bh_charuuid.h"
extern "C" {
#include "../behaviour/proxy/hodproxy/behaviour/lua/lua.h"
#include "../behaviour/proxy/hodproxy/behaviour/lua/lauxlib.h"
#include "../behaviour/proxy/hodproxy/behaviour/lua/lualib.h"
}
#include "test_modchars_lua.inc"

static size_t g_have;
static size_t List(bhfork::ModCharacter* out, size_t max) {
  for (size_t i = 0; i < g_have && i < max; ++i) {
    snprintf(out[i].uuid, sizeof out[i].uuid, "%08x-0000-4000-8000-000000000000", unsigned(i));
    snprintf(out[i].voice, sizeof out[i].voice, "C%08X", unsigned(i));
  }
  return g_have;
}

int main() {
  int fail = 0;
  lua_State* L = luaL_newstate();
  lua_register(L, "mod_characters", api_mod_characters);
  auto run = [&](size_t want) {
    char code[400];
    snprintf(code, sizeof code,
             "local t = mod_characters() assert(#t == %zu, 'count ' .. #t) "
             "for i, c in ipairs(t) do assert(#c.uuid == 36) "
             "assert(tonumber(c.uuid:sub(1, 8), 16) == i - 1 and tonumber(c.voice:sub(2), 16) == i - 1) end", want);
    if (luaL_dostring(L, code)) fail++, printf("FAIL %zu characters: %s\n", want, lua_tostring(L, -1));
    lua_settop(L, 0);
  };
  luaL_requiref(L, "_G", luaopen_base, 1);
  luaL_requiref(L, "string", luaopen_string, 1);
  lua_settop(L, 0);
  run(0);   // (no resolver)
  bhfork::g_mod_characters = &List;
  for (size_t n : {size_t(0), size_t(1), size_t(256), size_t(257), size_t(1000)}) g_have = n, run(n);
  lua_close(L);
  if (fail) return 1;
  printf("test_modchars_lua: PASS\n");
  return 0;
}
