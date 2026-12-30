// OpenHoD: looks on the players of a stage and on the menu book's cards (looks.h; HoD Tools docs/research/OPENHOD_LOOKS.md
// section 6). The stage task (sub_82479998's port, ports/make_ports.py) says which look each player slot wears right
// before it makes the player; the player's body (ports/player_body.cpp) and the HUD's member card
// (ports/widescreen_ports.cpp) take the body file of the slot's look. The game's color of such a player is the look's
// base color, so its body is drawn with the palette row the look was made for.
//
// With no look everything here answers "the game's own" and the ports do exactly what the game does.
#pragma once

#include <cstdint>
#include <memory>
#include <vector>

#include "looks.h"

namespace hod::chars::looks {

// The look a member wears as the character `character` (id of this run; nullptr: the color). `own`: this PC's member (or
// a game without a session), whose look is LocalLook; the others' is what their messages said. Character 16 (also the
// game's stand-in for a character this PC hasn't got) wears none.
std::shared_ptr<const Look> Worn(uint8_t* base, bool own, uint32_t member, uint32_t character);

// ---- the stage task, before it makes the players ----
void StageBegin();               // new players: the slots of the last stage are forgotten (and at the stage's end)
void StageLocal(uint8_t* base);  // the one player of a game without a session: slot 0
// One member's player (sub_8247B9D0's arguments: its slot, member id, "own", table position, character, color). Returns the
// color the player gets: the look's base color, or `color` without a look.
uint32_t StageMember(uint8_t* base, uint32_t slot, uint32_t member, bool own, uint32_t position, uint32_t character,
                     uint32_t color);
// The palette row of the player in `slot`: its look's base color, or `row` without a look.
uint32_t StageRow(uint32_t slot, uint32_t row);

// ---- a player whose colors aren't here yet (ports/palette_late_game.h) ----
// Another member who stated a custom palette this PC hasn't got when the stage made its player: it wears no look then, and its body
// is a pair of its slot's own (palette_game.h LatePath), whose colors are written when they come. Until the stage's end.
struct Late {
  uint32_t slot = 0;
  Uuid look, character;
  uint8_t base = 0;      // the color the lobby said, which stands in
  uint64_t number = 0;   // counts up: a new stage's isn't the last one's
};
bool AnyLate();  // any thread
std::vector<Late> Lates();
void LateColored(const Late& l);  // its colors are on its body: the slot wears the look from now on, the body's file stays

// ---- the bodies ----
// The slot of a player object (by its handle in the character table's list of players); -1: in none.
int SlotOf(uint8_t* base, uint32_t player);
int SlotOfHandle(uint8_t* base, uint32_t handle);
// The whole guest path of the look's body (looks_game.h GuestPath); 0: no look, or its file can't be named.
uint32_t SlotBody(uint8_t* base, uint32_t slot);
uint32_t PlayerBody(uint8_t* base, uint32_t player);

// The file of a weapon's sprite (ports/weapon_art.cpp): `path` is the guest path the game built, `owner` the handle of the
// player who holds the weapon. When that player's look has a copy of exactly this file of the game's ("effects": the
// weapons drawn in the costume's color, Soma's knuckles and Charlotte's book), the copy's guest path; else `path`. A path with
// a drive is a package's own file and stays.
uint32_t EffectPath(uint8_t* base, uint32_t owner, uint32_t path);

// A body file the game names by a fixed path (`path`, a guest string) for a shot of the player whose handle is `owner`:
// the two Alucard weapon techniques (ports/player_body.cpp, 825723E8 and 82556198). When that is the file the player's
// own character answers for its body (PlayerFile) and the player wears a look, the look's body; else `path`. So another
// character with the same technique keeps the game's file.
uint32_t OwnBody(uint8_t* base, uint32_t owner, uint32_t path);
// The same for a shot object: its owner's handle is at +164 (the shots' base constructor 82481D60).
uint32_t ShotBody(uint8_t* base, uint32_t shot, uint32_t path);

}  // namespace hod::chars::looks
