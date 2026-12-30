// openhod: chapters 33 and up, any number (T-recomp-fork-chapters-99, T-recomp-fork-nolimit-chapters;
// FORK_HEAP_AND_CHAPTERS_DESIGN.md §2, OPENHOD_NOLIMIT_CHAPTERS.md §3, OPENHOD_UUID_CONTENT.md §4.4).
//
// The game keeps five per-chapter arrays in its save model (game state + 4120), each sized for 32 chapters:
//   high score  s32[32][2] at +13020, chapter c difficulty d at 13020 + (c-1)*8 + d*4
//   best time   s32[32][2] at +13276, 13276 + (c-1)*8 + d*4
//   BGM keys    u32[3] per chapter, 13520 + c*12 + i*4 (chapter 1 at +13532)
//   BGM flags   u8[3] per chapter, 13913 + c*3 + i (chapter 1 at +13916)
//   cleared     u8[32][2] at +14012, 14012 + (c-1)*2 + d
// and its code bounds chapters by 32. A chapter above 32 would index into the next array.
//
// The change: the functions that bound chapters by 32 or index these arrays are ported without that bound (the
// generated code copied by make_ports.py with the listed changes only: chapters_gen.cpp). Every load and store of
// these arrays in them goes through the accessors below instead of the guest address: for chapters 1-32 (and an offset
// below an array, as the game would compute it for chapter 0) the accessor reads or writes exactly the game's byte; for
// every number above 32 it reads or writes this file's chapters section, which holds a record for each number that was
// written. So for chapters 1-32 the ports do what the game does, byte for byte, and no number above them reaches another
// field of the save (with a section of 33-99 chapter 102's best time went into the kill counts).
//
// The chapters section is host memory owned by this file (only the ported functions read it). It is saved in the save
// file's extension area (savefile.h) as the chunk CHUU: one entry per non-official chapter that has a UUID this run
// (chapters 12-32 too, so a chapter's records follow it if its number changes), plus the entries of chapters
// not installed this run, kept unchanged ("dormant"). A chapter with no UUID (the Mod Loader names chapters in
// hodmods\identity.txt) keeps its records for this run only above 32, and in the stock block at 12-32 as stock does.
// Entry (68 bytes, big-endian): uuid[16], hiscore s32[2], best s32[2], bgm u32[3], bgm flags u8[3], cleared u8[2],
// pad[3], music pack uuid[16] (kept for the Mod Loader's display; this build writes back what it read).
//
// At a load with an extension area, a non-official chapter 12-32 that has a UUID this run starts from the reset
// values (its stock bytes were the numbering of the run that wrote them) and then takes its CHUU entry. A stock save
// (no area) loads as stock: chapters 12-32 keep their stock bytes, those above start empty. A build whose section ended at
// 99 keeps the entries of higher chapters as dormant ones, so nothing in the file changed.
//
// With OHMT (save_meta.h: the save's own numbering; OPENHOD_UUID_CONTENT.md §4.3 step 7), the load first holds the
// stock record of every non-official chapter 12-32 whose old number OHMT names, by that UUID ("legacy"), and resets
// exactly those (a chapter OHMT doesn't name keeps its stock record, UUID this run or not, unless CHUU has an entry
// for its UUID, which lands there as without OHMT). After the readers
// (Finished), a legacy record whose UUID no CHUU entry had goes to the chapter's number this run when it has one and
// no CHUU entry took that number; otherwise it is kept as a dormant CHUU entry.
#pragma once

#include <array>
#include <cstdint>
#include <vector>

namespace hod::chapters {

inline constexpr uint32_t kStock = 32;  // the game's arrays
// The ported bound: no limit of the game or of this file, only the last number whose offsets (chapter * 12 past the arrays'
// first bytes) stay far inside 32 bits, so that each names its own chapter.
inline constexpr uint32_t kMax = 0xFFFFFF;
inline constexpr uint32_t kFirstMod = 12;  // chapters 1-11 are official (the registry's table decides)

enum class Field : uint8_t { HiScore, Best, Bgm, BgmFlag, Cleared };

struct Record {
  int32_t hiscore[2];
  int32_t best[2];
  uint32_t bgm[3];
  uint8_t bgm_flags[3];
  uint8_t cleared[2];
  bool operator==(const Record&) const = default;
};
// The game's reset values (sub_82224608): high score -1, best time 600000, the rest 0.
Record Defaults();

// The model offsets of the five arrays' first bytes (chapter 1; BGM: chapter 0).
inline constexpr uint32_t kHiScore = 13020, kBest = 13276, kBgm = 13520, kBgmFlags = 13913, kCleared = 14012;

// Where a game-computed offset lands: the chapter, the element in it, and whether it is in the chapters section
// (above 32). False: the game's own byte (model + off).
bool Locate(Field f, uint32_t off, uint32_t* chapter, uint32_t* element);

// The accessors the ports use in place of the game's loads and stores of the five arrays. `model` is the save model
// address the game's code used, `off` the offset it computed from it.
uint32_t Load32(uint8_t* base, uint32_t model, Field f, uint32_t off);
void Store32(uint8_t* base, uint32_t model, Field f, uint32_t off, uint32_t v);
uint8_t Load8(uint8_t* base, uint32_t model, Field f, uint32_t off);
void Store8(uint8_t* base, uint32_t model, Field f, uint32_t off, uint8_t v);

// The BGM picks menu's "changed?" copy (sub_823EF8F0 takes it when the menu opens, sub_823F2C08 compares on exit to
// ask whether to save). The menu object keeps chapters 1-32's keys at +336 as the game does; the others' copy is here
// (one menu exists at a time: chapter select makes it at one site).
void MenuSnapshot();
bool MenuChanged();

// The menu's rows, two bytes each in its vector: {number, track 0-2}. A number past 255 has its upper bits in the track byte's
// free six (up to 16383: the map pictures of so many chapters are past the game's whole address space).
uint8_t MenuTrackByte(uint32_t chapter, uint32_t track);
uint32_t MenuNumber(uint8_t* base, uint32_t row);
uint32_t MenuTrack(uint8_t* base, uint32_t row);

// A chapter's records wherever they are (1-32: the save model at `model`; above: the section).
Record Get(uint8_t* base, uint32_t model, uint32_t c);
void Set(uint8_t* base, uint32_t model, uint32_t c, const Record& r);

// The CHUU chunk (codec, for the tests and the converter's vectors).
inline constexpr uint32_t kEntrySize = 68;
struct Entry {
  std::array<uint8_t, 16> uuid{};
  Record rec{};
  std::array<uint8_t, 16> music{};
};
std::vector<uint8_t> EncodeEntries(const std::vector<Entry>& e);
bool DecodeEntries(const std::vector<uint8_t>& data, std::vector<Entry>* out);

// The chunk's reader, writer and Loaded hook (registered with savefile at start-up; tests call them directly).
bool ReadChunk(const std::vector<uint8_t>& data, uint8_t* base, uint32_t model);
std::vector<uint8_t> WriteChunk(uint8_t* base, uint32_t model);
// `numbered`: the area has OHMT (save_meta.h); its numbering is read through savemeta::OldUuid.
void OnLoaded(bool area, uint8_t* base, uint32_t model, bool numbered = false);
// After every reader: the legacy records OnLoaded held (OHMT only).
void OnFinished(uint8_t* base, uint32_t model);

// Entries kept unchanged because their chapter is not installed this run.
size_t DormantCount();
// The highest chapter number installed this run or with a record in the section (0: none above 32).
uint32_t Highest();
// Tests: the section back to its reset values, no dormant entries.
void ResetForTest();

}  // namespace hod::chapters
