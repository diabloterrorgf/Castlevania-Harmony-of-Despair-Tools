// openhod: the player looks at another app, the game side (away.h): the end of every frame, the sound, the app's word.
#include "away_game.h"

#include <atomic>
#include <chrono>
#include <mutex>

#include <rex/apu/audio_system.h>
#include <rex/chrono.h>
#include <rex/hid/input_system.h>
#include <rex/kernel/guest_memory.h>
#include <rex/kernel/memory_view.h>
#include <rex/kernel/object/kernel_thread.h>
#include <rex/kernel/title_runtime.h>
#include <rex/logging/log_category.h>

#if defined(__ANDROID__)
#include <jni.h>
#endif

#include "../bus.h"
#include "../ports/loading_page.h"
#include "../test_keys.h"
#include "away.h"

namespace hod::away {
namespace {

// The save manager's "a job runs" byte (HoD Tools MOD_SAVE_DATA_DESIGN.md §8b.1): set with the job, cleared at its end.
constexpr uint32_t kSaveBusy = 0x82931EB8 + 0x1C;

std::atomic<uint32_t> g_saves{0};   // the jobs it has started

Door g_door;
Judge g_judge;            // (the game's main thread)
bool g_told_online = false;   // (the game's main thread) this time away is in the log already

std::mutex g_mu;          // (the next four; never held while the game waits)
rex::apu::IAudioSystem* g_audio = nullptr;
rex::kernel::TitleRuntime* g_title = nullptr;
rex::hid::IInputSystem* g_input = nullptr;
bool (*g_online)() = nullptr;

// What the player hears: nothing while they are away, whatever the game does.
void Sound() {
  std::lock_guard<std::mutex> lock(g_mu);
  if (g_audio) g_audio->SetSilenced(g_door.Away());
}

struct Game {
  rex::kernel::TitleRuntime& title;
  rex::apu::IAudioSystem& audio;
  rex::hid::IInputSystem& input;
  void PauseSound(bool paused) {
    if (paused) {   // (the motors keep their last speed until somebody gives another one, and the game won't now)
      for (rex::u32 user = 0; user < rex::hid::IInputSystem::kMaxUsers; ++user) {
        [[maybe_unused]] const auto stopped = input.SetVibration(user, {});
      }
    }
    title.SetAudioPaused(paused);
    audio.SetDeviceReleased(paused);
  }
  void HoldTime(bool held) { rex::Clock::HoldGuestTime(held); }
  bool Stopping() { return rex::kernel::KernelThread::IsStopPending(); }
};

bool Saving() {
  auto* memory = REX_GUEST_MEMORY();
  return memory && *memory->GetView().TranslateVirtual<const volatile uint8_t*>(kSaveBusy) != 0;
}

// The save manager starts a job.
bus::Result OnSaveJob(bus::HookCall&, void*) {
  g_saves.fetch_add(1, std::memory_order_relaxed);
  return bus::Result::kContinue;
}

// The game's main thread, once per frame on every screen, after everything else at this place (the API's calls).
bus::Result OnFrameEnd(bus::HookCall&, void*) {
  rex::kernel::TitleRuntime* title;
  rex::apu::IAudioSystem* audio;
  rex::hid::IInputSystem* input;
  bool (*online)();
  {
    std::lock_guard<std::mutex> lock(g_mu);
    title = g_title, audio = g_audio, input = g_input, online = g_online;
  }
  const bool away = g_door.Away();
  Frame frame;
  frame.loads = loadingpage::g_watch.loads.load(std::memory_order_relaxed);
  frame.saving = Saving();
  frame.saves = g_saves.load(std::memory_order_relaxed);
  if (away) frame.online = online && online();
  if (!away || !frame.online) g_told_online = false;
  if (away && frame.online && !g_told_online) {
    g_told_online = true;
    REXLOG_INFO("openhod: away: the player looks at another app: online, the game goes on without its sound");
  }
  if (!title || !g_judge.Hold(away, frame)) return bus::Result::kContinue;

  REXLOG_INFO("openhod: away: the player looks at another app: the game stands still");
  const auto since = std::chrono::steady_clock::now();
  const bool back = StandStill(g_door, Game{*title, *audio, *input});
  REXLOG_INFO("openhod: away: {} after {:.1f} s", back ? "the player is back, the game goes on" : "the game ends",
              std::chrono::duration<double>(std::chrono::steady_clock::now() - since).count());
  if (!back) rex::kernel::KernelThread::CheckStop();   // (ends this thread, bus.h)
  return bus::Result::kContinue;
}

}  // namespace

void Arm(bool title_update, rex::kernel::TitleRuntime& title, rex::apu::IAudioSystem& audio,
         rex::hid::IInputSystem& input, bool (*online)()) {
#if !defined(__ANDROID__)
  if (!TestKeysWanted()) return;
#endif
  if (!title_update) return;   // (the hook and the address are title update 2's)
  {
    std::lock_guard<std::mutex> lock(g_mu);
    g_audio = &audio, g_title = &title, g_input = &input, g_online = online;
  }
  Sound();
  static std::once_flag once;
  std::call_once(once, [] {
    bus::Subscribe(HookId::ApiFrameEnd, bus::RegisterOwner("away"), 1000, &OnFrameEnd);
    bus::Subscribe(HookId::SaveJob, bus::RegisterOwner("away save jobs"), 0, &OnSaveJob);
  });
}

void Disarm() {
  std::lock_guard<std::mutex> lock(g_mu);
  if (g_audio) g_audio->SetSilenced(false);
  g_audio = nullptr, g_title = nullptr, g_input = nullptr, g_online = nullptr;
}

void Set(bool away) {
  if (g_door.Set(away)) Sound();
}

}  // namespace hod::away

#if defined(__ANDROID__)
// HoD Tools' tools/recompfork/android/java/dev/openhod/app/GameActivity.java, on the app's own thread.
extern "C" JNIEXPORT void JNICALL Java_dev_openhod_app_GameActivity_nativeAway(JNIEnv*, jclass, jboolean away) {
  hod::away::Set(away != JNI_FALSE);
}
#endif
