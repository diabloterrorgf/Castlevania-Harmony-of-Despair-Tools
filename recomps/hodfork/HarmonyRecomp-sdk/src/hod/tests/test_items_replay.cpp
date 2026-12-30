// openhod: the extension-id inventory around replays (items_replay.h), offline: the steps the three ports run around
// the game's sub_82477D00 / sub_82478148 / sub_82478540, with those functions' copies of the stock bytes done here.
// - a replay recorded in this run plays with the store it was recorded with; the live store comes back after it, and
//   nothing the replay changed in the store stays;
// - a replay whose header doesn't match the recording (a replay file) plays with an empty store;
// - the conditions the ports read (the object, its +28 and +16);
// - what is given after the replay's end and before its stage's end goes too (the game's own functions, taken from
//   ports/chars_wide_gen.cpp by run_tests.cmd, with the ports around them and the Compendium's table).
#include "gen_harness.h"

#include <cstring>
#include <vector>

#include "../bestiary.h"
#include "../chars/current.h"
#include "../chars/rowblocks.h"
#include "../items/items.h"
#include "../items/items_inv.h"
#include "../items/items_mastery.h"
#include "../items/items_replay.h"
#include "../ports/port_common.h"

using namespace hod;
using namespace hod::items;

#define DECL(n) extern "C" REX_FUNC(n);
DECL(sub_82223348) DECL(sub_8245C6E8) DECL(sub_825926B0) DECL(sub_825C07C8) DECL(sub_82477D00) DECL(sub_82478148) DECL(sub_82478540) DECL(sub_8247C4E0)
DECL(__savegprlr_18) DECL(__restgprlr_18) DECL(__savegprlr_21) DECL(__restgprlr_21)
#undef DECL
#include "replay_profile_ports.inc"  // port_sub_82478148, port_sub_82478540

#define FAKE(n) \
  extern "C" REX_FUNC(n)
FAKE(__imp__sub_82477D00) {
  std::printf("FAIL: unexpected call of sub_82477D00\n");
  std::exit(1);
}
FAKE(__imp__sub_82478148) { port_sub_82478148(ctx, base); }
FAKE(__imp__sub_82478540) { port_sub_82478540(ctx, base); }
static int g_teardowns = 0;
FAKE(__imp__sub_8247C4E0) { ++g_teardowns; }
FAKE(sub_82223348) { ctx.r3.u64 = hod::chars::kGameData; }
FAKE(sub_8245C6E8) { ctx.r3.u64 = ctx.r3.u32 - 1; }  // (id -> its position in the table)
FAKE(sub_825C07C8) {}
FAKE(sub_825926B0) { }                                // (chapter number -> the same row)
// (r14-r31 and lr on the stack: what a caller keeps)
#define SAVES(n)                                                                                   \
  FAKE(__savegprlr_##n) {                                                                          \
    for (int i = n; i < 32; ++i) REX_STACK_STORE_U64(ctx.r1.u32 - 8 * (33 - i), (&ctx.r0)[i].u64); \
  }                                                                                                \
  FAKE(__restgprlr_##n) {                                                                          \
    for (int i = n; i < 32; ++i) (&ctx.r0)[i].u64 = REX_STACK_LOAD_U64(ctx.r1.u32 - 8 * (33 - i)); \
  }
SAVES(18)
SAVES(21)

namespace {

#define CHECK(c) EXPECT(c, "%s", #c)

u8* g_base = nullptr;
constexpr u32 kModel = replay::kModel;
constexpr u32 kObj = 0x70000100;
constexpr u32 Ext(u32 type, u32 off) { return kExtBase + (type << kExtShift) + off; }

void SetStock(const std::vector<u8>& v) { std::memcpy(g_base + kModel + inv::kInvOffset, v.data(), v.size()); }

void TestConditions() {
  port::S32(g_base, replay::kReplayPtr, 0);
  CHECK(!replay::WillRecord(g_base));
  port::S32(g_base, replay::kReplayPtr, kObj);
  port::S32(g_base, kObj + 28, 0);
  CHECK(!replay::WillRecord(g_base));
  port::S32(g_base, kObj + 28, 0x70001000);
  CHECK(replay::WillRecord(g_base));
  port::S32(g_base, kObj + 16, 0);
  CHECK(!replay::WillRestore(g_base, kObj) && !replay::WillRestore(g_base, 0));
  port::S32(g_base, kObj + 16, 1);
  CHECK(replay::WillRestore(g_base, kObj));
}

void TestReplay() {
  replay::Reset();
  inv::Clear(kModel);
  const u32 a = Ext(7, 1), b = Ext(4, 2), c = Ext(9, 3);
  // the recorded stage's start: the store and the stock bytes as they were
  std::vector<u8> rec(kStockIdEnd, 0);
  rec[100] = 0x12;
  SetStock(rec);
  inv::Set(kModel, a, 0x13);
  inv::Set(kModel, b, 0x22);
  mastery::Clear(kModel);
  mastery::Set(kModel, 6, a, 300);  // (mod items' mastery: copied the same way)
  replay::AfterRecord(g_base, kModel);  // (the game copied the stock bytes to the header)
  // play goes on: the live state changes
  std::vector<u8> live = rec;
  live[100] = 0x32;
  live[200] = 0x02;
  SetStock(live);
  inv::Set(kModel, a, 0);
  inv::Set(kModel, c, 0x11);
  mastery::Set(kModel, 6, a, 450);
  const auto live_store = inv::Snapshot(kModel);

  // the replay's start: the game swaps the header's bytes in
  replay::BeforePlayback(kModel);
  SetStock(rec);
  replay::AfterPlayback(g_base, kModel);
  CHECK(replay::BackedUp());
  CHECK(inv::Get(kModel, a) == 0x13 && inv::Get(kModel, b) == 0x22 && inv::Get(kModel, c) == 0);
  CHECK(mastery::Get(kModel, 6, a) == 300);  // the recorded mastery while it plays
  // the replay picks something up and earns mastery
  inv::Set(kModel, c, 0x22);
  mastery::Add(kModel, 6, a, 5);
  // its end: the game copies the backup back
  SetStock(live);
  replay::AfterRestore(kModel);
  CHECK(!replay::BackedUp());
  CHECK(inv::Snapshot(kModel) == live_store);
  CHECK(mastery::Get(kModel, 6, a) == 450);  // the live mastery back, the replay's award gone
  replay::AfterRestore(kModel);  // a second restore changes nothing
  CHECK(inv::Snapshot(kModel) == live_store);

  // a replay file (its header is not this run's recording): an empty store while it plays
  std::vector<u8> other(kStockIdEnd, 0);
  other[300] = 0x12;
  replay::BeforePlayback(kModel);
  SetStock(other);
  replay::AfterPlayback(g_base, kModel);
  CHECK(inv::Snapshot(kModel).empty());
  CHECK(mastery::Snapshot(kModel).empty());
  // a second start with no restore between: the first backup (the live store) is kept
  replay::BeforePlayback(kModel);
  replay::AfterPlayback(g_base, kModel);
  SetStock(live);
  replay::AfterRestore(kModel);
  CHECK(inv::Snapshot(kModel) == live_store);
  CHECK(mastery::Get(kModel, 6, a) == 450);

  // the title ended while a replay played, and starts again (the SDK's "Restart"): the next replay's backup is the
  // store of that launch, not the one of the launch before; what was recorded before doesn't play
  replay::BeforePlayback(kModel);
  CHECK(replay::BackedUp());
  replay::Reset();
  CHECK(!replay::BackedUp() && !replay::Recorded(nullptr, nullptr));
  inv::Clear(kModel);
  mastery::Clear(kModel);
  inv::Set(kModel, b, 0x12);
  mastery::Set(kModel, 6, b, 70);
  const auto second = inv::Snapshot(kModel);
  replay::BeforePlayback(kModel);
  SetStock(rec);
  replay::AfterPlayback(g_base, kModel);
  CHECK(inv::Snapshot(kModel).empty());
  replay::AfterRestore(kModel);
  CHECK(inv::Snapshot(kModel) == second && mastery::Get(kModel, 6, b) == 70 && mastery::Get(kModel, 6, a) == 0);
}

// The last second: the replay's stream is over, the game has put the player's data back, its stage goes on until the
// teardown (sub_8247C4E0).
namespace bs = hod::bestiary;
constexpr u32 kGame = chars::kGameData, kHeader = 0x70010000, kProfile = kHeader + 136;  // (P: the header's profile)
constexpr u32 kPads = 0x70020000, kTable = 0x70021000, kStack = 0x70040000;
constexpr u32 kKills = kModel + bs::kKillsOffset;
const bs::Resolver kAll{[](u32 r, ids::Uuid* out) {
                          *out = ids::Uuid{};
                          out->b[0] = 1, out->b[14] = static_cast<u8>(r >> 8), out->b[15] = static_cast<u8>(r);
                          return true;
                        },
                        [](const ids::Uuid& u, u32* r) { return *r = u.b[14] * 256u + u.b[15], true; },
                        [](u32 r) { return r < 256; }};

void Run(void (*fn)(PPCContext&, u8*), u32 r3) {
  PPCContext ctx = gen_harness::NewContext(kStack + 0x8000);
  ctx.r3.u64 = r3;
  fn(ctx, g_base);
}

std::vector<u8> Model() {  // the game data's own fields and the save model
  std::vector<u8> v(0x8000);
  for (u32 i = 0; i < v.size(); ++i) v[i] = port::L8(g_base, kGame + i);
  return v;
}

void TestLastSecond() {
  using port::L32, port::L8, port::S32, port::S8;
  bs::SetResolver(&kAll);
  bs::Reset();
  replay::Reset();
  replay::SetHooks(nullptr, [](u8*) { bs::Hold(); }, [](u8*) { bs::Release(); }, [](u8*) { bs::ReleaseAgain(); });
  inv::Clear(kModel);
  mastery::Clear(kModel);
  const u32 a = Ext(7, 1), c = Ext(9, 3);
  constexpr u32 kPlayer = 2, kRecorded = 5;  // the player's character, and the one the replay was recorded with
  S32(g_base, replay::kReplayPtr, kObj);
  S32(g_base, kObj + 16, 0);
  S32(g_base, kObj + 28, kHeader);
  S32(g_base, kObj + 36, kHeader);
  S32(g_base, 0x8291CB84, 1);
  S32(g_base, 0x82920000 - 9884, kPads);
  S32(g_base, 0x82920000 - 9696, kPads);
  S32(g_base, 0x82920000 - 9744, kPads + 0x800);
  S32(g_base, chars::kTableGlobal, kTable);  // the character table: id n at position n - 1
  S32(g_base, kTable + 4, kTable + 0x100);
  S32(g_base, kTable + 8, kTable + 0x100 + 12 * 808);
  for (u32 i = 0; i < 12; ++i) S32(g_base, kTable + 0x100 + i * 808, i + 1);
  for (u32 i = 0; i < 0x4400; ++i) S8(g_base, kModel + i, 0);
  for (u32 i = 0; i < 4 * 256; i += 4) S32(g_base, kKills + i, i % 28 ? 0 : i + 1);
  for (u32 id = 1; id <= 12; ++id)  // every character's own equipment and mastery words
    for (u32 s = 0; s < 15; ++s) {
      S32(g_base, kModel + 0x28 + (id - 1) * 60 + s * 4, id * 100 + s);
      S32(g_base, kModel + 9784 + (id - 1) * 200 + s * 4, id * 1000 + s);
    }
  S8(g_base, kModel + 1000 + 300, 0x12);
  chars::SetCurrentId(g_base, kGame, kPlayer);
  chars::SetCurrentPosition(g_base, kGame, kPlayer - 1);
  S8(g_base, kGame + 4035, 3);
  S8(g_base, kProfile + 1484, 7);  // (the recording: chapter 7, character 5, nothing owned)
  S8(g_base, kProfile + 1488, kRecorded);
  inv::Set(kModel, a, 0x13);
  mastery::Set(kModel, 6, a, 450);
  for (int i = 0; i < 3; ++i) bs::CountKill(g_base, kKills, 400);  // (past the game's array)
  const std::vector<u8> before = Model();
  const auto store = inv::Snapshot(kModel);
  const auto table = bs::EncodeChunk();

  const auto play = [&] {  // a whole replay, to its stream's end: everything as it was before it
    const std::vector<u8> was = Model();
    const auto was_store = inv::Snapshot(kModel);
    const auto was_table = bs::EncodeChunk();
    Run(sub_82478148, 0);
    S32(g_base, kObj + 16, 2);
    CHECK(chars::CurrentId(g_base) == kRecorded && L8(g_base, kGame + 4035) == 7 && inv::Get(kModel, a) == 0);
    bs::CountKill(g_base, kKills, 5);
    Run(sub_82478540, kObj);
    CHECK(Model() == was && inv::Snapshot(kModel) == was_store && bs::EncodeChunk() == was_table);
  };
  const auto last_second = [&] {  // what kills, pickups and scripts of the character that played do
    bs::CountKill(g_base, kKills, 5);
    bs::CountKill(g_base, kKills, 400);
    bs::MarkSeen(g_base, kKills, 401);
    S8(g_base, kModel + 1000 + 300, 0x22);
    S8(g_base, kModel + 1000 + 77, 0x10);
    S32(g_base, kModel + 0x28 + (kRecorded - 1) * 60, 77);
    S32(g_base, kModel + 9784 + (kRecorded - 1) * 200, 4242);
    inv::Set(kModel, c, 0x11);
    mastery::Add(kModel, 6, a, 5);
  };
  play();
  last_second();
  CHECK(Model() != before);
  g_teardowns = 0;
  for (int twice = 0; twice < 2; ++twice) {  // (the stage's last state and its leave)
    Run(sub_8247C4E0, 0);
    CHECK(Model() == before);
    CHECK(inv::Snapshot(kModel) == store && mastery::Get(kModel, 6, a) == 450);
    CHECK(bs::EncodeChunk() == table && bs::KillsOf(g_base, kKills, 400) == 3);
    CHECK(L32(g_base, kObj + 16) == 0);
    bs::CountKill(g_base, kKills, 5);  // (between the two)
  }
  CHECK(g_teardowns == 2);
  Run(sub_8247C4E0, 0);

  // what the game is at by then stays: it doesn't go back to what it was when the replay ended
  play();
  chars::SetCurrentId(g_base, kGame, 9);
  chars::SetCurrentPosition(g_base, kGame, 8);
  S8(g_base, kGame + 4035, 11);
  Run(sub_8247C4E0, 0);
  CHECK(chars::CurrentId(g_base) == 9 && chars::CurrentPosition(g_base) == 8 && L8(g_base, kGame + 4035) == 11);
  for (const u32 wide : {299u, chars::kNoStage}) {  // (a chapter past 255, and none: whole again, not only the byte)
    S8(g_base, kGame + 4035, 3);
    play();
    chars::KeepWideByte(g_base, kGame + 4035, wide, chars::Narrow::kStage);
    Run(sub_8247C4E0, 0);
    CHECK(chars::GetWideByte(g_base, kGame + 4035) == wide);
  }
  chars::SetCurrentId(g_base, kGame, kPlayer);
  chars::SetCurrentPosition(g_base, kGame, kPlayer - 1);
  S8(g_base, kGame + 4035, 3);
  CHECK(Model() == before);

  // the next stage is the player's own: what they earn stays
  play();
  replay::ForgetEnd();  // (replay_ids_game.cpp: a stage begins)
  bs::ForgetReleased();
  last_second();
  const std::vector<u8> earned = Model();
  const auto earned_table = bs::EncodeChunk();
  Run(sub_8247C4E0, 0);
  CHECK(Model() == earned && inv::Get(kModel, c) == 0x11 && mastery::Get(kModel, 6, a) == 455);
  bs::ReleaseAgain();
  CHECK(bs::EncodeChunk() == earned_table);

  // the object's backup is no longer that replay's: nothing is written
  play();
  S8(g_base, kObj + 2000, 0x5A);
  last_second();
  const std::vector<u8> kept = Model();
  Run(sub_8247C4E0, 0);
  CHECK(Model() == kept);
  replay::SetHooks(nullptr, nullptr, nullptr, nullptr);
  replay::Reset();
}

}  // namespace

int main() {
  gen_harness::GuestMem mem;
  g_base = mem.base();
  mem.Map(0x82910000, 0x30000);  // the replay pointer and the save model
  mem.Map(0x82090000, 0x100000);  // (the constants)
  mem.Map(0x70000000, 0x50000);
  TestConditions();
  TestReplay();
  TestLastSecond();
  if (g_fail) {
    std::printf("test_items_replay: %d FAILED\n", g_fail);
    return 1;
  }
  std::printf("test_items_replay: PASS\n");
  return 0;
}
