// openhod: the game's two waits that sleep (src/hod/ports/quietwait.cpp) against the game's originals (gen/quietwait.inc):
// the same way out, registers and memory, and the wait asks for exactly what the game's own test asks for.
#include "gen_harness.h"

#include <chrono>

#include <rex/gpu/gpu_write_wait.h>
#include <rex/kernel/object/kernel_thread.h>

#include "../ports/quietwait.h"

#define X(n) extern "C" REX_FUNC(n);
X(sub_82643A38) X(sub_82609A58) X(sub_82643938) X(sub_8263D048) X(sub_8263CF80) X(sub_82600C80) X(sub_826566D0)
X(sub_825FCFC0) X(sub_8260B090) X(__savegprlr_29) X(__restgprlr_29)
#undef X
#include "gen/quietwait.inc"

namespace {
constexpr u32 kDevice = 0x40000000, kCounter = 0x40010000, kThread = 0x41000000, kStack = 0x44010000, kWorker = 0x42000000;
gen_harness::GuestMem* g_m = nullptr;
u32 g_looks = 0, g_ends = 0, g_waits = 0, g_reach = 0, g_give_up = 0, g_idle = 0, g_jobs = 0, g_rounds = 0;
bool g_asked_right = true;
u32 g_stop_after = 0;  // the title ends: asked for the stop after so many waits (0: never)
struct Stopped {};
}  // namespace

extern "C" REX_FUNC(__savegprlr_29) { (void)ctx, (void)base; }
extern "C" REX_FUNC(__restgprlr_29) { (void)ctx, (void)base; }
extern "C" REX_FUNC(sub_82643938) { (void)ctx, (void)base; }
extern "C" REX_FUNC(sub_8263CF80) { ++g_ends; }
// the game's look: the chip comes one further each time; after g_give_up looks the game gives the wait up
extern "C" REX_FUNC(sub_8263D048) {
  ++g_looks;
  if (g_m->R32(kCounter) < g_reach) g_m->W32(kCounter, g_m->R32(kCounter) + 1);
  ctx.r3.s64 = g_give_up && g_looks >= g_give_up ? 0 : 1;
}
extern "C" REX_FUNC(sub_82600C80) {
  if (++g_rounds == 3) g_m->W32(kWorker + 0x1000 + 540, 1);  // the workers end
}
extern "C" REX_FUNC(sub_826566D0) { ++g_idle; }
extern "C" REX_FUNC(sub_825FCFC0) { ctx.r3.u64 = 1000 + g_idle; }
extern "C" REX_FUNC(sub_8260B090) { ctx.r3.u64 = ++g_jobs % 40 == 0; }

namespace rex::gpu {
bool WaitForGpuWrite(bool (*done)(void*), void* context, std::chrono::microseconds most) {
  ++g_waits;
  const u32 now = g_m->R32(kCounter);
  g_asked_right &= most <= std::chrono::milliseconds(2) && !done(context);
  g_m->W32(kCounter, 100);  // (the number waited for)
  g_asked_right &= done(context);
  g_m->W32(kCounter, 99);
  g_asked_right &= !done(context);
  g_m->W32(kCounter, now);
  return false;
}
}  // namespace rex::gpu

namespace rex::kernel {
void KernelThread::CheckStop() {
  if (g_stop_after && g_waits >= g_stop_after) throw Stopped{};
}
}  // namespace rex::kernel

int main() {
  using hod::quietwait::Behind;
  EXPECT(Behind(101, 100, 99) && !Behind(101, 100, 100) && !Behind(101, 100, 101), "behind until the number is reached");
  EXPECT(Behind(3, 0xFFFFFFFE, 0xFFFFFFFD) && !Behind(3, 0xFFFFFFFE, 2), "also where the numbers start again");
  using hod::quietwait::NapAfter;
  EXPECT(!NapAfter(1) && !NapAfter(31) && NapAfter(32) && NapAfter(5000), "a worker naps from its 32nd empty look on");

  gen_harness::GuestMem a, b;
  for (auto* m : {&a, &b}) {
    m->Map(kDevice, 0x20000), m->Map(kThread, 0x1000), m->Map(kStack - 0x10000, 0x10000), m->Map(kWorker, 0x3000);
    m->W32(kDevice + 10896, kCounter), m->W32(kDevice + 10908, 105), m->W32(kDevice + 13408, 0);
    m->W32(kThread + 256, kThread + 0x400), m->W32(kThread, kThread + 0x800), m->W32(kWorker + 112, kWorker + 0x1000);
  }
  struct Case {
    const char* what;
    u32 counter, reach, give_up;
    bool on;
  };
  for (const Case t : {Case{"done already", 100, 100, 0, true}, Case{"the chip comes", 90, 100, 0, true},
                       Case{"the game gives up", 90, 95, 7, true}, Case{"switched off", 90, 100, 0, false}}) {
    u32 looks[2], ends[2];
    PPCContext out[2];
    g_waits = 0, g_asked_right = true;
    hod::quietwait::SetOption(t.on);
    for (int port = 0; port < 2; ++port) {
      auto& m = port ? a : b;
      g_m = &m, g_looks = g_ends = 0, g_reach = t.reach, g_give_up = t.give_up;
      m.W32(kCounter, t.counter);
      PPCContext c = gen_harness::NewContext(kStack - 0x400);
      c.r13.u64 = kThread, c.r3.u64 = kDevice, c.r4.u64 = 100, c.r5.u64 = 6, c.r6.u64 = 0;
      (port ? sub_82643A38 : gen_sub_82643A38)(c, m.base());
      looks[port] = g_looks, ends[port] = g_ends, out[port] = c;
    }
    EXPECT(looks[0] == looks[1] && ends[0] == ends[1] && out[0].r1.u64 == out[1].r1.u64 && out[0].r9.u64 == out[1].r9.u64 &&
               a.R32(kCounter) == b.R32(kCounter),
           "%s: as the game's (%u looks)", t.what, looks[1]);
    EXPECT(g_asked_right && g_waits == (t.on ? looks[1] : 0), "  slept before each look, for the game's own condition (%u)", g_waits);
  }
  {  // the title ends while the chip stands still: the thread ends in the wait
    hod::quietwait::SetOption(true);
    g_m = &b, g_looks = g_ends = g_waits = 0, g_reach = 90, g_give_up = 50, g_stop_after = 3;
    b.W32(kCounter, 90);
    PPCContext c = gen_harness::NewContext(kStack - 0x400);
    c.r13.u64 = kThread, c.r3.u64 = kDevice, c.r4.u64 = 100, c.r5.u64 = 6, c.r6.u64 = 0;
    bool stopped = false;
    try {
      sub_82643A38(c, b.base());
    } catch (const Stopped&) {
      stopped = true;
    }
    EXPECT(stopped && g_waits == 3, "a game that ends: its thread leaves the wait (%u waits, %u looks)", g_waits, g_looks);
    g_stop_after = 0;
    b.W32(kCounter, a.R32(kCounter));
  }
  hod::quietwait::SetOption(true);
  u32 idle[2], jobs[2];
  for (int port = 0; port < 2; ++port) {
    auto& m = port ? a : b;
    g_m = &m, g_idle = g_jobs = g_rounds = 0;
    PPCContext c = gen_harness::NewContext(kStack - 0x400);
    c.r13.u64 = kThread, c.r3.u64 = kWorker;
    (port ? sub_82609A58 : gen_sub_82609A58)(c, m.base());
    idle[port] = g_idle, jobs[port] = g_jobs;
  }
  EXPECT(idle[0] == idle[1] && jobs[0] == jobs[1] && jobs[1] == 80, "the worker's loop: as the game's");
  EXPECT(a.R32(kWorker + 80) == b.R32(kWorker + 80) && a.R32(kWorker + 84) == b.R32(kWorker + 84), "  and its times");
  std::printf("%s: quiet waits (%d failures)\n", g_fail ? "FAIL" : "PASS", g_fail);
  return g_fail ? 1 : 0;
}
