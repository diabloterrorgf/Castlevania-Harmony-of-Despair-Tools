// harmonyrecomp - runtime fixes for the recompiled game code.
#pragma once

namespace rex::kernel {
class TitleRuntime;
}

namespace harmony {

// Replaces entries in the indirect-call table. Call after the title is loaded and before the guest
// starts (TitleApp::OnTitleLaunch). The 1 ms Windows timer resolution the v0.8 app set here
// (RaiseTimerResolution, GitHub issue #11) is set by the v0.14 SDK itself (rex::Init).
void InstallGameFixes(rex::kernel::TitleRuntime& title);

}  // namespace harmony
