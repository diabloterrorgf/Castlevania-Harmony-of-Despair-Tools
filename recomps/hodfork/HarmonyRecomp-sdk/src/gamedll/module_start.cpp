// OpenHoD: what a DLL made on a player's PC has in place of the C++ runtime's start-up code, which may not be passed on (HoD Tools'
// docs/research/WINDOWS_BUILD_ON_PC_PLAN.md). Built by HoD Tools' pc_kit.py with its small headers, for the modules' DLLs; ours have the
// real one. Two things are needed: values that are worked out when the DLL is loaded, and "static" values inside functions, which the
// compiler guards with the four names below (one thread works the value out, the others wait).
#ifdef _WIN32
#include <openhod_std.h>

extern "C" {
struct Lock { void* p; };
struct Wake { void* p; };
__declspec(dllimport) void __stdcall AcquireSRWLockExclusive(Lock*);
__declspec(dllimport) void __stdcall ReleaseSRWLockExclusive(Lock*);
__declspec(dllimport) int __stdcall SleepConditionVariableSRW(Wake*, Lock*, unsigned long, unsigned long);
__declspec(dllimport) void __stdcall WakeAllConditionVariable(Wake*);

// ---- values of each thread: the loader makes them from this table for every thread
extern unsigned long _tls_index;
unsigned long _tls_index = 0;
#pragma section(".tls", long, read, write)
#pragma section(".tls$ZZZ", long, read, write)
__declspec(allocate(".tls")) char openhod_tls_first = 0;
__declspec(allocate(".tls$ZZZ")) char openhod_tls_last = 0;
struct TlsTable { const char *first, *last; unsigned long* index; void* calls; unsigned long zeros, flags; };
extern const TlsTable _tls_used;
const TlsTable _tls_used = {&openhod_tls_first, &openhod_tls_last, &_tls_index, nullptr, 0, 0};

// ---- static values inside functions. A guard is 0 before, -1 while one thread works, then the count at which the value was ready. A
// thread whose own count is not older doesn't ask again.
int _Init_global_epoch = INT_MIN;
__declspec(thread) int _Init_thread_epoch = INT_MIN;
static Lock g_lock;
static Wake g_wake;

void __cdecl _Init_thread_header(int* guard) {
  AcquireSRWLockExclusive(&g_lock);
  while (*guard == -1) SleepConditionVariableSRW(&g_wake, &g_lock, 0xFFFFFFFFul, 0);
  if (*guard == 0) *guard = -1;  // (this thread works it out)
  else _Init_thread_epoch = _Init_global_epoch;
  ReleaseSRWLockExclusive(&g_lock);
}

void __cdecl _Init_thread_footer(int* guard) {
  AcquireSRWLockExclusive(&g_lock);
  *guard = ++_Init_global_epoch;
  _Init_thread_epoch = _Init_global_epoch;
  ReleaseSRWLockExclusive(&g_lock);
  WakeAllConditionVariable(&g_wake);
}

void __cdecl _Init_thread_abort(int* guard) {
  AcquireSRWLockExclusive(&g_lock);
  *guard = 0;
  ReleaseSRWLockExclusive(&g_lock);
  WakeAllConditionVariable(&g_wake);
}

int _fltused = 0x9875;  // (the compiler asks for it wherever there are decimals)

// ---- values worked out at the load: the compiler lists their functions between these two
typedef void(__cdecl* Start)();
#pragma section(".CRT$XCA", long, read)
#pragma section(".CRT$XCZ", long, read)
__declspec(allocate(".CRT$XCA")) const Start openhod_start_first = nullptr;
__declspec(allocate(".CRT$XCZ")) const Start openhod_start_last = nullptr;

// ---- what has to be done when the DLL is taken out again: the lists our own add-ons keep
static Start g_at_end[32];
static int g_at_end_count = 0;
int __cdecl atexit(Start one) {
  if (g_at_end_count == 32) return 1;
  g_at_end[g_at_end_count++] = one;
  return 0;
}

int __stdcall OpenHodModuleStart(void*, unsigned long reason, void* ending) {
  if (reason == 1) {  // (loaded)
    for (const Start* one = &openhod_start_first + 1; one < &openhod_start_last; ++one) {
      if (*one) (*one)();
    }
  } else if (reason == 0 && !ending) {  // (taken out; when the whole program ends, Windows takes everything)
    while (g_at_end_count) g_at_end[--g_at_end_count]();
  }
  return 1;
}
}

// ---- memory for those lists
namespace std { [[noreturn]] void __cdecl _Xbad_alloc(); }
void* __cdecl operator new(size_t size) {
  if (void* p = malloc(size ? size : 1)) return p;
  std::_Xbad_alloc();
}
void __cdecl operator delete(void* p, size_t) noexcept { free(p); }
void __cdecl operator delete(void* p) noexcept { free(p); }
#pragma comment(linker, "/include:_tls_used")
#endif  // _WIN32
