// End-to-end test of the crash log on Linux (T-recomp-fork-linux-crash-report), the counterpart of test_crash_log.cpp: this
// program runs itself as a child that installs the crash log and crashes inside a function named sub_82001234, then
// reads the report the child wrote to logs/ beside it. Run by tools/recompfork/run_tests_linux.py (linux_tests.txt).
//   test_crash_log_linux          the test
//   test_crash_log_linux MODE     a child (crashes on purpose)

#include <fcntl.h>
#include <glob.h>
#include <signal.h>
#include <sys/mman.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <unistd.h>

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iterator>
#include <new>
#include <string>
#include <thread>

#include <rex/kernel/thread_state.h>

#include "crash_context.h"
#include "crash_log.h"

namespace {

int g_fail = 0;

#define CHECK(cond)                                               \
  do {                                                            \
    if (!(cond)) {                                                \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
      ++g_fail;                                                   \
    }                                                             \
  } while (0)

std::string g_exe, g_dir;

std::string Reports(bool remove, int* count = nullptr) {
  glob_t found{};
  std::string text;
  if (glob((g_dir + "/logs/crash_*.txt").c_str(), 0, nullptr, &found) == 0) {
    for (size_t i = 0; i < found.gl_pathc; ++i) {
      std::ifstream f(found.gl_pathv[i], std::ios::binary);
      if (i == 0) text.assign(std::istreambuf_iterator<char>(f), {});
      if (remove) unlink(found.gl_pathv[i]);
    }
  }
  if (count) *count = static_cast<int>(found.gl_pathc);
  globfree(&found);
  return text;
}

/** Runs a child; its wait status. */
int RunChild(const char* mode) {
  Reports(true);
  const pid_t pid = fork();
  if (pid == 0) {
    execl(g_exe.c_str(), g_exe.c_str(), mode, nullptr);
    _exit(99);
  }
  int status = 0;
  for (int i = 0; i < 3000; ++i) {
    if (waitpid(pid, &status, WNOHANG) == pid) return status;
    usleep(10000);
  }
  kill(pid, SIGKILL);
  waitpid(pid, &status, 0);
  std::printf("  %s: no end after 30 s\n", mode);
  return -1;
}

bool Has(const std::string& text, const char* what) {
  if (text.find(what) != std::string::npos) return true;
  std::printf("  report lacks: %s\n", what);
  return false;
}

bool Died(int status, int signal) { return WIFSIGNALED(status) && WTERMSIG(status) == signal; }

}  // namespace

// The crashing function: a guest-style name, as a port of guest function 0x82001234 would have.
volatile int* volatile g_bad = nullptr;
extern "C" __attribute__((noinline)) void sub_82001234(int value) { *g_bad = value; }
extern "C" __attribute__((noinline)) void sub_82005678(int value) {
  sub_82001234(value + 1);
  g_bad = nullptr;  // not a tail call
}
// A recompiled function nothing replaced: its body and the weak name for it, as the recompiler writes them.
extern "C" __attribute__((noinline)) void __imp__sub_82007777(int value) {
  sub_82005678(value);
  g_bad = nullptr;
}
extern "C" __attribute__((weak, alias("__imp__sub_82007777"))) void sub_82007777(int value);
extern "C" __attribute__((noinline)) int sub_82003000(int depth) {
  volatile char pad[512];
  pad[0] = static_cast<char>(depth);
  return sub_82003000(depth + 1) + pad[0];
}
namespace harmony::testing {
__attribute__((noinline)) void CallThrough(void (*volatile f)()) {
  f();
  g_bad = nullptr;
}
}  // namespace harmony::testing

namespace {

alignas(64) unsigned char g_state_storage[sizeof(rex::kernel::ThreadState)];

void Before(int, siginfo_t*, void*) {  // (stands for the SDK's reporter: runs after ours)
  static const char text[] = "handed on\n";
  const int fd = open((g_dir + "/logs/handed_on.txt").c_str(), O_WRONLY | O_CREAT | O_TRUNC, 0644);
  if (write(fd, text, sizeof(text) - 1) < 0) _exit(98);
  _exit(77);
}

struct sigaction g_ours;
void First(int signal, siginfo_t* info, void* context) {  // (stands for the SDK's guest memory: installed after ours)
  g_ours.sa_sigaction(signal, info, context);
}

int Child(const std::string& mode) {
  const rlimit none{0, 0};
  setrlimit(RLIMIT_CORE, &none);
  void* stack = mmap(nullptr, 128 * 1024, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
  const stack_t alternate{stack, 0, 128 * 1024};  // (as rex's PrepareThreadForCrash)
  sigaltstack(&alternate, nullptr);
  if (mode == "chain") {
    struct sigaction a {};
    a.sa_sigaction = Before;
    a.sa_flags = SA_SIGINFO | SA_ONSTACK;
    sigaction(SIGSEGV, &a, nullptr);
  }
  harmony::InstallCrashLog();
  if (mode == "chain") {
    struct sigaction a {};
    a.sa_sigaction = First;
    a.sa_flags = SA_SIGINFO | SA_ONSTACK;
    sigaction(SIGSEGV, &a, &g_ours);
  }
  if (mode == "guest") {
    auto* state = new (g_state_storage) rex::kernel::ThreadState(7, 0x7000F000, 0x7FFF0000, nullptr, nullptr);
    ::PPCContext* c = state->GetContext();
    c->r3.u64 = 0x82123456;
    c->r31.u64 = 0x40001000;
    c->lr = 0x82001250;
    c->ctr.u64 = 0x82009990;
    rex::kernel::ThreadState::Bind(state);
    sub_82007777(1);
  }
  if (mode == "overflow") return sub_82003000(0);
  if (mode == "null") harmony::testing::CallThrough(nullptr);
  if (mode == "abort") std::abort();
  if (mode == "far") g_bad = reinterpret_cast<volatile int*>(0x8000000000000010ull);
  if (mode == "threads") {
    std::thread other([] { sub_82005678(2); });
    sub_82005678(1);
    other.join();
  }
  if (mode == "context") {
    namespace cc = harmony::crashctx;
    cc::End(cc::Begin(cc::kApi, "api", "stage.clear"));
    std::thread([] { cc::Begin(cc::kWasm, "other-mod", "tick"); }).join();
    cc::Begin(cc::kLua, "ninja-mod", "player_update");  // open: the crash comes inside it
  }
  sub_82005678(1);
  return 3;  // not reached
}

}  // namespace

int main(int argc, char** argv) {
  char exe[4096] = {};
  if (readlink("/proc/self/exe", exe, sizeof(exe) - 1) <= 0) return 2;
  g_exe = exe;
  g_dir = g_exe.substr(0, g_exe.rfind('/'));
  if (argc > 1) return Child(argv[1]);
  const std::string name = g_exe.substr(g_dir.size() + 1), mods = g_dir + "/hodmods";
  unlink((mods + "/active_mods.txt").c_str());
  unsetenv("HOD_BEHAVIOUR");
  unsetenv("HOD_FEATURES");

  CHECK(Died(RunChild("host"), SIGSEGV));
  std::string r = Reports(true);
  std::printf("--- host-thread report ---\n%s", r.c_str());
  CHECK(r.starts_with("exception SIGSEGV"));
  CHECK(Has(r, "write address 0x0\n"));
  CHECK(Has(r, "guest: not a guest thread (innermost guest frame #00 sub_82001234)"));
  CHECK(Has(r, ("  #00 " + name + "+0x").c_str()));
  CHECK(Has(r, "  sub_82001234+0x"));
  CHECK(Has(r, "[guest 82001234, port]"));
  CHECK(Has(r, "  sub_82005678+0x"));
  CHECK(Has(r, "  main+0x"));
  CHECK(Has(r, "map: " ) && Has(r, "has its own names"));
  CHECK(Has(r, "mods: no hodmods\\active_mods.txt (not started from the Mod Loader)"));

  CHECK(Died(RunChild("guest"), SIGSEGV));
  r = Reports(true);
  std::printf("--- guest-thread report ---\n%s", r.c_str());
  CHECK(Has(r, "guest: thread 0x7, in guest function sub_82001234 (frame #00)"));
  CHECK(Has(r, "lr =82001250 ctr=82009990"));
  CHECK(Has(r, "r1 =7000F000"));
  CHECK(Has(r, "r3 =82123456"));
  CHECK(Has(r, "r31=40001000"));
  CHECK(Has(r, "[guest 82007777, recompiled]"));

  CHECK(Died(RunChild("overflow"), SIGSEGV));
  r = Reports(true);
  CHECK(Has(r, "  sub_82003000+0x"));
  CHECK(Has(r, "[guest 82003000, port]"));

  CHECK(Died(RunChild("null"), SIGSEGV));
  r = Reports(true);
  std::printf("--- null call ---\n%s", r.substr(r.find("stack (") == std::string::npos ? 0 : r.find("stack (")).c_str());
  CHECK(Has(r, "execute address 0x0"));
  CHECK(Has(r, "harmony::testing::CallThrough(void (*)())+0x"));  // (a readable C++ name)

  CHECK(Died(RunChild("abort"), SIGABRT));
  r = Reports(true);
  CHECK(r.starts_with("exception SIGABRT"));
  CHECK(Has(r, "  main+0x"));

  CHECK(Died(RunChild("far"), SIGSEGV));
  CHECK(Has(Reports(true), "an address no program can have"));

  int count = 0;
  CHECK(Died(RunChild("threads"), SIGSEGV));
  r = Reports(true, &count);
  CHECK(count >= 1 && count <= 2);
  CHECK(Has(r, "  sub_82005678+0x"));

  // between the SDK's two handlers: the one before ours still runs, after the report is written
  const std::string handed = g_dir + "/logs/handed_on.txt";
  unlink(handed.c_str());
  const int status = RunChild("chain");
  CHECK(WIFEXITED(status) && WEXITSTATUS(status) == 77);
  CHECK(access(handed.c_str(), F_OK) == 0);
  unlink(handed.c_str());
  r = Reports(true, &count);
  CHECK(count == 1 && Has(r, "  #00 ") && Has(r, "  sub_82001234+0x") && Has(r, "  main+0x"));

  mkdir(mods.c_str(), 0755);
  std::ofstream(mods + "/active_mods.txt") << "# comment\nmod ninja-mod 3 Ninja Mod\npackage 64 chapter Castle Remix\n";
  const std::string data = g_dir + "/hodmods_data";
  mkdir(data.c_str(), 0755);
  mkdir((data + "/behaviour").c_str(), 0755);
  std::ofstream(data + "/behaviour/mods.txt") << "ninja-mod\nother-mod\n";
  setenv("HOD_FEATURE_DATA", data.c_str(), 1);
  setenv("HOD_BEHAVIOUR", "@mods.txt", 1);
  setenv("HOD_FEATURES", "roster,chapters", 1);
  CHECK(Died(RunChild("context"), SIGSEGV));
  r = Reports(true);
  CHECK(Has(r, "mods (hodmods\\active_mods.txt, written by the Mod Loader at this start):\n"
               "  mod ninja-mod 3 Ninja Mod\n  package 64 chapter Castle Remix\n"));
  CHECK(Has(r, "load order): ninja-mod,other-mod\n"));
  CHECK(Has(r, "  features (HOD_FEATURES): roster,chapters\n"));
  CHECK(Has(r, "wasm  other-mod                tick  open\n"));
  CHECK(Has(r, "player_update  OPEN on the crashing thread\n"));
  unlink((mods + "/active_mods.txt").c_str());

  if (g_fail) std::printf("test_crash_log_linux: %d failure(s)\n", g_fail);
  else std::printf("test_crash_log_linux: OK\n");
  return g_fail ? 1 : 0;
}
