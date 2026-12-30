// OpenHoD: which of its colors a body shows at each pixel of a frame, for choosing a color by pointing at the sprite
// (OPENHOD_CUSTOM_PALETTES.md section 3; row T-recomp-fork-palette-more). Composed from the body's .opd and its pages
// (.csr, 4 bits a pixel) as the game composes a frame (sub_823D42B0): parts in order, later ones over earlier ones, color 0
// transparent. Every offset is checked: the files can come from a mod.
//
// No SDK headers: unit-tested natively (src/hod/tests/test_palette_pixels.cpp). Any thread.
#pragma once

#include <cstdint>
#include <functional>
#include <string>
#include <vector>

#include "palette_files.h"

namespace hod::chars::palette {

struct FramePixels {
  static constexpr uint8_t kOther = 0xFF;  // a pixel of another palette than the costume's: no color to edit
  int x = 0, y = 0, w = 0, h = 0;          // the box, relative to the frame's pivot
  std::vector<uint8_t> colors;             // w * h: 0 nothing there, 1-15 the costume's color, kOther
  bool Empty() const { return colors.empty(); }
  // At a pixel relative to the pivot; outside the box 0.
  uint8_t At(int px, int py) const;
  // The pixel of `color` nearest to the box's middle. False: the frame doesn't show it.
  bool Nearest(uint8_t color, int* px, int* py) const;
};

// `page(name)`: the page file's bytes (empty: not there; its parts are left out). False: no such frame, or nothing in it.
bool Compose(const Bytes& opd, uint32_t frame, const std::function<Bytes(const std::string&)>& page, FramePixels* out);

}  // namespace hod::chars::palette
