// openhod: extra collision in the game's own collision code (collision.h). The game side: the source ports' wrappers,
// the boot (the kind file, the boot check) and the stage enter that publishes a stage's table.
//
// Each port is a strong definition of the generated sub_<address> (REX_HOOK_RAW, as bosscopy_game.cpp): every call of
// it, direct or not, comes here, and __imp__sub_<address> stays the game's own function. With no table published a
// wrapper is one load and a call of that function. The cell read sub_823C31D8 is the behaviour hub's source hook
// already (bh_hooks_gen.inc, the behaviour engine's solid_box cells): its chain ends in HodCellRead_Game here
// (gen_bh_hooks.py PORTED), as the proxy's hub ended it in its port.
//
// The words of the log lines are the HoD proxy's ("collshapes: on/off (...)", "kinds: collision_shapes ..."): the Mod
// Loader and Game-sense read them.
#include "collision.h"
#include "chars/current.h"
#include "guestaddr.h"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstdio>
#include <memory>
#include <mutex>
#include <string>
#include <vector>

#include <rex/kernel/guest_memory.h>
#include <rex/kernel/memory_view.h>
#include <rex/kernel/title_runtime.h>
#include <rex/logging/log_category.h>
#include <rex/ppc/call.h>
#include <rex/ppc/context.h>
#include <rex/ppc/hook.h>
#include <rex/ppc/recompiled_code.h>

#include "behaviour/bh_host.h"
#include "bus.h"

// The proxy headers' register file (as bh_host.cpp: ReXGlue v0.14 has thread_state and detour_frame before f0)
#define HOD_FORK_HOST 1
#define HOD_CTX_F0 0x160
static_assert(offsetof(PPCContext, r3) == 0 && offsetof(PPCContext, r0) == 8 && offsetof(PPCContext, r1) == 0x10 &&
                  offsetof(PPCContext, r2) == 0x18 && offsetof(PPCContext, r4) == 0x20 &&
                  offsetof(PPCContext, r31) == 0xF8,
              "collshapes.h R(): r3 r0 r1 r2 r4..r31, 8 bytes each");
static_assert(offsetof(PPCContext, lr) == 0x100, "collshapes.h LR(): lr at 0x100");
static_assert(offsetof(PPCContext, f0) == HOD_CTX_F0, "ctxlayout.h: f0 at HOD_CTX_F0");
static_assert(offsetof(PPCContext, fpscr) == 0x144, "collshapes.h CSR(): fpscr at 0x144");

#include "collision_ports.h"
#include "levelrules/kindrows.h"
#include "wallturn.h"
#include "platform/platform.h"
#include "survivalarena.h"

// The game's own functions: the five originals, the walk check's and the three the ports call
REX_EXTERN(__imp__sub_823C31D8);  // the cell read
REX_EXTERN(__imp__sub_823C2D80);  // the floor probe
REX_EXTERN(__imp__sub_823C29C8);  // the ceiling probe
REX_EXTERN(__imp__sub_823C2468);  // the left wall probe
REX_EXTERN(__imp__sub_823C2720);  // the right wall probe
REX_EXTERN(__imp__sub_82455AD0);  // the player's walk check (with no table published)
REX_EXTERN(sub_823C31D8);         // the cell read as every caller reaches it (the behaviour hub's hook, then ours)
REX_EXTERN(sub_823C3F30);         // the collision object at a point
REX_EXTERN(sub_823C44D0);         // wall depth in a circle shape
REX_EXTERN(sub_823C4708);         // depth in a quad shape

namespace hod::collision {

namespace {

namespace cs = collshapes;

template <typename... A>
void Log(const char* f, A... a) {
  char line[1024];
  std::snprintf(line, sizeof line, f, a...);
  REXLOG_INFO("openhod: {}", static_cast<const char*>(line));   // (bh_host.cpp logf)
}

bool g_on = false;
cs::Set g_kinds;  // (static storage: its tables live for the whole process, never freed while a probe may read one)

// Parses the kind file, as read, into g_kinds. False (logged) on a file that can't be read or is refused.
bool ReadKinds(platform::FileRead read, const std::string& text) {
  if (read == platform::FileRead::kUnreadable) {
    Log("kinds: collision_shapes off (collision_shapes.txt can't be read or is over 1 GB)");
    return false;
  }
  if (read != platform::FileRead::kOk) {
    Log("kinds: collision_shapes off (collision_shapes.txt can't be read)");
    return false;
  }
  char why[300];
  if (!cs::parse_kinds(text.data(), text.size(), g_kinds, why, sizeof why,
                       [](const char* line) { Log("%s", line); })) {
    Log("kinds: collision_shapes off (collision_shapes.txt %s)", why);
    return false;
  }
  return true;
}

// ---- the boot check's sides: the fork's ports with no table (they must equal the proxy's ports, which must equal the
// game's functions: collshapes::selfcheck compares its o with the proxy's ports)
void ForkCell(void* c, uint8_t* b) { CellRead(c, b, Ask{}, nullptr); }
void ForkFloor(void* c, uint8_t* b) { FloorProbe(c, b, Ask{}, nullptr); }
void ForkCeil(void* c, uint8_t* b) { CeilProbe(c, b, Ask{}, nullptr); }
void ForkWallL(void* c, uint8_t* b) { WallProbe(c, b, Ask{}, nullptr, true); }
void ForkWallR(void* c, uint8_t* b) { WallProbe(c, b, Ask{}, nullptr, false); }

cs::Fn AsFn(PPCFunc* f) { return reinterpret_cast<cs::Fn>(f); }

// ---- the stage being started (the stage task's enter, before the game's: hodproxy.cpp stage_name_at_enter): its name
// as sub_82593438 will pick it in the task's next update, from the stage manager's list
constexpr uint32_t kGameState = 0x82933588, kStageMgr = 0x8291D9C8;

bool Readable(uint8_t* base, uint32_t a, uint32_t n, uint32_t align = 4) {
  if (!a || (a & (align - 1)) || uint64_t(a) + n > 0x100000000ull) return false;
  return platform::Readable(::hod::GuestAt(base, a), n);
}
uint32_t Ld32(uint8_t* base, uint32_t a) { return __builtin_bswap32(*reinterpret_cast<volatile uint32_t*>(::hod::GuestAt(base, a))); }

bool StageNameAtEnter(uint8_t* base, char* out, size_t n) {
  out[0] = 0;
  if (!Readable(base, kGameState + 0xFB8, 4) || !Readable(base, kGameState + 0xFC3, 1, 1) ||
      !Readable(base, kStageMgr, 4))
    return false;
  const uint32_t mgr = Ld32(base, kStageMgr);
  // (Survival: the chosen level's list position, as the stage start's port will pick it, else index 0)
  const uint32_t idx = Ld32(base, kGameState + 0xFB8) == 2 ? (Readable(base, mgr + 0xCC, 8)
                                                                   ? survivalarena::Index(base, mgr, true) : 0)
                                                             : chars::GetWideByte(base, kGameState + 0xFC3);
  if (!Readable(base, mgr + 0xCC, 8)) return false;
  const uint32_t lo = Ld32(base, mgr + 0xCC), hi = Ld32(base, mgr + 0xD0);
  if (!lo || hi < lo || idx >= (hi - lo) / 4 || !Readable(base, lo + 4 * idx, 4)) return false;
  const uint32_t e = Ld32(base, lo + 4 * idx);
  if (!Readable(base, e + 0x10, 4)) return false;
  const uint32_t s = Ld32(base, e + 0x10);
  if (!Readable(base, s, 1, 1)) return false;
  size_t i = 0;
  for (; i + 1 < n && Readable(base, s + static_cast<uint32_t>(i), 1, 1) && *::hod::GuestAt(base, s + static_cast<uint32_t>(i)); i++)
    out[i] = static_cast<char>(*::hod::GuestAt(base, s + static_cast<uint32_t>(i)));
  out[i] = 0;
  return i > 0;
}

uint8_t* GuestBase() {
  const rex::ppc::BoundThread bound = rex::ppc::GetBoundThread();
  if (bound.base) return bound.base;
  auto* memory = REX_GUEST_MEMORY();
  return memory ? memory->GetView().GetVirtualMembase() : nullptr;
}

// ---- a stage whose blocks a script changes: a table of its own, the stage's with a shape for each cell that needs one
struct OwnTable {
  const cs::Table* base = nullptr;
  cs::Table t{};
  std::vector<cs::SlotId> grid;
  std::vector<const cs::Shape*> shapes;   // (the stage's, then null: "no shape here, the game's own code")
  cs::SlotId stock = 0;
};
std::unique_ptr<OwnTable> g_own, g_own_before;   // (the stage before's: a probe on another thread may still read it)

// The entry of the base's grid, or the shape its room gives the code (0: none)
cs::SlotId ShapeOf(const cs::Table* t, size_t cell, uint16_t v) {
  if (t->cell_slot && cell < size_t(t->gw) * size_t(t->gh))
    if (const cs::SlotId s = t->cell_slot[cell]) return s;
  return t->slot[t->room_row[v >> 8]][v & 0xFF];
}

bus::Result OnStageEnter(bus::HookCall&, void*) {
  uint8_t* base = GuestBase();
  char name[40];
  const bool named = base && StageNameAtEnter(base, name, sizeof name);
  const cs::Table* t = named ? g_kinds.find(name) : nullptr;
  cs::g_table = t;  // (immutable tables: a worker still reading the old pointer for a moment is harmless)
  if (g_own) g_own_before = std::move(g_own);
  if (t)
    Log("kinds: collision_shapes on (stage %s: %d shapes from %s)", t->name, t->nshapes, t->mods);
  else if (!named)
    Log("kinds: warning: collision_shapes: the stage being started could not be read: stock collision for it");
  return bus::Result::kContinue;
}

}  // namespace

bool On() { return g_on; }

void ShowCell(uint32_t cell, uint32_t from, uint32_t w, const std::vector<uint16_t>& as_made) {
  const cs::Table* now = cs::g_table;
  if (!now || !w || cell >= as_made.size() || (from != kNoCell && from >= as_made.size())) return;
  const cs::Table* base = g_own ? g_own->base : now;
  // the entry counts for the codes 0x10-0x1F only (collshapes.h shape_here): with any other code what is there may stay
  cs::SlotId want = 0;
  if (from == cell) {
    if (base->cell_slot && cell < size_t(base->gw) * size_t(base->gh)) want = base->cell_slot[cell];
  } else {
    if (from == kNoCell || (as_made[from] & 0xF0) != 0x10) return;
    want = ShapeOf(base, from, as_made[from]);
  }
  if (!g_own) {
    if (from == cell) return;
    auto own = std::make_unique<OwnTable>();
    own->base = base;
    own->t = *base;
    own->shapes.assign(base->shapes, base->shapes + base->nshapes + 1);
    if (base->nshapes < cs::kMaxStageShapes) own->shapes.push_back(nullptr), own->stock = static_cast<cs::SlotId>(base->nshapes + 1);
    own->grid.assign(as_made.size(), 0);
    if (base->cell_slot && base->gw == static_cast<int>(w))
      std::copy_n(base->cell_slot, std::min(own->grid.size(), size_t(base->gw) * size_t(base->gh)), own->grid.begin());
    own->t.shapes = own->shapes.data();
    own->t.cell_slot = own->grid.data();
    own->t.gw = static_cast<int>(w);
    own->t.gh = static_cast<int>(as_made.size() / w);
    g_own = std::move(own);
    std::atomic_thread_fence(std::memory_order_release);   // (whole before a probe on another thread sees it)
    cs::g_table = &g_own->t;
  }
  if (!want && from != cell) want = g_own->stock;
  std::atomic_ref<cs::SlotId>(g_own->grid[cell]).store(want, std::memory_order_relaxed);
}

namespace {
// The boot check's result (CheckBoot), for Boot
bool g_checked = false;
uint64_t g_n1 = 0, g_n2 = 0;
int g_objs = 0;
unsigned g_ms = 0;
}  // namespace

void CheckBoot() {
  static std::once_flag once;
  std::call_once(once, [] {
    std::string text;
    const platform::FileRead read =
        platform::ReadWholeFile(platform::KindFile("collision_shapes.txt"), levelrules::kindrows::kMaxFileBytes, &text);
    if (read == platform::FileRead::kMissing) return;  // (no shapes: stock)
    if (!ReadKinds(read, text)) return;
    cs::g_call.findobj = AsFn(&sub_823C3F30);
    cs::g_call.circ = AsFn(&sub_823C44D0);
    cs::g_call.quad = AsFn(&sub_823C4708);
    // The boot check, both with no table: the proxy's ports against the game's own functions, then against the fork's
    // ports (fork == proxy == game). Any difference keeps every port the game's function for this start.
    static char why[512];
    uint64_t n1 = 0, n2 = 0;
    int objs = 0;
    const auto t0 = std::chrono::steady_clock::now();
    const cs::Originals game{AsFn(&__imp__sub_823C31D8), AsFn(&__imp__sub_823C2D80), AsFn(&__imp__sub_823C29C8),
                             AsFn(&__imp__sub_823C2468), AsFn(&__imp__sub_823C2720)};
    if (!cs::selfcheck(game, why, sizeof why, &n1, false, false, &objs)) {
      Log("collshapes: off (the self-check failed: %s)", why);
      Log("kinds: collision_shapes off (the collision ports are off: see the collshapes line)");
      return;
    }
    const cs::Originals fork{&ForkCell, &ForkFloor, &ForkCeil, &ForkWallL, &ForkWallR};
    if (!cs::selfcheck(fork, why, sizeof why, &n2)) {
      Log("collshapes: off (the self-check of the source ports failed: %s)", why);
      Log("kinds: collision_shapes off (the collision ports are off: see the collshapes line)");
      return;
    }
    g_ms = static_cast<unsigned>(
        std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now() - t0).count());
    g_n1 = n1;
    g_n2 = n2;
    g_objs = objs;
    g_checked = true;
  });
}

void Boot(rex::kernel::TitleRuntime& title) {
  (void)title;
  static std::once_flag once;
  std::call_once(once, [] {
    if (!g_checked) return;  // (no kind file, or it could not be read, or the boot check failed: logged by CheckBoot)
    if (!g_kinds.pure.empty()) {  // (kinds 3: the cell_height shapes, from the mods' baked tables)
      const int built = behaviour::FillPureShapes(g_kinds);
      Log("kinds: collision_shapes: %d of %zu shapes made by cell_height functions built", built, g_kinds.pure.size());
    }
    // (order 0: before the clone registry's stage start (10) and the boss copies' (20); the stage loads in the task's
    //  next updates, so the table is in place before the new stage's first probe)
    bus::Subscribe(HookId::StageEnter, bus::RegisterOwner("collision"), 0, &OnStageEnter);
    g_on = true;
    Log("collshapes: on (self-check: %llu comparisons equal in %u ms, %d of them on collision objects, and %llu with "
        "the source ports; the cell read and the four probes are source ports)",
        static_cast<unsigned long long>(g_n1), g_ms, g_objs, static_cast<unsigned long long>(g_n2));
    int used = 0;
    for (const auto& st : g_kinds.stages) used += st->t.nshapes;
    Log("kinds: collision_shapes on (%zu shapes, %zu stage tables, %d stage shapes; hodkinds 1, hodkinds 2, hodkinds "
        "3, hodkinds 4; each table at its stage's start)",
        g_kinds.shapes.size(), g_kinds.stages.size(), used);
  });
}

}  // namespace hod::collision

// ---- the ports (collision_ports.h): with no table, the game's own function
using hod::collision::Ask;
using hod::collision::Published;
using hod::collision::Who;

// The cell read as every caller without one of its own reaches it: the end of the behaviour hub's chain at sub_823C31D8
extern "C" REX_FUNC(HodCellRead_Game) {
  const collshapes::Table* t = Published();
  if (!t) return __imp__sub_823C31D8(ctx, base);
  hod::collision::CellRead(&ctx, base, Ask{}, t);
}

namespace {
// A redirect variant of the cell read: the whole chain (the behaviour engine's solid_box cells answer as for every
// caller), then this caller's own answer where it differs from the plain one. The two differ only on a shape's cell or
// (the ground class) one-way stairs' support, both cells solid_box never changes (it answers only on its own 0x33).
void CellReadAs(PPCContext& ctx, uint8_t* base, const Ask& a) {
  const collshapes::Table* t = Published();
  const uint32_t stage = ctx.r3.u32;
  const uint64_t x = ctx.r4.u64, y = ctx.r5.u64;
  sub_823C31D8(ctx, base);
  if (!t) return;
  const uint32_t own = hod::collision::CellAnswer(t, base, stage, x, y, a);
  if (own != hod::collision::CellAnswer(t, base, stage, x, y, Ask{})) ctx.r3.u64 = own;
}
}  // namespace

extern "C" REX_FUNC(HodCellRead_Enemy) { CellReadAs(ctx, base, Ask{Who::kEnemy}); }
extern "C" REX_FUNC(HodCellRead_Ground) { CellReadAs(ctx, base, Ask{Who::kGround}); }
extern "C" REX_FUNC(HodCellRead_Hazard) { CellReadAs(ctx, base, Ask{Who::kHazard}); }

// ---- for the copy-ports (collision_gen.cpp)
void hod::collision::CellReadWalk(PPCContext& ctx, uint8_t* base, int32_t ytop) {
  Ask a{Who::kWalk};
  a.ytop = ytop;
  CellReadAs(ctx, base, a);
}

void hod::collision::WallProbePush(PPCContext& ctx, uint8_t* base, bool left, int32_t body_top) {
  const collshapes::Table* t = Published();
  if (!t) return left ? __imp__sub_823C2468(ctx, base) : __imp__sub_823C2720(ctx, base);
  Ask a{Who::kPush};
  a.body_top = body_top;
  hod::collision::WallProbe(&ctx, base, a, t, left);
}

int32_t hod::collision::PushBodyTop(uint8_t* base, uint32_t self, double y) {
  if (!Published()) return INT32_MIN;  // (no table: nothing read; the probe is the game's)
  return hod::collision::PushTop(base, self, y);
}

// The player's walk check: the game's (its body copied, with the walk answer for its cell read), then the one-way wall
// rule (the proxy's oneway_walk_check, features.h; ONE_WAY_COLLISION.md §7): an unblocked step is blocked where the
// edge the game samples meets a one-way wall's entry column (collshapes::walk_wall_blocks). The edge: +2440 (and +
// step) when the body moves right, +2432 (and - step) when it moves left; it moves right when the controller's answer
// (*dir, vt+648) == 1 matches the side asked (r6).
REX_HOOK_RAW(sub_82455AD0) {
  const collshapes::Table* t = Published();
  if (!t) return __imp__sub_82455AD0(ctx, base);
  const uint32_t self = ctx.r3.u32;
  const bool side = (ctx.r6.u32 & 0xFF) != 0;
  const float fx = static_cast<float>(ctx.f1.f64), fy = static_cast<float>(ctx.f2.f64),
              fs = static_cast<float>(ctx.f3.f64);
  uint32_t dir = 0;
  hod::collision::WalkCheckBody(ctx, base, &dir);
  if (ctx.r3.u32 == 1) return;  // (already blocked)
  const uint32_t stage = collshapes::L32(base, collshapes::kStageVar);
  if (!stage || !self) return;
  const bool right = (dir == 1) == side;
  const float edge = collshapes::LF(base, self + (right ? 2440 : 2432));
  const int64_t X = static_cast<int64_t>(std::floor(fx + (right ? edge + fs : edge - fs))),
                X0 = static_cast<int64_t>(std::floor(fx + edge));
  const int64_t y0 = static_cast<int64_t>(std::floor(fy + collshapes::LF(base, self + 2436))),
                y1 = static_cast<int64_t>(std::floor(fy + collshapes::LF(base, self + 2444)));
  int64_t px = 0, py = 0;
  if (collshapes::walk_wall_blocks(t, base, stage, X0, X, y0, y1, right, &px, &py)) ctx.r3.u64 = 1;
}

REX_HOOK_RAW(sub_823C2D80) {
  const collshapes::Table* t = Published();
  if (!t) return __imp__sub_823C2D80(ctx, base);
  hod::collision::FloorProbe(&ctx, base, Ask{}, t);
}
REX_HOOK_RAW(sub_823C29C8) {
  const collshapes::Table* t = Published();
  if (!t) return __imp__sub_823C29C8(ctx, base);
  hod::collision::CeilProbe(&ctx, base, Ask{}, t);
}
REX_HOOK_RAW(sub_823C2468) {
  const collshapes::Table* t = Published();
  if (!t) return __imp__sub_823C2468(ctx, base);
  hod::collision::WallProbe(&ctx, base, Ask{}, t, true);
}
REX_HOOK_RAW(sub_823C2720) {
  const collshapes::Table* t = Published();
  if (!t) return __imp__sub_823C2720(ctx, base);
  hod::collision::WallProbe(&ctx, base, Ask{}, t, false);
}

extern "C" REX_FUNC(HodFloorProbe_Enemy) {
  const collshapes::Table* t = Published();
  if (!t) return __imp__sub_823C2D80(ctx, base);
  hod::collision::FloorProbe(&ctx, base, Ask{Who::kEnemy}, t);
}
extern "C" REX_FUNC(HodCeilProbe_Enemy) {
  const collshapes::Table* t = Published();
  if (!t) return __imp__sub_823C29C8(ctx, base);
  hod::collision::CeilProbe(&ctx, base, Ask{Who::kEnemy}, t);
}
extern "C" REX_FUNC(HodWallProbeL_Enemy) {
  const collshapes::Table* t = Published();
  if (!t) return __imp__sub_823C2468(ctx, base);
  hod::collision::WallProbe(&ctx, base, Ask{Who::kEnemy}, t, true);
}
extern "C" REX_FUNC(HodWallProbeR_Enemy) {
  const collshapes::Table* t = Published();
  if (!t) return __imp__sub_823C2720(ctx, base);
  hod::collision::WallProbe(&ctx, base, Ask{Who::kEnemy}, t, false);
}
// The DLC enemies' stand-in asks for its module (sub_82252E88): r22 holds the stand-in through the whole function
// (gen_collision.py check). An enlarged copy stopped by a wall gets that wall (wallturn.h).
extern "C" REX_FUNC(HodWallProbeL_Standin) {
  const uint32_t standin = ctx.r22.u32;
  HodWallProbeL_Enemy(ctx, base);
  ctx.r3.s64 = hod::wallturn::Answer(base, standin, true, ctx.r3.s32);
}
extern "C" REX_FUNC(HodWallProbeR_Standin) {
  const uint32_t standin = ctx.r22.u32;
  HodWallProbeR_Enemy(ctx, base);
  ctx.r3.s64 = hod::wallturn::Answer(base, standin, false, ctx.r3.s32);
}
