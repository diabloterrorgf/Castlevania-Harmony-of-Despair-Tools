// OpenHoD online: the R1 side channel (side.h: H1 send/drain, H4 stats, H5 capabilities) and vnet's H9 faults, with
// vnet hosting over a fake link and a raw mesh joiner. Run by src/online/tests/run_tests.cmd.
#include <chrono>
#include <cstdio>
#include <string>
#include <thread>
#include <vector>

#include "../game/members.h"
#include "../game/room.h"
#include "../game/side.h"
#include "../game/vnet.h"
#include "../mesh/mesh.h"
#include "fake_link.h"

using namespace online;
using online_test::FakeLink;
using online_test::FakeNet;

static int g_failures = 0;
namespace online::game::members {
bool Refresh() { return false; }  // (members_guest.cpp's: the game's list)
}  // namespace online::game::members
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
  std::vector<RawGot> game, app;
  Raw(FakeNet* net, const std::string& addr)
      : link(net, addr),
        mesh(mesh::Callbacks{
            [this](uint32_t f, const uint8_t* d, size_t n) { game.push_back({f, std::vector<uint8_t>(d, d + n)}); },
            [this](uint32_t f, const uint8_t* d, size_t n) { app.push_back({f, std::vector<uint8_t>(d, d + n)}); },
            nullptr, nullptr}) {}
};

static uint64_t g_t = 1000;
void Pump(Raw& r, int rounds) {
  for (int i = 0; i < rounds; ++i, ++g_t) {
    vnet::PumpOnce(g_t);
    r.mesh.Pump(g_t);
  }
}

std::vector<uint8_t> Bytes(std::initializer_list<uint8_t> head, const std::string& tail = "") {
  std::vector<uint8_t> v(head);
  v.insert(v.end(), tail.begin(), tail.end());
  return v;
}

// The joiner's capability message: app channel 2, kind 1, ask flag, the list.
std::vector<uint8_t> CapsMsg(bool ask, const std::map<std::string, uint16_t>& caps) {
  auto v = Bytes({vnet::kChannelNetsync, 1, uint8_t(ask ? 1 : 0)});
  auto enc = side::EncodeCaps(caps);
  v.insert(v.end(), enc.begin(), enc.end());
  return v;
}

std::vector<side::Message> DrainAll() {
  std::vector<side::Message> out;
  side::Drain([&](const side::Message& m) { out.push_back(m); });
  return out;
}

int main() {
  const mesh::Admission adm{"2.04", "all", "0.1", "none"};

  // Capability lists round-trip; a cut or padded one is refused.
  {
    std::map<std::string, uint16_t> caps{{"r1", 1}, {"f75", 3}}, back;
    auto enc = side::EncodeCaps(caps);
    CHECK(side::DecodeCaps(enc.data(), enc.size(), &back) && back == caps);
    CHECK(!side::DecodeCaps(enc.data(), enc.size() - 1, &back));
    enc.push_back(0);
    CHECK(!side::DecodeCaps(enc.data(), enc.size(), &back));
    auto none = side::EncodeCaps({});
    CHECK(side::DecodeCaps(none.data(), none.size(), &back) && back.empty());
  }

  FakeNet net;
  FakeLink host_link(&net, "h:1");
  Raw j1(&net, "a:1");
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
  mesh::Config c;
  c.self_id = 0xFE00000000003333ull;
  c.name = "One";
  c.admission = adm;
  CHECK(j1.mesh.Join(&j1.link, c, "h:1", key, &err));
  Pump(j1, 8);
  const uint32_t ah = vnet::SelfAddress(), a1 = j1.mesh.SelfAddress();
  CHECK(ah && a1 && vnet::Members().size() == 2);

  // Off: nothing is sent or queued.
  CHECK(!side::Enabled() && !side::Send(side::Lane::kReliable, a1, "x", 1));

  // H5: Enable tells the member already in our capabilities and asks for theirs.
  side::SetCapabilities({{"r1", 1}});
  side::Enable();
  Pump(j1, 2);
  CHECK(j1.app.size() == 1);
  if (!j1.app.empty()) {
    CHECK(j1.app[0].from == ah && j1.app[0].data == CapsMsg(true, {{"r1", 1}}));
  }
  CHECK(!side::AllHave("r1", 1));  // (it has not answered)
  {  // The room goes by its own members: one still joining the group does not turn R1 off in a stage it isn't in
    using namespace online::game;
    CHECK(!RoomHas("r1", 1));  // (no room: as AllHave)
    CHECK(RoomHost() == ah);  // (no room: the group's host)
    CHECK(RoomRole() == 0);  // (alone, with the group connected: no guest)
    members::Member me, other;
    me.id = 1, me.vaddr = ah, me.local = me.host = true;
    other.id = 2, other.vaddr = a1;
    members::Set({me});
    CHECK(RoomRole() == 1);
    CHECK(RoomHas("r1", 1) && !RoomHas("r1", 2) && !RoomHas("f75", 1));
    members::Set({me, other});
    CHECK(!RoomHas("r1", 1));  // (it plays here: its word is needed)
    CHECK(RoomHost() == ah);
    me.host = false, other.host = true;  // (a room another member opened)
    members::Set({me, other});
    CHECK(RoomHost() == a1);
    CHECK(RoomRole() == 2);
    me.host = true, other.host = false;
    other.vaddr = 0;
    members::Set({me, other});
    CHECK(!RoomHas("r1", 1));  // (a member nobody can place yet: the whole group's word)
    me.host = false;
    members::Set({me});
    CHECK(!RoomHas("r1", 1));
    CHECK(RoomRole() == 2);  // (the host just left and nobody is it yet)
    members::Clear();
    CHECK(RoomRole() == 0);
  }
  uint16_t ver = 0;
  CHECK(!side::CapabilityOf(a1, "r1", &ver));
  auto reply = CapsMsg(false, {{"r1", 1}});
  CHECK(j1.mesh.SendApp(ah, reply.data(), reply.size()));
  Pump(j1, 2);
  CHECK(side::CapabilityOf(a1, "r1", &ver) && ver == 1);
  CHECK(side::AllHave("r1", 1) && !side::AllHave("r1", 2) && !side::AllHave("f75", 1));
  CHECK(j1.app.size() == 1);  // (no answer to an answer)
  // It asks (its side channel came up later): we answer without asking back; a newer version is noted.
  auto ask = CapsMsg(true, {{"r1", 2}});
  CHECK(j1.mesh.SendApp(ah, ask.data(), ask.size()));
  Pump(j1, 2);
  CHECK(j1.app.size() == 2 && j1.app.back().data == CapsMsg(false, {{"r1", 1}}));
  CHECK(!side::AllHave("r1", 1));
  CHECK(j1.mesh.SendApp(ah, reply.data(), reply.size()));
  Pump(j1, 2);
  CHECK(side::AllHave("r1", 1));
  // A list changed while on is announced at once (asking back), not at the next roster change.
  {
    const size_t before = j1.app.size();
    side::SetCapabilities({{"r1", 1}, {"x", 2}});
    Pump(j1, 2);
    CHECK(j1.app.size() == before + 1 && j1.app.back().data == CapsMsg(true, {{"r1", 1}, {"x", 2}}));
    CHECK(j1.mesh.SendApp(ah, reply.data(), reply.size()));
    Pump(j1, 2);
    CHECK(side::AllHave("r1", 1) && !side::AllHave("x", 2));
  }
  CHECK(DrainAll().empty());  // (capabilities never reach R1's queue)

  // H1 in: reliable (app channel 2, kind 0) and unreliable (port kUnreliablePort) queue until the game drains them.
  {
    auto rel = Bytes({vnet::kChannelNetsync, 0}, "rel");
    CHECK(j1.mesh.SendApp(ah, rel.data(), rel.size()));
    auto unr = Bytes({uint8_t(side::kUnreliablePort), uint8_t(side::kUnreliablePort >> 8),
                      uint8_t(side::kUnreliablePort), uint8_t(side::kUnreliablePort >> 8), 0},
                     "unr");
    CHECK(j1.mesh.SendGame(ah, unr.data(), unr.size()));
    auto junk = Bytes({vnet::kChannelNetsync, 7}, "?");  // unknown kind: dropped
    CHECK(j1.mesh.SendApp(ah, junk.data(), junk.size()));
    Pump(j1, 2);
    auto got = DrainAll();
    CHECK(got.size() == 2);
    if (got.size() == 2) {
      bool saw_rel = false, saw_unr = false;
      for (auto& m : got) {
        CHECK(m.from == a1);
        if (m.lane == side::Lane::kReliable) saw_rel = std::string(m.data.begin(), m.data.end()) == "rel";
        if (m.lane == side::Lane::kUnreliable) saw_unr = std::string(m.data.begin(), m.data.end()) == "unr";
      }
      CHECK(saw_rel && saw_unr);
    }
    CHECK(DrainAll().empty());
  }

  // H1 out: to one member and to all, on each lane.
  {
    j1.app.clear();
    j1.game.clear();
    CHECK(side::Send(side::Lane::kReliable, a1, "R", 1));
    CHECK(side::Send(side::Lane::kUnreliable, side::kAll, "U", 1));
    CHECK(!side::Send(side::Lane::kReliable, ah, "me", 2));          // not to ourselves
    CHECK(!side::Send(side::Lane::kReliable, 0x0A0B0C0D, "x", 1));   // not a member
    Pump(j1, 2);
    CHECK(j1.app.size() == 1 && !j1.app.empty() && j1.app[0].data == Bytes({vnet::kChannelNetsync, 0}, "R"));
    const uint8_t lo = uint8_t(side::kUnreliablePort), hi = uint8_t(side::kUnreliablePort >> 8);
    CHECK(j1.game.size() == 1 && !j1.game.empty() && j1.game[0].data == Bytes({lo, hi, lo, hi, 0}, "U"));
  }

  // Internal kinds (2+): their handler runs as each message arrives, on either lane, never queued for R1; no
  // handler: dropped; SendKind frames them on the lane asked for, to one other member only.
  {
    std::vector<std::string> seen;
    side::SetKindHandler(2, [&](uint32_t from, const uint8_t* d, size_t n) {
      seen.push_back((from == a1 ? "a1:" : "?:") + std::string(d, d + n));
    });
    side::SetKindHandler(1, [&](uint32_t, const uint8_t*, size_t) { seen.push_back("caps!"); });  // (refused: < 2)
    auto rel = Bytes({vnet::kChannelNetsync, 2}, "k2r");
    CHECK(j1.mesh.SendApp(ah, rel.data(), rel.size()));
    const uint8_t lo = uint8_t(side::kUnreliablePort), hi = uint8_t(side::kUnreliablePort >> 8);
    auto unr = Bytes({lo, hi, lo, hi, 2}, "k2u");
    CHECK(j1.mesh.SendGame(ah, unr.data(), unr.size()));
    auto other = Bytes({lo, hi, lo, hi, 3}, "k3");  // (no handler for 3)
    CHECK(j1.mesh.SendGame(ah, other.data(), other.size()));
    Pump(j1, 2);
    CHECK(seen.size() == 2 && seen[0] == "a1:k2r" && seen[1] == "a1:k2u");
    CHECK(DrainAll().empty());
    side::SetKindHandler(2, nullptr);
    CHECK(j1.mesh.SendGame(ah, unr.data(), unr.size()));
    Pump(j1, 2);
    CHECK(seen.size() == 2);
    j1.app.clear();
    j1.game.clear();
    CHECK(side::SendKind(3, a1, "r", 1, side::Lane::kReliable));
    CHECK(side::SendKind(2, a1, "u", 1));
    CHECK(!side::SendKind(1, a1, "x", 1) && !side::SendKind(2, side::kAll, "x", 1) && !side::SendKind(2, ah, "x", 1));
    Pump(j1, 2);
    CHECK(j1.app.size() == 1 && !j1.app.empty() && j1.app[0].data == Bytes({vnet::kChannelNetsync, 3}, "r"));
    CHECK(j1.game.size() == 1 && !j1.game.empty() && j1.game[0].data == Bytes({lo, hi, lo, hi, 2}, "u"));
  }

  // The queue is bounded.
  {
    auto unr = Bytes({uint8_t(side::kUnreliablePort), uint8_t(side::kUnreliablePort >> 8),
                      uint8_t(side::kUnreliablePort), uint8_t(side::kUnreliablePort >> 8), 0},
                     "q");
    const uint64_t before = side::DroppedFull();
    for (size_t i = 0; i < side::kSenderBytes / side::kLeastBytes + 5; ++i) {
      j1.mesh.SendGame(ah, unr.data(), unr.size());
      if (i % 256 == 255) Pump(j1, 1);
    }
    Pump(j1, 2);
    CHECK(side::DroppedFull() - before == 5);
    CHECK(DrainAll().size() == side::kSenderBytes / side::kLeastBytes);
  }

  // Large messages of one member: 8 MB of them wait at most, and the next ones after a drain are taken again.
  {
    auto big = std::vector<uint8_t>{vnet::kChannelNetsync, 0};
    big.resize(2 + 1024 * 1024, 'b');
    const uint64_t before = side::DroppedFull();
    for (int i = 0; i < 20; ++i) CHECK(j1.mesh.SendApp(ah, big.data(), big.size()));
    Pump(j1, 2);
    CHECK(DrainAll().size() == 8 && side::DroppedFull() - before == 12);
    CHECK(j1.mesh.SendApp(ah, big.data(), big.size()));
    Pump(j1, 2);
    CHECK(DrainAll().size() == 1);
  }

  // H4: RTT, jitter and loss of the route (the fake link reports ping 1 and no quality).
  {
    g_t += 1200;  // past two ping rounds (every 500 ms)
    Pump(j1, 1);
    g_t += 600;
    Pump(j1, 1);
    side::LinkStats st;
    CHECK(side::Stats(a1, &st) && st.rtt_ms == 1 && st.jitter_ms == 0.f && st.loss == -1.f && !st.relayed);
    CHECK(!side::Stats(ah, &st) && !side::Stats(0x0A0B0C0D, &st));
  }

  // H9 faults in vnet: dropped datagrams "send", reach nobody; delayed ones arrive after the delay; off again.
  {
    j1.game.clear();
    faults::Config fc;
    fc.drop_pct = 100;
    vnet::SetFaults(fc, 1);
    CHECK(side::Send(side::Lane::kUnreliable, a1, "D", 1));
    CHECK(side::Send(side::Lane::kReliable, a1, "keep", 4));  // (nothing drops a reliable message)
    Pump(j1, 2);
    CHECK(j1.game.empty());
    CHECK(vnet::Faults().counts().dropped == 1);
    fc = {};
    fc.delay_ms = 40;
    vnet::SetFaults(fc, 1);
    CHECK(side::Send(side::Lane::kUnreliable, a1, "L", 1));
    Pump(j1, 2);
    CHECK(j1.game.empty());
    std::this_thread::sleep_for(std::chrono::milliseconds(60));
    Pump(j1, 2);
    CHECK(j1.game.size() == 1);
    fc = {};
    fc.drop_type = 3;
    vnet::SetFaults(fc, 1);
    CHECK(vnet::Faults().TakeDropType(3) && !vnet::Faults().TakeDropType(3));
    // rdelay: reliable side-channel messages wait, then arrive in order; the lobby's channel and datagrams don't wait.
    j1.app.clear();
    j1.game.clear();
    fc = {};
    fc.rdelay_ms = 80;
    vnet::SetFaults(fc, 1);
    CHECK(side::Send(side::Lane::kReliable, a1, "1", 1) && side::SendKind(3, a1, "2", 1, side::Lane::kReliable));
    CHECK(side::Send(side::Lane::kReliable, a1, "3", 1));
    CHECK(!vnet::SendApp(vnet::kChannelNetsync, 0x0A0B0C0D, "x", 1));  // (nobody there: said at once)
    const uint8_t lobby = 'l';
    CHECK(vnet::SendApp(vnet::kChannelLobby, a1, &lobby, 1) && side::Send(side::Lane::kUnreliable, a1, "U", 1));
    Pump(j1, 2);
    CHECK(j1.app.size() == 1 && j1.app[0].data == Bytes({vnet::kChannelLobby}, "l") && j1.game.size() == 1);
    std::this_thread::sleep_for(std::chrono::milliseconds(110));
    Pump(j1, 2);
    CHECK(j1.app.size() == 4);
    if (j1.app.size() == 4) {
      CHECK(j1.app[1].data.back() == '1' && j1.app[2].data.back() == '2' && j1.app[3].data.back() == '3');
    }
    fc.to = 0x0A0B0C0D;  // another member's: ours go at once
    vnet::SetFaults(fc, 1);
    CHECK(side::Send(side::Lane::kReliable, a1, "4", 1));
    Pump(j1, 2);
    CHECK(j1.app.size() == 5);
    vnet::SetFaults(faults::Config{}, 1);
    j1.game.clear();
    CHECK(side::Send(side::Lane::kUnreliable, a1, "N", 1));
    Pump(j1, 2);
    CHECK(j1.game.size() == 1);
  }

  // A member that goes: its capabilities are forgotten; alone, AllHave is ours alone.
  {
    j1.mesh.Leave();
    Pump(j1, 4);
    CHECK(!side::CapabilityOf(a1, "r1", &ver));
    CHECK(side::AllHave("r1", 1) && !side::AllHave("r1", 2));
  }

  // Disable: nothing more is queued or sent.
  side::Disable();
  CHECK(!side::Enabled() && !side::Send(side::Lane::kReliable, side::kAll, "x", 1) && !side::AllHave("r1", 1));
  vnet::Stop();

  if (g_failures) {
    std::printf("test_side: %d failure(s)\n", g_failures);
    return 1;
  }
  std::printf("test_side: all passed\n");
  return 0;
}
