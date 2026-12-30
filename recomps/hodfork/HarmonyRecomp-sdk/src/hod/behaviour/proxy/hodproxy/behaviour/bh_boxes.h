// bh_boxes.h: the enemy hurt-box table (Familiars G3 hod.enemy_boxes and G11 the strike's `target`; plan
// FAMILIARS_BEHAVIOUR_PLAN.md §2). Plain data, no guest memory: features.h fills it from 823C4C40 inside the collision
// lock (the shape's bounds read there, gc::shape_bounds) and reads it for the queries and the strike's prepare; the
// tests drive it directly. One record per enemy body part: a registration whose handle and part match a record whose
// centre lies within 8 px updates that record (the compiled familiars.h cache's rule), else it takes a stale record of
// that enemy or a new one. `part` is a small number for the registration's call site and record flags, the same from
// frame to frame for one body part (from 1). The lock is a leaf lock: nothing calls the game or a script while holding it.
//
// No count of boxes (T-recomp-fork-nolimit-script-tables, OPENHOD_LIMITS.md 6.2): before, 512 records, each
// registration walked all of them and took the oldest when none was free, so past 512 boxes fresh ones were
// overwritten. Now the records sit in one array that grows (when it is full the stale ones, not registered for 100 ms,
// are dropped first, so it follows the boxes of the last 100 ms), each record linked to the next of its enemy, and a
// bh::LiveMap by handle finds an enemy's first record: a registration walks only its enemy's records. The enemy sizes
// below (OpenHoD) are a LiveMap by handle too. Real bound: memory. The part numbers have no count of their own either
// (T-recomp-fork-nolimit-box-parts; before: 255, a later pair got 0): an array that grows, found through a hash of the
// pair; the number's 16 bits (the box, the API) end them at 65,535, a pair past that gets 0.
#pragma once
#include <windows.h>
#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include "bh_livemap.h"

namespace bhbox {

struct Bounds {
  int kind = 0;   // 1 rect, 2 circle, 3 quad (0: none)
  float x0 = 0, y0 = 0, x1 = 0, y1 = 0;   // the shape's bounds (world)
  float cx = 0, cy = 0;                   // its centre (rect middle, circle centre, the quad's vertex average)
};
struct Box {
  uint32_t handle;   // the enemy's game handle (the registration's owner when that is an enemy, else its source)
  Bounds bd;
  bool guard;        // the record's guard bit (0x10: it guards, no damage)
  uint16_t part;
  uint64_t seen;     // GetTickCount64 at its last registration (0: free)
};
constexpr uint32_t kParts = 0xFFFF;   // (Box::part's width)
constexpr uint64_t kFreshMs = 100;   // (a box not registered again within 100 ms is gone)
constexpr float kSameBox = 8;
constexpr uint32_t kFirstRows = 512;   // (the first array: the old fixed size)

struct BoxRow {
  Box b;
  uint32_t next;   // the index + 1 of the same enemy's next record (0: none)
};
struct BoxHead {
  uint32_t handle;   // (never 0)
  uint32_t first;    // the index + 1 of its first record
};
// (all under g_lk: shared to read, exclusive to change; a compaction moves records, so no index or pointer is kept past it)
static BoxRow* g_row;
static uint32_t g_nrow, g_caprow;
static bh::LiveMap<BoxHead, &BoxHead::handle> g_head;
struct PartRow {
  uint32_t caller, flags;
  uint32_t next;   // the part number of the next pair with the same hash (0: none)
};
struct PartHead {
  uint32_t hash;    // the pair's hash (never 0)
  uint32_t first;   // the part number of its first pair
};
static PartRow* g_part;   // part i + 1 (kept for the session: a number never changes)
static uint32_t g_nparts, g_capparts;
static bh::LiveMap<PartHead, &PartHead::hash> g_part_head;
static SRWLOCK g_lk = SRWLOCK_INIT;

static bool bounds_ok(const Bounds& b) {
  return b.kind >= 1 && b.kind <= 3 && std::isfinite(b.x0) && std::isfinite(b.y0) && std::isfinite(b.x1) &&
         std::isfinite(b.y1) && std::isfinite(b.cx) && std::isfinite(b.cy) && b.x0 <= b.x1 && b.y0 <= b.y1;
}
static bool fresh(const Box& s, uint64_t now) { return s.seen && s.seen + kFreshMs >= now; }
// (the lock held exclusively)
static uint32_t part_hash(uint32_t caller, uint32_t flags) {
  uint32_t h = (uint32_t)((((uint64_t)caller << 32 | flags) * 0x9E3779B97F4A7C15ull) >> 32);
  return h ? h : 1;
}
static uint16_t part_locked(uint32_t caller, uint32_t flags) {
  const uint32_t hash = part_hash(caller, flags);
  if (const PartHead* h = g_part_head.find(hash))
    for (uint32_t i = h->first; i; i = g_part[i - 1].next)
      if (g_part[i - 1].caller == caller && g_part[i - 1].flags == flags) return (uint16_t)i;
  if (g_nparts >= kParts) return 0;
  if (g_nparts == g_capparts) {
    const uint32_t want = g_capparts ? g_capparts * 2 : 256;
    PartRow* n = static_cast<PartRow*>(realloc(g_part, (size_t)want * sizeof(PartRow)));
    if (!n) return 0;   // (no memory: no number this time)
    g_part = n, g_capparts = want;
  }
  PartHead* h = g_part_head.put(hash, [](const PartHead&) { return true; });
  if (!h) return 0;
  g_part[g_nparts] = {caller, flags, h->first};
  h->first = ++g_nparts;
  return (uint16_t)g_nparts;
}
// (exclusive) links record i in front of its enemy's records; false when there is no memory for the enemy's head
static bool link_locked(uint32_t i) {
  BoxHead* h = g_head.put(g_row[i].b.handle, [](const BoxHead&) { return true; });
  if (!h) return false;
  g_row[i].next = h->first, h->first = i + 1;
  return true;
}
// (exclusive) the array is full: drop the stale records (keeping the others' order), then double it when more than
// half is still fresh. False when there is no room and no memory
static bool room_locked(uint64_t now) {
  uint32_t k = 0;
  for (uint32_t i = 0; i < g_nrow; i++)
    if (fresh(g_row[i].b, now)) g_row[k++] = g_row[i];
  g_nrow = k;
  g_head.clear();
  for (uint32_t i = 0; i < g_nrow; i++)
    if (!link_locked(i)) g_row[i].b.seen = 0, g_row[i].next = 0;   // (no memory: dropped at the next compaction)
  if (g_caprow && (uint64_t)g_nrow * 2 <= g_caprow) return true;
  if (g_caprow >= 0x40000000u) return g_nrow < g_caprow;
  uint32_t want = g_caprow ? g_caprow * 2 : kFirstRows;
  BoxRow* n = static_cast<BoxRow*>(realloc(g_row, (size_t)want * sizeof(BoxRow)));
  if (!n) return g_nrow < g_caprow;   // (keeps the old array)
  g_row = n, g_caprow = want;
  return true;
}
// One hurt registration (the collision lock's thread; any game thread)
static void record(uint32_t handle, uint32_t caller, uint32_t flags, const Bounds& bd, uint64_t now) {
  if (!handle || !bounds_ok(bd) || !now) return;
  AcquireSRWLockExclusive(&g_lk);
  uint16_t part = part_locked(caller, flags);
  BoxRow *same = nullptr, *stale = nullptr;
  float closest = kSameBox * kSameBox;
  if (const BoxHead* h = g_head.find(handle))
    for (uint32_t i = h->first; i; i = g_row[i - 1].next) {
      BoxRow& r = g_row[i - 1];
      const Box& s = r.b;
      if (s.seen && s.part == part) {
        float dx = s.bd.cx - bd.cx, dy = s.bd.cy - bd.cy, d = dx * dx + dy * dy;
        if (d <= closest) closest = d, same = &r;
      }
      if (!fresh(s, now) && (!stale || s.seen < stale->b.seen)) stale = &r;   // (its own stale record, the oldest)
    }
  BoxRow* slot = same ? same : stale;
  if (!slot && (g_nrow < g_caprow || room_locked(now))) {
    slot = &g_row[g_nrow];
    *slot = BoxRow{};
    slot->b.handle = handle;
    if (link_locked(g_nrow)) g_nrow++;
    else slot = nullptr;   // (no memory for its head: this registration is not kept)
  }
  if (slot) slot->b = Box{handle, bd, (flags & 0x10) != 0, part, now};
  ReleaseSRWLockExclusive(&g_lk);
}
// hod.enemy_boxes: the fresh boxes that meet [x - hw, x + hw] x [y - hh, y + hh] (or, only != 0, every fresh box of
// that handle), nearest the point first (equal distances in the table's order); alive(handle) leaves dead enemies out
// (called under the leaf lock: plain reads only). Returns the count written (≤ max). Up to 64: kept sorted as found on a
// small stack, no copy of the table. More: every box that meets it in memory of its own, then sorted
template <class Alive>
static int query(float x, float y, float hw, float hh, uint32_t only, uint64_t now, Box* out, int max, Alive alive) {
  if (max <= 0) return 0;
  constexpr int kFew = 64;
  float dk[kFew];
  uint32_t ik[kFew];
  struct Near {
    float d;
    uint32_t i;
  };
  Near* all = nullptr;
  int k = 0;
  auto take = [&](uint32_t i) {
    const Box& s = g_row[i].b;
    if (!fresh(s, now)) return;
    if (!only && (s.bd.x1 < x - hw || s.bd.x0 > x + hw || s.bd.y1 < y - hh || s.bd.y0 > y + hh)) return;
    if (!alive(s.handle)) return;
    float dx = (std::max)({s.bd.x0 - x, 0.0f, x - s.bd.x1}), dy = (std::max)({s.bd.y0 - y, 0.0f, y - s.bd.y1});
    float d = dx * dx + dy * dy;
    if (all) return void(all[k++] = {d, i});
    int p = k;
    while (p > 0 && (dk[p - 1] > d || (dk[p - 1] == d && ik[p - 1] > i))) p--;
    if (p >= max) return;
    for (int j = (k < max ? k : max - 1); j > p; j--) dk[j] = dk[j - 1], ik[j] = ik[j - 1], out[j] = out[j - 1];
    dk[p] = d, ik[p] = i, out[p] = s;
    if (k < max) k++;
  };
  AcquireSRWLockShared(&g_lk);
  if (max > kFew && g_nrow) {
    all = static_cast<Near*>(malloc(sizeof(Near) * (size_t)g_nrow));
    if (!all) max = kFew;   // (no memory: the nearest 64)
  }
  if (only) {
    if (const BoxHead* h = g_head.find(only))
      for (uint32_t i = h->first; i; i = g_row[i - 1].next) take(i - 1);
  } else {
    for (uint32_t i = 0; i < g_nrow; i++) take(i);
  }
  if (all) {
    std::sort(all, all + k, [](const Near& a, const Near& b) { return a.d != b.d ? a.d < b.d : a.i < b.i; });
    k = (std::min)(k, max);
    for (int j = 0; j < k; j++) out[j] = g_row[all[j].i].b;
  }
  ReleaseSRWLockShared(&g_lk);
  free(all);
  return k;
}
// The strike's prepare (G11, the compiled thunk_prepare's contact target): handle's nearest fresh box that meets the
// point (x, y) grown by hw, hh, its top clipped at min_y (a box wholly above min_y is skipped); a guarding box only
// when the enemy has no fresh box that does not guard. Found: the aim point (a rect: the point clamped into the box,
// 8 px in from its edges where it is wide enough; a circle or quad: its centre, y clamped into the clipped box).
// The caller checks the enemy is alive
static bool aim(uint32_t handle, float x, float y, float hw, float hh, float min_y, uint64_t now, float* ax, float* ay) {
  if (!handle || !std::isfinite(x) || !std::isfinite(y)) return false;
  bool found = false, open = false;
  Bounds best;
  float nearest = INFINITY;
  uint32_t best_i = 0;
  AcquireSRWLockShared(&g_lk);
  if (const BoxHead* h = g_head.find(handle)) {
    for (uint32_t i = h->first; i; i = g_row[i - 1].next)
      if (fresh(g_row[i - 1].b, now) && !g_row[i - 1].b.guard) open = true;
    for (uint32_t i = h->first; i; i = g_row[i - 1].next) {
      const Box& s = g_row[i - 1].b;
      if (!fresh(s, now) || (open && s.guard)) continue;
      Bounds b = s.bd;
      b.y0 = (std::max)(b.y0, min_y);
      if (b.y0 > b.y1) continue;
      if (x < b.x0 - hw || x > b.x1 + hw || y < b.y0 - hh || y > b.y1 + hh) continue;
      float dx = (std::max)({b.x0 - x, 0.0f, x - b.x1}), dy = (std::max)({b.y0 - y, 0.0f, y - b.y1}), d = dx * dx + dy * dy;
      if (d < nearest || (d == nearest && i < best_i)) nearest = d, best = b, best_i = i, found = true;   // (ties: table order)
    }
  }
  ReleaseSRWLockShared(&g_lk);
  if (!found) return false;
  if (best.kind != 1) {
    *ax = best.cx, *ay = std::clamp(best.cy, best.y0, best.y1);
    return true;
  }
  float mx = (std::min)(8.0f, (best.x1 - best.x0) * .5f), my = (std::min)(8.0f, (best.y1 - best.y0) * .5f);
  *ax = std::clamp(x, best.x0 + mx, best.x1 - mx), *ay = std::clamp(y, best.y0 + my, best.y1 - my);
  return true;
}

#ifdef HOD_FORK_HOST
// ---- hod.enemy_info's size (OpenHoD; docs/research/OPENHOD_ENEMY_GRAB.md §2.1): per enemy, the rectangle around its
// shapes of one frame without the guarding ones, from its position when they were registered, and the widths and heights
// of its last kSizeFrames frames with a shape. Not the table above: its boxes stay 100 ms, so a fast enemy has several.
// A frame: from one frame_mark (the stage task's update) to the next, counted at its first registration by anybody, so
// the numbers stand still while the stage's objects do (the pause).
// No count of enemies: a bh::LiveMap by handle (before: 512 rows, the one seen longest ago made room for the 513th, its
// size lost while it lived). When the map grows, the rows of enemies whose object is gone (record_size's `alive`) are
// dropped; a row's enemy keeps its size as long as its object lives.
struct Rect {
  float l = 0, t = 0, r = 0, b = 0;
};
struct Size {
  bool has_size = false, has_box = false;
  float w = 0, h = 0;   // the middle values
  Rect box;             // now, from its position
};
constexpr int kSizeFrames = 60;
constexpr uint32_t kBoxFrames = 2;   // (a rectangle older than this is not its body now)
struct SizeRow {
  uint32_t handle;   // (never 0; all zero: free)
  uint32_t frame;    // of the rectangle
  Rect now;
  uint8_t n, at;     // frames kept, the current one's place
  float w[kSizeFrames], h[kSizeFrames];
};
static bh::LiveMap<SizeRow, &SizeRow::handle> g_size;   // (under g_lk)
static std::atomic<uint32_t> g_frame{1};
static std::atomic<bool> g_frame_due{false};

static void frame_mark() { g_frame_due.store(true, std::memory_order_relaxed); }
// Any shape's registration (before record_size)
static void frame_seen() {
  if (g_frame_due.load(std::memory_order_relaxed) && g_frame_due.exchange(false)) g_frame.fetch_add(1);
}
// A new stage: the old handles mean nothing
static void sizes_clear() {
  AcquireSRWLockExclusive(&g_lk);
  g_size.clear();
  ReleaseSRWLockExclusive(&g_lk);
}
// One hurt registration of the enemy standing at x, y (called where record is). alive(handle): its object still
// lives (called under the leaf lock, only when the map grows: plain reads only)
template <class Alive>
static void record_size(uint32_t handle, uint32_t flags, const Bounds& bd, float x, float y, Alive alive) {
  if (!handle || (flags & 0x10) || !bounds_ok(bd) || !std::isfinite(x) || !std::isfinite(y)) return;
  const Rect r{bd.x0 - x, bd.y0 - y, bd.x1 - x, bd.y1 - y};
  const uint32_t f = g_frame.load();
  AcquireSRWLockExclusive(&g_lk);
  bool made = false;
  SizeRow* row = g_size.put(handle, [&](const SizeRow& s) { return alive(s.handle); }, &made);
  if (!row) {   // (no memory for a bigger map: this registration is not kept)
  } else if (made) {
    row->frame = f, row->now = r, row->n = 1, row->at = 0;
  } else if (row->frame != f) {
    row->frame = f, row->now = r;
    row->at = (uint8_t)((row->at + 1) % kSizeFrames);
    if (row->n < kSizeFrames) row->n++;
  } else {
    Rect& u = row->now;
    u.l = (std::min)(u.l, r.l), u.t = (std::min)(u.t, r.t), u.r = (std::max)(u.r, r.r), u.b = (std::max)(u.b, r.b);
  }
  if (row) row->w[row->at] = row->now.r - row->now.l, row->h[row->at] = row->now.b - row->now.t;
  ReleaseSRWLockExclusive(&g_lk);
}
// (every row kept: the tests)
static void record_size(uint32_t handle, uint32_t flags, const Bounds& bd, float x, float y) {
  record_size(handle, flags, bd, x, y, [](uint32_t) { return true; });
}
static Size size_of(uint32_t handle) {
  Size out;
  float w[kSizeFrames], h[kSizeFrames];
  int n = 0;
  if (!handle) return out;
  AcquireSRWLockShared(&g_lk);
  if (const SizeRow* s = g_size.find(handle)) {
    n = s->n;
    std::copy(s->w, s->w + n, w), std::copy(s->h, s->h + n, h);
    out.has_box = g_frame.load() - s->frame <= kBoxFrames;
    if (out.has_box) out.box = s->now;
  }
  ReleaseSRWLockShared(&g_lk);
  if (!n) return out;
  std::nth_element(w, w + n / 2, w + n), std::nth_element(h, h + n / 2, h + n);
  out.has_size = true, out.w = w[n / 2], out.h = h[n / 2];
  return out;
}
#endif

}  // namespace bhbox
