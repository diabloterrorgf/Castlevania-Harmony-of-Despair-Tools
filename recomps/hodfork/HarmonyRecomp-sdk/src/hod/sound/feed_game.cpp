// openhod: the sound feed in the game (feed.h): the wrappers of the render callback, of the sound thread's entry and of
// the two functions that hold its lock, and the stage's log lines. They only call the original until Arm. Not in the tests' build. The addresses are title update 2's, as the hooks of hooks.toml.
#include "feed.h"

#include <atomic>
#include <chrono>
#include <cstdlib>
#include <cstring>
#include <mutex>

#include <rex/apu/audio_system.h>
#include <rex/logging/logger.h>

#include "../bus.h"
#include "../platform/threadpriority.h"
#include "harmonyrecomp_funcs.h"

namespace hod::sound {
namespace {

std::atomic<rex::apu::IAudioSystem*> g_audio{nullptr};
std::atomic<bool> g_armed{false};
std::mutex g_mu;
FeedWatch g_watch;

int64_t NowUs() {
  return std::chrono::duration_cast<std::chrono::microseconds>(std::chrono::steady_clock::now().time_since_epoch()).count();
}

uint64_t Underruns() {
  rex::apu::IAudioSystem* a = g_audio.load(std::memory_order_acquire);
  return a ? a->GetStats().underruns : 0;
}

bool Raised() {
  static const bool on = [] {
    const char* v = std::getenv("HOD_SOUND_PRIORITY");
    return !(v && std::strcmp(v, "0") == 0);
  }();
  return on;
}

bus::Result OnStageEnter(bus::HookCall&, void*) {
  const uint64_t n = Underruns();
  std::string line;
  {
    std::lock_guard lock(g_mu);
    if (g_watch.Empty(n)) line = g_watch.Take("before the stage", n, NowUs());
    else g_watch.Start(n, NowUs());
  }
  if (!line.empty()) REXLOG_INFO("openhod: {}", line);
  return bus::Result::kContinue;
}

bus::Result OnStageUpdate(bus::HookCall&, void*) {
  const int64_t now = NowUs();
  std::string line;
  {
    std::lock_guard lock(g_mu);
    if (!g_watch.Due(now)) return bus::Result::kContinue;
  }
  const uint64_t n = Underruns();
  {
    std::lock_guard lock(g_mu);
    line = g_watch.Take("in the stage", n, now);
  }
  REXLOG_INFO("openhod: {}", line);
  return bus::Result::kContinue;
}

bus::Result OnStageLeave(bus::HookCall&, void*) {
  const uint64_t n = Underruns();
  std::string line;
  {
    std::lock_guard lock(g_mu);
    line = g_watch.Take("up to the stage's end", n, NowUs());
  }
  REXLOG_INFO("openhod: {}", line);
  return bus::Result::kContinue;
}

// The calling thread feeds the sound: it comes before ordinary threads. Once per thread.
void RaiseFeeder(const char* who) {
  thread_local bool done = false;
  if (done) return;
  done = true;
  if (!Raised()) {
    REXLOG_INFO("openhod: sound: {} stays at priority {} (HOD_SOUND_PRIORITY=0)", who, openhod::ThisThreadPriority());
    return;
  }
  const bool ok = openhod::RaiseThisThreadForSound();
  REXLOG_INFO("openhod: sound: {} runs at priority {}{}", who, openhod::ThisThreadPriority(), ok ? "" : " (the system refused a higher one)");
}

void FrameMade(int64_t begin_us) {
  const int64_t end = NowUs();
  std::lock_guard lock(g_mu);
  g_watch.OnFrame(begin_us, end);
}

bool Armed() { return g_armed.load(std::memory_order_acquire); }

}  // namespace

void Arm(rex::apu::IAudioSystem* audio, bool title_update) {
  static std::once_flag once;
  g_audio.store(audio, std::memory_order_release);
  if (!title_update) return;   // (the stage hooks are title update 2's)
  std::call_once(once, [] {
    {
      std::lock_guard lock(g_mu);
      g_watch.Start(Underruns(), NowUs());
    }
    bus::Owner* owner = bus::RegisterOwner("sound");
    bus::Subscribe(HookId::StageEnter, owner, 20, &OnStageEnter);
    bus::Subscribe(HookId::StageUpdate, owner, 20, &OnStageUpdate);
    bus::Subscribe(HookId::StageLeave, owner, 20, &OnStageLeave);
    g_armed.store(true, std::memory_order_release);
  });
}

}  // namespace hod::sound

// the render callback, on the SDK's Audio Worker: r3 = the sound device object; one frame a call
REX_EXTERN(__imp__sub_8267DF08);
REX_HOOK_RAW(sub_8267DF08) {
  if (!hod::sound::Armed()) return __imp__sub_8267DF08(ctx, base);
  hod::sound::RaiseFeeder("the SDK's audio worker");
  const int64_t begin = hod::sound::NowUs();
  __imp__sub_8267DF08(ctx, base);
  hod::sound::FrameMade(begin);
}

// the entry of the game's sound thread (made by sub_8267B2C8, the only user of its address): it makes the frames
REX_EXTERN(__imp__sub_8267AAA8);
REX_HOOK_RAW(sub_8267AAA8) {
  if (hod::sound::Armed()) hod::sound::RaiseFeeder("the game's sound thread");
  __imp__sub_8267AAA8(ctx, base);
}

// what other threads do under the sound's processing lock: the end of a voice (r3 = the voice; XACT's worker calls it
// for each finished sound) and the work queued for the sound thread (r3 = the engine)
#define HOD_SOUND_LOCK_HOLDER(addr)                                                                       \
  REX_EXTERN(__imp__sub_##addr);                                                                          \
  REX_HOOK_RAW(sub_##addr) {                                                                              \
    const openhod::SoundPriorityScope raised(hod::sound::Armed() && hod::sound::Raised());                \
    __imp__sub_##addr(ctx, base);                                                                         \
  }
HOD_SOUND_LOCK_HOLDER(826700F8)
HOD_SOUND_LOCK_HOLDER(8265E958)
