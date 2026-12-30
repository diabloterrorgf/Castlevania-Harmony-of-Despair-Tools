// Enemy boxes (Familiars G3), owned copies (G5) and a strike with a target (G11) from WebAssembly: test_bh_game's
// test_boxes_wasm. Player 0's after_update: the boxes near it, two owned counts and a strike on the first box's enemy
// (logged; repeat keys 127 and 4: 0-127 since 2026-12-05); at its 3rd update enemy_boxes with max 65 (the older proxy traps: the mod goes off).
#define IMP(n) __attribute__((import_module("hod"), import_name(n)))
#define EXP(n) __attribute__((export_name(n)))

IMP("on") int hod_on(const char* name, int len, int fn, int order);
IMP("log") void hod_log(int level, const char* p, int len);
IMP("get_num") double hod_get_num(int p, const char* name, int len);
IMP("enemy_boxes") int hod_enemy_boxes(double x, double y, double hw, double hh, int enemy, double* dst, int max);
IMP("owned") int hod_owned(int p, int kind, int index);
IMP("strike_target") int hod_strike_target(int p, double x, double y, double hw, double hh, double power, int elements,
                                           double rep, int key, double life, int enemy, double min_y);
IMP("strike") int hod_strike(int p, double x, double y, double hw, double hh, double power, int elements, double rep,
                             int key, double life, int regions);
IMP("body_history") int hod_body_history(int p, int n, double* dst);

static char* put_int(char* o, long long v) {
  char t[24];
  int n = 0;
  if (v < 0) *o++ = '-', v = -v;
  do t[n++] = (char)('0' + v % 10), v /= 10; while (v);
  while (n) *o++ = t[--n];
  return o;
}
static char* put_str(char* o, const char* s) { while (*s) *o++ = *s++; return o; }
static double g_box[8 * 8];
static int g_updates;

static void on_update(int p, double dt) {
  (void)dt;
  if (hod_get_num(p, "index", 5) != 0) return;
  g_updates++;
  if (g_updates == 3) {
    hod_enemy_boxes(0, 0, 1, 1, 0, g_box, 65);
    return;
  }
  int n = hod_enemy_boxes(100, 200, 50, 40, 0, g_box, 8);
  char m[160], *o = m;
  o = put_str(o, "boxes: n ");
  o = put_int(o, n);
  o = put_str(o, " kind ");
  o = put_int(o, n ? (long long)g_box[5] : -1);
  o = put_int(o, n > 1 ? (long long)g_box[13] : -1);
  o = put_str(o, " guard ");
  o = put_int(o, n > 1 ? (long long)g_box[14] : -1);
  o = put_str(o, " part ");
  o = put_int(o, n ? (long long)g_box[7] : -1);
  o = put_str(o, " x0 ");
  o = put_int(o, n ? (long long)g_box[1] : -1);
  o = put_str(o, " only ");
  o = put_int(o, n > 1 ? hod_enemy_boxes(0, 0, 0, 0, (int)g_box[8], g_box + 16, 4) : -1);
  o = put_str(o, " owned ");
  o = put_int(o, hod_owned(p, -1, 77));
  o = put_str(o, " ");
  o = put_int(o, hod_owned(p, 9, 4));
  o = put_str(o, " ");
  o = put_int(o, hod_owned(p, -1, 78));
  o = put_str(o, " strike ");
  o = put_int(o, n ? hod_strike_target(p, 10, 20, 3, 4, 5, 0, 1, 127, 0.12, (int)g_box[0], -__builtin_inf()) != 0 : -1);
  o = put_str(o, " ally ");   // (DSS G5: a negative power is an ally strike)
  o = put_int(o, hod_strike(p, 10, 20, 3, 4, -7, 0, 1, 4, 0.12, 0) != 0);
  double hist[4] = {0, 0, 0, 0};   // (DSS G6: this update's x, y, frame (-1 unread), facing)
  o = put_str(o, " hist ");
  o = put_int(o, hod_body_history(p, 0, hist));
  for (int i = 0; i < 4; i++) o = put_str(o, " "), o = put_int(o, (long long)hist[i]);
  hod_log(1, m, (int)(o - m));
}

EXP("hod_init") void hod_init(void) { hod_on("after_update", 12, (int)(unsigned long)on_update, 0); }
