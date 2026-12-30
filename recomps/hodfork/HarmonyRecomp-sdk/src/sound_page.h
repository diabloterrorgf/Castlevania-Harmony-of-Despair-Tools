// openhod: the rows "Output device" (HoD Tools T-recomp-fork-sound-output-device) and "Character voices"
// (T-game-yoko-voice-distance; hod/ports/voices.h) of the game's Sound Settings: what each shows
// and what left / right choose, shared by the game's page (src/hod/ports/sound_page_game.cpp) and the tests
// (src/tests/test_sound_page.cpp). No SDK and no game here.
//
// The device's value is the SDK's apu.output_device: empty for the system's default device, else a device's id (Windows' endpoint
// id, elsewhere its name). The devices come and go while the page is open, so nothing here keeps a place in their list: the
// row is made anew from what the audio system says.
#pragma once

#include <functional>
#include <string>
#include <vector>

namespace harmony::sound {

struct Device {
  std::string id, name;
  bool operator==(const Device&) const = default;
};

enum class State { kDefault, kChosen, kMissing, kFailed };

// What the audio system says now, and whether the choice is this copy's (HOD_AUDIO_DEVICE, copy.txt's audio_device), which
// the page shows and never changes.
struct Now {
  std::vector<Device> devices;
  Device chosen;  // empty: the default
  State state = State::kDefault;
  bool fixed = false;
  bool operator==(const Now&) const = default;
};

// How the game draws text: whether its fonts have a letter, and how wide the row's font draws a text.
struct Fonts {
  std::function<bool(char32_t)> has;
  std::function<int(const std::string&)> width;
  int room = 0;  // for the value, between the row's arrows
};

struct Texts {
  std::string label, value, help;
  bool fixed = false;  // left and right change nothing: no arrows
  bool out = false;    // the device isn't there or doesn't start: its name is drawn grey
  bool operator==(const Texts&) const = default;
};

// The devices' names as the game can draw them, in the same order: a letter its fonts lack is left out (a Korean "speakers"
// before "(Realtek(R) Audio)"), a name with nothing left is "Device 2", and no two are the same.
std::vector<std::string> Names(const std::vector<Device>& devices, const Fonts& fonts);

// `now` as the setting's text `value` says it: the audio system goes over to a new choice some moments after it is made, and
// the row shows the choice at once.
Now Asked(Now now, const std::string& value);

Texts View(const Now& now, const Fonts& fonts);

// Left (-1) or right (+1): the setting's next value, in the order Default, the devices, and the chosen one while it is not
// there; wrapping. False when nothing changes (fixed, or no device to choose).
bool Step(const Now& now, int dir, std::string* value);

// ---- "Character voices": harmony.character_voices, "default", "local" or "everywhere" (another text shows as Default). fixed:
// chosen outside the settings file (the command line, the environment): shown, never changed.
Texts VoicesView(const std::string& value, bool fixed);
bool VoicesStep(const std::string& value, bool fixed, int dir, std::string* next);

}  // namespace harmony::sound
