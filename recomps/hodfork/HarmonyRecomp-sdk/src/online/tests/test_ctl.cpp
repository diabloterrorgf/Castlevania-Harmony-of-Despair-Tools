// OpenHoD online (F7.5): the Mod Loader's control messages (ctl.h): base64, the addressed form, and the relay over
// vnet hosting on a fake link with a raw mesh joiner. Run by src/online/tests/run_tests.cmd.
#include <chrono>
#include <cstdio>
#include <string>
#include <vector>

#include "../game/ctl.h"
#include "../game/vnet.h"
#include "../mesh/mesh.h"
#include "fake_link.h"

using namespace online;
namespace ctl = online::game::ctl;
using online_test::FakeLink;
using online_test::FakeNet;

static int g_failures = 0;
#define CHECK(cond)                                               \
  do {                                                            \
    if (!(cond)) {                                                \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
      ++g_failures;                                               \
    }                                                             \
  } while (0)

struct RawGot {
  uint32_t from;
  std::vector<uint8_t> data;
};

struct Raw {
  FakeLink link;
  mesh::Mesh mesh;
  std::vector<RawGot> app;
  Raw(FakeNet* net, const std::string& addr)
      : link(net, addr),
        mesh(mesh::Callbacks{nullptr,
                             [this](uint32_t f, const uint8_t* d, size_t n) {
                               app.push_back({f, std::vector<uint8_t>(d, d + n)});
                             },
                             nullptr, nullptr}) {}
};

static uint64_t g_t = 1000;
static void Pump(Raw& r, int rounds) {
  for (int i = 0; i < rounds; ++i, ++g_t) {
    vnet::PumpOnce(g_t);
    r.mesh.Pump(g_t);
  }
}

static uint64_t Now() {
  return static_cast<uint64_t>(std::chrono::duration_cast<std::chrono::milliseconds>(
                                   std::chrono::steady_clock::now().time_since_epoch())
                                   .count());
}

static std::vector<uint8_t> V(const std::string& s) { return std::vector<uint8_t>(s.begin(), s.end()); }

int main() {
  // Base64: round trips of every tail length; bad text refused.
  {
    for (size_t n = 0; n < 40; ++n) {
      std::vector<uint8_t> in(n), back;
      for (size_t i = 0; i < n; ++i) in[i] = static_cast<uint8_t>(i * 37 + 5);
      const std::string t = ctl::Base64Encode(in.data(), in.size());
      CHECK(t.size() == (n + 2) / 3 * 4);
      CHECK(ctl::Base64Decode(t, &back) && back == in);
    }
    std::vector<uint8_t> out;
    CHECK(ctl::Base64Encode(V("Man").data(), 3) == "TWFu");
    CHECK(ctl::Base64Encode(V("Ma").data(), 2) == "TWE=");
    CHECK(ctl::Base64Encode(V("M").data(), 1) == "TQ==");
    CHECK(ctl::Base64Decode("TWE=", &out) && out == V("Ma"));
    CHECK(!ctl::Base64Decode("TWE", &out));     // not a multiple of 4
    CHECK(!ctl::Base64Decode("TW=E", &out));    // '=' in the middle
    CHECK(!ctl::Base64Decode("TWE=TWFu", &out));  // '=' before the end
    CHECK(!ctl::Base64Decode("TW E", &out));    // a space
    CHECK(!ctl::Base64Decode("TWF=", &out));    // non-zero bits under '=' (not canonical)
    CHECK(!ctl::Base64Decode("T===", &out));
  }
  // The addressed form.
  {
    std::string to;
    std::vector<uint8_t> d;
    CHECK(ctl::ParseAddressed("all:TWFu", &to, &d) && to == "all" && d == V("Man"));
    CHECK(ctl::ParseAddressed("FE00000000003333:TQ==", &to, &d) && to == "fe00000000003333" && d == V("M"));
    CHECK(!ctl::ParseAddressed("fe0000000000333:TQ==", &to, &d));  // 15 digits
    CHECK(!ctl::ParseAddressed("fe0000000000333g:TQ==", &to, &d));
    CHECK(!ctl::ParseAddressed("all", &to, &d));
    CHECK(!ctl::ParseAddressed("all:T", &to, &d));
    CHECK(ctl::Line(0xFE00000000003333ull, V("Man").data(), 3) == "{\"ctl\": \"fe00000000003333:TWFu\"}");
    CHECK(ctl::FailLine("all") == "{\"ctlfail\": \"all\"}");
  }

  // The relay: vnet hosts on a fake link; two raw mesh joiners.
  const mesh::Admission adm{"2.04", "all", "0.1", ""};
  FakeNet net;
  FakeLink host_link(&net, "h:1");
  Raw j1(&net, "a:1");
  Raw j2(&net, "b:1");
  vnet::SetManualPump(true);
  vnet::Options o;
  o.mode = vnet::Mode::kIpHost;
  o.name = "Hoster";
  o.port = 1;
  o.advertise = "h";
  std::string err;
  CHECK(vnet::Start(o, adm, &host_link, &err));
  std::string addr, key;
  CHECK(mesh::ParseJoinString(vnet::JoinString(), &addr, &key));
  auto cfg = [&](uint64_t id, const char* name) {
    mesh::Config c;
    c.self_id = id;
    c.name = name;
    c.admission = adm;
    return c;
  };
  const uint64_t p1 = 0xFE00000000003333ull, p2 = 0xFE00000000004444ull;
  CHECK(j1.mesh.Join(&j1.link, cfg(p1, "One"), "h:1", key, &err));
  CHECK(j2.mesh.Join(&j2.link, cfg(p2, "Two"), "h:1", key, &err));
  for (int i = 0; i < 10; ++i) {
    Pump(j1, 1);
    j2.mesh.Pump(g_t);
  }
  const uint32_t ah = vnet::SelfAddress();
  CHECK(ah && vnet::Members().size() == 3);

  // Off: nothing is queued.
  {
    std::string why;
    CHECK(!ctl::Queue(ctl::Hex16(p1) + ":TWFu", &why) && why == "online is not up");
  }
  std::vector<std::string> lines;
  ctl::Enable([&](const std::string& l) { lines.push_back(l); });

  // In: a member's message reaches the pipe as its peer id and the bytes.
  {
    std::vector<uint8_t> m{vnet::kChannelControl};
    for (uint8_t c : V("hello")) m.push_back(c);
    CHECK(j1.mesh.SendApp(ah, m.data(), m.size()));
    Pump(j1, 2);
    CHECK(lines.size() == 1 && !lines.empty() && lines[0] == ctl::Line(p1, V("hello").data(), 5));
    lines.clear();
  }
  // Out: to one member, then to all, in order; never to ourselves; bad and too big refused.
  {
    std::string why;
    CHECK(ctl::Queue(ctl::Hex16(p1) + ":" + ctl::Base64Encode(V("a").data(), 1), &why));
    CHECK(ctl::Queue(ctl::Hex16(p1) + ":" + ctl::Base64Encode(V("b").data(), 1), &why));
    CHECK(ctl::Queue("all:" + ctl::Base64Encode(V("c").data(), 1), &why));
    CHECK(ctl::OutboxBytes() == 4);
    ctl::Flush();
    CHECK(ctl::OutboxBytes() == 0);
    for (int i = 0; i < 3; ++i) {
      Pump(j1, 1);
      j2.mesh.Pump(g_t);
    }
    std::vector<uint8_t> a{vnet::kChannelControl, 'a'}, b{vnet::kChannelControl, 'b'}, c{vnet::kChannelControl, 'c'};
    CHECK(j1.app.size() == 3);
    if (j1.app.size() == 3) CHECK(j1.app[0].data == a && j1.app[1].data == b && j1.app[2].data == c);
    CHECK(j2.app.size() == 1 && !j2.app.empty() && j2.app[0].data == c);
    CHECK(!ctl::Queue(ctl::Hex16(vnet::SelfId()) + ":TWFu", &why) && why == "not to ourselves");
    CHECK(!ctl::Queue("nope", &why));
    CHECK(!ctl::Queue(ctl::Hex16(p1) + ":", &why));  // empty
    std::vector<uint8_t> big(ctl::kMaxMessage + 1, 7);
    CHECK(!ctl::Queue(ctl::Hex16(p1) + ":" + ctl::Base64Encode(big.data(), big.size()), &why));
    big.pop_back();
    CHECK(ctl::Queue(ctl::Hex16(p1) + ":" + ctl::Base64Encode(big.data(), big.size()), &why));  // the largest
    ctl::Flush();
    Pump(j1, 2);
    CHECK(j1.app.size() == 4 && !j1.app.empty() && j1.app.back().data.size() == ctl::kMaxMessage + 1);
    CHECK(lines.empty());
  }
  // A peer that is not a member: reported at the next flush.
  {
    std::string why;
    CHECK(ctl::Queue("fe00000000009999:TWFu", &why));
    ctl::Flush();
    CHECK(lines.size() == 1 && !lines.empty() && lines[0] == ctl::FailLine("fe00000000009999"));
    CHECK(ctl::OutboxBytes() == 0);
    lines.clear();
  }
  // A member gone offline: kept (in order) until kGiveUpMs, then dropped and reported once; the outbox is bounded.
  {
    j2.link.Crash();
    for (int i = 0; i < 4; ++i) Pump(j1, 1);
    bool off = false;
    for (const auto& m : vnet::Members())
      if (m.peer_id == p2) off = !m.online;
    CHECK(off);
    std::string why;
    CHECK(ctl::Queue(ctl::Hex16(p2) + ":TWFu", &why));
    CHECK(ctl::Queue(ctl::Hex16(p2) + ":TWE=", &why));
    ctl::Flush();
    CHECK(ctl::OutboxBytes() == 5 && lines.empty());
    std::vector<uint8_t> big(ctl::kMaxMessage, 1);
    const std::string big_value = ctl::Hex16(p2) + ":" + ctl::Base64Encode(big.data(), big.size());
    int taken = 0;
    while (ctl::Queue(big_value, &why) && taken < 100) ++taken;
    CHECK(taken == 15 && why == "outbox full");  // 4 MB / 256 KB = 16, less the 5 bytes waiting
    ctl::Flush(Now() + ctl::kGiveUpMs);
    CHECK(lines.size() == 1 && !lines.empty() && lines[0] == ctl::FailLine(ctl::Hex16(p2)));
    CHECK(ctl::OutboxBytes() == 0);
    lines.clear();
  }
  ctl::Disable();
  // A room by code: no mods or chapters, whatever a Mod Loader (here or there) sends. Small words pass, up to a sum.
  {
    lines.clear(), j1.app.clear();
    ctl::Enable([&](const std::string& l) { lines.push_back(l); }, true);
    const auto text = [&](const std::string& to, size_t n, uint8_t first) {
      std::vector<uint8_t> d(n, 9);
      d[0] = first;
      return to + ":" + ctl::Base64Encode(d.data(), d.size());
    };
    std::string why;
    const std::string one = ctl::Hex16(p1);
    CHECK(ctl::Queue(text(one, 300, 1), &why));   // (a setup summary)
    CHECK(!ctl::Queue(text(one, 192 * 1024, 0x53), &why) && why == ctl::kCodeRoom);  // (a piece of a file, as roomshare.py cuts it)
    CHECK(!ctl::Queue(text("all", ctl::kMaxCodeRoomMessage + 1, 0x53), &why) && why == ctl::kCodeRoom);
    size_t passed = 300;
    for (int i = 0; i < 100; ++i) {   // ... and in small pieces
      if (ctl::Queue(text(one, 16 * 1024, 0x53), &why)) passed += 16 * 1024;
      ctl::Flush();
      Pump(j1, 1);
    }
    CHECK(passed <= ctl::kMaxCodeRoomTotal && passed > ctl::kMaxCodeRoomTotal - 16 * 1024 && why == ctl::kCodeRoom);
    size_t arrived = 0;
    for (auto& a : j1.app) arrived += a.data.size() - 1;
    CHECK(arrived == passed);
    CHECK(ctl::FailLine(one, ctl::kCodeRoom) == "{\"ctlfail\": \"" + one + "\", \"why\": \"code_room\"}");
    // The other way: a changed game over there sends it all the same.
    lines.clear();
    std::vector<uint8_t> piece(1 + 192 * 1024, 7), small(1 + 16 * 1024, 7);
    piece[0] = small[0] = vnet::kChannelControl;
    CHECK(j1.mesh.SendApp(ah, piece.data(), piece.size()));
    Pump(j1, 2);
    CHECK(lines.empty());
    for (int i = 0; i < 40; ++i) j1.mesh.SendApp(ah, small.data(), small.size()), Pump(j1, 1);
    CHECK(lines.size() == 16);
    ctl::Disable();
    ctl::Enable([&](const std::string&) {});   // (the next game, by address: as ever)
    CHECK(ctl::Queue(text(one, 192 * 1024, 0x53), &why));
    ctl::Disable();
  }
  {
    std::string why;
    CHECK(!ctl::Queue(ctl::Hex16(p1) + ":TWFu", &why));
  }
  vnet::Stop();

  if (g_failures) {
    std::printf("test_ctl: %d failure(s)\n", g_failures);
    return 1;
  }
  std::printf("test_ctl: OK\n");
  return 0;
}
