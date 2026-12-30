/**
 * @file        ui/native/native_draw.h
 * @brief       Builds a NativeOverlayFrame from rectangles and text (OpenHoD fork, F8a)
 */

#pragma once

#include <string>
#include <string_view>
#include <vector>

#include <rex/overlay_renderer.h>
#include <rex/types.h>

#include "ui/native/native_font.h"

namespace rex::ui::native {

/** RGBA8 with red in the low byte, as the overlay vertex wants it. */
constexpr u32 Rgba(u32 r, u32 g, u32 b, u32 a = 255) {
  return (r & 0xFF) | ((g & 0xFF) << 8) | ((b & 0xFF) << 16) | ((a & 0xFF) << 24);
}

/** The color with its alpha multiplied by a factor 0 to 1. */
u32 Fade(u32 color, f32 factor);

struct Rect {
  f32 left = 0.0f;
  f32 top = 0.0f;
  f32 right = 0.0f;
  f32 bottom = 0.0f;

  f32 Width() const { return right - left; }
  f32 Height() const { return bottom - top; }
  bool Contains(f32 x, f32 y) const { return x >= left && x < right && y >= top && y < bottom; }
};

/** Greedy word wrap: lines no wider than max_width, broken at spaces, or inside a word that is
 *  wider than a line by itself; '\n' breaks a line. */
std::vector<std::u32string> WrapText(Font& font, std::u32string_view text, f32 max_width);

class DrawList {
 public:
  /** Starts a frame of the given size in window pixels into `frame`, which it clears. */
  void Begin(NativeOverlayFrame& frame, Font& font, f32 width, f32 height);
  /** Ends the frame: takes the font's atlas. */
  void End();

  void FillRect(const Rect& rect, u32 color);
  /** A frame of the given thickness inside the rectangle. */
  void StrokeRect(const Rect& rect, f32 thickness, u32 color);
  /**
   * Any four-cornered shape (corners in order around it, two triangles 0-1-2 and 0-2-3). Without
   * u and v it is solid; with them it samples the given atlas (0 the font's, 1 the frame's layer
   * atlas). Nothing is drawn for a corner that is not finite or a fully clear color.
   */
  void Polygon(const f32* x, const f32* y, const f32* u, const f32* v, u32 color, u8 atlas);

  /** Text with its line's top at y. Returns the pen's x after the text. */
  f32 Text(f32 x, f32 y, u32 color, std::u32string_view text);

  /** Clips what follows to a rectangle until PopClip. */
  void PushClip(const Rect& rect);
  void PopClip();

 private:
  void Quad(f32 x0, f32 y0, f32 x1, f32 y1, f32 u0, f32 v0, f32 u1, f32 v1, u32 color);
  void StartCommand();
  /** Room for n more vertices in a command sampling atlas: a new command when needed. */
  NativeOverlayCommand& CommandFor(size_t vertices, u8 atlas);

  NativeOverlayFrame* frame_ = nullptr;
  Font* font_ = nullptr;
  std::vector<Rect> clips_;
  u8 atlas_ = 0;
};

}  // namespace rex::ui::native
