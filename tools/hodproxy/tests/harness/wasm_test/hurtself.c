// hod.hurt_self from WebAssembly (test_bh_hurtself): t_hurt passes its arguments straight to the import, which returns
// 1 (queued) or 0, or traps on bad opts, elements or amount. Built by build_hurtself.cmd.
#define IMP(n) __attribute__((import_module("hod"), import_name(n)))
#define EXP(n) __attribute__((export_name(n)))

IMP("hurt_self") int hod_hurt_self(int p, double amount, int opts, int elements);

EXP("hod_init") void hod_init(void) {}
EXP("t_hurt") int t_hurt(int p, double amount, int opts, int elements) { return hod_hurt_self(p, amount, opts, elements); }
