// openhod: mod text by name, and a log of text ids with no string (T-recomp-fork-text-keys; HoD Map Editor
// docs/research/OPENHOD_TEXT_KEYS.md).
//
// The game's text lookup sub_825B3890 (manager r3, buffer r4, size r5, bank|group r6 (10 bits), category r7, index r8
// -> r3 0 found, 1 too long, 2 no such string, 3 no such file; the buffer gets NUL-terminated UTF-8, "" when not
// found) is where every text read ends: 823DC188 (into a caller's buffer), 825B3598 (into the manager's own) and the
// widget 82481CD0. OpenHoD ports it (gen_bh_hooks.py PORTED: the behaviour hub's item-name strings, 0xFFFF0000 | row,
// still run in front of it when a mod uses them):
//   - ids 0xFFFE0000 | n (bank 63, group 15, category 0x3E) are the mod text table's: row n's string in the game's
//     language, else its English one, else its first; a row the table doesn't have goes on to the game as before;
//   - every other id goes to the game's own lookup unchanged;
//   - an id the game answers with an error (1-3) is noted: logged once per run with its callers, and listed by the game
//     API's text.missing (the cause class of B-fork-gfx-page-help-magenta: nothing told which id had no string).
//
// The table: <HOD_FEATURE_DATA>\kinds\text_keys.txt (HoD Tools hodlib/textkeys.py fork_text), UTF-8:
//   textkeys 1
//   key <n> <mod uuid> <key>       n: 4 lowercase hex digits, the row (the Mod Loader keeps each key's n across starts)
//   text <n> <lang> <text>         lang en ja de fr es it; text escaped: \n newline, \\ backslash; 1-1023 bytes
// Every text line follows its row's key line. A file that can't be read or parsed is logged and ignored (no rows).
//
// Bank 63 is package 63's (and, aliased, 127's): a stock or mod package 63 with group 15 category 0x3E would be shadowed
// by a row the table has; no package has such a category (the Mod Loader's text-add / text-bank never write 0x3E).
#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace hod::textkeys {

inline constexpr uint32_t kBase = 0xFFFE0000u;  // bank 63 | group 15 | category 0x3E
inline constexpr uint32_t kRows = 0x10000;      // n 0..0xFFFF
inline constexpr size_t kMaxText = 1023;        // bytes of one string (as text-add's)
inline constexpr size_t kMaxKey = 64;
inline constexpr size_t kMaxFileBytes = 8u << 20;
inline constexpr size_t kMaxMissLogged = 256;   // distinct ids logged per run (the rest only counted)
inline constexpr size_t kMaxMissKept = 1024;    // distinct ids text.missing can list

enum Lang : int { kEn = 0, kJa, kDe, kFr, kEs, kIt, kLangs };
const char* LangName(int lang);
int LangOf(const std::string& name);       // -1: not one of the six
int LangOfXLanguage(uint32_t xlanguage);   // XGetLanguage's answer -> Lang (en for any other)

// The fork's own texts: ids kForkBase | n (bank 63, group 15, category 0x3D; no package has it, as 0x3E), answered by the
// lookup's port in the game's language with no table file. For the game's own menus (ports/sysmenu.h).
inline constexpr uint32_t kForkBase = 0xFFFD0000u;
// The custom palette page's (ports/palette_page_game.cpp; OPENHOD_CUSTOM_PALETTES.md section 3) follow the menu's two.
enum class ForkText : uint32_t {
  kReturnToTitle = 0, kQuitStage,
  kPaletteTitle, kPaletteCustom, kPaletteColors, kPaletteHue, kPaletteSaturation, kPaletteBrightness, kPaletteBeforeNow,
  kPaletteStartFrom, kPaletteColor, kPaletteName, kPaletteHint, kPaletteChange, kPaletteBack, kPaletteUndo,
  kPaletteReset, kPaletteShow, kPaletteSave, kPaletteDeleteAsk, kPaletteLeaveAsk,
  kPaletteEnter, kPaletteDelete, kPaletteSpace, kPaletteLetters, kPaletteDone,
  // the lobby's invite entries (ports/invite.h), in the game's message window
  kInviteRoomCode, kInviteRoom, kInviteRoomAndCode, kInviteCode, kInviteHomeCode, kInviteNotYet, kInviteHostHasIt, kInviteOffline,
  kPickUp,   // beside a thing that can be picked up (things/things.h)
  // the page after Co-op or Survival (ports/match_page.h)
  kJoinLobby, kHostLobby, kJoinLobbyHelp, kHostLobbyHelp, kOpenLobby, kOpenLobbyHelp,
  kCount
};
constexpr uint32_t ForkId(ForkText t) { return kForkBase | static_cast<uint32_t>(t); }
// A fork text in a language (lang out of range: English), for text drawn by host code.
const std::string& ForkString(ForkText t, int lang);

struct Row {
  bool used = false;
  std::string mod, key;   // the mod's UUID (lowercase) and the key
  std::string text[kLangs];
};

struct Table {
  std::vector<Row> rows;  // by n (size: the highest n + 1)
  size_t count = 0;       // rows used
  const Row* at(uint32_t n) const { return n < rows.size() && rows[n].used ? &rows[n] : nullptr; }
  // The row of mod + key; -1 when none. (mod compared without case)
  int find(const std::string& mod, const std::string& key) const;
  // Row n's string for lang: lang's, else English, else the first set; nullptr when the row has none.
  const std::string* text(uint32_t n, int lang) const;
};

// Parses the file's text into out (cleared first). False with the reason in why (out empty) on any bad line.
bool Parse(const char* text, size_t n, Table& out, char* why, size_t why_n);

// The table in use: read from the file once per process (first use; logged), or the test one.
const Table& Current();
void SetTableForTest(const Table* t);  // nullptr: the file again, read anew

// The id of mod + key; 0 when the table has no such row.
uint32_t IdOf(const std::string& mod, const std::string& key);
// Whether id is the id of one of the mod's own rows.
bool IsOf(const std::string& mod, uint32_t id);

// The answer for an id of the table's range (id & 0xFFFF0000 == kBase) or of the fork's own (kForkBase): writes the
// string (cut at a whole UTF-8 character to fit size - 1 bytes) into out and returns the game's code (0 found, 1 cut);
// -1 when there is no such row (the game is asked instead).
int Answer(uint32_t id, int lang, char* out, size_t size);

// The string of the first row (lowest n) whose key is key, whatever its mod, for lang (as Table::text); "" when none.
// (A boss room's bar label names a key without its mod: bossroom.h)
std::string TextOfKey(const std::string& key, int lang);

// ---- ids with no string

struct Miss {
  uint32_t id = 0;
  uint32_t code = 0;     // the game's answer (1 too long, 2 no such string, 3 no such file; others as given)
  uint32_t caller = 0;   // the return address into the lookup's caller (823DC188, 825B3598, 82481CD0)
  uint32_t caller2 = 0;  // that caller's own caller (0 when its frame could not be read)
  uint64_t count = 0;
};
// Notes a failed lookup. True when this is the id's first; *log_it then says whether to log it (the first
// kMaxMissLogged ids of the run).
bool NoteMiss(uint32_t id, uint32_t code, uint32_t caller, uint32_t caller2, bool* log_it);
std::vector<Miss> Misses();  // first seen first; at most kMaxMissKept
uint64_t MissesDropped();    // failed lookups of ids past kMaxMissKept
void ResetMissesForTest();

// The lookup's port, openhod_port_sub_825B3890, is in textkeys_game.cpp (the game build only).

}  // namespace hod::textkeys
