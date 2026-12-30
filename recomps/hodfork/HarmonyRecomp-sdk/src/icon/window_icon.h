#pragma once

namespace openhod {

// Linux: a program file holds no icon there, so the game's window gets its own. Once the window is open, on its thread.
// Nothing elsewhere: Windows takes it from the program (openhod.rc), Android from the app.
void SetWindowIcon();

}  // namespace openhod
