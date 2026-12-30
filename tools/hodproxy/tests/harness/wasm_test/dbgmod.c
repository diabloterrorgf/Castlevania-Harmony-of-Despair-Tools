// hod.debug.fields / hooks / stats / mark / measure / net from WebAssembly (test_bh_events.cpp test_debugx): the
// first input lists the player's fields, Charlotte's hooks and the bases, marks and measures a loop, sends a net
// message; stats on demand. Built by build_events.cmd.
#define IMP(n) __attribute__((import_module("hod"), import_name(n)))
#define EXP(n) __attribute__((export_name(n)))
IMP("on") int hod_on(const char* name, int len, int fn, int order);
IMP("debug_fields") int hod_debug_fields(int h, char* dst, int cap);
IMP("debug_hooks") int hod_debug_hooks(const char* base, int len, char* dst, int cap);
IMP("debug_stats") int hod_debug_stats(char* dst, int cap);
IMP("debug_mark") int hod_debug_mark(const char* name, int len);
IMP("debug_measure") double hod_debug_measure(const char* name, int len);
IMP("debug_net") int hod_debug_net(int on);
IMP("net_send") int hod_net_send(int p, const char* name, int len, int value);
IMP("cpu_ms") double hod_cpu_ms(void);

static char fields[4200], hooks[1024], bases[512], stats[16400];
static int nfields = -2, nhooks = -2, nbases = -2, nstats = -2, nsmall = -2, nbad = -2, marked = -2, net = -2, sent = -2, ngone = -2;
static double measured = -2, unmarked = -2;
static volatile int sink;
static double cpu0 = -2, cpu1 = -2;

static void input(int p, int held, int pressed, int released) {
  (void)held, (void)released;
  if (!(pressed & 16)) return;
  cpu0 = hod_cpu_ms();
  nfields = hod_debug_fields(p, fields, sizeof fields);
  nsmall = hod_debug_fields(p, fields + 4100, 10);   // (too small: the size, nothing written)
  ngone = hod_debug_fields(p ^ 0x40000000, hooks, 2);   // (an object that has gone)
  if (hooks[0] != '[' || hooks[1] != ']') ngone = -1;
  nhooks = hod_debug_hooks("host:charlotte", 14, hooks, sizeof hooks);
  nbases = hod_debug_hooks("", 0, bases, sizeof bases);
  nbad = hod_debug_hooks("nobody", 6, hooks + 900, 100);
  unmarked = hod_debug_measure("loop", 4);
  marked = hod_debug_mark("loop", 4);
  for (int i = 0; i < 300; i++) sink += i;
  measured = hod_debug_measure("loop", 4);
  cpu1 = hod_cpu_ms();
  sent = hod_net_send(p, "pong", 4, 7);
}
EXP("hod_init") void hod_init(void) {
  net = hod_debug_net(1);
  hod_on("input", 5, (int)input, 0);
}
EXP("nfields") int get_nfields(void) { return nfields; }
EXP("ngone") int get_ngone(void) { return ngone; }
EXP("nsmall") int get_nsmall(void) { return nsmall; }
EXP("nhooks") int get_nhooks(void) { return nhooks; }
EXP("nbases") int get_nbases(void) { return nbases; }
EXP("nbad") int get_nbad(void) { return nbad; }
EXP("marked") int get_marked(void) { return marked; }
EXP("cpu_ok") int get_cpu_ok(void) { return cpu0 == cpu0 && cpu1 == cpu1 && cpu0 >= 0 && cpu1 >= cpu0 && cpu1 < 1000; }
EXP("measured") int get_measured(void) { return measured != measured ? -1 : (int)measured; }   // (NaN: -1)
EXP("unmarked") int get_unmarked(void) { return unmarked != unmarked ? -1 : (int)unmarked; }
EXP("net") int get_net(void) { return net; }
EXP("sent") int get_sent(void) { return sent; }
EXP("do_stats") int do_stats(void) { return nstats = hod_debug_stats(stats, sizeof stats); }
EXP("fields_ptr") int fields_ptr(void) { return (int)fields; }
EXP("hooks_ptr") int hooks_ptr(void) { return (int)hooks; }
EXP("bases_ptr") int bases_ptr(void) { return (int)bases; }
EXP("stats_ptr") int stats_ptr(void) { return (int)stats; }
