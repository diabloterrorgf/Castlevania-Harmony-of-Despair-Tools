// openhod: the custom palette page as it is drawn (src/hod/chars/palette_page.h).
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <string>

#include "../chars/palette_page.h"

using namespace hod::chars::palette;
using namespace hod::chars::palette::page;

static int g_fail = 0;
#define CHECK(c) \
  do { if (!(c)) { std::printf("FAIL line %d: %s\n", __LINE__, #c); ++g_fail; } } while (0)

static Row R() {
  Row r;
  for (int i = 1; i < kRowColors; ++i) r[size_t(i)] = {uint8_t(i * 16), uint8_t(200 - i * 9), uint8_t(i * 7)};
  return r;
}

static std::string Say(Word w) { return "w" + std::to_string(int(w)); }

static bool Has(const Scene& s, const std::string& text) {
  return std::any_of(s.texts.begin(), s.texts.end(), [&](const Text& t) { return t.text == text; });
}
static size_t Count(const Scene& s, uint32_t c, uint8_t level) {
  return size_t(std::count_if(s.quads.begin(), s.quads.end(), [&](const Quad& q) {
    return q.level == level && q.c[0] == c && q.c[1] == c && q.c[2] == c && q.c[3] == c;
  }));
}
static const Quad* Find(const Scene& s, float x, float y, uint8_t level) {
  for (const Quad& q : s.quads)
    if (q.level == level && q.x[0] == x && q.y[0] == y) return &q;
  return nullptr;
}

static void Quads() {
  const Quad q = Across(10, 20, 30, 40, 1, 2, kFill);
  CHECK(q.x[0] == 10 && q.x[1] == 40 && q.x[2] == 40 && q.x[3] == 10 && q.y[0] == 20 && q.y[2] == 60 && q.y[3] == 60);
  CHECK(q.c[0] == 1 && q.c[1] == 2 && q.c[2] == 2 && q.c[3] == 1 && q.level == kFill);
  CHECK(Rgba({0x3C, 0x60, 0xBE}) == 0x3C60BEFFu && Rgba({1, 2, 3}, 0x40) == 0x01020340u);
  CHECK(Hex({0x3C, 0x60, 0xBE}) == "#3C60BE" && Hex({0, 0, 0}) == "#000000");
}

static void Page() {
  const Row r = R();
  Editor e(r, {r, r}, 0, "Custom 1");
  Scene s = Build(e, Say, "Color 1");
  for (const Quad& q : s.quads) CHECK(q.level < kLevels);
  CHECK(s.quads.size() < 256);  // (one packet a level at most: palette_page_game.cpp splits more anyway)
  // every color in its place, the chosen one (1) with the wide bright edge
  for (int i = 1; i <= 15; ++i) {
    const int n = i - 1;
    const Quad* f = Find(s, kSwatchX + (n % 8) * kSwatchStep, kSwatchY[n / 8], kFill);
    CHECK(f && f->c[0] == Rgba(r[size_t(i)]));
  }
  CHECK(Find(s, kSwatchX - 5, kSwatchY[0] - 5, kBorder) && Find(s, kSwatchX + kSwatchStep - 2, kSwatchY[0] - 2, kBorder));
  // the hue bar's six parts lead from hue 0 to 359 at the color's saturation and brightness
  const Hsv v = e.Values();
  const Quad* h0 = Find(s, kBarX, kBarY[0], kFill);
  CHECK(h0 && h0->c[0] == Rgba(BarColor(v, Slider::Hue, 0)) && h0->c[1] == Rgba(BarColor(v, Slider::Hue, 1.0 / 6)));
  const Quad* sat = Find(s, kBarX, kBarY[1], kFill);
  CHECK(sat && sat->c[0] == Rgba(BarColor(v, Slider::Saturation, 0)) && sat->c[1] == Rgba(BarColor(v, Slider::Saturation, 1)));
  // values and texts
  CHECK(Has(s, std::to_string(v.h)) && Has(s, std::to_string(v.s)) && Has(s, std::to_string(v.v)) && Has(s, Hex(r[1])));
  CHECK(Has(s, "Color 1") && Has(s, "Custom 1") && Has(s, Say(Word::kTitle)) && Has(s, Say(Word::kSave)) &&
        Has(s, "START") && Has(s, Say(Word::kHint)));
  // no highlight on the colors; on the sliders the hue row has one, then the saturation row
  const uint32_t hl = 0xD4AE5E38;
  CHECK(Count(s, hl, kFrame) == 0);
  e.Press(Button::A, 0, 0);
  s = Build(e, Say, "");
  CHECK(Count(s, hl, kFrame) == 1 && Find(s, kLabelX - 14, kBarY[0] - 12, kFrame));
  e.Press(Button::Down, 0, 0);
  e.Press(Button::Right, 0, 0);  // more saturation: the knob moves, the value follows
  s = Build(e, Say, "");
  CHECK(Find(s, kLabelX - 14, kBarY[1] - 12, kFrame) && Has(s, std::to_string(e.Values().s)) && Has(s, Hex(e.Now()[1])));
  const float kx = kBarX + float(e.Values().s / 100.0) * kBarW;
  CHECK(Find(s, kx - 8, kBarY[1] - 9, kMark) && Find(s, kx - 5, kBarY[1] - 6, kTop));
  // before / now
  CHECK(Find(s, kBeforeX, kSampleY, kFill)->c[0] == Rgba(r[1]) && Find(s, kNowX, kSampleY, kFill)->c[0] == Rgba(e.Now()[1]));
  // start from: its row lit
  e.Press(Button::A, 0, 0);
  e.Press(Button::Down, 0, 0);
  e.Press(Button::Down, 0, 0);
  CHECK(e.Where() == Editor::Focus::StartFrom);
  s = Build(e, Say, "");
  CHECK(Count(s, hl, kFrame) == 1 && Find(s, kLabelX - 14, kStartY - 40, kFrame));
  // the name under it
  e.Press(Button::Down, 0, 0);
  CHECK(e.Where() == Editor::Focus::Name);
  s = Build(e, Say, "");
  CHECK(Count(s, hl, kFrame) == 1 && Find(s, kLabelX - 14, kNameY - 40, kFrame));
  // the sketch's places: the panels inside the 16:9 picture, the colors and bars inside the right panel
  for (const Box& b : {kLeftPanel, kRightPanel, kBar}) CHECK(b.x >= 0 && b.y >= 0 && b.x + b.w <= 1920 && b.y + b.h <= 1080);
  CHECK(kSwatchX + 7 * kSwatchStep + kSwatchSize < kRightPanel.x + kRightPanel.w && kValueX < kRightPanel.x + kRightPanel.w);
  CHECK(kBarX + kBarW < kValueX - 60 && kSpriteX == kLeftPanel.x + kLeftPanel.w / 2);
  for (const Key& k : Keys()) CHECK(k.x > kBar.x && k.x + k.w < kBar.x + kBar.w);
}

// What lies behind (x, y): the quads there, level by level, blended.
static Rgb Behind(const Scene& s, float x, float y) {
  double c[3] = {255, 0, 255};  // (nothing of Character Select may come through: a color no text is read on)
  for (uint8_t level = 0; level < kLevels; ++level)
    for (const Quad& q : s.quads) {
      if (q.level != level || q.y[0] == q.y[2] || x < q.x[0] || x >= q.x[1] || y < q.y[0] || y >= q.y[2]) continue;
      const double t = (x - q.x[0]) / (q.x[1] - q.x[0]), a = (q.c[0] & 0xFF) / 255.0;
      for (int i = 0; i < 3; ++i) {
        const double v = ((q.c[0] >> (24 - 8 * i)) & 0xFF) * (1 - t) + ((q.c[1] >> (24 - 8 * i)) & 0xFF) * t;
        c[i] = c[i] * (1 - a) + v * a;
      }
    }
  return {uint8_t(c[0]), uint8_t(c[1]), uint8_t(c[2])};
}
static double Light(Rgb c) {
  const auto f = [](uint8_t v) { return v <= 10 ? v / 255.0 / 12.92 : std::pow((v / 255.0 + 0.055) / 1.055, 2.4); };
  return 0.2126 * f(c.r) + 0.7152 * f(c.g) + 0.0722 * f(c.b);
}
static double Contrast(Rgb a, Rgb b) {
  const double x = Light(a), y = Light(b);
  return (std::max(x, y) + 0.05) / (std::min(x, y) + 0.05);
}

// B-fork-palette-page-text-dark: every text was black on the dark panels. Each text against what lies behind its letters: 7 to
// 1 at least, the letters on the buttons' pictures 3.5.
static void ReadableIn(const Scene& s, const char* what) {
  for (const Text& t : s.texts) {
    CHECK((t.color & 0xFF) == 0xFF);
    const bool key = t.y > kKeyY && t.y < kKeyY + kKeyH - 5 && t.align == Align::kMiddle;
    const float w = std::min(float(t.text.size()) * 16 * t.scale, t.room > 0 ? t.room : 1000.0f);
    const float left = t.align == Align::kLeft ? t.x : t.align == Align::kRight ? t.x - w : t.x - w / 2;
    double worst = 100;
    for (float x = left; x <= left + w; x += 3)
      for (float up = 2; up < 26 * t.scale; up += 4)
        worst = std::min(worst, Contrast({uint8_t(t.color >> 24), uint8_t(t.color >> 16), uint8_t(t.color >> 8)}, Behind(s, x, t.y - up)));
    if (worst < (key ? 3.5 : 7.0)) {
      std::printf("FAIL %s: \"%s\" at %.0f, %.0f has a contrast of %.1f\n", what, t.text.c_str(), t.x, t.y, worst);
      ++g_fail;
    }
  }
}
static void Readable() {
  const Row r = R();
  Editor e(r, {r, r}, 0, "Custom 1");
  const auto page = [&](const char* what) { ReadableIn(Build(e, Say, "Color 1"), what); };
  page("colors");
  e.Press(Button::A, 0, 0);
  for (const char* what : {"hue", "saturation", "brightness"}) {  // (each row lit in turn)
    page(what);
    e.Press(Button::Down, 0, 0);
  }
  e = Editor(r, {r, r}, 0, "Custom 1");
  for (int i = 0; i < 4; ++i) e.Press(Button::Down, 0, 0), page("further down");
  NameGrid n("Rot", NameLetters(false, [](uint32_t c) { return c < 0x80; }));
  for (int i = 0; i < 3; ++i) ReadableIn(Build(e, Say, "", &n), "letter grid"), n.Press(Button::Up);
  // nothing behind the page comes through, on any picture shape
  const Scene s = Build(e, Say, "");
  for (float x = -900; x < 2900; x += 37)
    for (float y = -480; y < 1500; y += 41) {
      const Rgb c = Behind(s, x, y);
      CHECK(!(c.r == 255 && c.g == 0 && c.b == 255));
    }
  for (const Quad& q : s.quads)
    if (q.level <= kPanel) CHECK((q.c[0] & 0xFF) == 0xFF);
}

static void Scale() {
  CHECK(SpriteScale(0) == 6 && SpriteScale(1080) == 6 && SpriteScale(720) == 6 && SpriteScale(1440) == 6);
  CHECK(SpriteScale(900) == 6 && SpriteScale(810) == 4 && SpriteScale(2160) == 6);
  for (uint32_t h : {720u, 810u, 900u, 1080u, 1440u, 2160u}) CHECK((uint64_t(SpriteScale(h)) * h) % 1080 == 0);
  const float p = OnPixel(445.4f, 720);  // (1.5 units a pixel)
  CHECK(std::fabs(p / 1.5f - std::round(p / 1.5f)) < 1e-4f && std::fabs(p - 445.4f) <= 0.75f);
  CHECK(OnPixel(10.4f, 1080) == 10.0f && OnPixel(10.4f, 0) == 10.0f);
}

static void Custom() {
  const auto q = CustomPicture(800, 639);
  CHECK(q.size() == 8);
  for (const Quad& x : q) CHECK(x.x[0] >= 800 - 44 && x.x[1] <= 800 + 44 && x.y[0] >= 639 - 120 && x.y[2] <= 639);
}

static void Typing() {
  const Row r = R();
  Editor e(r, {r}, 0, "Custom 1");
  NameGrid n("Rot", NameLetters(false, [](uint32_t c) { return c < 0x80; }));
  Scene s = Build(e, Say, "Color 1", &n);
  CHECK(Has(s, "Rot_") && Has(s, "A") && Has(s, "Z") && Has(s, "1/2") && Has(s, Say(Word::kSpace)) && Has(s, Say(Word::kLetters)));
  CHECK(!Has(s, "Color 1") && !Has(s, Say(Word::kStartFrom)) && Has(s, Say(Word::kHint)));  // (the right panel is the grid's)
  CHECK(Count(s, 0xF7D774FF, kBorder) == 1);  // one chosen
  n.Press(Button::Up);
  s = Build(e, Say, "Color 1", &n);
  CHECK(Count(s, 0xF7D774FF, kBorder) == 1);
  CHECK(kCellX + 9 * kCellStepX + kCellW < kRightPanel.x + kRightPanel.w - 11);
  CHECK(kCellY + 4 * kCellStepY + kCellH < kNameKeyY && kNameKeyY + kNameKeyH < kRightPanel.y + kRightPanel.h - 11);
  CHECK(kCellX + 2 * kNameKeyStep + kNameKeyW < kRightPanel.x + kRightPanel.w - 11);
}

static void Pointing() {
  FramePixels f;
  f.x = -2, f.y = -4, f.w = 4, f.h = 4;
  f.colors = {0, 1, 1, 0, 2, 2, 2, 2, 3, 3, 3, 3, 0, 5, FramePixels::kOther, 0};
  Pointer p;
  CHECK(!p.Shown() && !p.Move(0.1f, 0.1f, f, 3, 1000) && !p.Shown() && !p.Move(1, 0, FramePixels{}, 3, 1000));
  CHECK(p.Move(1, 0, f, 3, 1000) && p.Shown() && p.X() == 0 && p.Y() == -2 && f.At(p.X(), p.Y()) == 3);  // on the chosen color
  uint64_t t = 1000;
  for (int i = 0; i < 100; ++i) p.Move(1, 0, f, 3, t += 16);
  CHECK(p.X() == 1 && p.Y() == -2);  // the box's edge
  for (int i = 0; i < 100; ++i) p.Move(0, 1, f, 3, t += 16);
  CHECK(p.X() == 1 && p.Y() == -4 && f.At(p.X(), p.Y()) == 0);  // up is up
  for (int i = 0; i < 100; ++i) p.Move(-1, -1, f, 3, t += 16);
  CHECK(p.X() == -2 && p.Y() == -1);
  // a full tilt goes kPixelsPerSecond, a pause is no jump
  f.w = 400, f.h = 1, f.x = 0, f.y = 0, f.colors.assign(400, 1);
  Pointer q;
  q.Move(1, 0, f, 9, t);  // (color 9 isn't there: the middle)
  CHECK(q.X() == 200);
  for (int i = 0; i < 50; ++i) q.Move(1, 0, f, 9, t += 20);
  CHECK(std::abs(q.X() - 245) <= 1);
  q.Move(1, 0, f, 9, t += 5000);
  CHECK(q.X() <= 248);
  const float nan = std::nanf("");
  CHECK(!q.Move(nan, 0, f, 9, t += 20) && q.X() <= 248);
  q.Hide();
  CHECK(!q.Shown());
  // the marker leaves the pixel itself free
  for (const Quad& m : PointerPicture(3, -5, 445, 800, 6)) {
    const float x = 445 + 18, y = 800 - 30;
    CHECK(m.x[1] <= x || m.x[0] >= x + 6 || m.y[2] <= y || m.y[0] >= y + 6);
    CHECK(m.level == kMark || m.level == kTop);
  }
}

int main() {
  Typing();
  Readable();
  Pointing();
  Quads();
  Page();
  Scale();
  Custom();
  if (g_fail) {
    std::printf("test_palette_page: %d FAILED\n", g_fail);
    return 1;
  }
  std::printf("test_palette_page: all passed\n");
  return 0;
}
