// The rules tests' module (test_bh_rules.cpp): clang --target=wasm32 -mcpu=mvp -nostdlib
#define IMP(n) __attribute__((import_module("hod"), import_name(n)))
#define EXP(n) __attribute__((export_name(n)))

IMP("on") int hod_on(const char* name, int len, int fn, int order);
IMP("claim_skill") int hod_claim_skill(int kind, int index, int result, double mp, int player, int order);
IMP("damage_rule") int hod_damage_rule(int target, int elements, int status, int op, double value, int strip,
                                       double seconds, int order);
IMP("attack_rule") int hod_attack_rule(int player, int add, int hits, double seconds, int order);
IMP("modifier") int hod_modifier(int player, int stat, int source, double add, double scale, double seconds, int order);
IMP("set_modifier") int hod_set_modifier(int h, double add, double scale);
IMP("withdraw") int hod_withdraw(int h);
IMP("modifier_limits") int hod_modifier_limits(int h, double at_least, double at_most);
IMP("rule_uses") int hod_rule_uses(int h);
IMP("attack_rule_ex") int hod_attack_rule_ex(int player, int add, double scale, int hits, double seconds, int order);
IMP("modifier_round") int hod_modifier_round(int h, int mode);
IMP("claim_skill_character") int hod_claim_skill_character(int h, const char* name, int len);
IMP("damage_rule_ex") int hod_damage_rule_ex(int target, int elements, int status, int op, double value, int strip,
                                             double seconds, int order, int heals, double after_hit);
IMP("body_override") int hod_body_override(int player, int palette, int hide, const int* pairs, int n);
IMP("body_override_palette") int hod_body_override_palette(int player, int palette, int hide, const int* pairs, int n,
                                                           const char* of, int of_len);
IMP("body_override_tint") int hod_body_override_tint(int player, int palette, int hide, const int* pairs, int n,
                                                     const char* of, int of_len, const int* colours, int nc,
                                                     double period);
static int g_tint[2] = {0xFF0000, 0x00FF00};

static volatile int g_claim, g_rule, g_mod, g_atk, g_body, g_done, g_player;
static int g_pairs[2] = {4, 11};

static void on_before(int player, double dt) {
  (void)dt;
  if (g_done) return;
  g_done = 1;
  g_player = player;
  g_rule = hod_damage_rule(player, 0x400, 0, 2, 0.25, 0, 0, 0);   // (lightning: a quarter)
  g_mod = hod_modifier(player, 1, 3, 100, 1, 0, 0);               // (item MP: +100)
  g_atk = hod_attack_rule(player, 0x1000, 0, 0, 0);               // (dark, every swing)
  g_body = hod_body_override(player, 5, 0, g_pairs, 1);
}

EXP("hod_init") void hod_init(void) {
  g_claim = hod_claim_skill(6, 20, 2, 0, 0, 0);   // (refuse glyph 20)
  hod_on("before_update", 13, (int)(unsigned long)on_before, 0);
}
EXP("claim") int claim(void) { return g_claim; }
EXP("rule") int rule(void) { return g_rule; }
EXP("mod") int mod(void) { return g_mod; }
EXP("atk") int atk(void) { return g_atk; }
EXP("body") int body(void) { return g_body; }
EXP("body_pal") int body_pal(void) { return hod_body_override_palette(g_player, -1, 0, g_pairs, 1, "p_wpf0", 6); }
EXP("body_nopal") int body_nopal(void) { return hod_body_override_palette(g_player, 5, 0, g_pairs, 1, 0, 0); }
EXP("body_tint") int body_tint(void) { return hod_body_override_tint(g_player, 5, 0, g_pairs, 1, 0, 0, g_tint, 2, 1.5); }
EXP("body_notint") int body_notint(void) { return hod_body_override_tint(g_player, 5, 0, g_pairs, 1, 0, 0, 0, 0, 0); }
EXP("uses") int uses(void) { return hod_rule_uses(g_rule); }
EXP("set_mod") int set_mod(void) { return hod_set_modifier(g_mod, 50, 1); }
EXP("lim_mod") int lim_mod(void) { return hod_modifier_limits(g_mod, 70, __builtin_nan("")); }
EXP("ability") int ability(void) { return hod_modifier(g_player, 16, 14, 1, 1, 0, 0); }   // (Thief Ring)
EXP("grav") int grav(void) { return hod_modifier(g_player, 17, -1, 0, 0.5, 0, 0); }   // (gravity, v0.34)
EXP("grav_src") int grav_src(void) { return hod_modifier(g_player, 17, 0, 0, 0.5, 0, 0); }   // (a source: refused)
EXP("sc") int sc(void) { return hod_modifier(g_player, 18, -1, 0, 0.5, 0, 0); }   // (subweapon_cost, v0.35)
EXP("sc_src") int sc_src(void) { return hod_modifier(g_player, 18, 0, 0, 0.5, 0, 0); }   // (item 0: refused)
static int g_sci;
EXP("sc_item") int sc_item(void) { return g_sci = hod_modifier(g_player, 18, 1552, -10, 1, 0, 5); }   // (Lua's item)
EXP("sc_item_drop") int sc_item_drop(void) { return hod_withdraw(g_sci); }
EXP("sc_item_bad") int sc_item_bad(void) { return hod_modifier(g_player, 18, 65536, 0, 1, 0, 0); }
EXP("grav_18") int grav_18(void) { return hod_modifier(g_player, 19, -1, 0, 0.5, 0, 0); }   // (no stat 19)
static volatile int g_grav;
EXP("atk_ex") int atk_ex(void) { return hod_attack_rule_ex(g_player, 0, 2.5, 0, 0, 0); }   // (v0.47: scale only)
EXP("atk_ex_bad") int atk_ex_bad(void) { return hod_attack_rule_ex(g_player, 0, 1, 0, 0, 0); }   // (nothing: trap)
EXP("grav_round") int grav_round(void) {   // (def x 0.5, rounded up)
  g_grav = hod_modifier(g_player, 4, -1, 0, 0.5, 0, 0);   // (def)
  return hod_modifier_round(g_grav, 2);
}
EXP("round_bad") int round_bad(void) { return hod_modifier_round(g_grav, 4); }
EXP("claim_char_none") int claim_char_none(void) { return hod_claim_skill_character(g_claim, 0, 0); }
EXP("claim_char_bad") int claim_char_bad(void) { return hod_claim_skill_character(g_claim, "hero", 4); }
EXP("heal_rule") int heal_rule(void) { return hod_damage_rule_ex(g_player, 0, 0, 2, 0.25, 0, 0, 0, 2, 0); }
EXP("absorb_rule") int absorb_rule(void) { return hod_damage_rule_ex(g_player, 0x200, 0, 4, 0, 0, 0, -50, 0, 0); }
EXP("absorb_heals_bad") int absorb_heals_bad(void) { return hod_damage_rule_ex(g_player, 0, 0, 4, 0, 0, 0, 0, 1, 0); }
EXP("unlim_mod") int unlim_mod(void) { return hod_modifier_limits(g_mod, __builtin_nan(""), __builtin_nan("")); }
EXP("drop_rule") int drop_rule(void) { return hod_withdraw(g_rule); }
// (parity 2b: an atk modifier for one weapon, source = the global weapon index as Lua's weapon; 65536 traps)
static int g_atkw;
EXP("atk_weapon") int atk_weapon(void) { return g_atkw = hod_modifier(g_player, 6, 12, 10, 1, 0, 0); }
EXP("atk_weapon_drop") int atk_weapon_drop(void) { return hod_withdraw(g_atkw); }
EXP("atk_weapon_bad") int atk_weapon_bad(void) { return hod_modifier(g_player, 6, 65536, 10, 1, 0, 0); }
EXP("atk_any") int atk_any(void) { return hod_withdraw(hod_modifier(g_player, 6, -1, 10, 1, 0, 0)); }
EXP("bad_player") int bad_player(void) { return hod_damage_rule(0x7FFF0005, 0, 0, 1, 0, 0, 0, 0); }
