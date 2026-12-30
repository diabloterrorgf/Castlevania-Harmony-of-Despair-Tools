// OpenHoD online: a stage's messages where the game takes them: the real stage hooks of desync_game.cpp (OnStageEnter,
// OnStageUpdate, the leave hook) over the real owner table, room, member map and net clock. The side channel, the grabs and
// the bus are the test's; no guest memory is mapped (but one object in AloneInTheRoom), so a stage has no enemies of its own here and only the others' messages
// count. This PC is B, A is the host. Run by src/online/tests/run_tests.cmd.
#include <cstdio>
#include <deque>
#include <map>
#include <set>
#include <string>
#include <vector>

#include "../game/desync_game.cpp"

using namespace online;
using namespace online::game;

static int g_failures = 0;
static std::string g_case;
#define CHECK(cond)                                                                   \
  do {                                                                                \
    if (!(cond)) {                                                                    \
      std::printf("FAIL %s:%d (%s): %s\n", __FILE__, __LINE__, g_case.c_str(), #cond); \
      ++g_failures;                                                                   \
    }                                                                                 \
  } while (0)

constexpr uint32_t A = 0x0A000001, B = 0x0A000002, C = 0x0A000003, D = 0x0A000004, E = 0x0A000005;

static std::deque<side::Message> g_in;   // what the side channel holds for the next frame
static std::set<uint32_t> g_group, g_r1;  // online in the group; those that told us their "r1"
static int64_t g_us = 1000000;
static netframe::Clock g_clock;
static std::vector<std::string> g_notices;
static nettap::LeaveHook g_leave;
static std::vector<members::Member> g_game_list;  // what the game's member list says
static int g_reads = 0;
struct Out {
  uint32_t to;
  owners::Own own;
};
static std::vector<Out> g_out;                // the OWNs this PC sent
static std::set<uint32_t> g_full;             // members no send reaches now
static std::map<uint32_t, uint32_t> g_route;  // member -> the link its messages take (empty: nobody is listed)

namespace online::side {
bool Send(Lane, uint32_t to, const void* data, size_t size) {
  if (g_full.count(to)) return false;
  owners::Own own;
  if (owners::Decode(static_cast<const uint8_t*>(data), size, &own, nullptr)) g_out.push_back({to, own});
  return true;
}
void Drain(const std::function<void(const Message&)>& fn) {
  std::deque<Message> got;
  got.swap(g_in);
  for (const auto& m : got) fn(m);
}
uint64_t DroppedFull() { return 0; }
bool AllHave(const std::string&, uint16_t) {
  for (uint32_t v : g_group)
    if (!g_r1.count(v)) return false;
  return true;
}
bool TheyHave(const std::vector<uint32_t>& members, const std::string&, uint16_t) {
  for (uint32_t v : members)
    if (g_group.count(v) && !g_r1.count(v)) return false;
  return true;
}
}  // namespace online::side
namespace online::vnet {
std::vector<mesh::Member> Members() {
  std::vector<mesh::Member> out;
  for (const auto& [vaddr, route] : g_route) {
    out.emplace_back();
    out.back().vaddr = vaddr, out.back().online = true, out.back().name = vaddr == C ? "Cleo" : "other";
  }
  return out;
}
uint32_t SelfAddress() { return B; }
bool DropDirect(uint32_t vaddr) {  // (link 1 goes to the host)
  if (g_route[vaddr] == 1) return false;
  g_route[vaddr] = 1;
  return true;
}
uint32_t RouteOf(uint32_t vaddr) { return g_route.count(vaddr) ? g_route[vaddr] : 0; }
void PostNotice(const std::string& text) { g_notices.push_back(text); }
faults::Engine& Faults() {
  static faults::Engine e;
  return e;
}
}  // namespace online::vnet
namespace online::game {
namespace members {
bool Refresh() {
  ++g_reads;
  Set(g_game_list);
  return true;
}
}  // namespace members
namespace netframe {
Clock& Get() { return g_clock; }
uint32_t Now() { return g_clock.Frame(g_us); }
}  // namespace netframe
namespace grabsync {
bool Known(uint16_t) { return false; }
void StageEnter() {}
void OnMessage(uint32_t, const uint8_t*, size_t) {}
void Update(bool) {}
}  // namespace grabsync
namespace enemywords {
int g_words = 0, g_updates = 0, g_enters = 0;
void StageEnter() { ++g_enters; }
void OnMessage(uint32_t, const uint8_t*, size_t) { ++g_words; }
void Update(const std::vector<Row>& rows) { g_updates += rows.empty(); }
std::vector<uint16_t> g_struck;
void Struck(uint16_t net_id) { g_struck.push_back(net_id); }
}  // namespace enemywords
namespace reltypes {
void SetTypes(const std::set<int>&) {}
uint64_t Types() { return 0; }
void SetAnnotate(Annotate) {}
Filter g_filter;
void SetFilter(Filter f) { g_filter = std::move(f); }
}  // namespace reltypes
namespace nettap {
void SetSendTap(SendTap) {}
void SetDispatchTap(DispatchTap) {}
void SetLeaveHook(LeaveHook hook) { g_leave = std::move(hook); }
void SetQueueDepth(int) {}
}  // namespace nettap
namespace chsync {
PeerChapter PeerToLocal(uint32_t, uint32_t theirs, uint32_t* ours) {
  *ours = theirs;
  return PeerChapter::kMapped;
}
bool RowToNumber(uint32_t, uint32_t*) { return false; }
}  // namespace chsync
}  // namespace online::game
namespace hod::scriptenemy {
bool AnyStandin() { return false; }
bool IsStandin(uint32_t) { return false; }
bool DlcCopy(uint32_t, uint32_t, const char**, uint32_t*, int*) { return false; }
}  // namespace hod::scriptenemy
namespace hod::clonesai {
int RoutedMode(uint32_t) { return -1; }
}  // namespace hod::clonesai
namespace hod::levelrules {  // (no enemies here, so none on a path)
bool PathMotion(uint32_t, uint32_t, PathMove*) { return false; }
void PathCatchUp(uint32_t, uint32_t, float) {}
int PathTurn(uint32_t, uint32_t, float, float, float, float) { return 0; }
bool PathPull(uint32_t, uint32_t, float, float, float, float*, float*) { return false; }
}  // namespace hod::levelrules
namespace hod::bus {
Owner* RegisterOwner(const std::string&) { return nullptr; }
bool Subscribe(HookId, Owner*, int, Handler, void*, Gate) { return true; }
bool Unsubscribe(Owner*) { return true; }
}  // namespace hod::bus

namespace {

members::Member Mem(uint8_t id, uint32_t vaddr) {
  members::Member m;
  m.id = id, m.vaddr = vaddr, m.local = vaddr == B, m.host = vaddr == A;
  return m;
}
hod::bus::HookCall Call() {
  static PPCRegister r3;
  static PPCRegister* regs[] = {&r3};
  return {hod::HookId::StageUpdate, regs, 1};
}
void Frames(int n) {
  for (int i = 0; i < n; ++i) {
    g_us += 16667;
    auto call = Call();
    desync::OnStageUpdate(call, nullptr);
  }
}
// Everybody of `room` in a stage, its countdown over, no frame played yet
void Stage(const char* name, const std::vector<members::Member>& room) {
  g_case = name;
  g_in.clear(), g_notices.clear();
  g_group = {A, B, C}, g_r1 = {A, B, C};
  g_clock.Stop();
  auto call = Call();
  desync::OnStageEnter(call, nullptr);
  members::Set(room);
  g_us += 1000000;
  g_clock.Start(g_us);
}
const std::vector<members::Member> kRoom = {Mem(1, A), Mem(2, B), Mem(3, C)};

void Own(uint32_t from, uint16_t enemy, uint32_t to, uint16_t epoch = 1) {
  const auto w = owners::Encode({enemy, 0, epoch, to, owners::kHandoff, 0, 0}, 1, netframe::Now());
  g_in.push_back({from, side::Lane::kReliable, w});
}
void Fp(uint32_t from) {
  desync::Fingerprint fp;
  fp.frame = netframe::Now(), fp.seed = 77, fp.chapter = 5;
  desync::Sender s;
  uint16_t seq = 1;
  for (const auto& w : s.Messages(fp, &seq)) g_in.push_back({from, side::Lane::kReliable, w});
}
uint32_t OwnerOf(uint16_t enemy) {
  uint32_t owner = 0;
  uint16_t epoch = 0;
  return desync::OwnerInfo(enemy, 0, &owner, &epoch) ? owner : 0;
}

void Join() {
  Stage("a PC joins the group during the stage", kRoom);
  Frames(3);
  CHECK(desync::Ready() && OwnerOf(5) == A);
  g_group.insert(D);  // (its capabilities are not in yet)
  Own(A, 5, B);
  Frames(1);
  CHECK(desync::Ready() && OwnerOf(5) == B);
  CHECK(desync::OwnsEnemy(5) == 1);  // (this PC decides for it)
}

void RoomMemberWithoutR1() {
  Stage("a room member's capabilities went for a moment", kRoom);
  Frames(3);
  g_r1.erase(C);
  Own(A, 5, B);
  Frames(1);
  CHECK(!desync::Ready());
  g_r1.insert(C);
  Frames(1);
  CHECK(desync::Ready() && OwnerOf(5) == B);
}

void BeforeTheTable() {
  Stage("an OWN before the owner table is ready", kRoom);
  g_r1.erase(C);
  Frames(2);
  Own(A, 5, B), Own(A, 6, C);
  Frames(2);
  g_r1.insert(C);
  Frames(1);
  CHECK(OwnerOf(5) == B && OwnerOf(6) == C);
  Stage("the next stage starts clean", kRoom);
  Frames(2);
  CHECK(OwnerOf(5) == A && OwnerOf(6) == A);
}

// A stage that ends before its table was ready: what was kept of it is not the next one's
void EndsBeforeTheTable() {
  Stage("a stage over before its table is ready", kRoom);
  g_r1.erase(C);
  Frames(1);
  Own(A, 5, B);
  Frames(1);
  g_leave(3);
  Stage("the stage after it", kRoom);
  Frames(1);
  CHECK(OwnerOf(5) == A);
  Own(A, 6, C);
  Frames(1);
  CHECK(OwnerOf(6) == C);
}

void OtherRoom() {
  Stage("another room's stage", kRoom);
  g_group.insert({D, E}), g_r1.insert({D, E});
  Frames(3);
  const uint64_t got = desync::S().got;
  Own(D, 5, E), Own(D, 6, B), Fp(D);
  Frames(1);
  CHECK(OwnerOf(5) == A && OwnerOf(6) == A && desync::S().got == got);
  Fp(C);
  Frames(1);
  CHECK(desync::S().got == got + 1);
}

// What script enemies' owners say is taken in every stage state (it is acknowledged, and names its stage), and what goes to the
// others goes each frame, also while a member lacks R1.
void EnemyWords() {
  const int enters = enemywords::g_enters;
  Stage("script enemies' words", kRoom);
  CHECK(enemywords::g_enters == enters + 1);
  g_clock.Stop();
  enemywords::g_words = enemywords::g_updates = 0;
  g_in.push_back({A, side::Lane::kReliable, {enemywords::kVersion, enemywords::kKindWords, 2, 0, 0, 0, 1}});
  Frames(1);
  CHECK(enemywords::g_words == 1 && enemywords::g_updates == 1 && desync::S().bad_logged == 0);
  g_clock.Start(g_us);
  g_r1.erase(C);
  Frames(2);
  g_r1.insert(C);
  Frames(2);
  CHECK(enemywords::g_updates == 5);
  // another PC's damage, as the game is about to take it: the enemies it takes HP from are told of; a death is no blow
  CHECK(static_cast<bool>(reltypes::g_filter));
  std::vector<uint8_t> blows{2, 0, 5, 0x41, 0x20, 0, 0, 1, 0, 6, 0, 0, 0, 0, 1}, deaths{1, 0, 7, 0, 0, 0, 1, 0, 0, 0, 2};
  const auto as_sent = blows;
  enemywords::g_struck.clear();
  if (reltypes::g_filter) reltypes::g_filter(A, 3, &blows, {}), reltypes::g_filter(A, 9, &deaths, {});
  CHECK(blows == as_sent && enemywords::g_struck == std::vector<uint16_t>{5});
}

void BadMessages() {
  Stage("messages out of range", kRoom);
  g_group.insert(D), g_r1.insert(D);
  Frames(3);
  const uint64_t got = desync::S().got;
  Own(A, 5, D);           // (D is in the group, not in this room)
  Own(A, 6, 0x12345678);  // (nobody)
  g_in.push_back({A, side::Lane::kReliable, {}});
  g_in.push_back({A, side::Lane::kReliable, {owners::kVersion, owners::kKindOwn, 1}});
  g_in.push_back({A, side::Lane::kReliable, {2, 1, 0, 0}});
  g_in.push_back({A, side::Lane::kReliable, {1, 0xEE, 0, 0}});
  Frames(1);
  CHECK(OwnerOf(5) == A && OwnerOf(6) == A && desync::S().got == got && desync::S().bad_logged == 4);
  Own(A, 5, B, 2);  // (the game goes on)
  Frames(1);
  CHECK(OwnerOf(5) == B);
}

void Leaves() {
  const std::vector<members::Member> rest = {kRoom[0], kRoom[1]};
  // C hands enemy 5 on and leaves; the OWN is read after the leave
  Stage("an OWN sent just before its sender left", kRoom);
  Frames(3);
  Own(A, 5, C);
  Frames(1);
  Own(C, 5, B, 2);
  g_leave(3);
  members::Set(rest);
  g_group.erase(C);
  Frames(1);
  CHECK(OwnerOf(5) == B);
  // C leaves before the table is ready; A had just given it an enemy
  for (const bool own_first : {true, false}) {
    Stage(own_first ? "left before the table, its OWN earlier" : "left before the table, its OWN later", kRoom);
    g_r1.erase(C);
    Frames(1);
    if (own_first) Own(A, 5, C);
    Frames(1);
    g_leave(3);
    members::Set(rest);
    g_group.erase(C);
    Frames(1);
    if (!own_first) Own(A, 5, C);
    Frames(1);
    CHECK(desync::Ready() && OwnerOf(5) == A);
  }
}

// The host leaves in the middle of a stage and the others play on: the game names C, or this PC, the host some frames later.
void HostLeaves() {
  for (const uint32_t next : {B, C}) {
    Stage(next == B ? "the host left, this PC is the next" : "the host left, C is the next", kRoom);
    g_route = {{A, 1}, {B, 0}, {C, 2}};
    Frames(3);
    Own(A, 6, C), Own(A, 7, B);
    Frames(1);
    CHECK(OwnerOf(5) == A && OwnerOf(6) == C && OwnerOf(7) == B && desync::OwnsEnemy(5) == 0);
    g_out.clear();
    const bool late = next == C;
    if (!late) Own(A, 8, C);  // (its last one: maybe C never got it)
    if (!late) Frames(1);
    g_leave(1);
    if (late) Own(A, 8, C);  // (or it comes after the leave)
    g_group.erase(A), g_route.erase(A);
    auto b = Mem(2, B), c = Mem(3, C);
    members::Set({b, c});  // (nobody known as the host yet)
    Frames(30);
    CHECK(OwnerOf(5) == A);
    b.host = next == B, c.host = next == C;
    members::Set({b, c});
    Frames(20);
    CHECK(OwnerOf(5) == next && OwnerOf(6) == C && OwnerOf(7) == B && OwnerOf(8) == C && OwnerOf(99) == next);
    Frames(2);
    CHECK(desync::OwnsEnemy(5) == (next == B) && desync::OwnsEnemy(99) == (next == B) && desync::OwnsEnemy(8) == 0);
    int again = 0;
    for (const Out& o : g_out) again += o.to == C && o.own.net_id == 8 && o.own.owner == C && o.own.epoch == 1;
    CHECK(again == 1);
    for (const Out& o : g_out) CHECK(o.to == C && o.own.net_id >= 6 && o.own.net_id <= 8);
    const size_t n = g_out.size();
    Frames(120);
    CHECK(g_out.size() == n);  // (said once)
    // the other one leaves as well: everything is this PC's
    g_leave(3);
    g_group.erase(C), g_route.erase(C);
    b.host = false;
    members::Set({b});
    Frames(5);
    b.host = true;
    members::Set({b});
    Frames(20);
    for (uint16_t id = 5; id < 10; ++id) CHECK(OwnerOf(id) == B && desync::OwnsEnemy(id) == 1);
  }
  // the member list drops the host without a word of his leave; his last handoff reached this PC only
  auto c_next = Mem(3, C);
  c_next.host = true;
  Stage("the host is gone from the list", kRoom);
  g_route = {{B, 0}, {C, 2}};
  Frames(3);
  Own(A, 8, C);
  Frames(1);
  g_out.clear();
  members::Set({Mem(2, B), c_next});
  Frames(20);
  CHECK(OwnerOf(5) == C && OwnerOf(8) == C && g_out.size() == 1 && g_out[0].own.net_id == 8);
  // a handoff that comes after its sender's leave, when the others have been told already
  Stage("a last handoff that comes late", kRoom);
  Frames(3);
  g_leave(1);
  members::Set({Mem(2, B), c_next});
  Frames(5);
  g_out.clear();
  Own(A, 8, C);
  Frames(2);
  CHECK(OwnerOf(8) == C && g_out.size() == 1 && g_out[0].to == C && g_out[0].own.net_id == 8);
  g_route.clear();
  // his game crashed and is back in the room as a guest before the others heard of the leave: he owns nothing of this stage
  Stage("the host is back as a guest", kRoom);
  Frames(3);
  g_leave(1);
  auto back = Mem(4, A), me = Mem(2, B);
  back.host = false, me.host = true;
  members::Set({me, Mem(3, C), back});
  Frames(20);
  CHECK(OwnerOf(5) == B && desync::OwnsEnemy(5) == 1);
  // the member list names another host for a moment, while the host is still there: nothing changes hands
  Stage("another host for a moment", kRoom);
  Frames(3);
  Own(A, 6, C);
  Frames(1);
  auto a = Mem(1, A), c = Mem(3, C);
  a.host = false, c.host = true;
  members::Set({a, Mem(2, B), c});
  Frames(20);
  CHECK(OwnerOf(5) == A && OwnerOf(6) == C);
  members::Set(kRoom);
  Frames(20);
  CHECK(OwnerOf(5) == A && OwnerOf(6) == C);
  g_route.clear();
}

// C left before this PC's stage ran, so the room never had it here; A had just given it an enemy. The host has it, at that OWN's
// epoch: its places for the enemy count here only then.
void GoneBeforeTheStart() {
  Stage("an OWN for one who left before the start", {kRoom[0], kRoom[1]});
  Frames(3);
  Own(A, 5, C);
  Frames(1);
  uint32_t owner = 0;
  uint16_t epoch = 0;
  CHECK(desync::OwnerInfo(5, 0, &owner, &epoch) && owner == A && epoch == 1);
}

// This PC hands an enemy to C while the link to it is dead, or has no room: C hears it again, the others don't.
void HandoffsAgain() {
  Stage("a handoff that was lost", kRoom);
  g_route = {{A, 1}, {B, 0}, {C, 2}};
  Frames(3);
  Own(A, 5, B), Own(A, 6, B);
  Frames(1);
  g_out.clear();
  CHECK(desync::GiveEnemy(5, 0, C) && g_out.size() == 2);
  Frames(60);
  CHECK(g_out.size() == 2);
  g_route[C] = 1;  // (through the host now)
  Frames(20);
  CHECK(g_out.size() == 3 && g_out[2].to == C && g_out[2].own.net_id == 5 && g_out[2].own.owner == C && g_out[2].own.epoch == 2);
  g_full = {A};
  CHECK(desync::GiveEnemy(6, 0, C) && g_out.size() == 4);
  Frames(60);
  CHECK(g_out.size() == 4);
  g_full.clear();
  Frames(20);
  CHECK(g_out.size() == 6 && g_out[4].to == A && g_out[5].to == A && g_out[5].own.net_id == 6);
  Frames(60);
  CHECK(g_out.size() == 6);
  // (none of it in the next stage)
  Stage("the stage after the lost handoff", kRoom);
  Frames(3);
  g_route[C] = 5;
  Frames(40);
  CHECK(g_out.size() == 6);
  g_route.clear();
}

// HOD_FAULTS cutlink: C's own handoff is lost with its link, once, and said again through the host; A hears every one at once.
void CutAtTheHandoff() {
  Stage("the fault that cuts the link at a handoff", kRoom);
  faults::Config f;
  std::string error;
  CHECK(faults::Parse("cutlink=Cleo", &f, &error));
  vnet::Faults().Configure(f, 1);
  g_route = {{A, 1}, {B, 0}, {C, 1}};
  Frames(3);
  for (uint16_t e : {5, 6, 7}) Own(A, e, B);
  Frames(1);
  g_out.clear();
  CHECK(desync::GiveEnemy(5, 0, C) && g_out.size() == 2);  // (no direct link: it waits)
  g_route[C] = 2;
  Frames(20);
  g_out.clear();
  CHECK(desync::GiveEnemy(6, 0, C) && g_out.size() == 1 && g_out[0].to == A && g_route[C] == 1);
  Frames(20);
  CHECK(g_out.size() == 3 && g_out[1].to == C && g_out[2].to == C && g_out[2].own.net_id == 6);
  g_route[C] = 3;
  Frames(20);
  g_out.clear();
  CHECK(desync::GiveEnemy(7, 0, C) && g_out.size() == 2 && g_route[C] == 3);
  vnet::Faults().Configure({}, 1);
  g_route.clear();
}

// Before the think of a Dullahan in the wait of one without an order (the command 13 he goes to after each rest). With others in the
// room this PC, which decides for him, ends that wait. Alone the game is offline and ends it itself: begun anew before every think
// it would never end, and he would stand still for good.
void AloneInTheRoom() {
  std::vector<uint32_t> words(rex::kernel::kStubObjectSize / 4);
  auto* bytes = reinterpret_cast<uint8_t*>(words.data());
  rex::kernel::g_stub_object = bytes;
  const auto put = [&](uint32_t at, uint32_t v) {
    for (int i = 0; i < 4; ++i) bytes[at + i] = uint8_t(v >> (24 - 8 * i));
  };
  // True: the wait was begun anew (command 12)
  const auto think = [&] {
    put(0, hostctx::kDullahan), put(desync::kNetIdAt, 5u << 16);
    put(0xF3AC, 13), put(0xF3B8, 0);
    bytes[0xF4BE] = 1, bytes[0xF3A8] = 1;
    static PPCRegister r;
    static PPCRegister* regs[] = {&r};
    r.u32 = rex::kernel::kStubObject;
    hod::bus::HookCall call{hod::HookId::EnemyCtxThinkPre, regs, 1};
    if (desync::TakeOverGate(call, nullptr)) desync::OnTakeOver(call, nullptr);
    uint32_t command = 0;
    CHECK(desync::Be32(rex::kernel::kStubObject + 0xF3AC, &command) && (command == 12 || command == 13));
    return command == 12;
  };
  // True: the Final Guard, who woke and never had an order, may be left alone (the game calls the state in +0xF450 then).
  const auto guard = [&] {
    put(0, hostctx::kFinalGuard), put(desync::kNetIdAt, 5u << 16);
    put(0xF448, 0x82310E58u), put(0xF450, 0xCDCDCDCDu), put(0xF3F8, 7u << 16);
    bytes[0xF430] = bytes[0xF3B4] = bytes[0xF44C] = 0;
    static PPCRegister r;
    static PPCRegister* regs[] = {&r};
    r.u32 = rex::kernel::kStubObject;
    hod::bus::HookCall call{hod::HookId::EnemyCtxThinkPre, regs, 1};
    if (desync::TakeOverGate(call, nullptr)) desync::OnTakeOver(call, nullptr);
    uint32_t next = 0;
    return desync::Be32(rex::kernel::kStubObject + 0xF450, &next) && next == 0x82310E58u;
  };
  const auto host_here = [](uint8_t id) {
    auto m = Mem(id, B);
    m.host = true;
    return m;
  };
  auto guest = Mem(3, C);
  Stage("this PC hosts, with a guest", {host_here(2), guest});
  Frames(3);
  CHECK(think());
  members::Set({host_here(2)});  // (the guest left in the fight)
  Frames(1);
  CHECK(!think());
  members::Set({host_here(2), guest});
  Frames(1);
  CHECK(think());
  Stage("this PC hosts, nobody joined", {host_here(2)});
  Frames(3);
  CHECK(!think() && guard());
  Stage("this PC hosted, then a stage without a room", {host_here(2), guest});
  Frames(3);
  CHECK(think());
  members::Clear();
  Frames(1);
  CHECK(!think());
  // The host leaves while the enemy is this PC's: it is listed as this PC's own for the rest of the stage.
  Stage("the host left, this PC stays alone with its enemy", {Mem(1, A), Mem(2, B)});
  Frames(3);
  CHECK(!think());  // (the host's)
  CHECK(guard());   // (his owner may be gone before this PC knows it)
  Own(A, 5, B);
  Frames(40);
  CHECK(think());
  g_leave(1);
  members::Set({host_here(2)});
  Frames(3);
  CHECK(desync::DecidesHere(5) && !think() && guard());
  rex::kernel::g_stub_object = nullptr;
}

// The room before this one gave C's id to B itself. The game's leave of C, while the next room's stage loads, must not find that
// old entry: B would count as gone, and no PC would decide for an enemy handed to B.
void MapOfTheLastRoom() {
  members::OfSession(1);
  Stage("the last room's member map", {Mem(1, A), Mem(3, B), Mem(2, C)});
  members::OfSession(2);
  g_leave(3);
  members::Set({Mem(1, A), Mem(2, B)});
  g_group.erase(C);
  Frames(2);
  Own(A, 5, B);
  Frames(1);
  CHECK(OwnerOf(5) == B);
}

// The room's host leaves, this PC stays alone in the room and in the group: it is the host now, though no message says so.
void LastOneIsTheHost() {
  Stage("the host left, one stays", {Mem(1, A), Mem(2, B)});
  members::Forget(1);
  auto me = Mem(2, B);
  me.host = true;
  g_game_list = {me};
  g_reads = 0;
  CHECK(!members::Host(nullptr));
  KeepHost(5000);
  members::Member host;
  CHECK(g_reads == 1 && members::Host(&host) && host.vaddr == B && RoomHost() == B);
  KeepHost(9000);
  CHECK(g_reads == 1);  // (known: the list isn't read)
  members::Clear();
  g_game_list.clear();
  for (uint64_t t = 10000; t < 11000; t += 16) KeepHost(t);
  CHECK(g_reads == 5);  // (every 250 ms)
}

}  // namespace

int main() {
  desync::Arm(true);
  CHECK(g_leave);  // (the game's leave reaches the owner table)
  Join();
  RoomMemberWithoutR1();
  BeforeTheTable();
  EndsBeforeTheTable();
  OtherRoom();
  EnemyWords();
  BadMessages();
  Leaves();
  GoneBeforeTheStart();
  HostLeaves();
  HandoffsAgain();
  CutAtTheHandoff();
  AloneInTheRoom();
  MapOfTheLastRoom();
  LastOneIsTheHost();
  if (g_failures) return std::printf("test_stage: %d failure(s)\n", g_failures), 1;
  std::printf("test_stage: all passed\n");
  return 0;
}
