// hod.enemy_fill (v0.72) and strike_ex's status_seconds (v0.73) from WebAssembly (test_bh_castfire): thin exports the
// test calls with arguments; seconds as tenths so the test passes integers.
#define IMP(n) __attribute__((import_module("hod"), import_name(n)))
#define EXP(n) __attribute__((export_name(n)))

IMP("enemy_fill") int hod_enemy_fill(int e, int colour, double seconds);
IMP("strike_ex") int hod_strike_ex(int p, double x, double y, double hw, double hh, double power, int elements,
                                   double rep, int key, double life, int regions, double status_seconds);

EXP("hod_init") void hod_init(void) {}
EXP("fill") int fill(int e, int colour, int tenths) { return hod_enemy_fill(e, colour, tenths / 10.0); }
EXP("strike_st") int strike_st(int p, int elements, int tenths) {
  return hod_strike_ex(p, 100, 200, 8, 8, 5, elements, 0, -1, 0.1, 0, tenths / 10.0);
}
