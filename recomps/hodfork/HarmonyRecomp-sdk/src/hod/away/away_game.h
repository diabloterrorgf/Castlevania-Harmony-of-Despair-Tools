// openhod: the player looks at another app, the game side (away_game.cpp; away.h has the rules).
#pragma once

namespace rex::apu {
class IAudioSystem;
}
namespace rex::hid {
class IInputSystem;
}
namespace rex::kernel {
class TitleRuntime;
}

namespace hod::away {

// At each title launch (harmonyrecomp_app.h; title update 2 builds). online: in an online game, or still joining one. Does nothing on a PC, but
// for a Game-sense start (HOD_TEST_KEYS=1), where the held key F24 stands for the other app.
void Arm(bool title_update, rex::kernel::TitleRuntime& title, rex::apu::IAudioSystem& audio,
         rex::hid::IInputSystem& input, bool (*online)());

// The app stops: nothing here touches the sound any more, and a game that stands still can end.
void Disarm();

// The player left (true) or is back (false). Any thread, at any time, also before Arm.
void Set(bool away);

// The key that stands for the other app (a virtual-key code, F24).
inline constexpr unsigned kTestKey = 0x87;

}  // namespace hod::away
