// OpenHoD: Discord Rich Presence and Join in the game (T-recomp-fork-discord-presence; HoD Tools
// docs/research/OPENHOD_DISCORD.md).
//
// With harmony.discord_presence on (the default; harmony.discord_app_id: OpenHoD's own application or another), the game
// talks to the Discord app through its local pipe (src/online/discord/discord_client.h; no Discord DLL):
//   - presence: "In the menus" / "In a stage", "Playing solo" / "Hosting online co-op" / "Online co-op", the party
//     size online, the time since the game started;
//   - needed mods: while others may join, the names of the mods the room's host refuses people without (vnet::ModTitles),
//     unless harmony.discord_mods is off;
//   - join: while in a friends or public Steam lobby that is not full (steam_session::Open), the activity carries the
//     lobby id as its join secret. A Discord friend's Join restarts their game with --hod.online=steam-join
//     --hod.join=<lobby> when it is offline and in the menus; in a stage or in another online game it shows a notice
//     instead (as Steam's own "Join game" does, steam_session.cpp);
//   - the game registers its command for discord-<app id> under HKCU\Software\Classes, so Discord can start it for a
//     friend who presses Join while the game is closed.
// Off: nothing is started, and the command an earlier start of this game registered is taken out again. No app id (a test's
// start): nothing at all.
#pragma once

#include <functional>
#include <string>
#include <utility>
#include <vector>

namespace online::game::discord_game {

struct Config {
  bool enabled = true;                               // harmony.discord_presence
  bool name_mods = true;                             // harmony.discord_mods
  std::string app_id;                                // harmony.discord_app_id
  bool own_command = true;                           // false (Start Instance 2 to 6): the command Discord starts stays the player's own game's
  // The data folders as the last start's mods want them written (hod/laststart.h): a restart into a room gets them, too.
  std::vector<std::pair<std::wstring, std::wstring>> folders;
  std::function<void(const std::string&)> notice;    // an on-screen notice (harmony::ui::PostNotice)
};

// At title launch, after online::game::Startup (again at an SDK title restart: the client is restarted).
void Start(const Config& config);
// At shutdown, before online::game::Shutdown.
void Stop();

}  // namespace online::game::discord_game
