// bh_colview.h: the debug view's capture of the game's collision requests (HITBOX_OVERLAY_DESIGN.md §2; read by
// hod.collision_boxes, bh_debugview.h). Plain data, no guest memory: the proxy's hook rows (colview.h) append one record
// per shape registration (823C4C40) and per collision query (823C5098) inside the collision lock, the Lua call copies
// the last complete frame out. Two buffers flip on the engine's frame number: a record of a newer frame makes the
// current buffer the previous one and starts afresh, so a reader always sees one whole frame. Nothing is copied unless
// a script asked within kArmMs (armed()). The lock is a leaf lock: nothing calls the game or a script while holding
// it. The tests drive it directly (work/behaviour_dev/test_bh_colview.cpp).
#pragma once
#include <windows.h>
#include <atomic>
#include <cmath>
#include <cstdint>
#include <cstring>

namespace bhcv {

struct Rec {
  uint8_t kind;      // 1 rect, 2 circle, 3 quad
  uint8_t query;     // 1: an attacker's query (823C5098's request), 0: a registration (823C4C40)
  uint8_t list;      // the request's byte (+8: the registration's list index)
  uint8_t owner;     // 1 player, 2 enemy, 0 other (the owner's game object +8 bits 0x2 / 0x4)
  uint32_t flags;    // the request's flags word (+4)
  uint32_t shape;    // the shape's guest address (one shape seen twice in a frame is kept once)
  float v[8];        // rect x0 y0 x1 y1; circle cx cy r; quad four vertices (x, y) in order
  float bx0, by0, bx1, by1;   // the bounds
  // (hod.hurtbox's touch boxes, bh_hurtbox.h) the request's source (+16, 823C4C40's r6) and owner (+20, r7) handles;
  // the source's hit class (bh_events.h hit_class 0-7, kClsStrike a mod's strike collider); the attacker behind it
  // (the owner's object when that is a player or an enemy, else the source's; a strike's owner player; 0 none) and
  // its kind (1 player, 2 enemy)
  uint32_t src, own, who;
  uint8_t cls, who_kind, pad[2];
};
constexpr uint8_t kClsStrike = 8;
constexpr int kRecs = 1024;
constexpr uint64_t kArmMs = 500;
constexpr float kMaxCoord = 1e7f;

struct Buf {
  uint32_t frame;
  int n;
  Rec r[kRecs];
};
static Buf g_buf[2];
static int g_cur;   // (the lock held) the buffer being filled; 1 - g_cur the last complete frame
static SRWLOCK g_lk = SRWLOCK_INIT;
static std::atomic<uint64_t> g_asked{0};   // GetTickCount64 of the last read (0: never)

static inline bool armed(uint64_t now) {
  uint64_t a = g_asked.load(std::memory_order_relaxed);
  return a && now - a < kArmMs;
}
static inline void ask(uint64_t now) { g_asked.store(now ? now : 1, std::memory_order_relaxed); }

static bool rec_ok(const Rec& r) {
  if (r.kind < 1 || r.kind > 3) return false;
  for (float f : r.v)   // (finite and within 1e7: what hod.draw_quads takes)
    if (!std::isfinite(f) || std::fabs(f) > kMaxCoord) return false;
  return std::fabs(r.bx0) <= kMaxCoord && std::fabs(r.by0) <= kMaxCoord && std::fabs(r.bx1) <= kMaxCoord &&
         std::fabs(r.by1) <= kMaxCoord && r.bx0 <= r.bx1 && r.by0 <= r.by1;
}

// One record of frame `frame` (any game thread). false: not kept (bad values, the buffer full, an older frame)
static bool record(uint32_t frame, const Rec& r) {
  if (!rec_ok(r)) return false;
  bool kept = false;
  AcquireSRWLockExclusive(&g_lk);
  Buf* cur = &g_buf[g_cur];
  if (cur->frame != frame && (int32_t)(frame - cur->frame) > 0) {   // (a newer frame: flip)
    g_cur ^= 1;
    cur = &g_buf[g_cur];
    cur->frame = frame, cur->n = 0;
    if ((int32_t)(frame - g_buf[g_cur ^ 1].frame) > 1) g_buf[g_cur ^ 1].n = 0;   // (frames skipped: nothing complete)
  }
  if (cur->frame == frame) {
    int dup = -1;
    for (int i = 0; i < cur->n && dup < 0; i++)
      if (cur->r[i].shape == r.shape && r.shape && cur->r[i].query == r.query) dup = i;
    if (dup >= 0) {
      cur->r[dup] = r;   // (the shape moved within the frame: its last place)
      kept = true;
    } else if (cur->n < kRecs) {
      cur->r[cur->n++] = r;
      kept = true;
    }
  }
  ReleaseSRWLockExclusive(&g_lk);
  return kept;
}

// The last complete frame's records (frame `now_frame` - 1 or the newest older one within 2 frames), at most max
static int take(uint32_t now_frame, Rec* out, int max) {
  int n = 0;
  AcquireSRWLockShared(&g_lk);
  const Buf* cur = &g_buf[g_cur];
  const Buf* prev = &g_buf[g_cur ^ 1];
  // (the buffer being filled is the reader's own frame when the game registered before the script ran; the one before
  //  it is whole. A buffer older than 2 frames is stale: the game stopped registering, a menu or a load.)
  const Buf* src = cur->frame != now_frame ? cur : prev;
  if ((uint32_t)(now_frame - src->frame) <= 2) {
    n = src->n < max ? src->n : max;
    memcpy(out, src->r, sizeof(Rec) * (size_t)n);
  }
  ReleaseSRWLockShared(&g_lk);
  return n;
}

static void reset() {
  AcquireSRWLockExclusive(&g_lk);
  g_buf[0].n = g_buf[1].n = 0, g_buf[0].frame = g_buf[1].frame = 0, g_cur = 0;
  ReleaseSRWLockExclusive(&g_lk);
  g_asked.store(0);
}

}  // namespace bhcv
