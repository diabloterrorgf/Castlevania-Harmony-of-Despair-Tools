// The host character tests' module (test_bh_char.cpp, WASM hod_state): clang --target=wasm32 -mcpu=mvp -nostdlib
// VARIANT 0: the good module; 1: an unknown option key; 2: update with the wrong signature; 3: hod_state after load
#define IMP(n) __attribute__((import_module("hod"), import_name(n)))
#define EXP(n) __attribute__((export_name(n)))
#ifndef VARIANT
#define VARIANT 0
#endif

IMP("on") int hod_on(const char* name, int len, int fn, int order);
IMP("hod_state") int hod_state(const char* opts, int len, int enter, int update, int exit, int display);
IMP("set_state") int hod_set_state(int p, const char* id, int len, int n);
IMP("play_motion") int hod_play_motion(int p, const char* name, int len);
IMP("facing") int hod_facing(int p, int dir);
IMP("is_replay") int hod_is_replay(void);

static volatile int g_r1, g_r2, g_set, g_from = -99, g_moved, g_faced, g_updates, g_to = -99, g_a = -99, g_b = -99,
                    g_replay = -1, g_from2 = -99, g_replay_init;

static int slen(const char* s) {
  int n = 0;
  while (s[n]) n++;
  return n;
}
static int g_pl;   // (the player dash's enter saw, player 0: the parity exports' player)
static int on_enter(int p, int from) {
  g_pl = p;
  g_from = from;
  g_moved = hod_play_motion(p, "tackle", 6);
  g_faced = hod_facing(p, -1);
  return 5 | (9 << 8);
}
static void on_update(int p, double dt) {
  (void)p, (void)dt;
  g_updates++;
}
static void on_exit(int p, int to) {
  (void)p;
  g_to = to;
}
static void on_display(int p, int a, int b) {
  (void)p;
  g_a = a, g_b = b, g_replay = hod_is_replay();
}
static void on_glide(int p, int from) {
  (void)p;
  g_from2 = from;
}
static void on_bad_update(int p) { (void)p; }
static void before(int p, double dt) {
  (void)dt;
  if (!g_set) g_set = hod_set_state(p, "dash", 4, 0);
}

static void reg_events(void);
EXP("hod_init") void hod_init(void) {
  static const char* const kDash = "{\"id\": \"dash\", \"motion\": \"tackle\", \"cancel\": {}}";
#if VARIANT == 1
  static const char* const kGlide = "{\"id\": \"glide\", \"air\": true, \"speed\": 2}";
#else
  static const char* const kGlide = "{\"id\": \"glide\", \"air\": true}";
#endif
#if VARIANT == 2
  g_r1 = hod_state(kDash, slen(kDash), (int)on_enter, (int)on_bad_update, (int)on_exit, (int)on_display);
#elif VARIANT != 3
  g_r1 = hod_state(kDash, slen(kDash), (int)on_enter, (int)on_update, (int)on_exit, (int)on_display);
  g_r2 = hod_state(kGlide, slen(kGlide), (int)on_glide, -1, -1, -1);
#endif
  g_replay_init = hod_is_replay();
  hod_on("before_update", 13, (int)before, 0);
  reg_events();
}
EXP("late") int late(void) { return hod_state("{\"id\": \"late\"}", 14, -1, -1, -1, -1); }
EXP("r1") int r1(void) { return g_r1; }
EXP("r2") int r2(void) { return g_r2; }
EXP("set") int set(void) { return g_set; }
EXP("from") int from(void) { return g_from; }
EXP("moved") int moved(void) { return g_moved; }
EXP("faced") int faced(void) { return g_faced; }
EXP("updates") int updates(void) { return g_updates; }
EXP("to") int to(void) { return g_to; }
EXP("da") int da(void) { return g_a; }
EXP("db") int db(void) { return g_b; }
EXP("replay") int replay(void) { return g_replay; }
EXP("replay_init") int replay_init(void) { return g_replay_init; }
EXP("from2") int from2(void) { return g_from2; }
EXP("set_num") int set_num(void) { return hod_set_state(0, "", 0, 0); }

// Lua/WASM parity (2026-12-03): the host-character calls that were Lua-only, on the player before_update saw
IMP("set") int hod_set(int p, const char* name, int len, double v);
IMP("get_num") double hod_get_num(int p, const char* name, int len);
IMP("character") int hod_character(int p, char* dst, int cap);
IMP("grounded") int hod_grounded(int p);
IMP("native_off") int hod_native_off(int p, const char* group, int len, int off);
IMP("motion_map") int hod_motion_map(int p, const int* ents, int n);
IMP("mute_native_voice") int hod_mute_native_voice(int p, int on);
IMP("reset_attack") int hod_reset_attack(int p);
static char g_name[8];
EXP("p_set") int p_set(void) { return hod_set(g_pl, "velocity.x", 10, 150.0); }
EXP("p_get") int p_get(void) { return (int)hod_get_num(g_pl, "velocity.x", 10); }
EXP("p_get_scale") int p_get_scale(void) { return (int)(hod_get_num(g_pl, "move.walk_speed", 15) * 100.0); }
EXP("p_set_ro") int p_set_ro(void) { return hod_set(g_pl, "seat", 4, 1.0); }   // (traps: not writable)
EXP("p_char") int p_char(void) { return hod_character(g_pl, g_name, sizeof g_name); }
EXP("p_char0") int p_char0(void) { return g_name[0]; }
EXP("p_char_short") int p_char_short(void) { return hod_character(g_pl, g_name, 0); }
EXP("p_grounded") int p_grounded(void) { return hod_grounded(g_pl); }
EXP("p_off") int p_off(void) { return hod_native_off(g_pl, "weapon_y", 8, 1); }
EXP("p_on") int p_on(void) { return hod_native_off(g_pl, "weapon_y", 8, 0); }
EXP("p_off_bad") int p_off_bad(void) { return hod_native_off(g_pl, "nope", 4, 1); }   // (traps)
EXP("p_mmap") int p_mmap(void) {
  static const int e[4] = {187, 31, 191, 33};
  return hod_motion_map(g_pl, e, 2);
}
EXP("p_mmap_clear") int p_mmap_clear(void) { return hod_motion_map(g_pl, 0, 0); }
EXP("p_mmap_bad") int p_mmap_bad(void) {   // (traps: anim over 65535)
  static const int e[2] = {187, 70000};
  return hod_motion_map(g_pl, e, 1);
}
EXP("p_mute") int p_mute(void) { return hod_mute_native_voice(g_pl, 1); }
EXP("p_reset_attack") int p_reset_attack(void) { return hod_reset_attack(g_pl); }   // (v0.61)
EXP("p_reset_attack0") int p_reset_attack0(void) { return hod_reset_attack(0); }   // (traps: no player)

// Lua/WASM parity stage 4: the character events (no player/character filter: the mod's own character's players)
static int ev_cs_n, ev_cs_p, ev_se_n, ev_se_s = -99, ev_sx_n, ev_sx_s = -99, ev_land_n, ev_dsp_n, ev_dsp_s = -99,
           ev_dsp_a = -99, ev_dsp_b = -99;
static void ev_cspawn(int p) { ev_cs_n++, ev_cs_p = p; }
static void ev_senter(int p, int s) { (void)p, ev_se_n++, ev_se_s = s; }
static void ev_sexit(int p, int s) { (void)p, ev_sx_n++, ev_sx_s = s; }
static void ev_land(int p) { (void)p, ev_land_n++; }
static void ev_display(int p, int s, int a, int b) { (void)p, ev_dsp_n++, ev_dsp_s = s, ev_dsp_a = a, ev_dsp_b = b; }
static void reg_events(void) {
  hod_on("character_spawn", 15, (int)ev_cspawn, 0);
  hod_on("state_enter", 11, (int)ev_senter, 0);
  hod_on("state_exit", 10, (int)ev_sexit, 0);
  hod_on("land", 4, (int)ev_land, 0);
  hod_on("display", 7, (int)ev_display, 0);
}
EXP("e_cs_n") int e1(void) { return ev_cs_n; }
EXP("e_cs_p") int e2(void) { return ev_cs_p; }
EXP("e_se_n") int e3(void) { return ev_se_n; }
EXP("e_se_s") int e4(void) { return ev_se_s; }
EXP("e_sx_n") int e5(void) { return ev_sx_n; }
EXP("e_sx_s") int e6(void) { return ev_sx_s; }
EXP("e_land_n") int e7(void) { return ev_land_n; }
EXP("e_dsp_n") int e8(void) { return ev_dsp_n; }
EXP("e_dsp_s") int e9(void) { return ev_dsp_s; }
EXP("e_dsp_a") int e10(void) { return ev_dsp_a; }
EXP("e_dsp_b") int e11(void) { return ev_dsp_b; }
