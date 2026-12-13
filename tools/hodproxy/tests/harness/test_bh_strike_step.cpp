// Target-strike +0x10 step test (B-strike-submit-race): behaviour_strike_step / _prepare / _aim_submit of
// tools/hodproxy/features.h, copied verbatim by extract_features.py (out\strike_step_extract.inc, the names in
// strike_step_names.txt), run on a fake guest collider with mocked hub / gc / hubcore / bh / bhbox. Every hub::call is
// recorded (guest address, args, f1), so the order native step -> submit is checked.
#include <windows.h>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <vector>

// --- fake guest memory (big-endian words): low 0x100000 and the game's collider class vtable ------------------------------
static std::vector<uint8_t> g_low(0x100000), g_vt(0x1000);
static const uint32_t kVtBase = 0x821EA000u;
static uint8_t* gp(uint32_t a, uint32_t n) {
  if (a >= 0x1000 && (uint64_t)a + n <= g_low.size()) return &g_low[a];
  if (a >= kVtBase && (uint64_t)(a - kVtBase) + n <= g_vt.size()) return &g_vt[a - kVtBase];
  return nullptr;
}
static void put32(uint32_t a, uint32_t v) {
  if (uint8_t* p = gp(a, 4)) p[0] = (uint8_t)(v >> 24), p[1] = (uint8_t)(v >> 16), p[2] = (uint8_t)(v >> 8), p[3] = (uint8_t)v;
}
static uint32_t get32(uint32_t a) {
  uint8_t* p = gp(a, 4);
  return p ? (uint32_t)p[0] << 24 | (uint32_t)p[1] << 16 | (uint32_t)p[2] << 8 | p[3] : 0;
}
static void putf(uint32_t a, float f) {
  uint32_t v;
  memcpy(&v, &f, 4);
  put32(a, v);
}
static float getf(uint32_t a) {
  uint32_t v = get32(a);
  float f;
  memcpy(&f, &v, 4);
  return f;
}

// --- what features.h calls ------------------------------------------------------------------------------------------------
struct Ctx {
  uint64_t r[32];
  double f1;
};
static uint64_t& reg(void* c, int n) { return ((Ctx*)c)->r[n]; }
static double& behaviour_f1(void* c) { return ((Ctx*)c)->f1; }

static const uint32_t kStepThunk = 0x7F000030u, kNative = 0x82482128u;
static bool g_thunk_present = true, g_aim_ok = true, g_box_alive = true, g_live = true, g_in_stage = true;
static float g_life = .12f;
static uint32_t g_owner = 0x20000, g_handle = 0x77;

namespace hubcore {
static bool block_ok(uint8_t*, uint32_t a, uint32_t n) { return n >= 4 && n <= 4096 && gp(a, n); }
static uint8_t rd8(uint8_t*, uint32_t a) {
  uint8_t* p = gp(a, 1);
  return p ? *p : 0;
}
static void wr8(uint8_t*, uint32_t a, uint8_t v) {
  if (uint8_t* p = gp(a, 1)) *p = v;
}
}  // namespace hubcore
namespace gc {
constexpr uint32_t kColliderBytes = 832, kColliderTable = 512, kColliderVtable = 0x821EA0F0, kFnColliderSubmit = 0x82484180;
static uint32_t rd(uint8_t*, uint32_t a) { return get32(a); }
static float rdf(uint8_t*, uint32_t a) { return getf(a); }
static void wr(uint8_t*, uint32_t a, uint32_t v) { put32(a, v); }
static void wrf(uint8_t*, uint32_t a, float f) { putf(a, f); }
static uint32_t entity_of(uint8_t*, uint32_t h) { return h == g_handle ? g_owner : 0; }
static bool is_player(uint8_t*, uint32_t o) { return o == g_owner; }
static bool alive(uint8_t*, uint32_t o) { return o == g_owner; }
static bool in_stage(uint8_t*, float, float) { return g_in_stage; }
}  // namespace gc
namespace bh {
static bool strike_live(uint32_t, uint32_t, float* life) {
  if (life) *life = g_life;
  return g_live;
}
}  // namespace bh
namespace bhbox {
static bool aim(uint32_t, float x, float y, float, float, float, uint64_t, float* ax, float* ay) {
  if (!g_aim_ok) return false;
  *ax = x + 5.f, *ay = y + 7.f;
  return true;
}
}  // namespace bhbox
static bool behaviour_box_alive(uint8_t*, uint32_t) { return g_box_alive; }

struct Call {
  uint32_t guest;
  uint64_t args[4];
  int n;
  double f1;   // (-1 none)
};
static std::vector<Call> g_calls;
namespace hub {
static bool call(void*, uint8_t*, uint32_t guest, const uint64_t* args, int n, uint64_t* = nullptr,
                 const double* f1_in = nullptr, double* = nullptr) {
  Call k{guest, {0, 0, 0, 0}, n, f1_in ? *f1_in : -1};
  for (int i = 0; i < n && i < 4; i++) k.args[i] = args[i];
  g_calls.push_back(k);
  return true;
}
static uint32_t thunk(const char*, const char* name) {
  return g_thunk_present && !strcmp(name, "strike_step") ? kStepThunk : 0;
}
}  // namespace hub

#include "out/strike_step_extract.inc"

// --- the checks ---------------------------------------------------------------------------------------------------------
static int g_fail, g_n;
static void check(const char* name, bool ok) {
  g_n++;
  printf("%s %s\n", ok ? "PASS" : "FAIL", name);
  if (!ok) g_fail++;
}

static const uint32_t kCol = 0x10000, kTarget = 0x30000;
static Ctx g_ctx;
static uint8_t* B = nullptr;

// A fresh strike: ours (tag, own table), owned by g_owner, target set, status 0, age 0, at (100, 50), box 8 x 6.
static void fresh(bool target = true, bool step_in_table = true) {
  memset(g_low.data(), 0, g_low.size());
  memset(g_vt.data(), 0, g_vt.size());
  g_thunk_present = true, g_aim_ok = g_box_alive = g_live = g_in_stage = true, g_life = .12f;
  g_calls.clear();
  put32(gc::kColliderVtable + 0x10, kNative);
  put32(kCol, kCol + gc::kColliderTable);
  put32(kCol + gc::kColliderTable + 0x10, step_in_table ? kStepThunk : 0x82111111u);
  put32(kCol + 0xA4, g_handle), put32(kCol + 0x194, g_owner), put32(kCol + 0x184, 1), put32(kCol + 0x190, kBhStrikeTag);
  put32(kCol + 0x19C, target ? kTarget : 0);
  put32(kCol + 0x1A8, 8), put32(kCol + 0x1AC, 6);
  putf(kCol + 0x2C, 100.f), putf(kCol + 0x30, 50.f);
  memset(&g_ctx, 0, sizeof g_ctx);
  g_ctx.r[3] = kCol, g_ctx.f1 = 1.0 / 60;
}
static int submits() {
  int n = 0;
  for (const Call& k : g_calls) n += k.guest == gc::kFnColliderSubmit;
  return n;
}
static bool is_native_first_only(size_t n) { return g_calls.size() == n && g_calls[0].guest == kNative; }

int main() {
  // 1. step on a fresh target strike
  fresh();
  g_ctx.f1 = 0.0125;
  behaviour_strike_step(&g_ctx, B);
  check("1 two calls", g_calls.size() == 2);
  check("1 native first, r3 = col, f1 passed",
        g_calls.size() >= 1 && g_calls[0].guest == kNative && g_calls[0].n == 1 && g_calls[0].args[0] == kCol &&
            g_calls[0].f1 == 0.0125);
  check("1 then submit {col, col+0x1A0}",
        g_calls.size() >= 2 && g_calls[1].guest == gc::kFnColliderSubmit && g_calls[1].n == 2 &&
            g_calls[1].args[0] == kCol && g_calls[1].args[1] == kCol + 0x1A0);
  check("1 aimed x/y written", getf(kCol + 0x2C) == 105.f && getf(kCol + 0x30) == 57.f);
  check("1 status = 1", get32(kCol + 0x18C) == 1);

  // 2. prepare after that, same frame
  g_calls.clear();
  g_ctx.f1 = 1.0 / 60;
  behaviour_strike_prepare(&g_ctx, B);
  check("2 prepare: no second submit", submits() == 0 && g_calls.empty());
  check("2 prepare: age advanced", getf(kCol + 0x188) > 0.0166f && getf(kCol + 0x188) < 0.0167f);
  check("2 prepare: status stays 1, not dead", get32(kCol + 0x18C) == 1 && hubcore::rd8(B, kCol + 0x17) == 0);

  // 3. aim fails (no box)
  fresh();
  g_aim_ok = false;
  behaviour_strike_step(&g_ctx, B);
  check("3 native called, no submit", is_native_first_only(1) && submits() == 0);
  check("3 status stays 0", get32(kCol + 0x18C) == 0);
  g_calls.clear();
  behaviour_strike_prepare(&g_ctx, B);
  check("3 prepare (thunk installed) does not submit", submits() == 0 && get32(kCol + 0x18C) == 0);
  check("3 prepare still ages", getf(kCol + 0x188) > 0.f);
  g_box_alive = false, g_aim_ok = true;   // (target box gone: same)
  fresh();
  g_box_alive = false;
  behaviour_strike_step(&g_ctx, B);
  check("3b target box dead: native only", is_native_first_only(1) && get32(kCol + 0x18C) == 0);

  // 4. step with no submit
  fresh();
  put32(kCol + 0x18C, 1);
  behaviour_strike_step(&g_ctx, B);
  check("4 already submitted: native only", is_native_first_only(1) && submits() == 0 && get32(kCol + 0x18C) == 1);
  fresh();
  put32(kCol + 0x18C, 2);
  behaviour_strike_step(&g_ctx, B);
  check("4 status 2: native only", is_native_first_only(1) && submits() == 0 && get32(kCol + 0x18C) == 2);
  fresh();
  hubcore::wr8(B, kCol + 0x17, 1);
  behaviour_strike_step(&g_ctx, B);
  check("4 dead (+0x17): native only", is_native_first_only(1) && submits() == 0 && get32(kCol + 0x18C) == 0);
  fresh();
  putf(kCol + 0x188, 0.2f);
  behaviour_strike_step(&g_ctx, B);
  check("4 past its life: native only", is_native_first_only(1) && submits() == 0 && get32(kCol + 0x18C) == 0);
  fresh();
  g_live = false;
  behaviour_strike_step(&g_ctx, B);
  check("4 not live (owner/strike gone): native only", is_native_first_only(1) && submits() == 0);
  fresh(false);
  behaviour_strike_step(&g_ctx, B);
  check("4 non-target strike: native only", is_native_first_only(1) && submits() == 0 && get32(kCol + 0x18C) == 0);

  // 5. not ours
  fresh();
  put32(kCol + 0x190, 0);
  behaviour_strike_step(&g_ctx, B);
  check("5 no BHSK tag: native still called, nothing else", is_native_first_only(1) && submits() == 0 &&
                                                              get32(kCol + 0x18C) == 0 && getf(kCol + 0x2C) == 100.f);
  fresh();
  put32(kCol, 0x1234);
  behaviour_strike_step(&g_ctx, B);
  check("5 foreign vtable: native still called, nothing else", is_native_first_only(1) && submits() == 0);

  // 6. fallback: the table's +0x10 is not the step thunk
  fresh(true, false);
  behaviour_strike_prepare(&g_ctx, B);
  check("6 fallback: prepare submits {col, col+0x1A0}",
        g_calls.size() == 1 && g_calls[0].guest == gc::kFnColliderSubmit && g_calls[0].args[0] == kCol &&
            g_calls[0].args[1] == kCol + 0x1A0);
  check("6 fallback: aimed and status = 1", getf(kCol + 0x2C) == 105.f && getf(kCol + 0x30) == 57.f &&
                                               get32(kCol + 0x18C) == 1);
  fresh();
  g_thunk_present = false;   // (the hub has no step thunk, the table holds another word)
  put32(kCol + gc::kColliderTable + 0x10, 0x82111111u);
  behaviour_strike_prepare(&g_ctx, B);
  check("6 no thunk at all: prepare submits, status 1", submits() == 1 && get32(kCol + 0x18C) == 1);

  // 7. non-target strike's prepare, status 0
  fresh(false);
  behaviour_strike_prepare(&g_ctx, B);
  check("7 non-target: prepare submits once", g_calls.size() == 1 && g_calls[0].guest == gc::kFnColliderSubmit &&
                                                 g_calls[0].args[0] == kCol && g_calls[0].args[1] == kCol + 0x1A0);
  check("7 non-target: status = 1, aim untouched", get32(kCol + 0x18C) == 1 && getf(kCol + 0x2C) == 100.f);

  printf("%d checks, %d failed\n", g_n, g_fail);
  return g_fail ? 1 : 0;
}
