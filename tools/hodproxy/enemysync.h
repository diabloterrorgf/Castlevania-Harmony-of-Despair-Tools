// enemysync.h: scripted enemies online (BEHAVIOUR_API_SPEC.md "Scripted enemies online", OE-1..OE-7). A declared enemy
// with think "instead" drops the template's think, and with it the stock host/guest split (type 10 / 15), so every
// machine ran its own copy. The host's proxy now sends each such enemy's position on the spawn-event channel (kind 11 /
// sub 1, the carrier of bh_net.h: r4 = net id | 0x8000 when still, r7/r8 = y int16 low/high, f1 = x, r9 = 0, r10 = kRecordTag), and a
// guest's think thunk steers its copy there through the module's velocity (what hod.move writes), after the script's
// think. The script keeps running on every machine (its shots and strikes reach each machine's own player).
// OpenHoD (HOD_FORK_HOST, kWide; T-recomp-fork-net-id-wide, online protocol 12) sends the whole 16-bit net id: r4 = the id,
// r7 / r8 = y bits 0-15 and r10 = kWideTag | 8 when still | y bits 16-18 (y + 2^18, whole pixels); the proxy's record
// stays as above.
// The sender is the enemy's owner (T-api-owner-not-host, spec v0.74): the host on the proxy (no owner table), the R1
// owner on OpenHoD (g_owner_fn below); each other machine steers its copy to the owner's record.
// This file holds the game-free parts (the role, the owner, the tables, packing, the sender's pick, the steering), so
// test_enemysync.cpp can run them offline; features.h does the game reads, writes and calls.
#pragma once
#include <atomic>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <windows.h>

namespace esync {

constexpr uint32_t kRecordTag = 0x0E01;   // r10 (r9 = 0): no mod message (r9 a mod tag), no state record (r9 a mod tag),
                                          // no held record (r10 bit 15), no compiled port (ASCII pairs)
#ifdef HOD_FORK_HOST
constexpr bool kWide = true;
#else
constexpr bool kWide = false;
#endif
constexpr uint32_t kWideTag = 0x0E10;     // OpenHoD's record: r10 0x0E10-0x0E1F (as free as 0x0E01: not 0x0E02-0x0E04 of the
                                          // stream, the wide maps hint and the stone; bit 15 clear, no ASCII pair)
constexpr int kYBias = 1 << 18;           // (its y: -262,144 to 262,143 px; a level is at most 65,520 px)
// The net ids kept: every 16-bit one but 0xFFFF (the game's "never shared"); on the proxy 0-4095, what its record holds
// (one log line for a larger one)
constexpr int kMaxId = kWide ? 0xFFFF : 4096;
// The sender's budget, records a second (T-recomp-fork-net-record-rate): 120, and on top what the noted enemies need:
// 2 for each moving one (two records within kVelPairMs give its speed), one in 2 s for a still one (kStillMs)
constexpr double kPerSecond = 120, kPerMoving = 2, kPerStill = 0.5;
constexpr int kBurst = 4;                 // the budget kept for later: this many, or a twentieth of a second's
// What bounds it is the packet: the player's spawn events go out together in one record (PASH) whose count has 5 bits,
// so 31 (the game sends the count mod 32 and empties the list: the rest is lost). Enemy records fill the list up to
// kRoom and leave the rest to what comes after them (casts, stones, mod messages)
constexpr int kPacket = 31, kRoom = 16;
constexpr uint64_t kMovedMinMs = 100;     // a moving enemy: at most 10 records a second
constexpr uint64_t kStillMs = 2000;       // a still one: one every 2 s
constexpr uint64_t kNewMs = 1000;         // one never sent waits among the still ones this long, then goes before all
constexpr uint64_t kHostLiveMs = 3000;    // the owner sends an enemy its think noted in the last 3 s
constexpr uint64_t kRecordFreshMs = 2500; // the guest follows a record at most 2.5 s old (a still enemy resends at 2 s)
constexpr uint64_t kVelPairMs = 1000;     // two records this close give the host's velocity (a busy stage: ~2 a second each)
constexpr double kMovedPx = 2.0;
constexpr double kSnapPx = 160.0, kSnapMax = 12000.0, kGain = 8.0, kLeadMaxS = 0.25;

// A net id the records keep: 0 is a real one (the manager's counter at +648 is reset to 0 by sub_8224BA98, and the
// spawn sub_8224C478 hands it out to +552 before counting up: a stage's first ordinary enemy gets 0), so only the top
// is cut
static inline bool id_ok(uint32_t id) { return id < (uint32_t)kMaxId; }

enum Role : int { ROLE_OFFLINE = 0, ROLE_HOST = 1, ROLE_GUEST = 2 };
static std::atomic<int> g_role{ROLE_OFFLINE};
static std::atomic<uint64_t> g_role_asked{0};   // (when the role was last asked: every 500 ms)

// OE-1, the game's own host check (the enemy-switch update sub_8238F0A8 at 8238F1D0-8238F1F4): online when
// 8243F6D0() & 0xFF (a session with more than one member; offline and solo give 0, and the game then acts as the
// authority); then me = 82441B00() (the local session member's id, non-zero on every machine in a session) and host
// only when me & 0xFF and 82441F48(me) & 0xFF (the session's answer for that member). Never 82441F48 without both
// guards: it doesn't check the member lookup. ask(fn, arg, &ret) makes one read-only game call (arg in r3; false: the
// call failed); a failed online call counts as offline, a failed member call as a guest (no records sent, none followed
// without a host's)
constexpr uint32_t kFnOnline = 0x8243F6D0, kFnLocalMember = 0x82441B00, kFnMemberIsHost = 0x82441F48;
template <class Ask> static int role_of(Ask&& ask) {
  uint64_t on = 0, me = 0, host = 0;
  if (!ask(kFnOnline, 0, &on) || !(on & 0xFF)) return ROLE_OFFLINE;
  if (!ask(kFnLocalMember, 0, &me) || !(me & 0xFF)) return ROLE_GUEST;
  return ask(kFnMemberIsHost, me, &host) && (host & 0xFF) ? ROLE_HOST : ROLE_GUEST;
}

// Who decides for one enemy (T-api-owner-not-host; spec v0.74 hod.owns; R1_NETSYNC_DESIGN.md §3.1). The proxy has no
// owner table: the host decides for every enemy. OpenHoD sets g_owner_fn at boot (its bh_host.cpp) to its R1 owner
// table: 1 this PC owns net id `id`, 0 another PC does, -1 not known (R1 off this stage or not ready yet: the role
// decides). Called on enemy think threads and the engine's threads: it must not block for long.
using OwnerFn = int (*)(uint32_t id);
static std::atomic<OwnerFn> g_owner_fn{nullptr};
// True when this machine decides for enemy `id` with role `role`: offline (or before the role is known) always; else
// the owner table's answer when it has one, else the host.
static inline bool owns(uint32_t id, int role) {
  if (role == ROLE_OFFLINE) return true;
  if (OwnerFn f = g_owner_fn.load(std::memory_order_acquire)) {
    int r = f(id);
    if (r >= 0) return r != 0;
  }
  return role == ROLE_HOST;
}

// The owner's side (the host on the proxy): one entry per net id, noted by the enemy's think
struct Tx {
  uint32_t gen;        // the stage generation it was noted in (0: never)
  bool listed;         // its id is in g_noted
  float x, y;          // its position at the last note
  float sx, sy;        // the position last sent
  uint64_t noted, sent;
  bool still;          // it didn't move since the note before (the record says so: the guest drops the old velocity)
  bool sstill;         // the last record said still
  uint64_t first;      // its first note in this stage
};
// The other machines' side: the owner's last two records per net id
struct Rx {
  uint32_t gen;
  float x, y, px, py;
  uint64_t t, pt;      // this machine's time of each (pt 0: no earlier record)
  bool still;          // the last record said the host's copy stands still
};
// By net id: the id's own width bounds them (on OpenHoD about 3 MB each, zero pages until an id is used)
static Tx g_tx[kMaxId];
static Rx g_rx[kMaxId];
static SRWLOCK g_lk = SRWLOCK_INIT;
static uint16_t g_noted[kMaxId];          // the ids the sender looks at, each once (under g_lk): appended by note, taken off
static int g_nnoted = 0;                  //  by pick when not noted for kHostLiveMs, forgotten or of another stage
static double g_tokens = kBurst;          // (under g_lk)
static double g_rate = kPerSecond;        // (under g_lk) the budget a second, from the last walk's enemies
static uint64_t g_tokens_at = 0;
static int g_turn = 0;                    // (under g_lk) who had the odd place last: 1 the moving ones

// Packing (OE-3); id_ok(id). The proxy: r4 = id (< 4096) | 0x8000 when still; OpenHoD: r4 = id, the still bit and y's
// top bits in r10 (top of this file). y is rounded to whole pixels and clamped to what its bits hold; x is f32
struct Packed {
  uint32_t r4, r7, r8, r10;
  double f1;
};
static inline Packed pack(uint32_t id, float x, float y, bool still) {
  constexpr int kTop = kWide ? kYBias : 32768;
  double r = std::floor((double)y + 0.5);
  int32_t iy = !(r >= -kTop) ? -kTop : r > kTop - 1 ? kTop - 1 : (int32_t)r;
  if constexpr (kWide) {
    uint32_t u = (uint32_t)(iy + kYBias);
    return {id & 0xFFFF, u & 0xFF, (u >> 8) & 0xFF, kWideTag | (still ? 8u : 0u) | u >> 16, (double)x};
  }
  uint32_t u = (uint32_t)(uint16_t)(int16_t)iy;
  return {(id & 0x0FFF) | (still ? 0x8000u : 0u), u & 0xFF, u >> 8, kRecordTag, (double)x};
}
// Whether r10 (with r9 = 0) marks an enemy record of this build
static inline bool is_record(uint32_t r10) {
  r10 &= 0xFFFF;
  return kWide ? (r10 & 0xFFF0) == kWideTag : r10 == kRecordTag;
}
// False: not a sane record (payloads are untrusted); r10: is_record
static inline bool unpack(uint32_t r4, uint32_t r7, uint32_t r8, uint32_t r10, double f1, uint32_t* id, float* x,
                          float* y, bool* still) {
  r4 &= 0xFFFF;   // (the wire's u16)
  if (!(f1 == f1) || f1 < -1e6 || f1 > 1e6) return false;
  uint32_t u = (r7 & 0xFF) | (r8 & 0xFF) << 8;
  if constexpr (kWide) {
    if (!id_ok(r4)) return false;
    *id = r4;
    *still = (r10 & 8) != 0;
    *y = (float)((int32_t)(u | (r10 & 7) << 16) - kYBias);
  } else {
    if (r4 & 0x7000) return false;
    *id = r4 & 0x0FFF;
    *still = (r4 & 0x8000) != 0;
    *y = (float)(int16_t)(uint16_t)u;
  }
  *x = (float)f1;
  return true;
}

// Owner: an `instead` enemy's think noted it (alive, its mod on)
static inline void note(uint32_t id, uint32_t gen, float x, float y, uint64_t now) {
  if (id >= (uint32_t)kMaxId || !(x == x) || !(y == y)) return;
  AcquireSRWLockExclusive(&g_lk);
  Tx& t = g_tx[id];
  if (!t.listed) g_noted[g_nnoted++] = (uint16_t)id;   // (each id at most once: kMaxId places are enough)
  if (t.gen != gen) t = {gen, true, x, y, x, y, now, 0, true, true, now};   // (new in this stage: never sent)
  t.listed = true;
  t.still = std::fabs(x - t.x) < 0.5f && std::fabs(y - t.y) < 0.5f;
  t.x = x, t.y = y, t.noted = now;
  ReleaseSRWLockExclusive(&g_lk);
}

// A machine that no longer owns `id` (its think steers it now): no more records from here for it, so a handoff never
// leaves two senders (the old owner's last noted position would otherwise go out again within kHostLiveMs)
static inline void forget(uint32_t id) {
  if (id >= (uint32_t)kMaxId) return;
  AcquireSRWLockExclusive(&g_lk);
  g_tx[id].noted = 0;
  ReleaseSRWLockExclusive(&g_lk);
}

// How many enemy records still go into the player's list of `queued` spawn events waiting for the next packet
static inline int room(uint32_t queued) { return queued < (uint32_t)kRoom ? kRoom - (int)queued : 0; }

// Owner: which ids to send now (at most `cap`, room()'s answer): moved ones last sent >= 100 ms ago, and still ones
// unsent for 2 s, each oldest-sent first (the lower id on a tie). One that stopped after a record that gave it a speed
// counts as moved until a record says still, however near that record it stopped (else the others lead its copy on for
// up to 2 s). One never sent goes first among the still ones, also when it walks: a wave of new ones leaves the moved
// ones their half of the places; after kNewMs (hundreds at once) it goes before those too
// (T-recomp-fork-net-enemy-stop-record). When not all fit, each kind has half the places and what the other leaves, an
// odd place goes to them in turn: so neither waits for the other (still ones come due in blocks, and past kRecordFreshMs
// the others stop following). Spends the budget and marks them sent. Returns how many, the moved ones first, with their
// positions. One walk of the noted ids, which drops those no longer this machine's to send and counts the rest for the
// budget.
struct Out {
  uint32_t id;
  float x, y;
  bool still;
};
static inline int pick(uint32_t gen, uint64_t now, Out* out, int cap) {
  AcquireSRWLockExclusive(&g_lk);
  if (!g_tokens_at) g_tokens_at = now;
  const double keep = g_rate / 20 > kBurst ? g_rate / 20 : kBurst;
  if (now > g_tokens_at) g_tokens += (double)(now - g_tokens_at) * g_rate / 1000.0;
  if (g_tokens > keep) g_tokens = keep;
  g_tokens_at = now;
  if (cap > kPacket) cap = kPacket;
  int want = (int)g_tokens < cap ? (int)g_tokens : cap, n = 0;
  uint32_t best[2][kPacket];   // ([0] moved, [1] still and due, or never sent; each best first, at most `want`)
  int nbest[2] = {0, 0}, moving = 0, kept = 0;
  for (int i = 0; want > 0 && i < g_nnoted;) {
    const uint32_t id = g_noted[i];
    Tx& t = g_tx[id];
    if (t.gen != gen || !t.noted || (now > t.noted && now - t.noted > kHostLiveMs)) {   // (note lists it again)
      t.listed = false;
      g_noted[i] = g_noted[--g_nnoted];
      continue;
    }
    i++;
    const bool moved = !t.sent ? now > t.first && now - t.first > kNewMs
                               : (t.still && !t.sstill) || std::fabs(t.x - t.sx) > kMovedPx || std::fabs(t.y - t.sy) > kMovedPx;
    kept++, moving += !t.sent || moved || !t.still;
    const uint64_t age = !t.sent ? kStillMs : now > t.sent ? now - t.sent : 0;
    if (age < (moved ? kMovedMinMs : kStillMs)) continue;
    const int cls = moved ? 0 : 1;
    uint32_t* bs = best[cls];
    int& nb = nbest[cls];
    auto before = [&](uint32_t o) { return t.sent != g_tx[o].sent ? t.sent < g_tx[o].sent : id < o; };
    if (nb == want && !before(bs[nb - 1])) continue;
    int k = nb < want ? nb++ : nb - 1;
    for (; k > 0 && before(bs[k - 1]); k--) bs[k] = bs[k - 1];
    bs[k] = id;
  }
  if (nbest[0] + nbest[1] > want) {
    int half = want / 2;   // (the moved ones' places)
    if (want & 1) half += g_turn ^= 1;
    const int others = nbest[1] < want - half ? nbest[1] : want - half;
    if (nbest[0] > want - others) nbest[0] = want - others;
    nbest[1] = want - nbest[0];
  }
  for (int cls = 0; cls < 2; cls++)
    for (int k = 0; k < nbest[cls]; k++) {
      Tx& t = g_tx[best[cls][k]];
      out[n++] = {best[cls][k], t.x, t.y, t.still};
      t.sx = t.x, t.sy = t.y, t.sent = now ? now : 1, t.sstill = t.still;
    }
  g_tokens -= n;
  if (want > 0) g_rate = kPerSecond + moving * kPerMoving + (kept - moving) * kPerStill;   // (walked)
  ReleaseSRWLockExclusive(&g_lk);
  return n;
}

// Not the owner: a record seen on a remote player's spawn event
static inline void receive(uint32_t id, uint32_t gen, float x, float y, bool still, uint64_t now) {
  if (id >= (uint32_t)kMaxId) return;
  AcquireSRWLockExclusive(&g_lk);
  Rx& r = g_rx[id];
  if (r.gen != gen || !r.t) r = {gen, x, y, x, y, now ? now : 1, 0, still};
  else r.px = r.x, r.py = r.y, r.pt = r.t, r.x = x, r.y = y, r.t = now ? now : 1, r.still = still;
  ReleaseSRWLockExclusive(&g_lk);
}

// Not the owner: the velocity (px/s) that carries an enemy at (gx, gy) to the owner's copy (OE-5), for a frame of dt seconds
// (the gains never step past the target: a snap moves the whole error in one frame, the near gain at most all of it).
// False: no fresh record
static inline bool steer(uint32_t id, uint32_t gen, float gx, float gy, uint64_t now, double dt, double* vx, double* vy) {
  if (id >= (uint32_t)kMaxId || !(gx == gx) || !(gy == gy)) return false;
  if (!(dt >= 1.0 / 240)) dt = 1.0 / 240;
  if (dt > 0.25) dt = 0.25;
  AcquireSRWLockShared(&g_lk);
  Rx r = g_rx[id];
  ReleaseSRWLockShared(&g_lk);
  if (r.gen != gen || !r.t || now < r.t || now - r.t > kRecordFreshMs) return false;
  double hvx = 0, hvy = 0;
  if (!r.still && r.pt && r.t > r.pt && r.t - r.pt <= kVelPairMs) {   // (still: no velocity, no lead)
    double s = (double)(r.t - r.pt) / 1000.0;
    hvx = (r.x - r.px) / s, hvy = (r.y - r.py) / s;
  }
  double lead = (double)(now - r.t) / 1000.0;
  if (lead > kLeadMaxS) lead = kLeadMaxS;
  double ex = r.x + hvx * lead - gx, ey = r.y + hvy * lead - gy;
  if (std::sqrt(ex * ex + ey * ey) > kSnapPx) {
    *vx = ex / dt, *vy = ey / dt;
    double m = std::sqrt(*vx * *vx + *vy * *vy);
    if (m > kSnapMax) *vx *= kSnapMax / m, *vy *= kSnapMax / m;
  } else {
    double k = kGain < 1.0 / dt ? kGain : 1.0 / dt;
    *vx = hvx + ex * k, *vy = hvy + ey * k;
  }
  return true;
}

}  // namespace esync
