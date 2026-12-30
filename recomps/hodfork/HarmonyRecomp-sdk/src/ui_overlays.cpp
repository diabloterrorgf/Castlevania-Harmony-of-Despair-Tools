// harmonyrecomp - the in-game UI that stays on ReXGlue v0.14 (ui_overlays.h).
#include "ui_overlays.h"

#include <atomic>
#include <algorithm>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <deque>
#include <memory>
#include <mutex>
#include <string_view>
#include <utility>

#include <rex/input_keys.h>
#include <rex/logging/log_category.h>
#include <rex/settings_registry.h>
#include <rex/string/text.h>
#include <rex/ui/dialog.h>
#include <rex/ui/ui_event.h>
#include <rex/ui/ui_system.h>
#include <rex/utility.h>

#include "settings.h"
#include "hod/api/api_ext.h"
#include "hod/launcher.h"
#include "hod/test_keys.h"
#include "hod/texts.h"
#include "hod/touchpad/touchpad.h"
#include "hod/windowkeys.h"

namespace harmony::ui {
namespace {

using Clock = std::chrono::steady_clock;
using hod::texts::Msg;
using hod::texts::Say;

// Set by Install; read on the UI thread only (the hotkey actions and the F6 prompt's answers run there).
rex::gpu::IGraphicsSystem* g_graphics = nullptr;
std::filesystem::path g_config_file;
std::mutex g_save_mutex;  // Save from the UI thread (F6 close) and the shutdown path

// The UI system once Install ran (null before and after Uninstall), and the notices posted before Install, with
// the time each was posted. Both guarded by g_notice_mutex. F8a: the SDK's native overlay draws the notices and
// the FPS line (IUISystem::PostNotice / SetCornerText), so neither needs an ImGui dialog.
struct EarlyNotice {
  std::string text;
  double seconds;
  Clock::time_point posted;
};
std::mutex g_notice_mutex;
rex::ui::IUISystem* g_ui = nullptr;
std::deque<EarlyNotice> g_early_notices;
bool g_fps_line = false;  // the FPS line provider is set (guarded by g_notice_mutex)

constexpr size_t kMaxNotices = 4;

#if !defined(_WIN32) && !defined(__ANDROID__)
// Linux: the window's keys, kept for mods' scripts (hod/windowkeys.h).
class ScriptKeys final : public rex::ui::IUIEventListener {
 public:
  void OnUIEvent(const rex::ui::UIEvent& e) override {
    if (e.GetType() == rex::ui::UIEvent::Type::kFocus) hod::windowkeys::Window().FocusChanged();
  }
  void OnInputEvent(rex::InputEvent& e) override {
    using Type = rex::InputEvent::Type;
    if (e.type == Type::kKeyDown || e.type == Type::kKeyUp)
      hod::windowkeys::Window().Event(static_cast<int>(e.key), e.type == Type::kKeyDown, e.repeat);
  }
};
ScriptKeys g_script_keys;
rex::ScopeGuard& g_script_keys_on = *new rex::ScopeGuard();  // (Install to Uninstall; never destroyed: an exit may skip Uninstall)
#endif

std::string Text(std::string_view name) {
  auto setting = rex::GetSettingsRegistry().Find(name);
  return setting ? (*setting)->GetText() : std::string();
}

bool Bool(std::string_view name) { return Text(name) == "true"; }

// Writes at the runtime layer (saved by SaveSettings). False, with the reason in `why`, when the SDK refuses it
// (a value from the command line or the environment holds it, or the setting can't change now).
bool Set(std::string_view name, std::string_view value, std::string* why = nullptr) {
  auto result = rex::GetSettingsRegistry().SetText(name, value);
  if (!result) {
    const auto text = result.error().GetDescription();
    REXLOG_WARN("[ui] {} = {} not applied: {}", name, value, text);
    if (why) *why = std::string(name) + ": " + text;
    return false;
  }
  if (why) why->clear();
  return true;
}

bool ShowFps() {
  auto* settings = harmony::Settings();
  return settings && settings->harmony.show_fps.Get();
}

void SyncFpsLine();

void ToggleFps() {
  Set("harmony.show_fps", ShowFps() ? "false" : "true");
  SyncFpsLine();
}

// 30 FPS <-> 60 FPS. gpu.vblank_rate is the game's frame rate with vsync on or off (the SDK fork's gfx-pacing
// change); the game steps by the measured frame time, so the rate changes smoothness, not speed.
void ToggleFrameRate() {
  const bool at_30 = std::atof(Text("gpu.vblank_rate").c_str()) == 30.0;
  std::string why;
  if (Set("gpu.vblank_rate", at_30 ? "60" : "30", &why)) {
    REXLOG_INFO("[ui] frame rate: {} FPS", at_30 ? 60 : 30);
    PostNotice(Say(Msg::kRateNow, {at_30 ? "60" : "30"}), 3.0);
  } else {
    PostNotice(Say(Msg::kRateHeld, {why}), 3.0);
  }
}

void ToggleFullscreen() { Set("ui.fullscreen", Bool("ui.fullscreen") ? "false" : "true"); }

// F6: where the settings are now, and the one non-graphics setting it still has (the Compendium's seen entries).
// Graphics (frame rate, vsync, upscaling, scaling, sprite filtering, the picture shape, display mode, the FPS line)
// moved to the game's own menu, Settings -> Graphics (OPENHOD_GRAPHICS_MENU.md §7); F2, F7 and F11 stay as hotkeys.
// F8a (ImGui removed): a native prompt of the SDK's overlay, not an ImGui window. The first button flips the
// Compendium setting and shows the prompt again; the last (Close, also B / Escape) closes it. The rest of F6 goes
// with T-recomp-fork-f8b-settings-page.
bool g_f6_open = false;  // UI thread

void ShowSettingsPrompt(rex::ui::IUISystem& ui, std::string status) {
  g_f6_open = true;
  const bool seen = Bool("harmony.compendium_seen");
  std::string body = Say(Msg::kF6Body);
  if (!status.empty()) body += "\n\n" + status;
  rex::ui::PromptConfig config{
      .title = Say(Msg::kF6Title),
      .body = std::move(body),
      .buttons = {Say(Msg::kF6Seen, {Say(seen ? Msg::kF6On : Msg::kF6Off)})},
  };
  // Started without HoD Tools, and the copy's openhod.json names its folder (OPENHOD_LAUNCHER_SPEC.md §4).
  const bool tools = !hod::launcher::ToolsLauncher().empty();
  if (tools) config.buttons.push_back(Say(Msg::kF6OpenTools));
  config.buttons.push_back(Say(Msg::kF6Close));  // last: B / Escape pick it
  ui.ShowPrompt(std::move(config), [&ui, tools](rex::ui::PromptResult result) {
    if (!result.canceled && result.button == 0) {
      std::string why;
      if (Set("harmony.compendium_seen", Bool("harmony.compendium_seen") ? "false" : "true", &why)) SaveSettings();
      ShowSettingsPrompt(ui, std::move(why));
      return;
    }
    if (!result.canceled && tools && result.button == 1) {
      std::string why;
      if (hod::launcher::OpenTools(&why)) why = Say(Msg::kF6Opening);
      ShowSettingsPrompt(ui, std::move(why));
      return;
    }
    g_f6_open = false;
    SaveSettings();
  });
}

void OpenSettings(rex::ui::IUISystem& ui) {
  if (!g_f6_open) ShowSettingsPrompt(ui, {});
}

void ToggleFpsKey(rex::ui::IUISystem&) { ToggleFps(); }
void ToggleFrameRateKey(rex::ui::IUISystem&) { ToggleFrameRate(); }
void ToggleFullscreenKey(rex::ui::IUISystem&) { ToggleFullscreen(); }

// The FPS line (top left) while harmony.show_fps is on: the SDK asks for its text once per presented frame.
std::string FpsLine() {
  if (!ShowFps() || !g_graphics) return {};
  const auto stats = g_graphics->GetFrameStats();
  char line[64];
  std::snprintf(line, sizeof(line), "%.0f FPS  %.1f ms", stats.fps, stats.frame_time_ms);
  return line;
}

// The provider is set only while harmony.show_fps is on: with one set, the SDK builds its overlay frame on the UI
// thread for every presented frame. Called where show_fps can change in game (F2, the Graphics page, the API) and by Install.
void SyncFpsLine() {
  std::lock_guard lock(g_notice_mutex);
  const bool want = ShowFps();
  if (!g_ui || want == g_fps_line) return;
  g_ui->SetCornerText(want ? rex::MoveOnlyFunction<std::string()>(FpsLine) : nullptr);
  g_fps_line = want;
}

// SDK hotkeys (IUISystem::AddHotkeys, F8a): each key is a ui.bind.* setting the player can rebind.
constexpr rex::ui::HotkeyConfig kHotkeys[] = {
    {"harmony", {rex::VirtualKey::kF6}, OpenSettings},
    {"fps", {rex::VirtualKey::kF2}, ToggleFpsKey},
    {"frame_rate", {rex::VirtualKey::kF7}, ToggleFrameRateKey},
    {"fullscreen", {rex::VirtualKey::kF11}, ToggleFullscreenKey},
};

}  // namespace

void ConfigureDefaults(rex::SettingsRegistry& settings) {
  // F8a: the SDK has no achievements overlay any more (no ImGui), so F7 needs no title-layer default.
  (void)settings;
}

void Install(rex::ui::IUISystem& ui, rex::gpu::IGraphicsSystem& graphics, std::filesystem::path config_file) {
  g_graphics = &graphics;
  g_config_file = std::move(config_file);
  if (auto r = ui.AddHotkeys(kHotkeys); !r) {
    REXLOG_WARN("[ui] the F6/F2/F7/F11 keys are not available: {}", r.error().GetDescription());
  }
  {
    std::lock_guard lock(g_notice_mutex);
    g_ui = &ui;
    g_fps_line = false;
    // Early notices keep the time they have left.
    const auto now = Clock::now();
    for (auto& n : g_early_notices) {
      const double left = n.seconds - std::chrono::duration<double>(now - n.posted).count();
      if (left > 0.0) {
        hod::touchpad::Notice(left);
        ui.PostNotice(std::move(n.text), left);
      }
    }
    g_early_notices.clear();
  }
  SyncFpsLine();
#if !defined(_WIN32) && !defined(__ANDROID__)
  g_script_keys_on = ui.AddEventListener(g_script_keys);
#endif
  hod::InstallTestKeys();  // (HOD_TEST_KEYS=1 only: Game-sense kits press F-keys without focus)
}

void Uninstall() {
#if !defined(_WIN32) && !defined(__ANDROID__)
  g_script_keys_on.Reset();  // (before the lock: it waits for a key event being told)
#endif
  std::lock_guard lock(g_notice_mutex);
  if (g_ui && g_fps_line) g_ui->SetCornerText(nullptr);
  g_ui = nullptr;
  g_fps_line = false;
}

void SaveSettings() {
  if (g_config_file.empty()) return;
  static std::atomic<bool> told{false};  // (once a run: every page close saves)
  {
    std::lock_guard lock(g_save_mutex);
    auto r = rex::GetSettingsRegistry().Save(g_config_file);
    if (r) return;
    REXLOG_WARN("[ui] settings not saved to {}: {}", rex::string::PathToUTF8(g_config_file), r.error().GetDescription());
  }
  if (!told.exchange(true)) PostNotice(Say(Msg::kSettingsNotSaved), 8.0);
}

void SettingsChangedInGame() { SyncFpsLine(); }

void PostNotice(std::string text, double seconds) {
  REXLOG_INFO("[notice] {}", text);
  hod::api::NoteNotice(text);  // (the game API's ui.notices: Game-sense reads what the player was told)
  std::lock_guard lock(g_notice_mutex);  // (held so Uninstall can't end the UI system under this call)
  if (g_ui) {
    hod::touchpad::Notice(seconds);
    g_ui->PostNotice(std::move(text), seconds);
    return;
  }
  if (g_early_notices.size() >= kMaxNotices) g_early_notices.pop_front();
  g_early_notices.push_back({std::move(text), seconds, Clock::now()});
}

}  // namespace harmony::ui
