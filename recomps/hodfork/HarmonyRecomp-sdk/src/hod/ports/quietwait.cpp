// openhod: the game's two waits at full speed sleep instead (quietwait.h).
#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#define X(n) extern "C" REX_FUNC(n);
X(sub_82643938) X(sub_8263D048) X(sub_8263CF80) X(sub_82600C80) X(sub_826566D0) X(sub_825FCFC0) X(sub_8260B090)
X(__savegprlr_29) X(__restgprlr_29)
#undef X
#else
#include "../../../generated/default/harmonyrecomp_pch.h"
#include "harmonyrecomp_funcs.h"
#endif

#include "quietwait.h"

#include <atomic>
#include <thread>

#if defined(__ANDROID__) || defined(__linux__)
#include <sys/prctl.h>
#endif

#include <rex/gpu/gpu_write_wait.h>
#include <rex/kernel/object/kernel_thread.h>

#include "port_common.h"

namespace hod::quietwait {

namespace {

using port::L32;

constexpr uint32_t kCounterAt = 10896, kIssued = 10908;  // the device's: where the chip counts, the last number handed out

std::atomic<bool> g_on{true};
thread_local uint32_t t_looks = 0;

struct Wait {
  uint8_t* base;
  uint32_t device, number;
};

bool Done(void* context) {
  const Wait& w = *static_cast<const Wait*>(context);
  std::atomic_thread_fence(std::memory_order_acquire);
  return !Behind(L32(w.base, w.device + kIssued), w.number, L32(w.base, L32(w.base, w.device + kCounterAt)));
}

}  // namespace

void SetOption(bool on) { g_on.store(on, std::memory_order_relaxed); }

void Chip(uint8_t* base, uint32_t device, uint32_t number) {
  if (!g_on.load(std::memory_order_relaxed)) return;
  Wait wait{base, device, number};
  const auto until = std::chrono::steady_clock::now() + kLookFirst;
  do {
    if (Done(&wait)) return;
    std::this_thread::yield();
  } while (std::chrono::steady_clock::now() < until);
  rex::gpu::WaitForGpuWrite(&Done, &wait, kMostSleep);
  // The title ends: so does this thread, here. The chip stands still then, and the SDK's forced stop reaches a thread only
  // in the game's translated code, where this wait hardly ever is: the window stayed for minutes.
  rex::kernel::KernelThread::CheckStop();
}

void JobsBegin() { t_looks = 0; }

void NoJob() {
#if !defined(_WIN32)
  if (!g_on.load(std::memory_order_relaxed) || !NapAfter(++t_looks)) return;
#if defined(__ANDROID__) || defined(__linux__)
  // (the system may add 50 us to a sleep of a thread that never said it minds)
  thread_local const bool sharp = prctl(PR_SET_TIMERSLACK, 5000UL, 0UL, 0UL, 0UL) == 0;
  (void)sharp;
#endif
  std::this_thread::sleep_for(kNap);
#endif
}

}  // namespace hod::quietwait

// sub_82643A38(device, number, why, flag): until the chip has done the commands up to the number
PORT_FUNC(sub_82643A38) {
#include "qw_chip.inc"
}

// sub_82609A58(worker): a worker's thread: a round of jobs after each start signal
PORT_FUNC(sub_82609A58) {
#include "qw_worker.inc"
}
