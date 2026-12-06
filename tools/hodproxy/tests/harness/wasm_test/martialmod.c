// The martial-art launcher from WebAssembly (test_bh_martial): cast_skill with cast kind 10 returns 1 (requested) or 0;
// level, x, y and dir are unused (NaN and 0 must not trap). Built by build_martial.cmd.
#define IMP(n) __attribute__((import_module("hod"), import_name(n)))
#define EXP(n) __attribute__((export_name(n)))

IMP("cast_skill") int hod_cast_skill(int p, int kind, int index, int level, double x, double y, int dir);

EXP("hod_init") void hod_init(void) {}
EXP("t_cast") int t_cast(int p, int art) { return hod_cast_skill(p, 10, art, 0, __builtin_nan(""), __builtin_nan(""), 0); }
