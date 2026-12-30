// OpenHoD direct play (HoD Map Editor docs/research/OPENHOD_DIRECT_PLAY_RE.md; row T-recomp-fork-direct-play;
// user 2026-12-13: "Build functions that let things like the Level Editor immediately jump into loading a chapter
// without needing to go through the main menu").
//
// A play request (chapter, character, difficulty) is posted once (the launch request on the command line, or the game
// API's stage.play / stage.restart / stage.reload) and taken by the game's own boot and menu state machines, which
// have a direct-play entry in play_game.cpp:
//   - the boot sequencer's enter (sub_8247F370): no logos, the title at once;
//   - the title's update (sub_824802F8): its "Start pressed" branch for player 1, without a press;
//   - the sequencer's child done (sub_8247F3D8): after the title, the Single Player scene (3) with the book opening on
//     the stage start page (34) instead of the main menu (scene 2, page 39);
//   - the main menu page's handler (sub_8243DEE8): its Single Player row's action, without a press;
//   - the Single Player page's handler (sub_8243CE40): the lobby (ApplyLobby), then its "Start the Game" row's action;
//   - the Single Player controller (sub_8247F938): the stage task it makes on page 34 is the request's start.
// In a stage, stage.restart / stage.reload end the stage through the game's own end path first (play_game.cpp).
//
// This file is the part without the game (validation, resolving a chapter and a character against the game's lists,
// the request's life), tested offline by src/hod/tests/test_play.cpp.
#pragma once

#include <cstdint>
#include <functional>
#include <string>
#include <vector>

namespace hod::play {

// What a request asks for.
struct Request {
  std::string chapter;     // a chapter number ("32"), a stage name ("stage31_99") or a chapter UUID; "" (restart): keep
  std::string character;   // a character id ("1") or a character UUID; "": keep the lobby's (the title's default)
  int difficulty = -1;     // 0 normal, 1 hard; -1: keep
  enum class Kind : uint8_t { kPlay, kRestart, kReload } kind = Kind::kPlay;
  bool launch = false;     // from the command line (the boot's logos are skipped for it)
};

// Where a request is.
enum class Phase : uint8_t {
  kNone,      // none posted yet
  kPending,   // posted, waiting for a screen that can take it
  kEnding,    // restart / reload: the stage is ending through its own end path
  kMenu,      // the main menu's Single Player action ran; the Single Player page takes it next
  kStarting,  // the lobby is set and the stage start page is opening
  kStarted,   // the stage task was made (the request is done)
  kRefused,   // not taken: detail says why (the game went on as it was)
};
const char* PhaseWord(Phase p);

struct Status {
  uint64_t serial = 0;   // the request's number (1, 2, ...); 0: none
  Phase phase = Phase::kNone;
  Request request;
  std::string detail;    // refused: why; started: what started ("chapter 32 (stage31_99) position 33, character 1")
  uint64_t posted_ms = 0;   // NowMs() at Post
  uint64_t seen_ms = 0;     // RefuseStale's last look
  uint64_t idle_ms = 0;     // the time waited with no stage loading (RefuseStale, StageLoads)
  uint32_t waits = 0;       // Patience's count for this request
};

// ---- the request's life (any thread). Post replaces a request that has not started yet (refusing it).
uint64_t Post(const Request& r);
Status Current();
// The game side's steps (play_game.cpp, on the game thread): Advance to a phase of the current request when its
// serial still matches (false: another request replaced it). Refuse ends it.
bool Advance(uint64_t serial, Phase to, const std::string& detail = {});
bool Refuse(uint64_t serial, const std::string& why);
// Whether a request waits for the game (one atomic load: the wrappers' fast path).
bool AnyWaiting();
// A steady clock in milliseconds (Post stamps requests with it).
uint64_t NowMs();
// A game API request (not the launch request) that is kPending for kStaleMs is refused: the game sits on a page no entry
// takes (the results page 37, options: T-recomp-fork-direct-play-waits), so the caller gets its play_done instead of
// waiting until the player reaches the main menu. Called once per game frame (play_game.cpp, the api_frame_end hook) with
// NowMs(); true when it refused one. The time is the game's: a frame counts for kLongFrameMs at most, and it starts again
// while a stage loads (StageLoads), which takes the request once it runs (T-recomp-fork-slow-load-waits).
constexpr uint64_t kStaleMs = 20000;
constexpr uint64_t kLongFrameMs = 1000;
bool RefuseStale(uint64_t now_ms, uint64_t limit_ms = kStaleMs);
// The stage task loads its stage in this frame (play_game.cpp), while the request `serial` waits.
void StageLoads(uint64_t serial);
// One more frame that the request `serial` waited for a condition (the title's sign-in): the count so far for this
// request (1, 2, ...), 0 when serial is not the waiting request. Lets an entry wait a few frames before refusing.
uint32_t Patience(uint64_t serial);
// A request waiting for the game (kPending, kEnding, kMenu or kStarting), copied into *out.
bool Active(Status* out);

// A request's end, for the game API's play_done event: ok (it started; detail says what) or not (refused or replaced;
// detail says why). Called once per request, on the thread that ended it, outside the request lock. Set once at
// title launch (play_game.cpp); null: none.
using DoneFn = void (*)(uint64_t serial, bool ok, const std::string& detail);
void SetOnDone(DoneFn fn);

// ---- checking a request before it is posted (the command line's values, the API's arguments)
// "" when fine, else why not.
std::string Check(const Request& r);

// ---- resolving against the game's lists (the stage manager's stage list, the character table)
struct Stage {
  uint32_t chapter = 0;
  std::string name;     // the stage directory name, as in the list entry (+0x10)
};
// A chapter UUID's chapter number (the identity registry): false when unknown.
using ChapterOfUuid = std::function<bool(const std::string& text, uint32_t* chapter)>;
using CharacterOfUuid = std::function<bool(const std::string& text, uint32_t* id)>;

// The list position of r.chapter; -1 with *why when none. A number shared by two stages is refused (name the stage).
int ResolveStage(const std::vector<Stage>& list, const std::string& chapter, const ChapterOfUuid& uuid,
                 std::string* why);
// The character id of r.character (present in ids, the table's ids in order); 0 with *why when none.
uint32_t ResolveCharacter(const std::vector<uint32_t>& ids, const std::string& character, const CharacterOfUuid& uuid,
                          std::string* why);

// A whole number 0..999999 written in decimal only; false for anything else.
bool ParseCount(const std::string& text, uint32_t* out);

// Test only: back to no request.
void ResetForTest();

}  // namespace hod::play
