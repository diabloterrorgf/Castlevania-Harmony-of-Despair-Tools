// openhod: pictures far outside the screen are not built and not recorded (T-recomp-fork-offscreen-pictures; HoD Map
// Editor docs/research/OPENHOD_OFFSCREEN_PICTURES_DESIGN.md). Drawing only: nothing here changes what an enemy does.
//
// The layers' sort (sub_8261B770) does not keep the order of equal depths past 32 pictures: what it makes of them hangs on
// every picture of the list. So the list it gets stays as it is, the same depths in the same order:
// - Skip: in the record job (sub_8261AE30, lc_pictures.inc), after the sort, a picture whose corners all lie beyond one
//   side of the view is passed over. The test uses the matrices the recorder itself uses, so nothing can change after it.
// - PartSprite: the common part draws' and the bone figures' call of the sprite draw sub_823D2648 ([[call_redirect]]s in
//   harmonyrecomp_netredirects.toml). For a sprite far outside no picture is built; the layer gets a stand-in with its
//   depth (drawlayers.h AddStandIn), which the sort places as it would the picture and the record job passes over.
// A stand-in keeps its circle; the record job looks at it again with its own matrices. One that would have reached the
// screen means the camera moved after the objects drew, which the game's code does not do: then no more are made.
//
// Whatever cannot be judged is drawn: for PartSprite fixed layers; for both shaders outside the sprites' table, the distortion shader, values that
// are no numbers. All of this is the player's choice, off by default (the Graphics page's "Skip far sprites",
// harmony.skip_far_sprites): off, everything is drawn. HOD_DRAW_ALL=1 in the environment draws everything too; the test
// command drawing.far_pictures switches until the stage ends (offscreen_switch.h).
#pragma once

#include <cstdint>
#include "../guestaddr.h"

#include <rex/ppc/context.h>

namespace hod::offscreen {

// A stand-in's fields, at a picture's offsets (the filter sub_8261AF78 reads +408, +416 and +420, the sort +412); +424 on
// is its circle: centre x, y, z and radius in the layer's world.
inline constexpr uint32_t kPicFlags = 408, kPicDepth = 412, kPicCorners = 416, kPicIndices = 420, kPicCircle = 424;
// +408 of a stand-in. Not a picture's value; bits 1 and 9, on which the filter drops a picture, are clear.
inline constexpr uint32_t kStandIn = 0x5AFE0D00;
inline constexpr float kRecordEdge = 1.5f, kBuildEdge = 2.0f;  // the view ends at 1

inline bool IsStandIn(uint8_t* base, uint32_t pic) {
  return pic != 0 && *reinterpret_cast<uint32_t*>(::hod::GuestAt(base, pic + kPicFlags)) == __builtin_bswap32(kStandIn);
}

// The record job's question for each picture: true, it is not recorded. `recorder` is the job's (its +128 the layer's
// view times projection).
bool Skip(uint8_t* base, uint32_t recorder, uint32_t pic);

// The part draws' sprite draw, with sub_823D2648's registers. True: far outside, a stand-in was added (r3 = 0, the
// game's answer for a frame it does not draw). `once`: this sprite is drawn once a frame, so one that keeps a picture of its
// own may be left out too.
bool PartSprite(PPCContext& ctx, uint8_t* base, bool once);

void StageEnd();   // the stage's numbers in the log
void NewLaunch();  // a new launch of the title in this process
void SetOption(bool skip_far);  // the player's setting, at the launch and at each change; any thread, also inside a frame
void SetDrawAll(bool all);      // until the stage ends or the setting changes

struct Counts {
  uint32_t not_built, not_recorded, wrong;
};
Counts Total();  // since the stage started

}  // namespace hod::offscreen
