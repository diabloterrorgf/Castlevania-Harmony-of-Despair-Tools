/**
 * @file        hid/input_driver.h
 * @brief       Input driver interface
 *
 * @copyright   Copyright (c) 2026 Tom Clay <tomc@tctechstuff.com>
 *              All rights reserved.
 *
 * @license     BSD 3-Clause License
 *              See LICENSE file in the project root for full license text.
 */

#pragma once

#include <vector>

#include <rex/driver.h>
#include <rex/hid/pad.h>
#include <rex/memory/host.h>
#include <rex/result.h>
#include <rex/types.h>

namespace rex::hid {

/** The memory tag of input devices, named "HID". */
inline constexpr memory::Tag kHID{6};

/**
 * A source of pads that reports devices and their raw state, with the guide button and no deadzone
 * or masking. InputSystem makes one call at a time, from any thread. Its layout is versioned by
 * IDriverModule: a change here bumps that version.
 */
class IInputDriver : public IDriver {
 public:
  /** Returns a counter that changes whenever a pad connects or disconnects. */
  virtual u64 GetDeviceRevision() const = 0;

  /**
   * Lists the connected pads.
   *
   * @param out Cleared, then filled.
   */
  virtual void EnumerateDevices(std::vector<PadDevice>& out) = 0;

  /**
   * Reads a pad.
   *
   * @return The raw state, or kNotFound when it disconnected.
   */
  [[nodiscard]] virtual Result<PadState> GetDeviceState(PadDeviceID id) = 0;

  /** Returns what a pad has, guide included, or kNotFound. */
  [[nodiscard]] virtual Result<PadCapabilities> GetDeviceCapabilities(PadDeviceID id) = 0;

  /**
   * Sets a pad's motors.
   *
   * @return Ok, or kNotFound.
   */
  [[nodiscard]] virtual Result<void> SetDeviceVibration(PadDeviceID id,
                                                        const PadVibration& vibration) = 0;

  /**
   * Returns the buttons of a pad that went down since the last call, and clears them. A driver that
   * sees a press between two reads reports it here. The default reports none, and InputSystem then
   * finds the presses from the levels GetDeviceState returns.
   *
   * @param id The pad.
   * @return The PadButton bits, 0 when none or the pad is gone.
   */
  [[nodiscard]] virtual u16 TakeDevicePresses(PadDeviceID id) {
    static_cast<void>(id);
    return 0;
  }

  /**
   * Returns the most extreme stick and trigger samples of a pad since the last call, and clears
   * them: per stick the sample farthest from the centre, per trigger the highest. A driver that sees
   * samples between two reads reports them here, so a flick that is back in the deadzone by the next
   * read still reaches the title. The default reports none. Buttons in out are not used.
   *
   * @param id The pad.
   * @param out Set to the extremes when the call returns true.
   * @return False when the driver keeps none, or the pad is gone.
   */
  [[nodiscard]] virtual bool TakeDeviceExtremes(PadDeviceID id, PadState& out) {
    static_cast<void>(id);
    static_cast<void>(out);
    return false;
  }
};

/**
 * Folds a sample into a running set of extremes (see IInputDriver::TakeDeviceExtremes): each stick
 * keeps the sample farthest from the centre, each trigger its highest value.
 */
inline void AccumulateExtremes(PadState& extremes, const PadState& sample) {
  const auto reach = [](i16 x, i16 y) { return i64{x} * x + i64{y} * y; };
  if (reach(sample.thumb_lx, sample.thumb_ly) > reach(extremes.thumb_lx, extremes.thumb_ly)) {
    extremes.thumb_lx = sample.thumb_lx;
    extremes.thumb_ly = sample.thumb_ly;
  }
  if (reach(sample.thumb_rx, sample.thumb_ry) > reach(extremes.thumb_rx, extremes.thumb_ry)) {
    extremes.thumb_rx = sample.thumb_rx;
    extremes.thumb_ry = sample.thumb_ry;
  }
  if (sample.left_trigger > extremes.left_trigger) {
    extremes.left_trigger = sample.left_trigger;
  }
  if (sample.right_trigger > extremes.right_trigger) {
    extremes.right_trigger = sample.right_trigger;
  }
}

}  // namespace rex::hid
