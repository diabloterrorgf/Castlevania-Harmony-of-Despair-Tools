// OpenHoD online: room codes, K7QM-4XTR-9BHD (docs/research/OPENHOD_ROOM_CODE_INTERFACE.md §2 in the HoD Tools repo), and the
// words that say how a code room stands (§6). Characters 1 to 6 are the room's number, made by our room server; 7 to 12 are the
// key, made by the host's game and never sent to the server.
//
// "Plain form": the 12 characters without hyphens, upper case; everything but the player's eyes uses that.
// Header only, no SDK.
#pragma once

#include <cstddef>
#include <string>
#include <string_view>

namespace online::room {

constexpr std::string_view kCodeSigns = "0123456789ABCDEFGHJKMNPQRSTVWXYZ";
constexpr size_t kCodeLength = 12, kRoomNumberLength = 6;

// A code as a player typed or pasted it. False: it is none.
inline bool ReadCode(std::string_view text, std::string* plain) {
  std::string out;
  for (char c : text) {
    if (c == ' ' || c == '-' || c == '\t' || c == '\r' || c == '\n') continue;
    if (c >= 'a' && c <= 'z') c = static_cast<char>(c - 'a' + 'A');
    if (c == 'I' || c == 'L') c = '1';
    if (c == 'O') c = '0';
    if (c == 'U') c = 'V';
    if (kCodeSigns.find(c) == std::string_view::npos || out.size() == kCodeLength) return false;
    out += c;
  }
  if (out.size() != kCodeLength) return false;
  if (plain) *plain = out;
  return true;
}

// The code as it is shown, from its plain form.
inline std::string ShowCode(std::string_view plain) {
  if (plain.size() != kCodeLength) return std::string(plain);
  return std::string(plain.substr(0, 4)) + "-" + std::string(plain.substr(4, 4)) + "-" + std::string(plain.substr(8));
}

inline std::string RoomNumberOf(std::string_view plain) { return std::string(plain.substr(0, kRoomNumberLength)); }
inline std::string KeyOf(std::string_view plain) { return std::string(plain.substr(kRoomNumberLength)); }

// What a text in the one field for all codes is.
enum class CodeKind { kNone, kDirect, kSteam, kRoom };
inline CodeKind KindOfCode(std::string_view text) {
  if (text.find_first_of("#:.") != std::string_view::npos) return CodeKind::kDirect;
  size_t digits = 0;
  bool only_digits = true;
  for (char c : text) {
    if (c == ' ' || c == '\t' || c == '\r' || c == '\n') continue;
    only_digits = only_digits && c >= '0' && c <= '9';
    ++digits;
  }
  if (only_digits && digits >= 15 && digits <= 20) return CodeKind::kSteam;
  return ReadCode(text, nullptr) ? CodeKind::kRoom : CodeKind::kNone;
}

// The words. The server, the game, the pipe and the pages use the same; the sentence for the player is the page's.
namespace word {
inline constexpr char kUnreachable[] = "unreachable", kDown[] = "down", kLimit[] = "limit", kSlowDown[] = "slow_down",
                      kTooOld[] = "too_old", kNoRoom[] = "no_room", kWrongKey[] = "wrong_key", kDoorClosed[] = "door_closed",
                      kFull[] = "full", kRoomOver[] = "room_over", kOtherVersion[] = "other_version", kRefused[] = "refused",
                      kReplaced[] = "replaced", kRelayUnreachable[] = "relay_unreachable";
inline constexpr char kMoved[] = "moved";  // (between server and client.cpp only; whoever can't follow it reads "down")
}

// What a word means, in English: for the log, and for a player whose page doesn't know the word.
inline std::string Meaning(std::string_view w) {
  using namespace word;
  if (w == kUnreachable || w == kDown || w == kLimit) return "room codes don't work right now";
  if (w == kSlowDown) return "too many tries: wait a while";
  if (w == kTooOld) return "room codes need a newer OpenHoD";
  if (w == kNoRoom || w == kWrongKey) return "no room with this code: ask the host for a new one";
  if (w == kDoorClosed) return "the host's room takes nobody right now: try again in a minute";
  if (w == kFull) return "the room is full";
  if (w == kRoomOver) return "the host closed the room";
  if (w == kOtherVersion) return "the host has another version of OpenHoD";
  if (w == kReplaced) return "you joined again from another start";
  if (w == kRelayUnreachable) return "your network blocks this kind of connection";
  return "the room can't be used (" + std::string(w.substr(0, 40)) + ")";
}

}  // namespace online::room
