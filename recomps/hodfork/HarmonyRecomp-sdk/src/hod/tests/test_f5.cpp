// OpenHoD F5 offline test: the hub (behaviour/proxy/hodproxy/hub.h) built with HOD_FORK_HOST, and the behaviour host's
// guest calls (behaviour/bh_guestcall.h) on ReXGlue v0.14's register file. No game needed.
//   - boot: features whose game functions all have source hooks go on; a function with none turns its feature off,
//     or only its part; a game module's function (late hook) is refused; thunks come from the host's allocator; the
//     log lines are the proxy's ("features: on (...; source hooks)", "features: rows of ...");
//   - a source hook (as bh_hooks_gen.inc writes them) runs the game's own function until boot arms its slot, then the
//     chain: lowest order first, pass-through, around, consume; the game-code check runs once, at the first call;
//   - guest calls: frame below r1, back chain, zeroed stack arguments, frame bytes, args r3..r10, f1/f2 in, r3/f1 out,
//     lr the host return address, every register put back except fpscr, and the refusals.
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>

#include "../behaviour/bh_guestcall.h"

static std::string g_log;
static void logf(const char* fmt, ...) {
  char buf[2048];
  va_list a;
  va_start(a, fmt);
  vsnprintf(buf, sizeof buf, fmt, a);
  va_end(a);
  g_log += buf;
  g_log += '\n';
}
static bool readable(const void* p, size_t n) {
  MEMORY_BASIC_INFORMATION mi;
  return p && VirtualQuery(p, &mi, sizeof mi) && mi.State == MEM_COMMIT &&
         (uintptr_t)p + n <= (uintptr_t)mi.BaseAddress + mi.RegionSize;
}
namespace collshapes {
inline uint64_t fnv64(const void* p, size_t n) {
  uint64_t h = 0xcbf29ce484222325ull;
  for (size_t i = 0; i < n; i++) h = (h ^ ((const uint8_t*)p)[i]) * 0x100000001b3ull;
  return h;
}
}  // namespace collshapes
#define HOD_FORK_HOST 1
#include "../behaviour/proxy/hodproxy/hub.h"

static int g_fail, g_pass;
#define CHECK(c, what)                                \
  do {                                                \
    if (c) {                                          \
      g_pass++;                                       \
    } else {                                          \
      g_fail++;                                       \
      printf("FAIL %s (line %d)\n", what, __LINE__);  \
    }                                                 \
  } while (0)
static bool has(const std::string& s, const std::string& what) { return s.find(what) != std::string::npos; }

// ---- fake game functions (the generated __imp__sub_X) and their source hooks (as gen_bh_hooks.py writes them)
static std::string g_trace;
static void origA(void*, uint8_t*) { g_trace += "A"; }
static void origB(void*, uint8_t*) { g_trace += "B"; }
static void origD(void*, uint8_t*) { g_trace += "D"; }
static std::atomic<int> sA{-1}, sB{-1}, sD{-1};
static const hub::ForkHook kHooks[] = {
    {0x82000A00u, &origA, &sA},
    {0x82000B00u, &origB, &sB},
    {0x82000D00u, &origD, &sD},   // (0x82000C00 and 0x82000E00: no source hook in this "build")
};
namespace hub {
const ForkHook* fork_hook(uint32_t guest) {
  for (const auto& h : kHooks)
    if (h.guest == guest) return &h;
  return nullptr;
}
// (the features OpenHoD answers in source: as bh_host.cpp)
bool fork_in_source(const char* id) {
  return !strcmp(id, "boss-rules") || !strcmp(id, "enemy-paths") || !strcmp(id, "gimmick-tags") ||
         !strcmp(id, "dlc-module-reuse") ||   // (the SDK's LoadUserModule shares the module: no proxy rewrite)
         !strcmp(id, "boss-rooms");           // (src/hod/bossroom: the proxy has no boss rooms)
}
}  // namespace hub
static uint8_t g_guest[0x40000];   // (the "guest memory" the chains get: no game code in it, so nothing checks)
static void hookA(void* c) {
  const int k = sA.load(std::memory_order_acquire);
  if (k < 0) return origA(c, g_guest);
  hub::fork_run(k, c, g_guest);
}
static void hookB(void* c) {
  const int k = sB.load(std::memory_order_acquire);
  if (k < 0) return origB(c, g_guest);
  hub::fork_run(k, c, g_guest);
}
static void hookD(void* c) {
  const int k = sD.load(std::memory_order_acquire);
  if (k < 0) return origD(c, g_guest);
  hub::fork_run(k, c, g_guest);
}

// handlers: record, then around / before / after / consume
static void h_before(const hub::Next& next, void* c, uint8_t* b) {
  g_trace += "1";
  next(c, b);
}
static void h_after(const hub::Next& next, void* c, uint8_t* b) {
  next(c, b);
  g_trace += "2";
}
static void h_around(const hub::Next& next, void* c, uint8_t* b) {
  g_trace += "(";
  next(c, b);
  g_trace += ")";
}
static void h_consume(const hub::Next&, void*, uint8_t*) { g_trace += "x"; }
static void h_pass(const hub::Next& next, void* c, uint8_t* b) { next(c, b); }
static void h_c(const hub::Next& next, void* c, uint8_t* b) {   // (f3's handler on its own function: never installed)
  g_trace += "!";
  next(c, b);
}
static bool when_no() { return false; }

static const hub::Spec kSpecs[] = {
    {"one", 0x82000A00, 0, 0, 10, &h_after, "a after"},
    {"one", 0x82000A00, 0, 0, 5, &h_before, "a before"},
    {"one", 0x82000B00, 0, 0, 5, &h_consume, "b consume"},
    {"two", 0x82000A00, 0, 0, 1, &h_around, "a around"},
    {"two", 0x82000C00, 0, 0, 5, &h_pass, "c (no source hook)"},   // (two off: a plain hook can't go in)
    {"three", 0x82000D00, 0, 0, 5, &h_around, "d around", nullptr, "pd"},
    {"three", 0x82000E00, 0, 0, 5, &h_c, "e (no source hook)", nullptr, "pe"},   // (only part pe off)
    {"three", 0x82000B00, 0, 0, 7, &h_pass, "b when no", &when_no},   // (its `when` says no: left out)
    {"unnamed", 0x82000A00, 0, 0, 0, &h_consume, "not named"},
};
static void thunk_fn(void*, uint8_t*) {}
static void thunk_fn2(void*, uint8_t*) {}
static const hub::ThunkSpec kThunks[] = {
    {"one", "t", &thunk_fn},
    {"four", "t4", &thunk_fn2},   // (its allocation fails: four off)
};
static const hub::ModSpec kMods[] = {
    {"one", "dll_fcdeath.dll", 0x88000000, 0, 0, 5, &h_pass, "a module function"},
};
static hub::Fn fake_get(void*, uint32_t g) {
  if (g == 0x82F00010) return &thunk_fn;   // (the thunk the allocator gave)
  if (const hub::ForkHook* h = hub::fork_hook(g)) return h->original;   // (a registered function: its host code)
  return g == 0x82000C00 || g == 0x82000E00 ? &origA : nullptr;   // (functions of the game without a source hook)
}
static uint32_t fake_alloc_thunk(void*, hub::Fn fn, uint32_t) { return fn == &thunk_fn ? 0x82F00010 : 0; }
static bool fake_call(void*, uint8_t*, uint32_t, const uint64_t*, int, uint64_t*, const double*, double*) {
  return false;
}
static uint32_t fake_alloc(void*, uint8_t*, uint32_t) { return 0; }

static void test_hub() {
  // before boot: the source hooks run the game's own functions only
  PPCContext ctx{};
  g_trace.clear();
  hookA(&ctx), hookB(&ctx), hookD(&ctx);
  CHECK(g_trace == "ABD", "unarmed source hooks run the game's own function");
  SetEnvironmentVariableA("HOD_FEATURES", "one, two,three ,four");
  SetEnvironmentVariableA("HOD_FEATURE_DATA", nullptr);
  hub::boot(&fake_get, nullptr, nullptr, kSpecs, (int)(sizeof kSpecs / sizeof kSpecs[0]),
            hub::Services{&fake_call, &fake_alloc, nullptr}, kThunks, (int)(sizeof kThunks / sizeof kThunks[0]),
            &fake_alloc_thunk, nullptr, kMods, (int)(sizeof kMods / sizeof kMods[0]));
  printf("%s", g_log.c_str());
  CHECK(has(g_log, "features: two off (sub_82000C00 has no source hook in this OpenHoD build)"), "two off: why");
  CHECK(has(g_log, "features: warning: three: part pe off (sub_82000E00 has no source hook in this OpenHoD build)"),
        "three: only part pe off");
  CHECK(has(g_log, "features: four off (its thunk t4 could not be made"), "four off: its thunk");
  CHECK(has(g_log, "features: on (one: 3 hooks, 1 thunk, three: 1 hook; 3 hooked functions, 0 ending in an Extended "
                   "collision port; source hooks)"),
        "the on line");
  CHECK(!has(g_log, "self-check"), "no trampoline self-check in the fork");
  CHECK(has(g_log, "features: rows of one: a after 82000A00, a before 82000A00, b consume 82000B00"), "one's rows");
  CHECK(has(g_log, "features: rows of three: d around 82000D00"), "three's rows (the `when` row left out)");
  CHECK(has(g_log, "features: warning: one: a module function not hooked (a game module's own functions are not "
                   "hooked in OpenHoD yet): the game's own code runs"),
        "late hooks refused");
  CHECK(hub::thunk("one", "t") == 0x82F00010 && hub::thunk("four", "t4") == 0, "thunks handed out");
  CHECK(sA.load() >= 0 && sB.load() >= 0 && sD.load() >= 0, "the three slots armed");
  CHECK(hub::part_on("three", "pd") && !hub::part_on("three", "pe"), "part_on");
  // chains: one's a (5 before, 10 after) around the game's A; two's around (order 1) is not there (two is off)
  g_trace.clear();
  hookA(&ctx);
  CHECK(g_trace == "1A2", "a: lowest order first, around the game's own function");
  g_trace.clear();
  hookB(&ctx);
  CHECK(g_trace == "x", "b: consumed (the game's B does not run)");
  g_trace.clear();
  hookD(&ctx);
  CHECK(g_trace == "(D)", "d: around");
  CHECK(has(g_log, "features: game code:"), "the game-code check ran at the first chain call");
  const size_t once = g_log.size();
  hookA(&ctx);
  CHECK(g_log.size() == once, "the game-code check runs once");
}

// ---- guest calls
static PPCContext* g_seen;
static uint8_t* g_base;
static uint32_t g_sp_seen, g_chain_seen;
static uint8_t g_arg5c, g_arg57;
static uint64_t g_lr_seen;
static double g_f1_seen, g_f2_seen;
static uint64_t g_args_seen[8];
static void callee(void* c, uint8_t* b) {
  PPCContext& x = *static_cast<PPCContext*>(c);
  g_seen = &x;
  g_sp_seen = x.r1.u32;
  g_chain_seen = _byteswap_ulong(*(uint32_t*)(b + x.r1.u32));
  g_arg5c = b[x.r1.u32 + 0x5C];
  g_arg57 = b[x.r1.u32 + 0x57];
  g_lr_seen = x.lr;
  g_f1_seen = x.f1.f64, g_f2_seen = x.f2.f64;
  PPCRegister* const r[8] = {&x.r3, &x.r4, &x.r5, &x.r6, &x.r7, &x.r8, &x.r9, &x.r10};
  for (int i = 0; i < 8; i++) g_args_seen[i] = r[i]->u64;
  // (the callee clobbers what a game function may)
  x.r3.u64 = 0x1234;
  x.r14.u64 = 0xBAD, x.r31.u64 = 0xBAD, x.ctr.u64 = 0xBAD, x.lr = 0xBAD;
  x.f1.f64 = 2.5, x.f14.f64 = -1;
  x.cr0.lt = 1;
  x.fpscr.csr = 0x1F80 ^ 0x6000;   // (a rounding mode change: the host's FP state, kept)
}
static int g_called;
static void counted(void*, uint8_t*) { g_called++; }

static void test_calls() {
  std::vector<uint8_t> mem(0x40000);
  uint8_t* base = mem.data();
  PPCContext ctx{};
  ctx.r1.u64 = 0x30000;
  ctx.r13.u64 = 0;   // (no thread block: no stack limit)
  ctx.r14.u64 = 14, ctx.r31.u64 = 31, ctx.ctr.u64 = 7, ctx.lr = 0x82001234;
  ctx.f14.f64 = 14.0, ctx.f1.f64 = 1.0;
  ctx.cr0.lt = 0;
  ctx.fpscr.csr = 0x1F80;
  std::memset(base + 0x30000 - 0x400, 0xEE, 0x400);   // (stale stack bytes the callee must not see)
  const uint64_t args[3] = {0x82000000, 5, 0xFFFFFFFF};
  const hod::behaviour::CallByte fb[1] = {{0x57, 9}};
  uint64_t r3 = 0;
  double f1o = 0, f1 = 0.25, f2 = 0.75;
  const bool ok = hod::behaviour::CallGuest(ctx, base, &callee, args, 3, &r3, &f1, &f1o, &f2, fb, 1);
  CHECK(ok, "the call ran");
  CHECK(g_seen == &ctx, "on the caller's own register file");
  CHECK(g_sp_seen == ((0x30000u - 0x400u) & ~15u) && g_chain_seen == 0x30000, "frame below r1, back chain");
  CHECK(g_arg5c == 0 && g_arg57 == 9, "stack arguments zeroed, frame byte written");
  CHECK(g_lr_seen == rex::ppc::kHostReturnAddress, "lr: the host return address");
  CHECK(g_args_seen[0] == 0x82000000 && g_args_seen[1] == 5 && g_args_seen[2] == 0xFFFFFFFF, "args r3..r5");
  CHECK(g_f1_seen == 0.25 && g_f2_seen == 0.75, "f1 / f2 in");
  CHECK(r3 == 0x1234 && f1o == 2.5, "r3 / f1 out");
  CHECK(ctx.r1.u64 == 0x30000 && ctx.r3.u64 == 0 && ctx.r14.u64 == 14 && ctx.r31.u64 == 31 && ctx.ctr.u64 == 7 &&
            ctx.lr == 0x82001234 && ctx.f1.f64 == 1.0 && ctx.f14.f64 == 14.0 && ctx.cr0.lt == 0,
        "every register put back");
  CHECK(ctx.fpscr.csr == (0x1F80 ^ 0x6000), "fpscr as the call left it");
  // refusals: nothing runs
  g_called = 0;
  PPCContext low{};
  low.r1.u64 = 0x2000;
  CHECK(!hod::behaviour::CallGuest(low, base, &counted, args, 1, nullptr, nullptr, nullptr, nullptr, nullptr, 0),
        "r1 too low: refused");
  const hod::behaviour::CallByte chain[1] = {{0, 1}};
  CHECK(!hod::behaviour::CallGuest(ctx, base, &counted, args, 1, nullptr, nullptr, nullptr, nullptr, chain, 1),
        "a frame byte on the back chain: refused");
  CHECK(!hod::behaviour::CallGuest(ctx, base, &counted, args, 9, nullptr, nullptr, nullptr, nullptr, nullptr, 0),
        "more than 8 args: refused");
  CHECK(!hod::behaviour::CallGuest(ctx, base, nullptr, args, 1, nullptr, nullptr, nullptr, nullptr, nullptr, 0),
        "no function: refused");
  PPCContext edge{};
  edge.r1.u64 = 0x3F000;   // (the frame's probe reaches below the buffer? no: above it the buffer ends at 0x40000)
  CHECK(hod::behaviour::CallGuest(edge, base, &counted, args, 1, nullptr, nullptr, nullptr, nullptr, nullptr, 0),
        "a call near the top of the stack runs");
  CHECK(g_called == 1, "only the allowed call ran");
}

int main() {
  test_hub();
  test_calls();
  printf("test_f5: %d passed, %d failed\n", g_pass, g_fail);
  return g_fail ? 1 : 0;
}
