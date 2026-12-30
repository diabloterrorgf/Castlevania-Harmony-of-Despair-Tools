// openhod: a replay is packed and unpacked in a thread of its own; that thread begins once its maker is through (the black
// picture for good after a stage: B-fork-stage-end-waits-mod-enemy).
//
// Every end of a single-player stage packs the recorded replay (sub_82478928), and the replay menu unpacks the one it loads
// (sub_82478AE8). Both start a thread first and only then write the rest of its job: the thread's handle (+0), no error (+4), and
// "busy" (+8 = 1). The thread's last word there is "not busy". On the console a new thread runs on the processor of the one that
// made it, so after it. Here it runs beside it, at once: a short replay is packed in less than a thousandth of a second, and had
// the maker lost its processor for that long, its "busy" came last and nobody took it back. The stage's last state asks for it in
// every frame (sub_82476C20), and so does the menu (sub_82430328): both waited for ever. (Its handle came last, too, and was never
// closed, and its "no error" wiped out the thread's error.)
//
// Now the thread waits until its maker has written all of the job. Nothing else changes: the game's own code does the work, on the
// same memory, and who asks waits for "not busy" as before, so a replay is whole when it is used.
// - A thread that can't be started: the game writes the error and never "busy", so nobody waits.
// - A maker that is stopped (the game closes) lets the thread go, too; and the thread itself ends with the game while it waits.
// - One stage's end can't meet the packing of the one before: the stage isn't left until that is done.
// - A phone's processor may show one thread's writes to another in another order. The word that the maker is through is given with
//   release and taken with acquire, so the thread sees the whole job. Its result and its "not busy" have a barrier between them,
//   where it closes its handle (sub_82655CB0), and the stage's question takes "busy" with acquire. (The menu's own look stands in the
//   middle of its page's code: there the two are read one after the other, and written far apart.)
#pragma once

#include <cstdint>

#include <rex/ppc/context.h>

namespace hod::replayjob {

// The game's sub_82478928 (pack, at a stage's end) and sub_82478AE8 (unpack, for the replay menu): for their ports, which are in
// replay_ids_game.cpp.
void Save(PPCContext& ctx, uint8_t* base);
void Load(PPCContext& ctx, uint8_t* base);

// For Game-sense kits only (HOD_TEST_REPLAY_JOB): the maker loses its processor right after it started the thread, and writes its last
// words when the thread is done or kHeldUp is over.
enum class Test {
  kOff,
  kHeldUp,   // "held-up": as it is for players; the stage ends and the replay loads
  kNoWait,   // "no-wait": without the wait above, as before: the stage never ends
};
Test TestOf(const char* text);
void SetTest(Test test);   // (the kits' word is read at the first replay; the unit test says it here)

}  // namespace hod::replayjob
