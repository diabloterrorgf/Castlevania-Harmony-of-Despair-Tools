// OpenHoD online (F7.4): the pipe to the Mod Loader (docs/research/F7_ONLINE.md §9 in the HoD Tools repo).
//
// Served on src/hod/platform/localstream.h: the Windows named pipe \\.\pipe\hodfork-<n> (n = HOD_INSTANCE,
// missing = 1), or the Unix-domain socket hodfork-<n>.sock (off Windows, and on Windows with HOD_IPC=socket); this
// machine and this user only, one client at a time. UTF-8 JSON, one object per '\n' line, both ways. The client's
// first line must be {"hello": "<HOD_LAUNCH_ID>"} or it is
// dropped. Then the game sends the full online state on each change ({"online": {...}}), notices ({"notice": ...})
// and refusals ({"refused": ...}, a joiner's {"mods_differ": ...}); the client may send {"leave": true}
// and, to a Steam host, {"who": "friends"|"private"|"public"} (who can join from now on). F7.5: {"ctl": "<to>:<base64>"} both ways (ctl.h)
// and {"ctlfail": "<to>"} from the game.
//
// No SDK headers: unit-tested natively (src/online/tests/test_pipe.cpp).
#pragma once

#include <functional>
#include <string>

#include "../../hod/platform/localstream.h"

namespace online::game::pipe {

struct Config {
  hod::platform::local::Address address;     // AddressOf("hodfork", instance)
  std::string launch_id;                     // the hello the client must send
  std::function<std::string()> state;        // the {"online": {...}} line (no '\n'); polled about every 250 ms
  std::function<void()> on_leave;            // the client sent {"leave": true}
  std::function<void(const std::string&)> on_who;  // the client sent {"who": "<value>"}
  std::function<void(const std::string&)> on_ctl;  // the client sent {"ctl": "<value>"} (F7.5; the pipe thread)
  std::function<void()> on_poll;             // on the pipe thread after each read and every ~250 ms while helloed
};

// Starts the pipe thread. False with `error` when the pipe cannot be made (another process owns the name).
bool Start(const Config& config, std::string* error);
void Stop();

// Queued for the connected client (dropped when none is connected and helloed).
void Notice(const std::string& text);
void Refused(const std::string& reason);
// {"mods_differ": "<the host's mod_match.txt>"}: the host refused this player for its game mods (mesh/modmatch.h).
void HostMods(const std::string& list);
// A raw line for a client that said hello (dropped when none has, or when it stopped reading: 16 MB waiting). F7.5.
bool SendLine(const std::string& line);

// JSON text helpers (also used to build the state line).
std::string Quote(const std::string& text);  // a JSON string literal

// Reads one client line: true and the hello id when it is {"hello": "<id>"}; `leave` when it is {"leave": true}.
// Tolerant of spaces; anything else is neither.
bool ParseHello(const std::string& line, std::string* id);
bool ParseLeave(const std::string& line);
// {"<key>": "<string>"} with one member.
bool ParseStringMember(const std::string& line, const char* key, std::string* value);

}  // namespace online::game::pipe
