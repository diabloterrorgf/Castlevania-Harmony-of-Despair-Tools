// openhod: the chapter's title on Host Lobby's form (form_title.h).
#include "form_title.h"

#include <map>

#include "../survivalarena.h"
#include "guest_ui.h"
#include "looks_label.h"
#include "port_common.h"
#if defined(HOD_PORT_TEST)
#include "../tests/gen_harness.h"
#else
#include "harmonyrecomp_funcs.h"
#endif

extern "C" REX_FUNC(__imp__sub_824031D8);  // the page (slot, ..): made, r3
extern "C" REX_FUNC(__imp__sub_824032C0);  // the page, flags: ended

namespace hod::formtitle {
namespace {

using hod::port::L32;
using hod::port::L8;

struct Letter {
  uint32_t code;
  int width;
};
using Text = std::vector<Letter>;

int WidthOf(const Text& t) {
  int w = 0;
  for (const Letter& l : t) w += l.width;
  return w;
}
Text Trimmed(Text t) {
  while (!t.empty() && t.back().code == ' ') t.pop_back();
  while (!t.empty() && t.front().code == ' ') t.erase(t.begin());
  return t;
}
std::string Utf8(const Text& t) {
  std::string s;
  for (const Letter& l : t) {
    const uint32_t c = l.code;
    if (c < 0x80) s += char(c);
    else if (c < 0x800) s += {char(0xC0 | c >> 6), char(0x80 | (c & 63))};
    else if (c < 0x10000) s += {char(0xE0 | c >> 12), char(0x80 | (c >> 6 & 63)), char(0x80 | (c & 63))};
    else s += {char(0xF0 | c >> 18), char(0x80 | (c >> 12 & 63)), char(0x80 | (c >> 6 & 63)), char(0x80 | (c & 63))};
  }
  return s;
}
// `t` in `room`, its end cut for "..." when it is wider.
Text Cut(Text t, float room, int dot) {
  if (float(WidthOf(t)) <= room) return t;
  const int dots = dot < 0 ? 0 : 3 * dot;
  while (!t.empty() && float(WidthOf(t) + dots) > room) t.pop_back();
  t = Trimmed(t);
  if (dot >= 0) t.insert(t.end(), 3, {'.', dot});
  return t;
}

}  // namespace

Lines Lay(const std::string& title, const std::function<int(uint32_t)>& width, float room) {
  Text all;
  std::vector<size_t> own;  // where the title's own line breaks are
  bool ink = false;
  for (size_t i = 0; i < title.size();) {
    const uint8_t b = uint8_t(title[i]);
    const size_t n = b < 0x80 ? 1 : b >= 0xF0 ? 4 : b >= 0xE0 ? 3 : 2;
    uint32_t code = n == 1 ? b : b & (0x7Fu >> n);
    for (size_t k = 1; k < n; ++k) code = code << 6 | (i + k < title.size() ? uint8_t(title[i + k]) & 63u : 0u);
    i += n;
    if (code == '\n' && !all.empty()) own.push_back(all.size());
    if (code < 0x20) code = ' ';
    if (code == ' ' && (all.empty() || all.back().code == ' ')) continue;
    if (const int w = width(code); w >= 0) all.push_back({code, w}), ink = ink || code != ' ';
  }
  if (!ink) return {};
  all = Trimmed(all);
  if (float(WidthOf(all)) <= room) return {Utf8(all), {}, 1};
  // the places it can be broken at: a space, or between two letters of a script that has none
  size_t at = 0;
  int best = 0;
  const auto wide = [&](size_t k) {
    return std::max(WidthOf(Trimmed(Text(all.begin(), all.begin() + ptrdiff_t(k)))), WidthOf(Trimmed(Text(all.begin() + ptrdiff_t(k), all.end()))));
  };
  for (size_t k = 1; k < all.size(); ++k) {
    if (all[k - 1].code != ' ' && all[k].code != ' ' && !(all[k - 1].code >= 0x3040 && all[k].code >= 0x3040)) continue;
    if (const int w = wide(k); !at || w < best) at = k, best = w;
  }
  for (const size_t k : own)
    if (k < all.size() && float(wide(k)) <= room) {
      at = k, best = wide(k);
      break;
    }
  Text first = all, second;
  if (at) first = Trimmed(Text(all.begin(), all.begin() + ptrdiff_t(at))), second = Trimmed(Text(all.begin() + ptrdiff_t(at), all.end()));
  else best = WidthOf(all);
  Lines l;
  l.narrow = std::clamp(room / float(best), kNarrowest, 1.0f);
  const int dot = width('.');
  l.first = Utf8(Cut(first, room / l.narrow, dot));
  l.second = Utf8(Cut(second, room / l.narrow, dot));
  return l;
}

namespace {

constexpr uint32_t kValue = 19;                                     // the widget of the chapter's number
constexpr uint32_t kTblFont = 0x821D17A8, kTblAlign = 0x821D1808;   // the form's tables: a widget's font, alignment
constexpr uint32_t kTblScale = 0x828FAD70;                          // and its scale (f32 x, y)
constexpr int32_t kSizeIndex = -100;                                // (every widget's there)
constexpr uint32_t kShown = 132, kChapterAt = 152;                  // the page is shown; the chapter's place in the stage list
constexpr uint32_t kEntryTitle = 12;                                // a stage list entry's title (guest text)
constexpr float kFirstLine = 52, kLine = 42;                        // below the number, 1920x1080 units
constexpr float kRoom = 580;                                        // a line's: the page ends 320 right of the number
constexpr float kDrawn = 0.9f;  // a letter's width on the screen to the table's width times the scale (measured 0.86 on "Unlimited")

constexpr int kSpace = 15;      // a space is no letter of the font: its width in font 1 (sound_page_game.cpp)

struct State {
  uint32_t line[2] = {};   // our widgets
  std::string title;       // what they say (at first nothing)
};
std::map<uint32_t, State> g_pages;  // by the page's data block (a page can still be closing while the next one is made)

void Set(PPCContext& ctx, uint8_t* base, const State& g, const std::string& title) {
  const uint32_t font = L32(base, kTblFont + 4 * kValue);
  const float scale = gui::LF(base, kTblScale + 8 * kValue);
  const Lines l = Lay(title, [&](uint32_t code) { return code == ' ' ? kSpace : chars::looks::picker::GlyphWidthIn(ctx, base, font, code); },
                      kRoom / (scale * kDrawn));
  for (int i = 0; i < 2; ++i) {
    gui::SetText(ctx, base, g.line[i], i ? l.second : l.first);
    gui::ScaleX(base, g.line[i], scale * l.narrow);
  }
}

std::string TitleAt(uint8_t* base, uint32_t row) {
  const uint32_t list = L32(base, survivalarena::kStageManager);
  if (!list) return {};
  const uint32_t begin = L32(base, list + survivalarena::kOffList), end = L32(base, list + survivalarena::kOffListEnd);
  if (!begin || end <= begin || row >= (end - begin) / 4) return {};
  const uint32_t entry = L32(base, begin + 4 * row);
  const uint32_t from = entry ? L32(base, entry + kEntryTitle) : 0;
  std::string s;
  for (uint32_t i = 0; from && i < 255; ++i) {
    const char c = char(L8(base, from + i));
    if (!c) break;
    s += c;
  }
  return s;
}

}  // namespace

void Make(PPCContext& ctx, uint8_t* base, uint32_t data) {
  const uint32_t value = data ? L32(base, data + 4 * kValue) : 0;
  if (!value) return;
  const uint32_t record = L32(base, L32(base, L32(base, value + 16)) + 4);
  const float unit = gui::LF(base, gui::kScale);
  const float x = gui::LF(base, record + 48) / unit, y = gui::LF(base, record + 52) / unit;  // (where the number stands)
  const uint32_t font = L32(base, kTblFont + 4 * kValue);
  const gui::TextStyle style{font, L32(base, kTblAlign + 4 * kValue), gui::LF(base, kTblScale + 8 * kValue),
                             gui::LF(base, kTblScale + 8 * kValue + 4), kSizeIndex, font ? gui::kSizeFont1 : gui::kSizeFont0};
  State& g = g_pages[data] = {};
  for (int i = 0; i < 2; ++i) {
    g.line[i] = gui::MakeTextStyled(ctx, base, style, x, y + kFirstLine + kLine * float(i), "");
    gui::Show(base, g.line[i], false);
  }
}

void Draw(PPCContext& ctx, uint8_t* base, uint32_t data) {
  const auto it = g_pages.find(data);
  if (it == g_pages.end()) return;
  State& g = it->second;
  const uint32_t room = L32(base, survivalarena::kGameState + survivalarena::kOffRoom);
  const bool row = L8(base, data + kShown) && room && (L8(base, room + survivalarena::kRoomCoop) || survivalarena::Any(base));
  if (row) {
    const std::string title = TitleAt(base, L32(base, data + kChapterAt));
    if (title != g.title) Set(ctx, base, g, title), g.title = title;
  }
  for (const uint32_t w : g.line) gui::Show(base, w, row);
}

void End(PPCContext& ctx, uint8_t* base, uint32_t data) {
  const auto it = g_pages.find(data);
  if (it == g_pages.end()) return;
  for (const uint32_t w : it->second.line) gui::Release(ctx, base, w);
  g_pages.erase(it);
}

void NewLaunch() { g_pages.clear(); }

}  // namespace hod::formtitle

PORT_FUNC(sub_824031D8) {
  __imp__sub_824031D8(ctx, base);
  const uint64_t page = ctx.r3.u64;
  hod::formtitle::Make(ctx, base, page ? hod::port::L32(base, ctx.r3.u32 + 156) : 0);
  ctx.r3.u64 = page;
}

PORT_FUNC(sub_824032C0) {
  const uint64_t page = ctx.r3.u64, flags = ctx.r4.u64;
  hod::formtitle::End(ctx, base, page ? hod::port::L32(base, ctx.r3.u32 + 156) : 0);
  ctx.r3.u64 = page;
  ctx.r4.u64 = flags;
  __imp__sub_824032C0(ctx, base);
}
