// OpenHoD online: a player whose game ended without a goodbye and who joins again while the old links still look alive
// (B-fork-quick-relaunch-no-tables). This PC runs the real chapter and mod table senders (chsync_game.cpp, modsync_game.cpp) and
// the real side channel over vnet, with a fake link; the other PCs are raw meshes. The new game must get every table that is sent
// once per member, from the host and from the other guests, whichever way the link between two guests was dialled, and in
// whatever order the host's word and the new game's own messages come (fake_link.h holds one way back). Run by
// src/online/tests/run_tests.cmd.
#include <cstdio>
#include <functional>
#include <map>
#include <memory>
#include <string>
#include <vector>

#include "../game/chsync_game.cpp"
#include "../game/modsync_game.cpp"
#include "../game/unlocks.cpp"
#include "fake_link.h"

using namespace online;
using online_test::FakeLink;
using online_test::FakeNet;

static int g_failures = 0;
static int g_left_game = 0;
static std::string g_case;
#define CHECK(cond)                                                                        \
  do {                                                                                     \
    if (!(cond)) {                                                                         \
      std::printf("FAIL %s:%d (%s): %s\n", __FILE__, __LINE__, g_case.c_str(), #cond);      \
      ++g_failures;                                                                        \
    }                                                                                      \
  } while (0)

// ---- what the two files need from the game's side ----
namespace hod::bus {
Owner* RegisterOwner(const std::string&) { return nullptr; }
bool Subscribe(HookId, Owner*, int, Handler, void*, Gate) { return true; }
bool Unsubscribe(Owner*) { return true; }
}  // namespace hod::bus
namespace online::game {
void LeaveOnlineGame(const std::string&, const std::string&) { ++g_left_game; }
namespace seedwait {
bool TestDrops(uint32_t) { return false; }
bool LeaveRoom(bool) { return false; }
}  // namespace seedwait
namespace countsync {
bool OnDispatch(uint8_t, uint32_t) { return false; }
}  // namespace countsync
namespace members {
bool Refresh() { return false; }
}  // namespace members
namespace modmsg {
std::map<uint32_t, int> g_forgot;
void Forget(uint32_t vaddr) { ++g_forgot[vaddr]; }
}  // namespace modmsg
namespace enemywords {
std::map<uint32_t, int> g_forgot;
void Forget(uint32_t vaddr) { ++g_forgot[vaddr]; }
}  // namespace enemywords
}  // namespace online::game
// (hod/survivalarena.cpp: the room's mode and what Survival can play here)
namespace hod::survivalarena {
bool g_survival = false;
uint32_t g_level = 0;
std::set<uint32_t> g_plays;
bool InRoom(uint8_t*, uint32_t* number) {
  if (number) *number = g_level;
  return g_survival;
}
bool PlaysChapter(uint8_t*, uint32_t number) { return g_plays.count(number) != 0; }
}  // namespace hod::survivalarena
namespace online::game {
// idsync_game.cpp keeps no list of its own of who has its tables: chsync's hook asks for them. Here they are one message.
namespace idsync {
std::map<uint32_t, int> g_forgot, g_left;
std::set<uint32_t> g_here;  // whose message came
bool TablesHere(uint32_t vaddr) { return g_here.count(vaddr) > 0; }
void SendTablesTo(uint32_t vaddr) { side::SendKind(kKind, vaddr, "ids", 3, side::Lane::kReliable); }
void Forget(uint32_t vaddr) { ++g_forgot[vaddr], g_here.erase(vaddr); }
void LeftRoom(uint32_t vaddr) { ++g_left[vaddr]; }
bool UnplayableIn(const std::set<uint32_t>&, uint32_t, uint32_t*) { return false; }
bool ShowsStandIn(uint32_t) { return false; }
bool LacksOurCharacter(uint32_t) { return false; }
bool Carries(uint32_t, const uint8_t*, uint32_t) { return false; }
std::function<void(uint32_t vaddr, uint8_t* data)> g_on_dispatch;  // what it does to a message (below: HeldAsItCame)
bool OnDispatch(uint8_t, uint32_t vaddr, uint32_t, uint8_t* data, uint32_t, uint32_t) {
  if (g_on_dispatch) g_on_dispatch(vaddr, data);
  return false;
}
void OnSend(uint32_t, const uint8_t*, uint32_t) {}
}  // namespace idsync
// palsync_game.cpp sends our worn custom palette again when a member asks for all; here it only counts.
namespace palsync {
std::map<uint32_t, int> g_asked;  // member -> times chsync passed its ask on
void AskedAll(uint32_t vaddr) { ++g_asked[vaddr]; }
}  // namespace palsync
}  // namespace online::game

// What the installed levels are called (ids_game.cpp reads it from the packages).
namespace hod::ids {
std::map<Uuid, std::string> g_names;
std::string NameOf(Kind, const Uuid& u) { return g_names.count(u) ? g_names[u] : std::string(); }
}  // namespace hod::ids

// What each member has open (hod/ports/chapter_unlocks.cpp, tested by test_chapters): here it is only kept.
namespace hod::chapters::online {
std::map<uint8_t, Unlock> g_members;
uint64_t (*g_state)(const Unlock&) = nullptr;  // what the game's sender asks before a member message
void SetStateUnlocks(uint64_t (*state)(const Unlock&)) { g_state = state; }
uint32_t MaskedLength(uint32_t type, const uint8_t* data, uint32_t) { return type == 5 && data[1] == 0 ? 14 : 0; }
bool PutStockMask(uint32_t, uint8_t*, uint32_t, const Unlock&) { return true; }
void SetMember(uint8_t id, const Unlock& u) { g_members[id] = u; }
void ForgetMember(uint8_t id) { g_members.erase(id); }
void ClearMembers() { g_members.clear(); }
}  // namespace hod::chapters::online

namespace {

const mesh::Admission kAdm{"2.04", "all", "0.1", "none"};
constexpr uint8_t kCaps = 1;  // side.cpp's kind of a capability list
// Every kind of message a member is sent once, when it appears
const std::map<uint8_t, const char*> kOnce = {{kCaps, "capabilities"},
                                              {game::chsync::kKind, "chapter table"},
                                              {game::idsync::kKind, "character and item tables"},
                                              {game::modsync::kKind, "mod table"}};

uint64_t g_t = 1000;

// Another PC's game: one process
struct Pc {
  FakeLink link;
  mesh::Mesh mesh;
  std::map<uint32_t, std::map<uint8_t, int>> got;  // sender -> side channel kind -> messages
  uint8_t chapter = 0;              // not 0: it sends a table with this one to each member once, as chsync_game.cpp does
  bool answers = true;              // and again to a member that asks for all
  std::map<uint32_t, uint32_t> told;
  std::map<uint32_t, int> asked;    // sender -> times it asked for all
  Pc(FakeNet* net, const std::string& addr)
      : link(net, addr),
        mesh(mesh::Callbacks{nullptr,
                             [this](uint32_t from, const uint8_t* d, size_t n) {
                               if (n < 2 || d[0] != vnet::kChannelNetsync) return;
                               ++got[from][d[1]];
                               if (n < 3 || d[1] != kCaps || d[2] != 2) return;
                               ++asked[from];
                               if (chapter && answers) SendTable(from, chapter);
                             },
                             [this] { OnRoster(); }, nullptr, nullptr}) {}
  void OnRoster() {
    if (!chapter) return;
    for (const auto& m : mesh.Members()) {
      if (!m.online || m.vaddr == mesh.SelfAddress()) told.erase(m.vaddr);
      else if (auto t = told.find(m.vaddr); t == told.end() || t->second != m.joins)
        if (SendTable(m.vaddr, chapter)) told[m.vaddr] = m.joins;
    }
  }
  bool SendMods(uint32_t to) {
    game::modsync::Mod m;
    m.tag = 0x8001, m.uuid[0] = 9, m.id = "a-mod";
    bool ok = true;
    for (auto wire : game::modsync::EncodeTable({m})) {
      wire.insert(wire.begin(), {vnet::kChannelNetsync, game::modsync::kKind});
      ok = mesh.SendApp(to, wire.data(), wire.size()) && ok;
    }
    return ok;
  }
  bool SendIds(uint32_t to) {
    const uint8_t wire[] = {vnet::kChannelNetsync, game::idsync::kKind, 0};
    return mesh.SendApp(to, wire, sizeof(wire));
  }
  // All its tables, in chsync_game.cpp's order
  bool SendTable(uint32_t to, uint8_t n) { return SendMods(to) && SendIds(to) && SendChapters(to, n); }
  bool SendChapters(uint32_t to, uint8_t n) {
    game::chsync::Uuid u{};
    u[0] = n;
    auto wire = game::chsync::EncodeTable({{n, u}}, game::chsync::VersionOf(1, n));
    wire.insert(wire.begin(), {vnet::kChannelNetsync, game::chsync::kKind});
    return mesh.SendApp(to, wire.data(), wire.size());
  }
};

using Pcs = std::vector<Pc*>;

mesh::Config Cfg(uint64_t id, const char* name, const std::string& reach) {
  mesh::Config c;
  c.self_id = (0xFEull << 56) | id;
  c.name = name;
  c.admission = kAdm;
  c.listen_port = reach.empty() ? 0 : 1;
  c.reachable = !reach.empty();
  c.advertised_host = reach;
  return c;
}

void Run(std::vector<Pc*> pcs, int rounds) {
  for (int i = 0; i < rounds; ++i, ++g_t) {
    for (Pc* p : pcs) p->mesh.Pump(g_t);
    vnet::PumpOnce(g_t);
    hod::bus::HookCall frame{};
    if (game::chsync::HeldGate(frame, nullptr)) game::chsync::OnFrameEnd(frame, nullptr);
  }
}

// What waits on the way from one PC to another arrives, one message per pump.
void ReleaseAll(FakeNet* net, const std::string& from, const std::string& to, Pcs pcs) {
  net->slow.erase({from, to});
  while (net->Release(from, to)) Run(pcs, 1);
}

bool HasTable(uint32_t vaddr, uint8_t chapter) {
  game::chsync::Uuid u{};
  u[0] = chapter;
  return game::chsync::S().tables.Contains(vaddr, u);
}
bool Linked(uint32_t vaddr) {
  for (const auto& m : vnet::Members())
    if (m.vaddr == vaddr) return m.direct;
  return false;
}
bool Online(uint32_t vaddr) {
  for (const auto& m : vnet::Members())
    if (m.vaddr == vaddr) return m.online;
  return false;
}

void ArmAll() {
  side::SetCapabilities({{"side", 1}});
  side::Enable();
  game::idsync::g_here.clear();
  side::SetKindHandler(game::idsync::kKind, [](uint32_t from, const uint8_t*, size_t) { game::idsync::g_here.insert(from); });
  game::modsync::Arm(true);
  game::chsync::S().now_ms = [] { return g_t; };
  game::chsync::Arm(true);
}

void StopAll() {
  game::chsync::Disarm();
  game::modsync::Disarm();
  side::Disable();
  vnet::Stop();
}

void CheckGot(Pc& pc, const char* when) {
  const uint32_t self = vnet::SelfAddress();
  for (const auto& [kind, name] : kOnce)
    if (pc.got[self][kind] < 1) {
      std::printf("FAIL (%s): %s: no %s\n", g_case.c_str(), when, name);
      ++g_failures;
    }
}

// The host's side of B-fork-stage-version-room-moves: what it sends of a level names the member whose files are another
// version (once, for the room's state and the start), never one whose files are the same or not known.
void ToldWhoDiffers(uint32_t guest) {
  constexpr uint32_t kBuf = 0x1000;
  namespace ch = game::chsync;
  ch::Uuid level{};
  level[0] = 0x40, level[15] = 1;
  hod::ids::Uuid id;
  std::memcpy(id.b, level.data(), 16);
  auto table = std::make_shared<hod::ids::Table>();
  CHECK(table->Insert(hod::ids::Kind::Chapter, 40, id, false, false, "test"));
  const auto before = hod::ids::Current();
  hod::ids::Publish(table);
  auto& s = ch::S();
  s.fingerprints = {{level, 0x1111}};
  uint8_t* data = g_stub_memory.GetView().TranslateVirtual<uint8_t*>(kBuf);
  const auto send = [&](uint64_t theirs, bool has = true) {
    s.tables.Set(guest, has ? std::vector<ch::Entry>{{50, level, theirs}} : std::vector<ch::Entry>{});
    const size_t at = s.noticed.size();
    std::fill(data, data + 14 + hod::net::chartail::kTailBytes, uint8_t(0));
    data[13] = 40;
    ch::OnSend(5, kBuf, 14 + hod::net::chartail::kTailBytes);
    data[13] = 0, data[4] = 40;
    ch::OnSend(4, kBuf, hod::net::chartail::kStartBytes);
    return s.noticed.size() - at;
  };
  const auto said = [&](const char* what) {
    int n = 0;
    for (const auto& k : s.noticed) n += k.ends_with(what);
    return n;
  };
  CHECK(send(0x1111) == 0 && send(0) == 0 && said("/differs") == 0);
  CHECK(send(0x9999) == 1 && said("/differs") == 1);
  CHECK(send(0x9999) == 0 && said("/lacks") == 0);
  CHECK(send(0, false) == 1 && said("/lacks") == 1);
  s.fingerprints.clear();
  s.noticed.clear();
  hod::ids::Publish(before);
}

// This PC hosts; a guest's game crashes and comes back, twice.
void Hosting() {
  g_case = "this PC hosts";
  FakeNet net;
  FakeLink own(&net, "h:1");
  vnet::Options o;
  o.mode = vnet::Mode::kIpHost;
  o.name = "Host";
  o.port = 1;
  o.advertise = "h";
  std::string err, addr, key;
  CHECK(vnet::Start(o, kAdm, &own, &err));
  CHECK(mesh::ParseJoinString(vnet::JoinString(), &addr, &key));
  ArmAll();
  std::vector<std::unique_ptr<Pc>> games;  // (the crashed ones keep their end open: nobody pumps them any more)
  for (int i = 0; i < 3; ++i) {
    games.push_back(std::make_unique<Pc>(&net, "b" + std::to_string(i) + ":1"));
    Pc& b = *games.back();
    CHECK(b.mesh.Join(&b.link, Cfg(2002, "B", ""), "h:1", key, &err));
    Run({&b}, 10);
    CHECK(b.mesh.state() == mesh::State::kInSession && vnet::Members().size() == 2);
    CheckGot(b, i ? "the game that came back" : "the first game");
    // Once each: the roster changes of one join don't send them again.
    for (const auto& [kind, name] : kOnce) CHECK(b.got[vnet::SelfAddress()][kind] == 1);
  }
  ToldWhoDiffers(games.back()->mesh.SelfAddress());
  StopAll();
}

// This PC is a guest beside another guest B, which crashes and comes back. b_first: B was in the game before this PC, so this PC
// dials B; else B dials this PC. direct: the two can reach each other.
void Guest(bool b_first, bool direct) {
  g_case = std::string("this PC is a guest, ") + (b_first ? "joined after B" : "joined before B") +
           (direct ? ", direct link" : ", through the host");
  FakeNet net;
  Pc host(&net, "h:1");
  std::string err;
  const std::string key = mesh::MakeJoinKey();
  CHECK(host.mesh.Host(&host.link, Cfg(1001, "Host", "h"), key, &err));
  FakeLink own(&net, "c:1");
  std::vector<std::unique_ptr<Pc>> games;
  auto join_b = [&](int i) -> Pc& {
    const std::string name = "b" + std::to_string(i);
    games.push_back(std::make_unique<Pc>(&net, name + ":1"));
    Pc& b = *games.back();
    CHECK(b.mesh.Join(&b.link, Cfg(2002, "B", direct ? name : ""), "h:1", key, &err));
    return b;
  };
  auto join_self = [&] {
    vnet::Options o;
    o.mode = vnet::Mode::kIpJoin;
    o.name = "C";
    o.port = 1;
    o.join = "h:1#" + key;
    o.advertise = direct ? "c" : "";
    CHECK(vnet::Start(o, kAdm, &own, &err));
    ArmAll();
  };
  if (b_first) {
    join_b(0);
    Run({&host, games[0].get()}, 10);
    join_self();
  } else {
    join_self();
    Run({&host}, 10);
    join_b(0);
  }
  Run({&host, games[0].get()}, 12);
  Pc* b = games[0].get();
  const uint32_t self = vnet::SelfAddress(), vb = b->mesh.SelfAddress();
  auto linked = [&] {
    for (const auto& m : vnet::Members())
      if (m.vaddr == vb) return m.direct;
    return false;
  };
  CHECK(self && vb && linked() == direct);
  CheckGot(*b, "the first game");
  b->SendTable(self, 33);
  Run({&host, b}, 4);
  game::chsync::Uuid u33{}, u44{};
  u33[0] = 33;
  CHECK(game::chsync::S().tables.Contains(vb, u33));
  for (int i = 1; i < 3; ++i) {
    Run({&host}, 3000);  // (B's game is gone: nobody pumps it, no link closed)
    b = &join_b(i);
    // It tells this PC about itself as soon as it is in, which may be before the host's word about it is here.
    bool sent = false;
    for (int r = 0; r < 14; ++r) {
      Run({&host, b}, 1);
      if (!sent && b->mesh.Members().size() == 3) b->SendTable(self, uint8_t(44 + i)), sent = true;
    }
    CHECK(sent && b->mesh.SelfAddress() == vb);
    CheckGot(*b, "the game that came back");
    u44[0] = uint8_t(44 + i);
    CHECK(game::chsync::S().tables.Contains(vb, u44));  // (its own table arrived and wasn't forgotten again)
    Run({&host, b}, 20);
    CHECK(linked() == direct);
    CHECK(game::chsync::S().tables.Contains(vb, u44));
    // The link between the two is the new game's: what this PC sends arrives
    const int before = b->got[self][game::chsync::kKind];
    CHECK(side::SendKind(game::chsync::kKind, vb, "x", 1, side::Lane::kReliable));
    Run({&host, b}, 4);
    CHECK(b->got[self][game::chsync::kKind] == before + 1);
  }
  StopAll();
}

// This PC is a guest, C; the host's word about B comes late ("the slow way"). Every case starts with the three PCs' setup here.
struct Three {
  FakeNet net;
  Pc host{&net, "h:1"};
  FakeLink own{&net, "c:1"};
  std::vector<std::unique_ptr<Pc>> games;
  std::string err, key = mesh::MakeJoinKey();
  uint32_t vb = 0, self = 0;
  Three() {
    host.chapter = 1;
    CHECK(host.mesh.Host(&host.link, Cfg(1001, "Host", "h"), key, &err));
  }
  ~Three() { StopAll(); }
  Pc& JoinB(uint8_t chapter) {
    games.push_back(std::make_unique<Pc>(&net, "b:1"));
    Pc& b = *games.back();
    b.chapter = chapter;
    CHECK(b.mesh.Join(&b.link, Cfg(2002, "B", "b"), "h:1", key, &err));
    return b;
  }
  void JoinSelf() {
    vnet::Options o;
    o.mode = vnet::Mode::kIpJoin;
    o.name = "C";
    o.port = 1;
    o.join = "h:1#" + key;
    o.advertise = "c";
    CHECK(vnet::Start(o, kAdm, &own, &err));
    ArmAll();
  }
};

// B's game crashed, the host hasn't noticed, and this PC joins and dials it. The host times B out; B is back, the dial reaches
// the new game, and B sends its table on the direct link before this PC hears from the host that B went and came.
void TableAheadOfTheRoster() {
  g_case = "B's table comes before the host says B is back";
  Three t;
  Pc& b0 = t.JoinB(50);
  Run({&t.host, &b0}, 10);
  t.vb = b0.mesh.SelfAddress();
  t.net.silent.insert("b:1");
  t.JoinSelf();
  Run({&t.host}, 20);
  t.self = vnet::SelfAddress();
  CHECK(Online(t.vb) && !Linked(t.vb) && !game::chsync::S().tables.Has(t.vb));
  t.net.slow.insert({"h:1", "c:1"});
  t.net.TimeOut("h:1", "b:1");
  Run({&t.host}, 3);
  Pc& b = t.JoinB(60);
  t.net.Answer("b:1");  // (while it is still joining: so its table goes on this link, not through the host)
  Run({&t.host, &b}, 8);
  CHECK(Linked(t.vb) && HasTable(t.vb, 60));
  ReleaseAll(&t.net, "h:1", "c:1", {&t.host, &b});
  CHECK(Online(t.vb) && Linked(t.vb));  // (the new game's own link stays)
  CHECK(!HasTable(t.vb, 60));           // (forgotten while B was away in the roster: what this case is about)
  Run({&t.host, &b}, 1100);
  CHECK(HasTable(t.vb, 60));
  CheckGot(b, "the game that came back");
  CHECK(b.asked[t.self] == 1);
  Run({&t.host, &b}, 30000);
  CHECK(b.asked[t.self] == 1 && Linked(t.vb));
}

// B is back and sends its table on a direct link that this PC gives up at that moment: B has told this PC, which got nothing.
void TableOnALinkGivenUp() {
  g_case = "B's table goes down with the link";
  Three t;
  Pc& b0 = t.JoinB(50);
  Run({&t.host, &b0}, 10);
  t.vb = b0.mesh.SelfAddress();
  t.net.silent.insert("b:1");
  t.JoinSelf();
  Run({&t.host}, 2900);  // (this PC's dial to B ends after 3000)
  t.self = vnet::SelfAddress();
  t.net.slow.insert({"h:1", "c:1"});
  t.net.slow.insert({"b:1", "c:1"});
  t.net.TimeOut("h:1", "b:1");
  Run({&t.host}, 3);
  Pc& b = t.JoinB(60);
  t.net.Answer("b:1");  // (while it is still joining: so its table goes on this link, not through the host)
  Run({&t.host, &b}, 8);
  CHECK(b.told.count(t.self) == 1 && b.mesh.Members().size() == 3);
  Run({&t.host, &b}, 200);
  ReleaseAll(&t.net, "b:1", "c:1", {&t.host, &b});
  ReleaseAll(&t.net, "h:1", "c:1", {&t.host, &b});
  CHECK(Online(t.vb) && !HasTable(t.vb, 60));
  Run({&t.host, &b}, 1100);
  CHECK(HasTable(t.vb, 60));
  CheckGot(b, "the game that came back");
  // (two questions: the one meant for the old game, which the host passed on to the new one, and the one that helped)
  const int asked = b.asked[t.self];
  if (asked > 2) std::printf("asked %d times\n", asked);
  CHECK(asked >= 1 && asked <= 2);
  Run({&t.host, &b}, 30000);
  CHECK(b.asked[t.self] == asked);
}

// B dials this PC again, and its hello and its table are here before the host's roster counts the new game. The link and the
// table are the new game's: both stay. What belongs to the old game goes: its held messages and its place in the room.
void HelloAheadOfTheRoster() {
  g_case = "B's own link comes before the host says it is a new game";
  Three t;
  t.JoinSelf();
  Run({&t.host}, 10);
  Pc& b0 = t.JoinB(50);
  Run({&t.host, &b0}, 12);
  t.self = vnet::SelfAddress(), t.vb = b0.mesh.SelfAddress();
  CHECK(Linked(t.vb) && HasTable(t.vb, 50));
  const int left = game::idsync::g_left[t.vb];
  t.net.slow.insert({"h:1", "c:1"});
  Pc& b = t.JoinB(0);  // (it sends its table on that link alone, below)
  Run({&t.host, &b}, 8);
  CHECK(Linked(t.vb) && b.SendTable(t.self, 60));
  Run({&t.host, &b}, 2);
  CHECK(HasTable(t.vb, 60));
  const uint8_t byte = 0;
  const uint64_t dropped = game::chsync::S().held_dropped.load();
  game::chsync::Hold(7, t.vb, 5, &byte, 1);
  ReleaseAll(&t.net, "h:1", "c:1", {&t.host});
  CHECK(game::chsync::S().held_dropped.load() == dropped + 1);
  CHECK(Linked(t.vb));
  CHECK(b.link.GetOpen() == 2);  // (its links to the host and to this PC: nobody closed the new one)
  CHECK(game::idsync::g_left[t.vb] == left + 1 && game::modmsg::g_forgot[t.vb] > 0 && game::enemywords::g_forgot[t.vb] > 0 && !game::chsync::HoldingFor(7));
  Run({&t.host, &b}, 8);
  CHECK(HasTable(t.vb, 60));
  CheckGot(b, "the game that came back");
}

// This PC couldn't reach B's old game, so it goes through the host for a while. A new game is dialled at once.
void DialTheNewGameAtOnce() {
  g_case = "the new game is dialled at once";
  Three t;
  Pc& b0 = t.JoinB(50);
  Run({&t.host, &b0}, 10);
  t.vb = b0.mesh.SelfAddress();
  t.net.unreachable.insert("b:1");
  t.JoinSelf();
  Run({&t.host, &b0}, 20);
  CHECK(!Linked(t.vb) && HasTable(t.vb, 50));
  t.net.unreachable.clear();
  Pc& b = t.JoinB(60);
  Run({&t.host, &b}, 12);
  CHECK(Linked(t.vb) && HasTable(t.vb, 60));
  CheckGot(b, "the game that came back");
}

// The host's word that B is gone comes between two of the tables of B's new game: the first ones are forgotten with the old game's,
// and the chapter table alone is no sign that all are here. early: the chapter table comes before the word that B is back.
// lose_mods: the mod table is the one that came before that word; else the id tables.
void RosterBetweenTheTables(bool early, bool lose_mods) {
  g_case = std::string("the host's word comes between B's ") + (lose_mods ? "mod" : "id") + " table and its chapter table, " +
           (early ? "early" : "late");
  Three t;
  Pc& b0 = t.JoinB(50);
  Run({&t.host, &b0}, 10);
  t.vb = b0.mesh.SelfAddress();
  t.net.silent.insert("b:1");
  t.JoinSelf();
  Run({&t.host}, 20);
  t.self = vnet::SelfAddress();
  t.net.slow.insert({"h:1", "c:1"});
  t.net.TimeOut("h:1", "b:1");
  Run({&t.host}, 3);
  Pc& b = t.JoinB(0);  // (it sends by hand)
  t.net.Answer("b:1");
  Run({&t.host, &b}, 8);
  CHECK(Linked(t.vb));
  CHECK(lose_mods ? b.SendMods(t.self) : b.SendIds(t.self));
  Run({&t.host, &b}, 2);
  auto here = [&] { return lose_mods ? game::modsync::TablesHere(t.vb) : game::idsync::TablesHere(t.vb); };
  CHECK(here());
  while (Online(t.vb) && t.net.Release("h:1", "c:1")) Run({&t.host}, 1);
  CHECK(!Online(t.vb) && !here());
  auto rest = [&] {
    CHECK((lose_mods ? b.SendIds(t.self) : b.SendMods(t.self)) && b.SendChapters(t.self, 60));
    Run({&t.host, &b}, 2);
  };
  if (early) rest();
  ReleaseAll(&t.net, "h:1", "c:1", {&t.host, &b});
  if (!early) rest();
  CHECK(Online(t.vb) && HasTable(t.vb, 60) && !here());
  b.chapter = 60;  // (from here on it answers)
  for (const auto& m : b.mesh.Members()) b.told[m.vaddr] = m.joins;
  Run({&t.host, &b}, 1100);
  CHECK(here() && HasTable(t.vb, 60) && b.asked[t.self] == 1);
  Run({&t.host, &b}, 30000);
  CHECK(b.asked[t.self] == 1);
}

// A member that leaves while this PC waits for its tables is asked nothing more.
void GoneWhileWaiting() {
  g_case = "gone while waiting";
  Three t;
  t.JoinSelf();
  Run({&t.host}, 10);
  Pc& b = t.JoinB(0);
  Run({&t.host, &b}, 1100);
  t.vb = b.mesh.SelfAddress(), t.self = vnet::SelfAddress();
  CHECK(b.asked[t.self] == 1 && game::chsync::S().any_waiting.load());
  b.link.Crash();
  Run({&t.host}, 10);
  CHECK(!Online(t.vb) && !game::chsync::S().any_waiting.load());
  Pc& b2 = t.JoinB(0);
  Run({&t.host, &b2}, 10);
  CHECK(game::chsync::S().any_waiting.load());
  game::chsync::Disarm();
  CHECK(!game::chsync::S().any_waiting.load() && game::chsync::S().waiting.empty());
}

// How often this PC asks and sends: nothing twice at a join that goes well, an answer to each question, and no questions for
// ever to a member that never answers.
void NoMoreThanNeeded() {
  g_case = "asking";
  Three t;
  t.JoinSelf();
  Run({&t.host}, 10);
  t.self = vnet::SelfAddress();
  Pc& b = t.JoinB(50);
  Run({&t.host, &b}, 5000);
  t.vb = b.mesh.SelfAddress();
  for (Pc* p : {&t.host, &b}) {
    CHECK(p->asked[t.self] == 0);
    for (const auto& [kind, name] : kOnce) CHECK(p->got[t.self][kind] == 1);
  }
  // B asks for all: each once more, this PC asks nothing back, and the next roster change sends nothing again.
  const std::vector<uint8_t> ask = {vnet::kChannelNetsync, kCaps, 2, 0, 0};
  CHECK(b.mesh.SendApp(t.self, ask.data(), ask.size()));
  Run({&t.host, &b}, 10);
  game::chsync::OnRoster();
  side::OnRoster();
  Run({&t.host, &b}, 5000);
  for (const auto& [kind, name] : kOnce) CHECK(b.got[t.self][kind] == 2);
  CHECK(b.asked[t.self] == 0);
  CHECK(game::palsync::g_asked[t.vb] == 1);  // the worn palette is asked for once too
  // The plain question (as at every join) is answered with the capabilities alone.
  const std::vector<uint8_t> plain = {vnet::kChannelNetsync, kCaps, 1, 0, 0};
  CHECK(b.mesh.SendApp(t.self, plain.data(), plain.size()));
  Run({&t.host, &b}, 10);
  for (const auto& [kind, name] : kOnce) CHECK(b.got[t.self][kind] == (kind == kCaps ? 3 : 2));
  CHECK(game::palsync::g_asked[t.vb] == 1);
  // B's next game never sends a table nor answers.
  Pc& mute = t.JoinB(0);
  Run({&t.host, &mute}, 60000);
  CHECK(mute.asked[t.self] == game::chsync::kAskMax);
  CHECK(!game::chsync::S().any_waiting.load());
}

// A room state (type 5/0) carries a character (byte 2) and a chapter (byte 13). Its sender's tables can go on the pump thread
// at any moment, also right after the character was written as ours: a message with our number in it must never be kept to be
// read again (B-fork-online-held-twice-mapped).
void HeldAsItCame() {
  g_case = "held as it came";
  constexpr uint32_t kBuf = 0x1000, kFrom = 0x0A000009;
  constexpr uint8_t kTheirs = 20, kOurs = 33, kId = 3;
  auto& s = game::chsync::S();
  s.armed.store(true);
  s.held.clear(), s.draining.clear();
  s.any_held.store(false);
  game::members::Member m;
  m.id = kId, m.vaddr = kFrom;
  game::members::Set({m});
  uint8_t* data = g_stub_memory.GetView().TranslateVirtual<uint8_t*>(kBuf);
  for (const bool table : {false, true}) {
    std::fill(data, data + 14 + hod::net::chartail::kTailBytes, uint8_t(0));
    data[2] = kTheirs, data[13] = 1;
    if (table) s.tables.Set(kFrom, {});
    else s.tables.Forget(kFrom);
    game::idsync::g_on_dispatch = [&](uint32_t vaddr, uint8_t* bytes) {
      bytes[2] = kOurs;
      s.tables.Forget(vaddr);
    };
    game::chsync::OnDispatch(kId, 5, kBuf, 14 + hod::net::chartail::kTailBytes);
    CHECK(s.held.size() == (table ? 0u : 1u));  // (no table: held before anything is written)
    for (const auto& h : s.held) CHECK(h.bytes.size() == 14 + hod::net::chartail::kTailBytes && h.bytes[2] == kTheirs);
    s.held.clear();
    s.any_held.store(false);
  }
  game::idsync::g_on_dispatch = nullptr;
  game::members::Clear();
  s.armed.store(false);
}

// Levels by UUID in a room of the host and two guests (B-fork-stage-version-room-moves): chapter 40 here has the UUID kLevel.
// `from` sends chapter 50, the same level; its files are the same, another version, or the level isn't here at all.
void AnotherVersion() {
  g_case = "another version";
  constexpr uint32_t kBuf = 0x1000;
  namespace ch = game::chsync;
  using ch::PeerChapter;
  const auto uuid = [](uint8_t n) {
    ch::Uuid u{};
    u[0] = n, u[15] = 1;
    return u;
  };
  const ch::Uuid level = uuid(0x40), plain = uuid(0x41), gone = uuid(0x42);
  auto table = std::make_shared<hod::ids::Table>();
  for (const auto& [n, u] : {std::pair<uint32_t, ch::Uuid>{40, level}, {41, plain}}) {
    hod::ids::Uuid id;
    std::memcpy(id.b, u.data(), 16);
    CHECK(table->Insert(hod::ids::Kind::Chapter, n, id, false, false, "test"));
  }
  const auto before = hod::ids::Current();
  hod::ids::Publish(table);
  auto& s = ch::S();
  s.armed.store(true);
  s.noticed.clear();
  s.held.clear();
  s.any_held.store(false);
  s.fingerprints = {{level, 0x1111}, {plain, 0x2222}};
  game::members::Member host, same, other;
  host.id = 1, host.vaddr = 0x0A000001, host.host = true;
  same.id = 2, same.vaddr = 0x0A000002;
  other.id = 3, other.vaddr = 0x0A000003;
  game::members::Set({host, same, other});
  // (50: the level; 51: a chapter with equal files; 52: one that isn't installed here)
  const auto theirs = [&](uint64_t fp) {
    return std::vector<ch::Entry>{
        {50, level, fp, true}, {51, plain, 0x2222, true}, {52, gone, 0x3333, true, false, "Gone Castle"}};
  };
  s.tables.Set(host.vaddr, theirs(0x9999));
  s.tables.Set(same.vaddr, theirs(0x1111));
  s.tables.Set(other.vaddr, theirs(0x9999));
  uint32_t ours = 0;
  CHECK(ch::PeerToLocal(same.vaddr, 50, &ours) == PeerChapter::kMapped && ours == 40);
  ours = 0;
  CHECK(ch::PeerToLocal(other.vaddr, 50, &ours) == PeerChapter::kDifferent && ours == 40);
  CHECK(ch::PeerToLocal(other.vaddr, 51, &ours) == PeerChapter::kMapped && ours == 41);
  CHECK(ch::PeerToLocal(other.vaddr, 52, &ours) == PeerChapter::kMissing);
  CHECK(ch::PeerToLocal(0x0A000009, 50, &ours) == PeerChapter::kNoTable);

  // Each member's unlocks (Normal for all three): the lobby's list keeps the level for all of them, and loses the one that
  // isn't here.
  uint8_t* data = g_stub_memory.GetView().TranslateVirtual<uint8_t*>(kBuf);
  namespace co = hod::chapters::online;
  namespace ct = hod::net::chartail;
  const auto unlocks = [&](uint8_t id) {
    std::fill(data, data + 14 + ct::kTailBytes, uint8_t(0));
    game::unlocks::OnDispatch(id, 5, kBuf, 14 + ct::kTailBytes);
    return co::g_members[id].of;
  };
  for (uint8_t id : {1, 2, 3}) {
    const auto got = unlocks(id);
    CHECK(got.size() == 2 && got.count(40) && got.at(40).normal && !got.at(40).hard && got.count(41) && got.at(41).normal);
  }

  // The host's room state: it goes to the game by our number (it is also what tells the game who the host is), the player is
  // told once, and only of the level that differs.
  const auto room = [&](uint8_t id, uint8_t chapter) {
    std::fill(data, data + 14 + ct::kTailBytes, uint8_t(0));
    data[13] = chapter;
    ct::Write(data + 14, chapter & 0x7F);
    return ch::OnDispatch(id, 5, kBuf, 14 + ct::kTailBytes);
  };
  // (a guest's own record has no chapter: nothing to compare, whatever version it has)
  CHECK(!room(3, 0) && data[13] == 0 && s.different.load() == 0);
  CHECK(!room(1, 51) && data[13] == 41);
  CHECK(!room(1, 50) && data[13] == 40);
  CHECK(s.different.load() == 1);
  CHECK(!room(1, 50 | ct::kWireHard) && data[13] == (40 | ct::kWireHard));
  int says = 0;
  for (const auto& k : s.noticed) says += k.ends_with("/different");
  CHECK(says == 1);
  // One that isn't here: the message goes on with a chapter of ours, for the game needs one it knows; the lobby shows the host's
  // number and the level's name instead (room_level.h). With no stage list yet it is dropped.
  namespace rl = hod::roomlevel;
  CHECK(rl::Get().number == 0 && room(1, 52) && data[13] == 52);
  const auto put = [](uint32_t a, uint32_t v) {
    uint8_t* p = g_stub_memory.GetView().TranslateVirtual<uint8_t*>(a);
    for (int b = 0; b < 4; ++b) p[b] = uint8_t(v >> (24 - 8 * b));
  };
  put(0x8291D9C8, 0x2000), put(0x2000 + 0xCC, 0x2100), put(0x2000 + 0xD0, 0x2108);
  put(0x2100, 0x2200), put(0x2104, 0x2210), put(0x2200, 41), put(0x2210, 40);
  CHECK(!room(1, 52 | ct::kWireHard) && data[13] == (41 | ct::kWireHard) && rl::Get().number == 52 && rl::Get().name == "Gone Castle");
  CHECK(!room(3, 51) && rl::Get().number == 52);  // (only the host's word counts)
  CHECK(!room(1, 50) && data[13] == 40 && rl::Get().number == 0);
  CHECK(!room(1, 52) && rl::Get().number == 52 && !room(1, 51) && rl::Get().number == 0);
  // This PC becomes the host, or is in another room: nothing of it stays in the lobby.
  CHECK(!room(1, 52) && rl::Get().number == 52);
  const uint32_t whole = 14 + ct::kTailBytes;
  std::fill(data, data + whole, uint8_t(0));
  ch::OnSend(5, kBuf, whole);
  CHECK(rl::Get().number == 52);  // (a record of this guest: no chapter)
  data[13] = 41;
  ct::Write(data + 14, 41);
  ch::OnSend(5, kBuf, whole);
  CHECK(rl::Get().number == 0);
  static uint32_t s_room;
  s_room = 1, rl::g_room_now = [] { return s_room; };
  CHECK(!room(1, 52) && rl::Get().number == 52);
  s_room = 2;
  CHECK(rl::Get().number == 0);
  rl::g_room_now = nullptr, rl::Clear();
  says = 0;
  for (const auto& k : s.noticed) says += k.ends_with("/missing");
  CHECK(says == 1);
  put(0x8291D9C8, 0);
  // A member who hasn't got one of our levels at all: it stays in the lobby's list for him, one he hasn't unlocked doesn't.
  s.tables.Set(other.vaddr, {{51, plain, 0x2222}});
  const auto lacks = unlocks(3);
  CHECK(lacks.size() == 1 && lacks.count(40) && lacks.at(40).normal && lacks.at(40).hard);
  s.tables.Set(other.vaddr, theirs(0x9999));

  // The start: the guest with another version leaves, with the same files it goes on.
  const auto start = [&](uint8_t chapter) {
    std::fill(data, data + ct::kStartBytes, uint8_t(0));
    data[4] = chapter;
    ct::Write(data + ct::kStartStock, chapter);
    return ch::OnDispatch(1, 4, kBuf, ct::kStartBytes);
  };
  {   // What the player who lacks a level sees on his own screen: when the host goes to it, not again for the records that follow, again
      // when he comes back to it later; and why he is out of the room when it starts. Nothing for a level he has
    static std::vector<std::string> seen;
    static uint64_t clock;
    const auto was = s.now_ms;
    const int out = g_left_game;
    seen.clear(), clock = 1000, s.said.clear(), rl::Clear();
    put(0x8291D9C8, 0x2000);
    s.now_ms = [] { return clock; };
    ch::SetScreen([](const std::string& t) { seen.push_back(t); });
    CHECK(!room(1, 51) && seen.empty());
    CHECK(!room(1, 52) && seen.size() == 1 && seen[0].find("Gone Castle") != std::string::npos && seen[0].find("HoD Tools") != std::string::npos);
    clock += 60000;
    for (int k = 0; k < 5; ++k) CHECK(!room(1, 52));
    CHECK(seen.size() == 1);   // (he stays on it)
    CHECK(!room(3, 52) && seen.size() == 1);   // (another guest's record: not the room's)
    CHECK(!room(3, 50) && data[13] == 40 && seen.size() == 1);   // (he asks the host for a level he has in another version)
    CHECK(!room(1, 51) && !room(1, 52) && seen.size() == 2);
    clock += 1000;
    CHECK(!room(1, 51) && !room(1, 52) && seen.size() == 2);   // (to and fro)
    CHECK(start(52) && g_left_game == out + 1 && seen.size() == 3 && seen[2].find("Gone Castle") != std::string::npos && seen[2].find("left the room") != std::string::npos);
    CHECK(start(50) && g_left_game == out + 2 && seen.size() == 4);   // (another version of a level he has)
    ch::SetScreen(nullptr), s.now_ms = was, s.said.clear(), rl::Clear();
    put(0x8291D9C8, 0), g_left_game = out;
  }
  const int left = g_left_game;
  CHECK(start(52) && g_left_game == left + 1);
  g_left_game = left;
  CHECK(start(50) && g_left_game == left + 1);
  CHECK(!start(51) && data[4] == 41 && g_left_game == left + 1);
  // Survival: a level whose copy here has no Survival layout is another version, whatever the fingerprints say; co-op doesn't ask.
  {
    namespace sa = hod::survivalarena;
    sa::g_survival = true;
    sa::g_plays = {41};
    CHECK(!start(51) && data[4] == 41 && g_left_game == left + 1);
    sa::g_plays = {};
    const uint64_t before = s.different.load();
    CHECK(!room(1, 51) && data[13] == 41 && s.different.load() == before + 1 && !room(3, 0) && s.different.load() == before + 1);
    CHECK(start(51) && g_left_game == left + 2);
    g_left_game = left + 1;
    // the room's advertisement, and a search
    namespace lobby = online::game::lobby;
    using lobby::Property;
    std::vector<Property> props = {{ch::kPropSurvivalUuid, {1, 2}}};
    ch::AddToAd(&props);
    CHECK(props.empty());
    sa::g_level = 41;
    ch::AddToAd(&props);
    CHECK(props.size() == 1 && props[0].id == ch::kPropSurvivalUuid && props[0].value.size() == 16);
    std::vector<lobby::Found> found(3);
    found[0].ad.properties = props, found[0].ad.host_name = "level";
    found[1].ad.host_name = "stock";
    found[2].ad.properties = {{ch::kPropSurvivalUuid, std::vector<uint8_t>(16, 9)}}, found[2].ad.host_name = "unknown";
    auto here = found;
    ch::Localize(&here);
    CHECK(here.size() == 1 && here[0].ad.host_name == "stock");
    sa::g_plays = {41};
    here = found;
    ch::Localize(&here);
    CHECK(here.size() == 2 && here[0].ad.host_name == "level" && here[0].ad.properties.empty());
    // The player is told why a room isn't there: which level, by its name in the host's table; once for searches that follow each other
    static std::vector<std::string> told;
    static uint64_t clock;
    told.clear(), clock = 1000, s.said.clear();
    const auto was = s.now_ms;
    s.now_ms = [] { return clock; };
    static int logged;
    logged = 0;
    ch::SetScreen([](const std::string& t) { told.push_back(t); });   // (what the player sees; the other one is the log and HoD Tools)
    online::vnet::SetNoticeSink([](const std::string&) { ++logged; });
    const std::vector<uint8_t> gone_id(gone.begin(), gone.end());
    std::vector<lobby::Found> rooms(3);
    rooms[0].host = host.vaddr, rooms[0].ad.properties = {{ch::kPropChapter, {0, 0, 0, 52}}, {ch::kPropChapterUuid, gone_id}};
    rooms[1].host = same.vaddr, rooms[1].ad.properties = {{ch::kPropChapter, {0, 0, 0, 51}}, {ch::kPropChapterUuid, {plain.begin(), plain.end()}}};
    rooms[2].host = 0x0A000009, rooms[2].ad.properties = {{ch::kPropSurvivalUuid, gone_id}};
    const auto search = [&](size_t n) {
      auto list = std::vector<lobby::Found>(rooms.begin(), rooms.begin() + static_cast<ptrdiff_t>(n));
      ch::Localize(&list);
      return list.size();
    };
    CHECK(search(2) == 2 && told.empty());   // (this PC looks for Survival: the game joins the first room, whatever co-op chapter its host had before)
    sa::g_survival = false;
    rooms[0].ad.contexts = {{0x800B, 1}};
    CHECK(search(2) == 2 && told.empty());   // (co-op, and the room is a Survival one)
    rooms[0].ad.contexts = {{0x800B, 0}};
    CHECK(search(2) == 2 && told.size() == 1 && told[0].find("Gone Castle") != std::string::npos && told[0].find("Online window") != std::string::npos);
    clock += 5000;
    CHECK(search(2) == 2 && told.size() == 1);
    CHECK(search(3) == 2 && told.size() == 2 && told[1].find(ch::FormatUuid(gone)) != std::string::npos);  // (Survival; its table isn't here)
    s.tables.Set(0x0A000009, theirs(0x1111));
    CHECK(search(3) == 2 && told.size() == 3 && told[2].find("Gone Castle") != std::string::npos);  // (now it is)
    clock += 20000;
    CHECK(search(2) == 2 && told.size() == 4);
    sa::g_plays = {}, rooms[2].ad.properties = {{ch::kPropSurvivalUuid, {level.begin(), level.end()}}};
    CHECK(search(3) == 2 && told.size() == 4);  // (installed here, but no level for Survival: not missing)
    s.tables.Forget(0x0A000009);
    CHECK(logged == 4);
    ch::SetScreen(nullptr), online::vnet::SetNoticeSink(nullptr), s.now_ms = was, s.said.clear();
    sa::g_plays = {41};
    sa::g_survival = false;
    ch::AddToAd(&props);
    CHECK(props.empty() || props[0].id == ch::kPropSurvivalUuid);
    sa::g_plays = {};
    CHECK(!start(51) && data[4] == 41 && g_left_game == left + 1);
    sa::g_level = 0;
  }
  s.tables.Set(host.vaddr, theirs(0x1111));
  CHECK(!start(50) && data[4] == 40 && g_left_game == left + 1);

  g_left_game = left;
  hod::ids::Publish(before);
  s.fingerprints.clear();
  s.noticed.clear();
  s.tables.Clear();
  game::members::Clear();
  game::unlocks::Arm();
  s.armed.store(false);
}

// What a player has open is in his chapter table, and a member message names the table's version: the message waits for a table
// that is not here yet, and for no other. And this PC's own: a new version only when something changed.
void UnlocksInTheTable() {
  g_case = "unlocks in the table";
  constexpr uint32_t kBuf = 0x1000, kFrom = 0x0A000009;
  constexpr uint8_t kId = 3;
  namespace ch = game::chsync;
  namespace co = hod::chapters::online;
  namespace ct = hod::net::chartail;
  const auto before = hod::ids::Current();
  hod::ids::Publish(std::make_shared<hod::ids::Table>());  // (no level of ours has a UUID: none that the member lacks)
  auto& s = ch::S();
  s.armed.store(true);
  s.held.clear(), s.draining.clear();
  s.any_held.store(false);
  s.wire.clear(), s.told.clear(), s.open = {}, s.version = ch::VersionOf(77, 0);
  game::members::Member m;
  m.id = kId, m.vaddr = kFrom;
  game::members::Set({m});
  co::g_members.clear();
  ch::Uuid none{};
  uint8_t* data = g_stub_memory.GetView().TranslateVirtual<uint8_t*>(kBuf);
  int read = 0;
  game::idsync::g_on_dispatch = [&](uint32_t, uint8_t*) { ++read; };
  const auto send = [&](uint64_t version) {
    std::fill(data, data + 14 + ct::kTailBytes, uint8_t(0));
    ct::Write64(data + 14 + ct::kChapterBytes, version);
    return ch::OnDispatch(kId, 5, kBuf, 14 + ct::kTailBytes);
  };
  s.tables.Set(kFrom, {{300, none, 0, true, false}}, ch::VersionOf(5, 1));
  CHECK(!send(ch::VersionOf(5, 1)) && read == 1 && s.held.empty());
  CHECK(send(ch::VersionOf(5, 2)) && read == 1 && s.held.size() == 1);  // (it unlocked something: the table is on its way)
  hod::bus::HookCall frame{};
  for (int i = 0; i < 5; ++i) ch::OnFrameEnd(frame, nullptr);
  CHECK(s.held.size() == 1);
  s.tables.Set(kFrom, {{300, none, 0, true, true}}, ch::VersionOf(5, 2));
  ch::OnFrameEnd(frame, nullptr);
  CHECK(s.held.empty());
  uint32_t missing = 0;
  const auto open = ch::PeerOpen(kFrom, &missing);
  CHECK(open && open->of.size() == 1 && open->At(300).normal && open->At(300).hard && missing == 0);
  CHECK(!ch::PeerOpen(kFrom + 1, &missing));
  // Another length than this version's never gets to the game.
  CHECK(ch::OnDispatch(kId, 5, kBuf, 14) && ch::OnDispatch(kId, 5, kBuf, 14 + ct::kTailBytes - 1) && s.held.empty());

  // Ours.
  co::Unlock now;
  now.of = {{1, {true, false}}, {300, {true, false}}};
  const uint64_t first = ch::StateUnlocks(now);
  CHECK(first == ch::VersionOf(77, 1) && ch::StateUnlocks(now) == first);
  now.of[300].hard = true;
  CHECK(ch::StateUnlocks(now) == ch::VersionOf(77, 2) && ch::StateUnlocks(now) == ch::VersionOf(77, 2));
  std::vector<ch::Entry> wire;
  uint64_t version = 0;
  CHECK(ch::DecodeTable(s.wire.data(), s.wire.size(), &wire, &version) && version == ch::VersionOf(77, 2));
  const auto at = std::find_if(wire.begin(), wire.end(), [](const ch::Entry& e) { return e.number == 300; });
  CHECK(at != wire.end() && at->normal && at->hard && at->uuid == none);

  game::idsync::g_on_dispatch = nullptr;
  game::members::Clear();
  s.tables.Clear();
  s.wire.clear(), s.open = {};
  s.armed.store(false);
  CHECK(ch::StateUnlocks(now) == 0);
  hod::ids::Publish(before);
}

// A number of a member that no mod here has names nobody: nothing of it is kept (modmsg_game.cpp), whether its table is here or not.
void NobodysNumber() {
  g_case = "nobody's number";
  game::modsync::Arm(true);
  uint16_t local = 0;
  for (uint32_t t = 0x8000; t < 0x10000; t += 0x101) CHECK(!game::modsync::FromMember(0x0A000002, uint16_t(t), &local, true));
  game::modsync::Disarm();
}

// Only the room's host starts a stage (type 4).
void StageStartFromTheHost() {
  g_case = "stage start";
  constexpr uint32_t kBuf = 0x1000;
  auto& s = game::chsync::S();
  s.armed.store(true);
  game::members::Member host, guest;
  host.id = 1, host.vaddr = 0x0A000001, host.host = true;
  guest.id = 2, guest.vaddr = 0x0A000002;
  s.tables.Set(host.vaddr, {}), s.tables.Set(guest.vaddr, {});
  uint8_t* data = g_stub_memory.GetView().TranslateVirtual<uint8_t*>(kBuf);
  std::fill(data, data + hod::net::chartail::kStartBytes, uint8_t(0));
  data[4] = 1;
  int read = 0;
  game::idsync::g_on_dispatch = [&](uint32_t, uint8_t*) { ++read; };
  game::members::Set({host, guest});
  CHECK(game::chsync::OnDispatch(2, 4, kBuf, hod::net::chartail::kStartBytes) && read == 0 && s.held.size() == 1);  // (it may be the new host: waits)
  auto call = hod::bus::HookCall{};
  for (int i = 0; i < 5; ++i) game::chsync::OnFrameEnd(call, nullptr);
  CHECK(s.held.size() == 1);
  // The host is gone, the sender is the new one: handed over.
  host.host = false, guest.host = true;
  game::members::Set({host, guest});
  const uint64_t lost = s.held_dropped.load();
  game::chsync::OnFrameEnd(call, nullptr);
  CHECK(s.held.empty() && s.held_dropped.load() == lost);
  // This PC goes to another room meanwhile, where another player has the sender's number and is the host: never theirs.
  host.host = true, guest.host = false;
  game::members::OfSession(1);
  game::members::Set({host, guest});
  CHECK(game::chsync::OnDispatch(2, 4, kBuf, hod::net::chartail::kStartBytes) && s.held.size() == 1);
  game::members::OfSession(2);
  host.host = false, guest.host = true;
  game::members::Set({host, guest});
  const uint64_t handed = s.reinjected.load(), gone = s.held_dropped.load();
  game::chsync::OnFrameEnd(call, nullptr);
  CHECK(s.held.empty() && s.held_dropped.load() == gone + 1 && s.reinjected.load() == handed);
  // It never becomes the host: dropped, and this PC stays in the room.
  host.host = true, guest.host = false;
  game::members::Set({host, guest});
  CHECK(game::chsync::OnDispatch(2, 4, kBuf, hod::net::chartail::kStartBytes) && s.held.size() == 1);
  for (int i = 0; i < 600; ++i) game::chsync::OnFrameEnd(call, nullptr);
  CHECK(s.held.empty() && s.held_dropped.load() == lost + 2 && g_left_game == 0 && read == 0);
  s.any_held.store(false);
  game::chsync::OnDispatch(1, 4, kBuf, hod::net::chartail::kStartBytes);
  CHECK(read == 1);
  // Too short for the game's handler: dropped from anybody, also when no chapter fits in it.
  for (uint32_t len = 0; len < hod::net::chartail::kStartBytes; ++len) CHECK(game::chsync::OnDispatch(1, 4, kBuf, len) && game::chsync::OnDispatch(2, 4, kBuf, len));
  CHECK(read == 1);
  // Without its tables the host's start waits for them.
  s.tables.Clear();
  s.held.clear();
  CHECK(game::chsync::OnDispatch(1, 4, kBuf, hod::net::chartail::kStartBytes) && s.held.size() == 1);
  CHECK(game::chsync::OnDispatch(1, 4, kBuf, 3) && s.held.size() == 1);
  s.held.clear();
  s.any_held.store(false);
  s.tables.Set(host.vaddr, {}), s.tables.Set(guest.vaddr, {});
  host.host = false;
  game::members::Set({host, guest});  // (no host known: not judged)
  game::chsync::OnDispatch(2, 4, kBuf, hod::net::chartail::kStartBytes);
  CHECK(read == 2);
  game::idsync::g_on_dispatch = nullptr;
  game::members::Clear();
  s.tables.Clear();
  s.armed.store(false);
}

}  // namespace

int main() {
  vnet::SetManualPump(true);
  StageStartFromTheHost();
  HeldAsItCame();
  AnotherVersion();
  UnlocksInTheTable();
  NobodysNumber();
  Hosting();
  for (bool b_first : {true, false})
    for (bool direct : {true, false}) Guest(b_first, direct);
  TableAheadOfTheRoster();
  TableOnALinkGivenUp();
  HelloAheadOfTheRoster();
  DialTheNewGameAtOnce();
  for (bool early : {true, false})
    for (bool lose_mods : {true, false}) RosterBetweenTheTables(early, lose_mods);
  GoneWhileWaiting();
  NoMoreThanNeeded();
  if (g_failures == 0) std::printf("rejoin: all tests passed\n");
  return g_failures ? 1 : 0;
}
