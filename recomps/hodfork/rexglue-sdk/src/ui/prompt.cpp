#include "ui/prompt.h"

#include <algorithm>
#include <atomic>
#include <cmath>

#include <rex/hid/pad.h>
#include <rex/logging/log_category.h>

#include "ui/native/native_text.h"

namespace rex::ui {

namespace {

constexpr u32 kDefaultTextCapacity = 1024;

/** Pad answers logged ("pad-message-box: answered ..."), at most kMaxPadAnswerLogs per run. */
std::atomic<u32> g_pad_answer_logs{0};
constexpr u32 kMaxPadAnswerLogs = 8;

void LogPadAnswer(size_t button, size_t count) {
  if (g_pad_answer_logs.fetch_add(1) < kMaxPadAnswerLogs) {
    REXUI_INFO("pad-message-box: answered button {} of {} with the pad", button, count);
  }
}

bool Has(KeyModifiers modifiers, KeyModifiers flag) {
  return (static_cast<u8>(modifiers) & static_cast<u8>(flag)) != 0;
}

// The look (OpenHoD): a dark panel with a muted gold frame.
constexpr u32 kDim = native::Rgba(0, 0, 0, 120);
constexpr u32 kPanel = native::Rgba(20, 19, 26, 242);
constexpr u32 kFrame = native::Rgba(156, 132, 84);
constexpr u32 kTitle = native::Rgba(242, 222, 170);
constexpr u32 kRule = native::Rgba(86, 76, 56);
constexpr u32 kBody = native::Rgba(232, 232, 236);
constexpr u32 kButton = native::Rgba(46, 44, 56);
constexpr u32 kButtonEdge = native::Rgba(92, 88, 104);
constexpr u32 kButtonHover = native::Rgba(66, 62, 78);
constexpr u32 kButtonFocus = native::Rgba(112, 92, 46);
constexpr u32 kButtonFocusEdge = native::Rgba(244, 212, 124);
constexpr u32 kField = native::Rgba(8, 8, 12);
constexpr u32 kCaret = native::Rgba(244, 212, 124);

}  // namespace

PromptDialog::PromptDialog(PromptConfig config, PromptDone done)
    : config_(std::move(config)), done_(std::move(done)) {
  if (config_.title.empty()) {
    if (config_.text_input && !config_.body.empty()) {
      config_.title = std::move(config_.body);
      config_.body.clear();
    } else {
      config_.title = config_.text_input ? "Keyboard Input" : "Message Box";
    }
  }
  if (config_.text_input) {
    // (two labels of the program's own, in its player's language: the first accepts, the second cancels)
    buttons_ = config_.buttons.size() == 2 ? config_.buttons
                                           : std::vector<std::string>{"OK", "Cancel"};
    max_length_ = config_.max_length != 0 ? config_.max_length : kDefaultTextCapacity;
    text_ = native::DecodeUtf8(config_.default_text);
    if (text_.size() > max_length_) {
      text_.resize(max_length_);
    }
    caret_ = static_cast<u32>(text_.size());
  } else {
    buttons_ = config_.buttons.empty() ? std::vector<std::string>{"OK"} : config_.buttons;
  }
}

PromptDialog::~PromptDialog() {
  Complete({});
}

void PromptDialog::Complete(PromptResult result) {
  if (done_called_) {
    return;
  }
  done_called_ = true;
  done_(std::move(result));
}

void PromptDialog::Choose(u32 button) {
  if (done_called_ || button >= buttons_.size()) {
    return;
  }
  if (config_.text_input) {
    if (button == 0) {
      Complete(PromptResult{.canceled = false, .button = 0, .text = GetText()});
    } else {
      Complete({});
    }
    return;
  }
  Complete(PromptResult{.canceled = false, .button = button, .text = {}});
}

void PromptDialog::Cancel() {
  Complete({});
}

std::string PromptDialog::GetText() const {
  return native::EncodeUtf8(text_);
}

void PromptDialog::MoveFocus(i32 delta) {
  const auto count = static_cast<i32>(buttons_.size());
  if (count == 0) {
    return;
  }
  focus_ = static_cast<u32>(((static_cast<i32>(focus_) + delta) % count + count) % count);
}

void PromptDialog::Insert(std::u32string_view text) {
  for (char32_t cp : text) {
    if (text_.size() >= max_length_) {
      break;
    }
    text_.insert(text_.begin() + caret_, cp);
    ++caret_;
  }
}

bool PromptDialog::OnKey(VirtualKey key, KeyModifiers modifiers) {
  if (done_called_) {
    return false;
  }
  const bool shift = Has(modifiers, KeyModifiers::kShift);
  switch (key) {
    case VirtualKey::kEscape:
      if (config_.text_input) {
        Cancel();
      } else {
        Choose(static_cast<u32>(buttons_.size() - 1));
      }
      return true;
    case VirtualKey::kReturn:
    case VirtualKey::kSeparator:
      Choose(focus_);
      return true;
    case VirtualKey::kTab:
      MoveFocus(shift ? -1 : 1);
      return true;
    default:
      break;
  }
  if (config_.text_input) {
    switch (key) {
      case VirtualKey::kBack:
        if (caret_ > 0) {
          text_.erase(caret_ - 1, 1);
          --caret_;
        }
        return true;
      case VirtualKey::kDelete:
        if (caret_ < text_.size()) {
          text_.erase(caret_, 1);
        }
        return true;
      case VirtualKey::kLeft:
        caret_ = caret_ > 0 ? caret_ - 1 : 0;
        return true;
      case VirtualKey::kRight:
        caret_ = std::min<u32>(caret_ + 1, static_cast<u32>(text_.size()));
        return true;
      case VirtualKey::kHome:
        caret_ = 0;
        return true;
      case VirtualKey::kEnd:
        caret_ = static_cast<u32>(text_.size());
        return true;
      case VirtualKey::kUp:
      case VirtualKey::kDown:
        MoveFocus(key == VirtualKey::kUp ? -1 : 1);
        return true;
      default:
        return false;
    }
  }
  switch (key) {
    case VirtualKey::kSpace:
      Choose(focus_);
      return true;
    case VirtualKey::kLeft:
    case VirtualKey::kUp:
      MoveFocus(-1);
      return true;
    case VirtualKey::kRight:
    case VirtualKey::kDown:
      MoveFocus(1);
      return true;
    default:
      return false;
  }
}

bool PromptDialog::OnChar(char32_t character) {
  if (done_called_ || !config_.text_input || character < 0x20 || character == 0x7F ||
      (character >= 0x80 && character < 0xA0)) {
    return false;
  }
  const size_t before = text_.size();
  Insert(std::u32string_view(&character, 1));
  return text_.size() != before;
}

void PromptDialog::Paste(std::string_view text) {
  if (done_called_ || !config_.text_input) {
    return;
  }
  std::u32string decoded = native::DecodeUtf8(text);
  for (char32_t& cp : decoded) {
    if (cp == U'\n' || cp == U'\r' || cp == U'\t') {
      cp = U' ';
    }
  }
  std::erase_if(decoded, [](char32_t cp) { return cp < 0x20 || cp == 0x7F; });
  Insert(decoded);
}

void PromptDialog::OnPad(u16 pressed) {
  if (done_called_ || pressed == 0) {
    return;
  }
  if (pressed & (hid::kPadDPadLeft | hid::kPadDPadUp | hid::kPadLeftShoulder)) {
    MoveFocus(-1);
  }
  if (pressed & (hid::kPadDPadRight | hid::kPadDPadDown | hid::kPadRightShoulder)) {
    MoveFocus(1);
  }
  if (pressed & hid::kPadA) {
    if (!config_.text_input) {
      LogPadAnswer(focus_, buttons_.size());
    }
    Choose(focus_);
    return;
  }
  if ((pressed & hid::kPadB) && !config_.text_input) {
    const auto last = static_cast<u32>(buttons_.size() - 1);
    LogPadAnswer(last, buttons_.size());
    Choose(last);
  }
}

bool PromptDialog::OnPointer(f32 x, f32 y, bool click) {
  hover_ = -1;
  for (size_t i = 0; i < button_rects_.size(); ++i) {
    if (button_rects_[i].Contains(x, y)) {
      hover_ = static_cast<i32>(i);
    }
  }
  if (!click || hover_ < 0 || done_called_) {
    return false;
  }
  focus_ = static_cast<u32>(hover_);
  Choose(focus_);
  return true;
}

void PromptDialog::Layout(native::Font& font, f32 width, f32 height, f32 scale) {
  const f32 s = scale;
  const f32 margin = std::round(24.0f * s);
  const f32 pad = std::round(18.0f * s);
  const f32 gap = std::round(12.0f * s);
  window_width_ = width;
  window_height_ = height;
  line_height_ = font.GetLineHeight();
  const f32 max_box = std::max(std::min(width - 2.0f * margin, std::round(640.0f * s)), 64.0f);
  const f32 inner_max = max_box - 2.0f * pad;

  title_lines_ = native::WrapText(font, native::DecodeUtf8(config_.title), inner_max);
  body_lines_.clear();
  if (!config_.body.empty()) {
    body_lines_ = native::WrapText(font, native::DecodeUtf8(config_.body), inner_max);
  }
  button_labels_.clear();
  std::vector<f32> button_widths;
  const f32 button_pad = std::round(22.0f * s);
  const f32 button_min = std::round(104.0f * s);
  f32 row_width = 0.0f;
  for (const std::string& label : buttons_) {
    button_labels_.push_back(native::DecodeUtf8(label));
    const f32 w = std::max(font.Measure(button_labels_.back()) + 2.0f * button_pad, button_min);
    button_widths.push_back(std::min(w, inner_max));
    row_width += button_widths.back();
  }
  row_width += gap * static_cast<f32>(buttons_.size() > 0 ? buttons_.size() - 1 : 0);
  const bool stacked = row_width > inner_max;

  f32 content = 0.0f;
  for (const auto& line : title_lines_) {
    content = std::max(content, font.Measure(line));
  }
  for (const auto& line : body_lines_) {
    content = std::max(content, font.Measure(line));
  }
  content = std::max(content, stacked ? inner_max : row_width);
  if (config_.text_input) {
    content = inner_max;  // a wide field
  }
  content = std::max(content, std::min(std::round(320.0f * s), inner_max));
  const f32 box_width = std::ceil(content + 2.0f * pad);

  const f32 button_height = std::round(line_height_ + 14.0f * s);
  const f32 field_height = std::round(line_height_ + 12.0f * s);
  f32 h = pad;
  title_top_ = h;
  h += line_height_ * static_cast<f32>(title_lines_.size());
  h += gap;  // the rule under the title
  body_top_ = h;
  h += line_height_ * static_cast<f32>(body_lines_.size());
  if (!body_lines_.empty()) {
    h += gap;
  }
  f32 field_top = h;
  if (config_.text_input) {
    h += field_height + gap;
  }
  f32 buttons_top = h;
  if (stacked) {
    h += (button_height + gap) * static_cast<f32>(buttons_.size()) - gap;
  } else {
    h += button_height;
  }
  h += pad;

  const f32 left = std::round((width - box_width) * 0.5f);
  const f32 top = std::round(std::max((height - h) * 0.5f, 0.0f));
  box_ = {left, top, left + box_width, top + h};
  title_top_ += top;
  body_top_ += top;
  field_top += top;
  buttons_top += top;
  field_ = {left + pad, field_top, left + box_width - pad, field_top + field_height};
  button_rects_.clear();
  if (stacked) {
    f32 y = buttons_top;
    for (size_t i = 0; i < buttons_.size(); ++i) {
      button_rects_.push_back({left + pad, y, left + box_width - pad, y + button_height});
      y += button_height + gap;
    }
  } else {
    f32 x = std::round(left + (box_width - row_width) * 0.5f);
    for (size_t i = 0; i < buttons_.size(); ++i) {
      button_rects_.push_back({x, buttons_top, x + button_widths[i], buttons_top + button_height});
      x += button_widths[i] + gap;
    }
  }
}

void PromptDialog::Draw(native::DrawList& list, native::Font& font, f32 scale, bool top) const {
  const f32 s = scale;
  const f32 pad = std::round(18.0f * s);
  const f32 gap = std::round(12.0f * s);
  const f32 frame = std::max(1.0f, std::round(2.0f * s));
  if (top) {
    list.FillRect({0.0f, 0.0f, window_width_, window_height_}, kDim);
  }
  list.FillRect(box_, kPanel);
  list.StrokeRect(box_, frame, kFrame);

  f32 y = title_top_;
  for (const auto& line : title_lines_) {
    list.Text(box_.left + pad, y, kTitle, line);
    y += line_height_;
  }
  const f32 rule_y = std::round(body_top_ - gap * 0.5f);
  list.FillRect({box_.left + pad, rule_y, box_.right - pad, rule_y + std::max(1.0f, std::round(s))},
                kRule);
  y = body_top_;
  for (const auto& line : body_lines_) {
    list.Text(box_.left + pad, y, kBody, line);
    y += line_height_;
  }

  if (config_.text_input) {
    list.FillRect(field_, kField);
    list.StrokeRect(field_, std::max(1.0f, std::round(s)), kFrame);
    const f32 inset = std::round(8.0f * s);
    const f32 inner_left = field_.left + inset;
    const f32 inner_width = field_.Width() - 2.0f * inset;
    const f32 caret_x = font.Measure(std::u32string_view(text_).substr(0, caret_));
    const f32 scroll = std::max(0.0f, caret_x - inner_width + std::round(2.0f * s));
    const f32 text_top = std::round(field_.top + (field_.Height() - line_height_) * 0.5f);
    list.PushClip({field_.left + 1.0f, field_.top + 1.0f, field_.right - 1.0f, field_.bottom - 1.0f});
    list.Text(inner_left - scroll, text_top, kBody, text_);
    if (top) {
      const f32 cx = std::round(inner_left - scroll + caret_x);
      list.FillRect({cx, text_top, cx + std::max(1.0f, std::round(2.0f * s)), text_top + line_height_},
                    kCaret);
    }
    list.PopClip();
  }

  for (size_t i = 0; i < button_rects_.size(); ++i) {
    const native::Rect& r = button_rects_[i];
    const bool focused = top && i == focus_;
    const bool hovered = top && static_cast<i32>(i) == hover_;
    list.FillRect(r, focused ? kButtonFocus : hovered ? kButtonHover : kButton);
    list.StrokeRect(r, focused ? frame : std::max(1.0f, std::round(s)),
                    focused ? kButtonFocusEdge : kButtonEdge);
    const f32 label_width = font.Measure(button_labels_[i]);
    list.PushClip(r);
    list.Text(std::round(r.left + (r.Width() - label_width) * 0.5f),
              std::round(r.top + (r.Height() - line_height_) * 0.5f), kBody, button_labels_[i]);
    list.PopClip();
  }
}

}  // namespace rex::ui
