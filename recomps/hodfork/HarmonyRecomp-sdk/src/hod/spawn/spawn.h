// openhod: enemies spawned at run time (row T-recomp-fork-spawn-enemy; HoD Tools docs/research/OPENHOD_SPAWN_ENEMY.md).
//
// A mod (Lua hod.spawn_enemy, WASM spawn_enemy) or a game API client (entity.spawn) asks for an enemy kind at a stage
// point. The request is checked and queued here (any thread) and answered by a ticket; the game glue
// (spawn_game.cpp) drains the queue on the game's own thread at one fixed point, the stage task's update entry (hook
// stage_update), only while the stage plays (its state machine 82479998 in state 11, after the stage-start activation
// pass 8224CE60 of state 10), and calls the game's own spawn sub_8224C478 (the fork's copy-port) with activate = 1. So
// nothing spawns while an enemy or the enemy manager runs, and a spawned enemy is active like a placed one.
//
//   - Kinds: an enemy record name (the set file's 16-byte name, e.g. "zombi", a clone "zombi.011", a DLC "DLL_FCzombi")
//     or the record's UUID text. Only the stage's declared kinds: every kind the spawn made in this stage (placements,
//     chest mimics, summons) and the kinds of the mods' `spawn <kind>` lines (a level script's for its chapter only).
//   - Only in mod chapters (not 0-11: the base game's stages stay stock), never a boss class or a copy of one (their
//     own net-id and type-10 rules), never a kind with no record (it would count no kill).
//   - Online (capability kCapability on every member): only the host drains its requests; after each spawn it sends
//     SPN (Encode) on the side channel's reliable lane, and every guest makes the same spawn in the same order at its
//     own drain, with the host's net id (NetIdFor: the copy-port's net-id edit), so later records reach the same
//     enemy on every PC. A guest's own requests are refused ("not host").
//
// No SDK or game headers: unit-tested natively (src/hod/tests/test_spawn.cpp). Game state comes in as Facts.
#pragma once

#include <cstddef>
#include <cstdint>
#include <iterator>
#include <string>
#include <vector>

namespace hod::spawn {

inline constexpr const char* kCapability = "spawn";   // side channel capability (side.h H5)
inline constexpr uint16_t kVersion = 4;                 // (2: SPN names its stage run, kSpnVersion 2; 3: the room's host spawns, not the group's; 4: children, letgo.h)
inline constexpr size_t kNameMax = 15;                 // a record name: at most 15 letters (16 bytes with the NUL)

enum class Why : uint8_t {
  kOk = 0,
  kNoStage,         // not in a stage
  kOfficial,        // an official chapter (0-11)
  kNotHost,         // online, and this PC is not the host
  kNoPeerSupport,   // online, and a member lacks the "spawn" capability
  kBadKind,         // not a record name or a UUID
  kNotDeclared,     // not a kind this stage placed or a mod declared
  kNoRecord,        // no enemy record (no stats, no kill count)
  kBoss,            // a boss class or a copy of one
  kOutside,         // x, y outside the stage map
  kQueueFull,   // (not given any more: the queue has no count; the numbers after it are the API's)
  kListFull,        // refused by the spawn: the list is at its cap, or no room is left (admit.h)
  kFailed,          // the spawn could not be called or made nothing
  kStageEnded,      // the stage ended before the request was drained
};
const char* WhyText(Why w);   // a short English line ("not declared in this stage")

// What the game glue reads each frame (any thread may read them through the core; tests set them).
struct Facts {
  bool in_stage = false;      // between the stage task's enter and leave
  bool mod_chapter = false;   // the running chapter is not an official one (0-11)
  int32_t chapter = -1;       // the running chapter (-1: unknown)
  uint32_t package = 0;       // its package (0: unknown)
  int32_t w_px = 0, h_px = 0; // the stage map in pixels (0: unknown: not checked)
  bool online = false;        // in an online group
  bool host = false;          // this PC is the room's host (room.h RoomHost)
  bool peers_ok = false;      // every member has kCapability at kVersion
  uint32_t list_used = 0;     // the stage's enemy list: every enemy created this stage (dead ones too)
  uint32_t list_cap = 0;      // the last `used` that still lets one in (online the number the PCs settled); 0: none, free room decides (admit.h)
};
void SetFacts(const Facts& f);
Facts GetFacts();

// ---- the stage's declared kinds
struct Record {
  std::string name;        // the record name (record +0x50)
  uint8_t uuid[16] = {};   // its UUID (all 0: none known)
  bool has_uuid = false;
  bool official = false;   // the base game's or an official DLC's
  uint32_t package = 0;    // the package it is from (0: not known)
};
// The run's records (name, UUID), read by the glue from the record map when a stage starts.
void SetRecords(std::vector<Record> recs);
// A kind the spawn made in this stage (the spawn port, any thread): declared
void AddPlaced(const char* name, size_t n);
// The mods' `spawn` lines (the behaviour engine at its load): chapter -1 = every mod chapter, else that chapter only
void SetModKinds(std::vector<std::pair<int32_t, std::string>> kinds);
// Stage enter and leave: the placed kinds and the queue go (queued requests answer kStageEnded)
void ResetStage();

// A kind's text as a record name: the name itself, or the record whose UUID the text is. False: *why says.
// An enemy in several packages has a record in each (each with its own pictures and script): the one this stage placed, else
// the one of the running chapter's package, else the first.
bool Resolve(const std::string& kind, std::string* name, uint8_t uuid[16], bool* has_uuid, Why* why);
// The record of a name (false: none this run). Any thread.
bool RecordOf(const std::string& name, Record* out);
// The record name a copy was made from, as the tools name their copies: "<class>.NNN" its class, a case flip of an
// official DLC enemy's name that one, a record with a runs line (enemyruns.h) the official enemy whose module it runs. Every
// other name is its own (an enemy's own module says nothing of its source).
std::string BaseOf(const std::string& name);
// What answers for a record's module (enemyruns::ModuleOf; set once, before the first stage). None: its own name.
void SetModuleOf(std::string (*module_of)(const std::string& name));
// Whether a record name is a boss class or a copy of one ("<class>.NNN", ids are the class's base)
bool IsBossName(const std::string& name);
// The game's Medusa Head and the DLC's R. Medusa start at an end of their spawner's area, wherever they were made, and come in again at
// either end after each flight; without one that is 0, 0, the stage's top left corner. So one that is made alone gets an area: kFlight px
// from its place, the way it looks. `width` of the stage in px (0: not known): the area ends there; a place with less than kFlightLeast
// before it (the narrowest of the game's own) gets the other side, and the head flies that way.
inline constexpr int32_t kFlight = 480, kFlightLeast = 208;
struct FieldWrite {
  uint32_t at = 0;      // from the enemy's object
  uint32_t value = 0;   // as the game reads it (a float's bits)
  uint8_t bytes = 4;
};
// What its object needs for that; nothing for every other enemy. base: BaseOf its record's name. The Medusa Head's first state draws an
// end of her area by chance (and sets her look, by the spawn's param): `now` it is the one point where she was made, and `then`, once
// that state has run (+kHeadStateAt isn't 0 any more), the real one, before she sets off.
inline constexpr uint32_t kHeadStateAt = 62372;
struct AreaWrites {
  std::vector<FieldWrite> now, then;
};
AreaWrites AreaOf(const std::string& base, int32_t x, int32_t y, uint8_t facing, int32_t width);
// Whether the name is declared in the running stage (placed, or a mod's line for this chapter or every chapter)
bool Declared(const std::string& name);

// ---- requests
inline constexpr uint16_t kNoParent = 0xFFFF;
struct Request {
  uint32_t ticket = 0;
  std::string name;   // the record name, resolved
  uint8_t uuid[16] = {};
  bool has_uuid = false;
  int32_t x = 0, y = 0;   // stage pixels
  uint8_t facing = 1;     // 0 left, 1 right (the spawn's r6: sub_8223FFF0, as a placement's own word)
  uint32_t param = 0;     // the placement's parameter word (the spawn's r7)
  // an enemy's child (letgo.h): its parent's net id (kNoParent: none), the entry of its kind's list, who asked and his number
  uint16_t parent = kNoParent, entry = 0;
  uint32_t asker = 0, number = 0;
};
// Any thread. Every check that can be made now; a ticket (> 0) or 0 with *why.
uint32_t Push(const std::string& kind, int32_t x, int32_t y, int facing, uint32_t param, Why* why);
// An enemy's child as a request for this frame's drain. enemy: a record's name, or a UUID's text. Its parent's data name the kind, so nothing has to declare it, and who
// makes it is settled (letgo.h). False: *why says
bool ChildRequest(const std::string& enemy, int32_t x, int32_t y, uint8_t facing, Request* out, Why* why);
// The drain (game thread): every queued request, oldest first
std::vector<Request> Take();
// A drained request's answer
void Done(uint32_t ticket, uint32_t handle, uint32_t obj, uint16_t net_id);
void Refuse(uint32_t ticket, Why why);

enum class State : uint8_t { kUnknown = 0, kPending, kDone, kRefused };
struct Answer {
  State state = State::kUnknown;
  uint32_t handle = 0, obj = 0;   // kDone: the entity handle and the object it named then
  uint16_t net_id = 0;
  Why why = Why::kOk;             // kRefused
};
// A ticket's answer (kUnknown: never given, or forgotten: the last kKeep answers are kept)
inline constexpr int kKeep = 0xFFFF;   // (as many as live objects can be: a wave's own answers are all there)
Answer Query(uint32_t ticket);
// Stage use: the spawns this stage (since ResetStage) made, refused
struct Counts {
  uint32_t made = 0, refused = 0, applied = 0, id_fixed = 0;
};
Counts StageCounts();
void CountApplied(bool id_fixed);   // (a guest applied an SPN; its counter differed from the host's)

// ---- online: SPN, the host's spawn for the guests (side channel kind kSideKind, reliable lane)
inline constexpr uint8_t kSideKind = 7;
inline constexpr uint8_t kSpnVersion = 3;
struct Spn {
  uint32_t seq = 0;        // the host's SPN number this start (guests apply in this order)
  int32_t chapter = -1;    // the host's running chapter (the guest maps it by UUID: chsync)
  uint16_t net_id = 0;     // the first net id the host's call gave (EndCall)
  char name[16] = {};      // the record name (NUL-padded)
  uint8_t uuid[16] = {};   // its UUID (all 0: none; the guest then takes the name)
  int32_t x = 0, y = 0;
  uint8_t facing = 0;
  uint32_t param = 0;
  uint32_t run = 0;        // the stage run: the host's stage seed (a new one at every stage start; 0: not known)
  uint16_t parent = kNoParent, entry = 0;   // (3) as Request's: every PC counts an enemy's children (letgo.h)
  uint32_t asker = 0, number = 0;
};
// Whether an SPN belongs to this PC's stage run: `chapter` its chapter in this PC's numbers, `here` / `run_here` the
// running chapter and stage seed. A late SPN of the run before a same-stage restart has the chapter, not the seed. A
// seed not known on either side (0) is not compared.
enum class Fit : uint8_t { kYes, kOtherChapter, kOtherRun };
Fit SpnFits(const Spn& s, int32_t chapter, int32_t here, uint32_t run_here);
inline constexpr size_t kSpnBytes = 1 + 4 + 4 + 2 + 16 + 16 + 4 + 4 + 1 + 4 + 4 + 2 + 2 + 4 + 4;   // version first
std::vector<uint8_t> Encode(const Spn& s);   // big-endian words
bool Decode(const uint8_t* data, size_t size, Spn* out);
// Whether a guest may make what an SPN says: only the room's host spawns (as Push asks), and what it sends is what Push
// lets it send. kOk, else why not. `name` is the record name here, `f` this PC's stage.
Why SpnAllowed(const Spn& s, const std::string& name, bool from_host, const Facts& f);

// A guest's SPNs from the side channel, held in order until its stage plays (a long load: every one the host sends
// meanwhile). Only memory bounds them: past `max_bytes` a new one is lost, and Add says so. The caller locks.
struct HeldSpn {
  uint32_t from = 0;
  Spn spn;
  uint64_t since = 0;  // when it first waited for its sender to be the host here (ms, 0: it hasn't)
  // The room's host left, and its follower may know it seconds before this PC does: its spawns wait here. False: no more.
  static constexpr uint64_t kNewHostMs = 30000;
  bool MayWait(uint64_t now_ms) {
    if (since == 0) since = now_ms ? now_ms : 1;
    return now_ms - since < kNewHostMs;
  }
};
class HeldSpns {
 public:
  static constexpr size_t kMaxBytes = size_t{64} << 20;   // (some 700,000 spawns)
  explicit HeldSpns(size_t max_bytes = kMaxBytes) : max_(max_bytes / sizeof(HeldSpn)) {}
  bool Add(uint32_t from, const Spn& spn) {
    if (held_.size() >= max_) {
      ++lost_;
      return false;
    }
    held_.push_back({from, spn});
    return true;
  }
  // Everything held, oldest first; *lost = how many found no room since the last Take
  std::vector<HeldSpn> Take(uint64_t* lost) {
    std::vector<HeldSpn> out;
    out.swap(held_);
    *lost = lost_;
    lost_ = 0;
    return out;
  }
  // Those that wait on, back in front of what came since
  void Return(std::vector<HeldSpn> waiting) {
    waiting.insert(waiting.end(), std::make_move_iterator(held_.begin()), std::make_move_iterator(held_.end()));
    held_ = std::move(waiting);
  }

 private:
  size_t max_;
  std::vector<HeldSpn> held_;
  uint64_t lost_ = 0;
};

// ---- the net id a spawn takes (the copy-port's edit at the spawn's net-id store, sub_8224C478 loc_8224C834)
// counter: the enemy manager's counter +648 (the id the game would give); returns the id to store, and the counter
// follows it. A run-time call (BeginCall .. EndCall, the glue's own thread) records the first id it gave: an enemy that
// spawns others in its set-up (vt+0x4C, e.g. fu_sg) gives them ids before its own, in the same order on every PC. A
// guest applying an SPN gives the host's first id to that first store, so the call's ids all match the host's.
uint32_t NetIdFor(uint32_t counter);
void BeginCall(bool override_first, uint16_t first);
bool EndCall(uint16_t* first);   // false: the call stored no net id (nothing made)
// A run-time call is running on this thread: the spawn port skips the boss rows' and paths' placement match
bool RunTime();
// ... and it makes an enemy the host has made already (a guest applying an SPN)
bool HostsCopy();

}  // namespace hod::spawn
