// Full speed without focus (2026-12-13, B-game-slow-unfocused). Windows 11 slows a process whose window is not in
// front in two ways:
//  - IGNORE_TIMER_RESOLUTION: once the window is covered or minimized, the process's timeBeginPeriod(1) is no longer
//    honoured and every Sleep(1) lasts a full system tick (15.6 ms). The runtime's guest vblank thread
//    (rexglue-sdk src/graphics/graphics_system.cpp, "GPU VSync": MarkVblank then rex::thread::Sleep(1 ms)) and every
//    guest KeDelayExecutionThread (src/system/xthread.cpp XThread::Delay -> ::Sleep) then wake in 15.6 ms steps.
//  - EXECUTION_SPEED (EcoQoS): a background process may be run at low clock or on efficiency cores.
// Game-sense never takes window focus, so every test game ran throttled. The process opts out of both here, at boot,
// with SetProcessInformation(ProcessPowerThrottling, ControlMask = both, StateMask = 0): "never throttle". This is
// not a priority change (the priority class is untouched) and needs no rights beyond the process's own handle.
// HOD_POWER_THROTTLE=default leaves Windows' choice (the A/B "before" case of the fps kit). A Windows without the
// timer flag (Windows 10) refuses the pair: the opt-out is retried with EXECUTION_SPEED alone. Nothing fails the
// game: a refused call only logs.
#pragma once
#include <windows.h>
#include <cstring>

namespace powerqos {

constexpr ULONG kExecutionSpeed = 0x1;          // PROCESS_POWER_THROTTLING_EXECUTION_SPEED
constexpr ULONG kIgnoreTimerResolution = 0x4;   // PROCESS_POWER_THROTTLING_IGNORE_TIMER_RESOLUTION (Windows 11)
constexpr int kProcessPowerThrottling = 4;      // PROCESS_INFORMATION_CLASS ProcessPowerThrottling

struct State {   // PROCESS_POWER_THROTTLING_STATE
  ULONG version, control_mask, state_mask;
};

// ---- the pure part: HOD_POWER_THROTTLE's value -> opt out? (unset, empty or anything but "default": yes)
static bool wanted(const char* env) {
  return !(env && !_stricmp(env, "default"));
}

// Opts this process out of both kinds of throttling. Returns the mask that was applied (0: none).
static ULONG install(void (*logf)(const char*, ...)) {
  char v[32] = {0};
  DWORD n = GetEnvironmentVariableA("HOD_POWER_THROTTLE", v, sizeof v);
  if (!wanted(n && n < sizeof v ? v : nullptr)) {
    logf("power throttling: Windows' default (HOD_POWER_THROTTLE=default)");
    return 0;
  }
  typedef BOOL(WINAPI * SetInfo)(HANDLE, int, LPVOID, DWORD);
  SetInfo set = reinterpret_cast<SetInfo>(GetProcAddress(GetModuleHandleW(L"kernel32.dll"), "SetProcessInformation"));
  if (!set) {
    logf("power throttling: off (no SetProcessInformation on this Windows)");
    return 0;
  }
  const ULONG masks[2] = {kExecutionSpeed | kIgnoreTimerResolution, kExecutionSpeed};
  for (ULONG m : masks) {
    State s = {1, m, 0};   // (version 1; control = the kinds decided here, state 0 = not throttled)
    if (set(GetCurrentProcess(), kProcessPowerThrottling, &s, sizeof s)) {
      logf("power throttling: opted out (%s): full speed and 1 ms timers without focus",
           m & kIgnoreTimerResolution ? "execution speed + timer resolution" : "execution speed only");
      return m;
    }
  }
  logf("power throttling: off (SetProcessInformation refused, error %lu)", GetLastError());
  return 0;
}

}  // namespace powerqos
