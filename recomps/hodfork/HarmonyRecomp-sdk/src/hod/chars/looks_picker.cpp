// OpenHoD: the color picker with looks in it: entries, steps, places (looks_picker.h).
#include "looks_picker.h"

#include <algorithm>
#include <mutex>
#include <utility>

namespace hod::chars::looks::picker {
namespace {

std::mutex g_mu;
View g_view;

// The picture's columns: [x0, x1) and the strip [a, b) that is repeated. Looked up in col_card.dds: the strips hold no
// star, no part of the sun (it ends at row 220) or the moon (it begins at row 181).
struct Column {
  int x0, x1, a, b;
};
constexpr Column kPanelColumns[] = {{0, 108, 221, 235}, {108, 975, 168, 196}, {975, kPanelWidth, 106, 146}};

void Put(std::string* s, uint32_t c) {
  if (c < 0x80) {
    s->push_back(char(c));
  } else if (c < 0x800) {
    s->push_back(char(0xC0 | c >> 6));
    s->push_back(char(0x80 | (c & 0x3F)));
  } else if (c < 0x10000) {
    s->push_back(char(0xE0 | c >> 12));
    s->push_back(char(0x80 | (c >> 6 & 0x3F)));
    s->push_back(char(0x80 | (c & 0x3F)));
  } else {
    s->push_back(char(0xF0 | c >> 18));
    s->push_back(char(0x80 | (c >> 12 & 0x3F)));
    s->push_back(char(0x80 | (c >> 6 & 0x3F)));
    s->push_back(char(0x80 | (c & 0x3F)));
  }
}

}  // namespace

uint32_t Step(uint32_t count, uint32_t at, Dir dir, bool fresh) {
  if (!count) return at;
  if (at >= count) at = count - 1;
  const uint32_t last = count - 1, last_row = last / kColumns, row = at / kColumns;
  switch (dir) {
    case Dir::kLeft:
      return at ? at - 1 : fresh ? last : at;
    case Dir::kRight:
      return at < last ? at + 1 : fresh ? 0 : at;
    case Dir::kUp:
      if (row) return at - kColumns;
      return fresh ? std::min(last_row * kColumns + at, last) : at;
    case Dir::kDown:
      if (row < last_row) return std::min(at + kColumns, last);
      return fresh ? at % kColumns : at;
  }
  return at;
}

uint32_t Scroll(uint32_t count, uint32_t at, uint32_t first) {
  const uint32_t rows = Rows(count), row = at / kColumns;
  if (rows <= kRowsShown) return 0;
  first = std::min(first, rows - kRowsShown);
  if (row < first) return row;
  if (row >= first + kRowsShown) return row - kRowsShown + 1;
  return first;
}

Span Shown(uint32_t count, uint32_t first) {
  return {std::min(first * kColumns, count), std::min((first + kRowsShown) * kColumns, count)};
}

Span Kept(uint32_t count, uint32_t first) {
  const uint32_t lo = first > kRowsKept ? first - kRowsKept : 0;
  return {std::min(lo * kColumns, count), std::min((first + kRowsShown + kRowsKept) * kColumns, count)};
}

Layout Place(uint32_t count) {
  Layout l;
  const uint32_t rows = std::max(Rows(count), 1u);
  if (rows == 1) return l;
  l.rows = std::min(rows, kRowsShown);
  l.scrolls = rows > kRowsShown;
  // (room over the rows for the up arrow; under them for the name, the down arrow and the stars at the panel's foot)
  const int above = l.scrolls ? 10 : 0, below = l.scrolls ? 100 : 72;
  l.extra = int(l.rows - 1) * kRowStep + above + below;
  l.top = kPanelY - l.extra / 2;
  l.first_y = kCursorY + l.HeadMove() + above;
  return l;
}

std::vector<Piece> Panel(int extra) {
  std::vector<Piece> out;
  const int half = extra / 2;
  for (const Column& c : kPanelColumns) {
    int y = 0;
    const auto put = [&](int v0, int v1) {
      const int h = v1 > v0 ? v1 - v0 : v0 - v1;
      out.push_back({c.x0, y, c.x1 - c.x0, h, c.x0, v0, c.x1, v1});
      y += h;
    };
    put(0, c.b);
    const int band = c.b - c.a, n = (half + band - 1) / band;
    for (int i = 0; i < n; ++i) {
      const int h = half * (i + 1) / n - half * i / n;
      if (!h) continue;
      put(c.b, c.b - h);
      put(c.b - h, c.b);
    }
    put(c.b, kPanelHeight);
  }
  return out;
}

std::vector<uint32_t> Decode(const std::string& s) {
  std::vector<uint32_t> out;
  for (size_t i = 0; i < s.size();) {
    const uint8_t b = uint8_t(s[i++]);
    uint32_t c = b;
    int more = 0;
    uint32_t least = 0;
    if (b >= 0xC2 && b < 0xE0) {
      c = b & 0x1F, more = 1, least = 0x80;
    } else if (b >= 0xE0 && b < 0xF0) {
      c = b & 0x0F, more = 2, least = 0x800;
    } else if (b >= 0xF0 && b < 0xF5) {
      c = b & 0x07, more = 3, least = 0x10000;
    } else if (b >= 0x80) {
      continue;
    }
    size_t j = i;
    for (; more && j < s.size() && (uint8_t(s[j]) & 0xC0) == 0x80; ++j, --more) c = c << 6 | (uint8_t(s[j]) & 0x3F);
    if (more) continue;  // (cut short: its first byte is left out, the next one starts anew)
    i = j;
    if (c < least || c > 0x10FFFF || (c >= 0xD800 && c < 0xE000)) continue;
    out.push_back(c < 0x20 || c == 0x7F ? 0x20 : c);
  }
  return out;
}

Fitted Fit(const std::vector<uint32_t>& points, const std::vector<int>& widths, int dot, float room, size_t bytes) {
  std::vector<std::pair<uint32_t, int>> kept;
  bool ink = false;
  for (size_t i = 0; i < points.size() && i < widths.size(); ++i) {
    if (widths[i] < 0) continue;
    kept.emplace_back(points[i], widths[i]);
    ink = ink || points[i] != 0x20;
  }
  if (!ink) return {};
  Fitted f;
  int total = 0;
  for (const auto& [c, w] : kept) total += w, Put(&f.text, c);
  if (total > room) f.scale = std::max(room / float(total), kSmallest);
  if (float(total) * f.scale <= room * 1.0001f && f.text.size() <= bytes) return f;
  const int dots = dot < 0 ? 0 : 3;
  const float width = room / f.scale - float(dots * std::max(dot, 0));
  f.text.clear();
  int at = 0;
  for (const auto& [c, w] : kept) {
    std::string one;
    Put(&one, c);
    if (float(at + w) > width || f.text.size() + one.size() + size_t(dots) > bytes) break;
    at += w;
    f.text += one;
  }
  while (!f.text.empty() && f.text.back() == ' ') f.text.pop_back();
  if (!f.text.empty()) f.text.append(size_t(dots), '.');
  return f;
}

std::vector<Entry> Entries(const std::vector<std::pair<Uuid, uint8_t>>& looks, const std::vector<Saved>& saved) {
  std::vector<Entry> out;
  out.reserve(8 + looks.size() + saved.size() + 1);
  for (uint8_t c = 0; c < 8; ++c) out.push_back({Kind::kColor, c, {}, {}, {}});
  for (const auto& [uuid, base] : looks) out.push_back({Kind::kLook, base, uuid, {}, {}});
  for (const Saved& s : saved) out.push_back({Kind::kSaved, s.base, s.content, s.palette, s.name});
  out.push_back({Kind::kCustom, 0, {}, {}, {}});
  return out;
}

uint32_t Opening(const std::vector<Entry>& entries, const Uuid& chosen, const Uuid& worn, uint32_t color) {
  if (!chosen.IsNil())
    if (const uint32_t i = IndexOf(entries, chosen); i < entries.size()) return i;
  if (!worn.IsNil())
    for (uint32_t i = 0; i < entries.size(); ++i)
      if (entries[i].kind == Kind::kLook && entries[i].look == worn) return i;
  return color < 8 ? color : 0;
}

uint32_t IndexOf(const std::vector<Entry>& entries, const Uuid& palette) {
  for (uint32_t i = 0; i < entries.size(); ++i)
    if (entries[i].kind == Kind::kSaved && entries[i].palette == palette) return i;
  return uint32_t(entries.size());
}

Act ActOf(Kind kind, Button button) {
  switch (button) {
    case Button::kA:
      return kind == Kind::kCustom ? Act::kNew : Act::kGame;
    case Button::kX:
      return kind == Kind::kSaved ? Act::kEdit : Act::kNew;
    case Button::kY:
      return kind == Kind::kSaved ? Act::kDelete : Act::kNone;
  }
  return Act::kNone;
}

View Current() {
  std::lock_guard<std::mutex> lock(g_mu);
  return g_view;
}

void SetCurrent(View v) {
  std::lock_guard<std::mutex> lock(g_mu);
  g_view = std::move(v);
}

void MoveCurrent(uint32_t index) {
  std::lock_guard<std::mutex> lock(g_mu);
  g_view.index = index;
}

}  // namespace hod::chars::looks::picker
