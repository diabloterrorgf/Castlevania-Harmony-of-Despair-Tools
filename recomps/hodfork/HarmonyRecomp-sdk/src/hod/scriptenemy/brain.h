// OpenHoD: script enemies (HoD Tools docs/research/SCRIPT_ENEMIES_PLAN.md; row T-em-script-enemies).
//
// An enemy of a mod or level that is only data: pictures, boxes and animations described in the package's
// openhod_enemies.json (kinds.h), and a script that thinks for it. The game drives a DLC enemy through an object its module
// gives it; a script enemy has no module: its object is OpenHoD's own (body.cpp), the same code for every kind. This header
// is what the script side gets: Brain is called for each enemy, Body is the enemy for the length of one call.
//
// Without a brain, or for a kind without a script, the enemy stands, plays its first animation, can be hit and dies.
//
// Threads: the game runs its enemies on several threads. Calls for one enemy never overlap, calls for two can. Gone may
// come on another thread than Think.
#pragma once

#include <cstdint>
#include <memory>
#include <string>
#include <string_view>
#include <vector>

#include "../ids/json_min.h"
#include "../ids/uuid.h"

struct PPCContext;

namespace hod::scriptenemy {

struct Anim {
  std::string name;
  bool loop = true;
};

struct Box {
  int32_t l = 0, t = 0, r = 0, b = 0;  // pixels from the feet, y down
};

// A sound: one of the kind's own (its place in Kind::sounds) or one of the game's by its number; neither: none
struct Sound {
  int own = -1, game = -1;
};

// One of its own shots: a picture that flies in a straight line, falls, or comes after a player, and hurts
struct Shot {
  std::string name;
  int anim = 0;                // one of its animations, looping
  float x = 0, y = 0;          // where it starts: pixels ahead of the enemy and below its feet
  float life = 1;              // seconds
  float gravity = 0;           // how much faster it falls each second: pixels a second, each second (below 0: it rises)
  float power = 1;             // its attack: this many times its enemy's
  float slower = 0;            // how much of its speed it loses each second, down to 0: pixels a second, each second
  float keeps_ahead = 1;       // the part of its speed ahead (not up or down) it still has after each second, 0 to 1: it brakes evenly
  float harmless = 0;          // the first seconds, in which it hurts nobody
  bool chases = false;         // from chase_after on it comes after the player its enemy was after when it was fired
  float chase_after = 0, chase_speed = 0;   // seconds; pixels a second
  float chase_faster = 0;      // it starts from standing and gains this much each second (0: at once at its speed)
  float chase_turn = 0;        // how far it can turn: degrees a second (0: it goes on the way it started)
  float chase_aside = 0;       // it starts this many degrees beside the way to him (clockwise; with chase_turn it comes round)
  float chase_turn_for = 0;    // it turns this many seconds long, then flies straight on (0: always)
  bool ends_at_walls = true;
  bool ends_at_hit = true;     // on a player (or a guard); else it flies on
  bool ends_when_struck = true;   // a player's weapon strikes it away; else it flies on through it (left out: as ends_at_hit)
  bool ends_with_enemy = false;   // it ends when its enemy is beaten or gone (left out: it goes on)
  Box box;                     // of its first picture: where walls are looked for
  Sound sound;                 // when it is fired
  uint32_t element = 0x20;     // of what kind it hurts: the game's bits (kinds.cpp kElements); left out: slash
};

// Another enemy that it may let go (me:let_go), with a life of its own. ../spawn/letgo.h
struct LetsGo {
  std::string name;
  ids::Uuid enemy;       // any installed one but a boss or a thing
  std::string record;    // its enemy record, where the install made it with this kind (a level's enemies have a UUID of the level's); else by the UUID
  float x = 0, y = 0;    // where: pixels ahead of its parent and below its feet
  int at_once = 1;       // so many of them live at a time
  bool ends_with_parent = false;   // it dies when its parent does (left out: it lives on), and gives nothing then
};

// Bodies of its own beside its first one, `count` of one kind (me:part_...): each has a place its script gives it, its picture's box, and
// HP of its own. The game knows such enemies: its bosses of several parts. A blow on one leaves the enemy's own HP alone.
struct Parts {
  std::string name;
  int count = 1;
  int anim = 0;          // one of its animations
  int turned = 1;        // so many from `anim` on are the same picture, each with its box for that turn (the first: 0 degrees, clockwise)
  float hp = 1;
  bool hurts = true;     // on touch, with the enemy's attack
  bool hittable = true;  // by players' weapons
};
// What has been dealt to one part in its round (a round ends when its script makes it whole again: me:part_mend)
struct Dealt {
  uint32_t round = 0;
  float hp = 0;
};
// What a part has left of its `full` HP after this PC's players' blows and the others'. A crumb is none: every PC adds the same blows up
// in an order of its own, and what the rounding of a float leaves on one of them no blow would ever take away
inline float PartLeft(float full, float mine, float theirs) {
  const float left = full - mine - theirs;
  return left > full * 1e-4f ? left : 0;
}
// How one part is, for the other PCs (wire.h: the owner's word)
struct PartLook {
  uint32_t round = 0;
  int anim = -1;         // what the script played on it; -1: its kind's
  bool shown = false, harmless = false;
  float x = 0, y = 0, turn = 0, opacity = 100;
};

// One kind of script enemy (an entry of openhod_enemies.json). Read only; it lives as long as an enemy of it.
struct Kind {
  ids::Uuid uuid;
  std::string id;    // what its script names it by; two kinds may have the same
  std::string name;  // for messages
  std::string record;  // the enemy record it is, in its own package; empty: the one its package's ids give its UUID to
  uint32_t package = 0;
  std::string folder;  // the package's folder; its files: ids::ReadPackageFile(package, path, &text)
  std::string sprite;  // "data/enemy/<folder>/p_<stem>.opd" in the package
  std::vector<Anim> anims;  // in the sprite file's order; the first is played at the start
  bool has_box = false;     // what stands on floors and stops at walls
  Box box;
  bool gravity = false;
  bool hangs = false;         // it starts where the level put it, in the air: no gravity until its script wants it, and the game's drop to the floor leaves it alone
  bool touch = true;          // its body hurts on touch
  bool faces_right = false;   // the pictures look to the right
  uint32_t touch_element = 0;    // of what kind its body hurts, and its attack boxes (the pictures' and the script's): as Shot::element; 0: none
  uint32_t attack_element = 0;
  bool attack_box = false;    // box 1 of a picture hurts and can't be hit (the sprite file has the pictures for it)
  bool boss = false;          // counts as the stage's boss
  bool object = false;        // a thing, no enemy (a barrel, a table): its end is no kill (IsObject)
  int death_anim = -1;        // shown once when it dies, then it is gone; -1: gone at once
  std::vector<Shot> shots;
  std::vector<LetsGo> lets_go;
  std::vector<Parts> parts;
  size_t part_count = 0;      // of all of them together
  std::string sound_bank;           // "O_Snort": VX_ENEMY_O_Snort in its package's data/sound
  std::vector<std::string> sounds;  // their names, in the bank's order
  Sound hurt, death;
  bool has_script = false;
  json::Value script;  // the "script" object as it stands in the file: the script side reads and checks it
};

int AnimIndex(const Kind& kind, std::string_view name);  // -1: none of that name
// Every kind installed in this run (read before the first stage; the same list until the packages change).
std::vector<std::shared_ptr<const Kind>> Kinds();

struct Instance;  // (body.cpp)

// One enemy, valid only during the call it is given to.
class Body {
 public:
  Body(PPCContext& ctx, uint8_t* base, uint32_t object, Instance& inst) : ctx_(ctx), base_(base), obj_(object), inst_(inst) {}

  uint64_t instance() const;  // never used twice in a run: the key for per-enemy script state
  const Kind& kind() const;
  uint32_t standin() const;   // the game's own enemy object
  uint32_t object() const { return obj_; }
  uint32_t handle() const;    // its entity handle (differs between PCs)
  uint16_t net_id() const;    // its online number (the same on every PC)
  // the register file and guest memory of the call: for calls of the game's functions, from Think only
  PPCContext& ctx() const { return ctx_; }
  uint8_t* base() const { return base_; }

  float x() const;  // the feet, stage pixels, y down
  float y() const;
  float home_x() const;  // where it was when the game activated it
  float home_y() const;
  float vx() const;  // pixels a second
  float vy() const;
  void SetVelocity(float vx, float vy);
  void SetPosition(float x, float y);  // at once, through walls

  bool HasTarget() const;  // a player to go for, as the game picks one (gone or dead: none)
  float target_x() const;  // the game's own point of that player, as every DLC enemy gets it
  float target_y() const;
  int room() const;
  int home_room() const;
  int target_room() const;

  int facing() const;  // 1 right, -1 left
  void SetFacing(int dir);

  float hp() const;
  float max_hp() const;
  void SetHp(float hp);  // 0 or less: Kill

  bool OnFloor() const;
  // By the game's own rules (hodai_game.h: every point of its box, slopes, steps of half a block), asked of the game's map
  // at most once a call and side. Without a box, or without a stage: false. dir: 1 right, -1 left
  bool WallAhead(int dir) const;
  bool LedgeAhead(int dir) const;  // it stands, and there is no floor ahead
  int FootSide() const;            // 0: its middle foot has the floor (or none has); else the side of the one that has (hodgame::foot_side)
  double gravity_scale() const;    // how strongly the game pulls it: 1 is normal
  void SetGravity(bool on);
  bool gravity() const;
  // Off: nothing stops it and nothing holds it, gravity neither. On again: its box as at the start. A kind without a box
  // has none to turn on
  void SetWalls(bool on);
  bool walls() const;
  void SetTouch(bool on);  // whether its body hurts on touch; it can be hit either way
  bool touch() const;
  void SetAttackBoxes(bool on);  // whether its pictures' own attack boxes hurt (a kind with "attack_box"); at the start they do

  void Play(int anim);  // from its start, also when it runs already; a number the kind doesn't have: nothing
  int anim() const;
  int anim_frame() const;  // the picture shown now, as the sprite file numbers it
  bool AnimDone() const;  // a loop never is
  void Show(bool visible);
  void SetOffset(float x, float y);  // where its picture is drawn, pixels from its place
  void SetOpacity(double percent);
  void SetRotation(double degrees);
  void SetScale(double size);        // of its picture: 1 is normal

  bool hard() const;        // the game is played on Hard
  bool InWater() const;
  bool SeesTarget() const;  // no wall between them (no target: false)
  bool RoomEdges(float* left, float* right) const;  // its room in stage pixels, along its row; false: in none
  uint32_t Random() const;  // the game's own random number for it (differs between PCs)
  void PlaySound(uint32_t id);     // a sound of the game, by its number, from where it stands
  void PlayVoice(uint32_t entry);  // a voice line, by its place in the game's sound table; no voice line: nothing
  void Effect(uint32_t anim, double ahead, double down);  // one of the game's small effects
  void Play(const Sound& sound);

  // One of its own shots, from the kind's place or `at` (pixels ahead and down); speed in pixels a second, degrees up. The
  // game makes it at the start of the enemy's next frame. A number the kind doesn't have: nothing
  void Shoot(size_t shot, double speed, double degrees, const float* at = nullptr, double wait = 0);
  // A shot of the game's by its key, for players who have it (else nothing), as today's enemies ask for one
  void ShootOfGame(uint32_t type, uint32_t id, uint32_t argument, float x, float y, float vx, float vy);
  // Hurts in this frame: a box in stage pixels
  void AttackBox(float left, float top, float right, float bottom);
  // Box n of the picture shown now, turned with it, from the enemy's place; known from the frame after the first question
  bool PictureBox(uint32_t n, float box[4]);

  // One of the enemies it may let go, from the kind's place or `at` (pixels ahead and down). True: it comes in a moment, or this
  // PC doesn't decide it. `at`: a part that is no number is the kind's. False: at_once of them live, it is itself one that was let go, or there is no such row
  bool LetGo(size_t row, const float* at = nullptr);
  int LetGoAlive(size_t row) const;   // how many of them live now, those on their way too

  // Its parts, all of the kind's rows one after another, from 0; a number it doesn't have: nothing. Places in pixels from its own, right and down
  size_t parts() const;
  void PartMove(size_t i, float x, float y, const double* degrees);   // (null: turned as it is)
  void PartShow(size_t i, bool on);        // one that isn't shown (as at the start) neither hurts nor is hit
  void PartOpacity(size_t i, double percent);
  void PartHarmless(size_t i, bool on);
  void PartPlay(size_t i, int anim);       // (not for one with turned pictures)
  void PartMend(size_t i);                 // whole again: its next round
  float part_hp(size_t i) const;           // 0: broken
  const PartLook* part(size_t i) const;    // null: there is none
  bool PartHit(size_t i) const;            // it lost HP since the last think; PartBroken: its last
  bool PartBroken(size_t i) const;
  // Before each think: what the game's blows took off (this PC's players' only), then what the others' did. `Mine`: per part
  const std::vector<Dealt>& PartsMine();
  void PartsTheirs(const std::vector<float>& hp);
  std::vector<PartLook> PartsGive() const;
  void PartsTake(const std::vector<PartLook>& looks);

  void Kill();  // its normal death (drops, count, score), when this call returns: until then nothing changes

 private:
  PPCContext& ctx_;
  uint8_t* base_;
  uint32_t obj_;
  Instance& inst_;
  mutable int8_t wall_[2] = {-1, -1}, ledge_[2] = {-1, -1};  // (this call's answers, left and right; -1: not asked)
};

class Brain {
 public:
  virtual ~Brain() = default;
  // The game makes an enemy of this kind (while a stage loads, or a spawn): the time to read its script. For each enemy,
  // on any thread, several at once too; only for kinds with a script.
  virtual void Prepare(std::shared_ptr<const Kind> kind) { (void)kind; }
  virtual void Start(Body& body) = 0;           // once, right before its first Think
  virtual void Think(Body& body, float dt) = 0;  // every frame while it lives; seconds
  virtual void Hurt(Body& body) = 0;            // a hit that left it alive; not another PC's player's (wire.h Struck)
  virtual void Died(Body& body) = 0;            // once
  virtual void Gone(uint64_t instance) = 0;     // its object went away or starts over: also without Died
};

// What lets an enemy go (../spawn/spawn_game.cpp; at boot). here: a parent of this stage, before its first think
struct LetGoCalls {
  void (*here)(uint16_t net_id, uint32_t handle, uint32_t object, const std::shared_ptr<const Kind>& kind) = nullptr;
  bool (*let_go)(uint16_t net_id, size_t row, int32_t x, int32_t y, bool left) = nullptr;
  int (*alive)(uint16_t net_id, size_t row) = nullptr;
};
void SetLetGo(const LetGoCalls& calls);

// At boot, before the first stage. The brain is never deleted.
void SetBrain(Brain* brain);

}  // namespace hod::scriptenemy
