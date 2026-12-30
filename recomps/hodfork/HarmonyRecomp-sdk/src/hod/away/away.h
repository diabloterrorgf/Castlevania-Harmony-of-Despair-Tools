// openhod: the player looks at another app on the phone (T-recomp-fork-android-background).
//
// The user's rule (2026-12-25): "Pause alone, go on online".
//   - Playing alone the game and its sound stand still until the player is back. The game's main thread waits at the end
//     of a frame, where it holds nothing; guest time is held (rex::Clock::HoldGuestTime), so the frame after it is as long
//     as any other and no timer has run on.
//   - Online the game goes on, so the others aren't held up. Only the sound is off.
//   - A stage that is loading and a save that is being written end first: Android may end a paused app without a word.
// "Away" is a game nobody can see: the app's screen is stopped (another app, the lock button, a call's own screen) or the
// phone rings. Beside another app (split screen) it is seen, and goes on. The app says so (HoD Tools GameActivity.java).
#pragma once

#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstdint>
#include <mutex>

namespace hod::away {

// Frames without a save job after one, before the game stands still: the game asks for its jobs one after another.
inline constexpr int kQuietFrames = 30;

// What the game's frame that just ended was busy with.
struct Frame {
  bool online = false;  // in an online game, or still joining one
  bool saving = false;  // the save manager runs a job
  uint32_t saves = 0;   // counts up with every job it starts (one can begin and end within a frame)
  uint32_t loads = 0;   // counts up with every frame of a loading stage
};

// Asked at the end of every frame, away or not. The game's main thread only.
class Judge {
 public:
  // The game shall stand still now.
  bool Hold(bool away, const Frame& frame) {
    const bool loading = frame.loads != loads_;
    loads_ = frame.loads;
    // (counted while the player is here, too: they may leave between two jobs of one save)
    const bool started = frame.saves != saves_;
    saves_ = frame.saves;
    if (frame.saving || started) quiet_ = kQuietFrames;
    else if (quiet_ > 0) --quiet_;
    return away && !frame.online && quiet_ == 0 && !loading;
  }

 private:
  uint32_t loads_ = 0, saves_ = 0;
  int quiet_ = 0;
};

// Whether the player is away, and the place where the game waits for them.
class Door {
 public:
  // True when that is news. Any thread.
  bool Set(bool away) {
    {
      std::lock_guard<std::mutex> lock(mu_);
      if (away_.exchange(away) == away) return false;
    }
    back_.notify_all();
    return true;
  }
  bool Away() const { return away_.load(std::memory_order_acquire); }

  // Waits until the player is back (true) or stop() says that the game ends (false; asked ten times a second).
  template <class Stop>
  bool Wait(Stop&& stop) {
    std::unique_lock<std::mutex> lock(mu_);
    while (away_.load()) {
      if (stop()) return false;
      back_.wait_for(lock, std::chrono::milliseconds(100));
    }
    return true;
  }

 private:
  std::atomic<bool> away_{false};
  std::mutex mu_;
  std::condition_variable back_;
};

// Stands still: the sound first, then the time; back in the other order, also when the wait throws. What `game` needs:
// PauseSound(bool), HoldTime(bool), Stopping(). Returns false when the game ends instead of going on.
template <class Game>
bool StandStill(Door& door, Game&& game) {
  struct Still {
    Game& game;
    explicit Still(Game& g) : game(g) {
      game.PauseSound(true);
      game.HoldTime(true);
    }
    ~Still() {
      game.HoldTime(false);
      game.PauseSound(false);
    }
  } still(game);
  return door.Wait([&game] { return game.Stopping(); });
}

}  // namespace hod::away
