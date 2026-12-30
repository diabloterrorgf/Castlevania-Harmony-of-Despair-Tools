// OpenHoD: the custom palette page in the game (OPENHOD_CUSTOM_PALETTES.md section 3; row T-recomp-fork-palette): a
// sub-state of Character Select's color picker (its state 1), drawn with the game's own text, sprites, flat quads and sounds.
// Its logic is chars/palette_edit.h, its places chars/palette_page.h; this file makes the calls, on the game thread.
//
// The picker (looks_picker_game.h) calls it through the hooks it sets once at start (SetOpener, SetPage):
// - A on Custom, X on an entry: the page opens on a new palette that starts from that entry, or on the saved palette.
// - Y on a saved palette: the game's yes/no window, then looks_picker_game.h Delete.
// - While the page is open the picker reads no button (its Buttons hook ends the update first), draws nothing of its own
//   and sends nothing online; the game's state stays 1. START saves through looks_picker_game.h Save; B leaves (with the
//   yes/no window when something changed). When the picker closes for any other reason (the lobby, the host, a stage
//   start) the page closes with it and the unsaved colors stay as a draft that opens again on the same palette.
//
// The large sprite is the character's body loaded under the page's own preview pair (palette_game.h PreviewPath); each
// change rewrites that palette's texture (826163F0) at most once a frame: no file is made while the page is open.
#pragma once

#include <cstdint>

#include <rex/ppc/context.h>

#include "../chars/looks_picker.h"
#include "looks_picker_game.h"

namespace hod::chars::palette::page {

// The picker's hooks (set at start by this file itself; here for the tests).
void Open(PPCContext& ctx, uint8_t* base, uint32_t obj, const looks::picker::Request& r);
bool Update(PPCContext& ctx, uint8_t* base, uint32_t obj);
bool Draw(PPCContext& ctx, uint8_t* base, uint32_t obj);
void Tick(PPCContext& ctx, uint8_t* base, uint32_t obj);
void Close(PPCContext& ctx, uint8_t* base, uint32_t obj);
void Reset();
bool IsOpen(uint32_t obj);  // the page (not only its window) is open on this object

}  // namespace hod::chars::palette::page
