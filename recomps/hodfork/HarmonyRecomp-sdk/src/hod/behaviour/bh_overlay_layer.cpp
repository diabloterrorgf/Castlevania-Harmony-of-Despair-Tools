// openhod: the behaviour overlay layer through the SDK's native overlay (bh_overlay_layer.h). The proxy's present-time
// drawing (tools/hodproxy/ovl_d3d12.h: build_vertices, sets_for, atlas_pack, panel_set, panel_left, panel_below and
// compose's panel placement) redone as quads for rex::ui::LayerFrame. The window here is the proxy's back buffer.
#include "bh_overlay_layer.h"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <deque>
#include <memory>
#include <vector>

namespace hod::behaviour::overlay {

namespace {

using ovl::Glyph;
using ovl::GlyphSet;

// ---- the layer's glyph sets and their atlas (UI thread only: the provider runs there, one frame at a time)
constexpr size_t kSets = 8;   // (sets kept from earlier frames; a frame that asks for more gets them)
constexpr int kAtlasW = 1024, kAtlasMaxH = 4096;
struct SetEntry {
  GlyphSet gs;
  int key;                    // (the px asked for: a Windows font's fallback set has the 5x7 scale in gs.px)
  bool used;
  uint16_t ax[95], ay[95];    // (each glyph's letter-only image in the atlas)
  uint16_t rx[95], ry[95];    // (its letter-over-black-ring image)
};
std::deque<SetEntry> g_sets;   // (its entries never move)
size_t g_sets_most = SIZE_MAX;  // (kSets once more of them than that didn't fit in the atlas)
std::shared_ptr<const rex::NativeOverlayAtlas> g_atlas;
uint64_t g_atlas_ver;
uint64_t g_pack_failed_at;   // (GetTickCount64 of the last frame whose sets didn't fit: none built for 2 s)

SetEntry* set_find(const char* face, int px) {
  const ovl::FontKind k = ovl::font_kind(face);
  for (SetEntry& e : g_sets)
    if (e.used && e.key == px &&
        ((k != ovl::FK_GDI && e.gs.kind == k && !e.gs.face[0]) || (k == ovl::FK_GDI && !strcmp(e.gs.face, face))))
      return &e;
  return nullptr;
}
SetEntry* set_add(const char* face, int px, size_t most) {
  SetEntry* e = nullptr;
  for (SetEntry& x : g_sets)
    if (!e && !x.used) e = &x;
  if (!e && g_sets.size() < most) e = &g_sets.emplace_back();
  if (!e) return nullptr;
  bool fell = false;
  if (!ovl::build_set(e->gs, face, px, &fell)) return nullptr;
  if (ovl::font_kind(face) == ovl::FK_GDI) strncpy(e->gs.face, face, ovl::kFaceMax - 1);   // (the key, also for a fallback)
  else e->gs.face[0] = 0;
  e->used = true, e->key = px;
  return e;
}
void sets_clear() {
  for (SetEntry& e : g_sets)
    if (e.used) ovl::free_set(e.gs), e.used = false;
  g_sets.clear();   // (places left from a frame with many sets would let later frames keep more than kSets)
}

// One glyph's image into the atlas at (x, y): RGBA8 (red first), white where the letter is with its coverage in
// alpha; with ring, black where only the ring is (the proxy's shader: alpha max(letter, ring), colour times
// letter / alpha), so a vertex colour tints the letter and leaves the ring black
void bake(std::vector<uint8_t>& img, int x, int y, const GlyphSet& gs, const Glyph& g, bool ring) {
  for (int r = 0; r < g.h; r++)
    for (int c = 0; c < g.w; c++) {
      const uint8_t* cell = gs.cells + ((size_t)g.at + (size_t)r * g.w + c) * 2;
      const uint32_t letter = cell[0], rg = ring ? cell[1] : 0;
      const uint32_t a = letter > rg ? letter : rg;
      uint8_t* p = &img[((size_t)(y + r) * kAtlasW + x + c) * 4];
      const uint8_t v = a ? (uint8_t)((letter * 255 + a / 2) / a) : 0;
      p[0] = p[1] = p[2] = v;
      p[3] = (uint8_t)a;
    }
}
// The atlas from every set in the cache (shelf packing, kAtlasW wide, each glyph twice); false: they don't fit
bool atlas_pack() {
  int x = 0, y = 0, shelf = 0;
  auto place = [&](const Glyph& g, uint16_t* ox, uint16_t* oy) {
    if (x + g.w > kAtlasW) x = 0, y += shelf, shelf = 0;
    *ox = (uint16_t)x, *oy = (uint16_t)y;
    x += g.w + 1;
    if (g.h + 1 > shelf) shelf = g.h + 1;
  };
  for (SetEntry& e : g_sets) {
    if (!e.used) continue;
    for (int c = 0; c < 95; c++) {
      const Glyph& g = e.gs.g[c];
      e.ax[c] = e.ay[c] = e.rx[c] = e.ry[c] = 0;
      if (!g.w || !g.h) continue;
      if (g.w > kAtlasW) return false;
      place(g, &e.ax[c], &e.ay[c]);
      place(g, &e.rx[c], &e.ry[c]);
    }
  }
  int h = y + shelf;
  if (h > kAtlasMaxH) return false;
  h = (h + 63) & ~63;
  if (h < 64) h = 64;
  auto atlas = std::make_shared<rex::NativeOverlayAtlas>();
  atlas->width = kAtlasW;
  atlas->height = (uint32_t)h;
  atlas->rgba.assign((size_t)kAtlasW * h * 4, 0);
  for (SetEntry& e : g_sets) {
    if (!e.used) continue;
    for (int c = 0; c < 95; c++) {
      const Glyph& g = e.gs.g[c];
      if (!g.w || !g.h) continue;
      bake(atlas->rgba, e.ax[c], e.ay[c], e.gs, g, false);
      bake(atlas->rgba, e.rx[c], e.ry[c], e.gs, g, true);
    }
  }
  atlas->version = ++g_atlas_ver;
  g_atlas = std::move(atlas);
  return true;
}

// The sets these keys ask for, (face, px) each, built when missing (a full cache: emptied and refilled with this
// frame's), the atlas packed again when the cache changed. False: they don't fit in the atlas (nothing is drawn
// with them this frame; none built again for 2 s).
struct Want {
  const char* face;
  int px;
  SetEntry* got;
};
bool sets_for(std::vector<Want>& want) {
  if (g_pack_failed_at && GetTickCount64() - g_pack_failed_at < 2000) {
    for (Want& w : want) w.got = nullptr;
    return false;
  }
  g_pack_failed_at = 0;
  const size_t most = std::min(g_sets_most, std::max(kSets, want.size()));
  bool changed = false;
  for (int pass = 0; pass < 2; pass++) {
    bool full = false;
    for (Want& w : want) {
      w.got = set_find(w.face, w.px);
      if (!w.got && (w.got = set_add(w.face, w.px, most)) != nullptr) changed = true;
      if (!w.got) full = true;
    }
    if (!full || pass) break;
    sets_clear();   // (a full cache: start again with only this frame's)
    changed = true;
  }
  if (changed && !atlas_pack()) {
    sets_clear();
    if (most > kSets) {   // (as many as always: the frame's first ones are drawn)
      g_sets_most = kSets;
      return sets_for(want);
    }
    for (Want& w : want) w.got = nullptr;
    g_atlas.reset();
    g_pack_failed_at = GetTickCount64();
    return false;
  }
  return true;
}

uint32_t rgba_of(uint32_t argb) { return (argb & 0xFF00FF00u) | ((argb >> 16) & 0xFF) | ((argb & 0xFF) << 16); }

// One glyph of set e at (x0, y0) (its bitmap's top-left in window pixels), tinted col
void glyph_quad(rex::ui::LayerFrame& f, const SetEntry& e, int c, double x0, double y0, bool ring, uint32_t col) {
  const Glyph& g = e.gs.g[c];
  if (!g.w || !g.h || !g_atlas) return;
  const float wu = 1.0f / (float)g_atlas->width, wv = 1.0f / (float)g_atlas->height;
  const float ax = ring ? e.rx[c] : e.ax[c], ay = ring ? e.ry[c] : e.ay[c];
  f.AddTexturedRect((float)x0, (float)y0, (float)(x0 + g.w), (float)(y0 + g.h), ax * wu, ay * wv, (ax + g.w) * wu,
                    (ay + g.h) * wv, col);
}

// ---- the panel's place (ovl_d3d12.h panel_left, panel_below, screen_box and compose's HUD step)
struct Place {
  const ovl::Cam* cam;
  double px, py, pw, ph;
  int bw, bh;
};
bool screen_box(const ovl::LQuad& q, const Place& P, double* x0, double* y0, double* x1, double* y1) {
  if (!q.screen) return false;
  *x0 = *y0 = 1e30, *x1 = *y1 = -1e30;
  for (int k = 0; k < 4; k++) {
    double x, y;
    ToWindow(true, q.x[k], q.y[k], P.cam, P.px, P.py, P.pw, P.ph, &x, &y);
    *x0 = std::min(*x0, x), *x1 = std::max(*x1, x), *y0 = std::min(*y0, y), *y1 = std::max(*y1, y);
  }
  const bh::ScreenArea a = bh::screen_area(P.pw, P.ph);   // (a full-screen quad covers the 16:9 area, not the window)
  return !(*x1 - *x0 >= 1280 * a.k * 0.9 && *y1 - *y0 >= 720 * a.k * 0.9);
}
int panel_left(const ovl::List& l, const Place& P, const ovl::Layout& L) {
  int fw = L.w + L.sx, right = L.x + L.w, gap = 2 * (L.s > 0 ? L.s : 1), moved = 0;
  for (int pass = 0; pass < 8; pass++) {
    int edge = right;
    for (int i = 0; i < l.nq; i++) {
      double x0, y0, x1, y1;
      if (!screen_box(l.q[i], P, &x0, &y0, &x1, &y1)) continue;
      if (x1 <= right - fw || x0 >= right || y1 <= L.y || y0 >= L.y + L.h) continue;   // (not under the panel)
      int e = (int)std::floor(x0) - gap;
      if (e < edge) edge = e;
    }
    if (edge == right) break;
    if (edge - fw < 0) return -1;
    right = moved = edge;
  }
  return moved;
}
int panel_below(const ovl::List& l, const Place& P, const ovl::Layout& L) {
  int top = L.y, gap = 2 * (L.s > 0 ? L.s : 1), moved = 0;
  for (int pass = 0; pass < 8; pass++) {
    int low = top;
    for (int i = 0; i < l.nq; i++) {
      double x0, y0, x1, y1;
      if (!screen_box(l.q[i], P, &x0, &y0, &x1, &y1)) continue;
      if (x1 <= L.x || x0 >= L.x + L.w || y1 <= top || y0 >= top + L.h) continue;   // (not under the panel)
      int b = (int)std::ceil(y1) + gap;
      if (b > low) low = b;
    }
    if (low == top) break;
    top = moved = low;
  }
  return moved;
}
constexpr double kHudRight = 364, kHudBottom = 128;   // (the game's player 1 HUD in its picture's 1280x720 view)
// the boss room bar's colours (ARGB)
constexpr uint32_t kBarFrame = 0xFF101010u, kBarEmpty = 0xFF401010u, kBarFill = 0xFFD03030u, kBarText = 0xFFFFFFFFu;

// The panel's layout L (false: not drawn) as compose places it: top right, then left of the layer's screen boxes it
// would cover (and under the HUD if that brings it over it), else below them
bool panel_layout(const ovl::Text& t, const ovl::List* l, const Place& P, const GlyphSet* gs, ovl::Layout* out) {
  ovl::Layout L;
  if (!ovl::layout(t, P.bw, P.bh, &L, gs)) return false;
  const int right = l ? panel_left(*l, P, L) : 0;   // (0: nothing of the layer's under it)
  if (right) {
    ovl::Layout M;
    bool placed = false;
    if (right > 0 && ovl::layout(t, P.bw, P.bh, &M, gs, 0, right) && !M.sx) {   // (left of the legend)
      double hx, hy;
      ToWindow(true, kHudRight, kHudBottom, P.cam, P.px, P.py, P.pw, P.ph, &hx, &hy);
      if (M.x < hx && M.y < hy) {
        ovl::Layout H;
        if (ovl::layout(t, P.bw, P.bh, &H, gs, (int)std::ceil(hy) + 2 * M.s, right) && !H.sx && !panel_left(*l, P, H))
          L = H, placed = true;
      } else {
        L = M, placed = true;
      }
    }
    if (!placed) {   // (no room on the left: below the legend; pushed off the bottom: where it was, over it)
      const int below = panel_below(*l, P, L);
      if (below > 0 && ovl::layout(t, P.bw, P.bh, &M, gs, below)) L = M;
    }
  }
  *out = L;
  return true;
}

}  // namespace

void Picture(const rex::ui::LayerFrame& frame, const ovl::Cam* cam, double* px, double* py, double* pw, double* ph) {
  if (frame.picture_known && frame.picture_width > 0 && frame.picture_height > 0) {
    *px = frame.picture_x, *py = frame.picture_y, *pw = frame.picture_width, *ph = frame.picture_height;
    return;
  }
  ovl::picture(cam, (int)frame.window_width, (int)frame.window_height, px, py, pw, ph);
}

bool ToWindow(bool screen, double x, double y, const ovl::Cam* cam, double px, double py, double pw, double ph,
              double* ox, double* oy) {
  if (screen) {   // (the picture's largest 16:9 part in the middle, as hod.draw: B-fork-overlay-screen-ultrawide)
    const bh::ScreenArea a = bh::screen_area(pw, ph);
    *ox = px + a.ox + x * a.k, *oy = py + a.oy + y * a.k;
    return true;
  }
  if (!cam || !cam->ok || !(cam->gw > 0) || !(cam->gh > 0)) return false;
  // (the camera's back buffer gw x gh is the guest picture the presenter showed in pw x ph: each axis its own scale,
  //  so a stretched picture lines up too)
  *ox = px + (x * cam->zoom - cam->sx + cam->shx) * (pw / cam->gw);
  *oy = py + (y * cam->zoom + cam->sy + cam->shy) * (ph / cam->gh);
  return std::isfinite(*ox) && std::isfinite(*oy);
}

Output Build(const Input& in, rex::ui::LayerFrame& frame) {
  Output out;
  const int bw = (int)frame.window_width, bh = (int)frame.window_height;
  if (bw <= 0 || bh <= 0) return out;
  ovl::Style defaults[ovl::ST_COUNT];
  const ovl::Style* st = in.styles;
  if (!st) ovl::style_defaults(defaults), st = defaults;
  const ovl::Cam* cam = in.cam && in.cam->ok ? in.cam : nullptr;
  Place P{cam, 0, 0, 0, 0, bw, bh};
  Picture(frame, cam, &P.px, &P.py, &P.pw, &P.ph);
  out.picture_w = (int)std::lround(P.pw), out.picture_h = (int)std::lround(P.ph);
  const ovl::List* l = in.list && (in.list->nq > 0 || in.list->nt > 0) ? in.list : nullptr;

  // (the screen area's height, from the same rounded picture size hod.overlay.text_width gets: the same font px)
  const double area_h = ovl::screen_area_h(out.picture_w, out.picture_h);
  // Every set this frame needs: the list's texts (sized by the screen area's height: screen space is a view of it) and
  // the panel's (the panel style at the window's whole-number scale, as ovl_raster.h)
  std::vector<Want> want;
  const int nt = l ? l->nt : 0;   // (as many as the list holds: it grows, ovl_list.h)
  want.reserve((size_t)nt + 2);
  for (int i = 0; i < nt; i++) {
    const ovl::LText& t = l->t[i];
    const ovl::Style& s = st[t.style < ovl::ST_COUNT ? t.style : ovl::ST_COLLISION];
    want.push_back({s.face, ovl::font_px(ovl::font_kind(s.face), ovl::dev_scale(t.size, s.pct, area_h)), nullptr});
  }
  const bool label = in.bar && in.bar->label && in.bar->label[0];
  if (label) {   // (the bar's label: the collision style at kBarLabelSize, scaled with the picture as list texts)
    const ovl::Style& s = st[ovl::ST_COLLISION];
    want.push_back({s.face, ovl::font_px(ovl::font_kind(s.face), ovl::dev_scale(kBarLabelSize, s.pct, area_h)), nullptr});
  }
  const int s0 = in.panel ? ovl::scale_for(bw, bh) : 0;
  if (s0 > 0) {
    const ovl::Style& s = st[ovl::ST_PANEL];
    want.push_back({s.face, ovl::font_px(ovl::font_kind(s.face), s0 * s.pct / 100.0), nullptr});
  }
  if (!want.empty() && !sets_for(want)) out.atlas_full = true;
  frame.atlas = g_atlas;

  if (l) {
    const int nq = l->nq;
    for (int i = 0; i < nq; i++) {
      const ovl::LQuad& q = l->q[i];
      double x[4], y[4];
      bool ok = true;
      for (int k = 0; k < 4 && ok; k++) ok = ToWindow(q.screen, q.x[k], q.y[k], cam, P.px, P.py, P.pw, P.ph, &x[k], &y[k]);
      if (!ok) continue;
      if ((x[0] < 0 && x[1] < 0 && x[2] < 0 && x[3] < 0) || (y[0] < 0 && y[1] < 0 && y[2] < 0 && y[3] < 0) ||
          (x[0] > bw && x[1] > bw && x[2] > bw && x[3] > bw) || (y[0] > bh && y[1] > bh && y[2] > bh && y[3] > bh))
        continue;
      frame.AddQuad({(float)x[0], (float)x[1], (float)x[2], (float)x[3]}, {(float)y[0], (float)y[1], (float)y[2], (float)y[3]},
                    rgba_of(q.col));
      out.quads++;
    }
    for (int i = 0; i < nt; i++) {
      const ovl::LText& t = l->t[i];
      const SetEntry* e = want[(size_t)i].got;
      double px, py;
      if (!e || !ToWindow(t.screen, t.x, t.y, cam, P.px, P.py, P.pw, P.ph, &px, &py)) continue;
      px = std::floor(px + 0.5), py = std::floor(py + 0.5);   // (whole pixels: the letters keep their shape)
      if (px > bw || py > bh) continue;
      const bool ring = t.ring || e->gs.kind == ovl::FK_OUTLINED;
      const uint32_t col = rgba_of(t.col);
      double pen = px;
      for (int k = 0; k < t.n && k < ovl::kTextMax; k++) {
        const unsigned c = (unsigned char)t.s[k];
        if (c < 32 || c > 126) continue;
        const Glyph& g = e->gs.g[c - 32];
        const double x0 = pen + g.ox, y0 = py + g.oy;
        if (c != 32 && g.w && g.h && x0 < bw && x0 + g.w > 0 && y0 + g.h > 0 && y0 < bh) glyph_quad(frame, *e, (int)c - 32, x0, y0, ring, col);
        pen += g.adv;
      }
      out.texts++;
    }
  }

  if (in.bar) {   // the boss room's HP bar: a dark frame, the empty part, the filled part, the label centred above
    double x0, y0, x1, y1;
    ToWindow(true, kBarX0, kBarY0, cam, P.px, P.py, P.pw, P.ph, &x0, &y0);
    ToWindow(true, kBarX1, kBarY1, cam, P.px, P.py, P.pw, P.ph, &x1, &y1);
    const double f = std::isfinite(in.bar->frac) ? std::clamp((double)in.bar->frac, 0.0, 1.0) : 0.0;
    const double edge = std::max(1.0, std::floor(bh::screen_area(P.pw, P.ph).k * 2));   // (2 px at 720 lines of the area)
    frame.AddRect((float)(x0 - edge), (float)(y0 - edge), (float)(x1 + edge), (float)(y1 + edge), rgba_of(kBarFrame));
    frame.AddRect((float)x0, (float)y0, (float)x1, (float)y1, rgba_of(kBarEmpty));
    if (f > 0) frame.AddRect((float)x0, (float)y0, (float)(x0 + (x1 - x0) * f), (float)y1, rgba_of(kBarFill));
    out.bar = true;
    const SetEntry* e = label ? want[(size_t)nt].got : nullptr;
    if (e) {
      double w = 0;
      for (const char* c = in.bar->label; *c; c++)
        if ((unsigned char)*c >= 32 && (unsigned char)*c <= 126) w += e->gs.g[(unsigned char)*c - 32].adv;
      const bool ring = e->gs.kind == ovl::FK_OUTLINED;
      double pen = std::floor((x0 + x1) / 2 - w / 2 + 0.5);
      const double top = std::floor(y0 - edge - 2 - e->gs.line_h + 0.5);
      for (const char* c = in.bar->label; *c; c++) {
        const unsigned k = (unsigned char)*c;
        if (k < 32 || k > 126) continue;
        const Glyph& g = e->gs.g[k - 32];
        if (k != 32 && g.w && g.h) glyph_quad(frame, *e, (int)k - 32, pen + g.ox, top + g.oy, ring, rgba_of(kBarText));
        pen += g.adv;
      }
    }
  }

  if (s0 > 0 && want.back().got) {
    const SetEntry& e = *want.back().got;
    ovl::Layout L;
    if (panel_layout(*in.panel, l, P, &e.gs, &L)) {
      const ovl::Text& t = *in.panel;
      frame.AddRect((float)L.x, (float)L.y, (float)(L.x + L.w), (float)(L.y + L.h), rgba_of(ovl::kBacking));
      const bool ring = e.gs.kind == ovl::FK_OUTLINED;
      const int pad = ovl::kPad * L.s, n = std::min(t.n, ovl::kLines);
      for (int i = 0; i < n; i++) {
        const uint32_t col = rgba_of(t.color[i] | 0xFF000000u);
        const double top = L.y - L.sy + pad + i * e.gs.line_h;
        double pen = L.x - L.sx + pad;
        for (int k = 0; k < ovl::kCols && t.line[i][k]; k++) {
          const unsigned c = (unsigned char)t.line[i][k];
          if (c < 32 || c > 126) continue;
          const Glyph& g = e.gs.g[c - 32];
          if (c != 32) glyph_quad(frame, e, (int)c - 32, pen + g.ox, top + g.oy, ring, col);   // (a space: nothing to draw)
          pen += g.adv;
        }
      }
      out.panel = true;
    }
  }
  return out;
}

void ResetCache() {
  sets_clear();
  g_atlas.reset();
  g_pack_failed_at = 0;
}

}  // namespace hod::behaviour::overlay
