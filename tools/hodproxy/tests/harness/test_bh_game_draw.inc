// The cast art (bh_draw_api.h) and the proof mods' art, included by test_bh_game.cpp.

struct Drawn {
  DrawCmd c;
  std::vector<QuadVert> v;
  int pass;
};
static std::vector<Drawn> g_drawn;
static void collect_one(void* ud, const DrawCmd& c, const QuadVert* v) {
  Drawn d = {c, {}, *(int*)ud};
  if (v) d.v.assign(v, v + c.quad_count);
  g_drawn.push_back(d);
}
static void collect(int index) {
  g_drawn.clear();
  for (int pass = 0; pass < 2; pass++) ev_owner_draws(index, pass, collect_one, &pass);
}

static const char kDrawLua[] = R"(
local function err(f) local ok, e = pcall(f) return ok and "" or tostring(e) end
S1 = hod.sprite("data/opd/skill/rfx/p_rfx00.opd")
S1b = hod.sprite("data/opd/skill/rfx/p_rfx00.opd")
S2 = hod.sprite("data/opd/skill/acx/p_acx00.opd", {names = {"acx", "ACX"}})
e_path = err(function() hod.sprite("../x.opd") end)
e_path2 = err(function() hod.sprite("data/../x.opd") end)
e_names = err(function() hod.sprite("data/a/p_q.opd", {names = {"a b"}}) end)
e_load_draw = err(function() hod.draw(S1, 0, 0, 0) end)
mode = "none"
hod.on("stage_start", function() e_late = err(function() hod.sprite("data/a/p_late.opd") end) end)
hod.on("frame", function(p, dt)
  if p.index ~= 0 and p.index ~= 32 then return end   -- (32: the online local player, test_draw's online part)
  px, py, pf, psx = p.x, p.y, p.facing, p.scale_x
  if mode == "one" then
    ok1 = hod.draw(S1, 3, p.x, p.y, {blend = "add", scale_x = 2, opacity = 0.5, flip = true, tint = 0x123456, angle = 0.25})
    ok2 = hod.draw(S2, 1, 5, 6, {relative = "before_body"})
  elseif mode == "palette" then
    okp1 = hod.draw(S1, 2, 0, 0, {palette = 1})
    okp2 = hod.draw(S1, 2, 0, 0, {palette_of = "p_wpf0", palette = 0})
    okp3 = hod.draw_quads{source = {S1, 4}, verts = {{0, 0, 0, 0}, {1, 0, 1, 0}, {1, 1, 1, 1}, {0, 1, 0, 1}}, palette = 255, palette_of = "P_WPF0"}
    e_pal = err(function() hod.draw(S1, 0, 0, 0, {palette = 256}) end)
    e_palneg = err(function() hod.draw(S1, 0, 0, 0, {palette = -1}) end)
    e_palof = err(function() hod.draw(S1, 0, 0, 0, {palette_of = "p wpf0"}) end)
    e_palof2 = err(function() hod.draw(S1, 0, 0, 0, {palette_of = 5}) end)
  elseif mode == "quads" then
    okq = hod.draw_quads{source = {S1, 4}, verts = {{0, 0, 0, 0}, {10, 0, 1, 0, 0x80FF0000}, {10, 10, 1, 1}, {0, 10, 0, 1}}}
    e_q3 = err(function() hod.draw_quads{source = {S1, 4}, verts = {{0, 0, 0, 0}, {1, 0, 1, 0}, {1, 1, 1, 1}}} end)
    e_quv = err(function() hod.draw_quads{source = {S1, 4}, verts = {{0, 0, 2, 0}, {1, 0, 1, 0}, {1, 1, 1, 1}, {0, 1, 0, 1}}} end)
  elseif mode == "layer" then
    okl1 = hod.draw(S1, 0, 0, 0, {layer = "far"})
    okl2 = hod.draw_quads{source = {S1, 4}, verts = {{0, 0, 0, 0}, {1, 0, 1, 0}, {1, 1, 1, 1}, {0, 1, 0, 1}}, layer = "front_pers"}
    okl3 = hod.draw(S1, 0, 0, 0, {list = 2})
  elseif mode == "screen" then
    oks1 = hod.draw(S1, 0, 10, 20, {space = "screen"})
    oks2 = hod.draw_quads{source = {S1, 4}, verts = {{0, 0, 0, 0}, {30, 0, 1, 0}, {30, 5, 1, 1}, {0, 5, 0, 1}}, space = "screen"}
    oks3 = hod.draw(S1, 0, 10, 20, {space = "world"})
    e_space = err(function() hod.draw(S1, 0, 0, 0, {space = "hud"}) end)
    oks4 = hod.draw(S1, 0, 10, 20, {snap = true, pivot_x = -14})
    e_snap = err(function() hod.draw(S1, 0, 0, 0, {snap = 1}) end)
    e_snapq = err(function() hod.draw_quads{source = {S1, 4}, verts = {{0, 0, 0, 0}, {1, 0, 1, 0}, {1, 1, 1, 1}, {0, 1, 0, 1}}, snap = true} end)
  elseif mode == "full" then
    n = 0
    while hod.draw(S1, 0, 0, 0) do n = n + 1 end
  elseif mode == "stop" then
    hod.draw(S1, 1, 0, 0)
    error("stopped")
  elseif mode == "bad" then
    e_frame = err(function() hod.draw(S1, 99, 0, 0) end)
    e_sprite = err(function() hod.draw(7, 0, 0, 0) end)
    e_layer = err(function() hod.draw(S1, 0, 0, 0, {layer = 2}) end)
    e_layer2 = err(function() hod.draw(S1, 0, 0, 0, {layer = "top"}) end)
    e_layer3 = err(function() hod.draw(S1, 0, 0, 0, {layer = "bg", list = 2}) end)
    e_opt = err(function() hod.draw(S1, 0, 0, 0, {bogus = 1}) end)
    e_scale = err(function() hod.draw(S1, 0, 0, 0, {scale_x = 0}) end)
    rect = {hod.frame_rect(S1, 4)}
    ready1 = hod.sprite_ready(S1)
    ready2 = hod.sprite_ready(S2)
  end
end, {filter = {player = true}})
hod.on("frame", function(p, dt)
  if mode == "global" then e_global = err(function() hod.draw(S1, 0, 0, 0) end) end
end)
)";

// assets.textures (spec v0.52, bh_texture.h): the Mod Loader's `assets` data file's textures join the mod's
// sprites at load; hod.texture and draw_quads' source = {texture = id}; WASM texture (out/texture.wasm)
static const char kTexAssets[] =
    R"({"sprites": {}, "sounds": {}, "textures": {"stripe": {"path": "data/opd/skill/p_txab12cd.opd", "frame": 0, "w": 64, "h": 32},
                                                  "dot": {"path": "data/opd/skill/p_txab12cd.opd", "frame": 1, "w": 16, "h": 16}}})";
static const char kTexLua[] = R"(
local function err(f) local ok, e = pcall(f) return ok and "" or tostring(e) end
S1 = hod.sprite("data/opd/skill/rfx/p_rfx00.opd")
ts, tf = hod.texture("stripe")
ds, df = hod.texture("dot")
e_tex = err(function() hod.texture("nope") end)
e_tex2 = err(function() hod.texture(5) end)
hod.on("frame", function(p, dt)
  if p.index ~= 0 then return end
  okt = hod.draw_quads{source = {texture = "dot"}, verts = {{0, 0, 0, 0}, {8, 0, 1, 0}, {8, 8, 1, 1}, {0, 8, 0, 1}}, layer = "front"}
  okd = hod.draw(ds, df, 1, 2)
  e_src = err(function() hod.draw_quads{source = {texture = "nope"}, verts = {{0, 0, 0, 0}, {8, 0, 1, 0}, {8, 8, 1, 1}, {0, 8, 0, 1}}} end)
  e_mix = err(function() hod.draw_quads{source = {S1, 0, texture = "dot"}, verts = {{0, 0, 0, 0}, {8, 0, 1, 0}, {8, 8, 1, 1}, {0, 8, 0, 1}}} end)
end, {filter = {player = true}})
)";
static void test_texture() {
  players_reset();
  std::string d = mod_dir("gtex");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\ndata assets\n");
  write_text(d + "\\assets.json", kTexAssets);
  write_text(d + "\\main.lua", kTexLua);
  CHECK(run("gtex") == 1, "texture: the mod loads");
  LoadedMod* m = find("gtex");
  if (!m || !m->lua || m->mod.off.load()) return (void)printf("%s", g_log.c_str());
  lua_State* L = m->lua->L;
  auto num = [&](const char* n) {
    lua_getglobal(L, n);
    double v = lua_tonumber(L, -1);
    lua_pop(L, 1);
    return v;
  };
  CHECK(g_nsprites == 2 && !strcmp(sprite_at(0).path, "data/opd/skill/p_txab12cd.opd") && m->mod.ntex == 2 &&
            !strcmp(sprite_at(0).names[3], "txab12cd"),
        "texture: the textures' sprite joins the mod's sprites at load (one file, default names), before the scripts");
  CHECK(num("ts") == 1 && num("tf") == 0 && num("ds") == 1 && num("df") == 1 && num("S1") == 2,
        "texture: hod.texture gives the sprite and the frame");
  CHECK(gstr(m, "e_tex").find("not one of this mod's textures") != std::string::npos &&
            gstr(m, "e_tex2").find("not one of this mod's textures") != std::string::npos,
        "texture: an unknown id raises");
  sprite_set_state(0, true, 2);
  ev_stage_start();
  frame();
  collect(0);
  bool q = g_drawn.size() == 2 && g_drawn[0].c.kind == 1 && g_drawn[0].c.sprite == 0 && g_drawn[0].c.frame == 1 &&
           g_drawn[0].c.list == 5 && g_drawn[0].c.layer_abs == 1 && g_drawn[0].v.size() == 4 && g_drawn[1].c.kind == 0 &&
           g_drawn[1].c.sprite == 0 && g_drawn[1].c.frame == 1;
  CHECK(q, "texture: draw_quads source = {texture} and hod.draw of hod.texture's pair reach the draw");
  CHECK(gstr(m, "e_src").find("not one of this mod's textures") != std::string::npos &&
            gstr(m, "e_mix").find("not both") != std::string::npos,
        "texture: a bad source.texture, or one mixed with a sprite, raises");
  ev_stage_end();
  // a shape the Mod Loader never writes: refused at load
  write_text(d + "\\assets.json", R"({"textures": {"dot": {"path": "data/opd/skill/p_txab12cd.opd", "frame": 300}}})");
  CHECK(run("gtex") == 0 && has("assets.textures: an entry the Mod Loader never writes"), "texture: a bad entry refuses the load");
  write_text(d + "\\assets.json", R"({"textures": {"Dot": {"path": "data/opd/skill/p_txab12cd.opd", "frame": 0}}})");
  CHECK(run("gtex") == 0, "texture: a bad id refuses the load");
  // WebAssembly
  std::string wd = mod_dir("gtexw");
  write_text(wd + "\\behaviour.txt", "api 1\nwasm main\ndata assets\n");
  write_text(wd + "\\assets.json", kTexAssets);
  std::string wasm = read_text("out/texture.wasm");
  CHECK(wasm.size() > 8, "texture wasm: the module was built");
  write_text(wd + "\\main.wasm", wasm);
  CHECK(run("gtexw") == 1, "texture wasm: the mod loads");
  LoadedMod* w = find("gtexw");
  if (!w || w->mod.off.load() || !w->nwasm) return (void)printf("%s", g_log.c_str());
  sprite_set_state(0, true, 2);
  ev_stage_start();
  frame();
  CHECK(has("texture: s1 f1 q1"), "texture wasm: texture gives the sprite and frame; draw_quads draws it");
  collect(0);
  CHECK(g_drawn.size() == 1 && g_drawn[0].c.kind == 1 && g_drawn[0].c.sprite == 0 && g_drawn[0].c.frame == 1,
        "texture wasm: the quads reach the draw");
  ev_stage_end();
  if (g_fail) printf("%s", g_log.c_str());
}

static void test_draw() {
  players_reset();
  std::string d = mod_dir("gdraw");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(d + "\\main.lua", kDrawLua);
  CHECK(run("gdraw") == 1, "draw: the mod loads");
  LoadedMod* m = find("gdraw");
  if (!m || !m->lua) return (void)printf("%s", g_log.c_str());
  lua_State* L = m->lua->L;
  auto num = [&](const char* n) {
    lua_getglobal(L, n);
    double v = lua_tonumber(L, -1);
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
  CHECK(num("S1") == 1 && num("S1b") == 1 && num("S2") == 2 && g_nsprites == 2, "sprite: ids per mod, one per file");
  CHECK(!strcmp(sprite_at(0).names[0], "p_rfx00") && !strcmp(sprite_at(0).names[1], "P_RFX00") &&
            !strcmp(sprite_at(0).names[2], "p_rfx00.opd") && !strcmp(sprite_at(0).names[3], "rfx00") &&
            sprite_at(0).nnames == 4,
        "sprite: the default names (glyphs.h's)");
  CHECK(sprite_at(1).nnames == 2 && !strcmp(sprite_at(1).names[1], "ACX"), "sprite: names given");
  CHECK(gstr(m, "e_path").find("game path") != std::string::npos && gstr(m, "e_path2").find("game path") != std::string::npos &&
            gstr(m, "e_names").find("printable") != std::string::npos,
        "sprite: bad paths and names raise");
  CHECK(gstr(m, "e_load_draw").find("only in a player's update") != std::string::npos, "draw: not while loading");
  sprite_set_state(0, true, 40);
  sprite_set_state(1, false, 0);
  ev_stage_start();
  CHECK(gstr(m, "e_late").find("only while the mod loads") != std::string::npos, "sprite: only while loading");
  frame();
  CHECK(num("px") == 100 && num("py") == 200 && num("pf") == 1 && num("psx") == 2, "fields: x, y, facing, scale_x");
  // one frame's draws, drawn after its publish
  mode("one");
  frame();
  CHECK(boolean("ok1") == 1 && boolean("ok2") == 1, "draw: queued in a player's frame handler");
  collect(0);
  bool one = g_drawn.size() == 2 && g_drawn[0].pass == 0 && g_drawn[0].c.sprite == 1 && g_drawn[0].c.frame == 1 &&
             g_drawn[0].c.x == 5 && g_drawn[0].c.relative == 1 && g_drawn[1].pass == 1;
  if (one) {
    const DrawCmd& c = g_drawn[1].c;
    one = c.sprite == 0 && c.frame == 3 && c.x == 100 && c.y == 200 && c.blend == 1 && c.scale_x == 2 && c.scale_y == 1 &&
          c.opacity == 0.5f && c.flip == 1 && c.tint == 0xFF123456u && c.angle == 0.25f && c.kind == 0;
  }
  CHECK(one, "draw: the options reach the draw (before_body in pass 0)");
  collect(1);
  CHECK(g_drawn.empty(), "draw: only its player's list");
  mode("none");
  frame();
  collect(0);
  CHECK(g_drawn.empty(), "draw: a frame without draws draws nothing");
  // palette rows and palette_of
  mode("palette");
  frame();
  collect(0);
  bool pl = boolean("okp1") == 1 && boolean("okp2") == 1 && boolean("okp3") == 1 && g_drawn.size() == 3 &&
            g_drawn[0].c.palette == 1 && g_drawn[0].c.palette_of == 0 && g_drawn[1].c.palette == 0 &&
            g_drawn[1].c.palette_of == draw_name_hash("p_wpf0", 6) && g_drawn[2].c.kind == 1 &&
            g_drawn[2].c.palette == 255 && g_drawn[2].c.palette_of == draw_name_hash("P_WPF0", 6) &&
            draw_name_hash("p_wpf0", 6) == 0x47AD8C6Du;
  CHECK(pl, "draw: palette and palette_of reach the draw (FNV-1 of the name, case-sensitive)");
  CHECK(gstr(m, "e_pal").find("palette") != std::string::npos && gstr(m, "e_palneg").find("palette") != std::string::npos &&
            gstr(m, "e_palof").find("palette_of is a resource name") != std::string::npos &&
            gstr(m, "e_palof2").find("palette_of is a resource name") != std::string::npos,
        "draw: a bad palette or palette_of raises");
  // quads
  mode("quads");
  frame();
  collect(0);
  bool q = boolean("okq") == 1 && g_drawn.size() == 1 && g_drawn[0].c.kind == 1 && g_drawn[0].v.size() == 4 &&
           g_drawn[0].v[1].x == 10 && g_drawn[0].v[1].u == 1 && g_drawn[0].v[1].color == 0x80FF0000u &&
           g_drawn[0].v[0].color == 0xFFFFFFFFu && g_drawn[0].c.frame == 4;
  CHECK(q, "draw_quads: the vertices reach the draw");
  CHECK(gstr(m, "e_q3").find("4, 8") != std::string::npos && gstr(m, "e_quv").find("u and v 0..1") != std::string::npos,
        "draw_quads: bad vertex lists raise");
  // layer (v0.47): a named list, drawn exactly there (layer_abs); list alone keeps the old rules
  mode("layer");
  frame();
  collect(0);
  bool ly = boolean("okl1") == 1 && boolean("okl2") == 1 && boolean("okl3") == 1 && g_drawn.size() == 3 &&
            g_drawn[0].c.list == 0 && g_drawn[0].c.layer_abs == 1 && g_drawn[1].c.kind == 1 && g_drawn[1].c.list == 6 &&
            g_drawn[1].c.layer_abs == 1 && g_drawn[2].c.list == 2 && g_drawn[2].c.layer_abs == 0;
  CHECK(ly, "draw: layer names a list and draws exactly there; list alone does not");
  // space (v0.66): "screen" marks the draw (the owner draw places it with the camera then); "world" and none do not
  mode("screen");
  frame();
  collect(0);
  bool sc = boolean("oks1") == 1 && boolean("oks2") == 1 && boolean("oks3") == 1 && g_drawn.size() == 4 &&
            g_drawn[0].c.screen == 1 && g_drawn[0].c.x == 10 && g_drawn[0].c.y == 20 && g_drawn[1].c.kind == 1 &&
            g_drawn[1].c.screen == 1 && g_drawn[1].v.size() == 4 && g_drawn[1].v[2].x == 30 && g_drawn[2].c.screen == 0 &&
            g_drawn[0].c.snap == 0 && g_drawn[2].c.snap == 0;
  // snap (v0.67): hod.draw marks a world draw (the owner draw puts it on whole back buffer pixels); a non-boolean raises;
  // draw_quads takes no snap
  bool sn = boolean("oks4") == 1 && g_drawn[3].c.snap == 1 && g_drawn[3].c.screen == 0 && g_drawn[3].c.pivot_x == -14 &&
            gstr(m, "e_snap").find("snap is true or false") != std::string::npos &&
            gstr(m, "e_snapq").find("snap") != std::string::npos;
  CHECK(sn, "draw: snap = true marks a world hod.draw, keeps its pivot; a non-boolean raises; draw_quads refuses it");
  CHECK(sc && gstr(m, "e_space").find("space is \"world\" or \"screen\"") != std::string::npos,
        "draw: space \"screen\" marks draw and draw_quads; \"world\" does not; another value raises");
  // the cap
  mode("full");
  frame();
  CHECK(num("n") == kMaxDraws, "draw: 512 a frame, then false");
  // the checks
  mode("bad");
  frame();
  CHECK(gstr(m, "e_frame").find("one of the sprite's frames") != std::string::npos &&
            gstr(m, "e_sprite").find("this mod's sprites") != std::string::npos &&
            gstr(m, "e_layer").find("layer is \"far\"") != std::string::npos &&
            gstr(m, "e_layer2").find("layer is \"far\"") != std::string::npos &&
            gstr(m, "e_layer3").find("one of layer and list") != std::string::npos &&
            gstr(m, "e_opt").find("unknown option") != std::string::npos &&
            gstr(m, "e_scale").find("scale_x") != std::string::npos,
        "draw: bad arguments raise");
  luaL_dostring(L, "nrect = #rect");
  CHECK(num("nrect") == 0, "frame_rect: nil until a draw taught it");
  CHECK(boolean("ready1") == 0 && boolean("ready2") == 0, "sprite_ready: false until found");
  sprite_learn(0, 4, -3, -20, 6, 20);
  sprite_set_ready(0, true);
  sprite_set_ready(1, true);
  frame();
  luaL_dostring(L, "r1, r2, r3, r4 = rect[1], rect[2], rect[3], rect[4]");
  CHECK(num("r1") == -3 && num("r2") == -20 && num("r3") == 6 && num("r4") == 20, "frame_rect: the learned rectangle");
  CHECK(boolean("ready1") == 1 && boolean("ready2") == 0, "sprite_ready: found and there (a missing file never is)");
  // online (player's report 2026-12-04): the game numbers players from 32; the proxy hands the engine their owner
  // slots (owner_of_number, as features.h does), so their handlers run as players and their draws are drawn
  CHECK(owner_of_number(0) == 0 && owner_of_number(3) == 3 && owner_of_number(15) == 15 && owner_of_number(16) == -1 &&
            owner_of_number(31) == -1 && owner_of_number(32) == 8 && owner_of_number(33) == 9 &&
            owner_of_number(39) == 15 && owner_of_number(40) == -1 && owner_of_number(-1) == -1,
        "owner_of_number: 0-15 kept, online 32-39 -> slots 8-15, the rest none");
  {
    g_p[0].index = 32, g_p[1].index = 33;
    auto frame_online = [&]() {
      ev_frame_mark();
      for (auto& p : g_p) {
        GameScope s(&g_ctx_tag, g_fake_base);
        ev_before_update(1.0 / 60, p.guest, owner_of_number(p.index));
        ev_player_update(1.0 / 60, p.guest, owner_of_number(p.index), (float)p.hp);
      }
    };
    lua_pushnil(L), lua_setglobal(L, "ok1"), lua_pushnil(L), lua_setglobal(L, "ok2");
    mode("one");
    frame_online();
    CHECK(boolean("ok1") == 1 && boolean("ok2") == 1, "draw online: queued in player 32's frame handler");
    collect(owner_of_number(32));
    CHECK(g_drawn.size() == 2 && g_drawn[0].pass == 0 && g_drawn[1].pass == 1 && g_drawn[1].c.frame == 3,
          "draw online: player 32's draws published to its slot and drawn");
    collect(0);
    bool none0 = g_drawn.empty();
    collect(owner_of_number(33));
    CHECK(none0 && g_drawn.empty(), "draw online: only player 32's list (slot 0 and player 33's empty)");
    mode("none");
    frame_online();
    collect(owner_of_number(32));
    CHECK(g_drawn.empty(), "draw online: the next frame's empty list replaces it (its drain point ran)");
    g_p[0].index = 0, g_p[1].index = 1;
    frame();
  }
  // outside a player's update
  mode("global");
  frame();
  CHECK(gstr(m, "e_global").find("only in a player's update") != std::string::npos, "draw: not in the global frame");
  // a stopped entry's draws go (last: the error turns the mod off)
  mode("stop");
  frame();
  collect(0);
  CHECK(g_drawn.empty() && m->mod.off.load(), "draw: a stopped entry's draws are cut");
  ev_stage_end();
  test_texture();
}

// The proof mods' art against the mock: a cast with the sprites there and loaded draws rings, plume and flecks
static int count_frames(uint32_t lo, uint32_t hi, int kind = -1) {
  int n = 0;
  for (auto& d : g_drawn) n += d.c.frame >= lo && d.c.frame < hi && (kind < 0 || d.c.kind == kind);
  return n;
}
static void test_proof_art() {
  players_reset();
  copy_proof("proof-refectio");
  CHECK(run("proof-refectio") == 1, "art: refectio loads");
  LoadedMod* m = find("proof-refectio");
  if (!m || !m->lua) return (void)printf("%s", g_log.c_str());
  CHECK(g_nsprites == 1 && !strcmp(sprite_at(0).path, "data/opd/skill/rfx/p_rfx00.opd"), "art: refectio's sprite");
  sprite_set_state(0, true, 106);   // (26 + 8 x 10 bands)
  ev_stage_start();
  frame();
  g_p[0].hp = 50;
  cast(0, 8, 0);
  frame();
  collect(0);
  CHECK(g_drawn.empty(), "art: nothing while the sprite isn't loaded");
  sprite_set_ready(0, true);
  for (int i = 0; i < 3; i++) frame();
  collect(0);
  bool rings = count_frames(0, 12) >= 1;
  for (auto& d : g_drawn)
    if (d.c.frame < 12) rings = rings && d.c.blend == 1 && d.c.scale_x == 2;
  CHECK(rings, "art: the rings (additive, at the body's scale)");
  CHECK(count_frames(26, 106, 0) == 20 && count_frames(26, 106, 1) == 0, "art: plume bands drawn plain while unlearned");
  for (uint32_t f = 26; f < 106; f++) sprite_learn(0, f, -16, -8, 32, 8);
  frame();
  collect(0);
  CHECK(count_frames(26, 106, 1) == 20 && count_frames(26, 106, 0) == 0, "art: the plume as quads once learned");
  bool qok = true;
  for (auto& d : g_drawn)
    if (d.c.kind == 1)
      for (auto& v : d.v) qok = qok && std::isfinite(v.x) && std::isfinite(v.y) && v.u >= 0 && v.u <= 1 && (v.color >> 24) <= 255;
  CHECK(qok, "art: plume vertices finite");
  for (int i = 0; i < 30; i++) frame();
  collect(0);
  CHECK(count_frames(20, 26) >= 1, "art: flecks");
  CHECK(count_frames(0, 12) == 0, "art: the rings end");
  // a remote copy's cast shows the art too (its own list), no heal
  g_calls.clear();
  cast(1, 8, 0);
  frame();
  frame();
  collect(1);
  CHECK(!g_drawn.empty() && count(GF_RECOVER, 0x2000) == 0, "art: a remote copy's cast is drawn, not healed");
  ev_stage_end();
  collect(0);
  CHECK(g_drawn.empty(), "art: the stage's end clears the lists");
  CHECK(!m->mod.off.load(), "art: refectio still on");
  if (g_fail) printf("%s", g_log.c_str());

  players_reset();
  copy_proof("proof-arma-custos");
  CHECK(run("proof-arma-custos") == 1, "art: arma loads");
  m = find("proof-arma-custos");
  if (!m || !m->lua) return (void)printf("%s", g_log.c_str());
  sprite_set_state(0, true, 16);
  sprite_set_ready(0, true);
  ev_stage_start();
  frame();
  cast(0, 9, 0);
  frame();   // (a claimed glyph: its cast handler runs at the player's drain, K7 C1)
  frame();
  collect(0);
  bool head = false;
  for (auto& d : g_drawn)
    if (d.c.frame >= 12 && d.c.frame < 16) head = d.c.x == 100 - 20 * 2 && d.c.y == 200 - 42 * 2 && d.c.flip == 0 && d.c.blend == 0;
  CHECK(head && count_frames(0, 12) >= 1, "art: arma's head (offset, facing right) and the ring burst");
  for (int i = 0; i < 60; i++) frame();
  collect(0);
  CHECK(count_frames(12, 16) == 1 && count_frames(0, 12) == 0, "art: the head stays, the rings end");
  CHECK(!m->mod.off.load(), "art: arma still on");
  ev_stage_end();
  if (g_fail) printf("%s", g_log.c_str());
}

// --- the proof's third part: Refectio in WebAssembly ----------------------------------------------------------------------
static void test_refectio_wasm() {
  players_reset();
  std::string src = "../../../../tools/hodproxy/behaviour/proof/proof-refectio-wasm", d = mod_dir("proof-refectio-wasm");
  for (const char* f : {"behaviour.txt", "settings.json"}) write_text(d + "/" + f, read_text(src + "/" + f));
  write_text(d + "/items.json", items_json(8));
  std::string wasm = read_text("out/proof-refectio-wasm.wasm");
  CHECK(wasm.size() > 8, "wasm: the module was built");
  write_text(d + "/main.wasm", wasm);
  CHECK(run("proof-refectio-wasm") == 1, "wasm: the proof mod loads");
  LoadedMod* m = find("proof-refectio-wasm");
  if (!m || m->mod.off.load() || !m->nwasm) return (void)printf("%s", g_log.c_str());
  CHECK(g_nsprites == 1 && !strcmp(sprite_at(0).path, "data/opd/skill/rfx/p_rfx00.opd"), "wasm: its sprite (hod.sprite)");
  sprite_set_state(0, true, 106);
  ev_stage_start();
  frame();
  CHECK(cast(0, 7, 0) == CAST_NATIVE, "wasm: another glyph is the game's");
  g_p[0].hp = 50;
  CHECK(cast(0, 8, 1) == CAST_HANDLED, "wasm: its glyph is handled");
  frame();   // (a claimed glyph: its cast handler runs at the player's drain, K7 C1)
  CHECK(has("refectio-wasm: cast at level 2: 90.0 HP over 20 ticks"), "wasm: the total is the game's power");
  for (int i = 0; i < 60 * 21; i++) frame();
  CHECK(count(GF_RECOVER, 0x1000) == 20 && healed(0x1000) == 90 && g_p[0].hp == 140, "wasm: 20 ticks pay 90 HP");
  CHECK(count(GF_ADD_MASTERY) == 20, "wasm: a mastery point per tick that paid");
  bool sp = false;
  for (auto& c : g_calls)
    if (c.fn == GF_SKILL_POWER) sp = c.a[0] == 3 && c.a[1] == 8 && c.a[2] == 0x10005 && c.a[3] == 1;
  CHECK(sp, "wasm: skill_power with the game kind, index, handle, level");
  // clipped; the art once loaded
  g_calls.clear();
  g_p[0].hp = 197.5;
  cast(0, 8, 0);
  sprite_set_ready(0, true);
  for (int i = 0; i < 3; i++) frame();
  collect(0);
  bool rings = count_frames(0, 12) >= 1;
  for (auto& dd : g_drawn)
    if (dd.c.frame < 12) rings = rings && dd.c.blend == 1 && dd.c.scale_x == 2 && dd.c.x == 100 && dd.c.y == 200 - 12;
  CHECK(rings, "wasm: the rings drawn (draw import: additive, body scale, offset)");
  for (int i = 0; i < 60 * 3; i++) frame();
  CHECK(count(GF_RECOVER) == 1 && healed(0x1000) == 3 && g_p[0].hp == 200, "wasm: clipped to the room left");
  collect(0);
  CHECK(count_frames(20, 26) >= 1, "wasm: flecks");
  // a remote copy: art, no heal; death ends it
  g_calls.clear();
  CHECK(cast(1, 8, 0) == CAST_HANDLED, "wasm: a remote copy's cast");
  frame();
  frame();
  collect(1);
  CHECK(!g_drawn.empty() && count(GF_RECOVER) == 0 && count(GF_SKILL_POWER) == 0, "wasm: a remote cast is drawn, not healed");
  g_p[0].hp = 10;
  cast(0, 8, 0);
  frame();
  g_p[0].hp = 0;
  frame();
  g_p[0].hp = 10;
  g_calls.clear();
  for (int i = 0; i < 60 * 3; i++) frame();
  CHECK(count(GF_RECOVER) == 0, "wasm: death ends it");
  CHECK(!m->mod.off.load(), "wasm: still on");
  ev_stage_end();
  if (g_fail) printf("%s", g_log.c_str());
}

// Game test 2026-11-29: the player's handle made by its spawn event (no player index) before its first update: heals
// were refused. Its update names the index.
static void test_spawn_owner() {
  players_reset();
  copy_proof("proof-refectio");
  CHECK(run("proof-refectio") == 1, "spawn owner: the mod loads");
  ev_stage_start();
  for (auto& p : g_p) ev_obj_spawn(p.guest, K_PLAYER);
  ev_frame_mark();   // (drains the spawns: the handles are made without an owner)
  HandleSlot hs;
  CHECK(handle_get(g_handles, obj_find(0x1000), K_PLAYER, &hs) && hs.owner == -1, "spawn owner: made with none");
  frame();
  CHECK(handle_get(g_handles, obj_find(0x1000), K_PLAYER, &hs) && hs.owner == 0, "spawn owner: its update names it");
  g_p[0].hp = 50;
  cast(0, 8, 0);
  for (int i = 0; i < 60 * 3 + 5; i++) frame();
  CHECK(count(GF_RECOVER, 0x1000) == 3, "spawn owner: the heal goes through");
  ev_stage_end();
}

// The other stats (int, def, lck, atk): each modifier changes only its own stat's chain
static const char kStatsLua[] = R"(
local function err(f) local ok, e = pcall(f) return ok and "" or tostring(e) end
hod.on('frame', function(p)
  if made or not p.is_local then return end
  made = true
  for i, s in ipairs({'int', 'def', 'lck', 'atk'}) do hod.modifier{stat = s, player = p, add = i * 10, scale = 2} end
  e_con = err(function() hod.modifier{stat = 'con', player = p, add = 1} end)
  e_src = err(function() hod.modifier{stat = 'def', player = p, add = 1, source = 'hit'} end)
end, {filter = {player = true}})
)";
static void test_stats() {
  players_reset();
  std::string d = mod_dir("gstats");
  write_text(d + "/behaviour.txt", "api 1\nlua main\n");
  write_text(d + "/main.lua", kStatsLua);
  CHECK(run("gstats") == 1, "stats: the mod loads");
  LoadedMod* m = find("gstats");
  if (!m || !m->lua) return (void)printf("%s", g_log.c_str());
  ev_stage_start();
  frame();
  frame();
  uint64_t h = obj_find(0x1000);
  const uint8_t stats[4] = {MS_INT, MS_DEF, MS_LCK, MS_ATK};
  bool ok = true;
  for (int i = 0; i < 4; i++) {
    double v = 5;
    ok = ok && ev_modifiers(stats[i], h, -1, &v) && v == 5 * 2 + (i + 1) * 10;
  }
  CHECK(ok, "stats: int, def, lck, atk each value x scale + add");
  double v = 5;
  CHECK(!ev_modifiers(MS_STR, h, -1, &v) && v == 5, "stats: str untouched by the others");
  v = 5;
  CHECK(!ev_modifiers(MS_INT, obj_find(0x2000), -1, &v), "stats: only their player");
  CHECK(gstr(m, "e_con").find("not in this engine build") != std::string::npos, "stats: con not in this build");
  CHECK(gstr(m, "e_src").find("mp_gain only") != std::string::npos, "stats: source is mp_gain's only");
  ev_stage_end();
}

// No fixed sprite table. One mod with more sprites than the old 64 per mod and 255 in all
// gets them all (the table's blocks grow, the mod's list grows), up to kMaxModSprites, then "no sprite left".
static const char kManySpritesLua[] = R"(
ids = {}
for i = 1, 300 do ids[i] = hod.sprite(string.format("data/opd/many/p_m%03d.opd", i)) end
again = hod.sprite("data/opd/many/p_m150.opd")
n = 300
for i = 301, 999 do ids[i] = hod.sprite(string.format("data/opd/many/p_m%03d.opd", i)) n = i end
local ok, e = pcall(function() return hod.sprite("data/opd/many/p_over.opd") end)
e_full = ok and "" or tostring(e)
)";
static void test_many_sprites() {
  players_reset();
  std::string d = mod_dir("gmany");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(d + "\\main.lua", kManySpritesLua);
  CHECK(run("gmany") == 1, "many sprites: the mod loads");
  LoadedMod* m = find("gmany");
  const int before = 0;   // (run() empties the table: the earlier tests' blocks stay, reused)
  if (!m || !m->lua) return (void)printf("%s", g_log.c_str());
  lua_State* L = m->lua->L;
  auto num = [&](const char* n) {
    lua_getglobal(L, n);
    double v = lua_tonumber(L, -1);
    lua_pop(L, 1);
    return v;
  };
  lua_getglobal(L, "ids");
  lua_rawgeti(L, -1, 300);
  double id300 = lua_tonumber(L, -1);
  lua_pop(L, 2);
  CHECK(id300 == 300 && num("again") == 150 && num("n") == 999 && m->mod.nsprites == kMaxModSprites,
        "many sprites: 999 ids in one mod (300 past the old 255), a path asked twice keeps its id");
  CHECK(g_nsprites.load() == before + kMaxModSprites && !strcmp(sprite_at(before + 299).path, "data/opd/many/p_m300.opd") &&
            sprite_of(m->mod, 300) == before + 299 && sprite_of(m->mod, 999) == before + 998,
        "many sprites: the engine table holds them all, in blocks");
  CHECK(gstr(m, "e_full").find("no sprite left (999 per mod") != std::string::npos, "many sprites: past kMaxModSprites raises");
  CHECK(sprite_index(m->mod, kBodySpriteId) == kBodyAsset && sprite_is_body(kBodyAsset) && !sprite_is_body(kMaxSprites - 1),
        "many sprites: the body sprites' values and indexes stay apart from the table's");
}
