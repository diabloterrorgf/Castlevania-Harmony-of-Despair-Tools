// Step 3 of script values, the menu calls in their api 2 form: hod.item_text, hod.item_name, hod.menu_footer,
// hod.menu_text and hod.text (test_bh_values_calls.inc includes this and runs test_values_menu_calls). The game side
// (features.h) has its own test: test_bh_fields_golden.cpp, its OpenHoD form.

static const char kTextMod[] = "bbbbbbbb-1111-2222-3333-444444444444";
static uint32_t f_text_key_id(const char* mod, const char* key, size_t n) {   // (two keys of that mod)
  if (strcmp(mod, kTextMod)) return 0;
  return std::string(key, n) == "help.ring" ? 0xFFFE0007u : std::string(key, n) == "name.far" ? 0xFFFEFFFFu : 0;
}
static const char kMenuUuidLine[] = "uuid bbbbbbbb111122223333444444444444\n";
// What the game is told for an item: "id <text id>", the own text in quotes, or "-"
static std::string menu_label(uint8_t kind, uint32_t item, size_t room = 0x10000) {
  uint32_t id = 0;
  if (kind == MI_NAME) {
    if (!menu_item_name(item, &id)) return "-";
  } else {
    int32_t a = 0, b = 0;
    if (!menu_item_get(kind, item, &a, &b)) return "-";
    id = (uint32_t)a;
  }
  std::string s;
  if ((id & 0xFFFF0000u) == kNameTextBase && menu_own_text(id & 0xFFFF, room, &s)) return "'" + s + "'";
  char t[24];
  snprintf(t, sizeof t, "id %X", id);
  return t;
}
static std::string menu_footer_of(uint32_t item) {
  int32_t a = 0, b = 0;
  return menu_item_get(MI_FOOTER, item, &a, &b) ? std::to_string(a) + " " + std::to_string(b) : "-";
}
static std::string menu_art_text(uint32_t item) {
  char t[kMenuTextBytes + 1];
  return menu_martial_text((int)(item - 0x8AD), 'X', t) ? t : "-";
}
static void menu_mod(const char* id, const char* head, const std::string& lua) {
  const std::string d = mod_dir(id);
  write_text(d + "\\behaviour.txt", std::string(head) + "lua main\ndata items\n");
  write_text(d + "\\items.json", own_items("\"kick\": {\"kind\": \"martial\", \"type\": 12, \"index\": 0, \"id\": 2221, \"cast\": 8},\n"));
  write_text(d + "\\main.lua", std::string(kT) + lua);
}

static const char kMenuLua[] = R"LUA(
local I = "aaaaaaaa-0000-0000-0000-"
local help, far = hod.text("help.ring"), hod.text("name.far")
T("hod.text", help ~= nil and far ~= nil and help ~= far and help == hod.text("help.ring"))
T("no such key is nil", hod.text("nope") == nil and hod.text("") == nil)
T("a text has no fields", help.name == nil and help.official == nil and hod.exists(help) == true)
E("hod.get of a text", "unknown field 'uuid' of text", hod.get, help, "uuid")
E("a key is a string", "must be a key of the mod's text_keys, not a number (got 7)", hod.text, 7)
E("a text is no item", "not a text", hod.item, help)

T("text: a name", hod.item_text("ring", "Opens the gate.\nOnce.") == true)
T("text: a value and a key", hod.item_text(hod.item("far"), help) == true)
T("text: a UUID", hod.item_text(I .. "000000000042", string.rep("long ", 400)) == true)
T("text: the game's", hod.item_text("game:weapon/zz", "x") == true and hod.item_text("game:weapon/zz", nil) == true)
E("text: a bare item", "hod.item_text: an item is a value or a name, not a number (got 1451). Use hod.item", hod.item_text, 1451, "x")
E("text: a bare text id", "hod.item_text: a text is a string or what hod.text(\"<key>\") gives, not a number (got 65541)", hod.item_text, "ring", 65541)
E("text: a table", "not a table", hod.item_text, "ring", {})
E("text: an item as the text", "not a item value", hod.item_text, "ring", hod.item("far"))
E("text: a character", "not a character value", hod.item_text, hod.character("game:character/shanoa"), "x")
E("text: no such name", "no item named \"nope\"", hod.item_text, "nope", "x")
E("text: empty", "one character or more", hod.item_text, "ring", "")
E("text: a control character", "no control character", hod.item_text, "ring", "a\tb")
E("text: half a character", "UTF-8", hod.item_text, "ring", "caf\195")

T("name: a name", hod.item_name("ring", "Anneau doré") == true)
T("name: a value and a key", hod.item_name(hod.item("far"), far) == true)
T("name: a UUID", hod.item_name(I .. "000000000042", string.rep("n", 200)) == true)
T("name: the game's", hod.item_name("game:weapon/zz", "x") == true and hod.item_name("game:weapon/zz") == true)
E("name: a bare item", "hod.item_name: an item is a value or a name, not a number (got 1451). Use hod.item", hod.item_name, 1451, "x")
E("name: a bare text id", "hod.item_name: a text is a string or what hod.text(\"<key>\") gives, not a number (got 5)", hod.item_name, "ring", 5)

T("footer: a name", hod.menu_footer("ring", 3, 25) == true)
T("footer: a value", hod.menu_footer(hod.item("far"), nil, 99999) == true)
T("footer: a UUID", hod.menu_footer(I .. "000000000042", 1) == true)
T("footer: the game's", hod.menu_footer("game:weapon/zz", 1, 1) == true and hod.menu_footer("game:weapon/zz") == true)
E("footer: a bare number", "hod.menu_footer: an item is a value or a name, not a number (got 1451). Use hod.item", hod.menu_footer, 1451, 1, 1)
E("footer: lv", "lv and mp must be whole numbers 0-99999 or nil", hod.menu_footer, "ring", 100000, 1)

T("art: a name", hod.menu_text("kick", "345{attack}") == true)
T("art: a value past 63", hod.menu_text(hod.item(I .. "00000000090f"), "past 63") == true)
T("art: an extension item", hod.menu_text(I .. "000000c10003", "extension") == true)
T("art: withdrawn", hod.menu_text(I .. "0000000008af", "x") == true and hod.menu_text(I .. "0000000008af", nil) == true)
E("art: a bare number", "hod.menu_text: an item is a value or a name, not a number (got 11). Use hod.item", hod.menu_text, 11, "x")
E("art: api 1's slot", "no item named \"martial.11\"", hod.menu_text, "martial.11", "x")
E("art: another kind", "hod.menu_text: the item must be a martial art", hod.menu_text, "far", "x")
E("art: too long", "at most 16 bytes", hod.menu_text, "kick", "0123456789abcdefg")
E("art: no string", "must be a string or nil", hod.menu_text, "kick", 5)
hod.on("stage_start", function() hod.item_text("ring", help) hod.item_name("ring", "Ring") hod.item_name("far", nil) end)
)LUA";
static const uint32_t kArt98 = 0x90F;   // (martial art index 98)

static void test_values_menu_calls() {
  g_text_key_id = &f_text_key_id;
  g_text_of_mod = [](const char* mod, uint32_t id) { return !strcmp(mod, kTextMod) && (id == 0xFFFE0007u || id == 0xFFFEFFFFu); };
  players_reset();
  menu_mod("vmenu", (std::string("api 2\n") + kMenuUuidLine).c_str(), kMenuLua);
  const std::string o = mod_dir("vmenu1");   // (api 1 beside it, first in load order: its rows lose, its errors stay)
  write_text(o + "\\behaviour.txt", "api 1\nlua main\n");
  write_text(o + "\\main.lua", std::string(kT) + R"LUA(
T("api 1's rows", hod.item_text(1451, 5) and hod.item_name(1451, "old") and hod.menu_footer(1451, 9) and hod.menu_text("martial.0", "old"))
T("api 1 alone", hod.item_name(1452, "Old Name") and hod.item_text(1452, 77) and hod.menu_text("martial.63", "art 63"))
E("api 1 past the stock items", "hod.item_text: item must be a whole number 0-8330", hod.item_text, 8331, 5)
E("api 1 string text", "text_id must be a whole number", hod.item_text, 1, "x")
E("api 1 art 64", "unknown slot 'martial.64'", hod.menu_text, "martial.64", "x")
T("api 1 has no hod.text", hod.text == nil)
)LUA");
  CHECK(run2("vmenu1,vmenu") == 2, "menu calls: both mods load");
  LoadedMod *m = find("vmenu"), *old = find("vmenu1");
  if (!m || !m->lua || !old || !old->lua || m->mod.off.load()) return (void)printf("%s\n", g_log.c_str());
  script_results(m, "menu calls", 40);
  script_results(old, "menu calls, api 1", 6);
  CHECK(has("hod.text: no text_keys entry \"nope\" this start"), "hod.text: a key it hasn't is logged");

  CHECK(menu_label(MI_TEXT, 1451) == "'Opens the gate.\nOnce.'", "item_text: the later mod's string");
  CHECK(menu_label(MI_TEXT, kExtGlyph) == "id FFFE0007" && menu_label(MI_NAME, kExtGlyph) == "id FFFEFFFF",
        "item_text, item_name: an extension item's row holds the text key's id");
  CHECK(menu_label(MI_TEXT, 0x42).size() == 2002 && menu_label(MI_NAME, 0x42).size() == 202, "item_text, item_name: no cap on the length");
  CHECK(menu_label(MI_TEXT, 0x43) == "-" && menu_label(MI_NAME, 0x43) == "-" && menu_footer_of(0x43) == "-", "menu calls: nil withdraws");
  CHECK(menu_label(MI_NAME, 1451) == "'Anneau dor\xC3\xA9'" && menu_label(MI_NAME, 1451, 12) == "'Anneau dor'" &&
            menu_label(MI_NAME, 1451, 13) == "'Anneau dor\xC3\xA9'" && menu_label(MI_NAME, 1451, 1) == "''",
        "item_name: cut at a whole character to the caller's buffer");
  CHECK(menu_label(MI_TEXT, kExtGlyph & 0xFFFF) == "-" && menu_label(MI_NAME, 0xFFFFFFFFu) == "-", "menu calls: the whole id is compared");
  CHECK(menu_footer_of(1451) == "3 25" && menu_footer_of(kExtGlyph) == "-1 99999" && menu_footer_of(0x42) == "1 -1", "menu_footer: the rows");
  CHECK(menu_art_text(0x8A5) == "-" && menu_art_text(kArt98) == "past 63" && menu_art_text(kExtMartial) == "extension" &&
            menu_art_text(0x8AF) == "-",
        "menu_text: an art past 63, an extension art, a withdrawn one");
  CHECK(menu_art_text(0x8AD) == "345X", "menu_text: api 1's art 0 and the item of the same art are one row: the later mod's text");
  m->mod.off.store(true);
  CHECK(menu_label(MI_TEXT, 1451) == "id 5" && item_name_shown(1451) == "old" && menu_footer_of(1451) == "9 -1" &&
            menu_art_text(0x8AD) == "old" && menu_label(MI_NAME, kExtGlyph) == "-",
        "menu calls: the mod off: api 1's rows show");
  m->mod.off.store(false);
  CHECK(item_name_shown(1452) == "Old Name" && menu_label(MI_TEXT, 1452) == "id 4D" && menu_art_text(0x8AD + 63) == "art 63",
        "menu calls: an api 1 mod's rows as before");
  uint32_t was = 0;
  menu_item_name(1451, &was);
  ev_stage_enter(); ev_stage_start();
  uint32_t now = 0;
  std::string s;
  CHECK(menu_item_name(1451, &now) && now == was && menu_label(MI_NAME, 1451) == "'Ring'" && menu_label(MI_TEXT, 1451) == "id FFFE0007" &&
            menu_label(MI_NAME, kExtGlyph) == "-",
        "menu calls: changed in place, a string gives way to a key, nil withdraws an extension item's name");
  ev_stage_end();
  const Mod* gone = &m->mod;
  menu_items_drop(gone), menu_text_drop(gone);
  CHECK(!menu_own_text(was & 0xFFFF, 64, &s) && menu_art_text(kExtMartial) == "-", "menu calls: the rows go with the mod");

  // texts and rows count in the mod's 16 MB: item numbers have no end, so nothing else would stop them
  menu_mod("vmenu3", "api 2\n", R"LUA(
local big, I = string.rep("x", 60000), "aaaaaaaa-0000-0000-0000-"
local function item(n) return hod.item(I .. ("%012x"):format(n)) end
local n = 0
while n < 400 and hod.item_text(item(n + 1), big) do n = n + 1 end
T("texts stop at the mod's memory", n > 100 and n < 300)
T("a text that is there can still change", hod.item_text(item(1), "short") == true)
for i = 1, n do hod.item_text(item(i), nil) end
local again = 0
while again < 100 and hod.item_text(item(again + 1), big) do again = again + 1 end
T("what was withdrawn is free again", again == 100)
)LUA");
  CHECK(run2("vmenu3") == 1, "text memory: the mod loads");
  if (LoadedMod* n = find("vmenu3"); n && n->lua) {
    script_results(n, "text memory", 3);
    const size_t with = n->mod.mem.total.load();
    menu_items_drop(&n->mod);
    CHECK(with - n->mod.mem.total.load() > 100u * 60000 && n->mod.mem.total.load() < (4u << 20), "text memory: given back with the rows");
  }

  menu_mod("vmenu2", "api 2\n", R"LUA(
T("no uuid line: no text", hod.text("help.ring") == nil)
T("the call then leaves the game's own", hod.item_text("ring", hod.text("help.ring")) == true)
)LUA");
  CHECK(run2("vmenu2") == 1, "hod.text without a uuid line: the mod loads");
  if (LoadedMod* n = find("vmenu2"); n && n->lua) script_results(n, "hod.text", 2);
  CHECK(has("hod.text: no text: the mod has no UUID this start") && menu_label(MI_TEXT, 1451) == "-",
        "hod.text without a uuid line: logged, no row");

  // the WebAssembly twins (the rows stay until the next load: looked at after the run)
  g_menu_uuid = kMenuUuidLine;
  values_wasm("menu", "menu: 1 1 1 1 1 1 1 -131065 -1", false);
  CHECK(menu_label(MI_TEXT, kExtGlyph) == "id FFFE0007" && menu_label(MI_NAME, 1451) == "id FFFEFFFF" &&
            menu_label(MI_NAME, kExtGlyph).size() == 102 && menu_footer_of(kExtGlyph) == "7 -1" && menu_art_text(kExtMartial) == "wasm X" &&
            menu_art_text(0x8AD) == "-",
        "menu calls wasm: the rows");
  g_menu_uuid = "";
  values_wasm("menu-text-item", "hod.item_text: an item is a value of the import item, not a number", true);
  values_wasm("menu-text-id", "hod.item_text: a text is what the import text gives, or -1, not a number", true);
  values_wasm("menu-name-item", "hod.item_name: an item is a value of the import item, not a number", true);
  values_wasm("menu-name-id", "hod.item_name: a text is what the import text gives, or -1, not a number", true);
  values_wasm("menu-string-item", "hod.item_name_text: an item is a value of the import item, not a number", true);
  values_wasm("menu-string-bad", "hod.item_name_text: a name is one character or more, UTF-8", true);
  values_wasm("menu-footer-item", "hod.menu_footer: an item is a value of the import item, not a number", true);
  values_wasm("menu-art-name", "hod.menu_text: no item has that name", true);
  values_wasm("menu-art-kind", "hod.menu_text: the item must be a martial art", true);
  g_text_key_id = nullptr;
}
