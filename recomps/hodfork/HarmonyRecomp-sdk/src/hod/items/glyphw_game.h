// OpenHoD: glyph or plain for a weapon in the running game (glyphw.h).
#pragma once

#include <cstdint>

#include <rex/ppc/context.h>

namespace hod::items::glyphw {

// The index Shanoa's module compares for weapon `index` (glyphw.h AsIndex). ctx: the calling guest thread's context,
// left as it is. `plain`: the module's rapier index, or PlainOf for a character hosted on her.
uint32_t As(const PPCContext& ctx, uint8_t* base, uint32_t index, uint32_t plain);

// The rapier index of a character hosted on her: its own weapon's (`own`, the declaration's "weapon_index"), or the
// image's (`image`) when that weapon is a glyph, which must not thrust (B-fork-shanoa-own-glyph-plain: a format 1
// character mod declares the weapon it starts with, whatever it is).
uint32_t PlainOf(const PPCContext& ctx, uint8_t* base, uint32_t own, uint32_t image);

}  // namespace hod::items::glyphw
