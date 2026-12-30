// lastband.h: Menace copies' edge bands (T-proxy-menace-edge-bands) [code, 2026-12-07, HarmonyRecomp v0.6.0].
// His decision 822A67D0 runs from his think 8229F598 in state 0 (+0xF3A4) step 1 (+0xF3A8) when the value 4 of
// [[obj+0xF3F8]+72] is set (`rlwinm. r11,r11,30,31,31`) (offline it skips the session test; host the same). It sets +0xF4E8 from his body points
// L = +0xF404 and R = +0xF40C (the think writes them from his bones just before):
//   2 when L < 700 or R > 3000; else 1 when L < 1050 or R > 2650; else 3 when L < 1400 or R > 2350; else 0
// and then picks his next move from it in the same call (4 when the target is in his relative rect: no world values).
// 1050 / 2650 / 2350 are his table's words (they follow his room); 700 (821EFA70), 3000 (821EE0B8) and 1400
// (821DC7C4) are read by other code too, so they stay stock: a copy away from the stock room gets a band from two
// rooms. Body points are read by nothing else in that function (one load each). The proxy, offline, for a copy whose
// band differs: parks the step at kPark for the think (the state-0 case then does nothing: step != 1), and after the
// think runs 822A67D0 itself with L and R moved into the stock room's frame (minus the room's shift) and the three
// table words at their stock values, so every band test compares stock with stock; then L, R and the words go back.
// The decision then runs after his think's move update (823CEEA0) instead of before it: his new move starts one frame
// later. Left stock: the decision's two `x > 700` tests of his position (moves 5/6 near the left wall).
#pragma once

#include <cmath>
#include <cstdint>

namespace lastb {

constexpr uint32_t kState = 0xF3A4, kStep = 0xF3A8, kL = 0xF404, kR = 0xF40C, kBand = 0xF4E8, kAnim = 0xF3F8;
constexpr uint32_t kPark = 0x7E57u;   // (any step above 1: the state-0 case returns)
struct Edges { float e2l, e2r, e1l, e1r, e3l, e3r; };   // (700 3000, 1050 2650, 1400 2350)
constexpr Edges kStock{700, 3000, 1050, 2650, 1400, 2350};

inline uint32_t band(float l, float r, const Edges& e) {
  if (l < e.e2l || r > e.e2r) return 2;
  if (l < e.e1l || r > e.e1r) return 1;
  if (l < e.e3l || r > e.e3r) return 3;
  return 0;
}
// The edges a copy shifted by `shift` (its room's left edge minus the stock room's) should use
inline Edges moved(float shift) {
  return {kStock.e2l + shift, kStock.e2r + shift, kStock.e1l + shift, kStock.e1r + shift, kStock.e3l + shift,
          kStock.e3r + shift};
}
// The edges the game uses for a copy now: 700 / 3000 / 1400 stock, the table's three moved
inline Edges game(float shift) {
  return {kStock.e2l, kStock.e2r, kStock.e1l + shift, kStock.e1r + shift, kStock.e3l, kStock.e3r + shift};
}
// The copy's band differs from the one the game would give it
inline bool differs(float l, float r, float shift) {
  if (!std::isfinite(l) || !std::isfinite(r) || !std::isfinite(shift) || shift == 0.0f) return false;
  return band(l, r, moved(shift)) != band(l, r, game(shift));
}

}  // namespace lastb
