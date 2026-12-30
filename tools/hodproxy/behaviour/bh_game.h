// bh_game.h: the engine's bridge to the game (spec §4, §5.2; the proof's first part, spec step 3). The engine never
// reads or calls guest code by itself: the proxy (features.h) gives it two functions at boot (g_game), and the hooks
// that run handlers open a game scope on their worker (GameScope: their register context and guest base, kept in the
// worker's ThreadState, a TlsAlloc slot, never thread_local):
//   - call: one of a fixed list of game functions (GameFn) with the scope's context (the proxy's call copies it, so
//     the hooked function's registers are untouched). Outside a scope a call fails (the caller answers nil/false).
//     A scope is open only around the engine's own calls, never across the hooked function's next() or a game call
//     (the call builds its frame below the context's stack pointer: a nested hook reusing it would overwrite live
//     frames);
//   - field: one of a fixed list of a player object's fields (PlayerField), read with the proxy's SEH guest reads;
//     outside a scope it uses the base the last scope had (reads need no context).
// Game calls are made only where a hook already runs game code on this worker (a player's update, a cast), never
// under an engine leaf lock (v0.15 rule 1): the API takes what it needs out of its tables first.
// The game's skill kinds differ from the cast event's spawn kinds: GameSkillKind maps the known ones (glyph only so far).
#pragma once
#include <atomic>
#include <cmath>
#include <cstdint>
#include "bh_thread.h"
#include "bh_cellrow.h"
#include "bh_fields.h"   // (the catalogued fields' read codes, spec v0.30 D)

namespace bh {

// How many frames of the game's 60 FPS a step of dt seconds is worth (OpenHoD: hod::framestep::Frames, exactly 1 at the 60
// setting whatever the measured time, which jitters). Null (the older proxy): one frame a call
typedef float (*FramesFn)(float dt);
static std::atomic<FramesFn> g_frames_fn{nullptr};

enum GameFn : uint8_t {
  GF_RECOVER = 0,    // 8244E268 (player object; f1 = HP): the game's recovery (green number, online sync)
  GF_ADD_MASTERY,    // 8245D008 (player's entity handle, game skill kind, index): one mastery point (the game's rate)
  GF_SKILL_POWER,    // 82533878 (game skill kind, index, entity handle, level 0-based) -> f1 (negative = a heal)
  GF_INT_TOTAL,      // 824526D0 (player object) -> f1: the INT total (every source, the engine's int modifiers too)
  GF_HEARTS,         // 8244E3C8 (player object, 0, 0, 1; f1 = MP): the game's MP gain (hearts; its mp_gain hook too)
  GF_FLOOR_PUSH,     // 823C2D80 (x, y, 0, 0 as ints) -> r3: the stage floor's push-out (< 0: the floor is that far up)
  GF_WALL_LEFT,      // 823C2468 (x, y, 0, 0) -> r3 non-zero: a wall there (the movers' sideways push-outs)
  GF_WALL_RIGHT,     // 823C2720
  GF_SPAWN_EVENT,    // 8244CA98 (player object, value, 11, 1, 0, 0, tag a, tag b; f1 0): the game's spawn event, which
                     //  it sends to the other machines (bh_net.h: kind 11 / sub 1 spawns nothing)
  GF_CEILING_PUSH,   // 823C29C8 (x, y, 0, 0 as ints) -> r3: the stage ceiling's push-out (non-zero: a ceiling there; the
                     //  CotM port's Cerberus and orb spells, tools/cotmmodule/src/cotm_common.h kCeilingPush)
  GF_ITEM_ROW,       // 823C8BE8 (item id) -> r3: the id's row in its item category (-1: id 0); a lookup, no side effect
  GF_WEAPON_ATK,     // 824519C8 (player object, weapon row) -> f1: the weapon's physical attack value (STR's share and
                     //  every modifier in; Dana's MeleePower, tools/nathanmodule nathan_uranus_guest.h)
  GF_HAS_STATUS,     // (Familiars G6) the player component's own status query, its vtable +328 (args: player object,
                     //  status 0 poison / 1 curse / 2 stone): the bridge calls it as (player +0x924, status) -> r3 low byte
  GF_CURE_STATUS,    // 8244DCA0 (player object, status, 0; f1 0): the Remedy item's cure of one status (Familiars G6)
                     //  and, with flag 1 (f1 a positive hit amount), the game's add path (hod.add_status, CO_STATUS)
  GF_EQUIP,          // (DSS G2, hod.equip) args: player object, character id, slot 0-14, item id (0: the slot's default):
                     //  the equip menu's commit (823EBCC8) done by the bridge: a 0 item = 822248A8's default (unchecked,
                     //  as the menu), any other the check 8245A000; then the setter 8245A400 -> r3 1 equipped, 0 refused;
                     //  this machine's player only
  GF_WEAPON_BASE_ATK,  // (DSS step 4) 8245D178 (player +0x92C, weapon row) -> f1: the weapon row's collection-scaled ATK
                       //  without STR's share (the magic power's P, nathan_uranus_guest.h WhipAttack); args: player, row
  GF_DRAIN_HP,       // (DSS step 4) args: player object; f1 = HP: stats +4 lowered by HP, never below 1 (no popup, no hurt,
                     //  as the compiled Jupiter + Black Dog); this machine's player only
  GF_CLEAR_SHOTS,    // (DSS step 4) args: player object, radius, dx, dy (pixels): every enemy shot (entity flags 0x10, not
                     //  2 / 4) within radius of the player's +0x8D4 / +0x8D8 + (dx, dy) gets its +0x17 byte set (the
                     //  compiled Jupiter + Unicorn holy barrier) -> r3 the count
  GF_MARTIAL,        // (v0.39, the martial-art launcher) args: player object, op, art. The command path of features.h
                     //  behaviour_martial: op 0 -> r3 the command index that answers art (< 0: -1 no commands, -2 not
                     //  this character's art, -3 not usable, -4 a request pending), f1 the art's cost; op 1 (the input
                     //  hook only) also places the request through ctrl entry 89 -> r3 1 placed / 0 not
  GF_MODIFY_ITEM,     // (hod.modify_item) args: player object, character id 1-15, item id, change -9..9 (as an int32): the
                     //  chest's give 82459050 (clamped to 823C9800's maximum) or the consumable's take 82459188, then
                     //  8245ABE8; a take to 0 unequips the item (features.h behaviour_modify_item) -> r3 1 changed, 0 not
                     //  (full, nothing to take, or a maximum of 0); this machine's player only
  GF_HURT_SELF,      // (hod.hurt_self, spec "v0.46: hod.hurt_self") args: player object, opts (kHurtReaction /
                     //  kHurtLethal / kHurtFromBack), element bits (kElementMask only); f1 = the amount: the game's
                     //  incoming damage 8244BF10 with no attacker, as the stage hazards (8244BB88, reaction) and the
                     //  poison tick (8244DF80, no reaction) call it; the mark below is set around the call. r3: its
                     //  answer (0 applied, < 0 refused); false: not called (not this machine's player, no guest block,
                     //  a non-lethal reaction hit without the HP clamp hook). This machine's player only
  GF_STR_TOTAL,      // (v0.55 stat getters) 82452658 (player object) -> f1: the STR total (as INT's: component vt+780 +
                     //  vt+708, or the cached +0x908 when +0x930 is not 1; the engine's str modifiers too)
  GF_DEF_TOTAL,      // 82451AA8 (player object) -> f1: the physical DEF total (the engine's def modifiers too)
  GF_LCK_TOTAL,      // 822300F0 (player object) -> f1: the LCK total, component vt+796 + vt+724 (lck modifiers too)
  GF_CON_TOTAL,      // (v0.60) no exe getter: the bridge calls the player component's (+0x924) vt+788 and vt+716 (each
                     //  r3 = component -> f1) and sums them, as 82451AA8 does inline (player object) -> f1: the CON total
  GF_MND_TOTAL,      // (v0.60) the same with vt+792 and vt+720 -> f1: the MND total
  GF_COUNT
};
// hod.hurt_self's opts (GF_HURT_SELF args[1]; WASM hurt_self's opts are the same bits)
constexpr uint32_t kHurtReaction = 1, kHurtLethal = 2, kHurtFromBack = 4, kHurtOpts = 7;
// The self-hurt mark: set by the proxy (features.h behaviour_hurt_self) on the game thread around its 8244BF10 call,
// read by the incoming-damage hook (source = the player itself), the HP clamp hook (non-lethal) and hod.hurt_self's
// loop guard. A plain static (never thread_local): readers compare tid with their own thread, so a hit on another
// thread during the call is never taken for the self-hurt
struct SelfHurtMark {
  volatile DWORD tid;   // 0: not set
  uint32_t player;      // the player object
  bool lethal;
};
static SelfHurtMark g_self_hurt;
// The mark names this thread (and, when p != 0, that player)
static bool self_hurt_on(uint32_t p = 0) {
  return g_self_hurt.tid && g_self_hurt.tid == GetCurrentThreadId() && (!p || g_self_hurt.player == p);
}
// hod.hurt_self's HP clamp hook (features.h behaviour_self_hp on 8244E268) is installed: set by its hub `when` at
// boot. Without it a non-lethal reaction hit could kill, so GF_HURT_SELF refuses those
static std::atomic<bool> g_self_hp_on{false};
static std::atomic<bool> g_wants_self_hurt{false};   // (set at load: a mod names or imports hurt_self; the clamp hook)

enum PlayerField : uint8_t {
  PF_HP = 0,     // stats +4
  PF_HP_MAX,     // stats +16 + stats +28
  PF_MP,         // stats +8
  PF_LOCAL,      // +0x930 == 1: this machine's player (1/0)
  PF_ALIVE,      // HP > 0 (1/0)
  PF_NUMBER,     // +0x938: the player number
  PF_X,          // +0x8EC: the world position the game draws the player at (pixels; glyphs.h's art centre)
  PF_Y,          // +0x8F0
  PF_FACING,     // 1 right, -1 left (player +0x924 -> +0x250 == 1: left; the body's mirror flag lags a frame)
  PF_SCALE_X,    // the body sprite's own scale |*(+0x2C) +0x28| (the art is drawn at it, as glyphs.h's)
  PF_SCALE_Y,    // |*(+0x2C) +0x2C|
  PF_GUARD,      // player +0x924 -> +0x2F0: the hand guarding (0, 1), -1 none (remote copies: from their snapshot)
  PF_HELD,       // this machine's player: the input block's held game buttons (player +0x924 -> +0x2C0 -> +0); else 0
  PF_HANDLE,     // the player's entity handle (*(+0x9C8) +104, checked against the entity table); engine use only
  PF_CHARACTER,  // the character id: its module's id function (player +0x924 -> vtable entry 144, `li r3,N; blr`,
                 //  charhost/SIMON_TEMPLATE_RE.md R1), read, never called (v0.23 B claim scoping; the player field
                 //  "character" since Familiars G9)
  PF_BODY_FRAME, // the body sprite *(+0x2C) +86 (s16): the frame the game drew it with last (-1 after a restart:
                 //  unreadable); the player field "body.frame" (Familiars G1)
  PF_PLAYTIME,   // this machine's player: its character's play time in seconds in this machine's save (game object
                 //  +0x1018 save model +0x2474 + id x 4, u32, ids 1-15; the game adds to it when it saves, so a stage's
                 //  own time comes on top: Dana's ProgressFrame). nil for a remote copy (its save is elsewhere). K7 C4
                 //  prep (DSS_PLAN G3: Pluto's playtime pairs)
  PF_FEET_X,     // the middle of the box's bottom edge, the point the player stands on (a player on a floor at y 736 has
  PF_FEET_Y,     //  feet_y ~736): x = PF_X (+0x8EC), y = the position +0x8D8 + the box's bottom +0x98C (2444). The box is
                 //  +2432 left, +2436 top, +2440 right, +2444 bottom around the position +0x8D4 / +0x8D8; PF_X / PF_Y are
                 //  its centre (sub_82448730, each frame). The position's place differs per character (game-read
                 //  2026-12-04 on a floor at 736: Soma 736 with box -40..-1, Jonathan 736 with -43..-1, Alucard 711
                 //  with -19..24). Music zones' feet
  PF_BOX_LEFT,   // that box in world pixels (y down, the Level Editor's frame), the game's own sums: left = the position
  PF_BOX_TOP,    //  +0x8D4 + box +2432, top = +0x8D8 + +2436, right = +0x8D4 + +2440, bottom = +0x8D8 + +2444 (= PF_FEET_Y);
  PF_BOX_RIGHT,  //  PF_X / PF_Y are its middle. Music zones test it (2026-12-05: a zone anywhere on the body switches,
  PF_BOX_BOTTOM, //  not only one at the feet)
  PF_MP_MAX,     // (v0.58) stats +20 + stats +32: every character module's max-MP getter (ctrl +88 -> +32 + +20; the
                 //  MP setter clamps to the same sum); hp_max's pair is +16 + +28 (RESEARCH_BEHAVIOUR_FACTS Q4)
  PF_BODY_ANIM,  // (v0.75) the body sprite *(+0x2C) +100 (u32): the animation (clip) it plays now, the anim event's
                 //  `clip` (an own move-art animation: its index after the body's own, e.g. 28 on Simon); the player
                 //  field "body.anim", readable every update (hod.trace), not only at a change (T-sense-trace-anim)
  PF_EQUIP0,    // the equipment's 15 item words: PF_EQUIP0 + slot
  PF_COUNT = PF_EQUIP0 + 15
};

// A declared enemy's fields (bh_enemies.h; plan part A): the exe stand-in's (ENEMY_AI.md "Stand-in fields", §5.2)
enum EnemyField : uint8_t {
  EF_X = 0,      // stand-in +88: the position (pixels)
  EF_Y,          // +92
  EF_VX,         // +128: the velocity (px/s, the exe moves the stand-in by it)
  EF_VY,         // +132
  EF_FACING,     // +120: 1 right, -1 left
  EF_HP,         // +152
  EF_HP_MAX,     // +156
  EF_ALIVE,      // +466 (dying) == 0 and HP > 0 (1/0)
  EF_TARGET_X,   // +96: the nearest player's position (the game's own target)
  EF_TARGET_Y,   // +100
  EF_DEATH_TICKS,   // the ticks left of its death sequence (part B: the dying answer; 0: none, or not one of ours)
  // part E (F2): the module object's terrain probe results (ENEMY_AI.md: +600..+612, asked under its body's floor
  // line; the floor walkers'), signed push-outs, non-zero = a contact
  EF_ON_FLOOR,   // module +0x258 (+600): the floor below
  EF_WALL_LEFT,  // +0x260 (+608)
  EF_WALL_RIGHT, // +0x264 (+612)
  EF_COUNT
};
enum EnemyOp : uint8_t {
  EO_MOVE = 0,   // the module object's velocity +0xAC/+0xB0 (px/s; the exe pulls it into the stand-in)
  EO_KILL,       // the module object's +64 = 1 (the exe's own kill path at its next pull: drops, kill count)
  EO_BOSS_START, // (part E, F1) the stand-in's +62 = 1: the boss fight starts (its music), as Legion's fight code does
};
// A sprite change (part E: hod.enemy_sprite, hod.shot_sprite): only the parts named in `has`
enum SpriteBit : uint16_t {
  SS_ANIM = 1, SS_FLIP = 2, SS_SHOWN = 4, SS_PALETTE = 8, SS_ROT = 16, SS_SX = 32, SS_SY = 64, SS_HIDE_LAYERS = 128
};
struct SpriteSet {
  uint16_t has;
  uint32_t anim;      // the animation (a request: restarts it)
  bool flip, shown;   // flip: mirrored (the CotM art faces left); shown: the layer drawn
  uint16_t palette;   // the layer's palette (+0x5C)
  float rot, sx, sy;  // rotation (radians, +0x50), scale (+0x38/+0x3C)
};

// A declared enemy's shot request (plan part C): one 60-byte entry appended to its module object's request list
// (+0x1C8), which the exe fires at its next drain (82252A68) from the shot registry (category, id)
struct EnemyShotReq {
  uint32_t category, id;   // the shot registry's key (category 11: enemy shots, 8: spells), as a preload line names it
  double x, y;             // where it starts (world pixels)
  double power;            // x the enemy's attack value (module +0x1F0), as the template fills its own requests
  uint32_t attributes;     // the touch attribute word (0x40000000: harmless; | 0x4000: poisons)
  uint32_t marker;         // handed to the shot (request +0x18: the wrapper's +0x170; the shot's `marker` field)
};
// A declared shot's fields (plan part D): its DLL shot module object's (cotm_puppet_shot.h, pworm_shot.cpp)
enum ShotField : uint8_t {
  SF_X = 0,     // module +0x5C: the position (pixels)
  SF_Y,         // +0x60
  SF_VX,        // +0x64: the velocity (px/s; the exe moves the shot by it)
  SF_VY,        // +0x68
  SF_MARKER,    // the wrapper's +0x170 (else the module's +0x21C): the marker of the request that made it (hod.enemy_shot's)
  SF_OWNER,     // the wrapper's owner (+0xA4, a game handle) when it is an enemy: that enemy's object; else 0
  // plan part D2 (the souls' and spells' shots, made by the skill factory 82487EF8 -> 8248E1C8):
  SF_CASTER,    // the wrapper's owner's object whatever it is (a player's, an enemy's), 0 none
  SF_LEVEL,     // module +0x204 (byte): the cast's level (a soul's or spell's, 0-based as the game keeps it); 0 there
                //   before the shot's first update: the wrapper's +0x9E, the constructor's copy (features.h)
  SF_STRUCK,    // a stamp of the wrapper's contact record (+0xB8/+0xBC, written by the game's contact callback
                //  82484918): a whole number 0..0xFFFFFFFF that changes when the game records a new contact; 0 none
  SF_ENDS,      // how many "end now" calls hod.shot_keep swallowed (a template with an end_now slot)
  // (spec v0.30 D: the part E S2 names state, wall_left, wall_right and dir are catalogued fields and a sign now:
  //  read by field code, bh_fields.h tmpl_field_code)
  SF_COUNT
};
enum ShotOp : uint8_t {
  SO_MOVE = 0,  // the velocity +0x64/+0x68 (px/s)
  SO_END,       // ends it at its next think by its template's own end (legion_body: state +0x324 = 4, then its
                //  update; zombie_soul: velocity 0, timer +0x320 past its limit +0x32C, then its update)
  SO_PLACE,     // the position +0x5C/+0x60 (pixels), written now
  SO_KEEP,      // a != 0: the template's "end now" (s16) is swallowed and counted (SF_ENDS); 0: it runs again
  SO_MODE,      // (part E, S4) a: 0 its shot line's mode, 1 beside, 2 instead (this shot only, from its next think)
};
// A shot made by the game's skill factory 82487EF8 (plan part D2: hod.spawn_shot), owned as `from`'s owner
struct ShotSpawn {
  uint32_t kind, id;   // the factory's kind (8 spells, 0 souls, ...) and index within it
  double x, y;         // where it starts (world pixels)
  int32_t dir;         // r7: 1 or -1 (the souls' and spells' facing)
  uint32_t level;      // r9: the level as the game passes it (0-based)
};

// Familiars G3: one enemy hurt box (bh_boxes.h's record as the bridge answers it)
struct EnemyBox {
  uint32_t enemy;            // the enemy's guest object
  float x0, y0, x1, y1;      // bounds (world)
  uint8_t kind, guard;       // 1 rect, 2 circle, 3 quad; 1 when the record guards
  uint16_t part;             // the body part (registration call site + flags), from 1 (0: past 65,535 known)
};
struct StrikeReq;   // bh_strike.h
struct GameBridge {
  bool (*call)(void* ctx, uint8_t* base, GameFn fn, const uint64_t* args, int n, const double* f1_in, uint64_t* r3,
               double* f1_out);
  bool (*field)(uint8_t* base, uint32_t player, int field, double* out);   // false: not readable now
  bool (*set_mp)(uint8_t* base, uint32_t player, double mp);               // the player's MP (stats +8)
  int (*players)(uint8_t* base, uint32_t* out, int max);   // the live player objects of the stage's player list
  bool (*stage_size)(uint8_t* base, double* w, double* h);   // the stage map's size in pixels; false: no stage
  int (*sound)(void* ctx, uint8_t* base, const char* cue, double x, double y);   // 1 played, 0 not loaded, -1 no call
  int (*strike)(void* ctx, uint8_t* base, const StrikeReq& r);   // the colliders made (0: none)
  bool (*guard_box)(uint8_t* base, uint32_t player, double out[4]);   // the held shield's guard rectangle (world)
  bool (*nearest_enemy)(uint8_t* base, double x, double y, double r, uint32_t* enemy, double* ex, double* ey);
  int (*enemy_decl)(uint8_t* base, uint32_t standin);   // the stand-in's declared enemy (bh_enemies.h), or -1
  bool (*enemy_field)(uint8_t* base, uint32_t standin, int field, double* out);   // false: not readable now (field: an
                                                                                   //  EnemyField or a field code)
  bool (*enemy_op)(uint8_t* base, uint32_t standin, int op, double a, double b);   // false: not done
  bool (*enemy_shot)(void* ctx, uint8_t* base, uint32_t standin, const EnemyShotReq& r);   // false: not queued
  int (*shot_decl)(uint8_t* base, uint32_t wrapper);   // the shot's declaration (bh_enemies.h shot lines), or -1
  bool (*shot_field)(uint8_t* base, uint32_t wrapper, int field, double* out);   // false: not readable now
  bool (*shot_op)(uint8_t* base, uint32_t wrapper, int op, double a, double b);   // false: not done
  // a host character's catalogued field (charhost_tmpl.h: obj a FieldObj from the player object, type a FieldType;
  // v0.23 D): plain guest reads and writes, false when the object chain can't be read now
  bool (*host_rd)(uint8_t* base, uint32_t player, int obj, uint32_t off, int type, double* out);
  bool (*host_wr)(uint8_t* base, uint32_t player, int obj, uint32_t off, int type, double v);
  // plan part D2: a shot from the skill factory owned as `from`'s owner (a game call); the new shot's exe wrapper, 0 none
  uint32_t (*spawn_shot)(void* ctx, uint8_t* base, uint32_t from, const ShotSpawn& r);
  // part E: a declared enemy's or shot's sprite (plain writes; false: not its template's, or not readable now)
  bool (*enemy_sprite)(uint8_t* base, uint32_t standin, const SpriteSet& s);
  bool (*shot_sprite)(uint8_t* base, uint32_t wrapper, const SpriteSet& s);
  // Familiars G3: the enemy hurt boxes registered in the last 100 ms that meet the box (x, y, hw, hh), or every one of
  // the enemy `only` (a guest object; 0 any), nearest first, dead enemies left out; the count written (<= max)
  int (*enemy_boxes)(uint8_t* base, double x, double y, double hw, double hh, uint32_t only, EnemyBox* out, int max);
  // Familiars G5: copies of an item in this machine's save inventory (type 1..15 and its index, or type -1 and the
  // item id); -1 when there is no such item or no save model now
  int (*owned)(uint8_t* base, int type, int index);
  // Familiars G7: the skill factory's object for a player (82487EF8 (kind, index, the player's entity handle, &xy,
  // dir, 0, level, 0)): its game object (0: none made)
  uint32_t (*cast_skill)(void* ctx, uint8_t* base, uint32_t player, const ShotSpawn& r);
  // Familiars G8: the game's soul-steal orb from an enemy to a player (8253D6D0 (enemy handle, player handle, &xy, 1,
  // 0)): its game object (0: none); and a game object's kind while the game's handle table still names it (its own
  // handle, +4): the object events' Kind from its flags (K_NONE for an object of none of their kinds), -1 gone
  uint32_t (*soul_orb)(void* ctx, uint8_t* base, uint32_t enemy, uint32_t player, double x, double y);
  int (*object_kind)(uint8_t* base, uint32_t object);
  // Solid cells (bh_solid.h): one stage cell (cx, cy) of the stage map [0x8291D918] (+16 header w/h, +20 the u16
  // grid, +24 the overlay byte layer), plain guest reads and writes. op's low byte is the SolidOp, bits 8-15 the fill's
  // code (0 = 0x03; bh_solid.h kSolidCodes: 0x03 full, 0x33 bottom half). SOLID_READ: the cell read 823C31D8's answer
  // (the overlay byte when non-zero, else the grid's low byte; 3 off the grid or without the grid). SOLID_FILL: on the
  // grid, grid low byte 0 and overlay 0: overlay = code and *stamp = the overlay's address -> 1; else 0. SOLID_CLEAR:
  // the overlay still at *stamp, on the grid and holding code: overlay = 0 -> 1; else 0. SOLID_HELD: the same test as
  // CLEAR, no write. -1: no stage map (or no overlay, for FILL / CLEAR / HELD).
  int (*cell)(uint8_t* base, int op, int32_t cx, int32_t cy, uint32_t* stamp);
  // Dana's request 7b: this machine's camera view in stage pixels (x0, y0, x1, y1; y down); false: no camera now
  bool (*camera)(uint8_t* base, double* r);
  // Music zones (bh_sound.h hod.music, 2026-12-02): this machine's music switched to a track by cue name (the game's
  // own switch 82599F08): 1 switching or already playing it, 0 no track of that name, -1 not now; the cue playing (or
  // being switched to) and the stage running, by name (false: none)
  int (*music)(void* ctx, uint8_t* base, const char* cue);
  bool (*music_now)(uint8_t* base, char* out, size_t n);
  bool (*stage_name)(uint8_t* base, char* out, size_t n);
  // hod.trace (follow-up B): a field of a player's character module by its template name (charhost templates: a
  // native player's module found by its ctrl vtable fingerprint, a host seat's clone once charhost checked it), or
  // "grounded" (air_mode in the template's grounded list); *type 0 number, 1 boolean, 2 integer. false: no template
  // matches, no such field, or unreadable now
  bool (*player_tmpl)(uint8_t* base, uint32_t player, const char* name, size_t n, double* out, int* type);
  // hod.debug.hooks (follow-up B part 7): the fingerprinted functions of host template tmpl (charhost kTemplates; in
  // the order of bh_debugx.h kHookNames: constructor, try_hurt, no_floor, martial_query, voice_silent, start_motion,
  // slot_accept) checked in a module of it in memory now: st[i] 1 found, 0 missing, -1 none in this template. Returns
  // where it looked: 12-15 that host seat's clone, 1 a base-game player's module (the one the movement modifiers met),
  // 0 none of its modules in memory now (st untouched). Plain guest reads.
  int (*hooks)(uint8_t* base, int tmpl, int8_t* st, int n);
  // Dana's request (2026-12-04, hod.saved_equip): a character's equipment slot word in this machine's save model (the
  // loadout the equipment screens edit and the stage start loads: save + 0x28 + (character - 1) x 60 + 4 x slot);
  // -1 when there is no game object yet
  int64_t (*saved_equip)(uint8_t* base, int character, int slot);
  // v0.45 small calls. Sound handles (bh_sound.h): sound_h is `sound` that also writes the game's cue handle
  // ((gen << 16) | slot; 0xFFFFFFFF none) to *gh whenever the cue was played (also when the answer is 0 because the
  // bank check couldn't be made); stop_sound: the game's stop by handle 82591AB8(gh, 0) -> 1 sent, -1 no call now;
  // sound_alive: 82591BF0(gh) -> 1 still playing, 0 not (its generation-checked state), -1 no call now
  int (*sound_h)(void* ctx, uint8_t* base, const char* cue, double x, double y, uint32_t* gh);
  int (*stop_sound)(void* ctx, uint8_t* base, uint32_t gh);
  int (*sound_alive)(void* ctx, uint8_t* base, uint32_t gh);
  // hod.actors (bh_game_api.h): the live objects of one Kind in the game's own handle table (entity manager +0xAC /
  // +0xB0; an entry counts when its handle's low 16 bits are its index and its object's +4 is that handle), plain guest
  // reads; their game objects into out (at most max), *walked the entries read. -1: no stage
  int (*actors)(uint8_t* base, int kind, uint32_t* out, int max, uint32_t* walked);
  // hod.preload_shot (bh_game_api.h): the game's per-request shot preload 8248A690(category, id): 1 asked, -1 no call now
  int (*shot_preload)(void* ctx, uint8_t* base, uint32_t category, uint32_t id);
  // hod.hurtbox (bh_hurtbox.h): the player hurt box registration's call site (the guest words at 8244ADEC / 8244ADF0)
  // is the known code (checked once, then remembered); false: the row leaves box 0 alone and the call gives nil
  bool (*hurtbox_site)(uint8_t* base);
  // hod.mastery (v0.69): character 1..16's mastery word for skill index 0..49 in this machine's save model (the block
  // 8245D008 raises: save + 0x98E x 4 + (character - 1) x 200 + 4 x index; the index within the skill's item kind);
  // -1 when there is no game object yet. A plain read, as saved_equip
  int64_t (*saved_mastery)(uint8_t* base, int character, int index);
  // hod.owns (v0.74, T-api-owner-not-host): who decides for the enemy (its stand-in): 1 this machine (offline; the
  // session's host on the proxy; the enemy's R1 owner on OpenHoD), 0 another machine, -1 not an enemy now. Plain reads
  int (*enemy_owned)(uint8_t* base, uint32_t standin);
  // hod.sound_everywhere: sound_h without a place (the game's play by name 82591818): no distance, no side
  int (*sound_all)(void* ctx, uint8_t* base, const char* cue, uint32_t* gh);
  // `cell` for the n cells from (cx, cy) on in one row, SOLID_READ and SOLID_ROOM only (bh_cellrow.h): out[i] the answer
  // of cell (cx + i, cy); 1, or -1 no stage map (out untouched). null: each cell by itself
  int (*cell_row)(uint8_t* base, int op, int32_t cx, int32_t cy, int32_t n, uint8_t* out);
};
// SOLID_ROOM (the AI view overlay, AI_VIEW_OVERLAY_DESIGN.md): the grid word's room byte (its high byte, as the game's
// room of a point sub_823C3150 reads it): 0 off the grid or no grid, -1 no stage map; no write
enum SolidOp { SOLID_READ, SOLID_FILL, SOLID_CLEAR, SOLID_HELD, SOLID_ROOM };
static GameBridge g_game;   // (set once at boot, before any hook runs; tests set their own)
static std::atomic<uint8_t*> g_game_base{nullptr};

// The stage generation: features.h's per-stage tables (handled launchers, draw bounds) and the deferred queues drop
// entries of another one (bumped by bh_events.h at stage_start and stage_end)
static std::atomic<uint32_t> g_stage_gen{1};
// The stages entered so far: the number of the stage that runs, kept while its objects are taken away after stage_end
// (g_stage_gen has moved on by then). Part of what a player object is told by: charhost.h PlayerIdent
static std::atomic<uint32_t> g_stage_no{0};
// A stage runs (true from stage_start to stage_end; bh_events.h): hod.menu_palette's rows are for the menus only
static std::atomic<bool> g_stage_live{false};
// The stage frame mark (bumped by bh_events.h ev_frame_mark; the draw lists tell frames apart by it)
static std::atomic<uint32_t> g_frame_no{0};

// The game scope of a hook (nested scopes on one worker restore the outer one)
struct GameScope {
  ThreadState* t;
  void* prev_ctx;
  uint8_t* prev_base;
  GameScope(void* ctx, uint8_t* base) : t(ts()) {
    prev_ctx = t->game_ctx;
    prev_base = t->game_base;
    if (t->broken) return;   // (the shared fallback block: never written)
    t->game_ctx = ctx;
    t->game_base = base;
    if (base && g_game_base.load(std::memory_order_relaxed) != base) g_game_base.store(base);
  }
  ~GameScope() {
    if (t->broken) return;
    t->game_ctx = prev_ctx;
    t->game_base = prev_base;
  }
  GameScope(const GameScope&) = delete;
  GameScope& operator=(const GameScope&) = delete;
};

// The sound scope of the hooks inside a hit (hurt, attack; B-bh-sound-in-attack-hurt): the game's cue calls only. The
// other game calls stay closed there: a strike, a spawn event or a heal would run in the middle of the game's damage step
// or hit test. A full scope on the worker goes first.
struct SoundScope {
  ThreadState* t;
  void* prev_ctx;
  uint8_t* prev_base;
  SoundScope(void* ctx, uint8_t* base) : t(ts()), prev_ctx(t->sound_ctx), prev_base(t->game_base) {
    if (t->broken) return;
    t->sound_ctx = ctx;
    t->game_base = base;
  }
  ~SoundScope() {
    if (t->broken) return;
    t->sound_ctx = prev_ctx;
    t->game_base = prev_base;
  }
  SoundScope(const SoundScope&) = delete;
  SoundScope& operator=(const SoundScope&) = delete;
};
// The context a cue call runs with, both scopes closed while the game runs (as game_call)
struct SoundCtx {
  ThreadState* t = ts();
  void *game = t->game_ctx, *sound = t->sound_ctx;
  void* ctx = t->broken || !t->game_base ? nullptr : game ? game : sound;
  SoundCtx() {
    if (ctx) t->game_ctx = t->sound_ctx = nullptr;
  }
  ~SoundCtx() {
    if (ctx) t->game_ctx = game, t->sound_ctx = sound;
  }
  SoundCtx(const SoundCtx&) = delete;
  SoundCtx& operator=(const SoundCtx&) = delete;
};

static bool game_call(GameFn fn, const uint64_t* args, int n, const double* f1_in = nullptr, uint64_t* r3 = nullptr,
                      double* f1_out = nullptr) {
  ThreadState* t = ts();
  if (fn >= GF_COUNT || !g_game.call || !t->game_ctx || !t->game_base || t->broken) return false;
  void* ctx = t->game_ctx;
  uint8_t* base = t->game_base;
  t->game_ctx = nullptr;   // (closed while the game runs: a hook inside the call must not reuse this context's stack)
  bool ok = g_game.call(ctx, base, fn, args, n, f1_in, r3, f1_out);
  t->game_ctx = ctx;
  return ok;
}

// The game's sound cue at (x, y) (82239218): 1 played, 0 not loaded, -1 no call now (no scope, no bridge). gh: the
// game's cue handle when it was played (0xFFFFFFFF none; a bridge without sound_h gives none)
static int game_sound(const char* cue, double x, double y, uint32_t* gh = nullptr) {
  if (gh) *gh = 0xFFFFFFFFu;
  if (!g_game.sound && !g_game.sound_h) return -1;
  SoundCtx s;
  if (!s.ctx) return -1;
  uint32_t none = 0xFFFFFFFFu;
  return g_game.sound_h ? g_game.sound_h(s.ctx, s.t->game_base, cue, x, y, gh ? gh : &none)
                        : g_game.sound(s.ctx, s.t->game_base, cue, x, y);
}
// The cue with no place (hod.sound_everywhere): as game_sound; -1 also for a bridge without sound_all
static int game_sound_all(const char* cue, uint32_t* gh) {
  *gh = 0xFFFFFFFFu;
  if (!g_game.sound_all) return -1;
  SoundCtx s;
  return s.ctx ? g_game.sound_all(s.ctx, s.t->game_base, cue, gh) : -1;
}
// The game's stop (82591AB8) and still-playing test (82591BF0) of a cue handle; as game_sound, a game call on this
// worker's scope: -1 without one (or without the bridge's function)
static int game_sound_op(int (*fn)(void*, uint8_t*, uint32_t), uint32_t gh) {
  if (!fn || gh == 0xFFFFFFFFu) return -1;
  SoundCtx s;
  return s.ctx ? fn(s.ctx, s.t->game_base, gh) : -1;
}
static int game_stop_sound(uint32_t gh) { return game_sound_op(g_game.stop_sound, gh); }
static int game_sound_alive(uint32_t gh) { return game_sound_op(g_game.sound_alive, gh); }
// The game's shot preload (8248A690) for (category, id): 1 asked, -1 no call now (as game_sound)
static int game_shot_preload(uint32_t category, uint32_t id) {
  ThreadState* t = ts();
  if (!g_game.shot_preload || !t->game_ctx || !t->game_base || t->broken) return -1;
  void* ctx = t->game_ctx;
  t->game_ctx = nullptr;   // (as game_call)
  int r = g_game.shot_preload(ctx, t->game_base, category, id);
  t->game_ctx = ctx;
  return r;
}

static bool game_field(uint32_t player, int field, double* out) {
  if (!player || field < 0 || field >= PF_COUNT || !g_game.field) return false;
  ThreadState* t = ts();
  uint8_t* base = t->game_base ? t->game_base : g_game_base.load(std::memory_order_relaxed);
  if (!base) return false;
  double v = 0;
  if (!g_game.field(base, player, field, &v) || !(v == v)) return false;   // (NaN: unreadable)
  *out = v;
  return true;
}

// The guest base for reads and writes (a scope's, else the last one seen)
static uint8_t* game_read_base() {
  ThreadState* t = ts();
  return t->game_base ? t->game_base : g_game_base.load(std::memory_order_relaxed);
}
static bool game_set_mp(uint32_t player, double mp) {
  uint8_t* base = game_read_base();
  return player && base && g_game.set_mp && std::isfinite(mp) && mp >= 0 && g_game.set_mp(base, player, mp);
}
static int game_players(uint32_t* out, int max) {
  uint8_t* base = game_read_base();
  return base && g_game.players ? g_game.players(base, out, max) : 0;
}
static bool game_stage_size(double* w, double* h) {
  uint8_t* base = game_read_base();
  return base && g_game.stage_size && g_game.stage_size(base, w, h);
}
// hod.music (bh_sound.h): as game_sound, a game call on this worker's scope; -2 without one (no call made)
static int game_music(const char* cue) {
  ThreadState* t = ts();
  if (!g_game.music || !t->game_ctx || !t->game_base || t->broken) return -2;
  void* ctx = t->game_ctx;
  t->game_ctx = nullptr;   // (as game_call)
  int r = g_game.music(ctx, t->game_base, cue);
  t->game_ctx = ctx;
  return r;
}
static bool game_music_now(char* out, size_t n) {
  uint8_t* base = game_read_base();
  return base && g_game.music_now && g_game.music_now(base, out, n);
}
static bool game_stage_name(char* out, size_t n) {
  uint8_t* base = game_read_base();
  return base && g_game.stage_name && g_game.stage_name(base, out, n);
}
static int game_hooks(int tmpl, int8_t* st, int n) {   // (hod.debug.hooks; 0 without the bridge's function: the tests)
  uint8_t* base = game_read_base();
  return base && g_game.hooks ? g_game.hooks(base, tmpl, st, n) : 0;
}
static bool game_camera(double* r) {
  uint8_t* base = game_read_base();
  return base && g_game.camera && g_game.camera(base, r);
}
// hod.actors: the live game objects of one Kind (plain reads); -1 no stage (or no bridge)
static int game_actors(int kind, uint32_t* out, int max, uint32_t* walked) {
  uint8_t* base = game_read_base();
  *walked = 0;
  return base && g_game.actors ? g_game.actors(base, kind, out, max, walked) : -1;
}

// A declared enemy's stand-in: its declaration (-1: not one), fields and writes (no scope needed: plain reads/writes)
static int game_enemy_decl(uint32_t standin) {
  uint8_t* base = game_read_base();
  return standin && base && g_game.enemy_decl ? g_game.enemy_decl(base, standin) : -1;
}
static bool game_enemy_field(uint32_t standin, int field, double* out) {
  uint8_t* base = game_read_base();
  double v = 0;
  if (!standin || field < 0 || (field >= EF_COUNT && !tmpl_field_code_ok(field)) || !base || !g_game.enemy_field || !g_game.enemy_field(base, standin, field, &v) ||
      !std::isfinite(v))
    return false;
  *out = v;
  return true;
}
static int game_enemy_owned(uint32_t standin) {   // (hod.owns: GameBridge enemy_owned)
  uint8_t* base = game_read_base();
  return standin && base && g_game.enemy_owned ? g_game.enemy_owned(base, standin) : -1;
}
static bool game_enemy_op(uint32_t standin, int op, double a = 0, double b = 0) {
  uint8_t* base = game_read_base();
  return standin && base && g_game.enemy_op && std::isfinite(a) && std::isfinite(b) && g_game.enemy_op(base, standin, op, a, b);
}

// A declared enemy's shot request (plan part C): a game call (the list grows with the module's allocator), so only in
// a game scope, and only from that enemy's own think or dying handlers on this worker (the exe drains the list from
// the same update: no other worker may write it meanwhile)
static bool game_enemy_shot(uint32_t standin, const EnemyShotReq& r) {
  ThreadState* t = ts();
  if (!standin || t->thinking != standin || !g_game.enemy_shot || !t->game_ctx || !t->game_base || t->broken) return false;
  void* ctx = t->game_ctx;
  t->game_ctx = nullptr;   // (as game_call)
  bool ok = g_game.enemy_shot(ctx, t->game_base, standin, r);
  t->game_ctx = ctx;
  return ok;
}
// A declared shot's wrapper: its declaration (-1: not one), fields and writes (plain reads/writes)
static int game_shot_decl(uint32_t wrapper) {
  uint8_t* base = game_read_base();
  return wrapper && base && g_game.shot_decl ? g_game.shot_decl(base, wrapper) : -1;
}
static bool game_shot_field(uint32_t wrapper, int field, double* out) {
  uint8_t* base = game_read_base();
  double v = 0;
  if (!wrapper || field < 0 || (field >= SF_COUNT && !tmpl_field_code_ok(field)) || !base || !g_game.shot_field || !g_game.shot_field(base, wrapper, field, &v) ||
      !std::isfinite(v))
    return false;
  *out = v;
  return true;
}
static bool game_shot_op(uint32_t wrapper, int op, double a = 0, double b = 0) {
  uint8_t* base = game_read_base();
  return wrapper && base && g_game.shot_op && std::isfinite(a) && std::isfinite(b) && g_game.shot_op(base, wrapper, op, a, b);
}

// Part E: sprites (plain writes)
static bool game_enemy_sprite(uint32_t standin, const SpriteSet& s) {
  uint8_t* base = game_read_base();
  return standin && base && g_game.enemy_sprite && g_game.enemy_sprite(base, standin, s);
}
static bool game_shot_sprite(uint32_t wrapper, const SpriteSet& s) {
  uint8_t* base = game_read_base();
  return wrapper && base && g_game.shot_sprite && g_game.shot_sprite(base, wrapper, s);
}

// A shot from the skill factory (plan part D2): a game call, only from the shot_think handlers of the declared shot
// `from` on this worker (t->shot_thinking), as the compiled orb spawns its bolt pieces from its own update. While the
// call runs, t->spawning is set: the shot think thunk runs no handlers for a shot whose update the factory calls then.
static uint32_t game_spawn_shot(uint32_t from, const ShotSpawn& r) {
  ThreadState* t = ts();
  if (!from || t->shot_thinking != from || t->spawning || !g_game.spawn_shot || !t->game_ctx || !t->game_base || t->broken)
    return 0;
  void* ctx = t->game_ctx;
  t->game_ctx = nullptr;   // (as game_call)
  t->spawning = true;
  uint32_t w = g_game.spawn_shot(ctx, t->game_base, from, r);
  t->spawning = false;
  t->game_ctx = ctx;
  return w;
}

// Familiars G7 / G8: a skill object or a soul orb for a player, a game call only from that player's own update on
// this machine (t->in_owner_update with its player index); the new object, or 0
static uint32_t game_cast_skill(uint32_t player, int32_t owner, const ShotSpawn& r) {
  ThreadState* t = ts();
  if (!player || !t->in_owner_update || t->scope_source != 1 || t->owner_scope != owner || t->spawning ||
      !g_game.cast_skill || !t->game_ctx || !t->game_base || t->broken)
    return 0;
  void* ctx = t->game_ctx;
  t->game_ctx = nullptr;   // (as game_call)
  t->spawning = true;      // (as game_spawn_shot: a declared shot's update the factory runs gets no handlers then)
  uint32_t o = g_game.cast_skill(ctx, t->game_base, player, r);
  t->spawning = false;
  t->game_ctx = ctx;
  return o;
}
static uint32_t game_soul_orb(uint32_t enemy, uint32_t player, int32_t owner, double x, double y) {
  ThreadState* t = ts();
  if (!enemy || !player || !t->in_owner_update || t->scope_source != 1 || t->owner_scope != owner || !g_game.soul_orb ||
      !t->game_ctx || !t->game_base || t->broken)
    return 0;
  void* ctx = t->game_ctx;
  t->game_ctx = nullptr;   // (as game_call)
  uint32_t o = g_game.soul_orb(ctx, t->game_base, enemy, player, x, y);
  t->game_ctx = ctx;
  return o;
}
// A game object's kind while it is in the game's handle table, -1 gone (a read, any time)
static int game_object_kind(uint32_t object) {
  uint8_t* base = game_read_base();
  return object && base && g_game.object_kind ? g_game.object_kind(base, object) : -1;
}

// A host character's field (v0.23 D; no scope needed: plain reads/writes)
static bool game_host_rd(uint32_t player, int obj, uint32_t off, int type, double* out) {
  uint8_t* base = game_read_base();
  double v = 0;
  if (!player || !base || !g_game.host_rd || !g_game.host_rd(base, player, obj, off, type, &v) || !std::isfinite(v)) return false;
  *out = v;
  return true;
}
static bool game_player_tmpl(uint32_t player, const char* name, size_t n, double* out, int* type) {
  uint8_t* base = game_read_base();
  double v = 0;
  int ty = 0;
  if (!player || !base || !g_game.player_tmpl || !g_game.player_tmpl(base, player, name, n, &v, &ty) || !std::isfinite(v))
    return false;
  *out = v, *type = ty;
  return true;
}
static bool game_host_wr(uint32_t player, int obj, uint32_t off, int type, double v) {
  uint8_t* base = game_read_base();
  return player && base && g_game.host_wr && std::isfinite(v) && g_game.host_wr(base, player, obj, off, type, v);
}

// The game's skill kind of a cast kind (the spawn kinds of the cast event), or -1 (audit A4, RE 2026-12-01): the
// launcher's own conversion before the skill factory (824881C8: kind - 1 into the byte table 0x821DF3A0), and the same
// number is the factory's kind (82487EF8), the skill power's (82533878: each kind its set file's rows) and the
// mastery's (8245D008, which takes only 1, 3, 6 and 7). Cast kind 10 (martial arts) gets no launcher (8246C4B0) and
// factory kind 5 makes nothing: its power works. A cast_skill of it makes no object: since v0.39 it is a state
// request through the command path instead (GF_MARTIAL, bh_skill_api.h martial_cast).
static int game_skill_kind(int32_t cast_kind) {
  static const int8_t kGameKind[12] = {-1, 10 /* weapon */, 1 /* subweapon */, 0 /* soul */, 2 /* dark magic */,
                                       8 /* spell */, 3 /* glyph */, 6 /* spirit */, 7 /* beast */,
                                       4 /* weapon skill */, 5 /* martial art */, 9 /* union */};
  return cast_kind >= 1 && cast_kind <= 11 ? kGameKind[cast_kind] : -1;
}
// The game kinds the mastery call 8245D008 takes (item types 5, 9, 10, 11): only these reach it
static bool game_mastery_kind(int game_kind) { return game_kind == 1 || game_kind == 3 || game_kind == 6 || game_kind == 7; }

}  // namespace bh
