// hod.hurtbox from WebAssembly: test_bh_game_hurtbox.inc's test_hurtbox_wasm. Player 0's 1st after_update: a replace
// box {-12, -60, 12, -1} with a crouch box, then a grow box {-3, 0, 3, 0} without one (NaN); logs "hurtbox: <a> <b>"
// (1 = a handle); 2nd: withdraws the grow box twice, logs "withdraw: <r1> <r2>"; 3rd: an inverted box traps.
#define IMP(n) __attribute__((import_module("hod"), import_name(n)))
#define EXP(n) __attribute__((export_name(n)))
IMP("on") int hod_on(const char* name, int len, int fn, int order);
IMP("log") void hod_log(int level, const char* p, int len);
IMP("get_num") double hod_get_num(int p, const char* name, int len);
IMP("hurtbox") int hod_hurtbox(int p, int mode, double l, double t, double r, double b, double cl, double ct, double cr,
                               double cb);
IMP("withdraw") int hod_withdraw(int h);
static int g_n, g_grow, g_old;
static void on_update(int p, double dt) {
  (void)dt;
  if (hod_get_num(p, "index", 5) != 0) return;
  g_n++;
  if (g_n == 1) {
    g_old = p;
    double nan = __builtin_nan("");
    int a = hod_hurtbox(p, 0, -12, -60, 12, -1, -4, -16, 4, -1);
    g_grow = hod_hurtbox(p, 1, -3, 0, 3, 0, nan, nan, nan, nan);
    char m[16] = "hurtbox: x y";
    m[9] = (char)('0' + (a != 0));
    m[11] = (char)('0' + (g_grow != 0));
    hod_log(1, m, 12);
  } else if (g_n == 2) {
    char m[16] = "withdraw: x y";
    m[10] = (char)('0' + hod_withdraw(g_grow));
    m[12] = (char)('0' + hod_withdraw(g_grow));
    hod_log(1, m, 13);
  } else if (g_n == 3) {   // (another stage: the player of the last one)
    char m[16] = "gone: x";
    m[6] = (char)('0' + (hod_hurtbox(g_old, 0, -12, -60, 12, -1, -4, -16, 4, -1) != 0));
    hod_log(1, m, 7);
  } else if (g_n == 4) {
    hod_hurtbox(p, 0, 12, -60, -12, -1, 0, 0, 0, 0);
  }
}
EXP("hod_init") void hod_init(void) { hod_on("after_update", 12, (int)(unsigned long)on_update, 0); }
