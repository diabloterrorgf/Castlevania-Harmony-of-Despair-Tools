// hod.equip (DSS G2) from WebAssembly: test_bh_game_equip.inc's test_equip_wasm. Player 1's after_update keeps its
// handle; player 0's 2nd: equip slot 12 = 0x6DB for itself and for the remote copy, logged "equip: <p0> <p1>"; its
// 5th: slot 15 (traps: the mod goes off).
#define IMP(n) __attribute__((import_module("hod"), import_name(n)))
#define EXP(n) __attribute__((export_name(n)))

IMP("on") int hod_on(const char* name, int len, int fn, int order);
IMP("log") void hod_log(int level, const char* p, int len);
IMP("get_num") double hod_get_num(int p, const char* name, int len);
IMP("equip") int hod_equip(int p, int slot, int item);
IMP("drain_hp") int hod_drain_hp(int p, double hp);
IMP("clear_enemy_shots") int hod_clear_enemy_shots(int p, int radius, int dx, int dy);

static int g_updates, g_p1;

static void on_update(int p, double dt) {
  (void)dt;
  if (hod_get_num(p, "index", 5) != 0) {
    g_p1 = p;
    return;
  }
  g_updates++;
  if (g_updates == 2) {
    char m[16] = "equip: x y";
    m[7] = (char)('0' + hod_equip(p, 12, 0x6DB));
    m[9] = (char)('0' + (g_p1 ? hod_equip(g_p1, 12, 0x6DB) : 9));
    hod_log(1, m, 10);
  } else if (g_updates == 3) {   // (DSS step 4: drain_hp, clear_enemy_shots; the remote copy gets 0)
    char m[16] = "drain: a b c";
    m[7] = (char)('0' + hod_drain_hp(p, 10));
    m[9] = (char)('0' + hod_clear_enemy_shots(p, 32, 0, -26));
    m[11] = (char)('0' + (g_p1 ? hod_drain_hp(g_p1, 10) : 9));
    hod_log(1, m, 12);
  } else if (g_updates == 5) {
    hod_equip(p, 15, 1);
  }
}

EXP("hod_init") void hod_init(void) { hod_on("after_update", 12, (int)(unsigned long)on_update, 0); }
