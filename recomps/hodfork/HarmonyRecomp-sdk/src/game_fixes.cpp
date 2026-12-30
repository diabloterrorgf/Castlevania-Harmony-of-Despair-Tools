// harmonyrecomp - runtime fixes for the recompiled game code.

#include "game_fixes.h"

#include <atomic>
#include <cstdint>

#include <rex/kernel/heap.h>
#include <rex/kernel/title_runtime.h>
#include <rex/logging/log_category.h>
#include <rex/memory/endian.h>
#include <rex/ppc/context.h>

#if defined(_WIN32)
#include <windows.h>
#endif

namespace harmony {
namespace {

// _purecall of the game's CRT (sub_82738630 in version 1.04, sub_82754DC8 with
// title update 2): calls the purecall handler and then abort(). It is only
// reachable through vtables.
//
// In online co-op the network library dispatches finished asynchronous
// operations from a list (sub_82789358) on its own thread. Rarely an
// operation's object is already being destroyed on the game thread at that
// point, its vtable is the abstract base, and the completion call lands here -
// which ended a co-op round after ~15 minutes with an abort. The object is
// going away anyway, so the completion is dropped instead.
constexpr uint32_t kPureCallCandidates[] = {0x82738630, 0x82754DC8};

// The candidate that holds _purecall in the loaded executable: prologue
// mflr r12 / stw r12,-8(r1) / stwu r1,-96(r1), then li r3,25 (abort reason).
uint32_t FindPureCall(const rex::kernel::GuestAddressSpace& memory) {
  for (uint32_t address : kPureCallCandidates) {
    // Null for an address on no readable page (a module layout without this candidate).
    auto* code = memory.TryTranslateVirtual<const uint8_t*>(address);
    if (code && rex::memory::load_and_swap<uint32_t>(code) == 0x7D8802A6 &&
        rex::memory::load_and_swap<uint32_t>(code + 4) == 0x9181FFF8 &&
        rex::memory::load_and_swap<uint32_t>(code + 8) == 0x9421FFA0 &&
        rex::memory::load_and_swap<uint32_t>(code + 36) == 0x38600019) {
      return address;
    }
  }
  return 0;
}

void PureCallGuard(PPCContext& ctx, uint8_t* base) {
  (void)base;
  static std::atomic<int> count{0};
  int n = ++count;
  if (n <= 20 || n % 1000 == 0) {
    REXLOG_WARN("[fix] pure virtual call from {:08X} (object {:08X}) ignored ({} so far)",
                static_cast<uint32_t>(ctx.lr), ctx.r3.u32, n);
  }
}

}  // namespace

// Full speed without window focus (B-game-slow-unfocused, 2026-12-13). Windows 11 throttles a process whose window
// is not in front: once it is covered or minimized, the 1 ms timer resolution rex::Init asks for is ignored, so the
// SDK's guest vblank thread (graphics_system.cpp "GPU VSync": MarkVblank, then Sleep(1 ms)) and every guest
// KeDelayExecutionThread wake in 15.6 ms steps; a background process may also get EcoQoS (low clock, efficiency
// cores). The process opts out of both (control = EXECUTION_SPEED | IGNORE_TIMER_RESOLUTION, state = 0: never
// throttled), and of execution speed alone where Windows does not know the timer flag (Windows 10). The priority
// class is not touched. HOD_POWER_THROTTLE=default leaves Windows' choice (Game-sense's "before" case).
void KeepFullSpeedWithoutFocus() {
#if defined(_WIN32)
  char value[32] = {0};
  const DWORD n = GetEnvironmentVariableA("HOD_POWER_THROTTLE", value, sizeof value);
  if (n && n < sizeof value && !_stricmp(value, "default")) {
    REXLOG_INFO("[fix] power throttling: Windows' default (HOD_POWER_THROTTLE=default)");
    return;
  }
  constexpr ULONG kExecutionSpeed = 0x1;         // PROCESS_POWER_THROTTLING_EXECUTION_SPEED
  constexpr ULONG kIgnoreTimerResolution = 0x4;  // PROCESS_POWER_THROTTLING_IGNORE_TIMER_RESOLUTION
  for (const ULONG mask : {kExecutionSpeed | kIgnoreTimerResolution, kExecutionSpeed}) {
    PROCESS_POWER_THROTTLING_STATE state = {};
    state.Version = PROCESS_POWER_THROTTLING_CURRENT_VERSION;
    state.ControlMask = mask;
    state.StateMask = 0;
    if (SetProcessInformation(GetCurrentProcess(), ProcessPowerThrottling, &state, sizeof state)) {
      REXLOG_INFO("[fix] power throttling: opted out ({}): full speed and 1 ms timers without focus",
                  (mask & kIgnoreTimerResolution) ? "execution speed + timer resolution" : "execution speed only");
      return;
    }
  }
  REXLOG_WARN("[fix] power throttling: off (SetProcessInformation refused, error {})", GetLastError());
#endif
}

void InstallGameFixes(rex::kernel::TitleRuntime& title) {
  KeepFullSpeedWithoutFocus();
  // GetGuestHeap() is the title's GuestAddressSpace (TitleRuntime::GetGuestHeap returns
  // *state_->GetAddressSpace()); its SetFunction replaces an entry of a module's function table.
  // The recompiled functions were registered by TitleRuntime::Load, before OnTitleLaunch.
  auto& memory = static_cast<rex::kernel::GuestAddressSpace&>(title.GetGuestHeap());
  const uint32_t pure_call = FindPureCall(memory);
  if (!pure_call || !memory.SetFunction(pure_call, &PureCallGuard)) {
    REXLOG_WARN("[fix] could not install the _purecall guard");
  }
}

}  // namespace harmony
