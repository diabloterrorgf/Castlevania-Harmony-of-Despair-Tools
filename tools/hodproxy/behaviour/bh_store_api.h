// bh_store_api.h: hod.store (spec v0.22 E) for Lua and WebAssembly, over bh_store.h. Included by bh_api.h.
//   Lua: hod.store.ready/get/set/keys/clear/version/set_version/status/flush/size/writable. set, clear and
//   set_version refused because a newer version of the mod wrote the store (v0.24) return false, "newer mod version".
//   WASM ("hod" imports; caller-supplied buffers as every import since v0.3, which replaced §8.3's hod_alloc; decided
//   2026-11-30 and recorded in the spec's STATUS):
//     store_ready() -> i32                    1 ready
//     store_get(kp, kl, buf, bl) -> i32       the value's JSON length (written when it fits), 0 for nil
//     store_set(kp, kl, jp, jl) -> i32        1 kept, 0 refused; jl 0 deletes
//     store_keys(buf, bl) -> i32              the sorted keys as a JSON array: its length (written when it fits)
//     store_clear() / store_version() / store_set_version(n) / store_status() / store_flush() -> i32
//     store_writable() -> i32                 1 when a write would be kept now (v0.24)
//     store_size(out) -> i32                  used, allowed as two little-endian i32 at out; 1
// Values are JSON text in the store (bh_store.h's canonical form). Every call is metered (v0.21 C: kStoreNodeCost per
// key or table entry and per 64 bytes). Lua functions follow the unprotected-raise rule: checks and charges first
// (they may raise), then plain C with only non-raising Lua calls while C memory is held, then the results.
// OpenHoD, api 2: an item or a character is a value of the store too. Its text is "hoditem:<uuid>" / "hodchar:<uuid>", so
// it is the same thing at a start with other numbers; get gives the value back. One that isn't installed this start reads
// as nil with a second result "not installed" (in a table: that entry is left out, and the same second result); the stored
// text stays until the key is set again. A mod's own string can't begin with either word. A module stores and reads the
// text itself: value_str(v, "uuid") and item() / character_value() of the UUID make one from the other.
#pragma once
#include <algorithm>
#include "bh_store.h"
#include "bh_lua.h"
#include "bh_wasm.h"

namespace bh {

// The rule and hod.is_replay() read the same field (a display handler, or a state's display function: EV_DISPLAY)
static inline bool lm_is_replay(lua_State* L) { return lm_of(L)->cur_event == EV_DISPLAY || lm_of(L)->replay; }
static inline bool wm_is_replay(const WasmMod* wm) { return wm->cur_event == EV_DISPLAY || wm->replay; }

#ifdef HOD_FORK_HOST   // (bh_values_api.h, included after this file)
static inline bool lua_api2(lua_State* L);
static inline bool wasm_api2(IM3Runtime rt);
static const size_t kStoreValueText = 45;   // ("hoditem:", a UUID and the end)
static bool store_value_word(const char* s, size_t n);
static bool store_value_whole(const char* s, size_t n);
static bool store_value_text(uint64_t h, char (&out)[kStoreValueText]);
static uint64_t store_value_of(const Mod& m, const char* s);
static bool store_values_ok(const char* s, size_t n);
#endif

// --- shared by both front ends ------------------------------------------------------------------------------------------

// key = t (taken over; null deletes) in m's store. why: the refusal (false).
// replay: the caller is a display handler (hod.is_replay()): refused first, before any other reason
static bool store_put(Mod& m, const char* k, size_t kn, StoreText* t, const char** why, bool replay = false) {
  ModStore* st = m.store;
  if (!st) {
    stext_drop(t);
    *why = "mod save data is off";
    return false;
  }
  if (replay) {
    store_refused_replay(m, true);
    stext_drop(t);
    *why = "read-only (is_replay)";
    return false;
  }
  if (!store_key_ok(k, kn)) {
    stext_drop(t);
    *why = "keys are 1-64 of a-z 0-9 _ . -";
    return false;
  }
  AcquireSRWLockExclusive(&st->lk);
  bool ok = false;
  if (!st->ready) *why = "not ready (before the store event)";
  else if (store_refused_newer(m)) *why = "newer mod version";
  else if (!store_writable(m)) *why = "read-only";
  else {
    int i = smap_find(st->live, k, kn);
    if (t && i < 0 && st->live.n >= kStoreMaxKeys) *why = "store full (16,384 keys)";
    else if (t && smap_size_with(st->live, k, kn, t->len) > kStoreMaxBytes) *why = "store full";
    else if (!t && i < 0) ok = true;   // (nothing to delete)
    else if (!store_before_change(st)) *why = "no memory";
    else if (!smap_put(st->live, k, kn, t)) *why = "no memory";
    else {
      ok = true;
      t = nullptr;
    }
  }
  ReleaseSRWLockExclusive(&st->lk);
  stext_drop(t);
  return ok;
}

static bool store_clear_all(Mod& m, bool* newer = nullptr, bool replay = false) {
  ModStore* st = m.store;
  if (!st) return false;
  if (replay) {
    store_refused_replay(m, true);
    return false;
  }
  AcquireSRWLockExclusive(&st->lk);
  if (newer) *newer = store_refused_newer(m);
  bool ok = st->ready && store_writable(m) && (st->live.n == 0 || store_before_change(st));
  if (ok && st->live.n) smap_clear(st->live);
  ReleaseSRWLockExclusive(&st->lk);
  return ok;
}

static bool store_set_ver(Mod& m, int64_t v, bool* newer = nullptr, bool replay = false) {
  ModStore* st = m.store;
  if (!st || v < 0 || v > INT32_MAX) return false;
  if (replay) {
    store_refused_replay(m, true);
    return false;
  }
  AcquireSRWLockExclusive(&st->lk);
  if (newer) *newer = store_refused_newer(m);
  bool ok = st->ready && store_writable(m) && (st->live.version == v || store_before_change(st));
  if (ok) st->live.version = (int32_t)v;
  ReleaseSRWLockExclusive(&st->lk);
  return ok;
}

static bool store_can_write(const Mod& m, bool replay = false) {   // (hod.store.writable)
  ModStore* st = m.store;
  if (!st || replay) return false;
  AcquireSRWLockShared(&st->lk);
  bool w = store_writable(m);
  ReleaseSRWLockShared(&st->lk);
  return w;
}

static bool store_is_ready(const Mod& m) {
  ModStore* st = m.store;
  if (!st) return false;
  AcquireSRWLockShared(&st->lk);
  bool r = st->ready;
  ReleaseSRWLockShared(&st->lk);
  return r;
}

static void store_size_of(const Mod& m, uint32_t* used, int32_t* ver) {
  ModStore* st = m.store;
  *used = 0;
  *ver = 0;
  if (!st) return;
  AcquireSRWLockShared(&st->lk);
  if (st->ready) *used = st->live.bytes, *ver = st->live.version;
  ReleaseSRWLockShared(&st->lk);
}

// Copies key's value text into buf (room bl) under the lock: its length (copied when it fits), 0 for nil
static uint32_t store_copy_value(const Mod& m, const char* k, size_t kn, char* buf, size_t bl) {
  ModStore* st = m.store;
  if (!st || !store_key_ok(k, kn)) return 0;
  AcquireSRWLockShared(&st->lk);
  int i = st->ready ? smap_find(st->live, k, kn) : -1;
  uint32_t n = i >= 0 ? st->live.e[i].v->len : 0;
  if (i >= 0 && buf && n <= bl) memcpy(buf, st->live.e[i].v->b, n);
  ReleaseSRWLockShared(&st->lk);
  return n;
}

// The sorted keys as a JSON array into buf (room bl) under the lock: its length (written when it fits); *nk the count
static uint32_t store_copy_keys(const Mod& m, char* buf, size_t bl, int* nk) {
  ModStore* st = m.store;
  *nk = 0;
  if (!st) return 2;
  AcquireSRWLockShared(&st->lk);
  const StoreMap& mp = st->live;
  int n = st->ready ? mp.n : 0;
  uint32_t len = 2;
  for (int i = 0; i < n; i++) len += mp.e[i].klen + 2 + (i ? 1 : 0);
  if (buf && len <= bl) {
    size_t o = 0;
    buf[o++] = '[';
    for (int i = 0; i < n; i++) {
      if (i) buf[o++] = ',';
      buf[o++] = '"';
      memcpy(buf + o, mp.e[i].key, mp.e[i].klen);
      o += mp.e[i].klen;
      buf[o++] = '"';
    }
    buf[o++] = ']';
  }
  *nk = n;
  ReleaseSRWLockShared(&st->lk);
  return len;
}

// A JSON value text (WASM's store_set) -> its canonical StoreText, or null + why
static StoreText* store_text_from_json(const char* p, size_t n, uint32_t* nodes, const char** why) {
  uint32_t root;
  char pw[160];
  *nodes = 0;
  if (n > kStoreMaxBytes) {
    *why = "store full";
    return nullptr;
  }
  DataSet* ds = store_parse((const uint8_t*)p, n, &root, pw, sizeof pw);
  if (!ds) {
    *why = "not JSON";
    return nullptr;
  }
  SBuild b = {nullptr, 0, 0, true};
  StoreText* t = nullptr;
  if (store_value_from(ds, root, b, nodes, why)) {
    t = stext_new(b.p, b.n);
    if (!t) *why = "no memory";
  }
  free(b.p);
  data_free(ds);
  return t;
}

// --- Lua ------------------------------------------------------------------------------------------------------------------

// A canonical value text -> a Lua value (one level of table). Trusted input (bh_store.h made it); raising is allowed
// (only Lua's own memory is in use). gone: set when a value's thing isn't installed this start (api 2).
static const char* sl_push(lua_State* L, const char* s, const char* e, bool* gone);
static const char* sl_string(lua_State* L, const char* s, const char* e) {
  luaL_Buffer B;
  luaL_buffinit(L, &B);
  s++;
  while (s < e && *s != '"') {
    if (*s != '\\') {
      const char* run = s;
      while (s < e && *s != '"' && *s != '\\') s++;
      luaL_addlstring(&B, run, (size_t)(s - run));
      continue;
    }
    s++;
    char c = s < e ? *s++ : 0;
    switch (c) {
      case 'b': luaL_addchar(&B, '\b'); break;
      case 'f': luaL_addchar(&B, '\f'); break;
      case 'n': luaL_addchar(&B, '\n'); break;
      case 'r': luaL_addchar(&B, '\r'); break;
      case 't': luaL_addchar(&B, '\t'); break;
      case 'u': {   // (the canonical form escapes only control characters: \u00XX)
        int v = e - s >= 4 ? hex4((const uint8_t*)s) : -1;
        s += e - s >= 4 ? 4 : 0;
        if (v >= 0 && v < 0x80) luaL_addchar(&B, (char)v);
        break;
      }
      default: luaL_addchar(&B, c);
    }
  }
  luaL_pushresult(&B);
  return s < e ? s + 1 : s;
}
static const char* sl_push(lua_State* L, const char* s, const char* e, bool* gone) {
  if (s >= e) {
    lua_pushnil(L);
    return s;
  }
  switch (*s) {
    case 't': lua_pushboolean(L, 1); return s + 4;
    case 'f': lua_pushboolean(L, 0); return s + 5;
    case '"':
#ifdef HOD_FORK_HOST
      if ((size_t)(e - s) > kStoreValueText && s[kStoreValueText] == '"' && store_value_whole(s + 1, kStoreValueText - 1) && lua_api2(L)) {
        const uint64_t h = store_value_of(*lm_of(L)->mod, s + 1);
        lm_push_handle(L, h);
        if (!h && gone) *gone = true;
        return s + kStoreValueText + 1;
      }
#endif
      return sl_string(L, s, e);
    case '[':
    case '{': {
      bool obj = *s == '{';
      lua_newtable(L);
      s++;
      lua_Integer i = 1;
      while (s < e && *s != ']' && *s != '}') {
        if (*s == ',') s++;
        if (obj) {
          s = sl_string(L, s, e);
          s++;   // (':')
          s = sl_push(L, s, e, gone);
          lua_rawset(L, -3);
        } else {
          s = sl_push(L, s, e, gone);
          lua_rawseti(L, -2, i++);
        }
      }
      return s < e ? s + 1 : s;
    }
    default: {
      const char* q = s;
      bool flt = false;
      while (q < e && (*q == '-' || *q == '+' || *q == '.' || *q == 'e' || *q == 'E' || (*q >= '0' && *q <= '9'))) {
        flt |= *q == '.' || *q == 'e' || *q == 'E';
        q++;
      }
      if (flt) {
        double d = 0;
        parse_double(s, (size_t)(q - s), &d);
        lua_pushnumber(L, (lua_Number)d);
      } else {
        // (the text ends at e without a 0: strtoi64 on it took the digits that happened to follow in memory with it, and
        //  a script's "get, add one, set" then stored that number)
        char t[24];
        size_t n = (size_t)(q - s) < sizeof t - 1 ? (size_t)(q - s) : sizeof t - 1;
        memcpy(t, s, n);
        t[n] = 0;
        lua_pushinteger(L, (lua_Integer)_strtoi64(t, nullptr, 10));
      }
      return q;
    }
  }
}

static ModStore* sl_store(lua_State* L) { return lm_of(L)->mod->store; }

static int api_store_ready(lua_State* L) {
  lm_charge(L, kStoreNodeCost);
  lua_pushboolean(L, store_is_ready(*lm_of(L)->mod));
  return 1;
}

static int api_store_status(lua_State* L) {
  lm_charge(L, kStoreNodeCost);
  lua_pushstring(L, kStoreStatusNames[store_status_of(*lm_of(L)->mod)]);
  return 1;
}

static int api_store_get(lua_State* L) {
  Mod& m = *lm_of(L)->mod;
  size_t kn = 0;
  const char* k = luaL_checklstring(L, 1, &kn);
  lm_charge(L, kStoreNodeCost);
  for (int tries = 0; tries < 4; tries++) {
    uint32_t n = store_copy_value(m, k, kn, nullptr, 0);
    if (!n) {
      lua_pushnil(L);
      return 1;
    }
    char* buf = (char*)lua_newuserdatauv(L, n, 0);   // (Lua's memory: freed by the collector whatever raises)
    uint32_t got = store_copy_value(m, k, kn, buf, n);
    if (!got) {
      lua_pushnil(L);
      return 1;
    }
    if (got == n) {
      lm_charge(L, (size_t)kStoreNodeCost * (1 + n / 64));
      bool gone = false;
      sl_push(L, buf, buf + n, &gone);
      if (!gone) return 1;
      lua_pushliteral(L, "not installed");
      return 2;
    }
    lua_pop(L, 1);   // (changed size meanwhile, on another thread: again)
  }
  lua_pushnil(L);
  return 1;
}

static int api_store_keys(lua_State* L) {
  Mod& m = *lm_of(L)->mod;
  lm_charge(L, kStoreNodeCost);
  for (int tries = 0; tries < 4; tries++) {
    int nk = 0;
    uint32_t n = store_copy_keys(m, nullptr, 0, &nk);
    char* buf = (char*)lua_newuserdatauv(L, n, 0);
    int nk2 = 0;
    uint32_t got = store_copy_keys(m, buf, n, &nk2);
    if (got != n) {
      lua_pop(L, 1);
      continue;
    }
    lm_charge(L, (size_t)kStoreNodeCost * (1 + (size_t)nk2));
    sl_push(L, buf, buf + n, nullptr);
    return 1;
  }
  lua_newtable(L);
  return 1;
}

// One scalar's canonical text into b (no Lua call that raises). false + why: not a store value.
static bool sl_scalar(lua_State* L, int idx, SBuild& b, const char** why) {
  char t[48];
  switch (lua_type(L, idx)) {
    case LUA_TBOOLEAN:
      if (lua_toboolean(L, idx)) b.put("true", 4);
      else b.put("false", 5);
      return true;
    case LUA_TNUMBER:
      if (lua_isinteger(L, idx)) {
        lua_Integer v = lua_tointeger(L, idx);
        if (v > (lua_Integer)kStoreIntMax || v < -(lua_Integer)kStoreIntMax) {
          *why = "an integer past 2^53";
          return false;
        }
        b.put(t, (size_t)snprintf(t, sizeof t, "%lld", (long long)v));
      } else {
        double d = (double)lua_tonumber(L, idx);
        if (!(d == d) || d == HUGE_VAL || d == -HUGE_VAL) {
          *why = "NaN or an infinity";
          return false;
        }
        b.put(t, fmt_double(d, t, sizeof t));
      }
      return true;
    case LUA_TSTRING: {
      size_t n = 0;
      const char* s = lua_tolstring(L, idx, &n);   // (a string already: no conversion, no allocation)
      if (n > kStoreStrMax) {
        *why = "a string over 4 KB";
        return false;
      }
      if (!store_utf8_ok(s, n)) {
        *why = "a string that is not UTF-8";
        return false;
      }
#ifdef HOD_FORK_HOST
      if (store_value_word(s, n) && lua_api2(L)) {
        *why = "a string can't begin with \"hoditem:\" or \"hodchar:\": store the item or character itself";
        return false;
      }
#endif
      sb_jstr(b, s, n);
      return true;
    }
#ifdef HOD_FORK_HOST
    case LUA_TLIGHTUSERDATA: {
      const uint64_t h = lua_api2(L) ? lm_to_handle(L, idx, K_NONE) : 0;
      char u[kStoreValueText];
      if (h && (handle_kind(h) == K_ITEM || handle_kind(h) == K_CHARACTER)) {
        if (!store_value_text(h, u)) {
          *why = "an item or character without a UUID";
          return false;
        }
        sb_jstr(b, u, kStoreValueText - 1);
        return true;
      }
      *why = lua_api2(L) ? "values are booleans, numbers, strings, items, characters or flat tables"
                         : "values are booleans, numbers, strings or flat tables";
      return false;
    }
#endif
    case LUA_TTABLE: *why = "a table inside a table (tables are flat)"; return false;
    default: *why = "values are booleans, numbers, strings or flat tables"; return false;
  }
}

struct SlKv {
  const char* k;
  size_t kn;
  lua_Integer ik;
  size_t voff, vlen;
};

// The value at idx as canonical text into b; *nodes: entries walked. Only non-raising Lua calls (lua_next on an
// unchanged table, lua_type/to*), C memory only in b and kv, which grows to kv_cap (the caller frees both).
static bool sl_value(lua_State* L, int idx, SBuild& b, SlKv*& kv, int& kv_cap, uint32_t* nodes, const char** why) {
  *nodes = 1;
  if (lua_type(L, idx) != LUA_TTABLE) return sl_scalar(L, idx, b, why);
  SBuild vals = {nullptr, 0, 0, true};
  int n = 0, strs = 0;
  bool ok = true;
  lua_pushnil(L);
  while (lua_next(L, idx)) {   // (raw: no __pairs or __index)
    if (n >= kStoreTableMax) {
      *why = "a table of more than 256 entries";
      ok = false;
      lua_pop(L, 2);
      break;
    }
    if (vals.n > kStoreMaxBytes || !array_room(kv, kv_cap, n + 1)) {   // (no need to walk on: the store can't take it)
      *why = vals.n > kStoreMaxBytes ? "store full" : "no memory";
      ok = false;
      lua_pop(L, 2);
      break;
    }
    SlKv& e = kv[n];
    e = {};
    if (lua_type(L, -2) == LUA_TSTRING) {
      e.k = lua_tolstring(L, -2, &e.kn);
      strs++;
      if (!e.kn || e.kn > kStoreKeyMax || !store_utf8_ok(e.k, e.kn)) {
        *why = "table keys are 1-64 bytes of UTF-8";
        ok = false;
      }
    } else if (lua_type(L, -2) == LUA_TNUMBER && lua_isinteger(L, -2)) {
      e.ik = lua_tointeger(L, -2);
    } else {
      *why = "table keys are strings or 1..n";
      ok = false;
    }
    e.voff = vals.n;
    if (ok) ok = sl_scalar(L, -1, vals, why);
    e.vlen = vals.n - e.voff;
    lua_pop(L, 1);
    if (!ok) {
      lua_pop(L, 1);
      break;
    }
    n++;
  }
  if (ok && strs && strs != n) {
    *why = "a table mixes string keys and 1..n";
    ok = false;
  }
  if (ok && !vals.ok) {
    *why = "no memory";
    ok = false;
  }
  if (ok) {
    if (strs)
      std::sort(kv, kv + n, [](const SlKv& a, const SlKv& c) {
        int r = memcmp(a.k, c.k, a.kn < c.kn ? a.kn : c.kn);
        return r ? r < 0 : a.kn < c.kn;
      });
    else
      std::sort(kv, kv + n, [](const SlKv& a, const SlKv& c) { return a.ik < c.ik; });
    for (int i = 0; ok && !strs && i < n; i++)
      if (kv[i].ik != i + 1) {
        *why = "array keys must be 1..n";
        ok = false;
      }
  }
  if (ok) {
    b.put(strs || !n ? "{" : "[", 1);
    for (int i = 0; i < n; i++) {
      if (i) b.put(",", 1);
      if (strs) {
        sb_jstr(b, kv[i].k, kv[i].kn);
        b.put(":", 1);
      }
      b.put(vals.p + kv[i].voff, kv[i].vlen);
    }
    b.put(strs || !n ? "}" : "]", 1);
    if (!b.ok) {
      *why = "no memory";
      ok = false;
    }
  }
  *nodes += (uint32_t)n;
  free(vals.p);
  return ok;
}

// hod.store.set(key, value) -> true, or false + reason (nil deletes)
static int api_store_set(lua_State* L) {
  Mod& m = *lm_of(L)->mod;
  size_t kn = 0;
  const char* k = luaL_checklstring(L, 1, &kn);
  lua_settop(L, 2);
  lm_charge(L, kStoreNodeCost);
  luaL_checkstack(L, 4, "hod.store.set");
  const char* why = nullptr;
  bool ok;
  uint32_t nodes = 1;
  size_t vbytes = 0;
  // phase 2: plain C (no raise while C memory is held)
  bh_engine_enter(L);
  if (lua_isnil(L, 2)) {
    ok = store_put(m, k, kn, nullptr, &why, lm_is_replay(L));
  } else {
    SBuild b = {nullptr, 0, 0, true};
    SlKv* kv = nullptr;
    int kv_cap = 0;
    ok = sl_value(L, 2, b, kv, kv_cap, &nodes, &why);
    free(kv);
    StoreText* t = ok ? stext_new(b.p ? b.p : "", b.n) : nullptr;
    if (ok && !t) why = "no memory", ok = false;
    vbytes = b.n;
    free(b.p);
    if (ok) ok = store_put(m, k, kn, t, &why, lm_is_replay(L));
  }
  bh_engine_leave(L);
  lm_charge(L, (size_t)kStoreNodeCost * (nodes + vbytes / 64));
  lua_pushboolean(L, ok);
  if (ok) return 1;
  lua_pushstring(L, why ? why : "refused");
  return 2;
}

static int api_store_clear(lua_State* L) {
  Mod& m = *lm_of(L)->mod;
  lm_charge(L, kStoreNodeCost * (1 + (m.store ? m.store->live.n / 8 : 0)));
  bool newer = false;
  lua_pushboolean(L, store_clear_all(m, &newer, lm_is_replay(L)));
  if (!newer) return 1;
  lua_pushliteral(L, "newer mod version");
  return 2;
}

static int api_store_version(lua_State* L) {
  lm_charge(L, kStoreNodeCost);
  uint32_t used;
  int32_t ver;
  store_size_of(*lm_of(L)->mod, &used, &ver);
  lua_pushinteger(L, ver);
  return 1;
}

static int api_store_set_version(lua_State* L) {
  lua_Integer v = luaL_checkinteger(L, 1);
  lm_charge(L, kStoreNodeCost);
  bool newer = false;
  lua_pushboolean(L, store_set_ver(*lm_of(L)->mod, (int64_t)v, &newer, lm_is_replay(L)));
  if (!newer) return 1;
  lua_pushliteral(L, "newer mod version");
  return 2;
}

// hod.store.writable() -> bool: a write would be kept now (none of the read-only reasons, v0.22 E and v0.24)
static int api_store_writable(lua_State* L) {
  lm_charge(L, kStoreNodeCost);
  lua_pushboolean(L, store_can_write(*lm_of(L)->mod, lm_is_replay(L)));
  return 1;
}

static int api_store_size(lua_State* L) {
  lm_charge(L, kStoreNodeCost);
  uint32_t used;
  int32_t ver;
  store_size_of(*lm_of(L)->mod, &used, &ver);
  lua_pushinteger(L, used);
  lua_pushinteger(L, kStoreMaxBytes);
  return 2;
}

// flush(): only in stage_end and menu handlers (the game thread), ≤1 per 10 s (v0.22 D)
static int api_store_flush(lua_State* L) {
  LuaMod* lm = lm_of(L);
  lm_charge(L, kStoreNodeCost * 64);
  bool here = lm->cur_event == EV_STAGE_END || lm->cur_event == EV_MENU;
  lua_pushboolean(L, here && store_flush(*lm->mod));
  return 1;
}

static void api_store_open_lua(lua_State* L) {   // (hod.store, on the hod table at the top)
  static const luaL_Reg kStore[] = {{"ready", api_store_ready},   {"get", api_store_get},
                                    {"set", api_store_set},       {"keys", api_store_keys},
                                    {"clear", api_store_clear},   {"version", api_store_version},
                                    {"set_version", api_store_set_version}, {"status", api_store_status},
                                    {"flush", api_store_flush},   {"size", api_store_size},
                                    {"writable", api_store_writable}, {nullptr, nullptr}};
  luaL_newlib(L, kStore);
  lua_setfield(L, -2, "store");
}

// --- WebAssembly ------------------------------------------------------------------------------------------------------------

#define WSTORE_MOD                                    \
  WasmMod* wm = (WasmMod*)m3_GetUserData(runtime); \
  Mod& m = *wm->mod;

m3ApiRawFunction(wapi_store_ready) {
  m3ApiReturnType(int32_t);
  WSTORE_MOD;
  if (!wm_pay(runtime, kStoreNodeCost)) m3ApiTrap(wm_pay_trap(runtime));
  m3ApiReturn(store_is_ready(m) ? 1 : 0);
}

m3ApiRawFunction(wapi_store_get) {
  m3ApiReturnType(int32_t);
  m3ApiGetArgMem(const char*, k);
  m3ApiGetArg(int32_t, kl);
  m3ApiGetArgMem(char*, buf);
  m3ApiGetArg(int32_t, bl);
  if (kl < 0 || bl < 0) m3ApiTrap("hod.store_get: a negative length");
  m3ApiCheckMem(k, (size_t)kl);
  m3ApiCheckMem(buf, (size_t)bl);
  WSTORE_MOD;
  if (!wm_pay(runtime, kStoreNodeCost)) m3ApiTrap(wm_pay_trap(runtime));
  uint32_t n = store_copy_value(m, k, (size_t)kl, buf, (size_t)bl);
  if (n && !wm_pay(runtime, (uint64_t)kStoreNodeCost * (n / 64))) m3ApiTrap(wm_pay_trap(runtime));
  m3ApiReturn((int32_t)n);
}

m3ApiRawFunction(wapi_store_set) {
  m3ApiReturnType(int32_t);
  m3ApiGetArgMem(const char*, k);
  m3ApiGetArg(int32_t, kl);
  m3ApiGetArgMem(const char*, p);
  m3ApiGetArg(int32_t, pl);
  if (kl < 0 || pl < 0) m3ApiTrap("hod.store_set: a negative length");
  m3ApiCheckMem(k, (size_t)kl);
  m3ApiCheckMem(p, (size_t)pl);
  WSTORE_MOD;
  if (!wm_pay(runtime, (uint64_t)kStoreNodeCost * (1 + (uint64_t)pl / 64))) m3ApiTrap(wm_pay_trap(runtime));
  const char* why = nullptr;
  StoreText* t = nullptr;
  if (pl) {
    uint32_t nodes = 0;
    t = store_text_from_json(p, (size_t)pl, &nodes, &why);
    if (!wm_pay(runtime, (uint64_t)kStoreNodeCost * nodes)) {
      stext_drop(t);
      m3ApiTrap(wm_pay_trap(runtime));
    }
    if (!t) m3ApiReturn(0);
#ifdef HOD_FORK_HOST
    if (wasm_api2(runtime) && !store_values_ok(t->b, t->len)) {
      stext_drop(t);
      m3ApiReturn(0);
    }
#endif
  }
  m3ApiReturn(store_put(m, k, (size_t)kl, t, &why, wm_is_replay(wm)) ? 1 : 0);
}

m3ApiRawFunction(wapi_store_keys) {
  m3ApiReturnType(int32_t);
  m3ApiGetArgMem(char*, buf);
  m3ApiGetArg(int32_t, bl);
  if (bl < 0) m3ApiTrap("hod.store_keys: a negative length");
  m3ApiCheckMem(buf, (size_t)bl);
  WSTORE_MOD;
  int nk = 0;
  uint32_t n = store_copy_keys(m, buf, (size_t)bl, &nk);
  if (!wm_pay(runtime, (uint64_t)kStoreNodeCost * (1 + (uint64_t)nk))) m3ApiTrap(wm_pay_trap(runtime));
  m3ApiReturn((int32_t)n);
}

m3ApiRawFunction(wapi_store_clear) {
  m3ApiReturnType(int32_t);
  WSTORE_MOD;
  if (!wm_pay(runtime, kStoreNodeCost * (1 + (m.store ? m.store->live.n / 8 : 0)))) m3ApiTrap(wm_pay_trap(runtime));
  m3ApiReturn(store_clear_all(m, nullptr, wm_is_replay(wm)) ? 1 : 0);
}

m3ApiRawFunction(wapi_store_version) {
  m3ApiReturnType(int32_t);
  WSTORE_MOD;
  if (!wm_pay(runtime, kStoreNodeCost)) m3ApiTrap(wm_pay_trap(runtime));
  uint32_t used;
  int32_t ver;
  store_size_of(m, &used, &ver);
  m3ApiReturn(ver);
}

m3ApiRawFunction(wapi_store_set_version) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, v);
  WSTORE_MOD;
  if (!wm_pay(runtime, kStoreNodeCost)) m3ApiTrap(wm_pay_trap(runtime));
  m3ApiReturn(store_set_ver(m, v, nullptr, wm_is_replay(wm)) ? 1 : 0);
}

m3ApiRawFunction(wapi_store_status) {
  m3ApiReturnType(int32_t);
  WSTORE_MOD;
  if (!wm_pay(runtime, kStoreNodeCost)) m3ApiTrap(wm_pay_trap(runtime));
  m3ApiReturn((int32_t)store_status_of(m));
}

m3ApiRawFunction(wapi_store_flush) {
  m3ApiReturnType(int32_t);
  WSTORE_MOD;
  if (!wm_pay(runtime, kStoreNodeCost * 64)) m3ApiTrap(wm_pay_trap(runtime));
  bool here = wm->cur_event == EV_STAGE_END || wm->cur_event == EV_MENU;
  m3ApiReturn(here && store_flush(m) ? 1 : 0);
}

m3ApiRawFunction(wapi_store_writable) {
  m3ApiReturnType(int32_t);
  WSTORE_MOD;
  if (!wm_pay(runtime, kStoreNodeCost)) m3ApiTrap(wm_pay_trap(runtime));
  m3ApiReturn(store_can_write(m, wm_is_replay(wm)) ? 1 : 0);
}

m3ApiRawFunction(wapi_store_size) {
  m3ApiReturnType(int32_t);
  m3ApiGetArgMem(uint8_t*, out);
  m3ApiCheckMem(out, 8);
  WSTORE_MOD;
  if (!wm_pay(runtime, kStoreNodeCost)) m3ApiTrap(wm_pay_trap(runtime));
  uint32_t used;
  int32_t ver;
  store_size_of(m, &used, &ver);
  uint32_t allowed = kStoreMaxBytes;
  memcpy(out, &used, 4);   // (wasm is little-endian, as x64)
  memcpy(out + 4, &allowed, 4);
  m3ApiReturn(1);
}

#undef WSTORE_MOD

}  // namespace bh
