/**
 * @file        ui/native/native_font.h
 * @brief       Glyph cache and atlas of the native overlay (OpenHoD fork, F8a)
 *
 * Glyphs are rasterized on first use with stb_truetype at the overlay's pixel size and packed into
 * one atlas, so text stays sharp at every window size and any script a face covers can show. The
 * faces are the embedded Roboto Medium, then system fallbacks (MS Gothic on Windows, for Japanese).
 * UI thread only.
 */

#pragma once

#include <filesystem>
#include <memory>
#include <span>
#include <string_view>
#include <unordered_map>
#include <vector>

#include <rex/overlay_renderer.h>
#include <rex/types.h>

namespace rex::ui::native {

struct Glyph {
  /** Quad corners relative to the pen at the line's top, in pixels. */
  f32 x0 = 0.0f;
  f32 y0 = 0.0f;
  f32 x1 = 0.0f;
  f32 y1 = 0.0f;
  f32 u0 = 0.0f;
  f32 v0 = 0.0f;
  f32 u1 = 0.0f;
  f32 v1 = 0.0f;
  f32 advance = 0.0f;
  bool visible = false; /**< False for blanks: nothing to draw, only the advance. */
};

class Font {
 public:
  /** Loads the embedded face; AddSystemFallbacks adds the others. */
  Font();
  ~Font();
  Font(const Font&) = delete;
  Font& operator=(const Font&) = delete;

  /** Adds a face from memory the font keeps a copy of. False when it does not parse. */
  bool AddFace(std::span<const u8> data, int index = 0);
  /** Adds a face from a file (a .ttc takes its index). False when missing or unreadable. */
  bool AddFaceFile(const std::filesystem::path& path, int index = 0);
  /** The host's fallback faces for scripts Roboto lacks. Returns the number added. */
  int AddSystemFallbacks();

  size_t GetFaceCount() const { return faces_.size(); }

  /** Sets the line height in pixels. A change drops the cached glyphs. */
  void SetPixelSize(f32 pixels);
  f32 GetPixelSize() const { return pixel_size_; }
  /** Distance between two lines' tops. */
  f32 GetLineHeight() const { return line_height_; }

  /** The glyph of a code point, from the first face that has it, else a box from face 0. */
  const Glyph& Get(char32_t cp);
  f32 Measure(std::u32string_view text);

  /** UV of a texel inside the atlas's white block, for solid quads. */
  f32 GetWhiteU() const { return white_u_; }
  f32 GetWhiteV() const { return white_v_; }

  /** Changes whenever glyph UVs already handed out move (the atlas grew or restarted): a frame
   *  built across such a change is built again. */
  u64 GetLayoutGeneration() const { return layout_generation_; }

  /** The atlas as last changed; a new snapshot only after a glyph was added. */
  std::shared_ptr<const NativeOverlayAtlas> GetAtlas();

 private:
  struct Face;

  void ResetAtlas(u32 width, u32 height);
  bool Pack(u32 width, u32 height, u32& x, u32& y);
  Glyph Rasterize(char32_t cp);

  std::vector<std::unique_ptr<Face>> faces_;
  std::unordered_map<char32_t, Glyph> glyphs_;
  f32 pixel_size_ = 0.0f;
  f32 line_height_ = 0.0f;
  f32 ascent_ = 0.0f;
  u32 atlas_width_ = 0;
  u32 atlas_height_ = 0;
  std::vector<u8> coverage_;
  u32 shelf_x_ = 0;
  u32 shelf_y_ = 0;
  u32 shelf_height_ = 0;
  f32 white_u_ = 0.0f;
  f32 white_v_ = 0.0f;
  bool dirty_ = true;
  u64 version_ = 0;
  u64 layout_generation_ = 0;
  std::shared_ptr<const NativeOverlayAtlas> snapshot_;
};

}  // namespace rex::ui::native
