r"""Vendors Lua 5.4.9 (work/behaviour_dev/src_lua, sha256 2335b6c5...) into tools/hodproxy/behaviour/lua with the HoD
behaviour engine's patches (spec v0.10-v0.17; the list is written to PATCHES.md there). Each patch is an exact
replacement that must match once. Re-runnable: always starts from the pristine tarball sources.
usage: python -I apply_lua.py [unpacked source folder]"""
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
SRC = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "work", "behaviour_dev", "src_lua", "lua-5.4.9", "src")
DST = os.path.join(ROOT, "tools", "hodproxy", "behaviour", "lua")
SKIP = {"lua.c", "luac.c", "Makefile", "linit.c", "loslib.c", "liolib.c", "loadlib.c", "ldblib.c", "lcorolib.c"}

P = []   # (file, why, old, new)


def patch(f, why, old, new):
    P.append((f, why, old, new))


# --- VM: weak tables, to-be-closed variables, finalizers, emergency collection ------------------------------------
patch("lgc.c", "weak tables removed: the collector treats every table as strong (v0.13)",
      "  const TValue *mode = gfasttm(g, h->metatable, TM_MODE);",
      "  const TValue *mode = NULL;  /* HoD: no weak tables (lbh.h) */")
patch("lparser.c", "the '<close>' attribute is refused by the parser (v0.13/v0.14)",
      """    else if (strcmp(attr, "close") == 0)
      return RDKTOCLOSE;  /* to-be-closed variable */""",
      """    else if (strcmp(attr, "close") == 0)
      luaK_semerror(ls, "to-be-closed variables are not supported");  /* HoD */""")
patch("lvm.c", "OP_TBC raises (second guard behind the parser; luaF_newtbcupval itself is untouched: lauxlib's buffers use lua_toclose from C)",
      """        halfProtect(luaF_newtbcupval(L, ra));""",
      """        halfProtect(luaG_runerror(L, "to-be-closed variables are not supported"));  /* HoD */
        halfProtect(luaF_newtbcupval(L, ra));""")
patch("lvm.c", "a generic for's closing value (its 4th value) must be nil or false: no script __close runs",
      """        halfProtect(luaF_newtbcupval(L, ra + 3));""",
      """        if (l_unlikely(!l_isfalse(s2v(ra + 3))))  /* HoD */
          halfProtect(luaG_runerror(L, "a 'for' closing value is not supported"));
        halfProtect(luaF_newtbcupval(L, ra + 3));""")
patch("lmem.c", "no emergency collection: an allocation the engine refuses is final (v0.13/v0.14)",
      """  if (cantryagain(g)) {
    luaC_fullgc(L, 1);  /* try to free some memory... */
    return callfrealloc(g, block, osize, nsize);  /* try again */
  }
  else return NULL;  /* cannot run an emergency collection */""",
      """  (void)L; (void)block; (void)osize; (void)nsize; (void)g;
  return NULL;  /* HoD: no emergency collection (the engine's refusal is a stop) */""")
patch("lbaselib.c", "setmetatable refuses a metatable with any non-nil raw __gc (v0.14/v0.15)",
      """  if (l_unlikely(luaL_getmetafield(L, 1, "__metatable") != LUA_TNIL))
    return luaL_error(L, "cannot change a protected metatable");
  lua_settop(L, 2);""",
      """  if (l_unlikely(luaL_getmetafield(L, 1, "__metatable") != LUA_TNIL))
    return luaL_error(L, "cannot change a protected metatable");
  if (t == LUA_TTABLE) {  /* HoD: no finalizers */
    lua_pushliteral(L, "__gc");
    if (lua_rawget(L, 2) != LUA_TNIL)
      return luaL_error(L, "__gc metamethods are not supported");
    lua_pop(L, 1);
  }
  lua_settop(L, 2);""")

# --- limits ---------------------------------------------------------------------------------------------------------
patch("llimits.h", "LUAI_MAXCCALLS 64 (C calls and parser nesting, v0.13)",
      """#if !defined(LUAI_MAXCCALLS)
#define LUAI_MAXCCALLS		200
#endif""",
      """#if !defined(LUAI_MAXCCALLS)
#define LUAI_MAXCCALLS		64  /* HoD: was 200 */
#endif""")
patch("luaconf.h", "LUAI_MAXSTACK 65536 slots (v0.12)",
      """#if LUAI_IS32INT
#define LUAI_MAXSTACK		1000000
#else""",
      """#if LUAI_IS32INT
#define LUAI_MAXSTACK		65536  /* HoD: was 1000000 */
#else""")
patch("lvm.c", "MAXTAGLOOP 16 (v0.12)",
      "#define MAXTAGLOOP	2000",
      '#include "lbh.h"\n#define MAXTAGLOOP	BH_MAX_TAGLOOP  /* HoD: was 2000 */')
patch("lstrlib.c", "lstrlib MAXCCALLS 64 (pattern recursion, v0.13)",
      """#if !defined(MAXCCALLS)
#define MAXCCALLS	200
#endif""",
      """#if !defined(MAXCCALLS)
#define MAXCCALLS	64  /* HoD: was 200 */
#endif""")
for fn in ("luaD_pretailcall (lua_State *L, CallInfo *ci, StkId func,\n                                    int narg1, int delta) {\n retry:",
           "CallInfo *luaD_precall (lua_State *L, StkId func, int nresults) {\n retry:"):
    head = fn.replace(" retry:", "")
    patch("ldo.c", "a __call chain is capped at 16 (as Lua 5.5, v0.12)", fn,
          head + "  int calltm = 0;  /* HoD: __call chain length */\n retry:")
patch("ldo.c", "(cap, tail call)",
      """      func = tryfuncTM(L, func);  /* try to get '__call' metamethod */
      /* return luaD_pretailcall(L, ci, func, narg1 + 1, delta); */""",
      """      if (l_unlikely(++calltm > BH_MAX_TAGLOOP))  /* HoD */
        luaG_runerror(L, "'__call' chain too long; possible loop");
      func = tryfuncTM(L, func);  /* try to get '__call' metamethod */
      /* return luaD_pretailcall(L, ci, func, narg1 + 1, delta); */""")
patch("ldo.c", "(cap, call)",
      """      func = tryfuncTM(L, func);  /* try to get '__call' metamethod */
      /* return luaD_precall(L, func, nresults); */""",
      """      if (l_unlikely(++calltm > BH_MAX_TAGLOOP))  /* HoD */
        luaG_runerror(L, "'__call' chain too long; possible loop");
      func = tryfuncTM(L, func);  /* try to get '__call' metamethod */
      /* return luaD_precall(L, func, nresults); */""")
patch("ldo.c", "(lbh.h)", '#include "lzio.h"\n', '#include "lzio.h"\n#include "lbh.h"\n')
patch("ldo.c", "multi-result moves are charged per value (v0.12)",
      "  for (i = 0; i < nres; i++)  /* move all results to correct place */",
      "  if (nres > 8) bh_charge(L, nres);  /* HoD */\n  for (i = 0; i < nres; i++)  /* move all results to correct place */")
patch("ltm.c", "OP_VARARG is charged per value (v0.12)",
      """  int nextra = ci->u.l.nextraargs;
  if (wanted < 0) {
    wanted = nextra;  /* get all extra arguments available */""",
      """  int nextra = ci->u.l.nextraargs;
  if (nextra > 8) bh_charge(L, nextra);  /* HoD */
  if (wanted < 0) {
    wanted = nextra;  /* get all extra arguments available */""")
patch("ltm.c", "(lbh.h)", '#include "lvm.h"\n', '#include "lvm.h"\n#include "lbh.h"\n')

# --- strings: 64 KB cap, long comparisons charged -------------------------------------------------------------------
patch("lstring.c", "every string is capped at 64 KB when created (v0.10)",
      """TString *luaS_newlstr (lua_State *L, const char *str, size_t l) {
  if (l <= LUAI_MAXSHORTLEN)  /* short string? */
    return internshrstr(L, str, l);
  else {
    TString *ts;""",
      """TString *luaS_newlstr (lua_State *L, const char *str, size_t l) {
  if (l <= LUAI_MAXSHORTLEN)  /* short string? */
    return internshrstr(L, str, l);
  else {
    TString *ts;
    if (l_unlikely(l > BH_MAX_STRING))  /* HoD */
      luaG_runerror(L, "string longer than 64 KB");""")
patch("lstring.c", "(lbh.h)", '#include "lstring.h"\n', '#include "lstring.h"\n#include "lbh.h"\n')
patch("lvm.c", "concatenation: the 64 KB cap before the result is made (v0.10)",
      """        if (l_unlikely(l >= MAX_SIZE - sizeof(TString) - tl)) {
          L->top.p = top - total;  /* pop strings to avoid wasting stack */
          luaG_runerror(L, "string length overflow");
        }""",
      """        if (l_unlikely(l >= MAX_SIZE - sizeof(TString) - tl ||
                       l + tl > BH_MAX_STRING)) {  /* HoD */
          L->top.p = top - total;  /* pop strings to avoid wasting stack */
          luaG_runerror(L, "string longer than 64 KB");
        }""")
patch("lvm.c", "long-string comparisons charged per 16 bytes (v0.10)",
      "    return l_strcmp(tsvalue(l), tsvalue(r)) < 0;",
      "    { bh_charge(L, (tsslen(tsvalue(l)) + tsslen(tsvalue(r))) >> 4);  /* HoD */\n"
      "    return l_strcmp(tsvalue(l), tsvalue(r)) < 0; }")
patch("lvm.c", "(<=)",
      "    return l_strcmp(tsvalue(l), tsvalue(r)) <= 0;",
      "    { bh_charge(L, (tsslen(tsvalue(l)) + tsslen(tsvalue(r))) >> 4);  /* HoD */\n"
      "    return l_strcmp(tsvalue(l), tsvalue(r)) <= 0; }")
patch("lvm.c", "(==, long strings)",
      "    case LUA_VLNGSTR: return luaS_eqlngstr(tsvalue(t1), tsvalue(t2));",
      "    case LUA_VLNGSTR:  /* HoD: charged */\n"
      "      if (L) bh_charge(L, tsslen(tsvalue(t1)) >> 4);\n"
      "      return luaS_eqlngstr(tsvalue(t1), tsvalue(t2));")

# --- next/pairs scan ------------------------------------------------------------------------------------------------
patch("ltable.c", "next/pairs charge the slots they scan (v0.13)",
      """  unsigned int i = findindex(L, t, s2v(key), asize);  /* find original key */
  for (; i < asize; i++) {  /* try first array part */
    if (!isempty(&t->array[i])) {  /* a non-empty entry? */
      setivalue(s2v(key), i + 1);
      setobj2s(L, key + 1, &t->array[i]);
      return 1;
    }
  }
  for (i -= asize; cast_int(i) < sizenode(t); i++) {  /* hash part */
    if (!isempty(gval(gnode(t, i)))) {  /* a non-empty entry? */
      Node *n = gnode(t, i);
      getnodekey(L, s2v(key), n);
      setobj2s(L, key + 1, gval(n));
      return 1;
    }
  }
  return 0;  /* no more elements */""",
      """  unsigned int i = findindex(L, t, s2v(key), asize);  /* find original key */
  unsigned int i0 = i;  /* HoD: slots scanned are charged */
  for (; i < asize; i++) {  /* try first array part */
    if (!isempty(&t->array[i])) {  /* a non-empty entry? */
      if (i - i0 >= 16) bh_charge(L, (i - i0) >> 4);
      setivalue(s2v(key), i + 1);
      setobj2s(L, key + 1, &t->array[i]);
      return 1;
    }
  }
  for (i -= asize; cast_int(i) < sizenode(t); i++) {  /* hash part */
    if (!isempty(gval(gnode(t, i)))) {  /* a non-empty entry? */
      Node *n = gnode(t, i);
      if (i + asize - i0 >= 16) bh_charge(L, (i + asize - i0) >> 4);
      getnodekey(L, s2v(key), n);
      setobj2s(L, key + 1, gval(n));
      return 1;
    }
  }
  if (i + asize - i0 >= 16) bh_charge(L, (i + asize - i0) >> 4);
  return 0;  /* no more elements */""")
patch("ltable.c", "(lbh.h)", '#include "lvm.h"\n', '#include "lvm.h"\n#include "lbh.h"\n')
patch("ltable.c", "whole-number keys from 4096 on and floats are hashed with a salt, so that keys from another PC cannot be made to collide",
      r'''static Node *hashint (const Table *t, lua_Integer i) {
  lua_Unsigned ui = l_castS2U(i);
  if (ui <= cast_uint(INT_MAX))
    return hashmod(t, cast_int(ui));
  else
    return hashmod(t, ui);
}
''',
      r'''/* HoD: keys from 4096 on are mixed with a salt of this run: else another PC could send keys that all collide (lbh.h) */
static Node *hashsalted (const Table *t, lua_Unsigned x) {
  x = (x ^ bh_table_salt) * 0xff51afd7ed558ccdull;
  x ^= x >> 32;
  x = (x + bh_table_salt) * 0xc4ceb9fe1a85ec53ull;
  x ^= x >> 32;
  return gnode(t, lmod(cast_uint(x), sizenode(t)));
}


static Node *hashint (const Table *t, lua_Integer i) {
  lua_Unsigned ui = l_castS2U(i);
  if (ui < 4096)  /* HoD */
    return hashmod(t, cast_int(ui));
  else
    return hashsalted(t, ui);
}
''')
patch("ltable.c", "(floats)",
      r'''/*
** Hash for floating-point numbers.
** The main computation should be just
**     n = frexp(n, &i); return (n * INT_MAX) + i
** but there are some numerical subtleties.
** In a two-complement representation, INT_MAX does not has an exact
** representation as a float, but INT_MIN does; because the absolute
** value of 'frexp' is smaller than 1 (unless 'n' is inf/NaN), the
** absolute value of the product 'frexp * -INT_MIN' is smaller or equal
** to INT_MAX. Next, the use of 'unsigned int' avoids overflows when
** adding 'i'; the use of '~u' (instead of '-u') avoids problems with
** INT_MIN.
*/
#if !defined(l_hashfloat)
static int l_hashfloat (lua_Number n) {
  int i;
  lua_Integer ni;
  n = l_mathop(frexp)(n, &i) * -cast_num(INT_MIN);
  if (!lua_numbertointeger(n, &ni)) {  /* is 'n' inf/-inf/NaN? */
    lua_assert(luai_numisnan(n) || l_mathop(fabs)(n) == cast_num(HUGE_VAL));
    return 0;
  }
  else {  /* normal case */
    unsigned int u = cast_uint(i) + cast_uint(ni);
    return cast_int(u <= cast_uint(INT_MAX) ? u : ~u);
  }
}
#endif
''',
      r'''/*
** HoD: floats (never whole numbers: those are integers here) by all their bits, salted
*/
static Node *hashfloat (const Table *t, lua_Number n) {
  lua_Unsigned x;
  memcpy(&x, &n, sizeof(x));
  return hashsalted(t, x);
}
''')
patch("ltable.c", "(their use)", "      return hashmod(t, l_hashfloat(n));", "      return hashfloat(t, n);  /* HoD */")
patch("ltable.c", "(string.h)", "#include <limits.h>\n", "#include <limits.h>\n#include <string.h>\n")
patch("lstate.c", "(the salt is made with the first state)", "  g->seed = luai_makeseed(L);\n",
      "  g->seed = luai_makeseed(L);\n  bh_salt_once(g->seed);  /* HoD */\n")
patch("lstate.c", "(lbh.h)", '#include "lapi.h"\n', '#include "lapi.h"\n#include "lbh.h"\n')

# --- string library -------------------------------------------------------------------------------------------------
patch("lstrlib.c", "(lbh.h)", '#include "lualib.h"\n', '#include "lualib.h"\n#include "lbh.h"\n')
patch("lstrlib.c", "string.sub charged by its result",
      """  if (start <= end)
    lua_pushlstring(L, s + start - 1, (end - start) + 1);""",
      """  if (start <= end) {
    bh_charge(L, ((end - start) + 1) >> 4);  /* HoD */
    lua_pushlstring(L, s + start - 1, (end - start) + 1);
  }""")
patch("lstrlib.c", "string.reverse charged by length",
      """  const char *s = luaL_checklstring(L, 1, &l);
  char *p = luaL_buffinitsize(L, &b, l);
  for (i = 0; i < l; i++)
    p[i] = s[l - i - 1];""",
      """  const char *s = luaL_checklstring(L, 1, &l);
  char *p;
  bh_charge(L, l >> 4);  /* HoD */
  p = luaL_buffinitsize(L, &b, l);
  for (i = 0; i < l; i++)
    p[i] = s[l - i - 1];""")
patch("lstrlib.c", "string.lower charged by length",
      """  char *p = luaL_buffinitsize(L, &b, l);
  for (i=0; i<l; i++)
    p[i] = tolower(uchar(s[i]));""",
      """  char *p;
  bh_charge(L, l >> 4);  /* HoD */
  p = luaL_buffinitsize(L, &b, l);
  for (i=0; i<l; i++)
    p[i] = tolower(uchar(s[i]));""")
patch("lstrlib.c", "string.upper charged by length",
      """  char *p = luaL_buffinitsize(L, &b, l);
  for (i=0; i<l; i++)
    p[i] = toupper(uchar(s[i]));""",
      """  char *p;
  bh_charge(L, l >> 4);  /* HoD */
  p = luaL_buffinitsize(L, &b, l);
  for (i=0; i<l; i++)
    p[i] = toupper(uchar(s[i]));""")
patch("lstrlib.c", "string.rep: a result over 64 KB is refused before it is built; charged by length (v0.2 §7)",
      """  else if (l_unlikely(l + lsep < l || l + lsep > MAXSIZE / n))
    return luaL_error(L, "resulting string too large");
  else {
    size_t totallen = (size_t)n * l + (size_t)(n - 1) * lsep;""",
      """  else if (l_unlikely(l + lsep < l || l + lsep > MAXSIZE / n))
    return luaL_error(L, "resulting string too large");
  else if (l_unlikely((size_t)n * l + (size_t)(n - 1) * lsep > BH_MAX_STRING))  /* HoD */
    return luaL_error(L, "string longer than 64 KB");
  else {
    size_t totallen = (size_t)n * l + (size_t)(n - 1) * lsep;
    bh_charge(L, (totallen >> 4) + n);  /* HoD */""")
patch("lstrlib.c", "string.byte charged per value",
      """  luaL_checkstack(L, n, "string slice too long");
  for (i=0; i<n; i++)""",
      """  luaL_checkstack(L, n, "string slice too long");
  bh_charge(L, n);  /* HoD */
  for (i=0; i<n; i++)""")
patch("lstrlib.c", "string.char charged per value",
      """  luaL_Buffer b;
  char *p = luaL_buffinitsize(L, &b, n);
  for (i=1; i<=n; i++) {
    lua_Unsigned c = (lua_Unsigned)luaL_checkinteger(L, i);""",
      """  luaL_Buffer b;
  char *p;
  bh_charge(L, n);  /* HoD */
  p = luaL_buffinitsize(L, &b, n);
  for (i=1; i<=n; i++) {
    lua_Unsigned c = (lua_Unsigned)luaL_checkinteger(L, i);""")
patch("lstrlib.c", "pattern matching: a step counter charged to the budget (v0.10)",
      """  int matchdepth;  /* control for recursive depth (to avoid C stack overflow) */""",
      """  int matchdepth;  /* control for recursive depth (to avoid C stack overflow) */
  unsigned int bhsteps;  /* HoD: steps not yet charged */""")
patch("lstrlib.c", "(steps in match)",
      """  if (l_unlikely(ms->matchdepth-- == 0))
    luaL_error(ms->L, "pattern too complex");
  init: /* using goto to optimize tail recursion */""",
      """  if (l_unlikely(ms->matchdepth-- == 0))
    luaL_error(ms->L, "pattern too complex");
  init: /* using goto to optimize tail recursion */
  if (l_unlikely(++ms->bhsteps >= 64)) {  /* HoD */
    ms->bhsteps = 0;
    bh_charge(ms->L, 64);
  }""")
patch("lstrlib.c", "(steps in max_expand)",
      """  while (singlematch(ms, s + i, p, ep))
    i++;""",
      """  while (singlematch(ms, s + i, p, ep))
    i++;
  bh_charge(ms->L, (size_t)i >> 4);  /* HoD */""")
patch("lstrlib.c", "(steps reset with the state)",
      """  ms->src_end = s + ls;
  ms->p_end = p + lp;
}""",
      """  ms->src_end = s + ls;
  ms->p_end = p + lp;
  ms->bhsteps = 0;  /* HoD */
}""")
patch("lstrlib.c", "plain find (lmemfind) charges per compared byte (v0.13)",
      """static const char *lmemfind (const char *s1, size_t l1,
                               const char *s2, size_t l2) {
  if (l2 == 0) return s1;  /* empty strings are everywhere */
  else if (l2 > l1) return NULL;  /* avoids a negative 'l1' */
  else {
    const char *init;  /* to search for a '*s2' inside 's1' */
    l2--;  /* 1st char will be checked by 'memchr' */
    l1 = l1-l2;  /* 's2' cannot be found after that */
    while (l1 > 0 && (init = (const char *)memchr(s1, *s2, l1)) != NULL) {
      init++;   /* 1st char is already checked */
      if (memcmp(init, s2+1, l2) == 0)
        return init-1;
      else {  /* correct 'l1' and 's1' to try again */
        l1 -= init-s1;
        s1 = init;
      }
    }
    return NULL;  /* not found */
  }
}""",
      """static const char *lmemfind (lua_State *L, const char *s1, size_t l1,
                               const char *s2, size_t l2) {
  if (l2 == 0) return s1;  /* empty strings are everywhere */
  else if (l2 > l1) return NULL;  /* avoids a negative 'l1' */
  else {
    const char *init;  /* to search for a '*s2' inside 's1' */
    size_t cmp = 0;  /* HoD: bytes compared, charged */
    l2--;  /* 1st char will be checked by 'memchr' */
    l1 = l1-l2;  /* 's2' cannot be found after that */
    while (l1 > 0 && (init = (const char *)memchr(s1, *s2, l1)) != NULL) {
      init++;   /* 1st char is already checked */
      cmp += (size_t)(init - s1) + l2;
      if (memcmp(init, s2+1, l2) == 0) {
        bh_charge(L, cmp >> 4);
        return init-1;
      }
      else {  /* correct 'l1' and 's1' to try again */
        l1 -= init-s1;
        s1 = init;
      }
    }
    bh_charge(L, (cmp + l1) >> 4);
    return NULL;  /* not found */
  }
}""")
patch("lstrlib.c", "(lmemfind call)",
      "    const char *s2 = lmemfind(s + init, ls - init, p, lp);",
      "    const char *s2 = lmemfind(L, s + init, ls - init, p, lp);")
patch("lstrlib.c", "find/match: subject <= 4 KB, pattern <= 128 chars (v0.2 §7)",
      """  const char *p = luaL_checklstring(L, 2, &lp);
  size_t init = posrelatI(luaL_optinteger(L, 3, 1), ls) - 1;
  if (init > ls) {  /* start after string's end? */
    luaL_pushfail(L);  /* cannot find anything */
    return 1;
  }""",
      """  const char *p = luaL_checklstring(L, 2, &lp);
  size_t init = posrelatI(luaL_optinteger(L, 3, 1), ls) - 1;
  if (l_unlikely(ls > BH_MAX_SUBJECT || lp > BH_MAX_PATTERN))  /* HoD */
    return luaL_error(L, "pattern subject over 4 KB or pattern over 128 characters");
  if (init > ls) {  /* start after string's end? */
    luaL_pushfail(L);  /* cannot find anything */
    return 1;
  }""")
patch("lstrlib.c", "gmatch: the same limits",
      """  GMatchState *gm;
  lua_settop(L, 2);  /* keep strings on closure to avoid being collected */""",
      """  GMatchState *gm;
  if (l_unlikely(ls > BH_MAX_SUBJECT || lp > BH_MAX_PATTERN))  /* HoD */
    return luaL_error(L, "pattern subject over 4 KB or pattern over 128 characters");
  lua_settop(L, 2);  /* keep strings on closure to avoid being collected */""")
patch("lstrlib.c", "gsub: the same limits",
      """  luaL_argexpected(L, tr == LUA_TNUMBER || tr == LUA_TSTRING ||
                   tr == LUA_TFUNCTION || tr == LUA_TTABLE, 3,
                      "string/function/table");
  luaL_buffinit(L, &b);""",
      """  luaL_argexpected(L, tr == LUA_TNUMBER || tr == LUA_TSTRING ||
                   tr == LUA_TFUNCTION || tr == LUA_TTABLE, 3,
                      "string/function/table");
  if (l_unlikely(srcl > BH_MAX_SUBJECT || lp > BH_MAX_PATTERN))  /* HoD */
    return luaL_error(L, "pattern subject over 4 KB or pattern over 128 characters");
  luaL_buffinit(L, &b);""")
patch("lstrlib.c", "format: output <= 4 KB; charged by the format's length (v0.2 §7)",
      """  luaL_Buffer b;
  luaL_buffinit(L, &b);
  while (strfrmt < strfrmt_end) {
    if (*strfrmt != L_ESC)""",
      """  luaL_Buffer b;
  bh_charge(L, (sfl >> 4) + top);  /* HoD */
  luaL_buffinit(L, &b);
  while (strfrmt < strfrmt_end) {
    if (l_unlikely(luaL_bufflen(&b) > BH_MAX_FORMAT))  /* HoD */
      return luaL_error(L, "string.format result over 4 KB");
    if (*strfrmt != L_ESC)""")
patch("lstrlib.c", "(format: the last item)",
      """  luaL_pushresult(&b);
  return 1;
}

/* }====================================================== */


/*
** {======================================================
** PACK/UNPACK""",
      """  if (l_unlikely(luaL_bufflen(&b) > BH_MAX_FORMAT))  /* HoD */
    return luaL_error(L, "string.format result over 4 KB");
  luaL_pushresult(&b);
  return 1;
}

/* }====================================================== */


/*
** {======================================================
** PACK/UNPACK""")
patch("lstrlib.c", "pack charges per format item and byte (v0.13)",
      """    KOption opt = getdetails(&h, totalsize, &fmt, &size, &ntoalign);
    totalsize += ntoalign + size;""",
      """    KOption opt = getdetails(&h, totalsize, &fmt, &size, &ntoalign);
    bh_charge(L, 1 + ((size_t)(ntoalign + size) >> 4));  /* HoD */
    totalsize += ntoalign + size;""")
patch("lstrlib.c", "unpack charges per format item and byte (v0.13)",
      """    KOption opt = getdetails(&h, pos, &fmt, &size, &ntoalign);
    luaL_argcheck(L, (size_t)ntoalign + size <= ld - pos, 2,
                    "data string too short");""",
      """    KOption opt = getdetails(&h, pos, &fmt, &size, &ntoalign);
    bh_charge(L, 1 + ((size_t)(ntoalign + size) >> 4));  /* HoD */
    luaL_argcheck(L, (size_t)ntoalign + size <= ld - pos, 2,
                    "data string too short");""")
patch("lstrlib.c", "string.dump removed (v0.2 §7)",
      '  {"dump", str_dump},\n', "")
# --- table library --------------------------------------------------------------------------------------------------
patch("ltablib.c", "(lbh.h)", '#include "lualib.h"\n', '#include "lualib.h"\n#include "lbh.h"\n')
patch("ltablib.c", "table.insert charged per shifted element (v0.10)",
      """      for (i = e; i > pos; i--) {  /* move up elements */
        lua_geti(L, 1, i - 1);""",
      """      for (i = e; i > pos; i--) {  /* move up elements */
        bh_charge(L, 1);  /* HoD */
        lua_geti(L, 1, i - 1);""")
patch("ltablib.c", "table.remove charged per shifted element (v0.10)",
      """  for ( ; pos < size; pos++) {
    lua_geti(L, 1, pos + 1);""",
      """  for ( ; pos < size; pos++) {
    bh_charge(L, 1);  /* HoD */
    lua_geti(L, 1, pos + 1);""")
patch("ltablib.c", "table.move charged per element (v0.10)",
      """      for (i = 0; i < n; i++) {
        lua_geti(L, 1, f + i);""",
      """      for (i = 0; i < n; i++) {
        bh_charge(L, 1);  /* HoD */
        lua_geti(L, 1, f + i);""")
patch("ltablib.c", "(table.move backwards)",
      """      for (i = n - 1; i >= 0; i--) {
        lua_geti(L, 1, f + i);""",
      """      for (i = n - 1; i >= 0; i--) {
        bh_charge(L, 1);  /* HoD */
        lua_geti(L, 1, f + i);""")
patch("ltablib.c", "table.concat charged per element (v0.12)",
      """  for (; i < last; i++) {
    addfield(L, &b, i);""",
      """  for (; i < last; i++) {
    bh_charge(L, 1);  /* HoD */
    addfield(L, &b, i);""")
patch("ltablib.c", "table.unpack charged per value (v0.10)",
      """  for (; i < e; i++) {  /* push arg[i..e - 1] (to avoid overflows) */
    lua_geti(L, 1, i);""",
      """  bh_charge(L, n);  /* HoD */
  for (; i < e; i++) {  /* push arg[i..e - 1] (to avoid overflows) */
    lua_geti(L, 1, i);""")
patch("ltablib.c", "table.sort charged per partition length (v0.3 B)",
      """  while (lo < up) {  /* loop for tail recursion */
    IdxT p;  /* Pivot index */
    IdxT n;  /* to be used later */""",
      """  while (lo < up) {  /* loop for tail recursion */
    IdxT p;  /* Pivot index */
    IdxT n;  /* to be used later */
    bh_charge(L, up - lo);  /* HoD */""")
patch("ltablib.c", "table.pack charged per value",
      """  int n = lua_gettop(L);  /* number of elements to pack */
  lua_createtable(L, n, 1);  /* create result table */""",
      """  int n = lua_gettop(L);  /* number of elements to pack */
  bh_charge(L, n);  /* HoD */
  lua_createtable(L, n, 1);  /* create result table */""")

# --- utf8 library: charged per byte (a bound on code points) --------------------------------------------------------
patch("lutf8lib.c", "(lbh.h)", '#include "lualib.h"\n', '#include "lualib.h"\n#include "lbh.h"\n')
patch("lutf8lib.c", "utf8.len charged by length (v0.13)",
      """  const char *s = luaL_checklstring(L, 1, &len);
  lua_Integer posi = u_posrelat(luaL_optinteger(L, 2, 1), len);
  lua_Integer posj = u_posrelat(luaL_optinteger(L, 3, -1), len);
  int lax = lua_toboolean(L, 4);""",
      """  const char *s = luaL_checklstring(L, 1, &len);
  lua_Integer posi = u_posrelat(luaL_optinteger(L, 2, 1), len);
  lua_Integer posj = u_posrelat(luaL_optinteger(L, 3, -1), len);
  int lax = lua_toboolean(L, 4);
  bh_charge(L, len);  /* HoD */""")
patch("lutf8lib.c", "utf8.codepoint charged by length (v0.13)",
      """  lua_Integer pose = u_posrelat(luaL_optinteger(L, 3, posi), len);
  int lax = lua_toboolean(L, 4);
  int n;""",
      """  lua_Integer pose = u_posrelat(luaL_optinteger(L, 3, posi), len);
  int lax = lua_toboolean(L, 4);
  int n;
  bh_charge(L, len);  /* HoD */""")
patch("lutf8lib.c", "utf8.char charged per value (v0.13)",
      """  int n = lua_gettop(L);  /* number of arguments */
  if (n == 1)  /* optimize common case of single char */""",
      """  int n = lua_gettop(L);  /* number of arguments */
  bh_charge(L, n);  /* HoD */
  if (n == 1)  /* optimize common case of single char */""")
patch("lutf8lib.c", "utf8.offset charged by length (v0.13)",
      """  lua_Integer n  = luaL_checkinteger(L, 2);
  lua_Integer posi = (n >= 0) ? 1 : len + 1;""",
      """  lua_Integer n  = luaL_checkinteger(L, 2);
  lua_Integer posi = (n >= 0) ? 1 : len + 1;
  bh_charge(L, len);  /* HoD */""")
patch("lutf8lib.c", "utf8.codes charged per step (v0.13)",
      """  lua_Unsigned n = (lua_Unsigned)lua_tointeger(L, 2);
  if (n < len) {""",
      """  lua_Unsigned n = (lua_Unsigned)lua_tointeger(L, 2);
  bh_charge(L, 1);  /* HoD */
  if (n < len) {""")

patch("ldebug.c", "an error raised inside the count hook (the engine's stop) calls no message handler: hooks are off there, so a script's xpcall handler would run without any limit",
      """  if (L->errfunc != 0) {  /* is there an error handling function? */""",
      """  if (L->errfunc != 0 && L->allowhook) {  /* HoD: never from inside the count hook (it would run without one) */""")


# --- numbers written in a script --------------------------------------------------------------------------------------
patch("llex.c", "numbers written in a script pass the engine's hook: in an enemy's script they are read as 32-bit floats (bh_enemyscript.h)",
      """    seminfo->r = fltvalue(&obj);
    return TK_FLT;""",
      """    seminfo->r = bh_numeral(ls->L, fltvalue(&obj));  /* HoD */
    return TK_FLT;""")
patch("llex.c", "(lbh.h)", '#include "lzio.h"\n', '#include "lzio.h"\n#include "lbh.h"\n')


def main():
    if os.path.isdir(DST):
        for f in os.listdir(DST):
            if f.endswith((".c", ".h")):
                os.remove(os.path.join(DST, f))
    os.makedirs(DST, exist_ok=True)
    files = {}
    for f in sorted(os.listdir(SRC)):
        if f in SKIP or not f.endswith((".c", ".h")):
            continue
        files[f] = open(os.path.join(SRC, f), encoding="latin-1", newline="").read()
    for f in ("lbh.h", "lbh.c"):
        files[f] = open(os.path.join(HERE, f), encoding="utf-8", newline="").read()
    for f, why, old, new in P:
        t = files[f]
        n = t.count(old)
        if n != 1:
            sys.exit("%s: %r matched %d times (%s)" % (f, old[:60], n, why))
        files[f] = t.replace(old, new)
    for f, t in files.items():
        open(os.path.join(DST, f), "w", encoding="latin-1", newline="").write(t)
    lines = ["# Lua 5.4.9 for the HoD behaviour engine",
             "",
             "Lua 5.4.9 (MIT licence, see the notice in lua.h), from https://www.lua.org/ftp/lua-5.4.9.tar.gz",
             "(sha256 2335b6c582a52654f94612bf10d2f4672805d05329aa6568b1d8cd9e5c6fb8e6), with the patches below,",
             "made by work/behaviour_dev/lua_patch/apply.py (exact replacements; every changed line carries `HoD`).",
             "Left out: lua.c, luac.c, linit.c and the io, os, package, debug and coroutine libraries (spec v0.2 §7).",
             "Added: lbh.h / lbh.c (the engine's charge hook and the hook-count accessor).",
             "",
             "| File | Patch |",
             "| --- | --- |"]
    for f, why, old, new in P:
        lines.append("| %s | %s |" % (f, why))
    open(os.path.join(DST, "PATCHES.md"), "w", encoding="utf-8", newline="\n").write("\n".join(lines) + "\n")
    print("vendored %d files, %d patches into %s" % (len(files), len(P), DST))


if __name__ == "__main__":
    main()
