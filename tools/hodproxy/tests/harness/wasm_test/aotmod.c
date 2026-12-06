// C2 test module (test_bh_aottest.cpp): the stops and traps that must fail a mod closed on both tiers, and a
// checksum both tiers must agree on. Built by build_aottest.cmd (clang wasm32, MVP).
__attribute__((import_module("hod"), import_name("log"))) void hod_log(int level, const char* p, int len);
__attribute__((import_module("hod"), import_name("rand"))) double hod_rand(void);

static unsigned buf[4096];

__attribute__((export_name("sum"))) int sum(int n) {   // integer + float mixing, an array, a sort
  unsigned x = 12345u;
  double f = 0.5;
  for (int i = 0; i < n; i++) {
    x = x * 1103515245u + 12345u;
    x ^= x >> 13;
    buf[i & 4095] = x;
    f = f * 0.999 + (double)(x & 1023) * 0.001;
  }
  for (int i = 1; i < 64; i++) {
    unsigned v = buf[i];
    int j = i - 1;
    while (j >= 0 && buf[j] > v) buf[j + 1] = buf[j], j--;
    buf[j + 1] = v;
  }
  unsigned s = 0;
  for (int i = 0; i < 4096; i++) s += buf[i] * (unsigned)(i + 1);
  return (int)(s ^ (unsigned)(f * 1000.0));
}

__attribute__((export_name("spin"))) int spin(int n) {   // never ends: the gas must
  volatile unsigned a = (unsigned)n;
  for (;;) a = a * 3u + 1u;
  return (int)a;
}

__attribute__((export_name("oob"))) int oob(void) {   // a load past the memory
  volatile int* p = (volatile int*)0x7FFFFFF0;
  return *p;
}

__attribute__((export_name("deep"))) int deep(int n) {   // recursion past every stack
  volatile int pad[16];
  pad[n & 15] = n;
  return n <= 0 ? 0 : deep(n - 1) + pad[(n + 1) & 15] + 1;
}

__attribute__((export_name("log_bad"))) int log_bad(void) {   // a host call with a pointer past the memory
  hod_log(0, (const char*)0x7FFFFF00, 64);
  return 1;
}

__attribute__((export_name("host_spin"))) int host_spin(void) {   // host calls only: their own charges must stop it
  double s = 0;
  for (;;) s += hod_rand();
  return (int)s;
}

__attribute__((export_name("div0"))) int div0(int d) {   // an integer divide by zero
  volatile int a = 7;
  return a / d;
}

__attribute__((export_name("deep2"))) int deep2(int n, int x) {   // recursion with no shadow-stack frame: native stack
  return n <= 0 ? x : deep2(n - 1, x ^ n) * (x | 1) + n;
}
