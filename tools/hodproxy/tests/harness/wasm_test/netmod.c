// Messages of any value in WebAssembly (test_bh_values_net.inc). Built by build_fork.cmd.
#define IMP(n) __attribute__((import_module("hod"), import_name(n)))
#define EXP(n) __attribute__((export_name(n)))
IMP("on") int hod_on(const char* name, int len, int fn, int order);
IMP("net_on") int hod_net_on(const char* name, int len, int fn, int order);
IMP("net_send") int hod_net_send(int p, const char* name, int n, int v);
IMP("net_send_num") int hod_net_send_num(int p, const char* name, int n, double v);
IMP("net_send_str") int hod_net_send_str(int p, const char* name, int n, const char* s, int len);
IMP("net_missed") int hod_net_missed(void);
IMP("arg_type") int hod_arg_type(int k);
IMP("arg_num") double hod_arg_num(int k);
IMP("arg_str") int hod_arg_str(int k, char* buf, int cap);

static int go, sent, missed, last_i, last_type, last_len, last_small, last_other, outside;
static double last_num;
static char buf[64];
static void got(int from, int v) {
  (void)from;
  last_i = v, last_type = hod_arg_type(1), last_num = hod_arg_num(1);
  last_small = hod_arg_str(1, buf, 2);   // (too small: only the length)
  last_len = hod_arg_str(1, buf, sizeof buf);
  last_other = hod_arg_type(2);
}
static void upd(int p, double dt) {
  (void)dt;
  outside = hod_arg_type(1);
  if (go == 1) sent = hod_net_send(p, "w", 1, -70000), missed = hod_net_missed();
  if (go == 2) sent = hod_net_send_num(p, "w", 1, 0.1);
  if (go == 3) sent = hod_net_send_str(p, "w", 1, "h\xC3\xA9llo", 6);
  go = 0;
}
EXP("hod_init") void hod_init(void) {
  hod_net_on("w", 1, (int)got, 0);
  hod_on("before_update", 13, (int)upd, 0);
}
EXP("set_go") void set_go(int v) { go = v; }
#define GET(n) EXP(#n) int get_##n(void) { return n; }
GET(sent) GET(missed) GET(last_i) GET(last_type) GET(last_len) GET(last_small) GET(last_other) GET(outside)
EXP("num_ok") int num_ok(void) { return last_num == 0.1; }
EXP("text_ok") int text_ok(void) { return buf[0] == 'h' && (unsigned char)buf[1] == 0xC3 && buf[5] == 'o'; }
