/**
 * @file        ui/prompt.h
 *
 * @copyright   Copyright (c) 2026 Tom Clay <tomc@tctechstuff.com>
 *              All rights reserved.
 *
 * @license     BSD 3-Clause License
 *              See LICENSE file in the project root for full license text.
 *
 * @modified    OpenHoD fork F8a, 2026 - the prompt is drawn by the native overlay, not ImGui
 */

#pragma once

#include <concepts>
#include <string>
#include <string_view>
#include <type_traits>
#include <vector>

#include <rex/input_keys.h>
#include <rex/types.h>
#include <rex/ui/dialog.h>
#include <rex/utility.h>

#include "ui/native/native_draw.h"

namespace rex::ui {

class PromptDone : public rex::MoveOnly {
 public:
  PromptDone() = default;

  template <typename F>
    requires(!std::same_as<std::remove_cvref_t<F>, PromptDone> && std::invocable<F&, PromptResult>)
  PromptDone(F&& done) : done_(std::forward<F>(done)) {}

  PromptDone(PromptDone&& other) noexcept : done_(std::move(other.done_)) { other.done_ = nullptr; }

  PromptDone& operator=(PromptDone&& other) noexcept {
    if (this != &other) {
      (*this)(PromptResult{});
      done_ = std::move(other.done_);
      other.done_ = nullptr;
    }
    return *this;
  }

  ~PromptDone() { (*this)(PromptResult{}); }

  void operator()(PromptResult result) {
    if (!done_) {
      return;
    }
    auto done = std::move(done_);
    done_ = nullptr;
    done(std::move(result));
  }

  explicit operator bool() const { return static_cast<bool>(done_); }

 private:
  rex::MoveOnlyFunction<void(PromptResult)> done_;
};

/**
 * A message box or keyboard prompt of the native overlay. It holds its answer state, lays itself
 * out and draws into a native DrawList; NativeOverlay routes the keys, the pad and the pointer to
 * the top prompt. UI thread only.
 *
 * Keys: arrows/Tab move the button focus, Enter or Space presses the focused button, Escape picks
 * the last one. Pad: D-pad and shoulders move the focus, A presses the focused button, B picks
 * the last button ("No"/"Cancel", as the console's message box does; HarmonyRecomp SDK change 16).
 * A text prompt takes typed characters, Backspace/Delete/arrows/Home/End and pasted text; Enter
 * accepts, Escape cancels; pad B leaves it alone (the console keyboard's B is backspace).
 */
class PromptDialog final {
 public:
  PromptDialog(PromptConfig config, PromptDone done);
  ~PromptDialog();
  PromptDialog(const PromptDialog&) = delete;
  PromptDialog& operator=(const PromptDialog&) = delete;

  bool IsTextInput() const { return config_.text_input; }
  /** True once answered or cancelled. */
  bool IsDone() const { return done_called_; }
  const std::string& GetTitle() const { return config_.title; }
  const std::vector<std::string>& GetButtons() const { return buttons_; }
  u32 GetFocus() const { return focus_; }
  std::string GetText() const;
  u32 GetCaret() const { return caret_; }

  /** Answers with a button (a text prompt's button 1 cancels). */
  void Choose(u32 button);
  /** Completes cancelled. */
  void Cancel();

  /** A key went down (or repeated). True when the prompt used it. */
  bool OnKey(VirtualKey key, KeyModifiers modifiers);
  /** A typed character. True when it went into the text. */
  bool OnChar(char32_t character);
  /** Inserts text at the caret, cut at the length limit; line breaks become spaces. */
  void Paste(std::string_view text);
  /** Pad buttons newly pressed (rex::hid::kPad* bits), already filtered by the overlay. */
  void OnPad(u16 pressed);
  /**
   * The pointer moved or clicked at window pixels. Uses the last layout.
   *
   * @return True when a click hit a button.
   */
  bool OnPointer(f32 x, f32 y, bool click);

  /** Lays the prompt out centred in a window of the given size, `scale` 1 at 720 lines. */
  void Layout(native::Font& font, f32 width, f32 height, f32 scale);
  void Draw(native::DrawList& list, native::Font& font, f32 scale, bool top) const;

  /** The rectangles of the last layout, for tests. */
  const native::Rect& GetBox() const { return box_; }
  const std::vector<native::Rect>& GetButtonRects() const { return button_rects_; }

 private:
  void Complete(PromptResult result);
  void MoveFocus(i32 delta);
  void Insert(std::u32string_view text);

  PromptConfig config_;
  PromptDone done_;
  bool done_called_ = false;
  std::vector<std::string> buttons_;
  u32 focus_ = 0;
  i32 hover_ = -1;
  std::u32string text_;
  u32 caret_ = 0;
  u32 max_length_ = 0;

  // Layout.
  native::Rect box_;
  native::Rect field_;
  std::vector<native::Rect> button_rects_;
  std::vector<std::u32string> title_lines_;
  std::vector<std::u32string> body_lines_;
  std::vector<std::u32string> button_labels_;
  f32 title_top_ = 0.0f;
  f32 body_top_ = 0.0f;
  f32 line_height_ = 0.0f;
  f32 window_width_ = 0.0f;
  f32 window_height_ = 0.0f;
};

}  // namespace rex::ui
