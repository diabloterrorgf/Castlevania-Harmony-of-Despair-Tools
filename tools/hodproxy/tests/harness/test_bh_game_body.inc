// Familiars G1 (hod.body_sprite, p.body.frame), G2 (depth, list on draws) and G9 (p.character); the global tick
// (p == nil). Included by test_bh_game.cpp after test_bh_game_draw.inc (collect, g_drawn).

static const char kBodyLua[] = R"(
local function err(f) local ok, e = pcall(f) return ok and "" or tostring(e) end
mode = "none"
gticks, gframes = 0, 0
hod.on("tick", function(p, dt) if p == nil then gticks = gticks + 1 end end)
hod.on("frame", function(p, dt) if p == nil then gframes = gframes + 1 end end)
hod.on("frame", function(p, dt)
  if p.index ~= 0 then return end
  B0 = hod.body_sprite(p)
  ch, chg = p.character, hod.get(p, "character")
  bt = p.body
  bf, bfg = bt and bt.frame, hod.get(p, "body.frame")
  ba, bag = bt and bt.anim, hod.get(p, "body.anim")
  pt = hod.get(p, "playtime")
  for _, q in ipairs(hod.players()) do if q.index == 1 then pt1 = hod.get(q, "playtime") end end
  ready = hod.sprite_ready(B0)
  for _, q in ipairs(hod.players()) do if q.index == 1 then B1 = hod.body_sprite(q) end end
  if mode == "body" then
    ok1 = hod.draw(B0, 300, p.x, p.y, {depth = 40000, list = 5})
    ok2 = hod.draw(B1, 7, 0, 0)
    okq = hod.draw_quads{source = {B0, 12}, verts = {{0, 0, 0, 0}, {8, 0, 1, 0}, {8, 8, 1, 1}, {0, 8, 0, 1}},
                         depth = -5, list = 0}
    rect = {hod.frame_rect(B0, 12)}
  elseif mode == "bad" then
    e_list = err(function() hod.draw(B0, 0, 0, 0, {list = 7}) end)
    e_depth = err(function() hod.draw(B0, 0, 0, 0, {depth = 2e6}) end)
    e_frame = err(function() hod.draw(B0, 65536, 0, 0) end)
    e_arg = err(function() hod.body_sprite(5) end)
    e_past = err(function() hod.draw(1016, 0, 0, 0) end)
    e_layer = err(function() hod.draw(B0, 0, 0, 0, {layer = 1}) end)
    e_qlist = err(function()
      hod.draw_quads{source = {B0, 0}, verts = {{0, 0, 0, 0}, {1, 0, 1, 0}, {1, 1, 1, 1}, {0, 1, 0, 1}}, list = -1}
    end)
  end
end, {filter = {player = true}})
)";

// One frame as frame() runs it, with the body sprite's reads (has_anim) as the proxy gives them
static void frame_body(double dt = 1.0 / 60) {
  ev_frame_mark();
  for (auto& p : g_p) {
    GameScope s(&g_ctx_tag, g_fake_base);
    PlayerReads rd = {};
    rd.has_anim = p.body_frame >= 0;
    rd.frame = p.body_frame;
    ev_before_update(dt, p.guest, p.index);
    ev_player_update(dt, p.guest, p.index, (float)p.hp, &rd);
  }
}

static void test_body_art() {
  players_reset();
  g_p[0].character = 10, g_p[0].body_frame = 42, g_p[0].body_anim = 28;
  g_p[1].character = 2, g_p[1].body_frame = 3, g_p[1].body_anim = -1;
  std::string d = mod_dir("gbody");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(d + "\\main.lua", kBodyLua);
  CHECK(run("gbody") == 1, "body: the mod loads");
  LoadedMod* m = find("gbody");
  if (!m || !m->lua) return (void)printf("%s", g_log.c_str());
  lua_State* L = m->lua->L;
  auto num = [&](const char* n) {
    lua_getglobal(L, n);
    double v = lua_isnil(L, -1) ? -999 : lua_tonumber(L, -1);
    lua_pop(L, 1);
    return v;
  };
  auto boolean = [&](const char* n) {
    lua_getglobal(L, n);
    int v = lua_type(L, -1) == LUA_TBOOLEAN ? lua_toboolean(L, -1) : -1;
    lua_pop(L, 1);
    return v;
  };
  auto mode = [&](const char* s) {
    lua_pushstring(L, s);
    lua_setglobal(L, "mode");
  };
  CHECK(g_nsprites == 0 && g_wants_body_art.load() && ev_draws_wanted(),
        "body: naming hod.body_sprite wants the owner draw without a sprite file");
  ev_stage_enter(); ev_stage_start();
  frame();
  CHECK(num("ch") == 10 && num("chg") == 10, "character: p.character and hod.get (G9)");
  CHECK(num("bf") == 42 && num("bfg") == 42, "body.frame: p.body.frame and hod.get(p, \"body.frame\") (G1)");
  CHECK(num("ba") == 28 && num("bag") == 28, "body.anim: p.body.anim and hod.get(p, \"body.anim\") (v0.75)");
  CHECK(num("pt") == 5400 && num("pt1") == -999, "playtime: this machine's player only, nil for a remote copy (K7 C4 prep)");
  CHECK(boolean("ready") == 0, "body sprite_ready: false before an update saw the body");
  frame_body();
  CHECK(boolean("ready") == 1, "body sprite_ready: true once an update saw the body");
  CHECK(num("B0") == kBodySpriteId && num("B1") == kBodySpriteId + 1,
        "body_sprite: the player number + 1000 (player 1 seen since its first update)");
  g_p[0].body_frame = -1;
  frame_body();
  CHECK(num("bt") == -999 && num("bfg") == -999 && boolean("ready") == 0, "body.frame: nil after a restart (-1), p.body nil");
  g_p[0].body_frame = 42;
  // the draws
  mode("body");
  frame_body();
  CHECK(boolean("ok1") == 1 && boolean("ok2") == 1 && boolean("okq") == 1, "body: draws queued");
  collect(0);
  bool dr = g_drawn.size() == 3;
  if (dr) {
    const DrawCmd &a = g_drawn[0].c, &b = g_drawn[1].c, &q = g_drawn[2].c;
    dr = a.sprite == (uint32_t)kBodyAsset && a.frame == 300 && a.depth == 40000 && a.list == 5 && a.kind == 0 &&
         b.sprite == (uint32_t)kBodyAsset + 1 && b.frame == 7 && b.depth != b.depth && b.list == 0xFF &&
         q.sprite == (uint32_t)kBodyAsset && q.kind == 1 && q.frame == 12 && q.depth == -5 && q.list == 0;
  }
  CHECK(dr, "body: the body values, depth and list reach the draw (default: NaN, 0xFF)");
  luaL_dostring(L, "nrect = #rect");
  CHECK(num("nrect") == 0, "body frame_rect: nil until a draw taught it");
  body_learn(0, 0x5000, 12, -4, -30, 8, 30);
  body_learn(0, 0x5000, 12, 1, 1, 1, 1);   // (learned once)
  frame_body();
  luaL_dostring(L, "r1, r2, r3, r4 = rect[1], rect[2], rect[3], rect[4]");
  CHECK(num("r1") == -4 && num("r2") == -30 && num("r3") == 8 && num("r4") == 30, "body frame_rect: the learned rectangle");
  body_learn(0, 0x6000, 13, 0, 0, 1, 1);   // (another resource: the table starts again)
  frame_body();
  luaL_dostring(L, "nrect = #rect");
  CHECK(num("nrect") == 0, "body frame_rect: forgotten when the body's resource changes");
  body_learn(0, 0x6000, 12, 0, 0, 2, 2);
  body_learn(0, 0x6000, kBodyRectFrames, 0, 0, 2, 2);   // (past the table: ignored)
  float r[4];
  CHECK(body_rect(0, 12, r) && r[2] == 2 && !body_rect(0, kBodyRectFrames, r) && !body_rect(1, 12, r),
        "body frame_rect: per player, a frame past the most is none");
#ifdef HOD_FORK_HOST
  body_learn(0, 0x6000, 3000, 0, 0, 5, 5);
  CHECK(body_rect(0, 3000, r) && r[2] == 5 && !body_rect(0, 2999, r), "body frame_rect: every frame a body can have (1,024 before)");
#endif
  // the checks
  mode("bad");
  frame_body();
  CHECK(gstr(m, "e_list").find("list must be an integer from 0 to 6") != std::string::npos &&
            gstr(m, "e_depth").find("depth") != std::string::npos &&
            gstr(m, "e_frame").find("one of the sprite's frames") != std::string::npos &&
            gstr(m, "e_arg").find("must be a player") != std::string::npos &&
            gstr(m, "e_past").find("this mod's sprites") != std::string::npos &&
            gstr(m, "e_layer").find("layer is \"far\"") != std::string::npos &&
            gstr(m, "e_qlist").find("list") != std::string::npos,
        "body: bad arguments raise");
  // the global tick (p == nil): once per 1/60 s tick of the frames' time, run by the first player update of a frame
  mode("none");
  luaL_dostring(L, "gticks, gframes = 0, 0");
  for (int i = 0; i < 30; i++) frame_body();
  CHECK(num("gticks") == 30 && num("gframes") == 30, "tick (p == nil): one a frame at 60 fps (and one global frame)");
  luaL_dostring(L, "gticks, gframes = 0, 0");
  for (int i = 0; i < 10; i++) frame_body(1.0 / 30);
  CHECK(num("gticks") == 20 && num("gframes") == 10, "tick (p == nil): two a frame at 30 fps");
  // the stage's end forgets the bodies
  ev_stage_end();
  CHECK(!body_rect(0, 12, r) && !g_body_live[0].load(), "body: the stage's end forgets the bodies");
}

static void test_body_wasm() {
  players_reset();
  g_p[0].character = 12, g_p[0].body_frame = 77;
  std::string d = mod_dir("gbodyw");
  write_text(d + "\\behaviour.txt", "api 1\nwasm main\n");
  std::string wasm = read_text("out/bodyart.wasm");
  CHECK(wasm.size() > 8, "body wasm: the module was built");
  write_text(d + "\\main.wasm", wasm);
  CHECK(run("gbodyw") == 1, "body wasm: the mod loads");
  LoadedMod* m = find("gbodyw");
  if (!m || m->mod.off.load() || !m->nwasm) return (void)printf("%s", g_log.c_str());
  CHECK(g_wants_body_art.load(), "body wasm: importing body_sprite wants the owner draw");
  ev_stage_enter(); ev_stage_start();
  frame_body();
  frame_body();
  CHECK(has("bodyart: body 1000 character 12 frame 77 ready 1 draws 11111"),
        "body wasm: body_sprite, character, body.frame, placed draws");
  collect(0);
  bool dr = g_drawn.size() == 5 && g_drawn[0].c.sprite == (uint32_t)kBodyAsset && g_drawn[0].c.frame == 300 &&
            g_drawn[0].c.depth == 40000 && g_drawn[0].c.list == 5 && g_drawn[1].c.kind == 1 &&
            g_drawn[1].c.depth != g_drawn[1].c.depth && g_drawn[1].c.list == 0xFF;
  CHECK(dr, "body wasm: depth and list reach the draw (NaN / -1: the body's own)");
  bool pal = g_drawn.size() == 5 && g_drawn[0].c.palette == -1 && g_drawn[0].c.palette_of == 0 &&
             g_drawn[2].c.frame == 301 && g_drawn[2].c.palette == 1 && g_drawn[2].c.palette_of == draw_name_hash("p_wpf0", 6) &&
             g_drawn[3].c.kind == 1 && g_drawn[3].c.palette == 3 && g_drawn[3].c.palette_of == 0;
  CHECK(pal, "body wasm: draw_palette / draw_quads_palette: the row and palette_of reach the draw");
  CHECK(g_drawn.size() == 5 && g_drawn[4].c.frame == 302 && g_drawn[4].c.pivot_x == 3 && g_drawn[4].c.pivot_y == -4 &&
            g_drawn[4].c.palette == -1 && g_drawn[0].c.pivot_x == 0 && g_drawn[0].c.pivot_y == 0,
        "body wasm: draw_pivot's pivot_x / pivot_y reach the draw (as hod.draw{pivot_x, pivot_y}); other draws keep 0");
  frame_body();
  frame_body();
  CHECK(m->mod.off.load(), "body wasm: list 7 traps");
  {
    IM3Function f = nullptr;
    m->mod.off.store(false);   // (back on after list 7's trap, to reach the pivot check)
    CHECK(wm_call(m->wasm[0], "pivot_bad", 0, nullptr, kWasmHandlerUnits, 200, &f) != WCALL_OK && has("-4096..4096"),
          "body wasm: draw_pivot with pivot_x 4097 traps");
  }
  ev_stage_end();
}
