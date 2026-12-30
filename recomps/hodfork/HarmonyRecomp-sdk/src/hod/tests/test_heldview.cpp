// openhod: the view of a player the camera holds (ports/heldview.h): a long fall with the stock camera's follow and
// the stock cuts jitters, with the corrected scroll it does not; slow moves and a resting camera stay the stock picture.
#include "../ports/heldview.h"

#include <cstdio>
#include <set>

using hod::heldview::Axis;

static int g_fail = 0;
#define CHECK(c) ((c) ? 0 : (std::printf("FAIL %s:%d %s\n", __FILE__, __LINE__, #c), ++g_fail))

struct Run {
  std::set<int> stock, now;   // the player's places on the screen once the camera holds it
  int changed = 0;            // frames drawn with another scroll
  int steps = 0;              // times the player's place on the screen changed
  double most = 0;            // the farthest that scroll is from the stock one
};

// speed: world px a second; the camera moves by the world distance past its edge, in view px (sub_82597138)
static Run Play(double speed, double zoom, double fps, double noise_ms, bool follow, int frames = 2000) {
  Run r;
  Axis a;
  unsigned seed = 7;
  double y = 1000.3, edge = 600.25;  // edge: view px from the top
  double scroll = y * zoom - edge;
  int last = 0;
  for (int i = 0; i < frames; i++) {
    if (follow) scroll = float(scroll + (y - (scroll + edge) / zoom));
    seed = seed * 1103515245u + 12345u;
    const double dt = 1 / fps + (double((seed >> 16) & 1023) / 1023 - 0.5) * noise_ms / 1000;
    y = float(y + speed * dt);
    const double stock = std::trunc(y) * zoom - std::trunc(scroll);
    double out = std::trunc(scroll);
    if (a.Frame(y, scroll, zoom, dt, dt * 60, out)) {
      r.changed++;
      r.most = std::fmax(r.most, std::fabs(out - std::trunc(scroll)));
    }
    if (i < 200) continue;
    r.stock.insert(int(std::floor(stock + 0.5)));
    const int at = int(std::floor(std::trunc(y) * zoom - out + 0.5));
    r.steps += !r.now.empty() && at != last;
    last = at;
    r.now.insert(at);
  }
  return r;
}

// The frames held in one second of a fall at 480 px/s while the camera catches up: the player's place on the screen moves
// `drift` view px a second. original: the setting 60, one frame a call whatever the measured time is (framestep.h).
static double HeldShare(double drift, double fps, bool original = false) {
  Axis a;
  int held = 0;
  const int n = int(fps);
  for (int i = 0; i <= n; i++) {
    const double t = i / fps, y = 1000.3 + 480 * t;
    double out = 0;
    held += a.Frame(y, y - 600.25 - drift * t, 1, 1 / fps, original ? 1 : 60 / fps, out);
  }
  return double(held) / (n - 1);   // (the camera's lag is known from the second frame on, its change from the third)
}

// The frames still held in half a second after the camera stops at a room's edge in a held fall.
static int HeldAtRest(double speed, double zoom, double fps) {
  Axis a;
  int before = 0, after = 0;
  double scroll = 0;
  for (int i = 0; i < int(fps); i++) {
    const double y = 1000.3 + speed * i / fps;
    if (i <= int(fps) / 2) scroll = y * zoom - 600.25;
    double out = 0;
    (i <= int(fps) / 2 ? before : after) += a.Frame(y, scroll, zoom, 1 / fps, 60 / fps, out);
  }
  CHECK(before == int(fps) / 2 - 1);
  return after;
}

// The largest step of the player on the screen from one held picture to the next (zoom 1), while its speed changes.
static double BigStep(double fps, double noise_ms, bool rise) {
  Axis a;
  unsigned seed = 11;
  double y = 5000.3, v = rise ? -480 : 0, last = 0, most = 0;
  bool held = false;
  int n = 0;
  for (int i = 0; i < int(fps * 2); i++) {
    const double scroll = y - 600.25;
    seed = seed * 1103515245u + 12345u;
    const double dt = 1 / fps + (double((seed >> 16) & 1023) / 1023 - 0.5) * noise_ms / 1000;
    v = std::fmin(480.0, v + 580 * dt);
    y = float(y + v * dt);
    double out = 0;
    const bool now = a.Frame(y, scroll, 1, dt, dt * 60, out);
    const double shown = std::trunc(y) - out;
    if (now && held) most = std::fmax(most, std::fabs(shown - last)), n++;
    held = now, last = shown;
  }
  CHECK(n > int(fps) / 4);
  return most;
}

int main() {
  for (double zoom : {1.0, 2.0, 3.0})
    for (double fps : {30.0, 60.0, 120.0, 144.0})
      for (double speed : {480.0, -480.0}) {
        const Run r = Play(speed, zoom, fps, 0.3, true);
        CHECK(r.stock.size() > 1);      // the jitter the user saw
        CHECK(r.now.size() == 1);       // gone
        CHECK(r.changed > 1700);
        CHECK(r.most <= zoom + 1);      // never farther than the cut world pixel and the rounding
      }
  CHECK(Play(120, 1, 60, 0.3, true).changed == 0);    // walking: the original picture
  CHECK(Play(0, 2, 60, 0.3, true).changed == 0);      // standing
  CHECK(Play(480, 1, 60, 0.3, false, 60).changed == 0);  // falling while the camera rests
  for (double fps : {30.0, 60.0, 120.0, 144.0}) {  // the same drift speed starts the hold at every rate
    CHECK(HeldShare(50, fps) == 1);
    CHECK(HeldShare(-50, fps) == 1);
    CHECK(HeldShare(70, fps) == 0);
    CHECK(HeldShare(110, fps) == 0);
  }
  CHECK(HeldShare(50, 60, true) == 1 && HeldShare(70, 60, true) == 0);
  for (double fps : {30.0, 60.0, 120.0, 240.0, 600.0, 1000.0})  // (1000: the frame rate setting Unlimited)
    for (double zoom : {1.0, 2.0, 3.0})
      for (double speed : {250.0, 480.0, -480.0}) CHECK(HeldAtRest(speed, zoom, fps) == 0);
  for (double fps : {60.0, 120.0, 144.0})  // uneven frame times, 2 ms either way: no picture off (zoom 1; one last step
                                           // while the usual frame time settles, not to and fro)
    for (double speed : {480.0, -480.0}) {
      const Run r = Play(speed, 1, fps, 4.0, true);
      CHECK(r.stock.size() > 1 && r.steps <= 1 && r.changed > 1950);
    }
  // the fall speeds up (the game's gravity, 580 px/s2, to 480 px/s) or a rise slows down, the camera following: the player
  // moves on the screen as the game moves it, a pixel at a time, also with uneven frames
  for (double fps : {30.0, 60.0, 120.0, 144.0})
    for (double noise : {0.0, 2.0})
      for (bool rise : {false, true}) CHECK(BigStep(fps, noise, rise) <= (fps < 60 ? 2 : 1));
  for (double jump : {90.0, 300.0, -1000.0})  // the player is put elsewhere, from a stand or in a held fall, on a long frame
    for (bool falls : {false, true}) {
      Axis a;
      double y = 5000.3, out = 0;
      for (int i = 0; i < 60; i++) {
        const double scroll = y - 600.25, dt = i == 50 ? 2 / 60.0 : 1 / 60.0;
        y += i == 50 ? jump : falls ? 480 * dt : 0;
        const bool now = a.Frame(y, scroll, 1, dt, 1, out);
        if (i == 50) CHECK(!now);
      }
    }
  {  // the first frame after the start is slow, a fall follows at once: right within a moment
    Axis a;
    double y = 1000.3, out = 0;
    for (int i = 0; i < 90; i++) {
      const double scroll = y - 600.25, dt = i ? 1 / 120.0 : 2 / 60.0;
      y += 480 * dt;
      if (a.Frame(y, scroll, 1, dt, dt * 60, out) && i > 30) CHECK(std::fabs(std::trunc(y) - out - (600.25 + 4)) <= 1.75);
    }
  }
  {  // a hold that begins on a long frame shows the player where the others do
    Axis a;
    double y = 1000.3, out = 0;
    for (int i = 0; i < 160; i++) {
      if (i == 100) a.Forget();   // (another room: the usual frame time is known already)
      const double scroll = y - 600.25, dt = i == 102 ? 2 / 60.0 : 1 / 60.0;
      y += 480 * dt;
      if (a.Frame(y, scroll, 1, dt, 1, out)) CHECK(std::fabs(std::trunc(y) - out - (600.25 + 8)) <= 1);
      else CHECK(i < 2 || i == 100 || i == 101);
    }
  }
  for (double fps : {60.0, 120.0, 144.0}) {  // uneven frame times (1 ms either way) don't let go of a held player
    const Run r = Play(480, 1, fps, 2.0, true);
    CHECK(r.changed > 1950);
  }
  {  // a warp, a stop and a paused frame are never held
    Axis a;
    double out = 0;
    CHECK(!a.Frame(100, 0, 1, 1 / 60.0, 1, out));
    CHECK(!a.Frame(9000, 0, 1, 1 / 60.0, 1, out));
    CHECK(!a.Frame(9008, 8, 1, 0, 1, out));
    CHECK(a.Frame(9016, 16, 1, 1 / 60.0, 1, out) && out == 16);
    CHECK(!a.Frame(9016, 16, 1, 1 / 60.0, 1, out));
    a.Forget();
    CHECK(!a.Frame(9024, 24, 1, 1 / 60.0, 1, out));
  }
  if (g_fail) return std::printf("test_heldview: %d failure(s)\n", g_fail), 1;
  std::printf("test_heldview: ok\n");
}
