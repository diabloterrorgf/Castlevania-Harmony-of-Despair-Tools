// openhod: a level's rules in the game's own code (T-recomp-fork-level-rules-source; HoD Tools
// docs/research/LEVEL_EDITOR_FORK_SOURCE.md §2 rows 4-6, §2c). The Level Editor's hidden warp mirrors (engine kind
// gimmick_tags), stage bosses / Must be beaten / several bosses / enemy-switch groups (boss_rules) and patrol paths
// (enemy_paths) are answered by source ports of the game functions that decide them (levelrules_ports.cpp and the
// copy-ports src/hod/ports/lr_*.inc), each asking this module at the instruction that decides. Nothing here writes a
// game value and puts it back, reads a caller's return address or registers, or patches code.
//
// - The tables come from the Mod Loader's <HOD_FEATURE_DATA>\kinds\{gimmick_tags,boss_rules,enemy_paths}.txt, read
//   once at boot when HOD_FEATURES names the feature ("gimmick-tags", "boss-rules", "enemy-paths"). The file formats
//   and the rules are the HoD proxy's (tools/hodproxy hiddenwarp.h, bossrules.h, enemypaths.h), so one level plays
//   the same on both.
// - Without a table (feature not named, no file, a refused file) every function below gives the stock answer: the
//   ports then run exactly the game's own code (the stock equivalence tests, src/hod/tests/test_levelrules.cpp).
#pragma once

#include <cstdint>
#include <string>

#include <rex/ppc/context.h>

namespace hod::needed {
struct Need;
}

namespace hod::levelrules {

// Reads the kind files named by HOD_FEATURES (once per process; logs one "kinds: ..." line per kind, as the proxy).
void Boot();
// Which of the three is on (its table read and accepted)
bool MirrorsOn();
bool BossRulesOn();
bool PathsOn();

// ---- hidden warp mirrors (warpMirror, vtable 0x821E7908; the tag is the mirror's parameter word 3)
// The mirror's own bytes the params port writes (padding no mirror function touches: R431_RE_WARP_PATHS.md A1)
constexpr uint32_t kMirrorTagged = 425;  // 1 a tagged mirror (its row: levelrules.cpp, by the mirror), 0 none
constexpr uint32_t kMirrorOn = 426;      // a switched mirror: 1 on (its gimmick sent it on), 0 off; 1 for any other
// The params port (sub_823ADF68): the tag row for the parameter word 3 (0 none) and the mirror's first on byte.
void MirrorSetup(uint8_t* base, uint32_t mirror, uint32_t word3);
// The draw's visibility test (sub_823AEBF8): true = not drawn (draw 0, or a switched mirror still off)
bool MirrorHidden(uint8_t* base, uint32_t mirror);
// The player's prompt (sub_82461BF8, message 0x10C): sender word = the mirror's +4 (its handle). True: no prompt (a
// switched mirror still off, or a touch mirror, which starts its warp here as RT on the prompt would)
bool MirrorPrompt(uint8_t* base, uint32_t sender_word);
// The prompt's text id (stock 0x000C001A "Enter mirror"): the tag row's text, if it has one
uint32_t MirrorText(uint8_t* base, uint32_t sender_word, uint32_t stock_text);
// The mirror's message handler (sub_823AF7D0): true = drop the message (521, the use, while a switched mirror is off);
// a 522 (on/off from its gimmick, byte +20) sets the on byte and returns false (the stock path)
bool MirrorMessage(uint8_t* base, uint32_t mirror, uint32_t message);

// ---- the enemy list (T-recomp-fork-enemy-list-max; HoD Tools docs/research/LEVEL_EDITOR_FORK_SOURCE.md §2 row 14)
// The spawn (sub_8224C478, copy-port lr_spawn.inc) refuses an enemy when the enemy manager's handle list ([0x8291D8F4]
// +20..+24: every enemy created in the stage, placed ones, spawner pools, mimic chests, summons; dead ones stay until
// the stage ends) already holds more than this: the game's own compare is with 200, so 201 fit. The official chapters
// (0-11) keep 200 exactly. A mod chapter (any other number) has no number offline: an enemy is made while there is room
// for it (admit.h). Online the PCs settle one number at the stage's start (admit.h, src/online/game/countsync.h), so every PC decides the same.
constexpr uint32_t kEnemyListStock = 200;
// The spawn's question with `used` enemies in the list (levelrules_ports.cpp): true = refuse this one
bool RefuseEnemy(PPCContext& ctx, uint8_t* base, uint32_t used);
// What the enemies need that the stage needs to end (needed.h), in the stage file this run uses. r3: the stage object, its
// files loaded; every register is put back
needed::Need StageNeed(PPCContext& ctx, uint8_t* base);
// The running stage is a mod chapter's (not 0-11). False with no running stage
bool ModChapter(uint8_t* base);

// ---- boss rules (boss_rules.txt: tag / need / boss / bossnopan / gate rows by placement; bossnopan: a boss row the
// stage-start camera does not visit, stamp feature boss-intro-off)
// The spawn's HP setter call (sub_8224C478 before sub_82240538): a boss row's placement gets the boss byte +236
void BeforeHpSetter(uint8_t* base, uint32_t obj, uint32_t name, int32_t x, int32_t y);
// After the spawn returned: a placement matching rows of the running stage is recorded (handle 0: nothing spawned)
void Spawned(PPCContext& ctx, uint8_t* base, uint32_t name, int32_t x, int32_t y, uint32_t handle);
// The stage update's entry (sub_825950B0, r26 the stage object): the secret bosses' sleep and the boss music
void StageTick(PPCContext& ctx, uint8_t* base);
// The stage update's clear test: stock = the game's own result (the boss slot holder's +467); the rows decide when
// the running stage has need rows
uint32_t StageClear(uint8_t* base, uint32_t stock);
// The running stage's boss rows (this difficulty) are all beaten in this run: each recorded and seen dying (+466) or
// defeated (+467), the same test as the clear and the boss music's fade. False with no boss row here, before every
// boss row's placement spawned, with the rows off and in Survival. handle (may be null): the recorded
// handle of the boss row beaten last (its object is still there in the frame all are down). For the level events (boss_defeated of a boss a row
// made, whose class never sets +467: the stock clear does not see it).
bool StageBossDown(uint8_t* base, uint32_t* handle);
// The running stage's need rows (this difficulty) for a spawned placement (the spawn's r3 name, r4 x, r5 y): 0 none,
// 1 a need row, 2 a boss row. 0 with the rows off and in Survival. (boss rooms: a room's default bound enemies)
int RowKindAt(uint8_t* base, uint32_t name, int32_t x, int32_t y);
// Whether the stage waits for this placement: a need, boss or gate row of the running stage (this difficulty) names it.
// False with the rows off and in Survival (needed.h)
bool RowNeeds(uint8_t* base, uint32_t name, int32_t x, int32_t y);
// HOD_FEATURES names this id (the Mod Loader's feature gate; comma separated, spaces ignored)
bool FeatureNamed(const char* id);
// The kind file <HOD_FEATURE_DATA>\kinds\<file>: 1 read into out, 0 no file, -1 unreadable
int KindText(const char* file, std::string& out);
// The HUD intro (sub_82479998 state 8 / 9 and the pan sub_82478CD8): IntroBegin on entering state 8, IntroTarget at
// each read of the boss slot for the intro (stock: the slot), IntroNext at the end of a pan (true: pan to the next tag)
void IntroBegin(uint8_t* base);
uint32_t IntroTarget(uint8_t* base, uint32_t stock);
bool IntroNext(uint8_t* base);
// This intro has no pan: the stage has a Stage boss with his camera intro off (a bossnopan row of this difficulty) and
// no placement with a Target. The pan then runs to its end in one frame (intropan.h). Without such a row: false, also for
// a stage whose rows have no Target (its pan goes to the player, as before).
bool IntroNone();
// The base update (sub_82241300): a boss made by a level rule applies its pending damage like any enemy (the stock
// skip is for the game's own bosses, whose code applies theirs: B-stage-boss-normal-class fixed at the rule)
bool RuleBoss(uint8_t* base, uint32_t obj);
// The enemy switch (enemySwitch, vtable 0x821E6118): its params port records the group (word 1 = "EG" + id)
void SwitchSetup(uint8_t* base, uint32_t sw, uint32_t word1);
enum Gate { kGateStock = 0, kGateWait = 1, kGateOpen = 2 };
// Its update (sub_8238F0A8, not fired yet): a group switch waits for its group's enemies, then opens
Gate SwitchGate(uint8_t* base, uint32_t sw);

// ---- patrol paths (enemy_paths.txt; paths.cpp)
// After the spawn (after the boss rules' recording): a placement with a path row is bound to it
void PathBind(PPCContext& ctx, uint8_t* base, uint32_t name, int32_t x, int32_t y, uint32_t handle);
// The integrate (sub_82241F10, r3 the enemy, f1 dt): the velocity its position step uses, as float bits. A steered
// enemy whose class is idle gets its path's; every other enemy its own +128 / +132. Runs the path's facing and
// animation through the class's own calls (ctx saved and put back around them).
struct PathVel {
  uint32_t vx, vy;
};
PathVel PathIntegrate(PPCContext& ctx, uint8_t* base, uint32_t obj, double dt);
// A DLC enemy on a path after its module's think (before sub_822555B8), and a walker around its collision (sub_82243EA8)
void PathAfterThink(uint8_t* base, uint32_t obj);
void PathFaces(PPCContext& ctx, uint8_t* base, uint32_t obj);   // (a base-game walker that turned by itself in its think: before that collision)
bool PathCollides(uint8_t* base, uint32_t obj, uint32_t* own);   // true: call PathCollided with *own after it
void PathCollided(uint8_t* base, uint32_t obj, uint32_t own);
// Online (desync_game.cpp): a steered enemy's real motion. Its own +128 / +132 do not hold it (PathIntegrate answers the
// position step instead of writing them). False: not on a path now (no record, awake, hopping, let go, its path over).
struct PathMove {
  float vx = 0.f, vy = 0.f;  // px/s, 0 while it waits at a point; a walker's vy is always 0 here (its own is +132)
  bool flyer = false;
  bool hops = false;         // it hops along it by its own hop: no velocity of the path's (vx, vy 0)
  float speed = 0.f;         // the path's
  float made_up = 0.f;       // px along the path made up so far (PathCatchUp)
  float owed = 0.f;          // and still to make up
};
bool PathMotion(uint32_t obj, uint32_t handle, PathMove* out);
// This PC's copy is px behind (+) or ahead (-) of its owner's along the path: it walks up to a quarter faster or slower
// until that is made up. Replaces what was still to make up.
void PathCatchUp(uint32_t obj, uint32_t handle, float px);
// The owner's enemy walks the path at x, y by vx, vy, another way than this PC's copy: the copy goes on along the owner's
// stretch of it. 2: turned, 1: it is on that stretch already, 0: no such stretch (or not on a path now).
int PathTurn(uint32_t obj, uint32_t handle, float x, float y, float vx, float vy);
// The step along the path (at most cap px) a copy standing at x, y takes on top of its walk, being too far behind to make
// it up by that. Before the enemy's collision step, once a frame. False: none.
bool PathPull(uint32_t obj, uint32_t handle, float x, float y, float cap, float* dx, float* dy);

// ---- the stage enter (the stage task's enter): records of the stage before are dropped
void StageEnter(uint8_t* base);

}  // namespace hod::levelrules
