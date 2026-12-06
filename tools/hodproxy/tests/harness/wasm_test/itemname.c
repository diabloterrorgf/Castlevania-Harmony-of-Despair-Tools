// hod.item_name from WebAssembly: test_bh_game_itemname.inc's test_itemname_wasm. hod_init: item_name_text(0x7D5,
// "Vampire Killer"), item_name(0x7D6, 7), item_name_text(0x7D7, "x") then item_name_text(0x7D7, 0, -1) (withdrawn),
// logs "names: <r1> <r2> <r3>"; player 0's 1st after_update: item_name_text(1, "caf\xC3\xA9") traps.
#define IMP(n) __attribute__((import_module("hod"), import_name(n)))
#define EXP(n) __attribute__((export_name(n)))
IMP("on") int hod_on(const char* name, int len, int fn, int order);
IMP("log") void hod_log(int level, const char* p, int len);
IMP("get_num") double hod_get_num(int p, const char* name, int len);
IMP("item_name") int hod_item_name(int item, int id);
IMP("item_name_text") int hod_item_name_text(int item, const char* s, int len);
static void on_update(int p, double dt) {
  (void)dt;
  if (hod_get_num(p, "index", 5) != 0) return;
  hod_item_name_text(1, "caf\xC3\xA9", 5);
}
EXP("hod_init") void hod_init(void) {
  char m[16] = "names: x y z";
  m[7] = (char)('0' + hod_item_name_text(0x7D5, "Vampire Killer", 14));
  m[9] = (char)('0' + hod_item_name(0x7D6, 7));
  hod_item_name_text(0x7D7, "x", 1);
  m[11] = (char)('0' + hod_item_name_text(0x7D7, 0, -1));
  hod_log(1, m, 12);
  hod_on("after_update", 12, (int)(unsigned long)on_update, 0);
}
