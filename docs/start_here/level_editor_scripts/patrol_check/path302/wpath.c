// Owed game test 302 (ENEMY_PATROL_PATHS.md §8), the WASM half: the test mod zz-path-enemy's enemy "wpath" (a Bat
// clone, think instead) follows its patrol path through enemy_path(e, 0, flying 1, dst), passing vx, vy to
// enemy_move. The WASM think reaches every declaration of the mod, so it skips all but "wpath" (decl_id). Logs
// "path302 wasm: ..." lines: each state change and one every 2 s. Built by make_path302_mod.py (toolchain clang).
#define IMP(n) __attribute__((import_module("hod"), import_name(n)))
#define EXP(n) __attribute__((export_name(n)))
IMP("on") int hod_on(const char* name, int len, int fn, int order);
IMP("log") void hod_log(int level, const char* p, int len);
IMP("kind") int hod_kind(int h);
IMP("get_num") double hod_get_num(int h, const char* name, int len);
IMP("decl_id") int hod_decl_id(int h, char* dst, int cap);
IMP("enemy_move") int hod_enemy_move(int e, double vx, double vy);
IMP("enemy_path") int hod_enemy_path(int e, double speed, int flying, double* dst);
IMP("enemy_sprite") int hod_enemy_sprite(int e, int has, int anim, int flip, int shown, int palette);

#define MAX_EN 8
static char g_line[200];
static int g_n;
static void l_str(const char* s) {
  for (int i = 0; s[i] && g_n < 190; i++) g_line[g_n++] = s[i];
}
static void l_int(long long v) {
  char t[24];
  int k = 0, neg = v < 0;
  unsigned long long u = neg ? (unsigned long long)(-v) : (unsigned long long)v;
  do {
    t[k++] = (char)('0' + u % 10);
    u /= 10;
  } while (u && k < 22);
  if (neg && g_n < 190) g_line[g_n++] = '-';
  while (k && g_n < 190) g_line[g_n++] = t[--k];
}
static void l_num(double v) {   // one decimal
  if (!(v == v) || v > 1e7 || v < -1e7) {
    l_str("?");
    return;
  }
  long long t = (long long)(v * 10 + (v < 0 ? -0.5 : 0.5));
  if (t < 0) {
    l_str("-");
    t = -t;
  }
  l_int(t / 10);
  l_str(".");
  l_int(t % 10);
}
static void l_end(void) { hod_log(1, g_line, g_n); }

typedef struct {
  int h, f, st, id;
} Enemy;
static Enemy g_en[MAX_EN];
static int g_seen;
static double g_v[2];

static Enemy* row(int e) {
  Enemy* free_row = 0;
  for (int i = 0; i < MAX_EN; i++) {
    if (g_en[i].h == e) return &g_en[i];
    if (!free_row && (!g_en[i].h || hod_kind(g_en[i].h) != 2)) free_row = &g_en[i];
  }
  if (free_row) {
    free_row->h = e;
    free_row->f = 0;
    free_row->st = -9;
    free_row->id = ++g_seen;
  }
  return free_row;
}

static void think(int e, double dt) {
  (void)dt;
  char id[16];
  int len = hod_decl_id(e, id, sizeof id);
  if (len != 5 || id[0] != 'w' || id[1] != 'p') return;   // ("wpath" only)
  Enemy* r = row(e);
  if (!r) return;
  r->f++;
  int k = hod_enemy_path(e, 0.0, 1, g_v);
  if (k == 1)
    hod_enemy_move(e, g_v[0], g_v[1]);
  else
    hod_enemy_move(e, 0.0, 0.0);
  // (the picture is the script's to choose: the path only gives the velocity. Set it when the state changes, or the
  // enemy slides in whatever picture it had: the Bat template's flight is animation 1 (has bit 1: anim only))
  if (k != r->st && (k == 1 || r->st == -9)) hod_enemy_sprite(e, 1, 1, 0, 0, 0);
  if (k != r->st || r->f % 120 == 1) {
    g_n = 0;
    l_str("path302 wasm: #");
    l_int(r->id);
    l_str(" f=");
    l_int(r->f);
    l_str(" x=");
    l_num(hod_get_num(e, "x", 1));
    l_str(" y=");
    l_num(hod_get_num(e, "y", 1));
    l_str(" k=");
    l_int(k);
    l_str(" vx=");
    l_num(g_v[0]);
    l_str(" vy=");
    l_num(g_v[1]);
    l_end();
    r->st = k;
  }
}

EXP("hod_init") void hod_init(void) {
  int a = hod_on("think", 5, (int)think, 0);
  g_n = 0;
  l_str("path302 wasm: loaded, think registered=");
  l_int(a);
  l_end();
}
