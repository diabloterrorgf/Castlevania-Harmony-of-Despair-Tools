// openhod: the rows "Output device" and "Character voices" on the game's Sound Settings, page 21 (sound_page_game.cpp; HoD Tools
// T-recomp-fork-sound-output-device, T-game-yoko-voice-distance), as the copy-port of the page's update sub_823F0158 (chapters_gen.cpp) asks for it.
//
// The page's data block (728 bytes, full): +212 the hand, +248 the part that takes input (0 the options, 1 the chapters, 2 the
// tracks), +252 the options' cursor (0-2 the volumes, 3 Play All SFX, 4 Music Settings, 5 Defaults, 6 Done), +264 their
// count, +288 the page is shown, +291 the chapters' music can be opened. Our two rows stand on the left page under Play All SFX
// (sound_page_game.cpp has the page's order). Their cursors are 7 and 8, which none of the game's tests know, and they come
// after Play All SFX: 0, 1, 2, 3, 7, 8, 4, 5, 6. Android has no output device: 0, 1, 2, 3, 8, 4, 5, 6.
#pragma once

#include <cstdint>

#include <rex/ppc/context.h>

namespace hod::soundpage {

inline constexpr int32_t kRow = 7, kVoicesRow = 8;

#if defined(HOD_PORT_TEST)
// (the port against the game's own function: without the row)
inline bool Step(uint8_t*, uint32_t, int) { return false; }
inline bool Input(PPCContext&, uint8_t*, uint32_t) { return false; }
inline void Arrange(PPCContext&, uint8_t*, uint32_t) {}
#else
// Up (-1) / down (+1) from or to the row: true when it moved the cursor, else the game moves it.
bool Step(uint8_t* base, uint32_t data, int dir);
// Left / right with the cursor on the row: true when the row has it (the game's rows are skipped then).
bool Input(PPCContext& ctx, uint8_t* base, uint32_t data);
// The end of the page's constructor sub_823EF8F0 (a copy-port, too): the game's rows and arrows to their new places. Keeps r3.
void Arrange(PPCContext& ctx, uint8_t* base, uint32_t data);
#endif

// A new launch: forget the pages of the last one (its guest memory is gone).
void Forget();

}  // namespace hod::soundpage
