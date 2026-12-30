// openhod: an enemy held or thrown by a player (row T-recomp-fork-enemy-grab; HoD Tools
// docs/research/OPENHOD_ENEMY_GRAB.md, §1.3 first). The core: the table of held and thrown enemies, which enemies can
// be taken (with a reason per refusal), the mover of a thrown one, and the per-throw hit list.
//
// - With nobody grabbing, Any() is false (one atomic load) and every enemy runs exactly its own code.
// - Threads: entries are added, thrown and released only at the drain (the stage task's update, before any object
//   updates). An enemy's own entry is stepped by the one worker that runs its think (Copy, then Commit). The lock covers
//   the table only, never a call into the game.
// - Hits are not made here (behaviour/bh_grab.h makes them, hod.strike's way). The four moments that can hurt the grabbed enemy itself (the grab, the
//   throw, its landing, each enemy it hits: §2.4) are events with their amount. A strike made for a throw or a moment is
//   named with NoteFlight / NoteOwn; RefuseHit then answers, for each enemy it meets, whether the game may take it.
//
// No SDK or game headers: unit-tested natively (src/hod/tests/test_grab.cpp). The game side is grab_game.cpp.
#pragma once

#include <array>
#include <atomic>
#include <cstddef>
#include <cstdint>
#include <vector>

namespace hod::grab {

// ---- which enemies
enum class Why : uint8_t {
  kOk = 0,
  kNoStage,
  kOnline,     // online, and not every player's build can (or no net rules are set: SetNet)
  kNoPlayer,   // not a live player of this PC
  kNotEnemy,
  kBoss,       // not yet (step 7)
  kParts,      // several objects, or a class that has not been checked: not yet (step 7)
  kFixed,      // it belongs to its spot; the author can allow it
  kDying,
  kHidden,     // nothing of it can be hit now
  kStoned,
  kInactive,   // not started yet
  kHeld,       // held or thrown already
  kBusy,       // it is holding a player
  kHandsFull,  // the player holds another one
  kNotHeld,    // (throw, release) the player holds nothing
  kBadArgs,
  kNotAllowed, // the author said no ("Can be grabbed": no, per enemy type or per placement: grab_switch.h)
};
const char* WhyText(Why w);   // the words a script gets ("boss", "parts" ...)

// A class's row: by vtable, every class not listed is refused (kParts). points: where the class keeps its own places of
// its sprites, which move with the enemy (x, y floats); busy: the word that is not 0 while it holds a player.
struct ClassRule {
  uint32_t vtable = 0;
  const char* name = "";
  Why why = Why::kParts;
  uint32_t points_at = 0, points_stride = 0, points_list = 0;   // points_list: the sprite list's offset (begin +4, end +8)
  int points_skip = 0;                                          // sprites of that list without a place of their own
  uint32_t busy_at = 0, busy_mask = 0xFFFFFFFF;
  // A boss class opened for grabbing (§6 step 7, one at a time): its boss byte and its boss name do not refuse it
  bool boss_open = false;
  // Its per-frame extras (vt+0x6C, which the base update calls after the move) keep running while it is held or thrown:
  // what it gets from the net and the timers of the players it holds go on (Astarte: OPENHOD_ENEMY_GRAB.md §6.1)
  bool extras_held = false;
  // The offsets in the object of the net point its think eases it to or snaps it to on the guests (net_to the end point,
  // net_from the start offset; Death +0xFC4C and +0xFC44, Brauner +0xF560 and +0xF3B8: OPENHOD_ENEMY_GRAB.md §6.1); 0
  // none. Set to "no point" when a hold starts and when it ends, so a point another PC sent before the grab or during it
  // never pulls it back to its old place
  uint32_t net_to = 0, net_from = 0;
  // A word that is 0 (under intro_mask) while its intro runs (its think's state; Brauner +0xF3A4): refused as "not
  // active" until its fight has started; 0 none
  uint32_t intro_at = 0, intro_mask = 0xFFFFFFFF;
  // It has a waiting state in which its own think makes it fall wherever no floor is right under it, with its collision
  // off, so through every floor (Brauner: 8226B218, grab_ports.cpp). Once put down by a grab it keeps its height there
  // (PutDown)
  bool falls = false;
  // Its think's state word, and the states (bit n: state n) in which it is refused: its intro ("not active"); an attack
  // or a move a hold would tear apart ("busy": it holds a player, a beam of its own burns on, a leap back to a height)
  uint32_t state_at = 0;
  uint64_t states_intro = 0, states_busy = 0;
  // Its think's state when that is a function (the Final Guard's), and the functions in which it is refused as above
  uint32_t fn_at = 0;
  std::array<uint32_t, 5> fns_intro{}, fns_busy{};
  // A byte that is 0 while a leap of its own runs with its gravity off ("busy"); 0 none
  uint32_t ground_at = 0;
  // Where its body shows when it is no body record of the base's (+452 stays -1 there: its boxes are in lists of its
  // own): a byte, or a half word (shown_half), of at least shown_min. 0: the body record
  uint32_t shown_at = 0, shown_min = 1;
  bool shown_half = false;
  // A byte its think sets once a player is near: its joints get boxes of their own then instead of the one body box (+452
  // stays -1), and only its think asks them for hits. It has a body all the same, and a hold clears the byte: the body box
  // is there again, so it can be hit in the hand. 0 none
  uint32_t near_at = 0;
  // How far its feet are below its position, and half its width, px (bosses stand high above their feet, most without
  // probe points). own_points: its own feet and wall points say it when it has some. 0: the body as every enemy's
  int stand = 0, half = 0;
  bool own_points = false;
  // Lists of its boxes (begin +4, end +8: record numbers) its own think asks for the players' hits, the second only when
  // the first gave none: asked by our step while it is held; 0 none
  uint32_t hits_at = 0, hits_then_at = 0;
  // It has a body whenever its states don't say otherwise: its boxes are in a list of its own that is empty when a grab
  // looks (its vt+0x1C asks them for hits and clears it, in a hold too: Glasya Labolas)
  bool bodied = false;
  // A function of its own that asks for its hits, only called by its think (the Final Guard 823106A0): our step does
  uint32_t hits_call = 0;
  // A function of its own to run each frame while held (r3 the enemy, f1 the frame time), without its extras: 0 none
  uint32_t held_call = 0;
  // Places of its parts in the world, each three points 8 bytes apart (home, now, where
  // it flies to), that move with it
  uint32_t parts_at = 0, parts_stride = 0, parts = 0;
  // The pointer to its jointed model: we move it with the enemy each step of a hold and at its end. Its body is drawn at
  // the model's place and its hit boxes lie there, and most of these classes move the model in their think only, which does
  // not run in a hold. Some thinks take the enemy's place from the model, from the whole pixel its planted foot stands on:
  // that pixel stays at the right distance (Entry::model). The game's own moves drop each frame's fraction of a pixel, and
  // the next think would put the enemy back by all of them.
  // model_apart: the model's place is not the enemy's but lies apart from it (it bobs over it)
  uint32_t model_at = 0;
  bool model_apart = false;
  // One more point in the world that moves with it (Dullahan's head, a sprite of its own); 0 none
  uint32_t spot_at = 0;
  // A second net point, for a class that takes the point from its message first (net_to) and uses it later (net_to2).
  // net_here: "no point" is not known to it: the end point is its own place then, the offset 0
  uint32_t net_to2 = 0, net_from2 = 0;
  bool net_here = false;
  // A choice of the host for its next move, with the place of the model's foot pixel on the host, where its think puts the
  // model. choice_at: the byte that one came and is not read yet (only on another PC): cleared when a hold starts and when
  // it ends, the next one is for the new place. choice_to: the place (two floats) of the one it waits with: where the
  // pixel is now (choice_own: the place is the enemy's own). Its flag (choice_read, a byte) stays: on the host that is its
  // own leave to go on. again: put down while it waits without one, it goes back to where the PC that owns it now
  // chooses, or nobody would: the grab can have made another PC its owner. 0 none
  uint32_t choice_at = 0, choice_to = 0, choice_read = 0;
  bool choice_own = false;
  enum class Again : uint8_t { kNone = 0, kDullahan, kFinal } again = Again::kNone;
  // Where it keeps the room it fights in (a half word, 823C3150's answer): the one it is put down in; 0 none
  uint32_t room_at = 0;
  // It can't be lost: over a pit it is not let go, and thrown into one it is back at its last free spot (a form of a
  // boss whose death makes the next form where it died; a boss that would fall for good)
  bool keep = false;
  // Put down by a grab it flies to its next place of attack by itself (the Puppet Master: grab_ports.cpp sub_822AF728)
  bool flies_back = false;
  // No enemy the players see: it makes them and stands where the present one is (Dracula's controller)
  bool shell = false;
  // A DLC enemy with a row of its own (DlcRuleOf): the offsets above and below are in its module's object then, but
  // ground_at
  bool dlc = false;
  // A byte that is 0 while states_busy do not count (the state word keeps its last attack: Legion); 0 none
  uint32_t on_at = 0;
  // Points 8 bytes apart its think takes its place from: its place when it is put down. ease_at: a byte, cleared then,
  // that has the guests eased from the first to the second. queue_at: the host's choices not used yet (a list, each with
  // the host's place then): with its place from then on (Queen Medusa)
  uint32_t places_at = 0, places = 0, ease_at = 0, queue_at = 0;
  // What its next thinks need where it was put down (grab_game.cpp PutDownStep): kHome Ryukotsuki, kRoom R. The Count
  enum class After : uint8_t { kNone = 0, kHome, kRoom } after = After::kNone;
};
const ClassRule* RuleOf(uint32_t vtable);
// The row of a DLC enemy's module, by three functions of its object's class (the low halves of vt+20, +24 and +332: a
// module lies on a 64 KiB border, so a copy of it has the same); null: it needs none
const ClassRule* DlcRuleOf(uint32_t vt20, uint32_t vt24, uint32_t vt332);
size_t RuleCount();

// The authors' switch "Can be grabbed" (§3, step 5; grab_switch.h reads it): kDefault the rule table's answer, kYes
// also opens a "fixed" kind, kNo refuses any kind. A "not yet" row (boss, parts) stays refused either way.
enum class Allow : uint8_t { kDefault = 0, kYes, kNo };
const char* AllowText(Allow a);   // "default", "yes", "no"

struct EnemyFacts {
  uint32_t vtable = 0;
  Allow allow = Allow::kDefault;   // the nearer of the placement's and the type's switch (grab_switch.h Nearer)
  bool boss = false;        // the boss byte, or a boss's record name (refused unless its class is boss_open)
  bool started = false;     // +278 and +279
  bool body = false;        // a body record this frame (+452)
  bool dying = false, stoned = false;
  bool busy = false;        // ClassRule::busy_at's word; states_busy, ground_at
  bool intro = false;       // ClassRule::intro_at's word is 0, or states_intro: its intro runs (refused as not active)
  const ClassRule* rule = nullptr;   // its row when that is not its vtable's (a DLC enemy's)
};
// The order: boss / parts (a "not yet" row: nothing opens it), then the author's no (kNotAllowed), then fixed (open with
// f.allow kYes, or allow_fixed: the grabber's PC checked it already, online), then the enemy's state now.
Why Check(const EnemyFacts& f, bool allow_fixed = false);

// ---- the mover
struct Point {
  float x = 0, y = 0;
};
// An enemy's model: how far its place lies from the enemy's, and its planted foot's pixel from the model's place
struct ModelAt {
  Point apart, foot;
};
// The enemy's own probe points, px from its position (as the game's own move uses them)
struct Body {
  int nfeet = 0, nwall = 0, nhead = 0;
  std::array<Point, 3> feet;
  std::array<Point, 11> wall;   // x as a magnitude: asked on both sides
  std::array<Point, 2> head;
  float HalfWidth() const;
  float Top() const;
  float Feet() const;   // the lowest of its feet points
};
// The game's collision questions at a pixel (its own signs): Floor <= 0 (how far up the free row is; one-way floors
// and slopes too), Ceiling >= 0, WallLeft >= 0, WallRight <= 0; 0: free
struct Probe {
  virtual ~Probe() = default;
  virtual int Floor(int x, int y) = 0;
  virtual int Ceiling(int x, int y) = 0;
  virtual int WallLeft(int x, int y) = 0;
  virtual int WallRight(int x, int y) = 0;
};
// A body for a rectangle around the position (l, t < 0 < r, b), as the game's walkers have theirs
Body BodyOfRect(int l, int t, int r, int b);
// Some floor is under its feet, down to the stage's bottom (h: the stage in pixels; 0: unknown, taken as yes)
bool AboveFloor(const Body& b, float x, float y, float h, Probe& p);
// The row a walker stands on at x, from y down (h: the stage in pixels); false: no floor
bool StandRow(float x, float y, float h, Probe& p, int* row);
// The room around a spot, in the game's 16 px cells: the row to stand on, the first free row under the ceiling (0: open),
// and as far to both sides as that floor goes on with nothing in the way (at least the cell of the spot). False: no floor
struct Room {
  int floor = 0, top = 0, left = 0, right = 0;   // right: the last pixel
  int Cells() const { return (right - left + 1) / 16; }
};
bool RoomAt(float x, float y, float w, float h, Probe& p, Room* out);
// Nothing of the body is inside a wall, floor or ceiling (an enemy standing on a floor is free)
bool BodyFree(const Body& b, float x, float y, Probe& p);

inline constexpr float kGravity = 600.0f;      // px/s^2 at gravity 1 (the game's own k * 600 * dt)
inline constexpr float kMaxSpeed = 1200.0f;    // px/s
inline constexpr float kMaxStep = 8.0f;        // px of one step of the mover
inline constexpr float kMaxFrame = 0.1f;       // s: a longer frame moves as this
inline constexpr float kMaxThrowTime = 3.0f, kMaxHoldTime = 30.0f, kHoldTime = 5.0f;

enum class Surface : uint8_t { kFloor, kWall, kCeiling };
const char* SurfaceText(Surface s);

struct Flight {
  float x = 0, y = 0, vx = 0, vy = 0;
  float gravity = 1;       // times kGravity
  float time_left = kMaxThrowTime;
  float bounce = 0;        // 0: stops at a wall; else once: the share of the speed kept
  bool bounced = false;
  // What the last Move touched, in order, each once (the stage's left and right edges: a wall, its top: a ceiling)
  int ntouched = 0;
  std::array<Surface, 3> touched{};
  void Touch(Surface s);
};
enum class Fly : uint8_t { kFlying, kLanded, kWall, kTime, kPit };
// One frame. w, h: the stage in pixels (0: unknown). Afterwards x, y is a free spot whenever it was one before.
Fly Move(Flight& f, const Body& b, float w, float h, float dt, Probe& p);

// ---- the table
enum class Mode : uint8_t { kCarry, kRide };
enum class State : uint8_t { kHeld, kThrown };
enum class End : uint8_t {
  kReleased, kLanded, kWall, kHit, kTime, kHurt, kPlayerDied, kEnemyDied, kTaken, kStageEnd, kModOff, kLeft
};
const char* EndText(End e);   // the reason a script gets ("released", "landed" ...)

struct HoldArgs {
  Mode mode = Mode::kCarry;
  float x = 0, y = 0;       // carry: from the player's feet, mirrored with the facing; ride: the player from its top
  float time = kHoldTime;
  bool freeze = true;       // its picture stands still
  bool keep_on_hurt = false;
  float grab_damage = 0;    // to the enemy, at the grab
};
struct ThrowArgs {
  float vx = 0, vy = 0, gravity = 1, time = kMaxThrowTime, bounce = 0;
  bool through = true;      // flies on through an enemy it hits; false: that is a wall to it
  uint32_t elements = 0;
  // Damage (0: none). To the thrown enemy: at the throw, at its landing (by Surface), for each enemy it hits
  float throw_damage = 0;
  std::array<float, 3> land_damage{};
  float hit_damage = 0;
  float target_damage = 0;  // to each enemy it hits
};
bool Valid(const HoldArgs& a);
bool Valid(const ThrowArgs& a);

struct PartPlay {
  uint32_t part = 0, play = 0;   // a sprite and its play word (+76) before the grab
};
struct Entry {
  uint32_t serial = 0;       // this grab's own number (never 0)
  uint32_t enemy = 0, obj = 0;
  uint32_t player = 0;
  State state = State::kHeld;
  HoldArgs hold;
  ThrowArgs thrown;
  Flight flight;             // flight.x / y: where the enemy is (held too)
  bool free = true;          // that is a free spot
  float free_x = 0, free_y = 0;   // the last free spot
  float time_left = 0;       // while held
  float vx = 0, vy = 0;      // its own speed before the grab
  bool hit_lock = false;     // the player's hit lock as last seen (PlayerHit)
  // The table's own (Commit keeps them): the landing was told; it hit an enemy that stops it (TakeStop)
  bool landed = false, stop = false;
  // Online (src/online/game/grabsync.h). remote: a copy of another PC's grab: that PC decides, here it only moves.
  // pending: this PC's grab waits for the enemy's owner: no events and no throw before Confirm (queued: one waits)
  bool remote = false, pending = false, queued = false;
  ModelAt model;             // where its model lies (ClassRule::model_at)
  // One of the game's breakable things (grab_game.cpp GrabThing: a candle, an urn ...), no enemy: `enemy` is its entity
  // handle, flight.x / y the middle of its bottom edge, model.apart its own place from there. It has no HP: whatever
  // ends a grab that counted breaks it, and nothing can hit it before. A grab that never counted puts it back (home)
  bool thing = false;
  float w = 0, h = 0;        // its size, px
  Point home;
  int nparts = 0;
  std::array<PartPlay, 32> parts;
};

extern std::atomic<int> g_count;
inline bool Any() { return g_count.load(std::memory_order_acquire) != 0; }

// The drain (one thread). Hold: kHeld / kHandsFull / kBadArgs, or the entry with its serial. The caller checked the
// enemy (Check) and filled the spot, speed, parts. Throw starts at the last free spot when it is held inside a wall.
Why Hold(Entry e, uint32_t* serial = nullptr);
Why Offset(uint32_t player, float x, float y);   // (a ride becomes a carry)
Why Throw(uint32_t player, const ThrowArgs& a);
// The entry of this player: the one it holds, else the last one it threw
bool OfPlayer(uint32_t player, Entry* out);
std::vector<Entry> All();

// Any thread. The entry of an enemy: handle and object must both be the entry's
bool Copy(uint32_t enemy, uint32_t obj, Entry* out);
bool Has(uint32_t enemy);
// The enemy's own step: its place, flight and time back into the table (false: the grab ended meanwhile)
bool Commit(const Entry& e);
// The thrown enemy touched something (after each Move, before Remove). The landing is the first contact with a surface
// that has an amount, or the first of all when none has; it is told once per throw.
void Land(uint32_t serial, const Flight& f);
// It hit an enemy that stops it (through = false) since the last call. The caller bounces or ends it (StopOnHit)
bool TakeStop(uint32_t serial);
// true: the flight is over (End::kHit); false: it bounced
bool StopOnHit(Flight& f);
// Out of the table, with the grab_end event. False: it was not there any more (no second event)
bool Remove(uint32_t serial, End why);
void Clear();   // the stage ended: everything goes, no events, no strikes

// The enemies a grab put down somewhere, of the classes that would fall through the floor there (ClassRule::falls) or
// have to fly on from there (flies_back), or need something from where they are now (after). Kept while the enemy
// lives, or until DropPutDown. Any thread
extern std::atomic<int> g_put_down;
inline bool AnyPutDown() { return g_put_down.load(std::memory_order_acquire) != 0; }
void PutDown(uint32_t enemy, uint32_t obj);
bool WasPutDown(uint32_t enemy, uint32_t obj);
bool TakePutDown(uint32_t enemy, uint32_t obj);   // true once after each PutDown
void DropPutDown(uint32_t enemy, uint32_t obj);
// A place kept with it (where its fight began), also over the next PutDown; false: none yet
bool HomeOf(uint32_t enemy, uint32_t obj, Point* out);
void SetHome(uint32_t enemy, uint32_t obj, Point home);
// Forgets those `lives` says no to (a later enemy may get the same handle and place)
void KeepPutDown(bool (*lives)(uint32_t enemy, uint32_t obj));

// A thing breaks when its grab ends so (Entry::thing); else it goes back to where it stood
bool Breaks(const Entry& e, End why);
// The body the mover flies a thing of this size with: small, so that it lands on its bottom edge and a wide one still
// fits where its thrower stands
Body ThingBody(float w, float h);

// The place of a held enemy for a player at feet x, y
Point CarryPoint(const HoldArgs& a, float feet_x, float feet_y, bool left);
// The hit lock's rise ends the grab (kHurt) unless keep_on_hurt; *e keeps the lock as seen
bool PlayerHit(Entry* e, bool lock_now);

// ---- online: this PC's own grabs
// The enemy's owner gave it: the grab counts from now on (kGrabbed), and a throw that waited starts (kThrown)
bool Confirm(uint32_t serial);
// The news of this PC's own grabs for the other PCs, each with its entry as it was then. Only while NetNews is on.
struct NetEvent {
  enum class Kind : uint8_t { kFlight, kLand, kEnd } kind = Kind::kFlight;   // kFlight: thrown, or turned at an enemy
  Entry entry;
  Surface surface = Surface::kFloor;   // kLand
  End why = End::kReleased;            // kEnd
  float x = 0, y = 0;                  // kEnd: where it was put down
};
void NetNews(bool on);
std::vector<NetEvent> TakeNetEvents();
void Turned(const Entry& e);   // the flight bounced off an enemy (StopOnHit), after its Commit
// ---- online: copies of the others' (Entry::remote), by serial; false: not a copy in the table
bool OfSerial(uint32_t serial, Entry* out);
bool MoveCopy(uint32_t serial, const HoldArgs& a);
bool ThrowCopy(uint32_t serial, const Flight& f, bool through);   // (again: the flight from there)
bool LandCopy(uint32_t serial, Surface s);                        // its landing, told once
bool PutCopy(uint32_t serial, float x, float y);                  // where its end puts it down

// ---- events for the scripts (grab_game.cpp takes them on every drain, for behaviour/bh_grab.h)
struct Event {
  enum class Kind : uint8_t { kGrabbed, kThrown, kLand, kThrowHit, kEnd } kind = Kind::kGrabbed;
  uint32_t player = 0, enemy = 0;
  uint32_t serial = 0;
  uint32_t target = 0;               // kThrowHit: the enemy it hit
  Surface surface = Surface::kFloor; // kLand
  End why = End::kReleased;          // kEnd
  float damage = 0;                  // to the grabbed enemy itself at this moment (bh_grab.h makes the strike; 0: none)
  bool remote = false;               // another PC's grab: its damage is always 0 here (that PC does it)
  bool thing = false;                // `enemy` is one of the game's things (Entry::thing)
};
inline constexpr size_t kMaxEvents = 256;   // (the oldest go)
bool Said();   // any event waits (one atomic load)
std::vector<Event> TakeEvents();

// ---- the hits of a grab (bh_grab.h makes them and names each here; nothing else is ever refused)
// source: the strike's own entity handle, kept until ForgetStrike; the grab may have ended by then.
// The flight's strike hurts others: never the thrown enemy or any held or thrown one, each target once per throw. It is
// made with target_damage 0 too: it finds the enemies hit (the contact counts, the hit is refused).
bool NoteFlight(uint32_t source, const Entry& thrown);
// The strike of a moment hurts the grabbed enemy only (held, thrown or free again), once
bool NoteOwn(uint32_t source, const Event& moment);
void ForgetStrike(uint32_t source);
bool Strikes();   // any strike noted (one atomic load)
// The game is about to take source's hit on target: true = it must not
bool RefuseHit(uint32_t source, uint32_t target);
// The game took that hit (it was not repeated, blocked or ignored): only now the throw's contact counts, or the
// moment's strike is done. (A contact with target_damage 0 counts in RefuseHit: the game never sees it.)
void HitTaken(uint32_t source, uint32_t target);
bool OwnDone(uint32_t source);   // the moment's strike named so hurt its enemy

}  // namespace hod::grab
