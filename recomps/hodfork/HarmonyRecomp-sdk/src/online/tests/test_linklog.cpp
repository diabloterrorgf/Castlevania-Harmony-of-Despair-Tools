// OpenHoD online: the log lines about each member's link (linklog.h). Run by src/online/tests/run_tests.cmd.
#include <cstdio>
#include <string>
#include <vector>

#include "../game/linklog.h"

using namespace online;
using namespace online::game::linklog;

static int g_failures = 0;
#define CHECK(cond)                                               \
  do {                                                            \
    if (!(cond)) {                                                \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
      ++g_failures;                                               \
    }                                                             \
  } while (0)

static bool Has(const std::string& s, const char* what) { return s.find(what) != std::string::npos; }

int main() {
  Log log;
  Peer p;
  p.vaddr = 0x0A000001;
  p.name = "Two";
  // Not connected yet: nothing is known, nothing is said.
  CHECK(log.Sample(1000, {p}).empty());
  p.conn = 7;
  p.info.remote = "steam:76561190000000001";
  CHECK(log.Sample(2000, {p}).empty());
  // Up: one line, then none while nothing changes.
  p.info.connected = true;
  p.info.relayed = true;
  p.info.ping_ms = 43;
  p.info.queue_us = 0;
  p.info.recv = {1000, 500000, 100};  // counted before the first look: not in the first report
  auto l = log.Sample(3000, {p});
  CHECK(l.size() == 1 && l[0] == "link to 'Two': Steam relay");
  CHECK(log.Sample(4000, {p}).empty());
  // Relay -> direct: the change, with what it was.
  p.info.relayed = false;
  l = log.Sample(5000, {p});
  CHECK(l.size() == 1 && l[0] == "link to 'Two': Steam direct (was Steam relay)");
  // A moment without a link says nothing, and the same route after it neither.
  Peer gone = p;
  gone.conn = link::kNoConn;
  gone.info = {};
  CHECK(log.Sample(6000, {gone}).empty());
  CHECK(log.Sample(7000, {p}).empty());
  // The first report 10 s after the first line: 200 packets, 0.25 ms each, 2 over 1 ms.
  for (int i = 0; i < 200; ++i) p.info.recv.Add(i < 2 ? 1001 : (50000 - 2002) / 198);
  p.info.queue_us = 1500;
  l = log.Sample(13000, {p});
  CHECK(l.size() == 1);
  if (l.size() == 1) {
    std::printf("  %s\n", l[0].c_str());
    CHECK(Has(l[0], "link to 'Two', Steam direct: 200 game packets in 10 s") && Has(l[0], "waited 0.25 ms on average") &&
          Has(l[0], "(1.0 % over 1 ms)") && Has(l[0], "longest seen 1.50 ms") && Has(l[0], "ping 43 ms"));
  }
  // Then once per 60 s, and only when packets came.
  for (uint64_t t = 14000; t < 73000; t += 1000) CHECK(log.Sample(t, {p}).empty());
  CHECK(log.Sample(73000, {p}).empty());
  // Another connection has its own counters: a smaller count is no underflow, and only new packets count.
  p.conn = 9;
  p.info.remote = "127.0.0.1:47661";
  p.info.recv = {5, 5, 0};
  p.through_host = true;
  l = log.Sample(74000, {p});
  CHECK(l.size() == 1 && l[0] == "link to 'Two': through the host (IP direct) (was Steam direct)");
  p.info.recv.Add(100);
  l = log.Sample(133000, {p});
  CHECK(l.size() == 1 && Has(l[0], ": 1 game packets in 60 s, each waited 0.10 ms"));
  // Counters that went back to nothing on the same link: no underflow, no report.
  Peer closed = p;
  closed.info.recv = {};
  CHECK(log.Sample(133500, {closed}).empty() && log.Sample(193000, {closed}).empty());
  // Gone and back: known anew.
  CHECK(log.Sample(194000, {}).empty());
  l = log.Sample(195000, {p});
  CHECK(l.size() == 1 && l[0] == "link to 'Two': through the host (IP direct)");
  // A route that changes at every look: one line in 10 s, with how many changes it stands for; the last one is told too.
  {
    Log flaps;
    Peer f = p;
    CHECK(flaps.Sample(1000, {f}).size() == 1);
    std::vector<std::string> told;
    for (uint64_t t = 2000; t <= 32000; t += 1000) {
      f.through_host = !f.through_host;
      for (auto& line : flaps.Sample(t, {f})) told.push_back(line);
    }
    CHECK(told.size() == 4);
    if (told.size() == 4) {
      CHECK(told[0] == "link to 'Two': IP direct (was through the host (IP direct))");
      CHECK(told[1] == "link to 'Two': IP direct (was IP direct, 10 changes)");
    }
    f.through_host = !f.through_host;
    CHECK(flaps.Sample(33000, {f}).empty() && flaps.Sample(41000, {f}).empty());
    l = flaps.Sample(42000, {f});
    CHECK(l.size() == 1 && Has(l[0], "through the host") && !Has(l[0], "changes"));
    CHECK(flaps.Sample(60000, {f}).empty());
  }
  // How much goes over the link: nothing counts before the library's first interval, then the average and the most.
  {
    Log bytes;
    Peer b;
    b.vaddr = 0x0A000002;
    b.name = "Three";
    b.conn = 3;
    b.info.connected = true;
    b.info.remote = "127.0.0.1:47661";
    b.info.rate = {0, 0, 0, 0};
    CHECK(bytes.Sample(1000, {b}).size() == 1);
    for (uint64_t t = 2000; t <= 6000; t += 1000) CHECK(bytes.Sample(t, {b}).empty());
    b.info.rate = {20.f, 2000.f, 10.f, 900.f};
    for (uint64_t t = 7000; t <= 8000; t += 1000) CHECK(bytes.Sample(t, {b}).empty());
    b.info.rate = {40.f, 4000.f, 30.f, 2900.f};
    for (uint64_t t = 9000; t <= 10000; t += 1000) CHECK(bytes.Sample(t, {b}).empty());
    b.info.rate = {0, 0, 0, 0};  // a quiet interval counts once traffic was seen
    l = bytes.Sample(11000, {b});
    CHECK(l.size() == 1 && l[0] ==
          "traffic with 'Three', IP direct: sent 2400 bytes in 24.0 packets a second (most 4000 bytes), received 1520 bytes in "
          "16.0 packets a second (most 2900 bytes), over 5 s");
    if (!l.empty()) std::printf("  %s\n", l[0].c_str());
    // Each report counts for itself.
    b.info.rate = {1.f, 100.f, 1.f, 50.f};
    for (uint64_t t = 12000; t <= 70000; t += 1000) CHECK(bytes.Sample(t, {b}).empty());
    l = bytes.Sample(71000, {b});
    CHECK(l.size() == 1 && Has(l[0], "sent 100 bytes in 1.0 packets") && Has(l[0], "(most 50 bytes), over 60 s"));
    // Another link: its first interval has to end, too. Unknown figures are no figures.
    b.conn = 4;
    b.info.rate = {0, 0, 0, 0};
    CHECK(bytes.Sample(72000, {b}).empty());
    b.info.rate = {};
    for (uint64_t t = 73000; t <= 131000; t += 1000) CHECK(bytes.Sample(t, {b}).empty());
    // Through the host: no figures of its own.
    b.through_host = true;
    b.info.rate = {5.f, 500.f, 5.f, 500.f};
    l = bytes.Sample(132000, {b});
    CHECK(l.size() == 1 && Has(l[0], "through the host"));
    CHECK(bytes.Sample(191000, {b}).empty());
    // Its own link for a while, then through the host again before the report: no figures under the wrong route.
    b.through_host = false;
    CHECK(bytes.Sample(192000, {b}).size() == 1 && bytes.Sample(193000, {b}).empty());
    b.through_host = true;
    for (uint64_t t = 194000; t <= 251000; t += 1000)
      for (const auto& line : bytes.Sample(t, {b})) CHECK(!Has(line, "traffic with"));
  }
  // A code room whose other player went silent: no way for a moment is no direct way. A direct one would be told.
  {
    Log code;
    Peer c;
    c.vaddr = 0x0A000003;
    c.name = "Four";
    c.conn = 5;
    c.info.connected = true;
    c.info.relayed = true;
    c.info.remote = "code:2";
    l = code.Sample(1000, {c});
    CHECK(l.size() == 1 && l[0] == "link to 'Four': Cloudflare relay");
    c.info.relayed = false;
    c.info.no_way = true;
    for (uint64_t t = 2000; t <= 90000; t += 1000) CHECK(code.Sample(t, {c}).empty());
    c.info.relayed = true;
    c.info.no_way = false;
    for (const auto& line : code.Sample(91000, {c})) CHECK(!Has(line, "(was"));
    c.info.relayed = false;
    l = code.Sample(92000, {c});
    CHECK(l.size() == 1 && l[0] == "link to 'Four': Cloudflare direct (was Cloudflare relay)");
  }
  // A negative wait (clock) counts as none.
  link::RecvWait w;
  w.Add(-5);
  CHECK(w.count == 1 && w.sum_us == 0 && w.over_1ms == 0);

  if (g_failures) {
    std::printf("test_linklog: %d failure(s)\n", g_failures);
    return 1;
  }
  std::printf("test_linklog: all passed\n");
  return 0;
}
