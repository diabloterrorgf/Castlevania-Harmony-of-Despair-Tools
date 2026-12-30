// openhod: the player stands still on the screen while the camera holds it in a long fall (T-recomp-fork-long-fall-jitter).
//
// Stock: a sprite is drawn at its world place cut to whole world pixels (sub_824476B8, fctiwz on +64 / +68), the flat
// layers at the scroll cut to whole view pixels (sub_82472740, fctiwz on +736 / +740). The scroll follows the uncut
// place, read before the player moves (camera: scheduler channel 12, player: 32 and 36). At an even speed the player's
// place on the screen is then trunc(y) * zoom - trunc(scroll): the two cuts fall on different frames, and the player
// jumps a pixel (times the zoom) to and fro. In a short fall nobody sees it; in a long one it is the only thing that
// moves (1 px in every fifth frame, measured in a recording at zoom 1).
//
// Here, between the updates and the draws (channel 40), the layers' views alone are made again with a scroll that puts
// the drawn player where the uncut numbers have it, rounded once. The scroll the game keeps (+736 / +740) stays as it
// is, so nothing but the picture changes. Only on an axis on which the player moves fast and the camera holds it:
// standing, walking, and a fall before the camera has caught up are drawn as in the original.
#pragma once

#include <cmath>

namespace hod::heldview {

constexpr double kFast = 240.0;     // world pixels a second (a fall ends at 480)
constexpr double kMost = 2400.0;    // faster is no move: the player was put elsewhere (a warp), drawn as in the original
constexpr double kHeld = 1.0;       // the camera's lag behind the player changes less than this in 1/60 s: it is held
constexpr double kKeep = 0.75;      // view pixels the uncut place may be off the one shown before that moves

struct Axis {
  bool known = false, lagged = false, held = false;
  double pos = 0, lag = 0, shown = 0;
  double usual = 0;   // the frame time without its unevenness, seconds
  int timed = 0;      // frames it is made from, up to 16 (the first ones may be slow: a plain average until then)

  void Forget() {
    const double keep = usual;
    const int from = timed;
    *this = Axis{};
    usual = keep, timed = from;
  }

  // pos: the player in the world, scroll: view pixels, dt: seconds, frames: the 60 FPS frames of this one
  // (framestep::Frames). True: draw this frame with the scroll `out`.
  // The scroll is from before the player's move, so the camera holds the player's last place: that lag (view pixels)
  // stays the same whatever each frame's length is. The new place is a frame's fall further, and so moves with each
  // frame's length (1 px for a frame 2 ms late at 480 px a second): it is taken with the usual frame time instead, and
  // follows the fall speed alone.
  // The hold starts at the same drift speed at every frame rate (kHeld * frames). Once it holds, a short frame gets the
  // whole kHeld (at zoom 2 and more the camera needs some frames to follow, so some of the unevenness stays). But never
  // as much as the lag changes when the camera rests (at a room's edge): above 480 FPS that is less than a pixel a frame.
  bool Frame(double new_pos, double scroll, double zoom, double dt, double frames, double& out) {
    const double new_lag = pos * zoom - scroll, moved = new_pos - pos, rest = std::fabs(moved) * zoom;
    if (dt > 0 && timed < 16)
      usual += (dt - usual) / ++timed;
    else if (dt > 0)
      usual += std::fmax(-0.01 * usual, std::fmin(0.01 * usual, (dt - usual) / 16));
    const double most = kHeld * (held ? std::fmax(frames, std::fmin(1.0, 0.9 * rest)) : frames);
    const bool hold = lagged && dt > 0 && std::fabs(moved) >= kFast * dt && std::fabs(moved) <= kMost * dt &&
                      std::fabs(new_lag - lag) < most;
    if (hold) {
      const double place = new_lag + moved / dt * usual * zoom;
      if (!held || std::fabs(place - shown) > kKeep) shown = std::floor(place + 0.5);
    }
    lagged = known, known = true, held = hold, pos = new_pos, lag = new_lag;
    if (!hold) return false;
    out = std::floor(std::trunc(new_pos) * zoom - shown + 0.5);
    return true;
  }
};

}  // namespace hod::heldview
