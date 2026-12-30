// OpenHoD game API: the core (HoD Map Editor docs/research/OPENHOD_GAME_API.md §2.2, §3.1, §3.3, §4.2-4.3, §6;
// row T-recomp-fork-api-core).
//
// Named, typed functions and events, declared once in api.toml (gen_api.py: the dispatch table kFunctions and the
// api.describe schema), answered from the model (model/model.h) inside the game:
//   - The drain point: the hook api_frame_end (hooks.toml) at the end of the game's per-frame update sub_82222C08,
//     which runs on every screen (title, menus, loading, stage). It runs under the bus owner "game api" (its own owner
//     lock): queued commands in arrival order, then queued reads (all of one drain see the same frame), then due
//     snapshots, then the events gathered since the last drain (scene_changed found there too).
//   - Armed only while needed: a connected client (Connect), a queued call, a snapshot or an event subscriber. With
//     none, every API hook has no subscriber (bus Armed false) and the game runs stock (§1.6, §6).
//   - Lock order (the behaviour engine's): the API lock is never taken while a game lock (the collision lock) is
//     held; a read that needs the collision lock (shapes) takes it inside the API lock, with a bounded wait.
//   - Events: spawn / remove from the entity table's handle allocate / free hooks, stage_start when the stage's chapter
//     is chosen (StageChosen), stage_end from the stage task's leave hook, scene_changed from the drain. Their handlers (owner "game api events") only append to a
//     list under a leaf lock; the drain posts them.
//   - Handles: {kind, index, generation} as "p:3:1" (player), "e:5:2" (enemy), "a:9:1" (other): the game's own entity
//     handle (generation << 16 | index), whose generation the game bumps on free (sub_825BE380). The API's handle
//     book mirrors the bump from the free hook while armed, so a freed handle reads stale at once; the entity table
//     (whose entry +0 holds the live handle) decides otherwise.
//   - In-flight counts for the owed measurement (§3.3): whether other workers are inside the stage task's update or
//     an enemy's think while the drain runs, logged as "openhod: api overlap ..." every kOverlapEvery drains while a
//     client is connected.
//
// Threads: Connect, Queue, Request, snapshots and event subscriptions may be called from any thread (the pipe's,
// a feature's). Callbacks run on the game worker that runs the drain, under the API lock: they must be quick and must
// not call back into the API's drain-side functions (ReadNow) or take a game lock.
#pragma once

#include <condition_variable>
#include <cstdint>
#include <functional>
#include <memory>
#include <mutex>
#include <string>
#include <vector>

#include "api_gen.h"
#include "json.h"
#include "model/model.h"

namespace hod::api {

// Who may call what (§2.2): a read grant only reads, control adds commands, test adds test commands.
enum class Grant : uint8_t { kRead, kControl, kTest };

// What the build says about itself (game.version, game.build). Set by the game glue at boot.
struct Identity {
  std::string openhod = "dev";     // the OpenHoD version line
  std::string build = "base";      // "tu2": title update 2 (the model's facts and the hooks hold for it)
  int mod_host_api = 0;
  std::vector<std::string> features;
  std::string (*save)() = nullptr;   // game.build's save (API 8): "real" | "scratch" (src/hod/play/scratch.h); null: "real"
};

// The game locks a read may need, given by the game glue (the behaviour engine's collision lock); null = none.
struct GameLocks {
  bool (*collision_lock)(double wait_ms) = nullptr;   // true: held (release with collision_unlock)
  void (*collision_unlock)() = nullptr;
  bool (*game_lock_held)() = nullptr;                 // the calling thread holds a game lock now
};

// A handler's answer: ok, or an error name with a detail.
struct Result {
  json::Value ok;
  std::string error;   // empty: ok
  std::string detail;
  std::string need;    // a "permission" error: the grant or online role it needs ("test", "host", "owner")

  static Result Ok(json::Value v) {
    Result r;
    r.ok = std::move(v);
    return r;
  }
  static Result Err(std::string error, std::string detail = {}) {
    Result r;
    r.error = std::move(error);
    r.detail = std::move(detail);
    return r;
  }
};

class HandleBook;

// The game's own functions, called by command handlers (T-recomp-fork-api-commands, §4.4) on the drain's game thread,
// given by the game glue (api_game.cpp: bh_guestcall.h on the thread's own register file); tests give a fake.
// call: guest function fn with r3.. = args (at most 8), f1 = *f1_in when given; *r3 and *f1_out its results (either may
// be null). False: not called (no such function, no game thread, no stack room). Null: commands that need a game
// function answer {"error": "unavailable", "detail": "guest calls"}.
struct StackWord {   // a word of the callee's stack arguments at the caller's sp + off (4..0xFC, aligned), big-endian
  uint8_t off;
  uint32_t value;
};
struct GuestCalls {
  bool (*call)(uint32_t fn, const uint64_t* args, int n, const double* f1_in, uint64_t* r3, double* f1_out) = nullptr;
  // As call, with up to 4 stack words the callee reads from its caller's frame (every other byte of sp+4..+0xFF reads
  // 0; T-recomp-fork-api-cast: 8244CA98 reads sp+92, +100, +108). Null: commands that need it answer "unavailable".
  bool (*call_stack)(uint32_t fn, const uint64_t* args, int n, const double* f1_in, const StackWord* words, int nwords,
                     uint64_t* r3) = nullptr;
  // Whether a guest address is a function call can run. Null: the address range of the game's own modules decides.
  bool (*runs)(uint32_t fn) = nullptr;
};
void SetGuestCalls(GuestCalls g);

// The online group's members as the fork's own online state holds them (online.members; src/online/game/members.h's
// cached map, given by the game glue): no guest reads. Null or an offline game: online.members answers [].
struct MemberInfo {
  int id = 0;          // the game's member id
  uint64_t xuid = 0;   // as the game holds it
  bool local = false;  // this PC's member
  bool host = false;   // the session's host
  int slot = -1;       // its player's slot in the stage (0-5), -1 outside a stage
};
void SetMembers(std::vector<MemberInfo> (*members)());

// What a handler reads through (api_reads.cpp). Valid only during the call (under the API lock).
inline constexpr double kCollisionWaitMs = 20.0;

struct Ctx {
  const model::Model* m = nullptr;
  const Identity* id = nullptr;
  const GameLocks* locks = nullptr;
  HandleBook* handles = nullptr;
  uint64_t frame = 0;
  double dt = 0;
  bool in_stage = false;
  void (*log)(const char* line) = nullptr;
  const GuestCalls* guest = nullptr;   // (commands: the game's own functions; null outside the drain)
  bool in_group = false;               // (the online authority says this game is in an online group now)
  std::vector<MemberInfo> (*members)() = nullptr;
  double collision_wait_left_ms = kCollisionWaitMs;   // (one budget per drain or ReadNow, across its shapes calls)
};

// The API's handle book: per entity-table index, the generation last seen allocated or freed while armed.
class HandleBook {
 public:
  static constexpr uint32_t kSize = 65536;
  HandleBook();
  void Clear();                         // (at each arm: what happened unarmed is unknown)
  void Alloc(uint32_t handle);          // the generation the handle holds
  void Free(uint32_t handle);           // its generation + 1 (as sub_825BE380 bumps the entry)
  bool Stale(uint32_t handle) const;    // seen freed or reused since: the handle is stale
  // The generation the book holds for an index (-1: none seen).
  int Generation(uint32_t index) const;

 private:
  std::unique_ptr<uint32_t[]> gen_;     // generation + 1 (0: none seen); relaxed atomics in the .cpp
};

// "p:3:1" for kind 'p', handle 0x00010003; ParseHandle undoes it (any kind letter); false for bad text.
std::string HandleText(char kind, uint32_t handle);
bool ParseHandle(const json::Value& v, uint32_t* handle);
// The kind letter of an entity's kind word (bit 0x2 player 'p', 0x4 enemy 'e', else 'a').
char KindLetter(uint32_t kind);

// A reply: {"ok": v, "frame": n} or {"error": e, "detail": d, "frame": n}.
using Callback = std::function<void(const json::Value& reply)>;

// A queued call's answer, for a caller that waits (Request).
struct Pending {
  std::mutex mu;
  std::condition_variable cv;
  bool done = false;
  json::Value reply;
  // Waits up to ms for the reply; true when it came.
  bool Wait(int ms);
};

inline constexpr int kMaxQueued = 4096;        // calls waiting for a drain; beyond, a call answers "busy"
inline constexpr int kMaxEvents = 8192;        // events gathered between two drains; beyond, counted as dropped
inline constexpr int kOverlapEvery = 600;      // drains between two "api overlap" lines (about 10 s at 60 fps)

// ---- set up (the game glue at boot; tests)
void Configure(const model::Model* m, Identity id, GameLocks locks, void (*log)(const char* line));

// The online authority (§2.2), given by the game glue (F7): while in_group() is true, a command declared online host
// runs only when is_host(), one declared owner only on a target this machine owns (its own local player; any other
// target needs the host); a test command never runs in a group (need "offline": test grants are for offline starts,
// §2.2). Checked at the drain point, before the handler; reads are never gated. Null = offline.
struct OnlineAuthority {
  bool (*in_group)() = nullptr;
  bool (*is_host)() = nullptr;
};
void SetOnline(OnlineAuthority a);
// The gate itself (the dispatch path runs it at the drain point; tests): "" when f may run now with these args, else
// the role it needs ("host", "owner" or "offline"). Reads the model (a target's local flag): call it on a game thread.
const char* OnlineNeed(const FunctionInfo& f, const json::Value& args);

// ---- clients (the pipe's connections, the measure client): a connected client keeps the API armed
int Connect();
void Disconnect(int client);
int ClientCount();

// ---- calls (any thread). Unknown names, refused grants and bad arguments answer at once on the calling thread; the
// rest is answered at the next drain point on a game worker. Returns a ticket (0: answered at once).
uint64_t Queue(const std::string& name, json::Value args, Grant grant, Callback cb);
std::shared_ptr<Pending> Request(const std::string& name, json::Value args, Grant grant = Grant::kControl);

// A batch (§3.2): every call is queued under one lock, so all of them run at the same drain point (commands first,
// in order, then the reads: every read sees the same frame). cb gets {"ok": [reply, ...], "frame": n} once all are
// answered (a refused call's reply is its error, in its place). At most kMaxBatch calls; a full queue answers "busy"
// for the whole batch.
inline constexpr int kMaxBatch = 256;
void QueueBatch(std::vector<std::pair<std::string, json::Value>> calls, Grant grant, Callback cb);

// A synchronous read for a caller already on a game thread at a hook (later: the behaviour engine's hod.*). Never
// while the caller holds a game lock ({"error": "locked"}); takes the API lock with a bounded wait ("busy").
json::Value ReadNow(const std::string& name, const json::Value& args);

// ---- snapshots: reads answered together every `every` drains until removed (cb gets {"snapshot": id, "frame": n,
// "data": {name: reply}}). Only reads. 0: refused (bad name, not a read, every < 1).
uint64_t AddSnapshot(std::vector<std::pair<std::string, json::Value>> want, int every, Callback cb);
bool RemoveSnapshot(uint64_t id);

// ---- events: cb gets {"event": name, "frame": n, "data": {...}} at each drain, in the order they happened.
uint64_t SubscribeEvents(Callback cb);
bool UnsubscribeEvents(uint64_t id);
// Adds an event for the next drain (any thread; the API's own hooks use it).
void PostEvent(Event e, json::Value data);
// The stage's chapter is chosen (the game glue, from the end of levelrules/stagekind.h Chosen: sub_82593438 has written
// the stage manager's +12, on the stage task's thread): posts stage_start, once a stage, while armed. Not at the task's
// enter (sub_82479490), where +12 is still -1 or the stage before's, so a client asking at once got no chapter
// (B-fork-level-script-stage-read-early's API side). A stage seen entered and left before this has no stage_end either.
void StageChosen();

// ---- direct play (src/hod/play): stage.play / restart / reload hand the request to it. Set once at title launch
// (play_game.cpp); null: those calls answer {"error": "unavailable", "detail": "direct play"}.
struct PlayArgs {
  enum class Kind : uint8_t { kPlay, kRestart, kReload } kind = Kind::kPlay;
  std::string chapter, character, difficulty;   // "" = not given
  std::string save;                             // stage.play: "real" | "scratch"; "" = this start's (API 8)
};
// "" when posted (*serial set), else why not.
using PlayPoster = std::string (*)(const PlayArgs& a, uint64_t* serial);
void SetPlayPoster(PlayPoster fn);
PlayPoster GetPlayPoster();

// ---- state
bool Armed();   // the API's hooks are subscribed
uint64_t Frame();

struct OverlapStats {
  uint64_t drains = 0;                 // drains in this period
  uint64_t stage_busy_drains = 0;      // drains that found another worker inside the stage task's update
  int stage_busy_max = 0;
  uint64_t enemy_busy_drains = 0;      // ... inside an enemy's think
  int enemy_busy_max = 0;
  uint64_t stage_updates = 0;          // stage task updates begun in this period (the brackets fire)
  uint64_t enemy_thinks = 0;
  int drain_threads = 0;               // distinct workers that ran the drain (since armed)
};
OverlapStats Overlap();   // this period's counts (the log line resets them)

// Test only: everything back to the start (unarmed, no clients, empty queues, counters 0).
void ResetForTest();

}  // namespace hod::api
