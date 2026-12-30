// OpenHoD: the two versions the window's title, the log and a crash report name: OpenHoD's own (version.txt, by CMakeLists.txt) and that of
// the ReXGlue SDK the game was built with (its rex/version.h: "0.15.0", also for our changed SDK). Nothing here is typed by hand.
#pragma once

#include <rex/version.h>

#ifndef OPENHOD_VERSION
#define OPENHOD_VERSION "dev"
#endif

#define OPENHOD_SDK_VERSION REXGLUE_VERSION_FLOOR
#define OPENHOD_VERSION_TEXT "OpenHoD " OPENHOD_VERSION " [ReXGlue " OPENHOD_SDK_VERSION "]"
