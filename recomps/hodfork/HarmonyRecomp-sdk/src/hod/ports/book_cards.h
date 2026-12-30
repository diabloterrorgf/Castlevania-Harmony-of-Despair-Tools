// openhod: the menu book's player cards for a character at any table position (HoD Map Editor KNOWN_BUGS.md
// B-fork-play-switch-crash). The book shows six cards (sub_823FFFE0 makes them, sub_82400140 updates them, sub_823FF438
// and sub_823FFBF0 draw them): the stage start page, the lobby and the pages between. A card's constructor (sub_823FF120)
// loads the body of the characters at table positions 0-15 into the card's first 16 words, and the draws index those words
// with the card's position (+88) unchecked: 16 is past the last character the stock game can have. OpenHoD's table
// holds every installed character, so position 16 and up read the card's other fields as a body: its slide, its flags,
// at 22 the position itself (the crash at 0x16).
//
// The 16 words stay the game's. A card that shows a position past them gets that character's body for itself, made
// as the constructor makes the 16 (the same path, object and fields), kept in two words after the card's own 164
// bytes, replaced when the card shows another position and freed with the card. One body a card, any number of
// characters.
//
// The same own body shows the look a member wears (a mod's color or sprite, OPENHOD_LOOKS.md section 6; chars/looks_stage.h):
// the update notes the look's body path on the card beside the color, the own body is made from that path, for any position,
// and replaced when the member changes character or look. The card's color is then the look's base color, the palette row
// the look is drawn with.
#pragma once

#include <cstdint>

#include <rex/ppc/context.h>

namespace hod::bookcards {

inline constexpr uint32_t kStockFaces = 16;       // the card's own body words (+0)
inline constexpr uint32_t kCardPosition = 88;     // the table position the card shows (-1: none)
inline constexpr uint32_t kStockCardBytes = 164;
inline constexpr uint32_t kOwnPosition = 164;     // ours: the position the own body is of
inline constexpr uint32_t kOwnFace = 168;         // ours: the own body (0: none)
inline constexpr uint32_t kLookPath = 172;        // ours: the path of the body of the look the card shows (0: no look)
inline constexpr uint32_t kOwnPath = 176;         // ours: the look path the own body was made from (0: the character's)
inline constexpr uint32_t kCardColor = 92;        // the card's color 0-7
inline constexpr uint32_t kCardBytes = 180;

// A new card (after its constructor): no own body, no look.
void Init(uint8_t* base, uint32_t card);
// The look of the card, right after the update stored its color: a session's member (by id, as the character of this run's id
// its record names), this PC's player without a session, or none.
void WearMember(PPCContext& ctx, uint8_t* base, uint32_t card, uint32_t member, uint32_t character);
void WearLocal(uint8_t* base, uint32_t card);
void WearNone(uint8_t* base, uint32_t card);
// Once per card and update, after the update set the card's position: the own body made, changed or let go to follow
// it, and its animation stepped as the update steps the 16.
void Follow(PPCContext& ctx, uint8_t* base, uint32_t card);
// The share of its way a card's brightness has left after a frame (0.75, `left`) -> after this call (framestep.h; `dt`:
// the update's). At the setting 60 it stays as it is.
void EaseByTime(PPCRegister& left, const PPCRegister& dt);
// The body the card draws for `position` (0: none, the draws skip it).
uint32_t Face(uint8_t* base, uint32_t card, uint32_t position);
// The card is about to be freed: its own body is freed, as the game frees the 16.
void Release(PPCContext& ctx, uint8_t* base, uint32_t card);

}  // namespace hod::bookcards
