// openhod: a chapter's own stage time limit (stagetime.h): the table file's parser, the starting stage's name from
// a fake stage manager, and Limit()'s answers. The copy-port itself (ports/stage_start.inc) is the generated body with
// one line changed, which gen_copyport.py check holds to the codegen (run_tests.cmd).
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

#include "../stagetime.h"

namespace st = hod::stagetime;

static int g_fail = 0;
#define CHECK(c, what)                                   \
  do {                                                   \
    if (!(c)) {                                          \
      std::printf("FAIL %s (line %d)\n", what, __LINE__); \
      ++g_fail;                                          \
    }                                                    \
  } while (0)

static std::vector<uint8_t> g_mem(0x100000);
static uint8_t* B() { return g_mem.data(); }
static void W32(uint32_t a, uint32_t v) {
  g_mem[a] = v >> 24;
  g_mem[a + 1] = v >> 16;
  g_mem[a + 2] = v >> 8;
  g_mem[a + 3] = v;
}
static void WStr(uint32_t a, const char* s) { std::memcpy(&g_mem[a], s, std::strlen(s) + 1); }

static bool P(const char* text, st::Table& t, std::string* why = nullptr) {
  char w[200] = {};
  const bool ok = st::Parse(text, std::strlen(text), t, w, sizeof w);
  if (why) *why = w;
  return ok;
}

int main() {
  // ---- the parser
  st::Table t;
  CHECK(P("stagetime 1\nstage31_99 300\nstage32_00 5940\n", t) && t.rows.size() == 2, "two rows");
  CHECK(t.find("stage31_99") == 300 && t.find("stage32_00") == 5940 && t.find("stage00_00") == 0, "find");
  CHECK(P("stagetime 1\r\n\r\nstage31_99 180\r\n", t) && t.find("stage31_99") == 180, "CRLF and blank lines");
  CHECK(P("stagetime 1\n", t) && t.rows.empty(), "header only: no rows");
  std::string why;
  CHECK(!P("", t, &why) && t.rows.empty(), "empty file refused");
  CHECK(!P("kinds 1\nstage31_99 300\n", t, &why) && why.find("stagetime 1") != std::string::npos, "wrong header");
  CHECK(!P("stagetime 1\nstage31_99 301\n", t) && t.rows.empty(), "not whole minutes");
  CHECK(!P("stagetime 1\nstage31_99 120\n", t), "under 3 minutes");
  CHECK(!P("stagetime 1\nstage31_99 6000\n", t), "over 99 minutes");
  CHECK(!P("stagetime 1\nstage31_99 -300\n", t), "a sign");
  CHECK(!P("stagetime 1\nstage31_99  300\n", t), "two spaces");
  CHECK(!P("stagetime 1\nstage31_99\n", t), "no seconds");
  CHECK(!P("stagetime 1\nstage31_99 300 x\n", t), "three words");
  CHECK(!P("stagetime 1\nstage/31 300\n", t), "a bad name");
  CHECK(!P("stagetime 1\nstage31_99 300\nstage31_99 600\n", t), "a stage twice");
  CHECK(!P("stagetime 1\nstage31_99 300\nbad\n", t) && t.rows.empty(), "a bad later line leaves the table empty");

  {   // (4,096 before: one more turned the file off for every level)
    std::string many = "stagetime 1\n";
    for (int i = 0; i < 20000; i++) many += "s" + std::to_string(i) + " 300\n";
    CHECK(P(many.c_str(), t, &why) && t.rows.size() == 20000 && t.find("s19999") == 300, "20,000 stages");
  }

  // ---- the starting stage's name from a fake stage manager
  const uint32_t mgr = 0x1000, list = 0x2000, e0 = 0x3000, e1 = 0x3100, n0 = 0x4000, n1 = 0x4100;
  W32(mgr + st::kOffList, list);
  W32(mgr + st::kOffListEnd, list + 8);
  W32(list, e0);
  W32(list + 4, e1);
  W32(e0 + st::kEntryName, n0);
  W32(e1 + st::kEntryName, n1);
  WStr(n0, "stage00_00");
  WStr(n1, "stage31_99");
  W32(mgr + st::kOffIndex, 1);
  CHECK(st::StageName(B(), mgr) == "stage31_99", "name of entry 1");
  W32(mgr + st::kOffIndex, 0);
  CHECK(st::StageName(B(), mgr) == "stage00_00", "name of entry 0");
  W32(mgr + st::kOffIndex, 2);
  CHECK(st::StageName(B(), mgr).empty(), "index past the list");
  W32(mgr + st::kOffIndex, 0xFFFFFFFFu);
  CHECK(st::StageName(B(), mgr).empty(), "index -1 (no stage)");
  CHECK(st::StageName(B(), 0).empty(), "no manager");
  W32(mgr + st::kOffIndex, 1);
  W32(mgr + st::kOffListEnd, list - 4);
  CHECK(st::StageName(B(), mgr).empty(), "end before begin");
  W32(mgr + st::kOffListEnd, list + 4 * (st::kMaxList + 1));
  CHECK(st::StageName(B(), mgr).empty(), "a damaged list (too long)");
  W32(mgr + st::kOffListEnd, list + 8);
  std::memset(&g_mem[n1], 'a', 40);
  CHECK(st::StageName(B(), mgr).empty(), "no NUL within 32 bytes");
  WStr(n1, "stage31_99");

  // ---- Limit: the table's seconds for the starting stage, else the stock value given (1800.0 or whatever it is)
  st::Table tab;
  CHECK(P("stagetime 1\nstage31_99 300\n", tab), "test table");
  st::SetTableForTest(&tab);
  CHECK(st::Limit(B(), mgr, 1800.0f) == 300.0f, "a stage with its own limit");
  W32(mgr + st::kOffIndex, 0);
  CHECK(st::Limit(B(), mgr, 1800.0f) == 1800.0f, "a stage without: stock");
  W32(mgr + st::kOffIndex, 7);
  CHECK(st::Limit(B(), mgr, 1800.0f) == 1800.0f, "an unreadable stage: stock");
  st::Table empty;
  st::SetTableForTest(&empty);
  W32(mgr + st::kOffIndex, 1);
  CHECK(st::Limit(B(), mgr, 1800.0f) == 1800.0f, "no rows: stock");
  st::SetTableForTest(nullptr);  // (the file: HOD_FEATURE_DATA is not set here, so no table)
  CHECK(st::Limit(B(), mgr, 1800.0f) == 1800.0f, "no file: stock");

  std::printf(g_fail ? "test_stagetime: %d FAILED\n" : "test_stagetime: all passed\n", g_fail);
  return g_fail ? 1 : 0;
}
