// A test module for the WebAssembly front end (built with clang --target=wasm32 -mcpu=mvp, no libc)
#define EXPORT(n) __attribute__((export_name(n)))
__attribute__((import_module("hod"), import_name("log"))) void hod_log(const char* p, int len);

EXPORT("add") int add(int a, int b) { return a + b; }
EXPORT("spin") int spin(int n) {
  volatile int x = 0;
  for (;;) x += n;
  return x;
}
EXPORT("work") int work(int n) {   // n iterations of a little arithmetic
  volatile int x = 0;
  for (int i = 0; i < n; i++) x = x * 31 + i;
  return x;
}
EXPORT("divs") int divs(int n) {   // n iterations of a divide and a remainder (their gas cost)
  volatile int x = 1000003;
  for (int i = 1; i <= n; i++) x = x / ((i & 7) + 1) + x % 13 + 1000003;
  return x;
}
EXPORT("rec") int rec(int n) {   // (a frame the compiler can't fold into a loop)
  volatile int pad[8];
  pad[n & 7] = n;
  return n <= 0 ? 0 : pad[n & 7] - n + 1 + rec(n - 1);
}
EXPORT("oob") int oob(void) { return *(volatile int*)0x7FFFFFF0; }
EXPORT("grow") int grow(int pages) { return __builtin_wasm_memory_grow(0, pages); }
EXPORT("hello") int hello(void) {
  hod_log("hello from wasm", 15);
  return 1;
}
EXPORT("badlog") int badlog(void) {
  hod_log((const char*)0x7FFFFF00, 4096);
  return 1;
}
// (follow-up B: a recursion with a thin frame through call_indirect, for the native stack per WASM call level)
static int rec_i(int n);
static int (*volatile rec_fp)(int) = rec_i;
static int rec_i(int n) { return n <= 0 ? 0 : rec_fp(n - 1) + 1; }
EXPORT("rec_thin") int rec_thin(int n) { return rec_i(n); }
// (follow-up B: a trap three calls deep, for the traceback)
__attribute__((noinline)) static int tb_inner(int n) { if (n == 3) __builtin_trap(); return n; }
__attribute__((noinline)) static int tb_mid(int n) { return tb_inner(n) + 1; }
EXPORT("tb_outer") int tb_outer(int n) { return tb_mid(n) * 2; }
EXPORT("tb_badlog") int tb_badlog(int n) { hod_log((const char*)0x7FFFFF00, 4096); return n; }
