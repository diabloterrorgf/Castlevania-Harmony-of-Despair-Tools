// A small app on the SDK, without any game code: shows that a window, the Vulkan presenter, sound, a pad and the app's
// own folder work inside a real Android app. android_app.py "check" reads its log lines (tag openhodtest) and pixels.
//
// The picture: the whole window in one colour, a new one each time Android gives the app a window; a white square in the
// middle that turns black while a pad button is held; a grey bar at the bottom that moves with the frames.

#include <cstdlib>
#include <android/log.h>
#include <SDL3/SDL_system.h>

#include <atomic>
#include <chrono>
#include <cmath>
#include <fstream>
#include <numbers>
#include <optional>
#include <thread>
#include <vector>

#include <rex/app/app.h>
#include <rex/apu/audio_system.h>
#include <rex/hid/input_system.h>
#include <rex/platform/file.h>
#include <rex/ui/overlay_layer.h>
#include <rex/ui/ui_system.h>

#define LOG(...) __android_log_print(ANDROID_LOG_INFO, "openhodtest", __VA_ARGS__)

namespace {

// RGBA8, red in the low byte. android_app.py knows these too.
constexpr rex::u32 kColors[] = {0xFF2050E0, 0xFF30B040, 0xFFC06020, 0xFFA030A0};

constexpr rex::u16 kButtonB = 0x2000;

/** A quiet 440 Hz tone, kept four frames ahead of what was played. */
class Tone {
 public:
  bool Start(rex::apu::IAudioSystem& audio) {
    audio_ = &audio;
    auto stream = audio.OpenStream([this] { ++played_; });
    if (!stream) {
      LOG("sound failed: %s", stream.error().GetDescription().c_str());
      return false;
    }
    stream_ = *stream;
    thread_ = std::jthread([this](const std::stop_token& stop) { Run(stop); });
    return true;
  }

  void Stop() {
    if (stream_) {
      thread_ = {};
      audio_->CloseStream(*stream_);
      stream_.reset();
    }
  }

  rex::u64 GetPlayed() const { return played_; }

 private:
  void Run(const std::stop_token& stop) {
    rex::u64 submitted = 0;
    rex::u64 sample = 0;
    std::vector<rex::f32> frame(rex::apu::kAudioFrameSamples);
    while (!stop.stop_requested()) {
      if (submitted >= played_ + 4) {
        std::this_thread::sleep_for(std::chrono::milliseconds(1));
        continue;
      }
      // Guest frames hold one channel after the other.
      for (rex::u32 i = 0; i < rex::apu::kAudioChannelSamples; ++i, ++sample) {
        const double at = static_cast<double>(sample % rex::apu::kAudioSampleRate) / rex::apu::kAudioSampleRate;
        const auto value = static_cast<rex::f32>(0.1 * std::sin(2.0 * std::numbers::pi * 440.0 * at));
        frame[i] = value;
        frame[rex::apu::kAudioChannelSamples + i] = value;
      }
      if (audio_->Submit(*stream_, rex::apu::AudioFrame(frame))) {
        ++submitted;
      } else {
        std::this_thread::sleep_for(std::chrono::milliseconds(5));
      }
    }
  }

  rex::apu::IAudioSystem* audio_ = nullptr;
  std::optional<rex::apu::AudioStreamID> stream_;
  std::atomic<rex::u64> played_{0};
  std::jthread thread_;
};

class TestApp : public rex::app::App {
 public:
  TestApp() : App("openhodtest") {}

 protected:
  rex::AppSysRequirements GetRequirements() const override {
    rex::AppSysRequirements needs;
    needs.graphics_family = rex::GraphicsFamily::kXenos;
    needs.audio = true;
    needs.input = true;
    needs.ui = true;
    return needs;
  }

  rex::Result<void> OnInit() override {
    LOG("folders: program %s, libraries %s, user %s, settings %s, log %s",
        rex::platform::GetExecutablePath().c_str(), rex::platform::GetLibraryFolder().c_str(),
        rex::platform::GetUserFolder().c_str(), rex::platform::GetUserConfigFolder("openhodtest").c_str(),
        log_root.Get().c_str());
    CountStarts();
    GetUI().SetLayerProvider([this](rex::ui::LayerFrame& frame) { Draw(frame); });
    tone_.Start(GetAudio());
    return rex::Ok();
  }

  void OnRun() override {
    auto next = std::chrono::steady_clock::now();
    while (RunFrame()) {
      LookAtWindow();
      ReadPad();
      if (const auto now = std::chrono::steady_clock::now(); now >= next) {
        next = now + std::chrono::seconds(1);
        const rex::apu::AudioStats sound = GetAudio().GetStats();
        LOG("state: shown=%d windows=%d frames=%llu size=%ux%u played=%llu underruns=%llu pad=%d buttons=%04x seen=%04x lx=%d",
            window_ != nullptr, windows_, static_cast<unsigned long long>(frames_), width_, height_,
            static_cast<unsigned long long>(tone_.GetPlayed()), static_cast<unsigned long long>(sound.underruns),
            has_pad_, pad_.buttons, seen_, pad_.thumb_lx);
      }
    }
  }

  void OnShutdown() override {
    GetUI().SetLayerProvider(nullptr);
    tone_.Stop();
    LOG("shutdown");
  }

  void ReportError(std::string_view message) override {
    App::ReportError(message);
    LOG("error: %.*s", static_cast<int>(message.size()), message.data());
  }

 private:
  /** A file of our own that lasts from one start to the next, as a save does. */
  void CountStarts() {
    const auto path = rex::platform::GetUserFolder() / "starts.txt";
    int starts = 0;
    std::ifstream(path) >> starts;
    std::ofstream out(path, std::ios::trunc);
    out << ++starts << '\n';
    out.close();
    LOG("starts: %d, written %d", starts, static_cast<int>(out.good()));
  }

  void LookAtWindow() {
    const auto native = GetUI().GetNativeWindow();
    void* const now = native ? native->window : nullptr;
    if (now == window_) {
      return;
    }
    window_ = now;
    windows_ += now != nullptr;
    LOG("window %s, %d so far", now ? "there" : "gone", windows_);
  }

  void ReadPad() {
    const auto reading = GetInput().GetState(0);
    has_pad_ = reading.has_value();
    pad_ = reading ? reading->state : rex::hid::PadState{};
    if ((pad_.buttons & ~last_buttons_ & kButtonB) != 0) {
      GetUI().PostNotice("A notice of the SDK", 8.0);
      LOG("notice shown");
    }
    last_buttons_ = pad_.buttons;
    seen_ |= pad_.buttons;
  }

  void Draw(rex::ui::LayerFrame& frame) {
    ++frames_;
    width_ = frame.window_width;
    height_ = frame.window_height;
    const auto w = static_cast<rex::f32>(width_);
    const auto h = static_cast<rex::f32>(height_);
    frame.AddRect(0, 0, w, h, kColors[static_cast<size_t>(windows_ > 0 ? windows_ - 1 : 0) % std::size(kColors)]);
    const rex::f32 side = h / 4;
    frame.AddRect((w - side) / 2, (h - side) / 2, (w + side) / 2, (h + side) / 2,
                  pad_.buttons ? 0xFF000000 : 0xFFFFFFFF);
    const rex::f32 at = static_cast<rex::f32>(frames_ % 120) / 120 * w;
    frame.AddRect(at, h * 0.9f, at + w / 20, h * 0.95f, 0xFF808080);
  }

  Tone tone_;
  // All on the UI thread, where the layer is drawn too.
  void* window_ = nullptr;
  int windows_ = 0;
  rex::u64 frames_ = 0;
  rex::u32 width_ = 0;
  rex::u32 height_ = 0;
  bool has_pad_ = false;
  rex::hid::PadState pad_;
  rex::u16 last_buttons_ = 0;
  unsigned seen_ = 0;
};

int RunTestApp(int argc, char** argv) {
  const char* folder = SDL_GetAndroidInternalStoragePath();
  if (folder == nullptr) {
    LOG("no folder: %s", SDL_GetError());
    return 1;
  }
  if (auto set = rex::platform::SetAppFolder(folder, "openhodtest"); !set) {
    LOG("folder failed: %s", set.error().GetDescription().c_str());
    return 1;
  }
  TestApp app;
  if (auto started = app.Init(rex::CLIArgList::Parse(argc, argv)); started) {
    app.Run();
  } else {
    LOG("start failed: %s", started.error().GetDescription().c_str());
  }
  return app.Shutdown();
}

}  // namespace

/** SDL's Java side calls this one on a thread of its own. */
extern "C" __attribute__((visibility("default"))) int SDL_main(int argc, char** argv) {
  // What the Mod Loader prepared, as the game's own code would see it (GameActivity.java).
  for (const char* name : {"HOD_BEHAVIOUR", "HOD_FEATURE_DATA"}) {
    const char* value = std::getenv(name);
    LOG("start value %s=%s", name, value ? value : "(none)");
  }
  const int code = rex::app::detail::RunGuarded([&] { return RunTestApp(argc, argv); });
  LOG("ended with %d", code);
  return code;
}
