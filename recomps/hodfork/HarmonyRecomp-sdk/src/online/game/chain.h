// OpenHoD online: a cleared chapter leads the whole room into another (T-recomp-fork-next-chapter; HoD Tools
// docs/research/OPENHOD_NEXT_CHAPTER.md §3).
//
// The results page ends the game's session, and players leave it at different times, so a room can't go straight on as a lone player does.
// Everybody comes back to the preparation page as always (host 12, guests 13), and there the game does by itself what the players
// would: the host's page gets the next chapter, every page says Ready, and kBeforeStart later the host's page presses Start.
//
// - The host decides. Every PC runs the level's script, but only the host's choice counts; he tells the others (kGo).
// - Every member needs this build's capability, and the chapter in the same version (chsync's tables). If one lacks it, there is
//   no chain, and all are told who (kLacks).
// - A player who takes Ready back stops it: a guest holds the start as in any room, the host ends the chain (kOff).
// - The session forgets who is ready as it opens again (sub_82786528), other PCs' marks too, and at another moment on each PC: so a guest
//   says it again every kAgain while it waits.
// - The start waits while somebody is let in (SetAdmitting: T-recomp-fork-join-next-preparation). No answer means nobody is.
// - It ends by itself: kHostLimit after the host is back, so that one player who stays on the results doesn't hold the room for ever.
//   The page is then an ordinary preparation, with the next chapter chosen.
//
// This file: messages and steps, no game and no network (tests/test_chain.cpp). chain_game.cpp runs it on the two pages.
#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

#include "../../hod/ids/uuid.h"

namespace online::game::chain {

inline constexpr const char* kCapability = "next-chapter";   // side channel capability (side.h H5)
inline constexpr uint16_t kVersion = 1;
inline constexpr uint8_t kKind = 14;                         // the side channel kind (reliable lane)

inline constexpr uint64_t kHostLimit = 120'000;   // ms the host waits for all to be ready (not while somebody is let in)
inline constexpr uint64_t kGuestLimit = 300'000;  // ms after which a guest that never heard more forgets it
inline constexpr uint64_t kAgain = 3'000;         // ms between two times a waiting guest says Ready
inline constexpr uint64_t kBeforeStart = 3'000;   // ms from everybody's Ready to the start: time to take it back
inline constexpr uint64_t kBlink = 500;          // ms without somebody's Ready that are only a guest saying it again (kAgain)
inline constexpr uint64_t kAway = 500;           // ms without a step: the page was gone meanwhile (character select, somebody let in)
inline constexpr uint64_t kHabit = 1'000;         // ms after a guest's Ready in which A takes it back only by habit (from the results), once a page
inline constexpr size_t kMaxName = 64;

enum class What : uint8_t { kGo = 1, kOff = 2, kLacks = 3 };
struct Msg {
  What what = What::kOff;
  hod::ids::Uuid chapter{};   // (kGo, kLacks)
  std::string who;            // (kLacks) the player without it
  bool operator==(const Msg&) const = default;
};
std::vector<uint8_t> Encode(const Msg& m);
bool Decode(const uint8_t* data, size_t size, Msg* out);

// What a page's update finds, on the game's thread
struct View {
  uint64_t now = 0;
  uint32_t page = 0;          // the page's data (another page: another number, or the same after a while without steps)
  bool idle = false;          // it is open and in its first column, no box over it
  bool lobby = false;         // the game's session is open and no stage runs in it (its state 3)
  bool ready = false;         // this PC's Ready row is on
  bool back = false;          // (a guest's) B is pressed now: it takes Ready back, and means it
  // the host's page only
  bool host = false;          // this PC is still the room's host
  bool chosen = false;        // the page has the next chapter
  bool all_ready = false;     // the session says so of everybody
  bool admitting = false;     // somebody is let in now
};

enum class Do : uint8_t {
  kNothing,
  kChoose,   // (host) put the next chapter on the page and tell the room
  kReady,    // the Ready row
  kAgain,    // (guest) take Ready back and say it again, for a host that lost it
  kStart,    // (host) the page's Start
  kDrop,     // the chain is over: the page is an ordinary preparation. (host) tell the others
};

class Host {
 public:
  void Begin(uint64_t now) { on_ = true, since_ = now, page_ = 0, was_ready_ = false, all_since_ = all_seen_ = 0; }
  void End() { on_ = false; }
  bool On() const { return on_; }
  Do Step(const View& v, bool by_itself);

 private:
  bool on_ = false, was_ready_ = false;
  uint64_t since_ = 0, seen_ = 0;
  uint64_t all_since_ = 0, all_seen_ = 0;   // everybody is ready since, and was last; 0: not
  uint32_t page_ = 0;
};

class Guest {
 public:
  void Begin(uint64_t now) { on_ = true, since_ = now, page_ = 0, was_ready_ = forgave_ = false; }
  void End() { on_ = false; }
  bool On() const { return on_; }
  Do Step(const View& v);

 private:
  bool on_ = false, was_ready_ = false, forgave_ = false;
  uint64_t since_ = 0, said_ = 0, seen_ = 0, since_ready_ = 0;
  uint32_t page_ = 0;
};

}  // namespace online::game::chain
