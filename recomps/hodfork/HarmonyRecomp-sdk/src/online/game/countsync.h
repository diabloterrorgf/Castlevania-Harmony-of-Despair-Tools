// OpenHoD online: one enemy count for every PC of a mod chapter's stage (T-recomp-fork-enemy-list-past-500).
//
// Enemies are made in the stage file's order and numbered as they are made, so every PC has to refuse the same ones. What a
// PC can hold depends on its own memory. So the PCs settle one number before the first enemy is made: each tells the host
// what it can hold, the host answers with the lowest. The rules and the wire; countsync_game.cpp runs them on the game.
//
// - The stage manager asks every frame whether the stage's files are loaded (sub_825935E8). Its yes waits for Step's kGo.
// - The host is the game's (who opened the room and sent the stage's seed), which is not always the mesh's host.
// - A guest says LOADING while its files load and OFFER once they are there, each again every kSayEvery, until COUNT comes.
//   The host says HOLD until it decides, then COUNT to everyone who made an offer, and COUNT again to a later OFFER.
// - Nobody is out for a slow load, however long it takes. A load that stands still is one: a PC whose files get no further
//   for kStall leaves the game by itself (Progress), so one that speaks is one that gets on, and is worth the wait.
// - The host waits for the players that were in the game at the stage's start, and for anyone who speaks for this stage. It
//   stops waiting for one that left or that said nothing for kSilence. One that is still in the game without an offer then
//   is out: GONE, at once and again whenever it speaks.
// - The number is the lowest offer. An offer below the floor (what the stage's bosses and gate enemies take, needed.h), or
//   one of another stage file (the digest), does not lower it: that PC can't play this stage and leaves the game.
// - A guest leaves when its own offer is below the number it is told, on GONE, when the host left the game, when the host
//   says nothing for kSilence, or when it still only says HOLD kHoldCap after this PC's files were there. Two builds of one
//   release can meet (joining compares the release, not the commit), and a host without kStall says HOLD for ever if its own
//   load hangs. Out of the session (the link is gone, or there is no game any more) there is nobody to agree
//   with: kGo with the own number.
// - After the load the game's host waits for a word from every player, for ever. Ready puts an end to that wait: one that
//   is not ready kReadyCap after the host is out too, and a guest leaves when the host's word does not come.
//   So every path ends: no PC waits on the loading screen without end for another one.
// - Every message names the stage by its seed (the host's, new at each start); the newest of each sender is kept whatever
//   this PC does, so a faster PC may speak first.
//
// Wire (side.h kind kKind, the reliable lane; little-endian): u8 version, u8 what, u32 seed; OFFER and COUNT then u32 count,
// u32 floor, u32 digest.
//
// Pure (unit-tested by src/online/tests/test_countsync.cpp). Not thread-safe: countsync_game.cpp locks it.
#pragma once

#include <cstddef>
#include <cstdint>
#include <map>
#include <set>
#include <string_view>
#include <vector>

namespace online::game::countsync {

inline constexpr uint8_t kKind = 9;      // (2 clock, 3-4 reliable types, 5-6 chapters and ids, 7 run-time spawns, 8 Quit Stage)
inline constexpr uint8_t kVersion = 1;
// Milliseconds
inline constexpr uint64_t kSayEvery = 2000;
inline constexpr uint64_t kSilence = 60'000;
inline constexpr uint64_t kStall = 120'000;     // without one more file: the load stands still
inline constexpr uint64_t kLongFrame = 1'000;   // what one frame adds to that at most: a long frame is work, not a wait
inline constexpr uint64_t kHoldCap = 1'800'000;  // a guest with its files there, for the host's number: past any real load
inline constexpr uint64_t kReadyCap = 180'000;  // the host's, for the others' enemies to be made; a guest's is kSilence longer

enum class What : uint8_t { kLoading = 1, kOffer, kHold, kCount, kGone };

// What a PC says about its stage
struct Stage {
  uint32_t count = 0;   // OFFER: the list entries this PC can hold; COUNT: the number for all
  uint32_t floor = 0;   // the entries the stage's needed enemies take
  uint32_t digest = 0;  // the stage file's enemies, in order
};
struct Msg {
  What what = What::kLoading;
  uint32_t seed = 0;
  Stage stage;  // kOffer, kCount
};
std::vector<uint8_t> Encode(const Msg& m);
bool Decode(const uint8_t* data, size_t size, Msg* out);  // false: not one of ours

// The kits' switches (countsync_game.cpp): "<host|guest>[@<n>]=<number|mute>", for the PC of that role in the game's room; with
// @n only for the game with that instance number (HOD_INSTANCE, 1 without one). Anything else: off.
struct TestRule {
  bool on = false, host = false, mute = false;
  uint32_t number = 0;
};
TestRule ParseTest(std::string_view text, std::string_view instance);

// The session as this PC sees it now
struct View {
  bool in_session = false;          // the mesh is up, and the game has a session or was not seen with one yet
  bool known = false;               // the rest could be read
  bool host = false;                // this PC is the game's host
  uint32_t host_addr = 0;           // the game's host's address (a guest's only)
  std::vector<uint32_t> others;     // the other players of the game whose PCs are connected
};

struct Out {
  uint32_t to = 0;
  Msg msg;
};

enum class Verdict : uint8_t {
  kWait,
  kGo,     // Result::count is the number
  kLeave,  // this PC can't play the stage with the others: leave the game, with Result::why; then count is its own number
};
enum class Why : uint8_t {
  kNone,
  kAlone,      // nobody to agree with
  kAgreed,
  kTooSmall,   // less room than the number, or than the stage's bosses need
  kDiffers,    // another stage file than the host's
  kNoAnswer,   // the host said nothing in time, or its host is not known
  kHostLeft,
  kGone,       // the host stopped waiting for this PC
  kStalled,    // this PC's own files stopped loading
};
struct Result {
  Verdict verdict = Verdict::kWait;
  Why why = Why::kNone;
  uint32_t count = 0;
};

class Sync {
 public:
  // A new launch, or online stopped: everything is forgotten
  void Clear();
  // The stage is over: the next one starts anew, whatever its seed. What the others said is kept (they may be ahead).
  void StageOver();
  // A message, at any time. True: send *answer back to it (this PC is the host and has decided this stage already).
  bool Take(uint32_t from, const Msg& m, uint64_t now, Out* answer);
  // Each frame while the stage `seed` loads; own: null until its files are there; files: any number that changes when one
  // more of them is. After a kGo or kLeave the same answer comes again (a kLeave's count once the files are there; its why
  // becomes kStalled when they stop coming after it).
  Result Step(uint32_t seed, const View& v, const Stage* own, uint64_t files, uint64_t now, std::vector<Out>* out);
  // After the load, each frame the game waits for the players' word. not_ready: the host's, those it still waits for.
  // Returns those that are out now (the host's), with GONE once for them in *out; *leave: why a guest has to go (kNone: it has not).
  std::vector<uint32_t> Ready(const View& v, const std::vector<uint32_t>& not_ready, uint64_t now, std::vector<Out>* out,
                              Why* leave);
  // A guest's, after its kGo: the host has stopped waiting for this PC, and plays without it. Asked on every frame, as the
  // host's go can end the game's own wait before Ready is asked again.
  bool ToldGone() const;
  // For the log: how many PCs the host waits for now
  size_t Waiting() const { return waiting_; }

 private:
  struct Heard {
    uint32_t seed = 0;
    uint64_t at = 0;
    bool offered = false, count = false, gone = false;
    Stage stage;
  };
  Result End(Verdict v, Why w, uint32_t count);
  Result Host(const View& v, const Stage* own, uint64_t now, std::vector<Out>* out);
  Result Guest(const View& v, const Stage* own, uint64_t now, std::vector<Out>* out);
  bool DueToSay(uint64_t now);
  bool StandsStill(uint64_t files, uint64_t now);

  std::map<uint32_t, Heard> heard_;   // by sender
  bool running_ = false;
  uint32_t seed_ = 0;
  uint64_t began_ = 0, loaded_at_ = 0, said_at_ = 0;
  uint64_t files_ = 0, looked_at_ = 0, still_ = 0;  // StandsStill: the last mark, when, and for how long it is the same
  uint64_t ready_at_ = 0;
  bool loaded_ = false, said_ = false, have_role_ = false, waits_ready_ = false;
  bool host_ = false;                 // the roles as the stage began
  uint32_t host_addr_ = 0;
  std::set<uint32_t> gone_;           // the host's: out of this stage
  std::map<uint32_t, bool> set_;      // the host's: who plays this stage (false: not in the game now)
  size_t waiting_ = 0;
  Result result_;
  bool decided_ = false;              // the host sent COUNT
  Stage decision_;
};

}  // namespace online::game::countsync
