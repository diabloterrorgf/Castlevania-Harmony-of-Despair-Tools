// openhod: the clear request's latch (levelevents.h RequestClear; T-recomp-fork-stage-clear-command). Two flags and
// nothing else, so the game API's tests link it without the game, the model or the bus.
#include <atomic>

#include "levelevents.h"

namespace hod::levelevents {
namespace {
std::atomic<bool> g_request{false};   // a clear asked for, until the stage task enters or leaves
std::atomic<bool> g_started{false};   // this run's clear started (Clear saw the result nonzero)
std::atomic<bool> g_blocked{false};   // the running mode has no clear test (Survival; StageTick sets it each frame)
}  // namespace

bool RequestClear() {
  if (g_started.load(std::memory_order_acquire) || g_blocked.load(std::memory_order_acquire)) return false;
  return !g_request.exchange(true, std::memory_order_acq_rel);
}

bool ClearRequested() { return g_request.load(std::memory_order_acquire); }

void ClearStarted() { g_started.store(true, std::memory_order_release); }

void SetClearBlocked(bool blocked) {
  g_blocked.store(blocked, std::memory_order_release);
  if (blocked) g_request.store(false, std::memory_order_release);
}

void ResetClearRequest() {
  g_request.store(false, std::memory_order_release);
  g_started.store(false, std::memory_order_release);
}

}  // namespace hod::levelevents
