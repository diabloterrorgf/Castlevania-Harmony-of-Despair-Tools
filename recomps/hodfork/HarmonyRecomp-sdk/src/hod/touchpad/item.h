// OpenHoD: the touch controls' ITEM button: one tap uses the item (touchpad.h; HoD Map Editor docs/research/ANDROID_TOUCH_CONTROLS.md §2).
//
// On a pad an item takes two buttons, and the second one only counts at the right time [code: ITEM_EVENTS_RE.md §1.1]:
//   - the item button (action 5 of the game's map, LT) held: sub_82448F08 makes the use prompt (player +2968 its handle);
//   - the prompt takes the press of the confirm button (action 7, RT; sub_825A0970) only when it is all there: the float
//     *(prompt +12) +128 has come to 0.2 (sub_825A00C0);
//   - the use itself comes in the next frame, and only while the item button is still held;
//   - then the prompt closes for 0.2 s (the byte at *(prompt +12) +393 is 3; sub_825A00E8) and a new one opens for 0.2 s. The game
//     takes no confirm press in that time, from a pad or from here: a tap then uses nothing, and nothing is kept for later.
// So this holds the first, looks at the prompt in every frame, presses the second in the first frame that takes it, and lets go of
// both. The two are pressed after the player's own mapping (controller_remap.cpp), on the buttons the game's map names.
#pragma once

#include <cstdint>

namespace hod::touchpad {

enum class Prompt : uint8_t { kNone, kOpening, kReady, kClosing };

class ItemPress {
 public:
  // Which of the two is held in the frame that comes.
  struct Out {
    bool item = false, confirm = false;
    bool operator==(const Out&) const = default;
  };

  static constexpr int kPressFrames = 3;     // the confirm button is down for so long: the game reads the pad once a frame
  static constexpr int kAfterFrames = 6;     // and the item button after it: the use comes a frame later
  static constexpr double kNoPrompt = 0.6;   // s without a prompt: nothing to use (none worn, none left, the player is hurt)
  static constexpr double kNotReady = 2.0;   // s with one that never gets ready

  // Once in every frame of a played stage. taps: counts the button's presses; now: seconds, of any clock.
  Out Step(uint32_t taps, Prompt prompt, double now) {
    if (step_ == Step_::kIdle) {
      if (taps == taps_) return {};
      step_ = Step_::kWait, since_ = now, open_ = taken_ = false;
    }
    taps_ = taps;   // (another tap meanwhile is the same wish)
    if (open_ && prompt == Prompt::kClosing) taken_ = true;
    switch (step_) {
      case Step_::kWait:
        if (prompt == Prompt::kReady || prompt == Prompt::kClosing) {   // (closing: pressed as on a pad, and the game ignores it)
          step_ = Step_::kPress, left_ = kPressFrames, open_ = prompt == Prompt::kReady;
          break;
        }
        if (now - since_ > (prompt == Prompt::kNone ? kNoPrompt : kNotReady)) return Stop();
        return {true, false};
      case Step_::kPress:
        if (--left_ > 0) break;
        step_ = Step_::kAfter, left_ = kAfterFrames;
        return {true, false};
      case Step_::kAfter:
        if (--left_ > 0) return {true, false};
        return Stop();
      default:
        return {};
    }
    return {true, true};
  }
  // No stage any more: a tap from before is forgotten.
  void Reset(uint32_t taps) { taps_ = taps, step_ = Step_::kIdle; }
  bool Busy() const { return step_ != Step_::kIdle; }
  // The game took the press of the last tap: its open prompt closed after it.
  bool Taken() const { return taken_; }

 private:
  enum class Step_ : uint8_t { kIdle, kWait, kPress, kAfter };
  Out Stop() { return step_ = Step_::kIdle, Out{}; }

  Step_ step_ = Step_::kIdle;
  uint32_t taps_ = 0;
  int left_ = 0;
  double since_ = 0;
  bool open_ = false, taken_ = false;
};

// The pad's button for one of the game's physical buttons (0 A, 1 B, 2 X, 3 Y, 4 LB, 5 RB, 6 LT, 7 RT, 8 BACK, as its nine-byte
// map has them): pad bits, LT 0x10000, RT 0x20000. 0: none.
inline constexpr uint32_t PadBits(uint8_t button) {
  constexpr uint32_t kBits[] = {0x1000, 0x2000, 0x4000, 0x8000, 0x100, 0x200, 0x10000, 0x20000, 0x20};
  return button < 9 ? kBits[button] : 0;
}
inline constexpr uint32_t kItemAction = 5, kConfirmAction = 7;

// Both on a pad. extra: PadBits.
inline void Press(uint32_t extra, uint16_t* buttons, uint8_t* lt, uint8_t* rt) {
  *buttons |= static_cast<uint16_t>(extra);
  if (extra & 0x10000) *lt = 255;
  if (extra & 0x20000) *rt = 255;
}

}  // namespace hod::touchpad
