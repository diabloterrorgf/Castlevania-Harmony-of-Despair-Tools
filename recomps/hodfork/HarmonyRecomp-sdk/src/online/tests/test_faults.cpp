// OpenHoD online: R1 H9 test faults (faults.h). Run by src/online/tests/run_tests.cmd.
#include <cstdio>
#include <string>

#include "../game/faults.h"

using namespace online;

static int g_failures = 0;
#define CHECK(cond)                                               \
  do {                                                            \
    if (!(cond)) {                                                \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
      ++g_failures;                                               \
    }                                                             \
  } while (0)

int main() {
  // Parse.
  {
    faults::Config c;
    std::string err;
    CHECK(faults::Parse("", &c, &err) && !c.Any());
    CHECK(faults::Parse("drop=10, burst=20,burst_every=4000,delay=80,jitter=40,to=10.1.2.3,type=3", &c, &err));
    CHECK(c.drop_pct == 10 && c.burst == 20 && c.burst_every_ms == 4000 && c.delay_ms == 80 && c.jitter_ms == 40 &&
          c.to == 0x0A010203u && c.drop_type == 3 && c.Any());
    CHECK(faults::Describe(c).find("to 10.1.2.3") != std::string::npos);
    faults::Config keep = c;
    CHECK(!faults::Parse("drop=101", &c, &err) && !err.empty());
    CHECK(c.drop_pct == 10);  // (unchanged on a bad item)
    CHECK(!faults::Parse("loss=5", &c, &err));
    CHECK(!faults::Parse("to=10.1.2", &c, &err));
    CHECK(!faults::Parse("to=10.1.2.300", &c, &err));
    CHECK(!faults::Parse("delay=10,jitter=20", &c, &err));
    CHECK(!faults::Parse("drop=-1", &c, &err));
    (void)keep;
    CHECK(faults::Parse("rdelay=3000", &c, &err) && c.rdelay_ms == 3000 && c.delay_ms == 0 && c.Any());
    CHECK(faults::Describe(c).find("reliable messages held 3000 ms") != std::string::npos);
    CHECK(faults::Describe(faults::Config{}).find("reliable") == std::string::npos);
    CHECK(!faults::Parse("rdelay=60001", &c, &err) && !faults::Parse("rdelay=", &c, &err));
  }

  // rdelay: the hold, only to the chosen member; datagrams are left alone, and delay leaves the reliable lane alone.
  {
    faults::Engine e;
    faults::Config c;
    c.rdelay_ms = 3000;
    c.to = 0x0A000002;
    e.Configure(c, 1);
    uint64_t rel = 0;
    CHECK(e.Active() && e.HoldReliable(0x0A000002) == 3000 && e.HoldReliable(0x0A000003) == 0);
    CHECK(e.counts().rdelayed == 1);
    CHECK(e.Decide(0x0A000002, 10, &rel) && rel == 10);
    c = {};
    c.delay_ms = 80;
    e.Configure(c, 1);
    CHECK(e.HoldReliable(0x0A000002) == 0);
    faults::Engine off;
    CHECK(off.HoldReliable(1) == 0);
  }

  // rkind: rdelay holds that side kind alone (the spawn kind 7 held, the quit's END, kind 8, sent at once).
  {
    faults::Config c;
    std::string err;
    CHECK(faults::Parse("rdelay=20000,rkind=7", &c, &err) && c.rdelay_ms == 20000 && c.rdelay_kind == 7 && c.to == 0);
    CHECK(faults::Describe(c).find("held 20000 ms (side kind 7 only)") != std::string::npos);
    CHECK(!faults::Parse("rkind=7", &c, &err) && err.find("rkind needs rdelay") != std::string::npos);
    CHECK(!faults::Parse("rdelay=10,rkind=256", &c, &err) && !faults::Parse("rdelay=10,rkind=", &c, &err));
    CHECK(faults::Parse("rdelay=10", &c, &err) && c.rdelay_kind == -1);
    faults::Engine e;
    faults::Config k;
    k.rdelay_ms = 20000;
    k.rdelay_kind = 7;
    e.Configure(k, 1);
    CHECK(e.HoldReliable(0x0A000002, 7) == 20000 && e.HoldReliable(0x0A000002, 8) == 0 && e.HoldReliable(0x0A000002) == 0);
    CHECK(e.counts().rdelayed == 1);
    k.rdelay_kind = -1;
    e.Configure(k, 1);
    CHECK(e.HoldReliable(0x0A000002, 8) == 20000 && e.HoldReliable(0x0A000002) == 20000);  // (no rkind: every kind)
  }

  // knock: parsed, read by the easing, no datagram touched.
  {
    faults::Config k;
    std::string err;
    CHECK(faults::Parse("knock=300", &k, &err) && k.knock_px == 300 && k.Any());
    CHECK(faults::Parse("knock=-300", &k, &err) && k.knock_px == -300 && k.Any());
    CHECK(faults::Describe(k).find("-300 px") != std::string::npos);
    CHECK(!faults::Parse("knock=0", &k, &err) && !faults::Parse("knock=-", &k, &err) &&
          !faults::Parse("knock=--3", &k, &err) && !faults::Parse("knock=2001", &k, &err));
    faults::Engine e;
    CHECK(e.KnockPx() == 0);
    e.Configure(k, 1);
    uint64_t at = 0;
    CHECK(e.KnockPx() == -300 && e.Decide(1, 5, &at) && at == 5);  // (no datagram is touched)
  }

  // Drop percentage: 0 never, 100 always; only to the chosen member.
  {
    faults::Engine e;
    faults::Config c;
    c.drop_pct = 100;
    c.to = 0x0A000002;
    e.Configure(c, 1);
    uint64_t rel = 0;
    CHECK(e.Active());
    CHECK(e.Decide(0x0A000003, 10, &rel) && rel == 10);  // another member: untouched
    CHECK(!e.Decide(0x0A000002, 10, &rel));
    CHECK(e.counts().seen == 1 && e.counts().dropped == 1);
    c.drop_pct = 30;
    c.to = 0;
    e.Configure(c, 7);
    int dropped = 0;
    for (int i = 0; i < 10000; ++i)
      if (!e.Decide(0x0A000002, 10, &rel)) ++dropped;
    CHECK(dropped > 2700 && dropped < 3300);
    faults::Engine off;
    CHECK(!off.Active() && off.Decide(1, 5, &rel) && rel == 5);
  }

  // Bursts: N in a row, every burst_every ms.
  {
    faults::Engine e;
    faults::Config c;
    c.burst = 3;
    c.burst_every_ms = 1000;
    e.Configure(c, 1);
    uint64_t rel;
    CHECK(e.Decide(1, 0, &rel));     // (the first burst is burst_every after the first datagram)
    CHECK(e.Decide(1, 999, &rel));
    CHECK(!e.Decide(1, 1000, &rel));
    CHECK(!e.Decide(1, 1001, &rel));
    CHECK(!e.Decide(1, 1500, &rel));
    CHECK(e.Decide(1, 1501, &rel));
    CHECK(!e.Decide(1, 2000, &rel));
  }

  // Delay and jitter: the hold stays in [delay - jitter, delay + jitter] and spreads over it.
  {
    faults::Engine e;
    faults::Config c;
    c.delay_ms = 80;
    c.jitter_ms = 40;
    e.Configure(c, 3);
    uint64_t lo = ~0ull, hi = 0, rel;
    for (int i = 0; i < 2000; ++i) {
      CHECK(e.Decide(1, 1000, &rel));
      lo = rel < lo ? rel : lo;
      hi = rel > hi ? rel : hi;
    }
    CHECK(lo >= 1040 && hi <= 1120 && lo < 1050 && hi > 1110);
    CHECK(e.counts().delayed == 2000);
  }

  // The direct link to one player, cut once: by its name, and no datagram touched.
  {
    faults::Config k;
    std::string err;
    CHECK(faults::Parse("cutlink=Player C, delay=5", &k, &err) && k.cut_link == "Player C" && k.delay_ms == 5 && k.Any());
    CHECK(!faults::Parse("cutlink=", &k, &err) && !faults::Parse("cutlink", &k, &err));
    faults::Engine e;
    CHECK(!e.CutsLink("") && !e.CutsLink("C"));
    CHECK(faults::Parse("cutlink=C", &k, &err));
    e.Configure(k, 1);
    CHECK(e.Active() && !e.CutsLink("B") && !e.CutsLink("") && e.CutsLink("C") && e.CutsLink("C"));
    uint64_t rel;
    CHECK(e.Decide(1, 1, &rel) && rel == 1 && e.HoldReliable(1) == 0);
    e.UseCutLink();
    CHECK(!e.CutsLink("C"));
  }

  // A message type dropped once.
  {
    faults::Engine e;
    faults::Config c;
    c.drop_type = 3;
    e.Configure(c, 1);
    CHECK(!e.TakeDropType(9));
    CHECK(e.TakeDropType(3));
    CHECK(!e.TakeDropType(3));
    CHECK(e.counts().type_drops == 1);
    uint64_t rel;
    CHECK(e.Decide(1, 1, &rel) && rel == 1);  // (a type fault alone drops no datagram)
  }

  if (g_failures) {
    std::printf("test_faults: %d failure(s)\n", g_failures);
    return 1;
  }
  std::printf("test_faults: all passed\n");
  return 0;
}
