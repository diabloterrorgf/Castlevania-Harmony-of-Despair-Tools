#include "ui/native/native_overlay.h"

#include <algorithm>
#include <cmath>
#include <utility>

#include <rex/logging/log_category.h>
#include <rex/progress_board.h>

#include "ui/native/native_text.h"

namespace rex::ui::native {

namespace {

constexpr f32 kBaseFontPixels = 18.0f;
constexpr f32 kFadeIn = 0.15f;
constexpr f32 kFadeOut = 0.4f;

constexpr u32 kCornerPanel = Rgba(0, 0, 0, 120);
constexpr u32 kCornerText = Rgba(240, 240, 240);
constexpr u32 kNoticePanel = Rgba(14, 13, 18, 205);
constexpr u32 kNoticeFrame = Rgba(156, 132, 84, 220);
constexpr u32 kNoticeText = Rgba(240, 236, 226);
// Progress lines (rex::ProgressBoard): the Nioh fix's look, white text on a dark see-through panel.
constexpr u32 kProgressPanel = Rgba(0, 0, 0, 150);
constexpr u32 kProgressText = Rgba(255, 255, 255);
constexpr u32 kProgressTrack = Rgba(255, 255, 255, 56);
constexpr u32 kProgressBar = Rgba(255, 255, 255, 230);

bool IsFunctionKey(VirtualKey key) {
  const auto code = static_cast<u32>(key);
  return code >= static_cast<u32>(VirtualKey::kF1) && code <= static_cast<u32>(VirtualKey::kF24);
}

bool HasCtrl(KeyModifiers modifiers) {
  return (static_cast<u8>(modifiers) & static_cast<u8>(KeyModifiers::kCtrl)) != 0;
}

}  // namespace

// --- NoticeBoard -----------------------------------------------------------------------------

void NoticeBoard::Publish() {
  content_.store(!notices_.empty() || corner_ != nullptr, std::memory_order_relaxed);
}

void NoticeBoard::Post(std::string text, f64 seconds, Clock::time_point now) {
  seconds = std::max(seconds, 0.5);
  std::lock_guard lock(mutex_);
  while (notices_.size() >= kMaxNotices) {
    notices_.pop_front();
  }
  notices_.push_back(
      {std::move(text), now,
       now + std::chrono::duration_cast<Clock::duration>(std::chrono::duration<f64>(seconds))});
  Publish();
}

void NoticeBoard::SetCornerText(MoveOnlyFunction<std::string()> provider) {
  std::lock_guard lock(mutex_);
  corner_ = provider ? std::make_shared<MoveOnlyFunction<std::string()>>(std::move(provider))
                     : nullptr;
  Publish();
}

void NoticeBoard::Clear() {
  std::lock_guard lock(mutex_);
  notices_.clear();
  corner_ = nullptr;
  Publish();
}

std::vector<NoticeBoard::Notice> NoticeBoard::TakeLive(Clock::time_point now) {
  std::lock_guard lock(mutex_);
  std::erase_if(notices_, [now](const Notice& n) { return n.until <= now; });
  Publish();
  return {notices_.begin(), notices_.end()};
}

std::string NoticeBoard::CornerText() {
  std::shared_ptr<MoveOnlyFunction<std::string()>> provider;
  {
    std::lock_guard lock(mutex_);
    provider = corner_;
  }
  return provider && *provider ? (*provider)() : std::string();
}

// --- NativeOverlay ---------------------------------------------------------------------------

NativeOverlay::NativeOverlay(Hooks hooks, NoticeBoard& board)
    : hooks_(std::move(hooks)), board_(board) {
  font_.AddSystemFallbacks();
}

NativeOverlay::~NativeOverlay() {
  CancelPrompts();
  if (text_input_active_ && hooks_.set_text_input) {
    hooks_.set_text_input(false);
  }
}

f32 NativeOverlay::ScaleFor(u32 height) {
  return std::clamp(static_cast<f32>(height) / 720.0f, 0.75f, 4.0f);
}

void NativeOverlay::AddPrompt(PromptConfig config, PromptDone done) {
  prompts_.push_back({std::make_unique<PromptDialog>(std::move(config), std::move(done)), next_id_++});
  SyncTextInput();
}

void NativeOverlay::CancelPrompts() {
  // Taken out first: a completion may add a prompt (it is kept) or cancel again.
  std::vector<Entry> open = std::move(prompts_);
  prompts_.clear();
  for (Entry& entry : open) {
    entry.prompt->Cancel();
  }
  open.clear();
  SyncTextInput();
}

size_t NativeOverlay::GetPromptCount() const {
  return static_cast<size_t>(std::ranges::count_if(
      prompts_, [](const Entry& entry) { return !entry.prompt->IsDone(); }));
}

PromptDialog* NativeOverlay::GetTopPrompt() {
  for (auto it = prompts_.rbegin(); it != prompts_.rend(); ++it) {
    if (!it->prompt->IsDone()) {
      return it->prompt.get();
    }
  }
  return nullptr;
}

void NativeOverlay::RemoveDone() {
  // A completion runs inside the prompt's own call; the prompt is destroyed here, after it.
  std::vector<std::unique_ptr<PromptDialog>> done;
  for (auto it = prompts_.begin(); it != prompts_.end();) {
    if (it->prompt->IsDone()) {
      done.push_back(std::move(it->prompt));
      it = prompts_.erase(it);
    } else {
      ++it;
    }
  }
  done.clear();
  SyncTextInput();
}

void NativeOverlay::SyncTextInput() {
  PromptDialog* top = GetTopPrompt();
  const bool want = top != nullptr && top->IsTextInput();
  if (want != text_input_active_) {
    text_input_active_ = want;
    if (hooks_.set_text_input) {
      hooks_.set_text_input(want);
    }
  }
}

bool NativeOverlay::HandleInput(InputEvent& event) {
  PromptDialog* top = GetTopPrompt();
  if (top == nullptr) {
    return false;
  }
  using Type = InputEvent::Type;
  switch (event.type) {
    case Type::kKeyDown: {
      bool used = false;
      const bool answer_key = event.key == VirtualKey::kReturn ||
                              event.key == VirtualKey::kSeparator ||
                              event.key == VirtualKey::kSpace || event.key == VirtualKey::kEscape;
      if (event.repeat && answer_key) {
        // A held Enter/Space/Esc (such as the key that opened the prompt) answers nothing: only a
        // new press does, as with the pad's held-at-open buttons. Space still types in a text
        // prompt (its character comes as kKeyChar).
        used = true;
      } else if (top->IsTextInput() && event.key == VirtualKey::kV && HasCtrl(event.modifiers)) {
        if (hooks_.get_clipboard) {
          top->Paste(hooks_.get_clipboard());
        }
        used = true;
      } else {
        used = top->OnKey(event.key, event.modifiers);
      }
      // While typing every key is the prompt's (a console toggle bound to a letter must not
      // fire), except the F-keys (F11 fullscreen still works).
      if (used || (top->IsTextInput() && !IsFunctionKey(event.key))) {
        event.handled = true;
      }
      break;
    }
    case Type::kKeyChar:
      top->OnChar(static_cast<char32_t>(event.character));
      event.handled = true;
      break;
    case Type::kButtonDown:
      if (event.button == MouseButton::kLeft) {
        top->OnPointer(event.x, event.y, true);
      }
      event.handled = true;
      break;
    case Type::kMotion:
      top->OnPointer(event.x, event.y, false);
      break;
    case Type::kWheel:
      break;
    default:
      // Releases, focus and resize still pass to everyone (a key or button held when the prompt
      // opened must not stay down in ImGui or a listener).
      return false;
  }
  RemoveDone();
  return true;
}

void NativeOverlay::FeedPad() {
  PromptDialog* top = GetTopPrompt();
  if (top == nullptr || !hooks_.read_pad) {
    pad_armed_for_ = 0;
    pad_held_mask_ = 0;
    pad_last_ = 0;
    return;
  }
  const u64 top_id = [&] {
    for (auto it = prompts_.rbegin(); it != prompts_.rend(); ++it) {
      if (!it->prompt->IsDone()) {
        return it->id;
      }
    }
    return u64{0};
  }();
  u16 buttons = hooks_.read_pad();
  if (pad_armed_for_ != top_id) {
    // A button already held when the prompt takes the pad (the press that opened it, or the one
    // that answered the prompt below) counts only after a release.
    pad_armed_for_ = top_id;
    pad_held_mask_ = buttons;
    pad_last_ = 0;
  }
  pad_held_mask_ &= buttons;
  buttons = static_cast<u16>(buttons & ~pad_held_mask_);
  const auto pressed = static_cast<u16>(buttons & ~pad_last_);
  pad_last_ = buttons;
  if (pressed != 0) {
    top->OnPad(pressed);
    RemoveDone();
  }
}

void NativeOverlay::Draw(DrawList& list, f32 width, f32 height, f32 scale,
                         Clock::time_point now) {
  const f32 s = scale;
  f32 top_left_y = margin_y_ + std::round(10.0f * s);
  // The corner line (FPS).
  const std::string corner = board_.CornerText();
  if (!corner.empty()) {
    const std::u32string text = DecodeUtf8(corner);
    const f32 pad_x = std::round(8.0f * s);
    const f32 pad_y = std::round(4.0f * s);
    const f32 x = margin_x_ + std::round(10.0f * s);
    const f32 y = top_left_y;
    list.FillRect({x, y, x + font_.Measure(text) + 2.0f * pad_x,
                   y + font_.GetLineHeight() + 2.0f * pad_y},
                  kCornerPanel);
    list.Text(x + pad_x, y + pad_y, kCornerText, text);
    top_left_y = y + font_.GetLineHeight() + 2.0f * pad_y + std::round(6.0f * s);
  }

  // Progress lines of background work (the shader pre-compile), top-left under the corner line, each
  // with a thin bar when it has a fraction.
  for (const ProgressLine& line : ProgressBoard::Get().Snapshot(now)) {
    const std::u32string text = DecodeUtf8(line.text);
    const f32 pad_x = std::round(8.0f * s);
    const f32 pad_y = std::round(4.0f * s);
    const f32 bar_h = line.fraction >= 0.0f ? std::max(2.0f, std::round(4.0f * s)) : 0.0f;
    const f32 bar_gap = bar_h > 0.0f ? std::round(3.0f * s) : 0.0f;
    const f32 x = margin_x_ + std::round(10.0f * s);
    const f32 y = top_left_y;
    const f32 box_w = font_.Measure(text) + 2.0f * pad_x;
    const f32 box_h = font_.GetLineHeight() + bar_gap + bar_h + 2.0f * pad_y;
    list.FillRect({x, y, x + box_w, y + box_h}, kProgressPanel);
    list.Text(x + pad_x, y + pad_y, kProgressText, text);
    if (bar_h > 0.0f) {
      const f32 bar_top = y + pad_y + font_.GetLineHeight() + bar_gap;
      const f32 bar_left = x + pad_x;
      const f32 bar_right = x + box_w - pad_x;
      list.FillRect({bar_left, bar_top, bar_right, bar_top + bar_h}, kProgressTrack);
      const f32 filled = std::round((bar_right - bar_left) * std::clamp(line.fraction, 0.0f, 1.0f));
      if (filled > 0.0f) {
        list.FillRect({bar_left, bar_top, bar_left + filled, bar_top + bar_h}, kProgressBar);
      }
    }
    top_left_y = y + box_h + std::round(6.0f * s);
  }

  // Notices: bottom centre, the newest lowest.
  const std::vector<NoticeBoard::Notice> notices = board_.TakeLive(now);
  f32 bottom = height - margin_y_ - std::round(28.0f * s);
  const f32 max_text = std::max(std::min(width - 2.0f * margin_x_ - std::round(64.0f * s), std::round(900.0f * s)),
                                32.0f);
  for (auto it = notices.rbegin(); it != notices.rend(); ++it) {
    const f32 age = std::chrono::duration<f32>(now - it->start).count();
    const f32 left_time = std::chrono::duration<f32>(it->until - now).count();
    const f32 alpha = std::clamp(std::min(age / kFadeIn, left_time / kFadeOut), 0.0f, 1.0f);
    const std::vector<std::u32string> lines = WrapText(font_, DecodeUtf8(it->text), max_text);
    f32 text_width = 0.0f;
    for (const auto& line : lines) {
      text_width = std::max(text_width, font_.Measure(line));
    }
    const f32 pad_x = std::round(14.0f * s);
    const f32 pad_y = std::round(8.0f * s);
    const f32 box_h = font_.GetLineHeight() * static_cast<f32>(lines.size()) + 2.0f * pad_y;
    const f32 box_w = text_width + 2.0f * pad_x;
    const Rect box{std::round((width - box_w) * 0.5f), std::round(bottom - box_h),
                   std::round((width + box_w) * 0.5f), std::round(bottom)};
    list.FillRect(box, Fade(kNoticePanel, alpha));
    list.StrokeRect(box, std::max(1.0f, std::round(s)), Fade(kNoticeFrame, alpha));
    f32 y = box.top + pad_y;
    for (const auto& line : lines) {
      list.Text(std::round((width - font_.Measure(line)) * 0.5f), y, Fade(kNoticeText, alpha), line);
      y += font_.GetLineHeight();
    }
    bottom = box.top - std::round(8.0f * s);
  }

  // Prompts, oldest first; the top one dims the rest and takes the focus marks.
  PromptDialog* top = GetTopPrompt();
  for (const Entry& entry : prompts_) {
    if (entry.prompt->IsDone()) {
      continue;
    }
    entry.prompt->Layout(font_, width, height, s);
    entry.prompt->Draw(list, font_, s, entry.prompt.get() == top);
  }
}

const NativeOverlayFrame* NativeOverlay::BuildFrame(u32 width, u32 height,
                                                    Clock::time_point now,
                                                    const LayerFrame* layer) {
  FeedPad();
  if (width == 0 || height == 0) {
    return nullptr;
  }
  const f32 w = static_cast<f32>(width);
  const f32 h = static_cast<f32>(height);
  const f32 scale = ScaleFor(height);
  font_.SetPixelSize(kBaseFontPixels * scale);
  // Built again when the atlas moved glyphs during the build (once is enough: the glyphs are in).
  for (int attempt = 0; attempt < 2; ++attempt) {
    const u64 generation = font_.GetLayoutGeneration();
    list_.Begin(frame_, font_, w, h);
    if (layer != nullptr) {
      // The program's layer, under everything the overlay draws itself.
      for (const LayerQuad& q : layer->quads) {
        if (q.textured && !layer->atlas) {
          continue;  // nothing to sample
        }
        list_.Polygon(q.x, q.y, q.textured ? q.u : nullptr, q.textured ? q.v : nullptr, q.color,
                      q.textured ? 1 : 0);
      }
      frame_.layer_atlas = layer->atlas;
    }
    Draw(list_, w, h, scale, now);
    list_.End();
    if (font_.GetLayoutGeneration() == generation) {
      break;
    }
  }
  return frame_.Empty() ? nullptr : &frame_;
}

}  // namespace rex::ui::native
