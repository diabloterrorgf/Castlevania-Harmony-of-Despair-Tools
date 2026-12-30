// harmonyrecomp - ReXGlue Recompiled Project
//
// The SDK exports NvOptimusEnablement and AmdPowerXpressRequestHighPerformance itself (rexglue_optimus.cpp.in),
// so laptops with a second GPU run the game on the fast one.

#include "generated/default/harmonyrecomp_init.h"

#include "harmonyrecomp_app.h"
#include "hod/platform/longpaths.h"

// Before main, so before any file of the player's is opened: paths of 260 characters and more.
[[maybe_unused]] static const bool g_long_paths = hod::platform::EnableLongPaths();

#if defined(__ANDROID__)
#include <SDL3/SDL_log.h>
#include <SDL3/SDL_system.h>

#include <rex/platform/file.h>

// The game is a library there: SDL's Java side loads it and calls the function named SDL_main.
extern "C" __attribute__((visibility("default"))) int SDL_main(int argc, char** argv);
static int GameMain(int argc, char** argv);

int SDL_main(int argc, char** argv) {
  // Inside an app the program is Android's own, so the SDK has to be told the app's folder before anything else. A
  // shell program that starts the library (src/android/shell_main.cpp) has no Java side: there its own folder counts.
  if (SDL_GetAndroidJNIEnv()) {
    const char* folder = SDL_GetAndroidInternalStoragePath();
    if (!folder) {
      SDL_Log("openhod: no app folder: %s", SDL_GetError());
      return 1;
    }
    if (auto set = rex::platform::SetAppFolder(folder, harmony::names::kApp); !set) {
      SDL_Log("openhod: the app folder can't be used: %s", set.error().GetDescription().c_str());
      return 1;
    }
  }
  return GameMain(argc, argv);
}
#define main GameMain  // REX_TITLE_APP defines main
#endif

REX_TITLE_APP(HarmonyrecompApp)
