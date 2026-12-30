// openhod: chapter numbers and stage list positions past 255 in the game's one-byte fields (T-recomp-fork-nolimit-chapters;
// chars/wide_sites.py CHAPTER_SITES, chars/current.h Narrow::kChapter / kStage; HoD Tools OPENHOD_NOLIMIT_CHAPTERS.md §4).
//
// The bytes' rules, then ports of chars_wide_gen.cpp on a stage list of 400 (every callee a fake, but the list's two lookups):
//   822244B0  the boot's resume: the save's last chapter -> the list position
//   824033C8  the lobby's settings page: its chapter kept, its count of stages
//   82422420  the rankings page: the position held inside the list
//   824077B8's and the others' edits are the same three kinds; that each edit is where it belongs is the generators' check,
//   that a port is the game's own function for up to 255 is portfuzz's.
#include "gen_harness.h"

#include <cstring>

#include "../chars/current.h"

#define CHECK(x) EXPECT(x, "%s:%d: %s", __FILE__, __LINE__, #x)

namespace ch = hod::chars;
using ch::Narrow;
using gen_harness::GuestMem;
using gen_harness::NewContext;

namespace {
constexpr u32 kImage = 0x82000000, kImageSize = 0xA00000, kStack = 0x7F000000, kStackSize = 0x100000;
constexpr u32 kObj = 0x70000000, kObjSize = 0x10000;
constexpr u32 kMgr = 0x82840000, kList = 0x82841000, kRecs = 0x82850000, kLobby = kObj + 0x4000;
constexpr u32 kStagePos = ch::kGameData + 4035, kLastChapter = ch::kGameData + 18196;

u32 L32(const u8* b, u32 a) { return ch::current_detail::L32(b, a); }
// the game's lookups (825926B0 number -> position, -1: none; 82592710 position -> number, 0: none)
u32 PositionOf(u8* b, u32 number) {
  const u32 n = ch::StageListCount(b);
  for (u32 i = 0; i < n; ++i)
    if (L32(b, L32(b, kList + 4 * i)) == number) return i;
  return 0xFFFFFFFFu;
}
u32 NumberAt(u8* b, u32 pos) { return pos < ch::StageListCount(b) ? L32(b, L32(b, kList + 4 * pos)) : 0; }

void Fake(const char* name, PPCContext& ctx, u8* base) {
  if (!std::strncmp(name, "__save", 6) || !std::strncmp(name, "__rest", 6)) return;
  if (!std::strcmp(name, "sub_82223348")) ctx.r3.u64 = ch::kGameData;
  else if (!std::strcmp(name, "sub_825926B0")) ctx.r3.s64 = i32(PositionOf(base, ctx.r3.u32));
  else if (!std::strcmp(name, "sub_82592710")) ctx.r3.u64 = NumberAt(base, ctx.r3.u32);
  else if (!std::strcmp(name, "sub_82225238")) ctx.r3.u64 = 1;  // (the chapter is open)
  else ctx.r3.u64 = 0;
}
}  // namespace

#define CALLEE(n) \
  extern "C" REX_FUNC(n) { Fake(#n, ctx, base); }
#define PORTED(n) extern "C" REX_FUNC(n);
#include "gen/chars_wide_callees.h"
CALLEE(sub_82441518)  // (chapter_unlocks.cpp's send)
#undef CALLEE
#undef PORTED
#include "../survivalarena.h"
#include "../ports/host_form.h"
#include "form_ports.inc"  // (chapters_gen.cpp's 824033C8)

namespace {
extern "C" REX_FUNC(openhod_test_indirect) { (void)base, ctx.r3.u64 = 0; }

struct World {
  GuestMem m;
  explicit World(u32 stages) {
    m.Map(0, 0x100000), m.Map(kImage, kImageSize), m.Map(kStack, kStackSize), m.Map(kObj, kObjSize);
    m.W32(ch::kStageManager, kMgr);
    m.W32(kMgr + ch::kStagesBegin, kList), m.W32(kMgr + ch::kStagesEnd, kList + 4 * stages);
    for (u32 i = 0; i < stages; ++i) m.W32(kList + 4 * i, kRecs + 0x98 * i), m.W32(kRecs + 0x98 * i, NumberOf(i));
    m.W32(ch::kGameData + 19228, kLobby);
    ch::ForgetCurrent();
  }
  static u32 NumberOf(u32 pos) { return 2 * pos + 1; }  // (1, 3, ... 799: a number is never its position)
  u8* b() { return m.base(); }
  void Run(PPCFunc* f, u32 r3 = kObj) {
    PPCContext c = NewContext(kStack + kStackSize - 0x1000);
    c.r3.u64 = r3, c.r4.u64 = kObj + 0x200;
    f(c, b());
  }
};

void TestRules() {
  World w(400);
  u8* b = w.b();
  const u32 a = kObj + 7;
  const auto put = [&](u32 v, Narrow k) { ch::PutWideByte(b, a, v, k); };
  const auto is = [&](u32 v, u8 byte) { return ch::GetWideByte(b, a) == v && b[a] == byte; };
  put(200, Narrow::kChapter); CHECK(is(200, 200));
  put(601, Narrow::kChapter); CHECK(is(601, 1));       // (installed: position 300)
  put(600, Narrow::kChapter); CHECK(is(600 & 255, 600 & 255));  // (no such chapter: what the game's stb leaves)
  put(300, Narrow::kStage); CHECK(is(300, 0xFF));
  put(400, Narrow::kStage); CHECK(is(400, 0xFF));      // (the count, or the last position + 1)
  put(401, Narrow::kStage); CHECK(is(401 & 255, 401 & 255));
  put(0xFFFFFFFFu, Narrow::kStage); CHECK(is(ch::kNoStage, 0xFF));
  put(255, Narrow::kStage); CHECK(is(255, 255));       // (a real position here, not "none")
  put(300, Narrow::kStage), b[a] = 12; CHECK(is(12, 12));      // (stock code wrote the byte: the byte is the answer)
  b[a] = 0xFF; CHECK(is(255, 255));                     // (and what was kept is gone)
  ch::KeepWideByte(b, a, 5000, Narrow::kChapter); CHECK(is(5000, 1));  // (known by its UUID, the list not asked)
  ch::ForgetWideByte(a); CHECK(is(1, 1));
  World s(200);  // a list of up to 255: everything as the game has it
  ch::PutWideByte(s.b(), a, 0xFFFFFFFFu, Narrow::kStage);
  CHECK(ch::GetWideByte(s.b(), a) == 255 && s.b()[a] == 255);
  s.m.W32(ch::kStageManager, 0);  // (no list yet)
  ch::PutWideByte(s.b(), a, 300, Narrow::kChapter);
  CHECK(ch::GetWideByte(s.b(), a) == (300 & 255) && ch::StageListCount(s.b()) == 0 && !ch::StageListHas(s.b(), 1));
}

void TestBoot() {
  for (u32 pos : {0u, 100u, 126u, 127u, 128u, 255u, 256u, 300u, 399u}) {
    World w(400);
    ch::KeepWideByte(w.b(), kLastChapter, World::NumberOf(pos), Narrow::kChapter);
    w.Run(&sub_822244B0);
    CHECK(ch::GetWideByte(w.b(), kStagePos) == pos);
    CHECK(ch::GetWideByte(w.b(), kLastChapter) == World::NumberOf(pos));
  }
  World w(400);  // a level that is gone: the list's first
  ch::KeepWideByte(w.b(), kLastChapter, 900, Narrow::kChapter);
  w.Run(&sub_822244B0);
  CHECK(ch::GetWideByte(w.b(), kStagePos) == 0 && ch::GetWideByte(w.b(), kLastChapter) == 1);
}

void TestLobbyPage() {
  for (u32 stages : {50u, 255u, 256u, 400u}) {
    World w(stages);
    const u32 number = World::NumberOf(stages - 1);
    ch::PutWideByte(w.b(), kLobby + 2356, number, Narrow::kChapter);
    w.Run(&port_sub_824033C8);
    CHECK(ch::GetWideByte(w.b(), kLobby + 2356) == number);
    CHECK(ch::GetWideByte(w.b(), kObj + 165) == stages);  // (a byte: 256 stages were none)
  }
}

void TestClamp() {
  for (u32 pos : {0u, 254u, 255u, 256u, 399u}) {
    World w(400);
    ch::PutWideByte(w.b(), kStagePos, pos, Narrow::kStage);
    w.Run(&sub_82422420);
    CHECK(ch::GetWideByte(w.b(), kStagePos) == pos);
  }
  World w(400);
  ch::PutWideByte(w.b(), kStagePos, 0xFFFFFFFFu, Narrow::kStage);  // (nothing found: the last one, as with a short list)
  w.Run(&sub_82422420);
  CHECK(ch::GetWideByte(w.b(), kStagePos) == 399);
}
}  // namespace

int main() {
  std::setvbuf(stdout, nullptr, _IONBF, 0);
  gen_harness::g_resolve = [](u32) -> PPCFunc* { return &openhod_test_indirect; };
  TestRules();
  TestBoot();
  TestLobbyPage();
  TestClamp();
  std::printf(g_fail ? "test_chapters_wide: %d FAILED\n" : "test_chapters_wide: ok\n", g_fail);
  return g_fail != 0;
}
