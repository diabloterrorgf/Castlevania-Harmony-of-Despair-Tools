#include "icon/window_icon.h"

#if defined(__linux__) && !defined(__ANDROID__)

#include <dlfcn.h>

#include <SDL3/SDL_surface.h>
#include <SDL3/SDL_video.h>

#include <rex/logging/log_category.h>

namespace openhod {
namespace {

#include "icon/window_icon.inc"

}  // namespace

void SetWindowIcon() {
  // The SDK's window module brought SDL along. It was opened for itself, so the program alone doesn't see SDL's functions.
  void* sdl = dlopen("libSDL3.so.0", RTLD_NOW | RTLD_NOLOAD);
  if (!sdl) return;  // (no window without it)
  const auto find = [sdl]<typename F>(F*& f, const char* name) {
    f = reinterpret_cast<F*>(dlsym(sdl, name));
    return f != nullptr;
  };
  decltype(SDL_GetWindows)* windows;
  decltype(SDL_IOFromConstMem)* open;
  decltype(SDL_LoadPNG_IO)* load;
  decltype(SDL_SetWindowIcon)* set;
  decltype(SDL_DestroySurface)* drop;
  decltype(SDL_free)* release;
  decltype(SDL_GetError)* error;
  if (find(windows, "SDL_GetWindows") && find(open, "SDL_IOFromConstMem") && find(load, "SDL_LoadPNG_IO") &&
      find(set, "SDL_SetWindowIcon") && find(drop, "SDL_DestroySurface") && find(release, "SDL_free") &&
      find(error, "SDL_GetError")) {
    SDL_Window** all = windows(nullptr);
    SDL_Surface* icon = load(open(kIcon, sizeof(kIcon)), true);
    if (!icon) REXLOG_WARN("[icon] the window's icon can't be read: {}", error());
    for (SDL_Window** w = all; icon && w && *w; ++w) {
      if (!set(*w, icon)) REXLOG_INFO("[icon] this desktop takes no icon from a window: {}", error());
    }
    if (icon) drop(icon);
    release(all);
  } else {
    REXLOG_WARN("[icon] the window has no icon: SDL lacks a function");
  }
  dlclose(sdl);
}

}  // namespace openhod

#else

namespace openhod {
void SetWindowIcon() {}
}  // namespace openhod

#endif
