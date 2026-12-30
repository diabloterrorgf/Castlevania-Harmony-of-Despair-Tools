#include "ui/sdl3/modal_loop_win.h"

#ifndef NOMINMAX
#define NOMINMAX
#endif
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>

#include <SDL3/SDL_system.h>
#include <SDL3/SDL_video.h>

namespace rex::ui::sdl3 {

namespace {

// UI thread only.
struct Tick {
  HWND window = nullptr;
  void (*call)(void*) = nullptr;
  void* user = nullptr;
  bool running = false;
} g_tick;

// SDL starts a timer on the window when Windows' loop begins and stops it at the end; it sets no
// other timer on it.
bool SDLCALL OnMessage(void*, MSG* message) {
  if (message->message == WM_TIMER && message->hwnd == g_tick.window && g_tick.call &&
      !g_tick.running) {
    g_tick.running = true;
    g_tick.call(g_tick.user);
    g_tick.running = false;
  }
  return true;
}

}  // namespace

void SetModalLoopTick(SDL_Window* window, void (*tick)(void*), void* user) {
  g_tick.window = window ? static_cast<HWND>(SDL_GetPointerProperty(
                               SDL_GetWindowProperties(window), SDL_PROP_WINDOW_WIN32_HWND_POINTER,
                               nullptr))
                         : nullptr;
  g_tick.call = g_tick.window ? tick : nullptr;
  g_tick.user = user;
  SDL_SetWindowsMessageHook(g_tick.window ? OnMessage : nullptr, nullptr);
}

}  // namespace rex::ui::sdl3
