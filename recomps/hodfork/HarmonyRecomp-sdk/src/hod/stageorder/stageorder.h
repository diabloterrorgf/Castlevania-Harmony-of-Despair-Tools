// openhod: what a level's script changes in its stage, the same on every PC (rows T-editor-idea-script-switches,
// T-editor-idea-script-tiles; HoD Tools docs/research/OPENHOD_SCRIPT_STAGE_CHANGES.md).
//
// A script works doors, levers and lifts by the names its level gives them, and changes blocks. What it asks for is not a
// message that each PC acts on once, but an entry in a table that every PC holds and works towards:
//   - objects: a named object and what is wanted of it (on / off, the number of the order that said so);
//   - sensors: a lever, plate, search zone or enemy switch and its state, as the host sees it;
//   - blocks: a cell and the cell of the level as made that it shows instead, or air.
// Only the room's host changes the table (offline: this PC). It sends each order to the members (Encode; side channel
// kSideKind, reliable lane), who change theirs in the same order. A new host sends its whole table (a message with `whole`:
// every named object with what it is or should be there, and Snapshot): a member's becomes that one.
//
// Step says for one object what to send it now, from its state: the game's gimmicks ignore a message while they move, or
// answer it by where they are, so an order waits until the object can take it and is done once the state is reached. After
// that others (a player at the lever) may change it again.
//
// A lever works other objects, and so does a script: what is asked of a lever and of what it works is done in the order it was asked
// (May), each once the one before has come to rest. A door that is told while it moves only notes "once more", and doesn't take
// that back when it is told the first thing again: a lever pulled on, off, on within its door's move would leave it shut.
//
// The game glue (stageorder_game.cpp) reads the objects, sends the game's messages and writes the blocks. This part has no
// SDK or game headers: unit-tested natively (src/hod/tests/test_stageorder.cpp).
#pragma once

#include <compare>
#include <cstddef>
#include <cstdint>
#include <map>
#include <string>
#include <string_view>
#include <vector>

namespace hod::stageorder {

inline constexpr const char* kCapability = "stage-orders";   // side channel capability (side.h H5)
inline constexpr uint16_t kVersion = 1;
inline constexpr uint8_t kSideKind = 13;
inline constexpr uint8_t kWireVersion = 1;

// ---- objects
enum class Class : uint8_t {
  kNone = 0,
  kBossDoor,      // bossDoor
  kShutter,       // shutterV, shutterH
  kLift,          // moveFloor, moveFloor2
  kLight,         // light
  kPillar,        // firePillar (what on means is its own setting)
  kCeiling,       // ceilingEgypt, ceilingGuillotine, ceilingPocky: each order is one fall, then it goes up again
  kEraseWall,     // eraseWall: once and for good
  kLever,         // switch
  kPlate,         // footSwitch (read only)
  kSearch,        // searchSwitch (read only)
  kEnemySwitch,   // enemySwitch (read only)
};
Class ClassOf(std::string_view gimmick);   // the class of a placement's name (without its '+' marks)
constexpr bool Works(Class c) { return c != Class::kNone && c < Class::kPlate; }        // a script may work it
constexpr bool OnlyOn(Class c) { return c == Class::kCeiling || c == Class::kEraseWall; }   // it can't be taken back
constexpr bool Senses(Class c) { return c >= Class::kLever; }                            // hod.on("switched") tells of it

// A placement: the same on every PC (the level's file). x, y: its record's words as the game's gimmick make gets them
struct Key {
  std::string gimmick;
  int32_t x = 0, y = 0;
  auto operator<=>(const Key&) const = default;
};

// Where a lift stops (sub_8239CA60: +304 the point it was at last, +308 the one it is heading for, +265 it goes backwards).
// Every PC's lift stops at the same point facing the same way, whatever its lag: a running one goes on to `point`.
struct Stop {
  bool stands = false;   // the host's stands already, at x, y: every other one is put there at once
  bool back = false;     // which way it goes on later
  int32_t last = 0;      // stands: the point it was at last
  int32_t point = -1;    // the point to stop at; stands: the one it goes on to (-1: its path has ended or has no points)
  uint32_t x = 0, y = 0; // stands: its place, the floats' bits
  bool operator==(const Stop&) const = default;
};

// ---- orders
enum class Kind : uint8_t { kObject = 1, kSensor, kCopy, kClear, kRestore, kReport };
struct Order {
  Kind kind = Kind::kObject;
  // kObject, kSensor, kReport
  Key key;
  bool on = false;
  uint64_t number = 0;   // kObject: the order's own number (Number): two hosts never give the same one
  Stop stop;             // kObject, a lift told to stop
  // kCopy, kClear, kRestore: cells, x1 / y1 exclusive; kCopy: to = the area's new left top cell
  int32_t x0 = 0, y0 = 0, x1 = 0, y1 = 0, to_x = 0, to_y = 0;
  bool operator==(const Order&) const = default;
};
constexpr uint64_t Number(uint32_t host, uint32_t count) { return uint64_t(host) << 32 | count; }   // (host: its address, 0 offline)
// A block order lies inside a level of w x h cells
bool Inside(const Order& o, int32_t w, int32_t h);

struct Message {
  int32_t chapter = -1;   // the sender's running chapter (the receiver maps it by UUID: chsync)
  uint32_t run = 0;       // the stage run: the host's stage seed (0: not known)
  bool whole = false;     // a new host's whole table: what isn't in it goes back
  bool more = false;      // whole only: further parts follow
  std::vector<Order> orders;
  bool operator==(const Message&) const = default;
};
inline constexpr size_t kPartBytes = 8 * 1024;   // one message's bytes at most (as modmsg.h)
// The message, in as many parts as it takes (each a message of its own; at least one)
std::vector<std::vector<uint8_t>> Encode(const Message& m);
bool Decode(const uint8_t* data, size_t size, Message* out);   // one part; false: nothing Encode makes

// ---- the table
struct Want {
  bool on = false;
  uint64_t number = 0;
  Stop stop;
  // (this PC's own, from Follow; not on the wire)
  uint64_t turn = 0;      // a lever: the number of the order that turned it last (0: `number`)
  bool skipped = false;   // a lever: it was told the other thing before that, which this PC hasn't done
  uint64_t Turn() const { return turn ? turn : number; }
  bool operator==(const Want&) const = default;
};
struct Changes {
  std::vector<uint32_t> cells;                  // cells that show another one now (y * w + x), each once a call
  std::vector<std::pair<Key, bool>> sensors;    // sensors that changed
  void Clear() { cells.clear(), sensors.clear(); }
};
inline constexpr uint32_t kAsMade = 0;          // a cell's entry: itself, as the level was made
inline constexpr uint32_t kAir = 0xFFFFFFFFu;   // ... nothing; else 1 + the cell it shows

class Table {
 public:
  // A stage run begins: everything as made. The size in cells (0 x 0: not known yet: no block orders)
  void Reset(int32_t w, int32_t h);
  int32_t width() const { return w_; }
  int32_t height() const { return h_; }
  // One order of the host's (kReport is none: false). False: outside the level, nothing changed
  bool Apply(const Order& o, Changes* out);
  // The sensors and blocks as orders that make them from nothing (the objects: from what they are, stageorder_game.cpp)
  std::vector<Order> Snapshot() const;
  // Another table takes this one's place (a new host's)
  void Replace(const std::vector<Order>& whole, Changes* out);

  const std::map<Key, Want>& objects() const { return objects_; }
  Want* object(const Key& k) {
    const auto it = objects_.find(k);
    return it == objects_.end() ? nullptr : &it->second;
  }
  const std::map<Key, bool>& sensors() const { return sensors_; }
  uint32_t shown(uint32_t cell) const { return cell < shown_.size() ? shown_[cell] : kAsMade; }
  bool blocks_changed() const { return !shown_.empty(); }

 private:
  void Set(uint32_t cell, uint32_t v, Changes* out);
  int32_t w_ = 0, h_ = 0;
  std::map<Key, Want> objects_;
  std::map<Key, bool> sensors_;
  std::vector<uint32_t> shown_;   // empty until a block changes
};

// ---- one object, one frame
struct See {              // an object's state (the glue reads it: stageorder_game.cpp kFields)
  bool idle = true;       // it takes a message now (its state machine rests, none is pending)
  bool state = false;     // on / open / running / lit / gone / pulled
  bool dead = false;      // it can't change any more (a lever for one use, used)
  int32_t point = -1;     // a lift: the path point it is heading for (-1: its path has ended or has no points)
  bool turns = false;     // it is on its way to the other state, or about to be
  bool Goes() const { return state != turns; }   // what it is once it rests
};
struct Progress {         // what this PC has done for an object
  uint64_t done = 0;      // the last order that is done
  uint64_t sent = 0;      // the last order a message was sent for
};
enum class Act : uint8_t {
  kNone,
  kOn, kOff, kTrigger,   // the game's message to send it now (522 on / off, 521)
  kStopAt,               // a running lift: it stops when it comes to Want::stop's point
  kPlace,                // a lift: put it where Want::stop says, standing
  kAgain,                // a lever that is as it should be: what it works hears it once more (the pulls between were skipped)
};
Act Step(Class c, const Want& w, const See& s, Progress* p);
// hod.switch without on / off: what it should be, from the open order or the state
bool Flipped(Class c, const Want* w, const See& s, const Progress& p);

// ---- the stage's objects together
struct Part {
  Class cls = Class::kNone;
  See see;
  const Want* want = nullptr;     // null: no order
  Progress progress;
  std::vector<size_t> works;      // a lever: the objects it works (places in the vector of all)
  bool Open() const { return want && progress.done != want->number; }
};
// Object i gets a new order `now` in place of all[i].want: what the levers of faster PCs did in between
void Follow(const std::vector<Part>& all, size_t i, Want* now);
// Object i may do its open order now: nothing linked to it (what it works, what works it, the other levers of what it works) has an
// older one open, and all that rests
bool May(const std::vector<Part>& all, size_t i);
// What a lever works has come to rest (a door, a light, another lever and what that one works)
bool WorkRests(const std::vector<Part>& all, size_t lever);
// The levers that tell what they work once more when lever i does (kAgain): i, and each one it works that is as it is told
std::vector<size_t> Again(const std::vector<Part>& all, size_t i);
// What object i is once everything that is under way or ordered here is done
bool Ends(const std::vector<Part>& all, size_t i);

}  // namespace hod::stageorder
