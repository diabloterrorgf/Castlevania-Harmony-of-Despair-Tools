// openhod: the frame step for the ports inside the game's DLLs (fs_f_dllsteps.h): this file is part of the game program,
// which holds the step's setting (framestep.h), and exports the answer under a name the module libraries look up
// (platform/programexport.h; the name starts with openhod_, as the Linux link flag needs).
#include "../levelrules/levelrules.h"
#include "framestep.h"

extern "C"
#if defined(_WIN32)
    __declspec(dllexport)
#else
    __attribute__((visibility("default")))
#endif
        float openhod_fs_frames(float dt) {
  return hod::framestep::Frames(dt);
}

// The same for a walker's drop to its first floor (fs_dllfall.h): the official chapters keep the game's own.
extern "C"
#if defined(_WIN32)
    __declspec(dllexport)
#else
    __attribute__((visibility("default")))
#endif
        float openhod_fs_fall_frames(uint8_t* base, float dt) {
  return hod::levelrules::ModChapter(base) ? hod::framestep::Frames(dt) : 1.0f;
}
