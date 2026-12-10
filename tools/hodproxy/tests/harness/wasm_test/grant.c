// hod.modify_item from WebAssembly: test_bh_game_grant.inc's test_grant_wasm. Player 1's after_update keeps its handle;
// player 0's 2nd: modify_item(p, -1, 56, 2) (the id form), (p, 3, 5, -1) (the kind form: the declared sword), a change
// of 0 and the remote copy, logged "grant: a b c d"; its 5th: an undeclared item (traps: the mod goes off).
#define IMP(n) __attribute__((import_module("hod"), import_name(n)))
#define EXP(n) __attribute__((export_name(n)))

IMP("on") int hod_on(const char* name, int len, int fn, int order);
IMP("log") void hod_log(int level, const char* p, int len);
IMP("get_num") double hod_get_num(int p, const char* name, int len);
IMP("modify_item") int hod_modify_item(int p, int kind, int index, int change);

static int g_updates, g_p1;

static void on_update(int p, double dt) {
  (void)dt;
  if (hod_get_num(p, "index", 5) != 0) {
    g_p1 = p;
    return;
  }
  g_updates++;
  if (g_updates == 2) {
    char m[16] = "grant: a b c d";
    m[7] = (char)('0' + hod_modify_item(p, -1, 56, 2));
    m[9] = (char)('0' + hod_modify_item(p, 3, 5, -1));
    m[11] = (char)('0' + hod_modify_item(p, -1, 56, 0));
    m[13] = (char)('0' + (g_p1 ? hod_modify_item(g_p1, -1, 56, 1) : 9));
    hod_log(1, m, 14);
  } else if (g_updates == 5) {
    hod_modify_item(p, -1, 999, 1);
  }
}

EXP("hod_init") void hod_init(void) { hod_on("after_update", 12, (int)(unsigned long)on_update, 0); }
