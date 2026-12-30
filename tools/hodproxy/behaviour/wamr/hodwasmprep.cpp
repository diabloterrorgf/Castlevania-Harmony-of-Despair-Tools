// hodwasmprep: the proxy's own precheck and AOT gas pass (bh_wasmcheck.h, bh_wasminject.h) as a command, so a dev
// .aot is made from exactly the bytes the proxy keys (WASM_LOADTIME_COMPILE.md C2). Dev only.
//   hodwasmprep [--pure] <module.wasm> <out folder>   (--pure: the pure pool's copy, wasm_inject_pure) writes <out folder>\<key>.wasm and prints the key
// wamr\make_aot.py then compiles every <key>.wasm in the folder to <key>.aot + <key>.aot.fnv.
#ifdef _WIN32
#include <windows.h>
#define SEP "\\"
#else   // (Linux: tools/build_linux_helpers.sh; the same bytes, so the same keys)
#define MAX_PATH 4096
#define SEP "/"
#endif
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include "../bh_wasminject.h"

int main(int argc, char** argv) {
  bool pure = argc == 4 && !strcmp(argv[1], "--pure");   // (the pure-function pool's copy, §14)
  if (pure) argv++, argc--;
  if (argc != 3) {
    fprintf(stderr, "usage: hodwasmprep [--pure] <module.wasm> <out folder>\n");
    return 2;
  }
  FILE* f = fopen(argv[1], "rb");
  if (!f) return fprintf(stderr, "hodwasmprep: can't read %s\n", argv[1]), 1;
  fseek(f, 0, SEEK_END);
  long n = ftell(f);
  fseek(f, 0, SEEK_SET);
  if (n <= 0 || n > (4l << 20)) return fprintf(stderr, "hodwasmprep: bad size\n"), 1;
  uint8_t* b = (uint8_t*)malloc((size_t)n);
  if (!b || fread(b, 1, (size_t)n, f) != (size_t)n) return fprintf(stderr, "hodwasmprep: read failed\n"), 1;
  fclose(f);
  char why[96];
  if (!bh::wasm_precheck(b, (uint32_t)n, why, sizeof why)) return fprintf(stderr, "hodwasmprep: refused: %s\n", why), 1;
  uint32_t plen = 0;
  const char* err = nullptr;
  uint8_t* p = pure ? bh::wasm_inject_pure(b, (uint32_t)n, &plen, &err) : bh::wasm_inject_gas(b, (uint32_t)n, &plen, &err);
  if (!p) return fprintf(stderr, "hodwasmprep: %s\n", err), 1;
  unsigned long long key = (unsigned long long)bh::wi_fnv64(p, plen);
  char out[MAX_PATH + 32];
  snprintf(out, sizeof out, "%s" SEP "%016llx.wasm", argv[2], key);
  FILE* o = fopen(out, "wb");
  if (!o || fwrite(p, 1, plen, o) != plen) return fprintf(stderr, "hodwasmprep: can't write %s\n", out), 1;
  fclose(o);
  printf("%016llx\n", key);
  return 0;
}
