// OpenHoD online (F7.2): the game's virtual network (vnet) over a fake link. Run by src/online/tests/run_tests.cmd.
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <process.h>
#include <string>
#include <thread>
#include <vector>

#include "../game/vnet.h"
#include "../mesh/mesh.h"
#include "fake_link.h"

using namespace online;
using online_test::FakeLink;
using online_test::FakeNet;

static int g_failures = 0;
#define CHECK(cond)                                                       \
  do {                                                                    \
    if (!(cond)) {                                                        \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);         \
      ++g_failures;                                                       \
    }                                                                     \
  } while (0)

struct RawGot {
  uint32_t from;
  std::vector<uint8_t> data;
};

struct Raw {
  FakeLink link;
  mesh::Mesh mesh;
  std::vector<RawGot> game, app;
  Raw(FakeNet* net, const std::string& addr)
      : link(net, addr),
        mesh(mesh::Callbacks{
            [this](uint32_t f, const uint8_t* d, size_t n) { game.push_back({f, std::vector<uint8_t>(d, d + n)}); },
            [this](uint32_t f, const uint8_t* d, size_t n) { app.push_back({f, std::vector<uint8_t>(d, d + n)}); },
            nullptr, nullptr}) {}
};

void PumpAll(Raw& r, int rounds, uint64_t t0) {
  for (int i = 0; i < rounds; ++i) {
    vnet::PumpOnce(t0 + i);
    r.mesh.Pump(t0 + i);
  }
}

std::vector<uint8_t> Framed(uint16_t src, uint16_t dst, const std::string& text) {
  std::vector<uint8_t> v = {uint8_t(src), uint8_t(src >> 8), uint8_t(dst), uint8_t(dst >> 8)};
  v.insert(v.end(), text.begin(), text.end());
  return v;
}

int main() {
  const mesh::Admission adm{"2.04", "all", "0.1", "none"};

  // Peer id: top byte 0xFE, kept in the file between starts.
  {
    // Per process: two copies of the suite at once must not share it (T-recomp-fork-test-vnet-tempname).
    auto file = (std::filesystem::temp_directory_path() /
                 ("openhod_test_online_id_" + std::to_string(_getpid()) + ".txt"))
                    .string();
    std::filesystem::remove(file);
    mesh::PeerId a = vnet::LoadOrMakeIpPeerId(file);
    mesh::PeerId b = vnet::LoadOrMakeIpPeerId(file);
    CHECK((a >> 56) == 0xFE && a == b);
    CHECK(vnet::LoadOrMakeIpPeerId("") != vnet::LoadOrMakeIpPeerId(""));
    // B-fork-online-peer-id-readonly: the game's folder can't be written to (here: a folder that is not there): the
    // id is kept in the second place, so a player who starts again is still the same member.
    const std::filesystem::path locked = file + "_not_there/id.txt", second = file + "_second";
    std::filesystem::remove(second);
    const mesh::PeerId c = vnet::LoadOrMakeIpPeerId(locked, second);
    CHECK((c >> 56) == 0xFE && c == vnet::LoadOrMakeIpPeerId(locked, second));
    CHECK(vnet::LoadOrMakeIpPeerId(file, second) == a);  // (an id in the first place wins)
    std::filesystem::remove(second);
    std::filesystem::remove(file);
  }

  // Off and bad join strings do not start.
  {
    std::string err;
    vnet::Options off;
    CHECK(!vnet::Start(off, adm, nullptr, &err));
    vnet::Options bad;
    bad.mode = vnet::Mode::kIpJoin;
    bad.join = "1.2.3.4:5";
    CHECK(!vnet::Start(bad, adm, nullptr, &err) && !vnet::Started());
  }

  // vnet hosts; a raw mesh joiner speaks the vnet framing by hand.
  {
    FakeNet net;
    FakeLink host_link(&net, "h:1");
    Raw j1(&net, "a:1");
    vnet::SetManualPump(true);
    int ticks = 0;
    vnet::SetTickHook([&] { ++ticks; });
    vnet::Options o;
    o.mode = vnet::Mode::kIpHost;
    o.name = "Hoster";
    o.port = 1;
    o.advertise = "h";
    std::string err;
    CHECK(vnet::Start(o, adm, &host_link, &err));
    CHECK(vnet::Started() && vnet::IsHost() && vnet::InSession());
    const std::string js = vnet::JoinString();
    std::string addr, key;
    CHECK(mesh::ParseJoinString(js, &addr, &key));
    mesh::Config c;
    c.self_id = 0xFE00000000002222ull;
    c.name = "One";
    c.admission = adm;
    CHECK(j1.mesh.Join(&j1.link, c, "h:1", key, &err));
    PumpAll(j1, 8, 1000);
    CHECK(ticks >= 8);
    const uint32_t ah = vnet::SelfAddress(), a1 = j1.mesh.SelfAddress();
    CHECK(ah != 0 && a1 != 0 && vnet::IsMember(a1) && vnet::IsMember(ah) && !vnet::IsMember(0x0A0B0C0D));
    CHECK(vnet::Members().size() == 2);

    // Game datagram in: delivered to the listener of the destination port, with the sender's port.
    std::vector<RawGot> got;
    uint16_t got_port = 0;
    vnet::Listen(1000, [&](uint32_t src, uint16_t sp, const uint8_t* d, size_t n) {
      got.push_back({src, std::vector<uint8_t>(d, d + n)});
      got_port = sp;
    });
    auto f = Framed(1001, 1000, "hi");
    CHECK(j1.mesh.SendGame(ah, f.data(), f.size()));
    auto f2 = Framed(1001, 2000, "nobody");  // no listener on 2000: dropped
    CHECK(j1.mesh.SendGame(ah, f2.data(), f2.size()));
    PumpAll(j1, 2, 2000);
    CHECK(got.size() == 1 && got[0].from == a1 && got_port == 1001 &&
          std::string(got[0].data.begin(), got[0].data.end()) == "hi");

    // Game datagram out: framed with both ports.
    CHECK(vnet::Send(a1, 1000, 1001, "yo", 2));
    PumpAll(j1, 2, 2100);
    CHECK(j1.game.size() == 1 && j1.game[0].from == ah && j1.game[0].data == Framed(1000, 1001, "yo"));
    CHECK(!vnet::Send(0x0A0B0C0D, 1000, 1000, "x", 1));  // not a member

    // To ourselves: delivered at once.
    got.clear();
    CHECK(vnet::Send(ah, 1000, 1000, "me", 2));
    CHECK(got.size() == 1 && got[0].from == ah);

    // App channels.
    std::vector<std::string> lobby;
    vnet::SetAppHandler(vnet::kChannelLobby, [&](uint32_t src, const uint8_t* d, size_t n) {
      if (src == a1) lobby.emplace_back(reinterpret_cast<const char*>(d), n);
    });
    const uint8_t msg[] = {vnet::kChannelLobby, 'q', '?'};
    const uint8_t other[] = {vnet::kChannelControl, 'x'};
    CHECK(j1.mesh.SendApp(ah, msg, sizeof(msg)));
    CHECK(j1.mesh.SendApp(ah, other, sizeof(other)));  // no handler: dropped
    PumpAll(j1, 2, 2200);
    CHECK(lobby.size() == 1 && lobby[0] == "q?");
    CHECK(vnet::SendApp(vnet::kChannelLobby, a1, "ad", 2));
    PumpAll(j1, 2, 2300);
    CHECK(j1.app.size() == 1 && j1.app[0].data == std::vector<uint8_t>({vnet::kChannelLobby, 'a', 'd'}));
    CHECK(vnet::PingMs(ah) == 0 && vnet::PingMs(0x0A0B0C0D) == -1);

    vnet::Unlisten(1000);
    vnet::SetAppHandler(vnet::kChannelLobby, nullptr);
    vnet::Stop();
    CHECK(!vnet::Started() && !vnet::InSession() && !vnet::Send(a1, 1, 1, "x", 1));
    vnet::SetTickHook(nullptr);
  }

  // A joiner the host refuses: the game asks for its address meanwhile (XNetGetTitleXnAddr) and must hear at once, not
  // after its whole 5 s.
  {
    FakeNet net;
    Raw host(&net, "h:1");
    FakeLink join_link(&net, "a:1");
    mesh::Config c;
    c.self_id = 0xFE00000000003333ull;
    c.name = "Host";
    c.admission = adm;
    std::string err;
    CHECK(host.mesh.Host(&host.link, c, mesh::MakeJoinKey(), &err));
    vnet::Options o;
    o.mode = vnet::Mode::kIpJoin;
    o.join = "h:1#" + mesh::MakeJoinKey();  // (another key)
    CHECK(vnet::Start(o, adm, &join_link, &err));
    bool joined = true;
    long long ms = 0;
    std::thread game([&] {
      const auto t0 = std::chrono::steady_clock::now();
      joined = vnet::WaitForSession(5000);
      ms = std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now() - t0).count();
    });
    std::this_thread::sleep_for(std::chrono::milliseconds(50));  // (it waits)
    PumpAll(host, 12, 5000);
    CHECK(!vnet::Failure().empty());
    game.join();
    CHECK(!joined && ms < 2500);
    vnet::Stop();
  }

  if (g_failures) {
    std::printf("test_vnet: %d failure(s)\n", g_failures);
    return 1;
  }
  std::printf("test_vnet: all passed\n");
  return 0;
}
