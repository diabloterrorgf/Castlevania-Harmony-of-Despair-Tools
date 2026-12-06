// The hod.store imports' test module (test_bh_store.cpp): clang --target=wasm32 -mcpu=mvp -nostdlib
#define IMP(n) __attribute__((import_module("hod"), import_name(n)))
#define EXP(n) __attribute__((export_name(n)))

IMP("store_ready") int hod_store_ready(void);
IMP("store_get") int hod_store_get(const char* k, int kl, char* buf, int bl);
IMP("store_set") int hod_store_set(const char* k, int kl, const char* j, int jl);
IMP("store_keys") int hod_store_keys(char* buf, int bl);
IMP("store_clear") int hod_store_clear(void);
IMP("store_version") int hod_store_version(void);
IMP("store_set_version") int hod_store_set_version(int v);
IMP("store_status") int hod_store_status(void);
IMP("store_flush") int hod_store_flush(void);
IMP("store_size") int hod_store_size(int* out);
IMP("store_writable") int hod_store_writable(void);

static int slen(const char* s) {
  int n = 0;
  while (s[n]) n++;
  return n;
}

static char buf[1024];
static int sz[2];
static const char* const kJson[] = {"{\"b\":2.5,\"a\":\"x\"}", "{\"t\":{\"deep\":1}}", "nope", "true", "null",
                                    "[1,2]"};

EXP("bufptr") int bufptr(void) { return (int)buf; }
EXP("ready") int ready(void) { return hod_store_ready(); }
EXP("status") int status(void) { return hod_store_status(); }
EXP("writable") int writable(void) { return hod_store_writable(); }
EXP("set") int set(int ji) { return hod_store_set("w", 1, kJson[ji], slen(kJson[ji])); }
EXP("del") int del(void) { return hod_store_set("w", 1, "", 0); }
EXP("badkey") int badkey(void) { return hod_store_set("W!", 2, "1", 1); }
EXP("get") int get(int cap) { return hod_store_get("w", 1, buf, cap); }
EXP("keys") int keys(int cap) { return hod_store_keys(buf, cap); }
EXP("clear") int clear(void) { return hod_store_clear(); }
EXP("ver") int ver(void) { return hod_store_version(); }
EXP("setver") int setver(int v) { return hod_store_set_version(v); }
EXP("flush") int flush(void) { return hod_store_flush(); }
EXP("size") int size(void) {
  hod_store_size(sz);
  return sz[0] * 100000 + sz[1] / 1024;
}
EXP("set_then_trap") void set_then_trap(void) {
  hod_store_set("w", 1, "7", 1);
  __builtin_trap();
}
EXP("oob") int oob(void) { return hod_store_get("w", 1, (char*)0x7FFFFF00, 1024); }
