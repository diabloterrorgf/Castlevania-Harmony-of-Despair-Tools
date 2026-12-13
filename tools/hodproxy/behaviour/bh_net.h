// bh_net.h: mod messages between machines (SHIELD_ROD_BEHAVIOUR_PLAN.md part F), included by bh_api.h inside
// namespace bh after bh_sound.h. The carrier is the game's own player spawn event 8244CA98 with kind 11 / sub 1
// (it spawns nothing; the game sends it to the other machines, as shieldrod.h's announce): r4 = the value, r9 = the
// mod id's 16-bit hash (bit 15 set: never an ASCII tag pair of the compiled ports, "SR"/"OD", "SB"/"RO"), r10 = the
// name's 16-bit hash (non-zero). Every machine's spawn-event hook (features.h behaviour_cast) queues it as the event
// "net:" for the mod with that id hash, the sender's own machine too (its own call reaches its hook). Lua:
//   hod.net.send(p, name, value) -> bool: p this machine's live player, inside its own update (hod.deferred(p) false);
//     name [a-z0-9_-] 1-40 characters; value an integer 0-65535; at most 4 a second per player per mod (false past it,
//     or when the game call can't be made now)
//   hod.net.on(name, fn(sender, value)): at load or in stage_start (as hod.on); sender is the player who sent it (its
//     handle on this machine; sender.is_local says whether it was this machine). Payloads are untrusted: check them.
// WASM: net_send(p, name ptr, n, i32 value) -> i32 1 sent / 0 not (a bad name or value traps). WASM can't receive yet.
// hod.debug.net(true) (debug mode, bh_debugx.h; follow-up B part 7) logs the mod's sends and receives on this machine
// only: "[info] <secs> t=<tick> <owner> net send: name=<name> value=<v> size=2 from=p<N>: sent | not sent (<why>)" and
// "... net recv: name=<name> value=<v> size=2 from=p<N> (local|remote)" (a name the mod never registered nor sent shows
// as #<tag>). Logging only: what is sent, and when, is the same with it on or off.
#pragma once
// (included by bh_api.h inside namespace bh)

static const int kNetPerSecond = 4;

// hod.is_host() -> bool (spec "Scripted enemies online" OE-2): false only on an online guest. The proxy keeps the role
// (features.h behaviour_enemy_sync_send: 0 offline or not asked yet, 1 the session's host, 2 a guest), asked every
// 500 ms in a local player's update. WASM: is_host() -> i32 1/0.
static std::atomic<int> g_net_role{0};
static int api_is_host(lua_State* L) {
  lua_pushboolean(L, g_net_role.load(std::memory_order_relaxed) != 2);
  return 1;
}
m3ApiRawFunction(wapi_is_host) {
  m3ApiReturnType(int32_t);
  m3ApiReturn(g_net_role.load(std::memory_order_relaxed) != 2 ? 1 : 0);
}

// hod.owns(e) -> bool (spec v0.74, T-api-owner-not-host): true when this machine decides for enemy e. Offline: always.
// Online: on the session's host (as hod.is_host), so a script makes an enemy's choice there and sends it with
// hod.net. nil when e is gone. WASM: owns(e) -> i32 1 / 0, -1 gone (a non-enemy traps).
static int api_owns(lua_State* L) {
  uint64_t h = lm_to_handle(L, 1, K_ENEMY);
  if (!h) return luaL_error(L, "hod.owns: the argument must be an enemy");
  lm_charge(L, kGetCost);
  bh_engine_enter(L);
  uint32_t g = enemy_guest(h);
  int r = g ? game_enemy_owned(g) : -1;
  bh_engine_leave(L);
  if (r < 0) lua_pushnil(L);
  else lua_pushboolean(L, r != 0);
  return 1;
}
m3ApiRawFunction(wapi_owns) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, we);
  uint64_t eh = we ? handle_of_wasm(we) : 0;
  if (!we || (eh && handle_kind(eh) != K_ENEMY)) m3ApiTrap("hod.owns: the argument must be an enemy");
  if (!wm_pay(runtime, kGetCost)) m3ApiTrap(wm_pay_trap(runtime));
  uint32_t g = eh ? enemy_guest(eh) : 0;
  int r = g ? game_enemy_owned(g) : -1;
  m3ApiReturn(r < 0 ? -1 : r);
}

static uint32_t net_hash16(const char* s, size_t n) {   // (FNV-1a 32, folded)
  uint32_t h = 2166136261u;
  for (size_t i = 0; i < n; i++) h = (h ^ (uint8_t)s[i]) * 16777619u;
  return (h ^ (h >> 16)) & 0xFFFF;
}
static uint32_t net_mod_tag(const Mod& m) { return 0x8000u | (net_hash16(m.id, strlen(m.id)) & 0x7FFF); }
static uint32_t net_name_tag(const char* s, size_t n) {
  uint32_t h = net_hash16(s, n);
  return h ? h : 1;
}
static bool net_name_ok(const char* s, size_t n) {
  if (n < 1 || n > 40) return false;
  for (size_t i = 0; i < n; i++) {
    char c = s[i];
    if (!((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_' || c == '-')) return false;
  }
  return true;
}

// hod.debug.net's names: a message name the mod registers or sends (append-only, 16; the drain reads them lock-free)
static void dnet_name_add(Mod& m, const char* s, size_t n) {
  DebugStats& d = m.dstats;
  int k = d.nnet.load(std::memory_order_acquire);
  uint16_t tag = (uint16_t)net_name_tag(s, n);
  for (int i = 0; i < k; i++)
    if (d.net[i].tag == tag) return;
  if (k >= kNetNames || n > 40) return;
  d.net[k].tag = tag;
  memcpy(d.net[k].name, s, n);
  d.net[k].name[n] = 0;
  d.nnet.store(k + 1, std::memory_order_release);
}
static void dnet_name_of(const Mod& m, uint32_t tag, char* out, size_t n) {
  int k = m.dstats.nnet.load(std::memory_order_acquire);
  for (int i = 0; i < k; i++)
    if (m.dstats.net[i].tag == (tag & 0xFFFF)) return (void)snprintf(out, n, "%s", m.dstats.net[i].name);
  snprintf(out, n, "#%04X", (unsigned)(tag & 0xFFFF));
}
// One net line in the mod's log (a script line, inside the debug log cap)
static void dnet_log(Mod& m, const char* fmt, ...) {
  char text[256], cols[24];
  va_list ap;
  va_start(ap, fmt);
  vsnprintf(text, sizeof text, fmt, ap);
  va_end(ap);
  log_cols(cols, sizeof cols);
  mod_log_script(m, "[info] %.3f %s net %s", g_log_t0 ? qpc_to_ms(qpc_now() - g_log_t0) / 1000.0 : 0.0, cols, text);
}

// Phase 2 of send: p's own update, its live local player, the rate, then the game's spawn event. why: what stopped it
static bool net_send_now(Mod& m, uint64_t h, uint32_t name_tag, uint32_t value, const char** why = nullptr) {
  const char* dummy;
  const char*& w = why ? *why : dummy;
  w = nullptr;
  if (api_is_deferred(h)) return w = "not inside the player's own update", false;
  int32_t owner = -1;
  uint32_t g = player_guest(h, &owner);
  double local = 0, alive = 0;
  if (!g || owner < 0 || owner >= kMaxNetOwners || !game_field(g, PF_LOCAL, &local) || local != 1 ||
      !game_field(g, PF_ALIVE, &alive) || alive != 1)
    return w = "not this machine's live player", false;
  uint64_t now = now_ms(), *t = m.net_times[owner];
  int k = 0;
  for (int i = 1; i < kNetPerSecond; i++)
    if (t[i] < t[k]) k = i;   // (the oldest of the last 4 sends)
  if (t[k] && now - t[k] < 1000) return w = "rate: 4 a second", false;
  uint64_t args[8] = {g, value, 11, 1, 0, 0, net_mod_tag(m), name_tag};
  double zero = 0;
  if (!game_call(GF_SPAWN_EVENT, args, 8, &zero)) return w = "the game call can't be made now", false;
  t[k] = now ? now : 1;
  return true;
}
// A send through net_send_now, logged when hod.debug.net is on (debug mode)
static bool net_send_logged(Mod& m, uint64_t h, const char* name, size_t n, uint32_t value) {
  const char* why = nullptr;
  bool ok = net_send_now(m, h, net_name_tag(name, n), value, &why);
  if (m.debug && m.dstats.net_on) {
    dnet_name_add(m, name, n);
    HandleSlot hs;
    int owner = handle_get(g_handles, h, K_PLAYER, &hs) ? hs.owner : -1;
    dnet_log(m, "send: name=%.*s value=%u size=2 from=p%d: %s%s%s", (int)n, name, (unsigned)value, owner + 1,
             ok ? "sent" : "not sent (", ok ? "" : why ? why : "?", ok ? "" : ")");
  }
  return ok;
}

static int api_net_send(lua_State* L) {
  const char* fn = "hod.net.send";
  uint64_t h = lm_to_handle(L, 1, K_PLAYER);
  if (!h) return luaL_error(L, "%s: the first argument must be a player", fn);
  size_t n = 0;
  const char* name = luaL_checklstring(L, 2, &n);
  if (!net_name_ok(name, n)) return luaL_error(L, "%s: the name must be [a-z0-9_-], 1-40 characters", fn);
  int isint = 0;
  lua_Integer v = lua_tointegerx(L, 3, &isint);
  if (!isint || v < 0 || v > 65535) return luaL_error(L, "%s: the value must be an integer from 0 to 65535", fn);
  lm_charge(L, kGameCallCost);
  // (phase 2 holds no engine section: the game call runs inside it, as the int field's getter)
  lua_pushboolean(L, net_send_logged(*lm_of(L)->mod, h, name, n, (uint32_t)v));
  return 1;
}

// hod.net.on(name, fn): hod.on's registration of the event "net:" with the filter {net = <name's tag>}
static int api_on(lua_State* L);
static int api_net_on(lua_State* L) {
  size_t n = 0;
  const char* name = luaL_checklstring(L, 1, &n);
  luaL_checktype(L, 2, LUA_TFUNCTION);
  if (!net_name_ok(name, n)) return luaL_error(L, "hod.net.on: the name must be [a-z0-9_-], 1-40 characters");
  lua_settop(L, 2);
  lua_pushcfunction(L, api_on);
  lua_pushliteral(L, "net:");
  lua_pushvalue(L, 2);
  lua_createtable(L, 0, 1);
  lua_createtable(L, 0, 1);
  lua_pushinteger(L, (lua_Integer)net_name_tag(name, n));
  lua_setfield(L, -2, "net");
  lua_setfield(L, -2, "filter");
  lm_of(L)->net_reg = true;   // (read and cleared by api_on first thing)
  lua_call(L, 3, 0);
  dnet_name_add(*lm_of(L)->mod, name, n);   // (hod.debug.net's lines name it)
  return 0;
}

// The net event's filter test (the filter table on top): this mod's tag and the name's. ud: uint64_t (mod << 16 | name)
static bool net_match(lua_State* L, void* ud) {
  uint64_t v = *(const uint64_t*)ud;
  if (net_mod_tag(*lm_of(L)->mod) != ((v >> 16) & 0xFFFF)) return false;
  lua_getfield(L, -1, "net");
  int isint = 0;
  lua_Integer t = lua_tointegerx(L, -1, &isint);
  lua_pop(L, 1);
  return isint && (uint64_t)t == (v & 0xFFFF);
}

m3ApiRawFunction(wapi_net_send) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArgMem(const char*, name);
  m3ApiGetArg(int32_t, n);
  m3ApiGetArg(int32_t, value);
  if (n < 0 || n > 40) m3ApiTrap("hod.net_send: the name must be [a-z0-9_-], 1-40 characters");
  m3ApiCheckMem(name, (size_t)n);
  if (!net_name_ok(name, (size_t)n)) m3ApiTrap("hod.net_send: the name must be [a-z0-9_-], 1-40 characters");
  if (value < 0 || value > 65535) m3ApiTrap("hod.net_send: the value must be from 0 to 65535");
  if (!wh) m3ApiTrap("hod.net_send: the first argument must be a player");
  uint64_t h = wg_player(wh);
  if (!h) m3ApiReturn(0);
  if (!wm_pay(runtime, kGameCallCost)) m3ApiTrap(wm_pay_trap(runtime));
  m3ApiReturn(net_send_logged(*((WasmMod*)m3_GetUserData(runtime))->mod, h, name, (size_t)n, (uint32_t)value) ? 1 : 0);
}
