// openhod: the loading page stays up for as long as the stage really loads (B-fork-load-over-30s-crash).
//
// The game's loading page (menu book page types 34 and 35, vtable 0x821E8EE4) closes itself at 30 s (sub_82422CD8, its
// "may I go" question, asked once a frame). A slow load (a big custom level, a slow disk, a wait for another PC's
// enemies) then went on behind an empty screen.
//
// The stage task (sub_82479998, +32 its state) says what is going on:
//   0, 1   before the load. 1 is where an online guest waits for the host's start, which may never come: the page keeps
//          its 30 s there, and also when no stage task was made at all (the lobby's page 34 with no session left).
//   2 - 5  the load: the stage's files, its enemies, the players, the sounds. At the end of 5 the task itself tells the
//          page to close.
//   6 on   loaded; the page was told.
// So the page waits only in 2 - 5. The task notes its state on every update; a task that is gone no longer does, and after
// kMaxAsks questions without a note (about a second) the page is the game's again.
#pragma once

#include <atomic>
#include <chrono>
#include <cstdint>

namespace hod::loadingpage {

inline constexpr uint32_t kLoadFirst = 2, kLoadLast = 5;  // the stage task's states
inline constexpr uint32_t kMaxAsks = 60;

struct Watch {
  std::atomic<uint32_t> asks{kMaxAsks};  // the page's questions since the last note of a loading task; kMaxAsks: none
  std::atomic<uint32_t> loads{0};        // counts the notes of a loading task (away/away.h: a stage loads in this frame)
  void Note(uint32_t state) {
    const bool loading = state >= kLoadFirst && state <= kLoadLast;
    asks.store(loading ? 0 : kMaxAsks);
    if (loading) loads.fetch_add(1);
  }
  // One question of the page's
  bool Loading() {
    uint32_t n = asks.load();
    while (n < kMaxAsks && !asks.compare_exchange_weak(n, n + 1)) {
    }
    return n < kMaxAsks;
  }
};
inline Watch g_watch;

// When a loaded stage's task last ran (the steady clock's ms; 0: never). A phone's touch controls ask for it (../touchpad).
inline std::atomic<int64_t> g_played{0};
inline constexpr int64_t kPlayingMs = 500;

inline int64_t NowMs() {
  return std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now().time_since_epoch()).count();
}
inline bool Playing(int64_t now = NowMs()) {
  const int64_t at = g_played.load(std::memory_order_relaxed);
  return at != 0 && now - at <= kPlayingMs;
}

// Called in every frame of a loaded stage before its update (../touchpad/item_game.cpp; null: nobody asks).
inline std::atomic<void (*)()> g_on_play{nullptr};

// The stage task's update begins, in this state (make_ports.py, sub_82479998)
inline void Task(uint32_t state) {
  g_watch.Note(state);
  if (state <= kLoadLast) return;
  g_played.store(NowMs(), std::memory_order_relaxed);
  if (auto* frame = g_on_play.load(std::memory_order_relaxed)) frame();
}

}  // namespace hod::loadingpage
