// OpenHoD: the texts of the color picker drawn at other places, and a look's name with them (looks_label.cpp: sub_824110F8,
// the game's draw of the picker's title, "OK" and "Back", as a copy-port). Game thread.
#pragma once

#include <cstdint>
#include <string>

#include <rex/ppc/context.h>

namespace hod::chars::looks::picker {

enum : uint32_t { kLabelTitle = 0, kLabelOk = 1, kLabelBack = 2 };  // sub_824110F8's r3

// The game's text `which`, `dy` lower than its own place, in depth `z` (the game's f1). With `text` those bytes (UTF-8, at
// most kLabelBytes, only glyphs the font has) in its place, `scale` times as big.
inline constexpr uint32_t kLabelBytes = 255;
inline constexpr uint32_t kLabelBlack = 0x000000FF;  // the game's own color of these texts (R, G, B, A from the top byte)
void DrawLabel(PPCContext& ctx, uint8_t* base, uint32_t which, float z, float dy, const std::string* text = nullptr,
               float scale = 1);
// The same with `text` placed by the label's own alignment at (x, y): y its foot, x where the game's x would be (the
// title's: its middle [inf]), in `color`. For the palette page (palette_page_game.cpp).
void DrawLabelAt(PPCContext& ctx, uint8_t* base, uint32_t which, float z, float x, float y, const std::string& text,
                 float scale = 1, uint32_t color = kLabelBlack);
// How far a character of the font the title is drawn in (the player's language decides which) moves the next one, in the
// menu's units as the title is drawn. -1: the font hasn't got it.
int GlyphWidth(PPCContext& ctx, uint8_t* base, uint32_t code);
// The same for a text widget's font (0 or 1, the player's language decides which that is), before any scale. A space has no
// letter in the fonts: -1.
int GlyphWidthIn(PPCContext& ctx, uint8_t* base, uint32_t font, uint32_t code);
// The player's language as looks::NameIn takes it ("en", "ja").
std::string Language(PPCContext& ctx, uint8_t* base);

}  // namespace hod::chars::looks::picker
