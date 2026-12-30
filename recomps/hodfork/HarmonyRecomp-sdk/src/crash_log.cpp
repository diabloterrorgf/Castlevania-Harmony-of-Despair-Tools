// harmonyrecomp - crash report for fatal native exceptions.
//
// The SDK has no crash handler, so a crash just closes the window and leaves
// nothing in the log. This writes logs/crash_<time>_<n>.txt next to the exe with
// the exception, the x64 registers, a stack trace and the guest registers:
// - each frame is module + offset, named from the module's linker map beside it
//   (OpenHoD.map for the exe; crash_map.h): recompiled guest functions read
//   as sub_XXXXXXXX, so a frame also names its guest function and address;
// - when the faulting thread is a guest thread, its PPC register file (r0-r31,
//   lr, ctr) as recompiled code last stored it, and the innermost guest frame.
//   The recompiled code keeps no guest PC: the guest function comes from the
//   frames, and lr holds the return address of the thread's last guest call.
// (T-recomp-fork-crash-names.)
// Before the guest registers and the frames (crash_context.h; T-recomp-fork-crash-context): whether the map is
// this build's, the mods of this start and the last calls into mod code and the game API, all from buffers filled
// ahead of the crash.

#include "crash_log.h"

#if defined(_WIN32)

#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>

#include <dbghelp.h>

#include <atomic>
#include <cstdio>
#include <cstring>
#include <ctime>
#include <string>

#include <rex/kernel/thread_state.h>

#include "crash_context.h"
#include "crash_guest.h"
#include "crash_map.h"
#include "version_text.h"

#pragma comment(lib, "dbghelp.lib")

namespace harmony {
namespace {

constexpr int kMaxFrames = 64;
constexpr int kPathChars = 1024;  // (longer than MAX_PATH: the process opens such paths, hod/platform/longpaths.h)

std::atomic<int> g_reports{0};
std::atomic<DWORD> g_writer{0};  // the thread writing a report, 0 when none
wchar_t g_dir[kPathChars] = {};

// One report at a time (statics: the faulting thread's stack may be nearly used up).
struct Frame {
  DWORD64 address = 0;
  DWORD64 module_base = 0;  // 0: no module
  wchar_t module_path[kPathChars] = {};
  char module_name[64] = {};
};
Frame g_frames[kMaxFrames];
crashmap::FrameName g_names[kMaxFrames];
uint64_t g_offsets[kMaxFrames];
crashmap::FrameName g_module_names[kMaxFrames];
char g_undecorated[512];
char g_map_note[200] = "map: not checked";  // (CheckMap, at boot)

/** True when [p, p + size) is committed readable memory. */
bool Readable(const void* p, size_t size) {
  if (!p) return false;
  const char* at = static_cast<const char*>(p);
  const char* end = at + size;
  while (at < end) {
    MEMORY_BASIC_INFORMATION mbi{};
    if (!VirtualQuery(at, &mbi, sizeof(mbi))) return false;
    if (mbi.State != MEM_COMMIT) return false;
    const DWORD prot = mbi.Protect & 0xFF;
    if (prot == PAGE_NOACCESS || prot == PAGE_EXECUTE || (mbi.Protect & PAGE_GUARD)) return false;
    at = static_cast<const char*>(mbi.BaseAddress) + mbi.RegionSize;
  }
  return true;
}

void FillModule(Frame& fr) {
  HMODULE module = nullptr;
  if (!GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS |
                              GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                          reinterpret_cast<LPCWSTR>(fr.address), &module) ||
      !module) {
    return;
  }
  fr.module_base = reinterpret_cast<DWORD64>(module);
  GetModuleFileNameW(module, fr.module_path, kPathChars);
  const wchar_t* name = fr.module_path;
  for (const wchar_t* p = fr.module_path; *p; ++p) {
    if (*p == L'\\' || *p == L'/') name = p + 1;
  }
  WideCharToMultiByte(CP_UTF8, 0, name, -1, fr.module_name, sizeof(fr.module_name), nullptr, nullptr);
}

void Describe(const Frame& fr, char* out, size_t out_size) {
  if (fr.module_base) {
    std::snprintf(out, out_size, "%s+0x%llX", fr.module_name,
                  static_cast<unsigned long long>(fr.address - fr.module_base));
  } else {
    std::snprintf(out, out_size, "0x%llX", static_cast<unsigned long long>(fr.address));
  }
}

/** Names every frame from its module's map ("<module>.map" beside it), one pass over each map. */
void NameFrames(int count) {
  for (int i = 0; i < count; ++i) g_names[i] = crashmap::FrameName{};
  bool done[kMaxFrames] = {};
  for (int i = 0; i < count; ++i) {
    if (done[i] || !g_frames[i].module_base) continue;
    // Every frame of this module.
    int index[kMaxFrames];
    int n = 0;
    for (int j = i; j < count; ++j) {
      if (!done[j] && g_frames[j].module_base == g_frames[i].module_base) {
        done[j] = true;
        index[n] = j;
        // Frames past #0 hold return addresses: look up the call instruction (a call that ends a function
        // would otherwise name the next one).
        g_offsets[n] = g_frames[j].address - g_frames[j].module_base - (j > 0 ? 1 : 0);
        ++n;
      }
    }
    static wchar_t map_path[kPathChars];  // (not on the stack, which may be nearly used up; under g_writer)
    wcscpy_s(map_path, g_frames[i].module_path);
    wchar_t* dot = wcsrchr(map_path, L'.');
    wchar_t* slash = wcsrchr(map_path, L'\\');
    if (!dot || (slash && dot < slash)) continue;
    *dot = 0;
    if (wcslen(map_path) + 4 >= kPathChars) continue;  // (wcscat_s would end the process)
    if (wcscat_s(map_path, L".map") != 0) continue;
    std::FILE* map = nullptr;
    if (_wfopen_s(&map, map_path, L"rb") != 0 || !map) continue;
    crashmap::Resolve(map, g_offsets, static_cast<size_t>(n), g_module_names);
    std::fclose(map);
    for (int k = 0; k < n; ++k) g_names[index[k]] = g_module_names[k];
  }
}

/** The map's name, undecorated when it is a C++ one ("harmony::Foo::Bar"). */
const char* Pretty(const char* mangled) {
  if (mangled[0] != '?') return mangled;
  if (UnDecorateSymbolName(mangled, g_undecorated, sizeof(g_undecorated), UNDNAME_NAME_ONLY)) {
    return g_undecorated;
  }
  return mangled;
}

bool IsFatal(DWORD code) {
  switch (code) {
    case EXCEPTION_ACCESS_VIOLATION:
    case EXCEPTION_ILLEGAL_INSTRUCTION:
    case EXCEPTION_PRIV_INSTRUCTION:
    case EXCEPTION_INT_DIVIDE_BY_ZERO:
    case EXCEPTION_STACK_OVERFLOW:
    case EXCEPTION_IN_PAGE_ERROR:
    case EXCEPTION_ARRAY_BOUNDS_EXCEEDED:
    case 0xC0000409:  // STATUS_STACK_BUFFER_OVERRUN (also abort()/__fastfail)
    case 0xC0000374:  // heap corruption
      return true;
    default:
      return false;
  }
}

CONTEXT g_walk;

int WalkStack(const CONTEXT& start) {
  g_walk = start;
  CONTEXT& ctx = g_walk;
  int count = 0;
  for (; count < kMaxFrames && ctx.Rip; ++count) {
    Frame& fr = g_frames[count];
    fr.address = ctx.Rip;
    fr.module_base = 0;
    fr.module_path[0] = 0;
    fr.module_name[0] = 0;
    DWORD64 image_base = 0;
    auto* entry = RtlLookupFunctionEntry(ctx.Rip, &image_base, nullptr);
    if (!entry) {
      // Leaf function: return address is at [rsp].
      if (!ctx.Rsp || !Readable(reinterpret_cast<const void*>(ctx.Rsp), 8)) {
        ++count;
        break;
      }
      ctx.Rip = *reinterpret_cast<DWORD64*>(ctx.Rsp);
      ctx.Rsp += 8;
      continue;
    }
    void* handler_data = nullptr;
    DWORD64 establisher = 0;
    RtlVirtualUnwind(UNW_FLAG_NHANDLER, image_base, ctx.Rip, entry, &ctx, &handler_data,
                     &establisher, nullptr);
  }
  return count;
}

Frame g_at;
wchar_t g_file[kPathChars];

/** Writes report `index`; thread_id and state are the faulting thread's. Runs under g_writer. */
void WriteReportLocked(EXCEPTION_POINTERS* info, int index, DWORD thread_id, rex::kernel::ThreadState* state) {
  wchar_t* file = g_file;
  std::time_t now = std::time(nullptr);
  std::tm tm_now{};
  localtime_s(&tm_now, &now);
  swprintf_s(file, kPathChars, L"%ls\\crash_%04d%02d%02d_%02d%02d%02d_%d.txt", g_dir, tm_now.tm_year + 1900,
             tm_now.tm_mon + 1, tm_now.tm_mday, tm_now.tm_hour, tm_now.tm_min, tm_now.tm_sec, index);
  FILE* f = nullptr;
  if (_wfopen_s(&f, file, L"w") != 0 || !f) return;

  const EXCEPTION_RECORD* rec = info->ExceptionRecord;
  const CONTEXT& ctx = *info->ContextRecord;
  const int frame_count = WalkStack(ctx);
  for (int i = 0; i < frame_count; ++i) FillModule(g_frames[i]);
  NameFrames(frame_count);

  Frame& at = g_at;
  at.module_base = 0;
  at.module_path[0] = 0;
  at.module_name[0] = 0;
  at.address = reinterpret_cast<DWORD64>(rec->ExceptionAddress);
  FillModule(at);
  char where[160];
  Describe(at, where, sizeof(where));
  std::fprintf(f, "exception 0x%08lX at %s (thread %lu)\n", rec->ExceptionCode, where,
               thread_id);
  if (rec->ExceptionCode == EXCEPTION_ACCESS_VIOLATION && rec->NumberParameters >= 2) {
    std::fprintf(f, "  %s address 0x%llX\n",
                 rec->ExceptionInformation[0] == 0   ? "read"
                 : rec->ExceptionInformation[0] == 1 ? "write"
                                                     : "execute",
                 static_cast<unsigned long long>(rec->ExceptionInformation[1]));
  }
  std::fprintf(f,
               "rax=%016llX rbx=%016llX rcx=%016llX rdx=%016llX\n"
               "rsi=%016llX rdi=%016llX rbp=%016llX rsp=%016llX\n"
               "r8 =%016llX r9 =%016llX r10=%016llX r11=%016llX\n"
               "r12=%016llX r13=%016llX r14=%016llX r15=%016llX\n",
               ctx.Rax, ctx.Rbx, ctx.Rcx, ctx.Rdx, ctx.Rsi, ctx.Rdi, ctx.Rbp, ctx.Rsp, ctx.R8,
               ctx.R9, ctx.R10, ctx.R11, ctx.R12, ctx.R13, ctx.R14, ctx.R15);

  std::fflush(f);  // the header survives a fault further on
  std::fprintf(f, "%s\n%s\n", OPENHOD_VERSION_TEXT, g_map_note);
  crashctx::Write(f, thread_id);  // (fixed buffers only)
  std::fflush(f);
  crashguest::Write(f, g_names, frame_count, state, Readable);

  std::fprintf(f, "stack (named from the module's .map; sub_XXXXXXXX is the guest function at 0xXXXXXXXX):\n");
  for (int i = 0; i < frame_count; ++i) {
    Describe(g_frames[i], where, sizeof(where));
    std::fprintf(f, "  #%02d %s", i, where);
    const crashmap::FrameName& n = g_names[i];
    if (n.found) {
      const uint64_t delta = (g_frames[i].address - g_frames[i].module_base) - n.symbol_rva;
      std::fprintf(f, "  %s+0x%llX", Pretty(n.name), static_cast<unsigned long long>(delta));
      uint32_t guest = 0;
      if (crashmap::GuestFunctionOf(n.name, &guest)) {
        std::fprintf(f, "  [guest %08X, %s]", guest,
                     crashmap::IsRecompiledObject(n.object) ? "recompiled" : "port");
      }
      if (n.object[0]) std::fprintf(f, "  (%s)", n.object);
    }
    std::fprintf(f, "\n");
  }
  std::fclose(f);
}

struct ReportJob {
  EXCEPTION_POINTERS* info;
  int index;
  DWORD thread_id;
  rex::kernel::ThreadState* state;
};

DWORD WINAPI ReportThread(void* param) {
  auto* job = static_cast<ReportJob*>(param);
  WriteReportLocked(job->info, job->index, job->thread_id, job->state);
  return 0;
}

void WriteReport(EXCEPTION_POINTERS* info) {
  const DWORD self = GetCurrentThreadId();
  // A fault inside the report on this thread: give up on it (the lock is ours).
  if (g_writer.load(std::memory_order_acquire) == self) return;
  // A few reports at most: an access violation that some code handles itself
  // could come first; the real crash is then in a later file.
  const int index = ++g_reports;
  if (index > 5) return;
  // One at a time: the report uses static buffers. Another crashing thread waits up to 12 s (longer than the
  // stack-overflow helper's 10 s, so the first report can finish before this thread lets the process end).
  const ULONGLONG deadline = GetTickCount64() + 12000;
  for (DWORD expected = 0; !g_writer.compare_exchange_strong(expected, self, std::memory_order_acquire);
       expected = 0) {
    if (GetTickCount64() > deadline) return;
    Sleep(1);
  }
  rex::kernel::ThreadState* state = rex::kernel::ThreadState::Get();  // thread-local: read it here
  if (info->ExceptionRecord->ExceptionCode == EXCEPTION_STACK_OVERFLOW) {
    // Little stack is left on this thread: write the report on a helper with its own stack.
    static ReportJob job;
    job = ReportJob{info, index, self, state};
    HANDLE helper = CreateThread(nullptr, 512 * 1024, ReportThread, &job, STACK_SIZE_PARAM_IS_A_RESERVATION, nullptr);
    if (helper) {
      const DWORD waited = WaitForSingleObject(helper, 10000);
      CloseHandle(helper);
      if (waited == WAIT_TIMEOUT) return;  // the helper still uses the statics: keep the lock
    }
  } else {
    WriteReportLocked(info, index, self, state);
  }
  g_writer.store(0, std::memory_order_release);
}



/**
 * True when a memory check of ours is about to catch this fault (platform::GuestReadable and GuardedCopy, bcx_probe,
 * the HOD_MEM_TRY helpers): no crash, so no report and none of the five used up (T-recomp-fork-bank-checks-crash-slots).
 * Such a check is an access in a small function called straight from a `__try` whose `__except` takes everything, so
 * only the faulting function and its caller are looked at: that caller's scope table (what the language handler walks
 * next) says whether the call stands in such a block. A wider `__try` further out still gets its fault reported. A
 * fault nothing catches after all reaches UnhandledFilter, which reports it.
 */
bool CaughtByACheck(const EXCEPTION_POINTERS* info) {
  const DWORD code = info->ExceptionRecord->ExceptionCode;
  if (code != EXCEPTION_ACCESS_VIOLATION && code != EXCEPTION_IN_PAGE_ERROR) return false;
  struct Scope {
    DWORD begin, end, filter, target;
  };
  CONTEXT ctx = *info->ContextRecord;
  for (int depth = 0; depth < 2 && ctx.Rip; ++depth) {
    DWORD64 image = 0;
    auto* entry = RtlLookupFunctionEntry(ctx.Rip, &image, nullptr);
    if (!entry) {  // a leaf: its return address is at [rsp]
      if (depth || !ctx.Rsp || !Readable(reinterpret_cast<const void*>(ctx.Rsp), 8)) return false;
      ctx.Rip = *reinterpret_cast<DWORD64*>(ctx.Rsp);
      ctx.Rsp += 8;
      continue;
    }
    // (a caller's address is the one after its call: the block that holds the call may end there)
    const DWORD at = static_cast<DWORD>(ctx.Rip - image) - (depth ? 1 : 0);
    void* data = nullptr;
    DWORD64 establisher = 0;
    const auto handler =
        RtlVirtualUnwind(UNW_FLAG_EHANDLER, image, ctx.Rip, entry, &ctx, &data, &establisher, nullptr);
    if (!handler || reinterpret_cast<void*>(handler) != reinterpret_cast<void*>(&__C_specific_handler) || !data) continue;
    const DWORD count = *static_cast<const DWORD*>(data);
    const auto* scope = reinterpret_cast<const Scope*>(static_cast<const DWORD*>(data) + 1);
    for (DWORD i = 0; i < count; ++i)  // (filter 1: EXCEPTION_EXECUTE_HANDLER itself; target 0: a __finally)
      if (at >= scope[i].begin && at < scope[i].end && scope[i].filter == 1 && scope[i].target) return true;
  }
  return false;
}

LONG CALLBACK VectoredHandler(EXCEPTION_POINTERS* info) {
  // Registered last: the SDK's handler (first) resolves guest memory accesses
  // and continues execution, so those never reach this one.
  if (IsFatal(info->ExceptionRecord->ExceptionCode) && !CaughtByACheck(info)) WriteReport(info);
  return EXCEPTION_CONTINUE_SEARCH;
}

LONG WINAPI UnhandledFilter(EXCEPTION_POINTERS* info) {
  WriteReport(info);
  return EXCEPTION_CONTINUE_SEARCH;
}

// ---- read at boot, printed by every report (T-recomp-fork-crash-context) ----

/** A whole file's bytes; false when it can't be opened. */
bool FileText(const wchar_t* path, std::string* out) {
  std::FILE* file = nullptr;
  if (_wfopen_s(&file, path, L"rb") != 0 || !file) return false;
  char part[4096];
  while (const size_t n = std::fread(part, 1, sizeof(part), file)) out->append(part, n);
  std::fclose(file);
  return true;
}

/** An environment list; "" when not set. */
std::string EnvList(const char* name) {
  std::string out(GetEnvironmentVariableA(name, nullptr, 0), 0);  // (with its NUL)
  if (!out.empty()) out.resize(GetEnvironmentVariableA(name, out.data(), static_cast<DWORD>(out.size())));
  return out;
}

/** HOD_BEHAVIOUR; "@mods.txt": the ids of <HOD_FEATURE_DATA>\behaviour\mods.txt, the list too long for a variable. */
std::string BehaviourList() {
  std::string list = EnvList("HOD_BEHAVIOUR"), ids;
  if (list != "@mods.txt") return list;
  std::wstring path(GetEnvironmentVariableW(L"HOD_FEATURE_DATA", nullptr, 0), 0);
  if (path.empty()) return list;
  path.resize(GetEnvironmentVariableW(L"HOD_FEATURE_DATA", path.data(), static_cast<DWORD>(path.size())));
  if (!FileText((path + L"\\behaviour\\mods.txt").c_str(), &ids)) return list + " (can't be read)";
  while (!ids.empty() && (ids.back() == '\n' || ids.back() == '\r')) ids.pop_back();
  std::string out;
  for (const char ch : ids) {
    if (ch != '\r') out += ch == '\n' ? ',' : ch;
  }
  return out;
}

/** This start's mod lists, copied into crash_context. exe_dir: the exe's folder. */
void SnapshotMods(const wchar_t* exe_dir) {
  wchar_t path[kPathChars];
  std::string mods;
  bool have = false;
  int64_t age = 0;
  if (_snwprintf_s(path, kPathChars, _TRUNCATE, L"%ls\\hodmods\\active_mods.txt", exe_dir) > 0) {  // (too long: -1)
    have = FileText(path, &mods);
    if (have) {
      // its age at the game's start (the Mod Loader writes it just before): an old one is another start's
      WIN32_FILE_ATTRIBUTE_DATA attr{};
      FILETIME created{}, exited{}, kernel{}, user{};
      if (GetFileAttributesExW(path, GetFileExInfoStandard, &attr) &&
          GetProcessTimes(GetCurrentProcess(), &created, &exited, &kernel, &user)) {
        ULARGE_INTEGER w{}, s{};
        w.LowPart = attr.ftLastWriteTime.dwLowDateTime;
        w.HighPart = attr.ftLastWriteTime.dwHighDateTime;
        s.LowPart = created.dwLowDateTime;
        s.HighPart = created.dwHighDateTime;
        if (s.QuadPart > w.QuadPart) age = static_cast<int64_t>((s.QuadPart - w.QuadPart) / 10000000ull);
      }
    }
  }
  crashctx::SetMods(have ? mods.data() : nullptr, mods.size(), BehaviourList().c_str(),
                    EnvList("HOD_FEATURES").c_str(), age);
}

/** Whether <exe>.map is this exe's: its "Timestamp is" line against the image's PE TimeDateStamp. */
void CheckMap() {
  wchar_t map_path[kPathChars];
  if (!GetModuleFileNameW(nullptr, map_path, kPathChars)) return;
  wchar_t* dot = wcsrchr(map_path, L'.');
  wchar_t* slash = wcsrchr(map_path, L'\\');
  if (!dot || (slash && dot < slash)) return;
  *dot = 0;
  if (wcslen(map_path) + 4 >= kPathChars) return;  // (wcscat_s would end the process)
  wcscat_s(map_path, L".map");
  const wchar_t* name = slash ? slash + 1 : map_path;
  char name8[kPathChars] = {};
  WideCharToMultiByte(CP_UTF8, 0, name, -1, name8, sizeof(name8), nullptr, nullptr);
  auto* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(GetModuleHandleW(nullptr));
  auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS*>(reinterpret_cast<const char*>(dos) + dos->e_lfanew);
  const uint32_t exe_stamp = nt->FileHeader.TimeDateStamp;
  std::FILE* map = nullptr;
  if (_wfopen_s(&map, map_path, L"rb") != 0 || !map) {
    std::snprintf(g_map_note, sizeof(g_map_note), "map: no %s beside the exe (frames are not named)", name8);
    return;
  }
  char line[256];
  bool found = false;
  uint32_t map_stamp = 0;
  for (int i = 0; i < 16 && std::fgets(line, sizeof(line), map); ++i) {
    if (crashmap::ParseTimestamp(line, &map_stamp)) {
      found = true;
      break;
    }
  }
  std::fclose(map);
  if (!found) {
    std::snprintf(g_map_note, sizeof(g_map_note), "map: %s has no Timestamp line (not checked against the exe)",
                  name8);
  } else if (map_stamp == exe_stamp) {
    std::snprintf(g_map_note, sizeof(g_map_note), "map: %s is this exe's (stamp %08X)", name8, exe_stamp);
  } else {
    std::snprintf(g_map_note, sizeof(g_map_note),
                  "map: %s DOES NOT MATCH this exe (map %08X, exe %08X): the frame names below may be wrong", name8,
                  map_stamp, exe_stamp);
  }
}

}  // namespace

void InstallCrashLog() {
  GetModuleFileNameW(nullptr, g_dir, kPathChars);
  if (wchar_t* slash = wcsrchr(g_dir, L'\\')) *slash = 0;
  SnapshotMods(g_dir);
  CheckMap();
  if (wcslen(g_dir) + 64 >= kPathChars) return;  // (no crash log: wcscat_s and the report's name would end the process)
  wcscat_s(g_dir, L"\\logs");
  CreateDirectoryW(g_dir, nullptr);
  SetUnhandledExceptionFilter(UnhandledFilter);
  AddVectoredExceptionHandler(0, VectoredHandler);
}

}  // namespace harmony

#elif !defined(__linux__) || defined(__ANDROID__)  // (Linux: crash_log_linux.cpp; Android writes its own reports)

namespace harmony {
void InstallCrashLog() {}
}  // namespace harmony

#endif
