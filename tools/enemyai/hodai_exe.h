// HoD enemy AI on base-game (exe) enemy objects: the binding layer the HoD proxy (tools/hodproxy/hodproxy.cpp) runs
// for custom enemies made from base-game classes ("base clones" with an AI). The VM is hodai_vm.h, unchanged; this
// file is to exe objects what hodai_engine.cpp is to the DLC mirror objects of cloned modules (that engine is not used
// here and is not changed). Facts: docs/research/ENEMY_AI.md section 4, docs/research/ENEMY_DLLS.md section 7.5.
//
// The exe object (TU2, both recomps; offsets decimal, from the base class sub_8223FBB0 and sub_82240538 [seen]):
//   +4 handle, +80/+84 spawn point, +88/+92 position, +96/+100 target (nearest player) position, +120 facing (float,
//   > 0 right), +128/+132 velocity (px/s: sub_82241F10 adds velocity * dt), +152/+156 HP / max HP (floats), +168
//   attack power and +520 the second attack value (floats, from the record; what a DLC stand-in's shots get),
//   +192 record pointer, +278 activated (the base update sub_82240CB0 sets it once the sprites are loaded, right
//   before it calls the class's vt+104, its "activate"), +279 active, +285 gravity on (sub_82243EA8), +293 collision
//   on (gates sub_82243EA8, gravity included), +294 airborne (sub_82243EA8 sets it to 1 when none of the feet points
//   finds a floor). sub_82240348(obj, 1, 0) answers "AIRBORNE" (1 in the air, 0 standing): with collision on it
//   returns +294, without it 1 unless the floor query 1 px below its position answers negative (the skeleton's think
//   at 0x8236D2E8 reads it so). +320/+324 + 8*i the wall points (x, y px from the position; the collision multiplies
//   x by the side it moves to, so x is in practice a magnitude, and leaves the object where x + 1 is on a wall's first
//   pixel: the push back is one px short, 0x822457D0), +428 their count (at most 11: sub_82243B90 sets n + 1 with n
//   capped at 10, sub_82243A78 adds one while fewer than 10), +400/+404 + 8*i the feet points (x, y px from the
//   position), +432 their count (at most 3: sub_82243B90 sets 3, sub_82243AC0 adds one while fewer than 3);
//   sub_82243EA8 asks the floor at (x + fx, y + fy + 1) for each (0x822449DC; a negative answer is a floor), so the
//   object stands where its lowest feet point + 1 meets the floor. An 11th wall point lies at +400 over the first feet
//   point (sub_82243B90 writes the feet first, then the walls): the game then reads it as its first feet point. Its
//   wall loop asks each point at (x + (wx + 1) * side, y + wy + r25), r25 the first feet point's floor push (-16..-1,
//   else 0: -1 while it stands), and skips a point whose cell is a slope, whose cell 16 px back is a slope, or whose
//   cell 16 px back is a full block with a slope above it or 16 px further back (0x82244350..0x82244540; the cell
//   type is sub_823C31D8(stage, x, y), the slopes the sets of sub_82245998 / sub_82245A80 and 0x45 / 0x47).
//   +277 the wall-hit flag: sub_82243EA8 clears it at its start and sets it (0x822448FC) when a wall point was pushed
//   back sideways, moving or not (not a step up a slope, not a push of 16 px or more), +466 dying,
//   +260 the sprite list (std::vector of sprite objects: begin +264, end +268) and a second list +244 (begin +248, end
//   +252), +300 fall through platforms (sub_82243EA8 passes it to the floor query sub_823C2D80 as r6: 0x82244090,
//   0x82244A30). A sprite object: +0xC visible (its vt+0x20 sub_8225BF70 stores it), +0x30 its drawn flip (2 mirrored
//   = facing right, 0 = left: set only through its vt+0x70 sub_8225C258, a leaf `stw r4,0x30(r3)`, read by the draw
//   sub_8225CD88; its vt+0x74 sub_8223F9C8 reads it back, a leaf `lwz r3,0x30(r3)`; nothing per frame derives it
//   from +120: the classes set it themselves). How each class turns is its own (ENEMY_AI.md 4.5 "Turning", the
//   proxy's kTurn): the face helpers sub_82242A88 (toward a point) / sub_82242960 (by the velocity) write +120/+124
//   = (+-1, 0) and flip only the first sprite of +260; frank's sub_82316D90 and frdm / thdm / sedm's sub_8234EEB8 take
//   the side in f1; the rest turn inline (sprite flips and the fields written with them: a side factor, a walking
//   direction or speed, the flip kept in a field; pros's turn also places a part and tells an object of its own).
//   Most classes draw facing right with flip 2 on +260's first; halfh and syoku with flip 0 (their own code pairs flip
//   0 with going right); buer the second of its own vector +0xF3A8 (only in its states 2 / 3; its side is +0xF3BC).
//   boosk and ent never turn after their activation (boosk's direction changes are rotations of its crawl, ent has
//   no sprite of its own): the engine turns neither and keeps the AI's side itself (ClassInfo::no_turn, Enemy::side).
//   halfh's +120 > 0 means left. The engine turns a clone with the same code (ExeHost::turn_to), the walk its turn
//   sets included (fm68's vx and timers, the axe knight's +0xF3C0 and timer, pros's state-6 walk, evil's speed,
//   buer's direction), so a class that faces its walk keeps the AI's side by itself; the axe knight's and maze's thinks
//   re-derive parts from the first sprite's flip every frame (0x822F3324..0x822F35B4: ExeHost::axe_sync;
//   0x82332354..0x8233260C: ExeHost::maze_sync),
//   +8 animation (u16), +0x48 loop, +0x49 playing (0
//   once a one-shot ended), +0x4A for a looped one (its update sub_8225C7D8 0x8225C8D0 sets it 0 at a cycle's end), +0x4C,
//   +4 its inner object (the loaded opd's data: sub_8225CEC0 and the frame code read it; kInnerMin bytes are checked
//   readable first). sub_8225CEC0(sprite, anim, loop, force, r7, f1) plays an animation (a leaf): r5 loop -> +0x48,
//   r6 force (restart even when it already plays that one), r7 -> +0x4C (every call in the four replace classes passes
//   1), f1 the start time in the animation (clamped to >= 0; inner +0x6C, which sub_823D1F10 moves into the current
//   time +0x68): the classes pass 0.0 (a few axe_am calls a time of their own) [seen].
// Mode 1 (beside the class's own think) works on every class; mode 2 (instead of it) is let in by the proxy for the
// classes in its replace table only, with what their code shows (ClassInfo: ENEMY_AI.md 4.5).
//
// Shots: the DLC registry path, exactly as a DLC stand-in's queue drain sub_82252A68 makes a full shot (the proxy's
// Services::shoot: sub_82486AB0 index, a 460-byte heap block, sub_8248DB90(shot, owner handle, &request), which loads
// the shot DLL and preloads its own shots itself) [seen]. Sensors wall_ahead / ledge_ahead: the exe's stage-guarded
// collision queries 0x8225B080 / 0x8225B0C8 / 0x8225B150 (the services a DLC enemy gets for sub_823C2468 /
// sub_823C2720 / sub_823C2D80, read only with a null out pointer) at the clone's own wall and feet points, with the
// wall loop's slope rules through the cell type query sub_823C31D8 (a read-only leaf, given the stage pointer the
// probe services load), once a think per side.
#pragma once
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>

#include "hodai_game.h"
#include "hodai_sound.h"   // (`voice`: the game's sound table, hodsnd::voice_entry_ok)
#include "hodai_vm.h"

// (HOD_AI_SEED, the fixed-seed switch for tests: kernel32's, the same declaration as windows.h's)
extern "C" __declspec(dllimport) unsigned long __stdcall GetEnvironmentVariableA(const char*, char*, unsigned long);

namespace hodexe {

// The seeds (hodai::SeedSwitch, docs/research/AI_ENGINE_SHARED_RULES.md §1): HOD_AI_SEED read once; a seed per play
// otherwise offline from the process's nonce, online from the host's stage seed (Services::online) (the proxy has no checked rand service to ask the game's own number)
inline hodai::SeedSwitch g_seed;
inline const hodai::SeedSwitch& seed_switch() {
  if (g_seed.state < 0) {
    char v[24] = {};
    unsigned long n = GetEnvironmentVariableA("HOD_AI_SEED", v, sizeof v);
    g_seed.set(n > 0 && n < sizeof v ? v : nullptr);
  }
  return g_seed;
}

constexpr int kEngine = 3;   // the program file's "engine" line (hodlib/enemyproxy.EXE_ENGINE): bump with any change
                             // to what a program means on exe objects (2: shoot, wall_ahead / ledge_ahead, patrol
                             // turns, walls only on classes with collision of their own; review rounds 38-39's game
                             // rules for jump, speeds, facing, home and anim_done came before any release of engine 2;
                             // so did `attack own`, the opcode ATTACK_OWN: engine 2 never shipped, so the number stays;
                             // 3: bytecode format 2 (EXT: velocity, room, the picture, sounds, effects...),
                             // `attack own` with only its AI on the Imp, its own think running its attack)
enum { MODE_NONE = 0, MODE_EXTEND = 1, MODE_REPLACE = 2 };

// exe object offsets (decimal, as above)
constexpr uint32_t kHandle = 4, kSpawnX = 80, kSpawnY = 84, kPosX = 88, kPosY = 92, kTgtX = 96, kTgtY = 100,
                   kFacing = 120, kVelX = 128, kVelY = 132, kHp = 152, kHpMax = 156, kAttack = 168, kRecord = 192,
                   kActivated = 278, kGravityOn = 285, kCollide = 293, kDying = 466, kAttack2 = 520, kSprites = 260,
                   kWallPts = 320, kWallCount = 428, kFeetPts = 400, kFeetCount = 432, kWallHit = 277,
                   kSprites2 = 244, kFallThrough = 300, kGravityK = 232;
constexpr uint32_t kWallMax = hodgame::kWallMax;   // (sub_82243B90: count n + 1, n at most 10)
constexpr uint32_t kFeetMax = hodgame::kFeetMax;   // (sub_82243B90 / sub_82243AC0: at most 3 feet points)
constexpr uint32_t kObjRead = 0x220;   // the object bytes the engine reads (up to +520 + 4) [the proxy checks them]
constexpr uint32_t kInnerMin = 0x70;   // (the sprite's inner object at +4: what is checked readable before use)
// (and before the own checks that read a frame's hitbox and the calls asked for them: sub_823D4098 reads the inner
// object's +0xAC..+0xB7, sub_823D3700 under sub_8225D078 its +0x74 / +0x76)
constexpr uint32_t kInnerBox = 0xB8;
constexpr uint32_t kSprVisible = 0xC, kFnSprShow = 0x8225BF70;   // (the sprite's vt+0x20: stb r4,0xC(r3); blr)
constexpr uint32_t kSprOffX = 0x10;   // (a sprite's x offset from its object, float)
// (format 2: a sprite's RGBA colour u32 +0x38, its rotation +0x28 and its inner object's +0x38 (radians); the object's
// last position +112 / +116)
constexpr uint32_t kSprColor = 0x38, kSprRot = 0x28, kInnerRot = 0x38, kPrevX = 112, kPrevY = 116;
constexpr uint32_t kFnSprRot = 0x8225C238, kFnSprColor = 0x8225C498, kFnSprScaleFn = 0x8225C100;
constexpr uint32_t kSprFlip = 0x30, kFnSprFlip = 0x8225C258;     // (the sprite's vt+0x70: stw r4,0x30(r3); blr)
constexpr uint32_t kFnSprGetFlip = 0x8223F9C8;                   // (the sprite's vt+0x74: lwz r3,0x30(r3); blr)
constexpr uint32_t kFacingY = 124;     // (the face helpers write +120/+124 together: (+-1, 0))
constexpr double kFacePoint = 16;      // (the point beside the object the engine asks sub_82242A88 to face, px)
// the axe knight's fields its think's preamble keeps from the first sprite's flip (0x822F3324..0x822F35B4): its side
// factor (float +-1), "it holds its shield" (byte, its vt sub_822F2870 sets it), the shield's place (2 floats)
constexpr uint32_t kAxeSide = 0xF3F0, kAxeShieldOn = 0xF3E8, kAxeShieldAt = 0xF3B8;
// the axe knight's walk direction (its state 1's, +-1.0: its own check sub_822F4EA8 reads its sign) and the byte that
// check passes on to its ledge probe (+0xF3E9: the cast's mask 3 when set, 0x103 when clear)
constexpr uint32_t kAxeWalk = 0xF3C0, kAxeLedgeByte = 0xF3E9;
// evil's speed (its state 1's walk side: its own check sub_822DEA40 reads its sign, < 0.0 left, 0x822DEAA8..0x822DEAE0)
constexpr uint32_t kEvilWalk = 0xF3C8;
// the object's "parts still loading" byte (+0x119): sub_82242798, under sub_822400E0's index check, writes the object
// (and more) only while it is set; the classes' own checks are asked only while it is 0
constexpr uint32_t kLoading = 0x119;
// the sprite's vt+0x3C (sub_8223F8E0: its offset +0x10/+0x14 into an out pair, two stores to it) and vt+0xE4
// (sub_8225D078: a frame's hitbox into an out box): the classes' own checks call them on the first sprite
constexpr uint32_t kFnSprOffGet = 0x8223F8E0, kFnSprBox = 0x8225D078;
// a sprite's inner object (+4): sub_823D4098, which fm68's check calls, clamps its animation time there (+0x14 u32,
// +0x68 float) when it ran past the end: put back after the call
constexpr uint32_t kInnerTime = 0x14, kInnerTimeF = 0x68;
constexpr double kAxeShieldX = 10.0;   // (the preamble's constant 0x82103B00: the shield 10 px ahead of the body sprite)
// maze's think's preamble (0x82332354..0x8233260C): its side factor (float +-1 from the first sprite's flip), the
// third sprite of +260 placed 3 px behind the first (the constant 0x821BE748), every other sprite flipped opposite
constexpr uint32_t kMazeSide = 0xF4A8;
constexpr double kMazePartX = 3.0;
// YA_SK7's "turn pending" byte (cleared by its turn 0x822EBED4; evil's speed, negated at each of its turns
// 0x822DDB0C..0x822DDB98, is a side field of its kTurn entry: ClassInfo::SIDE_NEG)
constexpr uint32_t kSk7Pending = 0xF458;
// pros's turn (sub_82346618): its "turn again" byte (+0x12808: the early-out is skipped while set; cleared at the end),
// its facing vector (+0x127E8: (+-1, 0)), the handle of the object its activation builds (+0x1281C: 0x823432A8..
// 0x82343320, -1 none), whose byte +0x6C takes the flip; +260's fifth sprite's offset x (sub_82281500(obj, f1, 0.0,
// 4)): 10.0 facing left (0x82103B00), -10.0 right (0x821C123C). The object: sub_82250A78's (0x7C bytes, vtable
// 0x821E1A18, +0x3C 0x821E1A54), +0x70 = 0x10 set by the activation
constexpr uint32_t kProsForce = 0x12808, kProsDir = 0x127E8, kProsPart = 0x1281C, kProsEnd = 0x128B8;
constexpr uint32_t kProsPartSize = 0x7C, kProsPartVt = 0x821E1A18, kProsPartVt2 = 0x821E1A54, kProsPartFlip = 0x6C;
constexpr double kProsPartX = 10.0;
constexpr uint32_t kFnSprOffBox = 0x8223F8C8;   // (the sprite's vt+0x38: its offset +0x10/+0x14 from a point)
// pros's walk after its own turn turned it (0x8234402C..0x823440C4, only in its state 6, +0x127DC): velocity +128/+132
// = its facing vector +0x127E8 times its speed +0x127F0
constexpr uint32_t kProsState = 0x127DC, kProsSpeed = 0x127F0, kProsWalkState = 6;
// frdm / thdm / sedm: sub_8234EEB8 writes the object at obj+0xF3A8 (facing right +0x28 = 1 and +0x10 bit 0 set, left
// +0x28 = 0 and the bit cleared; 0x8234EF3C..0x8234EF9C) and its side +0xF3C0
constexpr uint32_t kDmPart = 0xF3A8, kDmPartRead = 0x2C;
// ExeHost::dm_sync / dm_request (docs/research/ai_copies/thdm_MODE2.md): the part object ("jnt2", 0xE0 bytes): +8 its
// load state (3 loaded), +0x10 flags (bit 4 a request pending, bit 2 a pose pending), +0x14 its visible byte (the only
// switch the draw hooks 0x8231D0E8 / 0x8234E5B8 test), +0x18/+0x1C its position (ints), +0x3C/+0x40 the same as floats,
// +0x48 its step flags (8 key advanced, 4 wrapped, 2 ended; each step clears 8 / 4 first, 0x823D10A4; a request clears
// 0xE), +0x50 the applied request's flags (2 loop, read at 0x823D11FC), +0x54 the animation applied, the
// request +0x6C (animation) / +0x70 (start key) / +0x74 (2 loop) / byte +0x78 (snap), +0x8C its data (byte +0x2C the
// animation count sub_823D13F8 tests). The bob +0xF3D4 / +0xF3D8 (each state's tail writes it; kept in mode 2)
constexpr uint32_t kDmPartSize = 0xE0, kDmLoad = 0x8, kDmFlags = 0x10, kDmShown = 0x14, kDmIntX = 0x18, kDmPosX = 0x3C,
                   kDmStep = 0x48, kDmApFlags = 0x50, kDmApplied = 0x54, kDmReq = 0x6C, kDmData = 0x8C,
                   kDmDataCount = 0x2C;
constexpr uint32_t kDmBob = 0xF3D4, kDmFields = 0xF3A8, kDmFieldsEnd = 0xF3F4;
// its looks (T-em-ai-dm-part-looks, read 2026-12-09: ctor 0x823CECC0, pose solve 0x823CFFC8, draw 0x823D01A0): +0x20 /
// +0x24 float its scale x / y (1.0; the pose solve's bone lengths 0x823D00B8 / 0x823D00D4 and each piece's quad
// 0x823D03CC / 0x823D03D8), +0x30 u16 its whole-body angle (0x10000 = 360 deg; added to the root's and the unlinked
// joints' angles 0x823D0068 / 0x823D0100, negated with x while facing right: +0x10 bit 0), +0x58 u32 the current key
// of its animation (0-based, +0x88 the key count), +0xCC its joint pointer vector (count: byte +0x26 of its data). A
// joint: +0x1C its colour (bytes R, G, B, A; the draw puts it on the quad, 0x823D0444; only its appear writes it)
constexpr uint32_t kDmScale = 0x20, kDmAngle = 0x30, kDmKey = 0x58, kDmKeyCount = 0x88, kDmJoints = 0xCC,
                   kDmDataJoints = 0x26, kDmJointColor = 0x1C;
constexpr float kDmPartY = -40.0f, kDmSprY = -5.0f;   // (the thinks' constants, all three classes: 0x82921310 / 0x82921300 ...)
// ent: its activation 0x8230A950 sets its side +0x13414 (1.0 / -1.0 from +120) and, facing right, its model object's
// mirror flags once; its think reads the side (its attacks' places) and never writes either: it never turns
// (ClassInfo::no_turn)
constexpr uint32_t kEntSide = 0x13414;
// buer's turn (its think 0x822C9D60..0x822C9E5C, on a wall hit): direction +0xF3BC times -1.0, vx's sign bit flipped,
// in its states 2 / 3 (+0xF3A4) the second sprite of its own vector +0xF3A8 flipped (2 when +0xF3BC > 0.0), then its
// five entries from +0xF3EC: +0x14 = +0xC, +0x18 = 0.0 (stride 0x18)
constexpr uint32_t kBuerList = 0xF3A8, kBuerTable = 0xF3EC, kBuerTableEnd = 0xF3EC + 4 * 0x18 + 0x1C;
constexpr uint32_t kSprListMax = 64;   // (sprites a list may hold before it is not believed)
constexpr uint32_t kSprBaseSize = 0x48;   // (a pose sprite of +244: the base sprite class sub_8223F810, 0x48 bytes as
                                          // sub_82242C88 allocates it; +0x38 its colour the last field written)
constexpr double kGravity = hodgame::kGravity;   // px/s^2 (the engine's own gravity while walls are off: hodgame::fall)
constexpr double kMaxSpeed = 3000.0;             // px/s: the most the engine ever writes (and never NaN or inf)
// the probes (px from the position). A class with collision of its own: from its own points (ExeHost::wall_points,
// ExeHost::feet_points) by hodgame::wall_ahead / ledge_ahead (hodai_game.h: kWallBeyond past each wall point, the floor
// kFloorX ahead and kFloorY under the floor line). The fixed sizes when it has no usable points: a walker's pivot at
// its feet (walls beside it at -14, the floor ahead 6 below), a flying one's in its body (walls at its height, the
// floor 14 below), as hodai_engine.cpp's walker and default flyer box [the distances per class: to check in the game]
constexpr double kWallX = 10, kWallY = -14, kFloorY = hodgame::kFloorY, kFlyWallY = 0, kFlyFloorX = 10, kFlyFloorY = 14;
constexpr double kWallBeyond = hodgame::kWallBeyond, kWallPtMax = hodgame::kPtMax;   // (further out: not believed)
constexpr double kShotX = 16, kShotY = -26;   // (a shot's start without wall points: a 27 px walker's head, ahead)
constexpr uint32_t kCellRead = 28;   // (the stage object bytes sub_823C31D8 reads: +16 header, +20 / +24 its layers)
constexpr uint32_t kCellsMax = 1u << 22;   // (a map's cells believed: width * height from its header)

using GuestFn = void (*)(void* ctx, uint8_t* base);
// a guest call made by the host (the proxy's bcx_call: own frame, context saved and put back): returns r3; false
// when there was no room for a frame (then nothing ran)
using CallFn = bool (*)(void* ctx, uint8_t* base, GuestFn fn, const uint64_t* args, int n, const double* f1, uint64_t* r3);
using ReadableFn = bool (*)(uint8_t* base, uint32_t a, uint32_t n, uint32_t align);
// a guest call with `len` bytes of data in the caller's frame (above the callee's r1, so the callee never writes
// there unless given its address): an argument equal to kArgData is replaced by the data's guest address; the data is
// copied in before the call and back out after it (an out parameter). False when not made (no room, len too big)
constexpr uint64_t kArgData = 0xDA7A0000DA7A0000ull;
constexpr uint32_t kCallDataMax = 0x100;
using CallDataFn = bool (*)(void* ctx, uint8_t* base, GuestFn fn, const uint64_t* args, int n, const double* f1,
                            uint8_t* data, uint32_t len, uint64_t* r3);

// `attack own N` (ENEMY_AI.md "attack own"): the class's OWN attack N, its real projectile. A class makes its
// projectile in its vt+108 (slot 27, the second per-frame update: the base update sub_82241300 calls it after the step
// while +0x117 is set, 0x8224176C..0x82241784), which a clone keeps in both modes (the copied vtable replaces only +8
// and +112), behind a gate its think opens: a fire-request byte, or its state with its animation's frame and a once-
// flag. The engine opens the same gate, writing only the clone's own gate fields, and plays the attack's animation
// through the class's own sub_8225CEC0 where needed: the game's own code then makes the projectile, with its own
// constructor, allocator, timing and placement. One attack: how its gate opens (kind), the writes for mode 1 (beside
// its own AI: its think's own entry stores, so its whole attack runs) and mode 2 (instead of it: the animation and the
// gate; once the animation's first run ended the state it had is put back, so the once-flag gate stays closed). The
// proxy's kAttack holds them, each class's code words checked at the first stage (fail closed: Services::own_atk null)
constexpr int kMaxOwnAttacks = 4;
constexpr uint32_t kAtkMaxFrames = 300;   // (an attack own still under way after 5 s is let go: its hold ends)
constexpr uint32_t kSpritePlaying = 0x49, kSpriteAnim = 8;   // (a sprite's "first run not over" byte and its animation)
enum { ATK_REQ = 1, ATK_STATE = 2, ATK_ENTER = 3 };   // a request byte / its state (and flag) / its "next state" field
enum { ATK_M1 = 1, ATK_M2 = 2 };                      // AttackOwn::modes: beside its own AI / instead of it
struct AtkWrite { uint32_t off = 0; uint8_t size = 0; uint32_t val = 0; };   // size 1: a byte; 4: a u32 (or float bits);
constexpr uint8_t kAtkCopy = 0x14;   // AtkWrite::size: the u32 at val (an offset of the same object) copied to off
constexpr int kMaxAtkWrites = 6;
struct AttackOwn {
  uint8_t kind = 0, modes = 0;
  uint32_t state_off = 0;       // its state field (u32; 0: none, a REQ class's attack has no state)
  uint32_t atk_state = 0;       // the state its attack runs in (mode 2: refused while it is in it, put back after)
  uint32_t busy = 0;            // mode 1: its states (bit n) while its attack is under way (refused; the hold lasts)
  uint32_t idle = 0;            // mode 1: the states it may start from (bit n), as its think starts it
  uint32_t gate_off = 0;        // a field that must read gate_closed first (a request byte 0, a "next state" -1)
  uint8_t gate_size = 0;
  uint32_t gate_closed = 0;
  // a field that must read need_val (need_ne: must not) for the attack to start; checked at the start only, never
  // tracked (the Harpy's throw needs it carrying, +0xF3D8 set; its own throw then clears it)
  uint32_t need_off = 0;
  uint8_t need_size = 0;
  bool need_ne = false;
  uint32_t need_val = 0;
  int16_t anim[2] = {-1, -1};   // mode 1 / mode 2: the animation played first, forced, from its start (-1: none)
  int8_t loop[2] = {0, 0};      // (its loop flag, as the class's own call passes it)
  AtkWrite w[2][kMaxAtkWrites]; // mode 1 / mode 2: the writes, in order, after the animation
  bool ground = false;          // refused while it is airborne (air_refuse) or jumped in this think or the last
  bool no_sprite = false;       // its class has no first sprite (troop: a model): not refused for that (no anim played)
  bool restore = false;         // mode 2: its state put back once the animation's first run ended
  // mode 1: it stands while the attack runs (vx 0, and vy 0 while its gravity is off): the class's attack states never
  // write its velocity and its own way in stood it still (the axe knight's sub-state 0 zeroes vx, 0x822F4010; evil's
  // state 0 entry, 0x822DD690; the skeleton zeroes it at frame 19 only, 0x8236D6DC; oferia's sub-state 1, amala never
  // in its states 5 / 8), so the AI's last move would carry it on, through walls on a feet-only class (evil)
  bool still = false;
  // mode 1: turned toward its target first with its own turn (set_facing), as its own entry faces it (the skeleton's
  // sub_82242A88 at 0x8236E2F4, the axe knight's sub-state 0 at 0x822F438C)
  bool face = false;
  // mode 2: the class's own states (bit n) its attack runs through. While its state is one of them the engine runs its
  // own think (the live original, on the copy) instead of the AI's step, so the attack is its own to the frame: its
  // moves, timers, sounds, catches and network messages. Over once its own code leaves them (it sets its next state
  // itself: nothing is put back), after kAtkMaxFrames 10 times over, or at its death (its own think plays that anyway)
  uint32_t run = 0;
  // mode 1: the frames it may run before it is let go (0: kAtkMaxFrames); the Imp's grab lasts up to about 11.5 s
  uint32_t frames = 0;
};
// Beside its own AI (mode 1), per class (not per attack: its own attacks wait whether or not our AI started them; the
// proxy's kOwnWait, its code words checked at the first stage, Services::own_wait): the states of its own AI whose code
// waits on its own animation (a key or a frame of it, its first run's end, a cycle's end) or moves on only at its
// animation's cycle ends (counts them, or picks its next state there). The AI's `anim` / `attack N` are ignored there
// (ExeHost::own_anim_busy): another animation would freeze it (a key or frame it never reaches; a restart before a
// first run or a cycle ends, again and again: the game's Axe Knight with `every 0.5: anim 0` sat in its state 2 for
// 54 s, game item 150) or cut its attack short. wait: states that wait (bit n); a state of `wait` named in sub (Sub::st)
// waits only in the sub-states of its mask (the u32 at sub_off, bit n of Sub::subs), else in every sub-state. cycle:
// the states that move on only at a cycle's end (the same rule; said apart in the Enemy Maker). The other states and
// sub-states (a timer, a rest, a roll) play the AI's animations
struct OwnWait {
  struct Sub { uint8_t st = 0xFF; uint32_t subs = 0; };   // (st 0xFF: unused)
  static constexpr int kSubs = 2;
  uint32_t state_off = 0, wait = 0, cycle = 0, sub_off = 0;
  Sub sub[kSubs];
};
// Mode 1: a timer of a class's own whose turn may come due on an airborne frame of one of its air-noise states
// (ClassInfo::air_noise; the proxy's kAirTimer, its words checked): in state `state` of its state field the timer at
// `off` (a float) turns it when it passes k: dir +1 counts up by dt (due when its last value + dt > k), -1 counts down
// (due when its last value - dt < k). Its walk field changing on such a frame is its own turn (ExeHost::note_own)
struct AirTimer { uint8_t state = 0; uint32_t off = 0; float k = 0; int8_t dir = 0; };
constexpr int kAirTimers = 2;

struct Services {
  CallFn call = nullptr;
  CallDataFn call_data = nullptr;
  ReadableFn ok = nullptr;
  GuestFn set_anim = nullptr;    // sub_8225CEC0
  GuestFn on_ground = nullptr;   // sub_82240348
  GuestFn wall_left = nullptr;   // 0x8225B080 (sub_823C2468: the probe on the left side), (x, y, slopes 0) -> push
  GuestFn wall_right = nullptr;  // 0x8225B0C8 (sub_823C2720: the right side)
  GuestFn floor_q = nullptr;     // 0x8225B150 (sub_823C2D80), (x, y) -> push up (negative) inside a floor, 0 when free
  GuestFn cell = nullptr;        // sub_823C31D8 (stage, x, y) -> the cell's collision byte (a read-only leaf)
  uint32_t stage_var = 0;        // 0x8291D918: where the stage pointer is (what the probe services load)
  // sub_823C2D80 (x, y, out, fall through) itself, for an object with +300 set (the service 0x8225B150 passes r6 0);
  // asked only with the stage pointer non-null, as the service and sub_82243EA8 guard it
  GuestFn floor_flag = nullptr;
  bool sprite_flip = false;      // sub_8225C258 is the leaf the tools know: the clone's own sprites' flip may be set
  // turning with the game's own code (ExeHost::turn_to; the proxy checks each fail closed):
  GuestFn spr_flip = nullptr;    // sub_8225C258 (a sprite's vt+0x70), called on the sprites a class's inline turn flips
  bool spr_get = false;          // the sprite vtable's vt+0x74 is sub_8223F9C8 (lwz r3,0x30(r3); blr): +0x30 is read
  GuestFn face_to = nullptr;     // sub_82242A88(obj, &point): the base class's face helper
  bool turn_ok = false;          // this class's own turn code is as read (ClassInfo::turn; else the face helper)
  GuestFn turn_fn = nullptr;     // this class's own turn function (TURN_FN: frank / frdm / thdm / sedm), when checked
  bool sync_ok = false;          // its think's per-frame preamble (axe knight, maze) and the place calls are as read
  GuestFn spr_pos = nullptr;     // sub_822400E0(out, obj, i, list): a sprite's world position (the axe / maze syncs)
  GuestFn spr_place = nullptr;   // sub_82271ED0(obj, &point, i, list): a sprite placed at a world position
  GuestFn spr_show = nullptr;    // sub_8225BF70 (a sprite's vt+0x20: stb r4,0xC(r3); blr), when checked
  // ClassInfo::dm_sync, when the proxy checked this class's think words (its two calls, the placement constants) and the
  // shared latch / part code (fail closed: nothing of dm_sync / dm_request without): sub_82360348(obj), the touch latch
  // +0xF3E9, and sub_823CEEA0(part, f1 dt), the part's request and animation step
  bool dm_ok = false;
  // with dm_ok: the part's look code is as read (the proxy's kDmLook: the pose solve's and draw's reads of +0x20 / +0x24
  // / +0x30, the joints +0xCC / data +0x26 and the joint colour, the step's key +0x58 / +0x88): `opacity`, `scale` and
  // `rotate` act on its part too (ExeHost::dm_looks), `anim_frame` reads its key
  bool dm_look = false;
  GuestFn dm_latch = nullptr;
  GuestFn dm_step = nullptr;
  // pros's turn (EXTRA_PROS, when its code was checked): sub_82232BA0(&handle) -> the object of a handle (0: none),
  // and sub_82281500(obj, f1, f2, r6), which places sprite r6 of +260 at offset (f1, f2) through sub_82240070
  GuestFn handle_obj = nullptr;
  GuestFn spr_off = nullptr;
  // a guest call with f1 and f2 (as CallFn, both floats set)
  bool (*call2)(void* ctx, uint8_t* base, GuestFn fn, const uint64_t* args, int n, double f1, double f2, uint64_t* r3) = nullptr;
  // the full DLC shot from a 60-byte request (big-endian, as a stand-in's queue holds it): false when nothing was made
  bool (*shoot)(void* ctx, uint8_t* base, uint32_t obj, const uint8_t* req) = nullptr;
  void (*say)(uint32_t obj, const char* text) = nullptr;
  // the class's own wall / ledge check (ExeHost::own_check_at), when its words and its callees' were checked (the
  // proxy's kOwnCheck): fm68's sub_822E18E0, the axe knight's sub_822F4EA8, evil's sub_822DEA40; own_kind says how it
  // reads its side and what its answer means. ExeHost::note_own asks it to see what the class turned at; evil's (a
  // wall-only check) also serves ExeHost::wall_ahead, as it has no wall points; so does Disc Armor's sub_822DC6A8
  // (OWN_DISC: disk00 has no wall points either and no own turns the engine watches), only while it stands
  GuestFn own_check = nullptr;
  uint8_t own_kind = 0;          // OWN_NONE / OWN_FM68 / OWN_AXE / OWN_EVIL / OWN_DISC
  // the two calls fm68's, evil's and Disc Armor's checks make for their frame's hitbox, asked first (ExeHost::own_check_at): the
  // first sprite's frame sub_823D4098(inner, animation) and that frame's hitbox count sub_8225B9F0(inner, frame).
  // sub_8225D078 writes no box when the count is 0 (0x8225D0A8..0x8225D0BC) and both checks then read their stack
  // slots unset: no own check on such a frame (the proxy's kOwnBox, checked with them)
  GuestFn box_frame = nullptr;
  GuestFn box_count = nullptr;
  // px/s^2 the class's own think adds to vy while it is airborne (the axe knight's preamble: 500.0 at 0x821E0180,
  // 0x822F3358..0x822F3490; minoHD's think start: 50.0 at 0x821C4524, 0x82337A24..0x82337AEC; succ's think end: 240.0 at
  // 0x82103B5C, 0x82358074..0x82358134; mimi00's think end: 300.0 at 0x821D9470, 0x82336410..0x8233648C: each vy += g *
  // dt on every airborne frame, in every state, before the collision), when its words checked: a jump beside its own
  // AI (mode 1) is solved with it (hodgame::jump_speed's extra); in mode 2 its think does not run and nothing is added
  double air_g = 0;
  // more of the same, when its words checked: air_g2 px/s^2 more while its state (the u32 at air_g2_off) is air_g2_st
  // (the axe knight's state 2, whose airborne branch adds 500 * dt again: 0x822F3B60..0x822F3CCC; the state at the jump
  // is used for the whole jump); air_f px/s added to vy on every airborne frame whatever the frame time (halfh's and
  // matan0's think ends, the vector of 5.0 at 0x821F8A10: 0x823244A4..0x82324550, 0x8232F894..0x8232F940)
  double air_g2 = 0, air_f = 0;
  uint32_t air_g2_off = 0, air_g2_st = 0;
  // beside its own AI (mode 1), the states of its state field (the u32 at vy_keep_off, bit n = state n, read as its
  // think starts) whose own code writes the whole velocity (vx, vy) = a walk direction with a zero vertical part x a
  // speed, on the ground or not: halfh's skid / turn, state 2 (anim 2), sub-states 1 and 2 (0x82323CFC / 0x82323E40:
  // (+0xF58C, +0xF590) x +0xF598, +0xF590's only writer 0.0 at 0x82323B08), then its think end adds air_f. That cut an
  // AI `jump 48` to 25-46 px (game item 161). While the AI's jump is in the air (Enemy::flight) the vertical speed the
  // write dropped is put back (think: the vy its think started with, plus what its think left, when that is exactly
  // 0 or air_f); its horizontal skid stands. When its words checked (the proxy's kVyKeep); 0: none
  uint32_t vy_keep_off = 0, vy_keep_states = 0;
  // SetAnimation's repeat rule is the one read (sub_8225CEC0 0x8225CECC..0x8225CEF0: the same animation with force 0
  // is not restarted while it loops or its first run is not over): `anim` asks with force 0, as the game's own code
  // does for its repeats; else forced, as before
  bool anim_keep = false;
  // beside its own AI: its states that wait on its own animation (OwnWait; the proxy's kOwnWait when its words checked);
  // null: none known, the AI's `anim` / `attack N` always play
  const OwnWait* own_wait = nullptr;
  // `attack own` (the proxy's kAttack, when this class's words checked out and SetAnimation is the one known): its
  // attacks, own_atk_n of them; null: `attack own` does nothing on it
  const AttackOwn* own_atk = nullptr;
  uint8_t own_atk_n = 0;
  // its own timer turns in its air-noise states (AirTimer; the proxy's kAirTimer when its words checked), air_tmr_n
  // of them: none, and a timer turn on an airborne frame is turned back on landing as the noise there
  AirTimer air_tmr[kAirTimers];
  uint8_t air_tmr_n = 0;
  // format 2 (ExeHost::ext; the proxy fills each when its code words checked, else that value / action does nothing):
  //   sound     sub_82250AD8(id, int x, int y), the game's positional sound (sub_82599310(id, &pos, 0); it checks the id
  //             itself, 0..0x1683)
  //   scale     the sprite's vt+0x50 sub_8225C100(sprite, f1): both scales (+0x20 / +0x24, and its inner object's)
  //   water     sub_823C2340(int x, int y), IsWaterAt (a water collider of the point's room or room 0, a 0x08 cell, the
  //             water part of a 0x08 slope); asked only with the stage pointer set, as its callers guard it
  //   pic_ok    the sprite vtable's vt+0x8C (sub_8225C498: stw r4,0x38(r3); blr, its RGBA colour), vt+0x64
  //             (sub_8225C238: its rotation in radians at +0x28 and its inner object's +0x38) and vt+0x20 / vt+0x38 are
  //             the leaves the tools know: the engine stores what they store, on the clone's own first sprite
  //   hard_var  the byte of the game's difficulty (1 Hard): the game state sub_82223348 builds at 0x82933588, +0xFC4
  //   effect    the proxy's particle (the Axe Knight's dust, its vt+0xB0 sub_822F5180: a 0x90-byte sub_8222DD18
  //             particle of data/opd/common/p_com00.opd, animation n, registered by sub_822328E8)
  //   sight     the proxy's line test: sub_8224E890(&a, &b), the ray through the cells with mask 3 the classes'
  //             "sees the player" asks, f1 0.0 when clear
  GuestFn sound = nullptr;
  GuestFn scale = nullptr;
  GuestFn water = nullptr;
  bool pic_ok = false;
  uint32_t hard_var = 0;
  bool (*effect)(void* ctx, uint8_t* base, int anim, double x, double y) = nullptr;
  bool (*sight)(void* ctx, uint8_t* base, double ax, double ay, double bx, double by, bool* clear) = nullptr;
  // own_sound: the copy's own sound n (its "sound" line: its bank VX_ENEMY_<tag>, loaded once a stage from its package,
  // cue VX_<tag>_S<nn>) played at (x, y) by name, sub_82239218; false: nothing played (no line, no bank, n past its count)
  bool (*own_sound)(void* ctx, uint8_t* base, uint32_t obj, int n, double x, double y) = nullptr;
  // voice: sub_82239218(name, int x, int y, force 0), the game's play by name (825993B0: the VX_ / VXJ_ swap to the voice
  // language, only while the stage runs); `voice "VX_NAME"` (EXT 49) passes the name's entry of the game's sound table
  // (hodsnd::kSoundTable + id * 0x80, read only: the swap copies it). The proxy fills it when hodsnd::code_ok and
  // hodsnd::table_ok passed.
  GuestFn voice = nullptr;
  // the placement's patrol path (the proxy's enemy paths, enemypaths.h; null: none in this game): path_step one frame
  // along it, its velocity (px/s; speed 0: the path's own) in vx / vy: 1 moving, 0 waiting at a point, 2 a "once" path
  // ended, -1 no path; path_has 1 when the placement has a path (`move path` and has_path, format 2's EXT 44 / 9)
  int (*path_step)(uint8_t* base, uint32_t obj, double speed, bool fly, double* vx, double* vy) = nullptr;
  int (*path_has)(uint8_t* base, uint32_t obj) = nullptr;
  // the picture for path_step's answer k (null, or -1: none to play): its class's walk when it moves and its sprite shows
  // its stand, its stand when it waits and the sprite shows its walk (the proxy's own path walk plays the same two);
  // any other animation (an attack, the AI's own `anim`) is left alone
  int (*path_anim)(uint8_t* base, uint32_t obj, int k) = nullptr;
  // sub_8243F6D0 (), the game's own online test (& 0xFF: a session with more than one member; the enemies' and the DLC
  // stand-in's test, read only): online an AI's seed is the same on every machine (its handle and the host's stage
  // seed, AI_ENGINE_SHARED_RULES.md §1); null, or a failed call: taken as online (never one machine's own numbers when
  // it cannot tell)
  GuestFn online = nullptr;
  // The AI view overlay (hod.ai_view, the proxy's bh_aiview.h): when set, think() fills it with what this think's
  // senses read (Senses; filled false when the AI did not step: not activated, dying, an attack own running). Only
  // set while a script asks: nothing is computed for it otherwise
  struct Senses* view = nullptr;
};
// What one think's senses read, for the AI view overlay (Services::view): only what the AI asked this think, nothing
// asked again for it. Answers: 1 yes, 0 no, -1 not asked this think. Sides: [0] left, [1] right
struct Senses {
  bool filled = false;
  double x = 0, y = 0;                  // (its position: where the probes and the sight ray start)
  bool target = false;                  // (+96 / +100 not (0, 0): the game's nearest player)
  double tx = 0, ty = 0;
  int8_t wall[2] = {-1, -1};            // wall_ahead's answer per side
  double wp[2][2] = {};                 // (where: the last wall point asked; the fixed probe's point when no wall
                                        // query was made: the +277 flag, a class's own check)
  int8_t ledge[2] = {-1, -1};           // ledge_ahead's answer per side
  double lp[2][2] = {};                 // (where: the floor line kFloorX ahead, or a flyer's probe)
  int8_t sight = -1;                    // sees_player: 1 clear, 0 blocked, -1 not asked or not known
  int pdir = 0;                         // patrol's own side (Enemy::pdir; 0 not patrolling)
};
// how a class's own check (Services::own_check) reads its side and answers: fm68's from vx's sign (> 0.0 right),
// answering 1 for a wall or a ledge (it turns); the axe knight's from +0xF3C0's (< 0.0 left), answering 1 when it can
// go on (no wall within 15 px, a floor 25..30 px under 2 px ahead); evil's from +0xF3C8's (< 0.0 left), answering 1
// for a wall at its frame hitbox's edge on that side (6 px inside its top and its bottom), never a ledge. Disc Armor's
// sub_822DC6A8 (OWN_DISC) reads its side from its first sprite's flip in its states 1 (left when 0) and 2 (left when
// not 0) and from vx's sign in the others (left unless > 0.0), its state +0xF3A4 (0x822DC764..0x822DC80C); it answers 1
// for a wall at its frame hitbox's edge on that side at 40 px (0x821F8910) above its first sprite's world y (one wall
// query, r5 0), or when none of the three cells 7, 14 and 21 px (0x821F8B80, 0x821D87BC) under that y at its x holds
// anything (no floor under it: so it answers 1 in the air); its caller sub_822DB318 turns it then (0x822DB448..)
enum { OWN_NONE = 0, OWN_FM68 = 1, OWN_AXE = 2, OWN_EVIL = 3, OWN_DISC = 4 };
constexpr uint32_t kDiskState = 0xF3A4;   // (Disc Armor's state, as its check reads it)

// What the engine knows of the object's class (the proxy fills it per class: ENEMY_AI.md 4.5).
struct ClassInfo {
  bool flyer = false;          // mode 2: it flies (no gravity at the start)
  bool collides = true;        // its own code registers collision points or a box (its activation does): "walls on /
                               // off" turns its collision +293 on and off; without (flyers, turrets) walls, gravity
                               // and jump do nothing and it counts as flying for the probes (a box of the engine's
                               // would need the freeze-safe box check: not on exe objects yet)
  bool show_at_start = false;  // mode 2: its activation hides its body (the zombie, until its think raises it): the
                               // first sprite is shown once, after the activation
  bool hidden_start = false;   // mode 2 (AI_ENGINE_SHARED_RULES.md §4): that show is held back, and its touch damage
                               // (+168) with it, until a player is in its room (format 2's room(player) == room, not 0)
                               // or the AI uses show / hide / opacity (its intro: the AI owns its look from then)
  // How its own code turns it (the proxy's kTurn, read in each class's code: ENEMY_AI.md 4.5 "Turning"):
  //   TURN_BASE  no turn code of its own (or its own not checked): the base class's face helper sub_82242A88
  //   TURN_FACE  its own code turns through sub_82242A88 / sub_82242960: the same helper (copy_b0: and it copies +260's
  //              first flip onto +244's first right after, as cyupa 0x822FE2C4..0x822FE2F8)
  //   TURN_FN    a turn function of its own, side in f1 (Services::turn_fn): frank sub_82316D90, frdm / thdm / sedm
  //              sub_8234EEB8; pa / pb the sprites it flips (checked before the call: it does not check them)
  //   TURN_FLIPS an inline turn (or an activation's, for the classes whose only turn code is there): the sprites in
  //              pa / pb flipped through their own vt+0x70, then the fields in `side` and `extra`
  enum { TURN_BASE = 0, TURN_FACE = 1, TURN_FN = 2, TURN_FLIPS = 3 };
  static constexpr uint32_t kAll = 0xFFFFFFFFu;   // (pa / pb: every sprite of that list, as an activation's loop)
  // (YA_SK7's pending byte cleared, sedm's fn's object, pros's turn, buer's table: hodai_exe.h top)
  enum { EXTRA_CLR_PENDING = 2, EXTRA_DM_PART = 4, EXTRA_PROS = 8, EXTRA_BUER = 32 };
  // A field its turn writes with the flip (each only when readable, and with `states` only in those states of its
  // state field ClassInfo::state_off: bit n = state n):
  //   F32     +1.0 facing right / -1.0 left (halfh's direction, ...)
  //   FLIP    the flip value drawn (u32)
  //   SIGN    a float given the side's sign, its size kept (nothing while 0: a walk direction or speed it moves by)
  //   NEG     a float negated when the turn really changed the side (evil's speed, buer's vx)
  //   ZERO    a float set 0.0 when the turn really changed the side (fm68's re-aim timer, as its wall turn)
  //   U8L     a byte 1 facing left, 0 right
  //   SET     a float set to k when the turn really changed the side (fm68's wander timer +0xF3BC = 4.0)
  //   SUB     k taken off a float when the turn really changed the side (the axe knight's turn timer +0xF3FC, 5.0)
  // The hold (ExeHost::keep_hold) also reads them: one the class changed itself (its own turn) ends the hold
  enum { SIDE_NONE = 0, SIDE_F32 = 1, SIDE_FLIP = 2, SIDE_SIGN = 3, SIDE_NEG = 5, SIDE_ZERO = 6, SIDE_U8L = 7,
         SIDE_SET = 8, SIDE_SUB = 9 };
  static constexpr int kSides = 4;
  struct Side { uint32_t off = 0; uint8_t kind = SIDE_NONE; uint32_t states = 0; float k = 0; };
  uint8_t turn = TURN_BASE, extra = 0;
  uint32_t pa = 1, pb = 0;     // the sprites its turn flips: bit i = sprite i of +260 / +244 (kAll: every one)
  uint32_t pc_list = 0, pc = 0, pc_states = 0;   // a third list its turn flips (buer: its own vector +0xF3A8, the
                                                 // second sprite, only in its states 2 / 3)
  uint32_t right = 2;          // the flip value its art is drawn facing right with (halfh and syoku: 0)
  uint32_t right_byte = 0;     // a byte that, when non-zero, has the art drawn the other way (boosk's +0xF3AC, from its
                               // placement: its activation draws flip 2 for +0xF3B4 > 0 only while it is 0)
  // what facing() reads: the drawn flip of sprite face_idx of the list at face_list (boosk: +260's third, at its
  // start), or, with face_field, that float's sign (buer +0xF3BC: its second sprite shows only in states 2 / 3; ent
  // +0x13414 at its start: no sprite)
  uint32_t face_list = 260, face_idx = 0, face_field = 0;
  int8_t pol120 = 1;           // +120's meaning in its own code: +1 > 0 is right; -1 (halfh: its activation draws +120 >=
                               // 0 with flip 2, its left, and its think starts +0xF58C = -(+120)): > 0 is left
  bool no_helper = false;      // the face helper's +260-first flip / +120 draw nothing of it (boosk, buer, ent): when
                               // its own turn can't be used, an AI turn does nothing
  // its own code never turns it after its activation (boosk: every change of direction is a rotation of its crawl,
  // +0xF3B4 / +0xF3BC / +0xF3D7 and sub_822FB180, with its flip set once; ent: its side and model mirror set once):
  // as the DLC engine's NO_FLIP bases, nothing of it is turned or written; the AI's side is kept in Enemy::side (read
  // from the class at the AI's start) and patrol, forward, the probes and the shots go by it
  bool no_turn = false;
  uint32_t state_off = 0;      // its state field (u32), for `states` and the hold (a state change of its own ends it)
  uint32_t busy_states = 0;    // states of its own turn in progress (dula00 9 / 10: its toggle at animation 6's
                               // midpoint follows): an AI turn waits, and the hold turns it once they are over
  Side side[kSides];
  bool copy_b0 = false;
  bool axe_sync = false;       // the axe knight: its think's preamble re-derives its side and shield from the first
                               // sprite's flip every frame (0x822F3324..0x822F35B4): ExeHost::axe_sync after every
                               // turn of the engine's and, in mode 2 (its think does not run), every think
  bool maze_sync = false;      // maze: its think's preamble (0x82332354..0x8233260C) the same way (ExeHost::maze_sync)
  // frdm / thdm / sedm in mode 2: their body is a jointed part object (+0xF3A8) that only their think places, steps and
  // arms (ExeHost::dm_sync after every mode-2 think), whose poses are part requests (`anim` / `attack N`: dm_request)
  // and whose visible byte a show sets too (thdm_MODE2.md "Build")
  bool dm_sync = false;
  // its own wall / ledge turns write a side field (the proxy's kOwnTurn: fm68 vx, the axe knight +0xF3C0, evil
  // +0xF3C8, buer +0xF3BC) and it collides: only then does ExeHost::note_own look for them (a side field its own code
  // turns toward its target or on a timer, as succ's +0xF40C or halfh's +0xF58C, is not a wall)
  bool own_turns = false;
  // its own wall check has no ledge probe (evil's sub_822DEA40: the wall queries at its hitbox's edge only), so it
  // never turns its walk on an airborne frame by itself, and its walk is airborne for good stretches (evil's state 1 is
  // a hop, then a float with gravity off about 7 px over the floor, 0x822DD538..0x822DD668 / 0x822DD9D4, its bounce
  // check asked every frame of it): its walk field, its own turns and the block are read in the air as on the ground
  // (ExeHost::air_gate is false for it)
  bool own_wall_only = false;
  // the states of state_off (bit n = state n) in which its own airborne checks are noise, no turns of its own: the axe
  // knight's state 1 (its check at 0x822F36BC every frame, no airborne test, and its face by vx at 0x822F37C4, which
  // draws it left for vx 0 in the air), fm68's states 0 and 1 (their checks 0x822E010C / 0x822E04F8 every frame). In
  // the others its turns in the air are real (the axe knight's state 2 faces its target at a cycle end, 0x822F385C, and
  // re-aims +0xF3C0 toward it, 0x822F3A80; its state 3 sub-state 0 faces it, 0x822F438C): ExeHost::air_side turns back
  // only in these states, and only when the state at landing is the state it took off in, unchanged in the air
  uint32_t air_noise = 0;
  // a field whose sign is the side it goes in those states of state_off (bit n = state n), though the engine's turn
  // only negates it (evil: +0xF3C8 in its state 1, whose wall bounce 0x822DD770..0x822DD7EC negates it and vx and draws
  // nothing): ExeHost::walk_side reads it first
  uint32_t walk_off = 0, walk_states = 0;
  bool step_cap = true;        // its step is the game's capped one (sub_82241F10); false for frank, whose own step
                               // (vt+0x74 = sub_82316CC8) has no cap: its speed is not capped and its jump is solved
                               // without the cap (hodai_game.h)
  int8_t loop[16];             // per animation: the loop flag its own code plays it with; -1 not known (the sprite's)
  // Its body (docs/research/AI_ENGINE_SHARED_RULES.md §3, base-game; the proxy's kBody, read in each class's code):
  // bit i of body_a = sprite i of +260, of body_b = sprite i of +244. The picture actions (offset, opacity, rotate,
  // scale, show / hide) act on each of them; anim_idx is the sprite of +260 its own code plays its animations on (`anim`,
  // `attack N`, anim_done, anim_frame). Default: +260's first for both. A body of more than that sprite (cyupa, halfh:
  // +244's first; maze: +244's first four) holds pose sprites, each one frame of the same opd (sub_82242C88: the base
  // sprite class, +8 a frame), which its own code shows instead of the animated one: before each animation it hides
  // them and shows the anim sprite, and so do `anim` / `attack N` (ExeHost::body_swap)
  uint32_t body_a = 1, body_b = 0;
  uint8_t anim_idx = 0;
  ClassInfo() { memset(loop, -1, sizeof loop); }
};

inline uint32_t ld32(uint8_t* b, uint32_t a) { uint32_t v; memcpy(&v, b + a, 4); return __builtin_bswap32(v); }
inline void st32(uint8_t* b, uint32_t a, uint32_t v) { v = __builtin_bswap32(v); memcpy(b + a, &v, 4); }
inline uint16_t ld16(uint8_t* b, uint32_t a) { return uint16_t(b[a] << 8 | b[a + 1]); }
inline void st16(uint8_t* b, uint32_t a, uint16_t v) { b[a] = uint8_t(v >> 8); b[a + 1] = uint8_t(v); }
inline float ldf(uint8_t* b, uint32_t a) { uint32_t u = ld32(b, a); float f; memcpy(&f, &u, 4); return f; }
inline void stf(uint8_t* b, uint32_t a, float f) { uint32_t u; memcpy(&u, &f, 4); st32(b, a, u); }
// the object has feet points to stand on (a count of 1..kFeetMax, readable): collision on without them is a fall
// through the floor (no feet point ever finds it), so the engine never turns +293 on then
inline bool has_feet(uint8_t* b, uint32_t obj, ReadableFn ok) {
  if (!ok || !ok(b, obj + kFeetCount, 4, 4)) return false;
  uint32_t n = ld32(b, obj + kFeetCount);
  return n && n <= kFeetMax && ok(b, obj + kFeetPts, 8 * n, 4);
}
inline double clampv(double v) { return std::isfinite(v) ? (v > kMaxSpeed ? kMaxSpeed : v < -kMaxSpeed ? -kMaxSpeed : v) : 0.0; }

// One enemy's AI state (the proxy keeps one per object, by address and handle).
struct Enemy {
  hodai::State vm;
  double home_x = 0, home_y = 0, leash = 0, time_in_state = 0;
  int move = -1;                 // enemyai.MOVES (8: velocity, 9: its patrol path); -1: the AI never moved it (its
                                 // own think keeps moving it)
  double speed = 0;
  int gravity = -1, walls = -1;  // -1: as the class set them
  int last_dir = 0;              // the side the object was going to (vx's sign) with its collision on when this frame's
                                 // apply ended (what the collision after the think worked with); 0 not moving or off
  uint32_t rng = 1;
  int pdir = 0;                  // patrol's own side while it patrols (0: not patrolling). In mode 1 the class's own
                                 // think may face it the other way every frame (succ's sub_82242960 by its own vx):
                                 // patrol keeps its side here, probes that side and turns only at a wall or ledge on
                                 // it, instead of reading back a facing the class keeps undoing (game item 32)
  int hold = 0;                  // mode 1: the side a `face` / `turn` of the AI chose, held for the rest of that AI
  double hold_at = 0;            // state (vm.entered when set) while no move of the AI faces it by itself, and until
                                 // the class turns itself with its own turn (ExeHost::keep_hold): a class that faces
                                 // toward its target every frame is turned back right after its think
  uint8_t hold_sig = 0, hold_sigm = 0;   // the class's side fields as the hold left them (bit i: side[i] < 0 / has a
                                         // side), and its state then: one the class changed is its own turn
  uint32_t hold_state = 0;               // (kHoldBusy: set while the class was in a busy state; noted once it is out)
  int side = 0;                  // ClassInfo::no_turn: the AI's own side (+1 right, -1 left; 0 not read yet)
  // the class's side fields as the engine left them at the end of its last frame (ExeHost::note_own): one the class
  // changed in its own think, with a wall or ledge on the side it turned away from, is its own wall / ledge turn;
  // own_away is that side (0 none), own_at the AI state then (vm.entered): target-relative facing (face player / away,
  // chase, flee, home, approach) does not turn it back there (ExeHost::own_block)
  // (own_x: its x then; the block ends once the goal is no longer beyond it)
  // (own_air: the side fields the class changed itself on airborne frames, an odd number of times, bit i as side_sig;
  // looked at on landing: ExeHost::note_own)
  uint8_t own_sig = 0, own_sigm = 0, own_air = 0;
  bool own_ok = false;
  int own_away = 0;
  double own_at = 0, own_x = 0;
  bool started = false, shown = false, lined = false;
  double jumped = 0;             // a `jump` of this think (its height): its speed worked out again in apply with the
                                 // horizontal speed the move ended with (the game caps the whole step)
  double fall_t = 0;             // the air time of the engine's own gravity while walls are off (hodgame::fall)
  hodgame::JumpCache jc;         // (the last jump_speed answer)
  // an `attack own` under way (ExeHost::attack_own / attack_track): its attack (index), the frames since, the state it
  // had (put back in mode 2), the animation the engine played (-1 none); while it runs a second one is refused and the
  // AI's move is held (ExeHost::atk_holds)
  bool atk_on = false;
  uint8_t atk_idx = 0;
  uint32_t atk_t = 0, atk_prev = 0;
  int atk_anim = -1;
  // mode 1, airborne (ExeHost::air_side): the side it went on its last grounded think (or the AI's own turn since),
  // which `move forward` and the side-relative actions keep through the air, and whether it was airborne last think
  // (on landing, the side its own airborne checks left it on is turned back when that was no turn of its own:
  // own_now, set by note_own when it notes one this think). air_st: its state (state_off) on that grounded think
  // (air_st_ok: read), air_mixed: its state was another one on some airborne think since (then nothing is turned back:
  // its turns in another state are its own, ClassInfo::air_noise)
  int ground_side = 0;
  bool was_air = false, own_now = false;
  uint32_t air_st = 0;
  bool air_st_ok = false, air_mixed = false;
  // the AI's `jump` set its speed in the last apply (ExeHost::lifting): on the next think the game still answers
  // "standing" (its airborne flag +294 is the collision's from before that frame's move: in game item 134 the axe
  // knight's think took its ground branch, vx from +0xF3C0, on the frame after the jump while 5-6 px up, and its
  // state-1 check turned it there), though it has left the floor. That think counts as airborne for its walk, its own
  // turns, the hold, ExeHost::air_side, a second jump, the airborne refusal of `attack own` and the on_ground sensor
  bool lift = false;
  // the AI's `jump` is in the air (set by apply with the jump, ended on the first think it stands again without lift,
  // or as it dies): Services::vy_keep
  bool flight = false;
  // its own timers (Services::air_tmr) as the engine left them at the end of its last frame (bit i of tmr_ok: read)
  float tmr_prev[kAirTimers] = {};
  uint8_t tmr_ok = 0;
  // format 2: the velocity setting (move 8, px a frame), its HP at its last think (hit: -1 not read yet), hit this
  // think, and the picture's settings the AI made (for the next ones: harmless keeps its attack value to put back)
  double vel_x = 0, vel_y = 0, hp_last = -1;
  hodai::Rate snd, fx;   // (sound / effect caps: hodai::Rate)
  bool hit = false, harmless = false;
  float attack_kept = 0;
  // ClassInfo::hidden_start: held, its show still held back; held_harm, the engine holds +168 at 0 meanwhile (the
  // value in attack_kept, shared with `harmless`: put back when both are off)
  bool held = false, held_harm = false;
  // `hide` (show 0): the body sprites it hid (they were shown; bit i as ClassInfo::body_a / body_b), shown again by the
  // next `show`; hid: a hide since the last show (AI_ENGINE_SHARED_RULES.md §3, as the DLC engine's hid_mask)
  uint32_t hid_a = 0, hid_b = 0;
  bool hid = false;
  // frdm / thdm / sedm (ClassInfo::dm_sync): the AI's looks for its part, applied by dm_sync every frame (the part may
  // load later, and its placement is rewritten every frame): `offset` (added to its place), `opacity` (its joints'
  // alpha, -1 none), `scale` (-1 none), `rotate` (its angle as the part's u16, when dm_rot_set)
  float dm_ox = 0, dm_oy = 0, dm_scale = -1;
  int dm_alpha = -1;
  bool dm_rot_set = false;
  uint16_t dm_rot = 0;
};

struct ExeHost : hodai::Host, hodgame::Query {
  void* ctx;
  uint8_t* base;
  uint32_t obj;
  Enemy& e;
  const Services& sv;
  const ClassInfo& ci;
  int mode;                                             // MODE_EXTEND / MODE_REPLACE (what jump may do to gravity)
  int8_t wall_c[2] = {-1, -1}, floor_c[2] = {-1, -1};   // (this think's probe answers: left/right, ahead left/right)
  static constexpr int kNoPush = 99;
  int push_c = kNoPush;                                 // (this think's r25: push_up())
  static constexpr uint32_t kNoStage = 1;
  uint32_t st_c = kNoStage;                             // (this think's stage pointer for the cell query: stage())
  int8_t ground_c = -1, done_c = -1;                    // (this think's on_ground and anim_done: one game call each;
                                                        // anim_done asked again after an anim / attack)
  int8_t coll0 = -1;                                    // (+293 as this think found it: walls() notes it at its first
                                                        // call; -1: not noted, +293 unchanged by the AI this think)
  bool pts_c = false;                                   // (this think's points(): read once, the AI never moves them)
  hodgame::Points pts_v;
  double dt = 1.0 / 60;                                 // (this think's dt, as the class's own think got it: think())
  // (the AI view, only with Services::view: each side's probe points and the sight answer, Senses)
  bool tap = false, tapped = false;                     // (wall(): note the point asked while tap)
  double tap_p[2] = {}, wpt[2][2] = {}, lpt[2][2] = {};
  int8_t sight_c = -1;
  ExeHost(void* c, uint8_t* b, uint32_t o, Enemy& en, const Services& s, const ClassInfo& k, int m = MODE_REPLACE)
      : ctx(c), base(b), obj(o), e(en), sv(s), ci(k), mode(m) {}

  double x() { return ldf(base, obj + kPosX); }
  double y() { return ldf(base, obj + kPosY); }
  bool has_target() { return ldf(base, obj + kTgtX) != 0 || ldf(base, obj + kTgtY) != 0; }   // [game: (0,0) = none]
  // The side it faces: its drawn sprite's flip (vt+0x74; ClassInfo::face_list / face_idx, the first of +260 but for
  // boosk's third; right() is the value drawn facing right) for every class whose flip the engine can set: the
  // classes' own turns all draw it, but many never write +120 (inline turns, cyupa's five toggles in its think, succ's
  // flips in its vt+0x6C sub 0x82355E58, pros, the activation-only classes). A class whose side is a field
  // (ClassInfo::face_field: buer, ent) reads that. +120 (in the class's own meaning, ClassInfo::pol120) only when
  // neither can be read or the engine could not turn it (then a turn writes +120 alone, the last resort, and the AI's
  // side follows that)
  // A class whose own code never turns it (ClassInfo::no_turn: boosk, ent): the AI's own side (Enemy::side), once set
  int facing() {
    if (ci.no_turn && e.side) return e.side;
    return class_side();
  }
  // the side as the class shows it (facing() without Enemy::side)
  int class_side() {
    if (ci.face_field || can_flip()) {
      int d = side_now();
      if (d) return d;
    }
    return ldf(base, obj + kFacing) > 0 ? ci.pol120 : -ci.pol120;
  }
  // the side as the class keeps it: its side field's sign (face_field), else its drawn flip; 0 when not known
  int side_now() {
    if (!ci.face_field) return drawn();
    if (!sv.ok || !sv.ok(base, obj + ci.face_field, 4, 4)) return 0;
    float v = ldf(base, obj + ci.face_field);
    return !std::isfinite(v) || v == 0 ? 0 : v > 0 ? 1 : -1;
  }
  // its drawn sprite's flip as its vt+0x74 reads it (1 right, -1 left; 0 when it can't be read or holds neither 0 nor
  // 2, the only values the classes' turns draw)
  int drawn() {
    uint32_t p = sv.spr_get ? flip_sprite(ci.face_list, ci.face_idx) : 0;
    uint32_t v = p ? ld32(base, p + kSprFlip) : 1;
    return v != 0 && v != 2 ? 0 : v == right() ? 1 : -1;
  }
  // the flip value its art is drawn facing right with (ClassInfo::right; the other one while boosk's right_byte is set)
  uint32_t right() {
    uint32_t r = ci.right;
    if (ci.right_byte && sv.ok && sv.ok(base, obj + ci.right_byte, 1, 1) && base[obj + ci.right_byte]) r = r ? 0u : 2u;
    return r;
  }
  // a turn can flip it: its own flips (kind() FN / FLIPS need the flip store), else the face helper (not on a class
  // the helper draws nothing of)
  bool can_flip() { return kind() >= ClassInfo::TURN_FN || (sv.face_to != nullptr && !ci.no_helper); }
  // the flip value drawn facing side d
  uint32_t flip_for(int d) {
    uint32_t r = right();
    return d > 0 ? r : (r ? 0u : 2u);
  }
  // its state field (ClassInfo::state_off) when readable: true and *s
  bool state(uint32_t* s) {
    if (!ci.state_off || !sv.ok || !sv.ok(base, obj + ci.state_off, 4, 4)) return false;
    *s = ld32(base, obj + ci.state_off);
    return true;
  }
  // states (bit n = state n) hold now: no mask, or its state field readable and in it
  bool in_states(uint32_t mask) {
    if (!mask) return true;
    uint32_t s;
    return state(&s) && s < 32 && (mask >> s & 1);
  }
  // how this class is turned now: its own kind when its code was checked (Services::turn_ok) and the sprite calls it
  // needs are there; else the base face helper (a TURN_FN class without its function: its function's flips alone)
  int kind() {
    int k = sv.turn_ok ? ci.turn : int(ClassInfo::TURN_BASE);
    if (k == ClassInfo::TURN_FN && !sv.turn_fn) k = ClassInfo::TURN_FLIPS;
    if (k >= ClassInfo::TURN_FN && (!sv.spr_flip || !sv.spr_get || !sv.call)) k = ClassInfo::TURN_BASE;
    if ((ci.extra & ClassInfo::EXTRA_PROS) && k == ClassInfo::TURN_FLIPS && (!sv.handle_obj || !sv.spr_off || !sv.call2 || !sv.call_data))
      k = ClassInfo::TURN_BASE;
    return k;
  }
  // The AI turns it (face, turn, its moves, patrol; the mode-2 start's line_up) with the code its own class turns with
  // (ClassInfo::turn) when it does not face side d already (facing(): the drawn flip). pros's turn also runs while its
  // "turn again" byte is set (its own early-out is skipped then). Beside the class's own think (mode 1) nothing
  // changes unless the AI turned it
  // (dula00 in its own turn's states 9 / 10, ClassInfo::busy_states: nothing; its toggle at animation 6's midpoint
  // follows, and the hold turns it once they are over: ExeHost::keep_hold)
  // A class whose walk its turn sets (SIGN fields: fm68's vx, the axe knight's +0xF3C0, buer's +0xF3BC) is turned
  // again, though drawn facing d, while that walk goes the other way: its own code re-aimed it (fm68's timer, the axe
  // knight's wall) and would draw it so at its next think's start, before the AI runs (the flicker of game item fm68):
  // the AI's side and the class's walk stay one. A class its own code never turns (ClassInfo::no_turn): only the AI's
  // side (Enemy::side), nothing of the object
  void set_facing(int d) {
    d = d > 0 ? 1 : -1;
    e.ground_side = d;   // (the AI's own side: kept through the air, ahead / air_side)
    if (ci.no_turn) {
      e.side = d;
      return;
    }
    if (d == facing() && walk_agrees(d) && !pros_force()) return;
    if (ci.busy_states && in_states(ci.busy_states)) return;
    turn_to(d);
  }
  // its SIGN fields and its walk field (ClassInfo::walk_off, in their states, readable, non-zero) all go to side d
  // (true without any); only when its own turn code is in use (they are written by it). Airborne (air_gate): true, the
  // walk not being what moves it there (the axe knight's preamble zeroes vx in the air, 0x822F346C; fm68's and the axe
  // knight's checks turn their walk every airborne frame); not so for evil, whose walk is airborne (own_wall_only).
  // True too toward the side its own wall turn turned it away from while that block holds (block_holds): its walk is
  // not turned back toward the wall (evil bounced again at its landing so)
  bool walk_agrees(int d) {
    if (!own_code() || air_gate() || block_holds(d)) return true;
    if (ci.walk_off && in_states(ci.walk_states) && sv.ok(base, obj + ci.walk_off, 4, 4)) {
      float v = ldf(base, obj + ci.walk_off);
      if (std::isfinite(v) && v != 0 && (v > 0) != (d > 0)) return false;
    }
    for (const ClassInfo::Side& s : ci.side) {
      if (!s.off || s.kind != ClassInfo::SIDE_SIGN || !in_states(s.states)) continue;
      if (!sv.ok(base, obj + s.off, 4, 4)) continue;
      float v = ldf(base, obj + s.off);
      if (std::isfinite(v) && v != 0 && (v > 0) != (d > 0)) return false;
    }
    return true;
  }
  // its own turn code is in use (its sites checked, the calls it needs there): what that code writes with the flip
  // may be written. A TURN_FN class whose function's own words did not check out (Services::turn_fn null) is not:
  // its flips alone, none of the function's fields
  bool own_code() {
    int k = kind();
    if (k == ClassInfo::TURN_BASE) return false;
    if (ci.turn == ClassInfo::TURN_FN) return sv.turn_fn != nullptr;
    return k == ci.turn;
  }
  // The turn: the class's own (kind()), then what its turn writes with the flip (ClassInfo::side, tied to the side it
  // now keeps: its drawn flip, or for buer its side field, which the stores are); NEG / ZERO / SET / SUB and YA_SK7's
  // clear only when the side really changed (never from +120, which those classes' turns do not write); then the axe
  // knight's and maze's preamble. A TURN_FN class whose function was checked but can't be called (a sprite it flips
  // missing, its fields not readable) gets its flips, the side field the function writes (frank +0xF3F0, the dm
  // classes +0xF3C0) and the dm classes' object as the function writes it (ExeHost::dm_part, only when that object
  // passes the function's checks); a function not checked: its flips alone
  void turn_to(int d) {
    int k = kind(), before = side_now();
    bool own = own_code(), turned = true, fallback = false;
    if (k == ClassInfo::TURN_FN) {
      if (!turn_fn(d)) {   // (its sprites not all there: the flips, then its side field and object below)
        flips(d);
        fallback = true;
      }
    } else if (k == ClassInfo::TURN_FLIPS) {
      if (ci.extra & ClassInfo::EXTRA_PROS) turned = pros_turn(d);
      else flips(d);
    } else {   // TURN_FACE, TURN_BASE
      face_helper(d);
      if (ci.copy_b0 && k == ClassInfo::TURN_FACE) copy_b0();
    }
    if (own && turned) {   // (its own turn code in use: what that code writes with it)
      // (the side as it keeps it: a drawn class's fields only once it is drawn facing d; a field class's fields are
      // its turn, from the side it had)
      int after = ci.face_field ? d : drawn();
      bool changed = ci.face_field ? before != 0 && before != d : before && after && before != after;
      if (after == d) side_stores(d, changed);
      if (after == d && fallback && (ci.extra & ClassInfo::EXTRA_DM_PART)) dm_part(d);
      if (changed && (ci.extra & ClassInfo::EXTRA_CLR_PENDING) && sv.ok(base, obj + kSk7Pending, 1, 1))
        base[obj + kSk7Pending] = 0;                                    // (YA_SK7 0x822EBED4)
      // (buer's table only in its states 2 / 3: the bne at 0x822C9E18 skips the flip and the table together)
      if (changed && (ci.extra & ClassInfo::EXTRA_BUER) && in_states(ci.pc_states)) buer_table();
    }
    if (ci.axe_sync) axe_sync();
    if (ci.maze_sync) maze_sync();
  }
  // the fields its own turn writes with the flip (ClassInfo::side), each only when readable and in its states:
  // halfh's walking direction +0xF58C (0x82323F5C: +1.0 with flip 0, -1.0 with flip 2), syoku's +0xF3B8 (its
  // activation 0x8235A4D8: +1.0 with flip 0), succ's +0xF40C (its flips in 0x82355E58: 0x823563A0 / 0x82356694, +1.0
  // with flip 2), oferia's side +0xF57C (as its think's preamble 0x82340F18..0x82340F3C derives it: 1.0 when the flip
  // is not 0), wdrag's +0xF3AC (its activation 0x82368610: the flip value), sakyu's +0xF3CC (its turns 0x82348178 /
  // 0x82348190, 0x82347900 / 0x8234791C: the flip value), frank's +0xF3F0 / the dm classes' +0xF3C0 (their
  // functions'), evil's speed +0xF3C8 negated (0x822DDB0C..0x822DDB38), fm68's walk vx in its states 0 and 1 (its
  // think flips by vx in both, 0x822DF778 / 0x822DF780 .. 0x822DF804), its re-aim timer +0xF3CC = 0.0 in state 1 (its
  // wall turn 0x822E0504..0x822E0540) and its wander timer +0xF3BC = 4.0 in state 0 (its state-0 turn sub_822E0018,
  // 0x822E0108..0x822E0168: vx negated, +0xF3BC = 4.0), the axe knight's walk direction +0xF3C0 in its walk state 1
  // (its wall turn 0x822F3738..0x822F376C; its preamble walks vx = +0xF3C0 * +0xF400, 0x822F33A4..0x822F34A4, and
  // state 1 faces by vx, 0x822F37C4) and 5.0 off its turn timer +0xF3FC there (both of its state-1 turns take it:
  // the timer turn 0x822F36C8..0x822F372C, the wall turn 0x822F3738..0x822F3784), pros's facing vector +0x127E8 (its
  // turn sub_82346618 writes it; ExeHost::pros_turn already has), buer's direction +0xF3BC and vx (its turn
  // 0x822C9D6C..0x822C9E0C)
  void side_stores(int d, bool changed) {
    for (const ClassInfo::Side& s : ci.side) {
      if (!s.off || !in_states(s.states)) continue;
      if (s.kind == ClassInfo::SIDE_U8L) {
        if (sv.ok(base, obj + s.off, 1, 1)) base[obj + s.off] = d > 0 ? 0 : 1;
        continue;
      }
      if (!sv.ok(base, obj + s.off, 4, 4)) continue;
      float v = ldf(base, obj + s.off);
      switch (s.kind) {
        case ClassInfo::SIDE_F32: stf(base, obj + s.off, d > 0 ? 1.0f : -1.0f); break;
        case ClassInfo::SIDE_FLIP: st32(base, obj + s.off, flip_for(d)); break;
        case ClassInfo::SIDE_SIGN:
          if (std::isfinite(v) && v != 0) stf(base, obj + s.off, d > 0 ? std::fabs(v) : -std::fabs(v));
          break;
        case ClassInfo::SIDE_NEG:
          // (its walk field in its states, evil's +0xF3C8 in state 1: its bounce turns that and vx and draws nothing, so
          // the walk can go the other way than it is drawn; it is turned to side d, with vx as the bounce turns it,
          // 0x822DD770..0x822DD7EC, whether or not the drawn side changed)
          // (not toward the side its own wall turn turned it away from while that block holds: block_holds)
          if (s.off == ci.walk_off && in_states(ci.walk_states)) {
            if (std::isfinite(v) && v != 0 && (v > 0) != (d > 0) && !block_holds(d)) {
              stf(base, obj + s.off, -v);
              float vx = ldf(base, obj + kVelX);
              if (std::isfinite(vx) && vx != 0 && (vx > 0) != (d > 0)) stf(base, obj + kVelX, -vx);
            }
          } else if (changed && std::isfinite(v)) {
            stf(base, obj + s.off, -v);
          }
          break;
        case ClassInfo::SIDE_ZERO: if (changed) stf(base, obj + s.off, 0.0f); break;
        case ClassInfo::SIDE_SET: if (changed) stf(base, obj + s.off, s.k); break;
        case ClassInfo::SIDE_SUB: if (changed && std::isfinite(v)) stf(base, obj + s.off, v - s.k); break;
      }
    }
  }
  // the dm classes' object (obj+0xF3A8) as sub_8234EEB8 writes it (0x8234EF3C..0x8234EF9C: facing right +0x28 = 1 and
  // +0x10 bit 0 set, left +0x28 = 0 and the bit cleared), for the fallback when the function could not be called;
  // only on an object that passes the checks turn_fn makes before it calls the function (non-null, kDmPartRead bytes
  // readable)
  void dm_part(int d) {
    if (!sv.ok(base, obj + kDmPart, 4, 4)) return;
    uint32_t q = ld32(base, obj + kDmPart);
    if (!q || !sv.ok(base, q, kDmPartRead, 4)) return;
    st32(base, q + 0x28, d > 0 ? 1u : 0u);
    uint32_t f = ld32(base, q + 0x10);
    st32(base, q + 0x10, d > 0 ? f | 1u : f & ~1u);
  }
  // buer's turn's last store (0x822C9E44..0x822C9E5C): its five entries from +0xF3EC, +0x14 = +0xC and +0x18 = 0.0
  // (stride 0x18). The wall hit's sparks and sound after it (0x822C9E60..0x822C9F28) are the wall's, not done
  void buer_table() {
    if (!sv.ok(base, obj + kBuerTable, kBuerTableEnd - kBuerTable, 4)) return;
    for (uint32_t i = 0, a = obj + kBuerTable; i < 5; i++, a += 0x18) {
      st32(base, a + 0x14, ld32(base, a + 0xC));
      stf(base, a + 0x18, 0.0f);
    }
  }
  // sub_82242A88(obj, &point) with a point kFacePoint px beside it (it faces the point when |dx| > 1e-5: +120/+124 =
  // (+-1, 0), the first sprite of +260 flipped through its vt+0x70: 2 toward a point on the right). The point is on
  // side d for a class drawn facing right with flip 2, on the other side for halfh / syoku (flip 0 is their right),
  // so it is drawn facing d; +120 then given the class's own meaning (ClassInfo::pol120: halfh's > 0 is left), its
  // magnitude kept. The helper does nothing with no sprite in +260, and nothing is called without the helper or room:
  // then, as the last resort, +120's sign alone, so the AI's side still follows (nothing is drawn differently). On a
  // class it draws nothing of (ClassInfo::no_helper: boosk, buer, ent) nothing at all
  void face_helper(int d) {
    if (ci.no_helper) return;
    uint8_t pt[8];
    auto put = [&](int o, float f) { uint32_t u; memcpy(&u, &f, 4); u = __builtin_bswap32(u); memcpy(pt + o, &u, 4); };
    int ps = ci.right == 2 ? d : -d;
    double px = x() + ps * kFacePoint, py = y();
    bool called = false;
    // (called only on a believable +260 whose first sprite's vt+0x70 is the known store: the helper flips it)
    if (sv.face_to && sv.call_data && flip_sprite(kSprites) && std::isfinite(px) && std::isfinite(py)) {
      put(0, float(px));
      put(4, float(py));
      uint64_t args[2] = {obj, kArgData}, r = 0;
      called = sv.call_data(ctx, base, sv.face_to, args, 2, nullptr, pt, 8, &r);
    }
    int want = d * ci.pol120;
    if (!called || (ldf(base, obj + kFacing) > 0) != (want > 0)) {
      float m = std::fabs(ldf(base, obj + kFacing));
      if (!(m > 0) || !std::isfinite(m)) m = 1.0f;
      stf(base, obj + kFacing, want > 0 ? m : -m);
    }
  }
  // cyupa: right after its face call, +260's first flip (vt+0x74) onto +244's first (vt+0x70), 0x822FE2C4..0x822FE2F8
  void copy_b0() {
    uint32_t a = sv.spr_get ? flip_sprite(kSprites) : 0, b = flip_sprite(kSprites2);
    if (a && b && sv.spr_flip) call_flip(b, ld32(base, a + kSprFlip));
  }
  // the flip store through the sprite's own vt+0x70 (sub_8225C258: checked by flip_sprite)
  void call_flip(uint32_t p, uint32_t flip) {
    uint64_t args[2] = {p, flip}, r = 0;
    sv.call(ctx, base, sv.spr_flip, args, 2, nullptr, &r);
  }
  // the sprites a list holds (0: none, or a list not believed: more than kSprListMax, misaligned, not readable; a list
  // past the bytes the proxy checks, buer's at +0xF3A8, is checked readable first)
  uint32_t list_count(uint32_t list) {
    if (list + 12 > kObjRead && (!sv.ok || !sv.ok(base, obj + list + 4, 8, 4))) return 0;
    uint32_t b = ld32(base, obj + list + 4), en = ld32(base, obj + list + 8);
    if (!b || en < b || (en - b) % 4 || (en - b) / 4 > kSprListMax) return 0;
    return (en - b) / 4;
  }
  // the sprites of `mask` (bit i = sprite i; ClassInfo::kAll every one, as an activation's loop) that are there and
  // whose flip may be set, flipped to `flip`
  void flip_list(uint32_t list, uint32_t mask, uint32_t flip) {
    if (!mask || !sv.spr_flip) return;
    uint32_t n = list_count(list), lim = mask == ClassInfo::kAll ? n : (n < 32 ? n : 32);
    for (uint32_t i = 0; i < lim; i++)
      if (mask == ClassInfo::kAll || (mask >> i & 1))
        if (uint32_t p = flip_sprite(list, i)) call_flip(p, flip);
  }
  // an inline (or activation) turn's flips: the sprites of pa / pb that are there, drawn facing d; and of pc in the
  // list pc_list in its states pc_states (buer's second sprite of +0xF3A8 in states 2 / 3, 0x822C9DA4..0x822C9E40)
  void flips(int d) {
    uint32_t f = flip_for(d);
    flip_list(kSprites, ci.pa, f);
    flip_list(kSprites2, ci.pb, f);
    if (ci.pc_list && in_states(ci.pc_states)) flip_list(ci.pc_list, ci.pc, f);
  }
  // The class's own turn function (side in f1: +-1.0, as its own callers pass it, e.g. frank 0x82316400 / 0x82318080,
  // sedm 0x8234EEA4). It flips its sprites without looking (frank: +260's first two and +244's first; the dm classes
  // +260's and +244's first) and the dm classes write the object at obj+0xF3A8: called only when every one of them is
  // there (a flip_sprite each, the fields and that object readable), else false and nothing is called
  bool turn_fn(int d) {
    if (!sv.turn_fn) return false;
    for (uint32_t i = 0; i < 32; i++) {
      if ((ci.pa >> i & 1) && !flip_sprite(kSprites, i)) return false;
      if ((ci.pb >> i & 1) && !flip_sprite(kSprites2, i)) return false;
    }
    if (!sv.ok(base, obj + kDmPart, 0xF3F4 - kDmPart, 4)) return false;   // (its fields: +0xF3A8 .. +0xF3F0)
    if (ci.extra & ClassInfo::EXTRA_DM_PART) {
      uint32_t q = ld32(base, obj + kDmPart);
      if (!q || !sv.ok(base, q, kDmPartRead, 4)) return false;
    }
    uint64_t args[1] = {obj}, r = 0;
    double side = d > 0 ? 1.0 : -1.0;
    return sv.call(ctx, base, sv.turn_fn, args, 1, &side, &r);
  }
  // pros's "turn again" byte (+0x12808), when its turn is its own and the byte can be read
  bool pros_force() {
    return (ci.extra & ClassInfo::EXTRA_PROS) && kind() == ClassInfo::TURN_FLIPS &&
           sv.ok(base, obj + kProsDir, kProsEnd - kProsDir, 4) && base[obj + kProsForce] != 0;
  }
  // pros's own turn sub_82346618, copied with the side the AI chose (its own picks the side of its target, read through
  // the handle +0x128B4, so it can't be called for side d). Its stores in its order: the early-out (the first sprite
  // already drawn facing d and +0x12808 clear: nothing); +244's sprites 0..3 and +260's 0, 1, 2 and 4 (each one there)
  // flipped through their vt+0x70; the object its activation built (+0x1281C's handle through sub_82232BA0, when it is
  // that object: readable, sub_82250A78's vtable at +0 and +0x3C, +0x70 = 0x10 as the activation set it) gets the flip
  // in its byte +0x6C; +0x127E8 = (+-1.0, 0.0); sub_82281500(obj, -+10.0, 0.0, 4) places +260's fifth sprite (only when
  // there, with the sprite vt+0x38 the tools know: sub_82240070 checks the index itself); +0x12808 = 0. Then, as its
  // state 6 does when its turn answers "turned" (0x8234402C..0x823440C4), in that state its walk: velocity +128/+132 =
  // +0x127E8 * +0x127F0 (so it walks the way it now faces). False when it did not turn (its early-out, or nothing there)
  bool pros_turn(int d) {
    uint32_t a0 = sv.spr_get ? flip_sprite(kSprites) : 0, f = flip_for(d);
    if (!a0 || !sv.ok(base, obj + kProsDir, kProsEnd - kProsDir, 4)) return false;
    if (ld32(base, a0 + kSprFlip) == f && !base[obj + kProsForce]) return false;
    flip_list(kSprites2, 0xF, f);
    flip_list(kSprites, 0x17, f);
    uint32_t h = ld32(base, obj + kProsPart);
    if (h != 0xFFFFFFFFu) {
      uint8_t hd[4] = {uint8_t(h >> 24), uint8_t(h >> 16), uint8_t(h >> 8), uint8_t(h)};
      uint64_t args[1] = {kArgData}, q = 0;
      if (sv.call_data(ctx, base, sv.handle_obj, args, 1, nullptr, hd, 4, &q) && q && q < 0x100000000ull &&
          sv.ok(base, uint32_t(q), kProsPartSize, 4) && ld32(base, uint32_t(q)) == kProsPartVt &&
          ld32(base, uint32_t(q) + 0x3C) == kProsPartVt2 && ld32(base, uint32_t(q) + 0x70) == 0x10)
        base[uint32_t(q) + kProsPartFlip] = uint8_t(f);
    }
    stf(base, obj + kProsDir, d > 0 ? 1.0f : -1.0f);
    stf(base, obj + kProsDir + 4, 0.0f);
    if (offset_sprite(kSprites, 4)) {
      uint64_t a4[4] = {obj, 0, 0, 4}, r = 0;   // (r3 the object, r6 the index; f1 / f2 the offset)
      sv.call2(ctx, base, sv.spr_off, a4, 4, d > 0 ? -kProsPartX : kProsPartX, 0.0, &r);
    }
    base[obj + kProsForce] = 0;
    uint32_t st;
    if (sv.ok(base, obj + kProsState, 4, 4) && (st = ld32(base, obj + kProsState)) == kProsWalkState) {
      float sp = ldf(base, obj + kProsSpeed);
      if (std::isfinite(sp)) {
        stf(base, obj + kVelX, float(clampv(ldf(base, obj + kProsDir) * sp)));
        stf(base, obj + kVelY, float(clampv(ldf(base, obj + kProsDir + 4) * sp)));
      }
    }
    return true;
  }
  // sprite i of a list is there and its vt+0x38 is the offset store the tools know (sub_8223F8C8: what sub_82240070
  // calls to place it)
  bool offset_sprite(uint32_t list, uint32_t i) {
    if (i >= list_count(list) || !sv.ok(base, ld32(base, obj + list + 4) + 4 * i, 4, 4)) return false;
    uint32_t p = ld32(base, ld32(base, obj + list + 4) + 4 * i);
    if (!p || !sv.ok(base, p, 0x18, 4)) return false;
    uint32_t vt = ld32(base, p);
    return vt && sv.ok(base, vt + 0x38, 4, 4) && ld32(base, vt + 0x38) == kFnSprOffBox;
  }
  // sprite 0 of +260's world position (sub_822400E0(out, obj, 0, 0)), false when not asked
  bool first_pos(float* px, float* py) {
    if (!sv.spr_pos || !sv.call_data) return false;
    uint8_t out[8] = {};
    uint64_t pa4[4] = {kArgData, obj, 0, 0}, r = 0;
    if (!sv.call_data(ctx, base, sv.spr_pos, pa4, 4, nullptr, out, 8, &r)) return false;
    uint32_t u;
    memcpy(&u, out, 4); u = __builtin_bswap32(u); memcpy(px, &u, 4);
    memcpy(&u, out + 4, 4); u = __builtin_bswap32(u); memcpy(py, &u, 4);
    return std::isfinite(*px) && std::isfinite(*py);
  }
  // The axe knight's think's preamble (0x822F3324..0x822F35B4), which its think runs every frame before anything else:
  // its side factor +0xF3F0 = 1.0 when the first sprite's flip (vt+0x74) is non-zero, else -1.0; while it holds its
  // shield (+0xF3E8), the shield's place +0xF3B8 = the first sprite's world position (sub_822400E0(out, obj, 0, 0))
  // plus (side * 10, 0), the first sprite of +244 placed there (sub_82271ED0(obj, obj + 0xF3B8, 0, 1): its x offset
  // +0x10 becomes +-10, what round 41's stopgap matched in game) and, whenever +244 is not empty (0x822F3584..
  // 0x822F35B0, placed or not), flipped as the first of +260 (vt+0x70). Run after
  // every turn of the engine's (beside its think, mode 1, so the frame drawn right away is what its think makes of it
  // next frame) and every think in mode 2, where its think does not run and nothing else places the shield. Nothing at
  // all unless its preamble and the place calls were checked (Services::sync_ok). The preamble's velocity part
  // (0x822F3358..0x822F3490: its own gravity while airborne) is not turning: not done here
  void axe_sync() {
    uint32_t a = sv.sync_ok && sv.spr_get ? flip_sprite(kSprites) : 0;
    if (!a || !sv.ok(base, obj + kAxeShieldAt, kAxeSide + 4 - kAxeShieldAt, 4)) return;
    uint32_t flip = ld32(base, a + kSprFlip);
    float side = flip ? 1.0f : -1.0f;
    stf(base, obj + kAxeSide, side);
    if (!base[obj + kAxeShieldOn]) return;
    float px, py;
    if (sv.spr_place && offset_sprite(kSprites2, 0) && first_pos(&px, &py)) {
      stf(base, obj + kAxeShieldAt, px + side * float(kAxeShieldX));
      stf(base, obj + kAxeShieldAt + 4, py);
      uint64_t sa[4] = {obj, obj + kAxeShieldAt, 0, 1}, r = 0;
      sv.call(ctx, base, sv.spr_place, sa, 4, nullptr, &r);
    }
    if (uint32_t b = flip_sprite(kSprites2)) if (sv.spr_flip) call_flip(b, flip);
  }
  // maze's think's preamble (0x82332354..0x8233260C, every frame before its state switch): flip = the first sprite's
  // vt+0x74; its side factor +0xF4A8 = 1.0 (0x82102FDC) when flip is not 0, else -1.0 (0x821030C8); +260's third
  // sprite placed at (the first sprite's world x - side * 3.0, its world y) (sub_822400E0 twice, vsubfp128,
  // sub_82271ED0(obj, &point, 2, 0)); every sprite of +244, and of +260 from the second on, flipped 0 then, when the
  // side is below 0.0, 2 (vt+0x70: the end value is what is drawn, so it is set once). Run as axe_sync: after every
  // turn of the engine's and every think in mode 2, only with Services::sync_ok. Its first part (+0xF474 = the target
  // position +0x60) is not turning: not done here
  void maze_sync() {
    uint32_t a = sv.sync_ok && sv.spr_get ? flip_sprite(kSprites) : 0;
    if (!a || !sv.ok(base, obj + kMazeSide, 4, 4)) return;
    float side = ld32(base, a + kSprFlip) ? 1.0f : -1.0f;
    stf(base, obj + kMazeSide, side);
    float px, py;
    if (sv.spr_place && offset_sprite(kSprites, 2) && first_pos(&px, &py)) {
      uint8_t pt[8];
      float qx = px - side * float(kMazePartX);
      uint32_t u;
      memcpy(&u, &qx, 4); u = __builtin_bswap32(u); memcpy(pt, &u, 4);
      memcpy(&u, &py, 4); u = __builtin_bswap32(u); memcpy(pt + 4, &u, 4);
      uint64_t sa[4] = {obj, kArgData, 2, 0}, r = 0;
      sv.call_data(ctx, base, sv.spr_place, sa, 4, nullptr, pt, 8, &r);
    }
    uint32_t f = side < 0 ? 2u : 0u;
    flip_list(kSprites2, ClassInfo::kAll, f);
    flip_list(kSprites, ClassInfo::kAll & ~1u, f);
  }
  // frdm / thdm / sedm (ClassInfo::dm_sync, with Services::dm_ok): its part object when it is there and loaded (+8 3:
  // what its think, its draw and its touch box wait for), its fields and the part readable; else 0
  uint32_t dm_part_obj() {
    if (!ci.dm_sync || mode != MODE_REPLACE || !sv.dm_ok || !sv.ok(base, obj + kDmFields, kDmFieldsEnd - kDmFields, 4))
      return 0;
    uint32_t q = ld32(base, obj + kDmPart);
    return q && sv.ok(base, q, kDmPartSize, 4) && ld32(base, q + kDmLoad) == 3 ? q : 0;
  }
  // What its think does every frame for its part (thdm 0x8235FB24..0x8235FC80; frdm 0x8231CE14.., sedm 0x8234E2E4..: the
  // same values), run after every mode-2 think, where its think does not run: the part placed at its position + (0, -40)
  // + the bob +0xF3D4 (ints rounded as fctiwz of x + 0.5, the floats from them), +260's first sprite's offset (0, -45) +
  // the bob (what its vt+0x38 sub_8223F8C8 stores, only when that is its vt+0x38), then, only while the part is shown
  // (+0x14), its touch latch sub_82360348 (it arms the joints' damage boxes on a player's touch, as its think does;
  // hidden or held back, never armed), then sub_823CEEA0(part, dt): a pending request applied and its animation stepped.
  // Velocity, facing and the bob's own motion stay out (its acceleration, speed cap and state tails are not run)
  void dm_sync() {
    uint32_t q = dm_part_obj();
    if (!q) return;
    float bx = ldf(base, obj + kDmBob), by = ldf(base, obj + kDmBob + 4);
    if (!std::isfinite(bx) || !std::isfinite(by)) bx = by = 0.0f;
    // (the AI's `offset`: part and +260[0] moved together, before the rounding)
    const float px = (ldf(base, obj + kPosX) + 0.0f) + bx + e.dm_ox, py = (ldf(base, obj + kPosY) + kDmPartY) + by + e.dm_oy;
    if (std::isfinite(px) && std::isfinite(py) && std::fabs(px) < 1e7f && std::fabs(py) < 1e7f) {
      const int32_t ix = int32_t(px + 0.5f), iy = int32_t(py + 0.5f);   // (fctiwz: toward zero)
      st32(base, q + kDmIntX, uint32_t(ix));
      st32(base, q + kDmIntX + 4, uint32_t(iy));
      stf(base, q + kDmPosX, float(ix));
      stf(base, q + kDmPosX + 4, float(iy));
    }
    if (offset_sprite(kSprites, 0)) {
      uint32_t p = ld32(base, ld32(base, obj + kSprites + 4));
      stf(base, p + kSprOffX, bx + 0.0f + e.dm_ox);
      stf(base, p + kSprOffX + 4, (by + kDmSprY) + kDmPartY + e.dm_oy);
    }
    dm_looks(q);
    uint64_t r = 0;
    if (base[q + kDmShown] && !base[obj + kDying]) {
      uint64_t la[1] = {obj};
      sv.call(ctx, base, sv.dm_latch, la, 1, nullptr, &r);
    }
    double t = dt > 0 && dt < 1 ? dt : 1.0 / 60;
    uint64_t sa[1] = {q};
    sv.call(ctx, base, sv.dm_step, sa, 1, &t, &r);
  }
  // the AI's `opacity` / `scale` / `rotate` on the part (Services::dm_look; Enemy::dm_alpha / dm_scale / dm_rot), every
  // frame before its step (whose pose solve and draw read them): its joints' alpha bytes (RGB kept; nothing else
  // rewrites them after the load, but a write before the part loads is lost), its scale x and y, its angle
  void dm_looks(uint32_t q) {
    if (!sv.dm_look) return;
    if (e.dm_alpha >= 0) {
      const uint32_t d = ld32(base, q + kDmData), v = ld32(base, q + kDmJoints);
      const uint32_t n = d && sv.ok(base, d + kDmDataJoints, 1, 1) ? base[d + kDmDataJoints] : 0;
      if (n && v && sv.ok(base, v, n * 4, 4))
        for (uint32_t i = 0; i < n; i++) {
          const uint32_t j = ld32(base, v + 4 * i);
          if (j && sv.ok(base, j, kDmJointColor + 4, 4)) base[j + kDmJointColor + 3] = uint8_t(e.dm_alpha);
        }
    }
    if (e.dm_scale >= 0) {
      stf(base, q + kDmScale, e.dm_scale);
      stf(base, q + kDmScale + 4, e.dm_scale);
    }
    if (e.dm_rot_set) st16(base, q + kDmAngle, e.dm_rot);
  }
  // the demons' looks are kept for their part (ClassInfo::dm_sync, its placement checked): offset needs only that,
  // opacity / scale / rotate also Services::dm_look
  bool dm_looks_on() const { return ci.dm_sync && mode == MODE_REPLACE && sv.dm_ok; }
  // `anim N` / `attack N` on frdm / thdm / sedm: a part request as its handlers write it on entry (thdm 0x823617D0..
  // 0x823617F4): +0x6C N, +0x70 0, +0x74 2 looped / 0 once (loop < 0: as its own code plays N, ClassInfo::loop, else
  // looped), +0x78 0, +0x10 |= 4, +0x48 &= ~0xE; applied by dm_sync's part step this frame. Refused (false, nothing
  // written) when the part is not there or loaded, or N is not one of its animations (sub_823D13F8 ignores those). Not
  // forced, N is already its animation (applied or pending) and still running (looped, or not ended): nothing, as
  // SetAnimation's force 0 (Services::anim_keep). +260's first sprite as its handlers play it beside: animation 1 with
  // the dive (4) and death (6), 0 with the hover (0), looped, force 0
  bool dm_request(int n, int loop, bool force) {
    uint32_t q = dm_part_obj();
    if (!q || n < 0) return false;
    uint32_t d = ld32(base, q + kDmData);
    if (!d || !sv.ok(base, d + kDmDataCount, 1, 1) || n >= int(base[d + kDmDataCount])) return false;
    const uint32_t fl = ld32(base, q + kDmFlags), st = ld32(base, q + kDmStep);
    if (!force) {
      if ((fl & 4) && ld32(base, q + kDmReq) == uint32_t(n)) return true;
      if (!(fl & 4) && ld32(base, q + kDmApplied) == uint32_t(n) && ((ld32(base, q + kDmApFlags) & 2) || !(st & 2))) return true;
    }
    if (loop < 0) loop = n < 16 && ci.loop[n] >= 0 ? ci.loop[n] : 1;
    st32(base, q + kDmReq, uint32_t(n));
    st32(base, q + kDmReq + 4, 0);
    st32(base, q + kDmReq + 8, loop ? 2u : 0u);
    base[q + kDmReq + 0xC] = 0;
    st32(base, q + kDmFlags, fl | 4u);
    st32(base, q + kDmStep, st & ~0xEu);
    done_c = -1;
    if (n == 4 || n == 6) play(1, 1, false);
    else if (n == 0) play(0, 1, false);
    return true;
  }
  // anim_done on frdm / thdm / sedm: the part's animation ended (a once: its step's "ended" bit 2; looped: a cycle's
  // end, bit 4 "wrapped", which each step clears first), none pending; -1 when the part can't be asked
  int dm_done() {
    uint32_t q = dm_part_obj();
    if (!q) return -1;
    if (ld32(base, q + kDmFlags) & 4) return 0;
    const uint32_t st = ld32(base, q + kDmStep);
    return (ld32(base, q + kDmApFlags) & 2) ? ((st & 4) ? 1 : 0) : ((st & 2) ? 1 : 0);
  }
  // its part's visible byte (+0x14), with a show or hide of its body: false when the part is not there or loaded
  bool dm_show(bool on) {
    uint32_t q = dm_part_obj();
    if (!q) return false;
    base[q + kDmShown] = on ? 1 : 0;
    return true;
  }
  // the drawn side lined up with +120 (in the class's own meaning) at the mode-2 start (the class's own think, which
  // would turn it, does not run)
  void line_up() {
    int dr = side_now(), want = ldf(base, obj + kFacing) > 0 ? ci.pol120 : -ci.pol120;
    if (dr && dr != want) turn_to(want);
  }
  // the class's side fields as they are now (bit i of *m: side[i] holds a side; of the result: it says left), the
  // hold's record of them (ExeHost::keep_hold): a sign for the float kinds (0 none), the flag for U8L, the flip for
  // FLIP; the timers (ZERO, SET, SUB) and fields not readable or out of their states say nothing
  uint8_t side_sig(uint8_t* m) {
    uint8_t sig = 0;
    *m = 0;
    for (int i = 0; i < ClassInfo::kSides; i++) {
      const ClassInfo::Side& s = ci.side[i];
      if (!s.off || s.kind == ClassInfo::SIDE_ZERO || s.kind == ClassInfo::SIDE_SET || s.kind == ClassInfo::SIDE_SUB ||
          !in_states(s.states))
        continue;
      if (s.kind == ClassInfo::SIDE_U8L) {
        if (!sv.ok(base, obj + s.off, 1, 1)) continue;
        *m |= uint8_t(1 << i);
        if (base[obj + s.off]) sig |= uint8_t(1 << i);
        continue;
      }
      if (!sv.ok(base, obj + s.off, 4, 4)) continue;
      if (s.kind == ClassInfo::SIDE_FLIP) {
        *m |= uint8_t(1 << i);
        if (ld32(base, obj + s.off) != right()) sig |= uint8_t(1 << i);
        continue;
      }
      float v = ldf(base, obj + s.off);
      if (!std::isfinite(v) || v == 0) continue;
      *m |= uint8_t(1 << i);
      if (v < 0) sig |= uint8_t(1 << i);
    }
    return sig;
  }
  // the hold's record: the side fields and the state as they are now. While the class is in a state of its own turn
  // (ClassInfo::busy_states: dula00's 9 / 10, where an AI turn waits) the state is not noted (kHoldBusy): it is noted
  // once the class is out of them, so its own way out of its turn (10 to 7) does not end the hold before it turned
  static constexpr uint32_t kHoldBusy = 0xFFFFFFFEu;
  bool busy() { return ci.busy_states && in_states(ci.busy_states); }
  void note_hold() {
    e.hold_sig = side_sig(&e.hold_sigm);
    uint32_t s = 0;
    e.hold_state = busy() ? kHoldBusy : state(&s) ? s : 0xFFFFFFFFu;
  }
  // Mode 1, the side the AI chose with face / turn (Enemy::hold), right after the class's own think (think() calls it
  // before the AI's step, so the time its own think's turn-back is drawn is as short as it can be). The hold ends:
  // - with the AI state, or a move of the AI that faces it by itself (chase, flee, home, approach; patrol has pdir);
  // - when the class turned itself with its own turn: one of the fields its turn writes (ClassInfo::side: a walk
  //   direction, a speed, a kept flip, pros's facing vector +0x127E8, which its own turn toward its target in its
  //   state 6 sets) now says another side than the hold left it, or its state (state_off) moved on (the axe knight's
  //   attack, fm68's jump): its movement logic wins, never fought (halfh's timer turn, evil's speed, pros's turn);
  // - not while the class is in its own turn's states (dula00 9 / 10): the hold waits there and turns it once they
  //   are over (its state noted then, ExeHost::note_hold);
  // else, when the class's own think drew it the other way (one that faces toward its target every frame), it is
  // turned back with its own turn code. A class whose turn sets its walk (fm68, the axe knight, evil, buer, halfh)
  // keeps the side by itself, so nothing is turned back there; boosk and ent are never turned (ClassInfo::no_turn)
  // Airborne (air_gate) a side field the class changed does not end it: the axe knight's and fm68's checks turn their
  // walk every airborne frame (no floor ahead in the air), which is not a turn of theirs (R47H 3: a `face right` then
  // hops lost the hold on the first airborne frame). A state change still ends it; on landing set_facing turns its walk
  // back to the held side (walk_agrees). evil's airborne bounces are its own turns and end it (own_wall_only)
  void keep_hold() {
    if (!e.hold) return;
    bool self = e.move == 1 || e.move == 2 || e.move == 4 || e.move == 5 || e.move == 6;
    if (mode != MODE_EXTEND || self || e.vm.entered != e.hold_at) {
      e.hold = 0;
      return;
    }
    uint8_t m = 0, sig = side_sig(&m);
    if (e.hold_state == kHoldBusy) {   // (chosen in its own turn's states: waits until it is out of them)
      if (busy()) return;
    } else {
      uint32_t s = 0, st = state(&s) ? s : 0xFFFFFFFFu;
      if ((((sig ^ e.hold_sig) & m & e.hold_sigm) && !air_gate()) || st != e.hold_state) {
        e.hold = 0;
        return;
      }
    }
    set_facing(e.hold);
    note_hold();
  }
  // Mode 1, right after the class's own think (before keep_hold): did the class turn itself at a wall or a ledge? Only
  // for a class whose own wall / ledge turns write a side field and that collides (ClassInfo::own_turns). One of its
  // side fields (ClassInfo::side) says another side than the engine left it at the end of its last frame (the engine's
  // own turns are in that record), and on the side it turned away from its own check says it would turn (a wall or a
  // ledge there: own_check_at, the class's own function on its side), or, where it has none or that can't be asked, the
  // engine's probes (wall_ahead: the wall-hit flag +277 while it was going there, or the queries; ledge_ahead):
  // Enemy::own_away. Its turns elsewhere (fm68's re-aim, a timer) are not walls and leave target-relative facing as it
  // was (game item fm68)
  // The side it now goes is its walk's (walk_side): the axe knight faces by the vx its preamble took from +0xF3C0 before
  // its state-1 turn negated it (0x822F34A4, then 0x822F376C, then sub_82242960 at 0x822F37C4), fm68 flips by vx at its
  // think's start before its state's wall turn negates vx (0x822DF78C..0x822DF804, then 0x822E053C), and evil's state-1
  // bounce negates +0xF3C8 and vx and draws nothing: on the frame of their own turn their sprite still shows the old
  // side, so the drawn side would probe the wrong one
  // Not while airborne (air_gate: the game's sub_82240348 says so, as the class's own think asked it before this): the
  // axe knight's state 1 asks its check every frame (0x822F36BC) and fm68's state 1 too (0x822E04F8), neither with an
  // airborne test; in the air their ledge probe finds no floor, so they turn their walk every airborne frame (the axe
  // knight also takes 5.0 off its turn timer +0xF3FC each time). Those are not wall turns: noting them blocked the
  // chase every other airborne frame (round 46's HIGH46 / R46MAX 1, 3). What it changed in the air is kept
  // (Enemy::own_air, each field's changes counted odd / even) and looked at on landing: a field it left on another side
  // than it took off with, at a wall or ledge on the side it turned away from, is its own turn (a wall turn on a short
  // step down, R47MAX 5). evil's check has no ledge probe (ClassInfo::own_wall_only): its airborne bounces (its whole
  // state 1 is a hop and a float) are noted as they come
  void note_own() {
    e.own_now = false;
    if (!ci.own_turns || !ci.collides) return;
    uint8_t m = 0, sig = side_sig(&m);
    uint8_t ch = e.own_ok ? uint8_t((sig ^ e.own_sig) & m & e.own_sigm) : 0;
    if (air_gate()) {
      // (its own timer turn on this airborne frame, in an air-noise state: a real turn of its own, not undone on
      // landing; air_timer_turn)
      if (ch && air_timer_turn()) {
        e.ground_side = -e.ground_side;
        e.hold = 0;   // (its own turn ends the hold, as on the ground: keep_hold)
      }
      e.own_air ^= ch;
      return;
    }
    ch ^= uint8_t(e.own_air & m);
    e.own_air = 0;
    if (ch) {
      int now = walk_side();
      bool turn = false;
      if (now && !own_check_at(-now, &turn)) turn = wall_ahead(-now) || ledge_ahead(-now);
      if (turn) {
        e.own_away = -now;
        e.own_at = e.vm.entered;
        e.own_x = x();
        e.own_now = true;
      }
    }
  }
  // the side the class now goes: when its own turn code is in use, the sign of its walk field in its states
  // (ClassInfo::walk_off: evil's +0xF3C8 in its state 1), else of a SIGN field of its turn in its states (the axe
  // knight's +0xF3C0, fm68's vx), which its own turn changes a frame before its flip follows (evil's never draws it);
  // else (none non-zero, or its code not in use) the side it shows (class_side). Airborne (air_gate: air_now, or the
  // think after its jump, Enemy::lift) the side it shows:
  // the axe knight's preamble takes vx from +0xF3C0 only on the ground (in the air vx = 0.0, 0x822F346C) and its and
  // fm68's checks turn their walk field every airborne frame, so the walk field there says nothing of where it goes
  // (it flipped `move forward`, the shots and the sensors every frame). evil's walk field counts in the air too
  // (ClassInfo::own_wall_only: its bounce draws nothing and its state-1 walk is airborne)
  int walk_side() {
    if (own_code() && !air_gate()) {
      if (ci.walk_off && in_states(ci.walk_states) && sv.ok(base, obj + ci.walk_off, 4, 4)) {
        float v = ldf(base, obj + ci.walk_off);
        if (std::isfinite(v) && v != 0) return v > 0 ? 1 : -1;
      }
      for (const ClassInfo::Side& s : ci.side) {
        if (!s.off || s.kind != ClassInfo::SIDE_SIGN || !in_states(s.states) || !sv.ok(base, obj + s.off, 4, 4)) continue;
        float v = ldf(base, obj + s.off);
        if (std::isfinite(v) && v != 0) return v > 0 ? 1 : -1;
      }
    }
    return class_side();
  }
  // the side the AI's own side-relative actions go by (move forward, patrol's start, shoot, turn, the wall / ledge
  // ahead and facing-player sensors): the AI's own side for a class never turned (Enemy::side), else the side the class
  // goes (walk_side: its walk field leads its drawn flip by a frame where its own turn code is in use, fm68 and the axe
  // knight; else the drawn side)
  // Mode 1, airborne in a state where its own airborne checks are noise (air_noise: the axe knight's state 1, fm68's
  // states 0 / 1, the state it took off in): the side it went on its last grounded think or the AI's own turn since
  // (Enemy::ground_side), as it took off. In its state 1 the axe knight's own think draws it LEFT on every airborne
  // frame (its preamble zeroes vx in the air, 0x822F346C, and its sub_82242960 at 0x822F37C4 draws flip 0 for vx <= 0
  // with vy not 0, 0x822429D4..0x82242A30) while its state-1 check turns +0xF3C0 every airborne frame, so neither says
  // where it goes (game item 124: `move forward` hopped it backwards). In its other states its airborne turns are real
  // (state 2's cycle-end face and re-aim): the side it shows (walk_side, which reads the drawn side in the air)
  int ahead() {
    if (ci.no_turn && e.side) return e.side;
    if (air_noise()) return e.ground_side;
    return walk_side();
  }
  // the state now is one of ClassInfo::air_noise and the state it took off in (Enemy::air_st), never another one in
  // the air since (Enemy::air_mixed): what its own checks turned there is noise
  bool noise_state() {
    uint32_t s = 0;
    return e.air_st_ok && !e.air_mixed && state(&s) && s == e.air_st && s < 32 && (ci.air_noise >> s & 1);
  }
  bool air_noise() {
    return mode == MODE_EXTEND && ci.own_turns && ci.collides && e.ground_side && air_gate() && noise_state();
  }
  // Mode 1, each think right after the class's own think and the hold (think()): on the ground the side it goes is
  // noted (Enemy::ground_side) with its state (Enemy::air_st); in the air a state other than that one is noted
  // (Enemy::air_mixed). On landing, in the same state it took off in and one whose airborne checks are noise
  // (noise_state: the axe knight's state 1, fm68's 0 / 1), a walk its own airborne checks left on the other side (no
  // own wall / ledge turn noted at the landing: Enemy::own_now, and no hold, which turns it itself) is turned back with
  // its own turn code: those airborne flips were no turns of its own (its ledge probe finds no floor in the air). In any
  // other state, or after its state changed in the air, the side it landed on is its own (the axe knight's state 2
  // faces and re-aims toward its target at a cycle end, also in the air: R49MAX A)
  void air_side() {
    if (mode != MODE_EXTEND || !ci.own_turns || !ci.collides) return;
    bool air = air_gate();
    uint32_t s = 0;
    bool st = state(&s);
    if (air) {
      if (!st || !e.air_st_ok || s != e.air_st) e.air_mixed = true;
    } else {
      if (e.was_air && e.ground_side && !e.own_now && !e.hold && noise_state() && walk_side() != e.ground_side)
        set_facing(e.ground_side);
      e.ground_side = walk_side();
      e.air_st = s;
      e.air_st_ok = st;
      e.air_mixed = false;
    }
    e.was_air = air;
  }
  // The class's own wall / ledge check asked for side d (its own function, Services::own_check: fm68's sub_822E18E0,
  // the axe knight's sub_822F4EA8): true when asked, *turn its answer as "it would turn there" (a wall or a ledge on
  // side d). The function reads its side from a field (fm68: vx +128, the axe knight: +0xF3C0): that field is given
  // side d (its size kept, 1.0 when 0) for the call and put back after it, bit for bit. Both write nothing but their
  // stacks (the proxy's audit, ENEMY_AI.md 4.5) when +0x119 is 0 (sub_82242798 under the sprite position call writes
  // the object only while it is set), the first sprite's vt+0x3C is sub_8223F8E0 and, for fm68, its vt+0xE4
  // sub_8225D078; fm68's sub_823D4098 clamps the sprite's animation time (inner +0x14 / +0x68) when it ran past the
  // end, as the class's own call would: both put back (only when changed). Not asked (false) unless all of that holds,
  // the first sprite and its inner object are readable and the call had room
  // evil's sub_822DEA40 (OWN_EVIL) the same way, side from +0xF3C8 (the same calls and the same write set as fm68's:
  // round 48's audit), answering 1 for a wall. fm68's and evil's read their frame's hitbox through the sprite's
  // vt+0xE4 (sub_8225D078), which writes no box when that frame has none (its count from sub_8225B9F0 is 0) while
  // both checks read the box all the same (stack slots never set): the frame (sub_823D4098, as the check calls it on
  // the sprite's animation +8) and its count (sub_8225B9F0) are asked first, and on a frame with no hitbox (or when
  // either can't be asked) the check is not
  // Disc Armor's sub_822DC6A8 (OWN_DISC) the same way: its side from its first sprite's flip in its states 1 / 2 (the
  // flip given side d through the sprite's +0x30, which its vt+0x74 sub_8223F9C8 reads, and put back after) and from
  // vx in the others; the same calls under it (its wall query, the cell query sub_823C31D8 and the floor query
  // sub_823C2D80 with a null out pointer: the audit, ENEMY_AI.md 4.5)
  bool own_check_at(int d, bool* turn) {
    if (!sv.own_check || !sv.call || !sv.ok) return false;
    const bool boxed = sv.own_kind == OWN_FM68 || sv.own_kind == OWN_EVIL || sv.own_kind == OWN_DISC;
    uint32_t p = sprite0();   // (+260's first, its inner object readable: kInnerMin covers +0x68)
    if (!p) return false;
    uint32_t f = sv.own_kind == OWN_FM68 ? kVelX : sv.own_kind == OWN_AXE ? kAxeWalk : sv.own_kind == OWN_EVIL ? kEvilWalk : 0;
    uint32_t fbase = obj;     // (the field given side d: on the object, or Disc Armor's sprite flip)
    int fflip = 0;            // (Disc Armor in its state 1: flip 0 is left; in its state 2: flip not 0 is left)
    if (sv.own_kind == OWN_DISC) {
      if (!sv.ok(base, obj + kDiskState, 4, 4)) return false;
      uint32_t st = ld32(base, obj + kDiskState);
      if (st == 1 || st == 2) {
        if (!sv.spr_get || flip_sprite(kSprites) != p) return false;   // (its vt+0x74 the leaf that reads +0x30)
        fbase = p;
        f = kSprFlip;
        fflip = st == 1 ? 1 : -1;
      } else {
        f = kVelX;
      }
    }
    if (!f || !sv.ok(base, fbase + f, 4, 4) || !sv.ok(base, obj + kLoading, 1, 1) || base[obj + kLoading]) return false;
    if (sv.own_kind == OWN_AXE && !sv.ok(base, obj + kAxeLedgeByte, 1, 1)) return false;
    if (boxed && (!sv.box_frame || !sv.box_count)) return false;
    uint32_t vt = ld32(base, p), inner = ld32(base, p + 4);
    if (boxed && !sv.ok(base, inner, kInnerBox, 4)) return false;   // (what sub_823D4098 / sub_823D3700 read of it)
    if (!vt || !sv.ok(base, vt + 0x3C, 4, 4) || ld32(base, vt + 0x3C) != kFnSprOffGet) return false;
    if (boxed && (!sv.ok(base, vt + 0xE4, 4, 4) || ld32(base, vt + 0xE4) != kFnSprBox)) return false;
    const uint32_t keep = ld32(base, fbase + f), t0 = ld32(base, inner + kInnerTime), t1 = ld32(base, inner + kInnerTimeF);
    auto put_back = [&]() {
      if (ld32(base, inner + kInnerTime) != t0) st32(base, inner + kInnerTime, t0);
      if (ld32(base, inner + kInnerTimeF) != t1) st32(base, inner + kInnerTimeF, t1);
    };
    if (boxed) {   // (the frame the check will ask for, then that frame's hitbox count: none, no check)
      uint64_t fa[2] = {inner, uint64_t(uint32_t(base[p + 8]) << 8 | base[p + 9])}, fr = 0, cnt = 0;
      bool got = sv.call(ctx, base, sv.box_frame, fa, 2, nullptr, &fr);
      uint64_t ca[2] = {inner, uint64_t(uint32_t(fr) & 0xFFFF)};
      got = got && sv.call(ctx, base, sv.box_count, ca, 2, nullptr, &cnt);
      put_back();
      if (!got || (uint32_t(cnt) & 0xFFFF) == 0) return false;
    }
    if (fflip) {   // (Disc Armor's flip: state 1 draws left with 0, state 2 reads not 0 as left)
      st32(base, fbase + f, (d > 0) == (fflip > 0) ? 2u : 0u);
    } else {
      float v = ldf(base, fbase + f), mag = std::isfinite(v) && v != 0 ? std::fabs(v) : 1.0f;
      stf(base, fbase + f, d > 0 ? mag : -mag);
    }
    uint64_t args[1] = {obj}, r = 0;
    bool asked = sv.call(ctx, base, sv.own_check, args, 1, nullptr, &r);
    st32(base, fbase + f, keep);
    put_back();
    if (!asked) return false;
    const uint8_t answer = uint8_t(r);   // (its result byte: li r3,1 / li r3,0)
    *turn = sv.own_kind == OWN_AXE ? answer == 0 : answer != 0;
    return true;
  }
  // its own wall / ledge turn turned it away from side d in this AI state (Enemy::own_away, own_at): the block, read
  // without ending it (walk_agrees and side_stores do not turn its walk back toward d then)
  bool block_holds(int d) const { return e.own_away && d == e.own_away && e.own_at == e.vm.entered; }
  // the record note_own compares with: the side fields as the engine leaves them (apply's end), and its own timers
  // (Services::air_tmr: what its next think starts from)
  void record_own() {
    e.own_sig = side_sig(&e.own_sigm);
    e.own_ok = true;
    e.tmr_ok = 0;
    for (int i = 0; i < sv.air_tmr_n && i < kAirTimers; i++) {
      const AirTimer& t = sv.air_tmr[i];
      if (!t.off || !sv.ok || !sv.ok(base, obj + t.off, 4, 4)) continue;
      e.tmr_prev[i] = ldf(base, obj + t.off);
      e.tmr_ok |= uint8_t(1 << i);
    }
  }
  // Mode 1, on an airborne frame of an air-noise state (noise_state: the state it took off in, unchanged): did its own
  // timer turn it on this frame? A walk-field change there is noise (its ledge probe finds no floor) unless its own
  // timer came due in this frame's think: the timer as the engine left it (Enemy::tmr_prev) plus / minus this think's
  // dt passing its k (Services::air_tmr). The axe knight's state 1 adds dt to +0xF3FC (0x822F367C) and turns on its
  // timer only with the timer past 5.0 AND its speed field +0xF400 at or under 0.1 (0x822F36D0..0x822F36E8: a stomp
  // pause, its walk zeroing +0xF400 on some frames of its walk animation, 0x822F3688..0x822F36B8, else 30.0), taking
  // 5.0 off (0x822F3728); otherwise its check's turn is made when its check says so (in the air its ledge probe finds
  // no floor), also taking 5.0 off (0x822F3780). So a due timer can wait through thinks with +0xF400 above 0.1 and come
  // due on a later airborne think, as long as no check turn took the 5.0 off first; it is not limited to the first
  // airborne think. Only the timer is read here, not +0xF400: on a think with the timer past 5.0 mid-stomp the walk
  // change was the check's and is still counted as a timer turn (review round 51, probe M3); fm68's state 0 takes dt
  // off +0xF3BC and, below 0.0, turns once and sets it 4.0 (0x822E00B0, 0x822E0118..0x822E0168; its state 0 does
  // nothing on its airborne frames, 0x822E0078, but the think after a jump still reads "standing"). fm68's state 1
  // re-aims toward its own target point every 1.0 s (+0xF3CC, 0x822E0200..0x822E02D8) and its airborne check then turns
  // it in that same think (0x822E04F8), so which side it re-aimed to can't be told from its walk: not counted (turned
  // back on landing as the noise, ENEMY_AI.md 4.5). Each turn is one flip of its walk, so the side it took off going
  // is flipped once (Enemy::ground_side)
  bool air_timer_turn() {
    if (mode != MODE_EXTEND || !sv.air_tmr_n || !e.ground_side || !noise_state()) return false;
    uint32_t s = 0;
    if (!state(&s)) return false;
    for (int i = 0; i < sv.air_tmr_n && i < kAirTimers; i++) {
      const AirTimer& t = sv.air_tmr[i];
      if (!t.off || t.state != s || !(e.tmr_ok >> i & 1) || !std::isfinite(e.tmr_prev[i])) continue;
      const float v = t.dir > 0 ? e.tmr_prev[i] + float(dt) : e.tmr_prev[i] - float(dt);
      if (t.dir > 0 ? v > t.k : v < t.k) return true;
    }
    return false;
  }
  // Target-relative facing (face player / away, and chase, flee, home, approach) toward side d, for a goal at x gx, is
  // not made while the class's own wall / ledge turn turned it away from d (Enemy::own_away) in this AI state: it
  // would walk it back into the wall or off the ledge every frame (the axe knight walks by its facing; buer's wall hit
  // repeats its sparks and sound). It ends with the AI state; when the class goes d again by itself (walk_side: its
  // walk, which its own turn sets before its flip follows) or the side wanted is the one it goes (the target crossed
  // over); when the goal is no longer beyond the x where it turned (Enemy::own_x: the player dropped down between it
  // and the wall, the path clear); and with its next own wall / ledge turn (that side then). The AI's own `face left`
  // / `face right` / `turn` are not held back. At a ledge this means chase does not drop off a ledge the class's own
  // code turned at: it stands or walks away until the state changes or the player is no longer beyond (ENEMY_AI.md)
  // Airborne (air_gate: its walk field turns every airborne frame there and says nothing of a wall) it holds, unchanged,
  // and nothing ends it there: chase and face do not turn the class toward the wall in the air (which rewrote its walk,
  // and the block ended at the landing: the axe knight paced at a 2 px step, R47MAX 4); the checks above are made again
  // once it stands. evil's walk counts in the air (own_wall_only). The AI's own `jump` ends it (ExeHost::jump: a jump is
  // the way past)
  bool own_block(int d, double gx) {
    if (!e.own_away) return false;
    if (air_gate()) return d == e.own_away;
    int cs = walk_side();
    if (e.own_at != e.vm.entered || cs == d || cs == e.own_away || !std::isfinite(gx) || (gx - e.own_x) * e.own_away <= 0) {
      e.own_away = 0;
      return false;
    }
    return d == e.own_away;
  }
  // sprite i of the list at `list` when its flip may be set (0: none, a list not believed, not readable, or its
  // vt+0x70 not sub_8225C258, or with Services::spr_get its vt+0x74 not sub_8223F9C8; nothing without the proxy's check)
  uint32_t flip_sprite(uint32_t list, uint32_t i = 0) {
    if (!sv.sprite_flip || !sv.ok) return 0;
    if (list + 12 > kObjRead && !sv.ok(base, obj + list + 4, 8, 4)) return 0;   // (buer's +0xF3A8)
    uint32_t b = ld32(base, obj + list + 4), en = ld32(base, obj + list + 8);
    if (!b || en < b + 4 * (i + 1) || (en - b) % 4 || (en - b) / 4 > kSprListMax || !sv.ok(base, b + 4 * i, 4, 4)) return 0;
    uint32_t p = ld32(base, b + 4 * i);
    if (!p || !sv.ok(base, p, kSprFlip + 4, 4)) return 0;
    uint32_t vt = ld32(base, p);
    return vt && sv.ok(base, vt + 0x70, 8, 4) && ld32(base, vt + 0x70) == kFnSprFlip &&
           (!sv.spr_get || ld32(base, vt + 0x74) == kFnSprGetFlip) ? p : 0;
  }
  // flying: gravity off, or no collision of its own (the exe's gravity never acts on those; "gravity on" does nothing)
  bool flying() { return !ci.collides || e.gravity == 0 || (e.gravity < 0 && !base[obj + kGravityOn]); }
  // the first sprite of the list at +260 (0: none, not readable, or its inner object at +4 not readable: a sprite whose
  // load failed or has not happened yet is never played or read)
  uint32_t sprite0() {
    uint32_t b = ld32(base, obj + kSprites + 4), en = ld32(base, obj + kSprites + 8);
    if (!b || en < b + 4 || !sv.ok(base, b, 4, 4)) return 0;
    uint32_t p = ld32(base, b);
    if (!p || !sv.ok(base, p, 0x50, 4)) return 0;
    uint32_t inner = ld32(base, p + 4);
    return inner && sv.ok(base, inner, kInnerMin, 4) ? p : 0;
  }
  // sprite i of the list at `list` (+260 / +244) as sprite0 asks for the first: `size` bytes of it readable (0x50 for
  // an animated one, kSprBaseSize for a pose sprite of +244) and its inner object; 0 when not there or not believed
  uint32_t sprite_at(uint32_t list, uint32_t i, uint32_t size) {
    uint32_t b = ld32(base, obj + list + 4), en = ld32(base, obj + list + 8);
    if (!b || en < b + 4 * (i + 1) || (en - b) % 4 || (en - b) / 4 > kSprListMax || !sv.ok(base, b + 4 * i, 4, 4)) return 0;
    uint32_t p = ld32(base, b + 4 * i);
    if (!p || !sv.ok(base, p, size, 4)) return 0;
    uint32_t inner = ld32(base, p + 4);
    return inner && sv.ok(base, inner, kInnerMin, 4) ? p : 0;
  }
  // the sprite its own code plays its animations on (ClassInfo::anim_idx of +260; the first: sprite0)
  uint32_t anim_sprite() { return ci.anim_idx ? sprite_at(kSprites, ci.anim_idx, 0x50) : sprite0(); }
  // the first sprite shown through its own vt+0x20 (sub_8225BF70, checked: the sprite's slot holds it and the proxy
  // read its code; else nothing is shown): true when shown
  bool show0() {
    uint32_t p = sprite0();
    if (!p || !sv.spr_show || !sv.call) return false;
    uint32_t vt = ld32(base, p);
    if (!vt || !sv.ok(base, vt + 0x20, 4, 4) || ld32(base, vt + 0x20) != kFnSprShow) return false;
    uint64_t args[2] = {p, 1}, r = 0;
    bool shown = sv.call(ctx, base, sv.spr_show, args, 2, nullptr, &r);
    // (frdm / thdm / sedm: their part too, its visible byte, as their appear 0x82360C10 / wait A 0x82360964 set it; not
    // there or loaded yet: false, so the show is asked again next think)
    if (shown && ci.dm_sync) return dm_show(true);
    return shown;
  }
  // sub_82240348(obj, 1, 0) answers "airborne" (see the top): on the ground = it answered 0. With its collision on it
  // answers +294, the collision's own flag. With its collision off (+293 0: the AI's `walls off`, or the class's own)
  // it asks the floor 1 px under the POSITION (0x822403B0: y + r4), which lies inside the body of every class whose
  // position is above its feet (the skeleton 19 px, the axe knight 25 px: never standing, so a walls-off `jump` never
  // rose and `attack own` was always refused) and finds a floor while it falls through one (game item 142: the walls-off
  // Skeleton threw its bone falling at vy +530). So there: moving vertically (vy not 0: the engine's own walls-off
  // gravity, hodgame::fall, or the last vy applied; or that fall's timer Enemy::fall_t running) is airborne; else, with
  // feet points of its own, standing when one of them has a floor 1 px under it, as sub_82243EA8's feet loop asks
  // where the collision would stand it ((x + fx, int(y + fy) + 1), a negative answer: 0x822449DC / 0x82244A34);
  // without feet points the game's answer. Not asked (no function, no room, a query not made): not on the ground.
  // The same rule in the think whose `walls on` turned the collision on from off (coll0 0): +294 is written only by
  // sub_82243EA8, which runs only while +293 is set (0x82241984), so until the next collision it still holds what it
  // was when walls went off ("standing" for a class that stood then), and a `walls on` in mid-air would read it as
  // standing (review round 51: `jump` and `attack own` passed, ledge_ahead misread). Once a think (walls() forgets it
  // when it changes the collision)
  bool on_ground() {
    if (ground_c < 0) ground_c = int8_t(ground_now() ? 1 : 0);
    return ground_c != 0;
  }
  bool ground_now() {
    if (ci.collides && (!base[obj + kCollide] || coll0 == 0)) {
      float vy = ldf(base, obj + kVelY);
      if (!std::isfinite(vy) || vy != 0 || e.fall_t > 0) return false;
      const hodgame::Points& p = points();
      if (p.nf) {
        for (uint32_t i = 0; i < p.nf && i < kFeetMax; i++) {
          int32_t ix, iy, r;
          if (to_int(x() + p.fx[i], &ix) && to_int(y() + p.fy[i], &iy) && floor(ix, iy + 1, &r) && r < 0) return true;
        }
        return false;
      }
      // (no usable feet points: one not finite or out of range, feet_points' rule. With the collision off the game's
      // query below asks the floor 1 px under the position itself; turned on in this think its +294 is stale, so the
      // same question is asked here instead: the walls-off rule, never the stale answer)
      if (base[obj + kCollide]) {
        int32_t ix, iy, r;
        return to_int(x(), &ix) && to_int(y(), &iy) && floor(ix, iy + 1, &r) && r < 0;
      }
    }
    uint64_t args[3] = {obj, 1, 0}, r = 0;
    return sv.on_ground && sv.call(ctx, base, sv.on_ground, args, 3, nullptr, &r) && (r & 0xFF) == 0;
  }
  // airborne as the class's own think saw it this frame: its collision on and sub_82240348 answering "airborne" (with
  // collision on it returns +294, which the axe knight's preamble and fm68's state 0 read the same way). Not when the
  // object has no collision of its own or it is off, nor when the game's query can't be asked (no service)
  bool air_now() {
    return ci.collides && sv.on_ground && base[obj + kCollide] && !on_ground();
  }
  // airborne for reading its walk and its own turns (walk_side, walk_agrees, note_own, own_block, keep_hold, air_side):
  // air_now, or the think right after the AI's jump (Enemy::lift: the game still answers "standing" there, but its own
  // checks already see no floor), but for a class whose own check has no ledge probe (ClassInfo::own_wall_only: evil),
  // which turns its walk in the air only at a wall
  bool air_gate() { return !ci.own_wall_only && (air_now() || e.lift); }
  // airborne for the refusals (a second `jump`, `attack own` that needs it standing): on_ground() (the game's answer;
  // with its collision off: moving vertically, else its feet points' floor; "not standing" when it can't be asked:
  // fail closed), or the think after the AI's jump (Enemy::lift). Never on a class without collision of its own
  bool air_refuse() { return ci.collides && (!on_ground() || e.lift); }
  // its anim sprite's animation ended (the first sprite but for ClassInfo::anim_idx), as a DLC part's "finished"
  // (sub_82254840): !(loop ? +0x4A : +0x49): a one-shot once it stopped playing, a looped one at a cycle's end (once a
  // think, and again after this think played something: play() forgets the answer)
  bool anim_done() {
    if (done_c < 0 && ci.dm_sync) {   // (frdm / thdm / sedm: its part's animation, ExeHost::dm_done)
      int dd = dm_done();
      if (dd >= 0) done_c = int8_t(dd);
    }
    if (done_c < 0) {
      uint32_t p = anim_sprite();
      done_c = int8_t(p && base[p + (base[p + 0x48] ? 0x4A : 0x49)] == 0 ? 1 : 0);
    }
    return done_c != 0;
  }
  // The clone object's own wall points into px / py (x as magnitudes: the collision multiplies them by the side it
  // moves to): their count, 0 when there are none to use (no collision of its own, count 0 or more than kWallMax, not
  // readable, a value not finite or further out than kWallPtMax). Only the clone object's own bytes are read, the count
  // bounded and every byte checked readable first
  uint32_t wall_points(double* px, double* py) {
    if (!ci.collides || !sv.ok(base, obj + kWallCount, 4, 4)) return 0;
    uint32_t n = ld32(base, obj + kWallCount);
    if (!n || n > kWallMax || !sv.ok(base, obj + kWallPts, 8 * n, 4)) return 0;
    for (uint32_t i = 0; i < n; i++) {
      px[i] = std::fabs(ldf(base, obj + kWallPts + 8 * i));
      py[i] = ldf(base, obj + kWallPts + 4 + 8 * i);
      if (!std::isfinite(px[i]) || !std::isfinite(py[i]) || px[i] > kWallPtMax || std::fabs(py[i]) > kWallPtMax) return 0;
    }
    return n;
  }
  // The clone object's own feet points (+400/+404, count +432) into fx / fy: their count, 0 when there are none to use
  // (no collision of its own, count 0 or more than kFeetMax, not readable, a value not finite or further out than
  // kWallPtMax). All of them, the first included: with 11 wall points its bytes hold the 11th wall point, and the game
  // reads it as its first feet point all the same (sub_82243EA8's feet loop and its r25)
  uint32_t feet_points(double* fx, double* fy) {
    if (!ci.collides || !sv.ok(base, obj + kFeetCount, 4, 4)) return 0;
    uint32_t n = ld32(base, obj + kFeetCount);
    if (!n || n > kFeetMax || !sv.ok(base, obj + kFeetPts, 8 * n, 4)) return 0;
    for (uint32_t i = 0; i < n; i++) {
      fx[i] = ldf(base, obj + kFeetPts + 8 * i);
      fy[i] = ldf(base, obj + kFeetPts + 4 + 8 * i);
      if (!std::isfinite(fx[i]) || !std::isfinite(fy[i]) || std::fabs(fx[i]) > kWallPtMax || std::fabs(fy[i]) > kWallPtMax) return 0;
    }
    return n;
  }
  // The floor line (px below the position): the lowest feet point + 1, where sub_82243EA8 stands the object. False
  // without usable feet points (then the class does not stand on points of its own)
  bool feet_line(double* line) { return hodgame::feet_line(points(), line); }
  // The clone's own points (hodai_game.h's Points): its wall points (none when they can't be used) and feet points.
  // Read once a think (the AI never moves them; the probes, r25, patrol and shoot all use them)
  const hodgame::Points& points() {
    if (!pts_c) {
      pts_v = hodgame::Points();
      pts_v.nw = wall_points(pts_v.wx, pts_v.wy);
      pts_v.nf = feet_points(pts_v.fx, pts_v.fy);
      pts_c = true;
    }
    return pts_v;
  }
  // a position as the exe's fctiwz makes it (toward 0): false when not a number or out of range
  static bool to_int(double v, int32_t* out) { return hodgame::to_int(v, out); }
  // one game call of a query fn(a, b, c): false when not asked (no function, no room)
  bool ask(GuestFn fn, uint64_t a, uint64_t b, uint64_t c, int32_t* out) {
    if (!fn) return false;
    uint64_t args[3] = {a, b, c}, r = 0;
    if (!sv.call(ctx, base, fn, args, 3, nullptr, &r)) return false;
    *out = int32_t(uint32_t(r));
    return true;
  }
  // one collision query at (x, y) px: 1 solid there, 0 free, -1 not asked (no query, a position out of range, no
  // room). A wall query is solid when it pushes (any non-zero answer); the floor query only when it answers negative
  // (a push up), as the game counts a floor (sub_82240348, the feet loop at 0x82244A34)
  int query(GuestFn fn, double qx, double qy, bool floor = false) {
    int32_t ix, iy, r;
    if (!to_int(qx, &ix) || !to_int(qy, &iy)) return -1;
    // (the floor service through floor(), which asks sub_823C2D80 itself for an object that falls through platforms)
    if (floor && fn && fn == sv.floor_q ? !this->floor(ix, iy, &r) : !ask(fn, uint64_t(int64_t(ix)), uint64_t(int64_t(iy)), 0, &r))
      return -1;
    return (floor ? r < 0 : r != 0) ? 1 : 0;
  }
  // the stage pointer for sub_823C31D8, as the probe services load it (0: no cell queries: no function, no stage, or
  // its bytes not readable)
  // (and not either when the header or a layer sub_823C31D8 reads can't be: the header +0x10 non-null and readable,
  // u16 width +4 and height +6 in cells; the layers +0x14 (u16 a cell) and +0x18 (a byte a cell) each null or readable
  // for the whole map, at most kCellsMax cells)
  uint32_t stage() {
    if (!sv.cell || !sv.stage_var || !sv.ok(base, sv.stage_var, 4, 4)) return 0;
    uint32_t s = ld32(base, sv.stage_var);
    if (!s || !sv.ok(base, s, kCellRead, 4)) return 0;
    uint32_t hdr = ld32(base, s + 0x10), l1 = ld32(base, s + 0x14), l2 = ld32(base, s + 0x18);
    if (!hdr || !sv.ok(base, hdr, 8, 2)) return 0;
    uint32_t n = uint32_t(base[hdr + 4] << 8 | base[hdr + 5]) * uint32_t(base[hdr + 6] << 8 | base[hdr + 7]);
    if (n > kCellsMax || (l1 && (!n || !sv.ok(base, l1, 2 * n, 2))) || (l2 && (!n || !sv.ok(base, l2, n, 1)))) return 0;
    return s;
  }
  // hodgame::Query, through the exe's read-only queries on borrowed frames. The floor: the service 0x8225B150, or for
  // an object that falls through platforms (+300, as sub_82243EA8 passes it) sub_823C2D80 itself with r6 1, asked only
  // with the stage pointer set (as the service and sub_82243EA8 guard it); the cell: sub_823C31D8 given the stage
  bool wall(int side, int32_t qx, int32_t qy, int32_t* r) override {
    if (tap) tapped = true, tap_p[0] = qx, tap_p[1] = qy;
    return ask(side > 0 ? sv.wall_right : sv.wall_left, uint64_t(int64_t(qx)), uint64_t(int64_t(qy)), 0, r);
  }
  bool floor(int32_t qx, int32_t qy, int32_t* r) override {
    if (base[obj + kFallThrough] && sv.floor_flag && sv.stage_var && sv.ok(base, sv.stage_var, 4, 4) && ld32(base, sv.stage_var)) {
      uint64_t args[4] = {uint64_t(int64_t(qx)), uint64_t(int64_t(qy)), 0, 1}, v = 0;
      if (!sv.call(ctx, base, sv.floor_flag, args, 4, nullptr, &v)) return false;
      *r = int32_t(uint32_t(v));
      return true;
    }
    return ask(sv.floor_q, uint64_t(int64_t(qx)), uint64_t(int64_t(qy)), 0, r);
  }
  int cell(int32_t qx, int32_t qy) override {   // (out of the map 3; -1 when not asked)
    if (st_c == kNoStage) st_c = stage();
    int32_t r;
    if (!st_c || !ask(sv.cell, st_c, uint64_t(int64_t(qx)), uint64_t(int64_t(qy)), &r)) return -1;
    return r & 0xFF;
  }
  // r25 of the wall loop (hodgame::push_up: -1 while it stands). Once a think
  int push_up() {
    if (push_c == kNoPush) push_c = hodgame::push_up(*this, x(), y(), points());
    return push_c;
  }
  // A wall on the side it goes (ahead()). First the game's own wall-hit flag +277 (a plain byte read): the collision
  // after the last think pushed a wall point back, and the object was then going the way it goes now (Enemy::last_dir, its
  // collision on then and now: the flag is only written while sub_82243EA8 runs; it does not say which side, so it
  // counts only on the side the object was going to). Else the queries: a class with collision of its own asks past
  // each of its wall points (hodgame::wall_ahead: kWallBeyond past each, at its height plus r25, the points the game's
  // wall loop skips on slopes skipped; without the cell query the fallback rule, a low block then seen by +277 once it
  // touches). Without usable points the fixed probe kWallX ahead: at kWallY above the floor line when it has feet
  // points, else at a walker's or a flyer's height from the position. At most kWallMax queries a side, once a think.
  // A class with feet points and no wall points whose own wall check is known (evil's sub_822DEA40, Services::own_kind
  // OWN_EVIL: the wall queries at its frame hitbox's edge, its state-1 bounce's; Disc Armor's sub_822DC6A8, OWN_DISC,
  // while it stands: its wall query at its hitbox's edge 40 px up, or no floor under it, where its own code turns) asks
  // that instead of the fixed probe (the probe when the check can't be asked). The others (snip0, fu_sg) have the fixed
  // probe kWallX ahead, so the AI's move stops 10 px short of a wall: snip0's own wall turn (sub_822E4F48, a wall at its
  // own position at y and y - 24, then its state 4 and a flip, 0x822E50C0..0x822E511C) never comes then (said in the
  // Enemy Maker: enemyai.BASEGAME_FEET_ONLY_WARNING)
  bool wall_ahead() { return wall_ahead(ahead()); }
  bool wall_ahead(int d) {   // (on side d: patrol asks its own side, Enemy::pdir)
    d = d > 0 ? 1 : -1;
    int i = d > 0 ? 1 : 0;
    if (wall_c[i] < 0) {
      GuestFn fn = d > 0 ? sv.wall_right : sv.wall_left;
      bool hit = ci.collides && e.last_dir == d && base[obj + kCollide] && base[obj + kWallHit];
      if (!hit && fn) {
        const hodgame::Points& p = points();
        double line = 0;
        bool feet = hodgame::feet_line(p, &line);
        // (its own wall check, see above; Disc Armor's only while it stands, as it also answers 1 with no floor under
        // it: in the air the probe; else the probes)
        bool own = !p.nw && feet && (sv.own_kind == OWN_EVIL || (sv.own_kind == OWN_DISC && on_ground())) &&
                   own_check_at(d, &hit);
        tap = sv.view != nullptr, tapped = false;
        if (!own && !p.nw) hit = query(fn, x() + d * kWallX, y() + (feet ? line + kWallY : flying() ? kFlyWallY : kWallY)) > 0;
        else if (!own) hit = hodgame::wall_ahead(*this, x(), y(), d, p, push_up());
        tap = false;
      }
      if (sv.view) {   // (the AI view: the last wall point asked, else the fixed probe's point)
        double line = 0;
        bool feet = !tapped && hodgame::feet_line(points(), &line);
        wpt[i][0] = tapped ? tap_p[0] : x() + d * kWallX;
        wpt[i][1] = tapped ? tap_p[1] : y() + (feet ? line + kWallY : flying() ? kFlyWallY : kWallY);
        tapped = false;
      }
      wall_c[i] = int8_t(hit ? 1 : 0);
    }
    return wall_c[i] != 0;
  }
  // Standing on something with no floor ahead (in the air: no ledge). A class on feet points of its own (whatever its
  // gravity) or a walker: hodgame::ledge_ahead from its floor line (the position without feet points); a flyer without
  // feet points: one probe kFlyFloorX ahead, kFlyFloorY down. Not asked: no ledge (it never turns at nothing)
  bool ledge_ahead() { return ledge_ahead(ahead()); }
  bool ledge_ahead(int d) {
    d = d > 0 ? 1 : -1;
    int i = d > 0 ? 1 : 0;
    if (floor_c[i] < 0) {
      const hodgame::Points& p = points();
      double line = 0;
      bool feet = hodgame::feet_line(p, &line), ledge;
      const bool fly1 = !feet && flying();
      if (fly1) ledge = query(sv.floor_q, x() + d * kFlyFloorX, y() + kFlyFloorY, true) == 0 && on_ground();
      else ledge = hodgame::ledge_ahead(*this, x(), y(), d, p, feet, line, on_ground(), !on_ground() && ldf(base, obj + kVelY) < 0);
      if (sv.view) {   // (the AI view: the flyer's probe, else the floor line kFloorX ahead, as ledge_ahead starts)
        lpt[i][0] = x() + d * (fly1 ? kFlyFloorX : hodgame::kFloorX);
        lpt[i][1] = y() + (fly1 ? kFlyFloorY : feet ? line : 0);
      }
      floor_c[i] = int8_t(ledge ? 1 : 0);
    }
    return floor_c[i] != 0;
  }
  // feet points of its own and no usable wall points, with its collision on: nothing in the game's collision stops it
  // at a wall sideways (its activation registers feet points only: evil 0x822DCEE8, snip0, disk00, fu_sg)
  bool feet_only() {
    if (!ci.collides || !base[obj + kCollide]) return false;
    const hodgame::Points& p = points();
    return !p.nw && p.nf;
  }
  // stands on feet points of its own (patrol's ledge turns follow these, not only the gravity flag)
  bool on_feet() {
    double line;
    return feet_line(&line);
  }
  // What this think's senses read (Services::view, the AI view overlay): the target, each side's probe answer and point
  // asked this think, the sight answer, patrol's side
  void senses(Senses& s) {
    s = Senses();
    s.filled = true;
    s.x = x(), s.y = y();
    s.target = has_target();
    if (s.target) s.tx = ldf(base, obj + kTgtX), s.ty = ldf(base, obj + kTgtY);
    for (int i = 0; i < 2; i++) {
      s.wall[i] = wall_c[i], s.ledge[i] = floor_c[i];
      s.wp[i][0] = wpt[i][0], s.wp[i][1] = wpt[i][1], s.lp[i][0] = lpt[i][0], s.lp[i][1] = lpt[i][1];
    }
    s.sight = s.target ? sight_c : -1;
    s.pdir = e.pdir;
  }
  double sensor(int id) override {
    double tx = ldf(base, obj + kTgtX), ty = ldf(base, obj + kTgtY);
    bool t = has_target();
    switch (id) {   // (hodlib/enemyai.SENSOR_IDS order)
      case 0: return t ? std::hypot(tx - x(), ty - y()) : 1e6;
      case 1: return std::hypot(e.home_x - x(), e.home_y - y());
      case 2: return t ? tx - x() : 0;
      case 3: return e.home_x - x();
      case 4: return t ? ty - y() : 0;
      case 5: return e.home_y - y();
      case 6: return t && (tx - x()) * ahead() > 0 ? 1 : 0;
      case 7: return on_ground() && !e.lift ? 1 : 0;   // (the think after its jump: in the air, Enemy::lift)
      case 8: return wall_ahead() ? 1 : 0;
      case 9: return ledge_ahead() ? 1 : 0;
      case 10: return ldf(base, obj + kHp);
      case 11: {
        double m = ldf(base, obj + kHpMax);
        return m > 0 ? 100.0 * ldf(base, obj + kHp) / m : 0;
      }
      case 12: return e.time_in_state;
      case 13: return anim_done() ? 1 : 0;
      case 14: return t ? 1 : 0;
      default: return 0;
    }
  }
  void move(int mode, double speed) override { e.move = mode; e.speed = speed; }
  // (gravity acts only while its collision is on: sub_82243EA8 is gated by +293. A class without collision of its own:
  // nothing, as walls and jump; it stays flying for the probes and patrol)
  void gravity(bool on) override {
    if (!ci.collides) return;
    e.gravity = on;
    base[obj + kGravityOn] = on ? 1 : 0;
  }
  // (on: only while the object has feet points; syoku and fm68 turn their collision off and zero their counts: forced
  // back on in mode 1 they would fall through the floor)
  void walls(bool on) override {
    if (!ci.collides) return;   // (no collision of its own: nothing to turn on; see ClassInfo)
    e.walls = on;
    const uint8_t was = base[obj + kCollide];
    if (coll0 < 0) coll0 = int8_t(was ? 1 : 0);   // (ground_now: +294 is stale for this think when it was off)
    if (!on || has_feet(base, obj, sv.ok)) base[obj + kCollide] = on ? 1 : 0;
    if (base[obj + kCollide] != was) {   // (this think's answers that read the collision are asked again)
      ground_c = -1;
      wall_c[0] = wall_c[1] = floor_c[0] = floor_c[1] = -1;
    }
  }
  void leash(double r) override { e.leash = r > 0 ? r : 0; }
  void face(int to) override {
    if ((to == 0 || to == 3) && !has_target()) return;
    int toward = ldf(base, obj + kTgtX) > x() ? 1 : -1;
    int d = to == 0 ? toward : to == 1 ? -1 : to == 2 ? 1 : -toward;
    // (its own wall / ledge turn stands: ExeHost::own_block; the goal: the player, or for `face away` the point opposite)
    double tx = ldf(base, obj + kTgtX);
    if ((to == 0 || to == 3) && own_block(d, to == 0 ? tx : 2 * x() - tx)) return;
    set_facing(d);
    side_chosen(d);
  }
  void turn() override {
    int d = -(e.pdir ? e.pdir : e.hold ? e.hold : ahead());
    set_facing(d);
    side_chosen(d);
  }
  // the AI's own turn: while it patrols, patrol goes on to that side; else in mode 1 the side is held (Enemy::hold,
  // ExeHost::keep_hold), its side fields and state noted as the turn left them (a no_turn class: nothing to hold, the
  // side is Enemy::side)
  void side_chosen(int d) {
    if (e.pdir) e.pdir = d;
    else if (mode == MODE_EXTEND && !ci.no_turn) {
      e.hold = d;
      e.hold_at = e.vm.entered;
      note_hold();
    }
  }
  // A jump only where something brings it down again (else it would rise for ever): never on a class without collision
  // of its own; not while the class has turned its own collision off (+293 0, e.g. eye / syoku: the exe's gravity is
  // off with it), unless the AI turned walls off (then apply's own gravity acts). Gravity off and never set by the AI:
  // in mode 2 (the AI owns gravity there) it is turned on and kept, as hodai_engine.cpp's jump; in mode 1 the class
  // turned it off itself and its own think would turn it off again next frame, so there is no jump (no latch that
  // overrides the class's own gravity toggles, and no write it undoes mid-jump). After the AI's own "gravity off" the
  // jump goes on without gravity, as hodai_engine.cpp's, with walls on (a ceiling stops it); with walls off as well
  // nothing would, so there is no jump (review round 51). The speed: hodgame::jump_speed, so it rises h px under the
  // game's own gravity (600 px/s^2 and its t^2 term, times the clone's own gravity scale +232: gravity_k) and step cap
  // (on the whole step, so with the horizontal speed: now the object's, again in apply with the one its move ended with)
  void jump(double h) override {
    // (not while an attack own holds its moves, atk_holds: it stands through the attack, as the class's own does)
    // (nor on the think after its jump, Enemy::lift: the game still says "standing" there, a step off the floor)
    if (!(h > 0) || !ci.collides || !on_ground() || e.lift || atk_holds()) return;
    if (!base[obj + kCollide] && e.walls != 0) return;
    // (walls off and the AI's own `gravity off`: nothing would bring it down, apply's own gravity needs gravity on, and
    // since round 53 a class standing with walls off reads on the ground, so it would rise for ever: no jump)
    if (!base[obj + kCollide] && e.walls == 0 && e.gravity == 0) return;
    if (e.gravity < 0 && !base[obj + kGravityOn]) {
      if (mode != MODE_REPLACE) return;
      gravity(true);
    }
    e.jumped = h > hodgame::kJumpMax ? hodgame::kJumpMax : h;
    e.own_away = 0;   // (the jump is the way past its own wall / ledge turn: the block ends, ExeHost::own_block)
    stf(base, obj + kVelY, float(clampv(-jump_v(e.jumped, ldf(base, obj + kVelX)))));
  }
  // the clone's own gravity scale +232 (sub_82243EA8 multiplies both gravity terms by it): believed when finite and
  // 0 < k <= hodgame::kGravityKMax, else 1 (the base constructor's)
  double gravity_k() { return hodgame::gravity_k(ldf(base, obj + kGravityK)); }
  // the step's cap for this class (frank's own step has none: ClassInfo::step_cap)
  double step_cap() const { return ci.step_cap ? hodgame::kStepCap : hodgame::kNoCap; }
  // (beside its own AI, mode 1, with the gravity its own think adds while it is airborne: Services::air_g, air_g2 in
  // its state air_g2_st as the jump starts, and the per-frame air_f)
  double jump_v(double h, double vx) {
    double g = 0, f = 0;
    if (mode == MODE_EXTEND) {
      g = sv.air_g;
      f = sv.air_f;
      if (sv.air_g2 > 0 && sv.air_g2_off && sv.ok && sv.ok(base, obj + sv.air_g2_off, 4, 4) &&
          ld32(base, obj + sv.air_g2_off) == sv.air_g2_st)
        g += sv.air_g2;
    }
    return e.jc.speed(h, gravity_k(), std::isfinite(vx) ? std::fabs(vx) : 0.0, step_cap(), g, f);
  }
  // play n on its anim sprite (the first but for ClassInfo::anim_idx) as the class's own code does (sub_8225CEC0, r7
  // 1, from its start; forced, or with force 0 when !force: the same animation then goes on where it is while it loops
  // or its first run is not over, as the game's own repeats): looped as its own code plays that animation when known
  // (ClassInfo::loop), else with the sprite's current loop setting (true when the call was made)
  bool play(int n, int loop, bool force = true) {
    uint32_t p = anim_sprite();
    if (!p || n < 0 || n > 0xFFFF || !sv.set_anim) return false;
    if (loop < 0) loop = n < 16 && ci.loop[n] >= 0 ? ci.loop[n] : base[p + 0x48];
    uint64_t args[5] = {p, uint64_t(n), uint64_t(loop ? 1 : 0), uint64_t(force ? 1 : 0), 1}, r = 0;
    double start = 0.0;
    bool made = sv.call(ctx, base, sv.set_anim, args, 5, &start, &r);
    done_c = -1;   // (a later anim_done in this think asks the sprite again, as the reference VM and the preview)
    // (mode 2: another animation over an attack own's ends it at once, its state put back: atk_end)
    if (made && e.atk_on && mode == MODE_REPLACE && n != e.atk_anim) atk_end();
    return made;
  }
  // `anim` / `attack N` beside its own AI (mode 1) while its own AI waits on its own animation: ignored (not played),
  // whoever began that state (an attack own of the AI's or its own think), read from its state field and, where named,
  // its sub-state field (OwnWait, per class, read 2026-11-15 round 55; the proxy's kOwnWait checks each site):
  //   ya_skl  state 3 on anim 1's first run (0x8236D6E4);
  //   axe_am  state 3 sub 1 on its throw's cycle end (0x822F3FDC), subs 2 / 3 on theirs (0x822F3E7C), sub 5 (its
  //           lunge) on anim 4 (0x822F3DD8); state 4 (its charge) subs 1-3 (0x822F46F4, 0x822F46A4, 0x822F4518);
  //           cycle: state 2 counts its walk's cycle ends (0x822F3848 -> 0x822F3894) and attacks after 2-4;
  //   fm68    state 2 on key 12 of anim 1 (0x822E11F4), state 4 on anim 2's first run (0x822E12AC);
  //   evil    state 1 sub 3 (landing) on its first run (0x822DD81C), state 2 (its melee) on anim 0's first run
  //           (0x822DDD70), state 3 subs 4 / 7 on theirs (0x822DDF20, 0x822DDDF8);
  //   YA_SK7  (state +0xF444) states 4-6 (its beam) on first runs (0x822EAFEC, 0x822EB388, 0x822EB3C4); cycle: states
  //           1-3 decide only at a cycle's end (0x822EAA54, 0x822EABF0, 0x822EADC8);
  //   oferia  state 2 (its turn) on anim 4's cycle end (0x82341794), state 4 sub 1 on frame 187 of anim 1 (0x82341500)
  //           and sub 4 on a cycle end (0x823414BC); cycle: state 1 picks its attack at a cycle's end (0x82341E80);
  //   harpy   cycle: state 2 picks its attack at a cycle's end (0x822D4C40);
  //   amala   state 8 sub 0 on anim 2's cycle end (0x822F0644), state 9 sub 2 on anim 5's (vt+108, 0x822EDE90);
  //           cycle: states 3, 4, 5, 7 move on at cycle ends (0x822EEC64, 0x822EF48C, 0x822EF730 / 0x822EF9BC,
  //           0x822F007C);
  //   matan0  state 2 (rising) on cycle ends (0x8232EF38..0x8232F07C), state 5 (its turn) on one (0x8232F590), state 6
  //           sub 1 on frame 10 of anim 7 (0x8232F678) and sub 3 on its cycle end (0x8232F618); cycle: state 3
  //           (0x8232F154).
  // fu_sg, syoku and the imp wait on nothing drawn (their code reads no first run, cycle end or frame). Another
  // animation there would freeze it or cut its attack short, and in a cycle state a different animation played again
  // and again would keep it there for good (the game's fm68 copy of its own AI froze in its state 2 with animation 0;
  // the Axe Knight with `every 0.5: anim 0` sat in state 2 for 54 s, game item 150). A sub-state that can't be read
  // counts as waiting (fail closed); its state field unreadable: not busy
  bool own_anim_busy() {
    const OwnWait* w = sv.own_wait;
    if (mode != MODE_EXTEND || !w || !w->state_off || !sv.ok || !sv.ok(base, obj + w->state_off, 4, 4)) return false;
    const uint32_t s = ld32(base, obj + w->state_off);
    if (s >= 32) return false;
    if (w->cycle >> s & 1) return true;
    if (!(w->wait >> s & 1)) return false;
    for (int k = 0; w->sub_off && k < OwnWait::kSubs; k++)
      if (w->sub[k].st == s) {
        if (!sv.ok(base, obj + w->sub_off, 4, 4)) return true;
        const uint32_t u = ld32(base, obj + w->sub_off);
        return u < 32 && (w->sub[k].subs >> u & 1);
      }
    return true;
  }
  // (the same animation it is playing is not restarted: SetAnimation with force 0, Services::anim_keep, as the game's
  // own code asks for its repeats: a looped one goes on, a one-shot goes on until its first run is over, then replays)
  void anim(int n) override {
    if (ci.dm_sync && mode == MODE_REPLACE) { dm_request(n, -1, !sv.anim_keep); return; }   // (frdm / thdm / sedm: a part request)
    if (!own_anim_busy() && play(n, -1, !sv.anim_keep)) body_swap();
  }
  // (a one-shot, so anim_done sees it end; the class's own box code hurts with the frames' hitboxes: ENEMY_AI.md 4.5;
  // forced, so `attack N` over the same animation looped starts it again as a one-shot)
  void attack(int n) override {
    if (ci.dm_sync && mode == MODE_REPLACE) { dm_request(n, 0, true); return; }   // (frdm / thdm / sedm: a part request, once, forced)
    if (!own_anim_busy() && play(n, 0)) body_swap();
  }
  // `attack own n` (see AttackOwn): the class's own attack n, refused (nothing done, the AI goes on) when it is not
  // activated (think() waits for that), dying, its +0x117 is off (its vt+108 would not run: a request would wait and
  // fire later), its first sprite or that sprite's inner object can't be read (its vt+108 reads them unchecked: the
  // skeleton's 0x8236D068), an attack own is still under way, the attack's gate is already open (its request or "next
  // state" not clear, its state already the attack's), it is airborne where the attack needs it standing (air_refuse:
  // on_ground() this frame, fail closed when it can't be asked, with its collision off moving vertically or no floor
  // under its feet points: game item 142; or a `jump` of this think or the last: its jump speed is set before the game
  // moves it, so the game still says "standing" on that frame and the next: game items 131, 134), in mode 1 its own
  // state is not one it starts that
  // attack from (never cutting its own attack, hurt or death states), or the animation can't be played. A class without
  // collision of its own (amala hovers) is never airborne there. The shot caps are the VM's (hodai_vm.h): a refused
  // call still counts toward them (the VM counts before it asks; hodai_vm.h is the DLC engine's too and stays as it is).
  // Every field is checked readable first. Mode 1 with AttackOwn::face: turned toward its target first, with its own
  // turn code, as its own entry faces it
  bool own_field(const AtkWrite& w) {
    if (w.size == kAtkCopy) return w.off && w.val && sv.ok && sv.ok(base, obj + w.off, 4, 4) && sv.ok(base, obj + w.val, 4, 4);
    return w.off && (w.size == 1 || w.size == 4) && sv.ok && sv.ok(base, obj + w.off, w.size, w.size);
  }
  void attack_own(int n) override {
    if (!sv.own_atk || n < 1 || n > sv.own_atk_n || n > kMaxOwnAttacks) return;
    const AttackOwn& a = sv.own_atk[n - 1];
    const int m = mode == MODE_EXTEND ? 0 : 1;
    if (!(a.modes & (m ? ATK_M2 : ATK_M1)) || e.atk_on) return;
    if (!base[obj + kActivated] || base[obj + kDying] || !base[obj + 0x117] || (!a.no_sprite && !anim_sprite())) return;
    uint32_t s = 0;
    if (a.state_off) {
      if (!sv.ok(base, obj + a.state_off, 4, 4)) return;
      s = ld32(base, obj + a.state_off);
      if (m == 0 && a.idle && (s >= 32 || !(a.idle >> s & 1))) return;
      if (m == 0 && s < 32 && (a.busy >> s & 1)) return;
      if (a.kind == ATK_STATE && s == a.atk_state) return;
    }
    if (a.gate_off) {
      AtkWrite g{a.gate_off, a.gate_size, 0};
      if (!own_field(g)) return;
      uint32_t v = a.gate_size == 1 ? base[obj + a.gate_off] : ld32(base, obj + a.gate_off);
      if (v != a.gate_closed) return;
    }
    if (a.need_off) {
      AtkWrite g{a.need_off, a.need_size, 0};
      if (!own_field(g)) return;
      uint32_t v = a.need_size == 1 ? base[obj + a.need_off] : ld32(base, obj + a.need_off);
      if ((v == a.need_val) == a.need_ne) return;
    }
    for (const AtkWrite& w : a.w[m])
      if (w.size && !own_field(w)) return;
    if (a.ground && (e.jumped > 0 || air_refuse())) return;
    int anim = a.anim[m];
    if (anim >= 0 && !play(anim, a.loop[m])) return;   // (not played: no room for the call; nothing written)
    if (m == 0 && a.face && has_target()) set_facing(ldf(base, obj + kTgtX) > x() ? 1 : -1);
    for (const AtkWrite& w : a.w[m]) {
      if (!w.size) continue;
      if (w.size == 1) base[obj + w.off] = uint8_t(w.val);
      else if (w.size == kAtkCopy) st32(base, obj + w.off, ld32(base, obj + w.val));
      else st32(base, obj + w.off, w.val);
    }
    e.atk_on = true;
    e.atk_idx = uint8_t(n - 1);
    e.atk_t = 0;
    e.atk_prev = s;
    e.atk_anim = anim;
  }
  // mode 2: the attack own ends, its state put back when its own code (a hit) has not changed it (the once-flag stays
  // set, so its vt+108 does not fire again)
  void atk_end() {
    if (!e.atk_on) return;
    e.atk_on = false;
    if (mode != MODE_REPLACE || !sv.own_atk || e.atk_idx >= sv.own_atk_n) return;
    const AttackOwn& a = sv.own_atk[e.atk_idx];
    if (!a.restore || !a.state_off || !sv.ok(base, obj + a.state_off, 4, 4)) return;
    if (ld32(base, obj + a.state_off) == a.atk_state) st32(base, obj + a.state_off, e.atk_prev);
  }
  // Each think while an attack own is under way (think(), before the AI's step): over once its own code moved on (mode
  // 1: its state left its busy states and its gate closed again: the "next state" taken, the request byte taken), or
  // in mode 2 once its state is no longer the attack's (its own code changed it: a hit), its first sprite plays another
  // animation than the one the engine played (the AI's `anim` / `attack N`: play() ends it at once too), or that
  // animation's first run ended (the sprite's +0x49, as the skeleton's think reads it at 0x8236D6E4): then the state it
  // had before is put back (atk_end). After kAtkMaxFrames it is let go (mode 2: its state put back too, when still the
  // attack's). On its death think() lets it go without putting anything back: its death code has set its own state
  void attack_track() {
    if (!e.atk_on) return;
    if (!sv.own_atk || e.atk_idx >= sv.own_atk_n) { e.atk_on = false; return; }
    const AttackOwn& a = sv.own_atk[e.atk_idx];
    e.atk_t++;
    uint32_t s = 0;
    bool st = a.state_off && sv.ok(base, obj + a.state_off, 4, 4);
    if (st) s = ld32(base, obj + a.state_off);
    bool late = e.atk_t > (a.frames ? a.frames : kAtkMaxFrames);
    if (mode == MODE_REPLACE && a.run) {   // (its own think runs it: over once it left the attack's states)
      if (!st || s >= 32 || !(a.run >> s & 1) || e.atk_t > 10 * kAtkMaxFrames) e.atk_on = false;
      return;
    }
    if (mode == MODE_REPLACE && a.restore) {
      if (!st || s != a.atk_state) { e.atk_on = false; return; }
      uint32_t p = anim_sprite();
      bool other = !p || e.atk_anim < 0 || ld32(base, p + kSpriteAnim) >> 16 != uint32_t(e.atk_anim);
      bool ended = !other && base[p + kSpritePlaying] == 0;
      if (other || ended || late) atk_end();
      return;
    }
    bool open = false;
    if (a.gate_off && own_field(AtkWrite{a.gate_off, a.gate_size, 0}))
      open = (a.gate_size == 1 ? base[obj + a.gate_off] : ld32(base, obj + a.gate_off)) != a.gate_closed;
    bool busy = st && s < 32 && (a.busy >> s & 1);
    if ((!open && !busy) || late) e.atk_on = false;
  }
  // mode 2, an attack own its own think runs (AttackOwn::run): this think is the class's (think() calls own())
  bool atk_runs() {
    return e.atk_on && mode == MODE_REPLACE && sv.own_atk && e.atk_idx < sv.own_atk_n && sv.own_atk[e.atk_idx].run;
  }
  // the AI's move is held while an attack own runs: in mode 2 it stands (the engine plays the attack), in mode 1 its
  // own think moves it through its attack; not for a request byte beside its own AI (nothing of its own runs then)
  bool atk_holds() {
    if (!e.atk_on || !sv.own_atk || e.atk_idx >= sv.own_atk_n) return false;
    return mode == MODE_REPLACE || sv.own_atk[e.atk_idx].kind != ATK_REQ;
  }
  // (mode 1: AttackOwn::still, it stands while its own attack runs)
  bool atk_still() { return atk_holds() && mode == MODE_EXTEND && sv.own_atk[e.atk_idx].still; }
  // a full DLC shot, as the DLC engine's request (hodai_engine.cpp shoot) with the exe object's own attack values. It
  // starts at the front edge of the clone's own box, at its middle height (its wall points: the widest one's x ahead,
  // halfway between the highest and the lowest one); without wall points (kShotX, kShotY): a 27 px walker's head;
  // `shoot ... from X, Y` (hodai::shot_from): X px ahead, Y px down of its position instead
  void shoot(const char* key, double speed, double angle) override {
    int type = 0, id = 0;
    if (!sv.shoot || sscanf(key, "%d:%d", &type, &id) != 2 || type < 0 || id < 0) return;
    int dir = ahead();
    double a = angle * 3.14159265358979 / 180.0;
    uint8_t req[60] = {};
    auto put32 = [&](int o, uint32_t v) { req[o] = uint8_t(v >> 24); req[o + 1] = uint8_t(v >> 16); req[o + 2] = uint8_t(v >> 8); req[o + 3] = uint8_t(v); };
    auto putf = [&](int o, float f) { uint32_t u; memcpy(&u, &f, 4); put32(o, u); };
    double ox = kShotX, oy = kShotY;
    const hodgame::Points& pt = points();
    const bool from = hodai::shot_from(key, ox, oy);
    if (from) {
      // (`shoot ... from X, Y`: X px ahead, Y px down of its position)
    } else if (uint32_t n = pt.nw) {
      const double *wx = pt.wx, *wy = pt.wy;
      double lo = wy[0], hi = wy[0];
      ox = 0;
      for (uint32_t k = 0; k < n; k++) {
        ox = wx[k] > ox ? wx[k] : ox;
        lo = wy[k] < lo ? wy[k] : lo;
        hi = wy[k] > hi ? wy[k] : hi;
      }
      oy = (lo + hi) / 2;
    }
    // (a shot its base drops over the player, hodai::shot_at_target: X px from the player's x, Y down of its own y)
    const bool at = hodai::shot_at_target(key) && has_target();
    double px = at ? ldf(base, obj + kTgtX) + (from ? ox : 0.0) : x() + dir * ox, py = y() + oy;
    if (!std::isfinite(px) || !std::isfinite(py)) return;
    putf(0, float(px)); putf(4, float(py));
    putf(8, float(clampv(dir * speed * 60 * std::cos(a)))); putf(12, float(clampv(-speed * 60 * std::sin(a))));
    put32(16, uint32_t(type)); put32(20, uint32_t(id));
    put32(24, dir < 0 ? 1 : 0);
    // (its argument, as its own base passes it: the bone's 1; Ryukotsuki's fan its direction, by the game's difficulty)
    const bool hard = sv.hard_var && sv.ok(base, sv.hard_var, 1, 1) && base[sv.hard_var];
    put32(32, hodai::shot_arg(type, id, key, hodai::shot_deg(dir, angle), hard));
    // (its attack value: the one kept while `harmless` holds +168 at 0, so its shots still hurt)
    float atk = e.harmless || e.held_harm ? e.attack_kept : ldf(base, obj + kAttack);
    uint32_t atk_bits;
    memcpy(&atk_bits, &atk, 4);
    put32(36, atk_bits); put32(40, 0x4000002Au); put32(44, ld32(base, obj + kAttack2));
    sv.shoot(ctx, base, obj, req);
  }
  void spawn(const char*, double, double) override {}
  void say(const char* t) override { if (sv.say) sv.say(obj, t); }
  // The room number at a point (format 2's `room`): the high byte of the stage's cell word there, as the classes'
  // sub_823C3150(stage, x, y) reads it (the u16 layer at stage+0x14, width / height in its header +4 / +6, 16 px
  // cells; out of the map 0, as its 3 gives): a plain read of the layer stage() checked readable
  // ClassInfo::hidden_start: a player in its room (format 2's room(player) == room, outside any room never)
  bool player_in_room() {
    if (!has_target()) return false;
    const double r = room_at(x(), y());
    return r != 0 && room_at(ldf(base, obj + kTgtX), ldf(base, obj + kTgtY)) == r;
  }
  // the hold over (a player in its room, or the AI owns its look): its touch damage back unless `harmless` holds it
  void release_hold() {
    e.held = false;
    if (e.held_harm && !e.harmless) stf(base, obj + kAttack, e.attack_kept);
    e.held_harm = false;
  }
  double room_at(double px, double py) {
    if (st_c == kNoStage) st_c = stage();
    if (!st_c || !std::isfinite(px) || !std::isfinite(py) || px < 0 || py < 0) return 0;
    uint32_t hdr = ld32(base, st_c + 0x10), l1 = ld32(base, st_c + 0x14);
    uint32_t w = uint32_t(base[hdr + 4] << 8 | base[hdr + 5]), hgt = uint32_t(base[hdr + 6] << 8 | base[hdr + 7]);
    uint32_t cx = uint32_t(px / 16), cy = uint32_t(py / 16);
    if (!l1 || cx >= w || cy >= hgt) return 0;
    uint32_t a = l1 + 2 * (cy * w + cx);
    return double(base[a]);   // (big-endian u16: its high byte first)
  }
  // The x extent [*l, *r) of the room of the cell at (px, py) along its row, as room_at reads the layer (stage() checked
  // it readable): format 2's room_left / room_right (docs/research/AI_ENGINE_SHARED_RULES.md §5; the DLC engine's
  // roomx_row). false: no stage, outside the map, or no room there
  bool room_row(double px, double py, double* l, double* r) {
    if (st_c == kNoStage) st_c = stage();
    if (!st_c || !std::isfinite(px) || !std::isfinite(py) || px < 0 || py < 0) return false;
    uint32_t hdr = ld32(base, st_c + 0x10), l1 = ld32(base, st_c + 0x14);
    uint32_t w = uint32_t(base[hdr + 4] << 8 | base[hdr + 5]), hgt = uint32_t(base[hdr + 6] << 8 | base[hdr + 7]);
    uint32_t cx = uint32_t(px / 16), cy = uint32_t(py / 16);
    if (!l1 || cx >= w || cy >= hgt) return false;
    const uint32_t row = l1 + 2 * (cy * w);
    const uint8_t rm = base[row + 2 * cx];
    if (!rm) return false;
    uint32_t a = cx, b = cx;
    while (a > 0 && base[row + 2 * (a - 1)] == rm) a--;
    while (b + 1 < w && base[row + 2 * (b + 1)] == rm) b++;
    *l = a * 16.0;
    *r = (b + 1) * 16.0;
    return true;
  }
  // format 2's anim_frame: its anim sprite's frame (the first but for ClassInfo::anim_idx) as the classes' own checks
  // ask it, sub_823D4098(inner, animation) (Services::box_frame; the DLC part's +8 is the same function's answer:
  // 82254840), the inner object's two times put back as own_check_at does; 0 when the service or the sprite isn't there
  double anim_frame() {
    uint32_t p = anim_sprite();
    if (!p || !sv.box_frame || !sv.call) return 0;
    uint32_t inner = ld32(base, p + 4);
    if (!sv.ok(base, inner, kInnerBox, 4)) return 0;
    const uint32_t t0 = ld32(base, inner + kInnerTime), t1 = ld32(base, inner + kInnerTimeF);
    uint64_t fa[2] = {inner, uint64_t(uint32_t(base[p + 8]) << 8 | base[p + 9])}, fr = 0;
    bool got = sv.call(ctx, base, sv.box_frame, fa, 2, nullptr, &fr);
    if (ld32(base, inner + kInnerTime) != t0) st32(base, inner + kInnerTime, t0);
    if (ld32(base, inner + kInnerTimeF) != t1) st32(base, inner + kInnerTimeF, t1);
    return got ? double(uint32_t(fr) & 0xFFFF) : 0;
  }
  // sprite i of the list at `list` (any loaded one: sprite_at asks for its inner object) for the picture actions
  // (format 2's picture actions: a body sprite, when its own vtable holds the leaves the proxy checked (vt+0x20
  // visible, vt+0x38 offset, vt+0x64 rotation, vt+0x8C colour; the animated class 0x821E1408 and the pose sprites' base
  // class 0x821E1330 share them) and Services::pic_ok; else 0, nothing done)
  uint32_t pic_at(uint32_t list, uint32_t i) {
    uint32_t p = sv.pic_ok ? sprite_at(list, i, kSprBaseSize) : 0;
    if (!p) return 0;
    uint32_t vt = ld32(base, p);
    if (!vt || !sv.ok(base, vt, 0x90, 4) || ld32(base, vt + 0x20) != kFnSprShow || ld32(base, vt + 0x38) != kFnSprOffBox ||
        ld32(base, vt + 0x64) != kFnSprRot || ld32(base, vt + 0x8C) != kFnSprColor)
      return 0;
    return p;
  }
  // f(list 0 = +260 / 1 = +244, index, sprite) for each body sprite there (ClassInfo::body_a / body_b, pic_at)
  template <class F> void for_body(F f) {
    for (int l = 0; l < 2; l++) {
      const uint32_t m = l ? ci.body_b : ci.body_a;
      for (uint32_t i = 0; i < 32 && (m >> i); i++)
        if (m >> i & 1)
          if (uint32_t p = pic_at(l ? kSprites2 : kSprites, i)) f(l, i, p);
    }
  }
  // a body of more than its anim sprite (cyupa, halfh, maze): after `anim` / `attack N` played, the pose sprites hidden
  // and the anim sprite shown, as its own code does around each of its animations (cyupa 0x822FEC2C..0x822FEC7C, maze
  // 0x823335C4..0x823335FC, halfh's landing 0x82323AB8..0x82323AF0). After a script's `hide` (Enemy::hid) nothing is
  // shown: the next `show` shows the anim sprite alone
  void body_swap() {
    const uint32_t ka = 1u << ci.anim_idx;
    if (!((ci.body_a & ~ka) | ci.body_b) || !(ci.body_a & ka)) return;
    if (e.hid) {
      e.hid_a = ka;
      e.hid_b = 0;
      return;
    }
    for_body([&](int l, uint32_t i, uint32_t p) { base[p + kSprVisible] = (l == 0 && i == ci.anim_idx) ? 1 : 0; });
  }
  // a guest call with f1 (radians, scale...) through Services::call
  bool call_f(GuestFn fn, uint64_t a0, uint64_t a1, uint64_t a2, uint64_t a3, int n, double f1) {
    if (!fn || !sv.call) return false;
    uint64_t args[4] = {a0, a1, a2, a3}, r = 0;
    return sv.call(ctx, base, fn, args, n, &f1, &r);
  }
  // Format 2 (hodlib/enemyai.EXT, the ids there): values answered, actions done on the clone's own object and
  // sprites, or through the game's own functions the proxy checked (Services: a missing one does nothing)
  double ext(int id, const double* a, int n) override {
    double a0 = n > 0 ? a[0] : 0, a1 = n > 1 ? a[1] : 0, a2 = n > 2 ? a[2] : 0;
    switch (id) {
      case 0: return ldf(base, obj + kVelX) / 60.0;
      case 1: return ldf(base, obj + kVelY) / 60.0;
      case 2: return dt > 0 && dt < 1 ? dt : 1.0 / 60;
      case 3: return sv.hard_var && sv.ok(base, sv.hard_var, 1, 1) && base[sv.hard_var] ? 1 : 0;
      case 4: return e.hit ? 1 : 0;
      case 5: {   // (in water: the game's IsWaterAt at its position)
        if (st_c == kNoStage) st_c = stage();
        if (!sv.water || !st_c) return 0;
        int32_t r = 0;
        return ask(sv.water, uint64_t(int64_t(std::floor(x()))), uint64_t(int64_t(std::floor(y()))), 0, &r) && (r & 0xFF) ? 1 : 0;
      }
      case 6: {
        if (a0 == 1) return has_target() ? room_at(ldf(base, obj + kTgtX), ldf(base, obj + kTgtY)) : 0;
        if (a0 == 2) return room_at(e.home_x, e.home_y);
        return room_at(x(), y());
      }
      case 10: {   // (frdm / thdm / sedm: their part's current key, +0x58, while below its key count; Services::dm_look)
        if (uint32_t q = sv.dm_look ? dm_part_obj() : 0) {
          const uint32_t k = ld32(base, q + kDmKey);
          return k < ld32(base, q + kDmKeyCount) ? double(k) : 0;
        }
        return anim_frame();
      }
      case 11: case 12: {   // room_left / room_right: its room's edges along the cell row at its feet (8 and 32 px above
                            // first, as the DLC engine), minus its x
        double l = 0, r = 0;
        if (!room_row(x(), y() - 8, &l, &r) && !room_row(x(), y() - 32, &l, &r) && !room_row(x(), y(), &l, &r)) return 0;
        return id == 11 ? l - x() : r - x();
      }
      case 7: {   // field(offset, kind): its own object, read only (the compiler's placement reads)
        if (!(a0 >= 0 && a0 < 0x20000) || a0 != std::floor(a0)) return 0;
        uint32_t o = obj + uint32_t(a0);
        int k = int(a1);
        uint32_t sz = k == 0 ? 1 : k == 1 ? 2 : 4;
        if (!sv.ok(base, o, sz, sz == 1 ? 1 : sz)) return 0;
        if (k == 0) return base[o];
        if (k == 1) return double(base[o] << 8 | base[o + 1]);
        if (k == 2) return double(ld32(base, o));
        float f = ldf(base, o);
        return std::isfinite(f) ? f : 0;
      }
      case 8: {   // sees_player: the game's line test from its position to its target's (1 clear; 1 when not known)
        if (!has_target()) return 0;
        bool clear = true;
        if (sv.sight && !sv.sight(ctx, base, x(), y(), ldf(base, obj + kTgtX), ldf(base, obj + kTgtY), &clear)) return 1;
        if (sv.sight) sight_c = int8_t(clear ? 1 : 0);   // (the AI view: only an answer the game gave)
        return clear ? 1 : 0;
      }
      case 9:   // has_path: 1 when its placement has a patrol path (the proxy's enemy paths)
        return sv.path_has && sv.path_has(base, obj) > 0 ? 1 : 0;
      case 44:   // `move path [SPEED]`: a movement setting (move 9), along its placement's patrol path (0: the path's speed)
        e.move = 9;
        e.speed = std::isfinite(a0) ? std::fabs(a0) : 0;   // (its sign ignored, as every move speed)
        return 0;
      case 32:   // velocity: a movement setting (move 8)
        e.move = 8;
        e.vel_x = std::isfinite(a0) ? a0 : 0;
        e.vel_y = std::isfinite(a1) ? a1 : 0;
        return 0;
      // (the picture actions act on every body sprite: ClassInfo::body_a / body_b, the first sprite but for cyupa,
      // halfh and maze; AI_ENGINE_SHARED_RULES.md §3)
      case 33:   // offset: each body sprite's offset (+0x10 / +0x14, what its vt+0x38 sub_8223F8C8 stores)
        if (std::isfinite(a0) && std::isfinite(a1))
          for_body([&](int, uint32_t, uint32_t p) {
            stf(base, p + kSprOffX, float(std::fmax(-4096.0, std::fmin(4096.0, a0))));
            stf(base, p + kSprOffX + 4, float(std::fmax(-4096.0, std::fmin(4096.0, a1))));
          });
        if (std::isfinite(a0) && std::isfinite(a1) && dm_looks_on()) {   // (its part and +260[0] placed by dm_sync)
          e.dm_ox = float(std::fmax(-4096.0, std::fmin(4096.0, a0)));
          e.dm_oy = float(std::fmax(-4096.0, std::fmin(4096.0, a1)));
        }
        return 0;
      case 34:   // opacity: the alpha byte of each body sprite's RGBA colour (+0x38, its vt+0x8C's store; the Imp's death fade)
        if (e.held) {   // (still held back: a fade means it is to be seen, so its body is shown first; its look is the AI's)
          release_hold();
          if (ci.show_at_start && !e.shown) show0();
          e.shown = true;
        }
        if (std::isfinite(a0))
          for_body([&](int, uint32_t, uint32_t p) { base[p + kSprColor + 3] = uint8_t(std::fmax(0.0, std::fmin(100.0, a0)) * 2.55 + 0.5); });
        if (std::isfinite(a0) && dm_looks_on() && sv.dm_look) e.dm_alpha = int(std::fmax(0.0, std::fmin(100.0, a0)) * 2.55 + 0.5);
        return 0;
      case 35:   // rotate: radians at +0x28 and its inner object's +0x38 (its vt+0x64's stores; the Imp's death spin, the
                 // Cave Troll's on its pose sprite 0x822FED28)
        if (std::isfinite(a0)) {
          const float r = float(std::fmod(a0, 360.0) * hodai::kDeg);
          for_body([&](int, uint32_t, uint32_t p) {
            uint32_t inner = ld32(base, p + 4);
            stf(base, p + kSprRot, r);
            if (inner && sv.ok(base, inner + kInnerRot, 4, 4)) stf(base, inner + kInnerRot, r);
          });
          if (dm_looks_on() && sv.dm_look) {   // (its part: the draw stores minus the joint angle at the sprite's +0x38)
            e.dm_rot = uint16_t(int32_t(std::lround(-std::fmod(a0, 360.0) * 65536.0 / 360.0)) & 0xFFFF);
            e.dm_rot_set = true;
          }
        }
        return 0;
      case 36:   // scale: each body sprite's vt+0x50 (both scales)
        if (std::isfinite(a0))
          for_body([&](int, uint32_t, uint32_t p) {
            if (ld32(base, ld32(base, p) + 0x50) == kFnSprScaleFn) call_f(sv.scale, p, 0, 0, 0, 1, std::fmax(0.0, std::fmin(16.0, a0)));
          });
        if (std::isfinite(a0) && dm_looks_on() && sv.dm_look) e.dm_scale = float(std::fmax(0.0, std::fmin(16.0, a0)));
        return 0;
      case 37:   // show 1 / hide (show 0): the visible byte (+0xC, what vt+0x20 sub_8225BF70 stores) of the body sprites.
                 // hide hides those shown and remembers them; show shows those again, so a pose its own code keeps
                 // hidden stays hidden. Without a hide before (or one that found none shown): the anim sprite, the one
                 // body sprite of every class but cyupa, halfh and maze, whose bodies are one sprite at a time
        if (e.held) {   // (still held back: its intro; the engine's show no longer comes)
          release_hold();
          e.shown = true;
        }
        if (a0 == 0) {
          uint32_t ma = 0, mb = 0;
          for_body([&](int l, uint32_t i, uint32_t p) {
            if (base[p + kSprVisible]) (l ? mb : ma) |= 1u << i;
            base[p + kSprVisible] = 0;
          });
          if (!e.hid) { e.hid_a = ma; e.hid_b = mb; }
          else { e.hid_a |= ma; e.hid_b |= mb; }
          e.hid = true;
        } else {
          uint32_t wa = e.hid_a, wb = e.hid_b;
          if (!e.hid || !(wa | wb)) { wa = 1u << ci.anim_idx; wb = 0; }
          for_body([&](int l, uint32_t i, uint32_t p) {
            if ((l ? wb : wa) >> i & 1) base[p + kSprVisible] = 1;
          });
          e.hid = false;
          e.hid_a = e.hid_b = 0;
        }
        if (ci.dm_sync) dm_show(a0 != 0);   // (frdm / thdm / sedm: their part's visible byte with the body)
        return 0;
      case 38:   // sound: sub_82250AD8(id, int x, int y)
        if (e.snd.allowed(e.vm.frame) && std::isfinite(a0) && a0 >= 0 && a0 < 0x10000)
          call_f(sv.sound, uint32_t(a0), uint64_t(int64_t(std::floor(x()))), uint64_t(int64_t(std::floor(y()))), 0, 3, 0.0);
        return 0;
      case 39:   // effect N at DX, DY (DX ahead of it)
        if (sv.effect && e.fx.allowed(e.vm.frame) && std::isfinite(a0) && a0 >= 0 && a0 < 256 && std::isfinite(a1) && std::isfinite(a2))
          sv.effect(ctx, base, int(a0), x() + a1 * ahead(), y() + a2);
        return 0;
      case 40:   // teleport DX, DY: the position +88 / +92 and its last one +112 / +116 (sub_822417E0 copies it there
        // each frame; the collision sub_82243EA8 puts the position back there when a point starts 16 px in a solid)
        if (std::isfinite(a0) && std::isfinite(a1) && std::fabs(a0) < 8192 && std::fabs(a1) < 8192) {
          float nx = float(x() + a0), ny = float(y() + a1);
          stf(base, obj + kPosX, nx);
          stf(base, obj + kPosY, ny);
          stf(base, obj + kPrevX, nx);
          stf(base, obj + kPrevY, ny);
        }
        return 0;
      case 41: {   // harmless: its attack value +168 0 while on (players take no touch damage), put back when off
        // (while the engine's hold keeps +168 at 0, attack_kept already holds its value: neither read nor put back)
        bool on = a0 != 0;
        if (on && !e.harmless && !e.held_harm) { e.attack_kept = ldf(base, obj + kAttack); stf(base, obj + kAttack, 0.0f); }
        else if (!on && e.harmless && !e.held_harm) stf(base, obj + kAttack, e.attack_kept);
        e.harmless = on;
        return 0;
      }
      case 42: {   // heal
        float m = ldf(base, obj + kHpMax);
        if (std::isfinite(m) && m > 0) { stf(base, obj + kHp, m); e.hp_last = m; }
        return 0;
      }
      case 43:   // own_sound N (`sound "NAME"`): its own bank's cue N at its position (the proxy's, Services::own_sound)
        if (sv.own_sound && e.snd.allowed(e.vm.frame) && std::isfinite(a0) && a0 >= 0 && a0 < 16)
          sv.own_sound(ctx, base, obj, int(a0), std::floor(x()), std::floor(y()));
        return 0;
      case 49:   // voice "VX_NAME": the sound table's entry a0 by name at its position (Services::voice, sub_82239218)
        if (sv.voice && sv.ok && e.snd.allowed(e.vm.frame) && std::isfinite(a0) && a0 >= 0 && a0 < hodsnd::kSoundTableN) {
          uint32_t nm = hodsnd::kSoundTable + uint32_t(a0) * hodsnd::kSoundTableRec;
          if (hodsnd::voice_entry_ok(base, nm, [&](uint32_t a, uint32_t n) { return sv.ok(base, a, n, 1); }))
            call_f(sv.voice, nm, uint64_t(int64_t(std::floor(x()))), uint64_t(int64_t(std::floor(y()))), 0, 4, 0.0);
        }
        return 0;
      default: return 0;
    }
  }
  double random01() override {
    e.rng = e.rng * 1103515245u + 12345u;
    return (e.rng & 0x7FFFFFFF) / 2147483648.0;
  }
  void time_in_state(double t) override { e.time_in_state = t; }

  // the movement setting, every frame after the AI ran (as hodai_engine.cpp's apply, without its box machinery). The
  // AI's gravity and walls choice first, every frame: in mode 1 the class's own think (run before the AI) may have
  // set them back. Last the side it now goes to (Enemy::last_dir, for the wall-hit flag next think). A move's speed is
  // at most the game's step cap (hodgame::kStepCap, about 8 px a frame: the game never moves it faster), except on
  // frank, whose own step has no cap (ClassInfo::step_cap)
  void apply(double dt) {
    struct Note {   // (at every return; and the hold's record again, after a move wrote vx; the side fields as the
      ExeHost& h;   // engine leaves them, for note_own next frame; Enemy::lift for the next think: this think's
      bool lift;    // own lift lasts through this apply, its moves included)
      ~Note() {
        float v = ldf(h.base, h.obj + kVelX);
        h.e.last_dir = h.ci.collides && h.base[h.obj + kCollide] ? (v > 0 ? 1 : v < 0 ? -1 : 0) : 0;
        if (h.e.hold) h.note_hold();
        h.record_own();
        h.e.lift = lift;
        if (lift) h.e.flight = true;   // (Services::vy_keep: until it stands again)
      }
    } note{*this, e.jumped > 0};
    double jumped = e.jumped;   // (this think's jump, if any: its speed again below, with the final vx)
    e.jumped = 0;
    if (e.gravity >= 0) base[obj + kGravityOn] = e.gravity ? 1 : 0;
    if (e.walls >= 0 && ci.collides && (!e.walls || has_feet(base, obj, sv.ok))) base[obj + kCollide] = e.walls ? 1 : 0;
    // its collision off (the exe's gravity is off with it): the engine's gravity when the AI or the class has it on, by
    // the game's rule (hodgame::fall: its scale +232 and t^2 term), not on the frame of a jump (as the game's jump frame)
    bool fall = ci.collides && e.walls == 0 && (e.gravity == 1 || (e.gravity < 0 && base[obj + kGravityOn]));
    if (!fall || jumped > 0) e.fall_t = 0;
    // (mode 1's held side: keep_hold, right after the class's own think; a move that faces by itself ends it here too)
    if (e.hold && (e.move == 1 || e.move == 2 || e.move == 4 || e.move == 5 || e.move == 6 || e.move == 9)) e.hold = 0;
    // (an attack own under way, atk_holds: the AI's move waits. Mode 2: it stands while it attacks (a flyer hovers);
    // mode 1: its own think moves it through its attack. The engine's own gravity while walls are off goes on)
    // (mode 1 with AttackOwn::still: it stands, vx 0 and vy 0 while its gravity is off; otherwise its own think's
    // velocity stands, but a feet-only class is not carried into a wall it sees ahead: ExeHost::feet_only)
    if (atk_holds()) {
      if (mode == MODE_REPLACE) {
        stf(base, obj + kVelX, 0.0f);
        if (flying()) stf(base, obj + kVelY, 0.0f);
      } else if (atk_still()) {
        stf(base, obj + kVelX, 0.0f);
        if (!base[obj + kGravityOn]) stf(base, obj + kVelY, 0.0f);
      } else {
        float v = ldf(base, obj + kVelX);
        if (v != 0 && std::isfinite(v) && feet_only() && wall_ahead(v > 0 ? 1 : -1)) stf(base, obj + kVelX, 0.0f);
      }
      if (fall && !(jumped > 0))
        stf(base, obj + kVelY, float(clampv(hodgame::fall(ldf(base, obj + kVelY), gravity_k(), dt, &e.fall_t))));
      return;
    }
    if (e.move < 0) {
      e.pdir = 0;
      if (fall && !(jumped > 0))
        stf(base, obj + kVelY, float(clampv(hodgame::fall(ldf(base, obj + kVelY), gravity_k(), dt, &e.fall_t))));
      return;
    }
    // (a move's speed at most the game's step cap; frank's own step has none: kMaxSpeed, as the engine writes at most)
    double cap = ci.step_cap ? hodgame::kStepCap / 60 : kMaxSpeed / 60;
    double sp = std::isfinite(e.speed) ? std::fmin(std::fabs(e.speed), cap) : 0.0, s = sp * 60;
    double vx = ldf(base, obj + kVelX), vy = ldf(base, obj + kVelY);
    const double vx_own = vx;   // (the class's own walk as its think left it)
    double tx = ldf(base, obj + kTgtX), ty = ldf(base, obj + kTgtY);
    bool t = has_target(), fly = flying();
    int dir = ahead();
    // (toward a side its own wall / ledge turn turned it away from in this AI state, ExeHost::own_block: neither
    // turned back nor moved that way, so the class's turn stands and it is not pushed into the wall again, where
    // buer's wall hit would repeat its sparks and sound every frame. Its own walk is kept unless that goes that way
    // too (then 0): fm68 draws vx 0 as left, 0x822DF7B4..0x822DF7C4, which would end a block on its right)
    auto toward = [&](double gx, double gy, bool vertical) {
      double dx = gx - x(), dy = gy - y(), d = vertical ? std::hypot(dx, dy) : std::fabs(dx);
      if (d < sp + 1) { vx = 0; if (vertical) vy = 0; return; }
      vx = s * dx / d;
      if (vertical) vy = s * dy / d;
      if (std::fabs(dx) > 1) {
        int side = dx > 0 ? 1 : -1;
        if (own_block(side, gx)) vx = (vx_own > 0 ? 1 : vx_own < 0 ? -1 : 0) == side ? 0 : vx_own;
        else set_facing(side);
      }
    };
    if (e.move != 5) e.pdir = 0;
    switch (e.move) {
      case 0: vx = 0; if (fly) vy = 0; break;
      case 1: if (t) toward(tx, ty, false); else vx = 0; break;
      case 2: if (t) toward(2 * x() - tx, y(), false); else vx = 0; break;
      case 3: vx = dir * s; break;
      case 4: toward(e.home_x, e.home_y, fly); break;
      case 5: {   // patrol: turns at walls and (walking, or on feet points of its own) at ledges, on its own side
        // (Enemy::pdir: in mode 1 the class's own think may face it back every frame; its side is not read back)
        // (mode 2: nothing but the AI turns it, so its side is read as before)
        int pd = mode == MODE_EXTEND && e.pdir ? e.pdir : dir;
        if (wall_ahead(pd) || ((!fly || on_feet()) && ledge_ahead(pd))) pd = -pd;
        e.pdir = pd;
        set_facing(pd);
        dir = pd;
        vx = dir * s;
        break;
      }
      case 6: if (t) toward(tx, ty, fly); else { vx = 0; if (fly) vy = 0; } break;
      case 7: vx = 0; vy = 0; break;
      case 8: vx = e.vel_x * 60; vy = e.vel_y * 60; break;   // (velocity VX, VY: px a frame; it does not turn it)
      case 9: {   // its patrol path: the proxy's step toward the path's point (pausing there), at most the step cap
        double pvx = 0, pvy = 0;
        int k = sv.path_step ? sv.path_step(base, obj, e.speed > 0 ? s : 0, fly, &pvx, &pvy) : -1;
        if (k != 1 || !std::isfinite(pvx) || !std::isfinite(pvy)) pvx = pvy = 0;
        // (its walk while it moves, not the stand its own idle shows: the slide game test 303 found)
        if (k >= 0 && sv.path_anim) {
          int a = sv.path_anim(base, obj, k);
          if (a >= 0) anim(a);
        }
        double m = std::hypot(pvx, fly ? pvy : 0), lim = cap * 60;
        if (m > lim) pvx *= lim / m, pvy *= lim / m;
        vx = pvx;
        if (fly) vy = pvy;
        if (std::fabs(pvx) > 1) {
          int side = pvx > 0 ? 1 : -1;
          if (own_block(side, x() + side * 16)) vx = 0;
          else set_facing(side);
        }
        break;
      }
    }
    if (e.leash > 0) {
      double nx = x() + vx * dt;
      if (std::fabs(nx - e.home_x) > e.leash && std::fabs(nx - e.home_x) > std::fabs(x() - e.home_x)) vx = 0;
    }
    // (feet points and no wall points, its collision on: evil, snip0, disk00 and fu_sg register only feet points in their
    // activations, so the game's collision never stops them sideways. The AI's move does not carry it into a wall it
    // sees on the side it goes: wall_ahead, evil's own wall check there, Disc Armor's while it stands, the fixed probe
    // for the others)
    if (vx != 0 && feet_only() && wall_ahead(vx > 0 ? 1 : -1)) vx = 0;
    if (jumped > 0) vy = -jump_v(jumped, vx);   // (the game caps the (vx, vy) step as a whole)
    else if (fall) vy = hodgame::fall(vy, gravity_k(), dt, &e.fall_t);
    stf(base, obj + kVelX, float(clampv(vx)));
    stf(base, obj + kVelY, float(clampv(vy)));
  }
};

// One think call of a clone object with an AI. own() runs the class's own think (the live original); the context is
// the caller's (r3 = obj, f1 = dt) and is the same afterwards (the proxy's guest calls put it back).
template <typename Own>
inline void think(void* ctx, uint8_t* base, uint32_t obj, double dt, int mode, const hodai::Program& prg, Enemy& e,
                  const Services& sv, const ClassInfo& ci, Own own) {
  if (sv.view) sv.view->filled = false;   // (the AI view: filled below only when the AI steps)
  // (Services::vy_keep: while the AI's jump is in the air, the state and vertical speed its own think starts with)
  bool vk = mode == MODE_EXTEND && e.flight && sv.vy_keep_off && sv.vy_keep_states && sv.ok &&
            sv.ok(base, obj + sv.vy_keep_off, 4, 4);
  uint32_t vk_st = vk ? ld32(base, obj + sv.vy_keep_off) : 0;
  vk = vk && vk_st < 32 && (sv.vy_keep_states >> vk_st & 1);
  const float vk_vy = vk ? ldf(base, obj + kVelY) : 0.0f;
  if (mode == MODE_EXTEND) own();
  if (base[obj + kDying]) {   // dying: the AI rests; its own think plays the death
    e.flight = false;
    e.atk_on = false;         // (an attack own is let go; its death code set its own state: nothing put back)
    if (e.harmless || e.held_harm) {   // (format 2's harmless, the start hold: its attack value back, for a revive)
      stf(base, obj + kAttack, e.attack_kept);
      e.harmless = e.held_harm = false;
    }
    e.held = false;
    if (e.move >= 0) {        // (the AI moved it: it stops)
      stf(base, obj + kVelX, 0.0f);
      if (!base[obj + kGravityOn] || !base[obj + kCollide]) stf(base, obj + kVelY, 0.0f);
      e.move = -1;
    }
    if (mode == MODE_REPLACE) own();
    e.started = false;
    return;
  }
  // not activated yet (its sprites still loading: the base update runs its vt+104 later, which registers its box and
  // sets its collision): the AI waits, so it never moves or turns collision on before the class has its points
  if (!base[obj + kActivated]) return;
  if (!e.started) {
    uint32_t h = ld32(base, obj + kHandle);
    if (e.harmless || e.held_harm) stf(base, obj + kAttack, e.attack_kept);   // (harmless / the hold: its value back)
    e = Enemy();
    e.started = true;
    {   // (its seed: offline its handle and this process's nonce; online, or when the game can't be asked, the same on
        // every machine: its handle and the host's stage seed, or its handle's alone while that seed is not here;
        // HOD_AI_SEED's either way: AI_ENGINE_SHARED_RULES.md §1)
      uint64_t on = 1;
      if (!sv.online || !sv.call || !sv.call(ctx, base, sv.online, nullptr, 0, nullptr, &on)) on = 1;
      int net = hodai::SEED_OFFLINE;
      uint32_t stage = 0;
      if (on & 0xFF) {
        net = hodai::SEED_ONLINE_WAIT;
        const uint32_t lobby = sv.ok && sv.ok(base, hodai::kGameState + hodai::kGameLobby, 4, 4)
                                   ? ld32(base, hodai::kGameState + hodai::kGameLobby) : 0;
        if (lobby && sv.ok(base, lobby, hodai::kLobbySeed + 4, 4) && base[lobby + hodai::kLobbySeeded]) {
          net = hodai::SEED_ONLINE;
          stage = ld32(base, lobby + hodai::kLobbySeed);
        }
      }
      e.rng = seed_switch().seed(h, 0, net, stage);
    }
    // home: where it stands when its AI starts (after the activation, whose snap to the floor moves only +92: the spawn
    // point +80/+84 can lie 19 px over it, so "distance(home) < 8" would never hold), as hodai_engine.cpp and the preview
    e.home_x = ldf(base, obj + kPosX);
    e.home_y = ldf(base, obj + kPosY);
    if (!std::isfinite(e.home_x) || !std::isfinite(e.home_y)) {
      e.home_x = ldf(base, obj + kSpawnX);
      e.home_y = ldf(base, obj + kSpawnY);
    }
    hodai::start(prg, e.vm);
    if (mode == MODE_REPLACE) {   // its own think would have set these: a walker collides and falls, a flyer floats
      if (ci.collides && has_feet(base, obj, sv.ok)) base[obj + kCollide] = 1;
      base[obj + kGravityOn] = ci.flyer || !ci.collides ? 0 : 1;
      if (ci.hidden_start && ci.show_at_start) {   // (held back: its body stays as its activation hid it, no touch damage)
        e.held = e.held_harm = true;
        e.attack_kept = ldf(base, obj + kAttack);
        stf(base, obj + kAttack, 0.0f);
      }
    }
  }
  ExeHost h(ctx, base, obj, e, sv, ci, mode);
  h.dt = dt;   // (as its own think got it: its timers, ExeHost::air_timer_turn)
  if (ci.no_turn && !e.side) e.side = h.class_side();   // (the AI's own side, from the class at its start)
  if (e.flight) {   // (the AI's jump: over once it stands again; else the vertical speed its own write dropped, back)
    if (h.on_ground() && !e.lift) {
      e.flight = false;
    } else if (vk) {
      // its write leaves exactly 0, or air_f once its think end added that (0 x speed, then + 5.0); a think that did
      // not write leaves vk_vy or vk_vy + air_f, which stays as it is
      const float v = ldf(base, obj + kVelY), f = float(sv.air_f);
      if ((v == 0.0f || v == f) && v != vk_vy && v != vk_vy + f && std::isfinite(vk_vy))
        stf(base, obj + kVelY, float(clampv(double(vk_vy) + v)));
    }
  }
  if (mode == MODE_EXTEND) {   // (right after its own think: its own wall / ledge turn, then the hold)
    h.note_own();
    h.keep_hold();
    h.air_side();
  }
  // (ClassInfo::hidden_start: held back until a player is in its room; the AI's show / hide / opacity ends it too)
  if (mode == MODE_REPLACE && e.held && h.player_in_room()) h.release_hold();
  if (mode == MODE_REPLACE && ci.show_at_start && !e.shown && !e.held) e.shown = h.show0();   // (once; again after a revive)
  // (once at the mode-2 start, again after a revive: the drawn flip as +120 says. The zombie's activation sets none,
  // and the class's own think, which would turn it, does not run here)
  if (mode == MODE_REPLACE && !e.lined) {
    h.line_up();
    e.lined = true;
  }
  // (mode 2: the per-frame part of the class's think its turns rely on, which its think would run first: the axe
  // knight's side and shield from its first sprite's flip, ExeHost::axe_sync; maze's, ExeHost::maze_sync)
  if (mode == MODE_REPLACE && ci.axe_sync) h.axe_sync();
  if (mode == MODE_REPLACE && ci.maze_sync) h.maze_sync();
  h.attack_track();   // (an attack own under way: over, its state put back in mode 2?)
  if (h.atk_runs()) {   // (mode 2, AttackOwn::run: the class's own think runs its attack; the AI waits, its timers on)
    own();
    double hp = ldf(base, obj + kHp);
    if (std::isfinite(hp)) e.hp_last = hp;
    e.vm.time += 1.0 / hodai::kFps;   // (the AI's clock goes on: time_in_state and waits count the attack too)
    if (base[obj + kDying]) e.atk_on = false;
    return;
  }
  {   // (format 2's `hit`: its HP fell since its last think)
    double hp = ldf(base, obj + kHp);
    e.hit = e.hp_last >= 0 && std::isfinite(hp) && hp < e.hp_last;
    e.hp_last = std::isfinite(hp) ? hp : e.hp_last;
  }
  hodai::step(prg, e.vm, h);
  h.apply(dt > 0 && dt < 1 ? dt : 1.0 / 60);
  // (mode 2, frdm / thdm / sedm: what their think does for their part every frame, after the AI's step so its `anim`
  // request is applied this frame, as their handlers' are by the part step that follows them: ExeHost::dm_sync)
  if (mode == MODE_REPLACE && ci.dm_sync) h.dm_sync();
  if (sv.view) h.senses(*sv.view);
}

}  // namespace hodexe
