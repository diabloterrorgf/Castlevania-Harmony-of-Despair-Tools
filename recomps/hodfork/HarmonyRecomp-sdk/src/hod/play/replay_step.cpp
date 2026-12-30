// OpenHoD: the enemy step of a replay's frames (replay_step.h). The game's side:
//   sub_82476DE0   at every frame's start; playing, it reads the frame's words with sub_82478830, the flags word (the
//                  replay object's +52) first
//   sub_824775A0   at every frame's end; recording, it writes the frame, the flags word first
#include "replay_step.h"

#include <atomic>
#include <bit>

#include "../ports/framestep.h"
#include "../ports/port_common.h"
#include "replay_ids.h"

namespace hod::replaystep {

namespace {
using port::L32;
using port::S32;
constexpr uint32_t kObjFlags = 52;  // the frame's flags word
std::atomic<bool> g_unmarked_original{true};
}  // namespace

bool UnmarkedOriginal(uint8_t* base, uint32_t stream, uint32_t len) {
  double sum = 0.0;
  uint32_t n = 0;
  replayids::WalkFrames(base, stream, len, [&](uint32_t frame) {
    if (L32(base, frame) & kFMarked) return;
    const float dt = std::bit_cast<float>(L32(base, frame + 4));
    if (!(dt > 0.0f && dt < 1.0f)) return;
    sum += dt;
    ++n;
  });
  return !n || (sum > n / 90.0 && sum < n / 40.0);
}

void PlaybackStart(uint8_t* base) {
  bool original = true;
  const uint32_t obj = L32(base, replayids::kReplayPtr);
  const uint32_t header = obj ? L32(base, obj + 36) : 0;
  if (header)
    original = UnmarkedOriginal(base, header + replayids::kHeaderArea, L32(base, header + replayids::kHStreamLen));
  g_unmarked_original.store(original);
  if (!original) PORT_LOG("openhod: replay: from an older build, not at 60 FPS: its enemies take the scaled step");
}

namespace {

// The flags word of a played frame was read.
void FrameRead(uint32_t flags) {
  framestep::SetReplayStep(PlaysOriginal(flags, g_unmarked_original.load()) ? framestep::ReplayStep::kOriginal
                                                                            : framestep::ReplayStep::kScaled);
}

// Before the game writes a recorded frame.
void FrameWrite(uint8_t* base, uint32_t obj) {
  S32(base, obj + kObjFlags, Mark(L32(base, obj + kObjFlags), framestep::EndedStep()));
}

bool Recording(uint8_t* base, uint32_t obj) {
  return obj && L32(base, obj + replayids::kObjRecord) && L32(base, obj + replayids::kObjMode) == 1;
}

}  // namespace
}  // namespace hod::replaystep

extern "C" REX_FUNC(__imp__sub_82478830);
extern "C" REX_FUNC(__imp__sub_824775A0);

// sub_82478830(r3 replay object, r4 where to): the next word of the played stream; r3 = 0 at its end.
PORT_FUNC(sub_82478830) {
  const uint32_t obj = ctx.r3.u32, to = ctx.r4.u32;
  __imp__sub_82478830(ctx, base);
  if (to == obj + hod::replaystep::kObjFlags && (ctx.r3.u32 & 0xFF))
    hod::replaystep::FrameRead(hod::port::L32(base, to));
}

// sub_824775A0(): the frame's end, only while there is a replay object; framestep::FrameEnd has run.
PORT_FUNC(sub_824775A0) {
  using namespace hod;
  const uint32_t obj = port::L32(base, replayids::kReplayPtr);
  if (replaystep::Recording(base, obj)) replaystep::FrameWrite(base, obj);
  __imp__sub_824775A0(ctx, base);
}
