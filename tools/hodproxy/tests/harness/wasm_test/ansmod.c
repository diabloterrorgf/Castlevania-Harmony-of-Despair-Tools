// Lua/WASM parity stage 5 (test_bh_events.cpp test_wasm_answers): the answered events through hod.answer (hurt,
// attack, mp_gain, mastery, input), draw_body's notice, net_on. Built by build_events.cmd.
#define IMP(n) __attribute__((import_module("hod"), import_name(n)))
#define EXP(n) __attribute__((export_name(n)))
IMP("on") int hod_on(const char* name, int len, int fn, int order);
IMP("net_on") int hod_net_on(const char* name, int len, int fn, int order);
IMP("answer") int hod_answer(const char* key, int len, double v);

static int mode, hurt_n, hurt_by, att_n, mp_src, mas_kind, body_n, body_f, ping_v = -1, other_v = -1, ping_from, r_bad;
static double hurt_amt;
static void hurt(int t, int src, double amt, int el, int st, int by) {
  (void)t, (void)src, (void)el, (void)st;
  hurt_n++, hurt_amt = amt, hurt_by = by;
  if (mode == 1) hod_answer("amount", 6, amt / 2);
  if (mode == 2) hod_answer("cancel", 6, 1);
  if (mode == 3) hod_answer("strip_status", 12, 0x2000);
  if (mode == 4) r_bad = hod_answer("absorb", 6, 1);   // (not the target's declaring mod: 0, ignored)
  if (mode == 5) {   // (an answer, then a trap: nothing is taken)
    hod_answer("amount", 6, 0);
    __builtin_trap();
  }
}
static void attack(int p, int hit) {
  (void)p, (void)hit;
  att_n++;
  hod_answer("add_elements", 12, 0x100);
  hod_answer("scale", 5, 0.5);
  hod_answer("scale", 5, -1);   // (out of range: ignored)
}
static void mp_gain(int p, double amt, int src) {
  (void)p;
  mp_src = src;
  hod_answer("amount", 6, amt * 2);
}
static int sc_item;
static void subcost(int p, int item, double cost) {
  (void)p;
  sc_item = item;
  hod_answer("cost", 4, cost * 3);   // (7 -> 21)
  hod_answer("cost", 4, __builtin_nan(""));   // (ignored)
}
static void mastery(int p, int kind, int index, int points) {
  (void)p, (void)index;
  mas_kind = kind;
  hod_answer("points", 6, points + 5.7);   // (floored)
}
static void input(int p, int held, int pressed, int released) {
  (void)p, (void)pressed, (void)released;
  if (held == 1) hod_answer("consume", 7, 1);
  if (held == 2) hod_answer("buttons", 7, 8);
  if (held == 4) {   // (pressed before buttons: the order doesn't matter)
    hod_answer("pressed", 7, 0);
    hod_answer("buttons", 7, 16);
  }
}
static void body(int p, int frame, int palette) {
  (void)p, (void)palette;
  body_n++, body_f = frame;
}
static void ping(int sender, int value) { ping_from = sender, ping_v = value; }
static void other(int sender, int value) { (void)sender, other_v = value; }
EXP("hod_init") void hod_init(void) {
  hod_on("hurt", 4, (int)hurt, 0);
  hod_on("attack", 6, (int)attack, 0);
  hod_on("mp_gain", 7, (int)mp_gain, 0);
  hod_on("mastery", 7, (int)mastery, 0);
  hod_on("subweapon_cost", 14, (int)subcost, 0);
  hod_on("input", 5, (int)input, 0);
  hod_on("draw_body", 9, (int)body, 0);
  hod_net_on("ping", 4, (int)ping, 0);
  hod_net_on("other", 5, (int)other, 0);
}
EXP("set_mode") void set_mode(int m) { mode = m; }
EXP("hurt_n") int g1(void) { return hurt_n; }
EXP("hurt_amt") int g2(void) { return (int)hurt_amt; }
EXP("att_n") int g3(void) { return att_n; }
EXP("mp_src") int g4(void) { return mp_src; }
EXP("sc_item") int g_sc(void) { return sc_item; }
EXP("mas_kind") int g5(void) { return mas_kind; }
EXP("body_n") int g6(void) { return body_n; }
EXP("body_f") int g7(void) { return body_f; }
EXP("ping_v") int g8(void) { return ping_v; }
EXP("other_v") int g9(void) { return other_v; }
EXP("ping_from") int g10(void) { return ping_from; }
EXP("r_bad") int g11(void) { return r_bad; }
EXP("hurt_by") int g12(void) { return hurt_by; }
EXP("outside") int g13(void) { return hod_answer("amount", 6, 1); }   // (traps: not inside an answered handler)
