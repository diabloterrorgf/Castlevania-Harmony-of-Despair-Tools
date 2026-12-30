// harmonyrecomp - the "guest:" part of a crash report (crash_log.cpp, crash_log_linux.cpp): the innermost guest function on
// the stack and, for a guest thread, its PPC registers as recompiled code last stored them.
//
// Runs inside the crash handler: it only reads and prints.

#pragma once

#include <cstddef>
#include <cstdint>
#include <cstdio>

#include <rex/kernel/thread_state.h>

#include "crash_map.h"

namespace harmony::crashguest {

/** names: the frames' names, #00 first. readable: whether memory can be read without a fault. */
inline void Write(std::FILE* f, const crashmap::FrameName* names, int frame_count, rex::kernel::ThreadState* state,
                  bool (*readable)(const void*, size_t)) {
  int guest_frame = -1;
  uint32_t guest_function = 0;
  for (int i = 0; i < frame_count; ++i) {
    if (names[i].found && crashmap::GuestFunctionOf(names[i].name, &guest_function)) {
      guest_frame = i;
      break;
    }
  }
  if (!state || !readable(state, sizeof(*state))) {
    std::fprintf(f, "guest: not a guest thread");
    if (guest_frame >= 0) std::fprintf(f, " (innermost guest frame #%02d sub_%08X)", guest_frame, guest_function);
    std::fprintf(f, "\n");
    return;
  }
  const ::PPCContext* c = state->GetContext();
  std::fprintf(f, "guest: thread 0x%X", state->GetThreadID());
  if (guest_frame >= 0) {
    std::fprintf(f, ", in guest function sub_%08X (frame #%02d)\n", guest_function, guest_frame);
  } else {
    std::fprintf(f, ", no guest function on the stack\n");
  }
  if (!c || !readable(c, sizeof(*c))) {
    std::fprintf(f, "  (register file not readable)\n");
    return;
  }
  std::fprintf(f, "  registers as recompiled code last stored them (lr = return address of the last guest call):\n");
  std::fprintf(f, "  lr =%08llX ctr=%08llX last indirect target=%08X\n",
               static_cast<unsigned long long>(c->lr), static_cast<unsigned long long>(c->ctr.u64),
               c->last_indirect_target);
  const PPCRegister* r[32] = {&c->r0,  &c->r1,  &c->r2,  &c->r3,  &c->r4,  &c->r5,  &c->r6,  &c->r7,
                              &c->r8,  &c->r9,  &c->r10, &c->r11, &c->r12, &c->r13, &c->r14, &c->r15,
                              &c->r16, &c->r17, &c->r18, &c->r19, &c->r20, &c->r21, &c->r22, &c->r23,
                              &c->r24, &c->r25, &c->r26, &c->r27, &c->r28, &c->r29, &c->r30, &c->r31};
  for (int i = 0; i < 32; ++i) {
    std::fprintf(f, "%sr%-2d=%08llX", (i % 4) == 0 ? "  " : " ", i,
                 static_cast<unsigned long long>(r[i]->u64));
    if ((i % 4) == 3) std::fprintf(f, "\n");
  }
}

}  // namespace harmony::crashguest
