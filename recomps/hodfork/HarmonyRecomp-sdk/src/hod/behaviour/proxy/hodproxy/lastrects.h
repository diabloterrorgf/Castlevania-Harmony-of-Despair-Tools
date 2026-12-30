// lastrects.h: Menace copies' player rects on an online host (T-proxy-menace-online-rects) [code, 2026-12-08, HarmonyRecomp v0.6.0's
// generated/default, sub_822AB0C0 / sub_822ABC00].
// His target pick 822AB0C0 (from his vt+0x6C 8229EBA8) takes its online path when the session object 8243F6D0 answers
// true (offline it returns his target handle +44's position: no rects). There, for each player (x, y - 16) it calls the
// rect test 822ABC00(point r3, x0 f1, y0 f2, x1 f3, y1 f4: x0 <= x <= x1 and y0 <= y <= y1, a pure leaf) four times:
//   return address 822AB388: the floor      (570, 1800)-(2930, 2000)  -> +0xF762 (only while still 0)
//                  822AB420: the left ledge (550, 1250)-(900, 1800)   -> +0xF763
//                  822AB4E4: a room above   (2189, 270)-(2625, 450)   -> a local flag (mode 4)
//                  822AB4F8: a room above   (1460, 270)-(1615, 450)   -> a local flag (mode 3)
// Its mode machine +0xF76C (1: rolls on +0xF774 / +0xF778 against those flags; 2-4: hold the ledge / upper-room
// target point while its flag stays set) then chooses the ledge point (821F9600, 821F9620), an upper-room point
// (821F95F0, 821F95E0 / 821F95C0, 821F95D0) or a player. The points are his table's words (they follow the room
// already); of the rect values only 570, 1800 and 2930 are (the others are read by other classes' code too: stock).
// The proxy: while a Menace copy's vt+0x6C runs with its room's values, the four rects as that room has them are
// published for the copy's object (publish / clear); a hub hook on 822ABC00 ("menace-rects") sees the call's return
// address and r15 (the pick's object, callee-saved there) and, for one of these four calls of a published object, runs
// the game's test with f1-f4 set to the copy's rect, then puts f1-f4 back (the pick reuses f2 and f4 for the next
// call). Every other call of 822ABC00 (Brauner 8226B0B0 / 8226B498, Menace's vt+0x1C and offline vt+0x6C, any stock
// object) runs as it is. The game's code decides everything else (copy the engine): flags, rolls, mode, choice.
#pragma once

#include <atomic>
#include <cstdint>

#include "ctxlayout.h"   // (f1's offset in the register file: HOD_CTX_F1)

namespace lastr {

constexpr uint32_t kSites[4] = {0x822AB388, 0x822AB420, 0x822AB4E4, 0x822AB4F8};
// The stock rects (x0, y0, x1, y1), in kSites order; x from the room's left edge, y from its bottom (as kLastW maps)
constexpr float kStock[4][4] = {{570, 1800, 2930, 2000}, {550, 1250, 900, 1800}, {2189, 270, 2625, 450},
                                {1460, 270, 1615, 450}};
constexpr char kAxis[4] = {'x', 'y', 'x', 'y'};

inline int site(uint32_t lr) {
  for (int i = 0; i < 4; i++)
    if (kSites[i] == lr) return i;
  return -1;
}

// Published rects, one slot per Menace copy whose vt+0x6C is running (a few at most; his group lock serialises them).
// A slot is claimed (owner), filled, then keyed by the object: a reader that finds the key sees the filled values.
constexpr int kSlots = 8;
struct Slot {
  std::atomic<uint32_t> owner;
  std::atomic<uint32_t> key;
  float r[4][4];
};
constinit inline Slot g_slot[kSlots] = {};
constinit inline std::atomic<uint32_t> g_hits{0}, g_full{0};

// The copy's four rects: map(value, axis) gives the copy's value of a stock one (RoomScope::map with 'L' / 'B')
template <class Map>
inline int publish(uint32_t obj, Map map) {
  if (!obj) return -1;
  for (int i = 0; i < kSlots; i++) {
    uint32_t z = 0;
    if (!g_slot[i].owner.compare_exchange_strong(z, 1)) continue;
    for (int k = 0; k < 4; k++)
      for (int j = 0; j < 4; j++) g_slot[i].r[k][j] = map(kStock[k][j], kAxis[j]);
    g_slot[i].key.store(obj);
    return i;
  }
  g_full.fetch_add(1);
  return -1;
}
inline void clear(int i) {
  if (i < 0 || i >= kSlots) return;
  g_slot[i].key.store(0);
  g_slot[i].owner.store(0);
}
inline bool find(uint32_t obj, int k, float out[4]) {
  if (!obj || k < 0 || k > 3) return false;
  for (int i = 0; i < kSlots; i++)
    if (g_slot[i].key.load() == obj) {
      for (int j = 0; j < 4; j++) out[j] = g_slot[i].r[k][j];
      return g_slot[i].key.load() == obj;   // (still that object's after the copy)
    }
  return false;
}

// The context's lr (+0x100), r15 ([15]) and f1-f4 (HOD_CTX_F1: f0 at HOD_CTX_F0, 8 bytes each; ctxlayout.h)
inline uint32_t ctx_lr(void* c) { return (uint32_t) * (uint64_t*)((uint8_t*)c + 0x100); }
inline uint32_t ctx_r15(void* c) { return (uint32_t)((uint64_t*)c)[15]; }
inline double* ctx_f1(void* c) { return (double*)((uint8_t*)c + HOD_CTX_F1); }

// The hook on 822ABC00: next runs the rest of the chain (the game's test)
template <class Next>
inline void hook(const Next& next, void* c, uint8_t* b) {
  float r[4];
  const int k = site(ctx_lr(c));
  if (k < 0 || !find(ctx_r15(c), k, r)) return next(c, b);
  double* f = ctx_f1(c);
  const double saved[4] = {f[0], f[1], f[2], f[3]};
  for (int j = 0; j < 4; j++) f[j] = r[j];
  next(c, b);
  for (int j = 0; j < 4; j++) f[j] = saved[j];
  g_hits.fetch_add(1);
}

}  // namespace lastr
