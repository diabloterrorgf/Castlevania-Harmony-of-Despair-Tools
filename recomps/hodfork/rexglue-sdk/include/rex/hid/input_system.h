/**
 * @file        hid/input_system.h
 *
 * @copyright   Copyright (c) 2026 Tom Clay <tomc@tctechstuff.com>
 *              All rights reserved.
 *
 * @license     BSD 3-Clause License
 *              See LICENSE file in the project root for full license text.
 */

#pragma once

#include <functional>
#include <memory>
#include <span>
#include <string>
#include <string_view>

#include <rex/hid/binding.h>
#include <rex/input_keys.h>
#include <rex/hid/pad.h>
#include <rex/module.h>
#include <rex/platform.h>
#include <rex/result.h>
#include <rex/setting.h>
#include <rex/settings_registry.h>
#include <rex/types.h>
#include <rex/utility.h>

namespace rex::hid {

class REX_HID_API InputSettings final : public SettingOwner {
 public:
  InputSettings();

  REX_SETTING(std::string, drivers, "sdl3", "Input drivers in priority order, comma separated",
              kInitOnly);
  // HoD fork: on Android every pad feeds user 0 by default. A phone plays one player, and Android
  // lists input devices of its own as pads (the emulator's keyboard, remotes), which would take
  // user 0 from the pad the player holds.
  REX_SETTING(bool, shared_pads, REX_PLATFORM_ANDROID != 0, "Every pad feeds user 0", kInitOnly);
  // HoD fork (FORK_SDK_NEWEST.md P5): one game copy per pad on one PC.
  REX_SETTING(u32, only_pad, 0,
              "Only this pad (1-4: its XInput slot, else its connection order) feeds user 0 and "
              "other pads are ignored; 0 = every pad. Wins over shared_pads",
              Range{0, 4}, kInitOnly);
  REX_SETTING(bool, vibration, true, "Allow vibration");
  REX_SETTING(bool, guide_button, false, "Pass the guide button to the title");
  REX_SETTING(bool, background_input, false,
              "Pads deliver input while the window does not have focus");
  REX_SETTING(f64, left_stick_deadzone, 0.0, "Left stick deadzone", Range{0.0, 0.99});
  REX_SETTING(f64, right_stick_deadzone, 0.0, "Right stick deadzone", Range{0.0, 0.99});
  REX_SETTING(bool, mnk_mode, false, "Keyboard and mouse act as a pad");
  REX_SETTING(bool, mnk_mouse, false, "The mouse moves the right stick");
  REX_SETTING(f64, mnk_sensitivity, 1.0, "Mouse to stick sensitivity", Range{0.01, 100.0});
  REX_SETTING(bool, mnk_passthrough, false, "Keys reach the title as keystrokes");
};

/**
 * Merges the selected drivers into four users. A pad seen by two drivers
 * counts once, from the driver listed first in hid.drivers. User 0 always has a pad, a neutral
 * one when nothing else is present. Without focus or input capture the keyboard and mouse source
 * reads neutral. Without focus the pads read neutral unless background_input is on.
 * AcquireUIBlock makes every user neutral. Any thread.
 *
 * HoD fork: version 11 since InputSettings (GetSettings) gained only_pad, 12 since SetPadPassFilter; upstream v0.14 is 9.
 */
REX_DECLARE_INTERFACE(IInputSystem, 12)
  static constexpr u32 kMaxUsers = 4;

  /** The user value for GetKeystroke that takes a keystroke from any user. */
  static constexpr u32 kAnyUser = 0xFF;

  struct PadReading {
    u32 packet = 0; /**< Increases whenever the state changes. */
    /**
     * After deadzone and guide masking. Neutral during a UI block, for a pad without focus unless
     * background_input is on, and for the keyboard and mouse source without focus or capture.
     */
    PadState state;
  };

  virtual InputSettings& GetSettings() = 0;

  /**
   * Reads a user's pad.
   *
   * @param user Slot 0 to 3.
   * @return The reading, or kNotFound when no pad is assigned to the user.
   */
  [[nodiscard]] virtual Result<PadReading> GetState(u32 user) = 0;

  /**
   * Reads a user's pad for the title (XamInputGetState): the latest state, plus what happened since
   * the title's last read. A button or d-pad direction pressed and released between two reads shows
   * for that one read, so a tap shorter than a frame and a quick diagonal are not lost. A button the
   * last read reported held that was released and pressed again since reads released now and held
   * on the next read. Nothing is queued: input older than the last read is never returned. Use it
   * only on the title's read path; GetState, TakePadPresses and the UI do not consume it.
   *
   * @param user Slot 0 to 3.
   * @return The reading (its packet advances whenever the result differs), or kNotFound.
   */
  [[nodiscard]] virtual Result<PadReading> GetTitleState(u32 user) = 0;

  /**
   * Returns the pad buttons that went down since the last call, and clears them. A press and
   * release between two reads is kept. Guide masking and shared_pads follow GetState. While a UI
   * block is held the result is 0 and the presses made then are dropped. One consumer takes them.
   *
   * @param user Slot 0 to 3.
   * @return The button bits of PadButton, or kNotFound when no pad is assigned to the user.
   */
  [[nodiscard]] virtual Result<u16> TakePadPresses(u32 user) = 0;

  /** Rewrites one pad's state for a user (see SetPadFilter). */
  using PadFilter = std::function<void(u32 user, PadState& state)>;

  /**
   * Sets a filter that rewrites each pad's state before any reader sees it, for button remapping.
   * Keyboard and mouse are not filtered: they have their own bindings. The presses kept between
   * reads go through it too, as a state holding only those buttons, so it must map buttons alone,
   * as a quick, pure function of its arguments; it runs under the input lock and must not call
   * back into the input system. An empty function removes it. Any thread.
   */
  virtual void SetPadFilter(PadFilter filter) = 0;

  /** Which of a read's calls a pass filter sees (see SetPadPassFilter). */
  enum class PadFilterPass : u8 {
    kState = 0,     // the device's current state: once per device per read
    kPresses = 1,   // the buttons pressed since the last read, as a state holding only those buttons
    kExtremes = 2,  // the analog extremes since the last read, buttons 0
  };
  struct PadFilterCall {
    u32 user = 0;
    PadFilterPass pass = PadFilterPass::kState;
    bool keyboard_mouse = false;  // the keyboard-and-mouse pad (its binds already applied)
    // The device read (its source in the top byte, the driver's id below): unique while it stays
    // connected. A user may read several (shared pads, the idle pad, the keyboard pad), so a filter
    // keeping state between reads keeps it per device.
    u64 device = 0;
  };
  /** Rewrites one device's state for a user, knowing which call of the read it is. */
  using PadPassFilter = std::function<void(const PadFilterCall& call, PadState& state)>;

  /**
   * Sets a second filter that runs after the pad filter on every call of a read, for every source
   * including the keyboard-and-mouse pad, and is told which call it is. So a filter that keeps state
   * between reads (a chord that holds back a button) can update it from the state call alone and
   * only mask on the others. Same rules as SetPadFilter otherwise: quick, under the input lock, no
   * calls back into the input system. An empty function removes it. Any thread. (HoD fork.)
   */
  virtual void SetPadPassFilter(PadPassFilter filter) = 0;

  /**
   * Returns the buttons held on every user's pads, read past a UI block, so a dialog can be
   * navigated with a pad. After deadzone, guide masking and the pad filter; neutral without focus
   * unless background_input is on. Takes nothing from the title's reads. Any thread.
   */
  [[nodiscard]] virtual u16 GetUIPadButtons() = 0;

  /**
   * Returns the capabilities of a user's pad, with the guide bit cleared when guide_button is off,
   * or kNotFound.
   *
   * @param user Slot 0 to 3.
   */
  [[nodiscard]] virtual Result<PadCapabilities> GetCapabilities(u32 user) = 0;

  /**
   * Sets a user's motors. Sends zero speeds while vibration is off.
   *
   * @param user Slot 0 to 3.
   * @return Ok, or an error when no pad is assigned to the user.
   */
  [[nodiscard]] virtual Result<void> SetVibration(u32 user, const PadVibration& motors) = 0;

  /**
   * Takes the next keystroke.
   *
   * @param user 0 to 3, or kAnyUser.
   * @param sources The devices to take it from: kPad for controller keys, kKeyboard for keyboard
   * and chatpad text. A keystroke from a device left out stays queued.
   * @return The keystroke, or kNotFound when none is waiting.
   */
  [[nodiscard]] virtual Result<PadKeystroke> GetKeystroke(u32 user, KeystrokeSource sources) = 0;

  /**
   * Returns which pad a user holds, or kNotFound.
   *
   * @param user Slot 0 to 3.
   */
  [[nodiscard]] virtual Result<PadInfo> GetPadInfo(u32 user) = 0;

  /**
   * Calls a function when a user's pad connects or disconnects, on the detecting thread with no
   * lock held.
   *
   * @param fn Receives the user and whether a pad is now connected.
   * @return The guard, destroyed to stop the calls and wait for one in progress.
   */
  [[nodiscard]] virtual ScopeGuard OnConnectionChange(
      MoveOnlyFunction<void(u32 user, bool connected)> fn) = 0;

  /**
   * Hides pads from the title while a dialog or debug window is open. Calls nest.
   */
  virtual void AcquireUIBlock() = 0;

  virtual void ReleaseUIBlock() = 0;

  virtual bool IsKeyDown(VirtualKey key) const = 0;

  virtual bool IsAnyKeyDown() const = 0;

  virtual KeyModifiers GetModifiers() const = 0;

  /**
   * @return The pointer position and the window size.
   */
  virtual PointerState GetPointer() const = 0;

  virtual bool IsButtonDown(MouseButton button) const = 0;

  virtual bool IsAnyButtonDown() const = 0;

  /** Reports whether the pointer moved since the last call, and clears it. */
  virtual bool TakePointerMoved() = 0;

  /**
   * Returns the motion since the last call, and clears it.
   */
  virtual PointerDelta TakeMotion() = 0;

  /**
   * Returns the motion since the last TakeMotion.
   */
  virtual PointerDelta PeekMotion() const = 0;

  /**
   * Returns the wheel turns since the last call, and clears them, positive away from the player.
   */
  virtual i32 TakeWheel() = 0;

  virtual i32 GetWheel() const = 0;

  /**
   * Sets the pointer mode. The UI system applies it on the UI thread.
   */
  virtual void SetPointerMode(PointerMode mode) = 0;

  /**
   * Receives a window event from the UI system.
   *
   * @param event The event, which the call may change.
   */
  virtual void OnInputEvent(InputEvent& event) = 0;

  virtual void SetInputCaptured(bool captured) = 0;

  /**
   * Returns the pointer mode the UI applies.
   */
  virtual PointerMode GetPointerModeToApply() const = 0;

  /**
   * Sets the function called when the pointer mode to apply may have changed, replacing the earlier
   * one.
   *
   * @return The guard, destroyed to remove the listener and wait for a call in progress.
   */
  [[nodiscard]] virtual ScopeGuard SetPointerModeListener(MoveOnlyFunction<void()> listener) = 0;

  /**
   * Returns the 25 bindings of the hid.keybind_* settings, in button and stick order, used on the
   * UI thread.
   */
  virtual hid::IBindingSet& GetKeyBindings() = 0;

  /**
   * Creates an unregistered set of the bindings the application declares.
   *
   * @param configs The bindings, addressed by index. The descriptions must outlive the set.
   * @param scope The setting scope, a name without a dot.
   * @return The set, which must not outlive the input system.
   */
  [[nodiscard]] virtual std::unique_ptr<hid::IBindingSet> CreateBindingSet(
      std::span<const hid::BindingConfig> configs, std::string_view scope) = 0;

  /**
   * Creates a capture of the next keyboard or mouse input for a binding.
   *
   * @param config How the capture is canceled.
   * @return The capture, which must not outlive the input system.
   */
  [[nodiscard]] virtual std::unique_ptr<hid::IKeyCapture> CreateKeyCapture(
      hid::KeyCaptureConfig config) = 0;

  /**
   * Parses the text of a key chord such as "Ctrl+F3".
   *
   * @return The chord, or the reason the text does not parse.
   */
  [[nodiscard]] virtual Result<KeyChord> ParseKeyChord(std::string_view text) const = 0;

  /**
   * Writes a key chord as text, the form ParseKeyChord reads.
   *
   * @return The text, empty for a chord with no key.
   */
  [[nodiscard]] virtual std::string FormatKeyChord(KeyChord chord) const = 0;

  /**
   * Parses a key name.
   *
   * @param name A key name such as "F3", "Backtick", "A" or "Escape".
   * @return The key, or VirtualKey::kNone for an unknown name.
   */
  [[nodiscard]] virtual VirtualKey ParseVirtualKey(std::string_view name) const = 0;

  /**
   * @return The name ParseVirtualKey accepts, or empty for a key with no name.
   */
  [[nodiscard]] virtual std::string VirtualKeyToString(VirtualKey key) const = 0;

  /**
   * Parses one input such as "Shift+W", "LMB", "WheelUp", "PadA" or "LStick". Key text follows
   * ParseKeyChord and pad names take no modifiers. Names are case sensitive.
   *
   * @return The source, or ErrorCategory::kConfig naming text when it is empty or names nothing.
   */
  [[nodiscard]] virtual Result<InputSource> ParseInputSource(std::string_view text) const = 0;

  /**
   * Writes a source as binding text, modifiers in the order Shift, Ctrl, Alt and then the name.
   *
   * @return The text ParseInputSource reads back, or empty when the source names nothing.
   */
  [[nodiscard]] virtual std::string InputSourceToString(const InputSource& source) const = 0;
};

}  // namespace rex::hid

/**
 * Returns the input system of the running app, the pointer REX_INTERFACE(::rex::hid::IInputSystem)
 * returns.
 *
 * @return The system, or null when the app has none.
 *
 * @code
 * if (rex::hid::IInputSystem* input = REX_INPUT()) {
 *   const bool down = input->IsAnyKeyDown();
 * }
 * @endcode
 */
#define REX_INPUT() REX_INTERFACE(::rex::hid::IInputSystem)
