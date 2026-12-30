// openhod: shared rules for the fixed-step ports (T-recomp-fork-gfx-pacing; OPENHOD_GRAPHICS_MENU.md §3.2).
//
// HoD hands every object the measured frame time (seconds, capped at 2/59.94 by the game: sub_82222C08), and most code
// scales it by 60 to get "frames at 60 FPS". Some functions still step by a constant per call (written for the Xbox's
// fixed 60 FPS), so off 60 FPS they run too fast or too slow. Each such function is replaced by a REX_HOOK_RAW port of
// the whole function (C++ written from the game's logic) in src/hod/ports/fs_<name>.cpp, with the per-call step scaled
// by `frames` = dt * 60. No mid-asm value rewrites.
//
// Port shape (every fs_*.cpp):
// - The port's body is a function `Run(PPCContext&, uint8_t* base, float frames)` with the game's logic; the hook
//   computes `frames` from the frame time the function already has (its f1 = dt, or the dt its caller added to the
//   field it reads) and calls Run. With frames == 1.0f, Run does exactly what the game's code does (bit for bit: same
//   float operations in the same order, same calls, same stores); the equivalence test (src/hod/tests/test_fs_*.cpp,
//   gen_harness.h + gen/fs_<name>.inc from gen_extract.py) checks that, and checks at frames 0.5 (120 FPS) and 2.0
//   (30 FPS) that one second of calls ends where 60 FPS ends (within the tolerance the test states).
// - At the frame rate setting 60 (the default) `frames` is exactly 1.0f whatever the measured time (Frames): official
//   chapters run the original way (user decision, 2026-12-20). The scaled step is for every other rate.
// - The step forms below. A port uses these and nothing else to scale a step, so every port scales the same way.
#pragma once

#include <atomic>
#include <cmath>
#include <cstdint>

// A port of a base class's think that base clones' own AI hooks too (behaviour/gen_clonesai.py, which finds this
// macro): in the game the port is named openhod_fs_<sub_X>, and the clone AI's source hook sub_X runs it as the game's
// own function (for every object but a copy with settings of that class, and as that copy's class's original). The
// offline tests (HOD_PORT_TEST) call it by its game name.
#if defined(HOD_PORT_TEST)
#define CAI_PORT_FUNC(name) extern "C" REX_FUNC(name)
#else
#define CAI_PORT_FUNC(name) extern "C" REX_FUNC(openhod_fs_##name)
#endif

namespace hod::framestep {

// Whether the frame rate the player set (gpu.vblank_rate, gpu.vsync) is the original game's 60 FPS. 0 is the refresh
// rate the title sees (ui.video_mode_refresh_rate, 60 unless changed) with vsync on, and 1000 with it off (the SDK's
// SelectVblankIntervalTicks).
inline bool IsOriginalRate(double vblank_rate, bool vsync, double title_rate) {
  const double rate = vblank_rate > 0.0 ? vblank_rate : vsync ? title_rate : 1000.0;
  return std::fabs(rate - 60.0) < 0.5;
}

// True: every call is one original frame (the game's own per-call steps). The setting decides it at launch and at each
// change (SetOriginalStep; harmonyrecomp_app.h, any thread), also when online play locks it to 60. A change waits for the
// frame's end (FrameEnd), so one frame has one step and its mark in a recorded replay is right. The offline tests start
// with the scaled step.
#if defined(HOD_PORT_TEST)
inline constexpr bool kStepAtStart = false;
#else
inline constexpr bool kStepAtStart = true;
#endif
inline std::atomic<bool> g_step_setting{kStepAtStart};   // what the setting asks for
inline std::atomic<bool> g_original_step{kStepAtStart};  // what this frame runs with
inline std::atomic<bool> g_ended_step{kStepAtStart};     // what the last ended frame ran with
inline void SetOriginalStep(bool on) { g_step_setting.store(on); }

// The step a played replay's frame was recorded with (play/replay_step.h); kNone: no replay plays, the setting decides.
enum class ReplayStep : uint8_t { kNone, kOriginal, kScaled };
inline std::atomic<ReplayStep> g_replay_step{ReplayStep::kNone};
inline void SetReplayStep(ReplayStep s) { g_replay_step.store(s); }

inline bool OriginalStep() {
  const ReplayStep r = g_replay_step.load(std::memory_order_relaxed);
  return r == ReplayStep::kNone ? g_original_step.load(std::memory_order_relaxed) : r == ReplayStep::kOriginal;
}

// The end of every game frame, with or without a replay object: the hook on sub_82624AB0 (listchain.cpp), which
// sub_82222C08 calls after the frame's objects have run and before a replay writes the frame (sub_824775A0).
inline void FrameEnd() {
  g_ended_step.store(OriginalStep());
  g_replay_step.store(ReplayStep::kNone);
  g_original_step.store(g_step_setting.load());
}
inline bool EndedStep() { return g_ended_step.load(); }

// The setting and the running frame at once (launch, before any frame; the offline tests).
inline void SetOriginalStepNow(bool on) {
  SetOriginalStep(on);
  g_original_step.store(on);
}

// The 60 FPS frames a step of `dt` seconds is worth: exactly one at the original rate.
inline float Frames(float dt) { return OriginalStep() ? 1.0f : dt * 60.0f; }

// `field += c` per frame becomes `field += c * frames` (the multiply in float, as the game's fmuls would do it). With
// frames == 1 the result is the game's `field + c` exactly.
inline float Step(float c, float frames) { return frames == 1.0f ? c : c * frames; }

// `x *= c` per frame (a per-frame damping such as x0.9) becomes `x *= c ^ frames`. With frames == 1 it is c exactly.
inline float Factor(float c, float frames) { return frames == 1.0f ? c : std::pow(c, frames); }

// A per-frame approach that moves `x` toward `target` by `step` and stops there: the scaled step must not overshoot
// the target (the game's own clamp does that when the function has one; this is for code that relied on the step
// landing exactly).
inline float Approach(float x, float target, float step_scaled) {
  if (x < target) return (x + step_scaled > target) ? target : x + step_scaled;
  if (x > target) return (x - step_scaled < target) ? target : x - step_scaled;
  return x;
}

// Frame-count events: code that does something when `int(t * 60) % period == 0` (t a timer in seconds that grows by
// dt per call) fires once per call while its frame number stays the same, so above 60 FPS it fires more than once per
// 60 FPS frame and below 60 FPS it can miss frames.
//
// Preferred form, FramesBetween: this call owns the frame numbers from the one its timer reads now up to (not
// including) the one the NEXT call will read: `t_next` is the timer value this call (or its caller) stores, computed
// with the game's own float add. Consecutive calls then tile the frame numbers exactly, whatever the frame time does
// (jitter, 59.94 Hz, a hitch). The count is of k in [trunc(t_now*60), trunc(t_next*60)) with k % period == 0. With a
// one-frame step that is exactly the game's "trunc(t_now*60) % period == 0". A port keeps the game's own test on its
// frames == 1 path.
// The multiples of `period` in the frame numbers [lo, hi), lo >= 0: for a port whose timer is already a frame number
// (or a multiple of one) and so computes lo and hi itself, as the game converts its timer.
inline int MultiplesIn(int lo, int hi, int period) {
  if (lo < 0 || hi <= lo || period <= 0) return 0;
  return (hi - 1) / period - (lo - 1 + period) / period + 1;  // multiples of period in [lo, hi - 1]
}

inline int FramesBetween(float t_now, float t_next, int period) {
  if (!(t_now >= 0.0f) || !(t_next >= 0.0f) || period <= 0) return 0;
  const int lo = static_cast<int>(t_now * 60.0f);   // the game's fmuls by 60.0f and fctiwz
  const int hi = static_cast<int>(t_next * 60.0f);
  return MultiplesIn(lo, hi, period);
}

// Older form, Crossings: for a timer the function reads AFTER its step was added, when the port cannot see the value
// the previous call read. It counts k in (floor(t*60 - frames), trunc(t*60)]; exact only while dt is steady (with
// jitter an edge frame can be counted twice or not at all), so use FramesBetween wherever t_next is known.
inline int Crossings(float t, float frames, int period) {
  const float x = t * 60.0f;  // the game's fmuls by 60.0f
  const int now = static_cast<int>(x);
  const int prev = static_cast<int>(std::floor(x - frames));
  if (now <= prev || period <= 0) return 0;
  auto below = [period](int v) {  // multiples of period in (-inf, v]
    return v >= 0 ? v / period : -((-v + period - 1) / period);
  };
  return below(now) - below(prev);
}

}  // namespace hod::framestep
