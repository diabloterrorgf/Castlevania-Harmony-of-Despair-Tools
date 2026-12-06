// hod.anchor from WebAssembly: test_bh_game_anchor.inc's test_anchor_wasm. Player 0's 1st after_update: anchor here
// (NaN x, y) for 1 s and at (40, 50) after; logs "anchor: <r1> <r2>"; 2nd: release (seconds 0); 3rd: x = inf traps.
#define IMP(n) __attribute__((import_module("hod"), import_name(n)))
#define EXP(n) __attribute__((export_name(n)))
IMP("on") int hod_on(const char* name, int len, int fn, int order);
IMP("log") void hod_log(int level, const char* p, int len);
IMP("get_num") double hod_get_num(int p, const char* name, int len);
IMP("anchor") int hod_anchor(int p, double x, double y, double s);
static int g_n;
static void on_update(int p, double dt) {
  (void)dt;
  if (hod_get_num(p, "index", 5) != 0) return;
  g_n++;
  if (g_n == 1) {
    char m[16] = "anchor: x y";
    m[8] = (char)('0' + hod_anchor(p, __builtin_nan(""), __builtin_nan(""), 1));
    m[10] = (char)('0' + hod_anchor(p, 40, 50, 1));
    hod_log(1, m, 11);
  } else if (g_n == 2) {
    hod_anchor(p, 0, 0, 0);
  } else if (g_n == 3) {
    hod_anchor(p, __builtin_inf(), 0, 1);
  }
}
EXP("hod_init") void hod_init(void) { hod_on("after_update", 12, (int)(unsigned long)on_update, 0); }
