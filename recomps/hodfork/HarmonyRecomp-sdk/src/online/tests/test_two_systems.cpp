// OpenHoD online: a player on one system in the room of one on another (a phone and a PC): the mesh over the real library, each
// player in a program of its own that may be built for another system. HoD Tools' tools/recompfork/test_online_two_systems.py runs
// the pair and carries the packets, all on loopback addresses.
//   test_two_systems                      both players in this process
//   test_two_systems host PORT KEY        waits for the good joiner, answers it, then for one whose game mods are others
//   test_two_systems join IP:PORT KEY     both joins
// What is sent is made by each side's own build from the same rules, and compared byte by byte: sizes and byte order.
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <string>
#include <thread>
#include <vector>

#include "../link/link.h"
#include "../mesh/mesh.h"
#include "../mesh/wire.h"

using namespace online;
using Clock = std::chrono::steady_clock;
using Bytes = std::vector<uint8_t>;

static int g_failures = 0;
#define CHECK(cond)                                               \
  do {                                                            \
    if (!(cond)) {                                                \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
      ++g_failures;                                               \
    }                                                             \
  } while (0)

static const char kMods[] = "modmatch 1\n11111111-2222-3333-4444-555555555555 0123456789abcdef\tGr\xC3\xB6\xC3\x9F" "ere Fledermaus\t3\t{\"hp\": 7}\n";
static const char kOtherMods[] = "modmatch 1\n11111111-2222-3333-4444-555555555555 0123456789abcdee\tGr\xC3\xB6\xC3\x9F" "ere Fledermaus\t4\t\n";

// One of everything the online messages are made of, and a control message as long as they get.
static Bytes Everything(const char* who) {
  mesh::wire::Writer w;
  w.U8(0xFE), w.U16(0x8001), w.U32(0x80000002u), w.U64(0xFEDCBA9876543210ull);
  w.Str(who), w.Text("\xE3\x83\x9B\xE3\x82\xB9\xE3\x83\x88");
  const float f = -1234.5678f;
  const double d = 1.0 / 3.0;
  w.Bytes(&f, 4), w.Bytes(&d, 8);
  return w.data();
}
static Bytes Long(uint32_t seed) {
  Bytes out(256 * 1024);
  for (auto& b : out) seed = seed * 1664525u + 1013904223u, b = static_cast<uint8_t>(seed >> 24);
  return out;
}

struct Player {
  std::unique_ptr<link::Link> link;
  std::unique_ptr<mesh::Mesh> mesh;
  std::vector<Bytes> game, app;
  std::vector<std::string> refused;
  std::string host_mods;
  Player() {
    std::string error;
    link = link::CreateGnsLink(&error);
    if (!link) std::printf("FAIL: %s\n", error.c_str()), std::exit(1);
    mesh::Callbacks cb;
    cb.on_game = [this](uint32_t, const uint8_t* d, size_t n) { game.emplace_back(d, d + n); };
    cb.on_app = [this](uint32_t, const uint8_t* d, size_t n) { app.emplace_back(d, d + n); };
    cb.on_refused = [this](const std::string& s) { refused.push_back(s); };
    cb.on_host_mods = [this](const std::string& s) { host_mods = s; };
    mesh = std::make_unique<mesh::Mesh>(cb);
  }
};

static mesh::Config Config(uint64_t id, const char* name, uint16_t port, const char* mods) {
  mesh::Config c;
  c.self_id = (0xFEull << 56) | id;
  c.name = name;
  c.admission.build = "2.04", c.admission.dlc = "1,2,3", c.admission.fork = "test", c.admission.mods = mods;
  c.listen_port = port;
  return c;
}
constexpr uint64_t kHostId = 0xABCDEF0123, kGuestId = 0x80FFFFFFFFFFFF;
static const char kHostName[] = "PC", kGuestName[] = "T\xC3\xA9l\xC3\xA9phone";

template <class F>
static bool Until(std::vector<Player*> all, F done, int ms) {
  for (const auto end = Clock::now() + std::chrono::milliseconds(ms); Clock::now() < end;) {
    for (auto* p : all) p->mesh->Pump();
    if (done()) return true;
    std::this_thread::sleep_for(std::chrono::microseconds(500));
  }
  return false;
}
static bool Has(const std::vector<Bytes>& got, const Bytes& want) {
  for (const auto& g : got)
    if (g == want) return true;
  return false;
}

static void HostLooks(Player& h) {
  mesh::Member m;
  CHECK(h.mesh->FindByAddress(mesh::HashAddress((0xFEull << 56) | kGuestId), &m) && m.name == kGuestName);
  CHECK(Has(h.app, Everything(kGuestName)) && Has(h.app, Long(7)) && Has(h.game, Everything(kGuestName)));
  link::Info info;
  CHECK(h.link->GetInfo(h.mesh->RouteConn(m.vaddr), &info) && info.encrypted);
}
static void GuestLooks(Player& g) {
  CHECK(g.mesh->SelfAddress() == mesh::HashAddress((0xFEull << 56) | kGuestId));
  CHECK(Has(g.app, Everything(kHostName)) && Has(g.app, Long(8)) && Has(g.game, Everything(kHostName)));
  CHECK(g.mesh->Members().size() == 2);
}
// The datagrams may get lost: sent until the other side says that it has everything.
static const Bytes kDone = {'d', 'o', 'n', 'e'};
static void SendAll(Player& p, const char* name, uint32_t seed, uint32_t to) {
  const Bytes all = Everything(name), big = Long(seed);
  CHECK(p.mesh->SendApp(to, all.data(), all.size()));
  CHECK(p.mesh->SendApp(to, big.data(), big.size()));
}
struct Talk {
  Player& p;
  const char* name;
  const char* theirs;
  uint32_t their_seed;
  bool said = false;
  int n = 0;
  bool Step(uint32_t to) {
    if (n++ % 40 == 0) {
      const Bytes d = Everything(name);
      p.mesh->SendGame(to, d.data(), d.size());
    }
    if (!said && Has(p.app, Everything(theirs)) && Has(p.app, Long(their_seed)) && Has(p.game, Everything(theirs)))
      said = p.mesh->SendApp(to, kDone.data(), kDone.size());
    return said && Has(p.app, kDone);
  }
};
static bool GoodJoin(Player& g, const std::string& at, const std::string& key) {
  std::string error;
  return g.mesh->Join(g.link.get(), Config(kGuestId, kGuestName, 0, kMods), at, key, &error);
}
static void RefusedLooks(const Player& g) {
  std::printf("  the joiner reads: %s\n", g.mesh->refusal().c_str());
  CHECK(g.mesh->refusal().find("Gr\xC3\xB6\xC3\x9F" "ere Fledermaus") != std::string::npos);
  CHECK(g.host_mods == kMods);
}

int main(int argc, char** argv) {
  link::SetGnsListenLoopbackOnly(true);
  const std::string role = argc > 1 ? argv[1] : "";
  const int wait = role.empty() ? 10000 : 30000;
  const uint32_t host_at = mesh::HashAddress((0xFEull << 56) | kHostId), guest_at = mesh::HashAddress((0xFEull << 56) | kGuestId);
  std::string error;
  if (role == "host" && argc == 4) {
    Player h;
    CHECK(h.mesh->Host(h.link.get(), Config(kHostId, kHostName, static_cast<uint16_t>(std::atoi(argv[2])), kMods), argv[3], &error));
    std::printf("listening\n");
    std::fflush(stdout);
    CHECK(Until({&h}, [&] { return h.mesh->Members().size() == 2; }, wait));
    SendAll(h, kHostName, 8, guest_at);
    Talk talk{h, kHostName, kGuestName, 7};
    CHECK(Until({&h}, [&] { return talk.Step(guest_at); }, wait));
    HostLooks(h);
    CHECK(Until({&h}, [&] { return !h.refused.empty(); }, wait));
    if (!h.refused.empty()) std::printf("  the host reads: %s\n", h.refused[0].c_str());
    Until({&h}, [] { return false; }, 1000);  // (the refusal goes out)
  } else if (role == "join" && argc == 4) {
    {
      Player g;
      CHECK(GoodJoin(g, argv[2], argv[3]));
      CHECK(Until({&g}, [&] { return g.mesh->state() == mesh::State::kInSession; }, wait));
      SendAll(g, kGuestName, 7, host_at);
      Talk talk{g, kGuestName, kHostName, 8};
      CHECK(Until({&g}, [&] { return talk.Step(host_at); }, wait));
      GuestLooks(g);
      Until({&g}, [] { return false; }, 1000);  // (what the host still waits for)
    }
    Player bad;
    CHECK(bad.mesh->Join(bad.link.get(), Config(0x77, "Other", 0, kOtherMods), argv[2], argv[3], &error));
    CHECK(Until({&bad}, [&] { return bad.mesh->state() == mesh::State::kRefused; }, wait));
    RefusedLooks(bad);
  } else if (role.empty()) {
    const auto port = static_cast<uint16_t>(47671 + Clock::now().time_since_epoch().count() / 1000 % 1400);
    const std::string key = mesh::MakeJoinKey(), at = "127.0.0.1:" + std::to_string(port);
    Player h, g, bad;
    CHECK(h.mesh->Host(h.link.get(), Config(kHostId, kHostName, port, kMods), key, &error));
    CHECK(GoodJoin(g, at, key));
    CHECK(Until({&h, &g}, [&] { return g.mesh->state() == mesh::State::kInSession; }, wait));
    SendAll(g, kGuestName, 7, host_at);
    SendAll(h, kHostName, 8, guest_at);
    Talk a{g, kGuestName, kHostName, 8}, b{h, kHostName, kGuestName, 7};
    CHECK(Until({&h, &g}, [&] { const bool x = a.Step(host_at), y = b.Step(guest_at); return x && y; }, wait));
    HostLooks(h), GuestLooks(g);
    CHECK(bad.mesh->Join(bad.link.get(), Config(0x77, "Other", 0, kOtherMods), at, key, &error));
    CHECK(Until({&h, &g, &bad}, [&] { return bad.mesh->state() == mesh::State::kRefused && !h.refused.empty(); }, wait));
    RefusedLooks(bad);
  } else {
    std::printf("usage: test_two_systems [host PORT KEY | join IP:PORT KEY]\n");
    return 2;
  }
  std::printf("two systems: %d failed\n", g_failures);
  return g_failures ? 1 : 0;
}
