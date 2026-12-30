// Step 4 of script values: an api 2 mod's events, their filters and whose a handler is (test_bh_values_calls.inc includes
// this; bh_values_events.h). Player 0 plays the mod's own character "hero" (run id 0x120), player 1 an official one (9).
static const uint32_t kPick = 0x1000, kOther = 0x2000;
static LoadedMod* events_mod(const char* id, const std::string& main, const std::string& hero, bool host = true,
                             const char* rows = "") {
  const std::string d = mod_dir(id);
  write_text(d + "\\behaviour.txt", std::string("api 2\nlua main\nlua hero\n") +
             (host ? "character hero cccccccc-0000-0000-0000-000000000777 charlotte\n" : "") + rows + "data items\ndata characters\n");
  write_text(d + "\\items.json", own_items());
  write_text(d + "\\characters.json", "{\"hero\": {\"uuid\": \"cccccccc-0000-0000-0000-000000000777\", \"scripts\": [\"hero\"]}}");
  write_text(d + "\\main.lua", std::string(kT) + main);
  write_text(d + "\\hero.lua", hero);
  CHECK(run2(id) == 1, (std::string(id) + ": the mod loads").c_str());
  LoadedMod* m = find(id);
  if (!m || !m->lua || m->mod.off.load()) printf("%s\n", g_log.c_str());
  return m && m->lua && !m->mod.off.load() ? m : nullptr;
}
static std::string ev_str(LoadedMod* m, const char* name) {
  lua_State* L = m->lua->L;
  lua_getglobal(L, name);
  const char* s = lua_tostring(L, -1);
  std::string out = s ? s : "(nil)";
  lua_pop(L, 1);
  return out;
}
#define EV_IS(m, name, want)                                                                        \
  {                                                                                                 \
    const std::string got = ev_str(m, name);                                                        \
    CHECK(got == (want), (std::string("events ") + name + ": " + (want) + " / " + got).c_str());    \
  }
static void equip_frames(uint32_t item) {   // (two updates of player 0: the first reading, then slot 8 holds the item)
  PlayerReads rd = {};
  rd.has_equip = true;
  rd.equip[2] = 551;
  for (int i = 0; i < 2; i++, rd.equip[8] = item) ev_player_update(1.0 / 60, kPick, 0, 100, &rd);
}
static void test_values_events() {
  players_reset();
  g_p[0].character = 0x120, g_p[1].character = 9;
  LoadedMod* m = events_mod("vevents", R"LUA(
C = "cccccccc-0000-0000-0000-"
function log(name, s) _G[name] = (_G[name] or "") .. s .. ";" end
local function it(e) return e.item and (e.item.id or e.item.uuid:sub(-4)) or "-" end
hod.on("cast", function(p, e, x) log("casts", it(e) .. " " .. e.kind .. " " .. tostring(e.index) .. " " .. e.level .. " " .. tostring(x)) end)
hod.on("cast", function(p, e) log("far", e.level) end, {filter = {item = "far"}})
hod.on("cast", function(p, e) log("val", e.level) end, {filter = {item = hod.item("far")}})
hod.on("cast", function(p, e) log("glyphs", e.level) end, {filter = {kind = "glyph"}})
hod.on("cast", function(p, e) log("union", e.index) end, {filter = {kind = "union", index = 2}})
hod.on("pickup", function(p, e) log("picks", it(e) .. " " .. e.kind .. " " .. e.x .. " " .. tostring(e.src)) end)
hod.on("pickup", function(p, e) log("others", e.kind) end, {filter = {kind = "other"}})
hod.on("item_use", function(p, e) log("uses", it(e) .. " " .. e.how) end)
hod.on("equip", function(p, e) log("equips", e.slot .. " " .. it(e)) end)
hod.on("mastery", function(p, e) log("mast", it(e) .. " " .. e.kind .. " " .. e.points) return e.points + 1 end)
hod.on("subweapon_cost", function(p, e) log("cost", it(e) .. " " .. e.cost) return 3 end)
hod.on("menu", function(e, x) log("menu", e.screen .. " " .. tostring(e.character and e.character.uuid:sub(-3)) .. " " .. tostring(x)) end)
local f = function() end
E("a number", "{item = \"<name>\"}", hod.on, "cast", f, {filter = {index = 101}})
E("kind and index", "{item = \"<name>\"}", hod.on, "cast", f, {filter = {kind = "glyph", index = 101}})
E("a kind's number", "{kind = \"<name>\"}", hod.on, "pickup", f, {filter = {kind = 9}})
E("an item's number", "an item is a value or a name", hod.on, "cast", f, {filter = {item = 1571}})
E("a typo", "no item named", hod.on, "cast", f, {filter = {item = "typo"}})
E("an empty filter", "the filter is empty", hod.on, "cast", f, {filter = {item = hod.item("typo")}})
E("item and kind", "item alone", hod.on, "cast", f, {filter = {item = "far", kind = "glyph"}})
E("armor has no cast", "no skill", hod.on, "cast", f, {filter = {item = "ring"}})
E("equip has no item filter", "not one this event reads", hod.on, "equip", f, {filter = {item = "far"}})
E("another's character", "not one of this mod's own", hod.on, "cast", f, {filter = {character = "game:character/shanoa"}})
local opts = {filter = {item = "far"}}
hod.on("cast", f, opts)
T("the script's own table stays", opts.filter.item == "far" and opts.filter.kind == nil)
function helper(name) return hod.on("cast", function(p) log(name, p.index) end) end
)LUA", R"LUA(
hod.on("cast", function(p) log("own", p.index) end)
hod.on("cast", function(p) log("any", p.index) end, {filter = {character = "any"}})
hod.on("cast", function(p) log("written", p.index) end, {filter = {character = "hero"}})
helper("helped")
function in_hero(name) return hod.on("cast", function(p) log(name, p.index) end) end
pcall(hod.on, "cast", function(p) log("nofile", p.index) end)
hod.on("frame", function(p) if p then log("frames", p.index) end end, {filter = {player = true}})
hod.on("frame", function(p) log("anyframes", p.index) end, {filter = {character = "any"}})
hod.on("frame", function(p) log("heroframes", p.index) end, {filter = {character = "hero"}})
hod.on("stage_start", function() log("stage", "s") end)
hod.on("menu", function(e) log("heromenu", e.screen) end)
)LUA");
  if (!m) return;
  script_results(m, "events", 11);
  ev_stage_enter(); ev_stage_start();
  g_calls.clear();
  GameScope gs(&g_ctx_tag, g_fake_base);
  ev_cast(kPick, 0, 6, 101, 2);
  ev_cast(kOther, 1, 11, 2, 1);
  ev_cast(kPick, 0, 1, 15, 0);
  EV_IS(m, "casts", "far glyph nil 2 nil;- union 2 1 nil;0042 weapon nil 0 nil;");
  EV_IS(m, "far", "2;");
  EV_IS(m, "val", "2;");
  EV_IS(m, "glyphs", "2;");
  EV_IS(m, "union", "2;");
  EV_IS(m, "own", "0;0;");
  EV_IS(m, "written", "0;0;");
  EV_IS(m, "any", "0;1;0;");
  EV_IS(m, "helped", "0;1;0;");
  EV_IS(m, "nofile", "0;1;0;");
  EV_IS(m, "stage", "s;");
  ev_pickup(kPick, 0, 9, 101, 7, 8, 0);
  ev_pickup(kPick, 0, 1, 0, 7, 8, 0);
  ev_pickup(kPick, 0, 15, 3, 7, 8, 0);
  EV_IS(m, "picks", "far glyph 7.0 nil;- money 7.0 nil;- other 7.0 nil;");
  EV_IS(m, "others", "other;");
  ev_item_use(kPick, 0, 13, 4, true);
  CHECK(ev_str(m, "uses").find(" button;") != std::string::npos && ev_str(m, "uses")[0] != '-', "events uses: an item and its how");
  uint32_t sc = 7;
  CHECK(ev_subweapon_cost(kPick, 0, (int32_t)kExtGlyph, &sc) && sc == 3, "events cost: the answer counts");
  EV_IS(m, "cost", "far 7.0;");
  int32_t pts = 10;
  CHECK(ev_mastery(kPick, 3, 101, &pts) && pts == 11, "events mastery: the answer counts");
  EV_IS(m, "mast", "far glyph 10;");
  ev_menu(MS_SELECT, 0x120);
  ev_menu(MS_EQUIP, -1);
  EV_IS(m, "menu", "select 777 nil;equip nil nil;");
  EV_IS(m, "heromenu", "select;equip;");
  frame();
  frame();
  EV_IS(m, "frames", "0;0;");
  EV_IS(m, "anyframes", "0;1;0;1;");
  EV_IS(m, "heroframes", "0;0;");
  equip_frames(kExtGlyph);
  EV_IS(m, "equips", "skill far;");
  ev_stage_end();
  CHECK(!m->mod.off.load(), "events: the mod is still on");
  if (m->mod.off.load()) printf("%s\n", g_log.c_str());

  // a busy mod's declared miss answers for its own character's players only
  m = events_mod("vmiss", "", "hod.on('cast', function() end, {miss = 'refuse'})");
  if (!m) return;
  const bhfork::Owners* who = m->lua->cast_misses[0].who;
  CHECK(who && !who->written && m->lua->ncast_misses == 1, "events miss: the declared miss knows its characters");
  CastState st = {6, 1, obj_get(kOther, K_PLAYER, 1), 0, CAST_NATIVE, false};
  ChainEntry e = {};
  e.fkind = e.findex = -1, e.miss = CAST_REFUSE, e.who = who;
  cast_miss(&st, e);
  CHECK(st.answer == CAST_NATIVE, "events miss: not for another character's player");
  st.player = obj_get(kPick, K_PLAYER, 0);
  cast_miss(&st, e);
  CHECK(st.answer == CAST_REFUSE, "events miss: for its own");
}
// An item the mod itself adds: the script one character lists answers for it whoever plays, else the game refuses it
static void test_values_events_own_rows() {
  players_reset();
  g_p[0].character = 0x120, g_p[1].character = 9;
  LoadedMod* m = events_mod("vown", "function log(name, s) _G[name] = (_G[name] or '') .. s .. ';' end", R"LUA(
hod.on("item_use", function(p, e) log("uses", p.index) return "handled" end, {filter = {kind = "consumable"}})
hod.on("pickup", function(p, e) log("picks", p.index .. " " .. e.kind) return "native" end)
hod.on("pickup", function(p, e) log("written", p.index) end, {filter = {character = "hero"}})
hod.on("cast", function(p, e) log("casts", p.index .. " " .. e.kind) end)
)LUA", true, "item 13 70\nrow 6 101 native\n");
  if (!m) return;
  ev_stage_enter(); ev_stage_start();
  GameScope gs(&g_ctx_tag, g_fake_base);
  CHECK(ev_item_use(kPick, 0, 13, 70, true) == CAST_HANDLED, "events own row: used by the script's character");
  CHECK(ev_item_use(kOther, 1, 13, 70, true) == CAST_HANDLED, "events own row: used by another character");
  CHECK(ev_item_use(kOther, 1, 13, 4, true) == CAST_NATIVE, "events own row: another's item is left to the game");
  CHECK(ev_pickup(kPick, 0, 13, 70, 7, 8, 0) == CAST_NATIVE, "events own row: picked up by the script's character");
  CHECK(ev_pickup(kOther, 1, 13, 70, 7, 8, 0) == CAST_NATIVE, "events own row: picked up by another character");
  ev_pickup(kOther, 1, 1, 0, 7, 8, 0);
  ev_cast(kOther, 1, 6, 101, 1);
  ev_cast(kOther, 1, 6, 102, 1);
  frame();   // (a claimed cast's handlers are told at the player's drain)
  EV_IS(m, "uses", "0;1;");
  EV_IS(m, "picks", "0 consumable;1 consumable;");
  EV_IS(m, "written", "0;");
  EV_IS(m, "casts", "1 glyph;");
  ev_stage_end();
  if (m->mod.off.load()) printf("%s\n", g_log.c_str());

  m = events_mod("vownmiss", "", "hod.on('item_use', function() return 'handled' end, {miss = 'handled'})", true, "item 13 70\n");
  if (!m) return;
  ItemState st = {{13, 70, obj_get(kOther, K_PLAYER, 1), HOW_BUTTON}, 0, 0, 0, m->mod.index, m->mod.index, CAST_NATIVE, CAST_NATIVE, false};
  ChainEntry e = {};
  e.fkind = e.findex = -1, e.miss = CAST_HANDLED, e.who = m->lua->cast_misses[0].who, e.mod = m->mod.index;
  item_miss(&st, e);
  CHECK(e.who && st.answer == CAST_HANDLED && st.decided, "events own row: a busy mod's declared miss answers for anyone");
  st.key.index = 4, st.answer = CAST_NATIVE;
  item_miss(&st, e);
  CHECK(st.answer == CAST_NATIVE, "events own row: not for another's item");
}
// A UUID character's select voice: its bank's languages are known before anything else asked for its seat
static void test_values_select_bank() {
  players_reset();
  const std::string d = mod_dir("vselect");
  write_text(d + "\\behaviour.txt", "api 2\nlua main\ncharacter hero cccccccc-0000-0000-0000-000000000777 charlotte\ndata assets\ndata characters\n");
  write_text(d + "\\assets.json", "{\"sounds\": {\"vx\": {\"xsb\": \"data/sound/VX_K1.xsb\", \"xwb\": \"data/sound/VX_K1.xwb\"}}}");
  write_text(d + "\\characters.json", "{\"hero\": {\"uuid\": \"cccccccc-0000-0000-0000-000000000777\", \"scripts\": [\"main\"], "
             "\"select_voice\": {\"bank\": \"vx\", \"cue\": \"VX_K1_SELECT\", \"cue_ja\": \"VXJ_K1_SELECT\"}}}");
  write_text(d + "\\main.lua", "hod.voice_language(\"CCCCCCCCC\", \"en\")\n");
  CHECK(run2("vselect") == 1, "select bank: the mod loads");
  LoadedMod* m = find("vselect");
  if (!m || m->mod.off.load() || m->mod.nchars != 1) return (void)printf("%s\n", g_log.c_str());
  const HostChar& c = m->mod.chars[0];
  CHECK(c.seat == 0 && c.select_bank >= 0, "select bank: loaded, no seat yet");
  CHECK(c.select_bank >= 0 && bank_select_langs(c.select_bank, 1) == 1,
        "select bank: English by the character's tag, the game in Japanese, before any lookup of its seat");
}
// WebAssembly keeps its signatures: values where the numbers were
static void test_values_events_wasm() {
  players_reset();
  g_p[0].character = 0x120, g_p[1].character = 9;
  const std::string d = mod_dir("vwevents");
  write_text(d + "\\behaviour.txt", "api 2\nwasm main\ndata items\ndata characters\n");
  write_text(d + "\\items.json", own_items("\"case-events\": {\"type\": 4, \"index\": 500, \"id\": 1051},\n"));
  write_text(d + "\\characters.json", "{\"hero\": {\"uuid\": \"cccccccc-0000-0000-0000-000000000777\", \"scripts\": [\"main\"]}}");
  write_text(d + "\\main.wasm", read_text("out/values.wasm"));
  CHECK(run2("vwevents") == 1, "events wasm: the mod loads");
  LoadedMod* m = find("vwevents");
  if (!m || m->mod.off.load()) return (void)printf("%s\n", g_log.c_str());
  ev_stage_enter(); ev_stage_start();
  GameScope gs(&g_ctx_tag, g_fake_base);
  ev_cast(kPick, 0, 6, 101, 2);
  ev_cast(kPick, 0, 11, 5, 1);
  ev_cast(kOther, 1, 6, 101, 9);
  ev_menu(MS_SELECT, 0x120);
  equip_frames(kExtGlyph);
  CHECK(has("cast: 1 6 2") && has("cast: 11 5 1"), "events wasm cast: (item, kind), and a fixed move's (kind, index)");
  CHECK(!has("cast: 1 6 9"), "events wasm cast: another character's player isn't heard");
  CHECK(has("menu: 0 1") && has("equip: 8 1"), "events wasm: menu's character and equip's item are values");
  if (!has("equip: 8 1")) printf("%s\n", g_log.c_str());
  ev_stage_end();
}
