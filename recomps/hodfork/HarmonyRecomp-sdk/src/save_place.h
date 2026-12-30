// OpenHoD: which folder the saves (with installed DLC and profiles) go to: harmony.save_location, and what counts when the
// settings file does not name one.
//
//   "install"    <exe folder>/user, beside the game: the default (the user, 2026-12-26). The folder in Documents is shared
//                by every OpenHoD that names it.
//   "documents"  <Documents>\OpenHoD Saves; on Linux "<XDG data home>/OpenHoD Saves" (names.h: up to 2026-12 it had another name). The default until then.
//   a folder     as it is, a relative one from the exe's folder. A half path ("\foo", "D:foo") is refused.
//
// "documents" and "install" count in any case. Not named: beside the game, except that a copy whose saves are in Documents already stays there (Why::kKept), so that an
// update never looks as if the saves were gone. Beside the game but nothing can be written there (Program Files): Documents,
// and the app tells the player (Why::kNotWritable). When it can be written later (the player moved the game), those saves are
// used on until something is in the folder beside the game.
//
// HoD Tools has the same rule (tools/hodlib/saveplace.py) and has to find the same folder: change both together. Both tests
// run the cases of src/tests/save_place_cases.txt.
//
// No SDK here, so src/tests/test_save_place.cpp tests it offline.
#pragma once

#include <filesystem>
#include <string>

namespace harmony::saveplace {

// The default is another one on Android: the app has one folder of its own for everything (GetUserFolder).
#if defined(__ANDROID__)
inline constexpr const char* kDefault = "documents";
#else
inline constexpr const char* kDefault = "install";
#endif

enum class Why {
  kNamed,        // the settings file names it
  kBeside,       // not named: beside the game
  kKept,         // this copy's saves are in Documents already (not named, or from when it could not write beside itself)
  kNotWritable,  // it would be `wanted`, beside the game, but nothing can be written there
};

struct Ask {
  std::string named;                // harmony.save_location in the settings file, "" when it has none
  std::string fallback = kDefault;  // what counts then
  std::filesystem::path exe_dir;
  std::filesystem::path documents;  // the folder "documents" stands for ("" when this PC has none)
  bool ran_before = false;          // this copy of the game was started before (its logs folder, a converted v0.8 file)
};

struct Place {
  std::filesystem::path root;
  Why why = Why::kNamed;
  std::filesystem::path wanted;  // kNotWritable: the folder beside the game
  bool refused = false;          // the name was a half path: the default counts
};

Place Choose(const Ask& ask);

// Whether harmony.save_location is "documents" or "install" (in any case), not a folder's path.
bool IsWord(const std::string& value);

// "documents", "install" or a folder path -> the folder; "" for a half path.
std::filesystem::path Resolve(const std::string& value, const std::filesystem::path& exe_dir,
                              const std::filesystem::path& in_documents, const std::filesystem::path& in_install);

// Whether a file can be made in `folder`, or, when it is not there yet, in the nearest folder above it that is. Leaves nothing.
bool Writable(const std::filesystem::path& folder);

// Whether a save under `root` is OpenHoD's: longer than the old game's, with OpenHoD's own part behind it (hod/ports/savefile.h).
bool HasOwnSave(const std::filesystem::path& root);

// A note in the folder in Documents while saves go there because nothing can be written beside the game: with it the player
// is told in full only once, and told where those saves are when the game can write beside itself again.
bool HasNote(const std::filesystem::path& root);
void PutNote(const std::filesystem::path& root, const std::filesystem::path& wanted);
// Whether the note is of the copy whose folder beside the game is `beside`, or of a folder that is gone (the copy was moved): with
// saves beside the game it has done its work. Another copy's note stays.
bool NoteIsOver(const std::filesystem::path& root, const std::filesystem::path& beside);
void DropNote(const std::filesystem::path& root);

}  // namespace harmony::saveplace
