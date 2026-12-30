/**
 * @file        ui/ui_system.h
 * @brief       UI system, overlays and dialogs
 *
 * @copyright   Copyright (c) 2026 Tom Clay <tomc@tctechstuff.com>
 *              All rights reserved.
 *
 * @license     BSD 3-Clause License
 *              See LICENSE file in the project root for full license text.
 *
 * @modified    Tom Clay, 2026 - Adapted for ReXGlue runtime
 * @remarks     Parts derived from Xenia (Ben Vanik, 2022).
 */

#pragma once

#include <filesystem>
#include <memory>
#include <span>
#include <string>
#include <string_view>
#include <vector>

#include <rex/platform.h>
#include <rex/input_keys.h>
#include <rex/module.h>
#include <rex/ui/dialog.h>
#include <rex/ui/overlay_layer.h>
#include <rex/platform/locale.h>
#include <rex/platform/native_window.h>
#include <rex/ui/window.h>
#include <rex/ui/ui_event.h>
#include <rex/utility.h>
#include <rex/result.h>
#include <rex/setting.h>
#include <rex/settings_registry.h>
#include <rex/title.h>
#include <rex/types.h>
#include <rex/overlay_renderer.h>

namespace rex::ui {

class IUISystem;

/**
 * One hotkey a program adds (OpenHoD fork F8a: these replace the ImGui overlays). The name sets its
 * setting ui.bind.<name>, which the player can rebind.
 */
struct HotkeyConfig {
  std::string_view name; /**< Unique name. */
  KeyChord default_key;  /**< Default chord, kNone registers the setting with no chord. */
  /** Runs on the UI thread when the chord is pressed (not while a prompt takes the keys). */
  void (*action)(IUISystem& ui);
};

class REX_UI_API UISettings final : public SettingOwner {
 public:
  UISettings();

  REX_SETTING(std::string, driver, "sdl3",
              "UI driver, none for headless in an app that does not require a UI", kInitOnly);
  REX_SETTING(std::string, title, "", "Window title, the app name when empty");
  REX_SETTING(i32, window_width, 0, "Window width, 0 for the video mode width", Range{0, 16384});
  REX_SETTING(i32, window_height, 0, "Window height, 0 for the video mode height", Range{0, 16384});
  REX_SETTING(bool, fullscreen, true, "Fullscreen");
  REX_SETTING(bool, fullscreen_exclusive, false, "Exclusive fullscreen");
  REX_SETTING(i32, monitor, 0, "Display to open on", Range{0, 16});
  REX_SETTING(i32, min_width, 0, "Smallest window width", Range{0, 16384});
  REX_SETTING(i32, min_height, 0, "Smallest window height", Range{0, 16384});
  REX_SETTING(std::string, aspect_ratio, "stretch", "Window shape",
              Allowed("stretch", "4:3", "5:4", "3:2", "16:10", "16:9", "21:9", "32:9"));
  REX_SETTING(std::string, resolution, "",
              "Video mode preset or WxH, empty to use the ui.video_mode_* settings");
  REX_SETTING(i32, video_mode_width, 1280, "Video mode width the title sees", Range{640, 4095},
              kRequiresRestart);
  REX_SETTING(i32, video_mode_height, 720, "Video mode height the title sees", Range{480, 4095},
              kRequiresRestart);
  REX_SETTING(f64, video_mode_refresh_rate, 60.0, "Refresh rate the title sees", Range{24.0, 240.0},
              kRequiresRestart);
  REX_SETTING(f64, cursor_timeout, 0.0,
              "Seconds before an idle cursor hides. When 0, the cursor never hides",
              Range{0.0, 3600.0});
};

/**
 * Owns the window, the UI thread and frame loop, the hotkeys, prompts, notices and message boxes.
 * Prompts, notices and the corner line are drawn by the SDK's native overlay: the OpenHoD fork has
 * no Dear ImGui (F8a), so there are no ImGui dialogs or debug/console/settings overlays. With no
 * driver, or a driver with no display, it is headless. The frame loop runs, message boxes only log
 * and prompts cancel at once.
 *
 * Window calls belong on the UI thread. Calls marked "any thread" are safe everywhere.
 */
REX_DECLARE_INTERFACE(IUISystem, 10)
/** Returns the player's UI settings. */
  virtual UISettings& GetSettings() = 0;

  /**
   * Reports whether there is no display. Any thread.
   *
   * @return True with no driver or a driver with no display.
   */
  virtual bool IsHeadless() const = 0;

  /** Reports whether the window is open. Any thread. */
  virtual bool HasWindow() const = 0;

  /**
   * Reports whether the window has focus. Any thread.
   *
   * @return True when it does, false when headless.
   */
  virtual bool IsFocused() const = 0;

  /** Returns the video mode built from ui.resolution and ui.video_mode_*. Any thread. */
  virtual VideoMode GetVideoMode() const = 0;

  /**
   * Returns the window's native handles, for a project that presents with its own renderer, or
   * kNotFound when the window is not open.
   */
  [[nodiscard]] virtual Result<NativeWindow> GetNativeWindow() const = 0;

  virtual void RaiseWindow() = 0;

  /**
   * Sizes the window from the ui.window_*, ui.resolution and ui.video_mode_* settings again,
   * even when they hold the size the window last took from them. Does nothing without a window.
   * Any thread.
   */
  virtual void ApplyWindowSize() = 0;

  /** Reports whether the caller is on the UI thread. Any thread. */
  virtual bool IsUIThread() const = 0;

  /** Queues a function to run on the UI thread between frames. Any thread. */
  virtual void PostTask(MoveOnlyFunction<void()> fn) = 0;

  /**
   * Runs a function on the UI thread and waits for it, at once when already there. Any thread.
   *
   * @return False when the function did not run, because the UI system stopped or the calling
   * thread runs a setting change function.
   */
  [[nodiscard]] virtual bool RunSynchronous(MoveOnlyFunction<void()> fn) = 0;

  /**
   * Adds a listener for window and device events.
   *
   * @param listener The listener, which must outlive the returned guard.
   * @return The guard. Destroying it removes the listener and waits for a delivery in progress.
   */
  [[nodiscard]] virtual ScopeGuard AddEventListener(IUIEventListener& listener) = 0;

  /**
   * Adds hotkeys and registers their ui.bind.<name> settings. Needs the window.
   *
   * @return Ok, or an error when a name is already added or no window is open.
   */
  [[nodiscard]] virtual Result<void> AddHotkeys(std::span<const HotkeyConfig> hotkeys) = 0;

  /**
   * True when the UI holds the input block for a prompt. Any thread.
   *
   * @return True while the block is held.
   */
  [[nodiscard]] virtual bool IsExclusiveInputActive() const = 0;

  /** Reports whether any prompt is open. Any thread. */
  virtual bool HasDialogs() const = 0;

  /**
   * Builds one native overlay frame on the UI thread and has the renderer draw it on the calling
   * thread.
   * Called once per presented frame. Any thread. Builds no frame while a title unloads.
   */
  virtual void DrawOverlays(IOverlayRenderer& renderer) = 0;

  /**
   * Logs a message and shows it in a message box until the player closes it. With a window the
   * driver shows the box. While headless the box comes from rex::ShowMessageBox, with the heading
   * and the body joined by a blank line, unless ui.driver is none, which shows no box. Any thread.
   *
   * @param type Information, warning or error.
   * @param heading The title of the message.
   * @param body The text of the message.
   */
  virtual void ShowMessage(MessageType type, std::string_view heading, std::string_view body) = 0;

  /**
   * Shows a message box with buttons and waits for a choice. Any thread.
   *
   * @param config The text and the buttons.
   * @return The index of the button chosen, or an error when headless or closed without a choice.
   */
  [[nodiscard]] virtual Result<u32> ShowChoice(const ui::ChoiceConfig& config) = 0;

  /**
   * Shows the host's open or save dialog and waits. Any thread.
   *
   * @param config The mode, filters and start folder.
   * @return The paths chosen, empty when canceled, or an error when headless.
   */
  [[nodiscard]] virtual Result<std::vector<std::filesystem::path>> ShowFileDialog(
      const ui::FileDialogConfig& config) = 0;

  /**
   * Shows a prompt drawn in the window, such as a title's keyboard. Returns at once. Any thread.
   *
   * @param config The text, buttons and text input.
   * @param done Called once on the UI thread with the answer, canceled when there is no window or
   *        when CancelPrompts runs.
   */
  virtual void ShowPrompt(ui::PromptConfig config,
                          MoveOnlyFunction<void(ui::PromptResult)> done) = 0;

  /** Cancels every open prompt. Any thread. */
  virtual void CancelPrompts() = 0;

  /**
   * Shows a notice (a toast) at the bottom of the window for a while, drawn by the native
   * overlay (OpenHoD fork, F8a). At most four show; a fifth drops the oldest. Any thread.
   *
   * @param text The text, wrapped to the window.
   * @param seconds How long it shows, at least half a second.
   */
  virtual void PostNotice(std::string text, f64 seconds) = 0;

  /**
   * Sets the corner text line (top left, such as an FPS counter), drawn by the native overlay.
   * Any thread.
   *
   * @param provider Called on the UI thread once per presented frame for the line's text (empty
   *        shows nothing); null removes the line.
   */
  virtual void SetCornerText(MoveOnlyFunction<std::string()> provider) = 0;

  /**
   * Sets the program's layer in the native overlay (OpenHoD fork, v9): quads drawn over the game
   * and under the corner line, progress lines, notices and prompts. Any thread.
   *
   * @param provider Called on the UI thread once per presented frame with an empty LayerFrame
   *        (window and picture filled in) to add the frame's quads; null removes the layer. While
   *        one is set the overlay frame is built every frame.
   */
  virtual void SetLayerProvider(MoveOnlyFunction<void(LayerFrame&)> provider) = 0;

  /**
   * Puts text on the host's clipboard (OpenHoD fork, v10). Does nothing when headless. Any thread; the text is there once
   * the UI thread has run its tasks.
   */
  virtual void SetClipboardText(std::string text) = 0;

  /**
   * @return The displays, empty when headless.
   */
  virtual std::vector<ui::Monitor> GetDisplays() = 0;

  /**
   * Lists the host's preferred locales, most preferred first. Any thread.
   *
   * @return The locales, empty when headless.
   */
  virtual std::vector<platform::HostLocale> GetPreferredLocales() = 0;
};

}  // namespace rex::ui

/**
 * Returns the UI system of the running app, the pointer REX_INTERFACE(::rex::ui::IUISystem)
 * returns.
 *
 * @return The system, or null when the app has none.
 *
 * @code
 * if (rex::ui::IUISystem* ui = REX_UI()) {
 *   ui->PostNotice("Ping", 3.0);
 * }
 * @endcode
 */
#define REX_UI() REX_INTERFACE(::rex::ui::IUISystem)
