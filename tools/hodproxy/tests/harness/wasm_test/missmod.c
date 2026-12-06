// on_miss from WebAssembly (test_bh_castfire test_wasm_miss; Lua/WASM parity 2d): a cast handler declared refuse, an
// item_use handler declared handled, a pickup handler declared native. Each answers native when it runs; set_trap
// makes the cast handler trap (its declared miss is then the answer). bad_* register what on_miss refuses (traps).
#define IMP(n) __attribute__((import_module("hod"), import_name(n)))
#define EXP(n) __attribute__((export_name(n)))

IMP("on_miss") int hod_on_miss(const char* name, int len, int fn, int order, int miss);

static int g_trap, g_casts, g_uses, g_picks;

static int on_cast(int p, int kind, int index, int level) {
  (void)p, (void)kind, (void)index, (void)level;
  g_casts++;
  if (g_trap) __builtin_trap();
  return 0;
}
static int on_use(int p, int kind, int index, int how) {
  (void)p, (void)kind, (void)index, (void)how;
  g_uses++;
  return 0;
}
static int on_pick(int p, int kind, int index, double x, double y, int src) {
  (void)p, (void)kind, (void)index, (void)x, (void)y, (void)src;
  g_picks++;
  return 0;
}
static void on_frame(int p, double dt) { (void)p, (void)dt; }

EXP("hod_init") void hod_init(void) {
  hod_on_miss("cast", 4, (int)(unsigned long)on_cast, 0, 2);       // (refuse)
  hod_on_miss("item_use", 8, (int)(unsigned long)on_use, 0, 1);    // (handled)
  hod_on_miss("pickup", 6, (int)(unsigned long)on_pick, 0, 0);     // (native: no miss entry)
}
EXP("set_trap") int set_trap(void) { return g_trap = 1; }
EXP("casts") int casts(void) { return g_casts; }
EXP("uses") int uses(void) { return g_uses; }
EXP("picks") int picks(void) { return g_picks; }
EXP("bad_event") int bad_event(void) { return hod_on_miss("frame", 5, (int)(unsigned long)on_frame, 0, 1); }
EXP("bad_value") int bad_value(void) { return hod_on_miss("cast", 4, (int)(unsigned long)on_cast, 0, 3); }
EXP("bad_sig") int bad_sig(void) { return hod_on_miss("cast", 4, (int)(unsigned long)on_frame, 0, 1); }
EXP("late") int late(void) { return hod_on_miss("cast", 4, (int)(unsigned long)on_cast, 0, 1); }
