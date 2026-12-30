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
#include <cstdlib>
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
constexpr int kRecs = 1024;   // (the older proxy: a frame's records at most; OpenHoD: the first room, it grows)
#ifdef HOD_FORK_HOST
constexpr int kMostRecs = INT32_MAX / 2;
#else
constexpr int kMostRecs = kRecs;
#endif
constexpr uint64_t kArmMs = 500;
constexpr float kMaxCoord = 1e7f;

struct Buf {
  uint32_t frame;
  int n, cap;
  Rec* r;         // [cap]
  int32_t* at;    // [2 * cap], a power of two: which record a shape has (its place + 1; 0 none), by dup_home and linear probes
};
static uint32_t dup_home(const Rec& r, int cap) {
  return (uint32_t)(((uint64_t)(r.shape ^ r.query) * 0x9E3779B97F4A7C15ull) >> 32) & (uint32_t)(2 * cap - 1);
}
// (the lock held) b's place in `at` for r: of the record with its shape, else the free one it takes
static int32_t* dup_slot(Buf& b, const Rec& r) {
  for (uint32_t i = dup_home(r, b.cap);; i = (i + 1) & (uint32_t)(2 * b.cap - 1)) {
    const int k = b.at[i];
    if (!k || (b.r[k - 1].shape == r.shape && b.r[k - 1].query == r.query)) return &b.at[i];
  }
}
static bool buf_grow(Buf& b) {   // (false: at its most, or no memory: b as it was)
  const int cap = b.cap ? b.cap * 2 : kRecs;
  if (b.cap >= kMostRecs) return false;
  Buf g = b;
  g.cap = cap;
  g.r = static_cast<Rec*>(malloc(sizeof(Rec) * (size_t)cap));
  g.at = static_cast<int32_t*>(calloc(2 * (size_t)cap, sizeof(int32_t)));
  if (!g.r || !g.at) return free(g.r), free(g.at), false;
  if (b.n) memcpy(static_cast<void*>(g.r), b.r, sizeof(Rec) * (size_t)b.n);
  for (int i = 0; i < g.n; i++)
    if (g.r[i].shape) *dup_slot(g, g.r[i]) = i + 1;
  free(b.r), free(b.at);
  b = g;
  return true;
}
static void buf_empty(Buf& b) {
  if (b.n) memset(b.at, 0, sizeof(int32_t) * 2 * (size_t)b.cap);
  b.n = 0;
}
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
    buf_empty(*cur), cur->frame = frame;
    if ((int32_t)(frame - g_buf[g_cur ^ 1].frame) > 1) buf_empty(g_buf[g_cur ^ 1]);   // (frames skipped: nothing complete)
  }
  if (cur->frame == frame) {
    int32_t* at = r.shape && cur->cap ? dup_slot(*cur, r) : nullptr;
    if (at && *at) {
      cur->r[*at - 1] = r;   // (the shape moved within the frame: its last place)
      kept = true;
    } else if (cur->n < cur->cap || buf_grow(*cur)) {
      if (r.shape) *dup_slot(*cur, r) = cur->n + 1;
      cur->r[cur->n++] = r;
      kept = true;
    }
  }
  ReleaseSRWLockExclusive(&g_lk);
  return kept;
}

// The last complete frame's records (frame `now_frame` - 1 or the newest older one within 2 frames), at most max
static const Buf* complete(uint32_t now_frame) {   // (the lock held; null: nothing complete)
  const Buf* cur = &g_buf[g_cur];
  const Buf* prev = &g_buf[g_cur ^ 1];
  // (the buffer being filled is the reader's own frame when the game registered before the script ran; the one before
  //  it is whole. A buffer older than 2 frames is stale: the game stopped registering, a menu or a load.)
  const Buf* src = cur->frame != now_frame ? cur : prev;
  return (uint32_t)(now_frame - src->frame) <= 2 ? src : nullptr;
}
static int take(uint32_t now_frame, Rec* out, int max) {
  int n = 0;
  AcquireSRWLockShared(&g_lk);
  if (const Buf* src = complete(now_frame); src && src->n) {
    n = src->n < max ? src->n : max;
    memcpy(static_cast<void*>(out), src->r, sizeof(Rec) * (size_t)n);
  }
  ReleaseSRWLockShared(&g_lk);
  return n;
}
static int count(uint32_t now_frame) {   // (how many take would give)
  AcquireSRWLockShared(&g_lk);
  const Buf* src = complete(now_frame);
  const int n = src ? src->n : 0;
  ReleaseSRWLockShared(&g_lk);
  return n;
}

static void reset() {
  AcquireSRWLockExclusive(&g_lk);
  buf_empty(g_buf[0]), buf_empty(g_buf[1]), g_buf[0].frame = g_buf[1].frame = 0, g_cur = 0;
  ReleaseSRWLockExclusive(&g_lk);
  g_asked.store(0);
}

}  // namespace bhcv
