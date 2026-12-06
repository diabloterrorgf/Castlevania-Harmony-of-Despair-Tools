// hod.item_text / hod.menu_footer / hod.input.suppress from WebAssembly: test_bh_game_menuitems.inc's
// test_menuitems_wasm. hod_init: item_text(0x7D3, 5), menu_footer(0x7D3, 1, -1), logs "items: <r1> <r2>"; player 0's
// 1st after_update: input_suppress(p, 0x10, 3), logs "suppress: <r>"; 2nd: menu_footer(1, 100000, 0) traps.
#define IMP(n) __attribute__((import_module("hod"), import_name(n)))
#define EXP(n) __attribute__((export_name(n)))
IMP("on") int hod_on(const char* name, int len, int fn, int order);
IMP("log") void hod_log(int level, const char* p, int len);
IMP("get_num") double hod_get_num(int p, const char* name, int len);
IMP("item_text") int hod_item_text(int item, int id);
IMP("menu_footer") int hod_menu_footer(int item, int lv, int mp);
IMP("input_suppress") int hod_input_suppress(int p, int mask, int reads);
static int g_n;
static void on_update(int p, double dt) {
  (void)dt;
  if (hod_get_num(p, "index", 5) != 0) return;
  g_n++;
  if (g_n == 1) {
    char m[16] = "suppress: x";
    m[10] = (char)('0' + hod_input_suppress(p, 0x10, 3));
    hod_log(1, m, 11);
  } else if (g_n == 2) {
    hod_menu_footer(1, 100000, 0);
  }
}
EXP("hod_init") void hod_init(void) {
  char m[16] = "items: x y";
  m[7] = (char)('0' + hod_item_text(0x7D3, 5));
  m[9] = (char)('0' + hod_menu_footer(0x7D3, 1, -1));
  hod_log(1, m, 10);
  hod_on("after_update", 12, (int)(unsigned long)on_update, 0);
}
