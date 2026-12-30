// OpenHoD: every text the host side shows the player, in the game's six languages (T-recomp-fork-texts-lang): the
// Graphics page, the rows OpenHoD adds to Settings and Controller Settings, the F6 prompt, the notices and the error
// boxes. (The texts the game itself looks up by id, and the palette page's, are textkeys.h's ForkText.)
//
// Rules for a new text (tests/test_texts.cpp holds them):
//   - all six languages, in plain, short words, with the words the game itself uses for a thing (a stage is "Niveau", the
//     host "L'hôte"; German says du, French vous, Spanish tú, Italian tu);
//   - {0} {1} ... are filled in by Say; each language has the same ones;
//   - a text the game's font draws (every place but kNotice) has only letters that font has and fits its place. After a
//     new letter run tests/gen_font_widths.py.
// Logs stay English: Both() gives the English text for the log beside the player's.
//
// No SDK and no game here: the online tests build texts.cpp too.
#pragma once

#include <cstddef>
#include <cstdint>
#include <initializer_list>
#include <string>
#include <string_view>

#include "textkeys.h"  // (Lang only)

namespace hod::texts {

// Where a text is drawn: its font and room (tests/test_texts.cpp).
enum class Place : uint8_t {
  kNotice,       // the overlay's own font, wrapped: notices, the F6 prompt, message boxes
  kSettingsRow,  // Settings page 56, a row
  kTitle,        // a page's title
  kHelp,         // a page's help line: one line
  kLabel,        // the Graphics page's left column
  kValue,        // its right column, inside "< " and " >"
  kLocked,       // its right column, after a value that can't change
  kHint,         // the scroll hint, inside "^ " and " v"
  kControlsRow,  // Controller Settings page 23, a row
  kSoundRow,     // Sound Settings page 21, the label of one of our two rows or of Play All SFX: up to the arrow, a little narrower if it must
  kSoundValue,   // its value, between the arrows
  kPageLabel,    // the Online page's left column: drawn a little smaller than the Graphics page's
  kPageValue,    // its right column, inside "< " and " >"
  kPageHead,     // its left side: the headline
  kPageLine,     // a line under it
  kPageWay,      // how another player is connected
  kPageWord,     // how good that is
  kPageCode,     // a code under the rows, its text and {0}
  kPageKey,      // a key of the letter picker
};

enum class Msg : uint16_t {
#define HOD_TEXT(name, place, ...) name,
#include "texts.inc"
#undef HOD_TEXT
  kCount
};

// The player's language for the calls below (the app sets it from kernel.user_language, before the first text; English
// until then).
void SetLanguage(int lang);
int Language();

// The text as the table has it; lang out of range: English.
const char* Raw(Msg m, int lang);
Place PlaceOf(Msg m);

// The table's texts are written for a PC. On a phone or tablet "this PC" is "this device" (In and Say do it there).
std::string ForDevice(int lang, std::string_view text);
// A text as a phone shows it: ForDevice, and where it names HoD Tools, which a phone has not, the app's own page instead.
std::string OnPhone(int lang, Msg m);

// The text with {0}, {1} ... replaced by args.
std::string In(int lang, Msg m, std::initializer_list<std::string_view> args = {});
// The same in the player's language.
std::string Say(Msg m, std::initializer_list<std::string_view> args = {});

// One text for the log (English) and for the player.
struct Line {
  std::string log, text;
};
// make(lang) -> the text in that language (for texts made of several).
template <class F>
Line Both(F make) {
  return {make(static_cast<int>(textkeys::kEn)), make(Language())};
}
inline Line Both(Msg m, std::initializer_list<std::string_view> args = {}) {
  return {In(textkeys::kEn, m, args), Say(m, args)};
}

}  // namespace hod::texts
