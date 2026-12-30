#include "ui/ui_system.h"

#include <algorithm>
#include <atomic>
#include <exception>
#include <format>
#include <optional>
#include <utility>

#include <rex/progress_board.h>
#include <rex/apu/audio_system.h>
#include <rex/path_settings.h>
#include <rex/platform/process.h>
#include <rex/gpu/graphics_system.h>
#include <rex/hid/input_system.h>
#include <rex/logging/log_category.h>
#include <rex/ui/ui_driver.h>
#include <rex/ui/dialog.h>
#include <rex/ui/window.h>
#include <rex/ui/ui_event.h>
#include <rex/logging/logger.h>
#include <rex/platform/lock_order.h>
#include <rex/setting.h>
#include <rex/utility.h>
#include <rex/overlay_renderer.h>

#include "ui/native/native_overlay.h"
#include "ui/prompt.h"
#include "ui/ui_state.h"
#include "ui/video_mode.h"

namespace rex::ui {

namespace {

void LogMessage(MessageType type, std::string_view title, std::string_view body) {
  switch (type) {
    case MessageType::kError:
      REXUI_ERROR("{}: {}", title, body);
      break;
    case MessageType::kWarning:
      REXUI_WARN("{}: {}", title, body);
      break;
    case MessageType::kInfo:
      REXUI_INFO("{}: {}", title, body);
      break;
  }
}

}  // namespace

UISystem::State::State(UISystem& owner_system) : owner(owner_system) {}

UISystem::State::~State() = default;

rex::ui::UISettings::UISettings() : SettingOwner("ui") {}

UISystem::UISystem() : state_(std::make_unique<State>(*this)) {}

UISystem::~UISystem() {
  Stop();
}

bool UISystem::IsHeadless() const {
  return state_->headless.load();
}

bool UISystem::HasWindow() const {
  return state_->window_open.load();
}

bool UISystem::IsFocused() const {
  return state_->window_open.load() && state_->focused.load();
}

bool UISystem::IsUIThread() const {
  return state_->IsUIThread();
}

Result<NativeWindow> UISystem::GetNativeWindow() const {
  if (!state_->window_open.load() || !state_->driver) {
    return Err<NativeWindow>(ErrorCategory::kNotFound, "the window is not open");
  }
  return state_->driver->GetNativeWindow();
}

void UISystem::RaiseWindow() {
  PostTask([this] {
    if (state_->window_open.load()) {
      state_->driver->RaiseWindow();
    }
  });
}

void UISystem::ApplyWindowSize() {
  PostTask([this] {
    if (!state_->window_open.load()) {
      return;
    }
    if (const std::optional<std::pair<u32, u32>> size = state_->ResolveSize()) {
      state_->ApplySize(*size);
    }
  });
}

void UISystem::State::WakeLoop() {
  post_wake.notify_all();
  if (driver && window_open.load()) {
    driver->WakeUp();
  }
}

void UISystem::State::ExecutePosts() {
  for (;;) {
    MoveOnlyFunction<void()> fn;
    {
      std::lock_guard lock(post_mutex);
      if (posts.empty()) {
        return;
      }
      fn = std::move(posts.front());
      posts.pop_front();
    }
    try {
      fn();
    } catch (const std::exception& error) {
      REXUI_ERROR("posted work failed, {}", error.what());
    }
  }
}

void UISystem::PostTask(MoveOnlyFunction<void()> fn) {
  {
    std::lock_guard lock(state_->post_mutex);
    if (!state_->stopped) {
      state_->posts.push_back(std::move(fn));
      fn = nullptr;
    }
  }
  if (fn) {
    static std::atomic<bool> warned{false};
    if (!warned.exchange(true)) {
      REXUI_WARN("work posted after the UI system stopped is dropped");
    }
    return;
  }
  state_->WakeLoop();
}

bool UISystem::RunSynchronous(MoveOnlyFunction<void()> fn) {
  return RunSynchronousUnless(std::move(fn), nullptr);
}

bool UISystem::RunSynchronousUnless(MoveOnlyFunction<void()> fn, const std::atomic<bool>* refuse) {
  if (rex::detail::IsInSettingChange()) {
    REXUI_ERROR("RunSynchronous refused, the thread runs a setting change function");
    platform::detail::PushRankChecked(platform::LockRank::kLeaf);
    platform::detail::PushRankChecked(platform::lock_rank::kSettingsWatch);
    platform::detail::PopRankChecked(platform::lock_rank::kSettingsWatch);
    platform::detail::PopRankChecked(platform::LockRank::kLeaf);
    return false;
  }
  State& s = *state_;
  if (s.stopped.load()) {
    return false;
  }
  if (s.IsUIThread() || !s.started.load()) {
    fn();
    return true;
  }
  auto shared = std::make_shared<SyncWait>();
  shared->fn = std::move(fn);
  {
    std::lock_guard lock(s.post_mutex);
    if (s.stopped.load() || (refuse && refuse->load())) {
      return false;
    }
    ++s.sync_calls;
    if (refuse) {
      s.refusable.push_back(shared);
    }
    s.posts.push_back([shared] {
      {
        std::lock_guard lock(shared->mutex);
        if (shared->cancelled) {
          return;
        }
        shared->running = true;
      }
      const auto finish = [&shared] {
        {
          std::lock_guard lock(shared->mutex);
          shared->done = true;
        }
        shared->done_cv.notify_all();
      };
      try {
        shared->fn();
      } catch (...) {
        finish();
        throw;
      }
      finish();
    });
  }
  s.WakeLoop();
  bool ran = false;
  {
    std::unique_lock lock(shared->mutex);
    shared->done_cv.wait(lock,
                         [&] { return shared->done || (shared->cancelled && !shared->running); });
    ran = shared->done;
  }
  {
    std::lock_guard lock(s.post_mutex);
    --s.sync_calls;
    std::erase(s.refusable, shared);
  }
  s.sync_idle.notify_all();
  return ran;
}

bool UISystem::ServePosts(std::chrono::milliseconds timeout) {
  State& s = *state_;
  if (!s.IsUIThread() || !s.started.load()) {
    return false;
  }
  s.ExecutePosts();
  {
    std::unique_lock lock(s.post_mutex);
    s.post_wake.wait_for(lock, timeout, [&] { return !s.posts.empty(); });
  }
  s.ExecutePosts();
  return true;
}

ScopeGuard UISystem::AddEventListener(rex::ui::IUIEventListener& listener) {
  State* state = state_.get();
  {
    std::lock_guard lock(state->listener_mutex);
    state->listeners.push_back(&listener);
  }
  return ScopeGuard([state, &listener] {
    std::lock_guard delivery(state->delivery_mutex);
    std::lock_guard lock(state->listener_mutex);
    std::erase(state->listeners, &listener);
  });
}

void UISystem::State::CreateNativeOverlay() {
  ui::native::NativeOverlay::Hooks hooks;
  hooks.set_text_input = [this](bool active) { driver->SetTextInputActive(active); };
  hooks.get_clipboard = [this] { return driver->GetClipboardText(); };
  hooks.read_pad = [this]() -> u16 { return input ? input->GetUIPadButtons() : u16{0}; };
  // (the line HoD's kits look for; the prompt side is PromptDialog::OnPad, SDK change 16)
  REXUI_INFO("pad-message-box: on (B picks the last button; A presses the focused one)");
  native = std::make_unique<ui::native::NativeOverlay>(std::move(hooks), notices);
}

void UISystem::State::OpenWindow() {
  rex::ui::WindowConfig config;
  const std::string window_title = owner.GetSettings().title.Get();
  config.title = window_title.empty() ? std::string("ReXGlue") : window_title;
  i32 width = 1280;
  i32 height = 720;
  const bool sized = ui::detail::ResolveWindowSize(owner.GetSettings(), width, height);
  config.width = static_cast<u32>(std::max(width, 1));
  config.height = static_cast<u32>(std::max(height, 1));
  const AppliedLimits limits = ResolveLimits();
  config.min_width = limits.min_width;
  config.min_height = limits.min_height;
  config.aspect_ratio = limits.ratio;
  const AppliedFullscreen fullscreen = ResolveFullscreen();
  config.fullscreen = fullscreen.fullscreen;
  config.fullscreen_exclusive = fullscreen.exclusive;
  config.monitor = fullscreen.monitor;
  config.vulkan_surface = graphics && graphics->GetDriverName() == "vulkan";
  config.mode_width = fullscreen.mode_width;
  config.mode_height = fullscreen.mode_height;
  if (auto opened = driver->OpenWindow(config); !opened) {
    REXUI_WARN("the window did not open, running headless, {}", opened.error().message);
    headless = true;
    return;
  }
  window_open = true;
  applied_title = window_title;
  applied_fullscreen = fullscreen;
  applied_limits = limits;
  applied_size.reset();
  if (sized && width > 0 && height > 0) {
    applied_size = std::pair{config.width, config.height};
  }
  focused = driver->HasFocus();
  const ui::WindowSize size = driver->GetWindowSize();
  window_width = size.width_px;
  window_height = size.height_px;
  content_scale = driver->GetContentScale();
  if (resize_handler) {
    resize_handler(window_width, window_height);
  }
  CreateNativeOverlay();
  last_pointer_motion = std::chrono::steady_clock::now();

  ISettingsRegistry& settings = *registry;
  binds.SetInput(input);
  binds.Attach(&settings);
  WatchWindowSettings();
  if (input) {
    pointer_guard =
        input->SetPointerModeListener([this] { owner.PostTask([this] { RefreshCapture(); }); });
    InputEvent resized{
        .type = InputEvent::Type::kResize, .width = window_width, .height = window_height};
    input->OnInputEvent(resized);
    InputEvent focus{.type = focused.load() ? InputEvent::Type::kFocusGained
                                            : InputEvent::Type::kFocusLost};
    input->OnInputEvent(focus);
    RefreshCapture();
  }
  if (audio) {
    audio->SetFocused(focused.load());
  }
}

void UISystem::State::CloseWindow() {
  if (!window_open.load()) {
    return;
  }
  if (input) {
    pointer_guard.Reset();
    if (applied_pointer_mode != PointerMode::kFree) {
      ApplyPointerMode(PointerMode::kFree);
    }
    input->SetInputCaptured(true);
    if (block_acquired) {
      input->ReleaseUIBlock();
      block_acquired = false;
      block_held.store(false);
    }
  }
  watches.clear();
  ReleaseToast();
  achievements = nullptr;
  for (const std::string& name : hotkeys) {
    binds.Unregister(name);
  }
  hotkeys.clear();
  binds.Attach(nullptr);
  binds.SetInput(nullptr);
  native.reset();
  window_open = false;
  driver->CloseUIWindow();
}

Result<void> UISystem::Start(rex::ui::IUIDriver* ui_driver, rex::hid::IInputSystem* input,
                             rex::apu::IAudioSystem& audio, rex::gpu::IGraphicsSystem& graphics,
                             ISettingsRegistry& settings, ILogger& logger) {
  State& s = *state_;
  if (s.started.load()) {
    return Err(ErrorCategory::kRuntime, "the UI system already started");
  }
  s.ui_thread = std::this_thread::get_id();
  s.driver = ui_driver;
  s.input = input;
  s.audio = &audio;
  s.graphics = &graphics;
  s.registry = &settings;
  s.logger = &logger;
  s.headless = !ui_driver || !ui_driver->HasDisplay();
#if REX_PLATFORM_ANDROID
  if (ui_driver) {
    ui_driver->SetSurfaceHandler([&s](const NativeWindow& window) {
      if (s.surface_handler) {
        s.surface_handler(window);
      }
    });
  }
#endif
  s.stopping = false;
  s.stopped = false;
  s.quit = false;
  s.started = true;
  if (!s.headless.load()) {
    s.OpenWindow();
  }
  return Ok();
}

void UISystem::BeginStop() {
  State& s = *state_;
  if (!s.started.load()) {
    return;
  }
  s.stopping = true;
  s.DestroyPrompts();
}

void UISystem::Stop() {
  State& s = *state_;
  if (!s.started.load()) {
    return;
  }
  BeginStop();
  {
    std::lock_guard lock(s.post_mutex);
    s.stopped = true;
  }
  s.ExecutePosts();
  s.CloseWindow();
  s.ExecutePosts();
  {
    std::unique_lock lock(s.post_mutex);
    s.sync_idle.wait(lock, [&] { return s.sync_calls == 0; });
  }
#if REX_PLATFORM_ANDROID
  if (s.driver) {
    s.driver->SetSurfaceHandler({});
  }
#endif
  s.driver = nullptr;
  s.input = nullptr;
  s.audio = nullptr;
  s.graphics = nullptr;
  s.headless = true;
  s.started = false;
}

Result<void> UISystem::AddHotkeys(std::span<const rex::ui::HotkeyConfig> hotkeys) {
  Result<void> result = Err(ErrorCategory::kRuntime, "no window is open");
  const bool ran = RunSynchronous([this, hotkeys, &result] {
    State& s = *state_;
    if (!s.window_open.load()) {
      return;
    }
    for (const rex::ui::HotkeyConfig& config : hotkeys) {
      if (std::ranges::find(s.hotkeys, config.name) != s.hotkeys.end()) {
        result = Err(ErrorCategory::kConfig, std::format("hotkey '{}' exists", config.name));
        return;
      }
      if (!config.action) {
        result = Err(ErrorCategory::kConfig, std::format("hotkey '{}' has no action", config.name));
        return;
      }
    }
    for (const rex::ui::HotkeyConfig& config : hotkeys) {
      s.hotkeys.emplace_back(config.name);
      s.binds.Register(config.name, config.default_key, std::format("Hotkey {}", config.name),
                       [this, action = config.action] { action(*this); });
    }
    result = Ok();
  });
  if (!ran) {
    return Err(ErrorCategory::kRuntime, "the UI system stopped");
  }
  return result;
}

bool UISystem::IsExclusiveInputActive() const {
  return state_->block_held.load();
}

bool UISystem::HasDialogs() const {
  return state_->prompt_count.load(std::memory_order_relaxed) != 0;
}

void UISystem::PostNotice(std::string text, f64 seconds) {
  state_->notices.Post(std::move(text), seconds);
}

void UISystem::SetCornerText(MoveOnlyFunction<std::string()> provider) {
  state_->notices.SetCornerText(std::move(provider));
}

void UISystem::SetLayerProvider(MoveOnlyFunction<void(LayerFrame&)> provider) {
  State& s = *state_;
  std::lock_guard lock(s.layer_mutex);
  s.layer_provider =
      provider ? std::make_shared<MoveOnlyFunction<void(LayerFrame&)>>(std::move(provider))
               : nullptr;
  s.has_layer.store(s.layer_provider != nullptr, std::memory_order_relaxed);
}

void UISystem::DrawOverlays(IOverlayRenderer& renderer) {
  State& s = *state_;
  const bool has_layer = s.has_layer.load(std::memory_order_relaxed);
  if (s.stopping.load() || s.title_stopping.load() || (s.prompt_count.load(std::memory_order_relaxed) == 0 &&
                             !s.notices.HasContent() && !ProgressBoard::Get().HasContent() &&
                             !has_layer)) {
    return;
  }
  // Where the last paint put the game's picture: the renderer's, read on this (the present) thread.
  NativeOverlayPicture picture;
  const bool picture_known = has_layer && renderer.GetNativeOverlayPicture(picture);
  std::lock_guard frame(s.frame_mutex);
  const NativeOverlayFrame* native_frame = nullptr;
  (void)RunSynchronousUnless([&s, &native_frame, has_layer, picture_known, &picture] {
    if (s.native) {
      const LayerFrame* layer = nullptr;
      if (has_layer) {
        std::shared_ptr<MoveOnlyFunction<void(LayerFrame&)>> provider;
        {
          std::lock_guard lock(s.layer_mutex);
          provider = s.layer_provider;
        }
        if (provider && *provider) {
          s.layer_frame.Reset(s.window_width, s.window_height);
          if (picture_known) {
            s.layer_frame.SetPicture(picture);
          }
          (*provider)(s.layer_frame);
          layer = &s.layer_frame;
        }
      }
      // The native overlay: the program's layer, prompts, notices, the corner line and the
      // progress board.
      const ui::WindowSize covered = s.driver ? s.driver->GetCoveredMargins() : ui::WindowSize{};
      s.native->SetMargins(covered.width_px, covered.height_px);
      native_frame = s.native->BuildFrame(s.window_width, s.window_height,
                                          std::chrono::steady_clock::now(), layer);
    }
    s.SyncOverlayBlock();
  }, &s.title_stopping);
  if (native_frame) {
    renderer.RenderNativeOverlays(*native_frame);
  }
}

void UISystem::ShowMessage(MessageType type, std::string_view heading, std::string_view body) {
  LogMessage(type, heading, body);
  State& s = *state_;
  if (s.headless.load() || !s.driver) {
    if (GetSettings().driver.Get() != "none") {
      ShowMessageBox(type, std::format("{}\n\n{}", heading, body));
    }
    return;
  }
  const std::string ok[] = {"OK"};
  if (const auto shown = s.driver->ShowMessageBox(type, heading, body, ok); !shown) {
    REXUI_DEBUG("message box not shown, {}", shown.error().message);
  }
}

Result<u32> UISystem::ShowChoice(const ui::ChoiceConfig& config) {
  LogMessage(config.type, config.title, config.body);
  State& s = *state_;
  if (s.headless.load() || !s.driver) {
    return Err<u32>(ErrorCategory::kPlatform, "there is no display for a message box");
  }
  const std::string ok[] = {"OK"};
  const std::span<const std::string> buttons =
      config.buttons.empty() ? std::span<const std::string>(ok) : std::span(config.buttons);
  return s.driver->ShowMessageBox(config.type, config.title, config.body, buttons);
}

Result<std::vector<std::filesystem::path>> UISystem::ShowFileDialog(
    const ui::FileDialogConfig& config) {
  State& s = *state_;
  if (s.headless.load() || !s.driver) {
    return Err<std::vector<std::filesystem::path>>(ErrorCategory::kPlatform,
                                                   "there is no display for a file dialog");
  }
  return s.driver->ShowFileDialog(config);
}

void UISystem::ShowPrompt(ui::PromptConfig config, MoveOnlyFunction<void(ui::PromptResult)> done) {
  State& s = *state_;
  if (!s.window_open.load()) {
    if (s.IsUIThread() || !s.started.load()) {
      done({});
    } else {
      PostTask([done = std::move(done)]() mutable { done({}); });
    }
    return;
  }
  PostTask([this, config = std::move(config), done = std::move(done)]() mutable {
    State& st = *state_;
    if (!st.native) {
      done({});
      return;
    }
    ++st.prompt_count;
    st.native->AddPrompt(
        std::move(config),
        ui::PromptDone([this, done = std::move(done)](ui::PromptResult r) mutable {
          done(std::move(r));
          State& inner = *state_;
          --inner.prompt_count;
          inner.SyncOverlayBlock();
        }));
    st.SyncOverlayBlock();  // (after AddPrompt: the capture refresh sees the prompt)
  });
}

void UISystem::CancelPrompts() {
  State& s = *state_;
  if (!s.IsUIThread() && s.started.load() && !s.stopping.load()) {
    (void)RunSynchronous([this] { CancelPrompts(); });
    return;
  }
  s.DestroyPrompts();
}

void UISystem::State::DestroyPrompts() const {
  if (native) {
    native->CancelPrompts();
  }
}

void UISystem::SetClipboardText(std::string text) {
  if (state_->headless.load()) {
    return;
  }
  PostTask([this, text = std::move(text)] {
    if (state_->driver) {
      state_->driver->SetClipboardText(text);
    }
  });
}

std::vector<ui::Monitor> UISystem::GetDisplays() {
  State& s = *state_;
  if (s.headless.load() || !s.driver) {
    return {};
  }
  return s.driver->GetDisplays();
}

std::vector<platform::HostLocale> UISystem::GetPreferredLocales() {
  State& s = *state_;
  if (s.headless.load() || !s.driver) {
    return {};
  }
  return s.driver->GetPreferredLocales();
}

void UISystem::State::SyncOverlayBlock() {
  const bool want = prompt_count > 0;
  if (!input) {
    return;
  }
  if (want && !block_acquired) {
    input->AcquireUIBlock();
    block_acquired = true;
    block_held.store(true);
  } else if (!want && block_acquired) {
    input->ReleaseUIBlock();
    block_acquired = false;
    block_held.store(false);
  }
  RefreshCapture();
}

}  // namespace rex::ui
