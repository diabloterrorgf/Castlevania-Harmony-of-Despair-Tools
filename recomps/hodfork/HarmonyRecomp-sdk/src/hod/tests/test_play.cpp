// openhod: direct play, offline (src/hod/play/play.h, play_game.cpp built with HOD_PORT_TEST).
//
// The request's life and checks; resolving a chapter (number, stage name, shared number, unknown UUID) and a
// character; then the entries on a fake guest memory with fake game functions: the cold start (logos skipped, the
// title's Start for player 1, the title's end turned into the Single Player scene on the stage start page, the
// controller's start), a refused chapter (the main menu opens as stock), an online title, the warm path (main menu
// Single Player row, Single Player page "Start the Game" with the lobby), restart in a stage (the task's own end with
// reason 0, the controller waiting for the unload, then the stage start page), a base build.
#include "gen_harness.h"

#include <string>
#include <vector>

#include "../chars/chars.h"
#include "../chars/rowblocks.h"
#include "../ids/ids_game.h"
#include "../nextchapter/nextchapter.h"
#include "../play/play.h"
#include "../play/play_game.h"

using namespace hod;
namespace hp = hod::play;

namespace {

int g_play_fail = 0;
#define CHECK(c)                                                      \
  do {                                                                \
    if (!(c)) {                                                       \
      std::printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #c);        \
      g_play_fail++;                                                       \
    }                                                                 \
  } while (0)

gen_harness::GuestMem* g_mem = nullptr;
std::vector<std::string> g_log;
std::vector<std::string> g_calls;

constexpr u32 kGs = 0x82933588;
constexpr u32 kSlotMgr = 0x8291D9C8, kSlotChars = 0x8291D968, kSlotBook = 0x8291D954, kSlotBg = 0x8291D950;
constexpr u32 kHeap = 0x40000000;
constexpr u32 kMgr = kHeap + 0x0000, kList = kHeap + 0x1000, kEntries = kHeap + 0x2000, kNames = kHeap + 0x3000;
constexpr u32 kChars = kHeap + 0x4000, kCharRecs = kHeap + 0x5000;
constexpr u32 kBookPtr = kHeap + 0x8000, kBook = kHeap + 0x9000, kBgPtr = kHeap + 0xA000, kBg = kHeap + 0xA100;
constexpr u32 kSeq = kHeap + 0xB000, kTitle = kHeap + 0xC000, kScene3 = kHeap + 0xD000;
constexpr u32 kMmHandler = kHeap + 0xE000, kMmPage = kHeap + 0xE400, kMmAnim = kHeap + 0xE800;
constexpr u32 kSpHandler = kHeap + 0xF000, kSpPage = kHeap + 0xF400, kSpAnim = kHeap + 0xF800;
constexpr u32 kCtl = kHeap + 0x10000, kTask = kHeap + 0x11000;
constexpr u32 kStack = 0x70100000;

u8* B() { return g_mem->base(); }

struct StageDef {
  u32 chapter;
  const char* name;
};

void SetStages(const std::vector<StageDef>& stages) {
  g_mem->W32(kSlotMgr, kMgr);
  g_mem->W32(kMgr + 204, kList);
  g_mem->W32(kMgr + 208, kList + 4 * u32(stages.size()));
  for (size_t i = 0; i < stages.size(); i++) {
    const u32 e = kEntries + u32(i) * 0x40, n = kNames + u32(i) * 0x20;
    g_mem->W32(kList + 4 * u32(i), e);
    g_mem->W32(e, stages[i].chapter);
    g_mem->W32(e + 0x10, n);
    std::memset(B() + n, 0, 0x20);
    std::memcpy(B() + n, stages[i].name, std::strlen(stages[i].name));
  }
}

void SetCharacters(const std::vector<u32>& ids) {
  g_mem->W32(kSlotChars, kChars);
  g_mem->W32(kChars + 4, kCharRecs);
  g_mem->W32(kChars + 8, kCharRecs + 808 * u32(ids.size()));
  for (size_t i = 0; i < ids.size(); i++) g_mem->W32(kCharRecs + 808 * u32(i), ids[i]);
}

void Fresh() {
  static gen_harness::GuestMem* mem = nullptr;
  delete mem;
  mem = new gen_harness::GuestMem();
  g_mem = mem;
  g_mem->Map(0x82100000, 0x10000);
  g_mem->Map(0x82900000, 0x40000);
  g_mem->Map(kHeap, 0x20000);
  g_mem->Map(kStack - 0x10000, 0x20000);
  const float speed = 1.5f;
  u32 u;
  std::memcpy(&u, &speed, 4);
  g_mem->W32(0x821030C8, u);
  g_mem->W32(kSlotBook, kBookPtr);
  g_mem->W32(kBookPtr, kBook);
  g_mem->W32(kSlotBg, kBgPtr);
  g_mem->W32(kBgPtr, kBg);
  SetStages({{1, "stage01"}, {2, "stage02"}, {32, "stage31_99"}, {5, "stage05"}, {5, "stage05_dlc"}});
  SetCharacters({1, 2, 7});
  g_mem->W8(kGs + 4033, 1);   // (the title's default character)
  g_mem->W32(kMgr + 12, 0xFFFFFFFFu);
  g_log.clear();
  g_calls.clear();
  hp::ResetForTest();
}

PPCContext Ctx(u32 r3, u32 r4 = 0) {
  PPCContext c{};
  c.r1.u64 = kStack;
  c.r3.u64 = r3;
  c.r4.u64 = r4;
  return c;
}

bool Called(const std::string& what) {
  for (const auto& c : g_calls)
    if (c == what) return true;
  return false;
}

}  // namespace

namespace hod::play {
void TestLogSink(const std::string& line) {
  g_log.push_back(line);
  std::printf("  log: %s\n", line.c_str());
}
}  // namespace hod::play

// ---- fake game functions
extern "C" {
REX_FUNC(__imp__sub_8247F370) { g_calls.push_back("logos"); }
REX_FUNC(__imp__sub_8247F3D8) {
  g_calls.push_back("child_done " + std::to_string(int32_t(ctx.r4.u32)));
  const u32 self = ctx.r3.u32;
  if (int32_t(ctx.r4.u32) == -1) {
    REX_STORE_U32(self + 72, 1);   // (title)
  } else if (REX_LOAD_U32(self + 72) == 1 && ctx.r4.u32 == 0) {
    REX_STORE_U32(self + 72, 2);   // (main menu)
  }
}
REX_FUNC(__imp__sub_824802F8) { g_calls.push_back("title"); }
REX_FUNC(sub_8247F528) {
  g_calls.push_back("scene " + std::to_string(ctx.r3.u32));
  ctx.r3.u64 = ctx.r3.u32 == 3 ? kScene3 : 0;
}
REX_FUNC(sub_825CBC20) { g_calls.push_back("attach"); }
REX_FUNC(sub_82223E18) { REX_STORE_U8(kGs + 4038, ctx.r3.u32 != 0 ? 1 : 0); }
int g_signed_in = 1;   // (the fake sign-in answer: TestWaits)
REX_FUNC(sub_82655E68) { ctx.r3.u64 = u64(g_signed_in); }
REX_FUNC(sub_82223C30) { REX_STORE_U32(kGs + 4, ctx.r3.u32); }
REX_FUNC(sub_8245C6E8) {
  const u32 id = ctx.r3.u32;
  const u32 first = REX_LOAD_U32(kChars + 4), last = REX_LOAD_U32(kChars + 8);
  u32 pos = 0;
  for (u32 p = first; p < last; p += 808, pos++)
    if (REX_LOAD_U32(p) == id) break;
  ctx.r3.u64 = pos;
}
REX_FUNC(sub_823DCA50) { g_calls.push_back("anim " + std::to_string(int(ctx.f1.f64 * 10))); }
REX_FUNC(sub_823DC270) { g_calls.push_back("sound " + std::to_string(ctx.r3.u32)); }
REX_FUNC(sub_82400CF0) { ctx.r3.u64 = 0; }
REX_FUNC(sub_8245CFA0) { g_calls.push_back("end_flags"); }
REX_FUNC(sub_82401300) { g_calls.push_back("bg " + std::to_string(ctx.r3.u32)); }
REX_FUNC(__imp__sub_8243DEE8) { g_calls.push_back("mm"); }
REX_FUNC(__imp__sub_8243CE40) { g_calls.push_back("sp"); }
// The controller: state 3 with page 34 active makes the stage task (state 4); state 5 opens page 37 (state 2)
REX_FUNC(__imp__sub_8247F938) {
  const u32 c = ctx.r3.u32;
  const u32 st = REX_LOAD_U32(c + 8);
  if (st == 3 && REX_LOAD_U32(kBook + 920) == 34) REX_STORE_U32(c + 8, 4);
  if (st == 5) {
    REX_STORE_U8(kBook + 917, 1);
    REX_STORE_U32(kBook + 920, 37);
    REX_STORE_U32(c + 8, 2);
  }
  ctx.r3.u64 = 1;
}
REX_FUNC(__imp__sub_82479998) { g_calls.push_back("task"); }
int g_saving = 0;
bool g_press_b = false, g_guest = false;
int g_went_on = 0;
REX_FUNC(sub_82445228) { ctx.r3.u64 = g_press_b && ctx.r3.u32 == 14 ? 1 : 0; }
constexpr u32 kHandles = kHeap + 0x12000, kPlayer = kHeap + 0x13000, kStats = kHeap + 0x14000;
REX_FUNC(sub_8245CD58) { ctx.r3.u64 = ctx.r3.u32 == 0x77 ? kPlayer : 0; }
REX_FUNC(sub_8259E438) { ctx.r3.u64 = u64(g_saving); }
// The results page: state 7 writes the next page and starts the switch, once
REX_FUNC(__imp__sub_8241E600) {
  const u32 d = ctx.r3.u32, page = REX_LOAD_U32(d + 336);
  if (REX_LOAD_U32(d + 352) == 0 && REX_LOAD_U32(d + 348)) REX_STORE_U32(d + 352, 7);   // (its time is up)
  if (REX_LOAD_U32(d + 352) != 7 || REX_LOAD_U8(page + 153)) return;
  const u32 menus = REX_LOAD_U8(kGs + 4038) ? 40 : g_guest ? 13 : 12;
  REX_STORE_U8(page + 153, 1);
  REX_STORE_U32(page + 136, menus);
  REX_STORE_U32(page + 140, 0);
}
REX_FUNC(sub_8241E600);
REX_FUNC(__imp__sub_8241EAF8) { if (REX_LOAD_U32(ctx.r3.u32)) REX_STORE_U8(REX_LOAD_U32(ctx.r3.u32) + 14, 0); }
REX_FUNC(sub_8241EAF8);
// (the entries under test)
REX_FUNC(sub_8247F370);
REX_FUNC(sub_824802F8);
REX_FUNC(sub_8247F3D8);
REX_FUNC(sub_8243DEE8);
REX_FUNC(sub_8243CE40);
REX_FUNC(sub_8247F938);
REX_FUNC(sub_82479998);
}

static void TestRequests() {
  std::printf("== requests and checks\n");
  hp::ResetForTest();
  hp::Request r;
  CHECK(hp::Check(r) == "no chapter");
  r.chapter = "32";
  CHECK(hp::Check(r).empty());
  r.difficulty = 2;
  CHECK(!hp::Check(r).empty());
  r.difficulty = 1;
  r.character = "abc";
  CHECK(!hp::Check(r).empty());
  r.character = "0";
  CHECK(!hp::Check(r).empty());
  r.character = "288";  // (a mod character's number)
  CHECK(hp::Check(r).empty());
  r.character = "7";
  CHECK(hp::Check(r).empty());
  r.character = "01234567-89ab-cdef-0123-456789abcdef";
  CHECK(hp::Check(r).empty());
  hp::Request restart;
  restart.kind = hp::Request::Kind::kRestart;
  CHECK(hp::Check(restart).empty());

  CHECK(hp::Current().phase == hp::Phase::kNone);
  CHECK(!hp::AnyWaiting());
  const uint64_t a = hp::Post(r);
  CHECK(hp::AnyWaiting());
  const uint64_t b = hp::Post(r);   // (replaces a)
  CHECK(b == a + 1);
  CHECK(!hp::Advance(a, hp::Phase::kMenu));
  CHECK(hp::Advance(b, hp::Phase::kMenu));
  CHECK(hp::Current().phase == hp::Phase::kMenu);
  CHECK(hp::Advance(b, hp::Phase::kStarted, "x"));
  CHECK(!hp::AnyWaiting());
  CHECK(!hp::Advance(b, hp::Phase::kStarting));   // (done)
  CHECK(!hp::Refuse(b, "late"));
  const uint64_t c = hp::Post(r);
  CHECK(hp::Refuse(c, "no"));
  CHECK(hp::Current().phase == hp::Phase::kRefused && hp::Current().detail == "no");
  CHECK(!hp::AnyWaiting());

  uint32_t n = 0;
  CHECK(hp::ParseCount("32", &n) && n == 32);
  CHECK(!hp::ParseCount("", &n) && !hp::ParseCount("-1", &n) && !hp::ParseCount("3a", &n) &&
        !hp::ParseCount("1234567", &n));

  const std::vector<hp::Stage> list = {{1, "stage01"}, {32, "stage31_99"}, {5, "a"}, {5, "b"}};
  std::string why;
  CHECK(hp::ResolveStage(list, "32", nullptr, &why) == 1);
  CHECK(hp::ResolveStage(list, "stage01", nullptr, &why) == 0);
  CHECK(hp::ResolveStage(list, "5", nullptr, &why) == -1 && why.find("shared") != std::string::npos);
  CHECK(hp::ResolveStage(list, "b", nullptr, &why) == 3);
  CHECK(hp::ResolveStage(list, "9", nullptr, &why) == -1);
  CHECK(hp::ResolveStage(list, "nope", nullptr, &why) == -1);
  const std::string u = "01234567-89ab-cdef-0123-456789abcdef";
  CHECK(hp::ResolveStage(list, u, nullptr, &why) == -1 && why.find("not installed") != std::string::npos);
  auto chapter32 = [](const std::string&, uint32_t* ch) {
    *ch = 32;
    return true;
  };
  CHECK(hp::ResolveStage(list, u, chapter32, &why) == 1);
  CHECK(hp::ResolveStage({}, "1", nullptr, &why) == -1);
  CHECK(hp::ResolveCharacter({1, 2, 7}, "7", nullptr, &why) == 7);
  CHECK(hp::ResolveCharacter({1, 2, 7}, "3", nullptr, &why) == 0);
  CHECK(hp::ResolveCharacter({1, 2, 7, 0x120, 0x220}, "544", nullptr, &why) == 0x220);
  CHECK(hp::ResolveCharacter({1, 2, 7, 0x120}, "289", nullptr, &why) == 0);
  CHECK(hp::ResolveCharacter({1, 2, 7}, u, nullptr, &why) == 0);
}

static void TestColdStart() {
  std::printf("== cold start: launch request for chapter 32, character 7, hard\n");
  Fresh();
  hp::Arm(true, false, {"32", "7", "hard"});
  CHECK(hp::Current().phase == hp::Phase::kPending && hp::Current().request.launch);
  // the sequencer's enter: no logos, the title (child done -1)
  PPCContext c = Ctx(kSeq);
  sub_8247F370(c, B());
  CHECK(!Called("logos"));
  CHECK(Called("child_done -1"));
  CHECK(g_mem->R32(kSeq + 72) == 1);
  // the title in state 0: stock only
  g_mem->W32(kTitle + 72, 0);
  c = Ctx(kTitle);
  sub_824802F8(c, B());
  CHECK(g_mem->R32(kTitle + 72) == 0);
  // state 2 with a message box open (manager +40 == -2): the title waits
  g_mem->W32(kTitle + 72, 2);
  g_mem->W32(0x8291D8EC, kHeap + 0x1F000);
  g_mem->W32(kHeap + 0x1F000 + 40, 0xFFFFFFFEu);
  c = Ctx(kTitle);
  sub_824802F8(c, B());
  CHECK(g_mem->R32(kTitle + 72) == 2 && hp::Current().phase == hp::Phase::kPending);
  g_mem->W32(kHeap + 0x1F000 + 40, 0);
  g_mem->W32(0x8291D8EC, 0);
  // state 2: Start for player 1
  g_mem->W32(kTitle + 72, 2);
  g_mem->W32(kGs + 4, 0xFF);
  c = Ctx(kTitle);
  sub_824802F8(c, B());
  CHECK(g_mem->R32(kTitle + 72) == 3 && g_mem->R32(kTitle + 76) == 7 && g_mem->R32(kGs + 4) == 0);
  CHECK(c.r1.u64 == kStack);
  // the title's end: book asked for page 39, child done (state 1, result 0)
  g_mem->W8(kBook + 917, 1);
  g_mem->W32(kBook + 920, 39);
  g_calls.clear();
  c = Ctx(kSeq, 0);
  sub_8247F3D8(c, B());
  CHECK(!Called("child_done 0"));
  CHECK(Called("scene 3") && Called("attach"));
  CHECK(g_mem->R32(kSeq + 72) == 3);
  CHECK(g_mem->R32(kBook + 920) == 34);
  CHECK(g_mem->R8(kGs + 4035) == 2 && g_mem->R8(kGs + 4036) == 1 && g_mem->R8(kGs + 4033) == 7 &&
        g_mem->R8(kGs + 4032) == 2 && g_mem->R8(kGs + 4038) == 1 && g_mem->R32(kGs + 4024) == 0);
  CHECK(hp::Current().phase == hp::Phase::kStarting);
  // the controller: state 3 on page 34 -> 4
  g_mem->W32(kCtl + 8, 3);
  c = Ctx(kCtl);
  sub_8247F938(c, B());
  CHECK(hp::Current().phase == hp::Phase::kStarted);
  CHECK(hp::Current().detail.find("stage31_99") != std::string::npos);
  // one-shot: a later title end is stock
  g_mem->W32(kSeq + 72, 1);
  g_calls.clear();
  c = Ctx(kSeq, 0);
  sub_8247F3D8(c, B());
  CHECK(Called("child_done 0"));
}

// A mod character by UUID, with more characters installed than a byte can number: its run id and its table position
// reach the game wide (chars/current.h), and a later request without a character keeps it.
static void TestModCharacter() {
  std::printf("== cold start: a mod character by UUID, its table position past 255\n");
  namespace ch = hod::chars;
  Fresh();
  constexpr u32 kMods = 300, kManyRecs = 0x48000000;
  g_mem->Map(kManyRecs, 808 * 320);
  std::vector<u32> ids = {1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 16};
  for (u32 n = 0; n < kMods; n++) ids.push_back(ch::kBuildIdFirst + n);
  g_mem->W32(kChars + 4, kManyRecs);
  g_mem->W32(kChars + 8, kManyRecs + 808 * u32(ids.size()));
  g_mem->W32(kChars + 12, kManyRecs + 808 * 320);
  for (size_t i = 0; i < ids.size(); i++) g_mem->W32(kManyRecs + 808 * u32(i), ids[i]);
  auto uuid = [](u32 n) {
    ids::Uuid u{};
    u.b[0] = 0xEE, u.b[6] = 0x40, u.b[8] = 0x80, u.b[14] = u8(n >> 8), u.b[15] = u8(n);
    return u;
  };
  ch::Global().BeforeBuild(B());
  CHECK(ch::Global().AfterBuild(B(), [&](u32 id, ids::Uuid* out) {
          *out = uuid(id - ch::kBuildIdFirst);
          return true;
        }) == kMods);
  u32 run = 0;
  CHECK(ch::Global().Lookup(uuid(290), &run) && run == ch::RunIdAt(290));
  constexpr u32 kBlock = kManyRecs + 808 * 319;   // (its save rows: the saved colour)
  ch::SetRowBlock(run, kBlock);
  g_mem->W8(ch::RowEA(B(), ch::kSaveModel + 0x32C8 + run, ch::kRowColour), 5);
  g_mem->W8(kGs + 4034, 3);
  hp::Arm(true, false, {"1", ids::Format(uuid(290)), "normal"});
  PPCContext c = Ctx(kSeq);
  sub_8247F370(c, B());
  g_mem->W32(kTitle + 72, 2);
  g_mem->W32(kGs + 4, 0xFF);
  c = Ctx(kTitle);
  sub_824802F8(c, B());
  g_mem->W8(kBook + 917, 1);
  g_mem->W32(kBook + 920, 39);
  c = Ctx(kSeq, 0);
  sub_8247F3D8(c, B());
  CHECK(hp::Current().phase == hp::Phase::kStarting);
  CHECK(ch::CurrentId(B()) == run && ch::CurrentPosition(B()) == 12 + 290);
  CHECK(g_mem->R8(kGs + 4033) == ch::kNarrowId && g_mem->R8(kGs + 4032) == ch::kNarrowPosition);
  CHECK(g_mem->R8(kGs + 4034) == 5);
  // no character in the request: the lobby's stays
  hp::ResetForTest();
  hp::Arm(true, false, {"2", "", "normal"});
  g_mem->W32(kSeq + 72, 0);
  c = Ctx(kSeq);
  sub_8247F370(c, B());
  g_mem->W32(kTitle + 72, 2);
  g_mem->W32(kGs + 4, 0xFF);
  g_mem->W8(kGs + 159, 0);
  c = Ctx(kTitle);
  sub_824802F8(c, B());
  g_mem->W8(kBook + 917, 1);
  g_mem->W32(kBook + 920, 39);
  c = Ctx(kSeq, 0);
  sub_8247F3D8(c, B());
  CHECK(hp::Current().phase == hp::Phase::kStarting);
  CHECK(g_mem->R8(kGs + 4035) == 1 && ch::CurrentId(B()) == run && ch::CurrentPosition(B()) == 12 + 290);
  ch::ResetCurrent();
}

static void TestColdRefused() {
  std::printf("== cold start refused: chapter 9 not in the list; online title\n");
  Fresh();
  hp::Arm(true, false, {"9", "", ""});
  g_mem->W32(kSeq + 72, 1);
  g_mem->W8(kBook + 917, 1);
  g_mem->W32(kBook + 920, 39);
  PPCContext c = Ctx(kSeq, 0);
  sub_8247F3D8(c, B());
  CHECK(Called("child_done 0"));
  CHECK(g_mem->R32(kBook + 920) == 39);
  CHECK(hp::Current().phase == hp::Phase::kRefused);
  CHECK(g_mem->R8(kGs + 4035) == 0);   // (nothing written)

  Fresh();
  hp::Arm(true, false, {"1", "", ""});
  g_mem->W8(kGs + 19280, 1);
  g_mem->W32(kTitle + 72, 2);
  c = Ctx(kTitle);
  sub_824802F8(c, B());
  CHECK(g_mem->R32(kTitle + 72) == 2);
  CHECK(hp::Current().phase == hp::Phase::kRefused);

  Fresh();
  hp::Arm(true, false, {"1", "", "medium"});
  CHECK(hp::Current().phase == hp::Phase::kNone);   // (bad difficulty: not posted)
}

static void TestWarmMenus() {
  std::printf("== warm: main menu -> Single Player -> Start the Game\n");
  Fresh();
  hp::Arm(true, false, {});
  hp::Request r;
  r.chapter = "stage05_dlc";
  uint64_t serial = 0;
  CHECK(hp::PostFromApi(r, &serial).empty() && serial == 1);
  // main menu handler, idle on page 39
  g_mem->W32(kMmHandler + 136, kMmPage);
  g_mem->W32(kMmPage + 128, 39);
  g_mem->W32(kMmHandler + 84, kMmAnim);
  PPCContext c = Ctx(kMmHandler);
  sub_8243DEE8(c, B());
  CHECK(Called("mm") && Called("anim 15") && Called("sound 4"));
  CHECK(g_mem->R8(kMmHandler + 106) == 1 && g_mem->R32(kMmPage + 136) == 40 && g_mem->R32(kMmPage + 140) == 0);
  CHECK(g_mem->R8(kGs + 4038) == 1);
  CHECK(hp::Current().phase == hp::Phase::kMenu);
  // again: not twice
  g_calls.clear();
  c = Ctx(kMmHandler);
  sub_8243DEE8(c, B());
  CHECK(!Called("sound 4"));
  // the Single Player page, busy background: waits
  g_mem->W32(kSpHandler + 88, kSpPage);
  g_mem->W32(kSpPage + 128, 40);
  g_mem->W32(kSpHandler + 68, kSpAnim);
  g_mem->W32(kSpHandler + 96, 1);
  g_calls.clear();
  c = Ctx(kSpHandler);
  sub_8243CE40(c, B());
  CHECK(Called("sp") && !Called("sound 5"));
  g_mem->W32(kSpHandler + 96, 0);
  c = Ctx(kSpHandler);
  sub_8243CE40(c, B());
  CHECK(Called("sound 5"));
  CHECK(g_mem->R8(kSpHandler + 86) == 1 && g_mem->R32(kSpPage + 136) == 34);
  CHECK(g_mem->R8(kGs + 4035) == 4 && g_mem->R8(kGs + 4033) == 1 && g_mem->R8(kGs + 4032) == 0);
  CHECK(hp::Current().phase == hp::Phase::kStarting);
}

static void TestRestart() {
  std::printf("== restart in a stage\n");
  Fresh();
  hp::Arm(true, false, {});
  g_mem->W8(kGs + 4035, 2);
  g_mem->W8(kGs + 4038, 1);
  hp::Request r;
  r.kind = hp::Request::Kind::kRestart;
  uint64_t serial = 0;
  CHECK(hp::PostFromApi(r, &serial).empty());
  // the stage task, not yet running (state 9): stock only
  g_mem->W32(kTask + 32, 9);
  g_mem->W32(kMgr + 8, 0x40);
  g_mem->W32(kMgr + 12, 2);
  PPCContext c = Ctx(kTask);
  sub_82479998(c, B());
  CHECK(Called("task") && !Called("end_flags"));
  // running (11), an end already set: left to the game
  g_mem->W32(kTask + 32, 11);
  g_mem->W32(kMgr + 76, 1);
  c = Ctx(kTask);
  sub_82479998(c, B());
  CHECK(!Called("end_flags"));
  // running, no end: the task's own end with reason 0
  g_mem->W32(kMgr + 76, 0);
  c = Ctx(kTask);
  sub_82479998(c, B());
  CHECK(Called("end_flags"));
  CHECK(g_mem->R32(kTask + 32) == 12 && g_mem->R8(kTask + 140) == 1 && g_mem->R32(kTask + 148) == 0);
  CHECK(hp::Current().phase == hp::Phase::kEnding);
  // the controller still in state 4 (the stage's teardown) for a few frames: stock
  g_mem->W32(kCtl + 8, 4);
  for (int i = 0; i < 3; i++) {
    c = Ctx(kCtl);
    sub_8247F938(c, B());
  }
  CHECK(g_mem->R32(kCtl + 8) == 4);
  // the controller's state 5, old stage still loaded: waits
  g_mem->W32(kCtl + 8, 5);
  c = Ctx(kCtl);
  sub_8247F938(c, B());
  CHECK(g_mem->R32(kCtl + 8) == 5 && c.r3.u32 == 1);
  // posted again while the stage ends (a second Play): the new request takes the ended stage's place
  uint64_t serial2 = 0;
  CHECK(hp::PostFromApi(r, &serial2).empty() && serial2 != serial);
  CHECK(hp::Current().phase == hp::Phase::kPending);
  c = Ctx(kCtl);
  sub_8247F938(c, B());
  CHECK(g_mem->R32(kCtl + 8) == 5 && c.r3.u32 == 1);
  c = Ctx(kCtl);
  sub_8247F938(c, B());
  CHECK(g_mem->R32(kCtl + 8) == 5 && c.r3.u32 == 1);
  // unloaded: the stage start page
  g_mem->W32(kMgr + 12, 0xFFFFFFFFu);
  c = Ctx(kCtl);
  sub_8247F938(c, B());
  CHECK(g_mem->R32(kCtl + 8) == 2 && g_mem->R8(kBook + 917) == 1 && g_mem->R32(kBook + 920) == 34);
  CHECK(Called("bg 1"));
  CHECK(hp::Current().phase == hp::Phase::kStarting && hp::Current().serial == serial2 &&
        g_mem->R8(kGs + 4035) == 2);
  g_mem->W32(kCtl + 8, 3);
  c = Ctx(kCtl);
  sub_8247F938(c, B());
  CHECK(hp::Current().phase == hp::Phase::kStarted);

  std::printf("== restart in an online stage: refused\n");
  Fresh();
  hp::Arm(true, false, {});
  g_mem->W8(kGs + 4038, 0);
  CHECK(hp::PostFromApi(r, &serial).empty());
  g_mem->W32(kTask + 32, 11);
  g_mem->W32(kMgr + 8, 0x40);
  c = Ctx(kTask);
  sub_82479998(c, B());
  CHECK(!Called("end_flags") && hp::Current().phase == hp::Phase::kRefused);
}

// A cleared chapter that leads into another: the results page's way out
static int g_missing = 0;
static void TestNextChapter() {
  std::printf("== the results page leads into the next chapter\n");
  namespace nc = hod::nextchapter;
  constexpr u32 kData = kSpHandler, kPage = kSpPage;
  const nc::Level two_level{nc::Next{ids::OfficialUuid(ids::Kind::Chapter, 2)}, {}};
  const nc::Next two{ids::OfficialUuid(ids::Kind::Chapter, 2)}, none{{{1, 2, 3}}}, again{{{1, 2, 3}}, true};
  const auto leave = [&](const nc::Next& to, u32 reason, void (*change)() = nullptr) {
    Fresh();
    hp::Arm(true, false, {});
    g_saving = 0;
    g_mem->W8(kGs + 4038, 1);
    g_mem->W8(kGs + 4036, 1);   // (hard)
    g_mem->W32(kData + 336, kPage);
    const nc::Level level{to, {}};
    nc::StageStart(&level, true);
    g_mem->W32(kTask + 32, 12);
    g_mem->W32(kTask + 148, reason);
    PPCContext c = Ctx(kTask);
    sub_82479998(c, B());
    nc::StageEnd();
    if (change) change();
    c = Ctx(kData);
    sub_8241E600(c, B());       // (the results still show)
    CHECK(g_mem->R32(kPage + 136) == 0 && g_mem->R8(kPage + 153) == 0);
    g_mem->W32(kData + 352, 7);
    c = Ctx(kData);
    sub_8241E600(c, B());
    const u32 page = g_mem->R32(kPage + 136);
    c = Ctx(kData);
    sub_8241E600(c, B());       // (state 7 again while the page turns)
    CHECK(g_mem->R8(kPage + 153) == 1 && g_mem->R32(kPage + 136) == page && c.r3.u32 == kData);
    return page;
  };
  hp::SetNextChapterMissing([] { g_missing++; });
  CHECK(leave(two, 1) == 34);
  CHECK(g_mem->R8(kGs + 4035) == 1 && g_mem->R8(kGs + 4036) == 1 && g_mem->R8(kGs + 4033) == 1);
  for (const int reason : {2, 3, 4, 0, -1, -2, -3, -4}) CHECK(leave(two, u32(reason)) == 40);
  CHECK(leave(again, 1, [] { g_mem->W8(kGs + 4035, 2); }) == 34 && g_mem->R8(kGs + 4035) == 2);   // (the stage it is in, whatever its UUID)
  CHECK(g_missing == 0);
  CHECK(leave(none, 1) == 40 && g_missing == 1);
  CHECK(leave({ids::OfficialUuid(ids::Kind::Chapter, 11)}, 1) == 40 && g_missing == 2);   // (a DLC chapter that isn't installed)
  // online: the preparation page comes, and the host's part gets the choice; a guest's own counts for nothing
  hp::SetNextChapterOnline([](const ids::Uuid& next, u8*) { g_went_on += next == ids::OfficialUuid(ids::Kind::Chapter, 2) ? 1 : 100; });
  CHECK(leave(two, 1, [] { g_mem->W8(kGs + 4038, 0); }) == 12 && g_went_on == 1);
  CHECK(leave(two, u32(-2), [] { g_mem->W8(kGs + 4038, 0); }) == 12 && g_went_on == 1);
  CHECK(leave(two, 1, [] { g_mem->W8(kGs + 4038, 0), g_mem->W8(kGs + 19280, 1); }) == 12 && g_went_on == 1);
  g_guest = true;
  CHECK(leave(two, 1, [] { g_mem->W8(kGs + 4038, 0); }) == 13 && g_went_on == 1);
  g_guest = false;
  hp::SetNextChapterOnline(nullptr);
  CHECK(leave(two, 1, [] { g_mem->W8(kGs + 4038, 0); }) == 12);
  CHECK(leave(two, 1, [] { g_mem->W8(kGs + 4040, 1); }) == 40);          // a replay
  CHECK(leave(two, 1, [] { g_mem->W8(kGs + 19280, 1); }) == 40);         // an accepted invite
  CHECK(leave(two, 1, [] { g_saving = 1; }) == 40);
  CHECK(leave(two, 1, [] { g_mem->W32(kMgr + 12, 3); }) == 40);          // the old stage still there
  CHECK(leave(two, 1, [] {
          hp::Request r;
          r.chapter = "1";
          uint64_t serial = 0;
          CHECK(hp::PostFromApi(r, &serial).empty());
        }) == 40);                                                       // a Play waits
  CHECK(leave(two, 1, [] { hp::Arm(false, false, {}); }) == 40);         // no title update
  CHECK(g_missing == 2);
  std::printf("== ... B on the results: the menus\n");
  leave(two, 1, [] { g_mem->W32(kData + 348, 0); });
  Fresh();
  hp::Arm(true, false, {});
  g_mem->W8(kGs + 4038, 1);
  g_mem->W32(kData + 336, kPage);
  nc::StageStart(&two_level, true), nc::Cleared(), nc::StageEnd();
  g_press_b = true;
  PPCContext c = Ctx(kData);
  sub_8241E600(c, B());
  CHECK(g_mem->R32(kData + 352) == 7 && c.r3.u32 == kData && !nc::Leads());
  g_press_b = false;
  c = Ctx(kData);
  sub_8241E600(c, B());
  CHECK(g_mem->R32(kPage + 136) == 40);
  std::printf("== ... the help line says so while the results wait, and only then\n");
  static int g_hints;
  g_hints = 0;
  hp::SetNextChapterHint([](PPCContext& c, u8*, u32 w) { g_hints += w == kStats ? 1 : 100, c.r3.u64 = 9; });
  for (const bool on : {true, false}) {
    Fresh();
    hp::Arm(true, false, {});
    g_mem->W8(kGs + 4038, 1);
    g_mem->W32(kData + 336, kPage);
    g_mem->W32(kData, kStats);
    g_mem->W8(kData + 332, 1);
    nc::StageStart(on ? &two_level : nullptr, true), nc::Cleared(), nc::StageEnd();
    const auto shown = [&] {
      c = Ctx(kData);
      sub_8241E600(c, B());
      CHECK(c.r3.u32 == kData);
      c = Ctx(kData);
      sub_8241EAF8(c, B());
      return g_mem->R8(kStats + 14) != 0;
    };
    CHECK(shown() == on && shown() == on && g_hints == 1);   // (written once)
    g_mem->W32(kData + 352, 2);
    CHECK(!shown());                                         // (the save box)
  }
  // no line where nothing follows: after a replay, with an accepted invite, while a Play waits
  for (int first = 0; first < 4; first++) {
    Fresh();
    hp::Arm(true, false, {});
    g_mem->W8(kGs + 4038, 1);
    g_mem->W32(kData + 336, kPage);
    g_mem->W32(kData, kStats);
    g_mem->W8(kData + 332, 1);
    nc::StageStart(&two_level, true), nc::Cleared(), nc::StageEnd();
    if (first == 1) g_mem->W8(kGs + 4040, 1);
    if (first == 2) g_mem->W8(kGs + 19280, 1);
    hp::Request r;
    r.chapter = "1";
    uint64_t serial = 0;
    if (first == 3) CHECK(hp::PostFromApi(r, &serial).empty());
    c = Ctx(kData);
    sub_8241E600(c, B());
    c = Ctx(kData);
    sub_8241EAF8(c, B());
    CHECK((g_mem->R8(kStats + 14) != 0) == (first == 0));
  }
  nc::StageStart(nullptr, true);
  hp::SetNextChapterHint(nullptr);
  std::printf("== ... B with no next chapter: nothing\n");
  Fresh();
  hp::Arm(true, false, {});
  g_mem->W8(kGs + 4038, 1);
  g_mem->W32(kData + 336, kPage);
  g_press_b = true;
  c = Ctx(kData);
  sub_8241E600(c, B());
  CHECK(g_mem->R32(kData + 352) == 0 && g_mem->R32(kData + 348) == 0);
  g_press_b = false;
  std::printf("== ... the other rules: over the Single Player page, HP and MP as they were\n");
  const auto player = [](u32 hp, u32 mp) {
    g_mem->W32(kChars + 20, kHandles);
    g_mem->W32(kHandles, 0x77);
    g_mem->W32(kPlayer + 2340, kPlayer + 0x800);
    g_mem->W32(kPlayer + 0x858, kStats);
    g_mem->W32(kStats + 4, hp);
    g_mem->W32(kStats + 8, mp);
  };
  for (const bool full : {false, true}) {
    hp::SetNextChapterRulesForTest(false, full);
    // (the clear reads them: a player is there before state 12)
    Fresh();
    hp::Arm(true, false, {});
    player(0x41200000, 0x40A00000);
    g_mem->W8(kGs + 4038, 1);
    g_mem->W32(kData + 336, kPage);
    nc::StageStart(&two_level, true);
    g_mem->W32(kTask + 32, 12);
    g_mem->W32(kTask + 148, 1);
    c = Ctx(kTask);
    sub_82479998(c, B());
    CHECK(c.r3.u32 == kTask);
    nc::StageEnd();
    g_mem->W32(kData + 352, 7);
    c = Ctx(kData);
    sub_8241E600(c, B());
    CHECK(g_mem->R32(kPage + 136) == 40 && g_mem->R8(kGs + 4035) == 1);
    player(0x42C80000, 0x42C80000);   // (the next stage's new player)
    for (const u32 state : {10u, 11u, 11u}) {
      g_mem->W32(kTask + 32, state);
      c = Ctx(kTask);
      sub_82479998(c, B());
      CHECK(g_mem->R32(kStats + 4) == (state == 11 && !full ? 0x41200000u : 0x42C80000u));
      CHECK(g_mem->R32(kStats + 8) == (state == 11 && !full ? 0x40A00000u : 0x42C80000u));
    }
    player(0x42C80000, 0x42C80000);   // (once only)
    c = Ctx(kTask);
    sub_82479998(c, B());
    CHECK(g_mem->R32(kStats + 4) == 0x42C80000u);
  }
  hp::SetNextChapterRulesForTest(nc::kRules.straight_on, nc::kRules.full_hp);
  hp::SetNextChapterMissing(nullptr);
}

// "Restart" after Exit Game (the title again in this process): the launch request is not played again
// (B-fork-exit-game-replays-direct-play)
static void TestTitleRestart() {
  hp::ResetForTest();
  hp::Arm(true, false, {"1", "", ""});
  const hp::Status first = hp::Current();
  CHECK(hp::AnyWaiting() && first.request.launch);
  // (the last start's request never finished: it must not run in the new one)
  hp::Arm(true, false, {"1", "", ""}, true);
  CHECK(!hp::AnyWaiting());
  CHECK(hp::Current().serial == first.serial && hp::Current().phase == hp::Phase::kRefused);
  // (a finished one: nothing new is posted, and the status stays)
  hp::ResetForTest();
  hp::Arm(true, false, {"1", "", ""});
  CHECK(hp::Advance(hp::Current().serial, hp::Phase::kStarted, "x"));
  hp::Arm(true, false, {"1", "", ""}, true);
  CHECK(!hp::AnyWaiting() && hp::Current().phase == hp::Phase::kStarted);
  // (the game API still plays after a restart)
  hp::Request r;
  r.chapter = "1";
  uint64_t serial = 0;
  CHECK(hp::PostFromApi(r, &serial).empty() && hp::AnyWaiting() && hp::Current().serial == serial);
  hp::ResetForTest();
}

static void TestBaseBuild() {
  std::printf("== base build: refused\n");
  Fresh();
  hp::Arm(false, false, {"1", "", ""});
  CHECK(hp::Current().phase == hp::Phase::kNone);
  hp::Request r;
  r.chapter = "1";
  uint64_t serial = 0;
  CHECK(!hp::PostFromApi(r, &serial).empty());
  PPCContext c = Ctx(kSeq);
  sub_8247F370(c, B());
  CHECK(Called("logos"));
}

static void TestOnlineRefused() {
  std::printf("== online start: refused\n");
  Fresh();
  hp::Arm(true, true, {"1", "", ""});
  CHECK(hp::Current().phase == hp::Phase::kNone);
  hp::Request r;
  r.chapter = "1";
  uint64_t serial = 0;
  CHECK(!hp::PostFromApi(r, &serial).empty());
  CHECK(hp::Current().phase == hp::Phase::kNone);
  PPCContext c = Ctx(kSeq);
  sub_8247F370(c, B());
  CHECK(Called("logos"));
  hp::Arm(true, false, {});   // (the later tests start offline)
}

struct DoneRec {
  uint64_t serial;
  bool ok;
  std::string detail;
};
static std::vector<DoneRec> g_done;
static void RecordDone(uint64_t serial, bool ok, const std::string& detail) { g_done.push_back({serial, ok, detail}); }

static void TestDone() {
  std::printf("== the done listener (the game API's play_done)\n");
  hp::ResetForTest();
  g_done.clear();
  hp::SetOnDone(&RecordDone);
  hp::Request r;
  r.chapter = "1";
  const uint64_t a = hp::Post(r);
  const uint64_t b = hp::Post(r);   // replaces a
  CHECK(g_done.size() == 1 && g_done[0].serial == a && !g_done[0].ok);
  CHECK(hp::Advance(b, hp::Phase::kMenu));
  CHECK(g_done.size() == 1);   // (not an end)
  CHECK(hp::Advance(b, hp::Phase::kStarting, "chapter 1"));
  CHECK(hp::Advance(b, hp::Phase::kStarted));
  CHECK(g_done.size() == 2 && g_done[1].serial == b && g_done[1].ok && g_done[1].detail == "chapter 1");
  CHECK(!hp::Refuse(b, "late"));   // (ended already: no second end)
  const uint64_t c = hp::Post(r);
  CHECK(g_done.size() == 2);       // (b had ended: nothing replaced)
  CHECK(hp::Refuse(c, "no"));
  CHECK(g_done.size() == 3 && g_done[2].serial == c && !g_done[2].ok && g_done[2].detail == "no");
  hp::SetOnDone(nullptr);
  hp::ResetForTest();
}

// T-recomp-fork-direct-play-waits: a game API request no screen takes is refused after kStaleMs (never the launch
// request, never one past kPending); the title waits kSignInFrames for player 1's sign-in before refusing.
static void TestWaits() {
  std::printf("== waits: a stale request is refused; the title waits for a late sign-in\n");
  hp::ResetForTest();
  g_done.clear();
  hp::SetOnDone(&RecordDone);
  hp::Request r;
  r.chapter = "1";
  const uint64_t a = hp::Post(r);
  const uint64_t t0 = hp::Current().posted_ms;
  CHECK(t0 != 0);
  // `ms` of frames from `from` on, 16 ms each; true when one of them refused the request
  const auto frames = [](uint64_t from, uint64_t ms) {
    bool refused = false;
    for (uint64_t t = 16; t <= ms; t += 16) refused |= hp::RefuseStale(from + t);
    return refused;
  };
  CHECK(!hp::RefuseStale(t0 - 1));   // (a clock before the post: never)
  CHECK(!frames(t0, hp::kStaleMs - 16));
  CHECK(hp::Current().phase == hp::Phase::kPending && g_done.empty());
  CHECK(hp::RefuseStale(t0 + hp::kStaleMs));
  CHECK(hp::Current().phase == hp::Phase::kRefused && hp::Current().detail.find("no screen took") != std::string::npos);
  CHECK(g_done.size() == 1 && g_done[0].serial == a && !g_done[0].ok);
  CHECK(!hp::RefuseStale(t0 + 10 * hp::kStaleMs));   // (ended: once)
  hp::Request l = r;
  l.launch = true;
  hp::Post(l);
  CHECK(!frames(hp::Current().posted_ms, 2 * hp::kStaleMs));   // (the launch request: the boot may be long)
  hp::Post(r);
  CHECK(!hp::RefuseStale(hp::Current().posted_ms + 10 * hp::kStaleMs));   // (one long frame: the game did not sit there)
  const uint64_t m = hp::Post(r);
  CHECK(hp::Advance(m, hp::Phase::kMenu));
  CHECK(!frames(hp::Current().posted_ms, 2 * hp::kStaleMs));   // (taken already: not stale)
  CHECK(hp::Patience(m) == 1 && hp::Patience(m) == 2 && hp::Patience(m + 1) == 0);
  hp::SetOnDone(nullptr);

  // a stage that loads for two minutes (the stage task in states 2-5): not stale, and the stage takes it once it runs
  for (const uint32_t state : {2u, 3u, 5u}) {
    Fresh();
    hp::Arm(true, false, {});
    g_mem->W8(kGs + 4038, 1);
    hp::Post(r);
    const uint64_t from = hp::Current().posted_ms;
    bool refused = false;
    PPCContext t = Ctx(kTask);
    for (uint64_t ms = 16; ms <= 120'000; ms += 16) {
      g_mem->W32(kTask + 32, state);
      t = Ctx(kTask);
      sub_82479998(t, B());
      refused |= hp::RefuseStale(from + ms);
    }
    CHECK(!refused && hp::Current().phase == hp::Phase::kPending);
    g_mem->W32(kTask + 32, 11);
    g_mem->W32(kMgr + 8, 0x40);
    t = Ctx(kTask);
    sub_82479998(t, B());
    CHECK(hp::Current().phase == hp::Phase::kEnding);
    // the time starts with the load's end: the stage ended by itself, and the results page shows
    hp::Post(r);
    const uint64_t end = hp::Current().posted_ms;
    CHECK(!frames(end, hp::kStaleMs - 16) && frames(end + hp::kStaleMs, 32));
  }
  // a guest's wait for the host's start (state 1) is no load
  Fresh();
  hp::Arm(true, false, {});
  hp::Post(r);
  {
    const uint64_t from = hp::Current().posted_ms;
    bool refused = false;
    for (uint64_t ms = 16; ms <= hp::kStaleMs + 16; ms += 16) {
      g_mem->W32(kTask + 32, 1);
      PPCContext t = Ctx(kTask);
      sub_82479998(t, B());
      refused |= hp::RefuseStale(from + ms);
    }
    CHECK(refused);
  }

  // the title in state 2 with player 1 not signed in yet: no refusal for 179 frames, then the sign-in settles
  Fresh();
  hp::Arm(true, false, {"32", "", ""});
  g_signed_in = 0;
  g_mem->W32(kTitle + 72, 2);
  PPCContext c = Ctx(kTitle);
  for (int i = 0; i < 179; i++) {
    g_mem->W32(kTitle + 72, 2);
    c = Ctx(kTitle);
    sub_824802F8(c, B());
  }
  CHECK(hp::Current().phase == hp::Phase::kPending && g_mem->R32(kTitle + 72) == 2);
  g_signed_in = 1;
  c = Ctx(kTitle);
  sub_824802F8(c, B());
  CHECK(g_mem->R32(kTitle + 72) == 3 && hp::Current().phase == hp::Phase::kPending);
  // the kits' delay (HOD_TEST_SIGNIN_FRAMES): signed in all along, taken on the frame after the delay
  Fresh();
  hp::Arm(true, false, {"32", "", ""});
  hp::SetTestSignInDelay(30);
  for (int i = 0; i < 30; i++) {
    g_mem->W32(kTitle + 72, 2);
    c = Ctx(kTitle);
    sub_824802F8(c, B());
    CHECK(g_mem->R32(kTitle + 72) == 2 && hp::Current().phase == hp::Phase::kPending);
  }
  c = Ctx(kTitle);
  sub_824802F8(c, B());
  CHECK(g_mem->R32(kTitle + 72) == 3 && hp::Current().phase == hp::Phase::kPending && hp::Current().waits == 30);
  hp::SetTestSignInDelay(0);
  // never signed in: refused on the 180th frame
  Fresh();
  hp::Arm(true, false, {"32", "", ""});
  g_signed_in = 0;
  for (int i = 0; i < 180; i++) {
    g_mem->W32(kTitle + 72, 2);
    c = Ctx(kTitle);
    sub_824802F8(c, B());
  }
  CHECK(hp::Current().phase == hp::Phase::kRefused && hp::Current().detail.find("not signed in") != std::string::npos);
  g_signed_in = 1;
  hp::ResetForTest();
}

// ids_game.cpp's: what the installed packages declare.
static std::vector<ids::DeclaredCharacter> g_declared;
namespace hod::ids {
std::vector<DeclaredCharacter> DeclaredCharacters() { return g_declared; }
}  // namespace hod::ids

static void TestModCharacterRefusal() {
  std::printf("== mod character refusals: not installed, and installed without a table record\n");
  const std::string text = "3e2a9c10-5b7d-4f61-8a2e-1c0d9f4b7a09";
  for (bool declared : {false, true}) {
    Fresh();
    SetCharacters({1, 2, 7});
    g_declared.clear();
    if (declared) {
      g_declared.resize(1);
      CHECK(ids::Parse(text, &g_declared[0].decl.uuid));
    }
    hp::Arm(true, false, {"1", text, ""});
    PPCContext c = Ctx(kSeq);
    sub_8247F370(c, B());
    g_mem->W32(kTitle + 72, 2);
    g_mem->W32(kGs + 4, 0xFF);
    c = Ctx(kTitle);
    sub_824802F8(c, B());
    g_mem->W8(kBook + 917, 1);
    g_mem->W32(kBook + 920, 39);
    c = Ctx(kSeq, 0);
    sub_8247F3D8(c, B());
    const std::string why = hp::Current().detail;
    CHECK(hp::Current().phase == hp::Phase::kRefused);
    CHECK((why.find("took no record") != std::string::npos) == declared);
    CHECK((why.find("is not installed") != std::string::npos) == !declared);
  }
  g_declared.clear();
}

int main() {
  TestRequests();
  TestDone();
  TestWaits();
  TestColdStart();
  TestModCharacter();
  TestColdRefused();
  TestWarmMenus();
  TestRestart();
  TestNextChapter();
  TestTitleRestart();
  TestBaseBuild();
  TestOnlineRefused();
  TestModCharacterRefusal();
  if (g_play_fail) {
    std::printf("test_play: %d FAILED\n", g_play_fail);
    return 1;
  }
  std::printf("test_play: all passed\n");
  return 0;
}
