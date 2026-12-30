// hod.hurtbox's touch boxes from WebAssembly: test_bh_game_hurtbox.inc's test_hurtbox_touch_wasm. Player 0's 1st
// after_update: a touch box {-10, -40, 10, 0} (team 0 enemy, repeat 0.5); each hurtbox_touch logs
// "touch: <mine> <kind> <attacker>" (mine 1 = the box's handle, attacker 1 = one); 3rd: a bad team traps.
#define IMP(n) __attribute__((import_module("hod"), import_name(n)))
#define EXP(n) __attribute__((export_name(n)))
IMP("on") int hod_on(const char* name, int len, int fn, int order);
IMP("log") void hod_log(int level, const char* p, int len);
IMP("get_num") double hod_get_num(int p, const char* name, int len);
IMP("hurtbox_touch") int hod_hurtbox_touch(int p, double l, double t, double r, double b, int team, double rep);
static int g_n, g_box, g_old;
static void on_touch(int h, int attacker, int kind) {
  char m[16] = "touch: x y z";
  m[7] = (char)('0' + (h == g_box && h != 0));
  m[9] = (char)('0' + kind);
  m[11] = (char)('0' + (attacker != 0));
  hod_log(1, m, 12);
}
static void on_update(int p, double dt) {
  (void)dt;
  if (hod_get_num(p, "index", 5) != 0) return;
  g_n++;
  if (g_n == 1) g_old = p, g_box = hod_hurtbox_touch(p, -10, -40, 10, 0, 0, 0.5);
  else if (g_n == 3) {   // (another stage: the player of the last one)
    char m[16] = "gone: x";
    m[6] = (char)('0' + (hod_hurtbox_touch(g_old, -10, -40, 10, 0, 0, 0.5) != 0));
    hod_log(1, m, 7);
  } else if (g_n == 4) hod_hurtbox_touch(p, -10, -40, 10, 0, 7, 0.5);
}
EXP("hod_init") void hod_init(void) {
  hod_on("after_update", 12, (int)(unsigned long)on_update, 0);
  hod_on("hurtbox_touch", 13, (int)(unsigned long)on_touch, 0);
}
