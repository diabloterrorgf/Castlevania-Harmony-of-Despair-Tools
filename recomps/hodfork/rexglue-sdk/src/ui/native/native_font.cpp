#include "ui/native/native_font.h"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <fstream>
#include <iterator>
#include <system_error>

#include <rex/logging/log_category.h>

#include "ui/native/native_font_data.h"

#if defined(__clang__)
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Weverything"
#endif
#define STB_TRUETYPE_IMPLEMENTATION
#define STBTT_STATIC
#include <stb_truetype.h>
#if defined(__clang__)
#pragma clang diagnostic pop
#endif

namespace rex::ui::native {

namespace {

constexpr u32 kFirstAtlasSize = 512;
constexpr u32 kMaxAtlasSize = 2048;
constexpr u32 kWhiteSize = 4;
constexpr u32 kPadding = 1;
constexpr f32 kMinPixelSize = 6.0f;
constexpr f32 kMaxPixelSize = 160.0f;

}  // namespace

struct Font::Face {
  std::vector<u8> data;
  stbtt_fontinfo info{};
  f32 scale = 1.0f;
};

Font::Font() {
  if (!AddFace(EmbeddedFontData())) {
    REXUI_ERROR("native overlay: the embedded font did not load, text will not show");
  }
  SetPixelSize(20.0f);
}

Font::~Font() = default;

bool Font::AddFace(std::span<const u8> data, int index) {
  auto face = std::make_unique<Face>();
  face->data.assign(data.begin(), data.end());
  if (face->data.empty()) {
    return false;
  }
  const int offset = stbtt_GetFontOffsetForIndex(face->data.data(), index);
  if (offset < 0 || !stbtt_InitFont(&face->info, face->data.data(), offset)) {
    return false;
  }
  face->scale = stbtt_ScaleForPixelHeight(&face->info, std::max(pixel_size_, kMinPixelSize));
  faces_.push_back(std::move(face));
  // A new face can cover code points shown as boxes so far.
  glyphs_.clear();
  ResetAtlas(atlas_width_ == 0 ? kFirstAtlasSize : atlas_width_,
             atlas_height_ == 0 ? kFirstAtlasSize : atlas_height_);
  return true;
}

bool Font::AddFaceFile(const std::filesystem::path& path, int index) {
  std::error_code ec;
  if (!std::filesystem::is_regular_file(path, ec)) {
    return false;
  }
  std::ifstream file(path, std::ios::binary);
  if (!file) {
    return false;
  }
  std::vector<u8> data((std::istreambuf_iterator<char>(file)), std::istreambuf_iterator<char>());
  return AddFace(data, index);
}

int Font::AddSystemFallbacks() {
  int added = 0;
#if defined(_WIN32)
  // Japanese (the game's own language option) and the CJK the game's text can hold.
  if (AddFaceFile("C:\\Windows\\Fonts\\msgothic.ttc", 0)) {
    ++added;
  } else {
    REXUI_WARN("native overlay: no Japanese font (msgothic.ttc), Japanese text shows as boxes");
  }
#endif
  return added;
}

void Font::SetPixelSize(f32 pixels) {
  pixels = std::clamp(std::round(pixels), kMinPixelSize, kMaxPixelSize);
  if (pixels == pixel_size_ && !faces_.empty() && line_height_ > 0.0f) {
    return;
  }
  pixel_size_ = pixels;
  for (auto& face : faces_) {
    face->scale = stbtt_ScaleForPixelHeight(&face->info, pixel_size_);
  }
  if (!faces_.empty()) {
    int ascent = 0;
    int descent = 0;
    int gap = 0;
    stbtt_GetFontVMetrics(&faces_[0]->info, &ascent, &descent, &gap);
    const f32 scale = faces_[0]->scale;
    ascent_ = std::round(static_cast<f32>(ascent) * scale);
    line_height_ = std::ceil(static_cast<f32>(ascent - descent + gap) * scale);
  } else {
    ascent_ = pixel_size_;
    line_height_ = pixel_size_;
  }
  glyphs_.clear();
  ResetAtlas(atlas_width_ == 0 ? kFirstAtlasSize : atlas_width_,
             atlas_height_ == 0 ? kFirstAtlasSize : atlas_height_);
}

void Font::ResetAtlas(u32 width, u32 height) {
  atlas_width_ = width;
  atlas_height_ = height;
  coverage_.assign(static_cast<size_t>(width) * height, 0);
  for (u32 y = 0; y < kWhiteSize; ++y) {
    std::memset(&coverage_[static_cast<size_t>(y) * width], 0xFF, kWhiteSize);
  }
  white_u_ = (kWhiteSize * 0.5f) / static_cast<f32>(width);
  white_v_ = (kWhiteSize * 0.5f) / static_cast<f32>(height);
  shelf_x_ = kWhiteSize + kPadding;
  shelf_y_ = 0;
  shelf_height_ = kWhiteSize;
  dirty_ = true;
  ++layout_generation_;
}

bool Font::Pack(u32 width, u32 height, u32& x, u32& y) {
  for (;;) {
    if (shelf_x_ + width + kPadding > atlas_width_) {
      shelf_y_ += shelf_height_ + kPadding;
      shelf_x_ = 0;
      shelf_height_ = 0;
    }
    if (shelf_y_ + height + kPadding <= atlas_height_ && width + kPadding <= atlas_width_) {
      x = shelf_x_;
      y = shelf_y_;
      shelf_x_ += width + kPadding;
      shelf_height_ = std::max(shelf_height_, height);
      return true;
    }
    // Full: grow, keeping the packed glyphs (their v scales with the height), up to the maximum.
    if (atlas_height_ < kMaxAtlasSize) {
      const u32 old_height = atlas_height_;
      const u32 new_height = atlas_height_ * 2;
      coverage_.resize(static_cast<size_t>(atlas_width_) * new_height, 0);
      atlas_height_ = new_height;
      const f32 ratio = static_cast<f32>(old_height) / static_cast<f32>(new_height);
      for (auto& [cp, glyph] : glyphs_) {
        glyph.v0 *= ratio;
        glyph.v1 *= ratio;
      }
      white_v_ *= ratio;
      dirty_ = true;
      ++layout_generation_;
      continue;
    }
    if (atlas_width_ < kMaxAtlasSize) {
      // Wider: copy the rows into the wider image; u scales with the width.
      const u32 old_width = atlas_width_;
      const u32 new_width = atlas_width_ * 2;
      std::vector<u8> wider(static_cast<size_t>(new_width) * atlas_height_, 0);
      for (u32 row = 0; row < atlas_height_; ++row) {
        std::memcpy(&wider[static_cast<size_t>(row) * new_width],
                    &coverage_[static_cast<size_t>(row) * old_width], old_width);
      }
      coverage_ = std::move(wider);
      atlas_width_ = new_width;
      const f32 ratio = static_cast<f32>(old_width) / static_cast<f32>(new_width);
      for (auto& [cp, glyph] : glyphs_) {
        glyph.u0 *= ratio;
        glyph.u1 *= ratio;
      }
      white_u_ *= ratio;
      // The shelf continues to the new right edge.
      dirty_ = true;
      ++layout_generation_;
      continue;
    }
    return false;
  }
}

Glyph Font::Rasterize(char32_t cp) {
  Glyph glyph;
  if (faces_.empty()) {
    glyph.advance = pixel_size_ * 0.5f;
    return glyph;
  }
  Face* face = nullptr;
  int index = 0;
  for (auto& candidate : faces_) {
    index = stbtt_FindGlyphIndex(&candidate->info, static_cast<int>(cp));
    if (index != 0) {
      face = candidate.get();
      break;
    }
  }
  if (face == nullptr) {
    // Not in any face: the first face's missing-glyph box (glyph 0).
    face = faces_[0].get();
    index = 0;
  }
  int advance = 0;
  int bearing = 0;
  stbtt_GetGlyphHMetrics(&face->info, index, &advance, &bearing);
  glyph.advance = std::round(static_cast<f32>(advance) * face->scale);
  int x0 = 0;
  int y0 = 0;
  int x1 = 0;
  int y1 = 0;
  stbtt_GetGlyphBitmapBox(&face->info, index, face->scale, face->scale, &x0, &y0, &x1, &y1);
  const int width = x1 - x0;
  const int height = y1 - y0;
  if (width <= 0 || height <= 0 || stbtt_IsGlyphEmpty(&face->info, index)) {
    return glyph;
  }
  u32 ax = 0;
  u32 ay = 0;
  if (!Pack(static_cast<u32>(width), static_cast<u32>(height), ax, ay)) {
    // The atlas is at its largest and full: start again (glyphs drawn this frame may show the
    // wrong texels for one frame).
    glyphs_.clear();
    ResetAtlas(atlas_width_, atlas_height_);
    if (!Pack(static_cast<u32>(width), static_cast<u32>(height), ax, ay)) {
      return glyph;
    }
  }
  stbtt_MakeGlyphBitmap(&face->info, &coverage_[static_cast<size_t>(ay) * atlas_width_ + ax],
                        width, height, static_cast<int>(atlas_width_), face->scale, face->scale,
                        index);
  glyph.visible = true;
  glyph.x0 = static_cast<f32>(x0);
  glyph.x1 = static_cast<f32>(x1);
  glyph.y0 = ascent_ + static_cast<f32>(y0);
  glyph.y1 = ascent_ + static_cast<f32>(y1);
  glyph.u0 = static_cast<f32>(ax) / static_cast<f32>(atlas_width_);
  glyph.v0 = static_cast<f32>(ay) / static_cast<f32>(atlas_height_);
  glyph.u1 = static_cast<f32>(ax + static_cast<u32>(width)) / static_cast<f32>(atlas_width_);
  glyph.v1 = static_cast<f32>(ay + static_cast<u32>(height)) / static_cast<f32>(atlas_height_);
  dirty_ = true;
  return glyph;
}

const Glyph& Font::Get(char32_t cp) {
  if (auto found = glyphs_.find(cp); found != glyphs_.end()) {
    return found->second;
  }
  Glyph glyph = Rasterize(cp);
  return glyphs_.insert_or_assign(cp, glyph).first->second;
}

f32 Font::Measure(std::u32string_view text) {
  f32 width = 0.0f;
  for (char32_t cp : text) {
    width += Get(cp).advance;
  }
  return width;
}

std::shared_ptr<const NativeOverlayAtlas> Font::GetAtlas() {
  if (dirty_ || !snapshot_) {
    auto atlas = std::make_shared<NativeOverlayAtlas>();
    atlas->version = ++version_;
    atlas->width = atlas_width_;
    atlas->height = atlas_height_;
    atlas->rgba.resize(coverage_.size() * 4);
    for (size_t i = 0; i < coverage_.size(); ++i) {
      atlas->rgba[i * 4 + 0] = 0xFF;
      atlas->rgba[i * 4 + 1] = 0xFF;
      atlas->rgba[i * 4 + 2] = 0xFF;
      atlas->rgba[i * 4 + 3] = coverage_[i];
    }
    snapshot_ = std::move(atlas);
    dirty_ = false;
  }
  return snapshot_;
}

}  // namespace rex::ui::native
