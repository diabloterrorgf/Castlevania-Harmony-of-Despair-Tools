// widemap.h: online positions on stages wider or taller than 6553.6 px (409.6 tiles of 16 px); B-online-wide-map-x-wrap,
// ONLINE_SYNC_AND_DESYNC.md §1.7. The game sends positions as u16 tenths of a pixel (packer 8243F648, x * 10 & 0xFFFF;
// receivers unpack inline, times 0.1), so past 6553.6 px a value arrives as value mod 6553.6. The bits are gone on the
// wire; this unwraps on receive: each wrapped value takes the period (k * 6553.6) nearest a known true position.
//   - a remote player's records (PAMA +4/+8, PASH +12/+16): nearest the copy's own position (+2260/+2264, true because
//     every earlier record was unwrapped), or nearest the sender's hint when one came since the last record; PAMA's
//     other packed pair +56/+60 (ctrl+548/+552, the magnet Shanoa holds) nearest the fixed +4/+8;
//   - the host's boss and enemy commands (Site, below; ONLINE_SYNC_AND_DESYNC.md §1.7.1);
//   - the hint (the sender's proxy, feature "wide-maps"): an exact position on the spawn-event channel (kind 11 / sub 1,
//     r9 = 0, r10 = kHintTag, f1 = x, r7/r8 = y as int16 low/high bytes), sent when the local player's period changes,
//     after a jump of kJumpPx or more in one frame, and every kRefreshFrames once one was sent; so a warp of
//     any length is right by the next record. A sender without this proxy sends none: walking still unwraps right,
//     only a jump of over half a period can then pick the wrong one;
//   - the enemy AI's position history (82440B70(out, member, time), u16 ring): nearest that member's player now.
// Only an axis where the stage is longer than one period is touched, so stages up to 409 tiles behave exactly as before.
// This file holds the game-free parts (test_widemap.cpp); features.h does the game reads, writes and calls.
#pragma once
#include <atomic>
#include <cmath>
#include <cstdint>
#include <cstring>

namespace widemap {

constexpr double kPeriod = 6553.6;        // 65536 tenths of a pixel
constexpr uint32_t kHintTag = 0x0E03;     // r10 (r9 = 0): not enemysync's 0x0E01, not the stream's 0x0E02, not a held
                                          // record (bit 15), not a mod message (r9 a mod tag), not an ASCII pair
constexpr double kJumpPx = 1024.0;        // a move this long in one frame sends a hint at once
constexpr uint32_t kRefreshFrames = 60;   // and one a second once one was sent (a lost hint is mended within a second)

// The period count an axis of `extent` px can hold: values are in [0, extent); 0 = one period (nothing to unwrap)
static inline int max_k(double extent) {
  if (!(extent > kPeriod) || !std::isfinite(extent)) return 0;
  return (int)std::floor((extent - 1e-3) / kPeriod);
}

// The true value nearest `ref` among wire + k * kPeriod, k in [-1, kmax] (-1: a little above / left of the stage, as
// a jump over the top). kmax 0 (a normal axis) or a value that isn't a wrapped one: wire unchanged
static inline double unwrap(double wire, double ref, int kmax) {
  if (kmax <= 0 || !std::isfinite(wire) || !std::isfinite(ref) || wire < -0.05 || wire >= kPeriod) return wire;
  double k = std::floor((ref - wire) / kPeriod + 0.5);
  if (k < 0) k = wire >= kPeriod - 256.0 ? -1 : 0;   // (-1 only for a value just under the top: -1 px is 6552.6)
  if (k > kmax) k = kmax;
  return wire + k * kPeriod;
}

// The hint's y: int16 in r7 (low byte) / r8 (high byte), whole pixels
static inline void pack_y(double y, uint32_t* r7, uint32_t* r8) {
  long v = std::lround(y);
  if (v < -32768) v = -32768;
  if (v > 32767) v = 32767;
  uint16_t u = (uint16_t)(int16_t)v;
  *r7 = u & 0xFF, *r8 = u >> 8;
}
static inline double unpack_y(uint32_t r7, uint32_t r8) { return (double)(int16_t)(uint16_t)((r7 & 0xFF) | (r8 & 0xFF) << 8); }

// The sender's choice: send a hint this frame? (x, y now; the last sent; frames since it; first: nothing sent yet)
struct TxState {
  bool any;
  double x, y;
  int kx, ky;
  uint32_t frames;
};
static inline int period_of(double v) { return std::isfinite(v) ? (int)std::floor(v / kPeriod) : 0; }
static inline bool want_send(const TxState& s, double x, double y, double prev_x, double prev_y) {
  int kx = period_of(x), ky = period_of(y);
  bool past = kx > 0 || ky > 0;
  bool jump = std::fabs(x - prev_x) >= kJumpPx || std::fabs(y - prev_y) >= kJumpPx;
  if (!s.any) return past || jump;   // (first period, nothing sent yet: only a warp; a new player starts from prev 0)
  if (kx != s.kx || ky != s.ky) return true;                     // (a period change: walking over the line or a warp)
  if (jump) return true;   // (a warp)
  return s.frames >= kRefreshFrames;   // (a refresh, in any period: a late joiner, a packet the game's full queue dropped)
}

// The receiver's state per session member (a few: a small table, a slot claimed by compare-and-swap on the member id).
// The record parser (net thread) notes each record's (member, remote player object); the player object changes from
// stage to stage, and a new one drops the old hint
constexpr int kSlots = 8;
struct Rx {
  std::atomic<uint32_t> member{0};   // the session member id (non-zero), from the record parser 82440108's r3
  std::atomic<uint32_t> player{0};   // its remote copy (the object of +2260 / +0x930), the parser's r4
  double hx = 0, hy = 0;             // the last hint (game thread only: the replay and the spawn-event hook)
  uint32_t hint = 0;                 // the remote copy the last hint came for, until a record takes it (0: none); a
                                     // hint for an older stage's copy is never used for a new one
};
static Rx g_rx[kSlots];
static void note(uint32_t member, uint32_t player) {
  if (!member || !player) return;
  for (auto& r : g_rx)
    if (r.member.load(std::memory_order_acquire) == member) {
      r.player.store(player, std::memory_order_release);   // (the replay ignores a hint for another copy: Rx.hint)
      return;
    }
  for (auto& r : g_rx) {
    uint32_t z = 0;
    if (r.member.compare_exchange_strong(z, member)) {
      r.player.store(player, std::memory_order_release);
      return;
    }
  }
}
static Rx* rx_of(uint32_t player) {
  if (!player) return nullptr;
  for (auto& r : g_rx)
    if (r.player.load(std::memory_order_acquire) == player) return &r;
  return nullptr;
}
static uint32_t player_of_member(uint32_t member) {
  if (!member) return 0;
  for (auto& r : g_rx)
    if (r.member.load(std::memory_order_acquire) == member) return r.player.load(std::memory_order_acquire);
  return 0;
}

// ---- The host's boss and enemy commands (types 10-13, 15, 16; B-online-wide-map-host-points, ONLINE_SYNC §1.7 table).
// The host packs each command's point with 8243F648 too; on a guest each class unpacks it in its own function (a type-10
// handler, or a decoder that the think calls for a mailbox the receiver filled). Each such function is hooked (Site, the
// table in features.h): the float fields it wrote are unwrapped after it ran, against the object's own position before
// the call (a spawner: the centre of its spawn box). A field the call did not change is left alone (the host, offline,
// a frame with no new command), so each value is unwrapped once, right after it was unpacked. Every point is the
// sender's own copy of the object or a target in its room, well within half a period (3276.8 px) of the guest's copy.
enum SiteMode : uint8_t {
  kOwn = 0,      // the fields at the object + offset
  kBlock = 1,    // at the block the object's pointer at +ind points to (Death: [obj+64596] + 24)
  kSpawner = 2,  // at slot [[obj+240] + 4 * idx] (idx: the byte at r5 + 4), reference the spawn box's centre
};
constexpr int kSitePairs = 6;
struct Site {
  uint32_t guest;              // the game function (features.h row)
  uint8_t self;                // the register holding the object at entry
  SiteMode mode;
  uint32_t ind;                // kBlock: the object's offset of the block pointer
  uint32_t pairs[kSitePairs];  // offsets of x of each pair it writes (y at + 4); 0 ends the list
  uint32_t diff_of, diff_to;   // when pair diff_of was unwrapped: diff_to = it - the object's position after the call
                               // (Dracula's forms 2 and 3 store "point - own position" at once; 0: none)
};
// A float field after the call: its bits before and after; unchanged -> left as it is (false); changed -> the unwrapped
// value in *out (true when it differs from what the game wrote)
static inline bool fix_written(uint32_t before, uint32_t after, double after_value, double ref, int kmax, double* out) {
  *out = after_value;
  if (before == after) return false;
  *out = unwrap(after_value, ref, kmax);
  return *out != after_value;
}

// A point as two float words in one register (x the high word, y the low one: as the Grim Reaper's sickle fire passes
// its unpacked spot to its shot request, DLL_FCdeath 0x88393018), each axis unwrapped against (rx, ry); an axis left as
// it is keeps its bits. The clone engine's hodgame::wide_pair (tools/enemyai/hodai_game.h)
static inline uint64_t pair(uint64_t xy, double rx, double ry, int kx, int ky) {
  float x, y;
  const uint32_t ux = uint32_t(xy >> 32), uy = uint32_t(xy);
  std::memcpy(&x, &ux, 4);
  std::memcpy(&y, &uy, 4);
  const double nx = unwrap(x, rx, kx), ny = unwrap(y, ry, ky);
  uint32_t bx = ux, by = uy;
  if (nx != x) {
    const float f = float(nx);
    std::memcpy(&bx, &f, 4);
  }
  if (ny != y) {
    const float f = float(ny);
    std::memcpy(&by, &f, 4);
  }
  return uint64_t(bx) << 32 | by;
}

}  // namespace widemap
