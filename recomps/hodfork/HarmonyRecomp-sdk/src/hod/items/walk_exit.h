// OpenHoD: the state an inline walk of the item type table leaves (gen_items_walks.py; OPENHOD_MOVE_SLOTS.md §3.4).
//
// The game's walk, as the codegen writes it (registers vary per site):
//   P = &T[1]; C = C0;
//   loop: L = T word at P; compare(id, L) in CR; if (id < L) goto exit; C += 1; P += 4; if (C < 16) goto loop;
// It stops at the first t with id < T[t+1], leaving C = C0 + t, P = &T[t+1], L = T[t+1] and CR "less than" (lt 1,
// gt 0, eq 0, so = XER so). OPENHOD_WALK_EXIT leaves the same for type T, so the code after the walk sees an extension
// id of type T as the walk would see a stock id of that type. Used inside a ported function (ctx, base in scope).
#pragma once

#include <cstdint>

#define OPENHOD_WALK_EXIT(C, P, L, CR, T)    \
  do {                                       \
    const uint32_t t_ = (T);                 \
    ctx.C.s64 = ctx.C.s64 + t_;              \
    ctx.P.s64 = ctx.P.s64 + 4 * int64_t(t_); \
    ctx.L.u64 = REX_LOAD_U32(ctx.P.u32 + 0); \
    ctx.CR.lt = 1;                           \
    ctx.CR.gt = 0;                           \
    ctx.CR.eq = 0;                           \
    ctx.CR.so = ctx.xer.so;                  \
  } while (0)
