// Messages of any value between two PCs (T-recomp-fork-nolimit-net-values, bh_netval.h, bh_net.h): what a script sends is what
// the same mod's handler gets on the other PC, in Lua and in WebAssembly; damaged ones never reach it.
struct NetMsg { uint32_t tag; std::string name; NvBytes data; };
static std::vector<NetMsg> g_net_msgs;
static bool g_net_room = true;
static int g_net_misses = 0;   // (so many players don't get it)
static const char kNetLua[] = R"LUA(
local function same(a, b)
  if type(a) ~= "table" or type(b) ~= "table" then return a == b and math.type(a) == math.type(b) end
  for k, v in pairs(a) do if not same(v, b[k]) then return false end end
  for k in pairs(b) do if a[k] == nil then return false end end
  return true
end
local deep = {}
for i = 1, 31 do deep = {deep} end
local long = string.rep("xyz", 20000)
values = {
  0, 65535, 65536, -1, math.maxinteger, math.mininteger, 0.5, -1e300, -1.0, true, false, "", "Grüße", "a\0b", long, {}, {1, 2, 3},
  {hp = 12.5, name = "Shanoa", at = {x = 1, y = -2}, list = {{1}, {2, {3}}}, [7] = "seven", [-1] = false}, deep,
  hod.item("game:weapon/confodere"), hod.character("game:character/shanoa"), {item = hod.item("game:weapon/zz"), n = 1},
}
local ring = {}
ring[1] = ring
got, sent, bad = {}, {}, {}
hod.net.on("v", function(s, v) if not s.is_local then got[#got + 1] = {v = v} if state then each(v) end else mine = (mine or 0) + 1 end end)
hod.net.on("five", function(s, v) five = math.type(v) end)
hod.net.on("nil", function(s, v) gotnil = v == nil and not s.is_local end)
hod.net.on("slow", function(s, v) local n = 0 for i = 1, 4000 do n = n + i end slow = slow + 1 end)
hod.net.on("much", function(s, v) much = (much or 0) + 1 end)
hod.on("after_update", function(p)
  if p.index ~= 0 then return end
  if step == 1 then
    for i, v in ipairs(values) do sent[i] = hod.net.send(p, "v", v) end
    sentnil = hod.net.send(p, "nil")
    hod.net.send(p, "five", 5.0)
    for i, v in ipairs({ring, {deep}, print, {print}, {[1.5] = 1}, {[true] = 1}, p}) do bad[i] = select(2, pcall(hod.net.send, p, "v", v)) end
  elseif step == 2 then
    for i = 1, 200 do hod.net.send(p, "much", i) end
  elseif step == 4 then
    bad[1] = select(2, pcall(hod.net.send, p, "v", values[1]))
  elseif step == 3 then
    behind, missed = hod.net.send(p, "v", 1)
  end
  step = 0
end)
function check()
  for i, v in ipairs(values) do T("value " .. i .. " is the same there", got[i] ~= nil and same(got[i].v, v)) end
end
)LUA";
static int32_t nw(LoadedMod* m, const char* fn) {   // (an i32 the module gives)
  IM3Function f = nullptr;
  int32_t r = INT32_MIN;
  const void* rv[1] = {&r};
  if (wm_call(m->wasm[0], fn, 0, nullptr, kWasmHandlerUnits, 200, &f) == WCALL_OK) wm_get_results(m->wasm[0], f, 1, rv);
  return r;
}
static void test_values_net() {
  players_reset();
  const std::string d = mod_dir("vnet");
  write_text(d + "\\behaviour.txt", "api 2\nlua main\nwasm netmod\ndata items\n");
  write_text(d + "\\items.json", items_json(8));
  write_text(d + "\\main.lua", std::string(kT) + kNetLua);
  CopyFileA("out\\netmod.wasm", (d + "\\netmod.wasm").c_str(), FALSE);
  CHECK(run2("vnet") == 1, "net: the mod loads");
  LoadedMod* m = find("vnet");
  if (!m || !m->lua || !m->nwasm) return (void)printf("%s\n", g_log.c_str());
  g_net_msgs.clear();
  g_net_data_send = [](uint32_t tag, const char* name, size_t n, const uint8_t* b, size_t len) {
    if (g_net_room) g_net_msgs.push_back({tag, std::string(name, n), NvBytes(b, b + len)});
    return g_net_room ? g_net_misses : -1;
  };
  auto run = [&](const char* s) { store_run(m, s); };
  auto deliver = [&] {   // (the same message at the other PC: from the remote copy of the player who sent it)
    int refused = 0;
    for (NetMsg& x : g_net_msgs) refused += !ev_net_data(0x2000, x.tag, x.name.c_str(), x.name.size(), NvBytes(x.data));
    return refused;
  };
  auto is = [&](const char* expr) {
    luaL_dostring(m->lua->L, (std::string("return ") + expr).c_str());
    const bool b = lua_toboolean(m->lua->L, -1);
    lua_settop(m->lua->L, 0);
    return b;
  };
  ev_stage_enter(), ev_stage_start();
  frame();
  g_log.clear();
  run("step = 1");
  frame();
  CHECK(!m->mod.off.load(), "net: the mod is still on");
  if (m->mod.off.load()) return (void)printf("%s\n", g_log.c_str());
  CHECK(is("#sent == #values and sentnil") && g_net_msgs.size() == 24, "net: every value is sent");
  CHECK(is("bad[1]:find('more than 32 deep') and bad[2]:find('more than 32 deep')"), "net: a table in itself, and one too deep, raise");
  CHECK(is("bad[3]:find('not a function') and bad[4]:find('not a function')"), "net: a function raises");
  CHECK(is("bad[5]:find('table keys') and bad[6]:find('table keys')"), "net: other keys raise");
  CHECK(is("bad[7]:find('a value is')"), "net: a player raises");
  CHECK(deliver() == 0, "net: every message is good");
  frame(), frame();
  CHECK(is("mine == #values and #got == #values and gotnil"), "net: each came once, here and there");
  CHECK(is("five == 'integer'"), "net: 5.0 comes as 5, as ever");
  run("check()");
  script_results(m, "net", 22);
  // an item that is not installed there
  g_net_msgs.clear();
  run("values, got = {{item = hod.item('game:weapon/zz'), n = 1}, hod.item('game:weapon/zz')}, {} step = 1");
  frame();
  g_item_gone.insert(0x43);
  deliver(), frame(), frame();
  g_item_gone.clear();
  CHECK(is("got[1].v.item == nil and got[1].v.n == 1 and got[2].v == nil"), "net: an item the other PC doesn't have is nil there");
  // a table a handler can't take: said where it is sent; from a changed client: nil, and the mod goes on
  auto table = [](uint32_t n) {
    NvBytes b;
    b.push_back(SV_TABLE), nv_put(b, &n, 4);
    for (uint32_t i = 0; i < n; i++) nv_pack(b, nv_int(i)), nv_pack(b, nv_bool(true));
    return b;
  };
  for (uint32_t n : {0u, 1u, 5000u}) CHECK(nv_need(table(n)).cost == n * 8 + table(n).size() / 16 + (56 + 48 * (n ? std::bit_ceil(n) : 0)) / 16, "net: what a table costs");
  g_net_msgs.clear();
  run("local t = {} for i = 1, 5000 do t[i] = true end values, got, bad = {t}, {}, {} step = 4");
  frame();
  CHECK(is("bad[1]:find('too large for a handler')") && g_net_msgs.empty() && !m->mod.off.load(), "net: a table of 5,000 entries: refused where it is sent");
  for (uint32_t n : {4000u, 6000u, 11000u, 400000u}) CHECK(ev_net_data(0x2000, net_mod_tag(m->mod), "v", 1, table(n)), "net: (a changed client's)");
  for (int i = 0; i < 6; i++) frame();
  CHECK(!m->mod.off.load() && is("#got == 4 and #got[1].v == 3999 and got[2].v == nil and got[3].v == nil and got[4].v == nil"), "net: tables too large for a handler are nil, the mod goes on");
  // tables made to cost more than they look: keys that go again (a full table is made anew for each new key), keys that all collide,
  // an array that grows out of one, and names that are nobody's. Each three times: a handler is stopped for good at the third
  auto built = [](uint32_t n, auto each) {
    NvBytes b;
    b.push_back(SV_TABLE), nv_put(b, &n, 4);
    for (uint32_t i = 0; i < n; i++) each(b, i);
    return b;
  };
  auto text = [](NvBytes& b, uint8_t t, const std::string& s) {
    const uint32_t k = (uint32_t)s.size();
    b.push_back(t), nv_put(b, &k, 4), nv_put(b, s.data(), k);
  };
  auto name = [&](NvBytes& b, uint32_t i) {
    char s[64];
    snprintf(s, sizeof s, "hodchar:%08x-0000-4000-8000-000000000000", i);
    nv_pack(b, nv_int(i)), text(b, SV_NAMED, s);
  };
  const NvBytes gone = built(1023 + 250, [](NvBytes& b, uint32_t i) {
    nv_pack(b, nv_int(i < 1023 ? 1000000 + i : 2000000 + (i - 1023) / 2)), nv_pack(b, i < 1023 || (i - 1023) % 2 == 0 ? nv_bool(true) : NetVal{});
  });
  const NvBytes collide = built(3000, [&](NvBytes& b, uint32_t i) { nv_pack(b, nv_int((int64_t)i * 1023 * 2047 * 4095 * 8191)), text(b, SV_STR, "x"); });
  // keys that would all collide in Lua as it comes: as keys, and as values that a script makes keys of; each loop is one it may well have
  auto step = [&](uint32_t n, int64_t by) { return built(n, [by](NvBytes& b, uint32_t i) { nv_pack(b, nv_int((int64_t)(i + 1) * by)), nv_pack(b, nv_bool(true)); }); };
  auto list = [&](uint32_t n, int64_t by) { return built(n, [by](NvBytes& b, uint32_t i) { nv_pack(b, nv_int(i + 1)), nv_pack(b, nv_int((int64_t)(i + 1) * by)); }); };
  auto parts = [&](uint32_t n) { return built(n, [](NvBytes& b, uint32_t i) { nv_pack(b, nv_int(i + 1)), nv_pack(b, nv_num(1 + (i + 1) * 0x1p-52)); }); };   // (alike in all but their last bits)
  run("for k, f in pairs({keys = function(v) for k, x in pairs(v) do state[k] = x end end, "
      "count = function(v) for _, x in ipairs(v) do state[x] = (state[x] or 0) + 1 end end}) do _G['each_' .. k] = f end");
  for (int64_t by : {1ll, 1023ll, 4095ll, 8191ll, 65535ll, 1048575ll, -4095ll, 1023ll * 2047 * 4095 * 8191})
    for (int as = 0; as < 2; as++) {
      run(as ? "got = {} state = {} each = each_count" : "got = {} state = {} each = each_keys");
      const int64_t t0 = qpc_now();
      for (int k = 0; k < 3; k++) { CHECK(ev_net_data(0x2000, net_mod_tag(m->mod), "v", 1, as ? list(4000, by) : step(4000, by)), "net: a table of keys that would collide"); frame(); }
      const double ms = (double)(qpc_now() - t0) / g_clock.qpc_per_ms;
      for (int k = 0; k < 3; k++) frame();
      CHECK(!m->mod.off.load() && is("#got == 3 and type(got[3].v) == 'table' and next(state)"), "net: ... a script's own loop over it doesn't stop it");
      if (ms > 30) printf("net: keys in steps of %lld, %s: %.1f ms for three\n", (long long)by, as ? "counted" : "copied", ms);
      CHECK(ms < 40, "net: ... and is as fast as with others");   // (without the salt: over 60)
    }
  run("got = {} state = {} each = each_count");
  for (int k = 0; k < 3; k++) { CHECK(ev_net_data(0x2000, net_mod_tag(m->mod), "v", 1, parts(4000)), "net: fractions that are nearly alike"); frame(); }
  for (int k = 0; k < 3; k++) frame();
  CHECK(!m->mod.off.load() && is("#got == 3 and state[1 + 2.0 ^ -52] == 3"), "net: ... as keys don't stop it");
  run("state = nil");
  const NvBytes grows = built(4000, [](NvBytes& b, uint32_t i) { nv_pack(b, nv_int(i < 2000 ? -1 - (int64_t)i : i - 1999)), nv_pack(b, nv_bool(true)); });
  const NvBytes few = built(600, name), many = built(4090, name);
  for (const NvBytes* v : {&gone, &collide, &grows, &few, &many}) {
    run("got = {}");
    for (int k = 0; k < 3; k++) { CHECK(ev_net_data(0x2000, net_mod_tag(m->mod), "v", 1, NvBytes(*v)), "net: (a changed client's table)"); frame(); }
    for (int k = 0; k < 3; k++) frame();
    CHECK(!m->mod.off.load() && is(v == &many ? "#got == 3 and got[3].v == nil" : "#got == 3 and type(got[3].v) == 'table'"), "net: a table made to be costly: the mod goes on");
  }
  for (uint32_t n : {65536u, 65537u, 400000u, 1600000u}) {   // (a script's text ends at 64 KB)
    run("got = {}");
    NvBytes b;
    b.push_back(SV_STR), nv_put(b, &n, 4), b.resize(b.size() + n, 'x');
    CHECK(ev_net_data(0x2000, net_mod_tag(m->mod), "v", 1, std::move(b)), "net: (a changed client's text)");
    frame(), frame();
    CHECK(!m->mod.off.load() && is(n == 65536 ? "#got == 1 and #got[1].v == 65536" : "#got == 1 and got[1].v == nil"), "net: a text too large for a handler is nil, the mod goes on");
  }
  for (uint32_t n : {5u, 20u, 60u}) {   // (a list of long texts: the allocator charges for them too)
    run("got = {}");
    NvBytes b;
    const uint32_t k = 65536;
    b.push_back(SV_TABLE), nv_put(b, &n, 4);
    for (uint32_t i = 0; i < n; i++) nv_pack(b, nv_int(i)), b.push_back(SV_STR), nv_put(b, &k, 4), b.insert(b.end(), k, (uint8_t)('a' + i));
    CHECK(ev_net_data(0x2000, net_mod_tag(m->mod), "v", 1, std::move(b)), "net: (a changed client's texts)");
    frame(), frame();
    CHECK(!m->mod.off.load() && is(n == 5 ? "#got == 1 and #got[1].v[4] == 65536" : "#got == 1 and got[1].v == nil"), "net: texts too many for a handler are nil, the mod goes on");
  }
  // what is estimated is what is charged: never less
  for (const NvBytes& what : {table(1), table(5), table(1000), table(1025), table(4000), gone, collide, grows, few}) {
    LuaMod* lm = m->lua;
    static NetVal s_v;
    s_v = nv_keep(NvBytes(what));
    static int64_t s_spent;
    lua_CFunction run_it = [](lua_State* L) -> int {
      const int64_t was = lm_of(L)->budget_left;
      nv_push(L, s_v);
      s_spent = was - lm_of(L)->budget_left;
      return 0;
    };
    lua_pushcfunction(lm->L, run_it);
    lm_call(lm, 0, 0, kHandlerBudget, 200);
    const int64_t said = (int64_t)nv_need(what).cost;
    CHECK(s_spent <= said + 8 && s_spent * 3 >= said, "net: the estimate covers the charge");
  }
  // a burst: only what the frame's budget takes, the rest in the next frames
  static int s_wait, s_came;
  s_wait = 400, s_came = 0;
  g_net_next = [] {
    if (!s_wait) return false;
    s_wait--, s_came++;
    NvBytes b;
    nv_pack(b, nv_int(1));
    ev_net_data(0x2000, net_mod_tag(find("vnet")->mod), "slow", 4, std::move(b));
    return true;
  };
  run("slow = 0");
  frame();
  const int first = s_came;
  for (int i = 0; i < 200 && s_wait; i++) frame();
  frame();
  CHECK(first > 0 && first < 400 && !s_wait && !m->mod.off.load() && is("slow == 400"), "net: 400 costly messages at once: spread over frames, none lost, the mod goes on");
  g_net_next = nullptr;
  // no fixed count a second; and while the link is behind
  g_net_msgs.clear();
  run("step = 2");
  frame(), frame(), frame();
  CHECK(g_net_msgs.size() == 200 && is("much == 200"), "net: 200 messages in one frame");
  g_net_msgs.clear(), g_net_room = false;
  run("mine = 0 step = 3");
  frame(), frame();
  CHECK(is("behind == false and mine == 0") && g_net_msgs.empty(), "net: the link is behind: false, and nobody hears it");
  g_net_room = true;
  // the store of texts and tables: the same one once, and never more than its bytes
  NvStore& st = nv_store();
  const size_t n0 = st.m.size();
  for (int i = 0; i < 1000; i++) nv_keep(NvBytes(1000, 7));
  CHECK(st.m.size() <= n0 + 1, "net: a value kept again has one entry");
  const NetVal pinned = nv_keep(NvBytes(5000, 1));
  nv_pin(pinned, 1);
  for (int i = 0; i < 200; i++) {
    NvBytes b(1u << 20, 9);
    memcpy(b.data(), &i, 4);
    nv_keep(std::move(b));
  }
  size_t sum = 0;
  for (auto& [k, e] : st.m) sum += e.b->size();
  CHECK(sum == st.bytes && sum <= kNvBytes && st.by_hash.size() == st.m.size() && nv_ref(pinned), "net: 200 MB of values: the oldest go, a pinned one stays");
  nv_pin(pinned, -1);
  // names of one hash are told apart
  std::string a, b;
  std::map<uint32_t, std::string> seen;
  for (int i = 0; b.empty(); i++) {
    const std::string n = "n" + std::to_string(i);
    std::string& s = seen[net_hash16(n.c_str(), n.size())];
    if (s.empty()) s = n;
    else a = s, b = n;
  }
  const uint32_t ta = net_name_tag(a.c_str(), a.size()), tb = net_name_tag(b.c_str(), b.size());
  CHECK(ta && tb && ta != tb && net_name_tag(a.c_str(), a.size()) == ta && net_name_tag(b.c_str(), b.size(), false) == tb &&
            !net_name_tag("nobody-uses-this", 16, false), "net: two names of one hash have their own numbers");
  // --- WebAssembly
  WasmMod* w = m->wasm[0];
  auto go = [&](int k) {
    IM3Function f = nullptr;
    m3_FindFunction(&f, w->rt, "set_go");
    const void* av[1] = {&k};
    wm_call_fn(w, f, "set_go", 1, av, 100000, 100);
    g_net_msgs.clear();
    frame();
    deliver();
    frame(), frame();
  };
  go(1);
  CHECK(nw(m, "sent") == 1 && nw(m, "last_i") == -70000 && nw(m, "last_type") == 1 && nw(m, "last_len") == -1 && nw(m, "missed") == 0, "net wasm: a whole number past 16 bits");
  g_net_misses = 3, go(1), g_net_misses = 0;
  CHECK(nw(m, "sent") == 1 && nw(m, "missed") == 3, "net wasm: net_missed: how many players it doesn't reach");
  go(2);
  CHECK(nw(m, "sent") == 1 && nw(m, "last_i") == 0 && nw(m, "last_type") == 2 && nw(m, "num_ok"), "net wasm: a fraction, by arg_num");
  go(3);
  CHECK(nw(m, "sent") == 1 && nw(m, "last_type") == 4 && nw(m, "last_len") == 6 && nw(m, "last_small") == 6 && nw(m, "text_ok"), "net wasm: a text, by arg_str");
  CHECK(nw(m, "last_other") == -1 && nw(m, "outside") == -1, "net wasm: no such argument, and outside of such a handler: -1");
  // --- damaged: refused whole, or another good value
  run("values, got = {{hp = 12.5, name = 'Shanoa', at = {x = 1, y = {2, 'z'}}}} , {} step = 1");
  g_net_msgs.clear();
  frame(), frame();
  const NetMsg good = g_net_msgs[0];
  uint32_t rng = 7;
  auto rnd = [&] { return rng = rng * 1103515245 + 12345, rng >> 16 & 0x7FFF; };
  int refused = 0, taken = 0;
  for (int i = 0; i < 20000; i++) {
    NvBytes x = good.data;
    for (int c = 1 + rnd() % 3; c; c--) {
      if (rnd() % 4 == 0 && x.size() > 1) x.resize(rnd() % x.size());
      else if (rnd() % 8 == 0) x.push_back((uint8_t)rnd());
      else if (!x.empty()) x[rnd() % x.size()] = (uint8_t)rnd();
    }
    ev_net_data(0x2000, good.tag, "v", 1, std::move(x)) ? taken++ : refused++;
    if (i % 500 == 0) frame();
  }
  for (int i = 0; i < 40; i++) frame();
  CHECK(refused > 5000 && taken > 1000 && !m->mod.off.load(), "net: damaged messages: refused, or a value; the mod goes on");
  NvBytes deep;
  for (int i = 0; i < 33; i++) {
    const uint32_t one = 1;
    deep.push_back(SV_TABLE), nv_put(deep, &one, 4), nv_pack(deep, nv_int(1));
  }
  deep.push_back(SV_TRUE);
  CHECK(!ev_net_data(0x2000, good.tag, "v", 1, std::move(deep)), "net: tables deeper than a script can send: refused");
  NvBytes huge = {SV_TABLE, 0xFF, 0xFF, 0xFF, 0xFF, SV_TRUE};
  CHECK(!ev_net_data(0x2000, good.tag, "v", 1, std::move(huge)) && !ev_net_data(0x2000, good.tag, "Bad", 3, NvBytes(good.data)),
        "net: a count the bytes can't hold, and a name that is none: refused");
  g_net_data_send = nullptr;
  ev_stage_end();
}
