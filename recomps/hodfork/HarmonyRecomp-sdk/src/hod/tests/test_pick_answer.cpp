// openhod: a character this PC hasn't got (chars/notinstalled.h: a stand-in), and the host's answer to one nobody can name (bug
// B-fork-guest-pick-no-answer), the side that decides and
// sends it: src/online/game/idsync_game.cpp, with the real id tables (idsync.cpp). The member map, the mesh, the side
// channel and the game's send are the test's. What the guest's game makes of the answer: test_chapters.cpp TestPickAnswer
// and test_char_select.cpp TestGuestPick.
#include <cstdio>
#include <chrono>
#include <cstring>
#include <functional>
#include <memory>
#include <mutex>
#include <set>
#include <string>
#include <thread>
#include <vector>

#include "../../online/game/idsync.h"
#include "../../online/game/idsync_chars.h"
#include "../../online/game/idsync_game.h"
#include "../../online/game/members.h"
#include "../../online/game/side.h"
#include "../../online/game/vnet.h"
#include "../chars/chars_game.h"
#include "../chars/notinstalled.h"
#include "../net/char_tail.h"
#include "../net/loadout_wire.h"
#include "../net/pick_answer.h"

namespace idn = online::game::idsync;
namespace mb = online::game::members;
namespace pa = hod::net::pickanswer;
namespace ct = hod::net::chartail;

static int g_fails = 0;
#define EXPECT(c)                                              \
  do {                                                         \
    if (!(c)) {                                                \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #c); \
      ++g_fails;                                               \
    }                                                          \
  } while (0)

using Bytes = std::vector<uint8_t>;
constexpr uint32_t kMe = 0x0A000001, kGuest = 0x0A000002;
constexpr uint8_t kMyId = 3, kGuestId = 9;
constexpr uint32_t kForeignItem = 0x4000123;  // an item of the guest's mod
constexpr uint32_t kOther = 0x130;  // a character of the guest's that isn't here, with a UUID
constexpr uint32_t kLacking = 0x120, kInstalled = 0x121, kHere = 0x345;  // the guest's numbers; kInstalled's number here

struct Sent {
  uint32_t type, member;
  Bytes data;
};
static std::vector<Sent> g_sent;            // by the game's send
static bool g_can_send = true;
static std::vector<std::string> g_notices;  // on this PC's screen
static bool g_host_known = true, g_refresh_finds = true, g_i_host = true;
static int g_refreshes = 0;
static online::side::KindHandler g_on_part;

namespace online::game::idsync::test {
void LogSink(const std::string&) {}
uint8_t* Memory() { return nullptr; }
bool GameSend(uint32_t type, const uint8_t* data, uint32_t len, uint32_t member) {
  if (!g_can_send) return false;
  g_sent.push_back({type, member, Bytes(data, data + len)});
  return true;
}
}  // namespace online::game::idsync::test
namespace online::game::members {
bool Host(Member* out) {
  if (!g_host_known) return false;
  out->host = true, out->local = g_i_host;
  out->id = g_i_host ? kMyId : 5, out->vaddr = g_i_host ? kMe : 0x0A000003;
  return true;
}
bool Refresh() {
  ++g_refreshes;
  return g_host_known = g_refresh_finds;
}
bool ById(uint8_t, Member*) { return false; }
}  // namespace online::game::members
namespace hod::ids {
std::string NameOf(Kind, const Uuid&) { return {}; }
}  // namespace hod::ids
namespace hod::chars {
ToOthers ForOthers(const Uuid&) { return {}; }
}  // namespace hod::chars
namespace online::side {
void SetKindHandler(uint8_t, KindHandler fn) { g_on_part = std::move(fn); }
std::function<void(uint32_t)> g_on_kind;  // (who to)
bool SendKind(uint8_t, uint32_t dst, const void*, size_t, Lane) {
  if (g_on_kind) g_on_kind(dst);
  return true;
}
}  // namespace online::side
namespace online::vnet {
std::vector<mesh::Member> Members() { return {}; }
uint32_t SelfAddress() { return kMe; }
void PostNotice(const std::string& text) { g_notices.push_back(text); }
}  // namespace online::vnet

static idn::Uuid U(uint32_t n) {
  idn::Uuid u{};
  u[0] = 0xC4, u[14] = uint8_t(n >> 8), u[15] = uint8_t(n);
  return u;
}
static Bytes Pick(uint32_t id) {  // sub-op 2: the character as a u32 at +2, the picked look after its 10 bytes
  Bytes m(ct::kPickStock, 0);
  m.resize(ct::kPickBytes, 0x77);
  m[1] = 2;
  ct::Write(m.data() + 2, id);
  return m;
}
static Bytes Tailed(uint8_t op, uint32_t id) {  // sub-ops 0, 1 and 4: its low byte at +2, the whole of it in the tail
  Bytes m((op ? 13 : 14) + ct::kTailBytes, 0);
  m[1] = op;
  m[2] = uint8_t(id);
  ct::Write(m.data() + m.size() - ct::kLookBytes - ct::kBytes, id);
  return m;
}
static void Clear() { g_sent.clear(), g_notices.clear(); }
static bool Dispatch(Bytes m) { return idn::OnDispatch(kGuestId, kGuest, 5, m.data(), uint32_t(m.size()), 0); }
static bool Arrive(const Bytes& m) { return idn::OnArrive(kGuestId, 5, m.data(), uint32_t(m.size()), 0); }
static bool Marked() { return idn::UnplayableIn({kGuest}, kGuest, nullptr); }
// The one message sent: the answer `result`, to the guest that asked and nobody else.
static bool Answered(uint8_t result) {
  return g_sent.size() == 1 && g_sent[0].type == 5 && g_sent[0].member == kGuestId && g_sent[0].data == Bytes{0, 3, 0, result};
}
static bool Says(const char* text) { return g_notices.size() == 1 && g_notices[0].find(text) != std::string::npos; }

// Two threads send our tables at once: the parts of one never come between the parts of the other.
static void TestOneTableAtATime() {
  idn::Disarm();
  idn::Arm(true);
  std::vector<uint32_t> to;
  std::mutex mu;
  std::thread other;
  online::side::g_on_kind = [&](uint32_t dst) {
    bool first;
    {
      std::lock_guard<std::mutex> lock(mu);
      first = to.empty();
      to.push_back(dst);
    }
    if (!first) return;
    other = std::thread([] { idn::SendTablesTo(2); });
    std::this_thread::sleep_for(std::chrono::milliseconds(100));
  };
  idn::SendTablesTo(1);
  other.join();
  online::side::g_on_kind = nullptr;
  EXPECT((to == std::vector<uint32_t>{1, 1, 2, 2}));
}

static void Session() {  // a new session: no notice given yet, the guest's characters known
  idn::Disarm();
  idn::Arm(true);
  for (const auto& w : idn::EncodeTable(idn::Content::kCharacter, {{kInstalled, U(2)}, {kOther, U(3), "Hero", 7, "Hero Mod"}, {kOther + 1, U(4), "Plain"}}))
    g_on_part(kGuest, w.data(), w.size());
  g_can_send = g_host_known = g_refresh_finds = g_i_host = true;
  Clear();
}

int main() {
  TestOneTableAtATime();
  idn::SetResolver(idn::Content::kCharacter, [](const idn::Uuid& u, uint32_t* out) {
    const bool official = u == idn::ToUuid(hod::ids::OfficialUuid(hod::ids::Kind::Character, 1));
    if (!official && u != U(2)) return false;
    *out = official ? 1 : kHere;
    return true;
  });

  // A character of the guest's that isn't installed here, with a UUID: the game gets the message with a number of its own, on
  // the host and on a guest alike; one notice, with the mod's name when it is known; nobody is refused or marked
  namespace ni = hod::chars::notinstalled;
  const auto number = [](const Bytes& m, size_t at) { return ct::Read(m.data() + at); };
  for (bool host : {true, false}) {
    Session();
    g_i_host = host;
    Bytes m = Pick(kOther);
    EXPECT(!idn::OnDispatch(kGuestId, kGuest, 5, m.data(), uint32_t(m.size()), 0));
    const uint32_t mine = number(m, 2);
    hod::ids::Uuid u;
    EXPECT(ni::UuidOf(mine, &u) && idn::ToUuid(u) == U(3) && g_notices.empty() && !idn::ShowsStandIn(kGuest));
    for (uint8_t op : {4, 0, 1, 0}) {
      m = Tailed(op, kOther);
      EXPECT(!idn::OnDispatch(kGuestId, kGuest, 5, m.data(), uint32_t(m.size()), 0));
      EXPECT(number(m, m.size() - ct::kLookBytes - ct::kBytes) == mine && m[2] == hod::chars::kNarrowId);
      EXPECT(idn::ShowsStandIn(kGuest) && !Marked());
    }
    EXPECT(g_sent.empty() && Says("\"Hero\"") && Says("Hero Mod") && Says("Axe Armor"));
    // its items that aren't here are left out without a word
    namespace lo = hod::net::loadout;
    Bytes load(lo::SizeFor(lo::kStockSlots), 0);
    load[0] = lo::kFormat, load[3] = lo::kStockSlots;
    for (uint32_t i = 0; i < lo::kStockSlots; ++i) {
      load[lo::IdOffset(load.data(), i) - 1] = uint8_t(i);
      ct::Write(load.data() + lo::IdOffset(load.data(), i), kForeignItem);
    }
    {
      for (const auto& w : idn::EncodeTable(idn::Content::kItem, {{kForeignItem, U(50)}})) g_on_part(kGuest, w.data(), w.size());
    }
    EXPECT(!idn::OnDispatch(kGuestId, kGuest, 2, load.data(), uint32_t(load.size()), 0) && g_notices.size() == 1);
    EXPECT(lo::IdAt(load.data(), 0) == idn::kBareKnuckles && lo::IdAt(load.data(), 2) == 0);
    // another one, whose mod isn't said
    m = Tailed(0, kOther + 1);
    EXPECT(!idn::OnDispatch(kGuestId, kGuest, 5, m.data(), uint32_t(m.size()), 0));
    EXPECT(number(m, m.size() - ct::kLookBytes - ct::kBytes) != mine && g_notices.size() == 2 && g_notices[1].find("Plain") != std::string::npos &&
           g_notices[1].find("mod") == std::string::npos);
    // back to one that is here; or gone from the room
    EXPECT(!Dispatch(Tailed(0, kInstalled)) && !idn::ShowsStandIn(kGuest));
    EXPECT(!Dispatch(Tailed(0, kOther)) && idn::ShowsStandIn(kGuest) && g_notices.size() == 2);
    idn::LeftRoom(kGuest);
    EXPECT(!idn::ShowsStandIn(kGuest));
  }

  // A DLC character this PC hasn't got (the resolver knows Soma alone of the game's own): a number of its own like a mod's, never
  // his official one, and the notice names him and no mod. Ours, which the guest hasn't got, is told to us
  for (bool host : {true, false}) {
    Session();
    g_i_host = host;
    Bytes m = Pick(10);
    hod::ids::Uuid u;
    EXPECT(!idn::OnDispatch(kGuestId, kGuest, 5, m.data(), uint32_t(m.size()), 0) && ni::UuidOf(number(m, 2), &u) &&
           u == hod::ids::OfficialUuid(hod::ids::Kind::Character, 10) && g_sent.empty());
    EXPECT(!Dispatch(Tailed(0, 10)) && !Dispatch(Tailed(1, 10)) && idn::ShowsStandIn(kGuest) && !Marked() && Says("Simon Belmont") &&
           g_notices[0].find("DLC character") != std::string::npos && Says("Axe Armor"));
    EXPECT(!Dispatch(Tailed(0, 1)) && !idn::ShowsStandIn(kGuest) && g_notices.size() == 1);
  }

  // Our own, a DLC character: nothing is said while the guest's game starts (its list has no Soma yet), one notice once its whole
  // list lacks him, none when it has him
  const auto say = [](std::vector<idn::Entry> list) {
    for (const auto& w : idn::EncodeTable(idn::Content::kCharacter, list)) g_on_part(kGuest, w.data(), w.size());
  };
  const auto of = [](uint32_t id) { return idn::Entry{id, idn::ToUuid(hod::ids::OfficialUuid(hod::ids::Kind::Character, id))}; };
  for (bool has : {false, true}) {
    Session();
    const Bytes mine = Tailed(0, 10);
    idn::OnSend(5, mine.data(), uint32_t(mine.size()));
    say({});
    EXPECT(g_notices.empty() && !idn::LacksOurCharacter(kGuest));
    say(has ? std::vector{of(1), of(10)} : std::vector{of(1), of(4)});
    EXPECT(has ? g_notices.empty() : Says("Simon Belmont") && Says("sees Axe Armor"));
    EXPECT(idn::LacksOurCharacter(kGuest) == !has);
    say(has ? std::vector{of(1), of(10)} : std::vector{of(1), of(4)});
    EXPECT(g_notices.size() == (has ? 0u : 1u));
  }

  // A mod's item we wore in the last stage, and a guest that comes without the mod. Nothing is said of it while its game starts, nor
  // when it lacks our character (it was told so), nor once we have changed to another character; else once
  // (B-fork-item-notice-after-other-character).
  {
    constexpr uint32_t kOurItem = 0x10000 + (9u << 20);
    auto t = std::make_shared<hod::ids::Table>();
    EXPECT(t->Insert(hod::ids::Kind::Item, kOurItem, idn::FromUuid(U(60)), false, false, "test"));
    hod::ids::Publish(t);
    namespace lo = hod::net::loadout;
    Bytes worn(lo::SizeFor(lo::kStockSlots), 0);
    worn[0] = lo::kFormat, worn[3] = lo::kStockSlots;
    for (uint32_t i = 0; i < lo::kStockSlots; ++i) worn[lo::IdOffset(worn.data(), i) - 1] = uint8_t(i);
    ct::Write(worn.data() + lo::IdOffset(worn.data(), 0), kOurItem);
    const auto play = [](uint8_t op, uint32_t id) {
      const Bytes m = Tailed(op, id);
      idn::OnSend(5, m.data(), uint32_t(m.size()));
    };
    const auto items = [](std::vector<idn::Entry> list) {
      for (const auto& w : idn::EncodeTable(idn::Content::kItem, list)) g_on_part(kGuest, w.data(), w.size());
    };
    enum { kHasCharacter, kLacksCharacter, kWeChanged, kSaidAgain, kHasItem };
    for (int how : {kHasCharacter, kLacksCharacter, kWeChanged, kSaidAgain, kHasItem}) {
      Session();
      play(0, 10);
      idn::OnSend(2, worn.data(), uint32_t(worn.size()));
      if (how == kWeChanged) play(0, 1);
      if (how == kSaidAgain) play(1, 10), play(0, 10);
      const std::vector<idn::Entry> has = how == kHasItem ? std::vector{idn::Entry{kForeignItem, U(60)}} : std::vector<idn::Entry>{};
      say({}), items(has);
      EXPECT(g_notices.empty());
      for (int twice = 0; twice < 2; ++twice) {
        say(how == kLacksCharacter ? std::vector{of(1)} : std::vector{of(1), of(10)}), items(has);
        if (how == kWeChanged || how == kHasItem) EXPECT(g_notices.empty());
        else if (how == kLacksCharacter) EXPECT(Says("Simon Belmont"));
        else EXPECT(g_notices.size() == 1 && g_notices[0].find("Simon Belmont") == std::string::npos);
      }
    }
    hod::ids::Publish(std::make_shared<hod::ids::Table>());
  }

  // One with no UUID (kLacking), from here on. This PC is the host. A pick: answered each time the guest asks, told on this screen once; the guest isn't marked.
  Session();
  EXPECT(Dispatch(Pick(kLacking)) && Answered(pa::kNoCharacter) && Says("picked a character that isn't installed"));
  g_sent.clear();
  EXPECT(Dispatch(Pick(kLacking)) && Answered(pa::kNoCharacter) && g_notices.size() == 1);
  EXPECT(!Marked());
  // ... a join
  Session();
  EXPECT(Dispatch(Tailed(4, kLacking)) && Answered(pa::kJoinNoCharacter) && Says("wants to join with a character"));
  EXPECT(!Marked());
  // ... a number that is nobody's
  Session();
  EXPECT(Dispatch(Pick(0x777)) && Answered(pa::kNoCharacter));
  // ... a character that is here: the game's handler gets it, with this PC's number, and answers it itself
  Session();
  Bytes pick = Pick(kInstalled);
  EXPECT(!idn::OnDispatch(kGuestId, kGuest, 5, pick.data(), uint32_t(pick.size()), 0) && ct::Read(pick.data() + 2) == kHere);
  EXPECT(ct::LookOffset(5, pick.data(), uint32_t(pick.size())) == 10 && pick[10] == 0x77 && pick[25] == 0x77);
  EXPECT(!Dispatch(Tailed(4, kInstalled)) && !Dispatch(Pick(1)) && g_sent.empty() && g_notices.empty());
  // ... what a seated member plays is no question: no answer, the member marked until it leaves the room
  for (uint8_t op : {0, 1}) {
    Session();
    EXPECT(Dispatch(Tailed(op, kLacking)) && g_sent.empty() && Says("plays a character that isn't installed") && Marked());
    idn::LeftRoom(kGuest);
    EXPECT(!Marked());
  }

  // Not the host: a pick is another PC's to answer, and is dropped without a word
  Session();
  g_i_host = false;
  EXPECT(Dispatch(Pick(kLacking)) && g_sent.empty() && g_notices.empty() && !Marked());

  // The member map doesn't know the host yet: read again first; when that fails, the guest's next question is answered
  Session();
  g_host_known = false, g_refreshes = 0;
  EXPECT(Dispatch(Pick(kLacking)) && g_refreshes == 1 && Answered(pa::kNoCharacter));
  Session();
  g_host_known = g_refresh_finds = false;
  EXPECT(Dispatch(Pick(kLacking)) && g_sent.empty() && g_notices.empty());
  g_refresh_finds = true;
  EXPECT(Dispatch(Pick(kLacking)) && Answered(pa::kNoCharacter) && g_notices.size() == 1);
  // ... the same when the answer can't go out
  Session();
  g_can_send = false;
  EXPECT(Dispatch(Pick(kLacking)) && g_notices.empty());
  g_can_send = true;
  EXPECT(Dispatch(Pick(kLacking)) && Answered(pa::kNoCharacter) && g_notices.size() == 1);

  // Ids not synced (OnArrive): a mod character's number means nothing here, and is answered all the same
  EXPECT(!Arrive(Pick(kLacking)));  // (synced: OnDispatch's to judge)
  idn::Disarm();
  Clear();
  EXPECT(Arrive(Pick(kLacking)) && Answered(pa::kNoCharacter));
  g_sent.clear();
  EXPECT(Arrive(Tailed(4, kLacking)) && Answered(pa::kJoinNoCharacter));
  g_sent.clear();
  EXPECT(Arrive(Tailed(0, kLacking)) && !Arrive(Pick(4)) && !Arrive(Tailed(4, 4)) && g_sent.empty());
  g_i_host = false;
  EXPECT(Arrive(Pick(kLacking)) && g_sent.empty());

  if (g_fails) {
    std::printf("test_pick_answer: %d failed\n", g_fails);
    return 1;
  }
  std::printf("test_pick_answer: OK\n");
  return 0;
}
