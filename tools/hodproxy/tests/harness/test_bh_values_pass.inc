// Step 3 of script values, the calls that take an item, a character or a slot and pass it on (test_bh_values_calls.inc
// includes this): equip, owned, add_mastery, skill_power, preload_shot, the casts, shots and claims, modifier, weapon_clip,
// menu_value, the character arguments and a player's fields.
static int64_t index_of(uint32_t id) {
  bhfork::ItemArg a;
  return bhfork::item_arg_of(id, &a) ? a.index : -1;
}
static int calls_of(GameFn fn, int a, uint64_t va, int b, uint64_t vb) {
  int k = 0;
  for (auto& c : g_calls) k += c.fn == fn && c.a[a] == va && c.a[b] == vb;
  return k;
}
static int t_item_table(lua_State* L) {   // (game kinds: what spawn_shot and enemy_shot read)
  lua_item_table(L, 1, "fn", "kind", "id", true);
  return 1;
}
static int t_enemy_table(lua_State* L) {
  lua_item_table(L, 1, "fn", "category", "id", true, true);
  return 1;
}
static void test_values_handle_tags() {   // (a much reused slot's handle never reads as an item or character value)
  int bad = 0, seen = 0;
  for (uint32_t g = 0, n = 0; n < 0x20000; n++, seen++) {
    g = handle_next_gen(g);
    for (uint32_t slot : {1u, 0x7Fu, 0xFFFFu}) {
      const int32_t w = wasm_handle(handle_pack(K_PLAYER, slot, g));
      bad += !g || !w || is_mod_text((uint32_t)w) || bhfork::wasm_is_item(w) || bhfork::wasm_is_char(w) || bhfork::wasm_is_shot(w);
    }
  }
  CHECK(!bad && seen == 0x20000, "handles: no generation gives a handle that reads as a value");
  CHECK(handle_next_gen(0x3FFF) == 0x4200 && handle_next_gen(0x5FFF) == 0x6100 && handle_next_gen(0xFFFFFFFFu) == 1 && handle_next_gen(0xFFFD) == 0xFFFF &&
            handle_next_gen(0x4FFF) == 0x500C && handle_next_gen(0x50FF) == 0x5200 && handle_next_gen(5) == 6,
        "handles: only the tags' generations are left out");
}
static void test_values_pass_calls() {
  test_values_handle_tags();
  players_reset();
  g_p[0].character = 7, g_p[1].character = 0x120;
  g_calls.clear(), g_preloads.clear();
  g_game.owned = &mock_owned, g_game.shot_preload = &mock_shot_preload, g_game.stage_name = &mock_stage_name;
  bhfork::g_item_ext_byte = [](uint32_t id) { return id == kExtGlyph ? 0x30 : 0; };   // (3 copies)
  LoadedMod* m = values_mod("vpass", own_items(), R"LUA(
local C = "cccccccc-0000-0000-0000-"
hod.claim_skill{item = "far", result = "refuse"}
E("claim: a bare number", "an item is a value or a name, not a number (got 101)", hod.claim_skill, {item = 101})
E("claim: kind and index", "an item is given as item =", hod.claim_skill, {kind = "glyph", index = 101})
E("claim: a kind's number", "an item is given as item =", hod.claim_skill, {kind = 9, index = 1})
E("claim: both", "item alone names the skill", hod.claim_skill, {item = "far", index = 1})
E("claim: nothing", "item (a value or a name) is needed", hod.claim_skill, {result = "refuse"})
E("claim: armor", "no skill, shot or weapon", hod.claim_skill, {item = "ring"})
E("claim: another's character", "not one of this mod's own", hod.claim_skill, {item = "far", character = "game:character/shanoa"})
E("claim: a character's number", "a character is a value or a name", hod.claim_skill, {item = "far", character = 3})
T("claim: a fixed move", pcall(hod.claim_skill, {kind = "union", index = 2}))
E("modifier: weapon", "weapon is given as item", hod.modifier, {stat = "atk", weapon = 3, add = 1})
E("modifier: a number", "an item is a value or a name", hod.modifier, {stat = "atk", item = 3, add = 1})
E("modifier: not a weapon", "must be a weapon", hod.modifier, {stat = "atk", item = "far", add = 1})
E("modifier: another stat", "for atk and subweapon_cost only", hod.modifier, {stat = "str", item = "far", add = 1})
hod.modifier{stat = "atk", item = "game:weapon/confodere", add = 1}
hod.modifier{stat = "subweapon_cost", item = "far", add = 1}
E("state: another's", "not one", hod.menu_palette, 0, 0, hod.character("game:character/shanoa"))
E("menu_value: a number", "a character is a value or a name", hod.menu_value, "str", 5, 3)
T("menu_value: by name", hod.menu_value("str", 5, "game:character/shanoa") == true)
T("menu_value: dormant", hod.menu_value("str", 5, C .. "000000000500") == false)
hod.on("after_update", function(p)
  if p.index ~= 0 then P1 = p return end
  n = (n or 0) + 1
  if n ~= 2 then return end
  T("equip: a name", hod.equip(p, "enchanted", "far") == true)
  T("equip: nil empties", hod.equip(p, "head", nil) == true)
  E("equip: a number", "hod.equip: an item is a value or a name, not a number (got 66)", hod.equip, p, 0, 66)
  E("equip: no third", "or nil to empty", hod.equip, p, 0)
  T("owned", hod.owned(p, "far") == 3 and hod.owned(nil, hod.item("far")) == 3)
  E("owned: kind and index", "no item named \"weapon\"", hod.owned, p, "weapon", 3)
  E("owned: a number", "an item is a value or a name", hod.owned, p, 66)
  T("add_mastery", hod.add_mastery(p, hod.item("far"), 2) == true)
  E("add_mastery: a number", "an item is a value or a name", hod.add_mastery, p, 2, 3, 1)
  E("add_mastery: a weapon", "earns no mastery", hod.add_mastery, p, "game:weapon/confodere", 1)
  T("skill_power", type(hod.skill_power(p, "far", 1)) == "number")
  E("skill_power: a number", "an item is a value or a name", hod.skill_power, p, 6, 101, 1)
  E("skill_power: armor", "no skill, shot or weapon", hod.skill_power, p, "ring", 1)
  T("preload_shot", hod.preload_shot("far") ~= nil)
  E("preload_shot: a number", "an item is a value or a name", hod.preload_shot, 3, 101)
  local a = TABLE{item = "far", x = 5}
  T("a shot's table", a.kind == 3 and a.id == 101 and a.item == nil and a.x == 5)
  local b = ETABLE{id = 77}
  T("the game's own enemy shot", b.id == 77 and b.category == nil)
  E("a shot's kind", "an item is given as item =", ETABLE, {id = 77, category = 3})
  E("cast_skill: kind and index", "an item is given as item =", hod.cast_skill, {player = p, kind = "glyph", index = 3})
  E("cast_skill: level", "level must be", hod.cast_skill, {player = p, item = "far", level = 99})
  E("spawn_shot", "must be a shot", hod.spawn_shot, nil, {item = "far"})
  E("enemy_shot", "must be an enemy", hod.enemy_shot, nil, {item = "far"})
  E("weapon_clip: a number", "an item is a value or a name", hod.weapon_clip, p, nil, 3)
  E("weapon_clip: not a weapon", "must be a weapon", hod.weapon_clip, p, nil, "far")
  E("weapon_clip: a weapon", "no host character", hod.weapon_clip, p, nil, "game:weapon/confodere")
  T("p.character", p.character == hod.character(p) and P1.character == hod.character(C .. "000000000777"))
  T("hod.get character", hod.get(p, "character") == p.character and p.character ~= nil)
  T("hod.get equip", hod.get(p, "equip.0") == hod.item("game:weapon/confodere") and hod.get(p, "equip.main_hand") == hod.get(p, "equip.0"))
  T("an empty slot", hod.get(p, "equip.off_hand") == nil)
  T("p.equip", p.equip.main_hand == hod.item("game:weapon/confodere") and p.equip.enchanted == hod.item("far") and p.equip.off_hand == nil)
  E("seat", "use the field character", hod.get, p, "seat")
  E("p.seat", "use the field character", function() return p.seat end)
end)
)LUA");
  if (!m) return;
  lua_register(m->lua->L, "TABLE", t_item_table), lua_register(m->lua->L, "ETABLE", t_enemy_table);
  g_p[0].equip[0] = 0x42, g_p[0].equip[13] = kExtGlyph;
  ev_stage_enter(); ev_stage_start();
  frame(), frame(), frame();
  script_results(m, "pass", 49);
  CHECK(cast(0, 101, 0) != cast(0, 100, 0), "claim: the claim answers for the extension item's index only");
  CHECK(equip_calls(0x1000, 13, (int)kExtGlyph) == 1 && equip_calls(0x1000, 2, 0) == 1, "equip: the ids reach the game's call");
  CHECK(calls_of(GF_SKILL_POWER, 0, 3, 1, 101) == 1, "skill_power: the game's kind and the index");
  CHECK(!g_preloads.empty() && g_preloads.back() == std::make_pair(3u, 101u), "preload_shot: the game's kind and the index");
  CHECK(count(GF_ADD_MASTERY) == 2, "add_mastery: two points");
  int atk = 0, cost = 0;
  for (int i = 0; i < m->mod.rules.mods.n; i++) {
    const int64_t w = m->mod.rules.mods.r[i].weapon1;
    atk += w == index_of(0x42) + 1, cost += w == (int64_t)kExtGlyph + 1;
  }
  CHECK(atk == 1 && cost == 1, "modifier: the weapon's index, and the extension item's whole id");
  ev_stage_end();
  bhfork::g_item_ext_byte = nullptr;
  g_calls.clear(), g_preloads.clear();
  values_wasm("pass", "pass: 1 1 1 1 1 0 1 1 1 1", false);
  CHECK(equip_calls(0x1000, 13, (int)kExtGlyph) == 1 && calls_of(GF_SKILL_POWER, 0, 3, 1, 101) == 1 && count(GF_ADD_MASTERY) == 2 &&
            !g_preloads.empty() && g_preloads.back() == std::make_pair(3u, 101u),
        "pass wasm: the game's calls get the same numbers");
  values_wasm("equip-number", "hod.equip: an item is a value of the import item, not a number", true);
  values_wasm("owned-number", "hod.owned: an item is a value of the import item, not a number", true);
  values_wasm("claim-number", "hod.claim_skill: an item is a value of the import item, not a number", true);
  values_wasm("cast-number", "hod.cast_skill: an item is a value of the import item, not a number", true);
  values_wasm("modifier-number", "hod.modifier: an item is a value of the import item, not a number", true);
  values_wasm("value-number", "hod.menu_value: a character is a value of the import character_value, not a number", true);
  values_wasm("seat", "hod.get_num: seat is a number of this start", true);
}
