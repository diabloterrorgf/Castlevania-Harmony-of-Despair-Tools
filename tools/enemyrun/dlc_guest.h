// dlc_guest.h: what a module's generated header gives the enemy engines (hodai_engine.cpp, hodai_dlc.h), for the proof in dlc_run.cpp: a
// context of the few registers they use, guest memory, and calls that end in the made-up game.
#pragma once
#include <cstdint>
#include <cstdlib>
#include <cstring>

union DlcReg {
  uint64_t u64;
  int64_t s64;
  uint32_t u32;
  int32_t s32;
  uint8_t u8;
  double f64;
};
struct DlcFpscr {
  uint32_t csr = 0;
  void DisableFlushMode() {}
};
struct PPCContext {
  DlcReg r0{}, r1{}, r2{}, r3{}, r4{}, r5{}, r6{}, r7{}, r8{}, r9{}, r10{}, r11{}, r12{}, f1{}, f2{};
  DlcFpscr fpscr;
};
inline uint32_t dlc_ld32(const uint8_t* p) {
  uint32_t v;
  memcpy(&v, p, 4);
  return _byteswap_ulong(v);
}
inline void dlc_st32(uint8_t* p, uint32_t v) { v = _byteswap_ulong(v), memcpy(p, &v, 4); }
#define REX_LOAD_U8(x) (*((uint8_t*)base + (uint32_t)(x)))
#define REX_STORE_U8(x, y) (*((uint8_t*)base + (uint32_t)(x)) = (uint8_t)(y))
#define REX_LOAD_U32(x) dlc_ld32((uint8_t*)base + (uint32_t)(x))
#define REX_STORE_U32(x, y) dlc_st32((uint8_t*)base + (uint32_t)(x), (y))
void dlc_call(PPCContext& ctx, uint8_t* base, uint32_t fn);
#define REX_CALL_INDIRECT_FUNC(x) dlc_call(ctx, base, (uint32_t)(x))
