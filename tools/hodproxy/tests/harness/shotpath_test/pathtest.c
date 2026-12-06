// shot_path game check (WASM_LOADTIME_COMPILE.md §15.4, §16; runner queue 7d): two shot_path pure functions for the
// dev-only test mod make_shotpath_test.py builds. Pure profile: no imports, no memory growth, MVP.
//   sine(t, p0, p1, p2, axis): x = p0 * t (px/s forward; the engine mirrors it for a left-moving shot),
//                              y = p1 * sin(2 pi t / p2) (amplitude p1 px, period p2 s)
//   trap(...): always traps (the shot keeps its own path with default "native"; the mod is turned off at its drain)

static double sin_approx(double a) {   // (range-reduced Taylor series: no libm, no imports)
  const double pi = 3.14159265358979323846, two_pi = 2 * pi;
  long k = (long)(a / two_pi);
  a -= (double)k * two_pi;
  if (a > pi) a -= two_pi;
  if (a < -pi) a += two_pi;
  double a2 = a * a, term = a, sum = a;
  for (int n = 1; n < 10; n++) {
    term *= -a2 / ((2 * n) * (2 * n + 1));
    sum += term;
  }
  return sum;
}

__attribute__((export_name("sine"))) double sine(double t, double p0, double p1, double p2, int axis) {
  if (axis == 0) return p0 * t;
  return p2 > 0 ? p1 * sin_approx(2 * 3.14159265358979323846 * t / p2) : 0;
}

__attribute__((export_name("trap"))) double trap(double t, double p0, double p1, double p2, int axis) {
  if (t >= 0) __builtin_trap();
  return p0 + p1 + p2 + axis;
}
