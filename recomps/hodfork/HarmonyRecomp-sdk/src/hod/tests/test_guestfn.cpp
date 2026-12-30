// OpenHoD offline test (B-fork-module-answers-exe-calls): guestfn::SetIn on the SDK's own FunctionDispatcher and
// GuestAddressSpace. A replaced module function must be what runs for a call from its own module (the guest dispatch
// table) and for a call from the exe (the dispatcher's host map), and what FindFunction gives, so that the behaviour
// engine's routes (bh_charports.h) know they are on. No game needed.
#include <cstdint>
#include <cstdio>

#include <rex/kernel/function_dispatcher.h>
#include <rex/kernel/heap.h>

#include "../behaviour/bh_charports.h"
#include "../guestfn.h"

static int g_fail, g_pass;
#define CHECK(c, what)                               \
  do {                                               \
    if (c) {                                         \
      g_pass++;                                      \
    } else {                                         \
      g_fail++;                                      \
      printf("FAIL %s (line %d)\n", what, __LINE__); \
    }                                                \
  } while (0)

// The exe (code 0x82220000) and a template player module at the first player slot.
static constexpr uint32_t kExe = 0x82000000, kExeCode = 0x82220000, kMod = 0x85700000, kModCode = 0x85710000,
                          kCodeBytes = 0x10000, kImageBytes = 0x40000;
static constexpr uint32_t kIdFn = kModCode + 0x100, kSetState = kModCode + 0x4690;

// (each with its own body: the linker folds identical functions into one address, and every check would pass)
static void Stock(PPCContext& ctx, uint8_t*) { ctx.r3.u64 = 32; }
static void Stock2(PPCContext& ctx, uint8_t*) { ctx.r3.u64 = 2; }
static void Answer(PPCContext& ctx, uint8_t*) { ctx.r3.u64 = 12; }
static void Thunk(PPCContext& ctx, uint8_t*) { ctx.r3.u64 = 4; }
static void Register(rex::kernel::IFunctionRegistrar* r) {
  r->SetFunction(kIdFn, &Stock);
  r->SetFunction(kSetState, &Stock2);
}

static rex::kernel::GuestAddressSpace* g_memory;
static rex::kernel::FunctionDispatcher* g_dispatcher;

// What REX_CALL_INDIRECT_FUNC runs for `target` in code of the module at code_base (its image's end is its table).
static ::PPCFunc* Callee(uint32_t image, uint32_t code_base, uint32_t target) {
  ::PPCFunc* f = nullptr;
  if (target - code_base < kCodeBytes + rex::kernel::FunctionDispatcher::kThunkReserveSize)
    f = *reinterpret_cast<::PPCFunc**>(g_memory->GetVirtualMembase() + image + kImageBytes +
                                       uint64_t(target - code_base) * 2);
  return f ? f : g_dispatcher->GetFunction(target);
}
static ::PPCFunc* FromExe(uint32_t t) { return Callee(kExe, kExeCode, t); }
static ::PPCFunc* FromModule(uint32_t t) { return Callee(kMod, kModCode, t); }

static bool ours(uint8_t*, uint32_t, uint32_t) { return true; }

int main() {
  CHECK(&Stock != &Stock2 && &Stock != &Answer && &Stock2 != &Answer && &Answer != &Thunk, "four functions, not folded");
  rex::kernel::GuestAddressSpace memory;
  if (!memory.Initialize()) return printf("FAIL: no guest memory\n"), 1;
  rex::kernel::FunctionDispatcher dispatcher(&memory);
  g_memory = &memory, g_dispatcher = &dispatcher;
  CHECK(dispatcher.InitializeFunctionTable(kExeCode, kCodeBytes, kExe, kImageBytes, true), "the exe's table");
  CHECK(dispatcher.InitializeFunctionTable(kModCode, kCodeBytes, kMod, kImageBytes), "the module's table");
  dispatcher.RegisterModule("simon", kModCode, &Register);
  CHECK(FromExe(kIdFn) == &Stock && FromModule(kIdFn) == &Stock, "before: both callers run the module's code");

  // the player module's id answer: the exe asks it (82445D78, the base stats), the module itself may too
  CHECK(hod::guestfn::SetIn(&dispatcher, kIdFn, &Answer), "SetIn: ok");
  CHECK(FromModule(kIdFn) == &Answer, "a call from the module runs the answer");
  CHECK(FromExe(kIdFn) == &Answer, "a call from the exe runs the answer");
  CHECK(dispatcher.GetFunction(kIdFn) == &Answer, "FindFunction's map gives the answer");
  CHECK(FromExe(kSetState) == &Stock2 && FromModule(kSetState) == &Stock2, "no other function changed");

  // refusals
  CHECK(!hod::guestfn::SetIn(nullptr, kIdFn, &Answer), "no dispatcher: refused");
  CHECK(!hod::guestfn::SetIn(&dispatcher, kIdFn, nullptr), "no function: refused");
  CHECK(!hod::guestfn::SetIn(&dispatcher, 0x90000000, &Answer), "an address in no module: refused");

  // the behaviour engine's route over it, with bh_host.cpp's two resolvers: on after one route (it read "stock" again
  // at every update while only the guest table was written)
  bhports::g_find = [](uint32_t fn) { return reinterpret_cast<void*>(g_dispatcher->GetFunction(fn)); };
  bhports::g_set = [](uint32_t fn, void* f) {
    return hod::guestfn::SetIn(g_dispatcher, fn, reinterpret_cast<::PPCFunc*>(f));
  };
  static char answer_tag;   // (stands for openhod_charport_answer: only its address matters here)
  bhports::g_answer = &answer_tag;
  void* const thunk = reinterpret_cast<void*>(&Thunk);
  CHECK(bhports::route(kSetState, thunk, &ours) == bhports::Result::kOk, "the setState word's route");
  CHECK(bhports::routed(kSetState, thunk), "...reads as on");
  CHECK(bhports::unwrap(kSetState, bhports::g_find(kSetState)) == reinterpret_cast<void*>(&Stock2),
        "...the engine's own call still gets the module's code");
  CHECK(bhports::route(kIdFn, thunk, &ours) == bhports::Result::kOk &&
            bhports::unwrap(kIdFn, bhports::g_find(kIdFn)) == reinterpret_cast<void*>(&Answer),
        "a route over a module answer keeps that answer as its original");

  // the module unloaded and loaded again at its slot: its own code for everyone, then the answer again
  dispatcher.UnregisterModule("simon");
  CHECK(!hod::guestfn::SetIn(&dispatcher, kIdFn, &Answer), "unloaded: refused");
  CHECK(dispatcher.InitializeFunctionTable(kModCode, kCodeBytes, kMod, kImageBytes), "the table again");
  dispatcher.RegisterModule("simon", kModCode, &Register);
  CHECK(FromExe(kIdFn) == &Stock && FromModule(kIdFn) == &Stock, "loaded again: the module's own code");
  CHECK(!bhports::routed(kSetState, thunk), "...and the route reads as off");
  CHECK(hod::guestfn::SetIn(&dispatcher, kIdFn, &Answer) && FromExe(kIdFn) == &Answer && FromModule(kIdFn) == &Answer,
        "...answered again for both");
  printf("test_guestfn: %d passed, %d failed\n", g_pass, g_fail);
  return g_fail ? 1 : 0;
}
