// openhod: a guest call from a behaviour handler, on the handler's own thread and register file (bh_host.cpp's hub
// services; the proxy's hodproxy.cpp bcx_call, F4's GameGuest::Call). Header-only, for the offline test.
//
// A frame of its own below the caller's r1 (nothing below r1 is in use at a function's entry); the callee's stack
// arguments (sp+4..+0xFF) read as 0, then the given frame bytes; lr the host return address. Every register is put
// back afterwards except the FP status (as rex::ppc::Call). False when the stack has no room (nothing ran).
#pragma once

#include <cstdint>
#include <cstring>

#include <rex/ppc/call.h>
#include <rex/ppc/context.h>

#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>

#include "proxy/hodproxy/sehmem.h"
#include "../guestaddr.h"

namespace hod::behaviour {

struct CallByte {   // (hub::FrameByte's layout: one byte of the frame at sp + off, 4..0xFF)
  uint8_t off, value;
};

constexpr uint32_t kCallFrame = 0x400;

__declspec(noinline) inline void TouchGuest(const volatile uint8_t* p) { (void)*p; }
// The pages of [a, a + n) can be touched (SEH, as the hub builds: no VirtualQuery per call)
inline bool ProbeGuest(uint8_t* base, uint32_t a, uint32_t n) {
  HOD_MEM_TRY(::hod::GuestAt(base, a), n) {
    for (uint32_t o = 0; o < n; o += 0x1000) TouchGuest(::hod::GuestAt(base, a) + o);
    TouchGuest(::hod::GuestAt(base, a) + n - 1);
  } HOD_MEM_FAULT {
    return false;
  }
  return true;
}

// fn: the game function's host code (null: false). args: r3.. (at most 8). guest: fn's guest address, put in ctr as
// the game's bctrl does (0: ctr left as it is): a function the behaviour engine answers in source reads the called
// address from ctr (bh_charports.h, bh_host.cpp openhod_charport_answer), so a host call of a function found by its
// address must say which one it called
inline bool CallGuest(PPCContext& ctx, uint8_t* base, void (*fn)(void*, uint8_t*), const uint64_t* args, int n,
                      uint64_t* r3, const double* f1_in, double* f1_out, const double* f2_in, const CallByte* frame,
                      int nframe, uint32_t guest = 0) {
  if (!fn || n < 0 || n > 8 || nframe < 0 || nframe > 16) return false;   // (16: the API's player.cast, 3 words + 4)
  for (int i = 0; i < nframe; i++)
    if (frame[i].off < 4) return false;   // (sp+0 is the back chain)
  const uint32_t sp0 = ctx.r1.u32;
  const uint32_t sp = (sp0 - kCallFrame) & ~15u;
  if (sp0 < 0x3000 || sp0 > 0xFFFF0000u || !ProbeGuest(base, sp - 0x2000, 0x2000 + kCallFrame)) return false;
  // (the thread's own stack limit, as the SDK's frames test it: a call that would cross it does not run)
  const uint32_t limit = rex::ppc::GetStackLimit(ctx, base);
  if (limit && sp0 > limit && sp - 0x2000 <= limit) return false;
  const PPCContext saved = ctx;
  const uint32_t chain = _byteswap_ulong(sp0);
  std::memcpy(base + sp, &chain, 4);   // (back chain)
  std::memset(base + sp + 4, 0, 0xFC);   // (the callee's stack arguments read as 0: 8244CA98 reads sp+0x5C..+0x6C)
  for (int i = 0; i < nframe; i++) base[sp + frame[i].off] = frame[i].value;
  ctx.r1.u64 = sp;
  ctx.lr = rex::ppc::kHostReturnAddress;
  PPCRegister* const regs[8] = {&ctx.r3, &ctx.r4, &ctx.r5, &ctx.r6, &ctx.r7, &ctx.r8, &ctx.r9, &ctx.r10};
  for (int i = 0; i < n; i++) regs[i]->u64 = args[i];
  if (f1_in) ctx.f1.f64 = *f1_in;
  if (f2_in) ctx.f2.f64 = *f2_in;
  if (guest) ctx.ctr.u64 = guest;
  fn(&ctx, base);
  if (r3) *r3 = ctx.r3.u64;
  if (f1_out) *f1_out = ctx.f1.f64;   // (a float result: f1)
  const PPCFPSCRRegister fpscr = ctx.fpscr;
  ctx = saved;
  ctx.fpscr = fpscr;
  return true;
}

}  // namespace hod::behaviour
