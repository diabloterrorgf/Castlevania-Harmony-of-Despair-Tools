// A module with more registrations than one mod had (test_bh_manymods.cpp test_big_counts loads it 60 times in one mod):
// 20 frame handlers, 20 timers, a cast handler with a declared miss.
#define IMP(n) __attribute__((import_module("hod"), import_name(n)))
#define EXP(n) __attribute__((export_name(n)))
IMP("on") int hod_on(const char* name, int len, int fn, int order);
IMP("on_miss") int hod_on_miss(const char* name, int len, int fn, int order, int miss);
IMP("every") int hod_every(double s, int fn);
IMP("modifier") int hod_modifier(int p, int stat, int source, double add, double scale, double seconds, int order);
IMP("withdraw") int hod_withdraw(int h);
IMP("body_override_tint") int hod_body(int p, int palette, int hide, const int* pairs, int n, const char* name, int len, const int* colours, int nc, double period);
static int g_frames, g_ticks, g_casts;
static void on_frame(int p, double dt) { (void)p, (void)dt, g_frames++; }
static void on_timer(int id) { (void)id, g_ticks++; }
static int on_cast(int p, int kind, int index, int level) { (void)p, (void)kind, (void)index, (void)level, g_casts++; return 0; }
EXP("frames") int frames(void) { return g_frames; }
EXP("ticks") int ticks(void) { return g_ticks; }
EXP("casts") int casts(void) { return g_casts; }
// n timers more, then n pages of memory more: the pages before, or -1
EXP("timers_grow") int timers_grow(int n, int pages) {
  for (int i = 0; i < n; i++) hod_every(3600.0, (int)(unsigned long)on_timer);
  return __builtin_wasm_memory_grow(0, pages);
}
EXP("grow_timers") int grow_timers(int n, int pages) {
  int r = __builtin_wasm_memory_grow(0, pages);
  for (int i = 0; i < n; i++) hod_every(3600.0, (int)(unsigned long)on_timer);
  return r;
}
// +1 to a player's strength (the rule's handle), and its end
EXP("rule_make") int rule_make(int p, int stat) { return hod_modifier(p, stat, -1, 1, 1, 0, 0); }
EXP("rule_drop") int rule_drop(int h, int unused) { return (void)unused, hod_withdraw(h); }
// frames 0 to n - 1 drawn as 2,000 up, and nc colours, the last of them (nc - 1) << 8
EXP("body") int body(int p, int n) {
  static int pairs[2 * 500], colours[40];
  for (int i = 0; i < 500; i++) pairs[2 * i] = i, pairs[2 * i + 1] = 2000 + i;
  for (int i = 0; i < 40; i++) colours[i] = i << 8;
  return hod_body(p, -1, 0, pairs, n, 0, 0, colours, 40, 1.0);
}
EXP("hod_init") void hod_init(void) {
  for (int i = 0; i < 20; i++) hod_on("frame", 5, (int)(unsigned long)on_frame, i % 3), hod_every(1.0 / 60, (int)(unsigned long)on_timer);
  hod_on_miss("cast", 4, (int)(unsigned long)on_cast, 0, 0);
}
