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
#include "bh_grow.h"

namespace bh {

#ifdef HOD_FORK_HOST   // (OpenHoD: as many as the script budget pays for; the buffers grow)
static const uint32_t kMaxDraws = INT32_MAX, kMaxQuadVerts = INT32_MAX;
#else
static const uint32_t kMaxDraws = 512, kMaxQuadVerts = 2048;   // per frame per (mod, owner), spec §5.11
#endif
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
  DrawCmd* cmd;             // [cmd_cap], [vert_cap]: they grow (and move) in the buffer being written, which no reader holds;
  QuadVert* vert;           //  kept for the mod's life (drawbuf_free)
  int cmd_cap, vert_cap;
};

struct DrawList {
  DrawBuf* buf[3];          // allocated on the first draw of this (mod, owner)
  std::atomic<int> cur;     // published buffer, -1 none
  int writing;              // buffer being filled, -1 none (writer only)
  uint32_t dropped;         // frames dropped for want of a free buffer
  std::atomic<uint32_t> room;   // pictures (drawbuf_pictures) a frame may queue: kAnyRoom, or what the last draw pass got out before the game's
                            //  memory ran low (drawlist_low); it grows again with each frame (drawlist_publish)
};

// The pictures b holds: a sprite is one, a quads command one for each quad and one for itself (the draw pass counts the same)
static uint32_t drawbuf_pictures(const DrawBuf* b) {
  uint64_t n = (uint64_t)b->ncmd + b->nvert / 4;
  return n < UINT32_MAX - 1 ? (uint32_t)n : UINT32_MAX - 1;
}
static uint32_t drawcmd_pictures(const DrawCmd& c) { return c.kind == 1 ? 1 + c.quad_count / 4 : 1; }

static const uint32_t kAnyRoom = UINT32_MAX;
// (the mod's line in the log, bh_mod.h mod_limit)
static const char* const kDrawsLow = "draws: the game's memory is nearly full: the later draws of a frame are left out";
static void drawlist_init(DrawList& d) {
  d.buf[0] = d.buf[1] = d.buf[2] = nullptr;
  d.cur.store(-1);
  d.writing = -1;
  d.dropped = 0;
  d.room.store(kAnyRoom);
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

static void drawbuf_free(DrawBuf* b) {   // (the mod's close: no reader left)
  if (!b) return;
  free(b->cmd), free(b->vert);
  HeapFree(GetProcessHeap(), 0, b);
}

static bool drawlist_add(DrawBuf* b, const DrawCmd& c) {
  if (!b || b->ncmd >= kMaxDraws || !array_room(b->cmd, b->cmd_cap, (int)b->ncmd + 1)) return false;
  b->cmd[b->ncmd++] = c;
  return true;
}
static bool drawlist_add_quads(DrawBuf* b, DrawCmd c, const QuadVert* v, uint32_t n) {
  if (!b || b->ncmd >= kMaxDraws || n > kMaxQuadVerts - b->nvert || !array_room(b->cmd, b->cmd_cap, (int)b->ncmd + 1) ||
      !array_room(b->vert, b->vert_cap, (int)(b->nvert + n)))
    return false;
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
  uint32_t room = d.room.load(std::memory_order_relaxed);
  if (room != kAnyRoom) {   // (a frame that stayed below it: free again; one that filled it: a little more next time)
    uint64_t more = drawbuf_pictures(d.buf[d.writing]) < room ? kAnyRoom : (uint64_t)room + room / 4 + 64;
    d.room.compare_exchange_strong(room, more < kAnyRoom ? (uint32_t)more : kAnyRoom);   // (a reader's newer word stays)
  }
  d.cur.store(d.writing);
  d.writing = -1;
}

// Withdraw (a mod turned off): nothing is drawn from now on
static void drawlist_clear(DrawList& d) {
  d.cur.store(-1);
  d.writing = -1;
  d.room.store(kAnyRoom);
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
// Reader: the game's memory ran low after `drawn` pictures of this list; the next frames queue no more than that at first
static void drawlist_low(DrawList& d, uint32_t drawn) { d.room.store(drawn); }
static void drawlist_read_end(const DrawBuf* b) {
  if (b) const_cast<DrawBuf*>(b)->readers.fetch_sub(1);
}

}  // namespace bh
