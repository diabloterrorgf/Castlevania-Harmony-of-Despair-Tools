// OpenHoD: the custom palette page's logic (palette_edit.h).
#include "palette_edit.h"

#include <algorithm>
#include <cmath>

namespace hod::chars::palette {

Rgb ToRgb(const Hsv& c) {
  const double v = c.v / 100.0, s = c.s / 100.0, h = c.h / 60.0;
  const auto f = [&](double n) {
    const double k = std::fmod(n + h, 6.0);
    return uint8_t(std::lround(255.0 * (v - v * s * std::clamp(std::min(k, 4.0 - k), 0.0, 1.0))));
  };
  return {f(5), f(3), f(1)};
}

Hsv ToHsv(Rgb c) {
  const int hi = std::max({c.r, c.g, c.b}), lo = std::min({c.r, c.g, c.b}), d = hi - lo;
  Hsv o;
  o.v = int(std::lround(hi * 100.0 / 255.0));
  if (!d) return o;
  o.s = int(std::lround(d * 100.0 / hi));
  double h = hi == c.r ? double(c.g - c.b) / d : hi == c.g ? 2.0 + double(c.b - c.r) / d : 4.0 + double(c.r - c.g) / d;
  if (h < 0) h += 6.0;
  o.h = int(std::lround(h * 60.0)) % 360;
  return o;
}

Rgb BarColor(const Hsv& now, Slider slider, double at) {
  at = std::clamp(at, 0.0, 1.0);
  Hsv c = now;
  if (slider == Slider::Hue) c.h = int(std::lround(at * 359.0));
  if (slider == Slider::Saturation) c.s = int(std::lround(at * 100.0));
  if (slider == Slider::Brightness) c.v = int(std::lround(at * 100.0));
  return ToRgb(c);
}

int SliderStep(Slider slider, int repeats) {
  const int step = repeats < 8 ? 1 : repeats < 24 ? 2 : 4;
  return slider == Slider::Hue ? step * 2 - (repeats < 8 ? 1 : 0) : step;
}

Rgb Against(Rgb c) {
  const int light = (c.r * 299 + c.g * 587 + c.b * 114) / 1000;
  return light > 150 ? Rgb{0, 0, 0} : Rgb{255, 255, 255};
}

Editor::Editor(const Row& now, std::vector<Row> sources, size_t source, std::string name)
    : sources_(std::move(sources)), opened_(now), opened_source_(source), opened_name_(std::move(name)) {
  s_ = {now, source, opened_name_};
  hsv_ = ToHsv(now[1]);
}

void Editor::Restore(const Row& row, size_t source, std::string name) { Set({row, source, std::move(name)}); }

Answer Editor::SetName(const std::string& name) {
  State to = s_;
  to.name = name;
  return Set(to) == Answer::Changed ? Answer::Changed : Answer::Moved;  // (the same name again: nothing refused)
}

Answer Editor::Point(int color, uint64_t now_ms) {
  if (color < 1 || color >= kRowColors || (color == color_ && focus_ == Focus::Colors)) return Answer::None;
  focus_ = Focus::Colors;
  if (color == color_) return Answer::Moved;
  Choose(color, now_ms);
  return Answer::Moved;
}

void Editor::Keep() { undo_.push_back(s_); }

void Editor::Choose(int color, uint64_t now_ms) {
  color_ = color;
  hsv_ = ToHsv(s_.row[size_t(color)]);
  chosen_at_ = now_ms, blink_ = true;
}

Answer Editor::Undo() {
  if (undo_.empty()) return Answer::Refused;
  s_ = undo_.back();
  undo_.pop_back();
  if (undo_.size() < undo_before_sliders_) undo_before_sliders_ = undo_.size(), before_sliders_ = s_;  // B comes back to here
  hsv_ = ToHsv(s_.row[size_t(color_)]);
  return Answer::Changed;
}

Answer Editor::Set(const State& to) {
  if (to.row == s_.row && to.source == s_.source && to.name == s_.name) return Answer::Refused;
  Keep();
  s_ = to;
  hsv_ = ToHsv(s_.row[size_t(color_)]);
  return Answer::Changed;
}

Answer Editor::Press(Button b, int repeats, uint64_t now_ms) {
  const bool direction = b == Button::Up || b == Button::Down || b == Button::Left || b == Button::Right;
  if (repeats && !direction) return Answer::None;
  if (!repeats) hold_kept_ = false;
  switch (b) {
    case Button::X: return Undo();
    case Button::Start: return Answer::Save;
    case Button::Y: {
      State to = s_;
      to.row[size_t(color_)] = opened_[size_t(color_)];
      return Set(to);
    }
    case Button::YHeld: return Set({opened_, opened_source_, s_.name});
    default: break;
  }
  if (focus_ == Focus::Sliders) {
    if (b == Button::A) {
      focus_ = Focus::Colors;
      return Answer::Moved;
    }
    if (b == Button::B) {  // this visit's changes are undone, not only the last one
      if (undo_.size() > undo_before_sliders_) undo_.resize(undo_before_sliders_);
      s_ = before_sliders_;
      hsv_ = ToHsv(s_.row[size_t(color_)]);
      focus_ = Focus::Colors;
      return Answer::Moved;
    }
    if (b == Button::Up || b == Button::Down) {
      slider_ = Slider((int(slider_) + (b == Button::Down ? 1 : kSliders - 1)) % kSliders);
      return Answer::Moved;
    }
    const int d = SliderStep(slider_, repeats) * (b == Button::Right ? 1 : -1);
    Hsv to = hsv_;
    if (slider_ == Slider::Hue) to.h = ((to.h + d) % 360 + 360) % 360;
    if (slider_ == Slider::Saturation) to.s = std::clamp(to.s + d, 0, 100);
    if (slider_ == Slider::Brightness) to.v = std::clamp(to.v + d, 0, 100);
    if (to == hsv_) return repeats ? Answer::None : Answer::Refused;
    if (!hold_kept_) Keep();  // one hold is one undo step (also a hold that began before the sliders)
    hold_kept_ = true;
    hsv_ = to;             // kept beside the color, so black or gray doesn't lose its hue
    s_.row[size_t(color_)] = ToRgb(to);
    return Answer::Changed;
  }
  if (b == Button::B) return Dirty() ? Answer::AskLeave : Answer::Leave;
  if (focus_ == Focus::StartFrom) {
    if (b == Button::Up) {
      focus_ = Focus::Colors;
      return Answer::Moved;
    }
    if (b == Button::Down) {
      focus_ = Focus::Name;
      return Answer::Moved;
    }
    if (sources_.empty() || (b != Button::Left && b != Button::Right)) return Answer::None;
    const size_t n = sources_.size();
    const size_t at = (s_.source + (b == Button::Right ? 1 : n - 1)) % n;
    return Set({sources_[at], at, s_.name});
  }
  if (focus_ == Focus::Name) {
    if (b == Button::A) return Answer::Rename;
    if (b != Button::Up) return Answer::None;
    focus_ = Focus::StartFrom;
    return Answer::Moved;
  }
  const int i = color_ - 1, row = i / kInRow, last = row ? kColorsShown - 1 : kInRow - 1, first = row * kInRow;
  switch (b) {
    case Button::A:
      focus_ = Focus::Sliders;
      before_sliders_ = s_, undo_before_sliders_ = undo_.size();
      return Answer::Moved;
    case Button::Left: Choose((i == first ? last : i - 1) + 1, now_ms); return Answer::Moved;
    case Button::Right: Choose((i == last ? first : i + 1) + 1, now_ms); return Answer::Moved;
    case Button::Up:
      if (!row) return Answer::None;
      Choose(i - kInRow + 1, now_ms);
      return Answer::Moved;
    case Button::Down:
      if (row)
        focus_ = Focus::StartFrom;
      else
        Choose(std::min(i + kInRow, kColorsShown - 1) + 1, now_ms);
      return Answer::Moved;
    default: return Answer::None;
  }
}

Row Editor::Drawn(uint64_t now_ms, bool show) const {
  Row r = s_.row;
  const uint64_t since = now_ms - chosen_at_;
  const bool moment = blink_ && focus_ == Focus::Colors && since < kBlinkFor;
  if ((show || moment) && (since / kBlinkHalf) % 2 == 0) r[size_t(color_)] = Against(r[size_t(color_)]);
  return r;
}

}  // namespace hod::chars::palette
