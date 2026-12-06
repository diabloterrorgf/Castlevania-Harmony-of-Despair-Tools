// The debug imports' test module (test_bh_debug.cpp): clang --target=wasm32 -mcpu=mvp -nostdlib
#define IMP(n) __attribute__((import_module("hod"), import_name(n)))
#define EXP(n) __attribute__((export_name(n)))

IMP("log") void hod_log(int level, const char* p, int len);
IMP("debug_on") int hod_debug_on(void);
IMP("debug_assert") void hod_debug_assert(int cond, const char* p, int len);

EXP("hod_init") void hod_init(void) {
  hod_log(0, "wasm debug line", 15);
  if (hod_debug_on()) hod_log(1, "wasm debug_on 1", 15);
  else hod_log(1, "wasm debug_on 0", 15);
}
EXP("fail_assert") void fail_assert(void) { hod_debug_assert(0, "wasm says no", 12); }
