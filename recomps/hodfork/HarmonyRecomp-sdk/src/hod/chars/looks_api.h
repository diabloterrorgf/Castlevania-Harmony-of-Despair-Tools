// OpenHoD: looks for the game API (API 29: api/api_ext.h LooksSource), from looks.h and looks_picker.h. No SDK headers.
#pragma once

namespace hod::chars::looks {

// Gives the API its source. At every launch (looks_game.cpp Arm); again is harmless.
void ArmApi();

}  // namespace hod::chars::looks
