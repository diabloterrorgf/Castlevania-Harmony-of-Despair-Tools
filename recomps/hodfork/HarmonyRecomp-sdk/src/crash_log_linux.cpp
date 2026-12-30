// harmonyrecomp - crash report on Linux (T-recomp-fork-linux-crash-report): logs/crash_<time>_<n>.txt next to the program, the
// same report as crash_log.cpp writes on Windows and the Mod Loader reads (hodlib/forkcrash.py).
//
// - A signal handler for the five signals a crash ends in. The SDK's own crash reporter (rexglue crash_posix.cpp) was
//   installed before it: it runs afterwards, writes the log's part and ends the process. The SDK's handler for guest memory
//   is installed later, when the title loads, so it comes first and only hands on what it does not resolve itself.
// - The stack is walked with the unwind tables. A call to an address without code has none: then the return addresses
//   on the stack are listed.
// - Each frame is library + offset, named from the library's own symbol table: no map file beside the program, and the
//   names always fit the build.
// - The handler takes no memory from the heap (the crash may be in it): the streams are opened at boot. Readable names of C++
//   functions are the exception, and they are left out when the C library is on the stack.

#include "crash_log.h"

#if defined(__linux__) && !defined(__ANDROID__)

#include <cxxabi.h>
#include <dlfcn.h>
#include <elf.h>
#include <fcntl.h>
#include <link.h>
#include <pthread.h>
#include <setjmp.h>
#include <signal.h>
#include <stdio_ext.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <time.h>
#include <ucontext.h>
#include <unistd.h>
#include <unwind.h>

#include <atomic>
#include <cerrno>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <string>

#include <rex/kernel/thread_state.h>

#include "crash_context.h"
#include "crash_guest.h"
#include "crash_map.h"
#include "version_text.h"
#include "hod/platform/guarded.h"

namespace harmony {
namespace {

constexpr int kMaxFrames = 64;
constexpr int kMaxGuesses = 24;
constexpr size_t kPathChars = 4096;
constexpr unsigned kSeconds = 10;  // a report that hangs ends the process then
constexpr int kSignals[] = {SIGSEGV, SIGBUS, SIGILL, SIGFPE, SIGABRT};
constexpr int kSignalCount = sizeof(kSignals) / sizeof(kSignals[0]);

struct sigaction g_previous[kSignalCount];
std::atomic<int> g_reports{0};
std::atomic<int> g_writer{0};  // the thread writing a report, 0 when none
sigjmp_buf g_back;             // where a fault inside the report goes on
char g_dir[kPathChars] = {};   // the logs folder
char g_exe[kPathChars] = {};
long g_utc_offset = 0;
bool g_exe_named = false;
std::FILE* g_out = nullptr;  // opened on /dev/null at boot, put on the report's file at the crash
char g_out_buffer[16384];

// One report at a time (statics: the handler's stack is small).
struct Frame {
  uint64_t address = 0;
  uint64_t base = 0;  // the library's load address; meaningless without a path
  char path[kPathChars] = {};
  char name[64] = {};
  bool recompiled = false;  // a guest function's recompiled body, not a port of it
};
Frame g_frames[kMaxFrames];
crashmap::FrameName g_names[kMaxFrames];
Frame g_at;

int ThisThread() { return static_cast<int>(syscall(SYS_gettid)); }

bool Readable(const void* p, size_t size) { return p && hod::platform::detail::PagesReadable(p, size); }

const char* SignalName(int signal) {
  switch (signal) {
    case SIGSEGV:
      return "SIGSEGV (memory access)";
    case SIGBUS:
      return "SIGBUS (memory access)";
    case SIGILL:
      return "SIGILL (illegal instruction)";
    case SIGFPE:
      return "SIGFPE (arithmetic)";
    case SIGABRT:
      return "SIGABRT (the program ended itself)";
    default:
      return "signal";
  }
}

uint64_t InstructionOf(const ucontext_t* c) {
#if defined(__x86_64__)
  return static_cast<uint64_t>(c->uc_mcontext.gregs[REG_RIP]);
#else
  return c->uc_mcontext.pc;
#endif
}

uint64_t StackOf(const ucontext_t* c) {
#if defined(__x86_64__)
  return static_cast<uint64_t>(c->uc_mcontext.gregs[REG_RSP]);
#else
  return c->uc_mcontext.sp;
#endif
}

void CopyCut(char* dst, size_t size, const char* src) {
  size_t n = 0;
  for (; src && src[n] && n + 1 < size; ++n) dst[n] = src[n];
  dst[n] = 0;
}

// ---- the frames ----

void FillModule(Frame& fr) {
  fr.base = 0;
  fr.path[0] = fr.name[0] = 0;
  fr.recompiled = false;
  Dl_info info{};
  link_map* map = nullptr;
  if (!dladdr1(reinterpret_cast<void*>(fr.address), &info, reinterpret_cast<void**>(&map), RTLD_DL_LINKMAP) || !map) return;
  fr.base = map->l_addr;
  CopyCut(fr.path, sizeof(fr.path), map->l_name && map->l_name[0] ? map->l_name : g_exe);
  const char* slash = std::strrchr(fr.path, '/');
  CopyCut(fr.name, sizeof(fr.name), slash ? slash + 1 : fr.path);
}

void Describe(const Frame& fr, char* out, size_t size) {
  if (fr.path[0]) {
    std::snprintf(out, size, "%s+0x%llX", fr.name, static_cast<unsigned long long>(fr.address - fr.base));
  } else {
    std::snprintf(out, size, "0x%llX", static_cast<unsigned long long>(fr.address));
  }
}

struct Walk {
  uint64_t start = 0;  // the crash's instruction: the frames before it are this handler's
  bool found = false;
  int count = 0;
};

_Unwind_Reason_Code WalkFrame(_Unwind_Context* context, void* arg) {
  auto& w = *static_cast<Walk*>(arg);
  const uint64_t at = _Unwind_GetIP(context);
  if (!at || w.count == kMaxFrames) return _URC_END_OF_STACK;
  if (!w.found && at != w.start) return _URC_NO_REASON;
  w.found = true;
  g_frames[w.count++].address = at;
  return _URC_NO_REASON;
}

/** Whether `at` follows a call instruction, as a return address does. */
bool AfterCall(uint64_t at) {
  if (at < 8 || !Readable(reinterpret_cast<const void*>(at - 7), 7)) return false;
  const auto* b = reinterpret_cast<const uint8_t*>(at - 7);
#if defined(__x86_64__)
  if (b[2] == 0xE8) return true;
  for (int i = 0; i < 6; ++i)  // (FF /2, 2 to 7 bytes long)
    if (b[i] == 0xFF && (b[i + 1] & 0x38) == 0x10) return true;
  return false;
#else
  uint32_t op = 0;
  std::memcpy(&op, b + 3, 4);
  return (op & 0xFC000000u) == 0x94000000u || (op & 0xFFFFFC1Fu) == 0xD63F0000u;  // bl, blr
#endif
}

/** Fills g_frames; *guessed: they are return addresses found on the stack, not a walk. */
int WalkStack(const ucontext_t* context, bool* guessed) {
  Walk w;
  w.start = InstructionOf(context);
  _Unwind_Backtrace(WalkFrame, &w);
  *guessed = false;
  if (w.count > 1) return w.count;
  // no way on from there (a call through a bad pointer)
  g_frames[0].address = w.start;
  int count = 1;
#if defined(__aarch64__)
  if (AfterCall(context->uc_mcontext.regs[30])) g_frames[count++].address = context->uc_mcontext.regs[30];
#endif
  const auto* at = reinterpret_cast<const uint64_t*>(StackOf(context) & ~uint64_t{7});
  for (int i = 0; i < 1024 && count < kMaxGuesses; ++i, ++at) {
    if ((i == 0 || (reinterpret_cast<uintptr_t>(at) & 0xFFF) == 0) && !Readable(at, 8)) break;
    Frame& fr = g_frames[count];
    fr.address = *at;
    if (!AfterCall(fr.address)) continue;
    FillModule(fr);
    if (fr.path[0]) ++count;
  }
  *guessed = count > 1;
  return count;
}

// ---- their names ----

struct File {
  const uint8_t* bytes = nullptr;
  size_t size = 0;

  explicit File(const char* path) {
    const int fd = open(path, O_RDONLY | O_CLOEXEC);
    if (fd < 0) return;
    struct stat st {};
    if (fstat(fd, &st) == 0 && S_ISREG(st.st_mode) && st.st_size > 0) {
      void* p = mmap(nullptr, static_cast<size_t>(st.st_size), PROT_READ, MAP_PRIVATE, fd, 0);
      if (p != MAP_FAILED) bytes = static_cast<const uint8_t*>(p), size = static_cast<size_t>(st.st_size);
    }
    close(fd);
  }
  ~File() {
    if (bytes) munmap(const_cast<uint8_t*>(bytes), size);
  }
  File(const File&) = delete;
  File& operator=(const File&) = delete;

  bool Has(uint64_t at, uint64_t n) const { return at <= size && n <= size - at; }
  template <class T>
  bool Get(uint64_t at, T* out) const {
    if (!Has(at, sizeof(T))) return false;
    std::memcpy(out, bytes + at, sizeof(T));
    return true;
  }
};

/** The library's symbol table: the full one, else the one of its exported functions. False when it has neither. */
bool FindSymbols(const File& f, Elf64_Shdr* symbols, Elf64_Shdr* strings, bool* full) {
  Elf64_Ehdr head;
  if (!f.Get(0, &head) || std::memcmp(head.e_ident, ELFMAG, SELFMAG) != 0 || head.e_ident[EI_CLASS] != ELFCLASS64 ||
      head.e_shentsize != sizeof(Elf64_Shdr))
    return false;
  bool any = false;
  for (unsigned i = 0; i < head.e_shnum; ++i) {
    Elf64_Shdr s, t;
    if (!f.Get(head.e_shoff + uint64_t{i} * sizeof(s), &s)) return false;
    if ((s.sh_type != SHT_SYMTAB && (s.sh_type != SHT_DYNSYM || any)) || s.sh_entsize != sizeof(Elf64_Sym)) continue;
    if (!f.Get(head.e_shoff + uint64_t{s.sh_link} * sizeof(t), &t)) continue;
    if (!f.Has(s.sh_offset, s.sh_size) || !f.Has(t.sh_offset, t.sh_size)) continue;
    *symbols = s, *strings = t, *full = s.sh_type == SHT_SYMTAB;
    any = true;
    if (*full) break;
  }
  return any;
}

/** Names the frames index[0..n) of one library, one pass over its symbols. */
void NameFrom(const char* path, const int* index, int n) {
  const File f(path);
  Elf64_Shdr symbols, strings;
  bool full = false;
  if (!f.bytes || !FindSymbols(f, &symbols, &strings, &full)) return;
  static constexpr char kBody[] = "__imp__";  // the recompiled body of a guest function; sub_X names it too, or its port
  constexpr size_t kBodyLen = sizeof(kBody) - 1;
  const char* text = reinterpret_cast<const char*>(f.bytes + strings.sh_offset);
  for (uint64_t at = 0; at + sizeof(Elf64_Sym) <= symbols.sh_size; at += sizeof(Elf64_Sym)) {
    Elf64_Sym s;
    std::memcpy(&s, f.bytes + symbols.sh_offset + at, sizeof(s));
    const int type = ELF64_ST_TYPE(s.st_info);
    if (s.st_shndx == SHN_UNDEF || s.st_shndx == SHN_ABS || (type != STT_FUNC && type != STT_NOTYPE && type != STT_GNU_IFUNC)) continue;
    if (s.st_name >= strings.sh_size || !text[s.st_name] || text[s.st_name] == '$') continue;  // ($x, $d: arm64's code/data marks)
    for (int k = 0; k < n; ++k) {
      const int i = index[k];
      // (frames past #00 hold return addresses: look the call up, which may end its function)
      const uint64_t offset = g_frames[i].address - g_frames[i].base - (i > 0 ? 1 : 0);
      crashmap::FrameName& name = g_names[i];
      if (s.st_value > offset || (name.found && name.symbol_rva > s.st_value)) continue;
      const char* symbol = text + s.st_name;
      const size_t room = strings.sh_size - s.st_name;
      const bool body = room > kBodyLen && std::memcmp(symbol, kBody, kBodyLen) == 0;
      const bool same = name.found && name.symbol_rva == s.st_value;
      if (!same) g_frames[i].recompiled = false;
      g_frames[i].recompiled |= body;
      if (same && (body || std::strncmp(name.name, kBody, kBodyLen) != 0)) continue;  // (the plainer name stays)
      name.found = true;
      name.symbol_rva = s.st_value;
      const size_t len = strnlen(symbol, room < sizeof(name.name) - 1 ? room : sizeof(name.name) - 1);
      std::memcpy(name.name, symbol, len);
      name.name[len] = 0;
    }
  }
}

void NameFrames(int count) {
  static bool done[kMaxFrames];
  static int index[kMaxFrames];
  for (int i = 0; i < count; ++i) g_names[i] = crashmap::FrameName{}, done[i] = false;
  for (int i = 0; i < count; ++i) {
    if (done[i] || !g_frames[i].path[0]) continue;
    int n = 0;
    for (int j = i; j < count; ++j) {
      if (done[j] || g_frames[j].base != g_frames[i].base || std::strcmp(g_frames[j].path, g_frames[i].path) != 0) continue;
      done[j] = true;
      index[n++] = j;
    }
    NameFrom(g_frames[i].path, index, n);
  }
}

// ---- the report ----

void WriteRegisters(std::FILE* f, const ucontext_t* c) {
#if defined(__x86_64__)
  const auto r = [c](int i) { return static_cast<unsigned long long>(c->uc_mcontext.gregs[i]); };
  std::fprintf(f, "rax=%016llX rbx=%016llX rcx=%016llX rdx=%016llX\n", r(REG_RAX), r(REG_RBX), r(REG_RCX), r(REG_RDX));
  std::fprintf(f, "rsi=%016llX rdi=%016llX rbp=%016llX rsp=%016llX\n", r(REG_RSI), r(REG_RDI), r(REG_RBP), r(REG_RSP));
  std::fprintf(f, "r8 =%016llX r9 =%016llX r10=%016llX r11=%016llX\n", r(REG_R8), r(REG_R9), r(REG_R10), r(REG_R11));
  std::fprintf(f, "r12=%016llX r13=%016llX r14=%016llX r15=%016llX\n", r(REG_R12), r(REG_R13), r(REG_R14), r(REG_R15));
#else
  for (int i = 0; i < 31; ++i) {
    std::fprintf(f, "x%-2d=%016llX%s", i, static_cast<unsigned long long>(c->uc_mcontext.regs[i]), (i % 4) == 3 ? "\n" : " ");
  }
  std::fprintf(f, "sp =%016llX\n", static_cast<unsigned long long>(c->uc_mcontext.sp));
#endif
}

void WriteFault(std::FILE* f, int signal, const siginfo_t* info, const ucontext_t* context) {
  if (signal != SIGSEGV && signal != SIGBUS) return;
  if (info->si_code <= 0) {
    std::fprintf(f, "  sent by process %d\n", static_cast<int>(info->si_pid));
    return;
  }
  const auto address = reinterpret_cast<uint64_t>(info->si_addr);
  if (info->si_code == SI_KERNEL) {
    std::fprintf(f, "  an address no program can have (one of the registers)\n");
    return;
  }
  const char* how = "access to";
#if defined(__x86_64__)
  const auto error = context->uc_mcontext.gregs[REG_ERR];
  how = (error & 16) || address == InstructionOf(context) ? "execute" : (error & 2) ? "write" : "read";
#else
  if (address == InstructionOf(context)) how = "execute";
#endif
  std::fprintf(f, "  %s address 0x%llX\n", how, static_cast<unsigned long long>(address));
}

/** Whether taking heap memory could wait for ever: the C library is among the innermost frames. */
bool InLibc(int signal, int count) {
  if (signal == SIGABRT) return true;
  for (int i = 0; i < count && i < 12; ++i)
    if (std::strncmp(g_frames[i].name, "libc.", 5) == 0 || std::strncmp(g_frames[i].name, "ld-", 3) == 0) return true;
  return false;
}

void WriteReport(std::FILE* f, int signal, const siginfo_t* info, const ucontext_t* context, int thread,
                 rex::kernel::ThreadState* state) {
  char where[160];
  g_at.address = InstructionOf(context);
  FillModule(g_at);
  Describe(g_at, where, sizeof(where));
  std::fprintf(f, "exception %s at %s (thread %d)\n", SignalName(signal), where, thread);
  WriteFault(f, signal, info, context);
  WriteRegisters(f, context);
  std::fflush(f);  // (each part survives a fault further on)
  std::fprintf(f, "%s\n", OPENHOD_VERSION_TEXT);
  const char* slash = std::strrchr(g_exe, '/');
  std::fprintf(f, "map: %s %s\n", slash ? slash + 1 : g_exe,
               g_exe_named ? "has its own names (no map needed)" : "has no symbol table (its frames are not named)");
  crashctx::Write(f, static_cast<uint32_t>(thread));
  std::fflush(f);

  bool guessed = false;
  const int count = WalkStack(context, &guessed);
  for (int i = 0; i < count; ++i) FillModule(g_frames[i]);
  NameFrames(count);
  crashguest::Write(f, g_names, count, state, Readable);
  std::fflush(f);

  std::fprintf(f, "stack (%s; sub_XXXXXXXX is the guest function at 0xXXXXXXXX):\n",
               guessed ? "it could not be walked: the return addresses on it, some may be old" : "named from each library's symbols");
  const bool plain = InLibc(signal, guessed ? 1 : count);  // (guessed frames can be old ones)
  for (int i = 0; i < count; ++i) {
    Describe(g_frames[i], where, sizeof(where));
    std::fprintf(f, "  #%02d %s", i, where);
    const crashmap::FrameName& n = g_names[i];
    if (n.found) {
      std::fflush(f);
      int status = -1;
      char* pretty = !plain && n.name[0] == '_' && n.name[1] == 'Z' ? abi::__cxa_demangle(n.name, nullptr, nullptr, &status) : nullptr;
      std::fprintf(f, "  %.400s+0x%llX", pretty && status == 0 ? pretty : n.name,
                   static_cast<unsigned long long>(g_frames[i].address - g_frames[i].base - n.symbol_rva));
      std::free(pretty);
      uint32_t guest = 0;
      if (crashmap::GuestFunctionOf(n.name, &guest))
        std::fprintf(f, "  [guest %08X, %s]", guest, g_frames[i].recompiled ? "recompiled" : "port");
    }
    std::fprintf(f, "\n");
  }
}

/** Puts g_out on the new report's file; false when it can't be made. */
bool OpenReport(int index) {
  static char path[kPathChars + 64];
  timespec now{};
  clock_gettime(CLOCK_REALTIME, &now);
  // (localtime() may take a lock and memory: the clock's offset was read at boot)
  using namespace std::chrono;
  const sys_seconds local{seconds{now.tv_sec + g_utc_offset}};
  const auto day = floor<days>(local);
  const year_month_day date{day};
  const hh_mm_ss clock{local - day};
  std::snprintf(path, sizeof(path), "%s/crash_%04d%02u%02u_%02d%02d%02d_%d.txt", g_dir, static_cast<int>(date.year()),
                static_cast<unsigned>(date.month()), static_cast<unsigned>(date.day()), static_cast<int>(clock.hours().count()),
                static_cast<int>(clock.minutes().count()), static_cast<int>(clock.seconds().count()), index);
  const int fd = open(path, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0644);
  if (fd < 0) return false;
  const bool ok = dup3(fd, fileno(g_out), O_CLOEXEC) >= 0;
  close(fd);
  return ok;
}

/** Hands the signal to the handler that was there before; without one the process ends as it would have. */
void HandOn(int signal, siginfo_t* info, void* context) {
  for (int i = 0; i < kSignalCount; ++i) {
    if (kSignals[i] != signal) continue;
    const struct sigaction& was = g_previous[i];
    if ((was.sa_flags & SA_SIGINFO) && was.sa_sigaction) return was.sa_sigaction(signal, info, context);
    if (!(was.sa_flags & SA_SIGINFO) && was.sa_handler != SIG_DFL && was.sa_handler != SIG_IGN) return was.sa_handler(signal);
  }
  struct sigaction end {};
  end.sa_handler = SIG_DFL;
  sigaction(signal, &end, nullptr);
  raise(signal);  // (blocked until this handler returns, unless it was unblocked)
}

void OnSignal(int signal, siginfo_t* info, void* context) {
  const int self = ThisThread();
  if (g_writer.load(std::memory_order_acquire) == self) siglongjmp(g_back, 1);  // (a fault inside the report)
  const int index = g_reports.fetch_add(1) + 1;  // (a few at most, as on Windows)
  bool mine = index <= 5;
  for (int waited = 0, none = 0; mine && !g_writer.compare_exchange_strong(none, self, std::memory_order_acquire); none = 0) {
    const timespec ms{0, 1000000};
    nanosleep(&ms, nullptr);
    if (++waited > 12000) mine = false;
  }
  if (mine) {
    alarm(kSeconds);
    sigset_t open_signals, before;
    sigemptyset(&open_signals);
    for (const int s : kSignals) sigaddset(&open_signals, s);
    sigaddset(&open_signals, SIGALRM);
    pthread_sigmask(SIG_UNBLOCK, &open_signals, &before);
    static volatile bool opened;
    opened = false;
    if (sigsetjmp(g_back, 1) == 0) {
      opened = OpenReport(index);
      if (opened) WriteReport(g_out, signal, info, static_cast<const ucontext_t*>(context), self, rex::kernel::ThreadState::Get());
    } else if (opened) {
      std::fprintf(g_out, "\n(the report ends here: a fault while it was written)\n");
    }
    if (opened) std::fflush(g_out);
    alarm(0);
    pthread_sigmask(SIG_SETMASK, &before, nullptr);
    g_writer.store(0, std::memory_order_release);
  }
  HandOn(signal, info, context);
}

// ---- read at boot, printed by every report ----

bool FileText(const std::string& path, std::string* out) {
  std::FILE* file = std::fopen(path.c_str(), "rbe");
  if (!file) return false;
  char part[4096];
  while (const size_t n = std::fread(part, 1, sizeof(part), file)) out->append(part, n);
  std::fclose(file);
  return true;
}

std::string EnvList(const char* name) {
  const char* v = std::getenv(name);
  return v ? v : "";
}

/** HOD_BEHAVIOUR; "@mods.txt": the ids of <HOD_FEATURE_DATA>/behaviour/mods.txt, the list too long for a variable. */
std::string BehaviourList() {
  const std::string list = EnvList("HOD_BEHAVIOUR"), data = EnvList("HOD_FEATURE_DATA");
  std::string ids, out;
  if (list != "@mods.txt" || data.empty()) return list;
  if (!FileText(data + "/behaviour/mods.txt", &ids)) return list + " (can't be read)";
  while (!ids.empty() && (ids.back() == '\n' || ids.back() == '\r')) ids.pop_back();
  for (const char ch : ids)
    if (ch != '\r') out += ch == '\n' ? ',' : ch;
  return out;
}

void SnapshotMods(const std::string& folder) {
  const std::string path = folder + "/hodmods/active_mods.txt";
  std::string mods;
  const bool have = FileText(path, &mods);
  int64_t age = 0;
  struct stat st {};
  if (have && stat(path.c_str(), &st) == 0) age = static_cast<int64_t>(std::time(nullptr)) - static_cast<int64_t>(st.st_mtime);
  crashctx::SetMods(have ? mods.data() : nullptr, mods.size(), BehaviourList().c_str(), EnvList("HOD_FEATURES").c_str(),
                    age > 0 ? age : 0);
}

}  // namespace

void InstallCrashLog() {
  const ssize_t n = readlink("/proc/self/exe", g_exe, sizeof(g_exe) - 1);
  if (n <= 0) return;
  g_exe[n] = 0;
  const std::string folder(g_exe, static_cast<size_t>(std::strrchr(g_exe, '/') - g_exe));
  if (folder.size() + 8 >= sizeof(g_dir)) return;
  SnapshotMods(folder);
  CopyCut(g_dir, sizeof(g_dir), (folder + "/logs").c_str());
  mkdir(g_dir, 0755);
  {
    const File self(g_exe);
    Elf64_Shdr symbols, strings;
    bool full = false;
    g_exe_named = self.bytes && FindSymbols(self, &symbols, &strings, &full) && full;
  }
  const std::time_t now = std::time(nullptr);
  std::tm local{};
  if (localtime_r(&now, &local)) g_utc_offset = local.tm_gmtoff;
  if (!g_out) g_out = std::fopen("/dev/null", "we");
  if (!g_out) return;
  setvbuf(g_out, g_out_buffer, _IOFBF, sizeof(g_out_buffer));
  __fsetlocking(g_out, FSETLOCKING_BYCALLER);  // (one writer at a time, g_writer; a fault inside the report leaves no lock)
  Walk primer;  // (the unwinder and the thread's state load what they need now, not in a crash)
  _Unwind_Backtrace(WalkFrame, &primer);
  rex::kernel::ThreadState::Get();
  for (int i = 0; i < kSignalCount; ++i) {
    struct sigaction action {};
    action.sa_sigaction = OnSignal;
    action.sa_flags = SA_SIGINFO | SA_ONSTACK;
    sigemptyset(&action.sa_mask);
    struct sigaction was {};
    if (sigaction(kSignals[i], &action, &was) != 0) continue;
    if (!((was.sa_flags & SA_SIGINFO) && was.sa_sigaction == OnSignal)) g_previous[i] = was;
  }
}

}  // namespace harmony

#endif
