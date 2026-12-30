// openhod: whether pictures far outside the screen are drawn all the same (offscreen.h). True, as the game does, unless the
// player turns on "Skip far sprites" (harmony.skip_far_sprites). HOD_DRAW_ALL in the environment keeps it true. The game API's
// test command drawing.far_pictures changes it until the stage ends (frame times with and without the cut in one launch).
#pragma once

#include <atomic>

namespace hod::offscreen {
inline std::atomic<bool> g_draw_all{true};
}  // namespace hod::offscreen
