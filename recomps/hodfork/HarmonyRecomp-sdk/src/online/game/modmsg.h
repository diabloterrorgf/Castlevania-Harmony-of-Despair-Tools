// OpenHoD online: what a script mod sends to the other PCs, of any size (HoD Tools row T-recomp-fork-nolimit-net-values).
//
// The mods' channel in the game's own packets (modsync.h) has a few bits for a value and a few places in a packet. What does
// not fit there goes on the side channel's reliable lane:
//   - a message of hod.net.send, with its name and its whole value (kMessage);
//   - a value that a record of the player names by its number (kValue): a script state's values, a stream's. The record stays
//     in the game's packet, so it comes with the player's movement as before; the value is usually here already, else the
//     record waits for it.
//
// The rate has no fixed count, the link decides: at most kWindow bytes are on the way on one link before the member has said that
// they came (kAck). What is behind that waits here, and while something waits no new message is taken (Push is false: the
// script hears it and may send again). So a slow link slows the mods down and never delays the game's own messages by more
// than one window.
//
// Each mod has an Outbox and an Inbox of its own for each member (modmsg_game.cpp), and their parts take turns: one mod's large
// message doesn't hold up another mod's. The turns are counted in bytes, so what is small goes at once. The order holds inside one mod.
//
// A message goes as parts of at most kPartBytes, in order. A damaged one is refused whole and nothing of it reaches a mod.
//
// No SDK or game headers: unit-tested natively (src/online/tests/test_modmsg.cpp).
#pragma once

#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <deque>
#include <string>
#include <vector>

namespace online::game::modmsg {

constexpr uint8_t kKind = 12;                     // the side channel kind (reliable lane: ordered per member)
constexpr size_t kPartBytes = 8 * 1024;           // one part's bytes of the message (a window has one for each of 7 members, and one over)
constexpr uint32_t kWindow = 64 * 1024;           // bytes on the way to a member, not acknowledged (the host passes on those of up to
                                                  // 7 senders to one member: they fit the network library's 512 KB together)
constexpr uint32_t kAckEvery = kPartBytes;        // the receiver says so at least this often (and once a frame)
constexpr uint64_t kLostMs = 15000;               // no word for so long: what was on the way is lost
constexpr uint32_t kMaxMessage = 16 * 1024 * 1024;  // all the memory a mod has
constexpr uint32_t kMostOpen = 4 * kMaxMessage;   // of the messages (of several mods) that are half way to a member, their whole sizes
constexpr size_t kMaxName = 40;                   // a message name's characters (the engine's net_name_ok)

// More than `ms` have gone by since `since`. (No subtraction: another thread may have written `since` after `now` was read.)
constexpr bool Past(uint64_t now, uint64_t since, uint64_t ms) { return now > since + ms; }

enum class What : uint8_t { kMessage = 1, kValue = 2 };

struct Message {
  What what = What::kMessage;
  uint16_t tag = 0;     // the mod's number on the PC that sends (modsync.h)
  uint32_t number = 0;  // kValue: which value it is; kMessage: 0
  uint32_t stage = 0;   // kMessage: the stage it was sent in, by its seed (the host's, the same on every PC); kValue: 0
  std::string name;     // kMessage: the message's name; kValue: empty
  std::vector<uint8_t> value;  // as the behaviour engine packs it (bh_netval.h), which checks it again
};

// Wire of a whole message, big-endian: u8 what, u16 tag, u32 number, u32 stage, u8 name length, name, then the value to the end.
std::vector<uint8_t> Encode(const Message& m);
// False: no message Encode makes.
bool Decode(const uint8_t* data, size_t size, Message* out);

// Wire of one packet: u8 kPart, u8 flags (bit 0 the first part, bit 1 the last), [first: u32 the message's whole size], bytes;
// or u8 kAck, u32 how many bytes of parts have come since the last one.
// Between the mods' ends (modmsg_game.cpp) each packet begins with u16 tag: the mod's number on the PC that sends the messages. Two more there:
// u8 kHold, u8 1: this mod's messages wait here in numbers (a stage that loads, or scripts that can't keep up), no more of them until
// kHold 0. A PC that loads a stage may be busy for minutes: what it said has no end of its own.
// u8 kAsk: from the PC that was told to wait, every kAskMs: is it still so? The answer is a kHold (the last one may be lost with its link, or
// overtaken on another way).
// u8 kGone: the message of this mod that is half way has no end.
constexpr uint8_t kPart = 1, kAck = 2, kHold = 3, kGone = 4, kAsk = 5;
constexpr uint64_t kAskMs = 2000;
constexpr uint64_t kHoldAgainMs = 500;  // (one who sends all the same hears it again)

// What goes to one member.
class Outbox {
 public:
  // Takes a whole message. False: the link is behind (a message waits already), or it is empty or too large.
  bool Push(std::vector<uint8_t> message);
  bool Room() const { return waiting_.empty(); }
  size_t NextSize() const { return Room() ? 0 : std::min(kPartBytes, waiting_.front().size() - at_); }  // the next part's bytes
  size_t Begins() const { return Room() || at_ ? 0 : waiting_.front().size(); }  // the size of a message nothing of which has gone
  size_t Open() const { return at_ ? waiting_.front().size() : 0; }              // ... and of one that is half way
  // The next packet that may go now; false: none. Sent() when it went out, else the same one comes again.
  // room: the bytes that may still be on the way on its link, which several members may share.
  bool Next(std::vector<uint8_t>* packet, uint32_t room = kWindow) const;
  void Sent(uint64_t now_ms);
  void Acked(uint32_t bytes, uint64_t now_ms);  // the member's kAck
  // Nothing was acknowledged for kLostMs: the link broke and what was on it is gone. The window opens again; a message whose
  // first part is among it is dropped.
  bool Lost(uint64_t now_ms);
  uint32_t OnTheWay() const { return on_the_way_; }
  uint64_t Heard() const { return heard_; }  // when the member last acknowledged, or the first of these bytes went

 private:
  size_t PartSize(uint32_t room) const;
  std::deque<std::vector<uint8_t>> waiting_;  // whole messages; the first one's first at_ bytes are sent
  size_t at_ = 0;
  uint32_t on_the_way_ = 0;  // bytes of parts, not acknowledged
  uint64_t heard_ = 0;       // when the last acknowledgment came, or the first of these bytes went
};

// What comes from one member.
class Inbox {
 public:
  enum class Got : uint8_t { kMore, kWhole, kBad };
  // One packet's part (after its kPart byte). kWhole: *message is complete.
  Got Part(const uint8_t* data, size_t size, std::vector<uint8_t>* message);
  // The acknowledgment to send, when there is one: enough has come since the last, or `now` and something has.
  bool Ack(bool now, std::vector<uint8_t>* packet);
  void NotSaid(const std::vector<uint8_t>& packet);  // that acknowledgment didn't go out: the next one says it too
  size_t Open() const { return started_ ? size_ : 0; }  // the whole size of a message that is half here
  void Drop() { started_ = false, coming_ = {}; }       // it has no end

 private:
  std::vector<uint8_t> coming_;
  uint32_t size_ = 0;
  bool started_ = false;
  uint32_t new_ = 0;  // bytes not acknowledged yet
};
bool ReadAck(const uint8_t* data, size_t size, uint32_t* bytes);  // (after its kAck byte)

}  // namespace online::game::modmsg
