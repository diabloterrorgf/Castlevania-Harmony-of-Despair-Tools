// G1: the C side of the injection pass's differential test (tools/hodlib/test_wasminject.py).
//   test_bh_inject <folder>
// For every <name>.wasm in the folder: wasm_precheck; refused -> <name>.chk (the reason); accepted -> <name>.gas (the
// normal copy, wasm_inject_gas) and <name>.pure (wasm_inject_pure), or <name>.gas.err / <name>.pure.err (the reason),
// and the precheck again on each output -> <name>.gas.rechk / <name>.pure.rechk when it refuses one.
// The Python reference (tools/hodlib/wasminject.py) must give byte-identical outputs and the same refusals.
#include <windows.h>
#include <cstdio>
#include <cstdlib>
#include <string>
#include "../../../../tools/hodproxy/behaviour/bh_wasminject.h"

static void put(const std::string& path, const void* p, size_t n) {
  FILE* f = fopen(path.c_str(), "wb");
  if (f) fwrite(p, 1, n, f), fclose(f);
}

int main(int argc, char** argv) {
  if (argc != 2) return fprintf(stderr, "usage: test_bh_inject <folder>\n"), 2;
  std::string dir = argv[1];
  WIN32_FIND_DATAA fd;
  HANDLE h = FindFirstFileA((dir + "\\*.wasm").c_str(), &fd);
  if (h == INVALID_HANDLE_VALUE) return printf("no .wasm files\n"), 1;
  int n = 0, acc = 0;
  do {
    std::string base = dir + "\\" + std::string(fd.cFileName, strlen(fd.cFileName) - 5);
    FILE* f = fopen((base + ".wasm").c_str(), "rb");
    if (!f) continue;
    fseek(f, 0, SEEK_END);
    long len = ftell(f);
    fseek(f, 0, SEEK_SET);
    uint8_t* b = (uint8_t*)malloc(len > 0 ? (size_t)len : 1);
    size_t got = b ? fread(b, 1, (size_t)len, f) : 0;
    fclose(f);
    n++;
    char why[128];
    if (!b || got != (size_t)len || !bh::wasm_precheck(b, (uint32_t)len, why, sizeof why)) {
      put(base + ".chk", why, strlen(why));
      free(b);
      continue;
    }
    acc++;
    for (int pure = 0; pure < 2; pure++) {
      uint32_t ol = 0;
      const char* err = nullptr;
      uint8_t* o = pure ? bh::wasm_inject_pure(b, (uint32_t)len, &ol, &err) : bh::wasm_inject_gas(b, (uint32_t)len, &ol, &err);
      std::string ext = pure ? ".pure" : ".gas";
      if (!o) {
        put(base + ext + ".err", err, strlen(err));
        continue;
      }
      put(base + ext, o, ol);
      char w2[128];
      if (!bh::wasm_precheck(o, ol, w2, sizeof w2)) put(base + ext + ".rechk", w2, strlen(w2));
      free(o);
    }
    free(b);
  } while (FindNextFileA(h, &fd));
  FindClose(h);
  printf("%d modules, %d accepted\n", n, acc);
  return 0;
}
