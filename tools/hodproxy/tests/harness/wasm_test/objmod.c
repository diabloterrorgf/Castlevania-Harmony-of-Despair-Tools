// Lua/WASM parity stage 4 (test_bh_events.cpp test_wasm_objects): spawn, remove, death, revive and hit handlers in
// WebAssembly, with hod.kind telling the objects apart (WASM handlers have no kind filter). Built by build_events.cmd.
#define IMP(n) __attribute__((import_module("hod"), import_name(n)))
#define EXP(n) __attribute__((export_name(n)))
IMP("on") int hod_on(const char* name, int len, int fn, int order);
IMP("kind") int hod_kind(int h);

static int sp_n, sp_enemy, sp_last, rm_n, rm_kind, de_n, de_kind, rv_n, hit_n, hit_att, hit_tgt, hit_tkind, hit_bits;
static double hit_hp;
static void on_spawn(int h) {
  sp_n++;
  sp_last = h;
  if (hod_kind(h) == 2) sp_enemy++;
}
static void on_remove(int h) {
  rm_n++;
  rm_kind = hod_kind(h);   // (still alive inside remove)
}
static void on_death(int h) {
  de_n++;
  de_kind = hod_kind(h);
}
static void on_revive(int h) { rv_n += h != 0; }
static void on_hit(int attacker, int target, double hp, int bits) {
  hit_n++;
  hit_att = attacker, hit_tgt = target, hit_hp = hp, hit_bits = bits, hit_tkind = hod_kind(target);
}
static int hit5_n, hit5_strike = -1;   // (parity 2a: the 5-argument form gets the strike, 0 for other hits)
static void on_hit5(int attacker, int target, double hp, int bits, int strike) {
  hit5_n++;
  hit5_strike = strike;
}
EXP("hod_init") void hod_init(void) {
  hod_on("spawn", 5, (int)on_spawn, 0);
  hod_on("remove", 6, (int)on_remove, 0);
  hod_on("death", 5, (int)on_death, 0);
  hod_on("revive", 6, (int)on_revive, 0);
  hod_on("hit", 3, (int)on_hit, 0);
  hod_on("hit", 3, (int)on_hit5, 1);
}
EXP("hit5_n") int g15(void) { return hit5_n; }
EXP("hit5_strike") int g16(void) { return hit5_strike; }
EXP("sp_n") int g1(void) { return sp_n; }
EXP("sp_enemy") int g2(void) { return sp_enemy; }
EXP("sp_last_kind") int g3(void) { return hod_kind(sp_last); }
EXP("rm_n") int g4(void) { return rm_n; }
EXP("rm_kind") int g5(void) { return rm_kind; }
EXP("de_n") int g6(void) { return de_n; }
EXP("de_kind") int g7(void) { return de_kind; }
EXP("rv_n") int g8(void) { return rv_n; }
EXP("hit_n") int g9(void) { return hit_n; }
EXP("hit_att_kind") int g10(void) { return hod_kind(hit_att); }
EXP("hit_tkind") int g11(void) { return hit_tkind; }
EXP("hit_hp10") int g12(void) { return (int)(hit_hp * 10); }
EXP("hit_bits") int g13(void) { return hit_bits; }
EXP("kind_nil") int g14(void) { return hod_kind(0); }
