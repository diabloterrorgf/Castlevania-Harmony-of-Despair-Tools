// OpenHoD: custom palettes in the game (OPENHOD_CUSTOM_PALETTES.md sections 4 and 5): the one set of palettes (palette_set.h),
// published as run-time looks, and their two files, made in memory the first time the game asks for a palette's body.
//
// Nothing is written to disk. The files are laid over the folder of the character's own body, whose pages they share, and
// stay for as long as the launch: a sprite may ask for one at any time.
#pragma once

#include <cstddef>
#include <cstdint>
#include <functional>
#include <memory>
#include <string>
#include <vector>

#include "looks.h"
#include "palette_pixels.h"
#include "palette_set.h"

namespace rex::filesystem {
class IFileSystem;
}

namespace hod::chars::palette {

void SetFileSystem(rex::filesystem::IFileSystem* fs);  // at every launch, before looks::Arm

// looks::Arm's last step: the installed looks of this launch. Publishes them with the palettes; what others sent and the
// replay's are forgotten, the saved ones stay until the save is loaded.
void Arm(std::shared_ptr<const looks::List> installed);

// Reads or changes the set under its lock. Change publishes the looks anew afterwards. `f` must not call back in here.
// (palette_hold.cpp, which has no SDK headers)
void Read(const std::function<void(const Set&)>& f);
void Change(const std::function<void(Set&)>& f);
// The same, published only when `f` says something changed.
void ChangeIf(const std::function<bool(Set&)>& f);

// palette_set.h's Save and Delete on the one set, published. The picker's (looks_picker_game.h) tell whoever wears it.
bool Save(Palette p);
bool Delete(const Uuid& palette);

// The guest path of a run-time look's body, its files made on the first call (game thread). 0: they can't be made (tried
// again a few times, later), the game can't open them now (laid again later), or other players' palettes have used up their
// share (palette_set.h Budget), with one log line; the caller then draws the base color.
uint32_t GuestPath(uint8_t* base, const Uuid& content);

// The guest path of a weapon's sprite file in this palette's colors, for a weapon drawn in the costume's color (palette_files.h
// FollowsCostume), its files made on the first call. `art`: the game's own path, without a drive, in lower case. 0: it doesn't follow the
// costume, or as for GuestPath (another player's weapons count as the palette they belong to); the caller then loads `art`.
uint32_t WeaponPath(uint8_t* base, const Uuid& content, const std::string& art);

// ---- a player whose colors come while the stage runs (looks_stage.h Late, ports/palette_late_game.h; game thread) ----
// The guest path of the slot's own pair for this character and base color, in the character's own colors, made on the first call. Not
// counted under Budget: there is one per slot, character and color. 0: it can't be made (one log line).
uint32_t LatePath(uint8_t* base, uint32_t slot, const Uuid& character, uint8_t base_color);
// The name of that pair's palette file without ".col"; empty: not made.
std::string LateStem(uint32_t slot, const Uuid& character, uint8_t base_color);
// The texels of its palette with these colors (none: the character's own); empty: not made.
std::vector<uint8_t> LateTexels(uint32_t slot, const Uuid& character, uint8_t base_color, const Colors& colors);

// ---- the palette page's (ports/palette_page_game.cpp; game thread) ----
// The character's own body and its palette file, as the table names them; a body at a guest path ("package12:data/...",
// as looks_game.h GuestPath answers). False: not read (one log line).
bool BodyFiles(uint8_t* base, const Uuid& character, std::vector<uint8_t>* opd, std::vector<uint8_t>* col);
bool FilesAt(const std::string& path, std::vector<uint8_t>* opd, std::vector<uint8_t>* col);
// A frame of the character's own body by the color each pixel shows (palette_pixels.h). False: not read.
bool FrameOf(uint8_t* base, const Uuid& character, uint32_t frame, FramePixels* out);
// The guest path of the page's preview pair (palette_files.h MakePreview) for this character and base color, made and
// laid over the body's folder on the first call, the same one after: its name never changes, the page rewrites its
// palette's texture instead. 0: it can't be made (one log line).
uint32_t PreviewPath(uint8_t* base, const Uuid& character, uint8_t base_color);

}  // namespace hod::chars::palette
