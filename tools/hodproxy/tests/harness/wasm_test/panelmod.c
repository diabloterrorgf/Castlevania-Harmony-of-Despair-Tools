// The script debug panel's test module (test_bh_panel.cpp, spec v0.71): clang --target=wasm32 -mcpu=mvp -nostdlib
#define IMP(n) __attribute__((import_module("hod"), import_name(n)))
#define EXP(n) __attribute__((export_name(n)))

IMP("watch") int hod_watch(const char* name, int nlen, const char* text, int tlen);
IMP("debug_watch") int hod_debug_watch(const char* name, int nlen, const char* text, int tlen);

static int r_ok;
EXP("hod_init") void hod_init(void) {}
EXP("w_ok") int w_ok(void) { return hod_watch("wasm_hp", 7, "120", 3); }
EXP("w_noname") int w_noname(void) { return hod_watch("x", 0, "1", 1); }
EXP("w_longname") int w_longname(void) { return hod_watch("abcdefghijklmnopqrstuvwx", 24, "1", 1); }
EXP("w_bigtext") int w_bigtext(void) { return hod_watch("big", 3, "1", 5000); }
EXP("w_last") int w_last(void) { return r_ok; }
