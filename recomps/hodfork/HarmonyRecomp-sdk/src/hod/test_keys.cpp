// OpenHoD: test keys for Game-sense kits (test_keys.h).
#include "test_keys.h"

#include <rex/logging/log_category.h>

#include "away/away_game.h"
#include "inputs.h"
#include "test_keystate.h"
#include "touchpad/touchpad.h"

#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>

#include <SDL3/SDL_events.h>
#include <SDL3/SDL_keyboard.h>
#include <SDL3/SDL_properties.h>
#include <SDL3/SDL_scancode.h>
#include <SDL3/SDL_system.h>
#include <SDL3/SDL_video.h>

#include <atomic>
#endif

namespace hod {

#ifdef _WIN32
namespace {

// SDL3.dll is loaded by the SDK; its functions are looked up by name so the title needs no SDL link line.
using SetHookFn = void(SDLCALL*)(SDL_WindowsMessageHook, void*);
using PushEventFn = bool(SDLCALL*)(SDL_Event*);
using GetWindowsFn = SDL_Window**(SDLCALL*)(int*);
using GetWindowIDFn = SDL_WindowID(SDLCALL*)(SDL_Window*);
using GetWindowPropsFn = SDL_PropertiesID(SDLCALL*)(SDL_Window*);
using GetPointerPropFn = void*(SDLCALL*)(SDL_PropertiesID, const char*, void*);
using FreeFn = void(SDLCALL*)(void*);
using TextInputActiveFn = bool(SDLCALL*)(SDL_Window*);
using ScancodeFromKeyFn = SDL_Scancode(SDLCALL*)(SDL_Keycode, SDL_Keymod*);
using WindowFromIDFn = SDL_Window*(SDLCALL*)(SDL_WindowID);

struct Sdl {
  PushEventFn push = nullptr;
  GetWindowsFn windows = nullptr;
  GetWindowIDFn window_id = nullptr;
  GetWindowPropsFn props = nullptr;
  GetPointerPropFn pointer = nullptr;
  FreeFn free = nullptr;
  TextInputActiveFn text_active = nullptr;  // (these three only for typed letters)
  ScancodeFromKeyFn scancode = nullptr;
  WindowFromIDFn window = nullptr;
};
Sdl g_sdl;
std::atomic<bool> g_installed{false};

SDL_Scancode ScancodeOf(WPARAM vk) {
  if (vk >= VK_F1 && vk <= VK_F12) return static_cast<SDL_Scancode>(SDL_SCANCODE_F1 + (vk - VK_F1));
  if (vk == VK_ESCAPE) return SDL_SCANCODE_ESCAPE;
  return SDL_SCANCODE_UNKNOWN;
}

// The SDL window whose HWND the message was posted to (0 when none matches).
SDL_WindowID WindowIdOf(HWND hwnd) {
  int count = 0;
  SDL_Window** windows = g_sdl.windows(&count);
  if (!windows) return 0;
  SDL_WindowID id = 0;
  for (int i = 0; i < count && !id; ++i) {
    const SDL_PropertiesID props = g_sdl.props(windows[i]);
    if (props && g_sdl.pointer(props, SDL_PROP_WINDOW_WIN32_HWND_POINTER, nullptr) == hwnd) {
      id = g_sdl.window_id(windows[i]);
    }
  }
  g_sdl.free(windows);
  return id;
}

// A character typed on a keyboard (test_keys.h, lParam 2).
void Type(HWND hwnd, WPARAM character) {
  const SDL_WindowID id = WindowIdOf(hwnd);
  const bool shown = character >= 0x20 && character < 0x7F;
  if (!id || !g_sdl.scancode || !g_sdl.text_active || !g_sdl.window || !(shown || character == 8 || character == 13)) {
    REXLOG_WARN("[hod] test typing 0x{:X} dropped", static_cast<unsigned>(character));
    return;
  }
  // (a capital is typed with its small letter's key)
  const SDL_Keycode key = character >= 'A' && character <= 'Z' ? static_cast<SDL_Keycode>(character + 0x20)
                                                               : static_cast<SDL_Keycode>(character);
  SDL_Event event{};
  event.key.type = SDL_EVENT_KEY_DOWN;
  event.key.windowID = id;
  event.key.scancode = g_sdl.scancode(key, nullptr);
  event.key.key = key;
  event.key.down = true;
  bool pushed = g_sdl.push(&event);
  if (shown && g_sdl.text_active(g_sdl.window(id))) {
    static char texts[0x7F][2];  // (the event has only a pointer, read later)
    texts[character][0] = static_cast<char>(character);
    SDL_Event text{};
    text.text.type = SDL_EVENT_TEXT_INPUT;
    text.text.windowID = id;
    text.text.text = texts[character];
    pushed = g_sdl.push(&text) && pushed;
  }
  event.key.type = SDL_EVENT_KEY_UP;
  event.key.down = false;
  pushed = g_sdl.push(&event) && pushed;
  REXLOG_INFO("[hod] test typing 0x{:X}{}", static_cast<unsigned>(character), pushed ? "" : " (SDL_PushEvent failed)");
}

// Runs on SDL's event thread, before TranslateMessage. Returns false for our message (SDL drops it).
bool SDLCALL OnMessage(void*, MSG* msg) {
  if (!msg || msg->message != kTestKeyMessage) return true;
  if (msg->lParam == 2) {
    Type(msg->hwnd, msg->wParam);
    return false;
  }
  const SDL_Scancode code = ScancodeOf(msg->wParam);
  const bool down = msg->lParam != 0;
  const bool known = msg->wParam <= 255 && testkeys::Set(static_cast<uint32_t>(msg->wParam), down, GetTickCount64());
  if (msg->wParam == away::kTestKey) away::Set(down);   // (the player looks at another app, as on a phone)
  if (msg->wParam == touchpad::kItemTestKey && down) touchpad::Item();
  if (known && code == SDL_SCANCODE_UNKNOWN) {  // (no overlay bind uses it: the scripts' key state only)
    REXLOG_INFO("[hod] test key vk 0x{:X} {} (scripts)", static_cast<unsigned>(msg->wParam), down ? "down" : "up");
    return false;
  }
  const SDL_WindowID id = code != SDL_SCANCODE_UNKNOWN ? WindowIdOf(msg->hwnd) : 0;
  if (!id) {
    REXLOG_WARN("[hod] test key vk 0x{:X} {} dropped ({})", static_cast<unsigned>(msg->wParam),
                down ? "down" : "up", code == SDL_SCANCODE_UNKNOWN ? "not a test key" : "no SDL window");
    return false;
  }
  SDL_Event event{};
  event.key.type = down ? SDL_EVENT_KEY_DOWN : SDL_EVENT_KEY_UP;
  event.key.windowID = id;
  event.key.which = 0;  // (SDL_GLOBAL_KEYBOARD_ID, as SDL's own window messages use)
  event.key.scancode = code;
  event.key.key = SDL_SCANCODE_TO_KEYCODE(code);
  event.key.down = down;
  event.key.repeat = false;
  const bool pushed = g_sdl.push(&event);
  REXLOG_INFO("[hod] test key vk 0x{:X} {}{}", static_cast<unsigned>(msg->wParam), down ? "down" : "up",
              pushed ? "" : " (SDL_PushEvent failed)");
  return false;
}

}  // namespace

void InstallTestKeys() {
  if (!TestKeysWanted() || g_installed.exchange(true)) return;
  HMODULE sdl = GetModuleHandleW(L"SDL3.dll");
  if (!sdl) {
    REXLOG_WARN("[hod] test keys: off (SDL3.dll not loaded)");
    return;
  }
  auto set_hook = reinterpret_cast<SetHookFn>(GetProcAddress(sdl, "SDL_SetWindowsMessageHook"));
  g_sdl.push = reinterpret_cast<PushEventFn>(GetProcAddress(sdl, "SDL_PushEvent"));
  g_sdl.windows = reinterpret_cast<GetWindowsFn>(GetProcAddress(sdl, "SDL_GetWindows"));
  g_sdl.window_id = reinterpret_cast<GetWindowIDFn>(GetProcAddress(sdl, "SDL_GetWindowID"));
  g_sdl.props = reinterpret_cast<GetWindowPropsFn>(GetProcAddress(sdl, "SDL_GetWindowProperties"));
  g_sdl.pointer = reinterpret_cast<GetPointerPropFn>(GetProcAddress(sdl, "SDL_GetPointerProperty"));
  g_sdl.free = reinterpret_cast<FreeFn>(GetProcAddress(sdl, "SDL_free"));
  g_sdl.text_active = reinterpret_cast<TextInputActiveFn>(GetProcAddress(sdl, "SDL_TextInputActive"));
  g_sdl.scancode = reinterpret_cast<ScancodeFromKeyFn>(GetProcAddress(sdl, "SDL_GetScancodeFromKey"));
  g_sdl.window = reinterpret_cast<WindowFromIDFn>(GetProcAddress(sdl, "SDL_GetWindowFromID"));
  if (!set_hook || !g_sdl.push || !g_sdl.windows || !g_sdl.window_id || !g_sdl.props || !g_sdl.pointer ||
      !g_sdl.free) {
    REXLOG_WARN("[hod] test keys: off (an SDL3 function is missing)");
    return;
  }
  set_hook(&OnMessage, nullptr);
  REXLOG_INFO("[hod] test keys: on (message 0x{:X}: wParam = a virtual-key code, lParam 1 = down, 0 = up)",
              kTestKeyMessage);
}
#else
void InstallTestKeys() {}
#endif

bool TestKeysWanted() { return ProcessEnv("HOD_TEST_KEYS") == "1"; }
bool TestKeyDown(int vk, bool tap) {
#ifdef _WIN32
  return testkeys::Read(vk, tap, GetTickCount64());
#else
  (void)vk, (void)tap;
  return false;
#endif
}

}  // namespace hod
