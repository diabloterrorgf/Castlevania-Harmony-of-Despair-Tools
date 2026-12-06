// hod.solid_box / solid_clear / cell from WebAssembly: test_bh_game_solid.inc's test_solid_wasm. Player 0's 1st
// after_update logs "solid: <box> <cell> <clear all> <the player's box> <a stale owner's box>"; the 2nd: ticks 0 traps.
#define IMP(n) __attribute__((import_module("hod"), import_name(n)))
#define EXP(n) __attribute__((export_name(n)))
IMP("on") int hod_on(const char* name, int len, int fn, int order);
IMP("log") void hod_log(int level, const char* p, int len);
IMP("get_num") double hod_get_num(int p, const char* name, int len);
IMP("solid_box") int hod_solid_box(int owner, double x0, double y0, double x1, double y1, int ticks);
IMP("solid_clear") int hod_solid_clear(int owner, double x0, double y0, double x1, double y1);
IMP("cell") int hod_cell(double x, double y);
static int g_n;
static int put(char* b, int at, int v) {
  char t[12];
  int n = 0;
  if (v < 0) b[at++] = '-', v = -v;
  do t[n++] = (char)('0' + v % 10), v /= 10;
  while (v);
  while (n) b[at++] = t[--n];
  return at;
}
static void on_update(int p, double dt) {
  (void)dt;
  if (hod_get_num(p, "index", 5) != 0) return;
  g_n++;
  if (g_n == 1) {
    int v[5];
    v[0] = hod_solid_box(0, 32, 48, 48, 64, 5);
    v[1] = hod_cell(40, 50);
    v[2] = hod_solid_clear(0, __builtin_nan(""), 0, 0, 0);
    v[3] = hod_solid_box(p, 32, 64, 48, 80, 100);
    v[4] = hod_solid_box(0x7FFF0001, 0, 0, 16, 16, 5);
    char m[64] = "solid:";
    int at = 6;
    for (int i = 0; i < 5; i++) m[at++] = ' ', at = put(m, at, v[i]);
    hod_log(1, m, at);
  } else if (g_n == 2) {
    hod_solid_box(0, 0, 0, 16, 16, 0);
  }
}
EXP("hod_init") void hod_init(void) { hod_on("after_update", 12, (int)(unsigned long)on_update, 0); }
