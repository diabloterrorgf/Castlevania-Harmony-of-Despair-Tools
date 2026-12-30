// OpenHoD offline tests: enlarged DLC enemy copies turn where a wall stops the body (wallturn.h): the wallturn lines of
// baseclones.txt (kept, refused), and the wall probe's answer on a fake stand-in. Run by run_tests.cmd.
#include <bit>
#include <cstdio>
#include <cstring>
#include <limits>
#include <string>
#include <vector>

#include "../wallturn.h"

using namespace hod;

static int g_failures = 0;
static int g_checks = 0;

#define CHECK(cond, ...)                               \
  do {                                                 \
    ++g_checks;                                        \
    if (!(cond)) {                                     \
      ++g_failures;                                    \
      std::printf("FAIL %s:%d: ", __FILE__, __LINE__); \
      std::printf(__VA_ARGS__);                        \
      std::printf("\n");                               \
    }                                                  \
  } while (0)

static std::vector<uint8_t> g_mem(0x4000);
static constexpr uint32_t kObj = 0x1000, kRec = 0x2000;

static void St32(uint32_t a, uint32_t v) {
  for (int i = 0; i < 4; i++) g_mem[a + i] = static_cast<uint8_t>(v >> (24 - 8 * i));
}
static void Vel(float v) { St32(kObj + 0x80, std::bit_cast<uint32_t>(v)); }
static void Name(const char* n) {
  std::memset(&g_mem[kRec + 0x50], 0, 16);
  std::memcpy(&g_mem[kRec + 0x50], n, strnlen(n, 16));
  g_mem[kRec + 0x60] = 'x';  // (the next field: a 16-byte name has no terminator of its own)
}
// the stand-in as its last collision step left it
static void Standin(const char* name, float vx, int pushed, int collide) {
  St32(kObj + 0xC0, kRec);
  Name(name);
  Vel(vx);
  g_mem[kObj + 277] = static_cast<uint8_t>(pushed);
  g_mem[kObj + 293] = static_cast<uint8_t>(collide);
}
static int L(int a = 0) { return wallturn::Answer(g_mem.data(), kObj, true, a); }
static int R(int a = 0) { return wallturn::Answer(g_mem.data(), kObj, false, a); }
static bool Has(const std::vector<std::string>& log, const std::string& part) {
  for (const auto& l : log)
    if (l.find(part) != std::string::npos) return true;
  return false;
}

static void TestLines() {
  auto log = wallturn::SetText("# x\r\nengine 7\r\nclone zombi.010 0 0 -\r\nwallturn DLL_fcZOM_1a\r\nwallturn DLL_b \r\n"
                               "dlcopd DLL_a DLL_FCskl p_FCskl.opd 1afcskl.opd\r\nwallturn DLL_b\r\n");
  CHECK(wallturn::Count() == 2 && log.size() == 1 && Has(log, "2 enlarged copies turn"), "two names (%zu)",
        wallturn::Count());
  log = wallturn::SetText("wallturn DLL_a\nengine 7\nwallturn DLL_a b\nwallturn \nwallturn DLL_12345678901234\n"
                          "wallturn DLL/a\nwallturn DLL_ok\n");
  CHECK(wallturn::Count() == 1 && Has(log, "line 1 refused: no engine"), "before the engine line");
  for (int l : {3, 5, 6}) CHECK(Has(log, "line " + std::to_string(l) + " refused"), "line %d refused", l);
  std::string many = "engine 1\n";
  for (int i = 0; i < 1000; ++i) many += "wallturn DLL_v" + std::to_string(i) + "\n";
  wallturn::SetText(many);
  CHECK(wallturn::Count() == 1000, "as many as there are (%zu)", wallturn::Count());
  Standin("DLL_v999", 60, 1, 1);
  CHECK(R() == -1, "the last of them");
  log = wallturn::SetText(std::string());
  CHECK(wallturn::Count() == 0 && log.empty(), "an empty file: nothing, no log");
  CHECK(R() == 0, "no list: the game's answer");
}

static void TestAnswer() {
  wallturn::SetText("engine 1\nwallturn DLL_fcZOM_1a\nwallturn DLL_345678901234\n");
  Standin("DLL_fcZOM_1a", 60, 1, 1);
  CHECK(R() == -1 && L() == 0, "going right, pushed off a wall: a wall on the right, none on the left");
  Vel(-60);
  CHECK(L() == 1 && R() == 0, "the turn frame: its new direction's side only");
  Vel(-0.5f);
  CHECK(L() == 1, "a slow one");
  g_mem[kObj + 277] = 0;
  CHECK(L() == 0, "a frame without a push");
  g_mem[kObj + 277] = 1;
  CHECK(L(3) == 3 && R(-2) == -2, "the probe's own answer is kept");
  for (float v : {0.f, -0.f, std::numeric_limits<float>::quiet_NaN(), std::numeric_limits<float>::infinity(),
                  -std::numeric_limits<float>::infinity()}) {
    Vel(v);
    CHECK(L() == 0 && R() == 0, "standing still or no number (%f)", v);
  }
  Standin("DLL_fcZOM_1a", 60, 1, 0);
  CHECK(R() == 0, "collision off: the push is an old answer");
  for (const char* n : {"DLL_FCzom", "DLL_fczom_1a", "DLL_fcZOM_1", "DLL_fcZOM_1ab", ""}) {
    Standin(n, 60, 1, 1);
    CHECK(R() == 0, "not listed: '%s'", n);
  }
  Standin("DLL_345678901234", 60, 1, 1);
  CHECK(R() == -1, "a name of 16 bytes");
  St32(kObj + 0xC0, 0);
  CHECK(R() == 0, "no record");
  CHECK(wallturn::Answer(g_mem.data(), 0, true, 0) == 0, "no object");
}

int main() {
  TestLines();
  TestAnswer();
  std::printf("%s: wall turns (%d checks, %d failures)\n", g_failures ? "FAIL" : "PASS", g_checks, g_failures);
  return g_failures ? 1 : 0;
}
