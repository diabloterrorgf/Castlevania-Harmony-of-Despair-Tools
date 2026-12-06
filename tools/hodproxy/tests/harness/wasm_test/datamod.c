// The hod.data imports' test module (test_bh_data.cpp): clang --target=wasm32 -mcpu=mvp -nostdlib
#define IMP(n) __attribute__((import_module("hod"), import_name(n)))
#define EXP(n) __attribute__((export_name(n)))

IMP("data") int hod_data(const char* name, int nl, const char* path, int pl, char* buf, int bl);
IMP("data_num") double hod_data_num(const char* name, int nl, const char* path, int pl);
IMP("data_len") int hod_data_len(const char* name, int nl, const char* path, int pl);
IMP("data_str") int hod_data_str(const char* name, int nl, const char* path, int pl, char* buf, int bl);
IMP("data_key") int hod_data_key(const char* name, int nl, const char* path, int pl, int i, char* buf, int bl);
IMP("log") void hod_log(int level, const char* p, int len);

static int slen(const char* s) {
  int n = 0;
  while (s[n]) n++;
  return n;
}

static const char* const kPaths[] = {"", "/a", "/b", "/b/0", "/c", "/e", "/zz", "/b/01", "/x~1y", "/n/deep/0/k"};
static const char kName[] = "cfg";
static char buf[512];
static char big[4096];

EXP("bufptr") int bufptr(void) { return (int)buf; }
EXP("json") int json(int pi, int cap) { return hod_data(kName, 3, kPaths[pi], slen(kPaths[pi]), buf, cap); }
EXP("num") double num(int pi) { return hod_data_num(kName, 3, kPaths[pi], slen(kPaths[pi])); }
EXP("len") int len(int pi) { return hod_data_len(kName, 3, kPaths[pi], slen(kPaths[pi])); }
EXP("str") int str(int pi, int cap) { return hod_data_str(kName, 3, kPaths[pi], slen(kPaths[pi]), buf, cap); }
EXP("key") int key(int pi, int i, int cap) { return hod_data_key(kName, 3, kPaths[pi], slen(kPaths[pi]), i, buf, cap); }
EXP("noname") int noname(void) { return hod_data("nope", 4, "", 0, buf, 512); }
EXP("bigjson") int bigjson(void) { return hod_data("big", 3, "", 0, buf, 0); }
EXP("badname") int badname(void) { return hod_data(big, 41, "", 0, buf, 512); }
EXP("oob") int oob(void) { return hod_data(kName, 3, "", 0, (char*)0x7FFFFF00, 1024); }
EXP("logmany") void logmany(void) {
  volatile char* b = big;   // (volatile: no memset call, which -nostdlib can't link)
  for (int i = 0; i < 4096; i++) b[i] = 'x';
  for (int i = 0; i < 1000; i++) hod_log(1, big, 4096);
}

// hod.bytes (bh_bytes.h): the binary file "sp"
IMP("bytes_len") int hod_bytes_len(const char* name, int nl);
IMP("bytes_read") int hod_bytes_read(const char* name, int nl, int off, char* dst, int len);
EXP("blen") int blen(int which) { return which ? hod_bytes_len("zz", 2) : hod_bytes_len("sp", 2); }
EXP("bread") int bread(int off, int len) { return hod_bytes_read("sp", 2, off, buf, len); }
EXP("bneg") int bneg(void) { return hod_bytes_read("sp", 2, -1, buf, 4); }
