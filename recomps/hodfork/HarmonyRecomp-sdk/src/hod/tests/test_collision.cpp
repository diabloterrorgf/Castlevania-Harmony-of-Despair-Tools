// openhod: the collision source ports (src/hod/collision_ports.h) against the game's generated originals
// (gen/collision.inc: the cell read, the four probes and everything they call) and against the HoD proxy's ports
// (behaviour/proxy/hodproxy/collshapes.h, the synced copy) on a table (T-recomp-fork-collision; HoD Tools
// LEVEL_EDITOR_FORK_SOURCE.md §2b "Tests").
//
// 1. Stock, no table: collshapes::selfcheck with the generated originals (the proxy's ports == the game's functions:
//    every stock code at every in-cell point, the override layer, the collision objects), then with the fork's ports
//    (fork == proxy), as collision.cpp's boot check does in the game.
// 2. A table: a map with a cell of each kind (halves, a T quarter, a v2 body, platform, hazard, water, one-way wall,
//    one-way floor, player-only floors and stairs with nothing under them). At every pixel the fork's port asked as
//    each caller (Ask) must give what the proxy's port gives for that caller's return address (lr) and registers:
//    every caller (kGame), enemy code (kEnemy), the ground class (kGround), the walk check's cell read (kWalk) and the
//    push-out scans' wall probes (kPush: the body's top from PushTop against the proxy's scan_body_top, which read it
//    from the scan's registers r26 / r27 and f31).
#include "gen_harness.h"

#include <bit>

#define HOD_FORK_HOST 1
#define HOD_CTX_F0 0x160
static_assert(offsetof(PPCContext, f0) == HOD_CTX_F0, "ctxlayout.h: f0 at HOD_CTX_F0");
static_assert(offsetof(PPCContext, lr) == 0x100 && offsetof(PPCContext, fpscr) == 0x144, "collshapes.h LR() / CSR()");

#include "../collision_ports.h"

#include "gen/collision.inc"

namespace cs = collshapes;
using hod::collision::Ask;
using hod::collision::Who;
using gen_harness::GuestMem;

namespace {

cs::Fn AsFn(void (*f)(PPCContext&, u8*)) { return reinterpret_cast<cs::Fn>(f); }

void ForkCell(void* c, uint8_t* b) { hod::collision::CellRead(c, b, Ask{}, nullptr); }
void ForkFloor(void* c, uint8_t* b) { hod::collision::FloorProbe(c, b, Ask{}, nullptr); }
void ForkCeil(void* c, uint8_t* b) { hod::collision::CeilProbe(c, b, Ask{}, nullptr); }
void ForkWallL(void* c, uint8_t* b) { hod::collision::WallProbe(c, b, Ask{}, nullptr, true); }
void ForkWallR(void* c, uint8_t* b) { hod::collision::WallProbe(c, b, Ask{}, nullptr, false); }

// ---- 1. stock
void Stock() {
  char why[512];
  uint64_t n = 0;
  int objs = 0;
  const cs::Originals game{AsFn(&gen_sub_823C31D8), AsFn(&gen_sub_823C2D80), AsFn(&gen_sub_823C29C8),
                           AsFn(&gen_sub_823C2468), AsFn(&gen_sub_823C2720)};
  const bool a = cs::selfcheck(game, why, sizeof why, &n, false, false, &objs);
  EXPECT(a, "the proxy's ports against the generated originals: %s", why);
  std::printf("stock: proxy ports == generated originals: %llu comparisons (%d on collision objects)\n",
              static_cast<unsigned long long>(n), objs);
  EXPECT(n > 100000 && objs > 0, "too few comparisons (%llu, objects %d)", static_cast<unsigned long long>(n), objs);
  const cs::Originals fork{&ForkCell, &ForkFloor, &ForkCeil, &ForkWallL, &ForkWallR};
  n = 0;
  const bool b = cs::selfcheck(fork, why, sizeof why, &n);
  EXPECT(b, "the proxy's ports against the fork's ports: %s", why);
  std::printf("stock: proxy ports == fork ports: %llu comparisons\n", static_cast<unsigned long long>(n));
}

// ---- 2. a table
constexpr uint32_t kPlayer = 0x10200000;
constexpr uint32_t kStage = 0x10000000, kLists = 0x10000100, kHdr = 0x10000200, kOut = 0x10000400;
constexpr uint32_t kCells = 0x10100000, kStackTop = 0x20000000;
constexpr uint32_t kW = 48, kH = 10, kRoom = 1;

struct Kind {
  uint8_t code;
  const char* what;
  int kind;    // (cs::Kind; -1: a player-only alias)
  bool water;
  uint16_t rows[16];
  uint8_t alias;
};

// rows: bit 15 = x 0
constexpr uint16_t F = 0xFFFF, L = 0xFF00, R = 0x00FF;
const Kind kKinds[] = {
    {0x11, "solid bottom half", cs::kSolid, false, {0, 0, 0, 0, 0, 0, 0, 0, F, F, F, F, F, F, F, F}, 0},
    {0x12, "solid top quarter (T column)", cs::kSolid, false, {F, F, F, F, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0}, 0},
    {0x13, "solid v2 body", cs::kSolid, false, {0, 0, 0, 0, 0, 0, L, L, L, F, F, F, F, F, F, F}, 0},
    {0x14, "solid left half", cs::kSolid, false, {L, L, L, L, L, L, L, L, L, L, L, L, L, L, L, L}, 0},
    {0x15, "platform bottom half", cs::kPlatform, false, {0, 0, 0, 0, 0, 0, 0, 0, F, F, F, F, F, F, F, F}, 0},
    {0x16, "hazard bottom half", cs::kHazard, false, {0, 0, 0, 0, 0, 0, 0, 0, F, F, F, F, F, F, F, F}, 0},
    {0x17, "water solid bottom half", cs::kSolid, true, {0, 0, 0, 0, 0, 0, 0, 0, F, F, F, F, F, F, F, F}, 0},
    {0x18, "one-way wall right (whole cell)", cs::kWallRight, false, {F, F, F, F, F, F, F, F, F, F, F, F, F, F, F, F}, 0},
    {0x19, "one-way wall left (right half)", cs::kWallLeft, false, {R, R, R, R, R, R, R, R, R, R, R, R, R, R, R, R}, 0},
    {0x1A, "one-way floor bottom half", cs::kFloorOnly, false, {0, 0, 0, 0, 0, 0, 0, 0, F, F, F, F, F, F, F, F}, 0},
    {0x1B, "one-way ceiling top half", cs::kCeilingOnly, false, {F, F, F, F, F, F, F, F, 0, 0, 0, 0, 0, 0, 0, 0}, 0},
    {0x1C, "player-only ledge 0x01", -1, false, {}, 0x01},
    {0x1D, "player-only stair 0xC1", -1, false, {}, 0xC1},
    {0x1E, "player-only stair 0xC5 (mirrored)", -1, false, {}, 0xC5},
    {0x1F, "solid right half", cs::kSolid, false, {R, R, R, R, R, R, R, R, R, R, R, R, R, R, R, R}, 0},
    {0x10, "water hazard bottom half", cs::kHazard, true, {0, 0, 0, 0, 0, 0, 0, 0, F, F, F, F, F, F, F, F}, 0},
};
constexpr int kNKinds = sizeof kKinds / sizeof kKinds[0];

cs::Shape g_shapes[kNKinds];
uint16_t g_room_row[256];
cs::SlotId g_slot[2][256];
cs::Table g_t{};
const cs::Shape* g_t_shapes[kNKinds + 1]{};

bool BuildTable() {
  char why[200];
  g_t.room_row = g_room_row;
  g_t.slot = g_slot;
  g_t.shapes = g_t_shapes;
  g_room_row[kRoom] = 1;
  for (int i = 0; i < kNKinds; i++) {
    const Kind& k = kKinds[i];
    const bool ok = k.kind < 0 ? cs::build_alias(g_shapes[i], k.alias, why, sizeof why)
                               : cs::build_shape(g_shapes[i], k.rows, k.kind, k.water, why, sizeof why);
    EXPECT(ok, "shape %s: %s", k.what, why);
    if (!ok) return false;
    g_slot[1][k.code] = static_cast<cs::SlotId>(i + 1);
    g_t_shapes[i + 1] = &g_shapes[i];
  }
  g_t.nshapes = kNKinds;
  g_t.nrows = 1;
  std::snprintf(g_t.name, sizeof g_t.name, "test");
  return true;
}

void SetCell(GuestMem& m, uint32_t cx, uint32_t cy, uint32_t code, uint32_t room = kRoom) {
  const uint16_t v = static_cast<uint16_t>((room << 8) | code);
  *reinterpret_cast<uint16_t*>(m.base() + kCells + 2 * (cy * kW + cx)) = __builtin_bswap16(v);
}

// The map: row 5 a floor (0x03) under everything; each kind in row 4, two cells apart (stairs: a pair of pieces with
// stock air under them, then the floor), stock codes between them (0x00, 0x03, a slope, a ledge, water)
void Map(GuestMem& m) {
  m.Map(0, 0x1000);
  m.Map(cs::kStageVar & ~0xFFFu, 0x1000);
  m.Map(kStage, 0x1000);
  m.Map(kCells, 0x10000);
  m.Map(kStackTop - 0x10000, 0x10000);
  m.Map(0x10003000, 0x4000);  // (empty object lists' world)
  m.Map(kPlayer, 0x1000);     // (the push-out scans' player object: its top edge at +0x984)
  m.W32(kStage + 4, kLists);
  m.W32(kStage + 8, kLists);
  m.W32(kStage + 16, kHdr);
  m.W32(kStage + 20, kCells);
  m.W32(kStage + 24, 0);
  *reinterpret_cast<uint16_t*>(m.base() + kHdr + 4) = __builtin_bswap16(kW);
  *reinterpret_cast<uint16_t*>(m.base() + kHdr + 6) = __builtin_bswap16(kH);
  m.W32(cs::kStageVar, kStage);
  for (uint32_t cx = 0; cx < kW; cx++) {
    for (uint32_t cy = 0; cy < kH; cy++) SetCell(m, cx, cy, cy >= 5 ? 0x03 : 0x00);
  }
  const uint8_t stock[] = {0x00, 0x03, 0x31, 0x01, 0x08, 0xC1, 0x33};
  uint32_t cx = 1;
  for (int i = 0; i < kNKinds; i++, cx += 3) {
    SetCell(m, cx, 4, kKinds[i].code);
    SetCell(m, cx + 1, 4, stock[i % (sizeof stock)]);
    if (kKinds[i].kind < 0) {  // (a stair: a second piece above-right, stock air under the first)
      SetCell(m, cx + 1, 3, kKinds[i].code);
      SetCell(m, cx, 3, kKinds[i].code);
    } else {
      SetCell(m, cx, 3, kKinds[i].code);  // (two of them stacked, and one in a stock room 0 next to it)
      SetCell(m, cx + 1, 3, kKinds[i].code, 0);
    }
  }
}

using Port = void (*)(void* c, uint8_t* b, const Ask& a, const cs::Table* t);
using Proxy = void (*)(void* c, uint8_t* b, bool ext);
void FCell(void* c, uint8_t* b, const Ask& a, const cs::Table* t) { hod::collision::CellRead(c, b, a, t); }
void FFloor(void* c, uint8_t* b, const Ask& a, const cs::Table* t) { hod::collision::FloorProbe(c, b, a, t); }
void FCeil(void* c, uint8_t* b, const Ask& a, const cs::Table* t) { hod::collision::CeilProbe(c, b, a, t); }
void FWallL(void* c, uint8_t* b, const Ask& a, const cs::Table* t) { hod::collision::WallProbe(c, b, a, t, true); }
void FWallR(void* c, uint8_t* b, const Ask& a, const cs::Table* t) { hod::collision::WallProbe(c, b, a, t, false); }
void PWallL(void* c, uint8_t* b, bool e) { cs::wall_probe(c, b, e, true); }
void PWallR(void* c, uint8_t* b, bool e) { cs::wall_probe(c, b, e, false); }

void Prime(PPCContext& c, uint64_t r3, uint64_t x, uint64_t y, uint64_t r6, uint64_t lr, uint64_t r27) {
  c = PPCContext{};
  uint64_t* g = reinterpret_cast<uint64_t*>(&c);
  for (int i = 0; i < 32; i++) g[i] = 0x0101010101010101ull * static_cast<uint64_t>(i + 0x20);
  c.r1.u64 = kStackTop - 0x400;
  c.r3.u64 = r3;
  c.r4.u64 = x;
  c.r5.u64 = y;
  c.r6.u64 = r6;
  c.r27.u64 = r27;
  c.lr = lr;
}

uint64_t g_cmp = 0;
int g_shown = 0;

// One comparison: the fork's port asked as `a` against the proxy's with lr / r27 (both with the table published)
void Cmp(GuestMem& m, const char* what, Port fork, Proxy proxy, const Ask& a, uint64_t lr, uint64_t r3, uint64_t x,
         uint64_t y, uint64_t r6) {
  ++g_cmp;
  PPCContext ca, cb;
  const uint64_t r27 = a.who == Who::kWalk ? static_cast<uint64_t>(static_cast<int64_t>(a.ytop)) : 0x3B3B3B3B3B3B3B3Bull;
  Prime(ca, r3, x, y, r6, lr, r27);
  m.W32(kOut, 0xDEADBEEF);
  fork(&ca, m.base(), a, &g_t);
  const uint32_t outa = m.R32(kOut);
  Prime(cb, r3, x, y, r6, lr, r27);
  m.W32(kOut, 0xDEADBEEF);
  cs::g_table = &g_t;
  proxy(&cb, m.base(), true);
  cs::g_table = nullptr;
  const uint32_t outb = m.R32(kOut);
  int bad = -1;
  const uint64_t* ga = reinterpret_cast<const uint64_t*>(&ca);
  const uint64_t* gb = reinterpret_cast<const uint64_t*>(&cb);
  for (int i = 0; i < 32 && bad < 0; i++)
    if (ga[i] != gb[i]) bad = i;  // (r3 r0 r1 r2 r4..r31 by slot)
  if (bad < 0 && ca.lr != cb.lr) bad = 100;
  if (bad < 0 && outa != outb) bad = 101;
  if (bad < 0) return;
  ++g_fail;
  if (g_shown++ < 20)
    std::printf("FAIL %s (who %d) at x=%d y=%d (cell %d,%d px %d,%d): slot %d: fork %llX, proxy %llX\n", what,
                static_cast<int>(a.who), static_cast<int>(x), static_cast<int>(y), static_cast<int>(x) / 16,
                static_cast<int>(y) / 16, static_cast<int>(x) & 15, static_cast<int>(y) & 15, bad,
                static_cast<unsigned long long>(bad == 101 ? outa : bad == 100 ? ca.lr : ga[bad]),
                static_cast<unsigned long long>(bad == 101 ? outb : bad == 100 ? cb.lr : gb[bad]));
}

// A push-out scan's probe: as Cmp, with the scan's player object in r<reg> and its y in f31 for the proxy
void CmpPush(GuestMem& m, const char* what, Port fork, Proxy proxy, const Ask& a, uint64_t lr, int reg, double f31,
             uint64_t x, uint64_t y, uint64_t r6) {
  ++g_cmp;
  PPCContext ca, cb;
  auto prime = [&](PPCContext& c) {
    Prime(c, x, x, y, r6, lr, 0x3B3B3B3B3B3B3B3Bull);
    c.r3.u64 = x;
    c.r4.u64 = y;
    c.r5.u64 = kOut;
    (reg == 26 ? c.r26 : c.r27).u64 = kPlayer;
    c.f31.f64 = f31;
  };
  prime(ca);
  m.W32(kOut, 0xDEADBEEF);
  fork(&ca, m.base(), a, &g_t);
  const uint32_t outa = m.R32(kOut);
  prime(cb);
  m.W32(kOut, 0xDEADBEEF);
  cs::g_table = &g_t;
  proxy(&cb, m.base(), true);
  cs::g_table = nullptr;
  const uint32_t outb = m.R32(kOut);
  bool same = outa == outb && ca.lr == cb.lr;
  const uint64_t* ga = reinterpret_cast<const uint64_t*>(&ca);
  const uint64_t* gb = reinterpret_cast<const uint64_t*>(&cb);
  for (int i = 0; i < 32; i++) same = same && ga[i] == gb[i];  // (the GPRs, as Cmp)
  const PPCRegister* fa = &ca.f0;
  const PPCRegister* fb = &cb.f0;
  for (int i = 0; i < 32; i++) same = same && fa[i].u64 == fb[i].u64;  // (the FPRs f0..f31)
  if (same) return;
  ++g_fail;
  if (g_shown++ < 20)
    std::printf("FAIL %s (push, lr %08llX, body top %d) at x=%d y=%d: r3 fork %llX proxy %llX, out %08X / %08X\n", what,
                static_cast<unsigned long long>(lr), a.body_top, static_cast<int>(x), static_cast<int>(y),
                static_cast<unsigned long long>(ca.r3.u64), static_cast<unsigned long long>(cb.r3.u64), outa, outb);
}

constexpr uint64_t kLrGame = 0x82460000;          // (none of the proxy's own addresses: player physics, stage code)
constexpr uint64_t kLrEnemy = 0x82300000;         // (the proxy's enemy code range [0x8223E000, 0x823C0000))
constexpr uint64_t kLrGround = cs::kGroundClassCell;
constexpr uint64_t kLrWalk = cs::kWalkCell;

void Table() {
  GuestMem m;
  Map(m);
  if (!BuildTable()) return;
  const uint64_t xs = 0, xe = 3 * kNKinds * 16 + 48, ys = 2 * 16, ye = 6 * 16;
  for (uint64_t y = ys; y < ye; y++) {
    for (uint64_t x = xs; x < xe; x++) {
      const uint64_t xx = (x & 1) ? x | 0xFFFFFFFF00000000ull : x;  // (some with an upper half set, as the game's)
      // the cell read: r3 the stage
      Cmp(m, "cell read", &FCell, &cs::cell, Ask{}, kLrGame, kStage, xx, y, 0);
      Cmp(m, "cell read", &FCell, &cs::cell, Ask{Who::kEnemy}, kLrEnemy, kStage, xx, y, 0);
      Cmp(m, "cell read", &FCell, &cs::cell, Ask{Who::kGround}, kLrGround, kStage, xx, y, 0);
      for (int32_t ytop : {static_cast<int32_t>(y) - 20, static_cast<int32_t>(y) - 6, static_cast<int32_t>(y)}) {
        Ask w{Who::kWalk};
        w.ytop = ytop;
        Cmp(m, "cell read", &FCell, &cs::cell, w, kLrWalk, kStage, xx, y, 0);
      }
      // the probes: r5 the out word, r6 passthrough (floor) / slopes (walls)
      for (uint64_t r6 : {0ull, 1ull}) {
        Cmp(m, "floor probe", &FFloor, &cs::floor_probe, Ask{}, kLrGame, x, y, kOut, r6);
        Cmp(m, "floor probe", &FFloor, &cs::floor_probe, Ask{Who::kEnemy}, kLrEnemy, x, y, kOut, r6);
        Cmp(m, "left wall probe", &FWallL, &PWallL, Ask{}, kLrGame, x, y, kOut, r6);
        Cmp(m, "left wall probe", &FWallL, &PWallL, Ask{Who::kEnemy}, kLrEnemy, x, y, kOut, r6);
        Cmp(m, "right wall probe", &FWallR, &PWallR, Ask{}, kLrGame, x, y, kOut, r6);
        Cmp(m, "right wall probe", &FWallR, &PWallR, Ask{Who::kEnemy}, kLrEnemy, x, y, kOut, r6);
      }
      Cmp(m, "ceiling probe", &FCeil, &cs::ceil_probe, Ask{}, kLrGame, x, y, kOut, 0);
      Cmp(m, "ceiling probe", &FCeil, &cs::ceil_probe, Ask{Who::kEnemy}, kLrEnemy, x, y, kOut, 0);
    }
  }
  // the push-out scans' wall probes: the proxy reads the body's top from r26 (right probe in 82456280) or r27 (left
  // probe in 82456668) and f31; the fork's copies pass PushTop of the same as body_top
  for (float top : {-40.0f, -24.0f, -8.5f}) {
    m.W32(kPlayer + 0x984, std::bit_cast<uint32_t>(top));
    for (uint64_t y = ys; y < ye; y++)
      for (uint64_t x = xs; x < xe; x++)
        for (double d : {0.0, 9.25, 20.0}) {
          const double f31 = static_cast<double>(y) + d;
          Ask a{Who::kPush};
          a.body_top = hod::collision::PushTop(m.base(), kPlayer, f31);
          for (uint64_t r6 : {0ull, 1ull}) {
            CmpPush(m, "right wall probe", &FWallR, &PWallR, a, cs::kPushRightAt0, 26, f31, x, y, r6);
            CmpPush(m, "right wall probe", &FWallR, &PWallR, a, cs::kPushRightAt1, 26, f31, x, y, r6);
            CmpPush(m, "left wall probe", &FWallL, &PWallL, a, cs::kPushLeftAt0, 27, f31, x, y, r6);
            CmpPush(m, "left wall probe", &FWallL, &PWallL, a, cs::kPushLeftAt1, 27, f31, x, y, r6);
          }
        }
  }
  std::printf("table: fork ports == proxy ports per caller: %llu comparisons\n",
              static_cast<unsigned long long>(g_cmp));
}

// The answers the table changes really differ by caller (the test would pass on ports that ignore Ask otherwise)
void Differs() {
  GuestMem m;
  Map(m);
  auto cell = [&](const Ask& a, uint32_t x, uint32_t y) {
    return hod::collision::CellAnswer(&g_t, m.base(), kStage, x, y, a);
  };
  // the player-only ledge (kinds[11], cell x 1 + 3 * 11): the game reads 0x01, enemies air
  const uint32_t lx = (1 + 3 * 11) * 16 + 4, ly = 4 * 16 + 4;
  EXPECT(cell(Ask{}, lx, ly) == 0x01, "player-only ledge, every caller: %02X", cell(Ask{}, lx, ly));
  EXPECT(cell(Ask{Who::kEnemy}, lx, ly) == 0x00, "player-only ledge, enemy: %02X", cell(Ask{Who::kEnemy}, lx, ly));
  // the one-way floor's top row (kinds[9]): solid ground (0x03) for the ground class only
  const uint32_t fx = (1 + 3 * 9) * 16 + 4, fy = 4 * 16 + 8;
  EXPECT(cell(Ask{Who::kGround}, fx, fy) == 0x03, "one-way floor top, ground: %02X", cell(Ask{Who::kGround}, fx, fy));
  EXPECT(cell(Ask{}, fx, fy) != 0x03, "one-way floor top, every caller: %02X", cell(Ask{}, fx, fy));
  // under the T quarter (kinds[1]): air to every caller, the stand-in to the walk check whose body reaches it
  const uint32_t tx = (1 + 3 * 1) * 16 + 4, ty = 4 * 16 + 10;
  Ask walk{Who::kWalk};
  walk.ytop = 4 * 16;
  EXPECT(cell(Ask{}, tx, ty) == 0x00, "under the T quarter, every caller: %02X", cell(Ask{}, tx, ty));
  EXPECT(cell(walk, tx, ty) == 0x03, "under the T quarter, the walk check: %02X", cell(walk, tx, ty));
  // the water hazard (kinds[15]): water to every caller (0x0C body, 0x08 above it), the dry hazard's 0x04 on its body
  // to the player's hazard check only (kHazard); a dry hazard (kinds[5]) and stock water read the same to it
  const uint32_t wx = (1 + 3 * 15) * 16 + 4, wy = 4 * 16 + 12, wo = 4 * 16 + 4;
  const Ask hz{Who::kHazard};
  EXPECT(cell(Ask{}, wx, wy) == 0x0C, "water hazard body, every caller: %02X", cell(Ask{}, wx, wy));
  EXPECT(cell(Ask{Who::kEnemy}, wx, wy) == 0x0C, "water hazard body, enemy: %02X", cell(Ask{Who::kEnemy}, wx, wy));
  EXPECT(cell(hz, wx, wy) == 0x04, "water hazard body, the hazard check: %02X", cell(hz, wx, wy));
  EXPECT(cell(hz, wx, wo) == 0x08 && cell(Ask{}, wx, wo) == 0x08, "water hazard open rows: water to all: %02X %02X",
         cell(hz, wx, wo), cell(Ask{}, wx, wo));
  const uint32_t dx = (1 + 3 * 5) * 16 + 4;
  EXPECT(cell(hz, dx, wy) == 0x04 && cell(Ask{}, dx, wy) == 0x04, "dry hazard body, hazard check and every caller");
  const uint32_t sx = (2 + 3 * 4) * 16 + 4;   // (the stock 0x08 next to kinds[4]: stock[4])
  EXPECT(cell(hz, sx, wy) == 0x08, "stock water, the hazard check: %02X", cell(hz, sx, wy));
}

// The kind file the Mod Loader writes for a water hazard parses in the fork (kWaterHazard: HOD_FORK_HOST); the HoD
// proxy's parser refuses the same line (tools/hodproxy/test_collshapes.cpp "needs OpenHoD")
void KindsParse() {
  std::string m;
  for (int y = 0; y < 16; y++) m += y < 8 ? "0000" : "ffff";
  const std::string t = "kinds 1\nshape 1 collision-shapes water-hazard-bottom hazard 1 " + m +
                        "\nstage stage36_00\nrow 1 11=1\ndefault_row 1\nend\n";
  static cs::Set set;
  char why[300] = "";
  const bool ok = cs::parse_kinds(t.data(), t.size(), set, why, sizeof why);
  EXPECT(cs::kWaterHazard && ok && set.shapes.size() == 1 && set.shapes[0].water && set.shapes[0].kind == cs::kHazard,
         "a water hazard shape line parses in the fork: %s", why);
}

// A stage over the HoD proxy's 255 shapes (OPENHOD_LIMITS.md L4 / §5.1): OpenHoD's u16 slots take 65535 in one stage,
// each slot naming the right shape (here through the rows: 256 rooms, so at most 512 rows of 16), and the file has no
// count of its own
void StageShapes() {
  EXPECT(cs::kMaxStageShapes == 65535 && sizeof(cs::SlotId) == 2, "the fork's stage cap: %d", cs::kMaxStageShapes);
  auto file = [](int n) {
    std::string t = "kinds 1\n";
    for (int i = 1; i <= n; i++) {
      std::string m;   // (shape i: a full-width body from row 1 + i % 12 down: a v1/v2 body build_shape takes)
      for (int y = 0; y < 16; y++) m += y >= 1 + i % 12 ? "ffff" : "0000";
      t += "shape " + std::to_string(i) + " m s" + std::to_string(i) + " solid 0 " + m + "\n";
    }
    t += "stage stage36_00\n";
    for (int r = 0; r * 16 < n; r++) {
      t += "row " + std::to_string(r + 1);
      for (int c = 0; c < 16 && r * 16 + c < n; c++) {
        char f[24];
        std::snprintf(f, sizeof f, " %02x=%d", 0x10 + c, r * 16 + c + 1);
        t += f;
      }
      t += "\n";
    }
    for (int r = 0; r * 16 < n && r < 256; r++) t += "room " + std::to_string(r) + " " + std::to_string(r + 1) + "\n";
    return t + "default_row 0\nend\n";
  };
  static cs::Set set;
  for (int n : {300, 4096, 4100}) {
    char why[300] = "";
    const std::string t = file(n);
    const bool ok = cs::parse_kinds(t.data(), t.size(), set, why, sizeof why);
    const cs::Table* tab = ok ? set.find("stage36_00") : nullptr;
    EXPECT(ok && tab && tab->nshapes == n, "%d shapes in one stage parse in the fork: %s", n, why);
    if (!tab) continue;
    int bad = 0;
    for (int k = 1; k <= n && k <= 256 * 16; k++) {   // (one room a row: the 256 rooms' rows)
      const int r = (k - 1) / 16, c = (k - 1) % 16;
      if (cs::shape_at(tab, 0x10 + c, r) != &set.shapes[k - 1]) bad++;
    }
    EXPECT(bad == 0 && tab->slot[(n - 1) / 16 + 1][0x10 + (n - 1) % 16] == n, "%d shapes: %d slots name the wrong shape", n, bad);
  }
}

// Many installed chapters, no count: 1500 stages and 9000 shapes, each stage with its own six
void ManyStages() {
  constexpr int kStages = 1500, kEach = 6;
  std::string t = "kinds 1\n";
  for (int i = 1; i <= kStages * kEach; i++) {
    std::string m;
    for (int y = 0; y < 16; y++) m += y >= 1 + i % 12 ? "ffff" : "0000";
    t += "shape " + std::to_string(i) + " m" + std::to_string(i / 100) + " s" + std::to_string(i) + " solid 0 " + m + "\n";
  }
  for (int s = 0; s < kStages; s++) {
    t += "stage st" + std::to_string(s) + "\nrow 1";
    for (int c = 0; c < kEach; c++) t += " 1" + std::to_string(c) + "=" + std::to_string(s * kEach + c + 1);
    t += "\ndefault_row 1\nend\n";
  }
  static cs::Set set;
  char why[300] = "";
  const bool ok = cs::parse_kinds(t.data(), t.size(), set, why, sizeof why);
  EXPECT(ok && set.stages.size() == kStages && set.shapes.size() == size_t{kStages} * kEach, "many stages parse: %s", why);
  int bad = 0;
  for (int s = 0; ok && s < kStages; s++) {
    const cs::Table* tab = set.find(("st" + std::to_string(s)).c_str());
    for (int c = 0; c < kEach; c++) bad += !tab || cs::shape_at(tab, 0x10 + c, 77) != &set.shapes[s * kEach + c];
  }
  EXPECT(bad == 0, "many stages: %d shapes wrong", bad);
}

std::vector<std::string> g_lines;   // (what the parser told the log)

// One bad line costs its own stage or shape, named in the log; the rest of the file is read
void BadLines() {
  auto shape = [](int i, const char* kind = "solid") {
    std::string m;
    for (int y = 0; y < 16; y++) m += y >= 8 ? "ffff" : "0000";
    return "shape " + std::to_string(i) + " mod" + std::to_string(i) + " s" + std::to_string(i) + " " + kind + " 0 " + m + "\n";
  };
  auto stage = [](const std::string& name, const std::string& body) {
    return "stage " + name + "\n" + body + "default_row 1\nend\n";
  };
  static cs::Set set;
  char why[300] = "";
  auto parse = [&](const std::string& t) {
    g_lines.clear();
    why[0] = 0;
    return cs::parse_kinds(t.data(), t.size(), set, why, sizeof why, [](const char* l) { g_lines.emplace_back(l); });
  };
  auto said = [](const char* a, const char* b) {
    for (const std::string& l : g_lines)
      if (l.find(a) != std::string::npos && l.find(b) != std::string::npos) return true;
    return false;
  };
  const std::string good = "row 1 10=1\n";
  // a bad shape (unknown kind): its code stays stock, its neighbours work
  EXPECT(parse("kinds 1\n" + shape(1) + shape(2, "jelly") + shape(3) + stage("a", "row 1 10=1 11=2 12=3\n")) &&
             g_lines.size() == 1 && said("line 3: shape s2 ", "an unknown kind"),
         "a bad shape is named: %s", g_lines.empty() ? why : g_lines[0].c_str());
  if (const cs::Table* a = set.find("a")) {
    EXPECT(cs::shape_at(a, 0x10, 0) == &set.shapes[0] && !cs::shape_at(a, 0x11, 0) &&
               cs::shape_at(a, 0x12, 0) == &set.shapes[2] && a->nshapes == 3,
           "a bad shape's cells are stock, the others keep theirs");
  } else {
    EXPECT(false, "the stage of a bad shape is kept");
  }
  // a stage with a bad line, a stage listed twice (the first counts), a stage with no end, a bad name, a stray line
  EXPECT(parse("kinds 1\n" + shape(1) + shape(2) + stage("a", good) + stage("b", "row 1 30=1\n") + stage("c", good) +
               stage("c", "row 1 10=2\n") + "stage d\nrow 1 10=1\n" + stage("e", good) + stage("f-g", good) + "what\n" +
               stage("b", "row 1 10=2\n") + "stage z\nrow 1 10=1\n"),
         "a file with bad stages is read: %s", why);
  EXPECT(set.stages.size() == 4 && set.find("a") && set.find("b") && set.find("c") && set.find("e") && !set.find("d") &&
             !set.find("z"),
         "the good stages are kept: %zu", set.stages.size());
  EXPECT(g_lines.size() == 6 && said("stage b ", "0x10-0x1F") && said("stage c ", "twice") && said("stage d ", "no end") &&
             said("stage f-g ", "bad stage name") && said("the line ", "outside a stage") && said("stage z ", "no end"),
         "each bad stage is named once: %zu lines", g_lines.size());
  if (set.find("c") && set.find("b"))
    EXPECT(cs::shape_at(set.find("c"), 0x10, 0) == &set.shapes[0] && cs::shape_at(set.find("b"), 0x10, 0) == &set.shapes[1],
           "the first of two stages counts, a dropped one doesn't");
  // a bad end (a stage without default_row) drops that stage only, and the next line is read
  EXPECT(parse("kinds 1\n" + shape(1) + "stage a\nrow 1 10=1\nend\n" + stage("b", good)) && set.stages.size() == 1 &&
             set.find("b") && g_lines.size() == 1,
         "a stage without default_row is left out alone");
  // a stage without a shape still answers (stock)
  EXPECT(parse("kinds 1\nstage a\ndefault_row 0\nend\n") && set.find("a") && !cs::shape_at(set.find("a"), 0x10, 3),
         "a stage without shapes is stock");
  // many bad lines: 100 are named, then how many more
  std::string many = "kinds 1\n" + shape(1) + stage("a", good);
  for (int i = 0; i < 250; i++) many += "what\n";
  EXPECT(parse(many) && g_lines.size() == 101 && said("150 more", "left out"), "many bad lines: %zu", g_lines.size());
  // what breaks the file's order refuses it
  EXPECT(!parse("kinds 9\n" + shape(1) + stage("a", good)) && set.stages.empty(), "a later version refuses the file");
  EXPECT(!parse("kinds 1\n" + shape(1) + shape(3) + stage("a", good)) && std::strstr(why, "shape numbers"), "a shape number: %s", why);
  EXPECT(!parse("kinds 1\n" + shape(1) + stage("a", good) + shape(2)) && std::strstr(why, "before the stages"), "a late shape: %s", why);
  EXPECT(!parse("kinds 1\n" + shape(1) + stage("a", "row 2 10=1\n")) && std::strstr(why, "no stage tables"), "no stage left: %s", why);
}

// Per-cell shapes (kinds 5, OPENHOD_LIMITS.md §5.3): a room with more than 16 shapes names the rest per cell in the
// stage's grid. A grid cell (code 0x10-0x1F) answers its grid shape, the same Shape the room table gives for that shape
// (so CellAnswer's stand-ins are the room path's at every point); a code below 0x10, a point outside the grid and a
// grid entry of 0 answer as the room table; the parser refuses a grid before kinds 5, a cells line before its grid, a
// run past the grid, an undefined shape (that stage alone is left out); grids over the whole file's memory bound too.
void PerCell() {
  auto shape = [](int i) {
    std::string m;
    for (int y = 0; y < 16; y++) m += y >= 1 + i % 12 ? "ffff" : "0000";
    return "shape " + std::to_string(i) + " m p" + std::to_string(i) + " solid 0 " + m + "\n";
  };
  std::string t = "kinds 5\n";
  for (int i = 1; i <= 20; i++) t += shape(i);
  // room 0: row 1 has 0x10..0x1F = shapes 1..16; shapes 17..20 sit per cell in a 4 x 2 grid
  t += "stage stage36_00\nrow 1";
  for (int c = 0; c < 16; c++) {
    char f[24];
    std::snprintf(f, sizeof f, " %02x=%d", 0x10 + c, c + 1);
    t += f;
  }
  t += "\nroom 0 1\ndefault_row 0\ngrid 4 2\ncells 0 1 17 18\ncells 1 3 20\ncells 1 0 19\nend\n";
  static cs::Set set;
  char why[300] = "";
  const bool ok = cs::parse_kinds(t.data(), t.size(), set, why, sizeof why);
  const cs::Table* tab = ok ? set.find("stage36_00") : nullptr;
  EXPECT(ok && tab && tab->gw == 4 && tab->gh == 2, "a kinds 5 file with a grid parses: %s", why);
  if (!tab) return;
  int bad = 0;
  for (int yy = 0; yy < 16; yy++)
    for (int xx = 0; xx < 16; xx++) {
      // cell (1,0) -> shape 17, (2,0) -> 18, (0,1) -> 19, (3,1) -> 20, at every pixel of the cell
      bad += cs::shape_here(tab, 0x10, 0, 16 * 1 + xx, yy) != &set.shapes[16];
      bad += cs::shape_here(tab, 0x1F, 0, 16 * 2 + xx, yy) != &set.shapes[17];
      bad += cs::shape_here(tab, 0x13, 0, xx, 16 + yy) != &set.shapes[18];
      bad += cs::shape_here(tab, 0x10, 0, 16 * 3 + xx, 16 + yy) != &set.shapes[19];
      // a grid entry of 0 (cell (0,0)): the room table's answer for the code
      bad += cs::shape_here(tab, 0x12, 0, xx, yy) != cs::shape_at(tab, 0x12, 0);
      // a code below 0x10 in a grid cell: the room path (stock codes the game writes keep theirs)
      bad += cs::shape_here(tab, 0x03, 0, 16 + xx, yy) != cs::shape_at(tab, 0x03, 0);
      // outside the grid (x past 4 cells, y past 2, negative): the room table
      bad += cs::shape_here(tab, 0x11, 0, 16 * 4 + xx, yy) != cs::shape_at(tab, 0x11, 0);
      bad += cs::shape_here(tab, 0x11, 0, 16 + xx, 32 + yy) != cs::shape_at(tab, 0x11, 0);
      bad += cs::shape_here(tab, 0x11, 0, (uint64_t)(int64_t)(-16 + xx), yy) != cs::shape_at(tab, 0x11, 0);
    }
  EXPECT(bad == 0, "per-cell lookups: %d wrong answers", bad);
  EXPECT(cs::shape_at(tab, 0x10, 0) == &set.shapes[0], "the room row still answers shape 1 for 0x10");

  auto refused = [&](const std::string& body, const char* part, const char* what) {
    std::string f = "kinds 5\n" + shape(1) + shape(2) + "stage stage36_00\nrow 1 10=1\nroom 0 1\ndefault_row 0\n" +
                    body + "end\n";
    static cs::Set s2;
    char w2[300] = "";
    g_lines.clear();
    const bool r = cs::parse_kinds(f.data(), f.size(), s2, w2, sizeof w2, [](const char* l) { g_lines.emplace_back(l); });
    EXPECT(!r && s2.stages.empty() && g_lines.size() == 1 && g_lines[0].find(part) != std::string::npos,
           "%s refused: %s", what, g_lines.empty() ? w2 : g_lines[0].c_str());
  };
  refused("cells 0 0 1\n", "before the stage's grid", "a cells line before its grid");
  refused("grid 2 2\ncells 0 1 1 2\n", "past the grid", "a run past the grid's width");
  refused("grid 2 2\ncells 2 0 1\n", "inside the grid", "a row outside the grid");
  refused("grid 2 2\ncells 0 0 3\n", "does not define", "an undefined shape");
  refused("grid 2 2\ngrid 2 2\n", "one grid line", "two grid lines");
  refused("grid 4097 1\n", "a grid line is", "a grid side past 4096");
  {
    std::string f = "kinds 4\n" + shape(1) + "stage stage36_00\nrow 1 10=1\nroom 0 1\ndefault_row 0\ngrid 2 2\nend\n";
    static cs::Set s3;
    char w3[300] = "";
    g_lines.clear();
    EXPECT(!cs::parse_kinds(f.data(), f.size(), s3, w3, sizeof w3, [](const char* l) { g_lines.emplace_back(l); }) &&
               g_lines.size() == 1 && g_lines[0].find("kinds 5") != std::string::npos,
           "a grid line in a kinds 4 file refused: %s", w3);
  }
  {
    // the whole file's memory bound: 66 stages of 4096 x 1024 grids (4194304 cells each), 64 fit
    std::string f = "kinds 5\n" + shape(1);
    for (int k = 0; k < 66; k++)
      f += "stage s" + std::to_string(k) + "\nrow 1 10=1\nroom 0 1\ndefault_row 0\ngrid 4096 1024\nend\n";
    static cs::Set s4;
    char w4[300] = "";
    g_lines.clear();
    EXPECT(cs::parse_kinds(f.data(), f.size(), s4, w4, sizeof w4, [](const char* l) { g_lines.emplace_back(l); }) &&
               s4.stages.size() == 64 && g_lines.size() == 2 && g_lines[0].find("in all") != std::string::npos,
           "grids over the file's memory bound are left out: %zu stages, %s", s4.stages.size(), w4);
    s4 = cs::Set{};
  }
}

}  // namespace

int main() {
  cs::g_call.findobj = AsFn(&gen_sub_823C3F30);
  cs::g_call.circ = AsFn(&gen_sub_823C44D0);
  cs::g_call.quad = AsFn(&gen_sub_823C4708);
  Stock();
  Table();
  Differs();
  KindsParse();
  StageShapes();
  ManyStages();
  BadLines();
  PerCell();
  if (g_fail) {
    std::printf("test_collision: %d failure(s)\n", g_fail);
    return 1;
  }
  std::printf("test_collision: all passed\n");
  return 0;
}
