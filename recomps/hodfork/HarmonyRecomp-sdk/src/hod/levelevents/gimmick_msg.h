// openhod: the game's gimmick message, as enemySwitch's step sub_8238F3C0 builds and sends it (HoD Tools
// ENEMY_GATES.md §1, OPENHOD_MODDING_GAPS.md §3a / §4b): one home for its facts, used by the game API's gimmick.trigger
// (api_commands.cpp, through the API's guest calls) and the boss rooms (src/hod/bossroom, in the stage update's
// worker). From the game's message heap (sub_825FC4B0(heap, size, 0), heap = [0x828F5778 + 44]): +0 the vtable word
// 0x821E5798, +4 the id (521 trigger: 20 bytes; 522 on/off: 24 bytes, +20 the on byte), +8 the sender's handle (0
// none), +12 the target's handle, +16 0; posted by sub_825BECC0 (the gimmick's own handler decides what it does).
#pragma once

#include <cstdint>

namespace hod::gimmickmsg {

constexpr uint32_t kFnAlloc = 0x825FC4B0, kFnPost = 0x825BECC0;
constexpr uint32_t kHeapHolder = 0x828F5778, kHeapAt = 44;
constexpr uint32_t kVtable = 0x821E5798;
constexpr uint32_t kTrigger = 521, kOnOff = 522;
constexpr uint32_t kSizeTrigger = 20, kSizeOnOff = 24;
constexpr uint32_t kOffVtable = 0, kOffId = 4, kOffSender = 8, kOffTarget = 12, kOffZero = 16, kOffOn = 20;

// The message's words for a target: fills put32(off, value) and put8(off, value); false if one fails
template <class Put32, class Put8>
bool Fill(Put32 put32, Put8 put8, uint32_t target_handle, bool onoff, bool on) {
  bool ok = put32(kOffVtable, kVtable) && put32(kOffId, onoff ? kOnOff : kTrigger) && put32(kOffSender, 0u) &&
            put32(kOffTarget, target_handle) && put32(kOffZero, 0u);
  if (ok && onoff) ok = put8(kOffOn, static_cast<uint8_t>(on ? 1 : 0));
  return ok;
}

}  // namespace hod::gimmickmsg
