// hod.mastery from WebAssembly (spec v0.69): test_bh_game's test_mastery_wasm. Player 0's 2nd after_update logs its own
// sub-weapon 5's points, character 10's glyph 3, character 16's beast 49, index 50 (-1) and the remote player's (-1);
// its 3rd asks with kind 1 (a weapon: no mastery), which traps.
#define IMP(n) __attribute__((import_module("hod"), import_name(n)))
#define EXP(n) __attribute__((export_name(n)))

IMP("on") int hod_on(const char* name, int len, int fn, int order);
IMP("log") void hod_log(int level, const char* p, int len);
IMP("get_num") double hod_get_num(int p, const char* name, int len);
IMP("mastery") int hod_mastery(int p, int character, int kind, int index);

static char* put_int(char* o, long long v) {
  char t[24];
  int n = 0;
  if (v < 0) *o++ = '-', v = -v;
  do t[n++] = (char)('0' + v % 10), v /= 10; while (v);
  while (n) *o++ = t[--n];
  return o;
}
static char* put_str(char* o, const char* s) { while (*s) *o++ = *s++; return o; }
static int g_updates, g_remote;

static void on_update(int p, double dt) {
  (void)dt;
  if (hod_get_num(p, "index", 5) != 0) {
    g_remote = p;
    return;
  }
  if (++g_updates == 3) {
    hod_mastery(p, 0, 1, 0);
    return;
  }
  if (g_updates != 2) return;   // (the 1st: player 1 has not updated yet, so its handle is unknown)
  char m[120], *o = m;
  o = put_str(o, "mastery: ");
  o = put_int(o, hod_mastery(p, 0, 2, 5));
  o = put_str(o, " ");
  o = put_int(o, hod_mastery(0, 10, 6, 3));
  o = put_str(o, " ");
  o = put_int(o, hod_mastery(0, 16, 8, 49));
  o = put_str(o, " ");
  o = put_int(o, hod_mastery(p, 0, 2, 50));
  o = put_str(o, " ");
  o = put_int(o, g_remote ? hod_mastery(g_remote, 0, 2, 5) : -2);
  hod_log(1, m, (int)(o - m));
}

EXP("hod_init") void hod_init(void) { hod_on("after_update", 12, (int)(unsigned long)on_update, 0); }
