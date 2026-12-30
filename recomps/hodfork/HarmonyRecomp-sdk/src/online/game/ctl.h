// OpenHoD online (F7.5): the Mod Loader's control messages between players (docs/research/F7_ONLINE.md §9 item 6 in
// the HoD Tools repo).
//
// The game only carries them: the Mod Loader's room features (the setup summary that says how players' mods differ,
// "Match the host's setup" and its file share) keep their logic in the loader (RECOMP_FORK_PLAN.md §6.4), which
// talks to the other players' loaders through its game:
//   * pipe in:  {"ctl": "<to>:<base64>"}, <to> = a member's peer id as 16 hex digits, or "all" (every other online
//     member);
//   * vnet app channel kChannelControl (reliable, in order per pair) to that member's game;
//   * pipe out at the other end: {"ctl": "<from peer id, 16 hex>:<base64>"}.
// A message the game could not deliver (not a member, no route for kGiveUpMs, outbox full) is reported back as
// {"ctlfail": "<to>"}; the loader's own protocol (acks, timeouts) handles the rest. Nothing here reads the bytes.
//
// No SDK headers: unit-tested natively (src/online/tests/test_ctl.cpp).
#pragma once

#include <cstddef>
#include <cstdint>
#include <functional>
#include <string>
#include <vector>

namespace online::game::ctl {

constexpr size_t kMaxMessage = 256 * 1024;       // bytes of one message (GNS takes reliable messages up to 512 KB)
constexpr size_t kMaxOutbox = 4 * 1024 * 1024;   // bytes waiting for a route, all destinations together
// In a room by code no mods or chapters are passed on (user, 2026-12-26; OPENHOD_ROOM_CODE_INTERFACE.md §7): what the Mod Loaders
// tell each other there is small, and this game holds them to it, both ways, whatever they are. The rest is refused.
constexpr size_t kMaxCodeRoomMessage = 16 * 1024;
constexpr size_t kMaxCodeRoomTotal = 256 * 1024;   // to one member, and from one member, for the whole game
constexpr char kCodeRoom[] = "code_room";          // the reason
constexpr uint64_t kGiveUpMs = 30000;            // a message with no route this long is dropped and reported

std::string Base64Encode(const uint8_t* data, size_t size);
// Standard alphabet with '=' padding; false on anything else (spaces included).
bool Base64Decode(const std::string& text, std::vector<uint8_t>* out);

// "<to>:<base64>" -> the destination ("all" or 16 lower/upper hex digits, returned lower-case) and the bytes.
bool ParseAddressed(const std::string& value, std::string* to, std::vector<uint8_t>* data);
std::string Hex16(uint64_t peer);

// The pipe line for a message from `from`: {"ctl": "<hex>:<base64>"} (no '\n').
std::string Line(uint64_t from, const uint8_t* data, size_t size);
std::string FailLine(const std::string& to, const std::string& why = {});  // {"ctlfail": "<to>"}, {"ctlfail": "<to>", "why": "<why>"}

// Starts relaying: messages from other members go to `to_pipe` as Line(); failures as FailLine(). Sets the vnet
// handler of kChannelControl. Disable() removes it and empties the outbox.
void Enable(std::function<void(const std::string& line)> to_pipe, bool code_room = false);
void Disable();

// From the pipe (the value of its "ctl" member). False with `why` when the value is bad or too big, or the outbox is
// full (nothing queued then; the caller reports it).
bool Queue(const std::string& value, std::string* why);
// Sends what has a route now, in order per destination; reports what waited kGiveUpMs. Call often (the pipe thread
// after each read and every poll). `now_ms`: a steady clock; 0 = read it.
void Flush(uint64_t now_ms = 0);
size_t OutboxBytes();

}  // namespace online::game::ctl
