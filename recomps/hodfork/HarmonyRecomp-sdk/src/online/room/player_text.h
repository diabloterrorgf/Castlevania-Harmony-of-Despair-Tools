// OpenHoD online: what the player reads for a word of a room by code (code.h, word::), in the game's language. For the Online
// page and the notice of a start that failed. No SDK headers.
#pragma once

#include <cstdint>
#include <ctime>
#include <string>
#include <string_view>

#include "../../hod/texts.h"
#include "code.h"

namespace online::room {

// A time of the room server's (unix seconds), on this PC's clock.
inline std::string When(int64_t unix_seconds, const char* format) {
  const auto t = static_cast<std::time_t>(unix_seconds);
  std::tm tm{};
#ifdef _WIN32
  if (localtime_s(&tm, &t)) return {};
#else
  if (!localtime_r(&t, &tm)) return {};
#endif
  char out[32];
  return {out, std::strftime(out, sizeof out, format, &tm)};
}

// "" for a word whose sentence comes with it (refused, other_version) and for one this build doesn't know.
inline std::string PlayerText(std::string_view w, int64_t until) {
  using hod::texts::Msg;
  using hod::texts::Say;
  using namespace word;
  if (w == kLimit && until) {
    // (a day's share is used up until midnight UTC, which is some hour of the day here; the month's until a day)
    if (until - static_cast<int64_t>(std::time(nullptr)) < 24 * 3600) return Say(Msg::kOlCodesUntilTime, {When(until, "%H:%M")});
    return Say(Msg::kOlCodesUntil, {When(until, "%Y-%m-%d")});
  }
  if (w == kUnreachable || w == kDown || w == kLimit) return Say(Msg::kOlCodesDown);
  if (w == kRelayUnreachable) return Say(Msg::kOlCodesUdp);
  if (w == kTooOld) return Say(Msg::kOlCodesOld);
  if (w == kSlowDown) return Say(Msg::kOlCodesSlow);
  if (w == kNoRoom || w == kWrongKey) return Say(Msg::kOlCodeUnknown);  // (the same: a guesser learns nothing)
  if (w == kDoorClosed) return Say(Msg::kOlCodeClosed);
  if (w == kFull) return Say(Msg::kOlCodeFull);
  if (w == kRoomOver) return Say(Msg::kOlCodeOver);
  if (w == kReplaced) return Say(Msg::kOlCodeReplaced);
  return {};
}

// The notice when no new pass came twice (Now::ending): when the room ends unless one still comes, and why.
inline std::string EndingText(std::string_view w, int64_t ends) {
  using hod::texts::Msg;
  return hod::texts::Say(w == word::kLimit ? Msg::kCodeEndsLimit : w == word::kUnreachable ? Msg::kCodeEndsAway : Msg::kCodeEndsDown,
                         {When(ends, "%H:%M")});
}

// PlayerText inside another sentence: without its full stop.
inline std::string PlayerPhrase(std::string_view w, int64_t until) {
  std::string s = PlayerText(w, until);
  for (const std::string_view stop : {".", "\u3002"})
    if (s.ends_with(stop)) s.resize(s.size() - stop.size());
  return s;
}

}  // namespace online::room
