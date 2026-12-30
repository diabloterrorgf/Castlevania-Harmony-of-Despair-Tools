// ctxlayout.h: where the float registers sit in the guest register file (PPCContext), for the handlers that read or
// write f1..f3 by offset. HarmonyRecomp v0.6.0's SDK (the proxy's game): r3 r0 r1 r2 r4..r31 (0x000-0x0FF), lr 0x100,
// ctr 0x108, xer 0x110, reserved 0x118, msr 0x120, cr0-cr7 0x124, fpscr 0x144, vscr_sat 0x148, last indirect target
// 0x14C, f0-f31 0x150-0x24F. OpenHoD (the fork, ReXGlue v0.14) adds two pointers before f0 (thread_state 0x150,
// detour_frame 0x158), so f0 is at 0x160 there: its behaviour host defines HOD_CTX_F0 before including these
// headers and checks it against offsetof(PPCContext, f0). The integer registers and lr are where they were in both.
#pragma once

#if defined(HOD_FORK_HOST) && !defined(HOD_CTX_F0)
#error "OpenHoD: define HOD_CTX_F0 (offsetof(PPCContext, f0)) before including the proxy's headers"
#endif
#ifndef HOD_CTX_F0
#define HOD_CTX_F0 0x150
#endif
#define HOD_CTX_CTR 0x108   // (the same in both)
#define HOD_CTX_F1 (HOD_CTX_F0 + 8)
#define HOD_CTX_F2 (HOD_CTX_F0 + 16)
#define HOD_CTX_F3 (HOD_CTX_F0 + 24)
