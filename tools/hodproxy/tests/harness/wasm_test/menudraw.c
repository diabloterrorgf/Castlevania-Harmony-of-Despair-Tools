// hod.menu_draw / hod.menu_draw_clear from WebAssembly: test_bh_game_menudraw.inc's test_menudraw_wasm. hod_init:
// sprite S; rows "y" and "z" on select, then menu_draw_clear(-1) (2); menu_draw(select, "", S, frame 1 at (30, 40))
// (the default name "1"); menu_draw(select, "gem", S, frame 2, add + flip, tint 0x00FF00, scale 2, opacity 0.5,
// palette 2, depth 3); menu_draw(select, "x", ...) then withdrawn (sprite -1); menu_draw(equip, "e", frame 0 at
// (7, 8)) (part 2). Logs "mdraw: <r1> <r2> <r3> <r4> <cleared> <r5>". Player 0's 1st after_update: menu_draw on screen 7 (select-confirm) traps.
#define IMP(n) __attribute__((import_module("hod"), import_name(n)))
#define EXP(n) __attribute__((export_name(n)))
IMP("on") int hod_on(const char* name, int len, int fn, int order);
IMP("log") void hod_log(int level, const char* p, int len);
IMP("get_num") double hod_get_num(int p, const char* name, int len);
IMP("sprite") int hod_sprite(const char* p, int len);
IMP("menu_draw") int hod_menu_draw(int screen, const char* name, int name_len, int sprite, int frame, double x, double y,
                                   int flags, int tint, double sx, double sy, double angle, double opacity, int palette,
                                   double depth);
IMP("menu_draw_clear") int hod_menu_draw_clear(int screen);
static int g_s;
static void on_update(int p, double dt) {
  (void)dt;
  if (hod_get_num(p, "index", 5) != 0) return;
  hod_menu_draw(7, 0, 0, g_s, 0, 0, 0, 0, 0xFFFFFF, 1, 1, 0, 1, -1, 0);
}
static const char kPath[] = "data/opd/skill/mdx/p_mdx00.opd";
EXP("hod_init") void hod_init(void) {
  char m[24] = "mdraw: a b c d e f";
  g_s = hod_sprite(kPath, sizeof kPath - 1);
  hod_menu_draw(0, "y", 1, g_s, 0, 0, 0, 0, 0xFFFFFF, 1, 1, 0, 1, -1, 0);
  hod_menu_draw(0, "z", 1, g_s, 0, 0, 0, 0, 0xFFFFFF, 1, 1, 0, 1, -1, 0);
  m[15] = (char)('0' + hod_menu_draw_clear(-1));
  m[7] = (char)('0' + hod_menu_draw(0, 0, 0, g_s, 1, 30, 40, 0, 0xFFFFFF, 1, 1, 0, 1, -1, 0));
  m[9] = (char)('0' + hod_menu_draw(0, "gem", 3, g_s, 2, 0, 0, 3, 0x00FF00, 2, 1, 0, 0.5, 2, 3));
  m[11] = (char)('0' + hod_menu_draw(0, "x", 1, g_s, 0, 0, 0, 0, 0xFFFFFF, 1, 1, 0, 1, -1, 0));
  m[13] = (char)('0' + hod_menu_draw(0, "x", 1, -1, 0, 0, 0, 0, 0, 1, 1, 0, 1, -1, 0));
  m[17] = (char)('0' + hod_menu_draw(1, "e", 1, g_s, 0, 7, 8, 0, 0xFFFFFF, 1, 1, 0, 1, -1, 0));   // (part 2: equip)
  hod_log(1, m, 18);
  hod_on("after_update", 12, (int)(unsigned long)on_update, 0);
}
