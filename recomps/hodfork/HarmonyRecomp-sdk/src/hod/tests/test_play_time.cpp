// openhod: the seconds a stage adds to the character's play time (sub_825950B0, copy-port ports/lr_stage_update.inc) go
// to that character's own row (B-fork-mod-char-playtime-in-mastery). The port and the generated original
// (gen/play_time.inc) run on two fake guest memories that start the same.
//   - Official characters (ids 1-11, 16) and the 16 stock rows: the port leaves the same bytes everywhere, at 0, in the
//     middle, at the game's cap (999:59:59), past it and below 0, with and without a whole second gone by.
//   - A mod character (a run id): its own block's play time goes up by the seconds, every byte of the save model and of
//     the rest of its block stays. The original is run beside it to show what the stock address did: the seconds land in
//     another character's mastery row (0x120: character 4's bytes 100-103).
#include "gen_harness.h"

#include <cstring>

#include "../bossroom/bossroom.h"
#include "../chars/current.h"
#include "../chars/rowblocks.h"
#include "../levelevents/levelevents.h"
#include "../levelrules/levelrules.h"
#include "../musiczones.h"
#include "../quitstage/quitstage.h"
#include "../skeletons/skeletons.h"

namespace ch = hod::chars;
using gen_harness::GuestMem;

// what the stage update asks the level's rules: none is on, the stock answers stay
namespace hod::levelrules {
void StageTick(PPCContext&, uint8_t*) {}
uint32_t StageClear(uint8_t*, uint32_t stock) { return stock; }
}  // namespace hod::levelrules
namespace hod::levelevents {
void StageTick(uint8_t*) {}
uint32_t Clear(uint8_t*, uint32_t, uint32_t rules) { return rules; }
}  // namespace hod::levelevents
namespace hod::bossroom {
void StageTick(PPCContext&, uint8_t*) {}
}
namespace hod::musiczones {
void StageTick(PPCContext&, uint8_t*) {}
}
namespace hod::quitstage {
uint32_t AllDead(uint32_t all_dead) { return all_dead; }
void TimeUp(uint8_t*, uint32_t) {}
}  // namespace hod::quitstage
namespace hod::skeletons {
uint32_t NewSkeletonDeaths(uint8_t* base, uint32_t manager) { return REX_LOAD_U32(manager + 84); }
}  // namespace hod::skeletons

static double g_dt = 0;  // the frame's length
extern "C" REX_FUNC(sub_82223348) { ctx.r3.u64 = ch::kGameData; }
extern "C" REX_FUNC(sub_825C01B8) { ctx.f1.f64 = g_dt; }
extern "C" REX_FUNC(sub_8245CF08) { ctx.r3.u64 = 0; }  // (not all players are dead)
extern "C" REX_FUNC(sub_823773D0) {}
extern "C" REX_FUNC(sub_82441B00) { ctx.r3.u64 = 0; }
#define NOTHING(n) \
  extern "C" REX_FUNC(n) {}
NOTHING(__savegprlr_20)
NOTHING(__restgprlr_20)
NOTHING(__imp__RtlEnterCriticalSection)
NOTHING(__imp__RtlLeaveCriticalSection)

#include "gen/play_time.inc"
extern "C" REX_FUNC(port_sub_825950B0) {
#include "../ports/lr_stage_update.inc"
}

namespace {
constexpr u32 kStack = 0x7F000000, kStage = 0x70000000, kBlock = 0x70001000, kTable = 0x70002000, kRecords = 0x70010000;
constexpr u32 kModel = ch::kSaveModel, kModelBytes = 0x3B00;  // (all of the stock part of savedata.dat)
constexpr u32 kPlay = 0x2478, kMastery = 0x2638;
constexpr u32 kCap = 3599999;

struct Range {
  u32 addr, size;
};
constexpr Range kWorld[] = {{0x70000000, 0x100000}, {0x8291D000, 0x1000}, {0x82920000, 0x20000}, {0x82103000, 0x1000}};

u32 Bits(float f) {
  u32 v;
  std::memcpy(&v, &f, 4);
  return v;
}

// The stage running (+8 bit 0x40), `from` seconds in; the current character `id`, in a table of the 16 stock ids and it.
void Setup(GuestMem& m, u32 id, float from) {
  for (const auto& r : kWorld) std::memset(m.At(r.addr), 0, r.size);
  for (u32 i = 0; i < kModelBytes; ++i) m.W8(kModel + i, u8(i * 31 + 7));
  for (u32 i = 0; i < ch::kRowBlockBytes; ++i) m.W8(kBlock + i, u8(i * 7 + 1));
  m.W32(kStage + 8, 0x40);
  m.W32(kStage + 80, Bits(from));
  m.W32(kStage + 100, Bits(1e6f));  // (the clock's end is far away)
  const u32 n = 17;
  for (u32 i = 0; i < n; ++i) m.W32(kRecords + i * ch::kRecBytes, i < 16 ? i + 1 : id);
  m.W32(ch::kTableGlobal, kTable);
  m.W32(kTable + ch::kBegin, kRecords);
  m.W32(kTable + ch::kEnd, kRecords + n * ch::kRecBytes);
  m.W32(kTable + ch::kCapEnd, kRecords + n * ch::kRecBytes);
}

void Run(GuestMem& m, PPCFunc* fn) {
  PPCContext c = gen_harness::NewContext(kStack + 0x8000);
  c.r3.u64 = kStage;
  fn(c, m.base());
}

// The bytes of the save model that differ from what Setup wrote, apart from [skip, skip + 4).
u32 Changed(const GuestMem& m, u32 skip, u32* first) {
  u32 n = 0;
  for (u32 i = 0; i < kModelBytes; ++i)
    if ((i < skip || i >= skip + 4) && m.R8(kModel + i) != u8(i * 31 + 7)) {
      if (!n++) *first = i;
    }
  return n;
}
}  // namespace

int main() {
  GuestMem a, b;
  for (auto* m : {&a, &b}) {
    for (const auto& r : kWorld) m->Map(r.addr, r.size);
    m->Map(kStack, 0x10000);
  }
  struct Step {
    float from;
    double dt;
    i32 seconds;
  };
  const Step steps[] = {{10.5f, 0.25, 0}, {10.75f, 0.5, 1}, {99.0f, 3.0, 3}};
  int runs = 0;

  // the stock characters: the same bytes as the game's own code
  for (u32 id = 1; id <= 16; ++id)
    for (const Step& s : steps)
      for (const u32 had : {0u, 1234u, kCap - 1, kCap, kCap + 50, 0xFFFFFFFEu, 0x80000000u}) {
        for (auto* m : {&a, &b}) {
          Setup(*m, 0x120, s.from);
          m->W32(kModel + kPlay + (id - 1) * 4, had);
        }
        ch::ResetCurrent();
        ch::ClearRowBlocks();
        ch::SetRowBlock(0x120, kBlock);  // (a mod character is installed, but not played)
        for (auto* m : {&a, &b}) {
          m->W8(ch::kGameData + ch::kCurId, u8(id));
          m->W8(ch::kGameData + ch::kCurPosition, u8(id - 1));
        }
        g_dt = s.dt;
        Run(a, gen_sub_825950B0);
        Run(b, port_sub_825950B0);
        for (const auto& r : kWorld) {
          const u32 d = GuestMem::FirstDiff(a, b, r.addr, r.size);
          EXPECT(!d, "id %u, play time %u, %d s: the port differs from the game's own at %08X", id, had, s.seconds, d);
        }
        const i32 sum = i32(had) + s.seconds;
        const u32 want = !s.seconds ? had : sum < 0 ? 0 : sum > i32(kCap) ? kCap : u32(sum);
        const u32 got = b.R32(kModel + kPlay + (id - 1) * 4);
        EXPECT(got == want, "id %u: play time %u + %d s is %u, not %u", id, had, s.seconds, got, want);
        ++runs;
      }

  // mod characters: their own row, nothing else
  for (const u32 n : {0u, 1u, 5u, 40u, 99u, 223u, 224u, 600u}) {
    const u32 id = ch::RunIdAt(n), stock = kPlay + (id - 1) * 4;
    for (const Step& s : steps)
      for (const u32 had : {0u, 1234u, kCap - 1, kCap}) {
        for (auto* m : {&a, &b}) Setup(*m, id, s.from);
        b.W32(kBlock + 60, had);
        a.W32(kModel + stock, 0);
        g_dt = s.dt;
        u32 first = 0;
        // what the stock address did (the bug): the seconds in another character's values
        ch::ResetCurrent();
        a.W8(ch::kGameData + ch::kCurPosition, 16);
        Run(a, gen_sub_825950B0);
        if (stock < kModelBytes)
          EXPECT(a.R32(kModel + stock) == u32(s.seconds) && !Changed(a, stock, &first),
                 "id %X: the original does not add at the stock address +0x%X", id, stock);
        // the port
        ch::ResetCurrent();
        ch::ClearRowBlocks();
        ch::SetRowBlock(id, kBlock);
        ch::SetCurrent(b.base(), id, 16);
        Run(b, port_sub_825950B0);
        const u32 changed = Changed(b, kModelBytes, &first);
        EXPECT(!changed, "mod character %u (id %X), %d s: %u bytes of the stock save changed, the first at +0x%X", n, id,
               s.seconds, changed, first);
        const u32 want = had + s.seconds > kCap ? kCap : had + s.seconds, got = b.R32(kBlock + 60);
        EXPECT(got == want, "mod character %u (id %X): play time %u + %d s is %u, not %u", n, id, had, s.seconds, got, want);
        for (u32 i = 0; i < ch::kRowBlockBytes; ++i)
          if (i < 60 || i >= 64) EXPECT(b.R8(kBlock + i) == u8(i * 7 + 1), "id %X: byte %u of its block changed", id, i);
        ++runs;
      }
    if (stock >= kMastery && stock < kMastery + 16 * 200)
      std::printf("     (without its row, mod character %u wrote to +0x%X: character %u's mastery bytes %u-%u)\n", n, stock,
                  (stock - kMastery) / 200 + 1, (stock - kMastery) % 200, (stock - kMastery) % 200 + 3);
  }
  ch::ClearRowBlocks();
  ch::ResetCurrent();
  std::printf("play time: %d runs, %d failed\n", runs, g_fail);
  return g_fail ? 1 : 0;
}
