// ctxlayout.h: where the float registers sit in the guest register file (PPCContext), for the handlers that read or
// write f1..f3 by offset. Wrexxial v0.6.0's SDK (the proxy's game): r3 r0 r1 r2 r4..r31 (0x000-0x0FF), lr 0x100,
// ctr 0x108, xer 0x110, reserved 0x118, msr 0x120, cr0-cr7 0x124, fpscr 0x144, vscr_sat 0x148, last indirect target
// 0x14C, f0-f31 0x150-0x24F. Another SDK may define HOD_CTX_F0 before including these headers.
#pragma once

#ifndef HOD_CTX_F0
#define HOD_CTX_F0 0x150
#endif
#define HOD_CTX_F1 (HOD_CTX_F0 + 8)
#define HOD_CTX_F2 (HOD_CTX_F0 + 16)
#define HOD_CTX_F3 (HOD_CTX_F0 + 24)
