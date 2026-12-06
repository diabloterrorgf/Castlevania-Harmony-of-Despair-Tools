// Stage P (test_bh_pure.cpp): exports the pure profile refuses, beside one it accepts (the module imports hod.*).
__attribute__((import_module("hod"), import_name("rand"))) double hod_rand(void);

__attribute__((export_name("ok"))) double ok(double a, int el, int st) { return a + el + st; }

__attribute__((noinline)) static double via(double a) { return a * hod_rand(); }
__attribute__((export_name("imp"))) double imp(double a, int el, int st) { return el ? via(a) : a + st; }

__attribute__((export_name("grow"))) double grow(double a, int el, int st) {
  return a + __builtin_wasm_memory_grow(0, el) + st;
}
