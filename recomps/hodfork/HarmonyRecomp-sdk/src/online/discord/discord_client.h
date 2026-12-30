// OpenHoD: Discord Rich Presence and Join, the pipe client (T-recomp-fork-discord-presence; HoD Tools
// docs/research/OPENHOD_DISCORD.md). Windows only; no Discord DLL.
//
// One thread of its own: it finds Discord's pipe (discord-ipc-0 .. -9), sends the handshake, waits for READY,
// subscribes to ACTIVITY_JOIN, then asks `presence` about once a second and sends SET_ACTIVITY when the answer changed
// (at most one update per min_update_ms: Discord allows 5 per 20 s). An ACTIVITY_JOIN calls `on_join` with the secret,
// on this thread. When Discord is not running or the pipe closes, it tries again every retry_ms. Every pipe call has
// a timeout, so a hung Discord never holds the game: Stop() returns within about a second.
#pragma once

#include <cstdint>
#include <functional>
#include <string>

#include "discord_rpc.h"

namespace online::discord {

struct ClientConfig {
  std::string app_id;                                      // must pass ValidAppId
  std::wstring pipe_base = L"\\\\.\\pipe\\discord-ipc-";   // + 0 .. 9 (tests use their own)
  uint32_t pid = 0;                                        // this process (Discord ties the activity to it)
  std::function<Presence()> presence;                      // any thread-safe read; called on the client's thread
  std::function<void(const std::string& secret)> on_join;  // ACTIVITY_JOIN
  std::function<void(const std::string& line)> log;        // optional
  int poll_ms = 1000;
  int min_update_ms = 4000;
  int retry_ms = 15000;
  int io_timeout_ms = 2000;
};

// Starts the thread (a running client is stopped first). False when the app id is not valid.
bool StartClient(const ClientConfig& config);
// Stops the thread and closes the pipe (Discord drops the activity when the pipe closes).
void StopClient();
// The pipe is up and READY came (for tests and the log).
bool ClientReady();

}  // namespace online::discord
