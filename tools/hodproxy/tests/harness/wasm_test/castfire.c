// cast_fire from WebAssembly (test_bh_castfire): a v(iiiiFFi) handler keeps its arguments; bad_on registers one with
// the cast event's signature (must trap).
#define IMP(n) __attribute__((import_module("hod"), import_name(n)))
#define EXP(n) __attribute__((export_name(n)))

IMP("on") int hod_on(const char* name, int len, int fn, int order);

static int g_n, g_p, g_kind, g_index, g_level, g_dir;
static double g_x, g_y;

static void on_fire(int p, int kind, int index, int level, double x, double y, int dir) {
  g_n++, g_p = p, g_kind = kind, g_index = index, g_level = level, g_x = x, g_y = y, g_dir = dir;
}
static int on_cast_shape(int p, int kind, int index, int level) { return p + kind + index + level; }

EXP("hod_init") void hod_init(void) { hod_on("cast_fire", 9, (int)(unsigned long)on_fire, 0); }
EXP("bad_on") int bad_on(void) { return hod_on("cast_fire", 9, (int)(unsigned long)on_cast_shape, 0); }
EXP("fires") int fires(void) { return g_n; }
EXP("fire_p") int fire_p(void) { return g_p; }
EXP("fire_kind") int fire_kind(void) { return g_kind; }
EXP("fire_index") int fire_index(void) { return g_index; }
EXP("fire_level") int fire_level(void) { return g_level; }
EXP("fire_x4") int fire_x4(void) { return (int)(g_x * 4); }
EXP("fire_y4") int fire_y4(void) { return (int)(g_y * 4); }
EXP("fire_dir") int fire_dir(void) { return g_dir; }
