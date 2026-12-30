// openhod: the save file's extension area (FORK_HEAP_AND_CHAPTERS_DESIGN.md §2.2, OPENHOD_UUID_CONTENT.md §4.1).
//
// savedata.dat is the game's save model byte for byte: 15,104 bytes (0x3B00), big-endian, no header or checksum. An
// OpenHoD save is those bytes followed by one extension area:
//   area header (12 bytes): magic 'OHSV' u32, area version u16, chunk count u16, area length u32 (the whole area,
//     this header included);
//   then each chunk: tag u32, chunk version u16, flags u16, data length u32, data.
// All big-endian, as the save. Flag bit 0 "required": a build that doesn't know a required chunk refuses the save.
//
// The ported load (sub_8259CF98) reads the stock block as the game does, then this file reads the rest of the same
// open file and runs each known chunk's reader. A chunk whose tag no reader knows is kept as it is and written back
// unchanged, so an older OpenHoD never drops a newer build's data. The ported write (sub_8259CC08) writes the stock
// block as the game does, then the area: each registered writer's chunk, then the kept unknown chunks.
//
// A refused save (a required chunk no reader knows, a reader that refuses, a malformed area, a read error in the area):
// the stock block stays loaded as the game read it, no further chunk is applied (a reader that refuses may already
// have applied part of its own and the chunks before it), and this run never writes the save file
// (each write is skipped with a log line and reported to the game as done), so the file on disk keeps the newer data.
// Refused() tells the tools, and the player gets a notice (SetDisk).
// A malformed area is damage, not newer data (a newer area version is told apart first): the whole file is first
// written beside the save as savedata.dat.damaged-<time>, then the load goes on as for a stock save and the run saves
// again. Only when that copy can't be made is the save refused.
//
// The write never touches the good file: the game writes savedata.dat.new (TempName), which is flushed and renamed over
// savedata.dat only when every write to it succeeded (FinishWrite). A crash, a power cut or a full disk leaves the
// last good save as it was; a left-over .new is never read and the next write replaces it. The game also asked for its
// save folder to be deleted and made again before each write (XamContentCreate, create always): it is opened instead
// (ContentFlags). A write that fails is still reported to the game as done, as the game itself does (its save pages
// repeat a failed write, or their message, until one works); the player gets a notice, the mods' stores keep
// their changes for the next write (WriteFailed), and the next save writes again.
// A second game, or a tool, may have written savedata.dat since this run read or wrote it: that file is first kept
// beside it as savedata.dat.other-<time> (one name a run, holding the newest such file) and the player is told; when no
// copy can be made, the write counts as failed and the file stays as it is.
// A load that can't open or read a save that is there ends with kLoadError: the title says the storage device is not
// available and goes back to Press Start, where the game went on with an empty save and wrote it over the real one.
//
// Chunks are registered by the modules that own them (hod::savefile::Register). Readers run in a fixed order, the
// order of OPENHOD_UUID_CONTENT.md §4.3 (OHMT first), whatever order the modules registered in; any other tag runs
// after those, in registration order. A stock save (no area) runs no reader; every module's Loaded hook is told so. One
// of the old game with mods' things in it gets its chunks from the numbers kept beside it (SetOldSaveReader).
#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

struct PPCContext;

namespace hod::savefile {

inline constexpr uint32_t kStockSize = 15104;  // 0x3B00: the game's save model, the whole stock file
inline constexpr uint32_t kHeaderSize = 12;
inline constexpr uint32_t kChunkHeaderSize = 12;
inline constexpr uint16_t kAreaVersion = 1;
inline constexpr uint16_t kFlagRequired = 1;
inline constexpr uint32_t kMaxArea = 64u << 20;  // a longer area is malformed

constexpr uint32_t Tag(const char (&s)[5]) {
  return (uint32_t(uint8_t(s[0])) << 24) | (uint32_t(uint8_t(s[1])) << 16) | (uint32_t(uint8_t(s[2])) << 8) |
         uint32_t(uint8_t(s[3]));
}
inline constexpr uint32_t kMagic = Tag("OHSV");
std::string TagText(uint32_t tag);

struct Chunk {
  uint32_t tag = 0;
  uint16_t version = 0;
  uint16_t flags = 0;
  std::vector<uint8_t> data;
};

struct Area {
  uint16_t version = kAreaVersion;
  std::vector<Chunk> chunks;
};

// The codec. Parse checks the magic, the area version (a newer area version is refused), the area length against
// `n` and every chunk's length; `why` says what was wrong.
bool Parse(const uint8_t* p, size_t n, Area* out, std::string* why);
std::vector<uint8_t> Serialize(const Area& a);

// A chunk's reader: false refuses the save. Its writer: false leaves the chunk out of this write. Loaded runs after
// every load (area: the file had an OHSV area; false for a stock save and after the game's reset of the model), before
// the readers, so a module starts from its empty state; it may be null.
using Reader = bool (*)(const Chunk& c, uint8_t* base);
using Writer = bool (*)(Chunk* out, uint8_t* base);
using Loaded = void (*)(bool area, uint8_t* base);
// Finished runs after every reader of the load has run (area: as Loaded; also after Loaded(false) for a stock save
// and after the game's reset), for a module whose last step needs the others' chunks read (the Compendium's legacy
// slots after OHMT); it may be null. Not run when the load is refused.
using Finished = void (*)(bool area, uint8_t* base);

// Registers a chunk (once per tag: a second registration of a tag is refused and logged). `version` and `required`
// are what the writer's chunk is stamped with (a writer that can still write an older layout names it in out->version,
// so an older build reads the save); a chunk of the tag at a newer version (or 0) refuses the file (the
// reader gets the chunk's version, so one that reads several layouts registers the newest).
void Register(uint32_t tag, uint16_t version, bool required, Reader r, Writer w, Loaded loaded = nullptr,
              Finished finished = nullptr);

// An early reader, for a chunk whose data the other modules' Loaded hooks need (OHMT's numbering: save_meta.h). It
// runs with c = nullptr at the start of every load, at the game's reset, when a load is refused and in ResetForTest (the
// module forgets the last load's data); and, when the area holds a chunk of the tag (after the required and version
// checks, before any Loaded hook), once more with that chunk. False refuses the save, as a reader's false does. The tag
// is registered with Register as well (its reader, writer and version). One per tag; it may not call this file.
using Early = bool (*)(const Chunk* c);
void RegisterEarly(uint32_t tag, Early e);

// Whether the last load's area held a chunk with this tag (false after a stock load, a reset or a refusal). For
// readers and Finished hooks (no lock taken), and the game thread after a load.
bool Has(uint32_t tag);

// The save model the load or write in progress works on (game state + 4120), for readers and writers.
uint32_t Model();

// The ported load's step, right after the game's ReadFile of the stock block (handle: the open save file; ok: that
// ReadFile succeeded). Reads the rest of the file through the game's ReadFile, parses it and runs the readers.
void AfterStockRead(PPCContext& ctx, uint8_t* base, uint32_t handle, uint32_t model, bool ok);
// The ported write's steps: PrepareWrite builds the area and returns its length (the free-space check and the write
// use 15,104 + it); WriteArea writes it after the stock block through the game's WriteFile. False: a write failed.
// An area whose only chunk is OHMT is not written (the numbering of a stock block that no chunk refers to: the file
// stays a stock save, as with no chunk at all), unless OHMT's writer called KeepAlone (it alone names the selected
// character).
uint32_t PrepareWrite(uint8_t* base, uint32_t model);
bool WriteArea(PPCContext& ctx, uint8_t* base, uint32_t handle);
// Called by a chunk's writer (under this file's lock, as Model): the area is written even if OHMT is its only chunk.
void KeepAlone();
// The game's WriteFile of the stock block, run in its place (the registers as the game set them for it: r3 handle, r4
// the model, r5 15,104, r6 the count's address, r7 0; r3 on return: 0 when a write failed). The file's selected
// character byte (model +0x32C8) is FileSelected's; every other byte is the model's. The model itself is not changed:
// other threads read it, and its byte is what keeps the wide value (chars/current.h GetWideByte).
void WriteStock(PPCContext& ctx, uint8_t* base);
// The selected character's byte for the file (OPENHOD_UUID_CONTENT.md §4c.3 item 5): an official id; 12-15 only while a
// record with that id is in the table (a Mod Loader seat no package declares: its id is its only name); else 1 (a
// mod character: OHMT holds its UUID; a run id never reaches the file). Asked first: the seat a load is waiting for
// (SetWaitingSeat), as the game has put 0 in the model's byte when it found no table.
uint8_t FileSelected(uint8_t* base, uint32_t model);
// The seat (12-15) an old save selected and the table's build has not answered yet, or 0 (chars/rows_save.cpp sets it).
using WaitingSeatFn = uint32_t (*)();
void SetWaitingSeat(WaitingSeatFn fn);
// What HoD Tools keeps with a save of the old game (SetOldSaveReader).
struct Beside {  // the files' text (empty: not there, or not readable)
  std::string numbers;            // numbers.json
  bool numbers_held = false;      // it is there and can't be read
  std::string characters;         // characters.json: who sat where when the old game saved, after a swap in its character select
  bool characters_newer = false;  // than numbers.json
  bool characters_held = false;   // it is there and can't be read
};
// What the save needs of the disk and the screen (savefile_game.cpp gives them; tests give fakes). Paths are the
// game's ("save:\\savedata.dat"). Unset: the write goes straight into savedata.dat, a malformed area refuses the save.
struct Disk {
  bool (*publish)(const std::string& from, const std::string& to, std::string* why);  // flush, then rename over `to`
  void (*discard)(const std::string& path);                                           // delete, if it is there
  bool (*keep)(const std::string& path, const std::vector<uint8_t>& bytes, std::string* why);  // a new file
  void (*notice)(const std::string& text);                                            // to the player
  bool (*exists)(const std::string& path);
  bool (*packed)();  // the save folder is one package file (a console's save put there): it can't be written into
  // The save's bytes as they are on the disk now: 1 read, 0 not there (or not to be compared), -1 there but not readable.
  int (*current)(std::vector<uint8_t>* bytes);
  void (*beside)(Beside* out);
  // A copy of an old save (and its numbers) outside the save folder, which the old game empties at each of its saves: made before
  // the first write over it. where: the folder, for the player.
  bool (*keep_old)(const std::vector<uint8_t>& bytes, const std::string& numbers, std::string* where, std::string* why);
};
void SetDisk(const Disk& d);
// While it lives, r3 (the name the game opens for its write) is the temporary file's name, on the guest stack.
class TempName {
 public:
  TempName(PPCContext& ctx, uint8_t* base);
  ~TempName();
 private:
  PPCContext& ctx_;
  uint64_t old_sp_;
};
// The write's file is closed (`ok`: every write to it succeeded) or was never opened (ok = false): put in place, or
// thrown away with a log line and a notice. False: the save on disk is still the one before.
bool FinishWrite(uint8_t* base, bool ok);
// The last write's FinishWrite was false.
bool WriteFailed();
// The write's XamContentCreate flags: 20 (open, or make it when it is not there), or the game's 18 (delete it and make
// it again) for a package file, or with no disk side.
uint32_t ContentFlags();
// The save file is there (asked when the load could not open it).
bool Unreadable(uint8_t* base);
inline constexpr uint32_t kLoadError = 1117;  // ERROR_IO_DEVICE: any code but 0, 18 and 1392, which ask to start anew

// A file with no area, asked before any hook runs (save_record.h: a save of the old game holds mods' things by the numbers
// of the install that wrote it). stock: its 15,104 bytes; beside: what HoD Tools keeps with it. kPlain: a stock save as before. kNumbered: *out's chunks are read as if they had been in the file.
// kUnsure (and *why): the save is refused, its file untouched. One reader; null: every such file is plain.
enum class OldSave : uint8_t { kPlain, kNumbered, kUnsure };
using OldSaveReader = OldSave (*)(const uint8_t* stock, const Beside& beside, Area* out, std::string* why);
void SetOldSaveReader(OldSaveReader fn);

// The game reset its save model (a new save): every module's Loaded(false).
void AfterReset(uint8_t* base, uint32_t model);

// This run refused the save file (sticky for the run): the write is skipped (the write port calls SkippedWrite, which
// logs the first times). Readers and writers run under this file's lock: they must not call these.
bool Refused();
std::string RefusedWhy();
void SkippedWrite();

// The title starts again in this process (the SDK's "Restart"; nothing to do at the first start): the last load is
// forgotten, not the registrations. A refusal too: this launch reads the file itself, and refuses it again if it must.
void NewLaunch();
// Tests: the same.
void ResetForTest();

}  // namespace hod::savefile
