// hod.modify_item (bh_game_api.h, GRANT_ITEM_PLAN.md): the declared items (the Mod Loader's `items` data file, read at
// load: grants_config), the Lua and WebAssembly calls' checks, the deferred change of this machine's player through the
// bridge's GF_MODIFY_ITEM (the game's give / take in features.h behaviour_modify_item, its own golden test) and the
// refusal log. Included by test_bh_game.cpp after test_bh_game_equip.inc.
static int g_grant_inv[0x208B];   // (the mock's counts: the game's clamps 0..9)
static bool grant_call(const uint64_t* args, int n, uint64_t* r3) {   // (mock_call's part for GF_MODIFY_ITEM)
  FakeP* p = n >= 4 ? fake((uint32_t)args[0]) : nullptr;
  if (!p || (int)args[1] != p->character || !args[2] || args[2] > 0x208A) return false;
  int& have = g_grant_inv[args[2]];
  int change = (int32_t)(uint32_t)args[3], now = change > 0 ? (std::min)(9, have + change) : (std::max)(0, have + change);
  if (r3) *r3 = now != have;
  have = now;
  return true;
}
static int grant_calls(uint32_t g, int item = -1, int change = 99) {
  int k = 0;
  for (auto& c : g_calls)
    if (c.fn == GF_MODIFY_ITEM && c.a[0] == g && (item < 0 || (int)c.a[2] == item) &&
        (change == 99 || (int32_t)(uint32_t)c.a[3] == change))
      k++;
  return k;
}
// The declared items: a weapon (type 3 index 5, id 0x38), a ring (armor, type 4 index 9, id 0x230), a potion
// (consumable, type 13 index 2, id 0x1E52) and money (type 1: declared, never grantable)
static const char kGrantItems[] =
    "{\"sword\": {\"kind\": \"weapon\", \"type\": 3, \"index\": 5, \"id\": 56, \"cast\": 0, \"uuid\": null},\n"
    " \"ring\": {\"kind\": \"armor\", \"type\": 4, \"index\": 9, \"id\": 560, \"cast\": 0, \"uuid\": null},\n"
    " \"potion\": {\"kind\": \"consumable\", \"type\": 13, \"index\": 2, \"id\": 7762, \"cast\": 0, \"uuid\": null},\n"
    " \"gold\": {\"kind\": \"money\", \"type\": 1, \"index\": 0, \"id\": 1, \"cast\": 0, \"uuid\": null}}\n";

static const char kGrantLua[] = R"(
local function err(f) local ok, e = pcall(f) return ok and "ok" or tostring(e) end
step = 0
hod.on("after_update", function(p)
  if p.index ~= 0 then P1 = p return end
  step = step + 1
  if step == 1 then
    e_und = err(function() hod.modify_item(p, 999, 1) end)
    e_und_kind = err(function() hod.modify_item(p, "weapon", 6, 1) end)
    e_money = err(function() hod.modify_item(p, 1, 1) end)
    e_hi = err(function() hod.modify_item(p, 56, 10) end)
    e_lo = err(function() hod.modify_item(p, 56, -10) end)
    e_frac = err(function() hod.modify_item(p, 56, 1.5) end)
    e_id = err(function() hod.modify_item(p, 8331, 1) end)
    e_kind = err(function() hod.modify_item(p, "nope", 1, 1) end)
    e_p = err(function() hod.modify_item(nil, 56, 1) end)
    q1 = hod.modify_item(p, 56, 3)
    q2 = hod.modify_item(p, "weapon", 5, -1)
    q0 = hod.modify_item(p, 56, 0)
    q4 = hod.modify_item(p, "consumable", 2, 2)
    q5 = hod.modify_item(p, 4, 9, -2)
  elseif step == 2 then
    qr = hod.modify_item(P1, 56, 1)
  elseif step == 4 then
    qd = hod.modify_item(p, 560, 1)
  end
end)
)";

static void grant_mod(const char* id, const char* items, const char* script, bool wasm) {
  std::string d = mod_dir(id);
  std::string man = std::string("api 1\n") + (wasm ? "wasm main\n" : "lua main\n") + (items ? "data items\n" : "");
  write_text(d + "\\behaviour.txt", man);
  if (items) write_text(d + "\\items.json", items);
  if (wasm) write_text(d + "\\main.wasm", script);
  else write_text(d + "\\main.lua", script);
}

static void test_grant_lua() {
  players_reset();
  memset(g_grant_inv, 0, sizeof g_grant_inv);
  grant_mod("ggrant", kGrantItems, kGrantLua, false);
  g_p[0].character = 7, g_p[1].character = 9;
  CHECK(run("ggrant") == 1, "grant: the mod loads with its items data");
  LoadedMod* m = find("ggrant");
  if (!m || !m->lua) return (void)printf("%s", g_log.c_str());
  CHECK(m->mod.ngrants == 4, "grant: the four declared items are read");
  ev_stage_enter(); ev_stage_start();
  frame();   // (step 1: the calls queued)
  frame();   // (the drain has run; step 2: the remote copy)
  frame();
  lua_State* L = m->lua->L;
  auto boolean = [&](const char* n) {
    lua_getglobal(L, n);
    int v = lua_type(L, -1) == LUA_TBOOLEAN ? lua_toboolean(L, -1) : -1;
    lua_pop(L, 1);
    return v;
  };
  CHECK(gstr(m, "e_und").find("item 999: the item is not one of this mod's behaviour.items") != std::string::npos &&
            gstr(m, "e_und_kind").find("kind 3 index 6: the item is not one of") != std::string::npos,
        "grant: an undeclared item raises (id and kind forms)");
  CHECK(gstr(m, "e_money").find("money and hearts") != std::string::npos, "grant: money (kind 1) raises");
  CHECK(gstr(m, "e_hi").find("change must be a whole number from -9 to 9") != std::string::npos &&
            gstr(m, "e_lo").find("change must be") != std::string::npos &&
            gstr(m, "e_frac").find("change must be") != std::string::npos,
        "grant: change -9..9, whole");
  CHECK(gstr(m, "e_id").find("item must be a whole number from 1 to 8330") != std::string::npos, "grant: item 1-8330");
  CHECK(gstr(m, "e_kind").find("kind must be 1..15 or a name") != std::string::npos, "grant: a bad kind name raises");
  CHECK(gstr(m, "e_p").find("must be a player") != std::string::npos, "grant: a player is required");
  CHECK(boolean("q1") == 1 && boolean("q2") == 1 && boolean("q4") == 1 && boolean("q5") == 1,
        "grant: queued for this machine's player (id and kind forms)");
  CHECK(boolean("q0") == 0 && grant_calls(0x1000, 56, 0) == 0, "grant: a change of 0 is false, nothing queued");
  CHECK(grant_calls(0x1000) == 4, "grant: one bridge call each, at the drain");
  bool args_ok = false;
  for (auto& c : g_calls)
    if (c.fn == GF_MODIFY_ITEM && c.a[2] == 56 && (int32_t)(uint32_t)c.a[3] == 3)
      args_ok = c.n == 4 && c.a[0] == 0x1000 && c.a[1] == 7;
  CHECK(args_ok, "grant: (player object, its character id, item id, change)");
  CHECK(grant_calls(0x1000, 56, -1) == 1 && grant_calls(0x1000, 7762, 2) == 1,
        "grant: the kind form's id from the declared entry; a take is a negative change");
  CHECK(g_grant_inv[56] == 2 && g_grant_inv[7762] == 2, "grant: given then taken in order (3 - 1, 2)");
  CHECK(has("hod.modify_item: item 560 change -2 not made (none owned to take"), "grant: a take of none is logged");
  CHECK(boolean("qr") == 0 && grant_calls(0x2000) == 0, "grant: false and nothing for a remote copy");
  g_p[0].hp = 0;
  frame();   // (step 4)
  g_p[0].hp = 100;
  frame();
  CHECK(boolean("qd") != 1 && grant_calls(0x1000, 560, 1) == 0, "grant: nothing for a dead player");
  ev_stage_end();
  if (g_fail) printf("%s", g_log.c_str());
}

// The `items` data file's shapes at load: none (nothing declared: every call raises), empty, 256 / 257 items, malformed
static void test_grant_loader() {
  players_reset();
  static const char kTry[] = R"(
local ok, e = pcall(function() hod.modify_item(nil, 56, 1) end)
hod.on("after_update", function(p)
  if p.index ~= 0 or said then return end
  said = true
  local ok2, e2 = pcall(function() hod.modify_item(p, 56, 1) end)
  undeclared = e2 and tostring(e2) or "ok"
end)
)";
  grant_mod("ggrantnone", nullptr, kTry, false);
  CHECK(run("ggrantnone") == 1, "grant loader: a mod without an items file loads");
  LoadedMod* m = find("ggrantnone");
  if (m && m->lua) {
    CHECK(m->mod.ngrants == 0, "grant loader: no items file, nothing declared");
    ev_stage_enter(); ev_stage_start();
    frame();
    CHECK(gstr(m, "undeclared").find("not one of this mod's behaviour.items") != std::string::npos,
          "grant loader: no items file: every call raises");
    ev_stage_end();
  }
  grant_mod("ggrantempty", "{}", kTry, false);
  m = run("ggrantempty") == 1 ? find("ggrantempty") : nullptr;
  CHECK(m && !m->mod.off.load() && m->mod.ngrants == 0, "grant loader: an empty items file loads, nothing declared");
  std::string one = "{\"a\": {\"type\": 15, \"index\": 0, \"id\": 8330}}";
  grant_mod("ggrantone", one.c_str(), kTry, false);
  m = run("ggrantone") == 1 ? find("ggrantone") : nullptr;
  CHECK(m && m->mod.ngrants == 1 && m->mod.grants[0].id == 8330 && m->mod.grants[0].type == 15,
        "grant loader: one item read");
  for (int total : {256, 257}) {
    std::string big = "{";
    for (int i = 0; i < total; i++) {
      char e[96];
      snprintf(e, sizeof e, "%s\"i%03d\": {\"type\": 9, \"index\": %d, \"id\": %d}", i ? ", " : "", i, i, 0x80D + i);
      big += e;
    }
    big += "}";
    grant_mod("ggrantbig", big.c_str(), kTry, false);
    run("ggrantbig");
    m = find("ggrantbig");
    if (total == 256)
      CHECK(m && !m->mod.off.load() && m->mod.ngrants == 256, "grant loader: 256 items load");
    else
#ifdef HOD_FORK_HOST
      CHECK(m && !m->mod.off.load() && m->mod.ngrants == 257, "grant loader: 257 items, all grantable (OpenHoD)");
#else
      CHECK(m && !m->mod.off.load() && m->mod.ngrants == 256, "grant loader: 257 items: loads, the first 256 grantable");
#endif
  }
  // (an `items` file of another shape never refuses the mod: scripts read it too; such entries are not grantable)
  const char* bad[] = {"[]", "{\"a\": {\"type\": 3, \"index\": 1}}", "{\"a\": {\"type\": 16, \"index\": 1, \"id\": 5}}",
                       "{\"a\": {\"type\": 3, \"index\": 1.5, \"id\": 5}}", "{\"a\": {\"type\": 3, \"index\": 1, \"id\": 8331}}",
                       "{\"a\": 3}"};
  for (const char* json : bad) {
    grant_mod("ggrantbad", json, kTry, false);
    run("ggrantbad");
    m = find("ggrantbad");
    char what[160];
    snprintf(what, sizeof what, "grant loader: loads, nothing grantable: %s", json);
    CHECK(m && !m->mod.off.load() && m->mod.ngrants == 0, what);
  }
  grant_mod("ggrantmix", "{\"a\": {\"id\": 1571}, \"b\": {\"type\": 9, \"index\": 4, \"id\": 2061}}", kTry, false);
  run("ggrantmix");
  m = find("ggrantmix");
  CHECK(m && !m->mod.off.load() && m->mod.ngrants == 1 && m->mod.grants[0].id == 2061,
        "grant loader: an entry without type / index is skipped, the others kept");
}

static void test_grant_wasm() {
  players_reset();
  memset(g_grant_inv, 0, sizeof g_grant_inv);
  std::string wasm = read_text("out/grant.wasm");
  CHECK(wasm.size() > 8, "grant wasm: the module was built");
  grant_mod("ggrantw", kGrantItems, wasm.c_str(), true);
  write_text(mod_dir("ggrantw") + "\\main.wasm", wasm);   // (binary: its own length)
  g_p[0].character = 7, g_p[1].character = 9;
  CHECK(run("ggrantw") == 1, "grant wasm: the mod loads");
  LoadedMod* m = find("ggrantw");
  if (!m || m->mod.off.load() || !m->nwasm) return (void)printf("%s", g_log.c_str());
  ev_stage_enter(); ev_stage_start();
  for (int i = 0; i < 4; i++) frame();
  CHECK(has("grant: 1 1 0 0"), "grant wasm: id and kind forms queued; a change of 0 and the remote copy 0");
  CHECK(grant_calls(0x1000, 56, 2) == 1 && grant_calls(0x1000, 56, -1) == 1 && grant_calls(0x2000) == 0 &&
            g_grant_inv[56] == 1,
        "grant wasm: the bridge calls at the drain");
  CHECK(!m->mod.off.load(), "grant wasm: still on before the bad call");
  frame();
  CHECK(m->mod.off.load() && has("not one of this mod's behaviour.items"), "grant wasm: an undeclared item traps");
  ev_stage_end();
}
