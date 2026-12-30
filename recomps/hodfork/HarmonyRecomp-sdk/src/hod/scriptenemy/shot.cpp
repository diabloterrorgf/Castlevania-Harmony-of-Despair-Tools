// OpenHoD: the object of a script enemy's shot (shot.h). Offsets are the DLC shot object's (HoD Tools
// docs/research/shot_contract.json, SHOT_MODULE_CONTRACT.md §4); what it does is today's own shot module's (HoD Tools
// hodlib/scratch/shotlib.py).
#include "shot.h"

#include <atomic>
#include <map>
#include <mutex>
#include <string>
#include <unordered_map>

#include "../behaviour/proxy/enemyai/hodai_game.h"   // (the fastest the enemy engines let anything move)
#include "../items/items_shots.h"
#include "../ports/solids.h"
#include "guestobj.h"
#include "kinds.h"
#include "modshots.h"
#include "shotobj.h"

extern "C" REX_FUNC(sub_825FC4B0);  // r3 heap, r4 bytes, r5 alignment
extern "C" REX_FUNC(sub_822438F0);  // r3 an enemy: the place of the player whose handle is at +44 to +96 / +100 (0, 0: gone)
extern "C" REX_FUNC(sub_8248DB90);  // a shot's constructor: r3 460 bytes, r4 its owner's handle, r5 the request

namespace hod::scriptenemy {
namespace {

using namespace guest;
using namespace shotobj;

constexpr uint32_t kPlaceAt = 364;   // (a wrapper's place in the game's list of shots)
constexpr uint32_t kTime = 0x318;  // ours: seconds it has lived
constexpr uint32_t kTarget = kTime + 12, kWay = kTime + 16;   // the player it comes after; where it flies then (radians, 0 right, down)
constexpr uint32_t kWait = kTime + 20, kThen = kTime + 24;     // how long it hangs in the air first; its speed after that
constexpr uint32_t kOwner = kTime + 32;                         // the enemy that fired it
constexpr uint32_t kSlowed = 0x2F5;  // whether the game keeps it at 600 pixels a second (entry 337)
// every vector whose buffer the object owns (besides the two part lists)
constexpr uint32_t kVectors[] = {0xC0, 0x104, 0x114, 0x124, 0x134, 0x144, 0x154, 0x164, 0x174, 0x184, 0x194, 0x1A4, 0x1B4, 0x1C8, 0x1DC, 0x274};
// attack shapes: list, bytes of one, the place of its cursor
struct Shapes {
  uint32_t list, bytes, cursor;
};
constexpr Shapes kRects{0x1B4, 0x24, 0x1C4}, kCircles{0x1C8, 0x20, 0x1D8}, kQuads{0x1DC, 0x34, 0x1EC};
constexpr uint32_t kType = 11, kFlags = 0x4000000A, kElementMask = 0xFFE0, kSlash = 0x20;   // (as today's own shots, which slash: 0x4000002A; Shot::element adds its bits)
constexpr uint32_t kWrapperBytes = 460, kHeaps = 0x828F5778, kObjectHeap = 44;

struct Own {
  std::shared_ptr<const Kind> kind;
  size_t shot = 0;
  uint32_t target = 0;
  float wait = 0, vx = 0, vy = 0;
  uint32_t owner = 0;
};
struct State {
  std::mutex mu;
  std::unordered_map<uint32_t, Own> making;                 // by wrapper: Fire is running its constructor
  std::unordered_map<uint32_t, Own> live;                   // by object
  std::map<std::shared_ptr<const Kind>, uint32_t> entries;   // this launch's list entries
  uint32_t thunks[kShotSlots] = {};
  bool have_thunks = false;
  uint32_t table = 0;
};
State& G() {
  static State* g = new State();  // never destroyed: a game worker may still call in at exit
  return *g;
}
std::atomic<int> g_making{0};   // (so that every other shot of the game costs one read)

const Shot* Find(uint32_t obj, std::shared_ptr<const Kind>* keep) {
  std::lock_guard lock(G().mu);
  const auto it = G().live.find(obj);
  if (it == G().live.end()) return nullptr;
  *keep = it->second.kind;
  return &(*keep)->shots[it->second.shot];
}

void End(uint8_t* b, uint32_t obj) {
  S8(b, obj + kKilled, 1);
  S8(b, obj + kAttack, 0);
  S32(b, obj + kVelocity, 0);
  S32(b, obj + kVelocity + 4, 0);
}

void Construct(uint8_t* b, uint32_t obj, uint32_t table) {
  ConstructBase(b, obj, table);
  S8(b, obj + 0x20A, 0);
  // the game leaves out contacts with its own enemy (sub_8224FDD0): a hit is a player's body, a guard or a player's attack
  S8(b, obj + 0x2D5, 1);
  S8(b, obj + 0x2D7, 1);
}

void Setup(PPCContext& ctx, uint8_t* b, uint32_t obj, const Shot& s, bool faces_right) {
  AddPart(ctx, b, obj, kList1, static_cast<uint32_t>(s.anim), 1, 0);
  if (PartCount(b, obj, kList1))
    S32(b, PartAt(b, obj, kList1, 0) + kPartFlip, (L32(b, obj + kLeft) == 0) != faces_right ? 2 : 0);
  S8(b, obj + kAttack, s.harmless > 0 ? 0 : 1);
  SF(b, obj + kTime, 0);
  // (the game keeps any shot at 600 pixels a second by shortening its speed, the part ahead too: a fall would turn steeper)
  if (s.gravity) S8(b, obj + kSlowed, 0);
  if (!s.ends_at_walls) return;
  // the game's probes at the edges of its first picture's box: floor, ceiling, the walls to the left and right
  const double half = std::max({-s.box.l, s.box.r, 1}), middle = (s.box.t + s.box.b) / 2.0;
  const double at[4][2] = {{0, static_cast<double>(s.box.b)}, {0, static_cast<double>(s.box.t)}, {-half, middle}, {half, middle}};
  for (uint32_t i = 0; i < 4; ++i) {
    SF(b, obj + kProbeAt + 8 * i, at[i][0]);
    SF(b, obj + kProbeAt + 8 * i + 4, at[i][1]);
    S8(b, obj + kProbeOn + i, 1);
  }
}

uint32_t ObjectOf(const uint8_t* b, uint32_t handle) {
  constexpr uint32_t kManager = 0x8291D9F0, kTableAt = 172;   // (where its handle table stands; 16 bytes a row: the handle, the object)
  const uint32_t manager = L32(b, kManager), rows = manager ? L32(b, manager + kTableAt) : 0, row = rows + (handle & 0xFFFF) * 16;
  return rows && L32(b, row) == handle ? L32(b, row + 4) : 0;
}
// An enemy that is there and not dying or dead (as spawn_game.cpp's ChildLives; every PC hears of its end)
bool Lives(const uint8_t* b, uint32_t enemy) {
  constexpr uint32_t kDying = 466;
  const uint32_t o = ObjectOf(b, enemy);
  return o && !L8(b, o + kDying);
}
// His HP are gone (grab_game.cpp PlayerAlive): the game turns every hit away, but still says where he lies
bool Dead(const uint8_t* b, uint32_t player) {
  constexpr uint32_t kControl = 2340, kStats = 0x58, kHp = 4;
  const uint32_t control = player ? L32(b, player + kControl) : 0, stats = control ? L32(b, control + kStats) : 0;
  return stats && !(LF(b, stats + kHp) > 0);
}

// Where that player is, as the game tells its enemies (online: the same on every PC); false: gone or dead
bool PlaceOf(PPCContext& ctx, uint8_t* b, uint32_t handle, float* x, float* y) {
  if (!handle || handle == ~0u || Dead(b, ObjectOf(b, handle))) return false;
  constexpr uint32_t kHandle = 44, kPlace = 96, kRoom = 112;
  const Frame f(ctx, b);
  std::memset(GuestAt(b, f.at), 0, kRoom);
  S32(b, f.at + kHandle, handle);
  ctx.r3.u64 = f.at;
  sub_822438F0(ctx, b);
  *x = LF(b, f.at + kPlace), *y = LF(b, f.at + kPlace + 4);
  return *x != 0 || *y != 0;
}

void Chase(PPCContext& ctx, uint8_t* b, uint32_t obj, const Shot& s, float before, float dt) {
  constexpr float kPi = 3.14159265358979f;
  const float vx = LF(b, obj + kVelocity), vy = LF(b, obj + kVelocity + 4);
  const bool starts = before <= 0 || before < s.chase_after;
  float way = starts ? (vx || vy ? std::atan2(vy, vx) : L32(b, obj + kLeft) ? kPi : 0.f) : LF(b, obj + kWay), x = 0, y = 0;
  const bool turns = s.chase_turn && (!s.chase_turn_for || before < s.chase_after + s.chase_turn_for);
  if ((starts || turns) && PlaceOf(ctx, b, L32(b, obj + kTarget), &x, &y)) {
    const float to = std::atan2(y - LF(b, obj + kPosition + 4), x - LF(b, obj + kPosition)), most = s.chase_turn * dt * kPi / 180;
    way = starts ? to + s.chase_aside * kPi / 180 : way + std::clamp(std::remainder(to - way, 2 * kPi), -most, most);
  }
  const float speed = s.chase_faster ? std::min((starts ? 0.f : std::hypot(vx, vy)) + s.chase_faster * dt, s.chase_speed) : s.chase_speed;
  SF(b, obj + kWay, way);
  SF(b, obj + kVelocity, speed * std::cos(way)), SF(b, obj + kVelocity + 4, speed * std::sin(way));
}

void Update(PPCContext& ctx, uint8_t* b, uint32_t obj, const Shot& s, float dt) {
  if (L8(b, obj + kKilled)) return;
  if (s.ends_with_enemy && !Lives(b, L32(b, obj + kOwner))) return End(b, obj);
  float before = LF(b, obj + kTime), time = before + dt;
  SF(b, obj + kTime, time);
  if (s.harmless > 0 && before < s.harmless && time >= s.harmless) S8(b, obj + kAttack, 1);   // (from when it appeared)
  if (const float wait = LF(b, obj + kWait); wait > 0) {   // (its flight and its life begin after it)
    if (time < wait) return;
    if (before < wait) SF(b, obj + kVelocity, LF(b, obj + kThen)), SF(b, obj + kVelocity + 4, LF(b, obj + kThen + 4));
    before = std::max(0.f, before - wait), time -= wait;
  }
  bool over = time >= s.life;
  if (s.ends_at_walls)
    for (uint32_t i = 0; i < 4; ++i) over = over || L32(b, obj + kProbeHit + 4 * i);
  if (over) return End(b, obj);
  if (s.chases && time >= s.chase_after) return Chase(ctx, b, obj, s, before, dt);
  if (s.slower) {
    const float vx = LF(b, obj + kVelocity), vy = LF(b, obj + kVelocity + 4), speed = std::hypot(vx, vy);
    const float left = speed > 0 ? std::max(0.f, speed - s.slower * dt) / speed : 0;
    SF(b, obj + kVelocity, vx * left), SF(b, obj + kVelocity + 4, vy * left);
  }
  if (s.keeps_ahead != 1) SF(b, obj + kVelocity, LF(b, obj + kVelocity) * std::pow(s.keeps_ahead, dt));
  if (s.gravity) {
    const float most = static_cast<float>(hodgame::kJumpSpeedMax);
    SF(b, obj + kVelocity + 4, std::clamp(LF(b, obj + kVelocity + 4) + s.gravity * dt, -most, most));
  }
}

bool Pop(uint8_t* b, uint32_t obj, const Shapes& k, uint32_t out) {
  const uint32_t n = L32(b, obj + k.cursor), first = L32(b, obj + k.list + 4);
  if (n >= (L32(b, obj + k.list + 8) - first) / k.bytes) return false;
  std::memmove(GuestAt(b, out), GuestAt(b, first + n * k.bytes), k.bytes);
  S32(b, obj + k.cursor, n + 1);
  return true;
}
void Clear(uint8_t* b, uint32_t obj, uint32_t list) { S32(b, obj + list + 8, L32(b, obj + list + 4)); }

void Forget(uint32_t obj) {
  std::lock_guard lock(G().mu);
  G().live.erase(obj);
}

// ---- the table
#define SLOT(n) static void slot_##n([[maybe_unused]] PPCContext& __restrict ctx, [[maybe_unused]] uint8_t* base)
#define R3(v) ctx.r3.u64 = (v)
#include "shot_slots.inc"

SLOT(355) {
  const uint32_t obj = ctx.r3.u32;
  Forget(obj);
  Destroy(ctx, base, obj, ctx.r4.u32 & 1);
  R3(obj);
}
SLOT(0) {
  if (const uint32_t obj = ctx.r3.u32) Forget(obj), Destroy(ctx, base, obj, true);
}
SLOT(1) { R3(1u); }   // one picture file: its enemy's
uint32_t Picture(uint8_t* base, uint32_t obj, uint32_t i) { return i ? 0u : L32(base, obj + kTime + 4); }
SLOT(25) { R3(Picture(base, ctx.r3.u32, ctx.r4.u32)); }
SLOT(2) {
  S32(base, ctx.r5.u32, ctx.r4.u32 ? 0 : 3);   // (3: a path in its package)
  R3(Picture(base, ctx.r3.u32, ctx.r4.u32));
}
SLOT(24) {  // what kind of shot it is: type, id, flags, power, second power, a spell to learn (none), its name
  const uint32_t entry = L32(base, ctx.r3.u32 + kTime + 8), out = ctx.r4.u32;
  for (uint32_t o = 0; o < 20; o += 4) S32(base, out + o, L32(base, entry + o));
  S8(base, out + 20, 0);
  S32(base, out + 24, 0);
  S32(base, out + 28, entry + kEntryTitle + 1);
}
SLOT(86) { End(base, ctx.r3.u32); }
SLOT(4) {
  const uint32_t obj = ctx.r3.u32;
  std::shared_ptr<const Kind> kind;
  if (const auto* s = Find(obj, &kind)) Setup(ctx, base, obj, *s, kind->faces_right);
}
SLOT(9) {
  const uint32_t obj = ctx.r3.u32;
  std::shared_ptr<const Kind> kind;
  if (const auto* s = Find(obj, &kind)) Update(ctx, base, obj, *s, static_cast<float>(ctx.f1.f64));
}
void Contact(uint8_t* base, uint32_t obj, bool Shot::*ends) {
  std::shared_ptr<const Kind> kind;
  if (const auto* s = Find(obj, &kind); s && s->*ends && (ends == &Shot::ends_at_walls || LF(base, obj + kTime) >= s->harmless)) End(base, obj);
}
// (solids.h) A shot at another PC's player: the game turns the hit away there, his own PC counts it (8244BF10, +2352 = 2), and
// tells the shot nothing. The game's own shots fly on through him; one that chases would come round to him until its time is over.
// (Also when he can't be hurt just then: it ends here, and flies on where he plays)
void AtAnothersPlayer(uint8_t* base, uint32_t request, uint32_t box) {
  constexpr uint32_t kObject = 384, kKind = 8, kPlayer = 2, kWhere = 2352, kElsewhere = 2;
  if ((L32(base, box + 4) & ~kElementMask) != kFlags) return;
  const uint32_t player = ObjectOf(base, L32(base, request + 16)), wrapper = ObjectOf(base, L32(base, box + 16));
  if (!player || !wrapper || !(L32(base, player + kKind) & kPlayer) || L32(base, player + kWhere) != kElsewhere) return;
  std::shared_ptr<const Kind> kind;
  const uint32_t obj = L32(base, wrapper + kObject);
  if (const auto* s = Find(obj, &kind); s && s->chases) Contact(base, obj, &Shot::ends_at_hit);
}
SLOT(14) { Contact(base, ctx.r3.u32, &Shot::ends_at_walls); }      // the map
SLOT(16) { Contact(base, ctx.r3.u32, &Shot::ends_at_hit); }        // a guard
SLOT(17) { Contact(base, ctx.r3.u32, &Shot::ends_at_hit); }        // a player's body
SLOT(18) { Contact(base, ctx.r3.u32, &Shot::ends_when_struck); }   // a player's attack, as the bones of the game's skeletons end
SLOT(139) {
  const uint32_t p = PartAt(base, ctx.r3.u32, kList1, ctx.r4.u32);
  S32(base, p + kPartFlip, ctx.r5.u32);
  S8(base, p + kPartVisible, ctx.r6.u8);
  S32(base, p + 4, ctx.r7.u32);
  S32(base, p + 8, ctx.r8.u32);
  S8(base, p + kPartDone, ctx.r9.u8);
  S32(base, p + kPartColour, ctx.r10.u32);
}
SLOT(140) {
  const uint32_t p = PartAt(base, ctx.r3.u32, kList2, ctx.r4.u32);
  S32(base, p + kPartFlip, ctx.r5.u32);
  S8(base, p + kPartVisible, ctx.r6.u8);
  S32(base, p + kPartColour, ctx.r7.u32);
}
SLOT(144) { S8(base, PartAt(base, ctx.r3.u32, kList1, ctx.r4.u32) + kPartRestart, ctx.r5.u8); }
SLOT(164) { S8(base, PartAt(base, ctx.r3.u32, kList2, ctx.r4.u32) + kPartRestart, ctx.r5.u8); }
SLOT(179) { AddPart(ctx, base, ctx.r3.u32, kList1, ctx.r4.u32, ctx.r5.u8, ctx.r6.u32); }
SLOT(180) { AddPart(ctx, base, ctx.r3.u32, kList2, ctx.r4.u32, ctx.r5.u8, ctx.r6.u32); }
SLOT(209) { R3(L8(base, PartAt(base, ctx.r3.u32, kList1, ctx.r4.u32) + 0x65)); }
SLOT(237) { R3(L8(base, PartAt(base, ctx.r3.u32, kList2, ctx.r4.u32) + 0x65)); }
void TakeAnim(PPCContext& ctx, uint8_t* base, uint32_t list) {
  const uint32_t p = PartAt(base, ctx.r3.u32, list, ctx.r4.u32);
  S16(base, ctx.r5.u32, L16(base, p + 0x5E));
  S32(base, ctx.r6.u32, L32(base, p + 0x60));
  R3(L8(base, p + 0x64));
  S8(base, p + 0x65, 0);
}
SLOT(210) { TakeAnim(ctx, base, kList1); }
SLOT(238) { TakeAnim(ctx, base, kList2); }
SLOT(211) { R3(PartCount(base, ctx.r3.u32, kList1)); }
SLOT(239) { R3(PartCount(base, ctx.r3.u32, kList2)); }
SLOT(264) { Clear(base, ctx.r3.u32, 0x124); }
SLOT(265) { Clear(base, ctx.r3.u32, 0x114); }
SLOT(272) { R3(Pop(base, ctx.r3.u32, kRects, ctx.r4.u32) ? 1u : 0u); }
SLOT(273) { R3(Pop(base, ctx.r3.u32, kCircles, ctx.r4.u32) ? 1u : 0u); }
SLOT(274) { R3(Pop(base, ctx.r3.u32, kQuads, ctx.r4.u32) ? 1u : 0u); }
SLOT(275) {
  for (const Shapes& k : {kRects, kCircles, kQuads}) Clear(base, ctx.r3.u32, k.list), S32(base, ctx.r3.u32 + k.cursor, 0);
}
SLOT(276) { SetOnce(base, ctx.r3.u32 + 0x248, 0, ctx.r4.u32); }
SLOT(277) { SetOnce(base, ctx.r3.u32 + 0x24C, 0, ctx.r4.u32); }
SLOT(278) { SetOnce(base, ctx.r3.u32 + 0x250, 0, ctx.r4.u32); }
SLOT(302) { SetOnce(base, ctx.r3.u32 + 0x28C, 0, ctx.r4.u32); }
SLOT(303) { SetOnce(base, ctx.r3.u32 + 0x290, 0, ctx.r4.u32); }
SLOT(304) { SetOnce(base, ctx.r3.u32 + 0x294, 0, ctx.r4.u32); }
SLOT(305) { SetOnce(base, ctx.r3.u32 + 0x298, 0xFFFFFFFFu, ctx.r4.u32); }
SLOT(82) {
  for (uint32_t k = 0; k < 4; ++k) S32(base, ctx.r3.u32 + 0xAC + 4 * k, L32(base, (&ctx.r4)[k].u32));
}
SLOT(83) {
  for (uint32_t k = 0; k < 4; ++k) S32(base, (&ctx.r4)[k].u32, L32(base, ctx.r3.u32 + 0xAC + 4 * k));
}
SLOT(333) {
  constexpr uint32_t kMask[] = {0x2DC, 0x2E0, 0x2EC, 0x2F0, 0, 0, 0x2D8, 0x2E4, 0x2E8};  // by phase; 9: always
  const uint32_t phase = ctx.r4.u32;
  R3(phase == 9 || (phase < 9 && kMask[phase] && (L32(base, ctx.r3.u32 + kMask[phase]) & ctx.r5.u32)) ? 1u : 0u);
}
#undef R3
#undef SLOT

#define ROW(n) &slot_##n##0, &slot_##n##1, &slot_##n##2, &slot_##n##3, &slot_##n##4, &slot_##n##5, &slot_##n##6, &slot_##n##7, &slot_##n##8, &slot_##n##9
constexpr PPCFunc* kTable[kShotSlots] = {
    ROW(), ROW(1), ROW(2), ROW(3), ROW(4), ROW(5), ROW(6), ROW(7), ROW(8), ROW(9), ROW(10), ROW(11), ROW(12), ROW(13), ROW(14), ROW(15), ROW(16), ROW(17),
    ROW(18), ROW(19), ROW(20), ROW(21), ROW(22), ROW(23), ROW(24), ROW(25), ROW(26), ROW(27), ROW(28), ROW(29), ROW(30), ROW(31), ROW(32), ROW(33), ROW(34),
    &slot_350, &slot_351, &slot_352, &slot_353, &slot_354, &slot_355,
};
#undef ROW

// The kind's entry and this launch's table, made for its first shot; false: no memory (or no functions)
bool Ready(PPCContext& ctx, uint8_t* base, const std::shared_ptr<const Kind>& kind, const std::string& mount, uint32_t* entry) {
  State& g = G();
  std::lock_guard lock(g.mu);
  if (!g.have_thunks) return false;
  if (!g.table) {
    const uint32_t t = Allocate(ctx, base, 4 * kShotSlots);
    if (!t) return false;
    for (uint32_t i = 0; i < kShotSlots; ++i) S32(base, t + 4 * i, g.thunks[i]);
    g.table = t;
  }
  const Kind& k = *kind;
  uint32_t& e = g.entries[kind];
  if (!e) {
    e = Allocate(ctx, base, kEntryBytes);
    if (!e) return false;
    std::memset(GuestAt(base, e), 0, kEntryBytes);
    uint32_t id = 2166136261u;
    for (const unsigned char c : ids::Format(k.uuid)) id = (id ^ c) * 16777619u;
    S32(base, e, kType), S32(base, e + 4, id & 0x7FFFFFFF), S32(base, e + 8, kFlags | kSlash), SF(base, e + 12, 1);
    Text(base, e + kEntryTitle, k.name, kTitleRoom);
    Text(base, e + kEntryDrive, mount + ":", kDriveRoom);
  }
  *entry = e;
  return true;
}

}  // namespace

namespace shotobj {

void ConstructBase(uint8_t* b, uint32_t obj, uint32_t table) {
  std::memset(GuestAt(b, obj), 0, kBytes);
  S32(b, obj, table);
  for (uint32_t o : {0x1F3u, 0x1F4u, 0x1F5u, 0x20Au, 0x20Bu, 0x2B8u, 0x2F5u}) S8(b, obj + o, 1);
  SF(b, obj + 0xE4, -1);
  for (uint32_t o : {0x298u, 0x2B4u, 0x2C8u, 0x2D8u, 0x2DCu, 0x2E0u, 0x2E4u, 0x2E8u, 0x2ECu, 0x2F0u}) S32(b, obj + o, 0xFFFFFFFFu);
}

void Destroy(PPCContext& ctx, uint8_t* b, uint32_t obj, bool release) {
  for (uint32_t v : kVectors) FreeVector(ctx, b, obj + v);
  FreeParts(ctx, b, obj + kList1);
  FreeParts(ctx, b, obj + kList2);
  if (release) Free(ctx, b, obj);
}

// "<length><letters>\0"
void Text(uint8_t* b, uint32_t at, const std::string& s, uint32_t room) {
  const uint32_t n = std::min<uint32_t>(static_cast<uint32_t>(s.size()), room - 1);
  S8(b, at, static_cast<uint8_t>(n));
  std::memcpy(GuestAt(b, at + 1), s.data(), n);
  S8(b, at + 1 + n, 0);
}

}  // namespace shotobj

void InstallShots(const std::function<uint32_t(PPCFunc*)>& thunk) {
  State& g = G();
  std::lock_guard lock(g.mu);
  g.making.clear(), g.live.clear(), g.entries.clear();
  g_making.store(0);
  g.table = 0;
  g.have_thunks = true;
  for (int i = 0; i < kShotSlots && g.have_thunks; ++i) g.have_thunks = (g.thunks[i] = thunk(kTable[i])) != 0;
  if (g.have_thunks) modshots::Install(thunk, g.thunks);
  solids::g_refused_hit.store(&AtAnothersPlayer, std::memory_order_release);
}

void Fire(PPCContext& ctx, uint8_t* base, const std::shared_ptr<const Kind>& kind, const std::string& mount, uint32_t owner,
          const ShotOrder& o) {
  uint32_t entry = 0;
  if (o.shot >= kind->shots.size() || !Ready(ctx, base, kind, mount, &entry)) return;
  const uint32_t heap = L32(base, kHeaps + kObjectHeap);
  if (!heap) return;
  ctx.r3.u64 = heap, ctx.r4.u64 = kWrapperBytes, ctx.r5.u64 = 0;
  sub_825FC4B0(ctx, base);
  const uint32_t wrapper = ctx.r3.u32;
  if (!wrapper) return;
  {
    std::lock_guard lock(G().mu);
    G().making[wrapper] = {kind, o.shot, o.target, o.wait, o.vx, o.vy, owner};
  }
  g_making.fetch_add(1);
  const Frame f(ctx, base);
  const uint32_t r = f.at;
  std::memset(GuestAt(base, r), 0, 60);
  SF(base, r, o.x), SF(base, r + 4, o.y), SF(base, r + 8, o.wait > 0 ? 0 : o.vx), SF(base, r + 12, o.wait > 0 ? 0 : o.vy);
  S32(base, r + 16, L32(base, entry)), S32(base, r + 20, L32(base, entry + 4));
  S32(base, r + 24, o.left ? 1 : 0);
  S32(base, r + 32, static_cast<uint32_t>(o.shot));
  const float power = kind->shots[o.shot].power;
  SF(base, r + 36, o.power * power), S32(base, r + 40, kFlags | kind->shots[o.shot].element), SF(base, r + 44, o.second);   // (the second value is no damage: the seconds no other shot hits him then)
  ctx.r3.u64 = wrapper, ctx.r4.u64 = owner, ctx.r5.u64 = r;
  sub_8248DB90(ctx, base);
  g_making.fetch_sub(1);
  std::lock_guard lock(G().mu);
  G().making.erase(wrapper);
}

uint32_t MakeShot(PPCContext& ctx, uint8_t* base, uint32_t wrapper) {
  if (const uint32_t place = L32(base, wrapper + kPlaceAt); items::shots::IsOwnPlace(place)) {
    const uint32_t obj = modshots::Make(ctx, base, place);
    if (!obj) ctx.r3.u64 = 0;   // (the constructor goes on with r3 as a module's path: none, so the game takes the shot away)
    return obj;
  }
  if (!g_making.load(std::memory_order_acquire)) return 0;
  State& g = G();
  Own s;
  uint32_t table, entry;
  {
    std::lock_guard lock(g.mu);
    const auto it = g.making.find(wrapper);
    if (it == g.making.end()) return 0;
    s = it->second, table = g.table, entry = g.entries[s.kind];
  }
  const std::string& sprite = s.kind->sprite;
  const uint32_t obj = Allocate(ctx, base, kBytes + ((static_cast<uint32_t>(sprite.size()) + 8) & ~7u));
  if (!obj) return 0;   // (the constructor then finds no module either and the game takes the shot away)
  Construct(base, obj, table);
  std::memcpy(GuestAt(base, obj + kBytes), sprite.c_str(), sprite.size() + 1);
  S32(base, obj + kTime + 4, obj + kBytes);
  S32(base, obj + kTime + 8, entry);
  S32(base, obj + kTarget, s.target), S32(base, obj + kOwner, s.owner);
  SF(base, obj + kWait, s.wait), SF(base, obj + kThen, s.vx), SF(base, obj + kThen + 4, s.vy);
  std::lock_guard lock(g.mu);
  g.live[obj] = std::move(s);
  return obj;
}

uint32_t ShotEntry(uint8_t* base, uint32_t wrapper) {
  if (const uint32_t place = L32(base, wrapper + kPlaceAt); items::shots::IsOwnPlace(place)) return modshots::Entry(place);
  if (!g_making.load(std::memory_order_acquire)) return 0;
  std::lock_guard lock(G().mu);
  const auto it = G().making.find(wrapper);
  return it == G().making.end() ? 0 : G().entries[it->second.kind];
}

size_t ShotsAlive() {
  std::lock_guard lock(G().mu);
  return G().live.size();
}
PPCFunc* ShotSlotForTest(int slot) { return slot >= 0 && slot < kShotSlots ? kTable[slot] : nullptr; }

}  // namespace hod::scriptenemy
