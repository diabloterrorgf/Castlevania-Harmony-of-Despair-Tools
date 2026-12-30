// OpenHoD: the held Hellfire's level on a character with Alucard's dark magic (HoD Map Editor
// docs/research/charhost/CAST_ROUTER_PLAN.md 4, step 4 of T-charmods-mix-mechanics).
//
// [code] Holding Hellfire (dark magic 2) makes soul 3's shot (castas.h), and that shot's level is the skill level
// sub_823CA6D8 (character, type, index) of type 6 index 3. For character id 2 (Alucard) the function reads type 7 index 2,
// dark magic 2, instead; any other character gets its own soul 3's level, which on a character mixed from Alucard's
// `dark_magic` and another frame is often the lowest. Types 6-8 count copies owned, whoever asks.
//
// So for a character with the `dark_magic` group (not id 2) the function reads the higher of soul 3's and dark magic 2's.
// items_walks.cpp's port of sub_823CA6D8 asks Pick where the exe compares the character with 2 (gen_items_walks.py GATE: r29
// the character, r4 / r5 type and index, r28 0); when dark magic 2's level is the higher, r4 / r5 become its type and
// index, as the exe's own branch for Alucard does, and the port reads that.
#pragma once

#include <cstdint>

namespace hod::items::hellfire {

// Whether the character (an id as the game passes it: a mod character's run id) has Alucard's `dark_magic` group. Set by
// the engine's host (behaviour/bh_host.cpp: charhost_has_group); nullptr: no engine, the stock rule alone.
inline bool (*g_dark_magic)(uint32_t character) = nullptr;

inline bool Asked(uint32_t character, uint32_t type, uint32_t index) {
  return character != 2 && type == 6 && index == 3 && g_dark_magic && g_dark_magic(character);
}

// (the two levels are read by the port itself, on copies of the registers: this thread is inside them then)
inline thread_local bool t_reading = false;

// At the port's line (ctx: its registers; level: the port, sub_823CA6D8)
template <class Ctx, class Fn>
inline void Pick(Ctx& ctx, uint8_t* base, Fn level) {
  if (t_reading || !Asked(ctx.r29.u32, ctx.r4.u32, ctx.r5.u32)) return;
  Ctx soul = ctx, dark = ctx;   // (r1 is this frame's: their calls go below it)
  soul.r3.u64 = ctx.r29.u32, soul.r4.u64 = 6, soul.r5.u64 = 3;
  dark.r3.u64 = ctx.r29.u32, dark.r4.u64 = 7, dark.r5.u64 = 2;
  t_reading = true;
  level(soul, base);
  level(dark, base);
  t_reading = false;
  if (dark.r3.s32 > soul.r3.s32) ctx.r4.u64 = 7, ctx.r5.u64 = 2;
}

}  // namespace hod::items::hellfire
