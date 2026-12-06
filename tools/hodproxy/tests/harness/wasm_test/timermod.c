// The timer imports' test module (test_bh_timers.cpp): clang --target=wasm32 -mcpu=mvp -nostdlib
#define IMP(n) __attribute__((import_module("hod"), import_name(n)))
#define EXP(n) __attribute__((export_name(n)))

IMP("after") int hod_after(double s, int fn);
IMP("every") int hod_every(double s, int fn);
IMP("cancel") int hod_cancel(int id);

typedef void (*TimerFn)(int);
static volatile int g_count, g_last, g_self;

static void cb(int id) {
  g_count++;
  g_last = id;
}
static void self_cancel(int id) {
  g_count++;
  if (g_count >= 3) hod_cancel(id);
}
static void boom(int id) {
  (void)id;
  __builtin_trap();
}
static int bad_sig(int a, int b) { return a + b; }

static int idx(TimerFn f) { return (int)(unsigned long)f; }

EXP("count") int count(void) { return g_count; }
EXP("last") int last(void) { return g_last; }
EXP("reset") void reset(void) { g_count = 0; }
EXP("after_cb") int after_cb(int sixtieths) { return hod_after(sixtieths / 60.0, idx(cb)); }
EXP("every_cb") int every_cb(int sixtieths) { return hod_every(sixtieths / 60.0, idx(cb)); }
EXP("every_self") int every_self(void) { return hod_every(1.0 / 60.0, idx(self_cancel)); }
EXP("after_boom") int after_boom(void) { return hod_after(1.0 / 60.0, idx(boom)); }
EXP("after_bad_sig") int after_bad_sig(void) { return hod_after(1.0 / 60.0, (int)(unsigned long)bad_sig); }
EXP("after_bad_index") int after_bad_index(void) { return hod_after(1.0 / 60.0, 9999); }
EXP("after_too_soon") int after_too_soon(void) { return hod_after(0.001, idx(cb)); }
EXP("cancel") int cancel(int id) { return hod_cancel(id); }
EXP("hod_init") void hod_init(void) { g_self = hod_after(1.0, idx(cb)); }
EXP("init_id") int init_id(void) { return g_self; }
