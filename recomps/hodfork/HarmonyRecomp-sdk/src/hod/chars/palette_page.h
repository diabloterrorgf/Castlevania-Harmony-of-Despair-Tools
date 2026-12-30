// OpenHoD: the custom palette page as it is drawn (OPENHOD_CUSTOM_PALETTES.md section 3 and its approved sketch
// docs/research/custom_palette_page.png, which is 1280x720: every place here is the sketch's times 1.5). The page's logic
// is palette_edit.h's Editor; the game's side (draw calls, input, files) is ports/palette_page_game.cpp.
//
// The page is flat quads with a color in each corner (gradients cost nothing) and texts placed by the game's text draw.
// No SDK headers: unit-tested natively (src/hod/tests/test_palette_page.cpp).
#pragma once

#include <cstdint>
#include <functional>
#include <string>
#include <vector>

#include "palette_edit.h"
#include "palette_name.h"
#include "palette_pixels.h"

namespace hod::chars::palette::page {

// A quad of the menu's 1920x1080 units, corners in ring order (top left, top right, bottom right, bottom left), a color
// in each (R, G, B, A from the top byte). Two equal corners make a triangle.
struct Quad {
  float x[4] = {}, y[4] = {};
  uint32_t c[4] = {};
  uint8_t level = 0;  // what lies over what: a higher level is drawn in front (Level)
};
enum Level : uint8_t { kDim = 0, kPanel, kFrame, kBorder, kFill, kMark, kTop, kLevels };
Quad Rect(float x, float y, float w, float h, uint32_t color, uint8_t level);
// Left color to right color.
Quad Across(float x, float y, float w, float h, uint32_t left, uint32_t right, uint8_t level);
uint32_t Rgba(Rgb c, uint8_t a = 255);

// The page's own words (each a ForkText row: palette_page_game.cpp says them in the player's language).
enum class Word : uint8_t {
  kTitle, kColors, kHue, kSaturation, kBrightness, kBeforeNow, kStartFrom, kName, kHint,
  kChange, kBack, kUndo, kReset, kShow, kSave,
  kEnter, kDelete, kSpace, kLetters, kDone,  // (the letter grid's)
  kWords,
};
enum class Align : uint8_t { kLeft, kMiddle, kRight };
struct Text {
  std::string text;
  float x = 0, y = 0;  // y: the text's foot
  Align align = Align::kLeft;
  float scale = 1;
  float room = 0;      // the widest it may be (0: any)
  uint32_t color = 0;  // (R, G, B, A from the top byte: light on the dark page, dark on a button's picture)
};

// ---- places (1920x1080 units) ----
struct Box {
  float x, y, w, h;
};
inline constexpr Box kLeftPanel{90, 120, 710, 810}, kRightPanel{850, 120, 980, 810}, kBar{90, 960, 1740, 80};
inline constexpr float kTitleX = 960, kTitleY = 86;
inline constexpr float kLabelX = 900;                      // the right panel's labels
inline constexpr float kSwatchX = 900, kSwatchStep = 113, kSwatchSize = 93, kSwatchY[2] = {205, 316};
inline constexpr float kBarX = 1130, kBarW = 560, kBarH = 39, kBarY[kSliders] = {472, 552, 632};
inline constexpr float kValueX = 1778;                     // the values' and the hex code's right edge
inline constexpr float kBeforeX = 1130, kNowX = 1290, kSampleW = 120, kSampleY = 706, kSampleH = 48;
inline constexpr float kLineY = 790;
inline constexpr float kStartY = 846, kNameY = 900;        // the rows' feet
inline constexpr float kArrowLeftX = 1140, kArrowRightX = 1480, kStartMiddleX = 1310, kStartRoom = 290;
inline constexpr float kSpriteX = 445, kSpriteFoot = 840;  // the large sprite: the middle of the left panel, its feet
inline constexpr float kHintY = 905;
inline constexpr float kBarFoot = 1014;                    // the bottom line's texts

// The bottom line's buttons, left to right: its picture's place and what it says.
struct Key {
  const char* letter;  // drawn on its picture
  float x, w;          // the picture's left edge and width (a round button is as wide as high)
  uint32_t color;
  Word word;
};
inline constexpr float kKeyY = 982, kKeyH = 36;
inline constexpr float kKeyGap = 16;  // between a picture and its words; at least twice that to the next picture (test_texts)
const std::vector<Key>& Keys();
const std::vector<Key>& NameKeys();  // while a name is typed

// Everything the page draws but the sprite: the quads and the texts. `say` gives a word in the player's language;
// `source` is the "Start from" row's entry ("Color 3" or a look's name), `name` the palette's.
struct Scene {
  std::vector<Quad> quads;
  std::vector<Text> texts;
};
// `typing`: the letter grid is open: it takes the right panel's place.
Scene Build(const Editor& e, const std::function<std::string(Word)>& say, const std::string& source,
            const NameGrid* typing = nullptr);

// ---- the letter grid, in the right panel ----
inline constexpr float kNameFieldX = 900, kNameFieldY = 215, kNameFieldW = 880, kNameFieldH = 64;
inline constexpr float kCellX = 900, kCellY = 318, kCellStepX = 88.9f, kCellStepY = 82, kCellW = 80, kCellH = 72;
inline constexpr float kNameKeyY = 748, kNameKeyStep = 298, kNameKeyW = 284, kNameKeyH = 72;

// ---- pointing at the sprite ----
// The pointer moves over the frame's pixels with the right stick. Positions are sprite pixels relative to the frame's pivot.
class Pointer {
 public:
  bool Shown() const { return shown_; }
  void Hide() { shown_ = false, last_ = 0; }
  // The stick (-1 to 1, right and up positive). Under kDead nothing moves. It comes up on a pixel of `chosen` and stays in the
  // frame's box. True: it was moved or came up.
  bool Move(float right, float up, const FramePixels& f, int chosen, uint64_t now_ms);
  int X() const;  // the pixel it is on
  int Y() const;
  static constexpr float kDead = 0.25f, kPixelsPerSecond = 45;

 private:
  bool shown_ = false;
  float x_ = 0, y_ = 0;
  uint64_t last_ = 0;
};
// The marker around the pixel at (px, py) of a sprite whose pivot is drawn at (sx, sy) at scale k: it leaves the pixel free.
std::vector<Quad> PointerPicture(int px, int py, float sx, float sy, int k);

// "#3C60BE".
std::string Hex(Rgb c);

// The large sprite's scale: the biggest of 6, 5, ... 1 that gives whole screen pixels per sprite pixel on a back buffer
// `height` lines high (0: the game's own, 720 or 1080). The menu's 1080 units are drawn on `height` lines.
int SpriteScale(uint32_t height);
// A place in menu units moved to the nearest whole screen pixel.
float OnPixel(float units, uint32_t height);

// The Custom entry's picture in the picker: four colors in a square, its feet at (x, y).
std::vector<Quad> CustomPicture(int x, int y);

}  // namespace hod::chars::palette::page
