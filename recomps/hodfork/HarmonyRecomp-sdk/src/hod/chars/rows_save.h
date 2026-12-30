// OpenHoD: the character rows in the save and the selected character by UUID (OPENHOD_UUID_CONTENT.md §4.5; row
// T-recomp-fork-uuid-char-rows).
//
// OHCR (rows.h's codec) is registered with the save's extension area (savefile.h) at start-up: every load and the
// game's reset empty the store (Loaded), the file's entries fill it (the reader), and after every reader the row
// blocks of the characters in the table are filled from it (Finished: SyncNow); a save write keeps their rows and writes
// the store. A save read before the table is built stays in the store whole until the build's SyncNow.
//
// The selected character (save model +0x32C8, a run id kept wide: current.h) is saved by UUID in OHMT (save_meta.h);
// ArmSave points OHMT's character lookups at hod::chars. A load sets it at once when the table has been built, else it
// waits for the build (ResolveSelected, from the game thread: chars_game.cpp); a save written while it waits still names
// it. A character that is not installed leaves Soma (1) selected. A file with no OHMT UUID for it and a selected byte
// of 12-15 (a Mod Loader seat) selects the character whose def id is that seat.
#pragma once

#include <cstdint>

#include "../ids/uuid.h"

namespace hod::chars::rows {

// The characters' row blocks follow the table now (rows::Global().Sync with chars::Global()'s characters).
void SyncNow(uint8_t* base, uint32_t model);
// A selected character waiting for the table's build: set in the model (and GameData's current id, when the game had
// copied the stale byte there) once the table is built. True when it was set (or fell back to Soma).
bool ResolveSelected(uint8_t* base, uint32_t model, uint32_t game_data);
bool SelectedPending();
// The title starts again in this process (table_build.h): the store is empty and no selection waits, as at start-up.
void NewLaunch();
// OHMT's character lookups through hod::chars (the game side, once at start-up).
void ArmSave();

}  // namespace hod::chars::rows
