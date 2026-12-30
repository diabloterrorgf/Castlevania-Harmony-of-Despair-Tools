// OpenHoD: the SDK's input driver "softpad" (HoD Map Editor docs/research/HODSENSE_SOFTWARE_PAD.md): a test game's pads,
// sent by Game-sense (feed.h). On only when the starter hands over HOD_SOFT_PAD, the address of its pad server; no
// setting, file or command line turns it on, and no mod can reach it. A player's start has none of it.
#pragma once

#include <cstdint>
#include <string>
#include <vector>

namespace rex {
class IModule;
class SettingsRegistry;
}  // namespace rex

namespace hod::softpad {

// HOD_SOFT_PAD was given and is an address (read once). It stays in the environment: a game that starts itself again (a
// Discord join) has the same pads.
bool On();
// OnRegisterModules: adds the driver's module when On().
void Register(std::vector<rex::IModule*>& modules);
// OnConfigure, before the HOD_PAD option: when On(), softpad is the only input driver (locked: xinput and sdl3 are never opened,
// so the user's own controller can't reach the game), and pads are read without the window in front.
void Configure(rex::SettingsRegistry& settings, std::vector<std::string>& notes);
// The behaviour engine's own look at the pads (hod.key and the script panel read XInput themselves): the buttons of pad
// slot 0-3. false: no such pad. For On() only.
bool ButtonsOf(unsigned slot, uint16_t* buttons);

}  // namespace hod::softpad
