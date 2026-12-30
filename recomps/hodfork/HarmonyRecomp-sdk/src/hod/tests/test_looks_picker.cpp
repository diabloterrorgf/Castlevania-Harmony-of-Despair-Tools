// OpenHoD: the color picker with looks, the parts without the game (src/hod/chars/looks_picker.h): the steps against a
// plain model, the rows in view, every place on the screen (inside it, nothing over anything else), the panel's pieces
// (they cover it once, every seam continues the picture), names cut, shrunk and cleaned.
#include <cstdio>
#include <string>
#include <vector>

#include "../chars/looks_picker.h"

using namespace hod::chars::looks::picker;

namespace {
int g_fail = 0;
#define CHECK(c) \
  do {           \
    if (!(c)) std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #c), ++g_fail; \
  } while (0)

struct Box {
  int x0, y0, x1, y1;
  bool Over(const Box& o) const { return x0 < o.x1 && o.x0 < x1 && y0 < o.y1 && o.y0 < y1; }
  bool In(const Box& o) const { return x0 >= o.x0 && y0 >= o.y0 && x1 <= o.x1 && y1 <= o.y1; }
};

void TestSteps() {
  for (uint32_t n : {9u, 16u, 17u, 48u, 508u}) {
    const uint32_t last = n - 1, rows = Rows(n);
    for (uint32_t at = 0; at < n; ++at) {
      CHECK(Step(n, at, Dir::kLeft, false) == (at ? at - 1 : 0) && Step(n, at, Dir::kLeft, true) == (at ? at - 1 : last));
      CHECK(Step(n, at, Dir::kRight, false) == (at < last ? at + 1 : at));
      CHECK(Step(n, at, Dir::kRight, true) == (at < last ? at + 1 : 0));
      const uint32_t row = at / 8, col = at % 8;
      const uint32_t down = row + 1 < rows ? std::min(at + 8, last) : at;
      CHECK(Step(n, at, Dir::kDown, false) == down && Step(n, at, Dir::kDown, true) == (row + 1 < rows ? down : col));
      CHECK(Step(n, at, Dir::kUp, false) == (row ? at - 8 : at));
      CHECK(Step(n, at, Dir::kUp, true) == (row ? at - 8 : std::min((rows - 1) * 8 + col, last)));
      for (uint32_t first = 0; first < rows + 3; ++first) {
        const uint32_t f = Scroll(n, at, first);
        CHECK(row >= f && row < f + kRowsShown && (rows <= kRowsShown ? f == 0 : f + kRowsShown <= rows));
        CHECK(Shown(n, f).Has(at) && Kept(n, f).Has(at) && Kept(n, f).hi <= n);
        CHECK(Kept(n, f).hi - Kept(n, f).lo <= 8 * (kRowsShown + 2 * kRowsKept));
      }
    }
  }
}

void TestPlaces() {
  const Layout one = Place(8);
  CHECK(one.rows == 1 && !one.scrolls && one.extra == 0 && one.top == kPanelY && one.RowY(0) == kCursorY);
  const Box screen{0, 0, 1920, 1080};
  for (uint32_t n : {9u, 16u, 17u, 24u, 25u, 32u, 33u, 48u, 508u}) {
    const Layout l = Place(n);
    const Box panel{kPanelX, l.top, kPanelX + kPanelWidth, l.top + kPanelHeight + l.extra};
    CHECK(l.extra % 2 == 0 && panel.In(screen) && l.rows == std::min(Rows(n), 4u) && l.scrolls == (Rows(n) > 4));
    CHECK(std::abs((panel.y0 + panel.y1) - (2 * kPanelY + kPanelHeight)) <= 1);  // (centred on the game's place)
    // the sky in the picture: rows 85 to 245, taller by `extra`; the stars at its foot begin at 198
    const Box sky{kPanelX + 70, l.top + 85, kPanelX + 1040, l.top + 198 + l.extra};
    std::vector<Box> boxes;
    for (uint32_t r = 0; r < l.rows; ++r)
      for (int c = 0; c < 8; ++c) {
        const int x = kFirstX + c * kCellStep, y = l.RowY(r);
        boxes.push_back({x - kCursorHalf, y - kCursorHeight, x + kCursorHalf, y});
      }
    boxes.push_back({kMiddleX - kNameWidth / 2, l.NameY() - 32, kMiddleX + kNameWidth / 2, l.NameY() + 5});
    if (l.scrolls) {
      const int x = kMiddleX - kArrow / 2;
      boxes.push_back({x, l.UpY() + 2, x + kArrow, l.UpY() + 28});  // (the arrow in its 32x32 picture)
      boxes.push_back({x, l.DownY() + 2, x + kArrow, l.DownY() + 28});
    }
    for (size_t i = 0; i < boxes.size(); ++i) {
      if (!boxes[i].In(sky)) std::printf("  %u entries, box %zu: %d..%d\n", n, i, boxes[i].y0 - l.top, boxes[i].y1 - l.top);
      CHECK(boxes[i].In(sky));
      for (size_t k = i + 1; k < boxes.size(); ++k) CHECK(!boxes[i].Over(boxes[k]));
    }
  }
}

void TestPanel() {
  for (int extra : {0, Place(16).extra, Place(24).extra, Place(32).extra, Place(48).extra, 2, 30}) {
    const auto pieces = Panel(extra);
    CHECK(pieces.size() < 100);
    std::vector<int> cover(size_t(kPanelWidth) * size_t(kPanelHeight + extra), 0);
    // the picture row above and below every screen row of a column: a piece starts where the one before ended
    for (size_t i = 0; i < pieces.size(); ++i) {
      const Piece& p = pieces[i];
      CHECK(p.x >= 0 && p.y >= 0 && p.x + p.w <= kPanelWidth && p.y + p.h <= kPanelHeight + extra);
      CHECK(p.u0 == p.x && p.u1 == p.x + p.w && std::abs(p.v1 - p.v0) == p.h && p.h > 0);
      CHECK(p.v0 >= 0 && p.v1 >= 0 && p.v0 <= kPanelHeight && p.v1 <= kPanelHeight);
      for (int y = p.y; y < p.y + p.h; ++y)
        for (int x = p.x; x < p.x + p.w; ++x) ++cover[size_t(y) * kPanelWidth + size_t(x)];
      if (i && pieces[i - 1].x == p.x) CHECK(pieces[i - 1].v1 == p.v0 && pieces[i - 1].y + pieces[i - 1].h == p.y);
    }
    bool once = true;
    for (int c : cover) once = once && c == 1;
    CHECK(once);
  }
}

void TestNames() {
  CHECK((Decode("A\xC3\xA9\xE5\xA4\x9C\xF0\x9F\x98\x80") == std::vector<uint32_t>{'A', 0xE9, 0x591C, 0x1F600}));
  CHECK((Decode("a\nb\x7F" "c") == std::vector<uint32_t>{'a', ' ', 'b', ' ', 'c'}));
  CHECK((Decode("x\xC3") == std::vector<uint32_t>{'x'}) && (Decode("\xE5\xA4z") == std::vector<uint32_t>{'z'}));
  CHECK(Decode("\xFF\xFE\x80\xC0\x80\xED\xA0\x80").empty() && Decode("").empty());
  const auto fit = [](const std::string& s, int w, float room) {
    const auto p = Decode(s);
    return Fit(p, std::vector<int>(p.size(), w), 5, room, 255);
  };
  Fitted f = fit("Midnight", 20, 800);
  CHECK(f.text == "Midnight" && f.scale == 1);
  f = fit(std::string(50, 'm'), 20, 800);
  CHECK(f.text.size() == 50 && f.scale == 0.8f);
  f = fit(std::string(300, 'm'), 20, 800);
  CHECK(f.scale == kSmallest && f.text.size() < 70 && f.text.substr(f.text.size() - 3) == "..." &&
        float((f.text.size() - 3) * 20 + 15) * f.scale <= 800);
  f = fit(std::string(1000, 'i'), 1, 5000);  // (narrow: the bytes end it)
  CHECK(f.text.size() == 255);
  std::string e;
  for (int i = 0; i < 400; ++i) e += "\xE5\xA4\x9C";
  f = fit(e, 1, 5000);
  CHECK(f.text.size() <= 255 && f.text.size() % 3 == 0 && Decode(f.text).size() == f.text.size() / 3 + 2);
  // letters the font hasn't got are left out; nothing left: no text
  CHECK(Fit({'a', 0x591C, 'b'}, {9, -1, 9}, 5, 800, 255).text == "ab");
  CHECK(Fit({0x591C, ' ', 0x591C}, {-1, 9, -1}, 5, 800, 255).text.empty() && Fit({}, {}, 5, 800, 255).text.empty());
}
}  // namespace

// The entries: the 8 colors, the looks, the saved palettes, Custom last; where the picker opens; what A, X and Y do.
Uuid Id(uint8_t n) {
  Uuid u;
  u.b[15] = n;
  return u;
}

void TestEntries() {
  const std::vector<std::pair<Uuid, uint8_t>> looks = {{Id(1), 3}, {Id(2), 7}};
  const std::vector<Saved> saved = {{Id(10), Id(20), 2, "A"}, {Id(11), Id(20), 2, "B"}, {Id(12), Id(21), 5, "C"}};
  const std::vector<Entry> e = Entries(looks, saved);
  CHECK(e.size() == 8 + 2 + 3 + 1);
  for (uint8_t c = 0; c < 8; ++c) CHECK(e[c].kind == Kind::kColor && e[c].base == c && e[c].look.IsNil());
  CHECK(e[8].kind == Kind::kLook && e[8].look == Id(1) && e[8].base == 3 && e[9].look == Id(2) && e[9].base == 7);
  CHECK(e[10].kind == Kind::kSaved && e[10].look == Id(20) && e[10].palette == Id(10) && e[10].name == "A");
  CHECK(e[11].look == Id(20) && e[11].palette == Id(11) && e[12].base == 5 && e[12].name == "C");
  CHECK(e.back().kind == Kind::kCustom && e.back().look.IsNil() && e.back().palette.IsNil());
  const std::vector<Entry> plain = Entries({}, {});
  CHECK(plain.size() == 9 && plain[8].kind == Kind::kCustom);
  // opened on the saved palette chosen (by its own UUID: not its equal twin), else the look worn, else the color
  CHECK(Opening(e, Id(11), Id(20), 2) == 11 && Opening(e, Id(10), Id(20), 2) == 10);
  CHECK(Opening(e, Id(2), Id(2), 7) == 9 && Opening(e, {}, Id(1), 3) == 8);
  CHECK(Opening(e, Id(99), Id(98), 6) == 6 && Opening(e, {}, {}, 8) == 0 && Opening(e, {}, Id(20), 4) == 4);
  CHECK(IndexOf(e, Id(12)) == 12 && IndexOf(e, Id(20)) == e.size() && IndexOf(e, {}) == e.size());
  // A, X, Y
  for (const Kind k : {Kind::kColor, Kind::kLook, Kind::kSaved}) CHECK(ActOf(k, Button::kA) == Act::kGame);
  CHECK(ActOf(Kind::kCustom, Button::kA) == Act::kNew);
  CHECK(ActOf(Kind::kColor, Button::kX) == Act::kNew && ActOf(Kind::kLook, Button::kX) == Act::kNew);
  CHECK(ActOf(Kind::kSaved, Button::kX) == Act::kEdit && ActOf(Kind::kCustom, Button::kX) == Act::kNew);
  CHECK(ActOf(Kind::kSaved, Button::kY) == Act::kDelete);
  for (const Kind k : {Kind::kColor, Kind::kLook, Kind::kCustom}) CHECK(ActOf(k, Button::kY) == Act::kNone);
}

int main() {
  TestSteps();
  TestEntries();
  TestPlaces();
  TestPanel();
  TestNames();
  std::printf(g_fail ? "test_looks_picker: %d FAILED\n" : "test_looks_picker: all passed\n", g_fail);
  return g_fail ? 1 : 0;
}
