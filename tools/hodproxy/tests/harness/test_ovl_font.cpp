// Tests of the overlay layer's fonts and text styles (ovl_font.h; 2026-12-12): HOD_OVERLAY_STYLE parsing, the device
// scale and font pixel size, the built-in glyph sets (5x7, 5x7bold, outlined) cell by cell, the GDI set (when this PC
// has the face), the fallback to 5x7, and the text widths. Build: build_ovl.cmd; run from tools\hodproxy\tests\harness.
#include <cstdio>
#include <vector>
#include "../../ovl_font.h"

static int g_fail = 0, g_ok = 0;
#define CHECK(c, what)                                \
  do {                                                \
    if (c) {                                          \
      g_ok++;                                         \
    } else {                                          \
      g_fail++;                                       \
      printf("FAIL %s (line %d)\n", what, __LINE__); \
    }                                                 \
  } while (0)

using namespace ovl;

static bool style_is(const Style& s, const char* face, int pct) { return !strcmp(s.face, face) && s.pct == pct; }

static void test_parse() {
  Style st[ST_COUNT];
  style_defaults(st);
  CHECK(style_is(st[ST_PANEL], "Consolas", 125) && style_is(st[ST_COLLISION], "Segoe UI", 150) &&
            style_is(st[ST_AI], "Consolas", 125),
        "styles: defaults");
  CHECK(font_kind("5x7") == FK_5X7 && font_kind("5X7BOLD") == FK_5X7BOLD && font_kind("Outlined") == FK_OUTLINED &&
            font_kind("Consolas") == FK_GDI && font_kind("5x7b") == FK_GDI,
        "styles: font kinds (case-insensitive)");
  int bad = -1;
  CHECK(parse_styles(nullptr, st, &bad) == 0 && bad == 0, "parse: null text: nothing");
  CHECK(parse_styles("", st, &bad) == 0 && bad == 0, "parse: empty text: nothing");
  // full string
  style_defaults(st);
  int n = parse_styles("panel=Consolas@150;collision=Arial Bold@200;ai=5x7@50", st, &bad);
  CHECK(n == 3 && bad == 0, "parse: full string: 3 taken, 0 bad");
  CHECK(style_is(st[ST_PANEL], "Consolas", 150) && style_is(st[ST_COLLISION], "Arial Bold", 200) &&
            style_is(st[ST_AI], "5x7", 50),
        "parse: full string: values");
  // parts left out keep defaults; "@" omitted -> 100
  style_defaults(st);
  n = parse_styles("ai=outlined", st, &bad);
  CHECK(n == 1 && bad == 0 && style_is(st[ST_AI], "outlined", 100) && style_is(st[ST_PANEL], "Consolas", 125) &&
            style_is(st[ST_COLLISION], "Segoe UI", 150),
        "parse: one part: the others keep their defaults, no @ -> 100");
  style_defaults(st);
  st[ST_PANEL].pct = 200;
  parse_styles("panel=5x7", st, &bad);
  CHECK(st[ST_PANEL].pct == 100, "parse: @ left out sets 100 again");
  // spaces
  style_defaults(st);
  n = parse_styles("  panel=Consolas @150  ;  ai=5x7bold  ", st, &bad);
  CHECK(n == 2 && bad == 0 && style_is(st[ST_PANEL], "Consolas", 150) && style_is(st[ST_AI], "5x7bold", 100),
        "parse: spaces around parts and face are dropped");
  // empty parts
  style_defaults(st);
  n = parse_styles("panel=5x7@200;;ai=outlined;", st, &bad);
  CHECK(n == 2 && bad == 0 && style_is(st[ST_PANEL], "5x7", 200) && style_is(st[ST_AI], "outlined", 100),
        "parse: empty parts ';;' and a trailing ';' are not errors");
  // bad parts: skipped, counted, the style unchanged
  const char* bads[] = {"foo=5x7",                    // unknown style
                        "panel=5x7@24",               // pct below 25
                        "panel=5x7@801",              // pct above 800
                        "panel=5x7@abc",              // not a number
                        "panel=5x7@",                 // empty number
                        "panel=5x7@150.5",            // not a whole number
                        "panel=",                     // empty face
                        "panel=Caf\xC3\xA9",          // non-ASCII
                        "panel=0123456789012345678901234567890123456789",   // 40 chars: too long
                        "panel"};                     // no '='
  for (const char* b : bads) {
    style_defaults(st);
    n = parse_styles(b, st, &bad);
    char what[160];
    snprintf(what, sizeof what, "parse: bad part skipped and counted: %.40s", b);
    CHECK(n == 0 && bad == 1 && style_is(st[ST_PANEL], "Consolas", 125) && style_is(st[ST_COLLISION], "Segoe UI", 150) &&
              style_is(st[ST_AI], "Consolas", 125),
          what);
  }
  style_defaults(st);
  n = parse_styles("panel=0123456789012345678901234567890123456789012", st, &bad);   // 43
  CHECK(n == 0 && bad == 1, "parse: too long face: skipped");
  style_defaults(st);
  n = parse_styles("panel=012345678901234567890123456789012345678@100", st, &bad);   // 39 chars: the longest that fits
  CHECK(n == 1 && bad == 0 && strlen(st[ST_PANEL].face) == 39, "parse: a 39 character face fits");
  style_defaults(st);
  n = parse_styles("panel=5x7@25;collision=5x7@800", st, &bad);
  CHECK(n == 2 && bad == 0 && st[ST_PANEL].pct == 25 && st[ST_COLLISION].pct == 800, "parse: 25 and 800 are in range");
  // good and bad mixed
  style_defaults(st);
  n = parse_styles("panel=Consolas@150;bogus=1;ai=5x7@9999;collision=5x7@100", st, &bad);
  CHECK(n == 2 && bad == 2 && style_is(st[ST_PANEL], "Consolas", 150) && style_is(st[ST_COLLISION], "5x7", 100) &&
            style_is(st[ST_AI], "Consolas", 125),
        "parse: good and bad parts mixed");
  // face with " Bold"
  style_defaults(st);
  n = parse_styles("panel=Consolas Bold@100", st, &bad);
  CHECK(n == 1 && style_is(st[ST_PANEL], "Consolas Bold", 100), "parse: a face with ' Bold'");
  // a part too long for the buffer
  char longpart[300];
  memset(longpart, 'x', sizeof longpart);
  longpart[299] = 0;
  style_defaults(st);
  n = parse_styles(longpart, st, &bad);
  CHECK(n == 0 && bad == 1, "parse: a part over 127 characters: skipped");
}

static void test_scale_px() {
  CHECK(std::fabs(dev_scale(1, 100, 720) - 1.0) < 1e-12, "dev_scale: size 1, 100 %, 720 -> 1");
  CHECK(std::fabs(dev_scale(2, 150, 1080) - 4.5) < 1e-12, "dev_scale: 2 * 1.5 * 1.5");
  CHECK(std::fabs(dev_scale(1, 50, 360) - 0.25) < 1e-12, "dev_scale: half size, half height");
  // built-in: round, 1..32
  CHECK(font_px(FK_5X7, 1.0) == 1 && font_px(FK_5X7, 0.4) == 1 && font_px(FK_5X7, 1.4) == 1 && font_px(FK_5X7, 1.5) == 2 &&
            font_px(FK_5X7, 2.5) == 3 && font_px(FK_5X7, 7.0) == 7,
        "font_px: built-in rounds, at least 1");
  CHECK(font_px(FK_5X7, 100) == kBuiltinMax && font_px(FK_OUTLINED, 33) == kBuiltinMax && font_px(FK_5X7BOLD, 12.4) == 12 && kBuiltinMax == 12, "font_px: built-in at most kBuiltinMax (12)");
  // GDI: round(10 * dev), 8..400
  CHECK(font_px(FK_GDI, 1.0) == 10 && font_px(FK_GDI, 2.0) == 20 && font_px(FK_GDI, 2.34) == 23, "font_px: GDI is round(10 * dev)");
  CHECK(font_px(FK_GDI, 0.5) == 8 && font_px(FK_GDI, 0.01) == 8, "font_px: GDI at least 8");
  CHECK(font_px(FK_GDI, 40) == kEmMax && font_px(FK_GDI, 100) == kEmMax && font_px(FK_GDI, 15.9) == 159 && kEmMax == 160, "font_px: GDI at most kEmMax (160)");
  // NaN, 0, negative, infinity: as 1
  const double bad[] = {NAN, 0.0, -3.0, INFINITY};
  bool ok = true;
  for (double d : bad) ok = ok && font_px(FK_5X7, d) == 1 && font_px(FK_OUTLINED, d) == 1 && font_px(FK_GDI, d) == 10;
  CHECK(ok, "font_px: NaN, 0, negative, infinity -> as dev 1");
}

// A 5x7 glyph set at scale s, checked cell by cell against kFont
static void test_5x7_set(bool bold, int s) {
  GlyphSet gs;
  char what[96];
  snprintf(what, sizeof what, "5x7%s s=%d: built", bold ? "bold" : "", s);
  bool built = build_5x7(gs, bold, s);
  CHECK(built, what);
  if (!built) return;
  const int gw = bold ? 6 : 5, adv = bold ? 7 : 6, r = s;
  snprintf(what, sizeof what, "5x7%s s=%d: kind, px, metrics", bold ? "bold" : "", s);
  CHECK(gs.kind == (bold ? FK_5X7BOLD : FK_5X7) && gs.px == s && gs.line_h == 10 * s && gs.cap_h == 7 * s && gs.trail == s &&
            gs.ring == r,
        what);
  bool adv_ok = true, letters = true, ring = true, size_ok = true;
  for (int c = 0; c < 95; c++) {
    const Glyph& g = gs.g[c];
    adv_ok = adv_ok && g.adv == adv * s;
    int bw = gw * s + 2 * r, bh = 7 * s + 2 * r;
    size_ok = size_ok && g.w == bw && g.h == bh && g.ox == -r && g.oy == -r;
    const uint8_t* cell = gs.cells + (size_t)g.at * 2;
    // the letter mask as it should be
    std::vector<uint8_t> on((size_t)bw * bh, 0);
    for (int row = 0; row < 7; row++)
      for (int col = 0; col < gw; col++) {
        auto orig = [&](int cc) { return cc >= 0 && cc < 5 && (kFont[c][row] & (16 >> cc)); };
        bool lit = bold ? (orig(col) || orig(col - 1)) : orig(col);
        if (!lit) continue;
        for (int yy = 0; yy < s; yy++)
          for (int xx = 0; xx < s; xx++) on[(size_t)(r + row * s + yy) * bw + r + col * s + xx] = 1;
      }
    for (int y = 0; y < bh; y++)
      for (int x = 0; x < bw; x++) {
        letters = letters && cell[((size_t)y * bw + x) * 2] == (on[(size_t)y * bw + x] ? 255 : 0);
        bool hit = false;   // Chebyshev dilation by r
        for (int dy = -r; dy <= r; dy++)
          for (int dx = -r; dx <= r; dx++) {
            int xx = x + dx, yy = y + dy;
            if (xx >= 0 && yy >= 0 && xx < bw && yy < bh && on[(size_t)yy * bw + xx]) hit = true;
          }
        ring = ring && cell[((size_t)y * bw + x) * 2 + 1] == (hit ? 255 : 0);
      }
  }
  snprintf(what, sizeof what, "5x7%s s=%d: advance %d * s", bold ? "bold" : "", s, adv);
  CHECK(adv_ok, what);
  snprintf(what, sizeof what, "5x7%s s=%d: bitmap size and offset (pad r = s)", bold ? "bold" : "", s);
  CHECK(size_ok, what);
  snprintf(what, sizeof what, "5x7%s s=%d: letter cells match kFont (s x s blocks)", bold ? "bold" : "", s);
  CHECK(letters, what);
  snprintf(what, sizeof what, "5x7%s s=%d: ring = Chebyshev-r dilation of the letters", bold ? "bold" : "", s);
  CHECK(ring, what);
  free_set(gs);
  CHECK(gs.cells == nullptr && gs.ncells == 0, "free_set: cleared");
}

static void test_outlined_set(int s) {
  GlyphSet gs;
  char what[96];
  bool built = build_outlined(gs, s);
  snprintf(what, sizeof what, "outlined s=%d: built", s);
  CHECK(built, what);
  if (!built) return;
  CHECK(gs.kind == FK_OUTLINED && gs.px == s && gs.ring == s && gs.line_h == 14 * s && gs.cap_h == kOutlinedLine * s &&
            gs.trail == 0,
        "outlined: kind, metrics");
  bool meta = true, cells = true;
  uint32_t lit = 0, ringc = 0;
  for (int c = 0; c < 95; c++) {
    const OutlinedGlyph& o = kOutlined[c];
    const Glyph& g = gs.g[c];
    meta = meta && g.adv == o.adv * s && g.ox == o.x * s && g.oy == o.y * s && g.w == o.w * s && g.h == o.h * s;
    const uint8_t* cell = gs.cells + (size_t)g.at * 2;
    for (int y = 0; y < g.h; y++)
      for (int x = 0; x < g.w; x++) {
        int d = kOutlinedCells[o.first + (y / s) * o.w + x / s];
        uint8_t a = cell[((size_t)y * g.w + x) * 2], rg = cell[((size_t)y * g.w + x) * 2 + 1];
        uint8_t ea = d >= 2 ? (uint8_t)((d - 1) * 255 / 14) : 0, er = d >= 1 ? 255 : 0;
        cells = cells && a == ea && rg == er;
        lit += a != 0, ringc += rg != 0;
      }
  }
  snprintf(what, sizeof what, "outlined s=%d: advances, offsets, sizes = kOutlined * s", s);
  CHECK(meta, what);
  snprintf(what, sizeof what, "outlined s=%d: cells = kOutlinedCells (letter coverage, ring), each upscaled s x s", s);
  CHECK(cells, what);
  CHECK(lit > 0 && ringc > lit, "outlined: letters lit, ring wider than the letters");
  free_set(gs);
}

static void test_gdi() {
  GlyphSet gs;
  bool built = build_gdi(gs, "Consolas", 20);
  if (!built) {
    printf("  note: Consolas not available through GDI here: GDI set checks skipped\n");
  } else {
    CHECK(gs.kind == FK_GDI && gs.px == 20 && !strcmp(gs.face, "Consolas") && gs.line_h > 0 && gs.cap_h > 0 && gs.ring >= 1,
          "gdi: Consolas 20: kind, face, metrics");
    bool adv_ok = gs.g['A' - 32].adv > 0 && gs.g[' ' - 32].adv > 0, same = true;
    for (int c = 0; c < 95; c++) same = same && gs.g[c].adv == gs.g[0].adv;
    CHECK(adv_ok, "gdi: Consolas: nonzero advances");
    CHECK(same, "gdi: Consolas is monospace (every advance the same)");
    int lit = 0, strong = 0, ring = 0;
    const Glyph& a = gs.g['A' - 32];
    const uint8_t* cell = gs.cells + (size_t)a.at * 2;
    for (int i = 0; i < a.w * a.h; i++) lit += cell[i * 2] != 0, strong += cell[i * 2] > 200, ring += cell[i * 2 + 1] != 0;
    CHECK(a.w > 0 && a.h > 0 && lit > 10 && strong > 0, "gdi: Consolas 'A' has letter coverage");
    CHECK(ring > lit, "gdi: Consolas 'A' ring wider than the letter");
    CHECK(gs.g[' ' - 32].w == 0, "gdi: the space has no bitmap");
    free_set(gs);
    CHECK(gs.cells == nullptr, "gdi: freed");
  }
  GlyphSet gb;
  if (build_gdi(gb, "Consolas Bold", 20)) {
    int lit = 0;
    const Glyph& a = gb.g['A' - 32];
    const uint8_t* cell = gb.cells + (size_t)a.at * 2;
    for (int i = 0; i < a.w * a.h; i++) lit += cell[i * 2] != 0;
    CHECK(gb.g['A' - 32].adv > 0 && lit > 10, "gdi: 'Consolas Bold': advances and coverage");
    free_set(gb);
  } else if (built) {
    CHECK(false, "gdi: 'Consolas Bold' builds when Consolas does");
  }
  // a face Windows doesn't have
  GlyphSet m;
  CHECK(!build_gdi(m, "NoSuchFontXYZ", 20) && m.cells == nullptr, "gdi: a missing face: false, nothing kept");
  bool fell = false;
  bool ok = build_set(m, "NoSuchFontXYZ", 20, &fell);
  CHECK(ok && fell && m.kind == FK_5X7 && m.px == 2 && m.g['A' - 32].adv == 12, "build_set: a missing face falls back to 5x7 at round(px / 10)");
  free_set(m);
  ok = build_set(m, "NoSuchFontXYZ", 8, &fell);
  CHECK(ok && fell && m.kind == FK_5X7 && m.px == 1, "build_set: the fallback scale is at least 1");
  free_set(m);
  ok = build_set(m, "5x7", 3, &fell);
  CHECK(ok && !fell && m.kind == FK_5X7 && m.px == 3, "build_set: 5x7, no fallback flagged");
  free_set(m);
  ok = build_set(m, "5x7bold", 2, &fell);
  CHECK(ok && !fell && m.kind == FK_5X7BOLD && m.px == 2, "build_set: 5x7bold");
  free_set(m);
  ok = build_set(m, "outlined", 2, nullptr);
  CHECK(ok && m.kind == FK_OUTLINED && m.px == 2, "build_set: outlined (fell pointer may be null)");
  free_set(m);
  if (built) {
    ok = build_set(m, "Consolas", 20, &fell);
    CHECK(ok && !fell && m.kind == FK_GDI, "build_set: Consolas through GDI, no fallback");
    free_set(m);
  }
}

static void test_widths() {
  GlyphSet gs;
  build_5x7(gs, false, 2);
  CHECK(set_width(gs, "AB", 2) == (6 + 6) * 2 - 2, "set_width: AB at 5x7 s=2 = (6+6)*2 - 2");
  CHECK(set_width(gs, "", 0) == 0, "set_width: empty");
  CHECK(set_width(gs, "A\x01\x7f", 3) == 12 - 2, "set_width: non-printable characters skipped");
  CHECK(set_width(gs, "ab", 2) == set_width(gs, "AB", 2), "set_width: lower case as upper case");
  CHECK(set_width(gs, "ABCD", 3) == (6 * 3) * 2 - 2, "set_width: n limits the count");
  free_set(gs);
  build_5x7(gs, true, 1);
  CHECK(set_width(gs, "AB", 2) == 14 - 1, "set_width: 5x7bold s=1 = 7+7-1");
  free_set(gs);
  build_outlined(gs, 1);
  int w = kOutlined['A' - 32].adv + kOutlined['B' - 32].adv;
  CHECK(set_width(gs, "AB", 2) == w, "set_width: outlined has no trailing advance cut");
  free_set(gs);

  // text_width_screen
  Style st5 = {"5x7", 100}, stb = {"5x7bold", 100}, sto = {"outlined", 100};
  CHECK(std::fabs(text_width_screen(st5, 1, "ABC", 3, 1280, 720) - 18) < 1e-9, "text_width_screen: 5x7 size 1, 1280x720: 6 per char");
  CHECK(std::fabs(text_width_screen(st5, 1, "ABC", 3, 0, 0) - 18) < 1e-9, "text_width_screen: 0 x 0 means 1280x720");
  // 1920x1080: dev 1.5 -> scale 2 (round half up) = 12 px per char = 8 screen pixels (the whole-number scale's rounding)
  double w1080 = text_width_screen(st5, 1, "ABC", 3, 1920, 1080);
  CHECK(std::fabs(w1080 - 24) < 1e-9 && w1080 / 3 >= 6 && w1080 / 3 <= 8.001, "text_width_screen: 5x7 at 1080 (scale 2 over 1.5): 8 per char");
  CHECK(std::fabs(text_width_screen(st5, 1, "ABC", 3, 2560, 1440) - 18) < 1e-9, "text_width_screen: 5x7 at 1440: 6 per char again");
  CHECK(std::fabs(text_width_screen(st5, 1, "ABC", 3, 3840, 2160) - 18) < 1e-9, "text_width_screen: 5x7 at 2160: 6 per char");
  // a buffer that isn't 16:9 (the user's 1922x1112 window): drawn 12 px a char (dev 1.54 -> 2), in screen x units
  // (1922 / 1280 px each) as a screen-space box is laid out, not 720 / 1112 (2026-12-12: the legend's text overran it)
  CHECK(std::fabs(text_width_screen(st5, 1, "ABC", 3, 1922, 1112) - 36 * 1280.0 / 1922) < 1e-9, "text_width_screen: 1922x1112: width in screen x units");
  Style st5b = {"5x7", 200};
  CHECK(std::fabs(text_width_screen(st5b, 1, "ABC", 3, 1280, 720) - 36) < 1e-9, "text_width_screen: pct 200 doubles it");
  CHECK(std::fabs(text_width_screen(st5, 2, "ABC", 3, 1280, 720) - 36) < 1e-9, "text_width_screen: size 2 doubles it");
  CHECK(std::fabs(text_width_screen(stb, 1, "ABC", 3, 1280, 720) - 21) < 1e-9, "text_width_screen: 5x7bold: 7 per char");
  CHECK(std::fabs(text_width_screen(st5, 1, "A\x01" "B", 3, 1280, 720) - 12) < 1e-9, "text_width_screen: non-printable skipped");
  double wo = text_width_screen(sto, 1, "AB", 2, 1280, 720);
  CHECK(std::fabs(wo - (kOutlined['A' - 32].adv + kOutlined['B' - 32].adv)) < 1e-9, "text_width_screen: outlined at 720 = the advances");
  double wo2 = text_width_screen(sto, 2, "AB", 2, 1280, 720);
  CHECK(std::fabs(wo2 - 2 * wo) < 1e-9, "text_width_screen: outlined size 2 doubles it");
  // the line height out (the legend's row spacing)
  double ln = 0;
  text_width_screen(st5, 1, "A", 1, 1280, 720, &ln);
  CHECK(std::fabs(ln - 10) < 1e-9, "text_width_screen line: 5x7 at 720 = kLineH");
  text_width_screen(st5, 1, "A", 1, 1920, 1080, &ln);
  CHECK(std::fabs(ln - 20 / 1.5) < 1e-9, "text_width_screen line: 5x7 at 1080 = 2 x kLineH over 1.5");
  text_width_screen(sto, 1, "A", 1, 1280, 720, &ln);
  CHECK(std::fabs(ln - 14) < 1e-9, "text_width_screen line: outlined at 720 = 14 (the legend's B_LINE)");
  {
    Style sg = {"Segoe UI", 125};
    int16_t a100[95];
    int l100 = 0;
    if (gdi_advances("Segoe UI", a100, &l100)) {
      text_width_screen(sg, 1, "A", 1, 1280, 720, &ln);
      CHECK(l100 > 100 && l100 < 160 && std::fabs(ln - l100 * 13 / 100.0) < 1e-9,
            "text_width_screen line: Segoe UI 125 at 720 = its em-100 line (tmHeight + leading) x 13 / 100");
      GlyphSet gsg;
      bool fell = true;
      CHECK(build_set(gsg, "Segoe UI", 13, &fell) && !fell && std::abs(gsg.line_h - ln) <= 1.5,
            "text_width_screen line: within a pixel of the built set's line_h");
      free_set(gsg);
    } else {
      printf("skip Segoe UI line checks: no Segoe UI on this PC\n");
    }
  }
  // the screen width of a set (built at the same px) matches: at 1280x720 5x7: set_width + trail
  build_5x7(gs, false, 1);
  CHECK(std::fabs(text_width_screen(st5, 1, "ABC", 3, 1280, 720) - (set_width(gs, "ABC", 3) + gs.trail)) < 1e-9,
        "text_width_screen: = the built set's width plus its trailing advance");
  free_set(gs);
  // GDI
  Style stg = {"Consolas", 100};
  GlyphSet probe;
  if (build_gdi(probe, "Consolas", 20)) {
    double wi = text_width_screen(stg, 1, "iii", 3, 1280, 720), wW = text_width_screen(stg, 1, "WWW", 3, 1280, 720);
    CHECK(wi > 0 && std::fabs(wi - wW) < 1e-9, "text_width_screen: GDI Consolas monospace: every char the same width");
    double w1 = text_width_screen(stg, 1, "A", 1, 1280, 720), w3 = text_width_screen(stg, 1, "AAA", 3, 1280, 720);
    CHECK(std::fabs(w3 - 3 * w1) < 1e-9, "text_width_screen: GDI widths add up");
    // size 2 at 720: em 20 px: about the built set's advance
    double w20 = text_width_screen(stg, 2, "A", 1, 1280, 720);
    CHECK(std::fabs(w20 - probe.g['A' - 32].adv) <= 1.5, "text_width_screen: GDI at em 20 is within 1.5 px of the built set's advance");
    CHECK(std::fabs(text_width_screen(stg, 4, "A", 1, 1280, 720) - 2 * w20) <= 1.0, "text_width_screen: GDI scales with size");
    free_set(probe);
  } else {
    printf("  note: Consolas not available through GDI here: GDI width checks skipped\n");
  }
  Style stx = {"NoSuchFontXYZ", 100};
  CHECK(std::fabs(text_width_screen(stx, 1, "ABC", 3, 1280, 720) - 18) < 1e-9, "text_width_screen: a missing face: as the 5x7 fallback");
}

// add_ring (separable) against the plain Chebyshev definition, random masks, r 1..9
static void test_ring_brute() {
  uint32_t seed = 12345;
  bool ok = true;
  for (int trial = 0; trial < 60 && ok; trial++) {
    seed = seed * 1103515245u + 12345u;
    int w = 1 + (int)(seed >> 16) % 40;
    seed = seed * 1103515245u + 12345u;
    int h = 1 + (int)(seed >> 16) % 40;
    int r = 1 + trial % 9;
    std::vector<uint8_t> c((size_t)w * h * 2, 0);
    for (int i = 0; i < w * h; i++) {
      seed = seed * 1103515245u + 12345u;
      c[(size_t)i * 2] = ((seed >> 16) % 13 == 0) ? 255 : ((seed >> 16) % 7 == 0 ? 100 : 0);
    }
    std::vector<uint8_t> d = c;
    add_ring(d.data(), w, h, r);
    for (int y = 0; y < h && ok; y++)
      for (int x = 0; x < w && ok; x++) {
        bool hit = false;
        for (int dy = -r; dy <= r; dy++)
          for (int dx = -r; dx <= r; dx++) {
            int xx = x + dx, yy = y + dy;
            if (xx >= 0 && yy >= 0 && xx < w && yy < h && c[((size_t)yy * w + xx) * 2] >= 128) hit = true;
          }
        ok = d[((size_t)y * w + x) * 2 + 1] == (hit ? 255 : 0) && d[((size_t)y * w + x) * 2] == c[((size_t)y * w + x) * 2];
      }
  }
  CHECK(ok, "add_ring: the separable pass equals the plain Chebyshev dilation (60 random masks, r 1-9)");
}

int main() {
  test_parse();
  test_scale_px();
  for (int s = 1; s <= 3; s++) test_5x7_set(false, s);
  test_5x7_set(true, 1);
  test_5x7_set(true, 2);
  test_outlined_set(1);
  test_outlined_set(2);
  test_gdi();
  test_widths();
  test_ring_brute();
  printf("ovl_font: %d ok, %d failed\n", g_ok, g_fail);
  return g_fail ? 1 : 0;
}
