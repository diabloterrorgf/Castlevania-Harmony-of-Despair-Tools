// v0.45 small calls from WebAssembly: test_bh_game_smallcalls.inc's test_smallcalls_wasm. Player 0's 1st after_update:
// h = sound_play("SE_LOOP"), sound_playing(h), stop_sound(h) twice, sound_playing(h), actors(2 enemies), preload_shot(8,
// 4), stop_sound(0); logs "wasm: <h?> <a> <b> <c> <d> <n> <pre> <z>". Its 2nd: stop_sound(its player handle) traps.
#define IMP(n) __attribute__((import_module("hod"), import_name(n)))
#define EXP(n) __attribute__((export_name(n)))
IMP("on") int hod_on(const char* name, int len, int fn, int order);
IMP("log") void hod_log(int level, const char* p, int len);
IMP("get_num") double hod_get_num(int p, const char* name, int len);
IMP("sound_play") int hod_sound_play(const char* cue, int n, double x, double y);
IMP("stop_sound") int hod_stop_sound(int h);
IMP("sound_playing") int hod_sound_playing(int h);
IMP("actors") int hod_actors(int kind, int* dst, int cap);
IMP("preload_shot") int hod_preload_shot(int category, int id);
static int step;
static char digit(int v) { return v < 0 ? '-' : v > 9 ? '+' : (char)('0' + v); }
static void on_update(int p, double dt) {
  (void)dt;
  if (hod_get_num(p, "index", 5) != 0) return;
  if (step++) {
    hod_stop_sound(p);   // (a player handle: traps)
    return;
  }
  int buf[96];
  int h = hod_sound_play("SE_LOOP", 7, 1.0, 2.0);
  int a = hod_sound_playing(h), b = hod_stop_sound(h), c = hod_stop_sound(h), d = hod_sound_playing(h);
  int n = hod_actors(2, buf, 96), pre = hod_preload_shot(8, 4), z = hod_stop_sound(0);
  char m[] = "wasm: x x x x x x x x";
  int v[8] = {h != 0, a, b, c, d, n, pre, z};
  for (int i = 0; i < 8; i++) m[6 + 2 * i] = digit(v[i]);
  hod_log(1, m, (int)sizeof m - 1);
}
EXP("hod_init") void hod_init(void) { hod_on("after_update", 12, (int)(unsigned long)on_update, 0); }
