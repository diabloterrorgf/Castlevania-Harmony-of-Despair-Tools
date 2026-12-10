// The base-game engine's body sprites (hodai_exe.h ClassInfo::body_a / body_b / anim_idx, AI_ENGINE_SHARED_RULES.md
// section 3): the picture actions act on every body sprite, hide / show remember what was shown, and `anim` plays on the anim
// sprite and swaps the pose sprites out as the class's own code does (Cave Troll, Aliorumnas); a class without a kBody
// entry keeps its first sprite only. Built and run by bodyparts_test.py. A fake guest memory with two sprite lists.
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <vector>
#include "hodai_exe.h"

static std::vector<uint8_t> mem(0x40000);
static bool ok_fn(uint8_t*, uint32_t a, uint32_t n, uint32_t) { return a >= 0x100 && a + n <= mem.size(); }
static void set_anim_fn(void*, uint8_t*) {}
static void scale_fn(void*, uint8_t*) {}
static uint32_t g_played = 0, g_played_n = 0xFFFF, g_scaled = 0;
static bool call_fn(void*, uint8_t* b, hodexe::GuestFn fn, const uint64_t* a, int, const double*, uint64_t* r3) {
  if (fn == set_anim_fn) {   // (sub_8225CEC0: +8 the animation, +0x48 loop, +0x49 playing)
    g_played = uint32_t(a[0]);
    g_played_n = uint32_t(a[1]);
    b[g_played + 8] = uint8_t(a[1] >> 8);
    b[g_played + 9] = uint8_t(a[1]);
    b[g_played + 0x48] = uint8_t(a[2]);
    b[g_played + 0x49] = 1;
    *r3 = 0;
    return true;
  }
  if (fn == scale_fn) { g_scaled++; *r3 = 0; return true; }
  return false;
}

static int fails = 0;
static void expect(const char* what, long got, long want) {
  if (got != want) { std::printf("FAIL %s: %ld, want %ld\n", what, got, want); fails++; }
}

constexpr uint32_t kObj = 0x1000, kVtAnim = 0x20000, kVtPose = 0x20200, kInner = 0x21000;
constexpr uint32_t kListA = 0x22000, kListB = 0x22100, kSpr = 0x23000, kSprStep = 0x100;

static void vtable(uint32_t vt) {   // (the leaves the engine checks: vt+0x20 show, +0x38 offset, +0x50 scale, +0x64
                                     // rotation, +0x8C colour)
  hodexe::st32(mem.data(), vt + 0x20, hodexe::kFnSprShow);
  hodexe::st32(mem.data(), vt + 0x38, hodexe::kFnSprOffBox);
  hodexe::st32(mem.data(), vt + 0x50, hodexe::kFnSprScaleFn);
  hodexe::st32(mem.data(), vt + 0x64, hodexe::kFnSprRot);
  hodexe::st32(mem.data(), vt + 0x8C, hodexe::kFnSprColor);
}

// na sprites in +260 (animated class), nb in +244 (pose class); visible bytes from va / vb (bit i)
static uint32_t spr(int l, int i) { return kSpr + (l * 16 + i) * kSprStep; }
static void setup(int na, int nb, uint32_t va, uint32_t vb) {
  std::fill(mem.begin(), mem.end(), 0);
  uint8_t* b = mem.data();
  vtable(kVtAnim);
  vtable(kVtPose);
  hodexe::st32(b, kObj + hodexe::kSprites + 4, kListA);
  hodexe::st32(b, kObj + hodexe::kSprites + 8, kListA + 4 * na);
  hodexe::st32(b, kObj + hodexe::kSprites2 + 4, kListB);
  hodexe::st32(b, kObj + hodexe::kSprites2 + 8, kListB + 4 * nb);
  for (int l = 0; l < 2; l++)
    for (int i = 0; i < (l ? nb : na); i++) {
      uint32_t p = spr(l, i);
      hodexe::st32(b, (l ? kListB : kListA) + 4 * i, p);
      hodexe::st32(b, p, l ? kVtPose : kVtAnim);
      hodexe::st32(b, p + 4, kInner);
      b[p + hodexe::kSprVisible] = ((l ? vb : va) >> i) & 1;
      hodexe::st32(b, p + hodexe::kSprColor, 0xFFFFFFFFu);
    }
  b[kObj + hodexe::kActivated] = 1;
}
static int vis(int l, int i) { return mem[spr(l, i) + hodexe::kSprVisible]; }
static int alpha(int l, int i) { return mem[spr(l, i) + hodexe::kSprColor + 3]; }

int main() {
  hodexe::Services sv;
  sv.ok = ok_fn;
  sv.call = call_fn;
  sv.set_anim = set_anim_fn;
  sv.scale = scale_fn;
  sv.pic_ok = true;
  hodexe::ClassInfo plain, troll, maze;
  troll.body_a = 1; troll.body_b = 1; troll.anim_idx = 0;
  maze.body_a = 2; maze.body_b = 0xF; maze.anim_idx = 1;
  uint8_t* b = mem.data();
  double one = 1, zero = 0, half = 50, ofs[2] = {5, -3};

  {   // a class without a body entry: the first sprite only, as before
    setup(2, 1, 0x3, 0x1);
    hodexe::Enemy e;
    hodexe::ExeHost h(nullptr, b, kObj, e, sv, plain, hodexe::MODE_EXTEND);
    h.ext(34, &half, 1);
    expect("plain opacity first", alpha(0, 0), 127);
    expect("plain opacity second untouched", alpha(0, 1), 255);
    expect("plain opacity +244 untouched", alpha(1, 0), 255);
    h.ext(37, &zero, 1);
    expect("plain hide first", vis(0, 0), 0);
    expect("plain hide second untouched", vis(0, 1), 1);
    h.ext(37, &one, 1);
    expect("plain show first", vis(0, 0), 1);
    h.anim(3);
    expect("plain anim on the first", long(g_played), long(spr(0, 0)));
    expect("plain anim: +244 left shown", vis(1, 0), 1);
    h.ext(37, &one, 1);   // (a show with no hide before: the first sprite)
    expect("plain show again", vis(0, 0), 1);
  }
  {   // the Cave Troll: its pose (+244's first) shown, its animated sprite hidden, as its vt+8 leaves them
    setup(3, 1, 0x0, 0x1);
    hodexe::Enemy e;
    hodexe::ExeHost h(nullptr, b, kObj, e, sv, troll, hodexe::MODE_EXTEND);
    h.ext(34, &half, 1);
    expect("troll opacity anim sprite", alpha(0, 0), 127);
    expect("troll opacity pose", alpha(1, 0), 127);
    expect("troll opacity effect untouched", alpha(0, 1), 255);
    h.ext(33, ofs, 2);
    expect("troll offset pose", long(hodexe::ldf(b, spr(1, 0) + hodexe::kSprOffX)), 5);
    expect("troll offset anim", long(hodexe::ldf(b, spr(0, 0) + hodexe::kSprOffX + 4)), -3);
    g_scaled = 0;
    h.ext(36, &one, 1);
    expect("troll scale both", g_scaled, 2);
    // hide remembers the pose; show brings back only it
    h.ext(37, &zero, 1);
    expect("troll hide pose", vis(1, 0), 0);
    expect("troll hide anim stays hidden", vis(0, 0), 0);
    h.ext(37, &one, 1);
    expect("troll show pose", vis(1, 0), 1);
    expect("troll show: anim sprite not shown", vis(0, 0), 0);
    // anim: played on +260's first, the pose hidden and it shown
    h.anim(2);
    expect("troll anim on +260 first", long(g_played), long(spr(0, 0)));
    expect("troll anim n", g_played_n, 2);
    expect("troll anim shows anim sprite", vis(0, 0), 1);
    expect("troll anim hides pose", vis(1, 0), 0);
    expect("troll anim leaves effect hidden", vis(0, 1), 0);
    // hidden by the script, an anim keeps it hidden, and the next show shows the anim sprite alone
    h.ext(37, &zero, 1);
    expect("troll hide after anim", vis(0, 0), 0);
    b[spr(1, 0) + hodexe::kSprVisible] = 0;
    h.anim(3);
    expect("troll anim while hidden: anim sprite stays hidden", vis(0, 0), 0);
    expect("troll anim while hidden: pose stays hidden", vis(1, 0), 0);
    h.ext(37, &one, 1);
    expect("troll show after hidden anim: anim sprite", vis(0, 0), 1);
    expect("troll show after hidden anim: pose not", vis(1, 0), 0);
    // a show with no hide before shows the anim sprite, not both
    hodexe::Enemy e2;
    setup(3, 1, 0x0, 0x0);
    hodexe::ExeHost h2(nullptr, b, kObj, e2, sv, troll, hodexe::MODE_EXTEND);
    h2.ext(37, &one, 1);
    expect("troll first show: anim sprite", vis(0, 0), 1);
    expect("troll first show: pose not", vis(1, 0), 0);
  }
  {   // Aliorumnas: +260[0] (facing only) and [1] (animated) hidden, [2] its glow shown, +244[0] its pose shown,
      // [1..3] other poses hidden, [4] a death copy hidden
    setup(3, 5, 0x4, 0x1);
    hodexe::Enemy e;
    hodexe::ExeHost h(nullptr, b, kObj, e, sv, maze, hodexe::MODE_EXTEND);
    h.ext(34, &half, 1);
    expect("maze opacity anim sprite", alpha(0, 1), 127);
    expect("maze opacity pose 3", alpha(1, 3), 127);
    expect("maze opacity first untouched", alpha(0, 0), 255);
    expect("maze opacity glow untouched", alpha(0, 2), 255);
    expect("maze opacity death copy untouched", alpha(1, 4), 255);
    h.anim(1);
    expect("maze anim on +260[1]", long(g_played), long(spr(0, 1)));
    expect("maze anim shows +260[1]", vis(0, 1), 1);
    expect("maze anim hides pose", vis(1, 0), 0);
    expect("maze anim leaves first hidden", vis(0, 0), 0);
    expect("maze anim leaves glow shown", vis(0, 2), 1);
    expect("maze anim_done reads +260[1]", h.anim_done() ? 1 : 0, 0);
    b[spr(0, 1) + 0x48] = 0;
    b[spr(0, 1) + 0x49] = 0;
    h.done_c = -1;
    expect("maze anim_done after its end", h.anim_done() ? 1 : 0, 1);
    // its own code shows a pose again; hide / show keep that pose, not the anim sprite
    b[spr(0, 1) + hodexe::kSprVisible] = 0;
    b[spr(1, 2) + hodexe::kSprVisible] = 1;
    h.ext(37, &zero, 1);
    expect("maze hide pose 2", vis(1, 2), 0);
    h.ext(37, &zero, 1);   // (a second hide adds nothing)
    h.ext(37, &one, 1);
    expect("maze show pose 2", vis(1, 2), 1);
    expect("maze show: other poses hidden", vis(1, 0), 0);
    expect("maze show: anim sprite hidden", vis(0, 1), 0);
    expect("maze show: death copy hidden", vis(1, 4), 0);
  }
  {   // a missing anim sprite (maze's list too short): nothing played, nothing swapped
    setup(1, 1, 0x0, 0x1);
    hodexe::Enemy e;
    hodexe::ExeHost h(nullptr, b, kObj, e, sv, maze, hodexe::MODE_EXTEND);
    g_played = 0;
    h.anim(1);
    expect("maze short list: not played", long(g_played), 0);
    expect("maze short list: pose kept", vis(1, 0), 1);
  }
  std::printf(fails ? "%d failed\n" : "body sprites: all passed\n", fails);
  return fails ? 1 : 0;
}
