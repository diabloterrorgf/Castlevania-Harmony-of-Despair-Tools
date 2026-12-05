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
  // the side the AI chose last (+1 right, -1 left; 0 none yet: set at its start from its body). The facing where a
  // turn shows nothing (turn_shows: a base whose own code never turns its body, or one with no parts such as Legion):
  // patrol, forward, shots and the probes go by it, so patrol does not turn back and forth at a wall it cannot turn at
  int side = 0;
  bool side_kept = false;        // the engine stored the turn function's side float itself (the fallback turn)
  uint32_t rng = 1;
  bool started = false;
};
std::unordered_map<uint32_t, Enemy> g_enemies;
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

// The cell code probe for the engine: offset from the position (+620/+624), on (+629); the exe answers the collision
// byte of that cell at +628 before the next think (out of the level: 3). The enemy's own probe state is kept the first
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
      case 13: {
        uint32_t p = part_addr(base, obj, 0);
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
  // the box check (see kQuestions): the question q asked now, through the cell code probe
  void ask(int q) {
    Question c = question(q, e.push);
    e.lift_q = q;
    ask_cell(base, obj, e, float(c.dx), float(c.dy));
  }
  void start_check() {   // a whole check from the first question (a "walls on", a retry, after an 8 px move)
    e.head_solid = e.head_deep = false;
    e.head_push = e.feet_push = e.push = 0;
    ask(0);
  }
  void stop_lift() {   // no more waiting: the box came, "walls off", dying (a question still out goes back)
    e.lift = e.lifts = e.lift_dir = e.lift_wait = 0;
    e.lift_q = -1;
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
    uint32_t p = part_addr(base, obj, 0);
    if (!p || n < 0) return;
    // the library's SetAnim s199 on part 0, with the part's own mode (+43) and speed (+84) passed back in
    lib.anim(0, uint32_t(n), REX_LOAD_U8(p + 43), ld_f32(base, p + 84));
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
    // highest and the lowest wall point, as on base-game clones)
    hodgame::Points p = body();
    double ox = 0, lo = p.wy[0], hi = p.wy[0];
    for (uint32_t k = 0; k < p.nw; k++) {
      ox = p.wx[k] > ox ? p.wx[k] : ox;
      lo = p.wy[k] < lo ? p.wy[k] : lo;
      hi = p.wy[k] > hi ? p.wy[k] : hi;
    }
    putf(0, float(x() + dir * ox)); putf(4, float(y() + (lo + hi) / 2));
    putf(8, float(clampv(dir * speed * 60 * std::cos(a)))); putf(12, float(clampv(-speed * 60 * std::sin(a))));
    put32(16, uint32_t(type)); put32(20, uint32_t(id));
    put32(24, dir < 0 ? 1 : 0);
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
    uint32_t b = REX_LOAD_U32(obj + 460), en = REX_LOAD_U32(obj + 464), cap = REX_LOAD_U32(obj + 468);
    if (b && en >= b && en - b >= kMaxQueuedShots * 60u) return;
    if (lib.push_effect(req)) return;
    if (!b || en + 60 > cap) {   // grow through the exe's allocator (as the library's vectors do)
      if (!room()) return;       // (no room on the guest stack for the allocator's calls: no shot this time)
      uint32_t used = b ? en - b : 0, n = (b ? (cap - b) / 60 : 0) * 2;
      if (n < 4) n = 4;
      PPCContext saved = ctx;
      ctx.r3.u64 = n * 60;
      REX_CALL_INDIRECT_FUNC(kExeAllocate);
      uint32_t nb = ctx.r3.u32;
      restore(ctx, saved);
      if (!nb) return;
      if (used) memmove(base + nb, base + b, used);
      if (b) {
        ctx.r3.u64 = b;
        REX_CALL_INDIRECT_FUNC(kExeFree);
        restore(ctx, saved);
      }
      b = nb; en = nb + used; cap = nb + n * 60;
      REX_STORE_U32(obj + 460, b); REX_STORE_U32(obj + 468, cap);
    }
    memcpy(base + en, req, 60);
    REX_STORE_U32(obj + 464, en + 60);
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
  // part setters' stores on part 0 (colour +12, offset +64 / +68, rotation +80; visible s187, scale s192), the speed
  // through s123, the position through s122; and the exe's functions (fmt2_calls) on the guest stack's room
  double ext(int id, const double* a, int n) override {
    double a0 = n > 0 ? a[0] : 0, a1 = n > 1 ? a[1] : 0, a2 = n > 2 ? a[2] : 0;
    uint32_t p0 = part_addr(base, obj, 0);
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
      case 6: return double(REX_LOAD_U8(obj + (a0 == 1 ? 544 : a0 == 2 ? 543 : 545)));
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
      case 32:
        e.move = 8;
        e.vel_x = std::isfinite(a0) ? a0 : 0;
        e.vel_y = std::isfinite(a1) ? a1 : 0;
        return 0;
      case 33:   // offset: part 0's drawn offset (+64 / +68, s191's pair)
        if (p0 && std::isfinite(a0) && std::isfinite(a1)) {
          st_f32(base, p0 + 64, float(std::fmax(-4096.0, std::fmin(4096.0, a0))));
          st_f32(base, p0 + 68, float(std::fmax(-4096.0, std::fmin(4096.0, a1))));
        }
        return 0;
      case 34:   // opacity: part 0's colour's alpha byte (+12 RGBA, s189's store)
        if (p0 && std::isfinite(a0)) REX_STORE_U8(p0 + 15, uint8_t(std::fmax(0.0, std::fmin(100.0, a0)) * 2.55 + 0.5));
        return 0;
      case 35:   // rotate: part 0's rotation +80 (radians, s195's store)
        if (p0 && std::isfinite(a0)) st_f32(base, p0 + 80, float(std::fmod(a0, 360.0) * hodai::kDeg));
        return 0;
      case 36:
        if (p0 && std::isfinite(a0)) lib.scale(0, float(std::fmax(0.0, std::fmin(16.0, a0))));
        return 0;
      case 37:
        if (p0) lib.visible(0, a0 != 0);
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
constexpr uint32_t kCloneFirst = 0x86000000u, kCloneLast = 0x87F00000u, kCloneSlot = 0x100000u;   // (enemyclone.SLOT_*)
constexpr uint16_t kFumaEvery = 15, kFumaGiveUp = 180;   // (a search 4 times a second; alone after 3 s)
int fuma_kind(uint8_t* base, uint32_t name_ptr) {   // the kind of the image a DLL name pointer is in, -1: none
  uint32_t s = name_ptr & 0xFFFF0000u;
  for (int k = 0; k < 3; k++) {
    const FumaKind& f = kFuma[k];
    if (s != f.image && !(s >= kCloneFirst && s <= kCloneLast && (s - kCloneFirst) % kCloneSlot == 0)) continue;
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

}  // namespace

extern "C" void HODAI_THINK(PPCContext& __restrict ctx, uint8_t* base) {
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
#ifdef HODAI_FUMA
    PPCContext own = ctx;
    HODAI_THINK_IMP(ctx, base);
    restore(ctx, own);
    fuma_link(ctx, base, own.r3.u32);   // (its partners, where its own lookup fails)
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
#ifdef HODAI_FUMA
    fuma_link(ctx, base, obj);   // (its partners, where its own lookup fails)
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
    if (it != g_enemies.end()) it->second.started = false;   // (if it is revived in place, it starts again)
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
#ifdef HODAI_FUMA
        fuma_link(ctx, base, obj);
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
    e.rng = handle * 2654435761u + 1;
    e.home_x = ld_f32(base, obj + 164);
    e.home_y = ld_f32(base, obj + 168);
    e.side = facing(base, obj, e);   // (the AI's side from its body at the start: Enemy::side)
    hodai::start(g_program.prg, e.vm);
    // (HP +488/+492 and the target handle +17596 arrive before think: the think phase's push mask +17576 stays -1,
    // "everything", from the base constructor in the bases seen; the masks also choose what is pulled back, so the
    // engine leaves them alone)
    if (g_program.mode == MODE_REPLACE) {
      // its own think would have shown it (a zombie rises from the floor, showing part 0 and turning its touch box
      // on): part 0 only, since other parts are effects its own code shows when needed (the zombie's death burst).
      // Dracula: the parts of his form now, the ones his turn function flips (forms 0 / 1: parts 1 and 2, his body
      // there; 2: part 0; 4: all three), as his own think shows in the game (mode 1 read 2026-12-05: forms 0 and 1
      // show parts 1 and 2, part 0 stays hidden). Part 0 alone showed another body, which his turns never flip.
      uint32_t show = 1u;
#ifdef HODAI_TURN
      if (HODAI_TURN_KIND == 2 && dracula_parts(base, obj)) show = dracula_parts(base, obj);   // (a form his turn
#endif                                                                                         // knows; else part 0)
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
      // it falls like a walker unless the AI says "gravity off" (its own think would have turned gravity on, or keeps
      // it walking on the floor: the Mummy, the Creature, the Warg and Slogra never turn the game's gravity on)
      if (has_collision()) lib.gravity(base_box() ? 1 : 0);   // (Dracula: his Init turns it on, he would sink)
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
  GameHost h(ctx, base, obj, e);
  h.lift_step();   // (a "walls on" waiting for its box)
  {   // (format 2: `hit`, its HP fell since its last think; `frame_time`)
    double hp = ld_f32(base, obj + 488);
    e.hit = e.hp_last >= 0 && std::isfinite(hp) && hp < e.hp_last;
    if (std::isfinite(hp)) e.hp_last = hp;
    e.dt = dt > 0 && dt < 1 ? dt : 1.0 / 60;
  }
  hodai::step(g_program.prg, e.vm, h);
  h.apply(dt > 0 && dt < 1 ? dt : 1.0 / 60);
  // the wall and floor probes: the exe's queries asked by the engine itself (GameHost::wall_ahead / ledge_ahead);
  // without them (or without room on the guest stack for the calls this think) the mailbox, the engine's when it runs
  // alone or once the AI has taken over the movement (with its own AI moving it, its own probes stay, and wall_ahead /
  // ledge_ahead read what its own code asked). Written after the AI ran, for the next frame: a turn this frame through
  // the base's own turn function (which places its own floor probe) is followed by the engine's probes for the new side
  if ((g_program.mode == MODE_REPLACE || e.move >= 0) && !h.queries()) probes(ctx, base, obj, e);
  restore(ctx, saved);
}
