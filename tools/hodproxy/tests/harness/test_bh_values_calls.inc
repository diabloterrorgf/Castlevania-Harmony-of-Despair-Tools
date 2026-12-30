// Steps 3-5 of script values: the calls, the events and the stores in their api 2 form (test_bh_values.cpp includes this).
// One block per call of the plan's appendix A, each with: a value, a name, a bare number, an extension id, and the
// WebAssembly twin (wasm_test/values.c: the mod's own item named "case-<x>" picks what it does).

// --- the fakes of the calls --------------------------------------------------------------------------------------------------
static std::map<int, int64_t> g_saved_equip;   // character * 100 + slot -> the save's word
static int64_t f_saved_equip(uint8_t* base, int character, int slot) {
  if (base != g_fake_base) return -1;
  auto it = g_saved_equip.find(character * 100 + slot);
  return it == g_saved_equip.end() ? 0 : it->second;
}
static bool f_item_routed(uint32_t id, uint32_t index) { return id > 8330 || index >= 50; }
static int64_t f_item_ext_mastery(int character, uint32_t id) { return character * 1000000ll + (int64_t)(id & 0xFFF); }
static std::map<uint32_t, int> g_ext_have;   // an extension item's copies (grant_call's table ends at the stock ids)
static bool f_call(void* ctx, uint8_t* base, GameFn fn, const uint64_t* args, int n, const double* f1, uint64_t* r3, double* f1_out) {
  if (fn != GF_MODIFY_ITEM || n < 4 || args[2] <= 8330) return mock_call(ctx, base, fn, args, n, f1, r3, f1_out);
  int& have = g_ext_have[(uint32_t)args[2]];
  const int now = std::clamp(have + (int32_t)(uint32_t)args[3], 0, 9);
  if (r3) *r3 = now != have;
  have = now;
  return true;
}

// The mod's own items: more than api 1's 256, the first ones fillers, and one past the stock range
static const int kFillers = 300;
static std::string own_items(const char* more = "") {
  std::string s = "{";
  char b[160];
  for (int i = 0; i < kFillers; i++)
    snprintf(b, sizeof b, "\"f%d\": {\"kind\": \"armor\", \"type\": 4, \"index\": %d, \"id\": %d, \"cast\": 0},\n", i, i, 551 + i), s += b;
  s += more;
  snprintf(b, sizeof b, "\"ring\": {\"kind\": \"armor\", \"type\": 4, \"index\": 900, \"id\": %d, \"cast\": 0},\n", 1451), s += b;
  s += "\"gold\": {\"kind\": \"money\", \"type\": 1, \"index\": 0, \"id\": 1, \"cast\": 0},\n";
  snprintf(b, sizeof b, "\"far\": {\"kind\": \"glyph\", \"type\": 9, \"index\": 101, \"id\": %u, \"cast\": 6}}\n", kExtGlyph), s += b;
  return s;
}
static LoadedMod* values_mod(const char* id, const std::string& items, const std::string& lua) {
  const std::string d = mod_dir(id);
  write_text(d + "\\behaviour.txt", "api 2\nlua main\ndata items\n");
  write_text(d + "\\items.json", items);
  write_text(d + "\\main.lua", std::string(kT) + lua);
  CHECK(run2(id) == 1, (std::string(id) + ": the mod loads").c_str());
  LoadedMod* m = find(id);
  if (!m || !m->lua || m->mod.off.load()) printf("%s\n", g_log.c_str());
  return m && m->lua ? m : nullptr;
}
static const char* g_menu_uuid = "";   // (a uuid line for values_wasm's mod: test_bh_values_menu.inc)
// The WebAssembly twin: case `x` of wasm_test/values.c. A trap turns the mod off: the log then has `want`
static void values_wasm(const char* x, const char* want, bool off) {
  const std::string id = std::string("vw") + x, d = mod_dir(id.c_str()), wasm = read_text("out/values.wasm");
  CHECK(wasm.size() > 8, "values wasm: the module was built");
  write_text(d + "\\behaviour.txt", std::string("api 2\n") + g_menu_uuid + "wasm main\ndata items\n");
  write_text(d + "\\items.json", own_items((std::string("\"case-") + x + "\": {\"type\": 4, \"index\": 500, \"id\": 1051},\n").c_str()));
  write_text(d + "\\main.wasm", wasm);
  const int loaded = run2(id.c_str());
  CHECK(loaded == 1, (id + ": the mod loads").c_str());
  if (loaded != 1) return (void)printf("%s\n", g_log.c_str());
  LoadedMod* m = find(id.c_str());
  ev_stage_enter(); ev_stage_start();
  for (int i = 0; i < 4; i++) frame();
  ev_stage_end();
  const bool ok = m && m->mod.off.load() == off && has(want);
  CHECK(ok, (std::string("values wasm ") + x + ": " + want).c_str());
  if (!ok) printf("%s\n", g_log.c_str());
}

// --- hod.modify_item(p, item, change): takes an item ------------------------------------------------------------------------
static void test_values_modify_item() {
  players_reset();
  memset(g_grant_inv, 0, sizeof g_grant_inv);
  g_ext_have.clear();
  g_p[0].character = 7, g_p[1].character = 9;
  LoadedMod* m = values_mod("vmodify", own_items(), R"LUA(
hod.on("after_update", function(p)
  if p.index ~= 0 then P1 = p return end
  n = (n or 0) + 1
  if n ~= 2 then return end
  T("a name", hod.modify_item(p, "ring", 3) == true)
  T("a value", hod.modify_item(p, hod.item("ring"), -1) == true)
  T("a UUID", hod.modify_item(p, "aaaaaaaa-0000-0000-0000-0000000005ab", 1) == true)
  T("an extension item past the 256th", hod.modify_item(p, "far", 2) == true)
  T("a change of 0", hod.modify_item(p, "ring", 0) == false)
  T("a remote copy", hod.modify_item(P1, "ring", 1) == false)
  T("a take of none", hod.modify_item(p, "f299", -1) == true)
  E("a bare number", "hod.modify_item: an item is a value or a name, not a number (got 1451). Use hod.item", hod.modify_item, p, 1451, 1)
  E("kind and index", "no item named \"armor\"", hod.modify_item, p, "armor", 900, 1)
  E("another mod's item", "not one of this mod's own", hod.modify_item, p, "game:weapon/confodere", 1)
  E("no such name", "no item named \"nope\"", hod.modify_item, p, "nope", 1)
  E("nothing", "not a nil", hod.modify_item, p, nil, 1)
  E("a character", "not a character value", hod.modify_item, p, hod.character("game:character/shanoa"), 1)
  E("money", "money and hearts", hod.modify_item, p, "gold", 1)
  E("change", "change must be a whole number from -9 to 9", hod.modify_item, p, "ring", 10)
  E("no player", "must be a player", hod.modify_item, nil, "ring", 1)
end)
)LUA");
  if (!m) return;
  ev_stage_enter(); ev_stage_start();
  frame(), frame(), frame();
  script_results(m, "modify_item", 16);
  CHECK(g_grant_inv[1451] == 3, "modify_item: given, taken, given in order (3 - 1 + 1)");
  CHECK(g_ext_have[kExtGlyph] == 2, "modify_item: the extension id reaches the game's call whole");
  CHECK(grant_calls(0x2000) == 0, "modify_item: nothing for the remote copy");
  CHECK(has("hod.modify_item: item aaaaaaaa-0000-0000-0000-000000000352 change -1 not made (none owned to take"),
        "modify_item: the log names the item by its UUID");
  ev_stage_end();
  memset(g_grant_inv, 0, sizeof g_grant_inv), g_ext_have.clear();
  values_wasm("modify", "modify: 1 1 1 0", false);
  CHECK(g_grant_inv[1451] == 2 && g_ext_have[kExtGlyph] == 2, "modify_item wasm: the changes reach the game");
  values_wasm("modify-number", "hod.modify_item: an item is a value of the import item, not a number", true);
  values_wasm("modify-other", "hod.modify_item: the item is not one of this mod's own", true);
}

// --- hod.saved_equip(who, slot): gives an item back ----------------------------------------------------------------------------
static void test_values_saved_equip() {
  players_reset();
  g_p[0].character = 7, g_p[1].character = 0x120;
  g_saved_equip = {{700, 0x42}, {708, 2069}, {713, kExtGlyph}, {714, 9999}, {300, 0x43}, {0x120 * 100, 0x43}, {1605, 0x227}};
  LoadedMod* m = values_mod("vsaved", own_items(), R"LUA(
local C = "cccccccc-0000-0000-0000-"
T("by name, any time", hod.saved_equip("game:character/shanoa", "main_hand") == hod.item("game:weapon/zz"))
hod.on("after_update", function(p)
  if p.index ~= 0 then P1 = p return end
  n = (n or 0) + 1
  if n ~= 2 then return end
  T("a player", hod.saved_equip(p, "main_hand") == hod.item("game:weapon/confodere"))
  T("a slot's number", hod.saved_equip(p, 8).kind == "glyph")
  T("an extension item", hod.saved_equip(p, "enchanted") == hod.item("far") and hod.item("far") ~= nil)
  T("an empty slot is nil", hod.saved_equip(p, "off_hand") == nil)
  T("a word that is no item is nil", hod.saved_equip(p, "item") == nil)
  T("a value", hod.saved_equip(hod.character("game:character/shanoa"), 0) == hod.item("game:weapon/zz"))
  T("a UUID", hod.saved_equip(C .. "000000000010", "feet") == hod.item("game:armor/zz"))
  T("a mod character and its player", hod.saved_equip(C .. "000000000777", 0) == hod.item("game:weapon/zz")
    and hod.saved_equip(P1, 0) == hod.item("game:weapon/zz"))
  T("a dormant character", hod.saved_equip(C .. "000000000500", 0) == nil)
  E("a bare number", "hod.saved_equip: a character is a value or a name, not a number (got 3). Use hod.character", hod.saved_equip, 3, 0)
  E("an item", "not a item value", hod.saved_equip, hod.item("ring"), 0)
  E("no such name", "no character named \"nope\"", hod.saved_equip, "nope", 0)
  E("no such slot", "no equipment slot named \"hand\"", hod.saved_equip, p, "hand")
  E("slot 15", "slot must be a slot's name or 0..14", hod.saved_equip, p, 15)
  E("half a slot", "slot must be a slot's name or 0..14", hod.saved_equip, p, 1.5)
end)
)LUA");
  if (m) {
    ev_stage_enter(); ev_stage_start();
    frame(), frame();
    script_results(m, "saved_equip", 16);
    ev_stage_end();
  }
  values_wasm("saved", "saved: weapon 0 0", false);
  values_wasm("saved-number", "hod.saved_equip: a character is a value of the import character_value, not a number", true);
}

// --- hod.mastery(who, item): takes a character and an item ------------------------------------------------------------------
static void test_values_mastery() {
  players_reset();
  g_p[0].character = 7, g_p[1].character = 9;
  LoadedMod* m = values_mod("vmastery", own_items(), R"LUA(
local C = "cccccccc-0000-0000-0000-"
hod.on("after_update", function(p)
  if p.index ~= 0 then P1 = p return end
  n = (n or 0) + 1
  if n ~= 2 then return end
  T("a player, a name", hod.mastery(p, "game:subweapon/axe") == 7003)
  T("a value", hod.mastery(p, hod.item("game:glyph/luminatio")) == 7003)
  T("a character's name", hod.mastery("game:character/shanoa", "game:subweapon/axe") == 3003)
  T("a character value", hod.mastery(hod.character(C .. "000000000010"), "game:subweapon/axe") == 16003)
  T("an extension item", hod.mastery(p, "far") == 7000001)
  T("a mod character", hod.mastery(C .. "000000000777", "far") == 0x120 * 1000000 + 1)
  T("a remote player", hod.mastery(P1, "game:subweapon/axe") == nil)
  T("a dormant character", hod.mastery(C .. "000000000500", "far") == nil)
  E("a bare number", "hod.mastery: an item is a value or a name, not a number (got 3). Use hod.item", hod.mastery, p, 3)
  E("kind and index", "no item named \"subweapon\"", hod.mastery, p, "subweapon", 3)
  E("a character's number", "a character is a value or a name, not a number (got 7). Use hod.character", hod.mastery, 7, "far")
  E("a kind without mastery", "earns no mastery", hod.mastery, p, "game:weapon/confodere")
  E("no such character", "no character named \"x\"", hod.mastery, "x", "far")
end)
)LUA");
  if (m) {
    ev_stage_enter(); ev_stage_start();
    frame(), frame();
    script_results(m, "mastery", 13);
    ev_stage_end();
  }
  values_wasm("mastery", "mastery: 7003 3003 7000001 -1", false);
  values_wasm("mastery-number", "hod.mastery: an item is a value of the import item, not a number", true);
  values_wasm("mastery-who", "hod.mastery: a character is a value of the import character_value, not a number", true);
  values_wasm("mastery-kind", "hod.mastery: that kind earns no mastery", true);
}

#include "test_bh_values_menu.inc"

#include "test_bh_values_pass.inc"

#include "test_bh_values_events.inc"

#include "test_bh_values_store.inc"

#include "test_bh_values_shots.inc"

static void test_values_calls() {
  g_game.call = &f_call, g_game.saved_equip = &f_saved_equip, g_game.saved_mastery = &mock_saved_mastery;
  bhfork::g_item_routed = &f_item_routed, bhfork::g_item_ext_mastery = &f_item_ext_mastery;
  test_values_modify_item();
  test_values_saved_equip();
  test_values_mastery();
  test_values_pass_calls();
  test_values_menu_calls();
  test_values_events();
  test_values_events_own_rows();
  test_values_select_bank();
  test_values_events_wasm();
  test_values_store();
  test_values_shots();
}
