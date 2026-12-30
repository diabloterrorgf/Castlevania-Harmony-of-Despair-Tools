// OpenHoD game API in the running game (api.h over the live model, the hub's collision lock and the game log).
//   Boot      (the mod host's OnTitleLaunch, after the model's boot check) gives the core the live model, the
//             build's identity and the collision lock. Arms nothing: the API's hooks stay off until a client
//             connects or a call is queued. HOD_API_MEASURE=1 in the environment connects one in-process client for
//             the whole run, so the drain point and the "openhod: api overlap ..." lines run with no tool attached
//             (the owed overlap measurement, OPENHOD_GAME_API.md §3.3; a Game-sense kit reads the lines).
//   StartPipe (the app, after F7's online start decided this start's mode) serves the tools' pipe
//             (a named pipe, or a Unix-domain socket: api_pipe.h) when the start has a HOD_LAUNCH_ID and the starter
//             handed tokens on the inherited pipe named by HOD_API_TOKEN_PIPE (its handle number; the tokens
//             themselves never pass the command line or the environment). A phone's debug build: tokens and launch
//             id in the file HOD_API_TOKEN_FILE names, read once and deleted. A test token on an online start is
//             dropped and logged. Title update 2 builds only (the drain point's hook is compiled into those).
//   Shutdown  stops the pipe; logs the last overlap counts when a client was connected.
#pragma once

#include <string>
#include <vector>

namespace hod::api {

void Boot(const std::string& openhod_version, bool title_update, int mod_host_api,
          const std::vector<std::string>& features);
void Shutdown();

// online_start: this start asked for online (online::game::StartRequested). in_group / is_host: the F7 online
// authority for commands in a group (api.h OnlineAuthority).
// This start was handed a test token (a Game-sense start). The tokens are read now if they weren't yet.
bool TestStart();
void StartPipe(bool online_start, bool (*in_group)(), bool (*is_host)());

}  // namespace hod::api
