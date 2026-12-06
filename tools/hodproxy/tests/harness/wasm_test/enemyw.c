// Lua/WASM parity stage 3 (test_bh_game_enemy_w.inc): a WASM mod's own enemy and shot (think, dying, shot_think
// handlers; the enemy and shot calls; decl_id). Built by build_game.cmd.
#define IMP(n) __attribute__((import_module("hod"), import_name(n)))
#define EXP(n) __attribute__((export_name(n)))
IMP("on") int hod_on(const char* name, int len, int fn, int order);
IMP("decl_id") int hod_decl_id(int h, char* dst, int cap);
IMP("enemy_move") int hod_enemy_move(int e, double vx, double vy);
IMP("enemy_kill") int hod_enemy_kill(int e);
IMP("enemy_shot") int hod_enemy_shot(int e, int id, int category, double x, double y, double power, int attributes,
                                     int marker);
IMP("shot_move") int hod_shot_move(int s, double vx, double vy);
IMP("shot_place") int hod_shot_place(int s, double x, double y);
IMP("shot_end") int hod_shot_end(int s, int die);
IMP("shot_keep") int hod_shot_keep(int s, int on);
IMP("spawn_shot") int hod_spawn_shot(int s, int kind, int id, double x, double y, int dir, int level);
IMP("shot_owner") int hod_shot_owner(int s);
IMP("get_num") double hod_get_num(int h, const char* name, int len);

static int th_n, th_e, th_len, th_moved, th_shot, th_shot_xy, th_x;
static char th_id[16];
static int dy_n;
static int st_n, st_len, st_moved, st_placed, st_kept, st_owner, st_spawn, st_ended;
static char st_id[16];

static void think(int e, double dt) {
  (void)dt;
  th_n++;
  th_e = e;
  th_len = hod_decl_id(e, th_id, sizeof th_id);
  th_x = (int)hod_get_num(e, "x", 1);
  th_moved = hod_enemy_move(e, 30, -5);
  th_shot = hod_enemy_shot(e, 7, 11, __builtin_nan(""), __builtin_nan(""), 1.0, 0x40000000, 0);
  th_shot_xy = hod_enemy_shot(e, 7, 11, 10, -20.5, 2.0, 0x40004042, 0x123456);
}
static int dying(int e) {
  (void)e;
  dy_n++;
  return 45 | 0x10000;   // (45 ticks, the template beside)
}
static void shot_think(int s, double dt) {
  (void)dt;
  st_n++;
  st_len = hod_decl_id(s, st_id, sizeof st_id);
  st_moved = hod_shot_move(s, 3, 4);
  st_placed = hod_shot_place(s, 5, 6);
  st_kept = hod_shot_keep(s, 1);
  st_owner = hod_shot_owner(s);
  st_spawn = hod_spawn_shot(s, 11, 5, __builtin_nan(""), __builtin_nan(""), 0, -1);
  st_ended = hod_shot_end(s, 1);
}
EXP("hod_init") void hod_init(void) {
  hod_on("think", 5, (int)think, 0);
  hod_on("dying", 5, (int)dying, 0);
  hod_on("shot_think", 10, (int)shot_think, 0);
}
EXP("g_th_n") int g_th_n(void) { return th_n; }
EXP("g_th_e") int g_th_e(void) { return th_e; }
EXP("g_th_len") int g_th_len(void) { return th_len; }
EXP("g_th_id0") int g_th_id0(void) { return th_id[0]; }
EXP("g_th_x") int g_th_x(void) { return th_x; }
EXP("g_th_moved") int g_th_moved(void) { return th_moved; }
EXP("g_th_shot") int g_th_shot(void) { return th_shot; }
EXP("g_th_shot_xy") int g_th_shot_xy(void) { return th_shot_xy; }
EXP("g_dy_n") int g_dy_n(void) { return dy_n; }
EXP("g_st_n") int g_st_n(void) { return st_n; }
EXP("g_st_len") int g_st_len(void) { return st_len; }
EXP("g_st_id0") int g_st_id0(void) { return st_id[0]; }
EXP("g_st_moved") int g_st_moved(void) { return st_moved; }
EXP("g_st_placed") int g_st_placed(void) { return st_placed; }
EXP("g_st_kept") int g_st_kept(void) { return st_kept; }
EXP("g_st_owner") int g_st_owner(void) { return st_owner; }
EXP("g_st_spawn") int g_st_spawn(void) { return st_spawn; }
EXP("g_st_ended") int g_st_ended(void) { return st_ended; }
// outside the enemy's own think: enemy_shot answers 0 (as Lua's false)
EXP("late_shot") int late_shot_fn(void) { return hod_enemy_shot(th_e, 7, 11, 0, 0, 1.0, 0, 0); }
EXP("kill") int kill(void) { return hod_enemy_kill(th_e); }
EXP("bad_cat") int bad_cat(void) { return hod_enemy_shot(th_e, 7, 12, 0, 0, 1.0, 0, 0); }   // (traps: category 0..11)
