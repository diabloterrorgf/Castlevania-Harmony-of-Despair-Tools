// DSS hod.input.suppress (bh_inputsup.h): the retained button mask (the game side, features.h behaviour_input, clears
// it from the input words after the `input` handlers). Included by test_bh_game.cpp.
static const char kSuppressLua[] = R"(
local function err(f) local ok, e = pcall(f) return ok and "ok" or tostring(e) end
step = 0
hod.on("after_update", function(p)
  if p.index == 1 then P1 = p return end
  step = step + 1
  if step == 1 then
    s1 = hod.input.suppress(p, 0x30, 2)
    e_mask = err(function() hod.input.suppress(p, -1, 2) end)
    e_reads = err(function() hod.input.suppress(p, 1, 3601) end)
    e_p = err(function() hod.input.suppress(nil, 1, 1) end)
  elseif step == 2 then
    s_remote = hod.input.suppress(P1, 1, 5)
    s2 = hod.input.suppress(p, 0x80000000, 100)
  elseif step == 3 then
    s_rel = hod.input.suppress(p, 0, 0)
  end
end)
)";

static void test_suppress_lua() {
  players_reset();
  g_p[0].local = 1, g_p[1].local = 0;
  std::string d = mod_dir("gsup");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(d + "\\main.lua", kSuppressLua);
  CHECK(run("gsup") == 1, "suppress: the mod loads");
  LoadedMod* m = find("gsup");
  if (!m || !m->lua) return (void)printf("%s", g_log.c_str());
  lua_State* L = m->lua->L;
  auto boolean = [&](const char* n) {
    lua_getglobal(L, n);
    int v = lua_type(L, -1) == LUA_TBOOLEAN ? lua_toboolean(L, -1) : -1;
    lua_pop(L, 1);
    return v;
  };
  ev_stage_enter(); ev_stage_start();
  frame();   // (step 1)
  CHECK(boolean("s1") == 1, "suppress: this machine's player");
  CHECK(gstr(m, "e_mask").find("buttons must be a mask") != std::string::npos &&
            gstr(m, "e_reads").find("reads must be a whole number 0-3600") != std::string::npos &&
            gstr(m, "e_p").find("must be a player") != std::string::npos,
        "suppress: bad mask, reads or player raises");
  CHECK(isup_take(g_p[0].guest) == 0x30 && isup_take(g_p[0].guest) == 0x30 && isup_take(g_p[0].guest) == 0 &&
            g_isup_n.load() == 0,
        "suppress: the mask for 2 reads, then gone");
  frame();   // (step 2)
  CHECK(boolean("s_remote") == 0 && isup_take(g_p[1].guest) == 0, "suppress: false for a remote copy");
  CHECK(boolean("s2") == 1 && isup_take(g_p[0].guest) == 0x80000000u, "suppress: the top bit");
  frame();   // (step 3)
  CHECK(boolean("s_rel") == 1 && isup_take(g_p[0].guest) == 0, "suppress: 0 releases");
  isup_set(g_p[0].guest, &m->mod, 1, 10);
  m->mod.off.store(true);
  CHECK(isup_take(g_p[0].guest) == 0 && g_isup_n.load() == 0, "suppress: its mod off: it goes");
  m->mod.off.store(false);
  isup_set(g_p[0].guest, &m->mod, 1, 10);
  ev_stage_end();
  CHECK(g_isup_n.load() == 0, "suppress: cleared at stage end");
  if (g_fail) printf("%s", g_log.c_str());
}
