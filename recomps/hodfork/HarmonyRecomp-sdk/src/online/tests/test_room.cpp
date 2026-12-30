// OpenHoD online: a code room over a room server in memory: the talk with the server, the proof of the key, the sealed messages
// (room/client.h, door.h). The cryptography is a stand-in (fake_seal.h). Run by src/online/tests/run_tests.cmd.
#include <cstdio>
#include <memory>
#include <string>
#include <vector>

#include "../room/code.h"
#include "../room/door.h"
#include "../room/signal.h"
#include "fake_room_server.h"
#include "fake_seal.h"

using namespace online::room;
using online_test::FakeServer;
using Type = DoorEvent::Type;

static int g_failures = 0;
#define CHECK(cond)                                               \
  do {                                                            \
    if (!(cond)) {                                                \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #cond); \
      ++g_failures;                                               \
    }                                                             \
  } while (0)

static uint64_t g_now = 1000;

struct Player {
  Door door;
  std::vector<DoorEvent> events;
  explicit Player(FakeServer& s) : door(s.Connect(), "https://rooms.test", 31) {}
  size_t Count(Type t) const {
    size_t n = 0;
    for (auto& e : events) n += e.type == t;
    return n;
  }
  const DoorEvent* Last(Type t) const {
    for (size_t i = events.size(); i--;) if (events[i].type == t) return &events[i];
    return nullptr;
  }
  std::string Failed() const { return Last(Type::kFailed) ? Last(Type::kFailed)->word : std::string(); }
};

static void Run(std::initializer_list<Player*> players, int rounds = 12, uint64_t step = 10) {
  for (int i = 0; i < rounds; ++i, g_now += step)
    for (Player* p : players) p->door.Poll(g_now, &p->events);
}

// A connection message as the library writes it, with these names.
static Bytes Message(const std::string& from, const std::string& to, const std::string& rest = "body") {
  Bytes m;
  const auto field = [&](int number, const std::string& s) {
    m.push_back(static_cast<uint8_t>(number << 3 | 2)), m.push_back(static_cast<uint8_t>(s.size()));
    m.insert(m.end(), s.begin(), s.end());
  };
  m.push_back(9 << 3 | 5), m.insert(m.end(), {1, 2, 3, 4});
  field(8, "str:" + from), field(10, "str:" + to), field(2, rest);
  return m;
}

static bool Contains(const std::vector<std::string>& all, const std::string& what) {
  for (auto& s : all) if (s.find(what) != std::string::npos) return true;
  return false;
}

int main() {
  // ---- names in the library's messages ----
  CHECK(SignalIsHonest(Message("m2", "m1"), 2, 1) && !SignalIsHonest(Message("m3", "m1"), 2, 1) && !SignalIsHonest(Message("m2", "m3"), 2, 1));
  {
    Bytes twice = Message("m2", "m1"), again = Message("m3", "m1");
    twice.insert(twice.end(), again.begin(), again.end());
    CHECK(!SignalIsHonest(twice, 2, 1));
    // The same field under a tag of five bytes, whose upper bits the library cuts off: it would read "m1" there.
    Bytes sly = Message("m3", "m2");
    const std::string m1 = "str:m1";
    for (uint8_t t : {0xC2, 0x80, 0x80, 0x80, 0x10}) sly.push_back(t);
    sly.push_back(static_cast<uint8_t>(m1.size())), sly.insert(sly.end(), m1.begin(), m1.end());
    CHECK(!SignalIsHonest(sly, 3, 2));
    Bytes cut = Message("m2", "m1");
    for (size_t n = 0; n < cut.size(); ++n) { std::string f, t; (void)SignalNames(Bytes(cut.begin(), cut.begin() + n), &f, &t); }
    CHECK(!SignalIsHonest({}, 2, 1) && !SignalIsHonest({0xFF, 0xFF, 0xFF}, 2, 1) && !SignalIsHonest({0x42, 0xFF, 0xFF, 0xFF, 0xFF, 0x0F}, 2, 1));
  }
  // ---- base64 ----
  for (const char* s : {"", "f", "fo", "foo", "foob", "fooba", "foobar"}) {
    const std::string t = s;
    Bytes back;
    CHECK(FromBase64(ToBase64(Bytes(t.begin(), t.end())), &back) && std::string(back.begin(), back.end()) == t);
  }
  { Bytes b; CHECK(!FromBase64("Zg=", &b) && !FromBase64("Zh==", &b) && !FromBase64("Z===", &b) && !FromBase64("Zm9v\n", &b) && !FromBase64("Zg==Zg==", &b)); }

  // ---- a room of three ----
  {
    FakeServer s;
    Player host(s), a(s), b(s);
    host.door.Host();
    Run({&host});
    CHECK(host.Count(Type::kReady) == 1 && host.door.Self() == 1);
    const std::string code = host.door.Code();
    std::string plain;
    CHECK(ReadCode(code, &plain) && plain == code && RoomNumberOf(code) == s.number);
    CHECK(s.passes == 0);   // (no pass for a room nobody is in)
    a.door.Join(code);
    Run({&host, &a});
    CHECK(a.Count(Type::kReady) == 1 && a.Count(Type::kPass) == 1 && host.Count(Type::kPass) == 1 && a.door.Self() == 2);
    b.door.Join(code);
    Run({&host, &a, &b});
    CHECK(b.Count(Type::kReady) == 1 && b.door.Self() == 3);
    CHECK(a.door.JoinKey() == host.door.JoinKey() && b.door.JoinKey() == host.door.JoinKey() && host.door.JoinKey().size() == 52);
    CHECK(a.door.Party() == host.door.Party() && b.door.Party() == host.door.Party());
    CHECK(a.Last(Type::kPass)->pass.host == "relay.test" && a.Last(Type::kPass)->pass.port == 3478 && a.Last(Type::kPass)->pass.user != b.Last(Type::kPass)->pass.user);

    // Messages reach the right one, whole; guests talk to each other, too.
    CHECK(a.door.SendSignal(1, Message("m2", "m1", "to host")) && a.door.SendSignal(3, Message("m2", "m3", "to b")));
    Run({&host, &a, &b});
    CHECK(host.Count(Type::kSignal) == 1 && host.Last(Type::kSignal)->member == 2 && host.Last(Type::kSignal)->data == Message("m2", "m1", "to host"));
    CHECK(b.Count(Type::kSignal) == 1 && b.Last(Type::kSignal)->data == Message("m2", "m3", "to b"));
    // A guest that says it is another one: the receiver drops it.
    a.door.SendSignal(3, Message("m1", "m3"));
    Run({&host, &a, &b});
    CHECK(b.Count(Type::kSignal) == 1);

    // The server never got the key, nor the secret, nor anything readable.
    CHECK(!Contains(s.seen, KeyOf(code)) && !Contains(s.seen, host.door.JoinKey()));
    for (auto& t : s.seen) {
      const size_t at = t.find("\"d\":\"");
      if (at == std::string::npos) continue;
      Bytes raw;
      CHECK(FromBase64(t.substr(at + 5, t.find('"', at + 5) - at - 5), &raw));
      const std::string text(raw.begin(), raw.end());
      CHECK(text.find("to host") == std::string::npos && text.find("str:m") == std::string::npos && text.find(KeyOf(code)) == std::string::npos);
    }

    // The same message twice, or an older one: taken once. A changed one: not at all. One for another member: neither.
    std::string kept;
    s.tamper = [&](int, int, std::string* d) { kept = *d; };
    a.door.SendSignal(1, Message("m2", "m1", "once"));
    Run({&host});
    const size_t had = host.Count(Type::kSignal);
    s.tamper = nullptr;
    const auto say = [&](int to, int from, const std::string& d) { s.Say(to, "{\"t\":\"msg\",\"from\":" + std::to_string(from) + ",\"d\":\"" + d + "\"}"); };
    say(1, 2, kept);
    say(3, 2, kept);
    say(1, 3, kept);
    std::string changed = kept;
    changed[60] = changed[60] == 'A' ? 'B' : 'A';
    say(1, 2, changed);
    const size_t b_had = b.Count(Type::kSignal);
    Run({&host, &b});
    CHECK(host.Count(Type::kSignal) == had && b.Count(Type::kSignal) == b_had);

    // Somebody leaves; the host puts somebody out; the host closes the room.
    a.door.Bye();
    Run({&host, &b});
    CHECK(host.Last(Type::kGone) && host.Last(Type::kGone)->member == 2 && b.Last(Type::kGone));
    Player c(s);
    c.door.Join(code);
    Run({&host, &b, &c});
    CHECK(c.Count(Type::kReady) == 1 && c.door.Self() == 4);
    host.door.Remove(4, word::kRefused);
    Run({&host, &b, &c});
    CHECK(c.Failed() == word::kRefused && b.Failed().empty());
    host.door.Bye();
    Run({&b});
    CHECK(b.Failed() == word::kRoomOver && !b.door.SendSignal(1, Message("m3", "m1")));
  }

  // ---- wrong codes ----
  {
    FakeServer s;
    Player host(s);
    host.door.Host();
    Run({&host});
    const std::string code = host.door.Code();
    const auto wrong = [&](int i) {
      std::string w = code;
      for (int k = 0; k < 2; ++k, i /= 32) w[11 - k] = kCodeSigns[(kCodeSigns.find(w[11 - k]) + 1 + i % 31) % 32];
      return w;
    };
    { Player p(s); p.door.Join("ZZZZZZ" + KeyOf(code)); Run({&host, &p}); CHECK(p.Failed() == word::kNoRoom); }
    for (int i = 0; i < 5; ++i) {
      Player p(s);
      p.door.Join(wrong(i));
      Run({&host, &p});
      CHECK(p.Failed() == word::kWrongKey && p.Count(Type::kReady) == 0 && p.Count(Type::kPass) == 0);
    }
    CHECK(host.Count(Type::kShut) == 1);
    { Player p(s); p.door.Join(code); Run({&host, &p}); CHECK(p.Failed() == word::kDoorClosed); }  // (the right one, too)
    g_now += 60000;
    { Player p(s); p.door.Join(code); Run({&host, &p}); CHECK(p.Count(Type::kReady) == 1); }
    CHECK(s.passes == 2);   // (the host's and this one's: a wrong key costs none)

    // Tries that stop half-way don't shut the door, and teach nothing.
    for (int i = 0; i < 20; ++i) { Player p(s); p.door.Join(wrong(i)); p.door.Poll(g_now, &p.events); host.door.Poll(g_now, &host.events); p.door.Bye(); Run({&host}, 2); }
    CHECK(host.Count(Type::kShut) == 1);

    // More at the door at once than tries are left: those that come after it was shut aren't looked at.
    std::vector<std::unique_ptr<Player>> many;
    for (int i = 0; i < 8; ++i) many.push_back(std::make_unique<Player>(s)), many.back()->door.Join(wrong(i));
    for (int r = 0; r < 12; ++r, g_now += 10) {
      for (auto& p : many) p->door.Poll(g_now, &p->events);
      host.door.Poll(g_now, &host.events);
    }
    int told_wrong = 0, closed = 0;
    for (auto& p : many) told_wrong += p->Failed() == word::kWrongKey, closed += p->Failed() == word::kDoorClosed;
    CHECK(told_wrong == 5 && closed == 3 && host.Count(Type::kShut) == 2);
  }

  // ---- a server in the middle: it changes the points, or plays the host itself ----
  {
    FakeServer s;
    Player host(s), a(s);
    host.door.Host();
    Run({&host});
    s.tamper = [](int from, int, std::string* d) {
      Bytes m;
      if (from != 1 || !FromBase64(*d, &m) || m[0] != 2) return;
      m[1] ^= 1;
      *d = ToBase64(m);
    };
    a.door.Join(host.door.Code());
    Run({&host, &a});
    CHECK(a.Failed() == word::kWrongKey && a.Count(Type::kReady) == 0);
  }
  {
    FakeServer s;
    Player host(s), a(s);
    host.door.Host();
    Run({&host});
    s.tamper = [](int from, int, std::string* d) {   // (a secret of its own in place of the host's)
      Bytes m;
      if (from == 1 && FromBase64(*d, &m) && m[0] == 4) *d = ToBase64(Bytes(m.size(), 4));
    };
    a.door.Join(host.door.Code());
    Run({&host, &a});
    CHECK(a.Failed() == word::kWrongKey && a.Count(Type::kReady) == 0);
  }

  // ---- the line to the server breaks and comes back; passes ----
  {
    FakeServer s;
    Player host(s), a(s);
    host.door.Host();
    Run({&host});
    a.door.Join(host.door.Code());
    Run({&host, &a});
    CHECK(a.Count(Type::kReady) == 1);
    s.Drop(2);
    Run({&a}, 1);
    CHECK(a.Count(Type::kAway) == 1 && a.Failed().empty() && !a.door.SendSignal(1, Message("m2", "m1")));
    Run({&host, &a}, 12, 100);
    CHECK(a.Count(Type::kBack) == 1 && s.last.path == "/v1/resume/" + s.number && a.door.Self() == 2);
    CHECK(!Contains({s.last.path}, KeyOf(host.door.Code())));
    CHECK(a.door.SendSignal(1, Message("m2", "m1", "after")));
    Run({&host, &a});
    CHECK(host.Last(Type::kSignal)->data == Message("m2", "m1", "after"));

    // No server for a while: 1, 2, 4, ... 60 seconds between the tries, one word about it.
    s.Drop(2);
    s.refuse = "down";
    const int before = s.connects;
    Run({&a}, 180, 1000);
    CHECK(s.connects - before >= 6 && s.connects - before <= 9 && a.Count(Type::kAway) == 2 && a.Failed().empty());
    s.refuse.clear();
    Run({&host, &a}, 70, 1000);
    CHECK(a.Count(Type::kBack) == 2);

    // A new pass 7 to 8 minutes after the last; refused: asked again each minute, and the player hears why.
    const size_t had = a.Count(Type::kPass);
    Run({&host, &a}, 500, 1000);
    CHECK(a.Count(Type::kPass) == had + 1 && a.Count(Type::kWarning) == 0);
    s.refuse_renew = "limit";
    Run({&host, &a}, 700, 1000);
    CHECK(a.Count(Type::kPass) == had + 1 && a.Count(Type::kWarning) >= 3 && a.Last(Type::kWarning)->word == word::kLimit && a.Last(Type::kWarning)->until == 1800000000);
    s.refuse_renew.clear();
    Run({&host, &a}, 70, 1000);
    CHECK(a.Count(Type::kPass) == had + 2);

    // A line that looks alive but isn't: noticed by the missing answer to "ping".
    CHECK(s.pings > 30);
    s.answers = false;
    const size_t away = a.Count(Type::kAway);
    Run({&a}, 60, 1000);
    CHECK(a.Count(Type::kAway) == away + 1);
    s.answers = true;
    Run({&host, &a}, 130, 1000);
    CHECK(a.Count(Type::kBack) == 3);

    // The room is gone when we come back.
    s.Drop(2);
    s.open = false;
    Run({&a}, 12, 1000);
    CHECK(a.Failed() == word::kRoomOver);
  }

  // ---- a line that breaks in the middle of the handshake: each word may be the lost one, on either side ----
  for (int lost = 1; lost <= 4; ++lost) {
    for (int who : {1, 2}) {
      FakeServer s;
      Player host(s), a(s);
      host.door.Host();
      Run({&host});
      bool done = false;
      s.tamper = [&](int, int, std::string* d) {
        Bytes m;
        if (done || !FromBase64(*d, &m) || m[0] != lost) return;
        done = true;
        *d = "";        // (this word is gone, and the line with it)
        s.Drop(who);
      };
      a.door.Join(host.door.Code());
      Run({&host, &a}, 200, 100);
      CHECK(done && a.Count(Type::kReady) == 1 && a.Failed().empty() && host.Failed().empty() && a.door.JoinKey() == host.door.JoinKey());
      CHECK(a.Count(Type::kPass) >= 1);
    }
  }
  // ... and the server's own words: let in, or told so, while the line was broken.
  for (int who : {1, 2}) {
    FakeServer s;
    Player host(s), a(s);
    host.door.Host();
    Run({&host});
    a.door.Join(host.door.Code());
    for (int i = 0; i < 3; ++i) a.door.Poll(g_now += 10, &a.events), host.door.Poll(g_now, &host.events);
    // (the proof is with the host now: it says "admit" in this step, and `who` hears nothing of it)
    s.Drop(who);
    Run({&host, &a}, 200, 100);
    CHECK(a.Count(Type::kReady) == 1 && a.Count(Type::kPass) >= 1 && a.door.JoinKey() == host.door.JoinKey());
  }

  // The server lives somewhere else: asked once more there, and the place in the room is kept there. Nothing but https and a name is
  // followed, nor a second word of it, nor one of a server without TLS.
  {
    FakeServer s;
    s.moves["https://rooms.test"] = "https://new-rooms.test";
    Player host(s), a(s);
    host.door.Host();
    Run({&host});
    CHECK(host.Count(Type::kReady) == 1 && s.last.server == "https://new-rooms.test" && s.connects == 2);
    a.door.Join(host.door.Code());
    Run({&host, &a});
    CHECK(a.Count(Type::kReady) == 1);
    s.moves["https://new-rooms.test"] = "https://third.test";  // (nobody who has a place is sent away)
    s.Drop(2);
    Run({&host, &a}, 12, 200);
    CHECK(a.Count(Type::kBack) == 1 && s.last.server == "https://new-rooms.test" && s.last.path == "/v1/resume/" + s.number);
    Player twice(s);
    const int before = s.connects;
    twice.door.Join(host.door.Code());
    Run({&host, &twice});
    CHECK(twice.Failed() == word::kDown && s.connects == before + 2);
  }
  for (const char* bad : {"", "http://new-rooms.test", "http://127.0.0.1:80", "https://", "https://a", "https://new-rooms.test:8443", "https://new-rooms.test/x", "https://me@new-rooms.test",
                          "https://NEW.test", "new-rooms.test", "https://new rooms.test"}) {
    FakeServer s;
    s.moves["https://rooms.test"] = bad;
    Player host(s);
    host.door.Host();
    Run({&host});
    CHECK(host.Failed() == word::kDown && s.connects == 1);
  }
  {
    FakeServer s;
    s.moves["http://127.0.0.1:1"] = "https://new-rooms.test";
    Door host(s.Connect(), "http://127.0.0.1:1", 31);
    std::vector<DoorEvent> e;
    host.Host();
    host.Poll(g_now, &e);
    CHECK(e.size() == 1 && e[0].word == word::kDown && s.connects == 1);
  }
  // Alone, the host asks for no pass: not before the first guest, not after the last one, nor back from a broken line. The next
  // guest brings it one, and then it asks again.
  {
    FakeServer s;
    Player host(s), a(s), b(s);
    host.door.Host();
    Run({&host}, 1000, 1000);
    CHECK(host.door.Alone() && s.passes == 0 && s.renews_alone == 0);
    a.door.Join(host.door.Code());
    Run({&host, &a});
    CHECK(!host.door.Alone() && !a.door.Alone());
    Run({&host, &a}, 500, 1000);
    CHECK(host.Count(Type::kPass) == 2 && a.Count(Type::kPass) == 2);
    a.door.Bye();
    Run({&host});
    CHECK(host.door.Alone());
    const int passes = s.passes;
    Run({&host}, 2000, 1000);  // (longer than the pass is good for)
    s.Drop(1);
    Run({&host}, 600, 1000);
    CHECK(host.Count(Type::kBack) == 1 && host.door.Alone() && s.passes == passes && s.renews_alone == 0 && host.Count(Type::kWarning) == 0);
    s.host_pass_is_old = true;
    b.door.Join(host.door.Code());
    Run({&host, &b});
    CHECK(b.Count(Type::kReady) == 1 && !host.door.Alone() && host.Count(Type::kPass) == 3 && s.passes == passes + 2);
    Run({&host, &b}, 500, 1000);
    CHECK(host.Count(Type::kPass) == 4 && b.Count(Type::kPass) == 2);
    // The last guest leaves while the host's request is on its way: refused, and nobody hears of it.
    s.renew_s = 1;
    Player c(s);
    s.host_pass_is_old = true;
    c.door.Join(host.door.Code());
    Run({&host, &b, &c});
    s.hold_renew = true;
    Run({&host}, 5, 1000);
    CHECK(s.held > 0 && !host.door.Alone());
    b.door.Bye(), c.door.Bye();
    s.hold_renew = false;
    s.Say(1, "{\"t\":\"error\",\"why\":\"slow_down\",\"until\":0,\"retry\":60}");
    Run({&host}, 300, 1000);
    CHECK(host.door.Alone() && s.renews_alone == 0 && host.Count(Type::kWarning) == 0 && host.Failed().empty());
  }
  // The host's "admit" is out, its first pass gets lost with the line: it asks for one when it is back.
  for (bool lose_admit : {false, true}) {
    FakeServer s;
    Player host(s), a(s);
    host.door.Host();
    Run({&host});
    s.lose_admit = lose_admit, s.lose_host_pass = !lose_admit;
    a.door.Join(host.door.Code());
    Run({&host, &a}, 200, 100);
    CHECK(host.Count(Type::kAway) == 1 && host.Count(Type::kPass) >= 1 && a.Count(Type::kReady) == 1);
  }
  // Broken messages, and ones that aren't in their place: dropped, and the game goes on; after the fourth the line is made anew.
  {
    FakeServer s;
    Player host(s), a(s);
    host.door.Host();
    Run({&host});
    a.door.Join(host.door.Code());
    Run({&host, &a});
    const auto count = a.events.size();
    const size_t passes = a.Count(Type::kPass);
    s.Say(2, "{\"t\":\"msg\",\"from\":1}"), s.Say(2, "{\"t\":\"pass\",\"pass\":" + s.PassText() + "}"), s.Say(2, "{\"t\":\"knock\",\"member\":5}");
    s.Say(2, "{\"t\":\"something_new\"}");
    Run({&host, &a});
    CHECK(a.events.size() == count && a.door.Connected());
    s.Say(2, "nonsense");
    Run({&host, &a}, 30, 100);
    CHECK(a.Count(Type::kAway) == 1 && a.Count(Type::kBack) == 1 && a.Failed().empty() && a.Count(Type::kPass) == passes);
    CHECK(a.door.SendSignal(1, Message("m2", "m1")));
    // Bytes that are none, from another player: dropped, and never the line's fault.
    const size_t away = host.Count(Type::kAway);
    for (int i = 0; i < 30; ++i) s.Say(1, "{\"t\":\"msg\",\"from\":2,\"d\":\"A\"}");
    Run({&host, &a});
    CHECK(host.Count(Type::kAway) == away && host.door.Connected());
    // A guest who comes late: the host gets a new pass with them, unasked.
    s.host_pass_is_old = true;
    const size_t had = host.Count(Type::kPass);
    std::vector<std::unique_ptr<Player>> late;
    for (int i = 0; i < 5; ++i) {
      late.push_back(std::make_unique<Player>(s));
      s.host_pass_is_old = true;
      late.back()->door.Join(host.door.Code());
      Run({&host, &a, late.back().get()});
      CHECK(late.back()->Count(Type::kReady) == 1);
    }
    CHECK(host.Count(Type::kPass) == had + 5 && host.Count(Type::kAway) == away);
    // A member whose messages never open isn't listened to after 20 of them.
    for (int i = 0; i < 20; ++i) s.Say(1, "{\"t\":\"msg\",\"from\":2,\"d\":\"" + ToBase64(Bytes(80, 5)) + "\"}");
    Run({&host, &a});
    const size_t heard = host.Count(Type::kSignal);
    a.door.SendSignal(1, Message("m2", "m1"));
    Run({&host, &a});
    CHECK(host.Count(Type::kSignal) == heard && host.Failed().empty() && host.door.Connected());
  }
  // A host that never answers: the joiner says at most 7 words while it waits at the door (the server takes 8).
  {
    FakeServer s;
    Player host(s), a(s);
    host.door.Host();
    Run({&host});
    s.seen.clear();
    a.door.Join(host.door.Code());
    Run({&a}, 60, 1000);
    size_t words = 0;
    for (auto& t : s.seen) words += t.find("\"t\":\"msg\"") != std::string::npos;
    CHECK(words == 7);
  }
  // Somebody inside talks to us all the time: our own "ping" is sent all the same.
  {
    FakeServer s;
    Player host(s), a(s);
    host.door.Host();
    Run({&host});
    a.door.Join(host.door.Code());
    Run({&host, &a});
    const int before = s.pings;
    for (int i = 0; i < 30; ++i) a.door.SendSignal(1, Message("m2", "m1")), Run({&host}, 10, 1000);
    CHECK(s.pings - before >= 9);
  }

  // ---- what the start can fail with ----
  for (const char* w : {"limit", "down", "slow_down", "too_old", "other_version", "full"}) {
    FakeServer s;
    s.refuse = w, s.retry = 7;
    Player host(s);
    host.door.Host();
    Run({&host});
    CHECK(host.Failed() == w && s.connects == 1 && host.Last(Type::kFailed)->retry_s == 7);   // (told at once, never tried again by itself)
    if (std::string(w) == "limit") CHECK(host.Last(Type::kFailed)->until == 1800000000);
    if (std::string(w) == "other_version") CHECK(host.Last(Type::kFailed)->host_protocol == 30);
  }
  {
    FakeServer s;
    s.answers = false;
    Player host(s);
    host.door.Host();
    Run({&host}, 20, 1000);
    CHECK(host.Failed() == word::kUnreachable);
  }
  // Rubbish from the server: no crash, no room.
  for (const char* text : {"", "[]", "{", "{\"t\":\"opened\"}", "{\"t\":\"opened\",\"room\":\"../../\",\"member\":1,\"resume\":\"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\"}",
                           "{\"t\":\"opened\",\"room\":\"K7QM4X\",\"member\":7,\"resume\":\"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\"}", "{\"t\":\"closed\",\"why\":\"<b>\"}"}) {
    struct One final : Socket {
      std::string text;
      void Send(const std::string&) override {}
      void Poll(std::vector<SocketEvent>* e) override { if (text != "-") e->push_back({SocketEvent::Type::kText, text}), text = "-"; }
    };
    Door d([&](const SocketRequest&) { auto o = std::make_unique<One>(); o->text = text; return o; }, "https://x", 31);
    d.Host();
    std::vector<DoorEvent> e;
    for (int i = 0; i < 5; ++i) d.Poll(g_now += 10, &e);
    CHECK(e.size() == 1 && e[0].type == Type::kFailed && e[0].word == word::kDown && d.Code().empty());
  }

  std::printf("test_room: %d failed\n", g_failures);
  return g_failures ? 1 : 0;
}
