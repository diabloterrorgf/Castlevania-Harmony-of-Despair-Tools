// The differential fuzzer for copy-ports (port_fuzz.py): a port and the game's generated original run on two equal fake
// guest memories; every byte, every register, every call with its arguments must agree. This header is included by the
// generated files (ports, originals, fakes) after gen_harness.h's macros and replaces a few of them.
#pragma once

#include "../gen_harness.h"

#include <csetjmp>


namespace pf {
// A run ends early (out of steps, a trap) through longjmp: only the ported and copied bodies jump, no host lock is held.
enum Outcome { kDone = 0, kSteps = 1, kTrap = 2, kCalls = 3 };
extern std::jmp_buf g_out;
extern int g_steps;
extern bool g_original;     // the original runs (coverage is counted on it)
extern unsigned char g_cov[1 << 16];  // labels of the function under test reached
extern unsigned g_cov_size;
extern bool g_ext;  // the port met what only a mod or a package brings in this run (port_notes.h)
inline void Step() {
  if (--g_steps < 0) std::longjmp(g_out, kSteps);
}
// The memory's state as one number, kept by every store of the copied and ported bodies outside the stack: what a callee
// would find in memory at its call. (A port's host helpers store past it: port_fuzz.cpp Compare allows for that.)
extern u64 g_state;
inline u64 ByteHash(u32 at, u8 v) {
  u64 z = (u64(at) << 8 | v) * 0x9E3779B97F4A7C15ull;
  return (z ^ (z >> 29)) * 0xBF58476D1CE4E5B9ull;
}
template <int N>
inline void Stored(u8* base, u32 at, u64 v) {
  if (at - 0x7F000000u < 0x10000u) return;
  for (int i = 0; i < N; ++i) {
    const u32 a = at + u32(i);
    g_state += ByteHash(a, u8(v >> (8 * (N - 1 - i)))) - ByteHash(a, *reinterpret_cast<volatile u8*>(base + a + REX_PHYS_HOST_OFFSET(a)));
  }
}
void Fake(u32 target, PPCContext& ctx, u8* base);
struct Case {
  const char* name;
  PPCFunc* original;
  PPCFunc* port;
  unsigned labels;
  const i32* dict;  // the constants the original compares with
  unsigned dict_size;
};
struct Args {  // what a callee reads of its arguments: bit n rn, bit 16 + n fn; by address
  u32 target, mask;
};
extern const Args kArgs[];
extern const unsigned kArgsCount;
extern const Case kCases[];
extern const unsigned kCaseCount;
}  // namespace pf

#undef ppc_trap
#define ppc_trap(ctx, base, trap_type) std::longjmp(::pf::g_out, ::pf::kTrap)
#undef REX_CALL_INDIRECT_FUNC
#define REX_CALL_INDIRECT_FUNC(x) ::pf::Fake(static_cast<u32>(x), ctx, base)
#undef REX_TAIL_INDIRECT_FUNC
#define REX_TAIL_INDIRECT_FUNC(x)                 \
  do {                                            \
    ::pf::Fake(static_cast<u32>(x), ctx, base);   \
    return;                                       \
  } while (0)
#define PF_STEP() ::pf::Step()
#define PF_COV(n) (::pf::g_original ? (void)(::pf::g_cov[n] = 1) : (void)0)

// The helpers' own hooks of other functions are not under test: a fake answers for those here.
#ifndef REX_HOOK_RAW
#define REX_HOOK_RAW(name) extern "C" REX_FUNC(helper_hook_##name)
#endif
#ifndef DECLARE_REX_FUNC
#define DECLARE_REX_FUNC(name) extern "C" REX_FUNC(name)
#endif

#define PF_STORE(n, x, y)                                      \
  do {                                                         \
    const u32 pf_at_ = static_cast<u32>(x);                    \
    const u##n pf_v_ = static_cast<u##n>(y);                   \
    ::pf::Stored<n / 8>(base, pf_at_, pf_v_);                  \
    PF_RAW_##n(pf_at_, pf_v_);                                 \
  } while (0)
#define PF_AT(t, a) (*reinterpret_cast<volatile t*>(base + (a) + REX_PHYS_HOST_OFFSET(a)))
#define PF_RAW_8(a, v) PF_AT(u8, a) = (v)
#define PF_RAW_16(a, v) PF_AT(u16, a) = __builtin_bswap16(v)
#define PF_RAW_32(a, v) PF_AT(u32, a) = __builtin_bswap32(v)
#define PF_RAW_64(a, v) PF_AT(u64, a) = __builtin_bswap64(v)
#undef REX_STORE_U8
#undef REX_STORE_U16
#undef REX_STORE_U32
#undef REX_STORE_U64
#define REX_STORE_U8(x, y) PF_STORE(8, x, y)
#define REX_STORE_U16(x, y) PF_STORE(16, x, y)
#define REX_STORE_U32(x, y) PF_STORE(32, x, y)
#define REX_STORE_U64(x, y) PF_STORE(64, x, y)
