// OpenHoD online (F7): the GNS backend and the mesh over real UDP on 127.0.0.1 (8 ports from a per-process base in
// 47671-49106, below Windows' dynamic ports, so two copies of the suite can run at once).
// Checks: links come up, every link is encrypted, game datagrams and control messages arrive, the relay works,
// a wrong key is refused, and the delay a datagram picks up between SendGame and on_game. The timed part runs
// again (up to 3 times) only when the PC was busy meanwhile (busy_pc.h: a build next to it can delay or drop loopback
// datagrams); everything else stays strict. HOD_TEST_PLANT_SLOW=1: 2 ms more per datagram, which has to fail.
#include <algorithm>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <memory>
#include <string>
#include <thread>
#include <vector>

#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#if defined(_WIN32)
#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>
#include <iphlpapi.h>
#include <timeapi.h>
#else
#include <arpa/inet.h>
#include <netinet/in.h>
#include <sys/socket.h>
#include <unistd.h>
#endif

#include "../../hod/tests/busy_pc.h"
#include "fake_link.h"
#include "../game/launch.h"
#include "../link/link.h"
#include "../mesh/mesh.h"

using namespace online;

static int g_failures = 0;
#define CHECK(cond)                                                       \
  do {                                                                    \
    if (!(cond)) {                                                        \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond);         \
      ++g_failures;                                                       \
    }                                                                     \
  } while (0)

#if defined(_WIN32)
static uint32_t ProcessId() { return GetCurrentProcessId(); }
#else
static uint32_t ProcessId() { return static_cast<uint32_t>(getpid()); }
#endif

using Clock = std::chrono::steady_clock;

struct Node {
  std::unique_ptr<link::Link> link;
  std::unique_ptr<mesh::Mesh> mesh;
  std::vector<std::pair<uint32_t, std::vector<uint8_t>>> game, app;
  std::vector<double> delays_us;
  uint32_t time_tag = 0;  // only TIME datagrams of the current timed try count (a late one from an earlier try not)
  Node() {
    std::string err;
    link = link::CreateGnsLink(&err);
    if (!link) std::printf("CreateGnsLink: %s\n", err.c_str());
    mesh = std::make_unique<mesh::Mesh>(mesh::Callbacks{
        [this](uint32_t f, const uint8_t* d, size_t n) {
          uint32_t tag = 0;
          if (n >= 4 + 8 + 4) std::memcpy(&tag, d + 12, 4);
          if (n >= 4 + 8 + 4 && std::memcmp(d, "TIME", 4) == 0 && tag == time_tag) {
            int64_t sent;
            std::memcpy(&sent, d + 4, 8);
            int64_t now = Clock::now().time_since_epoch().count();
            delays_us.push_back(std::chrono::duration<double, std::micro>(Clock::duration(now - sent)).count());
          }
          game.push_back({f, std::vector<uint8_t>(d, d + n)});
        },
        [this](uint32_t f, const uint8_t* d, size_t n) { app.push_back({f, std::vector<uint8_t>(d, d + n)}); },
        nullptr, [](const std::string& s) { std::printf("  notice: %s\n", s.c_str()); }});
  }
};

mesh::Config Cfg(uint64_t id, const char* name, uint16_t port, bool reachable) {
  mesh::Config c;
  c.self_id = (0xFEull << 56) | id;  // IP players: top byte 0xFE, as vnet makes them
  c.name = name;
  c.admission = {"2.04", "all", "0.1", "none"};
  c.listen_port = port;
  c.reachable = reachable;
  c.advertised_host = reachable ? "127.0.0.1" : "";
  return c;
}

// This process's UDP sockets: how many there are, and how many are bound to anything but 127.0.0.1 / ::1.
// Windows asks the user to allow a program that binds a non-loopback address, and every worktree's test exe is a
// new program, so every socket this test opens must be loopback (T-recomp-fork-tests-loopback-bind).
#if defined(_WIN32)
void CountOurUdpSockets(int* total, int* not_loopback) {
  *total = *not_loopback = 0;
  const DWORD pid = GetCurrentProcessId();
  for (ULONG family : {static_cast<ULONG>(AF_INET), static_cast<ULONG>(AF_INET6)}) {
    std::vector<uint8_t> buf(1 << 16);
    DWORD size = static_cast<DWORD>(buf.size());
    DWORD rc = GetExtendedUdpTable(buf.data(), &size, FALSE, family, UDP_TABLE_OWNER_PID, 0);
    if (rc == ERROR_INSUFFICIENT_BUFFER) {
      buf.resize(size);
      rc = GetExtendedUdpTable(buf.data(), &size, FALSE, family, UDP_TABLE_OWNER_PID, 0);
    }
    if (rc != NO_ERROR) {
      std::printf("  GetExtendedUdpTable(%lu) failed: %lu\n", family, rc);
      ++*not_loopback;
      continue;
    }
    if (family == AF_INET) {
      const auto* t = reinterpret_cast<const MIB_UDPTABLE_OWNER_PID*>(buf.data());
      for (DWORD i = 0; i < t->dwNumEntries; ++i) {
        if (t->table[i].dwOwningPid != pid) continue;
        ++*total;
        if (ntohl(t->table[i].dwLocalAddr) != 0x7F000001) {
          ++*not_loopback;
          std::printf("  UDP socket on 0x%08lx port %u is not loopback\n", ntohl(t->table[i].dwLocalAddr),
                      ntohs(static_cast<u_short>(t->table[i].dwLocalPort)));
        }
      }
    } else {
      const auto* t = reinterpret_cast<const MIB_UDP6TABLE_OWNER_PID*>(buf.data());
      static const uint8_t kLoop6[16] = {0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1};
      for (DWORD i = 0; i < t->dwNumEntries; ++i) {
        if (t->table[i].dwOwningPid != pid) continue;
        ++*total;
        if (std::memcmp(t->table[i].ucLocalAddr, kLoop6, 16) != 0) {
          ++*not_loopback;
          std::printf("  UDP6 socket on port %u is not loopback\n", ntohs(static_cast<u_short>(t->table[i].dwLocalPort)));
        }
      }
    }
  }
}
#else
void CountOurUdpSockets(int* total, int* not_loopback) {
  *total = *not_loopback = 0;
  for (int fd = 3; fd < 1024; ++fd) {
    int type = 0;
    socklen_t n = sizeof(type);
    if (getsockopt(fd, SOL_SOCKET, SO_TYPE, &type, &n) != 0 || type != SOCK_DGRAM) continue;
    sockaddr_storage at{};
    n = sizeof(at);
    if (getsockname(fd, reinterpret_cast<sockaddr*>(&at), &n) != 0) continue;
    if (at.ss_family != AF_INET && at.ss_family != AF_INET6) continue;
    ++*total;
    const bool loop = at.ss_family == AF_INET
                          ? ntohl(reinterpret_cast<const sockaddr_in*>(&at)->sin_addr.s_addr) == INADDR_LOOPBACK
                          : IN6_IS_ADDR_LOOPBACK(&reinterpret_cast<const sockaddr_in6*>(&at)->sin6_addr);
    if (!loop) ++*not_loopback, std::printf("  UDP socket %d is not loopback\n", fd);
  }
}
#endif

template <class Pred>
bool PumpUntil(std::vector<Node*> nodes, Pred done, int timeout_ms) {
  auto end = Clock::now() + std::chrono::milliseconds(timeout_ms);
  while (Clock::now() < end) {
    for (auto* n : nodes) n->mesh->Pump();
    if (done()) return true;
    std::this_thread::sleep_for(std::chrono::microseconds(200));
  }
  return false;
}

int CheckEncrypted(Node& n, const char* who) {
  int checked = 0;
  for (auto& m : n.mesh->Members()) {
    if (m.vaddr == n.mesh->SelfAddress()) continue;
    link::ConnId c = n.mesh->RouteConn(m.vaddr);
    link::Info info;
    CHECK(c != link::kNoConn && n.link->GetInfo(c, &info) && info.connected);
    if (c == link::kNoConn || !n.link->GetInfo(c, &info)) continue;
    if (!info.encrypted) std::printf("  %s -> %s: UNENCRYPTED\n", who, m.name.c_str());
    CHECK(info.encrypted);
    ++checked;
  }
  return checked;
}

int main() {
#if defined(_WIN32)
  timeBeginPeriod(1);  // as the game does (game_fixes.cpp): 1 ms sleeps
#endif
  // As a start with --hod.listen=127.0.0.1 does it (startup.cpp); before the first Listen: no firewall prompt for
  // this exe.
  CHECK(link::GnsListenAddress() == 0);  // the default: every interface
  {
    game::LaunchArgs a;
    a.online = "ip-host";
    a.listen = "127.0.0.1";
    game::LaunchOptions o;
    CHECK(game::ParseLaunch(a, nullptr, &o, nullptr));
    link::SetGnsListenAddress(o.listen_ip4);
    if (!link::GnsListenLoopbackOnly()) return std::printf("FAIL: hod.listen=127.0.0.1 not taken\n"), 1;
  }
  CHECK(link::GnsListenLoopbackOnly());
  std::string err;
  // Ports base+0..7 (T-recomp-fork-test-link-gns-flaky): Windows process ids are multiples of 4.
  const uint16_t base = static_cast<uint16_t>(47671 + 8 * (ProcessId() / 4 % 180));
  const std::string host_at = "127.0.0.1:" + std::to_string(base);
  const std::string j1_at = "127.0.0.1:" + std::to_string(base + 3);
  std::printf("  ports %u-%u\n", unsigned(base), unsigned(base + 7));
  {
    Node host, j1, j2, j3;
    const std::string key = mesh::MakeJoinKey();
    CHECK(host.mesh->Host(host.link.get(), Cfg(0x1111, "Host", base, true), key, &err));
    CHECK(j1.mesh->Join(j1.link.get(), Cfg(0x2222, "One", base + 1, true), host_at, key, &err));
    std::vector<Node*> all = {&host, &j1};
    CHECK(PumpUntil(all, [&] { return j1.mesh->state() == mesh::State::kInSession; }, 5000));
    CHECK(j2.mesh->Join(j2.link.get(), Cfg(0x3333, "Two", base + 2, true), host_at, key, &err));
    all.push_back(&j2);
    mesh::Member m;
    CHECK(PumpUntil(all, [&] {
      return j2.mesh->state() == mesh::State::kInSession && j2.mesh->FindByAddress(j1.mesh->SelfAddress(), &m) &&
             m.direct;
    }, 5000));
    // j3 is not reachable: its traffic to the joiners goes through the host.
    CHECK(j3.mesh->Join(j3.link.get(), Cfg(0x4444, "Three", 0, false), host_at, key, &err));
    all.push_back(&j3);
    CHECK(PumpUntil(all, [&] {
      return j3.mesh->state() == mesh::State::kInSession && j1.mesh->Members().size() == 4;
    }, 5000));
    std::printf("  members up: %zu\n", host.mesh->Members().size());

    // Every member sees the 3 others; relayed pairs are checked on their link to the host.
    int checked = CheckEncrypted(host, "host") + CheckEncrypted(j1, "j1") + CheckEncrypted(j2, "j2") +
                  CheckEncrypted(j3, "j3");
    std::printf("  links checked encrypted: %d of 12 routes\n", checked);
    CHECK(checked == 12);

    // Direct j2 -> j1, timed. Two runs: a receiver that polls without pause (what the library itself adds), and
    // one that polls every 1 ms like the game's pump thread (what a player gets at most).
    const uint32_t a1 = j1.mesh->SelfAddress();
    const bool plant = GetEnvironmentVariableA("HOD_TEST_PLANT_SLOW", nullptr, 0) != 0;
    // Returns whether this run met the delivery count and the median limit; a send that fails is always a failure.
    auto timed = [&](const char* label, bool spin, double limit_us) -> bool {
      j1.delays_us.clear();
      ++j1.time_tag;
      for (int i = 0; i < 300; ++i) {
        uint8_t buf[64] = {'T', 'I', 'M', 'E'};
        int64_t now = Clock::now().time_since_epoch().count();
        std::memcpy(buf + 4, &now, 8);
        std::memcpy(buf + 12, &j1.time_tag, 4);
        CHECK(j2.mesh->SendGame(a1, buf, sizeof(buf)));
        auto end = Clock::now() + std::chrono::milliseconds(200);
        if (plant) std::this_thread::sleep_for(std::chrono::milliseconds(2));
        while (j1.delays_us.size() <= static_cast<size_t>(i) && Clock::now() < end) {
          for (auto* n : all) n->mesh->Pump();
          if (spin) std::this_thread::yield();
          else std::this_thread::sleep_for(std::chrono::milliseconds(1));
        }
        std::this_thread::sleep_for(std::chrono::milliseconds(1));
      }
      if (j1.delays_us.empty()) {
        std::printf("  %s: nothing delivered\n", label);
        return false;
      }
      auto d = j1.delays_us;
      std::sort(d.begin(), d.end());
      std::printf("  %s: send to delivery median %.0f us, p95 %.0f us, max %.0f us (n=%zu)\n", label,
                  d[d.size() / 2], d[d.size() * 95 / 100], d.back(), d.size());
      // unreliable lane: a rare loss on loopback is not a failure
      return d.size() >= 295 && d[d.size() / 2] < limit_us;
    };
    auto timed_tries = [&](const char* label, bool spin, double limit_us) {
      const busy::Result r = busy::Timed(label, [&] { return timed(label, spin, limit_us); });
      if (r.ok) return;
      std::printf("FAIL %s:%d: %s: delivery >= 295 of 300 and median < %.0f us, in try %d%s\n", __FILE__, __LINE__, label,
                  limit_us, r.tries, r.busy ? " (the PC was too busy to measure)" : "");
      ++g_failures;
    };
    timed_tries("direct, receiver spinning", true, 1000.0);   // F7 target: 1 ms or less added by the transport
    // Informational: Sleep(1) runs long on Windows; F7.2's pump uses a ~0.5 ms high-resolution timer instead.
    timed_tries("direct, receiver polling every 1 ms", false, 5000.0);

    // The waits the link log reports (Info::recv, queue_us): every timed packet was counted, on the game lane only.
    {
      link::Info in;
      CHECK(j1.link->GetInfo(j1.mesh->RouteConn(j2.mesh->SelfAddress()), &in));
      std::printf("  j1 from j2: %llu game packets, waited %.0f us on average, %llu over 1 ms; send queue %lld us\n",
                  static_cast<unsigned long long>(in.recv.count),
                  in.recv.count ? double(in.recv.sum_us) / double(in.recv.count) : 0.0,
                  static_cast<unsigned long long>(in.recv.over_1ms), static_cast<long long>(in.queue_us));
      CHECK(in.recv.count >= 590 && in.recv.sum_us > 0);  // (no limit on the wait: a busy PC)
      CHECK(in.queue_us >= 0 && in.queue_us < 1000000 && !in.relayed);
      // What goes over the line (Info::rate): the library's figures come at the end of its 5 s intervals, and the sender's
      // bytes are the receiver's. 100 bytes every 10 ms or so.
      link::Info out;
      auto next = Clock::now();
      const uint8_t load[100] = {};
      const bool counted = PumpUntil(all, [&] {
        if (Clock::now() >= next) {
          next = Clock::now() + std::chrono::milliseconds(10);
          j2.mesh->SendGame(a1, load, sizeof(load));
        }
        return j1.link->GetInfo(j1.mesh->RouteConn(j2.mesh->SelfAddress()), &in) &&
               j2.link->GetInfo(j2.mesh->RouteConn(a1), &out) && in.rate.in_packets > 20 && out.rate.out_packets > 20;
      }, 16000);
      std::printf("  j2 to j1: sent %.0f bytes in %.1f packets a second, received %.0f in %.1f\n", out.rate.out_bytes,
                  out.rate.out_packets, in.rate.in_bytes, in.rate.in_packets);
      CHECK(counted && out.rate.out_bytes > out.rate.out_packets * 60 && in.rate.in_bytes > in.rate.in_packets * 60);
    }

    // Relayed j3 -> j1: game and app.
    const size_t before = j1.game.size();
    CHECK(j3.mesh->SendGame(a1, "relay", 5));
    CHECK(j3.mesh->SendApp(a1, "app!", 4));
    CHECK(PumpUntil(all, [&] { return j1.game.size() > before && !j1.app.empty(); }, 2000));
    if (j1.game.size() > before) CHECK(j1.game.back().first == j3.mesh->SelfAddress());
    if (!j1.app.empty()) CHECK(j1.app[0].first == j3.mesh->SelfAddress());

    // Wrong key.
    Node bad;
    CHECK(bad.mesh->Join(bad.link.get(), Cfg(0x5555, "Bad", 0, false), host_at, "WRONGKEY", &err));
    all.push_back(&bad);
    CHECK(PumpUntil(all, [&] { return bad.mesh->state() == mesh::State::kRefused; }, 5000));
    CHECK(bad.mesh->refusal() == "wrong join key");
    std::printf("  refused: %s\n", bad.mesh->refusal().c_str());

    // Every listener and every outgoing socket so far: 127.0.0.1 only. Five links: three listen (host, j1, j2),
    // and each joiner (j1, j2, j3, bad) has its own outgoing sockets, so there are at least seven.
    int udp_total = 0, udp_wide = 0;
    CountOurUdpSockets(&udp_total, &udp_wide);
    std::printf("  UDP sockets: %d, not loopback: %d\n", udp_total, udp_wide);
    CHECK(udp_total >= 7);
    CHECK(udp_wide == 0);

    for (auto* n : all) n->mesh->Leave();

    // The same links serve a second session after Leave(): roles swapped, messages flow both ways.
    const std::string key2 = mesh::MakeJoinKey();
    CHECK(j1.mesh->Host(j1.link.get(), Cfg(0x2222, "One", base + 3, true), key2, &err));
    CHECK(host.mesh->Join(host.link.get(), Cfg(0x1111, "Host", 0, false), j1_at, key2, &err));
    std::vector<Node*> again = {&host, &j1};
    CHECK(PumpUntil(again, [&] { return host.mesh->state() == mesh::State::kInSession; }, 5000));
    const size_t h_before = host.app.size(), j_before = j1.app.size();
    CHECK(host.mesh->SendApp(j1.mesh->SelfAddress(), "up", 2));
    CHECK(j1.mesh->SendApp(host.mesh->SelfAddress(), "down", 4));
    CHECK(PumpUntil(again, [&] { return host.app.size() > h_before && j1.app.size() > j_before; }, 3000));
    std::printf("  second session on the same links: %s\n",
                host.mesh->state() == mesh::State::kInSession ? "up" : "FAILED");
    for (auto* n : again) n->mesh->Leave();
  }
  // Three games on this PC while the host is on Steam (--hod.online=steam-host --hod.ipjoin=true): the host's dual
  // link (its Steam half a fake one) listens for IP on 127.0.0.1 only, and two IP joiners play in it.
  {
    online_test::FakeNet steam_net;
    auto dual = link::CreateDualLink(std::make_unique<online_test::FakeLink>(&steam_net, "steam:1"),
                                     link::CreateGnsLink(&err));
    Node host, j1, j2;
    host.link = std::move(dual);
    mesh::Config hc = Cfg(0x1111, "SteamHost", base + 4, false);
    hc.kind = link::Kind::kSteam;
    hc.self_id = (0x01100001ull << 32) | 1;  // a SteamID64
    const std::string key = mesh::MakeJoinKey(), at = "127.0.0.1:" + std::to_string(base + 4);
    CHECK(host.mesh->Host(host.link.get(), hc, key, &err));
    CHECK(j1.mesh->Join(j1.link.get(), Cfg(0x2222, "One", base + 5, true), at, key, &err));
    CHECK(j2.mesh->Join(j2.link.get(), Cfg(0x3333, "Two", base + 6, true), at, key, &err));
    std::vector<Node*> all = {&host, &j1, &j2};
    CHECK(PumpUntil(all, [&] { return j1.mesh->Members().size() == 3 && j2.mesh->Members().size() == 3; }, 5000));
    CHECK(j1.mesh->SendApp(j2.mesh->SelfAddress(), "hi", 2) && host.mesh->SendApp(j1.mesh->SelfAddress(), "yo", 2));
    CHECK(PumpUntil(all, [&] { return !j2.app.empty() && !j1.app.empty(); }, 3000));
    int total = 0, wide = 0;
    CountOurUdpSockets(&total, &wide);
    std::printf("  host on Steam, two IP joiners: %zu members, UDP sockets %d, not loopback %d\n",
                host.mesh->Members().size(), total, wide);
    CHECK(total >= 5 && wide == 0);  // three listeners and each joiner's socket to the host
    for (auto* n : all) n->mesh->Leave();
  }
  // An address this PC does not have: refused, and the error names it. (192.0.2.1: a documentation address.)
  {
    link::SetGnsListenAddress(0xC0000201);
    auto l = link::CreateGnsLink(&err);
    err.clear();
    CHECK(!l->Listen(base + 7, &err) && err.find("192.0.2.1") != std::string::npos);
    std::printf("  %s\n", err.c_str());
    link::SetGnsListenLoopbackOnly(true);
  }
  link::ShutdownGnsLibrary();
  if (g_failures) {
    std::printf("test_link_gns: %d failure(s)\n", g_failures);
    return 1;
  }
  std::printf("test_link_gns: all passed\n");
  return 0;
}
