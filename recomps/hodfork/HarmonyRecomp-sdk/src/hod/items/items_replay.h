// OpenHoD: extension-id inventory around replays (OPENHOD_MOVE_SLOTS.md §3.2; row T-recomp-fork-moveslots-ids).
//
// The replay object (the pointer at 0x8291D9C0) keeps a copy of the player's save-model data in its header, the
// inventory bytes included (8,331 of them: the stock ids). Three game functions move it (static RE, TU2):
//   sub_82477D00  at a recorded stage's start (82479998, GameData+4040 clear): the live model -> the header;
//   sub_82478148  at a replay's start (82479998, GameData+4040 set): the header -> the live model, and the live bytes
//                 -> a backup in the object;
//   sub_82478540  at its end (82479998, 824775A0; only while the object's +16 is set): the backup -> the live model.
// Extension ids keep their inventory bytes outside the model (items_inv.h), and mod items their mastery
// (items_mastery.h: every mod item with a UUID, never a stock word), so those copies never reach them: a
// replay would play with the live store, and anything it changed there would stay after the replay. The ports wrap
// each function (the game's code runs unchanged) and do the same for the store:
//   (each step below does the same for the mastery store as for the inventory store)
//   record:   the store is copied with the header, with a fingerprint of the 8,331 stock bytes the header got;
//   playback: the live store is backed up, then replaced by the recorded copy when the header's bytes match that
//             fingerprint (the replay recorded in this run), else emptied (a replay file: the stock format has no
//             extension bytes, and a replay is a recording, not progress, OPENHOD_UUID_CONTENT.md §7 item 4);
//   restore:  the live store comes back from the backup.
// The replay's stream ends about a second before its stage does, and the game puts the player's data back at once. What a
// kill, a pickup or a script gives in that second went into the player's own data and stayed. So the same put-back (the
// game's function and the stores) runs again at the stage's teardown, sub_8247C4E0: PutBackAgain.
#pragma once

#include <cstdint>
#include <functional>
#include <utility>
#include <vector>

#include "items_mastery.h"

namespace hod::items::replay {

inline constexpr uint32_t kReplayPtr = 0x8291D9C0;  // the replay object's pointer
inline constexpr uint32_t kModel = 0x829345A0;      // the save model, GameData 0x82933588 + 4120

// The steps around the game's functions (the ports call these; tests call them directly).
bool WillRecord(uint8_t* base);   // sub_82477D00 copies (its object and the object's +28 are set)
bool WillRestore(uint8_t* base, uint32_t object);  // sub_82478540 copies (object +28 and +16 set)
void AfterRecord(uint8_t* base, uint32_t model);
void BeforePlayback(uint32_t model);
void AfterPlayback(uint8_t* base, uint32_t model);
void AfterRestore(uint32_t model);

// After a put-back (sub_82478540 of `object`, played as character `id`): kept, for the teardown of this stage.
void KeepEnd(uint8_t* base, uint32_t object, uint32_t id);
// The teardown: `put_back` (the game's function, for the object) and the stores once more, when a replay ended in this stage
// and its backup in the object is unchanged. False: nothing done. May run more than once a stage.
bool PutBackAgain(uint8_t* base, uint32_t model, const std::function<void(uint32_t object)>& put_back);
// Another stage begins: the last one's end is over.
void ForgetEnd();

uint64_t Fingerprint(uint8_t* base, uint32_t model);  // the model's 8,331 stock inventory bytes
bool BackedUp();
// The title starts again in this process (the SDK's "Restart"; tests too): the recorded copy and the backup are forgotten,
// so a replay that was playing when the title ended doesn't leave its backup for the next one.
void Reset();

// Replays by UUID (src/hod/play/replay_ids.h). Its hooks run in the ports when set: after_record after the game's
// sub_82477D00 (and after AfterRecord), before_playback before sub_82478148's steps (before BeforePlayback), after_end after
// every sub_82478540, also one that had nothing to put back; put_back_again after PutBackAgain did its work.
using Hook = void (*)(uint8_t* base);
void SetHooks(Hook after_record, Hook before_playback, Hook after_end, Hook put_back_again);
// A replay loaded from a file (or rewritten to this run's numbers): the store it was recorded with, in this run's ids,
// played when the header's inventory fingerprint (Fingerprint of the rewritten profile) is `fp`.
void SetRecorded(std::vector<std::pair<uint32_t, uint8_t>> inv, std::vector<mastery::Entry> ms, uint64_t fp);
// The store the replay in memory plays with (the last AfterRecord or SetRecorded). False: none this run.
bool Recorded(std::vector<std::pair<uint32_t, uint8_t>>* inv, std::vector<mastery::Entry>* ms);

}  // namespace hod::items::replay
