/* hod_wamr_platform.c: the WAMR platform layer for the proxy's dev AOT tier (WASM_LOADTIME_COMPILE.md C2).
 *
 * It replaces WAMR's core/shared/platform/windows/*.c (built by build_wamr.cmd instead of them), so the WAMR source
 * itself stays unpatched:
 *   - no thread-locals (memory proxy-no-thread-local: TLS in the proxy crashed the game at boot) and no TlsAlloc:
 *     W2, os_thread_get_stack_boundary reads the calling thread's own limits (GetCurrentThreadStackLimits) on every
 *     call, so one exec_env can run on whichever worker holds the mod's lock;
 *   - W3, os_mmap with MMAP_MAP_32BIT reserves in the low 2 GB: wamrc's default code model emits 32-bit absolute
 *     relocations (IMAGE_REL_AMD64_ADDR32), and the game is a large-address-aware ASLR process. It walks the free
 *     regions from 0x10000000 up (VirtualQuery) and maps the first one that fits wholly below 2 GB at a 64 KB
 *     boundary; NULL when none does, and the AOT loader's own fallback then maps anywhere, the relocation fails and
 *     the module runs on wasm3;
 *   - no sockets, files, threads, conditions or signals (AOT only, no WASI or thread manager);
 *   - mutexes are SRW locks held in the korp_mutex pointer itself (OS_THREAD_MUTEX_INITIALIZER NULL = SRWLOCK_INIT);
 *   - os_printf goes nowhere (WAMR's warnings would otherwise reach the game's stdout); errors reach the engine
 *     through WAMR's error buffers and exceptions.
 * The imports it adds are kernel32 only: VirtualAlloc/Free/Protect/Query, SRW locks, GetCurrentThreadStackLimits,
 * GetSystemInfo, QueryPerformanceCounter/Frequency, GetCurrentThreadId, FlushInstructionCache, GetCurrentProcess.
 */
#include "platform_api_vmcore.h"
#include "platform_api_extension.h"

int bh_platform_init(void) { return 0; }
void bh_platform_destroy(void) {}

void* os_malloc(unsigned size) { return malloc(size); }
void* os_realloc(void* ptr, unsigned size) { return realloc(ptr, size); }
void os_free(void* ptr) { free(ptr); }

int os_printf(const char* format, ...) { (void)format; return 0; }
int os_vprintf(const char* format, va_list ap) { (void)format; (void)ap; return 0; }
int os_dumps_proc_mem_info(char* out, unsigned int size) { (void)out; (void)size; return -1; }

uint64 os_time_get_boot_us(void) {
  LARGE_INTEGER f, c;
  if (!QueryPerformanceFrequency(&f) || !QueryPerformanceCounter(&c) || !f.QuadPart) return 0;
  return (uint64)((double)c.QuadPart * 1000000.0 / (double)f.QuadPart);
}
uint64 os_time_thread_cputime_us(void) { return os_time_get_boot_us(); }

korp_tid os_self_thread(void) { return (korp_tid)(uintptr_t)GetCurrentThreadId(); }

/* W2: the calling thread's own stack each call (no cache). The engine sets its own, tighter boundary per entry
   (wasm_runtime_set_native_stack_boundary), so this is only WAMR's default. */
uint8* os_thread_get_stack_boundary(void) {
  ULONG_PTR lo = 0, hi = 0;
  GetCurrentThreadStackLimits(&lo, &hi);
  return lo ? (uint8*)(lo + 5 * 4096) : NULL;
}
void os_thread_jit_write_protect_np(bool enabled) { (void)enabled; }

int os_mutex_init(korp_mutex* mutex) { *mutex = NULL; return BHT_OK; }
int os_recursive_mutex_init(korp_mutex* mutex) { *mutex = NULL; return BHT_OK; }
int os_mutex_destroy(korp_mutex* mutex) { (void)mutex; return BHT_OK; }
int os_mutex_lock(korp_mutex* mutex) { AcquireSRWLockExclusive((PSRWLOCK)mutex); return BHT_OK; }
int os_mutex_unlock(korp_mutex* mutex) { ReleaseSRWLockExclusive((PSRWLOCK)mutex); return BHT_OK; }

unsigned os_getpagesize(void) {
  SYSTEM_INFO si;
  GetSystemInfo(&si);
  return (unsigned)si.dwPageSize;
}

static DWORD access_to_win32_flags(int prot) {
  if (prot & MMAP_PROT_EXEC) return (prot & MMAP_PROT_WRITE) ? PAGE_EXECUTE_READWRITE : PAGE_EXECUTE_READ;
  if (prot & MMAP_PROT_WRITE) return PAGE_READWRITE;
  if (prot & MMAP_PROT_READ) return PAGE_READONLY;
  return PAGE_NOACCESS;
}

/* W3: the first free region from 0x10000000 that holds [addr, addr + size) wholly below 2 GB, 64 KB aligned */
static void* low_2gb_map(size_t size, DWORD type, DWORD protect) {
  const uintptr_t kLow = 0x10000000u, kTop = 0x80000000u, kGran = 0x10000u;
  uintptr_t a = kLow;
  while (a < kTop && size <= kTop - a) {
    MEMORY_BASIC_INFORMATION mi;
    if (!VirtualQuery((LPCVOID)a, &mi, sizeof mi)) return NULL;
    uintptr_t base = (uintptr_t)mi.BaseAddress, end = base + mi.RegionSize;
    if (end <= a) return NULL;   /* (never moves backwards) */
    if (mi.State == MEM_FREE && end - a >= size) {
      void* p = VirtualAlloc((LPVOID)a, size, type, protect);
      if (p) return p;
    }
    a = (end + kGran - 1) & ~(kGran - 1);
  }
  return NULL;
}

void* os_mmap(void* hint, size_t size, int prot, int flags, os_file_handle file) {
  (void)file;
  size_t page = os_getpagesize();
  size_t req = (size + page - 1) & ~(page - 1);
  if (req < size || !req) return NULL;
  DWORD protect = access_to_win32_flags(prot);
  DWORD type = MEM_RESERVE | (protect != PAGE_NOACCESS ? MEM_COMMIT : 0);
  if (flags & MMAP_MAP_32BIT) return hint ? NULL : low_2gb_map(req, type, protect);
  return VirtualAlloc(hint, req, type, protect);
}

void os_munmap(void* addr, size_t size) {
  (void)size;
  if (addr) VirtualFree(addr, 0, MEM_RELEASE);
}

void* os_mem_commit(void* addr, size_t size, int flags) {
  size_t page = os_getpagesize();
  size_t req = (size + page - 1) & ~(page - 1);
  return addr ? VirtualAlloc(addr, req, MEM_COMMIT, access_to_win32_flags(flags)) : NULL;
}

void os_mem_decommit(void* addr, size_t size) {
  size_t page = os_getpagesize();
  size_t req = (size + page - 1) & ~(page - 1);
  if (addr) VirtualFree(addr, req, MEM_DECOMMIT);
}

int os_mprotect(void* addr, size_t size, int prot) {
  size_t page = os_getpagesize();
  size_t req = (size + page - 1) & ~(page - 1);
  DWORD old;
  if (!addr) return 0;
  return VirtualProtect(addr, req, access_to_win32_flags(prot), &old) ? 0 : -1;
}

void os_dcache_flush(void) {}
void os_icache_flush(void* start, size_t len) { FlushInstructionCache(GetCurrentProcess(), start, len); }


/* What the kept runtime files reference without using it in this configuration (no thread manager, no WASI, no
   C API): the thread env (only HW bound checks set one up), the log's tick, and wasm_c_api.c's trap delete (the
   C API isn't built, so no trap object is ever made). */
uint64 bh_get_tick_ms(void) { return os_time_get_boot_us() / 1000; }
int os_thread_env_init(void) { return 0; }
void os_thread_env_destroy(void) {}
bool os_thread_env_inited(void) { return true; }
void wasm_trap_delete(void* trap) { (void)trap; }
