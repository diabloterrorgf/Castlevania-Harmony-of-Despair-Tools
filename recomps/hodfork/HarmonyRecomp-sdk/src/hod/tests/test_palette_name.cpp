// openhod: a palette's name typed with the letter grid (src/hod/chars/palette_name.h).
#include <cstdio>
#include <set>
#include <string>

#include "../chars/palette_name.h"

using namespace hod::chars::palette;
using S = NameGrid::Said;
using B = Button;

static int g_fail = 0;
#define CHECK(c) \
  do { if (!(c)) { std::printf("FAIL line %d: %s\n", __LINE__, #c); ++g_fail; } } while (0)

static bool Any(uint32_t) { return true; }

static void Letters() {
  const auto en = NameLetters(false, Any), ja = NameLetters(true, Any);
  CHECK(en.size() == 3 && ja.size() == 7);  // (83 hiragana and 84 katakana with the long mark: two pages each)
  for (const auto& pages : {en, ja})
    for (const auto& p : pages) {
      CHECK(!p.empty() && p.size() <= size_t(NameGrid::kCells));
      CHECK(std::set<uint32_t>(p.begin(), p.end()).size() == p.size());
    }
  CHECK(en[0][0] == 'A' && en[1][0] == 'a' && en[0].size() == 49 && en[2][0] == 0xC0);
  CHECK(NameLetters(false, [](uint32_t c) { return c < 0x80; }).size() == 2);  // (a font without accents)
  CHECK(NameLetters(true, [](uint32_t) { return false; }).empty());
  CHECK(Utf8('A') == "A" && Utf8(0xDF) == "\xC3\x9F" && Utf8(0x30AB) == "\xE3\x82\xAB" && Utf8(0x1F600) == "\xF0\x9F\x98\x80");
}

static void Typing() {
  NameGrid g("Rot", NameLetters(false, Any));
  CHECK(g.Press(B::A) == S::Changed && g.Name() == "RotA");
  CHECK(g.Press(B::X) == S::Changed && g.Press(B::X) == S::Changed && g.Name() == "Ro");
  CHECK(g.Press(B::Y) == S::Changed && g.Name() == "Ro " && g.Result() == "Ro");
  CHECK(g.Press(B::Right) == S::Moved && g.Press(B::A) == S::Changed && g.Name() == "Ro B");
  CHECK(g.Press(B::Down) == S::Moved && g.Press(B::A) == S::Changed && g.Name() == "Ro BL");
  CHECK(g.Turn(1) == S::Moved && g.Page() == 1 && g.Press(B::A) == S::Changed && g.Name() == "Ro BLl");
  CHECK(g.Turn(-1) == S::Moved && g.Turn(-1) == S::Moved && g.Page() == 2);
  CHECK(g.Press(B::B) == S::Cancel && g.Press(B::Start) == S::Done && g.Result() == "Ro BLl");
  // whole letters are deleted, in any language
  NameGrid k("\xE3\x82\xAB\xC3\xA9", {});
  CHECK(k.Press(B::X) == S::Changed && k.Name() == "\xE3\x82\xAB" && k.Press(B::X) == S::Changed && k.Name().empty());
  CHECK(k.Press(B::X) == S::Refused && k.Press(B::Start) == S::Refused && k.Press(B::Y) == S::Changed && k.Press(B::Start) == S::Refused);
  CHECK(k.OnKeys() && k.Press(B::A) == S::Changed);  // (a font with no letter at all: the keys are left)
  // the longest name
  NameGrid l("", NameLetters(false, Any));
  for (size_t i = 0; i < NameGrid::kMaxLetters; ++i) CHECK(l.Press(B::A) == S::Changed);
  CHECK(l.Press(B::A) == S::Refused && l.Press(B::Y) == S::Refused && l.Name().size() == NameGrid::kMaxLetters);
}

static void Moving() {
  NameGrid g("x", {{'a', 'b', 'c', 'd', 'e', 'f', 'g', 'h', 'i', 'j', 'k', 'l'}, {'z'}});
  CHECK(g.Press(B::Left) == S::Moved && g.Column() == 9);
  CHECK(g.Press(B::Down) == S::Moved && g.Row() == 1 && g.Column() == 1);  // (a short row: its last letter)
  CHECK(g.Press(B::Right) == S::Moved && g.Column() == 0);
  CHECK(g.Press(B::Down) == S::Moved && g.OnKeys() && g.Column() == 0 && g.Press(B::A) == S::Changed && g.Name() == "x ");
  CHECK(g.Press(B::Right) == S::Moved && g.Press(B::A) == S::Changed && g.Name() == "x");
  CHECK(g.Turn(1) == S::Moved && g.OnKeys());  // (another page: still on the keys)
  CHECK(g.Press(B::Right) == S::Moved && g.Column() == 2 && g.Press(B::A) == S::Done);
  CHECK(g.Press(B::Down) == S::Moved && g.Row() == 0 && g.Column() == 0 && g.Press(B::A) == S::Changed && g.Name() == "xz");
  CHECK(g.Press(B::Up) == S::Moved && g.OnKeys());
  // every cell of the full grid is a letter or a key
  NameGrid f("", NameLetters(false, Any));
  for (int d = 0; d < 7; ++d) {
    for (int r = 0; r < 11; ++r) {
      f.Press(B::Right);
      CHECK(f.OnKeys() || size_t(f.Row() * NameGrid::kInRow + f.Column()) < f.Letters().size());
    }
    f.Press(B::Down);
  }
}

int main() {
  Letters();
  Typing();
  Moving();
  if (g_fail) {
    std::printf("test_palette_name: %d FAILED\n", g_fail);
    return 1;
  }
  std::printf("test_palette_name: all passed\n");
  return 0;
}
