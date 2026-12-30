// OpenHoD game API: the tools' pipe (api_pipe.h).
#include "api_pipe.h"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <deque>
#include <memory>
#include <mutex>
#include <system_error>
#include <thread>
#include <utility>
#include <vector>

#include "../platform/platform.h"

namespace hod::api::pipe {

using json::Value;
namespace local = hod::platform::local;

// ---- text helpers (game-free, no pipe)

namespace {

constexpr size_t kMaxTokenText = 4096;   // three tokens of at most 128 characters and a launch id

bool TokenText(const std::string& t) {
  if (t.size() < 16 || t.size() > 128) return false;
  for (unsigned char ch : t)
    if (!((ch >= 'A' && ch <= 'Z') || (ch >= 'a' && ch <= 'z') || (ch >= '0' && ch <= '9') || ch == '_' || ch == '-'))
      return false;
  return true;
}

// Constant-time equality (the time doesn't tell how much of a token was right).
bool SameSecret(const std::string& a, const std::string& b) {
  if (a.empty() || b.empty()) return false;
  const size_t n = std::max(a.size(), b.size());
  unsigned diff = static_cast<unsigned>(a.size() ^ b.size());
  for (size_t i = 0; i < n; i++) {
    const unsigned char x = i < a.size() ? static_cast<unsigned char>(a[i]) : 0;
    const unsigned char y = i < b.size() ? static_cast<unsigned char>(b[i]) : 0;
    diff |= static_cast<unsigned>(x ^ y);
  }
  return diff == 0;
}

void Wipe(std::string* s) {
  volatile char* p = s->data();
  for (size_t i = 0; i < s->size(); i++) p[i] = 0;
  s->clear();
}

}  // namespace

bool ParseTokens(std::string_view text, Tokens* out, std::string* error) {
  Value v;
  std::string err;
  if (!json::Parse(text, &v, &err, 4, 4096) || !v.is_object()) {
    if (error) *error = "the token text is not one JSON object";
    return false;
  }
  Tokens t;
  for (size_t i = 0; i < v.size(); i++) {
    const std::string& key = v.keys()[i];
    std::string* slot = key == "read" ? &t.read : key == "control" ? &t.control : key == "test" ? &t.test : nullptr;
    if (!slot) {
      if (error) *error = "unknown grant level '" + key + "'";
      return false;
    }
    if (!v[i].is_string() || !TokenText(v[i].as_string())) {
      if (error) *error = "the " + key + " token is not 16-128 characters of A-Z a-z 0-9 _ -";
      return false;
    }
    *slot = v[i].as_string();
  }
  if ((!t.read.empty() && (t.read == t.control || t.read == t.test)) ||
      (!t.control.empty() && t.control == t.test)) {
    if (error) *error = "two grant levels share a token";
    return false;
  }
  if (!t.Any()) {
    if (error) *error = "no token";
    return false;
  }
  *out = std::move(t);
  return true;
}

bool DropTestForOnline(Tokens* t, bool online_start) {
  if (!online_start || t->test.empty()) return false;
  Wipe(&t->test);
  return true;
}

bool ParseHello(std::string_view line, Hello* out) {
  Value v;
  std::string err;
  if (!json::Parse(line, &v, &err, 4, kMaxRequest) || !v.is_object()) return false;
  const Value* id = v.Find("hello");
  const Value* token = v.Find("token");
  if (!id || !id->is_string() || !token || !token->is_string()) return false;
  Hello h;
  h.id = id->as_string();
  h.token = token->as_string();
  if (const Value* c = v.Find("client")) {
    if (!c->is_string()) return false;
    h.client = c->as_string().substr(0, 64);
  }
  if (const Value* a = v.Find("api")) {
    if (!a->is_integer() || a->as_int() < 0 || a->as_int() > 1000000) return false;
    h.api = static_cast<int>(a->as_int());
  }
  *out = std::move(h);
  return true;
}

bool GrantOf(const Tokens& t, const std::string& token, Grant* out) {
  // (every comparison runs, whichever matches)
  const bool test = SameSecret(t.test, token);
  const bool control = SameSecret(t.control, token);
  const bool read = SameSecret(t.read, token);
  if (test) *out = Grant::kTest;
  else if (control) *out = Grant::kControl;
  else if (read) *out = Grant::kRead;
  return test || control || read;
}

Value GrantList(Grant g) {
  Value list = Value::Array();
  list.Push("read");
  if (g == Grant::kControl || g == Grant::kTest) list.Push("control");
  if (g == Grant::kTest) list.Push("test");
  return list;
}

bool ReadTokensFromHandle(const std::string& handle_text, Tokens* out, std::string* error, int timeout_ms) {
  std::string text;
  if (!local::ReadInheritedPipe(handle_text, kMaxTokenText, timeout_ms, &text, error)) return false;
  const bool ok = ParseTokens(text, out, error);
  Wipe(&text);
  return ok;
}

bool ReadTokensFromFile(const std::string& path, Tokens* out, std::string* launch_id, std::string* error) {
  std::string text;
  if (!local::TakePrivateFile(path, kMaxTokenText, &text, error)) return false;
  Value v;
  std::string err;
  const Value *id = nullptr, *tokens = nullptr;
  if (json::Parse(text, &v, &err, 4, kMaxTokenText) && v.is_object()) {
    id = v.Find("launch_id");
    tokens = v.Find("tokens");
  }
  Wipe(&text);
  if (!id || !id->is_string() || id->as_string().empty() || !tokens) {
    if (error) *error = "the token file is not {\"launch_id\": \"...\", \"tokens\": {...}}";
    return false;
  }
  std::string inner = json::Dump(*tokens);
  const bool ok = ParseTokens(inner, out, error);
  Wipe(&inner);
  if (ok) *launch_id = id->as_string();
  return ok;
}

// ---- the server

namespace {

constexpr int kPollMs = 250;
constexpr int kBehindPollMs = 5;            // while a client is behind (kHardQueueBytes)
constexpr size_t kSendPiece = 256 * 1024;   // one write at most: what a client takes shows after each
constexpr int kRefuseWriteMs = 1000;

enum class Lane { kReply, kSnapshot, kEvent };

struct SubRow {
  Value id;
  std::vector<std::string> events;
  Value filter;   // null or an object
};

struct Client {
  std::unique_ptr<local::Stream> stream;   // (its thread only)
  local::Signal wake{false};               // lines queued, or a hard close asked
  // (leaf lock: the queue and the subscriptions; taken by the drain's callbacks and the client's thread)
  std::mutex mu;
  std::deque<std::string> out;   // whole lines, each with its '\n'
  size_t out_bytes = 0;    // theirs
  size_t inflight = 0;     // bytes taken from out, not yet written
  uint64_t dropped_snap = 0, dropped_events = 0;
  bool closed = false;
  std::vector<SubRow> subs;
  // (the client's thread only)
  Grant grant = Grant::kRead;
  int core_client = 0;
  uint64_t core_sub = 0;
  std::vector<std::pair<Value, uint64_t>> snaps;   // the client's snapshot id -> the core's
  std::vector<std::shared_ptr<bool>> snap_live;
  std::vector<int> snap_sizes;     // (same order; false once unsnapshot answered: under mu)
  std::atomic<int> in_flight{0};   // calls queued and not answered yet (kMaxInFlight)
  int snap_reads = 0;               // reads over all its snapshots (kMaxSnapshotReads)
  std::atomic<bool> done{false};
};

struct Slot {
  std::thread thread;
  std::shared_ptr<Client> client;
};

struct State {
  std::mutex mu;   // (config, slots, stats)
  Config config;
  std::thread accept;
  std::vector<Slot> slots;
  Stats stats;
  std::atomic<bool> running{false};
  local::Signal stop{true};
};

State& S() {
  static State* s = new State();   // never destroyed (threads may still be ending at process exit)
  return *s;
}

void Log(const char* format, ...) {
  void (*log)(const char*);
  {
    std::lock_guard<std::mutex> lock(S().mu);
    log = S().config.log;
  }
  if (!log) return;
  char line[512];
  va_list args;
  va_start(args, format);
  std::vsnprintf(line, sizeof line, format, args);
  va_end(args);
  log(line);
}

void LogListener(const char* line) { Log("openhod: api pipe: %s", line); }

void Count(uint64_t Stats::*field) {
  std::lock_guard<std::mutex> lock(S().mu);
  (S().stats.*field)++;
}

// ---- lines into a client's queue (any thread)

// (under c.mu; the caller sets c.wake after unlocking)
void PushLocked(Client& c, std::string line, Lane lane) {
  if (c.closed) return;
  // (what waits already decides, not this line's size: any one line gets through to a client that keeps up)
  if (lane != Lane::kReply && c.out_bytes + c.inflight > kMaxQueueBytes) {
    (lane == Lane::kSnapshot ? c.dropped_snap : c.dropped_events)++;
    return;
  }
  uint64_t& dropped = lane == Lane::kSnapshot ? c.dropped_snap : c.dropped_events;
  if (lane != Lane::kReply && dropped && !line.empty() && line.back() == '}') {
    line.insert(line.size() - 1, ",\"dropped\":" + std::to_string(dropped));
    dropped = 0;
  }
  line += '\n';
  c.out_bytes += line.size();
  c.out.push_back(std::move(line));
}

void Push(Client& c, std::string line, Lane lane) {
  {
    std::lock_guard<std::mutex> lock(c.mu);
    PushLocked(c, std::move(line), lane);
  }
  c.wake.Set();
}

// {"id": id, <reply's keys>}
std::string ReplyLine(const Value* id, const Value& reply) {
  Value r = Value::Object();
  if (id) r.Set("id", *id);
  if (reply.is_object()) {
    for (size_t i = 0; i < reply.size(); i++) r.Set(reply.keys()[i], reply[i]);
  } else {
    r.Set("ok", reply);
  }
  return json::Dump(r);
}

Value Error(const std::string& error, const std::string& detail = {}) {
  Value e = Value::Object();
  e.Set("error", error);
  if (!detail.empty()) e.Set("detail", detail);
  e.Set("frame", Frame());
  return e;
}

void Reply(Client& c, const Value* id, const Value& reply) { Push(c, ReplyLine(id, reply), Lane::kReply); }

// A queued call's reply callback; it also gives back the call's place in the client's in-flight count.
Callback ReplyTo(const std::shared_ptr<Client>& c, const Value* id, int places = 1) {
  const bool has = id != nullptr;
  Value idv = id ? *id : Value();
  return [c, has, idv, places](const Value& reply) {
    c->in_flight.fetch_sub(places);
    Reply(*c, has ? &idv : nullptr, reply);
  };
}

// Takes n places of the client's in-flight calls; false (answered busy) beyond kMaxInFlight: one client can't fill
// the core's queue (kMaxQueued, shared by every client) or make one drain run thousands of its calls.
bool TakeInFlight(Client& c, const Value* id, int n) {
  if (c.in_flight.fetch_add(n) + n > kMaxInFlight) {
    c.in_flight.fetch_sub(n);
    Reply(c, id, Error("busy", "at most " + std::to_string(kMaxInFlight) + " calls waiting per client"));
    return false;
  }
  return true;
}

// ---- events: the client's filters, on the drain's worker (quick: names and a few equal checks)

bool FilterMatch(const Value& filter, const Value& data) {
  if (!filter.is_object()) return true;
  for (size_t i = 0; i < filter.size(); i++) {
    const Value* got = data.is_object() ? data.Find(filter.keys()[i]) : nullptr;
    if (!got) return false;
    const Value& want = filter[i];
    if (want.is_array()) {
      bool any = false;
      for (const Value& w : want.items()) any = any || w == *got;
      if (!any) return false;
    } else if (want != *got) {
      return false;
    }
  }
  return true;
}

void OnEvent(Client& c, const Value& ev) {
  const Value* name = ev.Find("event");
  const Value* data = ev.Find("data");
  if (!name || !name->is_string()) return;
  {
    // (matched and queued under one lock: no event line follows the reply to its unsub)
    std::lock_guard<std::mutex> lock(c.mu);
    if (c.closed) return;
    bool any = false;
    for (const SubRow& s : c.subs) {   // (one line per matching sub: each sub sees its own events)
      if (std::find(s.events.begin(), s.events.end(), name->as_string()) == s.events.end()) continue;
      if (!FilterMatch(s.filter, data ? *data : Value())) continue;
      Value line = ev;
      line.Set("sub", s.id);
      PushLocked(c, json::Dump(line), Lane::kEvent);
      any = true;
    }
    if (!any) return;
  }
  c.wake.Set();
}

// ---- the calls the pipe answers itself (the rest go to the core)

const Value& Schema() {
  static const Value* v = [] {
    auto* s = new Value;
    std::string err;
    json::Parse(kDescribeJson, s, &err, 64, std::string_view(kDescribeJson).size());
    return s;
  }();
  return *v;
}

bool FindId(const std::vector<std::pair<Value, uint64_t>>& v, const Value& id, size_t* at) {
  for (size_t i = 0; i < v.size(); i++)
    if (v[i].first == id) {
      *at = i;
      return true;
    }
  return false;
}

int FnIndex(const std::string& name) {
  for (int i = 0; i < kFunctionCount; i++)
    if (name == kFunctions[i].name) return i;
  return -1;
}

void DoSnapshot(const std::shared_ptr<Client>& c, const Value* id, const Value& args) {
  if (!id) return Reply(*c, nullptr, Error("bad args", "a snapshot needs an id (unsnapshot names it)"));
  size_t at;
  if (FindId(c->snaps, *id, &at)) return Reply(*c, id, Error("bad args", "a snapshot with this id runs already"));
  if (static_cast<int>(c->snaps.size()) >= kMaxSnapshots)
    return Reply(*c, id, Error("busy", "at most " + std::to_string(kMaxSnapshots) + " snapshots per client"));
  const Value* want = args.is_object() ? args.Find("want") : nullptr;
  const Value* every_v = args.is_object() ? args.Find("every") : nullptr;
  if (!want || !want->is_array() || want->size() == 0 || want->size() > 64)
    return Reply(*c, id, Error("bad args", "want: a list of 1 to 64 reads"));
  int every = 1;
  if (every_v) {
    if (!every_v->is_integer() || every_v->as_int() < 1 || every_v->as_int() > 3600)
      return Reply(*c, id, Error("bad args", "every: a whole number of frames, 1 to 3600"));
    every = static_cast<int>(every_v->as_int());
  }
  if (c->snap_reads + static_cast<int>(want->size()) > kMaxSnapshotReads)
    return Reply(*c, id, Error("busy", "at most " + std::to_string(kMaxSnapshotReads) +
                                           " reads over all of a client's snapshots"));
  std::vector<std::pair<std::string, Value>> list;
  for (const Value& w : want->items()) {
    std::string name;
    Value a;
    if (w.is_string()) {
      name = w.as_string();
    } else if (w.is_object() && w.Find("call") && w.Find("call")->is_string()) {
      name = w.Find("call")->as_string();
      if (const Value* wa = w.Find("args")) a = *wa;
    } else {
      return Reply(*c, id, Error("bad args", "a want is a read's name or {\"call\": name, \"args\": {...}}"));
    }
    const int fi = FnIndex(name);
    if (fi < 0) return Reply(*c, id, Error("unknown", name));
    if (kFunctions[fi].kind != Kind::kRead) return Reply(*c, id, Error("not a read", name));
    list.emplace_back(std::move(name), std::move(a));
  }
  const Value idv = *id;
  auto live = std::make_shared<bool>(true);
  const uint64_t core = AddSnapshot(std::move(list), every, [c, idv, live](const Value& snap) {
    Value line = Value::Object();
    line.Set("snapshot", idv);
    if (const Value* f = snap.Find("frame")) line.Set("frame", *f);
    if (const Value* d = snap.Find("data")) line.Set("data", *d);
    std::string text = json::Dump(line);
    {
      std::lock_guard<std::mutex> lock(c->mu);   // (a drain that began before the unsnapshot: its line is dropped)
      if (!*live) return;
      PushLocked(*c, std::move(text), Lane::kSnapshot);
    }
    c->wake.Set();
  });
  if (!core) return Reply(*c, id, Error("bad args", "a read's args do not fit its declaration, or a read repeats"));
  c->snaps.emplace_back(idv, core);
  c->snap_live.push_back(live);
  c->snap_reads += static_cast<int>(want->size());
  c->snap_sizes.push_back(static_cast<int>(want->size()));
  Value ok = Value::Object();
  ok.Set("snapshot", idv).Set("every", every);
  Value r = Value::Object();
  r.Set("ok", std::move(ok)).Set("frame", Frame());
  Reply(*c, id, r);
}

void DoUnsnapshot(Client& c, const Value* id, const Value& args) {
  const Value* which = args.is_object() ? args.Find("id") : nullptr;
  size_t at;
  if (!which || !FindId(c.snaps, *which, &at)) return Reply(c, id, Error("unknown", "no such snapshot"));
  {
    std::lock_guard<std::mutex> lock(c.mu);
    *c.snap_live[at] = false;
  }
  RemoveSnapshot(c.snaps[at].second);
  c.snaps.erase(c.snaps.begin() + static_cast<std::ptrdiff_t>(at));
  c.snap_live.erase(c.snap_live.begin() + static_cast<std::ptrdiff_t>(at));
  c.snap_reads -= c.snap_sizes[at];
  c.snap_sizes.erase(c.snap_sizes.begin() + static_cast<std::ptrdiff_t>(at));
  Value r = Value::Object();
  r.Set("ok", true).Set("frame", Frame());
  Reply(c, id, r);
}

void DoSub(const std::shared_ptr<Client>& c, const Value* id, const Value& args) {
  if (!id) return Reply(*c, nullptr, Error("bad args", "a sub needs an id (unsub names it)"));
  const Value* events = args.is_object() ? args.Find("events") : nullptr;
  const Value* filter = args.is_object() ? args.Find("filter") : nullptr;
  if (!events || !events->is_array() || events->size() == 0 || events->size() > 64)
    return Reply(*c, id, Error("bad args", "events: a list of 1 to 64 event names"));
  if (filter && !filter->is_null() && !filter->is_object())
    return Reply(*c, id, Error("bad args", "filter: an object {key: value or [values]}"));
  SubRow row;
  row.id = *id;
  row.filter = filter ? *filter : Value();
  for (const Value& e : events->items()) {
    bool known = false;
    for (int k = 0; k < kEventCount && e.is_string(); k++) known = known || e.as_string() == kEvents[k].name;
    if (!known) return Reply(*c, id, Error("unknown", e.is_string() ? e.as_string() : "an event name"));
    row.events.push_back(e.as_string());
  }
  Value refused;   // (answered after the lock: Reply takes c->mu itself)
  {
    std::lock_guard<std::mutex> lock(c->mu);
    bool dup = false;
    for (const SubRow& s : c->subs) dup = dup || s.id == *id;
    if (dup)
      refused = Error("bad args", "a sub with this id runs already");
    else if (static_cast<int>(c->subs.size()) >= kMaxSubs)
      refused = Error("busy", "at most " + std::to_string(kMaxSubs) + " subs per client");
    else
      c->subs.push_back(std::move(row));
  }
  if (!refused.is_null()) return Reply(*c, id, refused);
  if (!c->core_sub) c->core_sub = SubscribeEvents([c](const Value& ev) { OnEvent(*c, ev); });
  Value ok = Value::Object();
  ok.Set("sub", *id);
  Value r = Value::Object();
  r.Set("ok", std::move(ok)).Set("frame", Frame());
  Reply(*c, id, r);
}

void DoUnsub(Client& c, const Value* id, const Value& args) {
  const Value* which = args.is_object() ? args.Find("id") : nullptr;
  bool gone = false, none_left = false;
  {
    std::lock_guard<std::mutex> lock(c.mu);
    const auto n = c.subs.size();
    if (which)
      c.subs.erase(std::remove_if(c.subs.begin(), c.subs.end(), [&](const SubRow& s) { return s.id == *which; }),
                   c.subs.end());
    gone = c.subs.size() != n;
    none_left = c.subs.empty();
  }
  if (!gone) return Reply(c, id, Error("unknown", "no such sub"));
  if (none_left && c.core_sub) {
    UnsubscribeEvents(c.core_sub);
    c.core_sub = 0;
  }
  Value r = Value::Object();
  r.Set("ok", true).Set("frame", Frame());
  Reply(c, id, r);
}

void DoBatch(const std::shared_ptr<Client>& c, const Value* id, const Value& args) {
  if (!args.is_array() || args.size() == 0 || args.size() > static_cast<size_t>(kMaxBatch))
    return Reply(*c, id, Error("bad args", "a batch's args: a list of 1 to " + std::to_string(kMaxBatch) +
                                               " {\"call\": name, \"args\": {...}}"));
  std::vector<std::pair<std::string, Value>> calls;
  for (const Value& item : args.items()) {
    const Value* name = item.is_object() ? item.Find("call") : nullptr;
    if (!name || !name->is_string())
      return Reply(*c, id, Error("bad args", "a batch item is {\"call\": name, \"args\": {...}}"));
    const Value* a = item.Find("args");
    calls.emplace_back(name->as_string(), a ? *a : Value());
  }
  const int n = static_cast<int>(calls.size());
  if (!TakeInFlight(*c, id, n)) return;
  QueueBatch(std::move(calls), c->grant, ReplyTo(c, id, n));
}

// One line from a client that said hello. false: close the client.
bool HandleLine(const std::shared_ptr<Client>& c, const std::string& line) {
  Value v;
  std::string err;
  if (!json::Parse(line, &v, &err, 64, kMaxRequest) || !v.is_object()) {
    Reply(*c, nullptr, Error("bad json", err.empty() ? "not an object" : err));
    return true;
  }
  const Value* id = v.Find("id");
  if (id && !id->is_number() && !id->is_string()) {
    Reply(*c, nullptr, Error("bad call", "id: a number or a string"));
    return true;
  }
  std::string name;
  Value args;
  if (const Value* sub = v.Find("sub")) {   // (the short form: {"id": n, "sub": [...], "filter": {...}})
    name = "sub";
    args = Value::Object();
    args.Set("events", *sub);
    if (const Value* f = v.Find("filter")) args.Set("filter", *f);
  } else {
    const Value* call = v.Find("call");
    if (!call || !call->is_string()) {
      Reply(*c, id, Error("bad call", "a line is {\"id\": n, \"call\": name, \"args\": {...}}"));
      return true;
    }
    name = call->as_string();
    if (const Value* a = v.Find("args")) args = *a;
  }
  if (name == "batch") {
    DoBatch(c, id, args);
  } else if (name == "snapshot") {
    DoSnapshot(c, id, args);
  } else if (name == "unsnapshot") {
    DoUnsnapshot(*c, id, args);
  } else if (name == "sub") {
    DoSub(c, id, args);
  } else if (name == "unsub") {
    DoUnsub(*c, id, args);
  } else if (name == "api.describe") {   // (from the generated schema, at once: no drain point needed)
    Value r = Value::Object();
    r.Set("ok", Schema()).Set("frame", Frame());
    Reply(*c, id, r);
  } else {
    if (TakeInFlight(*c, id, 1)) Queue(name, std::move(args), c->grant, ReplyTo(c, id));
  }
  return true;
}

// The hello: the grant on success; false refuses (the caller answers and closes).
bool CheckHello(const std::string& line, Grant* grant, Hello* hello) {
  if (!ParseHello(line, hello)) return false;
  std::lock_guard<std::mutex> lock(S().mu);   // (compared in place: the secrets are not copied)
  const bool id_ok = SameSecret(S().config.launch_id, hello->id);
  const bool token_ok = GrantOf(S().config.tokens, hello->token, grant);
  return id_ok && token_ok;
}

void Refuse(local::Stream& stream, const char* why) {
  stream.WriteAll(json::Dump(Error("hello", why)) + "\n", kRefuseWriteMs);
  Count(&Stats::hellos_refused);
}

// The bytes on their way to a client (its thread only): a long line goes out in pieces.
struct Outgoing {
  std::string line;
  size_t at = 0;
};

// Moves the client's writing on: takes the next lines from its queue when the last are out, and starts the next piece.
// *moved: a piece ended (the client reads). *waiting: the bytes it has not taken yet. false: the client is gone.
bool Pump(Client& c, Outgoing& o, size_t* waiting, bool* moved) {
  const local::Io write = c.stream->PollWrite();
  if (write == local::Io::kGone) return false;
  const bool free = write == local::Io::kDone;
  std::string piece;
  {
    std::lock_guard<std::mutex> lock(c.mu);
    if (free && o.at) {
      *moved = true;
      c.inflight = o.line.size() - o.at;
    }
    if (free && o.at == o.line.size()) {
      o = {};
      while (!c.out.empty() && (o.line.empty() || o.line.size() + c.out.front().size() <= kSendPiece)) {
        c.out_bytes -= c.out.front().size();
        if (o.line.empty())
          o.line = std::move(c.out.front());
        else
          o.line += c.out.front();
        c.out.pop_front();
      }
      c.inflight = o.line.size();
    }
    *waiting = c.out_bytes + c.inflight;
  }
  if (!free || o.line.empty()) return true;
  piece = o.at == 0 && o.line.size() <= kSendPiece ? o.line : o.line.substr(o.at, kSendPiece);
  o.at += piece.size();
  return c.stream->Write(std::move(piece));
}

size_t Waiting(Client& c) {
  std::lock_guard<std::mutex> lock(c.mu);
  return c.out_bytes + c.inflight;
}

// Serves one connected client until it goes, says something wrong, or Stop().
void Serve(std::shared_ptr<Client> c) {
  auto& s = S();
  local::Stream& stream = *c->stream;
  std::string pending;
  size_t seen = 0;   // (pending's first bytes known to hold no '\n')
  Outgoing going;
  bool helloed = false;
  int stuck_ms;
  {
    std::lock_guard<std::mutex> lock(s.mu);
    stuck_ms = s.config.stuck_ms;
  }
  const auto connected_at = std::chrono::steady_clock::now();
  auto moved_at = connected_at;
  for (;;) {
    size_t waiting = 0;
    bool moved = false;
    if (!Pump(*c, going, &waiting, &moved)) break;
    const auto now = std::chrono::steady_clock::now();
    if (moved || waiting <= kHardQueueBytes) moved_at = now;
    if (waiting > kHardQueueBytes) {   // (it is behind: its next lines stay where they are until it has read some)
      if (now - moved_at > std::chrono::milliseconds(stuck_ms)) {
        Count(&Stats::closed_hard);
        Log("openhod: api pipe: closed a client that stopped reading (%zu bytes waited)", waiting);
        break;
      }
      if (s.stop.WaitMs(0)) break;
      c->wake.WaitMs(kBehindPollMs);   // (not stream.Wait: a line that has come would end it at once)
      continue;
    }
    bool close = false, too_long = false, behind = false;
    for (size_t nl; !close && (nl = pending.find('\n', seen)) != std::string::npos;) {
      if ((behind = Waiting(*c) > kHardQueueBytes)) break;
      std::string line = pending.substr(0, nl);
      pending.erase(0, nl + 1);
      seen = 0;
      if (!line.empty() && line.back() == '\r') line.pop_back();
      if (line.size() > kMaxRequest) {
        close = too_long = true;
        break;
      }
      if (line.empty()) continue;
      if (!helloed) {
        Hello hello;
        Grant grant = Grant::kRead;
        const bool ok = CheckHello(line, &grant, &hello);
        Wipe(&line);
        if (!ok) {
          Refuse(stream, "wrong launch id or token");
          Log("openhod: api pipe: refused a client (wrong hello, launch id or token)");
          close = true;
          break;
        }
        helloed = true;
        c->grant = grant;
        c->core_client = Connect();
        Value body = Value::Object();
        Value api = Value::Array();
        api.Push(kApiOldest).Push(kApiNewest);
        std::string version;
        {
          std::lock_guard<std::mutex> lock(s.mu);
          version = s.config.openhod;
        }
        body.Set("api", std::move(api)).Set("openhod", version).Set("grants", GrantList(grant));
        Value h = Value::Object();
        h.Set("hello", std::move(body));
        Push(*c, json::Dump(h), Lane::kReply);
        const char* level = grant == Grant::kTest ? "test" : grant == Grant::kControl ? "control" : "read";
        Log("openhod: api pipe: client '%s' (api %d) connected with grant %s", hello.client.c_str(), hello.api,
            level);
        Wipe(&hello.token);
        continue;
      }
      close = !HandleLine(c, line);
    }
    if (behind) continue;
    if (!close) seen = pending.size();
    too_long = too_long || pending.size() > kMaxRequest;   // (a line still coming is already too long)
    if (too_long) {
      // (never in the middle of a line that is going out: the next bytes would be read as its rest)
      if (stream.PollWrite() == local::Io::kDone && going.at == going.line.size())
        stream.WriteAll(json::Dump(Error("too long", "a request holds at most " + std::to_string(kMaxRequest) + " bytes")) +
                            "\n",
                        kRefuseWriteMs);
      Count(&Stats::closed_hard);
      Log("openhod: api pipe: closed a client: a request over %zu bytes", kMaxRequest);
    }
    if (close || too_long) break;
    if (Waiting(*c) && stream.PollWrite() == local::Io::kDone) continue;   // (answered meanwhile: send first)
    stream.Wait(s.stop, c->wake, kPollMs);
    if (s.stop.WaitMs(0)) break;
    if (stream.Read(&pending) == local::Io::kGone) break;
    if (!helloed && std::chrono::steady_clock::now() - connected_at > std::chrono::milliseconds(kHelloTimeoutMs)) {
      Refuse(stream, "no hello in time");
      break;
    }
  }
  // the client goes: its snapshots, subscription and core connection with it
  {
    std::lock_guard<std::mutex> lock(c->mu);
    c->closed = true;
    c->subs.clear();
    c->out.clear();
    c->out_bytes = c->inflight = 0;
  }
  for (const auto& [cid, core] : c->snaps) RemoveSnapshot(core);
  c->snaps.clear();
  c->snap_live.clear();
  if (c->core_sub) UnsubscribeEvents(c->core_sub);
  c->core_sub = 0;
  if (c->core_client) Disconnect(c->core_client);
  c->core_client = 0;
  c->stream.reset();   // (the client still reads what was written, then sees the end)
  Wipe(&pending);
  c->done.store(true);
}

// Joins the client threads that ended; the number still serving.
int Reap() {
  auto& s = S();
  std::vector<std::thread> ended;
  int alive = 0;
  {
    std::lock_guard<std::mutex> lock(s.mu);
    for (auto it = s.slots.begin(); it != s.slots.end();) {
      if (it->client->done.load()) {
        ended.push_back(std::move(it->thread));
        it = s.slots.erase(it);
      } else {
        ++it;
        alive++;
      }
    }
    s.stats.clients = alive;
  }
  for (auto& t : ended)
    if (t.joinable()) t.join();
  return alive;
}

void AcceptLoop(std::unique_ptr<local::Listener> listener) {
  auto& s = S();
  while (s.running.load()) {
    auto stream = listener->Accept(s.stop);
    Reap();
    if (!stream) continue;
    auto c = std::make_shared<Client>();
    c->stream = std::move(stream);
    if (!c->wake.ok()) continue;
    std::lock_guard<std::mutex> lock(s.mu);
    s.slots.push_back({std::thread(), c});
    try {
      s.slots.back().thread = std::thread(Serve, c);
    } catch (const std::system_error&) {   // (the system has no thread left: this client goes, the game doesn't)
      s.slots.pop_back();
      continue;
    }
    s.stats.clients = static_cast<int>(s.slots.size());
  }
}

}  // namespace

bool Start(const Config& config, std::string* error) {
  auto& s = S();
  Stop();
  if (config.launch_id.empty()) {
    if (error) *error = "no HOD_LAUNCH_ID: no client could say hello";
    return false;
  }
  if (!config.tokens.Any()) {
    if (error) *error = "no token: no client could say hello";
    return false;
  }
  if (!s.stop.ok()) {
    if (error) *error = "no stop signal";
    return false;
  }
  local::ListenOptions options;
  options.debug_shell = config.debug_shell;
  options.log = &LogListener;
  auto listener = local::Listen(config.address, options, error);
  if (!listener) return false;
  {
    std::lock_guard<std::mutex> lock(s.mu);
    s.config = config;
    s.stats = Stats{};
  }
  s.stop.Reset();
  s.running.store(true);
  s.accept = std::thread(AcceptLoop, std::move(listener));
  return true;
}

void Stop() {
  auto& s = S();
  if (!s.running.exchange(false)) return;
  s.stop.Set();
  if (s.accept.joinable()) s.accept.join();
  std::vector<Slot> slots;
  {
    std::lock_guard<std::mutex> lock(s.mu);
    slots.swap(s.slots);
    s.stats.clients = 0;
  }
  for (auto& slot : slots)
    if (slot.thread.joinable()) slot.thread.join();
  std::lock_guard<std::mutex> lock(s.mu);
  Wipe(&s.config.tokens.read);
  Wipe(&s.config.tokens.control);
  Wipe(&s.config.tokens.test);
}

bool Running() { return S().running.load(); }

Stats GetStats() {
  Reap();
  std::lock_guard<std::mutex> lock(S().mu);
  return S().stats;
}

}  // namespace hod::api::pipe
