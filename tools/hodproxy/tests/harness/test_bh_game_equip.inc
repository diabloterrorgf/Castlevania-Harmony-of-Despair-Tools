// DSS G2 (bh_game_api.h hod.equip): the deferred equip of this machine's player through the bridge's GF_EQUIP (the
// equip menu's check + setter in the game; features.h behaviour_equip, its own golden test), in Lua and WebAssembly.
// Included by test_bh_game.cpp after test_bh_game_skill.inc.
static int g_equip_refuse = 0x999;   // (the mock game check refuses this item)
static bool equip_call(const uint64_t* args, int n, uint64_t* r3) {   // (mock_call's part for GF_EQUIP)
  FakeP* p = n >= 4 ? fake((uint32_t)args[0]) : nullptr;
  if (!p || (int)args[1] != p->character || args[2] > 14) return false;
  uint32_t item = (uint32_t)args[3];
  if (!item) item = 0x614;   // (the slot's default, as the menu's "remove")
  if ((int)item == g_equip_refuse) {
    if (r3) *r3 = 0;
    return true;
  }
  p->equip[args[2]] = item;
  if (r3) *r3 = 1;
  return true;
}
static int equip_calls(uint32_t g, int slot = -1, int item = -1) {
  int k = 0;
  for (auto& c : g_calls)
    if (c.fn == GF_EQUIP && c.a[0] == g && (slot < 0 || (int)c.a[2] == slot) && (item < 0 || (int)c.a[3] == item)) k++;
  return k;
}

static const char kEquipLua[] = R"(
local function err(f) local ok, e = pcall(f) return ok and "ok" or tostring(e) end
step = 0
hod.on("after_update", function(p)
  if p.index ~= 0 then P1 = p return end
  step = step + 1
  if step == 1 then
    e_slot = err(function() hod.equip(p, 15, 1) end)
    e_neg = err(function() hod.equip(p, -1, 1) end)
    e_item = err(function() hod.equip(p, 1, 8331) end)
    e_frac = err(function() hod.equip(p, 1, 1.5) end)
    e_p = err(function() hod.equip(nil, 1, 1) end)
    q1 = hod.equip(p, 12, 0x6D9)
    q2 = hod.equip(p, 13, 0x999)
    q3 = hod.equip(p, 1, 0)
  elseif step == 2 then
    qr = hod.equip(P1, 12, 0x6D9)
  elseif step == 4 then
    qd = hod.equip(p, 12, 0x6DA)
  end
end)
)";

static void test_equip_lua() {
  players_reset();
  std::string d = mod_dir("gequip");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(d + "\\main.lua", kEquipLua);
  g_p[0].character = 7, g_p[1].character = 9;   // (players_reset leaves the id 0: no character, nothing equipped)
  CHECK(run("gequip") == 1, "equip: the mod loads");
  LoadedMod* m = find("gequip");
  if (!m || !m->lua) return;
  ev_stage_enter(); ev_stage_start();
  g_p[0].equip[13] = 0x6CE;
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
  CHECK(gstr(m, "e_slot").find("slot must be a whole number from 0 to 14") != std::string::npos &&
            gstr(m, "e_neg").find("slot must be") != std::string::npos,
        "equip: slot 0-14");
  CHECK(gstr(m, "e_item").find("item must be a whole number from 0 to 8330") != std::string::npos &&
            gstr(m, "e_frac").find("item must be") != std::string::npos,
        "equip: item 0-8330, whole");
  CHECK(gstr(m, "e_p").find("must be a player") != std::string::npos, "equip: a player is required");
  CHECK(boolean("q1") == 1 && boolean("q2") == 1 && boolean("q3") == 1, "equip: queued for this machine's player");
  CHECK(equip_calls(0x1000) == 3, "equip: one bridge call each, at the drain");
  bool args_ok = false;
  for (auto& c : g_calls)
    if (c.fn == GF_EQUIP && c.a[2] == 12) args_ok = c.n == 4 && c.a[0] == 0x1000 && c.a[1] == 7 && c.a[3] == 0x6D9;
  CHECK(args_ok, "equip: (player object, its character id, slot, item)");
  CHECK(g_p[0].equip[12] == 0x6D9 && g_p[0].equip[1] == 0x614, "equip: the slot set; item 0 = the slot's default");
  CHECK(g_p[0].equip[13] == 0x6CE && g_log.find("hod.equip: item 2457 not equipped in slot 13") != std::string::npos,
        "equip: the game's refusal leaves the slot, logged");
  CHECK(boolean("qr") == 0 && equip_calls(0x2000) == 0, "equip: false and nothing for a remote copy");
  // a dead player: refused (the drain drops one that died meanwhile: char_action_run, heal's test)
  g_p[0].hp = 0;
  frame();   // (step 4)
  g_p[0].hp = 100;
  frame();
  CHECK(boolean("qd") != 1 && equip_calls(0x1000, 12, 0x6DA) == 0, "equip: nothing for a dead player");
  ev_stage_end();
  if (g_fail) printf("%s", g_log.c_str());
}

static void test_equip_wasm() {
  players_reset();
  std::string d = mod_dir("gequipw");
  write_text(d + "\\behaviour.txt", "api 1\nwasm main\n");
  std::string wasm = read_text("out/equip.wasm");
  CHECK(wasm.size() > 8, "equip wasm: the module was built");
  write_text(d + "\\main.wasm", wasm);
  g_p[0].character = 7, g_p[1].character = 9;
  CHECK(run("gequipw") == 1, "equip wasm: the mod loads");
  LoadedMod* m = find("gequipw");
  if (!m || m->mod.off.load() || !m->nwasm) return (void)printf("%s", g_log.c_str());
  ev_stage_enter(); ev_stage_start();
  for (int i = 0; i < 4; i++) frame();
  CHECK(g_log.find("equip: 1 0") != std::string::npos, "equip wasm: queued for player 0, 0 for the remote copy");
  CHECK(equip_calls(0x1000, 12, 0x6DB) == 1 && g_p[0].equip[12] == 0x6DB && equip_calls(0x2000) == 0,
        "equip wasm: the bridge call at the drain");
  CHECK(g_log.find("drain: 1 1 0") != std::string::npos && count(GF_DRAIN_HP, 0x1000) == 1 &&
            count(GF_CLEAR_SHOTS, 0x1000) == 1,
        "wasm drain_hp / clear_enemy_shots: queued and run for player 0, 0 for the remote copy");
  CHECK(!m->mod.off.load(), "equip wasm: still on before the bad call");
  frame();
  CHECK(m->mod.off.load(), "equip wasm: slot 15 traps");
  ev_stage_end();
}
