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

static void test_aiview_table() {
  bhav::reset();
  CHECK(!bhav::armed(1000), "aiview: not armed before a read");
  bhav::ask(1000);
  CHECK(bhav::armed(1400) && !bhav::armed(1600), "aiview: a read arms the capture for 0.5 s");
  static bhav::Rec out[bhav::kRecs];
  bhav::Rec a = {};
  a.obj = 0x100, a.x = 1, a.y = 2;
  CHECK(bhav::add(a, "A LONG LABEL NAME", 1, 0, 0, 10, 10) && !strcmp(a.s[0].label, "A LONG LABE") &&
            bhav::add(a, "P", 2, 5, 6) && a.s[1].v[2] == 5 && a.s[1].v[3] == 6,
        "aiview: shapes are added (labels cut to 11, a point's second corner is itself)");
  CHECK(!bhav::add(a, "N", 1, NAN, 0, 1, 1) && !bhav::add(a, "B", 4, 0, 0) && !bhav::add(a, "F", 3, 0, 0, 2e7f, 0) &&
            a.n == 2,
        "aiview: a shape not finite, past 1e7 or of no kind is left out");
  bhav::Rec full = a;
  for (int i = 0; i < 20; i++) bhav::add(full, "X", 2, 1, 1);
  CHECK(full.n == bhav::kShapes, "aiview: at most 16 shapes");
  CHECK(bhav::record(5, a), "aiview: a record is kept");
  bhav::Rec a2 = a;
  a2.x = 9;
  CHECK(bhav::record(5, a2) && bhav::take(6, out, bhav::kRecs) == 1 && out[0].x == 9,
        "aiview: one enemy twice in a frame keeps its last record");
  bhav::Rec bad = a;
  bad.obj = 0x200, bad.has_room = 1, bad.room[2] = INFINITY;
  CHECK(!bhav::record(5, bad), "aiview: a record with a room not finite is refused");
  bad = a, bad.obj = 0;
  CHECK(!bhav::record(5, bad), "aiview: a record with no object is refused");
  bhav::Rec b = a;
  b.obj = 0x300;
  bhav::record(6, b);
  CHECK(bhav::take(6, out, bhav::kRecs) == 1 && out[0].obj == 0x100 && bhav::take(7, out, bhav::kRecs) == 1 &&
            out[0].obj == 0x300,
        "aiview: a newer frame flips the buffers");
  CHECK(bhav::take(10, out, bhav::kRecs) == 0, "aiview: a buffer older than 2 frames is stale");
  for (uint32_t i = 0; i < bhav::kRecs + 5; i++) {
    b.obj = 0x1000 + i;
    bhav::record(30, b);
  }
  CHECK(bhav::take(31, out, bhav::kRecs) == bhav::kRecs, "aiview: a frame keeps at most 64 records");
  bhav::reset();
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
#ifdef HOD_FORK_HOST
  CHECK(bhcv::count(31) == bhcv::kRecs + 5, "colview: a frame keeps every record (OpenHoD)");
#endif
  CHECK(bhcv::take(31, out, bhcv::kRecs) == bhcv::kRecs, "colview: at most 1024 of them are asked for (the older proxy keeps no more)");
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
  // rooms (AI_VIEW_OVERLAY_DESIGN.md): a 6 x 3 room map, row 0 = 1 1 2 2 0 3, row 1 = 1 1 2 2 0 3, row 2 = 4 4 4 4 4 3
  static const int kRm[3][6] = {{1, 1, 2, 2, 0, 3}, {1, 1, 2, 2, 0, 3}, {4, 4, 4, 4, 4, 3}};
  auto rd = [](int32_t x, int32_t y) { return kRm[y][x]; };
  n = dv_room_runs(0, 0, 6, 3, rd, runs, 16);
  CHECK(n == 8 && runs[0][2] == 2 && runs[0][3] == 1 && runs[1][0] == 2 && runs[1][2] == 2 && runs[1][3] == 2 &&
            runs[2][0] == 5 && runs[2][3] == 3 && runs[6][0] == 0 && runs[6][1] == 2 && runs[6][2] == 5 &&
            runs[6][3] == 4 && runs[7][0] == 5 && runs[7][3] == 3,
        "debugview: room runs merge equal rooms along a row, leave room 0 out");
  CHECK(dv_room_runs(0, 0, 6, 3, rd, runs, 3) == 3, "debugview: room runs stop at their max");
  CHECK(dv_room_runs(0, 0, 2, 1, [](int32_t, int32_t) { return -1; }, runs, 16) == 0,
        "debugview: a room read failure is no room");
  double rr[4] = {};
  CHECK(dv_room_at(3, 1, 6, 3, rd, rr) == 2 && rr[0] == 32 && rr[1] == 0 && rr[2] == 64 && rr[3] == 32,
        "debugview: room_at gives the room and its extent along the cell's row and column");
  CHECK(dv_room_at(4, 0, 6, 3, rd, rr) == 0 && dv_room_at(6, 0, 6, 3, rd, rr) == 0 && dv_room_at(-1, 0, 6, 3, rd, rr) == 0,
        "debugview: room_at answers 0 for no room or off the map");
  CHECK(dv_room_at(5, 2, 6, 3, rd, rr) == 3 && rr[0] == 80 && rr[1] == 0 && rr[2] == 96 && rr[3] == 48,
        "debugview: room_at at the map's edge");
}

// Debug feeds (bh_feed.h): the line format, the 4096 cap, the file cache (read again only when changed)
static std::string feed_dir() {
  wchar_t p[MAX_PATH];
  DWORD n = GetModuleFileNameW(nullptr, p, MAX_PATH);
  while (n && p[n - 1] != L'\\') n--;
  p[n] = 0;
  char a[MAX_PATH * 2];
  WideCharToMultiByte(CP_UTF8, 0, p, -1, a, sizeof a, nullptr, nullptr);
  std::string d = std::string(a) + "hodmods";
  CreateDirectoryA(d.c_str(), nullptr);
  d += "\\debug";
  CreateDirectoryA(d.c_str(), nullptr);
  return d;
}
static void test_feed() {
  static bhfeed::Shape sh[bhfeed::kLines + 8];
  const char t[] = "# a comment\r\nrect 1 2 3 4 FF0000 ROOM 3\r\n  point 10.5 -20 - spot\nline 0 0 5 5 00ff00\n"
                   "rect 1 2 3 FF0000 short\npoint 1 2 GGGGGG bad\nline 1 2 3 4 12345 five\ncircle 1 2 3 x\n"
                   "point 1e9 0 FFFFFF far\npoint 7 8 0000FF a\tvery long labels that go on and on\n";
  int n = bhfeed::parse(t, sizeof t - 1, sh, bhfeed::kLines);
  CHECK(n == 4 && sh[0].kind == 1 && sh[0].v[2] == 3 && sh[0].rgb == 0xFF0000 && !strcmp(sh[0].label, "ROOM 3") &&
            sh[1].kind == 2 && sh[1].v[0] == 10.5f && sh[1].v[2] == 10.5f && sh[1].v[3] == -20 &&
            sh[1].rgb == bhfeed::kNoColor && !strcmp(sh[1].label, "spot") && sh[2].kind == 3 && sh[2].rgb == 0x00FF00 &&
            !sh[2].label[0] && sh[3].rgb == 0x0000FF && strlen(sh[3].label) == 23 && sh[3].label[1] == '?',
        "feed: rect / point / line lines parse (comments, CRLF, - colour, labels cut to 23, a tab shown as ?); bad lines skipped");
  std::string many;
  for (int i = 0; i < bhfeed::kLines + 50; i++) many += "point 1 2 - x\n";
  CHECK(bhfeed::parse(many.data(), many.size(), sh, bhfeed::kLines + 8) == bhfeed::kLines, "feed: at most 4096 lines read");
  CHECK(bhfeed::name_ok("gamesense", 9) && bhfeed::name_ok("a-b_C9", 6) && !bhfeed::name_ok("a b", 3) &&
            !bhfeed::name_ok("..", 2) && !bhfeed::name_ok("", 0) && !bhfeed::name_ok("x\y", 3) &&
            !bhfeed::name_ok("012345678901234567890123456789012", 33),
        "feed: names are 1-32 of A-Z a-z 0-9 _ -");
  bhfeed::reset();
  const std::string f = feed_dir() + "\\t_unit.txt";
  DeleteFileA(f.c_str());
  uint32_t st = 0;
  bool cp = false;
  CHECK(bhfeed::get("t_unit", 6, 1000, 0, sh, &st, &cp) == -1 && !cp, "feed: no file: no feed");
  write_text(f, "point 5 6 - A\nrect 0 0 16 16 FFFFFF B\n");
  CHECK(bhfeed::get("t_unit", 6, 1500, 0, sh, &st, &cp) == -1, "feed: the file is looked at again only after a second");
  int a = bhfeed::get("t_unit", 6, 2000, 0, sh, &st, &cp);
  const uint32_t st1 = st;
  CHECK(a == 2 && cp && st1 && !strcmp(sh[1].label, "B"), "feed: a new file is read");
  CHECK(bhfeed::get("t_unit", 6, 2100, st1, sh, &st, &cp) == 2 && !cp && st == st1,
        "feed: the caller's stamp: nothing copied while unchanged");
  CHECK(bhfeed::get("t_unit", 6, 3100, st1, sh, &st, &cp) == 2 && !cp && st == st1, "feed: an unchanged file is not read again");
  write_text(f, "point 5 6 - A\nrect 0 0 16 16 FFFFFF B\nline 0 0 1 1 - C\n");   // (a different size)
  CHECK(bhfeed::get("t_unit", 6, 4200, st1, sh, &st, &cp) == 3 && cp && st != st1, "feed: a changed file is read again");
  DeleteFileA(f.c_str());
  CHECK(bhfeed::get("t_unit", 6, 5300, st, sh, &st, &cp) == -1, "feed: a removed file: no feed");
  for (int i = 0; i < bhfeed::kSlots + 2; i++) {   // (more feeds than slots: the least recently asked goes)
    char nm[8];
    snprintf(nm, sizeof nm, "s%d", i);
    bhfeed::get(nm, strlen(nm), 6000 + i, 0, sh, &st, &cp);
  }
  CHECK(bhfeed::get("s5", 2, 7000, 0, sh, &st, &cp) == -1, "feed: more feeds than slots still answer");
  bhfeed::reset();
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
    r1 = table.pack(hod.ray_cell(8, 88, 200, 88))
    r2 = table.pack(hod.ray_cell(88, 200, 88, 8))
    r3 = table.pack(hod.ray_cell(88, 104, 88, 200))
    r4 = table.pack(hod.ray_cell(88, 104, 88, 200, string.rep("\0", 1) .. "\1" .. string.rep("\0", 254)))
    r5 = hod.ray_cell(8, 8, 60, 8)
    r6 = table.pack(hod.ray_cell(8, 8, -40, 8))
    e_ray = err(function() hod.ray_cell(0, 0, 16, 16, "short") end)
    local rr = hod.rooms(0, 0, 32 * 16 - 1, 16 * 16 - 1)
    rooms_n = rr and #rr
    rooms_s = rr and table.concat(rr, " ", 1, 8)
    ra = table.pack(hod.room_at(300, 40))
    ra_none = hod.room_at(40, 16 * 16 - 8)
    e_room = err(function() hod.room_at("x", 0) end)
    av1 = #hod.ai_view()
    local fs, fst = hod.debug_feed("t_lua")
    df_n, df_stamp = fs and #fs, fst
    if fs and fs[1] then df_kind, df_x1, df_color, df_label, df_c2 = fs[1].kind, fs[1].x1, fs[1].color, fs[1].label, fs[2].color end
    df_none = hod.debug_feed("t_none_here")
    e_df = err(function() hod.debug_feed("bad name") end)
    e_df2 = err(function() hod.debug_feed("t_lua", "x") end)
  elseif step == 2 then
    df_same, df_stamp2 = hod.debug_feed("t_lua", df_stamp)
    local v = hod.ai_view()
    nav = #v
    if nav > 0 then
      local a = v[1]
      av_who, av_x, av_handle, av_room_x1, av_stock = a.who, a.x, a.handle, a.room and a.room.x1, a.stock ~= nil
      av_ns = #a.shapes
      if av_ns > 0 then
        local s = a.shapes[1]
        av_label, av_kind, av_x0, av_y1 = s.label, s.kind, s.x0, s.y1
        av_kind2, av_x1b = a.shapes[2].kind, a.shapes[2].x1
      end
      av_src = a.src
      local g = v[2]
      if g then av2_src, av2_room, av2_who, av2_l3 = g.src, g.room ~= nil, g.who, g.shapes[3] and g.shapes[3].label end
    end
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
  bhfeed::reset();
  const std::string feed = feed_dir() + "\\t_lua.txt";
  write_text(feed, "line 0 0 32 48 40FF40 JUMP\npoint 3 4 - SPOT\n");
  DeleteFileA((feed_dir() + "\\t_none_here.txt").c_str());
  ev_stage_enter(); ev_stage_start();
  frame();
  CHECK(num("df_n") == 2 && num("df_stamp") > 0 && gstr(m, "df_kind") == "line" && num("df_x1") == 32 &&
            num("df_color") == 0x40FF40 && gstr(m, "df_label") == "JUMP" && isnil("df_c2") && isnil("df_none") &&
            gstr(m, "e_df").find("1-32 of") != std::string::npos && gstr(m, "e_df2").find("stamp must be") != std::string::npos,
        "debug_feed: hod.debug_feed gives the file's shapes and its stamp; no file is nil; a bad name or stamp raises");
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
  {   // (v0.56 hod.ray_cell on the mock map: (5, 5) terrain 3, (5, 6) a ledge, (5, 7) an overlay 3; off the map 3)
    auto r = [&](const char* t) {
      luaL_dostring(L, (std::string("_rs = (function() local r = ") + t +
                        " local o = {} for i = 1, r.n do o[i] = tostring(r[i]) end return table.concat(o, ' ') end)()")
                           .c_str());
      return gstr(m, "_rs");
    };
    CHECK(r("r1") == "5 5 3 80.0 88.0", "ray_cell: rightwards along row 5, the terrain cell (5, 5), entering at x 80");
    CHECK(r("r2") == "5 7 3 88.0 128.0", "ray_cell: upwards, the overlay cell (5, 7) first, entering at its bottom (y 128)");
    CHECK(r("r3") == "5 7 3 88.0 112.0", "ray_cell: the ledge (5, 6) lets the ray on by default");
    CHECK(r("r4") == "5 6 1 88.0 104.0", "ray_cell: a class table stopping code 1 stops at the start's ledge cell");
    CHECK(boolean("r5") == 0, "ray_cell: nothing in reach -> false");
    CHECK(r("r6") == "-1 0 3 0.0 8.0", "ray_cell: off the map reads 3 and stops (cell -1, x 0)");
    CHECK(gstr(m, "e_ray").find("256 bytes") != std::string::npos, "ray_cell: a bad class table raises");
  }
  {   // (v0.62 hod.rooms / hod.room_at on the mock rooms: x 0-15 room 1, 16-31 room 2, the bottom row none)
    CHECK(num("rooms_n") == 15 * 2 * 4 && gstr(m, "rooms_s") == "0 0 16 1 16 0 16 2",
          "rooms: hod.rooms gives each row's runs of one room (cx, cy, n, room), room 0 left out");
    luaL_dostring(L, "_rs = table.concat({ra[1], ra[2], ra[3], ra[4], ra[5]}, ' ')");
    CHECK(gstr(m, "_rs") == "2 256.0 0.0 512.0 240.0", "rooms: hod.room_at gives the room and its extent");
    CHECK(isnil("ra_none") && gstr(m, "e_room").find("must be numbers") != std::string::npos,
          "rooms: no room is nil; a bad point raises");
  }
  CHECK(num("av1") == 0 && bhav::armed(GetTickCount64()), "ai_view: the first read is empty and arms the capture");
  {
    bhav::Rec a = {};
    a.obj = 0x40100000, a.handle = 77, a.x = 300, a.y = 100;
    strcpy(a.who, "Menace");
    a.has_room = 1, a.room[0] = 256, a.room[1] = 0, a.room[2] = 512, a.room[3] = 240;
    a.has_stock = 1, a.stock[0] = 560, a.stock[1] = 656, a.stock[2] = 3152, a.stock[3] = 1984;
    bhav::add(a, "LEDGE PT", 2, 280, 200);
    bhav::add(a, "CLAMP", 1, 260, 0, 500, 240);
    bhav::record(g_frame_no.load(), a);
    bhav::Rec g = {};   // (an AI engine record: senses, no room)
    g.obj = 0x40200000, g.src = 1, g.x = 100, g.y = 200;
    strcpy(g.who, "zombie");
    bhav::add(g, "TARGET", 2, 150, 210);
    bhav::add(g, "SIGHT", 3, 100, 200, 150, 210);
    bhav::add(g, "NO WALL", 2, 112, 186);
    bhav::record(g_frame_no.load(), g);
  }
  bhcv::Rec r = cv_rect(0x9000, 3, 4, 30, 40, 0x80000002u, true);
  r.list = 7;
  bhcv::record(g_frame_no.load(), r);
  frame();
  CHECK(num("nb") == 1 && gstr(m, "b1_kind") == "rect" && num("b1_x1") == 30 && num("b1_flags") == (double)0x80000002u &&
            boolean("b1_query") == 1 && gstr(m, "b1_owner") == "player" && num("b1_list") == 7,
        "debugview: hod.collision_boxes gives the last frame's records");
  CHECK(boolean("df_same") == 0 && num("df_stamp2") == num("df_stamp"),
        "debug_feed: given the same stamp, false and the stamp (nothing built)");
  DeleteFileA(feed.c_str());
  bhfeed::reset();
  CHECK(num("nav") == 2 && gstr(m, "av_src") == "room" && gstr(m, "av2_src") == "engine" && boolean("av2_room") == 0 &&
            gstr(m, "av2_who") == "zombie" && gstr(m, "av2_l3") == "NO WALL",
        "ai_view: an AI engine record says src engine and has no room; a room code record says src room");
  CHECK(gstr(m, "av_who") == "Menace" && num("av_x") == 300 && num("av_handle") == 77 &&
            num("av_room_x1") == 512 && boolean("av_stock") == 1 && num("av_ns") == 2 && gstr(m, "av_label") == "LEDGE PT" &&
            gstr(m, "av_kind") == "point" && num("av_x0") == 280 && num("av_y1") == 200 && gstr(m, "av_kind2") == "rect" &&
            num("av_x1b") == 500,
        "ai_view: hod.ai_view gives the last frame's records with their rooms and labelled shapes");
  bhcv::reset();
  bhav::reset();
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
  bhfeed::reset();   // (Game-sense's feed: a room rect, a spot and a move, in its own colours)
  const std::string gsfeed = feed_dir() + "\\gamesense.txt";
  write_text(gsfeed, "rect 200 64 380 200 123456 ROOM 9\npoint 420 200 654321\nline 420 196 460 150 ABCDEF\n");
  std::string d = mod_dir("hboverlay");
  write_text(d + "/behaviour.txt", "api 1\nlua main\ndata overlay\ndata options\n");
  write_text(d + "/main.lua", read_text("../../../../tools/modloader/builtin/hitbox-overlay/hitbox_overlay.lua"));
  write_text(d + "/overlay.json", read_text("../../../../tools/modloader/builtin/hitbox-overlay/overlay.json"));
  write_text(d + "/options.json", "{\"key_all\": \"F8\", \"key_hit\": \"off\", \"start\": \"shown\"}");
  CHECK(run("hboverlay") == 1, "overlay: the mod loads");
  LoadedMod* m = find("hboverlay");
  if (!m || !m->lua) return (void)printf("%s", g_log.c_str());
  CHECK(m->mod.nsprites == 2, "overlay: its two art sprites are declared (quads and 5x7 font; bold outlined font)");
  int g = m->mod.nsprites ? m->mod.sprites[0] : -1;
  ev_stage_enter(); ev_stage_start();
  frame();
  collect(0);
  CHECK(g_drawn.empty() && !m->mod.off.load(), "overlay: nothing drawn until its art is loaded");
  sprite_set_state(g, true, 223);
  sprite_set_ready(g, true);
  frame();
  collect(0);
  CHECK(g_drawn.empty() && !m->mod.off.load(), "overlay: nothing drawn until its bold font sprite is loaded too");
  if (m->mod.nsprites > 1) sprite_set_state(m->mod.sprites[1], true, 127), sprite_set_ready(m->mod.sprites[1], true);
  frame();   // (the first read arms the capture)
  bhcv::Rec hurt = cv_rect(0x9100, 200, 100, 240, 160, 0x8, false);
  hurt.owner = 2;
  bhcv::Rec hit = cv_rect(0x9200, 250, 100, 300, 140, 0x2, true);
  bhcv::record(g_frame_no.load(), hurt);
  bhcv::record(g_frame_no.load(), hit);
  bhcv::record(g_frame_no.load(), cv_rect(0x9300, -9e6f, -9e6f, 9e6f, 9e6f, 0x1, false));   // (a stage-wide shape)
  {   // (a boss copy's record: its area x 300-600 and a labelled point)
    bhav::Rec a = {};
    a.obj = 0x40200000, a.x = 400, a.y = 200;
    strcpy(a.who, "Brauner");
    a.has_room = 1, a.room[0] = 300, a.room[1] = 80, a.room[2] = 600, a.room[3] = 380;
    a.has_stock = 1, a.stock[0] = 3152, a.stock[1] = 448, a.stock[2] = 3824, a.stock[3] = 640;
    bhav::add(a, "CENTRE", 2, 450, 230);
    bhav::record(g_frame_no.load(), a);
    bhav::Rec g = {};   // (an AI engine record: a wall probe hit, a ledge probe free, a clear sight ray)
    g.obj = 0x40300000, g.src = 1, g.x = 500, g.y = 150;
    strcpy(g.who, "zombie");
    bhav::add(g, "WALL", 2, 520, 150);
    bhav::add(g, "NO LEDGE", 2, 470, 170);
    bhav::add(g, "SIGHT", 3, 500, 120, 540, 120);
    bhav::record(g_frame_no.load(), g);
  }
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
  {   // (the legend in screen space, spec v0.66: its backing and swatches, its bold text; the world's draws not)
    int bold = m->mod.nsprites > 1 ? m->mod.sprites[1] : -1;
    bool leg_quads = false, leg_text = false, world_screen = false, labels = false;
    for (auto& dr : g_drawn) {
      if (dr.c.screen) {
        leg_quads = leg_quads || (dr.c.kind == 1 && dr.v.size() >= 8 && dr.v[0].x > 500 && dr.v[1].x == 1080);
        leg_text = leg_text || (dr.c.kind == 0 && (int)dr.c.sprite == bold && dr.c.frame >= 33 && dr.c.frame <= 126 &&
                                dr.c.x == std::floor(dr.c.x) && dr.c.y == std::floor(dr.c.y));
        world_screen = world_screen || (dr.c.kind == 0 && (int)dr.c.sprite != bold);
      } else {
        world_screen = world_screen || (dr.c.kind == 0 && (int)dr.c.sprite == bold);
        labels = labels || (dr.c.kind == 0 && dr.c.frame >= 128);   // (the AI view's labels: the bold 5x7 font)
      }
    }
    CHECK(leg_quads && leg_text && !world_screen && labels,
          "overlay: the legend's quads and bold text are screen-space on whole pixels; the world's draws and labels are not");
  }
  bool room_border = false;   // (the AI layer: the border between the mock rooms 1 and 2 at x 256, white)
  for (auto& dr : g_drawn)
    for (auto& v : dr.v) room_border = room_border || (v.color == 0xE0FFFFFFu && std::fabs(v.x - 256) < 3 && v.y > 60);
  CHECK(room_border, "overlay: the AI layer draws the room border between two rooms");
  bool area = false, shape = false;
  for (auto& dr : g_drawn)
    for (auto& v : dr.v) {
      area = area || (v.color == 0xE040FF40u && std::fabs(v.x - 300) < 3 && v.y > 90);
      shape = shape || (v.color == 0xFFFF60FFu && std::fabs(v.x - 450) < 6);
    }
  CHECK(area && shape, "overlay: the AI layer draws a boss copy's area and its shapes (hod.ai_view)");
  bool probe = false, probe_no = false, sight = false;
  for (auto& dr : g_drawn)
    for (auto& v : dr.v) {
      probe = probe || (v.color == 0xFFA0FF00u && std::fabs(v.x - 520) < 6);
      probe_no = probe_no || (v.color == 0x80A0FF00u && std::fabs(v.x - 470) < 6);
      sight = sight || (v.color == 0xFFE0E0FFu && std::fabs(v.y - 120) < 3 && v.x > 505 && v.x < 545);
    }
  CHECK(probe && probe_no && sight,
        "overlay: the AI layer draws an engine record's probes (a NO answer fainter) and its sight ray in their colours");
  bool f_room = false, f_spot = false, f_move = false;
  for (auto& dr : g_drawn)
    for (auto& v : dr.v) {
      f_room = f_room || (v.color == 0x90123456u && std::fabs(v.x - 200) < 3);
      f_spot = f_spot || (v.color == 0xC0654321u && std::fabs(v.x - 420) < 4);
      f_move = f_move || (v.color == 0x70ABCDEFu && v.x > 418 && v.x < 462);
    }
  CHECK(f_room && f_spot && f_move, "overlay: the AI layer draws Game-sense's feed (rooms, spots, moves) in its colours");
  collect(1);
  CHECK(g_drawn.empty(), "overlay: drawn once, by the lowest-numbered local player");
  // the options: high contrast colours, outline only, thick lines
  auto with = [&](const char* opts) {
    write_text(d + "/options.json", opts);
    bool ok = run("hboverlay") == 1;
    m = find("hboverlay");
    if (!ok || !m || !m->lua) return false;
    for (int i = 0; i < m->mod.nsprites; i++) sprite_set_state(m->mod.sprites[i], true, i ? 127 : 223), sprite_set_ready(m->mod.sprites[i], true);
    ev_stage_enter(); ev_stage_start();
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
  bhav::reset();
  DeleteFileA(gsfeed.c_str());
  bhfeed::reset();
  g_p[1].local = 0;
}
