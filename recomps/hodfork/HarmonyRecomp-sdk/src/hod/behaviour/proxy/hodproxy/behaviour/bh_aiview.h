// bh_aiview.h: the debug view's capture of what the proxy's own enemy code decided about the room (the AI view overlay,
// docs/research/AI_VIEW_OVERLAY_DESIGN.md §2; read by hod.ai_view, bh_debugview.h). Plain data, no guest memory: the
// proxy's writers (hodproxy.cpp RoomScope: boss copies' rooms and the stock values mapped into them; bcx_ai_view: the
// AI engine's senses, hodexe::Services::view) append one record
// per enemy per frame, the Lua call copies the last complete frame out. Two buffers flip on the engine's frame number,
// as bh_colview.h's; a second record of one enemy in a frame replaces the first (its last call's values). Nothing is
// recorded unless a script asked within kArmMs (armed()). The lock is a leaf lock: nothing calls the game or a script
// while holding it. Generic: it holds labelled shapes, it knows nothing of what a script draws.
#pragma once
#include <windows.h>
#include <atomic>
#include <cmath>
#include <cstdint>
#include <cstring>

namespace bhav {

constexpr int kShapes = 16;   // shapes per enemy
constexpr int kRecs = 64;     // enemies per frame
constexpr uint64_t kArmMs = 500;
constexpr float kMaxCoord = 1e7f;

struct Shape {
  char label[12];   // (NUL-terminated, cut to 11)
  uint8_t kind;     // 1 rect (x0, y0)-(x1, y1), 2 point (x0, y0), 3 line (x0, y0)-(x1, y1)
  float v[4];
};
struct Rec {
  uint32_t obj;       // the enemy's guest object (one record per object a frame)
  uint32_t handle;    // its game handle (object +kHandle), 0 unknown
  char who[32];       // what wrote it (a class name: "Menace", "Gergoth" ...)
  float x, y;         // its position when recorded
  uint8_t has_room, has_stock, n;
  uint8_t src;        // who wrote it: 0 the room code (RoomScope, boss copies), 1 the AI engine's senses
  float room[4];      // the room its values come from (x0, y0, x1, y1)
  float stock[4];     // boss copies: the stock room those values were made for
  Shape s[kShapes];
};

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

static inline bool fin(float f) { return std::isfinite(f) && std::fabs(f) <= kMaxCoord; }
// Adds a shape to r (false: full, or a value not finite / past 1e7: left out)
static inline bool add(Rec& r, const char* label, uint8_t kind, float x0, float y0, float x1 = 0, float y1 = 0) {
  if (r.n >= kShapes || kind < 1 || kind > 3 || !fin(x0) || !fin(y0) || !fin(x1) || !fin(y1)) return false;
  Shape& s = r.s[r.n++];
  memset(s.label, 0, sizeof s.label);
  if (label) strncpy(s.label, label, sizeof s.label - 1);
  s.kind = kind;
  s.v[0] = x0, s.v[1] = y0, s.v[2] = kind == 2 ? x0 : x1, s.v[3] = kind == 2 ? y0 : y1;
  return true;
}
static bool rec_ok(const Rec& r) {
  if (!r.obj || !fin(r.x) || !fin(r.y) || r.n > kShapes) return false;
  for (int i = 0; i < 4; i++)
    if ((r.has_room && !fin(r.room[i])) || (r.has_stock && !fin(r.stock[i]))) return false;
  return true;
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
      if (cur->r[i].obj == r.obj) dup = i;
    if (dup >= 0) {
      cur->r[dup] = r;   // (its later call this frame: that call's values)
      kept = true;
    } else if (cur->n < kRecs) {
      cur->r[cur->n++] = r;
      kept = true;
    }
  }
  ReleaseSRWLockExclusive(&g_lk);
  return kept;
}

// The last complete frame's records (as bh_colview.h's take: the reader's own frame's buffer is skipped)
static int take(uint32_t now_frame, Rec* out, int max) {
  int n = 0;
  AcquireSRWLockShared(&g_lk);
  const Buf* cur = &g_buf[g_cur];
  const Buf* prev = &g_buf[g_cur ^ 1];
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

}  // namespace bhav
