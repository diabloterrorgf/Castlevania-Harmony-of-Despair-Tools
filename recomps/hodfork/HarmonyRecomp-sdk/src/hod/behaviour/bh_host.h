// openhod: the behaviour engine in the game (fork phase F5; bh_host.cpp).
#pragma once

#include <string>

namespace rex::kernel {
class TitleRuntime;
}
namespace collshapes {
struct Set;
}

namespace hod::behaviour {

// Boots the behaviour engine (HOD_BEHAVIOUR's mods) and the hub's features (HOD_FEATURES; "behaviour" implied when
// mods loaded), once per process: call at OnTitleLaunch with Mod Loader inputs (the game loaded, its main thread not
// started). exe_dir: the game's folder.
void Boot(rex::kernel::TitleRuntime& title, const std::wstring& exe_dir);

// --play.save=scratch (src/hod/play/scratch.h): the mods' save data (hod.store, the proxy's behaviour/bh_store.h) is
// kept per player save under the player's real user data root (stores.txt's root), and a new save's first write sets
// every mod's live store aside: a scratch start must not touch it. Turns every store off for this process (as when
// the save's root differs from stores.txt's; mods see their store off), logged. Call before the game first loads or
// writes its save (ArmScratchSave, before the title launches); once off, stores stay off for the process.
void StoresOffForScratch();

// A replay's start (play/replay_ids_game.cpp BeforePlayback, before the stage's scripts start): what the scripts write
// into the mods' save data from here on is the recording's and is thrown away once the stage is left, after its
// stage_end handlers (bh_store.h store_hold / store_release), as the game does with its own save model.
void HoldStores();

// The source hooks compiled in (bh_hooks_gen.inc) and the behaviour mods Boot loaded.
int HookCount();
int ModCount();

// The collision shapes a kind file makes with a mod's cell_height function (kinds 3: collshapes::fill_pure, from the
// mods Boot loaded; the proxy's install_hooks does the same). Returns how many were built; each one that fails is
// logged and acts like its stock code. Call after Boot (src/hod/collision.cpp).
int FillPureShapes(collshapes::Set& kinds);

// The hub's collision lock (hubcore.h g_collision: shape registration 823C4C40 and the list walk 823C5098 run under
// it when the hub's collision rows are armed), for the game API's reads of the collision records (lock order: the
// API lock first, this one inside it). CollisionLockFor waits at most wait_ms; true: held (release with
// CollisionUnlock). CollisionHeldHere: the calling thread holds it now.
bool CollisionLockFor(double wait_ms);
void CollisionUnlock();
bool CollisionHeldHere();

// A mod or feature hooks the sprite draw 823D2648 (ports/offscreen.h: its own drawing hangs on the call, so every call is made)
bool SpriteDrawHooked();

// Character Select's voice for the mod character `uuid` with run id `run` (chars/selvoice_game.cpp). *language comes as
// the game's (0 English, 1 Japanese) and goes out as the character's (hod.voice_language). True: the character's
// behaviour script has a select voice and plays it itself (features.h behaviour_select_voice).
bool ScriptSelectVoice(const char* uuid, int32_t run, int* language);

// The game API's sound.play / sound.stop and store.get sources (api_ext.h SoundSource / StoreSource) over the engine's
// own cue calls and mod stores. Boot calls it; defined at the end of bh_host.cpp.
void ApiSourcesOn();

}  // namespace hod::behaviour
