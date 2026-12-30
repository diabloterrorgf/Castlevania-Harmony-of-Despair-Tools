// The api 1 transcript (docs/research/OPENHOD_SCRIPT_VALUES_PLAN.md step 1, "Proof that api 1 is unchanged"): one api 1
// Lua mod makes every call that takes or gives an item or a character number (the plan's appendix A) with good, edge
// and bad arguments, and hears every event that carries one. Each answer, error text and event argument is one line of
// out\fork\api1_<form>.txt, which run_fork.py compares byte for byte with golden\api1_calls_<form>.txt: the log of the
// engine before script values. A line that changes is a change for mods that are out there. The WebAssembly forms of
// the same calls are checked by the game and events suites. Built by build_fork.cmd; the mock game is the game suite's.
#define main game_suite_main
#include "test_bh_game.cpp"
#undef main

static const char kApi1Lua[] = R"LUA(
out = {}
local function show(v)
  local t = math.type(v) or type(v)
  if t == "userdata" then return "<handle>" end
  if t == "float" then return string.format("%.6g f", v) end
  if t == "table" then
    local ks = {}
    for k in pairs(v) do ks[#ks + 1] = tostring(k) end
    table.sort(ks)
    local s = {}
    for _, k in ipairs(ks) do
      local x = v[k]
      if x == nil then x = v[tonumber(k)] end
      s[#s + 1] = k .. "=" .. show(x)
    end
    return "{" .. table.concat(s, ", ") .. "}"
  end
  return tostring(v)
end
local function note(label, ...)
  local s = {}
  for i = 1, select("#", ...) do s[i] = show((select(i, ...))) end
  out[#out + 1] = label .. ": " .. table.concat(s, ", ")
end
local function try(label, f, ...) note(label, pcall(f, ...)) end
note("hod.api", hod.api)
note("cast_kinds", hod.cast_kinds)
note("item_kinds", hod.item_kinds)

local NUMS = {0, 1, 12, 77, 188, 1551, 8330, 8331, -1, 65535, 65536, 1.5, "whip", "1", true, 0x40000001, 0x60000001}
local KINDS = {0, 1, 2, 3, 5, 6, 9, 10, 11, 12, 13, 15, 16, "weapon", "glyph", "martial_art", "union", "money", "nope", 2.5}
local FKINDS = {0, 1, 9, 12, 15, 16, "glyph", "union", "money", "nope"}
local CHARS = {0, 1, 16, 17, -1, "shanoa", 1.5}

-- what a script may set at load
local function menus()
  for _, v in ipairs(NUMS) do
    try("item_text " .. tostring(v), hod.item_text, v, 5)
    try("item_name " .. tostring(v), hod.item_name, v, "A name")
    try("menu_footer " .. tostring(v), hod.menu_footer, v, 6)
  end
  try("item_text nil", hod.item_text, nil, 5)
  try("item_text text nil", hod.item_text, 60, nil)
  try("item_text text str", hod.item_text, 60, "x")
  for _, c in ipairs(CHARS) do try("menu_value " .. tostring(c), hod.menu_value, "str", 4, c) end
  try("menu_value every", hod.menu_value, "str", 4)
  for _, n in ipairs{"martial.0", "martial.63", "martial.64", "martial.x", "nope", 5} do
    try("menu_text " .. tostring(n), hod.menu_text, n, "text")
  end
end
menus()
for _, k in ipairs(KINDS) do
  try("claim_skill kind " .. tostring(k), function() return hod.claim_skill{kind = k, index = 900, result = "native"} end)
end
for _, i in ipairs(NUMS) do
  try("claim_skill index " .. tostring(i), function() return hod.claim_skill{kind = "soul", index = i, result = "native"} end)
end
try("claim_skill character", function() return hod.claim_skill{kind = 3, index = 901, result = "native", character = "x"} end)
try("claim_skill item", function() return hod.claim_skill{item = "whip"} end)
for _, k in ipairs(FKINDS) do
  for _, ev in ipairs{"cast", "item_use", "pickup"} do
    try("on " .. ev .. " kind " .. tostring(k), function()
      hod.on(ev, function() end, {filter = {kind = k, index = 60000}})
    end)
  end
end
for _, i in ipairs(NUMS) do
  try("on cast index " .. tostring(i), function() hod.on("cast", function() end, {filter = {kind = "soul", index = i}}) end)
end
for _, ev in ipairs{"cast", "cast_preload", "cast_fire", "item_use", "pickup", "equip", "mastery", "menu", "subweapon_cost"} do
  try("on " .. ev .. " item", function() hod.on(ev, function() end, {filter = {item = "whip"}}) end)
  try("on " .. ev .. " character", function() hod.on(ev, function() end, {filter = {character = "nobody"}}) end)
end
try("hod.item", function() return hod.item("whip") end)
try("hod.text", function() return hod.text("key") end)
try("hod.stage_uuid", function() return hod.stage_uuid() end)
try("data items", function() return hod.data("items") end)
try("data characters", function() return hod.data("characters") end)

for _, ev in ipairs{"cast", "cast_preload", "cast_fire", "equip", "item_use", "pickup", "subweapon_cost", "mastery"} do
  hod.on(ev, function(...) note("event " .. ev, ...) end)
end
hod.on("menu", function(...) note("event menu", ...) end)
hod.on("cast", function(...) note("event cast glyph 4", ...) end, {filter = {kind = "glyph", index = 4}})
hod.on("pickup", function(...) note("event pickup armor", ...) end, {filter = {kind = "armor"}})

local steps = {}
steps[1] = function(p)
  for _, v in ipairs(NUMS) do
    try("equip " .. tostring(v), hod.equip, p, 5, v)
    try("owned " .. tostring(v), hod.owned, p, v)
    try("modify_item " .. tostring(v), hod.modify_item, p, v, 1)
  end
  for _, s in ipairs{-1, 0, 14, 15, "main_hand", 1.5} do
    try("equip slot " .. tostring(s), hod.equip, p, s, 60)
    try("saved_equip slot " .. tostring(s), hod.saved_equip, 1, s)
  end
  try("equip nil", hod.equip, p, 5, nil)
  try("equip no player", hod.equip, nil, 5, 60)
  for _, c in ipairs(CHARS) do
    try("saved_equip " .. tostring(c), hod.saved_equip, c, 0)
    try("mastery who " .. tostring(c), hod.mastery, c, "glyph", 4)
  end
  try("saved_equip player", hod.saved_equip, p, 0)
end
steps[2] = function(p)
  for _, k in ipairs(KINDS) do
    local n = tostring(k)
    try("owned kind " .. n, hod.owned, p, k, 4)
    try("modify_item kind " .. n, hod.modify_item, p, k, 4, 1)
    try("mastery kind " .. n, hod.mastery, p, k, 4)
    try("add_mastery kind " .. n, hod.add_mastery, p, k, 4, 1)
    try("skill_power kind " .. n, hod.skill_power, p, k, 4, 0)
    try("cast_skill kind " .. n, function() return hod.cast_skill{player = p, kind = k, index = 4} end)
  end
end
steps[3] = function(p)
  for _, i in ipairs(NUMS) do
    local n = tostring(i)
    try("owned index " .. n, hod.owned, p, "glyph", i)
    try("mastery index " .. n, hod.mastery, p, "glyph", i)
    try("add_mastery index " .. n, hod.add_mastery, p, "glyph", i, 1)
    try("skill_power index " .. n, hod.skill_power, p, "glyph", i, 0)
    try("cast_skill index " .. n, function() return hod.cast_skill{player = p, kind = "glyph", index = i} end)
    try("weapon_clip " .. n, hod.weapon_clip, p, 100, i)
    try("preload_shot id " .. n, hod.preload_shot, 1, i)
  end
  for _, k in ipairs(KINDS) do try("preload_shot kind " .. tostring(k), hod.preload_shot, k, 2) end
end
steps[4] = function(p)
  for _, i in ipairs(NUMS) do
    try("modifier weapon " .. tostring(i), function() return hod.modifier{stat = "atk", player = p, add = 1, weapon = i} ~= nil end)
    try("modifier item " .. tostring(i), function() return hod.modifier{stat = "subweapon_cost", player = p, add = 1, item = i} ~= nil end)
  end
  for _, f in ipairs{"character", "seat", "equip.0", "equip.14", "equip.15", "equip.main_hand", "equip"} do
    try("get " .. f, hod.get, p, f)
  end
  note("p.character", p.character)
  note("p.seat", p.seat)
  note("p.equip", p.equip)
  try("hod.character", hod.character, p)
  try("hod.character name", hod.character, "shanoa")
  try("hod.stage", hod.stage)
  for _, k in ipairs{0, 11, 12, "soul", "nope"} do
    try("spawn_shot kind " .. tostring(k), function() return hod.spawn_shot(p, {kind = k, id = 3}) ~= nil end)
  end
  try("spawn_shot item", function() return hod.spawn_shot(p, {item = "whip"}) ~= nil end)
end
hod.on("frame", function(p)
  if p.index == 0 and step and steps[step] then
    local f = steps[step]
    step = nil
    f(p)
  end
end, {filter = {player = true}})
)LUA";

int main(int argc, char** argv) {
  setvbuf(stdout, nullptr, _IONBF, 0);
  thread_init();
  clock_calibrate();
  handles_init(g_handles, 1u << 16);
  g_game = {&mock_call, &mock_field, &mock_set_mp, &mock_players, &mock_stage_size, &mock_sound, &mock_strike,
            &mock_guard_box, &mock_nearest_enemy};
  g_game.enemy_boxes = &mock_enemy_boxes, g_game.owned = &mock_owned;
  g_game.cast_skill = &mock_cast_skill, g_game.soul_orb = &mock_soul_orb, g_game.object_kind = &mock_object_kind;
  g_game.cell = &mock_cell, g_game.camera = &mock_camera;
  char cwd[MAX_PATH];
  GetCurrentDirectoryA(MAX_PATH, cwd);
  g_root = std::string(cwd) + "\\out\\api1_tmp";
  CreateDirectoryA(g_root.c_str(), nullptr);
  players_reset();
  std::string d = mod_dir("api1");
  write_text(d + "\\behaviour.txt", "api 1\nlua main\ndata items\n");
  write_text(d + "\\items.json", items_json(8));
  write_text(d + "\\main.lua", kApi1Lua);
  CHECK(run("api1") == 1, "api 1: the mod loads");
  LoadedMod* m = find("api1");
  if (!m || !m->lua) return printf("%s\n0 ok, 1 failed\n", g_log.c_str()), 1;
  lua_State* L = m->lua->L;
  ev_stage_enter(); ev_stage_start();
  frame();
  for (int s = 1; s <= 4; s++) {
    g_p[0].equip[0] = 0xC4, g_p[0].equip[14] = 7;
    char b[32];
    snprintf(b, sizeof b, "step = %d", s);
    luaL_dostring(L, b);
    frame();
    frame();
    CHECK(!m->mod.off.load(), "api 1: the mod is still on");
  }
  {
    GameScope s(&g_ctx_tag, g_fake_base);
    float cost = 0;
    ev_cast(0x1000, 0, 6, 4, 1, &cost);
    ev_cast(0x1000, 0, 9, 2, 0, &cost);
    ev_cast(0x2000, 1, 5, 300, 0, &cost);   // (an index past the stock spells)
    ev_cast_preload(0x1000, 0, 2, 7);
    ev_cast_fire(0x1000, 0, 11, 1, 0, 12.5, 30, -1);
    ev_item_use(0x1000, 0, 13, 3, true);
    ev_pickup(0x1000, 0, 4, 5, 10, 20, 0);
    ev_pickup(0x1000, 0, 1, 100, 10, 20, 0);
    ev_pickup(0x1000, 0, 15, 2, 10, 20, 0);
    uint32_t sc = 8;
    ev_subweapon_cost(0x1000, 0, 60, &sc);
    int32_t pts = 2;
    ev_mastery(0x1000, 3, 4, &pts);
    PlayerReads rd = {};
    rd.has_equip = true, rd.equip[0] = 0xC4;
    ev_player_update(1.0 / 60, 0x1000, 0, 100, &rd);
    rd.equip[0] = 0xC5, rd.equip[14] = 0;
    ev_player_update(1.0 / 60, 0x1000, 0, 100, &rd);
    rd.equip[0] = 0, rd.equip[13] = 8330;
    ev_player_update(1.0 / 60, 0x1000, 0, 100, &rd);
    ev_player_update(1.0 / 60, 0x2000, 1, 100, &rd);
  }
  frame();
  ev_stage_end();
  ev_menu(2, 5);
  ev_menu(3, -1);
  CHECK(!m->mod.off.load(), "api 1: the mod is on at the end");
  std::string text;
  lua_getglobal(L, "out");
  int n = (int)lua_rawlen(L, -1);
  for (int i = 1; i <= n; i++) {
    lua_rawgeti(L, -1, i);
    if (const char* s = lua_tostring(L, -1)) text += s, text += "\n";
    lua_pop(L, 1);
  }
  lua_pop(L, 1);
  CHECK(n > 400, "api 1: the transcript is whole");
  if (m->mod.off.load()) printf("%s\n", g_log.c_str());
  write_text(argc > 1 ? argv[1] : "out\\api1_calls.txt", text);
  printf("%d lines\n%d ok, %d failed\n", n, g_ok, g_fail);
  return g_fail ? 1 : 0;
}
