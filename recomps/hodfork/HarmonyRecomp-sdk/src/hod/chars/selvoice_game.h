// OpenHoD: Character Select's voice for mod characters, the game side (selvoice.h): the packages' declarations, the
// port of sub_823DC320 and the frame's tick.
#pragma once

namespace hod::chars::selvoice {

// At each launch, after hod::chars::select::Arm, before the game's main thread starts. Nothing is hooked when no package declares a voice.
void Arm(bool title_update);

}  // namespace hod::chars::selvoice
