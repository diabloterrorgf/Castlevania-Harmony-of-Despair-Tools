#include "apu/sdl3/output_switch.h"

#include <algorithm>
#include <format>
#include <mutex>
#include <thread>
#include <utility>

#include <rex/logging/log_category.h>

namespace rex::apu::sdl3 {

namespace {

constexpr auto kFirstPull = std::chrono::seconds(2);
constexpr auto kFadeOut = std::chrono::milliseconds(150);
constexpr auto kLookAgain = std::chrono::seconds(1);

bool IsDefault(std::string_view wanted) {
  return wanted.empty() || wanted == "default";
}

bool SameId(std::string_view a, std::string_view b) {
  const auto low = [](char c) { return c >= 'A' && c <= 'Z' ? static_cast<char>(c + 32) : c; };
  return std::ranges::equal(a, b, {}, low, low);
}

}  // namespace

/** One open device. Its phase says what its fill gives; the mix is only ever asked by one voice. */
struct OutputSwitch::Voice {
  enum class Phase { kSilent, kFadeIn, kPlaying, kFadeOut, kDone };

  IPlayback* playback = nullptr;
  AudioFill* mix = nullptr;
  void* stream = nullptr;
  u32 handle = 0;
  u32 channels = 0;

  std::mutex mutex;
  Phase phase = Phase::kSilent;
  u32 faded = 0;
  bool pulled = false;

  ~Voice() {
    if (stream) {
      playback->Close(stream);
    }
  }

  void Set(Phase next) {
    std::lock_guard lock(mutex);
    phase = next;
    faded = 0;
  }

  template <typename Condition>
  bool Wait(Condition condition, std::chrono::milliseconds most) {
    const auto end = Clock::now() + most;
    for (;;) {
      {
        std::lock_guard lock(mutex);
        if (condition()) {
          return true;
        }
      }
      if (Clock::now() >= end) {
        return false;
      }
      std::this_thread::sleep_for(std::chrono::milliseconds(1));
    }
  }

  void Fill(std::span<f32> samples, u32 count) {
    std::lock_guard lock(mutex);
    pulled = true;
    const u32 frames = static_cast<u32>(samples.size() / count);
    switch (phase) {
      case Phase::kSilent:
      case Phase::kDone:
        std::ranges::fill(samples, 0.0f);
        return;
      case Phase::kPlaying:
        (*mix)(samples, count);
        return;
      case Phase::kFadeIn: {
        (*mix)(samples, count);
        const u32 n = std::min(frames, kFadeFrames - faded);
        Ramp(samples, count, n, faded, true);
        faded += n;
        if (faded >= kFadeFrames) {
          phase = Phase::kPlaying;
        }
        return;
      }
      case Phase::kFadeOut: {
        // Only what is still heard is taken from the mix: the rest is the next device's.
        const u32 n = std::min(frames, kFadeFrames - faded);
        (*mix)(samples.first(size_t{n} * count), count);
        Ramp(samples, count, n, faded, false);
        std::ranges::fill(samples.subspan(size_t{n} * count), 0.0f);
        faded += n;
        if (faded >= kFadeFrames) {
          phase = Phase::kDone;
        }
        return;
      }
    }
  }

  static void Ramp(std::span<f32> samples, u32 count, u32 frames, u32 from, bool up) {
    for (u32 i = 0; i < frames; ++i) {
      const f32 at = static_cast<f32>(from + i + 1) / static_cast<f32>(kFadeFrames);
      const f32 gain = up ? at : 1.0f - at;
      for (u32 c = 0; c < count; ++c) {
        samples[size_t{i} * count + c] *= gain;
      }
    }
  }
};

OutputSwitch::OutputSwitch(IPlayback& playback) : playback_(playback) {}

OutputSwitch::~OutputSwitch() {
  Close();
}

const OutputSwitch::Entry* OutputSwitch::Find(std::string_view wanted) const {
  for (const Entry& entry : entries_) {
    if (SameId(entry.device.id, wanted)) {
      return &entry;
    }
  }
  for (const Entry& entry : entries_) {
    if (entry.device.name == wanted) {
      return &entry;
    }
  }
  return nullptr;
}

bool OutputSwitch::IsListed(u32 handle) const {
  return std::ranges::find(handles_, handle) != handles_.end();
}

bool OutputSwitch::MayOpen(u32 handle, Clock::time_point now) const {
  const auto it = failed_.find(handle);
  return it == failed_.end() || now >= it->second;
}

void OutputSwitch::Refresh(Clock::time_point now) {
  auto listed = playback_.List();
  if (!listed) {
    return;
  }
  std::ranges::sort(*listed, {}, &IPlayback::Listed::handle);
  std::vector<u32> handles;
  for (const auto& one : *listed) {
    handles.push_back(one.handle);
  }
  const bool guessed = std::ranges::any_of(entries_, &Entry::guessed);
  if (have_list_ && handles == handles_ && !(guessed && now >= look_again_)) {
    return;
  }
  have_list_ = true;
  look_again_ = now + kLookAgain;
  std::erase_if(failed_, [&](const auto& one) {
    return one.first != 0 && std::ranges::find(handles, one.first) == handles.end();
  });

  // Which endpoint a listed device is: the library tells only names. Two devices may have the same
  // one, so a device keeps the endpoint it got, and new ones get the free endpoints of their name
  // in the order in which the library found them.
  const std::optional<std::vector<AudioDevice>> endpoints = playback_.Endpoints();
  std::vector<Entry> entries;
  for (const auto& one : *listed) {
    const auto old = std::ranges::find(entries_, one.handle, &Entry::handle);
    if (old != entries_.end() && !old->guessed) {
      entries.push_back(*old);
    } else {
      entries.push_back({one.handle, one.name, {}, true});
    }
  }
  for (Entry& entry : entries) {
    if (!entry.guessed) {
      continue;
    }
    if (!endpoints) {
      break;
    }
    for (const AudioDevice& endpoint : *endpoints) {
      const bool taken = std::ranges::any_of(entries, [&](const Entry& other) {
        return !other.guessed && SameId(other.device.id, endpoint.id);
      });
      if (!taken && endpoint.name == entry.listed) {
        entry.device.id = endpoint.id;
        entry.guessed = false;
        break;
      }
    }
  }
  // Names no two devices share: "Speakers", "Speakers (2)". With endpoints by id. Where the name is
  // the id, a device that was there before keeps its own, and a new one gets another.
  std::vector<std::string> used;
  const auto unlike = [&](const std::string& listed_name) {
    std::string name = listed_name;
    for (u32 n = 2; std::ranges::find(used, name) != used.end(); ++n) {
      name = std::format("{} ({})", listed_name, n);
    }
    used.push_back(name);
    return name;
  };
  if (endpoints) {
    std::ranges::stable_sort(entries, {}, [](const Entry& entry) { return entry.device.id; });
    for (Entry& entry : entries) {
      entry.device.name = unlike(entry.listed);
      if (entry.guessed) {
        entry.device.id = entry.device.name;  // (until its endpoint is found)
      }
    }
  } else {
    for (const Entry& entry : entries) {
      if (!entry.guessed) {
        used.push_back(entry.device.id);
      }
    }
    for (Entry& entry : entries) {
      if (entry.guessed) {
        entry.device.id = entry.device.name = unlike(entry.listed);
        entry.guessed = false;
      }
    }
  }
  for (const Entry& entry : entries) {
    names_[entry.device.id] = entry.device.name;
  }
  std::ranges::stable_sort(entries, {}, [](const Entry& entry) { return entry.device.name; });
  entries_ = std::move(entries);
  handles_ = std::move(handles);
}

void OutputSwitch::Want(std::string_view wanted) {
  if (wanted_ == wanted) {
    return;
  }
  wanted_ = wanted;
  failed_.clear();  // (the player asks again: tried at once)
}

u32 OutputSwitch::Target(Clock::time_point now) const {
  if (IsDefault(wanted_)) {
    return 0;
  }
  const Entry* entry = Find(wanted_);
  return entry && MayOpen(entry->handle, now) ? entry->handle : 0;
}

Result<std::unique_ptr<OutputSwitch::Voice>> OutputSwitch::Start(u32 handle, u32 channels,
                                                                 bool silent) {
  auto voice = std::make_unique<Voice>();
  voice->playback = &playback_;
  voice->mix = &fill_;
  voice->handle = handle;
  voice->phase = silent ? Voice::Phase::kSilent : Voice::Phase::kPlaying;
  Voice* raw = voice.get();
  auto opened = playback_.Open(handle, channels, [raw](std::span<f32> samples, u32 count) {
    raw->Fill(samples, count);
  });
  if (!opened) {
    return Err<std::unique_ptr<Voice>>(opened.error().category, opened.error().message);
  }
  voice->stream = opened->stream;
  voice->channels = opened->channels;
  return voice;
}

Result<u32> OutputSwitch::Open(u32 channels, AudioFill fill, std::string_view wanted,
                               Clock::time_point now) {
  Close();
  fill_ = std::move(fill);
  Want(wanted);
  Refresh(now);
  u32 handle = Target(now);
  auto voice = Start(handle, channels, false);
  std::string why;
  if (handle != 0 && !voice) {
    why = voice.error().message;
  } else if (handle != 0 && !(*voice)->Wait([&] { return (*voice)->pulled; }, kFirstPull)) {
    why = "it asks for no sound";
  }
  if (!why.empty()) {
    REXAPU_WARN("apu.output_device: the device could not be opened ({}); the default device plays",
                why);
    failed_[handle] = now + kRetry;
    voice = Start(0, channels, false);
  }
  if (!voice) {
    fill_ = nullptr;
    return Err<u32>(voice.error().category, voice.error().message);
  }
  voice_ = std::move(*voice);
  Tell();
  return voice_->channels;
}

void OutputSwitch::Close() {
  voice_.reset();
  fill_ = nullptr;
}

bool OutputSwitch::IsLost() {
  // A device opened by its own handle keeps its stream when it is unplugged and swallows the sound;
  // the library only leaves it out of the list. Follow goes over to the default one before this.
  return voice_ && (playback_.IsDead(voice_->stream) ||
                    (voice_->handle != 0 && have_list_ && !IsListed(voice_->handle)));
}

bool OutputSwitch::Change(u32 handle, u32 channels, Clock::time_point now) {
  // The new device runs, silent, before the old one stops: opening one takes a while, and the mix
  // goes on meanwhile.
  auto next = Start(handle, channels, true);
  std::string why;
  if (!next) {
    why = next.error().message;
  } else if (Voice& voice = **next; !voice.Wait([&] { return voice.pulled; }, kFirstPull)) {
    why = "it asks for no sound";
  }
  if (!why.empty()) {
    REXAPU_WARN("apu.output_device: the {} device could not be opened ({})",
                handle ? "chosen" : "default", why);
    failed_[handle] = now + kRetry;
    return false;
  }
  Voice& old = *voice_;
  old.Set(Voice::Phase::kFadeOut);
  old.Wait([&] { return old.phase == Voice::Phase::kDone; }, kFadeOut);
  old.Set(Voice::Phase::kDone);
  (*next)->Set(Voice::Phase::kFadeIn);
  voice_ = std::move(*next);
  Tell();
  return true;
}

void OutputSwitch::Tell() {
  std::string line;
  const Entry* entry = IsDefault(wanted_) ? nullptr : Find(wanted_);
  if (voice_->handle != 0 && entry) {
    line = std::format("apu.output_device: sound goes to \"{}\"", entry->device.name);
  } else if (IsDefault(wanted_)) {
    line = "apu.output_device: sound goes to the system's default device";
  } else if (entry) {
    line = std::format("apu.output_device {}: it did not open; the default device plays", wanted_);
  } else {
    line = std::format("apu.output_device {}: not there; the default device plays until it is back",
                       wanted_);
  }
  if (line == told_ || (told_.empty() && IsDefault(wanted_))) {
    return;
  }
  told_ = line;
  if (voice_->handle != 0 || IsDefault(wanted_)) {
    REXAPU_INFO("{}", line);
  } else {
    REXAPU_WARN("{}", line);
  }
}

AudioOutput OutputSwitch::Describe() {
  AudioOutput out;
  for (const Entry& entry : entries_) {
    out.devices.push_back(entry.device);
  }
  out.channels = voice_ ? voice_->channels : 0;
  if (IsDefault(wanted_)) {
    return out;
  }
  if (const Entry* entry = Find(wanted_)) {
    out.chosen = entry->device;
    out.state = voice_ && voice_->handle == entry->handle ? AudioOutput::State::kChosen
                                                          : AudioOutput::State::kFailed;
    return out;
  }
  out.state = AudioOutput::State::kMissing;
  out.chosen.id = wanted_;
  auto name = std::ranges::find_if(names_, [&](const auto& one) {
    return SameId(one.first, wanted_);
  });
  if (name == names_.end()) {
    name = names_.emplace(wanted_, playback_.NameOf(wanted_)).first;
  }
  out.chosen.name = name->second;
  return out;
}

bool OutputSwitch::Follow(u32 channels, std::string_view wanted, Clock::time_point now,
                          AudioOutput& output) {
  Want(wanted);
  Refresh(now);
  if (voice_) {
    u32 target = Target(now);
    if (target != voice_->handle && MayOpen(target, now) && !Change(target, channels, now) &&
        target != 0 && voice_->handle != 0) {
      // The chosen one did not open, and another chosen one plays, perhaps one that is gone.
      Change(0, channels, now);
    }
  }
  AudioOutput now_plays = Describe();
  if (output_given_ && now_plays == output_) {
    return false;
  }
  output_ = std::move(now_plays);
  output_given_ = true;
  output = output_;
  return true;
}

}  // namespace rex::apu::sdl3
