// hod.debug.record from WebAssembly (test_bh_events.cpp test_record): the first input starts a recording of 2 updates
// of input events; each input reads hp. Built by build_events.cmd.
#define IMP(n) __attribute__((import_module("hod"), import_name(n)))
#define EXP(n) __attribute__((export_name(n)))
IMP("on") int hod_on(const char* name, int len, int fn, int order);
IMP("debug_record") int hod_debug_record(int p, const char* events, int len, int ticks);
IMP("get_num") double hod_get_num(int p, const char* name, int len);
IMP("answer") int hod_answer(const char* key, int len, double v);

static int started, rec_ok = -1, bad;
static void input(int p, int held, int pressed, int released) {
  (void)pressed, (void)released;
  if (!started) {
    started = 1;
    rec_ok = hod_debug_record(p, "input", 5, 2);
  }
  hod_get_num(p, "hp", 2);
  if (held == 32) hod_answer("buttons", 7, 0);
}
EXP("hod_init") void hod_init(void) { hod_on("input", 5, (int)input, 0); }
EXP("rec_ok") int get_rec_ok(void) { return rec_ok; }
