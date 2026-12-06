// Status, cast_skill, soul_orb and exists (Familiars G6, G7, G8) from WebAssembly: test_bh_game's test_skills_wasm.
// Player 0's after_update (first time): has_status, cure_status, a skill object and an orb (from the first enemy box),
// exists on both, logged; at its 2nd update has_status with status 3 (traps: the mod goes off).
#define IMP(n) __attribute__((import_module("hod"), import_name(n)))
#define EXP(n) __attribute__((export_name(n)))

IMP("on") int hod_on(const char* name, int len, int fn, int order);
IMP("log") void hod_log(int level, const char* p, int len);
IMP("get_num") double hod_get_num(int p, const char* name, int len);
IMP("enemy_boxes") int hod_enemy_boxes(double x, double y, double hw, double hh, int enemy, double* dst, int max);
IMP("has_status") int hod_has_status(int p, int status);
IMP("cure_status") int hod_cure_status(int p, int status);
IMP("cast_skill") int hod_cast_skill(int p, int kind, int index, int level, double x, double y, int dir);
IMP("soul_orb") int hod_soul_orb(int enemy, int p, double x, double y);
IMP("exists") int hod_exists(int h);

static char* put_int(char* o, long long v) {
  char t[24];
  int n = 0;
  if (v < 0) *o++ = '-', v = -v;
  do t[n++] = (char)('0' + v % 10), v /= 10; while (v);
  while (n) *o++ = t[--n];
  return o;
}
static char* put_str(char* o, const char* s) { while (*s) *o++ = *s++; return o; }
static double g_box[8 * 8];
static int g_updates;

static void on_update(int p, double dt) {
  (void)dt;
  if (hod_get_num(p, "index", 5) != 0) return;
  g_updates++;
  if (g_updates == 2) {
    hod_has_status(p, 3);
    return;
  }
  int n = hod_enemy_boxes(100, 200, 50, 40, 0, g_box, 8);
  int s = hod_cast_skill(p, 5, 2, 1, 100, 200, 1);   // (cast kind 5, spell: game kind 8)
  int orb = n ? hod_soul_orb((int)g_box[0], p, 5, 6) : 0;
  char m[160], *o = m;
  o = put_str(o, "skills: status ");
  o = put_int(o, hod_has_status(p, 0));
  o = put_int(o, hod_has_status(p, 2));
  o = put_str(o, " cure ");
  o = put_int(o, hod_cure_status(p, 2));
  o = put_str(o, " skill ");
  o = put_int(o, s != 0);
  o = put_int(o, hod_exists(s));
  o = put_str(o, " orb ");
  o = put_int(o, orb != 0);
  o = put_int(o, hod_exists(orb));
  o = put_str(o, " none ");
  o = put_int(o, hod_exists(0));
  hod_log(1, m, (int)(o - m));
}

EXP("hod_init") void hod_init(void) { hod_on("after_update", 12, (int)(unsigned long)on_update, 0); }
