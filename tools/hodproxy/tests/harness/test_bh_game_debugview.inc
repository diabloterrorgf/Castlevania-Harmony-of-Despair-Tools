// The debug view (bh_colview.h's capture table, bh_debugview.h: hod.key, hod.collision_boxes, hod.cells,
// hod.cell_runs, hod.cell_mask; HITBOX_OVERLAY_DESIGN.md Â§2). Uses test_bh_game_solid.inc's mock map (32 x 16 cells).
// Included by test_bh_game.cpp.
static bhcv::Rec cv_rect(uint32_t shape, float x0, float y0, float x1, float y1, uint32_t flags, bool query) {
  bhcv::Rec r = {};
  r.kind = 1, r.query = query, r.flags = flags, r.shape = shape, r.owner = 1, r.list = 2;
  r.v[0] = x0, r.v[1] = y0, r.v[2] = x1, r.v[3] = y1;
  r.bx0 = x0, r.by0 = y0, r.bx1 = x1, r.by1 = y1;
  return r;
}

static void test_colview_table() {
  bhcv::reset();
  CHECK(!bhcv::armed(1000), "colview: not armed before a read");
  bhcv::ask(1000);
  CHECK(bhcv::armed(1400) && !bhcv::armed(1600), "colview: a read arms the capture for 0.5 s");
  static bhcv::Rec out[bhcv::kRecs];
  CHECK(bhcv::record(5, cv_rect(0x100, 0, 0, 10, 10, 8, false)), "colview: a record is kept");
  CHECK(bhcv::record(5, cv_rect(0x200, 1, 1, 2, 2, 2, true)), "colview: a query is kept");
  CHECK(bhcv::record(5, cv_rect(0x100, 5, 5, 15, 15, 8, false)) && bhcv::take(6, out, bhcv::kRecs) == 2 &&
            out[0].bx0 == 5,
        "colview: one shape twice in a frame keeps its last place");
  CHECK(bhcv::take(5, out, bhcv::kRecs) == 0, "colview: the frame being filled is not read while it is the reader's");
  bhcv::Rec bad = cv_rect(0x300, 0, 0, 1, 1, 0, false);
  bad.bx1 = NAN;
  CHECK(!bhcv::record(5, bad), "colview: a record with a value not finite is refused");
  CHECK(!bhcv::record(5, cv_rect(0x301, 0, 0, 2e7f, 1, 0, false)), "colview: a record beyond 1e7 is refused");
  bhcv::record(6, cv_rect(0x400, 0, 0, 1, 1, 0x10, false));
  CHECK(bhcv::take(6, out, bhcv::kRecs) == 2 && bhcv::take(7, out, bhcv::kRecs) == 1 && out[0].shape == 0x400,
        "colview: a newer frame flips the buffers (the reader gets the last whole frame)");
  CHECK(!bhcv::record(5, cv_rect(0x500, 0, 0, 1, 1, 0, false)), "colview: an older frame's record is refused");
  CHECK(bhcv::take(10, out, bhcv::kRecs) == 0, "colview: a buffer older than 2 frames is stale (nothing)");
  bhcv::record(20, cv_rect(1, 0, 0, 1, 1, 0, false));
  bhcv::record(25, cv_rect(2, 0, 0, 1, 1, 0, false));
  CHECK(bhcv::take(25, out, bhcv::kRecs) == 0, "colview: frames skipped leave nothing complete");
  for (uint32_t i = 0; i < bhcv::kRecs + 5; i++) bhcv::record(30, cv_rect(0x1000 + i, 0, 0, 1, 1, 0, false));
  CHECK(bhcv::take(31, out, bhcv::kRecs) == bhcv::kRecs, "colview: a frame keeps at most 1024 records");
  CHECK(bhcv::take(31, out, 3) == 3, "colview: take stops at its max");
  bhcv::reset();
}

static void test_debugview_plain() {
  CHECK(dv_key_code("F1") == 0x70 && dv_key_code("F12") == 0x7B && dv_key_code("F24") == 0x87 &&
            dv_key_code("F25") == -1 && dv_key_code("F0") == -1 && dv_key_code("A") == 'A' &&
            dv_key_code("7") == '7' && dv_key_code("NUM3") == 0x63 && dv_key_code("PAGEUP") == 0x21 &&
            dv_key_code("PAD_RS") == 0x10080 && dv_key_code("PAD_Y") == 0x18000 && dv_key_code("a") == -1 &&
            dv_key_code("") == -1 && dv_key_code("F1X") == -1,
        "debugview: key names (F1-F24, letters, digits, named keys, pad buttons; upper case only)");
  // a 6 x 2 map: row 0 = 1 1 2 0 5 5, row 1 = 0 9 9 9 0 1
  static const int kMap[2][6] = {{1, 1, 2, 0, 5, 5}, {0, 9, 9, 9, 0, 1}};
  uint8_t cls[256] = {};
  cls[1] = 1, cls[2] = 1, cls[5] = 200, cls[9] = 3;   // (1 and 2 one class; 5 never merged; 0 left out)
  int32_t runs[16][4];
  int n = dv_cell_runs(10, 20, 6, 2, cls, [](int32_t x, int32_t y) { return kMap[y - 20][x - 10]; }, runs, 16);
  CHECK(n == 5 && runs[0][0] == 10 && runs[0][1] == 20 && runs[0][2] == 3 && runs[0][3] == 1 &&
            runs[1][0] == 14 && runs[1][2] == 1 && runs[1][3] == 5 && runs[2][0] == 15 && runs[2][2] == 1 &&
            runs[3][0] == 11 && runs[3][1] == 21 && runs[3][2] == 3 && runs[3][3] == 9 && runs[4][0] == 15 &&
            runs[4][2] == 1,
        "debugview: cell runs merge equal classes, split classes 128-255 per cell, leave class 0 out");
  CHECK(dv_cell_runs(10, 20, 6, 2, cls, [](int32_t x, int32_t y) { return kMap[y - 20][x - 10]; }, runs, 2) == 2,
        "debugview: cell runs stop at their max");
  CHECK(dv_cell_runs(0, 0, 3, 1, cls, [](int32_t, int32_t) { return -1; }, runs, 16) == 0,
        "debugview: a cell read failure is class 0");
}

static const char kDebugViewLua[] = R"(
local function err(f) local ok, e = pcall(f) return ok and "ok" or tostring(e) end
step = 0
hod.on("after_update", function(p)
  if p.index ~= 0 then return end
  step = step + 1
  if step == 1 then
    e_key = err(function() hod.key("NOPE") end)
    e_cells = err(function() hod.cells(0, 0, "x", 1) end)
    e_runs = err(function() hod.cell_runs(0, 0, 16, 16, "short") end)
    k_f8 = hod.key("F8")
    k_pad = hod.key("PAD_LS")
    boxes1 = #hod.collision_boxes()
    codes, ccx, ccy, cw, ch = hod.cells(70, 70, 100, 100)
    off = hod.cells(-100, -100, -50, -50)
    local cls = string.rep("\0", 3) .. "\1" .. string.rep("\0", 252)
    runs = hod.cell_runs(0, 0, 32 * 16 - 1, 16 * 16 - 1, cls)
    mask = hod.cell_mask(80, 80)
  elseif step == 2 then
    local b = hod.collision_boxes()
    nb = #b
    if nb > 0 then
      b1_kind, b1_x1, b1_flags, b1_query, b1_owner, b1_list = b[1].kind, b[1].x1, b[1].flags, b[1].query, b[1].owner, b[1].list
    end
  end
end)
)";

static void test_debugview_lua() {
  players_reset();
  solid_map_reset();
  bhcv::reset();
  g_p[0].local = 1, g_p[1].local = 0;
  std::string d = mod_dir("gdebugview");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(d + "\\main.lua", kDebugViewLua);
  CHECK(run("gdebugview") == 1, "debugview: the mod loads");
  CHECK(g_wants_colview.load(), "debugview: a mod naming collision_boxes wants the capture rows");
  LoadedMod* m = find("gdebugview");
  if (!m || !m->lua) return (void)printf("%s", g_log.c_str());
  lua_State* L = m->lua->L;
  auto num = [&](const char* n) {
    lua_getglobal(L, n);
    double v = lua_isnumber(L, -1) ? lua_tonumber(L, -1) : -999;
    lua_pop(L, 1);
    return v;
  };
  auto boolean = [&](const char* n) {
    lua_getglobal(L, n);
    int v = lua_type(L, -1) == LUA_TBOOLEAN ? lua_toboolean(L, -1) : -1;
    lua_pop(L, 1);
    return v;
  };
  auto isnil = [&](const char* n) {
    lua_getglobal(L, n);
    bool v = lua_isnil(L, -1);
    lua_pop(L, 1);
    return v;
  };
  ev_stage_start();
  frame();
  CHECK(gstr(m, "e_key").find("unknown key 'NOPE'") != std::string::npos &&
            gstr(m, "e_cells").find("must be numbers") != std::string::npos &&
            gstr(m, "e_runs").find("256 bytes") != std::string::npos,
        "debugview: a bad key name, area or class table raises");
  CHECK(boolean("k_f8") == 0 && boolean("k_pad") == 0, "debugview: keys are false while the game window isn't in front");
  CHECK(num("boxes1") == 0 && bhcv::armed(GetTickCount64()), "debugview: the first read is empty and arms the capture");
  std::string codes;
  lua_getglobal(L, "codes");
  if (lua_type(L, -1) == LUA_TSTRING) {
    size_t len = 0;
    const char* c = lua_tolstring(L, -1, &len);
    codes.assign(c, len);
  }
  lua_pop(L, 1);
  CHECK(codes.size() == 9 && num("ccx") == 4 && num("ccy") == 4 && num("cw") == 3 && num("ch") == 3 &&
            (uint8_t)codes[1 * 3 + 1] == 3 && (uint8_t)codes[2 * 3 + 1] == 1 && (uint8_t)codes[3 * 0 + 0] == 0,
        "debugview: hod.cells reads the area's codes row-major (overlay over grid)");
  CHECK(isnil("off"), "debugview: an area off the map is nil");
  lua_getglobal(L, "runs");
  bool runs_ok = lua_istable(L, -1) && lua_rawlen(L, -1) == 8;   // (cells (5, 5) and (5, 7) hold code 3)
  if (runs_ok) {
    lua_rawgeti(L, -1, 1), lua_rawgeti(L, -2, 2), lua_rawgeti(L, -3, 3), lua_rawgeti(L, -4, 4);
    runs_ok = lua_tointeger(L, -4) == 5 && lua_tointeger(L, -3) == 5 && lua_tointeger(L, -2) == 1 &&
              lua_tointeger(L, -1) == 3;
    lua_pop(L, 4);
  }
  lua_pop(L, 1);
  CHECK(runs_ok, "debugview: hod.cell_runs gives the class's runs (cx, cy, n, code)");
  CHECK(isnil("mask"), "debugview: hod.cell_mask is nil with no shape table");
  bhcv::Rec r = cv_rect(0x9000, 3, 4, 30, 40, 0x80000002u, true);
  r.list = 7;
  bhcv::record(g_frame_no.load(), r);
  frame();
  CHECK(num("nb") == 1 && gstr(m, "b1_kind") == "rect" && num("b1_x1") == 30 && num("b1_flags") == (double)0x80000002u &&
            boolean("b1_query") == 1 && gstr(m, "b1_owner") == "player" && num("b1_list") == 7,
        "debugview: hod.collision_boxes gives the last frame's records");
  bhcv::reset();
}

// The Hitbox overlay game mod's script (tools/modloader/builtin/hitbox-overlay) on the mock map and camera: shown at
// start, its boxes, cells, legend quads and text drawn in the first local player's draw list, within its budget.
static void test_overlay_script() {
  players_reset();
  solid_map_reset();
  bhcv::reset();
  g_stage = true;
  g_p[0].local = 1, g_p[1].local = 1;
  g_game.cell = &mock_cell, g_game.camera = &mock_camera;
  std::string d = mod_dir("hboverlay");
  write_text(d + "/behaviour.txt", "api 1\nlua main\ndata overlay\ndata options\n");
  write_text(d + "/main.lua", read_text("../../../../tools/modloader/builtin/hitbox-overlay/hitbox_overlay.lua"));
  write_text(d + "/overlay.json", read_text("../../../../tools/modloader/builtin/hitbox-overlay/overlay.json"));
  write_text(d + "/options.json", "{\"key_all\": \"F8\", \"key_hit\": \"off\", \"start\": \"shown\"}");
  CHECK(run("hboverlay") == 1, "overlay: the mod loads");
  LoadedMod* m = find("hboverlay");
  if (!m || !m->lua) return (void)printf("%s", g_log.c_str());
  CHECK(m->mod.nsprites == 1, "overlay: its art sprite is declared");
  int g = m->mod.nsprites ? m->mod.sprites[0] : -1;
  ev_stage_start();
  frame();
  collect(0);
  CHECK(g_drawn.empty() && !m->mod.off.load(), "overlay: nothing drawn until its art is loaded");
  sprite_set_state(g, true, 127);
  sprite_set_ready(g, true);
  frame();   // (the first read arms the capture)
  bhcv::Rec hurt = cv_rect(0x9100, 200, 100, 240, 160, 0x8, false);
  hurt.owner = 2;
  bhcv::Rec hit = cv_rect(0x9200, 250, 100, 300, 140, 0x2, true);
  bhcv::record(g_frame_no.load(), hurt);
  bhcv::record(g_frame_no.load(), hit);
  bhcv::record(g_frame_no.load(), cv_rect(0x9300, -9e6f, -9e6f, 9e6f, 9e6f, 0x1, false));   // (a stage-wide shape)
  frame();
  collect(0);
  size_t quads = 0, texts = 0;
  bool hurt_fill = false, hit_line = false, solid = false;
  for (auto& dr : g_drawn) {
    if (dr.c.kind == 1) {
      quads += dr.v.size() / 4;
      for (auto& v : dr.v) {
        hurt_fill = hurt_fill || v.color == 0x4830FF60u;
        hit_line = hit_line || v.color == 0xE0FF8000u;
        solid = solid || v.color == 0x683070FFu;
      }
    } else {
      texts++;
    }
  }
  if (!hurt_fill || !hit_line || !solid || !texts) printf("overlay: %zu draws, %zu quads, %zu texts\n%s", g_drawn.size(), quads, texts, g_log.c_str());
  CHECK(hurt_fill && hit_line && solid && texts > 20 && quads <= 500 && !m->mod.off.load(),
        "overlay: hurtbox fill, player attack outline, solid cells and the legend's text, within the quad budget");
  collect(1);
  CHECK(g_drawn.empty(), "overlay: drawn once, by the lowest-numbered local player");
  // the options: high contrast colours, outline only, thick lines
  auto with = [&](const char* opts) {
    write_text(d + "/options.json", opts);
    bool ok = run("hboverlay") == 1;
    m = find("hboverlay");
    if (!ok || !m || !m->lua) return false;
    sprite_set_state(m->mod.sprites[0], true, 127);
    sprite_set_ready(m->mod.sprites[0], true);
    ev_stage_start();
    frame();
    bhcv::reset();   // (a reload may restart the frame count: the table refuses older frames)
    bhcv::record(g_frame_no.load(), hurt);
    bhcv::record(g_frame_no.load(), hit);
    frame();
    collect(0);
    return true;
  };
  bool loaded = with("{\"colors\": \"contrast\", \"fill\": \"outline\", \"line\": \"5\", \"start\": \"shown\"}");
  bool hit_edge = false, hurt_edge = false, box_fill = false;
  for (auto& dr : g_drawn)
    for (auto& v : dr.v) {
      hit_edge = hit_edge || v.color == 0xE0FFFF00u;
      hurt_edge = hurt_edge || v.color == 0xE000FF00u;
      box_fill = box_fill || v.color == 0x4800FF00u || v.color == 0x48FFFF00u;
    }
  CHECK(loaded && hit_edge && hurt_edge && !box_fill, "overlay: the colour set and outline-only options");
  loaded = with("{\"fill\": \"solid\", \"start\": \"shown\"}");
  bool solid_fill = false, edges = false;
  for (auto& dr : g_drawn)
    for (auto& v : dr.v) {
      solid_fill = solid_fill || v.color == 0xA030FF60u;
      edges = edges || ((v.color == 0xE030FF60u || v.color == 0xE0FF8000u) && v.x >= 190);   // (the legend swatches: left)
    }
  if (!loaded || !solid_fill || edges) {
    printf("solid: loaded %d fill %d edges %d %s", loaded, solid_fill, edges, g_log.c_str());
    printf(" draws %zu", g_drawn.size());
    std::vector<std::pair<uint32_t,int>> seen_c;
    for (auto& dr : g_drawn) for (auto& v : dr.v) { bool f = false; for (auto& kv : seen_c) if (kv.first == v.color) { kv.second++; f = true; } if (!f) seen_c.push_back({v.color, 1}); }
    for (auto& kv : seen_c) printf(" %08X x%d", kv.first, kv.second);
    puts("");
  }
  CHECK(loaded && solid_fill && !edges, "overlay: the strong-fill option draws no outline");
  loaded = with("{\"start\": \"hidden_pad\"}");
  CHECK(loaded && g_drawn.empty(), "overlay: hidden at the start when the option says so");
  bhcv::reset();
  g_p[1].local = 0;
}
