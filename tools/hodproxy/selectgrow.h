// selectgrow.h: how far stage-list-99 (stagelist.h) moved the fields after Select a Chapter's slots, shared with every
// other reader of that object (chapters.h's score panel hook). 0 = the game's own 924-byte layout (lists at +884..+919);
// 1608 = the grown 2,532-byte one (lists at +2492..+2527). Set by stagelist::boot only after its writes went in, before
// any guest thread runs, and never changed after. (CHAPTERS99_REVIEW_1208 F1)
#pragma once

#include <stdint.h>

namespace selectgrow {
inline uint32_t g_grow = 0;
}  // namespace selectgrow
