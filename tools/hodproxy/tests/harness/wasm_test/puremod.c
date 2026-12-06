// Stage P (test_bh_pure.cpp): pure functions. Built with -z stack-size=4096 so the shadow stack is the pure window.
// dmg is the reference damage_formula (test_bh_pure.cpp ref_dmg is the same in native C).
typedef unsigned u32;

static const double kScale[8] = {1.0, 1.25, 0.5, 2.0, 0.75, 1.5, 3.0, 0.1};   // read-only data

__attribute__((noinline)) static double mix(volatile double* buf, int n) {   // stores through the shadow stack
  double s = 0;
  for (int i = 0; i < n; i++) s = s * 0.5 + buf[i];
  return s;
}

__attribute__((export_name("dmg"))) double dmg(double a, int el, int st) {
  volatile double buf[16];
  u32 x = (u32)el * 2654435761u ^ (u32)st;
  for (int i = 0; i < 16; i++) {
    x = x * 1103515245u + 12345u;
    buf[i] = (double)(x >> 16 & 255) * 0.01;
  }
  double r = a * kScale[(el ^ st) & 7] + mix(buf, 16);
  if (st & 0x40) r = -r;   // (clamped to 0)
  return r;
}

__attribute__((export_name("spin"))) double spin(double a, int n, int st) {   // n loop rounds (the gas cap)
  volatile u32 x = (u32)st;
  for (int i = 0; i < n; i++) x = x * 1103515245u + 12345u;
  return a + (double)(x & 7);
}

__attribute__((noinline)) static int rec(int n) {
  volatile int pad[4];
  pad[0] = n;
  return n <= 0 ? 0 : 1 + rec(pad[0] - 1);
}
__attribute__((export_name("deep"))) double deep(double a, int n, int st) {   // n nested calls (the depth cap)
  return a + rec(n) + st * 0;
}

__attribute__((export_name("trap"))) double trap(double a, int el, int st) {
  if (el == 7 || el == 0xE0) __builtin_trap();   // (0xE0: three element bits, test_hurt)
  return a + st * 0;
}

__attribute__((export_name("nan"))) double nan_(double a, int el, int st) {
  volatile double z = 0;
  return el == 1 ? z / z : a + st * 0;
}

static int counter;   // a static: its store is outside the window -> traps
__attribute__((export_name("count"))) double count(double a, int el, int st) {
  counter += el;
  return a + counter + st * 0;
}

typedef double (*Op)(double);
__attribute__((noinline)) static double op_a(double v) { return v * 2; }
__attribute__((noinline)) static double op_b(double v) { return v + 1000; }
static Op ops[2] = {op_a, op_b};
__attribute__((export_name("indirect"))) double indirect(double a, int el, int st) { return ops[el & 1](a) + st * 0; }

// cell_height (§17): column x -> its top row. cell: x 0-7 from row 3 (reads F), 8-15 from row 10 (reads B), a good v2
// body; cellbad: top 14 (2 rows: a half reads empty, refused); cellmix: the halves change at every column (refused)
__attribute__((export_name("cell"))) int cell(int x) { return x < 8 ? 3 + (x & 1) : 10 + (x & 1); }
__attribute__((export_name("cellbad"))) int cellbad(int x) { return 14 + x * 0; }
__attribute__((export_name("cellmix"))) int cellmix(int x) { return x & 1 ? 3 : 10; }
__attribute__((export_name("curve"))) double curve(int stat, int total) {   // stat_curve
  return (stat + 1) * 10.0 + total * total * 0.5;
}
__attribute__((export_name("half"))) double half(int stat, int total) { return stat == 2 ? total * 0.5 : total; }
__attribute__((export_name("path"))) double path(double t, double p0, double p1, double p2, int axis) {   // shot_path
  return axis ? p1 * t : p0 * t + p2;
}
__attribute__((export_name("pathtrap"))) double pathtrap(double t, double p0, double p1, double p2, int axis) {
  if (t > 1.0) __builtin_trap();
  return axis ? -t : t;
}
__attribute__((export_name("hitf"))) int hitf(int a, int b, int c) { return ((a ^ b) + c) & 1; }  // hit_filter
// hit_filter (§18): noshot, the player immune to enemy shots (5 on 2); nosub, sub-weapons don't hurt enemies (4 on 3);
// hitbig answers 7 (clamped to 1: keep)
__attribute__((export_name("noshot"))) int noshot(int a, int b, int c) { return !(a == 5 && b == 2) + c * 0; }
__attribute__((export_name("nosub"))) int nosub(int a, int b, int c) { return !(a == 4 && b == 3) + c * 0; }
__attribute__((export_name("hitbig"))) int hitbig(int a, int b, int c) { return 7 + a * 0 + b * 0 + c * 0; }

__attribute__((export_name("badsig"))) int badsig(int a) { return a; }   // not damage_formula's signature
