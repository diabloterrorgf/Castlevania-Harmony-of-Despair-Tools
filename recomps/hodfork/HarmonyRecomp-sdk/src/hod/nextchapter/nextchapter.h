// openhod: a chapter that leads straight into another when it is cleared (T-recomp-fork-next-chapter; HoD Tools
// docs/research/OPENHOD_NEXT_CHAPTER.md), a level's own choice, none by default.
//
// The choice comes with the level: <HOD_FEATURE_DATA>\kinds\next_chapter.txt (HoD Tools hodlib/nextchapter.py), ASCII:
//   next_chapter 1
//   <stage name> <chapter UUID>     one line per stage that leads on; " self" after it: into its own chapter, so the same stage starts
//                                   again (the Level Editor's Play copy has no number under its level's UUID)
//   <stage name> <chapter UUID> own the stage's own chapter, for a script that names it there (Play's copy only)
// or from a script, for the running stage only: Lua hod.next_chapter(uuid), or nil for "back to the menus". The script counts
// over the file, its last word over the ones before. Chapters are named by UUID: a number is this PC's own business.
//
// The choice outlives the stage: the results page asks for it (Take) once the save is written. Only a clear leads on.
//
// This file: the choice, no game functions (tests/test_nextchapter.cpp).
#pragma once

#include <cstddef>
#include <optional>
#include <string>
#include <string_view>
#include <unordered_map>

#include "../ids/uuid.h"

namespace hod::nextchapter {

inline constexpr size_t kMaxFileBytes = 64u << 20;  // (a guard: the Mod Loader writes a line a stage)

// ---- how the next chapter starts: each choice is one word here
struct Rules {
  // Alone, from the results straight into the next chapter. False: to the Single Player page (equipment, items) with that chapter
  // chosen, and the player starts it.
  bool straight_on = true;
  // HP and MP are full, as at every stage start. False: as they were at the clear.
  bool full_hp = true;
  // Online, the host's game starts it by itself once everybody is back and ready. False: the host presses Start.
  bool online_by_itself = true;
};
inline constexpr Rules kRules{};

struct Next {
  ids::Uuid chapter{};
  bool again = false;   // the stage's own chapter
  bool operator==(const Next&) const = default;
};
struct Level {
  std::optional<Next> next;       // the chapter that follows
  std::optional<ids::Uuid> own;   // the level's own, when the game has no number for it
  bool operator==(const Level&) const = default;
};
using Table = std::unordered_map<std::string, Level>;   // by stage name

// The file's text into out (cleared first). False with the reason in *why (out empty) on any bad line.
bool Parse(std::string_view text, Table* out, std::string* why);

// A stage starts: what its level says (null: nothing). `asks`: a script may choose here (not in Survival). What an
// earlier stage left is gone.
void StageStart(const Level* level, bool asks);
// The stage was cleared. A stage that ends without this leads nowhere.
void Cleared();
// The stage is over: a script can't choose any more, the choice stays for the results page.
void StageEnd();

// The script's word for the running stage; null: back to the menus. False: Survival, or no stage. Any thread.
bool Ask(const ids::Uuid* follows);

// Whether a cleared stage leads on (Take would say yes).
bool Leads();

// The player's word on the results page: no next chapter, back to the menus.
void Stay();

// The results page is done: whether a cleared stage leads on, and where to. The choice is used up, whatever the answer.
bool Take(Next* follows);

}  // namespace hod::nextchapter
