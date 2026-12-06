// The hod.shared imports' test module (test_bh_state.cpp): clang --target=wasm32 -mcpu=mvp -nostdlib
#define IMP(n) __attribute__((import_module("hod"), import_name(n)))
#define EXP(n) __attribute__((export_name(n)))

IMP("shared_num") double hod_shared_num(const char* k, int kl);
IMP("shared_set_num") int hod_shared_set_num(const char* k, int kl, double v);
IMP("shared_str") int hod_shared_str(const char* k, int kl, char* buf, int bl);
IMP("shared_set_str") int hod_shared_set_str(const char* k, int kl, const char* p, int pl);
IMP("shared_del") int hod_shared_del(const char* k, int kl);

static char buf[8192];
static char big[5000];

EXP("bufptr") int bufptr(void) { return (int)buf; }
EXP("get_num") double get_num(void) { return hod_shared_num("n", 1); }
EXP("set_num") int set_num(int v) { return hod_shared_set_num("w", 1, v + 0.5); }
EXP("get_str") int get_str(int cap) { return hod_shared_str("s", 1, buf, cap); }
EXP("set_str") int set_str(void) { return hod_shared_set_str("ws", 2, "from wasm", 9); }
EXP("set_big") int set_big(void) { return hod_shared_set_str("big", 3, big, 4097); }
EXP("del") int del(void) { return hod_shared_del("w", 1); }
EXP("bad_key") int bad_key(void) { return hod_shared_del("", 0); }
EXP("num_of_str") double num_of_str(void) { return hod_shared_num("s", 1); }
EXP("fill") int fill(void) {
  char k[4] = {'k', 0, 0, 0};
  int n = 0;
  for (int i = 0; i < 300; i++) {
    k[1] = (char)('a' + i % 26);
    k[2] = (char)('a' + i / 26);
    n += hod_shared_set_num(k, 3, i);
  }
  return n;
}
