/* hod_wamr_platform_posix.c: the WAMR platform layer for OpenHoD builds on Linux and Android (PLATFORMS_PLAN.md G3).
 *
 * hod_wamr_platform.c's twin: a build compiles one of the two, with WAMR's linux or android platform_internal.h. It
 * replaces WAMR's core/shared/platform/common/posix files, so the WAMR source stays unpatched. What differs from those:
 *   - os_icache_flush flushes. WAMR's is empty outside Apple, but the loader writes code and then runs it, and an arm64
 *     CPU may still hold the old instructions;
 *   - no sockets, files, threads, conditions or signals (AOT only, no WASI or thread manager, software bounds checks);
 *   - os_printf goes nowhere: errors reach the engine through WAMR's error buffers and exceptions.
 * The stack boundary is cached per thread, unlike on Windows: asking costs a read of /proc/self/maps on the main
 * thread, and the proxy's no-thread-local rule is about a DLL loaded by the game, which no build off Windows has.
 * macOS is not covered (its executable pages need MAP_JIT and a write switch).
 */
#ifndef _GNU_SOURCE
#define _GNU_SOURCE   /* pthread_getattr_np, MAP_32BIT */
#endif
#include "platform_api_vmcore.h"
#include "platform_api_extension.h"

#if !defined(__linux__)
#error "hod_wamr_platform_posix.c covers Linux and Android only"
#endif

int bh_platform_init(void) { return 0; }
void bh_platform_destroy(void) {}

void* os_malloc(unsigned size) { return malloc(size); }
void* os_realloc(void* ptr, unsigned size) { return realloc(ptr, size); }
void os_free(void* ptr) { free(ptr); }

int os_printf(const char* format, ...) { (void)format; return 0; }
int os_vprintf(const char* format, va_list ap) { (void)format; (void)ap; return 0; }
int os_dumps_proc_mem_info(char* out, unsigned int size) { (void)out; (void)size; return -1; }

uint64 os_time_get_boot_us(void) {
  struct timespec ts;
  if (clock_gettime(CLOCK_MONOTONIC, &ts)) return 0;
  return (uint64)ts.tv_sec * 1000000u + (uint64)ts.tv_nsec / 1000u;
}
uint64 os_time_thread_cputime_us(void) { return os_time_get_boot_us(); }

korp_tid os_self_thread(void) { return pthread_self(); }

/* The engine sets its own, tighter boundary per entry (wasm_runtime_set_native_stack_boundary): only WAMR's default. */
uint8* os_thread_get_stack_boundary(void) {
  static __thread uint8* boundary;
  if (!boundary) {
    pthread_attr_t attr;
    void* lo = NULL;
    size_t size = 0, guard = 0;
    if (pthread_getattr_np(pthread_self(), &attr)) return NULL;
    if (!pthread_attr_getstack(&attr, &lo, &size) && lo) {
      pthread_attr_getguardsize(&attr, &guard);
      boundary = (uint8*)lo + guard;
    }
    pthread_attr_destroy(&attr);
  }
  return boundary;
}
void os_thread_jit_write_protect_np(bool enabled) { (void)enabled; }

int os_mutex_init(korp_mutex* mutex) { return pthread_mutex_init(mutex, NULL) ? BHT_ERROR : BHT_OK; }
int os_recursive_mutex_init(korp_mutex* mutex) {
  pthread_mutexattr_t attr;
  int r;
  if (pthread_mutexattr_init(&attr)) return BHT_ERROR;
  r = pthread_mutexattr_settype(&attr, PTHREAD_MUTEX_RECURSIVE) || pthread_mutex_init(mutex, &attr);
  pthread_mutexattr_destroy(&attr);
  return r ? BHT_ERROR : BHT_OK;
}
int os_mutex_destroy(korp_mutex* mutex) { return pthread_mutex_destroy(mutex) ? BHT_ERROR : BHT_OK; }
int os_mutex_lock(korp_mutex* mutex) { return pthread_mutex_lock(mutex) ? BHT_ERROR : BHT_OK; }
int os_mutex_unlock(korp_mutex* mutex) { return pthread_mutex_unlock(mutex) ? BHT_ERROR : BHT_OK; }

static size_t page_round(size_t size) {
  size_t page = (size_t)getpagesize();
  return (size + page - 1) & ~(page - 1);
}

static int prot_of(int prot) {
  return ((prot & MMAP_PROT_READ) ? PROT_READ : 0) | ((prot & MMAP_PROT_WRITE) ? PROT_WRITE : 0) |
         ((prot & MMAP_PROT_EXEC) ? PROT_EXEC : 0);
}

void* os_mmap(void* hint, size_t size, int prot, int flags, os_file_handle file) {
  int f = MAP_PRIVATE | MAP_ANONYMOUS;
  size_t req = page_round(size);
  void* p;
  (void)file;
  if (req < size || !req) return NULL;
  if (flags & MMAP_MAP_32BIT) {
#ifdef MAP_32BIT
    f |= MAP_32BIT;   /* (x86-64: the low 2 GB, so the module's data is in reach of its code) */
#else
    return NULL;      /* (the loader asks on x86-64 only; NULL makes it map anywhere) */
#endif
  }
  if (flags & MMAP_MAP_FIXED) f |= MAP_FIXED;
  p = mmap(hint, req, prot_of(prot), f, -1, 0);
  return p == MAP_FAILED ? NULL : p;
}

void os_munmap(void* addr, size_t size) {
  if (addr) munmap(addr, page_round(size));
}

int os_mprotect(void* addr, size_t size, int prot) {
  return addr ? mprotect(addr, page_round(size), prot_of(prot)) : 0;
}

void os_dcache_flush(void) {}
void os_icache_flush(void* start, size_t len) {
  if (start && len) __builtin___clear_cache((char*)start, (char*)start + len);
}

/* What the kept runtime files reference without using it in this configuration: see hod_wamr_platform.c */
uint64 bh_get_tick_ms(void) { return os_time_get_boot_us() / 1000; }
int os_thread_env_init(void) { return 0; }
void os_thread_env_destroy(void) {}
bool os_thread_env_inited(void) { return true; }
void wasm_trap_delete(void* trap) { (void)trap; }
