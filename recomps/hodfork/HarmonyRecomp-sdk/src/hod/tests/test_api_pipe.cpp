// OpenHoD game API: the tools' pipe, offline test (no game; row T-recomp-fork-api-pipe). The token text and its
// inherited handle, the hello (wrong launch id or token refused, the grant list), a test token dropped on an online
// start, a read token refused a command, batch (one frame), api.describe, snapshots and their drop count, unsnapshot,
// event subscriptions with filters, many clients at once, the line limit, the hello timeout, the online gate
// (host / owner) and the core's clients going with the pipe's. The core runs as in test_api_core.cpp: the test calls
// the generated drain hook itself. The server part runs over the named pipe and over the Unix-domain socket. Uses a name of its own (no clash with a running game).
// Build and run: src\hod\tests\run_tests.cmd.
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <map>
#include <memory>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

#if defined(_WIN32)
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#endif

#include "../api/api.h"
#include "../api/api_pipe.h"
#include "../bus.h"
#include "../hooks_gen.h"
#include "../platform/platform.h"

using namespace hod;
using namespace hod::api;
using namespace hod::api::model;
using json::Value;
namespace ap = hod::api::pipe;
namespace local = hod::platform::local;

static int g_fail, g_pass;
#define CHECK(c, ...)                          \
  do {                                         \
    if (c) {                                   \
      g_pass++;                                \
    } else {                                   \
      g_fail++;                                \
      std::printf("FAIL line %d: ", __LINE__); \
      std::printf(__VA_ARGS__);                \
      std::printf("\n");                       \
    }                                          \
  } while (0)

// ---- a small guest image: one player (seat 0, local) in the entity table (as test_api_core.cpp's)
class FakeMem final : public Mem {
 public:
  bool Read(uint32_t addr, void* out, uint32_t n) const override {
    std::lock_guard<std::mutex> lock(mu_);
    for (uint32_t k = 0; k < n; k++) {
      auto it = pages_.find((addr + k) >> 12);
      if (it == pages_.end()) return false;
      static_cast<uint8_t*>(out)[k] = it->second[(addr + k) & 0xFFF];
    }
    return true;
  }
  bool Write(uint32_t, const void*, uint32_t) const override { return false; }
  void Map(uint32_t addr, uint32_t n) {
    std::lock_guard<std::mutex> lock(mu_);
    for (uint64_t p = addr >> 12; p <= (uint64_t(addr) + n - 1) >> 12; p++) pages_[uint32_t(p)].resize(0x1000);
  }
  void U32(uint32_t a, uint32_t v) {
    Map(a, 4);
    std::lock_guard<std::mutex> lock(mu_);
    const uint8_t b[4] = {uint8_t(v >> 24), uint8_t(v >> 16), uint8_t(v >> 8), uint8_t(v)};
    for (uint32_t k = 0; k < 4; k++) pages_[(a + k) >> 12][(a + k) & 0xFFF] = b[k];
  }

 private:
  mutable std::mutex mu_;
  mutable std::map<uint32_t, std::vector<uint8_t>> pages_;
};

constexpr uint32_t kMgr = 0x40000000, kTable = 0x40001000, kPlayer = 0x40010000, kCharTab = 0x40040000,
                   kHandles = 0x40041000;
constexpr uint32_t kPlayerHandle = 0x00010003, kOtherHandle = 0x00010009;

static FakeMem g_mem;
static Model g_model(&g_mem);

static void Build() {
  for (int g = 0; g < kGlobalCount; g++) g_mem.Map(kGlobals[g].addr, kGlobals[g].span);
  g_mem.U32(Info(Global::entity_manager).addr, kMgr);
  g_mem.U32(kMgr + 0xAC, kTable);
  g_mem.U32(kMgr + 0xB0, kTable + 16 * 8);
  g_mem.Map(kTable, 16 * 8);
  g_mem.U32(kTable + 16 * 3, kPlayerHandle);
  g_mem.U32(kTable + 16 * 3 + 4, kPlayer);
  g_mem.Map(kPlayer, 0xC00);
  g_mem.U32(kPlayer + 4, kPlayerHandle);
  g_mem.U32(kPlayer + 8, 0x2);
  g_mem.U32(kPlayer + 0x930, 1);   // (this machine's player)
  g_mem.U32(Info(Global::char_table).addr, kCharTab);
  g_mem.U32(kCharTab + 0x14, kHandles);
  g_mem.Map(kHandles, 24);
  g_mem.U32(kHandles + 0, kPlayerHandle);
}

static std::mutex g_log_mu;
static std::vector<std::string> g_log;
static void TestLog(const char* line) {
  std::lock_guard<std::mutex> lock(g_log_mu);
  g_log.push_back(line);
}
static int LogCount(const char* part) {
  std::lock_guard<std::mutex> lock(g_log_mu);
  int n = 0;
  for (const auto& l : g_log) n += l.find(part) != std::string::npos;
  return n;
}

static void Drain() {
  PPCRegister r{};
  HodHook_api_frame_end(r);
}

// ---- a client
struct Cl {
  std::unique_ptr<local::Stream> t;
  std::string buf;
  void Close() { t.reset(); }
};

static local::Address g_address;   // (the transport under test)
static const std::string kLaunchId = "launch-0123456789abcdef";
static const std::string kRead = "read_token_0123456789abcdef", kControl = "control_token_0123456789ab",
                         kTest = "test_token_0123456789abcdefg";

static bool Open(Cl* c) {
  c->t = local::Connect(g_address, 5000);
  return c->t != nullptr;
}

static bool SendRaw(Cl* c, const std::string& text) { return c->t->WriteAll(text, 10000); }
static bool Send(Cl* c, const std::string& line) { return SendRaw(c, line + "\n"); }

// One line (draining the API between polls, as the game's frames would); "" when the server closed or after ms.
static std::string ReadLine(Cl* c, int ms = 3000, bool drain = true) {
  const auto t0 = std::chrono::steady_clock::now();
  for (;;) {
    if (size_t nl = c->buf.find('\n'); nl != std::string::npos) {
      std::string line = c->buf.substr(0, nl);
      c->buf.erase(0, nl + 1);
      return line;
    }
    const local::Io io = c->t->Read(&c->buf);
    if (io == local::Io::kGone) return "";
    if (io == local::Io::kDone) continue;
    if (std::chrono::steady_clock::now() - t0 > std::chrono::milliseconds(ms)) return "";
    if (drain) Drain();
    std::this_thread::sleep_for(std::chrono::milliseconds(1));
  }
}

static Value Parse(const std::string& line) {
  Value v;
  std::string err;
  json::Parse(line, &v, &err, 64, line.size());
  return v;
}

static Value ReadJson(Cl* c, int ms = 3000) { return Parse(ReadLine(c, ms)); }

// Reads lines until one with this id (snapshot / event lines in between are skipped).
static Value Reply(Cl* c, int id, int ms = 3000) {
  const auto t0 = std::chrono::steady_clock::now();
  while (std::chrono::steady_clock::now() - t0 < std::chrono::milliseconds(ms)) {
    const std::string line = ReadLine(c, ms);
    if (line.empty()) return Value();
    Value v = Parse(line);
    if (const Value* i = v.Find("id"); i && i->is_number() && i->as_int() == id) return v;
  }
  return Value();
}

static std::string Hello(const std::string& id, const std::string& token) {
  Value h = Value::Object();
  h.Set("hello", id).Set("token", token).Set("client", "test").Set("api", 1);
  return json::Dump(h);
}

// Reads until the answers with ids first, first + 1, ... (n of them) have come, each whole and in that order; how many.
static int Answers(Cl* c, int first, int n, size_t* bytes, int ms) {
  int got = 0;
  *bytes = 0;
  while (got < n) {
    const std::string line = ReadLine(c, ms);
    if (line.empty()) break;
    const Value v = Parse(line);
    const Value* id = v.Find("id");
    if (!id || !id->is_number()) continue;
    if (id->as_int() != first + got || !v.Find("ok")) break;
    *bytes += line.size();
    got++;
  }
  return got;
}

static bool Closed(Cl* c, int ms = 3000) {
  const auto t0 = std::chrono::steady_clock::now();
  while (std::chrono::steady_clock::now() - t0 < std::chrono::milliseconds(ms)) {
    if (c->t->Read(&c->buf) == local::Io::kGone) return true;
    std::this_thread::sleep_for(std::chrono::milliseconds(1));
  }
  return false;
}

static std::string Err(const Value& r) {
  const Value* e = r.Find("error");
  return e && e->is_string() ? e->as_string() : "";
}

// A client that said hello with a token; the hello answer in *answer.
static bool Connect(Cl* c, const std::string& token, Value* answer = nullptr) {
  if (!Open(c) || !Send(c, Hello(kLaunchId, token))) return false;
  Value a = ReadJson(c);
  if (answer) *answer = a;
  return a.Find("hello") != nullptr;
}

static void Setup() {
  ResetForTest();
  bus::ResetForTest();
  Identity id;
  id.openhod = "0.0-test";
  id.build = "tu2";
  Configure(&g_model, id, GameLocks{}, &TestLog);
}

// ---- 1. text
static void TestText() {
  ap::Tokens t;
  std::string err;
  CHECK(ap::ParseTokens("{\"read\": \"" + kRead + "\", \"control\": \"" + kControl + "\"}\n", &t, &err) &&
            t.read == kRead && t.control == kControl && t.test.empty(),
        "tokens parse: %s", err.c_str());
  CHECK(!ap::ParseTokens("{\"read\": \"short\"}", &t, &err), "a short token is refused");
  CHECK(!ap::ParseTokens("{\"read\": \"" + kRead + "\", \"test\": \"" + kRead + "\"}", &t, &err),
        "two levels sharing a token are refused");
  CHECK(!ap::ParseTokens("{\"admin\": \"" + kRead + "\"}", &t, &err), "an unknown level is refused");
  CHECK(!ap::ParseTokens("read=" + kRead, &t, &err), "not JSON is refused");
  CHECK(!ap::ParseTokens("{}", &t, &err), "no token is refused");
  CHECK(!ap::ParseTokens("{\"read\": \"" + kRead + " x\"}", &t, &err), "a token with a space is refused");

  ap::Tokens all{kRead, kControl, kTest};
  ap::Tokens off = all;
  CHECK(!ap::DropTestForOnline(&off, false) && off.test == kTest, "an offline start keeps the test token");
  CHECK(ap::DropTestForOnline(&off, true) && off.test.empty() && off.control == kControl,
        "an online start drops the test token only");

  Grant g = Grant::kRead;
  CHECK(ap::GrantOf(all, kTest, &g) && g == Grant::kTest, "test token -> test");
  CHECK(ap::GrantOf(all, kControl, &g) && g == Grant::kControl, "control token -> control");
  CHECK(ap::GrantOf(all, kRead, &g) && g == Grant::kRead, "read token -> read");
  CHECK(!ap::GrantOf(all, kRead + "x", &g) && !ap::GrantOf(all, "", &g) && !ap::GrantOf(ap::Tokens{}, "", &g),
        "no other text grants anything (an empty token never matches)");
  CHECK(json::Dump(ap::GrantList(Grant::kControl)) == "[\"read\",\"control\"]", "grant list");

  ap::Hello h;
  CHECK(ap::ParseHello(Hello("id1", "tok"), &h) && h.id == "id1" && h.token == "tok" && h.client == "test" &&
            h.api == 1,
        "hello parses");
  CHECK(!ap::ParseHello("{\"hello\": \"id1\"}", &h), "an F7 hello (no token) is not an API hello");
  CHECK(!ap::ParseHello("{\"hello\": 5, \"token\": \"t\"}", &h), "a hello id must be a string");
  CHECK(!ap::ParseHello("not json", &h), "not JSON");
}

// ---- 2. tokens on an inherited pipe handle
static void TestTokenFile() {
  const std::filesystem::path p = std::filesystem::temp_directory_path() /
                                  ("openhod_tokens_" + std::to_string(hod::platform::ProcessId()) + ".json");
  auto put = [&](const std::string& text) {
    std::FILE* f = std::fopen(p.string().c_str(), "wb");
    std::fwrite(text.data(), 1, text.size(), f);
    std::fclose(f);
    std::filesystem::permissions(p, std::filesystem::perms::owner_read | std::filesystem::perms::owner_write);
  };
  ap::Tokens t;
  std::string id, err;
  put("{\"instance\": 1, \"launch_id\": \"" + kLaunchId + "\", \"tokens\": {\"read\": \"" + kRead + "\"}}");
  CHECK(ap::ReadTokensFromFile(p.string(), &t, &id, &err) && t.read == kRead && id == kLaunchId,
        "tokens and launch id from a file: %s", err.c_str());
  CHECK(!std::filesystem::exists(p), "the token file is deleted after the read");
  CHECK(!ap::ReadTokensFromFile(p.string(), &t, &id, &err), "no file: refused");
  put("{\"read\": \"" + kRead + "\"}");
  CHECK(!ap::ReadTokensFromFile(p.string(), &t, &id, &err), "a file without a launch id is refused");
  put("{\"launch_id\": \"x\", \"tokens\": {\"read\": \"short\"}}");
  CHECK(!ap::ReadTokensFromFile(p.string(), &t, &id, &err) && !std::filesystem::exists(p),
        "a bad token in a file is refused, the file deleted all the same");
  put(std::string(5000, ' '));
  CHECK(!ap::ReadTokensFromFile(p.string(), &t, &id, &err), "a file too long for tokens is refused");
  std::filesystem::remove(p);
}

#if defined(_WIN32)
static void TestTokenHandle() {
  HANDLE r = nullptr, w = nullptr;
  CHECK(CreatePipe(&r, &w, nullptr, 0), "CreatePipe");
  const std::string text = "{\"read\": \"" + kRead + "\", \"test\": \"" + kTest + "\"}\n";
  DWORD n = 0;
  WriteFile(w, text.data(), static_cast<DWORD>(text.size()), &n, nullptr);
  CloseHandle(w);
  ap::Tokens t;
  std::string err;
  CHECK(ap::ReadTokensFromHandle(std::to_string(reinterpret_cast<uintptr_t>(r)), &t, &err) && t.read == kRead &&
            t.test == kTest,
        "tokens from the handle: %s", err.c_str());
  CHECK(GetFileType(r) == FILE_TYPE_UNKNOWN, "the token handle is closed after the read");

  HANDLE ev = CreateEventW(nullptr, TRUE, FALSE, nullptr);
  CHECK(!ap::ReadTokensFromHandle(std::to_string(reinterpret_cast<uintptr_t>(ev)), &t, &err),
        "a handle that is not a pipe is refused");
  CHECK(WaitForSingleObject(ev, 0) == WAIT_TIMEOUT, "... and left open");
  CloseHandle(ev);
  CHECK(!ap::ReadTokensFromHandle("12abc", &t, &err) && !ap::ReadTokensFromHandle("", &t, &err),
        "a bad number is refused");

  CHECK(CreatePipe(&r, &w, nullptr, 0), "CreatePipe 2");
  WriteFile(w, text.data(), 10, &n, nullptr);   // (the starter never closes its end)
  CHECK(!ap::ReadTokensFromHandle(std::to_string(reinterpret_cast<uintptr_t>(r)), &t, &err, 200),
        "a starter that doesn't close its end: no tokens after the timeout");
  CloseHandle(w);
}

#endif

// ---- 3. the online gate (in the dispatch path; reads never gated)
static bool g_group = false, g_host = false;
static void TestOnlineGate() {
  Setup();
  const FunctionInfo host_cmd{"t.host", Kind::kCommand, 1, nullptr, 0, nullptr, 0, true, Online::kHost, nullptr};
  const FunctionInfo owner_cmd{"t.owner", Kind::kCommand, 1, nullptr, 0, nullptr, 0, false, Online::kOwner, nullptr};
  const FunctionInfo any_cmd{"t.any", Kind::kCommand, 1, nullptr, 0, nullptr, 0, false, Online::kAny, nullptr};
  const FunctionInfo read{"t.read", Kind::kRead, 1, nullptr, 0, nullptr, 0, false, Online::kAny, nullptr};
  Value mine = Value::Object();
  mine.Set("h", HandleText('p', kPlayerHandle));
  Value other = Value::Object();
  other.Set("h", HandleText('e', kOtherHandle));
  CHECK(!*OnlineNeed(host_cmd, Value()) && !*OnlineNeed(owner_cmd, other), "offline (no authority): all allowed");
  SetOnline({[] { return g_group; }, [] { return g_host; }});
  g_group = false;
  CHECK(!*OnlineNeed(host_cmd, Value()), "not in a group: allowed");
  g_group = true;
  g_host = false;
  CHECK(std::string(OnlineNeed(host_cmd, Value())) == "host", "in a group, not host: a host command needs host");
  CHECK(!*OnlineNeed(owner_cmd, mine), "an owner command on this machine's own (local) player: allowed");
  CHECK(std::string(OnlineNeed(owner_cmd, other)) == "owner", "an owner command on another's target: refused");
  CHECK(std::string(OnlineNeed(owner_cmd, Value())) == "owner", "an owner command without a target: refused");
  CHECK(!*OnlineNeed(any_cmd, Value()) && !*OnlineNeed(read, Value()), "any-commands and reads: allowed");
  g_host = true;
  CHECK(!*OnlineNeed(host_cmd, Value()) && !*OnlineNeed(owner_cmd, other), "the host: allowed");
  SetOnline({});
  g_group = g_host = false;
}

// ---- 4. the server
static void TestServer(const local::Address& address) {
  g_address = address;
  {
    std::lock_guard<std::mutex> lock(g_log_mu);
    g_log.clear();
  }
  Setup();
  ap::Tokens tokens{kRead, kControl, kTest};
  // (an online start: the test token goes before the pipe starts)
  CHECK(ap::DropTestForOnline(&tokens, true), "test token dropped");
  ap::Config cfg;
  cfg.address = address;
  cfg.launch_id = kLaunchId;
  cfg.tokens = tokens;
  cfg.openhod = "0.0-test";
  cfg.log = &TestLog;
  cfg.stuck_ms = 4000;
  std::string err;
  ap::Config none = cfg;
  none.tokens = {};
  CHECK(!ap::Start(none, &err), "no tokens: no pipe");
  CHECK(ap::Start(cfg, &err), "start: %s", err.c_str());
  {
    std::string why;
    CHECK(!local::Listen(address, {}, &why) && !why.empty(), "the name is ours: a second server can't take it");
  }

  // wrong hellos
  {
    Cl c;
    CHECK(Open(&c) && Send(&c, Hello("wrong-launch-id", kRead)), "open");
    CHECK(Err(ReadJson(&c)) == "hello" && Closed(&c), "a wrong launch id is refused and closed");
  }
  {
    Cl c;
    CHECK(Open(&c) && Send(&c, Hello(kLaunchId, kRead + "x")), "open");
    CHECK(Err(ReadJson(&c)) == "hello" && Closed(&c), "a wrong token is refused and closed");
  }
  {
    Cl c;
    CHECK(Open(&c) && Send(&c, Hello(kLaunchId, kTest)), "open");
    CHECK(Err(ReadJson(&c)) == "hello" && Closed(&c), "the dropped test token (online start) is refused");
  }
  {
    Cl c;
    CHECK(Open(&c) && Send(&c, "{\"hello\": \"" + kLaunchId + "\"}"), "open");
    CHECK(Err(ReadJson(&c)) == "hello" && Closed(&c), "an F7 hello without a token is refused");
  }
  CHECK(ap::GetStats().hellos_refused >= 4, "refusals counted");
  CHECK(LogCount("refused a client (wrong hello") >= 4, "refusals logged");

  // a read client
  Cl rd;
  Value answer;
  CHECK(Connect(&rd, kRead, &answer), "read client connects");
  {
    const Value* h = answer.Find("hello");
    CHECK(h && json::Dump(*h->Find("grants")) == "[\"read\"]" && h->Find("openhod")->as_string() == "0.0-test" &&
              json::Dump(*h->Find("api")) == "[" + std::to_string(kApiOldest) + "," + std::to_string(kApiNewest) + "]",
          "hello answer: %s", json::Dump(answer).c_str());
  }
  CHECK(ClientCount() == 1 && Armed(), "a client that said hello arms the core");
  Send(&rd, "{\"id\": 1, \"call\": \"game.mark\", \"args\": {\"text\": \"x\"}}");
  {
    Value r = Reply(&rd, 1);
    CHECK(Err(r) == "permission" && r.Find("need") && r.Find("need")->as_string() == "control",
          "a read token can't call a command: %s", json::Dump(r).c_str());
  }
  static bool first = true;   // (once per name for the whole run, whichever transport)
  CHECK(LogCount("openhod: api refused game.mark (needs control)") == (first ? 1 : 0),
        "the refusal is logged once per name");
  first = false;
  Send(&rd, "{\"id\": 2, \"call\": \"game.frame\"}");
  {
    Value r = Reply(&rd, 2);
    CHECK(r.Find("ok") && r.Find("ok")->Find("frame") && r.Find("frame"), "a read answers: %s", json::Dump(r).c_str());
  }
  Send(&rd, "{\"id\": 3, \"call\": \"api.describe\"}");
  {
    Value r = Reply(&rd, 3);
    const Value* ok = r.Find("ok");
    CHECK(ok && ok->Find("functions") && ok->Find("functions")->Find("game.frame") &&
              ok->Find("functions")->Find("game.mark")->Find("online")->as_string() == "any",
          "api.describe from the schema");
  }
  Send(&rd, "{\"id\": 4, \"call\": \"no.such\"}");
  CHECK(Err(Reply(&rd, 4)) == "unknown", "an unknown name");
  Send(&rd, "{\"id\": 5, \"call\": \"stage.size\"}");
  {
    const std::string e = Err(Reply(&rd, 5));
    CHECK(e == "no stage" || e == "unavailable", "stage.size outside a stage: %s", e.c_str());
  }
  Send(&rd, "{\"id\": 6, \"call\": \"player.get\", \"args\": {\"h\": \"p:9:1\"}}");
  {
    const std::string e = Err(Reply(&rd, 6));
    CHECK(e == "stale" || e == "unavailable", "player.get on a handle not in the table: %s", e.c_str());
  }
  Send(&rd, "this is not json");
  CHECK(Err(ReadJson(&rd)) == "bad json", "bad JSON answers, the client stays");
  // batch: one drain point
  Send(&rd, "{\"id\": 7, \"call\": \"batch\", \"args\": [{\"call\": \"game.frame\"}, {\"call\": \"game.version\"}, "
            "{\"call\": \"game.mark\", \"args\": {\"text\": \"y\"}}, {\"call\": \"game.frame\"}]}");
  {
    Value r = Reply(&rd, 7);
    const Value* ok = r.Find("ok");
    bool shape = ok && ok->is_array() && ok->size() == 4;
    CHECK(shape, "batch answers a list: %s", json::Dump(r).c_str());
    if (shape) {
      const Value* f0 = (*ok)[0].Find("frame");
      const Value* f3 = (*ok)[3].Find("frame");
      CHECK(f0 && f3 && *f0 == *f3 && (*ok)[1].Find("ok") && Err((*ok)[2]) == "permission",
            "batch reads share one frame; the refused command is its error in place");
    }
  }

  // a control client
  Cl ctl;
  CHECK(Connect(&ctl, kControl, &answer) &&
            json::Dump(*answer.Find("hello")->Find("grants")) == "[\"read\",\"control\"]",
        "control client");
  Send(&ctl, "{\"id\": 10, \"call\": \"game.mark\", \"args\": {\"text\": \"hello pipe\"}}");
  {
    Value r = Reply(&ctl, 10);
    CHECK(r.Find("ok") && r.Find("ok")->as_bool() && LogCount("openhod: api mark hello pipe") == 1,
          "a control token runs a command: %s", json::Dump(r).c_str());
  }

  // event subscriptions with a filter
  Send(&rd, "{\"id\": 20, \"sub\": [\"stage_start\"], \"filter\": {\"x\": [1, 3]}}");
  CHECK(Reply(&rd, 20).Find("ok") != nullptr, "sub (short form)");
  Send(&rd, "{\"id\": 21, \"call\": \"sub\", \"args\": {\"events\": [\"no_such_event\"]}}");
  CHECK(Err(Reply(&rd, 21)) == "unknown", "an unknown event name");
  {
    Value d2 = Value::Object(), d3 = Value::Object();
    d2.Set("x", 2);
    d3.Set("x", 3);
    PostEvent(Event::stage_start, d2);
    PostEvent(Event::stage_start, d3);
    Drain();
    int x2 = 0, x3 = 0;
    for (int i = 0; i < 20; i++) {
      const std::string line = ReadLine(&rd, 200);
      if (line.empty()) break;
      Value v = Parse(line);
      if (!v.Find("event")) continue;
      const Value* x = v.Find("data") ? v.Find("data")->Find("x") : nullptr;
      if (x && x->as_int() == 2) x2++;
      if (x && x->as_int() == 3 && v.Find("sub") && v.Find("sub")->as_int() == 20) x3++;
    }
    CHECK(x3 == 1 && x2 == 0, "the filter passes x=3 only (x2 %d, x3 %d)", x2, x3);
    Send(&ctl, "{\"id\": 22, \"call\": \"unsub\", \"args\": {\"id\": 20}}");
    CHECK(Err(Reply(&ctl, 22)) == "unknown", "another client can't drop my sub");
    Send(&rd, "{\"id\": 23, \"call\": \"unsub\", \"args\": {\"id\": 20}}");
    CHECK(Reply(&rd, 23).Find("ok") != nullptr, "unsub");
    PostEvent(Event::stage_start, d3);
    Drain();
    CHECK(ReadLine(&rd, 300).empty(), "no event after unsub");
    // overlapping subs: each gets its own line; a repeated sub id is refused (and the client keeps working)
    Send(&rd, "{\"id\": 24, \"sub\": [\"stage_end\"], \"filter\": {\"x\": 3}}");
    CHECK(Reply(&rd, 24).Find("ok") != nullptr, "sub 24");
    Send(&rd, "{\"id\": 25, \"sub\": [\"stage_end\"]}");
    CHECK(Reply(&rd, 25).Find("ok") != nullptr, "sub 25");
    Send(&rd, "{\"id\": 25, \"sub\": [\"stage_end\"]}");
    CHECK(Err(Reply(&rd, 25)) == "bad args", "a repeated sub id is refused");
    PostEvent(Event::stage_end, d3);
    Drain();
    int got24 = 0, got25 = 0;
    for (int i = 0; i < 10; i++) {
      Value v = Parse(ReadLine(&rd, 200));
      if (!v.Find("event")) break;
      got24 += v.Find("sub")->as_int() == 24;
      got25 += v.Find("sub")->as_int() == 25;
    }
    CHECK(got24 == 1 && got25 == 1, "both overlapping subs get the event (%d, %d)", got24, got25);
    Send(&rd, "{\"id\": 26, \"call\": \"unsub\", \"args\": {\"id\": 24}}");
    Send(&rd, "{\"id\": 27, \"call\": \"unsub\", \"args\": {\"id\": 25}}");
    CHECK(Reply(&rd, 26).Find("ok") && Reply(&rd, 27).Find("ok"), "unsub both");
  }
  // calls in flight per client are bounded (one client can't fill the core's queue)
  {
    std::string many;
    for (int i = 0; i < 300; i++) many += "{\"id\": " + std::to_string(1000 + i) + ", \"call\": \"game.frame\"}\n";
    SendRaw(&rd, many);
    int ok = 0, busy = 0;
    for (int i = 0; i < 300; i++) {
      Value v = Parse(ReadLine(&rd, 3000));
      if (!v.Find("id")) break;
      ok += v.Find("ok") != nullptr;
      busy += Err(v) == "busy";
    }
    CHECK(ok + busy == 300 && busy >= 1 && ok >= ap::kMaxInFlight, "in-flight bound: %d ok, %d busy", ok, busy);
  }

  // snapshots: a client that doesn't read loses frames, counted in the next line's "dropped"
  Send(&rd, "{\"id\": 30, \"call\": \"snapshot\", \"args\": {\"want\": [\"game.mark\"]}}");
  CHECK(Err(Reply(&rd, 30)) == "not a read", "a snapshot of a command is refused");
  Send(&rd, "{\"id\": 31, \"call\": \"snapshot\", \"args\": {\"want\": [\"game.frame\", \"game.version\", "
            "\"game.build\", \"game.scene\", {\"call\": \"save.owned\", \"args\": {\"item\": 5}}], \"every\": 1}}");
  {
    Value r = Reply(&rd, 31);
    CHECK(r.Find("ok") && r.Find("ok")->Find("snapshot")->as_int() == 31, "snapshot: %s", json::Dump(r).c_str());
    for (int i = 0; i < 6000; i++) Drain();   // (about 2.5 MiB of snapshot lines, none read)
    uint64_t dropped = 0;
    int lines = 0;
    bool data_ok = false;
    const auto t0 = std::chrono::steady_clock::now();
    while (!dropped && std::chrono::steady_clock::now() - t0 < std::chrono::seconds(30)) {
      const std::string line = ReadLine(&rd, 2000);
      if (line.empty()) break;
      Value v = Parse(line);
      if (!v.Find("snapshot")) continue;
      lines++;
      if (const Value* d = v.Find("data"); d && d->Find("game.frame") && d->Find("save.owned")) data_ok = true;
      if (const Value* d = v.Find("dropped")) dropped = static_cast<uint64_t>(d->as_int());
    }
    CHECK(data_ok && dropped > 1000, "the dropped frames are counted (%llu after %d lines)",
          (unsigned long long)dropped, lines);
    Send(&rd, "{\"id\": 32, \"call\": \"unsnapshot\", \"args\": {\"id\": 31}}");
    CHECK(Reply(&rd, 32, 10000).Find("ok") != nullptr, "unsnapshot");
    for (int i = 0; i < 5; i++) Drain();
    CHECK(ReadLine(&rd, 300).empty(), "no snapshot line after unsnapshot");
  }

  // any number of clients at once
  Cl c3, c4;
  CHECK(Connect(&c3, kRead) && Connect(&c4, kRead), "clients 3 and 4");
  {
    std::vector<Cl> more(40);
    int served = 0;
    for (Cl& c : more) served += Connect(&c, kRead);
    CHECK(served == 40 && ap::GetStats().clients == 44, "40 more clients at once: %d served, %d connected", served,
          ap::GetStats().clients);
    int answered = 0;
    for (Cl& c : more) Send(&c, "{\"id\": 1, \"call\": \"game.frame\"}");
    for (Cl& c : more) answered += Reply(&c, 1).Find("ok") != nullptr;
    CHECK(answered == 40, "each gets its own answer: %d", answered);
  }
  // answers, events and snapshots of several MB come whole (API 32: the game's lines have no limit)
  {
    const std::string describe = "{\"call\": \"api.describe\"}";
    const auto batch = [&](int id, int n) {
      std::string s = "{\"id\": " + std::to_string(id) + ", \"call\": \"batch\", \"args\": [";
      for (int i = 0; i < n; i++) s += (i ? ", " : "") + describe;
      return s + "]}\n";
    };
    Cl big;
    CHECK(Connect(&big, kRead), "big");
    Send(&big, "{\"id\": 9, \"call\": \"api.describe\"}");
    const size_t one = json::Dump(*Reply(&big, 9).Find("ok")).size();
    CHECK(one > 50 * 1024, "the schema: %zu bytes", one);
    SendRaw(&big, batch(1, 120));
    const std::string line = ReadLine(&big, 20000);
    const Value v = Parse(line);
    CHECK(line.size() > 120 * one && line.size() > 6u << 20, "one answer of %zu bytes", line.size());
    CHECK(v.Find("ok") && v.Find("ok")->size() == 120 && (*v.Find("ok"))[119].Find("ok") &&
              (*v.Find("ok"))[119].Find("ok")->Find("functions"), "it is whole");
    // more than kHardQueueBytes waiting for a client that reads: all of it comes, in order, and it stays connected
    const uint64_t hard = ap::GetStats().closed_hard;
    std::string many;
    for (int i = 0; i < 2; i++) many += batch(10 + i, 120);   // (with the 16 below: kMaxInFlight calls)
    for (int i = 0; i < 16; i++) many += "{\"id\": " + std::to_string(12 + i) + ", \"call\": \"game.frame\"}\n";
    SendRaw(&big, many);
    for (const auto t0 = std::chrono::steady_clock::now(); std::chrono::steady_clock::now() - t0 < std::chrono::milliseconds(400);) {
      Drain();   // (it reads nothing for a while, far shorter than stuck_ms)
      std::this_thread::sleep_for(std::chrono::milliseconds(5));
    }
    size_t bytes = 0;
    const int got = Answers(&big, 10, 18, &bytes, 20000);
    CHECK(got == 18 && bytes > 240 * one && bytes > 2 * ap::kHardQueueBytes && ap::GetStats().closed_hard == hard,
          "a client far behind gets every answer: %d of 18, %zu bytes", got, bytes);
    // a big event and a big snapshot, though each alone is over kMaxQueueBytes
    Send(&big, "{\"id\": 200, \"sub\": [\"stage_end\"]}");
    CHECK(Reply(&big, 200).Find("ok") != nullptr, "sub");
    Value data = Value::Object();
    data.Set("text", std::string(3u << 20, 'x'));
    PostEvent(Event::stage_end, data);
    Drain();
    const Value ev = Parse(ReadLine(&big, 10000));
    CHECK(ev.Find("event") && ev.Find("data") && ev.Find("data")->Find("text") &&
              ev.Find("data")->Find("text")->as_string().size() == 3u << 20 && !ev.Find("dropped"),
          "an event of 3 MiB comes whole");
    Send(&big, "{\"id\": 201, \"call\": \"snapshot\", \"args\": {\"want\": [\"api.describe\", \"game.frame\"], \"every\": 1}}");
    CHECK(Reply(&big, 201).Find("ok") != nullptr, "a snapshot with the schema in it");
    const Value snap = Parse(ReadLine(&big, 5000));
    CHECK(snap.Find("snapshot") && snap.Find("data") && snap.Find("data")->Find("api.describe") &&
              snap.Find("data")->Find("api.describe")->Find("ok"), "its line is whole");
  }
  // the request limit: a client's line over 64 KiB closes the client, and frees its place
  {
    std::string big = "{\"id\": 40, \"call\": \"game.mark\", \"args\": {\"text\": \"" + std::string(70 * 1024, 'a') +
                      "\"}}";
    Send(&c3, big);
    const Value r = ReadJson(&c3);
    CHECK(Err(r) == "too long" && Closed(&c3), "a line over 64 KiB: %s", json::Dump(r).c_str());
    c3.Close();
    Cl c5;
    CHECK(Connect(&c5, kRead), "a new client after one was closed");
  }
  // a client that stops reading with more than kHardQueueBytes waiting is closed after stuck_ms (the game never waits),
  // and meanwhile no more of its lines are taken: what waits stays near kHardQueueBytes, not 1200 answers
  {
    c4.Close();
    Cl hog;
    const uint64_t hard = ap::GetStats().closed_hard;
    CHECK(Connect(&hog, kRead), "hog");
    std::string many;
    for (int i = 0; i < 1200; i++) many += "{\"id\": " + std::to_string(100 + i) + ", \"call\": \"api.describe\"}\n";
    SendRaw(&hog, many);
    bool closed = false;
    const auto t0 = std::chrono::steady_clock::now();
    while (!closed && std::chrono::steady_clock::now() - t0 < std::chrono::seconds(20)) {
      closed = ap::GetStats().closed_hard > hard;
      std::this_thread::sleep_for(std::chrono::milliseconds(20));
    }
    CHECK(closed && LogCount("closed a client that stopped reading") == 1, "a client not reading its replies is closed");
    size_t waited = 0;
    {
      std::lock_guard<std::mutex> lock(g_log_mu);
      for (const auto& l : g_log)
        if (const size_t at = l.find("stopped reading ("); at != std::string::npos) waited = std::strtoull(l.c_str() + at + 17, nullptr, 10);
    }
    CHECK(waited > ap::kHardQueueBytes && waited < ap::kHardQueueBytes + (1u << 20), "what waited for it: %zu bytes", waited);
  }
  // the hello timeout
  {
    Cl quiet;
    CHECK(Open(&quiet), "quiet client");
    const Value r = ReadJson(&quiet, 8000);
    CHECK(Err(r) == "hello" && Closed(&quiet), "no hello within 5 s: refused");
  }
  rd.Close();
  ctl.Close();
  ap::Stop();
  CHECK(!ap::Running() && ClientCount() == 0, "stopped: every core client gone (%d)", ClientCount());
  for (int i = 0; i < 3; i++) Drain();
  CHECK(!Armed(), "no client: the core disarms (stock)");
}

// For HoD Tools' client (tools/hodlib/openhodapi.py) against the real pipe: serves `name` for `seconds`, draining as the
// game's frames would. test_api_pipe serve <pipe name or socket path> <seconds>
static int ServeFor(const char* name, int seconds) {
  Setup();
  ap::Config cfg;
  cfg.address = {std::string_view(name).starts_with("\\\\") ? local::Address::Kind::kPipe : local::Address::Kind::kSocket, name};
  cfg.launch_id = kLaunchId;
  cfg.tokens = {kRead, kControl, ""};
  std::string err;
  if (!ap::Start(cfg, &err)) return std::printf("%s\n", err.c_str()), 1;
  std::printf("serving\n");
  std::fflush(stdout);
  for (int i = 0; i < seconds * 60; i++) {
    Drain();
    std::this_thread::sleep_for(std::chrono::milliseconds(16));
  }
  ap::Stop();
  return 0;
}

int main(int argc, char** argv) {
  Build();
  if (argc == 4 && std::string_view(argv[1]) == "serve") return ServeFor(argv[2], std::atoi(argv[3]));
  TestText();
  TestTokenFile();
  TestOnlineGate();
  const std::string own = std::to_string(hod::platform::ProcessId());
#if defined(_WIN32)
  TestTokenHandle();
  std::printf("over the named pipe\n");
  TestServer({local::Address::Kind::kPipe, "\\\\.\\pipe\\openhod-api-test-" + own});
#endif
  std::printf("over the Unix-domain socket\n");
  const std::filesystem::path dir = std::filesystem::temp_directory_path() / ("openhod-test-" + own);
  TestServer({local::Address::Kind::kSocket, (dir / "api.sock").string()});
  std::filesystem::remove_all(dir);
  std::printf("test_api_pipe: %d passed, %d failed\n", g_pass, g_fail);
  return g_fail ? 1 : 0;
}
