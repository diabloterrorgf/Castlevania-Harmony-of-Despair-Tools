// OpenHoD online: the colors of custom palettes (HoD Tools docs/research/OPENHOD_CUSTOM_PALETTES.md section 6; rows
// T-recomp-fork-palette and T-recomp-fork-palette-online). Protocol 19 (mesh.h).
//
// A palette made in the game is worn as a look whose UUID is its content UUID (version 8, hod/chars/palette.h): the lobby's
// type 5 messages carry only that UUID (hod/chars/looks_net.h). The colors go on the side channel, kind 11, reliable lane,
// from each PC to every other member:
//   op 1 (a palette):  u8 1, then palette.h's wire form (WriteWire): version, content, character, base, rows
//   op 2 (an ask):     u8 2, content uuid[16]: "send me that palette", answered only by a PC that wears it
// - Sent when the worn palette changes (before this PC's member record goes out), to a member that appears in the roster,
//   and again to one whose game started anew (Member::joins). Never while the palette page is open (nothing is worn then).
// - A member that states a custom look whose colors aren't here is asked after kAskAfterMs, at most kAskMax times.
// - No game message ever waits for colors: the base color is drawn until they are here.
// - The receiver's checks (sender, length, hash, two kept per sender, the rate) are palette::Received's.
//
// This file: the codec and the bookkeeping, with no SDK or game headers: unit-tested natively
// (src/online/tests/test_palsync.cpp). The game side is palsync_game.cpp.
#pragma once

#include <cstddef>
#include <cstdint>
#include <functional>
#include <map>
#include <optional>
#include <utility>
#include <vector>

#include "../../hod/chars/palette.h"

namespace online::game::palsync {

using hod::chars::palette::Shared;
using hod::ids::Uuid;

constexpr uint8_t kKind = 11;  // the side channel kind (reliable lane)
constexpr uint8_t kOpPalette = 1, kOpAsk = 2;
constexpr uint64_t kAskAfterMs = 2000;  // a stated palette whose colors aren't here: asked for after this, and again
constexpr int kAskMax = 3;
constexpr uint64_t kAnswerEveryMs = 1000;  // an ask is answered at most once a second per member

std::vector<uint8_t> EncodePalette(const Shared& s);  // op 1 (the content is computed, s.content isn't read)
std::vector<uint8_t> EncodeAsk(const Uuid& content);  // op 2

// The bookkeeping of one PC. Not locked: the game side guards it. `send` gets each message for one member.
class Sync {
 public:
  using SendFn = std::function<bool(uint32_t vaddr, const std::vector<uint8_t>& message)>;
  explicit Sync(SendFn send) : send_(std::move(send)) {}

  // What this PC's player wears: a custom palette, or nullopt. Another palette goes to every member, the same one only to
  // those that haven't got it yet.
  void Wear(const std::optional<Shared>& s);
  const std::optional<Shared>& Worn() const { return worn_; }

  // The online members other than us (address -> joins). Our palette goes to a new one and to one whose game started
  // anew; what we wanted of a member that left is forgotten. Returns the members gone since the last roster.
  std::vector<uint32_t> Roster(const std::map<uint32_t, uint32_t>& online);
  // A member asked for everything again (side.h AskAll): our palette goes to it once more.
  void Untell(uint32_t vaddr);

  // A message from member `from`. kPalette: *palette points at the wire form for palette::Received::Put (op byte left
  // out). kAsk: answered here when we wear that palette (at most once per kAnswerEveryMs). kBad: no such message.
  enum class In : uint8_t { kBad, kPalette, kAsk };
  In Receive(uint32_t from, const uint8_t* data, size_t size, uint64_t now_ms,
             std::pair<const uint8_t*, size_t>* palette = nullptr);

  // Member `from` states that it wears the custom look `content` (nil: none). Colors not here (`have` false): asked for
  // after kAskAfterMs.
  void Stated(uint32_t from, const Uuid& content, bool have, uint64_t now_ms);
  // Sends what is due: our palette to members that missed it, the asks whose time came. `have(content)`: the colors are
  // here now (the ask is dropped).
  void Tick(uint64_t now_ms, const std::function<bool(const Uuid&)>& have);
  // Something for Tick to do.
  bool Busy() const;

  void Forget(uint32_t vaddr);
  void Clear();  // everything but the worn palette

  size_t Asking() const;  // the asks still to go (one that was asked kAskMax times isn't asked again while it is stated)

 private:
  struct Told {
    uint32_t joins = 0;
    Uuid content;
  };
  struct Want {
    uint64_t next = 0;
    int asks = 0;
  };
  void Flush();

  SendFn send_;
  std::optional<Shared> worn_;
  std::vector<uint8_t> wire_;                       // worn_ as op 1
  std::map<uint32_t, uint32_t> members_;            // address -> joins
  std::map<uint32_t, Told> told_;                   // who has our worn palette
  std::map<std::pair<uint32_t, Uuid>, Want> wants_;  // (member, content) -> its asks; kept at kAskMax
  std::map<uint32_t, uint64_t> answered_;           // member -> when we last answered its ask
};

}  // namespace online::game::palsync
