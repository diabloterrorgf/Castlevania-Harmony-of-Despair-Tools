// AddressSanitizer fuzz of the WASM pre-validator (tools/hodproxy/behaviour/bh_wasmcheck.h): byte flips, inserts,
// cuts of out\testmod.wasm, each in an exact-size heap buffer so any read past the end trips ASan.
// build: build_fuzz.cmd; run from tools\hodproxy\tests\harness: out\fuzz_precheck.exe [iterations]
#include <cstdio>
#include <cstdlib>
#include <vector>
#include "../../../../tools/hodproxy/behaviour/bh_wasmcheck.h"

int main(int argc, char** argv) {
  FILE* f = fopen("out\\testmod.wasm", "rb");
  if (!f) return printf("no testmod.wasm\n"), 2;
  std::vector<uint8_t> base;
  int c;
  while ((c = fgetc(f)) != EOF) base.push_back((uint8_t)c);
  fclose(f);
  long iters = argc > 1 ? atol(argv[1]) : 300000;
  uint32_t seed = 987654321u;
  auto rnd = [&]() { seed = seed * 1103515245u + 12345u; return seed >> 8; };
  long passed = 0;
  for (long i = 0; i < iters; i++) {
    std::vector<uint8_t> m = base;
    int edits = 1 + rnd() % 6;
    for (int k = 0; k < edits; k++) {
      uint32_t at = 8 + rnd() % (uint32_t)(m.size() - 8);
      switch (rnd() % 4) {
        case 0: case 1: m[at] = (uint8_t)rnd(); break;
        case 2: m.insert(m.begin() + at, (uint8_t)rnd()); break;
        case 3: if (m.size() > 9) m.erase(m.begin() + at); break;
      }
    }
    if (rnd() % 8 == 0) m.resize(rnd() % m.size());
    uint8_t* buf = (uint8_t*)malloc(m.size() ? m.size() : 1);
    if (!m.empty()) memcpy(buf, m.data(), m.size());
    char why[96];
    passed += bh::wasm_precheck(buf, (uint32_t)m.size(), why, sizeof why);
    free(buf);
  }
  printf("%ld iterations, %ld passed, no ASan report\n", iters, passed);
  return 0;
}
