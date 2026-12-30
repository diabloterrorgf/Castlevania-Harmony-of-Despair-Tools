// openhod: what the Online page (online_page_game.cpp) shares with the lobby's invite entries (invite.h).
#pragma once

#include <string>

namespace hod::onlinepage {

// To the clipboard, the PC's or the phone's. A test start leaves it alone and logs that it would have copied something. The
// text itself is never logged: it can hold the player's internet address.
void CopyText(const std::string& text);

}  // namespace hod::onlinepage
