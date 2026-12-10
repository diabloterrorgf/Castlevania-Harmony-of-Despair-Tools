// bh_drawlist.h: three-buffer draw lists per (mod, owner) (spec v0.7 B, v0.8). Handlers queue draws into the buffer
// being written; the owner's update publishes it at its end (its draw comes after its update); the draw path reads
// the published one under a reader count, without any mod lock. A buffer is rewritten only when it is not the
// published one and no reader holds it, so a reader never sees a buffer change under it whether or not update and draw
// overlap. If no buffer is free, the previous list stays and this frame's is dropped (draw lists are the one table
// allowed to drop a frame, v0.9). A stopped handler's draws are cut back to where it started (v0.14).
//   reader: i = cur; buf[i].readers++; if cur still i, read buf[i]; buf[i].readers--   (else undo and retry)
// One writer per list: the owning mod, under its lock.
#pragma once
#include <windows.h>
#include <atomic>
#include <cstdint>
#include <cstring>

namespace bh {

static const uint32_t kMaxDraws = 512, kMaxQuadVerts = 2048;   // per frame per (mod, owner), spec §5.11
static const int kDrawOwners = 16;   // a list per player (its own handlers' draws, drawn in its owner draw)

struct DrawCmd {
  uint32_t sprite, frame;   // engine asset index and frame (checked when queued)
  float x, y;
  float scale_x, scale_y, angle, pivot_x, pivot_y, opacity;
  uint32_t tint;            // 0xAARRGGBB
  int32_t palette;          // the palette row 0-255; -1 = row 0 (the copy's default, as before palette)
  uint32_t palette_of;      // FNV-1 of a game resource name whose palette table the draw uses (0: the sprite's own)
  float depth;              // NaN = the body's own; else at least the body's own (Familiars G2)
  uint8_t list, relative;   // list: 0xFF = the body's own, else 0-6 (raised to, never lowered); relative: 0 world,
                            //  1 before_body, 2 after_body
  uint8_t blend, flip, kind;   // kind: 0 sprite, 1 quads
  uint8_t layer_abs;        // list is a layer (hod.draw's layer, v0.47): exactly that list, depth as given
  uint8_t screen;           // space "screen" (v0.66): x / y, the quads' x / y and the scale are 1280x720 screen pixels,
                            //  made world ones in the owner draw with the camera then (features.h behaviour_art_one)
  uint8_t snap;             // hod.draw's snap (v0.67): a world draw put on whole back buffer pixels there, its scale on
                            //  whole back buffer pixels a texel
  uint32_t quad_first, quad_count;  // into the buffer's vertices (kind 1)
};
struct QuadVert {
  float x, y, u, v;
  uint32_t color;
};

struct DrawBuf {
  std::atomic<int> readers;
  uint32_t ncmd, nvert;
  uint64_t frame;           // the owner frame it was written in
  DrawCmd cmd[kMaxDraws];
  QuadVert vert[kMaxQuadVerts];
};

struct DrawList {
  DrawBuf* buf[3];          // allocated on the first draw of this (mod, owner)
  std::atomic<int> cur;     // published buffer, -1 none
  int writing;              // buffer being filled, -1 none (writer only)
  uint32_t dropped;         // frames dropped for want of a free buffer
};

static void drawlist_init(DrawList& d) {
  d.buf[0] = d.buf[1] = d.buf[2] = nullptr;
  d.cur.store(-1);
  d.writing = -1;
  d.dropped = 0;
}

static bool drawlist_alloc(DrawList& d) {
  for (int i = 0; i < 3; i++)
    if (!d.buf[i]) {
      void* p = HeapAlloc(GetProcessHeap(), HEAP_ZERO_MEMORY, sizeof(DrawBuf));
      if (!p) return false;
      d.buf[i] = (DrawBuf*)p;   // (zeroed: readers 0, empty)
    }
  return true;
}

// Writer: the buffer to queue this frame's draws into (null: none free this frame, the draws are dropped). A buffer
// still being filled from an earlier frame (its publish was skipped: a busy lock) starts again for this one.
static DrawBuf* drawlist_back(DrawList& d, uint64_t frame) {
  if (d.writing >= 0) {
    DrawBuf* b = d.buf[d.writing];
    if (b->frame != frame) b->ncmd = b->nvert = 0, b->frame = frame;
    return b;
  }
  if ((!d.buf[0] || !d.buf[1] || !d.buf[2]) && !drawlist_alloc(d)) return nullptr;   // (a partial alloc retries)
  int c = d.cur.load();
  for (int i = 0; i < 3; i++) {
    if (i == c || d.buf[i]->readers.load() != 0) continue;
    d.writing = i;
    DrawBuf* b = d.buf[i];
    b->ncmd = b->nvert = 0;
    b->frame = frame;
    return b;
  }
  d.dropped++;
  return nullptr;
}

struct DrawMark {
  uint32_t ncmd, nvert;
  int writing;
};
// (frame: the current one; a buffer left from an earlier frame counts as none, since the next draw restarts it)
static DrawMark drawlist_mark(DrawList& d, uint64_t frame = UINT64_MAX) {
  DrawMark m = {0, 0, d.writing};
  if (d.writing >= 0 && frame != UINT64_MAX && d.buf[d.writing]->frame != frame) m.writing = -1;
  else if (d.writing >= 0) {
    m.ncmd = d.buf[d.writing]->ncmd;
    m.nvert = d.buf[d.writing]->nvert;
  }
  return m;
}
// A stopped handler: its draws go (v0.14)
static void drawlist_cut(DrawList& d, const DrawMark& m) {
  if (d.writing < 0) return;
  DrawBuf* b = d.buf[d.writing];
  if (m.writing != d.writing) {   // (the handler started the buffer)
    b->ncmd = b->nvert = 0;
    return;
  }
  b->ncmd = m.ncmd;
  b->nvert = m.nvert;
}

static bool drawlist_add(DrawBuf* b, const DrawCmd& c) {
  if (!b || b->ncmd >= kMaxDraws) return false;
  b->cmd[b->ncmd++] = c;
  return true;
}
static bool drawlist_add_quads(DrawBuf* b, DrawCmd c, const QuadVert* v, uint32_t n) {
  if (!b || b->ncmd >= kMaxDraws || n > kMaxQuadVerts - b->nvert) return false;
  memcpy(&b->vert[b->nvert], v, sizeof(QuadVert) * n);
  c.kind = 1;
  c.quad_first = b->nvert;
  c.quad_count = n;
  b->nvert += n;
  b->cmd[b->ncmd++] = c;
  return true;
}

// Writer, at the end of the owner's update: the filled buffer becomes the one drawn
static void drawlist_publish(DrawList& d) {
  if (d.writing < 0) return;
  d.cur.store(d.writing);
  d.writing = -1;
}

// Withdraw (a mod turned off): nothing is drawn from now on
static void drawlist_clear(DrawList& d) {
  d.cur.store(-1);
  d.writing = -1;
}

// Reader (the draw path, any worker): the published buffer, or null; pair with drawlist_read_end
static const DrawBuf* drawlist_read_begin(DrawList& d) {
  for (int tries = 0; tries < 16; tries++) {
    int i = d.cur.load();
    if (i < 0 || !d.buf[i]) return nullptr;
    DrawBuf* b = d.buf[i];
    b->readers.fetch_add(1);
    if (d.cur.load() == i) return b;
    b->readers.fetch_sub(1);
  }
  return nullptr;   // (the writer kept publishing under us: skip this draw)
}
static void drawlist_read_end(const DrawBuf* b) {
  if (b) const_cast<DrawBuf*>(b)->readers.fetch_sub(1);
}

}  // namespace bh
