// Solid cells (bh_solid.h: hod.solid_box, hod.solid_clear, hod.cell): a mock stage map of 32 x 16 cells with the
// grid's low bytes and the overlay byte layer (features.h behaviour_game_cell's rules). Included by test_bh_game.cpp.
static const int kSW = 32, kSH = 16;
static uint8_t g_grid[kSH][kSW], g_ovl[kSH][kSW], g_room[kSH][kSW];   // (g_room: the grid words' high bytes)
static uint32_t g_ovl_at = 0x40000000;   // (the overlay's guest address; 0: none)
static bool g_map = true;
static int mock_cell(uint8_t* base, int op, int32_t cx, int32_t cy, uint32_t* stamp) {
  if (base != g_fake_base || !g_map) return -1;
  uint8_t code = (uint8_t)(op >> 8);   // (the fill's byte in op's bits 8-15, bh_solid.h solid_op; 0 = 0x03)
  if (!code) code = 3;
  op &= 0xFF;
  bool on = cx >= 0 && cy >= 0 && cx < kSW && cy < kSH;
  uint32_t main = on ? g_grid[cy][cx] : 3, ov = on && g_ovl_at ? g_ovl[cy][cx] : 0;
  if (op == SOLID_READ) return ov ? (int)ov : (int)main;
  if (op == SOLID_ROOM) return on ? (int)g_room[cy][cx] : 0;
  if (!g_ovl_at) return -1;
  if (op == SOLID_FILL) {
    if (!on || main || ov) return 0;
    g_ovl[cy][cx] = code;
    *stamp = g_ovl_at;
    return 1;
  }
  if (!on || *stamp != g_ovl_at || ov != code) return 0;
  if (op == SOLID_CLEAR) g_ovl[cy][cx] = 0;
  return 1;
}
static int ovl_count() {
  int n = 0;
  for (auto& r : g_ovl)
    for (uint8_t v : r) n += v == 3;
  return n;
}
static void solid_map_reset() {
  memset(g_grid, 0, sizeof g_grid), memset(g_ovl, 0, sizeof g_ovl);
  g_grid[5][5] = 3;   // (stage terrain)
  g_grid[6][5] = 1;   // (a ledge)
  g_ovl[7][5] = 3;    // (a native object's overlay cell)
  g_ovl_at = 0x40000000, g_map = true;
  for (int y = 0; y < kSH; y++)   // (rooms: x 0-15 room 1, x 16-31 room 2; the bottom row no room)
    for (int x = 0; x < kSW; x++) g_room[y][x] = y == kSH - 1 ? 0 : x < 16 ? 1 : 2;
}

static const char kSolidLua[] = R"(
local function err(f) local ok, e = pcall(f) return ok and "ok" or tostring(e) end
step = 0
hod.on("after_update", function(p)
  if p.index == 1 then P1 = p return end
  step = step + 1
  if step == 1 then
    e_owner = err(function() hod.solid_box(5, 0, 0, 16, 16, 10) end)
    e_box = err(function() hod.solid_box(p, 16, 0, 16, 16, 10) end)
    e_big = err(function() hod.solid_box(p, 0, 0, 2000, 2000, 10) end)
    e_t0 = err(function() hod.solid_box(p, 0, 0, 16, 16, 0) end)
    e_tbig = err(function() hod.solid_box(p, 0, 0, 16, 16, 3601) end)
    e_tfrac = err(function() hod.solid_box(p, 0, 0, 16, 16, 1.5) end)
    e_xnan = err(function() hod.solid_box(p, 0/0, 0, 16, 16, 1) end)
    e_cell = err(function() hod.cell("a", 1) end)
    n1 = hod.solid_box(p, 32, 48, 48, 64, 20)          -- cell (2, 3)
    n_floor = hod.solid_box(p, 80, 80, 96, 112, 20)    -- cells (5, 5) stage solid, (5, 6) a ledge
    n_native = hod.solid_box(p, 80, 112, 96, 128, 20)  -- cell (5, 7): a native overlay cell
    n_off = hod.solid_box(p, -16, 0, 0, 16, 20)        -- off the grid
    n_multi = hod.solid_box(nil, 64.5, 0, 95, 15.5, 20)  -- cells (4, 0) and (5, 0)
    c1, s1 = hod.cell(40, 50)
    c2, s2 = hod.cell(81, 81)
    c3, s3 = hod.cell(-5, 3)
    c4, s4 = hod.cell(600, 300)
    n_other = hod.solid_box(nil, 32, 48, 48, 64, 5)    -- held by p: not the mod's own
    n_ref = hod.solid_box(p, 32, 48, 48, 64, 3)       -- p's: refreshed to 3 frames
  elseif step == 2 then
    n_p1 = hod.solid_box(P1, 0, 32, 16, 48, 3600)       -- cell (0, 2), owned by the copy's handle
    cl_box = hod.solid_clear(nil, 64, 0, 80, 16)       -- (4, 0)
    cl_none = hod.solid_clear(p, 64, 0, 96, 16)        -- p holds nothing there
  elseif step == 6 then
    n_cap1 = hod.solid_box(nil, 0, 128, 256, 192, 3600)   -- 64 cells; the mod holds (5, 0) still: 63
    n_cap2 = hod.solid_box(nil, 256, 128, 272, 144, 3600)
    cl_all = hod.solid_clear(nil)
    n_after = hod.solid_box(nil, 256, 128, 272, 144, 3600)
  elseif step == 7 then
    n_refill = hod.solid_box(nil, 256, 128, 272, 144, 3600)
  end
end)
)";

static void test_solid_lua() {
  players_reset();
  solid_map_reset();
  g_p[0].local = 1, g_p[1].local = 0;
  std::string d = mod_dir("gsolid");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(d + "\\main.lua", kSolidLua);
  CHECK(run("gsolid") == 1, "solid: the mod loads");
  LoadedMod* m = find("gsolid");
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
  ev_stage_enter(); ev_stage_start();
  frame();   // (step 1; frame mark 1)
  CHECK(gstr(m, "e_owner").find("owner must be a player, enemy, actor or shot") != std::string::npos &&
            gstr(m, "e_box").find("x1 > x0") != std::string::npos &&
            gstr(m, "e_big").find("more than " BH_SOLID_BOX_MAX " cells") != std::string::npos &&
            gstr(m, "e_t0").find("ticks must be") != std::string::npos &&
            gstr(m, "e_tbig").find("ticks must be") != std::string::npos &&
            gstr(m, "e_tfrac").find("ticks must be") != std::string::npos &&
            gstr(m, "e_xnan").find("must be numbers") != std::string::npos &&
            gstr(m, "e_cell").find("must be numbers") != std::string::npos,
        "solid: a bad owner, box, ticks or point raises");
  CHECK(num("n1") == 1 && g_ovl[3][2] == 3, "solid: an empty cell is filled in the overlay");
  CHECK(num("n_floor") == 0 && g_grid[5][5] == 3 && g_ovl[5][5] == 0 && g_ovl[6][5] == 0,
        "solid: stage terrain and ledges are never touched");
  CHECK(num("n_native") == 0 && g_ovl[7][5] == 3, "solid: a native overlay cell is not taken");
  CHECK(num("n_off") == 0, "solid: off the grid: none");
  CHECK(num("n_multi") == 2 && g_ovl[0][4] == 3 && g_ovl[0][5] == 3 && g_ovl[0][6] == 0 && g_ovl[1][4] == 0,
        "solid: the box's cells (an exclusive right and bottom edge)");
  CHECK(num("c1") == 3 && boolean("s1") == 1 && num("c2") == 3 && boolean("s2") == 0 && num("c3") == 3 &&
            num("c4") == 3,
        "solid: hod.cell reads the code and whether a script cell is there");
  CHECK(num("n_other") == 0 && num("n_ref") == 1, "solid: another owner's cell is refused; the owner's refreshes");
  frame();   // (step 2; frame mark 2)
  CHECK(num("n_p1") == 1 && g_ovl[2][0] == 3, "solid: a remote copy's handle can own cells");
  CHECK(num("cl_box") == 1 && num("cl_none") == 0 && g_ovl[0][4] == 0 && g_ovl[0][5] == 3, "solid: solid_clear in a box");
  // the owner's handle goes: its cells go at the next frame mark
  uint64_t h1 = obj_forget(g_p[1].guest);
  handle_release(g_handles, h1, now_ms());
  g_ovl[0][5] = 0;   // (a native object clears the mod's cell (5, 0) under it)
  frame();   // (step 3; frame mark 3: p's cell (2, 3) refreshed to 3 at mark 1 goes at mark 4)
  CHECK(g_ovl[2][0] == 0, "solid: a stale owner's cells go at the frame mark");
  CHECK(g_ovl[3][2] == 3, "solid: still held before its time");
  frame();   // (step 4; mark 4)
  CHECK(g_ovl[3][2] == 0 && g_solid_n.load() == 1, "solid: its time used, the cell is empty again");
  g_ovl[0][5] = 3;   // (3 there again, then the map is reloaded: the mod's old entry for (5, 0) must not write it)
  g_ovl_at = 0x40001000;   // (a reloaded map: the stamp differs, nothing is written)
  frame();   // (step 5)
  frame();   // (step 6: the cap)
#ifdef HOD_FORK_HOST
  CHECK(num("n_cap1") == 64 && num("n_cap2") == 1, "solid: past 64 cells of a mod (OpenHoD)");
  CHECK(num("cl_all") == 66 && num("n_after") == 1, "solid: solid_clear(nil) clears the mod's own (OpenHoD)");
#else
  CHECK(num("n_cap1") == 63 && num("n_cap2") == 0, "solid: 64 cells per mod");
  CHECK(num("cl_all") == 64 && num("n_after") == 1, "solid: solid_clear(nil) clears the mod's own; room again");
#endif
  CHECK(g_ovl[0][5] == 3, "solid: a cell of another map is never written");
  frame();   // (step 7)
  CHECK(num("n_refill") == 1 && g_solid_n.load() == 1, "solid: the owner's own cell refreshes");
  m->mod.off.store(true);
  frame();
  CHECK(g_solid_n.load() == 0 && g_ovl[8][16] == 0, "solid: its mod off: its cells go");
  m->mod.off.store(false);
  ev_stage_end();
  CHECK(has("gsolid: solid cells this stage:") && has(
#ifdef HOD_FORK_HOST
            "0 refused (no memory)"
#else
            "refused (the cap"
#endif
            ), "solid: the stage's line");
  if (g_fail) printf("%s", g_log.c_str());
  // stage end and unload clear
  {
    GameScope s(&g_ctx_tag, g_fake_base);
    int32_t r[4] = {10, 10, 11, 10};
    g_ovl_at = 0x40000000;
    memset(g_ovl, 0, sizeof g_ovl);
    CHECK(solid_fill(&m->mod, 0, r, 100) == 2 && ovl_count() == 2, "solid: filled again");
    ev_stage_enter(); ev_stage_start();   // (a stage_end needs a stage_start before it)
    ev_stage_end();
    CHECK(ovl_count() == 0 && g_solid_n.load() == 0, "solid: stage end empties every cell");
    CHECK(solid_fill(&m->mod, 0, r, 100) == 2, "solid: filled once more");
    solid_clear(&m->mod);
    CHECK(ovl_count() == 0 && g_solid_n.load() == 0, "solid: the mod's unload clear");
    g_ovl_at = 0;
    CHECK(solid_fill(&m->mod, 0, r, 100) == 0 && solid_code(160, 160) == 0, "solid: no overlay: nothing filled");
    g_map = false;
    CHECK(solid_code(160, 160) == -1, "solid: no stage: no code");
    g_map = true, g_ovl_at = 0x40000000;
  }
}

static void test_solid_wasm() {
  players_reset();
  solid_map_reset();
  g_p[0].local = 1, g_p[1].local = 0;
  std::string d = mod_dir("gsolidw");
  write_text(d + "\\behaviour.txt", "api 1\nwasm main\n");
  std::string wasm = read_text("out/solid.wasm");
  CHECK(wasm.size() > 8, "solid wasm: the module was built");
  write_text(d + "\\main.wasm", wasm);
  CHECK(run("gsolidw") == 1, "solid wasm: the mod loads");
  LoadedMod* m = find("gsolidw");
  if (!m || m->mod.off.load() || !m->nwasm) return (void)printf("%s", g_log.c_str());
  ev_stage_enter(); ev_stage_start();
  frame();
  CHECK(has("solid: 1 259 1 1 0"), "solid wasm: box, cell (0x103), clear all, the player's box, a stale owner");
  CHECK(g_ovl[3][2] == 0 && g_ovl[4][2] == 3, "solid wasm: the overlay");
  frame();
  CHECK(m->mod.off.load(), "solid wasm: ticks 0 traps");
  ev_stage_end();
  CHECK(ovl_count() == 1 && g_ovl[7][5] == 3, "solid wasm: only the native cell is left");
}

// The proof (tools/hodproxy/behaviour/proof/proof-solid-cells): a press of Y forms a block in front of player 0
// (x 100, facing right: column 7, centre x 120, y 192); the mock's floor probe answers g_floor_at everywhere.
static void test_solid_proof() {
  players_reset();
  solid_map_reset();
  g_ovl[7][5] = 0;   // (no native cell here: ovl_count counts the proof's alone)
  g_p[0].local = 1, g_p[1].local = 0;
  std::string src = "../../../../tools/hodproxy/behaviour/proof/proof-solid-cells/", d = mod_dir("proof-solid-cells");
  for (const char* f : {"behaviour.txt", "main.lua"}) {
    std::string t = read_text(src + f);
    CHECK(!t.empty(), "solid proof: file read");
    write_text(d + "\\" + f, t);
  }
  CHECK(run("proof-solid-cells") == 1, "solid proof: loads");
  LoadedMod* m = find("proof-solid-cells");
  if (!m || !m->lua) return (void)printf("%s", g_log.c_str());
  int saved_floor = g_floor_at;
  g_floor_at = 0;   // (no floor: it falls)
  ev_stage_enter(); ev_stage_start();
  g_p[0].held = 0x40;
  frame();   // (formed)
  frame();   // (still held: no second block)
  g_p[0].held = 0;
  for (int i = 0; i < 20; i++) frame();
  CHECK(ovl_count() == 0 && !has("solid-cells: landed"), "solid proof: forming and falling: not solid");
  g_floor_at = -1;
  frame();
  CHECK(has("solid-cells: landed") && ovl_count() == 1 && g_ovl[12][7] == 3,
        "solid proof: landed, snapped to its cell (y 200): exactly that cell is solid");
  for (int i = 0; i < 150 + 14 + 2; i++) frame();
  CHECK(has("solid-cells: crumbled") && ovl_count() == 0 && g_solid_n.load() == 0, "solid proof: crumbled: empty again");
  ev_stage_end();
  g_floor_at = saved_floor;
  if (g_fail) printf("%s", g_log.c_str());
}
