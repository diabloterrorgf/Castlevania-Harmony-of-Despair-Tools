/*
** lbh.h: the HoD behaviour engine's hooks inside the Lua VM (tools/hodproxy/behaviour/lua/PATCHES.md).
** Not part of Lua. The engine sets bh_charge_hook; the VM and the libraries call bh_charge for work that is
** proportional to their input and runs no VM instructions (pattern steps, table shifts, scans, copies), so the
** instruction budget covers it. The hook may raise (lua_error) when the budget is spent; it never does inside an
** engine API function (it sets a pending stop instead).
*/
#ifndef lbh_h
#define lbh_h

#include <stddef.h>
#include "lua.h"

#define BH_MAX_STRING     (64 * 1024)   /* every string is capped when created (concatenation included) */
#define BH_MAX_SUBJECT    4096          /* pattern functions: subject length */
#define BH_MAX_PATTERN    128           /* pattern functions: pattern length */
#define BH_MAX_FORMAT     4096          /* string.format output */
#define BH_MAX_TAGLOOP    16            /* __index/__newindex chains, and __call chains */

extern void (*bh_charge_hook) (lua_State *L, size_t units);

#define bh_charge(L,n) \
  do { if (bh_charge_hook) bh_charge_hook((L), (size_t)(n)); } while (0)

/* a number with a point or exponent as a script writes it (the lexer): what the engine makes of it (NULL: as it is) */
extern double (*bh_numeral_hook) (lua_State *L, double v);

#define bh_numeral(L,v)  (bh_numeral_hook ? bh_numeral_hook((L), (v)) : (v))

/* the salt of whole-number and float keys in tables (ltable.c hashsalted): made once, with the first state, and the same for all of
** them. 'pairs' gives keys below 4096 in the same order on every PC, others not (as texts, whose hash has a seed) */
extern unsigned long long bh_table_salt;
void bh_salt_once (unsigned int seed);

/* the VM's remaining count to the next count hook (L->hookcount), for the engine's accounting */
LUA_API int bh_hookcount (lua_State *L);

#endif
