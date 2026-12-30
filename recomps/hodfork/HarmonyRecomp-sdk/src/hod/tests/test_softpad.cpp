// openhod: src/hod/softpad/feed.h, offline: the pad server's lines, the pads' states with what happened between two reads,
// and the stream (hello, ack, a pad unplugged, a wrong line, a server that goes and comes back).
// Build and run: src\hod\tests\run_tests.cmd.
#include <chrono>
#include <cstdio>
#include <memory>
#include <string>
#include <thread>

#include "../platform/localstream.h"
#include "../softpad/feed.h"

using namespace hod::softpad;
namespace local = hod::platform::local;

static int g_fail, g_pass;
#define CHECK(c)                                        \
  do {                                                  \
    if (c) {                                            \
      g_pass++;                                         \
    } else {                                            \
      g_fail++;                                         \
      std::printf("FAIL line %d: %s\n", __LINE__, #c);  \
    }                                                   \
  } while (0)

template <class F>
static bool Soon(F f, int ms = 3000) {
  const auto until = std::chrono::steady_clock::now() + std::chrono::milliseconds(ms);
  while (!f()) {
    if (std::chrono::steady_clock::now() > until) return false;
    std::this_thread::sleep_for(std::chrono::milliseconds(2));
  }
  return true;
}

static Pad Make(uint32_t id, uint16_t b, uint8_t lt = 0, int16_t lx = 0, int16_t ly = 0) {
  Pad p;
  p.id = id;
  p.state.buttons = b, p.state.lt = lt, p.state.lx = lx, p.state.ly = ly;
  return p;
}

static void Lines() {
  uint64_t seq = 9;
  std::vector<Pad> pads;
  CHECK(ParseLine(R"({"seq":3,"pads":[]})", &seq, &pads) && seq == 3 && pads.empty());
  CHECK(ParseLine(R"({"seq":4,"pads":[{"id":2,"b":4096,"lt":255,"rt":1,"lx":-32768,"ly":32767,"rx":5,"ry":-6},{"id":77}]})", &seq, &pads));
  CHECK(pads.size() == 2 && pads[0].id == 2 && pads[0].state.buttons == 0x1000 && pads[0].state.lt == 255 &&
        pads[0].state.rt == 1 && pads[0].state.lx == -32768 && pads[0].state.ly == 32767 && pads[0].state.rx == 5 &&
        pads[0].state.ry == -6 && pads[1].id == 77 && pads[1].state.buttons == 0);
  for (const char* bad : {"", "x", "[]", R"({"pads":[]})", R"({"seq":1})", R"({"seq":-1,"pads":[]})", R"({"seq":1,"pads":{}})",
                          R"({"seq":1,"pads":[1]})", R"({"seq":1,"pads":[{}]})", R"({"seq":1,"pads":[{"id":0}]})",
                          R"({"seq":1,"pads":[{"id":1},{"id":1}]})", R"({"seq":1,"pads":[{"id":1,"b":65536}]})",
                          R"({"seq":1,"pads":[{"id":1,"lt":256}]})", R"({"seq":1,"pads":[{"id":1,"lx":32768}]})",
                          R"({"seq":1,"pads":[{"id":1,"b":"A"}]})", R"({"seq":1,"pads":[{"id":1,"lx":0.5}]})"}) {
    CHECK(!ParseLine(bad, &seq, &pads));
  }
  CHECK(seq == 4 && pads.size() == 2);   // (a wrong line writes nothing)
  local::Address a;
  for (const char* bad : {"", "1", "pipe:", "pipe:\\\\.\\pipe\\hodfork-1", "pipe:\\\\pc\\pipe\\openhod-pad-1", "socket:"})
    CHECK(!ParseAddress(bad, &a));
  CHECK(ParseAddress("socket:/tmp/x.sock", &a) && a.kind == local::Address::Kind::kSocket && a.name == "/tmp/x.sock");
#if defined(_WIN32)
  CHECK(ParseAddress("pipe:\\\\.\\pipe\\openhod-pad-ab", &a) && a.kind == local::Address::Kind::kPipe &&
        a.name == "\\\\.\\pipe\\openhod-pad-ab");
#endif
}

static void States() {
  Feed f;
  State s;
  CHECK(f.Ids().empty() && !f.Read(1, &s) && f.TakePresses(1) == 0 && !f.TakeExtremes(1, &s));
  const uint64_t none = f.Revision();
  f.Apply({Make(1, 0), Make(5, 0)});
  const uint64_t two = f.Revision();
  CHECK(two != none && f.Ids().size() == 2 && f.Ids()[1] == 5);
  // a tap and a flick between two reads
  f.Apply({Make(1, 0x1000, 200, 30000, 0), Make(5, 0)});
  f.Apply({Make(1, 0x0000, 0, 100, 0), Make(5, 0)});
  CHECK(f.Revision() == two);   // (nothing plugged or unplugged)
  CHECK(f.Read(1, &s) && s.buttons == 0 && s.lx == 100 && s.lt == 0);
  CHECK(f.TakePresses(1) == 0x1000 && f.TakePresses(1) == 0 && f.TakePresses(5) == 0);
  CHECK(f.TakeExtremes(1, &s) && s.lx == 30000 && s.lt == 200 && !f.TakeExtremes(1, &s));
  // held: one press only
  f.Apply({Make(1, 0x1000), Make(5, 0)});
  f.Apply({Make(1, 0x1008), Make(5, 0)});
  CHECK(f.TakePresses(1) == 0x1008);
  f.Apply({Make(1, 0x1008), Make(5, 0)});
  CHECK(f.TakePresses(1) == 0);
  // unplugged and in again: nothing of the old pad is left
  f.Apply({Make(5, 0)});
  CHECK(f.Revision() != two && !f.Read(1, &s));
  f.Apply({Make(5, 0), Make(1, 0)});
  CHECK(f.Read(1, &s) && s.buttons == 0 && f.TakePresses(1) == 0);
}

// The server's side of one connection: reads a line, sends lines.
struct End {
  std::unique_ptr<local::Stream> s;
  std::string in;
  local::Signal stop{true}, wake{false};
  std::string Line() {
    size_t end = std::string::npos;
    Soon([&] {
      s->Read(&in);
      return (end = in.find('\n')) != std::string::npos;
    });
    if (end == std::string::npos) return "(none)";
    const std::string line = in.substr(0, end);
    in.erase(0, end + 1);
    return line;
  }
  bool Send(const std::string& text) { return s->WriteAll(text, 1000); }
};

static void Stream(const local::Address& address) {
  local::Signal stop{true};
  std::string error;
  Feed f;
  f.Start(address, 3, nullptr);   // (the game is up before the server)
  CHECK(!f.WaitFirst(50));
  auto listener = local::Listen(address, {}, &error);
  CHECK(listener != nullptr);
  if (!listener) return;
  State s;
  {
    End e;
    e.s = listener->Accept(stop);
    CHECK(e.s != nullptr);
    if (!e.s) return;
    const std::string hello = e.Line();
    CHECK(hello.find("\"softpad\":1") != std::string::npos && hello.find("\"instance\":3") != std::string::npos);
    CHECK(e.Send("{\"seq\":1,\"pads\":[{\"id\":1}]}\n") && e.Line() == "{\"ack\":1}");
    CHECK(f.WaitFirst(1000) && f.Read(1, &s));
    // two lines at once, the second in two pieces: a tap is kept, the last state counts
    CHECK(e.Send("{\"seq\":2,\"pads\":[{\"id\":1,\"b\":4096}]}\n{\"seq\":3,\"pads\""));
    CHECK(e.Line() == "{\"ack\":2}");
    CHECK(e.Send(":[{\"id\":1},{\"id\":2,\"b\":1}]}\n") && e.Line() == "{\"ack\":3}");
    CHECK(f.Read(1, &s) && s.buttons == 0 && f.TakePresses(1) == 0x1000 && f.Ids().size() == 2);
    CHECK(e.Send("{\"seq\":4,\"pads\":[{\"id\":1,\"b\":8192}]}\n") && e.Line() == "{\"ack\":4}" && f.Ids().size() == 1);
  }   // the server goes with B held
  CHECK(Soon([&] { return f.Ids().empty(); }));
  {
    End e;
    e.s = listener->Accept(stop);   // (it comes back by itself)
    CHECK(e.s && e.Line().find("softpad") != std::string::npos);
    CHECK(e.Send("{\"seq\":1,\"pads\":[{\"id\":1}]}\n") && e.Line() == "{\"ack\":1}" && f.Read(1, &s) && s.buttons == 0);
    CHECK(e.Send("nonsense\n") && Soon([&] { return f.Ids().empty(); }));
  }
  const auto t = std::chrono::steady_clock::now();
  f.Stop();
  CHECK(std::chrono::steady_clock::now() - t < std::chrono::seconds(2));
}

int main() {
  Lines();
  States();
#if defined(_WIN32)
  Stream({local::Address::Kind::kPipe, "\\\\.\\pipe\\openhod-pad-test"});
#endif
  Stream(local::AddressOf("openhod-pad-test", 1).kind == local::Address::Kind::kSocket
             ? local::AddressOf("openhod-pad-test", 1)
             : local::Address{local::Address::Kind::kPipe, "\\\\.\\pipe\\openhod-pad-test2"});
  std::printf("test_softpad: %d passed, %d failed\n", g_pass, g_fail);
  return g_fail ? 1 : 0;
}
