#include "apu/sdl3/sdl3_audio_driver.h"

#include <algorithm>
#include <array>
#include <format>
#include <optional>
#include <span>
#include <string>
#include <utility>
#include <vector>

#include <SDL3/SDL.h>

#include <rex/apu/audio_driver.h>
#include <rex/logging/log_category.h>
#include <rex/platform.h>
#include <rex/platform/perf.h>
#include <rex/driver.h>
#include <rex/driver_context.h>
#include <rex/driver_registration.h>
#include <rex/setting.h>
#include <rex/settings_registry.h>

#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <mmdeviceapi.h>
#include <propsys.h>
#endif

namespace rex::apu::sdl3 {

namespace {

#ifdef _WIN32
/** COM on this thread for the length of a scope. */
struct ComScope {
  HRESULT result = CoInitializeEx(nullptr, COINIT_MULTITHREADED);
  bool Ok() const { return SUCCEEDED(result) || result == RPC_E_CHANGED_MODE; }
  ~ComScope() {
    if (SUCCEEDED(result)) {
      CoUninitialize();
    }
  }
};

std::string ToUTF8(const wchar_t* wide) {
  std::string text;
  const int n = WideCharToMultiByte(CP_UTF8, 0, wide, -1, nullptr, 0, nullptr, nullptr);
  if (n > 1) {
    text.resize(static_cast<size_t>(n));
    WideCharToMultiByte(CP_UTF8, 0, wide, -1, text.data(), n, nullptr, nullptr);
    text.resize(static_cast<size_t>(n - 1));
  }
  return text;
}

IMMDeviceEnumerator* CreateEnumerator() {
  IMMDeviceEnumerator* enumerator = nullptr;
  const HRESULT hr =
      CoCreateInstance(__uuidof(MMDeviceEnumerator), nullptr, CLSCTX_ALL,
                       __uuidof(IMMDeviceEnumerator), reinterpret_cast<void**>(&enumerator));
  return SUCCEEDED(hr) ? enumerator : nullptr;
}

// The friendly name of an endpoint, the one SDL's WASAPI backend lists it by.
std::string FriendlyName(IMMDevice* device) {
  // {a45c254e-df1c-4efd-8020-67d146a850e0}, 14: PKEY_Device_FriendlyName
  static const PROPERTYKEY kFriendlyName = {
      {0xa45c254e, 0xdf1c, 0x4efd, {0x80, 0x20, 0x67, 0xd1, 0x46, 0xa8, 0x50, 0xe0}}, 14};
  std::string name;
  IPropertyStore* store = nullptr;
  if (SUCCEEDED(device->OpenPropertyStore(STGM_READ, &store))) {
    PROPVARIANT value;
    PropVariantInit(&value);
    if (SUCCEEDED(store->GetValue(kFriendlyName, &value)) && value.vt == VT_LPWSTR &&
        value.pwszVal) {
      name = ToUTF8(value.pwszVal);
    }
    PropVariantClear(&value);
    store->Release();
  }
  return name;
}
#endif

/** SDL's devices for the switch. One Stream for every device opened. */
class SDLPlayback final : public IPlayback {
 public:
  std::optional<std::vector<Listed>> List() override {
#if REX_PLATFORM_ANDROID
    return std::vector<Listed>{};  // (the phone sends the sound where the player's headphones are)
#else
    int count = 0;
    SDL_AudioDeviceID* ids = SDL_GetAudioPlaybackDevices(&count);
    if (!ids) {
      return std::nullopt;
    }
    std::vector<Listed> listed;
    for (int i = 0; i < count; ++i) {
      if (const char* name = SDL_GetAudioDeviceName(ids[i])) {
        listed.push_back({ids[i], name});
      }
    }
    SDL_free(ids);
    return listed;
#endif
  }

  std::optional<std::vector<AudioDevice>> Endpoints() override {
#ifndef _WIN32
    return std::nullopt;
#else
    std::vector<AudioDevice> endpoints;
    const ComScope com;
    IMMDeviceEnumerator* enumerator = com.Ok() ? CreateEnumerator() : nullptr;
    if (!enumerator) {
      return endpoints;
    }
    IMMDeviceCollection* all = nullptr;
    if (SUCCEEDED(enumerator->EnumAudioEndpoints(eRender, DEVICE_STATE_ACTIVE, &all))) {
      UINT count = 0;
      all->GetCount(&count);
      for (UINT i = 0; i < count; ++i) {
        IMMDevice* device = nullptr;
        if (FAILED(all->Item(i, &device))) {
          continue;
        }
        LPWSTR id = nullptr;
        if (SUCCEEDED(device->GetId(&id))) {
          endpoints.push_back({ToUTF8(id), FriendlyName(device)});
          CoTaskMemFree(id);
        }
        device->Release();
      }
      all->Release();
    }
    enumerator->Release();
    return endpoints;
#endif
  }

  std::string NameOf(const std::string& id) override {
#ifdef _WIN32
    const ComScope com;
    IMMDeviceEnumerator* enumerator = com.Ok() ? CreateEnumerator() : nullptr;
    if (!enumerator) {
      return {};
    }
    std::string name;
    IMMDevice* device = nullptr;
    const std::wstring wide(id.begin(), id.end());  // (an id is ASCII; anything else is not found)
    if (SUCCEEDED(enumerator->GetDevice(wide.c_str(), &device))) {
      name = FriendlyName(device);
      device->Release();
    }
    enumerator->Release();
    return name.empty() && !id.starts_with("{") ? id : name;
#else
    return id;
#endif
  }

  Result<Opened> Open(u32 handle, u32 channels, AudioFill fill) override {
    const SDL_AudioDeviceID device = handle ? handle : SDL_AUDIO_DEVICE_DEFAULT_PLAYBACK;
    auto stream = std::make_unique<Stream>();
    stream->fill = std::move(fill);
    if (!stream->Open(device, channels)) {
      return Err<Opened>(ErrorCategory::kPlatform,
                         std::format("SDL_OpenAudioDeviceStream() failed: {}", SDL_GetError()));
    }
    SDL_AudioSpec spec = {};
    if (SDL_GetAudioDeviceFormat(SDL_GetAudioStreamDevice(stream->stream), &spec, nullptr) &&
        spec.channels <= 2 && channels > 2) {
      SDL_DestroyAudioStream(std::exchange(stream->stream, nullptr));
      if (!stream->Open(device, 2)) {
        return Err<Opened>(
            ErrorCategory::kPlatform,
            std::format("SDL_OpenAudioDeviceStream() stereo failed: {}", SDL_GetError()));
      }
    }
    if (!SDL_ResumeAudioStreamDevice(stream->stream)) {
      return Err<Opened>(ErrorCategory::kPlatform,
                         std::format("SDL_ResumeAudioStreamDevice() failed: {}", SDL_GetError()));
    }
    const u32 playing = stream->channels;
    return Opened{stream.release(), playing};
  }

  void Close(void* stream) override { delete static_cast<Stream*>(stream); }

  bool IsDead(void* stream) override {
    return SDL_GetAudioStreamDevice(static_cast<Stream*>(stream)->stream) == 0;
  }

 private:
  struct Stream {
    SDL_AudioStream* stream = nullptr;
    u32 channels = 0;
    AudioFill fill;
    std::vector<f32> scratch;

    ~Stream() {
      if (stream) {
        SDL_DestroyAudioStream(stream);
      }
    }

    bool Open(SDL_AudioDeviceID device, u32 count) {
      SDL_AudioSpec spec = {};
      spec.freq = static_cast<int>(kAudioSampleRate);
      spec.format = SDL_AUDIO_F32;
      spec.channels = static_cast<int>(count);
      channels = count;
      stream = SDL_OpenAudioDeviceStream(device, &spec, &OnPull, this);
      return stream != nullptr;
    }

    // Runs on SDL's audio thread when the stream needs more data.
    static void SDLCALL OnPull(void* userdata, SDL_AudioStream* stream, int additional_amount,
                               int) {
      Stream& self = *static_cast<Stream*>(userdata);
      const u32 samples = static_cast<u32>(std::max(additional_amount, 0)) / sizeof(f32);
      const u32 count = samples - samples % self.channels;
      if (count == 0) {
        return;
      }
      self.scratch.resize(count);
      self.fill(std::span<f32>(self.scratch.data(), count), self.channels);
      SDL_PutAudioStreamData(stream, self.scratch.data(), static_cast<int>(count * sizeof(f32)));
    }
  };
};

std::unique_ptr<IDriver> CreateDriver() {
  return std::make_unique<SDL3AudioDriver>();
}

constexpr std::array<DriverRegistration, 1> kDrivers = {
    DriverRegistration{DriverType::kAudio, "sdl3", {}, &CreateDriver}};

}  // namespace

SDL3AudioDriver::SDL3AudioDriver()
    : playback_(std::make_unique<SDLPlayback>()), switch_(*playback_) {}

std::string_view SDL3AudioDriver::GetName() const {
  return "sdl3";
}

Result<void> SDL3AudioDriver::Initialize(IDriverContext& context) {
  context_ = &context;
  Result<void> result = Ok();
  const Result<void> ran = context.RunOnUIThread([&result] {
    SDL_SetHint(SDL_HINT_AUDIO_CATEGORY, "playback");
#if REX_PLATFORM_ANDROID
    // Read once, by the first subsystem that starts: see SDL3UIDriver::Initialize.
    SDL_SetHint(SDL_HINT_ANDROID_BLOCK_ON_PAUSE, "0");
#endif
    if (!SDL_InitSubSystem(SDL_INIT_AUDIO)) {
      result = Err(ErrorCategory::kPlatform,
                   std::format("SDL_InitSubSystem(SDL_INIT_AUDIO) failed: {}", SDL_GetError()));
    }
  });
  if (!ran) {
    return ran;
  }
  return result;
}

void SDL3AudioDriver::Shutdown() {
  CloseDevice();
  if (context_) {
    if (const auto quit = context_->RunOnUIThread([] { SDL_QuitSubSystem(SDL_INIT_AUDIO); });
        !quit) {
      REXAPU_WARN("SDL audio was not stopped, {}", quit.error().message);
    }
    context_ = nullptr;
  }
}

std::string SDL3AudioDriver::GetWanted() const {
  if (context_) {
    if (auto found = context_->GetSettingsRegistry().Find("apu.output_device")) {
      return (*found)->GetText();
    }
  }
  return {};
}

Result<u32> SDL3AudioDriver::OpenDevice(u32 channels, AudioFill fill) {
  return switch_.Open(channels, std::move(fill), GetWanted(), OutputSwitch::Clock::now());
}

void SDL3AudioDriver::CloseDevice() {
  switch_.Close();
}

bool SDL3AudioDriver::IsDeviceLost() const {
  return switch_.IsLost();
}

bool SDL3AudioDriver::Follow(u32 channels, AudioOutput& output) {
  return switch_.Follow(channels, GetWanted(), OutputSwitch::Clock::now(), output);
}

Result<void> SDL3AudioProvider::Connect(IInterfaceFactory&) {
  rex::memory::SetTagName(rex::apu::kAPU, "APU");
  for (const char* name : {"audio_frame_latency_us", "buffer_queue_depth"}) {
    if (auto counter = rex::platform::RegisterCounter(name); !counter) {
      REXAPU_WARN("{}", counter.error().message);
    }
  }
  return Ok();
}

std::span<const DriverRegistration> SDL3AudioProvider::GetDrivers() const {
  return kDrivers;
}

}  // namespace rex::apu::sdl3

REX_DECLARE_MODULE(rex::apu::sdl3::SDL3AudioProvider)
