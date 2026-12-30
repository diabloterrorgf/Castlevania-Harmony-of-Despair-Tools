// harmonyrecomp / openhod - other picture shapes (16:10, 4:3, 21:9, 32:9; widescreen.h).
//
// The game picks its back buffer size once at startup from the video mode: 1920x1080 or 1280x720 (sub_825C7210 in
// 2.04), stores it at 0x8291CC70 / 0x8291CC6C and creates the Direct3D device with it. Its copy-port
// (src/hod/ports/widescreen_ports.cpp) takes the size from BackBufferSize below, so the game renders a wider (or
// taller) picture; the presenter fits it into the window with bars (Scaling = Fit), never stretched.
// (Until 2026-12 two mid-asm hooks rewrote the size registers; the fork takes source ports instead.)

#include "widescreen.h"

#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <string>

#if defined(_WIN32)
#ifndef NOMINMAX
#define NOMINMAX
#endif
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#endif
#if defined(__ANDROID__)
#include <jni.h>
#endif

#include <rex/logging/log_category.h>
#include <rex/module.h>
#include <rex/settings_registry.h>
#include <rex/ui/ui_system.h>

#include "settings.h"

// harmony.aspect_ratio (settings.h; v0.8 named it aspect_ratio). The UI layers always get the picture's shape: the
// old Keep HUD shape setting (harmony.aspect_ratio_ui_fix) is ignored, off was a stretched HUD.

namespace harmony::widescreen {

namespace {

std::string AspectSetting() {
  auto* settings = harmony::Settings();
  return settings ? settings->harmony.aspect_ratio.Get() : std::string("auto");
}

// Steam sets SteamDeck=1 for games it starts on a Steam Deck; started from the desktop without Steam, the board name
// tells (Jupiter: LCD, Galileo: OLED).
bool IsSteamDeck() {
  const char* env = std::getenv("SteamDeck");
  if (env && std::string(env) == "1") return true;
#if !defined(_WIN32)
  if (FILE* f = std::fopen("/sys/devices/virtual/dmi/id/product_name", "r")) {
    char name[64] = {};
    const bool read = std::fgets(name, sizeof(name), f) != nullptr;
    std::fclose(f);
    const std::string product = read ? name : "";
    return product.rfind("Jupiter", 0) == 0 || product.rfind("Galileo", 0) == 0;
  }
#endif
  return false;
}

std::string SettingText(const char* name) {
  auto found = rex::GetSettingsRegistry().Find(name);
  return found && *found ? (*found)->GetText() : std::string();
}

uint32_t SettingNumber(const char* name) {
  const std::string text = SettingText(name);
  const long value = std::strtol(text.c_str(), nullptr, 10);
  return value > 0 ? static_cast<uint32_t>(value) : 0;
}

// The window's shape at start, for Picture shape = auto: the open window's client area (in fullscreen that is the
// display), else what the settings ask for (the window size, ui.resolution, the display when fullscreen). {0, 0}
// when nothing tells (auto stays 16:9).
math::Size WindowShape() {
#if defined(_WIN32)
  if (auto* ui = REX_INTERFACE(rex::ui::IUISystem)) {
    if (auto native = ui->GetNativeWindow();
        native && native->type == rex::NativeWindow::Type::kWin32 && native->window) {
      RECT rect{};
      if (GetClientRect(static_cast<HWND>(native->window), &rect) && rect.right > 0 && rect.bottom > 0 &&
          !IsIconic(static_cast<HWND>(native->window))) {
        return {static_cast<uint32_t>(rect.right), static_cast<uint32_t>(rect.bottom)};
      }
    }
  }
#endif
#if defined(__ANDROID__)
  // The app's window, without the bars beside the camera. (Its settings file says nothing of it, so auto stayed 16:9.)
  if (const math::Screen s = GetScreen(); s.width && s.height) return {s.width, s.height};
#endif
  const bool fullscreen = SettingText("ui.fullscreen") == "true";
  int rw = 0, rh = 0;
  const bool resolution = math::ParseRatio(SettingText("ui.resolution"), &rw, &rh) && rw >= 320 && rh >= 180;
  if (fullscreen) {
    if (SettingText("ui.fullscreen_exclusive") == "true" && resolution) {
      return {static_cast<uint32_t>(rw), static_cast<uint32_t>(rh)};
    }
#if defined(_WIN32)
    return {static_cast<uint32_t>(GetSystemMetrics(SM_CXSCREEN)), static_cast<uint32_t>(GetSystemMetrics(SM_CYSCREEN))};
#else
    return {};
#endif
  }
  if (const uint32_t w = SettingNumber("ui.window_width"), h = SettingNumber("ui.window_height"); w && h) return {w, h};
  if (resolution) return {static_cast<uint32_t>(rw), static_cast<uint32_t>(rh)};
  return {};
}

// The presenter shapes the picture by the video mode (16:9 unless ui.resolution has another shape); make it use the
// picture's own shape, so it is letterboxed instead of squeezed (v0.8: SDK change 31, present_guest_aspect; v0.14:
// gpu.xenos.present_aspect, never saved to the config file). Set at every start, the game's own size too: the SDK's
// Restart starts the title again in this process, with the last start's shape still set.
void Present(math::Size size) {
  const std::string shape = math::PresentAspect(size);
  if (auto result = rex::GetSettingsRegistry().SetText("gpu.xenos.present_aspect", shape); !result) {
    REXLOG_WARN("[widescreen] could not set gpu.xenos.present_aspect to {}", shape);
  }
}

}  // namespace

math::Size BackBufferSize(uint32_t width, uint32_t height) {
  // HUD position (harmony.hud_placement), read once with the picture shape: anything but "middle" is the default edges
  {
    auto* settings = harmony::Settings();
    SetHudEdges(!settings || settings->harmony.hud_placement.Get() != "middle");
    g_screen.stretched.store(SettingText("gpu.xenos.present_scaling") == "stretch", std::memory_order_relaxed);
  }
  const std::string setting = AspectSetting();
  const bool deck = setting == "auto" && IsSteamDeck();
  const math::Size window = setting == "auto" && !deck ? WindowShape() : math::Size{};
  const math::Choice choice = math::Choose(setting, deck, window, width, height);
  if (setting == "auto" && !deck) {
    REXLOG_INFO("[widescreen] Picture shape auto: the window is {}x{}", window.width, window.height);
  }
  if (const math::Screen s = GetScreen(); s.width) {
    REXLOG_INFO("[widescreen] the app's window {}x{}, margins {} and {}, camera cut-out: {}", s.width, s.height, s.margin_x,
                s.margin_y, HasCamera());
  }
  if (!choice.changed) {
    SetPicture(0, 0, false);
    Present({width, height});
    return {width, height};
  }
  if (choice.exact && !math::FitsEdram(choice.size.width, choice.size.height)) {
    REXLOG_WARN("[widescreen] {}x{} is too big for the game's EDRAM tiling: the bottom rows will show a copy of "
                "the top", choice.size.width, choice.size.height);
  }
  REXLOG_INFO("[widescreen] back buffer {}x{} -> {}x{} ({})", width, height, choice.size.width, choice.size.height,
              setting);
  SetPicture(choice.size.width, choice.size.height, true);
  const math::Frame frame = Frame();
  REXLOG_INFO("[widescreen] UI layers: {:.0f}x{:.0f} units instead of 1920x1080; HUD at the {}", frame.width,
              frame.height, HudEdges() ? "screen edges" : "middle 16:9 area");
  Present(choice.size);
  return choice.size;
}

}  // namespace harmony::widescreen

#if defined(__ANDROID__)
// HoD Tools' tools/recompfork/android/java/dev/openhod/app/GameActivity.java: called on the app's own thread before the
// game's main starts and with every change of the screen after that. Sizes in pixels, the bars beside the camera
// (harmony.camera_area = bars) taken off already.
extern "C" JNIEXPORT void JNICALL Java_dev_openhod_app_GameActivity_nativeScreen(JNIEnv*, jclass, jint width, jint height,
                                                                                 jint margin_x, jint margin_y,
                                                                                 jboolean camera) {
  if (width <= 0 || height <= 0) return;
  const auto pixels = [](jint v) { return static_cast<uint32_t>(v > 0 ? v : 0); };
  harmony::widescreen::SetScreen({pixels(width), pixels(height), pixels(margin_x), pixels(margin_y)}, camera != JNI_FALSE);
}
#endif
