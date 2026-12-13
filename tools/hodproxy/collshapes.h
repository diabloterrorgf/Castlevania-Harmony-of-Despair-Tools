// collshapes.h: the HoD proxy's part of the game mod "Extended collision" (half and quarter blocks, cell codes
// 0x11-0x16). Spec: docs/research/COLLISION_SHAPES.md; the game's behaviour ported here:
// docs/research/COLLISION_PROBES_FLOOR.md and COLLISION_PROBES_WALLS.md.
//
// Ports of five functions of the exe (Wrexxial v0.6.0's recompiled TU2 default.xex), each a full port (no
// trampoline), written from the recompiled code instruction by instruction, with 64-bit register arithmetic where the
// game has it (the returned r3 is the game's to the bit, also its upper half):
//   sub_823C31D8  cell read (stage r3, x r4, y r5 -> r3 code)
//   sub_823C2D80  floor probe   (x, y, Obj** out, passthrough -> r3 push <= 0)
//   sub_823C29C8  ceiling probe (x, y, Obj** out -> r3 push >= 0)
//   sub_823C2468  wall probe, left side (x, y, Obj** out, slopes -> r3 push >= 0)
//   sub_823C2720  wall probe, right side (x, y, Obj** out, slopes -> r3 push <= 0)
// With ext == false each port must equal the game's function. The boot self-check (hodproxy.cpp) compares them for
// every code and in-cell position with the collision objects off (no object list), then the object (moving platform)
// paths in an object pass (the image constants they read put into its scratch memory; test_collshapes.py also
// compares them with the whole image). With ext == true the ports read the
// published code table g_table (the engine kind collision_shapes, spec v0.28 B/C, plan §8; none published: stock):
//   * a cell whose code (the cell read's answer: the override byte when non-zero, else the main low byte) the table
//     allocates to a shape in the main cell's room (its high byte) is that shape's;
//   * the cell read gives everyone who calls it a stock stand-in for the point asked (Shape::standin, §8.4);
//   * the four probes answer from the shape's run tables (§8.2), as the six blocks' part_of did before (the golden
//     test checks Enhanced Level Editor Features' six markup entries at 0x11-0x16 against those ports bit for bit).
// The collision objects (moving platforms) come first, as in the game: the ports call the game's own sub_823C3F30 and,
// for circle / quad shapes in the walls and quads in the floor and ceiling, sub_823C44D0 / sub_823C4708, with the
// same arguments and the same stack frame layout the game uses.
//
// What a port changes in the PPC context: r3 (the result), and around the calls it makes the argument registers
// r3-r8, r1 (lowered by the game's frame size during the calls, then back) and lr (back to the caller's at the end,
// as the game's __restgprlr does, with r12 = that lr); fpscr's flush mode follows the game's sequence on the object
// paths. Non-volatile registers are never touched, nor are r0, r2, the FPRs or the vector registers (the vector math
// runs in host registers). Callers do rely on registers the game's function leaves alone (the Xbox compiler's
// whole-program register use): r4 / r5 across the cell read (11 call sites read them after it) and f1-f11 across all
// five; the ports touch a subset of what the game's functions touch, so this holds. The game's functions also leave
// values in r6-r11, cr0, cr6 and xer, which no caller reads before writing them (read from all 564 call sites in the
// recompiled code, 2026-11-22; none reads f0, f12 or f13, the probes' object-path scratch, after a probe). The self-check
// compares r0, r2, r4 / r5 (cell read) and the FPRs (all for the cell read; but f0, f12, f13 for the probes) as well.
#pragma once
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>

#include <cmath>
#include <climits>
#include <cstdint>
#include <cstdio>
#include <cstring>

#include "ctxlayout.h"   // (f0's offset in the register file: HOD_CTX_F0)
#include <emmintrin.h>
#include <initializer_list>
#include <intrin.h>
#include <memory>
#include <string>
#include <string_view>
#include <vector>

namespace collshapes {

using Fn = void (*)(void* ctx, uint8_t* base);

struct Callees {       // the game's own functions the ports call (host pointers from the dispatcher)
  Fn findobj = nullptr;  // sub_823C3F30: the collision object at a point
  Fn circ = nullptr;     // sub_823C44D0: wall depth in a circle shape
  Fn quad = nullptr;     // sub_823C4708: depth in a quad shape
};
inline Callees g_call;

// A diagnostic only (hodproxy.cpp sets it when HOD_COLLSHAPES_TRACE=1 too; never during the self-check): each time a
// port meets one of the six codes, what it gave and the guest address it was called from (lr).
using TraceFn = void (*)(const char* what, uint32_t code, uint64_t x, uint64_t y, int64_t result, uint64_t lr);
inline TraceFn g_trace = nullptr;

constexpr uint32_t kStageVar = 0x8291D918;   // Stage* g_stage
constexpr uint32_t kZeroVec = 0x8291DF80;    // the "other shape" result vector (zeros in the image)
constexpr uint32_t kHalfVec = 0x821F88C0;    // {0.5, 0.5, 0.5, 0.5}: the circle's Newton step
constexpr uint32_t kFlush = 0x8040;          // MXCSR FTZ | DAZ (the SDK's FPSCRRegister::FlushMask)

// (the legacy six codes: the self-check's maps leave them out when it runs with ext on)
inline bool ext_code(uint32_t c) { return c >= 0x11 && c <= 0x16; }

// ---- the engine kind collision_shapes (spec v0.28 B, C, E; plan §8.4, §8.7, §8.8)
// A shape's tables, built once at boot from its mask, kind and water, exactly as tools/hodlib/kinds.py shape_tables
// does (both are checked against tools/hodlib/tests/collision_shape_vectors.json): index (y & 15) * 16 + (x & 15).
// mode 1 on a body pixel; top / bottom the vertical run through it (first row, exclusive end); left / right the
// horizontal run; all four 0 on open pixels; standin the stock code the cell read gives every other caller there.
// The one-way kinds (kinds 4, docs/research/ONE_WAY_COLLISION.md §2; kinds.py KINDS_ONEWAY): only the right wall
// probe 2720 (bodies moving right: kWallRight), only the left one 2468 (moving left: kWallLeft) or only the ceiling
// probe (kCeilingOnly) sees the body; no floor, and every other caller's cell read gives air (0x00), so the walk and
// ground checks let a body in and the probes push it back out on the blocking side only. A whole cell is allowed.
// The player-only kind (kinds 4, ONE_WAY_COLLISION.md §5; kinds.py KIND_PLAYER): no body of its own but a stock
// one-way floor code (alias: a jump-through ledge 0x01 / 0x09 or a floor slope piece, alias_code_ok) that the cell read
// and every probe use in its place, except for callers in the game's enemy code (enemy_caller), which read air (0x00):
// stairs the player walks and enemies ignore.
// The one-way floor (kinds 4, ONE_WAY_COLLISION.md §7; kinds.py "oneway-floor"): only the floor probe sees the body,
// as a platform's does but never dropped through (`pass` ignored); stand-ins as a platform's (0x01 / 0x21 / 0x31:
// the walk check lets bodies pass sideways), except the ground-class read 82454AA8 (lr kGroundClassCell), which gets
// 0x03 on the body's top row: class 1 (solid ground) where a platform gives class 2, so the player never starts a
// drop-through there. A whole cell is allowed; no water.
enum Kind : uint8_t { kSolid, kPlatform, kHazard, kHazardPlatform, kWallRight, kWallLeft, kCeilingOnly, kPlayerOnly,
                      kFloorOnly, kKinds };
inline const char* const kKindNames[kKinds] = {"solid", "platform", "hazard", "hazard-platform", "oneway-wall-right",
                                               "oneway-wall-left", "oneway-ceiling", "player-only", "oneway-floor"};
inline bool oneway_kind(int k) { return k == kWallRight || k == kWallLeft || k == kCeilingOnly || k == kFloorOnly; }
// The ground class under a point (sub_82454AA8) reads the cell here (its cell read's return address): the one caller
// whose code decides between solid ground (class 1, no drop-through) and one-way ground (class 2, 7, 8: the player may
// drop; sub_82455120 sorts the classes) [code, 2026-12-04]
constexpr uint32_t kGroundClassCell = 0x82454B24;
// The player's walk check (sub_82455AD0) reads the cell here (82455F70 -> 82455F74): its samples run from the body's
// top row Ytop (r27, non-volatile, unchanged by the loop: 82455F4C mr r31, r27) to Ybot (r28) 16 px apart, so in a
// cell every sample but the top one stands for the 16 rows above it [code, 2026-12-08]
constexpr uint32_t kWalkCell = 0x82455F74;
struct Shape {
  uint8_t mode[256], top[256], bottom[256], left[256], right[256], standin[256];
  bool floor, ceil, wall_l, wall_r, drop;   // which probes see the body (wall_l: 2468, wall_r: 2720); drop: `pass`
                                            // (dropping down) passes its floor
  uint8_t kind, water;
  uint8_t below[16];                        // per column: the first open row under a T column's body (16: none);
                                            // rows from there read `empty` except to the walk check (cell())
  uint8_t empty;                            // (the kind's empty code: 0x00, or 0x08 with water)
  uint8_t alias;                          // (kPlayerOnly: the stock code it stands for; 0 for every other kind)
};
// The stock codes a player-only shape may stand for (kinds.py ALIAS_CODES): the one-way floors 0x01 / 0x09 and every
// floor slope piece without the wall bit (45°: offset 0; over 2 cells: offsets 0 and 8 px; over 4 cells: 0, 4, 8, 12;
// mirrored or not, water or not): the codes the floor probe treats as one-way floors.
inline bool alias_code_ok(uint32_t c) {
  if (c == 0x01 || c == 0x09) return true;
  if ((c & 0x03) != 0x01 || !(c & 0xC0)) return false;
  uint32_t n = c >> 6, off = (c >> 4) & 3;   // (1: 45°, 2: over 2 cells, 3: over 4 cells)
  return n == 3 || (n == 2 && !(off & 1)) || (n == 1 && off == 0);
}
// Callers in the game's enemy code [inferred, ONE_WAY_COLLISION.md §5]: the enemy framework, its services for the
// enemy DLLs (8225B080 ... 8225B150) and the enemy classes the exe carries (zombie 8236E790, axe armor 822F..., the
// harpy 822D..., ...) lie in [0x8223E000, 0x823C0000); the player's physics (82454AA8 ... 82458D18), the stage code
// (823C...) and everything above it do not. lr: the guest return address the port was called with.
constexpr uint32_t kEnemyCodeLo = 0x8223E000, kEnemyCodeHi = 0x823C0000;
inline bool enemy_caller(uint64_t lr) { return (uint32_t)lr >= kEnemyCodeLo && (uint32_t)lr < kEnemyCodeHi; }
// A player-only shape becomes its stock code (or air for an enemy caller) in *code, and null: the stock path answers
inline const Shape* resolve(const Shape* sh, uint32_t* code, uint64_t lr) {
  if (!sh || !sh->alias) return sh;
  *code = enemy_caller(lr) ? 0x00 : sh->alias;
  return nullptr;
}
// A stage's code table (immutable once published): room -> row -> code -> the stage's shape (0: stock). Row 0 is all
// zero (a stock-only room), shapes[0] is null, so a lookup is three loads with no branch.
struct Table {
  const uint16_t* room_row;     // [256]
  const uint8_t (*slot)[256];   // [rows + 1][256]
  const Shape* shapes[256];
  int nshapes, nrows;
  char name[32];
  char mods[200];               // (the log line's "from <mods>")
};
inline const Table* volatile g_table = nullptr;   // the current stage's (published at the stage enter), or null
inline const Shape* shape_at(const Table* t, uint32_t code, uint32_t room) {
  return t->shapes[t->slot[t->room_row[room & 0xFF]][code & 0xFF]];
}
inline int at(uint64_t x, uint64_t y) { return (int)((((uint32_t)y & 15) << 4) | ((uint32_t)x & 15)); }

// A body column's profile as the stand-ins see it (§8.4; v2, COLLISION_SHAPES.md §7.2; kinds.py quantised_profile):
// 0 E empty, 1 F full, 2 T rows 0-7, 3 B rows 8-15, a half counting as body when kHalfMin or more of its 8 rows are.
// For a v1 column (empty, full or exactly one half) this is its exact profile.
constexpr int kHalfMin = 4, kV2Tolerance = 4;
inline int column_profile(const uint16_t rows[16], int x) {
  int top = 0, bottom = 0;
  for (int y = 0; y < 16; y++) (y < 8 ? top : bottom) += (rows[y] >> (15 - x)) & 1;
  bool t = top >= kHalfMin, b = bottom >= kHalfMin;
  return t && b ? 1 : t ? 2 : b ? 3 : 0;
}
// The largest distance in rows between a body row of column x and the nearest row of profile prof, or the other way
// round; 16 when one of them is empty and the other is not, 0 when both are (kinds.py column_offset)
inline int column_offset(const uint16_t rows[16], int x, int prof) {
  static const uint8_t kLo[4] = {0, 0, 0, 8}, kHi[4] = {0, 16, 8, 16};   // (the profile's rows: [lo, hi))
  int lo = kLo[prof], hi = kHi[prof], body[16], nb = 0, worst = 0;
  for (int y = 0; y < 16; y++)
    if ((rows[y] >> (15 - x)) & 1) body[nb++] = y;
  if (!nb || lo == hi) return nb || lo != hi ? 16 : 0;
  for (int i = 0; i < nb; i++) {   // (a body row to the nearest profile row)
    int y = body[i], d = y < lo ? lo - y : y >= hi ? y - (hi - 1) : 0;
    if (d > worst) worst = d;
  }
  for (int r = lo; r < hi; r++) {   // (a profile row to the nearest body row)
    int d = 16;
    for (int i = 0; i < nb; i++) {
      int e = body[i] > r ? body[i] - r : r - body[i];
      if (e < d) d = e;
    }
    if (d > worst) worst = d;
  }
  return worst;
}
// The stand-in table (§8.4; kinds.py STANDINS): [kind][water][profile] = {code at rows < 8, code at rows >= 8};
// 0xFF: that profile is refused for that kind (hazard-platform's B; water with the hazard kinds)
inline const uint8_t kStandins[kKinds][2][4][2] = {
    {{{0x00, 0x00}, {0x03, 0x03}, {0x03, 0x03}, {0x00, 0x33}}, {{0x08, 0x08}, {0x0B, 0x0B}, {0x0B, 0x0B}, {0x08, 0x3B}}},
    {{{0x00, 0x00}, {0x01, 0x01}, {0x21, 0x21}, {0x00, 0x31}}, {{0x08, 0x08}, {0x09, 0x09}, {0x29, 0x29}, {0x08, 0x39}}},
    {{{0x00, 0x00}, {0x04, 0x04}, {0x04, 0x00}, {0x00, 0x04}}, {{0xFF, 0xFF}, {0xFF, 0xFF}, {0xFF, 0xFF}, {0xFF, 0xFF}}},
    {{{0x00, 0x00}, {0x05, 0x05}, {0x05, 0x00}, {0xFF, 0xFF}}, {{0xFF, 0xFF}, {0xFF, 0xFF}, {0xFF, 0xFF}, {0xFF, 0xFF}}},
    {{{0x00, 0x00}, {0x00, 0x00}, {0x00, 0x00}, {0x00, 0x00}}, {{0xFF, 0xFF}, {0xFF, 0xFF}, {0xFF, 0xFF}, {0xFF, 0xFF}}},
    {{{0x00, 0x00}, {0x00, 0x00}, {0x00, 0x00}, {0x00, 0x00}}, {{0xFF, 0xFF}, {0xFF, 0xFF}, {0xFF, 0xFF}, {0xFF, 0xFF}}},
    {{{0x00, 0x00}, {0x00, 0x00}, {0x00, 0x00}, {0x00, 0x00}}, {{0xFF, 0xFF}, {0xFF, 0xFF}, {0xFF, 0xFF}, {0xFF, 0xFF}}},
    {{{0xFF, 0xFF}, {0xFF, 0xFF}, {0xFF, 0xFF}, {0xFF, 0xFF}}, {{0xFF, 0xFF}, {0xFF, 0xFF}, {0xFF, 0xFF}, {0xFF, 0xFF}}},   // (player-only: no body)
    {{{0x00, 0x00}, {0x01, 0x01}, {0x21, 0x21}, {0x00, 0x31}}, {{0xFF, 0xFF}, {0xFF, 0xFF}, {0xFF, 0xFF}, {0xFF, 0xFF}}},   // (one-way floor: a platform's, dry)
};
// Builds a shape from its mask (16 rows, row 0 first, bit 15 = x 0) under the v1 and v2 body rules (spec v0.28 E;
// COLLISION_SHAPES.md §7.2, kinds.py check_body). False with the reason on a body the engine can't answer for (the
// loader refuses the same bodies first). The probes answer any body from the run tables; the stand-ins come from each
// column's quantised profile, which must lie within kV2Tolerance rows of the column's body both ways.
inline bool build_shape(Shape& s, const uint16_t rows[16], int kind, bool water, char* why, size_t whyn) {
  memset(&s, 0, sizeof s);
  int prof[16], body = 0;
  for (int y = 0; y < 16; y++)
    for (int x = 0; x < 16; x++) body += (rows[y] >> x) & 1;
  if (kind < 0 || kind >= kKinds || kind == kPlayerOnly) return snprintf(why, whyn, "an unknown kind"), false;
  if (!body) return snprintf(why, whyn, "the body is empty"), false;
  if (body == 256 && !oneway_kind(kind)) return snprintf(why, whyn, "the body is the whole cell"), false;
  if (water && kind != kSolid && kind != kPlatform) return snprintf(why, whyn, "water only with solid or platform"), false;
  for (int x = 0; x < 16; x++)
    if (column_offset(rows, x, prof[x] = column_profile(rows, x)) > kV2Tolerance)
      return snprintf(why, whyn, "column %d is more than %d rows from the cell's halves (free heights, v2)", x, kV2Tolerance), false;
  for (int x = 1; x < 16; x++)
    if (x != 8 && prof[x] != prof[x - 1])
      return snprintf(why, whyn, "columns %d-%d differ by halves (bodies change only at column 8)", x & 8, (x & 8) + 7), false;
  for (int x = 0; x < 16; x++)
    if (kStandins[kind][water][prof[x]][0] == 0xFF)
      return snprintf(why, whyn, "a hazard-platform body starts at row 0 (no stock hazard ledge at row 8)"), false;
  auto px = [&](int x, int y) { return (rows[y] >> (15 - x)) & 1; };
  // Stand-ins (§7.2, K10-G2): the profile's code, except (a) open rows above the column's first body row take the empty
  // code (the ground-class check 82454AA8 calls a full code ground whatever the floor probe says, and the walk check
  // 82455AD0 samples the row above the surface: both must see air there) and (b) body rows whose half reads empty
  // (B rows 5-7, ...) take the other half's code (half codes 0x3x let the probe decide the ground). v1: unchanged.
  const uint8_t empty = kStandins[kind][water][0][0];
  s.empty = empty;
  for (int x = 0; x < 16; x++) {
    int first = 0, last = 15;
    while (first < 16 && !px(x, first)) first++;
    while (last >= 0 && !px(x, last)) last--;
    s.below[x] = prof[x] == 2 && last < 15 ? (uint8_t)(last + 1) : 16;   // (T columns only: see cell())
    for (int y = 0; y < 16; y++) {
      int i = y * 16 + x;
      uint8_t code = kStandins[kind][water][prof[x]][y >= 8];
      if (!px(x, y) && y < first) code = empty;
      else if (px(x, y) && code == empty) code = kStandins[kind][water][prof[x]][y < 8];
      s.standin[i] = code;
      if (!px(x, y)) continue;
      s.mode[i] = 1;
      int a = y, e = y;
      while (a > 0 && px(x, a - 1)) a--;
      while (e < 16 && px(x, e)) e++;
      s.top[i] = (uint8_t)a, s.bottom[i] = (uint8_t)e;
      a = x, e = x;
      while (a > 0 && px(a - 1, y)) a--;
      while (e < 16 && px(e, y)) e++;
      s.left[i] = (uint8_t)a, s.right[i] = (uint8_t)e;
    }
  }
  s.kind = (uint8_t)kind, s.water = water;
  s.floor = kind != kHazard;
  s.drop = kind == kPlatform || kind == kHazardPlatform;
  s.floor = s.floor && (!oneway_kind(kind) || kind == kFloorOnly);   // (the one-way floor: never dropped through)
  s.ceil = kind == kSolid || kind == kCeilingOnly;
  s.wall_l = kind == kSolid || kind == kWallLeft;
  s.wall_r = kind == kSolid || kind == kWallRight;
  return true;
}
// A player-only shape standing for stock code `code` (no tables: resolve() hands every caller the code or air)
inline bool build_alias(Shape& s, uint32_t code, char* why, size_t whyn) {
  memset(&s, 0, sizeof s);
  if (!alias_code_ok(code)) return snprintf(why, whyn, "0x%02X is no one-way floor code (0x01, 0x09 or a floor slope piece)", code), false;
  s.kind = kPlayerOnly, s.alias = (uint8_t)code;
  return true;
}

// ---- the PPC context (both SDKs: r3, r0, r1, r2, r4 ... r31, then lr; Wrexxial's fpscr.csr at 0x144)
inline uint64_t& R(void* c, int n) {
  int i = n == 3 ? 0 : n == 0 ? 1 : n == 1 ? 2 : n == 2 ? 3 : n;
  return ((uint64_t*)c)[i];
}
inline uint64_t& LR(void* c) { return *(uint64_t*)((uint8_t*)c + 0x100); }
inline uint32_t& CSR(void* c) { return *(uint32_t*)((uint8_t*)c + 0x144); }
inline void flush_on_uncond(void* c) { CSR(c) |= kFlush; _mm_setcsr(CSR(c)); }
inline void flush_off_uncond(void* c) { CSR(c) &= ~kFlush; _mm_setcsr(CSR(c)); }
inline void flush_off(void* c) {
  if (CSR(c) & kFlush) { CSR(c) &= ~kFlush; _mm_setcsr(CSR(c)); }
}

// ---- guest memory (big-endian; the SDK's 0x1000 host offset above 0xE0000000)
inline volatile uint8_t* GA(uint8_t* b, uint32_t a) { return (volatile uint8_t*)(b + a + (a >= 0xE0000000u ? 0x1000u : 0u)); }
inline uint32_t L32(uint8_t* b, uint32_t a) { return _byteswap_ulong(*(volatile uint32_t*)GA(b, a)); }
inline uint32_t L16(uint8_t* b, uint32_t a) { return _byteswap_ushort(*(volatile uint16_t*)GA(b, a)); }
inline uint32_t L8(uint8_t* b, uint32_t a) { return *GA(b, a); }
inline void S32(uint8_t* b, uint32_t a, uint32_t v) { *(volatile uint32_t*)GA(b, a) = _byteswap_ulong(v); }
inline float LF(uint8_t* b, uint32_t a) { uint32_t u = L32(b, a); float f; memcpy(&f, &u, 4); return f; }
inline void SF(uint8_t* b, uint32_t a, float f) { uint32_t u; memcpy(&u, &f, 4); S32(b, a, u); }

// (keeps a value's computation on its side of an MXCSR change: the flush mode decides denormal results)
inline void pin(__m128& v) { __asm__ volatile("" : "+x"(v)); }
inline void pin(float& v) { __asm__ volatile("" : "+x"(v)); }
inline __m128 V(float f) { return _mm_set1_ps(f); }   // (every op below is lane-wise: lane 0 is the one read back)
inline float F(__m128 v) { return _mm_cvtss_f32(v); }

// int -> float as the game: extsw, fcfid, frsp
inline float to_f(uint64_t r) { return (float)(double)(int64_t)(int32_t)(uint32_t)r; }
// fctiwz of a float read back with lfs, then lwz of its low word (as the game reads it: a u32, zero-extended)
inline uint32_t fctiwz_word(float res) {
  double f = (double)res;
  int64_t v = std::isnan(f) ? int64_t(0x80000000U) : (f > double(INT_MAX)) ? INT_MAX : _mm_cvttsd_si32(_mm_load_sd(&f));
  return (uint32_t)v;
}

// ---- sub_823C31D8, the cell read: the low byte of the u16 cell (off-map / no array: 3) unless the override byte is
// non-zero. (floor(v / 16) for the cell, as srawi + addze on v - 15 for negative v)
inline int32_t cell_div(uint64_t v) {
  int32_t t = (int32_t)(uint32_t)v < 0 ? (int32_t)((uint32_t)v - 15u) : (int32_t)(uint32_t)v;
  return t / 16;
}
// (room: the main cell's high byte, the room number; 0 off-map or without the main array)
inline uint32_t cell_raw(uint8_t* b, uint32_t s, uint64_t x, uint64_t y, uint32_t* room = nullptr) {
  int32_t cx = cell_div(x), cy = cell_div(y);
  uint32_t mainv = 3, ov = 0;
  uint32_t cells = L32(b, s + 20);
  if (cells) {
    uint32_t h = L32(b, s + 16), w = L16(b, h + 4);
    if (cx >= 0 && cx < (int32_t)w && cy >= 0 && cy < (int32_t)L16(b, h + 6))
      mainv = L16(b, (((uint32_t)w * (uint32_t)cy + (uint32_t)cx) << 1) + cells);
  }
  uint32_t lay = L32(b, s + 24);
  if (lay) {
    uint32_t h = L32(b, s + 16), w = L16(b, h + 4);
    if (cx >= 0 && cx < (int32_t)w && cy >= 0 && cy < (int32_t)L16(b, h + 6))
      ov = L8(b, (uint32_t)w * (uint32_t)cy + lay + (uint32_t)cx);
  }
  if (room) *room = (mainv >> 8) & 0xFF;
  return (ov & 0xFF) ? (ov & 0xFF) : (mainv & 0xFF);
}
// The shape of the cell at (x, y) in the published table, or null (code: the cell read's answer)
inline const Shape* shape_cell(const Table* t, uint8_t* b, uint32_t s, uint64_t x, uint64_t y, uint32_t* code) {
  uint32_t room = 0;
  *code = s ? cell_raw(b, s, x, y, &room) : 0;
  return t && s ? shape_at(t, *code, room) : nullptr;
}

// What the cell read gives every other caller for a shape's cell: the stand-in for the point asked (§8.4). Callers
// that classify the cell themselves (the player's ground and step checks, sub_82454AA8 / sub_82456150 ...) assume the
// code fills the cell, so a fixed 0x03 made them stand players on a bottom quarter's cell top and stop them at a
// left-part shape's cell edge (found in game 2026-11-22); hence per point, from the column's profile (v2: air above
// the body's top, build_shape). (The player's
// walk asks the cell read at its feet rows, rows 8 and 15 of the floor-row cell (seen in the trace, 2026-11-22), so a
// solid top-half column answers 0x03 in all rows: it blocks the walk, and standing on it is unchanged.) Never the raw
// code (0x14-0x16 carry the hazard bit 0x04).
// Under the body (B-editor-floating-quarter, 2026-12-08): that full-column fill is for the walk check alone. In a T
// column (a top quarter's, or a v2 body quantised to rows 0-7) the open rows under the body (Shape::below) read the
// kind's empty code to every caller (enemy edge checks, items, shots, the water test: the space under a floating top
// quarter is free), and the fill (the standin table) only to the walk check (lr kWalkCell) when its body reaches the
// column's last body row in this cell (Ytop, r27, at or above it): a sample there stands for the rows above it, which
// hold the body, so the walk still stops at the quarter's side; a body whose top is under the quarter (walking in
// the space beneath) reads air and walks on.
// One-way stairs (ONE_WAY_COLLISION.md §6-§7, the 2026-12-03 game checks): the game keeps a body on a floor slope only
// while its feet are in the slope's own cell; between two pieces, and in the player's 16-px look-down (824579B4), the
// points fall in the cell under the next piece, and the stock stages always fill that cell with 0x03 (all 2,077
// one-way floor slopes of the ten base stages), whose probe step carries the climb on into the slope. A stair drawn
// with nothing under it (Slope line "Stairs (one-way)", the player-only kind) loses the body there. So, with Extended
// collision on, a support point (stair_support) answers as that fill does:
//   - a point of a cell with neither 0x01 nor 0x02, under a one-way floor slope as the caller reads it (an enemy reads
//     a player-only piece as air, so enemies still fall through those);
//   - anywhere in the cell except its last row when the cell under it is a floor: a body standing on that floor has
//     its feet there (the walk check's Ybot), and must walk on under the stair.
// The floor probe steps there as on 0x03 (first cell of its walk, not dropping: Down + jump still drops through); the
// ground-class read (82454AA8: what the player stands on) reads 0x01 there, one-way ground, where it read air (class 0:
// the player fell or jittered between pieces). Every other cell reader (the walk check's column, the head checks) keeps
// air, so bodies walk and jump under and through the stair. Stock stages (never such a cell) are unchanged.
// Only in a stage with a code table (t: Extended collision on and the stage published one): a level drawn with the
// Stairs option needs Enhanced Level Editor Features, whose default codes give its stages a table. A stage without one
// (a stock stage, or a 0.7.0 level that needs no collision mod) keeps the stock answer even when another chapter of
// the start turned the ports on, so its slopes never depend on which chapters are installed (release review
// 2026-12-04, MAJOR 3). Any stage with a table gets it, also a level that needs the mod only for its other options
// (hidden warps, boss rules, gates, paths): fixed per level, the same on every machine.
inline bool stair_above(const Table* t, uint8_t* b, uint32_t stage, uint64_t x, uint64_t y, uint32_t lr) {
  uint64_t y2 = y - 1 - ((uint32_t)y & 15);   // (the last row of the cell above)
  uint32_t ca;
  if (resolve(shape_cell(t, b, stage, x, y2, &ca), &ca, lr)) return false;   // (a shape with a body: not a stair)
  return (ca & 0xC0) && (ca & 1) && !(ca & 2);
}
// a floor at (x, y) as the caller reads it: a stock code with 0x01, or a body pixel of a shape with a floor
inline bool floor_at(const Table* t, uint8_t* b, uint32_t stage, uint64_t x, uint64_t y, uint32_t lr) {
  uint32_t c;
  if (const Shape* s = resolve(shape_cell(t, b, stage, x, y, &c), &c, lr)) return s->floor && s->mode[at(x, y)];
  return (c & 1) != 0;
}
// cc: the code the caller reads at (x, y) (a stock code: no shape there)
inline bool stair_support(const Table* t, uint8_t* b, uint32_t stage, uint64_t x, uint64_t y, uint32_t cc, uint32_t lr) {
  if (cc & 3) return false;
  if (((uint32_t)y & 15) == 15 && floor_at(t, b, stage, x, y + 1, lr)) return false;   // (feet on the floor below)
  return stair_above(t, b, stage, x, y, lr);
}

// One-way walls on the player's walk check (features.h oneway_walk_check, ONE_WAY_COLLISION.md §7): the edge columns
// X0 = floor(x + edge) .. X = the column the game samples (one column when its lookahead f3 is 0, as in the player's
// 1-px walk), rows y0 by 16 to y1 (the game's own rows). Blocked when one of those columns, on one of those rows, is an
// entry column: a body pixel of a wall that stops this direction (kWallRight going right) whose neighbour behind it
// (px - 1 going right, px + 1 going left) is not one. An edge already past the entry column (a body that came in from
// the open side) is not stopped. *bx, *by: the pixel found.
inline bool walk_wall_blocks(const Table* t, uint8_t* b, uint32_t stage, int64_t X0, int64_t X, int64_t y0, int64_t y1,
                             bool right, int64_t* bx, int64_t* by) {
  const int64_t lo = X < X0 ? X : X0, hi = X < X0 ? X0 : X;
  if (!t || !stage || y1 < y0 || y1 - y0 > 512 || hi - lo > 64) return false;   // (a sane box and lookahead)
  const uint8_t want = right ? kWallRight : kWallLeft;
  auto wall_px = [&](int64_t px, int64_t py) {
    uint32_t cc;
    const Shape* sh = shape_cell(t, b, stage, (uint64_t)px, (uint64_t)py, &cc);
    return sh && sh->kind == want && sh->mode[at((uint64_t)px, (uint64_t)py)];
  };
  for (int64_t y = y0;; y = y + 16 < y1 ? y + 16 : y1) {
    for (int64_t px = lo; px <= hi; px++)
      if (wall_px(px, y) && !wall_px(right ? px - 1 : px + 1, y)) {
        *bx = px, *by = y;
        return true;
      }
    if (y >= y1) break;
  }
  return false;
}

inline void cell(void* c, uint8_t* b, bool ext) {
  const Table* t = ext ? g_table : nullptr;
  uint32_t room = 0;
  const uint32_t stage = (uint32_t)R(c, 3), lr = (uint32_t)LR(c);
  uint32_t v = cell_raw(b, stage, R(c, 4), R(c, 5), &room);
  if (t)
    if (const Shape* sh = shape_at(t, v, room)) {   // (everyone but the probes: a stock stand-in for the point asked)
      const int i = at(R(c, 4), R(c, 5));
      uint32_t s = sh->alias ? (enemy_caller(lr) ? 0x00 : sh->alias) : sh->standin[i];
      const uint32_t xx = (uint32_t)R(c, 4) & 15, yy = (uint32_t)R(c, 5) & 15;
      if (!sh->alias && yy >= sh->below[xx]) {   // (the open rows under a T column's body: see above)
        const int32_t ytop = (int32_t)(uint32_t)R(c, 27), last = cell_div(R(c, 5)) * 16 + sh->below[xx] - 1;
        if (lr != kWalkCell || ytop > last) s = sh->empty;
      }
      if (sh->kind == kFloorOnly && lr == kGroundClassCell && sh->mode[i] && sh->top[i] == ((uint32_t)R(c, 5) & 15))
        s = 0x03;   // (the one-way floor's top row: solid ground for the ground class, so no drop-through starts)
      if (g_trace) g_trace("cell read", v, R(c, 4), R(c, 5), s, lr);
      R(c, 3) = s;
      return;
    }
  if (t && stage && lr == kGroundClassCell && stair_support(t, b, stage, R(c, 4), R(c, 5), v, lr)) {
    if (g_trace) g_trace("cell read (stair support)", v, R(c, 4), R(c, 5), 0x01, lr);
    v = 0x01;
  }
  R(c, 3) = v;
}

// ---- common parts of the probes
struct Frame {   // the game's stwu r1,-size(r1) around the calls; lr and r1 back at the end
  void* c;
  uint64_t r1, lr;
  uint32_t fr;
  Frame(void* ctx, uint8_t* b, uint32_t size) : c(ctx), r1(R(ctx, 1)), lr(LR(ctx)) {
    fr = (uint32_t)r1 - size;
    S32(b, fr, (uint32_t)r1);
    R(c, 1) = (r1 & ~0xFFFFFFFFull) | fr;   // (stwu writes the low word only)
  }
  void done(uint64_t r3) {
    R(c, 3) = r3;
    R(c, 1) = r1;
    R(c, 12) = (uint32_t)lr;   // (__restgprlr: lwz r12 from the save slot, mtlr r12)
    LR(c) = (uint32_t)lr;
  }
};

inline uint32_t find_obj(void* c, uint8_t* b, uint32_t stage, uint64_t x, uint64_t y, uint32_t mask, uint64_t pass,
                         uint32_t ret) {
  R(c, 3) = stage;
  R(c, 4) = x;
  R(c, 5) = y;
  R(c, 6) = mask;
  R(c, 7) = 0;
  R(c, 8) = pass;
  LR(c) = ret;
  g_call.findobj(c, b);
  return (uint32_t)R(c, 3);   // (mr. tests the low word; the object is used as a u32)
}

inline void call_shape(void* c, uint8_t* b, Fn f, uint32_t dir, uint32_t res, uint32_t pt, uint32_t shape, uint32_t ret) {
  R(c, 3) = dir;
  R(c, 4) = res;
  R(c, 5) = pt;
  R(c, 6) = shape;
  LR(c) = ret;
  f(c, b);
}

// the walls' platform depth (2468: dir 3, max edge - x; 2720: dir 2, x - min edge), as the u32 word fctiwz gives
inline uint32_t wall_obj(void* c, uint8_t* b, uint32_t fr, uint32_t o, uint64_t x, uint64_t y, bool left) {
  uint32_t shape = L32(b, o + 8);
  flush_off(c);
  float fy = to_f(y), fx = to_f(x);
  SF(b, fr + 80, fx);   // pt = {x, y, x, x} at r1+80
  SF(b, fr + 84, fy);
  SF(b, fr + 88, fx);
  SF(b, fr + 92, fx);
  int32_t type = (int32_t)L32(b, shape + 4);
  float res;
  if (type == 1) {
    flush_off(c);
    float s8 = LF(b, shape + 8), s16 = LF(b, shape + 16);
    flush_on_uncond(c);
    __m128 a = V(s8), e = V(s16), px = V(fx);
    pin(a);
    pin(e);
    pin(px);
    __m128 r = left ? _mm_sub_ps(_mm_max_ps(a, e), px) : _mm_sub_ps(px, _mm_min_ps(a, e));
    pin(r);
    res = F(r);
  } else if (type == 2 || type == 3) {
    call_shape(c, b, type == 2 ? g_call.circ : g_call.quad, left ? 3 : 2, fr + 96, fr + 80, shape,
               left ? (type == 2 ? 0x823C257C : 0x823C2568) : (type == 2 ? 0x823C2834 : 0x823C2820));
    res = LF(b, fr + 96);
  } else {
    res = LF(b, kZeroVec);
  }
  flush_off(c);
  pin(res);   // (lfs and fctiwz after the flush mode is off: a denormal result is not read as zero)
  return fctiwz_word(res);
}

// the floor's / ceiling's platform depth d (floor: y - top, ceiling: bottom - y), as the u32 word fctiwz gives
inline uint32_t vert_obj(void* c, uint8_t* b, uint32_t fr, uint32_t o, uint64_t x, uint64_t y, bool floor) {
  uint32_t shape = L32(b, o + 8);
  flush_off(c);
  float fy = to_f(y), fx = to_f(x);
  SF(b, fr + 84, fy);   // pt at r1+80: {x, y} (the rest of it is whatever the frame held, as in the game)
  SF(b, fr + 80, fx);
  int32_t type = (int32_t)L32(b, shape + 4);
  float res;
  if (type == 1) {
    flush_off(c);
    float s20 = LF(b, shape + 20), s12 = LF(b, shape + 12);
    flush_on_uncond(c);
    __m128 a = V(s12), e = V(s20), py = V(fy);
    pin(a);
    pin(e);
    pin(py);
    __m128 r = floor ? _mm_sub_ps(py, _mm_min_ps(a, e)) : _mm_sub_ps(_mm_max_ps(a, e), py);
    pin(r);
    res = F(r);
  } else if (type == 2) {   // circle: r^2 - (cx - x)^2, its square root as the game's vrsqrtefp + one Newton step
    flush_off(c);
    float cxv = LF(b, shape + 8);
    float rr = LF(b, (shape + 16) & ~0xFu);   // (lvx: the aligned vector at shape + 16, its first element)
    flush_on_uncond(c);
    __m128 v61 = V(rr);
    pin(v61);
    v61 = _mm_mul_ps(v61, v61);
    pin(v61);
    float half = LF(b, kHalfVec);
    flush_off_uncond(c);
    float cyv = LF(b, shape + 12);
    flush_on_uncond(c);
    __m128 v62 = V(fx), v59 = V(fy), v58 = V(cyv), v60 = V(cxv), v8 = V(half), zero = _mm_setzero_ps();
    pin(v62);
    pin(v59);
    pin(v58);
    pin(v60);
    pin(v8);
    pin(v61);
    v62 = _mm_sub_ps(v60, v62);
    v62 = _mm_mul_ps(v62, v62);
    v59 = _mm_sub_ps(v58, v59);
    v62 = _mm_sub_ps(v61, v62);
    __m128 v0 = _mm_div_ps(_mm_set1_ps(1), _mm_sqrt_ps(v62));
    __m128 v13 = v62;
    __m128 v12 = _mm_mul_ps(v62, v8);
    __m128 v9 = _mm_cmpeq_ps(v62, zero);
    __m128 v11 = _mm_cmpeq_ps(v62, zero);
    __m128 v10 = _mm_mul_ps(v0, v0);
    __m128 v7 = _mm_cmpeq_ps(v0, zero);
    v8 = _mm_xor_ps(_mm_sub_ps(_mm_mul_ps(v12, v10), v8), _mm_castsi128_ps(_mm_set1_epi32(int(0x80000000))));
    v10 = _mm_or_ps(_mm_andnot_ps(v7, v9), _mm_and_ps(v7, v7));
    v12 = _mm_add_ps(_mm_mul_ps(v0, v8), v0);
    v10 = _mm_or_ps(_mm_andnot_ps(v10, v12), _mm_and_ps(v10, v0));
    v12 = _mm_cmpeq_ps(v10, zero);
    v0 = _mm_mul_ps(v62, v10);
    v10 = _mm_or_ps(_mm_andnot_ps(v12, v11), _mm_and_ps(v12, v12));
    v12 = _mm_or_ps(_mm_andnot_ps(v10, v0), _mm_and_ps(v10, v13));
    __m128 r = floor ? _mm_sub_ps(v12, v59) : _mm_add_ps(v12, v59);
    pin(r);
    res = F(r);
  } else if (type == 3) {
    call_shape(c, b, g_call.quad, floor ? 0 : 1, fr + 192, fr + 80, shape, floor ? 0x823C2EA4 : 0x823C2AE8);
    res = LF(b, fr + 192);
  } else {
    res = LF(b, kZeroVec);
  }
  flush_off(c);
  pin(res);   // (lfs and fctiwz after the flush mode is off: a denormal result is not read as zero)
  return fctiwz_word(res);
}

// a plain cell's kind: 0 full, 1 top half (0x20), 2 bottom half (0x30); bit 0x04 (or slope bits) makes it full
inline int kind_of(uint32_t c) { return (c & 0xC4) ? 0 : !(c & 0x20) ? 0 : (c & 0x10) ? 2 : 1; }

// ---- sub_823C2D80, the floor probe
inline void floor_probe(void* c, uint8_t* b, bool ext) {
  uint64_t x = R(c, 3), y = R(c, 4), out = R(c, 5), pass = R(c, 6);
  uint32_t stage = L32(b, kStageVar);
  const Table* t = ext ? g_table : nullptr;
  Frame f(c, b, 416);
  uint64_t acc = 0, step = 0;
  if ((uint32_t)out) S32(b, (uint32_t)out, 0);
  for (;;) {
    uint32_t o = find_obj(c, b, stage, x, y, 1, pass, 0x823C2DE4);
    if (o) {
      step = ~0ull - (uint64_t)vert_obj(c, b, f.fr, o, x, y, true);   // (subfic r11,r11,-1)
    } else {
      uint32_t cc;
      if (const Shape* sh = resolve(shape_cell(t, b, stage, x, y, &cc), &cc, f.lr)) {   // a shape: a floor on its body only
        int i = at(x, y), yy = (int)((uint32_t)y & 15);
        bool out_ = !sh->floor || !sh->mode[i] || (sh->drop && (pass & 0xFF));   // (platforms: dropping down passes)
        if (g_trace) g_trace("floor", cc, x, y, out_ ? (int64_t)acc : (int64_t)(acc + (sh->top[i] - 1 - yy)), f.lr);
        if (out_) return f.done(acc);
        step = (uint64_t)(int64_t)(sh->top[i] - 1 - yy);   // (to the row above the run's top; the climb goes on)
      } else if (t && acc == 0 && !(pass & 0xFF) && stage && stair_support(t, b, stage, x, y, cc, (uint32_t)f.lr)) {
        step = ~0ull - ((uint32_t)y & 15);   // (one-way stairs: as the solid every stock stage puts under them; the climb
                                             //  goes on into the slope above)
        if (g_trace) g_trace("floor (stair support)", cc, x, y, (int64_t)step, f.lr);
      } else {
        if (!(cc & 1)) return f.done(acc);
        if ((pass & 0xFF) && !(cc & 2)) return f.done(acc);
        if (cc == 0xFF) {
          step = ~0ull - ((uint32_t)y & 15);
        } else {
          uint32_t slope = cc & 0xC0;
          if (slope && !(cc & 2)) {   // floor slope: rows >= h solid, lands on h - 1; returns
            uint64_t r9 = (cc >> 2) & 0xC;
            uint64_t r10 = (cc & 4) ? 15 - x : x;
            uint32_t sh = (cc >> 6) - 1;
            r10 &= 0xF;
            uint64_t r8 = (uint32_t)y & 0xF;
            uint64_t r11 = (uint64_t)(int64_t)((int32_t)(uint32_t)r10 >> sh);
            r11 = r11 + r9 - r8 + acc - 1;
            uint64_t ca = (uint32_t)r11 != 0;               // addic r10,r11,-1
            uint64_t r9b = ((uint32_t)r11 >> 31) & 1;
            uint64_t r10b = ~r9b + ca;                      // subfze
            return f.done(r10b & r11);
          }
          int kind = kind_of(cc);
          if (slope) return f.done(acc);   // (a ceiling slope: not a floor)
          uint64_t st = ~0ull - ((uint32_t)y & 15);
          if (kind == 2) {
            if ((int32_t)(uint32_t)st > -8) return f.done(acc);
            return f.done(st + acc + 8);
          }
          if (kind == 1 && (int32_t)(uint32_t)st < -8) return f.done(acc);
          step = st;
        }
      }
    }
    acc += step;
    y += step;
    if ((uint32_t)out && o) S32(b, (uint32_t)out, o);
    if ((int32_t)(uint32_t)acc < -16) return f.done(acc);
  }
}

// ---- sub_823C29C8, the ceiling probe
inline void ceil_probe(void* c, uint8_t* b, bool ext) {
  uint64_t x = R(c, 3), y = R(c, 4), out = R(c, 5);
  uint32_t stage = L32(b, kStageVar);
  const Table* t = ext ? g_table : nullptr;
  Frame f(c, b, 416);
  uint64_t acc = 0, step = 0;
  if ((uint32_t)out) S32(b, (uint32_t)out, 0);
  for (;;) {
    uint32_t o = find_obj(c, b, stage, x, y, 2, 0, 0x823C2A28);
    if (o) {
      step = (uint64_t)vert_obj(c, b, f.fr, o, x, y, false) + 1;
    } else {
      uint32_t cc;
      if (const Shape* sh = resolve(shape_cell(t, b, stage, x, y, &cc), &cc, f.lr)) {   // a shape: a ceiling on a solid body only
        int i = at(x, y), yy = (int)((uint32_t)y & 15);
        bool out_ = !sh->ceil || !sh->mode[i];
        if (g_trace) g_trace("ceiling", cc, x, y, out_ ? (int64_t)acc : (int64_t)(acc + (sh->bottom[i] - yy)), f.lr);
        if (out_) return f.done(acc);
        step = (uint64_t)(int64_t)(sh->bottom[i] - yy);   // (to the row below the run's bottom; the walk goes on)
      } else {
        if (!(cc & 2)) return f.done(acc);
        if (cc == 0xFF) {
          step = 16 - (uint64_t)((uint32_t)y & 15);
        } else if (cc & 0xC0) {   // ceiling slope: rows <= h solid, lands on h + 1; returns
          uint64_t r9 = (cc >> 2) & 0xC;
          uint64_t r10 = (cc & 4) ? 15 - x : x;
          uint32_t sh = (cc >> 6) - 1;
          r10 &= 0xF;
          uint64_t r8 = (uint32_t)y & 0xF;
          uint64_t r11 = (uint64_t)(int64_t)((int32_t)(uint32_t)r10 >> sh);
          r11 = r11 + r9 - r8 + acc + 1;
          uint64_t r10b = (((uint32_t)r11 >> 31) & 1) - 1ull;
          return f.done(r10b & r11);
        } else {
          int kind = kind_of(cc);
          uint64_t st = 16 - (uint64_t)((uint32_t)y & 15);
          if (kind == 1) {
            if ((int32_t)(uint32_t)st < 8) return f.done(0);
            return f.done(st + acc - 8);
          }
          if (kind == 2) {
            if ((int32_t)(uint32_t)st > 8) return f.done(0);
            return f.done(st + acc);
          }
          step = st;
        }
      }
    }
    acc += step;
    y += step;
    if ((uint32_t)out && o) S32(b, (uint32_t)out, o);
    if ((int32_t)(uint32_t)acc > 16) return f.done(acc);
  }
}

// The player's push-out scans (COLLISION_PROBES_WALLS.md 6.2: sub_82456280 right, sub_82456668 left) probe rows from
// the body's top row Ytop = floor(y + this[0x984] + 1.0) (82456280 0x824562F4-0x824563A4, 82456668 0x824566DC-
// 0x8245678C: vaddfp with the 1.0 vector at 0x821F8AB0, floor, fctiwz) down to its feet, 16 px apart. `this` stays in
// r26 (right) / r27 (left) and y in f31, non-volatile and unchanged by the loop (the row itself is r30 / r29), so a
// probe called from the scans' four sites reads them, as cell() reads the walk check's r27. The body's top edge row is
// Ytop - 1; INT32_MIN for any other caller (every row counts).
constexpr uint32_t kPushRightAt0 = 0x8245640C, kPushRightAt1 = 0x82456468;   // (82456280: bl 823C2720, first and re-probe)
constexpr uint32_t kPushLeftAt0 = 0x824567F4, kPushLeftAt1 = 0x82456850;     // (82456668: bl 823C2468, the same)
inline int32_t scan_body_top(void* c, uint8_t* b, uint32_t lr) {
  int reg = lr == kPushRightAt0 || lr == kPushRightAt1 ? 26 : lr == kPushLeftAt0 || lr == kPushLeftAt1 ? 27 : 0;
  uint32_t self = reg ? (uint32_t)R(c, reg) : 0;
  if (self < 0x10000) return INT32_MIN;
  double y;
  memcpy(&y, (uint8_t*)c + HOD_CTX_F0 + 8 * 31, 8);   // (f31: f0-f31 from HOD_CTX_F0, ctxlayout.h)
  float s = ((float)y + LF(b, self + 0x984)) + 1.0f;
  if (!(s > -1e6f && s < 1e6f)) return INT32_MIN;   // (not a position: every row counts, as before)
  return (int32_t)floorf(s) - 1;
}

// ---- sub_823C2468 (left: push right) and sub_823C2720 (right: push left), the wall probes
inline void wall_probe(void* c, uint8_t* b, bool ext, bool left) {
  uint64_t x = R(c, 3), y = R(c, 4), out = R(c, 5), slopes = R(c, 6);
  uint32_t stage = L32(b, kStageVar);
  const Table* t = ext ? g_table : nullptr;
  const int32_t body_top = t ? scan_body_top(c, b, (uint32_t)LR(c)) : INT32_MIN;   // (read before any game call)
  Frame f(c, b, 176);
  uint64_t r27 = 0;
  uint32_t o = find_obj(c, b, stage, x, y, 2, 0, left ? 0x823C24AC : 0x823C2764);
  uint64_t xx = (uint32_t)x & 15, yy = (uint32_t)y & 15;
  if (o) {
    uint32_t w = wall_obj(c, b, f.fr, o, x, y, left);
    r27 = left ? (uint64_t)w : ~0ull - (uint64_t)w;
  } else {
    uint32_t cc;
    if (const Shape* sh = resolve(shape_cell(t, b, stage, x, y, &cc), &cc, f.lr)) {   // the point's own row on a body with walls (the rows 4
                                                                  // and 8 px above: the check below)
      int i = at(x, y), ix = (int)xx;
      bool in = (left ? sh->wall_l : sh->wall_r) && sh->mode[i];   // (one-way walls: one side's probe only)
      r27 = !in ? 0 : left ? (uint64_t)(int64_t)(sh->right[i] - ix) : (uint64_t)(int64_t)(sh->left[i] - 1 - ix);
      if (g_trace) g_trace(left ? "left wall" : "right wall", cc, x, y, (int64_t)r27, f.lr);
    } else if (cc & 2) {
      uint64_t edge = left ? 16 - xx : ~0ull - xx;
      if (cc == 0xFF) {
        r27 = edge;
      } else if (!(cc & 0xC0)) {
        int kind = kind_of(cc);
        r27 = edge;
        if (yy <= 8 ? kind == 2 : kind == 1) r27 = 0;
      } else if ((slopes & 0xFF) && (left ? (cc & 4) != 0 : (cc & 4) == 0)) {
        uint32_t off = (cc >> 2) & 0xC, sh = (cc >> 6) - 1;
        if ((int32_t)off > (int32_t)yy) {
          r27 = edge;
        } else if (left) {
          uint64_t r7 = (uint64_t)(16u << sh);
          uint64_t r10 = r7 - (uint64_t)(off << sh);
          uint64_t r9 = (uint64_t)((uint32_t)yy << sh);
          uint64_t r11 = r10 + xx - 16;
          uint64_t r10b = r7 - r9 - 1;
          if (!((int32_t)(uint32_t)r11 > (int32_t)(uint32_t)r10b)) r27 = (uint32_t)(r10b - r11 + 1) & 0xF;
        } else {
          uint64_t r10 = (uint64_t)(off << sh) + xx;
          uint64_t r11 = (uint64_t)((uint32_t)yy << sh);
          if (!((int32_t)(uint32_t)r10 < (int32_t)(uint32_t)r11)) r27 = (uint64_t)(-(int64_t)((uint32_t)(r10 - r11 + 1) & 0xF));
        }
      }
    }
    // The rows 4 and 8 px above the point, read from whichever cell they fall in (callers sample body points 16 px
    // apart: tested rows s-8, s-4, s, s+8, ... leave at most 7 rows untested, so no 8-row quarter is missed, but a v2
    // run under 8 rows can be: K10-G4; never
    // below the point, so a body's lowest point does not reach into the block it stands on): they count only where
    // they land on the body of a shape with walls (each row's cell by its own room), so stock codes are unchanged.
    // For the player's push-out scans, rows above the body's top don't count (scan_body_top,
    // B-editor-quarter-head-clearance): a top quarter 1-7 px over the head leaves the walk under it free.
    if (t && stage && r27 == 0) {
      for (int64_t dy : {-4, -8}) {
        uint64_t y2 = y + (uint64_t)dy;
        if ((int32_t)(uint32_t)y2 < body_top) {
          if (g_trace) g_trace(left ? "left wall (row above the body's top: not counted)" : "right wall (row above the body's top: not counted)", 0, x, y2, 0, f.lr);
          continue;
        }
        uint32_t c2;
        const Shape* s2 = shape_cell(t, b, stage, x, y2, &c2);
        if (!s2 || !(left ? s2->wall_l : s2->wall_r)) continue;
        int i2 = at(x, y2), ix = (int)xx;
        if (!s2->mode[i2]) {   // (traced too: a call next to a block)
          if (g_trace)
            g_trace(dy == -4 ? (left ? "left wall (row 4 px away, outside its part)" : "right wall (row 4 px away, outside its part)")
                             : (left ? "left wall (row 8 px away, outside its part)" : "right wall (row 8 px away, outside its part)"),
                    c2, x, y2, 0, f.lr);
          continue;
        }
        r27 = left ? (uint64_t)(int64_t)(s2->right[i2] - ix) : (uint64_t)(int64_t)(s2->left[i2] - 1 - ix);
        if (g_trace)
          g_trace(dy == -4 ? (left ? "left wall (row 4 px away)" : "right wall (row 4 px away)")
                           : (left ? "left wall (row 8 px away)" : "right wall (row 8 px away)"),
                  c2, x, y2, (int64_t)r27, f.lr);
        break;
      }
    }
  }
  if ((uint32_t)out) S32(b, (uint32_t)out, o);
  f.done(r27);
}

}  // namespace collshapes

// ================================================================================================ boot self-check
// Before any detour: the game's five functions and the ports (ext == false) run side by side on a scratch guest
// memory of our own (a 4 GB reservation with only the pages below committed: nothing of the game's memory is read or
// written, and the game's image need not be loaded yet). Every result must be equal: r3 (all 64 bits), the out
// pointer's word, r1, lr, r12, r13-r31, fpscr's flush bits and MXCSR's control bits. Cases:
//   cell read: every code with room bytes, override layer off / zero / a pattern, the main array missing, points in
//     every cell, off-map and at the int32 limits, upper register halves set;
//   floor / ceiling: every code x every in-cell position x passthrough 0/1 (floor), with an empty or a solid cell
//     next in the walk; every code as the next cell after the cells the walk goes on from (full, hazard, 0xFF, top
//     half, one-way) x every position; the map's edges; no stage;
//   walls (both): every code x every in-cell position x slopes 0/1; the map's edges; no stage.
// The collision objects are off (an empty object list) in those maps; then an object pass (T-proxy-moving-platform-
// selfcheck): two rooms of collision objects (boxes, circles, a quad, a one-way box, a disabled box, an unknown shape
// type) swept by all four probes. The game's image is not loaded at boot, so the few image constants the probes and
// the object functions read (kImageWords, copied from Wrexxial v0.6.0 TU2's image; test_collshapes.py checks them
// against work/re/default_image.bin) go into the scratch memory; the rest of those pages stays zero. The pass must find
// each kind of object, or the check fails. test_collshapes.py also runs it with the whole image (objects()).
// Hardware faults inside are caught (selfcheck() returns false with the reason).
namespace collshapes {

struct Originals { Fn cell, floor, ceil, wall_l, wall_r; };

namespace sc {
constexpr uint32_t kStage = 0x10000000, kLists = 0x10000100, kHdr = 0x10000200, kOut = 0x10000400;
constexpr uint32_t kCells = 0x10100000, kLayer = 0x10200000, kStackTop = 0x20000000;
constexpr uint32_t kCtxSize = 0x10000;

struct Run {
  uint8_t* b = nullptr;
  uint8_t* ca = nullptr;   // the game's function runs here
  uint8_t* cb = nullptr;   // the port runs here
  uint32_t csr0 = 0;
  uint64_t n = 0;
  char* why = nullptr;
  size_t whyn = 0;
  bool ext = false;   // (the harness also runs the ports with ext on, on maps without the six codes)
  bool keep = false;  // (the golden test: the maps keep the six codes even with ext on)
  bool cell_regs = false;   // (the cell read: r4 / r5 must come back as they were, as callers rely on it)
  uint32_t W = 0, H = 0;
};

inline void map(Run& k, uint32_t w, uint32_t h, bool layer) {
  k.W = w;
  k.H = h;
  S32(k.b, kStage + 4, kLists);
  S32(k.b, kStage + 8, kLists);   // (no object lists: no room has objects)
  S32(k.b, kStage + 16, kHdr);
  S32(k.b, kStage + 20, kCells);
  S32(k.b, kStage + 24, layer ? kLayer : 0);
  *(volatile uint16_t*)GA(k.b, kHdr + 4) = _byteswap_ushort((uint16_t)w);
  *(volatile uint16_t*)GA(k.b, kHdr + 6) = _byteswap_ushort((uint16_t)h);
  S32(k.b, kStageVar, kStage);
}
inline uint32_t fix(const Run& k, uint32_t code) { return k.ext && !k.keep && ext_code(code & 0xFF) ? (code & ~0xFFu) : code; }
inline void set_cell(Run& k, uint32_t cx, uint32_t cy, uint32_t v) {
  *(volatile uint16_t*)GA(k.b, kCells + 2 * (cy * k.W + cx)) = _byteswap_ushort((uint16_t)fix(k, v));
}
inline void set_layer(Run& k, uint32_t cx, uint32_t cy, uint32_t v) { *GA(k.b, kLayer + cy * k.W + cx) = (uint8_t)fix(k, v); }

inline void prime(Run& k, uint8_t* c, uint64_t r3, uint64_t r4, uint64_t r5, uint64_t r6) {
  for (int i = 0; i < 32; i++) R(c, i) = 0x0101010101010101ull * (uint64_t)(i + 0x20);
  for (int i = 0; i < 32; i++) ((uint64_t*)(c + HOD_CTX_F0))[i] = 0x4040000000000000ull + (uint64_t)i;   // (f0-f31)
  R(c, 1) = kStackTop - 0x400;
  R(c, 3) = r3;
  R(c, 4) = r4;
  R(c, 5) = r5;
  R(c, 6) = r6;
  LR(c) = 0x82345678;
  CSR(c) = k.csr0;
  S32(k.b, kOut, 0xDEADBEEF);
}

using PortFn = void (*)(void* c, uint8_t* b, bool ext);
// one comparison; false (with the reason) on any difference
inline bool cmp(Run& k, Fn orig, PortFn port, uint64_t r3, uint64_t r4, uint64_t r5, uint64_t r6, const char* what) {
  k.n++;
  prime(k, k.ca, r3, r4, r5, r6);
  orig(k.ca, k.b);
  uint32_t outa = L32(k.b, kOut), mxa = _mm_getcsr() & ~0x3Fu;
  _mm_setcsr(k.csr0);
  prime(k, k.cb, r3, r4, r5, r6);
  port(k.cb, k.b, k.ext);
  uint32_t outb = L32(k.b, kOut), mxb = _mm_getcsr() & ~0x3Fu;
  _mm_setcsr(k.csr0);
  int bad = -1;
  const char* kind = "a register";
  if (R(k.ca, 3) != R(k.cb, 3)) bad = 3, kind = "result";
  else if (outa != outb) bad = 100, kind = "out word";
  else if (LR(k.ca) != LR(k.cb)) bad = 101, kind = "lr";
  else if ((CSR(k.ca) & kFlush) != (CSR(k.cb) & kFlush) || mxa != mxb) bad = 102, kind = "flush mode";
  else if (R(k.ca, 1) != R(k.cb, 1)) bad = 1;
  else if (R(k.ca, 12) != R(k.cb, 12)) bad = 12;
  else if (R(k.ca, 0) != R(k.cb, 0)) bad = 0;
  else if (R(k.ca, 2) != R(k.cb, 2)) bad = 2;
  else if (k.cell_regs && (R(k.ca, 4) != R(k.cb, 4) || R(k.ca, 5) != R(k.cb, 5))) bad = R(k.ca, 4) != R(k.cb, 4) ? 4 : 5;
  for (int i = 13; bad < 0 && i < 32; i++)
    if (R(k.ca, i) != R(k.cb, i)) bad = i;
  for (int i = 0; bad < 0 && i < 32; i++)   // f0-f31 (from HOD_CTX_F0); the probes' object paths use f0, f12, f13 as scratch
    if ((k.cell_regs || (i != 0 && i != 12 && i != 13)) && ((uint64_t*)(k.ca + HOD_CTX_F0))[i] != ((uint64_t*)(k.cb + HOD_CTX_F0))[i])
      bad = 200 + i, kind = "an FPR";
  if (bad < 0) return true;
  if (k.why) {
    unsigned long long ga = bad >= 200 ? ((uint64_t*)(k.ca + HOD_CTX_F0))[bad - 200] : bad == 100 ? outa : bad == 101 ? LR(k.ca) : bad == 102 ? CSR(k.ca) : R(k.ca, bad);
    unsigned long long pb = bad >= 200 ? ((uint64_t*)(k.cb + HOD_CTX_F0))[bad - 200] : bad == 100 ? outb : bad == 101 ? LR(k.cb) : bad == 102 ? CSR(k.cb) : R(k.cb, bad);
    snprintf(k.why, k.whyn, "%s differs (%s r%d) at r3=%llX r4=%llX r5=%llX r6=%llX: game %llX, port %llX", what, kind,
             bad < 32 ? bad : bad >= 200 ? bad - 200 : 0, (unsigned long long)r3, (unsigned long long)r4, (unsigned long long)r5,
             (unsigned long long)r6, ga, pb);
  }
  return false;
}

inline void p_cell(void* c, uint8_t* b, bool e) { cell(c, b, e); }
inline void p_floor(void* c, uint8_t* b, bool e) { floor_probe(c, b, e); }
inline void p_ceil(void* c, uint8_t* b, bool e) { ceil_probe(c, b, e); }
inline void p_wall_l(void* c, uint8_t* b, bool e) { wall_probe(c, b, e, true); }
inline void p_wall_r(void* c, uint8_t* b, bool e) { wall_probe(c, b, e, false); }

inline uint64_t hi(uint32_t i) { return (i & 1) ? 0x5A5A5A5A00000000ull : 0; }   // (some calls with an upper half set)
inline uint64_t sx(int32_t v) { return (uint64_t)(int64_t)v; }

inline bool cells(Run& k, const Originals& o) {
  const uint32_t W = 32, H = 32;
  struct On { Run& k; On(Run& r) : k(r) { k.cell_regs = true; } ~On() { k.cell_regs = false; } } on(k);
  static const int32_t edges[] = {INT_MIN, INT_MIN + 15, -17, -16, -15, -1, 0, 1, 15, 16, 511, 512, 513, INT_MAX - 15, INT_MAX};
  for (int variant = 0; variant < 4; variant++) {   // layer: none, all zero, a pattern; then the main array missing
    map(k, W, H, variant >= 1);
    for (uint32_t i = 0; i < W * H; i++) {
      set_cell(k, i % W, i / W, (i & 0xFF) | (((i * 7) & 0xFF) << 8));
      set_layer(k, i % W, i / W, variant == 1 ? 0 : ((i * 37 + 11) % 5 == 0 ? 0 : (i * 37 + 11) & 0xFF));
    }
    if (variant == 3) S32(k.b, kStage + 20, 0);
    for (uint32_t cy = 0; cy < H; cy++)
      for (uint32_t cx = 0; cx < W; cx++)
        for (uint32_t p = 0; p < 3; p++) {
          int32_t x = (int32_t)(cx * 16 + (p == 0 ? 0 : p == 1 ? 15 : 5)), y = (int32_t)(cy * 16 + (p == 0 ? 0 : p == 1 ? 15 : 9));
          if (!cmp(k, o.cell, p_cell, kStage | hi(cx), sx(x) ^ hi(cy), sx(y) ^ hi(p), 0, "the cell read")) return false;
        }
    for (int32_t ex : edges)
      for (int32_t ey : edges)
        if (!cmp(k, o.cell, p_cell, kStage, sx(ex), sx(ey), 0, "the cell read (edges)")) return false;
  }
  return true;
}

// floor / ceiling: a 256-wide map of rows 0..3 (rows 0 and 3 solid); `first` and `next` are the walk's rows
inline bool vert(Run& k, Fn orig, PortFn port, bool floor) {
  const uint32_t W = 256, first = floor ? 2 : 1, next = floor ? 1 : 2;
  const char* what = floor ? "the floor probe" : "the ceiling probe";
  map(k, W, 4, false);
  auto row = [&](uint32_t r, int v) {   // v < 0: the column's index (every code)
    for (uint32_t cx = 0; cx < W; cx++) set_cell(k, cx, r, v < 0 ? cx : (uint32_t)v);
  };
  row(0, 3);
  row(3, 3);
  auto sweep = [&]() {
    for (uint32_t cx = 0; cx < W; cx++)
      for (uint32_t yl = 0; yl < 16; yl++)
        for (uint32_t xl = 0; xl < 16; xl++)
          for (uint32_t pass = 0; pass < (floor ? 2u : 1u); pass++) {
            uint32_t i = cx ^ yl ^ xl ^ pass;
            uint64_t x = sx((int32_t)(cx * 16 + xl)) ^ hi(i), y = sx((int32_t)(first * 16 + yl)) ^ hi(i >> 1);
            uint64_t out = (i & 2) ? kOut : 0, r6 = floor ? (pass ? (i & 4 ? 0x101 : 1) : (i & 4 ? 0x100 : 0)) : 0x77;
            if (!cmp(k, orig, port, x, y, out, r6, what)) return false;
          }
    return true;
  };
  for (int nx : {0, 3}) {   // every code, the next cell empty / solid
    row(first, -1);
    row(next, nx);
    if (!sweep()) return false;
  }
  static const int walkers_f[] = {0x01, 0x03, 0x07, 0x23, 0xFF, -1}, walkers_c[] = {0x02, 0x03, 0x06, 0xFF, -1};
  for (const int* wv = floor ? walkers_f : walkers_c; *wv >= 0; wv++) {
    row(first, *wv);   // every code as the next cell, after a cell the walk goes on from
    row(next, -1);
    if (!sweep()) return false;
  }
  row(first, -1);   // the map's edges (off-map reads 3)
  row(next, 0x23);
  static const int32_t xs[] = {-40, -17, -16, -1, 0, 1, 15, 16, 4079, 4080, 4095, 4096, 4111, 4120};
  for (int32_t y = -40; y < 90; y++)
    for (int32_t x : xs)
      for (uint32_t pass = 0; pass < 2; pass++)
        if (!cmp(k, orig, port, sx(x), sx(y), (y & 1) ? kOut : 0, pass, what)) return false;
  S32(k.b, kStageVar, 0);   // no stage
  for (int32_t y : {-5, 0, 7, 40})
    if (!cmp(k, orig, port, 20, sx(y), kOut, 0, what)) return false;
  return true;
}

inline bool walls(Run& k, Fn orig, PortFn port, const char* what) {
  const uint32_t W = 256;
  map(k, W, 3, false);
  for (uint32_t cx = 0; cx < W; cx++) {
    set_cell(k, cx, 0, 3);
    set_cell(k, cx, 1, cx);
    set_cell(k, cx, 2, 3);
  }
  for (uint32_t cx = 0; cx < W; cx++)
    for (uint32_t yl = 0; yl < 16; yl++)
      for (uint32_t xl = 0; xl < 16; xl++)
        for (uint32_t sl = 0; sl < 2; sl++) {
          uint32_t i = cx ^ yl ^ xl ^ sl;
          uint64_t x = sx((int32_t)(cx * 16 + xl)) ^ hi(i), y = sx((int32_t)(16 + yl)) ^ hi(i >> 1);
          uint64_t r6 = sl ? (i & 4 ? 0x301 : 1) : (i & 4 ? 0x300 : 0);
          if (!cmp(k, orig, port, x, y, (i & 2) ? kOut : 0, r6, what)) return false;
        }
  static const int32_t xs[] = {-40, -17, -16, -1, 0, 1, 15, 16, 4079, 4080, 4095, 4096, 4111, 4120};
  for (int32_t y = -24; y < 72; y++)
    for (int32_t x : xs)
      if (!cmp(k, orig, port, sx(x), sx(y), (y & 1) ? kOut : 0, (y & 2) ? 1 : 0, what)) return false;
  S32(k.b, kStageVar, 0);
  for (int32_t y : {-5, 0, 7, 40})
    if (!cmp(k, orig, port, 20, sx(y), kOut, 1, what)) return false;
  return true;
}

// The image words the object paths read (big-endian words as in the image; Wrexxial v0.6.0 TU2): the probes' kHalfVec
// (kZeroVec is zero: its page is committed), the lookup's point-in-shape constants and the quad depth's vector tables.
struct ImageWords { uint32_t at, n; const uint32_t* w; };
inline const uint32_t kImg820E7B80[] = {   // (vector masks and permute tables, read at +0..+0x1B0)
    0x00000000, 0x00000000, 0x00000000, 0xFFFFFFFF, 0x00000000, 0x00000000, 0xFFFFFFFF, 0x00000000,
    0x00000000, 0x00000000, 0xFFFFFFFF, 0xFFFFFFFF, 0x00000000, 0xFFFFFFFF, 0x00000000, 0x00000000,
    0xFFFFFFFF, 0x00000000, 0x00000000, 0x00000000, 0x80000000, 0x80000000, 0x80000000, 0x80000000,
    0x7FFFFFFF, 0x7FFFFFFF, 0x7FFFFFFF, 0x7FFFFFFF, 0x7F800000, 0x7F800000, 0x7F800000, 0x7F800000,
    0x007FFFFF, 0x007FFFFF, 0x007FFFFF, 0x007FFFFF, 0x0000001F, 0x0000001F, 0x0000001F, 0x0000001F,
    0x04050607, 0x08090A0B, 0x00010203, 0x0C0D0E0F, 0x08090A0B, 0x00010203, 0x04050607, 0x0C0D0E0F,
    0x10111213, 0x00010203, 0x04050607, 0x08090A0B, 0x08090A0B, 0x10111213, 0x00010203, 0x04050607,
    0x04050607, 0x08090A0B, 0x10111213, 0x00010203, 0x00010203, 0x04050607, 0x08090A0B, 0x10111213,
    0x08090A0B, 0x14151617, 0x0C0D0E0F, 0x00000000, 0x00010203, 0x18191A1B, 0x04050607, 0x00010203,
    0x00010203, 0x08090A0B, 0x14151617, 0x00010203, 0x18191A1B, 0x00010203, 0x00010203, 0x00010203,
    0x04050607, 0x10111213, 0x00010203, 0x00010203, 0x08090A0B, 0x00010203, 0x10111213, 0x00010203,
    0x14151617, 0x00010203, 0x00010203, 0x00010203, 0x00000000, 0x00000000, 0x00000000, 0x3F800000,
    0x00000000, 0x00000000, 0x3F800000, 0x00000000, 0x00000000, 0x3F800000, 0x00000000, 0x00000000,
    0x3F800000, 0x00000000, 0x00000000, 0x00000000, 0x3F800000, 0x3F800000, 0x3F800000, 0x3F800000};
inline const uint32_t kImg821030C0[] = {0x3FC90FDB, 0x00000000, 0xBF800000, 0x40490FD8};
inline const uint32_t kImgHalf[] = {0x3F000000, 0x3F000000, 0x3F000000, 0x3F000000};   // (kHalfVec)
inline const uint32_t kImgOne[] = {0x3F800000, 0x3F800000, 0x3F800000, 0x3F800000};
inline const uint32_t kImg82902FF0[] = {0x3F800000, 0x3F800000, 0x3F800000, 0x3F800000, 0x40C90FDB, 0x3FC90FDB,
                                        0x00000000, 0x00000000, 0x3727C5AC, 0x3727C5AC, 0x3727C5AC, 0x3727C5AC};
inline const ImageWords kImageWords[] = {
    {0x820E7B80, 112, kImg820E7B80}, {0x821030C0, 4, kImg821030C0}, {kHalfVec, 4, kImgHalf},
    {0x821F8AB0, 4, kImgOne},        {0x828F8320, 4, kImgOne},     {0x82902FF0, 12, kImg82902FF0}};

// The object world (the pages 0x10003000-0x10006FFF): list heads, two rooms' arrays, shapes, objects.
constexpr uint32_t kObjLists = 0x10003000, kObjArr0 = 0x10003400, kObjArr1 = 0x10003500, kObjShapes = 0x10004000,
                   kObjs = 0x10006000;

// The object pass: a 20 x 8 map (a 0x23 and a 0x13 cell, rooms 0 / 1), room 0 with a box, two circles (one at 8 mod
// 16: the game's lvx reads its +8 vector), a quad, a one-way box, a disabled box and an unknown shape type; room 1 one
// box with its corners swapped (walls / ceiling only). Every point of (-8..329, -8..135) through the four probes, out
// word and passthrough / slope bits varied; every ystep-th row (the boot check: 2, about 0.3 s; the harness: 1).
// per[i]: comparisons whose out word named object i (0-6 room 0, 7 room 1).
inline bool objects(Run& k, Fn of, Fn oc, Fn ol, Fn orr, int per[8], int ystep = 1) {
  uint8_t* b = k.b;
  const uint32_t W = 20, H = 8, kL0 = kObjLists + 0x100, kL1 = kObjLists + 0x200;
  map(k, W, H, false);
  for (uint32_t cy = 0; cy < H; cy++)
    for (uint32_t cx = 0; cx < W; cx++) {
      uint32_t code = cy == 7 ? 3 : (cx == 5 && cy == 3) ? 0x23 : (cx == 14 && cy == 2) ? 0x13 : 0;
      set_cell(k, cx, cy, code | ((cx >= 10 ? 1u : 0u) << 8));
    }
  S32(b, kStage + 4, kObjLists);
  S32(b, kStage + 8, kObjLists + 8);
  S32(b, kObjLists, kL0);
  S32(b, kObjLists + 4, kL1);
  struct O { uint32_t flags; int type; float a, c, d, e; uint32_t align; };
  static const O objs0[] = {
      {3, 1, 40.5f, 20.25f, 90.75f, 60.0f, 0},           // box
      {3, 2, 150.0f, 40.0f, 22.5f, 22.5f, 0},            // circle (centre at +8, radius vector at +16)
      {3, 2, 60.0f, 100.0f, 18.0f, 7.0f, 8},             // circle at 8 mod 16
      {3, 3, 170.0f, 70.0f, 250.0f, 70.0f, 0},           // quad (its other corners below)
      {1, 1, 100.0f, 80.0f, 140.0f, 95.0f, 0},           // one-way box (floor only, passthrough skips it)
      {0x80000003u, 1, 0.0f, 0.0f, 300.0f, 120.0f, 0},   // disabled
      {3, 9, 0.0f, 0.0f, 300.0f, 120.0f, 0},             // unknown shape type
  };
  static const O objs1[] = {{2, 1, 300.0f, 110.0f, 230.0f, 40.0f, 0}};
  uint32_t shape = kObjShapes, obj = kObjs, id = 1;
  auto add = [&](uint32_t arr, const O* os, int n, uint32_t list) {
    for (int i = 0; i < n; i++, shape += 0x40, obj += 0x20) {
      uint32_t s = shape + os[i].align;
      S32(b, s + 4, (uint32_t)os[i].type);
      SF(b, s + 8, os[i].a);
      SF(b, s + 12, os[i].c);
      SF(b, s + 16, os[i].d);
      SF(b, s + 20, os[i].e);
      if (os[i].type == 3) {   // quad corners: (170,70) (250,70) (250,20) (170,30)
        SF(b, s + 8, 170.0f), SF(b, s + 12, 70.0f), SF(b, s + 16, 250.0f), SF(b, s + 20, 70.0f);
        SF(b, s + 24, 250.0f), SF(b, s + 28, 20.0f), SF(b, s + 32, 170.0f), SF(b, s + 36, 30.0f);
      }
      if (os[i].type == 2) SF(b, s + 24, os[i].d), SF(b, s + 28, os[i].d);
      S32(b, obj, id++);
      S32(b, obj + 4, os[i].flags);
      S32(b, obj + 8, s);
      S32(b, arr + 4 * i, obj);
    }
    S32(b, list + 20, arr);
    S32(b, list + 24, arr + 4 * n);
  };
  add(kObjArr0, objs0, 7, kL0);
  add(kObjArr1, objs1, 1, kL1);
  for (int i = 0; i < 8; i++) per[i] = 0;
  bool ok = true;
  for (int32_t y = -8; ok && y < 136; y += ystep)
    for (int32_t x = -8; ok && x < 330; x++) {
      uint32_t i = (uint32_t)(x * 7 + y * 13);
      uint64_t out = (i & 1) ? kOut : 0;
      auto tally = [&](bool r) {
        uint32_t hit = out && r ? L32(b, kOut) : 0;
        if (hit) per[((hit - kObjs) / 0x20) & 7]++;
        return r;
      };
      ok = tally(cmp(k, of, p_floor, sx(x), sx(y), out, (i >> 1) & 1, "the floor probe (objects)")) &&
           tally(cmp(k, oc, p_ceil, sx(x), sx(y), out, 0, "the ceiling probe (objects)")) &&
           tally(cmp(k, ol, p_wall_l, sx(x), sx(y), out, (i >> 2) & 1, "the left wall probe (objects)")) &&
           tally(cmp(k, orr, p_wall_r, sx(x), sx(y), out, (i >> 3) & 1, "the right wall probe (objects)"));
    }
  S32(b, kStage + 4, kLists);   // (back to no objects)
  S32(b, kStage + 8, kLists);
  return ok;
}
// each kind of object was met (box, circle, quad, one-way, room 1's box) and never the disabled one
inline bool objects_met(const int per[8]) { return per[0] && per[1] && per[3] && per[4] && per[7] && !per[5]; }

// (noinline: clang's SEH without -fasync-exceptions catches a fault only across a call, so nothing of the check
// may be inlined into guarded()'s __try body; a fault anywhere below this call, in a port or the game's code, is caught)
__declspec(noinline) inline bool all(Run& k, const Originals& o, int per[8]) {
  return cells(k, o) && vert(k, o.floor, p_floor, true) && vert(k, o.ceil, p_ceil, false) &&
         walls(k, o.wall_l, p_wall_l, "the left wall probe") && walls(k, o.wall_r, p_wall_r, "the right wall probe") &&
         objects(k, o.floor, o.ceil, o.wall_l, o.wall_r, per, 2);
}

inline bool guarded(Run& k, const Originals& o, int per[8], bool* faulted) {
  __try {
    return all(k, o, per);
  } __except (EXCEPTION_EXECUTE_HANDLER) {
    *faulted = true;
    return false;
  }
}
}  // namespace sc

// The whole check. True: every comparison equal. `comparisons` counts them. Needs g_call set (the ports' callees).
// The harness also runs it with ext on (maps without the six codes: the ports must then equal the game too).
// (keep: the harness's golden run, the maps keep the six codes: o is then the frozen six-block ports, not the game)
// objects_found: comparisons whose probe named a collision object (the object pass; the boot log line).
inline bool selfcheck(const Originals& o, char* why, size_t whyn, uint64_t* comparisons, bool ext = false, bool keep = false,
                      int* objects_found = nullptr) {
  using namespace sc;
  if (why && whyn) why[0] = 0;
  if (!o.cell || !o.floor || !o.ceil || !o.wall_l || !o.wall_r || !g_call.findobj || !g_call.circ || !g_call.quad) {
    if (why) snprintf(why, whyn, "a function is missing");
    return false;
  }
  const SIZE_T kReserve = 0x100000000ull + 0x10000;
  uint8_t* b = (uint8_t*)VirtualAlloc(nullptr, kReserve, MEM_RESERVE, PAGE_NOACCESS);
  uint8_t* ctx = (uint8_t*)VirtualAlloc(nullptr, 2 * kCtxSize, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
  bool ok = b && ctx;
  struct Pages { uint32_t at, size; };
  static const Pages pages[] = {{0, 0x1000}, {kStageVar & ~0xFFFu, 0x1000}, {kStage, 0x1000},
                                {kCells, 0x80000}, {kLayer, 0x40000}, {kStackTop - 0x10000, 0x10000},
                                {kObjLists, 0x4000}};   // (the object world; the image words' pages below)
  for (const Pages& p : pages) ok = ok && VirtualAlloc(b + p.at, p.size, MEM_COMMIT, PAGE_READWRITE) != nullptr;
  for (const ImageWords& iw : kImageWords) {
    uint32_t first = iw.at & ~0xFFFu, end = (iw.at + 4 * iw.n + 0xFFFu) & ~0xFFFu;
    ok = ok && VirtualAlloc(b + first, end - first, MEM_COMMIT, PAGE_READWRITE) != nullptr;
    for (uint32_t i = 0; ok && i < iw.n; i++) S32(b, iw.at + 4 * i, iw.w[i]);
  }
  if (!ok) {
    if (why) snprintf(why, whyn, "no scratch memory for the check");
    if (b) VirtualFree(b, 0, MEM_RELEASE);
    if (ctx) VirtualFree(ctx, 0, MEM_RELEASE);
    return false;
  }
  Run k;
  k.b = b;
  k.ca = ctx;
  k.cb = ctx + kCtxSize;
  k.csr0 = _mm_getcsr();
  k.why = why;
  k.whyn = whyn;
  k.ext = ext;
  k.keep = keep;
  bool faulted = false;
  int per[8] = {};
  ok = guarded(k, o, per, &faulted);
  _mm_setcsr(k.csr0);
  if (faulted && why) snprintf(why, whyn, "a hardware fault during comparison %llu", (unsigned long long)k.n);
  if (ok && !objects_met(per)) {   // (the object pass must have run the object paths, or it proved nothing)
    ok = false;
    if (why)
      snprintf(why, whyn, "the object pass did not meet every kind of object (box %d, circle %d, quad %d, one-way %d, "
               "room 1 box %d, disabled %d)", per[0], per[1], per[3], per[4], per[7], per[5]);
  }
  if (objects_found) {
    *objects_found = 0;
    for (int i = 0; i < 8; i++) *objects_found += per[i];
  }
  if (comparisons) *comparisons = k.n;
  VirtualFree(b, 0, MEM_RELEASE);
  VirtualFree(ctx, 0, MEM_RELEASE);
  return ok;
}

}  // namespace collshapes

// ================================================================================================ the detour
namespace collshapes {

// FNV-1a 64 of a host function's bytes (the build check: test_collshapes.py prints the expected values from the exe)
inline uint64_t fnv64(const void* p, size_t n) {
  uint64_t h = 0xcbf29ce484222325ull;
  for (size_t i = 0; i < n; i++) h = (h ^ ((const uint8_t*)p)[i]) * 0x100000001b3ull;
  return h;
}

// Each entry gets a 14-byte absolute jump (jmp qword [rip+0]; dq target): all of them or none. The bytes it covers
// are never run again (the ports replace the whole functions; nothing jumps into a function's first bytes from
// outside it). Each page the jumps touch is made writable once, with its own old protection kept, and gets that
// protection back afterwards (an entry may span two pages). *spans counts entries that do. Called before any guest
// thread runs. *unrestored counts pages whose old protection could not be put back (they stay writable: the jumps are
// in place all the same; the caller logs it).
inline bool patch_entries(void* const* at, void* const* to, int n, int* spans = nullptr, int* unrestored = nullptr) {
  const uintptr_t kPage = 0x1000;
  uintptr_t pages[16];
  DWORD old[16];
  int np = 0, sp = 0;
  if (n > 8) return false;
  for (int i = 0; i < n; i++) {
    uintptr_t first = (uintptr_t)at[i] & ~(kPage - 1), last = ((uintptr_t)at[i] + 13) & ~(kPage - 1);
    sp += first != last;
    for (uintptr_t pg = first; pg <= last; pg += kPage) {
      bool have = false;
      for (int k = 0; k < np; k++) have = have || pages[k] == pg;
      if (!have) pages[np++] = pg;
    }
  }
  if (spans) *spans = sp;
  int i;
  for (i = 0; i < np; i++)
    if (!VirtualProtect((void*)pages[i], kPage, PAGE_EXECUTE_READWRITE, &old[i])) break;
  if (i < np) {
    while (i-- > 0) {
      DWORD t;
      VirtualProtect((void*)pages[i], kPage, old[i], &t);
    }
    return false;
  }
  for (i = 0; i < n; i++) {
    uint8_t j[14] = {0xFF, 0x25, 0, 0, 0, 0};
    uint64_t a = (uint64_t)to[i];
    memcpy(j + 6, &a, 8);
    memcpy(at[i], j, 14);
  }
  int left_rw = 0;
  for (i = 0; i < np; i++) {
    DWORD t;
    if (!VirtualProtect((void*)pages[i], kPage, old[i], &t)) left_rw++;
  }
  if (unrestored) *unrestored = left_rw;
  for (i = 0; i < n; i++) FlushInstructionCache(GetCurrentProcess(), at[i], 14);
  return true;
}

}  // namespace collshapes

// ================================================================================================ the kind file
// HOD_FEATURE_DATA\kinds\collision_shapes.txt (tools/hodlib/kinds.py files_text; ASCII, LF, positional):
//   kinds 1 (or kinds 2: the same rows, v2 bodies may be used; kinds 3: pure: shapes too; an older proxy refuses them)
//   shape <n> <mod id> <shape id> <kind> <water 0|1> <mask: 16 rows x 4 hex digits, row 0 first, bit 15 = x 0>
//     (kinds 3: the mask may be pure:<pure id>, a body made by that mod's cell_height function: fill_pure, after the
//      mods load; until then such a shape is unbuilt, and a failed one acts like its stock code)
//   stage <name> / row <r> <code>=<n> ... / room <room> <r> / default_row <r> / end
// Read at the collision boot, before the self-check and the patch; immutable afterwards. Anything the engine can't
// answer for (a bad line, a body outside v1/v2, a code outside 0x10-0x1F, a stage over 255 shapes) refuses the whole
// file: the kind is off for the start (one log line, which the Mod Loader shows on the mod).
namespace collshapes {

struct Set {
  struct Stage {
    std::vector<uint16_t> room_row;   // [256]
    std::vector<uint8_t> slots;       // [(rows + 1) * 256]
    Table t{};
  };
  std::vector<Shape> shapes;          // the file's shape n at [n - 1]
  std::vector<std::string> mods;      // (each shape's mod id, for the log)
  std::vector<std::unique_ptr<Stage>> stages;
  struct Pure {                       // (a shape made by a cell_height pure function: built by fill_pure)
    size_t shape;                     // its index in shapes
    std::string id, pure;             // the shape id, the pure function's id (its mod: mods[shape])
    int kind;
    bool water;
  };
  std::vector<Pure> pure;
  const Table* find(const char* name) const {
    for (const auto& st : stages)
      if (!strcmp(st->t.name, name)) return &st->t;
    return nullptr;
  }
};

namespace kf {
constexpr int kMaxShapes = 4096, kMaxRows = 512, kMaxStages = 1024;
inline bool num(std::string_view t, uint32_t lo, uint32_t hi, uint32_t* v) {
  if (t.empty() || t.size() > 9) return false;
  uint32_t r = 0;
  for (char ch : t) {
    if (ch < '0' || ch > '9') return false;
    r = r * 10 + (uint32_t)(ch - '0');
  }
  if (r < lo || r > hi) return false;
  return *v = r, true;
}
inline int hexd(char ch) {
  return ch >= '0' && ch <= '9' ? ch - '0' : ch >= 'a' && ch <= 'f' ? ch - 'a' + 10 : ch >= 'A' && ch <= 'F' ? ch - 'A' + 10 : -1;
}
// a shape id (^[a-z0-9][a-z0-9-]{0,39}$), a mod id (letters, digits, - _ .) or a stage name ([A-Za-z0-9_])
enum Word { kShapeId, kModId, kStageName };
inline bool word_ok(std::string_view t, size_t maxn, Word kind) {
  if (t.empty() || t.size() > maxn) return false;
  for (size_t i = 0; i < t.size(); i++) {
    char ch = t[i];
    bool lower = (ch >= 'a' && ch <= 'z') || (ch >= '0' && ch <= '9'), upper = ch >= 'A' && ch <= 'Z';
    bool ok = kind == kShapeId ? lower || (ch == '-' && i > 0)
              : kind == kModId ? lower || upper || ch == '-' || ch == '_' || ch == '.'
                               : lower || upper || ch == '_';
    if (!ok) return false;
  }
  return true;
}
inline std::vector<std::string_view> split(std::string_view ln) {
  std::vector<std::string_view> w;
  size_t i = 0;
  while (i < ln.size()) {
    while (i < ln.size() && ln[i] == ' ') i++;
    size_t j = i;
    while (j < ln.size() && ln[j] != ' ') j++;
    if (j > i) w.push_back(ln.substr(i, j - i));
    i = j;
  }
  return w;
}
}  // namespace kf

// Parses the file's text into `out` (empty on false; `why` says the line and the rule). A default_row after the room
// lines (as kinds.py writes it) fills the rooms not listed; room lines after it overwrite theirs: the same table.
inline bool parse_kinds(const char* text, size_t n, Set& out, char* why, size_t whyn) {
  using namespace kf;
  out = Set{};
  std::string_view all(text, n);
  int line_no = 0, rows = 0, version = 1;
  Set::Stage* cur = nullptr;
  std::vector<int> local;   // (the current stage: file shape n -> its index in the stage, 0 none)
  bool have_default = false;
  std::vector<char> room_set;
  char sub[200] = "";
  auto fail = [&](const char* w) {
    snprintf(why, whyn, "line %d: %s", line_no, w);
    out = Set{};
    return false;
  };
  size_t pos = 0;
  while (pos < all.size()) {
    size_t e = all.find('\n', pos);
    std::string_view ln = all.substr(pos, (e == std::string_view::npos ? all.size() : e) - pos);
    pos = e == std::string_view::npos ? all.size() : e + 1;
    line_no++;
    if (!ln.empty() && ln.back() == '\r') ln.remove_suffix(1);
    std::vector<std::string_view> w = split(ln);
    if (line_no == 1) {
      if (w.size() != 2 || w[0] != "kinds" || (w[1] != "1" && w[1] != "2" && w[1] != "3" && w[1] != "4"))
        return fail("the file does not start with \"kinds 1\" ... \"kinds 4\"");   // (2: v2 bodies; 3: pure:; 4: one-way)
      version = w[1][0] - '0';
      continue;
    }
    if (w.empty()) continue;
    uint32_t a = 0, r = 0;
    if (w[0] == "shape") {
      if (cur || !out.stages.empty()) return fail("shape lines come before the stages");   // (the tables point into shapes)
      if (w.size() != 7) return fail("a shape line has 7 fields");
      if (!num(w[1], 1, kMaxShapes, &a) || a != out.shapes.size() + 1) return fail("shape numbers go 1, 2, ... (at most 4096)");
      if (!word_ok(w[2], 64, kModId)) return fail("a bad mod id");
      if (!word_ok(w[3], 40, kShapeId)) return fail("a bad shape id");
      int kind = -1;
      for (int k = 0; k < kKinds; k++)
        if (w[4] == kKindNames[k]) kind = k;
      if (w[4] == "walls") return fail("kind walls opens with v1b");
      if (kind < 0) return fail("an unknown kind");
      if (oneway_kind(kind) && version < 4) return fail("a one-way kind needs \"kinds 4\"");
      if (oneway_kind(kind) && w[6].substr(0, 5) == "pure:") return fail("a one-way kind takes a mask, not pure:");
      if (w[5] != "0" && w[5] != "1") return fail("water is 0 or 1");
      if ((kind == kPlayerOnly) != (w[6].substr(0, 6) == "alias:")) return fail("alias:<code> goes with kind player-only only");
      if (kind == kPlayerOnly) {   // (kinds 4: shape <n> <mod> <id> player-only 0 alias:<2 hex digits>)
        if (version < 4) return fail("kind player-only needs \"kinds 4\"");
        if (w[5] != "0") return fail("a player-only shape takes its water from its code (water 0)");
        int h1 = w[6].size() == 8 ? hexd(w[6][6]) : -1, h2 = w[6].size() == 8 ? hexd(w[6][7]) : -1;
        if (h1 < 0 || h2 < 0) return fail("alias:<code> is 2 hex digits");
        Shape s;
        char bw[120];
        if (!build_alias(s, (uint32_t)(h1 << 4 | h2), bw, sizeof bw)) {
          snprintf(sub, sizeof sub, "shape %s: %s", std::string(w[3]).c_str(), bw);
          return fail(sub);
        }
        out.shapes.push_back(s);
        out.mods.emplace_back(w[2]);
        continue;
      }
      if (w[6].substr(0, 5) == "pure:") {   // (kinds 3: the body comes from the mod's cell_height function, fill_pure)
        if (version < 3) return fail("a pure: shape needs \"kinds 3\"");
        if (!word_ok(w[6].substr(5), 40, kShapeId)) return fail("a bad pure function id");
        if (w[5] == "1" && kind != kSolid && kind != kPlatform) return fail("water only with solid or platform");
        out.pure.push_back({out.shapes.size(), std::string(w[3]), std::string(w[6].substr(5)), kind, w[5] == "1"});
        out.shapes.emplace_back();
        memset(&out.shapes.back(), 0, sizeof(Shape));
        out.mods.emplace_back(w[2]);
        continue;
      }
      if (w[6].size() != 64) return fail("a mask is 64 hex digits");
      uint16_t m[16];
      for (int y = 0; y < 16; y++) {
        uint32_t v = 0;
        for (int k = 0; k < 4; k++) {
          int d = hexd(w[6][y * 4 + k]);
          if (d < 0) return fail("a mask is 64 hex digits");
          v = v << 4 | (uint32_t)d;
        }
        m[y] = (uint16_t)v;
      }
      Shape s;
      char bw[120];
      if (!build_shape(s, m, kind, w[5] == "1", bw, sizeof bw)) {
        snprintf(sub, sizeof sub, "shape %s: %s", std::string(w[3]).c_str(), bw);
        return fail(sub);
      }
      out.shapes.push_back(s);
      out.mods.emplace_back(w[2]);
    } else if (w[0] == "stage") {
      if (cur) return fail("a stage line inside a stage (no end)");
      if (w.size() != 2 || !word_ok(w[1], 31, kStageName)) return fail("a bad stage name");
      if (out.stages.size() >= (size_t)kMaxStages) return fail("more than 1024 stages");
      for (const auto& st : out.stages)
        if (w[1] == st->t.name) return fail("a stage listed twice");
      out.stages.push_back(std::make_unique<Set::Stage>());
      cur = out.stages.back().get();
      memcpy(cur->t.name, w[1].data(), w[1].size());
      cur->room_row.assign(256, 0);
      cur->slots.assign(256, 0);   // (row 0: stock)
      local.assign(out.shapes.size() + 1, 0);
      rows = 0, have_default = false;
      room_set.assign(256, 0);
    } else if (!cur) {
      return fail("a line outside a stage that is not a shape line");
    } else if (w[0] == "row") {
      if (w.size() < 3 || w.size() > 2 + 16) return fail("a row line has 1 to 16 code=shape fields");
      if (!num(w[1], 1, kMaxRows, &r) || (int)r != rows + 1) return fail("row numbers go 1, 2, ... (at most 512)");
      rows++;
      cur->slots.resize((size_t)(rows + 1) * 256, 0);
      uint8_t* row = &cur->slots[(size_t)rows * 256];
      for (size_t k = 2; k < w.size(); k++) {
        std::string_view f = w[k];
        int h1 = f.size() > 3 ? hexd(f[0]) : -1, h2 = f.size() > 3 ? hexd(f[1]) : -1;
        if (h1 < 0 || h2 < 0 || f[2] != '=') return fail("a row field is <code: 2 hex digits>=<shape>");
        uint32_t code = (uint32_t)(h1 << 4 | h2);
        if (code < 0x10 || code > 0x1F) return fail("a shape code outside 0x10-0x1F");
        if (row[code]) return fail("a code given twice in one row");
        if (!num(f.substr(3), 1, (uint32_t)out.shapes.size(), &a)) return fail("a row names a shape the file does not define");
        if (!local[a]) {
          if (cur->t.nshapes >= 255) return fail("more than 255 shapes in one stage");
          local[a] = ++cur->t.nshapes;
          cur->t.shapes[local[a]] = &out.shapes[a - 1];   // (out.shapes is complete: shapes come before stages)
        }
        row[code] = (uint8_t)local[a];
      }
    } else if (w[0] == "room") {
      if (w.size() != 3 || !num(w[1], 0, 255, &a) || !num(w[2], 0, kMaxRows, &r)) return fail("a room line is room <0-255> <row>");
      if (room_set[a]) return fail("a room listed twice");
      room_set[a] = 1;
      cur->room_row[a] = (uint16_t)r;   // (checked against the rows at the end)
    } else if (w[0] == "default_row") {
      if (w.size() != 2 || !num(w[1], 0, kMaxRows, &r) || have_default) return fail("one default_row <row> per stage");
      have_default = true;
      for (int k = 0; k < 256; k++)
        if (!room_set[k]) cur->room_row[k] = (uint16_t)r;
    } else if (w[0] == "end") {
      if (w.size() != 1) return fail("a bad end line");
      if (!have_default) return fail("a stage without default_row");
      for (int k = 0; k < 256; k++)
        if (cur->room_row[k] > rows) return fail("a room points at a row the stage does not have");
      cur->t.room_row = cur->room_row.data();
      cur->t.slot = (const uint8_t(*)[256])cur->slots.data();
      cur->t.nrows = rows;
      std::string m;   // (the stage's mods, for the log line)
      std::vector<std::string> seen;
      for (int i = 1; i <= cur->t.nshapes; i++) {
        const std::string& id = out.mods[(size_t)(cur->t.shapes[i] - out.shapes.data())];
        bool dup = false;
        for (const auto& s : seen) dup = dup || s == id;
        if (!dup) seen.push_back(id), m += (m.empty() ? "" : ", ") + id;
      }
      if (m.empty()) m = "no mod";
      if (m.size() >= sizeof cur->t.mods) m = m.substr(0, sizeof cur->t.mods - 4) + "...";
      memcpy(cur->t.mods, m.c_str(), m.size() + 1);
      cur = nullptr;
    } else {
      return fail("an unknown line");
    }
  }
  if (cur) return fail("the last stage has no end");
  if (out.stages.empty()) {
    snprintf(why, whyn, "the file has no stage tables");
    out = Set{};
    return false;
  }
  return true;
}

// kinds 3 (WASM_LOADTIME_COMPILE.md §17): builds the pure: shapes, once, after the behaviour mods loaded and before the
// ports go in. tops(mod id, pure id, int tops[16]) -> nullptr with column x's top row 0-16 in tops[x] (body rows
// top..15), or why there is no answer (the mod off or not loaded, the function failed). A body the v1/v2 rules refuse,
// or no answer, makes that shape act like its stock code: its stage slots are cleared (shape_at -> null), one log line
// each through log(text). Other shapes are untouched. Returns how many were built.
template <class Tops, class Log>
inline int fill_pure(Set& out, Tops tops, Log log) {
  int built = 0;
  for (const Set::Pure& p : out.pure) {
    int t[16];
    char bw[160], line[400];
    const char* e = tops(out.mods[p.shape].c_str(), p.pure.c_str(), t);
    if (!e) {
      uint16_t m[16] = {};
      for (int x = 0; x < 16; x++)
        for (int y = t[x] < 0 ? 0 : t[x]; y < 16; y++) m[y] |= (uint16_t)(0x8000u >> x);
      if (build_shape(out.shapes[p.shape], m, p.kind, p.water, bw, sizeof bw)) {
        built++;
        continue;
      }
      e = bw;
    }
    memset(&out.shapes[p.shape], 0, sizeof(Shape));
    const Shape* gone = &out.shapes[p.shape];
    for (auto& st : out.stages)
      for (int i = 1; i <= st->t.nshapes; i++)
        if (st->t.shapes[i] == gone) st->t.shapes[i] = nullptr;
    snprintf(line, sizeof line, "kinds: warning: collision_shapes: shape %s of %s (made by %s) acts like its stock code: %s",
             p.id.c_str(), out.mods[p.shape].c_str(), p.pure.c_str(), e);
    log(line);
  }
  return built;
}

}  // namespace collshapes
