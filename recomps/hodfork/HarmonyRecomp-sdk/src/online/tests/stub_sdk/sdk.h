// Stand-ins for the few SDK parts gamesock.cpp, chsync_game.cpp and modsync_game.cpp use, so test_gamesock.cpp,
// test_rejoin.cpp and (desync_game.cpp) test_stage.cpp run the real files without the SDK: 64 KiB of "guest memory", events that only remember their state, no
// guest threads, no guest functions.
#pragma once

#include <atomic>
#include <bit>
#include <chrono>
#include <cstdint>
#include <format>
#include <functional>
#include <memory>
#include <string>
#include <thread>

using u32 = uint32_t;
struct PPCContext;

namespace rex {
template <typename T>
struct Be {
  uint8_t b[sizeof(T)];
  Be& operator=(T v) {
    for (size_t i = 0; i < sizeof(T); ++i) b[i] = static_cast<uint8_t>(v >> (8 * (sizeof(T) - 1 - i)));
    return *this;
  }
  operator T() const {
    T v = 0;
    for (uint8_t x : b) v = static_cast<T>(v << 8 | x);
    return v;
  }
};
using be_u16 = Be<uint16_t>;
using be_u32 = Be<uint32_t>;
template <typename T>
struct BE {  // (a plain T inside: aligned as the SDK's, and packed as its structures ask)
  T raw;
  BE() = default;
  BE(T v) : raw(std::byteswap(v)) {}
  BE& operator=(T v) {
    raw = std::byteswap(v);
    return *this;
  }
  operator T() const { return std::byteswap(raw); }
};

alignas(16) inline uint8_t g_stub_bytes[0x10000];  // (one memory, whatever type it is read as)
alignas(16) inline uint8_t g_stub_high[0x10000];   // and the game's globals from 0x82910000 on
struct View {
  template <typename T>
  T TranslateVirtual(uint32_t address) {
    if (address >> 16 == 0x8291) return reinterpret_cast<T>(g_stub_high + (address & 0xFFFF));
    return reinterpret_cast<T>(g_stub_bytes + address);
  }
  uint8_t* GetVirtualMembase() { return g_stub_bytes; }  // (only handed on, never read through)
};
struct Memory {
  View view;
  View& GetView() { return view; }
};

namespace kernel {
struct EventObject {
  void Set() {}
  void Reset() {}
};
struct KernelThread {
  static KernelThread* GetCallingThread() { return nullptr; }
  void SetLastError(uint32_t) {}
  static void CheckStop() {}
  static void SleepFor(std::chrono::microseconds d) { std::this_thread::sleep_for(d); }
};
struct ObjectTable {
  template <typename T>
  std::shared_ptr<T> Get(uint32_t) {
    return nullptr;
  }
};
inline uint32_t (*g_stub_alloc)(uint32_t size) = nullptr;  // (a test's own guest heap)
struct Heap {
  uint32_t SystemHeapAlloc(uint32_t size) { return g_stub_alloc ? g_stub_alloc(size) : 0; }
  void SystemHeapFree(uint32_t) {}
};
constexpr uint32_t kMemoryAllocationCommit = 0x1000, kMemoryProtectRead = 1, kMemoryProtectWrite = 2;
struct BaseHeap {
  bool QueryProtect(uint32_t, uint32_t* protect, uint32_t* state) {
    *protect = kMemoryProtectRead | kMemoryProtectWrite, *state = kMemoryAllocationCommit;
    return true;
  }
};
// One object of a test's, for what goes through the page check (desync_game.cpp reads and writes every field so); null: none.
constexpr uint32_t kStubObject = 0x40000, kStubObjectSize = 0x10000;
inline uint8_t* g_stub_object = nullptr;
struct GuestAddressSpace : Heap {  // (no other page of it is mapped)
  BaseHeap heap;
  BaseHeap* LookupHeap(uint32_t a) { return g_stub_object && a - kStubObject < kStubObjectSize ? &heap : nullptr; }
  template <typename T>
  T TranslateVirtual(uint32_t a) { return LookupHeap(a) ? reinterpret_cast<T>(g_stub_object + (a - kStubObject)) : nullptr; }
};
struct Runtime {
  ObjectTable table;
  GuestAddressSpace heap;
  ObjectTable& GetObjectTable() { return table; }
  Heap& GetGuestHeap() { return heap; }
  void (**FindFunction(uint32_t))(struct ::PPCContext&, uint8_t*) { return nullptr; }
};
// The overlapped of an XAM request: result +0, length +4, context +8, event +12, completion routine +16, extended error +24
inline uint32_t OverlappedWord(void* p, int at) { return static_cast<uint32_t>(reinterpret_cast<be_u32*>(p)[at / 4]); }
inline void SetOverlappedWord(void* p, int at, uint32_t v) { reinterpret_cast<be_u32*>(p)[at / 4] = v; }
inline void XOverlappedSetResult(void* p, uint32_t v) { SetOverlappedWord(p, 0, v); }
inline void XOverlappedSetLength(void* p, uint32_t v) { SetOverlappedWord(p, 4, v); }
inline void XOverlappedSetExtendedError(void* p, uint32_t v) { SetOverlappedWord(p, 24, v); }
inline uint32_t XOverlappedGetEvent(void* p) { return OverlappedWord(p, 12); }
inline uint32_t XOverlappedGetCompletionRoutine(void* p) { return OverlappedWord(p, 16); }
struct CompletionOptions {
  uint32_t result = 0, extended_error = 0, length = 0;
};
struct IOverlappedDispatcher {
  void Publish(const std::function<void()>& write) { write(); }
  void Complete(uint32_t overlapped, const CompletionOptions& o) {
    XOverlappedSetResult(View().TranslateVirtual<uint8_t*>(overlapped), o.result);
  }
  void CompleteDeferred(uint32_t, const std::function<CompletionOptions()>&) {}
};
constexpr uint32_t X_ERROR_SUCCESS = 0, X_ERROR_FUNCTION_FAILED = 0x65B, X_ERROR_INSUFFICIENT_BUFFER = 0x7A,
                   X_ERROR_IO_PENDING = 0x3E5, X_E_SUCCESS = 0, X_E_INVALIDARG = 0x80070057, X_E_NO_SUCH_USER = 0x80070525;
}  // namespace kernel
}  // namespace rex

namespace rex::memory {
template <typename T>
T load_and_swap(const void* p) {
  return static_cast<T>(*static_cast<const Be<T>*>(p));
}
template <typename T>
void store_and_swap(void* p, T v) {
  *static_cast<Be<T>*>(p) = v;
}
}  // namespace rex::memory

inline rex::kernel::IOverlappedDispatcher g_stub_overlapped;
#define REX_INTERFACE(T) (&g_stub_overlapped)
inline rex::Memory g_stub_memory;
inline rex::kernel::Runtime g_stub_runtime;
#define REX_GUEST_MEMORY() (&g_stub_memory)
#define REX_RUNTIME() (&g_stub_runtime)
inline void (*g_stub_log)(const std::string& line) = nullptr;  // (a test that reads the log's lines sets it)
inline void StubLog(const std::string& line) {
  if (g_stub_log) g_stub_log(line);
}
#define REXLOG_INFO(...) StubLog(std::format(__VA_ARGS__))
#define REXLOG_WARN(...) StubLog(std::format(__VA_ARGS__))
#define REXLOG_ERROR(...) StubLog(std::format(__VA_ARGS__))

// The import hooks are not called through guest code here: the test calls the functions behind them.
struct PPCContext {};
struct PPCRegister {
  uint32_t u32 = 0;
  uint64_t u64 = 0;
};
using PPCFunc = void(PPCContext&, uint8_t*);
namespace rex::ppc {
template <typename R, typename... A>
R HostToGuestCall(PPCFunc*, A...) {}
template <auto Function>
void GuestToHostThunk(PPCContext&, uint8_t*) {}
}  // namespace rex::ppc
namespace rex::xam {
inline PPCFunc* FindOriginalXAMBody(const char*) { return nullptr; }
}  // namespace rex::xam
#define REX_HOOK_RAW(symbol) void symbol(PPCContext& ctx, uint8_t* base)
