// hod.menu_text (DSS G7) from WebAssembly: test_bh_game_menutext.inc's test_menutext_wasm. hod_init sets martial.13 =
// "W{attack}" and martial.14 = "x", withdraws martial.14 (text_len -1), logs "menu_text: <r1> <r2> <r3>"; its menu
// handler calls a bad slot (traps: the mod goes off).
#define IMP(n) __attribute__((import_module("hod"), import_name(n)))
#define EXP(n) __attribute__((export_name(n)))

IMP("on") int hod_on(const char* name, int len, int fn, int order);
IMP("log") void hod_log(int level, const char* p, int len);
IMP("menu_text") int hod_menu_text(const char* slot, int slot_len, const char* text, int text_len);

static void on_menu(int screen, int who) {
  (void)screen, (void)who;
  hod_menu_text("martial.99", 10, "x", 1);
}

EXP("hod_init") void hod_init(void) {
  char m[20] = "menu_text: x y z";
  m[11] = (char)('0' + hod_menu_text("martial.13", 10, "W{attack}", 9));
  m[13] = (char)('0' + hod_menu_text("martial.14", 10, "x", 1));
  m[15] = (char)('0' + hod_menu_text("martial.14", 10, 0, -1));
  hod_log(1, m, 16);
  hod_on("menu", 4, (int)(unsigned long)on_menu, 0);
}
