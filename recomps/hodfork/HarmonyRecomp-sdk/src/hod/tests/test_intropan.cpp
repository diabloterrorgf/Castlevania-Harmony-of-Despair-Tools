// openhod: the stage-start pan with every stage boss's camera intro off (levelrules/intropan.h PanAtOnce), on the game's
// own pan code (ports/lr_pan.inc, held to the codegen by gen_copyport.py check). The same start runs twice: frame by
// frame as the game does with no Target, and at once. Both must leave the same camera (point, zoom, the player it
// follows) and answer "done"; at once takes one call. Fakes: the camera's setters and getters, the player, the frame time.
#include "gen_harness.h"

#include <cmath>
#include <vector>

#include "../levelrules/intropan.h"
#include "../levelrules/levelrules.h"

namespace hod::levelrules {
uint32_t IntroTarget(uint8_t*, uint32_t) { return 0; }  // (no Target: levelrules.cpp, tested by test_levelrules)
}  // namespace hod::levelrules

namespace {
constexpr u32 kPan = 0x40000000, kModel = 0x40010000, kCamera = 0x40020000, kMgr = 0x40021000, kView = 0x40022000,
              kStack = 0x70000800;
struct Cam {
  float x = 0, y = 0, zoom = 1;
  int seat = -9, follows = 0, points = 0;
};
Cam g_cam;
bool g_player = true;
float g_px = 0, g_py = 0;

float LF(u8* b, u32 a) {
  u32 u;
  std::memcpy(&u, b + a, 4);
  u = __builtin_bswap32(u);
  float f;
  std::memcpy(&f, &u, 4);
  return f;
}
void SF(u8* b, u32 a, float f) {
  u32 u;
  std::memcpy(&u, &f, 4);
  u = __builtin_bswap32(u);
  std::memcpy(b + a, &u, 4);
}
std::vector<u64> g_saved;
}  // namespace

extern "C" REX_FUNC(__savegprlr_29) {
  for (u64 v : {ctx.r12.u64, ctx.r29.u64, ctx.r30.u64, ctx.r31.u64}) g_saved.push_back(v);
}
extern "C" REX_FUNC(__restgprlr_29) {
  for (PPCRegister* r : {&ctx.r31, &ctx.r30, &ctx.r29, &ctx.r12}) r->u64 = g_saved.back(), g_saved.pop_back();
}
extern "C" REX_FUNC(sub_825C01B8) { ctx.f1.f64 = 1.0f / 60; }                    // (the frame's time)
extern "C" REX_FUNC(sub_82223348) { ctx.r3.u64 = kModel; }                       // (the game data)
extern "C" REX_FUNC(sub_822D2870) { ctx.f1.f64 = static_cast<float>(std::sin(ctx.f1.f64)); }
extern "C" REX_FUNC(sub_82479318) {  // (r3 out, r4 from, r5 to, the part at +144 of the caller's stack)
  const float t = LF(base, ctx.r1.u32 + 144);
  for (u32 i : {0u, 4u}) SF(base, ctx.r3.u32 + i, LF(base, ctx.r4.u32 + i) * (1 - t) + LF(base, ctx.r5.u32 + i) * t);
}
extern "C" REX_FUNC(sub_82596E80) { g_cam.seat = ctx.r3.s32, g_cam.follows++, g_cam.zoom = 2; }
extern "C" REX_FUNC(sub_825982C8) { g_cam.zoom = static_cast<float>(ctx.f1.f64); }
extern "C" REX_FUNC(sub_82598BB8) {}
extern "C" REX_FUNC(sub_825981C0) { SF(base, ctx.r3.u32, g_cam.x), SF(base, ctx.r3.u32 + 4, g_cam.y); }
extern "C" REX_FUNC(sub_82598150) { g_cam.x = LF(base, ctx.r3.u32), g_cam.y = LF(base, ctx.r3.u32 + 4), g_cam.points++; }
extern "C" REX_FUNC(sub_825929C8) {  // (this PC's player)
  if (g_player) SF(base, ctx.r3.u32, g_px), SF(base, ctx.r3.u32 + 4, g_py);
  ctx.r3.u64 = g_player;
}
extern "C" REX_FUNC(sub_825989E8) { ctx.f1.f64 = 0.25; }
extern "C" REX_FUNC(sub_82598AC8) {}
extern "C" REX_FUNC(sub_82598338) { ctx.f1.f64 = ctx.r3.s32 + 1.0; }             // (the zoom of a seat's setting)
extern "C" REX_FUNC(sub_82598600) {  // (the view's corner with a point in its middle)
  const float z = static_cast<float>(ctx.f1.f64);
  const float x = LF(base, ctx.r4.u32) - 320 * z, y = LF(base, ctx.r4.u32 + 4) - 180 * z;
  SF(base, ctx.r3.u32, x), SF(base, ctx.r3.u32 + 4, y);
}

static void pan_body(PPCContext& __restrict ctx, u8* base) {
#include "../ports/lr_pan.inc"
}

namespace {
// a fresh pan as state 8 of the stage task makes it; the camera at the corner with zoom 1 (in the game it is the whole-map
// view of state 3: the pan ends the same from both)
void Start(gen_harness::GuestMem& m) {
  for (u32 a = 0; a < 52; a += 4) m.W32(kPan + a, 0);
  g_cam = Cam{};
}
int Frames(gen_harness::GuestMem& m, bool at_once) {
  for (int n = 1; n < 2000; n++) {
    PPCContext c = gen_harness::NewContext(kStack);
    c.r3.u64 = kPan, c.r31.u64 = 0x1234;
    if (at_once) hod::levelrules::PanAtOnce(c, m.base(), pan_body);
    else pan_body(c, m.base());
    EXPECT(c.r31.u64 == 0x1234 && c.r1.u32 == kStack && g_saved.empty(), "the caller's registers (frame %d)", n);
    if (c.r3.u32 & 0xFF) return n;
  }
  return -1;
}
}  // namespace

int main() {
  gen_harness::GuestMem m;
  m.Map(0x40000000, 0x30000);
  m.Map(0x70000000, 0x1000);
  m.Map(0x82102000, 0x2000);  // the constants
  m.Map(0x821C8000, 0x1000);
  m.Map(0x821D8000, 0x1000);
  m.Map(0x828FE000, 0x1000);
  m.Map(0x8291D000, 0x1000);  // the managers
  u8* b = m.base();
  SF(b, 0x82102FDC, 1.0f), SF(b, 0x82102FDC + 2140, 0.5f), SF(b, 0x82102FDC + 1364, 3.14159274f);  // (read from the exe)
  SF(b, 0x821C866C, 1.25f), SF(b, 0x821D8F38, 2.0f), SF(b, 0x828FEB24, 1.57079637f);
  m.W32(0x8291D9CC, kCamera);  // (the camera; its picked zoom slot at +12)
  m.W32(0x8291D8F4, kMgr);
  m.W32(0x8291D9B8, kView);
  SF(b, kView + 664, 1.0f);
  m.W32(kCamera + 12, 1);
  m.W8(kModel + 4120 + 32 + 1, 1);
  for (const auto& [x, y] : {std::pair{900.0f, 700.0f}, std::pair{6000.0f, 64.0f}, std::pair{10.0f, 10.0f}}) {
    g_px = x, g_py = y, g_player = true;
    Start(m);
    const int slow = Frames(m, false);
    const Cam want = g_cam;
    EXPECT(slow > 60 && slow < 120, "the game's pan to the player takes 1-2 s (%d frames)", slow);
    Start(m);
    const int once = Frames(m, true);
    EXPECT(once == 1, "at once: done in one call (%d)", once);
    EXPECT(g_cam.x == want.x && g_cam.y == want.y, "the camera's point %g, %g, the game's %g, %g", g_cam.x, g_cam.y, want.x, want.y);
    EXPECT(g_cam.zoom == want.zoom && g_cam.seat == want.seat && g_cam.follows > 0 && want.seat == 1, "zoom and seat");
    EXPECT(std::fabs(g_cam.x - (x - 640)) < 0.01f, "the player in the middle (%g)", g_cam.x);
  }
  // no player yet: the game's pan ends by itself; so does this one
  g_player = false;
  Start(m);
  EXPECT(Frames(m, true) == 1, "no player: done in one call");
  EXPECT(g_cam.seat == 1 && g_cam.points == 0, "... the camera told its zoom, not moved");
  if (g_fail) return std::printf("test_intropan: %d FAILED\n", g_fail), 1;
  std::printf("test_intropan: all passed\n");
  return 0;
}
