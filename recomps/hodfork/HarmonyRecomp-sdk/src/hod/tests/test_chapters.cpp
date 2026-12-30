// openhod: chapters 33 and up and the save's extension area, offline (FORK_HEAP_AND_CHAPTERS_DESIGN.md §2, §5).
//
// - the accessors: chapters 1-32 (and offsets below an array) are the save model's own bytes; above 32 the section, and
//   the section never touches guest memory;
// - A (sub_822251E0) and B (sub_82225238), the copy-ports, against the game's originals (gen/chapters.inc) on the same
//   memory for chapters 0-32 with and without the lobby's table: same r3, same bytes; 33-99 read the section, 100+
//   refused;
// - the OHSV codec and the load / write steps through fake guest ReadFile / WriteFile: a stock save, a round trip,
//   unknown chunks kept, a required unknown chunk and malformed areas refused (and the write then skipped);
// - CHUU: records follow the chapter's UUID across a renumbering, a chapter not installed stays dormant and is written
//   back, chapters 12-32 with a UUID start from the reset values at a load with an area.
// - G: the BGM picks menu's "changed?" check (sub_823F2C08) against the game's original for 1-32, and 33-99's
//   keys against the copy the menu takes when it opens;
// - the file table (filetable.h): the constructor port raises the count; the take-a-record copies (sub_825B5568,
//   sub_825B57D0) with no free record unlock, return -1 and write nothing (the game wrote at index -1);
// - E, the stage task's state 5 (the load is done): it tells the loading page to close, and goes on when the menu book
//   has no page any more (B-fork-load-over-30s-crash);
// - the loading page (loading_page.h): past 30 s it stays while the stage task loads (states 2-5), and closes as the
//   game's in every other case: no task, a guest waiting for the host's start (state 1), a task that is gone;
// The other copy-ports (I, F, E, the menu's other functions, the load and write) are checked by make_ports.py's check: their bodies are the
// generated code with only the listed lines changed.
#include "gen_harness.h"

#include <map>
#include <set>
#include <algorithm>
#include <array>
#include <filesystem>
#include <fstream>
#include <random>
#include <string>

#include "../chars/looks_net.h"
#include "../ids/registry.h"
#include "../net/pick_answer.h"
#include "../ports/chapter_unlocks.h"
#include "../musiczones.h"
#include "../ports/chapter_music.h"
#include "../ports/chapters.h"
#include "../ports/filetable.h"
#include "../ports/invite.h"
#include "../ports/loading_page.h"
#include "../ports/save_meta.h"
#include "../ports/savefile.h"

extern "C" REX_FUNC(sub_82223348);  // the game state (a fake below)

#include "gen/chapters.inc"
// (what Select a Chapter's ctor and release call: fakes below)
extern "C" REX_FUNC(__savegprlr_27);
extern "C" REX_FUNC(__restgprlr_27);
extern "C" REX_FUNC(__savegprlr_29);
extern "C" REX_FUNC(__restgprlr_29);
extern "C" REX_FUNC(sub_823DFC60);
extern "C" REX_FUNC(sub_823DFCC0);
extern "C" REX_FUNC(sub_82476198);
extern "C" REX_FUNC(sub_823E62E8);
extern "C" REX_FUNC(sub_823DF788);
extern "C" REX_FUNC(sub_82222A60);
extern "C" REX_FUNC(sub_82370798);
extern "C" REX_FUNC(sub_825FC588);
#include "gen/stagelist.inc"
#include "../ports/stagelist.h"
// the stage start's original (TestSurvival; its callees are fakes below)
extern "C" REX_FUNC(__savegprlr_28);
extern "C" REX_FUNC(__restgprlr_28);
extern "C" REX_FUNC(sub_82592710);
extern "C" REX_FUNC(sub_825992C0);
extern "C" REX_FUNC(sub_82599E00);
extern "C" REX_FUNC(sub_82655B00);
#include "gen/survival_start.inc"
#include "../survivalarena.h"
#include "../chars/current.h"
#include "looks_fakes.h"
extern "C" REX_FUNC(sub_82479998);  // the port (chapters_gen.cpp)
extern "C" REX_FUNC(sub_82422CD8);  // the port (loading_page.cpp)
extern "C" REX_FUNC(sub_8247CB18);  // the port (chapters_gen.cpp)
extern "C" REX_FUNC(sub_82593438);  // the port (chapters_gen.cpp)

extern "C" REX_FUNC(sub_824142B0);
extern "C" REX_FUNC(sub_82414780);

extern "C" REX_FUNC(sub_822251E0);
extern "C" REX_FUNC(sub_82225238);
extern "C" REX_FUNC(sub_823F2C08);
extern "C" REX_FUNC(sub_825B45E0);
extern "C" REX_FUNC(sub_825B5568);
extern "C" REX_FUNC(sub_825B57D0);

using namespace hod;
using chapters::Field;

namespace {

#define CHECK(c) EXPECT(c, "%s", #c)

gen_harness::GuestMem* g_mem = nullptr;
u8* g_base = nullptr;

constexpr u32 kModel = 0x829345A0;  // game state 0x82933588 + 4120
constexpr u32 kTable = 0x70000000;  // a fake lobby table: 32 pointers to 2-byte rows
constexpr u32 kRows = 0x70001000;
constexpr u32 kStack = 0x70100000;  // r1 for the fake file calls
constexpr u32 kHandle = 0x1234;

// ---- a fake file behind the game's ReadFile / WriteFile ----
std::vector<u8> g_file;
size_t g_pos = 0;
bool g_read_error = false;

void Put32(u32 a, u32 v) { *reinterpret_cast<u32*>(g_base + a) = __builtin_bswap32(v); }
u32 Get32(u32 a) { return __builtin_bswap32(*reinterpret_cast<u32*>(g_base + a)); }

}  // namespace

// every function the copies call: a fake that stops the test (the tests below never reach one)
#define CALLEE(n)                                                     \
  extern "C" REX_FUNC(n) {                                            \
    std::printf("FAIL: unexpected call of %s\n", #n);                 \
    std::exit(1);                                                     \
  }
#define sub_82657128 unused_sub_82657128
#define sub_826573F0 unused_sub_826573F0
#define sub_82223348 unused_sub_82223348
#define __savegprlr_20 unused___savegprlr_20
#define __restgprlr_20 unused___restgprlr_20
#define __savegprlr_23 unused___savegprlr_23
#define __restgprlr_23 unused___restgprlr_23
#define __savegprlr_25 unused___savegprlr_25
#define __restgprlr_25 unused___restgprlr_25
#define __imp__RtlEnterCriticalSection unused___imp__RtlEnterCriticalSection
#define __imp__RtlLeaveCriticalSection unused___imp__RtlLeaveCriticalSection
#define sub_825B5BB8 unused_sub_825B5BB8
#define sub_825BFF28 unused_sub_825BFF28
#define sub_825B53A0 unused_sub_825B53A0
#define sub_825FC588 unused_sub_825FC588
#define __savegprlr_27 unused___savegprlr_27
#define __restgprlr_27 unused___restgprlr_27
#define __savegprlr_29 unused___savegprlr_29
#define __restgprlr_29 unused___restgprlr_29
#define sub_823DFC60 unused_sub_823DFC60
#define sub_823DFCC0 unused_sub_823DFCC0
#define sub_82476198 unused_sub_82476198
#define sub_824760C0 unused_sub_824760C0
#define sub_82441518 unused_sub_82441518
// (the stage start's: fakes below, TestSurvival)
#define __savegprlr_28 unused___savegprlr_28
#define __restgprlr_28 unused___restgprlr_28
#define sub_82592710 unused_sub_82592710
#define sub_825992C0 unused_sub_825992C0
#define sub_82599E00 unused_sub_82599E00
#define sub_82655B00 unused_sub_82655B00
// (the stage task's: fakes below, TestStageLoaded)
#define __savegprlr_19 unused___savegprlr_19
#define __restgprlr_19 unused___restgprlr_19
#define __savefpr_28 unused___savefpr_28
#define __restfpr_28 unused___restfpr_28
#define sub_8247C240 unused_sub_8247C240
// (the stage task's state 3: fakes below, TestStageLooks)
#define sub_82596E80 unused_sub_82596E80
#define sub_8245C990 unused_sub_8245C990
#define sub_8245CD58 unused_sub_8245CD58
#define sub_8245C808 unused_sub_8245C808
#define sub_825FC4B0 unused_sub_825FC4B0
#define sub_82441B70 unused_sub_82441B70
#define sub_82441B00 unused_sub_82441B00
#define sub_824021F8 unused_sub_824021F8
#define sub_8245C6E8 unused_sub_8245C6E8
#define sub_8247B9D0 unused_sub_8247B9D0
#define sub_8247D850 unused_sub_8247D850
// (the stage task's port asks the level rules about the intro (levelrules.h): with no level rules, the stock answers)
namespace hod::levelrules {
void IntroBegin(uint8_t*) {}
uint32_t IntroTarget(uint8_t*, uint32_t stock) { return stock; }
bool IntroNext(uint8_t*) { return false; }
}  // namespace hod::levelrules
#include "gen/chapters_callees.h"
#undef __savegprlr_19
#undef __restgprlr_19
#undef __savefpr_28
#undef __restfpr_28
#undef sub_8247C240
#undef sub_82596E80
#undef sub_8245C990
#undef sub_8245CD58
#undef sub_8245C808
#undef sub_825FC4B0
#undef sub_82441B70
#undef sub_82441B00
#undef sub_824021F8
#undef sub_8245C6E8
#undef sub_8247B9D0
#undef sub_8247D850
#undef sub_82441518
#undef __savegprlr_28
#undef __restgprlr_28
#undef sub_82592710
#undef sub_825992C0
#undef sub_82599E00
#undef sub_82655B00
#undef __savegprlr_27
#undef __restgprlr_27
#undef __savegprlr_29
#undef __restgprlr_29
#undef sub_823DFC60
#undef sub_823DFCC0
#undef sub_82476198
#undef sub_824760C0
#undef sub_82657128
#undef sub_826573F0
#undef sub_82223348
#undef __savegprlr_20
#undef __restgprlr_20
#undef __savegprlr_23
#undef __restgprlr_23
#undef __savegprlr_25
#undef __restgprlr_25
#undef __imp__RtlEnterCriticalSection
#undef __imp__RtlLeaveCriticalSection
#undef sub_825B5BB8
#undef sub_825BFF28
#undef sub_825B53A0
#undef sub_825FC588
#undef CALLEE

// ---- the game's send (online chapters' Send): a fake that keeps what it was given ----
namespace {
struct SentMsg {
  u32 type = 0, data = 0, len = 0, dest = 0, sp = 0;
  std::vector<u8> bytes;
};
std::vector<SentMsg> g_sent;
}  // namespace
extern "C" REX_FUNC(sub_82441518) {
  SentMsg m{ctx.r3.u32, ctx.r4.u32, ctx.r5.u32, ctx.r6.u32, ctx.r1.u32, {}};
  m.bytes.assign(base + m.data, base + m.data + m.len);
  g_sent.push_back(std::move(m));
  ctx.r3.u64 = 1;
}

// ---- the file table's take-a-record copies: the calls they make before the free list, as fakes ----
namespace {
int g_cs_depth = 0, g_cs_leaves = 0;
u32 g_freed = 0;
u32 g_ctor_count = 0;
}  // namespace
extern "C" REX_FUNC(__savegprlr_20) {}
extern "C" REX_FUNC(__restgprlr_20) {}
extern "C" REX_FUNC(__savegprlr_23) {}
extern "C" REX_FUNC(__restgprlr_23) {}
extern "C" REX_FUNC(__savegprlr_25) {}
extern "C" REX_FUNC(__restgprlr_25) {}
extern "C" REX_FUNC(__imp__RtlEnterCriticalSection) { ++g_cs_depth; }
extern "C" REX_FUNC(__imp__RtlLeaveCriticalSection) {
  --g_cs_depth;
  ++g_cs_leaves;
}
extern "C" REX_FUNC(sub_825B5BB8) {}                     // the name's hash parts
extern "C" REX_FUNC(sub_825BFF28) {}
extern "C" REX_FUNC(sub_825B53A0) { ctx.r3.s64 = -1; }  // the name is not in the table yet
extern "C" REX_FUNC(sub_825FC588) { g_freed = ctx.r3.u32; }
extern "C" REX_FUNC(__imp__sub_825B45E0) { g_ctor_count = ctx.r4.u32; }
extern "C" REX_FUNC(__imp__sub_82224608) {
  std::printf("FAIL: unexpected call of the reset's original\n");
  std::exit(1);
}

// ---- Select a Chapter's ctor and release (stagelist.h): the calls they make, as fakes ----
namespace {
std::vector<u32> g_slot_releases;  // r3 of each sub_82476198 call (a slot's release)
int g_sl_inner = 0;                // sub_823DFC60 / sub_823DFCC0 calls (the object's +116 member)
}  // namespace
extern "C" REX_FUNC(__savegprlr_27) {}
extern "C" REX_FUNC(__restgprlr_27) {}
extern "C" REX_FUNC(__savegprlr_29) {}
extern "C" REX_FUNC(__restgprlr_29) {}
extern "C" REX_FUNC(sub_823DFC60) { ++g_sl_inner; }
extern "C" REX_FUNC(sub_823DFCC0) { ++g_sl_inner; }
extern "C" REX_FUNC(sub_82476198) { g_slot_releases.push_back(ctx.r3.u32); }
namespace {
std::vector<std::pair<u32, u32>> g_slot_asks;  // {slot, path} of each sub_824760C0 call
}  // namespace
extern "C" REX_FUNC(sub_824760C0) { g_slot_asks.push_back({ctx.r3.u32, ctx.r4.u32}); }

// the game state (the save model is at +4120)
extern "C" REX_FUNC(sub_82223348) { ctx.r3.u64 = kModel - 4120; }

// the stage start's callees (TestSurvival): each logs what it was given
namespace {
void SvLog(const char* what, u32 a, u32 b, u32 c);
}
extern "C" REX_FUNC(__savegprlr_28) {}
extern "C" REX_FUNC(__restgprlr_28) {}
extern "C" REX_FUNC(sub_82592710) {  // the chapter of list entry r3
  const u32 mgr = Get32(0x8291D9C8), begin = Get32(mgr + 204);
  SvLog("chapter_of", ctx.r3.u32, 0, 0);
  ctx.r3.u64 = Get32(Get32(begin + 4 * ctx.r3.u32));
}
extern "C" REX_FUNC(sub_825992C0) {
  SvLog("bgm_name", ctx.r3.u32, 0, 0);
  ctx.r3.u64 = ctx.r3.u32 ^ 0x10000u;
}
extern "C" REX_FUNC(sub_82599E00) { SvLog("bgm_play", ctx.r3.u32, ctx.r4.u32, ctx.r5.u32); }
extern "C" REX_FUNC(sub_82655B00) { SvLog("clear", ctx.r3.u32, ctx.r4.u32, ctx.r5.u32); }

// ReadFile(handle, buffer, bytes, &read, 0)
extern "C" REX_FUNC(sub_82657128) {
  if (ctx.r3.u32 != kHandle || g_read_error) {
    ctx.r3.u64 = 0;
    return;
  }
  const size_t n = std::min<size_t>(ctx.r5.u32, g_file.size() - g_pos);
  std::memcpy(base + ctx.r4.u32, g_file.data() + g_pos, n);
  g_pos += n;
  Put32(ctx.r6.u32, u32(n));
  ctx.r3.u64 = 1;
}
// WriteFile(handle, buffer, bytes, &written, 0)
extern "C" REX_FUNC(sub_826573F0) {
  if (ctx.r3.u32 != kHandle) {
    ctx.r3.u64 = 0;
    return;
  }
  g_file.insert(g_file.end(), base + ctx.r4.u32, base + ctx.r4.u32 + ctx.r5.u32);
  Put32(ctx.r6.u32, ctx.r5.u32);
  ctx.r3.u64 = 1;
}

namespace {

ids::Uuid U(uint8_t k) {
  ids::Uuid u{};
  for (int i = 0; i < 16; ++i) u.b[i] = uint8_t(k * 17 + i);
  return u;
}

void PublishChapters(std::initializer_list<std::pair<uint32_t, uint8_t>> m) {
  auto t = std::make_shared<ids::Table>();
  for (auto [n, k] : m) t->Insert(ids::Kind::Chapter, n, U(k), false, false, "test");
  ids::Publish(t);
}

void FillModel(std::mt19937& rng) {
  for (u32 a = kModel; a < kModel + savefile::kStockSize; ++a) g_base[a] = u8(rng());
}

// ---- accessors ----
void TestAccessors() {
  std::mt19937 rng(1);
  chapters::ResetForTest();
  FillModel(rng);
  const std::vector<u8> before(g_base + kModel, g_base + kModel + savefile::kStockSize);
  struct F {
    Field f;
    u32 first, stride, width, c0;
  };
  const F fs[] = {{Field::HiScore, 13020, 8, 4, 1}, {Field::Best, 13276, 8, 4, 1}, {Field::Bgm, 13520, 12, 4, 0},
                  {Field::BgmFlag, 13913, 3, 1, 0}, {Field::Cleared, 14012, 2, 1, 1}};
  for (const F& f : fs) {
    std::vector<u32> numbers;
    for (u32 c = f.c0; c <= 300; ++c) numbers.push_back(c);
    for (u32 c : {1000u, 65536u, 70000u, chapters::kMax}) numbers.push_back(c);
    for (u32 c : numbers) {
      for (u32 e = 0; e < f.stride / f.width; ++e) {
        const u32 off = f.first + (c - f.c0) * f.stride + e * f.width;
        u32 lc = 0, le = 0;
        const bool sec = chapters::Locate(f.f, off, &lc, &le);
        CHECK(sec == (c > 32));
        if (sec) CHECK(lc == c && le == e);
        if (c <= 32) {  // the model's own byte
          if (f.width == 4) CHECK(chapters::Load32(g_base, kModel, f.f, off) == Get32(kModel + off));
          else CHECK(chapters::Load8(g_base, kModel, f.f, off) == g_base[kModel + off]);
        } else {  // the section: the reset values first, then what was stored; the model untouched
          const chapters::Record d = chapters::Defaults();
          if (f.f == Field::HiScore) CHECK(chapters::Load32(g_base, kModel, f.f, off) == u32(d.hiscore[e]));
          if (f.f == Field::Best) CHECK(chapters::Load32(g_base, kModel, f.f, off) == u32(d.best[e]));
          if (f.width == 4) {
            chapters::Store32(g_base, kModel, f.f, off, 0xA0000000u + c * 16 + e);
            CHECK(chapters::Load32(g_base, kModel, f.f, off) == 0xA0000000u + c * 16 + e);
          } else {
            chapters::Store8(g_base, kModel, f.f, off, u8(c + e));
            CHECK(chapters::Load8(g_base, kModel, f.f, off) == u8(c + e));
          }
        }
      }
    }
  }
  CHECK(std::memcmp(before.data(), g_base + kModel, before.size()) == 0);
  const chapters::Record r = chapters::Get(g_base, kModel, 50);
  CHECK(u32(r.hiscore[1]) == 0xA0000000u + 50 * 16 + 1 && r.cleared[1] == 51 && r.bgm_flags[2] == 52);
  // offsets below an array (chapter 0 of a 1-based array) stay the game's own address
  CHECK(!chapters::Locate(Field::Cleared, 14011, nullptr, nullptr));
}

// ---- a record of a high chapter never lands on another field of the save, nor past it ----
// With a section of 33-99 the stage task's writes for a higher number went to the game's address: chapter 102's best time
// into the kill counts, chapter 230's onto the lobby pointer (game state +19228 = model +15108).
void TestHighNumbers() {
  std::mt19937 rng(11);
  chapters::ResetForTest();
  constexpr u32 kSpan = 0x5000;
  for (u32 a = kModel; a < kModel + kSpan; ++a) g_base[a] = u8(rng());
  const std::vector<u8> before(g_base + kModel, g_base + kModel + kSpan);
  for (u32 c : {100u, 102u, 127u, 128u, 230u, 255u, 256u, 262u, 999u}) {
    for (u32 d = 0; d < 2; ++d) {  // (the offsets as the task's code has them: rlwinm (c-1)*2+d + 3255 / 3319, *4)
      chapters::Store32(g_base, kModel, Field::HiScore, ((c - 1) * 2 + d + 3255) * 4, 777000 + c);
      chapters::Store32(g_base, kModel, Field::Best, ((c - 1) * 2 + d + 3319) * 4, 888000 + c);
      chapters::Store8(g_base, kModel, Field::Cleared, (c - 1 + 7006) * 2 + d, 1);
    }
    for (u32 i = 0; i < 3; ++i) {
      chapters::Store32(g_base, kModel, Field::Bgm, 13520 + c * 12 + i * 4, c * 10 + i);
      chapters::Store8(g_base, kModel, Field::BgmFlag, 13913 + c * 3 + i, u8(i + 1));
    }
  }
  CHECK(std::memcmp(before.data(), g_base + kModel, kSpan) == 0);
  for (u32 c : {100u, 102u, 127u, 128u, 230u, 255u, 256u, 262u, 999u}) {
    const chapters::Record r = chapters::Get(g_base, kModel, c);
    CHECK(r.hiscore[0] == int32_t(777000 + c) && r.best[1] == int32_t(888000 + c) && r.cleared[1] == 1 && r.bgm[2] == c * 10 + 2 &&
          r.bgm_flags[0] == 1);
  }
  CHECK(chapters::Get(g_base, kModel, 101) == chapters::Defaults());
  CHECK(chapters::Highest() == 999);
}

// ---- A and B against the game's originals ----
void TestAB() {
  std::mt19937 rng(2);
  chapters::ResetForTest();
  for (u32 i = 0; i < 32; ++i) Put32(kTable + i * 4, kRows + i * 2);
  for (int run = 0; run < 200; ++run) {
    FillModel(rng);
    for (u32 i = 0; i < 64; ++i) g_base[kRows + i] = u8(rng() % 3);
    for (u32 c = 0; c <= 33; ++c) {
      for (u32 d = 0; d < 3; ++d) {
        for (u32 table : {0u, kTable}) {
          for (int fn = 0; fn < 2; ++fn) {
            PPCContext a{}, b{};
            a.r3.u64 = b.r3.u64 = kModel;
            a.r4.u64 = b.r4.u64 = c;
            a.r5.u64 = b.r5.u64 = d | 0x100;  // the functions take the low byte
            a.r6.u64 = b.r6.u64 = table;
            if (fn == 0) {
              gen_sub_822251E0(a, g_base);
              sub_822251E0(b, g_base);
            } else {
              gen_sub_82225238(a, g_base);
              sub_82225238(b, g_base);
            }
            if (c <= 32) CHECK(a.r3.u64 == b.r3.u64);
          }
        }
      }
    }
  }
  // above 32: the section; with a lobby's table refused (its pairs are chapter_unlocks'); no number: refused
  FillModel(rng);
  chapters::Record r = chapters::Defaults();
  r.cleared[0] = 1;
  chapters::Set(g_base, kModel, 40, r);
  auto A = [&](u32 c, u32 d, u32 t) {
    PPCContext x{};
    x.r3.u64 = kModel;
    x.r4.u64 = c;
    x.r5.u64 = d;
    x.r6.u64 = t;
    sub_822251E0(x, g_base);
    return x.r3.u32;
  };
  CHECK(A(40, 0, 0) == 1 && A(40, 1, 0) == 0 && A(41, 0, 0) == 0);
  CHECK(A(40, 0, kTable) == 0);
  CHECK(A(100, 0, 0) == 0 && A(0, 0, 0) == 0 && A(0xFFFFFFFF, 0, 0) == 0);
  chapters::Set(g_base, kModel, 300, r);
  CHECK(A(300, 0, 0) == 1 && A(300, 1, 0) == 0 && A(300, 0, kTable) == 0);
  // B, as the game for 7-32: offline, Normal is open; Hard opens when chapter 6 is cleared on Normal; online above 32
  // is refused
  auto B = [&](u32 c, u32 d, u32 t) {
    PPCContext x{};
    x.r3.u64 = kModel;
    x.r4.u64 = c;
    x.r5.u64 = d;
    x.r6.u64 = t;
    sub_82225238(x, g_base);
    return x.r3.u32;
  };
  g_base[kModel + 14012 + 5 * 2] = 0;
  CHECK(B(40, 0, 0) == 1 && B(40, 1, 0) == 0);
  g_base[kModel + 14012 + 5 * 2] = 1;
  CHECK(B(40, 1, 0) == 1 && B(99, 1, 0) == 1 && B(100, 0, 0) == 1 && B(300, 1, 0) == 1 && B(0, 0, 0) == 0);
  CHECK(B(40, 0, kTable) == 0 && B(40, 1, kTable) == 0);
}

// ---- the container ----
uint32_t g_xx_reads = 0;
bool g_xx_refuse = false;
bool XxRead(const savefile::Chunk& c, uint8_t*) {
  ++g_xx_reads;
  return !g_xx_refuse && c.data.size() == 3;
}
int g_xx_finished = 0, g_xx_finished_area = -1, g_xx_reads_at_finish = -1;
bool g_xx_saw_chuu = false;
void XxFinished(bool area, uint8_t*) {
  ++g_xx_finished;
  g_xx_finished_area = area;
  g_xx_reads_at_finish = g_xx_reads;
  g_xx_saw_chuu = savefile::Has(savefile::Tag("CHUU"));
}
bool XxWrite(savefile::Chunk* out, uint8_t*) {
  out->data = {1, 2, 3};
  return true;
}

void Load(PPCContext& ctx) {
  g_pos = savefile::kStockSize;  // the game's own ReadFile took the stock block
  ctx.r1.u64 = kStack;
  savefile::AfterStockRead(ctx, g_base, kHandle, kModel, true);
}

std::vector<u8> Write(PPCContext& ctx) {
  const u32 n = savefile::PrepareWrite(g_base, kModel);
  g_file.assign(savefile::kStockSize, 0xEE);  // the game's own WriteFile wrote the stock block
  ctx.r1.u64 = kStack;
  CHECK(savefile::WriteArea(ctx, g_base, kHandle));
  CHECK(g_file.size() == savefile::kStockSize + n);
  return g_file;
}

void TestContainer() {
  using savefile::Tag;
  savefile::Register(Tag("ZZXX"), 3, false, XxRead, XxWrite, nullptr, XxFinished);
  PublishChapters({{40, 1}, {15, 2}});
  PPCContext ctx{};
  // codec
  savefile::Area a;
  a.chunks.push_back({Tag("ABCD"), 2, 0, {9, 8, 7}});
  a.chunks.push_back({Tag("EFGH"), 1, 1, {}});
  const std::vector<u8> bytes = savefile::Serialize(a);
  CHECK(bytes.size() == 12 + 12 + 3 + 12);
  savefile::Area b;
  std::string why;
  CHECK(savefile::Parse(bytes.data(), bytes.size(), &b, &why));
  CHECK(b.chunks.size() == 2 && b.chunks[0].data == a.chunks[0].data && b.chunks[1].flags == 1);
  CHECK(!savefile::Parse(bytes.data(), bytes.size() - 1, &b, &why));
  std::vector<u8> bad = bytes;
  bad[0] = 'X';
  CHECK(!savefile::Parse(bad.data(), bad.size(), &b, &why));
  bad = bytes;
  bad[5] = 9;  // area version 9
  CHECK(!savefile::Parse(bad.data(), bad.size(), &b, &why));

  // a stock save: nothing read, chapters empty; then a write adds the area
  savefile::ResetForTest();
  g_file.assign(savefile::kStockSize, 0);
  g_xx_reads = 0;
  Load(ctx);
  CHECK(!savefile::Refused() && g_xx_reads == 0);
  std::vector<u8> f = Write(ctx);
  CHECK(f.size() > savefile::kStockSize);
  // that file loads back: ZZXX read, CHUU read; Finished after the readers, Has sees the area's tags
  g_xx_finished = 0;
  Load(ctx);
  CHECK(!savefile::Refused() && g_xx_reads == 1);
  CHECK(g_xx_finished == 1 && g_xx_finished_area == 1 && g_xx_reads_at_finish == 1 && g_xx_saw_chuu);
  CHECK(savefile::Has(Tag("ZZXX")) && savefile::Has(Tag("CHUU")) && !savefile::Has(Tag("NEWR")));
  // a stock save: Finished(false), no tags; a reset: the same
  {
    const std::vector<u8> keep = g_file;
    g_file.assign(savefile::kStockSize, 0);
    Load(ctx);
    CHECK(g_xx_finished == 2 && g_xx_finished_area == 0 && !savefile::Has(Tag("CHUU")));
    savefile::AfterReset(g_base, kModel);
    CHECK(g_xx_finished == 3 && g_xx_finished_area == 0);
    g_file = keep;
  }

  // an unknown optional chunk is kept and written back unchanged, after the known ones
  savefile::Area withx;
  CHECK(savefile::Parse(f.data() + savefile::kStockSize, f.size() - savefile::kStockSize, &withx, &why));
  withx.chunks.push_back({Tag("NEWR"), 7, 0, {5, 5}});
  std::vector<u8> area = savefile::Serialize(withx);
  g_file.assign(savefile::kStockSize, 0);
  g_file.insert(g_file.end(), area.begin(), area.end());
  Load(ctx);
  CHECK(!savefile::Refused());
  f = Write(ctx);
  savefile::Area again;
  CHECK(savefile::Parse(f.data() + savefile::kStockSize, f.size() - savefile::kStockSize, &again, &why));
  CHECK(again.chunks.size() == withx.chunks.size() && again.chunks.back().tag == Tag("NEWR") &&
        again.chunks.back().version == 7 && again.chunks.back().data == std::vector<u8>({5, 5}));

  // a required unknown chunk: refused, nothing read, and the write builds no area (the write port skips the write)
  withx.chunks.back().flags = savefile::kFlagRequired;
  area = savefile::Serialize(withx);
  g_file.assign(savefile::kStockSize, 0);
  g_file.insert(g_file.end(), area.begin(), area.end());
  g_xx_reads = 0;
  savefile::ResetForTest();
  Load(ctx);
  CHECK(savefile::Refused() && g_xx_reads == 0);
  CHECK(savefile::PrepareWrite(g_base, kModel) == 0);
  // refusal is sticky for the run: a later stock load reads nothing
  g_file.assign(savefile::kStockSize, 0);
  Load(ctx);
  CHECK(savefile::Refused());

  // malformed: trailing bytes, a read error, a refusing reader
  savefile::ResetForTest();
  g_file.assign(savefile::kStockSize, 0);
  g_file.insert(g_file.end(), bytes.begin(), bytes.end());
  g_file.push_back(0);
  Load(ctx);
  CHECK(savefile::Refused());
  savefile::ResetForTest();
  g_file.assign(savefile::kStockSize, 0);
  g_file.insert(g_file.end(), bytes.begin(), bytes.end());
  g_read_error = true;
  Load(ctx);
  g_read_error = false;
  CHECK(savefile::Refused());
  savefile::ResetForTest();
  g_xx_refuse = true;
  g_file = Write(ctx);
  Load(ctx);
  g_xx_refuse = false;
  CHECK(savefile::Refused());
  // a known chunk at a newer version than its reader (ZZXX is 3 here; CHUU 1), or at version 0: refused before any
  // reader runs (the writer would otherwise write it back at its older version)
  for (u32 tag : {Tag("ZZXX"), Tag("CHUU")}) {
    for (u16 v : {u16(0), u16(tag == Tag("CHUU") ? 2 : 4)}) {
      savefile::ResetForTest();
      g_file = Write(ctx);
      savefile::Area w;
      CHECK(savefile::Parse(g_file.data() + savefile::kStockSize, g_file.size() - savefile::kStockSize, &w, &why));
      for (auto& c : w.chunks)
        if (c.tag == tag) c.version = v;
      area = savefile::Serialize(w);
      g_file.resize(savefile::kStockSize);
      g_file.insert(g_file.end(), area.begin(), area.end());
      g_xx_reads = 0;
      Load(ctx);
      CHECK(savefile::Refused() && g_xx_reads == 0);
    }
  }
  // an older version of a known chunk goes to its reader (which gets the version)
  savefile::ResetForTest();
  g_file = Write(ctx);
  {
    savefile::Area w;
    CHECK(savefile::Parse(g_file.data() + savefile::kStockSize, g_file.size() - savefile::kStockSize, &w, &why));
    for (auto& c : w.chunks)
      if (c.tag == Tag("ZZXX")) c.version = 2;
    area = savefile::Serialize(w);
    g_file.resize(savefile::kStockSize);
    g_file.insert(g_file.end(), area.begin(), area.end());
  }
  g_xx_reads = 0;
  Load(ctx);
  CHECK(!savefile::Refused() && g_xx_reads == 1);
  savefile::ResetForTest();
}

// ---- CHUU ----
void TestChuu() {
  std::mt19937 rng(3);
  PPCContext ctx{};
  savefile::ResetForTest();
  chapters::ResetForTest();
  FillModel(rng);
  // this run: chapter 40 = U1, 15 = U2, 50 has no UUID; 20 has none either
  PublishChapters({{40, 1}, {15, 2}});
  chapters::Record r40 = chapters::Defaults(), r15 = chapters::Defaults(), r50 = chapters::Defaults();
  r40.hiscore[0] = 4000;
  r40.cleared[1] = 1;
  r40.bgm[2] = 0xBEEF;
  r15.best[1] = 1234;
  r50.hiscore[1] = 5000;
  chapters::Set(g_base, kModel, 40, r40);
  chapters::Set(g_base, kModel, 15, r15);
  chapters::Set(g_base, kModel, 50, r50);
  const chapters::Record r20 = chapters::Get(g_base, kModel, 20);
  std::vector<u8> f = Write(ctx);

  // next run: U1 moved to 45, U2 not installed, a new UUID chapter at 15 (U3) and 40 (U4)
  PublishChapters({{45, 1}, {15, 3}, {40, 4}});
  savefile::ResetForTest();
  chapters::ResetForTest();
  g_file = f;
  Load(ctx);
  CHECK(!savefile::Refused());
  const chapters::Record g45 = chapters::Get(g_base, kModel, 45);
  CHECK(g45.hiscore[0] == 4000 && g45.cleared[1] == 1 && g45.bgm[2] == 0xBEEF);
  const chapters::Record g40 = chapters::Get(g_base, kModel, 40);
  CHECK(g40.hiscore[0] == -1 && g40.cleared[1] == 0);  // U4 is new: empty
  const chapters::Record g15 = chapters::Get(g_base, kModel, 15);
  CHECK(g15.best[1] == 600000 && g15.hiscore[0] == -1);  // U3 at 15: reset values, not U2's bytes
  const chapters::Record g50 = chapters::Get(g_base, kModel, 50);
  CHECK(g50.hiscore[1] == -1);  // no UUID: this run only
  const chapters::Record g20 = chapters::Get(g_base, kModel, 20);
  CHECK(std::memcmp(&g20, &r20, sizeof r20) == 0);  // no UUID at 20: the stock bytes stay
  CHECK(chapters::DormantCount() == 1);              // U2

  // written again, U2's entry goes back unchanged; with U2 installed at 33 it comes back
  f = Write(ctx);
  PublishChapters({{33, 2}, {45, 1}});
  savefile::ResetForTest();
  chapters::ResetForTest();
  g_file = f;
  Load(ctx);
  CHECK(chapters::Get(g_base, kModel, 33).best[1] == 1234);
  CHECK(chapters::Get(g_base, kModel, 45).hiscore[0] == 4000);
  CHECK(chapters::DormantCount() == 2);  // U3 and U4 of the run before, not installed now

  // a stock save loaded (no area): 12-32 untouched even with a UUID, 33-99 empty
  PublishChapters({{15, 3}, {45, 1}});
  chapters::Record s15 = chapters::Get(g_base, kModel, 15);
  savefile::ResetForTest();
  g_file.assign(g_base + kModel, g_base + kModel + savefile::kStockSize);
  Load(ctx);
  const chapters::Record t15 = chapters::Get(g_base, kModel, 15);
  CHECK(std::memcmp(&s15, &t15, sizeof s15) == 0);
  CHECK(chapters::Get(g_base, kModel, 45).hiscore[0] == -1);

  // the entry codec
  chapters::Entry e;
  e.uuid[0] = 7;
  e.rec = r40;
  e.music[15] = 9;
  std::vector<chapters::Entry> back;
  CHECK(chapters::DecodeEntries(chapters::EncodeEntries({e}), &back) && back.size() == 1);
  CHECK(back[0].uuid == e.uuid && back[0].music == e.music && back[0].rec.bgm[2] == 0xBEEF &&
        back[0].rec.cleared[1] == 1);
  CHECK(!chapters::DecodeEntries(std::vector<u8>(67), &back));
}

// ---- 500 levels: saved, renumbered, some removed, brought back; nothing is lost ----
ids::Uuid BigU(u32 k) {
  ids::Uuid u = U(200);
  u.b[0] = u8(k >> 8), u.b[1] = u8(k);
  return u;
}
template <typename NumberOf>
void PublishMany(u32 n, NumberOf&& number) {  // (0: not installed)
  auto t = std::make_shared<ids::Table>();
  for (u32 k = 0; k < n; ++k)
    if (const u32 c = number(k)) CHECK(t->Insert(ids::Kind::Chapter, c, BigU(k), false, false, "test"));
  ids::Publish(t);
}
chapters::Record BigRecord(u32 k) {
  chapters::Record r{};
  r.hiscore[0] = int32_t(1000 + k), r.hiscore[1] = int32_t(2000 + k), r.best[0] = int32_t(3000 + k), r.best[1] = int32_t(4000 + k);
  for (u32 i = 0; i < 3; ++i) r.bgm[i] = k * 4 + i, r.bgm_flags[i] = u8(k + i);
  r.cleared[0] = 1, r.cleared[1] = u8(k & 1);
  return r;
}
void TestManyLevels() {
  constexpr u32 kN = 500;
  std::mt19937 rng(13);
  PPCContext ctx{};
  const auto start = [&] { savefile::ResetForTest(), chapters::ResetForTest(); };
  const auto same = [&](u32 c, u32 k) {
    // (field by field: the struct has padding)
    return chapters::Get(g_base, kModel, c) == BigRecord(k);
  };
  start();
  FillModel(rng);
  const auto up = [](u32 k) { return 12 + k; };                                  // 12-511
  const auto down = [](u32 k) { return 12 + kN - 1 - k; };                       // the other way round
  const auto some = [](u32 k) { return k % 3 ? 40 + 7 * k : 0u; };                // a third not installed, gaps, up to 3533
  PublishMany(kN, up);
  for (u32 k = 0; k < kN; ++k) chapters::Set(g_base, kModel, up(k), BigRecord(k));
  std::vector<u8> f = Write(ctx);
  CHECK(!savefile::Refused());
  const auto load = [&](auto&& number) {
    PublishMany(kN, number);
    start();
    g_file = f;
    FillModel(rng);
    Load(ctx);
    CHECK(!savefile::Refused());
  };
  const auto all = [&](auto&& number) {
    u32 good = 0, want = 0;
    for (u32 k = 0; k < kN; ++k)
      if (const u32 c = number(k)) ++want, good += same(c, k);
    return good == want && want > 0;
  };
  load(up);
  CHECK(all(up) && chapters::DormantCount() == 0);
  load(down);
  CHECK(all(down) && chapters::DormantCount() == 0);
  f = Write(ctx);
  load(some);
  CHECK(all(some) && chapters::DormantCount() == (kN + 2) / 3 && chapters::Highest() == some(kN - 1));
  f = Write(ctx);
  load([](u32) { return 0u; });  // no level at all
  CHECK(chapters::DormantCount() == kN);
  f = Write(ctx);
  load(up);
  CHECK(all(up) && chapters::DormantCount() == 0);
  // the entries by number, then those of levels not installed: as before
  PublishMany(3, [](u32 k) { return k == 0 ? 300u : k == 1 ? 20u : 101u; });
  start();
  const std::vector<u8> chunk = chapters::WriteChunk(g_base, kModel);
  std::vector<chapters::Entry> es;
  CHECK(chapters::DecodeEntries(chunk, &es) && es.size() == 3);
  CHECK(es.size() == 3 && es[0].uuid[1] == 1 && es[1].uuid[1] == 2 && es[2].uuid[1] == 0);
}

// ---- OHMT's step 7 (chapters.h): a stock record held by its old number's UUID ----
void TestOhmtLegacy() {
  std::mt19937 rng(5);
  PPCContext ctx{};
  savefile::ResetForTest();
  chapters::ResetForTest();
  FillModel(rng);
  chapters::Record r14 = chapters::Defaults();
  r14.hiscore[1] = 1414;
  r14.cleared[0] = 1;
  r14.bgm[1] = 0xCAFE;
  chapters::Set(g_base, kModel, 14, r14);
  const chapters::Record r25 = chapters::Get(g_base, kModel, 25);  // no UUID in either run: the stock bytes stay
  const std::vector<u8> model(g_base + kModel, g_base + kModel + savefile::kStockSize);
  savemeta::Meta m;
  m.stamp = "test";
  m.numbers = {{ids::Kind::Chapter, 14, U(7)}};
  savefile::Area a;
  a.chunks.push_back({savefile::Tag("OHMT"), savemeta::kVersion, savefile::kFlagRequired, savemeta::Encode(m)});
  a.chunks.push_back({savefile::Tag("CHUU"), 1, savefile::kFlagRequired, {}});
  auto file = [&](const savefile::Area& area) {
    std::vector<u8> f(savefile::kStockSize, 0);
    const std::vector<u8> s = savefile::Serialize(area);
    f.insert(f.end(), s.begin(), s.end());
    return f;
  };
  auto load = [&](const savefile::Area& area) {
    std::memcpy(g_base + kModel, model.data(), model.size());  // the stock block, as the game's ReadFile put it
    savefile::ResetForTest();
    chapters::ResetForTest();
    g_file = file(area);
    Load(ctx);
    CHECK(!savefile::Refused());
  };
  auto same = [](const chapters::Record& x, const chapters::Record& y) {  // (field by field: not the padding)
    bool s = true;
    for (int d = 0; d < 2; ++d)
      s = s && x.hiscore[d] == y.hiscore[d] && x.best[d] == y.best[d] && x.cleared[d] == y.cleared[d];
    for (int i = 0; i < 3; ++i) s = s && x.bgm[i] == y.bgm[i] && x.bgm_flags[i] == y.bgm_flags[i];
    return s;
  };

  // the chapter is 20 this run: its record moves from 14 to 20, and 14 starts from the reset values
  PublishChapters({{20, 7}});
  load(a);
  CHECK(same(chapters::Get(g_base, kModel, 20), r14));
  CHECK(same(chapters::Get(g_base, kModel, 14), chapters::Defaults()));
  CHECK(same(chapters::Get(g_base, kModel, 25), r25));
  CHECK(chapters::DormantCount() == 0);
  // chapter 25 has a UUID this run (U9) that OHMT doesn't name (the writing run had none): its stock record stays;
  // with a CHUU entry for U9, the entry lands there as without OHMT
  PublishChapters({{20, 7}, {25, 9}});
  load(a);
  CHECK(same(chapters::Get(g_base, kModel, 25), r25));
  CHECK(same(chapters::Get(g_base, kModel, 20), r14));
  {
    chapters::Entry e9;
    std::memcpy(e9.uuid.data(), U(9).b, 16);
    e9.rec = chapters::Defaults();
    e9.rec.best[0] = 999;
    savefile::Area c9 = a;
    c9.chunks[1].data = chapters::EncodeEntries({e9});
    load(c9);
    CHECK(same(chapters::Get(g_base, kModel, 25), e9.rec));
  }
  // above 32 too
  PublishChapters({{60, 7}});
  load(a);
  CHECK(same(chapters::Get(g_base, kModel, 60), r14));

  // not installed: dormant, written back in CHUU; installed again at 33, the record comes back
  PublishChapters({});
  load(a);
  CHECK(same(chapters::Get(g_base, kModel, 14), chapters::Defaults()));
  CHECK(chapters::DormantCount() == 1);
  const std::vector<u8> f = Write(ctx);
  savefile::Area w;
  std::string why;
  CHECK(savefile::Parse(f.data() + savefile::kStockSize, f.size() - savefile::kStockSize, &w, &why));
  std::vector<chapters::Entry> es;
  for (const auto& c : w.chunks)
    if (c.tag == savefile::Tag("CHUU")) CHECK(chapters::DecodeEntries(c.data, &es));
  CHECK(es.size() == 1 && std::memcmp(es[0].uuid.data(), U(7).b, 16) == 0 && same(es[0].rec, r14));
  PublishChapters({{33, 7}});
  savefile::ResetForTest();
  chapters::ResetForTest();
  g_file = f;
  Load(ctx);
  CHECK(!savefile::Refused());
  CHECK(same(chapters::Get(g_base, kModel, 33), r14));

  // a CHUU entry of the same chapter wins over the legacy record
  chapters::Entry e;
  std::memcpy(e.uuid.data(), U(7).b, 16);
  e.rec = chapters::Defaults();
  e.rec.hiscore[0] = 77;
  savefile::Area b = a;
  b.chunks[1].data = chapters::EncodeEntries({e});
  PublishChapters({{20, 7}});
  load(b);
  CHECK(chapters::Get(g_base, kModel, 20).hiscore[0] == 77 && chapters::Get(g_base, kModel, 20).hiscore[1] == -1);
  // a CHUU entry of another chapter beside it: each record at its own chapter
  std::memcpy(e.uuid.data(), U(8).b, 16);
  b.chunks[1].data = chapters::EncodeEntries({e});
  PublishChapters({{20, 7}, {21, 8}});
  load(b);
  CHECK(same(chapters::Get(g_base, kModel, 20), r14));
  CHECK(chapters::Get(g_base, kModel, 21).hiscore[0] == 77);

  // the same file without OHMT: as before it (14 has no UUID this run: its stock bytes stay; nothing moves)
  savefile::Area n = a;
  n.chunks.erase(n.chunks.begin());
  load(n);
  CHECK(same(chapters::Get(g_base, kModel, 14), r14));
  CHECK(same(chapters::Get(g_base, kModel, 20), chapters::Defaults()));
  savefile::ResetForTest();
  chapters::ResetForTest();
}

// ---- G: the BGM picks menu's "changed?" check ----
void TestMenu() {
  constexpr u32 kMenu = 0x70050000;  // the menu object (728 bytes)
  std::mt19937 rng(7);
  FillModel(rng);
  chapters::ResetForTest();
  auto open = [&] {  // what sub_823EF8F0 copies when the menu opens
    for (u32 i = 0; i < 4; ++i) g_base[kMenu + 720 + i] = g_base[kModel + 28 + i];
    std::memcpy(g_base + kMenu + 336, g_base + kModel + 13532, 32 * 12);
    chapters::MenuSnapshot();
  };
  auto run = [&](bool gen) {
    PPCContext x{};
    x.r3.u64 = kMenu;
    x.r1.u64 = kStack;
    if (gen) gen_sub_823F2C08(x, g_base);
    else sub_823F2C08(x, g_base);
    return x.r3.u32;
  };
  CHECK(!chapters::MenuChanged());  // no copy taken yet
  chapters::Record r40 = chapters::Defaults();
  r40.bgm[1] = 0x1111;
  chapters::Set(g_base, kModel, 40, r40);
  open();
  CHECK(run(true) == 0 && run(false) == 0);
  // 1-32 (a key, a volume, model+31): the port answers as the original
  for (u32 a : {kModel + 13532u, kModel + 13532u + 31 * 12 + 8, kModel + 28u, kModel + 31u}) {
    const u8 old = g_base[a];
    g_base[a] ^= 0x5A;
    CHECK(run(true) == 1 && run(false) == 1);
    g_base[a] = old;
    CHECK(run(true) == 0 && run(false) == 0);
  }
  // above 32: only the port sees them
  for (u32 c : {33u, 40u, 99u, 100u, 300u}) {
    const u32 off = chapters::kBgm + c * 12 + 8;
    const u32 old = chapters::Load32(g_base, kModel, Field::Bgm, off);
    chapters::Store32(g_base, kModel, Field::Bgm, off, old + 1);
    CHECK(run(false) == 1 && run(true) == 0);
    chapters::Store32(g_base, kModel, Field::Bgm, off, old);
    CHECK(run(false) == 0);
  }
  // its rows: the number whole in two bytes, and as the game's for up to 255
  for (u32 c : {1u, 32u, 255u, 256u, 300u, 4095u, 16383u})
    for (u32 track = 0; track < 3; ++track) {
      const u32 row = kMenu + 0x300;
      g_base[row] = u8(c), g_base[row + 1] = chapters::MenuTrackByte(c, track);
      CHECK(chapters::MenuNumber(g_base, row) == c && chapters::MenuTrack(g_base, row) == track);
      if (c < 256) CHECK(g_base[row + 1] == track);
    }
  // a new copy when the menu opens again
  chapters::Store32(g_base, kModel, Field::Bgm, chapters::kBgm + 50 * 12, 7);
  CHECK(run(false) == 1);
  open();
  CHECK(run(false) == 0);
}

// The file table: a bigger table at boot, and a full one returns -1 without writing at index -1.
void TestFileTable() {
  CHECK(filetable::RecordsFor(0x800) == filetable::kRecords && filetable::RecordsFor(0x10000) == 0x10000);
  PPCContext c{};
  c.r4.u64 = 0x800;
  sub_825B45E0(c, g_base);
  CHECK(g_ctor_count == filetable::kRecords);

  constexpr u32 kObj = 0x70200000, kVecA = 0x70210000, kVecB = 0x70220000, kSp = 0x70238000;
  std::memset(g_base + kObj, 0, 0x40000);
  Put32(filetable::kTableGlobal, kObj);
  Put32(kObj + 8, kVecA);
  Put32(kObj + 24, kVecB);
  Put32(kObj + 120, 0xFFFFFFFFu);  // the free list is empty
  g_base[kObj + 164] = 1;          // the table locks
  std::vector<u8> before(g_base + kObj, g_base + kObj + 0x30000);  // (the object and both vectors; not the stack)
  const u32 full0 = filetable::FullCount();
  for (int fn = 0; fn < 2; ++fn) {
    PPCContext t{};
    t.r1.u64 = kSp;
    t.r3.u64 = 0x70230000;  // the name (the hash fakes don't read it)
    t.r4.u64 = 0x70231000;  // (sub_825B57D0) the file's data, given to the table
    t.r5.u64 = 64;
    g_cs_depth = g_cs_leaves = 0;
    g_freed = 0;
    if (fn == 0) sub_825B5568(t, g_base);
    else sub_825B57D0(t, g_base);
    CHECK(t.r3.s32 == -1);
    CHECK(g_cs_depth == 0);  // unlocked again
    CHECK(std::memcmp(before.data(), g_base + kObj, before.size()) == 0);  // nothing before / in the vectors
    if (fn == 1) CHECK(g_freed == 0x70231000);
  }
  CHECK(filetable::FullCount() == full0 + 2);
}

// Select a Chapter (stagelist.h): with 32 or fewer stages the ctor and release ports do byte for byte what the game's
// do on a 924-byte object; with more, the object gets a slot per stage and the fields after the slots move.
// Select a Chapter's pictures with more than 32 stages: the picked row's and its neighbours', the last 12 shown kept.
void TestPictures() {
  using namespace stagelist;
  constexpr u32 kMgr = 0x70300000, kStages = 0x70301000, kRecs = 0x70304000, kRows = 0x70312000, kObj = 0x70320000, kSp = 0x70338000;
  const auto stages = [&](u32 n) {
    Put32(kStageMgrGlobal, kMgr);
    Put32(kMgr + kStagesBegin, kStages);
    Put32(kMgr + kStagesEnd, kStages + 4 * n);
    for (u32 i = 0; i < n; ++i) {
      Put32(kStages + 4 * i, kRecs + 32 * i);
      Put32(kRecs + 32 * i + 20, 0x1000 + i);  // (the picture's path)
      Put32(kRows + 8 * i, i + 1);             // (the list on Normal: every stage, the last first)
      Put32(kRows + 8 * i + 4, n - 1 - i);
    }
    Allocating(g_base);
    Made(kObj);
    Put32(kObj + 96, 0);
    Put32(kObj + 892 + Shift(kObj), kRows);
    Put32(kObj + 896 + Shift(kObj), kRows + 8 * n);
  };
  const auto show = [&](u32 row) {
    Put32(kObj + 92, row);
    PPCContext c{};
    c.r1.u64 = kSp;
    c.r3.u64 = 0x1234;
    g_slot_asks.clear(), g_slot_releases.clear();
    ShowPictures(c, g_base, kObj);
    CHECK(c.r3.u32 == 0x1234 && c.r1.u32 == kSp);
  };
  ResetForTest();
  stages(32);
  CHECK(!PicturesWhenShown(kObj));
  show(5);
  CHECK(g_slot_asks.empty() && g_slot_releases.empty());  // (the game's own way: the setup asked for all)
  Released(kObj);

  constexpr u32 n = 400;
  stages(n);
  CHECK(PicturesWhenShown(kObj));
  const auto slot = [](u32 row) { return kObj + 120 + 24 * (n - 1 - row); };
  show(0);
  CHECK(g_slot_asks.size() == 2 && g_slot_releases.empty());
  bool first = false;
  for (const auto& [s, path] : g_slot_asks) first |= s == slot(0) && path == 0x1000 + n - 1;
  CHECK(first);
  show(0);
  CHECK(g_slot_asks.empty() && g_slot_releases.empty());
  std::set<u32> here = {slot(0), slot(1)};
  for (u32 row = 1; row < n; ++row) {
    show(row);
    CHECK(g_slot_asks.size() == (row + 1 < n ? 1u : 0u));
    for (const auto& [s, path] : g_slot_asks) CHECK(here.insert(s).second && path == 0x1000 + (s - kObj - 120) / 24);
    for (const u32 s : g_slot_releases) CHECK(here.erase(s) == 1);
    CHECK(here.size() <= kPicturesKept && here.count(slot(row)) && here.count(slot(row - 1)));
  }
  show(100);  // (a jump: its three come again)
  CHECK(g_slot_asks.size() == 3 && g_slot_releases.size() == 3);
  show(n);  // (no such row, no list: nothing)
  CHECK(g_slot_asks.empty() && g_slot_releases.empty());
  Put32(kObj + 896 + Shift(kObj), kRows);
  show(0);
  CHECK(g_slot_asks.empty());
  Released(kObj);
  Put32(kStageMgrGlobal, 0);
  ResetForTest();
}

void TestStageList() {
  using namespace stagelist;
  constexpr u32 kMgr = 0x70300000, kStages = 0x70301000, kObjA = 0x70310000, kObjB = 0x70320000, kSp = 0x70338000;
  constexpr u32 kParent = 0x12345678;
  auto stages = [&](u32 n) {
    Put32(kStageMgrGlobal, kMgr);
    Put32(kMgr + kStagesBegin, kStages);
    Put32(kMgr + kStagesEnd, kStages + 4 * n);
  };
  CHECK(SlotsFor(0) == 32 && SlotsFor(32) == 32 && SlotsFor(33) == 33 && SlotsFor(99) == 99);
  CHECK(BytesFor(32) == 924 && BytesFor(99) == 924 + 67 * 24);
  Put32(kStageMgrGlobal, 0);
  CHECK(StageCount(g_base) == 0 && Allocating(g_base) == 924);
  ResetForTest();

  auto ctor = [&](bool port, u32 obj) {
    PPCContext c{};
    c.r1.u64 = kSp;
    c.r3.u64 = obj;
    c.r4.u64 = kParent;
    if (port) sub_824142B0(c, g_base);
    else gen_sub_824142B0(c, g_base);
  };
  auto release = [&](bool port, u32 obj) {
    PPCContext c{};
    c.r1.u64 = kSp;
    c.r3.u64 = obj;
    g_slot_releases.clear();
    if (port) sub_82414780(c, g_base);
    else gen_sub_82414780(c, g_base);
    return g_slot_releases;
  };
  const u32 span = BytesFor(99) + 64;
  // 6 and 32 stages: the ports against the originals, same bytes and the same slot releases
  for (u32 n : {6u, 32u}) {
    stages(n);
    std::memset(g_base + kObjA, 0xA5, span);
    std::memset(g_base + kObjB, 0xA5, span);
    CHECK(Allocating(g_base) == 924);
    ctor(true, kObjA);
    ctor(false, kObjB);
    CHECK(Slots(kObjA) == 32 && Shift(kObjA) == 0);
    CHECK(std::memcmp(g_base + kObjA, g_base + kObjB, span) == 0);
    const auto ra = release(true, kObjA), rb = release(false, kObjB);
    CHECK(ra.size() == rb.size() && ra.size() == n + 32);
    for (size_t i = 0; i < ra.size() && i < rb.size(); ++i) CHECK(ra[i] - kObjA == rb[i] - kObjB);
    CHECK(std::memcmp(g_base + kObjA, g_base + kObjB, span) == 0);
  }
  // 46 stages: 46 slots, the parent and the lists 14 slots further up, nothing written past the object
  stages(46);
  std::memset(g_base + kObjA, 0xA5, span);
  std::memset(g_base + kObjB, 0xA5, span);
  const u32 bytes = Allocating(g_base);
  CHECK(bytes == 924 + 14 * 24);
  ctor(true, kObjA);
  ctor(false, kObjB);  // (the stock layout, for the slots' bytes)
  CHECK(Slots(kObjA) == 46 && Shift(kObjA) == 14 * 24 && Slots(kObjB) == 32);
  for (u32 i = 0; i < 46; ++i) {
    const u32 s = kObjA + 120 + 24 * i;
    CHECK(Get32(s) == Get32(kObjB + 120) && Get32(s + 4) == 0xFFFFFFFFu && Get32(s + 8) == 0 && Get32(s + 12) == 0);
  }
  CHECK(Get32(kObjA + 920 + 14 * 24) == kParent);
  for (u32 at = 884; at < 920; at += 4) CHECK(Get32(kObjA + at + 14 * 24) == Get32(kObjB + at));
  for (u32 at = bytes; at < span; ++at) CHECK(g_base[kObjA + at] == 0xA5);
  const auto rel = release(true, kObjA);
  CHECK(rel.size() == 46 + 46);
  for (u32 i = 0; i < 46 && 46 + i < rel.size(); ++i) CHECK(rel[46 + i] == kObjA + 120 + 24 * (45 - i));
  for (u32 at = bytes; at < span; ++at) CHECK(g_base[kObjA + at] == 0xA5);
  CHECK(Slots(kObjA) == 32);  // forgotten at the release
  release(false, kObjB);
  ResetForTest();
  // the setup's difficulty: Hard left on in a local game while it is locked is Normal, in the game's data too
  constexpr u32 kGame = 0x70330000;
  for (u32 hard : {0u, 1u})
    for (u32 open : {0u, 1u})
      for (u32 local : {0u, 1u}) {
        g_base[kGame + 4036] = u8(hard), g_base[kGame + 4038] = u8(local), g_base[kObjA + 112] = u8(open);
        const u32 want = hard && !open && local ? 0 : hard;
        CHECK(OpenDifficulty(g_base, kObjA, kGame) == want && g_base[kGame + 4036] == want);
      }
}

// ---- the host's answer to a pick (net/pick_answer.h): 8247CB18's sub-op 3, the game's port ----
int g_join_notices = 0;
void TestPickAnswer() {
  namespace pa = hod::net::pickanswer;
  constexpr u32 kLobby = 0x70350000, kSp = 0x70368000, kMsg = 0x70360000;
  Put32(kModel - 4120 + 19228, kLobby);
  pa::g_join_notice = [] { ++g_join_notices; };
  auto receive = [&](const u8* msg, u32 len) {
    std::memcpy(g_base + kMsg, msg, len);
    PPCContext ctx{};
    ctx.r1.u64 = kSp;
    ctx.r3.u64 = 1;  // (from the host)
    ctx.r4.u64 = kMsg;
    sub_8247CB18(ctx, g_base);
  };
  auto clear = [&] { std::memset(g_base + kLobby + 231, 0, 4); };
  // what the host sends for a pick and a join, and for nothing else
  u8 pick[10] = {0, 2, 0, 0, 1, 0x20}, join[45] = {0, 4}, state[46] = {0, 0}, seated[45] = {0, 1}, out[4];
  CHECK(!pa::Refuse(5, state, sizeof state, out) && !pa::Refuse(5, seated, sizeof seated, out));
  CHECK(!pa::Refuse(2, pick, sizeof pick, out) && !pa::Refuse(5, pick, 1, out));
  // the game's own answers, as the game keeps them
  for (u8 r : {0, 1, 5}) {
    clear();
    const u8 m[4] = {0, 3, 0, r};
    receive(m, 4);
    CHECK(g_base[kLobby + 233] == 1 && g_base[kLobby + 234] == (r ? 1 : 0) && !g_base[kLobby + 231] && !g_base[kLobby + 232]);
  }
  // a pick the host has no character for
  clear();
  CHECK(pa::Refuse(5, pick, sizeof pick, out));
  receive(out, 4);
  CHECK(g_base[kLobby + 233] == 1 && g_base[kLobby + 234] == pa::kNoCharacter && !g_base[kLobby + 231] && g_join_notices == 0);
  // a join: the waiting page sees a seat reply that doesn't let it in, told once
  clear();
  CHECK(pa::Refuse(5, join, sizeof join, out));
  receive(out, 4);
  receive(out, 4);
  CHECK(g_base[kLobby + 231] == 1 && g_base[kLobby + 232] == 1 && g_join_notices == 1);
  // a member seated already stays seated
  clear();
  g_base[kLobby + 231] = 1;
  receive(out, 4);
  CHECK(!g_base[kLobby + 232] && g_join_notices == 1);
  clear();
  pa::g_join_notice = nullptr;
}

// ---- any number of chapters online (chapter_unlocks.h) ----
void TestOnline() {
  namespace co = chapters::online;
  using stagelist::kStageMgrGlobal;
  using stagelist::kStagesBegin;
  using stagelist::kStagesEnd;
  constexpr u32 kMgr = 0x70340000, kList = 0x70341000, kEntries = 0x70342000;
  constexpr u32 kLobby = 0x70350000, kPairs = 0x70351000, kRecord = 0x70352000, kSp = 0x70368000, kMsg = 0x70360000;
  co::ResetForTest();
  // a stage list with chapters 1-6, 7, 12, 40, 99, 127, 300 and 70000
  const std::vector<u32> listed = {1, 2, 3, 4, 5, 6, 7, 12, 40, 99, 127, 300, 70000};
  Put32(kStageMgrGlobal, kMgr);
  Put32(kMgr + kStagesBegin, kList);
  Put32(kMgr + kStagesEnd, kList + 4 * u32(listed.size()));
  for (size_t i = 0; i < listed.size(); ++i) {
    Put32(kList + 4 * u32(i), kEntries + 16 * u32(i));
    Put32(kEntries + 16 * u32(i), listed[i]);
  }
  auto in_list = [&](u32 c) { return std::find(listed.begin(), listed.end(), c) != listed.end(); };

  // the stock u64: Normal low word, Hard high word
  co::Unlock a;
  a.of = {{1, {true, false}}, {32, {true, false}}, {6, {false, true}}, {41, {true, true}}, {300, {true, true}}};
  CHECK(a.ToStock() == ((uint64_t(1) << 37) | (uint64_t(1) << 31) | 1));  // (above 32: not in the stock u64)
  const co::Unlock back = co::Unlock::FromStock(a.ToStock());
  CHECK(back.of.size() == 3 && back.At(1).normal && back.At(32).normal && back.At(6).hard && !back.At(6).normal &&
        !back.At(41).normal);

  // which messages carry a mask
  const u8 op0[2] = {0, 0}, op1[2] = {0, 1}, op4[2] = {0, 4}, op5[2] = {0, 5};
  CHECK(co::MaskedLength(5, op0, 14) == 14 && co::MaskedLength(5, op1, 13) == 13 && co::MaskedLength(5, op4, 13) == 13);
  CHECK(co::MaskedLength(5, op5, 9) == 0 && co::MaskedLength(4, op0, 14) == 0 && co::MaskedLength(5, op0, 1) == 0);

  // Compute: 1-6 from the cleared bytes, 7+ Normal when listed and Hard once chapter 6 is cleared on Normal
  for (u32 hard_open : {0u, 1u}) {
    std::memset(g_base + kModel + 14012, 0, 64);
    g_base[kModel + 14012 + 0 * 2] = 1;      // 1 Normal
    g_base[kModel + 14012 + 2 * 2 + 1] = 1;  // 3 Hard
    g_base[kModel + 14022] = u8(hard_open);  // (6 Normal: the same byte)
    const co::Unlock u = co::Compute(g_base);
    CHECK(u.of.size() == listed.size());
    for (u32 c : {1u, 2u, 3u, 4u, 5u, 6u, 7u, 8u, 12u, 39u, 40u, 99u, 100u, 127u, 128u, 300u, 70000u}) {
      bool n = false, h = false;
      if (in_list(c) && c <= 6) {
        n = g_base[kModel + 14012 + (c - 1) * 2] != 0;
        h = g_base[kModel + 14012 + (c - 1) * 2 + 1] != 0;
      } else if (in_list(c)) {
        n = true;
        h = hard_open != 0;
      }
      CHECK(u.At(c).normal == n && u.At(c).hard == h);
    }
  }

  // Pair / SetPair: 1-32 the game's pairs, the others the store once Fill named the lobby; any other table 0
  for (u32 i = 0; i < 32; ++i) {
    Put32(kLobby + 72 + 4 * i, kPairs + 2 * i);
    g_base[kPairs + 2 * i] = 1;
    g_base[kPairs + 2 * i + 1] = 1;
  }
  const u32 table = kLobby + 72;
  CHECK(co::Pair(g_base, table, 39, 0) == 0);  // (no Fill yet)
  co::Fill(g_base, kLobby);
  CHECK(co::Pair(g_base, table, 39, 0) == 1 && co::Pair(g_base, table, 39, 1) == 1);  // 40 listed, Hard open
  CHECK(co::Pair(g_base, table, 40, 0) == 0 && co::Pair(g_base, table, 98, 0) == 1 && co::Pair(g_base, table, 99, 0) == 0);
  CHECK(co::Pair(g_base, table, 299, 0) == 1 && co::Pair(g_base, table, 300, 0) == 0 && co::Pair(g_base, table, 69999, 1) == 1);
  CHECK(co::Pair(g_base, table + 4, 39, 0) == 0);  // another table
  co::SetPair(g_base, table, 3, 1, 0);
  CHECK(g_base[kPairs + 2 * 3 + 1] == 0 && co::Pair(g_base, table, 3, 1) == 0 && co::Pair(g_base, table, 3, 0) == 1);
  co::SetPair(g_base, table, 50, 0, 1);  // (no such chapter: it stays closed)
  CHECK(co::Pair(g_base, table, 50, 0) == 0);
  co::SetPair(g_base, table, 299, 0, 0);
  CHECK(co::Pair(g_base, table, 299, 0) == 0 && co::Pair(g_base, table, 299, 1) == 1);
  co::SetPair(g_base, table + 4, 39, 0, 0);  // (another table: nothing)
  CHECK(co::Pair(g_base, table, 39, 0) == 1);
  // the stepping's index: room chapter c reads table[c-2] for 2-6, table[c-1] for 7+ ((c+16 or c+17) - 18)
  auto step_index = [](u32 c) { return ((c >= 2 && c <= 6) ? c + 16 : c + 17) - 18; };
  CHECK(step_index(40) == 39 && step_index(6) == 4 && step_index(7) == 6 && step_index(99) == 98);
  CHECK(co::Pair(g_base, table, step_index(40), 0) == 1 && co::Pair(g_base, table, step_index(100), 0) == 0);

  // Narrow: a member takes off what its table says it has not got
  co::Fill(g_base, kLobby);
  co::Unlock m;
  for (u32 c : listed) m.of[c] = {true, true};
  for (u32 c = 8; c <= 32; ++c) m.of[c] = {true, true};
  m.of[40].normal = false;  // no 40
  m.of[2].hard = false;     // no 2 Hard
  m.of.erase(300);          // it hasn't got 300 at all
  co::SetMember(7, m);
  g_base[kRecord] = 7;
  co::Narrow(g_base, kLobby, kRecord);
  CHECK(co::Pair(g_base, table, 299, 0) == 0 && co::Pair(g_base, table, 299, 1) == 0 && co::Pair(g_base, table, 69999, 0) == 1);
  CHECK(co::Pair(g_base, table, 39, 0) == 0 && co::Pair(g_base, table, 39, 1) == 1);
  CHECK(g_base[kPairs + 2 * 1 + 1] == 0 && g_base[kPairs + 2 * 1] == 1 && co::Pair(g_base, table, 98, 0) == 1);
  // a member without one: its record's stock u64 (1-32), nothing above 32
  co::Fill(g_base, kLobby);
  g_base[kRecord] = 9;
  Put32(kRecord + 16, 0xFFFFFFFFu);               // Hard 1-32
  Put32(kRecord + 20, 0xFFFFFFFFu & ~(1u << 11));  // Normal 1-32 but 12
  co::Narrow(g_base, kLobby, kRecord);
  CHECK(g_base[kPairs + 2 * 11] == 0 && g_base[kPairs + 2 * 11 + 1] == 1 && g_base[kPairs] == 1);
  CHECK(co::Pair(g_base, table, 39, 0) == 0 && co::Pair(g_base, table, 98, 1) == 0);
  co::ForgetMember(7);
  co::Unlock gone;
  CHECK(!co::GetMember(7, &gone));

  // Send: a mask message and a stage start go out with their tail (a copy on the stack below r1), any other unchanged
  std::memset(g_base + kModel + 14012, 0, 64);
  g_base[kModel + 14022] = 1;
  const co::Unlock mine = co::Compute(g_base);
  namespace ct = hod::net::chartail;
  static co::Unlock stated;
  co::SetStateUnlocks([](const co::Unlock& now) { return stated = now, uint64_t(0x1234567800000002ull); });
  Put32(co::kGameState + co::kLobbyOff, kLobby);
  Put32(kLobby + co::kRoomRow, 11);  // (the room is on 300)
  hod::chars::looks::SetOwnLook([](u8*) { return hod::ids::Uuid{{0xA1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0xB2}}; });
  struct Case {
    u16 op;
    u32 len;
    bool tail;
  };
  for (const Case& k : {Case{0, 14, true}, Case{1, 13, true}, Case{4, 13, true}, Case{5, 9, false}, Case{0, 13, false},
                        Case{1, 14, false}}) {
    for (u32 i = 0; i < k.len; ++i) g_base[kMsg + i] = u8(0x40 + i);
    if (k.len == 14) g_base[kMsg + 13] = u8(0x80 | ct::WireChapter(300));
    g_base[kMsg] = u8(k.op >> 8);
    g_base[kMsg + 1] = u8(k.op);
    PPCContext c{};
    c.r1.u64 = kSp;
    c.r3.u64 = 5;
    c.r4.u64 = kMsg;
    c.r5.u64 = k.len;
    c.r6.u64 = 0xFF;
    g_sent.clear();
    co::Send(c, g_base);
    CHECK(g_sent.size() == 1 && c.r1.u32 == kSp && c.r3.u32 == 1);
    if (g_sent.size() != 1) continue;
    const SentMsg& s = g_sent[0];
    CHECK(s.type == 5 && s.dest == 0xFF);
    CHECK(std::memcmp(s.bytes.data(), g_base + kMsg, k.len) == 0);
    if (k.tail) {
      CHECK(s.len == k.len + ct::kTailBytes && s.data != kMsg && s.sp < kSp && s.data >= s.sp + 96 &&
            s.data + s.len <= kSp && (s.sp & 15) == 0 && Get32(s.sp) == kSp);
      // (the room's chapter whole, the version of the table that says what is open; hod/net/char_tail.h)
      CHECK(ct::Read(s.bytes.data() + k.len) == (k.op ? 0u : 300u) && stated == mine);
      CHECK(ct::TableVersion(5, s.bytes.data(), s.len) == 0x1234567800000002ull);
      // (the character: the id byte at +2 as a u32, nothing kept wide for it here)
      CHECK(s.bytes.size() == s.len && ct::Offset(5, s.bytes.data(), s.len) == int(k.len + ct::kHeadBytes) &&
            ct::Read(s.bytes.data() + k.len + ct::kHeadBytes) == g_base[kMsg + 2]);
      // (and this PC's look)
      const int look = ct::LookOffset(5, s.bytes.data(), s.len);
      CHECK(look == int(s.len) - 16 && s.bytes[look] == 0xA1 && s.bytes[look + 15] == 0xB2);
    } else {
      CHECK(s.len == k.len && s.data == kMsg && s.sp == kSp);
    }
  }
  hod::chars::looks::SetOwnLook(nullptr);
  CHECK(mine.At(40).normal && mine.At(40).hard && !mine.At(41).normal);

  // A stage start (type 4), and what the receiving ports read from both messages, for any number
  for (u32 row = 0; row < listed.size(); ++row) {
    const u32 chapter = listed[row];
    Put32(kLobby + co::kRoomRow, row);
    for (u32 hard : {0u, 0x80u}) {
      for (u32 i = 0; i < ct::kStartStock; ++i) g_base[kMsg + i] = u8(0x10 + i);
      g_base[kMsg + 4] = u8(hard | ct::WireChapter(chapter));
      PPCContext c{};
      c.r1.u64 = kSp;
      c.r3.u64 = 4;
      c.r4.u64 = kMsg;
      c.r5.u64 = ct::kStartStock;
      g_sent.clear();
      co::Send(c, g_base);
      CHECK(g_sent.size() == 1 && c.r1.u32 == kSp);
      if (g_sent.size() != 1) continue;
      const auto& b = g_sent[0].bytes;
      CHECK(b.size() == ct::kStartBytes && std::memcmp(b.data(), g_base + kMsg, ct::kStartStock) == 0 &&
            ct::Read(b.data() + ct::kStartStock) == chapter);
      std::memcpy(g_base + kMsg + 0x100, b.data(), b.size());
      CHECK(co::ChapterOfStart(g_base, kMsg + 0x100) == chapter);
      ct::Write(g_base + kMsg + 0x200 + 14, chapter);
      CHECK(co::ChapterOfRoom(g_base, kMsg + 0x200, hard | ct::WireChapter(chapter)) == chapter);
    }
  }
  // (no chapter picked: 0 stays 0, whatever follows)
  ct::Write(g_base + kMsg + 0x200 + 14, 77);
  CHECK(co::ChapterOfRoom(g_base, kMsg + 0x200, 0) == 0);

  // PutStockMask: the member's own u64 in our numbers, nothing else of the message
  std::vector<u8> msg(14 + ct::kTailBytes, 0xEE);
  msg[0] = msg[1] = 0;
  co::Unlock ours;
  ours.of = {{1, {true, false}}, {22, {false, true}}, {35, {true, false}}, {300, {true, true}}};
  CHECK(co::PutStockMask(5, msg.data(), u32(msg.size()), ours));
  CHECK(ct::Read64(&msg[5]) == ((uint64_t(1) << (32 + 21)) | 1) && msg[4] == 0xEE && msg[13] == 0xEE);
  CHECK(!co::PutStockMask(4, msg.data(), u32(msg.size()), ours) && !co::PutStockMask(5, msg.data(), 9, ours));
  msg[1] = 5;
  CHECK(!co::PutStockMask(5, msg.data(), u32(msg.size()), ours));
  Put32(co::kGameState + co::kLobbyOff, 0);
  Put32(kStageMgrGlobal, 0);
  co::ResetForTest();
}


// ---- F: the stage start (sub_82593438), the Survival arena (survivalarena.h) ----
// The port against the game's original (gen/survival_start.inc) on the same bytes: co-op, Survival on the game's own stage or one
// it can't play: the same stage manager bytes and the same calls. Survival on a level: the port starts its list position,
// exactly as the original starts that position in co-op (the mode only picks the index).
constexpr u32 kSvMgr = 0x70380000, kSvList = 0x70381000, kSvEntries = 0x70382000, kSvNames = 0x70383000;
constexpr u32 kSvStack = 0x7038F000, kStageMgrGlobal = 0x8291D9C8, kBgmGate = 0x8291D9D0;
constexpr u32 kSvMode = kModel - 4120 + 0xFB8;
std::vector<std::string> g_sv_log;
// the stage's kind is asked at the end of the port (levelrules/stagekind.h): the manager's +12 at each call
std::vector<u32> g_sv_kind;
std::map<std::string, std::vector<uint8_t>> g_sv_files;  // the game's files, for survivalarena's reader
int g_sv_reads = 0;

void SvLog(const char* what, u32 a, u32 b = 0, u32 c = 0) {
  char buf[96];
  std::snprintf(buf, sizeof buf, "%s %08X %08X %08X", what, a, b, c);
  g_sv_log.push_back(buf);
}

}  // namespace
namespace hod::stagekind {
void Chosen(PPCContext&, uint8_t*) { g_sv_kind.push_back(Get32(kSvMgr + 12)); }
}  // namespace hod::stagekind
namespace hod::musiczones {
void ZoneSwitchBody(PPCContext&, uint8_t*) {}  // (test_musiczones.cpp)
}  // namespace hod::musiczones
// (the lobby pages' invite list: tests/test_invite_game.cpp)
namespace hod::formtitle {
void Draw(PPCContext&, uint8_t*, uint32_t) {}  // (test_form_title.cpp)
}  // namespace hod::formtitle
namespace hod::invite {
void Press(PPCContext&, uint8_t*, uint32_t, const Lobby&) {}
bool Window(PPCContext&, uint8_t*, uint32_t, const Lobby&) { return false; }
uint32_t StateForBar(uint8_t*, uint32_t, const Lobby&) { return 0; }
void OnlyRow(uint8_t*, uint32_t, const Lobby&) {}
}  // namespace hod::invite
namespace {

struct SvRun {
  std::vector<std::string> log;
  std::vector<u8> mgr;
};

SvRun SvStart(PPCFunc* fn, u32 mode, u32 index) {
  Put32(kSvMgr + 12, 0xFFFFFFFFu);
  Put32(kSvMgr + 16, 0);
  for (u32 o = 104; o < 180; o += 4) Put32(kSvMgr + o, 0);
  Put32(kSvMode, mode);
  g_sv_log.clear();
  PPCContext ctx = gen_harness::NewContext(kSvStack);
  ctx.r3.u64 = index;
  ctx.r4.u64 = 0x5A;
  fn(ctx, g_base);
  SvRun r{g_sv_log, std::vector<u8>(g_base + kSvMgr, g_base + kSvMgr + 0x100)};
  return r;
}

void TestSurvival() {
  const u32 saved_mgr = Get32(kStageMgrGlobal), saved_gate = Get32(kBgmGate), saved_mode = Get32(kSvMode);
  // three stages: chapter 1 (stage00_00), 2 (stage01_00), 20 (the arena, stage20_00), each with BGM name strings
  const char* names[] = {"stage00_00", "stage01_00", "stage20_00"};
  const u32 chapters_of[] = {1, 2, 20};
  Put32(kStageMgrGlobal, kSvMgr);
  Put32(kBgmGate, 1);
  Put32(kSvMgr + 204, kSvList);
  Put32(kSvMgr + 208, kSvList + 12);
  for (u32 i = 0; i < 3; ++i) {
    const u32 e = kSvEntries + i * 0x100;
    Put32(kSvList + 4 * i, e);
    std::memset(g_base + e, 0, 0x100);
    Put32(e + 0, chapters_of[i]);
    Put32(e + 16, kSvNames + i * 0x20);
    std::memcpy(g_base + kSvNames + i * 0x20, names[i], std::strlen(names[i]) + 1);
    Put32(e + 28, 0x1100 + i);
    Put32(e + 32, 0x2200 + i);
    for (u32 o : {36u, 64u, 92u}) Put32(e + o + 24, 3);  // (short strings: the text in place at +4)
  }
  for (u32 ch = 0; ch < 33; ++ch)
    for (u32 k = 0; k < 3; ++k) Put32(kModel + 13520 + ch * 12 + k * 4, 0);
  Put32(kModel + 13520 + 20 * 12 + 4, 0xB6B6);  // (the arena's chapter has one picked BGM key)

  // chapter 20's package "DLC20" is the third; its two Survival set files, and chapter 2's (the game's own: no drive)
  constexpr u32 kPkgs = 0x70384000, kRoom = 0x70386000;
  constexpr u32 kChosen = kModel - 4120 + 0xFC3, kRoomAt = kModel - 4120 + 19228;
  const u32 saved_pkgs = Get32(0x8291D9D4), saved_room = Get32(kRoomAt), saved_chosen = chars::GetWideByte(g_base, kChosen);
  Put32(0x8291D9D4, kPkgs), Put32(kPkgs + 4, kPkgs + 0x100), Put32(kPkgs + 8, kPkgs + 0x100 + 3 * 36);
  std::memset(g_base + kPkgs + 0x100, 0, 3 * 36);
  std::memcpy(g_base + kPkgs + 0x100 + 2 * 36, "DLC20", 6);
  Put32(kSvEntries + 4, 0xFFFFFFFFu), Put32(kSvEntries + 0x100 + 4, 0xFFFFFFFFu), Put32(kSvEntries + 0x200 + 4, 2);
  Put32(kRoomAt, kRoom);
  std::memset(g_base + kRoom, 0, 0x1000);
  struct Files {
    static bool Read(const std::string& path, uint8_t* head, size_t n, size_t* got, uint64_t* size) {
      ++g_sv_reads;
      const auto it = g_sv_files.find(path);
      if (it == g_sv_files.end()) return false;
      *got = std::min(n, it->second.size());
      std::memcpy(head, it->second.data(), *got);
      *size = it->second.size();
      return true;
    }
  };
  const std::string set = "DLC20:\\data\\stage\\survival_set.dat", hard = "DLC20:\\data\\stage\\survival_set_hard.dat";
  std::vector<uint8_t> good(0x24, 0);
  std::memcpy(good.data(), "SSD*", 4);
  good[7] = 0x20, good[0x19] = 1;  // (one start, at 0x20)
  const auto files = [&](std::map<std::string, std::vector<uint8_t>> now) {
    g_sv_files = std::move(now);
    survivalarena::ListMade();
  };
  const auto choose = [&](u32 row) { chars::PutWideByte(g_base, kChosen, row, chars::Narrow::kStage); };
  survivalarena::SetReader(&Files::Read);
  const std::string none, arena = "stage20_00", missing = "stage77_00";
  // which stages Survival plays
  auto cut = good, starts0 = good, other = good;
  cut.pop_back(), starts0[0x19] = 0, other[3] = '+';
  for (const auto& bad : {std::vector<uint8_t>{}, std::vector<uint8_t>(good.begin(), good.begin() + 0x18), cut, starts0, other}) {
    files({{set, good}, {hard, bad}});
    CHECK(survivalarena::Plays(g_base, 0) && !survivalarena::Plays(g_base, 1) && !survivalarena::Plays(g_base, 2) && !survivalarena::Any(g_base));
  }
  files({{set, good}});
  CHECK(!survivalarena::Any(g_base));
  // ... with none of them the menus' functions say what the game does
  const auto room = [&](u32 coop, u32 number, u32 row) {
    g_base[kRoom + 4] = static_cast<u8>(coop);
    chars::PutWideByte(g_base, kRoom + 2356, number, chars::Narrow::kChapter);
    Put32(kRoom + 200, row);
  };
  const auto number = [&] { return chars::GetWideByte(g_base, kRoom + 2356); };
  survivalarena::ResetForTest(&arena);
  room(0, 5, 7);
  CHECK(survivalarena::FormNumber(g_base, kRoom, 5) == 5 && !survivalarena::RoomPlays(g_base, kRoom) && survivalarena::KeptNumber(g_base, kRoom) == 1);
  survivalarena::NewRoom(g_base, kRoom), survivalarena::RoomIs(g_base, kRoom, 2);
  CHECK(number() == 5 && Get32(kRoom + 200) == 0 && !survivalarena::Chose(g_base, 0) && !survivalarena::Chose(g_base, 2));
  // both files: the level is one of them
  files({{set, good}, {hard, good}});
  g_sv_reads = 0;
  CHECK(survivalarena::Any(g_base) && survivalarena::Plays(g_base, 2) && !survivalarena::Plays(g_base, 1) && !survivalarena::Plays(g_base, 3));
  CHECK(survivalarena::PlaysChapter(g_base, 20) && survivalarena::PlaysChapter(g_base, 1) && !survivalarena::PlaysChapter(g_base, 2) &&
        !survivalarena::PlaysChapter(g_base, 99) && !survivalarena::PlaysChapter(g_base, 0) && g_sv_reads == 2);
  // Create a Team: the old choice once, then the last one; a co-op room is left alone
  survivalarena::ResetForTest(&arena);
  room(0, 5, 7);
  CHECK(survivalarena::FormNumber(g_base, kRoom, 5) == 20);
  CHECK(!survivalarena::Chose(g_base, 0) && survivalarena::FormNumber(g_base, kRoom, 5) == 1);
  CHECK(survivalarena::Chose(g_base, 2) && survivalarena::FormNumber(g_base, kRoom, 5) == 20);
  for (const std::string* c : {&none, &missing}) {
    survivalarena::ResetForTest(c);
    CHECK(survivalarena::FormNumber(g_base, kRoom, 5) == 1);
  }
  CHECK(survivalarena::FormTakes(g_base, 2) && survivalarena::FormTakes(g_base, 0) && !survivalarena::FormTakes(g_base, 1));
  // the room
  u32 level = 9;
  room(0, 20, 7);
  CHECK(survivalarena::RoomPlays(g_base, kRoom) && survivalarena::KeptNumber(g_base, kRoom) == 20 && survivalarena::InRoom(g_base, &level) && level == 20);
  survivalarena::NewRoom(g_base, kRoom);
  CHECK(Get32(kRoom + 200) == 2);
  room(0, 0, 2);
  survivalarena::NewRoom(g_base, kRoom);
  CHECK(Get32(kRoom + 200) == 0 && !survivalarena::RoomPlays(g_base, kRoom) && survivalarena::InRoom(g_base, &level) && level == 0);
  for (const auto& [row, now] : {std::pair<u32, u32>{2, 20}, {0, 1}, {1, 1}, {0xFFFFFFFFu, 1}}) {
    room(0, 2, 0);
    survivalarena::RoomIs(g_base, kRoom, row);
    CHECK(number() == now);
  }
  room(1, 5, 7);
  survivalarena::NewRoom(g_base, kRoom), survivalarena::RoomIs(g_base, kRoom, 2);
  CHECK(number() == 5 && Get32(kRoom + 200) == 0 && survivalarena::FormNumber(g_base, kRoom, 5) == 5 && survivalarena::FormTakes(g_base, 1) &&
        !survivalarena::InRoom(g_base, &level) && level == 0);
  for (const auto& [n, row] : {std::pair<u32, u32>{1, 0}, {2, 1}, {20, 2}, {99, 0}}) {   // (co-op: the chapter's place; 99 isn't here)
    room(1, n, 7);
    survivalarena::NewRoom(g_base, kRoom);
    CHECK(number() == n && Get32(kRoom + 200) == row);
  }
  // co-op: the port is the original
  choose(1);
  SvRun g = SvStart(gen_sub_82593438, 1, 2), p = SvStart(sub_82593438, 1, 2);
  CHECK(g.mgr == p.mgr && g.log == p.log && Get32(kSvMgr + 12) == 2);
  g = SvStart(gen_sub_82593438, 1, 1), p = SvStart(sub_82593438, 1, 1);
  CHECK(g.mgr == p.mgr && g.log == p.log && Get32(kSvMgr + 12) == 1);
  // Survival on the game's own stage, on one it can't play and on a position past the list: index 0, as the original
  for (const u32 row : {0u, 1u, 3u}) {
    choose(row);
    g = SvStart(gen_sub_82593438, 2, 2), p = SvStart(sub_82593438, 2, 2);
    CHECK(g.mgr == p.mgr && g.log == p.log && Get32(kSvMgr + 12) == 0 && Get32(kSvMgr + 16) == 1);
  }
  // Survival on the level: its list position and chapter, whatever index the caller passes; everything else as the
  // original starting that position
  choose(2);
  for (u32 idx : {0u, 1u, 2u}) {
    p = SvStart(sub_82593438, 2, idx);
    CHECK(Get32(kSvMgr + 12) == 2 && Get32(kSvMgr + 16) == 20);
    g = SvStart(gen_sub_82593438, 1, 2);
    CHECK(g.mgr == p.mgr && g.log == p.log);
  }
  // a list in package order, a higher chapter before this one: the stage's own music all the same (the original stops at
  // the higher one: no music). A sorted list is above: port and original alike
  Put32(kSvEntries, 33), Put32(kSvEntries + 0x200, 32);
  Put32(kModel + 13520 + 20 * 12 + 4, 0);
  g = SvStart(gen_sub_82593438, 1, 2), p = SvStart(sub_82593438, 1, 2);
  CHECK(g.log != p.log);
  const auto mixed = p.log;
  Put32(kSvEntries, 1);
  g = SvStart(gen_sub_82593438, 1, 2);
  CHECK(mixed == g.log && mixed.size() > 0);
  Put32(kSvEntries + 0x200, 20);
  Put32(kModel + 13520 + 20 * 12 + 4, 0xB6B6);
  // the kind is asked once per start, when +12 holds the stage (-1 before: SvStart)
  g_sv_kind.clear();
  SvStart(sub_82593438, 1, 2);
  SvStart(sub_82593438, 2, 0);
  CHECK((g_sv_kind == std::vector<u32>{2, 2}));
  // a stage already running (+12 != -1): neither starts one
  Put32(kSvMgr + 12, 1);
  Put32(kSvMode, 2);
  {
    PPCContext ctx = gen_harness::NewContext(kSvStack);
    ctx.r3.u64 = 2;
    sub_82593438(ctx, g_base);
    CHECK(Get32(kSvMgr + 12) == 1);
    CHECK(g_sv_kind.size() == 3 && g_sv_kind.back() == 1);  // (asked there too: stagekind.cpp sees nothing changed)
  }
  // Find / Index on their own
  CHECK(survivalarena::Find(g_base, kSvMgr, "stage01_00") == 1 && survivalarena::Find(g_base, kSvMgr, "x") == -1);
  CHECK(survivalarena::Find(g_base, 0, "stage01_00") == -1);
  CHECK(survivalarena::Index(g_base, kSvMgr, true) == 2 && survivalarena::Index(g_base, 0) == 0);
  survivalarena::ResetForTest(nullptr);  // (the file: HOD_FEATURE_DATA is not set here, so no old choice)
  room(0, 5, 7);
  CHECK(survivalarena::FormNumber(g_base, kRoom, 5) == 1);
  // the package went: the list is made again, and nothing is played by what was known
  files({});
  CHECK(survivalarena::Index(g_base, kSvMgr) == 0 && !survivalarena::Any(g_base));
  survivalarena::SetReader(nullptr);
  Put32(0x8291D9D4, saved_pkgs), Put32(kRoomAt, saved_room), choose(saved_chosen);
  // the parser
  std::string st;
  char why[200];
  auto P = [&](const char* t) { return survivalarena::Parse(t, std::strlen(t), &st, why, sizeof why); };
  CHECK(P("survivalarena 1\nstage31_99\n") && st == "stage31_99");
  CHECK(P("survivalarena 1\r\n\r\nstage31_99\r\n") && st == "stage31_99");
  CHECK(!P("") && st.empty());
  CHECK(!P("survivalarena 1\n") && st.empty());
  CHECK(!P("survivalarena 2\nstage31_99\n"));
  CHECK(!P("survivalarena 1\nstage31_99\nstage32_00\n") && st.empty());
  CHECK(!P("survivalarena 1\nstage 31\n"));
  CHECK(!P("survivalarena 1\nstage/31\n"));
  CHECK(!P("survivalarena 1\naaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\n"));
  Put32(kStageMgrGlobal, saved_mgr);
  Put32(kBgmGate, saved_gate);
  Put32(kSvMode, saved_mode);
}

// ---- the Mod Loader's music choices for chapters above 32 (chapter_music.h) ----
void TestChapterMusicFile() {
  namespace cm = chaptermusic;
  std::string why;
  // the text: hodlib/chaptermusic.py's own form
  CHECK(cm::SetText(R"({"format":1,"chapters":{"40":{"stage":"BGM_3_1","boss":"","extra":"BGM_X.1-a"},"120":{"boss":"BGM_9_9"}}})", &why) && cm::Count() == 3);
  // what the tools can't have written is left out, the rest stays
  CHECK(cm::SetText(R"({"format":1,"new":[1],"chapters":{"32":{"stage":"A"},"0":{"stage":"A"},"x":{"stage":"A"},"-40":{"stage":"A"},"99999999":{"stage":"A"},"999999999999":{"stage":"A"},)"
                    R"("41":5,"42":{"stage":"no space","boss":7,"extra":"12345678901234567890123456789012"},"43":{"stage":"OK","other":{}}}})", &why) && cm::Count() == 1);
  CHECK(cm::SetText(R"({"format":1,"chapters":{}})", &why) && cm::Count() == 0);
  // a damaged or another file: no choices, also none of the ones before
  for (const char* bad : {"", "{", "[]", "7", "{\"format\":2,\"chapters\":{}}", "{\"chapters\":{}}", "{\"format\":1}", "{\"format\":1,\"chapters\":[]}",
                          "{\"format\":1,\"chapters\":{\"40\":{\"stage\":\"BGM_1\"}", "{\"format\":\"1\",\"chapters\":{}}"}) {
    CHECK(cm::SetText(R"({"format":1,"chapters":{"40":{"stage":"A"}}})", &why) && cm::Count() == 1);
    why.clear();
    CHECK(!cm::SetText(bad, &why) && cm::Count() == 0 && !why.empty());
  }
  // the file: three folders above the packages'
  namespace fs = std::filesystem;
  const fs::path root = fs::temp_directory_path() / "hod_test_chapter_music";
  std::error_code ec;
  fs::remove_all(root, ec);
  const fs::path content = root / "0000000000000000" / "58410A7A" / "00000002", dir = root / "hodmods" / "_chapters";
  const auto write = [&](const char* t) { std::ofstream(dir / "music.json", std::ios::binary) << t; };
  CHECK(cm::SetText(R"({"format":1,"chapters":{"40":{"stage":"A"}}})", &why));
  cm::Read(content);  // (no file: the last launch's are gone)
  CHECK(cm::Count() == 0);
  fs::create_directories(dir);
  write(R"({"format":1,"chapters":{"40":{"stage":"A","boss":"B"}}})");
  cm::Read(content);
  CHECK(cm::Count() == 2);
  write("{\"format\":1,");
  cm::Read(content);
  CHECK(cm::Count() == 0);
  fs::remove(dir / "music.json", ec);
  fs::create_directory(dir / "music.json", ec);  // (a folder of that name)
  cm::Read(content);
  CHECK(cm::Count() == 0);
  fs::remove_all(root, ec);

  // the stage start: chapter 40 third in the list, a manager that has two of the tracks (its map: head, node, node)
  constexpr u32 kM = 0x70388000, kHead = kM + 0x100, kA = kM + 0x140, kB = kM + 0x180;
  const u32 saved_mgr = Get32(kStageMgrGlobal), saved_gate = Get32(kBgmGate), saved_mode = Get32(kSvMode);
  const u32 a = musiczones::CueKey("BGM_3_1"), b = musiczones::CueKey("BGM_PACK");
  std::memset(g_base + kM, 0, 0x200);
  Put32(kM + 28, kHead), Put32(kHead + 4, kA), g_base[kHead + 21] = 1;
  Put32(kA + 0, b < a ? kB : kHead), Put32(kA + 8, b < a ? kHead : kB), Put32(kA + 12, a), Put32(kA + 16, 5);
  Put32(kB + 0, kHead), Put32(kB + 8, kHead), Put32(kB + 12, b), Put32(kB + 16, 6);
  Put32(kStageMgrGlobal, kSvMgr), Put32(kBgmGate, kM);
  Put32(kSvMgr + 204, kSvList), Put32(kSvMgr + 208, kSvList + 12);
  const u32 numbers[] = {1, 32, 40};
  for (u32 i = 0; i < 3; ++i) {
    const u32 e = kSvEntries + i * 0x100;
    Put32(kSvList + 4 * i, e);
    std::memset(g_base + e, 0, 0x100);
    Put32(e, numbers[i]);
    for (u32 o : {36u, 64u, 92u}) Put32(e + o + 24, 3);
  }
  const auto own = [](u32 slot) { return kSvEntries + 0x200 + 36 + slot * 28 + 4; };  // (the level's own cue names)
  const auto played = [&](u32 index) {
    const auto r = SvStart(sub_82593438, 1, index);
    std::vector<std::string> out;
    for (const auto& l : r.log)
      if (l.rfind("bgm_", 0) == 0) out.push_back(l);
    return out;
  };
  const auto name = [](u32 at) { char t[96]; std::snprintf(t, sizeof t, "bgm_name %08X %08X %08X", at, 0, 0); return std::string(t); };
  const auto play = [](u32 s, u32 bo, u32 x) { char t[96]; std::snprintf(t, sizeof t, "bgm_play %08X %08X %08X", s, bo, x); return std::string(t); };
  const auto keys = [&](u32 c, u32 s, u32 bo, u32 x) {
    chapters::Record r = chapters::Get(g_base, kModel, c);
    r.bgm[0] = s, r.bgm[1] = bo, r.bgm[2] = x;
    chapters::Set(g_base, kModel, c, r);
  };
  keys(40, 0, 0, 0), keys(32, 0x3201, 0x3202, 0x3203);
  cm::SetText(R"({"format":1,"chapters":{}})", &why);
  const auto level = played(2);  // the level's own three
  CHECK(level.size() == 4 && level[0] == name(own(0)) && level[1] == name(own(1)) && level[2] == name(own(2)));
  // the choices, each in its own slot; what isn't chosen is the level's own
  cm::SetText(R"({"format":1,"chapters":{"40":{"stage":"BGM_3_1","boss":"","extra":"BGM_PACK"}}})", &why);
  auto now = played(2);
  CHECK(now.size() == 2 && now[0] == name(own(1)) && now[1].rfind(play(a, 0, 0).substr(0, 17), 0) == 0 && now[1].substr(27) == play(a, 0, b).substr(27));
  // before the choice of the game's own menu, which counts in the slot without one; the save's section is left as it was
  keys(40, 0x4001, 0x4002, 0x4003);
  const auto before = chapters::Get(g_base, kModel, 40);
  now = played(2);
  CHECK(now.size() == 1 && now[0] == play(a, 0x4002, b) && chapters::Get(g_base, kModel, 40) == before);
  // a track that isn't in the game: the level's own in that slot, whatever the menu's choice was
  cm::SetText(R"({"format":1,"chapters":{"40":{"stage":"BGM_GONE","boss":"BGM_PACK"}}})", &why);
  now = played(2);
  CHECK(now.size() == 2 && now[0] == name(own(0)) && now[1].substr(18) == play(0, b, 0x4003).substr(18));
  // a choice of another chapter, or no file: the menu's
  cm::SetText(R"({"format":1,"chapters":{"41":{"stage":"BGM_3_1"}}})", &why);
  now = played(2);
  CHECK(now.size() == 1 && now[0] == play(0x4001, 0x4002, 0x4003));
  // chapters 1-32 are the save's, as in the game
  cm::SetText(R"({"format":1,"chapters":{"32":{"stage":"BGM_3_1"}}})", &why);
  now = played(1);
  CHECK(now.size() == 1 && now[0] == play(0x3201, 0x3202, 0x3203));
  keys(32, 0, 0, 0), keys(40, 0, 0, 0);
  cm::SetText("", &why);
  Put32(kStageMgrGlobal, saved_mgr), Put32(kBgmGate, saved_gate), Put32(kSvMode, saved_mode);
}

// ---- E, the stage task's state 5 (0x8247A450): everything is loaded; a loading page (34, 35) is told to close ----
constexpr u32 kStTask = 0x70380000, kStBook = 0x70381000, kStBookRef = 0x70382000, kStPage = 0x70383000;
constexpr u32 kStData = 0x70384000, kStStack = 0x7038F000;
constexpr u32 kStBookGlobal = 0x8291D954;
bool g_st_ready = false;

// One update of the stage task in state 5, offline (local 1) or online, the book's active page slot and its page given
void StRun(bool ready, bool local, u32 slot, u32 type) {
  std::memset(g_base + kStTask, 0, 0x100);
  std::memset(g_base + kStBook, 0, 0x400);
  std::memset(g_base + kStPage, 0, 0x100);
  std::memset(g_base + kStData, 0, 0x400);
  Put32(kStTask + 32, 5);
  Put32(kStBookGlobal, kStBookRef);
  Put32(kStBookRef, kStBook);
  Put32(kStBook + 832, slot);
  for (u32 i = 0; i < 4; ++i) Put32(kStBook + 800 + 8 * i, i == slot ? kStPage : 0);
  Put32(kStPage + 128, type);
  Put32(kStPage + 156, kStData);
  g_base[kModel - 4120 + 4038] = local;
  g_st_ready = ready;
  PPCContext ctx = gen_harness::NewContext(kStStack);
  ctx.r3.u64 = kStTask;
  sub_82479998(ctx, g_base);
  CHECK(ctx.r3.u32 == 1);  // (the task goes on)
}

void TestStageLoaded() {
  const u8 saved = g_base[kModel - 4120 + 4038];
  // What a read through page 0 would find: a loading page whose data's "close" byte shows the write
  Put32(0x80, 34);
  Put32(0x9C, 0x200);
  g_base[0x200 + 972] = 0;
  for (const u32 type : {34u, 35u}) {
    StRun(true, true, 1, type);
    CHECK(Get32(kStTask + 32) == 7 && g_base[kStData + 972] == 1);
    StRun(false, true, 1, type);  // not loaded yet
    CHECK(Get32(kStTask + 32) == 5 && g_base[kStData + 972] == 0);
  }
  StRun(true, true, 1, 39);  // another page is left alone
  CHECK(Get32(kStTask + 32) == 7 && g_base[kStData + 972] == 0);
  // The loading page closed itself (30 s): no active page. The stage goes on and nothing is written
  StRun(true, true, 0xFFFFFFFF, 34);
  CHECK(Get32(kStTask + 32) == 7 && g_base[0x200 + 972] == 0);
  StRun(true, false, 0xFFFFFFFF, 34);
  CHECK(Get32(kStTask + 32) == 6 && g_base[0x200 + 972] == 0);
  // an active slot that holds no page
  StRun(true, true, 1, 34);
  Put32(kStBook + 800 + 8, 0);
  Put32(kStTask + 32, 5);
  g_base[0x200 + 972] = 0;
  PPCContext ctx = gen_harness::NewContext(kStStack);
  ctx.r3.u64 = kStTask;
  sub_82479998(ctx, g_base);
  CHECK(Get32(kStTask + 32) == 7 && g_base[0x200 + 972] == 0);
  g_base[kModel - 4120 + 4038] = saved;
}

// ---- E, the stage task's state 3 (0x8247A1C4) with looks (chars/looks_stage.h): a player's look is known before the player is
// made, and the player gets its base color ----
namespace lk = chars::looks;
constexpr u32 kPlPlayer = 0x70385000, kPlCtrl = 0x70386000, kPlNet = 0x70387000, kPlMembers = 0x70388000;
constexpr u32 kPlVt = 0x90000000;
struct PlMade {
  u32 slot, color;
  std::string look;  // the slot's look when the player was made
};
std::vector<PlMade> g_pl_made;
u32 g_pl_members = 0, g_pl_vt144 = 2;

std::string PlLook(u32 slot) {
  const auto l = lk::PlayerLook(slot);
  return l ? l->name : "";
}
void PlRun(bool local, u32 state) {
  std::memset(g_base + kStTask, 0, 0x100);
  Put32(kStTask + 32, state);
  g_base[kModel - 4120 + 4038] = local;
  g_pl_made.clear();
  gen_harness::g_resolve = [](u32 a) -> PPCFunc* {
    static PPCFunc* const none = [](PPCContext&, u8*) {};
    static PPCFunc* const char_id = [](PPCContext& ctx, u8*) { ctx.r3.u64 = g_pl_vt144; };
    static PPCFunc* const count = [](PPCContext& ctx, u8*) { ctx.r3.u64 = g_pl_members; };
    return a == kPlVt + 24 ? none : a == kPlVt + 576 ? char_id : a == kPlVt + 52 ? count : nullptr;
  };
  PPCContext ctx = gen_harness::NewContext(kStStack);
  ctx.r3.u64 = kStTask;
  sub_82479998(ctx, g_base);
}
u32 PlRow() { return g_base[kPlPlayer + 88] << 8 | g_base[kPlPlayer + 89]; }

void TestStageLooks() {
  namespace lf = looks_fakes;
  const u8 saved = g_base[kModel - 4120 + 4038], color = g_base[kModel - 4120 + 4034];
  const u32 table = Get32(0x8291D968), mgr = Get32(0x8291D9C8);
  Put32(0x8291D968, kPlMembers + 0x800);
  Put32(0x8291D9C8, 0);
  Put32(kPlPlayer + 2340, kPlCtrl);
  for (const u32 o : {24u, 576u}) Put32(kPlCtrl + 0x100 + o, kPlVt + o);
  Put32(kPlCtrl, kPlCtrl + 0x100);
  Put32(0x829034E0 + 32, kPlNet);
  Put32(kPlNet, kPlNet + 0x100);
  Put32(kPlNet + 0x100 + 52, kPlVt + 52);
  chars::SetCurrentId(g_base, kModel - 4120, 2);
  g_base[kModel - 4120 + 4034] = 6;
  const auto red = lf::Make(1, 2, 3), blue = lf::Make(2, 4, 5);
  lf::Install({red, blue});
  // without a session: no look, then one; what an earlier stage left is gone
  lk::SetPlayer(0, std::make_shared<const lk::Look>(blue));
  lk::SetPlayer(3, std::make_shared<const lk::Look>(blue));
  PlRun(true, 3);
  CHECK(g_pl_made.size() == 1 && g_pl_made[0].look.empty() && PlRow() == 6 && PlLook(3).empty());
  lf::g_local = std::make_shared<const lk::Look>(red);
  PlRun(true, 3);
  CHECK(g_pl_made.size() == 1 && g_pl_made[0].slot == 0 && g_pl_made[0].look == red.name && PlRow() == 3);
  g_pl_vt144 = 16;  // (a controller that answers 16 has row 0, as in the game)
  lf::g_local = nullptr;
  PlRun(true, 3);
  CHECK(PlRow() == 0);
  g_pl_vt144 = 2;
  lf::g_local = std::make_shared<const lk::Look>(red);
  // a session of five: member 11 is this PC's (character 2, given color 1 by the host); 10 wears blue; 12 none; 13 a
  // look not installed; 14 a character this PC hasn't got
  g_pl_members = 5;
  const u32 characters[] = {4, 2, 4, 4, 99};
  for (u32 i = 0; i < 5; ++i) {
    g_base[kPlMembers + 40 * i + 1] = u8(characters[i]);
    g_base[kPlMembers + 40 * i + 2] = 1;
  }
  lk::SetMember(10, blue.uuid);
  lk::SetMember(13, lf::UuidN(777));
  lk::SetMember(14, blue.uuid);
  lk::SetPlayer(5, std::make_shared<const lk::Look>(blue));
  PlRun(false, 3);
  CHECK(g_pl_made.size() == 5 && PlLook(5).empty());
  const std::string looks[] = {blue.name, red.name, "", "", ""};
  const u32 colors[] = {5, 3, 1, 1, 1};
  for (u32 i = 0; i < g_pl_made.size(); ++i)
    CHECK(g_pl_made[i].slot == i && g_pl_made[i].look == looks[i] && g_pl_made[i].color == colors[i]);
  lf::Reset();
  chars::ResetCurrent();
  g_base[kModel - 4120 + 4038] = saved;
  g_base[kModel - 4120 + 4034] = color;
  Put32(0x8291D968, table);
  Put32(0x8291D9C8, mgr);
  gen_harness::g_resolve = nullptr;
}

// The loading page's question at this age (the fake original below: yes from 30 s on)
bool LpCloses(float age) {
  u32 bits;
  std::memcpy(&bits, &age, 4);
  Put32(kStPage + 144, bits);
  PPCContext ctx = gen_harness::NewContext(kStStack);
  ctx.r3.u64 = kStPage;
  sub_82422CD8(ctx, g_base);
  return ctx.r3.u32 != 0;
}

void TestLoadingPage() {
  using namespace loadingpage;
  g_watch.Note(0);
  CHECK(!LpCloses(29.9f) && LpCloses(30.0f));  // no stage task, or one before its load
  g_watch.Note(1);                             // a guest that waits for the host's start
  CHECK(!LpCloses(29.9f) && LpCloses(30.0f) && LpCloses(300.0f));
  for (const u32 state : {2u, 3u, 4u, 5u}) {
    for (int frame = 0; frame < 200; ++frame) {  // (a load of any length)
      g_watch.Note(state);
      if (LpCloses(30.0f + frame)) CHECK(!"closed while the stage loads");
    }
  }
  for (const u32 state : {6u, 7u, 11u, 12u, 22u, 0u, 1u}) {  // the load is over, or a new stage
    g_watch.Note(3);
    g_watch.Note(state);
    CHECK(LpCloses(30.0f));
  }
  g_watch.Note(3);  // the task went away while it loaded: the page closes a moment later, and stays the game's
  for (u32 i = 0; i < kMaxAsks; ++i) CHECK(!LpCloses(31.0f));
  CHECK(LpCloses(31.0f) && LpCloses(31.0f));
  // the stage task's own note: a run in state 5 that is not loaded yet
  StRun(false, true, 1, 34);
  CHECK(!LpCloses(31.0f));
  // it loads, says so to the page (+972), and from its next state on the note is gone
  StRun(true, true, 1, 34);
  CHECK(Get32(kStTask + 32) == 7 && g_base[kStData + 972] == 1);
}

}  // namespace

extern "C" REX_FUNC(__imp__sub_82422CD8) {  // (the game's: lfs +144, fcmpu 30.0)
  const u32 bits = Get32(ctx.r3.u32 + 144);
  float age;
  std::memcpy(&age, &bits, 4);
  ctx.r3.u64 = age >= 30.0f;
}
extern "C" REX_FUNC(__savegprlr_19) {}
extern "C" REX_FUNC(__restgprlr_19) {}
extern "C" REX_FUNC(__savefpr_28) {}
extern "C" REX_FUNC(__restfpr_28) {}
extern "C" REX_FUNC(sub_82596E80) {}
extern "C" REX_FUNC(sub_8245C990) { g_pl_made.push_back({ctx.r4.u32, 0, PlLook(ctx.r4.u32)}); }
extern "C" REX_FUNC(sub_8245CD58) { ctx.r3.u64 = kPlPlayer; }
extern "C" REX_FUNC(sub_8245C808) {}
extern "C" REX_FUNC(sub_825FC4B0) { ctx.r3.u64 = 0; }
extern "C" REX_FUNC(sub_82441B70) { ctx.r3.u64 = 10 + ctx.r3.u32; }
extern "C" REX_FUNC(sub_82441B00) { ctx.r3.u64 = 11; }
extern "C" REX_FUNC(sub_824021F8) { ctx.r3.u64 = kPlMembers + 40 * (ctx.r4.u32 - 10); }
extern "C" REX_FUNC(sub_8245C6E8) { ctx.r3.s64 = ctx.r3.u32 == 99 ? -1 : 1; }
extern "C" REX_FUNC(sub_8247B9D0) { g_pl_made.push_back({ctx.r7.u32, ctx.r8.u32, PlLook(ctx.r7.u32)}); }
extern "C" REX_FUNC(sub_8247D850) {}
extern "C" REX_FUNC(sub_8247C240) { ctx.r3.u64 = g_st_ready; }  // everything of the stage is loaded

int main() {
  gen_harness::GuestMem mem;
  g_mem = &mem;
  g_base = mem.base();
  mem.Map(0x82930000, 0x10000);
  mem.Map(0x70000000, 0x110000);  // the lobby table and the stack for the fake file calls
  mem.Map(0x8291D000, 0x1000);     // the file table's global
  mem.Map(0x70200000, 0x40000);    // a fake file table, its vectors and a stack
  mem.Map(0x70300000, 0x40000);    // a fake stage manager and list, two Select a Chapter objects and a stack
  mem.Map(0x70340000, 0x30000);    // online chapters: a stage list, a lobby with its pairs, a message and a stack
  TestAccessors();
  TestHighNumbers();
  TestAB();
  TestContainer();
  TestChuu();
  TestManyLevels();
  TestOhmtLegacy();
  TestMenu();
  TestFileTable();
  TestStageList();
  TestPictures();
  TestPickAnswer();
  TestOnline();
  mem.Map(0x70380000, 0x10000);  // the stage start: a stage manager, its list and a stack
  TestSurvival();
  TestChapterMusicFile();
  mem.Map(0x821DF000, 0x1000);  // the stage task's jump table (read, not used)
  mem.Map(0x821E0000, 0x10000);
  mem.Map(0, 0x1000);           // what a missing page's address would be
  TestStageLoaded();
  mem.Map(0x82102000, 0x2000);   // the stage task's state 3: a constant, the heap's holder, the session
  mem.Map(0x828F5000, 0x1000);
  mem.Map(0x82903000, 0x1000);
  TestStageLooks();
  TestLoadingPage();
  if (g_fail) {
    std::printf("test_chapters: %d FAILED\n", g_fail);
    return 1;
  }
  std::printf("test_chapters: PASS\n");
  return 0;
}
