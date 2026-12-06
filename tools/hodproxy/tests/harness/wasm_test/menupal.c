// hod.menu_palette from WebAssembly: test_bh_char_menupal.inc's test_menupal_wasm (a mod with one host character "w").
// hod_init: menu_palette(0, 33) (the only character), menu_palette(5, 9, "w"), menu_palette(6, 10) then
// menu_palette(6, -1) (withdrawn); logs "menupal: <r1> <r2> <r3>". Exports: set_row_255 (costume 7 -> 255),
// bad_costume (8: traps), bad_row (256: traps), bad_name ("x": traps).
#define IMP(n) __attribute__((import_module("hod"), import_name(n)))
#define EXP(n) __attribute__((export_name(n)))
IMP("log") void hod_log(int level, const char* p, int len);
IMP("menu_palette") int hod_menu_palette(int costume, int row, const char* character, int len);
EXP("hod_init") void hod_init(void) {
  char m[20] = "menupal: x y z";
  m[9] = (char)('0' + hod_menu_palette(0, 33, 0, 0));
  m[11] = (char)('0' + hod_menu_palette(5, 9, "w", 1));
  hod_menu_palette(6, 10, 0, 0);
  m[13] = (char)('0' + hod_menu_palette(6, -1, 0, 0));
  hod_log(1, m, 14);
}
EXP("set_row_255") int set_row_255(void) { return hod_menu_palette(7, 255, 0, 0); }
EXP("bad_costume") int bad_costume(void) { return hod_menu_palette(8, 1, 0, 0); }
EXP("bad_row") int bad_row(void) { return hod_menu_palette(0, 256, 0, 0); }
EXP("bad_name") int bad_name(void) { return hod_menu_palette(0, 1, "x", 1); }
