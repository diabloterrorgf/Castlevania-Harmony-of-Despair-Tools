// OpenHoD: looks, the entries a mod adds to a character's color picker (HoD Tools docs/research/OPENHOD_LOOKS.md; row
// T-recomp-fork-looks). A look is a body .opd of its own (the character's with another palette, or with other pictures)
// with a UUID, the character it belongs to (by UUID) and a base color 0-7. The game's own color fields keep the base
// color everywhere (save, lobby, replay, player +88); the look's UUID travels beside it. A look that isn't installed shows
// the base color and changes nothing else.
//
// This file: the installed looks (openhod_looks.json of the installed packages), the saved choice per character (chunk
// OHLK, looks_save.cpp), the replay's override, and what the lobby members and the stage's players wear. No number of a
// look leaves the process, and there is no cap on them.
//
// No SDK headers: unit-tested natively (src/hod/tests/test_looks.cpp). The game side is looks_game.h. Any thread.
#pragma once

#include <cstddef>
#include <cstdint>
#include <functional>
#include <map>
#include <memory>
#include <string>
#include <vector>

#include "../ids/uuid.h"

namespace hod::chars::looks {

using ids::Uuid;

inline constexpr uint32_t kColors = 8;  // the game's own entries in every picker

// A custom palette's look: its UUID is the content UUID, of version 8 (palette.h ContentUuid), which no mod's look may use.
inline bool IsCustom(const Uuid& u) { return (u.b[6] & 0xF0) == 0x80 && (u.b[8] & 0xC0) == 0x80; }

// "effects": one of the game's skill .opd files and the copy this look's player loads in its place.
struct Effect {
  std::string art;   // the game's path, lower case, without a drive
  std::string body;  // in the look's package
};

struct Look {
  Uuid uuid, character, owner;
  std::string name;                          // English
  std::map<std::string, std::string> names;  // by language ("en", "ja", "fr", "de", "it", "es"), as the file gives them
  uint8_t base = 0;     // the game's color that stands in for it, and the palette row it is drawn with
  bool sprite = false;  // "kind": "sprite" (own pictures), else "color"
  uint32_t package = 0;  // packageNN.dat's number
  std::string body;      // data/opd/player/l/<tag>.opd in the package
  std::vector<Effect> effects;
  bool runtime = false;  // a custom palette (palette_game.h): no package, no body here, its files are made in memory
};

// The look's name in a language ("ja"), else the English one.
const std::string& NameIn(const Look& l, const std::string& language);

// One package's openhod_looks.json: {"version": 1, "looks": [...]}. `exists`: whether the package has a file (path with
// '/', relative to the package). An entry that is wrong or whose files aren't all there is left out with a log line.
using Exists = std::function<bool(const std::string& path)>;
std::vector<Look> Read(const std::string& text, uint32_t package, const std::string& folder, const Exists& exists,
                       std::vector<std::string>* log);

// The installed looks, in picker order (package order, then file order); the first of a repeated UUID.
class List {
 public:
  List() = default;
  List(std::vector<Look> looks, std::vector<std::string>* log);
  const std::vector<Look>& All() const { return looks_; }
  // The installed looks of a character in picker order, without the run-time ones (empty: none).
  std::vector<const Look*> Of(const Uuid& character) const;
  // nullptr: not installed, or it belongs to another character.
  const Look* Find(const Uuid& character, const Uuid& look) const;
  const Look* Find(const Uuid& look) const;

 private:
  std::vector<Look> looks_;
  std::map<Uuid, size_t> by_uuid_;
  std::map<Uuid, std::vector<size_t>> by_character_;
};
void Publish(std::shared_ptr<const List> list);
std::shared_ptr<const List> Installed();  // never null

// ---- the saved choice, per character ----
struct Choice {
  Uuid look;
  uint8_t base = 0;  // the game's color byte written with it: another byte now = a color was picked without us, it wins
};
void Choose(const Uuid& character, const Uuid& look, uint8_t base);  // a nil look: one of the 8, the choice is dropped
// One of the 8 colors was confirmed in the picker: the choice is dropped, but for a look that isn't installed and whose base
// color this is. The picker stood on that color only because the mod is gone, so the look is back when the mod is.
void ChooseColor(const Uuid& character, uint8_t color);
// The character's chosen look while the game's saved color is `color`; nil: none. It may be one that isn't installed.
Uuid Chosen(const Uuid& character, uint8_t color);

// Chunk OHLK version 1: u32 count, then {character uuid, look uuid, base u8}, big-endian, sorted by character.
// (A known chunk of a newer version makes savefile.cpp refuse the whole save: a new form gets a new tag, not version 2.)
inline constexpr uint16_t kChunkVersion = 1;
inline constexpr size_t kEntryBytes = 33;
bool HasChoices();
std::vector<uint8_t> Encode();
// Replaces the store. False: malformed (short, trailing bytes, a base past 7, a nil UUID): the store is then empty. The
// first of a repeated character counts.
bool Decode(const uint8_t* data, size_t size);
void ClearChoices();

// ---- the replay's look (over the saved choice while a replay plays; nil: the replay was recorded without one) ----
void SetOverride(const Uuid& look);
void ClearOverride();
bool HasOverride(Uuid* look = nullptr);

// A saved custom palette is chosen by its own UUID, which stays the same through edits; `fn` gives the UUID of the look it is
// now (nil: no such palette). nullptr: none. Called without the looks' lock.
void SetTranslate(Uuid (*fn)(const Uuid& character, const Uuid& palette));

// What this PC's player wears as `character` with the game's color `color`: the override, else the saved choice, and
// only a look that is installed for that character (nullptr: the color).
std::shared_ptr<const Look> Local(const Uuid& character, uint8_t color);

// The entry the open color picker stands on (nil: one of the 8 colors): what A picks. Set by the picker when it opens and at
// every move; read by the commit, the lobby's pick message and the host's own "taken" check.
void SetPending(const Uuid& look);
Uuid Pending();

// ---- the lobby's other members (by the game's member id), as their messages state it; nil: none ----
void SetMember(uint32_t member, const Uuid& look);
Uuid MemberLook(uint32_t member);
void ForgetMember(uint32_t member);
void ClearMembers();
// The look to draw for a member who is `character` (nullptr: none stated, not installed here, or another character's).
std::shared_ptr<const Look> OfMember(uint32_t member, const Uuid& character);

// ---- the stage's players, by the game's player slot ----
void SetPlayer(uint32_t slot, std::shared_ptr<const Look> look);  // nullptr: the color
std::shared_ptr<const Look> PlayerLook(uint32_t slot);
// The body file the game's character of the player in `slot` answers (ports/player_body.cpp notes it when it makes the
// body, look or not), as FileKey gives it; "": not noted. Game code that names that file by a fixed path draws the
// player's own body (looks_stage.h OwnBody).
void SetPlayerFile(uint32_t slot, const std::string& file);
std::string PlayerFile(uint32_t slot);
void ClearPlayers();  // (the files too)

// A game path as the looks compare them: lower case, '/' for '\', without a drive ("package07:").
std::string FileKey(const std::string& path);

}  // namespace hod::chars::looks
