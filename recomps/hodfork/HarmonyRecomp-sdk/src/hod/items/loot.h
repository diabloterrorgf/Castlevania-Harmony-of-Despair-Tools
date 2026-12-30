// OpenHoD: the chests and drops of format 2 mods (itemtable.h's lists): weights, rolls and the places of the running
// stage's chests (HoD Map Editor MODS_100_INSTALL_PLAN.md §4.5). loot_game.h is the part that runs in the game.
//
// The rules (user, 2026-12-15): mod items together take at most half of one chest. A kill drops at most one item, and
// the mods' list is rolled only when the game's own roll gave nothing.
//
// Chest: sub_823AA6D8 picks the game's item as ever. Then one roll below 10,000 says whether a mod item takes its
// place: each item's weight is its chance with the Luck and rings rule the game has for a chest's own items, and their
// sum counts up to 5,000. So one mod item keeps its chance, and many share the half by weight. The game's own chest
// roll is even (sub_825C08C8: 31 random bits mod the weights' sum), and so is this one.
// Drop: one roll on the sum of the list's chances, raised once by Luck and Thief Rings as the game raises a common
// drop (not once per entry: 50 entries would get Luck 50 times), then a pick by share. The roll has the shares of the
// game's own dice (DropRoll), which are not even: a chance means what the same number means in an enemy's own row.
//
// Random numbers: the state of the object's own generator is read (PeekState) and mixed; it is never stepped or
// stored, so the game's rolls are the same with and without a list.
//
// No SDK headers: tested offline (tests/test_loot.cpp).
#pragma once

#include <cstdint>
#include <functional>
#include <map>
#include <mutex>
#include <string>
#include <vector>

#include "itemtable.h"

namespace hod::items::loot {

inline constexpr uint32_t kWhole = 10000;         // a chance of 100%
inline constexpr uint32_t kMaxChestShare = 5000;  // mod items together, in one chest

// splitmix64 of the generator's state and a constant per kind of roll.
enum class Roll : uint64_t {
  kChest = 0x6F68636865737400ull,
  kDrop = 0x6F6864726F700000ull,
  kSoul = 0x6F68736F756C0000ull
};
struct Rolls {
  uint64_t win, share;
};
Rolls RollsFrom(uint32_t state, Roll kind);

struct Weighted {
  uint32_t id = 0;
  uint64_t weight = 0;
};
// The entries a player can use, one per item: an item listed twice has the sum of its chances. Ids in order.
std::vector<Weighted> Usable(const std::vector<Pick>& add, const std::function<bool(uint32_t)>& can_use);

// What sub_823A8CD0 stored in the chest for the opening player.
struct Opener {
  uint32_t luck = 0;         // +308, 0-300
  uint32_t thief_rings = 0;  // +300
  uint32_t soul_rings = 0;   // +304
};
// The game's rule for a chest's own item (sub_823AA6D8): types 1, 2, 13, 14 are divided by 1, 2 or 4 (no ring, one,
// more; at least 1 is left); every other type gets + Luck, then (w + 20) * 12 / 10 per Thief Ring, or per Soul Eater
// Ring for type 6.
uint64_t ChestWeight(uint32_t type, uint64_t chance, const Opener& o);
// The mod item that takes the place of the chest's own pick, or 0.
uint32_t PickChest(std::vector<Weighted> items, const std::function<uint32_t(uint32_t)>& type_of, const Opener& o,
                   const Rolls& r);

// The list's chance in 1/10,000: the game's common-drop rule (chance + Luck per mille, then (c + 5) * 1.5 per Thief
// Ring), at most 10,000. The game's soul roll (sub_82243248) has the same rule with Soul Eater Rings.
uint32_t DropChance(uint64_t sum, int32_t luck, uint32_t rings);
// The number below 10,000 a drop's or a soul's chance is held against, from 64 random bits. The game multiplies the sum
// of two random bytes with a third and takes the rest by 1000 (sub_82242F18 for both items, sub_82243248 for the soul):
// low numbers come up more often, so a chance of 0.5% hits 1.33% of the time and one of 5% 5.66%. The last digit is
// even: it splits one of the game's thousandths, for chances the game's rows can't have.
uint32_t DropRoll(uint64_t win);
uint32_t PickDrop(const std::vector<Weighted>& items, int32_t luck, uint32_t rings, const Rolls& r);

// ---- where each chest stands ----
// A chest object keeps its record's parameter words, not its raw x and y (its own y is moved to the floor). So the
// gimmick maker notes them per object. The maker is the only way a chest is made, so a reused address always gets a
// new note; the handle and the words are compared as well, and a note that doesn't match is no note.
struct Place {
  uint32_t handle = 0, words = 0;
  std::string stage;
  bool hard = false;
  uint32_t style = 0, x = 0, y = 0;
};
class Places {
 public:
  static constexpr size_t kMax = 0xFFFF;  // past it the older half of the notes goes: the game can have no more objects at once
  void Note(uint32_t object, Place p);
  bool Find(uint32_t object, uint32_t handle, uint32_t words, Place* out) const;
  size_t Size() const;

 private:
  struct Entry {
    uint64_t seq;
    Place place;
  };
  mutable std::mutex mu_;
  uint64_t seq_ = 0;
  std::map<uint32_t, Entry> at_;
};

// ---- the game's generators ----
// The generator of an object, as sub_825C09A8 finds it: the map [0x8291DA08] (key = handle, compared signed), whose
// value is the generator; its state is the word at +4. False when there is none. Reads only.
inline constexpr uint32_t kGenerators = 0x8291DA08;
bool PeekState(const std::function<uint32_t(uint32_t)>& load32, uint32_t handle, uint32_t* state);

}  // namespace hod::items::loot
