// OpenHoD: the body of a script enemy (body.h, brain.h). Offsets are the DLC enemy object's (HoD Tools
// docs/research/enemy_contract.json, ENEMY_AI.md §1).
#include "body.h"

#include <algorithm>
#include <atomic>
#include <bit>
#include <cmath>
#include <cstring>
#include <map>
#include <mutex>
#include <shared_mutex>
#include <string>
#include <unordered_map>
#include <vector>

#include <rex/ppc/context.h>

#include "../behaviour/proxy/enemyai/hodai_game.h"   // the game's movement rules, as today's enemy engines use them
#ifndef HOD_FORK_HOST
#define HOD_FORK_HOST 1   // (hodai_sound.h: the game loads any number of banks here)
#endif
#include "../behaviour/proxy/enemyai/hodai_sound.h"  // (the sound table)
#include "../guestaddr.h"
#include "brain.h"
#include "guestobj.h"
#include "kinds.h"
#include "shot.h"
#include "standins.h"

// what the game gives a DLC enemy to ask the map with (r3 x, r4 y; walls r5 0): free without a stage
extern "C" REX_FUNC(sub_8225B080);  // the wall to the left: how far it pushes out
extern "C" REX_FUNC(sub_8225B0C8);  // ... to the right
extern "C" REX_FUNC(sub_8225B150);  // the floor: negative inside one
extern "C" REX_FUNC(sub_823C2178);  // the map's collision code there
extern "C" REX_FUNC(sub_823C2340);  // r3 x, r4 y: water
extern "C" REX_FUNC(sub_8224E890);  // r3 a point, r4 a direction (made 4096 long there): f1 how far the map's first wall is, 0 none
extern "C" REX_FUNC(sub_825C0818);  // r3 the enemy's handle: a random number
extern "C" REX_FUNC(sub_82250AD8);  // r3 sound, r4 x, r5 y
extern "C" REX_FUNC(sub_8259B9C0);  // r3 the table of mounted packages, r4 a package: its entry, the name first; 0: not mounted
extern "C" REX_FUNC(sub_825912B8);  // r3 path of a sound bank, without its ending
extern "C" REX_FUNC(sub_82239218);  // r3 sound name, r4 x, r5 y, r6 force
// a small effect: a block of the game's heap, made, placed, handed to the game, and ended when it takes none
extern "C" REX_FUNC(sub_825FC4B0);
extern "C" REX_FUNC(sub_8222DD18);
extern "C" REX_FUNC(sub_8223F8C8);
extern "C" REX_FUNC(sub_822328E8);
extern "C" REX_FUNC(sub_82543130);

namespace hod::scriptenemy {

// One enemy (host side), found by its object's address
struct Instance {
  uint64_t id = 0;
  std::shared_ptr<const Kind> kind;
  uint32_t standin = 0;
  bool started = false;  // its brain knows it
  std::atomic<bool> died{false};   // (BreakStandin reads it on a script's thread)
  bool ending = false;   // dead, its last animation still shown
  bool kill = false;     // Kill was called in the running call
  std::atomic<bool> broken{false};   // BreakObject, for its next frame
  bool homed = false;
  bool walls = false, touch = true;
  int home_room = 0;     // the first room it thinks in
  float home_x = 0, home_y = 0;
  int facing = -1;
  std::string mount;              // the game's name for its package: "DLC20"
  std::vector<ShotOrder> orders;  // shots the game makes at the start of its next frame
  struct Part {
    const Parts* kind = nullptr;
    PartLook look;
    float set = 0;         // its HP as this side worked them out last
    float given = 0;       // what the game has of them (GivenOf): less there now is a blow of the game's
    float theirs = 0;      // dealt by the other PCs' players in this round
    bool hit = false, broke = false;   // since the last think
  };
  std::vector<Part> parts;         // (empty when there was no memory for them)
  std::vector<Dealt> mine;         // by this PC's players
};

namespace {

using namespace guest;

// ---- the object
constexpr uint32_t kBaseBytes = 17600;  // what every DLC enemy has; its name and sprite path follow
constexpr uint32_t kVoice = 52, kNameAt = 56, kDead = 64, kAirborne = 67;
constexpr uint32_t kTargetX = 156, kTargetY = 160, kX = 164, kY = 168, kVx = 172, kVy = 176, kGameFacing = 188;
constexpr uint32_t kAttackFlags = 476, kUseDescriptors = 484, kHp = 488, kMaxHp = 492, kResists = 520, kResistBytes = 22;
constexpr uint32_t kTargetRoom = 544, kRoom = 545, kGravity = 553, kDamageCap = 564;
constexpr uint32_t kHard = 560, kKey = 17404;
constexpr uint32_t kRectBox = 668, kRectPending = 688, kBoxOffPending = 689;
constexpr uint32_t kList1 = 692, kList2 = 708;                                    // vectors: +4 first, +8 last, +12 end
constexpr uint32_t kLayers = 740, kLayers2 = 9060, kLayerTable = 1040, kLayerEntry = 64;
constexpr uint32_t kListed = 17432;                                               // hit and hurts by its descriptors
constexpr uint32_t kShotList = 456, kRectList = 396;                              // for the game: shots to make, attack boxes
constexpr uint32_t kPower = 496, kPower2 = 480;
constexpr uint32_t kBoss = 61, kBossStart = 62, kBossMusic = 63, kBossOver = 65;
constexpr uint32_t kMoreBodies = 17436;                                           // more attack descriptors, 52 bytes each
constexpr uint32_t kMain = 17452;                                                 // the body's attack descriptor
constexpr uint32_t kBodyBytes = 52, kBodyBox = 0, kBodyHp = 24, kBodyOff = 28;    // of a descriptor: its box in the game's list, its HP, "off"
constexpr uint32_t kTargetHandle = 17596;
// every vector whose buffer the object owns (besides the two part lists)
constexpr uint32_t kVectors[] = {220, 236, 252, 268, 284, 300, 316, 332, 348, 364, 380, 396, 416, 436, 456, 724, 17436, 17544};
constexpr uint32_t kMirrored = 2;
// box flags: the enemy's category, "can be hit", "hurts on touch"
constexpr uint32_t kBoxEnemy = 0x40000000, kBoxHit = 8, kBoxTouch = 1;
// the stand-in
constexpr uint32_t kStandinHandle = 4, kStandinNetId = 552, kStandinGravity = 232;
constexpr uint32_t kStandinDamage = 556, kStandinSend = 560, kStandinSentAt = 564, kSendDeath = 0x80;   // what the type-3 / type-9 send takes (sub_8224DCE8). kStandinSentAt: when it last went out
// the game's
constexpr uint32_t kStage = 0x8291D918;                                           // the stage's map (0: none)
constexpr uint32_t kStageHeader = 0x10, kStageCells = 0x14;                       // header: +4 width, +6 height, in cells
constexpr uint32_t kMounts = 0x8291D9D4;                                          // the packages the game has mounted
constexpr uint32_t kHeaps = 0x828F5778, kEffectHeap = 0x30, kEffectBytes = 0x90;

// ---- the enemies
struct State {
  std::shared_mutex mu;
  std::unordered_map<uint32_t, std::unique_ptr<Instance>> live;  // by object
  std::unordered_map<uint32_t, uint32_t> standins;               // stand-in -> its object (under mu)
  std::atomic<size_t> standin_count{0};
  std::mutex table_mu;
  uint32_t thunks[kSlots] = {};
  bool have_thunks = false;
  uint32_t table = 0;  // this launch's 309 words
};
State& G() {
  static State* g = new State();  // never destroyed: a game worker may still call in at exit
  return *g;
}
std::atomic<Brain*> g_brain{nullptr};
LetGoCalls g_let_go;   // (set once, at boot)
std::atomic<uint64_t> g_next{1};
// The sound bank of a kind, asked for once a stage (hodai_sound.h: the rules of every custom enemy's own sounds)
struct Banks {
  std::mutex mu;
  std::map<std::shared_ptr<const Kind>, hodsnd::Bank> of;
};
Banks& B() {
  static Banks* b = new Banks();
  return *b;
}
std::atomic<void (*)(const std::string&)> g_log{nullptr};

void Log(const std::string& line) {
  if (auto* sink = g_log.load(std::memory_order_acquire)) sink(line);
}

Instance* Find(uint32_t obj) {
  std::shared_lock lock(G().mu);
  const auto it = G().live.find(obj);
  return it == G().live.end() ? nullptr : it->second.get();
}

Brain* BrainOf(const Instance& in) { return in.kind->has_script ? g_brain.load(std::memory_order_acquire) : nullptr; }

void Forget(const Instance& in) {
  if (Brain* brain = BrainOf(in); brain && in.started) brain->Gone(in.id);
}

// A dead one goes nowhere; a fall the game makes goes on
void Rest(uint8_t* b, uint32_t obj, const Instance& in) {
  SF(b, obj + kVx, 0);
  if (!in.walls || !L8(b, obj + kGravity)) SF(b, obj + kVy, 0);
}

void PlayAnim(uint8_t* b, uint32_t obj, const Kind& k, uint32_t anim);

// The death's own part: it stops and is no longer drawn (the game does the rest: drops, count, score)
void Die(PPCContext& ctx, uint8_t* b, uint32_t obj, Instance& in) {
  if (in.died) return;
  in.died = true;
  in.kill = false;
  Rest(b, obj, in);
  // (its first part is its body; a kind with a picture for its end shows that one there until it is over: Think)
  const uint32_t shown = in.kind->death_anim >= 0 ? 1 : 0;
  for (uint32_t i = shown; i < PartCount(b, obj, kList1); ++i) S8(b, PartAt(b, obj, kList1, i) + kPartVisible, 0);
  if (shown && PartCount(b, obj, kList1)) {
    PlayAnim(b, obj, *in.kind, static_cast<uint32_t>(in.kind->death_anim));
    S32(b, PartAt(b, obj, kList1, 0) + kPartFlags, 0);   // (it neither hurts nor is hit any more)
    S8(b, PartAt(b, obj, kList1, 0) + kPartVisible, 1);
    S8(b, PartAt(b, obj, kList1, 0) + kPartColour + 3, 0xFF);   // (one that was just fading dies seen)
    SF(b, PartAt(b, obj, kList1, 0) + kPartTurn, 0);   // (its pieces fall down, however it was turned; its size stays: a giant is one to the end)
    in.ending = true;
    S8(b, obj + kGravity, 0), SF(b, obj + kVy, 0);   // (it ends where it is, in the air too: a thing, and the enemies of the older games)
  }
  {
    Body body(ctx, b, obj, in);
    body.Play(in.kind->death);
  }
  if (Brain* brain = BrainOf(in); brain && in.started) {
    Body body(ctx, b, obj, in);
    brain->Died(body);
  }
}

// What Kill asked for, after the brain's call: the game sees +64 when it reads the object back, right after this function
void AfterCall(PPCContext& ctx, uint8_t* b, uint32_t obj, Instance& in) {
  if (!in.kill || in.died) return;
  S8(b, obj + kDead, 1);
  Die(ctx, b, obj, in);
}

void AskBox(uint8_t* b, uint32_t obj, Instance& in) {
  const Kind& k = *in.kind;
  if (!k.has_box) return;
  in.walls = true;
  const int32_t v[4] = {k.box.l, k.box.t, k.box.r, k.box.b};
  for (uint32_t i = 0; i < 4; ++i) S32(b, obj + kRectBox + 4 * i, static_cast<uint32_t>(v[i]));
  S8(b, obj + kRectPending, 1);
  S8(b, obj + kBoxOffPending, 0);   // (the game reads "off" after the box: a wish from earlier in the call is taken back)
}

// Its pictures: the body and, with "attack_box", the copy that has only that box. Its "parts" follow, one picture and one descriptor each
uint32_t BodyPictures(const uint8_t* b, uint32_t obj, const Kind& k) { return std::min(PartCount(b, obj, kList1), k.attack_box ? 2u : 1u); }
uint32_t PicOf(const uint8_t* b, uint32_t obj, const Kind& k, size_t i) { return PartAt(b, obj, kList1, (k.attack_box ? 2u : 1u) + static_cast<uint32_t>(i)); }
uint32_t DescOf(const uint8_t* b, uint32_t obj, const Kind& k, size_t i) {
  return L32(b, obj + kMoreBodies + 4) + ((k.attack_box ? 1u : 0u) + static_cast<uint32_t>(i)) * kBodyBytes;
}

// What the game gets of a part's HP: no more than its enemy's own most, for that is what a blow on the part cuts the rest to
// (sub_82246DF0, 82247168), on the PCs of the players who didn't strike, too
float GivenOf(const uint8_t* b, uint32_t obj, float hp) {
  const float most = LF(b, obj + kMaxHp);
  return most > 0 ? std::min(hp, most) : hp;
}
// One part as the game draws and counts it
void PutPart(uint8_t* b, uint32_t obj, Instance& in, size_t i) {
  Instance::Part& p = in.parts[i];
  const uint32_t pic = PicOf(b, obj, *in.kind, i), desc = DescOf(b, obj, *in.kind, i);
  const float hp = PartLeft(p.kind->hp, in.mine[i].hp, p.theirs);
  p.set = hp, p.given = GivenOf(b, obj, hp);
  SF(b, desc + kBodyHp, p.given);
  S8(b, desc + kBodyOff, hp > 0 ? 0 : 1);
  S8(b, pic + kPartVisible, p.look.shown && hp > 0 && !in.died ? 1 : 0);
  S8(b, pic + kPartColour + 3, static_cast<uint8_t>(std::clamp(static_cast<double>(p.look.opacity), 0.0, 100.0) * 2.55 + 0.5));
  S32(b, pic + kPartFlags, (p.kind->hittable ? kBoxHit : 0) | (p.kind->hurts && !p.look.harmless ? kBoxTouch | in.kind->touch_element : 0));
  SF(b, pic + kPartOffset, p.look.x), SF(b, pic + kPartOffset + 4, p.look.y);
  SF(b, pic + kPartTurn, -p.look.turn * 3.14159265358979 / 180.0);   // (ours is clockwise; the game draws with y up, sub_823D69E0: more is counter-clockwise)
}
void PartAnim(uint8_t* b, uint32_t obj, const Instance& in, size_t i, int anim, bool again) {
  const uint32_t pic = PicOf(b, obj, *in.kind, i);
  if (!again && L32(b, pic + kPartAnim) == static_cast<uint32_t>(anim)) return;
  SF(b, pic + 84, 0);
  S32(b, pic + kPartAnim, static_cast<uint32_t>(anim));
  S8(b, pic + kPartMode, in.kind->anims[static_cast<size_t>(anim)].loop ? 1 : 0);
  S8(b, pic + kPartDone, 0);
  S8(b, pic + kPartRestart, 1);
}
// The animation it shows: the one with the box for its turn, or the one its script played
int PartAnimOf(const Instance::Part& p) {
  const int n = p.kind->turned;
  if (n > 1) return p.kind->anim + static_cast<int>(std::floor(p.look.turn / 360.f * n + 0.5f)) % n;
  return p.look.anim >= 0 ? p.look.anim : p.kind->anim;
}
// As at the start of a life: not shown, whole. In their next round: what other PCs told of before counts no more
void ResetParts(uint8_t* b, uint32_t obj, Instance& in) {
  for (size_t i = 0; i < in.parts.size(); ++i) {
    const Parts* kind = in.parts[i].kind;
    const uint32_t round = in.parts[i].look.round + (in.started ? 1 : 0);
    in.parts[i] = Instance::Part{};
    in.parts[i].kind = kind, in.parts[i].look.round = round;
    in.mine[i] = {round, 0};
    PutPart(b, obj, in, i);
    PartAnim(b, obj, in, i, PartAnimOf(in.parts[i]), false);
  }
}
// All of them at the start: the game keeps where their descriptors are, so the list is never moved after its set-up (sub_822510C8)
void AddParts(PPCContext& ctx, uint8_t* b, uint32_t obj, Instance& in) {
  const Kind& k = *in.kind;
  const uint32_t first = k.attack_box ? 2 : 1;
  if (!k.part_count || PartCount(b, obj, kList1) != first) return;
  uint32_t n = first;
  for (const Parts& row : k.parts)
    for (int i = 0; i < row.count; ++i, ++n) {
      AddPart(ctx, b, obj, kList1, static_cast<uint32_t>(row.anim), k.anims[static_cast<size_t>(row.anim)].loop ? 1 : 0, 0);
      const uint32_t d[kBodyBytes / 4] = {0xFFFFFFFFu, n, 1u << 24, 0, 0, std::bit_cast<uint32_t>(row.hp), std::bit_cast<uint32_t>(row.hp)};
      if (PartCount(b, obj, kList1) != n + 1 || !Push(ctx, b, obj + kMoreBodies, d, kBodyBytes / 4)) {   // (no memory: it has none)
        for (uint32_t p = first; p < PartCount(b, obj, kList1); ++p) S8(b, PartAt(b, obj, kList1, p) + kPartVisible, 0);
        in.parts.clear();
        return;
      }
      in.parts.emplace_back().kind = &row;
    }
  in.mine.assign(in.parts.size(), Dealt{});
  ResetParts(b, obj, in);
}
// Which part the game means by the number of a box in its list; -1: none, so its body
int PartOfBox(const uint8_t* b, uint32_t obj, const Instance& in, uint32_t box) {
  if (box == 0xFFFFFFFFu) return -1;
  for (size_t i = 0; i < in.parts.size(); ++i)
    if (L32(b, DescOf(b, obj, *in.kind, i) + kBodyBox) == box) return static_cast<int>(i);
  return -1;
}

// Whether another PC's player struck, by the game's own question (sub_82246DF0, 822470BC). The game calls "damaged" on every PC on whose
// screen his figure hits, but takes no HP there: they follow with his PC's message, and his blow is told then (EnemyBrain::Think). hit: the
// game's hit, its first word the attack
bool AnothersBlow(const uint8_t* b, uint32_t hit) {
  constexpr uint32_t kManager = 0x8291D9F0, kRowsAt = 172, kPlayers = 0x8291D968, kSeatsAt = 20;   // (a row: the handle, the object. kSeatsAt: where the six handles are)
  constexpr uint32_t kSource = 16, kClass = 8, kPlayer = 2, kOfOne = 0x28, kOwner = 164, kWhose = 2352, kRemote = 2;
  const uint32_t attack = hit ? L32(b, hit) : 0, manager = L32(b, kManager), rows = manager ? L32(b, manager + kRowsAt) : 0;
  const uint32_t players = L32(b, kPlayers), seats = players ? L32(b, players + kSeatsAt) : 0;
  if (!attack || !rows || !seats) return false;
  const auto object = [&](uint32_t handle) {
    const uint32_t row = rows + (handle & 0xFFFF) * 16;
    return L32(b, row) == handle ? L32(b, row + 4) : 0;
  };
  uint32_t who = L32(b, attack + kSource);
  const uint32_t source = object(who), is = source ? L32(b, source + kClass) : 0;
  if (!(is & kPlayer)) who = is & kOfOne ? L32(b, source + kOwner) : 0;   // (what he shot or let go)
  if (!who) return false;
  for (uint32_t i = 0; i < 6; ++i)
    if (L32(b, seats + 4 * i) == who) {
      const uint32_t player = object(who);
      return player && L32(b, player + kWhose) == kRemote;
    }
  return false;
}

// How the body part's box counts in the game's box list
void Touch(uint8_t* b, uint32_t obj, Instance& in, bool on) {
  in.touch = on;
  if (PartCount(b, obj, kList1)) S32(b, PartAt(b, obj, kList1, 0) + kPartFlags, on ? kBoxHit | kBoxTouch | in.kind->touch_element : kBoxHit);
  S32(b, obj + kAttackFlags, kBoxEnemy);
}

void Face(uint8_t* b, uint32_t obj, Instance& in, int dir) {
  in.facing = dir > 0 ? 1 : -1;
  const bool mirrored = (in.facing > 0) != in.kind->faces_right;
  for (uint32_t i = 0; i < BodyPictures(b, obj, *in.kind); ++i) S32(b, PartAt(b, obj, kList1, i) + kPartFlip, mirrored ? kMirrored : 0);
}

void PlayAnim(uint8_t* b, uint32_t obj, const Kind& k, uint32_t anim) {
  // (the second part, the attack boxes, shows the same pictures' copies: as many animations further on)
  for (uint32_t i = 0; i < BodyPictures(b, obj, k); ++i) {
    const uint32_t p = PartAt(b, obj, kList1, i);
    SF(b, p + 84, 0);
    S32(b, p + kPartAnim, anim + i * static_cast<uint32_t>(k.anims.size()));
    S8(b, p + kPartMode, k.anims[anim].loop ? 1 : 0);
    S8(b, p + kPartDone, 0);
    S8(b, p + kPartRestart, 1);
  }
}

// The state every DLC enemy starts with
void Construct(uint8_t* b, uint32_t obj, uint32_t bytes, uint32_t table) {
  std::memset(GuestAt(b, obj), 0, bytes);
  S32(b, obj, table);
  SF(b, obj + 20, -1);
  for (uint32_t off : {kVoice, 17404u, kMain, 17532u, kTargetHandle, 17568u, 17572u, 17576u, 17580u, 17584u, 17588u})
    S32(b, obj + off, 0xFFFFFFFFu);
  S8(b, obj + kUseDescriptors, 1);
  SF(b, obj + kDamageCap, 1);
  SF(b, obj + 17388, 100);
  S32(b, obj + 17380, obj + kLayers);
  S32(b, obj + 17384, obj + kLayers2);
  for (uint32_t t = 0; t < 8; ++t)
    for (uint32_t e = 0; e < 16; ++e) S8(b, obj + kLayers2 + t * kLayerTable + e * kLayerEntry + 72, 1);
}

// Its body in the game's box list: box 0 of the part's running picture, as every DLC enemy has it (the game switches it
// off when the enemy dies)
void ListBody(uint8_t* b, uint32_t obj) {
  if (!PartCount(b, obj, kList1)) return;   // (no memory for its picture)
  S8(b, obj + kListed, 1);
  S32(b, obj + kMain + 4, 0);
  S8(b, obj + kMain + 8, 1);
  S32(b, obj + kMain + 20, L32(b, obj + kMaxHp));
  S32(b, obj + kMain + 24, L32(b, obj + kHp));
  S8(b, obj + kMain + 28, 0);
}

// The part whose only box is the picture's attack box: drawn invisible, it hurts and can't be hit. An attack descriptor of
// its own puts it into the game's box list
void AddAttackPart(PPCContext& ctx, uint8_t* b, uint32_t obj, const Kind& k) {
  AddPart(ctx, b, obj, kList1, static_cast<uint32_t>(k.anims.size()), k.anims[0].loop ? 1 : 0, 0);
  if (PartCount(b, obj, kList1) < 2) return;
  S32(b, PartAt(b, obj, kList1, 1) + kPartFlags, kBoxTouch | k.attack_element);
  const uint32_t d[13] = {0xFFFFFFFFu, 1, 1u << 24, 0, 0, L32(b, obj + kMaxHp), L32(b, obj + kHp)};
  Push(ctx, b, obj + kMoreBodies, d, 13);
}

void Init(PPCContext& ctx, uint8_t* b, uint32_t obj, Instance& in) {
  const Kind& k = *in.kind;
  AddPart(ctx, b, obj, kList1, 0, k.anims[0].loop ? 1 : 0, 0);
  if (k.attack_box && PartCount(b, obj, kList1)) AddAttackPart(ctx, b, obj, k);
  AddParts(ctx, b, obj, in);
  Touch(b, obj, in, k.touch);
  ListBody(b, obj);
  S8(b, obj + kGravity, k.gravity && !k.hangs ? 1 : 0);
  AskBox(b, obj, in);
}

void Activate(uint8_t* b, uint32_t obj, Instance& in) {
  in.home_x = LF(b, obj + kX), in.home_y = LF(b, obj + kY);
  in.homed = true;
  Face(b, obj, in, LF(b, obj + kGameFacing) > 0 ? 1 : -1);
  AskBox(b, obj, in);
}

bool Pop(uint8_t* b, uint32_t obj, uint32_t vec, uint32_t bytes, uint32_t cursor, uint32_t out) {
  const uint32_t n = L32(b, obj + cursor), at = L32(b, obj + vec + 4) + n * bytes;
  if (at + bytes > L32(b, obj + vec + 8)) return false;
  std::memmove(GuestAt(b, out), GuestAt(b, at), bytes);
  S32(b, obj + cursor, n + 1);
  return true;
}
void Clear(uint8_t* b, uint32_t obj, uint32_t vec) { S32(b, obj + vec + 8, L32(b, obj + vec + 4)); }

// The game's map, asked by the shared rules
struct Map final : hodgame::Query {
  PPCContext& ctx;
  uint8_t* base;
  Map(PPCContext& c, uint8_t* b) : ctx(c), base(b) {}
  int32_t Ask(PPCFunc* fn, int32_t x, int32_t y) {
    ctx.r3.s64 = x, ctx.r4.s64 = y, ctx.r5.u64 = 0;
    fn(ctx, base);
    return ctx.r3.s32;
  }
  bool wall(int side, int32_t x, int32_t y, int32_t* push) override {
    *push = Ask(side > 0 ? &sub_8225B0C8 : &sub_8225B080, x, y);
    return true;
  }
  bool floor(int32_t x, int32_t y, int32_t* push) override {
    *push = Ask(&sub_8225B150, x, y);
    return true;
  }
  int cell(int32_t x, int32_t y) override { return Ask(&sub_823C2178, x, y) & 0xFF; }
};
hodgame::Points PointsOf(const Kind& k) { return hodgame::box_points(k.box.l, k.box.t, k.box.r, k.box.b); }
constexpr double kDegree = 3.14159265358979 / 180.0;

// Its kind's sound bank, loaded from its package when this stage has not asked for it yet
void AskBank(PPCContext& ctx, uint8_t* b, const Instance& in) {
  const auto readable = [](uint32_t a, uint32_t) { return a != 0; };
  hodsnd::Game<decltype(readable)> game{b, readable};
  char path[hodsnd::kPathMax + 2];
  if (!hodsnd::bank_path(path, sizeof path, in.mount.c_str(), in.kind->sound_bank.c_str())) return;
  {
    std::lock_guard lock(B().mu);
    if (!hodsnd::want_load(B().of[in.kind], game, path)) return;
  }
  Frame f(ctx, b);
  std::memcpy(GuestAt(b, f.at), path, std::strlen(path) + 1);
  ctx.r3.u64 = f.at;
  sub_825912B8(ctx, b);
}
int64_t Whole(float v) { return static_cast<int64_t>(std::floor(v)); }

void DropStandin(uint32_t standin, uint32_t obj) {   // (G().mu held)
  const auto it = G().standins.find(standin);
  if (it != G().standins.end() && it->second == obj) G().standins.erase(it);   // (else another object is that one's now)
  G().standin_count.store(G().standins.size(), std::memory_order_relaxed);
}

void Destroy(PPCContext& ctx, uint8_t* b, uint32_t obj, bool release) {
  std::unique_ptr<Instance> in;
  {
    std::unique_lock lock(G().mu);
    if (auto node = G().live.extract(obj)) in = std::move(node.mapped());
    if (in) DropStandin(in->standin, obj);
  }
  if (in) Forget(*in);
  for (uint32_t v : kVectors) FreeVector(ctx, b, obj + v);
  FreeParts(ctx, b, obj + kList1);
  FreeParts(ctx, b, obj + kList2);
  if (release) Free(ctx, b, obj);
}

// ---- the table
#define SLOT(n, name) static void slot_##n([[maybe_unused]] PPCContext& __restrict ctx, [[maybe_unused]] uint8_t* base)
#define R3(v) ctx.r3.u64 = (v)
#include "body_slots.inc"

SLOT(0, DeletingDtor) {
  const uint32_t obj = ctx.r3.u32;
  Destroy(ctx, base, obj, ctx.r4.u32 & 1);
  R3(obj);
}
SLOT(307, Delete) {
  if (const uint32_t obj = ctx.r3.u32) Destroy(ctx, base, obj, true);
}
SLOT(10, Release) { slot_307(ctx, base); }
SLOT(2, Init) {
  const uint32_t obj = ctx.r3.u32;
  if (Instance* in = Find(obj)) Init(ctx, base, obj, *in);
}
SLOT(3, OnActivate) {
  if (Instance* in = Find(ctx.r3.u32)) Activate(base, ctx.r3.u32, *in);
}
SLOT(7, Think) {
  const uint32_t obj = ctx.r3.u32;
  const float dt = static_cast<float>(ctx.f1.f64);
  Instance* in = Find(obj);
  if (!in) return;
  if (in->died || L8(base, obj + kDead)) {
    Rest(base, obj, *in);
    if (in->ending && PartCount(base, obj, kList1)) {
      const uint32_t p = PartAt(base, obj, kList1, 0);
      // (a restart the game has not taken yet: "done" may still be the animation's before)
      if (!L8(base, p + kPartRestart) && L8(base, p + kPartDone)) S8(base, p + kPartVisible, 0), in->ending = false;
    }
    return;
  }
  if (!in->kind->sounds.empty()) AskBank(ctx, base, *in);
  if (!in->homed) Activate(base, obj, *in);
  if (!in->home_room) in->home_room = L8(base, obj + kRoom);
  if (in->broken.exchange(false)) {
    in->kill = true;
    // The other PCs have to hear of it: they don't run what broke it here. The kill handler (sub_82247990) marks a death for
    // them only when it comes from a blow, not when the object says it is dead, as here
    if (L16(base, in->standin + kStandinNetId) != 0xFFFF) {   // (0 is a number, too)
      S32(base, in->standin + kStandinDamage, 0);
      S8(base, in->standin + kStandinSend, L8(base, in->standin + kStandinSend) | kSendDeath);
    }
    AfterCall(ctx, base, obj, *in);
    return;
  }
  Brain* brain = BrainOf(*in);
  if (!brain) return;
  ctx.fpscr.DisableFlushMode();   // (the script's sums are the same whatever the game's last vector code left on)
  Body body(ctx, base, obj, *in);
  if (!in->started) {
    in->started = true;
    if (!in->kind->lets_go.empty() && g_let_go.here) g_let_go.here(body.net_id(), body.handle(), in->standin, in->kind);   // (on every PC: the host may be asked before its own script gets there)
    brain->Start(body);
  }
  if (!in->kill) brain->Think(body, dt);
  AfterCall(ctx, base, obj, *in);
}
SLOT(31, OnDamaged) {
  const uint32_t obj = ctx.r3.u32;
  const uint32_t box = ctx.r4.u32;   // (the one that was hit)
  Instance* in = Find(obj);
  if (!in || in->died || L8(base, obj + kDead)) return;
  if (PartOfBox(base, obj, *in, box) >= 0) return;   // (what it took is read before the next think: PartsMine)
  if (!(LF(base, obj + kHp) > 0)) return;
  Body(ctx, base, obj, *in).Play(in->kind->hurt);
  if (!in->started) return;
  // (the game tells this side only the box. Its caller, sub_822544C0, holds the stand-in in r31 and the hit in r30)
  if (ctx.r31.u32 == in->standin && AnothersBlow(base, ctx.r30.u32)) return;
  if (Brain* brain = BrainOf(*in)) {
    // Online the game tells the others of an enemy's damage once a second at most, all of it in one message: of quick blows their scripts
    // would hear of one a second, and late. This one goes out with its next send (0: not sent yet, as the game sets it for a new life)
    SF(base, in->standin + kStandinSentAt, 0);
    ctx.fpscr.DisableFlushMode();
    Body body(ctx, base, obj, *in);
    brain->Hurt(body);
    AfterCall(ctx, base, obj, *in);
  }
}
SLOT(32, OnDied) {
  const uint32_t obj = ctx.r3.u32;
  if (Instance* in = Find(obj)) {
    if (PartOfBox(base, obj, *in, ctx.r4.u32) >= 0) return;   // (a part of it broke: the enemy lives)
    ctx.fpscr.DisableFlushMode();
    Die(ctx, base, obj, *in);
  }
}
SLOT(81, OnReset) {  // the game starts it over: a new life with a script of its own
  const uint32_t obj = ctx.r3.u32;
  Instance* in = Find(obj);
  if (!in) return;
  Forget(*in);
  in->id = g_next.fetch_add(1);
  in->died = false;
  ResetParts(base, obj, *in);
  in->started = in->kill = in->ending = false;
  in->broken = false;
  in->home_room = 0;
  in->orders.clear();
  for (const uint32_t o : {kBossStart, kBossMusic, kBossOver}) S8(base, obj + o, 0);
  for (uint32_t i = 0; i < BodyPictures(base, obj, *in->kind); ++i) {   // its pictures as at first
    const uint32_t p = PartAt(base, obj, kList1, i);
    S8(base, p + kPartVisible, 1);
    S32(base, p + kPartColour, 0xFFFFFFFFu);
    SF(base, p + kPartScale, 1), SF(base, p + kPartScale + 4, 1);
    SF(base, p + kPartOffset, 0), SF(base, p + kPartOffset + 4, 0), SF(base, p + kPartTurn, 0);
    if (i) S32(base, p + kPartFlags, kBoxTouch | in->kind->attack_element);
  }
  ListBody(base, obj);
  PlayAnim(base, obj, *in->kind, 0);
  Touch(base, obj, *in, in->kind->touch);
  S8(base, obj + kGravity, in->kind->gravity && !in->kind->hangs ? 1 : 0);
  Activate(base, obj, *in);
}
// The shots to make: its own are made right here, where the game makes an enemy's shots; the list is for the game's own
SLOT(21, GetShotQueue) {
  const uint32_t obj = ctx.r3.u32;
  if (Instance* in = Find(obj); in && !in->orders.empty()) {
    std::vector<ShotOrder> orders;
    orders.swap(in->orders);
    const uint32_t owner = L32(base, in->standin + kStandinHandle);
    for (const ShotOrder& o : orders) Fire(ctx, base, in->kind, in->mount, owner, o);
  }
  R3(obj + kShotList);
}
// A boss: its fight starts when a player is in its room, and ends with it
SLOT(13, TakeBossStart) {
  const uint32_t obj = ctx.r3.u32;
  if (L8(base, obj + kBoss) && !L8(base, obj + kDead) && L8(base, obj + kTargetRoom) == L8(base, obj + kRoom)) S8(base, obj + kBossStart, 1);
  R3(L8(base, obj + kBossStart));
}
void BossOver(PPCContext& ctx, uint8_t* base, uint32_t at) {
  const uint32_t obj = ctx.r3.u32;
  if (L8(base, obj + kBoss) && L8(base, obj + kDead)) S8(base, obj + at, 1);
  R3(L8(base, obj + at));
}
SLOT(14, TakeBossEvent63) { BossOver(ctx, base, kBossMusic); }
SLOT(35, GetFlag65) { BossOver(ctx, base, kBossOver); }
SLOT(38, GetLinkedTarget) { R3(0u); }
SLOT(93, s93) { R3(0u); }
SLOT(103, GetSoundBankName) { R3(0u); }
SLOT(92, GetResourcePath) {
  R3(ctx.r4.u32 ? 0u : L32(base, ctx.r3.u32 + kNameAt) + static_cast<uint32_t>(strlen(
                           reinterpret_cast<const char*>(GuestAt(base, L32(base, ctx.r3.u32 + kNameAt))))) + 1);
}
SLOT(22, TakeVoice) {
  const uint32_t obj = ctx.r3.u32;
  R3(L32(base, obj + kVoice));
  S32(base, obj + kVoice, 0xFFFFFFFFu);
}
#define TAKE(n, name, data, pending) \
  SLOT(n, name) { S8(base, ctx.r3.u32 + pending, 0); R3(ctx.r3.u32 + data); }
TAKE(65, TakeHeadPoint, 640, 684)
TAKE(67, TakeWallPoint, 648, 685)
TAKE(69, TakeFeetPoint, 656, 686)
TAKE(71, TakeSpriteBoxReq, 664, 687)
TAKE(73, TakeRectBox, 668, 688)
SLOT(99, ClearSoundQueue252) { Clear(base, ctx.r3.u32, 252); }
SLOT(100, ClearSoundQueue236) { Clear(base, ctx.r3.u32, 236); }
SLOT(101, ClearSoundQueue220) { Clear(base, ctx.r3.u32, 220); }
SLOT(102, ClearStopQueue268) { Clear(base, ctx.r3.u32, 268); }
SLOT(98, ClearAllSoundQueues) {
  for (uint32_t v : {252u, 220u, 236u, 268u}) Clear(base, ctx.r3.u32, v);
}
SLOT(104, PopRectShape) { R3(Pop(base, ctx.r3.u32, 396, 36, 412, ctx.r4.u32) ? 1u : 0u); }
SLOT(105, PopCircleShape) { R3(Pop(base, ctx.r3.u32, 416, 32, 432, ctx.r4.u32) ? 1u : 0u); }
SLOT(106, PopQuadShape) { R3(Pop(base, ctx.r3.u32, 436, 52, 452, ctx.r4.u32) ? 1u : 0u); }
SLOT(107, ClearShapes) {
  for (uint32_t v : {396u, 416u, 436u}) Clear(base, ctx.r3.u32, v), S32(base, ctx.r3.u32 + v + 16, 0);
}
SLOT(146, SetResists) {  // 22 bytes by value
  S64(base, ctx.r3.u32 + kResists, ctx.r4.u64);
  S64(base, ctx.r3.u32 + kResists + 8, ctx.r5.u64);
  S32(base, ctx.r3.u32 + kResists + 16, static_cast<uint32_t>(ctx.r6.u64 >> 32));
  S16(base, ctx.r3.u32 + kResists + 20, static_cast<uint16_t>(ctx.r6.u64 >> 16));
}
SLOT(158, GetResists) { std::memmove(GuestAt(base, ctx.r3.u32), GuestAt(base, ctx.r4.u32 + kResists), kResistBytes); }
SLOT(172, PushPart1State) {
  const uint32_t p = PartAt(base, ctx.r3.u32, kList1, ctx.r4.u32);
  S32(base, p + kPartFlip, ctx.r5.u32);
  S8(base, p + kPartVisible, ctx.r6.u8);
  S32(base, p + 4, ctx.r7.u32);
  S32(base, p + 8, ctx.r8.u32);
  S8(base, p + kPartDone, ctx.r9.u8);
  S32(base, p + 12, ctx.r10.u32);
}
SLOT(173, PushPart2State) {
  const uint32_t p = PartAt(base, ctx.r3.u32, kList2, ctx.r4.u32);
  S32(base, p + kPartFlip, ctx.r5.u32);
  S8(base, p + kPartVisible, ctx.r6.u8);
  S32(base, p + 12, ctx.r7.u32);
}
SLOT(204, Get_part2_104) { R3(L16(base, PartAt(base, ctx.r3.u32, kList2, ctx.r4.u32) + 104) ? 1u : 0u); }
SLOT(226, AddPart1) { AddPart(ctx, base, ctx.r3.u32, kList1, ctx.r4.u32, ctx.r5.u8, ctx.r6.u32); }
SLOT(227, AddPart2) { AddPart(ctx, base, ctx.r3.u32, kList2, ctx.r4.u32, 0, ctx.r5.u32); }
void TakePartEvent(PPCContext& ctx, uint8_t* base, uint32_t list) {
  const uint32_t p = PartAt(base, ctx.r3.u32, list, ctx.r4.u32);
  S16(base, ctx.r5.u32, L16(base, p + 94));
  S32(base, ctx.r6.u32, L32(base, p + 96));
  R3(L8(base, p + 100));
  S8(base, p + 101, 0);
}
SLOT(257, TakePart1Event) { TakePartEvent(ctx, base, kList1); }
SLOT(287, TakePart2Event) { TakePartEvent(ctx, base, kList2); }
SLOT(259, Part1Count) { R3(PartCount(base, ctx.r3.u32, kList1)); }
SLOT(288, Part2Count) { R3(PartCount(base, ctx.r3.u32, kList2)); }
SLOT(302, ShouldSync) {
  constexpr uint32_t kMask[] = {17572, 17576, 17580, 17584, 17568, 17588};  // by phase; 9: always
  const uint32_t phase = ctx.r4.u32;
  R3(phase == 9 || (phase < 6 && (L32(base, ctx.r3.u32 + kMask[phase]) & ctx.r5.u32)) ? 1u : 0u);
}
#undef TAKE
#undef R3
#undef SLOT

constexpr PPCFunc* kTable[kSlots] = {
    &slot_0, &slot_1, &slot_2, &slot_3, &slot_4, &slot_5, &slot_6, &slot_7, &slot_8, &slot_9,
    &slot_10, &slot_11, &slot_12, &slot_13, &slot_14, &slot_15, &slot_16, &slot_17, &slot_18, &slot_19,
    &slot_20, &slot_21, &slot_22, &slot_23, &slot_24, &slot_25, &slot_26, &slot_27, &slot_28, &slot_29,
    &slot_30, &slot_31, &slot_32, &slot_33, &slot_34, &slot_35, &slot_36, &slot_37, &slot_38, &slot_39,
    &slot_40, &slot_41, &slot_42, &slot_43, &slot_44, &slot_45, &slot_46, &slot_47, &slot_48, &slot_49,
    &slot_50, &slot_51, &slot_52, &slot_53, &slot_54, &slot_55, &slot_56, &slot_57, &slot_58, &slot_59,
    &slot_60, &slot_61, &slot_62, &slot_63, &slot_64, &slot_65, &slot_66, &slot_67, &slot_68, &slot_69,
    &slot_70, &slot_71, &slot_72, &slot_73, &slot_74, &slot_75, &slot_76, &slot_77, &slot_78, &slot_79,
    &slot_80, &slot_81, &slot_82, &slot_83, &slot_84, &slot_85, &slot_86, &slot_87, &slot_88, &slot_89,
    &slot_90, &slot_91, &slot_92, &slot_93, &slot_94, &slot_95, &slot_96, &slot_97, &slot_98, &slot_99,
    &slot_100, &slot_101, &slot_102, &slot_103, &slot_104, &slot_105, &slot_106, &slot_107, &slot_108, &slot_109,
    &slot_110, &slot_111, &slot_112, &slot_113, &slot_114, &slot_115, &slot_116, &slot_117, &slot_118, &slot_119,
    &slot_120, &slot_121, &slot_122, &slot_123, &slot_124, &slot_125, &slot_126, &slot_127, &slot_128, &slot_129,
    &slot_130, &slot_131, &slot_132, &slot_133, &slot_134, &slot_135, &slot_136, &slot_137, &slot_138, &slot_139,
    &slot_140, &slot_141, &slot_142, &slot_143, &slot_144, &slot_145, &slot_146, &slot_147, &slot_148, &slot_149,
    &slot_150, &slot_151, &slot_152, &slot_153, &slot_154, &slot_155, &slot_156, &slot_157, &slot_158, &slot_159,
    &slot_160, &slot_161, &slot_162, &slot_163, &slot_164, &slot_165, &slot_166, &slot_167, &slot_168, &slot_169,
    &slot_170, &slot_171, &slot_172, &slot_173, &slot_174, &slot_175, &slot_176, &slot_177, &slot_178, &slot_179,
    &slot_180, &slot_181, &slot_182, &slot_183, &slot_184, &slot_185, &slot_186, &slot_187, &slot_188, &slot_189,
    &slot_190, &slot_191, &slot_192, &slot_193, &slot_194, &slot_195, &slot_196, &slot_197, &slot_198, &slot_199,
    &slot_200, &slot_201, &slot_202, &slot_203, &slot_204, &slot_205, &slot_206, &slot_207, &slot_208, &slot_209,
    &slot_210, &slot_211, &slot_212, &slot_213, &slot_214, &slot_215, &slot_216, &slot_217, &slot_218, &slot_219,
    &slot_220, &slot_221, &slot_222, &slot_223, &slot_224, &slot_225, &slot_226, &slot_227, &slot_228, &slot_229,
    &slot_230, &slot_231, &slot_232, &slot_233, &slot_234, &slot_235, &slot_236, &slot_237, &slot_238, &slot_239,
    &slot_240, &slot_241, &slot_242, &slot_243, &slot_244, &slot_245, &slot_246, &slot_247, &slot_248, &slot_249,
    &slot_250, &slot_251, &slot_252, &slot_253, &slot_254, &slot_255, &slot_256, &slot_257, &slot_258, &slot_259,
    &slot_260, &slot_261, &slot_262, &slot_263, &slot_264, &slot_265, &slot_266, &slot_267, &slot_268, &slot_269,
    &slot_270, &slot_271, &slot_272, &slot_273, &slot_274, &slot_275, &slot_276, &slot_277, &slot_278, &slot_279,
    &slot_280, &slot_281, &slot_282, &slot_283, &slot_284, &slot_285, &slot_286, &slot_287, &slot_288, &slot_289,
    &slot_290, &slot_291, &slot_292, &slot_293, &slot_294, &slot_295, &slot_296, &slot_297, &slot_298, &slot_299,
    &slot_300, &slot_301, &slot_302, &slot_303, &slot_304, &slot_305, &slot_306, &slot_307, &slot_308,
};

std::string GuestText(const uint8_t* b, uint32_t a) {
  constexpr size_t kMost = 1024;  // (a module path; past it: not one)
  const char* s = reinterpret_cast<const char*>(GuestAt(b, a));
  const size_t n = strnlen(s, kMost);
  return n < kMost ? std::string(s, n) : std::string();
}

// This launch's table, made for its first script enemy; 0: no thunks or no memory
uint32_t TableFor(PPCContext& ctx, uint8_t* base) {
  State& g = G();
  std::lock_guard lock(g.table_mu);
  if (g.table || !g.have_thunks) return g.table;
  const uint32_t t = Allocate(ctx, base, 4 * kSlots);
  if (!t) return 0;
  for (uint32_t i = 0; i < kSlots; ++i) S32(base, t + 4 * i, g.thunks[i]);
  return g.table = t;
}

}  // namespace

// ---- Body
uint64_t Body::instance() const { return inst_.id; }
const Kind& Body::kind() const { return *inst_.kind; }
uint32_t Body::standin() const { return inst_.standin; }
uint32_t Body::handle() const { return L32(base_, inst_.standin + kStandinHandle); }
uint16_t Body::net_id() const { return L16(base_, inst_.standin + kStandinNetId); }
float Body::x() const { return LF(base_, obj_ + kX); }
float Body::y() const { return LF(base_, obj_ + kY); }
float Body::home_x() const { return inst_.home_x; }
float Body::home_y() const { return inst_.home_y; }
float Body::vx() const { return LF(base_, obj_ + kVx); }
float Body::vy() const { return LF(base_, obj_ + kVy); }
void Body::SetVelocity(float vx, float vy) {
  SF(base_, obj_ + kVx, vx);
  SF(base_, obj_ + kVy, vy);
}
void Body::SetPosition(float x, float y) {
  SF(base_, obj_ + kX, x);
  SF(base_, obj_ + kY, y);
  wall_[0] = wall_[1] = ledge_[0] = ledge_[1] = -1;   // (asked again from there)
}
// (the game keeps the handle of a player who is gone, and gives the point 0, 0 then: sub_822438F0. hodai_engine.cpp asks
//  the same)
bool Body::HasTarget() const { return target_x() != 0 || target_y() != 0; }
float Body::target_x() const { return LF(base_, obj_ + kTargetX); }
float Body::target_y() const { return LF(base_, obj_ + kTargetY); }
int Body::room() const { return L8(base_, obj_ + kRoom); }
int Body::home_room() const { return inst_.home_room; }
int Body::target_room() const { return L8(base_, obj_ + kTargetRoom); }
int Body::facing() const { return inst_.facing; }
void Body::SetFacing(int dir) {
  if (dir) Face(base_, obj_, inst_, dir);
}
float Body::hp() const { return LF(base_, obj_ + kHp); }
float Body::max_hp() const { return LF(base_, obj_ + kMaxHp); }
void Body::SetHp(float hp) {
  if (hp > 0)
    SF(base_, obj_ + kHp, std::min(hp, max_hp()));
  else
    Kill();
}
bool Body::OnFloor() const { return !L8(base_, obj_ + kAirborne); }
bool Body::WallAhead(int dir) const {
  int8_t& hit = wall_[dir > 0];
  if (hit < 0) {
    hit = 0;
    if (inst_.kind->has_box && L32(base_, kStage)) {
      Map map(ctx_, base_);
      const hodgame::Points p = PointsOf(*inst_.kind);
      hit = hodgame::wall_ahead(map, x(), y(), dir > 0 ? 1 : -1, p, hodgame::push_up(map, x(), y(), p));
    }
  }
  return hit;
}
bool Body::LedgeAhead(int dir) const {
  int8_t& hit = ledge_[dir > 0];
  if (hit < 0) {
    hit = 0;
    if (inst_.kind->has_box && L32(base_, kStage)) {
      Map map(ctx_, base_);
      const hodgame::Points p = PointsOf(*inst_.kind);
      double line = 0;
      const bool has = hodgame::feet_line(p, &line);
      hit = hodgame::ledge_ahead(map, x(), y(), dir > 0 ? 1 : -1, p, has, line, OnFloor(), !OnFloor() && vy() < 0);
    }
  }
  return hit;
}
int Body::FootSide() const {
  if (!inst_.kind->has_box || !L32(base_, kStage)) return 0;
  Map map(ctx_, base_);
  return hodgame::foot_side(map, x(), y(), PointsOf(*inst_.kind));
}
double Body::gravity_scale() const { return hodgame::gravity_k(LF(base_, inst_.standin + kStandinGravity)); }
void Body::SetGravity(bool on) { S8(base_, obj_ + kGravity, on ? 1 : 0); }
bool Body::gravity() const { return L8(base_, obj_ + kGravity) != 0; }
void Body::SetWalls(bool on) {
  if (on == inst_.walls) return;
  if (on) return AskBox(base_, obj_, inst_);
  inst_.walls = false;
  S8(base_, obj_ + kRectPending, 0);
  S8(base_, obj_ + kBoxOffPending, 1);
}
bool Body::walls() const { return inst_.walls; }
void Body::SetTouch(bool on) {
  if (on != inst_.touch) Touch(base_, obj_, inst_, on);
}
bool Body::touch() const { return inst_.touch; }
void Body::SetAttackBoxes(bool on) {
  if (inst_.kind->attack_box && PartCount(base_, obj_, kList1) > 1) S32(base_, PartAt(base_, obj_, kList1, 1) + kPartFlags, on ? kBoxTouch | inst_.kind->attack_element : 0);
}
void Body::Play(int anim) {
  if (anim >= 0 && static_cast<size_t>(anim) < inst_.kind->anims.size())
    PlayAnim(base_, obj_, *inst_.kind, static_cast<uint32_t>(anim));
}
int Body::anim() const {
  return PartCount(base_, obj_, kList1) ? static_cast<int>(L32(base_, PartAt(base_, obj_, kList1, 0) + kPartAnim)) : 0;
}
int Body::anim_frame() const {
  return PartCount(base_, obj_, kList1) ? static_cast<int>(L32(base_, PartAt(base_, obj_, kList1, 0) + 8) & 0xFFFF) : 0;
}
bool Body::AnimDone() const {
  if (!PartCount(base_, obj_, kList1)) return true;
  const uint32_t p = PartAt(base_, obj_, kList1, 0);
  return !L8(base_, p + kPartMode) && !L8(base_, p + kPartRestart) && L8(base_, p + kPartDone);
}
void Body::Show(bool visible) {
  for (uint32_t i = 0; i < BodyPictures(base_, obj_, *inst_.kind); ++i) S8(base_, PartAt(base_, obj_, kList1, i) + kPartVisible, visible ? 1 : 0);
}
void Body::SetOffset(float x, float y) {
  for (uint32_t i = 0; i < BodyPictures(base_, obj_, *inst_.kind); ++i) {
    const uint32_t p = PartAt(base_, obj_, kList1, i);
    SF(base_, p + kPartOffset, std::clamp(x, -4096.f, 4096.f));
    SF(base_, p + kPartOffset + 4, std::clamp(y, -4096.f, 4096.f));
  }
}
void Body::SetOpacity(double percent) {
  if (PartCount(base_, obj_, kList1))
    S8(base_, PartAt(base_, obj_, kList1, 0) + kPartColour + 3, static_cast<uint8_t>(std::clamp(percent, 0.0, 100.0) * 2.55 + 0.5));
}
void Body::SetRotation(double degrees) {
  for (uint32_t i = 0; i < BodyPictures(base_, obj_, *inst_.kind); ++i)
    SF(base_, PartAt(base_, obj_, kList1, i) + kPartTurn, std::fmod(degrees, 360.0) * kDegree);
}
void Body::SetScale(double size) {
  for (uint32_t i = 0; i < BodyPictures(base_, obj_, *inst_.kind); ++i) {
    const uint32_t p = PartAt(base_, obj_, kList1, i);
    SF(base_, p + kPartScale, std::clamp(size, 0.0, 16.0));
    SF(base_, p + kPartScale + 4, std::clamp(size, 0.0, 16.0));
  }
}
bool Body::hard() const { return L8(base_, obj_ + kHard) != 0; }
bool Body::InWater() const {
  if (!L32(base_, kStage)) return false;
  ctx_.r3.s64 = Whole(x()), ctx_.r4.s64 = Whole(y());
  sub_823C2340(ctx_, base_);
  return ctx_.r3.u8 != 0;
}
bool Body::SeesTarget() const {
  if (!HasTarget()) return false;
  Frame f(ctx_, base_);
  // (from a free cell of its body to the target, as today's enemy engines ask it)
  Map map(ctx_, base_);
  hodgame::SightLine l;
  if (!hodgame::sight_line(map, x(), y(), inst_.kind->has_box ? PointsOf(*inst_.kind) : hodgame::Points(), target_x(), target_y(), &l))
    return false;
  if (!std::isfinite(l.way) || l.spot()) return true;
  SF(base_, f.at, static_cast<float>(l.x)), SF(base_, f.at + 4, static_cast<float>(l.y));
  SF(base_, f.at + 8, static_cast<float>(l.dx)), SF(base_, f.at + 12, static_cast<float>(l.dy));
  ctx_.r3.u64 = f.at, ctx_.r4.u64 = f.at + 8;
  sub_8224E890(ctx_, base_);
  return l.clear(ctx_.f1.f64);
}
bool Body::RoomEdges(float* left, float* right) const {
  const uint32_t stage = L32(base_, kStage), header = stage ? L32(base_, stage + kStageHeader) : 0,
                 cells = stage ? L32(base_, stage + kStageCells) : 0;
  if (!header || !cells) return false;
  const int w = L16(base_, header + 4), h = L16(base_, header + 6);
  // (its feet may stand in the floor's row: a little above them first)
  for (const float up : {8.f, 32.f, 0.f}) {
    const float px = x(), py = y() - up;
    if (!(px >= 0 && py >= 0 && px < w * 16.f && py < h * 16.f)) continue;
    const int cx = static_cast<int>(px / 16), cy = static_cast<int>(py / 16);
    const auto room_at = [&](int c) { return L8(base_, cells + 2 * static_cast<uint32_t>(cy * w + c)); };
    const uint8_t room = room_at(cx);
    if (!room) continue;
    int a = cx, b = cx;
    while (a > 0 && room_at(a - 1) == room) --a;
    while (b < w - 1 && room_at(b + 1) == room) ++b;
    *left = a * 16.f, *right = (b + 1) * 16.f;
    return true;
  }
  return false;
}
uint32_t Body::Random() const {
  const uint32_t key = L32(base_, obj_ + kKey);
  if (key == 0xFFFFFFFFu) return 0;
  ctx_.r3.u64 = key;
  sub_825C0818(ctx_, base_);
  return ctx_.r3.u32;
}
void Body::PlaySound(uint32_t id) {
  ctx_.r3.u64 = id, ctx_.r4.s64 = Whole(x()), ctx_.r5.s64 = Whole(y());
  sub_82250AD8(ctx_, base_);
}
void Body::PlayVoice(uint32_t entry) {
  if (entry >= hodsnd::kSoundTableN) return;
  const uint32_t name = hodsnd::kSoundTable + entry * hodsnd::kSoundTableRec;
  if (!hodsnd::voice_entry_ok(base_, name, [](uint32_t, uint32_t) { return true; })) return;
  ctx_.r3.u64 = name, ctx_.r4.s64 = Whole(x()), ctx_.r5.s64 = Whole(y()), ctx_.r6.u64 = 0;   // (0: only while the stage runs)
  sub_82239218(ctx_, base_);
}
// The dust of the game's Axe Knight with another animation
void Body::Effect(uint32_t anim, double ahead, double down) {
  const float ex = static_cast<float>(x() + ahead * facing()), ey = static_cast<float>(y() + down);
  const uint32_t heap = L32(base_, kHeaps + kEffectHeap);
  if (!heap) return;
  Frame f(ctx_, base_);
  const uint32_t t = f.at, handle = t + 0x28;
  SF(base_, t, ex), SF(base_, t + 4, ey);
  SF(base_, t + 8, 0.5), SF(base_, t + 0xC, 0.25), SF(base_, t + 0x10, 0.8);
  S32(base_, t + 0x14, 0xFFFFFFFFu), SF(base_, t + 0x18, 0), S32(base_, t + 0x1C, anim);
  SF(base_, t + 0x20, ex), SF(base_, t + 0x24, ey), S32(base_, handle, 0xFFFFFFFFu);
  ctx_.r3.u64 = heap, ctx_.r4.u64 = kEffectBytes, ctx_.r5.u64 = 0;
  sub_825FC4B0(ctx_, base_);
  const uint32_t o = ctx_.r3.u32;
  if (!o) return;
  ctx_.r3.u64 = o, ctx_.r4.u64 = t, ctx_.r5.u64 = 0, ctx_.f1.f64 = 65535.0;
  sub_8222DD18(ctx_, base_);
  ctx_.r3.u64 = o, ctx_.r4.u64 = t + 0x20;
  sub_8223F8C8(ctx_, base_);
  ctx_.r3.u64 = handle, ctx_.r4.u64 = o;
  sub_822328E8(ctx_, base_);
  if (L32(base_, handle) != 0xFFFFFFFFu) return;
  ctx_.r3.u64 = o, ctx_.r4.u64 = 1;
  sub_82543130(ctx_, base_);
}
void Body::Play(const Sound& s) {
  if (s.game >= 0) return PlaySound(static_cast<uint32_t>(s.game));
  const Kind& k = *inst_.kind;
  if (s.own < 0 || static_cast<size_t>(s.own) >= k.sounds.size()) return;
  char cue[64];
  if (!hodsnd::cue_name(cue, sizeof cue, k.sound_bank.c_str(), s.own)) return;
  Frame f(ctx_, base_);
  std::memcpy(GuestAt(base_, f.at), cue, std::strlen(cue) + 1);
  ctx_.r3.u64 = f.at, ctx_.r4.s64 = Whole(x()), ctx_.r5.s64 = Whole(y()), ctx_.r6.u64 = 0;   // (0: only while the stage runs)
  sub_82239218(ctx_, base_);   // (a bank that is not here yet: silence)
}
void Body::Shoot(size_t shot, double speed, double degrees, const float* at, double wait) {
  const Kind& k = *inst_.kind;
  if (shot >= k.shots.size() || !std::isfinite(speed) || !std::isfinite(degrees)) return;
  const Shot& s = k.shots[shot];
  const double a = degrees * kDegree, most = hodgame::kJumpSpeedMax;
  // (straight up, down or ahead: exactly, as today's enemies' own sine)
  const double quarter = std::fmod(degrees, 180.0), ahead = std::fabs(quarter) == 90 ? 0 : std::cos(a), up = quarter == 0 ? 0 : std::sin(a);
  ShotOrder o;
  o.shot = shot;
  o.left = facing() < 0;
  o.x = static_cast<float>(x() + static_cast<double>(facing()) * (at ? at[0] : s.x));
  o.y = static_cast<float>(y() + static_cast<double>(at ? at[1] : s.y));
  o.vx = static_cast<float>(std::clamp(facing() * speed * ahead, -most, most));
  o.vy = static_cast<float>(std::clamp(-speed * up, -most, most));
  o.power = LF(base_, obj_ + kPower), o.second = LF(base_, obj_ + kPower2);
  o.target = L32(base_, obj_ + kTargetHandle);
  o.wait = static_cast<float>(wait);
  inst_.orders.push_back(o);
  Play(s.sound);
}
void Body::ShootOfGame(uint32_t type, uint32_t id, uint32_t argument, float x, float y, float vx, float vy) {
  const auto bits = [](float v) { return std::bit_cast<uint32_t>(v); };
  const uint32_t r[15] = {bits(x), bits(y), bits(vx), bits(vy), type, id, facing() < 0 ? 1u : 0u, 0, argument, L32(base_, obj_ + kPower), 0x4000002Au,
                          L32(base_, obj_ + kPower2)};
  Push(ctx_, base_, obj_ + kShotList, r, 15);
}
void Body::AttackBox(float l, float t, float r, float b) {
  const auto bits = [](float v) { return std::bit_cast<uint32_t>(v); };
  const auto fit = [](float v) { return std::clamp(v, -32768.f, 32768.f); };
  if (!std::isfinite(l) || !std::isfinite(t) || !std::isfinite(r) || !std::isfinite(b)) return;
  const uint32_t rec[9] = {bits(fit(std::min(l, r))), bits(fit(std::min(t, b))), bits(fit(std::max(l, r))), bits(fit(std::max(t, b))), bits(-1), bits(-1),
                           kBoxEnemy | kBoxTouch | inst_.kind->attack_element, L32(base_, obj_ + kPower), L32(base_, obj_ + kPower2)};
  Push(ctx_, base_, obj_ + kRectList, rec, 9);
}
bool Body::PictureBox(uint32_t n, float box[4]) {
  if (!PartCount(base_, obj_, kList1)) return false;
  const uint32_t p = PartAt(base_, obj_, kList1, 0);
  S8(base_, p + kPartWantsBoxes, 1);   // (the game gives them before each think from now on)
  const uint32_t first = L32(base_, p + kPartHitboxes + 4), last = L32(base_, p + kPartHitboxes + 8);
  if (!first || last < first || (last - first) / 16 <= n) return false;
  const uint32_t q = first + 16 * n;
  const double l = LF(base_, q), t = LF(base_, q + 4), r = LF(base_, q + 8), b = LF(base_, q + 12), a = LF(base_, p + kPartTurn);
  const double c = std::isfinite(a) ? std::cos(a) : 1, s = std::isfinite(a) ? std::sin(a) : 0;
  double lo_x = 1e30, hi_x = -1e30, lo_y = 1e30, hi_y = -1e30;
  for (int i = 0; i < 4; ++i) {
    const double px = i & 1 ? r : l, py = i & 2 ? b : t, x = px * c + py * s, y = py * c - px * s;
    lo_x = std::min(lo_x, x), hi_x = std::max(hi_x, x), lo_y = std::min(lo_y, y), hi_y = std::max(hi_y, y);
  }
  box[0] = static_cast<float>(lo_x), box[1] = static_cast<float>(lo_y), box[2] = static_cast<float>(hi_x), box[3] = static_cast<float>(hi_y);
  return true;
}
void SetLetGo(const LetGoCalls& calls) { g_let_go = calls; }
bool Body::LetGo(size_t row, const float* at) {
  const Kind& k = *inst_.kind;
  if (row >= k.lets_go.size() || !g_let_go.let_go) return false;
  const LetsGo& r = k.lets_go[row];
  const double px = x() + static_cast<double>(facing()) * (at && std::isfinite(at[0]) ? at[0] : r.x),
               py = y() + static_cast<double>(at && std::isfinite(at[1]) ? at[1] : r.y);
  if (!(std::fabs(px) < 1e6) || !(std::fabs(py) < 1e6)) return false;
  return g_let_go.let_go(net_id(), row, static_cast<int32_t>(std::lround(px)), static_cast<int32_t>(std::lround(py)), facing() < 0);
}
int Body::LetGoAlive(size_t row) const { return row < inst_.kind->lets_go.size() && g_let_go.alive ? g_let_go.alive(net_id(), row) : 0; }
size_t Body::parts() const { return inst_.parts.size(); }
void Body::PartMove(size_t i, float x, float y, const double* degrees) {
  if (i >= inst_.parts.size() || !std::isfinite(x) || !std::isfinite(y) || (degrees && !std::isfinite(*degrees))) return;
  PartLook& l = inst_.parts[i].look;
  l.x = std::clamp(x, -4096.f, 4096.f), l.y = std::clamp(y, -4096.f, 4096.f);
  if (degrees) {
    const double d = std::fmod(*degrees, 360.0);
    l.turn = static_cast<float>(d < 0 ? d + 360 : d);
  }
  PutPart(base_, obj_, inst_, i);
  PartAnim(base_, obj_, inst_, i, PartAnimOf(inst_.parts[i]), false);
}
void Body::PartShow(size_t i, bool on) {
  if (i < inst_.parts.size()) inst_.parts[i].look.shown = on, PutPart(base_, obj_, inst_, i);
}
void Body::PartOpacity(size_t i, double percent) {
  if (i < inst_.parts.size() && std::isfinite(percent)) inst_.parts[i].look.opacity = static_cast<float>(std::clamp(percent, 0.0, 100.0)), PutPart(base_, obj_, inst_, i);
}
void Body::PartHarmless(size_t i, bool on) {
  if (i < inst_.parts.size()) inst_.parts[i].look.harmless = on, PutPart(base_, obj_, inst_, i);
}
void Body::PartPlay(size_t i, int anim) {
  if (i >= inst_.parts.size() || inst_.parts[i].kind->turned > 1 || anim < 0 || static_cast<size_t>(anim) >= inst_.kind->anims.size()) return;
  inst_.parts[i].look.anim = anim;
  PartAnim(base_, obj_, inst_, i, anim, true);
}
void Body::PartMend(size_t i) {
  if (i >= inst_.parts.size()) return;
  Instance::Part& p = inst_.parts[i];
  inst_.mine[i] = {++p.look.round, 0};
  p.theirs = 0, p.hit = p.broke = false;
  PutPart(base_, obj_, inst_, i);
}
float Body::part_hp(size_t i) const { return i < inst_.parts.size() ? inst_.parts[i].set : 0; }
const PartLook* Body::part(size_t i) const { return i < inst_.parts.size() ? &inst_.parts[i].look : nullptr; }
bool Body::PartHit(size_t i) const { return i < inst_.parts.size() && inst_.parts[i].hit; }
bool Body::PartBroken(size_t i) const { return i < inst_.parts.size() && inst_.parts[i].broke; }
const std::vector<Dealt>& Body::PartsMine() {
  for (size_t i = 0; i < inst_.parts.size(); ++i) {
    Instance::Part& p = inst_.parts[i];
    const float now = LF(base_, DescOf(base_, obj_, *inst_.kind, i) + kBodyHp);
    const float off = std::min(p.given - now, p.set);   // (a blow stronger than what the game had leaves less than none there)
    p.hit = p.set > 0 && off > 0, p.broke = false;
    if (p.hit) inst_.mine[i].hp += off;
    else if (p.given == GivenOf(base_, obj_, p.set)) continue;   // (its enemy's most is another one now: given anew)
    PutPart(base_, obj_, inst_, i);
    p.broke = p.hit && !(p.set > 0);
  }
  return inst_.mine;
}
void Body::PartsTheirs(const std::vector<float>& hp) {
  for (size_t i = 0; i < inst_.parts.size() && i < hp.size(); ++i) {
    Instance::Part& p = inst_.parts[i];
    if (hp[i] == p.theirs) continue;
    const float was = p.set;
    p.theirs = hp[i];
    PutPart(base_, obj_, inst_, i);
    if (p.set < was) p.hit = true, p.broke = p.broke || !(p.set > 0);
  }
}
std::vector<PartLook> Body::PartsGive() const {
  std::vector<PartLook> out;
  for (const Instance::Part& p : inst_.parts) out.push_back(p.look);
  return out;
}
void Body::PartsTake(const std::vector<PartLook>& looks) {
  if (looks.size() != inst_.parts.size()) return;
  for (size_t i = 0; i < looks.size(); ++i) {
    Instance::Part& p = inst_.parts[i];
    const bool other = looks[i].anim != p.look.anim && p.kind->turned <= 1;
    if (looks[i].round != p.look.round) inst_.mine[i] = {looks[i].round, 0}, p.theirs = 0;
    p.look = looks[i];
    if (p.look.anim < 0 || static_cast<size_t>(p.look.anim) >= inst_.kind->anims.size()) p.look.anim = -1;   // (another PC's word)
    PutPart(base_, obj_, inst_, i);
    PartAnim(base_, obj_, inst_, i, PartAnimOf(p), other);
  }
}
void Body::Kill() { inst_.kill = true; }

void SetBrain(Brain* brain) { g_brain.store(brain, std::memory_order_release); }
void SetLog(void (*sink)(const std::string& line)) { g_log.store(sink, std::memory_order_release); }

void Install(const std::function<uint32_t(PPCFunc*)>& thunk) {
  State& g = G();
  std::unordered_map<uint32_t, std::unique_ptr<Instance>> gone;
  {
    std::unique_lock lock(g.mu);
    gone.swap(g.live);
    g.standins.clear();
    g.standin_count.store(0, std::memory_order_relaxed);
  }
  for (const auto& [obj, in] : gone) Forget(*in);
  std::lock_guard lock(g.table_mu);
  g.table = 0;
  g.have_thunks = true;
  for (int i = 0; i < kSlots && g.have_thunks; ++i) g.have_thunks = (g.thunks[i] = thunk(kTable[i])) != 0;
  {
    std::lock_guard banks(B().mu);
    B().of.clear();
  }
  InstallShots(thunk);
  if (!g.have_thunks) Log("script enemies: off for this start (no room for their functions): they are left out of stages");
}

static bool HangingStandin(uint32_t standin);
static bool ObjectStandin(uint32_t standin);
static bool BreakStandin(uint32_t standin);

uint32_t Make(PPCContext& ctx, uint8_t* base, uint32_t standin, uint32_t path) {
  if (!path) return 0;
  const std::string text = GuestText(base, path), record = RecordOfPath(text);
  const std::string mount = text.substr(0, text.find(':'));
  // (a mount's number is no package's number: the game counts them up. Its own table says which package has which)
  auto kind = record.empty() ? nullptr : KindOf(record, [&](uint32_t package) {
    const uint32_t mounts = L32(base, kMounts);
    if (!mounts) return false;
    ctx.r3.u64 = mounts, ctx.r4.u64 = package;
    sub_8259B9C0(ctx, base);
    return ctx.r3.u32 && GuestText(base, ctx.r3.u32) == mount;
  });
  if (!kind) return 0;
  if (Brain* brain = g_brain.load(std::memory_order_acquire); brain && kind->has_script) brain->Prepare(kind);
  const uint32_t table = TableFor(ctx, base);
  const uint32_t bytes = (kBaseBytes + static_cast<uint32_t>(record.size() + 1 + kind->sprite.size() + 1) + 7) & ~7u;
  const uint32_t obj = table ? Allocate(ctx, base, bytes) : 0;
  if (!obj) {
    // (without functions Install has said so)
    if (table || G().have_thunks) Log("script enemies: " + kind->id + " could not be made: no memory left");
    return 0;
  }
  Construct(base, obj, bytes, table);
  if (kind->boss) S8(base, obj + kBoss, 1);   // (asked for right after this)
  std::memcpy(GuestAt(base, obj + kBaseBytes), record.c_str(), record.size() + 1);
  std::memcpy(GuestAt(base, obj + kBaseBytes + static_cast<uint32_t>(record.size()) + 1), kind->sprite.c_str(), kind->sprite.size() + 1);
  S32(base, obj + kNameAt, obj + kBaseBytes);
  auto in = std::make_unique<Instance>();
  in->id = g_next.fetch_add(1);
  in->kind = std::move(kind);
  in->standin = standin;
  in->mount = mount;
  const bool object = in->kind->object, hangs = in->kind->hangs;
  {
    std::unique_lock lock(G().mu);
    // the first of its kind again (a new stage, or the last one is gone): its sound bank is looked for afresh. The game
    // unloads banks with the stage, and a bank that is still there is not loaded twice (hodai_sound.h want_load)
    const auto same = [&](const auto& one) { return one.second->kind == in->kind; };
    if (!in->kind->sounds.empty() && std::none_of(G().live.begin(), G().live.end(), same)) {
      std::lock_guard banks(B().mu);
      B().of.erase(in->kind);
    }
    in.swap(G().live[obj]);
    if (in) DropStandin(in->standin, obj);
    G().standins[standin] = obj;
    G().standin_count.store(G().standins.size(), std::memory_order_relaxed);
  }
  if (hangs) g_hangs.store(&HangingStandin, std::memory_order_release);
  if (object) g_is_object.store(&ObjectStandin, std::memory_order_release), g_break_object.store(&BreakStandin, std::memory_order_release);
  if (in) Forget(*in);   // (an enemy that was here and never ended)
  return obj;
}

bool AnyStandin() { return G().standin_count.load(std::memory_order_relaxed) != 0; }
bool IsStandin(uint32_t enemy) {
  if (!AnyStandin()) return false;
  std::shared_lock lock(G().mu);
  return G().standins.count(enemy) != 0;
}
static Instance* ObjectOf(uint32_t standin) {   // (G().mu held)
  const auto it = G().standins.find(standin);
  if (it == G().standins.end()) return nullptr;
  const auto at = G().live.find(it->second);
  return at != G().live.end() && at->second->kind->object ? at->second.get() : nullptr;
}
static bool HangingStandin(uint32_t standin) {
  if (!standin || !AnyStandin()) return false;
  std::shared_lock lock(G().mu);
  const auto it = G().standins.find(standin);
  if (it == G().standins.end()) return false;
  const auto at = G().live.find(it->second);
  return at != G().live.end() && at->second->kind->hangs;
}
static bool ObjectStandin(uint32_t standin) {
  if (!standin || !AnyStandin()) return false;
  std::shared_lock lock(G().mu);
  return ObjectOf(standin) != nullptr;
}
static bool BreakStandin(uint32_t standin) {
  if (!standin || !AnyStandin()) return false;
  std::shared_lock lock(G().mu);
  Instance* in = ObjectOf(standin);
  return in && !in->died && !in->broken.exchange(true);
}

size_t Alive() {
  std::shared_lock lock(G().mu);
  return G().live.size();
}

PPCFunc* SlotForTest(int slot) { return slot >= 0 && slot < kSlots ? kTable[slot] : nullptr; }

}  // namespace hod::scriptenemy
