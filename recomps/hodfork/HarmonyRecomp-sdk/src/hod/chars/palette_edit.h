// OpenHoD: the custom palette page's logic (OPENHOD_CUSTOM_PALETTES.md section 3): the 15 colors, the sliders, undo, where the
// cursor goes, when the chosen color blinks. Drawing, input and files are elsewhere. No SDK headers: unit-tested natively
// (src/hod/tests/test_palette_edit.cpp).
#pragma once

#include <cstdint>
#include <string>
#include <utility>
#include <vector>

#include "palette.h"

namespace hod::chars::palette {

struct Hsv {
  int h = 0, s = 0, v = 0;  // 0-359, 0-100, 0-100
  friend bool operator==(const Hsv&, const Hsv&) = default;
};
Rgb ToRgb(const Hsv& c);
Hsv ToHsv(Rgb c);  // a gray has hue 0, black also saturation 0

enum class Slider { Hue, Saturation, Brightness };
inline constexpr int kSliders = 3;
// The color a place on a slider's bar leads to, 0.0 (left) to 1.0.
Rgb BarColor(const Hsv& now, Slider slider, double at);
// How far one press or repeat moves a value, after `repeats` repeats of a held button.
int SliderStep(Slider slider, int repeats);

enum class Button { Up, Down, Left, Right, A, B, X, Y, YHeld, Start };
enum class Answer { None, Moved, Changed, Refused, Leave, AskLeave, Save, Rename };  // Moved / Changed / Refused: which sound

class Editor {
 public:
  enum class Focus { Colors, StartFrom, Name, Sliders };
  static constexpr int kInRow = 8, kColorsShown = 15;

  // `now`: the colors it opens with. `sources`: the rows "Start from" steps through (the 8 colors, then the looks);
  // `source`: the one `now` came from. `name`: the palette's.
  Editor(const Row& now, std::vector<Row> sources, size_t source, std::string name = {});
  // The colors, the source and the name of a page that was closed, as one change (they can be undone).
  void Restore(const Row& row, size_t source, std::string name);

  // `repeats`: 0 for a new press, then 1, 2, ... while a direction is held.
  // Rename: A on the name; the caller lets the player type one and gives it to SetName.
  Answer Press(Button b, int repeats, uint64_t now_ms);
  Answer SetName(const std::string& name);
  // The player points at a pixel of `color` (1-15) in the sprite: it is chosen, from anywhere on the page. Changes made on the
  // sliders are kept. None: it already was.
  Answer Point(int color, uint64_t now_ms);

  const Row& Now() const { return s_.row; }
  const Row& Opened() const { return opened_; }
  const std::string& Name() const { return s_.name; }
  bool Dirty() const { return !(s_.row == opened_) || s_.name != opened_name_; }
  Focus Where() const { return focus_; }
  int Color() const { return color_; }  // 1-15
  Slider OnSlider() const { return slider_; }
  const Hsv& Values() const { return hsv_; }  // of the chosen color
  size_t Source() const { return s_.source; }
  size_t Steps() const { return undo_.size(); }
  // The colors to draw now: the chosen one blinks for a moment after the cursor came to it, and while `show` (LB held).
  Row Drawn(uint64_t now_ms, bool show) const;

  static constexpr uint64_t kBlinkFor = 900, kBlinkHalf = 150;

 private:
  struct State {
    Row row;
    size_t source = 0;
    std::string name;
  };
  void Keep();  // an undo step: the state before a change
  void Choose(int color, uint64_t now_ms);
  Answer Undo();
  Answer Set(const State& to);  // as one undo step; Refused when nothing changes

  std::vector<Row> sources_;
  Row opened_;
  size_t opened_source_;
  std::string opened_name_;
  State s_, before_sliders_;
  std::vector<State> undo_;
  size_t undo_before_sliders_ = 0;
  bool hold_kept_ = false;  // this hold has its undo step
  Focus focus_ = Focus::Colors;
  Slider slider_ = Slider::Hue;
  int color_ = 1;
  Hsv hsv_;
  uint64_t chosen_at_ = 0;
  bool blink_ = false;
};

// What the chosen color turns into while it blinks: white, or black for a light color.
Rgb Against(Rgb c);

}  // namespace hod::chars::palette
