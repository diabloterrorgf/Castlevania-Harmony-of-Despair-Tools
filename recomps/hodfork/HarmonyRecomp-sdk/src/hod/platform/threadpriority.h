// openhod: the calling thread ahead of ordinary work, for threads the sound waits for (sound/feed.h). Only ever raises.
//
// Windows: time critical (15 in a process of normal class), the level the game asks for its sound thread; the next lower
// one (10) is reached by ordinary threads Windows boosts. Linux and Android: nice -16 (what Android gives sound threads),
// which the system may refuse; the scheduling policy stays. Elsewhere: nothing.
#pragma once

#if defined(_WIN32)
#ifndef NOMINMAX
#define NOMINMAX
#endif
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
namespace openhod {
inline constexpr int kSoundPriority = THREAD_PRIORITY_TIME_CRITICAL;
inline int ThisThreadPriority() { return GetThreadPriority(GetCurrentThread()); }
inline bool SetThisThreadPriority(int priority) { return SetThreadPriority(GetCurrentThread(), priority) != 0; }
inline bool IsHigherPriority(int a, int b) { return a > b; }
}  // namespace openhod
#elif defined(__linux__)  // (Android too)
#include <sys/resource.h>
#include <sys/syscall.h>
#include <unistd.h>
namespace openhod {
inline constexpr int kSoundPriority = -16;
inline id_t ThisThreadId() { return static_cast<id_t>(syscall(SYS_gettid)); }
inline int ThisThreadPriority() { return getpriority(PRIO_PROCESS, ThisThreadId()); }
inline bool SetThisThreadPriority(int nice) { return setpriority(PRIO_PROCESS, ThisThreadId(), nice) == 0; }
inline bool IsHigherPriority(int a, int b) { return a < b; }
}  // namespace openhod
#else
namespace openhod {
inline constexpr int kSoundPriority = 0;
inline int ThisThreadPriority() { return 0; }
inline bool SetThisThreadPriority(int) { return false; }
inline bool IsHigherPriority(int, int) { return false; }
}  // namespace openhod
#endif

namespace openhod {
// Raises the calling thread to the sound's level if it is below it; true when it is there afterwards.
inline bool RaiseThisThreadForSound() {
  const int now = ThisThreadPriority();
  if (IsHigherPriority(kSoundPriority, now)) return SetThisThreadPriority(kSoundPriority);
  return now == kSoundPriority || IsHigherPriority(now, kSoundPriority);
}
// The same for a scope; the destructor gives the old priority back (a guest thread's stop unwinds as an exception).
class SoundPriorityScope {
 public:
  explicit SoundPriorityScope(bool on) : old_(ThisThreadPriority()) {
    raised_ = on && IsHigherPriority(kSoundPriority, old_) && SetThisThreadPriority(kSoundPriority);
  }
  ~SoundPriorityScope() {
    if (raised_) SetThisThreadPriority(old_);
  }
  SoundPriorityScope(const SoundPriorityScope&) = delete;
  SoundPriorityScope& operator=(const SoundPriorityScope&) = delete;

 private:
  int old_;
  bool raised_ = false;
};
}  // namespace openhod
