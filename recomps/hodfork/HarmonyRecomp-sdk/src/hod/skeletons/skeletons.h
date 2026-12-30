// openhod: the stage goes on when every player is a skeleton (T-recomp-fork-skeletons-go-on), a level's own choice, off
// by default.
//
// Stock, in co-op a beaten player comes back as a skeleton; once every player is dead or a skeleton the stage has failed,
// and each time a skeleton is beaten 180 s of the clock are lost. Alone nobody comes back. With the rule on:
//   - "is every player dead or a skeleton" (sub_8245CF08: asked by the stage update sub_825950B0, and by one boss, who
//     then stops fighting) is answered no;
//   - a beaten skeleton costs no time (the stage update's +84);
//   - a lone player comes back as a skeleton too (sub_8244EAB0, sub_8244E608);
//   - at the clear each skeleton becomes itself again, on its own PC: a skeleton can't open the boss chest (sub_823A8CD0,
//     sub_82460B38), so a stage where nobody else is left would never count as cleared.
// The stage still ends by its clear, its clock and Quit Stage (quitstage.h asks after this rule). Survival is as ever: it
// has no such end, and its players come back whole.
//
// The choice comes with the level: <HOD_FEATURE_DATA>\kinds\skeletons.txt (HoD Tools hodlib/skeletons.py), ASCII:
//   skeletons 1
//   <stage name>                    one line per stage that goes on
// or from a script, for the running stage only: Lua hod.skeletons_go_on(on), which counts over the file. Both are the
// same on every PC of a room: the level's settings and script are in its online fingerprint, and every PC runs the script.
#pragma once

#include <cstddef>
#include <cstdint>
#include <string>
#include <unordered_set>

namespace hod::skeletons {

inline constexpr size_t kMaxFileBytes = 64u << 20;  // (a guard: the Mod Loader writes a line a stage)

// The file's text into out (cleared first). False with the reason in why (out empty) on any bad line.
bool Parse(const char* text, size_t n, std::unordered_set<std::string>& out, char* why, size_t why_n);

// A stage starts (its chapter is known: stagekind's Chosen) or ends. No script has asked yet.
void StageStart(uint8_t* base);
void StageEnd();
// The script's word for the running stage; it lasts until the stage ends. False: Survival, or no stage. Any thread.
bool Ask(bool on);
// The rule is on in the running stage.
bool On();

// The ports' questions; each gives the game's own answer back with the rule off.
uint32_t AllDown(uint32_t stock);            // sub_8245CF08's answer
uint32_t ComesBack(uint32_t online);         // sub_8243F6D0's answer where a beaten player waits and gets up
bool Popup(uint32_t kind);                   // sub_82454070: whether this text over a player is shown (5: the lost time)
// The stage update: the skeletons beaten since the last one, the manager's +84. With the rule on they are dropped, so none
// is charged later should a script end the rule.
uint32_t NewSkeletonDeaths(uint8_t* base, uint32_t manager);
// The rule is on and the running stage is cleared but not over (the chest is waiting).
bool ChestWaits(uint8_t* base);

// Tests: this text instead of the file (nullptr: the file again, read anew).
void SetTextForTest(const char* text);

}  // namespace hod::skeletons
