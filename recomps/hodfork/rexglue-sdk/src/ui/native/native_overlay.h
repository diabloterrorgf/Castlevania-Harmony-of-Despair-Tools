/**
 * @file        ui/native/native_overlay.h
 * @brief       The SDK's own overlay without ImGui (OpenHoD fork, F8a, RECOMP_FORK_PLAN.md §8.3)
 *
 * Draws the prompts (the XAM message box and keyboard), the notices (toasts) and a corner text
 * line (the FPS counter) as textured quads the presenter draws after the game's frame. While a
 * prompt is open it takes the keys, the pointer and the pad (the UI system holds the input block).
 */

#pragma once

#include <atomic>
#include <chrono>
#include <deque>
#include <memory>
#include <mutex>
#include <string>
#include <vector>

#include <rex/input_keys.h>
#include <rex/overlay_renderer.h>
#include <rex/types.h>
#include <rex/ui/dialog.h>
#include <rex/ui/overlay_layer.h>
#include <rex/utility.h>

#include "ui/native/native_draw.h"
#include "ui/native/native_font.h"
#include "ui/prompt.h"

namespace rex::ui::native {

using Clock = std::chrono::steady_clock;

/** Notices and the corner text a program posts. Any thread; outlives the window. */
class NoticeBoard {
 public:
  static constexpr size_t kMaxNotices = 4;

  struct Notice {
    std::string text;
    Clock::time_point start;
    Clock::time_point until;
  };

  /** Shows a notice for `seconds` (at least 0.5). The oldest goes past kMaxNotices. */
  void Post(std::string text, f64 seconds, Clock::time_point now = Clock::now());
  /** The provider runs on the UI thread once per frame; null clears the line. */
  void SetCornerText(MoveOnlyFunction<std::string()> provider);
  void Clear();

  /** True while a notice or the corner line may show. Any thread. */
  bool HasContent() const { return content_.load(std::memory_order_relaxed); }

  /** The notices still showing at `now`, oldest first; the expired ones are dropped. */
  std::vector<Notice> TakeLive(Clock::time_point now);
  /** The corner line, empty without a provider. UI thread. */
  std::string CornerText();

 private:
  void Publish();  // with mutex_ held

  mutable std::mutex mutex_;
  std::deque<Notice> notices_;
  std::shared_ptr<MoveOnlyFunction<std::string()>> corner_;
  std::atomic<bool> content_{false};
};

class NativeOverlay {
 public:
  struct Hooks {
    MoveOnlyFunction<void(bool)> set_text_input;
    MoveOnlyFunction<std::string()> get_clipboard;
    /** The pad buttons of every user, read past the UI block. */
    MoveOnlyFunction<u16()> read_pad;
  };

  NativeOverlay(Hooks hooks, NoticeBoard& board);
  /** Cancels the prompts still open. */
  ~NativeOverlay();
  NativeOverlay(const NativeOverlay&) = delete;
  NativeOverlay& operator=(const NativeOverlay&) = delete;

  void AddPrompt(PromptConfig config, PromptDone done);
  /** Completes every open prompt cancelled. */
  void CancelPrompts();
  /** Open prompts not answered yet. */
  size_t GetPromptCount() const;
  bool HasPrompts() const { return GetPromptCount() != 0; }
  /** The prompt that takes the input, or null. */
  PromptDialog* GetTopPrompt();

  /**
   * Routes a window input event to the top prompt. Does nothing without one.
   *
   * @return True when a prompt is open and the event is a key press, character, button press,
   *         motion or wheel: it is the overlay's and must not reach the game. False for releases,
   *         focus and resize, which pass on as usual. Sets event.handled for the keys it used, and for
   *         every key but F1-F24 while a text prompt is up.
   */
  bool HandleInput(InputEvent& event);

  /** Reads the pad and gives the newly pressed buttons to the top prompt. Part of BuildFrame. */
  void FeedPad();

  /** How far in from the sides the corner line, the progress lines and the notices keep. UI thread. */
  void SetMargins(u32 x, u32 y) {
    margin_x_ = static_cast<f32>(x);
    margin_y_ = static_cast<f32>(y);
  }

  /**
   * Builds the frame for a window of the given size. UI thread.
   *
   * @param layer The program's layer (IUISystem::SetLayerProvider), drawn first, or null.
   * @return The frame, valid until the next call, or null when nothing shows.
   */
  const NativeOverlayFrame* BuildFrame(u32 width, u32 height, Clock::time_point now,
                                       const LayerFrame* layer = nullptr);

  /** Scale of the layout, 1 at a 720-line window. */
  static f32 ScaleFor(u32 height);

  Font& GetFont() { return font_; }

 private:
  struct Entry {
    std::unique_ptr<PromptDialog> prompt;
    u64 id = 0;
  };

  void RemoveDone();
  void SyncTextInput();
  void Draw(DrawList& list, f32 width, f32 height, f32 scale, Clock::time_point now);

  Hooks hooks_;
  NoticeBoard& board_;
  Font font_;
  DrawList list_;
  NativeOverlayFrame frame_;
  f32 margin_x_ = 0.0f;
  f32 margin_y_ = 0.0f;
  std::vector<Entry> prompts_;
  u64 next_id_ = 1;
  u64 pad_armed_for_ = 0;
  u16 pad_held_mask_ = 0;
  u16 pad_last_ = 0;
  bool text_input_active_ = false;
};

}  // namespace rex::ui::native
