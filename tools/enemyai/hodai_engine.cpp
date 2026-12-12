// HoD enemy AI engine: compiled into a cloned enemy's module (hodlib/enemymodule.py adds it to the module's sources)
// so the enemy runs the AI made in the Enemy Maker. Facts: docs/research/ENEMY_AI.md.
//
// How it hooks in: every generated function `sub_X` is a weak alias of `__imp__sub_X` (both SDKs, made for hooks).
// This file defines the clone's THINK function (vtable slot 7, +28, called each frame with dt in f1) strongly, so the
// game's calls (and the module's function table) reach it; it calls `__imp__` for the enemy's own think when wanted.
//
// What it reads and writes (the DLC enemy object is a mirror the exe copies in before think and back after; the exe
// moves the body: position += velocity * dt, collision and gravity when enabled):
//   +156/+160 nearest player's position (0,0: none), +17596 its handle (-1: none), +164/+168 own position,
//   +172/+176 velocity (px/s), +67 airborne, +488/+492 HP / max HP (floats), +553 gravity on, +568..+619 wall,
//   ceiling and floor probes (the exe answers before think; the engine's own fallback when it can't ask the exe's
//   collision queries itself, see kExeWallL), +620/+624 offset, +629 on, +628 answer: the cell code
//   probe (CellCodeAt, also answered before think), +668..+680 the box rectangle (l, t, r, b ints),
//   +688 / +689 collision box request (from that rectangle) / all collision off,
//   parts vector +696 (132-byte parts: +0 animation, +28 changed, +40 finished, +48 flip 0/2 by HODAI_FLIP_*),
//   +17480 attack box off (1) / on (0), +456 shot request vector (60-byte requests; the exe empties it after think).
// The writes go through the DLC enemy library's own functions on the clone object wherever the library has one (see
// "The DLC enemy library's own functions" below: speed s123, position s122, gravity s163, collision off s75, flip s186,
// visible s187, scale s192, animation s199, the base's own turn function and PushEffect); the engine stores a field
// itself only where no library function exists (the box request +668/+688, the probes, +17480, part +16) or as the
// fail-closed fallback.
//
// Build defines (enemymodule.py): HODAI_HEADER (the module's generated header), HODAI_THINK / HODAI_THINK_IMP
// (sub_X / __imp__sub_X of the clone's think), HODAI_AI_AREA (guest address of the AI area in the clone's image),
// HODAI_BASE_BOX / HODAI_BOX_IN_THINK (how the base asks for collision), HODAI_BOX_L/T/R/B (the body box for "walls on"),
// HODAI_WALK_L/T/R/B (a walker's box when the base's own rectangle can't be read: enemyclone.WALK_BOX),
// HODAI_TURN / _KIND / _N / _SIG / _SIDE (the base's own turn function in the clone, enemyclone.TURN) with
// HODAI_TURN_PARTS / _OPP / _VBIT / _PARTS2 (the parts it writes: how many of the first list, which of them it flips
// the other way, which get Ryukibi's vertical bit, and how many of the second list +712) and
// HODAI_PUSH_FX / _N / _SIG (its PushEffect, enemyclone.PUSH_EFFECT) and HODAI_PART_BREAK / _N / _SIG / HODAI_PARTS
// (its own part break, enemyclone.PART_BREAK: Legion's), each only for the bases that have one, and
// HODAI_FLIP_LEFT / HODAI_FLIP_RIGHT (the part flip its own code stores for each side, enemyclone.FLIP), and
// HODAI_NO_FLIP (1: its own code never turns its body, enemyclone.NO_FLIP: the engine only keeps the AI's side).
// HODAI_WIDE_SPOT / _IMP, or HODAI_WIDE_MOVE / _IMP / _AT (enemyclone.WIDE_POINTS: the base's function that unpacks
// an online host's point, overridden to unwrap it on stages over 6553.6 px).
#include HODAI_HEADER

#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <unordered_map>

#include "hodai_game.h"
#include "hodai_sound.h"
#include "hodai_vm.h"

// (memory the host may read: the exe's code words the engine checks before it calls the exe's queries, as the HoD
// proxy's gok. The module imports kernel32 already; windows.h is used when the module's header brought it)
#if defined(_WINDOWS_) || defined(_MEMORYAPI_H_)
using HodaiMbi = MEMORY_BASIC_INFORMATION;
#else
struct HodaiMbi {
  void* BaseAddress;
  void* AllocationBase;
  unsigned long AllocationProtect;
  unsigned short PartitionId;
  unsigned long long RegionSize;
  unsigned long State, Protect, Type;
};
extern "C" __declspec(dllimport) unsigned long long __stdcall VirtualQuery(const void*, HodaiMbi*, unsigned long long);
// (HOD_AI_SEED, the fixed-seed switch for tests: the module links without the CRT, so no getenv)
extern "C" __declspec(dllimport) unsigned long __stdcall GetEnvironmentVariableA(const char*, char*, unsigned long);
#ifdef HODAI_ROOM_X   // (RoomXScope: its own image's word pages made writable)
extern "C" __declspec(dllimport) int __stdcall VirtualProtect(void*, unsigned long long, unsigned long, unsigned long*);
#endif
#endif

// How the base asks the game for collision (enemyclone.COLLISION): 688 a box from its rectangle (+668), 687 a box from
// its sprite (+664), 686 one feet point (Dracula), 0 never (no physics: no collision and no gravity from the game; such
// an enemy flies, and passes through walls, until the AI says "walls on": then the engine asks for HODAI_BOX_*)
#ifndef HODAI_BASE_BOX
#define HODAI_BASE_BOX 688
#endif
#ifndef HODAI_FLIP_RIGHT     // the part flip (+48) the base's own code stores facing right / left (enemyclone.FLIP:
#define HODAI_FLIP_RIGHT 2   // art that faces left is mirrored (2) to face right; the Bone Pillar, Death, the Ghost,
#define HODAI_FLIP_LEFT 0    // the Medusa Head, the Fleaman and Hisyouka have art that faces right: 0 right, 2 left)
#endif
#ifndef HODAI_NO_FLIP        // 1: the base's own code never turns its body (enemyclone.NO_FLIP: no part flip store, no
#define HODAI_NO_FLIP 0      // s186 call anywhere in it): the engine flips nothing and keeps the AI's side itself
#endif
#ifndef HODAI_BOX_IN_THINK   // 1: the base asks for it in its think only (the Merman, the Fish Head): not in mode 2
#define HODAI_BOX_IN_THINK 0
#endif
#ifndef HODAI_BOX_L          // the body box the engine asks for when the base has none of its own (enemyclone.FLY_BOX):
#define HODAI_BOX_L (-8)     // px from the position (sprite pivot), y down: l, t, r, b as the exe's box request (+668);
#define HODAI_BOX_T (-8)     // the exe makes the feet and wall points symmetric about the pivot, at most 25 px each side
#define HODAI_BOX_R 8
#define HODAI_BOX_B 8
#endif

extern "C" void HODAI_THINK_IMP(PPCContext& __restrict ctx, uint8_t* base);

namespace {

constexpr uint32_t kAiAreaSize = 0x10000;
constexpr uint32_t kGravSize = 8;               // (the gravity record, the area's last 8 bytes: enemyclone.write_gravity)
constexpr uint32_t kSoundsSize = 40;            // (its own sounds' record, just before it: enemyclone.write_sounds)
constexpr uint32_t kExeAllocate = 0x82441500;   // (size in r3) -> guest pointer in r3; the same in both recomps
constexpr uint32_t kExeFree = 0x8245BE70;
constexpr double kMaxSpeed = 3000.0;            // px/s: the most the engine ever writes (and never NaN or inf)
constexpr int kMaxLifts = 4;                    // 8 px moves a "walls on" may make to get its box out (32 px)
constexpr int kRetryFrames = 8;                 // frames between two checks while the box cannot come yet
constexpr int kJumpKeepFrames = 30;             // a jump kept while the box check runs is dropped when older (0.5 s)
constexpr uint32_t kMaxQueuedShots = 16;        // shot requests the vector at +456 may hold (the exe empties it each think)
constexpr uint32_t kMaxQueuedRects = 32;        // attack rectangles the vector at +396 may hold (the exe empties it each
                                                // frame after it registered them: s107)
constexpr int kRectsPerFrame = 8;               // `hitbox` rectangles one think may push
enum { MODE_NONE = 0, MODE_EXTEND = 1, MODE_REPLACE = 2 };

struct Program {
  bool loaded = false, ok = false;
  int mode = MODE_NONE;
  hodai::Program prg;
};
Program g_program;

struct Enemy {
  uint32_t handle = 0;
  hodai::State vm;
  // format 2 (GameHost::ext): the velocity setting (move 8, px a frame), its HP at its last think (-1 not read yet) and
  // whether it fell since, this think's dt
  double vel_x = 0, vel_y = 0, hp_last = -1, dt = 1.0 / 60;
  bool hit = false;
  hodai::Rate snd, fx;   // (sound / effect caps: hodai::Rate)
  uint32_t rects_frame = 0xFFFFFFFFu;   // (the think whose `hitbox` rectangles rects_n counts)
  int rects_n = 0;
  int harmless_box = -1;   // (harmless on: +17480 as it was before; -1 off)
  double home_x = 0, home_y = 0, leash = 0, time_in_state = 0;
  int move = -1;                 // enemyai.MOVES; -1: the AI never moved it (its own AI keeps moving it)
  double speed = 0;
  int gravity = -1, walls = -1;  // -1: as the enemy set them
  double attack_left = 0;
  int box_before = -1;           // the touch/attack box flag +17480 before an `attack` (restored after it); -1: none
  bool box_touched = false;      // the engine turned the box on at some point (replace start, an attack)
  int start_gravity = -1;        // +553 as the enemy had it when the AI started (given back if it is revived)
  // what the game runs for it now: physics (collision: a box, or Dracula's feet point), and a whole box (a body that
  // walls, floors and ceilings stop); set at the start from the base, changed only by `walls`
  bool physics = false, box = false;
  // a "walls on" waiting for its box (bases without one of its own; see the box check before GameHost). lift: 1 while
  // it waits; lift_q: the question of this check out now (kQuestions), -1 between two checks (lift_wait frames to the
  // next one); lifts: 8 px moves made since the "walls on"; lift_dir: +1 lifted up, -1 lowered in this check
  int lift = 0, lift_q = -1, lift_wait = 0, lifts = 0, lift_dir = 0;
  // in this check: the head's test point solid / the head deep, their pushes (head down > 0, feet up < 0), the push the
  // game will make; boxed_now: the check asked for the box this frame (its speed is held at 0 this frame too)
  bool head_solid = false, head_deep = false, boxed_now = false;
  int head_push = 0, feet_push = 0, push = 0;
  double jump_h = 0;             // a jump said while it waits for its box (the latest height): done once the box is on,
  int jump_age = 0;              // if that is at most kJumpKeepFrames frames after it was said (jump_age: frames since)
  double jumped = 0;             // a jump made this think (its height): its speed again in apply with the horizontal
                                 // speed the move ended with (the game caps the whole step)
  double fall_t = 0;             // the air time of the engine's own gravity while walls are off (hodgame::fall)
  hodgame::JumpCache jc;         // (the last jump_speed answer)
  // beside its own AI (mode 1), while the box check holds it: the speed it would have had (its own think's, or the
  // AI's move), given back before its own think next frame (the exe copies its speed back before every think, so its
  // own think would read the held 0: a base that keeps its speed across frames, such as the bat's swoop, would lose it)
  bool own_held = false;
  float own_vx = 0, own_vy = 0;
  // the engine's cell code question is out (+620..+629 as the enemy had them are kept and given back before its own
  // think next frame; Dracula and the Fish Man use this probe themselves: in mode 1 the engine never asks for them,
  // kOwnProbe); cell: its answer, -1: none
  bool cell_asked = false;
  uint8_t own_628 = 0, own_629 = 0;
  uint32_t own_620 = 0, own_624 = 0;
  int cell = -1;
  // the box check's question asked through the exe's cell query itself (GameHost::ask): its offset from the position,
  // answered at the start of the next think (as the probe would be); cell_mailbox: the direct query failed last time,
  // the next question goes through the probe (B-em-legion-walls-no-box: the probe's origin is not the position)
  bool cell_direct = false, cell_mailbox = false;
  float cell_dx = 0, cell_dy = 0;
  // the side the AI chose last (+1 right, -1 left; 0 none yet: set at its start from its body). The facing where a
  // turn shows nothing (turn_shows: a base whose own code never turns its body, or one with no parts such as Legion):
  // patrol, forward, shots and the probes go by it, so patrol does not turn back and forth at a wall it cannot turn at
  int side = 0;
  bool side_kept = false;        // the engine stored the turn function's side float itself (the fallback turn)
  uint32_t rng = 1;
  bool started = false;
  // its home room in mode 2: its own room +545 at its first think in a room (B-em-oa-room-home-unset: +543 is the base's own
  // state 0's store, which a copy that replaces its AI never runs; a live copy's +543 never matched its room)
  int home_room = 0;
  // `hide` (show 0): the body parts it hid (they were shown), shown again by the next `show`; hid: a hide since the
  // last show (AI_ENGINE_SHARED_RULES.md §3)
  uint32_t hid_mask = 0;
  bool hid = false;
  // a base kept hidden until the fight starts (HODAI_START_HIDDEN, AI_ENGINE_SHARED_RULES.md §4): hidden_start while
  // the engine still holds it back; look_owned: the AI has used show / hide / opacity (it shows itself, its intro)
  bool hidden_start = false, look_owned = false;
  // `own state N` (HODAI_OWN_STATE, AI_ENGINE_SHARED_RULES.md §8): own_n the base's own state its own think runs now
  // (-1 none); own_auto: the engine started it (his room measure at the replace start: the AI waits meanwhile);
  // own_frames: thinks it has run; own_box: the touch box +17480 before it; own_look: parts 0..2 shown before (bit i);
  // own_grav: the game's gravity +553 before a state that needs it on (his hops, leap, charge; -1 none)
  // own_seen: R. Queen Medusa's loop (state 1) has reached her flight (2); own_cap: Chimyriad's frame cap for this
  // state, from his measured room (0: the kind's own_cap)
  int own_n = -1, own_frames = 0, own_box = -1, own_grav = -1, own_cap = 0;
  bool own_auto = false, own_seen = false;
  uint32_t own_look = 0;
};
std::unordered_map<uint32_t, Enemy> g_enemies;
// The seeds (hodai::SeedSwitch, AI_ENGINE_SHARED_RULES.md §1): HOD_AI_SEED read once per module
hodai::SeedSwitch g_seed;
const hodai::SeedSwitch& seed_switch() {
  if (g_seed.state < 0) {
    char v[24] = {};
    unsigned long n = GetEnvironmentVariableA("HOD_AI_SEED", v, sizeof v);
    g_seed.set(n > 0 && n < sizeof v ? v : nullptr);
  }
  return g_seed;
}
// The game's own random number for this enemy, as its own code asks it (R. The Count, 0x8BF14E60: rand(key) through
// +17392 with the key +17404, r3 back): only when +17392 holds the exe's function the stand-in passes in (0x825C0818,
// ENEMY_AI.md "The services the stand-in passes in") and the key is set; 0 otherwise. sp: a frame on the guest stack
// (the caller checked its room); r1 is put back, the rest of the context by the caller's restore
constexpr uint32_t kDllRand = 17392, kDllKey = 17404, kExeRand = 0x825C0818;
uint32_t game_rand(PPCContext& ctx, uint8_t* base, uint32_t obj, uint32_t sp) {
  const uint32_t key = REX_LOAD_U32(obj + kDllKey);
  if (REX_LOAD_U32(obj + kDllRand) != kExeRand || key == 0xFFFFFFFFu) return 0;
  auto r1 = ctx.r1;
  ctx.r1.u64 = sp;
  ctx.r3.u64 = key;
  REX_CALL_INDIRECT_FUNC(kExeRand);
  const uint32_t r = ctx.r3.u32;
  ctx.r1 = r1;
  return r;
}
// The enemy's own gravity (apply_gravity, at the end of this namespace), per DLL object: its exe stand-in, found through
// the game's own handle lookup, and that stand-in's gravity scale +232 as found and as written
struct Grav {
  uint32_t handle = 0, standin = 0;   // (standin 0: none found yet: looked up again every kStandInRetry thinks)
  bool tried = false;
  uint16_t wait = 0;                  // (thinks until the next lookup while none is found)
  float own = 0, set = 0;             // (own: +232 as the stand-in has it by itself; set: the engine's last write, 0 none)
};
std::unordered_map<uint32_t, Grav> g_grav;
double standin_k(uint8_t* base, uint32_t obj);   // (the gravity scale the game applies to it: for the jump solver)

// whether the game gives this enemy physics by itself: its base asks for collision, and (in mode 2, where its own think
// does not run) not only from its think
inline bool has_collision() {   // physics: a box, or (686) Dracula's single feet point
  return HODAI_BASE_BOX != 0 && !(HODAI_BOX_IN_THINK && g_program.mode == MODE_REPLACE);
}
// whether the base asks for a whole box itself (688 / 687) where it runs in this mode: it walks (falls, stands on
// floors) by default. The others fly by default; "walls on" gives them the engine's box (HODAI_BOX_*). Dracula's feet
// point counts as no box until it is checked in the game that he stands on floors with it.
inline bool base_box() {
  return (HODAI_BASE_BOX == 688 || HODAI_BASE_BOX == 687) && !(HODAI_BOX_IN_THINK && g_program.mode == MODE_REPLACE);
}
// the engine's box, as the exe works out its wall points' x (82243B90): |floor((l - r) / 2)| = ceil((r - l) / 2), at
// most 25 (the same as floor((r - l) / 2) for the even widths of enemyclone.FLY_BOX)
constexpr int kBoxHalfRaw = (HODAI_BOX_R - HODAI_BOX_L + 1) / 2;
constexpr int kBoxHalf = kBoxHalfRaw > 25 ? 25 : kBoxHalfRaw < 0 ? 0 : kBoxHalfRaw;
// whether the base's own code uses the cell code probe (+620..+629): Dracula (sub_8BF12380, sub_8BF12B08) and the Fish
// Man (sub_88911588 .. sub_88912630); no other DLC enemy touches it outside the shared library code (a scan of the 42
// modules). Where its own think runs (mode 1) the engine leaves the probe to it: Dracula reads +628 == 0 as "the cell
// I asked is free" and scans on, so a question of the engine's (or its answer put back) would spoil his scan. (The
// Fish Man asks for its own box in its think, so in mode 1 it never waits for the engine's box anyway.)
constexpr bool kOwnProbe = HODAI_BASE_BOX == 686 || (HODAI_BASE_BOX == 688 && HODAI_BOX_IN_THINK);

// The exe's read-only collision queries, asked by the engine itself for wall_ahead / ledge_ahead (review round 38: the
// probe mailbox +568..+619 gives one point a side and one floor point, too few for a box's wall points, the deeper
// ledge probe and the slope rules): the stage-guarded services 0x8225B080 (left wall) / 0x8225B0C8 (right wall) /
// 0x8225B150 (floor) that a DLC enemy's own probes go through, and the cell type query sub_823C31D8 (a read-only leaf)
// given the stage pointer *0x8291D918; called as the module calls the exe's allocator (REX_CALL_INDIRECT_FUNC: the
// same addresses in both recomps). Before the first call the code there is checked against the words the tools know
// (the HoD proxy's checks for its engine, hodai_exe.h): a word that differs or can't be read leaves the engine on the
// mailbox probes (without the cell query's words: the queries, with the fallback slope rule). The probe logic is
// hodai_game.h's, the same as on base-game clones. (A module has no logging path: nothing says when it falls back to
// the mailbox. The HoD proxy checks the same words for base-game clones and logs a mismatch in hodmods/hodproxy.log
// when any are installed; a DLC module that fell back still turns at walls and ledges from the mailbox answers.)
constexpr uint32_t kExeWallL = 0x8225B080, kExeWallR = 0x8225B0C8, kExeFloor = 0x8225B150, kExeCell = 0x823C31D8,
                   kExeStageVar = 0x8291D918, kExeSlopeA = 0x82245998, kExeSlopeB = 0x82245A80;
constexpr uint32_t kCellRead = 28;   // (the stage object bytes sub_823C31D8 reads: +16 header, +20 / +24 its layers)
constexpr uint32_t kCellsMax = 1u << 22;   // (a map's cells believed: width * height from its header)
// While a ReadScope is open (one think's long walk, e.g. the Fuma trio's handle-table search), readable() remembers
// the last 8 readable regions it found and answers from them without a VirtualQuery: on the guest's large committed
// regions each query can take a millisecond, and thousands of them froze the game for seconds (game test 2026-12-03,
// FT1.1). Nothing is freed during one think on the game thread, so a region found readable stays readable until the
// scope closes.
struct ReadCache {
  const uint8_t* lo[8] = {};
  const uint8_t* hi[8] = {};
  int open = 0, next = 0;
};
ReadCache g_read;
struct ReadScope {
  ReadScope() { g_read.open++; }
  ~ReadScope() {
    if (--g_read.open == 0) g_read = ReadCache();
  }
  ReadScope(const ReadScope&) = delete;
  ReadScope& operator=(const ReadScope&) = delete;
};
inline bool readable(uint8_t* base, uint32_t a, uint32_t n) {   // (committed, not guarded, one region)
  if (!a || uint64_t(a) + n > 0x100000000ull) return false;
  const uint8_t* p = base + a;
  if (g_read.open)
    for (int i = 0; i < 8; i++)
      if (g_read.lo[i] && p >= g_read.lo[i] && p + n <= g_read.hi[i]) return true;
  HodaiMbi m;
  if (!VirtualQuery(p, &m, sizeof m) || m.State != 0x1000 /* MEM_COMMIT */) return false;
  if (m.Protect & (0x01 /* PAGE_NOACCESS */ | 0x100 /* PAGE_GUARD */)) return false;
  const uint8_t* lo = (const uint8_t*)m.BaseAddress;
  const uint8_t* hi = lo + m.RegionSize;
  if (g_read.open) {
    g_read.lo[g_read.next] = lo;
    g_read.hi[g_read.next] = hi;
    g_read.next = (g_read.next + 1) % 8;
  }
  return p + n <= hi;
}
constexpr uint32_t bl_word(uint32_t pc, uint32_t target) { return 0x48000001u | ((target - pc) & 0x03FFFFFCu); }
int g_exe_queries = -1;   // -1 not checked yet; 0 none (the mailbox probes); 1 the probe services; 2 and the cell query
int exe_queries(uint8_t* base) {
  if (g_exe_queries >= 0) return g_exe_queries;
  auto code_is = [&](uint32_t pc, uint32_t w) { return readable(base, pc, 4) && REX_LOAD_U32(pc) == w; };
  const uint32_t kStageLoad = 0x814AD918;   // lwz r10,-0x26e8(r10): the stage pointer 0x8291D918
  bool probes = code_is(kExeWallL + 0x18, kStageLoad) && code_is(kExeWallL + 0x28, bl_word(kExeWallL + 0x28, 0x823C2468)) &&
                code_is(kExeWallR + 0x18, kStageLoad) && code_is(kExeWallR + 0x28, bl_word(kExeWallR + 0x28, 0x823C2720)) &&
                code_is(kExeFloor + 0x14, kStageLoad) && code_is(kExeFloor + 0x28, bl_word(kExeFloor + 0x28, 0x823C2D80));
  bool cells = probes && code_is(kExeWallL + 0xC, 0x3D408292u) && code_is(kExeCell, 0xFBE1FFF8u) &&
               code_is(kExeCell + 4, 0x80C30014u) && code_is(kExeCell + 8, 0x2B060000u) &&
               code_is(0x82244348, bl_word(0x82244348, kExeCell)) && code_is(0x822443CC, bl_word(0x822443CC, kExeCell)) &&
               code_is(0x82244360, bl_word(0x82244360, kExeSlopeA)) && code_is(0x82244380, bl_word(0x82244380, kExeSlopeB)) &&
               code_is(kExeSlopeA, 0x546B063Eu) && code_is(kExeSlopeA + 4, 0x2B0B0041u) &&
               code_is(kExeSlopeB, 0x546B063Eu) && code_is(kExeSlopeB + 4, 0x2B0B0043u);
  g_exe_queries = cells ? 2 : probes ? 1 : 0;
  return g_exe_queries;
}

// The x extent [*l, *r) of the room of the cell at (x, y) along its row (the stage's cell word: room in the high
// byte, as the HoD proxy's stage_room_row reads it); false: no stage, outside the map, or no room there. Used by
// RoomXScope (Ryukotsuki clones) and by format 2's room_left / room_right (AI_ENGINE_SHARED_RULES.md §5)
bool roomx_row(uint8_t* base, float x, float y, float* l, float* r) {
  const uint32_t st = readable(base, kExeStageVar, 4) ? REX_LOAD_U32(kExeStageVar) : 0;
  if (!st || !readable(base, st + 0x10, 8)) return false;
  const uint32_t hdr = REX_LOAD_U32(st + 0x10), cells = REX_LOAD_U32(st + 0x14);
  if (!hdr || !cells || !readable(base, hdr + 4, 4)) return false;
  const int w = REX_LOAD_U8(hdr + 4) << 8 | REX_LOAD_U8(hdr + 5), h = REX_LOAD_U8(hdr + 6) << 8 | REX_LOAD_U8(hdr + 7);
  if (!(x >= 0.0f && y >= 0.0f && x < 1048576.0f && y < 1048576.0f)) return false;
  const int cx = int(x / 16.0f), cy = int(y / 16.0f);
  if (w <= 0 || h <= 0 || cx >= w || cy >= h || !readable(base, cells + uint32_t(cy * w) * 2, uint32_t(w) * 2)) return false;
  const uint32_t row = cells + uint32_t(cy * w) * 2;
  const uint8_t rm = REX_LOAD_U8(row + uint32_t(cx) * 2);
  if (!rm) return false;
  int a = cx, b = cx;
  while (a > 0 && REX_LOAD_U8(row + uint32_t(a - 1) * 2) == rm) a--;
  while (b < w - 1 && REX_LOAD_U8(row + uint32_t(b + 1) * 2) == rm) b++;
  *l = a * 16.0f;
  *r = (b + 1) * 16.0f;
  return true;
}

// Format 2's exe calls (GameHost::ext), each checked once by its words, fail closed (the same words the HoD proxy checks
// for base-game clones): the positional sound sub_82250AD8(id, x, y) (it checks the id itself); IsWaterAt
// sub_823C2340(x, y) (asked only with the stage set); the line test sub_8224E890(&a, &b) (f1 0.0 when clear); the
// particle of the Axe Knight's dust (a 0x90-byte block from the heap holder 0x828F5778's +0x30 through the allocator
// sub_825FC4B0, sub_8222DD18(obj, f1 65535, &params), its vtable 0x821E08C8's +0x18 (obj, &pos), sub_822328E8(&handle,
// obj), its +0 (obj, 1) when the handle is -1)
constexpr uint32_t kExeSound = 0x82250AD8, kExeWater = 0x823C2340, kExeSight = 0x8224E890, kExeAlloc = 0x825FC4B0,
                   kExeFxMake = 0x8222DD18, kExeFxReg = 0x822328E8, kExeFxVt = 0x821E08C8, kExeHeap = 0x828F5778;
int g_fmt2 = -1;   // bits: 1 sound, 2 water, 4 sight, 8 effect (-1 not checked yet)
int fmt2_calls(uint8_t* base) {
  if (g_fmt2 >= 0) return g_fmt2;
  auto code_is = [&](uint32_t pc, uint32_t w) { return readable(base, pc, 4) && REX_LOAD_U32(pc) == w; };
  int f = 0;
  if (code_is(kExeSound + 0xC, 0x7C8B07B4u) && code_is(kExeSound + 0x10, 0x7CAA07B4u)) f |= 1;
  if (code_is(kExeWater + 0x20, 0x83EBD918u) && code_is(kExeWater + 0x34, bl_word(kExeWater + 0x34, 0x823C3F30))) f |= 2;
  if (code_is(kExeSight + 0xC, 0xC0030000u) && code_is(kExeSight + 0x14, 0xC1A30004u)) f |= 4;
  if (code_is(0x822F5384, bl_word(0x822F5384, kExeFxMake)) && code_is(0x822F53BC, bl_word(0x822F53BC, kExeFxReg)) &&
      code_is(0x822F5340, 0x38800090u) && code_is(0x822F5348, bl_word(0x822F5348, kExeAlloc)) &&
      code_is(kExeFxMake + 0x20, 0x3D60821Eu) && code_is(kExeFxMake + 0x28, 0x396B08C8u) && readable(base, kExeFxVt, 0x1C) &&
      readable(base, kExeHeap + 0x30, 4))
    f |= 8;
  g_fmt2 = f;
  return f;
}

// The box check before the engine's box (bases without one of their own). The game puts an enemy back where it was,
// every frame (82243EA8, the 16 px freeze), while one of the box's points starts 16 px or more inside a solid [seen in
// code, r26-r28; not checked in the game]. Each frame with a box, in this order:
// - the first push (r25): the centre feet's floor depth at B (test point b - 1 + 1 from the position: y = B) when it is
//   1..16 px, else the head's ceiling depth at T (head point t + 1, tested at - 1: y = T) when 1..16 px; both: none
//   (with no vertical speed). Deeper is not pushed. Everything below is tested at y + that push;
// - with no horizontal speed, the wall points (x = +-(hw + 1), y as the box's wall points), right side first: a wall
//   cell (code & 2; the wall queries 823C2720 / 823C2468 look at that one cell) at its far column (15 on the right, 0
//   on the left: 16 px in) freezes [0x82244640-0x822448EC]; nearer its edge, it is pushed out toward the body, into
//   the cell beside it: when that one is a wall too, the next frame freezes there the same way;
// - the feet (centre (floor((l + r) / 2), b - 1), sides (floor((l - r) / 2) at least -25, floor((r - l) / 2) at most
//   25, b - 1)): the first one in a floor (code & 1, the floor query 823C2D80's test) freezes when its test point and
//   the cell above it (16 px up) are both floor [0x82244918-0x82244A70, 0x82245010-0x82245188];
// - the head: its test point and the cell below it both ceiling (code & 2, 823C29C8) [0x82244A94-0x82244BA8].
// So before it asks for the box the engine asks the cell code probe (+620/+624 offset, +629 on, the answer +628 before
// the next think; out of the level: 3), one cell a frame (kQuestions): the head (T, then T + 16 when T is solid) and
// the centre feet (B, then B - 16), which give the push; the other one of those two again after the push, the side
// feet (B - 16 first: free -> fine), the walls (the point's cell; when it is a wall, its column from the position, and
// the cell beside it toward the body), all at y + push. The centre feet deep with the head's test point free (sunk in
// a floor): up 8 px; the head deep with the feet free: down 8 px (then the whole check again; at most kMaxLifts moves
// after a "walls on", one way in a check). The centre feet deep with the head's test point solid too (the body inside
// a wall or a floor block, e.g. flying through a thick wall), anything else deep (a side foot, a wall point), or no
// move left: no box now and no move, the check again kRetryFrames later (the enemy flies on without collision
// meanwhile, and gets the box once it is clear). While the check runs, and in the frame the box is asked for, the
// engine holds its speed at 0, sideways and up and down (so the answers stay true where it asks for the box, and the
// game's push is the one worked out); beside its own AI (mode 1) the speed it would have had is given back before its
// own think the next frame, so a base that keeps its speed across frames (the bat's swoop, the Medusa Head's state 2)
// goes on with it after the check. A jump said meanwhile is kept and done the frame after the box came, unless it is
// older than kJumpKeepFrames by then (the AI has moved on). Not held: a base that writes its own position in its own
// code beside the AI (mode 1: Death, Gaibon, the Medusa Head in its state 3 where it writes its position...); it can
// be stuck once the box comes.
// Half cells and slopes count as whole cells here, and a side foot in a wall counts as deep (the game's horizontal
// push out of walls, which it adds to the feet, is not modelled). The known limit: this is not the game's whole
// collision step; "walls on" inside a space tighter than the box (a corridor lower than the box, beside a pillar
// thinner than the box) can still give it a box that leaves it stuck there until the AI says "walls off".
constexpr int floor_div2(int v) { return v >= 0 ? v / 2 : -((1 - v) / 2); }
constexpr int kFeetX[3] = {floor_div2(HODAI_BOX_L + HODAI_BOX_R),
                           floor_div2(HODAI_BOX_L - HODAI_BOX_R) < -25 ? -25 : floor_div2(HODAI_BOX_L - HODAI_BOX_R),
                           floor_div2(HODAI_BOX_R - HODAI_BOX_L) > 25 ? 25 : floor_div2(HODAI_BOX_R - HODAI_BOX_L)};
constexpr int kBoxTall = HODAI_BOX_B > HODAI_BOX_T ? HODAI_BOX_B - HODAI_BOX_T : HODAI_BOX_T - HODAI_BOX_B;
constexpr int kWallN = (kBoxTall - 4) / 16 > 10 ? 10 : (kBoxTall - 4) / 16 < 0 ? 0 : (kBoxTall - 4) / 16;
constexpr int wall_y(int i) { return kWallN == 0 ? floor_div2(HODAI_BOX_T + HODAI_BOX_B) : HODAI_BOX_B - 4 - 16 * i; }
// questions: 0 head T, 1 T + 16; 2 centre feet B, 3 B - 16; 4-5 after a push: the head (push up) or the centre feet
// (push down) again, at the pushed y (4 the test point, 5 the cell beyond it); 6-7 left foot (B - 16, then B), 8-9
// right foot; then per wall point i (0..kWallN) and side (right, left): its cell, then the cell beside it toward the
// body. Feet and walls at y + push.
constexpr int kQuestions = 10 + 4 * (kWallN + 1);
struct Question { int dx, dy, bit; };
constexpr Question question(int q, int push) {
  constexpr int cx = kFeetX[0], T = HODAI_BOX_T, B = HODAI_BOX_B;
  switch (q) {
    case 0: return {cx, T, 2};
    case 1: return {cx, T + 16, 2};
    case 2: return {cx, B, 1};
    case 3: return {cx, B - 16, 1};
    case 4: return push < 0 ? Question{cx, T + push, 2} : Question{cx, B + push, 1};
    case 5: return push < 0 ? Question{cx, T + push + 16, 2} : Question{cx, B + push - 16, 1};
    case 6: case 8: return {kFeetX[q / 2 - 2], B + push - 16, 1};
    case 7: case 9: return {kFeetX[q / 2 - 2], B + push, 1};
    default: break;
  }
  int k = (q - 10) / 2, side = k % 2 ? -1 : 1;
  return {side * (kBoxHalf + 1) - (q % 2 ? side * 16 : 0), wall_y(k / 2) + push, 2};
}

// guest memory (big-endian), through the module's own macros
inline float ld_f32(uint8_t* base, uint32_t a) {
  uint32_t u = REX_LOAD_U32(a);
  float f;
  memcpy(&f, &u, 4);
  return f;
}
inline double clampv(double v) { return std::isfinite(v) ? (v > kMaxSpeed ? kMaxSpeed : v < -kMaxSpeed ? -kMaxSpeed : v) : 0.0; }
// After a guest call the context is put back, except the FP control word cache: it must keep matching the real one
inline void restore(PPCContext& ctx, const PPCContext& saved) {
  auto fp = ctx.fpscr;
  ctx = saved;
  ctx.fpscr = fp;
}
inline void st_f32(uint8_t* base, uint32_t a, float f) {
  uint32_t u;
  memcpy(&u, &f, 4);
  REX_STORE_U32(a, u);
}

// Its own sounds (hodlib/enemysounds.py, hodai_sound.h): the record "HAIS" before the gravity record (enemyclone.
// write_sounds: the count, its tag), read each think. Its bank VX_ENEMY_<tag> is asked for once a stage from the
// package its stand-in came from (the stand-in's +0xF3B4 "<mount>:", as its Init builds a DLC boss's voice path), by
// the first of its enemies to think with room for a call; own_sound N then plays cue VX_<tag>_S<NN> at its position
// through sub_82239218 once both its banks are in the game's lists. Fail closed: no record, a damaged one, the two
// calls' code not as read, no stand-in found, an unreadable string: no sounds of its own (the AI goes on).
uint32_t find_standin(uint8_t* base, uint32_t obj, uint32_t handle);
constexpr uint32_t kStandInMount = 0xF3B4, kSndDllHandle = 17404;   // (kDllHandle below: the stand-in's handle)
struct OwnSounds {
  int code = -1;          // (the calls' code as read: -1 not checked yet)
  int count = 0;          // (this think's record: 0 none)
  char tag[hodsnd::kTagMax + 1] = {};
  char path[128] = {};    // (its bank's path this stage: "" not built yet)
  hodsnd::Bank bank;
};
OwnSounds g_snd;
bool area_sounds(uint8_t* base) {   // (the record read again: count and tag; a changed tag starts afresh)
  const uint8_t* r = base + HODAI_AI_AREA + kAiAreaSize - kGravSize - kSoundsSize;
  char tag[hodsnd::kTagMax + 1] = {};
  int n = 0;
  if (!memcmp(r, "HAIS", 4) && r[4] >= 1 && r[4] <= hodsnd::kMaxSounds && !r[5] && !r[6] && !r[7]) {
    memcpy(tag, r + 8, hodsnd::kTagMax);
    if (hodsnd::tag_ok(tag)) n = r[4];
  }
  if (!n) tag[0] = 0;
  if (strcmp(tag, g_snd.tag)) {
    memcpy(g_snd.tag, tag, sizeof tag);
    g_snd.path[0] = 0;
    g_snd.bank = hodsnd::Bank();
  }
  g_snd.count = n;
  if (n && g_snd.code < 0) {
    auto code_is = [&](uint32_t pc, uint32_t w) { return readable(base, pc, 4) && REX_LOAD_U32(pc) == w; };
    g_snd.code = hodsnd::code_ok(code_is) ? 1 : 0;
  }
  return n && g_snd.code == 1;
}
// `voice "VX_NAME"` (EXT 49): the game's play by name (hodsnd::kPlay) and its sound table's address words as read,
// checked once on their own (a clone with no Sounds list of its own never checks g_snd.code)
int g_voice_code = -1;   // (-1 not checked yet, 0 not as read: no voices, 1 as read)
bool voice_code(uint8_t* base) {
  if (g_voice_code < 0) {
    auto code_is = [&](uint32_t pc, uint32_t w) { return readable(base, pc, 4) && REX_LOAD_U32(pc) == w; };
    g_voice_code = hodsnd::code_ok(code_is) && hodsnd::table_ok(code_is) ? 1 : 0;
  }
  return g_voice_code == 1;
}
auto snd_game(uint8_t* base) {
  auto ok = [base](uint32_t a, uint32_t n) { return readable(base, a, n); };
  return hodsnd::Game<decltype(ok)>{base, ok};
}
// its bank's path from its stand-in's mount (once a stage: a new stage builds it again, as another package may bring it)
bool snd_path(uint8_t* base, uint32_t obj) {
  if (g_snd.path[0] && g_snd.bank.mgr) return true;
  if (!readable(base, obj + kSndDllHandle, 4)) return false;
  uint32_t st = find_standin(base, obj, REX_LOAD_U32(obj + kSndDllHandle)), s = st + kStandInMount;
  if (!st || !readable(base, s, 0x1C)) return false;
  uint32_t len = REX_LOAD_U32(s + 0x14), txt = REX_LOAD_U32(s + 0x18) >= 0x10 ? REX_LOAD_U32(s + 4) : s + 4;
  if (len < 2 || len > 0x20 || !readable(base, hodsnd::host(txt), len) || REX_LOAD_U8(txt + len - 1) != ':') return false;
  char mount[0x24] = {};
  for (uint32_t i = 0; i + 1 < len; i++) {
    char c = char(REX_LOAD_U8(txt + i));
    if (!((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_')) return false;
    mount[i] = c;
  }
  return hodsnd::bank_path(g_snd.path, sizeof g_snd.path, mount, g_snd.tag);
}
// each think, before the enemy's own: its bank asked for when its stage wants it (a call on its own frame below r1)
void own_sounds_think(PPCContext& ctx, uint8_t* base, uint32_t obj) {
  if (!area_sounds(base)) return;
  auto g = snd_game(base);
  uint32_t m = 0;
  float el = 0;
  if (g.stage_running(&m, &el) && (m != g_snd.bank.mgr || el < g_snd.bank.elapsed)) g_snd.path[0] = 0;
  if (!g_snd.path[0] && !snd_path(base, obj)) return;
  if (!hodsnd::want_load(g_snd.bank, g, g_snd.path)) return;
  uint32_t sp0 = ctx.r1.u32;
  if (sp0 < 0x3000 || !readable(base, (sp0 - 0x2000) & ~15u, 0x2000)) {
    g_snd.bank.tried = false;   // (no room this think: the next one asks)
    return;
  }
  PPCContext saved = ctx;
  uint32_t sp = (sp0 - 0x100) & ~15u, t = sp + 0x80;
  REX_STORE_U32(sp, sp0);
  memcpy(base + t, g_snd.path, strlen(g_snd.path) + 1);
  ctx.r1.u64 = sp;
  ctx.r3.u64 = t;
  REX_CALL_INDIRECT_FUNC(hodsnd::kLoad);
  restore(ctx, saved);
}

// The AI area is read again whenever it changes: the game keeps one module per clone, and each installed level writes
// its own copy of the AI into its package's clone XEX, so a later level may bring another AI (or none).
uint8_t g_header[12];
uint64_t g_hash = 0;

uint64_t area_hash(const uint8_t* p, uint32_t n) {   // FNV-1a
  uint64_t h = 1469598103934665603ull;
  for (uint32_t i = 0; i < n; i++) h = (h ^ p[i]) * 1099511628211ull;
  return h;
}

// full: also compare the program bytes (each time a new enemy starts); otherwise only the 12-byte header (each frame)
void refresh_program(uint8_t* base, bool full) {
  const uint8_t* area = base + HODAI_AI_AREA;   // (guest memory as stored: big-endian bytes)
  uint32_t len = uint32_t(area[8]) << 24 | uint32_t(area[9]) << 16 | uint32_t(area[10]) << 8 | area[11];
  bool valid = !memcmp(area, "HAIM", 4) && (area[4] == MODE_EXTEND || area[4] == MODE_REPLACE) &&
               len <= kAiAreaSize - 12 - kGravSize - kSoundsSize;   // (the records at the area's end are not the program's)
  bool same = g_program.loaded && !memcmp(g_header, area, 12);
  uint64_t h = 0;
  if (same && full && valid) {
    h = area_hash(area + 12, len);
    same = h == g_hash;
  }
  if (same) return;
  memcpy(g_header, area, 12);
  g_program.loaded = true;
  g_program.ok = false;
  g_program.mode = MODE_NONE;
  // (the area only changes after the module was unloaded and loaded again, so these enemies are gone: their
  // addresses may hold other objects now and must not be written)
  g_enemies.clear();
  g_grav.clear();
  if (!valid) return;
  g_hash = h ? h : area_hash(area + 12, len);
  if (!g_program.prg.load(area + 12, len)) return;
  g_program.mode = area[4];
  g_program.ok = true;
}

uint32_t part_addr(uint8_t* base, uint32_t obj, int i) {
  uint32_t b = REX_LOAD_U32(obj + 696), e = REX_LOAD_U32(obj + 700);
  if (!b || b + (i + 1) * 132 > e) return 0;
  return b + i * 132;
}
int part_count(uint8_t* base, uint32_t obj) {
  uint32_t b = REX_LOAD_U32(obj + 696), e = REX_LOAD_U32(obj + 700);
  return (b && e > b) ? int((e - b) / 132) : 0;
}

// The cell code probe for the engine: offset (+620/+624), on (+629); the exe answers the collision byte of that cell at
// +628 before the next think (out of the level: 3). The offset is NOT from the position: the think wrapper
// (sub_82252E88, 0x82253080-0x822531A4) adds it to sub_822400E0(stand-in, part 0, list 0): the world position of the
// stand-in's sprite part 0 (+88 plus that part's vt+60) when the stand-in has one (sub_82240C18: +278 set, +281 clear,
// part 0 in its list +264), else the constant (0, 0) at 0x82931AC0. Legion has no parts, so every question was asked
// around the map's origin and answered solid (B-em-legion-walls-no-box). So the engine asks the exe's cell query itself
// where it can (GameHost::ask) and uses this probe only as the fallback. The enemy's own probe state is kept the first
// time and put back by give_back_cell (before its own think next frame, or when the question is dropped).
void ask_cell(uint8_t* base, uint32_t obj, Enemy& e, float dx, float dy) {
  if (!e.cell_asked) {
    e.own_620 = REX_LOAD_U32(obj + 620);
    e.own_624 = REX_LOAD_U32(obj + 624);
    e.own_628 = REX_LOAD_U8(obj + 628);
    e.own_629 = REX_LOAD_U8(obj + 629);
    e.cell_asked = true;
  }
  st_f32(base, obj + 620, dx);
  st_f32(base, obj + 624, dy);
  REX_STORE_U8(obj + 629, 1);
}
// (give_back_cell / take_cell, after Lib: the answer byte +628 goes back through the library's s44)

// ---- The DLC enemy library's own functions, called on the clone object (the clone is our own copy of the DLC module,
// so its library code is ours to call; the engine writes a field itself only where the library has no function for
// it, or as the fail-closed fallback below). Facts: docs/research/ENEMY_AI.md 2.2 and ENEMY_DLLS.md 6.6.
// - Library slots, called through the object's vtable (+0) as the DLC enemies' own code calls them (`lwz r11,0(r3);
//   lwz r11,<slot*4>(r11); mtctr r11; bctrl`): the same 309-slot layout and the same leaf bodies in all 40 DLC bases
//   (each body's words below, read from every base's image; none has an image-relative word, so a clone's copy is
//   word for word the same). Before its first call each slot is checked: the vtable inside the module's image, its
//   target inside the module's code, and every word of the target the one listed; a slot that differs is never called.
// - The base's own turn function (HODAI_TURN, enemyclone.TURN: 16 bases have one), and its PushEffect for the shot
//   vector (HODAI_PUSH_FX, enemyclone.PUSH_EFFECT: 22 bases link it), are checked once by a signature of their words
//   (FNV-1a over the words, each lis/addis immediate masked: the clone's image is the base's moved by whole 64 KB
//   steps, so only those halves differ); a signature that differs leaves the turn to the library's s186 and the shot
//   to the engine's own push. The turn function writes its parts unchecked (as the library's part setters do), so it
//   is called only when the object has the parts it writes (HODAI_TURN_PARTS of the first list, HODAI_TURN_PARTS2 of
//   the second; Dracula's by his form); else the fallback turn below.
// - Every call goes through the guest-stack room check (Lib::room) first; without room, or with a slot that did not
//   check out, the engine makes the same stores as the library function itself (its last resort).
struct LibSlot {
  uint16_t off;   // vtable offset (slot * 4)
  uint8_t n;      // words of its body
  uint32_t w[11];
};
enum { L_OFF689, L_POS, L_VEL, L_GRAV, L_FLIP, L_VIS, L_SCALE, L_ANIM, L_CELL, L_S178, L_S228, L_S212, L_LINK, L_N };
constexpr LibSlot kLibSlots[L_N] = {
    {300, 2, {0x988302B1u, 0x4E800020u}},                                         // s75  stb r4,689(r3): all collision off
    {488, 5, {0xC0040000u, 0xD00300A4u, 0xC0050000u, 0xD00300A8u, 0x4E800020u}},  // s122 position (*r4, *r5) -> +164/+168
    {492, 5, {0xC0040000u, 0xD00300ACu, 0xC0050000u, 0xD00300B0u, 0x4E800020u}},  // s123 velocity (*r4, *r5) -> +172/+176
    {652, 2, {0x98830229u, 0x4E800020u}},                                         // s163 stb r4,553(r3): gravity on/off
    {744, 5, {0x814302B8u, 0x1D640084u, 0x7D6A5A14u, 0x90AB0030u, 0x4E800020u}},  // s186 part r4 +48 = r5 (flip)
    {748, 5, {0x814302B8u, 0x1D640084u, 0x7D6A5A14u, 0x98AB0029u, 0x4E800020u}},  // s187 part r4 +41 = r5 (visible)
    {768, 6, {0x814302B8u, 0x1D640084u, 0x7D6A5A14u, 0xD02B0038u, 0xD02B003Cu, 0x4E800020u}},   // s192 part r4 scale f1
    {796, 11, {0x814302B8u, 0x1D640084u, 0x7D6A5A14u, 0x39400000u, 0x39200001u, 0xD02B0054u, 0x90AB0000u, 0x98CB002Bu,
               0x994B0028u, 0x992B001Cu, 0x4E800020u}},   // s199 SetAnim(part r4, anim r5, mode r6 -> +43, f1 -> +84)
    {176, 2, {0x98830274u, 0x4E800020u}},                                         // s44  stb r4,628(r3): the cell answer
    {712, 6, {0x814302B8u, 0x1D640084u, 0x7D6A5A14u, 0x3940FFFFu, 0xB14B0068u, 0x4E800020u}},   // s178 part r4 +104 = -1
    {912, 4, {0x816302B8u, 0x1D440084u, 0x7C6B502Eu, 0x4E800020u}},              // s228 -> part r4's animation +0
    {848, 5, {0x814302C8u, 0x1D640084u, 0x7D6A5A14u, 0x90AB0030u, 0x4E800020u}},  // s212 second list's part r4 +48 = r5
    {1172, 2, {0x9083447Cu, 0x4E800020u}},                                        // s293 stw r4,17532(r3): link request
};
constexpr uint32_t kVtableBytes = 309 * 4;
inline bool in_image(uint32_t a, uint32_t n) {   // (the module's own image / code, where the build says it is)
#ifdef REX_IMAGE_BASE
  return uint64_t(a) >= uint64_t(REX_IMAGE_BASE) && uint64_t(a) + n <= uint64_t(REX_IMAGE_BASE) + uint64_t(REX_IMAGE_SIZE);
#else
  return a != 0;
#endif
}
inline bool in_code(uint32_t a, uint32_t n) {
#ifdef REX_CODE_BASE
  return uint64_t(a) >= uint64_t(REX_CODE_BASE) && uint64_t(a) + n <= uint64_t(REX_CODE_BASE) + uint64_t(REX_CODE_SIZE);
#else
  return in_image(a, n);
#endif
}
uint32_t g_lib_vt = 1;            // the vtable the slots were checked for (1: none yet)
uint32_t g_lib_fn[L_N] = {};      // each slot's function there, 0 when it did not check out
void lib_check(uint8_t* base, uint32_t vt) {
  g_lib_vt = vt;
  for (int k = 0; k < L_N; k++) {
    const LibSlot& s = kLibSlots[k];
    uint32_t fn = 0;
    if (in_image(vt, kVtableBytes) && readable(base, vt, kVtableBytes)) {
      uint32_t a = REX_LOAD_U32(vt + s.off);
      bool ok = (a & 3) == 0 && in_code(a, 4u * s.n) && readable(base, a, 4u * s.n);
      for (int i = 0; ok && i < s.n; i++) ok = REX_LOAD_U32(a + 4u * i) == s.w[i];
      if (ok) fn = a;
    }
    g_lib_fn[k] = fn;
  }
}
// (FNV-1a over the words as stored, big-endian, each lis/addis (opcode 15) with its immediate masked)
uint64_t code_sig(uint8_t* base, uint32_t a, uint32_t n) {
  uint64_t h = 0xCBF29CE484222325ull;   // (the FNV-1a offset basis, as enemyclone's signatures were made)
  for (uint32_t i = 0; i < n; i++) {
    uint32_t w = REX_LOAD_U32(a + 4 * i);
    if ((w >> 26) == 15) w &= 0xFFFF0000u;
    for (int b = 24; b >= 0; b -= 8) h = (h ^ ((w >> b) & 0xFF)) * 1099511628211ull;
  }
  return h;
}
int g_turn_ok = -1, g_push_ok = -1, g_break_ok = -1;   // -1 not checked yet, 0 no (or none in this base), 1 checked
bool own_fn_ok(uint8_t* base, int& cache, uint32_t a, uint32_t n, uint64_t sig) {
  if (cache < 0) cache = a && n && (a & 3) == 0 && in_code(a, 4 * n) && readable(base, a, 4 * n) && code_sig(base, a, n) == sig;
  return cache != 0;
}
bool turn_ok(uint8_t* base) {
#ifdef HODAI_TURN
  return own_fn_ok(base, g_turn_ok, HODAI_TURN, HODAI_TURN_N, HODAI_TURN_SIG);
#else
  (void)base;
  return false;
#endif
}
// The base's own part break (HODAI_PART_BREAK, enemyclone.PART_BREAK: Legion's 0x8BF13308(this, part)), which its
// own think calls for every part first thing each frame; checked by its signature as the turn function is
bool break_ok(uint8_t* base) {
#ifdef HODAI_PART_BREAK
  return own_fn_ok(base, g_break_ok, HODAI_PART_BREAK, HODAI_PART_BREAK_N, HODAI_PART_BREAK_SIG);
#else
  (void)base;
  return false;
#endif
}
bool push_ok(uint8_t* base) {
#ifdef HODAI_PUSH_FX
  return own_fn_ok(base, g_push_ok, HODAI_PUSH_FX, HODAI_PUSH_FX_N, HODAI_PUSH_FX_SIG);
#else
  (void)base;
  return false;
#endif
}

uint32_t list2_count(uint8_t* base, uint32_t obj) {   // (the second parts list, begin +712 / end +716: Ryukibi's)
  uint32_t b = REX_LOAD_U32(obj + 712), e = REX_LOAD_U32(obj + 716);
  return (b && e > b) ? (e - b) / 132 : 0;
}
#ifdef HODAI_TURN
#ifndef HODAI_TURN_PARTS     // (a build of the tools before the part counts: part 0 only, the fewest any turn writes)
#define HODAI_TURN_PARTS 1
#endif
#ifndef HODAI_TURN_OPP
#define HODAI_TURN_OPP 0
#endif
#ifndef HODAI_TURN_VBIT
#define HODAI_TURN_VBIT 0
#endif
#ifndef HODAI_TURN_PARTS2
#define HODAI_TURN_PARTS2 0
#endif
// What the turn function stores beyond its side float and parts (enemyclone.TURN_PROBE / TURN_S178 / TURN_FLIP0, read
// from each function): its floor probe, +568 = side * HODAI_TURN_PROBE_X, +572 = HODAI_TURN_PROBE_Y, +616 = 1 (the
// zombie's 88411FC0..88411FDC, Kyokotsu's 89213678..89213694, seven more: HODAI_TURN_PROBE 1); s178 on part 0 (its
// +104 = -1: the Warg's 88E11900, Ryukotsu's 8BF125EC); flip 0 while part 0 plays animations HODAI_TURN_FLIP0_LO..HI
// (Ryukotsu's 8BF125B0..8BF125C0). The fallback turn makes them too
#ifndef HODAI_TURN_PROBE
#define HODAI_TURN_PROBE 0
#define HODAI_TURN_PROBE_X 0
#define HODAI_TURN_PROBE_Y 0
#endif
#ifndef HODAI_TURN_S178
#define HODAI_TURN_S178 0
#endif
#ifndef HODAI_TURN_FLIP0_LO
#define HODAI_TURN_FLIP0_LO 1
#define HODAI_TURN_FLIP0_HI 0
#endif
// Dracula's turn function (kind 2) and his think: his form +17624 (r5 = 3 reads it) says which parts it flips (forms
// 0 / 1: parts 1 and 2; 2: part 0; 4: all three; others none), and his facing byte +17640 (1 right) is what his own
// code passes it in r4: his states store it, then call it (8BF14C38, 8BF14EB0; his think turns him by it each frame:
// 8BF1308C, 8BF13BC4, 8BF14160 ...). (sub_8BF14FA8; ENEMY_DLLS.md 6.6)
constexpr uint32_t kDraculaForm = 17624, kDraculaFace = 17640;
// Ryukibi's turn function adds the vertical flip (+1) to part 0 when its float +17620 is <= 0.0 (89293958, 89293998)
constexpr uint32_t kRyukibiVSrc = 17620;
uint32_t dracula_parts(uint8_t* base, uint32_t obj) {   // (bit i: part i, as his turn function for his form now)
  uint32_t f = REX_LOAD_U32(obj + kDraculaForm);
  return f == 0 || f == 1 ? 6u : f == 2 ? 1u : f == 4 ? 7u : 0u;
}
// the object has every part the base's own turn function writes (it writes them unchecked)
bool turn_parts_ok(uint8_t* base, uint32_t obj) {
  int need = HODAI_TURN_PARTS;
  if (HODAI_TURN_KIND == 2) {
    uint32_t m = dracula_parts(base, obj);
    need = m & 4 ? 3 : m & 2 ? 2 : m & 1 ? 1 : 0;
  }
  return part_count(base, obj) >= need && list2_count(base, obj) >= uint32_t(HODAI_TURN_PARTS2);
}
#endif
#ifdef HODAI_TURN
// R. The Count in "Only my AI" (turn kind 2; AI_ENGINE_SHARED_RULES.md §6), what his skipped think does each frame:
// - his body box: descriptor +17452's part +17456 (Init stores 3, no part: no box, so he could not be hit) is part 2,
//   his head, in forms 0 / 1 and part 0 in form 2 (the tail of 0x8BF12380 and his think 0x8BF12800 pick it while that
//   part's fader says hittable; a hidden part's box does not count, ENEMY_AI.md "The body box", and `harmless` turns
//   the box off: the script's hide / harmless are his faders' shown / hittable);
// - his head's drawn offset: part 2 +64 / +68 = +17684 / +17688, which his rise moves from 0 to the word 0x8BF01D38
//   (-44.0, read in the module 2026-12-08) and which stays there for the fight: drawn 44 px up in forms 0 / 1.
constexpr uint32_t kDraculaBoxPart = 17456;
constexpr float kDraculaHeadY = -44.0f;
void dracula_frame(uint8_t* base, uint32_t obj) {
  if (HODAI_TURN_KIND != 2) return;
  const uint32_t f = REX_LOAD_U32(obj + kDraculaForm);
  if (f == 0 || f == 1) REX_STORE_U32(obj + kDraculaBoxPart, part_addr(base, obj, 2) ? 2u : 3u);
  else if (f == 2) REX_STORE_U32(obj + kDraculaBoxPart, part_addr(base, obj, 0) ? 0u : 3u);
}
#endif
// The part its own code plays its body's animations on (`anim`, an attack's animation, anim_done, anim_frame;
// AI_ENGINE_SHARED_RULES.md §3): part 0, except R. The Count (turn kind 2): part 1 in his forms 0 and 1 (his teleport's
// anim 2 and hellfire's anim 3 are SetAnim stores on part 1: 0x8BF12F50, 0x8BF13348), part 0 in his true form
int anim_part(uint8_t* base, uint32_t obj) {
#ifdef HODAI_TURN
  if (HODAI_TURN_KIND == 2) {
    const uint32_t f = REX_LOAD_U32(obj + kDraculaForm);
    if (f == 0 || f == 1) return 1;
  }
#endif
  (void)base;
  (void)obj;
  return 0;
}
// Its body parts (bit i: part i), which the picture actions act on (AI_ENGINE_SHARED_RULES.md §3): the parts its own
// turn function flips (enemyclone.TURN: the first HODAI_TURN_PARTS of the first list; R. The Count by his form,
// dracula_parts), only those it has; part 0 for a base without one (or no part at all: 0)
uint32_t body_parts(uint8_t* base, uint32_t obj) {
  uint32_t m = 1;
#ifdef HODAI_TURN
  if (HODAI_TURN_KIND == 2) {
    if (uint32_t d = dracula_parts(base, obj)) m = d;
  } else {
    m = HODAI_TURN_PARTS >= 1 && HODAI_TURN_PARTS <= 8 ? (1u << HODAI_TURN_PARTS) - 1u : 1u;
  }
#endif
  const int n = part_count(base, obj);
  return n >= 32 ? m : m & ((1u << n) - 1u);
}
// The body parts a reveal shows (a `show` with no hide before it, a start-hidden copy's first `opacity`, an own state's
// end): its body parts without the ones its own code shows only at one moment (enemyclone.EFFECT_PARTS: R. Red
// Skeleton's death animation, the trio's partner heads; B-em-ai-show-hidden-parts). Never none while it has a body part
#ifndef HODAI_EFFECT_PARTS
#define HODAI_EFFECT_PARTS 0u
#endif
uint32_t look_parts(uint8_t* base, uint32_t obj) {
  const uint32_t m = body_parts(base, obj), l = m & ~uint32_t(HODAI_EFFECT_PARTS);
  return l ? l : m;
}
// whether turning it shows: a base whose own code turns its body, with parts. Else (enemyclone.NO_FLIP: the Phantom
// Bat, Queen Medusa, the Fire Pillar, Peepilliary, Beelzebub and Legion store no flip and call no s186 anywhere in
// their own code; Legion has no parts in its first list at all) the engine flips nothing (the art keeps the way its
// own code draws it) and keeps the AI's side itself (Enemy::side)
inline bool turn_shows(uint8_t* base, uint32_t obj) { return !HODAI_NO_FLIP && part_count(base, obj) > 0; }

// The calls on one object. Each call clobbers the volatile registers; only r1 is put back here (the next call's
// stack), the rest of the context by the think's restore before its next use of it (as GameHost::ask).
// A call that takes pointers (s122 / s123 and PushEffect) gets a frame of its own: r1 lowered by kFrame for the call,
// the arguments at kArgs above the new r1, so the callee's frame and anything it calls (PushEffect's grow calls the
// exe's allocator) grow below them, never over them; all of it inside the 8 KB room() checked below r1.
constexpr uint32_t kFrame = 0x100, kArgs = 0x80;
struct Lib {
  PPCContext& ctx;
  uint8_t* base;
  uint32_t obj;
  int8_t room_c = -1;   // (this think's room(): read once; r1 is the same before every call)
  Lib(PPCContext& c, uint8_t* b, uint32_t o) : ctx(c), base(b), obj(o) {}
  // room on the guest stack for a call (as the HoD proxy's gok(sp - 0x2000) before its guest calls): the 8 KB below
  // r1 committed and readable, r1 itself believable. Without it the engine calls nothing this think (it reads the
  // mailbox probes instead of the exe's queries, and makes the library's stores itself)
  bool room() {
    if (room_c < 0) {
      uint32_t sp = ctx.r1.u32;
      room_c = int8_t(sp >= 0x3000 && readable(base, (sp - 0x2000) & ~15u, 0x2000) ? 1 : 0);
    }
    return room_c != 0;
  }
  uint32_t slot(int k) {   // the checked library function of slot k on this object, 0: none (or no room)
    if (!room()) return 0;
    uint32_t vt = REX_LOAD_U32(obj);
    if (vt != g_lib_vt) lib_check(base, vt);
    return g_lib_fn[k];
  }
  // sp: the r1 for the call (frame()), 0 the caller's own
  void call(uint32_t fn, uint64_t r4, uint64_t r5 = 0, uint64_t r6 = 0, double f1 = 0, uint32_t sp = 0) {
    auto r1 = ctx.r1;
    if (sp) ctx.r1.u64 = sp;
    ctx.r3.u64 = obj;
    ctx.r4.u64 = r4;
    ctx.r5.u64 = r5;
    ctx.r6.u64 = r6;
    ctx.f1.f64 = f1;
    REX_CALL_INDIRECT_FUNC(fn);
    ctx.r1 = r1;
  }
  // the frame for a call that takes pointers (see kFrame): its r1, the back chain to the caller's r1 at +0 as a guest
  // frame has it; the arguments go at sp + kArgs (only called after room())
  uint32_t frame() {
    uint32_t sp = (ctx.r1.u32 - kFrame) & ~15u;
    REX_STORE_U32(sp, ctx.r1.u32);
    return sp;
  }
  // two floats for a setter that takes pointers (s122 / s123), in the call's frame
  void call_pair(uint32_t fn, float a, float b) {
    uint32_t sp = frame(), t = sp + kArgs;
    st_f32(base, t, a);
    st_f32(base, t + 4, b);
    call(fn, t, t + 4, 0, 0, sp);
  }
  void velocity(double vx, double vy) {   // s123 (the exe's own push setter for +172/+176)
    float fx = float(clampv(vx)), fy = float(clampv(vy));
    if (uint32_t fn = slot(L_VEL)) return call_pair(fn, fx, fy);
    st_f32(base, obj + 172, fx);
    st_f32(base, obj + 176, fy);
  }
  void position(float x, float y) {   // s122
    if (uint32_t fn = slot(L_POS)) return call_pair(fn, x, y);
    st_f32(base, obj + 164, x);
    st_f32(base, obj + 168, y);
  }
  void gravity(uint8_t on) {   // s163 (vt+652), as the DLC enemies' Init and death code call it
    if (uint32_t fn = slot(L_GRAV)) return call(fn, on);
    REX_STORE_U8(obj + 553, on);
  }
  // s75 (vt+300): 1 all collision off, as the Fish Man's, Dracula's, the Hbsr's and the Fish Head's code call it; 0
  // takes back an "off" still pending
  void collision_off(uint8_t v = 1) {
    if (uint32_t fn = slot(L_OFF689)) return call(fn, v);
    REX_STORE_U8(obj + 689, v);
  }
  // part setters (the library's take the index unchecked: the caller makes sure the part is there)
  void flip(int part, uint32_t flags) {   // s186
    if (uint32_t fn = slot(L_FLIP)) return call(fn, uint64_t(part), flags);
    REX_STORE_U32(REX_LOAD_U32(obj + 696) + part * 132 + 48, flags);
  }
  void visible(int part, bool on) {   // s187
    if (uint32_t fn = slot(L_VIS)) return call(fn, uint64_t(part), on ? 1 : 0);
    REX_STORE_U8(REX_LOAD_U32(obj + 696) + part * 132 + 41, on ? 1 : 0);
  }
  void scale(int part, float s) {   // s192 (x and y)
    if (uint32_t fn = slot(L_SCALE)) return call(fn, uint64_t(part), 0, 0, double(s));
    uint32_t p = REX_LOAD_U32(obj + 696) + part * 132;
    st_f32(base, p + 56, s);
    st_f32(base, p + 60, s);
  }
  void anim(int part, uint32_t n, uint8_t mode, float speed) {   // s199 SetAnim: +0, +43, +84; +40 = 0, +28 = 1
    if (uint32_t fn = slot(L_ANIM)) return call(fn, uint64_t(part), n, mode, double(speed));
    uint32_t p = REX_LOAD_U32(obj + 696) + part * 132;
    st_f32(base, p + 84, speed);
    REX_STORE_U32(p + 0, n);
    REX_STORE_U8(p + 43, mode);
    REX_STORE_U8(p + 40, 0);
    REX_STORE_U8(p + 28, 1);
  }
  void cell_answer(uint8_t v) {   // s44 (vt+176): the cell code probe's answer byte +628
    if (uint32_t fn = slot(L_CELL)) return call(fn, v);
    REX_STORE_U8(obj + 628, v);
  }
  // s212 (vt+848, lwz r10,0x2C8(r3) / mulli / add / stw r5,48 / blr: the same body in all 40 DLC bases): part r4 of
  // the second list (+712) gets flip r5 (Ryukibi's turn copies part 0's flip there); without the slot or room the same
  // store directly
  void flip2(int part, uint32_t flags) {
    if (uint32_t fn = slot(L_S212)) return call(fn, uint64_t(part), flags);
    REX_STORE_U32(REX_LOAD_U32(obj + 712) + part * 132 + 48, flags);
  }
  // s293 (vt+1172, stw r4,17532(r3)): asks the game to link the object of handle r4 (the exe answers it before the next
  // think: s294 +17536 then holds that object), as the Fuma trio's setup calls it after its partner lookup
  void link(uint32_t handle) {
    if (uint32_t fn = slot(L_LINK)) return call(fn, handle);
    REX_STORE_U32(obj + 17532, handle);
  }
  void part_unlink(int part) {   // s178 (vt+712): part +104 (u16) = -1, as the Warg's and Ryukotsu's turns call it
    if (uint32_t fn = slot(L_S178)) return call(fn, uint64_t(part));
    uint32_t p = REX_LOAD_U32(obj + 696) + part * 132;
    REX_STORE_U8(p + 104, 0xFF);
    REX_STORE_U8(p + 105, 0xFF);
  }
  // s228 (vt+912, lwz r11,0x2B8(r3) / mulli / lwzx r3 / blr): part r4's animation +0, as Ryukotsu's own turn reads it
  // (its flip 0 in its animations 4..10); without the slot or room the same load directly
  uint32_t anim_of(int part) {
    if (uint32_t fn = slot(L_S228)) {
      call(fn, uint64_t(part));
      return ctx.r3.u32;
    }
    return REX_LOAD_U32(REX_LOAD_U32(obj + 696) + part * 132);
  }
  // the base's own turn function (enemyclone.TURN), side +1 right / -1 left: kind 1 takes the side in f1 (it compares
  // it with 0.0), kind 2 is Dracula's (r4 = 1 facing right, r5 = 3: the parts of his form now, as his think calls it;
  // his facing byte +17640 is stored first with the same value, as his own states do before they call it, so his
  // think, which turns him by that byte each frame beside the AI, keeps the AI's side).
  // false: none, or not checked out, or no room, or the object lacks a part it writes (the caller's fallback turn)
  bool turn(int dir) {
#ifdef HODAI_TURN
    if (!room() || !turn_ok(base) || !turn_parts_ok(base, obj)) return false;
    if (HODAI_TURN_KIND == 2) {
      uint8_t right = dir > 0 ? 1 : 0;
      REX_STORE_U8(obj + kDraculaFace, right);   // (his own field: no library setter; his code stores it, as here)
      call(HODAI_TURN, right, 3);
    } else {
      call(HODAI_TURN, 0, 0, 0, dir > 0 ? 1.0 : -1.0);
    }
    return true;
#else
    (void)dir;
    return false;
#endif
  }
  // the base's PushEffect(this, &request) for the 60-byte request vector +456 (the library's push_back and its grow,
  // through the factory's allocator); false: none in this base, not checked out, or no room
  bool push_effect(const uint8_t* req) {
#ifdef HODAI_PUSH_FX
    if (!room() || !push_ok(base)) return false;
    uint32_t sp = frame(), t = sp + kArgs;   // (the record in the call's frame, above its r1: the grow's allocator
    memcpy(base + t, req, 60);               // call runs below it. Guest memory as stored: built big-endian already)
    call(HODAI_PUSH_FX, t, 0, 0, 0, sp);
    return true;
#else
    (void)req;
    return false;
#endif
  }
};

// the engine's cell code question taken back: the enemy's own probe state as it was (the answer byte through s44)
void give_back_cell(Lib& lib, Enemy& e) {
  if (!e.cell_asked) return;
  uint8_t* base = lib.base;
  uint32_t obj = lib.obj;
  REX_STORE_U32(obj + 620, e.own_620);
  REX_STORE_U32(obj + 624, e.own_624);
  lib.cell_answer(e.own_628);
  REX_STORE_U8(obj + 629, e.own_629);   // (the probe off again, unless the enemy had it on)
  e.cell_asked = false;
}
// the answer to the engine's question, read before anything else runs this frame (-1: none was asked)
void take_cell(Lib& lib, Enemy& e) {
  e.cell = -1;
  if (!e.cell_asked) return;
  uint8_t* base = lib.base;
  e.cell = REX_LOAD_U8(lib.obj + 628);
  give_back_cell(lib, e);
}

// The side it faces: +1 right, -1 left. Where a turn shows nothing (turn_shows), the AI's own side (Enemy::side, once
// it has one). Where the base's own turn function is used, its own side field (HODAI_TURN_SIDE: the float that
// function sets to -1.0 / 1.0, or the engine's fallback turn did) when it holds one (else, before its first turn, the
// flip); otherwise part 0's flip, read by the base's own convention (HODAI_FLIP_RIGHT: 2 for art that faces left, 0
// for the six whose art faces right; any other flip counts as left, as before)
int facing(uint8_t* base, uint32_t obj, const Enemy& e) {
  if (e.side && !turn_shows(base, obj)) return e.side;
#ifdef HODAI_TURN_SIDE
  if (turn_ok(base) || e.side_kept) {
    float s = ld_f32(base, obj + HODAI_TURN_SIDE);
    if (s >= 0.5f && s <= 2.0f) return 1;
    if (s <= -0.5f && s >= -2.0f) return -1;
  }
#endif
  uint32_t p = part_addr(base, obj, 0);
  return p && REX_LOAD_U32(p + 48) == uint32_t(HODAI_FLIP_RIGHT) ? 1 : -1;
}
// turn it to a side: the AI's side kept (Enemy::side); nothing more where a turn shows nothing (turn_shows). Else the
// base's own turn function (only when it faces the other way: its function also sets its own side and, in most bases,
// its floor probe; its flips are left as it made them, e.g. Ryukotsu's flip 0 in some of its animations), else the
// fallback turn: the library's s186 on each part whose flip is not that side's. Where the base has a turn function
// whose words checked out but which the engine could not call (no room on the guest stack, a part it writes missing),
// the fallback makes that function's stores: its side float (and Dracula's facing byte), its floor probe (+568 = side
// * x, +572 = y, +616 = 1), only the parts it writes, each by its rule (Kyokotsu's part 1 the other way, Ryukibi's
// vertical bit on part 0 and its second list's part 0 a copy of part 0's flip, Dracula's parts by his form,
// Ryukotsu's flip 0 in its animations 4..10), and s178 on part 0 (the Warg, Ryukotsu). Where its words differ, none of
// that is trusted (the offsets and rules are the base's as read): the plain s186 turn of a base without one, no side
// float, no facing byte, no probe. The last resort (the user's rule: the game's functions first, ours only without
// them)
void turn_to(Lib& lib, Enemy& e, int dir) {
  uint8_t* base = lib.base;
  uint32_t obj = lib.obj;
  e.side = dir;
  if (!turn_shows(base, obj)) return;
  if (turn_ok(base) && (facing(base, obj, e) == dir || lib.turn(dir))) return;
  uint32_t want = dir > 0 ? uint32_t(HODAI_FLIP_RIGHT) : uint32_t(HODAI_FLIP_LEFT);
  int n = part_count(base, obj);
#ifdef HODAI_TURN
  if (turn_ok(base)) {
    uint32_t other = dir > 0 ? uint32_t(HODAI_FLIP_LEFT) : uint32_t(HODAI_FLIP_RIGHT);
    float side = dir > 0 ? 1.0f : -1.0f;
    st_f32(base, obj + HODAI_TURN_SIDE, side);   // (its own field: no library setter)
    e.side_kept = true;
    uint32_t mask = (1u << HODAI_TURN_PARTS) - 1;
    if (HODAI_TURN_KIND == 2) {
      REX_STORE_U8(obj + kDraculaFace, dir > 0 ? 1 : 0);
      mask = dracula_parts(base, obj);
    }
    for (int i = 0; i < n && i < 32; i++) {
      if (!(mask >> i & 1)) continue;
      uint32_t f = (HODAI_TURN_OPP >> i & 1) ? other : want;
      if ((HODAI_TURN_VBIT >> i & 1) && ld_f32(base, obj + kRyukibiVSrc) <= 0.0f) f |= 1;
      if (i == 0 && HODAI_TURN_FLIP0_LO <= HODAI_TURN_FLIP0_HI) {   // (Ryukotsu: flip 0 in those animations; part 0's
        uint32_t an = lib.anim_of(0);                                 // animation through s228, as its own turn)
        if (an >= uint32_t(HODAI_TURN_FLIP0_LO) && an <= uint32_t(HODAI_TURN_FLIP0_HI)) f = 0;
      }
      if (REX_LOAD_U32(part_addr(base, obj, i) + 48) != f) lib.flip(i, f);
    }
    if (HODAI_TURN_PARTS2 > 0 && list2_count(base, obj) >= 1 && n >= 1)   // (the second list's setter s212)
      lib.flip2(0, REX_LOAD_U32(part_addr(base, obj, 0) + 48));
    if (HODAI_TURN_S178 && n >= 1) lib.part_unlink(0);
    if (HODAI_TURN_PROBE) {   // (the probe offsets have no setter: the engine's own stores, as elsewhere)
      st_f32(base, obj + 568, side * float(HODAI_TURN_PROBE_X));
      st_f32(base, obj + 572, float(HODAI_TURN_PROBE_Y));
      REX_STORE_U8(obj + 616, 1);
    }
    return;
  }
#endif
  for (int i = 0; i < n; i++)
    if (REX_LOAD_U32(part_addr(base, obj, i) + 48) != want) lib.flip(i, want);
}

void end_attack(uint8_t* base, uint32_t obj, Enemy& e);

// ---- `own state N` (EXT 48, "Only my AI"): the base's own state N, run by its own think (AI_ENGINE_SHARED_RULES.md
// §8; the read: docs/research/ai_copies/DLL_FcDracula_OWN_STATE.md). Per base (enemyclone.OWN_STATE ->
// HODAI_OWN_STATE, the kind): 1 R. The Count. The action starts state N as his own set-state 0x8BF14EF0(N, send 0)
// does (with send 0 it only stores the state +17604, its step +17608 = 0 and the run flag +17617 = 1: .1 6340), and
// writes that state's inputs as his deciders do (0x8BF149B8 form 1, 0x8BF14C58 form 2); then, each think while it
// runs, the engine calls his whole own think (HODAI_THINK_IMP) with his decider's gate +17616 blanked for the call
// (so a finished state never chains into one he picks) instead of the AI's moves, dracula_frame, the probes (state 0
// owns +620..+629) and the start-hidden show; the AI waits in the action (the compiler's loop on own_running). It
// stops when the run flag drops or the state leaves N (his death's 11, an online message), for state 5 once his head
// flight is over too, or after kOwnMaxFrames (kOwnJumpFrames for his hops, leap and charge); then his speed is
// (0, vy) ((0, 0) when stopped), the AI's side his own (+17704), the look as his faders left it (a later `show` shows
// what they hid), his touch box +17480 the AI's, and for a jumping state the game's gravity as it was before.
// Kinds 2 (Chimyriad) and 3 (R. Queen Medusa): below kind 1's block. Each kind gives own_allowed / own_start /
// own_end and the think loop's own_stopped / own_limit / own_gate_begin / own_gate_end / own_replace_start.
#ifndef HODAI_OWN_STATE
#define HODAI_OWN_STATE 0
#endif
#ifdef HODAI_ROOM_X   // (kind 4's vanish spots follow RoomXScope's words, below)
bool roomx_ok(uint8_t* base);
inline bool own_roomx_on(uint8_t* base) { return roomx_ok(base); }
#else
inline bool own_roomx_on(uint8_t*) { return false; }
#endif
#if HODAI_OWN_STATE == 1
constexpr uint32_t kOwnState = 17604, kOwnStep = 17608, kOwnRun = 17617, kOwnGate = 17616, kOwnPick = 17600,
                   kOwnForm = 17624, kOwnCol = 17636, kOwnFace = 17640, kOwnShots = 17648, kOwnHeadY = 17688,
                   kOwnFlight = 17700, kOwnSide = 17704, kOwnL = 17740, kOwnR = 17744, kOwnCols = 17748,
                   kOwnBox = 17480;
// his faders (part 0, 1, 2): +0 mode (0: leave as it is), +12 shown (his think copies it to the part's +41 each frame),
// +13 hittable (his box part +17456 counts only while set)
constexpr uint32_t kOwnFader[3] = {17784, 17768, 17752};
constexpr float kOwnHeadUp = -44.0f;      // (part 2's offset in forms 1 / 2 after his rise: the word 0x8BF01D38)
constexpr int kOwnAutoFrames = 600;       // his room measure at the start: given up after 10 s (it waits for +600;
                                          // its probes go one 16 px cell a frame: a 2816 px room took 200+ frames,
                                          // B-em-ai-own-state-measure-cut)
constexpr int kOwnMaxFrames = 1800;       // a state still running after 30 s is stopped
// his hops (6), leap (7) and charge (9) jump: they take off with an upward vy, wait for the game's gravity to turn it
// (vy >= 0), then for the floor answer +600, and snap his y to his measured floor +17736 (OWN_STATE.md §5, read
// R-own-1). "Only my AI" turns his gravity +553 off, so the engine turns it on for their call (own_grav) and stops them
// sooner when they never land (a pit, collision lost)
constexpr uint32_t kOwnFloorY = 17736, kOwnHop = 17676, kOwnStand = 600;
constexpr int kOwnJumpFrames = 600;       // a jumping state still running after 10 s is stopped
constexpr double kOwnFloorTol = 8.0;      // px: he stands on his measured floor (a guess: half a cell)
inline bool own_jumps(int n) { return n == 6 || n == 7 || n == 9; }
// whether state n may start now (the read's safety table, §3): his room measure (state 0) gives the columns +17748
// that 2 / 3 / 5 / 9 need; 1 ends in form 1 and 0 / 4 belong to his first form; 5 needs form 1 and the six parts of
// his second list (his head flight's); 6 / 7 / 8 / 9 / 10 are his true form's (form 2). The jumping ones (6 / 7 / 9)
// also need the game's collision (no gravity and no floor answer without it: not after "walls off", not with all
// collision off +689) and him standing on the floor his room measure found (the landing snaps him onto that floor)
bool own_allowed(uint8_t* base, uint32_t obj, const Enemy& e, int n) {
  const uint32_t f = REX_LOAD_U32(obj + kOwnForm);
  const bool measured = int32_t(REX_LOAD_U32(obj + kOwnCols)) > 0;
  if (own_jumps(n)) {
    if (f != 2 || !measured || !has_collision() || e.walls == 0 || REX_LOAD_U8(obj + 689)) return false;
    const double y = ld_f32(base, obj + 168), floor_y = double(int32_t(REX_LOAD_U32(obj + kOwnFloorY)));
    return REX_LOAD_U32(obj + kOwnStand) != 0 && std::isfinite(y) && std::fabs(y - floor_y) <= kOwnFloorTol;
  }
  switch (n) {
    case 0: case 1: case 4: return f <= 1;
    case 2: case 3: return f <= 1 && measured;
    case 5: return f == 1 && measured && list2_count(base, obj) >= 6;
    case 8: case 10: return f == 2;
    default: return false;
  }
}
// The start (the caller checked he is not dying, nothing runs and the mode). arg: the AI's COLUMN (< 0: none); r01 a
// random number in [0, 1) for his own column pick. False: not started (not allowed now)
bool own_start(Lib& lib, uint8_t* base, uint32_t obj, Enemy& e, int n, double arg, double r01, bool automatic) {
  if (!automatic && !own_allowed(base, obj, e, n)) return false;
  const int cols = int32_t(REX_LOAD_U32(obj + kOwnCols)), left = int32_t(REX_LOAD_U32(obj + kOwnL)),
            right = int32_t(REX_LOAD_U32(obj + kOwnR));
  const double px = ld_f32(base, obj + 156), x = ld_f32(base, obj + 164);
  const bool given = std::isfinite(arg) && arg >= 0;
  auto clamp_col = [&](double c) { return c < 0 ? 0 : c > cols - 1 ? cols - 1 : int(c); };
  switch (n) {
    case 2: {   // his teleport (0x8BF149B8): column c = RandInt(-2, N + 2) clamped to 0..N-1, facing right near the left
                // end (c < 4), left near the right end (c >= N - 4), else toward the player from that column's x
      const int c = clamp_col(given ? std::floor(arg) : std::floor(-2 + (cols + 4) * r01));
      int turn = 1;
      if (c >= 4) {
        if (c >= cols - 4) {
          turn = 0;
        } else {
          int cx = left + 16 * c;
          if (cx < left + 16) cx = left + 16;
          if (cx > right - 16) cx = right - 16;
          turn = double(cx) > px ? 0 : 1;
        }
      }
      REX_STORE_U32(obj + kOwnCol, uint32_t(c));
      REX_STORE_U8(obj + kOwnFace, uint8_t(turn));
      break;
    }
    case 3: {   // his dash (0x8BF149B8): column 0 while his side float +17704 > 0, else N - 1; the AI's column goes to
                // the nearer end
      int c = ld_f32(base, obj + kOwnSide) > 0.0 ? 0 : cols - 1;
      if (given) c = 2 * clamp_col(std::floor(arg)) < cols - 1 ? 0 : cols - 1;
      REX_STORE_U32(obj + kOwnCol, uint32_t(c));
      break;
    }
    case 4: {   // his hellfire (0x8BF149B8): its count +17648 = 17 when his vt+64 (Hard) answers, else 1; that method
                // called as he calls it (r3 only), else the Hard byte +560 the engine's hard_mode reads
      bool hard = REX_LOAD_U8(obj + 560) != 0;
      const uint32_t vt = REX_LOAD_U32(obj);
      if (lib.room() && in_image(vt, 68) && readable(base, vt + 64, 4)) {
        const uint32_t fn = REX_LOAD_U32(vt + 64);
        if ((fn & 3) == 0 && in_code(fn, 4) && readable(base, fn, 4)) {
          lib.call(fn, 0);
          hard = (lib.ctx.r3.u32 & 0xFF) != 0;
        }
      }
      REX_STORE_U32(obj + kOwnShots, hard ? 17u : 1u);
      break;
    }
    case 6:   // his hops (0x8BF14C58): the pattern +17676 = RandInt % 5 (0..4, his byte table 0x8BF01D2C of hop pairs),
              // or the AI's COLUMN argument as the pattern
      REX_STORE_U8(obj + kOwnHop, uint8_t(given ? (arg > 4 ? 4 : int(arg)) : int(std::floor(5 * r01)) % 5));
      [[fallthrough]];
    case 7: case 8: case 9: case 10:   // his true form's (0x8BF14C58): facing the player (+17640 1: right)
      REX_STORE_U8(obj + kOwnFace, uint8_t(px - x > 0 ? 1 : 0));
      break;
    default: break;
  }
  REX_STORE_U32(obj + kOwnState, uint32_t(n));   // (0x8BF14EF0(n, 0))
  REX_STORE_U32(obj + kOwnStep, 0);
  REX_STORE_U8(obj + kOwnRun, 1);
  REX_STORE_U32(obj + kOwnPick, 0);              // (his decider's own step back to idle)
  e.own_look = 0;
  for (int i = 0; i < 3; i++) {   // his faders follow the parts as they are now (else his think would show his Init's)
    const uint32_t p = part_addr(base, obj, i), fd = obj + kOwnFader[i];
    if (!p) continue;
    const uint8_t shown = REX_LOAD_U8(p + 41) ? 1 : 0;
    e.own_look |= uint32_t(shown) << i;
    REX_STORE_U32(fd, 0);
    REX_STORE_U8(fd + 12, shown);
    REX_STORE_U8(fd + 13, e.harmless_box < 0 ? 1 : 0);
  }
  // (his head in its fight pose: his think copies +17688 to part 2 each frame, and the replace start wrote the part,
  // not the field; in form 0 it stays 0: his rise moves it up from there)
  const float hy = ld_f32(base, obj + kOwnHeadY);
  if (REX_LOAD_U32(obj + kOwnForm) >= 1 && hy == 0.0f) st_f32(base, obj + kOwnHeadY, kOwnHeadUp);
  e.own_box = REX_LOAD_U8(obj + kOwnBox);
  REX_STORE_U8(obj + kOwnBox, 0);
  // a jumping state: the game's gravity on before his think's first call (his takeoff happens in it, and the exe's
  // step after the think pulls him down), as it was given back in own_end
  e.own_grav = -1;
  if (own_jumps(n)) {
    e.own_grav = REX_LOAD_U8(obj + 553);
    lib.gravity(1);
  }
  e.own_n = n;
  e.own_auto = automatic;
  e.own_frames = 0;
  if (!automatic) {   // (his own state shows him as it does: the AI's intro)
    e.look_owned = true;
    e.hidden_start = false;
  }
  return true;
}
// After his room measure (state 0): its left / right +17740 / +17744 are the nearest walls its probes found, so in a
// level with no wall between two rooms they lie in the next room and his teleport, dash, head flight and charge run
// into it (B-em-oa-dracula-leaves-room). They are cut to his room's cells along his row (as room_left / room_right
// read them) and N +17748 = (R - L + 15) / 16 + 1 made again; a walled room (the game's) stays as it measured
void own_room_cut(uint8_t* base, uint32_t obj) {
  if (int32_t(REX_LOAD_U32(obj + kOwnCols)) <= 0 || !readable(base, obj + 164, 8)) return;
  const float x = ld_f32(base, obj + 164), y = ld_f32(base, obj + 168);
  float l = 0, r = 0;
  if (!roomx_row(base, x, y - 8.0f, &l, &r) && !roomx_row(base, x, y - 32.0f, &l, &r) && !roomx_row(base, x, y, &l, &r))
    return;
  const int left = int32_t(REX_LOAD_U32(obj + kOwnL)), right = int32_t(REX_LOAD_U32(obj + kOwnR));
  const int nl = std::max(left, int(l)), nr = std::min(right, int(r));
  if ((nl == left && nr == right) || nr - nl < 64) return;   // (unchanged, or under 4 columns left: his own kept)
  REX_STORE_U32(obj + kOwnL, uint32_t(nl));
  REX_STORE_U32(obj + kOwnR, uint32_t(nr));
  REX_STORE_U32(obj + kOwnCols, uint32_t((nr - nl + 15) / 16 + 1));
}
// After it stopped (or was stopped): see above. Forced (its time ran out): the run flag and his head flight cleared,
// and his form's body shown (a glide may have left it hidden). The engine's own room measure gives the parts back as
// they were (it shows his head at its end)
void own_end(Lib& lib, uint8_t* base, uint32_t obj, Enemy& e, bool forced) {
  if (forced) {
    REX_STORE_U8(obj + kOwnRun, 0);
    REX_STORE_U8(obj + kOwnFlight, 0);
  }
  if (e.own_auto) {
    for (int i = 0; i < 3; i++)
      if (part_addr(base, obj, i)) lib.visible(i, (e.own_look >> i & 1) != 0);
  } else {
    if (forced) {
      const uint32_t m = look_parts(base, obj);   // (its look: effect parts, B-em-ai-show-hidden-parts, not)
      for (int i = 0; i < 3; i++)
        if ((m >> i & 1) && part_addr(base, obj, i)) lib.visible(i, true);
    }
    // (forced, or a jump ended early by his death's 11 or an online message: no speed at all; with the gravity given
    // back off below, an airborne vy would carry him on. A jump that landed has vy 0 already)
    lib.velocity(0.0, forced || own_jumps(e.own_n) ? 0.0 : ld_f32(base, obj + 176));
    e.move = -1;
    const double s = ld_f32(base, obj + kOwnSide);
    if (s > 0) e.side = 1;
    else if (s < 0) e.side = -1;
    uint32_t hidden = 0;   // (the body parts his faders left hidden: a later `show` shows them; effect parts not)
    const uint32_t m = look_parts(base, obj);
    for (int i = 0; i < 3; i++)
      if (m >> i & 1)
        if (uint32_t p = part_addr(base, obj, i))
          if (!REX_LOAD_U8(p + 41)) hidden |= 1u << i;
    e.hid = hidden != 0;
    e.hid_mask = hidden;
  }
  REX_STORE_U8(obj + kOwnBox, e.harmless_box >= 0 ? 1 : uint8_t(e.own_box));
  // the game's gravity as it was before a jumping state (his charge turns it off and on itself and ends with it on)
  if (e.own_grav >= 0) lib.gravity(uint8_t(e.own_grav));
  if (e.own_n == 0) own_room_cut(base, obj);
  e.own_grav = -1;
  e.own_n = -1;
  e.own_auto = false;
  e.own_frames = 0;
}
// the think loop's per-kind parts: it stopped when the run flag drops or the state leaves N (state 5's head flight
// goes on in his think after the state: until it lands or part 2 is hidden)
bool own_stopped(uint8_t* base, uint32_t obj, const Enemy& e) {
  if (REX_LOAD_U8(obj + kOwnRun) && int32_t(REX_LOAD_U32(obj + kOwnState)) == e.own_n) return false;
  return !(e.own_n == 5 && REX_LOAD_U8(obj + kOwnFlight) && REX_LOAD_U8(obj + kOwnFader[2] + 12));
}
inline int own_limit(const Enemy& e) {
  return e.own_auto ? kOwnAutoFrames : own_jumps(e.own_n) ? kOwnJumpFrames : kOwnMaxFrames;
}
inline int own_gate_begin(uint8_t* base, uint32_t obj) {   // (his decider picks nothing during the call)
  const uint8_t g = REX_LOAD_U8(obj + kOwnGate);
  REX_STORE_U8(obj + kOwnGate, 0);
  return g;
}
inline void own_gate_end(uint8_t* base, uint32_t obj, int g) { REX_STORE_U8(obj + kOwnGate, uint8_t(g)); }
// at the replace start: his room measure (state 0, which his activation queued and his skipped think never ran), run
// by the engine with the AI waiting, so his room columns are there for his teleport, dash, transform and charge.
// Given up after kOwnAutoFrames (it waits for his floor answer +600)
void own_replace_start(Lib& lib, uint8_t* base, uint32_t obj, Enemy& e) {
  if (REX_LOAD_U32(obj + kOwnForm) <= 1 && int32_t(REX_LOAD_U32(obj + kOwnCols)) <= 0)
    own_start(lib, base, obj, e, 0, -1.0, 0.0, true);
}

#elif HODAI_OWN_STATE == 2
// ---- Chimyriad (DLL_FuRyukibi; the read: docs/research/ai_copies/DLL_FuRyukibi_OWN_STATE.md). +17600 is the state
// itself, +17604 its step, +17616 the "entered" flag (0: the state's entry block runs on the next call; never blanked,
// or no state would end). +17617 is not a run flag but the freeze his death's end sets (it must be 0), +17619 a death
// request. No set-state function: a start is +17600 = N, +17616 = 0. His states 2 / 4 / 5 / 6 / 7 end by writing
// +17600 = 3 (his choose) themselves, which first runs on the next call: so it stopped when +17600 != N, and since
// "only my AI" never calls his think otherwise, no park state is needed. None needs the game's gravity (they write y
// or vx themselves): it is off for the call. The engine runs his room measure (0) at the replace start and stops it
// at step 2, before his partner search (which waits forever without partners)
constexpr uint32_t kOwnState = 17600, kOwnStep = 17604, kOwnEntered = 17616, kOwnFreeze = 17617, kOwnDeath = 17619,
                   kOwnHover = 17636, kOwnSpot = 17640, kOwnWallL = 17656, kOwnWallR = 17660, kOwnFirst = 17664,
                   kOwnShots = 17668, kOwnGlideL = 17744, kOwnGlideR = 17748, kOwnSide = 17612;
// his measure grows its probes 8 px a frame until all four answered: a wide room needs a while (2400 px from his
// spot: 300 frames); his own code has no limit
constexpr int kOwnAutoFrames = 480;
constexpr double kOwnHoverTol = 8.0;      // px: at his hover height (glide / flip / charge / stream snap y to it)
inline int own_cap(int n) { return n == 2 ? 120 : n == 5 ? 240 : 900; }
// 4 glide, 6 charge, 7 stream fly across his measured room at 100 px/s (150 on Hard) before their dip / shots / run
// (GTC 4 2026-12-09: a 13-shot stream in a 2655-px room ran past 900 frames, and the forced stop left him 24 px under
// his hover height, so own_allowed refused every later 4-7): the room's width at 100 px/s, 1.5 times over, plus 10 s
// for the stream's 13 shots (4.55 s), the charge's crossing and waits, the dips; at least own_cap, at most 90 s
int own_cap_for(uint8_t* base, uint32_t obj, int n) {
  const int c = own_cap(n);
  if (n != 4 && n != 6 && n != 7) return c;
  const double w = ld_f32(base, obj + kOwnGlideR) - ld_f32(base, obj + kOwnGlideL);
  if (!std::isfinite(w) || w <= 0) return c;
  const double f = 60.0 * (1.5 * (w < 20000 ? w : 20000) / 100.0 + 10.0);
  return f <= c ? c : f >= 5400 ? 5400 : int(f);
}
inline bool own_measured(uint8_t* base, uint32_t obj) {
  const double l = ld_f32(base, obj + kOwnGlideL), r = ld_f32(base, obj + kOwnGlideR), h = ld_f32(base, obj + kOwnHover);
  return std::isfinite(l) && std::isfinite(r) && std::isfinite(h) && r > l && h != 0.0;
}
// 2 rise: measured, in the measured room (his measure wrote +543); 4 glide, 5 flip, 6 charge, 7 stream: also at his
// hover height (their dips snap y to it); 5 writes into his second list's first part unchecked
bool own_allowed(uint8_t* base, uint32_t obj, const Enemy& e, int n) {
  if (n != 2 && n != 4 && n != 5 && n != 6 && n != 7) return false;
  if (REX_LOAD_U8(obj + kOwnFreeze) || REX_LOAD_U8(obj + kOwnDeath)) return false;
  if (!own_measured(base, obj) || REX_LOAD_U8(obj + 545) != REX_LOAD_U8(obj + 543)) return false;
  if (n == 2) return true;
  if (n == 5 && list2_count(base, obj) < 1) return false;
  const double y = ld_f32(base, obj + 168);
  return std::isfinite(y) && std::fabs(y - ld_f32(base, obj + kOwnHover)) <= kOwnHoverTol;
}
bool own_start(Lib& lib, uint8_t* base, uint32_t obj, Enemy& e, int n, double arg, double r01, bool automatic) {
  if (!automatic && !own_allowed(base, obj, e, n)) return false;
  const bool given = std::isfinite(arg) && arg >= 0;
  const double x = ld_f32(base, obj + 164);
  if (n == 4) {   // his glide's spot 0..15 (his choose: RandInt(0, 150000) / 10000, one up when >= the spot he is at)
    int s;
    if (given) {
      s = arg > 15 ? 15 : int(arg);
    } else {
      s = int(std::floor(15 * r01));
      if (s > 14) s = 14;
      if (s >= int32_t(REX_LOAD_U32(obj + kOwnSpot))) s++;
    }
    REX_STORE_U32(obj + kOwnSpot, uint32_t(s));
  } else if (n == 6 || n == 7) {   // the wall spot he flies to first: 1 the left one (his rule: the nearer)
    const bool left = given ? arg != 0
                            : std::fabs(ld_f32(base, obj + kOwnWallL) - x) < std::fabs(ld_f32(base, obj + kOwnWallR) - x);
    REX_STORE_U8(obj + kOwnFirst, left ? 1 : 0);
    if (n == 7) REX_STORE_U32(obj + kOwnShots, 0);
  }
  REX_STORE_U32(obj + kOwnState, uint32_t(n));
  REX_STORE_U8(obj + kOwnEntered, 0);
  lib.velocity(0.0, 0.0);   // (his rise never writes a speed)
  e.own_grav = REX_LOAD_U8(obj + 553);   // (the game's gravity off for the call: it would sink him)
  lib.gravity(0);
  e.own_n = n;
  e.own_auto = automatic;
  e.own_frames = 0;
  e.own_cap = own_cap_for(base, obj, n);
  e.own_seen = false;
  if (!automatic) {
    e.look_owned = true;
    e.hidden_start = false;
  }
  return true;
}
void own_end(Lib& lib, uint8_t* base, uint32_t obj, Enemy& e, bool forced) {
  const uint32_t p0 = part_addr(base, obj, 0);
  // (a forced stop of 2 / 4-7: as their own end, +17600 = 3, his choose, which runs only on a later own state's call;
  // and y back at his hover height, which their dips / sinks / shots had left (56 / 48 / 24 px under it): else every
  // later 4-7 is refused (own_allowed: |y - hover| > 8) and he stays in his script copies for good)
  if (forced && e.own_n != 0 && !e.own_auto) {
    REX_STORE_U32(obj + kOwnState, 3u);
    const double h = ld_f32(base, obj + kOwnHover), x = ld_f32(base, obj + 164);
    if (own_measured(base, obj) && std::isfinite(h) && std::isfinite(x)) lib.position(float(x), float(h));
  }
  if (forced) {
    if (e.own_n == 0)   // (his measure's four probes off)
      for (int i = 0; i < 4; i++) REX_STORE_U8(obj + 616 + i, 0);
    if (e.own_n == 5) {   // (his flip's end: body shown, the second-list part hidden)
      if (p0) {
        REX_STORE_U32(p0 + 12, 0xFFFFFFFFu);
        st_f32(base, p0 + 60, 0.0f);
      }
      if (p0) lib.visible(0, true);
      if (list2_count(base, obj) >= 1) {
        const uint32_t q = REX_LOAD_U32(obj + 712);
        REX_STORE_U8(q + 41, 0);
        REX_STORE_U8(q + 31, 0);
      }
    }
    if (e.own_n == 7) REX_STORE_U32(obj + kOwnShots, 0);
  }
  if (!e.own_auto) {
    lib.velocity(0.0, 0.0);   // (he has no gravity: a flight's speed would carry him on)
    e.move = -1;
    const double s = ld_f32(base, obj + kOwnSide);   // (his turn writes +-1.0)
    if (s > 0) e.side = 1;
    else if (s < 0) e.side = -1;
    if (p0 && !forced) {   // (his choose's look without its drops: animation 5)
      REX_STORE_U32(p0 + 0, 5);
      st_f32(base, p0 + 84, 0.0f);
      REX_STORE_U8(p0 + 43, 1);
      REX_STORE_U8(p0 + 40, 0);
      REX_STORE_U8(p0 + 28, 1);
    }
    e.hid = p0 && !REX_LOAD_U8(p0 + 41);
    e.hid_mask = e.hid ? 1u : 0u;
  }
  // (his gravity back only where the game's gravity acts on him: a box the AI gave him ("walls on"); else 0. He has no
  // collision of his own and never needs it, and +553 can read 1 from before his first own state: GTC 4 saw it 1 after
  // every stop. Without a box it is inert, but it read as "gravity on" and stayed for a later box)
  if (e.own_grav >= 0) lib.gravity(e.box && e.own_grav ? 1 : 0);
  e.own_grav = -1;
  e.own_n = -1;
  e.own_auto = false;
  e.own_frames = 0;
  e.own_cap = 0;
}
bool own_stopped(uint8_t* base, uint32_t obj, const Enemy& e) {
  const int32_t s = int32_t(REX_LOAD_U32(obj + kOwnState));
  if (e.own_n == 0) return s != 0 || int32_t(REX_LOAD_U32(obj + kOwnStep)) >= 2;   // (before his partner search)
  return s != e.own_n || REX_LOAD_U8(obj + kOwnFreeze);
}
inline int own_limit(const Enemy& e) { return e.own_auto ? kOwnAutoFrames : e.own_cap > 0 ? e.own_cap : own_cap(e.own_n); }
inline int own_gate_begin(uint8_t*, uint32_t) { return 0; }   // (no decider gate: 3 / 9 run only on later calls)
inline void own_gate_end(uint8_t*, uint32_t, int) {}
void own_replace_start(Lib& lib, uint8_t* base, uint32_t obj, Enemy& e) {   // (his room measure, pending since Init)
  if (!own_measured(base, obj) && int32_t(REX_LOAD_U32(obj + kOwnState)) == 0 && !REX_LOAD_U8(obj + kOwnFreeze) &&
      !REX_LOAD_U8(obj + 689))
    own_start(lib, base, obj, e, 0, -1.0, 0.0, true);
}

#elif HODAI_OWN_STATE == 3
// ---- R. Queen Medusa (DLL_FCmedusa; the read: docs/research/ai_copies/DLL_FCmedusa_OWN_STATE.md). +17600 is the
// state, +17620 "entered" (0: the entry runs on the next call), +17604 the previous state (never read). No run flag,
// no set-state function (a start is the three stores), no decider gate (her decision runs only from states 0 / 1).
// One think runs one state, so it stopped when +17600 != N after a call (state 1, her whole loop 1 -> 4 -> 2 -> 1:
// once it is back at 1 after 2). At every stop the engine parks her at 5, where her think only bobs (her death still
// switches from there: it is tested before the states); the replace start parks her too. None needs gravity
constexpr uint32_t kOwnState = 17600, kOwnPrev = 17604, kOwnSub = 17608, kOwnTimer = 17612, kOwnEntered = 17620,
                   kOwnDead = 17621, kOwnDied = 17623, kOwnHome = 17624, kOwnStartX = 17628, kOwnStartY = 17632,
                   kOwnPhase = 17636, kOwnDirX = 17640, kOwnDirY = 17644, kOwnFly = 17648, kOwnEaseX0 = 17704,
                   kOwnEaseY0 = 17708, kOwnEaseX1 = 17712, kOwnEaseY1 = 17716, kOwnPhase0 = 17720, kOwnPhase1 = 17724,
                   kOwnEase = 17728, kOwnNextHome = 17729;
constexpr uint32_t kOwnPark = 5;
inline int own_cap(int n) { return n == 1 ? 360 : n == 2 ? 240 : 120; }
inline bool own_guest(uint32_t obj, uint8_t* base) { return REX_LOAD_U8(obj + 17418) && !REX_LOAD_U8(obj + 17416); }
bool own_allowed(uint8_t* base, uint32_t obj, const Enemy& e, int n) {
  if (n != 1 && n != 2 && n != 4) return false;
  if (REX_LOAD_U8(obj + kOwnDead) || REX_LOAD_U8(obj + kOwnDied)) return false;
  return !(n == 1 && own_guest(obj, base));   // (a guest's state 1 waits for the host's command forever)
}
bool own_start(Lib& lib, uint8_t* base, uint32_t obj, Enemy& e, int n, double arg, double r01, bool automatic) {
  if (!automatic && !own_allowed(base, obj, e, n)) return false;
  const bool given = std::isfinite(arg) && arg >= 0;
  const double x = ld_f32(base, obj + 164), y = ld_f32(base, obj + 168);
  const uint8_t room = REX_LOAD_U8(obj + 545);
  const uint8_t home = e.home_room ? uint8_t(e.home_room) : room;
  REX_STORE_U8(obj + 543, home);   // (her state 0's entry, which never ran: the home room, the start point)
  st_f32(base, obj + kOwnStartX, float(e.home_x));
  st_f32(base, obj + kOwnStartY, float(e.home_y));
  // her decision's home flag: the player in her home room and she in it too
  const bool home_flag = REX_LOAD_U8(obj + 544) == home && room == home;
  if (n == 4) {   // her pause, ending where she is (it moves her to +17712 / +17716), the bob not jumping
    st_f32(base, obj + kOwnEaseX0, float(x));
    st_f32(base, obj + kOwnEaseY0, float(y));
    st_f32(base, obj + kOwnEaseX1, float(x));
    st_f32(base, obj + kOwnEaseY1, float(y));
    const float ph = ld_f32(base, obj + kOwnPhase);
    st_f32(base, obj + kOwnPhase0, ph);
    st_f32(base, obj + kOwnPhase1, ph);
    REX_STORE_U8(obj + kOwnEase, 0);
    REX_STORE_U8(obj + kOwnNextHome, given ? (arg != 0 ? 1 : 0) : (home_flag ? 1 : 0));
  } else if (n == 2) {   // her wind-up, snakes and flight: a direction in whole degrees, the flight time, the home flag
    double a;
    if (given) {
      a = std::floor(arg);
    } else {
      const double px = ld_f32(base, obj + 156), py = ld_f32(base, obj + 160);
      double dx, dy;
      if (home_flag) {   // (her home flight: sideways toward the player, back toward her start height)
        dx = px - x >= 0 ? 1.0 : -1.0;
        dy = (e.home_y - y) / 64.0;
        dy = dy < -1 ? -1 : dy > 1 ? 1 : dy;
      } else {
        dx = px - x;
        dy = py - y;
      }
      a = (dx * dx + dy * dy < 1e-5 || !std::isfinite(dx) || !std::isfinite(dy))
              ? 0.0 : std::floor(std::atan2(dy, dx) * 180.0 / 3.14159265358979323846);
    }
    const double rad = a * 3.14159265358979323846 / 180.0;
    st_f32(base, obj + kOwnDirX, float(std::cos(rad)));
    st_f32(base, obj + kOwnDirY, float(std::sin(rad)));
    const bool hard = REX_LOAD_U8(obj + 560) != 0;   // (RandInt(100, 150) x 0.01 s, on Hard RandInt(30, 100))
    const double t = hard ? 0.30 + std::floor(71 * r01) * 0.01 : 1.00 + std::floor(51 * r01) * 0.01;
    st_f32(base, obj + kOwnFly, float(t));
    // the flight's home flag: with the AI's angle, the one her pause keeps for the next flight (+17729: `own state 4,
    // H` writes it, her constructor 1); else her decision's rule, kept for the next flight too
    if (!given) REX_STORE_U8(obj + kOwnNextHome, home_flag ? 1 : 0);
    REX_STORE_U8(obj + kOwnHome, REX_LOAD_U8(obj + kOwnNextHome) ? 1 : 0);
  }
  REX_STORE_U32(obj + kOwnPrev, REX_LOAD_U32(obj + kOwnState));
  REX_STORE_U32(obj + kOwnState, uint32_t(n));
  REX_STORE_U8(obj + kOwnEntered, 0);
  REX_STORE_U32(obj + kOwnSub, 0);
  st_f32(base, obj + kOwnTimer, 0.0f);
  lib.velocity(0.0, 0.0);
  e.own_grav = -1;
  if (REX_LOAD_U8(obj + 553)) {   // (the AI's gravity off for the call: her pause would sink, her flight bend)
    e.own_grav = 1;
    lib.gravity(0);
  }
  e.own_n = n;
  e.own_auto = automatic;
  e.own_frames = 0;
  e.own_seen = false;
  if (!automatic) {
    e.look_owned = true;
    e.hidden_start = false;
  }
  return true;
}
void own_end(Lib& lib, uint8_t* base, uint32_t obj, Enemy& e, bool forced) {
  (void)forced;
  if (REX_LOAD_U32(obj + kOwnState) != 3 && !REX_LOAD_U8(obj + kOwnDead)) {   // (parked: her think only bobs)
    REX_STORE_U32(obj + kOwnPrev, REX_LOAD_U32(obj + kOwnState));
    REX_STORE_U32(obj + kOwnState, kOwnPark);
    REX_STORE_U8(obj + kOwnEntered, 0);
  }
  lib.velocity(0.0, 0.0);   // (her flight leaves its speed; she has no gravity)
  e.move = -1;
  const uint32_t p0 = part_addr(base, obj, 0);   // (her states leave the body shown, the waiting picture hidden)
  e.hid = p0 && !REX_LOAD_U8(p0 + 41);
  e.hid_mask = e.hid ? 1u : 0u;
  if (e.own_grav >= 0) lib.gravity(uint8_t(e.own_grav));
  e.own_grav = -1;
  e.own_n = -1;
  e.own_auto = false;
  e.own_frames = 0;
  e.own_seen = false;
}
bool own_stopped(uint8_t* base, uint32_t obj, Enemy& e) {
  const uint32_t s = REX_LOAD_U32(obj + kOwnState);
  if (s == 3 || REX_LOAD_U8(obj + kOwnDead)) return true;
  if (e.own_n == 1) {   // (her loop: over once it is back at 1 after her flight)
    if (s == 2) e.own_seen = true;
    return s == 1 && e.own_seen;
  }
  return int32_t(s) != e.own_n;
}
inline int own_limit(const Enemy& e) { return own_cap(e.own_n); }
inline int own_gate_begin(uint8_t*, uint32_t) { return 0; }
inline void own_gate_end(uint8_t*, uint32_t, int) {}
void own_replace_start(Lib& lib, uint8_t* base, uint32_t obj, Enemy& e) {
  (void)lib;
  (void)e;
  // parked, so her think, which the engine calls while she dies, runs no wake test or decision before her death's
  // switch (her state 0 would also move her to her pause's stale end point)
  if (REX_LOAD_U32(obj + kOwnState) == 0 && !REX_LOAD_U8(obj + kOwnDead)) REX_STORE_U32(obj + kOwnState, kOwnPark);
}
#elif HODAI_OWN_STATE == 4
// ---- Ryukotsuki (DLL_Ryukotsu; the read: docs/research/ai_copies/DLL_Ryukotsu_OWN_STATE.md). +17600 is the state
// (2 form 1, 6 form 2, 10 form 3: each a loop of moves), +17604 the step (sub 0 picks a move, 1..4 run it, then a
// pause step), +17612 the current move. No run flag, no decider gate: "only my AI" calls his think only while an own
// state runs, so nothing he would pick next ever runs. N = 10 x state + move for a move (21 walk, 22 hop, 23 vanish,
// 24 breath; 61 walk, 62 high breath, 63 low breath), the state itself for a burst (3 -> form 2, 7 -> form 3).
// A move starts with the stores his sub 0 makes after its pick (form 1 0x8BF13638.., form 2 0x8BF13DE4..; copied, not
// run: his sub 0 would pick at random or wait for an online host): facing the player (+17640 +1.0 / -1.0), his probe
// requests +618 / +619 and offsets +584..+596, his turn 0x8BF12550 (enemyclone.TURN), +17604 = +17608 = +17612 = the
// move, the repeat count +17616, the animation (s199 on part 0, start 0.0) and speed; the vanish also +484 = 0 (vt+156:
// not hurtable) and the flicker +17700 = 1, and the spot n +17632 that his sub 0 draws only when it picks itself.
// It stops when +17604 leaves the move's step (his pause next) or +17600 changes (his death's 11); a burst when
// +17600 leaves {N, N + 1} (the normal end: the next form's 6 / 10, nothing of it run). His HP gates +17688 / +17692
// (80 % / 60 % of his HP) are -3e38 from the replace start: his damage hook 0x8BF12FE0 holds his HP at the gate and
// clears his dying flag +64 while his state is <= 3 (<= 7 for the second), and with his think not running his state
// stays 0 (B-em-ai-ryukotsu-hp-gate); his think's header would also start a burst by HP during an own state. Only
// those three places and his Init read them.
constexpr uint32_t kOwnState = 17600, kOwnSub = 17604, kOwnLast = 17608, kOwnMove = 17612, kOwnRep = 17616,
                   kOwnSpot = 17632, kOwnFace = 17640, kOwnT0 = 17644, kOwnT1 = 17648, kOwnWalk1 = 17664,
                   kOwnHopVy = 17668, kOwnWalk2 = 17672, kOwnGate80 = 17688, kOwnGate60 = 17692, kOwnFlick = 17700,
                   kOwnStartY = 17708, kOwnHurt = 484, kOwnAir = 67;
constexpr float kRyuProbe = -16.0f, kRyuProbeB = 16.0f;   // (his probe offsets: the words 0x8BF01E84 / 0x8BF01E80)
constexpr float kOwnHop = 3.0f;                           // (the hop's run: 3 x his walk speed, the word 0x8BF01D20)
// his vanish spots: x = 3724 + n x 62.2857 (the words 0x8BF01CEC / 0x8BF01DA8), moved with his room by RoomXScope
// (centre - 3976, the stock room 3664-4288); a spot needs this much room to each wall
constexpr float kOwnSpot0 = 3724.0f, kOwnSpotStep = 62.2857132f, kOwnStockMid = 3976.0f, kOwnSpotMargin = 16.0f;
constexpr double kOwnFloorTol = 8.0;   // (the hop and burst 1 snap him to his start height +17708 at the end)
constexpr float kOwnNoGate = -3.0e38f;   // (his HP gates blanked: below any HP)
struct OwnMove { int n; uint32_t state, move; uint32_t anim; uint8_t mode; int cap; };
constexpr OwnMove kOwnMoves[7] = {
    {21, 2, 1, 0, 1, 120}, {22, 2, 2, 1, 1, 300}, {23, 2, 3, 0, 1, 120}, {24, 2, 4, 1, 1, 120},
    {61, 6, 1, 3, 1, 120}, {62, 6, 2, 12, 0, 120}, {63, 6, 3, 13, 0, 120},
};
inline const OwnMove* own_move(int n) {
  for (const OwnMove& m : kOwnMoves)
    if (m.n == n) return &m;
  return nullptr;
}
inline bool own_burst(int n) { return n == 3 || n == 7; }
inline int own_phase(uint8_t* base, uint32_t obj) {   // 1 / 2 / 3 his form by +17600 (1 / 5 / 9 his online waits), 0 dead
  const uint32_t s = REX_LOAD_U32(obj + kOwnState);
  return s <= 2 ? 1 : s <= 6 ? 2 : s <= 10 ? 3 : 0;
}
inline bool own_walls(uint8_t* base, uint32_t obj, const Enemy& e) {   // the game's collision on (as kind 1's jumps)
  return has_collision() && e.walls != 0 && !REX_LOAD_U8(obj + 689);
}
inline bool own_at_start_height(uint8_t* base, uint32_t obj) {
  const double y = ld_f32(base, obj + 168), sy = ld_f32(base, obj + kOwnStartY);
  return std::isfinite(y) && std::isfinite(sy) && std::fabs(y - sy) <= kOwnFloorTol;
}
// the vanish spots inside his room now (bit n), from the row at his position as RoomXScope reads it; 0: no room found
uint32_t own_spots(uint8_t* base, uint32_t obj) {
  const float x = ld_f32(base, obj + 164), y = ld_f32(base, obj + 168);
  float l = 0, r = 0;
  if (!roomx_row(base, x, y - 8.0f, &l, &r) && !roomx_row(base, x, y - 32.0f, &l, &r) && !roomx_row(base, x, y, &l, &r))
    return 0;
  // (the words stay stock where RoomXScope can't move them)
  const float dx = own_roomx_on(base) ? (l + r) * 0.5f - kOwnStockMid : 0.0f;
  uint32_t m = 0;
  for (int n = 0; n < 8; n++) {
    const float sx = kOwnSpot0 + dx + float(n) * kOwnSpotStep;
    if (sx >= l + kOwnSpotMargin && sx <= r - kOwnSpotMargin) m |= 1u << n;
  }
  return m;
}
bool own_allowed(uint8_t* base, uint32_t obj, const Enemy& e, int n) {
  const int ph = own_phase(base, obj);
  if (ph == 0) return false;
  if (const OwnMove* m = own_move(n)) {
    if ((m->state == 2 && ph != 1) || (m->state == 6 && ph != 2)) return false;
    if (n == 22)   // (his hop rises and waits for the game's gravity and floor, then lands at his start height)
      return own_walls(base, obj, e) && !REX_LOAD_U8(obj + kOwnAir) && own_at_start_height(base, obj);
    if (n == 23) return own_spots(base, obj) != 0;
    return true;
  }
  if (n == 3)   // (his pieces are parts 1..4; he ends at his start height with the game's gravity on)
    return ph == 1 && part_count(base, obj) >= 5 && own_walls(base, obj, e) && own_at_start_height(base, obj);
  if (n == 7) return (ph == 1 || ph == 2) && part_count(base, obj) >= 3;   // (2 pieces from part 1; reforms at +17704)
  return false;
}
bool own_start(Lib& lib, uint8_t* base, uint32_t obj, Enemy& e, int n, double arg, double r01, bool automatic) {
  if (!automatic && !own_allowed(base, obj, e, n)) return false;
  const bool given = std::isfinite(arg) && arg >= 0;
  int spot = -1;
  if (n == 23) {   // the spot: the AI's COLUMN (refused when it is outside the room), else a random one inside it
    const uint32_t ok = own_spots(base, obj);
    if (given) {
      spot = arg < 8 ? int(arg) : 8;
      if (spot > 7 || !(ok >> spot & 1)) return false;
    } else {
      int count = 0;
      for (int i = 0; i < 8; i++) count += int(ok >> i & 1);
      int k = int(std::floor(count * r01));
      if (k >= count) k = count - 1;
      for (int i = 0; i < 8; i++)
        if ((ok >> i & 1) && k-- == 0) {
          spot = i;
          break;
        }
      if (spot < 0) return false;
    }
  }
  // what his set-state 0x8BF12360 always does (its N = 3 / 7 extras for the bursts), as the stores
  const OwnMove* m = own_move(n);
  REX_STORE_U32(obj + kOwnState, m ? m->state : uint32_t(n));
  REX_STORE_U32(obj + kOwnSub, 0);
  REX_STORE_U32(obj + kOwnMove, 0);
  REX_STORE_U32(obj + kOwnSpot, 0);   // (the bytes +17632..+17635)
  st_f32(base, obj + kOwnT0, 0.0f);   // (the word 0x8BF01D44, 0.0)
  st_f32(base, obj + kOwnT1, 0.0f);
  REX_STORE_U8(obj + kOwnFlick, 0);
  REX_STORE_U8(obj + kOwnFlick + 1, 0);
  REX_STORE_U8(obj + kOwnFlick + 2, 0);
  if (own_burst(n)) {
    REX_STORE_U32(obj + kOwnLast, 0);
    REX_STORE_U32(obj + kOwnRep, 0);
    REX_STORE_U32(obj + 17636, 0);   // (the bytes +17636..+17639)
  }
  for (int i = 0, c = part_count(base, obj); i < 5 && i < c; i++) lib.visible(i, i == 0);
  REX_STORE_U8(obj + kOwnHurt, 1);
  if (m) {   // his sub 0 after its pick
    const double px = ld_f32(base, obj + 156), x = ld_f32(base, obj + 164);
    const int dir = px - x > 0.0 ? 1 : -1;
    const float face = dir > 0 ? 1.0f : -1.0f;
    st_f32(base, obj + kOwnFace, face);
    REX_STORE_U32(obj + kOwnSub, m->move);
    if (spot >= 0) REX_STORE_U8(obj + kOwnSpot, uint8_t(spot));
    REX_STORE_U8(obj + 618, 1);
    REX_STORE_U8(obj + 619, 1);
    st_f32(base, obj + 584, kRyuProbe);
    st_f32(base, obj + 588, kRyuProbe);
    st_f32(base, obj + 592, kRyuProbeB);
    st_f32(base, obj + 596, kRyuProbe);
    if (!lib.turn(dir)) turn_to(lib, e, dir);
    e.side = dir;
    REX_STORE_U32(obj + kOwnLast, m->move);
    REX_STORE_U32(obj + kOwnMove, m->move);
    const bool counts = m->state == 2 ? m->move == 2 : (m->move == 2 || m->move == 3);   // (his repeat rule's count)
    REX_STORE_U32(obj + kOwnRep, counts ? REX_LOAD_U32(obj + kOwnRep) + 1 : 0);
    lib.anim(0, m->anim, m->mode, 0.0f);
    double vx = 0, vy = 0;
    if (n == 21) vx = ld_f32(base, obj + kOwnWalk1) * face;
    else if (n == 22) vx = kOwnHop * ld_f32(base, obj + kOwnWalk1) * face, vy = ld_f32(base, obj + kOwnHopVy);
    else if (n == 61) vx = ld_f32(base, obj + kOwnWalk2) * face;
    lib.velocity(vx, vy);
    if (n == 23) {
      REX_STORE_U8(obj + kOwnHurt, 0);
      REX_STORE_U8(obj + kOwnFlick, 1);
    }
  } else {
    lib.velocity(0.0, 0.0);
  }
  // the hop needs the game's gravity (it waits for vy >= 0 and the floor); burst 1 turns it off and on itself: both
  // give back what the AI had
  e.own_grav = -1;
  if (n == 22 || n == 3) {
    e.own_grav = REX_LOAD_U8(obj + 553);
    if (n == 22) lib.gravity(1);
  }
  e.own_n = n;
  e.own_auto = automatic;
  e.own_frames = 0;
  if (!automatic) {
    e.look_owned = true;
    e.hidden_start = false;
  }
  return true;
}
// After it stopped (or was stopped: its time ran out): forced, he is hurtable and unflickered with part 0 shown and his
// pieces hidden (what his set-state leaves), and a burst cut short leaves him in the next form (6 / 10), not halfway
void own_end(Lib& lib, uint8_t* base, uint32_t obj, Enemy& e, bool forced) {
  if (forced && own_phase(base, obj) != 0) {
    REX_STORE_U8(obj + kOwnHurt, 1);
    REX_STORE_U8(obj + kOwnFlick, 0);
    for (int i = 0, c = part_count(base, obj); i < 5 && i < c; i++) lib.visible(i, i == 0);
    if (own_burst(e.own_n)) {
      REX_STORE_U32(obj + kOwnState, e.own_n == 3 ? 6u : 10u);
      REX_STORE_U32(obj + kOwnSub, 0);
    }
  }
  // (forced or his hop: no speed at all, a hop cut short would carry on rising with the gravity given back; else (0, vy))
  lib.velocity(0.0, forced || e.own_n == 22 ? 0.0 : ld_f32(base, obj + 176));
  e.move = -1;
  const double s = ld_f32(base, obj + kOwnFace);
  if (s > 0) e.side = 1;
  else if (s < 0) e.side = -1;
  const uint32_t p0 = part_addr(base, obj, 0);
  e.hid = p0 && !REX_LOAD_U8(p0 + 41);
  e.hid_mask = e.hid ? 1u : 0u;
  if (e.own_grav >= 0) lib.gravity(uint8_t(e.own_grav));
  e.own_grav = -1;
  e.own_n = -1;
  e.own_auto = false;
  e.own_frames = 0;
}
bool own_stopped(uint8_t* base, uint32_t obj, const Enemy& e) {
  const uint32_t s = REX_LOAD_U32(obj + kOwnState);
  if (const OwnMove* m = own_move(e.own_n)) return s != m->state || REX_LOAD_U32(obj + kOwnSub) != m->move;
  return s != uint32_t(e.own_n) && s != uint32_t(e.own_n + 1);
}
inline int own_limit(const Enemy& e) {
  const OwnMove* m = own_move(e.own_n);
  return m ? m->cap : 600;
}
inline int own_gate_begin(uint8_t*, uint32_t) { return 0; }
inline void own_gate_end(uint8_t*, uint32_t, int) {}
void own_replace_start(Lib& lib, uint8_t* base, uint32_t obj, Enemy& e) {
  (void)lib;
  (void)e;
  // (B-em-ai-ryukotsu-hp-gate: his clamp is "HP < gate"; -3e38, not -1.0, so an overkill hit below -1 isn't clamped
  // back and his dying flag isn't cleared)
  st_f32(base, obj + kOwnGate80, kOwnNoGate);
  st_f32(base, obj + kOwnGate60, kOwnNoGate);
}
#endif

struct GameHost : hodai::Host, hodgame::Query {
  PPCContext& ctx;
  uint8_t* base;
  uint32_t obj;
  Enemy& e;
  Lib lib;                                              // (the library's functions on this object)
  int8_t wall_c[2] = {-1, -1}, floor_c[2] = {-1, -1};   // (this think's answers: left/right, ahead left/right)
  uint32_t st_c = 1;                                    // (this think's stage pointer for the cell query; 1: not read)
  int8_t stage_c = -1;                                  // (this think's stage_set(): read once)
  GameHost(PPCContext& c, uint8_t* b, uint32_t o, Enemy& en) : ctx(c), base(b), obj(o), e(en), lib(c, b, o) {}

  // room on the guest stack for the exe's queries and the library's functions (Lib::room)
  bool room() { return lib.room(); }
  void set_facing(int dir) { turn_to(lib, e, dir); }
  // the exe's queries usable this think: their code as the tools know it (exe_queries) and room for the calls
  int queries() { return room() ? exe_queries(base) : 0; }
  // a stage loaded (the stage pointer *0x8291D918 non-null): without one the services answer "free" everywhere, so the
  // engine asks nothing then (no wall, no ledge: it never turns at a stage that is not there)
  bool stage_set() {
    if (stage_c < 0) stage_c = int8_t(readable(base, kExeStageVar, 4) && REX_LOAD_U32(kExeStageVar) ? 1 : 0);
    return stage_c != 0;
  }

  // hodgame::Query through the exe's queries (queries(): checked first). The call clobbers the volatile registers;
  // only r1 is put back here (the next call's stack: the exe's code keeps it anyway), the rest of the context by
  // HODAI_THINK's restore at the end of the think, the only place a GameHost asks (it reads nothing else of the context
  // in between). (Copying the whole ~2.6 KB context twice a query cost more than the query)
  bool ask(uint32_t fn, uint64_t a, uint64_t b, uint64_t c, int32_t* out) {
    auto r1 = ctx.r1;
    ctx.r3.u64 = a;
    ctx.r4.u64 = b;
    ctx.r5.u64 = c;
    REX_CALL_INDIRECT_FUNC(fn);
    *out = int32_t(ctx.r3.u32);
    ctx.r1 = r1;
    return true;
  }
  bool wall(int side, int32_t qx, int32_t qy, int32_t* r) override {
    return queries() >= 1 && stage_set() &&
           ask(side > 0 ? kExeWallR : kExeWallL, uint64_t(int64_t(qx)), uint64_t(int64_t(qy)), 0, r);
  }
  bool floor(int32_t qx, int32_t qy, int32_t* r) override {
    return queries() >= 1 && stage_set() && ask(kExeFloor, uint64_t(int64_t(qx)), uint64_t(int64_t(qy)), 0, r);
  }
  int cell(int32_t qx, int32_t qy) override {   // (out of the map 3; -1 when not asked)
    if (queries() < 2) return -1;
    if (st_c == 1) {   // (the stage, its header +0x10 (u16 width +4, height +6) and both layers (+0x14 u16 a cell,
      // +0x18 a byte a cell; each null or readable for the whole map), as sub_823C31D8 reads them; else no cell queries)
      uint32_t st = readable(base, kExeStageVar, 4) ? REX_LOAD_U32(kExeStageVar) : 0;
      st_c = st && readable(base, st, kCellRead) ? st : 0;
      uint32_t hdr = st_c ? REX_LOAD_U32(st_c + 0x10) : 0, n = 0;
      if (hdr && readable(base, hdr, 8))
        n = uint32_t(REX_LOAD_U8(hdr + 4) << 8 | REX_LOAD_U8(hdr + 5)) * uint32_t(REX_LOAD_U8(hdr + 6) << 8 | REX_LOAD_U8(hdr + 7));
      else
        st_c = 0;
      uint32_t l1 = st_c ? REX_LOAD_U32(st_c + 0x14) : 0, l2 = st_c ? REX_LOAD_U32(st_c + 0x18) : 0;
      if (n > kCellsMax || (l1 && (!n || !readable(base, l1, 2 * n))) || (l2 && (!n || !readable(base, l2, n)))) st_c = 0;
    }
    int32_t r;
    if (!st_c || !ask(kExeCell, st_c, uint64_t(int64_t(qx)), uint64_t(int64_t(qy)), &r)) return -1;
    return r & 0xFF;
  }
  // The body the probes and shots come from, as the game's collision points (hodgame::box_points of a box): a base
  // with a box of its own: 688 its rectangle as it last sent it (+668..+680: the data stays after the request; the
  // Panther, the Higuruma, the Kyokotsu from their hitbox, Slogra its constant {-27, -25, 12, 32}), 687 (from its
  // sprite: not readable here) or a rectangle not believable: the build's HODAI_WALK_* (enemyclone.WALK_BOX, from its
  // art), else the old fixed walker probes (a wall point (8, -14), the floor line at the position); any other base the
  // engine's body box HODAI_BOX_* (the one "walls on" gives it)
  hodgame::Points body() {
    if (base_box()) {
      int32_t l = 0, t = 0, r = 0, b = 0;
      if (HODAI_BASE_BOX == 688) {
        l = int32_t(REX_LOAD_U32(obj + 668)); t = int32_t(REX_LOAD_U32(obj + 672));
        r = int32_t(REX_LOAD_U32(obj + 676)); b = int32_t(REX_LOAD_U32(obj + 680));
      }
      if (HODAI_BASE_BOX == 688 && hodgame::box_ok(l, t, r, b)) return hodgame::box_points(l, t, r, b);
#ifdef HODAI_WALK_L
      return hodgame::box_points(HODAI_WALK_L, HODAI_WALK_T, HODAI_WALK_R, HODAI_WALK_B);
#else
      hodgame::Points p;
      p.nw = 1; p.wx[0] = 8; p.wy[0] = -14;
      p.nf = 1; p.fx[0] = 0; p.fy[0] = -1;
      return p;
#endif
    }
    return hodgame::box_points(HODAI_BOX_L, HODAI_BOX_T, HODAI_BOX_R, HODAI_BOX_B);
  }
  // A wall on the facing side: past the body's wall points through the exe's queries (hodgame::wall_ahead, at r25 as
  // the game asks them; none without a stage); without them (or without room for the calls: queries()) the mailbox
  // answer (+608 / +612) to the probe the engine wrote (probes()) or,
  // beside its own AI while the AI does not move it, its own. Once a think a side
  bool wall_ahead() {
    int d = facing(base, obj, e), i = d > 0 ? 1 : 0;
    if (wall_c[i] < 0) {
      bool hit;
      if (queries() >= 1) {
        hodgame::Points p = body();
        hit = hodgame::wall_ahead(*this, x(), y(), d, p, hodgame::push_up(*this, x(), y(), p));
      } else {
        hit = REX_LOAD_U32(obj + (d < 0 ? 608 : 612)) != 0;
      }
      wall_c[i] = int8_t(hit ? 1 : 0);
    }
    return wall_c[i] != 0;
  }
  // Standing (+67: the exe works it out with a floor query even without physics) with no floor ahead: from the body's
  // floor line through the exe's queries (hodgame::ledge_ahead: the deeper probe, a step down of less than 16 px and
  // the slopes as on base-game clones; none without a stage); without them (or without room for the calls) the
  // mailbox's floor probe (+600). Once a think a side
  bool ledge_ahead() {
    int d = facing(base, obj, e), i = d > 0 ? 1 : 0;
    if (floor_c[i] < 0) {
      bool stand = !REX_LOAD_U8(obj + 67), ledge;
      if (queries() >= 1) {
        hodgame::Points p = body();
        double line = 0;
        bool has = hodgame::feet_line(p, &line);
        ledge = hodgame::ledge_ahead(*this, x(), y(), d, p, has, line, stand, !stand && ld_f32(base, obj + 176) < 0);
      } else {
        ledge = stand && !REX_LOAD_U32(obj + 600);
      }
      floor_c[i] = int8_t(ledge ? 1 : 0);
    }
    return floor_c[i] != 0;
  }

  // (the exe writes (0, 0) for "no target" with push bit 0x2, which every base gets: the position is the test)
  bool has_target() { return ld_f32(base, obj + 156) != 0 || ld_f32(base, obj + 160) != 0; }
  double x() { return ld_f32(base, obj + 164); }
  double y() { return ld_f32(base, obj + 168); }

  double sensor(int id) override {
    double tx = ld_f32(base, obj + 156), ty = ld_f32(base, obj + 160);
    bool t = has_target();
    switch (id) {   // (hodlib/enemyai.SENSOR_IDS order)
      case 0: return t ? std::hypot(tx - x(), ty - y()) : 1e6;
      case 1: return std::hypot(e.home_x - x(), e.home_y - y());
      case 2: return t ? tx - x() : 0;
      case 3: return e.home_x - x();
      case 4: return t ? ty - y() : 0;
      case 5: return e.home_y - y();
      case 6: return t && (tx - x()) * facing(base, obj, e) > 0 ? 1 : 0;
      // (the exe answers the probes in the think wrapper and works out +67 with a floor query even without physics)
      case 7: return REX_LOAD_U8(obj + 67) ? 0 : 1;   // on_ground
      case 8: return wall_ahead() ? 1 : 0;
      case 9: return ledge_ahead() ? 1 : 0;   // (no floor ahead)
      case 10: return ld_f32(base, obj + 488);
      case 11: {
        double m = ld_f32(base, obj + 492);
        return m > 0 ? 100.0 * ld_f32(base, obj + 488) / m : 0;
      }
      case 12: return e.time_in_state;
      case 13: {   // anim_done: its animation part's "finished" +40
        uint32_t p = part_addr(base, obj, anim_part(base, obj));
        return p && REX_LOAD_U8(p + 40) ? 1 : 0;
      }
      case 14: return t ? 1 : 0;   // players: the exe gives an enemy its nearest player only
      default: return 0;
    }
  }
  void move(int mode, double speed) override { e.move = mode; e.speed = speed; }
  void gravity(bool on) override {
    e.gravity = on;
    // (the game's gravity acts only with collision; a flyer without a box would fall through floors: "walls on" applies
    // it later)
    if (base_box() || e.box) lib.gravity(on);
  }
  // the exe's box request, handled by this frame's pull (82243B90): 1 head point, 3 feet points and 1-11 wall points,
  // replacing every point the enemy had, and physics on
  void request_box() {
    lib.collision_off(0);   // (an "off" still pending this frame would win: the pull handles +689 last)
    if (base_box()) {             // as the base asks for it (its rectangle +668 / sprite frame +664 are still there)
      REX_STORE_U8(obj + HODAI_BASE_BOX, 1);
      return;
    }
    REX_STORE_U32(obj + 668, uint32_t(int32_t(HODAI_BOX_L)));
    REX_STORE_U32(obj + 672, uint32_t(int32_t(HODAI_BOX_T)));
    REX_STORE_U32(obj + 676, uint32_t(int32_t(HODAI_BOX_R)));
    REX_STORE_U32(obj + 680, uint32_t(int32_t(HODAI_BOX_B)));
    REX_STORE_U8(obj + 688, 1);
  }
  // the box on: the request, and the AI's gravity for a base that flies by default
  void box_on() {
    stop_lift();
    request_box();
    // (a flyer keeps flying until the AI says "gravity on"; said before the box, it applies now)
    // (what the AI said; else, with only my AI, it flies; beside its own AI, the base's own setting stays: Dracula)
    if (!base_box() && (e.gravity >= 0 || g_program.mode == MODE_REPLACE)) lib.gravity(e.gravity == 1);
    e.box = e.physics = true;
  }
  // the box check (see kQuestions): the question q asked now. Through the exe's cell query itself (cell(), the same
  // sub_823C31D8 the probe asks), answered at the start of the next think at the position then plus the offset, as the
  // probe would answer it if its origin were the position (ask_cell: it is part 0's world position, or (0, 0)). Where
  // the query can't be asked (its words differ, no stage, no room this think), the probe: its offset from the map's
  // origin for a body with no parts (Legion: the stand-in's part 0 lookup fails, origin (0, 0)), else from the position
  // as before (part 0 at the position: the bat, Gaibon)
  void ask(int q) {
    Question c = question(q, e.push);
    e.lift_q = q;
    if (!e.cell_mailbox && queries() >= 2 && stage_set()) {
      e.cell_direct = true;
      e.cell_dx = float(c.dx);
      e.cell_dy = float(c.dy);
      return;
    }
    e.cell_mailbox = e.cell_direct = false;
    float dx = float(c.dx), dy = float(c.dy);
    if (part_count(base, obj) == 0) {   // (as the exe adds them: float position + float offset)
      dx = float(x()) + dx;
      dy = float(y()) + dy;
    }
    ask_cell(base, obj, e, dx, dy);
  }
  void start_check() {   // a whole check from the first question (a "walls on", a retry, after an 8 px move)
    e.head_solid = e.head_deep = false;
    e.head_push = e.feet_push = e.push = 0;
    ask(0);
  }
  void stop_lift() {   // no more waiting: the box came, "walls off", dying (a question still out goes back)
    e.lift = e.lifts = e.lift_dir = e.lift_wait = 0;
    e.lift_q = -1;
    e.cell_direct = e.cell_mailbox = false;
    give_back_cell(lib, e);
  }
  // no box now: the check again later (it flies on meanwhile)
  void wait_retry() {
    e.lift_q = -1;
    e.lift_wait = kRetryFrames;
    e.lift_dir = 0;
  }
  // 8 px out (dir +1 up from a floor, -1 down from a ceiling) and the whole check again, if a move is left and the
  // check has not moved the other way (a space too small for the box); else no box now
  void lift_move(int dir) {
    if (e.lifts >= kMaxLifts || e.lift_dir == -dir) return wait_retry();
    // (the position written here is copied to the exe by this frame's pull, block 0x4000; through s122)
    lib.position(float(x()), float(y() - 8.0 * dir));
    e.lifts++;
    e.lift_dir = dir;
    start_check();
  }
  // the test point's row in its cell (as the exe: position + offset, truncated)
  int row(int dy) { return int(float(y()) + float(dy)) & 15; }
  // each frame before the AI runs, while a "walls on" waits: the answer to the question asked last frame (taken
  // before its own think), then the next question, an 8 px move, the box, or a retry later
  void lift_step() {
    e.boxed_now = false;
    if (e.jump_h > 0 && ++e.jump_age > kJumpKeepFrames) e.jump_h = 0;   // (a kept jump too old: the AI has moved on)
    if (!e.lift) {
      if (e.jump_h > 0) {   // a jump said while it waited: now, the frame after the box came (if it is still on)
        double h = e.jump_h;
        e.jump_h = 0;
        if (e.box) jump(h);
      }
      return;
    }
    if (e.cell_direct) {   // (the question asked last frame through the exe's cell query: answered now, before the AI,
      e.cell_direct = false;   // as the probe answers before think; as the exe: float position + float offset, truncated)
      e.cell = cell(int32_t(float(x()) + e.cell_dx), int32_t(float(y()) + e.cell_dy));
      if (e.cell < 0) e.cell_mailbox = true;   // (not asked: the question again through the probe)
    }
    int code = e.cell;
    e.cell = -1;
    if (e.lift_q < 0) {   // (between two checks)
      if (--e.lift_wait <= 0) start_check();
      return;
    }
    if (code < 0) return ask(e.lift_q);   // (no answer: ask again)
    int q = e.lift_q;
    bool solid = (code & question(q, e.push).bit) != 0;
    int next = q + 1;
    switch (q) {
      case 0:   // the head's test point: free -> the head is fine
        e.head_solid = solid;
        if (!solid) next = 2;
        break;
      case 1:   // the cell below it: both ceiling -> deep; else the game pushes it down out of that cell
        if (solid) e.head_deep = true;
        else e.head_push = 16 - row(HODAI_BOX_T);
        break;
      case 2:   // the centre feet's test point: free -> fine (solid: the cell above it next)
        if (solid) break;
        [[fallthrough]];
      case 3:   // the cell above it: both floor -> deep; else the game pushes it up out of that cell
        // (deep in a floor with the head free: up out of it; in a space too small for the box the moves end,
        // kMaxLifts. The head solid too: the body is inside a wall or a block, up may not be the way out (a thick
        // wall it flies through): no move, the check again later at the same height)
        if (q == 3 && solid) return e.head_solid ? wait_retry() : lift_move(1);
        if (q == 3) e.feet_push = -(row(HODAI_BOX_B) + 1);
        if (e.head_deep) return lift_move(-1);    // (down out of the ceiling)
        // the game's push: the feet's, else the head's; both: none (no vertical speed)
        e.push = e.feet_push && e.head_push ? 0 : e.feet_push ? e.feet_push : e.head_push;
        next = e.push ? 4 : 6;
        break;
      case 4:   // after the push, the other one of the two (head pushed up, feet pushed down) at its new y
        if (!solid) next = 6;
        break;
      case 5:
        if (solid) return wait_retry();
        break;
      case 6: case 8:   // a side foot: the cell 16 px above its test point free -> fine
        if (!solid) next = q + 2;
        break;
      case 7: case 9:   // both floor: deep (a step or a wall beside it: moving up may not help)
        if (solid) return wait_retry();
        break;
      default:
        if ((q - 10) % 2 == 0) {   // a wall point's cell
          if (!solid) {
            next = q + 2;
          } else {
            // its column from the position (as the exe: truncated), 16 px in when it is the far one
            int side = ((q - 10) / 2) % 2 ? -1 : 1;
            int col = int(float(x()) + float(side * (kBoxHalf + 1))) & 15;
            if (col == (side > 0 ? 15 : 0)) return wait_retry();
          }
        } else if (solid) {   // the cell beside it toward the body is a wall too: deep in a wall
          return wait_retry();
        }
    }
    if (next >= kQuestions) {   // every point clear: the box, this frame
      box_on();
      e.boxed_now = true;
      return;
    }
    ask(next);
  }
  // whether the engine holds the enemy still (vx = vy = 0): while the box check runs, and in the frame it asked for the
  // box (between two checks it flies on)
  bool hold() const { return (e.lift && e.lift_q >= 0) || e.boxed_now; }
  // beside its own AI (mode 1), the speed it would have had this frame, held at 0 for the exe: given back before its
  // own think next frame (HODAI_THINK), so its own think goes on from it. (With only my AI nothing is kept: the AI
  // sets its speed itself, as before)
  void keep_own_speed(float vx, float vy) {
    if (g_program.mode != MODE_EXTEND) return;
    e.own_vx = vx;
    e.own_vy = vy;
    e.own_held = true;
  }
  void walls(bool on) override {
    // a request only when it changes (each box request resets the points: a rule that holds every frame must not send
    // it every frame); a walker starts with its box, a flyer without one
    e.walls = on;
    if (on && !e.box) {   // flyers, Dracula, the Merman / Fish Head in mode 2: the engine's box; walkers after "off"
      if (base_box() || (kOwnProbe && g_program.mode == MODE_EXTEND)) {
        // its own box, where it stood with it before; or Dracula beside his own think (kOwnProbe: the probe is his):
        // the box at once, unchecked, as before the check (his own feet point keeps his feet out of floors, as read in
        // the code; a ceiling lower than his box, or a wall point 16 px in a wall, can still freeze him there)
        box_on();
      } else if (!e.lift) {   // (after the check: lift_step asks for the box)
        e.lift = 1;
        e.lifts = e.lift_dir = 0;
        start_check();
      }
    } else if (!on && e.lift) {   // (the box was not asked for yet: the check stops, the probe goes back, no jump kept)
      stop_lift();
      e.jump_h = 0;
    } else if (!on && e.box) {   // (Dracula's own feet point stays, as before: only a box goes)
      lib.collision_off();   // all collision off (the exe stops colliding it, and its gravity with it)
      e.box = e.physics = false;
      // (a flyer falling or jumping stops there: no fall speed kept)
      if (!base_box()) lib.velocity(ld_f32(base, obj + 172), 0.0);
    }
  }
  void leash(double r) override { e.leash = r > 0 ? r : 0; }
  void face(int to) override {
    if ((to == 0 || to == 3) && !has_target()) return;   // (no player: it keeps its facing)
    int toward = ld_f32(base, obj + 156) > x() ? 1 : -1;
    set_facing(to == 0 ? toward : to == 1 ? -1 : to == 2 ? 1 : -toward);
  }
  void turn() override { set_facing(-facing(base, obj, e)); }
  void jump(double h) override {
    // (walkers, and flyers with a box, on the ground only; NaN never jumps)
    if (!(h > 0)) return;
    // a flyer waiting for its box, or in the frame the box is asked for (its speed is held then): the jump is kept
    // (the latest height, its age from now) and done the frame after the box came (lift_step), if not too old by then
    if (!(base_box() || e.box)) {
      if (e.lift) {
        e.jump_h = h;
        e.jump_age = 0;
      }
      return;
    }
    if (e.boxed_now) {
      e.jump_h = h;
      e.jump_age = 0;
      return;
    }
    if (REX_LOAD_U8(obj + 67)) return;
    if (e.gravity < 0 && !REX_LOAD_U8(obj + 553)) gravity(true);   // (a jump comes down again: gravity on, unless the AI said off)
    // (the speed that rises h px under the game's own gravity and step cap, hodai_game.h, with the stand-in's gravity
    // scale +232 as the game will apply it (standin_k: the base constructor's 1.0, no stand-in code writes it, and the
    // mirror object has no copy of it; times the enemy's own gravity when it has one, apply_gravity). The cap
    // is on the whole step: the horizontal speed now, again in apply with the one the move ended with. Our own maths:
    // neither the library nor any base has a jump function (each base's jump is inline in its own states, with its own
    // constants); the speed goes in through the library's setter s123)
    e.jumped = h > hodgame::kJumpMax ? hodgame::kJumpMax : h;
    float vx = ld_f32(base, obj + 172);
    lib.velocity(vx, -jump_v(e.jumped, vx));
  }
  double jump_v(double h, double vx) { return e.jc.speed(h, standin_k(base, obj), std::isfinite(vx) ? std::fabs(vx) : 0.0); }
  void anim(int n) override {
    const int i = anim_part(base, obj);
    uint32_t p = part_addr(base, obj, i);
    if (!p || n < 0) return;
    // the library's SetAnim s199 on its animation part (anim_part), with the part's own mode (+43) and speed (+84)
    // passed back in
    lib.anim(i, uint32_t(n), REX_LOAD_U8(p + 43), ld_f32(base, p + 84));
  }
  void attack(int n) override {
    if (n < 0) return;   // (no such animation: no attack)
    anim(n);
    if (e.box_before < 0) e.box_before = REX_LOAD_U8(obj + 17480);   // (put back when the attack ends)
    e.box_touched = true;
    // box on (the enemy's own descriptor +17432..+17480, which the exe reads through s80's pointer): the library has no
    // setter for it; every base's own code (and the base constructor) stores the byte itself, as here
    REX_STORE_U8(obj + 17480, 0);
    e.attack_left = 0.6;
  }
  void shoot(const char* key, double speed, double angle) override {
    int type = 0, id = 0;
    if (sscanf(key, "%d:%d", &type, &id) != 2) return;
    int dir = facing(base, obj, e);
    double a = angle * 3.14159265358979 / 180.0;
    uint8_t req[60] = {};
    auto put32 = [&](int o, uint32_t v) { req[o] = uint8_t(v >> 24); req[o + 1] = uint8_t(v >> 16); req[o + 2] = uint8_t(v >> 8); req[o + 3] = uint8_t(v); };
    auto putf = [&](int o, float f) { uint32_t u; memcpy(&u, &f, 4); put32(o, u); };
    // (from the front edge of its body at its middle height: the widest wall point's x ahead, halfway between the
    // highest and the lowest wall point, as on base-game clones; `shoot ... from X, Y` (the key's "@X,Y"): X px
    // ahead, Y px down of its position instead, as the base's own code puts its shot, e.g. the Fish Man's (6, -24))
    double ox = 0, oy = 0;
    const bool from = hodai::shot_from(key, ox, oy);
    if (!from) {
      hodgame::Points p = body();
      double lo = p.wy[0], hi = p.wy[0];
      for (uint32_t k = 0; k < p.nw; k++) {
        ox = p.wx[k] > ox ? p.wx[k] : ox;
        lo = p.wy[k] < lo ? p.wy[k] : lo;
        hi = p.wy[k] > hi ? p.wy[k] : hi;
      }
      oy = (lo + hi) / 2;
    }
    // (a shot its base drops over the player, hodai::shot_at_target: X px from the player's x, Y down of its own y)
    const bool at = hodai::shot_at_target(key) && has_target();
    putf(0, float(at ? ld_f32(base, obj + 156) + (from ? ox : 0.0) : x() + dir * ox)); putf(4, float(y() + oy));
    putf(8, float(clampv(dir * speed * 60 * std::cos(a)))); putf(12, float(clampv(-speed * 60 * std::sin(a))));
    put32(16, uint32_t(type)); put32(20, uint32_t(id));
    put32(24, dir < 0 ? 1 : 0);
    // (its argument, as its own base passes it: the bone's 1; Ryukotsuki's fan its direction, by the Hard byte +560)
    put32(32, hodai::shot_arg(type, id, key, hodai::shot_deg(dir, angle), REX_LOAD_U8(obj + 560) != 0));
    uint32_t pow = REX_LOAD_U32(obj + 496), pow2 = REX_LOAD_U32(obj + 480);
    put32(36, pow); put32(40, 0x4000002Au); put32(44, pow2);
    push_shot(req);
  }
  // (the VM fires at most hodai::kShotsPerFrame a frame and kShotsPerSecond a second per enemy; kMaxQueuedShots only
  // guards the vector should the exe ever not empty it after think)
  // The request record is filled here, as each base's own code fills it (the library has no function that makes one);
  // it goes into the vector through the base's own PushEffect where the base links it (Lib::push_effect: 22 bases),
  // else through the engine's own push below (the same push_back: the zombie, the Warg and the others never link it)
  void push_shot(const uint8_t* req) {   // std::vector<ShotReq> at +456: begin +460, end +464, capacity +468
    uint32_t b = REX_LOAD_U32(obj + 460), en = REX_LOAD_U32(obj + 464);
    if (b && en >= b && en - b >= kMaxQueuedShots * 60u) return;
    if (lib.push_effect(req)) return;
    vec_push(456, req, 60, kMaxQueuedShots);
  }
  // push_back of a size-byte record into its std::vector at obj + v (begin +4, end +8, capacity +12), at most max records
  // in it; grows through the exe's allocator (as the library's vectors do, and the vectors' memory the destructor frees)
  bool vec_push(uint32_t v, const uint8_t* rec, uint32_t size, uint32_t max) {
    uint32_t b = REX_LOAD_U32(obj + v + 4), en = REX_LOAD_U32(obj + v + 8), cap = REX_LOAD_U32(obj + v + 12);
    if (b && (en < b || cap < en)) return false;   // (not a vector as the library keeps it: left alone)
    if (b && en - b >= max * size) return false;
    if (!b || en + size > cap) {
      if (!room()) return false;   // (no room on the guest stack for the allocator's calls: nothing this time)
      uint32_t used = b ? en - b : 0, n = (b ? (cap - b) / size : 0) * 2;
      if (n < 4) n = 4;
      PPCContext saved = ctx;
      ctx.r3.u64 = n * size;
      REX_CALL_INDIRECT_FUNC(kExeAllocate);
      uint32_t nb = ctx.r3.u32;
      restore(ctx, saved);
      if (!nb) return false;
      if (used) memmove(base + nb, base + b, used);
      if (b) {
        ctx.r3.u64 = b;
        REX_CALL_INDIRECT_FUNC(kExeFree);
        restore(ctx, saved);
      }
      b = nb; en = nb + used; cap = nb + n * size;
      REX_STORE_U32(obj + v + 4, b); REX_STORE_U32(obj + v + 12, cap);
    }
    memcpy(base + en, rec, size);
    REX_STORE_U32(obj + v + 8, en + size);
    return true;
  }
  // An attack rectangle for this frame (`hitbox`): the 36-byte record the DLC bases' own code pushes into the
  // attack-shape vector +396 (Hellmont 0x88F11D74, Peepilliary 0x8909210C, the Fire Pillar 0x89311A98); the exe pops it
  // after s5 (s104 PopRectShape, cursor +412), registers it as an attack box, then empties the vector (s107). Record:
  // +0..+12 left, top, right, bottom (stage px), +16 / +20 a point (-1, -1: none; the Fire Pillar's 0, 0), +24 its flags
  // (HODAI_HIT_FLAGS, enemyclone.HIT_RECORD; else +476, its attack flags, which the exe would take for 0 too), +28 / +32
  // its attack stats +496 / +480 (the values vt+608 / vt+596 give)
  void push_rect(double l, double t, double r, double b) {
    if (e.rects_frame != e.vm.frame) { e.rects_frame = e.vm.frame; e.rects_n = 0; }
    if (e.rects_n >= kRectsPerFrame) return;
    if (!std::isfinite(l) || !std::isfinite(t) || !std::isfinite(r) || !std::isfinite(b)) return;
    auto cl = [](double v) { return float(std::fmax(-32768.0, std::fmin(32768.0, v))); };
    uint8_t rec[36] = {};
    auto put32 = [&](int o, uint32_t v) { rec[o] = uint8_t(v >> 24); rec[o + 1] = uint8_t(v >> 16); rec[o + 2] = uint8_t(v >> 8); rec[o + 3] = uint8_t(v); };
    auto putf = [&](int o, float f) { uint32_t u; memcpy(&u, &f, 4); put32(o, u); };
    putf(0, cl(std::fmin(l, r))); putf(4, cl(std::fmin(t, b))); putf(8, cl(std::fmax(l, r))); putf(12, cl(std::fmax(t, b)));
#ifdef HODAI_HIT_PT
    putf(16, float(HODAI_HIT_PT)); putf(20, float(HODAI_HIT_PT));
#else
    putf(16, -1.0f); putf(20, -1.0f);
#endif
#ifdef HODAI_HIT_FLAGS
    put32(24, uint32_t(HODAI_HIT_FLAGS));
#else
    put32(24, REX_LOAD_U32(obj + 476));
#endif
    put32(28, REX_LOAD_U32(obj + 496)); put32(32, REX_LOAD_U32(obj + 480));
    if (vec_push(396, rec, 36, kMaxQueuedRects)) e.rects_n++;
  }
  void spawn(const char*, double, double) override {}   // (not yet: DLC enemy code cannot create enemies; see ENEMY_AI.md)
  void say(const char*) override {}
  // a call of an exe function with r3..r5 (and f1), on the caller's frame or `sp` (Lib::frame); r3 back
  uint32_t exe_call(uint32_t fn, uint64_t a, uint64_t b, uint64_t c, double f1 = 0, uint32_t sp = 0) {
    auto r1 = ctx.r1;
    if (sp) ctx.r1.u64 = sp;
    ctx.r3.u64 = a;
    ctx.r4.u64 = b;
    ctx.r5.u64 = c;
    ctx.f1.f64 = f1;
    REX_CALL_INDIRECT_FUNC(fn);
    uint32_t r = ctx.r3.u32;
    ctx.r1 = r1;
    return r;
  }
  // Format 2 (hodlib/enemyai.EXT, the ids there) on the DLL mirror object: the fields the exe fills every frame (its
  // room +545, its target's +544, its home room +543; the difficulty +560, copied at its Init), the library's own
  // part setters' stores on its body parts (body_parts: colour +12, offset +64 / +68, rotation +80; visible s187, scale
  // s192), the speed through s123, the position through s122; and the exe's functions (fmt2_calls) on the guest
  // stack's room
  double ext(int id, const double* a, int n) override {
    double a0 = n > 0 ? a[0] : 0, a1 = n > 1 ? a[1] : 0, a2 = n > 2 ? a[2] : 0;
    // (the picture actions: each body part, body_parts, that it has: f(index, part address))
    auto for_body = [&](auto f) {
      const uint32_t m = body_parts(base, obj);
      for (int i = 0; i < 32 && (m >> i); i++)
        if (m >> i & 1)
          if (uint32_t p = part_addr(base, obj, i)) f(i, p);
    };
    switch (id) {
      case 0: return ld_f32(base, obj + 172) / 60.0;
      case 1: return ld_f32(base, obj + 176) / 60.0;
      case 2: return e.dt;
      case 3: return REX_LOAD_U8(obj + 560) ? 1 : 0;
      case 4: return e.hit ? 1 : 0;
      case 5: {
        if (!room() || !stage_set() || !(fmt2_calls(base) & 2)) return 0;
        return exe_call(kExeWater, uint64_t(int64_t(std::floor(x()))), uint64_t(int64_t(std::floor(y()))), 0) & 0xFF ? 1 : 0;
      }
      case 6:   // room / room(player) / room(home): +545 / +544 / +543; home in mode 2: the room at its start (Enemy)
        if (a0 == 2 && g_program.mode == MODE_REPLACE) return double(e.home_room);
        return double(REX_LOAD_U8(obj + (a0 == 1 ? 544 : a0 == 2 ? 543 : 545)));
      case 7: {   // field(offset, kind) of its own object (placement reads), read only
        if (!(a0 >= 0 && a0 < 0x10000) || a0 != std::floor(a0)) return 0;
        uint32_t o = obj + uint32_t(a0);
        int k = int(a1);
        uint32_t sz = k == 0 ? 1 : k == 1 ? 2 : 4;
        if (!readable(base, o, sz) || (o & (sz - 1))) return 0;
        if (k == 0) return REX_LOAD_U8(o);
        if (k == 1) return double(REX_LOAD_U8(o) << 8 | REX_LOAD_U8(o + 1));
        if (k == 2) return double(REX_LOAD_U32(o));
        double f = ld_f32(base, o);
        return std::isfinite(f) ? f : 0;
      }
      case 8: {   // sees_player: the line test from its position to its target's (1 when it can't be asked)
        if (!has_target()) return 0;
        if (!room() || !(fmt2_calls(base) & 4)) return 1;
        uint32_t sp = lib.frame(), t = sp + kArgs;
        st_f32(base, t, float(x()));
        st_f32(base, t + 4, float(y()));
        st_f32(base, t + 8, ld_f32(base, obj + 156));
        st_f32(base, t + 12, ld_f32(base, obj + 160));
        auto r1 = ctx.r1;
        ctx.r1.u64 = sp;
        ctx.r3.u64 = t;
        ctx.r4.u64 = t + 8;
        REX_CALL_INDIRECT_FUNC(kExeSight);
        double f = ctx.f1.f64;
        ctx.r1 = r1;
        return f == 0.0 ? 1 : 0;
      }
      case 10: {   // anim_frame: its animation part's frame +8 (u32), which the exe fills each frame with the sprite's
                   // frame sub_823D4098(inner, anim) (82254840 -> s172 r8); R. The Count's hellfire compares part 1 +8
                   // with 4 (0x8BF13348)
        const uint32_t p = part_addr(base, obj, anim_part(base, obj));
        return p ? double(REX_LOAD_U32(p + 8) & 0xFFFF) : 0;
      }
      case 11: case 12: {   // room_left / room_right: its room's edges along the cell row at its position, minus its x
                            // (its feet may sit on the floor's row: 8 and 32 px above first, as RoomXScope)
        float l = 0, r = 0;
        const float fx = float(x()), fy = float(y());
        if (!roomx_row(base, fx, fy - 8.0f, &l, &r) && !roomx_row(base, fx, fy - 32.0f, &l, &r) && !roomx_row(base, fx, fy, &l, &r))
          return 0;
        return id == 11 ? double(l) - x() : double(r) - x();
      }
      case 13:   // own_running: an `own state` it started still runs (the compiler's wait after the action reads it)
        return e.own_n >= 0 ? 1 : 0;
      case 48: {   // own state N, COLUMN (-1: none): its base's own state N (HODAI_OWN_STATE, see own_start); 1 started.
                   // Refused (0, nothing happens) beside its own AI, while dying or another one runs, or where the
                   // state is not allowed now (own_allowed)
#if HODAI_OWN_STATE
        if (g_program.mode != MODE_REPLACE || e.own_n >= 0 || REX_LOAD_U8(obj + 64) || !std::isfinite(a0) ||
            a0 != std::floor(a0) || a0 < 0 || a0 > 127)
          return 0;
        const double r = random01();   // (drawn every start, as his own pick draws one: the same sequence either way)
        return own_start(lib, base, obj, e, int(a0), a1, r, false) ? 1 : 0;
#else
        return 0;
#endif
      }
      case 32:
        e.move = 8;
        e.vel_x = std::isfinite(a0) ? a0 : 0;
        e.vel_y = std::isfinite(a1) ? a1 : 0;
        return 0;
      case 33:   // offset: each body part's drawn offset (+64 / +68, s191's pair); R. The Count's head (part 2 in
                 // forms 0 / 1) keeps its 44 px rise on top (dracula_frame)
        if (std::isfinite(a0) && std::isfinite(a1))
          for_body([&](int i, uint32_t p) {
            double hy = 0;
#ifdef HODAI_TURN
            if (HODAI_TURN_KIND == 2 && i == 2 && REX_LOAD_U32(obj + kDraculaForm) <= 1) hy = kDraculaHeadY;
#endif
            (void)i;
            st_f32(base, p + 64, float(std::fmax(-4096.0, std::fmin(4096.0, a0))));
            st_f32(base, p + 68, float(std::fmax(-4096.0, std::fmin(4096.0, a1 + hy))));
          });
        return 0;
      case 34:   // opacity: each body part's colour's alpha byte (+12 RGBA, s189's store)
        // (a start-hidden copy, HODAI_START_HIDDEN, still held back: a fade means it is to be seen, so its body is shown
        // now; else `opacity` alone would take its look from the engine and leave it hidden for good)
        if (e.hidden_start && !e.look_owned) {
          const uint32_t lm = look_parts(base, obj);   // (its look, not an effect part: B-em-ai-show-hidden-parts)
          for_body([&](int i, uint32_t) { if (lm >> i & 1) lib.visible(i, true); });
        }
        e.look_owned = true;
        if (std::isfinite(a0))
          for_body([&](int, uint32_t p) { REX_STORE_U8(p + 15, uint8_t(std::fmax(0.0, std::fmin(100.0, a0)) * 2.55 + 0.5)); });
        return 0;
      case 35:   // rotate: each body part's rotation +80 (radians, s195's store)
        if (std::isfinite(a0)) for_body([&](int, uint32_t p) { st_f32(base, p + 80, float(std::fmod(a0, 360.0) * hodai::kDeg)); });
        return 0;
      case 36:
        if (std::isfinite(a0)) for_body([&](int i, uint32_t) { lib.scale(i, float(std::fmax(0.0, std::fmin(16.0, a0)))); });
        return 0;
      case 37:   // show 1 / hide (show 0): hide hides the body parts that are shown and remembers them; show shows those
                 // again (its look, look_parts, when no hide came before), so a part its own code keeps hidden stays
                 // hidden
        e.look_owned = true;
        if (a0 == 0) {
          uint32_t m = 0;
          for_body([&](int i, uint32_t p) {
            if (REX_LOAD_U8(p + 41)) m |= 1u << i;
            lib.visible(i, false);
          });
          if (!e.hid) e.hid_mask = m;
          else e.hid_mask |= m;
          e.hid = true;
        } else {
          // (a hide that found nothing shown, e.g. a body hidden from its start, or no hide: its look, the body parts
          // without the effects its own code shows only at one moment, B-em-ai-show-hidden-parts)
          const uint32_t want = e.hid && e.hid_mask ? e.hid_mask : look_parts(base, obj);
          for_body([&](int i, uint32_t) {
            if (want >> i & 1) lib.visible(i, true);
          });
          e.hid = false;
          e.hid_mask = 0;
        }
        return 0;
      case 38:
        if (room() && (fmt2_calls(base) & 1) && e.snd.allowed(e.vm.frame) && std::isfinite(a0) && a0 >= 0 && a0 < 0x10000)
          exe_call(kExeSound, uint32_t(a0), uint64_t(int64_t(std::floor(x()))), uint64_t(int64_t(std::floor(y()))));
        return 0;
      case 43:   // own_sound N (`sound "NAME"`): its bank's cue N at its position, once its bank is ready (g_snd)
        if (room() && g_snd.count && g_snd.code == 1 && g_snd.bank.ready && e.snd.allowed(e.vm.frame) &&
            std::isfinite(a0) && a0 >= 0 && a0 < g_snd.count) {
          char cue[48];
          if (hodsnd::cue_name(cue, sizeof cue, g_snd.tag, int(a0))) {
            uint32_t sp = lib.frame(), t = sp + kArgs;
            memcpy(base + t, cue, strlen(cue) + 1);
            auto r1 = ctx.r1;
            ctx.r1.u64 = sp;
            ctx.r3.u64 = t;
            ctx.r4.u64 = uint64_t(int64_t(std::floor(x())));
            ctx.r5.u64 = uint64_t(int64_t(std::floor(y())));
            ctx.r6.u64 = 0;   // (force 0: only while the stage runs)
            REX_CALL_INDIRECT_FUNC(hodsnd::kPlay);
            ctx.r1 = r1;
          }
        }
        return 0;
      case 49:   // voice "VX_NAME": the game's sound table's entry a0 by name at its position (sub_82239218: the swap
        // to the voice language copies the name, so the entry itself is passed; AI_ENGINE_SHARED_RULES.md §9)
        if (room() && voice_code(base) && e.snd.allowed(e.vm.frame) && std::isfinite(a0) && a0 >= 0 &&
            a0 < hodsnd::kSoundTableN) {
          uint32_t nm = hodsnd::kSoundTable + uint32_t(a0) * hodsnd::kSoundTableRec;
          uint8_t* b = base;
          if (hodsnd::voice_entry_ok(b, nm, [b](uint32_t a, uint32_t n) { return readable(b, a, n); })) {
            auto r1 = ctx.r1;
            ctx.r1.u64 = lib.frame();
            ctx.r3.u64 = nm;
            ctx.r4.u64 = uint64_t(int64_t(std::floor(x())));
            ctx.r5.u64 = uint64_t(int64_t(std::floor(y())));
            ctx.r6.u64 = 0;   // (force 0: only while the stage runs, as the bases' own calls)
            REX_CALL_INDIRECT_FUNC(hodsnd::kPlay);
            ctx.r1 = r1;
          }
        }
        return 0;
      case 39: {   // effect N at DX, DY (DX ahead): the dust's particle with animation N
        if (!room() || !(fmt2_calls(base) & 8) || !e.fx.allowed(e.vm.frame) || !std::isfinite(a0) || a0 < 0 || a0 >= 256 || !std::isfinite(a1) ||
            !std::isfinite(a2))
          return 0;
        float ex = float(x() + a1 * facing(base, obj, e)), ey = float(y() + a2);
        uint32_t sp = lib.frame(), t = sp + kArgs;
        st_f32(base, t, ex);
        st_f32(base, t + 4, ey);
        st_f32(base, t + 8, 0.5f);
        st_f32(base, t + 0xC, 0.25f);
        st_f32(base, t + 0x10, 0.8f);
        REX_STORE_U32(t + 0x14, 0xFFFFFFFFu);
        st_f32(base, t + 0x18, 0.0f);
        REX_STORE_U32(t + 0x1C, uint32_t(a0));
        st_f32(base, t + 0x20, ex);
        st_f32(base, t + 0x24, ey);
        REX_STORE_U32(t + 0x28, 0xFFFFFFFFu);
        uint32_t heap = REX_LOAD_U32(kExeHeap + 0x30);
        uint32_t o = heap ? exe_call(kExeAlloc, heap, 0x90, 0, 0, sp) : 0;
        if (!o || !readable(base, o, 0x90)) return 0;
        exe_call(kExeFxMake, o, t, 0, 65535.0, sp);
        exe_call(REX_LOAD_U32(kExeFxVt + 0x18), o, t + 0x20, 0, 0, sp);
        exe_call(kExeFxReg, t + 0x28, o, 0, 0, sp);
        if (REX_LOAD_U32(t + 0x28) == 0xFFFFFFFFu) exe_call(REX_LOAD_U32(kExeFxVt), o, 1, 0, 0, sp);
        return 0;
      }
      case 40:   // teleport (s122)
        if (std::isfinite(a0) && std::isfinite(a1) && std::fabs(a0) < 8192 && std::fabs(a1) < 8192)
          lib.position(float(x() + a0), float(y() + a1));
        return 0;
      case 41:   // harmless: its touch / attack box off (+17480 1) while on; off puts back what it was
        if (a0 != 0 && e.harmless_box < 0) {
          e.harmless_box = REX_LOAD_U8(obj + 17480);
          REX_STORE_U8(obj + 17480, 1);
        } else if (a0 == 0 && e.harmless_box >= 0) {
          REX_STORE_U8(obj + 17480, uint8_t(e.harmless_box));
          e.harmless_box = -1;
        }
        return 0;
      case 45: {   // form N (R. The Count only: the compiler refuses it elsewhere): his form +17624 (0 / 1 first form,
                   // 2 true form), then that form's parts shown and the others hidden (his own transform 0x8BF135B8
                   // hides part 1 and blinks part 0 in), his box part and animation part follow (dracula_frame,
                   // anim_part). Only in "Only my AI" (beside his own AI his own think owns the form)
#ifdef HODAI_TURN
        if (HODAI_TURN_KIND == 2 && g_program.mode == MODE_REPLACE && (a0 == 0 || a0 == 1 || a0 == 2)) {
          REX_STORE_U32(obj + kDraculaForm, uint32_t(a0));
          const uint32_t m = dracula_parts(base, obj);
          for (int i = 0; i < 3; i++)
            if (part_addr(base, obj, i)) lib.visible(i, (m >> i & 1) != 0);
          e.hid = false;
          e.hid_mask = 0;
          e.look_owned = true;
          dracula_frame(base, obj);
        }
#endif
        return 0;
      }
      case 46: {   // hitbox L, T, R, B: an attack rectangle for this frame, L..R px ahead (mirrored by its facing), T..B px
                   // down of its position (Hellmont's swing on key frame 4: 8..48 ahead, -22..-16, 0x88F11D74)
        const double a3 = n > 3 ? a[3] : 0;
        if (!std::isfinite(a0) || !std::isfinite(a1) || !std::isfinite(a2) || !std::isfinite(a3)) return 0;
        const int side = facing(base, obj, e);
        push_rect(x() + side * a0, y() + a1, x() + side * a2, y() + a3);
        return 0;
      }
      case 47: {   // hitbox frame N: box N (0 first) of its animation part's frame now as an attack rectangle for this
                   // frame, at its position and turned with the part (+80), as the Fire Pillar (box 0, 0x89311A98) and
                   // Peepilliary (box 1, 0x8909210C) push theirs. The boxes: part +108, a std::vector of 16-byte float
                   // rectangles (l, t, r, b from its position, already flipped) the exe fills before each think while
                   // part +102 is set (s179 GetPart1Hitboxes): set here, as those bases' own code sets it, so a frame
                   // with no box yet gives one from the next frame on
        const uint32_t p = part_addr(base, obj, anim_part(base, obj));
        if (!p || !std::isfinite(a0) || a0 < 0 || a0 >= 64 || a0 != std::floor(a0)) return 0;
        REX_STORE_U8(p + 102, 1);
        const uint32_t vb = REX_LOAD_U32(p + 112), ve = REX_LOAD_U32(p + 116), k = uint32_t(a0);
        if (!vb || ve < vb || (ve - vb) / 16 <= k || !readable(base, vb + k * 16, 16)) return 0;
        const uint32_t q = vb + k * 16;
        double bl = ld_f32(base, q), bt = ld_f32(base, q + 4), br = ld_f32(base, q + 8), bb = ld_f32(base, q + 12);
        double th = ld_f32(base, p + 80);
        if (!std::isfinite(th)) th = 0;
        // (its turn: the Fire Pillar's own mapping, rotation +80 = -pi/2 -> (x, y) to (-y, x), +pi/2 -> (y, -x), pi ->
        // (-x, -y): x' = x cos + y sin, y' = y cos - x sin; then the corners' bounds)
        const double c = std::cos(th), s = std::sin(th);
        double lo_x = 1e30, hi_x = -1e30, lo_y = 1e30, hi_y = -1e30;
        for (int j = 0; j < 4; j++) {
          const double px = j & 1 ? br : bl, py = j & 2 ? bb : bt;
          const double rx = px * c + py * s, ry = py * c - px * s;
          lo_x = std::fmin(lo_x, rx); hi_x = std::fmax(hi_x, rx);
          lo_y = std::fmin(lo_y, ry); hi_y = std::fmax(hi_y, ry);
        }
        push_rect(x() + lo_x, y() + lo_y, x() + hi_x, y() + hi_y);
        return 0;
      }
      case 42: {
        double m = ld_f32(base, obj + 492);
        if (std::isfinite(m) && m > 0) { st_f32(base, obj + 488, float(m)); e.hp_last = m; }
        return 0;
      }
      default: return 0;
    }
  }
  double random01() override {
    e.rng = e.rng * 1103515245u + 12345u;
    return (e.rng & 0x7FFFFFFF) / 2147483648.0;
  }
  void time_in_state(double t) override { e.time_in_state = t; }

  // the movement setting, every frame after the AI ran (a move's speed at most the game's step cap, hodgame::kStepCap:
  // about 8 px a frame, the game never moves an enemy faster)
  void apply(double dt) {
    if (e.attack_left > 0 && (e.attack_left -= dt) <= 0) end_attack(base, obj, e);   // the box as it was before
    double jumped = e.jumped;   // (this think's jump, if any)
    e.jumped = 0;
    // gravity when collision is off (the exe's gravity is off with it), for a walker after "walls off": when the AI or
    // the enemy has gravity on (a flyer without a box keeps flying: gravity needs "walls on" for it)
    // (by the game's rule, hodgame::fall: the t^2 term too; not on the frame of a jump, as the game's jump frame)
    bool fall = base_box() && e.walls == 0 && (e.gravity == 1 || (e.gravity < 0 && REX_LOAD_U8(obj + 553)));
    if (!fall || jumped > 0) e.fall_t = 0;
    // a base that flies by default with physics (Dracula's feet point, whose Init turns gravity on; or the engine's box
    // while the AI has not said "gravity on"): its gravity goes off once the AI moves it, so it does not sink while the
    // AI keeps it in the air
    if (!base_box() && e.physics && (!e.box || e.gravity < 0) && e.move >= 0 && REX_LOAD_U8(obj + 553)) lib.gravity(false);
    if (e.move < 0) {
      // (the fall while walls are off is our own maths: the game's gravity runs only with collision, and neither the
      // library nor a base has a gravity step of its own; the speed goes in through s123)
      if (fall && !(jumped > 0))
        lib.velocity(ld_f32(base, obj + 172), hodgame::fall(ld_f32(base, obj + 176), standin_k(base, obj), dt, &e.fall_t));
      // (the box check holds it here too: its own think's speed, beside it in mode 1, would carry it into or out of a
      // floor or a wall between two questions; that speed is given back before its think next frame. A base that
      // writes its own position in its think is not held)
      if (hold()) {
        keep_own_speed(ld_f32(base, obj + 172), ld_f32(base, obj + 176));
        lib.velocity(0.0, 0.0);
      }
      return;
    }
    double sp = std::isfinite(e.speed) ? std::fmin(std::fabs(e.speed), hodgame::kStepCap / 60) : 0.0, vx = ld_f32(base, obj + 172), vy = ld_f32(base, obj + 176), s = sp * 60;
    double tx = ld_f32(base, obj + 156), ty = ld_f32(base, obj + 160);
    // flying (it moves up and down too): a walker when the AI said "gravity off" (the enemy's own +553 does not tell:
    // walkers such as the Mummy, the Creature, the Warg and Slogra never turn the game's gravity on either); a base that
    // flies by default unless it has a box and the AI said "gravity on"
    bool t = has_target(), fly = e.gravity == 0 || (!base_box() && (!e.box || e.gravity < 0));
    int dir = facing(base, obj, e);
    auto toward = [&](double gx, double gy, bool vertical) {
      double dx = gx - x(), dy = gy - y(), d = vertical ? std::hypot(dx, dy) : std::fabs(dx);
      if (d < sp + 1) { vx = 0; if (vertical) vy = 0; return; }
      vx = s * dx / d;
      if (vertical) vy = s * dy / d;
      if (std::fabs(dx) > 1) set_facing(dx > 0 ? 1 : -1);
    };
    switch (e.move) {
      case 0: vx = 0; if (fly) vy = 0; break;                                    // stop
      case 1: if (t) toward(tx, ty, false); else vx = 0; break;                // toward player
      case 2: if (t) { toward(2 * x() - tx, y(), false); } else vx = 0; break; // away
      case 3: vx = dir * s; break;                                             // forward
      case 4: toward(e.home_x, e.home_y, fly); break;                          // home
      case 5:                                                                   // patrol: turns at walls and ledges
        if (wall_ahead() || (!fly && ledge_ahead())) { set_facing(-dir); dir = -dir; }
        vx = dir * s;
        break;
      case 6: if (t) toward(tx, ty, fly); else { vx = 0; if (fly) vy = 0; } break;   // fly toward player
      case 7: vx = 0; vy = 0; break;                                           // hover
      case 8: vx = e.vel_x * 60; vy = e.vel_y * 60; break;                     // velocity VX, VY (no turn)
    }
    if (e.leash > 0) {   // never farther than the leash from its start
      double nx = x() + vx * dt;
      if (std::fabs(nx - e.home_x) > e.leash && std::fabs(nx - e.home_x) > std::fabs(x() - e.home_x)) vx = 0;
    }
    if (jumped > 0) vy = -jump_v(jumped, vx);   // (the game caps the (vx, vy) step as a whole)
    else if (fall) vy = hodgame::fall(vy, standin_k(base, obj), dt, &e.fall_t);
    if (hold()) {   // (while the box check runs: it stays where it asks, so the answers stay true)
      keep_own_speed(float(clampv(vx)), float(clampv(vy)));
      vx = vy = 0;
    }
    lib.velocity(vx, vy);   // (s123; clamped there)
  }
};

void end_attack(uint8_t* base, uint32_t obj, Enemy& e) {
  e.attack_left = 0;
  // (only if the box is still as the attack left it: the enemy's own code may have changed it meanwhile)
  if (e.box_before >= 0 && REX_LOAD_U8(obj + 17480) == 0) REX_STORE_U8(obj + 17480, uint8_t(e.box_before));
  e.box_before = -1;
}

// The mailbox probes, when the engine can't ask the exe's queries itself (exe_queries 0): wall left/right and the floor
// ahead, answered by the exe next frame. A walker: from its body (GameHost::body): the wall kWallBeyond past its widest
// wall point, 14 px above its floor line (a short box: its one wall point's height), the floor kFloorX ahead and kFloorY
// under the floor line; a base that flies by default has its pivot anywhere in its body (often its middle): its probes
// come from its body box (walls beside it at half height, the floor below its bottom), so a flyer that landed with
// "walls on" does not see a ledge everywhere
void probes(PPCContext& ctx, uint8_t* base, uint32_t obj, Enemy& e) {
  int dir = facing(base, obj, e);
  float wx = 10.0f, wy = -14.0f, fx = float(hodgame::kFloorX), fy = float(hodgame::kFloorY);
  if (base_box()) {
    hodgame::Points p = GameHost(ctx, base, obj, e).body();
    double line = 0, hw = 0;
    hodgame::feet_line(p, &line);
    for (uint32_t k = 0; k < p.nw; k++) hw = p.wx[k] > hw ? p.wx[k] : hw;
    wx = float(hw + hodgame::kWallBeyond);
    wy = float(p.nw > 1 ? line - 14 : p.wy[0]);
    fy = float(line + hodgame::kFloorY);
  } else {
    wx = fx = float(kBoxHalf + 2);
    wy = float(HODAI_BOX_T + HODAI_BOX_B) / 2;
    fy = float(HODAI_BOX_B + 6);
  }
  st_f32(base, obj + 584, -wx); st_f32(base, obj + 588, wy); REX_STORE_U8(obj + 618, 1);
  st_f32(base, obj + 592, wx); st_f32(base, obj + 596, wy); REX_STORE_U8(obj + 619, 1);
  st_f32(base, obj + 568, float(dir) * fx); st_f32(base, obj + 572, fy); REX_STORE_U8(obj + 616, 1);
}

// ---- The enemy's own gravity (the Enemy Maker's Gravity; docs/research/ENEMY_AI.md 4.9), through the game's own
// gravity scale: the exe stand-in's +232, which sub_82243EA8 (the exe's collision of the stand-in, after this think)
// multiplies both gravity terms by. The DLL object has no copy of it (its +553 is only the on/off), the stand-in's own
// is the base constructor's 1.0 (no stand-in code writes it), so the engine writes the stand-in's +232 = its own value
// x the enemy's (the record "HAIG", big-endian float, at the end of the AI area: enemyclone.write_gravity; read each
// think, with or without an AI). The stand-in is found once per enemy (retried while none answers) through the game's
// object handle table, read as sub_8225AE50 (one exe service) resolves a handle (0x8225AE5C..0x8225AE90): the entry
// *(0x8291D9F0)+0xAC + (handle & 0xFFFF) x 16 is {u32 handle, object*}, taken when its handle is that one and the
// object has the live bit 0x4 of +8 (that service's further test, the byte +0x1D2 is 0, is its own and left out on
// purpose; whether the object is this enemy's stand-in is decided by our own checks below); the table is filled by every game object's base constructor sub_825BD588 (handle at
// +4, the object in its entry: 0x825BD684..0x825BD698), the stand-in's among them (the DLL object's +17404 is the
// stand-in's handle +4, given by the stand-in's constructor). (Owed item 168, in game: sub_82232BA0, used before, is
// another registry (0x8291D8F0's, the objects of sub_8222FF60's kind such as pros's activation object): it never
// answered for a stand-in, so nothing was written.) The code of both is checked first; the object is taken only when
// it is a stand-in (vtable 0x821E1960, sub_82250B78's) whose handle is that one and whose DLL object pointer (+62424) is
// this object. Each think, before a write, all of it is checked again (G168-1 review): the table entry still holds
// that handle and that stand-in, its live bit is set, and its vtable, handle and DLL object pointer are as found;
// anything else (a freed entry, stale memory that still looks like the stand-in) drops it and it is looked up again
// (next think, then every kStandInRetry thinks). Fail closed: no record, a value
// out of 0.25..3, the table's code not as known, an entry or object not readable, or an answer that is not this
// enemy's live stand-in: nothing is written (the enemy falls as its base). Only reads: no call into the game. Like the HoD proxy on base-game clones: a value someone else wrote
// in +232 (it differs from the engine's last write) becomes the stand-in's own value.
// (G1 review) No answer yet (the stand-in not made or not linked on the enemy's first think): looked up again, at most
// once every kStandInRetry thinks, for as long as the enemy lives. A per-enemy entry that starts again (the table past
// 4096 entries, a stand-in that went) must never take the product as the stand-in's own (k x k): a full table drops
// only entries whose enemy or stand-in is gone, and if that is not enough the live stand-ins get their own value back
// before all are dropped (forget_grav); and as no stand-in code writes +232, a fresh entry that finds exactly 1.0 x k
// there takes 1.0 as the stand-in's own.
constexpr uint32_t kExeHandleTable = 0x8291D9F0, kHandleTableAt = 0xAC, kExeHandleResolve = 0x8225AE5C,
                   kExeHandleFill = 0x825BD684, kHandleEntries = 0x1000, kStandInVt = 0x821E1960, kStandInDll = 62424,
                   kStandInK = 232, kDllHandle = 17404;
constexpr uint16_t kStandInRetry = 30;   // (half a second at 60 thinks a second)
float area_gravity(uint8_t* base) {   // (the record's multiplier, 0 when there is none or it is out of range)
  const uint8_t* g = base + HODAI_AI_AREA + kAiAreaSize - kGravSize;
  if (memcmp(g, "HAIG", 4)) return 0;
  uint32_t u = uint32_t(g[4]) << 24 | uint32_t(g[5]) << 16 | uint32_t(g[6]) << 8 | g[7];
  float k;
  memcpy(&k, &u, 4);
  return std::isfinite(k) && k >= 0.25f && k <= 3.0f ? k : 0;
}
int g_handle_fn = -1;   // the handle table's code as the tools know it: -1 not checked yet
bool handle_fn_ok(uint8_t* base) {
  if (g_handle_fn < 0) {
    auto code_is = [&](uint32_t pc, uint32_t w) { return readable(base, pc, 4) && REX_LOAD_U32(pc) == w; };
    static const uint32_t kResolve[] = {   // sub_8225AE50's resolve: lis r11,0x8292; rlwinm r10,r4,4,12,27;
        0x3D608292u, 0x548A2336u, 0x816BD9F0u, 0x816B00ACu, 0x7D6B5214u, 0x814B0000u, 0x7F0A2040u,
        0x409A0048u, 0x816B0004u, 0x2B0B0000u, 0x419A003Cu, 0x814B0008u, 0x554AF7FFu};
    // (lwz r11,-0x2610(r11); lwz r11,0xAC(r11); add; lwz r10,0(r11); cmplw r10,r4; bne; lwz r11,4(r11); cmplwi; beq;
    // lwz r10,8(r11); rlwinm. r10,r10,30,31,31: the live bit 0x4)
    static const uint32_t kFill[] = {   // sub_825BD588's entry: lhz r10,6(r31); ...; lwz r11,0xAC(r29); rotlwi r10,r10,4;
        0xA15F0006u, 0x7FE3FB78u, 0x817D00ACu, 0x554A203Eu, 0x7D6A5A14u, 0x93EB0004u};   // (add; stw r31,4(r11))
    bool ok = code_is(0x825BD598, 0x90830004u);   // (stw r4,4(r3): the handle at +4)
    for (uint32_t k = 0; k < sizeof kResolve / 4; k++) ok = ok && code_is(kExeHandleResolve + 4 * k, kResolve[k]);
    for (uint32_t k = 0; k < sizeof kFill / 4; k++) ok = ok && code_is(kExeHandleFill + 4 * k, kFill[k]);
    // (G168-2) the table's size: sub_825BE978 resizes the vector +0xA8 (begin +0xAC, end +0xB0) to 0x1000 entries:
    // lwz r4,0xB0(r31); lwz r10,0xAC(r31); ... cmplwi cr6,r11,0x1000; ... li r9,0x1000 (each entry initialised)
    ok = ok && code_is(0x825BE9B4, 0x809F00B0u) && code_is(0x825BE9B8, 0x815F00ACu) && code_is(0x825BE9D0, 0x2B0B1000u) &&
         code_is(0x825BEA4C, 0x39201000u);
    g_handle_fn = ok && code_is(0x82250BA4, 0x396B1960u) && code_is(0x82250BAC, 0x917E0000u);   // (and the stand-in
  }                                                                                // constructor's vtable store, 0x821E1960)
  return g_handle_fn == 1;
}
bool standin_live(uint8_t* base, uint32_t st, uint32_t obj, uint32_t handle) {
  return st && readable(base, st, 8) && readable(base, st + kStandInK, 4) && readable(base, st + kStandInDll, 4) &&
         REX_LOAD_U32(st) == kStandInVt && REX_LOAD_U32(st + 4) == handle && REX_LOAD_U32(st + kStandInDll) == obj;
}
uint32_t table_obj(uint8_t* base, uint32_t handle) {   // (the handle table's live object for a handle, read only; 0: none)
  if (!handle || handle == 0xFFFFFFFFu || !handle_fn_ok(base) || !readable(base, kExeHandleTable, 4)) return 0;
  uint32_t mgr = REX_LOAD_U32(kExeHandleTable);
  if (!mgr || !readable(base, mgr + kHandleTableAt, 8) || (handle & 0xFFFFu) >= kHandleEntries) return 0;
  uint32_t tab = REX_LOAD_U32(mgr + kHandleTableAt), end = REX_LOAD_U32(mgr + kHandleTableAt + 4),
           e = tab + (handle & 0xFFFFu) * 16;   // (inside the table: 0x1000 entries, and before its end +0xB0)
  if (!tab || e < tab || end < tab || e + 16 > end || !readable(base, e, 8) || REX_LOAD_U32(e) != handle) return 0;
  uint32_t o = REX_LOAD_U32(e + 4);
  if (!o || !readable(base, o + 8, 4) || !(REX_LOAD_U32(o + 8) & 4u)) return 0;   // (the live bit, as sub_8225AE50)
  return o;
}
// this enemy's stand-in as the game holds it now: the table's live object for the handle, a stand-in of that handle
// whose DLL object pointer is this object
bool standin_ok(uint8_t* base, uint32_t st, uint32_t obj, uint32_t handle) {
  return st && table_obj(base, handle) == st && standin_live(base, st, obj, handle);
}
uint32_t find_standin(uint8_t* base, uint32_t obj, uint32_t handle) {
  uint32_t st = table_obj(base, handle);
  return standin_ok(base, st, obj, handle) ? st : 0;
}
#if defined(HODAI_FUMA) || defined(HODAI_PARTNER)
// The 64 clone slots (enemyclone.SLOTS): 0-31 at 0x86000000-0x87F00000, 32-63 at 0x89F00000-0x8BE00000, 1 MB each
inline bool clone_slot(uint32_t s) {
  return !(s & 0xFFFFFu) && ((s >= 0x86000000u && s <= 0x87F00000u) || (s >= 0x89F00000u && s <= 0x8BE00000u));
}
#endif
#ifdef HODAI_FUMA
// The Fuma trio's partner link (HODAI_FUMA = enemyclone.FUMA_TRIO: 0 Oxocutioner DLL_FuKyokotsu, 1 Chimyriad
// DLL_FuRyukibi, 2 Decapiclops DLL_FuDokugan; docs/research/ai_copies/FUMA_TRIO_LINK.md). Their own setup (state +17600
// = 0, sub-state +17604) looks for its two partner bosses with the exe's findNamedAt (+17524) at fixed points of the
// Fuma stage: sub-state 2 partner A, 4 partner B; found, it asks for the link (s293) and goes to 3 / 5, which take the
// linked object into slot A / B (10 tries, then 0) and go on to 4 / 6; 6 ends the setup. Not found, it asks again the
// next frame without end: anywhere else it never leaves its setup (game-tested 2026-12-03). After its own think the
// engine looks for that partner itself, anywhere in the level, and goes on as its own code does when it finds one
// (s293, then the next sub-state, read by its own code in the next think); with none after kFumaGiveUp thinks it goes
// on as its own code does after its 10 tries (slot 0, the sub-state after): it fights alone (no heads to absorb).
// Its own code does everything else (souls, pillars, heads, sweep, flip, its shots). A partner is a live stand-in of
// the handle table whose DLL object's image (its name pointer +56 rounded down to 64 KB: the stock image or a clone
// slot) holds that kind's two partner names where its kind's image holds them; the same room first, then the nearest.
struct FumaKind {
  uint32_t image;      // the stock image's base
  uint16_t rva[2];     // where that image holds its two partners' names (the strings its setup passes findNamedAt)
  const char* name[2];
  uint8_t want[2];     // the kinds of partners A and B
  uint16_t slot[2];    // the fields its sub-states 3 / 5 store them in
};
constexpr FumaKind kFuma[3] = {
    {0x89200000u, {0x2080, 0x2090}, {"DLL_FuDokugan", "DLL_FuRyukibi"}, {2, 1}, {17720, 17724}},
    {0x89280000u, {0x1EBC, 0x1ECC}, {"DLL_FuKyokotsu", "DLL_FuDokugan"}, {0, 2}, {17772, 17776}},
    {0x89180000u, {0x1E44, 0x1E54}, {"DLL_FuKyokotsu", "DLL_FuRyukibi"}, {0, 1}, {17800, 17804}},
};
constexpr uint32_t kFumaState = 17600, kFumaSub = 17604, kFumaObj = 17808;   // (the fields read; +17804 the last slot)
constexpr uint16_t kFumaEvery = 15, kFumaGiveUp = 180;   // (a search 4 times a second; alone after 3 s)
int fuma_kind(uint8_t* base, uint32_t name_ptr) {   // the kind of the image a DLL name pointer is in, -1: none
  uint32_t s = name_ptr & 0xFFFF0000u;
  for (int k = 0; k < 3; k++) {
    const FumaKind& f = kFuma[k];
    if (s != f.image && !clone_slot(s)) continue;
    bool ok = true;
    for (int i = 0; i < 2 && ok; i++) {
      size_t n = strlen(f.name[i]) + 1;
      ok = readable(base, s + f.rva[i], uint32_t(n)) && !memcmp(base + s + f.rva[i], f.name[i], n);
    }
    if (ok) return k;
  }
  return -1;
}
// a live partner of kind want's handle, 0: none
uint32_t fuma_find(uint8_t* base, uint32_t obj, int want) {
  ReadScope rs;   // (the walk checks thousands of addresses: one VirtualQuery per region, not per check)
  if (!handle_fn_ok(base) || !readable(base, kExeHandleTable, 4)) return 0;
  uint32_t mgr = REX_LOAD_U32(kExeHandleTable);
  if (!mgr || !readable(base, mgr + kHandleTableAt, 8)) return 0;
  uint32_t tab = REX_LOAD_U32(mgr + kHandleTableAt), end = REX_LOAD_U32(mgr + kHandleTableAt + 4);
  if (!tab || end <= tab) return 0;
  uint32_t n = (end - tab) / 16;
  if (n > kHandleEntries) n = kHandleEntries;
  if (!readable(base, tab, n * 16)) return 0;
  uint32_t me = REX_LOAD_U32(obj + kDllHandle), best = 0;
  uint8_t room = REX_LOAD_U8(obj + 545);
  float x = ld_f32(base, obj + 164), y = ld_f32(base, obj + 168);
  double best_d = 0;
  bool best_room = false;
  for (uint32_t i = 0; i < n; i++) {
    uint32_t h = REX_LOAD_U32(tab + i * 16);
    if (!h || h == 0xFFFFFFFFu || h == me || (h & 0xFFFFu) != i) continue;
    uint32_t st = table_obj(base, h);   // (live, as getObjectPos takes it)
    if (!st || !readable(base, st, 8) || REX_LOAD_U32(st) != kStandInVt || REX_LOAD_U32(st + 4) != h ||
        !readable(base, st + kStandInDll, 4))
      continue;
    uint32_t d = REX_LOAD_U32(st + kStandInDll);
    if (!d || !readable(base, d, kFumaObj) || REX_LOAD_U32(d + kDllHandle) != h || REX_LOAD_U8(d + 64)) continue;
    uint32_t np = REX_LOAD_U32(d + 56);
    int kind = fuma_kind(base, np);
    if (kind != want) continue;
    float px = ld_f32(base, d + 164), py = ld_f32(base, d + 168);
    double dd = std::isfinite(px) && std::isfinite(py) ? double(px - x) * (px - x) + double(py - y) * (py - y) : 1e30;
    bool same = REX_LOAD_U8(d + 545) == room;
    if (!best || (same && !best_room) || (same == best_room && dd < best_d)) {
      best = h;
      best_d = dd;
      best_room = same;
    }
  }
  return best;
}
struct FumaTry {
  uint32_t handle = 0, sub = 0;
  uint16_t thinks = 0;
};
std::unordered_map<uint32_t, FumaTry> g_fuma;
// after its own think: its setup still looking for a partner at the Fuma stage's point
void fuma_link(PPCContext& ctx, uint8_t* base, uint32_t obj) {
  if (!readable(base, obj, kFumaObj)) return;
  uint32_t sub = REX_LOAD_U32(obj + kFumaSub), handle = REX_LOAD_U32(obj + kDllHandle);
  if (REX_LOAD_U32(obj + kFumaState) != 0 || (sub != 2 && sub != 4)) {
    if (!g_fuma.empty()) g_fuma.erase(obj);
    return;
  }
  if (g_fuma.size() > 64 && !g_fuma.count(obj)) g_fuma.clear();
  FumaTry& t = g_fuma[obj];
  if (t.handle != handle || t.sub != sub) {   // (a new lookup)
    t = FumaTry();
    t.handle = handle;
    t.sub = sub;
  }
  if (t.thinks++ % kFumaEvery) return;
  const FumaKind& f = kFuma[HODAI_FUMA];
  int which = sub == 4 ? 1 : 0;
  if (uint32_t h = fuma_find(base, obj, f.want[which])) {
    Lib lib(ctx, base, obj);
    lib.link(h);
    REX_STORE_U32(obj + kFumaSub, sub + 1);
    g_fuma.erase(obj);
  } else if (t.thinks > kFumaGiveUp) {
    REX_STORE_U32(obj + f.slot[which], 0);
    REX_STORE_U32(obj + kFumaSub, sub + 2);
    g_fuma.erase(obj);
  }
}
#endif
#ifdef HODAI_PARTNER
// A partner its own code looks for by the partner's stock name (HODAI_PARTNER = enemyclone.PARTNER_LINK's kind). Kind
// 0, R. Hunchback in Igor mode (flags 16): its state 7 (+17600; 0x88892C98 in the stock image) asks once, on its first
// think there (then its latch byte +17616 is 1), for "DLL_FCfranc" (0x88881DE4) with the exe's findNamedAt (+17524)
// at its own x, y + 24 (the word 0x88881D04), itself (+17404) left out, the handle into +17692; found, it asks for the
// link (s293), and each think after it takes the linked object (s294) and goes on to state 8 (it rides The Creature).
// Not found, it stays in state 7 for good. A clone of The Creature carries a name of its own (customenemies.clone_image
// renames "DLL_FCfranc" in its image), which findNamedAt compares (strcmp with the stand-in's +48): only the stock
// module answers. After its own think, while it is still in state 7 past its own lookup and that lookup found nothing,
// the engine asks the same findNamedAt, at the same point and with the same exclusion, for each live Creature clone's
// own name (the first from the next think on, then every kPartnerEvery thinks; every kPartnerSlow after kPartnerSlowAt
// thinks without one). Found, it does what its own code does on a find (+17692 = the handle, s293); its own code takes
// the linked object in the next think. A Creature clone: a live stand-in of the handle table, not dying, whose DLL
// object's name pointer (+56) is in a clone slot where the stock image keeps its name (HODAI_PARTNER_NAME) and whose
// image holds the stock think's words there (code_sig, the lis halves masked: the clone is the stock image moved). The
// stock Creature is left to its own lookup (it asks once, as before). Only the calls its own code makes: findNamedAt
// (the exe's 0x8225ABA0, only when +17524 holds it, in a frame on the guest stack) and s293.
struct PartnerKind {
  uint32_t state, latch, found;   // its lookup's state (+17600 value), the latch byte, the handle it writes
  float dy;                       // the point: its own x, y + dy
};
constexpr PartnerKind kPartner[1] = {{7, 17616, 17692, 24.0f}};
constexpr uint32_t kPartnerState = 17600, kPartnerObj = 17696, kExeFindNamed = 0x8225ABA0, kDllFindNamed = 17524;
constexpr uint16_t kPartnerEvery = 15, kPartnerSlowAt = 600, kPartnerSlow = 120;   // (4 a second; after 10 s, every 2 s)
constexpr int kPartnerNames = 8;   // (the names asked in one search, at most)
// the image of a DLL name pointer is a clone of the partner: a clone slot, the name where the stock image has it, the
// stock think's words
bool partner_clone(uint8_t* base, uint32_t np) {
  constexpr uint32_t name_rva = HODAI_PARTNER_NAME - HODAI_PARTNER_IMAGE, think_rva = HODAI_PARTNER_THINK - HODAI_PARTNER_IMAGE;
  const uint32_t s = np - name_rva, a = s + think_rva;   // (another module's code: read, never called)
  return clone_slot(s) && readable(base, a, 4u * HODAI_PARTNER_N) && code_sig(base, a, HODAI_PARTNER_N) == HODAI_PARTNER_SIG;
}
// the distinct names of the live partner clones (their name pointers), at most kPartnerNames; n back
int partner_names(uint8_t* base, uint32_t obj, uint32_t* names) {
  if (!handle_fn_ok(base) || !readable(base, kExeHandleTable, 4)) return 0;
  uint32_t mgr = REX_LOAD_U32(kExeHandleTable);
  if (!mgr || !readable(base, mgr + kHandleTableAt, 8)) return 0;
  uint32_t tab = REX_LOAD_U32(mgr + kHandleTableAt), end = REX_LOAD_U32(mgr + kHandleTableAt + 4);
  if (!tab || end <= tab) return 0;
  uint32_t n = (end - tab) / 16;
  if (n > kHandleEntries) n = kHandleEntries;
  if (!readable(base, tab, n * 16)) return 0;
  const uint32_t me = REX_LOAD_U32(obj + kDllHandle);
  int got = 0;
  for (uint32_t i = 0; i < n && got < kPartnerNames; i++) {
    uint32_t h = REX_LOAD_U32(tab + i * 16);
    if (!h || h == 0xFFFFFFFFu || h == me || (h & 0xFFFFu) != i) continue;
    uint32_t st = table_obj(base, h);   // (live, as findNamedAt takes it)
    if (!st || !readable(base, st, 8) || REX_LOAD_U32(st) != kStandInVt || REX_LOAD_U32(st + 4) != h ||
        !readable(base, st + kStandInDll, 4))
      continue;
    uint32_t d = REX_LOAD_U32(st + kStandInDll);
    if (!d || !readable(base, d, kDllHandle + 4) || REX_LOAD_U32(d + kDllHandle) != h || REX_LOAD_U8(d + 64)) continue;
    uint32_t np = REX_LOAD_U32(d + 56);
    bool seen = false;
    for (int k = 0; k < got && !seen; k++) seen = names[k] == np;
    if (!seen && partner_clone(base, np)) names[got++] = np;
  }
  return got;
}
struct PartnerTry {
  uint32_t handle = 0, thinks = 0;
  bool own = false;   // (its own lookup found one: left to it)
};
std::unordered_map<uint32_t, PartnerTry> g_partner;
// after its own think: its lookup state, past its own lookup, which found nothing
void partner_link(PPCContext& ctx, uint8_t* base, uint32_t obj) {
  const PartnerKind& f = kPartner[HODAI_PARTNER];
  if (!readable(base, obj, kPartnerObj)) return;
  const uint32_t handle = REX_LOAD_U32(obj + kDllHandle);
  if (REX_LOAD_U32(obj + kPartnerState) != f.state || !REX_LOAD_U8(obj + f.latch)) {
    if (!g_partner.empty()) g_partner.erase(obj);
    return;
  }
  if (g_partner.size() > 64 && !g_partner.count(obj)) g_partner.clear();
  auto it = g_partner.find(obj);
  if (it == g_partner.end() || it->second.handle != handle) {   // (a new lookup: the think its own one was made in)
    PartnerTry t;
    t.handle = handle;
    const uint32_t h = REX_LOAD_U32(obj + f.found);
    t.own = h != 0 && h != 0xFFFFFFFFu;
    g_partner[obj] = t;
    return;   // (its own link, if any, is answered before the next think)
  }
  PartnerTry& t = it->second;
  if (t.own) return;
  const uint32_t every = t.thinks >= kPartnerSlowAt ? kPartnerSlow : kPartnerEvery;
  if (t.thinks++ % every) return;
  if (REX_LOAD_U32(obj + kDllFindNamed) != kExeFindNamed) return;
  Lib lib(ctx, base, obj);
  if (!lib.room()) return;
  uint32_t names[kPartnerNames];
  int n;
  {
    ReadScope rs;   // (the walk checks thousands of addresses: one VirtualQuery per region, not per check)
    n = partner_names(base, obj, names);
  }
  const float x = ld_f32(base, obj + 164), y = ld_f32(base, obj + 168) + f.dy;   // (fadds, as its own code)
  for (int k = 0; k < n; k++) {
    const uint32_t sp = lib.frame(), a = sp + kArgs;
    st_f32(base, a, x);
    st_f32(base, a + 4, y);
    REX_STORE_U32(a + 8, 0);
    auto r1 = ctx.r1;
    ctx.r1.u64 = sp;
    ctx.r3.u64 = names[k];
    ctx.r4.u64 = a;
    ctx.r5.u64 = handle;
    ctx.r6.u64 = a + 8;
    REX_CALL_INDIRECT_FUNC(kExeFindNamed);
    const bool hit = (ctx.r3.u32 & 0xFF) != 0;
    ctx.r1 = r1;
    const uint32_t h = REX_LOAD_U32(a + 8);
    if (!hit || h == 0 || h == 0xFFFFFFFFu) continue;
    REX_STORE_U32(obj + f.found, h);
    lib.link(h);   // (its own code takes it in the next think and leaves state 7; if not, asked again later)
    return;
  }
}
#endif
#if defined(HODAI_FUMA) || defined(HODAI_PARTNER)
#define HODAI_OWN_LINKS 1
// after its own think: the partners its own lookup can't find (the Fuma trio's, a partner's clone)
void own_links(PPCContext& ctx, uint8_t* base, uint32_t obj) {
#ifdef HODAI_FUMA
  fuma_link(ctx, base, obj);
#endif
#ifdef HODAI_PARTNER
  partner_link(ctx, base, obj);
#endif
}
#endif
inline bool k_ok(float k) { return std::isfinite(k) && k > 0 && k <= float(hodgame::kGravityKMax); }
// an entry's enemy and stand-in as the entry knows them (the DLL object still holds the handle; the stand-in, when one
// was found, is still that enemy's)
bool grav_live(uint8_t* base, uint32_t obj, const Grav& gv) {
  return gv.standin && readable(base, obj + kDllHandle, 4) && REX_LOAD_U32(obj + kDllHandle) == gv.handle &&
         standin_ok(base, gv.standin, obj, gv.handle);
}
// before an entry is dropped: the live stand-in's own value back when +232 still holds the engine's product
void forget_grav(uint8_t* base, uint32_t obj, const Grav& gv) {
  if (gv.set == 0 || !grav_live(base, obj, gv)) return;
  float cur = ld_f32(base, gv.standin + kStandInK);
  if (!memcmp(&cur, &gv.set, 4)) st_f32(base, gv.standin + kStandInK, gv.own);
}
void prune_grav(uint8_t* base) {   // (never grows without end: the dead entries first, all only if that is not enough)
  ReadScope rs;   // (up to 4096 entries checked in one think: one VirtualQuery per region, not per check)
  for (auto it = g_grav.begin(); it != g_grav.end();) it = grav_live(base, it->first, it->second) ? std::next(it) : g_grav.erase(it);
  if (g_grav.size() > 4096) {
    for (auto& kv : g_grav) forget_grav(base, kv.first, kv.second);
    g_grav.clear();
  }
}
void apply_gravity(PPCContext& ctx, uint8_t* base, uint32_t obj) {   // (ctx: kept for the think's call; unused)
  (void)ctx;
  ReadScope rs;   // (about 10 checks each think, all in a few regions; it reads and writes only, no game code runs)
  float g = area_gravity(base);
  if (g == 0 || !readable(base, obj + kDllHandle, 4)) return;
  uint32_t handle = REX_LOAD_U32(obj + kDllHandle);
  if (g_grav.size() > 4096 && !g_grav.count(obj)) prune_grav(base);
  Grav& gv = g_grav[obj];
  if (!gv.tried || gv.handle != handle) {   // (a new enemy at this address)
    gv = Grav();
    gv.handle = handle;
    gv.tried = true;
  }
  if (!gv.standin) {   // (its stand-in: now, then again every kStandInRetry thinks until one answers)
    if (gv.wait) {
      gv.wait--;
      return;
    }
    gv.standin = find_standin(base, obj, handle);
    gv.set = 0;
    if (!gv.standin) {
      gv.wait = kStandInRetry - 1;
      return;
    }
  }
  if (!standin_ok(base, gv.standin, obj, handle)) {   // (all of it again each think: entry, live bit, stand-in)
    gv.standin = 0;
    gv.set = 0;
    return;
  }
  float cur = ld_f32(base, gv.standin + kStandInK);
  if (!k_ok(cur)) return;
  if (gv.set == 0) {   // (a fresh entry: its own value is what +232 holds, unless that is exactly 1.0 x k)
    gv.own = memcmp(&cur, &g, 4) ? cur : 1.0f;
  } else if (memcmp(&cur, &gv.set, 4)) {
    gv.own = cur;   // (another value written there by someone else: its own now)
  }
  float want = gv.own * g;
  if (!k_ok(want)) return;
  if (memcmp(&cur, &want, 4)) st_f32(base, gv.standin + kStandInK, want);
  gv.set = want;
}
// the gravity scale the game applies to this enemy: its stand-in's +232 when the engine found it (believed as
// hodgame::gravity_k), else the base constructor's 1 (no stand-in code writes it)
double standin_k(uint8_t* base, uint32_t obj) {
  auto it = g_grav.find(obj);
  if (it == g_grav.end() || !it->second.standin || !it->second.set) return 1.0;
  return hodgame::gravity_k(ld_f32(base, it->second.standin + kStandInK));
}

#ifdef HODAI_ROOM_X
// Fixed stage x in the base's own AI, made relative to the clone's room (HODAI_ROOM_X = enemyclone.ROOM_X's kind,
// HODAI_ROOM_X_IMAGE = the clone's image base; docs/research/BOSS_STAGE_DEPENDENCIES.md §6). Kind 0, Ryukotsuki
// (DLL_Ryukotsu), stock room 11 of the Fuma stage (stage00_11, x 3664-4288) [code, 2026-12-06]: form 1 0x8BF13138 puts
// him at x = 3724 + n x 62.29 when he vanishes (and 4160, the last spot, unread); form 3 0x8BF14140 picks its moves by
// x < 4055; its steps 0x8BF14800 turn back outside 3880-4170; its sword rain 0x8BF15210 drops a sword only at x 3710-4180.
// Nothing else reads these words. For the length of this clone's think they hold the value mapped to the room at its
// position (hodgame::room_x_word, the table hodgame::kRoomX: the spots shifted by the rooms' centres' difference, the
// bands and the pick scaled to the same share of the room; 2026-12-09, B-em-ryukotsu-room-x-rain-no-rocks), then the
// stock value again: one image serves every placement of the clone, each in its own room, and a clone in his stock room
// reads the stock values. No room, or a word that does not hold its stock value or can't be written: nothing changes.
using hodgame::RoomXKind;
using hodgame::kRoomX;
int g_roomx_ok = -1;   // -1 not checked yet, 0 off, 1 the words hold their stock values and can be written
bool roomx_ok(uint8_t* base) {
  if (g_roomx_ok >= 0) return g_roomx_ok > 0;
  g_roomx_ok = 0;
  const RoomXKind& k = kRoomX[HODAI_ROOM_X];
  for (int i = 0; i < k.n; i++) {
    const uint32_t a = HODAI_ROOM_X_IMAGE + k.rva[i];
    if (!readable(base, a, 4) || ld_f32(base, a) != k.stock[i]) return false;
    HodaiMbi m;
    if (!VirtualQuery(base + a, &m, sizeof m)) return false;
    if (!(m.Protect & (0x04 | 0x08 | 0x40 | 0x80))) {   // (PAGE_READWRITE, _WRITECOPY, _EXECUTE_READWRITE, _WRITECOPY)
      unsigned long old = 0;   // (its own image's page, made writable once and kept so: guest code never runs from it)
      if (!VirtualProtect(base + (a & ~0xFFFu), 0x1000, 0x04, &old)) return false;
    }
  }
  g_roomx_ok = 1;
  return true;
}
struct RoomXScope {   // the mapped words for one think; the stock ones back when it ends
  uint8_t* base = nullptr;
  RoomXScope(uint8_t* b, uint32_t obj) {
    ReadScope rs;   // (every think: one VirtualQuery per region, not per check)
    if (!obj || !readable(b, obj + 164, 8) || !roomx_ok(b)) return;
    const float x = ld_f32(b, obj + 164), y = ld_f32(b, obj + 168);
    float l, r;   // (its feet may sit on the floor's row: the cell just above first)
    if (!roomx_row(b, x, y - 8.0f, &l, &r) && !roomx_row(b, x, y - 32.0f, &l, &r) && !roomx_row(b, x, y, &l, &r)) return;
    const RoomXKind& k = kRoomX[HODAI_ROOM_X];
    if (l == k.room_l && r == k.room_r) return;   // (its stock room: the stock values are right)
    for (int i = 0; i < k.n; i++) st_f32(b, HODAI_ROOM_X_IMAGE + k.rva[i], hodgame::room_x_kind_word(k, i, l, r));
    base = b;
  }
  ~RoomXScope() {
    if (!base) return;
    const RoomXKind& k = kRoomX[HODAI_ROOM_X];
    for (int i = 0; i < k.n; i++) st_f32(base, HODAI_ROOM_X_IMAGE + k.rva[i], k.stock[i]);
  }
  RoomXScope(const RoomXScope&) = delete;
  RoomXScope& operator=(const RoomXScope&) = delete;
};
#endif

}  // namespace

#ifndef HODAI_START_HIDDEN
#define HODAI_START_HIDDEN 0
#endif
// "Only my AI": its own think would have shown it (a zombie rises from the floor, showing part 0 and turning its touch
// box on): part 0 only, since other parts are effects its own code shows when needed (the zombie's death burst).
// Dracula: the parts of his form now, the ones his turn function flips (forms 0 / 1: parts 1 and 2, his body there; 2:
// part 0; 4: all three), as his own think shows in the game (mode 1 read 2026-12-05: forms 0 and 1 show parts 1 and 2,
// part 0 stays hidden). Part 0 alone showed another body, which his turns never flip. Then the touch box on.
uint32_t start_parts(uint8_t* base, uint32_t obj) {   // (the parts show_start shows, a mask)
  uint32_t show = 1u;
#ifdef HODAI_TURN
  if (HODAI_TURN_KIND == 2 && dracula_parts(base, obj)) show = dracula_parts(base, obj);   // (a form his turn knows;
#endif                                                                                     // else part 0)
  (void)base; (void)obj;
  return show;
}
void show_start(Lib& lib, uint8_t* base, uint32_t obj, Enemy& e) {
  const uint32_t show = start_parts(base, obj);
  for (int i = 0; i < 3; i++) {
    if (!(show & (1u << i))) continue;
    uint32_t p = part_addr(base, obj, i);
    if (!p) continue;
    lib.visible(i, true);   // s187
    lib.scale(i, 1.0f);     // s192 (x and y)
    st_f32(base, p + 16, 1.0f);   // (0 -> 1 at the end of rising: maybe alpha; no library setter, the zombie stores it)
  }
  REX_STORE_U8(obj + 17480, 0);   // (the touch box on: no library setter, see attack)
  e.box_touched = true;
}

#if defined(HODAI_WIDE_SPOT) || defined(HODAI_WIDE_MOVE)
// Wide stages (B-online-wide-map-host-points, enemyclone.WIDE_POINTS, ONLINE_SYNC_AND_DESYNC.md §1.7.1): the base's own
// code unpacks the host's points (u16 tenths), so past 6553.6 px they come out wrapped; the clone's copy of that code
// is overridden here (a strong definition of the generated weak sub_X, as HODAI_THINK) to unwrap each point to the
// period nearest its own position (+164/+168 before the call). A stage no longer than 6553.6 px on either axis: nothing
// changes (hodgame::wide_unwrap). The official DLC bosses keep the wrap (their module code is not ours to change).
namespace {
// The period counts of the stage's axes (the map header's cells * 16, as the cell query reads it); false: no stage
// or nothing to unwrap
bool wide_axes(uint8_t* base, int* kx, int* ky) {
  const uint32_t st = readable(base, kExeStageVar, 4) ? REX_LOAD_U32(kExeStageVar) : 0;
  if (!st || !readable(base, st + 0x10, 4)) return false;
  const uint32_t hdr = REX_LOAD_U32(st + 0x10);
  if (!hdr || !readable(base, hdr + 4, 4)) return false;
  const int w = REX_LOAD_U8(hdr + 4) << 8 | REX_LOAD_U8(hdr + 5), h = REX_LOAD_U8(hdr + 6) << 8 | REX_LOAD_U8(hdr + 7);
  *kx = hodgame::wide_max_k(w * 16.0), *ky = hodgame::wide_max_k(h * 16.0);
  return *kx > 0 || *ky > 0;
}
}  // namespace
#endif

#ifdef HODAI_WIDE_SPOT
// The Grim Reaper (DLL_FCdeath 0x88393018, its sickle's shot request): r3 the object, r4 the spot its sickle fire
// (0x88392C98) unpacked from its queue (x the high word, y the low one, float bits). Every machine queues the packed
// spot (the host its own draw too), so this mends the host's and an offline play's sickles as well as a guest's.
extern "C" void HODAI_WIDE_SPOT_IMP(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void HODAI_WIDE_SPOT(PPCContext& __restrict ctx, uint8_t* base) {
  int kx = 0, ky = 0;
  const uint32_t obj = ctx.r3.u32;
  if (obj && wide_axes(base, &kx, &ky))
    ctx.r4.u64 = hodgame::wide_pair(ctx.r4.u64, ld_f32(base, obj + 164), ld_f32(base, obj + 168), kx, ky);
  return HODAI_WIDE_SPOT_IMP(ctx, base);
}
#endif

#ifdef HODAI_WIDE_MOVE
// A function that writes an unpacked point to HODAI_WIDE_MOVE_AT (x) / + 4 (y): the Grim Reaper's decide state
// (DLL_FCdeath 0x883923E8: a guest's received hop target, +17768, where his pause puts him) or Decapiclops's wait state
// (DLL_FuDokugan 0x89192C68: a received move's target, +17896, and his host's own through its send 0x89193070). After
// (the guest-only hops of the Phantom Bat, Queen Medusa, Mummy Man, Hunchback, The Creature and Ryukotsuki work the same:
// enemyclone.WIDE_POINTS lists each function and its target field.)
// the call each of the two it changed is unwrapped (left alone otherwise, so a point is unwrapped once, the call it
// arrived in; a point the host drew itself is near the boss already and stays as it is). Nothing else in those calls
// reads the point after it is unpacked, except the Reaper's ease flag +17782 (distance >= 8 px): a wrapped point sets
// it to ease where a true one within 8 px would not, so the pause eases those few px instead (harmless).
extern "C" void HODAI_WIDE_MOVE_IMP(PPCContext& __restrict ctx, uint8_t* base);
extern "C" void HODAI_WIDE_MOVE(PPCContext& __restrict ctx, uint8_t* base) {
  const uint32_t obj = ctx.r3.u32;
  if (!obj) return HODAI_WIDE_MOVE_IMP(ctx, base);
  const uint32_t at = obj + HODAI_WIDE_MOVE_AT;
  const uint32_t bx = REX_LOAD_U32(at), by = REX_LOAD_U32(at + 4);
  const double rx = ld_f32(base, obj + 164), ry = ld_f32(base, obj + 168);
  HODAI_WIDE_MOVE_IMP(ctx, base);
  const uint32_t ax = REX_LOAD_U32(at), ay = REX_LOAD_U32(at + 4);
  int kx = 0, ky = 0;
  if ((ax == bx && ay == by) || !wide_axes(base, &kx, &ky)) return;
  float v;
  if (hodgame::wide_written(bx, ax, rx, kx, &v)) st_f32(base, at, v);
  if (hodgame::wide_written(by, ay, ry, ky, &v)) st_f32(base, at + 4, v);
}
#endif

extern "C" void HODAI_THINK(PPCContext& __restrict ctx, uint8_t* base) {
#ifdef HODAI_ROOM_X
  RoomXScope room_x(base, ctx.r3.u32);   // (its stage x words follow its own room for this think, every mode)
#endif
  refresh_program(base, false);
  apply_gravity(ctx, base, ctx.r3.u32);   // (its own gravity, with or without an AI; reads only, no call)
  own_sounds_think(ctx, base, ctx.r3.u32);   // (its own sounds' bank, once a stage; its context put back)
#ifdef HODAI_MADE_BOSS
  {   // a clone made a boss (its s12 getter answers 1): the boss events its base's own code never sends. Boss start
      // (+62: boss music; the stand-in latches it, so it may stay set) once a player is in its room, as Legion's
      // pre-think does (+544 target room == +545 own room); on death (+64) the defeat bytes, as R. The Count's defeat
      // does: +63 (the boss music fades) and +65 (-> exe +467 on the next pull: the stage clear when it is the boss)
    uint32_t me = ctx.r3.u32;
    if (REX_LOAD_U8(me + 64)) {
      // (several bosses, e.g. the Fuma trio's boss form: the level's "Must be beaten" placements and the proxy's
      // boss_rules hold the stage clear until all of them are beaten, MULTI_BOSS.md)
      REX_STORE_U8(me + 63, 1);
      REX_STORE_U8(me + 65, 1);
    } else if (REX_LOAD_U8(me + 544) == REX_LOAD_U8(me + 545)) {
      REX_STORE_U8(me + 62, 1);
    }
  }
#endif
  if (!g_program.ok) {   // (no AI of its own: the enemy's own think)
#ifdef HODAI_OWN_LINKS
    PPCContext own = ctx;
    HODAI_THINK_IMP(ctx, base);
    restore(ctx, own);
    own_links(ctx, base, own.r3.u32);   // (its partners, where its own lookup fails)
    restore(ctx, own);
    return;
#else
    return HODAI_THINK_IMP(ctx, base);
#endif
  }
  uint32_t obj = ctx.r3.u32;
  double dt = ctx.f1.f64;
  PPCContext saved = ctx;
  bool own_ran = false;
  {   // the answer to the engine's cell code question, and the enemy's own probe state back, before its own think; and
      // (mode 1) the speed the box check held at 0 last frame
    auto it = g_enemies.find(obj);
    if (it != g_enemies.end()) {
      Enemy& en = it->second;
      bool same = en.handle == REX_LOAD_U32(obj + 17404);   // (else another enemy at this address now: its own)
      if (en.cell_asked) {
        if (same) {
          Lib lib(ctx, base, obj);   // (the answer byte back through s44)
          take_cell(lib, en);
          restore(ctx, saved);
        } else {
          en.cell_asked = false;
        }
      }
      if (en.own_held) {
        if (same) {
          Lib lib(ctx, base, obj);
          lib.velocity(en.own_vx, en.own_vy);
          restore(ctx, saved);   // (its own think below reads r3 and f1)
        }
        en.own_held = false;
      }
    }
  }
  if (g_program.mode == MODE_EXTEND) {
    HODAI_THINK_IMP(ctx, base);
    restore(ctx, saved);
#ifdef HODAI_OWN_LINKS
    own_links(ctx, base, obj);   // (its partners, where its own lookup fails)
    restore(ctx, saved);
#endif
    own_ran = true;
  }
  if (REX_LOAD_U8(obj + 64)) {   // dying: the AI rests
    auto it = g_enemies.find(obj);
    if (it != g_enemies.end()) {   // (no box for a corpse: the box check stops; its question's answer was taken and
      Enemy& en = it->second;      // the probe given back above)
      en.lift = en.lifts = en.lift_dir = en.lift_wait = 0;
      en.lift_q = -1;
      en.cell_direct = en.cell_mailbox = false;
      en.jump_h = 0;
    }
    Lib lib(ctx, base, obj);   // (the speeds through s123; the context is put back before its own think reads it)
    if (g_program.mode == MODE_EXTEND && it != g_enemies.end() && it->second.move >= 0) {   // (the AI moved it: stop)
      // (vy too when there is no collision, or a flyer the game doesn't pull down: nothing would stop it falling or
      // rising)
      bool vy0 = !it->second.physics || (!base_box() && !REX_LOAD_U8(obj + 553));
      lib.velocity(0.0, vy0 ? 0.0 : ld_f32(base, obj + 176));
      it->second.move = -1;
    }
    if (g_program.mode == MODE_REPLACE) {
      // its own think plays the death (animation, hiding); the body must not keep sliding on the AI's last speed
      bool vy0 = false;
      if (it != g_enemies.end() && it->second.move >= 0) {   // (the AI's last up/down speed, once: a fall its own
        vy0 = !it->second.physics || (!base_box() && !REX_LOAD_U8(obj + 553));   // death plays afterwards is its own)
        it->second.move = -1;
      }
      lib.velocity(0.0, vy0 ? 0.0 : ld_f32(base, obj + 176));
      restore(ctx, saved);
      HODAI_THINK_IMP(ctx, base);
      restore(ctx, saved);
    }
    // no box the engine turned on stays on a corpse: in mode 2 (the engine owns the box) every dying frame; in mode 1
    // once, when an attack was going on (afterwards the enemy's own death code decides)
    if (it != g_enemies.end() && ((g_program.mode == MODE_REPLACE && it->second.box_touched) || it->second.attack_left > 0)) {
      it->second.attack_left = 0;
      it->second.box_before = -1;
      REX_STORE_U8(obj + 17480, 1);
    }
    if (it != g_enemies.end()) {
      it->second.started = false;   // (if it is revived in place, it starts again)
      it->second.own_n = -1;        // (an own state ends with it: his death's state 11 runs above, by his own think)
      it->second.own_grav = -1;     // (the gravity stays as his death leaves it; a revive gives back start_gravity)
    }
    restore(ctx, saved);
    return;
  }
  uint32_t handle = REX_LOAD_U32(obj + 17404);
  auto found = g_enemies.find(obj);
  if (found == g_enemies.end() || !found->second.started || found->second.handle != handle) {
    refresh_program(base, true);   // (a new enemy: the level may have brought another AI)
    if (!g_program.ok) {
      if (!own_ran) {   // (extend mode ran it above already)
        HODAI_THINK_IMP(ctx, base);
        restore(ctx, saved);
#ifdef HODAI_OWN_LINKS
        own_links(ctx, base, obj);
#endif
      }
      restore(ctx, saved);
      return;
    }
  }
  Enemy& e = g_enemies[obj];
  if (!e.started || e.handle != handle) {   // a new enemy at this address (or one revived in place: same handle)
    bool revived = e.started == false && e.handle == handle && e.start_gravity >= 0;
    bool old_physics = e.physics, old_box = e.box;
    int start_gravity = e.start_gravity;
    e = Enemy();
    e.physics = has_collision();
    e.box = base_box();
    Lib lib(ctx, base, obj);   // (s75 / s163 / s187 / s192; the context is put back at the end of the think)
    if (revived && old_physics != e.physics) {   // (its collision back as its base has it: the AI had changed it)
      if (old_physics) lib.collision_off();          // a flyer the AI had given walls
      else REX_STORE_U8(obj + HODAI_BASE_BOX, 1);    // a walker the AI had taken them from (Dracula: his feet point;
                                                     // a request byte: the library has no setter, bases store it)
    } else if (revived && old_box && !e.box) {
      e.box = true;   // (Dracula with the engine's box keeps it: "off" and his own point cannot both be sent in a frame)
    }
    if (revived) lib.gravity(uint8_t(start_gravity));   // (and its gravity: its death or the AI turned it off)
    e.start_gravity = revived ? start_gravity : REX_LOAD_U8(obj + 553);
    e.started = true;
    e.handle = handle;
    {   // (its seed: its handle and this play's numbers, or HOD_AI_SEED's; online the same on every machine, its handle
        // and the host's stage seed, or its handle's alone while that seed is not here. Online: +17418, the exe's online
        // test 8243F6D0 the stand-in gives the module at init and again through s86, the byte the module's own host/guest
        // split reads (own_guest); AI_ENGINE_SHARED_RULES.md §1)
      const hodai::SeedSwitch& sw = seed_switch();
      int net = hodai::SEED_OFFLINE;
      uint32_t stage = 0;
      if (REX_LOAD_U8(obj + 17418)) {
        net = hodai::SEED_ONLINE_WAIT;
        const uint32_t lobby = REX_LOAD_U32(hodai::kGameState + hodai::kGameLobby);
        if (lobby && readable(base, lobby, hodai::kLobbySeed + 4) && REX_LOAD_U8(lobby + hodai::kLobbySeeded)) {
          net = hodai::SEED_ONLINE;
          stage = REX_LOAD_U32(lobby + hodai::kLobbySeed);
        }
      }
      e.rng = sw.seed(handle, !sw.fixed() && net == hodai::SEED_OFFLINE && lib.room() ? game_rand(ctx, base, obj, lib.frame()) : 0,
                      net, stage);
    }
    e.home_x = ld_f32(base, obj + 164);
    e.home_y = ld_f32(base, obj + 168);
    e.side = facing(base, obj, e);   // (the AI's side from its body at the start: Enemy::side)
    hodai::start(g_program.prg, e.vm);
    // (HP +488/+492 and the target handle +17596 arrive before think: the think phase's push mask +17576 stays -1,
    // "everything", from the base constructor in the bases seen; the masks also choose what is pulled back, so the
    // engine leaves them alone)
    if (g_program.mode == MODE_REPLACE) {
      // shown with its touch box on (show_start), or, for a base its own code keeps hidden until the fight starts
      // (HODAI_START_HIDDEN), left hidden: shown the first frame a player is in its room, unless the AI has shown,
      // hidden or faded it by then (its intro)
      if (HODAI_START_HIDDEN) {
        // (as show_start but its parts left hidden: scale 1, +16 1.0 and the touch box on, which counts only on a shown
        // part; so a later `show` needs nothing more, and `harmless on / off` keeps "on" as the value to go back to)
        show_start(lib, base, obj, e);
        for (int i = 0; i < 3; i++)
          if (part_addr(base, obj, i)) lib.visible(i, false);
        e.hidden_start = true;
      }
      else show_start(lib, base, obj, e);
#ifdef HODAI_TURN
      if (HODAI_TURN_KIND == 2) {   // (his head in its fight pose: dracula_frame)
        if (uint32_t p2 = part_addr(base, obj, 2)) {
          st_f32(base, p2 + 64, 0.0f);
          st_f32(base, p2 + 68, kDraculaHeadY);
        }
      }
#endif
      // it falls like a walker unless the AI says "gravity off" (its own think would have turned gravity on, or keeps
      // it walking on the floor: the Mummy, the Creature, the Warg and Slogra never turn the game's gravity on)
      if (has_collision()) lib.gravity(base_box() ? 1 : 0);   // (Dracula: his Init turns it on, he would sink)
#if HODAI_OWN_STATE
      // per kind (AI_ENGINE_SHARED_RULES.md §8): R. The Count's and Chimyriad's room measures, which their skipped
      // thinks never ran, run now by the engine with the AI waiting; R. Queen Medusa parked
      own_replace_start(lib, base, obj, e);
#endif
    }
  }
#ifdef HODAI_PART_BREAK
  // only my AI: its own think, which breaks off the parts the game marked broken (the falling bodies, the core
  // opening), does not run, so the engine calls that part of it, as its think does, before the AI
  if (g_program.mode == MODE_REPLACE && break_ok(base)) {
    Lib lib(ctx, base, obj);
    if (lib.room()) {
      for (int i = 0; i < HODAI_PARTS; i++) {
        lib.call(HODAI_PART_BREAK, uint64_t(i));
        restore(ctx, saved);
      }
    }
  }
#endif
  // (its home room: +545 at its first think in a room; 0 is outside any room. +545 arrives before think, push mask 2)
  if (!e.home_room) e.home_room = REX_LOAD_U8(obj + 545);
  GameHost h(ctx, base, obj, e);
  if (e.own_n < 0) h.lift_step();   // (a "walls on" waiting for its box; paused while an own state runs)
  {   // (format 2: `hit`, its HP fell since its last think; `frame_time`)
    double hp = ld_f32(base, obj + 488);
    e.hit = e.hp_last >= 0 && std::isfinite(hp) && hp < e.hp_last;
    if (std::isfinite(hp)) e.hp_last = hp;
    e.dt = dt > 0 && dt < 1 ? dt : 1.0 / 60;
  }
  if (!(e.own_n >= 0 && e.own_auto)) hodai::step(g_program.prg, e.vm, h);   // (the engine's own room measure: it waits)
#if HODAI_OWN_STATE
  if (g_program.mode == MODE_REPLACE && e.own_n >= 0) {   // an own state: its own think runs it (see own_start)
    const int limit = own_limit(e);   // (own_stopped, own_limit, the gate: per kind, above)
    bool done = own_stopped(base, obj, e);
    if (!done && e.own_frames < limit) {
      const int gate = own_gate_begin(base, obj);
      restore(ctx, saved);
      HODAI_THINK_IMP(ctx, base);
      restore(ctx, saved);
      own_gate_end(base, obj, gate);
      e.own_frames++;
      done = own_stopped(base, obj, e);
    }
    if (done || e.own_frames >= limit) {
      Lib lib(ctx, base, obj);
      own_end(lib, base, obj, e, !done);
    }
    restore(ctx, saved);
    return;
  }
#endif
  if (g_program.mode == MODE_REPLACE && e.hidden_start) {   // (HODAI_START_HIDDEN: see the replace start)
    if (e.look_owned) {
      e.hidden_start = false;
    } else if (REX_LOAD_U8(obj + 544) && REX_LOAD_U8(obj + 544) == REX_LOAD_U8(obj + 545)) {
      // (only its parts shown: the replace start already set their scale, +16 and the touch box, and the AI may have
      // changed them since, `harmless on` or `scale`, which a second show_start would undo)
      Lib lib(ctx, base, obj);
      const uint32_t show = start_parts(base, obj);
      for (int i = 0; i < 3; i++)
        if ((show & (1u << i)) && part_addr(base, obj, i)) lib.visible(i, true);
      e.hidden_start = false;
    }
  }
#ifdef HODAI_TURN
  if (g_program.mode == MODE_REPLACE) dracula_frame(base, obj);
#endif
  h.apply(dt > 0 && dt < 1 ? dt : 1.0 / 60);
  // the wall and floor probes: the exe's queries asked by the engine itself (GameHost::wall_ahead / ledge_ahead);
  // without them (or without room on the guest stack for the calls this think) the mailbox, the engine's when it runs
  // alone or once the AI has taken over the movement (with its own AI moving it, its own probes stay, and wall_ahead /
  // ledge_ahead read what its own code asked). Written after the AI ran, for the next frame: a turn this frame through
  // the base's own turn function (which places its own floor probe) is followed by the engine's probes for the new side
  if ((g_program.mode == MODE_REPLACE || e.move >= 0) && !h.queries()) probes(ctx, base, obj, e);
  restore(ctx, saved);
}
