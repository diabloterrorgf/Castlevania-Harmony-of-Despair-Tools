// OpenHoD online (F7.4): the Mod Loader pipe (pipe.h): a wrong hello is dropped; state, notices and leave work, over the
// named pipe and over the Unix-domain socket.
// Run by src/online/tests/run_tests.cmd. Uses a pipe name of its own (no clash with a running game).
#include <atomic>
#include <chrono>
#include <cstdio>
#include <filesystem>
#include <memory>
#include <string>
#include <thread>

#include "../../hod/platform/platform.h"
#include "../game/pipe.h"

namespace mlp = online::game::pipe;  // (not "pipe": a POSIX function)
namespace local = hod::platform::local;
using Client = std::unique_ptr<local::Stream>;

static int g_failures = 0;
#define CHECK(cond)                                               \
  do {                                                            \
    if (!(cond)) {                                                \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
      ++g_failures;                                               \
    }                                                             \
  } while (0)

static bool Send(const Client& h, const std::string& line) { return h->WriteAll(line + "\n", 3000); }

// Reads one line (up to ~3 s by polling); "" when the server closed.
static std::string ReadLine(const Client& h, std::string* buffer) {
  for (int i = 0; i < 300;) {
    if (size_t nl = buffer->find('\n'); nl != std::string::npos) {
      std::string line = buffer->substr(0, nl);
      buffer->erase(0, nl + 1);
      return line;
    }
    const local::Io io = h->Read(buffer);
    if (io == local::Io::kGone) return "";
    if (io == local::Io::kDone) continue;
    std::this_thread::sleep_for(std::chrono::milliseconds(10));
    ++i;
  }
  return "";
}

static void TestText() {
  // Text helpers.
  std::string id;
  CHECK(mlp::ParseHello("{\"hello\": \"abc-123\"}", &id) && id == "abc-123");
  CHECK(mlp::ParseHello(" { \"hello\" :\"x\" } ", &id) && id == "x");
  CHECK(!mlp::ParseHello("{\"hello\": 5}", &id));
  CHECK(!mlp::ParseHello("{\"hi\": \"x\"}", &id));
  CHECK(!mlp::ParseHello("{\"hello\": \"x\", \"more\": 1}", &id));
  CHECK(mlp::ParseLeave("{\"leave\": true}") && mlp::ParseLeave("{ \"leave\" : true }"));
  CHECK(!mlp::ParseLeave("{\"leave\": false}") && !mlp::ParseLeave("{\"leave\": trueish}"));
  CHECK(mlp::Quote("a\"b\\c\nd\x01") == "\"a\\\"b\\\\c\\nd\\u0001\"");
  std::string v;
  CHECK(mlp::ParseStringMember("{\"ctl\": \"all:TWFu\"}", "ctl", &v) && v == "all:TWFu");
  CHECK(!mlp::ParseStringMember("{\"ctl\": 5}", "ctl", &v));
  CHECK(!mlp::ParseStringMember("{\"leave\": \"x\"}", "ctl", &v));

}

static void TestServer(const local::Address& address) {
  std::atomic<int> state_n{0};
  std::atomic<int> leaves{0};
  std::atomic<int> polls{0};
  std::string ctl_got;  // (written on the pipe thread; read after a wait)
  std::atomic<int> ctls{0};
  std::string who_got;  // (as ctl_got)
  std::atomic<int> whos{0};
  mlp::Config c;
  c.address = address;
  c.launch_id = "launch-42";
  c.state = [&] { return "{\"online\": {\"n\": " + std::to_string(state_n.load()) + "}}"; };
  c.on_leave = [&] { ++leaves; };
  c.on_ctl = [&](const std::string& value) {
    ctl_got = value;
    ++ctls;
  };
  c.on_who = [&](const std::string& value) {
    who_got = value;
    ++whos;
  };
  c.on_poll = [&] { ++polls; };
  std::string err;
  CHECK(mlp::Start(c, &err));
  if (!err.empty()) {
    std::printf("%s\n", err.c_str());
    return;
  }

  // The name is ours alone: a second server is refused.
  CHECK(!local::Listen(address, {}, &err) && !err.empty());

  // A notice before any client is kept for the first client that says hello; a raw (ctl) line is not.
  mlp::Notice("early");
  CHECK(!mlp::SendLine("{\"ctl\": \"lost\"}"));

  // Wrong hello: dropped, nothing sent.
  {
    Client h = local::Connect(address, 5000);
    CHECK(h != nullptr);
    if (!h) return;
    CHECK(Send(h, "{\"hello\": \"someone-else\"}"));
    std::string buf;
    CHECK(ReadLine(h, &buf).empty());
  }
  // No hello at all within 5 s: dropped as well (checked by the read ending).
  // Right hello: the state, the kept notice, then a new state and notices as they come; leave reaches the game.
  {
    Client h = local::Connect(address, 5000);
    CHECK(h != nullptr);
    if (!h) return;
    CHECK(Send(h, "{\"hello\": \"launch-42\"}"));
    std::string buf;
    CHECK(ReadLine(h, &buf) == "{\"online\": {\"n\": 0}}");
    CHECK(ReadLine(h, &buf) == "{\"notice\": \"early\"}");
    state_n = 1;
    CHECK(ReadLine(h, &buf) == "{\"online\": {\"n\": 1}}");
    mlp::Refused("full");
    CHECK(ReadLine(h, &buf) == "{\"refused\": \"full\"}");
    CHECK(Send(h, "{\"leave\": true}"));
    for (int i = 0; i < 100 && leaves.load() == 0; ++i) std::this_thread::sleep_for(std::chrono::milliseconds(10));
    CHECK(leaves.load() == 1);
    CHECK(Send(h, "{\"who\": \"public\"}"));
    for (int i = 0; i < 100 && whos.load() == 0; ++i) std::this_thread::sleep_for(std::chrono::milliseconds(10));
    CHECK(whos.load() == 1 && who_got == "public" && ctls.load() == 0);
    // F7.5: a ctl line reaches on_ctl; raw lines reach the client; a big one (300 KB) both ways.
    CHECK(Send(h, "{\"ctl\": \"all:TWFu\"}"));
    for (int i = 0; i < 100 && ctls.load() == 0; ++i) std::this_thread::sleep_for(std::chrono::milliseconds(10));
    CHECK(ctls.load() == 1 && ctl_got == "all:TWFu");
    CHECK(polls.load() > 0);
    const std::string big(300 * 1024, 'A');
    CHECK(mlp::SendLine("{\"ctl\": \"0000000000000001:" + big + "\"}"));
    CHECK(ReadLine(h, &buf) == "{\"ctl\": \"0000000000000001:" + big + "\"}");
    CHECK(Send(h, "{\"ctl\": \"all:" + big + "\"}"));
    for (int i = 0; i < 300 && ctls.load() < 2; ++i) std::this_thread::sleep_for(std::chrono::milliseconds(10));
    CHECK(ctls.load() == 2 && ctl_got == "all:" + big);
  }
  // A new client after the first left: served again from the current state.
  {
    Client h = local::Connect(address, 5000);
    CHECK(h != nullptr);
    if (!h) return;
    CHECK(Send(h, "{\"hello\": \"launch-42\"}"));
    std::string buf;
    CHECK(ReadLine(h, &buf) == "{\"online\": {\"n\": 1}}");
  }
  mlp::Stop();
}

int main() {
  TestText();
  const std::string own = std::to_string(hod::platform::ProcessId());
#if defined(_WIN32)
  TestServer({local::Address::Kind::kPipe, "\\\\.\\pipe\\hodfork-test-" + own});
#endif
  const std::filesystem::path dir = std::filesystem::temp_directory_path() / ("hodfork-test-" + own);
  TestServer({local::Address::Kind::kSocket, (dir / "hodfork.sock").string()});
  std::filesystem::remove_all(dir);
  if (g_failures) {
    std::printf("test_pipe: %d failure(s)\n", g_failures);
    return 1;
  }
  std::printf("test_pipe: all passed\n");
  return 0;
}
