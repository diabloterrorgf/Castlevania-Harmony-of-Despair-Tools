// OpenHoD: how fast an enemy sinks whose think writes its fall speed anew in every frame (ports/fallshare.h), through
// the base think (ports/grab_think.inc: the class's think, then the collision step) with the game's own collision step
// (gen/enemy_collision.inc: sub_82243EA8 and what it needs) and the Dead Warrior's think port (ports/fs_deadwarrior.cpp).
//
// 1. The Dead Warrior in the four states that write it: 15 px/s at any rate, 20 to 240 FPS, also with other gravity.
// 2. The other states of the table, a think that writes 0: 10 px/s at any rate.
// 3. Before and after: every base class in every state and step, thinks that write 0, leave the speed or add to it, a flat
//    floor, a moving one and a level of random cells (slopes, water, walls, ceilings), 30 to 240 FPS: the whole enemy
//    is bit for bit what the game's own base think (gen_sub_822417E0) makes of it, but for the states of the table.
//    At the frame rate setting 60 those too.
// 4. Collision or gravity off, a landing in a state of the table; the Dead Warrior's leap.
// 5. A copy with the engine that runs it (behaviour/proxy/enemyai/hodai_exe.h) as its think: its AI hovers or sets its own
//    speed with gravity on, in place of the class's think; a Dead Warrior copy beside his own think keeps its jump while he
//    skids in the air.
#include "gen_harness.h"

#include <rex/ppc/fpu.h>
#include <rex/ppc/vmx.h>

#include <array>
#include <cmath>
#include <functional>
#include <vector>

#include "../behaviour/proxy/enemyai/hodai_exe.h"
#include "../grab/grab_game.h"
#include "../ports/fallshare.h"
#include "../ports/framestep.h"

using gen_harness::GuestMem;
using gen_harness::NewContext;
using rex::f32;
using rex::f64;
using rex::ppc::simd::kVectorMaskL;

namespace {
constexpr u32 kObj = 0x40000000, kVt = 0x41000000, kSprVt = kVt + 0x400, kList = 0x42000000, kSprite = kList + 0x1000,
              kInner = kList + 0x3000, kStack = 0x70000000, kStackSize = 0x10000;
constexpr u32 kObjSize = 0x13000;   // (Persephone's state is at 0x127DC)
constexpr u32 kState = 0xF3A4, kDir = 0xF58C, kSub = 0xF594, kSpeed = 0xF598, kTimer = 0xF5A0;
// (every base class's think)
constexpr u32 kThinks[] = {
#define HOD_CAI_CLASS(n, f, v, t, e, b) t,
#define HOD_CAI_HOOK(...)
#define HOD_CAI_HOOK_PORT(...)
#include "../behaviour/clonesai_gen.inc"
#undef HOD_CAI_CLASS
#undef HOD_CAI_HOOK
#undef HOD_CAI_HOOK_PORT
};
constexpr u32 kDeadWarrior = 0x82323778, kOtherThink = 0x83000100, kNothing = 0x83000000;

GuestMem* g_m = nullptr;
int g_floor = 1 << 20;                       // the floor's height (y)
std::function<void(float)> g_think;          // the think of every other class, with its frame time
bool g_real = true;                          // the Dead Warrior's think is his port's
bool g_random = false;                       // a level of random cells
u32 Cell(u32 what, i32 x, i32 y) {   // (the same place always answers the same)
  u32 h = what * 2654435761u ^ static_cast<u32>(x >> 4) * 73856093u ^ static_cast<u32>(y >> 4) * 19349663u;
  h ^= h >> 13, h *= 0x5BD1E995u;
  return h ^ h >> 15;
}

float F(u32 a) {
  const u32 v = g_m->R32(a);
  float f;
  std::memcpy(&f, &v, 4);
  return f;
}
void Put(u32 a, float f) {
  u32 v;
  std::memcpy(&v, &f, 4);
  g_m->W32(a, v);
}
}  // namespace

// ---- what the base think and the Dead Warrior's think call
extern "C" {
// (the game's: a function's own registers, kept in its frame)
static std::vector<std::array<u64, 18>> g_saved;
static void Save(PPCContext& c) {
  std::array<u64, 18> r;
  for (int i = 0; i < 18; ++i) r[i] = (&c.r14)[i].u64;
  g_saved.push_back(r);
}
static void Restore(PPCContext& c) {
  for (int i = 0; i < 18; ++i) (&c.r14)[i].u64 = g_saved.back()[i];
  g_saved.pop_back();
}
REX_FUNC(__savegprlr_26) { Save(ctx); }
REX_FUNC(__restgprlr_26) { Restore(ctx); }
REX_FUNC(__savegprlr_16) { Save(ctx); }
REX_FUNC(__restgprlr_16) { Restore(ctx); }
REX_FUNC(sub_82242798) { ctx.r3.u64 = 0; }
REX_FUNC(sub_8224AE48) {}
REX_FUNC(sub_823C5098) {}
REX_FUNC(sub_825A8088) {}
REX_FUNC(sub_822400E0) {
  REX_STORE_U32(ctx.r3.u32, REX_LOAD_U32(ctx.r4.u32 + 88));
  REX_STORE_U32(ctx.r3.u32 + 4, REX_LOAD_U32(ctx.r4.u32 + 92));
}
REX_FUNC(sub_82240348) { ctx.r3.u64 = REX_LOAD_U8(ctx.r3.u32 + 294); }   // (its answer while the collision is on)
REX_FUNC(sub_8224F0F8) { ctx.r3.u64 = 0; }
REX_FUNC(sub_82250AD8) {}
REX_FUNC(sub_8225CEC0) {}
REX_FUNC(sub_82324570) {}
REX_FUNC(sub_82599310) {}
REX_FUNC(sub_825C08C8) { ctx.r3.u64 = ctx.r3.u32 + 1; }
// the level: a flat floor at g_floor, no wall, no ceiling; or random cells
REX_FUNC(HodFloorProbe_Enemy) {   // (x, y: the pixels down to it, negative in it)
  ctx.r3.s64 = g_random ? static_cast<int>(Cell(1, ctx.r3.s32, ctx.r4.s32) % 40) - 12 : g_floor - ctx.r4.s32;
}
REX_FUNC(HodCeilProbe_Enemy) { ctx.r3.s64 = g_random ? static_cast<int>(Cell(2, ctx.r3.s32, ctx.r4.s32) % 40) - 30 : -1; }
REX_FUNC(HodWallProbeL_Enemy) { ctx.r3.s64 = g_random ? static_cast<int>(Cell(3, ctx.r3.s32, ctx.r4.s32) % 40) - 30 : -1; }
REX_FUNC(HodWallProbeR_Enemy) { ctx.r3.s64 = g_random ? static_cast<int>(Cell(4, ctx.r3.s32, ctx.r4.s32) % 40) - 30 : 0; }
REX_FUNC(HodCellRead_Enemy) { ctx.r3.u64 = g_random ? Cell(5, ctx.r4.s32, ctx.r5.s32) % 128 : 0; }
REX_FUNC(sub_82323778);   // (the Dead Warrior's think: fs_deadwarrior.cpp)
}
void HodHook_enemy_think_enter(PPCRegister&) {}
void HodHook_enemy_ease(PPCRegister&) {}
void HodHook_enemy_think_leave(PPCRegister&) {}
#include "gen/enemy_collision.inc"
extern "C" REX_FUNC(sub_82243EA8) { gen_sub_82243EA8(ctx, base); }

namespace hod::grab {
bool HeldThinkStep(PPCContext&, uint8_t*, uint32_t, double) { return false; }
bool HeldUpdateStep(PPCContext&, uint8_t*, uint32_t, double) { return false; }
void PutDownStep(PPCContext&, uint8_t*, uint32_t) {}
}  // namespace hod::grab
extern "C" REX_FUNC(base_think) {
#include "../ports/grab_think.inc"
}

namespace {

void Nothing(PPCContext& ctx, u8*) { ctx.r3.u64 = 0; }
void Other(PPCContext& ctx, u8*) { g_think(static_cast<float>(ctx.f1.f64)); }
}  // namespace
PPCFunc* TestResolve(uint32_t guest) {
  if (guest == kDeadWarrior && g_real) return &sub_82323778;
  if (guest == kOtherThink) return &Other;
  for (u32 think : kThinks)
    if (guest == think) return &Other;
  return &Nothing;
}
namespace {

struct Case {
  float scale = 1, vy = -40;
  bool collide = true, gravity = true;
  int floor = 1 << 20;
  float seconds = 0.5f;
  float dt = 0;   // (0: 1 / fps)
  float vx = 0;
  int lift = 0;   // px a second the floor comes up
  bool game = false;   // the game's own base think
};
struct Fall {
  float vy = 0, y = 0;
  bool air = false;
  std::vector<u8> all;   // the whole enemy
};

// The enemy with this think, `before` run ahead of each frame, moved as the game does (sub_82241F10: speed * dt)
Fall Run(u32 think, int fps, const Case& c, const std::function<void()>& before = [] {}) {
  static GuestMem m;
  static const bool mapped = [] {
    for (u32 a : {0x820E7000u, 0x82920000u, 0x82102000u, 0x82103000u, 0x821BD000u, 0x821BF000u, 0x821C0000u, 0x821C4000u, 0x821C6000u, 0x821D7000u,
                  0x821D8000u, 0x821F8000u, 0x8291D000u, 0x82931000u})
      m.Map(a, 0x1000);
    m.Map(kObj, kObjSize), m.Map(kVt, 0x1000), m.Map(kList, 0x4000), m.Map(kStack, kStackSize);
    return true;
  }();
  (void)mapped;
  g_m = &m;
  std::memset(m.base() + kObj, 0, kObjSize);
  // the game's constants (default_image.bin)
  const struct {
    u32 a;
    float v;
  } k[] = {{0x82102FDC, 1.0f},    {0x821030C4, 0.0f},   {0x821030C8, -1.0f},   {0x821037D8, 0.1f},  {0x82103838, 0.5f},
           {0x8210378C, 1e-5f},   {0x82103B5C, 240.0f}, {0x82103D38, 0.2f},    {0x821BF80C, 12.0f}, {0x821BFA40, 0.05f},
           {0x821BF808, 32.0f},   {0x821BDD38, 16.0f},  {0x821C0324, 48.0f},   {0x821C4464, 100.0f}, {0x821C497C, 0.8f},
           {0x821C6D4C, 600.0f},  {0x821D7AA4, 200.0f}, {0x821D82C0, -300.0f}, {0x821D8780, -100.0f}, {0x821D8F38, 2.0f}};
  for (const auto& e : k) Put(e.a, e.v);
  const struct {
    u32 a;
    float v;
  } vec[] = {{0x821F8C40, 200.0f}, {0x821F8D80, 240.0f}, {0x821F8B30, 70.0f}, {0x821F8B40, 50.0f}, {0x821F8A10, 5.0f},
             {0x821F89F0, 16.0f}, {0x821F88C0, 0.5f}, {0x821F8AB0, 1.0f}, {0x821F8BB0, 0.25f}, {0x820E7D30, 1.0f}};
  for (const auto& e : vec)
    for (u32 i = 0; i < 4; ++i) Put(e.a + 4 * i, e.v);
  m.W32(0x8291D918, 1);   // (the stage is there; the Dead Warrior's floor check reads the same word)
  for (u32 i = 0; i < 0x200; i += 4) m.W32(kVt + i, kNothing), m.W32(kSprVt + i, kNothing);
  m.W32(kVt + 112, think);
  m.W32(kList, kSprite), m.W32(kSprite, kSprVt), m.W32(kSprite + 4, kInner), m.W32(kInner + 20, 5);
  m.W32(kObj, kVt), m.W32(kObj + 4, 0x12340001);
  m.W32(kObj + 264, kList), m.W32(kObj + 268, kList + 4), m.W32(kObj + 248, kList), m.W32(kObj + 252, kList + 4);
  m.W8(kObj + 21, 1), m.W8(kObj + 278, 1), m.W8(kObj + 279, 1);
  m.W8(kObj + 293, c.collide), m.W8(kObj + 285, c.gravity), m.W8(kObj + 294, 1);
  m.W32(kObj + 432, 1);   // one feet point, at his position
  m.W32(kObj + 452, 0xFFFFFFFF), m.W32(kObj + 468, 0xFFFFFFFF);   // (no box of an animation to ask about)
  Put(kObj + 232, c.scale), Put(kObj + 88, 100), Put(kObj + 112, 100), Put(kObj + 120, 1), Put(kObj + 132, c.vy);
  Put(kObj + 528, 10), Put(kObj + 532, 10);   // (poison and curse: not now)
  Put(kObj + kDir, 1);
  Put(kObj + 128, c.vx);
  // (points all around him: the collision step's walls, ceilings and feet)
  if (g_random) {
    m.W32(kObj + 424, 2), m.W32(kObj + 428, 2), m.W32(kObj + 432, 3);
    for (u32 i = 0; i < 2; ++i) Put(kObj + 304 + 8 * i, i ? 8.0f : -8.0f), Put(kObj + 308 + 8 * i, -40);
    for (u32 i = 0; i < 2; ++i) Put(kObj + 320 + 8 * i, 10), Put(kObj + 324 + 8 * i, i ? -10.0f : -30.0f);
    for (u32 i = 0; i < 3; ++i) Put(kObj + 400 + 8 * i, 6.0f * (static_cast<float>(i) - 1)), Put(kObj + 404 + 8 * i, 0);
  }
  g_floor = c.floor;
  const float dt = c.dt > 0 ? c.dt : 1.0f / static_cast<float>(fps);
  Fall out;
  for (int i = 0; i < static_cast<int>(c.seconds * static_cast<float>(fps) + 0.5f); ++i) {
    before();
    if (c.lift) g_floor = c.floor - static_cast<int>(static_cast<float>(c.lift * i) * dt);
    PPCContext ctx = NewContext(kStack + kStackSize - 0x1000);
    ctx.r3.u64 = kObj, ctx.f1.f64 = dt, ctx.lr = 0x82001234;
    ctx.fpscr.InitHost();
    (c.game ? gen_sub_822417E0 : base_think)(ctx, m.base());
    Put(kObj + 92, F(kObj + 92) + F(kObj + 132) * dt);
    Put(kObj + 88, F(kObj + 88) + F(kObj + 128) * dt);
  }
  out.vy = F(kObj + 132), out.y = F(kObj + 92), out.air = m.R8(kObj + 294) != 0;
  out.all.assign(m.base() + kObj, m.base() + kObj + kObjSize);
  return out;
}

constexpr int kRates[] = {20, 24, 30, 40, 48, 60, 75, 120, 144, 240};
constexpr struct {
  const char* name;
  u32 state, sub;
} kAnew[] = {{"death", 5, 1}, {"skid", 2, 1}, {"run back up", 2, 2}, {"leap's run up", 3, 0}};

std::function<void()> InState(u32 state, u32 sub) {   // (kept there)
  return [=] {
    g_m->W32(kObj + kState, state), g_m->W32(kObj + kSub, sub);
    Put(kObj + kTimer, 0), Put(kObj + kSpeed, sub == 2 ? 48.0f : 192.0f);
  };
}

void Sinks(const char* name, u32 think, float own, const std::function<void()>& before) {
  for (float scale : {1.0f, 0.5f, 2.0f}) {
    const float want = own + 10 * scale;
    const Fall f60 = Run(think, 60, {.scale = scale, .seconds = 1}, before);
    for (int fps : kRates) {
      const Fall f = Run(think, fps, {.scale = scale, .seconds = 1}, before);
      if (scale == 1) std::printf("%-20s %3d FPS: %.3f px/s, %.3f px in a second\n", name, fps, f.vy, f.y);
      EXPECT(f.air, "%s, %d FPS: in the air", name, fps);
      // (the collision step's air-time term, 0.4 * scale * t^2, is at most 0.4 * scale here)
      EXPECT(f.vy > want - 0.01f && f.vy < want + 0.41f * scale, "%s, gravity x%.1f, %d FPS: %.3f px/s, not %.1f", name, scale,
             fps, f.vy, want);
      EXPECT(std::fabs(f.y - f60.y) < 0.05f * scale + 0.01f, "%s, gravity x%.1f, %d FPS: %.3f px down, at 60 %.3f", name, scale,
             fps, f.y, f60.y);
    }
  }
}

// The state and step fields of every class as the table's classes have them, all set to these for each frame
std::function<void()> Fields(u32 state, u32 sub) {
  return [=] {
    g_m->W32(kObj + 0xF3A4, state), g_m->W32(kObj + 0x127DC, state);
    for (u32 at : {0xF594u, 0xF3D0u, 0xF3D4u}) g_m->W32(kObj + at, sub);
  };
}
bool InTable(u32 think, u32 state, u32 sub) {   // (written out: the table is what is tested)
  switch (think) {
    case 0x82323778: return (state == 5 && sub == 1) || (state == 2 && (sub == 1 || sub == 2)) || (state == 3 && sub == 0);
    case 0x82320D70: return (state == 4 || state == 5) && sub == 3;
    case 0x82343830: return state == 8;
    case 0x822F32D8: return state == 7 && (sub == 1 || sub == 2);
    default: return false;
  }
}

// 3. before and after
void AllClasses() {
  g_real = false;
  const struct {
    const char* name;
    std::function<void(float)> f;
  } thinks[] = {{"writes 0", [](float) { Put(kObj + 132, 0); }},
                {"leaves it", [](float) {}},
                {"adds to it", [](float dt) { Put(kObj + 132, F(kObj + 132) + 300 * dt); }},
                {"stops once", [](float) { if (F(kObj + 132) > 20 && !g_m->R8(kObj + 0x12000)) g_m->W8(kObj + 0x12000, 1), Put(kObj + 132, 0); }}};
  const struct {
    const char* name;
    bool random;
    Case c;
  } levels[] = {{"a fall", false, {.vy = 0, .vx = 30}},
                {"a jump and its landing", false, {.vy = -120, .floor = 4, .vx = -60}},
                {"a lift", false, {.vy = 0, .floor = 6, .lift = 20}},
                {"random cells", true, {.vy = -60, .vx = 50}},
                {"random cells, other gravity", true, {.scale = 0.5f, .vy = 20, .vx = -50}}};
  int runs = 0, changed = 0;
  for (const bool original : {false, true}) {   // (true: the setting 60)
    hod::framestep::SetOriginalStepNow(original);
    for (const auto& t : thinks) {
      g_think = t.f;
      for (const auto& l : levels) {
        g_random = l.random;
        for (int fps : {30, 60, 120, 240})
          for (u32 state = 0; state < 21; ++state)
            for (u32 sub = 0; sub < 5; ++sub) {
              Case c = l.c;
              c.seconds = 0.25f, c.game = true;
              // (the game's base think asks nothing of the class but its think: one run for all)
              const Fall want = Run(kOtherThink, fps, c, Fields(state, sub));
              c.game = false;
              for (u32 think : kThinks) {
                const Fall got = Run(think, fps, c, Fields(state, sub));
                ++runs;
                const bool same = got.all == want.all;
                changed += !same;
                EXPECT(same || (InTable(think, state, sub) && !original && fps != 60),
                       "%08X, state %u step %u, %s, a think that %s, %d FPS, setting 60: %d: changed", think, state, sub, l.name,
                       t.name, fps, original);
              }
              if (g_fail > 10) goto end;
            }
      }
    }
  }
end:
  std::printf("%d runs of %zu classes against the game's base think: %d changed, all in the table's states\n", runs,
              std::size(kThinks), changed);
  EXPECT(changed > 100, "the table's states are reached: %d", changed);
  g_random = false, g_real = true;
  hod::framestep::SetOriginalStepNow(false);
}

// 5. the copies' engine in the think's place
void Copies() {
  struct Ai final : hodexe::Script {
    int move = -1;
    double vy = 0;   // (move 8: px a 60 FPS frame)
    hodexe::Enemy* e = nullptr;
    std::shared_ptr<void> born() override { return nullptr; }
    bool step(void*, uint8_t*, void*, hodai::Host& h, bool, double, double*, double*) override {
      if (move >= 0) h.move(move, 0);
      if (move == 8) e->vel_x = 0, e->vel_y = vy;
      return true;
    }
    void pass(void*, double) override {}
  } ai;
  hodexe::Services sv;
  sv.script = &ai;
  sv.frames = &hod::framestep::Frames, sv.fall_anew = &hod::fallshare::SayAnew;
  sv.ok = [](uint8_t*, uint32_t a, uint32_t n, uint32_t) { return a >= kObj && a + n <= kObj + kObjSize; };
  sv.call = [](void*, uint8_t*, hodexe::GuestFn, const uint64_t*, int, const double*, uint64_t* r3) {
    return *r3 = g_m->R8(kObj + 294), true;   // (the only call here: whether it is in the air)
  };
  sv.on_ground = [](void*, uint8_t*) {};
  hodexe::ClassInfo ci;
  hodai::Program none;
  hodexe::Enemy e;
  ai.e = &e;
  g_think = [&](float dt) {
    hodexe::think(nullptr, g_m->base(), kObj, dt, hodexe::MODE_REPLACE, none, e, sv, ci, [] {});
  };
  const struct {
    const char* name;
    int move;
    double vy;
  } moves[] = {{"hover", 7, 0}, {"velocity 0", 8, 0}, {"velocity up", 8, -0.5}, {"velocity down", 8, 0.25}, {"velocity, 120", 8, -5 / 60.0}, {"velocity, 30", 8, -20 / 60.0}};
  for (const auto& mv : moves)
    for (float scale : {1.0f, 0.5f})
      for (int fps : kRates) {
        e = {}, e.started = e.lined = true, ai.move = mv.move, ai.vy = mv.vy;
        const float want = static_cast<float>(mv.vy * 60 + 10 * scale);
        const Fall f = Run(kOtherThink, fps, {.scale = scale, .vy = 0, .seconds = 1});
        if (scale == 1) std::printf("a copy, %-14s %3d FPS: %.3f px/s\n", mv.name, fps, f.vy);
        EXPECT(f.vy > want - 0.01f && f.vy < want + 0.41f * scale, "a copy, %s, gravity x%.1f, %d FPS: %.3f px/s, not %.1f",
               mv.name, scale, fps, f.vy, want);
        // (at the setting 60, with the game's own base think: the same bits)
        if (fps != 60) continue;
        hod::framestep::SetOriginalStepNow(true);
        e = {}, e.started = e.lined = true;
        const Fall a = Run(kOtherThink, 60, {.scale = scale, .vy = 0, .seconds = 1});
        e = {}, e.started = e.lined = true;
        const Fall b = Run(kOtherThink, 60, {.scale = scale, .vy = 0, .seconds = 1, .game = true});
        hod::framestep::SetOriginalStepNow(false);
        EXPECT(a.all == b.all, "a copy, %s, at the setting 60: changed", mv.name);
      }
  // on the floor, and with gravity off: nothing
  for (int fps : kRates) {
    e = {}, e.started = e.lined = true, ai.move = 7;
    const Fall on = Run(kOtherThink, fps, {.vy = 0, .floor = 0, .seconds = 1});
    EXPECT(!on.air && on.vy == 0, "a copy on the floor, %d FPS: %.3f", fps, on.vy);
    e = {}, e.started = e.lined = true, e.gravity = 0;
    const Fall off = Run(kOtherThink, fps, {.vy = 0, .gravity = false, .seconds = 1});
    EXPECT(off.vy == 0, "a copy that flies, %d FPS: %.3f", fps, off.vy);
  }
  // a Dead Warrior copy's jump, while his own think skids
  sv.air_f = 5.0, sv.vy_keep_off = kState, sv.vy_keep_states = 1u << 2;
  g_think = [&](float dt) {
    hodexe::think(nullptr, g_m->base(), kObj, dt, hodexe::MODE_EXTEND, none, e, sv, ci, [&] {
      PPCContext c = NewContext(kStack + kStackSize - 0x2000);
      c.r3.u64 = kObj, c.f1.f64 = dt, c.fpscr.InitHost();
      sub_82323778(c, g_m->base());
    });
  };
  float at60 = 0;
  g_real = false;   // (his class's think address, so his rows of the table too)
  for (int fps : {60, 30, 120, 240}) {
    e = {}, e.started = e.lined = e.flight = true, ai.move = -1;
    const Fall f = Run(kDeadWarrior, fps, {.vy = -300, .seconds = 0.2f}, InState(2, 1));
    if (fps == 60) at60 = f.vy;
    std::printf("a Dead Warrior copy's jump in his skid, %3d FPS: %.3f px/s after 0.2 s\n", fps, f.vy);
    EXPECT(std::fabs(f.vy - at60) < 1 && f.vy < -100, "the copy's jump, %d FPS: %.3f, at 60 %.3f", fps, f.vy, at60);
  }
  g_real = true;
}

}  // namespace

int main() {
  gen_harness::g_resolve = &TestResolve;
  hod::framestep::SetOriginalStepNow(false);
  // 1. the Dead Warrior
  for (const auto& a : kAnew) Sinks(a.name, kDeadWarrior, 5, InState(a.state, a.sub));
  // 2. the others: a think that writes 0
  g_think = [](float) { Put(kObj + 132, 0); };
  Sinks("Glasya Labolas, 4", 0x82320D70, 0, Fields(4, 3));
  Sinks("Glasya Labolas, 5", 0x82320D70, 0, Fields(5, 3));
  Sinks("Persephone", 0x82343830, 0, Fields(8, 0));
  Sinks("Axe Knight, 1", 0x822F32D8, 0, Fields(7, 1));
  Sinks("Axe Knight, 2", 0x822F32D8, 0, Fields(7, 2));
  // 3. all classes, before and after
  AllClasses();
  // 4. gravity or collision off, a landing
  for (const auto& a : kAnew)
    for (int fps : kRates) {
      EXPECT(Run(kDeadWarrior, fps, {.gravity = false}, InState(a.state, a.sub)).vy == 5, "%s, %d FPS: gravity off", a.name, fps);
      const Fall l = Run(kDeadWarrior, fps, {.floor = 6, .seconds = 2}, InState(a.state, a.sub));
      EXPECT(!l.air && std::fabs(l.y - 6) < 2, "%s, %d FPS: he lands: in the air %d, at %.3f", a.name, fps, l.air, l.y);
    }
  g_think = [](float) { Put(kObj + 132, 0); };
  for (int fps : kRates)
    EXPECT(Run(0x82320D70, fps, {.collide = false}, Fields(4, 3)).vy == 0, "collision off, %d FPS", fps);
  // (his leap, state 4: only the gravity at the end of his think, a share of 5 a frame)
  const Fall l60 = Run(kDeadWarrior, 60, {.vy = -300, .seconds = 1}, InState(4, 0));
  for (int fps : {30, 120, 240}) {
    const Fall l = Run(kDeadWarrior, fps, {.vy = -300, .seconds = 1}, InState(4, 0));
    std::printf("his leap %3d FPS: %.3f px/s after a second (at 60: %.3f)\n", fps, l.vy, l60.vy);
    EXPECT(std::fabs(l.vy - l60.vy) < 30, "his leap at %d FPS: %.3f, at 60 %.3f", fps, l.vy, l60.vy);
  }
  // 5. copies
  Copies();
  if (g_fail) {
    std::printf("FAILED: %d\n", g_fail);
    return 1;
  }
  std::printf("PASS: enemy_fall\n");
  return 0;
}
