// The deferred tests' module (test_bh_deferred.cpp): clang --target=wasm32 -mcpu=mvp -nostdlib
#define IMP(n) __attribute__((import_module("hod"), import_name(n)))
#define EXP(n) __attribute__((export_name(n)))

IMP("on") int hod_on(const char* name, int len, int fn, int order);
IMP("deferred") int hod_deferred(int h);

static volatile int g_frames, g_spawns, g_def_frame;

static void on_frame(int player, double dt) {
  (void)player;
  (void)dt;
  g_frames++;
  g_def_frame = hod_deferred(0);
}
static void on_menu(int sc, int ch) {
  (void)sc;
  (void)ch;
  g_spawns++;
}

EXP("hod_init") void hod_init(void) {
  hod_on("frame", 5, (int)(unsigned long)on_frame, 0);
  hod_on("menu", 4, (int)(unsigned long)on_menu, 0);
}
EXP("frames") int frames(void) { return g_frames; }
EXP("menus") int menus(void) { return g_spawns; }
EXP("def_frame") int def_frame(void) { return g_def_frame; }
EXP("def_now") int def_now(void) { return hod_deferred(0); }
EXP("def_bad") int def_bad(void) { return hod_deferred(0x7FFF0005); }
