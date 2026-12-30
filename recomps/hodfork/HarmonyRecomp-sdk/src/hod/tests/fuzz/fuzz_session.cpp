// openhod: the online session under a hostile or damaged peer (fuzz.py): the mesh as host and as joiner, and the vnet, side
// channel and lobby on it, over the tests' fake link. The other end is a bare link that first joins as it should, so that the
// messages behind the join are reached too, then sends whatever the input says.
#include "fuzz_common.h"

#include <memory>

#include "../../../online/game/desync.h"
#include "../../../online/game/grabsync.h"
#include "../../../online/game/lobby.h"
#include "../../../online/game/netframe.h"
#include "../../../online/game/owners.h"
#include "../../../online/game/reltypes.h"
#include "../../../online/game/side.h"
#include "../../../online/game/vnet.h"
#include "../../../online/mesh/mesh.h"
#include "../../../online/mesh/wire.h"
#include "../../../online/tests/fake_link.h"

// The real links are not in this program.
namespace online::link {
std::unique_ptr<Link> CreateGnsLink(std::string* error) { return *error = "not here", nullptr; }
std::unique_ptr<Link> CreateDualLink(std::unique_ptr<Link>, std::unique_ptr<Link>) { return nullptr; }
}  // namespace online::link

namespace {

using namespace online;
using online_test::FakeLink;
using online_test::FakeNet;
using mesh::wire::Writer;

constexpr uint64_t Ip(uint64_t id) { return (0xFEull << 56) | id; }
const std::string kKey = "ABCDEFGHIJKLMNOPQRSTUVWXYZ";
const mesh::Admission kAdmission{"2.04", "all", "0.1", "none"};
constexpr uint8_t kHello = 1, kWelcome = 2, kRoster = 4, kPeerHello = 5, kPeerOk = 6, kApp = 7;

// The protocol's number is only in mesh.cpp: read from a real joiner's hello.
uint16_t Protocol() {
  static const uint16_t p = [] {
    FakeNet net;
    FakeLink host(&net, "h:1"), joiner(&net, "a:1");
    std::string e;
    host.Listen(1, &e);
    mesh::Mesh m(mesh::Callbacks{});
    mesh::Config c;
    c.self_id = Ip(2), c.name = "x", c.admission = kAdmission;
    CHECK(m.Join(&joiner, c, "h:1", kKey, &e));
    m.Pump(1000);
    std::vector<link::Event> ev;
    std::vector<link::Message> got;
    host.Poll(&ev, &got);
    CHECK(!got.empty() && got[0].data.size() > 3 && got[0].data[0] == kHello);
    return uint16_t(got[0].data[1] | got[0].data[2] << 8);
  }();
  return p;
}

Bytes Hello(uint64_t id, const std::string& name) {
  Writer w;
  w.U8(kHello), w.U16(Protocol()), w.Str(kKey), w.U64(id), w.Str(name), w.U8(0);
  w.Str(kAdmission.build), w.Str(kAdmission.dlc), w.Str(kAdmission.fork), w.Str(kAdmission.modset), w.Str(""), w.Text(kAdmission.mods);
  return w.data();
}

// One end of a bare link: what arrived is dropped.
struct Peer {
  FakeLink link;
  link::ConnId conn = 0;
  Peer(FakeNet* net, const std::string& at) : link(net, at) {}
  void Dial(const std::string& to) {
    std::string e;
    conn = link.Connect(to, &e);
  }
  void Send(link::Lane lane, const Bytes& b) { link.Send(conn, lane, b.data(), b.size()); }
  void Drop() {
    std::vector<link::Event> ev;
    std::vector<link::Message> got;
    link.Poll(&ev, &got);
    for (const auto& e : ev)
      if (e.type == link::Event::Type::kIncoming) conn = e.conn;
  }
};

// A message of the input: its first byte says the lane and how it starts; then a length and that many bytes.
Bytes Next(In& in, link::Lane* lane) {
  const uint8_t how = in.U8();
  *lane = how & 1 ? link::Lane::kControl : link::Lane::kGame;
  Writer w;
  switch (how >> 1 & 7) {
    case 0: break;                                                                        // as it is
    case 1: w.U8(kApp), w.U16(1), w.U16(in.U8() % 4); break;                              // an app message
    case 2: w.U16(1), w.U16(in.U8() % 4); break;                                          // a game datagram
    case 3: w.U8(kRoster), w.U8(1), w.U16(in.U8() % 5); break;                            // (open, how many)
    case 4: w.U8(kPeerHello), w.U16(Protocol()), w.Str(kKey), w.U16(in.U8() % 5), w.U64(Ip(in.U8())); break;
    case 5: w.U8(kHello), w.U16(Protocol()), w.Str(kKey), w.U64(Ip(in.U8())); break;
    case 6: w.U8(kApp), w.U16(1), w.U16(0), w.U8(1 + in.U8() % 3); break;                 // a vnet channel
    case 7: w.U8(kWelcome), w.U16(in.U8() % 5); break;
  }
  const size_t n = std::min<size_t>(in.U8() * size_t(how & 0x10 ? 16 : 1), in.n);
  w.Bytes(in.p, n);
  in.p += n, in.n -= n;
  return w.data();
}

mesh::Config Config(uint64_t id) {
  mesh::Config c;
  c.self_id = Ip(id), c.name = "me", c.admission = kAdmission, c.listen_port = 1, c.reachable = true, c.advertised_host = "m";
  return c;
}

mesh::Callbacks Sinks() {
  const auto data = [](uint32_t from, const uint8_t* d, size_t n) {
    CHECK(from != 0);
    uint8_t sum = 0;
    for (size_t i = 0; i < n; ++i) sum ^= d[i];
    static volatile uint8_t seen;
    seen = sum;
  };
  return {data, data, [] {}, [](const std::string&) {}, [](const std::string&) {}};
}

// A game for the grab rules: whatever is asked is there, and every other answer comes from the input's bytes.
struct GrabGame final : game::grabsync::Game {
  In* in;
  uint32_t next = 1;
  explicit GrabGame(In* i) : in(i) {}
  bool Bit() { return in->U8() & 1; }
  uint32_t Self() override { return 1; }
  bool Present(uint32_t m) override { return m < 4; }
  bool Life(uint16_t, uint8_t* gen, bool* alive) override { return *gen = 1, *alive = true, Bit(); }
  bool Owner(uint16_t, uint8_t, uint32_t* o, uint16_t* e) override { return *o = in->U8() % 4, *e = in->U8() % 3, true; }
  bool Give(uint16_t, uint8_t, uint32_t) override { return Bit(); }
  bool CanGive(uint16_t) override { return Bit(); }
  void Send(uint32_t, const Bytes& wire) override {
    game::grabsync::Msg m;
    CHECK(game::grabsync::Decode(wire.data(), wire.size(), &m));  // (what the rules send is always readable)
  }
  bool Holding(uint32_t, hod::grab::HoldArgs* now, float* left) override { return *now = {}, *left = 1, Bit(); }
  void Confirm(uint32_t) override {}
  void Cancel(uint32_t, hod::grab::End) override {}
  uint32_t HoldCopy(uint16_t, uint32_t, const hod::grab::HoldArgs&) override { return Bit() ? ++next : 0; }
  bool CopyThere(uint32_t) override { return Bit(); }
  void MoveCopy(uint32_t, const hod::grab::HoldArgs&) override {}
  void ThrowCopy(uint32_t, const hod::grab::Flight&, bool) override {}
  void EndCopy(uint32_t, hod::grab::End, uint8_t, bool, float, float) override {}
  void PlaceFree(uint16_t, float, float) override {}
};

const Target kTargets[] = {
    // The host's mesh: two peers, both free to send anything.
    {"mesh_host", [](In in) {
       FakeNet net;
       FakeLink mine(&net, "h:1");
       Peer a(&net, "a:1"), b(&net, "b:1");
       mesh::Mesh m(Sinks());
       std::string e;
       CHECK(m.Host(&mine, Config(1), kKey, &e));
       a.Dial("h:1"), b.Dial("h:1");
       a.Send(link::Lane::kControl, Hello(Ip(2), "a"));
       uint64_t t = 1000;
       m.Pump(t);
       while (in.n) {
         const uint8_t who = in.U8();
         Peer& p = who & 1 ? b : a;
         link::Lane lane;
         const Bytes msg = Next(in, &lane);
         p.Send(lane, msg);
         if (who & 2) p.link.Close(p.conn, 0, "gone"), p.Dial("h:1");
         if (who & 4) m.SendGame(mesh::HashAddress(Ip(2)), "hi", 2), m.SendApp(mesh::HashAddress(Ip(2)), "hi", 2);
         m.Pump(t += who & 8 ? 5000 : 1);
         m.Members();
         a.Drop(), b.Drop();
       }
     }},
    // A joiner's mesh: its host is the hostile end, and so is a third player that dials it.
    {"mesh_joiner", [](In in) {
       FakeNet net;
       FakeLink mine(&net, "m:1");
       Peer host(&net, "h:1"), third(&net, "b:1");
       std::string e;
       host.link.Listen(1, &e), third.link.Listen(1, &e);
       mesh::Mesh m(Sinks());
       CHECK(m.Join(&mine, Config(3), "h:1", kKey, &e));
       uint64_t t = 1000;
       m.Pump(t);
       host.Drop();
       Writer w;
       w.U8(kWelcome), w.U16(2), w.U32(mesh::HashAddress(Ip(3)));
       host.Send(link::Lane::kControl, w.data());
       Writer r;
       r.U8(kRoster), r.U8(0), r.U16(3);
       for (uint16_t i = 0; i < 3; ++i) {
         r.U16(i), r.U64(Ip(i + 1)), r.U32(mesh::HashAddress(Ip(i + 1))), r.Str("p"), r.U8(0);
         r.Str(i == 1 ? "b:1" : ""), r.U8(1), r.U32(1), r.U8(0);
       }
       host.Send(link::Lane::kControl, r.data());
       m.Pump(++t);
       third.Drop();
       while (in.n) {
         const uint8_t who = in.U8();
         link::Lane lane;
         const Bytes msg = Next(in, &lane);
         if (who & 1 && who & 2) third.Dial("m:1");
         (who & 1 ? third : host).Send(lane, msg);
         if (who & 4) m.SendGame(mesh::HashAddress(Ip(2)), "hi", 2), m.SendApp(mesh::HashAddress(Ip(1)), "hi", 2);
         m.Pump(t += who & 8 ? 5000 : 1);
         m.Members();
         host.Drop(), third.Drop();
       }
     }},
    // The whole session on the host's side: vnet, the side channel with its kinds, and the lobby.
    {"session", [](In in) {
       FakeNet net;
       FakeLink mine(&net, "h:1");
       Peer a(&net, "a:1");
       vnet::SetManualPump(true);
       vnet::Options o;
       o.mode = vnet::Mode::kIpHost, o.name = "me";
       std::string e;
       CHECK(vnet::Start(o, kAdmission, &mine, &e));
       side::SetCapabilities({{"r1", 2}});
       side::Enable();
       game::netframe::Clock clock;
       clock.Start(1000);
       side::SetKindHandler(2, [&](uint32_t from, const uint8_t* d, size_t n) { clock.OnMessage(from, d, n, 1000000); });
       side::SetKindHandler(4, [&](uint32_t, const uint8_t* d, size_t n) {
         uint8_t type;
         Bytes payload, trailer;
         game::reltypes::DecodeAnnotated(d, n, &type, &payload, &trailer);
       });
       game::lobby::Start();
       game::lobby::SessionAd ad;
       ad.id = 5;
       game::lobby::Advertise(ad);
       // (the join key is made anew at each start)
       const std::string join = vnet::JoinString(), key = join.substr(join.find('#') + 1);
       Writer h;
       h.U8(kHello), h.U16(Protocol()), h.Str(key), h.U64(Ip(2)), h.Str("a"), h.U8(0);
       h.Str(kAdmission.build), h.Str(kAdmission.dlc), h.Str(kAdmission.fork), h.Str(kAdmission.modset), h.Str(""), h.Text(kAdmission.mods);
       a.Dial("h:1");
       a.Send(link::Lane::kControl, h.data());
       uint64_t t = 1000;
       vnet::PumpOnce(t);
       CHECK(vnet::Members().size() == 2);
       while (in.n) {
         link::Lane lane;
         const Bytes msg = Next(in, &lane);
         a.Send(lane, msg);
         vnet::PumpOnce(++t);
         a.Drop();
       }
       side::Drain([](const side::Message&) {});
       side::AllHave("r1", 2);
       game::lobby::Search(0, std::nullopt);
       const uint32_t peer = mesh::HashAddress(Ip(2));
       game::lobby::Qos(peer, 5, 0);
       side::LinkStats stats;
       side::Stats(peer, &stats);
       game::lobby::Stop();
       side::SetKindHandler(2, nullptr), side::SetKindHandler(4, nullptr);
       side::Disable();
       vnet::Stop();
     }},
    // The rules behind the side channel: the clock, the desync check, the owner table and the grabs
    {"clock", [](In in) {
       game::netframe::Clock c;
       c.Start(1000);
       while (in.n) {
         const uint8_t how = in.U8();
         Bytes b;
         if (how & 1) {  // a pong to our own ping, their time from the input
           b = c.MakePing(2000000);
           b[0] = 1;
           for (int i = 0; i < 10; ++i) b.push_back(in.U8());
         } else {
           b = Bytes(in.p, in.p + std::min<size_t>(how, in.n));
           in.p += b.size(), in.n -= b.size();
         }
         c.OnMessage(2, b.data(), b.size(), 2000100);
         uint32_t f = 0;
         c.MapFrame(2, in.U32(), &f);
       }
     }},
    {"desync_check", [](In in) {
       namespace d = game::desync;
       d::Checker c;
       uint32_t now = 1000;
       while (in.n) {
         const uint8_t how = in.U8();
         const size_t n = std::min<size_t>(in.U8() * size_t(how & 4 ? 16 : 1), in.n);
         d::Fingerprint f;
         uint16_t seq = 0;
         if (d::Decode(in.p, n, &f, &seq)) {
           if (how & 8) f.frame = now;
           how & 1 ? c.Local(f) : c.Remote(2 + (how & 2), f);
         }
         in.p += n, in.n -= n;
         c.Check(now += how >> 4 << 3);
       }
     }},
    {"owner_table", [](In in) {
       namespace w = game::owners;
       w::Owners t;
       t.SetHost(1);
       while (in.n >= 4) {
         const uint8_t how = in.U8();
         w::Own o;
         o.net_id = in.U8() % 8, o.gen = in.U8(), o.epoch = in.U16(), o.owner = in.U8() % 4;
         how & 1 ? void(t.MemberLeft(o.owner)) : void(t.Apply(o));
         uint32_t owner = 0;
         uint16_t epoch = 0;
         t.Info(o.net_id, o.gen, &owner, &epoch);
         t.NotHost();
       }
     }},
    {"grab_rules", [](In in) {
       namespace g = game::grabsync;
       GrabGame game(&in);
       g::Sync s(&game);
       s.Reset(7);
       uint32_t now = 1;
       while (in.n) {
         const uint8_t how = in.U8();
         g::Msg m;
         m.seed = 7, m.what = g::What(in.U8() % 5 + 1), m.net_id = in.U8() % 4, m.gen = 1, m.grab = 1 + in.U8() % 4;
         m.epoch = in.U8() % 3;
         if (how & 1) s.Take(2 + (how >> 1 & 1), m);
         if (how & 4 && s.MayGrab(m.net_id)) s.Grabbed(++game.next, m.net_id, 1, now);
         if (how & 8) s.Thrown(game.next, {}, how & 2);
         if (how & 16) s.Landed(game.next, hod::grab::Surface{});
         if (how & 32) s.Ended(game.next, hod::grab::End{}, 1, 2);
         if (how & 64) s.StopAll();
         s.Tick(now += 1 + (how >> 7) * 200);
       }
     }},
    {"lobby_ad", [](In in) {
       game::lobby::SessionAd ad, k;
       if (!game::lobby::DecodeAdForTest(in.Vec(), &ad)) return;
       CHECK(game::lobby::DecodeAdForTest(game::lobby::EncodeAdForTest(ad), &k) && k.id == ad.id);
     }},
    {"side_caps", [](In in) {
       std::map<std::string, uint16_t> c, k;
       if (!side::DecodeCaps(in.p, in.n, &c)) return;
       const Bytes w = side::EncodeCaps(c);
       CHECK(side::DecodeCaps(w.data(), w.size(), &k) && k == c);
     }},
};

}  // namespace

FUZZ_MAIN
