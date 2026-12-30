// openhod: the custom palette page's logic (src/hod/chars/palette_edit.h).
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <random>

#include "../chars/palette_edit.h"

using namespace hod::chars::palette;

static int g_fail = 0;
#define CHECK(c) \
  do { if (!(c)) { std::printf("FAIL line %d: %s\n", __LINE__, #c); ++g_fail; } } while (0)

using B = Button;
using A = Answer;
using F = Editor::Focus;

static Row R(int seed) {
  Row r;
  for (int i = 1; i < kRowColors; ++i) r[size_t(i)] = {uint8_t(seed * 40), uint8_t(i * 16), uint8_t(255 - i * 9)};
  return r;
}

static void Color() {
  CHECK((ToRgb({0, 100, 100}) == Rgb{255, 0, 0}) && (ToRgb({120, 100, 100}) == Rgb{0, 255, 0}));
  CHECK((ToRgb({240, 100, 100}) == Rgb{0, 0, 255}) && (ToRgb({200, 0, 100}) == Rgb{255, 255, 255}) && ToRgb({200, 50, 0}) == Rgb{});
  CHECK((ToHsv({60, 96, 190}) == Hsv{223, 68, 75}));
  CHECK((ToHsv({9, 9, 9}) == Hsv{0, 0, 4}) && (ToHsv({255, 0, 1}).h == 0));
  int worst = 0;
  for (int r = 0; r < 256; r += 3)
    for (int g = 0; g < 256; g += 3)
      for (int b = 0; b < 256; b += 3) {
        const Rgb c{uint8_t(r), uint8_t(g), uint8_t(b)}, d = ToRgb(ToHsv(c));
        worst = std::max({worst, std::abs(d.r - c.r), std::abs(d.g - c.g), std::abs(d.b - c.b)});
      }
  CHECK(worst <= 4);  // why a color that isn't changed is never written back through the sliders
  CHECK((BarColor({0, 100, 100}, Slider::Brightness, 0) == Rgb{}) && (BarColor({0, 100, 100}, Slider::Saturation, 0) == Rgb{255, 255, 255}));
  CHECK((BarColor({0, 100, 100}, Slider::Hue, 2) == ToRgb({359, 100, 100})));
  CHECK(SliderStep(Slider::Hue, 0) == 1 && SliderStep(Slider::Hue, 30) == 8 && SliderStep(Slider::Brightness, 0) == 1);
}

static void Cursor() {
  Editor e(R(1), {R(0), R(1), R(2)}, 1);
  CHECK(e.Color() == 1 && e.Where() == F::Colors && !e.Dirty());
  CHECK(e.Press(B::Left, 0, 0) == A::Moved && e.Color() == 8);
  CHECK(e.Press(B::Right, 0, 0) == A::Moved && e.Color() == 1);
  CHECK(e.Press(B::Up, 0, 0) == A::None);
  for (int i = 0; i < 7; ++i) e.Press(B::Right, i, 0);
  CHECK(e.Press(B::Down, 0, 0) == A::Moved && e.Color() == 15);  // the second row is one shorter
  CHECK(e.Press(B::Right, 0, 0) == A::Moved && e.Color() == 9);
  CHECK(e.Press(B::Down, 0, 0) == A::Moved && e.Where() == F::StartFrom);
  CHECK(e.Press(B::Right, 0, 0) == A::Changed && e.Source() == 2 && e.Now() == R(2) && e.Dirty());
  CHECK(e.Press(B::Right, 0, 0) == A::Changed && e.Source() == 0);
  CHECK(e.Press(B::X, 0, 0) == A::Changed && e.Source() == 2 && e.Now() == R(2));
  CHECK(e.Press(B::X, 0, 0) == A::Changed && e.Source() == 1 && !e.Dirty() && e.Press(B::X, 0, 0) == A::Refused);
  CHECK(e.Press(B::Up, 0, 0) == A::Moved && e.Where() == F::Colors && e.Color() == 9);
  CHECK(e.Press(B::B, 0, 0) == A::Leave && e.Press(B::Start, 0, 0) == A::Save);
  Editor none(R(1), {}, 0);
  none.Press(B::Down, 0, 0), none.Press(B::Down, 0, 0);
  CHECK(none.Where() == F::StartFrom && none.Press(B::Right, 0, 0) == A::None);
}

static void Sliders() {
  Editor e(R(1), {R(1)}, 0);
  const Rgb was = e.Now()[1];
  CHECK(e.Press(B::A, 0, 0) == A::Moved && e.Where() == F::Sliders && e.Now()[1] == was);  // looking changes nothing
  CHECK(e.Press(B::Up, 0, 0) == A::Moved && e.OnSlider() == Slider::Brightness);
  CHECK(e.Press(B::Down, 0, 0) == A::Moved && e.OnSlider() == Slider::Hue);
  for (int i = 0; i < 50; ++i) CHECK(e.Press(B::Right, i, 0) == A::Changed);
  CHECK(e.Steps() == 1 && e.Now()[1] != was && e.Now()[2] == R(1)[2]);  // one hold, one undo step, one color
  CHECK(e.Press(B::X, 0, 0) == A::Changed && e.Now()[1] == was && !e.Dirty());
  // to black and back: the hue stays
  e.Press(B::Up, 0, 0);
  const int hue = e.Values().h;
  for (int i = 0; i < 200; ++i) e.Press(B::Left, i, 0);
  CHECK(e.Now()[1] == Rgb{} && e.Values().h == hue && e.Press(B::Left, 0, 0) == A::Refused && e.Press(B::Left, 1, 0) == A::None);
  for (int i = 0; i < 200; ++i) e.Press(B::Right, i, 0);
  CHECK(e.Values().v == 100 && ToHsv(e.Now()[1]).h == hue);
  CHECK(e.Press(B::B, 0, 0) == A::Moved && e.Where() == F::Colors && !e.Dirty() && e.Steps() == 0);  // B: as before A
  e.Press(B::A, 0, 0), e.Press(B::Left, 0, 0);
  CHECK(e.Press(B::A, 0, 0) == A::Moved && e.Dirty() && e.Press(B::B, 0, 0) == A::AskLeave);
  e.Press(B::Right, 0, 0), e.Press(B::A, 0, 0), e.Press(B::Left, 0, 0), e.Press(B::A, 0, 0);
  CHECK(e.Color() == 2 && e.Press(B::Y, 0, 0) == A::Changed && e.Now()[2] == R(1)[2] && e.Dirty());
  CHECK(e.Press(B::Y, 0, 0) == A::Refused);
  CHECK(e.Press(B::YHeld, 0, 0) == A::Changed && !e.Dirty());
  CHECK(e.Press(B::X, 0, 0) == A::Changed && e.Dirty());  // also undone
  // undone past the moment the sliders opened: B doesn't bring back what can't be undone any more
  Editor u(R(1), {R(1)}, 0);
  u.Press(B::A, 0, 0), u.Press(B::Left, 0, 0), u.Press(B::A, 0, 0), u.Press(B::A, 0, 0);
  CHECK(u.Press(B::X, 0, 0) == A::Changed && u.Press(B::B, 0, 0) == A::Moved && !u.Dirty() && u.Steps() == 0);
}

// A direction held since the color grid moves the slider too: it has its own undo step (B-fork-palette-held-no-undo).
static void HeldIntoSliders() {
  Editor e(R(1), {R(1)}, 0);
  e.Press(B::A, 0, 0);
  const auto fresh = e.Press(B::Left, 0, 0);
  CHECK(fresh == A::Changed && e.Steps() == 1);
  const Row one = e.Now();
  e.Press(B::A, 0, 0), e.Press(B::Right, 0, 0), e.Press(B::A, 0, 0);  // color 2's sliders, Right still held
  for (int i = 1; i <= 5; ++i) e.Press(B::Left, i, 0);
  CHECK(!(e.Now() == one) && e.Steps() == 2);
  CHECK(e.Press(B::X, 0, 0) == A::Changed && e.Now() == one && e.Steps() == 1);
  // a hold across two sliders is two steps, one hold still one
  e.Press(B::Left, 0, 0), e.Press(B::Left, 1, 0), e.Press(B::Down, 0, 0), e.Press(B::Left, 2, 0), e.Press(B::Left, 3, 0);
  CHECK(e.Steps() == 3);
}

static void Blink() {
  Editor e(R(1), {R(1)}, 0);
  CHECK(e.Drawn(0, false) == e.Now());  // not when the page opens
  e.Press(B::Right, 0, 1000);
  const Row on = e.Drawn(1000, false);
  CHECK(on[2] == Against(e.Now()[2]) && on[1] == e.Now()[1] && e.Drawn(1150, false) == e.Now() && e.Drawn(1300, false) == on);
  CHECK(e.Drawn(1000 + Editor::kBlinkFor, false) == e.Now());
  CHECK(e.Drawn(4000, true) == on && e.Drawn(4150, true) == e.Now());  // LB held
  e.Press(B::A, 0, 1010);
  CHECK(e.Drawn(1010, false) == e.Now());  // not over the live preview
  CHECK((Against({255, 255, 255}) == Rgb{}) && (Against({}) == Rgb{255, 255, 255}));
}

// Any presses: the cursor stays inside, and undoing everything gives the opened colors.
static void Anything() {
  std::mt19937 rng(3);
  for (int run = 0; run < 300; ++run) {
    Editor e(R(1), {R(0), R(1), R(2)}, 1);
    for (int i = 0; i < 200; ++i) {
      const auto b = Button(rng() % 10);
      e.Press(b, 0, uint64_t(i) * 16);
      CHECK(e.Color() >= 1 && e.Color() <= 15 && e.Source() < 3);
    }
    while (e.Press(B::X, 0, 0) == A::Changed) {}
    CHECK(e.Steps() == 0);
    if (e.Where() == F::Colors) CHECK(!e.Dirty());
  }
}

static void NameAndPoint() {
  const Row r = R(1);
  Editor e(r, {r, R(2)}, 0, "Custom 1");
  CHECK(e.Name() == "Custom 1" && !e.Dirty());
  CHECK(e.Press(B::Down, 0, 0) == A::Moved && e.Press(B::Down, 0, 0) == A::Moved && e.Where() == F::StartFrom);
  CHECK(e.Press(B::Down, 0, 0) == A::Moved && e.Where() == F::Name && e.Press(B::Down, 0, 0) == A::None);
  CHECK(e.Press(B::Left, 0, 0) == A::None && e.Press(B::A, 0, 0) == A::Rename);
  CHECK(e.SetName("Rot") == A::Changed && e.Name() == "Rot" && e.Dirty() && e.SetName("Rot") == A::Moved && e.Steps() == 1);
  CHECK(e.Press(B::B, 0, 0) == A::AskLeave);
  CHECK(e.Press(B::X, 0, 0) == A::Changed && e.Name() == "Custom 1" && !e.Dirty());
  // the name stays when the colors go back or come from another row
  e.SetName("Rot");
  CHECK(e.Press(B::Up, 0, 0) == A::Moved && e.Press(B::Right, 0, 0) == A::Changed && e.Name() == "Rot" && e.Now() == R(2));
  CHECK(e.Press(B::YHeld, 0, 0) == A::Changed && e.Name() == "Rot" && e.Now() == r && e.Dirty());
  // pointing: from any row of the page; the color it already is on says nothing
  const int was = e.Color();
  CHECK(e.Point(was, 10) == A::Moved && e.Where() == F::Colors && e.Point(was, 11) == A::None);
  CHECK(e.Point(7, 20) == A::Moved && e.Color() == 7 && e.Values() == ToHsv(r[7]) && !(e.Drawn(21, false) == e.Now()));
  CHECK(e.Point(0, 30) == A::None && e.Point(16, 30) == A::None && e.Point(255, 30) == A::None && e.Color() == 7);
  // from the sliders: what was changed there is kept, one undo takes it back
  e.Press(B::A, 0, 40);
  e.Press(B::Down, 0, 40), e.Press(B::Down, 0, 40);
  CHECK(e.Press(B::Left, 0, 40) == A::Changed);
  const Row changed = e.Now();
  CHECK(e.Point(3, 50) == A::Moved && e.Where() == F::Colors && e.Color() == 3 && e.Now() == changed);
  CHECK(e.Press(B::X, 0, 60) == A::Changed && e.Now() == r);
  // a draft: changed as against the palette it belongs to
  Editor d(r, {r, R(2)}, 0, "Custom 1");
  d.Restore(R(2), 1, "Rot");
  CHECK(d.Dirty() && d.Now() == R(2) && d.Source() == 1 && d.Name() == "Rot" && d.Opened() == r);
  CHECK(d.Press(B::X, 0, 0) == A::Changed && !d.Dirty());
}

int main() {
  NameAndPoint();
  Color();
  Cursor();
  Sliders();
  HeldIntoSliders();
  Blink();
  Anything();
  std::printf(g_fail ? "test_palette_edit: %d FAILED\n" : "test_palette_edit: all ok\n", g_fail);
  return g_fail != 0;
}
