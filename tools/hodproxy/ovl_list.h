// ovl_list.h: what scripts draw on the proxy overlay layer (hod.overlay, behaviour/bh_overlay.h; 2026-12-12, the
// user's "do it for collision and AI overlays too"). Plain data, no D3D: the game thread's handlers add quads and texts
// to this frame's list, the end of a player's update publishes it, and the present hook (ovl_d3d12.h) draws the last
// published list over the game, in back buffer pixels, so lines and letters stay sharp at every camera zoom.
//   - Coordinates: world (stage pixels) or screen (a 1280x720 view of this machine's camera). World points are put on
//     the back buffer with the camera the game draws with (cam_capture, from the owner draw; else read at present
//     time through the cam source), screen ones by the back buffer's size.
//   - Texts keep their size in screen pixels whatever the zoom (ovl_font.h: size, style).
//   - A frame's list replaces the last one when published; a list not published for kStaleMs, or older than 2 frames
//     at a publish, is not drawn (a hidden overlay, a menu, out of a stage).
// Leaf locks only: nothing here calls the game or a script.
#pragma once
#include <windows.h>
#include <atomic>
#include <cstdint>
#include <cstring>
#include <cmath>
#include "ovl_font.h"
#include "behaviour/bh_grow.h"

namespace ovl {

#ifdef HOD_FORK_HOST   // (OpenHoD: as many as the scripts' budget pays for; the lists grow. A quarter of INT32_MAX: 4 corners a quad)
static const int kListQuads = INT32_MAX / 4, kListTexts = INT32_MAX;
#else
static const int kListQuads = 16384, kListTexts = 1024;
#endif
static const int kTextMax = 128;
static const uint64_t kStaleMs = 250;

struct LQuad {
  float x[4], y[4];   // top-left, top-right, bottom-right, bottom-left (any four corners: two triangles 0-1-2, 0-2-3)
  uint32_t col;       // 0xAARRGGBB
  uint8_t screen;
};
struct LText {
  float x, y, size;   // the text's top-left; size: screen pixels a 5x7 font pixel (ovl_font.h)
  uint32_t col;
  uint8_t style, ring, screen, n;
  char s[kTextMax];
};
struct List {
  uint32_t frame;
  int nq, nt;
  uint64_t tick;      // (published: GetTickCount64)
  LQuad* q;           // [qcap], [tcap]: they grow, under g_list_lk (a snapshot's: its owner's)
  LText* t;
  int qcap, tcap;
};
// The camera the world points are drawn with (as features.h behaviour_screen_cam: the game's back buffer pixel of a
// world point is x * zoom - sx + shx, y * zoom + sy + shy; gw x gh the game's back buffer)
struct Cam {
  double zoom, sx, sy, shx, shy, gw, gh;
  bool ok;
};
typedef bool (*CamFn)(Cam* out);

static List g_cur, g_pub;            // (this frame's, being added to; the last published)
static SRWLOCK g_list_lk = SRWLOCK_INIT;
static std::atomic<bool> g_list_have{false};    // (a published list with something in it: the present's one load)
static std::atomic<int> g_list_dropped{0};      // (adds refused: the list full)
static std::atomic<uint64_t> g_layer_live{0};   // (GetTickCount64 of the last Present that could draw the layer)
static std::atomic<int> g_bb_w{0}, g_bb_h{0};   // (that Present's back buffer: hod.overlay.text_width's sizes)
static Style g_style[ST_COUNT];
static bool g_style_set;
static std::atomic<CamFn> g_cam_source{nullptr};
static Cam g_cam_drawn;                         // (cam_capture's, under g_cam_lk)
static uint64_t g_cam_drawn_at;
static SRWLOCK g_cam_lk = SRWLOCK_INIT;

static const Style* styles() {
  if (!g_style_set) style_defaults(g_style), g_style_set = true;
  return g_style;
}
// HOD_OVERLAY_STYLE's text (the proxy's attach: before any present); returns the parts taken, *bad the skipped
static int set_styles(const char* text, int* bad) {
  style_defaults(g_style);
  g_style_set = true;
  return parse_styles(text, g_style, bad);
}
// Whether a present drew (or could draw) the layer lately: the scripts' choice of this route over sprites
static bool layer_live() {
  uint64_t t = g_layer_live.load(std::memory_order_relaxed);
  return t && GetTickCount64() - t < 1000;
}

// ---- the game thread's side
static LQuad* list_quads(uint32_t frame, int n) {   // (g_list_lk held exclusive) room for n quads of this frame
  if (g_cur.frame != frame) g_cur.frame = frame, g_cur.nq = g_cur.nt = 0;
  if (n > kListQuads - g_cur.nq || !bh::array_room(g_cur.q, g_cur.qcap, g_cur.nq + n)) return nullptr;
  LQuad* q = &g_cur.q[g_cur.nq];
  g_cur.nq += n;
  return q;
}
// n quads into frame's list (false: no room for all of them; none added)
static bool add_quads(uint32_t frame, const LQuad* q, int n) {
  if (n <= 0) return true;
  AcquireSRWLockExclusive(&g_list_lk);
  LQuad* d = list_quads(frame, n);
  if (d) memcpy(d, q, sizeof(LQuad) * (size_t)n);
  ReleaseSRWLockExclusive(&g_list_lk);
  if (!d) g_list_dropped.fetch_add(1, std::memory_order_relaxed);
  return d != nullptr;
}
static bool add_text(uint32_t frame, const LText& t) {
  AcquireSRWLockExclusive(&g_list_lk);
  if (g_cur.frame != frame) g_cur.frame = frame, g_cur.nq = g_cur.nt = 0;
  bool ok = g_cur.nt < kListTexts && bh::array_room(g_cur.t, g_cur.tcap, g_cur.nt + 1);
  if (ok) g_cur.t[g_cur.nt++] = t;
  ReleaseSRWLockExclusive(&g_list_lk);
  if (!ok) g_list_dropped.fetch_add(1, std::memory_order_relaxed);
  return ok;
}
// l's rows into out (its lists grow; without the memory for them it is empty)
static void list_copy(List* out, const List& l) {
  const bool room = bh::array_room(out->q, out->qcap, l.nq) && bh::array_room(out->t, out->tcap, l.nt);
  out->frame = l.frame, out->nq = room ? l.nq : 0, out->nt = room ? l.nt : 0;
  if (out->nq) memcpy(out->q, l.q, sizeof(LQuad) * (size_t)out->nq);
  if (out->nt) memcpy(out->t, l.t, sizeof(LText) * (size_t)out->nt);
}
// The end of a player's update in frame: this frame's list (so far) becomes the drawn one; with none this frame, an
// older one is dropped once it is 2 frames old (the overlay hidden, the mod off)
static void publish(uint32_t frame) {
  if (!g_list_have.load(std::memory_order_relaxed) && g_cur.frame != frame) return;   // (nothing either way)
  AcquireSRWLockExclusive(&g_list_lk);
  if (g_cur.frame == frame) {
    list_copy(&g_pub, g_cur);
    g_pub.tick = GetTickCount64();
    g_list_have.store(g_pub.nq + g_pub.nt > 0, std::memory_order_relaxed);
  } else if (frame - g_pub.frame > 2) {
    g_pub.nq = g_pub.nt = 0;
    g_list_have.store(false, std::memory_order_relaxed);
  }
  ReleaseSRWLockExclusive(&g_list_lk);
}
// The camera the game draws this frame with (the owner draw: the frame's world draws are placed with it)
static void cam_capture(const Cam& c) {
  if (!c.ok) return;
  AcquireSRWLockExclusive(&g_cam_lk);
  g_cam_drawn = c, g_cam_drawn_at = GetTickCount64();
  ReleaseSRWLockExclusive(&g_cam_lk);
}

// ---- the present's side
// The published list into out (false: none, or stale)
static bool snapshot(List* out) {
  if (!g_list_have.load(std::memory_order_relaxed)) return false;
  AcquireSRWLockShared(&g_list_lk);
  bool ok = g_pub.nq + g_pub.nt > 0 && GetTickCount64() - g_pub.tick < kStaleMs;
  if (ok) {
    list_copy(out, g_pub);
    out->tick = g_pub.tick;
    ok = out->nq + out->nt > 0;
  }
  ReleaseSRWLockShared(&g_list_lk);
  return ok;
}
// The camera for this present: the owner draw's of the last 200 ms, else the source's read now
static bool present_cam(Cam* out) {
  AcquireSRWLockShared(&g_cam_lk);
  bool ok = g_cam_drawn_at && GetTickCount64() - g_cam_drawn_at < 200;
  if (ok) *out = g_cam_drawn;
  ReleaseSRWLockShared(&g_cam_lk);
  if (ok) return true;
  CamFn f = g_cam_source.load(std::memory_order_relaxed);
  return f && f(out) && out->ok;
}
// The game's picture in the back buffer (bw x bh): at (px, py), pw x ph. The game (gw x gh, the camera's) shows it
// fitted with its shape kept, centred (game run 2026-12-12, the user's 1922x1112 window: the 16:9 picture 1922x1081
// between two black bars of 15 px; drawn stretched to the whole height, the collision cells and boxes came out up to a
// tile below the floor tiles). No camera: the whole buffer.
static void picture(const Cam* cam, int bw, int bh, double* px, double* py, double* pw, double* ph) {
  if (!cam || !cam->ok || !(cam->gw > 0) || !(cam->gh > 0)) {
    *px = *py = 0, *pw = bw, *ph = bh;
    return;
  }
  double kx = bw / cam->gw, ky = bh / cam->gh, k = kx < ky ? kx : ky;
  *pw = cam->gw * k, *ph = cam->gh * k, *px = (bw - *pw) * 0.5, *py = (bh - *ph) * 0.5;
}
// A point into back buffer pixels (bw x bh): world through the camera (none: false), screen as the 1280x720 view of
// the game's picture's largest 16:9 part in the middle (bh::screen_area; no camera: of the whole buffer); both on the picture where the game shows it (picture above)
static bool to_bb(bool screen, double x, double y, const Cam* cam, int bw, int bh, double* ox, double* oy) {
  double px, py, pw, ph;
  picture(cam, bw, bh, &px, &py, &pw, &ph);
  if (screen) {   // (the picture's 16:9 screen area, as hod.draw: B-fork-overlay-screen-ultrawide)
    const bh::ScreenArea a = bh::screen_area(pw, ph);
    *ox = px + a.ox + x * a.k, *oy = py + a.oy + y * a.k;
    return true;
  }
  if (!cam || !cam->ok || !(cam->gw > 0) || !(cam->gh > 0)) return false;
  double k = pw / cam->gw;
  *ox = px + (x * cam->zoom - cam->sx + cam->shx) * k;
  *oy = py + (y * cam->zoom + cam->sy + cam->shy) * k;
  return std::isfinite(*ox) && std::isfinite(*oy);
}

}  // namespace ovl
