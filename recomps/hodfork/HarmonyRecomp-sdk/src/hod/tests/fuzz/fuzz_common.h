// openhod: what the reader fuzzers share (fuzz.py): the input, the checks, and libFuzzer's two entry points. A program defines
// kTargets (its targets by name), then uses FUZZ_MAIN.
#pragma once
#include <windows.h>
#undef near
#undef far

#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <string_view>
#include <vector>

namespace {

using Bytes = std::vector<uint8_t>;

#define CHECK(x)                                     \
  do {                                               \
    if (!(x)) {                                      \
      std::fprintf(stderr, "FUZZ CHECK FAILED: %s (line %d)\n", #x, __LINE__); \
      std::fflush(stderr);                           \
      std::abort();                                  \
    }                                                \
  } while (0)

// The input as the readers get it: bytes with nothing readable behind them (libFuzzer's own copy), or text.
struct In {
  const uint8_t* p;
  size_t n;
  std::string_view View() const { return {reinterpret_cast<const char*>(p), n}; }
  std::string Text() const { return std::string(View()); }
  Bytes Vec() const { return Bytes(p, p + n); }
  // Takes numbers off the front.
  uint8_t U8() { return n ? (--n, *p++) : 0; }
  uint16_t U16() { const uint16_t a = U8(); return uint16_t(a << 8 | U8()); }
  uint32_t U32() { const uint32_t a = U16(); return a << 16 | U16(); }
};

void Put32(uint8_t* p, uint32_t v) {
  for (int i = 0; i < 4; ++i) p[i] = uint8_t(v >> (24 - 8 * i));
}
uint32_t Fnv32(const uint8_t* p, size_t n) {  // FNV-1a, as replay_ids.cpp
  uint32_t h = 0x811C9DC5u;
  for (size_t i = 0; i < n; ++i) h = (h ^ p[i]) * 0x01000193u;
  return h;
}

struct Target {
  const char* name;
  void (*run)(In);
};

}  // namespace

#define FUZZ_MAIN \
static const Target* g_target = nullptr;                                         \
extern "C" int LLVMFuzzerInitialize(int*, char***) {                             \
  char name[64] = {};                                                            \
  GetEnvironmentVariableA("HOD_FUZZ_TARGET", name, sizeof name);                 \
  for (const Target& t : kTargets) {                                             \
    if (!std::strcmp(name, "list")) std::printf("%s\n", t.name);                 \
    if (!std::strcmp(name, t.name)) g_target = &t;                               \
  }                                                                              \
  if (!g_target) {                                                               \
    if (std::strcmp(name, "list")) std::fprintf(stderr, "HOD_FUZZ_TARGET: no target \"%s\"\n", name);\
    std::fflush(stdout);                                                         \
    ExitProcess(std::strcmp(name, "list") ? 2 : 0);                              \
  }                                                                              \
  return 0;                                                                      \
}                                                                                \
 \
extern "C" int LLVMFuzzerTestOneInput(const uint8_t* data, size_t size) {        \
  g_target->run({data, size});                                                   \
  return 0;                                                                      \
}
