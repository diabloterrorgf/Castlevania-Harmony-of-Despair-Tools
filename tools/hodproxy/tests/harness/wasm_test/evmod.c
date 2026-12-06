// The events' test module (test_bh_events.cpp): clang --target=wasm32 -mcpu=mvp -nostdlib
#define IMP(n) __attribute__((import_module("hod"), import_name(n)))
#define EXP(n) __attribute__((export_name(n)))

IMP("on") int hod_on(const char* name, int len, int fn, int order);
IMP("log") void hod_log(int level, const char* p, int len);

static volatile int g_frames, g_ticks, g_starts, g_starts2, g_ends, g_stage_frames, g_last_player;
static volatile double g_dt;

static void on_frame(int player, double dt) {
  g_frames++;
  g_last_player = player;
  g_dt = dt;
  hod_log(1, "chain B5", 8);   // (the chain order across mods: the test reads the log's order)
}
static void on_tick(int player, double dt) {
  (void)player;
  (void)dt;
  g_ticks++;
}
static void on_stage_frame(int player, double dt) {
  (void)player;
  (void)dt;
  g_stage_frames++;
}
static void on_end(void) { g_ends++; }
static void on_start(void) {
  g_starts++;
  // (order -5: inserted before every handler of this module, shifting on_start2's slot while the chain runs)
  hod_on("frame", 5, (int)(unsigned long)on_stage_frame, -5);
}
static void on_start2(void) { g_starts2++; }
static void bad_sig(int a) { (void)a; }

EXP("hod_init") void hod_init(void) {
  hod_on("frame", 5, (int)(unsigned long)on_frame, 5);
  hod_on("tick", 4, (int)(unsigned long)on_tick, 0);
  hod_on("stage_start", 11, (int)(unsigned long)on_start, 0);
  hod_on("stage_start", 11, (int)(unsigned long)on_start2, 0);
  hod_on("stage_end", 9, (int)(unsigned long)on_end, 0);
}
EXP("late_on") int late_on(void) { return hod_on("frame", 5, (int)(unsigned long)on_frame, 0); }
EXP("bad_on") int bad_on(void) { return hod_on("frame", 5, (int)(unsigned long)bad_sig, 0); }
static void on_cost(int p, int item, double cost) { (void)p, (void)item, (void)cost; }
EXP("hurt_on") int hurt_on(void) { return hod_on("subweapon_cost", 14, (int)(unsigned long)on_cost, 0); }   // (v0.35: accepted, v(iiF))
EXP("cost_bad_sig") int cost_bad_sig(void) { return hod_on("subweapon_cost", 14, (int)(unsigned long)on_frame, 0); }   // (v(iF): a wrong signature)
EXP("off_on") int off_on(void) { return hod_on("character_off", 13, (int)(unsigned long)on_frame, 0); }   // (never emitted: still refused)
EXP("frames") int frames(void) { return g_frames; }
EXP("ticks") int ticks(void) { return g_ticks; }
EXP("starts") int starts(void) { return g_starts; }
EXP("starts2") int starts2(void) { return g_starts2; }
EXP("ends") int ends(void) { return g_ends; }
EXP("stage_frames") int stage_frames(void) { return g_stage_frames; }
EXP("last_player") int last_player(void) { return g_last_player; }
EXP("dt_ms") int dt_ms(void) { return (int)(g_dt * 1000 + 0.5); }

// the item-5 events (test_wasm_skills): cast answers 2 (refuse) for index 3, 1 (handled) for 4
static volatile int g_casts, g_equips, g_anims, g_menus, g_befores, g_cast_player, g_equip_item, g_menu_screen;
static int on_cast(int player, int kind, int index, int level) {
  (void)kind;
  (void)level;
  g_casts++;
  g_cast_player = player;
  return index == 3 ? 2 : index == 4 ? 1 : 0;
}
static int on_preload(int player, int kind, int index) {
  (void)player;
  (void)kind;
  return index == 9;
}
static void on_equip(int player, int slot, int item) {
  (void)player;
  (void)slot;
  g_equips++;
  g_equip_item = item;
}
static void on_anim(int player, int clip, int frame, int motion) {
  (void)player;
  (void)clip;
  (void)frame;
  (void)motion;
  g_anims++;
}
static void on_menu(int screen, int who) {
  (void)who;
  g_menus++;
  g_menu_screen = screen;
}
static void on_before(int player, double dt) {
  (void)dt;
  if (player) g_befores++;
}
EXP("skills_on") int skills_on(void) {
  return hod_on("cast", 4, (int)(unsigned long)on_cast, 0) + hod_on("cast_preload", 12, (int)(unsigned long)on_preload, 0) +
         hod_on("equip", 5, (int)(unsigned long)on_equip, 0) + hod_on("anim", 4, (int)(unsigned long)on_anim, 0) +
         hod_on("menu", 4, (int)(unsigned long)on_menu, 0) + hod_on("before_update", 13, (int)(unsigned long)on_before, 0);
}
EXP("bad_cast_on") int bad_cast_on(void) { return hod_on("cast", 4, (int)(unsigned long)on_equip, 0); }
EXP("casts") int casts(void) { return g_casts; }
EXP("cast_player") int cast_player(void) { return g_cast_player; }
EXP("equips") int equips(void) { return g_equips; }
EXP("equip_item") int equip_item(void) { return g_equip_item; }
EXP("anims") int anims(void) { return g_anims; }
EXP("menus") int menus(void) { return g_menus; }
EXP("menu_screen") int menu_screen(void) { return g_menu_screen; }
EXP("befores") int befores(void) { return g_befores; }
