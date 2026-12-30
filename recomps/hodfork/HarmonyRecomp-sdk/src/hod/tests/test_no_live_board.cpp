// openhod: no box about Xbox LIVE's leaderboards after a stage (ports/no_live_board.cpp). The game's own maker of the job behind
// the results page (its port out of chars_wide_gen.cpp, sub_8241FCF8) runs on a fake game state, with the real hook for the box.
#include "gen_harness.h"

#include <cstdio>
#include <vector>

namespace {

constexpr u32 kJob = 0x40010000, kBoard = 0x40012000, kLobby = 0x40014000, kBox = 0x40015000, kStack = 0x40100000, kStackSize = 0x10000;
constexpr u32 kGame = 0x82933588, kBoardAt = 0x8291D960;  // (-32110 << 16) - 9888

int g_failures = 0;
#define CHECK(x) ((x) ? void() : (++g_failures, void(std::printf("FAIL line %d: %s\n", __LINE__, #x))))

gen_harness::GuestMem* g_m = nullptr;
bool g_signed_in = false;
std::vector<u32> g_boxes, g_gone;
int g_asked = 0;  // how often the job asked to show a box

PPCContext Ctx(u32 r3, u32 r4 = 0) {
  PPCContext c = gen_harness::NewContext(kStack + kStackSize - 0x100);
  c.r3.u64 = r3, c.r4.u64 = r4;
  return c;
}

}  // namespace

#define FAKE(name) extern "C" REX_FUNC(name)
FAKE(__imp__sub_82420B88) {
  g_boxes.push_back(ctx.r4.u32);
  g_m->W32(ctx.r3.u32, kBox);
}
FAKE(sub_823DBB88) { g_gone.push_back(ctx.r3.u32); }
FAKE(sub_82420B88);
FAKE(CountedBox) {
  ++g_asked;
  sub_82420B88(ctx, base);
}
FAKE(__savegprlr_25) {}
FAKE(__restgprlr_25) {}
FAKE(sub_82223348) { ctx.r3.u64 = kGame; }
FAKE(sub_82223F00) { ctx.r3.u64 = 100; }
FAKE(sub_82223FF8) { ctx.r3.u64 = 20; }
FAKE(sub_822240F0) { ctx.r3.u64 = 3; }
FAKE(sub_82402090) {}
FAKE(sub_8243F118) {}
FAKE(sub_82441B00) { ctx.r3.u64 = 0; }
FAKE(sub_82441FB0) { ctx.r3.u64 = 1; }
FAKE(sub_824420F0) { ctx.r3.u64 = g_signed_in; }
FAKE(sub_824443E0) { ctx.r3.u64 = 7; }
FAKE(sub_824444A8) {}
FAKE(sub_825FC4B0) { ctx.r3.u64 = kBoard; }
FAKE(rexshim_memset) {
  for (u32 i = 0; i < ctx.r5.u32; ++i) g_m->W8(ctx.r3.u32 + i, ctx.r4.u8);
}

namespace hod::chars {
u32 GetWideByte(uint8_t*, u32 a) { return g_m->R8(a); }  // (the chapter's place in the list: only for the boards' numbers)
}  // namespace hod::chars

#define sub_82420B88 CountedBox
#include "live_board_ports.inc"  // (chars_wide_gen.cpp's 8241FCF8)
#undef sub_82420B88

namespace {

// A stage's end (result 2: cleared, 1: lost, 0: left): -> whether the job wanted its box
bool Job(u32 result, bool signed_in, bool replay, bool alone = true) {
  for (u32 i = 0; i < 192; ++i) g_m->W8(kJob + i, 0xCC);
  g_m->W32(kGame + 4028, result), g_m->W8(kGame + 4040, replay), g_m->W8(kGame + 4038, alone);
  g_signed_in = signed_in, g_asked = 0;
  g_boxes.clear(), g_gone.clear();
  PPCContext c = Ctx(kJob);
  port_sub_8241FCF8(c, g_m->base());
  CHECK(c.r3.u32 == kJob);
  CHECK(g_boxes.empty() && g_gone.empty() && g_m->R32(kJob) == 0);  // never a box
  CHECK(g_m->R32(kJob + 20) == 123 + 4000 + 500);                   // the score stays
  CHECK(g_m->R8(kJob + 37) == (g_asked != 0));                      // the job waits its second and ends
  return g_asked == 1;
}

}  // namespace

int main() {
  gen_harness::GuestMem mem;
  g_m = &mem;
  mem.Map(kJob, 0x10000);
  mem.Map(kStack, kStackSize);
  mem.Map(0x82103000, 0x1000);
  mem.Map(0x8291D000, 0x1000);
  mem.Map(0x828F0000, 0x1000);
  mem.Map(0x82933000, 0x7000);
  mem.Map(0x828F5000, 0x1000);
  mem.W32(kBoardAt, kBoard);
  mem.W32(kGame + 19228, kLobby), mem.W32(kGame + 19396, 4000), mem.W32(kGame + 19400, 500);

  CHECK(Job(2, false, false));         // cleared, online play off: the user's box
  CHECK(Job(2, false, false, false));  // the same in a room of its own
  CHECK(!Job(1, false, false));        // lost, left, a replay, online play on: the game asks for none
  CHECK(!Job(0, false, false));
  CHECK(!Job(2, false, true));
  CHECK(!Job(2, true, false));

  // the two about a post that failed: none, and the progress box before it goes once
  for (const u32 text : {0x100276u, 0x100277u}) {
    g_boxes.clear(), g_gone.clear();
    mem.W32(kJob, kBox);
    PPCContext c = Ctx(kJob, text);
    sub_82420B88(c, mem.base());
    CHECK(g_boxes.empty() && g_gone == std::vector<u32>{kBox} && mem.R32(kJob) == 0);
  }
  // any other text: the game's own box
  g_gone.clear();
  PPCContext c = Ctx(kJob, 0x10025D);
  sub_82420B88(c, mem.base());
  CHECK(g_boxes == std::vector<u32>{0x10025D} && g_gone.empty() && mem.R32(kJob) == kBox);

  std::printf(g_failures ? "test_no_live_board: %d FAILED\n" : "test_no_live_board: ok\n", g_failures);
  return g_failures ? 1 : 0;
}
