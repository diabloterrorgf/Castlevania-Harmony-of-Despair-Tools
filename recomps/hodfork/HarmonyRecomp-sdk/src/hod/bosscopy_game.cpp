// openhod: boss copies' room values in the game (bosscopy.h): the wrappers of the stock functions, the guest calls and
// the stage hooks.
//
// Each wrapper is a strong definition of the generated sub_<address> (REX_HOOK_RAW): the generated code defines that
// name as a weak alias of __imp__sub_<address> (the function itself), so every call of it, direct or through the
// function table (the vtable calls), comes here, and __imp__sub_<address> stays the original. A wrapper does nothing
// else while bosscopy is not armed (no Mod Loader inputs, no title update 2, or a vtable this build does not know):
// one acquire load and a call of the original. Armed, it asks whether r3 is a copy (clones::ClassOfCopy, or an adopted
// Dracula form) and runs the original at once for any other object. The addresses are title update 2's: these
// definitions need a title update 2 build (harmonyrecomp_config_tu2.toml), as the hooks of hooks.toml do.
#include "bosscopy.h"
#include "guestaddr.h"

#include <cstring>
#include <mutex>
#include <shared_mutex>
#include <unordered_map>

#include <rex/kernel/guest_memory.h>
#include <rex/kernel/memory_view.h>
#include <rex/kernel/title_runtime.h>
#include <rex/logging/log_category.h>
#include <rex/ppc/call.h>
#include <rex/ppc/context.h>
#include <rex/ppc/hook.h>
#include <rex/ppc/recompiled_code.h>

#include "bus.h"
#include "clones_game.h"
#include "platform/platform.h"

namespace hod::bosscopy {

namespace {

// ---- game functions by address (runtime->FindFunction, kept once found)
std::shared_mutex g_fn_mu;
std::unordered_map<uint32_t, PPCFunc*> g_fns;

PPCFunc* Resolve(uint32_t addr) {
  {
    std::shared_lock<std::shared_mutex> lock(g_fn_mu);
    const auto it = g_fns.find(addr);
    if (it != g_fns.end()) return it->second;
  }
  PPCFunc* fn = nullptr;
  if (auto* runtime = REX_RUNTIME()) {
    auto found = runtime->FindFunction(addr);
    if (found && *found) fn = *found;
  }
  std::unique_lock<std::shared_mutex> lock(g_fn_mu);
  g_fns[addr] = fn;  // (null too: a function this image lacks stays missing)
  return fn;
}

// A guest call from inside a wrapped guest function (the proxy's bcx_call / bcx_call_data): a frame of its own
// below the caller's r1 (nothing below r1 is in use at a function's entry, and the wrapper's original has returned or
// not yet run), with kCallDataMax bytes of our data at sp+0x100 that the callee never touches (it writes only below its
// sp, and above it only through the address it is given). Every register is put back afterwards except the FP status
// (as rex::ppc::Call). False when the stack has no room (nothing ran).
constexpr uint32_t kFrame = 0x400, kFrameData = 0x100;
class GameGuest final : public Guest {
 public:
  GameGuest(PPCContext& ctx, uint8_t* b) : Guest(b), ctx_(ctx) {}
  int ClassOfCopy(uint32_t obj) override { return clones::ClassOfCopy(obj); }
  bool Has(uint32_t fn) override { return Resolve(fn) != nullptr; }
  bool Call(uint32_t fn, const uint64_t* args, int n, const double* f1, uint64_t* r3, uint8_t* data, uint32_t len,
            const double* f2) override {
    PPCFunc* p = Resolve(fn);
    if (!p || n < 0 || n > 8 || len > kCallDataMax) return false;
    const uint32_t sp0 = ctx_.r1.u32;
    const uint32_t sp = (sp0 - kFrame) & ~15u;
    if (sp0 < 0x3000 || sp0 > 0xFFFF0000u || !Writable(sp - 0x2000, 0x2000 + kFrame)) return false;
    // (the thread's own stack limit, as the SDK's frames test it: a call that would cross it does not run)
    const uint32_t limit = rex::ppc::GetStackLimit(ctx_, base);
    if (limit && sp0 > limit && sp - 0x2000 <= limit) return false;
    const uint32_t d = sp + kFrameData;
    uint64_t a[8] = {};
    for (int i = 0; i < n; i++) a[i] = args[i] == kArgData ? d : args[i];
    if (len) std::memcpy(base + d, data, len);
    const PPCContext saved = ctx_;
    const uint32_t chain = __builtin_bswap32(sp0);
    std::memcpy(base + sp, &chain, 4);  // (back chain)
    ctx_.r1.u64 = sp;
    ctx_.lr = rex::ppc::kHostReturnAddress;
    PPCRegister* const regs[8] = {&ctx_.r3, &ctx_.r4, &ctx_.r5, &ctx_.r6, &ctx_.r7, &ctx_.r8, &ctx_.r9, &ctx_.r10};
    for (int i = 0; i < n; i++) regs[i]->u64 = a[i];
    if (f1) ctx_.f1.f64 = *f1;
    if (f2) ctx_.f2.f64 = *f2;
    p(ctx_, base);
    if (r3) *r3 = ctx_.r3.u64;
    const PPCFPSCRRegister fpscr = ctx_.fpscr;
    ctx_ = saved;
    ctx_.fpscr = fpscr;
    if (len) std::memcpy(data, base + d, len);
    return true;
  }

 private:
  bool Writable(uint32_t a, uint32_t n) const {
    return platform::GuestReadable(::hod::GuestAt(base, a), a, n);  // (a boss copy's every think and draw: no VirtualQuery)
  }
  PPCContext& ctx_;
};

struct Orig {
  PPCContext* ctx;
  uint8_t* base;
  PPCFunc* fn;
  static void Run(void* u) {
    auto* o = static_cast<Orig*>(u);
    o->fn(*o->ctx, o->base);
  }
};

void Wrap(Fn which, PPCContext& ctx, uint8_t* base, PPCFunc* original) {
  if (!Armed()) return original(ctx, base);
  Orig o{&ctx, base, original};
  GameGuest g(ctx, base);
  Wrapped(which, g, ctx.r3.u32, Original{&Orig::Run, &o});
}

void WrapForm(int form, int k, PPCContext& ctx, uint8_t* base, PPCFunc* original) {
  if (!Armed() || !DraFormCount()) return original(ctx, base);
  Orig o{&ctx, base, original};
  GameGuest g(ctx, base);
  DraForm(form, k, g, ctx.r3.u32, ctx.f1.f64, Original{&Orig::Run, &o});
}

void Log(const char* line) { REXLOG_INFO("openhod: bosscopy: {}", line); }

uint8_t* GuestBase() {
  const rex::ppc::BoundThread bound = rex::ppc::GetBoundThread();
  if (bound.base) return bound.base;
  auto* memory = REX_GUEST_MEMORY();
  return memory ? memory->GetView().GetVirtualMembase() : nullptr;
}

bus::Result OnStageEnter(bus::HookCall&, void*) {
  uint8_t* base = GuestBase();
  CheckVtables(base);
  RoomValuesReset(base, "stage start");
  return bus::Result::kContinue;
}

bus::Result OnStageLeave(bus::HookCall&, void*) {
  RoomValuesReset(GuestBase(), "stage end");
  return bus::Result::kContinue;
}

}  // namespace

void Arm(bool title_update) {
  SetLog(&Log);
  if (!title_update) {
    REXLOG_WARN("openhod: bosscopy off (the boss copies' wrappers are compiled into title update 2 builds only)");
    return;
  }
  bus::Owner* owner = bus::RegisterOwner("F4 boss copies");
  // (order 20: after the clone registry's stage start, order 10)
  bus::Subscribe(HookId::StageEnter, owner, 20, &OnStageEnter);
  bus::Subscribe(HookId::StageLeave, owner, 20, &OnStageLeave);
  SetWanted(true);
  REXLOG_INFO("openhod: bosscopy: wanted (armed at the first stage start whose vtables this build knows)");
}

}  // namespace hod::bosscopy

// ---- the wrapped functions (bosscopy.h): r3 = the object
using hod::bosscopy::Fn;

#define HOD_BOSSCOPY_WRAP(addr, which)                                \
  REX_EXTERN(__imp__sub_##addr);                                      \
  REX_HOOK_RAW(sub_##addr) {                                          \
    hod::bosscopy::Wrap(which, ctx, base, &__imp__sub_##addr);        \
  }
#define HOD_BOSSCOPY_FORM(addr, form, k)                              \
  REX_EXTERN(__imp__sub_##addr);                                      \
  REX_HOOK_RAW(sub_##addr) {                                          \
    hod::bosscopy::WrapForm(form, k, ctx, base, &__imp__sub_##addr);  \
  }

HOD_BOSSCOPY_WRAP(8228FE90, Fn::kFafniThink)  // Gergoth's think (vt+0x70)
HOD_BOSSCOPY_WRAP(8228F3B8, Fn::kFafniVt6c)   // Gergoth's update (vt+0x6C: his decision 82298E38)
HOD_BOSSCOPY_WRAP(8229F598, Fn::kLastThink)   // Menace's think
// (the game's own function is its fixed-step port: ports/fs_f_menaceroll.cpp)
extern "C" REX_FUNC(openhod_fs_sub_8229EBA8);
REX_HOOK_RAW(sub_8229EBA8) { hod::bosscopy::Wrap(Fn::kLastVt6c, ctx, base, &openhod_fs_sub_8229EBA8); }  // Menace's update (his target pick)
HOD_BOSSCOPY_WRAP(8229E898, Fn::kLastVt1c)    // Menace's vt+0x1C (his floor flag)
HOD_BOSSCOPY_WRAP(8226A990, Fn::kBrauThink)   // Brauner's think
HOD_BOSSCOPY_WRAP(82269628, Fn::kBrauVt24)    // Brauner's draw
HOD_BOSSCOPY_WRAP(82269CC0, Fn::kBrauVt6c)    // Brauner's update
HOD_BOSSCOPY_WRAP(8225DAE8, Fn::kDraCtlVt14)  // Dracula's controller's update (vt+0x14: adopts the copy's forms)
HOD_BOSSCOPY_FORM(8227AB30, 0, 0)             // Dracula's 2nd form (x1dr01) update (vt+0x6C)
HOD_BOSSCOPY_FORM(82283288, 1, 0)             // Dracula's 3rd form (DRA3) update (vt+0x6C)
HOD_BOSSCOPY_FORM(82284478, 1, 1)             // DRA3's think (vt+0x70; f1 = dt)

// Menace's rect test 822ABC00 (lastrects.h; a leaf): r15 = his pick's object, lr = the call's return address
REX_EXTERN(__imp__sub_822ABC00);
REX_HOOK_RAW(sub_822ABC00) {
  if (!hod::bosscopy::Armed()) return __imp__sub_822ABC00(ctx, base);
  hod::bosscopy::Orig o{&ctx, base, &__imp__sub_822ABC00};
  double* const f[4] = {&ctx.f1.f64, &ctx.f2.f64, &ctx.f3.f64, &ctx.f4.f64};
  hod::bosscopy::RectTest(static_cast<uint32_t>(ctx.lr), ctx.r15.u32, f,
                          hod::bosscopy::Original{&hod::bosscopy::Orig::Run, &o});
}
