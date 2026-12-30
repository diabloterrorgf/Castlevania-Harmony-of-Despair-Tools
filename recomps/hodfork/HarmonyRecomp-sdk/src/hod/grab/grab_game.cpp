// openhod: enemies held and thrown by a player, the game side (grab_game.h; HoD Tools
// docs/research/OPENHOD_ENEMY_GRAB.md §1.2, §1.3).
//
// - The drain: the stage task's update entry (hook stage_update, as spawn_game.cpp's), only while the stage plays.
//   Grabs, throws and releases happen here; the holder's hit lock is read here.
// - The step: HeldThinkStep, inside the enemy's own base think on its worker, with the holder's final place of the frame
//   (players move before the enemies think). It writes the place, the class's own places of its sprites and a speed of 0;
//   the think goes on behind it with the game's sprite placing and touch query.
// - Nothing is written to classes, vtables or records; the speed and the sprites' play words are given back at the end.
#include "grab_game.h"
#include "../guestaddr.h"

#include <algorithm>
#include <atomic>
#include <bit>
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <format>
#include <mutex>
#include <string>
#include <string_view>

#include <rex/ppc/call.h>

#include "../../online/game/game.h"
#include "../../online/game/room.h"
#include "../api/model/model.h"
#include "../api/model/model_game.h"
#include "../behaviour/bh_guestcall.h"
#include "../bus.h"
#include "../collision.h"
#include "../levelrules/lr_mem.h"
#include "../net/netpos.h"
#include "../scriptenemy/standins.h"
#include "../spawn/spawn.h"
#include "grab_switch.h"

// HOD_PORT_TEST builds the file for src/hod/tests/test_grab_game.cpp: the guest base, the function lookup, the log and
// the test grab's value are the test's.
#if defined(HOD_PORT_TEST)
namespace hod::grab::test {
uint8_t* Base();
PPCFunc* FindFunction(uint32_t guest);
void LogSink(const std::string& line);
const std::string* TestGrabWord();
}  // namespace hod::grab::test
#else
#include <rex/kernel/guest_memory.h>
#include <rex/kernel/memory_view.h>
#include <rex/kernel/title_runtime.h>
#include <rex/logging/log_category.h>
#include "../levelrules/levelrules.h"   // (the kind file and the feature gate: BootSwitches)
#endif

namespace hod::grab {
namespace {

namespace m = ::hod::api::model;

constexpr uint32_t kTaskBlockAt = 72, kBlockStateAt = 32;   // (spawn_game.cpp)
constexpr uint32_t kEnemyMgr = 0x8291D8F4;   // the enemy manager: +20 / +24 the handle list

// An enemy (ENEMY_AI.md §4.1)
constexpr uint32_t kHandle = 4, kX = 88, kY = 92, kVx = 128, kVy = 132, kHp = 152, kRecord = 192, kBoss = 236;
constexpr uint32_t kSprites = 260, kStarted = 278, kActive = 279, kGravityByte = 285, kCollisionByte = 293;
constexpr uint32_t kHead = 304, kWall = 320, kFeet = 400, kHeadCount = 424, kWallCount = 428, kFeetCount = 432;
constexpr uint32_t kBodyRecord = 452, kDying = 466, kStoned = 544, kRect = 668;
// The point homing shots fly to and its numbers stand at; a class that sets it itself (the byte) does so in its extras
constexpr uint32_t kOwnAim = 0xF378, kAim = 0xF37C;
constexpr uint32_t kGlasya = 0x821E4238;   // Glasya Labolas' class (BeamOut)
constexpr uint32_t kPlayWord = 76;     // a sprite's play mode: 1 forward, 2 backward, else still
constexpr uint32_t kKillEntry = 0x5C;  // the class's death at HP 0, as the base think calls it
constexpr uint32_t kExtrasEntry = 0x6C;   // the class's per-frame extras (r3 the enemy, f1 the frame time), as the base update
// A net point (ClassRule::net_from, net_to): the start offset its think works out on the first eased frame (the zero
// point = not yet) and the end point (the "no point" = none), both two floats; the game's own two constants, as Death's
// receive and think read them (822C5AC8, 822BA9A0, 822B9C70: `lis -32109` +6272 and +6848, .bss filled at boot; Brauner's
// 82270530 the same)
constexpr uint32_t kZeroPoint = 0x82931880, kNoPoint = 0x82931AC0;
// What a lethal hit does for its maker before the death (82246DF0 from loc_82247838): the record's EXP to the stage's
// total and to the save, the kill to the player's character, the killer on the enemy
constexpr uint32_t kExp = 24, kStageExp = 688, kKiller = 568, kKillerShot = 572;
constexpr uint32_t kFnGiveExp = 0x82223E70, kFnCountKill = 0x82248D48;
// A box asks for what hits it (r3 a 16-byte answer, zeroed; r4 the record's number, r5 what for: the enemy's +468, 1
// when that is 0x40000000): the enemy's own hit handler runs inside. As Menace's think calls it (8229FA3C)
constexpr uint32_t kFnAskHits = 0x823C4E00, kAskFor = 468;
// A DLC enemy: the exe's stand-in, its module's object, and its hit boxes when it has more than the body record (begin,
// end: 52 bytes each, the first word a box: its record's number, +28 it is broken)
constexpr uint32_t kStandIn = 0x821E1960, kModule = 0xF3D8, kBoxes = 0xF3A8, kBoxesEnd = 0xF3AC;
// The Puppet Master: his state and its step, done byte and timers as his state setter 822AFBD8 starts one
constexpr uint32_t kPupState = 0xF3A8, kPupStep = 0xF3AC, kPupDone = 0xF3B8, kPupTimer = 0xF3C0, kPupAway = 0xF5B8;
constexpr uint32_t kPupHand = 0xF5D8, kPupHand2 = 0xF5DC, kPupPull = 0xF658, kPupFlies = 5;
// A player
constexpr uint32_t kPx = 0x8D4, kPy = 0x8D8, kPCtrl = 0x924, kPLocal = 0x930, kPBottom = 0x98C, kPHitLock = 0x9A0;
constexpr uint32_t kCtrlStats = 0x58, kCtrlLeft = 0x250, kCtrlInput = 0x2C0, kStatsHp = 4;

// (game thread: the stage hooks)
struct Game {
  bus::Owner* owner = nullptr;
  Scripts scripts;
  std::atomic<bool> in_stage{false};   // (InfoOf reads it on any thread)
  uint32_t held_buttons = 0;   // the debug grab's
};
Game& G() {
  static Game* g = new Game();   // never destroyed: a game worker may still call in at exit
  return *g;
}

#if defined(HOD_PORT_TEST)
void Log(const std::string& line) { test::LogSink(line); }
uint8_t* Base() { return test::Base(); }
PPCFunc* FindFunction(uint32_t guest) { return test::FindFunction(guest); }
#else
void Log(const std::string& line) { REXLOG_INFO("openhod: grab: {}", line); }

uint8_t* Base() {
  auto* memory = REX_GUEST_MEMORY();
  if (!memory) return nullptr;
  return memory->GetView().TranslateVirtual<uint8_t*>(0x82000000) - 0x82000000;
}
PPCFunc* FindFunction(uint32_t guest) {
  auto* runtime = REX_RUNTIME();
  if (!runtime) return nullptr;
  const auto fn = runtime->FindFunction(guest);
  return fn ? *fn : nullptr;
}
#endif

// Fields of a live object (the caller has it from the entity table or runs inside its own think)
uint32_t U32(const uint8_t* b, uint32_t a) {
  uint32_t v;
  std::memcpy(&v, ::hod::GuestAt(b, a), 4);
  return _byteswap_ulong(v);
}
void Put(uint8_t* b, uint32_t a, uint32_t v) {
  v = _byteswap_ulong(v);
  std::memcpy(::hod::GuestAt(b, a), &v, 4);
}
float F32(const uint8_t* b, uint32_t a) { return std::bit_cast<float>(U32(b, a)); }
void PutF(uint8_t* b, uint32_t a, float v) { Put(b, a, std::bit_cast<uint32_t>(v)); }

// ---- the enemy
std::string NameOf(const uint8_t* b, uint32_t obj) {
  const uint32_t rec = U32(b, obj + kRecord);
  if (!m::IsGuestPtr(rec)) return {};
  const char* n = reinterpret_cast<const char*>(b + rec + 0x50);
  return std::string(n, strnlen(n, 32));
}

// The authors' switch for this enemy (grab_switch.h): its placement's row, else its type's (by its record's UUID)
Allow AllowOf(const uint8_t* b, uint32_t obj, const std::string& name) {
  if (!sw::On()) return Allow::kDefault;
  const Allow placed = sw::PlacedOf(U32(b, obj + kHandle));
  if (placed != Allow::kDefault || name.empty()) return placed;
  ::hod::spawn::Record rec;
  return ::hod::spawn::RecordOf(name, &rec) && rec.has_uuid ? sw::TypeOf(rec.uuid) : Allow::kDefault;
}

// Its row: its class's, or its module's (DlcRuleOf); null: none
const ClassRule* RuleAt(const uint8_t* b, uint32_t obj) {
  const uint32_t vt = U32(b, obj);
  if (vt == kStandIn) {
    const uint32_t mo = U32(b, obj + kModule), mvt = m::IsGuestPtr(mo) ? U32(b, mo) : 0;
    if (m::IsGuestPtr(mvt))
      if (const ClassRule* c = DlcRuleOf(U32(b, mvt + 20), U32(b, mvt + 24), U32(b, mvt + 332))) return c;
  }
  return RuleOf(vt);
}
// Where its row's offsets count from
uint32_t Own(const uint8_t* b, uint32_t obj, const ClassRule& c) { return c.dlc ? U32(b, obj + kModule) : obj; }
// One of a DLC enemy's boxes can be touched
bool AnyBox(const uint8_t* b, uint32_t obj) {
  const uint32_t from = U32(b, obj + kBoxes), to = U32(b, obj + kBoxesEnd);
  if (!m::IsGuestPtr(from) || to < from || to - from > 52 * 64) return false;
  for (uint32_t at = from; at < to; at += 52) {
    const uint32_t box = U32(b, at);
    if (m::IsGuestPtr(box) && U32(b, box) != 0xFFFFFFFFu && !b[box + 28]) return true;
  }
  return false;
}

EnemyFacts FactsOf(const uint8_t* b, uint32_t obj) {
  EnemyFacts f;
  f.vtable = U32(b, obj);
  // (honeb, the Bone Pillar: on that list for its net ids, no boss; its class is not checked: kParts)
  const std::string name = NameOf(b, obj);
  f.boss = b[obj + kBoss] != 0 || (::hod::spawn::IsBossName(name) && !name.starts_with("honeb"));
  f.started = b[obj + kStarted] != 0 && b[obj + kActive] != 0;
  f.body = U32(b, obj + kBodyRecord) != 0xFFFFFFFFu || (f.vtable == kStandIn && AnyBox(b, obj));
  f.dying = b[obj + kDying] != 0;
  f.stoned = b[obj + kStoned] != 0;
  const ClassRule* c = f.rule = RuleAt(b, obj);
  if (c) {
    const uint32_t own = Own(b, obj, *c), state = c->state_at ? U32(b, own + c->state_at) : 64;
    const auto in = [&](uint64_t states) { return state < 64 && (states >> state & 1) != 0; };
    f.busy = (c->busy_at && (U32(b, own + c->busy_at) & c->busy_mask) != 0) || (in(c->states_busy) && (!c->on_at || b[own + c->on_at])) ||
             (c->ground_at && !b[obj + c->ground_at]);
    f.intro = (c->intro_at && (U32(b, own + c->intro_at) & c->intro_mask) == 0) || in(c->states_intro);
    if (c->fn_at) {
      const uint32_t fn = U32(b, own + c->fn_at);
      const auto is = [&](const auto& fns) { return fn && std::find(fns.begin(), fns.end(), fn) != fns.end(); };
      f.busy = f.busy || is(c->fns_busy), f.intro = f.intro || !fn || is(c->fns_intro);
    }
    f.body = f.body || c->bodied;
    if (c->shown_at) {
      const uint32_t v = b[obj + c->shown_at];
      f.body = (c->shown_half ? v << 8 | b[obj + c->shown_at + 1] : v) >= c->shown_min;
    }
    f.body = f.body || (c->near_at && b[obj + c->near_at]);
  }
  f.allow = AllowOf(b, obj, name);
  return f;
}

// The furthest a boss's own feet or wall point may lie from its place, px: more is no point. Menace's feet lie 386 to
// 498 px under his (his think sets them from his model each frame, 822A6688, and the game puts him on them, 82243EA8)
constexpr float kFurthestPoint = 1024;

Body BodyOf(const uint8_t* b, uint32_t obj) {
  if (const ClassRule* c = RuleAt(b, obj); c && c->stand) {
    int feet = c->stand, half = c->half;
    const auto furthest = [&](uint32_t at, uint32_t count_at, uint32_t most, int* to) {
      float v = 0;
      for (uint32_t i = 0, n = std::min(U32(b, obj + count_at), most); i < n; i++) v = std::max(v, std::fabs(F32(b, obj + at + 8 * i)));
      if (v >= 8 && v <= kFurthestPoint) *to = static_cast<int>(v);
    };
    if (c->own_points) furthest(kFeet + 4, kFeetCount, 3, &feet), furthest(kWall, kWallCount, 11, &half);
    return BodyOfRect(-half, -32, half, feet + 1);
  }
  Body o;
  const auto read = [&](uint32_t at, uint32_t count_at, auto& out) {
    const int n = static_cast<int>(std::min<uint32_t>(U32(b, obj + count_at), static_cast<uint32_t>(out.size())));
    for (int i = 0; i < n; i++) {
      out[i] = {F32(b, obj + at + 8 * i), F32(b, obj + at + 8 * i + 4)};
      if (!std::isfinite(out[i].x) || !std::isfinite(out[i].y) || std::fabs(out[i].x) > 512 || std::fabs(out[i].y) > 512)
        return 0;
    }
    return n;
  };
  o.nfeet = read(kFeet, kFeetCount, o.feet);
  o.nwall = read(kWall, kWallCount, o.wall);
  o.nhead = read(kHead, kHeadCount, o.head);
  for (int i = 0; i < o.nwall; i++) o.wall[i].x = std::fabs(o.wall[i].x);
  if (o.nfeet && o.nwall && o.nhead) return o;
  // (a class without points of its own, the flyers: from its rectangle)
  int l = static_cast<int32_t>(U32(b, obj + kRect)), t = static_cast<int32_t>(U32(b, obj + kRect + 4));
  int r = static_cast<int32_t>(U32(b, obj + kRect + 8)), u = static_cast<int32_t>(U32(b, obj + kRect + 12));
  if (l < -256 || t < -256 || r > 256 || u > 256 || r - l < 4 || u - t < 4 || l > 0 || r < 0 || t > 0 || u < 0)
    l = t = -12, r = u = 12;
  return BodyOfRect(l, t, r, u);
}

// The sprites of list +260 (count), and one of them
uint32_t Sprites(const uint8_t* b, uint32_t obj, uint32_t list, uint32_t* first) {
  const uint32_t from = U32(b, obj + list + 4), to = U32(b, obj + list + 8);
  if (!m::IsGuestPtr(from) || to < from || to - from > 4 * 64) return 0;
  *first = from;
  return (to - from) / 4;
}

void SavePlay(const uint8_t* b, uint32_t obj, Entry* e) {
  uint32_t first = 0;
  const uint32_t n = std::min<uint32_t>(Sprites(b, obj, kSprites, &first), static_cast<uint32_t>(e->parts.size()));
  for (uint32_t i = 0; i < n; i++) {
    const uint32_t part = U32(b, first + 4 * i);
    if (m::IsGuestPtr(part)) e->parts[e->nparts++] = {part, U32(b, part + kPlayWord)};
  }
}
// still: the saved sprites stand still (again each step: the un-stone writes 1). Else they get their play word back,
// but for a stoned enemy, whose un-stone gives it back. Only sprites the enemy still has.
void Play(uint8_t* b, uint32_t obj, const Entry& e, bool still) {
  if (!e.nparts || (!still && b[obj + kStoned])) return;
  uint32_t first = 0;
  const uint32_t n = Sprites(b, obj, kSprites, &first);
  for (uint32_t i = 0; i < n; i++) {
    const uint32_t part = U32(b, first + 4 * i);
    for (int k = 0; k < e.nparts; k++)
      if (e.parts[k].part == part) Put(b, part + kPlayWord, still ? 0 : e.parts[k].play);
  }
}

// The enemy at x, y, the places its class keeps for its sprites with it
void Place(uint8_t* b, uint32_t obj, float x, float y) {
  const float dx = x - F32(b, obj + kX), dy = y - F32(b, obj + kY);
  PutF(b, obj + kX, x), PutF(b, obj + kY, y);
  if (b[obj + kOwnAim]) PutF(b, obj + kAim, F32(b, obj + kAim) + dx), PutF(b, obj + kAim + 4, F32(b, obj + kAim + 4) + dy);
  const ClassRule* c = RuleOf(U32(b, obj));
  if (!c) return;
  for (uint32_t i = 0; i < c->parts; i++)
    for (uint32_t at = obj + c->parts_at + i * c->parts_stride, end = at + 24; at < end; at += 8)
      PutF(b, at, F32(b, at) + dx), PutF(b, at + 4, F32(b, at + 4) + dy);
  if (c->spot_at) PutF(b, obj + c->spot_at, F32(b, obj + c->spot_at) + dx), PutF(b, obj + c->spot_at + 4, F32(b, obj + c->spot_at + 4) + dy);
  if (!c->points_at) return;
  uint32_t first = 0;
  const uint32_t n = Sprites(b, obj, c->points_list, &first);
  for (uint32_t i = static_cast<uint32_t>(c->points_skip), k = 0; i < n; i++, k++) {
    const uint32_t at = obj + c->points_at + k * c->points_stride;
    PutF(b, at, F32(b, at) + dx), PutF(b, at + 4, F32(b, at + 4) + dy);
  }
}

// Its model (ClassRule::model_at): the whole pixel its planted foot stands on, and its place. Each animation step of the
// game takes the place anew from that pixel (823D0E48)
constexpr uint32_t kModelFoot = 24, kModelPlace = 60;
uint32_t ModelOf(const uint8_t* b, uint32_t obj) {
  const ClassRule* c = RuleOf(U32(b, obj));
  const uint32_t model = c && c->model_at ? U32(b, obj + c->model_at) : 0;
  return m::IsGuestPtr(model) ? model : 0;
}
// Where it lies now. The same for as long as the picture stands still
ModelAt ModelAtOf(const uint8_t* b, uint32_t obj) {
  const uint32_t model = ModelOf(b, obj);
  if (!model) return {};
  const auto sane = [](float v) { return std::isfinite(v) && std::fabs(v) < 1e6f ? v : 0; };
  const auto foot = [&](uint32_t k) {
    return sane(static_cast<float>(static_cast<int32_t>(U32(b, model + kModelFoot + k))) - F32(b, model + kModelPlace + k));
  };
  const auto apart = [&](uint32_t k) { return sane(F32(b, model + kModelPlace + k) - F32(b, obj + kX + k)); };
  ModelAt at;
  at.foot = {foot(0), foot(4)};
  if (RuleOf(U32(b, obj))->model_apart) at.apart = {apart(0), apart(4)};
  return at;
}
// Its model to its place, as it lay at `at`. The game's own call (823CEF60) moves that pixel by whole
// pixels and drops the rest each time: over a hold that is up to a pixel a frame, and he would jump back by all of it
void MoveModel(uint8_t* b, uint32_t obj, const ModelAt& at) {
  const uint32_t model = ModelOf(b, obj);
  if (!model) return;
  const auto move = [&](uint32_t k, float apart, float foot) {
    const float to = F32(b, obj + kX + k) + apart, pixel = to + foot;
    if (!std::isfinite(pixel) || std::fabs(pixel) > 1e6f) return;
    Put(b, model + kModelFoot + k, static_cast<uint32_t>(static_cast<int32_t>(std::lround(pixel))));
    PutF(b, model + kModelPlace + k, to);
  };
  move(0, at.apart.x, at.foot.x), move(4, at.apart.y, at.foot.y);
}

// No net point for its think to ease or snap it to (ClassRule::net_to, net_from): one another
// PC sent before the hold or during it was for the old place. The next one that PC sends is for the new place
void ForgetNetPoint(uint8_t* b, uint32_t obj) {
  const ClassRule* c = RuleOf(U32(b, obj));
  if (!c || !c->net_to) return;
  const auto forget = [&](uint32_t from, uint32_t to) {
    for (uint32_t k = 0; k < 8; k += 4) {
      if (from) Put(b, obj + from + k, c->net_here ? 0 : U32(b, kZeroPoint + k));
      if (to) Put(b, obj + to + k, U32(b, c->net_here ? obj + kX + k : kNoPoint + k));
    }
  };
  forget(c->net_from, c->net_to), forget(c->net_from2, c->net_to2);
}

// The host's choice for its next move is for where it is now (ClassRule::choice_at, choice_to), after MoveModel
void ChoiceHere(uint8_t* b, uint32_t obj) {
  const ClassRule* c = RuleOf(U32(b, obj));
  if (!c) return;
  if (c->choice_at) b[obj + c->choice_at] = 0;
  const uint32_t model = c->choice_own ? 0 : ModelOf(b, obj);
  if (!c->choice_to || (!model && !c->choice_own)) return;
  for (uint32_t k = 0; k < 8; k += 4)
    PutF(b, obj + c->choice_to + k, c->choice_own ? F32(b, obj + kX + k) : static_cast<float>(static_cast<int32_t>(U32(b, model + kModelFoot + k))));
}

// Put down: the room it fights in, and what it waits for (ClassRule::room_at, again), after ChoiceHere
void Settle(uint8_t* b, uint32_t obj) {
  const ClassRule* c = RuleOf(U32(b, obj));
  if (!c) return;
  if (c->room_at) {
    const float x = std::floor(F32(b, obj + kX) / 16), y = std::floor(F32(b, obj + kY) / 16);
    if (x >= 0 && y >= 0 && x < 65536 && y < 65536)
      if (const auto cell = m::Live().Cell(static_cast<uint32_t>(x), static_cast<uint32_t>(y)))
        if (*cell >> 8) b[obj + c->room_at] = 0, b[obj + c->room_at + 1] = static_cast<uint8_t>(*cell >> 8);   // (0: no room)
  }
  // Dullahan is awake (+0xF3A8), as after any hit: on a PC he was never hit on it is 0, and once that PC owns him he would
  // wait for a player in his first room, or play his entrance again (82302B70)
  if (c->again == ClassRule::Again::kDullahan) b[obj + 0xF3A8] = 1;
  if (c->again == ClassRule::Again::kNone || !::online::game::InRoom() || b[obj + c->choice_read]) return;
  // Dullahan waits in command 13 (+0xF3AC): 12 from its first step (+0xF3B4), his rest, at whose end he chooses; without his
  // entrance behind him (+0xF4BE) 1, which begins it (another PC's grab, seen here before it was over). The Final
  // Guard waits in 82310E58 (+0xF448): as just come into it (+0xF44C), where it chooses
  if (c->again == ClassRule::Again::kDullahan && U32(b, obj + 0xF3AC) == 13)
    Put(b, obj + 0xF3AC, b[obj + 0xF4BE] ? 12 : 1), Put(b, obj + 0xF3B4, 0);
  if (c->again == ClassRule::Again::kFinal && U32(b, obj + 0xF448) == 0x82310E58) b[obj + 0xF44C] = 1;
}

// Another PC's grab takes Glasya Labolas as this PC has it, also in the middle of its beam: its extras, which would put
// the beam out (its emitter +0xFEBC, the byte +380), don't run in the hold. Out now, and its time (+0xF3DC) up: its
// extras end the attack after the hold
void BeamOut(uint8_t* b, uint32_t obj) {
  if (U32(b, obj) != kGlasya || U32(b, obj + 0xF3A4) != 6 || U32(b, obj + 0xF3D0) != 4) return;
  if (const uint32_t beam = U32(b, obj + 0xFEBC); m::IsGuestPtr(beam)) b[beam + 380] = 0;
  PutF(b, obj + 0xF3DC, 1000);
}

// The points a DLC enemy's think takes its place from (ClassRule::places_at): it is here now. Kept choices of the host
// (node +8: the record, its place at +8 there as the game packs it, and behind the record as the fork sends it:
// net/dlc/dll_fcmedusa.cpp, only in the official module; a copy's nodes end with the record) were for the old place
void OwnPlaces(uint8_t* b, uint32_t obj) {
  const ClassRule* c = RuleAt(b, obj);
  if (!c || !c->dlc || !c->places_at) return;
  const uint32_t own = Own(b, obj, *c);
  const float x = F32(b, obj + kX), y = F32(b, obj + kY);
  for (uint32_t i = 0; i < c->places; i++) PutF(b, own + c->places_at + 8 * i, x), PutF(b, own + c->places_at + 8 * i + 4, y);
  if (c->ease_at) b[own + c->ease_at] = 0;
  if (!c->queue_at) return;
  constexpr uint32_t kReceive = 0x88B11EA8;   // the official module's vt+332
  const bool wide = U32(b, U32(b, own) + 332) == kReceive;
  const uint32_t end = U32(b, own + c->queue_at + 4);
  uint32_t node = m::IsGuestPtr(end) ? U32(b, end) : end;
  for (int i = 0; i < 64 && node != end && m::IsGuestPtr(node); i++, node = U32(b, node)) {
    Put(b, node + 16, ::hod::net::Pack16(x, y));
    if (wide) ::hod::net::Store(b + node + 28, ::hod::net::NetPos::Encode(x, y));
  }
}

// A hold starts: its one body box again (ClassRule::near_at)
void BodyBox(uint8_t* b, uint32_t obj) {
  if (const ClassRule* c = RuleOf(U32(b, obj)); c && c->near_at) b[obj + c->near_at] = 0;
}

// An enemy a grab leaves where its own think would let it fall through the floor (ClassRule::falls), or from where it
// flies on (flies_back), or that needs something from where it is (after)
void MarkPutDown(uint8_t* b, uint32_t obj) {
  const ClassRule* c = RuleAt(b, obj);
  if (!c || (!c->falls && !c->flies_back && c->after == ClassRule::After::kNone)) return;
  PutDown(U32(b, obj + kHandle), obj);
  // The Puppet Master in a flight: its way is kept as a start and a distance, so he would jump back onto it. From its
  // first step again, as his state setter begins one (his target +0xF598 stays)
  if (c->flies_back && U32(b, obj + kPupState) == kPupFlies) {
    for (uint32_t at : {kPupStep, kPupTimer, kPupPull}) Put(b, obj + at, 0);
    for (uint32_t at : {kPupHand, kPupHand2}) Put(b, obj + at, 0xFFFFFFFF);
    for (uint32_t k = 0; k < 8; k += 4) Put(b, obj + kPupAway + k, U32(b, kZeroPoint + k));
    b[obj + kPupDone] = 0;
  }
}

// ---- a thing (Entry::thing)
// A candle (gimmicks candle 0x821E5BA8 and candleDlc 0x821E5C38, set up by 82381100 and 82383328, their think 82381638):
// +140 its place in the stage's list of gimmicks (82377770), +228 its state (0 its picture loads, 1 whole, 2 breaks in the
// next think: its sound, drop and broken picture; 3, 4 the rest), +240 broken, +241 the other PCs know of it (else its
// think tells them, 823829F8), +244 / +248 its place in whole pixels, +312 / +316 its boxes (24 bytes each, two corners
// at +8 and +16), +324 the point its drop falls from and its light stands at, +360 how hard its pieces fly, +364 which
// way. A hit writes +240, +360 and +364 (82381B30), another PC's news +240, +241 and +364 (823821D0).
constexpr uint32_t kCandleVt = 0x821E5BA8, kCandleDlcVt = 0x821E5C38, kCandleBackVt = 0x821E5CD0;
constexpr uint32_t kThingIndex = 140, kThingState = 228, kThingBroken = 240, kThingTold = 241, kThingX = 244, kThingY = 248;
constexpr uint32_t kThingBoxes = 312, kThingBoxesEnd = 316, kThingSpot = 324, kThingForce = 360, kThingWay = 364;
constexpr uint32_t kThingWhole = 1, kThingBox = 24;
constexpr float kThingMost = 1024;   // px: a box corner further than this from its place is no corner
bool IsCandle(uint32_t vt) { return vt == kCandleVt || vt == kCandleDlcVt; }

// f(address of an x, with its y behind it) for each point of it in the stage: the box corners and the drop's spot
template <class F>
bool EachThingPoint(const uint8_t* b, uint32_t obj, F&& f) {
  const uint32_t from = U32(b, obj + kThingBoxes), to = U32(b, obj + kThingBoxesEnd);
  if (!m::IsGuestPtr(from) || to <= from || (to - from) % kThingBox || to - from > kThingBox * 4096) return false;
  for (uint32_t at = from; at < to; at += kThingBox) f(at + 8), f(at + 16);
  return true;
}
// What it is now, without the grab table and the other PCs (Why::kOk, kInactive, kDying)
bool ReadThing(const uint8_t* b, uint32_t handle, uint32_t obj, Thing* t) {
  *t = Thing{};
  if (!m::IsGuestPtr(obj) || !IsCandle(U32(b, obj)) || U32(b, obj + kHandle) != handle) return false;
  t->handle = handle, t->obj = obj, t->index = U32(b, obj + kThingIndex), t->kind = "candle";
  const uint32_t state = U32(b, obj + kThingState);
  t->why = state > kThingWhole || b[obj + kThingBroken] ? Why::kDying : state < kThingWhole ? Why::kInactive : Why::kOk;
  const float px = static_cast<float>(static_cast<int32_t>(U32(b, obj + kThingX))), py = static_cast<float>(static_cast<int32_t>(U32(b, obj + kThingY)));
  float l = 0, u = 0, r = 0, d = 0;
  bool any = false;
  EachThingPoint(b, obj, [&](uint32_t at) {
    const float x = F32(b, at), y = F32(b, at + 4);
    if (!(std::fabs(x - px) <= kThingMost && std::fabs(y - py) <= kThingMost)) return;
    if (!any) l = r = x, u = d = y, any = true;
    l = std::min(l, x), r = std::max(r, x), u = std::min(u, y), d = std::max(d, y);
  });
  if (!any || r - l < 1 || d - u < 1) l = px - 8, r = px + 8, u = py - 8, d = py + 8;
  t->x = (l + r) / 2, t->y = d, t->w = r - l, t->h = d - u;
  return true;
}
// Its points by whole pixels, so that nothing of it drifts over a long hold
void PlaceThing(uint8_t* b, uint32_t obj, const Entry& e, float x, float y) {
  const auto move = [&](uint32_t at, uint32_t k, float to) {
    if (!std::isfinite(to) || std::fabs(to) > 1e6f) return;
    const int32_t was = static_cast<int32_t>(U32(b, obj + at)), now = static_cast<int32_t>(std::lround(to));
    if (now == was) return;
    const float by = static_cast<float>(now - was);
    Put(b, obj + at, static_cast<uint32_t>(now));
    PutF(b, obj + kThingSpot + k, F32(b, obj + kThingSpot + k) + by);
    EachThingPoint(b, obj, [&](uint32_t p) { PutF(b, p + k, F32(b, p + k) + by); });
  };
  move(kThingX, 0, x + e.model.apart.x), move(kThingY, 4, y + e.model.apart.y);
}
// The game's own break, in its next think: once, whatever came first. Every PC breaks its own copy by the grab's end, so
// the think has nobody to tell
// at, w, h: where it lies now, and its size
void Break(uint8_t* b, uint32_t obj, Point at, float w, float h, float vx) {
  if (b[obj + kThingBroken] || U32(b, obj + kThingState) > kThingWhole) return;   // (0: once its picture is there)
  // Its drop comes out of its light, on a tall lamp far above the part that was asked for room: down into that then
  const float top = at.y + ThingBody(w, h).Top() + 7;
  if (F32(b, obj + kThingSpot + 4) < top) PutF(b, obj + kThingSpot, at.x), PutF(b, obj + kThingSpot + 4, top);
  PutF(b, obj + kThingForce, 0), PutF(b, obj + kThingWay, vx > 0 ? 1.0f : vx < 0 ? -1.0f : 0.0f), PutF(b, obj + kThingWay + 4, 0);
  b[obj + kThingTold] = 1, b[obj + kThingBroken] = 1;
}
Entry EntryOfThing(uint32_t player, const Thing& t, const uint8_t* b, const HoldArgs& a) {
  Entry e;
  e.thing = true, e.enemy = t.handle, e.obj = t.obj, e.player = player, e.hold = a;
  e.flight.x = t.x, e.flight.y = t.y, e.home = {t.x, t.y}, e.w = t.w, e.h = t.h;
  e.model.apart = {static_cast<float>(static_cast<int32_t>(U32(b, t.obj + kThingX))) - t.x,
                   static_cast<float>(static_cast<int32_t>(U32(b, t.obj + kThingY))) - t.y};
  return e;
}
void FinishThing(uint8_t* b, uint32_t obj, const Entry& e, End why) {
  const Point at = !Breaks(e, why) ? e.home : e.free ? Point{e.flight.x, e.flight.y} : Point{e.free_x, e.free_y};
  PlaceThing(b, obj, e, at.x, at.y);
  if (Breaks(e, why)) Break(b, obj, at, e.w, e.h, e.state != State::kThrown ? 0 : e.flight.vx != 0 ? e.flight.vx : e.vx);
  if (Remove(e.serial, why))
    Log(std::format("end thing {:08X} at ({:.1f}, {:.1f}): {}", e.enemy, at.x, at.y, EndText(why)));
}

// The stage's things, noted once when it plays (gimmicks are only made while it loads). `lives` asks the entity table
struct ThingRow {
  uint32_t handle = 0, obj = 0, index = 0;
};
struct ThingList {
  std::mutex mu;
  std::vector<ThingRow> rows;
  bool noted = false;
};
ThingList& Things() {
  static ThingList* t = new ThingList();   // never destroyed: a game worker may still call in at exit
  return *t;
}
void ForgetThings() {
  ThingList& t = Things();
  std::lock_guard<std::mutex> lock(t.mu);
  t.rows.clear(), t.noted = false;
}
constexpr uint32_t kGimmicks = 0x8291D8FC;   // the gimmick manager: +20 / +24 the list of every one the stage placed
void NoteThings(const uint8_t* b) {
  ThingList& t = Things();
  std::lock_guard<std::mutex> lock(t.mu);
  if (t.noted) return;
  t.noted = true;
  const uint32_t mgr = U32(b, kGimmicks), from = m::IsGuestPtr(mgr) ? U32(b, mgr + 20) : 0, to = from ? U32(b, mgr + 24) : 0;
  if (!m::IsGuestPtr(from) || to < from || to - from > 4 * 0x10000) return;
  for (uint32_t at = from; at < to; at += 4) {
    const uint32_t obj = U32(b, at), h = m::IsGuestPtr(obj) ? U32(b, obj + kHandle) : 0;
    if (h && m::Live().EntityOf(h) == obj && IsCandle(U32(b, obj))) t.rows.push_back({h, obj, U32(b, obj + kThingIndex)});
  }
}

// The grab is over and the enemy its own again, at the last free spot
void Finish(uint8_t* b, uint32_t obj, const Entry& e, End why) {
  if (e.thing) return FinishThing(b, obj, e, why);
  if (why != End::kEnemyDied) {
    if (e.free) Place(b, obj, e.flight.x, e.flight.y);
    else Place(b, obj, e.free_x, e.free_y);
    // (a death keeps it: the host's death message puts its point there for the death to ease to)
    MoveModel(b, obj, e.model);
    ForgetNetPoint(b, obj);
    ChoiceHere(b, obj);
    Settle(b, obj);
    OwnPlaces(b, obj);
    MarkPutDown(b, obj);
  }
  const bool flies = b[obj + kGravityByte] == 0;
  PutF(b, obj + kVx, why == End::kEnemyDied ? 0 : e.vx);
  PutF(b, obj + kVy, why == End::kEnemyDied || !flies ? 0 : e.vy);
  Play(b, obj, e, false);
  if (Remove(e.serial, why))
    Log(std::format("end {} handle {:08X} at ({:.1f}, {:.1f}): {}", NameOf(b, obj), e.enemy, F32(b, obj + kX),
                    F32(b, obj + kY), EndText(why)));
}

// ---- the game's collision questions, asked as its enemy code does, from inside the enemy's think
struct GameProbe : Probe {
  PPCContext& ctx;
  uint8_t* base;
  GameProbe(PPCContext& c, uint8_t* b) : ctx(c), base(b) {}
  int Ask(PPCFunc* fn, int x, int y, int n) {
    const uint64_t args[4] = {static_cast<uint64_t>(static_cast<int64_t>(x)), static_cast<uint64_t>(static_cast<int64_t>(y)), 0, 0};
    uint64_t r3 = 0;
    ::hod::behaviour::CallGuest(ctx, base, reinterpret_cast<void (*)(void*, uint8_t*)>(fn), args, n, &r3, nullptr, nullptr,
                                nullptr, nullptr, 0);
    return static_cast<int32_t>(r3);
  }
  int Floor(int x, int y) override { return Ask(&HodFloorProbe_Enemy, x, y, 4); }
  int Ceiling(int x, int y) override { return Ask(&HodCeilProbe_Enemy, x, y, 3); }
  int WallLeft(int x, int y) override { return Ask(&HodWallProbeL_Enemy, x, y, 4); }
  int WallRight(int x, int y) override { return Ask(&HodWallProbeR_Enemy, x, y, 4); }
};

// ---- the holder
bool PlayerAlive(const uint8_t* b, uint32_t p) {
  const uint32_t ctrl = U32(b, p + kPCtrl), stats = m::IsGuestPtr(ctrl) ? U32(b, ctrl + kCtrlStats) : 0;
  return m::IsGuestPtr(stats) && F32(b, stats + kStatsHp) > 0;
}
bool PlayerLeft(const uint8_t* b, uint32_t p) {
  const uint32_t ctrl = U32(b, p + kPCtrl);
  return m::IsGuestPtr(ctrl) && U32(b, ctrl + kCtrlLeft) == 1;
}

void StagePixels(float* w, float* h) {
  const m::MapHeaderView v = m::StageWorldOf(m::Live()).map_view();
  const auto cw = v.width(), ch = v.height();
  *w = cw && ch ? static_cast<float>(*cw * 16) : 0, *h = cw && ch ? static_cast<float>(*ch * 16) : 0;
}

void Call1(PPCContext& ctx, uint8_t* b, uint32_t guest, uint32_t arg) {
  PPCFunc* fn = FindFunction(guest);
  if (!fn) return;
  const uint64_t args[1] = {arg};
  ::hod::behaviour::CallGuest(ctx, b, reinterpret_cast<void (*)(void*, uint8_t*)>(fn), args, 1, nullptr, nullptr, nullptr,
                              nullptr, nullptr, 0, guest);
}
void CallDt(PPCContext& ctx, uint8_t* b, uint32_t guest, uint32_t arg, double dt) {
  PPCFunc* fn = FindFunction(guest);
  if (!fn) return;
  const uint64_t args[1] = {arg};
  ::hod::behaviour::CallGuest(ctx, b, reinterpret_cast<void (*)(void*, uint8_t*)>(fn), args, 1, nullptr, &dt, nullptr,
                              nullptr, nullptr, 0, guest);
}
// The players' hits on an enemy whose own think asks for them (ClassRule::hits_at)
void AskHits(PPCContext& ctx, uint8_t* b, uint32_t obj, const ClassRule& c) {
  PPCFunc* fn = FindFunction(kFnAskHits);
  if (!fn) return;
  const uint32_t what = U32(b, obj + kAskFor);
  // (the answer: below the caller's r1, where nothing is in use; CallGuest's frame starts under it)
  const PPCRegister sp = ctx.r1;
  ctx.r1.u64 = (sp.u32 - 32) & ~15u;
  const uint32_t answer = ctx.r1.u32;
  bool hit = false;
  for (uint32_t list : {c.hits_at, c.hits_then_at}) {
    const uint32_t from = U32(b, obj + list + 4), to = U32(b, obj + list + 8);
    if (hit || !m::IsGuestPtr(from) || to < from || to - from > 4 * 64) continue;
    for (uint32_t at = from; at < to && !hit; at += 4) {
      const uint32_t record = U32(b, at);
      if (record == 0xFFFFFFFFu || b[obj + kDying]) continue;
      for (uint32_t k = 0; k < 16; k += 4) Put(b, answer + k, 0);
      const uint64_t args[3] = {answer, record, what == 0x40000000 ? 1 : what};
      uint64_t r3 = 0;
      ::hod::behaviour::CallGuest(ctx, b, reinterpret_cast<void (*)(void*, uint8_t*)>(fn), args, 3, &r3, nullptr, nullptr,
                                  nullptr, nullptr, 0, kFnAskHits);
      hit = (r3 & 0xFF) != 0;
    }
  }
  ctx.r1 = sp;
}
// The enemy dies as at HP 0 (the base think's own way after poison), as player's kill
void Kill(PPCContext& ctx, uint8_t* b, uint32_t obj, uint32_t player) {
  if (!b[obj + kDying]) {
    const uint32_t rec = U32(b, obj + kRecord), mgr = U32(b, kEnemyMgr);
    if (m::IsGuestPtr(rec) && m::Live().EntityOf(player)) {
      const uint32_t exp = U32(b, rec + kExp);
      if (m::IsGuestPtr(mgr)) {
        Put(b, mgr + kStageExp, U32(b, mgr + kStageExp) + exp);
        Call1(ctx, b, kFnGiveExp, exp);
      }
      Call1(ctx, b, kFnCountKill, player);
    }
    Put(b, obj + kKiller, player), Put(b, obj + kKillerShot, 0);
  }
  PutF(b, obj + kHp, 0);
  Call1(ctx, b, U32(b, U32(b, obj) + kKillEntry), obj);
}

// ---- the drain
void LogEvents(const std::vector<Event>& told) {
  for (const Event& e : told) {
    switch (e.kind) {
      case Event::Kind::kGrabbed: Log(std::format("grabbed {:08X} by {:08X}: damage {}", e.enemy, e.player, e.damage)); break;
      case Event::Kind::kThrown: Log(std::format("thrown {:08X} by {:08X}: damage {}", e.enemy, e.player, e.damage)); break;
      case Event::Kind::kLand:
        Log(std::format("landing {:08X} on the {}: damage {}", e.enemy, SurfaceText(e.surface), e.damage));
        break;
      case Event::Kind::kThrowHit: Log(std::format("hit {:08X} by thrown {:08X}: damage {}", e.target, e.enemy, e.damage)); break;
      case Event::Kind::kEnd: break;   // (Finish said it)
    }
  }
}

// The kit's grab (HOD_TEST_GRAB in the environment; off without it): the backdash button grabs the nearest enemy, then
// throws it. Words in the value: "ride", "release" (the second press puts it down), "bounce", "flat" (no gravity).
const std::string* TestGrab() {
#if defined(HOD_PORT_TEST)
  return test::TestGrabWord();
#else
  static const std::string* on = [] {
    const char* v = std::getenv("HOD_TEST_GRAB");
    return v && *v && std::string_view(v) != "0" ? new std::string(v) : nullptr;
  }();
  return on;
#endif
}
constexpr float kThingGrace = 60.0f;    // s: the same for a thing in the hand (a slow PC's time runs slower; early, it would break)
constexpr float kCopyGrace = 5.0f;      // s: a copy whose end never comes goes this long after its time
constexpr uint32_t kBackdash = 0x200;   // the input block's bit
constexpr float kTestReach = 200;       // px

void TestDrain(uint8_t* b) {
  const std::string& how = *TestGrab();
  const auto has = [&](const char* w) { return how.find(w) != std::string::npos; };
  for (const m::PlayerView& pv : m::Live().Players()) {
    const uint32_t p = pv.addr();
    if (U32(b, p + kPLocal) != 1) continue;
    const uint32_t ctrl = U32(b, p + kPCtrl), in = m::IsGuestPtr(ctrl) ? U32(b, ctrl + kCtrlInput) : 0;
    const uint32_t now = m::IsGuestPtr(in) ? U32(b, in) : 0;
    const bool press = (now & ~G().held_buttons & kBackdash) != 0;
    G().held_buttons = now;
    if (!press) return;
    const uint32_t player = U32(b, p + kHandle);
    Entry e;
    if (OfPlayer(player, &e) && e.state == State::kHeld) {
      if (has("release")) {
        ReleaseHeld(player);
        return;
      }
      ThrowArgs t;
      t.vx = PlayerLeft(b, p) ? -600.0f : 600.0f, t.vy = has("flat") ? 0.0f : -120.0f;
      t.gravity = has("flat") ? 0.0f : 1.0f, t.bounce = has("bounce") ? 0.5f : 0.0f;
      t.throw_damage = 2, t.land_damage = {3, 4, 5}, t.hit_damage = 6, t.target_damage = 7;
      const Why w = Throw(player, t);
      if (w != Why::kOk) Log(std::format("throw refused: {}", WhyText(w)));
      return;
    }
    const float px = F32(b, p + kPx), py = F32(b, p + kPy);
    uint32_t best = 0;
    float near_px = kTestReach;
    const uint32_t mgr = U32(b, kEnemyMgr);
    const uint32_t from = m::IsGuestPtr(mgr) ? U32(b, mgr + 20) : 0, to = from ? U32(b, mgr + 24) : 0;
    for (uint32_t a = from; m::IsGuestPtr(from) && a < to && a - from < 4 * 1024; a += 4) {
      const uint32_t h = U32(b, a), o = m::Live().Enemy(h) ? m::Live().EntityOf(h) : 0;
      if (const ClassRule* c = o ? RuleAt(b, o) : nullptr; c && c->shell) continue;   // (its form stands there)
      if (!o || b[o + kDying]) continue;   // (a body that is dying can stay for many seconds: not in the way of the next one)
      const float d = std::max(std::fabs(F32(b, o + kX) - px), std::fabs(F32(b, o + kY) - py));
      if (d < near_px) best = h, near_px = d;
    }
    if (!best) return Log("no enemy near");
    HoldArgs a;
    a.mode = has("ride") ? Mode::kRide : Mode::kCarry;
    a.x = 0, a.y = -64, a.grab_damage = 1;
    const Why w = GrabEnemy(player, best, a);
    if (w != Why::kOk)
      Log(std::format("refused {} handle {:08X}: {}", NameOf(b, m::Live().EntityOf(best)), best, WhyText(w)));
    return;
  }
}

bus::Result OnStageEnter(bus::HookCall&, void*) {
  Clear();
  ForgetThings();
  sw::NewStage();
  G().in_stage = true, G().held_buttons = 0;
  return bus::Result::kContinue;
}
bus::Result OnStageLeave(bus::HookCall&, void*) {
  if (Any()) Log("the stage ended: everything released");
  Clear();   // (the objects go with the stage: nothing to give back)
  ForgetThings();
  G().in_stage = false;
  return bus::Result::kContinue;
}
// Before everything else of a frame, from the countdown's end on: a faster PC plays already while the camera still pans here,
// and its news (order 10) may name a thing. Every gimmick has its picture before the stage task's state 6 (8247C240)
constexpr uint32_t kStateCounted = 8;
bus::Result OnStageFirst(bus::HookCall& call, void*) {
  if (G().in_stage && !Things().noted)
    if (uint8_t* b = Base())
      if (const uint32_t state = TaskState(b, call.reg(0).u32); state >= kStateCounted && state <= kStatePlaying) NoteThings(b);
  return bus::Result::kContinue;
}
bus::Result OnStageUpdate(bus::HookCall& call, void*) {
  const Scripts& s = G().scripts;
  const bool asked = s.waiting && s.waiting();
  if (AnyPutDown()) KeepPutDown([](uint32_t enemy, uint32_t obj) { return m::Live().EntityOf(enemy) == obj; });
  if (!G().in_stage || (!Any() && !Said() && !Strikes() && !asked && !TestGrab())) return bus::Result::kContinue;
  uint8_t* b = Base();
  if (!b || TaskState(b, call.reg(0).u32) != kStatePlaying) return bus::Result::kContinue;
  for (Entry& e : All()) {
    // (an enemy that is gone without its death's think, or whose think does not run: nobody else would end it)
    const uint32_t obj = m::Live().EntityOf(e.enemy);
    if (obj != e.obj) {
      Remove(e.serial, End::kEnemyDied);
      Log(std::format("end handle {:08X}: {} (gone)", e.enemy, EndText(End::kEnemyDied)));
      continue;
    }
    const uint32_t p = e.state == State::kHeld ? m::Live().EntityOf(e.player) : 0;
    if (!p) continue;   // (the step ends a hold without a player)
    if (e.remote) continue;   // (its own PC sees the hit)
    const bool hurt = PlayerHit(&e, b[p + kPHitLock] != 0);
    Commit(e);
    if (hurt) Finish(b, obj, e, End::kHurt);
  }
  if (TestGrab()) TestDrain(b);
  if (asked) s.drain(b);
  const std::vector<Event> told = TakeEvents();
  LogEvents(told);
  if (s.events) s.events(b, told);
  return bus::Result::kContinue;
}

std::atomic<const Net*> g_net{nullptr};

// The entry of an enemy as it is now
Entry EntryOf(uint8_t* b, uint32_t player, uint32_t enemy, uint32_t obj, const HoldArgs& a) {
  Entry e;
  e.enemy = enemy, e.obj = obj, e.player = player, e.hold = a;
  e.flight.x = F32(b, obj + kX), e.flight.y = F32(b, obj + kY);
  e.vx = F32(b, obj + kVx), e.vy = F32(b, obj + kVy);
  // (a boss's picture always stands still: some of its states wait for one frame of it, which must not pass meanwhile)
  const ClassRule* c = RuleAt(b, obj);
  if (a.freeze || (c && c->boss_open)) SavePlay(b, obj, &e);
  e.model = ModelAtOf(b, obj);
  return e;
}

}  // namespace

uint32_t TaskState(const uint8_t* b, uint32_t task) {
  const uint32_t block = m::IsGuestPtr(task) ? U32(b, task + kTaskBlockAt) : 0;
  return m::IsGuestPtr(block) ? U32(b, block + kBlockStateAt) : 0;
}

void SetScripts(const Scripts& s) { G().scripts = s; }

Why GrabEnemy(uint32_t player, uint32_t enemy, const HoldArgs& a, bool allow_fixed) {
  uint8_t* b = Base();
  if (!b || !G().in_stage) return Why::kNoStage;
  const bool online = ::online::game::InRoom();
  const Net* net = online ? g_net.load(std::memory_order_acquire) : nullptr;
  if (online && !net) return Why::kOnline;
  const m::EnemyView view = m::Live().Enemy(enemy);
  const uint32_t p = m::Live().EntityOf(player), obj = view ? view.addr() : 0;
  if (!p || U32(b, p + kPLocal) != 1 || !PlayerAlive(b, p)) return Why::kNoPlayer;
  if (!obj) return Why::kNotEnemy;
  if (const Why w = Check(FactsOf(b, obj), allow_fixed); w != Why::kOk) return w;
  if (net) {
    if (const Why w = net->may(enemy); w != Why::kOk) return w;
  }
  Entry e = EntryOf(b, player, enemy, obj, a);
  e.hit_lock = b[p + kPHitLock] != 0;
  e.pending = net != nullptr;
  uint32_t serial = 0;
  const Why w = Hold(e, &serial);
  if (w == Why::kOk) ForgetNetPoint(b, obj), ChoiceHere(b, obj), BodyBox(b, obj);
  if (w == Why::kOk)
    Log(std::format("hold {} handle {:08X} at ({:.1f}, {:.1f}), {}", NameOf(b, obj), enemy, e.flight.x, e.flight.y,
                    a.mode == Mode::kRide ? "ride" : "carry"));
  if (w == Why::kOk && net) net->held(serial, enemy);
  return w;
}

bool InfoOf(uint32_t obj, Info* out) {
  uint8_t* b = Base();
  *out = Info{};
  if (!b || !m::IsGuestPtr(obj)) return false;
  const uint32_t h = U32(b, obj + kHandle);
  if (!h || !m::Live().Enemy(h) || m::Live().EntityOf(h) != obj) return false;
  const std::string name = NameOf(b, obj);
  const auto put = [](char (&to)[33], const std::string& s) { std::memcpy(to, s.data(), std::min<size_t>(s.size(), 32)); };
  put(out->record, name);
  if (!name.empty()) put(out->base, ::hod::spawn::BaseOf(name));
  ::hod::spawn::Record rec;
  if (::hod::spawn::RecordOf(name, &rec) && rec.has_uuid) {
    out->has_uuid = true;
    std::memcpy(out->uuid, rec.uuid, 16);
  }
  const EnemyFacts f = FactsOf(b, obj);
  const ClassRule* c = f.rule;
  out->handle = h;
  out->allow = f.allow;
  out->boss = f.boss || (c && c->why == Why::kBoss);
  out->object = ::hod::scriptenemy::IsObject(obj);
  if (const int id = b[obj + 552] << 8 | b[obj + 553]; id != 0xFFFF) out->number = id;
  if (f.started) out->flying = b[obj + kGravityByte] == 0 || b[obj + kCollisionByte] == 0;
  Why w = Check(f);
  // (just taken with a player near, its body box comes with the next one: held all the same)
  if ((w == Why::kOk || w == Why::kHidden) && Copy(h, obj, nullptr)) w = Why::kHeld;
  // (what the enemy is comes first: "boss" stays the answer online too)
  if (w != Why::kBoss && w != Why::kParts && w != Why::kFixed && w != Why::kNotAllowed) {
    if (!G().in_stage) w = Why::kNoStage;
    else if (::online::game::InRoom()) {
      const Net* net = g_net.load(std::memory_order_acquire);
      const Why n = net ? net->may(h) : Why::kOnline;
      if (n != Why::kOk) w = n;
    }
  }
  out->why = w;
  return true;
}

void Spawned(uint8_t* base, uint32_t name, int32_t x, int32_t y, uint32_t handle) {
  namespace lm = ::hod::levelrules::mem;
  if (!sw::On() || !handle || !base || !m::IsGuestPtr(name) || lm::Survival(base)) return;
  char st[32], nm[17] = {};
  lm::StageName(base, st, sizeof st);
  if (!st[0]) return;
  for (uint32_t i = 0; i < 16; i++)
    if (!(nm[i] = static_cast<char>(lm::L8(base, name + i)))) break;
  const Allow a = sw::PlaceOf(st, lm::Difficulty(base), nm, x, y);
  sw::Placed(handle, a);
  if (a != Allow::kDefault)
    Log(std::format("{}: placement {} ({}, {}) handle {:08X}: can be grabbed: {}", static_cast<const char*>(st),
                    static_cast<const char*>(nm), x, y, handle, AllowText(a)));   // (bh_host.cpp logf)
}

#if !defined(HOD_PORT_TEST)
static void KindLog(const char* line) { Log(line); }
void BootSwitches() {
  if (!::hod::levelrules::FeatureNamed("enemy-grab")) return;
  std::string text, why;
  const int r = ::hod::levelrules::KindText("enemy_grab.txt", text);
  if (r == 0) return Log("kinds: enemy_grab off (no enemy_grab.txt)");
  if (r < 0) return Log("kinds: enemy_grab off (enemy_grab.txt can't be read)");
  if (!sw::Parse(text, &why, &KindLog)) return Log("kinds: enemy_grab off (enemy_grab.txt " + why + ")");
  Log(std::format("kinds: enemy_grab on ({} type rows, {} place rows)", sw::TypeRows(), sw::PlaceRows()));
}
#endif

void SetNet(const Net* net) {
  NetNews(net != nullptr);
  g_net.store(net, std::memory_order_release);
}

Why CheckEnemy(uint32_t enemy, bool allow_fixed) {
  uint8_t* b = Base();
  if (!b || !G().in_stage) return Why::kNoStage;
  const m::EnemyView view = m::Live().Enemy(enemy);
  if (!view) return Why::kNotEnemy;
  const Why w = Check(FactsOf(b, view.addr()), allow_fixed);
  return (w == Why::kOk || w == Why::kHidden) && Has(enemy) ? Why::kHeld : w;
}

// Allowed although it belongs to its spot: the asker's PC knows what its author said. Each PC runs Glasya Labolas' fight by
// itself, so his beam here is no reason against it: HoldCopy puts it out (B-fork-grab-glasya-busy-online)
Why CheckForOther(uint32_t enemy) {
  const Why w = CheckEnemy(enemy, true);
  if (w != Why::kBusy) return w;
  const m::EnemyView view = m::Live().Enemy(enemy);
  if (!view || U32(Base(), view.addr()) != kGlasya) return w;
  return Has(enemy) ? Why::kHeld : Why::kOk;
}

// ---- things
namespace {
// With the table and, online, what the others hold
void ThingWhy(Thing* t) {
  if (t->why != Why::kOk) return;
  if (Copy(t->handle, t->obj, nullptr)) return void(t->why = Why::kHeld);
  if (!::online::game::InRoom()) return;
  const Net* net = g_net.load(std::memory_order_acquire);
  t->why = net && net->thing_may ? net->thing_may(t->index) : Why::kOnline;
}
template <class F>
void EachThing(F&& f) {
  uint8_t* b = Base();
  if (!b || !G().in_stage) return;
  std::vector<ThingRow> rows;
  {
    ThingList& l = Things();
    std::lock_guard<std::mutex> lock(l.mu);
    rows = l.rows;
  }
  Thing t;
  Entry e;
  for (const ThingRow& r : rows) {
    if (!ReadThing(b, r.handle, r.obj, &t) || m::LiveFast().EntityOf(r.handle) != r.obj) continue;
    // (a held one's boxes are hidden while its think runs: grab_ports.cpp)
    if (Any() && Copy(r.handle, r.obj, &e) && e.thing) t.x = e.flight.x, t.y = e.flight.y, t.w = e.w, t.h = e.h;
    if (!f(t)) return;
  }
}
}  // namespace

std::vector<Thing> ThingsNear(float x, float y, float hw, float hh) {
  std::vector<Thing> out;
  EachThing([&](Thing& t) {
    if (t.why != Why::kDying && std::fabs(t.x - x) <= hw + t.w / 2 && std::fabs(t.y - t.h / 2 - y) <= hh + t.h / 2) out.push_back(t);
    return true;
  });
  const auto far_px = [&](const Thing& t) { return std::hypot(t.x - x, t.y - t.h / 2 - y); };
  std::stable_sort(out.begin(), out.end(), [&](const Thing& p, const Thing& q) { return far_px(p) < far_px(q); });
  for (Thing& t : out) ThingWhy(&t);
  return out;
}

Why ThingOf(uint32_t handle, Thing* out) {
  uint8_t* b = Base();
  *out = Thing{};
  if (!b || !G().in_stage) return Why::kNoStage;
  const uint32_t obj = handle ? m::Live().EntityOf(handle) : 0;
  if (!obj) return Why::kDying;   // (it broke and is gone)
  if (!ReadThing(b, handle, obj, out)) return Why::kFixed;
  ThingWhy(out);
  return out->why;
}
bool ThingOfIndex(uint32_t index, Thing* out) {
  bool found = false;
  EachThing([&](Thing& t) {
    if (t.index != index) return true;
    if ((found = t.why != Why::kDying)) *out = t;
    return false;
  });
  if (found && out->why == Why::kOk && Copy(out->handle, out->obj, nullptr)) out->why = Why::kHeld;
  return found;
}

Why GrabThing(uint32_t player, uint32_t handle, const HoldArgs& a) {
  uint8_t* b = Base();
  if (!b || !G().in_stage) return Why::kNoStage;
  const bool online = ::online::game::InRoom();
  const Net* net = online ? g_net.load(std::memory_order_acquire) : nullptr;
  if (online && (!net || !net->thing_may)) return Why::kOnline;
  const uint32_t p = m::Live().EntityOf(player);
  if (!p || U32(b, p + kPLocal) != 1 || !PlayerAlive(b, p)) return Why::kNoPlayer;
  Thing t;
  if (const Why w = ThingOf(handle, &t); w != Why::kOk) return w;
  Entry e = EntryOfThing(player, t, b, a);
  e.hit_lock = b[p + kPHitLock] != 0;
  e.pending = net != nullptr;
  uint32_t serial = 0;
  const Why w = Hold(e, &serial);
  if (w != Why::kOk) return w;
  Log(std::format("hold thing {:08X} at ({:.1f}, {:.1f}), {:.0f} x {:.0f}", handle, t.x, t.y, t.w, t.h));
  if (net) net->thing_held(serial, t.index);
  return w;
}

uint32_t HoldThingCopy(uint32_t player, uint32_t index, const HoldArgs& a) {
  uint8_t* b = Base();
  Thing t;
  if (!b || !m::Live().EntityOf(player) || !ThingOfIndex(index, &t) || t.why != Why::kOk) return 0;
  Entry e = EntryOfThing(player, t, b, a);
  e.remote = true;
  uint32_t serial = 0;
  return Hold(e, &serial) == Why::kOk ? serial : 0;
}

void BreakThing(uint32_t index, float x, float y) {
  uint8_t* b = Base();
  Thing t;
  if (!b || !ThingOfIndex(index, &t) || (t.why != Why::kOk && t.why != Why::kInactive)) return;
  PlaceThing(b, t.obj, EntryOfThing(0, t, b, HoldArgs{}), x, y);
  if (!std::isfinite(x) || !std::isfinite(y)) x = t.x, y = t.y;
  Break(b, t.obj, {x, y}, t.w, t.h, 0);
}

bool ThingThinkStep(PPCContext& ctx, uint8_t* base, uint32_t obj, double dt) {
  Entry e;
  if (!Copy(U32(base, obj + kHandle), obj, &e) || !e.thing) return false;
  const auto over = [&](End why) {
    FinishThing(base, obj, e, why);
    return false;   // (the game's own think goes on this frame: a broken one asks for no hits)
  };
  if (base[obj + kThingBroken] || U32(base, obj + kThingState) != kThingWhole) return over(End::kEnemyDied);
  const Body body = ThingBody(e.w, e.h);
  GameProbe probe(ctx, base);
  if (e.state == State::kHeld) {
    const uint32_t p = m::Live().EntityOf(e.player);
    if (!p) return over(End::kLeft);
    if (!e.remote && !PlayerAlive(base, p)) return over(End::kPlayerDied);
    const float px = F32(base, p + kPx), feet = F32(base, p + kPy) + F32(base, p + kPBottom);
    const Point at = CarryPoint(e.hold, px, feet, PlayerLeft(base, p));
    e.flight.x = at.x, e.flight.y = at.y;
    e.free = BodyFree(body, at.x, at.y, probe);
    if (e.free) e.free_x = at.x, e.free_y = at.y;
    // (over its holder's head in a ceiling: let go or thrown it starts where they stand, not where it once stood)
    else if (BodyFree(body, px, feet - 1, probe)) e.free_x = px, e.free_y = feet - 1;
    e.time_left -= static_cast<float>(dt);
    if (!Commit(e)) return false;
    if (e.time_left <= (e.remote ? -kThingGrace : 0)) return over(End::kTime);
  } else {
    float w = 0, h = 0;
    StagePixels(&w, &h);
    if (e.remote) e.time_left -= static_cast<float>(dt);
    else if (TakeStop(e.serial)) return over(End::kHit);
    const Fly f = Move(e.flight, body, w, h, static_cast<float>(dt), probe);
    if (e.remote && f != Fly::kFlying && e.flight.vx != 0) e.vx = e.flight.vx;   // (which way its pieces fly)
    if (e.remote && f != Fly::kFlying) e.flight.vx = e.flight.vy = e.flight.gravity = 0;   // (waits for the holder's END)
    if (f == Fly::kPit) e.free = false;   // (it breaks where it was let go, and its drop can be reached)
    if (!Commit(e)) return false;
    if (e.remote) {
      if (e.time_left <= -kCopyGrace) return over(End::kTime);
    } else {
      Land(e.serial, e.flight);
      if (f != Fly::kFlying) return over(f == Fly::kLanded ? End::kLanded : f == Fly::kWall ? End::kWall : End::kTime);
    }
  }
  PlaceThing(base, obj, e, e.flight.x, e.flight.y);
  return true;
}

uint32_t HoldCopy(uint32_t player, uint32_t enemy, const HoldArgs& a) {
  uint8_t* b = Base();
  if (!b || !G().in_stage || !m::Live().EntityOf(player)) return 0;
  const m::EnemyView view = m::Live().Enemy(enemy);
  // (the other PC checked the enemy; here it only has to run, so its step does)
  if (!view || !b[view.addr() + kStarted] || !b[view.addr() + kActive] || b[view.addr() + kDying]) return 0;
  Entry e = EntryOf(b, player, enemy, view.addr(), a);
  e.hold.grab_damage = 0, e.remote = true;
  uint32_t serial = 0;
  if (Hold(e, &serial) != Why::kOk) return 0;
  ForgetNetPoint(b, view.addr()), ChoiceHere(b, view.addr()), BodyBox(b, view.addr()), BeamOut(b, view.addr());
  return serial;
}

void EndGrab(uint32_t serial, End why) {
  uint8_t* b = Base();
  Entry e;
  if (!b || !OfSerial(serial, &e)) return;
  if (m::Live().EntityOf(e.enemy) == e.obj) Finish(b, e.obj, e, why);
  else Remove(serial, why);
}

void PlaceEnemy(uint32_t enemy, float x, float y) {
  uint8_t* b = Base();
  const m::EnemyView view = m::Live().Enemy(enemy);
  if (!b || !view) return;
  const uint32_t obj = view.addr();
  const ModelAt at = ModelAtOf(b, obj);
  Place(b, obj, x, y), MoveModel(b, obj, at), ChoiceHere(b, obj), Settle(b, obj), OwnPlaces(b, obj), MarkPutDown(b, obj);
}

Why ReleaseHeld(uint32_t player, End why) {
  uint8_t* b = Base();
  Entry e;
  if (!b || !OfPlayer(player, &e) || e.state != State::kHeld) return Why::kNotHeld;
  if (m::Live().EntityOf(e.enemy) == e.obj) Finish(b, e.obj, e, why);
  else Remove(e.serial, why);
  return Why::kOk;
}

bool HeldUpdateStep(PPCContext& ctx, uint8_t* base, uint32_t obj, double dt) {
  // (dying: the game's own update from now on; the think takes it out of the table)
  if (base[obj + kDying] || !Copy(U32(base, obj + kHandle), obj, nullptr)) return false;
  // A class whose extras go on while held (ClassRule::extras_held), as the base update calls them (when +279 is set);
  // what they do to its place and speed, our step in the think puts right again this frame
  const uint32_t vt = U32(base, obj);
  const ClassRule* c = RuleOf(vt);
  if (c && base[obj + kActive]) {
    if (c->extras_held) CallDt(ctx, base, U32(base, vt + kExtrasEntry), obj, dt);
    if (c->held_call) CallDt(ctx, base, c->held_call, obj, dt);
  }
  return true;
}

bool HeldThinkStep(PPCContext& ctx, uint8_t* base, uint32_t obj, double dt) {
  Entry e;
  if (!Copy(U32(base, obj + kHandle), obj, &e)) return false;
  const auto over = [&](End why) {
    Finish(base, obj, e, why);
    return false;   // (the game's own think runs this frame already)
  };
  if (base[obj + kDying]) return over(End::kEnemyDied);
  const ClassRule* c = RuleAt(base, obj);
  const Body body = BodyOf(base, obj);
  GameProbe probe(ctx, base);
  End why = End::kReleased;
  bool ended = false;
  if (e.state == State::kHeld) {
    const uint32_t p = m::Live().EntityOf(e.player);
    if (!p) return over(End::kLeft);
    if (!e.remote && !PlayerAlive(base, p)) return over(End::kPlayerDied);
    if (e.hold.mode == Mode::kCarry) {
      const float feet = F32(base, p + kPy) + F32(base, p + kPBottom);
      Point at = CarryPoint(e.hold, F32(base, p + kPx), feet, PlayerLeft(base, p));
      // (one that stands high above its feet: they stay over the player's, or it would hang in the floor)
      if (c && c->stand) at.y = std::min(at.y, feet - 1 - body.Feet());
      e.flight.x = at.x, e.flight.y = at.y;
      e.free = BodyFree(body, at.x, at.y, probe);
      if (e.free && c && c->keep) {
        float w = 0, h = 0;
        StagePixels(&w, &h);
        e.free = AboveFloor(body, at.x, at.y, h, probe);
      }
      if (e.free) e.free_x = at.x, e.free_y = at.y;
      // A level's own thing over its holder's head in a low ceiling: let go or thrown it starts where they stand (as ThingThinkStep does)
      else if (const float y = feet - 1 - body.Feet(); ::hod::scriptenemy::IsObject(obj) && BodyFree(body, F32(base, p + kPx), y, probe))
        e.free_x = F32(base, p + kPx), e.free_y = y;
    }
    e.time_left -= static_cast<float>(dt);
    if (e.time_left <= (e.remote ? -kCopyGrace : 0)) ended = true, why = End::kTime;
    if (!Commit(e)) return false;
  } else if (e.remote) {
    // The same flight; where it ends it waits for the holder's END
    float w = 0, h = 0;
    StagePixels(&w, &h);
    e.time_left -= static_cast<float>(dt);
    if (Move(e.flight, body, w, h, static_cast<float>(dt), probe) != Fly::kFlying)
      e.flight.vx = e.flight.vy = e.flight.gravity = 0;
    if (!Commit(e)) return false;
    if (e.time_left <= -kCopyGrace) return over(End::kTime);
  } else {
    float w = 0, h = 0;
    StagePixels(&w, &h);
    if (TakeStop(e.serial)) {
      if (StopOnHit(e.flight)) return over(End::kHit);
      Turned(e);
    }
    Fly f = Move(e.flight, body, w, h, static_cast<float>(dt), probe);
    if (f == Fly::kPit && c && c->keep) e.free = false, f = Fly::kTime;   // (ends at its last free spot)
    if (!Commit(e)) return false;
    Land(e.serial, e.flight);
    if (f == Fly::kPit) {
      Place(base, obj, e.flight.x, e.flight.y);
      Finish(base, obj, e, End::kEnemyDied);
      Kill(ctx, base, obj, e.player);
      return false;
    }
    ended = f != Fly::kFlying;
    why = f == Fly::kLanded ? End::kLanded : f == Fly::kWall ? End::kWall : End::kTime;
  }
  if (ended) return over(why);
  Place(base, obj, e.flight.x, e.flight.y);
  MoveModel(base, obj, e.model);   // (its draw finds it there, and a death in the hand too)
  PutF(base, obj + kVx, 0), PutF(base, obj + kVy, 0);
  Play(base, obj, e, true);
  if (c && c->hits_at) AskHits(ctx, base, obj, *c);
  if (c && c->hits_call) CallDt(ctx, base, c->hits_call, obj, dt);
  return true;
}

// ---- after it was put down
namespace {

// Ryukotsuki (ClassRule::After::kHome). While he is away the height of his start point is the floor he stands on, so his
// hops end there and his first burst puts him together there. The first thing that takes him back to his room (his
// vanishing, at an x of his room but the height he was at; his second burst, which ends at the start point) finds his
// start point again, and he is at home
void HomeStep(uint8_t* b, uint32_t obj, uint32_t own, bool fresh, GameProbe& probe) {
  constexpr uint32_t kState = 17600, kStep = 17604, kMoved = 17701, kTimer = 17648, kStartX = 17704, kStartY = 17708, kInAir = 67;
  constexpr uint32_t kHop = 2, kVanish = 3;   // (steps of his first form)
  const uint32_t enemy = U32(b, obj + kHandle), state = U32(b, own + kState), step = U32(b, own + kStep);
  Point home;
  if (!HomeOf(enemy, obj, &home)) SetHome(enemy, obj, home = {F32(b, own + kStartX), F32(b, own + kStartY)});
  const bool vanish = state == 2 && step == kVanish;
  // (taken after his vanishing had moved him: it moves him once more, from here)
  if (fresh && vanish) b[own + kMoved] = 0, PutF(b, own + kTimer, 0);
  const bool vanished = vanish && b[own + kMoved] != 0;
  if (vanished || state >= 7) {
    if (vanished) PutF(b, obj + kY, home.y);
    PutF(b, own + kStartX, home.x), PutF(b, own + kStartY, home.y);
    return DropPutDown(enemy, obj);
  }
  if (fresh) {
    float w = 0, h = 0;
    int row = 0;
    StagePixels(&w, &h);
    if (StandRow(F32(b, obj + kX), F32(b, obj + kY), h, probe, &row)) PutF(b, own + kStartY, static_cast<float>(row));
  } else if ((state == 2 || state == 6) && !(state == 2 && step == kHop) && !b[own + kInAir] && F32(b, obj + kVy) == 0) {
    PutF(b, own + kStartY, F32(b, obj + kY));
  }
}

// R. The Count (ClassRule::After::kRoom): his room is the one he is in now. The point a move of his is on its way to
// comes with it. No room there (no floor, under 6 cells): his old one, where his teleport takes him back to; but his true
// form has none, so it takes any, and a narrow one anew each frame (he hops out of it). True: that is settled
bool RoomStep(uint8_t* b, uint32_t obj, uint32_t own, bool fresh, GameProbe& probe) {
  constexpr uint32_t kForm = 17624, kStep = 17608, kLanded = 2, kTrueForm = 2;
  constexpr int kLeast = 6;
  constexpr uint32_t kState = 17604, kTop = 17732, kFloor = 17736, kLeft = 17740, kRight = 17744, kColumns = 17748;
  constexpr uint32_t kGoal = 17644, kSide = 17704, kWaves = 17804, kWavesAt = 17828;
  constexpr uint32_t kTeleport = 2, kDash = 3, kFlames = 8;
  const uint32_t state = U32(b, own + kState);
  const bool true_form = U32(b, own + kForm) == kTrueForm;
  const float x = F32(b, obj + kX), y = F32(b, obj + kY);
  if (!fresh && !true_form)
    return state == kTeleport && U32(b, own + kStep) >= kLanded && std::fabs(y - static_cast<float>(static_cast<int32_t>(U32(b, own + kFloor)))) < 2;
  // (his flames come from where he cast them, 8 px ahead and 44 up)
  if (fresh && state == kFlames && b[own + kWaves])
    PutF(b, own + kWavesAt, x + (F32(b, own + kSide) < 0 ? -8.0f : 8.0f)), PutF(b, own + kWavesAt + 4, y - 44);
  if (fresh && state == kDash) PutF(b, own + kGoal, x);
  float w = 0, h = 0;
  Room r;
  StagePixels(&w, &h);
  if (!RoomAt(x, y, w, h, probe, &r) || (!true_form && r.Cells() < kLeast)) return false;
  Put(b, own + kTop, static_cast<uint32_t>(r.top)), Put(b, own + kFloor, static_cast<uint32_t>(r.floor));
  Put(b, own + kLeft, static_cast<uint32_t>(r.left)), Put(b, own + kRight, static_cast<uint32_t>(r.right));
  Put(b, own + kColumns, static_cast<uint32_t>((r.right - r.left + 15) / 16 + 1));
  if (state == kTeleport && !true_form) {
    const float to = F32(b, own + kGoal);
    PutF(b, own + kGoal, std::clamp(to, static_cast<float>(r.left + 16), static_cast<float>(r.right - 16)));
  }
  return r.Cells() >= kLeast;
}

}  // namespace

void PutDownStep(PPCContext& ctx, uint8_t* base, uint32_t obj) {
  if (U32(base, obj) != kStandIn || base[obj + kDying]) return;
  const uint32_t enemy = U32(base, obj + kHandle);
  if (!WasPutDown(enemy, obj)) return;
  const ClassRule* c = RuleAt(base, obj);
  if (!c || !c->dlc) return;
  const bool fresh = TakePutDown(enemy, obj);
  const uint32_t own = Own(base, obj, *c);
  GameProbe probe(ctx, base);
  if (c->after == ClassRule::After::kHome) return HomeStep(base, obj, own, fresh, probe);
  if (c->after == ClassRule::After::kRoom && !RoomStep(base, obj, own, fresh, probe)) return;
  DropPutDown(enemy, obj);
}

void Arm(bool title_update) {
  static std::once_flag once;
  if (!title_update) return;   // (the hooks and the addresses are title update 2's)
  std::call_once(once, [] {
    Game& g = G();
    g.owner = bus::RegisterOwner("grab");
    // (order 30: after the run-time spawns' (20), so an enemy made this frame can be taken)
    bus::Subscribe(HookId::StageEnter, g.owner, 30, &OnStageEnter);
    bus::Subscribe(HookId::StageLeave, g.owner, 30, &OnStageLeave);
    bus::Subscribe(HookId::StageUpdate, g.owner, -30, &OnStageFirst);
    bus::Subscribe(HookId::StageUpdate, g.owner, 30, &OnStageUpdate);
    Log(TestGrab() ? "armed, with the test grab (HOD_TEST_GRAB) on the backdash button" : "armed");
  });
}

}  // namespace hod::grab
