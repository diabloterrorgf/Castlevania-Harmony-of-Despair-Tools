// OpenHoD game API: the core (api.h): dispatch, the drain point, arming, events, handles, the in-flight counts.
// Game-free: guest memory comes through the model (model.h's Mem) and the hooks through the bus, so the offline test
// (src/hod/tests/test_api_core.cpp) runs it with a fake guest image and calls the generated hook functions itself.
#include "api.h"
#include "api_ext.h"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdarg>
#include <cstdio>
#include <exception>
#include <set>
#include <thread>
#include <utility>

#include <rex/platform/thread.h>

#include "../../crash_context.h"
#include "../bus.h"
#include "api_input.h"

namespace hod::api {

// ---- handles

HandleBook::HandleBook() : gen_(new uint32_t[kSize]) { Clear(); }

void HandleBook::Clear() {
  for (uint32_t i = 0; i < kSize; i++) std::atomic_ref<uint32_t>(gen_[i]).store(0, std::memory_order_relaxed);
}

void HandleBook::Alloc(uint32_t handle) {
  std::atomic_ref<uint32_t>(gen_[handle & 0xFFFFu]).store((handle >> 16) + 1, std::memory_order_relaxed);
}

void HandleBook::Free(uint32_t handle) {
  const uint32_t next = ((handle >> 16) + 1) & 0xFFFFu;   // (sub_825BE380: (handle & 0xFFFF0000) + 0x10000)
  std::atomic_ref<uint32_t>(gen_[handle & 0xFFFFu]).store(next + 1, std::memory_order_relaxed);
}

int HandleBook::Generation(uint32_t index) const {
  if (index >= kSize) return -1;
  const uint32_t g = std::atomic_ref<uint32_t>(gen_[index]).load(std::memory_order_relaxed);
  return g ? static_cast<int>(g - 1) : -1;
}

bool HandleBook::Stale(uint32_t handle) const {
  const int g = Generation(handle & 0xFFFFu);
  return g >= 0 && static_cast<uint32_t>(g) != (handle >> 16);
}

std::string HandleText(char kind, uint32_t handle) {
  char buf[32];
  std::snprintf(buf, sizeof buf, "%c:%u:%u", kind, handle & 0xFFFFu, handle >> 16);
  return buf;
}

bool ParseHandle(const json::Value& v, uint32_t* handle) {
  if (!v.is_string()) return false;
  const std::string& s = v.as_string();
  if (s.size() < 5 || s[1] != ':' || !(s[0] >= 'a' && s[0] <= 'z')) return false;
  uint64_t parts[2] = {0, 0};
  size_t i = 2;
  for (int k = 0; k < 2; k++) {
    const size_t start = i;
    while (i < s.size() && s[i] >= '0' && s[i] <= '9' && i - start < 6) parts[k] = parts[k] * 10 + (s[i++] - '0');
    if (i == start || parts[k] > 0xFFFF) return false;
    if (k == 0) {
      if (i >= s.size() || s[i] != ':') return false;
      i++;
    }
  }
  if (i != s.size()) return false;
  *handle = static_cast<uint32_t>(parts[1] << 16 | parts[0]);
  return *handle != 0;
}

char KindLetter(uint32_t kind) { return (kind & 0x2u) ? 'p' : (kind & 0x4u) ? 'e' : 'a'; }

bool Pending::Wait(int ms) {
  std::unique_lock<std::mutex> lock(mu);
  return cv.wait_for(lock, std::chrono::milliseconds(ms), [this] { return done; });
}

namespace {

// ---- state

struct Item {
  uint64_t ticket;
  int fn;
  json::Value args;
  Grant grant;
  Callback cb;
};

struct Snap {
  uint64_t id;
  std::vector<std::pair<int, json::Value>> want;
  int every;
  uint64_t start;
  Callback cb;
};

struct RawEvent {
  Event e;
  uint32_t handle;
  uint32_t kind;   // (remove: the kind read at the free; 0 unknown)
  json::Value data;
};

const model::Model& EmptyModel() {
  static const model::Model m(nullptr);   // (every read: absent)
  return m;
}

// The state with destructors lives on the heap and is never freed (as the bus's owners and chains): a game worker may
// still run an API hook (the drain, an alloc or a free) while the process exits, after file-scope objects are gone.
struct State {
  Identity id;
  GameLocks locks;
  HandleBook handles;
  std::mutex q_mu, ev_mu, arm_mu;
  std::vector<Item> queue;
  std::vector<int> clients;
  std::vector<Snap> snaps;
  std::vector<std::pair<uint64_t, Callback>> subs;
  std::vector<RawEvent> events;
  json::Value last_scene;
};
State& g_state = *new State;

std::atomic<const model::Model*> g_model{nullptr};
Identity& g_id = g_state.id;   // (set by Configure before the hooks can arm)
GameLocks& g_locks = g_state.locks;
std::atomic<void (*)(const char*)> g_log{nullptr};
HandleBook& g_handles = g_state.handles;

bus::Owner* g_drain_owner = nullptr;    // "game api": the drain and ReadNow run under its lock
bus::Owner* g_events_owner = nullptr;   // "game api events": the alloc / free / stage hooks (leaf handlers)
bus::Owner* g_span_owner = nullptr;     // "game api overlap": the brackets (gates only, no lock)

std::mutex& g_q_mu = g_state.q_mu;   // (a leaf: the queue, clients, snapshots and subscribers)
std::vector<Item>& g_queue = g_state.queue;
std::vector<int>& g_clients = g_state.clients;
int g_next_client = 1;
std::vector<Snap>& g_snaps = g_state.snaps;
std::vector<std::pair<uint64_t, Callback>>& g_subs = g_state.subs;
uint64_t g_next_ticket = 1;

std::mutex& g_ev_mu = g_state.ev_mu;   // (a leaf: the events gathered between drains)
std::vector<RawEvent>& g_events = g_state.events;
uint64_t g_events_dropped = 0;

std::mutex& g_arm_mu = g_state.arm_mu;   // (arm and disarm; the drain only try-locks it)
std::atomic<bool> g_armed{false};
int g_arm_lines = 0;   // (under g_arm_mu: the arm / disarm lines logged, the first few only)

std::atomic<uint64_t> g_frame{0};
std::atomic<bool (*)()> g_in_group{nullptr}, g_is_host{nullptr};   // (the online authority, SetOnline)
std::atomic<std::vector<MemberInfo> (*)()> g_members{nullptr};   // (SetMembers)
GuestCalls g_guest;                      // (SetGuestCalls: set at boot before any drain; tests set it between drains)
std::atomic<int> g_stage_state{-1};   // stage hooks while armed: 1 entered, 0 left, -1 not seen (presence decides)
// stage_start of the running stage while armed (the stage task's thread; reset at each arm): not seen (armed since its
// enter or none), entered (no stage_start yet), told (stage_start posted)
enum StageTold : int { kStageUnseen = 0, kStageEntered = 1, kStageTold = 2 };
std::atomic<int> g_stage_told{kStageUnseen};

// (drain-side state: under the drain owner's lock)
std::chrono::steady_clock::time_point g_last_drain{};
double g_dt = 0;
json::Value& g_last_scene = g_state.last_scene;
std::thread::id g_drain_threads[8];
int g_drain_thread_count = 0;

// ---- the in-flight counts (gates: no lock; a thread's bracket counts only within the arming that opened it)
std::atomic<uint32_t> g_epoch{1};
std::atomic<int> g_stage_inside{0}, g_enemy_inside{0};
std::atomic<uint64_t> g_stage_begins{0}, g_enemy_begins{0};
struct SpanState {
  uint32_t stage_epoch = 0, enemy_epoch = 0;   // the epoch the thread is inside at (0: not inside)
};
thread_local SpanState t_span;
thread_local bool t_in_drain = false;

struct Period {
  uint64_t drains = 0, stage_busy = 0, enemy_busy = 0;
  int stage_max = 0, enemy_max = 0;
  uint64_t stage_begins_at = 0, enemy_begins_at = 0;
} g_period;   // (under the drain owner's lock)

void Log(const char* format, ...) {
  auto* log = g_log.load(std::memory_order_acquire);
  if (!log) return;
  char line[640];
  va_list args;
  va_start(args, format);
  std::vsnprintf(line, sizeof line, format, args);
  va_end(args);
  log(line);
}

const model::Model& M() {
  const model::Model* m = g_model.load(std::memory_order_acquire);
  return m ? *m : EmptyModel();
}

void EnsureOwners() {
  static std::once_flag once;
  std::call_once(once, [] {
    g_drain_owner = bus::RegisterOwner("game api");
    g_events_owner = bus::RegisterOwner("game api events");
    g_span_owner = bus::RegisterOwner("game api overlap");
  });
}

int FindFn(const std::string& name) {
  for (int i = 0; i < kFunctionCount; i++)
    if (name == kFunctions[i].name) return i;
  return -1;
}

const char* TypeName(ArgType t) {
  switch (t) {
    case ArgType::kInt:
      return "int";
    case ArgType::kNumber:
      return "number";
    case ArgType::kString:
      return "string";
    case ArgType::kBool:
      return "bool";
    case ArgType::kHandle:
      return "handle";
    case ArgType::kArray:
      return "array";
    case ArgType::kObject:
      return "object";
    case ArgType::kId:
      return "id";
  }
  return "?";
}

bool TypeOk(ArgType t, const json::Value& v) {
  uint32_t h;
  switch (t) {
    case ArgType::kInt:
      return v.is_integer();
    case ArgType::kNumber:
      return v.is_number();
    case ArgType::kString:
      return v.is_string();
    case ArgType::kBool:
      return v.is_bool();
    case ArgType::kHandle:
      return ParseHandle(v, &h);
    case ArgType::kArray:
      return v.is_array();
    case ArgType::kObject:
      return v.is_object();
    case ArgType::kId:  // a number or a UUID's text (the handler resolves it: api_ext.h)
      return v.is_integer() || v.is_string();
  }
  return false;
}

// Checks a call's arguments against its declaration: "" when fine, else the detail of a "bad args" error.
std::string CheckArgs(const FunctionInfo& f, const json::Value& args) {
  if (!args.is_null() && !args.is_object()) return "args must be an object";
  for (size_t i = 0; i < args.size() && args.is_object(); i++) {
    bool declared = false;
    for (int k = 0; k < f.nargs; k++) declared = declared || args.keys()[i] == f.args[k].name;
    if (!declared) return "unknown arg '" + args.keys()[i] + "'";
  }
  for (int k = 0; k < f.nargs; k++) {
    const json::Value* v = args.Find(f.args[k].name);
    if (!v) {
      if (!f.args[k].optional) return std::string("missing arg '") + f.args[k].name + "'";
      continue;
    }
    if (!TypeOk(f.args[k].type, *v)) return std::string("arg '") + f.args[k].name + "' must be " + TypeName(f.args[k].type);
  }
  return {};
}

// "" when the grant may call the function, else the grant it needs.
const char* NeedGrant(const FunctionInfo& f, Grant g) {
  if (f.kind == Kind::kCommand && g == Grant::kRead) return "control";
  if (f.kind == Kind::kTest && g != Grant::kTest) return "test";
  return "";
}

json::Value ErrorReply(const std::string& error, const std::string& detail, uint64_t frame) {
  json::Value r = json::Value::Object();
  r.Set("error", error);
  if (!detail.empty()) r.Set("detail", detail);
  r.Set("frame", frame);
  return r;
}

// A permission refusal is logged once per name and reason (§2.2), so a looping tool doesn't flood the log.
void LogRefusalOnce(const std::string& name, const char* need) {
  static std::mutex* mu = new std::mutex;                       // (never freed: as the API's state)
  static auto* seen = new std::set<std::string>;
  {
    std::lock_guard<std::mutex> lock(*mu);
    if (seen->size() > 1024 || !seen->insert(name + "/" + need).second) return;
  }
  Log("openhod: api refused %s (needs %s)", name.c_str(), need);
}

json::Value ReplyOf(const Result& res, uint64_t frame) {
  if (!res.error.empty()) {
    json::Value r = ErrorReply(res.error, res.detail, frame);
    if (!res.need.empty()) r.Set("need", res.need);
    return r;
  }
  json::Value r = json::Value::Object();
  r.Set("ok", res.ok);
  r.Set("frame", frame);
  return r;
}

// Answers at once on the calling thread when the call can't be queued: "" when it can be.
json::Value Refusal(int fi, const std::string& name, const json::Value& args, Grant grant, bool* refused) {
  *refused = true;
  const uint64_t frame = g_frame.load(std::memory_order_relaxed);
  if (fi < 0) return ErrorReply("unknown", name, frame);
  const FunctionInfo& f = kFunctions[fi];
  if (const char* need = NeedGrant(f, grant); *need) {
    LogRefusalOnce(name, need);
    json::Value r = ErrorReply("permission", name, frame);
    r.Set("need", need);
    return r;
  }
  if (std::string bad = CheckArgs(f, args); !bad.empty()) return ErrorReply("bad args", bad, frame);
  *refused = false;
  return {};
}

// Whether the game's presence value means a stage. The stage task's enter sets 4 (sub_82479490); code of the stage's
// enemies and bosses then sets 5 (sub_822AD018, sub_8229CE08 and others), and it stays 5 until the stage is left.
bool PresenceInStage(const model::Model& m) {
  const auto presence = model::GameOf(m).presence();
  return presence && (*presence == 4 || *presence == 5);
}

bool InStage(const model::Model& m) {
  const int s = g_stage_state.load(std::memory_order_acquire);
  return s >= 0 ? s == 1 : PresenceInStage(m);
}

Ctx MakeCtx() {
  Ctx c;
  c.m = &M();
  c.id = &g_id;
  c.locks = &g_locks;
  // While unarmed (ReadNow with no client) the handle book and the stage hooks' state are from the last armed
  // period: the game's own table check (EntityOf) and presence decide instead.
  const bool armed = g_armed.load(std::memory_order_acquire);
  c.handles = armed ? &g_handles : nullptr;
  c.frame = g_frame.load(std::memory_order_relaxed);
  c.dt = g_dt;
  c.in_stage = armed ? InStage(*c.m) : PresenceInStage(*c.m);
  c.log = g_log.load(std::memory_order_acquire);
  c.guest = g_guest.call ? &g_guest : nullptr;
  auto* in_group = g_in_group.load(std::memory_order_acquire);
  c.in_group = in_group && in_group();
  c.members = g_members.load(std::memory_order_acquire);
  return c;
}

// Whether this machine owns a command's target in an online group: its "h" names one of this machine's own
// (local) players. Any other target (an enemy, a stage, none) is the host's.
bool OwnsTarget(const json::Value& args, const model::Model& m) {
  const json::Value* hv = args.is_object() ? args.Find("h") : nullptr;
  uint32_t h = 0;
  if (!hv || !ParseHandle(*hv, &h)) return false;
  for (uint32_t seat = 0; seat <= 5; seat++) {
    const model::PlayerView p = m.Player(seat);
    if (!p || !p.addr()) continue;
    const auto ph = model::EntityView(m, p.addr()).handle();
    if (!ph || *ph != h) continue;
    const auto local = p.is_local();
    return local && *local == 1;
  }
  return false;
}

}  // namespace

const char* OnlineNeed(const FunctionInfo& f, const json::Value& args) {
  if (f.kind == Kind::kRead) return "";
  auto* in_group = g_in_group.load(std::memory_order_acquire);
  if (!in_group || !in_group()) return "";
  if (f.kind == Kind::kTest) return "offline";   // (a test command never runs in a group, whatever its online row)
  if (f.online == Online::kAny) return "";
  auto* is_host = g_is_host.load(std::memory_order_acquire);
  const bool host = is_host && is_host();
  if (f.online == Online::kHost) return host ? "" : "host";
  if (OwnsTarget(args, M())) return "";
  return host ? "" : "owner";   // (a target no player of ours: the host's)
}

namespace {

// Runs one declared function (under the API lock). noted: the crash log's last calls list it (a snapshot's reads,
// every N frames, are left out so they do not push the mods' calls out of the ring).
Result RunCall(int fi, const json::Value& args, Ctx& c, bool noted_call = true) {
  const FunctionInfo& f = kFunctions[fi];
  if (const char* need = OnlineNeed(f, args); *need) {
    LogRefusalOnce(f.name, need);
    Result r = Result::Err("permission", std::string(f.name) + (std::string(need) == "offline"
                                                                     ? ": a test command, refused in an online group"
                                                                     : ": online, this machine is not the " + std::string(need)));
    r.need = need;
    return r;
  }
  for (int k = 0; k < f.nfields; k++) {
    if (!c.m->On(f.fields[k])) {
      const model::FieldInfo& i = model::Info(f.fields[k]);
      return Result::Err("unavailable", std::string(i.object) + "." + i.name);
    }
  }
  if (f.stage && !c.in_stage) return Result::Err("no stage");
  if (f.kind == Kind::kTest) Log("openhod: api test %s", f.name);
  // (the crash log's last calls, crash_context.h: noted until the handler returns)
  struct Noted {
    uint32_t token;
    ~Noted() { harmony::crashctx::End(token); }
  } noted{noted_call ? harmony::crashctx::Begin(harmony::crashctx::kApi, "api", f.name) : 0u};
  try {
    return f.handler(c, args);
  } catch (const rex::ThreadStop&) {   // (the title exits: the thread ends, bus.h)
    throw;
  } catch (const std::exception& e) {
    return Result::Err("internal", e.what());
  } catch (...) {
    return Result::Err("internal", f.name);
  }
}

void Deliver(const Callback& cb, const json::Value& reply) {
  if (!cb) return;
  try {
    cb(reply);
  } catch (...) {
    Log("openhod: api: a reply callback threw (ignored)");
  }
}

bool NeededLocked() {   // (under g_q_mu; held or masked pad buttons need the drain to count their frames)
  return !g_clients.empty() || !g_queue.empty() || !g_snaps.empty() || !g_subs.empty() || input::Active();
}

bool Needed() {
  std::lock_guard<std::mutex> lock(g_q_mu);
  return NeededLocked();
}

// ---- the hooks' handlers

bus::Result NoEffect(bus::HookCall&, void*) { return bus::Result::kContinue; }

bus::Result OnFrameEnd(bus::HookCall&, void*);

bus::Result OnAlloc(bus::HookCall& call, void*) {
  const uint32_t h = call.reg(0).u32;
  if (!h) return bus::Result::kContinue;
  g_handles.Alloc(h);
  std::lock_guard<std::mutex> lock(g_ev_mu);
  if (g_events.size() >= kMaxEvents) {
    g_events_dropped++;
  } else {
    g_events.push_back({Event::spawn, h, 0, {}});
  }
  return bus::Result::kContinue;
}

bus::Result OnFree(bus::HookCall& call, void*) {
  const uint32_t h = call.reg(1).u32;
  if (!h) return bus::Result::kContinue;
  // (the entry still holds the object here: sub_825BE380 clears it after its first instructions)
  const model::Model& m = M();
  uint32_t kind = 0;
  if (const uint32_t obj = m.EntityOf(h)) kind = model::EntityView(m, obj).kind().value_or(0) | 0x80000000u;
  g_handles.Free(h);
  std::lock_guard<std::mutex> lock(g_ev_mu);
  if (g_events.size() >= kMaxEvents) {
    g_events_dropped++;
  } else {
    g_events.push_back({Event::remove, h, kind, {}});
  }
  return bus::Result::kContinue;
}

// The task's enter does not know the chapter yet (StageChosen, api.h): stage_start waits for it.
bus::Result OnStageEnter(bus::HookCall&, void*) {
  g_stage_state.store(1, std::memory_order_release);
  g_stage_told.store(kStageEntered, std::memory_order_release);
  return bus::Result::kContinue;
}

bus::Result OnStageLeave(bus::HookCall&, void*) {
  // (a stage seen entered but left before its chapter was chosen: no stage_start, so no stage_end either)
  if (g_stage_told.exchange(kStageUnseen, std::memory_order_acq_rel) != kStageEntered)
    PostEvent(Event::stage_end, json::Value::Object());
  g_stage_state.store(0, std::memory_order_release);
  return bus::Result::kContinue;
}

// The brackets: counted in the gate (no lock, nothing but its own atomics and the thread's state); never open.
bool GateStageBegin(const bus::HookCall&, void*) {
  const uint32_t e = g_epoch.load(std::memory_order_acquire);
  if (t_span.stage_epoch != e) {
    t_span.stage_epoch = e;
    g_stage_inside.fetch_add(1, std::memory_order_relaxed);
    g_stage_begins.fetch_add(1, std::memory_order_relaxed);
  }
  return false;
}
bool GateStageEnd(const bus::HookCall&, void*) {
  if (t_span.stage_epoch && t_span.stage_epoch == g_epoch.load(std::memory_order_acquire))
    g_stage_inside.fetch_sub(1, std::memory_order_relaxed);
  t_span.stage_epoch = 0;
  return false;
}
bool GateEnemyBegin(const bus::HookCall&, void*) {
  const uint32_t e = g_epoch.load(std::memory_order_acquire);
  if (t_span.enemy_epoch != e) {
    t_span.enemy_epoch = e;
    g_enemy_inside.fetch_add(1, std::memory_order_relaxed);
    g_enemy_begins.fetch_add(1, std::memory_order_relaxed);
  }
  return false;
}
bool GateEnemyEnd(const bus::HookCall&, void*) {
  if (t_span.enemy_epoch && t_span.enemy_epoch == g_epoch.load(std::memory_order_acquire))
    g_enemy_inside.fetch_sub(1, std::memory_order_relaxed);
  t_span.enemy_epoch = 0;
  return false;
}

// ---- arming (under g_arm_mu)

void ArmLocked() {
  EnsureOwners();
  g_handles.Clear();
  g_stage_state.store(-1, std::memory_order_release);
  g_stage_told.store(kStageUnseen, std::memory_order_release);
  g_epoch.fetch_add(1, std::memory_order_acq_rel);
  g_stage_inside.store(0);
  g_enemy_inside.store(0);
  bus::Subscribe(HookId::ApiFrameEnd, g_drain_owner, 0, &OnFrameEnd);
  bus::Subscribe(HookId::EntityAlloc, g_events_owner, 0, &OnAlloc);
  bus::Subscribe(HookId::EntityFree, g_events_owner, 0, &OnFree);
  bus::Subscribe(HookId::StageEnter, g_events_owner, 1000, &OnStageEnter);
  bus::Subscribe(HookId::StageLeave, g_events_owner, 1000, &OnStageLeave);
  bus::Subscribe(HookId::StageUpdate, g_span_owner, -1000, &NoEffect, nullptr, &GateStageBegin);
  bus::Subscribe(HookId::StageUpdateEnd, g_span_owner, 0, &NoEffect, nullptr, &GateStageEnd);
  bus::Subscribe(HookId::EnemyThinkEnter, g_span_owner, -1000, &NoEffect, nullptr, &GateEnemyBegin);
  bus::Subscribe(HookId::EnemyThinkLeave, g_span_owner, 0, &NoEffect, nullptr, &GateEnemyEnd);
  g_armed.store(true, std::memory_order_release);
  if (g_arm_lines++ < 16) Log("openhod: api: armed (drain point and events hooks on)");
}

// From the drain handler only (Unsubscribe of the drain's own owner then does not wait for itself).
void DisarmLocked() {
  bus::Unsubscribe(g_span_owner);
  bus::Unsubscribe(g_events_owner);
  bus::Unsubscribe(g_drain_owner);
  g_armed.store(false, std::memory_order_release);
  if (g_arm_lines++ < 16) Log("openhod: api: disarmed (no client, call, snapshot or subscriber: stock)");
}

void EnsureArmed() {
  std::lock_guard<std::mutex> lock(g_arm_mu);
  if (!g_armed.load(std::memory_order_acquire) && Needed()) ArmLocked();
}

// ---- the drain

json::Value SceneNow(const Ctx& c) {
  json::Value s = json::Value::Object();
  const model::Model& m = *c.m;
  const auto presence = model::GameOf(m).presence();
  json::Value book;
  const model::MenuBookView b = model::UiOf(m).book_view();
  if (b) {
    book = json::Value::Object();
    const auto state = b.state();
    book.Set("state", state ? json::Value(*state) : json::Value());
    const auto slot = b.slot();
    std::optional<uint32_t> type;
    if (slot && *slot <= 3) type = b.page_view(*slot).type();
    book.Set("page_type", type ? json::Value(*type) : json::Value());
  }
  const auto msg = MsgboxState(m);
  const char* name = c.in_stage ? "stage" : (book.is_object() && !book.Find("page_type")->is_null()) ? "menu" : "other";
  s.Set("name", name);
  s.Set("in_stage", c.in_stage);
  s.Set("presence", presence ? json::Value(*presence) : json::Value());
  s.Set("book", std::move(book));
  s.Set("msgbox", msg ? json::Value(*msg) : json::Value());
  return s;
}

// The parts of a scene whose change is an event (not the message box state or the book's animation state).
json::Value SceneKey(const json::Value& s) {
  json::Value k = json::Value::Object();
  k.Set("name", *s.Find("name"));
  k.Set("presence", *s.Find("presence"));
  const json::Value* b = s.Find("book");
  k.Set("page_type", b && b->is_object() ? *b->Find("page_type") : json::Value());
  return k;
}

json::Value EventJson(const RawEvent& r, const Ctx& c) {
  json::Value data = r.data.is_null() ? json::Value::Object() : r.data;
  if (r.e == Event::spawn || r.e == Event::remove) {
    const model::Model& m = *c.m;
    uint32_t kind = 0;
    bool known = false;
    std::optional<std::string> kind_name;
    if (r.e == Event::remove) {
      known = r.kind & 0x80000000u;
      kind = r.kind & 0x7FFFFFFFu;
    } else if (const uint32_t obj = m.EntityOf(r.handle)) {
      const auto k = model::EntityView(m, obj).kind();
      known = k.has_value();
      kind = k.value_or(0);
      if (known && (kind & 0x4u) && !(kind & 0x2u)) kind_name = model::EnemyView(m, obj).record_view().name();
    }
    data.Set("h", HandleText(known ? KindLetter(kind) : 'a', r.handle));
    const char* text = !known ? (r.e == Event::spawn ? "gone" : "unknown")
                              : (kind & 0x2u) ? "player" : (kind & 0x4u) ? "enemy" : "actor";
    data.Set("kind", text);
    if (r.e == Event::spawn) data.Set("kind_name", kind_name ? json::Value(*kind_name) : json::Value());
  }
  json::Value ev = json::Value::Object();
  ev.Set("event", kEvents[static_cast<int>(r.e)].name);
  ev.Set("frame", c.frame);
  ev.Set("data", std::move(data));
  return ev;
}

void OverlapSample() {
  const int s = std::max(0, g_stage_inside.load(std::memory_order_relaxed));
  const int e = std::max(0, g_enemy_inside.load(std::memory_order_relaxed));
  g_period.drains++;
  if (s) g_period.stage_busy++;
  if (e) g_period.enemy_busy++;
  g_period.stage_max = std::max(g_period.stage_max, s);
  g_period.enemy_max = std::max(g_period.enemy_max, e);
  const auto me = std::this_thread::get_id();
  bool seen = false;
  for (int i = 0; i < g_drain_thread_count; i++) seen = seen || g_drain_threads[i] == me;
  if (!seen && g_drain_thread_count < 8) g_drain_threads[g_drain_thread_count++] = me;
}

OverlapStats OverlapNow() {
  OverlapStats o;
  o.drains = g_period.drains;
  o.stage_busy_drains = g_period.stage_busy;
  o.stage_busy_max = g_period.stage_max;
  o.enemy_busy_drains = g_period.enemy_busy;
  o.enemy_busy_max = g_period.enemy_max;
  o.stage_updates = g_stage_begins.load(std::memory_order_relaxed) - g_period.stage_begins_at;
  o.enemy_thinks = g_enemy_begins.load(std::memory_order_relaxed) - g_period.enemy_begins_at;
  o.drain_threads = g_drain_thread_count;
  return o;
}

void OverlapLog() {
  const OverlapStats o = OverlapNow();
  Log("openhod: api overlap drains=%llu stage_update_inside=%llu (max %d) enemy_think_inside=%llu (max %d) "
      "stage_updates=%llu enemy_thinks=%llu drain_threads=%d overlapped frame_end=%llu entity_alloc=%llu "
      "entity_free=%llu events_dropped=%llu",
      (unsigned long long)o.drains, (unsigned long long)o.stage_busy_drains, o.stage_busy_max,
      (unsigned long long)o.enemy_busy_drains, o.enemy_busy_max, (unsigned long long)o.stage_updates,
      (unsigned long long)o.enemy_thinks, o.drain_threads,
      (unsigned long long)bus::StatsOf(HookId::ApiFrameEnd).overlapped,
      (unsigned long long)bus::StatsOf(HookId::EntityAlloc).overlapped,
      (unsigned long long)bus::StatsOf(HookId::EntityFree).overlapped, [] {
        std::lock_guard<std::mutex> lock(g_ev_mu);
        return (unsigned long long)g_events_dropped;
      }());
  g_period = Period{};
  g_period.stage_begins_at = g_stage_begins.load(std::memory_order_relaxed);
  g_period.enemy_begins_at = g_enemy_begins.load(std::memory_order_relaxed);
}

void Drain() {
  const uint64_t frame = g_frame.fetch_add(1, std::memory_order_relaxed) + 1;
  const auto now = std::chrono::steady_clock::now();
  g_dt = g_last_drain.time_since_epoch().count() ? std::chrono::duration<double>(now - g_last_drain).count() : 0.0;
  g_last_drain = now;
  OverlapSample();
  input::Tick();   // (first: one frame of input.inject / suppress passed; a command below sets the next frames)
  Ctx c = MakeCtx();

  std::vector<Item> items;
  std::vector<Snap> snaps;
  std::vector<std::pair<uint64_t, Callback>> subs;
  bool client;
  {
    std::lock_guard<std::mutex> lock(g_q_mu);
    items.swap(g_queue);
    snaps = g_snaps;
    subs = g_subs;
    client = !g_clients.empty();
  }
  // (a drain that does not reach its end, as on a thread that is ending, still answers every call it took)
  struct Unanswered {
    std::vector<Item>& items;
    uint64_t frame;
    ~Unanswered() {
      for (Item& it : items)
        if (it.cb) Deliver(it.cb, ErrorReply("stopped", "the game stopped before the call was done", frame));
    }
  } unanswered{items, frame};
  // commands in arrival order, then reads (every read of this drain sees the same frame)
  for (int pass = 0; pass < 2; pass++) {
    for (Item& it : items) {
      const bool is_read = kFunctions[it.fn].kind == Kind::kRead;
      if (is_read != (pass == 1)) continue;
      const json::Value reply = ReplyOf(RunCall(it.fn, it.args, c), frame);
      Deliver(std::exchange(it.cb, nullptr), reply);
    }
  }
  // due snapshots
  for (const Snap& s : snaps) {
    if ((frame - s.start) % static_cast<uint64_t>(s.every)) continue;
    json::Value data = json::Value::Object();
    for (const auto& [fi, args] : s.want) data.Set(kFunctions[fi].name, ReplyOf(RunCall(fi, args, c, false), frame));
    json::Value out = json::Value::Object();
    out.Set("snapshot", s.id);
    out.Set("frame", frame);
    out.Set("data", std::move(data));
    Deliver(s.cb, out);
  }
  // the scene, then the events in the order they came
  const json::Value scene = SceneNow(c), key = SceneKey(scene);
  if (!g_last_scene.is_null() && key != g_last_scene) {
    json::Value d = json::Value::Object();
    d.Set("from", g_last_scene);
    d.Set("to", key);
    PostEvent(Event::scene_changed, std::move(d));
  }
  g_last_scene = key;
  std::vector<RawEvent> events;
  {
    std::lock_guard<std::mutex> lock(g_ev_mu);
    events.swap(g_events);
  }
  if (!subs.empty()) {
    for (const RawEvent& r : events) {
      const json::Value ev = EventJson(r, c);
      for (const auto& [id, cb] : subs) Deliver(cb, ev);
    }
  }
  if (client && g_period.drains >= static_cast<uint64_t>(kOverlapEvery)) OverlapLog();
  // nothing left to serve: back to stock (a call queued meanwhile arms again: EnsureArmed waits for g_arm_mu)
  std::unique_lock<std::mutex> arm(g_arm_mu, std::try_to_lock);
  if (arm.owns_lock() && g_armed.load(std::memory_order_acquire) && !Needed()) DisarmLocked();
}

bus::Result OnFrameEnd(bus::HookCall&, void*) {
  t_in_drain = true;
  try {
    Drain();
  } catch (const rex::ThreadStop&) {
    t_in_drain = false;
    throw;
  } catch (...) {
    t_in_drain = false;
    Log("openhod: api: the drain stopped by an error (this frame's calls may be unanswered)");
    return bus::Result::kContinue;   // (never throw into the bus: it would switch the API off)
  }
  t_in_drain = false;
  return bus::Result::kContinue;
}

}  // namespace

// ---- the public functions

void Configure(const model::Model* m, Identity id, GameLocks locks, void (*log)(const char* line)) {
  EnsureOwners();
  g_id = std::move(id);
  g_locks = locks;
  g_log.store(log, std::memory_order_release);
  g_model.store(m, std::memory_order_release);
}

int Connect() {
  int id;
  {
    std::lock_guard<std::mutex> lock(g_q_mu);
    id = g_next_client++;
    g_clients.push_back(id);
  }
  EnsureArmed();
  return id;
}

void Disconnect(int client) {
  std::lock_guard<std::mutex> lock(g_q_mu);
  g_clients.erase(std::remove(g_clients.begin(), g_clients.end(), client), g_clients.end());
  // (the next drain disarms when nothing else needs the API: a disarm never waits for a drain from here)
}

int ClientCount() {
  std::lock_guard<std::mutex> lock(g_q_mu);
  return static_cast<int>(g_clients.size());
}

uint64_t Queue(const std::string& name, json::Value args, Grant grant, Callback cb) {
  const int fi = FindFn(name);
  bool refused;
  json::Value at_once = Refusal(fi, name, args, grant, &refused);
  if (refused) {
    Deliver(cb, at_once);
    return 0;
  }
  uint64_t ticket;
  {
    std::lock_guard<std::mutex> lock(g_q_mu);
    if (g_queue.size() >= static_cast<size_t>(kMaxQueued)) {
      ticket = 0;
    } else {
      ticket = g_next_ticket++;
      g_queue.push_back({ticket, fi, std::move(args), grant, std::move(cb)});
    }
  }
  if (!ticket) {
    Deliver(cb, ErrorReply("busy", "the queue is full", g_frame.load(std::memory_order_relaxed)));
    return 0;
  }
  EnsureArmed();
  return ticket;
}

void SetGuestCalls(GuestCalls g) { g_guest = g; }
void SetMembers(std::vector<MemberInfo> (*members)()) { g_members.store(members, std::memory_order_release); }

void SetOnline(OnlineAuthority a) {
  g_in_group.store(a.in_group, std::memory_order_release);
  g_is_host.store(a.is_host, std::memory_order_release);
}

void QueueBatch(std::vector<std::pair<std::string, json::Value>> calls, Grant grant, Callback cb) {
  const uint64_t frame0 = g_frame.load(std::memory_order_relaxed);
  if (calls.empty() || calls.size() > static_cast<size_t>(kMaxBatch)) {
    Deliver(cb, ErrorReply("bad args", "a batch holds 1 to " + std::to_string(kMaxBatch) + " calls", frame0));
    return;
  }
  // The replies gather here; the last one in delivers the whole batch (on the drain's worker, or at once when every
  // call was refused).
  struct Gather {
    std::mutex mu;
    std::vector<json::Value> replies;
    size_t left = 0;
    uint64_t frame = 0;
    Callback cb;
  };
  auto g = std::make_shared<Gather>();
  g->replies.resize(calls.size());
  g->left = calls.size();
  g->frame = frame0;
  g->cb = std::move(cb);
  auto put = [g](size_t i, const json::Value& reply) {
    json::Value out;
    {
      std::lock_guard<std::mutex> lock(g->mu);
      g->replies[i] = reply;
      if (const json::Value* f = reply.Find("frame"); f && f->is_number())
        g->frame = std::max<uint64_t>(g->frame, static_cast<uint64_t>(f->as_int()));
      if (--g->left) return;
      json::Value list = json::Value::Array();
      for (auto& r : g->replies) list.Push(std::move(r));
      out = json::Value::Object();
      out.Set("ok", std::move(list));
      out.Set("frame", g->frame);
    }
    Deliver(g->cb, out);
  };
  std::vector<Item> items;
  std::vector<std::pair<size_t, json::Value>> refused_now;
  for (size_t i = 0; i < calls.size(); i++) {
    auto& [name, args] = calls[i];
    const int fi = FindFn(name);
    bool refused;
    json::Value at_once = Refusal(fi, name, args, grant, &refused);
    if (refused) {
      refused_now.emplace_back(i, std::move(at_once));
      continue;
    }
    items.push_back({0, fi, std::move(args), grant, [put, i](const json::Value& r) { put(i, r); }});
  }
  bool full = false;
  if (!items.empty()) {
    std::lock_guard<std::mutex> lock(g_q_mu);
    if (g_queue.size() + items.size() > static_cast<size_t>(kMaxQueued)) {
      full = true;
    } else {
      for (Item& it : items) {
        it.ticket = g_next_ticket++;
        g_queue.push_back(std::move(it));
      }
    }
  }
  if (full) {
    Deliver(g->cb, ErrorReply("busy", "the queue is full", frame0));
    return;
  }
  for (auto& [i, r] : refused_now) put(i, r);
  if (!items.empty()) EnsureArmed();
}

std::shared_ptr<Pending> Request(const std::string& name, json::Value args, Grant grant) {
  auto p = std::make_shared<Pending>();
  Queue(name, std::move(args), grant, [p](const json::Value& reply) {
    {
      std::lock_guard<std::mutex> lock(p->mu);
      p->reply = reply;
      p->done = true;
    }
    p->cv.notify_all();
  });
  return p;
}

json::Value ReadNow(const std::string& name, const json::Value& args) {
  const uint64_t frame = g_frame.load(std::memory_order_relaxed);
  if (g_locks.game_lock_held && g_locks.game_lock_held())
    return ErrorReply("locked", "a game lock is held: queue the read for the drain point", frame);
  const int fi = FindFn(name);
  if (fi >= 0 && kFunctions[fi].kind != Kind::kRead) return ErrorReply("not a read", name, frame);
  bool refused;
  json::Value at_once = Refusal(fi, name, args, Grant::kRead, &refused);
  if (refused) return at_once;
  EnsureOwners();
  struct Job {
    int fi;
    const json::Value* args;
    json::Value reply;
  } job{fi, &args, {}};
  const bool ran = bus::RunAsOwner(
      g_drain_owner,
      [](void* u) {
        auto* j = static_cast<Job*>(u);
        Ctx c = MakeCtx();
        j->reply = ReplyOf(RunCall(j->fi, *j->args, c), c.frame);
      },
      &job);
  if (!ran) return ErrorReply("busy", "the API lock stayed busy", frame);
  return job.reply;
}

uint64_t AddSnapshot(std::vector<std::pair<std::string, json::Value>> want, int every, Callback cb) {
  if (every < 1 || want.empty() || !cb) return 0;
  Snap s{0, {}, every, 0, std::move(cb)};
  for (auto& [name, args] : want) {
    const int fi = FindFn(name);
    if (fi < 0 || kFunctions[fi].kind != Kind::kRead || !CheckArgs(kFunctions[fi], args).empty()) return 0;
    for (const auto& [other, a] : s.want)
      if (other == fi) return 0;   // (one reply per name in "data")
    s.want.emplace_back(fi, std::move(args));
  }
  uint64_t id;
  {
    std::lock_guard<std::mutex> lock(g_q_mu);
    id = s.id = g_next_ticket++;
    s.start = g_frame.load(std::memory_order_relaxed) + 1;
    g_snaps.push_back(std::move(s));
  }
  EnsureArmed();
  return id;
}

bool RemoveSnapshot(uint64_t id) {
  std::lock_guard<std::mutex> lock(g_q_mu);
  const auto n = g_snaps.size();
  g_snaps.erase(std::remove_if(g_snaps.begin(), g_snaps.end(), [id](const Snap& s) { return s.id == id; }),
                g_snaps.end());
  return g_snaps.size() != n;
}

uint64_t SubscribeEvents(Callback cb) {
  if (!cb) return 0;
  uint64_t id;
  {
    std::lock_guard<std::mutex> lock(g_q_mu);
    id = g_next_ticket++;
    g_subs.emplace_back(id, std::move(cb));
  }
  EnsureArmed();
  return id;
}

bool UnsubscribeEvents(uint64_t id) {
  std::lock_guard<std::mutex> lock(g_q_mu);
  const auto n = g_subs.size();
  g_subs.erase(std::remove_if(g_subs.begin(), g_subs.end(), [id](const auto& s) { return s.first == id; }),
               g_subs.end());
  return g_subs.size() != n;
}

void PostEvent(Event e, json::Value data) {
  std::lock_guard<std::mutex> lock(g_ev_mu);
  if (g_events.size() >= kMaxEvents) {
    g_events_dropped++;
    return;
  }
  g_events.push_back({e, 0, 0, std::move(data)});
}

void StageChosen() {
  if (!g_armed.load(std::memory_order_acquire)) return;   // (unarmed: the game runs stock, nothing is gathered)
  if (g_stage_told.exchange(kStageTold, std::memory_order_acq_rel) == kStageTold) return;   // (once a stage)
  PostEvent(Event::stage_start, json::Value::Object());
}

bool Armed() { return g_armed.load(std::memory_order_acquire); }
uint64_t Frame() { return g_frame.load(std::memory_order_relaxed); }

OverlapStats Overlap() {
  EnsureOwners();
  OverlapStats o;
  bus::RunAsOwner(
      g_drain_owner, [](void* u) { *static_cast<OverlapStats*>(u) = OverlapNow(); }, &o);
  return o;
}

void ResetForTest() {
  EnsureOwners();
  {
    std::lock_guard<std::mutex> lock(g_arm_mu);
    bus::Unsubscribe(g_span_owner);
    bus::Unsubscribe(g_events_owner);
    bus::Unsubscribe(g_drain_owner);
    g_armed.store(false);
    g_arm_lines = 0;
  }
  {
    std::lock_guard<std::mutex> lock(g_q_mu);
    g_queue.clear();
    g_clients.clear();
    g_snaps.clear();
    g_subs.clear();
  }
  {
    std::lock_guard<std::mutex> lock(g_ev_mu);
    g_events.clear();
    g_events_dropped = 0;
  }
  SetOnline({});
  input::Clear();
  g_guest = {};
  g_members.store(nullptr);
  g_handles.Clear();
  g_frame = 0;
  g_stage_state = -1;
  g_stage_told = kStageUnseen;
  g_last_drain = {};
  g_dt = 0;
  g_last_scene = json::Value();
  g_drain_thread_count = 0;
  g_period = Period{};
  g_stage_begins = 0;
  g_enemy_begins = 0;
  g_stage_inside = 0;
  g_enemy_inside = 0;
  g_epoch.fetch_add(1);
}

}  // namespace hod::api
