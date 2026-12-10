// Offline harness for collshapes.h (built and run by test_collshapes.py, which compiles the game's own recompiled
// functions from the local Wrexxial v0.6.0 checkout next to it): the boot self-check exactly as the proxy runs it,
// the same with the ports' extension on (maps without the six codes), the object paths (boxes, circles, quads, a
// one-way and a disabled object, two rooms) against the game's functions with the game's image loaded, the six blocks
// against a model of the spec (COLLISION_SHAPES.md section 3), and the 14-byte jump.
#include "collshapes.h"
#include "test_collshapes_ref.h"   // (the frozen six-block ports: the golden reference)

#include <chrono>
#include <cstring>
#include <memory>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <vector>

extern "C" {
void sub_823C31D8(void*, uint8_t*);
void sub_823C2D80(void*, uint8_t*);
void sub_823C29C8(void*, uint8_t*);
void sub_823C2468(void*, uint8_t*);
void sub_823C2720(void*, uint8_t*);
void sub_823C3F30(void*, uint8_t*);
void sub_823C44D0(void*, uint8_t*);
void sub_823C4708(void*, uint8_t*);
}

using namespace collshapes;
using collshapes_ref::Part;           // (the model below: the six blocks as the spec describes them)
using collshapes_ref::part_of;
using collshapes_ref::cell_standin;
// Enhanced Level Editor Features' six blocks (kinds.ELEF_SHAPES: solid, default codes 0x11-0x16), as masks: the
// golden reference's shapes (test_collshapes_ref.h). A mod's data: the proxy holds no shapes of its own.
static const uint16_t* legacy_mask(int i) {
  static const uint16_t k[6][16] = {
      {0xFF00, 0xFF00, 0xFF00, 0xFF00, 0xFF00, 0xFF00, 0xFF00, 0xFF00, 0xFF00, 0xFF00, 0xFF00, 0xFF00, 0xFF00, 0xFF00, 0xFF00, 0xFF00},
      {0x00FF, 0x00FF, 0x00FF, 0x00FF, 0x00FF, 0x00FF, 0x00FF, 0x00FF, 0x00FF, 0x00FF, 0x00FF, 0x00FF, 0x00FF, 0x00FF, 0x00FF, 0x00FF},
      {0xFF00, 0xFF00, 0xFF00, 0xFF00, 0xFF00, 0xFF00, 0xFF00, 0xFF00, 0, 0, 0, 0, 0, 0, 0, 0},
      {0x00FF, 0x00FF, 0x00FF, 0x00FF, 0x00FF, 0x00FF, 0x00FF, 0x00FF, 0, 0, 0, 0, 0, 0, 0, 0},
      {0, 0, 0, 0, 0, 0, 0, 0, 0xFF00, 0xFF00, 0xFF00, 0xFF00, 0xFF00, 0xFF00, 0xFF00, 0xFF00},
      {0, 0, 0, 0, 0, 0, 0, 0, 0x00FF, 0x00FF, 0x00FF, 0x00FF, 0x00FF, 0x00FF, 0x00FF, 0x00FF},
  };
  return k[i];
}
// The six at 0x11-0x16 in one default row, every room (one table: six_table(out) is it)
static void legacy_kinds(Set& out) {
  out = Set{};
  char why[120];
  out.shapes.resize(6);
  for (int i = 0; i < 6; i++) {
    build_shape(out.shapes[i], legacy_mask(i), kSolid, false, why, sizeof why);
    out.mods.push_back("collision-shapes");
  }
  out.stages.push_back(std::make_unique<Set::Stage>());
  Set::Stage* st = out.stages.back().get();
  st->room_row.assign(256, 1);
  st->slots.assign(512, 0);
  for (int i = 0; i < 6; i++) {
    st->slots[256 + 0x11 + i] = (uint8_t)(i + 1);
    st->t.shapes[i + 1] = &out.shapes[i];
  }
  st->t.nshapes = 6, st->t.nrows = 1;
  st->t.room_row = st->room_row.data();
  st->t.slot = (const uint8_t(*)[256])st->slots.data();
  strcpy(st->t.name, "*");
  strcpy(st->t.mods, "collision-shapes");
}
static const Table* six_table(const Set& s) { return s.stages.empty() ? nullptr : &s.stages[0]->t; }
static int g_fail = 0, g_pass = 0;
static void check(const char* what, bool ok, const char* detail = "") {
  if (ok) g_pass++;
  else g_fail++;
  if (!ok || detail[0]) printf("%s %s%s%s\n", ok ? "ok  " : "FAIL", what, detail[0] ? ": " : "", detail);
}

static const Originals kOrig{sub_823C31D8, sub_823C2D80, sub_823C29C8, sub_823C2468, sub_823C2720};

// ---- a scratch guest memory with the game's image
struct Mem {
  uint8_t* b = nullptr;
  uint8_t* ctx = nullptr;
  bool ok = false;
  explicit Mem(const char* image) {
    b = (uint8_t*)VirtualAlloc(nullptr, 0x100000000ull + 0x10000, MEM_RESERVE, PAGE_NOACCESS);
    ctx = (uint8_t*)VirtualAlloc(nullptr, 2 * sc::kCtxSize, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE);
    ok = b && ctx && VirtualAlloc(b, 0x1000, MEM_COMMIT, PAGE_READWRITE) &&
         VirtualAlloc(b + 0x10000000, 0x400000, MEM_COMMIT, PAGE_READWRITE) &&
         VirtualAlloc(b + sc::kStackTop - 0x10000, 0x10000, MEM_COMMIT, PAGE_READWRITE) &&
         VirtualAlloc(b + 0x82000000u, 0x980000, MEM_COMMIT, PAGE_READWRITE);
    FILE* f = ok ? fopen(image, "rb") : nullptr;
    ok = f && fread(b + 0x82000000u, 1, 0x980000, f) == 0x980000;
    if (f) fclose(f);
  }
};

static sc::Run run_on(Mem& m, bool ext, char* why, size_t n) {
  sc::Run k;
  k.b = m.b;
  k.ca = m.ctx;
  k.cb = m.ctx + sc::kCtxSize;
  k.csr0 = _mm_getcsr();
  k.why = why;
  k.whyn = n;
  k.ext = ext;
  return k;
}

// ---- objects: two rooms, room 0 holds boxes, circles, a quad, a one-way box, a disabled box and an unknown shape
static void ref_floor(void*, uint8_t*);
static void ref_ceil(void*, uint8_t*);
static void ref_wall_l(void*, uint8_t*);
static void ref_wall_r(void*, uint8_t*);
// golden: against the six-block ports (ext on, the maps keep their 0x13 cell) instead of the game
// (the world and sweep are the boot self-check's object pass, sc::objects; here with the whole image loaded)
static void objects(Mem& m, bool ext, bool golden = false) {
  char why[512] = "";
  sc::Run k = run_on(m, ext, why, sizeof why);
  k.keep = golden;
  Fn of = golden ? ref_floor : sub_823C2D80, oc = golden ? ref_ceil : sub_823C29C8, ol = golden ? ref_wall_l : sub_823C2468,
     orr = golden ? ref_wall_r : sub_823C2720;
  int per[8] = {};
  bool ok = sc::objects(k, of, oc, ol, orr, per);
  int found = 0;
  for (int i = 0; i < 8; i++) found += per[i];
  char d[640];
  snprintf(d, sizeof d, "%llu comparisons, an object found in %d of them (box %d, circle %d, circle at 8 mod 16 %d, quad %d, "
           "one-way %d, disabled %d, unknown shape %d, room 1 box %d)%s%s", (unsigned long long)k.n, found, per[0], per[1], per[2],
           per[3], per[4], per[5], per[6], per[7], ok ? "" : "; ", why);
  check(golden ? "golden: object paths with the six's table equal the six-block ports" : ext ? "object paths equal the game's (extension on)" : "object paths equal the game's",
        ok && per[0] && per[1] && per[3] && per[4] && per[7] && !per[5], d);
}

// ---- the six blocks against the spec's model
static int expect_floor(uint32_t code, int xx, int yy, int above) {
  Part p = part_of(code);
  if (xx < p.x0 || xx >= p.x1 || yy < p.y0 || yy >= p.y1) return 0;
  if (p.y0 == 8) return 7 - yy;                 // lands on row 7 of its own cell: free there
  return above == 3 ? -17 - yy : -1 - yy;       // lands in the cell above: a solid one pushes 16 more
}
static int expect_ceil(uint32_t code, int xx, int yy, int below) {
  Part p = part_of(code);
  if (xx < p.x0 || xx >= p.x1 || yy < p.y0 || yy >= p.y1) return 0;
  if (p.y1 == 8) return 8 - yy;
  return below == 3 ? 32 - yy : 16 - yy;
}
static int expect_wall(uint32_t code, int xx, int yy, bool left) {   // (neighbour cells stock: rows there ignored)
  Part p = part_of(code);
  auto in_y = [&](int v) { return v >= 0 && v <= 15 && v >= p.y0 && v < p.y1; };
  if (xx < p.x0 || xx >= p.x1 || !(in_y(yy) || in_y(yy - 4) || in_y(yy - 8))) return 0;
  return left ? p.x1 - xx : p.x0 - 1 - xx;
}

static void model(Mem& m) {
  uint8_t* b = m.b;
  sc::Run k = run_on(m, false, nullptr, 0);   // (false: the map keeps the six codes; the ports run with ext on below)
  const uint32_t W = 8, H = 6;
  int bad = 0, n = 0;
  char first[256] = "";
  auto note = [&](const char* w, uint32_t code, int xx, int yy, int got, int want) {
    if (got == want) return;
    if (!bad++) snprintf(first, sizeof first, "%s code %02X at (%d,%d): got %d, want %d", w, code, xx, yy, got, want);
  };
  for (uint32_t code = 0x11; code <= 0x16; code++)
    for (int nb : {0, 3}) {
      sc::map(k, W, H, true);
      for (uint32_t cy = 0; cy < H; cy++)
        for (uint32_t cx = 0; cx < W; cx++) {
          sc::set_cell(k, cx, cy, 0);
          sc::set_layer(k, cx, cy, 0);
        }
      S32(b, sc::kStage + 4, 0x10000100);
      S32(b, sc::kStage + 8, 0x10000100);
      sc::set_cell(k, 3, 2, code);
      sc::set_cell(k, 3, 1, nb);
      sc::set_cell(k, 3, 3, nb);
      for (int yy = 0; yy < 16; yy++)
        for (int xx = 0; xx < 16; xx++) {
          uint64_t x = sc::sx(48 + xx), y = sc::sx(32 + yy);
          uint8_t* c = m.ctx;
          for (int pass = 0; pass < 2; pass++) {
            sc::prime(k, c, x, y, sc::kOut, pass);
            floor_probe(c, b, true);
            note("floor", code, xx, yy, (int)(int32_t)R(c, 3), expect_floor(code, xx, yy, nb));
            note("floor out", code, xx, yy, (int)L32(b, sc::kOut), 0);
            n++;
          }
          sc::prime(k, c, x, y, sc::kOut, 0);
          ceil_probe(c, b, true);
          note("ceiling", code, xx, yy, (int)(int32_t)R(c, 3), expect_ceil(code, xx, yy, nb));
          for (int left = 0; left < 2; left++)
            for (int sl = 0; sl < 2; sl++) {
              sc::prime(k, c, x, y, 0, sl);
              wall_probe(c, b, true, left);
              int got = (int)(int32_t)R(c, 3), want = expect_wall(code, xx, yy, left);
              note(left ? "left wall" : "right wall", code, xx, yy, got, want);
              if (got <= -16 || got >= 16) note("a wall push of 16", code, xx, yy, got, 0);
              n++;
            }
          sc::prime(k, c, sc::kStage, x, y, 0);   // everyone else reads a stock stand-in for the point
          cell(c, b, true);
          {
            Part p = part_of(code);
            bool in = xx >= p.x0 && xx < p.x1 && yy >= p.y0 && yy < p.y1;
            bool col = xx >= p.x0 && xx < p.x1;
            (void)in;
            note("cell read", code, xx, yy, (int)R(c, 3), !col ? 0 : p.y1 - p.y0 == 16 ? 3 : p.y0 == 0 ? (yy < 8 ? 3 : 0) : yy >= 8 ? 0x33 : 0);
          }
          sc::prime(k, c, sc::kStage, x, y, 0);
          cell(c, b, false);
          note("cell read (off)", code, xx, yy, (int)R(c, 3), (int)code);
          n += 3;
        }
      sc::set_cell(k, 3, 2, 0);   // the override layer too
      sc::set_layer(k, 3, 2, code);
      sc::prime(k, m.ctx, sc::kStage, sc::sx(50), sc::sx(40), 0);
      cell(m.ctx, b, true);
      note("cell read (override layer)", code, 2, 8, (int)R(m.ctx, 3), (int)cell_standin(code, 50, 40));
      sc::prime(k, m.ctx, sc::sx(50), sc::sx(40), sc::kOut, 0);
      floor_probe(m.ctx, b, true);
      note("floor (override layer)", code, 2, 8, (int)(int32_t)R(m.ctx, 3), expect_floor(code, 2, 8, nb));
    }
  // the cases reported from the game (2026-11-22, slot 6): a bottom quarter's floor at row 8, and the left wall
  // (moving left) into a left-part shape stopping at its x 8, not at the cell's right edge
  for (uint32_t code : {0x15u, 0x16u, 0x11u, 0x13u}) {
    sc::map(k, W, H, false);
    for (uint32_t cy = 0; cy < H; cy++)
      for (uint32_t cx = 0; cx < W; cx++) sc::set_cell(k, cx, cy, cy == 3 ? 3 : 0);
    S32(b, sc::kStage + 4, 0x10000100);
    S32(b, sc::kStage + 8, 0x10000100);
    sc::set_cell(k, 3, 2, code);
    Part p = part_of(code);
    int fx = 48 + p.x0 + 2;
    for (int yy = 0; yy < 16; yy++) {   // falling in from above: free over the part's top, then pushed to row y0 - 1
      sc::prime(k, m.ctx, sc::sx(fx), sc::sx(32 + yy), 0, 0);
      floor_probe(m.ctx, b, true);
      note("floor from above (reported case)", code, p.x0 + 2, yy, (int)(int32_t)R(m.ctx, 3), yy < p.y0 || yy >= p.y1 ? 0 : p.y0 - 1 - yy);
      sc::prime(k, m.ctx, sc::kStage, sc::sx(fx), sc::sx(32 + yy), 0);   // above a bottom quarter the cell read is empty
      cell(m.ctx, b, true);
      note("cell read from above (reported case)", code, p.x0 + 2, yy, (int)R(m.ctx, 3), p.y0 == 8 && yy < 8 ? 0 : (int)cell_standin(code, (uint64_t)fx, yy));
      n += 2;
    }
    if (p.x0 == 0)
      for (int xx = 15; xx >= 0; xx--) {   // moving left into a left-part shape, at a row inside it
        sc::prime(k, m.ctx, sc::sx(48 + xx), sc::sx(32 + p.y0 + 4), 0, 0);
        wall_probe(m.ctx, b, true, true);
        note("left wall moving left (reported case)", code, xx, p.y0 + 4, (int)(int32_t)R(m.ctx, 3), xx >= 8 ? 0 : 8 - xx);
        sc::prime(k, m.ctx, sc::kStage, sc::sx(48 + xx), sc::sx(32 + p.y0 + 4), 0);   // and the cell read there
        cell(m.ctx, b, true);
        note("cell read moving left (reported case)", code, xx, p.y0 + 4, (int)R(m.ctx, 3), xx >= 8 ? 0 : (int)cell_standin(code, xx, p.y0 + 4));
        n += 2;
      }
  }
  // (in game, 2026-11-22 retest) a top quarter on the floor row, feet on the floor below: body points 16 px apart at
  // rows 15 of the quarter's cell and of the cell above; the second one's +4 row is in the quarter's cell. And a
  // bottom quarter one row up, met by a point 4 px above its top
  for (uint32_t code : {0x13u, 0x14u, 0x15u, 0x16u}) {
    bool top = code <= 0x14;
    sc::map(k, W, H, false);
    for (uint32_t cy = 0; cy < H; cy++)
      for (uint32_t cx = 0; cx < W; cx++) sc::set_cell(k, cx, cy, cy == 3 ? 3 : 0);
    S32(b, sc::kStage + 4, 0x10000100);
    S32(b, sc::kStage + 8, 0x10000100);
    sc::set_cell(k, 3, top ? 2 : 1, code);   // top quarter in row 2 (on the floor row 3), bottom quarter in row 1
    Part p = part_of(code);
    int ex = 48 + (p.x0 == 0 ? 0 : 15);   // the edge column the player meets: x0 moving right, x1 - 1 moving left
    bool left = p.x0 != 0;               // (left side probe for a right-part shape, right side for a left-part one)
    int want_in = left ? p.x1 - (ex - 48) : p.x0 - 1 - (ex - 48);
    // (top quarter rows 32..39 of the map, bottom quarter rows 24..31; a point counts it with its own row or the
    // rows 4 / 8 above it; the feet row standing on top (row 31 / 23) must not)
    struct Pt { int y, want; } pts_top[] = {{47, want_in}, {45, want_in}, {31, 0}, {35, want_in}, {44, want_in}, {28, 0}},
                               pts_bot[] = {{31, want_in}, {23, 0}, {20, 0}, {35, want_in}, {39, want_in}, {40, 0}};
    const Pt* pts = top ? pts_top : pts_bot;
    int npts = top ? 6 : 6;
    for (int i = 0; i < npts; i++) {
      sc::prime(k, m.ctx, sc::sx(ex), sc::sx(pts[i].y), 0, 0);
      wall_probe(m.ctx, b, true, left);
      note(top ? "wall, top quarter on the floor row (retest case)" : "wall, bottom quarter one row up (retest case)", code,
           ex - 48, pts[i].y, (int)(int32_t)R(m.ctx, 3), pts[i].want);
      n++;
    }
  }
  // (2026-11-22, trace) the own cell empty, or a stock solid / half / one-way cell, with the row 4 px above in a
  // bottom quarter: the empty and non-blocking cells find the quarter through that row; a blocking stock cell keeps
  // its push
  for (uint32_t code : {0x15u, 0x16u})
    for (uint32_t own : {0x00u, 0x03u, 0x23u, 0x33u, 0x01u, 0x21u}) {
      sc::map(k, W, H, false);
      for (uint32_t cy = 0; cy < H; cy++)
        for (uint32_t cx = 0; cx < W; cx++) sc::set_cell(k, cx, cy, cy == 3 ? 3 : 0);
      S32(b, sc::kStage + 4, 0x10000100);
      S32(b, sc::kStage + 8, 0x10000100);
      sc::set_cell(k, 3, 2, code);
      sc::set_cell(k, 3, 3, own);
      Part p = part_of(code);
      int ex = 48 + (p.x0 == 0 ? 0 : 15);
      bool left = p.x0 != 0;
      int xx = ex - 48;
      int want_q = left ? p.x1 - xx : p.x0 - 1 - xx;
      // the point at y 50 (row 2 of the own cell): the stock push for that cell there, else the quarter's through y 46
      sc::prime(k, m.ctx, sc::sx(ex), sc::sx(50), 0, 0);
      wall_probe(m.ctx, b, false, left);   // (the game's answer for the own cell alone, extension off)
      int stock = (int)(int32_t)R(m.ctx, 3);
      sc::prime(k, m.ctx, sc::sx(ex), sc::sx(50), 0, 0);
      wall_probe(m.ctx, b, true, left);
      char w[96];
      snprintf(w, sizeof w, "wall, own cell %02X below a bottom quarter (trace case)", own);
      note(w, code, xx, 50, (int)(int32_t)R(m.ctx, 3), stock ? stock : want_q);
      n++;
    }
  for (uint32_t code : {0x13u, 0x14u}) {
    sc::map(k, W, H, false);
    for (uint32_t cy = 0; cy < H; cy++)
      for (uint32_t cx = 0; cx < W; cx++) sc::set_cell(k, cx, cy, cy == 3 ? 3 : 0);
    S32(b, sc::kStage + 4, 0x10000100);
    S32(b, sc::kStage + 8, 0x10000100);
    sc::set_cell(k, 3, 2, code);
    Part p = part_of(code);
    int ex = 48 + (p.x0 == 0 ? 0 : 15);
    bool left = p.x0 != 0;
    int want_q = left ? p.x1 - (ex - 48) : p.x0 - 1 - (ex - 48);
    int hits = 0;
    for (int y : {9, 25, 41, 47}) {   // (Ytop+1, +16, +32, Ybot of a body 8..47 standing on the floor at 48)
      sc::prime(k, m.ctx, sc::sx(ex), sc::sx(y), 0, 0);
      wall_probe(m.ctx, b, true, left);
      hits += (int)(int32_t)R(m.ctx, 3) == want_q;
    }
    note("walking into a top quarter on the floor row: the scan's rows meet it (game layout)", code, ex - 48, 41, hits > 0, 1);
    for (int y : {40, 47}) {   // the walk's cell reads at the feet rows (rows 8 and 15 of the quarter's cell)
      sc::prime(k, m.ctx, sc::kStage, sc::sx(ex), sc::sx(y), 0);
      LR(m.ctx) = kWalkCell, R(m.ctx, 27) = sc::sx(8);   // (the walk check of the body 8..47: Ytop in r27)
      cell(m.ctx, b, true);
      note("walking into a top quarter: the cell read at the feet rows is solid", code, ex - 48, y - 32, (int)R(m.ctx, 3), 3);
      // (B-editor-floating-quarter) the same rows under the quarter: air to every other caller (enemy edge checks,
      // items, shots, the water test), and to the walk check of a body whose top is under the quarter's rows 0-7
      for (uint32_t lr : {0x82244090u, 0x8236E800u, 0x82454B24u, 0x824561D4u, kWalkCell}) {
        for (int ytop : {39, 40, 44}) {
          if (lr != kWalkCell && ytop != 39) continue;
          sc::prime(k, m.ctx, sc::kStage, sc::sx(ex), sc::sx(y), 0);
          LR(m.ctx) = lr, R(m.ctx, 27) = sc::sx(ytop);
          cell(m.ctx, b, true);
          note(lr == kWalkCell ? "under a floating top quarter: the walk check reads the fill only when its body reaches the quarter"
                               : "under a floating top quarter: other callers read air",
               code, ex - 48, y - 32, (int)R(m.ctx, 3), lr == kWalkCell && ytop <= 39 && y >= ytop ? 3 : 0);
          n++;
        }
      }
    }
    for (int y : {31, 27, 23}) {   // landing: a body standing on the quarter (feet row 31) gets no sideways push
      for (int side = 0; side < 2; side++) {
        sc::prime(k, m.ctx, sc::sx(48 + 2 + (p.x0 == 0 ? 0 : 8) + side * 3), sc::sx(y), 0, 0);
        wall_probe(m.ctx, b, true, side == 0);
        note("standing on a top quarter: no wall push at the feet rows", code, side, y, (int)(int32_t)R(m.ctx, 3), 0);
      }
      sc::prime(k, m.ctx, sc::sx(48 + 2 + (p.x0 == 0 ? 0 : 8)), sc::sx(y + 1), 0, 0);
      floor_probe(m.ctx, b, true);
      note("standing on a top quarter: the floor below the feet", code, 2, y + 1, (int)(int32_t)R(m.ctx, 3), y == 31 ? -1 : 0);
    }
    n += 12;
  }
  // (B-editor-quarter-head-clearance) a top quarter in the air (cell (3,1): rows 16..23) over the player's push-out
  // scan: the probe's rows 4 / 8 px above a point count only inside the scan's body (from its top edge row Ytop - 1,
  // Ytop = floor(f31 + this[0x984] + 1), this in r26 right / r27 left); other callers keep every row
  for (uint32_t code : {0x13u, 0x14u}) {
    sc::map(k, W, H, false);
    for (uint32_t cy = 0; cy < H; cy++)
      for (uint32_t cx = 0; cx < W; cx++) sc::set_cell(k, cx, cy, cy == 3 ? 3 : 0);
    S32(b, sc::kStage + 4, 0x10000100);
    S32(b, sc::kStage + 8, 0x10000100);
    sc::set_cell(k, 3, 1, code);
    Part p = part_of(code);
    int ex = 48 + (p.x0 == 0 ? 0 : 15);
    bool left = p.x0 != 0;
    int want_q = left ? p.x1 - (ex - 48) : p.x0 - 1 - (ex - 48);
    const uint32_t self = 0x10000600;   // (the scan's object: its top offset +0x984 = 0.0, so Ytop = f31 + 1)
    SF(b, self + 0x984, 0.0f);
    struct Case { int ytop, y; uint32_t lr; int want; const char* what; } cases[] = {
        {26, 26, 0, 0, "head 2 px under a top quarter: the scan's top row walks on"},
        {30, 30, 0, 0, "head 6 px under a top quarter: the scan's top row walks on"},
        {30, 30, 1, 0, "head 6 px under a top quarter: the scan's re-probe walks on"},
        {25, 25, 0, 0, "head touching a top quarter's underside: the scan's top row walks on"},
        {20, 27, 0, 1, "a body reaching into the quarter: the row 4 px above, inside the body, still counts"},
        {26, 26, 2, 1, "another caller at the same point: rows above still count (as before)"},
    };
    for (const Case& cs : cases) {
      sc::prime(k, m.ctx, sc::sx(ex), sc::sx(cs.y), 0, 0);
      uint32_t site = cs.lr == 2 ? 0x82244090u : left ? (cs.lr ? kPushLeftAt1 : kPushLeftAt0) : (cs.lr ? kPushRightAt1 : kPushRightAt0);
      LR(m.ctx) = site;
      R(m.ctx, left ? 27 : 26) = self;
      double f31 = (double)(float)(cs.ytop - 1);
      memcpy(m.ctx + 0x150 + 8 * 31, &f31, 8);
      wall_probe(m.ctx, b, true, left);
      note(cs.what, code, ex - 48, cs.y, (int)(int32_t)R(m.ctx, 3), cs.want ? want_q : 0);
      n++;
    }
  }
  char d[400];
  snprintf(d, sizeof d, "%d checks%s%s", n, bad ? "; first: " : "", first);
  check("the six blocks behave as the spec says (floor, ceiling, walls, cell read)", bad == 0, d);
}


// ================================================================ K2: the engine kind collision_shapes (spec v0.28)
// The frozen six-block ports (test_collshapes_ref.h) with ext on, as "originals" for the golden runs
static void ref_cell(void* c, uint8_t* b) { collshapes_ref::cell(c, b, true); }
static void ref_floor(void* c, uint8_t* b) { collshapes_ref::floor_probe(c, b, true); }
static void ref_ceil(void* c, uint8_t* b) { collshapes_ref::ceil_probe(c, b, true); }
static void ref_wall_l(void* c, uint8_t* b) { collshapes_ref::wall_probe(c, b, true, true); }
static void ref_wall_r(void* c, uint8_t* b) { collshapes_ref::wall_probe(c, b, true, false); }
static const Originals kRef{ref_cell, ref_floor, ref_ceil, ref_wall_l, ref_wall_r};
static void off_cell(void* c, uint8_t* b) { collshapes_ref::cell(c, b, false); }   // (the game's answers, port form)
static void off_floor(void* c, uint8_t* b) { collshapes_ref::floor_probe(c, b, false); }
static void off_ceil(void* c, uint8_t* b) { collshapes_ref::ceil_probe(c, b, false); }
static void off_wall_l(void* c, uint8_t* b) { collshapes_ref::wall_probe(c, b, false, true); }
static void off_wall_r(void* c, uint8_t* b) { collshapes_ref::wall_probe(c, b, false, false); }

static std::string read_text(const char* path) {
  std::string s;
  FILE* f = path ? fopen(path, "rb") : nullptr;
  if (!f) return s;
  char buf[65536];
  size_t n;
  while ((n = fread(buf, 1, sizeof buf, f)) > 0) s.append(buf, n);
  fclose(f);
  return s;
}

// ELEF's six as a kind file: the six at 0x11-0x16 in a default row (what the loader writes for a legacy level)
static std::string mask_hex(const uint16_t* m) {
  std::string s;
  char h[8];
  for (int y = 0; y < 16; y++) snprintf(h, sizeof h, "%04x", m[y]), s += h;
  return s;
}
static const char* const kSixIds[6] = {"half-left", "half-right", "quarter-top-left", "quarter-top-right",
                                       "quarter-bottom-left", "quarter-bottom-right"};
static std::string six_shapes() {
  std::string t = "kinds 1\n";
  for (int i = 0; i < 6; i++)
    t += "shape " + std::to_string(i + 1) + " collision-shapes " + kSixIds[i] + " solid 0 " + mask_hex(legacy_mask(i)) + "\n";
  return t;
}

static void golden(Mem& m) {
  char why[512];
  uint64_t n = 0;
  collshapes_ref::g_call = {sub_823C3F30, sub_823C44D0, sub_823C4708};
  // 1. the legacy six (one default row, every room) against the six-block ports: every code x position x function,
  //    walkers, map edges, rooms, override bytes (the self-check's maps, keeping the six codes)
  Set legacy;
  legacy_kinds(legacy);
  g_table = six_table(legacy);
  bool ok = selfcheck(kRef, why, sizeof why, &n, true, true);
  char d[700];
  snprintf(d, sizeof d, "%llu comparisons%s%s", (unsigned long long)n, ok ? "" : "; ", why);
  check("golden: the table ports with the legacy six equal the six-block ports bit for bit", ok, d);
  // 2. the same from a kind file as the loader writes it for a legacy level (one stage, default row 1)
  Set file;
  std::string t = six_shapes() + "stage stage01_00\nrow 1 11=1 12=2 13=3 14=4 15=5 16=6\ndefault_row 1\nend\n";
  ok = parse_kinds(t.data(), t.size(), file, why, sizeof why);
  check("golden: the six as a kind file parse", ok, why);
  g_table = ok ? file.find("stage01_00") : nullptr;
  ok = g_table && selfcheck(kRef, why, sizeof why, &n, true, true);
  snprintf(d, sizeof d, "%llu comparisons%s%s", (unsigned long long)n, ok ? "" : "; ", why);
  check("golden: ELEF's six markup entries at 0x11-0x16 (kind file) equal the six-block ports bit for bit", ok, d);
  objects(m, true, true);
  // 3. an empty table (no shape in any room) and no table (a base stage after a custom one): the game's answers
  Set empty;
  t = six_shapes() + "stage stage01_00\nrow 1 11=1\ndefault_row 0\nend\n";   // (row 1 used by no room)
  ok = parse_kinds(t.data(), t.size(), empty, why, sizeof why);
  g_table = ok ? empty.find("stage01_00") : nullptr;
  ok = g_table && selfcheck(Originals{off_cell, off_floor, off_ceil, off_wall_l, off_wall_r}, why, sizeof why, &n, true, true);
  snprintf(d, sizeof d, "%llu comparisons%s%s", (unsigned long long)n, ok ? "" : "; ", why);
  check("a stage table whose rooms use no shape: every code (0x11-0x16 too) answers as the game", ok, d);
  g_table = file.find("stage02_00");   // (a stage the file has no table for)
  ok = !g_table && selfcheck(kOrig, why, sizeof why, &n, true, true);
  snprintf(d, sizeof d, "%llu comparisons%s%s", (unsigned long long)n, ok ? "" : "; ", why);
  check("a stage without a table after a custom one (the pointer swapped to none): the game's own answers", ok, d);
  g_table = nullptr;
}

// One point answered by the table ports on map A and by `ref` on map B (same point, same registers): equal r3 and out
// word. maps: 8x6, the cell (3,2) holds the code under test, row 3 solid, (3,1) / (3,3) the neighbour nb.
struct Pair {
  Mem& m;
  sc::Run k;
  int bad = 0, n = 0;
  char first[300] = "";
  explicit Pair(Mem& mm) : m(mm), k(run_on(mm, false, nullptr, 0)) {}
  void map(uint32_t main, uint32_t room, uint32_t ov, uint32_t nb, uint32_t nb_room = 0) {
    sc::map(k, 8, 6, true);
    for (uint32_t cy = 0; cy < 6; cy++)
      for (uint32_t cx = 0; cx < 8; cx++) sc::set_cell(k, cx, cy, (cy == 4 ? 3 : 0) | room << 8), sc::set_layer(k, cx, cy, 0);
    sc::set_cell(k, 3, 2, main | room << 8);
    sc::set_layer(k, 3, 2, ov);
    sc::set_cell(k, 3, 1, nb | nb_room << 8);
    sc::set_cell(k, 3, 3, nb | room << 8);
  }
  // run `fn` on the current map at every in-cell point of (3,2), floor with pass 0/1, walls with slopes 0/1
  struct Ans { int64_t r[16][16][7]; uint32_t out[16][16][7]; };
  void run(Ans& a, Fn cellf, Fn fl, Fn ce, Fn wl, Fn wr) {
    uint8_t* c = m.ctx;
    for (int yy = 0; yy < 16; yy++)
      for (int xx = 0; xx < 16; xx++) {
        uint64_t x = sc::sx(48 + xx), y = sc::sx(32 + yy);
        Fn f[7] = {cellf, fl, fl, ce, wl, wl, wr};
        uint64_t r3[7] = {sc::kStage, x, x, x, x, x, x}, r4[7] = {x, y, y, y, y, y, y}, r5[7] = {y, sc::kOut, sc::kOut, sc::kOut, sc::kOut, sc::kOut, sc::kOut};
        uint64_t r6[7] = {0, 0, 1, 0, 0, 1, 1};
        for (int i = 0; i < 7; i++) {
          sc::prime(k, c, r3[i], r4[i], r5[i], r6[i]);
          f[i](c, m.b);
          a.r[yy][xx][i] = (int64_t)R(c, 3);
          a.out[yy][xx][i] = L32(m.b, sc::kOut);
        }
      }
  }
  void same(const Ans& got, const Ans& want, const char* what) {
    static const char* fn[7] = {"cell read", "floor", "floor (pass)", "ceiling", "left wall", "left wall (slopes)", "right wall"};
    for (int yy = 0; yy < 16; yy++)
      for (int xx = 0; xx < 16; xx++)
        for (int i = 0; i < 7; i++) {
          n++;
          if (got.r[yy][xx][i] == want.r[yy][xx][i] && got.out[yy][xx][i] == want.out[yy][xx][i]) continue;
          if (!bad++)
            snprintf(first, sizeof first, "%s: %s at (%d,%d): got %lld, want %lld", what, fn[i], xx, yy,
                     (long long)got.r[yy][xx][i], (long long)want.r[yy][xx][i]);
        }
  }
};
static void p_cell_on(void* c, uint8_t* b) { cell(c, b, true); }
static void p_floor_on(void* c, uint8_t* b) { floor_probe(c, b, true); }
static void p_floor_off(void* c, uint8_t* b) { floor_probe(c, b, false); }
static void p_ceil_on(void* c, uint8_t* b) { ceil_probe(c, b, true); }
static void p_wl_on(void* c, uint8_t* b) { wall_probe(c, b, true, true); }
static void p_wr_on(void* c, uint8_t* b) { wall_probe(c, b, true, false); }

static void rooms_and_codes(Mem& m) {
  char why[300] = "";
  auto* got = new Pair::Ans, *want = new Pair::Ans;
  Pair p(m);
  // (a) the six at other codes: 0x17-0x1C in room 5 answer as 0x11-0x16 do in the six-block ports
  Set moved;
  std::string t = six_shapes() + "stage stage01_00\nrow 1 17=1 18=2 19=3 1a=4 1b=5 1c=6\nroom 5 1\nroom 200 1\ndefault_row 0\nend\n";
  bool ok = parse_kinds(t.data(), t.size(), moved, why, sizeof why);
  check("per room: the moved six parse", ok, why);
  for (uint32_t room : {5u, 200u})
  for (uint32_t i = 0; ok && i < 6; i++)
    for (uint32_t nb : {0u, 3u}) {
      g_table = moved.find("stage01_00");
      p.map(0x17 + i, room, 0, nb);
      p.run(*got, p_cell_on, p_floor_on, p_ceil_on, p_wl_on, p_wr_on);
      p.map(0x11 + i, room, 0, nb);
      p.run(*want, ref_cell, ref_floor, ref_ceil, ref_wall_l, ref_wall_r);
      p.same(*got, *want, "a six-block shape at 0x17+ in its room");
      // ... and the same code in another room (no row): the game's own 0x17+
      p.map(0x17 + i, room + 1, 0, nb);
      p.run(*got, p_cell_on, p_floor_on, p_ceil_on, p_wl_on, p_wr_on);
      p.run(*want, off_cell, off_floor, off_ceil, off_wall_l, off_wall_r);
      p.same(*got, *want, "the same code in a room without a row: stock");
    }
  // (b) one shape at different codes in two rooms, a room with its own entries plus the defaults
  Set two;
  t = six_shapes() + "stage stage01_00\nrow 1 11=1 12=6\nrow 2 13=1 11=6 12=2\nrow 3 14=4\nroom 1 1\nroom 2 2\ndefault_row 3\nend\n";
  ok = parse_kinds(t.data(), t.size(), two, why, sizeof why);
  check("per room: the two-room table parses", ok, why);
  struct Case { uint32_t code, room, as; const char* what; } cases[] = {
      {0x11, 1, 0x11, "half-left at 0x11 in room 1"}, {0x13, 2, 0x11, "half-left at 0x13 in room 2"},
      {0x11, 2, 0x16, "room 2's 0x11 is another shape"}, {0x12, 1, 0x16, "room 1's 0x12"},
      {0x12, 2, 0x12, "room 2's 0x12 (its own entry)"}, {0x14, 3, 0x14, "a room on the default row"},
      {0x14, 0, 0x14, "room 0 (outside) on the default row"}, {0x14, 1, 0, "room 1 has no 0x14: stock"},
  };
  for (const Case& cs : cases)
    for (uint32_t nb : {0u, 3u}) {
      if (!ok) break;
      g_table = two.find("stage01_00");
      p.map(cs.code, cs.room, 0, nb);
      p.run(*got, p_cell_on, p_floor_on, p_ceil_on, p_wl_on, p_wr_on);
      if (cs.as) {
        p.map(cs.as, cs.room, 0, nb);
        p.run(*want, ref_cell, ref_floor, ref_ceil, ref_wall_l, ref_wall_r);
      } else {
        p.run(*want, off_cell, off_floor, off_ceil, off_wall_l, off_wall_r);
      }
      p.same(*got, *want, cs.what);
    }
  // (c) an override byte over any main cell: the code is the override byte, the room the main cell's
  for (uint32_t main = 0; ok && main < 256; main += 7)
    for (uint32_t ov : {0x11u, 0x13u, 0x16u}) {
      g_table = two.find("stage01_00");
      p.map(main, 2, ov, 0);
      p.run(*got, p_cell_on, p_floor_on, p_ceil_on, p_wl_on, p_wr_on);
      uint32_t as = ov == 0x11 ? 0x16 : ov == 0x13 ? 0x11 : 0;   // (room 2's row)
      p.map(main, 2, as ? as : ov, 0);
      if (as) p.run(*want, ref_cell, ref_floor, ref_ceil, ref_wall_l, ref_wall_r);
      else p.run(*want, off_cell, off_floor, off_ceil, off_wall_l, off_wall_r);
      p.same(*got, *want, "an override byte over a main cell");
    }
  // (d) the wall probes' rows 4 / 8 px above crossing into another room: the cell above (3,1) is code 0x11; in room 1
  //     (half-left) it counts by its own room, in room 4 (default row: no 0x11) it does not
  for (uint32_t above_room : {1u, 4u})
    for (uint32_t nb_dummy : {0u}) {
      (void)nb_dummy;
      if (!ok) break;
      g_table = two.find("stage01_00");
      p.map(0, 4, 0, 0x11, above_room);   // (the point's cell: code 0 in room 4)
      p.run(*got, p_cell_on, p_floor_on, p_ceil_on, p_wl_on, p_wr_on);
      if (above_room == 1) {
        g_table = nullptr;   // (the six-block ports read code 0x11 as half-left in any room)
        p.run(*want, ref_cell, ref_floor, ref_ceil, ref_wall_l, ref_wall_r);
      } else {
        p.run(*want, off_cell, off_floor, off_ceil, off_wall_l, off_wall_r);
      }
      p.same(*got, *want, above_room == 1 ? "a wall row above in another room with the shape" : "a wall row above in a room without it");
    }
  g_table = nullptr;
  char d[400];
  snprintf(d, sizeof d, "%d comparisons%s%s", p.n, p.bad ? "; first: " : "", p.first);
  check("per room: codes by room, defaults, override bytes, wall rows across rooms", p.bad == 0 && p.n > 0, d);
  delete got;
  delete want;
}


// Each kind against the spec's table (v0.28 B): the six bodies (hazard-platform: the four starting at row 0) as
// platform / hazard / hazard-platform / solid at code 0x11 in room 9. A floor answers as the solid block does (the
// six-block port) unless the kind has none or drops through with `pass`; ceiling and walls answer only for solid; the
// cell read gives the §8.4 stand-in (spelled out here, not taken from the engine's table).
static int spec_standin(int kind, int body, int xx, int yy) {
  const uint16_t* m = legacy_mask(body);
  bool in_col = (m[0] | m[15]) >> (15 - xx) & 1;
  bool full = (m[0] >> (15 - xx) & 1) && (m[15] >> (15 - xx) & 1), top = (m[0] >> (15 - xx) & 1) && !full;
  bool bottom = in_col && !full && !top;
  switch (kind) {
    case kPlatform: return !in_col ? 0 : full ? 0x01 : top ? (yy < 8 ? 0x21 : 0) : (yy >= 8 ? 0x31 : 0);
    case kHazard: return !in_col ? 0 : full ? 0x04 : top ? (yy < 8 ? 0x04 : 0) : (yy >= 8 ? 0x04 : 0);
    case kHazardPlatform: return !in_col ? 0 : full ? 0x05 : top ? (yy < 8 ? 0x05 : 0) : -1;
    default: return !in_col ? 0 : full ? 0x03 : top ? (yy < 8 ? 0x03 : 0) : (bottom && yy >= 8 ? 0x33 : 0);
  }
}
static void kinds_model(Mem& m) {
  uint8_t* b = m.b;
  int bad = 0, n = 0;
  char first[300] = "";
  for (int kind : {kPlatform, kHazard, kHazardPlatform, kSolid})
    for (int body = 0; body < 6; body++) {
      if (kind == kHazardPlatform && body >= 4) continue;   // (no B column for hazard-platform)
      std::string t = "kinds 1\nshape 1 m s " + std::string(kKindNames[kind]) + " 0 " + mask_hex(legacy_mask(body)) +
                      "\nstage stage01_00\nrow 1 11=1\nroom 9 1\ndefault_row 0\nend\n";
      Set s;
      char why[200] = "";
      if (!parse_kinds(t.data(), t.size(), s, why, sizeof why)) {
        if (!bad++) snprintf(first, sizeof first, "parse: %s", why);
        continue;
      }
      Pair p(m);
      for (uint32_t nb : {0u, 3u}) {
        p.map(0x11 + body, 9, 0, nb);   // (the six-block port reads 0x11 + body as that body, solid)
        uint8_t* c = m.ctx;
        for (int yy = 0; yy < 16; yy++)
          for (int xx = 0; xx < 16; xx++) {
            uint64_t x = sc::sx(48 + xx), y = sc::sx(32 + yy);
            auto run = [&](Fn f, uint64_t r3, uint64_t r4, uint64_t r5, uint64_t r6) {
              sc::prime(p.k, c, r3, r4, r5, r6);
              f(c, b);
              return (int64_t)R(c, 3);
            };
            for (int fn = 0; fn < 6; fn++) {
              uint64_t pass = fn == 2;
              Fn ref = fn == 0 ? ref_cell : fn <= 2 ? ref_floor : fn == 3 ? ref_ceil : fn == 4 ? ref_wall_l : ref_wall_r;
              Fn mine = fn == 0 ? p_cell_on : fn <= 2 ? p_floor_on : fn == 3 ? p_ceil_on : fn == 4 ? p_wl_on : p_wr_on;
              uint64_t r3 = fn == 0 ? sc::kStage : x, r4 = fn == 0 ? x : y, r5 = fn == 0 ? y : 0;
              g_table = nullptr;
              sc::set_cell(p.k, 3, 2, (0x11 + body) | 9 << 8);
              int64_t solid = run(ref, r3, r4, r5, pass);
              sc::set_cell(p.k, 3, 2, 0x11 | 9 << 8);   // (the shape at code 0x11 in room 9)
              g_table = s.find("stage01_00");
              int64_t got = run(mine, r3, r4, r5, pass);
              bool has_floor = kind != kHazard, drop = kind == kPlatform || kind == kHazardPlatform;
              int64_t want = fn == 0 ? spec_standin(kind, body, xx, yy)
                             : fn <= 2 ? ((has_floor && !(drop && pass)) ? solid : 0)
                                       : (kind == kSolid ? solid : 0);
              n++;
              if (got != want && !bad++)
                snprintf(first, sizeof first, "%s body %d nb %u fn %d at (%d,%d): got %lld, want %lld", kKindNames[kind], body,
                         nb, fn, xx, yy, (long long)got, (long long)want);
            }
          }
      }
    }
  g_table = nullptr;
  char d[400];
  snprintf(d, sizeof d, "%d checks%s%s", n, bad ? "; first: " : "", first);
  check("each kind (platform, hazard, hazard-platform, solid) answers as the spec's table says", bad == 0 && n > 0, d);
}

// The one-way kinds (kinds 4, ONE_WAY_COLLISION.md §2): each of the six bodies and the whole cell at code 0x11 in room
// 9. The cell read gives air (0); the floor probe never answers; the ceiling probe answers as the solid block does only
// for oneway-ceiling, the left wall probe (2468) only for oneway-wall-left, the right one (2720) only for
// oneway-wall-right. The solid block: the six-block port at 0x11 + body, or the stock 0x03 for the whole cell.
static const uint16_t kFull[16] = {0xFFFF, 0xFFFF, 0xFFFF, 0xFFFF, 0xFFFF, 0xFFFF, 0xFFFF, 0xFFFF,
                                   0xFFFF, 0xFFFF, 0xFFFF, 0xFFFF, 0xFFFF, 0xFFFF, 0xFFFF, 0xFFFF};
static void oneway_model(Mem& m) {
  uint8_t* b = m.b;
  int bad = 0, n = 0;
  char first[300] = "";
  for (int kind : {kWallRight, kWallLeft, kCeilingOnly})
    for (int body = 0; body < 7; body++) {
      const uint16_t* mk = body < 6 ? legacy_mask(body) : kFull;
      std::string t = "kinds 4\nshape 1 m s " + std::string(kKindNames[kind]) + " 0 " + mask_hex(mk) +
                      "\nstage stage01_00\nrow 1 11=1\nroom 9 1\ndefault_row 0\nend\n";
      Set s;
      char why[200] = "";
      if (!parse_kinds(t.data(), t.size(), s, why, sizeof why)) {
        if (!bad++) snprintf(first, sizeof first, "parse: %s", why);
        continue;
      }
      uint32_t ref_code = body < 6 ? 0x11 + body : 0x03;
      Pair p(m);
      for (uint32_t nb : {0u, 3u}) {
        p.map(ref_code, 9, 0, nb);
        uint8_t* c = m.ctx;
        for (int yy = 0; yy < 16; yy++)
          for (int xx = 0; xx < 16; xx++) {
            uint64_t x = sc::sx(48 + xx), y = sc::sx(32 + yy);
            auto run = [&](Fn f, uint64_t r3, uint64_t r4, uint64_t r5, uint64_t r6) {
              sc::prime(p.k, c, r3, r4, r5, r6);
              f(c, b);
              return (int64_t)R(c, 3);
            };
            for (int fn = 0; fn < 6; fn++) {
              uint64_t pass = fn == 2;
              Fn ref = fn == 0 ? ref_cell : fn <= 2 ? ref_floor : fn == 3 ? ref_ceil : fn == 4 ? ref_wall_l : ref_wall_r;
              Fn mine = fn == 0 ? p_cell_on : fn <= 2 ? p_floor_on : fn == 3 ? p_ceil_on : fn == 4 ? p_wl_on : p_wr_on;
              uint64_t r3 = fn == 0 ? sc::kStage : x, r4 = fn == 0 ? x : y, r5 = fn == 0 ? y : 0;
              g_table = nullptr;
              sc::set_cell(p.k, 3, 2, ref_code | 9 << 8);
              int64_t solid = run(ref, r3, r4, r5, pass);
              sc::set_cell(p.k, 3, 2, 0x11 | 9 << 8);   // (the shape at code 0x11 in room 9)
              g_table = s.find("stage01_00");
              int64_t got = run(mine, r3, r4, r5, pass);
              bool sees = (fn == 3 && kind == kCeilingOnly) || (fn == 4 && kind == kWallLeft) || (fn == 5 && kind == kWallRight);
              int64_t want = sees ? solid : 0;
              n++;
              if (got != want && !bad++)
                snprintf(first, sizeof first, "%s body %d nb %u fn %d at (%d,%d): got %lld, want %lld", kKindNames[kind], body,
                         nb, fn, xx, yy, (long long)got, (long long)want);
            }
          }
      }
    }
  g_table = nullptr;
  char d[400];
  snprintf(d, sizeof d, "%d checks%s%s", n, bad ? "; first: " : "", first);
  check("each one-way kind (wall right, wall left, ceiling; six bodies and the whole cell) answers on its one probe only",
        bad == 0 && n > 0, d);
  // the file rules: a one-way kind needs kinds 4; no pure: body; no water; a whole cell only for the one-way kinds
  struct { const char* head; const char* kind; const char* water; const char* body; bool good; const char* what; } cases[] = {
      {"kinds 1", "oneway-wall-right", "0", nullptr, false, "a one-way kind under kinds 1 is refused"},
      {"kinds 3", "oneway-ceiling", "0", nullptr, false, "... and under kinds 3"},
      {"kinds 4", "oneway-wall-left", "1", nullptr, false, "a one-way kind with water is refused"},
      {"kinds 4", "oneway-wall-left", "0", "pure:f", false, "a one-way kind made by a pure: function is refused"},
      {"kinds 4", "solid", "0", nullptr, false, "a whole-cell solid body is still refused"},
      {"kinds 4", "oneway-ceiling", "0", nullptr, true, "a whole-cell one-way ceiling under kinds 4 parses"},
      {"kinds 3", "oneway-floor", "0", nullptr, false, "a one-way floor under kinds 3 is refused"},
      {"kinds 4", "oneway-floor", "1", nullptr, false, "a one-way floor with water is refused"},
      {"kinds 4", "oneway-floor", "0", "pure:f", false, "a one-way floor made by a pure: function is refused"},
      {"kinds 4", "oneway-floor", "0", nullptr, true, "a whole-cell one-way floor under kinds 4 parses"},
  };
  for (auto& k : cases) {
    std::string t = std::string(k.head) + "\nshape 1 m s " + k.kind + " " + k.water + " " + (k.body ? k.body : mask_hex(kFull)) +
                    "\nstage stage01_00\nrow 1 11=1\nroom 9 1\ndefault_row 0\nend\n";
    Set s;
    char why[200] = "";
    bool ok = parse_kinds(t.data(), t.size(), s, why, sizeof why);
    check(k.what, ok == k.good, why);
  }
}

// The one-way floor (kinds 4, ONE_WAY_COLLISION.md §7): each of the six bodies and the whole cell at code 0x11 in room
// 9, called from the player (lr 0x82456400) and from the ground class (lr 0x82454B24). Every call answers as the same
// body does as a platform (the whole cell: as the stock 0x01), except that dropping (pass 1) answers as not dropping,
// and the ground class reads 0x03 on the body's top rows (solid ground: no drop-through starts there).
static void floor_model(Mem& m) {
  uint8_t* b = m.b;
  int bad = 0, n = 0, solid_tops = 0;
  char first[300] = "";
  for (int body = 0; body < 7; body++) {
    const uint16_t* mk = body < 6 ? legacy_mask(body) : kFull;
    auto shapes = [&](const char* head, const char* kind, Set& s) {
      std::string t = std::string(head) + "\nshape 1 m s " + kind + " 0 " + mask_hex(mk) +
                      "\nstage stage01_00\nrow 1 11=1\nroom 9 1\ndefault_row 0\nend\n";
      char why[200] = "";
      bool ok = parse_kinds(t.data(), t.size(), s, why, sizeof why);
      if (!ok && !bad++) snprintf(first, sizeof first, "parse %s body %d: %s", kind, body, why);
      return ok;
    };
    Set s, sp;
    if (!shapes("kinds 4", "oneway-floor", s) || (body < 6 && !shapes("kinds 1", "platform", sp))) continue;
    auto px = [&](int x, int y) { return y >= 0 && ((mk[y] >> (15 - x)) & 1); };
    Pair p(m);
    for (uint32_t nb : {0u, 3u}) {
      p.map(0x11, 9, 0, nb);
      uint8_t* c = m.ctx;
      for (int yy = 0; yy < 16; yy++)
        for (int xx = 0; xx < 16; xx++) {
          uint64_t x = sc::sx(48 + xx), y = sc::sx(32 + yy);
          auto run = [&](Fn f, uint64_t r3, uint64_t r4, uint64_t r5, uint64_t r6, uint32_t lr) {
            sc::prime(p.k, c, r3, r4, r5, r6);
            LR(c) = lr;
            f(c, b);
            return (int64_t)R(c, 3);
          };
          for (int fn = 0; fn < 6; fn++)
            for (uint32_t lr : {0x82456400u, kGroundClassCell}) {
              uint64_t pass = fn == 2;
              Fn mine = fn == 0 ? p_cell_on : fn <= 2 ? p_floor_on : fn == 3 ? p_ceil_on : fn == 4 ? p_wl_on : p_wr_on;
              Fn ref = body == 6 ? (fn == 0 ? ref_cell : fn <= 2 ? ref_floor : fn == 3 ? ref_ceil : fn == 4 ? ref_wall_l : ref_wall_r)
                                 : mine;
              uint64_t r3 = fn == 0 ? sc::kStage : x, r4 = fn == 0 ? x : y, r5 = fn == 0 ? y : 0;
              g_table = body == 6 ? nullptr : sp.find("stage01_00");
              sc::set_cell(p.k, 3, 2, (body == 6 ? 0x01 : 0x11) | 9 << 8);
              int64_t want = run(ref, r3, r4, r5, 0, lr);   // (the platform, never dropping)
              const bool top = px(xx, yy) && !px(xx, yy - 1);
              if (fn == 0 && lr == kGroundClassCell && top) want = 0x03, solid_tops++;
              sc::set_cell(p.k, 3, 2, 0x11 | 9 << 8);
              g_table = s.find("stage01_00");
              int64_t got = run(mine, r3, r4, r5, pass, lr);
              n++;
              if (got != want && !bad++)
                snprintf(first, sizeof first, "body %d nb %u fn %d lr %08X at (%d,%d): got %lld, want %lld", body, nb, fn,
                         lr, xx, yy, (long long)got, (long long)want);
            }
        }
    }
  }
  g_table = nullptr;
  char d[400];
  snprintf(d, sizeof d, "%d checks, %d top-row ground reads%s%s", n, solid_tops, bad ? "; first: " : "", first);
  check("the one-way floor (six bodies and the whole cell) answers as a platform that is never dropped through; the "
        "ground class reads 0x03 on its top rows",
        bad == 0 && n > 0 && solid_tops > 0, d);
}

// One-way walls on the player's walk (collshapes.h walk_wall_blocks, features.h oneway_walk_check; the 2026-12-03
// re-run): a 3-cell wall at column 4 (x 64-79, rows 1-3), a body 16 px wide (edges -8 / +8) and 41 rows tall (rows
// 23 .. 63) walked 1 px a step with the game's lookahead 0 (sub_824571B0: f1 = the next x, f3 = 0.0), as the walk
// asks the check. The wall stops the edge at its entry face one way, lets it through the other way, and lets a body
// that came in from the open side turn and leave the way it came.
static void wall_walk_model(Mem& m) {
  uint8_t* b = m.b;
  int bad = 0, n = 0;
  char first[300] = "";
  for (int kind : {kWallRight, kWallLeft}) {
    std::string t = "kinds 4\nshape 1 m s " + std::string(kKindNames[kind]) + " 0 " + mask_hex(kFull) +
                    "\nstage stage01_00\nrow 1 11=1\nroom 9 1\ndefault_row 0\nend\n";
    Set s;
    char why[200] = "";
    if (!parse_kinds(t.data(), t.size(), s, why, sizeof why)) {
      if (!bad++) snprintf(first, sizeof first, "parse: %s", why);
      continue;
    }
    Pair p(m);
    p.map(0x00, 9, 0, 0);
    for (uint32_t cy = 1; cy <= 3; cy++) sc::set_cell(p.k, 4, cy, 0x11 | 9 << 8);
    const Table* tb = s.find("stage01_00");
    auto walk = [&](double x, double to) {
      const bool right = to > x;
      while (right ? x < to : x > to) {
        const double nx = x + (right ? 1.0 : -1.0);
        const int64_t X = (int64_t)std::floor(nx + (right ? 8.0 : -8.0));
        int64_t bx = 0, by = 0;
        if (walk_wall_blocks(tb, b, sc::kStage, X, X, 23, 63, right, &bx, &by)) break;
        x = nx;
      }
      return x;
    };
    struct Case { double a, b, c, want; const char* what; };
    const Case right_cases[] = {{10, 120, 120, 55, "going right: the edge stops at the wall's left face (x 55, edge 63)"},
                                {120, 10, 10, 10, "going left: walks through"},
                                {120, 70, 120, 120, "came in going left, turns: leaves to the right"},
                                {120, 50, 120, 55, "passed through going left, turns: stopped at the face again"}};
    const Case left_cases[] = {{120, 10, 10, 88, "going left: the edge stops at the wall's right face (x 88, edge 80)"},
                               {10, 120, 120, 120, "going right: walks through"},
                               {10, 85, 10, 10, "came in going right, turns: leaves to the left"},
                               {10, 100, 10, 88, "passed through going right, turns: stopped at the face again"}};
    for (const Case& k : kind == kWallRight ? right_cases : left_cases) {
      double got = walk(walk(k.a, k.b), k.c);
      n++;
      if (got != k.want && !bad++)
        snprintf(first, sizeof first, "%s: %s: stopped at %.0f, want %.0f", kKindNames[kind], k.what, got, k.want);
    }
    int64_t bx, by;   // (a lookahead caller: f3 = 6 from x 50 going right reaches the face; rows outside the wall don't)
    n += 3;
    if ((!walk_wall_blocks(tb, b, sc::kStage, 50 + 8, 50 + 8 + 6, 23, 63, true, &bx, &by)) != (kind != kWallRight) ||
        walk_wall_blocks(tb, b, sc::kStage, 58, 64, 70, 90, true, &bx, &by) ||
        walk_wall_blocks(nullptr, b, sc::kStage, 63, 64, 23, 63, true, &bx, &by))
      if (!bad++) snprintf(first, sizeof first, "%s: the lookahead / rows / no-table cases", kKindNames[kind]);
  }
  char d[400];
  snprintf(d, sizeof d, "%d checks%s%s", n, bad ? "; first: " : "", first);
  check("one-way walls on the 1-px walk: stopped at the entry face one way only; a body inside leaves the way it came",
        bad == 0 && n == 14, d);
}

// The player-only kind (kinds 4, ONE_WAY_COLLISION.md §5): every one-way floor code it may stand for x every in-cell
// point x the six calls, called from the player's code (lr 0x82456400) the answers equal the game's for that stock code,
// from the enemy code (lr 0x82244090) the game's for air; then the file rules.
static void player_model(Mem& m) {
  uint8_t* b = m.b;
  int bad = 0, n = 0, codes = 0;
  char first[300] = "";
  for (uint32_t code = 1; code < 256; code++) {
    if (!alias_code_ok(code)) continue;
    codes++;
    char hx[8];
    snprintf(hx, sizeof hx, "%02x", code);
    std::string t = "kinds 4\nshape 1 m s player-only 0 alias:" + std::string(hx) +
                    "\nstage stage01_00\nrow 1 11=1\nroom 9 1\ndefault_row 0\nend\n";
    Set s;
    char why[200] = "";
    if (!parse_kinds(t.data(), t.size(), s, why, sizeof why)) {
      if (!bad++) snprintf(first, sizeof first, "parse 0x%02X: %s", code, why);
      continue;
    }
    Pair p(m);
    for (uint32_t nb : {0u, 3u}) {
      p.map(code, 9, 0, nb);
      uint8_t* c = m.ctx;
      for (int yy = 0; yy < 16; yy++)
        for (int xx = 0; xx < 16; xx++) {
          uint64_t x = sc::sx(48 + xx), y = sc::sx(32 + yy);
          auto run = [&](Fn f, uint64_t r3, uint64_t r4, uint64_t r5, uint64_t r6, uint32_t lr) {
            sc::prime(p.k, c, r3, r4, r5, r6);
            LR(c) = lr;
            f(c, b);
            return (int64_t)R(c, 3);
          };
          for (int fn = 0; fn < 7; fn++) {
            uint64_t pass = fn == 2, slopes = fn == 6;
            Fn ref = fn == 0 ? ref_cell : fn <= 2 ? ref_floor : fn == 3 ? ref_ceil : fn == 4 ? ref_wall_l : ref_wall_r;
            Fn mine = fn == 0 ? p_cell_on : fn <= 2 ? p_floor_on : fn == 3 ? p_ceil_on : fn == 4 ? p_wl_on : p_wr_on;
            uint64_t r3 = fn == 0 ? sc::kStage : x, r4 = fn == 0 ? x : y, r5 = fn == 0 ? y : 0;
            for (uint32_t lr : {0x82456400u, 0x82244090u}) {
              bool enemy = lr == 0x82244090u;
              g_table = nullptr;
              sc::set_cell(p.k, 3, 2, (enemy ? 0x00 : code) | 9 << 8);
              int64_t want = run(ref, r3, r4, r5, pass | slopes, lr);
              sc::set_cell(p.k, 3, 2, 0x11 | 9 << 8);   // (the shape at code 0x11 in room 9)
              g_table = s.find("stage01_00");
              int64_t got = run(mine, r3, r4, r5, pass | slopes, lr);
              n++;
              if (got != want && !bad++)
                snprintf(first, sizeof first, "0x%02X nb %u fn %d %s at (%d,%d): got %lld, want %lld", code, nb, fn,
                         enemy ? "enemy" : "player", xx, yy, (long long)got, (long long)want);
            }
          }
        }
    }
  }
  g_table = nullptr;
  char d[400];
  snprintf(d, sizeof d, "%d codes, %d checks%s%s", codes, n, bad ? "; first: " : "", first);
  check("player-only (each one-way floor code): the player's calls answer as that code, the enemy code's as air",
        bad == 0 && codes == 30 && n > 0, d);
  check("the enemy code range: the enemy collide 82244090 and the zombie 8236ED24 in, the player 82456400 and the stage "
        "code 823C2DE4 out", enemy_caller(0x82244090) && enemy_caller(0x8236ED24) && enemy_caller(0x8225B178) &&
        !enemy_caller(0x82456400) && !enemy_caller(0x823C2DE4) && !enemy_caller(0x88412345), "");
  struct { const char* head; const char* water; const char* body; bool good; const char* what; } cases[] = {
      {"kinds 3", "0", "alias:41", false, "player-only under kinds 3 is refused"},
      {"kinds 4", "1", "alias:49", false, "player-only with water 1 is refused (the code carries it)"},
      {"kinds 4", "0", "alias:03", false, "player-only standing for a solid code is refused"},
      {"kinds 4", "0", "alias:43", false, "... and for a slope with the wall bit"},
      {"kinds 4", "0", "alias:51", false, "... and for a 45° piece with an offset"},
      {"kinds 4", "0", "alias:91", false, "... and for an odd 2-cell offset"},
      {"kinds 4", "0", "alias:4", false, "alias: takes 2 hex digits"},
      {"kinds 4", "0", nullptr, false, "player-only with a mask is refused"},
      {"kinds 4", "0", "alias:f5", true, "player-only standing for a 4-cell piece parses"},
  };
  for (auto& k : cases) {
    std::string t = std::string(k.head) + "\nshape 1 m s player-only " + k.water + " " + (k.body ? k.body : mask_hex(kFull)) +
                    "\nstage stage01_00\nrow 1 11=1\nroom 9 1\ndefault_row 0\nend\n";
    Set s;
    char why[200] = "";
    bool ok = parse_kinds(t.data(), t.size(), s, why, sizeof why);
    check(k.what, ok == k.good, why);
  }
  {
    std::string t = "kinds 4\nshape 1 m s solid 0 alias:41\n";
    Set s;
    char why[200] = "";
    check("alias: on another kind is refused", !parse_kinds(t.data(), t.size(), s, why, sizeof why), why);
  }
}

// One-way stairs with nothing under them (collshapes.h stair_support, ONE_WAY_COLLISION.md §6-§7): every one-way floor
// slope at (3,2) over an empty (3,3), with a floor (0x03) or air at (3,4) under that; the floor probe at every point of
// (3,3), pass 0/1. With Extended collision on, the call (pass 0) anywhere in (3,3) but its last row over a floor
// answers as the game does with 0x03 under the slope (the stock stages' fill); every other point answers as the game
// does over the empty cell. As a player-only shape: the player the same, the enemy code always as over air (it reads
// the piece as air). Ext off: unchanged. A stock slope in a stage of the same start that published no table (a stock
// stage, or a level that never opted in: release review 2026-12-04, MAJOR 3): every point as over air, the stock answer. The cell read gives the ground class (lr 82454B24) 0x01 at those same points
// (one-way ground) and every other caller (the walk check's column 82455F74, the enemy collide) the cell's own 0x00.
static void stair_model(Mem& m) {
  uint8_t* b = m.b;
  int bad = 0, n = 0, codes = 0, held = 0, ground = 0, unopted = 0;
  char first[300] = "";
  for (uint32_t code = 1; code < 256; code++) {
    if (!alias_code_ok(code) || !(code & 0xC0)) continue;
    codes++;
    char hx[8];
    snprintf(hx, sizeof hx, "%02x", code);
    std::string t = "kinds 4\nshape 1 m s player-only 0 alias:" + std::string(hx) +
                    "\nstage stage01_00\nrow 1 11=1\nroom 9 1\ndefault_row 0\nend\n";
    Set s;
    char why[200] = "";
    if (!parse_kinds(t.data(), t.size(), s, why, sizeof why)) {
      if (!bad++) snprintf(first, sizeof first, "parse 0x%02X: %s", code, why);
      continue;
    }
    Pair p(m);
    p.map(code, 9, 0, 0);
    uint8_t* c = m.ctx;
    auto run = [&](Fn f, uint64_t x, uint64_t y, uint64_t pass, uint32_t lr) {
      sc::prime(p.k, c, x, y, 0, pass);
      LR(c) = lr;
      f(c, b);
      return (int64_t)R(c, 3);
    };
    for (uint32_t below : {0x03u, 0x00u}) {
      sc::set_cell(p.k, 3, 4, below | 9 << 8);
      for (int yy = 0; yy < 16; yy++)
        for (int xx = 0; xx < 16; xx++) {
          const bool spot = yy < 15 || !below;   // (a support point, pass aside: not the feet row over a floor)
          uint64_t x = sc::sx(48 + xx), y = sc::sx(48 + yy);
          for (uint64_t pass : {0ull, 1ull})
            for (int shape = 0; shape < 3; shape++)   // (0 stock, opted-in stage; 1 player-only; 2 stock, no table)
              for (uint32_t lr : {0x82456400u, 0x82244090u}) {
                const bool enemy = lr == 0x82244090u, lifts = !pass && spot && !(shape == 1 && enemy) && shape != 2;
                g_table = nullptr;
                sc::set_cell(p.k, 3, 2, (shape == 1 && enemy ? 0 : code) | 9 << 8);
                sc::set_cell(p.k, 3, 3, (lifts ? 0x03 : 0x00) | 9 << 8);
                int64_t want = run(sub_823C2D80, x, y, pass, lr);
                sc::set_cell(p.k, 3, 3, 0x00 | 9 << 8);
                int64_t off = run(sub_823C2D80, x, y, pass, lr);
                int64_t got_off = run(p_floor_off, x, y, pass, lr);
                sc::set_cell(p.k, 3, 2, (shape == 1 ? 0x11 : code) | 9 << 8);
                g_table = shape == 2 ? s.find("stage02_00") : s.find("stage01_00");   // (stage02_00: none published)
                if (shape == 2 && g_table) bad++;
                int64_t got = run(p_floor_on, x, y, pass, lr);
                n++;
                held += lifts && got < 0;
                unopted += shape == 2;
                if ((got != want || (shape != 1 && got_off != off)) && !bad++)
                  snprintf(first, sizeof first, "0x%02X %s %s pass %d below %02X at (%d,%d): got %lld (ext off %lld), want %lld (%lld)",
                           code, shape == 1 ? "shape" : shape ? "stock no table" : "stock", enemy ? "enemy" : "player",
                           (int)pass, below, xx, yy,
                           (long long)got, (long long)got_off, (long long)want, (long long)off);
              }
          // the cell read of (3,3): 0x01 for the ground class at a support point, else the cell's own 0x00
          for (int shape = 0; shape < 3; shape++)
            for (uint32_t lr : {kGroundClassCell, 0x82455F74u, 0x82244090u}) {
              sc::set_cell(p.k, 3, 2, (shape == 1 ? 0x11 : code) | 9 << 8);
              g_table = shape == 2 ? s.find("stage02_00") : s.find("stage01_00");
              sc::prime(p.k, c, sc::kStage, x, y, 0);
              LR(c) = lr;
              p_cell_on(c, b);
              const int64_t got = (int64_t)R(c, 3);
              const int64_t want = lr == kGroundClassCell && spot && shape != 2 ? 0x01 : 0x00;
              n++;
              ground += want == 0x01 && got == 0x01;
              if (got != want && !bad++)
                snprintf(first, sizeof first, "0x%02X %s cell read lr %08X below %02X at (%d,%d): got %lld, want %lld", code,
                         shape == 1 ? "shape" : shape ? "stock no table" : "stock", lr, below, xx, yy, (long long)got, (long long)want);
            }
        }
    }
  }
  g_table = nullptr;
  char d[400];
  snprintf(d, sizeof d, "%d codes, %d checks, %d lifted, %d ground reads, %d in a stage without a table%s%s", codes, n,
           held, ground, unopted, bad ? "; first: " : "", first);
  check("one-way stairs over an empty cell: every row but the feet row over a floor answers as over the stock 0x03 "
        "fill (the ground class reads 0x01 there), the rest as over air; the enemy code over a player-only piece as air; "
        "a stage of the same start without a table (never opted in) as stock",
        bad == 0 && codes == 28 && n > 0 && held > 0 && ground > 0 && unopted > 0, d);
}

// The shared vector file (kinds.py's tables; test_collshapes.py writes it as lines "<kind> <water> <mask> mode=.. top=..
// bottom=.. left=.. right=.. standin=..", 512 hex digits each)
// (v2: collision_shape_vectors_v2.json, sample free-height bodies, COLLISION_SHAPES.md §7)
static void vectors(const char* path, bool v2 = false) {
  std::string s = read_text(path);
  const char* file = v2 ? "collision_shape_vectors_v2.json" : "collision_shape_vectors.json";
  if (s.empty()) {
    char d[200];
    snprintf(d, sizeof d, "the shared vector file (%s) was given", file);
    return check(d, false, path ? path : "(none)");
  }
  int n = 0, bad = 0;
  char first[300] = "";
  size_t pos = 0;
  while (pos < s.size()) {
    size_t e = s.find('\n', pos);
    std::string ln = s.substr(pos, (e == std::string::npos ? s.size() : e) - pos);
    pos = e == std::string::npos ? s.size() : e + 1;
    if (ln.empty()) continue;
    std::vector<std::string_view> w = kf::split(ln);
    if (w.size() != 9) { bad++; continue; }
    int kind = -1;
    for (int k = 0; k < kKinds; k++)
      if (w[0] == kKindNames[k]) kind = k;
    uint16_t mk[16];
    for (int y = 0; y < 16; y++) mk[y] = (uint16_t)strtoul(std::string(w[2].substr(y * 4, 4)).c_str(), nullptr, 16);
    Shape sh;
    char why[120];
    n++;
    if (!build_shape(sh, mk, kind, w[1] == "1", why, sizeof why)) {
      if (!bad++) snprintf(first, sizeof first, "%s %s: refused (%s)", std::string(w[0]).c_str(), std::string(w[2]).c_str(), why);
      continue;
    }
    const uint8_t* tabs[6] = {sh.mode, sh.top, sh.bottom, sh.left, sh.right, sh.standin};
    const char* names[6] = {"mode=", "top=", "bottom=", "left=", "right=", "standin="};
    for (int t = 0; t < 6; t++) {
      std::string_view f = w[3 + t];
      size_t nl = strlen(names[t]);
      bool okf = f.size() == nl + 512 && f.substr(0, nl) == names[t];
      for (int i = 0; okf && i < 256; i++) okf = (uint8_t)strtoul(std::string(f.substr(nl + 2 * i, 2)).c_str(), nullptr, 16) == tabs[t][i];
      if (!okf && !bad++) snprintf(first, sizeof first, "%s water %s mask %s: table %s differs", std::string(w[0]).c_str(),
                                   std::string(w[1]).c_str(), std::string(w[2]).c_str(), names[t]);
    }
  }
  char d[400];
  snprintf(d, sizeof d, "%d vectors%s%s", n, bad ? "; first: " : "", first);
  char what[200];
  snprintf(what, sizeof what, "the proxy's shape tables equal kinds.py's byte for byte (%s)", file);
  check(what, bad == 0 && n >= (v2 ? 200 : 40), d);
}

// The proxy's body rules and the file parser's refusals
static void parser(const char* loader_file) {
  char why[300];
  Set s;
  auto refuses = [&](const std::string& t, const char* expect, const char* what) {
    bool ok = parse_kinds(t.data(), t.size(), s, why, sizeof why);
    char d[400];
    snprintf(d, sizeof d, "%s", why);
    check(what, !ok && strstr(why, expect) != nullptr && s.stages.empty() && s.shapes.empty(), d);
  };
  std::string six = six_shapes(), st = "stage stage01_00\n", tail = "default_row 1\nend\n";
  std::string good = six + st + "row 1 11=1\n" + tail;
  bool ok = parse_kinds(good.data(), good.size(), s, why, sizeof why);
  check("a good file parses", ok && s.shapes.size() == 6 && s.stages.size() == 1 && s.find("stage01_00") &&
        s.find("stage01_00")->nshapes == 1 && !strcmp(s.find("stage01_00")->mods, "collision-shapes"), why);
  std::string crlf;
  for (char ch : good) crlf += ch == '\n' ? std::string("\r\n") : std::string(1, ch);
  check("CRLF lines parse too", parse_kinds(crlf.data(), crlf.size(), s, why, sizeof why), why);
  refuses("kinds 5\n", "kinds 4","refused: another version");   // (4: the one-way kinds)
  refuses("kinds 2\nshape 1 m a solid 0 pure:fn\n", "needs \"kinds 3\"", "refused: a pure: shape in a kinds 2 file");
  {   // kinds 3 (cell_height, WASM_LOADTIME_COMPILE.md §17): a pure: shape stays unbuilt until fill_pure
    const char* k3 = "kinds 3\nshape 1 m a solid 0 pure:fn\nstage S\nrow 1 11=1\ndefault_row 1\nend\n";
    bool ok = parse_kinds(k3, strlen(k3), s, why, sizeof why);
    check("kinds 3: a pure: shape parses, recorded for fill_pure",
          ok && s.pure.size() == 1 && s.pure[0].shape == 0 && s.pure[0].pure == "fn" && s.pure[0].id == "a", why);
    int n = fill_pure(s, [](const char*, const char*, int* t) -> const char* {
      for (int x = 0; x < 16; x++) t[x] = 8;
      return nullptr;
    }, [](const char*) {});
    const Shape* b = shape_at(s.find("S"), 0x11, 0);
    check("kinds 3: fill_pure builds the body (rows 8-15)", n == 1 && b && b->mode[8 * 16] && !b->mode[7 * 16], "");
  }
  // v2 (free heights, COLLISION_SHAPES.md §7.2): "kinds 2" parses; a floor from row 5 is seen as B, one from row 3 as F
  uint16_t f5[16], f3[16], far6[16], two[16], mix[16];
  for (int y = 0; y < 16; y++)
    f5[y] = y >= 5 ? 0xFFFF : 0, f3[y] = y >= 3 ? 0xFFFF : 0, far6[y] = y >= 6 && y < 10 ? 0xFFFF : 0,
    two[y] = y < 4 || y >= 12 ? 0xFFFF : 0, mix[y] = (y >= 4 ? 0xFF00 : 0) | (y >= 5 ? 0x00FF : 0);
  std::string v2 = "kinds 2\nshape 1 m f5 solid 0 " + mask_hex(f5) + "\nshape 2 m f3 platform 1 " + mask_hex(f3) + "\n" + st +
                   "row 1 11=1 12=2\n" + tail;
  why[0] = 0;
  ok = parse_kinds(v2.data(), v2.size(), s, why, sizeof why);
  const Table* tv = ok ? s.find("stage01_00") : nullptr;
  // (K10-G2: the stand-in is air above the body's top and ground-capable from it: row 5 floor 0x00 to row 4, 0x33
  // from row 5; row 3 water platform 0x08 to row 2, 0x09 from row 3)
  check("kinds 2 with v2 bodies parses (row 5 floor seen B, row 3 floor seen F; stand-ins follow the top)",
        tv && tv->nshapes == 2 && s.shapes[0].standin[at(3, 4)] == 0x00 && s.shapes[0].standin[at(3, 5)] == 0x33 &&
        s.shapes[0].standin[at(3, 7)] == 0x33 && s.shapes[0].standin[at(3, 8)] == 0x33 && s.shapes[0].top[at(3, 9)] == 5 &&
        s.shapes[1].standin[at(3, 2)] == 0x08 && s.shapes[1].standin[at(3, 3)] == 0x09 && s.shapes[1].top[at(0, 15)] == 3, why);
  std::string v2b = "kinds 2\nshape 1 m two solid 0 " + mask_hex(two) + "\nshape 2 m mix solid 0 " + mask_hex(mix) + "\n" + st +
                    "row 1 11=1 12=2\n" + tail;
  check("v2: two runs in one column and different free tops either side of column 8 parse",
        parse_kinds(v2b.data(), v2b.size(), s, why, sizeof why), why);
  refuses("kinds 2\nshape 1 m a solid 0 " + mask_hex(far6) + "\n", "more than 4 rows", "refused: a v2 column seen empty by halves (rows 6-9)");
  refuses(six + st + "row 1 11=1\n" + tail + "shape 7 m x solid 0 " + mask_hex(legacy_mask(0)) + "\n", "before the stages", "refused: a shape after a stage");
  refuses("kinds 1\nshape 2 m a solid 0 " + mask_hex(legacy_mask(0)) + "\n", "1, 2", "refused: shape numbers not in order");
  refuses("kinds 1\nshape 1 m a slope 0 " + mask_hex(legacy_mask(0)) + "\n", "unknown kind", "refused: an unknown kind");
  refuses("kinds 1\nshape 1 m a walls 0 " + mask_hex(legacy_mask(0)) + "\n", "v1b", "refused: kind walls (v1b)");
  refuses("kinds 1\nshape 1 m Bad solid 0 " + mask_hex(legacy_mask(0)) + "\n", "shape id", "refused: a bad shape id");
  refuses("kinds 1\nshape 1 m a solid 0 ff00\n", "64 hex", "refused: a short mask");
  refuses("kinds 1\nshape 1 m a solid 2 " + mask_hex(legacy_mask(0)) + "\n", "water", "refused: water 2");
  uint16_t zero[16] = {}, full[16], ramp[16], cols[16], hb[16];
  for (int y = 0; y < 16; y++) full[y] = 0xFFFF, ramp[y] = (uint16_t)(0xFFFF >> y), cols[y] = 0xF000, hb[y] = y >= 8 ? 0xFFFF : 0;
  refuses("kinds 1\nshape 1 m a solid 0 " + mask_hex(zero) + "\n", "empty", "refused: an empty body");
  refuses("kinds 1\nshape 1 m a solid 0 " + mask_hex(full) + "\n", "whole cell", "refused: the whole cell");
  refuses("kinds 1\nshape 1 m a solid 0 " + mask_hex(ramp) + "\n", "column", "refused: a free-height column (v2)");
  refuses("kinds 1\nshape 1 m a solid 0 " + mask_hex(cols) + "\n", "differ", "refused: 4-px columns (v1b)");
  refuses("kinds 1\nshape 1 m a hazard 1 " + mask_hex(legacy_mask(0)) + "\n", "water only", "refused: water with a hazard kind");
  refuses("kinds 1\nshape 1 m a hazard-platform 0 " + mask_hex(hb) + "\n", "hazard-platform", "refused: a hazard-platform B column");
  refuses(six + st + "row 1 21=1\n" + tail, "0x10-0x1F", "refused: a code outside 0x10-0x1F");
  refuses(six + st + "row 1 03=1\n" + tail, "0x10-0x1F", "refused: a stock code as a shape");
  refuses(six + st + "row 1 11=1 11=2\n" + tail, "twice", "refused: a code twice in a row");
  refuses(six + st + "row 1 11=9\n" + tail, "does not define", "refused: an undefined shape");
  refuses(six + st + "row 2 11=1\n" + tail, "1, 2", "refused: rows not in order");
  refuses(six + st + "row 1 11=1\nroom 3 1\nroom 3 1\n" + tail, "twice", "refused: a room twice");
  refuses(six + st + "row 1 11=1\nroom 3 2\n" + tail, "row the stage does not have", "refused: a room on a missing row");
  refuses(six + st + "row 1 11=1\ndefault_row 2\nend\n", "row the stage does not have", "refused: default_row on a missing row");
  refuses(six + st + "row 1 11=1\nend\n", "default_row", "refused: no default_row");
  refuses(six + st + "row 1 11=1\ndefault_row 1\n", "no end", "refused: no end");
  refuses(six + st + "row 1 11=1\n" + tail + st + "row 1 11=1\n" + tail, "twice", "refused: a stage twice");
  refuses(six + "stage bad-name\n", "stage name", "refused: a bad stage name");
  refuses(six, "no stage tables", "refused: shapes without a stage table");
  refuses(six + "row 1 11=1\n", "outside a stage", "refused: a row outside a stage");
  refuses(six + st + "bogus\n", "unknown line", "refused: an unknown line");
  // more than 255 shapes in one stage: 256 shapes, 16 rows of 16
  std::string many = "kinds 1\n";
  for (int i = 1; i <= 256; i++) many += "shape " + std::to_string(i) + " m s" + std::to_string(i) + " solid 0 " + mask_hex(legacy_mask(i % 6)) + "\n";
  many += st;
  for (int r = 0; r < 16; r++) {
    many += "row " + std::to_string(r + 1);
    for (int c = 0; c < 16; c++) {
      char f[16];
      snprintf(f, sizeof f, " %02x=%d", 0x10 + c, r * 16 + c + 1);
      many += f;
    }
    many += "\n";
  }
  refuses(many + tail, "255 shapes", "refused: more than 255 shapes in one stage");
  // the default row before the room lines: the same table
  std::string a = six + st + "row 1 11=1\nrow 2 12=2\nroom 4 2\ndefault_row 1\nend\n", b = six + st + "row 1 11=1\nrow 2 12=2\ndefault_row 1\nroom 4 2\nend\n";
  Set sa, sb;
  why[0] = 0;
  ok = parse_kinds(a.data(), a.size(), sa, why, sizeof why) && parse_kinds(b.data(), b.size(), sb, why, sizeof why);
  const Table *ta = ok ? sa.find("stage01_00") : nullptr, *tb = ok ? sb.find("stage01_00") : nullptr;
  check("default_row before or after the room lines: the same rooms", ta && tb && !memcmp(ta->room_row, tb->room_row, 512) &&
        ta->room_row[4] == 2 && ta->room_row[5] == 1, why);
  // the file kinds.py writes (test_collshapes.py makes it with kinds.files_text)
  why[0] = 0;
  std::string lf = read_text(loader_file);
  ok = !lf.empty() && parse_kinds(lf.data(), lf.size(), s, why, sizeof why);
  const Table* t1 = ok ? s.find("stage01_00") : nullptr;
  const Table* t2 = ok ? s.find("stage02_00") : nullptr;
  check("kinds.py's own collision_shapes.txt parses (two stages, rooms, a default row)",
        t1 && t2 && t1->nshapes == 2 && t2->nshapes == 6 && t1->room_row[3] == 1 && t1->room_row[9] == 0 &&
        t1->shapes[t1->slot[t1->room_row[3]][0x11]] && t1->shapes[t1->slot[t1->room_row[3]][0x11]]->kind == kPlatform &&
        t2->shapes[t2->slot[t2->room_row[200]][0x16]] && t2->shapes[t2->slot[t2->room_row[200]][0x16]]->water == 0, why);
}

// ---- the jump
static int ret2() { return 2; }
static void jump() {
  uint8_t* p = (uint8_t*)VirtualAlloc(nullptr, 0x2000, MEM_RESERVE | MEM_COMMIT, PAGE_EXECUTE_READWRITE);
  static const uint8_t f1[16] = {0xB8, 1, 0, 0, 0, 0xC3, 0x90, 0x90, 0x90, 0x90, 0x90, 0x90, 0x90, 0x90, 0x90, 0x90};
  memcpy(p, f1, 16);
  memcpy(p + 64, f1, 16);
  memcpy(p + 0xFFA, f1, 16);   // (an entry across the page boundary)
  DWORD t;
  VirtualProtect(p, 0x1000, PAGE_EXECUTE_READ, &t);   // (as code pages are)
  VirtualProtect(p + 0x1000, 0x1000, PAGE_EXECUTE_READ, &t);   // (set on its own)
  int before = ((int (*)())p)();
  void* at[3] = {p, p + 64, p + 0xFFA};
  void* to[3] = {(void*)&ret2, (void*)&ret2, (void*)&ret2};
  int spans = -1, unrestored = -1;
  bool ok = patch_entries(at, to, 3, &spans, &unrestored) && unrestored == 0;
  int after = ((int (*)())p)(), after2 = ((int (*)())(p + 64))(), after3 = ((int (*)())(p + 0xFFA))();
  MEMORY_BASIC_INFORMATION m1{}, m2{};
  VirtualQuery(p, &m1, sizeof m1);
  VirtualQuery(p + 0x1000, &m2, sizeof m2);
  char d[160];
  snprintf(d, sizeof d, "before %d, after %d / %d / %d, %d spanning, protection %lX / %lX", before, after, after2, after3, spans,
           m1.Protect, m2.Protect);
  check("the 14-byte jump reaches the port; both pages keep their protection (one entry spans them)",
        ok && before == 1 && after == 2 && after2 == 2 && after3 == 2 && spans == 1 && m1.Protect == PAGE_EXECUTE_READ &&
        m2.Protect == PAGE_EXECUTE_READ, d);
  VirtualFree(p, 0, MEM_RELEASE);
}

int main(int argc, char** argv) {
  if (argc < 2) {
    printf("usage: test_collshapes <default_image.bin> [vectors.txt] [collision_shapes.txt] [vectors_v2.txt]\n");
    return 2;
  }
  g_call.findobj = sub_823C3F30;
  g_call.circ = sub_823C44D0;
  g_call.quad = sub_823C4708;
  collshapes_ref::g_call = {sub_823C3F30, sub_823C44D0, sub_823C4708};
  Set legacy;   // (ext on below: the six in every room, as a kind file with one default row runs them)
  legacy_kinds(legacy);
  char why[512];
  uint64_t n = 0;
  auto t0 = std::chrono::steady_clock::now();
  int objs = 0;
  bool ok = selfcheck(kOrig, why, sizeof why, &n, false, false, &objs);
  double ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
  char d[700];
  snprintf(d, sizeof d, "%llu comparisons in %.0f ms, %d of them on collision objects%s%s", (unsigned long long)n, ms, objs,
           ok ? "" : "; ", why);
  check("boot self-check: every port equals the game's function (stock codes; the object pass without the image)", ok && objs > 0, d);
  g_table = six_table(legacy);
  ok = selfcheck(kOrig, why, sizeof why, &n, true);
  snprintf(d, sizeof d, "%llu comparisons%s%s", (unsigned long long)n, ok ? "" : "; ", why);
  check("with the extension on, every other code still equals the game", ok, d);
  // a wrong port must be caught: the check run with a deliberately broken original (the floor probe as the ceiling's)
  Originals broken = kOrig;
  broken.ceil = sub_823C2D80;
  ok = selfcheck(broken, why, sizeof why, &n, false);
  check("the self-check catches a difference (and says where)", !ok && strstr(why, "ceiling") != nullptr, why);
  // faults during the check turn the feature off instead of crashing: one in the game's code (an original that
  // writes to address 0), one inside port code (the object lookup answering an object at an unmapped address, which
  // the floor port then reads: code inlined into the check)
  auto boom = [](void*, uint8_t*) { *(volatile int*)nullptr = 1; };
  Originals faulty = kOrig;
  faulty.wall_r = boom;
  ok = selfcheck(faulty, why, sizeof why, &n, false);
  check("a fault in the game's code during the check: caught, the check fails", !ok && strstr(why, "fault") != nullptr, why);
  auto bogus = [](void* c, uint8_t*) { R(c, 3) = 0x30000000; };   // (no page there in the scratch memory)
  g_call.findobj = bogus;
  ok = selfcheck(kOrig, why, sizeof why, &n, false);
  check("a fault in port code during the check: caught, the check fails", !ok && strstr(why, "fault") != nullptr, why);
  g_call.findobj = sub_823C3F30;
  Mem m(argv[1]);
  check("the game's image loads into the scratch memory", m.ok);
  if (m.ok) {
    int bad = 0, words = 0;
    for (const sc::ImageWords& iw : sc::kImageWords)
      for (uint32_t i = 0; i < iw.n; i++, words++) bad += L32(m.b, iw.at + 4 * i) != iw.w[i];
    snprintf(d, sizeof d, "%d words, %d differ", words, bad);
    check("the boot object pass's image words equal the game's image", bad == 0, d);
    objects(m, false);
    g_table = six_table(legacy);
    objects(m, true);
    model(m);
    golden(m);
    rooms_and_codes(m);
    kinds_model(m);
    oneway_model(m);
    floor_model(m);
    wall_walk_model(m);
    player_model(m);
    stair_model(m);
  }
  g_table = nullptr;
  vectors(argc > 2 ? argv[2] : nullptr);
  vectors(argc > 4 ? argv[4] : nullptr, true);
  parser(argc > 3 ? argv[3] : nullptr);
  jump();
  printf("%d passed, %d failed\n", g_pass, g_fail);
  return g_fail ? 1 : 0;
}
