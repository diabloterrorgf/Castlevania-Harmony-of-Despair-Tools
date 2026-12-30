// openhod: the enemy step of a replay's frames (src/hod/play/replay_step.h) and the frame rate that decides the step of
// a running game (ports/framestep.h IsOriginalRate), offline. The two hooks run around stand-ins of the game's stream
// writer and reader (the real reader's logic), on a byte image of the replay object and its buffer:
// - the rates: 0 is the title's own refresh rate with vsync on, 1000 with it off;
// - a recording says each frame's step; a change of the setting in mid-frame takes effect at the frame's end;
// - the replay plays each frame with the step it was recorded with, at either setting, and leaves the setting's step;
// - replays without marks: 60 FPS ones the original step, 30 and 120 FPS ones the scaled step, marked frames not counted.
#include "gen_harness.h"

#include <bit>
#include <cstdio>
#include <vector>

#include "../play/replay_ids.h"
#include "../play/replay_step.h"
#include "../ports/framestep.h"
#include "../ports/port_common.h"

using namespace hod;

extern "C" REX_FUNC(sub_82478830);
extern "C" REX_FUNC(sub_824775A0);

namespace {

#define CHECK(...) EXPECT((__VA_ARGS__), "%s", #__VA_ARGS__)

u8* g_base = nullptr;
constexpr u32 kObj = 0x71000000, kHeader = 0x71010000, kStream = kHeader + replayids::kHeaderArea;
constexpr u32 kAllSkipped = 0x3FF00;  // (every input word unchanged: a frame of two words)
u32 g_len = 0;                        // bytes written

void Word(u32 v) {
  port::S32(g_base, kStream + g_len, v);
  g_len += 4;
}
u32 Bits(float f) { return std::bit_cast<u32>(f); }

void Setup(u32 mode) {
  port::S32(g_base, replayids::kReplayPtr, kObj);
  port::S32(g_base, kObj + replayids::kObjError, 0);
  port::S32(g_base, kObj + replayids::kObjMode, mode);
  port::S32(g_base, kObj + replayids::kObjRecord, kHeader);
  port::S32(g_base, kObj + 36, kHeader);
  port::S32(g_base, kObj + 40, kStream);
  port::S32(g_base, kObj + 44, 0);
  port::S32(g_base, kObj + 48, g_len);
  port::S32(g_base, kHeader + replayids::kHStreamLen, g_len);
}

PPCContext Ctx() {
  PPCContext ctx{};
  ctx.r1.u64 = 0x71008000;
  return ctx;
}

// A frame's end as sub_82222C08 does it: the replay object's part only while there is one.
void EndFrame() {
  framestep::FrameEnd();
  if (!port::L32(g_base, replayids::kReplayPtr)) return;
  PPCContext ctx = Ctx();
  sub_824775A0(ctx, g_base);
}
void NoReplayObject() { port::S32(g_base, replayids::kReplayPtr, 0); }

// The start of a played frame: the flags word, then the frame time (false: the stream ended).
bool ReadFrame() {
  bool ok = true;
  for (u32 at : {kObj + 52, kObj + 56}) {
    PPCContext ctx = Ctx();
    ctx.r3.u64 = kObj;
    ctx.r4.u64 = at;
    sub_82478830(ctx, g_base);
    ok = (ctx.r3.u32 & 0xFF) != 0;
  }
  return ok;
}

void RecordFrame(float dt) {
  port::S32(g_base, kObj + 52, kAllSkipped);  // (sub_82476DE0 starts each frame's word)
  port::S32(g_base, kObj + 56, Bits(dt));
}

void TestRates() {
  using framestep::IsOriginalRate;
  CHECK(IsOriginalRate(60.0, true, 60.0) && IsOriginalRate(60.0, false, 120.0) && IsOriginalRate(59.94, true, 60.0));
  CHECK(!IsOriginalRate(30.0, true, 60.0) && !IsOriginalRate(120.0, true, 60.0) && !IsOriginalRate(1000.0, true, 60.0));
  CHECK(!IsOriginalRate(120.0, false, 60.0));
  CHECK(IsOriginalRate(0.0, true, 60.0) && IsOriginalRate(0.0, true, 59.94));
  CHECK(!IsOriginalRate(0.0, true, 120.0) && !IsOriginalRate(0.0, true, 50.0));
  CHECK(!IsOriginalRate(0.0, false, 60.0));
}

void TestRoundTrip() {
  g_len = 0;
  framestep::SetOriginalStepNow(true);
  Setup(0);
  EndFrame();  // a frame with no replay
  CHECK(g_len == 0);
  Setup(1);
  // what each recorded frame ran with: the setting changes in mid-frame before frames 4 and 7
  std::vector<bool> ran;
  for (int i = 0; i < 10; ++i) {
    RecordFrame(i < 4 ? 1 / 60.0f : 1 / 120.0f);
    const bool step = framestep::OriginalStep();
    if (i == 3) framestep::SetOriginalStep(false);
    if (i == 6) framestep::SetOriginalStep(true);
    CHECK(framestep::OriginalStep() == step);  // (one frame has one step)
    ran.push_back(step);
    EndFrame();
  }
  CHECK(ran == std::vector<bool>{true, true, true, true, false, false, false, true, true, true});
  CHECK(g_len == 80);
  for (u32 i = 0; i < ran.size(); ++i)  // the game's own bits are as they were
    CHECK(port::L32(g_base, kStream + 8 * i) ==
          (kAllSkipped | replaystep::kFMarked | (ran[i] ? 0 : replaystep::kFScaled)));
  // the recording's object is gone: a change still takes effect at the frame's end
  NoReplayObject();
  for (bool on : {false, true, false}) {
    framestep::SetOriginalStep(on);
    EndFrame();
    CHECK(framestep::OriginalStep() == on);
  }

  for (bool setting : {true, false}) {
    framestep::SetOriginalStepNow(setting);
    Setup(2);
    replaystep::PlaybackStart(g_base);
    for (size_t i = 0; i < ran.size(); ++i) {
      CHECK(ReadFrame());
      CHECK(framestep::OriginalStep() == ran[i]);
      CHECK(framestep::Frames(1 / 120.0f) == (ran[i] ? 1.0f : 0.5f));
      EndFrame();
      CHECK(framestep::OriginalStep() == setting);
    }
    CHECK(!ReadFrame());  // the stream's end: the setting's step
    CHECK(framestep::OriginalStep() == setting);
    EndFrame();
    // the replay is left in the middle of a frame, its object with it: the next frame has the setting's step
    Setup(2);
    CHECK(ReadFrame());
    CHECK(framestep::OriginalStep() == ran[0]);
    NoReplayObject();
    EndFrame();
    CHECK(framestep::OriginalStep() == setting);
  }
  CHECK(g_len == 80);  // (playing writes nothing)
}

void TestUnmarked() {
  struct Case {
    float dt[2];
    bool original;
  };
  const float m = 1 / 1000.0f;
  for (const Case& c : {Case{{16.7f * m, 16.6f * m}, true}, Case{{12 * m, 21.4f * m}, true},
                        Case{{16.7f * m, 33.3f * m}, false}, Case{{33.3f * m, 33.3f * m}, false},
                        Case{{8.3f * m, 8.4f * m}, false}, Case{{6 * m, 12 * m}, false}}) {
    g_len = 0;
    for (int i = 0; i < 50; ++i) {
      Word(kAllSkipped);
      Word(Bits(c.dt[i & 1]));
    }
    for (bool setting : {true, false}) {
      framestep::SetOriginalStepNow(setting);
      Setup(2);
      replaystep::PlaybackStart(g_base);
      CHECK(ReadFrame());
      CHECK(framestep::OriginalStep() == c.original);
      EndFrame();
    }
  }
  // marked frames don't count, nor does a stream with no frame
  g_len = 0;
  Word(kAllSkipped);
  Word(Bits(1 / 60.0f));
  for (int i = 0; i < 50; ++i) {
    Word(kAllSkipped | replaystep::kFMarked | replaystep::kFScaled);
    Word(Bits(1 / 120.0f));
  }
  CHECK(replaystep::UnmarkedOriginal(g_base, kStream, g_len));
  CHECK(replaystep::UnmarkedOriginal(g_base, kStream, 0));
}

}  // namespace

// The game's reader (sub_82478830) and, of its writer, what a frame with no other words writes.
extern "C" REX_FUNC(__imp__sub_82478830) {
  const u32 o = ctx.r3.u32, to = ctx.r4.u32, pos = port::L32(base, o + 44);
  ctx.r3.s64 = 0;
  port::S32(base, to, 0);
  if (port::L32(base, o + 16) != 2 || port::L32(base, o + 4)) return;
  if (pos + 4 > port::L32(base, o + 48)) {
    port::S32(base, o + 4, 2);
    return;
  }
  port::S32(base, to, port::L32(base, port::L32(base, o + 40) + pos));
  port::S32(base, o + 44, pos + 4);
  ctx.r3.s64 = 1;
}
extern "C" REX_FUNC(__imp__sub_824775A0) {
  const u32 o = port::L32(base, replayids::kReplayPtr);
  if (!port::L32(base, o + 28) || port::L32(base, o + 16) != 1 || port::L32(base, o + 4)) return;
  Word(port::L32(base, o + 52));
  Word(port::L32(base, o + 56));
}

int main() {
  gen_harness::GuestMem mem;
  g_base = mem.base();
  mem.Map(kObj, 0x20000);
  mem.Map(0x82910000, 0x10000);
  TestRates();
  TestRoundTrip();
  TestUnmarked();
  if (g_fail) {
    std::printf("test_replay_step: %d FAILED\n", g_fail);
    return 1;
  }
  std::printf("test_replay_step: PASS\n");
  return 0;
}
