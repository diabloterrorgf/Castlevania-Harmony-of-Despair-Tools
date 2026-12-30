/**
 * @file        ui/sdl3/modal_loop_win.h
 * @brief       A call from inside Windows' own message loop (OpenHoD fork)
 */

#pragma once

struct SDL_Window;

namespace rex::ui::sdl3 {

/**
 * Calls a function every few milliseconds while Windows runs its own message loop for the window:
 * the title bar or an edge is held, or the system menu is open, and SDL_WaitEvent does not return.
 *
 * It hangs on SDL's message hook, not on an event watch: SDL calls watches with a lock held that
 * every SDL_PushEvent needs, and the function may wait for a thread that pushes one.
 *
 * @param window The window, or null to end the calls.
 */
void SetModalLoopTick(SDL_Window* window, void (*tick)(void*), void* user);

}  // namespace rex::ui::sdl3
