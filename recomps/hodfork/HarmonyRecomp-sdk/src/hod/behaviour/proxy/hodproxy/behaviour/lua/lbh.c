/*
** lbh.c: the HoD behaviour engine's hooks inside the Lua VM (see lbh.h). Not part of Lua.
*/
#define LUA_CORE

#include "lprefix.h"

#include "lua.h"

#include "lstate.h"
#include "lbh.h"

void (*bh_charge_hook) (lua_State *L, size_t units) = NULL;
double (*bh_numeral_hook) (lua_State *L, double v) = NULL;

unsigned long long bh_table_salt = 0;

void bh_salt_once (unsigned int seed) {
  unsigned long long s = (seed + 1ull) * 0x9e3779b97f4a7c15ull;
  __sync_val_compare_and_swap(&bh_table_salt, 0ull, s | 1);  /* (two threads may make their first state at once) */
}

LUA_API int bh_hookcount (lua_State *L) {
  return L->hookcount;
}
