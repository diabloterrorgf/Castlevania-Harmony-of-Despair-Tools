// OpenHoD online (F7.2): the lobby (session ads and QoS data pushed between members) and the identities, over vnet
// on a fake link. Run by src/online/tests/run_tests.cmd.
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <string>
#include <thread>
#include <vector>

#include "../game/identity.h"
#include "../game/lobby.h"
#include "../game/vnet.h"
#include "../mesh/mesh.h"
#include "fake_link.h"

using namespace online;
using namespace online::game;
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

struct Raw {
  FakeLink link;
  mesh::Mesh mesh;
  std::vector<std::vector<uint8_t>> lobby;  // lobby-channel messages received (channel byte removed)
  Raw(FakeNet* net, const std::string& addr)
      : link(net, addr),
        mesh(mesh::Callbacks{nullptr,
                             [this](uint32_t, const uint8_t* d, size_t n) {
                               if (n && d[0] == vnet::kChannelLobby) lobby.emplace_back(d + 1, d + n);
                             },
                             nullptr, nullptr}) {}
};

void PumpAll(std::vector<Raw*> raws, int rounds, uint64_t t0) {
  for (int i = 0; i < rounds; ++i) {
    vnet::PumpOnce(t0 + i);
    for (auto* r : raws) r->mesh.Pump(t0 + i);
  }
}

lobby::SessionAd MakeAd(uint64_t id, int props) {
  lobby::SessionAd ad;
  ad.id = id;
  for (int i = 0; i < 16; ++i) ad.key[i] = static_cast<uint8_t>(i * 7);
  ad.flags = 0x28;
  ad.max_public = 4;
  ad.filled_public = 1;
  ad.state = 0;
  ad.host_name = "Hoster";
  ad.contexts = {{0x800A, 1}, {0x800B, 2}};
  for (int i = 0; i < props; ++i) ad.properties.push_back({0x10000000u + i, std::vector<uint8_t>(40, uint8_t(i))});
  return ad;
}

// A lobby state message as a member sends it: type 1, version 1, ads, QoS entries.
std::vector<uint8_t> StateMsg(const std::vector<lobby::SessionAd>& ads, uint64_t qos_id, bool qos_on,
                              const std::string& qos_data) {
  std::vector<uint8_t> m = {vnet::kChannelLobby, 1, 1, static_cast<uint8_t>(ads.size())};
  for (const auto& ad : ads) {
    auto e = lobby::EncodeAdForTest(ad);
    m.insert(m.end(), e.begin(), e.end());
  }
  m.push_back(qos_id ? 1 : 0);
  if (qos_id) {
    for (int i = 7; i >= 0; --i) m.push_back(static_cast<uint8_t>(qos_id >> (8 * i)));
    m.push_back(qos_on ? 1 : 0);
    m.push_back(static_cast<uint8_t>(qos_data.size() >> 8));
    m.push_back(static_cast<uint8_t>(qos_data.size()));
    m.insert(m.end(), qos_data.begin(), qos_data.end());
  }
  return m;
}

// The ads in a received state message (nullopt-ish: false when it is not a state message).
bool ReadStateAds(const std::vector<uint8_t>& msg, std::vector<lobby::SessionAd>* ads) {
  if (msg.size() < 3 || msg[0] != 1 || msg[1] != 1) return false;
  ads->clear();
  size_t pos = 3;
  for (int i = 0; i < msg[2]; ++i) {
    lobby::SessionAd ad;
    std::vector<uint8_t> rest(msg.begin() + pos, msg.end());
    if (!lobby::DecodeAdForTest(rest, &ad)) return false;
    pos += lobby::EncodeAdForTest(ad).size();
    ads->push_back(ad);
  }
  return true;
}

int main() {
  const mesh::Admission adm{"2.04", "all", "0.1", "none"};

  // Identities: online XUIDs from peer ids, distinct, never zero, Live's 0x0009 prefix.
  {
    const uint64_t a = identity::XuidForPeer(0xFE00000000001111ull), b = identity::XuidForPeer(0xFE00000000002222ull);
    CHECK((a >> 48) == 0x0009 && (b >> 48) == 0x0009 && a != b && (a & 0xFFFFFFFFFFFFull) != 0);
    CHECK(identity::XuidForPeer(0) != 0x0009000000000000ull);
    uint8_t kid[8];
    identity::WriteXnkid(0x8012345678ABCDEFull, kid);
    CHECK(kid[0] == 0x80 && kid[7] == 0xEF && identity::ReadXnkid(kid) == 0x8012345678ABCDEFull);
    // the host's name in the room list: the game's UTF-16 and back (every letter was a "?" there once)
    const std::vector<uint8_t> wide = {0, 'J', 0, 0xE9, 0x60, 0xAA, 0, 0};
    CHECK(identity::Utf16Be("J\xC3\xA9\xE6\x82\xAA") == wide && identity::FromUtf16Be(wide) == "J\xC3\xA9\xE6\x82\xAA");
    // what the game reads for a name with code page 0 (the SDK's RtlUnicodeToMultiByteN): the name's UTF-8, in its 16 bytes
    for (const std::string& name : {std::string("Hector"), std::string("\xE6\x9C\x88\xE4\xB8\x8BJos\xC3\xA9"), std::string("\xE5\x8F\x82\xE5\x8A\xA0\xE8\x80\x85 1")}) {
      const std::vector<uint8_t> w = identity::GameWide(name);
      std::string read;
      for (size_t i = 0; i + 1 < w.size(); i += 2) read += w[i] ? '?' : static_cast<char>(w[i + 1]);
      CHECK(read == name + std::string(1, '\0') && read.size() <= 16);
    }
    CHECK(identity::FromUtf16Be(identity::Utf16Be("a\xF0\x9F\xA6\x87" "b")) == "ab" && identity::Utf16Be("").size() == 2);
    CHECK(identity::Gamertag("12345678901234\xC3\xA9") == "12345678901234");  // (never half a character)
    CHECK(identity::Gamertag("") == "Player" && identity::Gamertag("ABCDEFGHIJKLMNOPQ").size() == 15);
  }

  // Names of long letters: cut before the letter that does not fit, for the game and in the ad.
  {
    const std::string ja = "\xE6\x82\xAA\xE9\xAD\x94\xE5\x9F\x8E\xE3\x83\x89\xE3\x83\xA9\xE3\x82\xAD";  // 6 letters of 3 bytes
    CHECK(identity::Gamertag(ja) == ja.substr(0, 15) && identity::Gamertag("A" + ja) == "A" + ja.substr(0, 12));
    CHECK(identity::Gamertag("AB" + ja) == "AB" + ja.substr(0, 12));
    CHECK(identity::Gamertag("123456789012\xF0\x9F\xA6\x87") == "123456789012");
    lobby::SessionAd ad;
    ad.host_name = ja + ja;  // 36 bytes, 32 fit
    lobby::SessionAd back;
    CHECK(lobby::DecodeAdForTest(lobby::EncodeAdForTest(ad), &back) && back.host_name == (ja + ja).substr(0, 30));
  }

  // The ad encoding keeps every property (Quick Search needs them: Dojutsu item 7), even past v0.8's datagram cap.
  {
    auto ad = MakeAd(0x8000000000000001ull, 40);
    lobby::SessionAd back;
    CHECK(lobby::DecodeAdForTest(lobby::EncodeAdForTest(ad), &back));
    CHECK(back.id == ad.id && back.properties.size() == 40 && back.properties[39].value == ad.properties[39].value &&
          back.contexts.size() == 2 && back.host_name == "Hoster" && std::memcmp(back.key, ad.key, 16) == 0);
    auto bytes = lobby::EncodeAdForTest(ad);
    bytes.resize(bytes.size() - 5);
    CHECK(!lobby::DecodeAdForTest(bytes, &back));  // truncated: refused
    // More than any room list holds: refused, though the bytes are there. (The name's length is byte 48.)
    ad.host_name.assign(32, 'n'), ad.contexts.assign(32, {}), ad.properties.assign(64, {});
    bytes = lobby::EncodeAdForTest(ad);
    CHECK(lobby::DecodeAdForTest(bytes, &back) && back.contexts.size() == 32 && back.properties.size() == 64);
    bytes.resize(bytes.size() + 1024);
    for (const size_t at : {size_t{48}, size_t{48 + 33}, size_t{48 + 33 + 1 + 32 * 8}}) {
      auto more = bytes;
      ++more[at];
      CHECK(!lobby::DecodeAdForTest(more, &back));
    }
  }

  FakeNet net;
  FakeLink host_link(&net, "h:1");
  Raw j1(&net, "a:1");
  vnet::SetManualPump(true);
  vnet::Options o;
  o.mode = vnet::Mode::kIpHost;
  o.name = "Hoster";
  o.port = 1;
  std::string err;
  CHECK(vnet::Start(o, adm, &host_link, &err));
  lobby::Start();
  std::string addr, key;
  CHECK(mesh::ParseJoinString(vnet::JoinString(), &addr, &key));
  mesh::Config c;
  c.self_id = 0xFE00000000002222ull;
  c.name = "One";
  c.admission = adm;
  CHECK(j1.mesh.Join(&j1.link, c, "h:1", key, &err));
  PumpAll({&j1}, 8, 1000);
  const uint32_t ah = vnet::SelfAddress(), a1 = j1.mesh.SelfAddress();
  CHECK(ah && a1);

  // The roster change made the host push its (empty) state to the new member.
  {
    std::vector<lobby::SessionAd> ads;
    CHECK(!j1.lobby.empty() && ReadStateAds(j1.lobby.back(), &ads) && ads.empty());
  }

  // Advertising pushes the ad to the members at once.
  {
    j1.lobby.clear();
    lobby::Advertise(MakeAd(0x8000000000000010ull, 3));
    PumpAll({&j1}, 2, 2000);
    std::vector<lobby::SessionAd> ads;
    CHECK(!j1.lobby.empty() && ReadStateAds(j1.lobby.back(), &ads) && ads.size() == 1 &&
          ads[0].id == 0x8000000000000010ull && ads[0].properties.size() == 3);
    lobby::Withdraw(0x8000000000000010ull);
    PumpAll({&j1}, 2, 2100);
    CHECK(ReadStateAds(j1.lobby.back(), &ads) && ads.empty());
  }

  // A member's pushed ads and QoS data answer searches and lookups at once; our own ads are never search results.
  {
    lobby::Advertise(MakeAd(0x8000000000000020ull, 1));
    auto msg = StateMsg({MakeAd(0x8000000000000030ull, 2)}, 0x8000000000000030ull, true, "qosdata");
    CHECK(j1.mesh.SendApp(ah, msg.data(), msg.size()));
    PumpAll({&j1}, 2, 3000);
    auto found = lobby::Search(0);
    CHECK(found.size() == 1 && found[0].host == a1 && found[0].ad.id == 0x8000000000000030ull &&
          found[0].ad.properties.size() == 2);
    CHECK(lobby::Search(0, 0x8000000000000030ull).size() == 1 && lobby::Search(0, 0x1234).empty());
    auto q = lobby::Qos(a1, 0x8000000000000030ull, 0);
    CHECK(q.contacted && q.enabled && std::string(q.data.begin(), q.data.end()) == "qosdata" && q.rtt_ms >= 1);
    CHECK(!lobby::Qos(a1, 0x9999, 0).contacted);           // not listening for that session: no answer
    CHECK(!lobby::Qos(0x0A0B0C0D, 0x8000000000000030ull, 1000).contacted);  // not a member: at once
    // Our own QoS listen: answered locally.
    std::vector<uint8_t> mine = {'m', 'e'};
    lobby::SetQosListen(0x8000000000000020ull, true, &mine);
    auto own = lobby::Qos(ah, 0x8000000000000020ull, 0);
    CHECK(own.contacted && own.enabled && own.data == mine);
    lobby::SetQosListen(0x8000000000000020ull, false, nullptr);
    own = lobby::Qos(ah, 0x8000000000000020ull, 0);
    CHECK(own.contacted && !own.enabled && own.data.empty());
    lobby::ReleaseQosListen(0x8000000000000020ull);
    CHECK(!lobby::Qos(ah, 0x8000000000000020ull, 0).contacted);
  }

  // A search right after a join waits for the new member (asks it), and gets its ads once it answers.
  {
    Raw j2(&net, "b:1");
    mesh::Config c2 = c;
    c2.self_id = 0xFE00000000003333ull;
    c2.name = "Two";
    CHECK(j2.mesh.Join(&j2.link, c2, "h:1", key, &err));
    PumpAll({&j1, &j2}, 8, 4000);
    const uint32_t a2 = j2.mesh.SelfAddress();
    CHECK(a2 != 0);
    // The host has not heard from j2 yet (a raw mesh does not push). A search waits; j2 answers the ask.
    std::atomic<bool> done{false};
    std::vector<lobby::Found> found;
    std::thread searcher([&] {
      found = lobby::Search(3000);
      done = true;
    });
    bool asked = false;
    for (int i = 0; i < 2000 && !done; ++i) {
      PumpAll({&j1, &j2}, 1, 5000 + i);
      if (!asked) {
        for (const auto& m : j2.lobby) {
          if (m.size() >= 2 && m[0] == 2 && m[1] == 1) {  // an ask
            asked = true;
            auto reply = StateMsg({MakeAd(0x8000000000000040ull, 1)}, 0, false, "");
            CHECK(j2.mesh.SendApp(ah, reply.data(), reply.size()));
          }
        }
      }
      std::this_thread::sleep_for(std::chrono::microseconds(200));
    }
    searcher.join();
    CHECK(asked);
    bool saw_j1 = false, saw_j2 = false;
    for (const auto& f : found) {
      saw_j1 |= f.host == a1 && f.ad.id == 0x8000000000000030ull;
      saw_j2 |= f.host == a2 && f.ad.id == 0x8000000000000040ull;
    }
    CHECK(found.size() == 2 && saw_j1 && saw_j2);
  }

  // Two threads push at once (the game changes the room while the pump thread answers a roster change): the state that arrives
  // last is always the newest one.
  {
    int stale = 0;
    for (int round = 0; round < 3000; ++round) {
      auto ad = MakeAd(0x8000000000000077ull, 40);
      ad.filled_public = 1;
      lobby::Advertise(ad);
      j1.mesh.Pump(9000);
      j1.lobby.clear();
      ad.filled_public = 2;
      std::atomic<int> ready{0};
      auto go = [&] { for (++ready; ready < 2;) {} };
      std::thread again([&] { go(); lobby::SetQosListen(0x77, true, nullptr); });  // (any push of our state)
      go();
      lobby::Advertise(ad);
      again.join();
      j1.mesh.Pump(9000);
      std::vector<lobby::SessionAd> ads;
      bool newest = false;
      if (!j1.lobby.empty() && ReadStateAds(j1.lobby.back(), &ads))
        for (const auto& a : ads) newest = newest || (a.id == ad.id && a.filled_public == 2);
      if (!newest) ++stale;
    }
    if (stale) std::printf("the older state came last in %d of 3000 rounds\n", stale);
    CHECK(stale == 0);
  }

  lobby::Stop();
  vnet::Stop();
  CHECK(lobby::Search(0).empty());

  if (g_failures) {
    std::printf("test_lobby: %d failure(s)\n", g_failures);
    return 1;
  }
  std::printf("test_lobby: all passed\n");
  return 0;
}
