// OpenHoD online (F7): mesh rules over an in-memory fake link (no network). Run by src/online/tests/run_tests.cmd.
#include <cstdio>
#include <cstdlib>
#include <deque>
#include <map>
#include <set>
#include <string>
#include <vector>

#include "../mesh/mesh.h"
#include "../mesh/wire.h"
#include "../mesh/clean.h"
#include "../mesh/wire.h"
#include "fake_link.h"

using namespace online;
using link::ConnId;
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

struct Got {
  uint32_t from;
  std::string data;
  bool app;
};

struct Node {
  FakeLink link;
  mesh::Mesh mesh;
  std::vector<Got> got;
  std::vector<std::string> refused;  // host: Callbacks::on_refused
  std::vector<std::string> notices;
  std::vector<std::string> host_mods;  // joiner: Callbacks::on_host_mods
  std::vector<std::string> put_out;  // host of a code room: Callbacks::on_put_out, "code:3 refused"
  Node(FakeNet* net, const std::string& addr)
      : link(net, addr),
        mesh(mesh::Callbacks{
            [this](uint32_t f, const uint8_t* d, size_t n) { got.push_back({f, std::string((const char*)d, n), false}); },
            [this](uint32_t f, const uint8_t* d, size_t n) { got.push_back({f, std::string((const char*)d, n), true}); },
            nullptr, [this](const std::string& n) { notices.push_back(n); },
            [this](const std::string& r) { refused.push_back(r); }, nullptr,
            [this](const std::string& l) { host_mods.push_back(l); },
            [this](const std::string& who, const char* why) { put_out.push_back(who + " " + why); }}) {}
};

constexpr uint64_t Ip(uint64_t id) { return (0xFEull << 56) | id; }

mesh::Config Cfg(uint64_t id, const char* name, bool reachable, const std::string& addr = "") {
  mesh::Config c;
  c.self_id = Ip(id);  // IP players' ids carry top byte 0xFE (the host refuses others over IP)
  c.name = name;
  c.admission = {"2.04", "dlc-a,dlc-b", "0.1", "mods-1"};
  c.listen_port = 1;
  c.reachable = reachable;
  c.advertised_host = addr;
  return c;
}

void PumpAll(std::vector<Node*> nodes, int rounds = 8, uint64_t t0 = 1000) {
  for (int i = 0; i < rounds; ++i)
    for (auto* n : nodes) n->mesh.Pump(t0 + i);
}

// ---- the game mods every player must have (mesh/modmatch.h) ----
std::string Line(int n, const std::string& title, const std::string& print = "00000000000000aa", const std::string& tail = "\t3\t{\"a\":\"1\"}") {
  char uuid[40];
  std::snprintf(uuid, sizeof uuid, "11111111-1111-4111-8111-%012d", n);
  return std::string(uuid) + " " + print + "\t" + title + tail + "\n";
}
const std::string kList = "modmatch 1\n";

void ModLists() {
  namespace mm = mesh::modmatch;
  mm::List a, b;
  CHECK(mm::Parse("", &a) && a.empty());
  CHECK(mm::Parse(kList + Line(1, "Bats") + Line(2, "Kicks", "00000000000000ab", "\t0\t"), &a) && a.size() == 2);
  CHECK(a.begin()->second.title == "Bats" && a.rbegin()->second.print == "00000000000000ab");
  // A title from another PC is cleaned; one with nothing to show is the UUID.
  CHECK(mm::Parse(kList + Line(1, "A\x1b[31m\xe2\x80\xae" "B") + Line(2, "\xff"), &b) && b.begin()->second.title == "A[31mB" &&
        b.rbegin()->second.title.size() == 36);
  const std::string good = kList + Line(1, "Bats");
  const std::string bad[] = {
      "x", "modmatch 1", "modmatch 2\n" + Line(1, "Bats"), good.substr(0, good.size() - 1), good + "\n", good + Line(1, "Bats"),
      kList + Line(1, "Bats", "00000000000000AA"), kList + Line(1, "Bats", "00aa"), kList + Line(1, "Bats", "00000000000000aa", "\t\t"),
      kList + Line(1, "Bats", "00000000000000aa", "\t1"), kList + Line(1, "Bats", "00000000000000aa", "\t1\t\t"),
      kList + Line(1, "Bats", "00000000000000aa", "\t-1\t"), kList + "\n", kList + std::string(mm::kMaxText, 'a') + "\n"};
  for (const auto& t : bad) {
    b.clear();
    CHECK(!mm::Parse(t, &b) && b.empty());
  }
  for (size_t cut = 1; cut < good.size(); ++cut)
    CHECK(mm::Parse(good.substr(0, cut), &b) == (cut == kList.size()));  // (the header alone: no mods)
  CHECK(mm::Names({"A", "B", "C", "D", "E", "F"}) == "A, B, C, D (+2)");
  CHECK(std::string(mm::kDiffer).size() < 128 && std::string(mm::kBadList).size() < 128);
}

mesh::Config ModCfg(uint64_t id, const char* name, const std::string& mods) {
  auto c = Cfg(id, name, false);
  c.admission.mods = mods;
  return c;
}

// A room of `joiners.size() + 1` players: who gets in.
void ModRooms() {
  const std::string bats = kList + Line(1, "Bats"), kicks = kList + Line(2, "Kicks"), both = bats + Line(2, "Kicks"),
                    other = kList + Line(1, "Bats", "00000000000000bb"), renamed = kList + Line(1, "Murcielagos", "00000000000000aa", "\t9\t");
  struct Try {
    std::string host, joiner;
    bool in;
    std::string says;
  };
  const Try tries[] = {
      {"", "", true, ""},
      {bats, bats, true, ""},
      {bats, renamed, true, ""},  // (the fingerprint counts, not the name or the version)
      {bats, "", false, "Your game mods are not the host's. Turn on: Bats."},
      {"", bats, false, "Your game mods are not the host's. Turn off: Bats."},
      {bats, other, false, "Your game mods are not the host's. Another version or other settings: Bats."},
      {bats, kicks, false, "Your game mods are not the host's. Turn on: Bats. Turn off: Kicks."},
  };
  for (const auto& t : tries) {
    FakeNet net;
    Node host(&net, "h:1"), j(&net, "a:1");
    std::string err;
    CHECK(host.mesh.Host(&host.link, ModCfg(1001, "Host", t.host), "KEYA", &err));
    CHECK(j.mesh.Join(&j.link, ModCfg(2002, "One", t.joiner), "h:1", "KEYA", &err));
    PumpAll({&host, &j});
    CHECK(j.mesh.state() == (t.in ? mesh::State::kInSession : mesh::State::kRefused));
    CHECK(host.mesh.Members().size() == (t.in ? 2u : 1u));
    CHECK(j.mesh.refusal() == t.says);
    CHECK(host.refused.size() == (t.in ? 0u : 1u) && j.host_mods.size() == (t.in ? 0u : 1u));
    if (!t.in) {
      CHECK(j.notices.size() == 1 && j.notices[0] == t.says);
      CHECK(!j.host_mods.empty() && j.host_mods[0] == t.host);  // the whole list, for the Mod Loader
      CHECK(!host.refused.empty() && host.refused[0].rfind("One: their game mods are not yours.", 0) == 0);
    }
  }
  // Four players: two have the host's mods, the third's are others; the two stay and he gets in once he set his the same way.
  {
    FakeNet net;
    Node host(&net, "h:1"), a(&net, "a:1"), b(&net, "b:1"), c(&net, "c:1"), again(&net, "c:2");
    std::string err;
    host.mesh.Host(&host.link, ModCfg(1001, "Host", both), "KEYA", &err);
    a.mesh.Join(&a.link, ModCfg(2002, "A", both), "h:1", "KEYA", &err);
    b.mesh.Join(&b.link, ModCfg(2003, "B", both), "h:1", "KEYA", &err);
    c.mesh.Join(&c.link, ModCfg(2004, "C", bats), "h:1", "KEYA", &err);
    PumpAll({&host, &a, &b, &c});
    CHECK(a.mesh.state() == mesh::State::kInSession && b.mesh.state() == mesh::State::kInSession);
    CHECK(c.mesh.state() == mesh::State::kRefused && host.mesh.Members().size() == 3);
    CHECK(host.refused.size() == 1 && host.refused[0] == "C: their game mods are not yours. They need: Kicks.");
    // What a joiner needs, for others to read (Discord): what C was told, and the same from every member
    CHECK((host.mesh.ModTitles() == std::vector<std::string>{"Bats", "Kicks"}) && a.mesh.ModTitles() == host.mesh.ModTitles());
    CHECK(!c.host_mods.empty());
    again.mesh.Join(&again.link, ModCfg(2004, "C", c.host_mods.empty() ? "" : c.host_mods[0]), "h:1", "KEYA", &err);
    PumpAll({&host, &a, &b, &again});
    // (this is also what a changed client can do: it sends the host's list whatever it has on. Nothing here can tell.)
    CHECK(again.mesh.state() == mesh::State::kInSession && host.mesh.Members().size() == 4 && a.mesh.Members().size() == 4);
  }
  // A stranger without the join key gets no list.
  {
    FakeNet net;
    Node host(&net, "h:1"), j(&net, "a:1");
    std::string err;
    host.mesh.Host(&host.link, ModCfg(1001, "Host", bats), "KEYA", &err);
    j.mesh.Join(&j.link, ModCfg(2002, "One", ""), "h:1", "KEYB", &err);
    PumpAll({&host, &j});
    CHECK(j.mesh.refusal() == "wrong join key" && j.host_mods.empty());
  }
  // Damaged, missing and too long lists in a hello: refused, the host goes on.
  {
    FakeNet net;
    Node host(&net, "h:1");
    std::string err;
    host.mesh.Host(&host.link, ModCfg(1001, "Host", bats), "KEYA", &err);
    for (int k = 0; k < 4; ++k) {
      FakeLink raw(&net, "r:" + std::to_string(k));
      const ConnId c = raw.Connect("h:1", &err);
      PumpAll({&host}, 2);
      mesh::wire::Writer w;
      w.U8(1), w.U16(mesh::kProtocolVersion), w.Str("KEYA"), w.U64(Ip(3000 + k)), w.Str("Raw"), w.U8(static_cast<uint8_t>(link::Kind::kIp));
      w.Str("2.04"), w.Str("dlc-a,dlc-b"), w.Str("0.1"), w.Str("mods-1"), w.Str("");
      if (k == 1) w.Text("garbage");
      if (k == 2) w.U32(0xFFFFFFFF);
      if (k == 3) w.Text(kList + std::string(mesh::modmatch::kMaxText, 'a'));
      raw.Send(c, link::Lane::kControl, w.data().data(), w.data().size());
      PumpAll({&host}, 2);
      std::vector<link::Event> events;
      std::vector<link::Message> messages;
      raw.Poll(&events, &messages);
      CHECK(messages.size() == 1 && messages[0].data.size() > 1 && messages[0].data[0] == 3);
      if (!messages.empty()) {
        mesh::wire::Reader r(messages[0].data.data() + 1, messages[0].data.size() - 1);
        CHECK(r.Str() == mesh::modmatch::kBadList && r.Text(100).empty() && r.ok());
      }
    }
    CHECK(host.mesh.Members().size() == 1);
  }
  // The refusal reaches the joiner without the host's list, or as the link's close reason only: it hears why, no wrong names.
  for (const bool message : {true, false}) {
    FakeNet net;
    FakeLink raw(&net, "h:1");
    Node j(&net, "a:1");
    std::string err;
    raw.Listen(1, &err);
    j.mesh.Join(&j.link, ModCfg(2002, "One", bats), "h:1", "KEYA", &err);
    PumpAll({&j}, 2);
    std::vector<link::Event> events;
    std::vector<link::Message> messages;
    raw.Poll(&events, &messages);
    CHECK(messages.size() == 1);
    if (messages.empty()) continue;
    if (message) {
      mesh::wire::Writer w;
      w.U8(3), w.Str(mesh::modmatch::kDiffer);
      raw.Send(messages[0].conn, link::Lane::kControl, w.data().data(), w.data().size());
    } else {
      raw.Close(messages[0].conn, 0, mesh::modmatch::kDiffer);
    }
    PumpAll({&j}, 2);
    CHECK(j.mesh.state() == mesh::State::kRefused && j.mesh.refusal() == "Your game mods are not the host's." && j.host_mods.empty());
  }
  // A list of this PC's own that can't be read: online doesn't start.
  {
    FakeNet net;
    Node host(&net, "h:1");
    std::string err;
    CHECK(!host.mesh.Host(&host.link, ModCfg(1001, "Host", "garbage"), "KEYA", &err) && err.find("game mods") != std::string::npos);
  }
}

// ---- a room by code (link::Kind::kCode): members are known by their number, nobody gets an address ----
mesh::Config CodeCfg(uint64_t id, const char* name) {
  // (an address and a port are set: nothing of them may go out)
  auto c = Cfg(id, name, true, "203.0.113.77");
  c.kind = link::Kind::kCode;
  c.direct_timeout_ms = 10000;
  return c;
}

void CodeRooms() {
  const std::string key(52, 'K');
  {
    FakeNet net;
    Node host(&net, "code:1"), a(&net, "code:2"), b(&net, "code:3");
    std::string err;
    CHECK(host.link.kind() == link::Kind::kCode);
    CHECK(host.mesh.Host(&host.link, CodeCfg(1001, "Host"), key, &err));
    CHECK(a.mesh.Join(&a.link, CodeCfg(2002, "A"), "code:1", key, &err));
    PumpAll({&host, &a});
    CHECK(b.mesh.Join(&b.link, CodeCfg(2003, "B"), "code:1", key, &err));
    PumpAll({&host, &a, &b});
    CHECK(a.mesh.state() == mesh::State::kInSession && b.mesh.state() == mesh::State::kInSession);
    for (Node* n : {&host, &a, &b})
      for (const auto& m : n->mesh.Members()) {
        CHECK(m.kind == link::Kind::kCode && m.endpoint.find("203.0.113") == std::string::npos);
        CHECK(m.index == mesh::kHostIndex || m.endpoint == (m.name == "A" ? "code:2" : "code:3"));
      }
    // The two guests have their own way; without it, over the host.
    mesh::Member m;
    CHECK(b.mesh.FindByAddress(a.mesh.SelfAddress(), &m) && m.direct);
    CHECK(b.mesh.DropDirect(a.mesh.SelfAddress()));
    PumpAll({&host, &a, &b}, 3, 2000);
    a.got.clear();
    CHECK(b.mesh.SendGame(a.mesh.SelfAddress(), "over the host", 13));
    PumpAll({&host, &a, &b}, 3, 2100);
    CHECK(a.got.size() == 1 && host.put_out.empty());

    // B's game is started again: a new number for the same player. The old one is put out of the room.
    Node again(&net, "code:4");
    CHECK(again.mesh.Join(&again.link, CodeCfg(2003, "B"), "code:1", key, &err));
    PumpAll({&host, &a, &again});
    CHECK(again.mesh.state() == mesh::State::kInSession && host.mesh.Members().size() == 3);
    CHECK(host.put_out == std::vector<std::string>{"code:3 replaced"});
    CHECK(a.mesh.FindByAddress(again.mesh.SelfAddress(), &m) && m.endpoint == "code:4" && m.direct);

    // Refused by the host's game (another version): told, and put out.
    Node old(&net, "code:5");
    auto other = CodeCfg(2005, "Old");
    other.admission.fork = "0.0";
    old.mesh.Join(&old.link, other, "code:1", key, &err);
    PumpAll({&host, &a, &again, &old});
    CHECK(old.mesh.state() == mesh::State::kRefused && old.mesh.refusal().find("OpenHoD version") != std::string::npos);
    CHECK(host.put_out.size() == 2 && host.put_out.back() == "code:5 refused");

    // Gone for a minute: out of the list, and out of the room.
    again.link.Crash();
    PumpAll({&host, &a}, 3, 3000);
    PumpAll({&host, &a}, 3, 70000);
    CHECK(host.mesh.Members().size() == 2 && host.put_out.size() == 3 && host.put_out.back() == "code:4 replaced");
  }
  // The kinds never mix: a player who comes by address, or says so.
  {
    FakeNet net;
    Node host(&net, "code:1"), ip(&net, "a:1"), liar(&net, "code:2");
    std::string err;
    host.mesh.Host(&host.link, CodeCfg(1001, "Host"), key, &err);
    ip.mesh.Join(&ip.link, Cfg(2002, "Ip", true, "a"), "code:1", key, &err);
    liar.mesh.Join(&liar.link, Cfg(2003, "Liar", true, "b"), "code:1", key, &err);
    PumpAll({&host, &ip, &liar});
    CHECK(ip.mesh.state() == mesh::State::kRefused && liar.mesh.state() == mesh::State::kRefused && host.mesh.Members().size() == 1);
    Node direct(&net, "h:1"), code(&net, "code:7");
    direct.mesh.Host(&direct.link, Cfg(1002, "Direct", true, "h"), key, &err);
    code.mesh.Join(&code.link, CodeCfg(2004, "Code"), "h:1", key, &err);
    PumpAll({&direct, &code});
    CHECK(code.mesh.state() == mesh::State::kRefused && direct.mesh.Members().size() == 1);
  }
  // A guest that says it is another guest, to a third one: it has the key and knows the names, but not the number.
  {
    FakeNet net;
    FakeLink evil(&net, "code:9");  // (first: the others close their links to it when they end)
    Node host(&net, "code:1"), a(&net, "code:2"), b(&net, "code:3");
    std::string err;
    host.mesh.Host(&host.link, CodeCfg(1001, "Host"), key, &err);
    a.mesh.Join(&a.link, CodeCfg(2002, "A"), "code:1", key, &err);
    PumpAll({&host, &a});
    b.mesh.Join(&b.link, CodeCfg(2003, "B"), "code:1", key, &err);
    net.unreachable.insert("code:2");  // (B has no way of its own to A)
    PumpAll({&host, &a, &b});
    mesh::Member m;
    CHECK(a.mesh.FindByAddress(b.mesh.SelfAddress(), &m) && !m.direct);
    net.unreachable.clear();
    const ConnId c = evil.Connect("code:2", &err);
    PumpAll({&a}, 2, 2000);
    mesh::wire::Writer w;
    w.U8(5), w.U16(mesh::kProtocolVersion), w.Str(key), w.U16(m.index), w.U64(Ip(2003)), w.U32(m.joins);
    evil.Send(c, link::Lane::kControl, w.data().data(), w.data().size());
    PumpAll({&a}, 3, 2010);
    CHECK(a.mesh.FindByAddress(b.mesh.SelfAddress(), &m) && !m.direct);
  }
}

int main() {
  // Join string and key.
  {
    std::string key = mesh::MakeJoinKey();
    CHECK(key.size() == 26);
    std::string a, k;
    CHECK(mesh::ParseJoinString("1.2.3.4:47661#" + key, &a, &k) && a == "1.2.3.4:47661" && k == key);
    CHECK(!mesh::ParseJoinString("1.2.3.4:47661", &a, &k));
    CHECK(!mesh::ParseJoinString("1.2.3.4:47661#bad!", &a, &k));
    for (uint64_t id = 1; id < 5000; ++id) {
      uint32_t v = mesh::HashAddress(id);
      CHECK((v >> 24) == 10 && (v & 0xFF) != 0 && (v & 0xFF) != 0xFF);
      if (g_failures) break;
    }
  }

  // Host + two reachable IP joiners: everyone gets a fixed address; joiners link directly.
  {
    FakeNet net;
    Node host(&net, "h:1"), j1(&net, "a:1"), j2(&net, "b:1");
    const std::string key = mesh::MakeJoinKey();
    std::string err;
    CHECK(host.mesh.Host(&host.link, Cfg(1001, "Host", true), key, &err));
    CHECK(j1.mesh.Join(&j1.link, Cfg(2002, "One", true, "a"), "h:1", key, &err));
    PumpAll({&host, &j1});
    CHECK(j2.mesh.Join(&j2.link, Cfg(3003, "Two", true, "b"), "h:1", key, &err));
    PumpAll({&host, &j1, &j2});
    // "a:1" is how j1's listener is named in the fake net; its advertised endpoint is "a:1" too.
    CHECK(j1.mesh.state() == mesh::State::kInSession && j2.mesh.state() == mesh::State::kInSession);
    CHECK(host.mesh.Members().size() == 3 && j1.mesh.Members().size() == 3 && j2.mesh.Members().size() == 3);
    const uint32_t a1 = j1.mesh.SelfAddress(), a2 = j2.mesh.SelfAddress(), ah = host.mesh.SelfAddress();
    CHECK(a1 == mesh::HashAddress(Ip(2002)) && a2 == mesh::HashAddress(Ip(3003)) && ah == mesh::HashAddress(Ip(1001)));
    mesh::Member m;
    CHECK(j2.mesh.FindByAddress(a1, &m) && m.direct);
    CHECK(j1.mesh.FindByAddress(a2, &m) && m.direct);

    int host_game_before = host.link.sent_game;
    CHECK(j2.mesh.SendGame(a1, "hi", 2));
    PumpAll({&host, &j1, &j2}, 2, 2000);
    CHECK(j1.got.size() == 1 && j1.got[0].from == a2 && j1.got[0].data == "hi" && !j1.got[0].app);
    CHECK(host.link.sent_game == host_game_before);  // not forwarded: direct
    CHECK(host.mesh.SendGame(a2, "yo", 2));
    PumpAll({&host, &j1, &j2}, 2, 2100);
    CHECK(j2.got.size() == 1 && j2.got[0].from == ah);
    CHECK(!j2.mesh.SendGame(a2, "self", 4));         // to self: refused
    CHECK(!j2.mesh.SendGame(0x0A0A0A0A, "x", 1));    // not a member

    // A link that closes has no ping in the sample taken meanwhile: the last one stands for that one sample, not longer.
    const auto ping = [&](uint64_t t) {
      j2.mesh.Pump(t);
      CHECK(j2.mesh.FindByAddress(a1, &m));
      return m.ping_ms;
    };
    CHECK(ping(5000) == 1);
    j2.link.no_ping.insert(j2.mesh.RouteConn(a1));
    CHECK(ping(5600) == 1);
    CHECK(ping(6200) == -1 && ping(6800) == -1);
    j2.link.no_ping.clear();
    CHECK(ping(7400) == 1);
    j2.link.no_ping.insert(j2.mesh.RouteConn(a1));
    CHECK(ping(8000) == 1 && ping(8600) == -1);
  }

  // An unreachable joiner: its traffic to the other joiner goes through the host.
  {
    FakeNet net;
    Node host(&net, "h:1"), j1(&net, "a:1"), j2(&net, "b:1");
    const std::string key = mesh::MakeJoinKey();
    std::string err;
    host.mesh.Host(&host.link, Cfg(1001, "Host", true), key, &err);
    j1.mesh.Join(&j1.link, Cfg(2002, "One", false), "h:1", key, &err);  // not reachable: no endpoint
    PumpAll({&host, &j1});
    j2.mesh.Join(&j2.link, Cfg(3003, "Two", true, "b"), "h:1", key, &err);
    PumpAll({&host, &j1, &j2});
    const uint32_t a1 = j1.mesh.SelfAddress(), a2 = j2.mesh.SelfAddress();
    mesh::Member m;
    CHECK(j2.mesh.FindByAddress(a1, &m) && !m.direct);
    CHECK(j2.mesh.SendGame(a1, "relay", 5));
    CHECK(j2.mesh.SendApp(a1, "app", 3));
    PumpAll({&host, &j1, &j2}, 4, 2000);
    CHECK(j1.got.size() == 2);
    if (j1.got.size() == 2) {
      CHECK(j1.got[0].from == a2 && j1.got[0].data == "relay" && !j1.got[0].app);
      CHECK(j1.got[1].from == a2 && j1.got[1].data == "app" && j1.got[1].app);
    }
    CHECK(host.got.empty());  // the host forwarded, it did not deliver to itself
    // The host's link refuses forwards for a while (send buffer full): they wait at the host and arrive in order.
    j1.got.clear();
    host.link.refuse_app = 2;
    CHECK(j2.mesh.SendApp(a1, "q1", 2));
    CHECK(j2.mesh.SendApp(a1, "q2", 2));
    PumpAll({&host, &j1, &j2}, 1, 3000);  // q1's forward refused; q2 waits behind it
    CHECK(j2.mesh.SendApp(a1, "q3", 2));
    PumpAll({&host, &j1, &j2}, 6, 3001);  // the next try refused too, then all go
    CHECK(host.link.refuse_app == 0);
    CHECK(j1.got.size() == 3);
    if (j1.got.size() == 3) CHECK(j1.got[0].data == "q1" && j1.got[1].data == "q2" && j1.got[2].data == "q3");
  }

  // A dial that never answers falls back to the relay after the timeout.
  {
    FakeNet net;
    Node host(&net, "h:1"), j1(&net, "a:1"), j2(&net, "b:1");
    net.unreachable.insert("a:1");  // j1 claims to be reachable but is not
    const std::string key = mesh::MakeJoinKey();
    std::string err;
    host.mesh.Host(&host.link, Cfg(1001, "Host", true), key, &err);
    j1.mesh.Join(&j1.link, Cfg(2002, "One", true, "a"), "h:1", key, &err);
    PumpAll({&host, &j1});
    j2.mesh.Join(&j2.link, Cfg(3003, "Two", true, "b"), "h:1", key, &err);
    PumpAll({&host, &j1, &j2});
    const uint32_t a1 = j1.mesh.SelfAddress();
    CHECK(j2.mesh.SendGame(a1, "x", 1));
    PumpAll({&host, &j1, &j2}, 2, 2000);
    CHECK(j1.got.size() == 1);
    mesh::Member m;
    CHECK(j2.mesh.FindByAddress(a1, &m) && !m.direct);
    // Once j1 can be reached, the direct link is tried again after the retry wait, and comes up.
    net.unreachable.clear();
    PumpAll({&host, &j1, &j2}, 4, 5000);  // before the wait is over: still relayed
    CHECK(j2.mesh.FindByAddress(a1, &m) && !m.direct);
    PumpAll({&host, &j1, &j2}, 6, 20000);
    CHECK(j2.mesh.FindByAddress(a1, &m) && m.direct);
  }

  // A direct link that drops goes through the host, then links directly again after the retry wait.
  {
    FakeNet net;
    Node host(&net, "h:1"), j1(&net, "a:1"), j2(&net, "b:1");
    const std::string key = mesh::MakeJoinKey();
    std::string err;
    host.mesh.Host(&host.link, Cfg(1001, "Host", true), key, &err);
    j1.mesh.Join(&j1.link, Cfg(2002, "One", true, "a"), "h:1", key, &err);
    PumpAll({&host, &j1});
    j2.mesh.Join(&j2.link, Cfg(3003, "Two", true, "b"), "h:1", key, &err);
    PumpAll({&host, &j1, &j2});
    const uint32_t a1 = j1.mesh.SelfAddress(), a2 = j2.mesh.SelfAddress();
    mesh::Member m;
    CHECK(j2.mesh.FindByAddress(a1, &m) && m.direct);
    // j1 drops its direct link to j2 (its links: one to the host, one to j2).
    CHECK(j1.mesh.DropDirect(a2));
    PumpAll({&host, &j1, &j2}, 4, 3000);
    CHECK(j2.mesh.FindByAddress(a1, &m) && !m.direct);
    CHECK(j2.mesh.SendGame(a1, "via host", 8));
    PumpAll({&host, &j1, &j2}, 2, 3100);
    CHECK(j1.got.size() == 1);
    PumpAll({&host, &j1, &j2}, 6, 20000);
    CHECK(j2.mesh.FindByAddress(a1, &m) && m.direct);
    CHECK(j1.mesh.FindByAddress(a2, &m) && m.direct);
  }

  // A wrong key is refused, with the reason; a different mod-set hash alone is not (what counts is Admission::mods).
  {
    FakeNet net;
    Node host(&net, "h:1"), j1(&net, "a:1"), j2(&net, "b:1");
    std::string err;
    host.mesh.Host(&host.link, Cfg(1001, "Host", true), "KEYA", &err);
    j1.mesh.Join(&j1.link, Cfg(2002, "One", false), "h:1", "KEYB", &err);
    auto c2 = Cfg(3003, "Two", false);
    c2.admission.modset = "mods-2";
    j2.mesh.Join(&j2.link, c2, "h:1", "KEYA", &err);
    PumpAll({&host, &j1, &j2});
    CHECK(j1.mesh.state() == mesh::State::kRefused && j1.mesh.refusal() == "wrong join key");
    CHECK(j2.mesh.state() == mesh::State::kInSession);
    CHECK(host.mesh.Members().size() == 2);
  }

  ModLists();
  ModRooms();

  // A host with every DLC, a player with the chapters and no character or music pack: let in, each way round.
  for (const bool host_has : {true, false}) {
    FakeNet net;
    Node host(&net, "h:1"), j1(&net, "a:1");
    std::string err;
    auto c0 = Cfg(1001, "Host", true), c1 = Cfg(2002, "One", false);
    (host_has ? c0 : c1).admission.dlc = "1,2,3,4,7,11,12,13,14,15,16,28,29";
    (host_has ? c1 : c0).admission.dlc = "1,2,3,4,7";
    host.mesh.Host(&host.link, c0, "KEYA", &err);
    j1.mesh.Join(&j1.link, c1, "h:1", "KEYA", &err);
    PumpAll({&host, &j1});
    CHECK(j1.mesh.state() == mesh::State::kInSession && host.refused.empty() && host.mesh.Members().size() == 2);
  }

  // A different official DLC set is refused, and both players read whose game lacks which (mod packages are never in it:
  // hod::ids::IsOfficialPackage, test_ids.cpp).
  {
    FakeNet net;
    Node host(&net, "h:1"), j1(&net, "a:1");
    std::string err;
    auto c0 = Cfg(1001, "Host", true);
    c0.admission.dlc = "2,4,11";
    host.mesh.Host(&host.link, c0, "KEYA", &err);
    auto c1 = Cfg(2002, "One", false);
    c1.admission.dlc = "4,7,28";
    j1.mesh.Join(&j1.link, c1, "h:1", "KEYA", &err);
    PumpAll({&host, &j1});
    CHECK(j1.mesh.state() == mesh::State::kRefused &&
          j1.mesh.refusal() ==
              "the DLC differs: your game lacks One Who is Many; the host's game lacks Legend of Fuma");
    CHECK(host.refused.size() == 1 &&
          host.refused[0] ==
              "One: the DLC differs: this player's game lacks One Who is Many; your game lacks Legend of Fuma");
    CHECK(mesh::DlcRefusal("1,2", "1,2", false).empty() && mesh::DlcRefusal("", "", true).empty());
    // (character DLC may differ, all six of them, and the two music packs; anything beside them may not)
    CHECK(mesh::DlcRefusal("11,12,13,14,15,16", "", false).empty() && mesh::DlcRefusal("", "16", true).empty());
    CHECK(mesh::DlcRefusal("1,2,3,4,7,11,28,29", "1,2,3,4,7,15,28,29", false).empty());
    CHECK(mesh::DlcRefusal("4,11,28", "4,12", true).empty() && mesh::DlcRefusal("", "28,29", false).empty());  // (nor the music)
    CHECK(mesh::DlcRefusal("1,4,11,28", "4,12,29", true) == "the DLC differs: this player's game lacks Pyramid Map Pack");
    CHECK(mesh::DlcRefusal("7,16", "16", false) == "the DLC differs: your game lacks Legend of Fuma");
    CHECK(mesh::DlcRefusal("111", "", false) == "the DLC differs: your game lacks DLC 111");
    CHECK(mesh::DlcRefusal("", "4", false) == "the DLC differs: the host's game lacks Origins");
    CHECK(mesh::DlcRefusal("4", "", false) == "the DLC differs: your game lacks Origins");
    // (what another PC sent: a number nobody knows, and no numbers at all)
    CHECK(mesh::DlcRefusal("4,99", "4", false) == "the DLC differs: your game lacks DLC 99");
    CHECK(mesh::DlcRefusal("4", "4,,x,12345678901,-1", false) == "the DLC differs");
  }

  // Online protocols that differ: the refusal says which player needs a newer OpenHoD, to the joiner and to the host.
  {
    CHECK(mesh::ProtocolRefusal(7, 6, false) == "you need a newer OpenHoD (online protocol: host 7, you 6)");
    CHECK(mesh::ProtocolRefusal(7, 6, true) ==
          "this player needs a newer OpenHoD (online protocol: host 7, joining player 6)");
    CHECK(mesh::ProtocolRefusal(7, 8, false) == "the host needs a newer OpenHoD (online protocol: host 7, you 8)");
    CHECK(mesh::ProtocolRefusal(7, 8, true) == "you need a newer OpenHoD (online protocol: host 7, joining player 8)");
    CHECK(mesh::ProtocolRefusal(65534, 65535, true).size() < 128);
    // A host on protocol 6 says "update OpenHoD" to a newer joiner too: the joiner reads who it is.
    CHECK(mesh::ReadRefusal("online protocol differs (host 6, you 7): update OpenHoD") ==
          "the host needs a newer OpenHoD (online protocol: host 6, you 7)");
    for (const char* other : {"wrong join key", "online protocol differs (host ", "online protocol differs (host 6, you )", ""})
      CHECK(mesh::ReadRefusal(other) == other);

    // Over the link, an older joiner: both players read that the joiner needs the newer OpenHoD.
    FakeNet net;
    Node host(&net, "h:1");
    std::string err;
    host.mesh.Host(&host.link, Cfg(1001, "Host", true), "KEYA", &err);
    FakeLink old(&net, "o:1");
    const ConnId c = old.Connect("h:1", &err);
    PumpAll({&host}, 2);
    mesh::wire::Writer hello;
    hello.U8(1);
    hello.U16(mesh::kProtocolVersion - 1);
    hello.Str("KEYA");
    hello.U64(Ip(2002));
    hello.Str("Old");
    hello.U8(static_cast<uint8_t>(link::Kind::kIp));
    for (int i = 0; i < 5; ++i) hello.Str("");
    old.Send(c, link::Lane::kControl, hello.data().data(), hello.data().size());
    PumpAll({&host}, 2);
    std::vector<link::Event> events;
    std::vector<link::Message> messages;
    old.Poll(&events, &messages);
    CHECK(messages.size() == 1 && messages[0].data.size() > 1 && messages[0].data[0] == 3);
    if (!messages.empty()) {
      mesh::wire::Reader r(messages[0].data.data() + 1, messages[0].data.size() - 1);
      CHECK(r.Str() == mesh::ProtocolRefusal(mesh::kProtocolVersion, mesh::kProtocolVersion - 1, false));
    }
    CHECK(host.refused.size() == 1 &&
          host.refused[0] == "Old: " + mesh::ProtocolRefusal(mesh::kProtocolVersion, mesh::kProtocolVersion - 1, true));
    CHECK(host.mesh.Members().size() == 1);

    // Over the link, an older host with its old text: the joiner reads that the host needs it.
    FakeLink old_host(&net, "oh:1");
    old_host.Listen(1, &err);
    Node j(&net, "j:1");
    j.mesh.Join(&j.link, Cfg(3003, "New", false), "oh:1", "KEYA", &err);
    PumpAll({&j}, 2);
    events.clear();
    messages.clear();
    old_host.Poll(&events, &messages);
    CHECK(messages.size() == 1);
    if (!messages.empty()) {
      mesh::wire::Writer no;
      no.U8(3);
      no.Str("online protocol differs (host 6, you 7): update OpenHoD");
      old_host.Send(messages[0].conn, link::Lane::kControl, no.data().data(), no.data().size());
    }
    PumpAll({&j}, 2);
    CHECK(j.mesh.state() == mesh::State::kRefused && j.mesh.refusal() == mesh::ProtocolRefusal(6, 7, false));
  }

  // A joiner that crashes stays in the roster (offline, same address); relaunched, it gets index and address back.
  {
    FakeNet net;
    Node host(&net, "h:1");
    auto j1 = std::make_unique<Node>(&net, "a:1");
    const std::string key = mesh::MakeJoinKey();
    std::string err;
    host.mesh.Host(&host.link, Cfg(1001, "Host", true), key, &err);
    j1->mesh.Join(&j1->link, Cfg(2002, "One", false), "h:1", key, &err);
    PumpAll({&host, j1.get()});
    const uint32_t a1 = j1->mesh.SelfAddress();
    const uint16_t i1 = j1->mesh.SelfIndex();
    j1->link.Crash();
    PumpAll({&host});
    mesh::Member m;
    CHECK(host.mesh.FindByAddress(a1, &m) && !m.online && m.index == i1);
    j1.reset();
    Node again(&net, "a2:1");
    again.mesh.Join(&again.link, Cfg(2002, "One", false), "h:1", key, &err);
    PumpAll({&host, &again});
    CHECK(again.mesh.SelfAddress() == a1 && again.mesh.SelfIndex() == i1);
    CHECK(host.mesh.FindByAddress(a1, &m) && m.online);
    CHECK(host.mesh.Members().size() == 2);
  }

  // Any number of different players may come and go: one gone for a minute leaves the roster, on the guests too, and
  // gets its address and its join count back when it returns later.
  {
    FakeNet net;
    Node host(&net, "h:1"), stays(&net, "s:1");
    const std::string key = mesh::MakeJoinKey();
    std::string err;
    host.mesh.Host(&host.link, Cfg(1001, "Host", true), key, &err);
    stays.mesh.Join(&stays.link, Cfg(1500, "Stays", true, "s"), "h:1", key, &err);
    PumpAll({&host, &stays});
    uint64_t t = 2000;
    uint32_t first_address = 0;
    std::set<uint16_t> indexes{stays.mesh.SelfIndex()};
    for (int i = 0; i < 40; ++i) {
      const std::string at = "p" + std::to_string(i);
      Node guest(&net, at + ":1");
      guest.mesh.Join(&guest.link, Cfg(2000 + i, "Guest", true, at), "h:1", key, &err);
      PumpAll({&host, &stays, &guest}, 8, t);
      CHECK(guest.mesh.state() == mesh::State::kInSession);
      indexes.insert(guest.mesh.SelfIndex());
      if (i == 0) first_address = guest.mesh.SelfAddress();
      guest.link.Crash();
      PumpAll({&host, &stays}, 2, t + 100);
      mesh::Member m;
      CHECK(host.mesh.FindByAddress(guest.mesh.SelfAddress(), &m) && !m.online);
      PumpAll({&host, &stays}, 4, t + 59000);
      CHECK(host.mesh.FindByAddress(guest.mesh.SelfAddress(), &m));  // (a minute)
      t += 61000;
      PumpAll({&host, &stays}, 4, t);
      CHECK(host.mesh.Members().size() == 2 && stays.mesh.Members().size() == 2);
    }
    CHECK(indexes.size() == 41);  // (an index is used again only once all were used)
    Node back(&net, "back:1");
    back.mesh.Join(&back.link, Cfg(2000, "Guest", false), "h:1", key, &err);
    PumpAll({&host, &stays, &back}, 8, t + 1000);
    mesh::Member m;
    CHECK(back.mesh.SelfAddress() == first_address);
    CHECK(stays.mesh.FindByAddress(first_address, &m) && m.online && m.joins == 2);
    // One that stays away less than a minute and comes back is not forgotten by the time it left first.
    back.link.Crash();
    PumpAll({&host, &stays}, 2, t + 2000);
    Node again(&net, "again:1");
    again.mesh.Join(&again.link, Cfg(2000, "Guest", false), "h:1", key, &err);
    PumpAll({&host, &stays, &again}, 8, t + 3000);
    PumpAll({&host, &stays, &again}, 8, t + 70000);
    CHECK(again.mesh.state() == mesh::State::kInSession && host.mesh.Members().size() == 3);
  }

  // A relaunch while the old link still looks alive replaces it.
  {
    FakeNet net;
    Node host(&net, "h:1"), j1(&net, "a:1"), j1b(&net, "a2:1");
    const std::string key = mesh::MakeJoinKey();
    std::string err;
    host.mesh.Host(&host.link, Cfg(1001, "Host", true), key, &err);
    j1.mesh.Join(&j1.link, Cfg(2002, "One", false), "h:1", key, &err);
    PumpAll({&host, &j1});
    j1b.mesh.Join(&j1b.link, Cfg(2002, "One", false), "h:1", key, &err);
    PumpAll({&host, &j1, &j1b});
    CHECK(j1b.mesh.state() == mesh::State::kInSession);
    CHECK(j1.mesh.state() == mesh::State::kLost);
    CHECK(host.mesh.Members().size() == 2);
    mesh::Member m;  // (never offline: the count of its joins tells the two games apart, on every PC)
    CHECK(host.mesh.FindByAddress(j1b.mesh.SelfAddress(), &m) && m.online && m.joins == 2);
    CHECK(j1b.mesh.FindByAddress(j1b.mesh.SelfAddress(), &m) && m.joins == 2);
    CHECK(host.mesh.SendGame(j1b.mesh.SelfAddress(), "z", 1));
    PumpAll({&host, &j1b}, 2, 3000);
    CHECK(j1b.got.size() == 1);
  }

  // The same between two joiners with a direct link. The new game's own link may be up before the host's roster says so: that
  // one stays, and only the link to the old game goes.
  for (const bool hello_first : {false, true}) {
    FakeNet net;
    Node host(&net, "h:1"), j1(&net, "a:1"), j2(&net, "b:1"), j2b(&net, "b2:1");
    const std::string key = mesh::MakeJoinKey();
    std::string err;
    host.mesh.Host(&host.link, Cfg(1001, "Host", true), key, &err);
    j1.mesh.Join(&j1.link, Cfg(2002, "One", true, "a"), "h:1", key, &err);
    PumpAll({&host, &j1});
    j2.mesh.Join(&j2.link, Cfg(3003, "Two", true, "b"), "h:1", key, &err);
    PumpAll({&host, &j1, &j2});
    const uint32_t a1 = j1.mesh.SelfAddress(), a2 = j2.mesh.SelfAddress();
    mesh::Member m;
    CHECK(j1.mesh.FindByAddress(a2, &m) && m.direct && m.joins == 1);
    j2b.mesh.Join(&j2b.link, Cfg(3003, "Two", true, "b2"), "h:1", key, &err);  // (j2 is gone: nobody pumps it)
    if (hello_first) {
      PumpAll({&host, &j2b}, 4, 3000);  // (its hello waits at j1 together with the roster: the link's is read last or first)
      CHECK(j2b.mesh.SendApp(a1, "new", 3));
    } else {
      net.unreachable.insert("a:1");  // (no link of its own yet)
      PumpAll({&host, &j2b}, 4, 3000);
    }
    PumpAll({&j1}, 1, 3010);
    CHECK(j1.mesh.FindByAddress(a2, &m) && m.joins == 2 && m.direct == hello_first);
    CHECK(j1.mesh.SendApp(a2, "for the new one", 15));
    PumpAll({&host, &j2b, &j1}, 4, 3020);
    CHECK(!j2b.got.empty() && j2b.got.back().data == "for the new one");
    if (hello_first) CHECK(!j1.got.empty() && j1.got.back().data == "new");
  }

  // F7.4 Steam: the player id must be the SteamID Steam proved; the host's lobby check replaces the join key;
  // Steam joiners link to each other by Steam P2P ("steam:<peer id>").
  {
    FakeNet net;
    Node host(&net, "steam:1001"), j1(&net, "steam:2002"), j2(&net, "steam:3003");
    std::set<uint64_t> lobby = {1001, 2002, 3003};
    auto steam_cfg = [&](uint64_t id, const char* name) {
      mesh::Config c = Cfg(id, name, false);
      c.self_id = id;  // a SteamID
      c.kind = link::Kind::kSteam;
      return c;
    };
    mesh::Config hc = steam_cfg(1001, "Host");
    hc.steam_admit = [&](uint64_t id) { return lobby.count(id) > 0; };
    std::string err;
    CHECK(host.mesh.Host(&host.link, hc, mesh::MakeJoinKey(), &err));
    CHECK(j1.mesh.Join(&j1.link, steam_cfg(2002, "One"), "steam:1001", "", &err));
    PumpAll({&host, &j1});
    CHECK(j2.mesh.Join(&j2.link, steam_cfg(3003, "Two"), "steam:1001", "", &err));
    PumpAll({&host, &j1, &j2}, 12);
    CHECK(j1.mesh.state() == mesh::State::kInSession && j2.mesh.state() == mesh::State::kInSession);
    mesh::Member m;
    CHECK(j2.mesh.FindByAddress(j1.mesh.SelfAddress(), &m) && m.direct && m.kind == link::Kind::kSteam);
    CHECK(j1.mesh.FindByAddress(j2.mesh.SelfAddress(), &m) && m.direct);
    const int host_game_before = host.link.sent_game;
    CHECK(j2.mesh.SendGame(j1.mesh.SelfAddress(), "p2p", 3));
    PumpAll({&host, &j1, &j2}, 2, 2000);
    CHECK(j1.got.size() == 1 && j1.got[0].data == "p2p");
    CHECK(host.link.sent_game == host_game_before);

    // In the lobby by its number, but the room is for the host's Steam friends: refused at once, with its own reason; once the
    // host opens the room the same player gets in, and who is in stays when it closes again.
    {
      FakeNet net2;
      Node h(&net2, "steam:1001"), s(&net2, "steam:7007"), s2(&net2, "steam:7007"), s3(&net2, "steam:8008");
      std::set<uint64_t> friends = {2002};
      bool friends_only = true;
      mesh::Config fc = steam_cfg(1001, "Host");
      fc.steam_admit = [](uint64_t) { return true; };
      fc.steam_welcome = [&](uint64_t id) { return !friends_only || friends.count(id) > 0; };
      CHECK(h.mesh.Host(&h.link, fc, mesh::MakeJoinKey(), &err));
      CHECK(s.mesh.Join(&s.link, steam_cfg(7007, "Stranger"), "steam:1001", "", &err));
      PumpAll({&h, &s});
      CHECK(s.mesh.state() == mesh::State::kRefused && s.mesh.refusal().find("Steam friends") != std::string::npos);
      CHECK(!h.refused.empty() && h.refused.back().find("Stranger: ") == 0);
      friends_only = false;
      CHECK(s2.mesh.Join(&s2.link, steam_cfg(7007, "Stranger"), "steam:1001", "", &err));
      PumpAll({&h, &s2});
      CHECK(s2.mesh.state() == mesh::State::kInSession);
      friends_only = true;
      friends.insert(8008);
      CHECK(s3.mesh.Join(&s3.link, steam_cfg(8008, "Friend"), "steam:1001", "", &err));
      PumpAll({&h, &s2, &s3}, 12);
      CHECK(s3.mesh.state() == mesh::State::kInSession && s2.mesh.state() == mesh::State::kInSession);

      // Whoever is refused gets one refusal and nothing else: no welcome, no list of players.
      Node s4(&net2, "steam:9009");
      CHECK(s4.mesh.Join(&s4.link, steam_cfg(9009, "Changed"), "steam:1001", "", &err));
      PumpAll({&h, &s2, &s3, &s4}, 12);
      CHECK(s4.mesh.state() == mesh::State::kRefused && s4.mesh.Members().empty() && s4.mesh.SelfAddress() == 0);

      // Going round the host: who was in while the room was open to everyone and has left calls a guest with their old place. The
      // guest answers nothing, for the host's list calls them gone; a player who is in is answered (the control).
      uint16_t place = 0;
      for (const auto& x : h.mesh.Members())
        if (x.peer_id == 7007) place = x.index;
      CHECK(place != 0);
      const auto calls = [&](const char* from) {  // a changed client's own words
        FakeLink raw(&net2, from);
        const ConnId c = raw.Connect("steam:8008", &err);
        PumpAll({&h, &s3}, 4, 1200);
        mesh::wire::Writer w;
        w.U8(5);  // kPeerHello
        w.U16(mesh::kProtocolVersion);
        w.Str("");
        w.U16(place);
        w.U64(7007);
        w.U32(1000);
        raw.Send(c, link::Lane::kControl, w.data().data(), w.data().size());
        PumpAll({&h, &s3}, 4, 1210);
        std::vector<link::Event> ev;
        std::vector<link::Message> msg;
        raw.Poll(&ev, &msg);
        raw.Shutdown();
        PumpAll({&h, &s3}, 4, 1220);
        return !msg.empty() && !msg[0].data.empty() && msg[0].data[0] == 6;  // kPeerOk
      };
      CHECK(calls("steam:7007"));
      s2.mesh.Leave();
      PumpAll({&h, &s2, &s3}, 12, 1300);
      CHECK(!calls("steam:7007"));
    }

    // What guests, who have left Steam's lobby, hear from the host: whether they may show the room, and who allows the direct route
    // (a dial says so in its address). And the room's seats, which the lobby doesn't count any more.
    {
      FakeNet net3;
      Node h(&net3, "steam:1001"), a(&net3, "steam:2002"), b(&net3, "steam:3003"), c(&net3, "steam:4004"), d(&net3, "steam:5005");
      std::set<uint64_t> in = {2002, 3003, 4004, 5005};
      const auto cfg = [&](uint64_t id, const char* name, bool allows) {
        mesh::Config x = steam_cfg(id, name);
        x.allows_direct = allows;
        return x;
      };
      mesh::Config fc = cfg(1001, "Host", true);
      fc.steam_admit = [&](uint64_t id) { return in.count(id) > 0; };
      fc.steam_seats = 4;
      CHECK(h.mesh.Host(&h.link, fc, mesh::MakeJoinKey(), &err) && !h.mesh.Open());
      CHECK(a.mesh.Join(&a.link, cfg(2002, "A", true), "steam:1001+direct", "", &err));
      PumpAll({&h, &a});
      CHECK(b.mesh.Join(&b.link, cfg(3003, "B", false), "steam:1001", "", &err));
      PumpAll({&h, &a, &b}, 12);
      in.clear();  // (both have left the lobby)
      in.insert(4004);
      net3.calls.clear();
      CHECK(c.mesh.Join(&c.link, cfg(4004, "C", true), "steam:1001+direct", "", &err));
      PumpAll({&h, &a, &b, &c}, 12);
      CHECK((net3.calls == std::vector<std::string>{"steam:1001+direct", "steam:2002+direct", "steam:3003"}));
      for (Node* n : {&h, &a, &b, &c})
        for (const auto& x : n->mesh.Members()) CHECK(x.allows_direct == (x.peer_id != 3003) && x.online && (n == &h || x.direct || x.vaddr == n->mesh.SelfAddress()));
      for (const bool open : {true, false, true}) {
        h.mesh.SetOpen(open);
        a.mesh.SetOpen(!open);  // (a guest's own word counts nothing)
        PumpAll({&h, &a, &b, &c});
        for (Node* n : {&h, &a, &b, &c}) CHECK(n->mesh.Open() == open);
      }
      // Full. Who comes back keeps their seat, also before the host noticed that they were gone; a free seat is anybody's.
      in.insert(5005);
      CHECK(d.mesh.Join(&d.link, cfg(5005, "D", true), "steam:1001", "", &err));
      PumpAll({&h, &a, &b, &c, &d});
      CHECK(d.mesh.state() == mesh::State::kRefused && d.mesh.refusal() == "the room is full" && !d.mesh.Open());
      CHECK(!h.refused.empty() && h.refused.back() == "D: the room is full");
      Node c2(&net3, "steam:4004"), d2(&net3, "steam:5005");
      CHECK(c2.mesh.Join(&c2.link, cfg(4004, "C", true), "steam:1001", "", &err));
      PumpAll({&h, &a, &b, &c2}, 12);
      CHECK(c2.mesh.state() == mesh::State::kInSession && c2.mesh.Open());
      b.mesh.Leave();
      PumpAll({&h, &a, &b, &c2}, 12);
      CHECK(d2.mesh.Join(&d2.link, cfg(5005, "D", true), "steam:1001", "", &err));
      PumpAll({&h, &a, &c2, &d2}, 12);
      CHECK(d2.mesh.state() == mesh::State::kInSession);
      h.mesh.Leave();
      CHECK(!h.mesh.Open());
    }

    // A Steam account that claims another player id is refused.
    Node liar(&net, "steam:4004");
    lobby.insert(4004);
    CHECK(liar.mesh.Join(&liar.link, steam_cfg(5005, "Liar"), "steam:1001", "", &err));
    PumpAll({&host, &liar});
    CHECK(liar.mesh.state() == mesh::State::kRefused);

    // The host's own refusals reach Callbacks::on_refused with the joiner's name.
    CHECK(!host.refused.empty() && host.refused.back().find("Liar: ") == 0);

    // Not in the host's Steam lobby: retried every 2 s while the host's lobby list may catch up, then refused
    // about 10 s after the first refusal.
    Node stranger(&net, "steam:6006");
    host.refused.clear();
    const link::ConnId before = net.next_conn;
    CHECK(stranger.mesh.Join(&stranger.link, steam_cfg(6006, "Stranger"), "steam:1001", "", &err));
    PumpAll({&host, &stranger}, 8, 1000);
    CHECK(stranger.mesh.state() == mesh::State::kJoining);
    for (uint64_t t = 1500; t <= 13000; t += 500) PumpAll({&host, &stranger}, 4, t);
    CHECK(stranger.mesh.state() == mesh::State::kRefused &&
          stranger.mesh.refusal().find("lobby") != std::string::npos);
    const auto dials = (net.next_conn - before) / 2;  // (a link has two ends)
    CHECK(dials >= 5 && dials <= 7);  // the first try and about 5 retries
    CHECK(host.refused.size() >= 1 && host.refused.size() <= 2);  // the host's player hears of them once in 10 s
    CHECK(!stranger.notices.empty() && stranger.notices.front().find("trying again") != std::string::npos);

    // A joiner the host's lobby list shows only after its first dial: the retry gets it in.
    Node late(&net, "steam:7007");
    CHECK(late.mesh.Join(&late.link, steam_cfg(7007, "Late"), "steam:1001", "", &err));
    PumpAll({&host, &late}, 8, 20000);
    CHECK(late.mesh.state() == mesh::State::kJoining);
    lobby.insert(7007);
    for (uint64_t t = 20500; t <= 24000; t += 500) PumpAll({&host, &late}, 4, t);
    CHECK(late.mesh.state() == mesh::State::kInSession);
  }

  // Over IP, a player id without the IP tag (a SteamID) is refused, even with the key.
  {
    FakeNet net;
    Node host(&net, "h:1"), j1(&net, "a:1");
    std::string err;
    const std::string key = mesh::MakeJoinKey();
    host.mesh.Host(&host.link, Cfg(1001, "Host", true), key, &err);
    mesh::Config c = Cfg(2002, "Claims a SteamID", false);
    c.self_id = 76561198000000001ull;
    j1.mesh.Join(&j1.link, c, "h:1", key, &err);
    PumpAll({&host, &j1});
    CHECK(j1.mesh.state() == mesh::State::kRefused);
  }

  // An IP connection never passes as Steam (no join key needed for Steam would let it skip the key).
  {
    FakeNet net;
    Node host(&net, "h:1"), j1(&net, "a:1");
    std::string err;
    host.mesh.Host(&host.link, Cfg(1001, "Host", true), mesh::MakeJoinKey(), &err);
    mesh::Config c = Cfg(2002, "Fake Steam", false);
    c.kind = link::Kind::kSteam;
    j1.mesh.Join(&j1.link, c, "h:1", "", &err);
    PumpAll({&host, &j1});
    CHECK(j1.mesh.state() == mesh::State::kRefused);
    CHECK(host.mesh.Members().size() == 1);
  }

  // A link that needs 6 s to come up (Steam looks for a relay): the host waits for it, the player gets in.
  {
    FakeNet net;
    Node host(&net, "h:1"), j1(&net, "a:1");
    const std::string key = mesh::MakeJoinKey();
    std::string err;
    host.mesh.Host(&host.link, Cfg(1001, "Host", true), key, &err);
    net.slow_handshake = true;
    j1.mesh.Join(&j1.link, Cfg(2002, "One", false), "h:1", key, &err);
    for (uint64_t t = 1000; t < 7000; t += 100) host.mesh.Pump(t);
    net.shaking();
    PumpAll({&host, &j1}, 6, 7000);
    CHECK(j1.mesh.state() == mesh::State::kInSession);
    CHECK(host.mesh.Members().size() == 2);
    // One that says nothing is closed after 15 s, whether its link came up or not. Until then its hello may still come: on
    // direct IP the link counts as up at once, and a line that loses packets for some seconds holds the hello back.
    FakeLink mute(&net, "m:1"), never(&net, "n:1");
    mute.Connect("h:1", &err);
    host.mesh.Pump(8000);
    net.shaking();
    never.Connect("h:1", &err);
    host.mesh.Pump(8001);
    CHECK(host.link.GetOpen() == 3);
    host.mesh.Pump(22900);
    CHECK(host.link.GetOpen() == 3);
    host.mesh.Pump(23500);
    CHECK(host.link.GetOpen() == 1);
  }

  // The link is up at once, but the joiner's hello needs 6 s (direct IP over a line that loses packets): it gets in.
  {
    FakeNet net;
    Node host(&net, "h:1"), j1(&net, "a:1");
    const std::string key = mesh::MakeJoinKey();
    std::string err;
    host.mesh.Host(&host.link, Cfg(1001, "Host", true), key, &err);
    net.slow.insert({"a:1", "h:1"});
    CHECK(j1.mesh.Join(&j1.link, Cfg(2002, "One", true, "a"), "h:1", key, &err));
    for (uint64_t t = 1000; t < 7000; t += 100) host.mesh.Pump(t), j1.mesh.Pump(t);
    CHECK(j1.mesh.state() == mesh::State::kJoining && host.link.GetOpen() == 1);
    net.slow.clear();
    while (net.Release("a:1", "h:1")) {}
    PumpAll({&host, &j1}, 6, 7000);
    CHECK(j1.mesh.state() == mesh::State::kInSession && host.mesh.Members().size() == 2);
    // A direct link to a guest that stays silent is closed after direct_timeout_ms: its dialler gave up then.
    FakeLink mute(&net, "m:1");
    mute.Connect("a:1", &err);
    j1.mesh.Pump(8000);
    j1.mesh.Pump(10900);
    CHECK(j1.link.GetOpen() == 2);
    j1.mesh.Pump(11100);
    CHECK(j1.link.GetOpen() == 1 && j1.mesh.state() == mesh::State::kInSession);
  }

  // Names and reasons of other PCs: valid UTF-8, short, one line, nothing that hides or turns the text.
  {
    using mesh::CleanName;
    using mesh::CleanText;
    CHECK(CleanName("Soma") == "Soma" && CleanName("  a b  ") == "a b" && CleanName("") == "Player" && CleanName(" \t\n") == "Player");
    CHECK(CleanName("a\r\nb\x1B[31m\x7F") == "ab[31m" && CleanName(std::string("x\0y", 3)) == "xy");
    CHECK(CleanName("\xC3\xA9\xE3\x81\x82\xF0\x9F\x98\x80") == "\xC3\xA9\xE3\x81\x82\xF0\x9F\x98\x80");
    CHECK(CleanName("a\xE2\x80\xAE" "b\xE2\x81\xA6" "c\xE2\x80\x8B" "d\xEF\xBB\xBF" "e\xC2\x85") == "abcde");
    CHECK(CleanName("a\xFF\xC3" "b\xC0\xAF\xED\xA0\x80\xF4\x90\x80\x80\xE3\x81") == "ab");  // (not UTF-8: left out)
    CHECK(CleanName(std::string(60000, 'n')).size() == 32 && CleanText(std::string(400, 'n'), 300).size() == 300);
    CHECK(CleanName("\xE2\x80\x8D\xEF\xB8\x8F \xE3\x85\xA4\xD8\x9C") == "Player" && CleanName("\xE3\x80\x80") == "Player");  // (nothing to see)
    CHECK(CleanName("\xE2\x9D\xA4\xEF\xB8\x8F") == "\xE2\x9D\xA4\xEF\xB8\x8F");
    std::string kana;
    for (int i = 0; i < 40; ++i) kana += "\xE3\x81\x82";
    CHECK(CleanName(kana).size() == 32 * 3);
  }
  {
    FakeNet net;
    Node host(&net, "h:1"), j1(&net, "a:1"), j2(&net, "b:1");
    const std::string key = mesh::MakeJoinKey();
    std::string err;
    host.mesh.Host(&host.link, Cfg(1001, "Ho\nst", true), key, &err);
    CHECK(j1.mesh.Join(&j1.link, Cfg(2002, "Bad\n[error] line\xFF", true, std::string(300, 'a')), "h:1", key, &err));
    PumpAll({&host, &j1});
    mesh::Member m;
    for (Node* n : {&host, &j1}) {
      CHECK(n->mesh.FindByAddress(j1.mesh.SelfAddress(), &m) && m.name == "Bad[error] line" && m.endpoint.empty());
      CHECK(n->mesh.FindByAddress(host.mesh.SelfAddress(), &m) && m.name == "Host");
    }
    // Refused again and again: the host's player hears of the same one once, and of five in all, in one line each.
    for (int i = 0; i < 20; ++i) {
      const std::string who = i < 10 ? "No\nkey" : "No\nkey" + std::to_string(i);
      CHECK(j2.mesh.Join(&j2.link, Cfg(3003, who.c_str(), false), "h:1", "AAAA", &err));
      PumpAll({&host, &j2}, 3, 20000 + 100 * i);
      j2.mesh.Leave();
    }
    CHECK(host.refused.size() == 5 && host.refused[0] == "Nokey: wrong join key" && host.refused[4] == "Nokey13: wrong join key");
    CHECK(j2.mesh.Join(&j2.link, Cfg(3003, "No key", false), "h:1", "AAAA", &err));
    PumpAll({&host, &j2}, 3, 40000);
    CHECK(host.refused.size() == 6);
  }
  // A host that sends odd text: the joiner cleans it too.
  {
    FakeNet net;
    FakeLink host(&net, "h:1");
    Node j(&net, "a:1");
    std::string err;
    host.Listen(1, &err);
    CHECK(j.mesh.Join(&j.link, Cfg(2002, "One", false), "h:1", "AAAA", &err));
    std::vector<link::Event> ev;
    std::vector<link::Message> msg;
    host.Poll(&ev, &msg);
    CHECK(!ev.empty());
    mesh::wire::Writer w;
    w.U8(3);  // kRefuse
    w.Str("no\r\n[error] " + std::string(5000, 'x'));
    if (!ev.empty()) host.Send(ev[0].conn, link::Lane::kControl, w.data().data(), w.data().size());
    PumpAll({&j}, 3, 2000);
    CHECK(j.mesh.state() == mesh::State::kRefused && j.mesh.refusal().size() == mesh::kMaxReasonChars && j.mesh.refusal().rfind("no[error] x", 0) == 0);
  }
  // Links that never say who they are: at most 64 wait, the oldest goes, and a player still gets in.
  {
    FakeNet net;
    Node host(&net, "h:1"), j1(&net, "a:1");
    FakeLink mute(&net, "m:1");
    const std::string key = mesh::MakeJoinKey();
    std::string err;
    host.mesh.Host(&host.link, Cfg(1001, "Host", true), key, &err);
    for (int i = 0; i < 200; ++i) mute.Connect("h:1", &err);
    host.mesh.Pump(1000);
    CHECK(host.link.GetOpen() == 64);
    CHECK(j1.mesh.Join(&j1.link, Cfg(2002, "One", false), "h:1", key, &err));
    PumpAll({&host, &j1}, 6, 1100);
    CHECK(j1.mesh.state() == mesh::State::kInSession && host.link.GetOpen() <= 65);
    mute.Shutdown();  // (it goes before the host's links to it)
  }
  {
    std::string address, k;
    CHECK(mesh::ParseJoinString("1.2.3.4:5#ABC", &address, &k) && address == "1.2.3.4:5" && k == "ABC");
    CHECK(!mesh::ParseJoinString("1.2.3.4:5#" + std::string(65, 'A'), &address, &k));
    CHECK(!mesh::ParseJoinString(std::string(300, '1') + ":5#ABC", &address, &k));
    CHECK(!mesh::ParseJoinString("1.2.3.4:5\n#ABC", &address, &k) && !mesh::ParseJoinString("1.2.3.4 :5#ABC", &address, &k));
  }

  // A joiner whose own port is taken still gets in; the others reach it through the host.
  {
    FakeNet net;
    Node host(&net, "h:1"), j1(&net, "a:1"), j2(&net, "b:1");
    const std::string key = mesh::MakeJoinKey();
    std::string err;
    host.mesh.Host(&host.link, Cfg(1001, "Host", true), key, &err);
    j1.link.port_taken = true;
    CHECK(j1.mesh.Join(&j1.link, Cfg(2002, "One", true, "a"), "h:1", key, &err));
    PumpAll({&host, &j1});
    CHECK(j2.mesh.Join(&j2.link, Cfg(3003, "Two", true, "b"), "h:1", key, &err));
    PumpAll({&host, &j1, &j2});
    CHECK(j1.mesh.state() == mesh::State::kInSession && j1.notices.size() == 1);
    mesh::Member m;
    CHECK(j2.mesh.FindByAddress(j1.mesh.SelfAddress(), &m) && !m.direct);
    CHECK(j2.mesh.SendGame(j1.mesh.SelfAddress(), "x", 1));
    PumpAll({&host, &j1, &j2}, 3, 2000);
    CHECK(j1.got.size() == 1);
  }

  CodeRooms();

  if (g_failures) {
    std::printf("test_mesh: %d failure(s)\n", g_failures);
    return 1;
  }
  std::printf("test_mesh: all passed\n");
  return 0;
}
