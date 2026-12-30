// openhod: four enemies whose think writes their fall speed anew in every frame of a state sink as fast at any frame
// rate as at 60 FPS (B-fork-deadwarrior-sinks-slow; framestep.h).
//
// The base think (sub_822417E0) calls the class's think and then the collision step (sub_82243EA8), which in the air
// adds gravity to the speed +132: scale +232 * 600 * dt (0x82244BBC). A speed that goes on from frame to frame grows as
// much in a second at any frame rate (but for a small term with the air time, left as it is). One
// written anew in every frame keeps only that one step: at 60 FPS it ends at scale * 10 px/s, at 120 at half of it,
// at 30 at twice. In the states below it gets the step of a 60 FPS frame.
//
// Only these: every other class and state is left to the game. (All base enemies were read, 2026-12-25: the Mimic does
// it for a frame or two, Gergoth in slides that never leave the floor.) A state that writes its speed once must not be
// in the table: one frame's bigger or smaller step would stay in its fall.
// And the copies and script enemies whose AI hovers or sets its own speed with gravity on: their engine writes it anew
// in every think and says so (SayAnew; hodai_exe.h and hodai_dlc.h, fall_anew).
#pragma once

#include <cstdint>
#include <cstring>

#include "../guestaddr.h"
#include "framestep.h"

namespace hod::fallshare {

struct Row {
  uint32_t think;            // the class's think (vt+112)
  uint32_t state_at, state;  // the field and its value as the think starts
  uint32_t sub_at, sub;      // the same for the state's step (sub_at 0: any)
  float own;                 // the speed the think leaves (or 0)
};
inline constexpr Row kRows[] = {
    {0x82323778, 0xF3A4, 5, 0xF594, 1, 5.0f},  // Dead Warrior: death (his think's end adds 5: fs_deadwarrior.cpp)
    {0x82323778, 0xF3A4, 2, 0xF594, 1, 5.0f},  //   skid
    {0x82323778, 0xF3A4, 2, 0xF594, 2, 5.0f},  //   run back up
    {0x82323778, 0xF3A4, 3, 0xF594, 0, 5.0f},  //   the leap's run up
    {0x82320D70, 0xF3A4, 4, 0xF3D0, 3, 0.0f},  // Glasya Labolas: the slide after the lunge (0x8232170C)
    {0x82320D70, 0xF3A4, 5, 0xF3D0, 3, 0.0f},  //   after the back-step (0x82321A68)
    {0x82343830, 0x127DC, 8, 0, 0, 0.0f},      // Persephone: the creep (0x82344354; its first 35 ticks leave the speed)
    {0x822F32D8, 0xF3A4, 7, 0xF3D4, 1, 0.0f},  // Axe Knight: death (0x822F4AD8)
    {0x822F32D8, 0xF3A4, 7, 0xF3D4, 2, 0.0f},  //   its end (0x822F4990)
};

constexpr uint32_t kVy = 132, kScale = 232, kThink = 112, kAir = 294;

inline uint32_t Word(uint8_t* b, uint32_t a) {
  return __builtin_bswap32(*reinterpret_cast<volatile uint32_t*>(::hod::GuestAt(b, a)));
}
inline float Float(uint8_t* b, uint32_t a) {
  const uint32_t v = Word(b, a);
  float f;
  std::memcpy(&f, &v, 4);
  return f;
}

// The think that runs on this thread wrote its fall speed anew, whatever it is (from inside it; until the next Find)
inline thread_local bool t_anew = false;
inline void SayAnew() { t_anew = true; }

// Before the class's think: its row, null for all others and at the frame rate setting 60 (`frames`: the frame's length
// in 60 FPS frames)
inline const Row* Find(uint8_t* b, uint32_t obj, float frames) {
  t_anew = false;
  if (frames == 1.0f) return nullptr;
  const uint32_t think = Word(b, Word(b, obj) + kThink);
  for (const Row& r : kRows)
    if (r.think == think && Word(b, obj + r.state_at) == r.state && (!r.sub_at || Word(b, obj + r.sub_at) == r.sub)) return &r;
  return nullptr;
}

// Whether After has something to do in this frame
inline bool Any(const Row* r) { return r || t_anew; }
// The collision step ran on a speed of `vy` (what the think left)
inline void After(uint8_t* b, uint32_t obj, const Row* r, float vy, float frames) {
  if (frames == 1.0f) return;
  if (!t_anew && (!r || (vy != 0.0f && vy != r->own))) return;   // (not written in this frame)
  const float now = Float(b, obj + kVy);
  if (now == vy || !*::hod::GuestAt(b, obj + kAir)) return;   // (no gravity: off, or a floor under him; he landed)
  const float to = now + Float(b, obj + kScale) * 10.0f * (1.0f - frames);
  uint32_t v;
  std::memcpy(&v, &to, 4);
  *reinterpret_cast<volatile uint32_t*>(::hod::GuestAt(b, obj + kVy)) = __builtin_bswap32(v);
}

}  // namespace hod::fallshare
