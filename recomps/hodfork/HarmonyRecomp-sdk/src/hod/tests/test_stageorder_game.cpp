// OpenHoD: a script's orders (stageorder.h) on the game's own lamp, shutters and lever: their updates and handlers as the
// game has them (gen/stageorder_objects.inc), read through look.h, which says where each keeps its state.
//
// 1. A lamp told on and off turns, and each order gets done.
// 2. A lever told on, off, on, at any distance and frame rate: it ends on, and the shutters and the lamp it works with it.
//    Without the order of things (May) a shutter ends shut: the control.
// 3. The lamp or a shutter told against its lever: as it was asked last.
#include "gen_harness.h"

#include <rex/ppc/fpu.h>

#include <array>
#include <utility>
#include <vector>

#include "../stageorder/look.h"
#include "../stageorder/stageorder.h"

using gen_harness::GuestMem;
using gen_harness::NewContext;
using rex::f32;
using rex::f64;
using rex::ppc::simd::kVectorMaskL;
using namespace hod::stageorder;

namespace {
constexpr u32 kStack = 0x70000000, kObj = 0x40000000, kObjSize = 0x1000, kVt = 0x41000000, kList = 0x41001000, kMsg = 0x41002000, kMethod = 0x83000000;
enum : size_t { kLeverAt, kLampAt, kVAt, kHAt, kCount };
constexpr u32 At(size_t i) { return kObj + kObjSize * static_cast<u32>(i); }
constexpr u32 Handle(size_t i) { return 0x00010000u + static_cast<u32>(i); }

GuestMem* g_m = nullptr;
struct Mail {
  u32 what, to;
  bool on;
};
std::vector<Mail> g_mail;
int g_bad = 0, g_checks = 0;
#define CHECK(c, ...)                                                                                           \
  do {                                                                                                          \
    ++g_checks;                                                                                                 \
    if (!(c)) ++g_bad, std::printf("FAIL line %d: ", __LINE__), std::printf(__VA_ARGS__), std::printf("\n");    \
  } while (0)
}  // namespace

// What the copies call. (The compiler's own: r25 to r31 kept on the stack for a call)
namespace {
std::vector<PPCContext> g_saved;
void Restore(PPCContext& c) {
  const PPCContext& s = g_saved.back();
  c.r25 = s.r25, c.r26 = s.r26, c.r27 = s.r27, c.r28 = s.r28, c.r29 = s.r29, c.r30 = s.r30, c.r31 = s.r31;
  g_saved.pop_back();
}
}  // namespace
extern "C" {
REX_FUNC(__savegprlr_25) { g_saved.push_back(ctx); }
REX_FUNC(__restgprlr_25) { Restore(ctx); }
REX_FUNC(__savegprlr_29) { g_saved.push_back(ctx); }
REX_FUNC(__restgprlr_29) { Restore(ctx); }
REX_FUNC(__imp__RtlEnterCriticalSection) {}
REX_FUNC(__imp__RtlLeaveCriticalSection) {}
REX_FUNC(sub_82250AD8) {}   // (sounds, pictures, collision, the base class's handler)
REX_FUNC(sub_82372518) {}
REX_FUNC(sub_82372C10) {}
REX_FUNC(sub_8238AFB8) {}
REX_FUNC(sub_82393C08) {}
REX_FUNC(sub_82396088) {}
REX_FUNC(sub_823A5D10) {}
REX_FUNC(sub_823A5DB0) {}
REX_FUNC(sub_82599310) {}
REX_FUNC(sub_824761F0) { ctx.r3.u64 = 0; }
REX_FUNC(sub_825B7BF8) { ctx.r3.u64 = 0; }
REX_FUNC(sub_823BCE28) {   // (shutterH's move: here a second, then +228 = 3 as in the game)
  const u32 a = ctx.r3.u32, n = g_m->R32(a + 0xF00) + 1;
  g_m->W32(a + 0xF00, n >= 60 ? 0 : n);
  if (n >= 60) g_m->W32(a + 228, 3);
}
REX_FUNC(sub_825FC4B0) { ctx.r3.u64 = kMsg; }   // (a message: filled, then posted at once)
REX_FUNC(sub_825BECC0) {
  const u32 m = ctx.r3.u32, what = g_m->R32(m + 4) & 0x7FFFFFFF;
  if (what == 522) g_mail.push_back({what, g_m->R32(m + 12), g_m->R8(m + 20) != 0});
}
}
#include "gen/stageorder_objects.inc"

namespace {
void Method(PPCContext& c, u8*) { c.r3.u64 = 0; }
PPCFunc* Resolve(u32 a) { return a == kMethod ? &Method : nullptr; }

void PutF(u32 a, float f) {
  u32 v;
  std::memcpy(&v, &f, 4);
  g_m->W32(a, v);
}
void Call(PPCFunc* f, u32 r3, u32 r4, double f1) {
  PPCContext c = NewContext(kStack + 0x8000);
  c.r3.u64 = r3, c.r4.u64 = r4, c.f1.f64 = f1;
  f(c, g_m->base());
}

struct Stage {
  std::array<Want, kCount> want;
  std::array<bool, kCount> has{};
  std::array<Progress, kCount> progress;
  uint64_t n = 0;
  float dt = 1.0f / 60.0f;
  bool linked = true;

  Stage() {
    g_mail.clear();
    std::memset(g_m->At(kObj), 0, kObjSize * kCount);
    for (size_t i = 0; i < kCount; ++i) g_m->W32(At(i), kVt), g_m->W32(At(i) + 4, Handle(i));
    const u32 lever = At(kLeverAt), lamp = At(kLampAt);
    g_m->W32(lever + 228, 2), g_m->W32(lever + 12, 1), g_m->W32(lever + 212, kList), g_m->W32(lever + 216, kList + 12);
    for (u32 i = 0; i < 3; ++i) g_m->W32(kList + 4 * i, Handle(kLampAt + i)), g_m->W32(lamp + 228 + 4 * i, 57 + i);
    g_m->W32(lamp + 276, 1), PutF(lamp + 296, 0.5f);
    for (const size_t i : {kVAt, kHAt}) g_m->W32(At(i) + 228, 1);
    PutF(At(kVAt) + 264, 1.0f), g_m->W32(At(kVAt) + 256, 64), g_m->W32(At(kVAt) + 276, kVt);
  }
  static Class ClassAt(size_t i) { return i == kLeverAt ? Class::kLever : i == kLampAt ? Class::kLight : Class::kShutter; }
  See Look(size_t i) const { return LookAt(g_m->base(), ClassAt(i), i == kVAt ? "shutterV" : i == kHAt ? "shutterH" : "", At(i)); }
  void Tell(size_t i, bool on) {
    Want now{.on = on, .number = ++n};
    if (has[i]) Follow(Parts(), i, &now);
    want[i] = now, has[i] = true;
  }
  std::vector<Part> Parts() const {
    std::vector<Part> all(kCount);
    for (size_t i = 0; i < kCount; ++i) all[i] = {ClassAt(i), Look(i), has[i] ? &want[i] : nullptr, progress[i], {}};
    EachWorked(g_m->base(), At(kLeverAt), [&](u32 h) { all[kLeverAt].works.push_back(h - Handle(0)); });
    return all;
  }
  void Frame() {   // (as stageorder_game.cpp Work, then the game's own frame)
    std::vector<Part> all = Parts();
    for (size_t i = 0; i < kCount; ++i) {
      if (!has[i] || (linked && !May(all, i))) continue;
      const Act a = Step(all[i].cls, want[i], all[i].see, &progress[i]);
      all[i].progress = progress[i];
      if (a == Act::kNone) continue;
      if (a == Act::kAgain) {
        Call(gen_sub_823A82D0, At(i), 0, 0);
      } else if (i == kLeverAt) {
        g_m->W32(kMsg + 0x104, a == Act::kOn ? 2 : 3), g_m->W32(kMsg + 0x110, Handle(i));
        Call(gen_sub_823A8250, At(i), kMsg + 0x100, 0);
      } else {
        g_mail.push_back({522, Handle(i), a == Act::kOn});
      }
      if (i == kLeverAt) all[i].see.idle = false;
    }
    for (const Mail& m : std::exchange(g_mail, {})) {
      const size_t to = m.to - Handle(0);
      g_m->W32(kMsg + 0x204, m.what), g_m->W8(kMsg + 0x214, m.on);
      Call(to == kLampAt ? gen_sub_82395D28 : to == kVAt ? gen_sub_823A5CE0 : gen_sub_823BCC80, At(to), kMsg + 0x200, 0);
    }
    Call(gen_sub_823A7E18, At(kLeverAt), 0, dt), Call(gen_sub_82395968, At(kLampAt), 0, dt);
    Call(gen_sub_823A55B0, At(kVAt), 0, dt), Call(gen_sub_823BC700, At(kHAt), 0, dt);
  }
  void Run(double seconds) {
    for (double t = 0; t < seconds; t += dt) Frame();
  }
  bool Is(size_t i, bool on) const { return Look(i).idle && Look(i).state == on; }
  bool Done(size_t i) const { return progress[i].done == want[i].number; }
};
}  // namespace

int main() {
  GuestMem m;
  g_m = &m;
  gen_harness::g_resolve = &Resolve;
  m.Map(kStack, 0x10000), m.Map(kObj, kObjSize * kCount), m.Map(kVt, 0x4000);
  for (u32 i = 0; i < 0x200; i += 4) m.W32(kVt + i, kMethod);
  // (the game's constants that the copies read, and its heap's and sound's globals: only read, the fakes ignore them)
  for (const u32 page : {0x82102000u, 0x82103000u, 0x821C0000u, 0x821D4000u, 0x821D8000u, 0x821E0000u, 0x828F5000u, 0x828F7000u, 0x8291D000u, 0x82923000u}) m.Map(page, 0x1000);
  for (const auto& [a, f] : {std::pair<u32, float>{0x82102FDC, 1.0f}, {0x821030C4, 0.0f}, {0x821030C8, -1.0f}, {0x821037D8, 0.1f}, {0x82103838, 0.5f}, {0x82103B00, 10.0f},
                             {0x821C06C4, 0.4f}, {0x821D4AC4, 2.5f}, {0x821D8700, 5.0f}, {0x821D8F38, 2.0f}, {0x829236A8, -1.5707963f}})
    PutF(a, f);

  for (const float fps : {30.0f, 60.0f, 144.0f}) {
    {
      Stage s;
      s.dt = 1.0f / fps;
      CHECK(s.Is(kLampAt, false), "a lamp at rest takes an order");
      s.Tell(kLampAt, true), s.Run(1.0);
      CHECK(s.Is(kLampAt, true) && s.Done(kLampAt), "a lamp told on, %g FPS", fps);
      s.Tell(kLampAt, false), s.Run(0.1);
      CHECK(!s.Look(kLampAt).idle && s.Look(kLampAt).state && !s.Look(kLampAt).Goes(), "a lamp turns, %g FPS", fps);
      s.Tell(kLampAt, true), s.Run(2.0);
      CHECK(s.Is(kLampAt, true) && s.Done(kLampAt), "a lamp told on as it goes out, %g FPS", fps);
    }
    for (const double gap : {0.0, 0.1, 0.25, 0.32, 0.6, 1.1, 3.0})
      for (const bool linked : {true, false}) {
        Stage s;
        s.dt = 1.0f / fps, s.linked = linked;
        for (const bool on : {true, false, true}) s.Tell(kLeverAt, on), s.Run(gap);
        s.Run(8.0);
        const bool all_on = s.Is(kLampAt, true) && s.Is(kVAt, true) && s.Is(kHAt, true);
        CHECK(s.Is(kLeverAt, true) && s.Done(kLeverAt), "the lever, %g s apart, %g FPS", gap, fps);
        if (linked) CHECK(all_on, "what it works, %g s apart, %g FPS: lamp %d, shutters %d %d", gap, fps, s.Look(kLampAt).state, s.Look(kVAt).state, s.Look(kHAt).state);
        else if (gap == 0.32) CHECK(!all_on, "the control: a shutter forgets");
      }
    for (const size_t i : {kLampAt, kVAt, kHAt})
      for (const double gap : {0.0, 0.1, 0.25, 0.6, 3.0}) {
        Stage s;
        s.dt = 1.0f / fps;
        s.Tell(kLeverAt, true), s.Run(gap), s.Tell(i, false), s.Run(6.0);
        CHECK(s.Is(kLeverAt, true) && s.Is(i, false), "object %zu told off %g s after its lever on", i, gap);
        s.Tell(kLeverAt, false), s.Tell(i, false), s.Tell(kLeverAt, true), s.Run(8.0);
        CHECK(s.Is(kLeverAt, true) && s.Is(i, true), "object %zu: the lever comes last", i);
      }
  }
  std::printf("test_stageorder_game: %d checks, %d failed\n", g_checks, g_bad);
  return g_bad ? 1 : 0;
}
