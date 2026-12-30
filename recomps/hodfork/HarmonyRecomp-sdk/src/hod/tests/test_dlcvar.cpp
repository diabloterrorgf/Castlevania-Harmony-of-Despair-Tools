// OpenHoD offline tests: recoloured DLC variants' own sprite names (dlcvar.h; T-recomp-fork-dlc-variant-names) on a
// fake guest: the dlcopd lines of baseclones.txt (kept, refused), and the stand-in's sprite path rewritten only for a
// listed variant's main file under a drive. Run by run_tests.cmd.
#include <cstdio>
#include <cstring>
#include <map>
#include <string>
#include <vector>

#include "../dlcvar.h"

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

static bool Has(const std::vector<std::string>& log, const std::string& part) {
  for (const auto& l : log)
    if (l.find(part) != std::string::npos) return true;
  return false;
}

struct FakeMem final : clones::Mem {
  std::map<uint32_t, std::vector<uint8_t>> pages;  // 4 KiB pages
  void Map(uint32_t a, uint32_t n) {
    for (uint32_t p = a & ~0xFFFu; p < a + n; p += 0x1000) pages.emplace(p, std::vector<uint8_t>(0x1000, 0));
  }
  uint8_t* At(uint32_t a) {
    auto it = pages.find(a & ~0xFFFu);
    return it == pages.end() ? nullptr : &it->second[a & 0xFFF];
  }
  bool Read(uint32_t a, void* out, uint32_t n) override {
    for (uint32_t i = 0; i < n; ++i) {
      uint8_t* p = At(a + i);
      if (!p) return false;
      static_cast<uint8_t*>(out)[i] = *p;
    }
    return true;
  }
  bool Write(uint32_t a, const void* in, uint32_t n) override {
    for (uint32_t i = 0; i < n; ++i) {
      uint8_t* p = At(a + i);
      if (!p) return false;
      *p = static_cast<const uint8_t*>(in)[i];
    }
    return true;
  }
  void Str(uint32_t a, const std::string& s) { Write(a, s.c_str(), static_cast<uint32_t>(s.size() + 1)); }
  std::string GetStr(uint32_t a) {
    std::string s;
    uint8_t c = 0;
    while (Ld8(a + static_cast<uint32_t>(s.size()), &c) && c) s += static_cast<char>(c);
    return s;
  }
};

constexpr uint32_t kStandin = 0x40001000, kRecord = 0x40002000, kPath = 0x40003000, kOther = 0x40004000;

// a stand-in whose record is named `name`
static void Standin(FakeMem& m, uint32_t obj, uint32_t vt, const char* name) {
  const uint32_t rec = obj == kStandin ? kRecord : kRecord + 0x800;
  m.St32(obj, vt);
  m.St32(obj + dlcvar::kRecordAt, rec);
  char n[16] = {};
  std::memcpy(n, name, std::strlen(name) < 16 ? std::strlen(name) : 16);
  m.Write(rec + dlcvar::kRecordNameAt, n, 16);
}

static const char* kFile =
    "engine 7\n"
    "clone hhhm.031 1 0 -\n"
    "dlcopd DLL_fcSKL_1a DLL_FCskl p_FCskl.opd 1afcskl.opd\r\n"
    "dlcopd DLL_fcSKL_1b DLL_FCskl p_FCskl.opd 1bfcskl.opd\n";

static void TestParse() {
  dlcvar::ResetForTest();
  auto log = dlcvar::SetText(kFile);
  CHECK(dlcvar::Count() == 2, "two lines kept (%zu)", dlcvar::Count());
  CHECK(Has(log, "2 recoloured DLC variants"), "count logged");

  log = dlcvar::SetText("dlcopd DLL_a DLL_FCskl p_FCskl.opd 1afcskl.opd\n");
  CHECK(dlcvar::Count() == 0 && Has(log, "line 1 refused: no engine line before it"), "engine line first");

  log = dlcvar::SetText(
      "engine 7\n"
      "dlcopd DLL_a DLL_FCskl p_FCskl.opd 1afcskl\n"          // 2: not an .opd
      "dlcopd DLL_a DLL_FCskl p_FCskl.opd 1afcsk.opd\n"       // 3: another length
      "dlcopd DLL_a DLL_FCskl p_FCskl.opd p_fcskl.opd\n"      // 4: the stock name
      "dlcopd DLL_a DLL_FCskl p_FCskl.opd 1AFCSKL.opd\n"      // 5: upper case
      "dlcopd abc DLL_FCskl p_FCskl.opd 1afcskl.opd\n"        // 6: not a DLC name
      "dlcopd DLL_a data/x p_FCskl.opd 1afcskl.opd\n"         // 7: not a folder
      "dlcopd DLL_a DLL_FCskl p_FCskl.opd\n"                  // 8: three words
      "dlcopd DLL_a DLL_FCskl p_FC_arc.opd 1a_FC_arc.opd\n"   // 9: an _arc name
      "dlcopd DLL_ok DLL_FCskl p_FCskl.opd 1afcskl.opd\n");   // 10: kept
  CHECK(dlcvar::Count() == 1, "only the good line kept (%zu)", dlcvar::Count());
  for (int l = 2; l <= 9; ++l) CHECK(Has(log, "line " + std::to_string(l) + " refused"), "line %d refused", l);
  CHECK(!Has(log, "line 10 refused"), "line 10 kept");

  log = dlcvar::SetText(std::string());
  CHECK(dlcvar::Count() == 0 && log.empty(), "an empty file: nothing, no log");
  log = dlcvar::SetText(std::string(9u << 20, '#') + "\nengine 1\ndlcopd DLL_ok DLL_FCskl p_FCskl.opd 1afcskl.opd\n");
  CHECK(dlcvar::Count() == 1, "a file of any size is read");
  std::string many = "engine 1\n";
  for (int i = 0; i < 300; ++i) many += "dlcopd DLL_v" + std::to_string(i) + " DLL_FCskl p_FCskl.opd 1afcskl.opd\n";
  log = dlcvar::SetText(many);
  CHECK(dlcvar::Count() == 300 && !Has(log, "refused"), "300 lines: all kept (%zu)", dlcvar::Count());
}

static void TestRewrite() {
  dlcvar::ResetForTest();
  dlcvar::SetText(kFile);
  FakeMem m;
  m.Map(0x40000000, 0x6000);
  Standin(m, kStandin, dlcvar::kStandinVt, "DLL_fcSKL_1a");
  std::string what;

  m.Str(kPath, "DLC15:data/enemy/DLL_FCskl/p_FCskl.opd");
  CHECK(dlcvar::OwnSpriteName(m, kStandin, kPath, &what), "the listed variant's main file");
  CHECK(m.GetStr(kPath) == "DLC15:data/enemy/DLL_FCskl/1afcskl.opd", "own name (%s)", m.GetStr(kPath).c_str());
  CHECK(what == "DLL_fcSKL_1a draws from DLC15:data/enemy/DLL_FCskl/1afcskl.opd", "log line (%s)", what.c_str());

  m.Str(kPath, "dlc15:\\DATA\\Enemy\\dll_fcskl\\P_FCSKL.OPD");
  CHECK(dlcvar::OwnSpriteName(m, kStandin, kPath), "any case, backslashes, a separator after the drive");
  CHECK(m.GetStr(kPath) == "dlc15:\\DATA\\Enemy\\dll_fcskl\\1afcskl.opd", "(%s)", m.GetStr(kPath).c_str());

  const char* kept[] = {
      "data/enemy/DLL_FCskl/p_FCskl.opd",          // no drive: an unflagged part's stock path
      "DLC15:data/enemy/DLL_FCskl/p_FCskl_b.opd",  // another file
      "DLC15:data/enemy/DLL_FCbon/p_FCskl.opd",    // another folder
      "DLC15:data/enemy/DLL_FCskl/sub/p_FCskl.opd",
      "DLC15:data/sound/DLL_FCskl/p_FCskl.opd",
  };
  for (const char* p : kept) {
    m.Str(kPath, p);
    CHECK(!dlcvar::OwnSpriteName(m, kStandin, kPath) && m.GetStr(kPath) == p, "kept: %s", p);
  }

  // another variant: its own line; an unlisted record name (case matters: the game's hash is case-sensitive)
  Standin(m, kOther, dlcvar::kStandinVt, "DLL_fcSKL_1b");
  m.Str(kPath, "DLC16:data/enemy/DLL_FCskl/p_FCskl.opd");
  CHECK(dlcvar::OwnSpriteName(m, kOther, kPath) && m.GetStr(kPath) == "DLC16:data/enemy/DLL_FCskl/1bfcskl.opd",
        "the second variant's own name");
  Standin(m, kOther, dlcvar::kStandinVt, "DLL_FCskl");
  m.Str(kPath, "DLC09:data/enemy/DLL_FCskl/p_FCskl.opd");
  CHECK(!dlcvar::OwnSpriteName(m, kOther, kPath), "a stock copy of the enemy keeps its file");
  Standin(m, kOther, dlcvar::kStandinVt, "DLL_FCSKL_1A");
  CHECK(!dlcvar::OwnSpriteName(m, kOther, kPath), "the name's case matters");
  // not a stand-in (another vtable), no object, an unreadable record or path
  Standin(m, kOther, 0x821E0000, "DLL_fcSKL_1a");
  CHECK(!dlcvar::OwnSpriteName(m, kOther, kPath), "another class");
  CHECK(!dlcvar::OwnSpriteName(m, 0, kPath), "no object");
  m.St32(kStandin + dlcvar::kRecordAt, 0x50000000);
  m.Str(kPath, "DLC15:data/enemy/DLL_FCskl/p_FCskl.opd");
  CHECK(!dlcvar::OwnSpriteName(m, kStandin, kPath), "an unreadable record");
  Standin(m, kStandin, dlcvar::kStandinVt, "DLL_fcSKL_1a");
  CHECK(!dlcvar::OwnSpriteName(m, kStandin, 0x50000000), "an unreadable path");
  // a path that runs into unmapped memory without its terminator is left alone
  m.Map(0x40005000, 0x1000);
  const std::string tail = "DLC15:data/enemy/DLL_FCskl/p_FCskl.opd";
  const uint32_t at = 0x40006000 - static_cast<uint32_t>(tail.size());
  m.Write(at, tail.data(), static_cast<uint32_t>(tail.size()));
  CHECK(!dlcvar::OwnSpriteName(m, kStandin, at), "no terminator");
  // no lines: nothing is read at all
  dlcvar::SetText("engine 7\n");
  m.Str(kPath, "DLC15:data/enemy/DLL_FCskl/p_FCskl.opd");
  CHECK(!dlcvar::OwnSpriteName(m, kStandin, kPath), "no dlcopd lines");
}

static void Cpy(char* d, const char* s) { std::memcpy(d, s, std::strlen(s) + 1); }

static std::vector<std::string> g_logged;
static void LogTo(const std::string& l) { g_logged.push_back(l); }

static void TestPortCall() {
  // PortOwnSpriteName on a flat "guest" (base + address), as the copy-port calls it; its log stops after 16 lines
  dlcvar::ResetForTest();
  dlcvar::SetText(kFile);
  dlcvar::SetLog(&LogTo);
  std::vector<uint8_t> mem(0x10000);
  uint8_t* base = mem.data() - 0x40000000;  // (guest 0x40000000.. -> mem; only those addresses are touched)
  auto st32 = [&](uint32_t a, uint32_t v) {
    uint8_t* p = base + a;
    p[0] = uint8_t(v >> 24), p[1] = uint8_t(v >> 16), p[2] = uint8_t(v >> 8), p[3] = uint8_t(v);
  };
  st32(kStandin, dlcvar::kStandinVt);
  st32(kStandin + dlcvar::kRecordAt, kRecord);
  Cpy(reinterpret_cast<char*>(base + kRecord + dlcvar::kRecordNameAt), "DLL_fcSKL_1a");
  for (int i = 0; i < 20; ++i) {
    Cpy(reinterpret_cast<char*>(base + kPath), "DLC15:data/enemy/DLL_FCskl/p_FCskl.opd");
    dlcvar::PortOwnSpriteName(base, kStandin, kPath);
    CHECK(!std::strcmp(reinterpret_cast<char*>(base + kPath), "DLC15:data/enemy/DLL_FCskl/1afcskl.opd"), "port %d", i);
  }
  CHECK(g_logged.size() == 16 && g_logged[0] == "dlc sprites: DLL_fcSKL_1a draws from DLC15:data/enemy/DLL_FCskl/1afcskl.opd",
        "16 log lines (%zu)", g_logged.size());
  dlcvar::SetLog(nullptr);
}

int main() {
  TestParse();
  TestRewrite();
  TestPortCall();
  dlcvar::ResetForTest();
  std::printf("test_dlcvar: %d checks, %d failures\n", g_checks, g_failures);
  return g_failures ? 1 : 0;
}
