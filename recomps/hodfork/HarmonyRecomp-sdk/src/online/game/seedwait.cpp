// OpenHoD online: a guest's wait for the stage's seed has an end (seedwait.h).
#include "seedwait.h"

#include <algorithm>

#include "../../hod/guestaddr.h"

namespace online::game::seedwait {
namespace {

constexpr uint32_t kGameState = 0x82933588, kSinglePlayerAt = 4038, kLobbyAt = 19228;
constexpr uint32_t kSeedHereAt = 235, kLostAt = 248, kLostAt2 = 252;                    // the lobby's
constexpr uint32_t kStateAt = 32, kResultAt = 148, kSessionLostAt = 156;                // the loader block's
constexpr uint32_t kStageManager = 0x8291D9C8, kManagerFlags = 8;                       // bit 0: it loads
constexpr uint32_t kMusic = 0x8291D9D0, kMusicReady = 72;                                // u8
constexpr uint32_t kStateFirst = 0, kStateSeed = 1, kStateFiles = 3, kStateLoading = 5, kStateReady = 6, kStateEnd = 12;

uint32_t L32(const uint8_t* b, uint32_t a) {
  const volatile uint8_t* p = ::hod::GuestAt(b, a);
  return uint32_t{p[0]} << 24 | uint32_t{p[1]} << 16 | uint32_t{p[2]} << 8 | p[3];
}
void S32(uint8_t* b, uint32_t a, uint32_t v) {
  uint8_t* p = ::hod::GuestAt(b, a);
  for (int i = 0; i < 4; ++i) p[i] = static_cast<uint8_t>(v >> (24 - 8 * i));
}

// The lobby's error words and "the session is lost", as 82479A38 to 82479A4C
void NoteLost(uint8_t* base, uint32_t block) {
  if (const uint32_t lobby = L32(base, kGameState + kLobbyAt)) {
    S32(base, lobby + kLostAt, 0xFFFFFFFF);
    S32(base, lobby + kLostAt2, 0xFFFFFFFF);
  }
  *::hod::GuestAt(base, block + kSessionLostAt) = 1;
}

}  // namespace

Why Wait::Step(const View& v, uint64_t now) {
  if (!v.waits && !v.before) {
    running_ = false;
    return Why::kNone;
  }
  if (!running_) {
    running_ = true, host_ = v.host && !v.was_guest;
    looked_at_ = now, waited_ = held_ = 0;
  }
  const uint64_t frame = std::min(now - looked_at_, kLongFrame);
  looked_at_ = now;
  if (!v.waits) return Why::kNone;
  waited_ += frame;
  if (v.refused) return Why::kLost;
  if (host_ && v.host) return Why::kNone;
  if (!v.game_session || !v.in_session) return Why::kLost;
  if (v.host) {   // (the game's host left: without an answer here this PC makes the seed in this very frame)
    if (!v.others) return Why::kLost;
    held_ += frame;
    return held_ >= (v.group_host ? kSettle : kProve) ? Why::kNone : Why::kHold;
  }
  held_ = 0;
  return waited_ >= kLimit ? Why::kLate : Why::kNone;
}

bool Before(const uint8_t* base, uint32_t block) {
  return base && block && L32(base, block + kStateAt) == kStateFirst && !*::hod::GuestAt(base, kGameState + kSinglePlayerAt);
}

bool Waits(const uint8_t* base, uint32_t block) {
  if (!base || !block || L32(base, block + kStateAt) != kStateSeed || *::hod::GuestAt(base, kGameState + kSinglePlayerAt)) return false;
  const uint32_t lobby = L32(base, kGameState + kLobbyAt);
  return lobby && !*::hod::GuestAt(base, lobby + kSeedHereAt);
}

bool Release(uint8_t* base, uint32_t block) {
  if (!Waits(base, block)) return false;
  NoteLost(base, block);   // (then as 82479AA0)
  S32(base, block + kResultAt, 0);
  S32(base, block + kStateAt, kStateEnd);
  return true;
}

bool MakesPlayers(const uint8_t* base, uint32_t block) {
  if (!base || !block || *::hod::GuestAt(base, kGameState + kSinglePlayerAt)) return false;
  const uint32_t state = L32(base, block + kStateAt);
  if (state > kStateSeed) return state < kStateLoading;
  const uint32_t lobby = L32(base, kGameState + kLobbyAt);
  return lobby && *::hod::GuestAt(base, lobby + kSeedHereAt);   // (without the seed it waits, and ends there: Release)
}

// What state 3 waits for (8247A1C4)
bool FilesHere(const uint8_t* base) {
  const uint32_t manager = L32(base, kStageManager);
  if (!manager) return true;
  if (L32(base, manager + kManagerFlags) & 1) return false;
  const uint32_t music = L32(base, kMusic);
  return !music || *::hod::GuestAt(base, music + kMusicReady);
}

bool GoTooEarly(const uint8_t* base, uint32_t block) {
  return base && block && !*::hod::GuestAt(base, kGameState + kSinglePlayerAt) && L32(base, block + kStateAt) < kStateReady;
}

bool EndStage(uint8_t* base, uint32_t block, bool no_players) {
  if (!base || !block || *::hod::GuestAt(base, kGameState + kSinglePlayerAt)) return true;   // (no online stage)
  const uint32_t state = L32(base, block + kStateAt);
  if (state >= kStateEnd) return true;
  const bool from_files = no_players && state == kStateFiles && FilesHere(base);
  if (state < kStateLoading && !from_files) return false;
  NoteLost(base, block);
  if (state == kStateLoading) return false;
  S32(base, block + kStateAt, kStateEnd);
  return true;
}

}  // namespace online::game::seedwait
