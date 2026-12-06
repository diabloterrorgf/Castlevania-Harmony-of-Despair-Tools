// hod.menu_value from WebAssembly: test_bh_game_menuvalue.inc's test_menuvalue_wasm. hod_init: menu_value("str", set
// 50, every character), ("str", add 5, character 2), ("atk", set 7, character 2), ("lck", set 9) then withdrawn;
// logs "values: <r1> <r2> <r3>" (r3 = the withdraw's); player 0's 1st after_update: menu_value("luck") traps.
#define IMP(n) __attribute__((import_module("hod"), import_name(n)))
#define EXP(n) __attribute__((export_name(n)))
IMP("on") int hod_on(const char* name, int len, int fn, int order);
IMP("log") void hod_log(int level, const char* p, int len);
IMP("get_num") double hod_get_num(int p, const char* name, int len);
IMP("menu_value") int hod_menu_value(const char* name, int len, int mode, int value, int character);
static void on_update(int p, double dt) {
  (void)dt;
  if (hod_get_num(p, "index", 5) != 0) return;
  hod_menu_value("luck", 4, 0, 1, 0);
}
EXP("hod_init") void hod_init(void) {
  char m[16] = "values: x y z";
  m[8] = (char)('0' + hod_menu_value("str", 3, 0, 50, 0));
  m[10] = (char)('0' + hod_menu_value("str", 3, 1, 5, 2));
  hod_menu_value("atk", 3, 0, 7, 2);
  hod_menu_value("lck", 3, 0, 9, 0);
  m[12] = (char)('0' + hod_menu_value("lck", 3, -1, 12345678, 0));
  hod_log(1, m, 13);
  hod_on("after_update", 12, (int)(unsigned long)on_update, 0);
}
