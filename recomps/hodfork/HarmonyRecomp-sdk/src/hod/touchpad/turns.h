// OpenHoD: the menu pages on which LT and RT do something (turn a list's page). A phone's touch controls show the two buttons there
// (touchpad.h; HoD Map Editor docs/research/ANDROID_TOUCH_CONTROLS.md §2).
//
// The menu book calls its open page's update, the page's vtable +12, in every frame (sub_82417A60). The updates below are all of those
// that ask for the logical buttons 9 (LT) and 10 (RT) (sub_82445228, sub_824451B0, sub_824452A0) [code: every caller in title update 2].
#pragma once

#include <algorithm>
#include <cstdint>
#include <iterator>

#include "../levelrules/lr_mem.h"

namespace hod::touchpad {

inline constexpr uint32_t kBookHolder = 0x8291D954;   // -> the holder -> the book
inline constexpr uint32_t kTurning[] = {
    0x823E6D08, 0x823E7F00, 0x823EF768, 0x823F95A8, 0x823FB130,   // (gear, item lists, compendiums)
    0x82411588, 0x82414178,                                       // (character select, chapter select)
    0x82429918, 0x8242D9F8,                                       // (lists of the title's menu)
    0x824325D8, 0x82438468,                                       // (the shop's)
};

inline bool PageTurns(uint8_t* b) {
  namespace m = ::hod::levelrules::mem;
  const uint32_t holder = m::L32(b, kBookHolder), book = m::Ptr(holder) ? m::L32(b, holder) : 0;
  if (!m::Ptr(book) || !m::L8(b, book + 925)) return false;   // (+925: it is open)
  const uint32_t slot = m::L32(b, book + 832), page = slot < 4 ? m::L32(b, book + 800 + 8 * slot) : 0;
  const uint32_t table = m::Ptr(page) ? m::L32(b, page) : 0;
  return m::Ptr(table) && std::ranges::find(kTurning, m::L32(b, table + 12)) != std::end(kTurning);
}

}  // namespace hod::touchpad
