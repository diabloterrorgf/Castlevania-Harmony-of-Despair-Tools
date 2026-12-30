// OpenHoD online: a script mod's messages reach the same mod on the other PCs (HoD Tools
// docs/research/OPENHOD_SCRIPT_VALUES_PLAN.md step 6; row T-recomp-fork-mod-script-values).
//
// A script's hod.net message and a script character's records name their mod by a 16-bit tag (bit 15 set): the SENDER's
// own number for it (the behaviour engine's bh_net.h net_mod_tag). Each PC tells the others which mod each of its tags is
// (UUID and id); the receiver turns the tag into its own number for that mod before the engine sees the record. A tag of a
// mod that isn't here is never taken for another mod: the record is left out and the players are told.
//
// The records are entries of the player's cast record (PASH, ports_player.cpp), 20 bytes, big-endian: +0 u16 r4, +2 u16
// r9, +4 u16 r10, +6 u8 kind, +7 u8 sub, +8 u8 r7, +9 u8 r8, +12 f32 f1. Kind 11 / sub 1 is the mods' channel:
//   a message          r9 = the mod's tag, r10 = the message name's tag (1-65535)        bh_net.h
//   a state record     r9 = the mod's tag, r10 = 0                                       bh_character.h
//   a held record      r9 = 0, r10 = the mod's tag; the rule in r4, f1 and r7            bh_character.h
//   a stream record    r9 = 0, r10 = 0x0E02, f1 = the tag's low 15 bits | layout << 15   bh_character.h
// A message goes on the side channel since protocol 21, as do the values a record names by a number (modmsg.h).
// Every other entry (enemy positions, stones, the wide-map hint: r9 = 0 and r10 below 0x8000) names no mod.
//
// No SDK or game headers: unit-tested natively (src/online/tests/test_modsync.cpp).
#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <map>
#include <mutex>
#include <string>
#include <vector>

namespace online::game::modsync {

using Uuid = std::array<uint8_t, 16>;

constexpr uint8_t kKind = 10;  // the side channel kind of a mod table (reliable lane: ordered per member)
constexpr uint8_t kTableVersion = 2;  // 2: each mod's layouts (online protocol 21)
constexpr size_t kMaxPartBytes = 16 * 1024;  // a longer table goes as several parts
constexpr size_t kMaxTableBytes = 8 * 1024 * 1024;  // what one member's table may take here: more is no table
constexpr size_t kMaxId = 47;                // a mod id's bytes (the engine's Mod::id)
constexpr uint16_t kTagBit = 0x8000;         // every tag has it

struct Mod {
  uint16_t tag = 0;  // its number on the PC that lists it
  Uuid uuid{};       // zero: it has none (an api 1 mod)
  std::string id;    // its id, which the notices name
  std::vector<uint64_t> layouts;  // its script characters, a hash of each one's states and motions (bh_character_api.h
                                  // char_layout_tag): a record of one is used only when both PCs have the same
};

// Wire: u8 kTableVersion, u8 flags (bit 0: the first part: replaces what came before; bit 1: the last part: the table is
// whole), u16 count (big-endian), then count x {u16 tag (big-endian), 16 bytes UUID, u8 id length, id,
// u16 count, count x u64 (its layouts)}.
// A mod that can't be listed (no tag bit, a bad id, a tag twice) is left out.
std::vector<std::vector<uint8_t>> EncodeTable(const std::vector<Mod>& mods);
struct Part {
  bool first = false;
  bool last = false;
  std::vector<Mod> mods;
};
// False for another version or a malformed part (sizes, a tag without its bit, an id that is no mod id).
bool DecodePart(const uint8_t* data, size_t size, Part* out);

// Which of `ours` each of `theirs` is, by their tags; a mod of theirs that isn't here is left out. No mod of either side is
// taken twice: first the same UUID and id, then the same UUID where only one of each side is left with it, then the same id
// unless both have a UUID (two different mods then).
std::map<uint16_t, uint16_t> Match(const std::vector<Mod>& ours, const std::vector<Mod>& theirs);

// Where an entry names its mod.
enum class Carrier : uint8_t { kNone, kMessage, kState, kHeld, kStream };
// The tag an entry carries (kNone: it names no mod, *tag untouched).
Carrier TagOf(const uint8_t entry[20], uint16_t* tag);
// The entry with another tag, everything else as it was (c: what TagOf said).
void SetTag(uint8_t entry[20], Carrier c, uint16_t tag);

enum class How : uint8_t {
  kKeep,     // the same number here
  kNobody,   // nothing says which mod the sender means, and no mod here has that number: a record may stay as it is, the engine
             // hears nothing either way
  kChanged,  // another number here
  kMissing,  // the sender's mod isn't here
  kUnknown,  // nothing says which mod the sender means (no whole table from it yet, or not in it), and a mod here has that
             // number: never taken for it
};

// This PC's mods and the other members' tables. Any thread.
class Tables {
 public:
  void SetOurs(std::vector<Mod> mods);
  std::vector<Mod> Ours() const;
  // A first part starts a table, a later part goes on with it (with none started: ignored), the last part puts it in the
  // place of the member's table before it.
  void Apply(uint32_t vaddr, const Part& part);
  void Forget(uint32_t vaddr);
  void Clear();  // the members' tables; ours stay
  bool Complete(uint32_t vaddr) const;
  // The sender's tag as ours (*local; unless kChanged: as it was). *theirs (optional): the sender's mod, when its table has
  // it. A vaddr of 0 (the sender isn't known): no table.
  How ToLocal(uint32_t vaddr, uint16_t tag, uint16_t* local, Mod* theirs = nullptr) const;
  // Member `vaddr` has our mod `tag` with a character of this layout.
  bool HasLayout(uint32_t vaddr, uint16_t tag, uint64_t layout) const;
  // Member `vaddr`'s whole table is here and lacks our mod `tag` (*ours: that mod).
  bool Lacks(uint32_t vaddr, uint16_t tag, Mod* ours = nullptr) const;
  // Every member that Lacks it.
  std::vector<uint32_t> Lacking(uint16_t tag, Mod* ours = nullptr) const;

 private:
  struct Member {
    std::map<uint16_t, Mod> mods;        // its whole table, by its tags
    std::map<uint16_t, uint16_t> match;  // its tags -> ours (Match)
    bool complete = false;
    size_t coming_bytes = 0;
    std::vector<Mod> coming;  // the parts of a table whose last one isn't here yet
    bool started = false;
  };
  void MatchLocked(Member& m);                                       // (mu_ held)
  bool LacksLocked(const Member& m, uint16_t tag, Mod* ours) const;  // (mu_ held)
  mutable std::mutex mu_;
  std::vector<Mod> ours_;
  std::map<uint32_t, Member> by_;
};

}  // namespace online::game::modsync
