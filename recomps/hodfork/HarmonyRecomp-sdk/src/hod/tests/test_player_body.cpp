// openhod: a player's body file in a stage (src/hod/ports/player_body.cpp, chars/looks_stage.h): the ports of sub_82448330
// and sub_824481B0 against the game's originals with no look (the same calls, registers and bytes), then the path, the
// drive and the allocated copy with one, the whip, and who wears what (members, this PC's own, the stand-in character).
// The two weapon techniques that name Alucard's body by a fixed path (sub_825723E8, sub_82556198): the same as the
// originals without a look or for another character's shot, the look's body for its own player's.
#include "gen_harness.h"

#include <memory>
#include <string>
#include <vector>

#include "../chars/current.h"
#include "looks_fakes.h"

#define DECL(n) extern "C" REX_FUNC(n);
DECL(__savegprlr_27) DECL(__restgprlr_27) DECL(sub_823D2280) DECL(sub_825FC4B0) DECL(sub_825FC588)
DECL(sub_82448330) DECL(sub_824481B0) DECL(sub_825723E8) DECL(sub_82556198) DECL(sub_82483720)
#include "gen/player_body.inc"

namespace lk = hod::chars::looks;
namespace lf = looks_fakes;
using gen_harness::GuestMem;
using gen_harness::NewContext;

#define CHECK(c) EXPECT(c, "%s", #c)

namespace {

constexpr u32 kTable = 0x70000000, kList = 0x70000100, kPlayers = 0x70001000, kCtrl = 0x70008000, kVtable = 0x70008100;
constexpr u32 kPackages = 0x70009000, kRecords = 0x70009100, kAnswer = 0x7000A000, kPaths = 0x7000B000;
constexpr u32 kHeap = 0x71000000, kHeapSize = 0x10000, kStack = 0x7F000000, kStackSize = 0x10000;
constexpr u32 kPlayerSize = 0xC00, kFnPath = 0x90000000, kFnPackage = 0x90000004;

struct World {
  GuestMem m;
  u32 next = kHeap;
  std::vector<std::string> log;
};
World* g_w = nullptr;
bool g_packaged = false;  // the character's files are in its package (entries 147 and 152's flag)

std::string Str(u32 a) { return reinterpret_cast<const char*>(g_w->m.base() + a); }
void Text(World& w, u32 a, const char* s) { std::memcpy(w.m.base() + a, s, std::strlen(s) + 1); }
u32 Player(u32 slot) { return kPlayers + slot * kPlayerSize; }

std::unique_ptr<World> Make() {
  auto w = std::make_unique<World>();
  GuestMem& m = w->m;
  m.Map(0, 0x1000);            // (a package past the list: the game reads its drive at address 0)
  m.Map(0x821C0000, 0x40000);  // the colon's and the skeleton's strings
  m.Map(0x82100000, 0x10000);
  m.Map(0x828F0000, 0x10000);
  m.Map(0x8291D000, 0x1000);
  m.Map(kTable, 0x10000);
  m.Map(kHeap, kHeapSize);
  m.Map(kStack, kStackSize);
  m.W32(0x821030C4, 0x3F800000);
  Text(*w, 0x821E1920, ":");  // lis -32226, +6432
  Text(*w, 0x821E91F8, "update:skeleton.opd");
  m.W32(0x8291D968, kTable);
  m.W32(kTable + 20, kList);
  m.W32(0x8291D9D4, kPackages);
  m.W32(kPackages + 4, kRecords);
  m.W32(kPackages + 8, kRecords + 2 * 36);
  Text(*w, kRecords, "package07");
  Text(*w, kRecords + 36, "package12");
  m.W32(kCtrl, kVtable);
  m.W32(kVtable + 608, kFnPath);
  m.W32(kVtable + 588, kFnPackage);
  Text(*w, kAnswer, "data/opd/player/soma/p_soma.opd");
  Text(*w, kAnswer + 0x80, "data/opd/player/soma/p_whip.opd");
  for (u32 s = 0; s < 6; ++s) {
    m.W32(kList + 4 * s, 0x1000 + s);
    m.W32(Player(s) + 4, 0x1000 + s);
    m.W32(Player(s) + 2332, 1);
    m.W32(Player(s) + 2340, kCtrl);
    m.W32(Player(s) + 2344, s % 3);  // (2: past the packages, an empty drive)
  }
  return w;
}

PPCContext Run(World& w, PPCFunc* f, u32 player, u32 r4) {
  g_w = &w;
  PPCContext c = NewContext(kStack + kStackSize - 0x400);
  c.r3.u64 = player;
  c.r4.u64 = r4;
  f(c, w.m.base());
  return c;
}

// The original and the port on two equal worlds
void Same(u32 slot, u32 r4) {
  auto a = Make(), b = Make();
  for (int which = 0; which < 2; ++which) {
    if (slot == 5) a->m.W32(Player(slot) + 2332, 0), b->m.W32(Player(slot) + 2332, 0);
    const PPCContext ca = Run(*a, which ? &gen_sub_824481B0 : &gen_sub_82448330, Player(slot), r4);
    const PPCContext cb = Run(*b, which ? &sub_824481B0 : &sub_82448330, Player(slot), r4);
    EXPECT(std::memcmp(&ca, &cb, sizeof ca) == 0, "slot %u r4 %u: the registers differ", slot, r4);
  }
  CHECK(!a->log.empty() && a->log == b->log);
  for (auto [at, size] : {std::pair{kTable, 0xB000u}, {kHeap, kHeapSize}, {kStack, kStackSize}})
    EXPECT(GuestMem::FirstDiff(a->m, b->m, at, size) == 0, "slot %u r4 %u: memory differs at %08X", slot, r4,
           GuestMem::FirstDiff(a->m, b->m, at, size));
}

void TestStock() {
  for (const bool packaged : {false, true}) {
    g_packaged = packaged;
    for (u32 slot = 0; slot < 6; ++slot)
      for (u32 r4 = 0; r4 < 2; ++r4) Same(slot, r4);
  }
}

std::string BodyOf(World& w, PPCFunc* make, u32 slot) {
  w.log.clear();
  Run(w, make, Player(slot), 0);
  for (const auto& l : w.log)
    if (l.rfind("sprite ", 0) == 0) return l.substr(7);  // (the first: the body, then the skeleton)
  return "";
}

void TestLooks() {
  const lk::Look red = lf::Make(1, 2, 3), blue = lf::Make(2, 2, 5);
  lf::Install({red, blue});
  for (const bool packaged : {false, true}) {
    g_packaged = packaged;
    auto w = Make();
    lf::PathsAt(kPaths);
    lk::ClearPlayers();
    lk::SetPlayer(1, std::make_shared<const lk::Look>(red));
    lk::SetPlayer(4, std::make_shared<const lk::Look>(blue));
    CHECK(BodyOf(*w, &sub_82448330, 1) == lf::PathOf(red));
    CHECK(BodyOf(*w, &sub_82448330, 4) == lf::PathOf(blue));
    CHECK(BodyOf(*w, &sub_82448330, 0) == std::string(packaged ? "package07:" : "") + "data/opd/player/soma/p_soma.opd");
    // the copy: allocated, not the shared string; the whip is the character's own
    const PPCContext body = Run(*w, &sub_824481B0, Player(1), 0);
    CHECK(body.r3.u32 >= kHeap && body.r3.u32 < kHeap + kHeapSize && Str(body.r3.u32) == lf::PathOf(red));
    const PPCContext whip = Run(*w, &sub_824481B0, Player(1), 1);
    CHECK(Str(whip.r3.u32) == std::string(packaged ? "package12:" : "") + "data/opd/player/soma/p_whip.opd");
    // a path that can't be made: the character's own
    lf::g_path_at = 0;
    lk::SetPlayer(3, std::make_shared<const lk::Look>(lf::Make(9, 2, 1)));
    CHECK(BodyOf(*w, &sub_82448330, 3) == std::string(packaged ? "package07:" : "") + "data/opd/player/soma/p_soma.opd");
    // a player in no slot, and no list
    g_w = w.get();
    w->m.W32(Player(1) + 4, 0x7777);
    CHECK(lk::SlotOf(w->m.base(), Player(1)) == -1 && lk::PlayerBody(w->m.base(), Player(1)) == 0);
    w->m.W32(kTable + 20, 0);
    CHECK(lk::SlotOf(w->m.base(), Player(4)) == -1);
  }
  lf::Reset();
}

// A member whose custom palette isn't here when the stage starts
void TestLate() {
  g_packaged = false;
  auto w = Make();
  u8* base = w->m.base();
  lf::PathsAt(kPaths);
  lk::Look late = lf::Make(4, 4, 5);
  late.uuid = lf::CustomN(4), late.runtime = true;
  const lk::Look mod = lf::Make(5, 4, 2);
  lf::Install({});
  lk::StageBegin();
  lk::SetMember(7, late.uuid);
  CHECK(!lk::AnyLate());
  CHECK(lk::StageMember(base, 1, 7, false, 3, 4, 5) == 5 && !lk::PlayerLook(1) && lk::AnyLate());
  CHECK(lk::Lates().size() == 1 && lk::Lates()[0].slot == 1 && lk::Lates()[0].look == late.uuid && lk::Lates()[0].base == 5 &&
        lk::Lates()[0].character == lf::Uuid100(4));
  const std::string body = "package02:late/1", own = "data/opd/player/soma/p_soma.opd";
  CHECK(BodyOf(*w, &sub_82448330, 1) == body && BodyOf(*w, &sub_82448330, 0) == own);
  CHECK(Str(Run(*w, &sub_824481B0, Player(1), 0).r3.u32) == body);
  // its colors came: the slot wears the look, and later copies of the body take the same file
  lk::LateColored(lk::Lates()[0]);
  CHECK(!lk::PlayerLook(1));  // (not published yet)
  lf::Install({late});
  lk::LateColored(lk::Lates()[0]);
  CHECK(lk::PlayerLook(1) && lk::PlayerLook(1)->uuid == late.uuid && BodyOf(*w, &sub_824481B0, 1).empty());
  CHECK(Str(Run(*w, &sub_824481B0, Player(1), 0).r3.u32) == body && lk::AnyLate());
  // the next stage: they are here from the start, and nobody is late
  const uint64_t number = lk::Lates()[0].number;
  lk::StageBegin();
  CHECK(!lk::AnyLate() && lk::Lates().empty());
  CHECK(lk::StageMember(base, 1, 7, false, 3, 4, 5) == 5 && lk::PlayerLook(1) && !lk::AnyLate());
  lf::Install({});
  // not late: this PC's own, a mod's look, a character not here, the stand-in, an own color
  lf::g_local = nullptr;
  lk::SetMember(8, mod.uuid);
  lk::StageMember(base, 0, 7, true, 1, 4, 5), lk::StageMember(base, 2, 8, false, 3, 4, 5);
  lk::StageMember(base, 3, 7, false, 0xFFFFFFFFu, 4, 5), lk::StageMember(base, 4, 7, false, 3, 16, 5);
  lk::StageMember(base, 5, 9, false, 3, 4, 5);
  CHECK(!lk::AnyLate());
  lk::StageMember(base, 1, 7, false, 3, 4, 5);
  CHECK(lk::Lates().size() == 1 && lk::Lates()[0].number > number);
  // its pair can't be made: the character's own body, and nothing waits any more
  lf::PathsAt(0);
  CHECK(BodyOf(*w, &sub_82448330, 1) == own && !lk::AnyLate());
  lk::StageBegin();
  lf::Reset();
}

void TestWho() {
  auto w = Make();
  u8* base = w->m.base();
  lf::PathsAt(kPaths);
  const lk::Look red = lf::Make(1, 2, 3), blue = lf::Make(2, 4, 5), axe = lf::Make(3, 16, 2);
  lf::Install({red, blue, axe});
  lf::g_local = std::make_shared<const lk::Look>(red);
  lk::SetMember(7, blue.uuid);
  lk::SetMember(8, lf::UuidN(999));
  lk::SetMember(9, axe.uuid);
  // (slot, member, own, position, character, color): this PC's own member ignores what a message said
  lk::SetMember(5, blue.uuid);
  CHECK(lk::StageMember(base, 0, 5, true, 1, 2, 6) == 3 && lk::PlayerLook(0)->uuid == red.uuid);
  CHECK(lk::StageMember(base, 1, 0x107, false, 3, 4, 6) == 5 && lk::PlayerLook(1)->uuid == blue.uuid);
  CHECK(lk::StageRow(1, 0) == 5 && lk::StageRow(2, 6) == 6);
  CHECK(lk::StageMember(base, 1, 7, false, 3, 2, 6) == 6 && !lk::PlayerLook(1));   // another character's look
  CHECK(lk::StageMember(base, 2, 8, false, 3, 4, 1) == 1 && !lk::PlayerLook(2));   // not installed
  CHECK(lk::StageMember(base, 3, 9, false, 11, 16, 1) == 1 && !lk::PlayerLook(3));  // character 16
  CHECK(lk::StageMember(base, 4, 7, false, 0xFFFFFFFFu, 4, 1) == 1 && !lk::PlayerLook(4));  // a character not here
  CHECK(lk::StageMember(base, 5, 5, true, 1, 4, 7) == 7 && !lk::PlayerLook(5));    // own, as another character
  lk::StageBegin();
  CHECK(!lk::PlayerLook(0) && lk::StageRow(0, 4) == 4);
  lf::Reset();
}

// ---- the two techniques: a shot whose owner's handle is at +164 ----
constexpr u32 kShot = 0x7000C000, kTechBody = 0x821F0FE8, kTechSword = 0x821F0FC8;
constexpr const char* kAlucard = "data/opd/player/aru/p_aru_00.opd";

// A world whose characters answer Alucard's body; the techniques name it in capitals, as a fixed path may
std::unique_ptr<World> MakeAlucard() {
  auto w = Make();
  Text(*w, kAnswer, kAlucard);
  Text(*w, kTechSword, "P_ARSW00.OPD");
  Text(*w, kTechBody, "DATA/OPD/PLAYER/ARU/P_ARU_00.OPD");
  return w;
}

// The shot of the player in `slot` (a handle that is no player's for -1) runs `f`; what it loaded, in order
std::vector<std::string> Shot(World& w, PPCFunc* f, int slot, u64* r30 = nullptr) {
  w.log.clear();
  w.m.W32(kShot + 164, slot < 0 ? 0x7777 : 0x1000 + u32(slot));
  const PPCContext c = Run(w, f, kShot, 0);
  if (r30) *r30 = c.r30.u64;
  std::vector<std::string> loads;
  for (const auto& l : w.log)
    if (l.rfind("load ", 0) == 0 || l.rfind("sprite ", 0) == 0) loads.push_back(l);
  return loads;
}

// The original and the port on two equal worlds, for the shot of `slot`
void SameShot(PPCFunc* gen, PPCFunc* port, int slot, const char* what) {
  auto a = MakeAlucard(), b = MakeAlucard();
  lf::PathsAt(0);  // (no look's path is written into either world)
  // (the bodies made first: the slots' files are noted)
  for (u32 s = 0; s < 6; ++s) Run(*a, &sub_82448330, Player(s), 0), Run(*b, &sub_82448330, Player(s), 0);
  a->log.clear(), b->log.clear();
  for (World* w : {a.get(), b.get()}) w->m.W32(kShot + 164, slot < 0 ? 0x7777 : 0x1000 + u32(slot));
  const PPCContext ca = Run(*a, gen, kShot, 0);
  const PPCContext cb = Run(*b, port, kShot, 0);
  EXPECT(std::memcmp(&ca, &cb, sizeof ca) == 0, "%s: the registers differ", what);
  EXPECT(!a->log.empty() && a->log == b->log, "%s: the calls differ", what);
  for (auto [at, size] : {std::pair{kTable, 0x10000u}, {kHeap, kHeapSize}, {kStack, kStackSize}})
    EXPECT(GuestMem::FirstDiff(a->m, b->m, at, size) == 0, "%s: memory differs at %08X", what,
           GuestMem::FirstDiff(a->m, b->m, at, size));
}

void TestTechniques() {
  const lk::Look red = lf::Make(1, 2, 3), blue = lf::Make(2, 2, 5);
  lf::Install({red, blue});
  const std::string look = "load " + lf::PathOf(red), stock = "load DATA/OPD/PLAYER/ARU/P_ARU_00.OPD";
  for (const bool packaged : {false, true}) {
    g_packaged = packaged;
    // no look: exactly the game's
    lk::ClearPlayers();
    SameShot(&gen_sub_825723E8, &sub_825723E8, 1, "punch, no look");
    SameShot(&gen_sub_82556198, &sub_82556198, 1, "sword, no look");
    // slot 1 wears a look: its shots load the look's body; slot 0's and a stranger's keep the game's
    lk::ClearPlayers();
    lk::SetPlayer(1, std::make_shared<const lk::Look>(red));
    SameShot(&gen_sub_825723E8, &sub_825723E8, 0, "punch, another player's shot");
    SameShot(&gen_sub_82556198, &sub_82556198, -1, "sword, no player's shot");
    auto w = MakeAlucard();
    lf::PathsAt(kPaths);
    Run(*w, &sub_82448330, Player(1), 0);  // (the body: the file of slot 1's character is noted)
    CHECK(lk::PlayerFile(1) == kAlucard);
    u64 r30 = 1;
    auto loads = Shot(*w, &sub_825723E8, 1);
    CHECK(loads.size() == 1 && loads[0] == look + " 75");
    loads = Shot(*w, &sub_82556198, 1, &r30);
    CHECK(loads.size() == 3 && loads[0] == look + " 18" && loads[1] == "load P_ARSW00.OPD 3" &&
          loads[2] == "sprite " + lf::PathOf(red));
    CHECK(w->m.R32(kShot + 412) != 0 && r30 == 0);  // (the sprite kept; r30 restored)
    CHECK(Shot(*w, &sub_825723E8, 0) == std::vector<std::string>{stock + " 75"});
    // the shot's player is another character (Soma's Kaiser Knuckle): the technique's own file, not his look's body
    Text(*w, kAnswer, "data/opd/player/soma/p_soma.opd");
    Run(*w, &sub_82448330, Player(1), 0);
    CHECK(lk::PlayerFile(1) == "data/opd/player/soma/p_soma.opd");
    CHECK(Shot(*w, &sub_825723E8, 1) == std::vector<std::string>{stock + " 75"});
    // no file noted for the slot (a new stage), or a look whose path can't be made: the game's
    Text(*w, kAnswer, kAlucard);
    lk::ClearPlayers();
    lk::SetPlayer(1, std::make_shared<const lk::Look>(red));
    CHECK(Shot(*w, &sub_825723E8, 1) == std::vector<std::string>{stock + " 75"});
    Run(*w, &sub_82448330, Player(1), 0);
    lf::g_path_at = 0;
    lk::SetPlayer(1, std::make_shared<const lk::Look>(lf::Make(9, 2, 1)));
    CHECK(Shot(*w, &sub_825723E8, 1) == std::vector<std::string>{stock + " 75"});
  }
  CHECK(lk::FileKey("package07:Data\\OPD/P.opd") == "data/opd/p.opd" && lk::FileKey("x.OPD") == "x.opd");
  lf::Reset();
}

}  // namespace

extern "C" REX_FUNC(__savegprlr_27) { gen___savegprlr_27(ctx, base); }
extern "C" REX_FUNC(__restgprlr_27) { gen___restgprlr_27(ctx, base); }
extern "C" REX_FUNC(sub_825FC4B0) {
  g_w->log.push_back("alloc " + std::to_string(ctx.r4.u32));
  ctx.r3.u64 = g_w->next;
  g_w->next += ((ctx.r4.u32 + 15) & ~15u) + 16;
}
extern "C" REX_FUNC(sub_825FC588) { g_w->log.push_back("free " + std::to_string(ctx.r3.u32)); }
extern "C" REX_FUNC(sub_823D2280) { g_w->log.push_back("sprite " + Str(ctx.r4.u32)); }
extern "C" REX_FUNC(sub_82483720) {  // a sprite of the file r4, clip r5, for the object r3: made
  g_w->log.push_back("load " + Str(ctx.r4.u32) + " " + std::to_string(ctx.r5.u32));
  ctx.r3.u64 = 1;
}
extern "C" REX_FUNC(body_path) {  // entry 152: r4 the flag byte, r5 which
  base[ctx.r4.u32] = g_packaged;
  ctx.r3.u64 = kAnswer + (ctx.r5.u32 ? 0x80 : 0);
}
extern "C" REX_FUNC(body_package) { ctx.r3.u64 = 0x100u | u32(g_packaged); }  // entry 147 (a byte)

PPCFunc* Resolve(u32 a) { return a == kFnPath ? &body_path : a == kFnPackage ? &body_package : nullptr; }

int main() {
  gen_harness::g_resolve = &Resolve;
  TestStock();
  TestLooks();
  TestLate();
  TestWho();
  TestTechniques();
  std::printf("test_player_body: %s\n", g_fail ? "FAILED" : "PASS");
  return g_fail ? 1 : 0;
}
