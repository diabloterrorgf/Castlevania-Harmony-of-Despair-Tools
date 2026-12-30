// openhod: a replay's packing and unpacking begin once their maker is through (replay_job.h).
#include "replay_job.h"

#include <atomic>
#include <chrono>
#include <cstring>
#include <thread>

#include "../ports/port_common.h"

#if !defined(HOD_PORT_TEST)
#include <rex/kernel/object/kernel_thread.h>

#include "../inputs.h"
#endif

extern "C" REX_FUNC(__imp__sub_82478928);  // copies the header area, starts the packing
extern "C" REX_FUNC(__imp__sub_82478AE8);  // checks the file, copies the header area, starts the unpacking
extern "C" REX_FUNC(__imp__sub_82227A78);  // (job): packs, in a thread of its own; it ends the thread
extern "C" REX_FUNC(__imp__sub_82227B00);  // (job): unpacks, the same way
extern "C" REX_FUNC(__imp__sub_82476C20);  // 1: the replay is still being packed
extern "C" REX_FUNC(__imp__sub_82655CB0);  // (handle): closes it

namespace hod::replayjob {
namespace {

using port::L32;
using port::L8;
using port::S32;
using port::S8;

constexpr uint32_t kReplaySlot = 0x8291D9C0;                  // *: the replay object
constexpr uint32_t kPackJob = 10080, kUnpackJob = 10088;      // its two jobs; the word after each: 0 at work, 1 done, -1 failed
constexpr uint32_t kHandle = 0, kError = 4, kBusy = 8;        // of a job
constexpr std::chrono::milliseconds kHeldUp{500};
constexpr int kPatienceMs = 5000;   // (a maker needs microseconds; so long only that nothing waits for ever for one that never comes back)

std::atomic<int> g_makers{0};   // how many are between "about to start a thread" and "through with its job"
std::atomic<int> g_test{-1};    // (-1: not asked for yet)
std::atomic<bool> g_said{false};

// From before the thread is made until its maker is through, on every way out (a stopped one unwinds)
class Maker {
 public:
  explicit Maker(bool on) : on_(on) {
    if (on_) g_makers.fetch_add(1, std::memory_order_relaxed);   // (making the thread shows it this)
  }
  ~Maker() {
    if (on_) g_makers.fetch_sub(1, std::memory_order_release);
  }
  Maker(const Maker&) = delete;
  Maker& operator=(const Maker&) = delete;

 private:
  const bool on_;
};

void AwaitMaker() {
  int waits = 0;
  for (; waits < kPatienceMs && g_makers.load(std::memory_order_acquire) != 0; ++waits) {
    std::this_thread::sleep_for(std::chrono::milliseconds(1));
#if !defined(HOD_PORT_TEST)
    rex::kernel::KernelThread::CheckStop();
#endif
  }
  if (waits && !g_said.exchange(true)) PORT_LOG("%s", "openhod: replay: a thread was there before its maker was through: it waited (said once)");
}

Test Asked() {
  int t = g_test.load(std::memory_order_relaxed);
  if (t < 0) {
#if defined(HOD_PORT_TEST)
    t = static_cast<int>(Test::kOff);
#else
    t = static_cast<int>(TestOf(ProcessEnv("HOD_TEST_REPLAY_JOB").c_str()));
    if (t) PORT_LOG("openhod: replay: HOD_TEST_REPLAY_JOB: the maker of a replay's thread is held up%s", t == static_cast<int>(Test::kNoWait) ? ", and the thread doesn't wait for it" : "");
#endif
    g_test.store(t, std::memory_order_relaxed);
  }
  return static_cast<Test>(t);
}

// The replay is being packed, and the game would say so as well: its state says "at work", its thread "busy"
bool Packing(uint8_t* base) {
  const uint32_t replay = L32(base, kReplaySlot);
  if (!replay || L32(base, replay + kPackJob + 4) != 0) return false;
  const uint8_t busy = L8(base, L32(base, replay + kPackJob) + kBusy);
  std::atomic_thread_fence(std::memory_order_acquire);
  return busy != 0;
}

// The maker's last words again, once the thread is done with the job or the time is over: as if it wrote them only now
void HoldUp(uint8_t* base, uint32_t job_at) {
  const uint32_t replay = L32(base, kReplaySlot);
  if (!replay || L32(base, replay + job_at + 4) != 0) return;   // (nothing was started)
  const uint32_t job = L32(base, replay + job_at), handle = L32(base, job + kHandle);
  if (L32(base, job + kError) != 0) return;   // (no thread could be made, or its work failed)
  for (auto until = std::chrono::steady_clock::now() + kHeldUp; L8(base, job + kBusy) != 0 && std::chrono::steady_clock::now() < until;)
    std::this_thread::sleep_for(std::chrono::milliseconds(1));
  S32(base, job + kHandle, handle), S32(base, job + kError, 0), S8(base, job + kBusy, 1);
}

void Make(PPCContext& ctx, uint8_t* base, PPCFunc* maker, uint32_t job_at) {
  const Test test = Asked();
  const Maker on(test != Test::kNoWait);
  maker(ctx, base);
  if (test != Test::kOff) HoldUp(base, job_at);
}

}  // namespace

Test TestOf(const char* text) {
  return !text ? Test::kOff : std::strcmp(text, "held-up") == 0 ? Test::kHeldUp : std::strcmp(text, "no-wait") == 0 ? Test::kNoWait : Test::kOff;
}
void SetTest(Test test) { g_test.store(static_cast<int>(test), std::memory_order_relaxed); }

void Save(PPCContext& ctx, uint8_t* base) { Make(ctx, base, &__imp__sub_82478928, kPackJob); }
void Load(PPCContext& ctx, uint8_t* base) { Make(ctx, base, &__imp__sub_82478AE8, kUnpackJob); }

}  // namespace hod::replayjob

// The two threads
PORT_FUNC(sub_82227A78) {
  hod::replayjob::AwaitMaker();
  __imp__sub_82227A78(ctx, base);
}
PORT_FUNC(sub_82227B00) {
  hod::replayjob::AwaitMaker();
  __imp__sub_82227B00(ctx, base);
}

// sub_82655CB0(handle): the game closes a handle. Both threads do it between their result and their "not busy": who sees that has seen
// the result. (For every other caller a barrier more.)
PORT_FUNC(sub_82655CB0) {
  std::atomic_thread_fence(std::memory_order_seq_cst);
  __imp__sub_82655CB0(ctx, base);
}

// sub_82476C20(): the stage's last state asks whether the replay is still being packed. Is it, the answer is the game's own; else the game
// looks at what the thread left, and all of it is there.
PORT_FUNC(sub_82476C20) {
  if (hod::replayjob::Packing(base)) {
    ctx.r3.u64 = 1;
    return;
  }
  __imp__sub_82476C20(ctx, base);
}
