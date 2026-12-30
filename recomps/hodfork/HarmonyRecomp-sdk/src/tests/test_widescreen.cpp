// openhod: offline unit test of the picture-shape math (widescreen_math.h): the back buffer a Picture shape gives, and
// the HUD frame of a picture that is not 16:9. Build and run: src\tests\run_tests.cmd (no game files, no SDK needed).
#include <cmath>
#include <cstdio>
#include <cstring>

#include "../widescreen_math.h"

using namespace harmony::widescreen::math;

static int g_failures = 0;

#define CHECK(cond)                                               \
  do {                                                            \
    if (!(cond)) {                                                \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
      ++g_failures;                                               \
    }                                                             \
  } while (0)

static bool Near(double a, double b, double eps = 1e-3) { return std::fabs(a - b) <= eps; }
static bool SameBits(float a, float b) { return std::memcmp(&a, &b, sizeof a) == 0; }
static bool SameSize(Size a, uint32_t w, uint32_t h) { return a.width == w && a.height == h; }

static void TestParse() {
  int n = 0, d = 0;
  CHECK(ParseRatio("21:9", &n, &d) && n == 21 && d == 9);
  CHECK(ParseRatio("2400x1080", &n, &d) && n == 2400 && d == 1080);
  CHECK(!ParseRatio("auto", &n, &d));
  CHECK(!ParseRatio("16:9x", &n, &d));
  CHECK(!ParseRatio("0:9", &n, &d));
  CHECK(!ParseRatio("16-9", &n, &d));
}

static void TestChoose() {
  // 16:9 and anything unreadable: the game's own size
  CHECK(!Choose("16:9", false, {}, 1920, 1080).changed);
  CHECK(!Choose("nonsense", false, {}, 1920, 1080).changed);
  CHECK(SameSize(Choose("16:9", false, {}, 1280, 720).size, 1280, 720));
  // auto: the window's shape; a 16:9 window (or near it) gives 16:9; unknown: 16:9
  CHECK(!Choose("auto", false, {1920, 1080}, 1920, 1080).changed);
  CHECK(!Choose("auto", false, {1366, 768}, 1920, 1080).changed);
  CHECK(!Choose("auto", false, {3840, 2160}, 1280, 720).changed);
  CHECK(!Choose("auto", false, {}, 1920, 1080).changed);
  // auto on a Steam Deck: its native 1280x800, exact
  {
    const Choice c = Choose("auto", true, {1920, 1080}, 1280, 720);
    CHECK(c.changed && c.exact && SameSize(c.size, 1280, 800));
  }
  // 16:10 from 1080p: 1920x1200, whole (fits the EDRAM)
  {
    const Choice c = Choose("16:10", false, {}, 1920, 1080);
    CHECK(c.changed && !c.exact && SameSize(c.size, 1920, 1200) && FitsEdram(1920, 1200));
    const Choice w = Choose("auto", false, {1680, 1050}, 1920, 1080);  // a 16:10 window
    CHECK(SameSize(w.size, 1920, 1200));
  }
  // the wider and taller shapes: inside the EDRAM, at exactly their shape, from both start sizes
  for (const char* shape : {"16:10", "4:3", "21:9", "32:9"}) {
    int n = 0, d = 0;
    ParseRatio(shape, &n, &d);
    for (const Size start : {Size{1920, 1080}, Size{1280, 720}}) {
      const Choice c = Choose(shape, false, {}, start.width, start.height);
      CHECK(c.changed && !c.exact);
      CHECK(FitsEdram(c.size.width, c.size.height));
      CHECK(c.size.width * d == c.size.height * n);
      CHECK(c.size.width % 8 == 0 && c.size.height % 8 == 0);
      // a window of that shape (as its pixels) gives about the same size: auto also takes a shape that is less than half
      // a pixel off in this window
      const Size win = {uint32_t(n * 120), uint32_t(d * 120)};
      const Size a = Choose("auto", false, win, start.width, start.height).size;
      CHECK(BarPixels(a, win) == 0 && a.width >= c.size.width && a.width * 20 <= c.size.width * 21);
    }
  }
  // the sizes it gives: exactly the shape, near the biggest the EDRAM takes
  CHECK(SameSize(Choose("4:3", false, {}, 1920, 1080).size, 1824, 1368));
  CHECK(SameSize(Choose("21:9", false, {}, 1920, 1080).size, 2352, 1008));
  CHECK(SameSize(Choose("32:9", false, {}, 1920, 1080).size, 2816, 792));
  CHECK(SameSize(Choose("21:9", false, {}, 1280, 720).size, 1680, 720));
  CHECK(SameSize(Choose("32:9", false, {}, 1280, 720).size, 2560, 720));
  // an exact WxH: as it is, even past the EDRAM
  {
    const Choice c = Choose("2400x1080", false, {}, 1920, 1080);
    CHECK(c.changed && c.exact && SameSize(c.size, 2400, 1080));
    const Choice big = Choose("3840x1080", false, {}, 1920, 1080);
    CHECK(big.exact && !FitsEdram(big.size.width, big.size.height));
  }
}

// No black pixels beside the picture: in windows of a named shape, and with auto in real windows, displays and phones.
static void TestNoThinBars() {
  // the presenter's arithmetic: 1760x1328 (4:3 in the old steps) left 9 columns of 1440x1080, 2400x1032 7 of 2240x960
  CHECK(BarPixels({1760, 1328}, {1440, 1080}) == 9 && BarPixels({2400, 1032}, {2240, 960}) == 7);
  CHECK(BarPixels({2880, 808}, {3840, 1080}) == 3 && BarPixels({1920, 1080}, {1440, 1080}) == 270);
  for (const Size start : {Size{1920, 1080}, Size{1280, 720}}) {
    const struct { const char* shape; Size window; } named[] = {
        {"4:3", {1440, 1080}}, {"4:3", {1024, 768}}, {"16:10", {2560, 1600}}, {"21:9", {2240, 960}}, {"32:9", {5120, 1440}}};
    for (const auto& n : named) CHECK(BarPixels(Choose(n.shape, false, {}, start.width, start.height).size, n.window) == 0);
    for (const Size win : {Size{3440, 1440}, Size{2560, 1080}, Size{3840, 1600}, Size{5120, 1440}, Size{5120, 2160},
                           Size{2400, 1080}, Size{2340, 1080}, Size{2316, 1080}, Size{3120, 1440}, Size{3088, 1440},
                           Size{2712, 1220}, Size{2992, 1344}, Size{2256, 1504}, Size{1280, 1024}, Size{1600, 837}}) {
      const Size s = Choose("auto", false, win, start.width, start.height).size;
      CHECK(BarPixels(s, win) == 0 && FitsEdram(s.width, s.height) && s.width % 8 == 0 && s.height % 8 == 0);
    }
  }
  // the biggest such picture, not a smaller one: at the full width 2712 the 1080 rows of 2400x1080 come out as 1220
  CHECK(BarPixels({2400, 1080}, {2712, 1220}) == 0 && BarPixels({2408, 1016}, {5120, 2160}) == 0);
  CHECK(SameSize(Choose("auto", false, {2712, 1220}, 1920, 1080).size, 2400, 1080));
  // any window 1080 high from 1.2:1 to 3.6:1: at most two black pixels
  uint32_t worst = 0;
  for (uint32_t w = 1296; w <= 3888; ++w) {
    if (std::fabs(w / 1080.0 / (16.0 / 9.0) - 1.0) <= kSameShape) continue;
    worst = std::max(worst, BarPixels(Choose("auto", false, {w, 1080}, 1920, 1080).size, {w, 1080}));
  }
  std::printf("worst window: %u black pixels\n", worst);
  CHECK(worst <= 2);
}

// The shape the presenter gets: always one, also for the game's own size, and within the SDK's terms (4095)
static void TestPresentAspectOfChoice() {
  CHECK(PresentAspect(Choose("16:9", false, {}, 1280, 720).size) == "16:9");
  CHECK(PresentAspect(Choose("auto", false, {}, 1920, 1080).size) == "16:9");
  CHECK(PresentAspect(Choose("16:10", false, {}, 1920, 1080).size) == "8:5");
  CHECK(PresentAspect(Choose("5120x1440", false, {}, 1920, 1080).size) == "32:9");
  CHECK(PresentAspect({2400, 1080}) == "20:9");
  CHECK(PresentAspect({}).empty());
}

static void TestFrame() {
  // 16:9 or no UI fix: the stock box, not active
  for (const Frame f : {HudFrame(1920, 1080, true), HudFrame(1280, 720, true), HudFrame(2560, 1080, false),
                        HudFrame(0, 0, true)}) {
    CHECK(!f.active && f.x0 == 0 && f.y0 == 0 && f.width == 1920 && f.height == 1080);
  }
  // wider: 1080 rows, a centred span of 1080 x the shape
  const Frame wide = HudFrame(2560, 1080, true);
  CHECK(wide.active && Near(wide.width, 2560) && wide.height == 1080 && Near(wide.x0, -320) && wide.y0 == 0);
  // taller: 1920 columns, a centred span of 1920 / the shape
  const Frame tall = HudFrame(1920, 1200, true);
  CHECK(tall.active && tall.width == 1920 && Near(tall.height, 1200) && tall.x0 == 0 && Near(tall.y0, -60));
  const Frame four3 = HudFrame(1440, 1080, true);
  CHECK(four3.active && Near(four3.height, 1440) && Near(four3.y0, -180));
  // one HUD unit is square: the same pixels on both axes
  for (const Size s : {Size{2560, 1080}, Size{1920, 1200}, Size{1440, 1088}, Size{3840, 1088}}) {
    const Frame f = HudFrame(s.width, s.height, true);
    CHECK(Near(f.width / s.width, f.height / s.height, 1e-9));
  }
}

static void TestHud() {
  // not active: every function gives back exactly what it got (bit for bit, -0 and NaN too)
  const Frame stock = HudFrame(1920, 1080, true);
  for (const float v : {0.0f, -0.0f, 1.0f, 959.5f, 1920.0f, -37.25f, 1e-30f, 123456.78f, NAN}) {
    CHECK(SameBits(HudFromStockX(stock, v), v) && SameBits(HudFromStockY(stock, v), v));
    CHECK(SameBits(StockFromHudX(stock, v), v) && SameBits(StockFromHudY(stock, v), v));
    CHECK(SameBits(HudScaleX(stock, v), v) && SameBits(HudScaleY(stock, v), v));
    CHECK(SameBits(UiOrthoX(stock, v), v) && SameBits(UiOrthoY(stock, v), v));
    CHECK(SameBits(EffectViewWidth(1920, 1080, v), v) && SameBits(EffectViewWidth(0, 0, v), v));
  }
  CHECK(UiPerspectiveAspect(stock, 0.5625) == 0.5625);
  for (const float v : {0.0f, -0.0f, 1.7f, 1280.0f, NAN}) {
    CHECK(SameBits(UiPerspectiveY(stock, v), v));
    CHECK(SameBits(TextViewX(stock, v), v) && SameBits(TextViewY(stock, v), v));
    CHECK(SameBits(TextOffsetX(stock, 1920, v), v) && SameBits(TextOffsetY(stock, 1080, v), v));
    CHECK(SameBits(TextCardX(stock, v), v) && SameBits(TextCardY(stock, v), v));
  }

  // wider (2560x1080): a pixel's stock value is pixel * 1920 / 2560; the HUD frame puts pixel 0 at -320 and pixel
  // 2560 at 2240 (the frame's right edge), one HUD unit per pixel
  const Frame wide = HudFrame(2560, 1080, true);
  auto stock_x = [](double px) { return float(px * 1920.0 / 2560.0); };
  CHECK(Near(HudFromStockX(wide, stock_x(0)), -320));
  CHECK(Near(HudFromStockX(wide, stock_x(1280)), 960));
  CHECK(Near(HudFromStockX(wide, stock_x(2560)), 2240));
  CHECK(Near(HudFromStockY(wide, 540.0f), 540));  // y unchanged on a wider picture
  CHECK(Near(StockFromHudX(wide, HudFromStockX(wide, 700.0f)), 700));
  CHECK(Near(StockFromHudY(wide, HudFromStockY(wide, 300.0f)), 300));
  CHECK(Near(HudScaleX(wide, 1920.0f / 2560.0f), 1.0) && Near(HudScaleY(wide, 1.0f), 1.0));
  CHECK(Near(UiOrthoX(wide, 1.0f / 960.0f), 1.0 / 1280.0, 1e-9) && SameBits(UiOrthoY(wide, 1.0f / 540.0f), 1.0f / 540.0f));
  CHECK(Near(UiPerspectiveAspect(wide, 0.5625), 1080.0 / 2560.0, 1e-9));
  CHECK(SameBits(UiPerspectiveY(wide, 1.7f), 1.7f));
  CHECK(Near(TextViewX(wide, 1280.0f), 1280.0 * 2560 / 1920) && SameBits(TextViewY(wide, 720.0f), 720.0f));
  CHECK(Near(TextOffsetX(wide, 2560, 0.0f), 320) && Near(TextOffsetY(wide, 1080, 0.0f), 0));  // 320 pixels in
  CHECK(Near(TextCardX(wide, 0.0f), -320.0 / 1.5) && Near(TextCardX(wide, 1280.0f), 2240.0 / 1.5, 1e-3));
  CHECK(Near(EffectViewWidth(2560, 1080, 1280.0f), 720.0 * 2560 / 1080));

  // taller (1920x1200): y gets the frame; x unchanged
  const Frame tall = HudFrame(1920, 1200, true);
  auto stock_y = [](double py) { return float(py * 1080.0 / 1200.0); };
  CHECK(Near(HudFromStockY(tall, stock_y(0)), -60));
  CHECK(Near(HudFromStockY(tall, stock_y(1200)), 1140));
  CHECK(Near(HudFromStockX(tall, 960.0f), 960));
  CHECK(Near(HudScaleY(tall, 1080.0f / 1200.0f), 1.0));
  CHECK(SameBits(UiOrthoX(tall, 1.0f / 960.0f), 1.0f / 960.0f) && Near(UiOrthoY(tall, 1.0f / 540.0f), 1.0 / 600.0, 1e-9));
  CHECK(UiPerspectiveAspect(tall, 0.5625) == 0.5625);  // only a wider picture changes x by y
  CHECK(Near(UiPerspectiveY(tall, 2.0f), 1.8));  // the same y scale as the flat layers' (1/540 -> 1/600)
  CHECK(SameBits(TextViewX(tall, 1280.0f), 1280.0f) && Near(TextViewY(tall, 720.0f), 800));
  CHECK(Near(TextOffsetX(tall, 1920, 0.0f), 0) && Near(TextOffsetY(tall, 1200, 0.0f), 60));
  CHECK(Near(TextCardY(tall, 0.0f), -40) && Near(TextCardY(tall, 720.0f), 760));
  float place = -1322.25f, uv = -0.1886719f;  // a help line's left corner, 362.25 units left of the page
  CutToPage(stock, 1920.0, &place, &uv);
  CHECK(place == -1322.25f && uv == -0.1886719f);
  CutToPage(wide, 1920.0, &place, &uv);
  CHECK(Near(place, -960, 1e-2) && uv == 0.0f);
  CHECK(Near(EffectViewWidth(1920, 1200, 1280.0f), 1152));
}

// The stage HUD's fixed positions by the HUD position setting (HudLeftX / HudRightX / HudTopY / HudBottomY).
static void TestHudPlacement() {
  // middle, 16:9, no frame: the stock value, on every side
  const Frame stock = HudFrame(1920, 1080, true), off = HudFrame(2560, 1080, false), wide = HudFrame(2560, 1080, true);
  for (const int32_t v : {0, 48, 1648, -7, 1048, 2147483000}) {
    for (const bool edges : {true, false}) {
      CHECK(HudLeftX(stock, edges, v) == v && HudRightX(stock, edges, v) == v);
      CHECK(HudTopY(stock, edges, v) == v && HudBottomY(stock, edges, v) == v);
      CHECK(HudLeftX(off, edges, v) == v && HudRightX(off, edges, v) == v);
    }
    CHECK(HudLeftX(wide, false, v) == v && HudRightX(wide, false, v) == v);
    CHECK(HudTopY(wide, false, v) == v && HudBottomY(wide, false, v) == v);
  }
  // wider (2560x1080, x0 -320): left pieces 320 to the left, right pieces 320 to the right, y unchanged
  CHECK(HudLeftX(wide, true, 48) == -272 && HudRightX(wide, true, 1648) == 1968);
  CHECK(HudTopY(wide, true, 0) == 0 && HudBottomY(wide, true, 1048) == 1048);
  // 21:9 as the game renders it (2400x1080, x0 -240) and 32:9 (3840x1080, x0 -960)
  CHECK(HudLeftX(HudFrame(2400, 1080, true), true, 112) == -128);
  CHECK(HudRightX(HudFrame(2400, 1080, true), true, 1600) == 1840);
  CHECK(HudLeftX(HudFrame(3840, 1080, true), true, 48) == -912);
  // a frame offset that is not whole (2560x1088: x0 -310.59) is rounded to the nearest unit
  CHECK(HudLeftX(HudFrame(2560, 1088, true), true, 0) == -311 && HudRightX(HudFrame(2560, 1088, true), true, 0) == 311);
  // taller (1920x1200, y0 -60): top pieces 60 up, bottom pieces 60 down, x unchanged
  const Frame tall = HudFrame(1920, 1200, true);
  CHECK(HudTopY(tall, true, 8) == -52 && HudBottomY(tall, true, 1048) == 1108);
  CHECK(HudLeftX(tall, true, 96) == 96 && HudRightX(tall, true, 1600) == 1600);
  // 4:3 (1440x1080: y0 -180)
  CHECK(HudTopY(HudFrame(1440, 1080, true), true, 0) == -180 && HudBottomY(HudFrame(1440, 1080, true), true, 1048) == 1228);
}

// A phone's camera and round corners: the HUD's places keep clear of what is covered of the picture.
static void TestCovered() {
  const Frame stock = HudFrame(1920, 1080, true), wide = HudFrame(2400, 1080, true);
  const auto none = HudCovered(wide, {}, false), clear = HudCovered(wide, {2400, 1080, 0, 0}, false);
  CHECK(none.x == 0 && none.y == 0 && clear.x == 0 && clear.y == 0);
  // the picture fills the screen: the HUD moves in by the margin, on both sides alike
  Covered c = HudCovered(wide, {2400, 1080, 136, 30}, false);
  CHECK(Near(c.x, 136) && Near(c.y, 30));
  CHECK(HudLeftX(wide, true, 48, c) == 48 - 240 + 136 && HudRightX(wide, true, 1648, c) == 1648 + 240 - 136);
  CHECK(HudTopY(wide, true, 8, c) == 38 && HudBottomY(wide, true, 1048, c) == 1018);
  // in the middle 16:9 area it is clear of the camera already; the top still moves
  CHECK(HudLeftX(wide, false, 48, c) == 48 && HudRightX(wide, false, 1648, c) == 1648 && HudTopY(wide, false, 8, c) == 38);
  // a camera that reaches further than the middle area's edge
  CHECK(HudLeftX(wide, false, 48, HudCovered(wide, {2400, 1080, 300, 0}, false)) == 48 + 60);
  // a 16:9 picture on the same screen: its black bars (240) take the camera; with less room the rest counts
  c = HudCovered(stock, {2400, 1080, 136, 0}, false);
  CHECK(c.x == 0 && HudLeftX(stock, true, 48, c) == 48);
  c = HudCovered(stock, {2000, 1080, 100, 0}, false);
  CHECK(Near(c.x, 60) && HudLeftX(stock, true, 48, c) == 108 && HudRightX(stock, true, 1648, c) == 1588);
  // stretched over the screen it has no bars: 136 of 2400 pixels are 108.8 of its 1920 units
  c = HudCovered(stock, {2400, 1080, 136, 0}, true);
  CHECK(Near(c.x, 108.8) && HudLeftX(stock, true, 0, c) == 109);
  // a screen of twice the pixels: half the units
  c = HudCovered(wide, {4800, 2160, 136, 30}, false);
  CHECK(Near(c.x, 68) && Near(c.y, 15));
}

// The far background's quad keeps 16:9 and covers the view; the book's shut cards leave the visible frame.
static void TestFarAndCards() {
  const Frame stock = HudFrame(1920, 1080, true);
  const Quad q16{-960, 540, 960, 1620};  // stock 1920x1080: x -w/2..w/2, y h/2..3h/2
  const Quad s = FarCover(stock, q16);
  CHECK(SameBits(s.x0, q16.x0) && SameBits(s.y0, q16.y0) && SameBits(s.x1, q16.x1) && SameBits(s.y1, q16.y1));
  // the drawn quad (sub_824739E8): x0..x0+dx, y0-dy..y0 with dx = x1 - x0, dy = y1 - y0
  auto drawn = [](Quad q, double* l, double* r, double* b, double* t) {
    *l = q.x0;
    *r = double(q.x0) + (double(q.x1) - q.x0);
    *t = q.y0;
    *b = double(q.y0) - (double(q.y1) - q.y0);
  };
  double l, r, b, t;
  // 32:9 (2880x808; the view -1440..1440, -404..404): as wide as the view, 1620 high, centred on 0
  const Quad w = FarCover(HudFrame(2880, 808, true), {-1440, 404, 1440, 1212});
  drawn(w, &l, &r, &b, &t);
  CHECK(Near(l, -1440) && Near(r, 1440) && Near(b, -810) && Near(t, 810));
  CHECK(Near((w.x1 - w.x0) * 9, (w.y1 - w.y0) * 16));
  // 21:9 (2400x1032): 1350 high, centred, covering -516..516
  drawn(FarCover(HudFrame(2400, 1032, true), {-1200, 516, 1200, 1548}), &l, &r, &b, &t);
  CHECK(Near(l, -1200) && Near(r, 1200) && Near(b, -675) && Near(t, 675));
  // 4:3 (1760x1328): as high as the view, wider than it, centred
  drawn(FarCover(HudFrame(1760, 1328, true), {-880, 664, 880, 1992}), &l, &r, &b, &t);
  CHECK(Near(b, -664) && Near(t, 664) && Near(r - l, 1328 * 16.0 / 9) && Near(l + r, 0));
  // 16:10 (1920x1200): wider than the view, centred
  drawn(FarCover(HudFrame(1920, 1200, true), {-960, 600, 960, 1800}), &l, &r, &b, &t);
  CHECK(Near(r - l, 1200 * 16.0 / 9) && Near(l + r, 0) && Near(b, -600) && Near(t, 600));
  const Quad n = FarCover(HudFrame(0, 0, false), {-1440, 404, 1440, 1212});
  CHECK(SameBits(n.y0, 404) && SameBits(n.y1, 1212));
  // the cards: stock and 16:9 unchanged; 21:9 (2400x1032, frame left -296.5) shut past the edge, open at stock
  CHECK(SameBits(BookCardX(stock, -512.0f, -512.0f), -512.0f));
  CHECK(SameBits(BookCardX(HudFrame(0, 0, false), -512.0f, -512.0f), -512.0f));
  const Frame f21 = HudFrame(2400, 1032, true);
  CHECK(Near(BookCardX(f21, -512.0f, -512.0f), -512.0 + f21.x0));
  CHECK(BookCardX(f21, -512.0f, -512.0f) + 430.0f < f21.x0);  // the card's right edge (stock -82) off the frame
  CHECK(SameBits(BookCardX(f21, 40.0f, 0.0f), 40.0f));
  CHECK(Near(BookCardX(f21, -256.0f, -256.0f), -256.0 + f21.x0 / 2));
  CHECK(Near(BookCardX(f21, -600.0f, -600.0f), -600.0 + f21.x0));  // past shut: clamped
  // taller pictures have no left margin: unchanged
  CHECK(SameBits(BookCardX(HudFrame(1760, 1328, true), -512.0f, -512.0f), -512.0f));
}

// The shape the presenter is told at every start (B-fork-restart-keeps-picture-shape): the game's own size too.
static void TestPresentAspect() {
  CHECK(PresentAspect({2400, 1032}) == "100:43");
  CHECK(PresentAspect({1920, 1080}) == "16:9");
  CHECK(PresentAspect({0, 1080}).empty() && PresentAspect({}).empty());
}

int main() {
  TestPresentAspect();
  TestParse();
  TestChoose();
  TestNoThinBars();
  TestPresentAspectOfChoice();
  TestFrame();
  TestHud();
  TestHudPlacement();
  TestCovered();
  TestFarAndCards();
  if (g_failures) {
    std::printf("test_widescreen: %d failure(s)\n", g_failures);
    return 1;
  }
  std::printf("test_widescreen: ok\n");
  return 0;
}
