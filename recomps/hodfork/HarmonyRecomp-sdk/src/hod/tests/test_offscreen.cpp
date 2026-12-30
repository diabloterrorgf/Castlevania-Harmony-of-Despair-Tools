// openhod: pictures far outside the screen (src/hod/ports/offscreen.cpp) against the game's own sprite draw sub_823D2648
// with its part draw sub_8225BA80, frame filter and sort (gen/offscreen.inc).
// - A sprite that is not built: the game's draw of the same sprite puts all four corners beyond one side of the view.
// - A picture that is not recorded: the same, with the recorder's matrices. One that touches the view never is either.
// - With any share of the pictures replaced by stand-ins the sort gives the same order as without.
// Faked: the rotation's sine and cosine (any rotation matrix), the material, the composed textures, the allocators.
#include "gen_harness.h"

#include <algorithm>
#include <cmath>
#include <random>
#include <vector>

#include "../ports/drawlayers.h"
#include "../ports/offscreen.h"

#define FAKES(X) X(sub_825FC4B0) X(sub_825FC588) X(sub_8222BCC8) X(sub_826151C0) X(sub_82615228) X(sub_82615010) \
  X(sub_82615080) X(rexshim_memcpy) X(sub_823D1938) X(sub_823D42B0) X(sub_824731F0) X(sub_82472DC8) X(sub_8228E158) \
  X(sub_8262B020) X(sub_823D2648) X(HodOffscreen_Part) X(HodOffscreen_Clip) X(__imp__RtlEnterCriticalSection) \
  X(__imp__RtlLeaveCriticalSection) X(__imp__sub_82472688)
#define X(f) extern "C" REX_FUNC(f);
FAKES(X)
#undef X
#include "gen/offscreen.inc"

using gen_harness::GuestMem;
using gen_harness::NewContext;
namespace off = hod::offscreen;
namespace dl = hod::drawlayers;

static bool g_hooked = false;
namespace hod::behaviour {
bool SpriteDrawHooked() { return g_hooked; }
}

namespace {
constexpr u32 kRenderer = 0x40000000, kView = 0x40002000, kSprite = 0x40003000, kRes = 0x40004000, kPart = 0x40005000,
              kRecorder = 0x40006000, kData = 0x40008000, kPics = 0x44000000, kHeap = 0x50000000, kStack = 0x70000000;
constexpr u32 kShaders = 0x8291D924;

GuestMem* g = nullptr;
std::mt19937 rng(12345);
double R(double a, double b) { return std::uniform_real_distribution<double>(a, b)(rng); }
int I(int a, int b) { return std::uniform_int_distribution<int>(a, b)(rng); }
void WF(u32 a, float f) {
  u32 v;
  std::memcpy(&v, &f, 4);
  g->W32(a, v);
}
float RF(u32 a) {
  const u32 v = g->R32(a);
  float f;
  std::memcpy(&f, &v, 4);
  return f;
}
void W16(u32 a, int v) { g->W8(a, (u8)(v >> 8)), g->W8(a + 1, (u8)v); }

u32 g_next_pic = kPics, g_next = kHeap, g_added = 0, g_locks = 0, g_unlocks = 0, g_built = 0;
bool g_no_memory = false;
float g_rot[9];

void Rotation(bool any) {
  const double a = any ? R(-3.2, 3.2) : 0, b = any && I(0, 2) == 0 ? R(-3.2, 3.2) : 0, c = any && I(0, 2) == 0 ? R(-3.2, 3.2) : 0;
  const double ca = cos(a), sa = sin(a), cb = cos(b), sb = sin(b), cc = cos(c), sc = sin(c);
  const double m[9] = {ca * cb, sa * cb, -sb, ca * sb * sc - sa * cc, sa * sb * sc + ca * cc, cb * sc,
                       ca * sb * cc + sa * sc, sa * sb * cc - ca * sc, cb * cc};
  for (int i = 0; i < 9; i++) g_rot[i] = (float)m[i];
}
}  // namespace

extern "C" REX_FUNC(sub_825FC4B0) {
  if (g_no_memory) return void(ctx.r3.u64 = 0);
  const u32 a = g_next;
  g_next += (ctx.r4.u32 + 15) & ~15u;
  ctx.r3.u64 = a;
}
extern "C" REX_FUNC(sub_825FC588) {}
extern "C" REX_FUNC(sub_8222BCC8) {}
extern "C" REX_FUNC(sub_826151C0) {  // the renderer's allocator: pictures and corners
  ctx.r3.u64 = g_next_pic;
  g_next_pic += 512;
}
extern "C" REX_FUNC(sub_82615228) {}
extern "C" REX_FUNC(sub_82615010) { std::memset(base + ctx.r3.u32, 0, 432); }
extern "C" REX_FUNC(sub_82615080) {  // a picture of r5 corners, drawn as r4
  const u32 p = ctx.r3.u32;
  g->W32(p + 384, ctx.r4.u32), g->W32(p + 392, ctx.r5.u32), g->W32(p + 400, 40), g->W32(p + 404, 0);
  g->W32(p + 408, 0), g->W32(p + 416, ctx.r5.u32), g->W32(p + 420, 0), g->W32(p + 424, g_next_pic);
  g_next_pic += 512;
}
extern "C" REX_FUNC(rexshim_memcpy) { std::memcpy(base + ctx.r3.u32, base + ctx.r4.u32, ctx.r5.u32); }
extern "C" REX_FUNC(sub_823D1938) {  // the material: its shader
  g->W32(ctx.r4.u32 + 76, g->R32(kShaders + 4 * ((u32)base[ctx.r3.u32 + 92] << 8 | base[ctx.r3.u32 + 93])));
}
extern "C" REX_FUNC(sub_823D42B0) {}
extern "C" REX_FUNC(sub_824731F0) {}
extern "C" REX_FUNC(sub_82472DC8) { g_added = ctx.r3.u32, g_built++; }
extern "C" REX_FUNC(sub_8228E158) {  // the rotation matrix at r3
  for (int i = 0; i < 4; i++)
    for (int j = 0; j < 4; j++) WF(ctx.r3.u32 + 16 * i + 4 * j, i < 3 && j < 3 ? g_rot[3 * i + j] : i == j);
}
extern "C" REX_FUNC(sub_8262B020) { EXPECT(false, "the sorted copy grew"); }
extern "C" REX_FUNC(sub_823D2648) { gen_sub_823D2648(ctx, base); }
extern "C" REX_FUNC(__imp__RtlEnterCriticalSection) {
  EXPECT(ctx.r3.u32 >= kRenderer + 136 + 16 && (ctx.r3.u32 - kRenderer - 152) % 48 == 0, "a layer's lock (%08X)", ctx.r3.u32);
  g_locks++;
}
extern "C" REX_FUNC(__imp__RtlLeaveCriticalSection) { g_unlocks++; }
extern "C" REX_FUNC(__imp__sub_82472688) {}

namespace {

struct Cam {
  float zoom, sx, sy;
  int w, h;
} cam;

// The camera and a flat layer's matrices, as the renderer sets them (the setup sub_82471B10, sub_82472740)
void Camera() {
  static const int sizes[][2] = {{1280, 720}, {1920, 1080}, {2560, 1080}, {1024, 768}};
  const int* s = sizes[I(0, 3)];
  cam = {(float)R(0.3, 3.5), (float)R(0, 9000), (float)-R(0, 4000), s[0], s[1]};
  g->W32(0x8291CFAC, cam.h), g->W32(0x8291CFB8, cam.w);
  WF(kRenderer + 664, cam.zoom), WF(kRenderer + 736, cam.sx), WF(kRenderer + 740, cam.sy);
  for (u32 l = 0; l < 11; l++) g->W32(kRenderer + 44 + 4 * l, kView);
  float view[16] = {cam.zoom, 0, 0, 0, 0, cam.zoom, 0, 0, 0, 0, 1, 0, -std::trunc(cam.sx), -std::trunc(cam.sy), 2, 1};
  float proj[16] = {2.0f / cam.w, 0, 0, 0, 0, 2.0f / cam.h, 0, 0, 0, 0, .0005f, 0, 0, 0, .5f, 1};
  for (int i = 0; i < 16; i++) WF(kView + 100 + 4 * i, view[i]), WF(kView + 36 + 4 * i, proj[i]);
  for (int i = 0; i < 4; i++)
    for (int j = 0; j < 4; j++) {
      double v = 0;
      for (int k = 0; k < 4; k++) v += (double)view[4 * i + k] * proj[4 * k + j];
      WF(kRecorder + 128 + 16 * i + 4 * j, (float)v);
    }
}

// How far all corners of a built picture lie beyond one side of the view: 1 = at its edge, below 1 = it may show
double Outside(u32 pic) {
  double side[4] = {1e30, 1e30, 1e30, 1e30};
  const u32 v = g->R32(pic + 424);
  for (u32 i = 0; i < 4; i++) {
    const double p[4] = {RF(v + 40 * i), RF(v + 40 * i + 4), RF(v + 40 * i + 8), 1};
    double w[4] = {}, c[4] = {};
    for (int j = 0; j < 4; j++)
      for (int k = 0; k < 4; k++) w[j] += p[k] * RF(pic + 16 * k + 4 * j);
    for (int j = 0; j < 4; j++)
      for (int k = 0; k < 4; k++) c[j] += w[k] * RF(kRecorder + 128 + 16 * k + 4 * j);
    side[0] = std::min(side[0], -c[0] / c[3]), side[1] = std::min(side[1], c[0] / c[3]);
    side[2] = std::min(side[2], -c[1] / c[3]), side[3] = std::min(side[3], c[1] / c[3]);
  }
  return *std::max_element(side, side + 4);
}

void Sprite(bool atlas) {
  const u32 frames = kData, records = kData + 0x100, record = kData + 0x201, places = kData + 0x400, lists = kData + 0x500,
            cells = kData + 0x600;
  const int n = I(1, 5), big = I(0, 9) == 0 ? 900 : 120;
  g->W32(kSprite + 12, kRes);
  g->W32(kRes + 56, frames), g->W32(kRes + 68, records), g->W32(kRes + 76, lists);
  g->W32(kRes + 96, atlas ? kData + 0x800 : 0), g->W32(kRes + 104, atlas ? places : 0);
  W16(kData + 0x808, 1024), W16(kData + 0x80A, 1024);
  W16(frames, 4);
  const u32 f = 2;
  g->W32(records + 4 * f, record);
  W16(record + 33, I(-big, big)), W16(record + 35, I(-big, big)), W16(record + 41, n);
  const int px = I(0, 500), py = I(0, 500);
  W16(places + 12 * f, I(-big, big)), W16(places + 12 * f + 2, I(-big, big));
  W16(places + 12 * f + 4, px), W16(places + 12 * f + 6, py), W16(places + 12 * f + 8, px + I(1, big)), W16(places + 12 * f + 10, py + I(1, big));
  g->W32(lists + 4 * f, cells);
  for (int i = 0; i < n; i++) {
    W16(cells + 22 * i, I(-big, big)), W16(cells + 22 * i + 2, I(-big, big));
    W16(cells + 22 * i + 10, I(1, big)), W16(cells + 22 * i + 12, I(1, big));
  }
  const int close = I(0, 3);
  const double zw = cam.w / cam.zoom, zh = cam.h / cam.zoom, span = close == 0 ? 8 : 2.5;
  const double cx = cam.sx / cam.zoom + zw / 2 + R(-span, span) * zw, cy = -cam.sy / cam.zoom + zh / 2 + R(-span, span) * zh;
  g->W32(kPart + 4, kSprite), W16(kPart + 8, f), g->W8(kPart + 12, 1);
  WF(kPart + 16, (float)std::floor(cx)), WF(kPart + 20, (float)std::floor(cy)), WF(kPart + 24, (float)I(-9, 9)), WF(kPart + 28, (float)I(-9, 9));
  g->W32(kPart + 48, I(0, 3)), g->W32(kPart + 56, 0xFFFFFFFF);
  static const u32 layers[] = {2, 3, 3, 3, 5};
  g->W32(kSprite + 120, layers[I(0, 4)]), g->W8(kSprite + 164, 1), g->W32(kSprite + 160, 0), g->W8(kSprite + 142, 0);
  static const u32 shaders[] = {0, 1, 2, 3, 4, 6, 7};
  W16(kSprite + 92, shaders[I(0, 6)]);
  W16(kSprite + 116, I(0, 3) ? 0 : I(-200, 200)), W16(kSprite + 118, I(0, 3) ? 0 : I(-200, 200));
  WF(kSprite + 36, (float)R(0, 100));
  const bool scaled = I(0, 2) == 0;
  WF(kSprite + 40, scaled ? (float)R(-4, 4) : 1), WF(kSprite + 44, scaled ? (float)R(-4, 4) : 1);
  WF(kSprite + 96, (float)I(0, 2000)), g->W8(kSprite + 60, 0x77);
  Rotation(I(0, 2) == 0);
}

void CallPart() {
  PPCContext c = NewContext(kStack + 0x8000);
  c.r3.u64 = kPart, c.lr = 0x82FFFF00;
  const u32 sp = c.r1.u32;
  gen_sub_8225BA80(c, g->base());
  EXPECT(c.r1.u32 == sp && c.lr == 0x82FFFF00, "the part draw returns as the game's");
}
u32 Count(u32 layer) {
  const u32 l = kRenderer + dl::kLayerFirst + dl::kLayerSize * layer;
  return (g->R32(l + 8) - g->R32(l + 4)) / 4;
}
void ClearLayers() {  // (new memory: the lists and the stand-ins' blocks are forgotten)
  for (u32 l = 0; l < dl::kLayers; l++)
    for (u32 at = 4; at <= 12; at += 4) g->W32(kRenderer + dl::kLayerFirst + dl::kLayerSize * l + at, 0);
  dl::NewLaunch();
  g_next = kHeap, g_next_pic = kPics;
}

// the game's filter and sort on a vector of pictures
std::vector<u32> Sorted(const std::vector<u32>& in) {
  const u32 vec = kRenderer + 0x1000, out = vec + 0x40, data = kHeap + 0x1000000, copy = kHeap + 0x1400000;
  for (u32 i = 0; i < in.size(); i++) g->W32(data + 4 * i, in[i]);
  g->W32(vec + 4, data), g->W32(vec + 8, data + 4 * (u32)in.size());
  g->W32(out + 4, copy), g->W32(out + 8, copy + 4 * (u32)in.size());
  PPCContext c = NewContext(kStack + 0xF000);
  c.r3.u64 = out, c.r4.u64 = vec;
  gen_sub_8261AF78(c, g->base());
  const u32 end = g->R32(out + 8);
  c = NewContext(kStack + 0xF000);
  c.r3.u64 = copy, c.r4.u64 = end, c.r5.u64 = (end - copy) / 4;
  gen_sub_8261B770(c, g->base());
  std::vector<u32> r;
  for (u32 a = copy; a < end; a += 4) r.push_back(g->R32(a));
  return r;
}

}  // namespace

int main() {
  std::setvbuf(stdout, nullptr, _IONBF, 0);
  off::SetOption(true);  // (the player's setting; off, its default, is at the end)
  GuestMem m;
  g = &m;
  m.Map(0x82100000, 0x10000), m.Map(0x821D0000, 0x20000), m.Map(0x8291C000, 0x2000), m.Map(0x828F5000, 0x1000);
  m.Map(0x82060000, 0x10000);  // (the distortion's constants)
  m.Map(0x40000000, 0x10000), m.Map(kPics, 0x1000000), m.Map(kHeap, 0x2000000), m.Map(kStack, 0x10000);
  WF(0x82103838, 0.5f), WF(0x82102FDC, 1.0f), WF(0x821030C4, 0.0f);  // the draw's constants
  m.W32(dl::kRendererGlobal, kRenderer);
  for (u32 i = 0; i < 8; i++) m.W32(kShaders + 4 * i, 0x60000000 + 0x100 * i);
  g->W8(kRenderer + dl::kLayerFirst + dl::kLayerSize * 3 + 44, 1);  // layer 3 has a lock

  // ---- random sprites and cameras
  u32 culled = 0, skipped = 0, away = 0, shown = 0;
  double least = 1e9;
  for (u32 i = 0; i < 300000 && g_fail < 20; i++) {
    if (i % 16 == 0) Camera();
    ClearLayers();
    Sprite(i & 1);
    off::SetDrawAll(true);
    g_built = 0;
    CallPart();
    EXPECT(g_built == 1, "the game builds every picture (%u)", g_built);
    const u32 pic = g_added;
    const double out = Outside(pic);
    const u8 flip = g->R8(kSprite + 60);
    EXPECT(!off::Skip(g->base(), kRecorder, pic), "HOD_DRAW_ALL records everything");
    off::SetDrawAll(false);
    const bool skip = off::Skip(g->base(), kRecorder, pic);
    if (std::fabs(out - 1.5) > 0.01) EXPECT(skip == (out > 1.5), "recorded or not: %d at %f", skip, out);
    skipped += skip, shown += out < 1, away += out > 1.5;

    const u32 layer = g->R32(kSprite + 120), depth = g->R32(kSprite + 96);
    g->W8(kSprite + 60, 0x77);
    g_built = 0;
    CallPart();
    if (g_built) {
      EXPECT(Count(layer) == 0, "built: no stand-in");
      continue;
    }
    culled++, least = std::min(least, out);
    EXPECT(out > 1.9, "not built: the game's picture is far outside (%f)", out);
    EXPECT(g->R8(kSprite + 60) == flip, "the flip is kept for the hit boxes");
    EXPECT(Count(layer) == 1, "its stand-in (%u)", Count(layer));
    const u32 entry = g->R32(g->R32(kRenderer + dl::kLayerFirst + dl::kLayerSize * layer + 4)), in = g->R32(entry);
    EXPECT(off::IsStandIn(g->base(), in) && g->R32(in + 412) == depth && g->R8(entry + 4) == 0, "its depth, not released");
    EXPECT(in + 408 == entry + 8 && (entry - 24) % 64 == 0, "inside its slot");
    EXPECT(g->R32(in + 392) == 0, "no corners for the push to scale");
    EXPECT(off::Skip(g->base(), kRecorder, in), "the record job passes it over");
  }
  EXPECT(off::Total().wrong == 0, "no stand-in was wrong (%u)", off::Total().wrong);
  EXPECT(culled > 50000 && shown > 10000 && away > culled, "the draw tells them apart");
  EXPECT(g_locks == g_unlocks, "every lock taken is given back");
  std::printf("300000 sprites: %u touch the view, %u far outside; %u not built (the nearest at %.2f), %u not recorded\n", shown, away,
              culled, least, skipped);

  // ---- what is always drawn
  const auto far_sprite = [&] {
    ClearLayers();
    Camera();
    Sprite(true);
    W16(kData + 0x201 + 33, 0), W16(kData + 0x201 + 35, 0);
    WF(kSprite + 40, 1), WF(kSprite + 44, 1), W16(kSprite + 92, 2), g->W32(kSprite + 120, 3);
    WF(kPart + 16, 200000.0f);
    g_built = 0;
  };
  const auto drawn = [&](const char* what, bool want) {
    CallPart();
    EXPECT((g_built == 1) == want && Count(3) == (want ? 0u : 1u), "%s: built %u", what, g_built);
    if (want) EXPECT(g->R32(g_added + 424) != 0, "%s: a whole picture", what);
  };
  far_sprite(), drawn("a plain sprite far outside", false);
  for (const u32 l : {0u, 1u, 4u, 6u, 7u, 8u, 9u, 10u}) far_sprite(), g->W32(kSprite + 120, l), drawn("another layer", true);
  far_sprite(), W16(kSprite + 92, 5), drawn("the distortion", true);
  far_sprite(), g->W8(kSprite + 142, 1), drawn("a palette cycle", true);
  far_sprite(), g_hooked = true, drawn("a hooked draw", true), g_hooked = false;
  far_sprite(), WF(kSprite + 40, NAN), drawn("a scale that is no number", true);
  far_sprite(), WF(kSprite + 36, INFINITY), drawn("a depth that is no number", true);
  far_sprite(), g->W32(kView + 100 + 12, 0x3F800000), drawn("a view with perspective", true);
  far_sprite(), g_no_memory = true, drawn("no memory for the stand-in", true), g_no_memory = false;
  far_sprite(), g->W8(kSprite + 164, 0), g->W32(kSprite + 160, kPics + 0x800000), g->W32(kPics + 0x800000 + 424, kPics + 0x900000),
      drawn("a picture of its own, drawn once a frame", false);
  // the animated draw's call: r29 asks for the picture; a picture of its own is left out for the part draw only (its caller)
  struct Clip {
    bool wants, own;
    u32 from;
    bool built;
  };
  for (const Clip& t : {Clip{false, false, 0x82399B44, false}, Clip{true, false, 0x8225C788, true}, Clip{false, true, 0x8225C788, false},
                        Clip{false, true, 0x8225C79C, false}, Clip{false, true, 0x82399B44, true}, Clip{true, true, 0x8225C788, true}}) {
    const bool wants = t.wants;
    far_sprite();
    if (t.own) g->W8(kSprite + 164, 0), g->W32(kSprite + 160, kPics + 0x800000), g->W32(kPics + 0x800000 + 424, kPics + 0x900000);
    g->W32(kStack + 0x8000 + 168, t.from);
    PPCContext c = NewContext(kStack + 0x8000);
    c.r3.u64 = kSprite, c.r4.u64 = 2, c.r5.u64 = 200000, c.r7.u64 = 1, c.r29.u64 = wants ? kData + 0x900 : 0;
    HodOffscreen_Clip(c, g->base());
    EXPECT(g_built == (t.built ? 1u : 0u) && (c.r3.u32 != 0) == t.built, "the animated draw, picture wanted %d, its own %d, from %08X", wants,
           t.own, t.from);
  }

  // ---- the record job: pictures that are not a sprite's quad are recorded
  far_sprite(), off::SetDrawAll(true), CallPart(), off::SetDrawAll(false);
  const u32 pic = g_added;
  EXPECT(off::Skip(g->base(), kRecorder, pic), "a far picture is passed over");
  const auto change = [&](u32 at, u32 v, const char* what) {
    const u32 old = g->R32(at);
    g->W32(at, v);
    EXPECT(!off::Skip(g->base(), kRecorder, pic), "%s: recorded", what);
    g->W32(at, old);
  };
  change(pic + 76, 0x12345678, "another shader"), change(pic + 76, g->R32(kShaders + 20), "the distortion");
  change(pic + 384, 4, "no quads"), change(pic + 404, 0x1000, "its own indices"), change(pic + 400, 20, "other corners");
  change(pic + 416, 0, "no corners"), change(g->R32(pic + 424), 0x7FC00000, "a corner that is no number");
  change(pic + 48, 0x7FC00000, "a matrix that is no number");
  change(pic + 428, pic + 432, "a text of two parts (mixedtext.h)");

  // ---- the order: some pictures as stand-ins, the same places
  for (const u32 n : {5u, 32u, 33u, 41u, 500u, 3000u, 17000u})
    for (const int depths : {1, 7, 100000}) {
      std::vector<u32> real, mixed;
      for (u32 i = 0; i < n; i++) {
        const u32 p = kPics + 512 * i, e = kHeap + 64 * i;
        g->W32(p + 408, 0x1C4), g->W32(p + 416, 4), g->W32(p + 420, 0), WF(p + 412, (float)I(0, depths));
        real.push_back(p);
        const u32 s = e + 8 - 408;
        g->W32(s + 408, off::kStandIn), g->W32(s + 412, g->R32(p + 412)), g->W32(s + 416, 1), g->W32(s + 420, 0);
        mixed.push_back(I(0, 3) ? s : p);
      }
      const auto a = Sorted(real), b = Sorted(mixed);
      bool same = a.size() == n && b.size() == n;
      for (u32 i = 0; same && i < n; i++) same = b[i] == a[i] || (b[i] + 408 - 8 - kHeap) / 64 == (a[i] - kPics) / 512;
      EXPECT(same, "%u pictures of %d depths: the same order (%zu, %zu)", n, depths, a.size(), b.size());
    }

  // ---- the camera moved after the draw: one log line, no more stand-ins
  far_sprite(), CallPart();
  const u32 in = g->R32(g->R32(g->R32(kRenderer + dl::kLayerFirst + dl::kLayerSize * 3 + 4)));
  for (const u32 at : {0u, 20u, 48u, 52u}) WF(kRecorder + 128 + at, 0);  // (a camera that shows its place)
  EXPECT(off::Skip(g->base(), kRecorder, in), "a wrong stand-in has nothing to record");
  EXPECT(off::Total().wrong == 1, "  it is counted");
  far_sprite(), drawn("after a wrong stand-in", true);
  off::StageEnd();
  off::NewLaunch();
  far_sprite(), drawn("a new launch", false);

  // ---- the player's setting: off draws everything; a test command's choice ends with its stage, or at the next change
  off::SetOption(false);
  far_sprite(), drawn("the setting is off", true);
  off::StageEnd();
  far_sprite(), drawn("off, the next stage", true);
  off::NewLaunch();
  far_sprite(), drawn("off, a new launch", true);
  off::SetDrawAll(false);
  far_sprite(), drawn("off, a test command asks for the cut", false);
  off::StageEnd();
  far_sprite(), drawn("  and its stage ended", true);
  off::SetOption(true);
  far_sprite(), drawn("the setting is on", false);
  off::SetDrawAll(true);
  off::StageEnd();
  far_sprite(), drawn("on, a test command's all ended with its stage", false);

  std::printf("%s: pictures outside the screen (%d failures)\n", g_fail ? "FAIL" : "PASS", g_fail);
  return g_fail != 0;
}
