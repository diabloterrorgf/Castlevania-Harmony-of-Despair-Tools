// Equivalence-test harness for source ports (FORK_HEAP_AND_CHAPTERS_DESIGN.md §5): a fake guest memory and the
// generated code's macros, so a copy of a generated function (gen/<name>.inc, from gen_extract.py) and its port run on
// the same bytes in a test, without the game or the runtime.
//
// The macros are the ones the codegen writes into harmonyrecomp_pch.h (0x1000 more from 0xE0000000 up with
// REX_PHYSICAL_OFFSET_IN_CODE=1, as on Android; the tests build with 0): big-endian loads and stores. GEN_FUNC(sub_X) defines gen_sub_X with the generated
// signature. A test includes this, then the .inc files, then defines every other sub_Y the copies call.
#pragma once

#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>

#include <rex/ppc/context.h>
#include <rex/ppc/fpu.h>
#include <rex/ppc/recompiled_code.h>
#include <rex/ppc/stack.h>
#include <rex/ppc/vmx.h>  // the vector code's helpers (kVectorMaskL, simde): as harmonyrecomp_pch.h includes them
#include <rex/types.h>

#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>

#ifndef REX_QUERY_TIMEBASE
#define REX_QUERY_TIMEBASE() 0  // (the console's clock stands still in a test)
#endif

using rex::u8;
using rex::u16;
using rex::u32;
using rex::u64;
using rex::i32;
using rex::i64;

// How far from its own base the module of the copies lies (the generated code of a movable module: scripts/build.py MOVABLE).
inline u32 rex_moved_by = 0;

#ifndef REX_FUNC_PROLOGUE
#define REX_FUNC_PROLOGUE() ((void)0)
#endif
#if REX_PHYSICAL_OFFSET_IN_CODE
#define REX_PHYS_HOST_OFFSET(addr) ((static_cast<u32>(addr) >= 0xE0000000u) ? 0x1000u : 0u)
#else
#define REX_PHYS_HOST_OFFSET(addr) 0u
#endif
#define REX_RAW_ADDR(x) (base + static_cast<u32>(x) + REX_PHYS_HOST_OFFSET(x))
#define REX_LOAD_U8(x) (*reinterpret_cast<volatile u8*>(base + static_cast<u32>(x) + REX_PHYS_HOST_OFFSET(x)))
#define REX_LOAD_U16(x) __builtin_bswap16(*reinterpret_cast<volatile u16*>(base + static_cast<u32>(x) + REX_PHYS_HOST_OFFSET(x)))
#define REX_LOAD_U32(x) __builtin_bswap32(*reinterpret_cast<volatile u32*>(base + static_cast<u32>(x) + REX_PHYS_HOST_OFFSET(x)))
#define REX_LOAD_U64(x) __builtin_bswap64(*reinterpret_cast<volatile u64*>(base + static_cast<u32>(x) + REX_PHYS_HOST_OFFSET(x)))
#define REX_STORE_U8(x, y) (*reinterpret_cast<volatile u8*>(base + static_cast<u32>(x) + REX_PHYS_HOST_OFFSET(x)) = (y))
#define REX_STORE_U16(x, y) \
  (*reinterpret_cast<volatile u16*>(base + static_cast<u32>(x) + REX_PHYS_HOST_OFFSET(x)) = __builtin_bswap16(y))
#define REX_STORE_U32(x, y) \
  (*reinterpret_cast<volatile u32*>(base + static_cast<u32>(x) + REX_PHYS_HOST_OFFSET(x)) = __builtin_bswap32(y))
#define REX_STORE_U64(x, y) \
  (*reinterpret_cast<volatile u64*>(base + static_cast<u32>(x) + REX_PHYS_HOST_OFFSET(x)) = __builtin_bswap64(y))
#define REX_STACK_ADDR(x) (base + static_cast<u32>(x))
#define REX_STACK_LOAD_U8(x) (*reinterpret_cast<volatile u8*>(REX_STACK_ADDR(x)))
#define REX_STACK_LOAD_U16(x) __builtin_bswap16(*reinterpret_cast<volatile u16*>(REX_STACK_ADDR(x)))
#define REX_STACK_LOAD_U32(x) __builtin_bswap32(*reinterpret_cast<volatile u32*>(REX_STACK_ADDR(x)))
#define REX_STACK_LOAD_U64(x) __builtin_bswap64(*reinterpret_cast<volatile u64*>(REX_STACK_ADDR(x)))
#define REX_STACK_STORE_U8(x, y) (*reinterpret_cast<volatile u8*>(REX_STACK_ADDR(x)) = (y))
#define REX_STACK_STORE_U16(x, y) (*reinterpret_cast<volatile u16*>(REX_STACK_ADDR(x)) = __builtin_bswap16(y))
#define REX_STACK_STORE_U32(x, y) (*reinterpret_cast<volatile u32*>(REX_STACK_ADDR(x)) = __builtin_bswap32(y))
#define REX_STACK_STORE_U64(x, y) (*reinterpret_cast<volatile u64*>(REX_STACK_ADDR(x)) = __builtin_bswap64(y))

#define GEN_FUNC(name) extern "C" REX_FUNC(gen_##name)

// mfmsr / mtmsrd around lwarx / stwcx. (the codegen's: the interrupt-enable bit of ctx.msr, no lock behind them)
#define REX_CHECK_GLOBAL_LOCK() (static_cast<u64>(ctx.msr))
#define REX_ENTER_GLOBAL_LOCK() (ctx.msr &= ~static_cast<u32>(0x8000))
#define REX_LEAVE_GLOBAL_LOCK() ((void)0)

// A trap instruction (tw/twi) that fires: the test stops there (the game would raise the trap's exception).
#define ppc_trap(ctx, base, trap_type) gen_harness::Trap(trap_type)
namespace gen_harness {
[[noreturn]] inline void Trap(int type) {
  std::printf("FAIL: a copy of the game's code hit a trap (type %d)\n", type);
  std::fflush(stdout);
  std::abort();
}
}  // namespace gen_harness

// An indirect call (bctrl / bctr through a vtable): the test sets gen_harness::g_resolve to map a guest function
// address to its copy, port or fake; an address it doesn't know stops the test.
namespace gen_harness {
inline PPCFunc* (*g_resolve)(u32) = nullptr;
inline PPCFunc* Resolve(u32 guest) {
  PPCFunc* f = g_resolve ? g_resolve(guest) : nullptr;
  if (!f) {
    std::printf("FAIL: an indirect call to %08X, which the test does not know\n", guest);
    std::fflush(stdout);
    std::abort();
  }
  return f;
}
}  // namespace gen_harness
#define REX_CALL_INDIRECT_FUNC(x)                         \
  do {                                                    \
    gen_harness::Resolve(static_cast<u32>(x))(ctx, base); \
  } while (0)
#define REX_TAIL_INDIRECT_FUNC(x)                         \
  do {                                                    \
    gen_harness::Resolve(static_cast<u32>(x))(ctx, base); \
    return;                                               \
  } while (0)

namespace gen_harness {

// A 4 GiB guest address space reserved on the host; pages are committed by Map (zero-filled) and every access
// outside them faults, so a port or a copy that strays shows up as a crash, not as a silent difference.
class GuestMem {
 public:
  GuestMem() {
    base_ = static_cast<u8*>(VirtualAlloc(nullptr, 0x100001000ull, MEM_RESERVE, PAGE_NOACCESS));
    assert(base_);
  }
  ~GuestMem() {
    if (base_) VirtualFree(base_, 0, MEM_RELEASE);
  }
  GuestMem(const GuestMem&) = delete;
  GuestMem& operator=(const GuestMem&) = delete;
  u8* base() const { return base_; }
  // the host address the generated code uses for a guest address
  u8* At(u32 a) const { return base_ + a + REX_PHYS_HOST_OFFSET(a); }
  void Map(u32 addr, u32 size) {
    const u32 a = addr & ~0xFFFu;
    const u64 end = (static_cast<u64>(addr) + size + 0xFFF) & ~0xFFFull;
    void* p = VirtualAlloc(At(a), static_cast<size_t>(end - a), MEM_COMMIT, PAGE_READWRITE);
    assert(p);
    ranges_.push_back({a, static_cast<u32>(end - a)});
  }
  u32 R32(u32 a) const { return __builtin_bswap32(*reinterpret_cast<const u32*>(At(a))); }
  u8 R8(u32 a) const { return *At(a); }
  void W32(u32 a, u32 v) { *reinterpret_cast<u32*>(At(a)) = __builtin_bswap32(v); }
  void W8(u32 a, u8 v) { *At(a) = v; }
  // Copies every mapped range of `from` (same layout) into this memory.
  void CopyFrom(const GuestMem& from) {
    for (const auto& r : from.ranges_) {
      bool have = false;
      for (const auto& m : ranges_) have |= (m.addr == r.addr && m.size == r.size);
      if (!have) Map(r.addr, r.size);
      std::memcpy(At(r.addr), from.At(r.addr), r.size);
    }
  }
  // The first address in [addr, addr+size) where the two memories differ, or 0 when equal.
  static u32 FirstDiff(const GuestMem& a, const GuestMem& b, u32 addr, u32 size) {
    const int c = std::memcmp(a.At(addr), b.At(addr), size);
    if (c == 0) return 0;
    for (u32 i = 0; i < size; ++i)
      if (a.R8(addr + i) != b.R8(addr + i)) return addr + i;
    return 0;
  }

 private:
  struct Range {
    u32 addr, size;
  };
  u8* base_ = nullptr;
  std::vector<Range> ranges_;
};

// A context for a call: zeroed, r1 at `stack` (16-byte aligned, the frame's back chain 0), r13 0.
inline PPCContext NewContext(u32 stack) {
  PPCContext c{};
  c.r1.u64 = stack & ~15u;
  return c;
}

}  // namespace gen_harness

// Test bookkeeping shared by the port tests.
inline int g_fail = 0;
#define EXPECT(cond, ...)                              \
  do {                                                 \
    if (!(cond)) {                                     \
      ++g_fail;                                        \
      std::printf("FAIL %s:%d: ", __FILE__, __LINE__); \
      std::printf(__VA_ARGS__);                        \
      std::printf("\n");                               \
    }                                                  \
  } while (0)
