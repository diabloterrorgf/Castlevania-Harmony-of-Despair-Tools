// hod.add_status from WebAssembly: test_bh_game's test_add_status_wasm. Player 0's first after_update queues poison
// with 7 s and curse with the game's time, logged; at its 2nd update stone with 3 s; at its 3rd poison with 4000 s
// (traps: the mod goes off).
#define IMP(n) __attribute__((import_module("hod"), import_name(n)))
#define EXP(n) __attribute__((export_name(n)))

IMP("on") int hod_on(const char* name, int len, int fn, int order);
IMP("log") void hod_log(int level, const char* p, int len);
IMP("get_num") double hod_get_num(int p, const char* name, int len);
IMP("add_status") int hod_add_status(int p, int status, double seconds);

static int g_updates;

static void on_update(int p, double dt) {
  (void)dt;
  if (hod_get_num(p, "index", 5) != 0) return;
  g_updates++;
  if (g_updates == 2) {
    hod_add_status(p, 2, 3);
    return;
  }
  if (g_updates == 3) {
    hod_add_status(p, 0, 4000);
    return;
  }
  if (g_updates > 3) return;
  char m[32] = "addstatus: x x";
  m[11] = (char)('0' + hod_add_status(p, 0, 7));
  m[13] = (char)('0' + hod_add_status(p, 1, 0));
  hod_log(1, m, 14);
}

EXP("hod_init") void hod_init(void) { hod_on("after_update", 12, (int)(unsigned long)on_update, 0); }
