// openhod: the DLC walkers' drop to their first floor (ports/fs_dllfall.h, fs_fall_*.cpp) against the modules' own methods.
//
// 1. In an official chapter at any rate, at the frame rate setting 60, below 60 FPS, and once he has landed: bit for bit the
//    original, over made-up objects.
// 2. In a custom level he drops 480 px a second (fuhbsr 120) at 60 to 1000 FPS, also with uneven frames; the call he lands in is the original's.
#include "gen_harness.h"

#include <cmath>

#include "../ports/framestep.h"

#include "gen/fs_fall_fcaxe.inc"
#include "gen/fs_fall_fcbonep.inc"
#include "gen/fs_fall_fcfranc.inc"
#include "gen/fs_fall_fclance.inc"
#include "gen/fs_fall_fcmummy.inc"
#include "gen/fs_fall_fcnomi.inc"
#include "gen/fs_fall_fcpanther.inc"
#include "gen/fs_fall_fcredskl.inc"
#include "gen/fs_fall_fcskl.inc"
#include "gen/fs_fall_fczombi.inc"
#include "gen/fs_fall_fufugubara.inc"
#include "gen/fs_fall_fuhiguruma.inc"
#include "gen/fs_fall_fuhisyouka.inc"
#include "gen/fs_fall_fukyokotsu.inc"
#include "gen/fs_fall_fuhbsr.inc"

extern "C" REX_FUNC(sub_880919C0);
extern "C" REX_FUNC(sub_88111970);
extern "C" REX_FUNC(sub_88A11AC8);
extern "C" REX_FUNC(sub_882118E0);
extern "C" REX_FUNC(sub_88B91B50);
extern "C" REX_FUNC(sub_88891C88);
extern "C" REX_FUNC(sub_88291910);
extern "C" REX_FUNC(sub_88591760);
extern "C" REX_FUNC(sub_88511A20);
extern "C" REX_FUNC(sub_884119B0);
extern "C" REX_FUNC(sub_88E91830);
extern "C" REX_FUNC(sub_89111860);
extern "C" REX_FUNC(sub_88F918C8);
extern "C" REX_FUNC(sub_89211D68);
extern "C" REX_FUNC(sub_89311838);

namespace hod::levelrules {
bool g_mod = false;
bool ModChapter(uint8_t*) { return g_mod; }
}  // namespace hod::levelrules

namespace {
using gen_harness::GuestMem;
int g_checks = 0, g_bad = 0;
#define CHECK(c, ...)                                      \
  do {                                                     \
    ++g_checks;                                            \
    if (!(c)) {                                            \
      if (++g_bad <= 20) std::printf("FAIL line %d: %s: ", __LINE__, #c), std::printf(__VA_ARGS__), std::printf("\n"); \
    }                                                      \
  } while (0)

struct Walker {
  const char* name;
  PPCFunc *gen, *port;
  u32 drop;    // where the module keeps the drop of a call
  u32 landed;  // the byte that he has stood on a floor
  float px = 8.0f;
};
constexpr Walker kWalkers[] = {
    {"fcaxe", &gen_sub_880919C0, &sub_880919C0, 0x88081CF0, 17622},
    {"fcbonep", &gen_sub_88111970, &sub_88111970, 0x88101D04, 17622},
    {"fcfranc", &gen_sub_88A11AC8, &sub_88A11AC8, 0x88A01CFC, 17622},
    {"fclance", &gen_sub_882118E0, &sub_882118E0, 0x88201CE0, 17614},
    {"fcmummy", &gen_sub_88B91B50, &sub_88B91B50, 0x88B81D10, 17618},
    {"fcnomi", &gen_sub_88891C88, &sub_88891C88, 0x88881D6C, 17618},
    {"fcpanther", &gen_sub_88291910, &sub_88291910, 0x88281CDC, 17618},
    {"fcredskl", &gen_sub_88591760, &sub_88591760, 0x88581CEC, 17622},
    {"fcskl", &gen_sub_88511A20, &sub_88511A20, 0x88501D14, 17626},
    {"fczombi", &gen_sub_884119B0, &sub_884119B0, 0x88401CD4, 17614},
    {"fufugubara", &gen_sub_88E91830, &sub_88E91830, 0x88E81CDC, 17614},
    {"fuhiguruma", &gen_sub_89111860, &sub_89111860, 0x89101D14, 17618},
    {"fuhisyouka", &gen_sub_88F918C8, &sub_88F918C8, 0x88F81CFC, 17618},
    {"fukyokotsu", &gen_sub_89211D68, &sub_89211D68, 0x89201F88, 17618},
    {"fuhbsr", &gen_sub_89311838, &sub_89311838, 0x89301CD0, 17608, 2.0f},
};
constexpr u32 kObj = 0x40000000, kSize = 0x5000, kStack = 0x70000000, kX = 164, kY = 168, kAir = 67;
constexpr u32 kNomiOnce = 17636, kNomiDrop = 0x88880000 + 7416, kKyokotsuY = 17716, kHbsrStep = 0x89301CCC, kHbsrKind = 17616;
constexpr u32 kVt = 0x41000000, kMethod = 0x83000000;   // (fuhbsr calls two methods of his as he lands)
void Method(PPCContext& c, u8*) { c.r3.u64 = 0; }
PPCFunc* Resolve(u32 a) { return a == kMethod ? &Method : nullptr; }

u32 g_seed = 1;
u32 Draw() { return g_seed = g_seed * 1664525u + 1013904223u, g_seed >> 8; }
void PutF(GuestMem& m, u32 a, float f) {
  u32 v;
  std::memcpy(&v, &f, 4);
  m.W32(a, v);
}
float GetF(const GuestMem& m, u32 a) {
  const u32 v = m.R32(a);
  float f;
  std::memcpy(&f, &v, 4);
  return f;
}
void Call(GuestMem& m, PPCFunc* f, float dt) {
  PPCContext c = gen_harness::NewContext(kStack + 0x8000);
  c.r3.u64 = kObj;
  c.f1.f64 = dt;
  f(c, m.base());
}
void Ready(GuestMem& m) {
  m.Map(kObj, kSize);
  m.Map(kStack, 0x10000);
  for (const Walker& w : kWalkers) m.Map(w.drop & ~0xFFFu, 0x1000), PutF(m, w.drop, w.px);
  PutF(m, kNomiDrop, 26.0f);
  PutF(m, kHbsrStep, 8.0f);
  m.Map(kVt, 0x1000), m.W32(kVt + 300, kMethod), m.W32(kVt + 652, kMethod);
}

void Same(GuestMem& a, GuestMem& b, const Walker& w, float dt, const char* what) {
  for (int k = 0; k < 200; ++k) {
    for (u32 i = 0; i < kSize; i += 4) a.W32(kObj + i, Draw() << 8 ^ Draw());
    PutF(a, kObj + kX, static_cast<float>(Draw() % 100000) / 10.0f);
    PutF(a, kObj + kY, static_cast<float>(Draw() % 100000) / 10.0f);
    a.W8(kObj + kAir, Draw() % 2), a.W8(kObj + w.landed, Draw() % 2), a.W8(kObj + kNomiOnce, Draw() % 2);
    a.W32(kObj, kVt), a.W32(kObj + kHbsrKind, Draw() % 5);
    if (what[0] == 'l') a.W8(kObj + w.landed, 1);
    std::memcpy(b.At(kObj), a.At(kObj), kSize);
    Call(a, w.gen, dt), Call(b, w.port, dt);
    CHECK(!GuestMem::FirstDiff(a, b, kObj, kSize), "%s, %s, dt %g: +%u", w.name, what, dt, GuestMem::FirstDiff(a, b, kObj, kSize) - kObj);
  }
}

// He hangs in the air for a second, then stands on a floor.
void Drop(GuestMem& m, const Walker& w, float fps, bool uneven) {
  std::memset(m.At(kObj), 0, kSize);
  PutF(m, kObj + kX, 100.0f), PutF(m, kObj + kY, 1000.0f), m.W32(kObj, kVt);
  m.W8(kObj + kAir, 1);
  double t = 0.0;
  while (t < 1.0 - 1e-6) {
    const float dt = 1.0f / fps * (uneven ? 0.5f + static_cast<float>(Draw() % 100) / 100.0f : 1.0f);
    if (dt * 60.0f > 1.0f) break;
    Call(m, w.port, dt);
    t += dt;
  }
  const double want = 1000.0 + 60.0 * w.px * t, y = GetF(m, kObj + kY);
  CHECK(std::fabs(y - want) < 0.2 && GetF(m, kObj + kX) == 100.0f && !m.R8(kObj + w.landed), "%s at %g FPS: %g, not %g", w.name, fps, y, want);
  if (w.landed == 17618 && w.drop == 0x89200000 + 8072)
    CHECK(GetF(m, kObj + kKyokotsuY) == GetF(m, kObj + kY), "%s: his kept place %g", w.name, GetF(m, kObj + kKyokotsuY));
  GuestMem own;
  own.CopyFrom(m);
  own.W8(kObj + kAir, 0), m.W8(kObj + kAir, 0);
  Call(own, w.gen, 1.0f / fps), Call(m, w.port, 1.0f / fps);
  CHECK(m.R8(kObj + w.landed) == 1 && !GuestMem::FirstDiff(own, m, kObj, kSize), "%s lands at %g FPS", w.name, fps);
}
}  // namespace

int main() {
  gen_harness::g_resolve = &Resolve;
  GuestMem a, b;
  Ready(a), Ready(b);
  for (const Walker& w : kWalkers) {
    hod::levelrules::g_mod = false;
    hod::framestep::SetOriginalStepNow(false);
    for (const float fps : {30.0f, 60.0f, 120.0f, 240.0f}) Same(a, b, w, 1.0f / fps, "official chapter");
    hod::levelrules::g_mod = true;
    hod::framestep::SetOriginalStepNow(true);
    for (const float fps : {59.94f, 120.0f}) Same(a, b, w, 1.0f / fps, "the setting 60");
    hod::framestep::SetOriginalStepNow(false);
    for (const float fps : {30.0f, 45.0f, 59.0f}) Same(a, b, w, 1.0f / fps, "below 60 FPS");
    Same(a, b, w, 1.0f / 120.0f, "landed already");
    for (const float fps : {60.0f, 75.0f, 120.0f, 144.0f, 240.0f, 1000.0f}) Drop(b, w, fps, false);
    Drop(b, w, 144.0f, true);
  }
  std::printf("test_fs_dllfall: %d checks, %d failed\n", g_checks, g_bad);
  return g_bad ? 1 : 0;
}
