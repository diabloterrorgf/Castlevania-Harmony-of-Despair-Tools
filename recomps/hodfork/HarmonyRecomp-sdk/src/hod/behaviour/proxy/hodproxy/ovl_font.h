// ovl_font.h: the proxy overlay layer's fonts and text styles (2026-12-12: the user's "make the fonts and size
// configurable" for the script debug panel and the Hitbox overlay's collision and AI layers).
//   - Three styles: panel (the script debug panel), collision (the Hitbox overlay's legend and collision layers), ai
//     (its AI view labels). Each has a font and a size in percent (25-800, default 100).
//   - HOD_OVERLAY_STYLE (the Mod Loader's Settings, Overlay text): "panel=<font>@<size>;collision=...;ai=...", any
//     part left out keeps its default. <font>: 5x7 (the debug font), 5x7bold (it a column wider), outlined (the
//     legend's Aileron 11 px ringed in black), or a Windows font's face name (drawn with GDI, anti-aliased; " Bold" at
//     the end for its bold weight; a face Windows doesn't have: 5x7, logged once).
//     Defaults: panel Consolas 125, collision Segoe UI 150, ai Consolas 125 (user 2026-12-12: "the legend box is
//     still pixelated and looks bad": then "Make what I saw the default styles": the OSL2 run's; the pixel fonts
//     stay as choices). On a PC without those faces they fall back to 5x7 (logged).
//   - A glyph set is one font at one device size: each printable ASCII glyph's coverage (letter, outline ring) in
//     whole back buffer pixels, its offset from the pen and its advance. The built-in fonts are scaled by a whole
//     number (point-sampled, never blurred); a Windows font is drawn at the pixel size itself.
// Size: a text's size is in 1280x720 screen pixels per 5x7 font pixel (1: the 5x7 letters 7 screen pixels high, as
// the old sprite route's scale 1); with the style's percent and the back buffer's height it gives the device scale
// dev = size * pct / 100 * height / 720. Built-in fonts: round(dev) in 1..kBuiltinMax; a Windows font: em
// round(10 * dev) in 8..kEmMax pixels (the caps keep a set inside the glyph atlas, ovl_d3d12.h, with room for others). The panel keeps its own whole-number scale (ovl_raster.h scale_for) times the percent.
// No Windows calls but in the GDI part (gdi_build); the harness tests the rest as it is (test_ovl_font.cpp).
#pragma once
#include <windows.h>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <cmath>
#include "ovl_font_outlined.h"
#include "behaviour/bh_screenfit.h"   // (space "screen": the 16:9 area of the picture, as hod.draw)

namespace ovl {

// 5x7 glyphs of ASCII 32-126 (tools/hodlib/debug_font_art.py FONT: 7 rows, bit 4 the left column; lower case drawn
// as upper case)
static const uint8_t kFont[95][7] = {
    {0,0,0,0,0,0,0}, {4,4,4,4,4,0,4}, {10,10,0,0,0,0,0}, {10,31,10,10,10,31,10}, {4,15,20,14,5,30,4}, {25,25,2,4,8,19,19}, {12,18,20,8,21,18,13}, {4,4,0,0,0,0,0},
    {2,4,8,8,8,4,2}, {8,4,2,2,2,4,8}, {0,4,21,14,21,4,0}, {0,4,4,31,4,4,0}, {0,0,0,0,12,4,8}, {0,0,0,31,0,0,0}, {0,0,0,0,0,12,12}, {1,1,2,4,8,16,16},
    {14,17,19,21,25,17,14}, {4,12,4,4,4,4,14}, {14,17,1,2,4,8,31}, {31,2,4,2,1,17,14}, {2,6,10,18,31,2,2}, {31,16,30,1,1,17,14}, {6,8,16,30,17,17,14}, {31,1,2,4,8,8,8},
    {14,17,17,14,17,17,14}, {14,17,17,15,1,2,12}, {0,12,12,0,12,12,0}, {0,12,12,0,12,4,8}, {2,4,8,16,8,4,2}, {0,0,31,0,31,0,0}, {8,4,2,1,2,4,8}, {14,17,1,2,4,0,4},
    {14,17,1,13,21,21,14}, {14,17,17,31,17,17,17}, {30,17,17,30,17,17,30}, {14,17,16,16,16,17,14}, {28,18,17,17,17,18,28}, {31,16,16,30,16,16,31}, {31,16,16,30,16,16,16}, {14,17,16,23,17,17,15},
    {17,17,17,31,17,17,17}, {14,4,4,4,4,4,14}, {7,2,2,2,2,18,12}, {17,18,20,24,20,18,17}, {16,16,16,16,16,16,31}, {17,27,21,21,17,17,17}, {17,17,25,21,19,17,17}, {14,17,17,17,17,17,14},
    {30,17,17,30,16,16,16}, {14,17,17,17,21,18,13}, {30,17,17,30,20,18,17}, {15,16,16,14,1,1,30}, {31,4,4,4,4,4,4}, {17,17,17,17,17,17,14}, {17,17,17,17,17,10,4}, {17,17,17,21,21,21,10},
    {17,17,10,4,10,17,17}, {17,17,17,10,4,4,4}, {31,1,2,4,8,16,31}, {14,8,8,8,8,8,14}, {16,16,8,4,2,1,1}, {14,2,2,2,2,2,14}, {4,10,17,0,0,0,0}, {0,0,0,0,0,0,31},
    {8,4,0,0,0,0,0}, {14,17,17,31,17,17,17}, {30,17,17,30,17,17,30}, {14,17,16,16,16,17,14}, {28,18,17,17,17,18,28}, {31,16,16,30,16,16,31}, {31,16,16,30,16,16,16}, {14,17,16,23,17,17,15},
    {17,17,17,31,17,17,17}, {14,4,4,4,4,4,14}, {7,2,2,2,2,18,12}, {17,18,20,24,20,18,17}, {16,16,16,16,16,16,31}, {17,27,21,21,17,17,17}, {17,17,25,21,19,17,17}, {14,17,17,17,17,17,14},
    {30,17,17,30,16,16,16}, {14,17,17,17,21,18,13}, {30,17,17,30,20,18,17}, {15,16,16,14,1,1,30}, {31,4,4,4,4,4,4}, {17,17,17,17,17,17,14}, {17,17,17,17,17,10,4}, {17,17,17,21,21,21,10},
    {17,17,10,4,10,17,17}, {17,17,17,10,4,4,4}, {31,1,2,4,8,16,31}, {2,4,4,8,4,4,2}, {4,4,4,4,4,4,4}, {8,4,4,2,4,4,8}, {0,0,8,21,2,0,0},
};
static const int kGlyphW = 5, kGlyphH = 7, kAdv = 6, kLineH = 10;

// ---- styles
enum StyleId : int { ST_PANEL = 0, ST_COLLISION = 1, ST_AI = 2, ST_COUNT = 3 };
static const char* const kStyleNames[ST_COUNT] = {"panel", "collision", "ai"};
enum FontKind : int { FK_5X7 = 0, FK_5X7BOLD = 1, FK_OUTLINED = 2, FK_GDI = 3 };
static const int kFaceMax = 40;
struct Style {
  char face[kFaceMax];   // "5x7", "5x7bold", "outlined" or a Windows face name (" Bold" at the end: its bold weight)
  int pct;               // 25-800
};
static const int kPctMin = 25, kPctMax = 800;
static const char* const kDefFace[ST_COUNT] = {"Consolas", "Segoe UI", "Consolas"};
static const int kDefPct[ST_COUNT] = {125, 150, 125};
static void style_defaults(Style* s) {
  for (int i = 0; i < ST_COUNT; i++) {
    memset(&s[i], 0, sizeof s[i]);
    strcpy(s[i].face, kDefFace[i]);
    s[i].pct = kDefPct[i];
  }
}
static bool ieq(const char* a, const char* b) {
  for (; *a && *b; a++, b++)
    if ((*a | 0x20) != (*b | 0x20)) return false;
  return *a == *b;
}
static FontKind font_kind(const char* face) {
  if (ieq(face, "5x7")) return FK_5X7;
  if (ieq(face, "5x7bold")) return FK_5X7BOLD;
  if (ieq(face, "outlined")) return FK_OUTLINED;
  return FK_GDI;
}
static int style_id(const char* s, size_t n) {
  for (int i = 0; i < ST_COUNT; i++)
    if (strlen(kStyleNames[i]) == n && !strncmp(s, kStyleNames[i], n)) return i;
  return -1;
}
// HOD_OVERLAY_STYLE's text into out (which holds the defaults or earlier values): parts "name=face@pct" split by ';'
// (spaces around each kept out of the face; @pct may be left out). Returns the parts taken; a part with an unknown
// name, an empty or too long face, a character outside printable ASCII or a size that isn't a whole number in
// 25..800 is skipped (*bad counts them).
static int parse_styles(const char* text, Style* out, int* bad) {
  int taken = 0, skipped = 0;
  const char* p = text ? text : "";
  while (*p) {
    const char* e = strchr(p, ';');
    size_t len = e ? (size_t)(e - p) : strlen(p);
    char part[128];
    if (len < sizeof part) {
      memcpy(part, p, len);
      part[len] = 0;
      char* b = part;
      while (*b == ' ') b++;
      char* end = b + strlen(b);
      while (end > b && end[-1] == ' ') *--end = 0;
      bool ok = false;
      char* eq = strchr(b, '=');
      if (*b && eq) {
        int id = style_id(b, (size_t)(eq - b));
        char* face = eq + 1;
        char* at = strrchr(face, '@');
        int pct = 100;
        bool pct_ok = true;
        if (at) {
          *at = 0;
          char* q = at + 1;
          char* qe = nullptr;
          long v = strtol(q, &qe, 10);
          pct_ok = *q && qe && !*qe && v >= kPctMin && v <= kPctMax;
          pct = (int)v;
        }
        while (*face == ' ') face++;
        char* fe = face + strlen(face);
        while (fe > face && fe[-1] == ' ') *--fe = 0;
        size_t fl = strlen(face);
        bool face_ok = fl > 0 && fl < (size_t)kFaceMax;
        for (size_t i = 0; i < fl && face_ok; i++) face_ok = face[i] >= 32 && face[i] < 127;
        if (id >= 0 && pct_ok && face_ok) {
          strcpy(out[id].face, face);
          out[id].pct = pct;
          ok = true;
        }
      } else if (!*b) {
        ok = true;   // (an empty part: ";;")
        taken--;
      }
      if (ok) taken++;
      else skipped++;
    } else {
      skipped++;
    }
    if (!e) break;
    p = e + 1;
  }
  if (bad) *bad = skipped;
  return taken;
}

// The device scale of a text of size (screen pixels a 5x7 pixel) in a style of pct, on a back buffer bh high (a list
// text: the height of the picture's screen area, screen_area_h below)
static double dev_scale(double size, int pct, double bh) { return size * pct / 100.0 * bh / 720.0; }
// The height in picture pixels of space "screen" on a picture of w x h: 720 * k of bh::screen_area (the largest 16:9
// part in the middle; at 16:9 and wider the picture's height). B-fork-overlay-screen-ultrawide: list texts were sized
// by the whole picture's height, so on a picture taller than 16:9 they came out larger than their screen units
static double screen_area_h(double w, double h) { return 720.0 * bh::screen_area(w, h).k; }
// A font's pixel key at that scale: built-in fonts the whole-number scale, a Windows font its em in pixels
static const int kBuiltinMax = 12, kEmMax = 160;
static int font_px(FontKind k, double dev) {
  if (!(dev > 0) || !std::isfinite(dev)) dev = 1;
  if (dev > 1000) dev = 1000;
  if (k == FK_GDI) {
    long e = std::lround(10 * dev);
    return e < 8 ? 8 : e > kEmMax ? kEmMax : (int)e;
  }
  long s = std::lround(dev);
  return s < 1 ? 1 : s > kBuiltinMax ? kBuiltinMax : (int)s;
}

// ---- glyph sets
struct Glyph {
  int16_t adv, ox, oy, w, h;   // pen advance; the bitmap's top-left from the pen (x) and the line's top (y); its size
  uint32_t at;                 // its first cell in the set's cells (w * h cells, 2 bytes each: letter, ring)
};
struct GlyphSet {
  int kind, px;              // the key, with face (FK_GDI only)
  char face[kFaceMax];
  int line_h, cap_h, trail;  // line to line; the letters' height (the last line's); the advance past a line's last letter
  int ring;                  // the ring's width (pixels)
  Glyph g[95];
  uint8_t* cells;            // HeapAlloc'd (free_set)
  uint32_t ncells;
};
static void free_set(GlyphSet& s) {
  if (s.cells) HeapFree(GetProcessHeap(), 0, s.cells);
  memset(&s, 0, sizeof s);
}
static bool set_alloc(GlyphSet& s, uint32_t n) {
  s.cells = (uint8_t*)HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, (size_t)n * 2 + 2);
  s.ncells = s.cells ? n : 0;
  return s.cells != nullptr;
}
// The ring around a letter mask (w x h, letter coverage in byte 0 of each cell): every cell within r (Chebyshev) of a
// letter cell gets ring 255 (the caller padded the bitmap by r). Separable (a row pass, then a column pass, each a
// running count over the 2r + 1 window): O(w * h) whatever r. The row pass's marks go in the ring byte first.
static void add_ring(uint8_t* c, int w, int h, int r) {
  if (w <= 0 || h <= 0) return;
  for (int y = 0; y < h; y++) {   // (ring byte = 1 where a letter cell is within r along the row)
    uint8_t* row = c + (size_t)y * w * 2;
    int n = 0;
    for (int x = 0; x < r && x < w; x++) n += row[x * 2] >= 128;
    for (int x = 0; x < w; x++) {
      if (x + r < w) n += row[(x + r) * 2] >= 128;
      if (x - r - 1 >= 0) n -= row[(x - r - 1) * 2] >= 128;
      row[x * 2 + 1] = n > 0 ? 1 : 0;
    }
  }
  uint8_t* m = (uint8_t*)HeapAlloc(GetProcessHeap(), 0, (size_t)h);   // (one column's row marks)
  if (!m) return;
  const size_t st = (size_t)w * 2;
  for (int x = 0; x < w; x++) {   // (then 255 where a row mark is within r along the column)
    uint8_t* col = c + (size_t)x * 2 + 1;
    for (int y = 0; y < h; y++) m[y] = col[y * st];
    int n = 0;
    for (int y = 0; y < r && y < h; y++) n += m[y];
    for (int y = 0; y < h; y++) {
      if (y + r < h) n += m[y + r];
      if (y - r - 1 >= 0) n -= m[y - r - 1];
      col[y * st] = n > 0 ? 255 : 0;
    }
  }
  HeapFree(GetProcessHeap(), 0, m);
}
// A 5x7 (bold: rows widened a column to the right, 6x7, advance 7) set at whole-number scale s, ring width s
static bool build_5x7(GlyphSet& out, bool bold, int s) {
  memset(&out, 0, sizeof out);
  out.kind = bold ? FK_5X7BOLD : FK_5X7, out.px = s;
  int gw = bold ? 6 : 5, adv = bold ? 7 : 6, r = s;
  int bw = gw * s + 2 * r, bh = kGlyphH * s + 2 * r;
  if (!set_alloc(out, (uint32_t)(95 * bw * bh))) return false;
  out.line_h = kLineH * s, out.cap_h = kGlyphH * s, out.trail = s, out.ring = r;
  for (int c = 0; c < 95; c++) {
    Glyph& g = out.g[c];
    g.adv = (int16_t)(adv * s), g.ox = (int16_t)-r, g.oy = (int16_t)-r, g.w = (int16_t)bw, g.h = (int16_t)bh;
    g.at = (uint32_t)(c * bw * bh);
    uint8_t* cell = out.cells + (size_t)g.at * 2;
    for (int row = 0; row < kGlyphH; row++) {
      unsigned bits = kFont[c][row];
      if (bold) bits = (bits << 1) | bits;   // (6 columns, bit 5 the left one)
      for (int col = 0; col < gw; col++) {
        if (!(bits & (1u << (gw - 1 - col)))) continue;
        for (int yy = 0; yy < s; yy++)
          for (int xx = 0; xx < s; xx++) cell[((size_t)(r + row * s + yy) * bw + r + col * s + xx) * 2] = 255;
      }
    }
    add_ring(cell, bw, bh, r);
  }
  return true;
}
// The outlined font (ovl_font_outlined.h) at whole-number scale s: its own ring (digit 1) and letter coverage
static bool build_outlined(GlyphSet& out, int s) {
  memset(&out, 0, sizeof out);
  out.kind = FK_OUTLINED, out.px = s;
  uint32_t n = 0;
  for (int c = 0; c < 95; c++) n += (uint32_t)(kOutlined[c].w * kOutlined[c].h * s * s);
  if (!set_alloc(out, n)) return false;
  out.line_h = 14 * s, out.cap_h = kOutlinedLine * s, out.trail = 0, out.ring = s;   // (14: the legend's B_LINE)
  uint32_t at = 0;
  for (int c = 0; c < 95; c++) {
    const OutlinedGlyph& o = kOutlined[c];
    Glyph& g = out.g[c];
    g.adv = (int16_t)(o.adv * s), g.ox = (int16_t)(o.x * s), g.oy = (int16_t)(o.y * s);
    g.w = (int16_t)(o.w * s), g.h = (int16_t)(o.h * s), g.at = at;
    uint8_t* cell = out.cells + (size_t)at * 2;
    for (int y = 0; y < g.h; y++)
      for (int x = 0; x < g.w; x++) {
        int d = kOutlinedCells[o.first + (y / s) * o.w + x / s];
        cell[((size_t)y * g.w + x) * 2] = d >= 2 ? (uint8_t)((d - 1) * 255 / 14) : 0;
        cell[((size_t)y * g.w + x) * 2 + 1] = d >= 1 ? 255 : 0;
      }
    at += (uint32_t)(g.w * g.h);
  }
  return true;
}
#if !defined(_WIN32)
// (OpenHoD off Windows: no fonts of the system's; the styles that name one fall back to 5x7, logged once)
static bool build_gdi(GlyphSet& out, const char* face, int px) {
  memset(&out, 0, sizeof out);
  out.kind = FK_GDI, out.px = px;
  strncpy(out.face, face, kFaceMax - 1);
  return false;
}
#else
// GDI, loaded at first use (no gdi32 import: neither the proxy nor the test builds link it; never from DllMain)
struct GdiApi {
  bool ok;
  HDC(WINAPI* CreateCompatibleDC)(HDC);
  HFONT(WINAPI* CreateFontW)(int, int, int, int, int, DWORD, DWORD, DWORD, DWORD, DWORD, DWORD, DWORD, DWORD, LPCWSTR);
  HGDIOBJ(WINAPI* SelectObject)(HDC, HGDIOBJ);
  int(WINAPI* GetTextFaceW)(HDC, int, LPWSTR);
  BOOL(WINAPI* GetTextMetricsW)(HDC, LPTEXTMETRICW);
  HBITMAP(WINAPI* CreateDIBSection)(HDC, const BITMAPINFO*, UINT, void**, HANDLE, DWORD);
  COLORREF(WINAPI* SetTextColor)(HDC, COLORREF);
  int(WINAPI* SetBkMode)(HDC, int);
  BOOL(WINAPI* TextOutW)(HDC, int, int, LPCWSTR, int);
  BOOL(WINAPI* GdiFlush)();
  BOOL(WINAPI* GetTextExtentPoint32W)(HDC, LPCWSTR, int, LPSIZE);
  BOOL(WINAPI* DeleteObject)(HGDIOBJ);
  BOOL(WINAPI* DeleteDC)(HDC);
};
static BOOL CALLBACK gdi_load(PINIT_ONCE, PVOID p, PVOID*) {
  GdiApi& a = *(GdiApi*)p;
  HMODULE m = LoadLibraryW(L"gdi32.dll");
  if (!m) return TRUE;
#define OVL_GDI(n) a.n = (decltype(a.n))(void*)GetProcAddress(m, #n), a.ok = a.ok && a.n
  a.ok = true;
  OVL_GDI(CreateCompatibleDC); OVL_GDI(CreateFontW); OVL_GDI(SelectObject); OVL_GDI(GetTextFaceW);
  OVL_GDI(GetTextMetricsW); OVL_GDI(CreateDIBSection); OVL_GDI(SetTextColor); OVL_GDI(SetBkMode); OVL_GDI(TextOutW);
  OVL_GDI(GdiFlush); OVL_GDI(GetTextExtentPoint32W); OVL_GDI(DeleteObject); OVL_GDI(DeleteDC);
#undef OVL_GDI
  return TRUE;
}
static const GdiApi* gdi() {
  static GdiApi a;
  static INIT_ONCE once = INIT_ONCE_STATIC_INIT;
  InitOnceExecuteOnce(&once, gdi_load, &a, nullptr);
  return a.ok ? &a : nullptr;
}
// face without a trailing " Bold" into name; true when it had one
static bool face_split(const char* face, wchar_t* name, int cap) {
  size_t n = strlen(face);
  bool bold = n > 5 && ieq(face + n - 5, " bold");
  if (bold) n -= 5;
  int k = 0;
  for (size_t i = 0; i < n && k < cap - 1; i++) name[k++] = (wchar_t)(unsigned char)face[i];
  name[k] = 0;
  return bold;
}
// A Windows font (GDI, grey anti-aliased) at em px pixels; false when Windows has no face of that name (GDI would
// give another font) or a GDI call failed
static bool build_gdi(GlyphSet& out, const char* face, int px) {
  memset(&out, 0, sizeof out);
  out.kind = FK_GDI, out.px = px;
  strncpy(out.face, face, kFaceMax - 1);
  const GdiApi* G = gdi();
  if (!G) return false;
  wchar_t name[kFaceMax];
  bool bold = face_split(face, name, kFaceMax);
  HDC dc = G->CreateCompatibleDC(nullptr);
  if (!dc) return false;
  HFONT f = G->CreateFontW(-px, 0, 0, 0, bold ? FW_BOLD : FW_NORMAL, 0, 0, 0, DEFAULT_CHARSET, OUT_TT_PRECIS,
                        CLIP_DEFAULT_PRECIS, ANTIALIASED_QUALITY, DEFAULT_PITCH, name);
  bool ok = false;
  HBITMAP bmp = nullptr;
  if (f) {
    HGDIOBJ of = G->SelectObject(dc, f);
    wchar_t got[LF_FACESIZE] = {};
    G->GetTextFaceW(dc, LF_FACESIZE, got);
    TEXTMETRICW tm = {};
    G->GetTextMetricsW(dc, &tm);
    if (!_wcsicmp(got, name) && tm.tmHeight > 0) {
      int pad = px / 4 + 2, cw = tm.tmMaxCharWidth + 2 * pad, ch = tm.tmHeight + 2 * pad;
      BITMAPINFO bi = {};
      bi.bmiHeader.biSize = sizeof bi.bmiHeader, bi.bmiHeader.biWidth = cw, bi.bmiHeader.biHeight = -ch;
      bi.bmiHeader.biPlanes = 1, bi.bmiHeader.biBitCount = 32, bi.bmiHeader.biCompression = BI_RGB;
      uint32_t* bits = nullptr;
      bmp = G->CreateDIBSection(dc, &bi, DIB_RGB_COLORS, (void**)&bits, nullptr, 0);
      if (bmp && bits) {
        HGDIOBJ ob = G->SelectObject(dc, bmp);
        G->SetTextColor(dc, RGB(255, 255, 255));
        G->SetBkMode(dc, TRANSPARENT);
        int r = px >= 24 ? 2 : 1;   // (the ring: wider for big letters)
        out.line_h = tm.tmHeight + tm.tmExternalLeading, out.cap_h = tm.tmHeight, out.trail = 0, out.ring = r;
        // pass 1: each glyph's box (the lit cells), pass 2: the cells
        static uint16_t box[95][4];   // (x0, y0, x1, y1; present thread only: one build at a time, g_font_lk)
        uint32_t n = 0;
        for (int pass = 0; pass < 2; pass++) {
          for (int c = 0; c < 95; c++) {
            memset(bits, 0, (size_t)cw * ch * 4);
            wchar_t s = (wchar_t)(32 + c);
            G->TextOutW(dc, pad, pad, &s, 1);
            G->GdiFlush();
            Glyph& g = out.g[c];
            if (pass == 0) {
              SIZE sz = {};
              G->GetTextExtentPoint32W(dc, &s, 1, &sz);
              g.adv = (int16_t)sz.cx;
              int x0 = cw, y0 = ch, x1 = -1, y1 = -1;
              for (int y = 0; y < ch; y++)
                for (int x = 0; x < cw; x++)
                  if (bits[(size_t)y * cw + x] & 0xFF00) {
                    if (x < x0) x0 = x;
                    if (x > x1) x1 = x;
                    if (y < y0) y0 = y;
                    if (y > y1) y1 = y;
                  }
              if (x1 < 0) {
                box[c][0] = box[c][1] = 0, box[c][2] = box[c][3] = 0;
                g.w = g.h = 0;
                continue;
              }
              x0 -= r, y0 -= r, x1 += r, y1 += r;
              box[c][0] = (uint16_t)(x0 + 64), box[c][1] = (uint16_t)(y0 + 64), box[c][2] = (uint16_t)(x1 + 64),
              box[c][3] = (uint16_t)(y1 + 64);
              g.w = (int16_t)(x1 - x0 + 1), g.h = (int16_t)(y1 - y0 + 1);
              g.ox = (int16_t)(x0 - pad), g.oy = (int16_t)(y0 - pad), g.at = n;
              n += (uint32_t)(g.w * g.h);
            } else if (g.w) {
              int x0 = box[c][0] - 64, y0 = box[c][1] - 64;
              uint8_t* cell = out.cells + (size_t)g.at * 2;
              for (int y = 0; y < g.h; y++)
                for (int x = 0; x < g.w; x++) {
                  int sx = x0 + x, sy = y0 + y;
                  uint32_t v = sx >= 0 && sy >= 0 && sx < cw && sy < ch ? bits[(size_t)sy * cw + sx] : 0;
                  cell[((size_t)y * g.w + x) * 2] = (uint8_t)((v >> 8) & 0xFF);
                }
              add_ring(cell, g.w, g.h, r);
            }
          }
          if (pass == 0 && !set_alloc(out, n ? n : 1)) break;
          if (pass == 1) ok = true;
        }
        G->SelectObject(dc, ob);
      }
    }
    G->SelectObject(dc, of);
    G->DeleteObject(f);
  }
  if (bmp) G->DeleteObject(bmp);
  G->DeleteDC(dc);
  if (!ok) free_set(out);
  return ok;
}
#endif
// A set for (face, px): the built-in fonts by kind, a Windows font through GDI; a Windows font that can't be made
// falls back to 5x7 at the nearest whole scale (*fell set)
static bool build_set(GlyphSet& out, const char* face, int px, bool* fell) {
  if (fell) *fell = false;
  FontKind k = font_kind(face);
  if (k == FK_5X7 || k == FK_5X7BOLD) return build_5x7(out, k == FK_5X7BOLD, px);
  if (k == FK_OUTLINED) return build_outlined(out, px);
  if (build_gdi(out, face, px)) return true;
  if (fell) *fell = true;
  int s = (int)std::lround(px / 10.0);
  return build_5x7(out, false, s < 1 ? 1 : s);
}
// A set's width of s (n characters; lower case as upper for the built-in fonts, which have no lower case of their own)
static int set_width(const GlyphSet& gs, const char* s, size_t n) {
  int w = 0;
  for (size_t i = 0; i < n; i++) {
    unsigned c = (unsigned char)s[i];
    if (c < 32 || c > 126) continue;
    w += gs.g[c - 32].adv;
  }
  return w > 0 ? w - gs.trail : 0;
}

// Windows-font advances at em 100 (the Lua side's text widths: no glyphs drawn), by face; one at a time (g_adv_lk)
struct AdvTable {
  char face[kFaceMax];
  bool ok;
  int16_t adv[95];
  int16_t line;   // (line to line at em 100: tmHeight + tmExternalLeading, as build_gdi's line_h)
};
static const int kAdvTables = 6;
static AdvTable g_adv[kAdvTables];
static int g_nadv;
static SRWLOCK g_adv_lk = SRWLOCK_INIT;
static bool gdi_advances(const char* face, int16_t* adv, int* line = nullptr) {
  AcquireSRWLockExclusive(&g_adv_lk);
  AdvTable* t = nullptr;
  for (int i = 0; i < g_nadv && !t; i++)
    if (!strcmp(g_adv[i].face, face)) t = &g_adv[i];
  if (!t) {
    t = &g_adv[g_nadv < kAdvTables ? g_nadv++ : kAdvTables - 1];
    memset(t, 0, sizeof *t);
    strncpy(t->face, face, kFaceMax - 1);
#if defined(_WIN32)   // (elsewhere no face is found: t->ok stays false)
    wchar_t name[kFaceMax];
    bool bold = face_split(face, name, kFaceMax);
    const GdiApi* G = gdi();
    HDC dc = G ? G->CreateCompatibleDC(nullptr) : nullptr;
    HFONT f = dc ? G->CreateFontW(-100, 0, 0, 0, bold ? FW_BOLD : FW_NORMAL, 0, 0, 0, DEFAULT_CHARSET, OUT_TT_PRECIS,
                               CLIP_DEFAULT_PRECIS, ANTIALIASED_QUALITY, DEFAULT_PITCH, name)
                 : nullptr;
    if (f) {
      HGDIOBJ of = G->SelectObject(dc, f);
      wchar_t got[LF_FACESIZE] = {};
      G->GetTextFaceW(dc, LF_FACESIZE, got);
      TEXTMETRICW tm = {};
      if (!_wcsicmp(got, name) && G->GetTextMetricsW(dc, &tm) && tm.tmHeight > 0) {
        t->ok = true;
        t->line = (int16_t)(tm.tmHeight + tm.tmExternalLeading);
        for (int c = 0; c < 95; c++) {
          SIZE sz = {};
          wchar_t s = (wchar_t)(32 + c);
          G->GetTextExtentPoint32W(dc, &s, 1, &sz);
          t->adv[c] = (int16_t)sz.cx;
        }
      }
      G->SelectObject(dc, of);
      G->DeleteObject(f);
    }
    if (dc) G->DeleteDC(dc);
#endif
  }
  bool ok = t->ok;
  if (ok) memcpy(adv, t->adv, sizeof t->adv);
  if (ok && line) *line = t->line;
  ReleaseSRWLockExclusive(&g_adv_lk);
  return ok;
}
// The width in 1280x720 screen pixels of s at size in style st on a picture bw x bh (0 x 0: 1280x720), as the layer
// will draw it (a Windows font: from its advances at em 100, scaled); in screen units (k picture pixels each, both
// ways, k of bh::screen_area: B-fork-overlay-screen-ultrawide, before bw / 1280 across and bh / 720 down), so a box
// laid out in screen space holds its text on a picture that isn't 16:9 too
// line_out (when given): the line to line height in the same screen pixels (the built-in sets' line_h; a Windows
// font's tmHeight + tmExternalLeading), so a layout can space its rows for the font it gets
static double text_width_screen(const Style& st, double size, const char* s, size_t n, int bw, int bh,
                                double* line_out = nullptr) {
  if (bw <= 0 || bh <= 0) bw = 1280, bh = 720;
  const double sk = bh::screen_area(bw, bh).k;   // (picture pixels a screen pixel)
  double dev = dev_scale(size, st.pct, 720.0 * sk);
  FontKind k = font_kind(st.face);
  int px = font_px(k, dev);
  double w = 0;
  int16_t adv[95];
  int line100 = 0;
  if (k == FK_GDI && !gdi_advances(st.face, adv, &line100)) k = FK_5X7, px = font_px(FK_5X7, dev);   // (as build_set's fallback)
  if (line_out) {
    double l = k == FK_GDI ? line100 * px / 100.0 : k == FK_OUTLINED ? 14.0 * px : (double)kLineH * px;
    *line_out = l / sk;
  }
  for (size_t i = 0; i < n; i++) {
    unsigned c = (unsigned char)s[i];
    if (c < 32 || c > 126) continue;
    if (k == FK_GDI) w += adv[c - 32] * px / 100.0;
    else if (k == FK_OUTLINED) w += kOutlined[c - 32].adv * px;
    else w += (k == FK_5X7BOLD ? 7 : 6) * px;
  }
  return w / sk;
}

}  // namespace ovl
