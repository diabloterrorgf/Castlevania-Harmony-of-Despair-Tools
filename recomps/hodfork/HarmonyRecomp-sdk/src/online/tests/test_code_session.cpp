// OpenHoD online: one player's start in a room by code (code_session.cpp with vnet and the mesh), over a room server in memory and
// a link in memory. The other players here are doors and meshes of the test's own. Run by src/online/tests/run_tests.cmd.
#include <atomic>
#include <chrono>
#include <cstdio>
#include <mutex>
#include <string>
#include <thread>

#include "../game/code_session.h"
#include "../game/vnet.h"
#include "../room/code.h"
#include "../room/door.h"
#include "fake_link.h"
#include "fake_room_server.h"
#include "fake_seal.h"

using namespace online;
namespace cs = online::game::code_session;
using game::Now;

static int g_failures = 0;
#define CHECK(cond)                                               \
  do {                                                            \
    if (!(cond)) {                                                \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
      ++g_failures;                                               \
    }                                                             \
  } while (0)

// The session runs on its own thread; everything in memory is used under this lock.
static std::recursive_mutex g_mu;

struct SafeSocket final : room::Socket {
  std::unique_ptr<room::Socket> s;
  explicit SafeSocket(std::unique_ptr<room::Socket> x) : s(std::move(x)) {}
  ~SafeSocket() override { std::lock_guard l(g_mu); s.reset(); }
  void Send(const std::string& t) override { std::lock_guard l(g_mu); s->Send(t); }
  void Poll(std::vector<room::SocketEvent>* e) override { std::lock_guard l(g_mu); s->Poll(e); }
};

struct FakeCodeLink final : link::CodeLink {
  online_test::FakeLink in;
  static inline std::string relay, user;
  static inline int relays = 0;
  static inline std::vector<std::pair<uint16_t, std::vector<uint8_t>>> heard;
  static inline std::vector<Signal> say;
  FakeCodeLink(online_test::FakeNet* n, uint16_t self) : in(n, "code:" + std::to_string(self)) {}
  link::Kind kind() const override { return link::Kind::kCode; }
  bool Listen(uint16_t p, std::string* e) override { std::lock_guard l(g_mu); return in.Listen(p, e); }
  uint16_t ListenPort() const override { return 0; }
  link::ConnId Connect(const std::string& a, std::string* e) override { std::lock_guard l(g_mu); CHECK(!relay.empty()); return in.Connect(a, e); }
  bool Send(link::ConnId c, link::Lane n, const void* d, size_t s) override { std::lock_guard l(g_mu); return in.Send(c, n, d, s); }
  void Close(link::ConnId c, int r, const char* w) override { std::lock_guard l(g_mu); in.Close(c, r, w); }
  void Poll(std::vector<link::Event>* e, std::vector<link::Message>* m) override { std::lock_guard l(g_mu); in.Poll(e, m); }
  bool GetInfo(link::ConnId c, link::Info* i) const override { std::lock_guard l(g_mu); return in.GetInfo(c, i); }
  void Shutdown() override { std::lock_guard l(g_mu); in.Shutdown(); }
  void SetRelay(const std::string& a, const std::string& u, const std::string&) override { std::lock_guard l(g_mu); relay = a, user = u, ++relays; }
  void TakeSignals(std::vector<Signal>* o) override { std::lock_guard l(g_mu); o->swap(say); say.clear(); }
  void OnSignal(uint16_t f, const std::vector<uint8_t>& d) override { std::lock_guard l(g_mu); heard.emplace_back(f, d); }
};

static bool Gone(online_test::FakeServer& s, int member) {
  std::lock_guard l(g_mu);
  return s.members[member].gone;
}

static bool Until(int ms, const std::function<bool()>& done, const std::function<void()>& each = {}) {
  for (int i = 0; i < ms; i += 5, std::this_thread::sleep_for(std::chrono::milliseconds(5))) {
    if (each) { std::lock_guard l(g_mu); each(); }
    if (done()) return true;  // (without the lock: the pump holds the mesh's lock when it takes ours)
  }
  return false;
}

static uint64_t Ms() {
  return static_cast<uint64_t>(std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now().time_since_epoch()).count());
}

static std::vector<uint8_t> Message(const std::string& from, const std::string& to) {
  std::vector<uint8_t> m;
  for (auto [n, s] : {std::pair{8, "str:" + from}, {10, "str:" + to}}) {
    m.push_back(static_cast<uint8_t>(n << 3 | 2)), m.push_back(static_cast<uint8_t>(s.size()));
    m.insert(m.end(), s.begin(), s.end());
  }
  return m;
}

// Another player: a door and a mesh.
struct Other {
  room::Door door;
  std::unique_ptr<online_test::FakeLink> link;
  std::unique_ptr<mesh::Mesh> mesh;
  std::vector<room::DoorEvent> events;
  int got = 0;
  explicit Other(online_test::FakeServer& s) : door(s.Connect(), "http://127.0.0.1:1", mesh::kProtocolVersion) {}
  bool Has(room::DoorEvent::Type t) const { for (auto& e : events) if (e.type == t) return true; return false; }
  void Start(online_test::FakeNet* net, bool host, uint64_t id, const char* fork = "0.1") {
    link = std::make_unique<online_test::FakeLink>(net, "code:" + std::to_string(door.Self()));
    mesh = std::make_unique<mesh::Mesh>(mesh::Callbacks{[this](uint32_t, const uint8_t*, size_t) { ++got; }});
    mesh::Config c;
    c.self_id = 0xFEull << 56 | id, c.name = "Other", c.admission = {"2.04", "", fork, ""}, c.kind = link::Kind::kCode;
    std::string e;
    CHECK(host ? mesh->Host(link.get(), c, door.JoinKey(), &e) : mesh->Join(link.get(), c, "code:1", door.JoinKey(), &e));
  }
  void Step() {
    door.Poll(Ms(), &events);
    if (mesh) mesh->Pump();
  }
};

static std::atomic<int> g_resolves{0};
static std::atomic<bool> g_name_known{true};

int main() {
  const mesh::Admission admission{"2.04", "", "0.1", ""};
  game::LaunchOptions launch;
  launch.room_server = "http://127.0.0.1:1";
  launch.net.name = "Me";
  launch.code_discord = true;
  std::string word, error;

  // ---- we host ----
  {
    online_test::FakeServer s;
    online_test::FakeNet net;
    cs::SetParts({[&](const room::SocketRequest& r) { std::lock_guard l(g_mu); return std::make_unique<SafeSocket>(s.Connect()(r)); },
                  [&](uint16_t self, std::string*) { std::lock_guard l(g_mu); return std::make_unique<FakeCodeLink>(&net, self); },
                  [](const std::string& host) { CHECK(host == "relay.test"); ++g_resolves; return std::string(g_name_known ? "192.0.2.7" : ""); }});
    launch.net.mode = vnet::Mode::kCodeHost;
    CHECK(cs::Start(launch, admission, &word, &error));
    CHECK(vnet::Started() && vnet::IsHost() && vnet::JoinString().empty());
    cs::Status st = cs::Look();
    std::string plain;
    CHECK(room::ReadCode(st.code, &plain) && st.code == room::ShowCode(plain) && st.server == Now::Server::kOk && st.ends == 0 && st.word.empty());
    CHECK(FakeCodeLink::relays == 0);  // (no pass before the first guest)
    CHECK(st.open && st.party != 0);   // (Discord's Join, on the player's word)

    Other a(s);
    a.door.Join(plain);
    CHECK(Until(3000, [&] { return a.Has(room::DoorEvent::Type::kReady); }, [&] { a.Step(); }));
    // A connection message that comes before the relay's address is known waits for it.
    { std::lock_guard l(g_mu); a.door.SendSignal(1, Message("m2", "m1")); }
    CHECK(Until(3000, [&] { std::lock_guard l(g_mu); return FakeCodeLink::relays >= 1 && !FakeCodeLink::heard.empty(); }, [&] { a.Step(); }));
    CHECK(FakeCodeLink::relay == "192.0.2.7:3478" && FakeCodeLink::heard[0].first == 2);
    { std::lock_guard l(g_mu); FakeCodeLink::say.push_back({2, Message("m1", "m2")}); }
    CHECK(Until(3000, [&] { return a.Has(room::DoorEvent::Type::kSignal); }, [&] { a.Step(); }));
    { std::lock_guard l(g_mu); a.Start(&net, false, 7); }
    CHECK(Until(3000, [&] { return a.mesh->state() == mesh::State::kInSession; }, [&] { a.Step(); }));
    CHECK(vnet::Members().size() == 2 && cs::Look().ends > std::time(nullptr) + 800);
    CHECK(vnet::JoinString().empty());

    // The line to the server breaks: the game goes on, and the pages say so.
    { std::lock_guard l(g_mu); s.refuse = "down"; s.Drop(1); }
    CHECK(Until(3000, [&] { return cs::Look().server == Now::Server::kAway; }));
    CHECK(vnet::Failure().empty() && vnet::Members().size() == 2);
    { std::lock_guard l(g_mu); s.refuse.clear(); }
    CHECK(Until(8000, [&] { return cs::Look().server == Now::Server::kOk; }, [&] { a.Step(); }));

    // Another version of the game knocks: the mesh refuses it, and it is put out of the room, too. It reads the mesh's reason.
    Other old(s);
    old.door.Join(plain);
    CHECK(Until(3000, [&] { return old.Has(room::DoorEvent::Type::kReady); }, [&] { a.Step(), old.Step(); }));
    { std::lock_guard l(g_mu); old.Start(&net, false, 8, "0.0"); }
    CHECK(Until(3000, [&] { return old.mesh->state() == mesh::State::kRefused && Gone(s, 3); }, [&] { a.Step(), old.Step(); }));
    CHECK(old.mesh->refusal().find("OpenHoD version") != std::string::npos && !Gone(s, 2));

    // We leave: the room ends for everybody.
    cs::RequestLeave();
    CHECK(Until(3000, [&] { return a.Has(room::DoorEvent::Type::kFailed) && a.events.back().word == room::word::kRoomOver; }, [&] { a.Step(); }));
    CHECK(vnet::Started() && !vnet::InSession() && cs::Look().server == Now::Server::kNone);
    CHECK(cs::Look().code.empty() && cs::Look().party == 0 && !cs::Look().open);
    cs::Stop();
    CHECK(!vnet::Started());
    std::lock_guard l(g_mu);
    a.mesh->Leave(), old.mesh->Leave();
  }

  // ---- no new pass comes: said once two tries are over, with the reason, and kept as the reason when the game ends ----
  for (const bool away : {false, true}) {
    online_test::FakeServer s;
    online_test::FakeNet net;
    s.renew_s = 1, s.ttl_s = 60;
    cs::Parts parts{[&](const room::SocketRequest& r) { std::lock_guard l(g_mu); return std::make_unique<SafeSocket>(s.Connect()(r)); },
                    [&](uint16_t self, std::string*) { std::lock_guard l(g_mu); return std::make_unique<FakeCodeLink>(&net, self); }};
    parts.late_ms = 400;
    std::atomic<int> told{0};
    vnet::SetNoticeSink([&](const std::string& t) { told += t.find("ends") != std::string::npos || t.find("end ") != std::string::npos; });
    parts.resolve = [](const std::string&) { return std::string("192.0.2.7"); };
    cs::SetParts(parts);
    launch.net.mode = vnet::Mode::kCodeHost;
    CHECK(cs::Start(launch, admission, &word, &error));
    std::string plain;
    CHECK(room::ReadCode(cs::Look().code, &plain));
    Other a(s);
    a.door.Join(plain);
    CHECK(Until(3000, [&] { return a.Has(room::DoorEvent::Type::kReady) && cs::Look().ends; }, [&] { a.Step(); }));
    CHECK(!cs::Look().ending);
    { std::lock_guard l(g_mu); away ? (void)(s.refuse = "down", s.Drop(1)) : (void)(s.refuse_renew = "down"); }
    CHECK(Until(4000, [&] { return cs::Look().ending; }));
    CHECK(cs::Look().word == (away ? room::word::kUnreachable : room::word::kDown) && cs::Look().ends && vnet::Failure().empty());
    CHECK(Until(1000, [&] { return told == 1; }));
    if (away) {
      cs::RequestLeave();
      CHECK(Until(2000, [&] { return cs::Look().code.empty(); }) && cs::Look().word == room::word::kUnreachable && !cs::Look().ending);
    } else {
      { std::lock_guard l(g_mu); s.refuse_renew.clear(); }   // (it is asked again)
      CHECK(Until(4000, [&] { return !cs::Look().ending; }) && cs::Look().word.empty());
    }
    cs::Stop();
    CHECK(told == 1);  // (once, however long it lasts)
    vnet::SetNoticeSink({});
  }

  // ---- the host alone again: no end is announced, however old its pass; the next guest gets in with a new one ----
  {
    online_test::FakeServer s;
    online_test::FakeNet net;
    s.renew_s = 1, s.ttl_s = 2;
    cs::Parts parts{[&](const room::SocketRequest& r) { std::lock_guard l(g_mu); return std::make_unique<SafeSocket>(s.Connect()(r)); },
                    [&](uint16_t self, std::string*) { std::lock_guard l(g_mu); return std::make_unique<FakeCodeLink>(&net, self); }};
    parts.late_ms = 400;
    parts.resolve = [](const std::string&) { return std::string("192.0.2.7"); };
    std::atomic<int> told{0};
    vnet::SetNoticeSink([&](const std::string&) { ++told; });
    cs::SetParts(parts);
    launch.net.mode = vnet::Mode::kCodeHost;
    CHECK(cs::Start(launch, admission, &word, &error));
    std::string plain;
    CHECK(room::ReadCode(cs::Look().code, &plain));
    {
      Other a(s);
      a.door.Join(plain);
      CHECK(Until(3000, [&] { return a.Has(room::DoorEvent::Type::kReady) && cs::Look().ends; }, [&] { a.Step(); }));
      // ... also when the end was announced already: it isn't one any more
      { std::lock_guard l(g_mu); s.refuse_renew = "down"; }
      CHECK(Until(4000, [&] { return cs::Look().ending; }) && Until(1000, [&] { return told == 1; }));
      std::lock_guard l(g_mu);
      a.door.Bye();
    }
    CHECK(Until(1000, [&] { return !cs::Look().ending; }) && cs::Look().ends == 0 && cs::Look().word.empty());
    int passes;
    { std::lock_guard l(g_mu); s.refuse_renew.clear(), passes = s.passes; }
    CHECK(!Until(3500, [&] { return cs::Look().ending || cs::Look().ends || !cs::Look().word.empty() || told != 1; }));  // (the pass has run out)
    { std::lock_guard l(g_mu); CHECK(s.passes == passes && s.renews_alone == 0); s.host_pass_is_old = true, s.ttl_s = 900, s.renew_s = 420; }
    // A guest it can't let in right now: read for a while, not for ever.
    { std::lock_guard l(g_mu); s.Say(1, "{\"t\":\"error\",\"why\":\"slow_down\",\"until\":0,\"retry\":60}"); }
    CHECK(Until(1000, [&] { return cs::Look().word == room::word::kSlowDown && cs::Look().until >= std::time(nullptr) + 55; }) && Until(1500, [&] { return cs::Look().word.empty(); }));
    Other b(s);
    b.door.Join(plain);
    CHECK(Until(3000, [&] { return b.Has(room::DoorEvent::Type::kReady) && cs::Look().ends > std::time(nullptr) + 800; }, [&] { b.Step(); }));
    { std::lock_guard l(g_mu); CHECK(s.passes == passes + 2 && FakeCodeLink::user == "user" + std::to_string(passes + 1)); b.Start(&net, false, 11); }
    CHECK(Until(3000, [&] { return b.mesh->state() == mesh::State::kInSession; }, [&] { b.Step(); }) && !cs::Look().ending && told == 1);
    cs::Stop();
    vnet::SetNoticeSink({});
    std::lock_guard l(g_mu);
    b.mesh->Leave();
  }

  // ---- we join ----
  FakeCodeLink::relay.clear(), FakeCodeLink::relays = 0, FakeCodeLink::heard.clear();
  for (int round = 0; round < 3; ++round) {   // 0: all well; 1: the relay's name has no address; 2: the host's game is another version
    online_test::FakeServer s;
    online_test::FakeNet net;
    cs::SetParts({[&](const room::SocketRequest& r) { std::lock_guard l(g_mu); return std::make_unique<SafeSocket>(s.Connect()(r)); },
                  [&](uint16_t self, std::string*) { std::lock_guard l(g_mu); return std::make_unique<FakeCodeLink>(&net, self); },
                  [](const std::string&) { ++g_resolves; return std::string(g_name_known ? "192.0.2.7" : ""); }});
    g_name_known = round != 1;
    Other host(s);
    host.door.Host();
    CHECK(Until(3000, [&] { return host.Has(room::DoorEvent::Type::kReady); }, [&] { host.Step(); }));
    host.Start(&net, true, 9, round == 2 ? "0.9" : "0.1");
    std::atomic<bool> stop{false};
    std::thread other([&] { while (!stop) { { std::lock_guard l(g_mu); host.Step(); } std::this_thread::sleep_for(std::chrono::milliseconds(2)); } });
    launch.net.mode = vnet::Mode::kCodeJoin;
    launch.net.join = host.door.Code();
    const bool ok = cs::Start(launch, admission, &word, &error);
    if (round == 1) {
      CHECK(!ok && word == room::word::kRelayUnreachable && !error.empty() && cs::Look().word == word && cs::Look().code.empty());
    } else {
      CHECK(ok && (round == 2 || cs::Look().code == room::ShowCode(host.door.Code())));   // (a guest can pass it on)
      CHECK(!cs::Look().open);   // (but Discord's Join is the host's to offer)
      if (round == 0) {
        CHECK(vnet::WaitForSession(3000) && vnet::Members().size() == 2 && vnet::Failure().empty());
        for (auto& m : vnet::Members()) CHECK(m.kind == link::Kind::kCode);
        CHECK(vnet::Send(vnet::Members()[0].vaddr, 1, 2, "hi", 2));
        CHECK(Until(3000, [&] { return host.got == 1; }));
        // The host closes its room but the link lives: the game goes on, with a word.
        { std::lock_guard l(g_mu); host.door.Bye(); }
        CHECK(Until(3000, [&] { return cs::Look().word == room::word::kRoomOver; }) && vnet::InSession());
      } else {
        // Refused by the host's mesh: its own sentence stays, and our seat is given up.
        CHECK(Until(3000, [&] { return !vnet::Failure().empty() && Gone(s, 2); }));
        CHECK(vnet::Failure().find("OpenHoD version") != std::string::npos);
        CHECK(Until(1000, [&] { return cs::Look().code.empty(); }) && cs::Look().word.empty());
      }
    }
    cs::Stop();
    CHECK(!vnet::Started());
    stop = true;
    other.join();
    host.mesh->Leave();
  }

  // ---- a leave while the host hasn't answered yet: at once, not after the server's time limit ----
  {
    online_test::FakeServer s;
    cs::SetParts({[&](const room::SocketRequest& r) { std::lock_guard l(g_mu); return std::make_unique<SafeSocket>(s.Connect()(r)); }, {}, {}});
    Other host(s);
    host.door.Host();
    { std::lock_guard l(g_mu); host.Step(); }
    launch.net.mode = vnet::Mode::kCodeJoin, launch.net.join = host.door.Code();
    std::thread leaver([] { std::this_thread::sleep_for(std::chrono::milliseconds(300)); cs::RequestLeave(); });
    const uint64_t began = Ms();
    CHECK(!cs::Start(launch, admission, &word, &error) && Ms() - began < 3000 && !vnet::Started());
    leaver.join();
  }

  // ---- no room ----
  {
    online_test::FakeServer s;
    cs::SetParts({[&](const room::SocketRequest& r) { std::lock_guard l(g_mu); return std::make_unique<SafeSocket>(s.Connect()(r)); }, {}, {}});
    launch.net.mode = vnet::Mode::kCodeJoin, launch.net.join = "K7QM4XTR9BHD";
    CHECK(!cs::Start(launch, admission, &word, &error) && word == room::word::kNoRoom && !vnet::Started());
    s.refuse = "slow_down", s.retry = 30;
    CHECK(!cs::Start(launch, admission, &word, &error) && word == room::word::kSlowDown && cs::Look().until >= std::time(nullptr) + 28);
    s.refuse = "other_version";
    CHECK(!cs::Start(launch, admission, &word, &error) && word == room::word::kOtherVersion && error.find("newer OpenHoD") != std::string::npos);
    s.refuse = "limit";
    launch.net.mode = vnet::Mode::kCodeHost;
    CHECK(!cs::Start(launch, admission, &word, &error) && word == room::word::kLimit && cs::Look().until == 1800000000);
    launch.room_server.clear();
    CHECK(!cs::Start(launch, admission, &word, &error) && word == room::word::kUnreachable);
  }
  cs::SetParts({});
  std::printf("test_code_session: %d failed\n", g_failures);
  return g_failures ? 1 : 0;
}
