// OpenHoD: characters of other players that this PC hasn't got (HoD Tools docs/research/F7_ONLINE.md §5.3; row
// T-recomp-fork-online-standin): characters are free online.
//
// Another player's character that this PC hasn't got, a mod's or a DLC's, is shown as Axe Armor, as the game itself does it
// (decided 2026-12-27: it stays the game's own way). The game
// [code]: a character id without a record becomes 16 on the lobby's card (82400140), in the stage's member panel (825A9C00) and for
// the player object (8247B9D0), with color 0; the object keeps the sender's id (+2328). Axe Armor's module answers 16 for itself,
// and by that the game's replay of another player's records (824626F0) puts his body, which lies over his feet, at the right
// height, and his attacks come from his own motions, whatever weapon the other one holds (8244A450).
//
// The character has a number of its own here, a stand-in number (current.h kStandInFirst), so the lobby keeps it apart from every
// other. The table lookups (current.h TablePositionOf, chars.h PositionOf, 8245C6E8) give such a number Axe Armor's record; the
// lobby's card asks for itself (ports/book_cards.cpp), because the game draws that one in another way.
//
// What the other PC sends about it in a stage still means its own character: FitState changes a state Axe Armor's module hasn't
// got (net/ports_player.cpp). Hits, damage, HP and death are the other PC's to say anyway, his most HP and MP too
// (net/records_wide.h).
//
// Nothing here is an installed character: the roster (chars.h) doesn't know these numbers, and none reaches the save.
//
// No SDK headers: unit-tested natively (src/hod/tests/test_notinstalled.cpp). Any thread.
#pragma once

#include <cstdint>
#include <string>

#include "../ids/uuid.h"

namespace hod::chars::notinstalled {

using ids::Uuid;

// The character `u` -> its number here, the same for the whole run.
uint32_t NumberFor(const Uuid& u);
// Whose number it is; false: no stand-in number of this run.
bool UuidOf(uint32_t number, Uuid* out);
// The game's character it is shown as. 0: not a stand-in number.
inline constexpr uint32_t kAxeArmor = 16;
uint32_t ShownAs(uint8_t* base, uint32_t number);

// The game's character a player module template is made from (0: no such template), and its name.
uint32_t TemplateId(const std::string& name);

// ---- the stage: which members play a stand-in (looks_stage.cpp StageMember tells it) ----
void StageBegin();
void StageMember(uint8_t* base, uint32_t member, uint32_t character);
// The character member `member` is shown as in this stage; 0: his own.
uint32_t StageShownAs(uint32_t member);

// A state the member's own character is in -> the one his stand-in takes: the same when the stand-in's module has it, else
// standing, or falling while he is in the air (net/ports_player.cpp InAir). *arg: the state's argument (0 for a changed state). His
// special states 37 to 52 never fit: Axe Armor's module has none of its own there.
uint32_t FitState(uint32_t shown_as, uint32_t state, bool in_air, uint32_t* arg);

// The character two players' dual attack is chosen by (8244FD40: a 9 x 9 table of the game's own ids): a DLC character's own id for
// his stand-in number, so that both PCs choose the same attack; any other number as it is.
uint32_t PairId(uint32_t number);

}  // namespace hod::chars::notinstalled
