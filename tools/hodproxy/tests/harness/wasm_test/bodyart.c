// The body sprite (Familiars G1), draw placement (G2) and the character field (G9) from WebAssembly: test_bh_game's
// test_body_wasm. Player 0's after_update: its body sprite value, its character and body frame (logged), a placed draw
// and placed quads of its body; at its 4th update a draw with list 7 (traps: the mod goes off).
#define IMP(n) __attribute__((import_module("hod"), import_name(n)))
#define EXP(n) __attribute__((export_name(n)))

IMP("on") int hod_on(const char* name, int len, int fn, int order);
IMP("log") void hod_log(int level, const char* p, int len);
IMP("get_num") double hod_get_num(int p, const char* name, int len);
IMP("body_sprite") int hod_body_sprite(int p);
IMP("sprite_ready") int hod_sprite_ready(int id);
IMP("draw_placed") int hod_draw_placed(int id, int frame, double x, double y, double sx, double sy, double angle,
                                       double opacity, int flags, int tint, double depth, int list);
IMP("draw_quads_placed") int hod_draw_quads_placed(int id, int frame, const void* verts, int n, int flags, double depth,
                                                   int list);
IMP("draw_palette") int hod_draw_palette(int id, int frame, double x, double y, double sx, double sy, double angle,
                                         double opacity, int flags, int tint, double depth, int list, int palette,
                                         const char* of, int of_len);
IMP("draw_pivot") int hod_draw_pivot(int id, int frame, double x, double y, double sx, double sy, double angle,
                                     double opacity, int flags, int tint, double depth, int list, int palette,
                                     const char* of, int of_len, int pivot_x, int pivot_y);   // (parity 2c)
IMP("draw_quads_palette") int hod_draw_quads_palette(int id, int frame, const void* verts, int n, int flags,
                                                     double depth, int list, int palette, const char* of, int of_len);

static int slen(const char* s) { int n = 0; while (s[n]) n++; return n; }
static double get(int p, const char* f) { return hod_get_num(p, f, slen(f)); }
static char* put_int(char* o, long long v) {
  char t[24];
  int n = 0;
  if (v < 0) *o++ = '-', v = -v;
  do t[n++] = (char)('0' + v % 10), v /= 10; while (v);
  while (n) *o++ = t[--n];
  return o;
}
static char* put_str(char* o, const char* s) { while (*s) *o++ = *s++; return o; }

struct Vert { float x, y, u, v; unsigned color; };
static struct Vert g_v[4] = {{0, 0, 0, 0, 0xFFFFFFFFu}, {8, 0, 1, 0, 0xFFFFFFFFu}, {8, 8, 1, 1, 0xFFFFFFFFu}, {0, 8, 0, 1, 0xFFFFFFFFu}};
static int g_updates, g_body;

static void on_update(int p, double dt) {
  (void)dt;
  if (get(p, "index") != 0) return;
  g_updates++;
  int b = hod_body_sprite(p);
  g_body = b;
  char m[128], *o = m;
  o = put_str(o, "bodyart: body ");
  o = put_int(o, b);
  o = put_str(o, " character ");
  o = put_int(o, (long long)get(p, "character"));
  o = put_str(o, " frame ");
  o = put_int(o, (long long)get(p, "body.frame"));
  o = put_str(o, " ready ");
  o = put_int(o, hod_sprite_ready(b));
  o = put_str(o, " draws ");
  o = put_int(o, hod_draw_placed(b, 300, 1, 2, 1, 1, 0, 1, 0, 0xFFFFFF, 40000, 5));
  o = put_int(o, hod_draw_quads_placed(b, 12, g_v, 4, 0, __builtin_nan(""), -1));
  o = put_int(o, hod_draw_palette(b, 301, 3, 4, 1, 1, 0, 1, 0, 0xFFFFFF, __builtin_nan(""), -1, 1, "p_wpf0", 6));
  o = put_int(o, hod_draw_quads_palette(b, 13, g_v, 4, 0, __builtin_nan(""), -1, 3, 0, 0));
  o = put_int(o, hod_draw_pivot(b, 302, 5, 6, 1, 1, 0, 1, 0, 0xFFFFFF, __builtin_nan(""), -1, -1, 0, 0, 3, -4));
  hod_log(1, m, (int)(o - m));
  if (g_updates == 4) hod_draw_placed(b, 0, 0, 0, 1, 1, 0, 1, 0, 0, 0, 7);
}

EXP("hod_init") void hod_init(void) { hod_on("after_update", 12, (int)(unsigned long)on_update, 0); }
// (parity 2c: a pivot out of -4096..4096 traps)
EXP("pivot_bad") int pivot_bad(void) {
  return hod_draw_pivot(g_body, 302, 0, 0, 1, 1, 0, 1, 0, 0, __builtin_nan(""), -1, -1, 0, 0, 4097, 0);
}
