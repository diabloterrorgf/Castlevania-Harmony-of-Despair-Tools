// OpenHoD: the custom palette page as it is drawn (palette_page.h).
#include "palette_page.h"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>

namespace hod::chars::palette::page {
namespace {

constexpr uint32_t kGold = 0xD4AE5EFF, kGoldDim = 0x7A6340FF, kGoldBright = 0xF7D774FF;
// (both opaque: Character Select stays drawn behind the page, and its title and panels showed through)
constexpr uint32_t kPanelFill = 0x16131FFF, kDimColor = 0x0B0918FF, kHighlight = 0xD4AE5E38;
constexpr uint32_t kKnob = 0xEEE6D2FF, kKnobEdge = 0x201A14FF;
constexpr uint32_t kTextLight = 0xEEE6D2FF, kTextHint = 0xB4AB98FF, kTextOnKey = 0x000000FF;
constexpr float kLabelScale = 0.8f, kTitleScale = 1.0f, kHintScale = 0.65f, kLetterScale = 0.55f, kKeyScale = 0.7f;

void Frame(std::vector<Quad>& q, float x, float y, float w, float h, float t, uint32_t color, uint8_t level) {
  q.push_back(Rect(x, y, w, t, color, level));
  q.push_back(Rect(x, y + h - t, w, t, color, level));
  q.push_back(Rect(x, y + t, t, h - 2 * t, color, level));
  q.push_back(Rect(x + w - t, y + t, t, h - 2 * t, color, level));
}

// A panel as the sketch draws it: dark, a gold edge and a thin gold line inside it.
void Panel(std::vector<Quad>& q, const Box& b) {
  q.push_back(Rect(b.x, b.y, b.w, b.h, kPanelFill, kPanel));
  Frame(q, b.x, b.y, b.w, b.h, 3, kGold, kFrame);
  Frame(q, b.x + 9, b.y + 9, b.w - 18, b.h - 18, 2, kGold, kFrame);
}

// An outlined sample of a color.
void Sample(std::vector<Quad>& q, float x, float y, float w, float h, float edge, uint32_t edge_color, Rgb c) {
  q.push_back(Rect(x - edge, y - edge, w + 2 * edge, h + 2 * edge, edge_color, kBorder));
  q.push_back(Rect(x, y, w, h, Rgba(c), kFill));
}

Text At(std::string text, float x, float y, Align a, float scale, float room = 0, uint32_t color = kTextLight) {
  Text t;
  t.text = std::move(text);
  t.x = x, t.y = y, t.align = a, t.scale = scale, t.room = room, t.color = color;
  return t;
}

double Share(const Hsv& v, Slider s) {
  if (s == Slider::Hue) return v.h / 359.0;
  return (s == Slider::Saturation ? v.s : v.v) / 100.0;
}

}  // namespace

Quad Rect(float x, float y, float w, float h, uint32_t color, uint8_t level) { return Across(x, y, w, h, color, color, level); }

Quad Across(float x, float y, float w, float h, uint32_t left, uint32_t right, uint8_t level) {
  Quad q;
  const float xs[4] = {x, x + w, x + w, x}, ys[4] = {y, y, y + h, y + h};
  const uint32_t cs[4] = {left, right, right, left};
  for (int i = 0; i < 4; ++i) q.x[i] = xs[i], q.y[i] = ys[i], q.c[i] = cs[i];
  q.level = level;
  return q;
}

uint32_t Rgba(Rgb c, uint8_t a) { return uint32_t(c.r) << 24 | uint32_t(c.g) << 16 | uint32_t(c.b) << 8 | a; }

const std::vector<Key>& Keys() {
  static const std::vector<Key> keys = {
      {"A", 132, 40, 0x4E9E4EFF, Word::kChange},      {"B", 340, 40, 0xC0393BFF, Word::kBack},
      {"X", 530, 40, 0x3C6EC8FF, Word::kUndo},        {"Y", 765, 40, 0xD4A62AFF, Word::kReset},
      {"LB", 1016, 70, 0x6E6A78FF, Word::kShow},       {"START", 1300, 124, 0x6E6A78FF, Word::kSave},
  };
  return keys;
}

const std::vector<Key>& NameKeys() {
  static const std::vector<Key> keys = {
      {"A", 132, 40, 0x4E9E4EFF, Word::kEnter},       {"B", 340, 40, 0xC0393BFF, Word::kBack},
      {"X", 530, 40, 0x3C6EC8FF, Word::kDelete},      {"Y", 765, 40, 0xD4A62AFF, Word::kSpace},
      {"LB", 1016, 70, 0x6E6A78FF, Word::kLetters},    {"START", 1300, 124, 0x6E6A78FF, Word::kDone},
  };
  return keys;
}

namespace {

// The right panel while a name is typed: the name, the letters, the three keys.
void Typing(Scene& s, const NameGrid& n, const std::function<std::string(Word)>& say) {
  auto& q = s.quads;
  auto& t = s.texts;
  t.push_back(At(say(Word::kName), kLabelX, 182, Align::kLeft, kLabelScale));
  if (n.Pages() > 1)
    t.push_back(At(std::to_string(n.Page() + 1) + "/" + std::to_string(n.Pages()), kValueX, 182, Align::kRight, kLabelScale));
  q.push_back(Rect(kNameFieldX - 2, kNameFieldY - 2, kNameFieldW + 4, kNameFieldH + 4, kGoldDim, kBorder));
  q.push_back(Rect(kNameFieldX, kNameFieldY, kNameFieldW, kNameFieldH, kDimColor, kFill));
  t.push_back(At(n.Name() + "_", kNameFieldX + 18, kNameFieldY + 46, Align::kLeft, kLabelScale, kNameFieldW - 36));
  const auto cell = [&](float x, float y, float w, float h, bool chosen, std::string text, float scale) {
    const float edge = chosen ? 4.0f : 1.0f;
    q.push_back(Rect(x - edge, y - edge, w + 2 * edge, h + 2 * edge, chosen ? kGoldBright : kGoldDim, kBorder));
    q.push_back(Rect(x, y, w, h, chosen ? 0x3A3018FF : kPanelFill, kFill));
    t.push_back(At(std::move(text), x + w / 2, y + h / 2 + 14, Align::kMiddle, scale, w - 8));
  };
  const auto& letters = n.Letters();
  for (int i = 0; i < int(letters.size()); ++i) {
    const int row = i / NameGrid::kInRow, col = i % NameGrid::kInRow;
    cell(kCellX + float(col) * kCellStepX, kCellY + float(row) * kCellStepY, kCellW, kCellH,
         !n.OnKeys() && n.Row() == row && n.Column() == col, Utf8(letters[size_t(i)]), kLabelScale);
  }
  static const Word kNames[NameGrid::kKeys] = {Word::kSpace, Word::kDelete, Word::kDone};
  for (int i = 0; i < NameGrid::kKeys; ++i)
    cell(kCellX + float(i) * kNameKeyStep, kNameKeyY, kNameKeyW, kNameKeyH, n.OnKeys() && n.Column() == i, say(kNames[i]),
         kKeyScale);
}

void Bottom(Scene& s, const std::vector<Key>& keys, const std::function<std::string(Word)>& say) {
  for (size_t i = 0; i < keys.size(); ++i) {
    const Key& k = keys[i];
    const float x = k.x + k.w + kKeyGap, end = i + 1 < keys.size() ? keys[i + 1].x - kKeyGap : kBar.x + kBar.w - 20;
    s.quads.push_back(Rect(k.x, kKeyY, k.w, kKeyH, k.color, kFill));
    s.texts.push_back(At(k.letter, k.x + k.w / 2, kKeyY + kKeyH - 9, Align::kMiddle, kLetterScale, k.w, kTextOnKey));
    s.texts.push_back(At(say(k.word), x, kBarFoot, Align::kLeft, kKeyScale, end - x));
  }
}

}  // namespace

Scene Build(const Editor& e, const std::function<std::string(Word)>& say, const std::string& source, const NameGrid* typing) {
  Scene s;
  auto& q = s.quads;
  auto& t = s.texts;
  q.push_back(Rect(-1000, -500, 3920, 2080, kDimColor, kDim));  // (wider than any picture shape)
  for (const Box& b : {kLeftPanel, kRightPanel, kBar}) Panel(q, b);
  t.push_back(At(say(Word::kTitle), kTitleX, kTitleY, Align::kMiddle, kTitleScale, 0, kGold));

  t.push_back(At(say(Word::kHint), kSpriteX, kHintY, Align::kMiddle, kHintScale, kLeftPanel.w - 60, kTextHint));
  if (typing) {
    Typing(s, *typing, say);
    Bottom(s, NameKeys(), say);
    return s;
  }

  // the 15 colors
  const Editor::Focus focus = e.Where();
  t.push_back(At(say(Word::kColors), kLabelX, 182, Align::kLeft, kLabelScale, 0, kGold));
  for (int i = 1; i <= Editor::kColorsShown; ++i) {
    const int n = i - 1, row = n / Editor::kInRow, col = n % Editor::kInRow;
    const bool chosen = i == e.Color();
    const uint32_t edge = !chosen ? kGoldDim : focus == Editor::Focus::StartFrom || focus == Editor::Focus::Name ? kGold : kGoldBright;
    Sample(q, kSwatchX + col * kSwatchStep, kSwatchY[row], kSwatchSize, kSwatchSize, chosen ? 5.0f : 2.0f, edge,
           e.Now()[size_t(i)]);
  }

  // the sliders
  static const Word kWords[kSliders] = {Word::kHue, Word::kSaturation, Word::kBrightness};
  const Hsv& v = e.Values();
  for (int i = 0; i < kSliders; ++i) {
    const Slider sl = Slider(i);
    const float y = kBarY[i];
    if (focus == Editor::Focus::Sliders && e.OnSlider() == sl)
      q.push_back(Rect(kLabelX - 14, y - 12, kValueX + 24 - (kLabelX - 14), kBarH + 24, kHighlight, kFrame));
    q.push_back(Rect(kBarX - 2, y - 2, kBarW + 4, kBarH + 4, kGoldDim, kBorder));
    const int parts = sl == Slider::Hue ? 6 : 1;  // (the hue circle's six corners; the others are straight in RGB)
    for (int p = 0; p < parts; ++p) {
      const double a = double(p) / parts, b = double(p + 1) / parts;
      q.push_back(Across(kBarX + float(a) * kBarW, y, float(b - a) * kBarW, kBarH, Rgba(BarColor(v, sl, a)),
                         Rgba(BarColor(v, sl, b)), kFill));
    }
    const float kx = kBarX + float(Share(v, sl)) * kBarW;
    q.push_back(Rect(kx - 8, y - 9, 16, kBarH + 18, kKnobEdge, kMark));
    q.push_back(Rect(kx - 5, y - 6, 10, kBarH + 12, kKnob, kTop));
    const int value = sl == Slider::Hue ? v.h : sl == Slider::Saturation ? v.s : v.v;
    t.push_back(At(say(kWords[i]), kLabelX, y + kBarH / 2 + 14, Align::kLeft, kLabelScale));
    t.push_back(At(std::to_string(value), kValueX, y + kBarH / 2 + 14, Align::kRight, kLabelScale));
  }

  // before and now, the hex code
  const Rgb now = e.Now()[size_t(e.Color())], before = e.Opened()[size_t(e.Color())];
  Sample(q, kBeforeX, kSampleY, kSampleW, kSampleH, 2, kGoldDim, before);
  Sample(q, kNowX, kSampleY, kSampleW, kSampleH, 2, kGoldDim, now);
  t.push_back(At(say(Word::kBeforeNow), kLabelX, kSampleY + kSampleH / 2 + 14, Align::kLeft, kLabelScale));
  t.push_back(At(Hex(now), kValueX, kSampleY + kSampleH / 2 + 14, Align::kRight, kLabelScale));
  q.push_back(Rect(890, kLineY, 900, 2, kGoldDim, kFrame));

  // start from, name
  if (focus == Editor::Focus::StartFrom)
    q.push_back(Rect(kLabelX - 14, kStartY - 40, kValueX + 24 - (kLabelX - 14), 52, kHighlight, kFrame));
  if (focus == Editor::Focus::Name)
    q.push_back(Rect(kLabelX - 14, kNameY - 40, kValueX + 24 - (kLabelX - 14), 52, kHighlight, kFrame));
  const float cy = kStartY - 14;
  Quad left, right;
  const float lx[4] = {kArrowLeftX, kArrowLeftX + 18, kArrowLeftX + 18, kArrowLeftX};
  const float ly[4] = {cy, cy - 13, cy + 13, cy};
  const float rx[4] = {kArrowRightX, kArrowRightX + 18, kArrowRightX + 18, kArrowRightX};
  const float ry[4] = {cy - 13, cy, cy, cy + 13};
  for (int i = 0; i < 4; ++i) {
    left.x[i] = lx[i], left.y[i] = ly[i], right.x[i] = rx[i], right.y[i] = ry[i];
    left.c[i] = right.c[i] = kGold;
  }
  left.level = right.level = kFill;
  q.push_back(left);
  q.push_back(right);
  t.push_back(At(say(Word::kStartFrom), kLabelX, kStartY, Align::kLeft, kLabelScale));
  t.push_back(At(source, kStartMiddleX + 9, kStartY, Align::kMiddle, kLabelScale, kStartRoom));
  t.push_back(At(say(Word::kName), kLabelX, kNameY, Align::kLeft, kLabelScale));
  t.push_back(At(e.Name(), kBarX, kNameY, Align::kLeft, kLabelScale, kValueX - kBarX));

  Bottom(s, Keys(), say);
  return s;
}

int Pointer::X() const { return int(std::floor(x_)); }
int Pointer::Y() const { return int(std::floor(y_)); }

bool Pointer::Move(float right, float up, const FramePixels& f, int chosen, uint64_t now_ms) {
  const float tilt = std::sqrt(right * right + up * up), size = std::min(1.0f, tilt);
  if (f.Empty() || !(tilt > kDead)) {  // (also when a value isn't a number)
    last_ = 0;
    return false;
  }
  if (!shown_) {
    int px = f.x + f.w / 2, py = f.y + f.h / 2;
    f.Nearest(uint8_t(chosen), &px, &py);
    x_ = float(px) + 0.5f, y_ = float(py) + 0.5f;
    shown_ = true, last_ = now_ms;
    return true;
  }
  // (a frame's time at most, so a pause doesn't throw it across; a small tilt moves it pixel by pixel)
  const float dt = last_ ? float(std::min<uint64_t>(now_ms - last_, 50)) / 1000.0f : 0.0f;
  last_ = now_ms;
  const float part = (size - kDead) / (1 - kDead), step = kPixelsPerSecond * (0.12f + 0.88f * part * part) * dt / size;
  x_ = std::clamp(x_ + right * step, float(f.x), float(f.x + f.w) - 0.01f);
  y_ = std::clamp(y_ - up * step, float(f.y), float(f.y + f.h) - 0.01f);
  return true;
}

std::vector<Quad> PointerPicture(int px, int py, float sx, float sy, int k) {
  const float x = sx + float(px * k), y = sy + float(py * k), s = float(k);
  std::vector<Quad> q;
  Frame(q, x - 4, y - 4, s + 8, s + 8, 4, 0x000000FF, kMark);  // dark, then light inside: seen on any color
  Frame(q, x - 3, y - 3, s + 6, s + 6, 2, 0xFFFFFFFF, kTop);
  for (const auto& [dx, dy, w, h] : {std::array<float, 4>{s / 2 - 2, -22, 4, 16}, std::array<float, 4>{s / 2 - 2, s + 6, 4, 16},
                                    std::array<float, 4>{-22, s / 2 - 2, 16, 4}, std::array<float, 4>{s + 6, s / 2 - 2, 16, 4}}) {
    q.push_back(Rect(x + dx - 1, y + dy - 1, w + 2, h + 2, 0x000000FF, kMark));
    q.push_back(Rect(x + dx, y + dy, w, h, 0xFFFFFFFF, kTop));
  }
  return q;
}

std::string Hex(Rgb c) {
  char b[8];
  std::snprintf(b, sizeof b, "#%02X%02X%02X", c.r, c.g, c.b);
  return b;
}

int SpriteScale(uint32_t height) {
  if (!height) return 6;  // (whole pixels on both of the game's own: 4 on 720 lines, 6 on 1080)
  for (int k = 6; k >= 1; --k)
    if ((uint64_t(k) * height) % 1080 == 0) return k;
  return 6;
}

float OnPixel(float units, uint32_t height) {
  if (!height) height = 1080;
  const double pixel = 1080.0 / height;
  return float(std::round(units / pixel) * pixel);
}

std::vector<Quad> CustomPicture(int x, int y) {
  std::vector<Quad> q;
  const float left = float(x) - 28, top = float(y) - 92;
  Frame(q, left - 3, top - 3, 62, 62, 3, kGold, kBorder);
  const uint32_t colors[4] = {0xC8383CFF, 0xE0B040FF, 0x48A050FF, 0x3C64C8FF};
  for (int i = 0; i < 4; ++i) q.push_back(Rect(left + 28 * float(i % 2), top + 28 * float(i / 2), 28, 28, colors[i], kFill));
  return q;
}

}  // namespace hod::chars::palette::page
