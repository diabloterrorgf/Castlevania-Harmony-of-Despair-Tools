// Script values from WebAssembly: an api 2 module's calls (test_bh_values_calls.inc values_wasm). The mod's own item named
// "case-<x>" picks the case, run once in player 0's 2nd after_update; player 1's keeps its handle. A bad argument traps.
#define IMP(n) __attribute__((import_module("hod"), import_name(n)))
#define EXP(n) __attribute__((export_name(n)))
#define S(s) s, sizeof s - 1

IMP("on") int hod_on(const char* name, int len, int fn, int order);
IMP("log") void hod_log(int level, const char* p, int len);
IMP("get_num") double hod_get_num(int p, const char* name, int len);
IMP("item") int hod_item(const char* name, int len);
IMP("character_value") int hod_character(const char* name, int len);
IMP("value_str") int hod_value_str(int v, const char* field, int len, char* dst, int cap);
IMP("modify_item") int hod_modify_item(int p, int item, int zero, int change);
IMP("saved_equip") int hod_saved_equip(int character, int slot);
IMP("mastery") int hod_mastery(int p, int character, int item, int zero);
IMP("text") int hod_text(const char* key, int len);
IMP("item_text") int hod_item_text(int item, int text);
IMP("item_name") int hod_item_name(int item, int text);
IMP("item_name_text") int hod_item_name_text(int item, const char* s, int len);
IMP("item_text_str") int hod_item_text_str(int item, const char* s, int len);
IMP("stage_uuid") int hod_stage_uuid(char* dst, int cap);
IMP("shot") int hod_shot(const char* name, int len);
IMP("shared_value") int hod_shared_value(const char* k, int len);
IMP("shared_set_value") int hod_shared_set_value(const char* k, int len, int v);
IMP("menu_footer") int hod_menu_footer(int item, int lv, int mp);
IMP("menu_text") int hod_menu_text(const char* item, int item_len, const char* text, int len);
IMP("equip") int hod_equip(int p, int slot, int item);
IMP("owned") int hod_owned(int p, int item, int zero);
IMP("add_mastery") int hod_add_mastery(int p, int item, int zero, int points);
IMP("skill_power") double hod_skill_power(int p, int item, int zero, int level);
IMP("preload_shot") int hod_preload_shot(int item, int zero);
IMP("claim_skill") int hod_claim_skill(int item, int zero, int result, double mp, int p, int order);
IMP("cast_skill") int hod_cast_skill(int p, int item, int zero, int level, double x, double y, int dir);
IMP("modifier") int hod_modifier(int p, int stat, int item, double add, double scale, double seconds, int order);
IMP("enemy_shot") int hod_enemy_shot(int e, int id, int category, double x, double y, double power, int attributes, int marker);
IMP("spawn_shot") int hod_spawn_shot(int s, int kind, int id, double x, double y, int dir, int level);
IMP("menu_value") int hod_menu_value(const char* s, int n, int mode, int value, int who);

static char g_line[200], *g_o;
static int g_updates, g_p1;
static void str(const char* s) { while (*s) *g_o++ = *s++; }
static void num(long long v) {
  char t[24];
  int n = 0;
  *g_o++ = ' ';
  if (v < 0) *g_o++ = '-', v = -v;
  do t[n++] = (char)('0' + v % 10), v /= 10; while (v);
  while (n) *g_o++ = t[--n];
}
static void start(const char* s) { g_o = g_line, str(s); }
static void end(void) { hod_log(1, g_line, (int)(g_o - g_line)); }
#define CASE(x) hod_item(S("case-" x))

static void run_case(int p) {
  const int far = hod_item(S("far")), shanoa = hod_character(S("game:character/shanoa"));
  if (CASE("pass")) {
    start("pass:");
    num(hod_equip(p, 13, far));
    num(hod_equip(p, 2, 0));
    num(hod_add_mastery(p, far, 0, 2));
    num(hod_skill_power(p, far, 0, 1) < 1e9);
    num(hod_preload_shot(far, 0) >= 0);
    num(hod_menu_value(S("str"), 0, 5, hod_character(S("cccccccc-0000-0000-0000-000000000500"))));
    num(hod_menu_value(S("str"), 0, 5, shanoa));
    num(hod_claim_skill(far, 0, 1, 0, 0, 0) != 0);
    num(hod_modifier(0, 18, far, 1, 1, 0, 0) != 0);
    num((int)hod_get_num(p, S("character")) == hod_character(S("cccccccc-0000-0000-0000-000000000007")));
    end();
    return;
  } else if (CASE("equip-number")) {
    hod_equip(p, 0, 66);
  } else if (CASE("owned-number")) {
    hod_owned(p, -1, 66);
  } else if (CASE("claim-number")) {
    hod_claim_skill(6, 101, 1, 0, 0, 0);
  } else if (CASE("cast-number")) {
    hod_cast_skill(p, 6, 101, 0, 0, 0, 1);
  } else if (CASE("modifier-number")) {
    hod_modifier(0, 6, 3, 1, 1, 0, 0);
  } else if (CASE("value-number")) {
    hod_menu_value(S("str"), 0, 5, 3);
  } else if (CASE("seat")) {
    hod_get_num(p, S("seat"));
  }
  if (CASE("modify")) {
    start("modify:");
    num(hod_modify_item(p, hod_item(S("ring")), 0, 2));
    num(hod_modify_item(p, hod_item(S("far")), 0, 3));
    num(hod_modify_item(p, hod_item(S("far")), 0, -1));
    num(hod_modify_item(g_p1, hod_item(S("ring")), 0, 1));
    end();
  } else if (CASE("modify-number")) {
    hod_modify_item(p, 4, 900, 1);
  } else if (CASE("modify-other")) {
    hod_modify_item(p, hod_item(S("game:weapon/confodere")), 0, 1);
  } else if (CASE("saved")) {
    const int v = hod_saved_equip(hod_character(S("game:character/shanoa")), 0);
    start("saved: ");
    const int n = hod_value_str(v, S("kind"), g_o, 32);
    if (n > 0 && v == hod_item(S("game:weapon/zz"))) g_o += n;
    num(hod_saved_equip(hod_character(S("game:character/shanoa")), 1));
    num(hod_saved_equip(hod_character(S("cccccccc-0000-0000-0000-000000000500")), 0));
    end();
  } else if (CASE("saved-number")) {
    hod_saved_equip(3, 0);
  } else if (CASE("mastery")) {
    start("mastery:");
    num(hod_mastery(p, 0, hod_item(S("game:subweapon/axe")), 0));
    num(hod_mastery(0, hod_character(S("game:character/shanoa")), hod_item(S("game:subweapon/axe")), 0));
    num(hod_mastery(p, 0, hod_item(S("far")), 0));
    num(hod_mastery(g_p1, 0, hod_item(S("far")), 0));
    end();
  } else if (CASE("mastery-number")) {
    hod_mastery(p, 0, 2, 3);
  } else if (CASE("mastery-who")) {
    hod_mastery(0, 3, hod_item(S("far")), 0);
  } else if (CASE("mastery-kind")) {
    hod_mastery(p, 0, hod_item(S("game:weapon/confodere")), 0);
  } else if (CASE("menu")) {
    static char far_name[100];
    char uuid[40];
    for (int i = 0; i < 100; i++) far_name[i] = 'w';
    const int far = hod_item(S("far")), n = hod_value_str(hod_item(S("aaaaaaaa-0000-0000-0000-000000c10003")), S("uuid"), uuid, 40);
    start("menu:");
    num(hod_item_text(far, hod_text(S("help.ring"))));
    num(hod_item_name(hod_item(S("ring")), hod_text(S("name.far"))));
    num(hod_item_name_text(far, far_name, 100));
    num(hod_menu_footer(far, 7, -1));
    num(hod_menu_text(uuid, n, S("wasm {attack}")));
    num(hod_menu_text(S("aaaaaaaa-0000-0000-0000-0000000008ad"), S("x")));
    num(hod_menu_text(S("aaaaaaaa-0000-0000-0000-0000000008ad"), 0, -1));
    num(hod_text(S("help.ring")));
    num(hod_text(S("nope")));
    end();
  } else if (CASE("menu-text-item")) {
    hod_item_text(1451, -1);
  } else if (CASE("menu-text-id")) {
    hod_item_text(hod_item(S("ring")), 65541);
  } else if (CASE("menu-name-item")) {
    hod_item_name(1451, -1);
  } else if (CASE("menu-name-id")) {
    hod_item_name(hod_item(S("ring")), (int)0xFFFE0008);   // (a text id's tag, but not one this mod was given)
  } else if (CASE("menu-string-item")) {
    hod_item_name_text(1451, S("x"));
  } else if (CASE("menu-string-bad")) {
    hod_item_name_text(hod_item(S("ring")), S("a\tb"));
  } else if (CASE("menu-footer-item")) {
    hod_menu_footer(1451, 1, 1);
  } else if (CASE("menu-art-name")) {
    hod_menu_text(S("martial.11"), S("x"));
  } else if (CASE("menu-art-kind")) {
    hod_menu_text(S("far"), S("x"));
  } else if (CASE("store")) {
    char uuid[40];
    const int far = hod_item(S("far")), hero = hod_character(S("cccccccc-0000-0000-0000-000000000777")), text = hod_text(S("help.ring"));
    start("store:");
    num(hod_stage_uuid(uuid, 40));
    num(uuid[35] == '2');
    num(hod_shared_set_value(S("i"), far) && hod_shared_value(S("i")) == far);
    num(hod_shared_set_value(S("c"), hero) && hod_shared_value(S("c")) == hero);
    num(hod_shared_set_value(S("t"), text) && hod_shared_value(S("t")) == text);
    num(hod_shared_value(S("none")) == 0);
    num(hod_item_text_str(hod_item(S("ring")), S("from wasm")));
    num(hod_shot(S("bolt")));
    num(hod_item_text_str(far, S("x")) && hod_item_text_str(far, 0, -1));
    end();
  } else if (CASE("shared-number")) {
    hod_shared_set_value(S("i"), 1451);
  } else if (CASE("text-str-item")) {
    hod_item_text_str(1451, S("x"));
  }
}

static void on_update(int p, double dt) {
  (void)dt;
  if (hod_get_num(p, "index", 5) != 0) g_p1 = p;
  else if (++g_updates == 2) run_case(p);
}

// The events (test_bh_values_events.inc): 1 where the argument is the value it should be
static int on_cast(int p, int item, int kind, int level) {
  (void)p;
  start("cast:");
  num(item == hod_item(S("far")) ? 1 : item), num(kind), num(level), end();
  return 0;
}
static void on_menu(int screen, int who) { start("menu:"), num(screen), num(who == hod_character(S("cccccccc-0000-0000-0000-000000000777"))), end(); }
static void on_equip(int p, int slot, int item) { (void)p, start("equip:"), num(slot), num(item == hod_item(S("far"))), end(); }

// The mod's own shots (test_bh_values_shots.inc): by name, at each think; `kept` is a value held over from the first one
static int kept;
static void on_think(int e, double dt) {
  (void)dt;
  const int far = hod_shot(S("far"));
  if (!kept) kept = far;
  start("think:");
  num((unsigned)far), num(kept == far), num((unsigned)hod_shot(S("slotted"))), num(hod_shot(S("nope"))), num(hod_shot(S("gone")));
  num(hod_enemy_shot(e, kept, 0, 1, 2, 1, 0, 0)), num(hod_enemy_shot(e, hod_shot(S("slotted")), 0, 1, 2, 1, 0, 0));
  num(hod_preload_shot(kept, 0)), num(hod_enemy_shot(e, 77, 11, 1, 2, 1, 0, 0));
  end();
}
static void on_shot_think(int s, double dt) {
  (void)dt;
  start("shot:"), num(hod_spawn_shot(s, hod_shot(S("far")), 0, 1, 2, 1, 0) != 0), end();
}
static void on_think_bad(int e, double dt) {
  (void)dt;
  if (CASE("shot-enemy")) hod_enemy_shot(e, 0x51000000, 0, 1, 2, 1, 0, 0);   // (declaration 0: the enemy line)
  if (CASE("shot-past")) hod_enemy_shot(e, 0x51FFFFFF, 0, 1, 2, 1, 0, 0);
  if (CASE("shot-key")) hod_enemy_shot(e, (int)0x80000007, 11, 1, 2, 1, 0, 0);
  if (CASE("shot-none")) hod_enemy_shot(e, -1, 11, 1, 2, 1, 0, 0);
}
static void on_shot_think_bad(int s, double dt) { (void)dt, hod_spawn_shot(s, hod_shot(S("soul")), 0, 1, 2, 1, 0); }

EXP("hod_init") void hod_init(void) {
  if (CASE("shots")) {
    hod_on(S("think"), (int)(unsigned long)on_think, 0);
    hod_on(S("shot_think"), (int)(unsigned long)on_shot_think, 0);
    return;
  }
  if (CASE("shot-enemy") || CASE("shot-past") || CASE("shot-key") || CASE("shot-none") || CASE("shot-soul")) {
    hod_on(S("think"), (int)(unsigned long)on_think_bad, 0);
    hod_on(S("shot_think"), (int)(unsigned long)on_shot_think_bad, 0);
    return;
  }
  if (CASE("events")) {
    hod_on(S("cast"), (int)(unsigned long)on_cast, 0);
    hod_on(S("menu"), (int)(unsigned long)on_menu, 0);
    hod_on(S("equip"), (int)(unsigned long)on_equip, 0);
    return;
  }
  hod_on("after_update", 12, (int)(unsigned long)on_update, 0);
}
