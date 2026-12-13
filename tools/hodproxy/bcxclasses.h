// bcxclasses.h: what the tools know of each base-game class that base clones copy (hodproxy.cpp's bcx section):
// which classes have no sprites path, are data only, have no collision or step cap of their
// own, how each class's own code turns it (kTurn), its own wall / ledge checks, airborne gravity and timers, "only my
// AI" (kReplace, kStartWrite, kDmSync), bodies, `attack own` (kAttack) and own animation waits (kOwnWait), with the
// code words each is checked against at the first stage; the exe addresses those tables and bcx.h use (kFn*,
// kHeapHolder, kSpriteVtable, ...; kVtSlots / kVtMax size only the proxy's vtable copies); and bcx_info (hodai_exe.h
// ClassInfo per class). Pure data and lookups, moved out of hodproxy.cpp unchanged.
// Host interface (the includer declares these before including this header):
//   kNumBase                      constexpr int: the number of base classes the tools offer
//   const char* bcx_base_name(int c)   class c's name (0 <= c < kNumBase); every lookup here is by that name
// (hodproxy.cpp: its kBaseClasses table.) Needs <cstdint>, <cstring>, <array> and hodai_exe.h (included below).
#pragma once

#include <array>
#include <cstdint>
#include <cstring>

#include "../enemyai/hodai_exe.h"


constexpr uint32_t kVtSlots = 44, kVtMax = 512, kCodeLo = 0x82220000, kCodeHi = 0x82220000 + 0x6AC8C8;
constexpr uint32_t kHeapHolder = 0x828F5778, kPkgTable = 0x8291D9D4, kSpriteVtable = 0x821E1408;
constexpr uint32_t kFnAlloc = 0x825FC4B0, kFnStrMake = 0x82249098, kFnStrAssign = 0x822490E8, kFnStrFree = 0x82371AF8,
                   kFnSprMake = 0x8223FA60, kFnVecInsert = 0x823916C0, kFnPkgEntry = 0x8259B9C0, kFnSetAnim = 0x8225CEC0,
                   kFnOnGround = 0x82240348, kFnLoadMain = 0x82240B88, kFnSprLoad = 0x8225BF80;
// the game's own online test (enemysync.h kFnOnline, read only; & 0xFF: a session with more than one member): the AI
// copies' seeds (hodai_exe.h Services::online, AI_ENGINE_SHARED_RULES.md §1)
constexpr uint32_t kFnNetOnline = 0x8243F6D0;
// the AI's collision probes (the stage-guarded services a DLC enemy gets: x, y [, slopes] -> push, read only) and the
// DLC shot path of a stand-in's queue drain sub_82252A68 (index, a 460-byte heap block, the full shot's constructor)
constexpr uint32_t kFnWallL = 0x8225B080, kFnWallR = 0x8225B0C8, kFnFloor = 0x8225B150, kFnShotIndex = 0x82486AB0,
                   kFnShotMake = 0x8248DB90, kShotSize = 0x1CC, kShotRoom = 0x4000;
// the cell type query sub_823C31D8(stage, x, y) (a leaf that only reads the stage's layers), the stage pointer the
// probe services load (lis r10,0x8292; lwz r10,-0x26E8(r10)), and the slope sets the wall loop asks (sub_82245998 /
// sub_82245A80, whose values hodai_exe.h's slope() holds)
constexpr uint32_t kFnCell = 0x823C31D8, kStageVar = 0x8291D918, kFnSlopeA = 0x82245998, kFnSlopeB = 0x82245A80;
// the floor query sub_823C2D80(x, y, out, fall through) itself (for a clone with +300 set: sub_82243EA8 passes that
// flag as r6, the service 0x8225B150 passes 0), and the sprite's flip store sub_8225C258 (vt+0x70: stw r4,0x30(r3);
// blr), called on the clone's own sprites when its AI turns it with its class's inline turn (hodai_exe.h flips;
// the face helpers and the classes' turn functions call it themselves)
constexpr uint32_t kFnFloorQ = 0x823C2D80, kFnSprFlip = 0x8225C258;
// format 2 (hodai_exe.h Services, ExeHost::ext), each checked at the first stage, fail closed: the game's positional
// sound sub_82250AD8(id, x, y); the sprite's vt+0x50 scale sub_8225C100; IsWaterAt sub_823C2340(x, y); the line test
// sub_8224E890(&a, &b) (f1 0.0 when clear); the particle of the Axe Knight's dust (its vt+0xB0 sub_822F5180: a 0x90-byte
// block from the heap holder's +0x30, sub_8222DD18(obj, f1 65535, &params), its vt+0x18(obj, &pos), sub_822328E8(&handle,
// obj), its vt+0(obj, 1) when the handle is -1); the game state's difficulty byte (sub_82223348 builds the state at
// 0x82933588 once; +0xFC4)
constexpr uint32_t kFnSound = 0x82250AD8, kFnSprScale = 0x8225C100, kFnWater = 0x823C2340, kFnSight = 0x8224E890,
                   kFnFxMake = 0x8222DD18, kFnFxReg = 0x822328E8, kFxVtable = 0x821E08C8, kFxSize = 0x90,
                   kHardVar = 0x82933588 + 0xFC4;
constexpr size_t kMaxClones = 64;
static const char* const kNoSprites[] = {"ent", "final", "buer", "troop",   // (no generic sprite path: not in v1)
                                         "fafni", "puppet", "last", "brau", "death", "asyu", "x1dr00"};   // (the bosses: data only)
// the base-game bosses: data only (no AI, sprites or gravity of their own), boss settings only ("poke" lines: their boss
// byte +0xEC cleared, a mini-boss; Gergoth's fall done +0xF3C1 set, he keeps the floor)
static const char* const kDataOnly[] = {"fafni", "puppet", "last", "brau", "death", "asyu", "x1dr00"};

// classes whose code registers no collision points or box of its own (a scan of the 43 classes' own code and inherited
// vt+104 for calls of sub_82243A78 / 82243AC0 / 82243B08 / 82243B90, ENEMY_AI.md 4.5): "walls" does nothing on them
static const char* const kNoCollision[] = {"majo", "spec00", "sf_bor", "imp", "maze", "frdm", "thdm", "sedm", "boosk",
                                           "oferia", "wdrag", "amala", "armc02", "fu_he", "harpy"};
// classes whose step (vt+0x74) is their own, without the game's 8 px a frame cap: frank's sub_82316CC8 (every other
// class has sub_82241F10, a scan of the 43 vtables): the engine neither caps its speed nor solves its jump with the cap
static const char* const kNoStepCap[] = {"frank"};
// How each class's own code turns it (ENEMY_AI.md 4.5 "Turning": each class's code read for the face helpers
// sub_82242A88 / sub_82242960, vt+0x70 calls on its sprites and +120/+124 stores, 2026-11-15; round 43 added the
// fields its turns write and the classes whose only turn code is their activation). The engine turns a clone with
// the same code (hodai_exe.h ExeHost::turn_to, ClassInfo::turn):
//   face   its own code turns through the face helpers: sub_82242A88 is called on the clone (cyupa then copies
//          +260's first flip onto +244's first, 0x822FE2C4..0x822FE2F8; mimi00's own face function 82336A30 makes the
//          same stores but -0.0 in +124 facing left; succ's own flips in 0x82355E58 also set +0xF40C = +-1.0 with
//          the flip, which the engine's turn writes too; maze's think re-derives its parts every frame: maze sync)
//   fn     a turn function of its own, side in f1 (frank sub_82316D90: +260's first two and +244's first, its side
//          +0xF3F0; frdm / thdm / sedm sub_8234EEB8: +260's and +244's first, its side +0xF3C0, the object at
//          +0xF3A8's +0x28 and +0x10 bit 0): that function is called on the clone
//   flips  an inline turn: the same sprites flipped through their own vt+0x70 and the fields that turn writes with
//          the flip (side: halfh's walking direction, sakyu's kept flip, ...; evil's speed negated, YA_SK7's
//          +0xF458 cleared; fm68's vx in its walk state); state numbers set in the same block are the class's state
//          machine's, not the turn's, and are not written. Also the classes whose only turn code is their activation
//          (nirus, syoku, wdrag, oferia: its flips of the lists from +120, and their side fields), buer, whose turn
//          (inline in its think) is copied (its own vector +0xF3A8, +0xF3BC, vx, its table in its states 2 / 3), and
//          pros, whose own turn 82346618 picks its target's side and so is copied store by store (EXTRA_PROS)
//   none   boosk and ent (TurnMore::no_turn): their own code never turns them after the activation (boosk's changes of
//          direction are rotations: its corners set +0xF3B4 and +0xF3D7, sub_822FB180 rotates +0xF3BC toward it and
//          sets the angle +0xF3D8 on its sprites through vt+0x64, its flip set once; ent's activation sets its side
//          and model mirror once), so as the DLC engine's NO_FLIP bases nothing of them is turned or written: the AI
//          keeps its own side (hodai_exe.h Enemy::side), read from the class at its start (their sites below)
//   base   no turn code of its own (its body is never turned by its code): the base class's face helper sub_82242A88
// A class's walk is part of its turn where its code ties them (the axe knight's +0xF3C0 and turn timer, fm68's vx and
// timers, pros's state-6 walk, evil's speed, buer's direction), so a class that faces its walk keeps the AI's side by
// itself (game items 58 / fm68); boosk, buer and ent have no face-helper fallback (it would flip a sprite they don't
// draw)
// Each class's sites are checked at the first stage (fail closed: a word that differs or can't be read turns that
// class back to the base face helper); `word` 0 = a bl to `fn`.
constexpr uint32_t kFnFaceTo = 0x82242A88, kFnFaceVel = 0x82242960, kFnSprGetFlip = hodexe::kFnSprGetFlip,
                   kFnSprPos = 0x822400E0, kFnSprPlace = 0x82271ED0, kFnSprOffSet = 0x82240070,
                   kFnFrankTurn = 0x82316D90, kFnDmTurn = 0x8234EEB8, kFnHandleObj = 0x82232BA0,
                   kFnSprOff = 0x82281500, kFnProsPart = 0x82250A78, kFnSprShow = hodexe::kFnSprShow;
constexpr uint32_t kLwzVt70 = 0x816B0070;   // lwz r11,0x70(r11): a sprite's vt+0x70 loaded for the call
static constexpr uint32_t bl_word(uint32_t pc, uint32_t target) { return 0x48000001u | ((target - pc) & 0x03FFFFFCu); }
struct TurnSite { uint32_t at, word; };
using CI = hodexe::ClassInfo;
enum { TF_COPY_B0 = 1, TF_AXE = 2, TF_MAZE = 4, TF_DM = 8 };   // (TF_DM: ClassInfo::dm_sync, with kDmSync's words)
// what a few classes need beyond the common fields (hodai_exe.h ClassInfo: its defaults when absent)
struct TurnMore {
  uint32_t face_list = 260, face_idx = 0, face_field = 0, right_byte = 0;
  int8_t pol120 = 1;
  bool no_helper = false, no_turn = false;
  uint32_t state_off = 0, busy_states = 0, pc_list = 0, pc = 0, pc_states = 0;
  uint32_t walk_off = 0, walk_states = 0;   // (hodai_exe.h ClassInfo::walk_off: evil's +0xF3C8 in its state 1)
};
struct TurnClass {
  const char* name;
  uint8_t kind;
  uint32_t pa, pb;      // the sprites its turn flips: bit i = sprite i of +260 / +244 (CI::kAll: the whole list)
  uint8_t extra, flags; // CI::EXTRA_*, TF_*
  uint32_t right;       // the flip value its art is drawn facing right with
  CI::Side side[CI::kSides];   // the fields its turn writes with the flip (hodai_exe.h ExeHost::side_stores)
  uint32_t fn;
  TurnSite site[28];
  const TurnMore* more;
};
constexpr uint32_t kA = CI::kAll;
constexpr uint8_t F32 = CI::SIDE_F32, FLIP = CI::SIDE_FLIP, SIGN = CI::SIDE_SIGN, NEG = CI::SIDE_NEG,
                  ZERO = CI::SIDE_ZERO, SET = CI::SIDE_SET, SUB = CI::SIDE_SUB;
constexpr uint32_t kState0 = 1u << 0, kState1 = 1u << 1;
// halfh: its +120 > 0 is left (its activation 0x8232E910..0x8232E9C0 flips every sprite to 2, its left, when +120 >=
// 0.0; its think starts +0xF58C = -(+120), 0x823243F0..0x82324448)
static const TurnMore kMoreHalfh = {.pol120 = -1};
// the axe knight and fm68: their state +0xF3A4 (their thinks' switches 0x822F35BC / 0x822E1144)
static const TurnMore kMoreF3A4 = {.state_off = 0xF3A4};
// evil: its state +0xF3A4 (its think's switch 0x822DD1D8..0x822DD1E8, state 1 = sub_822DD730 at 0x822DD234), whose wall
// bounce (its check sub_822DEA40 at 0x822DD750, at its box's edge on +0xF3C8's side, 0x822DEAA8..0x822DEAE0) negates vx
// and its speed +0xF3C8 (0x821F8A50's -1.0, 0x822DD770 / 0x822DD77C / 0x822DD7A8, stores 0x822DD7E8 / 0x822DD7EC) and
// draws nothing: in state 1 the side it goes is +0xF3C8's sign (> 0 right, as its check reads it)
static const TurnMore kMoreEvil = {.state_off = 0xF3A4, .walk_off = 0xF3C8, .walk_states = kState1};
// pros: its state +0x127DC (its think's switch 0x82343ACC, the offset at 0x8234392C)
static const TurnMore kMorePros = {.state_off = 0x127DC};
// dula00: its state +0xF3B8 (its think's switch 0x82305A7C, 21 states from the table 0x821DF330); 9 plays animation 6
// and goes to 10, which toggles the flip at animation 6's midpoint (0x82306D24..0x82306DF0) and goes to 7. An AI turn
// waits there; a held side is turned once dula00 is out of them (hodai_exe.h keep_hold)
static const TurnMore kMoreDula = {.state_off = 0xF3B8, .busy_states = (1u << 9) | (1u << 10)};
// boosk: its third sprite of +260 is the one its activation draws (0x822F74F4..0x822F7598: flip 2 when +0xF3B4 > 0.0
// and its placement byte +0xF3AC is 0, or +0xF3B4 < 0.0 and +0xF3AC is set; its vt+0x88 copies that flip onto +244's
// first, 0x822F97BC..0x822F9888); +260's first is never turned by its code. Never turned (no_turn): the third
// sprite's drawn side is only read, for the AI's side at its start
static const TurnMore kMoreBoosk = {.face_idx = 2, .right_byte = 0xF3AC, .no_helper = true, .no_turn = true};
// buer: its three sprites are in its own vector +0xF3A8 (its vt+8 0x822C970C..0x822C97C8), +260 is not used; its side
// is +0xF3BC (its activation 0x822C99C8..0x822C9A08: -1.0 when +120 < 0.0), which its turn negates and its second
// sprite follows in states 2 / 3 (+0xF3A4)
static const TurnMore kMoreBuer = {.face_field = 0xF3BC, .no_helper = true, .state_off = 0xF3A4, .pc_list = 0xF3A8,
                                   .pc = 1u << 1, .pc_states = (1u << 2) | (1u << 3)};
// ent: no sprite of its own; its side +0x13414 and its model object's mirror flags, set once by its activation
// 0x8230A950 and never by its think: never turned (no_turn), its side only read for the AI's side at its start
static const TurnMore kMoreEnt = {.face_field = 0x13414, .no_helper = true, .no_turn = true};
static const TurnClass kTurn[] = {
    // face: the call sites read in each class's own code
    {"zombi", CI::TURN_FACE, 1, 0, 0, 0, 2, {}, kFnFaceTo, {{0x8236EBD0, 0}, {0x8236F3E8, 0}}, nullptr},
    {"ya_skl", CI::TURN_FACE, 1, 0, 0, 0, 2, {}, kFnFaceTo, {{0x8236E2F4, 0}, {0x8236E4E4, 0}}, nullptr},
    // (the axe knight: its think's preamble re-derives side and shield from the flip every frame: TF_AXE. Its walk
    // state 1 (0x822F3648..): the preamble walks vx = +0xF3C0 * +0xF400 on the ground (0x822F338C, 0x822F33A4,
    // vmulfp128 0x822F33EC, std 0x822F34A4), state 1 faces by vx every frame (bl sub_82242960 0x822F37C4) and its wall
    // turn negates +0xF3C0 (0x822F3738 / vxor128 0x822F3760 / 0x822F376C): an AI turn in state 1 gives +0xF3C0 its
    // side, so it walks the way it is drawn and its own facing keeps it (game item 58's flick); the state +0xF3A4.
    // Both of its state-1 turns take 5.0 off its turn timer +0xF3FC (r30 = obj+0xF3FC 0x822F3650 / 0x822F365C; 5.0
    // from 0x821D8700 via r28 0x822F36C4 / 0x822F36CC / 0x822F36D0; the timer turn's fsubs 0x822F3728, the wall
    // turn's 0x822F3780, the store 0x822F3784): an AI turn there does too, so its timer turn does not follow it)
    {"axe_am", CI::TURN_FACE, 1, 0, 0, TF_AXE, 2, {{0xF3C0, SIGN, kState1}, {0xF3FC, SUB, kState1, 5.0f}}, kFnFaceTo,
     {{0x822F385C, 0}, {0x822F421C, 0}, {0x822F338C, 0x6157F3C0}, {0x822F33A4, 0x7DBFBC2E}, {0x822F33EC, 0x17FEF8B5},
      {0x822F34A4, 0xF97F0080}, {0x822F3738, 0x7DBFBC2E}, {0x822F3760, 0x17FEFB35}, {0x822F376C, 0x7DBFBD2E},
      {0x822F37C4, bl_word(0x822F37C4, kFnFaceVel)}, {0x822F35B8, 0x3AB5F3A4}, {0x822F35BC, 0x81750000},
      {0x822F3650, 0x3FDF0001}, {0x822F365C, 0x3BDEF3FC}, {0x822F36C4, 0x3D60821E}, {0x822F36CC, 0x3B8BDF30},
      {0x822F36D0, 0xC01CA7D0}, {0x822F3728, 0xEC0D0028}, {0x822F3780, 0xEC0C0028}, {0x822F3784, 0xD01E0000},
      {0x821D8700, 0x40A00000}},
     &kMoreF3A4},
    {"armc02", CI::TURN_FACE, 1, 0, 0, 0, 2, {}, kFnFaceVel, {{0x822C8B8C, 0}}, nullptr},
    {"eye", CI::TURN_FACE, 1, 0, 0, 0, 2, {}, kFnFaceVel, {{0x822CC858, 0}}, nullptr},
    {"harpy", CI::TURN_FACE, 1, 0, 0, 0, 2, {}, kFnFaceTo, {{0x822D396C, 0}, {0x822D3B10, 0}}, nullptr},
    {"grasha", CI::TURN_FACE, 1, 0, 0, 0, 2, {}, kFnFaceTo, {{0x823213F8, 0}}, nullptr},
    {"matan0", CI::TURN_FACE, 1, 0, 0, 0, 2, {}, kFnFaceTo, {{0x8232F5A4, 0}}, nullptr},
    // (maze: its face calls; its think's preamble 0x82332354..0x8233260C: the first sprite's vt+0x74, the side
    // factor +0xF4A8 from 1.0 / -1.0 (0x82102FDC / 0x821030C8 off r22 = 0x82103B00), 3.0 (0x821BE748 off r27), the
    // place call of +260's third sprite (li r6,0 / li r5,2, vsubfp128, bl sub_82271ED0), the four vt+0x70 loads of
    // its loops over +244 and +260 from the second on (mr r28,r19 = 1), 0.0 compared (0x821030C4))
    {"maze", CI::TURN_FACE, 1, 0, 0, TF_MAZE, 2, {}, kFnFaceTo,
     {{0x82333328, 0}, {0x823335D0, 0}, {0x82332380, 0x816B0074}, {0x82332394, 0x3ACB3B00}, {0x82332398, 0x3B5AF4A8},
      {0x823323A0, 0xC016F4DC}, {0x823323A4, 0xC3F6F5C8}, {0x823323EC, 0xC01BD508}, {0x82332440, 0x38C00000},
      {0x82332448, 0x38A00002}, {0x82332450, 0x17FFF075}, {0x82332478, bl_word(0x82332478, kFnSprPlace)},
      {0x823324D4, kLwzVt70}, {0x8233251C, kLwzVt70}, {0x823325E4, kLwzVt70}, {0x82332554, 0x7E7C9B78}}, nullptr},
    {"minoHD", CI::TURN_FACE, 1, 0, 0, 0, 2, {}, kFnFaceTo, {{0x823380A4, 0}}, nullptr},
    {"sf_bor", CI::TURN_FACE, 1, 0, 0, 0, 2, {}, kFnFaceTo, {{0x82352FD8, 0}}, nullptr},
    // (succ: its face calls; its own flips' +0xF40C store in 0x82355E58: r30 = 0x821030C8, lfs f0,-0xEC(r30) (1.0)
    // with flip 2, lfs f0,0(r30) (-1.0) with flip 0, ori r11,r11,0xF40C, stfsx f0,r31,r11, at both sites)
    {"succ", CI::TURN_FACE, 1, 0, 0, 0, 2, {{0xF40C, F32}}, kFnFaceTo,
     {{0x82356E6C, 0}, {0x82356FE4, 0}, {0x8235612C, 0x3BCB30C8}, {0x82356354, 0xC01EFF14}, {0x82356394, 0xC01E0000},
      {0x8235639C, 0x616BF40C}, {0x823563A0, 0x7C1F5D2E}, {0x82356600, 0x3BCB30C8}, {0x82356648, 0xC01EFF14},
      {0x82356688, 0xC01E0000}, {0x82356690, 0x616BF40C}, {0x82356694, 0x7C1F5D2E}}, nullptr},
    // (cyupa: its face call, then lwz r11,0x74(r11) on +260's first and lwz r11,0x70(r30) on +244's first)
    {"cyupa", CI::TURN_FACE, 1, 0, 0, TF_COPY_B0, 2, {}, kFnFaceTo,
     {{0x822FE2B8, 0}, {0x822FE2DC, 0x816B0074}, {0x822FE2E8, 0x817E0070}}, nullptr},
    // (mimi00: its own face function's flip and std r30,0x78(r31))
    {"mimi00", CI::TURN_FACE, 1, 0, 0, 0, 2, {}, 0, {{0x82336B74, kLwzVt70}, {0x82336B80, 0xFBDF0078}}, nullptr},
    // fn: the call site of its own turn function in its code; the side field the function writes (written with the
    // flips alone when the function can't be called)
    {"frank", CI::TURN_FN, 3, 1, 0, 0, 2, {{0xF3F0, F32}}, kFnFrankTurn, {{0x82318080, 0}}, nullptr},
    {"frdm", CI::TURN_FN, 1, 1, CI::EXTRA_DM_PART, TF_DM, 2, {{0xF3C0, F32}}, kFnDmTurn, {{0x8231C688, 0}}, nullptr},
    {"thdm", CI::TURN_FN, 1, 1, CI::EXTRA_DM_PART, TF_DM, 2, {{0xF3C0, F32}}, kFnDmTurn, {{0x8235F2B0, 0}}, nullptr},
    {"sedm", CI::TURN_FN, 1, 1, CI::EXTRA_DM_PART, TF_DM, 2, {{0xF3C0, F32}}, kFnDmTurn, {{0x8234D8A8, 0}}, nullptr},
    // flips: the vt+0x70 loads of its inline turn and the stores made with it. halfh's think 0x82323EB0..0x82323F68:
    // +260's and +244's first; its walking direction +0xF58C (r30 = obj+0xF58C at 0x82323D98 / 0x82323DA4, r29 =
    // 0x821030C8 at 0x82323DC4 / 0x82323DCC): 1.0 (lfs f0,-0xEC(r29)) with flip 0, -1.0 (lfs f0,0(r29)) with flip 2,
    // stfs f0,0(r30) at 0x82323F5C; its walk vx = +0xF58C * 240 (0x82324104..0x82324134): flip 0 is going right. Its
    // +120 the other way (kMoreHalfh): the activation's +120 load and compare, the think's -(+120) (lfs f0,0x78(r31),
    // vxor128, stfs f0,0(r10) with r10 = +0xF58C)
    {"halfh", CI::TURN_FLIPS, 1, 1, 0, 0, 0, {{0xF58C, F32}}, 0,
     {{0x82323EC0, kLwzVt70}, {0x82323EF0, kLwzVt70}, {0x82323F18, kLwzVt70}, {0x82323F48, kLwzVt70},
      {0x82323D98, 0x3FDF0001}, {0x82323DA4, 0x3BDEF58C}, {0x82323DC4, 0x3D408210}, {0x82323DCC, 0x3BAA30C8},
      {0x82323EFC, 0xC01DFF14}, {0x82323F54, 0xC01D0000}, {0x82323F5C, 0xD01E0000}, {0x8232E920, 0xC0030078},
      {0x8232E958, 0x40980008}, {0x8232E9AC, 0x38800002}, {0x82324400, 0x394AF58C}, {0x82324424, 0xC01F0078},
      {0x8232443C, 0x17FEFB35}, {0x82324448, 0xD00A0000}}, &kMoreHalfh},
    // (evil 822DD9F0: both flips, ori r28,r10,0xF3C8 for its speed, negated with each turn)
    {"evil", CI::TURN_FLIPS, 1, 0, 0, 0, 2, {{0xF3C8, NEG}}, 0,
     {{0x822DDAFC, kLwzVt70}, {0x822DDB5C, kLwzVt70}, {0x822DDAD4, 0x615CF3C8}, {0x822DD1D8, 0x616BF3A4},
      {0x822DD1E0, 0x2B0B0001}, {0x822DD1E8, 0x419A0044}, {0x822DD234, bl_word(0x822DD234, 0x822DD730)},
      {0x822DD750, bl_word(0x822DD750, 0x822DEA40)}, {0x822DD770, 0xC01F0080}, {0x822DD77C, 0x396B8A50},
      {0x822DD794, 0x3D1F0001}, {0x822DD7A8, 0x3908F3C8}, {0x822DD7E8, 0xD19F0080}, {0x822DD7EC, 0xD1A80000},
      {0x822DEAA8, 0x616BF3C8}, {0x822DEAB4, 0x7DBE5C2E}, {0x822DEADC, 0xFF0D0000}, {0x822DEAE0, 0x41980008},
      {0x821F8A50, 0xBF800000}},
     &kMoreEvil},
    {"majo", CI::TURN_FLIPS, 1, 0, 0, 0, 2, {}, 0, {{0x822E87EC, kLwzVt70}}, nullptr},
    {"fu_sg", CI::TURN_FLIPS, 1, 0, 0, 0, 2, {}, 0, {{0x822E3318, kLwzVt70}}, nullptr},
    {"snip0", CI::TURN_FLIPS, 1, 0, 0, 0, 2, {}, 0, {{0x822E4B84, kLwzVt70}, {0x822E511C, kLwzVt70}}, nullptr},
    // (YA_SK7 822EBDD8: the flip, ori r30,r10,0xF458 and stbx r11,r31,r30)
    {"YA_SK7", CI::TURN_FLIPS, 1, 0, CI::EXTRA_CLR_PENDING, 0, 2, {}, 0,
     {{0x822EBEC0, kLwzVt70}, {0x822EBE7C, 0x615EF458}, {0x822EBED4, 0x7D7FF1AE}}, nullptr},
    // (imp: its inline flip, and sub_822428D8(obj, flip, 0, 0) at 0x8232D064 / 0x8232D224: +260's first too)
    {"imp", CI::TURN_FLIPS, 1, 0, 0, 0, 2, {}, 0, {{0x8232B8A0, kLwzVt70}}, nullptr},
    // (dula00: its turn is states 9 / 10 (kMoreDula): the toggle 0x82306DC8, state 10 set after animation 6 starts
    // (li r11,10 0x82306D1C); its state switch: r24 = +0xF3B8 (0x82305A64), 20 the last state (0x82305AA0), the table
    // 0x821DF330 (0x82305AA8 / 0x82305AB0) of offsets from 0x82305AD0 (0x82305AB8 / 0x82305ABC), its entries 8..11.
    // An AI turn never plays animation 6: outside 9 / 10 it would cut that state's animation, and in 9 / 10 the AI
    // waits for its own turn; a side held then (mode 1) is turned once it is out of them, not dropped by its own
    // state change from 10 to 7)
    {"dula00", CI::TURN_FLIPS, 1, 0, 0, 0, 2, {}, 0,
     {{0x82306DC8, kLwzVt70}, {0x82306D1C, 0x3960000A}, {0x82305A64, 0x3B18F3B8}, {0x82305AA0, 0x2B0B0014},
      {0x82305AA8, 0x3D80821E}, {0x82305AB0, 0x398CF330}, {0x82305AB8, 0x3D808230}, {0x82305ABC, 0x398C5AD0},
      {0x821DF340, 0x0E0C1220}, {0x821DF344, 0x12541328}}, &kMoreDula},
    // (sakyu: its think's turn 0x82348158 (li r10,2; ori r11,r11,0xF3CC; stwx r10,r31,r11 / stwx r29 with r29 = 0
    // from 0x82348068) and its activation's 0x823478E4 (stwx r28 with r28 = 0 from 0x82347794 / li r10,2 and stwx
    // r10): +0xF3CC = the flip drawn; its state handlers 82348600 / 823489B0 flip without it, and 82348600 compares
    // the flip with +0xF3CC to notice a turn it did not make (0x82348710..0x8234874C))
    {"sakyu", CI::TURN_FLIPS, 1, 0, 0, 0, 2, {{0xF3CC, FLIP}}, 0,
     {{0x82348158, kLwzVt70}, {0x82348170, 0x39400002}, {0x82348174, 0x616BF3CC}, {0x82348178, 0x7D5F592E},
      {0x82348068, 0x3BA00000}, {0x8234818C, 0x616BF3CC}, {0x82348190, 0x7FBF592E}, {0x823478E4, kLwzVt70},
      {0x82347794, 0x3B800000}, {0x823478FC, 0x616BF3CC}, {0x82347900, 0x7F9F592E}, {0x82347914, 0x39400002},
      {0x82347918, 0x616BF3CC}, {0x8234791C, 0x7D5F592E}}, nullptr},
    {"disk00", CI::TURN_FLIPS, 1, 0, 0, 0, 2, {}, 0, {{0x822DC12C, kLwzVt70}}, nullptr},
    // (fm68: its think flips +260's first by vx in states 0 / 1 every frame (0x822DF770 state, 0x822DF78C vx,
    // 0x822DF7FC vt+0x70); its walk state 1 (sub_822E0190, called at 0x822E1190 from its switch on +0xF3A4,
    // 0x822E1140) keeps walking at vx and turns at a wall with vx times (-1, ..) (0x822E0504, 0x821F8A50 at 0x822E051C,
    // vmulfp128 0x822E0530, 0x822E053C) and its re-aim timer +0xF3CC = 0.0 (r27 0x822E01EC, f30 from 0x821030C4 via
    // 0x822E01F0 / 0x822E0208, 0x822E0540): an AI turn in state 1 does the same, so its own flip keeps the side
    // (game item fm68's flicker); its other turn site 0x822E0740. Its think faces by vx in state 0 too (cmpwi 1 /
    // cmpwi 0, 0x822DF778 / 0x822DF780), and its state 0 (sub_822E0018, called at 0x822E1180) turns at a wall or when
    // its timer +0xF3BC (r30 0x822E0088 / 0x822E0094) runs out: vx times (-1, ..) (0x822E0134 0x821F8A50, vmulfp128
    // 0x822E0154, 0x822E0164) and +0xF3BC = 4.0 (0x821C070C via 0x822E0148 / 0x822E0160, 0x822E0168): an AI turn in
    // state 0 does the same, so it never walks one way drawn the other)
    {"fm68", CI::TURN_FLIPS, 1, 0, 0, 0, 2,
     {{128, SIGN, kState0 | kState1}, {0xF3CC, ZERO, kState1}, {0xF3BC, SET, kState0, 4.0f}}, 0,
     {{0x822E0740, kLwzVt70}, {0x822DF770, 0x616BF3A4}, {0x822DF78C, 0xC01F0080}, {0x822DF7FC, kLwzVt70},
      {0x822E1140, 0x616BF3A4}, {0x822E1190, bl_word(0x822E1190, 0x822E0190)}, {0x822E01EC, 0x3B7BF3CC},
      {0x822E01F0, 0x3BCB30C8}, {0x822E0208, 0xC3DEFFFC}, {0x822E0504, 0xC01F0080}, {0x822E051C, 0x396B8A50},
      {0x822E0530, 0x17FFF0B5}, {0x822E053C, 0xD01F0080}, {0x822E0540, 0xD3DB0000}, {0x821F8A50, 0xBF800000},
      {0x822DF778, 0x2F0B0001}, {0x822DF780, 0x2F0B0000}, {0x822E1180, bl_word(0x822E1180, 0x822E0018)},
      {0x822E0088, 0x3FDF0001}, {0x822E0094, 0x3BDEF3BC}, {0x822E0134, 0x396B8A50}, {0x822E0154, 0x17FFF0B5},
      {0x822E0164, 0xD1BF0080}, {0x822E0148, 0x3D00821C}, {0x822E0160, 0xC008070C}, {0x822E0168, 0xD01E0000},
      {0x821C070C, 0x40800000}},
     &kMoreF3A4},
    // flips, from the activation (their only turn code): nirus 8233E1E8 flips every sprite of +260, then of +244, to
    // 2 when +120 >= 0.0 (lfs f0,0x78(r3); 0.0 at 0x821030C4)
    {"nirus", CI::TURN_FLIPS, kA, kA, 0, 0, 2, {}, 0,
     {{0x8233E290, kLwzVt70}, {0x8233E304, kLwzVt70}, {0x8233E368, kLwzVt70}, {0x8233E3DC, kLwzVt70},
      {0x8233E1FC, 0xC0030078}, {0x8233E228, 0xC00930C4}}, nullptr},
    // (syoku 8235A178: +120 > 0.0: +260's first and +244's first nine (cmplwi r30,9) 0 and +0xF3B8 = 1.0 (lfs f0,
    // -0xEC(r29), r29 = 0x821030C8), else 2 and -1.0: flip 0 is facing right; its +120 > 0 is right, as the others')
    {"syoku", CI::TURN_FLIPS, 1, 0x1FF, 0, 0, 0, {{0xF3B8, F32}}, 0,
     {{0x8235A438, kLwzVt70}, {0x8235A464, kLwzVt70}, {0x8235A4A8, kLwzVt70}, {0x8235A478, 0x2B1E0009},
      {0x8235A4BC, 0x2B1E0009}, {0x8235A3D4, 0x3BAB30C8}, {0x8235A3F4, 0xC01F0078}, {0x8235A480, 0xC01DFF14},
      {0x8235A4C4, 0xC01D0000}, {0x8235A4D4, 0x616BF3B8}, {0x8235A4D8, 0x7C1F5D2E}}, nullptr},
    // (wdrag 823684B0: flip = +120 < 0.0 ? 0 : 2, kept in +0xF3AC (stw r4,0(r30), r30 = obj+0xF3AC), +260's first and
    // +244's first flipped to it)
    {"wdrag", CI::TURN_FLIPS, 1, 1, 0, 0, 2, {{0xF3AC, FLIP}}, 0,
     {{0x82368634, kLwzVt70}, {0x82368668, kLwzVt70}, {0x823685C4, 0xC01F0078}, {0x82368604, 0x3BDEF3AC},
      {0x82368610, 0x909E0000}, {0x8236865C, 0x809E0000}}, nullptr},
    // (oferia 823403B0: both whole lists as nirus; its think's preamble keeps +0xF57C = 1.0 / -1.0 from the first
    // sprite's flip (0x82340F18..0x82340F3C), toggles that sprite (0x823417C8) and copies the flip onto +244's first
    // (0x82341474) in its states)
    {"oferia", CI::TURN_FLIPS, kA, kA, 0, 0, 2, {{0xF57C, F32}}, 0,
     {{0x82340458, kLwzVt70}, {0x823404CC, kLwzVt70}, {0x82340530, kLwzVt70}, {0x823405A4, kLwzVt70},
      {0x823403C4, 0xC0030078}, {0x82340F20, 0x3B8B3BC8}, {0x82340F24, 0x3B5AF57C}, {0x82340F2C, 0xC3DCF414},
      {0x82340F30, 0xC3FCF500}, {0x82340F34, 0xD3DA0000}, {0x82340F3C, 0xD3FA0000}, {0x823417C8, kLwzVt70},
      {0x82341474, kLwzVt70}}, nullptr},
    // (pros 82346618, copied store by store (hodai_exe.h ExeHost::pros_turn): its loops' vt+0x70 loads and bounds
    // (+244 0..3, +260 0..4 without 3), the early-out (cmpw r3,r28; ori r27,r11,0x2808), the object's handle +0x1281C
    // and stb r28,0x6C(r3), +0x127E8 (stdx r25), li r6,4 and bl sub_82281500, the clear stbx r11,r31,r27, the
    // activation's store of the handle; the rest in bcx_check_turns (pros_ok). Its state 6's walk after a turn that
    // turned (bl sub_82346618 0x82344028, +0x127E8 / +0x127F0 0x8234403C / 0x8234404C, vmulfp128 0x823440A4, std
    // 0x823440C4), its state +0x127DC (0x8234392C) and its switch's table 0x821DEED8 (0x82343AE0, offsets from
    // 0x82343B00 0x82343AEC; entries 6 / 7 0x821DEEE4). Its side field is that facing vector +0x127E8 (F32 on its x,
    // as its turn stores it): its own turn toward its target in state 6 changes it, which ends a hold)
    {"pros", CI::TURN_FLIPS, 0x17, 0xF, CI::EXTRA_PROS, 0, 2, {{0x127E8, F32}}, 0,
     {{0x8234679C, kLwzVt70}, {0x823467F0, kLwzVt70}, {0x823467AC, 0x2F1E0004}, {0x823467B8, 0x2F1E0003},
      {0x82346800, 0x2F1E0005}, {0x82346744, 0x7F03E000}, {0x82346748, 0x617B2808}, {0x8234680C, 0x616B281C},
      {0x82346824, bl_word(0x82346824, kFnHandleObj)}, {0x82346830, 0x9B83006C}, {0x82346844, 0x616B27E8},
      {0x8234684C, 0x7F3F592A}, {0x8234683C, 0x38C00004}, {0x82346850, bl_word(0x82346850, kFnSprOff)},
      {0x8234685C, 0x7D7FD9AE}, {0x82343320, 0x916A0000}, {0x82344028, bl_word(0x82344028, 0x82346618)},
      {0x8234403C, 0x396B27E8}, {0x8234404C, 0x610827F0}, {0x823440A4, 0x17FEF8B5}, {0x823440C4, 0xF97F0080},
      {0x8234392C, 0x616B27DC}, {0x82343AE0, 0x398CEED8}, {0x82343AEC, 0x398C3B00}, {0x821DEEE4, 0x04E8066C}},
     &kMorePros},
    // (boosk, kMoreBoosk, never turned: the sites of what its AI side is read from at the AI's start. Its vt+8
    // (0x822F70C0) copies +120 / +124 to +0xF3B4 / +0xF3B8 (0x822F7140..0x822F7154); its activation: r26 = +0xF3AC
    // (0x822F7300), +0xF3B4 splat (0x822F74F4 / 0x822F7500), vcmpgtfp128. +0xF3B4 > 0 (0x822F7518) / 0 > +0xF3B4
    // (0x822F754C), the byte (0x822F7528 / 0x822F755C), more than 2 sprites (0x822F7578), li r4,2, the third sprite
    // (lwz r3,8(r11)) and its vt+0x70. Its think crawls along surfaces: its corners set +0xF3B4 to axis vectors and
    // +0xF3D7, and sub_822FB180 rotates +0xF3BC toward +0xF3B4, adding the angle to +0xF3D8 that its sprites take
    // through vt+0x64. Its placement sub_822FA258 (+0xF3BC = +0xF3B4, state 1 on a floor, 2 on a ceiling, 3 / 4 on
    // walls) would accept a crawl mirrored along a floor or ceiling, but only with its third sprite flipped, a flip
    // its own code never makes after the activation: so the AI turns nothing of it, as the DLC side's NO_FLIP bases)
    {"boosk", CI::TURN_FLIPS, 0, 0, 0, 0, 2, {}, 0,
     {{0x822F7140, 0x813F0078}, {0x822F714C, 0x394AF3B4}, {0x822F7150, 0x912A0000}, {0x822F7154, 0x910A0004},
      {0x822F7300, 0x3B5AF3AC}, {0x822F74F4, 0x614AF3B4}, {0x822F7500, 0x7C1F542E}, {0x822F7518, 0x1BDEF965},
      {0x822F754C, 0x1BFFF165}, {0x822F7528, 0x897A0000}, {0x822F755C, 0x897A0000}, {0x822F7578, 0x2B0B0002},
      {0x822F7584, 0x38800002}, {0x822F7588, 0x806B0008}, {0x822F7590, kLwzVt70}}, &kMoreBoosk},
    // (buer, kMoreBuer: its vt+8's vector +0xF3A8 (0x822C96F8); its activation's side (0x822C9A04 / 0x822C9A08); its
    // think's turn on a wall hit: r15 = +0xF3AC, r23 = +0xF3BC, r24 = +0xF3A4, r26 = +0xF3EC (0x822C9CAC..0x822C9CBC),
    // f30 -1.0 / f29 0.0 off r18 = 0x821037D8 (0x822C9C7C / 0x822C9C98 / 0x822C9CA0); +0xF3BC times f30 (0x822C9D6C /
    // 0x822C9D70 / 0x822C9E08); vx's sign flipped (vspltisw128 / vslw128 / vxor128, std 0x822C9E0C); in states 2 / 3
    // (0x822C9DA4 / 0x822C9E14) the second sprite (lwz r3,4(r11)) flipped to 2 (li r4,2) when +0xF3BC > 0.0, then
    // its table's five entries (0x822C9E44..0x822C9E58), both skipped outside them (beq 0x822C9E10, bne 0x822C9E18).
    // It is copied (the block is inline in its think, sub_822C9C58): its sparks and sound after it (0x822C9E60..
    // 0x822C9F28) are the wall's and are not made)
    {"buer", CI::TURN_FLIPS, 0, 0, CI::EXTRA_BUER, 0, 2, {{0xF3BC, SIGN}, {128, NEG}}, 0,
     {{0x822C96F8, 0x3BDEF3A8}, {0x822C9A04, 0x616BF3BC}, {0x822C9A08, 0x7C1F5D2E}, {0x822C9CAC, 0x610FF3AC},
      {0x822C9CB4, 0x60F7F3BC}, {0x822C9CB8, 0x60D8F3A4}, {0x822C9CBC, 0x609AF3EC}, {0x822C9C7C, 0x3A4B37D8},
      {0x822C9C98, 0xC3D2F8F0}, {0x822C9CA0, 0xC3B2F8EC}, {0x822C9D6C, 0x7C1FBC2E}, {0x822C9D70, 0xED8007B2},
      {0x822C9E08, 0x7D9FBD2E}, {0x822C9D64, 0x1BFF0774}, {0x822C9D80, 0x1BFFF8F5}, {0x822C9DB4, 0x17FEFB35},
      {0x822C9E0C, 0xF95F0080}, {0x822C9DA4, 0x2B0B0002}, {0x822C9E14, 0x2B0B0003}, {0x822C9E24, 0x38800002},
      {0x822C9E28, 0x806B0004}, {0x822C9E30, kLwzVt70}, {0x822C9E44, 0x39400005}, {0x822C9E50, 0xC00B000C},
      {0x822C9E54, 0xD00B0014}, {0x822C9E58, 0xD7AB0018}, {0x822C9E10, 0x419A000C}, {0x822C9E18, 0x409A0048}},
     &kMoreBuer},
    // (ent, kMoreEnt, never turned: the sites of what its AI side is read from at the AI's start, +0x13414. Its
    // activation 0x8230A950: +0x13414 = 1.0 (0x8230A95C / 0x8230A96C), -1.0 when +120 < 0.0
    // (0x8230A970 / 0x8230A9B0); facing right its model object +0x13454 (0x8230A9C8) +0x28 = 1 (0x8230A9D4) and +0x10
    // |= 1 (0x8230A9DC / 0x8230A9E0); its vt+8 builds that object: 0xE0 bytes (li r4,0xE0 0x8230A700), sub_823CECC0
    // (0x8230A718), stored at +0x13454 (0x8230A72C / 0x8230A734); sub_823CECC0's +0xC = 0x821F487C (0x823CECD0 /
    // 0x823CECE8 / 0x823CED04))
    {"ent", CI::TURN_FLIPS, 0, 0, 0, 0, 2, {}, 0,
     {{0x8230A95C, 0x394A3414}, {0x8230A96C, 0xD00A0000}, {0x8230A970, 0xC0030078}, {0x8230A9B0, 0xD1AA0000},
      {0x8230A9C8, 0x616B3454}, {0x8230A9D4, 0x912B0028}, {0x8230A9DC, 0x614A0001}, {0x8230A9E0, 0x914B0010},
      {0x8230A700, 0x388000E0}, {0x8230A718, bl_word(0x8230A718, 0x823CECC0)}, {0x8230A72C, 0x3BBD3454},
      {0x8230A734, 0x907D0000}, {0x823CECD0, 0x3D20821F}, {0x823CECE8, 0x3929487C}, {0x823CED04, 0x9123000C}},
     &kMoreEnt},
    // base (not listed): final, fu_he, spec00, amala, sf_une, troop (no turn of their body by their own code but the
    // face helper's: amala turns +260's first through sub_822428D8(obj, flip, 0, 0) at 0x822EFC88 / 0x822EFCAC /
    // 0x822F0310 / 0x822F033C, 2 while its aim byte +0xF7FC is 0, which it sets from its target's side before each use
    // (0x822EE3F4 / 0x822EFB9C): the face helper flips the same sprite the same way; spec00 copies a flip onto another
    // object in one state)
};
static const TurnClass* bcx_turn(int c) {
  for (auto& t : kTurn)
    if (!strcmp(t.name, bcx_base_name(c))) return &t;
  return nullptr;
}
// The classes whose own wall / ledge turns write a side field (hodai_exe.h ClassInfo::own_turns: only these, and only
// with collision of their own, have ExeHost::note_own look for their turns, so the block of target-relative facing,
// ExeHost::own_block, applies to them alone): fm68 (its states 0 / 1 negate vx at a wall or ledge, 0x822E0154 /
// 0x822E0530), the axe knight (its state 1 negates +0xF3C0, 0x822F3760), evil (its state-1 bounce negates +0xF3C8,
// 0x822DD7EC) and buer (its wall hit negates +0xF3BC, 0x822C9D70). Not halfh, whose turn (0x82323EB0..0x82323F68) is
// its timer +0xF598 running out (0x82323DB8..0x82323E44), nor the classes whose side fields follow their target. The
// Enemy Maker's note says the same list: hodlib/enemyai.BASE_GAME_OWN_TURN, a mirror that the base-clone tests compare
// with this array
static const char* const kOwnTurn[] = {"fm68", "axe_am", "evil", "buer"};
// Of those, the ones whose own check has no ledge probe (hodai_exe.h ClassInfo::own_wall_only): evil's sub_822DEA40
// asks only the wall queries at its hitbox's edge, so it never turns its walk in the air by itself, and its state-1
// walk is airborne all along (a hop, then a float about 7 px over the floor with gravity off: sub_822DD280 case 1,
// 0x822DD538..0x822DD668, and 0x822DD9D4): its walk, its own turns and the block are read in the air as on the ground.
// fm68's and the axe knight's checks have a ledge probe that finds no floor in the air (they turn every airborne frame)
static const char* const kOwnWallOnly[] = {"evil"};
// Of those, the states in which their own airborne checks are noise, no turns of theirs (hodai_exe.h
// ClassInfo::air_noise: ExeHost::air_side turns the walk back on landing only there, and only when the state did not
// change in the air): the axe knight's state 1 (its check sub_822F4EA8 at 0x822F36BC every frame, no airborne test; its
// face by vx at 0x822F37C4); fm68's states 0 and 1 (its check sub_822E18E0 at 0x822E010C / 0x822E04F8). The axe
// knight's state 2 (its cycle-end face 0x822F385C and re-aim of +0xF3C0 0x822F3A80) and state 3 sub-state 0 (its face
// 0x822F438C) turn it for real, also in the air
struct AirNoise { const char* name; uint32_t states; };
static const AirNoise kAirNoise[] = {{"axe_am", kState1}, {"fm68", kState0 | kState1}};
// Of those states, the timers whose own turn may come due on an airborne think (hodai_exe.h AirTimer, Services::air_tmr:
// ExeHost::air_timer_turn counts that frame's walk change as a real turn of its own, not undone on landing), with the
// words each depends on (checked at the first stage; any word off: no timer for that class, as before). The axe
// knight's state 1: dt (f29 = f1, 0x822F3310) added to +0xF3FC (0x822F365C, 0x822F3674..0x822F3684), past 5.0
// (0x821D8700 through r28 = 0x821DDF30, 0x822F36C4..0x822F36D8) with its speed field not above its limit (0x822F36E4 /
// 0x822F36E8) it turns once and takes 5.0 off (0x822F3728, stored 0x822F3784). fm68's state 0: dt (f30 = f1,
// 0x822E0038) taken off +0xF3BC (0x822E0094, 0x822E00B0 / 0x822E00B4), below 0.0 (f31 = 0x821030C4, 0x822E00AC;
// 0x822E0118..0x822E0120) it turns once and sets 4.0 (0x822E0160 / 0x822E0168). fm68's state 1 re-aim (1.0 s,
// +0xF3CC) is not here: its airborne check turns it again in the same think (hodai_exe.h air_timer_turn)
struct AirTimerClass { const char* name; hodexe::AirTimer t; TurnSite site[12]; };
static const AirTimerClass kAirTimer[] = {
    {"axe_am", {1, 0xF3FC, 5.0f, 1},
     {{0x822F3310, 0xFFA00890u}, {0x822F365C, 0x3BDEF3FCu}, {0x822F3674, 0xC1BE0000u}, {0x822F367C, 0xEDADE82Au},
      {0x822F3684, 0xD1BE0000u}, {0x822F36C4, 0x3D60821Eu}, {0x822F36CC, 0x3B8BDF30u}, {0x822F36D0, 0xC01CA7D0u},
      {0x822F36D4, 0xFF0D0000u}, {0x822F36D8, 0x40990058u}, {0x822F3728, 0xEC0D0028u}, {0x821D8700, 0x40A00000u}}},
    {"fm68", {0, 0xF3BC, 0.0f, -1},
     {{0x822E0038, 0xFFC00890u}, {0x822E0094, 0x3BDEF3BCu}, {0x822E00AC, 0xC3EAF698u}, {0x822E00B0, 0xEDADF028u},
      {0x822E00B4, 0xD1BE0000u}, {0x822E0118, 0xC01E0000u}, {0x822E011C, 0xFF00F800u}, {0x822E0120, 0x4098004Cu},
      {0x822E0160, 0xC008070Cu}, {0x822E0168, 0xD01E0000u}, {0x821030C4, 0x00000000u}, {0x821C070C, 0x40800000u}}},
};
// A class's own wall / ledge check (hodai_exe.h Services::own_check: ExeHost::note_own asks it on the side the class
// turned away from, to see whether it turned at a wall or a ledge, the user's rule: the game's own function, not a copy
// of its reach). Each is a read-only query when the object's +0x119 is 0 and the first sprite's vt+0x3C is
// sub_8223F8E0 (and, for fm68 and evil, its vt+0xE4 sub_8225D078), which ExeHost::own_check_at checks per call:
// round 47's audit of the whole call tree (every store goes to its own or its callers' stack frames; the stage pointer
// and two constants are read; no allocator, lock or system call), round 48's for evil's: ENEMY_AI.md 4.5. evil's own
// check also stands in for the fixed wall probe (it has no wall points). fm68's (and evil's) sub_823D4098 may clamp
// its first sprite's animation time (inner +0x14 / +0x68) as the class's own call would: own_check_at puts it back. The words:
// its calls and the loads its side and answer come from, of it and of each function under it that the audit relied
// on; any word not as known (or not readable): no own check for that class (the engine's probes, the last resort)
// the sprite world position (sub_822400E0) the checks call, with its index check and the loading-byte early-out
static const TurnSite kOwnPos[] = {
    {0x82240108, bl_word(0x82240108, 0x82240C18)}, {0x8224011C, 0x817E0108}, {0x8224012C, 0x81640000},
    {0x82240130, 0x816B003C}, {0x82240148, bl_word(0x82240148, 0x824D3CB8)}, {0x82240C24, 0x89630116},
    {0x82240C3C, bl_word(0x82240C3C, 0x82242798)}, {0x822427A4, 0x89630119}, {0x822427AC, 0x38600000},
    {0x822427B4, 0x4182011C}, {0x8223F8E8, 0x91630000}, {0x8223F8EC, 0x91430004}, {kSpriteVtable + 0x3C, 0x8223F8E0}};
// fm68's sub_822E18E0 (its states 0 and 1 call it, 0x822E010C / 0x822E04F8, and turn when it answers 1): the first
// sprite's frame (sub_823D4098, whose two stores into the sprite's inner object are the clamp), its world position
// twice, the frame's hitbox through the sprite's vt+0xE4 (sub_8225D078: its calls and its four stores into the out box
// on the caller's stack), vx's sign (lfs f0,0x80(r31) / fcmpu with 0.0), 8.0 (0x821C0328) past the box's right or left
// edge, the wall queries sub_823C2720 / sub_823C2468 there (any push: 1) and the cell under it (sub_823C31D8: 0 is a
// ledge, 1)
static const TurnSite kOwnFm68[] = {
    {0x822E010C, bl_word(0x822E010C, 0x822E18E0)}, {0x822E04F8, bl_word(0x822E04F8, 0x822E18E0)},
    {0x822E18F4, 0x81630108}, {0x822E1900, 0xA08B0008}, {0x822E1904, 0x806B0004},
    {0x822E1908, bl_word(0x822E1908, 0x823D4098)}, {0x822E1924, bl_word(0x822E1924, 0x822400E0)},
    {0x822E1940, bl_word(0x822E1940, 0x822400E0)}, {0x822E1964, 0x816B00E4}, {0x822E1974, 0xC01F0080},
    {0x822E19A4, 0xFF0D6000}, {0x822E19B4, 0x3D60821C}, {0x822E19B8, 0x396B0328}, {0x822E19BC, 0xC0AB0000},
    {0x822E19C4, 0xE941007A}, {0x822E19D8, 0xEDAD282A}, {0x822E19E0, 0xE9410072}, {0x822E19F4, 0xEDAD2828},
    {0x822E1A0C, 0xECCDF82A}, {0x822E1A70, bl_word(0x822E1A70, 0x823C2720)},
    {0x822E1A90, bl_word(0x822E1A90, 0x823C2468)}, {0x822E1ADC, bl_word(0x822E1ADC, 0x823C31D8)},
    {0x822E1A94, 0x2F030000}, {0x822E1A98, 0x409A0050}, {0x822E1AE0, 0x546B063F}, {0x822E1AE4, 0x40820008},
    {0x822E1AE8, 0x3BC00001}, {0x821C0328, 0x41000000}, {0x821030C4, 0},
    {0x823D4230, 0x91630014}, {0x823D424C, 0xD0030068},
    {0x8225D0A4, bl_word(0x8225D0A4, 0x8225B9F0)}, {0x8225D0D4, 0x816B003C},
    {0x8225D118, bl_word(0x8225D118, 0x823D3700)}, {0x8225D138, bl_word(0x8225D138, 0x823D34E0)},
    {0x8225D140, 0x917F0000}, {0x8225D148, 0x917F0004}, {0x8225D150, 0x917F0008}, {0x8225D15C, 0x917F000C},
    {kSpriteVtable + 0xE4, 0x8225D078}};
// the axe knight's sub_822F4EA8 (its state 1 calls it at 0x822F36C0 and turns when it answers 0): +0xF3C0's sign
// (< 0.0: -1.0), its first sprite's world position, the ledge probe sub_8224E7C0 at (x + side * 2.0, y + 25.0) 5 px
// down (mask 3 while +0xF3E9 is set, else 0x103), the wall sweep sub_8224EAF8 from (x, y) along (side, 0) for 15.0 px
// (r6 0: the start-in-solid floor query sub_823C2D80, then the cast sub_823C37D0 with mask 3), its answer 1 when no
// wall and a floor; under them the stage pointer loads and the casts' calls
static const TurnSite kOwnAxe[] = {
    {0x822F36C0, bl_word(0x822F36C0, 0x822F4EA8)},
    {0x822F4EBC, 0x3D600000}, {0x822F4EC4, 0x6169F3C0}, {0x822F4ED8, 0x7C034C2E}, {0x822F4ECC, 0x3D608210},
    {0x822F4ED4, 0x396B30C8}, {0x822F4EF8, 0xC00BFFFC}, {0x822F4F00, 0xC3EBFF14}, {0x822F4F04, 0xFF0D0000},
    {0x822F4F08, 0x41980008}, {0x822F4F18, 0xC3EB0000}, {0x822F4F30, 0x3D60821E}, {0x822F4F54, 0xC00B8F38},
    {0x822F4F5C, 0xEC1F0032}, {0x822F4FA4, 0x3D408220}, {0x822F4FCC, 0x394A89C0}, {0x822F4FD4, 0x38800005},
    {0x822F4FE4, 0x38A00001}, {0x822F4FF4, 0x3D400000}, {0x822F5004, 0x614AF3E9}, {0x822F5008, 0x7D5F50AE},
    {0x822F500C, 0x280A0000}, {0x822F5038, 0x40820008}, {0x822F503C, 0x38A00000}, {0x822F50D4, 0x3F40821C},
    {0x822F514C, 0xC03A4528}, {0x822F50DC, 0x38C00000}, {0x822F4F2C, bl_word(0x822F4F2C, 0x822400E0)},
    {0x822F4F8C, bl_word(0x822F4F8C, 0x822400E0)}, {0x822F5040, bl_word(0x822F5040, 0x8224E7C0)},
    {0x822F5058, bl_word(0x822F5058, 0x822400E0)}, {0x822F5074, bl_word(0x822F5074, 0x822400E0)},
    {0x822F5150, bl_word(0x822F5150, 0x8224EAF8)}, {0x822F5154, 0x546B063F}, {0x822F5158, 0x40820010},
    {0x822F515C, 0x57CB063F}, {0x822F5160, 0x38600001}, {0x822F5164, 0x41820008}, {0x822F5168, 0x38600000},
    {0x82102FDC, 0x3F800000}, {0x821030C4, 0}, {0x821030C8, 0xBF800000}, {0x821D8F38, 0x40000000},
    {0x821F89C0, 0x41C80000}, {0x821C4528, 0x41700000},
    {0x8224EB04, 0x3D60821C}, {0x8224EB0C, 0xC00B661C}, {0x8224EB20, 0x3D608292}, {0x8224EB38, 0x396BD918},
    {0x8224EB3C, 0x54DB063F}, {0x8224EB40, 0x83EB0000}, {0x8224EB6C, bl_word(0x8224EB6C, 0x823C2D80)},
    {0x8224EBB0, bl_word(0x8224EBB0, 0x82454930)}, {0x8224ECB8, bl_word(0x8224ECB8, 0x823C37D0)},
    {0x8224E7F4, 0x39000003}, {0x8224E7FC, 0x39000103}, {0x8224E81C, 0x3CE08292}, {0x8224E83C, 0x8127D918},
    {0x8224E868, bl_word(0x8224E868, 0x823C37D0)}, {0x823C2DB4, 0x91650000}, {0x823C30D8, 0x93BA0000}};
// evil's sub_822DEA40 (its state 1 sub_822DD730 calls it at 0x822DD750, in its kTurn sites, and bounces when it
// answers 1): the first sprite's frame (sub_823D4098) and world position, +0xF3C8's sign (lfsx at 0x822DEAB4, fcmpu with
// 0.0 from 0x821030C4: < 0.0 left), the frame's hitbox through the sprite's vt+0xE4 (bctrl 0x822DEB18) into its stack
// box, its left edge (+0x70) facing left else its right (+0x78), 6.0 (0x821BD5BC) inside its top (+0x74) and its
// bottom (+0x7C), the wall query on that side (sub_823C2468 left / sub_823C2720 right, each only with the stage pointer
// 0x8291D918 set) at the top and, when that found nothing, at the bottom: any push 1 (a wall), else 0. Round 48's audit
// of its whole call tree (the reviewer's audit.py): the same write set as fm68's check (its stack frames; the
// sprite position's +0x119 path, refused per call; sub_823D4098's animation time clamp, put back; the wall queries'
// out pointer passed as 0), 0x490 bytes of stack at most
static const TurnSite kOwnEvil[] = {
    {0x822DD750, bl_word(0x822DD750, 0x822DEA40)}, {0x822DD75C, 0x546A063F}, {0x822DD768, 0x41820088},
    {0x822DEA54, 0x81630108}, {0x822DEA5C, 0x816B0000}, {0x822DEA60, 0xA08B0008}, {0x822DEA64, 0x806B0004},
    {0x822DEA68, bl_word(0x822DEA68, 0x823D4098)}, {0x822DEA80, bl_word(0x822DEA80, 0x822400E0)},
    {0x822DEA9C, bl_word(0x822DEA9C, 0x822400E0)}, {0x822DEAA0, 0x3D600000}, {0x822DEAA8, 0x616BF3C8},
    {0x822DEAB0, 0x3D008210}, {0x822DEAB4, 0x7DBE5C2E}, {0x822DEAD4, 0xC00830C4}, {0x822DEADC, 0xFF0D0000},
    {0x822DEAE0, 0x41980008}, {0x822DEAE4, 0x39600000}, {0x822DEB10, 0x816B00E4}, {0x822DEB18, 0x4E800421},
    {0x822DEB1C, 0x81610070}, {0x822DEB20, 0x57FD063F}, {0x822DEB24, 0x40820008}, {0x822DEB28, 0x81610078},
    {0x822DEB54, bl_word(0x822DEB54, 0x822400E0)}, {0x822DEB58, 0xE9610076}, {0x822DEB5C, 0x3D40821C},
    {0x822DEB6C, 0xC3CAD5BC}, {0x822DEB74, 0x3D608292}, {0x822DEB88, 0x816BD918}, {0x822DEB8C, 0xEDADF02A},
    {0x822DEB94, 0x419A0034}, {0x822DEB9C, 0x419A0058}, {0x822DEBC0, bl_word(0x822DEBC0, 0x823C2468)},
    {0x822DEBCC, 0x419A0028}, {0x822DEBF0, bl_word(0x822DEBF0, 0x823C2720)}, {0x822DEBF4, 0x2F030000},
    {0x822DEBF8, 0x409A00B0}, {0x822DEC0C, bl_word(0x822DEC0C, 0x822400E0)}, {0x822DEC10, 0xE961007E},
    {0x822DEC28, 0x817F0000}, {0x822DEC34, 0xEDADF028}, {0x822DEC38, 0xEC0D002A}, {0x822DEC44, 0x419A0058},
    {0x822DEC68, bl_word(0x822DEC68, 0x823C2468)}, {0x822DEC74, 0x419A0028},
    {0x822DEC98, bl_word(0x822DEC98, 0x823C2720)}, {0x822DEC9C, 0x2F030000}, {0x822DECA0, 0x38600000},
    {0x822DECA4, 0x419A0008}, {0x822DECA8, 0x38600001}, {0x821BD5BC, 0x40C00000}, {0x821030C4, 0},
    {0x822DEBB8, 0x38A00000}, {0x822DEBE0, 0x38A00000}, {0x822DEC58, 0x38A00000}, {0x822DEC8C, 0x38A00000}};
// (and r5 0, the out pointer, before each of its four wall queries: 0x822DEBB8, 0x822DEBE0, 0x822DEC58, 0x822DEC8C)
// Disc Armor's sub_822DC6A8 (its walk sub_822DB318 calls it at 0x822DB448 and turns when it answers 1: the flip
// toggled, vx negated, 0x822DB454..0x822DB4D0): the first sprite's frame (sub_823D4098) and world position (twice),
// the frame's hitbox through the sprite's vt+0xE4 (bctrl 0x822DC760, box at r1+0x80, index 0) like evil's; its side
// from its state +0xF3A4 (0x822DC764..0x822DC80C): state 1 the first sprite's flip (vt+0x74, cntlzw: left when 0),
// state 2 the same (addic / subfe: left when not 0), else vx (+0x80 > 0.0 from 0x821030C4: right); its box's left edge
// +0x80 facing left else its right +0x88, the world y minus 40.0 (0x821F8910, vsubfp128 0x822DC748), the wall query
// on that side (sub_823C2468 / sub_823C2720, r5 r6 0, only with the stage pointer 0x8291D918 set): any push 1; else
// the cell query sub_823C31D8 at its x and y + 7.0 (0x821F8B80, vaddfp128 0x822DC924), + 7.0 (0x821D87BC) twice more:
// all three empty 1 (no floor under it), else 0 after the floor query sub_823C2D80 (r5 r6 0, its answer unused).
// Round 49's audit (scratchpad r46rev_maxudit.py 822DC6A8 with its vt+0xE4 / vt+0x74 / vt+0x3C calls resolved): the
// same write set as evil's (its stack frames; the sprite position's +0x119 path, refused per call; sub_823D4098's
// animation time clamp, put back; the queries' out pointer 0, so sub_823C2D80's stores 0x823C2DB4 / 0x823C30D8 are
// skipped), 0x590 bytes of stack at most
static const TurnSite kOwnDisk[] = {
    {0x822DB448, bl_word(0x822DB448, 0x822DC6A8)}, {0x822DB44C, 0x546B063F}, {0x822DB450, 0x41820094},
    {0x822DC6B8, 0x81630108}, {0x822DC6C0, 0x816B0000}, {0x822DC6C4, 0xA08B0008}, {0x822DC6C8, 0x806B0004},
    {0x822DC6CC, bl_word(0x822DC6CC, 0x823D4098)}, {0x822DC6E4, 0x3B800000},
    {0x822DC6E8, bl_word(0x822DC6E8, 0x822400E0)}, {0x822DC704, bl_word(0x822DC704, 0x822400E0)},
    {0x822DC71C, 0x394A8910}, {0x822DC734, 0x38E00001}, {0x822DC73C, 0x38C00000}, {0x822DC748, 0x17FFF075},
    {0x822DC74C, 0x38810080}, {0x822DC758, 0x816B00E4}, {0x822DC760, 0x4E800421}, {0x822DC768, 0x616BF3A4},
    {0x822DC76C, 0x7D7E582E}, {0x822DC770, 0x2F0B0001}, {0x822DC784, 0x816B0074}, {0x822DC790, 0x7C6B0034},
    {0x822DC798, 0x2F0B0002}, {0x822DC7AC, 0x816B0074}, {0x822DC7B8, 0x3163FFFF}, {0x822DC7BC, 0x7D6B1910},
    {0x822DC7C8, 0xC01E0080}, {0x822DC7F0, 0xC00930C4}, {0x822DC7FC, 0x41990008}, {0x822DC808, 0x7D6B0034},
    {0x822DC80C, 0x556BDFFE}, {0x822DC814, 0x81610080}, {0x822DC818, 0x40820008}, {0x822DC81C, 0x81610088},
    {0x822DC834, 0x3D608292}, {0x822DC83C, 0x3BEBD918}, {0x822DC840, 0x816BD918}, {0x822DC864, 0x38C00000},
    {0x822DC868, 0x38A00000}, {0x822DC87C, bl_word(0x822DC87C, 0x823C2468)}, {0x822DC8A0, 0x38C00000},
    {0x822DC8A4, 0x38A00000}, {0x822DC8B0, bl_word(0x822DC8B0, 0x823C2720)}, {0x822DC8B4, 0x2F030000},
    {0x822DC8B8, 0x409A00F8}, {0x822DC8CC, bl_word(0x822DC8CC, 0x822400E0)},
    {0x822DC8E8, bl_word(0x822DC8E8, 0x822400E0)}, {0x822DC8F8, 0x396B8B80}, {0x822DC924, 0x17FFF035},
    {0x822DC930, 0xC1AB87BC}, {0x822DC95C, bl_word(0x822DC95C, 0x823C31D8)}, {0x822DC960, 0x547E063F},
    {0x822DC970, 0x2F1D0003}, {0x822DC994, 0x38C00000}, {0x822DC998, 0x38A00000},
    {0x822DC9A4, bl_word(0x822DC9A4, 0x823C2D80)}, {0x822DC9B0, 0x3B800001}, {0x822DC9B4, 0x7F83E378},
    {0x821F8910, 0x42200000}, {0x821F8B80, 0x40E00000}, {0x821D87BC, 0x40E00000}, {0x821030C4, 0},
    {0x823C2DB4, 0x91650000}, {0x823C30D8, 0x93BA0000}};
// the frame's hitbox fm68's, evil's and Disc Armor's checks read (hodai_exe.h Services::box_frame / box_count): sub_8225D078 asks
// sub_8225B9F0(inner, frame) for the frame's hitbox count and, when it is not above the index asked (0), returns 0
// without writing the box (0x8225D0A8..0x8225D0BC), which both checks read all the same; ExeHost::own_check_at asks the
// frame (sub_823D4098, its two stores the animation time clamp it puts back) and that count first. sub_8225B9F0 is a
// leaf that only reads (inner +0xC, its +0x38 table's u16 size and +0x44 list, the entry's u16 at +0x27). Checked with
// the classes whose checks read a box (fm68, evil, disk00): any word not as known, none of them has an own check
static const TurnSite kOwnBox[] = {
    {0x8225D0A4, bl_word(0x8225D0A4, 0x8225B9F0)}, {0x8225D0A8, 0x546B043E}, {0x8225D0AC, 0x578A043E},
    {0x8225D0B0, 0x7F0B5040}, {0x8225D0B4, 0x4199000C}, {0x8225D0B8, 0x38600000}, {0x8225D140, 0x917F0000},
    {0x8225D148, 0x917F0004}, {0x8225D150, 0x917F0008}, {0x8225D15C, 0x917F000C},
    {0x8225B9F0, 0x8143000C}, {0x8225B9F4, 0x2B0A0000}, {0x8225B9F8, 0x419A0074}, {0x8225B9FC, 0x816A0038},
    {0x8225BA08, 0xA12B0000}, {0x8225BA10, 0x7F095840}, {0x8225BA18, 0x812A0044}, {0x8225BA20, 0x7D6B482E},
    {0x8225BA28, 0x39600000}, {0x8225BA34, 0x816A0038}, {0x8225BA40, 0xA12B0000}, {0x8225BA50, 0x814A0044},
    {0x8225BA58, 0x7D6B502E}, {0x8225BA60, 0x39600000}, {0x8225BA64, 0xA06B0027}, {0x8225BA68, 0x4E800020},
    {0x8225BA6C, 0x38600000}, {0x8225BA70, 0x4E800020}, {0x823D40A0, 0x83C3000C}, {0x823D4230, 0x91630014},
    {0x823D424C, 0xD0030068}, {kSpriteVtable + 0xE4, 0x8225D078},
    {0x8225D0D4, 0x816B003C}, {0x8225D118, bl_word(0x8225D118, 0x823D3700)},
    {0x8225D138, bl_word(0x8225D138, 0x823D34E0)}};
// (with sub_8225D078's own calls: the sprite's vt+0x3C load 0x8225D0D4, sub_823D3700 at 0x8225D118 and sub_823D34E0 at
// 0x8225D138, which read the inner object's +0x74 / +0x76; sub_823D4098 reads its +0xAC..+0xB7: hodai_exe.h kInnerBox)
constexpr uint32_t kFnBoxFrame = 0x823D4098, kFnBoxCount = 0x8225B9F0;
struct OwnCheck { const char* name; uint32_t fn; uint8_t kind; const TurnSite* site; size_t n; };
static const OwnCheck kOwnCheck[] = {
    {"fm68", 0x822E18E0, hodexe::OWN_FM68, kOwnFm68, sizeof kOwnFm68 / sizeof kOwnFm68[0]},
    {"axe_am", 0x822F4EA8, hodexe::OWN_AXE, kOwnAxe, sizeof kOwnAxe / sizeof kOwnAxe[0]},
    {"evil", 0x822DEA40, hodexe::OWN_EVIL, kOwnEvil, sizeof kOwnEvil / sizeof kOwnEvil[0]},
    {"disk00", 0x822DC6A8, hodexe::OWN_DISC, kOwnDisk, sizeof kOwnDisk / sizeof kOwnDisk[0]},
};
// The gravity a class's own think adds to vy while it is airborne (hodai_exe.h Services::air_g: a `jump` beside its
// own AI is solved with it, so it rises as high as asked): the constant (`at`, its bits) and the words of the add. The
// axe knight's preamble (every state, before its switch): sub_82240348(obj, -1, 0) (0x822F335C / 0x822F3364, +294
// while its collision is on), and while airborne vy += dt (f29 = f1, 0x822F3310) * 500.0 (lfs f30,0xB50(r27) with r27
// = 0x821DF630: 0x821E0180, fmuls 0x822F3448), the velocity stored at 0x822F34A4. Other classes' thinks with an add
// after an airborne query, read in round 49 (the user's go-ahead), each vy += g * dt on every airborne frame, in every
// state, its vx kept (mimi00: see below), before the collision as the axe knight's:
//   minoHD, its think's start (before its state switch): sub_82240348(obj, 1, 0) (li r4,1 0x82337A1C, bl 0x82337A24;
//     with collision on it answers +294 and leaves f1 = dt alone), when airborne (beq 0x82337A34) f12 = f1 * 50.0
//     (r20 = 0x821C3000, lfs 0x1524(r20) = 0x821C4524, fmuls 0x82337A40), vaddfp128 (0x82337A9C) onto vy, (vx, vy)
//     stored at 0x82337AEC;
//   succ, its think's end (every path of its state switch reaches 0x82358068; its only epilogue follows):
//     sub_82240348(obj, 1, 0) at 0x82358074, airborne: f28 (= dt, fmr f28,f1 at 0x82356B00, never written again) *
//     240.0 (r24 = 0x82103B00 from 0x82356B70, lfs 0x5C(r24) = 0x82103B5C, fmuls 0x82358088), vaddfp128 0x823580F4,
//     stored at 0x82358134;
//   mimi00, its think's end (every state branches to 0x82336404, its only epilogue follows): sub_82240348(obj, -1, 0)
//     at 0x82336410, airborne: f31 (= dt, 0x82335AD0) * 300.0 (r26 = 0x821DDF30 from 0x82335B78, lfs -0x4AC0(r26) =
//     0x821D9470, fmuls 0x82336428), vaddfp128 0x82336478, stored at 0x8233648C. Its vx there is the first float of
//     the vector at r25 = 0x821F8AD0 (lvx128 0x82336448), which is zero: it zeroes vx on every airborne frame. The
//     jump solver does not use it (the AI's move writes vx after its think), so nothing of it is applied (ENEMY_AI.md
//     4.5)
// With its collision off (the AI's `walls off`) sub_82240348 asks the floor at y + r4 under the POSITION (0x822403B0):
// axe_am and mimi00 1 px above it, minoHD and succ 1 px under it, inside their bodies (their positions sit above their
// feet): each reads "airborne" on solid ground and adds its gravity on every frame of its think (the axe knight with
// vx 0, 0x822F3434..0x822F346C). Beside its own AI, `walls off` sinks it through the floor whatever the AI's gravity
// says (game test, round 53: the Axe Knight fell from y 711 to 9432 and its `attack own` was refused); the Enemy
// Maker warns (enemyai.BASE_GAME_OWN_AIR_GRAVITY, which a test keeps the same as this list)
// More (round 55, review round 52): the axe knight's state 2 adds 500 * dt again on its airborne frames (its branch on
// sub_82240348(obj, -1, 0) at 0x822F3B60..0x822F3B68 to 0x822F3C60: fmuls f13,f29,f30 (dt * the preamble's 500.0)
// 0x822F3C68, stored 0x822F3CCC): add2_off / add2_st, the state the jump starts in counting for the whole jump.
// halfh and matan0 (their shared think end, every state: sub_82240348(obj, 1, 0) at 0x823244A4 / 0x8232F894, airborne:
// the vector of 5.0 at 0x821F8A10 (lis/addi 0x823244C4 / 0x823244D0, 0x8232F8A0 / 0x8232F8AC) added onto vy
// (0x82324510 / 0x8232F8EC), stored 0x82324550 / 0x8232F940): per_frame, 5.0 px/s every airborne frame whatever dt
// (about 300 px/s^2 at 60 frames a second). halfh's feet are 36 px under its position (its hitbox 0, -31..+37), so with
// walls off it reads airborne on solid ground and sinks, as the four above; matan0's position is at its feet (its
// hitbox 0 ends at 0: feet at -1), so the floor 1 px under it is solid ground: it stands, and only its jump is
// solved with the add
struct AirClass {
  const char* name; uint32_t at, bits; TurnSite site[16];
  bool per_frame = false;               // (bits: px/s added each airborne frame, not px/s^2)
  uint32_t add2_off = 0, add2_st = 0;   // (its state field and the state that adds the gravity again)
};
// halfh's skid / turn (state 2) writes the whole velocity (hodexe::Services::vy_keep, docs/research/ai_copies/halfh.md
// "Its skid writes vy"): its state field +0xF3A4, the skid's two velocity writes and their sources, +0xF590's only
// writer; checked at the first stage, fail closed (0: Services::vy_keep off, as before)
static const TurnSite kVyKeepHalfh[] = {
    {0x823237A4, 0x3AF7F3A4}, {0x823237B8, 0x81770000}, {0x823237D0, 0x2B0B0003}, {0x823237D4, 0x41980468},
    {0x82323C40, 0x3B7BF594}, {0x82323C44, 0x817B0000}, {0x82323C64, 0x3929F58C}, {0x82323C7C, 0x394AF598},
    {0x82323CFC, 0xF93F0080}, {0x82323DA4, 0x3BDEF58C}, {0x82323DB8, 0x396BF598}, {0x82323DE8, 0xC19E0004},
    {0x82323DFC, 0xC1BE0000}, {0x82323E40, 0xF95F0080}, {0x82323B08, 0x616BF590}};
static const AirClass kAirG[] = {
    {"axe_am", 0x821E0180, 0x43F9FFFFu,
     {{0x822F3310, 0xFFA00890}, {0x822F335C, 0x3880FFFF}, {0x822F3364, bl_word(0x822F3364, 0x82240348)},
      {0x822F3368, 0x3D60821E}, {0x822F3370, 0x3B6BF630}, {0x822F3384, 0xC3DB0B50}, {0x822F3388, 0x5468063F},
      {0x822F3394, 0x408200A0}, {0x822F3448, 0xEDBD07B2}, {0x822F34A4, 0xF97F0080},
      {0x822F3B38, 0x3880FFFF}, {0x822F3B60, bl_word(0x822F3B60, 0x82240348)}, {0x822F3B68, 0x408200F8},
      {0x822F3C68, 0xEDBD07B2}, {0x822F3CCC, 0xF97F0080}, {0x822F35B8, 0x3AB5F3A4}},
     false, 0xF3A4, 2},
    {"minoHD", 0x821C4524, 0x42480000u,
     {{0x82337A14, 0x38A00000}, {0x82337A1C, 0x38800001}, {0x82337A24, bl_word(0x82337A24, 0x82240348)},
      {0x82337A28, 0x3D60821C}, {0x82337A2C, 0x546A063F}, {0x82337A30, 0x3A8B3000}, {0x82337A34, 0x418200BC},
      {0x82337A3C, 0xC0141524}, {0x82337A40, 0xED810032}, {0x82337A9C, 0x17FEF835}, {0x82337AEC, 0xF97F0080}}},
    {"succ", 0x82103B5C, 0x43700000u,
     {{0x82356B00, 0xFF800890}, {0x82356B68, 0x3D608210}, {0x82356B70, 0x3B0B3B00}, {0x8235806C, 0x38800001},
      {0x82358074, bl_word(0x82358074, 0x82240348)}, {0x82358078, 0x546B063F}, {0x8235807C, 0x418200BC},
      {0x82358084, 0xC018005C}, {0x82358088, 0xEDBC0032}, {0x823580F4, 0x17FDF835}, {0x82358134, 0xF97F0080}}},
    {"mimi00", 0x821D9470, 0x43960000u,
     {{0x82335AD0, 0xFFE00890}, {0x82335B70, 0x3D60821E}, {0x82335B78, 0x3B4BDF30}, {0x82336408, 0x3880FFFF},
      {0x82336410, bl_word(0x82336410, 0x82240348)}, {0x82336414, 0x546B063F}, {0x82336418, 0x41820078},
      {0x82336420, 0xC01AB540}, {0x82336428, 0xEC1F0032}, {0x82336478, 0x17FEF835}, {0x8233648C, 0xF97F0080}}},
    {"halfh", 0x821F8A10, 0x40A00000u,
     {{0x8232449C, 0x38800001}, {0x823244A4, bl_word(0x823244A4, 0x82240348)}, {0x823244A8, 0x546B063F},
      {0x823244AC, 0x418200A8}, {0x823244C4, 0x3D008220}, {0x823244D0, 0x39088A10}, {0x82324510, 0x17FEF835},
      {0x82324550, 0xF97F0080}},
     true},
    {"matan0", 0x821F8A10, 0x40A00000u,
     {{0x8232F88C, 0x38800001}, {0x8232F894, bl_word(0x8232F894, 0x82240348)}, {0x8232F898, 0x546B063F},
      {0x8232F89C, 0x418200A8}, {0x8232F8A0, 0x3D208220}, {0x8232F8AC, 0x39298A10}, {0x8232F8EC, 0x17FEF835},
      {0x8232F940, 0xF97F0080}},
     true},
};
// "only my AI" (mode 2): the classes whose animations and attack box were read in their code (ENEMY_AI.md 4.5).
// loop: per animation number, the loop flag the class's own code plays it with (-1: not played by its code).
struct ReplaceClass { const char* name; bool flyer, show_at_start; int8_t loop[16]; };
static const ReplaceClass kReplace[] = {
    // zombie: 0 rising (one-shot), 1 walking (loop), 2 sinking (one-shot); its activation hides its body (state 4)
    {"zombi", false, true, {0, 1, 0, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1}},
    // skeleton: 0, 1, 2 all looped
    {"ya_skl", false, false, {1, 1, 1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1}},
    // axe knight: 0 / 5 / 8 looped, 1 / 2 / 4 one-shots (its shield follows its turns: kTurn, axe)
    {"axe_am", false, false, {1, 0, 0, -1, 0, 1, -1, -1, 1, -1, -1, -1, -1, -1, -1, -1}},
    // bat: 0 hanging, 1, 2 flying (all looped)
    {"armc02", true, false, {1, 1, 1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1}},
    // imp: its code plays no animation on its body (its only SetAnimation call is animation 1 on its second sprite, the
    // catch: docs/research/ai_copies/imp.md), so its body keeps animation 0, looped; it flies (no collision of its own).
    // show_at_start: with "Idle" 0 / 2 (+0xF440 clear) its activation hides its body and only its think's fade
    // (sub_8232D750) shows it (imp.md "Fade"); with "Idle" 1 the activation already showed it (the show is then a no-op)
    {"imp", true, true, {1, 1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1}},
    // Moldy Corpse: every call loops (0 buried, 1-5 its rise, 6 walk, 7 gas, 8 turn, 9 death; all on +260[0]); its
    // activation (0x8232E910, shared with halfh) leaves its body shown and its box from its sprite: it collides and
    // walks (docs/research/ai_copies/matan0_MODE2.md)
    {"matan0", false, false, {1, 1, 1, 1, 1, 1, 1, 1, 1, 1, -1, -1, -1, -1, -1, -1}},
    // Frozen Shade: 0 float, 1-3 its breath, 4 turn, all looped; shown by its activation; no collision of its own. Its
    // state needs kStartWrite (oferia_MODE2.md)
    {"oferia", true, false, {1, 1, 1, 1, 1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1}},
    // Amalaric Sniper: 0 idle, 1 rise, 2 shot, 3 appear, 5 special (4 never played), all looped; its setup hides every
    // sprite; no collision of its own. Its touch box needs kStartWrite (amala_MODE2.md)
    {"amala", true, true, {1, 1, 1, 1, -1, 1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1}},
    // Fire / Thunder / Sea Demon: their body is the jointed part +0xF3A8 (ClassInfo::dm_sync, kDmSync): `anim N` is a
    // part request, numbered as the part's: 0 hover, 1 climb, 2 close in, 6 death, 8 looped; 3 wind-up, 4 dive, 7, 9,
    // 10 (its strike steps) once (their handlers' +0x74, thdm 0x823617D8..; frdm's 0x8231DD00..0x8231F838 the same).
    // They fly (no collision of their own); a placement flag +0xF3A4 set hides them at their activation
    // (thdm_MODE2.md / sedm_MODE2.md "Build")
    {"frdm", true, true, {1, 1, 1, 0, 0, -1, 1, 0, 1, 0, 0, -1, -1, -1, -1, -1}},
    {"thdm", true, true, {1, 1, 1, 0, 0, -1, 1, 0, 1, 0, 0, -1, -1, -1, -1, -1}},
    {"sedm", true, true, {1, 1, 1, 0, 0, -1, 1, 0, 1, 0, 0, -1, -1, -1, -1, -1}},
};
// "only my AI": the kReplace classes whose show_at_start waits until a player is in their room (hodai_exe.h
// ClassInfo::hidden_start, AI_ENGINE_SHARED_RULES.md §4): the zombie, whose own think raises it when one is near, and
// the imp ("Idle" 0 / 2: shown 2 s after it notices a player in its room; imp.md "Only my AI"), and the Amalaric
// Sniper (its own appear waits for a player in its 400-px box, or none with "Hidden" 0: amala_MODE2.md), and the three
// demons (their own wait B waits for a player in the room before their appear; held, their joints' boxes stay
// harmless: the hold keeps their attack +0xA8 off, which those boxes use)
static const char* const kHiddenStart[] = {"zombi", "imp", "amala", "frdm", "thdm", "sedm"};

// "only my AI": a state its own think would leave at once, written by the proxy before each mode-2 think while the
// field still holds `from` (bcx_start_write). Checked at the first stage, each class fail closed (a word off: no write,
// and its mode-2 copies run its own AI instead, logged once). docs/research/ai_copies/*_MODE2.md
//   oferia: its vt+0x6C (0x82340788) makes a 0x1B0 breath object (sub_8249A4C8, stored at +0xF594 with no test of it)
//     on every call while its state +0xF3A4 is 0 (0x823407A8..0x823407B0 -> 0x82340E04..0x82340EB8); its think's state
//     0 (0x82340FC0..0x82340FCC -> 0x82341F2C) plays anim 0 and stores 1 (0x82341F4C / 0x82341F54) in the first frame.
//     Mode 2 never runs that think: without the write a new object every frame
//   amala: its touch box vt+0x9C (0x822F1918) returns while +0xF3A4 < 4 (0x822F1920..0x822F1930), else the base box
//     0x82245AF8; its state 5 is its aim, where vt+0x6C (states 8 / 9) and vt+0x84 (state 4) do nothing. Without the
//     write its copy never hurts by touch.
//     `wait` (amala 1): its set-target vt+0x48 (0x822EE1D0, called by the nearest-player pass sub_8224BB40 for every
//     enemy each frame) stores the player handle +0x2C only while +0xF3A4 is 1 or 4 (0x822EE1DC..0x822EE1EC), and
//     sub_822438F0 fills its target +96/+100 from that handle (or (0, 0) when the handle is dead). In state 5 it
//     never got a target: +96/+100 stayed (0, 0), so the hold (hodai_exe.h player_in_room) never let go (GTC 4:
//     unseen, attack 0, a player in its room) and every target sense read "none". So: `wait` until its target is
//     filled, then `to`; back to `wait` whenever it reads (0, 0) again (its player gone). In state 1 its touch box is
//     off too (< 4): only until the next pass, and the start hold keeps it harmless then anyway
struct StartWrite { const char* name; uint32_t off, from, to; TurnSite site[16]; uint32_t wait = 0; };
static const StartWrite kStartWrite[] = {
    {"oferia", 0xF3A4, 0, 1,
     {{0x823407A4, 0x3BBDF3A4u}, {0x823407A8, 0x817D0000u}, {0x823407AC, 0x2B0B0000u}, {0x823407B0, 0x419A0654u},
      {0x82340EB8, 0x7C7F592Eu}, {0x82340FC0, 0x3AB5F3A4u}, {0x82341F4C, 0x39600001u}, {0x82341F54, 0x91750000u}}},
    {"amala", 0xF3A4, 0, 5,
     {{0x822F1920, 0x616BF3A4u}, {0x822F1928, 0x7D63582Eu}, {0x822F192C, 0x2B0B0004u}, {0x822F1930, 0x4D980020u},
      {0x822F1934, 0x4BF541C4u},
      // (its set-target: vt+0x48 of 0x821E3A48, and its state test and store)
      {0x821E3A90, 0x822EE1D0u}, {0x822EE1D4, 0x616BF3A4u}, {0x822EE1D8, 0x7D63582Eu}, {0x822EE1DC, 0x2B0B0004u},
      {0x822EE1E0, 0x419A000Cu}, {0x822EE1E4, 0x2B0B0001u}, {0x822EE1E8, 0x4C9A0020u}, {0x822EE1EC, 0x9083002Cu}},
     1},
};

// "only my AI" for the demons (TF_DM, hodai_exe.h ExeHost::dm_sync / dm_request; thdm_MODE2.md "Build"): what
// dm_sync copies of each think, read in the image 2026-12-09. Per class: its vtable's think slot (vt+0x70), the think's
// two calls (bl sub_82360348 the touch latch, bl sub_823CEEA0 the part step), its placement code (addi r4,r31,0x58; the
// constants' base; addi r28,r28,-0xC2C (+0xF3D4, the bob); the second base) and its four constants (0, -40) / (0, -5).
// Checked at the first stage with kDmShared; any word off: its mode-2 copies run its own AI (bcx_dm_ok), logged once
constexpr uint32_t kFnDmLatch = 0x82360348, kFnDmStep = 0x823CEEA0;
struct DmClass { const char* name; TurnSite site[11]; };
static const DmClass kDmSync[] = {
    {"frdm",
     {{0x821E41F8, 0x8231CCE0u}, {0x8231CF50, bl_word(0x8231CF50, kFnDmLatch)}, {0x8231CF70, bl_word(0x8231CF70, kFnDmStep)},
      {0x8231CE18, 0x389F0058u}, {0x8231CE1C, 0x3B4B09B4u}, {0x8231CE34, 0x3B9CF3D4u}, {0x8231CE90, 0x38A509A4u},
      {0x829209B8, 0xC2200000u}, {0x829209A8, 0xC0A00000u}, {0x829209B4, 0}, {0x829209A4, 0}}},
    {"sedm",
     {{0x821E4EA0, 0x8234E1B0u}, {0x8234E420, bl_word(0x8234E420, kFnDmLatch)}, {0x8234E440, bl_word(0x8234E440, kFnDmStep)},
      {0x8234E2E8, 0x389F0058u}, {0x8234E2EC, 0x3B4B10F8u}, {0x8234E304, 0x3B9CF3D4u}, {0x8234E360, 0x38A510E8u},
      {0x829210FC, 0xC2200000u}, {0x829210EC, 0xC0A00000u}, {0x829210F8, 0}, {0x829210E8, 0}}},
    {"thdm",
     {{0x821E52A8, 0x8235F9F0u}, {0x8235FC60, bl_word(0x8235FC60, kFnDmLatch)}, {0x8235FC80, bl_word(0x8235FC80, kFnDmStep)},
      {0x8235FB28, 0x389F0058u}, {0x8235FB2C, 0x3B4B1310u}, {0x8235FB44, 0x3B9CF3D4u}, {0x8235FBA0, 0x38A51300u},
      {0x82921314, 0xC2200000u}, {0x82921304, 0xC0A00000u}, {0x82921310, 0}, {0x82921300, 0}}},
};
// the code all three share: the latch (its part load test, +0xF3E9, the box flags 0x40000003 and its store), the part
// step (its load test, +0x10, the pending bit's clear, bl sub_823D13F8), sub_823D13F8's count test (+0x8C, byte +0x2C),
// the draw hooks' +0x14 test, a handler's request form (+0x6C / +0x70 / +0x74 / byte +0x78: what dm_request writes), and
// the sprite offset store (what the +260[0] offset relies on, beside place_ok's offset_sprite check)
static const TurnSite kDmShared[] = {
    {0x82360364, 0x3F230001u}, {0x8236036C, 0x3B39F3E9u}, {0x8236045C, 0x3CA04000u}, {0x82360464, 0x60A50003u},
    {0x82360478, 0x99790000u}, {0x823CEEC4, 0x2F0B0003u}, {0x823CEECC, 0x817F0010u}, {0x823CEED0, 0x556AF7FFu},
    {0x823CEF00, bl_word(0x823CEF00, 0x823D13F8)}, {0x823D141C, 0x8123008Cu}, {0x823D1420, 0x8969002Cu},
    {0x8231D2A8, 0x89630014u}, {0x8234E778, 0x89630014u}, {0x823617D0, 0x912B006Cu}, {0x823617D4, 0x93CB0070u},
    {0x823617D8, 0x93CB0074u}, {0x823617DC, 0x9BCB0078u}, {0x8223F8C8, 0x81640000u}, {0x8223F8CC, 0x91630010u},
    {0x8223F8D0, 0x81640004u}, {0x8223F8D4, 0x91630014u}};
// the part's looks (hodai_exe.h kDmScale / kDmAngle / kDmJointColor, ExeHost::dm_looks; T-em-ai-dm-part-looks): the pose
// solve's angle reads of +0x30 (root, unlinked joint), its scale reads of +0x20 / +0x24, the draw's scale reads and its
// joint colour read, the joint vector +0xCC and its count (byte +0x26 of the data) as the pose solve reads them, and the
// key +0x58 / key count +0x88 as the step's wrap compares them. Checked with kDmShared; off: `opacity` / `scale` /
// `rotate` leave the part alone and `anim_frame` answers as for any class (dm_look_ok)
static const TurnSite kDmLook[] = {
    {0x823D0068, 0xA1660030u}, {0x823D0100, 0xA1460030u}, {0x823D00B8, 0xC0060020u}, {0x823D00D4, 0xC0060024u},
    {0x823D03CC, 0xC01E0020u}, {0x823D03D8, 0xC01E0024u}, {0x823D0444, 0x811F001Cu}, {0x823D0004, 0x816600CCu},
    {0x823D0118, 0x896B0026u}, {0x823D11C0, 0x817F0058u}, {0x823D11C4, 0x815F0088u}};

// Bodies of more than one sprite (hodai_exe.h ClassInfo::body_a / body_b / anim_idx, AI_ENGINE_SHARED_RULES.md §3):
// bit i = sprite i of +260 / +244, and the +260 sprite its own code plays its animations on. Read in TU2's image
// 2026-12-08 (sprite set-up in each vt+8, its sub_8225CEC0 calls and vt+0x20 swaps in its think). The +244 sprites
// here are pose sprites: the base sprite class (sub_82242C88 -> sub_8223F810), +8 a frame of the same opd (their vt+4
// 0x8225BA78 `sth r4,8(r3)` sets it), which its think shows instead of the animated one. Every other class: +260's
// first for both
struct BodyClass { const char* name; uint32_t body_a, body_b; uint8_t anim_idx; };
static const BodyClass kBody[] = {
    // Cave Troll: vt+8 0x822FD460 hides +260's first (animated), adds +260[1] (anim 6) and [2] (anim 7) hidden (its
    // flail's second part and an effect) and +244[0] (frame 0) shown; its think shows +244[0] with frames 0-5 / 11 /
    // 15 / 18 / 19 and swaps to +260[0] for its animations 2, 3, 4, 5 (0x822FEC2C, 0x822FF34C, 0x822FF838, 0x822FFA74)
    {"cyupa", 0x1, 0x1, 0},
    // Dead Warrior: vt+8 0x823236C0 adds +244[0] (frame 14) and [1..13] (frames 17-29, its 13 death pieces), all
    // hidden; it walks on +260[0] (animations 0-2) and shows +244[0] (frames 14 / 15 / 16) only in its leap
    // (0x8232398C..0x82323A40, back at 0x82323AA4)
    {"halfh", 0x1, 0x1, 0},
    // Aliorumnas: vt+8 0x823313E0 hides +260[0] (it only keeps the facing) and +260[1] (anim 0), shows +260[2] (anim 6,
    // alpha 0x66: its glow, placed by maze_sync) and +244[0]; +244[0..3] are its poses (frames 0, 2, 3, 4), [4..7] their
    // death copies (its death shows 4 + the pose shown, 0x82334540..0x82334674), [8] / [9] frames 5 / 40. Its
    // animations play on +260[1] (1-5: 0x823335FC, 0x823334EC, 0x823334BC, 0x8233331C, 0x82332C18), each after
    // +244 hidden and +260[1] shown
    {"maze", 0x2, 0xF, 1},
};

// `attack own` (hodai_exe.h AttackOwn, ENEMY_AI.md "attack own"; hodlib/enemyai.ATTACK_OWN says the same per class: a
// test compares them). Per class its vt+108 (the live vtable's slot +108 must hold it), its attacks, and the code words
// each depends on, read in TU2's image (2026-11-15): the gate in its vt+108 (the state compare, the request / flag
// offsets, the frame compare, the allocation's size and calls), and for mode 1 its think's own entry stores and the
// states they are made in, the animation calls. All checked at the first stage; one word off turns `attack own` off for
// that class only (logged once). The engine writes nothing but the fields named here, all in the clone's own block
using AW = hodexe::AtkWrite;
constexpr AW W8(uint32_t off, uint32_t v) { return AW{off, 1, v}; }
constexpr AW W32(uint32_t off, uint32_t v) { return AW{off, 4, v}; }
constexpr uint32_t B(int n) { return 1u << n; }
constexpr uint8_t AREQ = hodexe::ATK_REQ, ASTATE = hodexe::ATK_STATE, AENTER = hodexe::ATK_ENTER, M1 = hodexe::ATK_M1,
                  M2 = hodexe::ATK_M2;
struct AttackClass { const char* name; uint32_t vt108; uint8_t n; hodexe::AttackOwn atk[hodexe::kMaxOwnAttacks]; TurnSite site[112]; };
static const AttackClass kAttack[] = {
    // Skeleton, the bone: vt+108 sub_8236D030 throws when its state +0xF3A4 is 3, its once-flag +0xF3B9 is clear and
    // its first sprite's frame (inner +0x14) is past 30 (flag set, 0x194 bytes, the bone sub_8249DC40). Its think's
    // entry (sub_8236E140 from state 2, 0x8236D790): it faces the player (sub_82242A88, 0x8236E2F4), anim 1 (loop), its
    // timer +0xF3B0 0.0, state 3 (0x8236E2F8..0x8236E320); state 3 zeroes its velocity at frame 19 only (0x8236D6DC)
    // and ends at the anim's first run (+0x49, 0x8236D6E4) with the flag cleared (0x8236D734) and state 2. Mode 1: it
    // faces its target, anim 1, flag clear, +0xF3B0 0.0, state 3, from state 2 only (4 is airborne, 0x8236D300; 1
    // rising; 5 / 6 dying), standing still meanwhile. Mode 2: anim 1, flag clear, state 3, its state put back after the
    // anim's first run
    {"ya_skl", 0x8236D030, 1,
     {{.kind = ASTATE, .modes = M1 | M2, .state_off = 0xF3A4, .atk_state = 3, .busy = B(3) | B(4) | B(5) | B(6),
       .idle = B(2), .anim = {1, 1}, .loop = {1, 1},
       .w = {{W8(0xF3B9, 0), W32(0xF3B0, 0), W32(0xF3A4, 3)}, {W8(0xF3B9, 0), W32(0xF3A4, 3)}}, .ground = true,
       .restore = true, .still = true, .face = true}},
     {{0x8236D044, 0x616BF3A4u}, {0x8236D04C, 0x2B0B0003u}, {0x8236D058, 0x394AF3B9u}, {0x8236D068, 0x81630108u},
      {0x8236D074, 0x81290014u}, {0x8236D078, 0x2B09001Eu}, {0x8236D084, 0x9BAA0000u}, {0x8236D100, 0x38800194u},
      {0x8236D14C, bl_word(0x8236D14C, kFnAlloc)}, {0x8236D164, bl_word(0x8236D164, 0x8249DC40)},
      {0x8236E30C, 0x38800001u}, {0x8236E314, bl_word(0x8236E314, kFnSetAnim)}, {0x8236E318, 0x39600003u},
      {0x8236E320, 0x91790000u}, {0x8236D6E4, 0x89630049u}, {0x8236D720, 0x614AF3B9u}, {0x8236D734, 0x7E9F51AEu},
      {0x8236D2A8, 0x3AB5F3A4u}, {0x8236D45C, 0x2B0B0003u}, {0x8236D460, 0x41980330u}, {0x8236D300, 0x39600004u},
      {0x8236E17C, 0x3BDEF3B0u}, {0x8236E300, 0xC03DFFFCu}, {0x8236E31C, 0xD03E0000u},
      {0x8236E2F4, bl_word(0x8236E2F4, kFnFaceTo)}, {0x8236D6DC, 0xF97F0080u}}},
    // Axe Knight, its three axe throws: vt+108 sub_822F3030 throws in state 3 by its sub-state +0xF3D4 when its once-flag
    // +0xF3EA is clear (the flag set, then sub_822F6DE0(obj, &place, sprite flip, kind), which builds the axe with its
    // constructor sub_82498EA8, 0x822F6E30): sub 1 at frame >= 0x2B, kind 2 (0x822F3204..0x822F32A8); sub 2 at frame
    // >= 0x14, kind 1, a straight throw at +-150 px/s (0x822F3158..0x822F31FC); sub 3 at frame >= 0x14, kind 0, a lob at
    // (+-70, -200) (0x822F30AC..0x822F3150). Its think's states (jump table 0x822F35D4..: 1 0x822F3648 its walk, 2
    // 0x822F3824 its approach, 3 0x822F3CD4 its attacks, 4 0x822F4448 its charge): state 2 enters 3 after 2-4 walk
    // cycles (0x822F3AA4..0x822F3AAC), zeroing its cycle count +0xF41C there (0x822F3AA8; +0xF418, the cycles it waits,
    // re-rolled by the game's random sub_825C08C8 at 0x822F3ADC, is left as its last roll: its activation rolled the
    // first, 0x822F2F58) and its speed +0xF400 0.0 at the cycle end (0x822F39E8 f31 0.0, 0x822F3B10; its preamble walks
    // vx = +0xF3C0 x +0xF400 on the ground, 0x822F33AC). State 3's sub-state 0 (0x822F4000) clears the flag and vx
    // (0x822F400C, 0x822F4010) and rolls rand(0, 5) every frame (0x822F403C): 0 with the player in sub_8224F0F8's box
    // plays anim 1 (one-shot, forced, from +0xF3F8, 0x822F40A8..0x822F40B4) and sets sub 1 (0x822F4194); 1 (0x822F40C0)
    // plays anim 2 and sets sub 2 (0x822F4114..0x822F4124); 2 (0x822F412C) plays anim 2 and sets sub 3
    // (0x822F4180..0x822F4190); then (or when its box fails) it faces the player (0x822F438C). Sub 1 (0x822F3EBC) waits
    // for its anim's cycle end at 0x822F3FDC and subs 2 / 3 (0x822F3E60, from 0x822F3CF0 / 0x822F3CF4) for theirs at
    // 0x822F3E7C (+0x4A), then state 2 (0x822F3EA8..0x822F3EB4). Anim 1 runs 0x2B+ frames, anim 2 55. Mode 1 (attack own N, N = its sub-state):
    // what sub-state 0 does when it throws, with the entry's stores: its anim (forced, from 0), it faces its target,
    // flag clear, +0xF3F8 0.0 (the anim's time), +0xF41C 0, +0xF400 0.0, sub N, state 3, from its walk or approach
    // (1 / 2), standing still meanwhile (sub 0 zeroed vx; subs 1-3 write none). Mode 2: its anim, flag clear, sub N,
    // state 3, its state put back after the anim's first run (one axe). Its wait mask is kOwnWait's (per class)
    {"axe_am", 0x822F3030, 3,
     {{.kind = ASTATE, .modes = M1 | M2, .state_off = 0xF3A4, .atk_state = 3, .busy = B(3), .idle = B(1) | B(2),
       .anim = {1, 1}, .loop = {0, 0},
       .w = {{W8(0xF3EA, 0), W32(0xF3F8, 0), W32(0xF41C, 0), W32(0xF400, 0), W32(0xF3D4, 1), W32(0xF3A4, 3)},
             {W8(0xF3EA, 0), W32(0xF3D4, 1), W32(0xF3A4, 3)}},
       .ground = true, .restore = true, .still = true, .face = true},
      {.kind = ASTATE, .modes = M1 | M2, .state_off = 0xF3A4, .atk_state = 3, .busy = B(3), .idle = B(1) | B(2),
       .anim = {2, 2}, .loop = {0, 0},
       .w = {{W8(0xF3EA, 0), W32(0xF3F8, 0), W32(0xF41C, 0), W32(0xF400, 0), W32(0xF3D4, 2), W32(0xF3A4, 3)},
             {W8(0xF3EA, 0), W32(0xF3D4, 2), W32(0xF3A4, 3)}},
       .ground = true, .restore = true, .still = true, .face = true},
      {.kind = ASTATE, .modes = M1 | M2, .state_off = 0xF3A4, .atk_state = 3, .busy = B(3), .idle = B(1) | B(2),
       .anim = {2, 2}, .loop = {0, 0},
       .w = {{W8(0xF3EA, 0), W32(0xF3F8, 0), W32(0xF41C, 0), W32(0xF400, 0), W32(0xF3D4, 3), W32(0xF3A4, 3)},
             {W8(0xF3EA, 0), W32(0xF3D4, 3), W32(0xF3A4, 3)}},
       .ground = true, .restore = true, .still = true, .face = true}},
     {{0x822F304C, 0x616BF3A4u}, {0x822F3054, 0x2B0B0003u}, {0x822F3080, 0x614AF3D4u}, {0x822F308C, 0x2F0B0001u},
      {0x822F3094, 0x814A0014u}, {0x822F3204, 0x2B0A002Bu}, {0x822F3210, 0x396BF3EAu}, {0x822F3264, 0x98EB0000u},
      {0x822F32A8, 0x38C00002u}, {0x822F32B8, bl_word(0x822F32B8, 0x822F6DE0)}, {0x822F35B8, 0x3AB5F3A4u},
      {0x822F35D4, 0x405A0074u}, {0x822F35D8, 0x405A024Cu}, {0x822F35DC, 0x405A06F8u}, {0x822F3AA4, 0x39400003u},
      {0x822F3AAC, 0x91550000u}, {0x822F3CD8, 0x3B18F3D4u}, {0x822F3CE4, 0x4198031Cu}, {0x822F3CE8, 0x419A01D4u},
      {0x822F4008, 0x616BF3EAu}, {0x822F400C, 0x7E9F59AEu}, {0x822F4010, 0xD3FF0080u}, {0x822F409C, 0x616BF3F8u},
      {0x822F40A4, 0x38A00000u}, {0x822F40A8, 0x38800001u}, {0x822F40B4, bl_word(0x822F40B4, kFnSetAnim)},
      {0x822F40B8, 0x39600001u}, {0x822F4194, 0x91780000u}, {0x822F438C, bl_word(0x822F438C, kFnFaceTo)},
      {0x822F3EA8, 0x39600002u}, {0x822F3EB4, 0x91750000u},
      // (subs 2 / 3: their throws in vt+108, the rolls in sub-state 0, their shared wait, the constructor; the entry's
      // +0xF41C and +0xF400 stores and the preamble's read of +0xF400)
      {0x822F309C, 0x2F0B0002u}, {0x822F30A0, 0x419A00B8u}, {0x822F30A4, 0x2F0B0003u}, {0x822F30A8, 0x409A0214u},
      {0x822F30AC, 0x2B0A0014u}, {0x822F30BC, 0x894B0000u}, {0x822F3104, 0x98AB0000u}, {0x822F3150, 0x38C00000u},
      {0x822F3158, 0x2B0A0014u}, {0x822F3168, 0x894B0000u}, {0x822F31AC, 0x98EB0000u}, {0x822F31FC, 0x38C00001u},
      {0x822F40C0, 0x2F1A0001u}, {0x822F4114, 0x38800002u}, {0x822F4120, bl_word(0x822F4120, kFnSetAnim)},
      {0x822F4124, 0x39600002u}, {0x822F412C, 0x2F1A0002u}, {0x822F4180, 0x38800002u},
      {0x822F418C, bl_word(0x822F418C, kFnSetAnim)}, {0x822F4190, 0x39600003u}, {0x822F3CF0, 0x41980170u},
      {0x822F3CF4, 0x419A016Cu}, {0x822F3E7C, 0x894A004Au}, {0x822F3E9C, 0x38800002u}, {0x822F3FDC, 0x8963004Au},
      // (round 54, the wait mask's lunge and charge: sub-state 0's rolls 3 / 4-5 with no shield (+0xF3E8 0, r18)
      // play anim 2 and set sub 4, or anim 4 and set sub 5; sub 5 waits on anim 4; sub 4 passes into state 4 (its
      // jump-table entry); state 4's sub-states 1 (anim 8's cycles), 2 (the dash, anim 4) and 3 (anim 4) wait)
      {0x822F34A0, 0x3A52F3E8u}, {0x822F419C, 0x2F1A0003u}, {0x822F41A0, 0x409A0084u}, {0x822F41A4, 0x89720000u},
      {0x822F41FC, 0x38800002u}, {0x822F4208, bl_word(0x822F4208, kFnSetAnim)}, {0x822F420C, 0x39600004u},
      {0x822F4214, 0x91780000u}, {0x822F4224, 0x2F1A0004u}, {0x822F4228, 0x4198015Cu}, {0x822F422C, 0x89720000u},
      {0x822F4284, 0x38800004u}, {0x822F4290, bl_word(0x822F4290, kFnSetAnim)}, {0x822F4294, 0x39600005u},
      {0x822F429C, 0x91780000u}, {0x822F3CF8, 0x2B0B0005u}, {0x822F3CFC, 0x41980114u}, {0x822F3D00, 0x409A110Cu},
      {0x822F3DD8, 0x894A004Au}, {0x822F3DE0, 0x4082102Cu}, {0x822F3E54, 0x39600004u}, {0x822F3E5C, 0x4BFFF9C0u},
      {0x822F381C, 0x91750000u}, {0x822F35E0, 0x405A0E68u}, {0x822F444C, 0x3B9CF3D4u}, {0x822F4454, 0x2B0B0001u},
      {0x822F4458, 0x41980310u}, {0x822F445C, 0x419A0274u}, {0x822F4460, 0x2B0B0003u}, {0x822F4464, 0x419800D8u},
      {0x822F4468, 0x409A09A4u}, {0x822F4518, 0x894A004Au}, {0x822F4520, 0x408208ECu}, {0x822F46A4, 0x894A004Au},
      {0x822F46AC, 0x40820760u}, {0x822F46F4, 0x8963004Au}, {0x822F46FC, 0x40820034u}, {0x822F4710, 0x38800008u},
      {0x822F6E30, bl_word(0x822F6E30, 0x82498EA8)}, {0x822F3834, 0x615DF41Cu}, {0x822F3AA8, 0x928B0000u},
      {0x822F337C, 0x613CF400u}, {0x822F33AC, 0x7D9FE42Eu}, {0x822F39E8, 0xC3F3F698u}, {0x822F3B10, 0xD3FC0000u}}},
    // Skeleton Gunman: vt+108 sub_822E2768 fires when its request byte +0xF3BD is set (cleared 0x822E2794, 0x180 bytes,
    // sub_824EF958); no state gate. Mode 1: the byte (its animation stays its think's)
    {"fu_sg", 0x822E2768, 1,
     {{.kind = AREQ, .modes = M1, .gate_off = 0xF3BD, .gate_size = 1, .gate_closed = 0, .w = {{W8(0xF3BD, 1)}}}},
     {{0x822E277C, 0x396BF3BDu}, {0x822E2780, 0x894B0000u}, {0x822E2794, 0x994B0000u}, {0x822E27D8, 0x38800180u},
      {0x822E27E4, bl_word(0x822E27E4, kFnAlloc)}, {0x822E27FC, bl_word(0x822E27FC, 0x824EF958)}}},
    // Merman: vt+108 sub_822DF678 fires on its request byte +0xF3FC (0x19C bytes, sub_824F6388). Its think applies a
    // "next state" +0xF3A8 when not -1 (0x822DF820..0x822DF834, sub_822DF850's table at 0x821DEF00: 2 plays anim 1 and
    // zeroes its velocity, 3 sets the request and backs it off at 100 px/s, 0x822DFB80..0x822DFBCC); its state 2 waits
    // for key 12 of anim 1 (0x822E11F4..0x822E1200, about 111 frames), state 3 slows for 0.8 s (0x822E124C), state 4 waits
    // for anim 2's end; its walk (state 1, sub_822E0190) asks for 2 (0x822E04EC). Mode 1: next state 2, from its states
    // 0 / 1 (its preamble's pair, 0x822DF770..0x822DF780), while 2..4 run its attack
    {"fm68", 0x822DF678, 1,
     {{.kind = AENTER, .modes = M1, .state_off = 0xF3A4, .atk_state = 2, .busy = B(2) | B(3) | B(4),
       .idle = B(0) | B(1), .gate_off = 0xF3A8, .gate_size = 4, .gate_closed = 0xFFFFFFFFu, .w = {{W32(0xF3A8, 2)}}}},
     {{0x822DF68C, 0x396BF3FCu}, {0x822DF690, 0x894B0000u}, {0x822DF6A4, 0x994B0000u}, {0x822DF6E8, 0x3880019Cu},
      {0x822DF6F4, bl_word(0x822DF6F4, kFnAlloc)}, {0x822DF71C, bl_word(0x822DF71C, 0x824F6388)},
      {0x822DF820, 0x616BF3A8u}, {0x822DF828, 0x2F0BFFFFu}, {0x822DF834, bl_word(0x822DF834, 0x822DF850)},
      {0x822DF868, 0x3B5AF3A8u}, {0x821DEF04, 0x026C02D0u}, {0x822DFB34, 0x38800001u},
      {0x822DFB40, bl_word(0x822DFB40, kFnSetAnim)}, {0x822DFB88, 0x616BF3FCu}, {0x822DFB8C, 0x7F9F59AEu},
      {0x822E04EC, 0x39400002u}, {0x822E04F0, 0x914B0000u}, {0x822DF770, 0x616BF3A4u}, {0x822DF778, 0x2F0B0001u},
      {0x822DF780, 0x2F0B0000u}, {0x822E11FC, 0x2B0B000Cu},
      // (its waits: state 2 on key 12 of anim 1, state 4 on anim 2's first run)
      {0x822E11F4, bl_word(0x822E11F4, 0x823D4098)}, {0x822E12AC, 0x896B0049u}}},
    // Malachi: vt+108 sub_822DD060 fires on its request byte +0xF408 (sub_824C85C0). Its think applies its "next state"
    // +0xF3A8 (0x822DD1C0..0x822DD1D0, sub_822DD280: 3 at 0x822DD3D4); state 3's handler sub_822DDDB0 sets the request
    // on its timer (0x822DDEF8 / 0x822DDF10) and never writes its velocity, which its state 0's entry zeroed
    // (0x822DD694); state 0's picker asks for 3 (0x822DDCB8). Mode 1: next state 3, from 0, standing still meanwhile
    {"evil", 0x822DD060, 1,
     {{.kind = AENTER, .modes = M1, .state_off = 0xF3A4, .atk_state = 3, .busy = B(3), .idle = B(0),
       .gate_off = 0xF3A8, .gate_size = 4, .gate_closed = 0xFFFFFFFFu, .w = {{W32(0xF3A8, 3)}}, .still = true}},
     {{0x822DD07C, 0x396BF408u}, {0x822DD080, 0x894B0000u}, {0x822DD094, 0x994B0000u},
      {0x822DD15C, bl_word(0x822DD15C, kFnAlloc)}, {0x822DD184, bl_word(0x822DD184, 0x824C85C0)},
      {0x822DD1C0, 0x616BF3A8u}, {0x822DD1C8, 0x2F0BFFFFu}, {0x822DD1D0, bl_word(0x822DD1D0, 0x822DD280)},
      {0x822DD1D8, 0x616BF3A4u}, {0x822DD1E0, 0x2B0B0001u}, {0x822DD1E4, 0x41980058u}, {0x822DD298, 0x3B39F3A8u},
      {0x822DD2E4, 0x419A00F0u}, {0x822DDCB8, 0x39400003u}, {0x822DDCBC, 0x914B0000u}, {0x822DDEF8, 0x614AF408u},
      {0x822DDF10, 0x7D1F51AEu}, {0x822DD694, 0xF97F0080u},
      // (its waits: state 3's sub-state +0xF3AC, 4 from its entry, 0x822DD2C0 / 0x822DD3D8; 4 and 7 on their anim's
      // first run, 0x822DDF20 / 0x822DDDF8; 5 / 6 on timers)
      {0x822DD2C0, 0x3AE00004u}, {0x822DD3D8, 0x92FD0000u}, {0x822DDDC8, 0x3BBDF3ACu}, {0x822DDDD0, 0x2F0B0004u},
      {0x822DDDE8, 0x2F0B0007u}, {0x822DDDF8, 0x896B0049u}, {0x822DDF20, 0x894A0049u}}},
    // Nova Skeleton: vt+108 sub_822EA730 fires its beam on its request byte +0xF494 (cleared 0x822EA760, the factory
    // sub_8250C098); no state gate (its think sets it at 0x822EB318). Mode 1: the byte
    {"YA_SK7", 0x822EA730, 1,
     {{.kind = AREQ, .modes = M1, .gate_off = 0xF494, .gate_size = 1, .gate_closed = 0, .w = {{W8(0xF494, 1)}}}},
     {{0x822EA750, 0x396BF494u}, {0x822EA754, 0x894B0000u}, {0x822EA760, 0x9B8B0000u},
      {0x822EA890, bl_word(0x822EA890, 0x8250C098)}, {0x822EB310, 0x616BF494u}, {0x822EB318, 0x7F1F59AEu}}},
    // Man-eating Plant: vt+108 sub_8235A6A0 spits on its request byte +0xF3F5 (cleared 0x8235A824, 0x190 bytes,
    // sub_824FA768); no state gate. Mode 1: the byte
    // Attack 2: its second attack's object, on the request byte +0xF3F6 (vt+108 reaches its test when +0xF3F5 is 0,
    // 0x8235A820 -> 0x8235A9B8; cleared 0x8235A9CC, 0x178 bytes, sub_824F9D60); its think's attack 2 sets it
    // (0x8235C810 / 0x8235C81C). Mode 1: the byte
    {"syoku", 0x8235A6A0, 2,
     {{.kind = AREQ, .modes = M1, .gate_off = 0xF3F5, .gate_size = 1, .gate_closed = 0, .w = {{W8(0xF3F5, 1)}}},
      {.kind = AREQ, .modes = M1, .gate_off = 0xF3F6, .gate_size = 1, .gate_closed = 0, .w = {{W8(0xF3F6, 1)}}}},
     {{0x8235A804, 0x396BF3F5u}, {0x8235A818, 0x892B0000u}, {0x8235A824, 0x9B6B0000u}, {0x8235A958, 0x38800190u},
      {0x8235A95C, bl_word(0x8235A95C, kFnAlloc)}, {0x8235A974, bl_word(0x8235A974, 0x824FA768)},
      // (attack 2: vt+108's path to the +0xF3F6 test, its clear, the 0x178 allocation and sub_824F9D60; its think's
      // own request in its attack 2)
      {0x8235A820, 0x41820198u}, {0x8235A9BC, 0x396BF3F6u}, {0x8235A9C0, 0x894B0000u}, {0x8235A9C8, 0x41820174u},
      {0x8235A9CC, 0x9B6B0000u}, {0x8235AAF0, 0x38800178u}, {0x8235AAF4, bl_word(0x8235AAF4, kFnAlloc)},
      {0x8235AB14, bl_word(0x8235AB14, 0x824F9D60)}, {0x8235C810, 0x6129F3F6u}, {0x8235C81C, 0x7CFF49AEu}}},
    // Frozen Shade: vt+108 sub_82340788 fires in state 3 on its request byte +0xF599 (0x188 bytes, sub_824CFBA0). Its
    // think's states (0x82340FC4..: 1 0x82341894 its float, 2 0x82341770 its turn, 3 0x8234164C the shot, 4 its dash):
    // state 3 runs sub-state +0xF568: 0 slows its speed field to a stop (writing no velocity), 1 zeroes its velocity, 2
    // sets the request (0x82341680), 3 rests until its timer passes 5 s, then back to state 1 (0x823416D4); it plays no
    // animation until anim 0 at its end. State 1 enters 3 at an animation cycle's end with sub 0 (0x82341EEC..
    // 0x82341F18). Its vt+28 calls the base think caller (0x82342A30). Mode 1: the request cleared, sub 0, state 3,
    // from its float (1; 2 is its turn), standing still meanwhile. Attack 2, its frost breath: state 1's pick of 4
    // (0x82341EC0..0x82341F18) stores the wave timer +0xF56C 0.0, state 4, sub +0xF568 0; state 4's sub 0 slows to a stop
    // and plays anim 1, sub 1 waits for frame 187, subs 2 / 3 (vt+108, 0x823407C4..) aim its object +0xF594 for about 2 s
    // (sound 0x46), sub 4 waits for anim 3's cycle end and puts state 1 back (0x823414E8). Mode 1: those three stores,
    // from its float, standing still meanwhile (sub 0 writes no velocity), up to 540 frames
    {"oferia", 0x82340788, 2,
     {{.kind = ASTATE, .modes = M1, .state_off = 0xF3A4, .atk_state = 3, .busy = B(3), .idle = B(1),
       .w = {{W8(0xF599, 0), W32(0xF568, 0), W32(0xF3A4, 3)}}, .still = true},
      {.kind = ASTATE, .modes = M1, .state_off = 0xF3A4, .atk_state = 4, .busy = B(4), .idle = B(1),
       .w = {{W32(0xF56C, 0), W32(0xF3A4, 4), W32(0xF568, 0)}}, .still = true, .frames = 540}},
     {{0x823407A4, 0x3BBDF3A4u}, {0x823407B4, 0x2B0B0003u}, {0x823407B8, 0x419A04A4u}, {0x82340C60, 0x396BF599u},
      {0x82340C78, 0x994B0000u}, {0x82340D3C, 0x38800188u}, {0x82340DB0, bl_word(0x82340DB0, kFnAlloc)},
      {0x82340DD8, bl_word(0x82340DD8, 0x824CFBA0)}, {0x82340FC0, 0x3AB5F3A4u}, {0x82341650, 0x3BDEF568u},
      {0x82341680, 0x616BF599u}, {0x82341688, 0x7F7F59AEu}, {0x823416D4, 0x93750000u}, {0x823416DC, 0x939E0000u},
      {0x82341EEC, 0x39400003u}, {0x82341F10, 0x91550000u}, {0x82341F14, 0x616BF568u}, {0x82341F18, 0x7D3F592Eu},
      {0x82342A30, bl_word(0x82342A30, 0x822417E0)},
      // (attack 2, its frost breath: vt+108's state-4 branch, subs 2 / 3, its object +0xF594 aimed, sound 0x46, sub 4;
      // the think's state 4 dispatch and its subs, sub 0's anim 1 and sub 1, sub 1's frame 187, sub 4's return; state
      // 1's pick of 4 with its timer +0xF56C (r25) 0.0)
      {0x823407BC, 0x2B0B0004u}, {0x823407C0, 0x409A06FCu}, {0x823407C8, 0x3B9CF568u}, {0x823407D0, 0x2F0B0002u},
      {0x823407D4, 0x419A020Cu}, {0x823407D8, 0x2F0B0003u}, {0x823409A0, 0x616BF594u}, {0x823409B4, 0x994B0170u},
      {0x823409D4, 0x39600004u}, {0x823409D8, 0x917C0000u}, {0x82340A1C, 0x38600046u},
      {0x82340A34, bl_word(0x82340A34, 0x82250AD8)}, {0x82340FE0, 0x2B0B0005u}, {0x82340FE4, 0x419804B0u},
      {0x82341498, 0x3BDEF568u}, {0x823414A0, 0x2B0B0001u}, {0x823414A4, 0x41980098u}, {0x823414A8, 0x419A004Cu},
      {0x823414AC, 0x2B0B0004u}, {0x823414B0, 0x409A0ABCu}, {0x823415A4, 0x38800001u},
      {0x823415B0, bl_word(0x823415B0, kFnSetAnim)}, {0x82341640, 0x39600001u}, {0x82341644, 0x917E0000u},
      {0x82341500, 0x816B0014u}, {0x82341504, 0x2F0B00BBu}, {0x8234151C, 0x913E0000u}, {0x823414BC, 0x8963004Au},
      {0x823414E0, 0x39600001u}, {0x823414E8, 0x91750000u}, {0x823414EC, 0x915E0000u}, {0x82341F00, 0x39400004u},
      {0x82341F08, 0xD3F90000u}, {0x823418C4, 0x3B39F56Cu}, {0x82341DD0, 0xC3FCF4FCu}}},
    // Harpy, the feathers: vt+108 sub_822D3090 fires three in state 5 on its request byte +0xF3DD (sub_824D6D88). Its
    // think's state 5 runs sub-state +0xF3A8: its approach, its wind-up, 3 sets the request (0x822D3950), 4 back to
    // state 2 (0x822D393C); state 2 enters 5 with sub 0 (0x822D4D44..0x822D4D4C). Mode 1: the request cleared, sub 0,
    // state 5, from 2 (not from its wander, state 1, before it has noticed a player)
    // Attack 2, its throw: state 2's pick (0x822D4CE8..0x822D4D18: a roll, then its carrying byte +0xF3D8 set) enters 4
    // with sub 0; state 4 approaches, winds up and spins, sub 4 sets the request +0xF3DE (0x822D3E18), vt+108 makes the
    // load on it (alloc 0x822D34E8, sub_82481D60) and clears +0xF3D8 (0x822D357C), sub 5 puts state 2 back. Mode 1: the
    // request cleared, sub 0, state 4, from 2, only while carrying (need +0xF3D8 set: start only, not tracked)
    {"harpy", 0x822D3090, 2,
     {{.kind = ASTATE, .modes = M1, .state_off = 0xF3A4, .atk_state = 5, .busy = B(5), .idle = B(2),
       .w = {{W8(0xF3DD, 0), W32(0xF3A8, 0), W32(0xF3A4, 5)}}},
      {.kind = ASTATE, .modes = M1, .state_off = 0xF3A4, .atk_state = 4, .busy = B(4), .idle = B(2),
       .need_off = 0xF3D8, .need_size = 1, .need_ne = true, .need_val = 0,
       .w = {{W8(0xF3DE, 0), W32(0xF3A8, 0), W32(0xF3A4, 4)}}, .frames = 360}},
     {{0x822D30AC, 0x616BF3A4u}, {0x822D30BC, 0x2B0B0005u}, {0x822D30C8, 0x396BF3DDu}, {0x822D30E0, 0x9BCB0000u},
      {0x822D3290, bl_word(0x822D3290, kFnAlloc)}, {0x822D32B4, bl_word(0x822D32B4, 0x824D6D88)},
      {0x822D35BC, 0x3A73F3A4u}, {0x822D38DC, 0x3BBDF3A8u}, {0x822D3950, 0x616BF3DDu}, {0x822D395C, 0x7D5F59AEu},
      {0x822D46CC, 0x3A94F3A8u}, {0x822D4D44, 0x39600005u}, {0x822D4D48, 0x91730000u}, {0x822D4D4C, 0x92B40000u},
      {0x822D393C, 0x91330000u},
      // (attack 2, its throw: vt+108's state-4 branch, its request +0xF3DE, the load's allocation and registration, the
      // carrying flag it clears; the think's state 4 dispatch and sub-states, sub 0's anim 3, sub 4's request, sub 5's
      // return; state 2's pick of 4 with its carrying test)
      {0x822D30B4, 0x2B0B0004u}, {0x822D30B8, 0x419A0210u}, {0x822D32CC, 0x396BF3DEu}, {0x822D32D0, 0x894B0000u},
      {0x822D32E4, 0x9BCB0000u}, {0x822D34E8, bl_word(0x822D34E8, kFnAlloc)},
      {0x822D3508, bl_word(0x822D3508, 0x82481D60)}, {0x822D3578, 0x614BF3D8u}, {0x822D357C, 0x7FDD59AEu},
      {0x822D35DC, 0x2B0B0005u}, {0x822D35E0, 0x419806DCu}, {0x822D3CC0, 0x3B9CF3A8u}, {0x822D3CC8, 0x2B0B0001u},
      {0x822D3CCC, 0x419803BCu}, {0x822D40B8, 0x38800003u}, {0x822D40CC, bl_word(0x822D40CC, kFnSetAnim)},
      {0x822D3E18, 0x616BF3DEu}, {0x822D3E30, 0x7D3F59AEu}, {0x822D3D2C, 0x39600002u}, {0x822D3D38, 0x91730000u},
      {0x822D4CB0, 0x616BF3D8u}, {0x822D4CE8, 0x2F030001u}, {0x822D4CF0, 0x7D7F58AEu}, {0x822D4CF8, 0x41820054u},
      {0x822D4D18, 0x39600004u}}},
    // Amalaric Sniper: vt+108 sub_822ED590 fires in state 8 when +0xF7E4 is 0, its once-flag +0xF825 is clear and its
    // first sprite's frame is past 0x34 (0x1A8 bytes, sub_82497A20). Its think's state 5 (its aim) enters 8: anim 2
    // (loop), its stand timer +0xF7F0 0.0, the timer +0xF7EC 0.0, +0xF7E4 0, state 8 (0x822EFB20..0x822EFB40); state 8
    // ends in 5 (0x822F057C); neither writes its velocity (it hovers without collision). Mode 1: anim 2, the flag clear,
    // those stores, from 5, standing still meanwhile (no airborne refusal: it has no collision, it hovers)
    // Attack 2, its special: state 5's pick of 9 (0x822EF9BC..0x822EFA24, a cycle end, a roll and a range test) stores
    // +0xF7F0 / +0xF7EC 0.0, +0xF7E4 0, state 9, its direction +0xF7C8 / +0xF7CC zero; state 9's sub 0 tips 5 frames,
    // sub 1 plays anim 5 and vt+108 makes its 16 shots (sub_822F0FC0), sub 4 waits 60 frames and puts state 5 back
    // (0x822F0710..0x822F0720). Mode 1: those stores, from 5, standing still meanwhile
    {"amala", 0x822ED590, 2,
     {{.kind = ASTATE, .modes = M1, .state_off = 0xF3A4, .atk_state = 8, .busy = B(8), .idle = B(5), .anim = {2, -1},
       .loop = {1, 0}, .w = {{W8(0xF825, 0), W32(0xF7F0, 0), W32(0xF7EC, 0), W32(0xF7E4, 0), W32(0xF3A4, 8)}},
       .still = true},
      {.kind = ASTATE, .modes = M1, .state_off = 0xF3A4, .atk_state = 9, .busy = B(9), .idle = B(5),
       .w = {{W32(0xF7F0, 0), W32(0xF7EC, 0), W32(0xF7E4, 0), W32(0xF3A4, 9), W32(0xF7C8, 0), W32(0xF7CC, 0)}},
       .still = true}},
     {{0x822ED5D4, 0x614AF3A4u}, {0x822ED5F0, 0x2B0B0008u}, {0x822ED5F4, 0x814A0014u}, {0x822EDFFC, 0x616BF7E4u},
      {0x822EE010, 0x396BF825u}, {0x822EE020, 0x2F0A0034u}, {0x822EE028, 0x9A4B0000u}, {0x822EE0F8, 0x388001A8u},
      {0x822EE118, bl_word(0x822EE118, kFnAlloc)}, {0x822EE134, bl_word(0x822EE134, 0x82497A20)},
      {0x822EE260, 0x3A94F3A4u}, {0x822EF698, 0x617CF7E4u}, {0x822EF69C, 0x615BF7ECu}, {0x822EFB20, 0x38A00001u},
      {0x822EFB24, 0x38800002u}, {0x822EFB2C, bl_word(0x822EFB2C, kFnSetAnim)}, {0x822EFB30, 0x39600008u},
      {0x822EFB38, 0x7FFFDD2Eu}, {0x822EFB3C, 0x7EDFE12Eu}, {0x822EFB40, 0x91740000u}, {0x822F057C, 0x91740000u},
      {0x822EF978, 0x3BDEF7F0u}, {0x822EF998, 0x3BDEF7F0u}, {0x822EFB34, 0xD3FE0000u},
      // (its wait: state 8's sub-state +0xF7E4, 0 on anim 2's cycle end 0x822F0644, 1 on its timer)
      {0x822F053C, 0x3BBDF7E4u}, {0x822F0544, 0x2B0B0001u}, {0x822F0644, 0x8963004Au},
      // (attack 2, its special: vt+108's state-9 branch and sub tests, sub 1's 16 shots (sub_822F0FC0: 0x1A8,
      // sub_82497A20); the think's jump table (state 9's entry), state 9's sub tests, sub 1's anim 5, sub 4's return;
      // state 5's pick of 9 (its cycle-end and roll), its stores and their registers)
      {0x822ED5FC, 0x2B0B0009u}, {0x822ED600, 0x409A0B38u}, {0x822ED608, 0x3AD6F7E4u}, {0x822ED610, 0x2F0B0001u},
      {0x822ED614, 0x419A0924u}, {0x822EE268, 0x2B0B000Cu}, {0x822EE278, 0x398CF470u}, {0x822EE284, 0x398CE298u},
      {0x821DF480, 0x22A023F8u},
      {0x822EDFE4, bl_word(0x822EDFE4, 0x822F0FC0)}, {0x822EDFEC, 0x2F1D0010u}, {0x822F10B4, 0x388001A8u},
      {0x822F10D0, bl_word(0x822F10D0, kFnAlloc)}, {0x822F10EC, bl_word(0x822F10EC, 0x82497A20)},
      {0x822F0694, 0x3B5AF7E4u}, {0x822F069C, 0x2B0B0001u}, {0x822F06A0, 0x41980188u}, {0x822F06A4, 0x419A0084u},
      {0x822F06A8, 0x2B0B0004u}, {0x822F06AC, 0x409A0864u}, {0x822F0754, 0x38800005u},
      {0x822F075C, bl_word(0x822F075C, kFnSetAnim)}, {0x822F0710, 0x39600005u}, {0x822F071C, 0x91740000u},
      {0x822F0720, 0x915A0000u}, {0x822EF9BC, 0x896B004Au}, {0x822EF9C8, 0x3880003Cu}, {0x822EFA0C, 0x39600009u},
      {0x822EFA10, 0xD3FE0000u}, {0x822EFA14, 0x7FFFDD2Eu}, {0x822EFA18, 0x7EDFE12Eu}, {0x822EFA1C, 0x91740000u},
      {0x822EFA20, 0xE9791880u}, {0x822EFA24, 0xF97D0000u}, {0x822EF83C, 0x3BBDF7C8u}, {0x822EF914, 0x3F208293u},
      {0x822EF56C, 0xC3F5F8ECu}, {0x822EF520, 0x3AC00000u}}},
    // Moldy Corpse, the gas: vt+108 sub_8232EBD0 fires in state 6 on its request byte +0xF4FC (0x1AC bytes,
    // sub_824DAC28). Its think's state 6 runs sub-state +0xF4D8: 0 anim 7, 1 to frame 10, 2 sets the request
    // (0x8232F658), 3 back to state 4 (0x8232F640); its walk (state 4) enters 6 with its timers +0xF4E4 / +0xF4E0 0.0
    // and sub 0 (0x8232F470..0x8232F480). Mode 1: the request cleared, those timers, sub 0, state 6, from 4
    {"matan0", 0x8232EBD0, 1,
     {{.kind = ASTATE, .modes = M1, .state_off = 0xF3A4, .atk_state = 6, .busy = B(6), .idle = B(4),
       .w = {{W8(0xF4FC, 0), W32(0xF4E4, 0), W32(0xF4E0, 0), W32(0xF4D8, 0), W32(0xF3A4, 6)}}, .ground = true}},
     {{0x8232EBE4, 0x616BF3A4u}, {0x8232EBEC, 0x2B0B0006u}, {0x8232EBF8, 0x396BF4FCu}, {0x8232EC10, 0x994B0000u},
      {0x8232ECD0, 0x388001ACu}, {0x8232ED44, bl_word(0x8232ED44, kFnAlloc)}, {0x8232ED60, bl_word(0x8232ED60, 0x824DAC28)},
      {0x8232EDF0, 0x3AF7F3A4u}, {0x8232F18C, 0x3B39F4D8u}, {0x8232F470, 0x39600006u}, {0x8232F47C, 0x92B90000u},
      {0x8232F480, 0x91770000u}, {0x8232F5F0, 0x3BDEF4D8u}, {0x8232F6A0, 0x38800007u}, {0x8232F658, 0x616BF4FCu},
      {0x8232F664, 0x7D5F59AEu}, {0x8232F640, 0x91370000u}, {0x8232F1F0, 0x3BBDF4E0u}, {0x8232F204, 0x3BBDF4E0u},
      {0x8232F394, 0x615EF4E4u}, {0x8232F474, 0xD3FE0000u}, {0x8232F478, 0xD3FD0000u},
      // (its waits: sub 1 on frame 10 of anim 7, 0x8232F678; sub 3 on its cycle end, 0x8232F618; 0 / 2 wait on nothing)
      {0x8232F604, 0x2B0B0003u}, {0x8232F618, 0x896B004Au}, {0x8232F678, 0x816B0014u}, {0x8232F67C, 0x2F0B000Au}}},
    // Imp: vt+108 sub_8232A8E8 fires in its state +0xF3B0 7 on its request byte +0xF44F (0x1BC bytes, sub_824DE900).
    // Its own picker sub_8232D668 (from state 4 once its timer +0xF41C passes, 0x8232BD84, which it zeroes after,
    // 0x8232BD88) writes state 5, 6 or 7 with its sub-state (+0xF3B4 / +0xF3B8 / +0xF3BC) 0 (0x8232D6DC..0x8232D734);
    // state 7 sets the request on its timer (0x8232D188 / 0x8232D1A8). docs/research/ai_copies/imp.md has the three
    // attacks: 1 its shot (state 7), 2 its swoop (5), 3 its grab (6; the catch is decided in vt+108, which runs in both
    // modes). Mode 1: the picker's writes (for the shot the request cleared too) and its timer, from 4. Mode 2 (only
    // its AI): the same writes and its target handle +0xF448 from the nearest player's +0x2C (as its states 1 / 2 set
    // it, 0x8232B600 / 0x8232B608: they never run in mode 2); its own think then runs the attack (AttackOwn::run) until
    // the attack's last sub-state sets state 4 itself
    {"imp", 0x8232A8E8, 3,
     {{.kind = ASTATE, .modes = M1 | M2, .state_off = 0xF3B0, .atk_state = 7, .busy = B(7), .idle = B(4),
       .w = {{W8(0xF44F, 0), W32(0xF41C, 0), W32(0xF3BC, 0), W32(0xF3B0, 7)},
             {W8(0xF44F, 0), AW{0xF448, hodexe::kAtkCopy, 0x2C}, W32(0xF41C, 0), W32(0xF3BC, 0), W32(0xF3B0, 7)}},
       .run = B(7)},
      {.kind = ASTATE, .modes = M1 | M2, .state_off = 0xF3B0, .atk_state = 5, .busy = B(5), .idle = B(4),
       .w = {{W32(0xF41C, 0), W32(0xF3B4, 0), W32(0xF3B0, 5)},
             {AW{0xF448, hodexe::kAtkCopy, 0x2C}, W32(0xF41C, 0), W32(0xF3B4, 0), W32(0xF3B0, 5)}},
       .run = B(5)},
      {.kind = ASTATE, .modes = M1 | M2, .state_off = 0xF3B0, .atk_state = 6, .busy = B(6), .idle = B(4),
       .w = {{W32(0xF41C, 0), W32(0xF3B8, 0), W32(0xF3B0, 6)},
             {AW{0xF448, hodexe::kAtkCopy, 0x2C}, W32(0xF41C, 0), W32(0xF3B8, 0), W32(0xF3B0, 6)}},
       .run = B(6), .frames = 720}},
     {{0x8232A904, 0x3AB5F3B0u}, {0x8232A920, 0x2F0B0007u}, {0x8232A92C, 0x396BF44Fu}, {0x8232A940, 0x9B8B0000u},
      {0x8232AA14, 0x388001BCu}, {0x8232AB08, bl_word(0x8232AB08, kFnAlloc)}, {0x8232AB48, bl_word(0x8232AB48, 0x824DE900)},
      {0x8232B1E0, 0x3B39F3B0u}, {0x8232BD84, bl_word(0x8232BD84, 0x8232D668)}, {0x8232D71C, 0x39200007u},
      {0x8232D720, 0x614AF3BCu}, {0x8232D72C, 0x616BF3B0u}, {0x8232D730, 0x7D1F512Eu}, {0x8232D734, 0x7D3F592Eu},
      {0x8232D188, 0x6147F44Fu}, {0x8232D1A8, 0x7E5F39AEu}, {0x8232B9EC, 0x3BDEF41Cu}, {0x8232BD88, 0xD2BE0000u},
      // (the picker's states 5 / 6 and their sub-states; the target handle its states 1 / 2 copy, at its preamble's
      // r27 = obj + 0xF448)
      {0x8232D6DC, 0x39200005u}, {0x8232D6E0, 0x614AF3B4u}, {0x8232D6FC, 0x39200006u}, {0x8232D700, 0x614AF3B8u},
      {0x8232B1E4, 0x617EF448u}, {0x8232B600, 0x815F002Cu}, {0x8232B608, 0x915B0000u}}},
    // Fire Demon: its state is the function in +0xF430 (entry byte +0xF434, timer +0xF3BC). vt+108 sub_8231C830 makes
    // its attack object on +0xF45C (0x19C bytes, sub_824CA6A0), set by its own attack state 0x8231F210. Its pick
    // sub_8231F9A0 (from its hover 0x8231E1B8) stores fn, 1, 0.0: close in 0x8231EE40 (-> F0B0 -> F210 -> F380 ->
    // F508 -> hover) or dive 0x8231E478 (-> E7B8 -> E8F0 -> EB50 -> hover). Mode 1: the pick's stores, only while it
    // hovers with hover's entry done (+0xF434 0); tracked until it hovers again
    {"frdm", 0x8231C830, 2,
     {{.kind = AENTER, .modes = M1, .gate_off = 0xF430, .gate_size = 4, .gate_closed = 0x8231E1B8u,
       .need_off = 0xF434, .need_size = 1, .need_val = 0,
       .w = {{W32(0xF430, 0x8231EE40u), W8(0xF434, 1), W32(0xF3BC, 0)}}},
      {.kind = AENTER, .modes = M1, .gate_off = 0xF430, .gate_size = 4, .gate_closed = 0x8231E1B8u,
       .need_off = 0xF434, .need_size = 1, .need_val = 0,
       .w = {{W32(0xF430, 0x8231E478u), W8(0xF434, 1), W32(0xF3BC, 0)}}}},
     {{0x8231C85C, 0x3929F45Cu}, {0x8231C870, 0x89090000u}, {0x8231C8D8, 0x9B490000u}, {0x8231C980, 0x3880019Cu},
      {0x8231C99C, bl_word(0x8231C99C, kFnAlloc)}, {0x8231C9FC, bl_word(0x8231C9FC, 0x824CA6A0)},
      {0x8231CD40, 0x3BBDF430u}, {0x8231CF58, 0x817D0000u},
      {0x8231E45C, bl_word(0x8231E45C, 0x8231F9A0)}, {0x8231F9F4, 0x396BF430u},
      {0x8231FA00, 0x3D408232u}, {0x8231FA04, 0x394AE478u}, {0x8231FA10, 0x3CE08232u}, {0x8231FA14, 0x38E7E478u},
      {0x8231FA20, 0x394AEE40u}, {0x8231FA2C, 0x3CE08232u}, {0x8231FA30, 0x38E7EE40u}, {0x8231FA38, 0x90EB0000u},
      {0x8231FA44, 0x6129F434u}, {0x8231FA48, 0x614AF3BCu}, {0x8231FA4C, 0x38C00001u}, {0x8231FA50, 0xC00830C4u},
      {0x8231FA54, 0x7CDF49AEu}, {0x8231FA58, 0x7C1F552Eu},
      // (the entry bytes: hover's and close in's; the chain to the attack's request and back to hover)
      {0x8231E1D8, 0x3BBDF434u}, {0x8231E1EC, 0x88FD0000u}, {0x8231EE60, 0x3B5AF434u}, {0x8231EE74, 0x88FA0000u},
      {0x8231EF18, 0x9BBA0000u}, {0x8231F06C, 0x394AF0B0u}, {0x8231F1C8, 0x3929F210u}, {0x8231F24C, 0x6124F45Cu},
      {0x8231F284, 0x7CE321AEu}, {0x8231F340, 0x38C6F380u}, {0x8231F630, 0x3CE08232u}, {0x8231F640, 0x3967E1B8u},
      {0x8231F648, 0x91690000u},
      // (the dive's chain back to hover)
      {0x8231E508, 0x394AE7B8u}, {0x8231E528, 0x3908E7B8u}, {0x8231EE00, 0x394AE1B8u}, {0x8231EE1C, 0x3929E1B8u}}},
    // Sea Demon: as the Fire Demon (+0xF430 / +0xF434 / +0xF3BC). vt+108 sub_8234D9F0 builds its jointed strike body on
    // +0xF45C (0x150C bytes, sub_82503558), set by its own strike state 0x823507E8. Its pick sub_82351028 (from its
    // hover 0x8234F7C0): strike 0x823503F0 (-> 688 -> 7E8 -> 958 -> AC0 -> hover). Mode 1: the pick's stores, only
    // while it hovers with hover's entry done (its dive 0x8234FA68 is left to its own code)
    {"sedm", 0x8234D9F0, 1,
     {{.kind = AENTER, .modes = M1, .gate_off = 0xF430, .gate_size = 4, .gate_closed = 0x8234F7C0u,
       .need_off = 0xF434, .need_size = 1, .need_val = 0,
       .w = {{W32(0xF430, 0x823503F0u), W8(0xF434, 1), W32(0xF3BC, 0)}}}},
     {{0x8234DA1C, 0x3908F45Cu}, {0x8234DA30, 0x88A80000u}, {0x8234DAAC, 0x9AC80000u}, {0x8234DB70, 0x3880150Cu},
      {0x8234DB8C, bl_word(0x8234DB8C, kFnAlloc)}, {0x8234DBA8, bl_word(0x8234DBA8, 0x82503558)},
      {0x8234E210, 0x3BBDF430u}, {0x8234E428, 0x817D0000u},
      {0x8234FA48, bl_word(0x8234FA48, 0x82351028)}, {0x8235107C, 0x396BF430u},
      {0x823510A4, 0x3D408235u}, {0x823510B4, 0x3CE08235u}, {0x823510B8, 0x38E703F0u}, {0x823510C0, 0x90EB0000u},
      {0x823510CC, 0x6129F434u}, {0x823510D0, 0x614AF3BCu}, {0x823510D4, 0x38C00001u}, {0x823510D8, 0xC00830C4u},
      {0x823510DC, 0x7CDF49AEu}, {0x823510E0, 0x7C1F552Eu},
      {0x8234F7E0, 0x3BBDF434u}, {0x8234F7F4, 0x88FD0000u}, {0x82350410, 0x3B5AF434u}, {0x82350424, 0x897A0000u},
      {0x823504C8, 0x9B9A0000u}, {0x82350824, 0x6124F45Cu}, {0x8235085C, 0x7CE321AEu},
      {0x82350BE8, 0x3CE08235u}, {0x82350BF8, 0x3967F7C0u}, {0x82350C00, 0x91690000u}}},
    // Succubus, her leap and bite: her state is the function in +0xF3A8, its sub-state +0xF3AC. Her approach's roll
    // sub_8234BA28 stores +0xF3AC 0 and +0xF3A8 = the leap 0x823498B8 (its sub 0 plays anim 4); its lunge's touch sets
    // the bite 0x82349DA8, during which her vt+108 sub_82347AA8 holds the player (sub_82449328) and lets go whenever her
    // state is no longer the bite (sub_824493F0). Mode 1: the roll's stores, from her walk 0x82348B10, turned to her
    // target first, not in the air; tracked until she walks again
    {"sakyu", 0x82347AA8, 1,
     {{.kind = AENTER, .modes = M1, .gate_off = 0xF3A8, .gate_size = 4, .gate_closed = 0x82348B10u,
       .w = {{W32(0xF3AC, 0), W32(0xF3A8, 0x823498B8u)}}, .ground = true, .face = true}},
     {{0x82348258, 0x616BF3A8u}, {0x8234825C, 0x7D7F582Eu},
      {0x82348DD8, bl_word(0x82348DD8, 0x8234BA28)}, {0x8234BB00, 0x3D208235u}, {0x8234BB04, 0x392998B8u},
      {0x8234BB10, 0x614AF3ACu}, {0x8234BB14, 0x616BF3A8u}, {0x8234BB18, 0x39000000u}, {0x8234BB1C, 0x7D1F512Eu},
      {0x8234BB20, 0x7D3F592Eu},
      // (the leap: its sub-state, sub 0's anim 4, its return to walk, the bite)
      {0x823498D8, 0x3B7BF3ACu}, {0x823498DC, 0x817B0000u}, {0x82349D48, 0x38800004u},
      {0x82349D54, bl_word(0x82349D54, kFnSetAnim)}, {0x82349D90, 0x917B0000u}, {0x82349968, 0x3D408235u},
      {0x82349970, 0x616BF3A8u}, {0x82349974, 0x394A8B10u}, {0x82349978, 0x7D5F592Eu}, {0x82349AC0, 0x3D208235u},
      {0x82349AC4, 0x39299DA8u}, {0x82349AD0, 0x7D3F592Eu}, {0x82349AD4, 0x93DB0000u},
      // (vt+108's hold and its let-go; the bite's returns to walk)
      {0x82347B64, 0x615FF418u}, {0x82347BE8, 0x3D408235u}, {0x82347BEC, 0x616BF3A8u}, {0x82347BF0, 0x394A9DA8u},
      {0x82347BF8, 0x7F0B5040u}, {0x82347FDC, bl_word(0x82347FDC, 0x82449328)},
      {0x82348014, bl_word(0x82348014, 0x824493F0)}, {0x82349E48, 0x396A8B10u}, {0x8234A2CC, 0x3D408235u},
      {0x8234A2D4, 0x394A8B10u}}},
    // Gurkha Master: its state is the function in +0xF3C8, set by sub_82364788 (fn, its timer +0xF3B4 0.0, entry byte
    // +0xF3CC 1; then its blade re-attached when detached, never so in rest: every way into rest passes that setter).
    // Its decide (from rest) passes attack A 0x823651A8 (model animation 4) or B 0x82365880 (5); both end in rest
    // through the setter. Mode 1: the setter's three stores, only while it rests 0x82364CF0, on the ground; tracked
    // until it rests again. It has no sprite (no_sprite)
    {"troop", 0x82364338, 2,
     {{.kind = AENTER, .modes = M1, .gate_off = 0xF3C8, .gate_size = 4, .gate_closed = 0x82364CF0u,
       .w = {{W32(0xF3C8, 0x823651A8u), W32(0xF3B4, 0), W8(0xF3CC, 1)}}, .ground = true, .no_sprite = true},
      {.kind = AENTER, .modes = M1, .gate_off = 0xF3C8, .gate_size = 4, .gate_closed = 0x82364CF0u,
       .w = {{W32(0xF3C8, 0x82365880u), W32(0xF3B4, 0), W8(0xF3CC, 1)}}, .ground = true, .no_sprite = true}},
     {{0x82364518, 0x616BF3C8u}, {0x8236451C, 0x7D7F582Eu},
      // (the setter, whole: its compare, its three stores, the dying return, the blade test and its tail call)
      {0x8236478C, 0x396BF3C8u}, {0x82364794, 0x7F0A2040u}, {0x82364798, 0x4D9A0020u}, {0x823647A0, 0x908B0000u},
      {0x823647B0, 0x614AF3B4u}, {0x823647B4, 0x6108F3CCu}, {0x823647B8, 0x38E00001u}, {0x823647C0, 0xC00B30C4u},
      {0x823647C4, 0x7C03552Eu}, {0x823647C8, 0x7CE341AEu}, {0x823647CC, 0x4C820020u}, {0x823647E4, 0x816300CCu},
      {0x823647E8, 0x816B0060u}, {0x823647F4, 0x816B0000u}, {0x823647F8, 0x556B0739u}, {0x82364800, 0x4806AE38u},
      // (decide's attacks and its setter call; rest's call of decide)
      {0x82364B88, 0x3D608236u}, {0x82364B8C, 0x388B5880u}, {0x82364C00, 0x3D608236u}, {0x82364C04, 0x388B51A8u},
      {0x82364C3C, 0x3D608236u}, {0x82364C40, 0x388B5880u}, {0x82364C48, bl_word(0x82364C48, 0x82364788)},
      {0x82364DB4, bl_word(0x82364DB4, 0x82364808)},
      // (A's and B's entries and model animations, their returns to rest)
      {0x823651BC, 0x3908F3CCu}, {0x823651D4, 0x88A80000u}, {0x823651DC, 0x3BC00004u}, {0x82365208, 0x93CB006Cu},
      {0x82365898, 0x3908F3CCu}, {0x823658B0, 0x88A80000u}, {0x823658B8, 0x3B600005u}, {0x823658E4, 0x936B006Cu},
      {0x82365350, 0x3D608236u}, {0x82365358, 0x388B4CF0u}, {0x8236535C, bl_word(0x8236535C, 0x82364788)},
      {0x823659B8, 0x3D608236u}, {0x823659C0, 0x388B4CF0u}, {0x823659C4, bl_word(0x823659C4, 0x82364788)}}},
    // Spittle Bone, its head-shake spit: its think calls sub_822FCD58 (0x822F9780) while its gate +0xF43C is set (set
    // only by its preamble's timer while "Spit", +0xF3B0, is on; never cleared) and its state is not 7 / 8; its sub-
    // state +0xF3A8: 0 waits +0xF444, then sub 1 and the swing time +0xF448 2.0 (0x822FCF54..0x822FCF60); vt+108
    // sub_822F7658 makes the spit at sub 1 (0x1B0 bytes, sub_8249A4C8, handle +0xF438) and holds it at its mouth in
    // sub 2; sub 3 ends it and sets sub 0, +0xF444 5.0 (0x822FCE30..0x822FCE50). Mode 1: the gate, sub 1, +0xF448 2.0,
    // from sub 0, with its Spit box on
    {"boosk", 0x822F7658, 1,
     {{.kind = ASTATE, .modes = M1, .state_off = 0xF3A8, .atk_state = 1, .busy = B(1) | B(2) | B(3), .idle = B(0),
       .need_off = 0xF3B0, .need_size = 4, .need_ne = true, .need_val = 0,
       .w = {{W8(0xF43C, 1), W32(0xF3A8, 1), W32(0xF448, 0x40000000u)}}}},
     {{0x822F766C, 0x616BF43Cu}, {0x822F7670, 0x7D6358AEu}, {0x822F7678, 0x418202E4u}, {0x822F7680, 0x616BF3A4u},
      {0x822F7688, 0x2B0B0007u}, {0x822F7694, 0x616BF3A8u}, {0x822F769C, 0x2B0B0001u}, {0x822F76A0, 0x419A0178u},
      {0x822F76A4, 0x2B0B0002u}, {0x822F76A8, 0x409A02B4u}, {0x822F781C, 0x3B9CF438u}, {0x822F7828, 0x409A0134u},
      {0x822F7888, 0x388001B0u}, {0x822F78D0, bl_word(0x822F78D0, kFnAlloc)},
      {0x822F7930, bl_word(0x822F7930, 0x8249A4C8)}, {0x822F7950, 0x917C0000u}, {0x822F7984, 0x3A73F43Cu},
      {0x822F79A8, 0x616BF3B0u}, {0x822F79B0, 0x2B0B0000u}, {0x822F79B4, 0x419A0024u}, {0x822F79D4, 0x9AB30000u},
      {0x822F9758, 0x89730000u}, {0x822F9760, 0x41820024u}, {0x822F9768, 0x2B0B0007u}, {0x822F9770, 0x2B0B0008u},
      {0x822F9780, bl_word(0x822F9780, 0x822FCD58)}, {0x822FCD80, 0x2B0B0007u}, {0x822FCD90, 0x38E7F3A8u},
      {0x822FCD9C, 0x81670000u}, {0x822FCDA0, 0x2B0B0001u}, {0x822FCDA4, 0x41980154u}, {0x822FCDA8, 0x419A0144u},
      {0x822FCDAC, 0x2B0B0003u}, {0x822FCDB0, 0x419800ACu}, {0x822FCDB4, 0x409A01ECu}, {0x822FCDBC, 0x3908F438u},
      {0x822FCE00, 0x93C80000u}, {0x822FCE30, 0x93C70000u}, {0x822FCE40, 0x614AF444u}, {0x822FCE48, 0xC00B3394u},
      {0x822FCE50, 0x7C1F552Eu}, {0x822FCEE4, 0x39600003u}, {0x822FCEEC, 0x39600002u}, {0x822FCEF0, 0x91670000u},
      {0x822FCF00, 0x396BF444u}, {0x822FCF3C, 0xC1AA3BCCu}, {0x822FCF54, 0x39400001u}, {0x822FCF58, 0x616BF448u},
      {0x822FCF5C, 0x91470000u}, {0x822FCF60, 0x7C1F5D2Eu}}},
    // Lerajie: vt+108 sub_822E3EE8 makes its arrow when its flag +0xF3E8 is set (cleared 0x822E3F14, 0x1B4 bytes,
    // sub_824F1B00, handle +0xF3E4). Its think applies its "next state" +0xF3A8 at its end (0x822E4078..0x822E4090,
    // sub_822E40B0: state = pending 0x822E4658, pending -1 0x822E4650): 3 (0x822E427C) / 5 (0x822E42D4) zero its velocity
    // and set sub +0xF3AC 0, +0xF3B0 2.0 and animation 4|6 / 8|10. sub_822E46D0's sub 0 sets the flag (0x822E4944),
    // sub 1 holds 2 s and plays the release, sub 2 waits for its first run (0x822E4790), and sub 3 waits for the arrow,
    // then pending 0 (state 3) or 4 (state 5) (0x822E471C..0x822E4780). Its rest (0) asks for 3 and its wary state (4)
    // for 5. Mode 1: next state 3 from 0 (it faces its target first, as its rest does), next state 5 from 4
    {"snip0", 0x822E3EE8, 2,
     {{.kind = AENTER, .modes = M1, .state_off = 0xF3A4, .atk_state = 3, .busy = B(3), .idle = B(0),
       .gate_off = 0xF3A8, .gate_size = 4, .gate_closed = 0xFFFFFFFFu, .w = {{W32(0xF3A8, 3)}}, .ground = true,
       .face = true},
      {.kind = AENTER, .modes = M1, .state_off = 0xF3A4, .atk_state = 5, .busy = B(5), .idle = B(4),
       .gate_off = 0xF3A8, .gate_size = 4, .gate_closed = 0xFFFFFFFFu, .w = {{W32(0xF3A8, 5)}}, .ground = true}},
     {{0x822E3EFC, 0x396BF3E8u}, {0x822E3F00, 0x894B0000u}, {0x822E3F14, 0x994B0000u}, {0x822E3F60, 0x388001B4u},
      {0x822E3F6C, bl_word(0x822E3F6C, kFnAlloc)}, {0x822E3F88, bl_word(0x822E3F88, 0x824F1B00)},
      {0x822E3FA8, 0x614AF3E4u}, {0x822E3FAC, 0x7D7F512Eu},
      {0x822E3FDC, 0x616BF3A4u}, {0x822E3FE4, 0x2B0B0001u}, {0x822E3FE8, 0x41980084u}, {0x822E3FEC, 0x2B0B0003u},
      {0x822E3FF4, 0x419A0058u}, {0x822E3FF8, 0x2B0B0005u}, {0x822E3FFC, 0x41980020u}, {0x822E4000, 0x419A004Cu},
      {0x822E4044, bl_word(0x822E4044, 0x822E4C78)}, {0x822E4054, bl_word(0x822E4054, 0x822E46D0)},
      {0x822E4074, bl_word(0x822E4074, 0x822E4990)}, {0x822E407C, 0x616BF3A8u}, {0x822E4084, 0x2F0BFFFFu},
      {0x822E4090, bl_word(0x822E4090, 0x822E40B0)},
      // (the entry: its fields, its switch's cases 3 / 5, their stores, the state and pending stores, the animation)
      {0x822E40D4, 0x3B5AF3A8u}, {0x822E40E8, 0x394AF3ACu}, {0x822E40EC, 0x396BF3B0u}, {0x822E4118, 0x60D9F3A4u},
      {0x822E4124, 0x2B090007u}, {0x822E412C, 0x7D2903A6u}, {0x822E4130, 0x2F090000u}, {0x822E413C, 0x405A0140u},
      {0x822E4144, 0x405A0190u}, {0x822E429C, 0x938A0000u}, {0x822E42A4, 0xD00B0000u}, {0x822E42A8, 0xF93F0080u},
      {0x822E42CC, 0x617D0004u}, {0x822E42FC, 0x938A0000u}, {0x822E4300, 0xD00B0000u}, {0x822E4304, 0xF93F0080u},
      {0x822E4328, 0x617D0008u}, {0x822E4650, 0x92FA0000u}, {0x822E4658, 0x7D5FC92Eu},
      {0x822E46B8, bl_word(0x822E46B8, kFnSetAnim)},
      // (the shot: its sub-state field, sub 0's flag store, sub 2's wait, sub 3's pick and pending store)
      {0x822E46E4, 0x3BBDF3ACu}, {0x822E46EC, 0x2B0B0001u}, {0x822E46F8, 0x2B0B0003u}, {0x822E46FC, 0x4198008Cu},
      {0x822E492C, 0x614AF3E8u}, {0x822E4944, 0x7D7F51AEu}, {0x822E4790, 0x896B0049u}, {0x822E4714, 0x39200004u},
      {0x822E471C, 0x394BFFFDu}, {0x822E4770, 0x396BF3A8u}, {0x822E4778, 0x2F0AFFFFu}, {0x822E4780, 0x90EB0000u}}},
    // Yorick, the kick: its walk (state 1, on the ground, 0x823578E0) picks it (0x82357914..0x82357968): +0xF428 1.0,
    // +0xF440 0.5, sub +0xF414 0, +0xF420 0.0, state 3. State 3's sub 0 (0x82357568) zeroes vx, plays anim 1 (looped)
    // and faces the player (0x82357260). Sub 1 kicks its skull at frame > 5 (0x823572CC, sub_82358960, sound 0xAA) and
    // ends at anim 1's cycle end (0x8235740C): state 1. Mode 1: the walk's stores, from 1, on the ground
    {"succ", 0x82355E58, 1,
     {{.kind = ASTATE, .modes = M1, .state_off = 0xF3A4, .atk_state = 3, .busy = B(3), .idle = B(1),
       .w = {{W32(0xF428, 0x3F800000u), W32(0xF440, 0x3F000000u), W32(0xF414, 0), W32(0xF420, 0), W32(0xF3A4, 3)}},
       .ground = true}},
     {{0x82356BE8, 0x3B39F3A4u}, {0x82356BF8, 0x2B0B0001u}, {0x82356C00, 0x419A0A28u}, {0x82356C04, 0x2B0B0003u},
      {0x82356C0C, 0x419A0688u}, {0x82356C10, 0x2B0B0005u}, {0x82356C14, 0x4198048Cu},
      // (the walk's pick: its ground test, its stores and the constants they load, its state store)
      {0x823578E0, bl_word(0x823578E0, 0x82240348)}, {0x8235762C, 0xC3D8F5C4u}, {0x82357864, 0x615BF440u},
      {0x823578F0, 0x7FDFDA14u}, {0x82357918, 0xC018F4DCu}, {0x82357924, 0x616BF428u}, {0x8235792C, 0x7C1F5D2Eu},
      {0x8235793C, 0xC018FD38u}, {0x82357944, 0xD01E0000u}, {0x82357940, 0x616BF414u}, {0x82357950, 0x7EFF592Eu},
      {0x82357948, 0x614AF420u}, {0x82357954, 0x7FDF552Eu}, {0x82357968, 0x39200003u}, {0x82357960, 0x91390000u},
      {0x82102FDC, 0x3F800000u}, {0x82103838, 0x3F000000u}, {0x821030C4, 0x00000000u},
      // (the kick: sub 0's velocity store, animation and turn; sub 1's frame test, the skull, its cycle-end wait, the
      // state 1 store)
      {0x82357298, 0x3B5AF414u}, {0x823572A0, 0x2B0B0001u}, {0x823572A4, 0x419802C4u}, {0x82357570, 0xD03F0080u},
      {0x82357580, 0x38A00001u}, {0x82357584, 0x38800001u}, {0x82357594, bl_word(0x82357594, kFnSetAnim)},
      {0x8235759C, 0x917A0000u}, {0x823575A0, 0x4BFFFCB8u}, {0x82357260, bl_word(0x82357260, kFnFaceTo)},
      {0x823572CC, 0x2F0B0005u}, {0x823573F4, bl_word(0x823573F4, 0x82358960)}, {0x8235740C, 0x896B004Au},
      {0x8235752C, 0x39600001u}, {0x82357538, 0x91790000u}}},
    // White Dragon: its watch (state 2, 0x82368C48) picks every 2 s (sub_8236BD68, 0x82368CC8): state 3 (its breath) or
    // 4 (its neck swing) (0x82368D28..0x82368D34), sub +0xF3A8 0 (0x82368D48), +0xFA70 0.0 (0x82368D54); its repeat
    // count / last pick (+0xFA6C, +0xFA68) only steer its own next pick: not written. Its breath object is made once by
    // vt+108 sub_823689C8 in state 0 (0x82368AC0, sub_8249A4C8, handle +0xFCE8). The breath's state (sub_823697A8) turns
    // it on after its 1 s aim (0x82369B10), off after 1.5 s (0x82369898), and is done. Both attacks end in state 2
    // (0x82368C10). Mode 1: those stores, from 2
    {"wdrag", 0x823689C8, 2,
     {{.kind = ASTATE, .modes = M1, .state_off = 0xF3A4, .atk_state = 3, .busy = B(3), .idle = B(2),
       .w = {{W32(0xF3A8, 0), W32(0xFA70, 0), W32(0xF3A4, 3)}}},
      {.kind = ASTATE, .modes = M1, .state_off = 0xF3A4, .atk_state = 4, .busy = B(4), .idle = B(2),
       .w = {{W32(0xF3A8, 0), W32(0xFA70, 0), W32(0xF3A4, 4)}}}},
     {{0x82368AB8, 0x616BF3A4u}, {0x82368AC0, 0x2B0B0000u}, {0x82368AC4, 0x409A0090u}, {0x82368AD4, 0x388001B0u},
      {0x82368ADC, bl_word(0x82368ADC, kFnAlloc)}, {0x82368B3C, bl_word(0x82368B3C, 0x8249A4C8)},
      {0x82368B4C, 0x616BFCE8u}, {0x82368B50, 0x7C7F592Eu},
      // (the think: its switch, states 3 / 4 and their return to 2 with +0xFA70 -1.0)
      {0x82368B7C, 0x3BBDF3A4u}, {0x82368B84, 0x2B0B0001u}, {0x82368B90, 0x2B0B0003u}, {0x82368B94, 0x419800B4u},
      {0x82368B98, 0x419A0084u}, {0x82368B9C, 0x2B0B0005u}, {0x82368BA0, 0x41980010u},
      {0x82368BCC, bl_word(0x82368BCC, 0x82369D90)}, {0x82368C38, bl_word(0x82368C38, 0x823697A8)},
      {0x82368C08, 0x39200002u}, {0x82368C10, 0x913D0000u}, {0x82368C14, 0xC00B0004u}, {0x82368D78, 0x614AFA70u},
      {0x82368D7C, 0x7C1F552Eu}, {0x82368C4C, 0x616BFCECu},
      // (the watch's pick: its stores)
      {0x82368CA8, 0x3BDEFA70u}, {0x82368CC8, bl_word(0x82368CC8, 0x8236BD68)}, {0x82368D28, 0x39600004u},
      {0x82368D30, 0x39600003u}, {0x82368D34, 0x917D0000u}, {0x82368D44, 0x616BF3A8u}, {0x82368D48, 0x7D5F592Eu},
      {0x82368D50, 0xC00B30C4u}, {0x82368D54, 0xD01E0000u}, {0x821030C4, 0x00000000u},
      // (the breath's sub-state 0 and its timer, the breath on / off; the swing's sub-state 0)
      {0x82369840, 0x3B9CF3A8u}, {0x82369848, 0x2B0B0001u}, {0x8236984C, 0x41980300u}, {0x82369D54, 0x616BFA74u},
      {0x82369D60, 0x7C3F5D2Eu}, {0x82369D78, 0x937C0000u}, {0x82369B10, 0x9B6B0170u}, {0x82369898, 0x9B6B0170u},
      {0x8236A024, 0x3B18F3A8u}, {0x8236A02C, 0x2B0B0001u}, {0x8236A030, 0x41980794u}}},
    // Disc Armor: vt+108 sub_822DAD70 makes its disc on its throw request +0xF3C4 (cleared 0x822DAD9C, 0x1EC bytes,
    // sub_824AE210, handle +0xF3C0). Its think applies its "next state" +0xF3A8 first (0x822DAE58..0x822DAE68,
    // sub_822DAEF0: velocity 0 0x822DAF94; state = request 0x822DB10C, request -1 0x822DB104); 3 (0x822DB090) sets sub
    // +0xF3AC 0, anim 2 and faces its target (0x822DB088). sub_822DB568: sub 0 sets the request at key 0x15
    // (0x822DB7C4..0x822DB7E4), sub 1 waits for the disc's return, catches it (anim 3, sound 0xC5), and sub 2 at the
    // anim's first run (0x822DB5A4) asks for 0 or 2 (0x822DB618). Its states 0 / 1 / 2 ask for 3. Mode 1: next
    // state 3, from 0 / 1 / 2
    {"disk00", 0x822DAD70, 1,
     {{.kind = AENTER, .modes = M1, .state_off = 0xF3A4, .atk_state = 3, .busy = B(3), .idle = B(0) | B(1) | B(2),
       .gate_off = 0xF3A8, .gate_size = 4, .gate_closed = 0xFFFFFFFFu, .w = {{W32(0xF3A8, 3)}}, .ground = true}},
     {{0x822DAD84, 0x396BF3C4u}, {0x822DAD88, 0x894B0000u}, {0x822DAD9C, 0x994B0000u}, {0x822DADE0, 0x388001ECu},
      {0x822DADEC, bl_word(0x822DADEC, kFnAlloc)}, {0x822DAE08, bl_word(0x822DAE08, 0x824AE210)},
      {0x822DAE28, 0x614AF3C0u}, {0x822DAE2C, 0x7D7F512Eu},
      {0x822DAE58, 0x616BF3A8u}, {0x822DAE60, 0x2F0BFFFFu}, {0x822DAE68, bl_word(0x822DAE68, 0x822DAEF0)},
      {0x822DAE78, 0x616BF3A4u}, {0x822DAE80, 0x2B0B0001u}, {0x822DAE84, 0x41980044u}, {0x822DAE88, 0x2B0B0003u},
      {0x822DAE8C, 0x4198002Cu}, {0x822DAE90, 0x419A001Cu}, {0x822DAEB0, bl_word(0x822DAEB0, 0x822DB568)},
      {0x822DAEC0, bl_word(0x822DAEC0, 0x822DB318)}, {0x822DAED0, bl_word(0x822DAED0, 0x822DB180)},
      // (the entry: its fields, its switch's case 3, its stores, the state and request stores, the animation)
      {0x822DAF08, 0x3B7BF3ACu}, {0x822DAF60, 0x3B39F3A8u}, {0x822DAF90, 0x2B0B0007u}, {0x822DAF94, 0xF95F0080u},
      {0x822DAF9C, 0x7D6903A6u}, {0x822DAFA0, 0x2F0B0000u}, {0x822DAFAC, 0x405A00E4u}, {0x822DB090, 0x935B0000u},
      {0x822DB094, 0x3BA00002u}, {0x822DB098, 0x4BFFFFECu}, {0x822DB088, bl_word(0x822DB088, 0x822DC058)},
      {0x822DB104, 0x92D90000u}, {0x822DB10C, 0x916A0000u}, {0x822DB168, bl_word(0x822DB168, kFnSetAnim)},
      // (the throw: its sub-state field, sub 0's key and request store, sub 2's wait and its request stores)
      {0x822DB580, 0x3BBDF3ACu}, {0x822DB588, 0x2B0B0001u}, {0x822DB58C, 0x41980214u}, {0x822DB594, 0x2B0B0003u},
      {0x822DB7C4, bl_word(0x822DB7C4, 0x823D4098)}, {0x822DB7CC, 0x2B0B0015u}, {0x822DB7DC, 0x614AF3C4u},
      {0x822DB7E4, 0x7D7F51AEu}, {0x822DB5A4, 0x896B0049u}, {0x822DB5D0, 0x2F0AFFFFu}, {0x822DB610, 0x2F09FFFFu},
      {0x822DB618, 0x914B0000u}}},
    // Cave Troll: its think's table (0x821DF038, base 0x822FE234): decide (3, 0x822FE6AC) picks at step 1 by distance
    // and stores state N (0x822FE8FC) and step +0xF3C8 0 (0x822FE900); each attack's step 0 faces it, stops it and plays
    // its animation itself (6 0x822FF418, 5 0x822FF1AC, 7 0x822FF90C). 6: vt+108 sub_822FDA28 makes its hit object
    // after 0.5 s (0x822FDC98, flag +0xF41C) and ends it in state 3 (0x822FDB94); 5: the leap ends at its landing
    // (0x822FEE14); 7: the flail ends at 0x822FF6BC. Mode 1: step 0, state N, from 3 once its step 0 has run (need:
    // +0xF3C8 != 0, its lists set up), on the ground
    {"cyupa", 0x822FDA28, 3,
     {{.kind = ASTATE, .modes = M1, .state_off = 0xF3A4, .atk_state = 6, .busy = B(6), .idle = B(3),
       .need_off = 0xF3C8, .need_size = 4, .need_ne = true, .need_val = 0,
       .w = {{W32(0xF3C8, 0), W32(0xF3A4, 6)}}, .ground = true},
      {.kind = ASTATE, .modes = M1, .state_off = 0xF3A4, .atk_state = 5, .busy = B(5), .idle = B(3),
       .need_off = 0xF3C8, .need_size = 4, .need_ne = true, .need_val = 0,
       .w = {{W32(0xF3C8, 0), W32(0xF3A4, 5)}}, .ground = true},
      {.kind = ASTATE, .modes = M1, .state_off = 0xF3A4, .atk_state = 7, .busy = B(7), .idle = B(3),
       .need_off = 0xF3C8, .need_size = 4, .need_ne = true, .need_val = 0,
       .w = {{W32(0xF3C8, 0), W32(0xF3A4, 7)}}, .ground = true}},
     {{0x822FE1F8, 0x3AF7F3A4u}, {0x822FE1FC, 0x6176F3C8u}, {0x822FE204, 0x2B0B000Au}, {0x822FE214, 0x398CF038u},
      {0x822FE21C, 0x3D808230u}, {0x822FE220, 0x398CE234u}, {0x821DF03C, 0x00CC0478u}, {0x821DF040, 0x07740A58u},
      {0x821DF044, 0x11801360u},
      // (decide: its step test, its picks' states and their stores, its step 0's step 1)
      {0x822FE6B4, 0x2B0B0001u}, {0x822FE6B8, 0x41980250u}, {0x822FE784, 0x39600007u}, {0x822FE798, 0x39600006u},
      {0x822FE7F0, 0x39600005u}, {0x822FE8F8, 0x39400000u}, {0x822FE8FC, 0x91770000u}, {0x822FE900, 0x915E0000u},
      {0x822FE994, 0x915E0000u}, {0x822FE99C, 0x616BF3DCu}, {0x822FE9A0, 0x7FDF5D2Eu},
      // (6: step 0's stores; vt+108's state / step tests, its hit object, its end in state 3)
      {0x822FF3B4, 0x7D7FB02Eu}, {0x822FF3BC, 0x2B0B0001u}, {0x822FF3C0, 0x41980058u}, {0x822FF558, 0xD3DF0080u},
      {0x822FF564, 0x915C0000u}, {0x822FF568, 0x38800003u}, {0x822FF56C, 0x7FDF5D2Eu}, {0x822FDA68, 0x3BBDF3A4u},
      {0x822FDA80, 0x2B0B0005u}, {0x822FDA84, 0x419A02A8u}, {0x822FDA88, 0x2B0B0006u}, {0x822FDA94, 0x3B7BF3C8u},
      {0x822FDA9C, 0x2F0B0001u}, {0x822FDAA4, 0x2F0B0002u}, {0x822FDC08, 0x610BF41Cu}, {0x822FDC90, 0x38800330u},
      {0x822FDC98, bl_word(0x822FDC98, kFnAlloc)}, {0x822FDB8C, 0x39600003u}, {0x822FDB90, 0x92FB0000u},
      {0x822FDB94, 0x917D0000u},
      // (5: step 0's stores and animation, its landing's end; vt+108's step tests and its hit object)
      {0x822FEC94, 0x2B0B0001u}, {0x822FEC98, 0x41980514u}, {0x822FF31C, 0xD3DF0080u},
      {0x822FF36C, bl_word(0x822FF36C, kFnSetAnim)}, {0x822FF3A8, 0x616BF3DCu}, {0x822FF3AC, 0x915C0000u},
      {0x822FEE0C, 0x39600003u}, {0x822FEE14, 0x91770000u}, {0x822FEE18, 0x915C0000u}, {0x822FDD30, 0x3B5AF3C8u},
      {0x822FDD38, 0x2F0B0003u}, {0x822FDD40, 0x2F0B0004u}, {0x822FE03C, 0x38800330u},
      {0x822FE044, bl_word(0x822FE044, kFnAlloc)},
      // (7: step 0's animation and step store, its end in state 3)
      {0x822FF59C, 0x2B0B0001u}, {0x822FF5A0, 0x4198036Cu}, {0x822FFA8C, 0x38800003u},
      {0x822FFA94, bl_word(0x822FFA94, kFnSetAnim)}, {0x822FFACC, 0x91590000u}, {0x822FFAD0, 0x4BFFEEC8u},
      {0x822FF6B0, 0x39400003u}, {0x822FF6BC, 0x91570000u}}},
    // Glasya Labolas, its beam: vt+108 sub_82320A40 runs state 6 (+0xF3A4) steps 3-4 (+0xF3D0): step 3 aims its beam
    // object +0xFEBC (made in its state 0, sub_824AB048) and switches it on, step 4 holds it 100/60 s (+0xF3DC += dt x 60
    // past 100.0, 0x82320B30), then anim 10, step 0, state 1 (0x82320B7C..0x82320B88). Its idle (state 1) enters 6:
    // +0xF3C8 = {+0xF3E0 (its facing, set each think 0x82320DDC), 0.0}, +0xF3DC 0.0, +0xF3D0 0, state 6
    // (0x82321304..0x82321340); state 6 step 0 zeroes vx (0x82321EF4) and plays anim 17. Mode 1: those stores, from 1
    {"grasha", 0x82320A40, 1,
     {{.kind = ASTATE, .modes = M1, .state_off = 0xF3A4, .atk_state = 6, .busy = B(6), .idle = B(1),
       .w = {{AW{0xF3C8, hodexe::kAtkCopy, 0xF3E0}, W32(0xF3CC, 0), W32(0xF3DC, 0), W32(0xF3D0, 0), W32(0xF3A4, 6)}},
       .ground = true}},
     {{0x82320A5C, 0x3B39F3A4u}, {0x82320A60, 0x615BFEBCu}, {0x82320AE8, bl_word(0x82320AE8, 0x824AB048)},
      {0x82320AFC, 0x2B0B0006u}, {0x82320B00, 0x409A0264u}, {0x82320B08, 0x3BBDF3D0u}, {0x82320B10, 0x2F0B0003u},
      {0x82320B18, 0x2F0B0004u}, {0x82320B30, 0xC1AB4464u}, {0x82320B7C, 0x39600001u}, {0x82320B84, 0x931D0000u},
      {0x82320B88, 0x91790000u}, {0x82320DD0, 0x3A94F3E0u}, {0x82320DDC, 0xD0140000u}, {0x82320DF0, 0xC3F7F824u},
      {0x82320DF8, 0x3A73F3A4u}, {0x82320E10, 0x3A400000u}, {0x821DF324, 0x0FEC14B8u}, {0x82321304, 0x39000006u},
      {0x82321308, 0x616BF3DCu}, {0x8232130C, 0x91130000u}, {0x82321310, 0x7FFF5D2Eu}, {0x82321320, 0x60E9F3C8u},
      {0x82321328, 0x614AF3D0u}, {0x82321338, 0x7E5F512Eu}, {0x82321340, 0x7D7F492Au}, {0x82321E40, 0x3BBDF3D0u},
      {0x82321E48, 0x2B0B0001u}, {0x82321EF4, 0xD3FF0080u}, {0x82321F08, 0x38800011u},
      {0x82321F14, bl_word(0x82321F14, kFnSetAnim)}, {0x82321F1C, 0x915D0000u}}},
    // The Witch: vt+108 sub_822E7EB0 fires her floor spell on request byte +0xF3F8 (0x284 bytes, sub_825061F0, at
    // +0xF3F0) and her spell on +0xF3F9 (0x1BC bytes, sub_82507830(.., 8, 20)). Her think applies a pending state
    // +0xF3A8 when not -1 (sub_822E8028: state = it, pending -1, 0x822E8870..0x822E887C). 3: her flight to a spot near the
    // player, then the cast (sub_822E8E78 sub-states +0xF3AC 6-8: anim 1, the request at its picture 19, 0x822E8FCC; back
    // to state 0 through pending 0, 0x822E8F2C); 2: her floor spell (sub_822E8C18: the floor point and request
    // 0x822E8D68, 2 s, pending 0 0x822E8C80). Her decision (state 0) writes them (0x822E8DF8 / 0x822E8E60). Mode 1: 1 /
    // 2 pending 3 / 2 from 0; 3 her cast's sub 7 where she is (+0xF3B4 1, +0xF3E8 0, sub 7, state 3, anim 1 looped, as
    // sub 6's entry and end store; sub 6's 1.4 s hold on her sprite's +0x4C is skipped)
    {"majo", 0x822E7EB0, 3,
     {{.kind = AENTER, .modes = M1, .state_off = 0xF3A4, .atk_state = 3, .busy = B(3), .idle = B(0),
       .gate_off = 0xF3A8, .gate_size = 4, .gate_closed = 0xFFFFFFFFu, .w = {{W32(0xF3A8, 3)}}, .frames = 600},
      {.kind = AENTER, .modes = M1, .state_off = 0xF3A4, .atk_state = 2, .busy = B(2), .idle = B(0),
       .gate_off = 0xF3A8, .gate_size = 4, .gate_closed = 0xFFFFFFFFu, .w = {{W32(0xF3A8, 2)}}},
      {.kind = ASTATE, .modes = M1, .state_off = 0xF3A4, .atk_state = 3, .busy = B(3), .idle = B(0),
       .gate_off = 0xF3A8, .gate_size = 4, .gate_closed = 0xFFFFFFFFu, .anim = {1, -1}, .loop = {1, 0},
       .w = {{W32(0xF3B4, 1), W32(0xF3E8, 0), W32(0xF3AC, 7), W32(0xF3A4, 3)}}}},
     {{0x822E7EC4, 0x396BF3F8u}, {0x822E7ED4, 0x894B0000u}, {0x822E7EE0, 0x9BCB0000u}, {0x822E7F00, 0x38800284u},
      {0x822E7F0C, bl_word(0x822E7F0C, kFnAlloc)}, {0x822E7F24, 0x38A5F3F0u}, {0x822E7F2C, bl_word(0x822E7F2C, 0x825061F0)},
      {0x822E7F34, 0x396BF3F9u}, {0x822E7F38, 0x894B0000u}, {0x822E7F44, 0x9BCB0000u}, {0x822E7F90, 0x388001BCu},
      {0x822E7F98, bl_word(0x822E7F98, kFnAlloc)}, {0x822E7FC4, bl_word(0x822E7FC4, 0x82507830)},
      {0x822E7FF0, 0x616BF3A8u}, {0x822E7FF8, 0x2F0BFFFFu}, {0x822E8000, bl_word(0x822E8000, 0x822E8028)},
      {0x822E8044, 0x3B18F3A8u}, {0x822E8050, 0x3BBDF3ACu}, {0x822E8074, 0x2B0B0001u}, {0x822E807C, 0x419A04A4u},
      {0x822E8080, 0x2B0B0003u}, {0x822E8084, 0x4198046Cu}, {0x822E8088, 0x419A0498u}, {0x822E8870, 0x396BF3A4u},
      {0x822E8874, 0x92F80000u}, {0x822E887C, 0x914B0000u}, {0x822E8924, 0x3BDEF3A4u}, {0x822E8944, 0x2B0B0003u},
      {0x822E894C, 0x419A0024u}, {0x822E8968, bl_word(0x822E8968, 0x822E8C18)},
      {0x822E8978, bl_word(0x822E8978, 0x822E8E78)}, {0x822E8E98, 0x3BDEF3ACu}, {0x822E8EC0, 0x611CF3B4u},
      {0x822E8EF0, 0x2F0B0007u}, {0x822E8EF4, 0x419A008Cu}, {0x822E8EF8, 0x2F0B0008u}, {0x822E8F08, 0x896B0049u},
      {0x822E8F20, 0x2F0AFFFFu}, {0x822E8F2C, 0x914B0000u}, {0x822E8F68, 0x614AF3E8u}, {0x822E8F6C, 0x39000007u},
      {0x822E8F78, 0x7D3F512Eu}, {0x822E8F7C, 0x911E0000u}, {0x822E8FA4, 0x616BF3B4u},
      {0x822E8FAC, bl_word(0x822E8FAC, 0x823D4098)}, {0x822E8FB4, 0x2B0B0013u}, {0x822E8FC4, 0x616BF3F9u},
      {0x822E8FCC, 0x7F5F59AEu}, {0x822E90E0, 0x7F5FE12Eu}, {0x822E90FC, 0x38800001u},
      {0x822E9104, bl_word(0x822E9104, kFnSetAnim)}, {0x822E8C2C, 0x3B9CF3ACu}, {0x822E8C6C, 0x396BF3A8u},
      {0x822E8C80, 0x914B0000u}, {0x822E8D54, 0x616BF3F8u}, {0x822E8D68, 0x7F7F59AEu}, {0x822E8DF8, 0x39400002u},
      {0x822E8E60, 0x39400003u}, {0x822E8E6C, 0x914B0000u}}},
    // Aliorumnas: its think's float (state +0xF470 1) starts its attack (0x823341F4..0x82334290): state 2, sub +0xF494 0,
    // the part +0xF4BC (sub_82334698: a random one of +0xF4B6..+0xF4B8 still set). State 2 (its windup) passes to 4
    // with any part left (0x823336A0..0x823336E8), 4 sends +0xF4BC's part when its byte is set (0x82332B38..) and clears
    // it (0x82332F50..), back to 1 (0x823329E4 / 0x823331C4). State 3 (its cast, sub 0 0x82333508: faces, stops, anim 1
    // on its second sprite) ends in 1 (0x8233338C); its vt+108 sub_82331BE8 makes the cast's effect (+0xF4CC 1) and
    // clears +0xF4CC every frame of state 3 (0x8233220C). Mode 1: 1-3 send part 0-2 (its byte must be set: need), from 1;
    // 4 its cast, state 3 sub 0 from 1 (its windup can't reach the cast while a part is left). The host's own start also
    // sends network message 0xF (sub_82335718): not sent here
    {"maze", 0x82331BE8, 4,
     {{.kind = ASTATE, .modes = M1, .state_off = 0xF470, .atk_state = 2, .busy = B(2) | B(4), .idle = B(1),
       .need_off = 0xF4B6, .need_size = 1, .need_ne = true, .need_val = 0,
       .w = {{W32(0xF494, 0), W32(0xF4BC, 0), W32(0xF470, 2)}}},
      {.kind = ASTATE, .modes = M1, .state_off = 0xF470, .atk_state = 2, .busy = B(2) | B(4), .idle = B(1),
       .need_off = 0xF4B7, .need_size = 1, .need_ne = true, .need_val = 0,
       .w = {{W32(0xF494, 0), W32(0xF4BC, 1), W32(0xF470, 2)}}},
      {.kind = ASTATE, .modes = M1, .state_off = 0xF470, .atk_state = 2, .busy = B(2) | B(4), .idle = B(1),
       .need_off = 0xF4B8, .need_size = 1, .need_ne = true, .need_val = 0,
       .w = {{W32(0xF494, 0), W32(0xF4BC, 2), W32(0xF470, 2)}}},
      {.kind = ASTATE, .modes = M1, .state_off = 0xF470, .atk_state = 3, .busy = B(3), .idle = B(1),
       .w = {{W32(0xF494, 0), W32(0xF470, 3)}}}},
     {{0x82332484, 0x3A800000u}, {0x82332548, 0x3A600001u}, {0x8233260C, 0x3EFF0001u}, {0x82332610, 0x3AF7F470u},
      {0x82332618, 0x2B0B0001u}, {0x82332620, 0x419A15F0u}, {0x82332624, 0x2B0B0003u}, {0x82332628, 0x41980FE0u},
      {0x8233262C, 0x419A0D28u}, {0x82332630, 0x2B0B0005u}, {0x82332634, 0x41980338u}, {0x823341F8, 0x39400002u},
      {0x823341FC, 0x616BF494u}, {0x82334200, 0x91570000u}, {0x82334208, 0x7E9F592Eu},
      {0x8233420C, bl_word(0x8233420C, 0x82334698)}, {0x82334218, 0x616BF4BCu}, {0x82334224, 0x7D5F592Eu},
      {0x82334270, 0x39400002u}, {0x82334274, 0x616BF494u}, {0x82334278, 0x91570000u}, {0x82334280, 0x7E9F592Eu},
      {0x8233428C, 0x616BF4BCu}, {0x82334290, 0x7C7F592Eu}, {0x8233360C, 0x3B9CF494u}, {0x823336A4, 0x616BF4B6u},
      {0x823336B8, 0x616BF4B7u}, {0x823336CC, 0x616BF4B8u}, {0x823336DC, 0x91570000u}, {0x823336E4, 0x39600004u},
      {0x823336E8, 0x91770000u}, {0x82332970, 0x3AB5F494u}, {0x82332B28, 0x616BF4BCu}, {0x82332F44, 0x614BF4BCu},
      {0x82332F64, 0x7E9F51AEu}, {0x82332F78, 0x7E9F51AEu}, {0x82332F8C, 0x7E9F59AEu}, {0x823329E4, 0x92770000u},
      {0x823331C4, 0x92770000u}, {0x82333358, 0x3B7BF494u}, {0x82333518, 0x7FBF5D2Eu},
      {0x823335D0, bl_word(0x823335D0, kFnFaceTo)}, {0x82333600, 0x927B0000u}, {0x823333F4, 0x929B0000u},
      {0x8233338C, 0x92770000u}, {0x82331C08, 0x616BF470u}, {0x82331C10, 0x2B0B0003u}, {0x82332098, 0x3BBDF4CCu},
      {0x8233220C, 0x935D0000u}}},
    // The Minotaur: its walk (state +0xF3A4 2) faces its target (0x823380A4) and on walk frames 5-20 with +0xF404 clear
    // picks one of five (0x82338140..0x82338364): state 3-7, +0xF404 1, its walk speed +0xF3F0 0.0, sub +0xF3E8 0, timer
    // +0xF3F4 0.0; each attack's sub 0 zeroes vx and plays its animation, each ends in 2 itself (0x82338898, 0x82339018,
    // vt+108 0x823373F4). vt+108 sub_82337340 fires state 5's shots on its request byte +0xF409 (0x1B4 bytes,
    // sub_824EE250, six) and runs state 6's object +0xF40C (subs 1-3). Mode 1: 1 its leap (3), 2 its thrust (4), 3 its
    // volley (5, on the ground as its pick), 4 its breath (6), from 2, turned to its target first (state 7, its short
    // melee, is left out)
    {"minoHD", 0x82337340, 4,
     {{.kind = ASTATE, .modes = M1, .state_off = 0xF3A4, .atk_state = 3, .busy = B(3), .idle = B(2),
       .w = {{W8(0xF404, 1), W32(0xF3F0, 0), W32(0xF3E8, 0), W32(0xF3F4, 0), W32(0xF3A4, 3)}}, .face = true},
      {.kind = ASTATE, .modes = M1, .state_off = 0xF3A4, .atk_state = 4, .busy = B(4), .idle = B(2),
       .w = {{W8(0xF404, 1), W32(0xF3F0, 0), W32(0xF3E8, 0), W32(0xF3F4, 0), W32(0xF3A4, 4)}}, .face = true},
      {.kind = ASTATE, .modes = M1, .state_off = 0xF3A4, .atk_state = 5, .busy = B(5), .idle = B(2),
       .w = {{W8(0xF404, 1), W32(0xF3F0, 0), W32(0xF3E8, 0), W32(0xF3F4, 0), W32(0xF3A4, 5)}}, .ground = true,
       .face = true},
      {.kind = ASTATE, .modes = M1, .state_off = 0xF3A4, .atk_state = 6, .busy = B(6), .idle = B(2),
       .w = {{W8(0xF404, 1), W32(0xF3F0, 0), W32(0xF3E8, 0), W32(0xF3F4, 0), W32(0xF3A4, 6)}}, .face = true}},
     {{0x82337360, 0x3BDEF3A4u}, {0x82337370, 0x2B0B0005u}, {0x82337378, 0x2B0B0006u}, {0x82337384, 0x3B5AF3E8u},
      {0x823373E8, 0x39400002u}, {0x823373F4, 0x915E0000u}, {0x82337710, 0x394AF409u}, {0x82337714, 0x896A0000u},
      {0x8233772C, 0x9B8A0000u}, {0x82337774, 0x388001B4u}, {0x8233777C, bl_word(0x8233777C, kFnAlloc)},
      {0x823377F8, bl_word(0x823377F8, 0x824EE250)}, {0x82337B4C, 0x3A52F3A4u}, {0x82337B54, 0x2B0B000Au},
      {0x821DF1D4, 0x011C080Cu}, {0x821DF1D8, 0x110414F4u}, {0x821DF1DC, 0x165C1704u}, {0x82337CB4, 0x3B800000u},
      {0x82337E2C, 0xC399F568u}, {0x82337E88, 0x615BF3F0u}, {0x82338074, 0x7EFFDA14u}, {0x82338078, 0x613EF404u},
      {0x823380A4, bl_word(0x823380A4, kFnFaceTo)}, {0x823380C4, 0x7F1FF214u}, {0x82338150, 0x3AA00003u},
      {0x82338174, 0x3B400005u}, {0x823381D4, 0x39200004u}, {0x823381D8, 0x39000001u}, {0x823381DC, 0x91320000u},
      {0x823381E0, 0x99180000u}, {0x823381F4, bl_word(0x823381F4, 0x82240348)}, {0x8233824C, 0x93520000u},
      {0x8233829C, 0x39200006u}, {0x82338340, 0x92B20000u}, {0x82338344, 0x39200001u}, {0x82338348, 0x99380000u},
      {0x82338350, 0xD3970000u}, {0x82338358, 0x616BF3E8u}, {0x8233835C, 0x614AF3F4u}, {0x82338360, 0x7F9F592Eu},
      {0x82338364, 0x7F9F552Eu}, {0x82338394, 0x3AF7F3E8u}, {0x82338C8C, 0x3AF7F3E8u}, {0x8233907C, 0x3B7BF3E8u},
      {0x823391E4, 0x3BDEF3E8u}, {0x82338C50, 0xD03F0080u}, {0x82339034, 0xD03F0080u}, {0x823391A8, 0xD03F0080u},
      {0x82339254, 0xD03F0080u}, {0x823391B8, 0x38800008u}, {0x82339268, 0x38800004u}, {0x8233914C, 0x616BF409u},
      {0x82339150, 0x7F1F59AEu}, {0x82338898, 0x91320000u}, {0x82339018, 0x91720000u}}},
};
static const AttackClass* bcx_attack(int c) {
  for (auto& a : kAttack)
    if (!strcmp(a.name, bcx_base_name(c))) return &a;
  return nullptr;
}

// Beside its own AI: the states of each class's own AI that wait on its own animation or move on only at its cycle ends
// (hodai_exe.h OwnWait, ExeHost::own_anim_busy: the AI's `anim` / `attack N` are ignored there), per class, read in TU2's
// image (2026-11-15, round 55: every state handler of the classes with an `attack own` entry was scanned for its reads
// of the first sprite's +0x49 (first run not over), +0x4A (cycle not over), its frame (inner +0x14) and its keys
// (sub_823D4098), each read in its context: a read that only syncs a timer, a sound or a speed is no wait). Per class its
// state field's switch, each wait site and its sub-state field's compares; checked at the first stage, one word off
// turns the mask off for that class only (logged once: its `anim` plays everywhere, as before round 51). fu_sg, syoku
// and the imp read none of them in their own code (syoku's frame reads are vtable calls): no entry. The other classes
// (no `attack own`) are not read yet: no entry. enemyai.OWN_WAITS says the same (a test compares them)
using OW = hodexe::OwnWait;
struct OwnWaitClass { const char* name; OW w; TurnSite site[40]; };
static const OwnWaitClass kOwnWait[] = {
    // Skeleton: state 3 (its throw) ends at anim 1's first run (0x8236D6E4)
    {"ya_skl", {.state_off = 0xF3A4, .wait = B(3)},
     {{0x8236D2A8, 0x3AB5F3A4u}, {0x8236D45C, 0x2B0B0003u}, {0x8236D464, 0x419A0238u}, {0x8236D6E4, 0x89630049u},
      {0x8236D6E8, 0x280B0000u}}},
    // Axe Knight: state 3 (sub-state +0xF3D4): sub 1 waits on its throw's cycle end (0x822F3FDC), subs 2 / 3 on theirs
    // (0x822F3E7C), sub 5 (its lunge) on anim 4 (0x822F3DD8); state 4 (its charge) subs 1-3 (anim 8's three cycles
    // 0x822F46F4, the dash until anim 4 ends 0x822F46A4, anim 4 0x822F4518); cycle: state 2 (its approach) counts its
    // walk's cycle ends (+0xF41C, 0x822F3848..0x822F3894) and enters state 3 after 2-4 (0x822F3AA4)
    {"axe_am", {.state_off = 0xF3A4, .wait = B(3) | B(4), .cycle = B(2), .sub_off = 0xF3D4,
                .sub = {{3, B(1) | B(2) | B(3) | B(5)}, {4, B(1) | B(2) | B(3)}}},
     {{0x822F35B8, 0x3AB5F3A4u}, {0x822F35D4, 0x405A0074u}, {0x822F35D8, 0x405A024Cu}, {0x822F35DC, 0x405A06F8u},
      {0x822F35E0, 0x405A0E68u}, {0x822F3848, 0x896B004Au}, {0x822F384C, 0x280B0000u}, {0x822F3850, 0x40820048u},
      {0x822F3888, 0x396B0001u}, {0x822F3894, 0x7D7FE92Eu}, {0x822F3AA4, 0x39400003u}, {0x822F3AAC, 0x91550000u},
      {0x822F3CD8, 0x3B18F3D4u}, {0x822F3CE8, 0x419A01D4u}, {0x822F3CF0, 0x41980170u}, {0x822F3CF4, 0x419A016Cu},
      {0x822F3CF8, 0x2B0B0005u}, {0x822F3CFC, 0x41980114u}, {0x822F3D00, 0x409A110Cu}, {0x822F3DD8, 0x894A004Au},
      {0x822F3E7C, 0x894A004Au}, {0x822F3FDC, 0x8963004Au}, {0x822F3FE4, 0x40820E28u}, {0x822F444C, 0x3B9CF3D4u},
      {0x822F4454, 0x2B0B0001u}, {0x822F4458, 0x41980310u}, {0x822F445C, 0x419A0274u}, {0x822F4460, 0x2B0B0003u},
      {0x822F4464, 0x419800D8u}, {0x822F4468, 0x409A09A4u}, {0x822F4518, 0x894A004Au}, {0x822F46A4, 0x894A004Au},
      {0x822F46F4, 0x8963004Au}}},
    // Merman: state 2 on key 12 of anim 1 (0x822E11F4), state 4 on anim 2's first run (0x822E12AC)
    {"fm68", {.state_off = 0xF3A4, .wait = B(2) | B(4)},
     {{0x822E1140, 0x616BF3A4u}, {0x822E1158, 0x405A0030u}, {0x822E115C, 0x405A003Cu}, {0x822E1160, 0x405A00C4u},
      {0x822E1164, 0x405A012Cu}, {0x822E11F4, bl_word(0x822E11F4, 0x823D4098)}, {0x822E11FC, 0x2B0B000Cu},
      {0x822E12AC, 0x896B0049u}}},
    // Malachi (sub-state +0xF3AC in states 1 and 3): state 1 sub 3 (its landing, sub_822DD730) on its first run
    // (0x822DD81C); state 2 (its melee, sub_822DDCC8) on anim 0's first run (0x822DDD70); state 3 (sub_822DDDB0) subs
    // 4 / 7 on theirs (0x822DDF20, 0x822DDDF8); its subs 5 / 6 run on timers
    {"evil", {.state_off = 0xF3A4, .wait = B(1) | B(2) | B(3), .sub_off = 0xF3AC, .sub = {{1, B(3)}, {3, B(4) | B(7)}}},
     {{0x822DD1D8, 0x616BF3A4u}, {0x822DD1E8, 0x419A0044u}, {0x822DD1F0, 0x41980030u}, {0x822DD1F4, 0x419A001Cu},
      {0x822DD218, bl_word(0x822DD218, 0x822DDDB0)}, {0x822DD224, bl_word(0x822DD224, 0x822DDCC8)},
      {0x822DD234, bl_word(0x822DD234, 0x822DD730)}, {0x822DD7F4, 0x3B7BF3ACu}, {0x822DD7FC, 0x2B0B0001u},
      {0x822DD808, 0x2B0B0003u}, {0x822DD810, 0x409A01C8u}, {0x822DD81C, 0x896B0049u}, {0x822DDD70, 0x896B0049u},
      {0x822DDD78, 0x40820020u}, {0x822DDDC8, 0x3BBDF3ACu}, {0x822DDDD0, 0x2F0B0004u}, {0x822DDDE8, 0x2F0B0007u},
      {0x822DDDF8, 0x896B0049u}, {0x822DDF20, 0x894A0049u}}},
    // Nova Skeleton (its state field +0xF444): states 4-6 (its beam) on first runs (0x822EAFEC, 0x822EB388, 0x822EB3C4);
    // cycle: states 1-3 act only at a cycle's end (0x822EAA54, 0x822EABF0, 0x822EADC8; state 3 starts the beam there,
    // state 4 at 0x822EAED0)
    {"YA_SK7", {.state_off = 0xF444, .wait = B(4) | B(5) | B(6), .cycle = B(1) | B(2) | B(3)},
     {{0x822EA9E4, 0x3AD6F444u}, {0x822EA9E8, 0x81760000u}, {0x822EA9FC, 0x405A0050u}, {0x822EAA00, 0x405A01E8u},
      {0x822EAA04, 0x405A02F0u}, {0x822EAA08, 0x405A05DCu}, {0x822EAA0C, 0x405A0974u}, {0x822EAA10, 0x405A09ACu},
      {0x822EAA54, 0x896B004Au}, {0x822EABF0, 0x896B004Au}, {0x822EADC8, 0x896B004Au}, {0x822EAED0, 0x39200004u},
      {0x822EAFEC, 0x89630049u}, {0x822EB388, 0x89630049u}, {0x822EB3C4, 0x896B0049u}}},
    // Frozen Shade: state 2 (its turn) on anim 4's cycle end (0x82341794); state 4 (its dash, sub-state +0xF568) sub 1
    // on frame 187 of anim 1 (0x82341500: another animation freezes it there) and sub 4 on a cycle end (0x823414BC);
    // cycle: state 1 (its float) picks its attack at a cycle's end (0x82341E80, state 3 / 4 at 0x82341EEC..)
    {"oferia", {.state_off = 0xF3A4, .wait = B(2) | B(4), .cycle = B(1), .sub_off = 0xF568, .sub = {{4, B(1) | B(4)}}},
     {{0x82340FC0, 0x3AB5F3A4u}, {0x82340FD0, 0x419A08C4u}, {0x82340FD8, 0x41980798u}, {0x82340FE4, 0x419804B0u},
      {0x82341794, 0x8963004Au}, {0x82341E80, 0x896B004Au}, {0x82341EEC, 0x39400003u}, {0x82341498, 0x3BDEF568u},
      {0x823414A8, 0x419A004Cu}, {0x823414AC, 0x2B0B0004u}, {0x823414BC, 0x8963004Au}, {0x82341500, 0x816B0014u},
      {0x82341504, 0x2F0B00BBu}}},
    // Harpy: cycle: state 2 picks its attack at a cycle's end (0x822D4C40, state 3 / 4 / 5 at 0x822D4D48)
    {"harpy", {.state_off = 0xF3A4, .cycle = B(2)},
     {{0x822D35BC, 0x3A73F3A4u}, {0x822D35D0, 0x2B0B0003u}, {0x822D35D4, 0x419810F4u}, {0x822D4C40, 0x896B004Au},
      {0x822D4C48, 0x408208F4u}, {0x822D4D48, 0x91730000u}}},
    // Amalaric Sniper (its jump table: 0x822EE298 + the halfwords at 0x821DF470; sub-state +0xF7E4 in states 8 and 9):
    // state 8 sub 0 on anim 2's cycle end (0x822F0644); state 9 sub 2 on anim 5's (its vt+108, 0x822EDE90); cycle:
    // states 3, 4, 5 (its aim) and 7 move on only at cycle ends (0x822EEC64, 0x822EF48C, 0x822EF730 / 0x822EF9BC,
    // 0x822F007C)
    {"amala", {.state_off = 0xF3A4, .wait = B(8) | B(9), .cycle = B(3) | B(4) | B(5) | B(7), .sub_off = 0xF7E4,
               .sub = {{8, B(0)}, {9, B(2)}}},
     {{0x822EE260, 0x3A94F3A4u}, {0x822EE268, 0x2B0B000Cu}, {0x822EE278, 0x398CF470u}, {0x822EE284, 0x398CE298u},
      {0x821DF470, 0x000000BCu}, {0x821DF474, 0x012C06B4u}, {0x821DF478, 0x0AB01284u}, {0x821DF47C, 0x18B81CB8u},
      {0x821DF480, 0x22A023F8u}, {0x822EEC64, 0x8963004Au}, {0x822EF48C, 0x896B004Au}, {0x822EF730, 0x896B004Au},
      {0x822EF9BC, 0x896B004Au}, {0x822F007C, 0x8963004Au}, {0x822F053C, 0x3BBDF7E4u}, {0x822F0544, 0x2B0B0001u},
      {0x822F0644, 0x8963004Au}, {0x822ED5F0, 0x2B0B0008u}, {0x822ED5FC, 0x2B0B0009u}, {0x822ED608, 0x3AD6F7E4u},
      {0x822ED618, 0x2F0B0002u}, {0x822ED61C, 0x419A03B8u}, {0x822EDE90, 0x8963004Au}}},
    // Moldy Corpse: state 2 (rising) on cycle ends in each sub-state (0x8232EF38..0x8232F07C), state 5 (its turn) on one
    // (0x8232F590), state 6 (sub-state +0xF4D8) sub 1 on frame 10 of anim 7 (0x8232F678: frozen there by another) and
    // sub 3 on its cycle end (0x8232F618); cycle: state 3 moves on at a cycle's end (0x8232F154)
    {"matan0", {.state_off = 0xF3A4, .wait = B(2) | B(5) | B(6), .cycle = B(3), .sub_off = 0xF4D8,
                .sub = {{6, B(1) | B(3)}}},
     {{0x8232EDF0, 0x3AF7F3A4u}, {0x8232EE44, 0x405A00C0u}, {0x8232EE48, 0x405A02C0u}, {0x8232EE50, 0x405A0694u},
      {0x8232EE54, 0x405A0798u}, {0x8232EF38, 0x8963004Au}, {0x8232EF8C, 0x8963004Au}, {0x8232EFC8, 0x894A004Au},
      {0x8232F07C, 0x8963004Au}, {0x8232F154, 0x896B004Au}, {0x8232F590, 0x896B004Au}, {0x8232F5F0, 0x3BDEF4D8u},
      {0x8232F604, 0x2B0B0003u}, {0x8232F618, 0x896B004Au}, {0x8232F678, 0x816B0014u}, {0x8232F67C, 0x2F0B000Au}}},
    // Lerajie (sub-state +0xF3AC in states 3 / 5): sub 2 waits for its release animation's first run (0x822E4790)
    {"snip0", {.state_off = 0xF3A4, .wait = B(3) | B(5), .sub_off = 0xF3AC, .sub = {{3, B(2)}, {5, B(2)}}},
     {{0x822E3FDC, 0x616BF3A4u}, {0x822E3FEC, 0x2B0B0003u}, {0x822E3FF4, 0x419A0058u}, {0x822E4000, 0x419A004Cu},
      {0x822E4054, bl_word(0x822E4054, 0x822E46D0)}, {0x822E46E4, 0x3BBDF3ACu}, {0x822E46EC, 0x2B0B0001u},
      {0x822E46F8, 0x2B0B0003u}, {0x822E46FC, 0x4198008Cu}, {0x822E4790, 0x896B0049u}}},
    // Yorick: states 3 (its kick) and 4 (its attack) wait for animation 1's cycle end (0x8235740C, 0x823570C0)
    {"succ", {.state_off = 0xF3A4, .wait = B(3) | B(4)},
     {{0x82356BE8, 0x3B39F3A4u}, {0x82356C04, 0x2B0B0003u}, {0x82356C0C, 0x419A0688u}, {0x82356C10, 0x2B0B0005u},
      {0x82356C14, 0x4198048Cu}, {0x8235740C, 0x896B004Au}, {0x823570C0, 0x896B004Au}}},
    // White Dragon (sub-state +0xF3A8 in state 4): its swing's sub 2 counts 3 first runs (0x8236A45C)
    {"wdrag", {.state_off = 0xF3A4, .wait = B(4), .sub_off = 0xF3A8, .sub = {{4, B(2)}}},
     {{0x82368B7C, 0x3BBDF3A4u}, {0x82368B9C, 0x2B0B0005u}, {0x82368BA0, 0x41980010u},
      {0x82368BCC, bl_word(0x82368BCC, 0x82369D90)}, {0x8236A024, 0x3B18F3A8u}, {0x8236A038, 0x2B0B0003u},
      {0x8236A03C, 0x41980418u}, {0x8236A45C, 0x896B0049u}}},
    // Disc Armor (sub-state +0xF3AC in state 3): sub 0 waits on key 0x15 of anim 2 (0x822DB7C4: another animation
    // freezes it), sub 2 on anim 3's first run (0x822DB5A4)
    {"disk00", {.state_off = 0xF3A4, .wait = B(3), .sub_off = 0xF3AC, .sub = {{3, B(0) | B(2)}}},
     {{0x822DAE78, 0x616BF3A4u}, {0x822DAE88, 0x2B0B0003u}, {0x822DAE90, 0x419A001Cu},
      {0x822DAEB0, bl_word(0x822DAEB0, 0x822DB568)}, {0x822DB580, 0x3BBDF3ACu}, {0x822DB588, 0x2B0B0001u},
      {0x822DB58C, 0x41980214u}, {0x822DB594, 0x2B0B0003u}, {0x822DB7C4, bl_word(0x822DB7C4, 0x823D4098)},
      {0x822DB7CC, 0x2B0B0015u}, {0x822DB5A4, 0x896B0049u}}},
    // Cave Troll (step +0xF3C8): its turn (4) waits for first-list anim 2's first run (0x822FE9CC); step 1 of the leap
    // (5) and the flail (7) for anim 5's and anim 3's (0x822FF03C, 0x822FF6F8)
    {"cyupa", {.state_off = 0xF3A4, .wait = B(4) | B(5) | B(7), .sub_off = 0xF3C8, .sub = {{5, B(1)}, {7, B(1)}}},
     {{0x822FE1F8, 0x3AF7F3A4u}, {0x822FE1FC, 0x6176F3C8u}, {0x822FE204, 0x2B0B000Au}, {0x822FE214, 0x398CF038u},
      {0x822FE21C, 0x3D808230u}, {0x822FE220, 0x398CE234u}, {0x821DF040, 0x07740A58u}, {0x821DF044, 0x11801360u},
      {0x822FE9B0, 0x2B0B0001u}, {0x822FE9CC, 0x896B0049u}, {0x822FEC94, 0x2B0B0001u}, {0x822FEC9C, 0x419A0384u},
      {0x822FF03C, 0x896B0049u}, {0x822FF59C, 0x2B0B0001u}, {0x822FF5A4, 0x419A0124u}, {0x822FF6F8, 0x896B0049u}}},
    // Glasya Labolas (step +0xF3D0): state 3 on anim 12's cycle end (0x82321368); states 4 / 5 count cycle ends
    // (0x82321858 / 0x82321CFC), wait for frame 10 (0x82321768 / 0x82321C88) and a cycle end (0x82321714 / 0x82321C3C);
    // state 6 steps 1-2 (0x82321EA0, 0x82321E64); cycle: state 1 decides at a cycle's end (0x82320F0C)
    {"grasha", {.state_off = 0xF3A4, .wait = B(3) | B(4) | B(5) | B(6), .cycle = B(1), .sub_off = 0xF3D0,
                .sub = {{6, B(1) | B(2)}}},
     {{0x82320DF8, 0x3A73F3A4u}, {0x821DF318, 0x0000002Cu}, {0x821DF31C, 0x061804F8u}, {0x821DF320, 0x06980B38u},
      {0x821DF324, 0x0FEC14B8u}, {0x82320F0C, 0x896B004Au}, {0x8232134C, 0x3BDEF3D0u}, {0x82321368, 0x896B004Au},
      {0x823214EC, 0x3B18F3D0u}, {0x82321714, 0x896B004Au}, {0x82321768, 0x816B0014u}, {0x8232176C, 0x2F0B000Au},
      {0x82321858, 0x896B004Au}, {0x8232198C, 0x3AD6F3D0u}, {0x82321C3C, 0x896B004Au}, {0x82321C88, 0x816B0014u},
      {0x82321C8C, 0x2F0B000Au}, {0x82321CFC, 0x894A004Au}, {0x82321E40, 0x3BBDF3D0u}, {0x82321E64, 0x8963004Au},
      {0x82321EA0, 0x896B004Au}}},
    // The Witch (sub-state +0xF3AC in states 1 / 3, sub_822E8E78): sub 2 on anim 2's first run (0x822E8FDC); state 3
    // sub 7 on picture 19 of her anim (0x822E8FAC..0x822E8FB4: frozen there by another), sub 8 on its first run
    // (0x822E8F08), sub 6 (the hold before it)
    {"majo", {.state_off = 0xF3A4, .wait = B(1) | B(3), .sub_off = 0xF3AC,
              .sub = {{1, B(2)}, {3, B(2) | B(6) | B(7) | B(8)}}},
     {{0x822E8924, 0x3BDEF3A4u}, {0x822E8938, 0x2B0B0001u}, {0x822E8940, 0x419A0030u}, {0x822E8944, 0x2B0B0003u},
      {0x822E894C, 0x419A0024u}, {0x822E8978, bl_word(0x822E8978, 0x822E8E78)}, {0x822E8E98, 0x3BDEF3ACu},
      {0x822E8EC8, 0x2F0B0002u}, {0x822E8ECC, 0x419A0108u}, {0x822E8EE8, 0x2F0B0006u}, {0x822E8EF0, 0x2F0B0007u},
      {0x822E8EF8, 0x2F0B0008u}, {0x822E8F08, 0x896B0049u}, {0x822E8FAC, bl_word(0x822E8FAC, 0x823D4098)},
      {0x822E8FB4, 0x2B0B0013u}, {0x822E8FDC, 0x894A0049u}}},
    // The Minotaur: states 3-7 (its attacks) on their animation's cycle ends and frames (0x8233884C, 0x823389B8, 0x82338A88;
    // 0x82338CCC, 0x82338FD4; 0x823390B0, 0x82339164; 0x8233921C; 0x823392B8); cycle: state 2 picks on frames 5-20 of
    // its walk (0x82338030) and clears its flag at the cycle end (0x8233807C)
    {"minoHD", {.state_off = 0xF3A4, .wait = B(3) | B(4) | B(5) | B(6) | B(7), .cycle = B(2)},
     {{0x82337B4C, 0x3A52F3A4u}, {0x82337B54, 0x2B0B000Au}, {0x821DF1D4, 0x011C080Cu}, {0x821DF1D8, 0x110414F4u},
      {0x821DF1DC, 0x165C1704u}, {0x82338030, 0x816B0014u}, {0x8233807C, 0x894A004Au}, {0x8233884C, 0x894A004Au},
      {0x823389B8, 0x8963004Au}, {0x82338A88, 0x816B0014u}, {0x82338CCC, 0xE96B0016u}, {0x82338FD4, 0x894A004Au},
      {0x823390B0, 0xE96B0016u}, {0x82339164, 0x894A004Au}, {0x8233921C, 0x814A0014u}, {0x823392B8, 0x814A0014u}}},
};
static const OwnWaitClass* bcx_own_wait(int c) {
  for (auto& w : kOwnWait)
    if (!strcmp(w.name, bcx_base_name(c))) return &w;
  return nullptr;
}

static int bcx_class(const char* name) {
  for (int i = 0; i < kNumBase; i++)
    if (!strcmp(name, bcx_base_name(i))) return i;
  return -1;
}
static bool bcx_data_only(int c) {
  for (const char* n : kDataOnly)
    if (!strcmp(n, bcx_base_name(c))) return true;
  return false;
}
static bool bcx_sprite_class(int c) {
  for (const char* n : kNoSprites)
    if (!strcmp(n, bcx_base_name(c))) return false;
  return true;
}
static const ReplaceClass* bcx_replace(int c) {
  for (auto& r : kReplace)
    if (!strcmp(r.name, bcx_base_name(c))) return &r;
  return nullptr;
}
// what the engine knows of class c (hodai_exe.h ClassInfo): built once from kNoCollision, kNoStepCap, kTurn and
// kReplace
static const hodexe::ClassInfo& bcx_info(int c) {
  static const std::array<hodexe::ClassInfo, kNumBase> table = [] {
    std::array<hodexe::ClassInfo, kNumBase> t;
    for (int i = 0; i < kNumBase; i++) {
      for (const char* n : kNoCollision)
        if (!strcmp(n, bcx_base_name(i))) t[i].collides = false;
      for (const char* n : kNoStepCap)
        if (!strcmp(n, bcx_base_name(i))) t[i].step_cap = false;
      for (const char* n : kOwnTurn)
        if (!strcmp(n, bcx_base_name(i))) t[i].own_turns = t[i].collides;
      for (const char* n : kOwnWallOnly)
        if (!strcmp(n, bcx_base_name(i))) t[i].own_wall_only = true;
      for (const AirNoise& a : kAirNoise)
        if (!strcmp(a.name, bcx_base_name(i))) t[i].air_noise = a.states;
      if (const TurnClass* tc = bcx_turn(i)) {
        t[i].turn = tc->kind;
        t[i].pa = tc->pa;
        t[i].pb = tc->pb;
        t[i].extra = tc->extra;
        t[i].right = tc->right;
        for (int k = 0; k < CI::kSides; k++) t[i].side[k] = tc->side[k];
        if (const TurnMore* m = tc->more) {
          t[i].face_list = m->face_list;
          t[i].face_idx = m->face_idx;
          t[i].face_field = m->face_field;
          t[i].right_byte = m->right_byte;
          t[i].pol120 = m->pol120;
          t[i].no_helper = m->no_helper;
          t[i].no_turn = m->no_turn;
          t[i].state_off = m->state_off;
          t[i].busy_states = m->busy_states;
          t[i].pc_list = m->pc_list;
          t[i].pc = m->pc;
          t[i].pc_states = m->pc_states;
          t[i].walk_off = m->walk_off;
          t[i].walk_states = m->walk_states;
        }
        t[i].copy_b0 = (tc->flags & TF_COPY_B0) != 0;
        t[i].axe_sync = (tc->flags & TF_AXE) != 0;
        t[i].maze_sync = (tc->flags & TF_MAZE) != 0;
        t[i].dm_sync = (tc->flags & TF_DM) != 0;
      }
      if (const ReplaceClass* r = bcx_replace(i)) {
        t[i].flyer = r->flyer;
        t[i].show_at_start = r->show_at_start;
        for (const char* n : kHiddenStart)
          if (!strcmp(n, r->name)) t[i].hidden_start = r->show_at_start;
        memcpy(t[i].loop, r->loop, sizeof t[i].loop);
      }
      for (const BodyClass& b : kBody)
        if (!strcmp(b.name, bcx_base_name(i))) {
          t[i].body_a = b.body_a;
          t[i].body_b = b.body_b;
          t[i].anim_idx = b.anim_idx;
        }
    }
    return t;
  }();
  return table[c];
}

