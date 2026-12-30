#include "hid/input_system.h"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdlib>
#include <utility>

#include <rex/chrono.h>
#include <rex/input_keys.h>
#include <rex/logging/log_category.h>
#include <rex/hid/input_driver.h>
#include <rex/hid/pad.h>
#include <rex/utility.h>

#include "hid/binding_set.h"
#include "hid/input_internal.h"
#include "hid/key_capture.h"

namespace rex::hid {

using detail::Device;
using detail::DeviceKey;

namespace {

/** A tap latched for the title is dropped when the title has not read for longer than this. */
constexpr auto kTitleTapMaxAge = std::chrono::milliseconds(250);

Error NotFound(const char* what) {
  return Error(ErrorCategory::kNotFound, what);
}

u32 ButtonBit(MouseButton button) {
  return 1u << static_cast<u32>(button);
}

struct Listener {
  MoveOnlyFunction<void(u32, bool)> fn;
  std::recursive_mutex call;
  bool alive = true;
};

struct ListenerList {
  std::mutex mutex;
  std::vector<std::shared_ptr<Listener>> list;
};

struct ConnectionEvent {
  u32 user;
  bool connected;
};

}  // namespace

struct InputSystem::State {
  explicit State(InputSystem& system)
      : owner(system),
        listeners(std::make_shared<ListenerList>()),
        bindings(detail::kKeyBindDescs, "hid"),
        keyboard_mouse(
            std::make_unique<detail::KeyboardMousePad>(system.GetSettings(), bindings, focused)) {}

  InputSystem& owner;
  std::mutex mutex;
  std::shared_ptr<ListenerList> listeners;

  hid::BindingSet bindings;
  std::unique_ptr<detail::KeyboardMousePad> keyboard_mouse;
  detail::IdlePad idle;
  std::vector<rex::hid::IInputDriver*> sources;
  u32 keyboard_mouse_source = 0;
  u32 idle_source = 0;
  bool started = false;

  std::vector<u64> revisions;
  bool stale = true;
  std::vector<detail::Device> devices;
  std::array<std::vector<detail::DeviceKey>, detail::kMaxUsers> users;
  detail::ActiveDeviceTracker active;
  std::array<detail::KeystrokeSynth, detail::kMaxUsers> synth;
  std::array<bool, detail::kMaxUsers> connected{};
  std::array<u16, detail::kMaxUsers> consumed{};
  std::array<u16, detail::kMaxUsers> presses{};
  // Title read path (GetTitleState): buttons that went down since the title's last read, the
  // buttons that read reported, presses held back one read (a release came first), and its own
  // packet counter and last result.
  std::array<u16, detail::kMaxUsers> title_edges{};
  std::array<u16, detail::kMaxUsers> title_reported{};
  std::array<u16, detail::kMaxUsers> title_deferred{};
  std::array<rex::hid::PadState, detail::kMaxUsers> title_extremes{};
  // Button remapping (SetPadFilter, HoD fork, HarmonyRecomp SDK change 17).
  rex::hid::IInputSystem::PadFilter pad_filter;
  // A filter told which call of a read it sees, for every source (SetPadPassFilter, HoD fork).
  rex::hid::IInputSystem::PadPassFilter pass_filter;
  std::array<u32, detail::kMaxUsers> title_packet{};
  std::array<rex::hid::PadState, detail::kMaxUsers> title_last{};
  std::array<u64, detail::kMaxUsers> title_signature{};
  std::array<std::chrono::steady_clock::time_point, detail::kMaxUsers> title_read_at{};
  std::array<u32, detail::kMaxUsers> packet{};
  std::array<rex::hid::PadState, detail::kMaxUsers> last_state{};
  std::array<u64, detail::kMaxUsers> last_signature{};
  std::atomic<i32> ui_blocks{0};

  std::atomic<bool> focused{true};
  std::atomic<bool> captured{true};
  std::array<std::atomic<u64>, 4> keys{};
  std::atomic<u32> buttons{0};
  std::atomic<f32> x{0.0f};
  std::atomic<f32> y{0.0f};
  std::atomic<u32> width{0};
  std::atomic<u32> height{0};
  std::atomic<bool> has_position{false};
  std::atomic<bool> moved{false};
  std::atomic<f32> motion_dx{0.0f};
  std::atomic<f32> motion_dy{0.0f};
  std::atomic<i32> wheel_accum{0};
  std::atomic<f32> wheel_remainder{0.0f};
  std::atomic<i32> wheel_taken{0};
  std::atomic<PointerMode> requested_mode{PointerMode::kFree};
  std::mutex pointer_mutex;
  MoveOnlyFunction<void()> pointer_listener;
  u64 pointer_serial = 0;

  void NotifyPointerListener() {
    std::lock_guard lock(pointer_mutex);
    if (pointer_listener) {
      pointer_listener();
    }
  }

  bool IsActive() const {
    return focused.load(std::memory_order_relaxed) && captured.load(std::memory_order_relaxed);
  }

  void RefreshDevicesLocked(std::vector<ConnectionEvent>& events);
  const detail::Device* FindDeviceLocked(const detail::DeviceKey& key) const;
  bool ChooseDeviceLocked(u32 user, detail::DeviceKey& out) const;
  Result<rex::hid::PadState> ReadRawLocked(u32 user);
  Result<InputSystem::PadReading> ReadUserLocked(u32 user);
  Result<InputSystem::PadReading> ReadTitleLocked(u32 user);
  void UpdateConnectionsLocked(std::vector<ConnectionEvent>& events);
  void Fire(const std::vector<ConnectionEvent>& events) const;
};

const detail::Device* InputSystem::State::FindDeviceLocked(const detail::DeviceKey& key) const {
  for (const detail::Device& device : devices) {
    if (device.key == key) {
      return &device;
    }
  }
  return nullptr;
}

void InputSystem::State::RefreshDevicesLocked(std::vector<ConnectionEvent>& events) {
  bool current = !stale && revisions.size() == sources.size();
  for (size_t i = 0; current && i < sources.size(); ++i) {
    current = revisions[i] == sources[i]->GetDeviceRevision();
  }
  if (current) {
    return;
  }
  revisions.resize(sources.size());
  for (size_t i = 0; i < sources.size(); ++i) {
    revisions[i] = sources[i]->GetDeviceRevision();
  }
  stale = false;

  std::vector<detail::Device> seen;
  std::vector<rex::hid::PadDevice> enumerated;
  for (u32 source = 0; source < sources.size(); ++source) {
    const bool is_keyboard_mouse = source == keyboard_mouse_source;
    const bool is_idle = source == idle_source;
    const bool synthetic = is_keyboard_mouse || is_idle;
    enumerated.clear();
    sources[source]->EnumerateDevices(enumerated);
    for (rex::hid::PadDevice& pad : enumerated) {
      if (!synthetic && std::ranges::any_of(seen, [&](const detail::Device& kept) {
            return !kept.synthetic && detail::IsSamePad(kept.pad.identity, pad.identity);
          })) {
        continue;
      }
      detail::Device device;
      device.key = {source, pad.id};
      device.synthetic = synthetic;
      device.counts =
          is_idle ? false : (is_keyboard_mouse ? !keyboard_mouse->IsPassthrough() : true);
      device.pad = std::move(pad);
      seen.push_back(std::move(device));
    }
  }

  detail::AssignOrdinals(devices, seen);
  for (detail::Device& device : seen) {
    if (const detail::Device* old = FindDeviceLocked(device.key)) {
      device.seen_buttons = old->seen_buttons;
    }
  }
  for (const detail::Device& old : devices) {
    if (std::ranges::none_of(seen,
                             [&](const detail::Device& device) { return device.key == old.key; })) {
      active.Forget(old.key);
    }
  }
  devices = std::move(seen);
  users = detail::AssignUsers(devices, owner.GetSettings().shared_pads.Get(),
                              owner.GetSettings().only_pad.Get());
  UpdateConnectionsLocked(events);
}

void InputSystem::State::UpdateConnectionsLocked(std::vector<ConnectionEvent>& events) {
  for (u32 user = 0; user < detail::kMaxUsers; ++user) {
    bool now = false;
    for (const detail::DeviceKey& key : users[user]) {
      const detail::Device* device = FindDeviceLocked(key);
      now = now || (device != nullptr && device->counts);
    }
    if (now == connected[user]) {
      continue;
    }
    connected[user] = now;
    if (now) {
      REXHID_INFO("New controller connected to user {}.", user);
    } else {
      REXHID_INFO("Controller disconnected from user {}.", user);
      consumed[user] = 0;
      presses[user] = 0;
      title_edges[user] = 0;
      title_reported[user] = 0;
      title_deferred[user] = 0;
      title_extremes[user] = {};
      title_last[user] = {};
    }
    events.push_back({user, now});
  }
}

bool InputSystem::State::ChooseDeviceLocked(u32 user, detail::DeviceKey& out) const {
  if (user >= detail::kMaxUsers || users[user].empty()) {
    return false;
  }
  detail::DeviceKey chosen;
  if (active.GetActive(user, chosen) &&
      std::ranges::find(users[user], chosen) != users[user].end()) {
    out = chosen;
    return true;
  }
  out = users[user].front();
  return true;
}

Result<rex::hid::PadState> InputSystem::State::ReadRawLocked(u32 user) {
  if (user >= detail::kMaxUsers || users[user].empty()) {
    return std::unexpected(NotFound("no pad is assigned to the user"));
  }
  rex::hid::PadState merged;
  bool any = false;
  for (const detail::DeviceKey& key : users[user]) {
    auto state = sources[key.source]->GetDeviceState(key.id);
    if (!state) {
      continue;
    }
    const bool neutral = key.source == keyboard_mouse_source
                             ? !IsActive()
                             : !focused.load(std::memory_order_relaxed) &&
                                   !owner.GetSettings().background_input.Get();
    if (neutral) {
      *state = rex::hid::PadState{};
    }
    const bool from_keyboard = key.source == keyboard_mouse_source;
    const bool filtered = pad_filter && !from_keyboard;
    // The pass filter (HoD fork): after the pad filter, every source, told which call it sees.
    const auto pass = [&](rex::hid::IInputSystem::PadFilterPass kind, rex::hid::PadState& s) {
      if (pass_filter) {
        pass_filter({user, kind, from_keyboard, (u64{key.source} << 56) ^ key.id.value}, s);
      }
    };
    if (filtered) {
      pad_filter(user, *state);
    }
    pass(rex::hid::IInputSystem::PadFilterPass::kState, *state);
    active.Observe(user, key, *state);
    u16 pressed = sources[key.source]->TakeDevicePresses(key.id);
    // A remapped tap that crosses between buttons and triggers (HoD fork P5): a button tap that
    // stands in for a trigger reads as a trigger flick, below.
    rex::hid::PadState remapped_flick;
    bool has_remapped_flick = false;
    if ((filtered || pass_filter) && pressed != 0) {
      rex::hid::PadState presses_only;
      presses_only.buttons = pressed;
      if (filtered) {
        pad_filter(user, presses_only);
      }
      pass(rex::hid::IInputSystem::PadFilterPass::kPresses, presses_only);
      pressed = presses_only.buttons;
      if (filtered && (presses_only.left_trigger != 0 || presses_only.right_trigger != 0)) {
        remapped_flick.left_trigger = presses_only.left_trigger;
        remapped_flick.right_trigger = presses_only.right_trigger;
        has_remapped_flick = true;
      }
    }
    u16 previous_buttons = 0;
    for (detail::Device& device : devices) {
      if (device.key == key) {
        previous_buttons = device.seen_buttons;
        pressed |= static_cast<u16>(state->buttons & ~device.seen_buttons);
        device.seen_buttons = state->buttons;
        break;
      }
    }
    rex::hid::PadState extremes;
    bool has_extremes = sources[key.source]->TakeDeviceExtremes(key.id, extremes);
    if (has_extremes && (filtered || pass_filter)) {
      // Extremes are analog only; a trigger flick that stands in for a button is a press. Only a
      // pull that neither the last read nor this one sees held: the extremes include held samples,
      // and a held or just released trigger is a level the state edges above already report.
      extremes.buttons = 0;
      if (filtered) {
        pad_filter(user, extremes);
      }
      pass(rex::hid::IInputSystem::PadFilterPass::kExtremes, extremes);
      if (filtered) {
        pressed |= static_cast<u16>(extremes.buttons & ~previous_buttons & ~state->buttons);
      }
      extremes.buttons = 0;
    }
    if (has_remapped_flick) {
      if (has_extremes) {
        rex::hid::AccumulateExtremes(extremes, remapped_flick);
      } else {
        extremes = remapped_flick;
        has_extremes = true;
      }
    }
    if (ui_blocks.load() == 0 && !neutral) {
      presses[user] |= pressed;
      title_edges[user] |= pressed;
      if (has_extremes) {
        rex::hid::AccumulateExtremes(title_extremes[user], extremes);
      }
    }
    if (!any) {
      merged = *state;
      any = true;
    } else {
      detail::MergeInto(merged, *state);
    }
  }
  if (!any) {
    return std::unexpected(NotFound("no device answers for the user"));
  }
  if (!owner.GetSettings().guide_button.Get()) {
    merged.buttons = static_cast<u16>(merged.buttons & ~rex::hid::kPadGuide);
  }
  detail::ApplyDeadzones(merged, owner.GetSettings().left_stick_deadzone.Get(),
                         owner.GetSettings().right_stick_deadzone.Get());
  return merged;
}

Result<InputSystem::PadReading> InputSystem::State::ReadUserLocked(u32 user) {
  auto raw = ReadRawLocked(user);
  if (!raw) {
    return std::unexpected(raw.error());
  }
  rex::hid::PadState state = *raw;
  if (ui_blocks.load() > 0) {
    state = {};
  } else if (consumed[user] != 0) {
    consumed[user] &= state.buttons;
    state.buttons = static_cast<u16>(state.buttons & ~consumed[user]);
  }
  u64 signature = 0xCBF29CE484222325ull;
  for (const detail::DeviceKey& key : users[user]) {
    signature =
        (signature ^ ((static_cast<u64>(key.source) << 32) ^ key.id.value)) * 0x100000001B3ull;
  }
  const rex::hid::PadState& before = last_state[user];
  const bool same = before.buttons == state.buttons && before.left_trigger == state.left_trigger &&
                    before.right_trigger == state.right_trigger &&
                    before.thumb_lx == state.thumb_lx && before.thumb_ly == state.thumb_ly &&
                    before.thumb_rx == state.thumb_rx && before.thumb_ry == state.thumb_ry;
  if (!same || last_signature[user] != signature) {
    ++packet[user];
    last_state[user] = state;
    last_signature[user] = signature;
  }
  return InputSystem::PadReading{packet[user], state};
}

Result<InputSystem::PadReading> InputSystem::State::ReadTitleLocked(u32 user) {
  auto reading = ReadUserLocked(user);
  if (!reading) {
    return reading;
  }
  rex::hid::PadState state = reading->state;
  u16 edges = std::exchange(title_edges[user], u16{0});
  u16 deferred = std::exchange(title_deferred[user], u16{0});
  rex::hid::PadState flick = std::exchange(title_extremes[user], rex::hid::PadState{});
  bool use_flick = true;
  const auto now = std::chrono::steady_clock::now();
  if (now - std::exchange(title_read_at[user], now) > kTitleTapMaxAge) {
    // The title did not read for a while (a loading screen): a tap from back then is stale.
    edges = static_cast<u16>(edges & state.buttons);
    deferred = 0;
    use_flick = false;
  }
  if (ui_blocks.load() > 0) {
    // ReadUserLocked made the state neutral; the presses made meanwhile belong to the UI.
    edges = 0;
    deferred = 0;
    use_flick = false;
  } else {
    // Buttons the UI consumed stay hidden until released, presses included.
    edges = static_cast<u16>(edges & ~consumed[user]);
    deferred = static_cast<u16>(deferred & ~consumed[user]);
    if (!owner.GetSettings().guide_button.Get()) {
      edges = static_cast<u16>(edges & ~rex::hid::kPadGuide);
      deferred = static_cast<u16>(deferred & ~rex::hid::kPadGuide);
    }
  }
  // Latest levels, plus every press since the last read: a tap that started and ended between two
  // reads shows for this read, and two directions pressed together briefly read as a diagonal.
  u16 title_buttons = static_cast<u16>(state.buttons | edges | deferred);
  // A button the last read reported held has a new press only if it was released in between: show
  // the release now and hold the press for the next read, so a fast double tap reads as two.
  const u16 repress = static_cast<u16>(edges & title_reported[user] & ~deferred);
  title_buttons = static_cast<u16>(title_buttons & ~repress);
  title_deferred[user] = repress;
  state.buttons = title_buttons;
  title_reported[user] = title_buttons;
  if (use_flick) {
    // A stick or trigger that is back inside the XInput deadzone or threshold now, but left it
    // since the last read, reads as its most extreme sample for this read: a flick is not lost.
    // Only when the last read reported it inside too: a release of a held stick is not a flick,
    // and must not read held for one more frame.
    const rex::hid::PadState& last = title_last[user];
    detail::ApplyDeadzones(flick, owner.GetSettings().left_stick_deadzone.Get(),
                           owner.GetSettings().right_stick_deadzone.Get());
    const auto inside = [](i16 x, i16 y) {
      return std::abs(int{x}) < detail::kThumbDeadzone && std::abs(int{y}) < detail::kThumbDeadzone;
    };
    if (inside(last.thumb_lx, last.thumb_ly) && inside(state.thumb_lx, state.thumb_ly) &&
        !inside(flick.thumb_lx, flick.thumb_ly)) {
      state.thumb_lx = flick.thumb_lx;
      state.thumb_ly = flick.thumb_ly;
    }
    if (inside(last.thumb_rx, last.thumb_ry) && inside(state.thumb_rx, state.thumb_ry) &&
        !inside(flick.thumb_rx, flick.thumb_ry)) {
      state.thumb_rx = flick.thumb_rx;
      state.thumb_ry = flick.thumb_ry;
    }
    if (last.left_trigger < detail::kTriggerThreshold &&
        state.left_trigger < detail::kTriggerThreshold &&
        flick.left_trigger >= detail::kTriggerThreshold) {
      state.left_trigger = flick.left_trigger;
    }
    if (last.right_trigger < detail::kTriggerThreshold &&
        state.right_trigger < detail::kTriggerThreshold &&
        flick.right_trigger >= detail::kTriggerThreshold) {
      state.right_trigger = flick.right_trigger;
    }
  }

  u64 signature = 0xCBF29CE484222325ull;
  for (const detail::DeviceKey& key : users[user]) {
    signature =
        (signature ^ ((static_cast<u64>(key.source) << 32) ^ key.id.value)) * 0x100000001B3ull;
  }
  const rex::hid::PadState& before = title_last[user];
  const bool same = before.buttons == state.buttons && before.left_trigger == state.left_trigger &&
                    before.right_trigger == state.right_trigger &&
                    before.thumb_lx == state.thumb_lx && before.thumb_ly == state.thumb_ly &&
                    before.thumb_rx == state.thumb_rx && before.thumb_ry == state.thumb_ry;
  if (!same || title_signature[user] != signature) {
    ++title_packet[user];
    title_last[user] = state;
    title_signature[user] = signature;
  }
  return InputSystem::PadReading{title_packet[user], state};
}

void InputSystem::State::Fire(const std::vector<ConnectionEvent>& events) const {
  if (events.empty()) {
    return;
  }
  std::vector<std::shared_ptr<Listener>> snapshot;
  {
    std::lock_guard lock(listeners->mutex);
    snapshot = listeners->list;
  }
  for (const ConnectionEvent& event : events) {
    for (const std::shared_ptr<Listener>& listener : snapshot) {
      std::lock_guard call(listener->call);
      if (listener->alive) {
        listener->fn(event.user, event.connected);
      }
    }
  }
}

rex::hid::InputSettings::InputSettings() : SettingOwner("hid") {}

InputSystem::InputSystem() : state_(std::make_unique<State>(*this)) {}

InputSystem::~InputSystem() = default;

hid::IBindingSet& InputSystem::GetKeyBindings() {
  return state_->bindings;
}

std::unique_ptr<hid::IBindingSet> InputSystem::CreateBindingSet(
    std::span<const hid::BindingConfig> configs, std::string_view scope) {
  return std::make_unique<hid::BindingSet>(configs, scope);
}

std::unique_ptr<hid::IKeyCapture> InputSystem::CreateKeyCapture(hid::KeyCaptureConfig config) {
  return std::make_unique<hid::KeyCapture>(*this, config);
}

Result<KeyChord> InputSystem::ParseKeyChord(std::string_view text) const {
  return rex::ParseKeyChord(text);
}

std::string InputSystem::FormatKeyChord(KeyChord chord) const {
  return rex::KeyChordToString(chord);
}

VirtualKey InputSystem::ParseVirtualKey(std::string_view name) const {
  return ::rex::ParseVirtualKey(name);
}

std::string InputSystem::VirtualKeyToString(VirtualKey key) const {
  return ::rex::VirtualKeyToString(key);
}

Result<InputSource> InputSystem::ParseInputSource(std::string_view text) const {
  return ::rex::ParseInputSource(text);
}

std::string InputSystem::InputSourceToString(const InputSource& source) const {
  return ::rex::InputSourceToString(source);
}

Result<void> InputSystem::RegisterBindings(ISettingsRegistry& settings) {
  State& state = *state_;
  Result<void> registered = state.bindings.Register(settings);
  if (registered) {
    state.keyboard_mouse->RefreshBinds();
  }
  return registered;
}

void InputSystem::UnregisterBindings() {
  state_->bindings.Unregister();
}

Result<void> InputSystem::Start(std::span<rex::hid::IInputDriver* const> selected) {
  State& state = *state_;
  state.keyboard_mouse->RefreshBinds();
  std::lock_guard lock(state.mutex);
  state.sources.assign(selected.begin(), selected.end());
  state.keyboard_mouse_source = static_cast<u32>(state.sources.size());
  state.sources.push_back(state.keyboard_mouse.get());
  state.idle_source = static_cast<u32>(state.sources.size());
  state.sources.push_back(&state.idle);
  state.stale = true;
  state.started = true;
  return {};
}

void InputSystem::Stop() {
  State& state = *state_;
  std::lock_guard lock(state.mutex);
  state.sources.clear();
  state.devices.clear();
  state.users = {};
  state.revisions.clear();
  state.connected = {};
  state.started = false;
}

Result<InputSystem::PadReading> InputSystem::GetState(u32 user) {
  State& state = *state_;
  std::vector<ConnectionEvent> events;
  Result<PadReading> result = std::unexpected(NotFound("input is not started"));
  {
    std::lock_guard lock(state.mutex);
    if (state.started) {
      state.RefreshDevicesLocked(events);
      result = state.ReadUserLocked(user);
    }
  }
  state.Fire(events);
  return result;
}

Result<InputSystem::PadReading> InputSystem::GetTitleState(u32 user) {
  State& state = *state_;
  std::vector<ConnectionEvent> events;
  Result<PadReading> result = std::unexpected(NotFound("input is not started"));
  {
    std::lock_guard lock(state.mutex);
    if (state.started) {
      state.RefreshDevicesLocked(events);
      result = state.ReadTitleLocked(user);
    }
  }
  state.Fire(events);
  return result;
}

void InputSystem::SetPadFilter(PadFilter filter) {
  State& state = *state_;
  std::lock_guard lock(state.mutex);
  state.pad_filter = std::move(filter);
}

void InputSystem::SetPadPassFilter(PadPassFilter filter) {
  State& state = *state_;
  std::lock_guard lock(state.mutex);
  state.pass_filter = std::move(filter);
}

u16 InputSystem::GetUIPadButtons() {
  State& state = *state_;
  std::vector<ConnectionEvent> events;
  u16 buttons = 0;
  {
    std::lock_guard lock(state.mutex);
    if (state.started) {
      state.RefreshDevicesLocked(events);
      for (u32 user = 0; user < detail::kMaxUsers; ++user) {
        if (auto raw = state.ReadRawLocked(user)) {
          buttons = static_cast<u16>(buttons | raw->buttons);
        }
      }
    }
  }
  state.Fire(events);
  return buttons;
}

Result<u16> InputSystem::TakePadPresses(u32 user) {
  State& state = *state_;
  std::vector<ConnectionEvent> events;
  Result<u16> result = std::unexpected(NotFound("input is not started"));
  {
    std::lock_guard lock(state.mutex);
    if (state.started) {
      state.RefreshDevicesLocked(events);
      auto raw = state.ReadRawLocked(user);
      if (raw) {
        u16 taken = std::exchange(state.presses[user], u16{0});
        if (state.ui_blocks.load() > 0) {
          taken = 0;
        }
        if (!settings_.guide_button.Get()) {
          taken = static_cast<u16>(taken & ~rex::hid::kPadGuide);
        }
        result = taken;
      } else {
        result = std::unexpected(raw.error());
      }
    }
  }
  state.Fire(events);
  return result;
}

Result<rex::hid::PadCapabilities> InputSystem::GetCapabilities(u32 user) {
  State& state = *state_;
  std::vector<ConnectionEvent> events;
  Result<rex::hid::PadCapabilities> result =
      std::unexpected(NotFound("no pad is assigned to the user"));
  {
    std::lock_guard lock(state.mutex);
    if (state.started) {
      state.RefreshDevicesLocked(events);
      detail::DeviceKey chosen;
      if (state.ChooseDeviceLocked(user, chosen)) {
        result = state.sources[chosen.source]->GetDeviceCapabilities(chosen.id);
        if (result && !settings_.guide_button.Get()) {
          result->supported.buttons =
              static_cast<u16>(result->supported.buttons & ~rex::hid::kPadGuide);
        }
      }
    }
  }
  state.Fire(events);
  return result;
}

Result<void> InputSystem::SetVibration(u32 user, const rex::hid::PadVibration& motors) {
  State& state = *state_;
  std::vector<ConnectionEvent> events;
  Result<void> result = std::unexpected(NotFound("no pad is assigned to the user"));
  {
    std::lock_guard lock(state.mutex);
    if (state.started) {
      state.RefreshDevicesLocked(events);
      rex::hid::PadVibration applied = motors;
      if (!settings_.vibration.Get()) {
        applied = {};
      }
      bool any_pad = false;
      bool any_synthetic = false;
      bool pad_rumbled = false;
      Error pad_error = NotFound("no pad is assigned to the user");
      if (user < detail::kMaxUsers) {
        for (const detail::DeviceKey& key : state.users[user]) {
          const detail::Device* device = state.FindDeviceLocked(key);
          if (device == nullptr) {
            continue;
          }
          auto set = state.sources[key.source]->SetDeviceVibration(key.id, applied);
          if (device->synthetic) {
            any_synthetic = true;
            continue;
          }
          any_pad = true;
          if (set) {
            pad_rumbled = true;
          } else {
            pad_error = set.error();
          }
        }
      }
      if (any_pad) {
        result = pad_rumbled ? Result<void>{} : Result<void>(std::unexpected(pad_error));
      } else if (any_synthetic) {
        result = {};
      }
    }
  }
  state.Fire(events);
  return result;
}

Result<rex::hid::PadKeystroke> InputSystem::GetKeystroke(u32 user, KeystrokeSource sources) {
  State& state = *state_;
  std::vector<ConnectionEvent> events;
  Result<rex::hid::PadKeystroke> result = std::unexpected(NotFound("no keystroke is waiting"));
  {
    std::lock_guard lock(state.mutex);
    if (state.started) {
      state.RefreshDevicesLocked(events);
      const u32 first = user == kAnyUser ? 0 : user;
      const u32 last = user == kAnyUser ? detail::kMaxUsers : user + 1;
      for (u32 candidate = first; candidate < last && candidate < detail::kMaxUsers && !result;
           ++candidate) {
        const bool has_keyboard =
            std::ranges::any_of(state.users[candidate], [&](const detail::DeviceKey& key) {
              return key.source == state.keyboard_mouse_source;
            });
        if (has_keyboard && HasFlags(sources, KeystrokeSource::kKeyboard)) {
          result = state.keyboard_mouse->TakeKeystroke();
        }
        if (!result && HasFlags(sources, KeystrokeSource::kPad)) {
          auto reading = state.ReadUserLocked(candidate);
          if (reading) {
            result = state.synth[candidate].Next(reading->state, Clock::GetGuestUptimeMillis());
          }
        }
        if (result) {
          result->user = static_cast<u8>(candidate);
        }
      }
    }
  }
  state.Fire(events);
  return result;
}

Result<rex::hid::PadInfo> InputSystem::GetPadInfo(u32 user) {
  State& state = *state_;
  std::vector<ConnectionEvent> events;
  Result<rex::hid::PadInfo> result = std::unexpected(NotFound("no pad is assigned to the user"));
  {
    std::lock_guard lock(state.mutex);
    if (state.started && user < detail::kMaxUsers) {
      state.RefreshDevicesLocked(events);
      detail::DeviceKey chosen;
      const bool has_chosen = state.ChooseDeviceLocked(user, chosen);
      const detail::Device* first_pad = nullptr;
      for (const detail::DeviceKey& key : state.users[user]) {
        const detail::Device* device = state.FindDeviceLocked(key);
        if (device == nullptr || device->synthetic) {
          continue;
        }
        if (has_chosen && key == chosen) {
          first_pad = device;
          break;
        }
        if (first_pad == nullptr) {
          first_pad = device;
        }
      }
      if (first_pad != nullptr) {
        result = first_pad->pad.info;
      }
    }
  }
  state.Fire(events);
  return result;
}

ScopeGuard InputSystem::OnConnectionChange(MoveOnlyFunction<void(u32 user, bool connected)> fn) {
  auto entry = std::make_shared<Listener>();
  entry->fn = std::move(fn);
  std::shared_ptr<ListenerList> listeners = state_->listeners;
  {
    std::lock_guard lock(listeners->mutex);
    listeners->list.push_back(entry);
  }
  return ScopeGuard([listeners, entry] {
    {
      std::lock_guard lock(listeners->mutex);
      std::erase(listeners->list, entry);
    }
    std::lock_guard call(entry->call);
    entry->alive = false;
  });
}

void InputSystem::AcquireUIBlock() {
  state_->ui_blocks.fetch_add(1);
  state_->NotifyPointerListener();
}

void InputSystem::ReleaseUIBlock() {
  State& state = *state_;
  std::vector<ConnectionEvent> events;
  {
    std::lock_guard lock(state.mutex);
    if (state.started) {
      state.RefreshDevicesLocked(events);
      for (u32 user = 0; user < detail::kMaxUsers; ++user) {
        if (auto raw = state.ReadRawLocked(user)) {
          state.consumed[user] |= raw->buttons;
        }
      }
    }
    state.ui_blocks.fetch_sub(1);
  }
  state.Fire(events);
  state.NotifyPointerListener();
}

void InputSystem::OnInputEvent(InputEvent& event) {
  using Type = InputEvent::Type;
  State& state = *state_;
  InputEvent forwarded = event;
  switch (event.type) {
    case Type::kKeyDown:
    case Type::kKeyUp: {
      const auto index = static_cast<u16>(event.key);
      if (index < 256) {
        const u64 bit = u64{1} << (index & 63);
        if (event.type == Type::kKeyDown) {
          state.keys[index >> 6].fetch_or(bit, std::memory_order_relaxed);
        } else {
          state.keys[index >> 6].fetch_and(~bit, std::memory_order_relaxed);
        }
      }
      break;
    }
    case Type::kButtonDown:
      state.buttons.fetch_or(ButtonBit(event.button), std::memory_order_relaxed);
      break;
    case Type::kButtonUp:
      state.buttons.fetch_and(~ButtonBit(event.button), std::memory_order_relaxed);
      break;
    case Type::kMotion: {
      const bool locked =
          state.focused.load(std::memory_order_relaxed) &&
          state.captured.load(std::memory_order_relaxed) &&
          (state.keyboard_mouse->IsPointerLockWanted() ||
           state.requested_mode.load(std::memory_order_relaxed) == PointerMode::kLocked);
      if (locked) {
        state.motion_dx.fetch_add(event.dx, std::memory_order_relaxed);
        state.motion_dy.fetch_add(event.dy, std::memory_order_relaxed);
      } else if (!state.focused.load(std::memory_order_relaxed)) {
        forwarded.dx = 0.0f;
        forwarded.dy = 0.0f;
      } else {
        const f32 previous_x = state.x.exchange(event.x, std::memory_order_relaxed);
        const f32 previous_y = state.y.exchange(event.y, std::memory_order_relaxed);
        const bool had_position = state.has_position.exchange(true, std::memory_order_relaxed);
        forwarded.dx = had_position ? event.x - previous_x : 0.0f;
        forwarded.dy = had_position ? event.y - previous_y : 0.0f;
        if (!had_position || forwarded.dx != 0.0f || forwarded.dy != 0.0f) {
          state.moved.store(true, std::memory_order_relaxed);
        }
      }
      break;
    }
    case Type::kWheel: {
      if (!state.focused.load(std::memory_order_relaxed)) {
        break;
      }
      f32 remainder = state.wheel_remainder.load(std::memory_order_relaxed);
      f32 whole = 0.0f;
      f32 next = 0.0f;
      do {
        const f32 total = remainder + event.scroll_y;
        whole = std::trunc(total);
        next = total - whole;
      } while (
          !state.wheel_remainder.compare_exchange_weak(remainder, next, std::memory_order_relaxed));
      state.wheel_accum.fetch_add(static_cast<i32>(whole), std::memory_order_relaxed);
      break;
    }
    case Type::kFocusGained:
      state.focused.store(true, std::memory_order_relaxed);
      break;
    case Type::kFocusLost:
      state.focused.store(false, std::memory_order_relaxed);
      for (auto& word : state.keys) {
        word.store(0, std::memory_order_relaxed);
      }
      state.buttons.store(0, std::memory_order_relaxed);
      state.motion_dx.store(0.0f, std::memory_order_relaxed);
      state.motion_dy.store(0.0f, std::memory_order_relaxed);
      state.wheel_accum.store(0, std::memory_order_relaxed);
      state.wheel_remainder.store(0.0f, std::memory_order_relaxed);
      state.wheel_taken.store(0, std::memory_order_relaxed);
      state.moved.store(false, std::memory_order_relaxed);
      state.has_position.store(false, std::memory_order_relaxed);
      break;
    case Type::kResize:
      state.width.store(event.width, std::memory_order_relaxed);
      state.height.store(event.height, std::memory_order_relaxed);
      break;
    case Type::kKeyChar:
      break;
  }
  state.keyboard_mouse->OnEvent(forwarded);
}

void InputSystem::SetInputCaptured(bool captured) {
  state_->captured.store(captured, std::memory_order_relaxed);
}

bool InputSystem::IsKeyDown(VirtualKey key) const {
  const auto index = static_cast<u16>(key);
  if (index >= 256) {
    return false;
  }
  return (state_->keys[index >> 6].load(std::memory_order_relaxed) >> (index & 63)) & 1;
}

bool InputSystem::IsAnyKeyDown() const {
  return std::ranges::any_of(
      state_->keys, [](const auto& word) { return word.load(std::memory_order_relaxed) != 0; });
}

KeyModifiers InputSystem::GetModifiers() const {
  KeyModifiers mods = KeyModifiers::kNone;
  if (IsKeyDown(VirtualKey::kShift)) {
    mods |= KeyModifiers::kShift;
  }
  if (IsKeyDown(VirtualKey::kControl)) {
    mods |= KeyModifiers::kCtrl;
  }
  if (IsKeyDown(VirtualKey::kMenu)) {
    mods |= KeyModifiers::kAlt;
  }
  return mods;
}

PointerState InputSystem::GetPointer() const {
  const State& state = *state_;
  return {.x = state.x.load(std::memory_order_relaxed),
          .y = state.y.load(std::memory_order_relaxed),
          .window_width = state.width.load(std::memory_order_relaxed),
          .window_height = state.height.load(std::memory_order_relaxed),
          .has_position = state.has_position.load(std::memory_order_relaxed)};
}

bool InputSystem::IsButtonDown(MouseButton button) const {
  return (state_->buttons.load(std::memory_order_relaxed) & ButtonBit(button)) != 0;
}

bool InputSystem::IsAnyButtonDown() const {
  return state_->buttons.load(std::memory_order_relaxed) != 0;
}

bool InputSystem::TakePointerMoved() {
  return state_->moved.exchange(false, std::memory_order_relaxed);
}

PointerDelta InputSystem::TakeMotion() {
  return {.dx = state_->motion_dx.exchange(0.0f, std::memory_order_relaxed),
          .dy = state_->motion_dy.exchange(0.0f, std::memory_order_relaxed)};
}

PointerDelta InputSystem::PeekMotion() const {
  return {.dx = state_->motion_dx.load(std::memory_order_relaxed),
          .dy = state_->motion_dy.load(std::memory_order_relaxed)};
}

i32 InputSystem::TakeWheel() {
  const i32 detents = state_->wheel_accum.exchange(0, std::memory_order_relaxed);
  state_->wheel_taken.store(detents, std::memory_order_relaxed);
  return detents;
}

i32 InputSystem::GetWheel() const {
  return state_->wheel_taken.load(std::memory_order_relaxed);
}

void InputSystem::SetPointerMode(PointerMode mode) {
  state_->requested_mode.store(mode, std::memory_order_relaxed);
  state_->NotifyPointerListener();
}

PointerMode InputSystem::GetPointerModeToApply() const {
  const State& state = *state_;
  if (state.ui_blocks.load() > 0 || !state.IsActive()) {
    return PointerMode::kFree;
  }
  if (state.keyboard_mouse->IsPointerLockWanted()) {
    return PointerMode::kLocked;
  }
  return state.requested_mode.load(std::memory_order_relaxed);
}

ScopeGuard InputSystem::SetPointerModeListener(MoveOnlyFunction<void()> listener) {
  State* state = state_.get();
  u64 serial = 0;
  {
    std::lock_guard lock(state->pointer_mutex);
    state->pointer_listener = std::move(listener);
    serial = ++state->pointer_serial;
  }
  return ScopeGuard([state, serial] {
    std::lock_guard lock(state->pointer_mutex);
    if (state->pointer_serial == serial) {
      state->pointer_listener = {};
    }
  });
}

}  // namespace rex::hid
