// OpenHoD: what is done around the game's build of the character table (OPENHOD_UUID_CONTENT.md §4c.1-§4c.2, §4c.7),
// apart from the game's hooks: chars_game.cpp calls this from its hook of sub_8245BFA8, and the tests call it where a
// test needs the table as the game has it (test_char_rows, test_chars_unlimited, test_char_select).
//
// It also owns what the roster's state needs at a new launch of the title. The SDK's "Restart" starts the title again in
// the same process with new guest memory: every guest address kept from before is wrong then, and the save has not been
// read yet. NewLaunch forgets all of it. A character keeps its run id (Roster), so ids other modules kept stay right.
//
// No SDK headers: unit-tested natively (src/hod/tests/test_char_rows.cpp).
#pragma once

#include <cstdint>
#include <functional>
#include <string>
#include <vector>

#include "../ids/uuid.h"
#include "current.h"

namespace hod::chars::build {

using ids::Uuid;

// ---- the characters' row blocks (rowblocks.h) ----
//
// One block per character (by UUID), given at the first build it is in and kept until the next launch: game code may
// hold an address into it across frames. The memory comes from the runtime's system heap, outside the title's own budget;
// that heap commits whole 4 KiB pages, so blocks are taken kBlocksPerChunk at a time: 64 x 320 bytes = 5 pages.
inline constexpr uint32_t kBlockStride = 320;
inline constexpr uint32_t kBlocksPerChunk = 64;

// Guest memory for `bytes` bytes (0: no room). It need not be zeroed.
using GuestAlloc = std::function<uint32_t(uint32_t bytes)>;

// A non-official record the build made: the unique build id it was given (chars.h kBuildIdFirst), its def file's own id,
// its character (nil: no package declares it), the package it is from (0: not known) and its def file.
struct Record {
  uint32_t id = 0, def_id = 0;
  Uuid uuid;
  uint32_t package = 0;
  std::string path;
};
// Whether a record gets a build id: every one but the game's own characters and an undeclared record with one of the
// Mod Loader's old seats (12-15, which have rows of their own in the save). So a def's placeholder id, which has no rows
// and no block, never reaches Character Select, and never the save (B-fork-char-undeclared-id32).
inline bool GetsBuildId(uint32_t def_id, bool declared) {
  return !IsOfficialId(def_id) && (declared || def_id < kSeatFirst || def_id > kSeatLast);
}
struct Result {
  std::vector<Uuid> tag_clash;  // refused: the name tag of an earlier character (modules.h)
  uint32_t no_block = 0;        // refused: no guest memory for their rows
  std::vector<Record> undeclared;  // refused: no package declares them, so nothing says which character they are
  struct Twice {
    Record used, left_out;
  };
  std::vector<Twice> twice;     // refused: a second record for a character that has one already
};

// What the player is told about the refused ones: one text for all with no declaration, one for each pair of packages that
// hold the same characters. mod(package): the mod's title; name(uuid): the character's name. lang: texts.h.
// short_list: a mod with many such files names the first few and how many more (the player's text).
std::vector<std::string> RefusedTexts(const Result& res, int lang, bool short_list, const std::function<std::string(uint32_t)>& mod,
                                      const std::function<std::string(const Uuid&)>& name);

// (game thread) Before the stock build, and after it: `made` in the order the records were made. The refused ones are
// out of the table, every other one has its run id and its row block, the rows are in the blocks, the selected
// character a load was waiting for is set and the local player's position follows.
void Before(uint8_t* base);
Result After(uint8_t* base, const std::vector<Record>& made, const GuestAlloc& alloc);

// The title starts (game thread not running yet): nothing of an earlier launch's guest memory or save is left. Nothing to
// do at the first one.
void NewLaunch();

}  // namespace hod::chars::build
