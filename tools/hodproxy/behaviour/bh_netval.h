// bh_netval.h: a value a mod sends to the other PCs or gets from them (T-recomp-fork-nolimit-net-values), included by
// bh_api.h inside namespace bh before bh_net.h. On OpenHoD: nil, a boolean, a number (whole ones stay whole, 64 bits; fractions
// are doubles), a text of any length, a table of those with tables inside it, and in an api 2 mod an item or a character
// (it goes by its UUID: the same thing on the other PC, nil when that PC doesn't have it). The older proxy sends only whole
// numbers of 8 or 16 bits: its calls check that before they make one.
//
// NetVal is small and freely copied: nil, a boolean and a number are in it; a text or table is kept in a store under a number
// (its packed bytes; the same bytes have one entry). An entry goes when it was not used for kNvKeepMs, or, the oldest first,
// when all of them take more than kNvBytes, unless it is pinned (a state's or a stream's current value). So an event that waits
// for its mod's lock still finds it; one whose value is gone gets nil.
//
// Packed: one tagged value (bh_sharedstore.h's tags, little-endian), SV_NIL and SV_NAMED besides, and tables may hold tables.
// What comes from another PC is checked whole (nv_check) before anything reads it.
#pragma once
// (included by bh_api.h inside namespace bh)

static const uint8_t SV_NIL = 0, SV_NAMED = 8;   // (SV_NAMED: a store text, "hoditem:<uuid>" or "hodchar:<uuid>")
static const int kNvEntryCost = 8;               // (as kSharedEntryCost, which comes later)
static const int kNvNamedCost = 64;              // an item's or character's name to look up (a few microseconds)
static const int kNvDepth = 32;                  // tables inside tables
static const uint64_t kNvKeepMs = 10000;
static const size_t kNvBytes = 64u << 20;
typedef std::vector<uint8_t> NvBytes;
typedef std::shared_ptr<const NvBytes> NvRef;

enum NvType : uint8_t { NV_NONE, NV_INT, NV_NUM, NV_BOOL, NV_BLOB, NV_LATE };
struct NetVal {   // (all zero: nil)
  uint8_t t;
  union {
    int64_t i;    // NV_INT; NV_BOOL 0/1; NV_BLOB: its number in the store; NV_LATE: the sender's number, not here yet
    double d;
  };
};
static inline NetVal nv_int(int64_t v) { NetVal n = {}; return n.t = NV_INT, n.i = v, n; }
static inline NetVal nv_num(double v) { NetVal n = {}; return n.t = NV_NUM, n.d = v, n; }
static inline NetVal nv_bool(bool v) { NetVal n = {}; return n.t = NV_BOOL, n.i = v, n; }
static inline int64_t nv_whole(const NetVal& v) { return v.t == NV_INT || v.t == NV_BOOL ? v.i : 0; }   // (what an i32 of WebAssembly gets)
static inline bool nv_same(const NetVal& a, const NetVal& b) { return a.t == b.t && (!a.t || a.i == b.i); }
static inline bool nv_byte(const NetVal& v) { return !v.t || (v.t == NV_INT && v.i >= 0 && v.i <= 255); }

// --- the store ---------------------------------------------------------------------------------------------------------
struct NvEntry {
  NvRef b;
  uint64_t ms;
  uint32_t pins;
};
struct NvStore {
  SRWLOCK lk = SRWLOCK_INIT;
  std::unordered_map<uint32_t, NvEntry> m;
  std::unordered_multimap<size_t, uint32_t> by_hash;   // of the bytes
  size_t bytes = 0;
  uint32_t last = 0;
  uint64_t swept = 0;
  static size_t hash(const NvBytes& b) { return std::hash<std::string_view>()({(const char*)b.data(), b.size()}); }
  std::unordered_map<uint32_t, NvEntry>::iterator drop(std::unordered_map<uint32_t, NvEntry>::iterator i) {
    auto r = by_hash.equal_range(hash(*i->second.b));
    for (auto h = r.first; h != r.second; ++h)
      if (h->second == i->first) {
        by_hash.erase(h);
        break;
      }
    bytes -= i->second.b->size();
    return m.erase(i);
  }
};
static NvStore& nv_store() {   // (made at its first use: nothing runs at the DLL's start)
  static NvStore* s = new NvStore();
  return *s;
}
static NetVal nv_keep(NvBytes&& b) {
  NvStore& s = nv_store();
  const uint64_t now = now_ms();
  const size_t hash = NvStore::hash(b), size = b.size();
  NetVal v = {};
  v.t = NV_BLOB;
  AcquireSRWLockExclusive(&s.lk);
  auto same = s.by_hash.equal_range(hash);
  for (auto h = same.first; h != same.second; ++h) {
    NvEntry& e = s.m[h->second];
    if (*e.b != b) continue;
    e.ms = now, v.i = h->second;
    ReleaseSRWLockExclusive(&s.lk);
    return v;
  }
  if (now - s.swept > 1000) {
    s.swept = now;
    for (auto i = s.m.begin(); i != s.m.end();)
      i = !i->second.pins && now > i->second.ms + kNvKeepMs ? s.drop(i) : std::next(i);
  }
  while (s.bytes + size > kNvBytes) {
    auto old = s.m.end();
    for (auto i = s.m.begin(); i != s.m.end(); ++i)
      if (!i->second.pins && (old == s.m.end() || i->second.ms < old->second.ms)) old = i;
    if (old == s.m.end()) break;
    s.drop(old);
  }
  while (!++s.last || s.m.count(s.last)) {}
  s.m[s.last] = {std::make_shared<const NvBytes>(std::move(b)), now, 0};
  s.by_hash.emplace(hash, s.last);
  s.bytes += size;
  v.i = s.last;
  ReleaseSRWLockExclusive(&s.lk);
  return v;
}
static NvRef nv_ref(const NetVal& v) {   // (null: no text or table, or gone)
  if (v.t != NV_BLOB) return nullptr;
  NvStore& s = nv_store();
  NvRef r;
  AcquireSRWLockExclusive(&s.lk);
  auto i = s.m.find((uint32_t)v.i);
  if (i != s.m.end()) i->second.ms = now_ms(), r = i->second.b;
  ReleaseSRWLockExclusive(&s.lk);
  return r;
}
static void nv_pin(const NetVal& v, int by) {
  if (v.t != NV_BLOB) return;
  NvStore& s = nv_store();
  AcquireSRWLockExclusive(&s.lk);
  auto i = s.m.find((uint32_t)v.i);
  if (i != s.m.end()) i->second.pins += (uint32_t)by, i->second.ms = now_ms();
  ReleaseSRWLockExclusive(&s.lk);
}
// at = v, pinned while it is there
static void nv_hold(NetVal& at, const NetVal& v) {
  if (nv_same(at, v)) return;
  nv_pin(v, 1), nv_pin(at, -1);
  at = v;
}

// --- packing -----------------------------------------------------------------------------------------------------------
static void nv_put(NvBytes& b, const void* p, size_t n) { b.insert(b.end(), (const uint8_t*)p, (const uint8_t*)p + n); }
static void nv_pack(NvBytes& b, const NetVal& v) {   // (behind what is there)
  switch (v.t) {
    case NV_INT: b.push_back(SV_INT), nv_put(b, &v.i, 8); break;
    case NV_NUM: b.push_back(SV_NUM), nv_put(b, &v.d, 8); break;
    case NV_BOOL: b.push_back(v.i ? SV_TRUE : SV_FALSE); break;
    case NV_BLOB:
      if (NvRef r = nv_ref(v)) {
        nv_put(b, r->data(), r->size());
        break;
      }
      [[fallthrough]];
    default: b.push_back(SV_NIL); break;
  }
}
// One packed value at *at: moved past it. False: not one (too deep, cut, a key that is none)
static bool nv_skip(const uint8_t* b, size_t len, size_t* at, bool key, int depth) {
  if (*at >= len) return false;
  const uint8_t t = b[(*at)++];
  uint32_t n = 0;
  switch (t) {
    case SV_NIL: case SV_FALSE: case SV_TRUE: return !key;
    case SV_INT: case SV_NUM:
      if (len - *at < 8 || (key && t != SV_INT)) return false;
      *at += 8;
      return true;
    case SV_STR: case SV_NAMED:
      if (len - *at < 4) return false;
      memcpy(&n, b + *at, 4), *at += 4;
      if (len - *at < n || (t == SV_NAMED && (key || n != 44))) return false;
      *at += n;
      return true;
    case SV_TABLE:
      if (key || depth >= kNvDepth || len - *at < 4) return false;
      memcpy(&n, b + *at, 4), *at += 4;
      if (n > (len - *at) / 2) return false;   // (a pair takes at least that)
      for (uint32_t k = 0; k < n; k++)
        if (!nv_skip(b, len, at, true, depth + 1) || !nv_skip(b, len, at, false, depth + 1)) return false;
      return true;
    default: return false;
  }
}
// n packed values, and nothing behind them
static bool nv_check(const uint8_t* b, size_t len, int n) {
  size_t at = 0;
  for (int k = 0; k < n; k++)
    if (!nv_skip(b, len, &at, false, 0)) return false;
  return at == len;
}
// The next of a run of checked values
static NetVal nv_unpack(const uint8_t* b, size_t len, size_t* at) {
  const size_t from = *at;
  if (!nv_skip(b, len, at, false, 0)) return NetVal{};
  NetVal v = {};
  switch (b[from]) {
    case SV_NIL: return v;
    case SV_FALSE: case SV_TRUE: return nv_bool(b[from] == SV_TRUE);
    case SV_INT: return v.t = NV_INT, memcpy(&v.i, b + from + 1, 8), v;
    case SV_NUM: return v.t = NV_NUM, memcpy(&v.d, b + from + 1, 8), v;
    default: return nv_keep(NvBytes(b + from, b + *at));
  }
}

// What came from another PC under a number: one value (a stream's) or two (a state's), checked and kept once; n 0: damaged.
// They stay in the store for as long as this does.
struct NvGot {
  NetVal v[2] = {};
  int n = 0;
  NvGot() = default;
  NvGot(const NvGot&) = delete;
  NvGot& operator=(const NvGot&) = delete;
  ~NvGot() {
    for (int k = 0; k < n; k++) nv_pin(v[k], -1);
  }
};
static std::shared_ptr<const NvGot> nv_got(const NvBytes& b) {
  auto g = std::make_shared<NvGot>();
  const int n = nv_check(b.data(), b.size(), 1) ? 1 : nv_check(b.data(), b.size(), 2) ? 2 : 0;
  size_t at = 0;
  for (; g->n < n; g->n++) g->v[g->n] = nv_unpack(b.data(), b.size(), &at), nv_pin(g->v[g->n], 1);
  return g;
}
// What a checked value takes once it is Lua's: the bytes the allocator gives (a text its length and 25; a table 56 and its slots,
// 24 each, which double up from a smaller table, so 48), and what that costs the handler it is made in (nv_push_run's and
// nv_push_packed's charges, and the allocator's own: bh_lua.h lm_alloc). A text longer than a script may have (lua/lbh.h: 64 KB)
// would stop the mod: no value with one is ever made
static const size_t kNvMaxText = BH_MAX_STRING;
struct NvNeed {
  size_t bytes, cost;
};
static NvNeed nv_need(const NvBytes& b) {
  size_t entries = 0, at = 0, bytes = 0, named = 0;
  for (uint64_t left = 1; left && at < b.size(); left--) {
    const uint8_t t = b[at++];
    uint32_t n = 0;
    if (t == SV_INT || t == SV_NUM) at += 8;
    if (t != SV_STR && t != SV_NAMED && t != SV_TABLE) continue;
    memcpy(&n, b.data() + at, 4), at += 4;
    if (t == SV_TABLE) entries += n, left += 2 * (uint64_t)n, bytes += 56 + (n ? 48 * (size_t)std::bit_ceil((uint64_t)n) : 0);
    else if (n > kNvMaxText) return {SIZE_MAX, SIZE_MAX};
    else at += n, bytes += (size_t)n + 25, named += t == SV_NAMED;
  }
  return {bytes, entries * kNvEntryCost + named * kNvNamedCost + b.size() / 16 + bytes / kBytesPerInstr};
}
// The most a sent value may cost, so that a handler on the other PC has room for two of them and its own work (about 4,000
// entries, 700 items or 470 KB of texts): said where it is sent, since there the script still hears it. What comes with more is a
// changed client's: nil (nv_push).
static const size_t kNvMostCost = (size_t)kHandlerBudget * 3 / 10;
static const char kNvTooLarge[] = "the value is too large for a handler on the other PC (about 4000 table entries, 700 items or characters, or 470 KB of texts of 64 KB at most): send it in parts";

// --- Lua ---------------------------------------------------------------------------------------------------------------
#ifdef HOD_FORK_HOST
static uint64_t nv_thing(lua_State* L, int idx) {   // (an item or character of an api 2 mod, 0)
  const uint64_t h = lua_api2(L) ? lm_to_handle(L, idx, K_NONE) : 0;
  return h && (handle_kind(h) == K_ITEM || handle_kind(h) == K_CHARACTER) ? h : 0;
}
// Phase 1: the packed size of the value at idx; raises for what can't be sent. Only here may a call raise
static size_t nv_size(lua_State* L, int idx, const char* fn, int depth) {
  switch (lua_type(L, idx)) {
    case LUA_TNIL: case LUA_TNONE: case LUA_TBOOLEAN: return 1;
    case LUA_TNUMBER: return 9;
    case LUA_TSTRING: return 5 + (size_t)lua_rawlen(L, idx);
    case LUA_TLIGHTUSERDATA:
      if (nv_thing(L, idx)) return 5 + 44;
      break;
    case LUA_TTABLE: {
      if (depth >= kNvDepth) luaL_error(L, "%s: tables more than %d deep (or one that holds itself)", fn, kNvDepth);
      luaL_checkstack(L, 4, fn);
      idx = lua_absindex(L, idx);
      size_t size = 5;
      lua_pushnil(L);
      while (lua_next(L, idx)) {   // (raw: no metamethod)
        lm_charge(L, kNvEntryCost);
        if (lua_type(L, -2) != LUA_TSTRING && !lua_isinteger(L, -2)) luaL_error(L, "%s: table keys are texts or whole numbers", fn);
        size += (lua_type(L, -2) == LUA_TSTRING ? 5 + (size_t)lua_rawlen(L, -2) : 9) + nv_size(L, lua_gettop(L), fn, depth + 1);
        lua_pop(L, 1);
      }
      return size;
    }
    default: break;
  }
  luaL_error(L, "%s: a value is nil, a boolean, a number, a text, a table of those%s, not a %s", fn,
             lua_api2(L) ? ", an item or a character" : "", luaL_typename(L, idx));
  return 0;
}
// Phase 2: the bytes (nothing here raises: lua_next over an unchanged table, lua_tolstring of texts)
static void nv_write(lua_State* L, int idx, NvBytes& b) {
  switch (lua_type(L, idx)) {
    case LUA_TBOOLEAN: b.push_back(lua_toboolean(L, idx) ? SV_TRUE : SV_FALSE); break;
    case LUA_TNUMBER: nv_pack(b, lua_isinteger(L, idx) ? nv_int((int64_t)lua_tointeger(L, idx)) : nv_num((double)lua_tonumber(L, idx))); break;
    case LUA_TSTRING: {
      size_t n = 0;
      const char* s = lua_tolstring(L, idx, &n);
      const uint32_t k = (uint32_t)n;
      b.push_back(SV_STR), nv_put(b, &k, 4), nv_put(b, s, n);
      break;
    }
    case LUA_TLIGHTUSERDATA: {
      char text[kStoreValueLen + 1];
      const uint32_t k = (uint32_t)kStoreValueLen;
      const uint64_t h = nv_thing(L, idx);
      if (h && store_value_text(h, text)) b.push_back(SV_NAMED), nv_put(b, &k, 4), nv_put(b, text, kStoreValueLen);
      else b.push_back(SV_NIL);
      break;
    }
    case LUA_TTABLE: {
      idx = lua_absindex(L, idx);
      b.push_back(SV_TABLE);
      const size_t count = b.size();
      uint32_t n = 0;
      nv_put(b, &n, 4);
      lua_pushnil(L);
      while (lua_next(L, idx)) {
        nv_write(L, lua_gettop(L) - 1, b), nv_write(L, lua_gettop(L), b);
        n++;
        lua_pop(L, 1);
      }
      memcpy(b.data() + count, &n, 4);
      break;
    }
    default: b.push_back(SV_NIL); break;
  }
}
// The value at idx (raises for what can't be sent, and past the mod's own memory)
static NetVal nv_from_lua(lua_State* L, int idx, const char* fn) {
  switch (lua_type(L, idx)) {
    case LUA_TNIL: case LUA_TNONE: return NetVal{};
    case LUA_TBOOLEAN: return nv_bool(lua_toboolean(L, idx) != 0);
    case LUA_TNUMBER: {
      const double d = (double)lua_tonumber(L, idx);   // (5.0 is 5, as it was while only 0-65535 could be sent)
      if (lua_isinteger(L, idx) || (d >= 0 && d <= 65535 && d == std::floor(d))) return nv_int((int64_t)lua_tointeger(L, idx));
      return nv_num(d);
    }
    default: break;
  }
  const size_t size = nv_size(L, idx, fn, 0);
  if (size > lm_of(L)->mod->mem.cap) luaL_error(L, "%s: the value is larger than the mod's memory", fn);
  lm_charge(L, size / 16);
  bh_engine_enter(L);
  NetVal v = {};
  size_t cost = 0;
  {
    NvBytes b;
    b.reserve(size);
    nv_write(L, idx, b);
    cost = nv_need(b).cost;
    if (cost <= kNvMostCost) v = nv_keep(std::move(b));
  }
  bh_engine_leave(L);
  if (cost > kNvMostCost) luaL_error(L, "%s: %s", fn, kNvTooLarge);
  return v;
}
#endif

// Pushes one checked packed value. Inside a protected call only: it allocates
static void nv_push_packed(lua_State* L, const uint8_t* b, size_t len, size_t* at) {
  luaL_checkstack(L, 4, "a value from another PC");
  const uint8_t t = b[(*at)++];
  uint32_t n = 0;
  int64_t i = 0;
  double d = 0;
  switch (t) {
    case SV_FALSE: case SV_TRUE: lua_pushboolean(L, t == SV_TRUE); return;
    case SV_INT: memcpy(&i, b + *at, 8), *at += 8, lua_pushinteger(L, (lua_Integer)i); return;
    case SV_NUM: memcpy(&d, b + *at, 8), *at += 8, lua_pushnumber(L, d); return;
    case SV_STR: memcpy(&n, b + *at, 4), *at += 4 + (size_t)n, lua_pushlstring(L, (const char*)b + *at - n, n); return;
    case SV_NAMED: {
      memcpy(&n, b + *at, 4), *at += 4 + (size_t)n;
#ifdef HOD_FORK_HOST
      lm_charge(L, kNvNamedCost);
      char s[kStoreValueLen + 1] = {};
      memcpy(s, b + *at - n, kStoreValueLen);
      const uint64_t h = lua_api2(L) && store_value_whole(s, kStoreValueLen) ? store_value_of(*lm_of(L)->mod, s) : 0;
      if (h) return lm_push_handle(L, h);
#endif
      lua_pushnil(L);
      return;
    }
    case SV_TABLE:
      memcpy(&n, b + *at, 4), *at += 4;
      lua_createtable(L, 0, (int)n);   // (room for every key at once, as nv_need has it: a table that has to grow is made anew each
                                       //  time, and one that is full of keys whose values went is so for every key; n: nv_skip)
      for (; n; n--) {
        lm_charge(L, kNvEntryCost);
        nv_push_packed(L, b, len, at), nv_push_packed(L, b, len, at);
        if (lua_isnil(L, -1)) lua_pop(L, 2);   // (an item that isn't here, or a changed client's)
        else lua_rawset(L, -3);
      }
      return;
    default: lua_pushnil(L); return;
  }
}
static int nv_push_run(lua_State* L) {   // (1: the bytes; its own call, so that a raise leaves nv_push in charge of them)
  const NvBytes& b = *(const NvBytes*)lua_touserdata(L, 1);
  size_t at = 0;
  lm_charge(L, b.size() / 16);
  nv_push_packed(L, b.data(), b.size(), &at);
  return 1;
}
static void nv_push(lua_State* L, const NetVal& v) {
  switch (v.t) {
    case NV_INT: lua_pushinteger(L, (lua_Integer)v.i); return;
    case NV_NUM: lua_pushnumber(L, v.d); return;
    case NV_BOOL: lua_pushboolean(L, v.i != 0); return;
    case NV_BLOB: break;
    default: lua_pushnil(L); return;
  }
  int r = LUA_OK;
  bool have = false;
  {
    NvRef b = nv_ref(v);
    // (one that would not fit the mod's memory once it is Lua's: nil, never the end of the mod)
    const Mod& m = *lm_of(L)->mod;
    const size_t used = m.mem.total.load();
    // (a table's slots are at least its bytes: past the budget by its size alone it isn't walked)
    const LuaMod* lm = lm_of(L);
    const NvNeed need = b && b->size() / 16 <= (size_t)kHandlerBudget ? nv_need(*b) : NvNeed{SIZE_MAX, SIZE_MAX};
    if (b && need.bytes > m.mem.cap - (used < m.mem.cap ? used : m.mem.cap)) b = nullptr;
    // (nor one that no script can have sent, nor one that takes more than half of what the handler may still do: it is stopped for
    //  good when that is spent)
    if (b && need.cost > kNvMostCost) b = nullptr;
    if (b && lm->active && (lm->budget_left <= 0 || need.cost > (size_t)lm->budget_left / 2)) {
      static std::atomic<bool> s_said{false};
      if (!s_said.exchange(true)) mod_log(*lm->mod, "a value from another PC is too large for this handler: nil (said once)");
      b = nullptr;
    }
    if (b) {
      have = true;
      lua_pushcfunction(L, nv_push_run), lua_pushlightuserdata(L, (void*)b.get());
      // (making it isn't the script's own time: a slow PC must not stop the handler. Its cost is bounded)
      Exclusion e;
      TimeGuard* g = lm->active ? &lm_of(L)->guard : nullptr;
      if (g) exclusion_begin(e, *g, true);
      r = lua_pcall(L, 1, 1, 0);
      if (g) exclusion_end(e);
    }
  }
  if (!have) lua_pushnil(L);
  else if (r != LUA_OK) lua_error(L);   // (the store's reference is given back first)
}

// --- event arguments ------------------------------------------------------------------------------------------------------
static EmitArg nv_arg(const NetVal& v) {
  EmitArg a = {EmitArg::NIL, {}};
  if (v.t == NV_INT) a.t = EmitArg::INT, a.i = v.i;
  else if (v.t == NV_NUM) a.t = EmitArg::NUM, a.d = v.d;
  else if (v.t == NV_BOOL) a.t = EmitArg::BOOL, a.b = v.i != 0;
  else if (v.t == NV_BLOB) a.t = EmitArg::VAL, a.i = v.i;
  return a;
}
static NetVal nv_of_arg(const EmitArg& a) {
  NetVal v = {};
  return a.t == EmitArg::INT ? nv_int(a.i) : a.t == EmitArg::NUM ? nv_num(a.d) : a.t == EmitArg::BOOL ? nv_bool(a.b)
         : a.t == EmitArg::VAL ? (v.t = NV_BLOB, v.i = a.i, v) : v;
}
// In the handler's protected call: emit_push left nil for a text or table (it may not allocate); here it is made. The
// arguments are the stack's first n values
static void nv_args_fill(lua_State* L, const EmitArg* a, int n) {
  for (int k = 0; a && k < n; k++)
    if (a[k].t == EmitArg::VAL) nv_push(L, nv_of_arg(a[k])), lua_replace(L, k + 1);
}
// A value for the log
static const char* nv_text(const NetVal& v, char* b, size_t n) {
  switch (v.t) {
    case NV_INT: snprintf(b, n, "%lld", (long long)v.i); break;
    case NV_NUM: snprintf(b, n, "%.14g", v.d); break;
    case NV_BOOL: snprintf(b, n, "%s", v.i ? "true" : "false"); break;
    case NV_BLOB: {
      NvRef r = nv_ref(v);
      uint32_t k = 0;
      if (r && r->size() >= 5) memcpy(&k, r->data() + 1, 4);
      if (!r) snprintf(b, n, "(gone)");
      else if ((*r)[0] == SV_TABLE) snprintf(b, n, "{%u entries}", (unsigned)k);
      else snprintf(b, n, "\"%.*s\"", (int)(k < 40 ? k : 40), (const char*)r->data() + 5);
      break;
    }
    default: snprintf(b, n, "nil"); break;
  }
  return b;
}
static size_t nv_len(const NetVal& v) {
  NvRef r = nv_ref(v);
  return r ? r->size() : v.t == NV_INT || v.t == NV_NUM ? 9 : 1;
}
