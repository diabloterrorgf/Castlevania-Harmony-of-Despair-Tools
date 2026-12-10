// Offline test of Dracula copies' 2nd-form pick and 3rd-form brain slide (tools/hodproxy/drapick.h;
// T-proxy-dra2-pick, T-proxy-dra3-brain-slide) on fake guest memory:
//   - band(): the stock bands (200 < x < 450, |x - 320| < 32) and the same bands moved with the room's centre;
//   - pick_raw(): every roll of every table, as 822808F8 maps them (x1dr00.md), the rolls and rays asked only where the
//     game makes them;
//   - keep(): the history shift, the raw pick kept, the no-repeat rule for 3 and 6 (and none for 1, 4, 5);
//   - pick_ran() / pick_redo() / pick_undo();
//   - brain_plan() / brain_run(): only when the copy's decision differs; the slide's state from R < L, the timer, the
//     sub-state from the distance to the +0x60 point;
//   - lastband.h (Menace copies' edge bands, T-proxy-menace-edge-bands): band() as 822A67D0 sets +0xF4E8, the copy's
//     and the game's edges, differs();
//   - a source check of hodproxy.cpp: the game's functions it calls and the offline gate;
//   - the install path: kDraForms and the forms' room tables read from hodproxy.cpp, run through drapk::form_hooked.
// Build: build_drapick.cmd; run from tools\hodproxy\tests\harness (the source check reads ..\..\hodproxy.cpp).
#include <windows.h>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <sstream>
#include <string>
#include <vector>

#include "../../drapick.h"
#include "../../lastband.h"

static int g_fail = 0;
#define CHECK(c)                                                       \
  do {                                                                 \
    if (!(c)) {                                                        \
      printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #c);              \
      g_fail++;                                                        \
    }                                                                  \
  } while (0)

using namespace drapk;
static std::vector<uint8_t> g_mem(0x20000);
static uint8_t* B = g_mem.data();
static constexpr uint32_t O = 0x100;

static void t_band() {
  CHECK(band(320, 320) == Band::mid);
  CHECK(band(351.9f, 320) == Band::mid);
  CHECK(band(352, 320) == Band::inner);
  CHECK(band(201, 320) == Band::inner);
  CHECK(band(200, 320) == Band::side);
  CHECK(band(450, 320) == Band::side);
  CHECK(band(449, 320) == Band::inner);
  CHECK(band(1000, 320) == Band::side);
  // (a room centred on 2000: the same bands around 2000)
  CHECK(band(2000, 2000) == Band::mid);
  CHECK(band(2100, 2000) == Band::inner);
  CHECK(band(1880, 2000) == Band::side);
  CHECK(band(320, 2000) == Band::side);
  CHECK(band(NAN, 320) == Band::side);
  CHECK(pick_redo(2000, 2000));       // (stock: side, copy: mid)
  CHECK(!pick_redo(1000, 2000));      // (both side)
  CHECK(!pick_redo(330, 320));        // (the stock room: the game's own)
  CHECK(pick_redo(330, 900));         // (stock: mid, copy: side)
  CHECK(!pick_redo(NAN, 900));
  // both inner: the 64 px test (m = |x - centre|) differs -> redo; the same -> the game's pick stands
  CHECK(band(400, 450) == Band::inner && band(400, 320) == Band::inner && pick_redo(400, 450));    // (m 50 / 80)
  CHECK(band(390, 460) == Band::inner && band(390, 320) == Band::inner && !pick_redo(390, 460));   // (m 70 / 70)
  CHECK(band(360, 410) == Band::inner && band(360, 320) == Band::inner && !pick_redo(360, 410));   // (m 50 / 40)
}

struct Seq {
  std::vector<uint32_t> r;
  size_t i = 0;
  uint32_t operator()() { return i < r.size() ? r[i++] : 99; }
};
static uint32_t pk(Band bd, float m, float facing, float d, uint32_t r, float R = 2048, float L = 2048, int* rolls = nullptr,
                   int* rays = nullptr) {
  Seq s{{r}};
  int nr = 0;
  const uint32_t p = pick_raw(bd, m, facing, d, [&]() { nr++; return s(); }, [&](float* a, float* b) {
    if (rays) (*rays)++;
    *a = R, *b = L;
  });
  if (rolls) *rolls = nr;
  return p;
}
static void t_pick() {
  const uint32_t mid[10] = {5, 5, 5, 5, 5, 5, 5, 6, 3, 3};
  for (uint32_t r = 0; r < 10; r++) CHECK(pk(Band::mid, 0, 1, 0, r) == mid[r]);
  // inner, facing right, R > L
  const uint32_t rn[10] = {5, 5, 6, 6, 6, 3, 3, 3, 1, 1}, rf[10] = {6, 6, 6, 3, 3, 3, 1, 1, 1, 1};
  for (uint32_t r = 0; r < 10; r++) {
    CHECK(pk(Band::inner, 40, 1, 0, r, 500, 100) == rn[r]);
    CHECK(pk(Band::inner, 64, 1, 0, r, 500, 100) == rf[r]);
  }
  // inner, facing left, R < L
  const uint32_t ln[10] = {5, 5, 3, 3, 3, 6, 6, 6, 1, 1}, lf[10] = {3, 3, 3, 6, 6, 6, 1, 1, 1, 1};
  for (uint32_t r = 0; r < 10; r++) {
    CHECK(pk(Band::inner, 40, -1, 0, r, 100, 500) == ln[r]);
    CHECK(pk(Band::inner, 100, -1, 0, r, 100, 500) == lf[r]);
  }
  // inner, facing the near wall (or no facing): 4, no roll; the rays asked once
  int rolls = 0, rays = 0;
  CHECK(pk(Band::inner, 40, 1, 0, 0, 100, 500, &rolls, &rays) == 4 && rolls == 0 && rays == 1);
  CHECK(pk(Band::inner, 40, -1, 0, 0, 500, 100, &rolls) == 4 && rolls == 0);
  CHECK(pk(Band::inner, 40, 1, 0, 0, 300, 300, &rolls) == 4 && rolls == 0);
  CHECK(pk(Band::inner, 40, 0, 0, 0, 500, 100, &rolls) == 4 && rolls == 0);
  // side: always one roll, no rays
  const uint32_t far_[10] = {3, 3, 3, 6, 6, 6, 4, 4, 4, 4}, mid_[10] = {1, 1, 1, 1, 1, 4, 4, 4, 4, 4};
  for (uint32_t r = 0; r < 10; r++) {
    CHECK(pk(Band::side, 0, 1, 200, r) == far_[r]);
    CHECK(pk(Band::side, 0, 1, 192.5f, r) == far_[r]);
    CHECK(pk(Band::side, 0, 1, 192, r) == mid_[r]);
    CHECK(pk(Band::side, 0, 1, 128.5f, r) == mid_[r]);
    CHECK(pk(Band::side, 0, 1, 128, r) == 4);
  }
  rays = 0;
  CHECK(pk(Band::side, 0, 1, 50, 0, 2048, 2048, &rolls, &rays) == 4 && rolls == 1 && rays == 0);
  CHECK(pk(Band::mid, 0, 1, 0, 0, 2048, 2048, &rolls, &rays) == 5 && rolls == 1 && rays == 0);
}

static void t_keep() {
  memset(B, 0, g_mem.size());
  Seq none{{}};
  // count 0: the pick goes to slot 0
  CHECK(keep(B, O, 3, none) == 3 && ld32(B, O + kCount) == 1 && ld32(B, O + kHist) == 3 && none.i == 0);
  // count 1, a different pick: slot 1, a roll (the two kept differ: no roll)
  CHECK(keep(B, O, 6, none) == 6 && ld32(B, O + kCount) == 2 && ld32(B, O + kHist + 4) == 6 && none.i == 0);
  // count 2: shift (slot 0 = 6), the new pick in slot 1; equal: a roll; 6 -> 3 / 4 / 1
  for (uint32_t r = 0; r < 10; r++) {
    st32(B, O + kCount, 2), st32(B, O + kHist, 1), st32(B, O + kHist + 4, 6);
    Seq s{{r}};
    const uint32_t want = r < 5 ? 3 : r < 8 ? 4 : 1;
    CHECK(keep(B, O, 6, s) == want && s.i == 1);
    CHECK(ld32(B, O + kCount) == 2 && ld32(B, O + kHist) == 6 && ld32(B, O + kHist + 4) == 6);   // (raw kept)
  }
  for (uint32_t r = 0; r < 10; r++) {
    st32(B, O + kCount, 2), st32(B, O + kHist, 1), st32(B, O + kHist + 4, 3);
    Seq s{{r}};
    CHECK(keep(B, O, 3, s) == (r < 5 ? 6u : r < 8 ? 4u : 1u));
  }
  // 1, 4, 5 may repeat (the roll is still made)
  for (uint32_t p : {1u, 4u, 5u}) {
    st32(B, O + kCount, 2), st32(B, O + kHist, 1), st32(B, O + kHist + 4, p);
    Seq s{{0}};
    CHECK(keep(B, O, p, s) == p && s.i == 1);
  }
}

static void t_ran() {
  memset(B, 0, g_mem.size());
  st32(B, O + kSub, 2);
  st32(B, O + kCount, 2), st32(B, O + kHist, 4), st32(B, O + kHist + 4, 1);
  const PickSnap s = pick_snap(B, O);
  CHECK(!pick_ran(s, B, O));   // (nothing happened)
  st32(B, O + kSub, 0), st32(B, O + kState, 4);
  CHECK(pick_ran(s, B, O));
  st32(B, O + kStep, 1);
  CHECK(!pick_ran(s, B, O));   // (the new state already stepped: not this pick)
  st32(B, O + kState, 5);
  CHECK(pick_ran(s, B, O));    // (state 5 runs its step 0 in the same vt+0x6C)
  st32(B, O + kState, 4);
  st32(B, O + kStep, 0), st32(B, O + kState, 0);
  CHECK(!pick_ran(s, B, O));
  st32(B, O + kState, 7);
  CHECK(!pick_ran(s, B, O));
  PickSnap s2 = s;
  s2.state = 2;
  st32(B, O + kState, 4);
  CHECK(!pick_ran(s2, B, O));  // (not the idle state)
  st32(B, O + kCount, 2), st32(B, O + kHist, 1), st32(B, O + kHist + 4, 4);
  pick_undo(B, O, s);
  CHECK(ld32(B, O + kCount) == 2 && ld32(B, O + kHist) == 4 && ld32(B, O + kHist + 4) == 1 && ld32(B, O + kState) == 0);
}

static void obj3(float x, uint32_t state, uint32_t sub, bool on = true, uint32_t alive = 1) {
  memset(B, 0, g_mem.size());
  stf(B, O + kX, x), stf(B, O + kY, 400);
  st32(B, O + kState, state), st32(B, O + kSub, sub), st32(B, O + kAlive, alive);
  B[O + kBrainOn] = on;
}
static void t_brain() {
  obj3(1000, 1, 1);
  BrainPlan p = brain_plan(B, O, 1000);   // (stock slides, the copy is at its centre: stays)
  CHECK(p.run && !p.slide);
  obj3(1100, 1, 1);
  p = brain_plan(B, O, 1000);             // (both slide: the game's own)
  CHECK(!p.run);
  obj3(330, 1, 1);
  p = brain_plan(B, O, 1000);             // (stock stays near 320, the copy is far from its centre: slides)
  CHECK(p.run && p.slide);
  obj3(330, 1, 1);
  CHECK(!brain_plan(B, O, 320).run);      // (the stock room)
  obj3(1000, 0, 1);
  CHECK(!brain_plan(B, O, 1000).run);     // (state 0: the brain returns)
  obj3(1000, 1, 2);
  CHECK(!brain_plan(B, O, 1000).run);     // (not mode 1)
  obj3(1000, 1, 1, false);
  CHECK(!brain_plan(B, O, 1000).run);     // (brain off)
  obj3(1000, 1, 1, true, 0);
  CHECK(!brain_plan(B, O, 1000).run);     // ([obj+44] == 0: sub 0 only, the same for both)
  CHECK(!brain_plan(B, O, NAN).run);

  // run: stays; timer += dt; sub from the distance to +0x60
  obj3(1000, 1, 1);
  stf(B, O + kBrainTimer, 0.5f);
  stf(B, O + kPoint, 1100), stf(B, O + kPoint + 4, 400);
  int slides = 0;
  uint32_t sub = brain_run(B, O, {true, false}, 0.25f, 0.0f, [&](float*, float*) { CHECK(false); },
                           [&](uint32_t) { slides++; });
  CHECK(sub == 2 && slides == 0 && ldf(B, O + kBrainTimer) == 0.75f);
  stf(B, O + kPoint, 1200);
  sub = brain_run(B, O, {true, false}, 0.25f, 0.0f, [&](float*, float*) {}, [&](uint32_t) { slides++; });
  CHECK(sub == 0 && slides == 0);
  // run: slides toward the roomier side (R < L: state 5, else 4), the timer back to 0
  uint32_t st = 0;
  sub = brain_run(B, O, {true, true}, 0.25f, 0.0f, [&](float* R, float* L) { *R = 100, *L = 900; },
                  [&](uint32_t s) { st = s; });
  CHECK(st == 5 && ldf(B, O + kBrainTimer) == 0.0f && sub == 0);
  sub = brain_run(B, O, {true, true}, 0.25f, 0.0f, [&](float* R, float* L) { *R = 900, *L = 100; },
                  [&](uint32_t s) { st = s; });
  CHECK(st == 4);
  sub = brain_run(B, O, {true, true}, 0.25f, 0.0f, [&](float* R, float* L) { *R = 300, *L = 300; },
                  [&](uint32_t s) { st = s; });
  CHECK(st == 4);
}

static void t_lastband() {
  using namespace lastb;
  CHECK(band(600, 2000, kStock) == 2);
  CHECK(band(800, 3100, kStock) == 2);
  CHECK(band(1000, 2000, kStock) == 1);
  CHECK(band(1100, 2700, kStock) == 1);
  CHECK(band(1300, 2000, kStock) == 3);
  CHECK(band(1500, 2400, kStock) == 3);
  CHECK(band(1500, 2300, kStock) == 0);
  CHECK(band(700, 3000, kStock) == 1);   // (strict tests: on the edge is inside)
  // a copy 1040 px to the right: the stock middle (1500-2300) moved there is 0 for the copy; the game gives 2 (R > 3000)
  CHECK(band(2540, 3340, moved(1040)) == 0);
  CHECK(band(2540, 3340, game(1040)) == 2);
  CHECK(differs(2540, 3340, 1040));
  CHECK(!differs(2540, 3340, 0));        // (the stock room)
  CHECK(!differs(600, 2000, 0));
  CHECK(!differs(NAN, 2000, 1040));
  // a copy 400 px to the left: near its left wall (L 400 < 700 - 400 = 300? no; < 1050 - 400 = 650) -> 1; game: 2
  CHECK(band(400, 1500, moved(-400)) == 1);
  CHECK(band(400, 1500, game(-400)) == 2);
  CHECK(differs(400, 1500, -400));
}

// The install path (B-proxy-dra2-pick-unhooked): reads kDraForms and the forms' room tables from hodproxy.cpp and runs
// the install's own test (drapk::form_hooked, the one the bcx install loop calls) on them. Both forms must get our
// vtable: x1dr01 (no room words) for its pick redo, DRA3 for its walk. The live bug: x1dr01 was skipped.
static int src_room_words(const std::string& s, const char* table) {
  const size_t at = s.find(std::string("static RoomTable ") + table + "{");
  if (at == std::string::npos) return -1;
  const size_t end = s.find("};", at);
  const size_t comma = s.rfind(',', end);
  return atoi(s.c_str() + comma + 1);   // (the table's word count: its last field)
}
static void t_install(const std::string& s) {
  const size_t at = s.find("static const DraForm kDraForms[2] = {");
  if (at == std::string::npos) {
    printf("FAIL: hodproxy.cpp: kDraForms not found\n");
    g_fail++;
    return;
  }
  const std::string rows = s.substr(at, s.find("};", at) - at);
  const char* const vts[2] = {"{0x821E22E0, ", "{0x821E2478, "};
  for (int f = 0; f < 2; f++) {
    const size_t r = rows.find(vts[f]);
    if (r == std::string::npos) {
      printf("FAIL: kDraForms row %d not found\n", f);
      g_fail++;
      continue;
    }
    const std::string row = rows.substr(r, rows.find('}', r) - r);
    char table[64] = {}, walk[8] = {}, pick[8] = {};
    const size_t amp = row.find('&');
    if (amp == std::string::npos ||
        sscanf(row.c_str() + amp + 1, "%63[A-Za-z0-9_], %7[a-z], %7[a-z]", table, walk, pick) != 3) {
      printf("FAIL: kDraForms row %d not parsed: %s\n", f, row.c_str());
      g_fail++;
      continue;
    }
    const int n = src_room_words(s, table);
    const bool w = !strcmp(walk, "true"), p = !strcmp(pick, "true");
    printf("  install: form %d (%s): %d room words, walk %d, pick %d -> %s\n", f, table, n, w, p,
           drapk::form_hooked(n, w, p) ? "our vtable" : "stock vtable");
    CHECK(n >= 0);
    CHECK(drapk::form_hooked(n, w, p));
    CHECK(f != 0 || p);   // (the 2nd form's pick is redone only through its row's pick flag)
  }
  // (the old skip: a form with no room words and no walk; x1dr01 is one, and must still be hooked by its pick)
  CHECK(!drapk::form_hooked(0, false, false));
  CHECK(drapk::form_hooked(0, false, true));
  CHECK(drapk::form_hooked(0, true, false));
  CHECK(drapk::form_hooked(3, false, false));
  for (const char* want : {"if (!drapk::form_hooked(kDraForms[f].t->n, kDraForms[f].walk, kDraForms[f].pick)) {",
                           "const bool pick = kDraForms[f].pick && k == 0 && gok(base, obj, kDra2Size) && dra_offline(base);",
                           "static void dra2_vt6c(void* ctx, uint8_t* base) { dra_form_call(0, 0, ctx, base); }",
                           // (the adopt runs from the controller's update vt+0x14: its think never runs, +0x116 unset)
                           "static constexpr uint32_t kDraCtlVt14 = 0x8225DAE8;",
                           "  g_dctl.o(ctx, base);\n  if (!g_dctl.logged) {",
                           "  dra_forms_adopt(ctx, base, obj);\n}",
                           "const uint32_t live = ld32(base, k.vtable + 0x14);",
                           "        st32(base, cp + 0x14, g_dctl.th);",
                           // (the forms' handles resolved as 8225DAE8 does inline, not by 82232BA0)
                           "static constexpr uint32_t kObjTableRoot = 0x8291D9F0;",
                           "const uint32_t e = tab + ((h << 4) & 0x000FFFF0u);",
                           "const uint32_t form = dra_handle_obj(base, h);"})
    if (s.find(want) == std::string::npos) {
      printf("FAIL: hodproxy.cpp lacks: %s\n", want);
      g_fail++;
    }
  // (the old call site: from the controller's think, which never runs)
  if (s.find("if (!strcmp(kBaseClasses[c].name, \"x1dr00\")) dra_forms_adopt(") != std::string::npos) {
    printf("FAIL: hodproxy.cpp still adopts Dracula's forms from the controller's think\n");
    g_fail++;
  }
}

static void t_source() {
  std::ifstream f("..\\..\\hodproxy.cpp", std::ios::binary);
  if (!f) {
    printf("FAIL: ..\\..\\hodproxy.cpp not found (run from tools\\hodproxy\\tests\\harness)\n");
    g_fail++;
    return;
  }
  std::stringstream ss;
  ss << f.rdbuf();
  const std::string s = ss.str();
  for (const char* want :
       {"#include \"drapick.h\"", "kFnDraRay = 0x823C37D0", "kFnDraWallR = 0x823C2720", "kFnDraWallL = 0x823C2468",
        "kFnDraRoll = 0x825C08C8", "kFnDraTpos = 0x8224F358", "kFnDra2Set = 0x82279FF0", "kFnDra3Set = 0x82281D60",
        "kDraRayOn = 0x8291D918", "kDraRayInit = 0x82931AC0", "kDraRayOne = 0x828F5D90", "kDraEyeX = 0x821F8AD0",
        "kDraEyeY = 0x821F8ED0", "kDraSession = 0x8291D95C", "g_dpk.set3 = g_get(g_disp, kFnDra3Set)",
        "if (pick && gok(base, obj, kDra2Size)) dra2_pick(ctx, base, obj, pb);",
        "ld32(base, obj + drapk::kSub) == drapk::kParked", "#include \"lastband.h\"",
        "kFnLastDecide = 0x822A67D0", "g_lb.decide = g_get(g_disp, kFnLastDecide)",
        "if (lpark) last_band_run(ctx, base, obj, room_x);", "{0x821DC928, 0x821DC7D0, 0x821DC7CC}", "!(ld32(base, anim + 72) & 4)"})
    if (s.find(want) == std::string::npos) {
      printf("FAIL: hodproxy.cpp lacks: %s\n", want);
      g_fail++;
    }
  t_install(s);
}

int main() {
  t_band();
  t_pick();
  t_keep();
  t_ran();
  t_brain();
  t_lastband();
  t_source();
  printf(g_fail ? "test_drapick: %d FAILED\n" : "test_drapick: PASS\n", g_fail);
  return g_fail ? 1 : 0;
}
