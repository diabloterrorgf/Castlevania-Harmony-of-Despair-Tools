// openhod: the menu book's player cards for a character at any table position (src/hod/ports/book_cards.h,
// B-fork-play-switch-crash).
//
// - Equivalence with stock: the stock table (12 characters) on two fake guest memories, the generated originals
//   (gen/book_cards.inc) on one, the ports on the other: the cards made, every character shown one after the other, drawn
//   and freed. The same calls and the same bytes, but for the cards' size and their two new words.
// - 400 characters: every position shown in one book, offline (one card) and in a lobby (six cards): the card draws the
//   body of the character it shows, set up as the constructor sets up the 16; one own body a card at most, stepped
//   once an update, nothing left when the book is freed.
// - Looks (chars/looks_stage.h): a card shows the body and color of the look its member wears, follows a change of look
//   or character while the page is open, goes back to the character's own, and leaves nothing behind.
// - The fault itself: the original draw takes the card's position for a body at position 22 (the crash of 2026-12-16).
//
// `test_book_cards before` runs the 400-character checks with the original draws instead: they fail (the bug).
#include "gen_harness.h"

#include <bit>
#include <cmath>
#include <cstring>
#include <map>
#include <memory>
#include <set>
#include <string>
#include <vector>

#include "../chars/notinstalled.h"
#include "../chars/rowblocks.h"
#include "../ports/book_cards.h"
#include "../ports/framestep.h"
#include "looks_fakes.h"

#define DECL(n) extern "C" REX_FUNC(n);
#define HELPERS(X) \
  X(__savegprlr_17) X(__restgprlr_17) X(__savegprlr_19) X(__restgprlr_19) X(__savegprlr_22) X(__restgprlr_22) \
  X(__savegprlr_23) X(__restgprlr_23) X(__savegprlr_24) X(__restgprlr_24) X(__savefpr_24) X(__restfpr_24)     \
  X(__savefpr_27) X(__restfpr_27) X(__savefpr_28) X(__restfpr_28)
HELPERS(DECL)
DECL(sub_82222A60) DECL(sub_82223348) DECL(sub_8223D138) DECL(sub_82249098) DECL(sub_822491D0) DECL(sub_822496B8)
DECL(sub_82371AF8) DECL(sub_823D2280) DECL(sub_823D2520) DECL(sub_823D31C8) DECL(sub_823DA4F8) DECL(sub_823DB1D8)
DECL(sub_823DC188) DECL(sub_823DC200) DECL(sub_823FED60) DECL(sub_82401180) DECL(sub_824021F8) DECL(sub_82441B70)
DECL(sub_82441B00) DECL(sub_82441CB0) DECL(sub_82441D88) DECL(sub_8245CCE8) DECL(sub_8245CD58) DECL(sub_825FC4B0) DECL(sub_825FC588)
DECL(sub_82616180) DECL(sub_826166D8) DECL(sub_82655E60)
DECL(sub_823FF120) DECL(sub_8245CDD8) DECL(sub_8245C6E8)
DECL(net_count) DECL(net_member) DECL(net_state)
#include "gen/book_cards.inc"

// the ports (book_cards.cpp built with HOD_PORT_TEST)
DECL(sub_823FFFE0) DECL(sub_82400140) DECL(sub_82401228) DECL(sub_823FF438) DECL(sub_823FFBF0)

namespace bc = hod::bookcards;
namespace ch = hod::chars;
using gen_harness::GuestMem;
using gen_harness::NewContext;

#define CHECK(c) EXPECT(c, "%s", #c)

namespace {

constexpr u32 kTable = 0x70000000, kStore = 0x70001000, kMost = 400;
constexpr u32 kSlot = 0x71000000, kBook = 0x71000100, kRoot = 0x71001000, kNet = 0x71002000, kMembers = 0x71003000;
constexpr u32 kHeap = 0x72000000, kHeapSize = 0x100000;
constexpr u32 kStack = 0x7F000000, kStackSize = 0x40000;
constexpr u32 kVt = 0x90000000;
constexpr u32 kCards = 6;

struct World {
  GuestMem m;
  u32 next = kHeap;
  std::map<u32, u32> live;             // address -> size
  std::map<u32, std::string> bodies;   // a live body -> its path
  std::map<u32, int> stepped;          // a body -> steps since the last Update
  std::vector<std::string> log;
  std::vector<u32> drawn;              // the bodies the last draw drew
};
World* g_w = nullptr;

void Log(const std::string& s) { g_w->log.push_back(s); }
void LogRegs(const char* name, PPCContext& ctx, int n) {
  char buf[128];
  const u32 r[3] = {ctx.r3.u32, ctx.r4.u32, ctx.r5.u32};
  int k = std::snprintf(buf, sizeof buf, "%s", name);
  for (int i = 0; i < n; ++i) k += std::snprintf(buf + k, sizeof buf - k, " %08X", r[i]);
  Log(buf);
}

std::string PathOf(u32 id) { return "data/opd/player/p_ch" + std::to_string(id) + ".opd"; }

// Characters 1-11 and 16, then run ids
std::vector<u32> Ids(u32 count) {
  std::vector<u32> v = {1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 16};
  for (u32 n = 0; v.size() < count; ++n) v.push_back(ch::RunIdAt(n));
  return v;
}

void Setup(World& w, const std::vector<u32>& ids) {
  GuestMem& m = w.m;
  m.Map(0, 0x1000);  // (the original's draw at position 22 reads and writes here: see TestFault)
  m.Map(0x82100000, 0x100000);
  m.Map(0x828F0000, 0x70000);
  m.Map(kTable, 0x1000 + kMost * ch::kRecBytes);
  m.Map(kSlot, 0x4000);
  m.Map(kHeap, kHeapSize);
  m.Map(kStack, kStackSize);
  m.W32(0x821030C4, 0x3F800000);  // the body's constants (sub_823FF120's f31, f30)
  m.W32(0x821C67C8, 0x40000000);
  m.W32(ch::kTableGlobal, kTable);
  m.W32(kTable + ch::kBegin, kStore);
  m.W32(kTable + ch::kEnd, kStore + u32(ids.size()) * ch::kRecBytes);
  for (size_t i = 0; i < ids.size(); ++i) {
    const u32 r = kStore + u32(i) * ch::kRecBytes;
    m.W32(r, ids[i]);
    const std::string path = PathOf(ids[i]);
    std::memcpy(m.base() + r + 517, path.c_str(), path.size() + 1);
  }
  m.W32(0x8291D950, kSlot);   // the book's background holder (-9904): the slot -> the cards' column
  m.W32(0x8291D954, kRoot);   // (-9900): the sprites the draws take (+428..440)
  m.W32(kRoot, kRoot + 0x100);
  for (u32 o = 428; o <= 440; o += 4) m.W32(kRoot + 0x100 + o, kRoot + 0x800 + o);
  m.W32(ch::kGameData + 4, 254);
  m.W8(ch::kGameData + 4038, 1);  // a local game
}

PPCFunc* Resolve(u32 a) {
  if (a == kVt + 52) return &net_count;
  if (a == kVt + 124) return &net_member;
  if (a == kVt + 104) return &net_state;
  return nullptr;
}

u32 g_members = 0;
u32 g_own_member = 0;

struct Fns {
  PPCFunc *ctor, *update, *dtor, *draw, *draw_lobby;
};
const Fns kGen = {&gen_sub_823FFFE0, &gen_sub_82400140, &gen_sub_82401228, &gen_sub_823FF438, &gen_sub_823FFBF0};
const Fns kPort = {&sub_823FFFE0, &sub_82400140, &sub_82401228, &sub_823FF438, &sub_823FFBF0};

void Run(World& w, PPCFunc* f, u32 r3, double f1 = 1.0, double f2 = 2.0, u32 r4 = 0) {
  g_w = &w;
  PPCContext c = NewContext(kStack + kStackSize - 0x1000);
  c.r3.u64 = r3;
  c.r4.u64 = r4;
  c.f1.f64 = f1;
  c.f2.f64 = f2;
  f(c, w.m.base());
}

u32 Card(World& w, u32 i) { return w.m.R32(w.m.R32(kBook + 4 + 4 * i)); }

// Before the fix: the fork's update (the wide current character) with the game's own draws
const Fns kBefore = {&sub_823FFFE0, &sub_82400140, &sub_82401228, &gen_sub_823FF438, &gen_sub_823FFBF0};

void Make(World& w, const Fns& f) {
  w.live[kSlot] = 4, w.live[kBook] = 60;  // (their maker's allocations: the title's update)
  Run(w, f.ctor, kBook);
  w.m.W32(kSlot, kBook);
}
// The page opens (sub_82401300 with mode 1 or 2) and one update of the cards
void Open(World& w, u32 mode) {
  for (u32 i = 0; i < kCards; ++i) w.m.W8(Card(w, i) + 85, 1), w.m.W32(Card(w, i) + 108, mode);
  w.m.W32(kBook + 28, mode);
}
void Update(World& w, const Fns& f) {
  w.stepped.clear();
  Run(w, f.update, kBook, 1.0);
}
std::vector<u32> Draw(World& w, PPCFunc* draw, u32 card) {
  w.drawn.clear();
  Run(w, draw, card, 100.0, 50.0);
  return w.drawn;
}

void TestStock() {
  auto a = std::make_unique<World>(), b = std::make_unique<World>();
  const std::vector<u32> ids = Ids(12);
  for (World* w : {a.get(), b.get()}) {
    const Fns& f = w == a.get() ? kGen : kPort;
    ch::ResetCurrent();
    Setup(*w, ids);
    Make(*w, f);
    for (u32 mode = 1; mode <= 2; ++mode) {
      Open(*w, mode);
      for (u32 id : ids) {
        ch::SetCurrentId(w->m.base(), ch::kGameData, id);
        Update(*w, f);
        for (u32 i = 0; i < kCards; ++i) {
          Draw(*w, f.draw, Card(*w, i));
          Draw(*w, f.draw_lobby, Card(*w, i));
        }
      }
    }
  }
  // (the new words are in the original's guard: put back before its blocks are compared)
  for (u32 i = 0; i < kCards; ++i) {
    const u32 c = Card(*b, i);
    CHECK(c == Card(*a, i));
    CHECK(b->m.R32(c + bc::kOwnFace) == 0 && b->m.R32(c + bc::kLookPath) == 0);
    for (u32 o = bc::kStockCardBytes; o < bc::kCardBytes; o += 4) b->m.W32(c + o, a->m.R32(c + o));
  }
  CHECK(a->log.size() > 1000);
  CHECK(a->log == b->log);
  CHECK(GuestMem::FirstDiff(a->m, b->m, kHeap, kHeapSize) == 0);
  CHECK(GuestMem::FirstDiff(a->m, b->m, kSlot, 0x4000) == 0);
  a->log.clear(), b->log.clear();
  for (u32 i = 0; i < kCards; ++i) bc::Init(b->m.base(), Card(*b, i));
  Run(*a, kGen.dtor, 0);
  Run(*b, kPort.dtor, 0);
  CHECK(a->log == b->log);
  CHECK(a->live.empty() && b->live.empty());
  CHECK(b->m.R32(0x8291D950) == 0);
}

// The card shows the character of `position`: its draws draw that character's body, set up as a stock one.
void CheckShown(World& w, const Fns& f, u32 card, u32 position, const std::vector<u32>& ids) {
  EXPECT(w.m.R32(card + bc::kCardPosition) == position, "position %u: the card has %u", position,
         w.m.R32(card + bc::kCardPosition));
  for (PPCFunc* draw : {f.draw, f.draw_lobby}) {
    const std::vector<u32> d = Draw(w, draw, card);
    const auto it = d.size() == 1 ? w.bodies.find(d[0]) : w.bodies.end();
    EXPECT(it != w.bodies.end() && it->second == PathOf(ids[position]), "position %u: drew %zu bodies, the first at %08X (%s)",
           position, d.size(), d.empty() ? 0 : d[0], it == w.bodies.end() ? "no body" : it->second.c_str());
    if (it == w.bodies.end()) continue;
    const u32 stock = w.m.R32(card + 4 * 15);
    for (const u32 o : {20u, 40u, 44u, 88u, 100u, 104u, 108u, 120u})
      EXPECT(w.m.R32(d[0] + o) == w.m.R32(stock + o), "position %u: body +%u", position, o);
    CHECK(w.m.R8(d[0] + 28) == 1);
    CHECK(w.m.R8(d[0] + 86) == 0xFF && w.m.R8(d[0] + 87) == 0xFF);
  }
}

void TestMany(const Fns& f) {
  const std::vector<u32> ids = Ids(kMost);
  auto w = std::make_unique<World>();
  ch::ResetCurrent();
  Setup(*w, ids);
  Make(*w, f);
  const size_t stock_live = w->live.size();
  for (u32 mode = 1; mode <= 2; ++mode) {
    Open(*w, mode);
    // forward, then jumps between far apart ones (and back below 16)
    std::vector<u32> order;
    for (u32 p = 0; p < kMost; ++p) order.push_back(p);
    for (u32 p = 0; p < 60; ++p) order.push_back((p * 137 + 11) % kMost);
    for (u32 p : order) {
      ch::SetCurrentId(w->m.base(), ch::kGameData, ids[p]);
      Update(*w, f);
      CheckShown(*w, f, Card(*w, 0), p, ids);
      Update(*w, f);  // (the same character again: the same body, stepped once)
      CheckShown(*w, f, Card(*w, 0), p, ids);
      for (const auto& [body, n] : w->stepped) EXPECT(n == 1, "position %u: a body stepped %d times", p, n);
      EXPECT(w->stepped.size() == w->bodies.size() - 1 /* the book's own */, "position %u: %zu of %zu bodies stepped", p,
             w->stepped.size(), w->bodies.size());
      EXPECT(w->live.size() == stock_live + (p >= 16 ? 1 : 0), "position %u: %zu live objects", p, w->live.size());
      if (g_fail > 20) return;
    }
  }
  // a lobby: six members, each another character
  w->m.W8(ch::kGameData + 4038, 0);
  w->m.W32(0x829034E0 + 32, kNet);
  w->m.W32(kNet, kNet + 0x100);
  w->m.W32(kNet + 0x100 + 52, kVt + 52);
  w->m.W32(kNet + 0x100 + 124, kVt + 124);
  w->m.W32(kNet + 0x100 + 104, kVt + 104);
  g_members = kCards;
  for (u32 mode = 1; mode <= 2; ++mode) {
    Open(*w, mode);
    for (u32 round = 0; round < 40; ++round) {
      u32 own = 0;
      for (u32 i = 0; i < kCards; ++i) {
        const u32 p = (round * 31 + i * 61) % kMost;
        own += p >= 16;
        ch::PutWideByte(w->m.base(), kMembers + 40 * i + 1, ids[p], ch::Narrow::kId);
      }
      Update(*w, f);
      for (u32 i = 0; i < kCards; ++i) CheckShown(*w, f, Card(*w, i), (round * 31 + i * 61) % kMost, ids);
      EXPECT(w->live.size() == stock_live + own, "lobby round %u: %zu live objects", round, w->live.size());
      if (g_fail > 20) return;
    }
  }
  Run(*w, f.dtor, 0);
  EXPECT(w->live.empty(), "%zu objects left after the book was freed", w->live.size());
  g_members = 0;
}

// The card draws the body of this look in its base color.
void CheckLook(World& w, u32 card, const hod::chars::looks::Look& l, int line) {
  for (PPCFunc* draw : {kPort.draw, kPort.draw_lobby}) {
    const std::vector<u32> d = Draw(w, draw, card);
    const bool one = d.size() == 1 && w.bodies.count(d[0]);
    EXPECT(one && w.bodies[d[0]] == looks_fakes::PathOf(l), "line %d: the look's body is not drawn", line);
    if (one) EXPECT(w.m.R8(d[0] + 84) == 0 && w.m.R8(d[0] + 85) == l.base, "line %d: row %u", line, w.m.R8(d[0] + 85));
  }
  EXPECT(w.m.R32(card + bc::kCardColor) == l.base, "line %d: the card's color", line);
}

void TestLooks() {
  namespace lf = looks_fakes;
  namespace lk = hod::chars::looks;
  const std::vector<u32> ids = Ids(40);
  auto w = std::make_unique<World>();
  ch::ResetCurrent();
  Setup(*w, ids);
  Make(*w, kPort);
  const size_t stock_live = w->live.size();
  lf::PathsAt(kRoot + 0xD00);
  const lk::Look a = lf::Make(1, ids[2], 3), b = lf::Make(2, ids[2], 6), m = lf::Make(3, ids[30], 5);
  lf::Install({a, b, m});
  auto wear = [&](const lk::Look& l) { lf::g_local = std::make_shared<const lk::Look>(l); };
  // offline: this PC's player, on the status page
  Open(*w, 1);
  const u32 card = Card(*w, 0);
  ch::SetCurrentId(w->m.base(), ch::kGameData, ids[2]);
  Update(*w, kPort);
  CheckShown(*w, kPort, card, 2, ids);
  wear(a);
  Update(*w, kPort);
  CheckLook(*w, card, a, __LINE__);
  CHECK(w->live.size() == stock_live + 1);
  Update(*w, kPort);  // (the same look: the same body, stepped once)
  CheckLook(*w, card, a, __LINE__);
  for (const auto& [body, n] : w->stepped) EXPECT(n == 1, "a body stepped %d times", n);
  wear(b);
  Update(*w, kPort);
  CheckLook(*w, card, b, __LINE__);
  CHECK(w->live.size() == stock_live + 1);
  ch::SetCurrentId(w->m.base(), ch::kGameData, ids[30]);  // another character: not that one's look
  Update(*w, kPort);
  CheckShown(*w, kPort, card, 30, ids);
  wear(m);
  Update(*w, kPort);
  CheckLook(*w, card, m, __LINE__);
  lf::g_local = nullptr;
  Update(*w, kPort);
  CheckShown(*w, kPort, card, 30, ids);
  CHECK(w->live.size() == stock_live + 1);
  ch::SetCurrentId(w->m.base(), ch::kGameData, ids[2]);
  Update(*w, kPort);
  CheckShown(*w, kPort, card, 2, ids);
  CHECK(w->live.size() == stock_live);
  const u32 at = lf::g_path_at;  // a look whose path can't be made: the character's own body
  lf::g_path_at = 0;
  const lk::Look none = lf::Make(9, ids[2], 4);
  wear(none);
  Update(*w, kPort);
  CheckShown(*w, kPort, card, 2, ids);
  lf::g_path_at = at;
  // a session: members 0-5 (2 is this PC's), each card follows its member
  w->m.W8(ch::kGameData + 4038, 0);
  w->m.W32(0x829034E0 + 32, kNet);
  w->m.W32(kNet, kNet + 0x100);
  w->m.W32(kNet + 0x100 + 52, kVt + 52);
  w->m.W32(kNet + 0x100 + 124, kVt + 124);
  w->m.W32(kNet + 0x100 + 104, kVt + 104);
  g_members = kCards;
  g_own_member = 2;
  for (u32 i = 0; i < kCards; ++i) ch::PutWideByte(w->m.base(), kMembers + 40 * i + 1, ids[2], ch::Narrow::kId);
  wear(b);
  lk::SetMember(0, a.uuid);
  lk::SetMember(1, b.uuid);
  lk::SetMember(2, a.uuid);  // (this PC's own: what it wears itself counts)
  lk::SetMember(3, m.uuid);  // another character's look
  for (u32 mode = 1; mode <= 2; ++mode) {
    Open(*w, mode);
    Update(*w, kPort);
    CheckLook(*w, Card(*w, 0), a, __LINE__);
    CheckLook(*w, Card(*w, 1), b, __LINE__);
    CheckLook(*w, Card(*w, 2), b, __LINE__);
    for (u32 i = 3; i < kCards; ++i) CheckShown(*w, kPort, Card(*w, i), 2, ids);
    CHECK(w->live.size() == stock_live + 3);
  }
  ch::PutWideByte(w->m.base(), kMembers + 40 * 3 + 1, ids[30], ch::Narrow::kId);  // member 3 becomes that character
  lk::SetMember(1, a.uuid);                                                       // member 1 picks another look
  lk::ForgetMember(0);
  Update(*w, kPort);
  CheckShown(*w, kPort, Card(*w, 0), 2, ids);
  CheckLook(*w, Card(*w, 1), a, __LINE__);
  CheckLook(*w, Card(*w, 3), m, __LINE__);
  CHECK(w->live.size() == stock_live + 3);
  Run(*w, kPort.dtor, 0);
  EXPECT(w->live.empty(), "%zu objects left after the book was freed", w->live.size());
  g_members = 0;
  g_own_member = 0;
  lf::Reset();
}

// A member whose character isn't here (chars/notinstalled.h), a color of his own and a look said: his card is what the game itself
// makes of a character without a record: Axe Armor's body, color 0, the flag +116. The cards beside it, and himself once
// he takes a character that is here, are as ever.
void TestNotInstalled() {
  const std::vector<u32> ids = Ids(40);
  constexpr u32 kAxe = 11;  // (his place in Ids)
  hod::ids::Uuid u;
  u.b[0] = 0xC4;
  const u32 number = ch::notinstalled::NumberFor(u);
  for (const bool original : {true, false}) {  // (the game's own answer to an id without a record, then ours to the number)
    const Fns& f = original ? kBefore : kPort;
    const u32 character = original ? 0x1F : number;
    auto w = std::make_unique<World>();
    ch::ResetCurrent();
    Setup(*w, ids);
    Make(*w, f);
    w->m.W8(ch::kGameData + 4038, 0);
    w->m.W32(0x829034E0 + 32, kNet);
    w->m.W32(kNet, kNet + 0x100);
    w->m.W32(kNet + 0x100 + 52, kVt + 52);
    w->m.W32(kNet + 0x100 + 124, kVt + 124);
    w->m.W32(kNet + 0x100 + 104, kVt + 104);
    g_members = kCards;
    g_own_member = 2;
    for (u32 i = 0; i < kCards; ++i) {
      ch::PutWideByte(w->m.base(), kMembers + 40 * i + 1, i == 3 ? character : ids[2], ch::Narrow::kId);
      w->m.W8(kMembers + 40 * i + 2, 5);
    }
    for (u32 mode = 1; mode <= 2; ++mode) {
      Open(*w, mode);
      Update(*w, f);
      const u32 card = Card(*w, 3);
      CheckShown(*w, f, card, kAxe, ids);
      EXPECT(w->m.R32(card + bc::kCardColor) == 0 && w->m.R8(card + 116) == 1, "mode %u: color %u, flag %u", mode,
             w->m.R32(card + bc::kCardColor), w->m.R8(card + 116));
      CheckShown(*w, f, Card(*w, 4), 2, ids);
      EXPECT(w->m.R32(Card(*w, 4) + bc::kCardColor) == 5 && w->m.R8(Card(*w, 4) + 116) == 0, "mode %u: another's card", mode);
    }
    ch::PutWideByte(w->m.base(), kMembers + 40 * 3 + 1, ids[1], ch::Narrow::kId);
    Update(*w, f);
    CheckShown(*w, f, Card(*w, 3), 1, ids);
    EXPECT(w->m.R32(Card(*w, 3) + bc::kCardColor) == 5 && w->m.R8(Card(*w, 3) + 116) == 0, "his own again");
    Run(*w, f.dtor, 0);
    g_members = 0;
    g_own_member = 0;
  }
}

// What crashed: the original reads the card's position (+88) as the body of position 22.
void TestFault() {
  const std::vector<u32> ids = Ids(40);
  auto w = std::make_unique<World>();
  ch::ResetCurrent();
  Setup(*w, ids);
  Make(*w, kBefore);
  Open(*w, 1);
  ch::SetCurrentId(w->m.base(), ch::kGameData, ids[22]);
  Update(*w, kBefore);
  const std::vector<u32> d = Draw(*w, kBefore.draw, Card(*w, 0));
  CHECK(d.size() == 1 && d[0] == 22);  // (the null page is mapped here; in the game it is the access violation at 0x16)
  ch::SetCurrentId(w->m.base(), ch::kGameData, ids[23]);
  Update(*w, kBefore);
  CHECK(Draw(*w, kBefore.draw, Card(*w, 0)).empty());  // (23 reads the colour, 0: no body, no crash)
}

}  // namespace

// A block is freed: it was live, and nothing wrote past its end.
void Freed(uint8_t* base, u32 a) {
  const auto it = g_w->live.find(a);
  EXPECT(it != g_w->live.end(), "free of %08X, which is not live", a);
  if (it == g_w->live.end()) return;
  for (u32 i = it->second; a >= kHeap && i < ((it->second + 15) & ~15u) + 16; ++i)
    EXPECT(base[a + i] == 0xCD, "a write at +%u of the %u bytes at %08X", i, it->second, a);
  g_w->live.erase(it);
}

#define FAKE(n) extern "C" REX_FUNC(n)
#define GEN_HELPER(n) FAKE(n) { gen_##n(ctx, base); }
HELPERS(GEN_HELPER)
FAKE(sub_823FF120) { gen_sub_823FF120(ctx, base); }
FAKE(sub_8245CDD8) { gen_sub_8245CDD8(ctx, base); }
// (as the game's hook, chars_game.cpp: a character that isn't here has Axe Armor's record)
FAKE(sub_8245C6E8) {
  if (ch::IsStandInId(ctx.r3.u32)) ctx.r3.s64 = ch::TablePositionOf(base, ctx.r3.u32);
  else gen_sub_8245C6E8(ctx, base);
}
FAKE(sub_82223348) { ctx.r3.u64 = ch::kGameData; }
FAKE(sub_825FC4B0) {
  const u32 size = ctx.r4.u32, a = g_w->next;
  // (the freed blocks are not used again: a stale pointer stays visible; the space is for the whole test)
  // (with a guard: Freed; a card takes the room of the original's, so both worlds' blocks have the same addresses)
  const u32 room = size == bc::kCardBytes ? bc::kStockCardBytes : size;
  g_w->next += ((room + 15) & ~15u) + 32;
  Log("alloc " + std::to_string(size == bc::kCardBytes ? bc::kStockCardBytes : size));
  if (g_w->next > kHeap + kHeapSize) {
    std::printf("FAIL: the test's heap is full\n");
    std::exit(1);
  }
  std::memset(base + a, 0xCD, g_w->next - a);
  g_w->live[a] = size;
  ctx.r3.u64 = a;
}
FAKE(sub_825FC588) {
  LogRegs("free", ctx, 1);
  Freed(base, ctx.r3.u32);
}
FAKE(sub_823D2280) {
  const std::string path = reinterpret_cast<const char*>(base + ctx.r4.u32);
  Log("body " + path);
  std::memset(base + ctx.r3.u32, 0, 188);
  g_w->bodies[ctx.r3.u32] = path;
}
FAKE(sub_82222A60) {
  LogRegs("delete", ctx, 1);
  Freed(base, ctx.r3.u32);
  EXPECT(g_w->bodies.erase(ctx.r3.u32) == 1, "delete of %08X, which is no body", ctx.r3.u32);
}
FAKE(sub_823D2520) {
  LogRegs("step", ctx, 1);
  ++g_w->stepped[ctx.r3.u32];
}
FAKE(sub_823D31C8) {
  LogRegs("draw body", ctx, 2);
  g_w->drawn.push_back(ctx.r3.u32);
}
FAKE(sub_82249098) {  // the card's name string (28 bytes): empty
  LogRegs("string", ctx, 2);
  std::memset(base + ctx.r3.u32, 0, 28);
  REX_STORE_U32(ctx.r3.u32 + 24, 15);
}
FAKE(sub_82441B00) { ctx.r3.u64 = g_own_member; }
FAKE(sub_82441B70) {}  // (the n-th shown member is member n)
FAKE(sub_824021F8) {
  LogRegs("member", ctx, 2);
  ctx.r3.u64 = kMembers + 40 * ctx.r4.u32;
}
FAKE(net_count) { ctx.r3.u64 = g_members; }
FAKE(net_member) { ctx.r3.u64 = 0; }
FAKE(net_state) { ctx.r3.u64 = 0; }
FAKE(sub_8245CCE8) { ctx.r3.u64 = 0; }
FAKE(sub_8245CD58) { ctx.r3.u64 = 0; }
FAKE(sub_826166D8) { ctx.r3.u64 = 0; }
#define LOGONLY(n, a) \
  FAKE(n) { LogRegs(#n, ctx, a); }
LOGONLY(sub_8223D138, 0) LOGONLY(sub_822491D0, 1) LOGONLY(sub_822496B8, 1)
LOGONLY(sub_82371AF8, 3) LOGONLY(sub_823DA4F8, 2) LOGONLY(sub_823DB1D8, 1) LOGONLY(sub_823DC188, 2)
LOGONLY(sub_823DC200, 2) LOGONLY(sub_823FED60, 1) LOGONLY(sub_82401180, 3) LOGONLY(sub_82441CB0, 1)
LOGONLY(sub_82441D88, 1) LOGONLY(sub_82616180, 1) LOGONLY(sub_82655E60, 1)

// A stray access stops the test with its guest address and the last call before it.
LONG WINAPI OnFault(EXCEPTION_POINTERS* e) {
  const auto at = e->ExceptionRecord->ExceptionInformation[1];
  std::printf("FAIL: a fault at guest address %llX, after \"%s\"\n",
              g_w ? (unsigned long long)(at - reinterpret_cast<uintptr_t>(g_w->m.base())) : 0ull,
              g_w && !g_w->log.empty() ? g_w->log.back().c_str() : "");
  std::fflush(stdout);
  return EXCEPTION_EXECUTE_HANDLER;
}

// The brightness of a card that is not chosen: x0.75 a frame of 60, whatever the frame rate is (framestep.h).
void TestEase() {
  float at60 = 0;
  for (int fps : {60, 30, 120, 144, 240}) {
    auto w = std::make_unique<World>();
    ch::ResetCurrent();
    Setup(*w, Ids(12));
    Make(*w, kPort);
    for (auto [a, v] : {std::pair{0x821030C4u, 0.0f}, {0x82102FDCu, 1.0f}, {0x82103380u, 0.75f}}) w->m.W32(a, std::bit_cast<u32>(v));
    for (u32 i = 0; i < kCards; ++i) w->m.W8(Card(*w, i) + 84, 1), w->m.W32(Card(*w, i) + 80, std::bit_cast<u32>(100.0f));
    hod::framestep::SetOriginalStepNow(fps == 60);
    for (int i = 0; i < fps / 6; ++i) Run(*w, kPort.update, kBook, 1.0 / fps);  // a sixth of a second
    hod::framestep::SetOriginalStepNow(true);
    const float left = std::bit_cast<float>(w->m.R32(Card(*w, 0) + 80));
    if (fps == 60) at60 = left;
    EXPECT(std::fabs(at60 - 100 * std::pow(0.75f, 10.0f)) < 1e-3f, "60 FPS: %g left of 100", at60);
    EXPECT(std::fabs(left - at60) < 1e-3f, "%d FPS: %g left of 100, at 60 FPS %g", fps, left, at60);
  }
}

int main(int argc, char** argv) {
  gen_harness::g_resolve = &Resolve;
  SetUnhandledExceptionFilter(&OnFault);
  const bool before = argc > 1 && std::string(argv[1]) == "before";
  hod::framestep::SetOriginalStepNow(true);  // the frame rate setting 60: the update's own steps
  if (!before) TestStock();
  TestFault();
  TestMany(before ? kBefore : kPort);
  if (!before) TestLooks(), TestNotInstalled();
  if (!before) TestEase();
  std::printf("test_book_cards: %s\n", g_fail ? "FAILED" : "OK");
  return g_fail ? 1 : 0;
}
