// End-to-end test of the crash log (T-recomp-fork-crash-names): this exe is linked with /MAP beside it, runs
// itself as a child that installs the crash log and faults inside a function named sub_82001234, then reads the
// report the child wrote to logs\ beside the exe. Two children: a host thread (no guest registers) and a guest
// thread (a ThreadState bound with known registers), and a stack overflow (written on a helper thread).
// T-recomp-fork-crash-context: the ring of last calls in-process (crash_context.h: wrap, counting, stale tokens), and
// a "context" child with hodmods\active_mods.txt, HOD_BEHAVIOUR / HOD_FEATURES and noted calls, one still open on
// the crashing thread; every report says whether the map is the exe's.
//   test_crash_log.exe            the test
//   test_crash_log.exe host|guest|overflow|context|checks  a child (crashes on purpose)

#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>

#include <cstdio>
#include <cstring>
#include <string>

#include <rex/kernel/thread_state.h>

#include "../version_text.h"
#include "crash_context.h"
#include "crash_log.h"
#include "hod/behaviour/proxy/hodproxy/sehmem.h"
#include "hod/platform/guarded.h"

namespace {

int g_fail = 0;

#define CHECK(cond)                                               \
  do {                                                            \
    if (!(cond)) {                                                \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
      ++g_fail;                                                   \
    }                                                             \
  } while (0)

std::wstring ExeDir() {
  wchar_t path[MAX_PATH] = {};
  GetModuleFileNameW(nullptr, path, MAX_PATH);
  std::wstring dir = path;
  return dir.substr(0, dir.find_last_of(L'\\'));
}

void ClearReports(const std::wstring& logs) {
  WIN32_FIND_DATAW fd{};
  HANDLE h = FindFirstFileW((logs + L"\\crash_*.txt").c_str(), &fd);
  if (h == INVALID_HANDLE_VALUE) return;
  do {
    DeleteFileW((logs + L"\\" + fd.cFileName).c_str());
  } while (FindNextFileW(h, &fd));
  FindClose(h);
}

/** The text of the first report (crash_*_1.txt), empty when none. */
std::string FirstReport(const std::wstring& logs, int index = 1) {
  WIN32_FIND_DATAW fd{};
  HANDLE h = FindFirstFileW((logs + L"\\crash_*_" + std::to_wstring(index) + L".txt").c_str(), &fd);
  if (h == INVALID_HANDLE_VALUE) return {};
  const std::wstring file = logs + L"\\" + fd.cFileName;
  FindClose(h);
  std::FILE* f = nullptr;
  if (_wfopen_s(&f, file.c_str(), L"rb") != 0 || !f) return {};
  std::string text;
  char buf[4096];
  size_t n = 0;
  while ((n = std::fread(buf, 1, sizeof(buf), f)) > 0) text.append(buf, n);
  std::fclose(f);
  std::string lf;  // (the report is a text-mode file: CRLF)
  lf.reserve(text.size());
  for (char ch : text) {
    if (ch != '\r') lf += ch;
  }
  return lf;
}

int ReportCount(const std::wstring& logs) {
  int n = 0;
  while (n < 9 && !FirstReport(logs, n + 1).empty()) ++n;
  return n;
}

DWORD RunChild(const char* mode) {
  wchar_t exe[MAX_PATH] = {};
  GetModuleFileNameW(nullptr, exe, MAX_PATH);
  std::wstring cmd = L"\"" + std::wstring(exe) + L"\" ";
  for (const char* p = mode; *p; ++p) cmd += static_cast<wchar_t>(*p);
  STARTUPINFOW si{};
  si.cb = sizeof(si);
  PROCESS_INFORMATION pi{};
  if (!CreateProcessW(nullptr, cmd.data(), nullptr, nullptr, FALSE, 0, nullptr, nullptr, &si, &pi)) return 0;
  DWORD code = 0;
  if (WaitForSingleObject(pi.hProcess, 30000) != WAIT_OBJECT_0) {
    TerminateProcess(pi.hProcess, 99);
    code = 99;
  } else {
    GetExitCodeProcess(pi.hProcess, &code);
  }
  CloseHandle(pi.hThread);
  CloseHandle(pi.hProcess);
  return code;
}

bool Has(const std::string& text, const char* what) {
  if (text.find(what) != std::string::npos) return true;
  std::printf("  report lacks: %s\n", what);
  return false;
}

bool Lacks(const std::string& text, const char* what) {
  if (text.find(what) == std::string::npos) return true;
  std::printf("  report has, but should not: %s\n", what);
  return false;
}

/** crashctx::Write's text for the records so far. */
std::string ContextText(uint32_t crash_thread, int max_calls = harmony::crashctx::kSlots) {
  std::FILE* f = nullptr;
  if (tmpfile_s(&f) != 0 || !f) return {};
  harmony::crashctx::Write(f, crash_thread, max_calls);
  std::rewind(f);
  std::string text;
  char buf[4096];
  size_t n = 0;
  while ((n = std::fread(buf, 1, sizeof(buf), f)) > 0) text.append(buf, n);
  std::fclose(f);
  return text;
}

size_t Count(const std::string& text, const char* what) {
  size_t n = 0;
  for (size_t at = text.find(what); at != std::string::npos; at = text.find(what, at + 1)) ++n;
  return n;
}

/** The ring itself, in this process (no crash). */
void TestRing() {
  namespace cc = harmony::crashctx;
  const uint32_t me = GetCurrentThreadId();
  cc::ResetForTest();
  std::string t = ContextText(me);
  CHECK(Has(t, "mods: no hodmods\\active_mods.txt"));
  CHECK(Has(t, "behaviour engine (HOD_BEHAVIOUR, load order): (none)"));
  CHECK(Has(t, "  (none)\n"));

  // a finished call, the same call again (counted on its record), an open one
  uint32_t a = cc::Begin(cc::kApi, "api", "entity.kill");
  CHECK(a != 0);
  cc::End(a);
  uint32_t b = cc::Begin(cc::kApi, "api", "entity.kill");
  CHECK(b == a);
  cc::End(b);
  b = cc::Begin(cc::kApi, "api", "entity.kill");
  cc::End(b);
  uint32_t c = cc::Begin(cc::kLua, "ninja-mod", "player_update");
  CHECK(c != a);
  t = ContextText(me);
  CHECK(Has(t, "api   api                      entity.kill  (x3)\n"));
  CHECK(Has(t, "lua   ninja-mod                player_update  OPEN on the crashing thread\n"));
  t = ContextText(me + 1);
  CHECK(Has(t, "player_update  open\n"));
  // an open call is never counted on: the same call nested gets its own record
  uint32_t d = cc::Begin(cc::kLua, "ninja-mod", "player_update");
  CHECK(d != c);
  cc::End(d);
  cc::End(c);
  // text with line breaks stays on one line; long text is cut
  cc::End(cc::Begin(cc::kWasm, "a\nb", "0123456789012345678901234567890123456789012345678901234567890123"));
  t = ContextText(me);
  CHECK(Has(t, "wasm  a b "));
  CHECK(Has(t, " 01234567890123456789012345678901234567890123456\n"));
  CHECK(Count(t, "OPEN") == 0);

  // past kSlots: the oldest records go, a stale token's End leaves the reused record alone
  cc::ResetForTest();
  const uint32_t first = cc::Begin(cc::kLua, "m", "call-0");
  char label[16];
  uint32_t reused = 0;  // call-64: first's slot, left open
  for (int i = 1; i < cc::kSlots + 10; ++i) {
    std::snprintf(label, sizeof(label), "call-%d", i);
    const uint32_t token = cc::Begin(cc::kLua, "m", label);
    if (i == cc::kSlots) reused = token;
    else cc::End(token);
  }
  cc::End(first);  // stale: must not close call-64
  t = ContextText(me);
  CHECK(Lacks(t, "call-0\n"));
  CHECK(Lacks(t, "call-9\n"));
  CHECK(Has(t, "call-10\n"));
  CHECK(Has(t, "call-73\n"));
  CHECK(Has(t, "call-64  OPEN on the crashing thread"));
  CHECK(Count(t, " s ago  thread ") == static_cast<size_t>(cc::kSlots));
  t = ContextText(me, 2);
  CHECK(Count(t, " s ago  thread ") == 2);
  CHECK(Has(t, "call-73\n"));
  cc::End(reused);

  // the mod lists: '#' and empty lines left out, CRLF taken
  const char kMods[] = "# a comment\r\nmod ninja-mod 3 Ninja Mod\r\n\r\npackage 64 chapter Castle Remix\r\n";
  cc::SetMods(kMods, sizeof(kMods) - 1, "ninja-mod,level-x", "roster");
  t = ContextText(me);
  CHECK(Has(t, "mods (hodmods\\active_mods.txt, written by the Mod Loader at this start):\n"
               "  mod ninja-mod 3 Ninja Mod\n"
               "  package 64 chapter Castle Remix\n"
               "  behaviour engine (HOD_BEHAVIOUR, load order): ninja-mod,level-x\n"
               "  features (HOD_FEATURES): roster\n"));
  CHECK(Lacks(t, "a comment"));
  cc::SetMods(kMods, sizeof(kMods) - 1, nullptr, nullptr, cc::kStaleModsSeconds + 3000);
  t = ContextText(me);
  CHECK(Has(t, "mods (hodmods\\active_mods.txt, written 60 min before this game started: maybe an earlier start's"));
  CHECK(Has(t, "  mod ninja-mod 3 Ninja Mod\n"));
  // 300 mods: neither list is cut
  std::string many, order;
  for (int i = 0; i < 300; ++i) {
    const std::string id = "a-mod-with-a-long-id-" + std::to_string(i);
    many += "mod " + id + " 1 A mod with a long title " + std::to_string(i) + "\n";
    order += (i ? "," : "") + id;
  }
  cc::SetMods(many.data(), many.size(), order.c_str(), nullptr);
  t = ContextText(me);
  CHECK(Has(t, "  mod a-mod-with-a-long-id-299 1 A mod with a long title 299\n"));
  CHECK(Has(t, ("load order): " + order + "\n").c_str()));
  cc::SetMods("", 0, nullptr, nullptr);
  t = ContextText(me);
  CHECK(Has(t, "mods (hodmods\\active_mods.txt, written by the Mod Loader at this start):\n  behaviour"));
  cc::ResetForTest();
}

/** The "context" child's calls on another thread: one left open. */
DWORD WINAPI OtherThread(void*) {
  harmony::crashctx::Begin(harmony::crashctx::kWasm, "other-mod", "tick");
  return 0;
}

}  // namespace

// The faulting function: a guest-style name, as a port of guest function 0x82001234 would have.
volatile int* volatile g_bad = nullptr;
extern "C" __declspec(noinline) void sub_82001234(int value) {
  *g_bad = value;
}
extern "C" __declspec(noinline) void sub_82005678(int value) {
  sub_82001234(value + 1);
  g_bad = nullptr;  // not a tail call
}

// Deep recursion: a stack overflow, whose report is written on a helper thread.
extern "C" __declspec(noinline) int sub_82003000(int depth) {
  volatile char pad[512];
  pad[0] = static_cast<char>(depth);
  return sub_82003000(depth + 1) + pad[0];
}

// The memory checks of bh_host.cpp's engine copy (bcx.h bcx_probe's and hubcore.h readable4's shape).
__declspec(noinline) static void Touch(const volatile unsigned char* p) { (void)*p; }
__declspec(noinline) static bool Probe(const unsigned char* p, unsigned n) {
  HOD_MEM_TRY(p, n) {
    for (unsigned o = 0; o < n; o += 0x1000) Touch(p + o);
    Touch(p + n - 1);
  } HOD_MEM_FAULT {
    return false;
  }
  return true;
}
// A wide guard: the fault is two calls further down, in a "guest" function. Not a check: reported.
__declspec(noinline) static bool Wide() {
  __try {
    sub_82005678(1);
  } __except (EXCEPTION_EXECUTE_HANDLER) {
    return false;
  }
  return true;
}

alignas(64) static unsigned char g_state_storage[sizeof(rex::kernel::ThreadState)];

int main(int argc, char** argv) {
  if (argc > 1) {
    SetErrorMode(SEM_FAILCRITICALERRORS | SEM_NOGPFAULTERRORBOX);
    harmony::InstallCrashLog();
    if (std::strcmp(argv[1], "guest") == 0) {
      auto* state = new (g_state_storage)
          rex::kernel::ThreadState(7, 0x7000F000, 0x7FFF0000, nullptr, nullptr);
      ::PPCContext* c = state->GetContext();
      c->r3.u64 = 0x82123456;
      c->r10.u64 = 0x4242;
      c->r31.u64 = 0x40001000;
      c->lr = 0x82001250;
      c->ctr.u64 = 0x82009990;
      rex::kernel::ThreadState::Bind(state);
    }
    if (std::strcmp(argv[1], "overflow") == 0) return sub_82003000(0);
    if (std::strcmp(argv[1], "checks") == 0) {  // 40 checks that find no memory, a guarded real fault, then the crash
      auto* none = static_cast<unsigned char*>(VirtualAlloc(nullptr, 0x10000, MEM_RESERVE, PAGE_NOACCESS));
      unsigned char here[16] = {};
      int missed = 0;
      for (int i = 0; i < 10; ++i) {
        missed += !hod::platform::GuestReadable(none, 0x40000000u, 0x2000);
        missed += !hod::platform::GuardedCopy(here, none, sizeof here);
        missed += !hod::platform::GuardedCopy(none, here, 3);
        missed += !Probe(none, 0x3000);
      }
      if (missed != 40 || !Probe(here, sizeof here) || !hod::platform::GuardedCopy(here, here + 8, 8)) return 4;
      if (Wide()) return 5;
    }
    if (std::strcmp(argv[1], "context") == 0) {
      namespace cc = harmony::crashctx;
      cc::End(cc::Begin(cc::kApi, "api", "stage.clear"));
      HANDLE other = CreateThread(nullptr, 0, OtherThread, nullptr, 0, nullptr);
      if (other) {
        WaitForSingleObject(other, 5000);
        CloseHandle(other);
      }
      cc::Begin(cc::kLua, "ninja-mod", "player_update");  // open: the crash comes inside it
    }
    sub_82005678(1);
    return 3;  // not reached
  }

  TestRing();

  const std::wstring logs = ExeDir() + L"\\logs";
  CreateDirectoryW(logs.c_str(), nullptr);
  // no mod lists for the first children
  const std::wstring mods_dir = ExeDir() + L"\\hodmods";
  const std::wstring mods_file = mods_dir + L"\\active_mods.txt";
  DeleteFileW(mods_file.c_str());
  SetEnvironmentVariableW(L"HOD_BEHAVIOUR", nullptr);
  SetEnvironmentVariableW(L"HOD_FEATURES", nullptr);

  ClearReports(logs);
  DWORD code = RunChild("host");
  CHECK(code == EXCEPTION_ACCESS_VIOLATION);
  std::string r = FirstReport(logs);
  CHECK(!r.empty());
  std::printf("--- host-thread report ---\n%s", r.c_str());
  CHECK(Has(r, "exception 0xC0000005"));
  CHECK(Has(r, OPENHOD_VERSION_TEXT "\n"));
  CHECK(Has(r, "write address 0x0"));
  CHECK(Has(r, "guest: not a guest thread (innermost guest frame #00 sub_82001234)"));
  CHECK(Has(r, "#00 test_crash_log.exe+0x"));
  CHECK(Has(r, "  sub_82001234+0x"));
  CHECK(Has(r, "[guest 82001234, port]"));
  CHECK(Has(r, "  sub_82005678+0x"));
  CHECK(Has(r, "[guest 82005678, port]"));
  CHECK(Has(r, "  main+0x"));
  CHECK(Has(r, "map: test_crash_log.map is this exe's (stamp "));
  CHECK(Has(r, "mods: no hodmods\\active_mods.txt (not started from the Mod Loader)"));
  CHECK(Has(r, "last calls into mod code and the game API"));

  ClearReports(logs);
  code = RunChild("guest");
  CHECK(code == EXCEPTION_ACCESS_VIOLATION);
  r = FirstReport(logs);
  CHECK(!r.empty());
  std::printf("--- guest-thread report ---\n%s", r.c_str());
  CHECK(Has(r, "guest: thread 0x7, in guest function sub_82001234 (frame #00)"));
  CHECK(Has(r, "lr =82001250 ctr=82009990"));
  CHECK(Has(r, "r1 =7000F000"));
  CHECK(Has(r, "r3 =82123456"));
  CHECK(Has(r, "r10=00004242"));
  CHECK(Has(r, "r13=7FFF0000"));
  CHECK(Has(r, "r31=40001000"));

  ClearReports(logs);
  code = RunChild("overflow");
  CHECK(code == EXCEPTION_STACK_OVERFLOW);
  r = FirstReport(logs);
  CHECK(!r.empty());
  std::printf("--- stack-overflow report (first lines) ---\n%s\n", r.substr(0, 1200).c_str());
  CHECK(Has(r, "exception 0xC00000FD"));
  CHECK(Has(r, "#00 test_crash_log.exe+0x"));
  CHECK(Has(r, "  sub_82003000+0x"));
  CHECK(Has(r, "[guest 82003000, port]"));

  // memory checks that catch their own fault use up no report: the first is the wide guard's, the second the crash's
  ClearReports(logs);
  code = RunChild("checks");
  CHECK(code == EXCEPTION_ACCESS_VIOLATION);
  r = FirstReport(logs);
  CHECK(Has(r, "  sub_82001234+0x"));
  CHECK(Has(r, "Wide"));
  CHECK(ReportCount(logs) >= 2 && ReportCount(logs) <= 3);  // (the crash: at its first chance, and unhandled)
  r = FirstReport(logs, 2);
  CHECK(Has(r, "  sub_82001234+0x"));
  CHECK(Lacks(r, "Wide"));

  // the context: this start's mods and the last calls, before the guest registers and the frames
  ClearReports(logs);
  CreateDirectoryW(mods_dir.c_str(), nullptr);
  {
    std::FILE* m = nullptr;
    if (_wfopen_s(&m, mods_file.c_str(), L"wb") == 0 && m) {
      std::fputs("# OpenHoD: the mods of this start\nmod ninja-mod 3 Ninja Mod\npackage 64 chapter Castle Remix\n", m);
      std::fclose(m);
    }
  }
  const std::wstring data = mods_dir + L"_data", list = data + L"\\behaviour\\mods.txt";   // (the list in its file)
  CreateDirectoryW(data.c_str(), nullptr);
  CreateDirectoryW((data + L"\\behaviour").c_str(), nullptr);
  {
    std::FILE* m = nullptr;
    if (_wfopen_s(&m, list.c_str(), L"wb") == 0 && m) std::fputs("ninja-mod\nother-mod\n", m), std::fclose(m);
  }
  SetEnvironmentVariableW(L"HOD_FEATURE_DATA", data.c_str());
  SetEnvironmentVariableW(L"HOD_BEHAVIOUR", L"@mods.txt");
  SetEnvironmentVariableW(L"HOD_FEATURES", L"roster,chapters");
  code = RunChild("context");
  SetEnvironmentVariableW(L"HOD_BEHAVIOUR", nullptr);
  SetEnvironmentVariableW(L"HOD_FEATURES", nullptr);
  SetEnvironmentVariableW(L"HOD_FEATURE_DATA", nullptr);
  DeleteFileW(list.c_str());
  RemoveDirectoryW((data + L"\\behaviour").c_str());
  RemoveDirectoryW(data.c_str());
  DeleteFileW(mods_file.c_str());
  RemoveDirectoryW(mods_dir.c_str());
  CHECK(code == EXCEPTION_ACCESS_VIOLATION);
  r = FirstReport(logs);
  CHECK(!r.empty());
  std::printf("--- context report (first lines) ---\n%s\n", r.substr(0, 1600).c_str());
  CHECK(Has(r, "mods (hodmods\\active_mods.txt, written by the Mod Loader at this start):\n"
               "  mod ninja-mod 3 Ninja Mod\n"
               "  package 64 chapter Castle Remix\n"));
  CHECK(Has(r, "  behaviour engine (HOD_BEHAVIOUR, load order): ninja-mod,other-mod\n"));
  CHECK(Has(r, "  features (HOD_FEATURES): roster,chapters\n"));
  CHECK(Has(r, "api   api                      stage.clear\n"));
  CHECK(Has(r, "wasm  other-mod                tick  open\n"));
  CHECK(Has(r, "lua   ninja-mod                player_update  OPEN on the crashing thread\n"));
  const size_t calls_at = r.find("last calls into mod code");
  const size_t guest_at = r.find("guest: ");
  const size_t stack_at = r.find("stack (named");
  CHECK(calls_at != std::string::npos && guest_at != std::string::npos && calls_at < guest_at && guest_at < stack_at);
  CHECK(Has(r, "  sub_82001234+0x"));
  ClearReports(logs);

  if (g_fail) {
    std::printf("test_crash_log: %d failure(s)\n", g_fail);
    return 1;
  }
  std::printf("test_crash_log: OK\n");
  return 0;
}
