// OpenHoD online (F7.2): shared bits of the game-facing hooks (gamesock, XNet/XAM hooks, sessions, lobby).
#pragma once

#include <atomic>
#include <cstdint>
#include <filesystem>
#include <format>
#include <functional>
#include <string>
#include <vector>

#include <rex/logging/log_category.h>
#include <rex/ppc/hook.h>
#include <rex/xam/original_body.h>

#include "launch.h"
#include "privacy.h"
#include "vnet.h"

// The "[online]" lines in the game log. A text that comes from outside (a reason, a notice, a code, an address) goes through one of
// these, never straight to REXLOG: players post their logs in public (privacy.h).
#define ONLINE_LOG(...) REXLOG_INFO("[online] {}", ::online::privacy::Private(std::format(__VA_ARGS__)))
#define ONLINE_WARN(...) REXLOG_WARN("[online] {}", ::online::privacy::Private(std::format(__VA_ARGS__)))
#define ONLINE_ERROR(...) REXLOG_ERROR("[online] {}", ::online::privacy::Private(std::format(__VA_ARGS__)))

namespace online::game {

// Online is on for this start (--hod.online or HOD_ONLINE, and vnet started). Off: every hook passes the call to
// the SDK's own body (rex::xam::FindOriginalXAMBody), so an offline start is the stock v0.14 one.
inline bool Enabled() { return vnet::Started(); }

struct StartupInfo {
  std::string build;         // the game version ("2.04" with title update 2, else "1.04")
  std::vector<uint32_t> dlc;  // the enabled official DLC's numbers (harmony::EnabledOfficialDlc), never a mod package
  std::string fork_version;
  bool title_update = false;  // a title update 2 build: the mod host's hooks (R1's game taps among them) are in
  LaunchArgs args;           // the hod.* settings' texts ("" = not given)
  SavedOnline saved;         // the player's online.* settings (its `only` is set here, by UseSavedFromNow)
  std::function<void()> force_60fps;  // holds the frame rate at 60 for this start (online only)
  std::filesystem::path data_dir;  // the settings file's folder: always writable, the peer id's second place
  std::function<void(const std::string&)> screen;  // a notice on the screen: why this start got nowhere (any thread, once a start)
};

// Starts online when this start asks for it (after the DLC install: the admission compares the DLC set), and stops
// it at shutdown. With HOD_LAUNCH_ID (a Mod Loader start) it also serves the pipe (pipe.h).
void Startup(const StartupInfo& info);
void Shutdown();
// The title ended, its guest memory still there (UI thread, before the SDK unloads it): the sockets close, and what
// helper threads still do for the game (searches, QoS lookups) never writes again. Until the next Startup.
void TitleEnded();
// Before a title is loaded (harmonyrecomp_app.h CreateGameSource). At the SDK's "Restart" (after Exit Game, or a title
// that stopped) the process goes on with new guest memory: the last title's online game ends here, and its sockets,
// sessions and lookups are forgotten before the new title's memory is there. The first title of a process: nothing.
void NewLaunch();
namespace gamesock {
void NewLaunch();
}
namespace sessions {
void NewLaunch();
}
namespace hooks {
void NewLaunch();
}

// "Restart now" on the Online page: from the next launch in this process on, the saved online.* settings alone say how it
// goes online, not what the process was started with.
void UseSavedFromNow();

// For the game API (src/hod/api/api_pipe.h, OPENHOD_GAME_API.md §2.2): this start asked for online (hod.online or
// HOD_ONLINE not off, even when online then failed to start: a test token is dropped either way); the online
// authority while in a group (ApiInGroup: online started; ApiIsHost: this machine hosts its room, whose stage the host commands
// change, as spawn.h has it; in no room: the group). OpenHoD direct play
// refuses every request when StartRequested() (single player only).
bool StartRequested();
// In an online game, or on the way into one: false when none was asked for, it failed, or the player left it.
bool StillOnline();
bool ApiInGroup();
bool ApiIsHost();

}  // namespace online::game

// Calls the SDK's own body of an XAM export (the hook below replaced the symbol the game calls). Some exports have
// no body in the SDK, only a stub that logs and returns (XNetConnect, XNetGetConnectStatus, the key calls,
// XNetQosLookup in v0.14): for those r3 is left as it is, which is what that stub returns.
#define ONLINE_CALL_ORIGINAL(symbol)                                                             \
  do {                                                                                           \
    static PPCFunc* const online_original_ = ::rex::xam::FindOriginalXAMBody(#symbol);           \
    if (online_original_) {                                                                      \
      online_original_(ctx, base);                                                               \
    } else {                                                                                     \
      static std::atomic_flag online_warned_;                                                    \
      if (!online_warned_.test_and_set()) ONLINE_LOG("{}: the SDK has only a stub (offline)", #symbol); \
    }                                                                                            \
  } while (0)

// A hook that runs `function` (typed, as REX_HOOK) while online and the SDK's own body otherwise. The first offline
// call of each logs once ("offline: ... -> SDK"), so an offline boot shows which network calls the game makes.
#define ONLINE_HOOK(symbol, function)                                                    \
  REX_HOOK_RAW(symbol) {                                                                 \
    if (::online::game::Enabled()) {                                                     \
      ::rex::ppc::GuestToHostThunk<function>(ctx, base);                                 \
      return;                                                                            \
    }                                                                                    \
    static std::atomic_flag online_offline_logged_;                                      \
    if (!online_offline_logged_.test_and_set()) ONLINE_LOG("offline: {} -> SDK", #symbol); \
    ONLINE_CALL_ORIGINAL(symbol);                                                        \
  }

namespace online::game::gamesock {
// Last error set by a hook called from a non-guest thread (tests).
uint32_t HostLastError();
void TitleEnded();
void TitleLaunches();
}  // namespace online::game::gamesock

namespace online::game::hooks {
void TitleEnded();
void TitleLaunches();
}  // namespace online::game::hooks
