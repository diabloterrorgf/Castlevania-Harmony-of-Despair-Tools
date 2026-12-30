// bh_net.h: mod messages between machines (SHIELD_ROD_BEHAVIOUR_PLAN.md part F), included by bh_api.h inside
// namespace bh after bh_sound.h. The carrier is the game's own player spawn event 8244CA98 with kind 11 / sub 1
// (it spawns nothing; the game sends it to the other machines, as shieldrod.h's announce): r4 = the value, r9 = the
// mod id's 16-bit hash (bit 15 set: never an ASCII tag pair of the compiled ports, "SR"/"OD", "SB"/"RO"), r10 = the
// name's 16-bit hash (non-zero). Every machine's spawn-event hook (features.h behaviour_cast) queues it as the event
// "net:" for the mod with that tag (OpenHoD: net_mod_tag below), the sender's own machine too (its own call reaches its hook). Lua:
//   hod.net.send(p, name, value) -> bool: p this machine's live player (OpenHoD: dead too), inside its own update (hod.deferred(p) false);
//     name [a-z0-9_-] 1-40 characters; value an integer 0-65535; at most 4 a second per player per mod (false past it,
//     or when the game call can't be made now). OpenHoD: any value of bh_netval.h (a text, a table, a number with a
//     fraction, nil), as often as the link takes it (false while an earlier message still waits for it: online/game/modmsg.h)
//   hod.net.on(name, fn(sender, value)): at load or in stage_start (as hod.on); sender is the player who sent it (its
//     handle on this machine; sender.is_local says whether it was this machine). Payloads are untrusted: check them.
// WASM: net_send(p, name ptr, n, i32 value) -> i32 1 sent / 0 not (a bad name or value traps); net_on(name, n, fn, order).
//   OpenHoD: net_send_num(p, name ptr, n, f64) and net_send_str(p, name ptr, n, bytes ptr, len); and in a handler of net,
//   display or a state's display: arg_type(k) -> i32 (argument k from 0: 0 nil, 1 whole number, 2 number, 3 boolean, 4 text,
//   5 table; -1 none), arg_num(k) -> f64, arg_str(k, buf, cap) -> i32 (a text's bytes, or a table packed as bh_netval.h says;
//   the length, written when it fits; -1 neither). The i32 of the handler itself is the whole number, 0 for anything else.
// hod.debug.net(true) (debug mode, bh_debugx.h; follow-up B part 7) logs the mod's sends and receives on this machine
// only: "[info] <secs> t=<tick> <owner> net send: name=<name> value=<v> size=2 from=p<N>: sent | not sent (<why>)" and
// "... net recv: name=<name> value=<v> size=2 from=p<N> (local|remote)" (a name the mod never registered nor sent shows
// as #<tag>). Logging only: what is sent, and when, is the same with it on or off.
#pragma once
// (included by bh_api.h inside namespace bh)

static const int kNetPerSecond = 4;   // (the older proxy)

// hod.is_host() -> bool (spec "Scripted enemies online" OE-2): false only on an online guest. The proxy keeps the role
// (features.h behaviour_enemy_sync_send: 0 offline or not asked yet, 1 the session's host, 2 a guest), asked every
// 500 ms in a local player's update. WASM: is_host() -> i32 1/0.
static std::atomic<int> g_net_role{0};
// OpenHoD: the same (0, 1, 2) from the online code itself. Without a script mod no hook asks for the role, but a script
// enemy's own script does: a guest would take itself for the host. Asked while g_net_role is 0; any thread
static std::atomic<int (*)()> g_net_role_fn{nullptr};
static bool net_is_guest() {
  int role = g_net_role.load(std::memory_order_relaxed);
  if (!role)
    if (auto* fn = g_net_role_fn.load(std::memory_order_acquire)) role = fn();
  return role == 2;
}
static int api_is_host(lua_State* L) {
  lua_pushboolean(L, !net_is_guest());
  return 1;
}
m3ApiRawFunction(wapi_is_host) {
  m3ApiReturnType(int32_t);
  m3ApiReturn(net_is_guest() ? 0 : 1);
}

// hod.owns(e) -> bool (spec v0.74, T-api-owner-not-host): true when this machine decides for enemy e. Offline: always.
// Online on the proxy: on the session's host (as hod.is_host). Online on OpenHoD: on the PC that owns e under R1
// (the player nearest it, R1_NETSYNC_DESIGN.md §3.1; it can change during a fight), so a script makes an enemy's choice
// there and sends it with hod.net. nil when e is gone. WASM: owns(e) -> i32 1 / 0, -1 gone (a non-enemy traps).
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
static uint32_t net_id_tag(const Mod& m) { return 0x8000u | (net_hash16(m.id, strlen(m.id)) & 0x7FFF); }
#ifdef HOD_FORK_HOST
// OpenHoD: the tag is this PC's own number for the mod, given once at load (bh_loader.h net_tag_give): the id's hash, or the next free number when
// another mod has that one. Each PC tells the others which mod each of its tags is (its UUID and id: online/game/modsync.h),
// and the receiving PC turns a record's tag into its own before it reaches the hook: the engine sees its own tags only.
static uint32_t net_mod_tag(const Mod& m) { return m.net_tag ? m.net_tag : net_id_tag(m); }
static void (*g_net_sent)(uint32_t mod_tag) = nullptr;   // (bh_host.cpp: a message of that mod went out to the other PCs)
// The other PCs' side (bh_host.cpp: online/game/modmsg.h; null: none). A message to all of them: how many of them miss it (their links
// stay behind, the others go on), or below 0: not sent, this mod's last one still waits for a link.
static int (*g_net_data_send)(uint32_t mod_tag, const char* name, size_t n, const uint8_t* data, size_t len) = nullptr;
// A value that records of the player will name by `number`: the same.
static int (*g_net_value_send)(uint32_t mod_tag, uint32_t number, const uint8_t* data, size_t len) = nullptr;
// The value `number` that the player of remote copy `guest` sent, read once when it came; null: not here (yet).
static std::shared_ptr<const NvGot> (*g_net_value_get)(uint32_t guest, uint32_t number) = nullptr;
// Whether the player of remote copy `guest` has our mod mod_tag with a character of this layout (its whole hash).
static bool (*g_net_same_layout)(uint32_t guest, uint32_t mod_tag, uint64_t layout) = nullptr;
// How many events of the player wait for the game's next packet (it takes 31 of them).
static int (*g_net_waiting)(uint32_t guest) = nullptr;
// How often a player who missed what the mod sent has heard it again since
static uint32_t (*g_net_back)(uint32_t mod_tag) = nullptr;
// The events' drain (bh_events.h ev_obj_drain): tick once a frame; next gives one message that came to ev_net_data, false when
// there is none. The rest waits on the online side, whose senders then wait too.
static void (*g_net_tick)() = nullptr;
static bool (*g_net_next)() = nullptr;
// A value for a record to name: its number (1-65535), and what nv_again takes (0: everyone gets it). False: the link is behind
static bool nv_send(uint32_t mod_tag, const NvBytes& data, uint32_t* number, uint32_t* again) {
  static std::atomic<uint32_t> s_last{0};
  uint32_t n = 0;
  while (!(n = s_last.fetch_add(1) + 1 & 0xFFFF)) {}
  *number = n;
  const uint32_t back = g_net_back ? g_net_back(mod_tag) : 0;
  const int missed = g_net_value_send ? g_net_value_send(mod_tag, n, data.data(), data.size()) : 0;
  *again = missed > 0 ? back + 1 : 0;
  return missed >= 0;
}
// Whether a player who missed something hears the mod again since a value that not everyone got: then it goes once more
static bool nv_again(uint32_t mod_tag, uint32_t again) { return again && g_net_back && g_net_back(mod_tag) + 1 != again; }
static const int kNetRoom = 24;   // (records of a character's states: the rest of the 31 is the game's own)
#else
static uint32_t net_mod_tag(const Mod& m) { return net_id_tag(m); }
#endif
#ifdef HOD_FORK_HOST
// OpenHoD: a name's number on this PC: its hash, or the next free one when another name has that (the name itself goes to the
// other PCs). add: at a send or a registration; else 0 for a name nobody here uses.
static uint32_t net_name_tag(const char* s, size_t n, bool add = true) {
  static SRWLOCK lk = SRWLOCK_INIT;
  static std::unordered_map<uint32_t, std::string>* names = new std::unordered_map<uint32_t, std::string>();
  uint32_t h = net_hash16(s, n), found = 0;
  AcquireSRWLockExclusive(&lk);
  for (uint32_t k = 0; k < 0xFFFF && !found; k++, h = (h + 1) & 0xFFFF) {
    if (!h) continue;
    auto i = names->find(h);
    if (i == names->end()) {
      if (add) names->emplace(h, std::string(s, n)), found = h;
      break;
    }
    if (i->second.size() == n && !memcmp(i->second.data(), s, n)) found = h;
  }
  ReleaseSRWLockExclusive(&lk);
  return found;
}
#else
static uint32_t net_name_tag(const char* s, size_t n) {
  uint32_t h = net_hash16(s, n);
  return h ? h : 1;
}
#endif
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
#ifdef HOD_FORK_HOST
static void ev_net_push(uint32_t sender, uint32_t mod_tag, uint32_t name_tag, NvBytes&& data);   // (bh_events.h)
#endif
static bool net_send_now(Mod& m, uint64_t h, const char* name, size_t n, const NetVal& value, const char** why = nullptr) {
  const char* dummy;
  const char*& w = why ? *why : dummy;
  w = nullptr;
  if (api_is_deferred(h)) return w = "not inside the player's own update", false;
  int32_t owner = -1;
  uint32_t g = player_guest(h, &owner);
  double local = 0, alive = 0;
  if (!g || owner < 0 || owner >= kMaxNetOwners || !game_field(g, PF_LOCAL, &local) || local != 1)
    return w = "not this machine's player", false;
#ifdef HOD_FORK_HOST   // (these messages don't ride on the game's player event: a dead host still runs its level's round)
  (void)alive;
  const uint32_t tag = net_mod_tag(m), name_tag = net_name_tag(name, n);
  NvBytes data;
  nv_pack(data, value);
  if (!name_tag) return w = "too many names", false;
  const int missed = g_net_data_send ? g_net_data_send(tag, name, n, data.data(), data.size()) : 0;
  if (missed < 0) return w = "the link is behind: again later", false;
  m.net_missed = missed;
  ev_net_push(g, tag, name_tag, std::move(data));   // (this PC's own handlers)
  if (g_net_sent) g_net_sent(tag);
  return true;
#else
  if (!game_field(g, PF_ALIVE, &alive) || alive != 1) return w = "not a live player", false;
  const uint32_t name_tag = net_name_tag(name, n);
  uint64_t now = now_ms(), *t = m.net_times[owner];
  int k = 0;
  for (int i = 1; i < kNetPerSecond; i++)
    if (t[i] < t[k]) k = i;   // (the oldest of the last 4 sends)
  if (t[k] && now - t[k] < 1000) return w = "rate: 4 a second", false;
  uint64_t args[8] = {g, (uint64_t)value.i, 11, 1, 0, 0, net_mod_tag(m), name_tag};
  double zero = 0;
  if (!game_call(GF_SPAWN_EVENT, args, 8, &zero)) return w = "the game call can't be made now", false;
  t[k] = now ? now : 1;
  return true;
#endif
}
// A send through net_send_now, logged when hod.debug.net is on (debug mode)
static bool net_send_logged(Mod& m, uint64_t h, const char* name, size_t n, const NetVal& value) {
  const char* why = nullptr;
#ifdef HOD_FORK_HOST
  m.net_missed = 0;
#endif
  bool ok = net_send_now(m, h, name, n, value, &why);
  if (m.debug && m.dstats.net_on) {
    dnet_name_add(m, name, n);
    HandleSlot hs;
    int owner = handle_get(g_handles, h, K_PLAYER, &hs) ? hs.owner : -1;
    char text[64];
#ifdef HOD_FORK_HOST
    const unsigned size = (unsigned)nv_len(value);
#else
    const unsigned size = 2;
#endif
    dnet_log(m, "send: name=%.*s value=%s size=%u from=p%d: %s%s%s", (int)n, name, nv_text(value, text, sizeof text), size, owner + 1,
             ok ? "sent" : "not sent (", ok ? "" : why ? why : "?", ok ? "" : ")");
#ifdef HOD_FORK_HOST
    if (m.net_missed) dnet_log(m, "send: %d of the other players miss it: their links are behind", m.net_missed);
#endif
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
#ifdef HOD_FORK_HOST
  const NetVal v = nv_from_lua(L, 3, fn);
#else
  int isint = 0;
  const NetVal v = nv_int(lua_tointegerx(L, 3, &isint));
  if (!isint || v.i < 0 || v.i > 65535) return luaL_error(L, "%s: the value must be an integer from 0 to 65535", fn);
#endif
  lm_charge(L, kGameCallCost);
  // (phase 2 holds no engine section: the game call runs inside it, as the int field's getter)
  lua_pushboolean(L, net_send_logged(*lm_of(L)->mod, h, name, n, v));
#ifdef HOD_FORK_HOST
  lua_pushinteger(L, lm_of(L)->mod->net_missed);   // (how many players it doesn't reach)
  return 2;
#else
  return 1;
#endif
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

#define WN_SEND(fn, ...)                                                                                     \
  m3ApiReturnType(int32_t);                                                                                 \
  m3ApiGetArg(int32_t, wh);                                                                                 \
  m3ApiGetArgMem(const char*, name);                                                                        \
  m3ApiGetArg(int32_t, n);                                                                                  \
  __VA_ARGS__                                                                                               \
  if (n < 0 || n > 40) m3ApiTrap("hod." fn ": the name must be [a-z0-9_-], 1-40 characters");               \
  m3ApiCheckMem(name, (size_t)n);                                                                           \
  if (!net_name_ok(name, (size_t)n)) m3ApiTrap("hod." fn ": the name must be [a-z0-9_-], 1-40 characters"); \
  if (!wh) m3ApiTrap("hod." fn ": the first argument must be a player");                                    \
  uint64_t h = wg_player(wh);                                                                               \
  if (!h) m3ApiReturn(0);                                                                                   \
  if (!wm_pay(runtime, kGameCallCost)) m3ApiTrap(wm_pay_trap(runtime));                                     \
  Mod& mod = *((WasmMod*)m3_GetUserData(runtime))->mod;
#ifdef HOD_FORK_HOST
m3ApiRawFunction(wapi_net_send_num) {
  WN_SEND("net_send_num", m3ApiGetArg(double, value))
  m3ApiReturn(net_send_logged(mod, h, name, (size_t)n, nv_num(value)) ? 1 : 0);
}
// net_missed() -> i32: how many players the mod's last message doesn't reach, though it was sent
m3ApiRawFunction(wapi_net_missed) {
  m3ApiReturnType(int32_t);
  m3ApiReturn(((WasmMod*)m3_GetUserData(runtime))->mod->net_missed);
}
m3ApiRawFunction(wapi_net_send_str) {
  WN_SEND("net_send_str", m3ApiGetArgMem(const uint8_t*, p) m3ApiGetArg(int32_t, len))
  if (len < 0) m3ApiTrap("hod.net_send_str: negative length");
  m3ApiCheckMem(p, (size_t)len);
  if ((size_t)len > kNvMaxText)
    m3ApiTrap("hod.net_send_str: the text is longer than a script may have (64 KB): send it in parts");
  if (!wm_pay(runtime, (uint64_t)len / 16)) m3ApiTrap(wm_pay_trap(runtime));
  NvBytes b;
  const uint32_t k = (uint32_t)len;
  b.reserve(5 + (size_t)len), b.push_back(SV_STR), nv_put(b, &k, 4), nv_put(b, p, (size_t)len);
  m3ApiReturn(net_send_logged(mod, h, name, (size_t)n, nv_keep(std::move(b))) ? 1 : 0);
}
// The running handler's argument k (from 0), when it is one of those a value of any kind may be; else null
static const EmitArg* wasm_arg(WasmMod* wm, int32_t k) {
  const int i = k - wm->val_first;
  return wm->val_args && i >= 0 && i < wm->val_nargs ? (const EmitArg*)wm->val_args + i : nullptr;
}
m3ApiRawFunction(wapi_arg_type) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, k);
  const EmitArg* a = wasm_arg((WasmMod*)m3_GetUserData(runtime), k);
  if (!a) m3ApiReturn(-1);
  const NetVal v = nv_of_arg(*a);
  NvRef r = nv_ref(v);
  m3ApiReturn(v.t == NV_INT ? 1 : v.t == NV_NUM ? 2 : v.t == NV_BOOL ? 3 : !r || (*r)[0] == SV_NAMED ? 0 : (*r)[0] == SV_TABLE ? 5 : 4);
}
m3ApiRawFunction(wapi_arg_num) {
  m3ApiReturnType(double);
  m3ApiGetArg(int32_t, k);
  const EmitArg* a = wasm_arg((WasmMod*)m3_GetUserData(runtime), k);
  const NetVal v = a ? nv_of_arg(*a) : NetVal{};
  m3ApiReturn(v.t == NV_INT || v.t == NV_BOOL ? (double)v.i : v.t == NV_NUM ? v.d : std::nan(""));
}
m3ApiRawFunction(wapi_arg_str) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, k);
  m3ApiGetArgMem(uint8_t*, buf);
  m3ApiGetArg(int32_t, cap);
  if (cap < 0) m3ApiTrap("hod.arg_str: negative buffer length");
  m3ApiCheckMem(buf, (size_t)cap);
  const EmitArg* a = wasm_arg((WasmMod*)m3_GetUserData(runtime), k);
  NvRef r = a ? nv_ref(nv_of_arg(*a)) : nullptr;
  if (!r || ((*r)[0] != SV_STR && (*r)[0] != SV_TABLE)) m3ApiReturn(-1);
  const size_t from = (*r)[0] == SV_STR ? 5 : 0, n = r->size() - from;   // (a text without its type and length)
  if (n <= (size_t)cap) {
    if (!wm_pay(runtime, n / 16)) m3ApiTrap(wm_pay_trap(runtime));
    memcpy(buf, r->data() + from, n);
  }
  m3ApiReturn((int32_t)n);
}
#endif
m3ApiRawFunction(wapi_net_send) {
  m3ApiReturnType(int32_t);
  m3ApiGetArg(int32_t, wh);
  m3ApiGetArgMem(const char*, name);
  m3ApiGetArg(int32_t, n);
  m3ApiGetArg(int32_t, value);
  if (n < 0 || n > 40) m3ApiTrap("hod.net_send: the name must be [a-z0-9_-], 1-40 characters");
  m3ApiCheckMem(name, (size_t)n);
  if (!net_name_ok(name, (size_t)n)) m3ApiTrap("hod.net_send: the name must be [a-z0-9_-], 1-40 characters");
#ifndef HOD_FORK_HOST
  if (value < 0 || value > 65535) m3ApiTrap("hod.net_send: the value must be from 0 to 65535");
#endif
  if (!wh) m3ApiTrap("hod.net_send: the first argument must be a player");
  uint64_t h = wg_player(wh);
  if (!h) m3ApiReturn(0);
  if (!wm_pay(runtime, kGameCallCost)) m3ApiTrap(wm_pay_trap(runtime));
  m3ApiReturn(net_send_logged(*((WasmMod*)m3_GetUserData(runtime))->mod, h, name, (size_t)n, nv_int(value)) ? 1 : 0);
}
