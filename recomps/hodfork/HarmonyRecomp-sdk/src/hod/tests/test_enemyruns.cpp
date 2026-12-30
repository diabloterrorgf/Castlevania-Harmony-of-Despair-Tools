// OpenHoD offline tests: a custom enemy's record runs the module of its line (enemyruns.h): the runs lines of
// baseclones.txt (kept, refused), and the path in the guest's memory during and after a load. Run by run_tests.cmd.
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

#include "../enemyruns.h"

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

static std::vector<uint8_t> g_mem(0x2000, 0xCC);
static constexpr uint32_t kPath = 0x1000;

static std::string At() { return reinterpret_cast<const char*>(&g_mem[kPath]); }
static void Put(const std::string& s) {
  std::memset(&g_mem[kPath], 0xCC, 0x400);
  std::memcpy(&g_mem[kPath], s.c_str(), s.size() + 1);
}
static bool Has(const std::vector<std::string>& log, const std::string& part) {
  for (const auto& l : log)
    if (l.find(part) != std::string::npos) return true;
  return false;
}

static void TestLines() {
  auto log = enemyruns::SetText("# x\r\nengine 7\r\nclone zombi.010 0 0 -\r\nruns DLL_ABCDEFGHJKM DLL_FCzombi\r\n"
                                "runs DLL_NPQRSTUVWXY DLL_FCzombi \r\nwallturn DLL_b\r\n");
  CHECK(enemyruns::Count() == 2 && log.size() == 1 && Has(log, "2 custom enemies run"), "two lines (%zu)",
        enemyruns::Count());
  CHECK(enemyruns::ModuleOf("DLL_ABCDEFGHJKM") == "DLL_FCzombi", "a listed record");
  CHECK(enemyruns::ModuleOf("DLL_abcdefghjkm") == "DLL_abcdefghjkm", "a name is exact");
  CHECK(enemyruns::ModuleOf("DLL_fCzombi") == "DLL_fCzombi" && enemyruns::ModuleOf("zombi.190") == "zombi.190",
        "a name without a line");
  log = enemyruns::SetText("runs DLL_ABCDEFGHJKM DLL_FCzombi\nengine 1\n"
                           "runs DLL_ABCDEFGHJKMN DLL_FCzombi\n"            // (16: no room for the field's end)
                           "runs DLL_A DLL_FCzombi\n"                       // (the module's name is longer)
                           "runs DLL_ABCDEFGHJKM\nruns DLL_ABCDEFGHJKM \n"  // (no module)
                           "runs DLL_ABCDEFGHJKM zombi\nruns DLL_ABCDEFGHJKM DLL_FC/zom\n"
                           "runs DLL_ABCDEFGHJKM  DLL_FCzombi\nruns DLL_ABCDEFGHJKM DLL_FC-bat x\n"
                           "runs DLL_ABCDEFGHJKM DLL_FCbat\nruns DLL_ABCDEFGHJKM DLL_FCskl\n");
  CHECK(enemyruns::Count() == 1 && enemyruns::ModuleOf("DLL_ABCDEFGHJKM") == "DLL_FCbat", "one good line, the first");
  CHECK(log.size() == 11 && Has(log, "line 1 refused: no engine line") && Has(log, "line 3 refused: not 'runs") &&
            Has(log, "line 4 refused: the module's name is longer") && Has(log, "line 12 refused: a second line"),
        "the refused ones said (%zu)", log.size());
  // the name its UUID is made from
  const std::string known = "engine 1\nruns DLL_ABCDEFGHJKM DLL_FCzombi DLL_fCzombi\nruns DLL_NPQRSTUVWXY DLL_FCbat e1\r\n"
                            "runs DLL_ZZZZZZZZZZZ DLL_FCbat\nruns DLL_YYYYYYYYYYY DLL_FCbat a b\n"
                            "runs DLL_XXXXXXXXXXX DLL_FCbat 1234567890123456\nruns DLL_WWWWWWWWWWW DLL_FCbat  e2\n";
  auto names = enemyruns::KnownNames(known);
  CHECK(names.size() == 2 && names["DLL_ABCDEFGHJKM"] == "DLL_fCzombi" && names["DLL_NPQRSTUVWXY"] == "e1", "known names (%zu)",
        names.size());
  log = enemyruns::SetText(known);
  CHECK(enemyruns::Count() == 6 && log.size() == 4 && Has(log, "line 5: its known name") && Has(log, "line 7: its known name") &&
            enemyruns::ModuleOf("DLL_YYYYYYYYYYY") == "DLL_FCbat" && enemyruns::ModuleOf("DLL_ABCDEFGHJKM") == "DLL_FCzombi",
        "a bad known name: the module still counts (%zu)", log.size());
  // any number of them
  std::string many = "engine 1\n";
  for (int i = 0; i < 20000; ++i) many += "runs DLL_" + std::to_string(10000000000ll + i) + " DLL_FCzombi\n";
  enemyruns::SetText(many);
  CHECK(enemyruns::Count() == 20000 && enemyruns::ModuleOf("DLL_10000019999") == "DLL_FCzombi", "20000 lines");
  log = enemyruns::SetText(std::string());
  CHECK(enemyruns::Count() == 0 && log.empty() && enemyruns::ModuleOf("DLL_ABCDEFGHJKM") == "DLL_ABCDEFGHJKM", "none");
}

static void TestPath() {
  enemyruns::SetText("engine 1\nruns DLL_ABCDEFGHJKM DLL_FCzombi\nruns DLL_ZZZZZZZZZZZ DLL_PSanfauglir\n");
  CHECK(enemyruns::PathOf("DLC20:\\dll\\enemy\\DLL_ABCDEFGHJKM.dll") == "DLC20:\\dll\\enemy\\DLL_FCzombi.dll", "path");
  CHECK(enemyruns::PathOf("DLC20:\\dll\\enemy\\DLL_FCzombi.dll").empty(), "the module's own name");
  CHECK(enemyruns::PathOf("DLC20:\\dll\\shot\\DLL_ABCDEFGHJKM.dll").empty() &&
            enemyruns::PathOf("DLL_ABCDEFGHJKM.dll").empty() && enemyruns::PathOf("").empty() &&
            enemyruns::PathOf("DLC20:\\dll\\enemy\\").empty() && enemyruns::PathOf("DLC20:\\dll\\enemy\\x").empty(),
        "other paths");
  const std::string rec = "DLC20:\\dll\\enemy\\DLL_ABCDEFGHJKM.dll";
  Put(rec);
  {
    const enemyruns::PathSwap s(g_mem.data(), kPath);
    CHECK(At() == "DLC20:\\dll\\enemy\\DLL_FCzombi.dll", "during the load: %s", At().c_str());
    const enemyruns::PathSwap again(g_mem.data(), kPath);  // (one load function calling the other)
    CHECK(At() == "DLC20:\\dll\\enemy\\DLL_FCzombi.dll", "a second one changes nothing");
  }
  CHECK(At() == rec && g_mem[kPath + rec.size() + 1] == 0xCC, "after it: the old text, nothing past it");
  const std::string same = "DLC20:\\dll\\enemy\\DLL_ZZZZZZZZZZZ.dll";
  Put(same);
  {
    const enemyruns::PathSwap s(g_mem.data(), kPath);
    CHECK(At() == "DLC20:\\dll\\enemy\\DLL_PSanfauglir.dll" && g_mem[kPath + same.size() + 1] == 0xCC, "15 letters fit");
  }
  CHECK(At() == same, "back");
  Put("game:\\dll\\enemy\\DLL_FCbat.dll");
  {
    const enemyruns::PathSwap s(g_mem.data(), kPath);
    CHECK(At() == "game:\\dll\\enemy\\DLL_FCbat.dll", "an unlisted one stays");
  }
  const enemyruns::PathSwap none(g_mem.data(), 0);
  std::memset(&g_mem[kPath], 'a', 0x400);
  const enemyruns::PathSwap endless(g_mem.data(), kPath);
  CHECK(g_mem[kPath] == 'a', "no end: left alone");
}

int main() {
  TestLines();
  TestPath();
  std::printf("test_enemyruns: %d checks, %d failures\n", g_checks, g_failures);
  return g_failures ? 1 : 0;
}
