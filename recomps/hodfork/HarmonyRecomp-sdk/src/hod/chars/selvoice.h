// OpenHoD: the voice Character Select plays for a mod character (HoD Tools docs/research/OPENHOD_UUID_CONTENT.md §4c;
// row T-recomp-fork-mod-select-voice). The game's select voice sub_823DC320(character id) knows ids 1-9 only. A mod
// character's is declared in its package's mod.json ("select_voice", ids/registry.h SelectVoiceDecl): a small sound bank
// and its cue names. A character whose behaviour script has a select voice of its own keeps the script's.
//
// A cue of a bank that isn't loaded yet is silent, and the banks of all characters are not loaded at once. So (one Tick
// per frame, on every screen):
//   - the bank of the character under the cursor is loaded once the cursor has rested a moment;
//   - a confirm is remembered, and its cue plays as soon as its bank is ready (dropped after kGiveUpMs);
//   - banks stay loaded until the select is closed: the game's sound lists grow (ports/soundlists.h), so there is no count.
//     Only when the loader refuses one (no memory) are all of ours unloaded first.
// The banks are in the game's sound group 3 [code]: its only stock bank is the trial version's "buy the game" voice
// (VX_TRIAL_Voice, id 200), never loaded by the full game, and the stage's end unloads the group with the stage's own
// voices. An unload waits until no voice plays: the loader would otherwise stop every sound, music too, after 100 passes.
//
// No SDK headers: unit-tested natively (src/hod/tests/test_selvoice.cpp). The guest side is selvoice_game.cpp.
#pragma once

#include <cstdint>
#include <string>
#include <vector>

namespace hod::chars::selvoice {

struct Bank {
  uint32_t package = 0;  // packageNN.dat's number
  std::string name;      // the file name without .xsb / .xwb
  friend bool operator==(const Bank& a, const Bank& b) { return a.package == b.package && a.name == b.name; }
};

inline constexpr uint64_t kRestMs = 150;        // the cursor rests this long before a bank is loaded for it
inline constexpr uint64_t kGiveUpMs = 3000;     // a confirm older than this is dropped
inline constexpr uint64_t kLoadMs = 10000;      // a bank not loaded by then counts as failed (until the next unload)
inline constexpr uint64_t kPlayStartMs = 500;   // a voice played this recently may not show as playing yet
inline constexpr uint64_t kCloseMs = 1000;      // the select closed for this long: the banks go

// The game's sound loader as this module needs it.
struct Game {
  virtual ~Game() = default;
  // "<mount>:\data\sound\<name>"; empty: the package is not mounted.
  virtual std::string Path(const Bank& b) = 0;
  virtual bool Queue(uint32_t kind, const std::string& path) = 0;  // kind 1 .xsb, 2 .xwb (path with it); false: no memory
  virtual void Kick() = 0;                                         // the loader starts on what was queued
  virtual bool Unload() = 0;                                       // every bank of the group, kicked; false: no room
  virtual bool Loaded(const std::string& path) = 0;                // (without its extension) both files are in the lists
  virtual bool Idle() = 0;                                         // the loader has nothing queued or under way
  virtual bool VoicePlaying() = 0;
  virtual void Play(const std::string& cue) = 0;
  virtual void Log(const std::string& line) = 0;
};

class Player {
 public:
  // A character was confirmed: its cue plays once the bank is ready. A newer confirm replaces an older one.
  void Confirm(const Bank& b, const std::string& cue, uint64_t now);
  // cursor: the bank of the character under the cursor (nullptr: none, or no voice).
  void Tick(Game& g, bool select_open, const Bank* cursor, uint64_t now);
  // A stage runs: nothing is played or loaded, and the stage's end unloads the group.
  void Forget();
  bool Busy() const { return pending_ || !slots_.empty() || unload_; }
  size_t Count() const { return slots_.size(); }

 private:
  struct Slot {
    Bank bank;
    std::string path;
    uint32_t queued = 0;  // bit 0 the .xsb, bit 1 the .xwb
    bool ready = false, failed = false;
    uint64_t since = 0;
  };
  Slot* Find(const Bank& b);
  Slot* Want(Game& g, const Bank& b, uint64_t now);
  void Refresh(Game& g, uint64_t now);
  bool TryUnload(Game& g, uint64_t now);

  std::vector<Slot> slots_;
  bool unload_ = false;  // an unload is due: nothing is loaded or played before it was made
  bool pending_ = false;
  Bank pending_bank_;
  std::string pending_cue_;
  uint64_t pending_since_ = 0;
  bool resting_ = false;
  Bank rest_bank_;
  uint64_t rest_since_ = 0;
  bool played_ = false;
  uint64_t played_at_ = 0;
  uint64_t used_at_ = 0;  // the select was open, or a confirm waited
};

}  // namespace hod::chars::selvoice
