// OpenHoD: test keys for Game-sense kits (HOD_TEST_KEYS=1 only).
//
// Game tests never bring the game window to the front, and SDL drops key messages for a window without keyboard
// focus (SDL_keyboard.c gives them windowID 0, which the SDK's SDL3 driver ignores). With HOD_TEST_KEYS=1 in the
// game's environment, a message posted to the game window,
//   PostMessage(hwnd, hod::kTestKeyMessage, VK_F6, 1)  (lParam 1 = down, 0 = up)
// does what a real press of that key does:
//   - F1-F12 and Escape: the SDL key event a real press makes (SDL_PushEvent with the window's id), so the SDK's
//     overlay binds (F6, F2, F7, F11) see it as a normal press;
//   - every key (any virtual-key code): scripts' hod.key and the debug panel's CTRL+INSERT see it held until its "up"
//     (test_keystate.h; bh_host.cpp hands TestKeyDown to the script engine). Several keys may be down at once.
//   - F24 held: the player looks at another app, as on a phone (away/away.h).
//   - F23: a tap on the touch controls' ITEM button (touchpad/item.h).
// A letter typed on a keyboard is one message more, lParam 2, with wParam the character (0x20-0x7E, 8 Backspace, 13 Enter):
// the SDL events a real press makes (key down, its text while the window takes text, key up), for text boxes and the Online
// page. Scripts don't see it, and the messages above are as they were.
// Nothing happens without the variable. Not for players: the Mod Loader never sets it.
#pragma once

namespace hod {

// WM_APP + 0x0D6B. Kept in step with tools/hodsense (the "key" kit step).
constexpr unsigned kTestKeyMessage = 0x8000u + 0x0D6Bu;

// Reads HOD_TEST_KEYS and, when it is "1", sets SDL's Windows message hook. Call once after the SDK's UI has
// started SDL (any thread). Logs "[hod] test keys: on" or nothing.
void InstallTestKeys();

// HOD_TEST_KEYS is "1" in this start.
bool TestKeysWanted();
// A posted key is held; with `tap`, also one pressed and released since the last such read (test_keystate.h).
bool TestKeyDown(int vk, bool tap);

}  // namespace hod
