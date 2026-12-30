// OpenHoD: replays by UUID, the game side (replay_ids.h; OPENHOD_UUID_CONTENT.md §4b.2).
//
// - record (sub_82477D00, items_replay's port; after_record hook): the chunk from the profile;
// - save (sub_82478928, ported here): the chunk again with the stream's equipment blocks, before the header area is
//   copied into the file buffer;
// - load (sub_82478AE8, ported here): the file's chunk resolved against this run; a required entry that does not
//   resolve, a character that is none here, or a bad chunk refuses the load with the menu's stock error and a notice;
//   after the game's code the header and profile are rewritten to this run's numbers (the stage start reads the
//   character from them before the playback start);
// - the menu's list (sub_824766A0, ported here): a mod's package that was installed at the recording and isn't now doesn't
//   lock the row (B-fork-replay-list-refuses-removed-level); what the replay needs of it is looked at in the load;
// - playback start (sub_82478148, items_replay's port; before_playback hook): the stream's equipment blocks are
//   rewritten; a replay already in memory is checked against this run and rewritten when a number moved.
// The rest of the replay list is the game's own: it names a replay's character from the low byte of the id in its copy of the
// header, so a mod character's replay shows "????????" there (run ids never have an official id's low byte).
// Before Arm (beside the HoD proxy, or on title update 0) the ports run the game's code alone.
#pragma once

#include <string>

namespace hod::replayids {

using NoticeSink = void (*)(const std::string& text);
void Arm(bool title_update, NoticeSink notice);

}  // namespace hod::replayids
