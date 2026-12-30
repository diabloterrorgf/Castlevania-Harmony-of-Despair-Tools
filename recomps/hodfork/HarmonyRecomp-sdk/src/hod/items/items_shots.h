// OpenHoD: a mod skill item's shot by item UUID (HoD Map Editor docs/research/OPENHOD_MOVE_SLOTS.md §5.1-5.2; row
// T-recomp-fork-moveslots-shots).
//
// A cast reaches the shot factory with (shot type, the item's index within its kind): soul 0, subweapon 1, dark magic
// 2, glyph 3, spirit 6, beast 7, spell 8 (sub_824881C8; guardian souls call sub_82487EF8(0, index) directly). An index
// no built-in shot knows falls to the DLC shot registry's lookup sub_82486AB0(type, id), a linear search of the
// registry's 424-byte entries (the pointer at 0x8291D9C4, vector +68..+72) on +0 type / +4 id, which returns the
// entry's position or -1. Each entry is a shot module the package scan loaded; its key comes from the module's own
// GetInfo, so it can't follow an item that the Mod Loader numbers anew at each start.
//
// The port of sub_82486AB0 (items_shots.cpp) asks this start's bindings first: a mod item whose hodmods\items.json
// entry has "shot": {"file": "dllshot<name>.dll"} is bound under (its kind's shot type, its index this start), and
// the lookup returns the position of the registry entry whose module path (+84, a Pascal string) ends in that file
// name. Every other (type, id) runs the game's search unchanged. The registry is never written.
#pragma once

#include <cstdint>
#include <string>
#include <vector>

namespace hod::items::shots {

inline constexpr uint32_t kRegistryPtr = 0x8291D9C4;  // `lis r11,-32110; lwz r11,-9788(r11)`
inline constexpr uint32_t kEntryBytes = 424;
inline constexpr uint32_t kPathOffset = 84;  // length byte; the text at +85 (`addi r3,r11,85` -> XexLoadImage)

struct Binding {
  uint32_t type = 0;   // the shot factory's type
  uint32_t index = 0;  // the item's index within its kind this start
  std::string file;    // "dllshot<name>.dll"
};

// The shot type of an item type (items.h types: subweapon 5, soul 6, dark magic 7, spell 8, glyph 9, spirit 10, beast
// 11), or -1 (no launcher: martial arts, and every kind that isn't a skill).
int32_t ShotTypeOf(uint32_t item_type);

// Sets this start's bindings (an empty list: none). Called once at launch, before the game's main thread runs.
void Set(const std::vector<Binding>& bindings);

// ---- a mod's own shot by its file (T-recomp-fork-enemy-slots step 6) ----
// A shot library built to run at any address has no number of its own: its built-in id is kNoId, which every such library
// shares, so no one is ever found by it. A request names one by a key instead: any id from kKeyFirst up that KeyFor gave
// for its file this start. Any number of files, one after the other; the same file always has the same key until the
// program ends, whatever the registry's order is. A key is never written to a file or sent: at another start, or on
// another PC, it is another file's.
// Nothing else has ids there: the game's, its DLC's and a script's are 16 bits, an enemy made from scratch has 0x10000 to
// 0x7FFFFFFF from its UUID (HoD Tools scratch/ownkind.py shot_id), and a library's own `li` gives 0 to 0x7FFF or, sign
// extended, 0xFFFF8000 up, where the keys end. [code] Such an id is negative to a signed comparison: the six callers of
// sub_82486AB0 only pass it on, and the type switches before them (sub_82487EF8, sub_8248A690) compare it unsigned, or
// (the weapon shots, sub_8248A0E0 and sub_8248B3F0) end in tests for equality.
inline constexpr uint32_t kNoId = 0xFFFFFFFFu, kKeyFirst = 0x80000000u, kKeyEnd = 0xFFFF8000u;
// The key of the shot module `file` ("dllshot<name>.dll", no folder; any case), given at the first ask, in the registry or
// not. 0: no name. Any thread.
uint32_t KeyFor(const std::string& file);

// ---- a mod's shot without a library (scriptenemy/modshots.h) ----
// It has a file name too, but no such file is there and the game's list has no entry for it. Asked for by its file (a
// binding, a key), its position is kOwnPlace + n, past the end of any list: the game goes on with a position that isn't
// negative, finds no entry there, and OpenHoD gives it the object and the entry (scriptenemy/shot.h MakeShot, ShotEntry).
inline constexpr uint32_t kOwnPlace = 0x40000000u, kOwnPlaceEnd = 0x80000000u;
constexpr bool IsOwnPlace(uint32_t place) { return place >= kOwnPlace && place < kOwnPlaceEnd; }
struct OwnShot {
  std::string file;   // "dllshot<name>.dll"
  uint32_t type = 0;  // the shot factory's type
};
// This start's, the n-th at kOwnPlace + n. Called once at launch, before the game's main thread runs.
void SetOwn(const std::vector<OwnShot>& shots);

// sub_82486AB0(type, id) with the bindings and the keys (of the entry's own type), a copy asked as its original: the registry
// entry's position, or -1. `base`: guest memory.
int64_t Lookup(uint8_t* base, uint32_t type, uint32_t id);
// The (type, id) the registry has the shot module `file` ("dllshot<name>.dll", no folder) under, the id its built-in one
// (kNoId: ask by KeyFor). False: not in it now.
bool KeyOfFile(uint8_t* base, const std::string& file, uint32_t* type, uint32_t* id);

// The spell that the registry shot `entry` teaches (Charlotte absorbing it, sub_8244B838), as an item id; 0: none, which is what
// she tests first. [code] A shot module says so in its GetInfo (entry +412, set) with the spell's index (+416), and both
// constructors keep index + 1861 at the shot's +280. A library without a number of its own has -1 there too (one `li` gives
// both): its spell is the mod's item that fires this module, the type 8 binding of its file. `table`: the game's type
// bases (items.h); an index past the stock spells gives an extension id, which the ports of that function's walks know.
inline constexpr uint32_t kSpellShot = 8;
uint32_t TaughtSpell(uint8_t* base, uint32_t entry, const uint32_t table[17]);

// ---- the shot of a mod's copy of one of the game's skills (items.json "shot_of"; shotcopies.h) ----
// [code] The factory sub_82487EF8(type, index) makes the exe's own shots by a switch on the index and asks the registry
// for the rest, so a copy's index makes nothing. It runs as the original instead (shots_game.cpp), and so does the
// resource preload sub_8248A690. A shot takes its power, element, flags and cost from the row of a (type, index): the
// base constructor sub_82534A18 keeps the pair at +360 / +356, and many shots write it out as numbers, when they are
// built, in their first update, or later for the shots they make themselves. So while the game runs a copy's shot, this
// thread knows the copy: the row lookups (sub_82533088, sub_82533878, sub_82533C60), the base constructor and the
// mastery a hit earns (sub_8245D008) get the copy's index wherever the original's is written, and every object the shot
// makes belongs to the copy too (by its handle, from the entity table's alloc to its free).
// Another player's game builds the shot from the same cast with its own number for the item, so it needs the mod too.
inline constexpr uint32_t kWeaponShot = 10;
struct Copy {
  uint32_t type = 0;      // the shot factory's type
  uint32_t index = 0;     // the copy's index within its kind this start
  uint32_t original = 0;  // the index of the game's item whose shot it fires
};
struct Firing;  // a copy, or an item bound to a module, and the shot it runs as
// Sets this start's copies, any number of them. Called once at launch, before the game's main thread runs.
void SetCopies(const std::vector<Copy>& copies);
bool AnyCopies();
// The copy (type, index) is, or null.
const Copy* CopyOf(uint32_t type, uint32_t index);
// The index whose shot (type, index) fires: a copy's original, else itself.
uint32_t ShotOf(uint32_t type, uint32_t index);
struct Pair {
  uint32_t type = 0, index = 0;
  bool operator==(const Pair&) const = default;
};
// Whose row (type, index) means on this thread now: the copy's, for its original's while its shot runs.
Pair RowOf(uint32_t type, uint32_t index);

// ---- the mastery of an item bound to a shot module (items.json "shot": T-recomp-fork-shot-module-mastery) ----
// [code] A registry shot's hit (sub_82490CF0) earns the mastery of the (type, index) its module's GetInfo names, a constant
// in the module and what its registry entry has at +0 / +4: an item bound to the module of one of the game's skills
// earned that skill's. So the thread knows a bound item's shot as it knows a copy's, and the award gets the item's index.
// Only the award: the module's power, element, flags and cost stay those of the pair it names itself.
bool AnyBindings();
// Whose mastery (type, index) earns on this thread now: the copy's or the bound item's, for its shot's while that runs.
Pair AwardOf(uint32_t type, uint32_t index);

// Another skill's shot that the original's cast makes in its place (Alucard's held Hellfire: soul 3's). A copy's cast makes it
// too, with the copy's row: the cast names it (castas.h) and says so while it runs on this thread, and the factory, asked
// for the copy, builds it. What the shot asks for by its own pair is the copy's row then.
class Instead {
 public:
  explicit Instead(Pair shot);
  ~Instead();
  Instead(const Instead&) = delete;
  Instead& operator=(const Instead&) = delete;

 private:
  Pair was_;
  bool had_;
};
// The shot the factory makes for (type, index): the cast's other one, once, else ShotOf's.
Pair TakeShot(uint32_t type, uint32_t index);
// Whose shot the object `handle` is by the pair it keeps: a copy's (type, index) read as the shot it runs.
Pair ShotOfObject(uint32_t handle, uint32_t type, uint32_t index);

// Around the factory: while it lives, what is made belongs to the copy (type, index), as the shot `shot` (TakeShot), or to
// the item bound to a module, as the pair the registry has that module under. Neither: nothing changes.
class Build {
 public:
  Build(uint8_t* base, uint32_t type, uint32_t index, Pair shot);
  ~Build();
  Build(const Build&) = delete;
  Build& operator=(const Build&) = delete;

 private:
  const Firing* was_;
};
// Around a function of one object (its handle): the copy it belongs to, or none.
class InObject {
 public:
  explicit InObject(uint32_t handle);
  ~InObject();
  InObject(const InObject&) = delete;
  InObject& operator=(const InObject&) = delete;

 private:
  const Firing* was_;
};
// The object loops' steps, where the place after a step is also reached without the one before it: EnterStep sets the
// object's copy, LeaveStep sets none.
void EnterStep(uint32_t handle);
void LeaveStep();
// A hit: the object's function called from inside another object's step. Always a pair.
void EnterHit(uint32_t handle);
void LeaveHit();
// The entity table gave out, or is about to take back, a handle.
void OnAlloc(uint32_t handle);
void OnFree(uint32_t handle);
// How many objects belong to copies now.
size_t OwnedObjects();

// The game's own search (sub_82486AB0 as it is), for the port and the tests.
int64_t StockLookup(uint8_t* base, uint32_t type, uint32_t id);

void ResetForTest();

}  // namespace hod::items::shots
