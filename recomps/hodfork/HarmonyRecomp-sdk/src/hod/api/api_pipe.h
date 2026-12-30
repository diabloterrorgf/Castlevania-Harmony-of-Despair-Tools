// OpenHoD game API: the tools' pipe (HoD Map Editor docs/research/OPENHOD_GAME_API.md §2.2, §2.3, §3.2;
// row T-recomp-fork-api-pipe).
//
// Served on src/hod/platform/localstream.h: the Windows named pipe \\.\pipe\openhod-api-<n> (n = HOD_INSTANCE,
// missing = 1), next to the F7 pipe hodfork-<n>, or the Unix-domain socket openhod-api-<n>.sock (off Windows, and on
// Windows with HOD_IPC=socket). Both: one owner of the name, this machine and this user only, the same lines, hello,
// tokens and grants. Any number of clients at once, a thread each. UTF-8 JSON, one object per '\n' line both ways. A
// client's line holds at most kMaxRequest; the game's lines have no limit (API 32; before, an answer over 64 KiB came
// back as the error "too long").
//
// Hello: the client's first line, {"hello": "<HOD_LAUNCH_ID>", "token": "<t>", "client": "<name>", "api": n}.
// A wrong id or token (or no hello within 5 s) answers {"error": "hello"} and closes. The token decides the client's
// grant: each level (read, control, test) has its own token, made by the program that started the game and handed to
// it once at boot on an inherited pipe handle (ReadTokensFromHandle; a phone's debug build: ReadTokensFromFile), never
// on the command line or in the environment. A start with no control/test token serves read only; a test token on an online start is dropped at
// boot (DropTestForOnline). The answer: {"hello": {"api": [oldest, newest], "openhod": "<version>",
// "grants": ["read", ...]}}.
//
// Then (§3.2): {"id": 7, "call": "<name>", "args": {...}} -> {"id": 7, "ok": ..., "frame": n} or {"id": 7,
// "error": e, "detail": d, "frame": n}; "batch" (args: [{"call", "args"}, ...], one drain point, ok: [reply, ...]);
// "snapshot" (args {"want": [name | {"call", "args"}, ...], "every": N}: lines {"snapshot": <id>, "frame", "data":
// {name: reply}, "dropped": k} every N frames until "unsnapshot" {"id": <id>}); "sub" (args {"events": [...],
// "filter": {key: value | [values]}}, or the short form {"id": n, "sub": [...], "filter": {...}}: lines {"event",
// "frame", "data", "sub": <id>} until "unsub" {"id": <id>}); "api.describe" (the generated schema, answered at once).
// Everything else goes to the core's queue (api.h) with the client's grant, and is answered at the next drain point.
//
// Threads: one accept thread and one thread per client. They parse lines and call only the core's thread-safe queue
// functions (Queue, QueueBatch, AddSnapshot, SubscribeEvents, ...): they never touch game state or take a game, mod
// or API lock. The core's callbacks (on the drain's worker) only format a line and append it to the client's queue
// under a leaf lock. What waits for a slow client is bounded by what it asked for, not by an answer's size: while more
// than kMaxQueueBytes waits, its snapshot frames and events are dropped (counted in the next such line's "dropped");
// while more than kHardQueueBytes waits, no further line of it is taken (its calls already in flight, at most
// kMaxInFlight, are still answered), and when it then takes nothing for Config::stuck_ms it is closed. A line goes out
// in pieces, so a client that reads slowly is told from one that stopped. The game's frame never waits for a client.
//
// Game-free (the core and json.h only): unit-tested natively (src/hod/tests/test_api_pipe.cpp).
#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <string_view>

#include "../platform/localstream.h"
#include "api.h"

namespace hod::api::pipe {

inline constexpr size_t kMaxRequest = 64 * 1024;           // a client's line at most (without its '\n')
inline constexpr size_t kMaxQueueBytes = 1024 * 1024;      // while more waits: snapshots and events are dropped
inline constexpr size_t kHardQueueBytes = 4 * 1024 * 1024; // while more waits: the client's next lines wait too
inline constexpr int kMaxSnapshots = 16;                   // per client
inline constexpr int kMaxSubs = 16;                        // per client
inline constexpr int kMaxSnapshotReads = 64;               // per client, over all its snapshots (the drain's cost)
inline constexpr int kMaxInFlight = 256;                   // per client: calls queued and not answered yet
inline constexpr int kHelloTimeoutMs = 5000;

// The tokens of this start, one per grant level; empty = not granted.
struct Tokens {
  std::string read, control, test;
  bool Any() const { return !read.empty() || !control.empty() || !test.empty(); }
};

struct Config {
  hod::platform::local::Address address;   // AddressOf("openhod-api", instance)
  std::string launch_id;                   // HOD_LAUNCH_ID: the hello's id
  Tokens tokens;
  bool debug_shell = false;                // localstream.h ListenOptions (tokens from ReadTokensFromFile only)
  std::string openhod = "dev";             // the version in the hello answer
  int stuck_ms = 10000;                    // a client over kHardQueueBytes that takes nothing for this long is closed
  void (*log)(const char* line) = nullptr; // "openhod: api pipe: ..." lines
};

// The starter's token text: one JSON object {"read": "<t>", "control": "<t>", "test": "<t>"} (each optional).
// A token is 16-128 characters of [A-Za-z0-9_-]; two levels never share one. false + error otherwise.
bool ParseTokens(std::string_view text, Tokens* out, std::string* error);

// Reads the token text once from an inherited pipe handle whose number is `handle_text` (decimal or 0x hex), then
// closes the handle. Waits at most timeout_ms for the starter to write and close its end. Refuses a handle that is
// not a pipe. false + error when there is nothing usable (no tokens: the pipe is not served).
bool ReadTokensFromHandle(const std::string& handle_text, Tokens* out, std::string* error, int timeout_ms = 3000);

// The same text from a file of this user's, with the launch id beside it: {"launch_id": "...", "tokens": {...}} (an
// access file of HoD Tools' openhodapi.py). The file is deleted. For a phone's debug build, whose starter can't hand
// it a pipe or an environment: `run-as` writes the file into the app's own folder.
bool ReadTokensFromFile(const std::string& path, Tokens* out, std::string* launch_id, std::string* error);

// §2.2: a test token and an online start are refused together. Drops the test token on an online start; true when
// it dropped one (the caller logs it).
bool DropTestForOnline(Tokens* t, bool online_start);

// The hello line. false when it is not a JSON object with string "hello" and "token" (client and api optional).
struct Hello {
  std::string id, token, client;
  int api = 0;
};
bool ParseHello(std::string_view line, Hello* out);

// The grant a token proves (constant-time compares; the highest level whose token matches). false: none.
bool GrantOf(const Tokens& t, const std::string& token, Grant* out);
// The grant list of the hello answer: read; read, control; read, control, test.
json::Value GrantList(Grant g);

// Starts the accept thread. false + error when the pipe can't be made (another process owns the name), the launch
// id is empty or there is no token.
bool Start(const Config& config, std::string* error);
// Closes every client (their snapshots, subscriptions and core connections go) and stops the threads.
void Stop();
bool Running();

struct Stats {
  int clients = 0;               // connected now (said hello or not yet)
  uint64_t hellos_refused = 0;   // wrong id, token or line; timeouts
  uint64_t closed_hard = 0;      // closed for taking nothing with kHardQueueBytes waiting, or a line beyond kMaxRequest
};
Stats GetStats();

}  // namespace hod::api::pipe
