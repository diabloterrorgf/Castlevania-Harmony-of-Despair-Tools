#include "ui/native/native_draw.h"

#include <algorithm>
#include <cmath>

namespace rex::ui::native {

namespace {

/** Vertices one command may address with u16 indices from its base vertex. */
constexpr size_t kMaxVerticesPerCommand = 65532;

bool IsSpace(char32_t cp) {
  return cp == U' ' || cp == U'\t' || cp == 0x3000;
}

}  // namespace

u32 Fade(u32 color, f32 factor) {
  factor = std::clamp(factor, 0.0f, 1.0f);
  const u32 alpha = static_cast<u32>(std::lround(static_cast<f32>(color >> 24) * factor));
  return (color & 0x00FFFFFFu) | (alpha << 24);
}

std::vector<std::u32string> WrapText(Font& font, std::u32string_view text, f32 max_width) {
  std::vector<std::u32string> lines;
  std::u32string line;
  f32 line_width = 0.0f;
  size_t i = 0;
  const auto flush = [&] {
    while (!line.empty() && IsSpace(line.back())) {
      line.pop_back();
    }
    lines.push_back(std::move(line));
    line.clear();
    line_width = 0.0f;
  };
  while (i < text.size()) {
    const char32_t cp = text[i];
    if (cp == U'\r') {
      ++i;
      continue;
    }
    if (cp == U'\n') {
      flush();
      ++i;
      continue;
    }
    if (IsSpace(cp)) {
      if (!line.empty()) {
        line.push_back(U' ');
        line_width += font.Get(U' ').advance;
      }
      ++i;
      continue;
    }
    // The next word.
    size_t end = i;
    while (end < text.size() && !IsSpace(text[end]) && text[end] != U'\n' &&
           text[end] != U'\r') {
      ++end;
    }
    const std::u32string_view word = text.substr(i, end - i);
    const f32 word_width = font.Measure(word);
    if (line_width + word_width <= max_width) {
      line.append(word);
      line_width += word_width;
      i = end;
      continue;
    }
    if (!line.empty() && word_width <= max_width) {
      flush();
      continue;  // the word starts the next line
    }
    // Wider than a line by itself (or text without spaces, such as Japanese): break per character.
    for (; i < end; ++i) {
      const f32 advance = font.Get(text[i]).advance;
      if (line_width + advance > max_width && !line.empty()) {
        flush();
      }
      line.push_back(text[i]);
      line_width += advance;
    }
  }
  if (!line.empty() || lines.empty()) {
    flush();
  }
  return lines;
}

void DrawList::Begin(NativeOverlayFrame& frame, Font& font, f32 width, f32 height) {
  frame_ = &frame;
  font_ = &font;
  frame.width = width;
  frame.height = height;
  frame.vertices.clear();
  frame.indices.clear();
  frame.commands.clear();
  frame.atlas.reset();
  frame.layer_atlas.reset();
  clips_.clear();
  atlas_ = 0;
}

void DrawList::End() {
  if (frame_ == nullptr) {
    return;
  }
  std::erase_if(frame_->commands, [](const NativeOverlayCommand& c) { return c.index_count == 0; });
  frame_->atlas = font_->GetAtlas();
  frame_ = nullptr;
}

void DrawList::StartCommand() {
  NativeOverlayCommand command;
  command.index_offset = static_cast<u32>(frame_->indices.size());
  command.base_vertex = static_cast<i32>(frame_->vertices.size());
  command.atlas = atlas_;
  if (!clips_.empty()) {
    const Rect& clip = clips_.back();
    command.clipped = true;
    command.clip_left = clip.left;
    command.clip_top = clip.top;
    command.clip_right = clip.right;
    command.clip_bottom = clip.bottom;
  }
  frame_->commands.push_back(command);
}

void DrawList::PushClip(const Rect& rect) {
  Rect clip = rect;
  if (!clips_.empty()) {
    const Rect& outer = clips_.back();
    clip.left = std::max(clip.left, outer.left);
    clip.top = std::max(clip.top, outer.top);
    clip.right = std::min(clip.right, outer.right);
    clip.bottom = std::min(clip.bottom, outer.bottom);
  }
  clips_.push_back(clip);
  StartCommand();
}

void DrawList::PopClip() {
  if (!clips_.empty()) {
    clips_.pop_back();
  }
  StartCommand();
}

NativeOverlayCommand& DrawList::CommandFor(size_t vertices, u8 atlas) {
  if (frame_->commands.empty() || frame_->commands.back().atlas != atlas ||
      frame_->vertices.size() - static_cast<size_t>(frame_->commands.back().base_vertex) +
              vertices >
          kMaxVerticesPerCommand) {
    atlas_ = atlas;
    StartCommand();
  }
  return frame_->commands.back();
}

void DrawList::Polygon(const f32* x, const f32* y, const f32* u, const f32* v, u32 color,
                       u8 atlas) {
  if (frame_ == nullptr || (color >> 24) == 0) {
    return;
  }
  for (int i = 0; i < 4; ++i) {
    if (!std::isfinite(x[i]) || !std::isfinite(y[i])) {
      return;
    }
  }
  const bool textured = u != nullptr && v != nullptr;
  if (!textured) {
    atlas = 0;  // solid: the font atlas's white block
  }
  NativeOverlayCommand& command = CommandFor(4, atlas);
  const auto base =
      static_cast<u16>(frame_->vertices.size() - static_cast<size_t>(command.base_vertex));
  const f32 wu = font_->GetWhiteU();
  const f32 wv = font_->GetWhiteV();
  for (int i = 0; i < 4; ++i) {
    frame_->vertices.push_back({x[i], y[i], textured ? u[i] : wu, textured ? v[i] : wv, color});
  }
  const u16 quad[] = {base,
                      static_cast<u16>(base + 1),
                      static_cast<u16>(base + 2),
                      base,
                      static_cast<u16>(base + 2),
                      static_cast<u16>(base + 3)};
  frame_->indices.insert(frame_->indices.end(), std::begin(quad), std::end(quad));
  command.index_count += 6;
}

void DrawList::Quad(f32 x0, f32 y0, f32 x1, f32 y1, f32 u0, f32 v0, f32 u1, f32 v1, u32 color) {
  if (frame_ == nullptr || x1 <= x0 || y1 <= y0 || (color >> 24) == 0) {
    return;
  }
  NativeOverlayCommand& command = CommandFor(4, 0);
  const auto base =
      static_cast<u16>(frame_->vertices.size() - static_cast<size_t>(command.base_vertex));
  frame_->vertices.push_back({x0, y0, u0, v0, color});
  frame_->vertices.push_back({x1, y0, u1, v0, color});
  frame_->vertices.push_back({x1, y1, u1, v1, color});
  frame_->vertices.push_back({x0, y1, u0, v1, color});
  const u16 quad[] = {base,
                      static_cast<u16>(base + 1),
                      static_cast<u16>(base + 2),
                      base,
                      static_cast<u16>(base + 2),
                      static_cast<u16>(base + 3)};
  frame_->indices.insert(frame_->indices.end(), std::begin(quad), std::end(quad));
  command.index_count += 6;
}

void DrawList::FillRect(const Rect& rect, u32 color) {
  const f32 u = font_->GetWhiteU();
  const f32 v = font_->GetWhiteV();
  Quad(std::round(rect.left), std::round(rect.top), std::round(rect.right),
       std::round(rect.bottom), u, v, u, v, color);
}

void DrawList::StrokeRect(const Rect& rect, f32 thickness, u32 color) {
  const f32 t = std::max(1.0f, std::round(thickness));
  FillRect({rect.left, rect.top, rect.right, rect.top + t}, color);
  FillRect({rect.left, rect.bottom - t, rect.right, rect.bottom}, color);
  FillRect({rect.left, rect.top + t, rect.left + t, rect.bottom - t}, color);
  FillRect({rect.right - t, rect.top + t, rect.right, rect.bottom - t}, color);
}

f32 DrawList::Text(f32 x, f32 y, u32 color, std::u32string_view text) {
  f32 pen = std::round(x);
  const f32 top = std::round(y);
  for (char32_t cp : text) {
    const Glyph& glyph = font_->Get(cp);
    if (glyph.visible) {
      Quad(pen + glyph.x0, top + glyph.y0, pen + glyph.x1, top + glyph.y1, glyph.u0, glyph.v0,
           glyph.u1, glyph.v1, color);
    }
    pen += glyph.advance;
  }
  return pen;
}

}  // namespace rex::ui::native
