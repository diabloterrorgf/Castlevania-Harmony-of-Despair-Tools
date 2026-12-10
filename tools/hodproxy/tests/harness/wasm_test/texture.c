// assets.textures from WebAssembly (spec v0.52): test_bh_game's test_texture. hod_init asks texture("dot"); player
// 0's after_update logs the pair and draws quads of it; the export bad() asks an id that is not one (traps).
#define IMP(n) __attribute__((import_module("hod"), import_name(n)))
#define EXP(n) __attribute__((export_name(n)))

IMP("on") int hod_on(const char* name, int len, int fn, int order);
IMP("log") void hod_log(int level, const char* p, int len);
IMP("get_num") double hod_get_num(int p, const char* name, int len);
IMP("texture") int hod_texture(const char* id, int len, int* frame);
IMP("draw_quads") int hod_draw_quads(int id, int frame, const void* verts, int n, int flags);

struct Vert { float x, y, u, v; unsigned color; };
static struct Vert g_v[4] = {{0, 0, 0, 0, 0xFFFFFFFFu}, {8, 0, 1, 0, 0xFFFFFFFFu}, {8, 8, 1, 1, 0xFFFFFFFFu}, {0, 8, 0, 1, 0xFFFFFFFFu}};
static int g_id, g_frame;

static void on_update(int p, double dt) {
  (void)dt;
  if (hod_get_num(p, "index", 5) != 0) return;
  char m[] = "texture: s0 f0 q0";
  m[10] = (char)('0' + g_id);
  m[13] = (char)('0' + g_frame);
  m[16] = (char)('0' + hod_draw_quads(g_id, g_frame, g_v, 4, 0));
  hod_log(1, m, (int)sizeof m - 1);
}

EXP("hod_init") void hod_init(void) {
  g_id = hod_texture("dot", 3, &g_frame);
  hod_on("after_update", 12, (int)(unsigned long)on_update, 0);
}
EXP("bad") int bad(void) {
  int f;
  return hod_texture("nope", 4, &f);
}
