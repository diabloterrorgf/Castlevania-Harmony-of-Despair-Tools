// openhod: pictures far outside the screen are not built and not recorded (offscreen.h).
#include "offscreen.h"
#include "mixedtext.h"
#include "../guestaddr.h"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdlib>
#include <cstring>

#include "drawlayers.h"
#include "offscreen_switch.h"
#include "port_common.h"

#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
namespace hod::behaviour {
bool SpriteDrawHooked();
}
#else
#include "../behaviour/bh_host.h"
#include "harmonyrecomp_funcs.h"
#endif

using hod::port::L32;
using hod::port::L8;
using hod::port::S8;

namespace hod::offscreen {
namespace {

constexpr uint32_t kHeight = 0x8291CFAC, kWidth = 0x8291CFB8;  // the back buffer
constexpr uint32_t kShaders = 0x8291D924, kShaderCount = 8;    // the sprite shaders, by sprite +92 (sub_823D1938)
constexpr uint32_t kDistortion = 5;                            // draws with the screen behind it
constexpr uint32_t kQuads = 13, kStride = 40, kMostCorners = 64;

std::atomic<bool> g_moved{false};
std::atomic<bool> g_env_all{false};  // HOD_DRAW_ALL
std::atomic<bool> g_option{false};   // the player's setting: far pictures are left out
bool Standing() { return g_env_all || !g_option; }
std::atomic<uint32_t> g_not_built{0}, g_not_recorded{0}, g_wrong{0};

uint16_t L16(uint8_t* b, uint32_t a) { return port::Get16(::hod::GuestAt(b, a)); }
float LF(uint8_t* b, uint32_t a) {
  const uint32_t v = L32(b, a);
  float f;
  std::memcpy(&f, &v, 4);
  return f;
}

struct M4 {
  float m[4][4];
};
M4 LoadM(uint8_t* b, uint32_t a) {
  M4 r;
  for (int i = 0; i < 4; i++)
    for (int j = 0; j < 4; j++) r.m[i][j] = LF(b, a + 16 * i + 4 * j);
  return r;
}
M4 Mul(const M4& a, const M4& b) {  // row vectors: a first, then b
  M4 r;
  for (int i = 0; i < 4; i++)
    for (int j = 0; j < 4; j++)
      r.m[i][j] = a.m[i][0] * b.m[0][j] + a.m[i][1] * b.m[1][j] + a.m[i][2] * b.m[2][j] + a.m[i][3] * b.m[3][j];
  return r;
}

// The sides every corner so far lies beyond (bits: left, right, below, above). Every comparison with a value that is no
// number is false, so such a picture is drawn.
uint32_t Beyond(float x, float y, float w, float edge) {
  if (!(w > 0.0f)) return 0;
  return (x < -edge * w ? 1u : 0) | (x > edge * w ? 2u : 0) | (y < -edge * w ? 4u : 0) | (y > edge * w ? 8u : 0);
}

// A circle in a flat layer's world (w stays 1) lies beyond the view
bool CircleBeyond(const M4& vp, float x, float y, float z, float r, float edge) {
  if (vp.m[0][3] != 0.0f || vp.m[1][3] != 0.0f || vp.m[2][3] != 0.0f || vp.m[3][3] != 1.0f) return false;
  const auto axis = [&](int j) {
    const float at = x * vp.m[0][j] + y * vp.m[1][j] + z * vp.m[2][j] + vp.m[3][j];
    const float reach = r * (std::fabs(vp.m[0][j]) + std::fabs(vp.m[1][j]) + std::fabs(vp.m[2][j]));
    return std::fabs(at) - reach > edge;
  };
  return axis(0) || axis(1);
}

bool SpriteShader(uint8_t* b, uint32_t shader) {
  if (shader == 0 || shader == L32(b, kShaders + 4 * kDistortion)) return false;
  for (uint32_t i = 0; i < kShaderCount; i++)
    if (shader == L32(b, kShaders + 4 * i)) return true;
  return false;
}

// The rectangle of a sprite's frame, as sub_823D2648 takes it: x, y, width, height. False: not known here.
struct Rect {
  int x, y, w, h;
};
bool FrameRect(uint8_t* b, uint32_t res, uint32_t frame, uint32_t record, Rect* out) {
  const uint32_t atlas = L32(b, res + 96), places = L32(b, res + 104);
  if (atlas != 0 && places != 0) {
    const uint32_t p = places + frame * 12;
    *out = {int16_t(L16(b, p)), int16_t(L16(b, p + 2)), uint16_t(L16(b, p + 8) - L16(b, p + 4)),
            uint16_t(L16(b, p + 10) - L16(b, p + 6))};
    return true;
  }
  // (sub_823D17D0: the frame's cells, 22 bytes each, together)
  const uint32_t lists = L32(b, res + 76), cells = lists ? L32(b, lists + frame * 4) : 0;
  const uint32_t n = L16(b, record + 41);
  if (cells == 0 || n == 0) return false;
  int x0 = 32767, y0 = 32767, x1 = -32768, y1 = -32768;
  for (uint32_t i = 0; i < n; i++) {
    const uint32_t c = cells + i * 22;
    const int x = int16_t(L16(b, c)), y = int16_t(L16(b, c + 2)), w = L16(b, c + 10), h = L16(b, c + 12);
    x0 = std::min(x0, x), y0 = std::min(y0, y), x1 = std::max(x1, x + w), y1 = std::max(y1, y + h);
  }
  if (x1 > 32767 || y1 > 32767) return false;  // (the game's 16-bit sums turn over)
  *out = {x0, y0, x1 - x0 + 1, y1 - y0 + 1};
  return true;
}

}  // namespace

bool Skip(uint8_t* base, uint32_t recorder, uint32_t pic) {
  if (pic == 0) return false;
  if (IsStandIn(base, pic)) {
    const uint32_t c = pic + kPicCircle;
    if (!CircleBeyond(LoadM(base, recorder + 128), LF(base, c), LF(base, c + 4), LF(base, c + 8), LF(base, c + 12),
                      1.0f)) {
      g_wrong.fetch_add(1, std::memory_order_relaxed);
      if (!g_moved.exchange(true))
        PORT_LOG("openhod: drawing: the camera moved after the objects drew: every sprite is built from now on");
    }
    return true;
  }
  if (g_draw_all.load(std::memory_order_relaxed)) return false;
  if (mixedtext::Second(base, pic) != 0) return false;  // (a text of two parts: the corners below are the first one's)
  const uint32_t n = L32(base, pic + kPicCorners), corners = L32(base, pic + 424);
  if (n == 0 || n > kMostCorners || corners == 0) return false;
  if (L32(base, pic + 384) != kQuads || L32(base, pic + 400) != kStride || L32(base, pic + 404) != 0) return false;
  if (!SpriteShader(base, L32(base, pic + 76))) return false;
  const M4 m = Mul(LoadM(base, pic), LoadM(base, recorder + 128));
  uint32_t beyond = 15;
  for (uint32_t i = 0; i < n && beyond; i++) {
    const float x = LF(base, corners + i * kStride), y = LF(base, corners + i * kStride + 4),
                z = LF(base, corners + i * kStride + 8);
    const auto out = [&](int j) { return x * m.m[0][j] + y * m.m[1][j] + z * m.m[2][j] + m.m[3][j]; };
    beyond &= Beyond(out(0), out(1), out(3), kRecordEdge);
  }
  if (beyond == 0) return false;
  g_not_recorded.fetch_add(1, std::memory_order_relaxed);
  return true;
}

bool PartSprite(PPCContext& ctx, uint8_t* base, bool once) {
  if (g_draw_all.load(std::memory_order_relaxed) || g_moved.load(std::memory_order_relaxed)) return false;
  const uint32_t sprite = ctx.r3.u32, frame = ctx.r4.u16;
  if (ctx.r9.u32 != 0) return false;  // (its corners are asked for)
  // A sprite with a picture of its own (+164 = 0, at +160) builds it anew at each draw, and nobody else reads it. Drawn twice
  // in a frame it shows the last place twice, so only where a sprite is drawn once.
  if (!once && L8(base, sprite + 164) == 0) return false;
  const uint32_t layer = L32(base, sprite + 120), shader = L16(base, sprite + 92);
  if (layer != 2 && layer != 3 && layer != 5) return false;
  if (shader >= kShaderCount || shader == kDistortion || L8(base, sprite + 142) != 0) return false;  // (+142: palette cycle)
  if (behaviour::SpriteDrawHooked()) return false;
  const uint32_t renderer = L32(base, drawlayers::kRendererGlobal), res = L32(base, sprite + 12);
  if (renderer == 0 || res == 0) return false;
  // the frame's record (sub_823D1660); without one the game draws nothing
  const uint32_t frames = L32(base, res + 56), records = L32(base, res + 68);
  if (frames == 0 || records == 0 || L16(base, frames) <= frame) return false;
  const uint32_t record = L32(base, records + frame * 4);
  if (record == 0 || L16(base, record + 41) == 0) return false;
  Rect f;
  if (!FrameRect(base, res, frame, record, &f)) return false;

  // the farthest corner from the sprite's point, mirrored or not (the same distances), then its scale
  const int ox = int16_t(L16(base, sprite + 116)), oy = int16_t(L16(base, sprite + 118));
  const int left = f.x - int16_t(L16(base, record + 33)) - ox, top = int16_t(L16(base, record + 35)) - oy - f.y;
  const float far_x = float(std::max(std::abs(left), std::abs(left + f.w)));
  const float far_y = float(std::max(std::abs(top), std::abs(top - f.h)));
  const float scale = std::max(std::fabs(LF(base, sprite + 40)), std::fabs(LF(base, sprite + 44)));
  const float r = std::sqrt(far_x * far_x + far_y * far_y) * scale;

  // the sprite's point in the layer's world (sub_823D69E0)
  const float zoom = LF(base, renderer + 664);
  if (!(zoom > 0.0f)) return false;
  const float x = float(ctx.r5.s32) - float(L32(base, kWidth)) / zoom * 0.5f - float(ox);
  const float y = float(L32(base, kHeight)) / zoom * 0.5f - float(ctx.r6.s32) + float(oy);
  const float z = LF(base, sprite + 36);
  if (!std::isfinite(r) || !std::isfinite(x) || !std::isfinite(y) || !std::isfinite(z)) return false;
  const uint32_t view = L32(base, renderer + 44 + 4 * layer);
  if (view == 0 || !CircleBeyond(Mul(LoadM(base, view + 100), LoadM(base, view + 36)), x, y, z, r, kBuildEdge)) return false;

  const uint8_t flip = ctx.r7.u8;
  const uint64_t args[8] = {ctx.r3.u64, ctx.r4.u64, ctx.r5.u64, ctx.r6.u64, ctx.r7.u64, ctx.r8.u64, ctx.r9.u64, ctx.r10.u64};
  if (!drawlayers::AddStandIn(ctx, base, layer, L32(base, sprite + 96), x, y, z, r)) {  // (no memory: as the game does it)
    ctx.r3.u64 = args[0], ctx.r4.u64 = args[1], ctx.r5.u64 = args[2], ctx.r6.u64 = args[3];
    ctx.r7.u64 = args[4], ctx.r8.u64 = args[5], ctx.r9.u64 = args[6], ctx.r10.u64 = args[7];
    return false;
  }
  S8(base, sprite + 60, flip);  // the hit boxes read it (sub_823D39D0)
  ctx.r3.u64 = 0;
  g_not_built.fetch_add(1, std::memory_order_relaxed);
  return true;
}

Counts Total() { return {g_not_built.load(), g_not_recorded.load(), g_wrong.load()}; }

void StageEnd() {
  const uint32_t built = g_not_built.exchange(0), recorded = g_not_recorded.exchange(0), wrong = g_wrong.exchange(0);
  if (built || recorded || wrong)
    PORT_LOG("openhod: drawing: off screen in this stage: %u pictures not built, %u built and not recorded, %u wrong", built,
             recorded, wrong);
  g_draw_all = Standing();  // (a test command's choice ends with its stage)
}

void SetOption(bool skip_far) {
  if (g_option.exchange(skip_far) != skip_far)
    PORT_LOG("openhod: drawing: pictures far outside the screen are %s", skip_far ? "left out (Skip far sprites)" : "drawn");
  g_draw_all = Standing();
}

void SetDrawAll(bool all) { g_draw_all = all; }

void NewLaunch() {
  g_moved = false;
  g_not_built = g_not_recorded = g_wrong = 0;
  const char* v = std::getenv("HOD_DRAW_ALL");
  const bool all = v && *v && std::strcmp(v, "0") != 0;
  if (all) PORT_LOG("openhod: drawing: HOD_DRAW_ALL: pictures outside the screen are drawn too");
  g_env_all = all;
  g_draw_all = Standing();
}

}  // namespace hod::offscreen

// The calls of sub_823D2648 in sub_8225BA80 (a part's still picture) and in sub_823D01A0 (a figure's bones, one sprite each):
// neither looks at the picture
extern "C" REX_FUNC(sub_823D2648);
extern "C" REX_FUNC(HodOffscreen_Part) {
  if (!hod::offscreen::PartSprite(ctx, base, true)) sub_823D2648(ctx, base);
}
// The call in sub_823D31C8 (an animated sprite): r29, its eighth argument, is where its caller wants the picture. Its return
// address, saved at the top of its frame (176 bytes), says whether a part draws it (sub_8225C688, once a frame).
extern "C" REX_FUNC(HodOffscreen_Clip) {
  const uint32_t from = L32(base, ctx.r1.u32 + 176 - 8);
  const bool part = from == 0x8225C788 || from == 0x8225C79C;
  if (ctx.r29.u32 != 0 || !hod::offscreen::PartSprite(ctx, base, part)) sub_823D2648(ctx, base);
}
